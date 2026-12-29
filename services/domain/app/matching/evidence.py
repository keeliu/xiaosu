"""证据定位、快照与引用构造（仅命中已发布、有效期内的知识资产）。"""
from __future__ import annotations

import re
from datetime import date, datetime, timezone
from typing import Any, Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..constants import ASSET_TYPE_LABELS
from ..models import KnowledgeAsset, KnowledgeChunk, Product
from ..security import sha256_text

EVIDENCE_LEVELS = {
    "tds": "A", "product_document": "A", "standard": "A", "regulation": "A", "formula_doc": "A", "sds": "A",
    "patent": "B", "literature": "B", "report": "B", "process_sop": "B", "other": "C",
}

TDS_TYPES = ("tds", "product_document", "report", "formula_doc", "other")
PROCESS_TYPES = ("process_sop", "literature", "standard")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _today(today: date | None = None) -> date:
    return today or datetime.now(timezone.utc).date()


def asset_is_available(asset: KnowledgeAsset | None, today: date | None = None) -> bool:
    if asset is None or asset.status != "published":
        return False
    day = _today(today)
    if asset.valid_from and asset.valid_from > day:
        return False
    if asset.valid_to and asset.valid_to < day:
        return False
    return True


def asset_level(asset: KnowledgeAsset) -> str:
    return EVIDENCE_LEVELS.get(asset.asset_type, "C")


def published_assets(db: Session, tenant_id: str, asset_types: Iterable[str] | None = None,
                     today: date | None = None) -> list[KnowledgeAsset]:
    stmt = select(KnowledgeAsset).where(
        KnowledgeAsset.tenant_id == tenant_id,
        KnowledgeAsset.status == "published",
    )
    if asset_types:
        stmt = stmt.where(KnowledgeAsset.asset_type.in_(list(asset_types)))
    stmt = stmt.order_by(KnowledgeAsset.asset_key, KnowledgeAsset.version_no.desc())
    rows = [a for a in db.scalars(stmt).all() if asset_is_available(a, today)]
    # 同一 asset_key 仅保留最高版本
    seen: set[str] = set()
    out: list[KnowledgeAsset] = []
    for a in rows:
        if a.asset_key in seen:
            continue
        seen.add(a.asset_key)
        out.append(a)
    return out


def find_assets_by_keys(db: Session, tenant_id: str, keys: Iterable[str],
                        asset_types: Iterable[str] | None = None,
                        today: date | None = None) -> list[KnowledgeAsset]:
    """按别名键顺序返回命中的已发布资产（每个键取最高有效版本）。"""
    key_list = [k for k in keys if k]
    if not key_list:
        return []
    assets = published_assets(db, tenant_id, asset_types, today)
    by_key: dict[str, list[KnowledgeAsset]] = {}
    for a in assets:
        by_key.setdefault(a.asset_key, []).append(a)
    out: list[KnowledgeAsset] = []
    for key in key_list:
        if key in by_key:
            out.append(by_key[key][0])
    return out


def pick_asset_by_keys(db: Session, tenant_id: str, keys: Iterable[str],
                       asset_types: Iterable[str] | None = None,
                       today: date | None = None) -> KnowledgeAsset | None:
    found = find_assets_by_keys(db, tenant_id, keys, asset_types, today)
    return found[0] if found else None


def _grade_variants(product: Product) -> list[str]:
    grade = (product.grade_code or "").strip()
    if not grade:
        return []
    low = grade.lower()
    variants = [low, low.replace(" ", "-"), low.replace("_", "-"), low.replace(" ", "-").replace("_", "-")]
    out: list[str] = []
    for v in variants:
        for suffix in ("-tds", "-datasheet", "-formula", "-formula-doc", "-sop"):
            out.append(v + suffix)
    return out


def resolve_product_asset(db: Session, product: Product, *, preferred_keys: Iterable[str] | None = None,
                          asset_types: Iterable[str] | None = None,
                          today: date | None = None) -> KnowledgeAsset | None:
    """解析产品关联的已批准资料：显式键 → source_asset_id → product_id 关联 → 牌号命名键。"""
    types = tuple(asset_types) if asset_types else None
    keys = [k for k in (preferred_keys or []) if k]
    if keys:
        found = pick_asset_by_keys(db, product.tenant_id, keys, types if types else None, today)
        if found:
            return found
    if product.source_asset_id:
        asset = db.get(KnowledgeAsset, product.source_asset_id)
        if asset and asset.tenant_id == product.tenant_id and asset_is_available(asset, today):
            if types is None or asset.asset_type in types:
                return asset
    assets = published_assets(db, product.tenant_id, types or TDS_TYPES, today)
    linked = [a for a in assets if a.product_id == product.id]
    if linked:
        rank = {"tds": 0, "product_document": 1, "formula_doc": 2, "report": 3, "other": 9}
        linked.sort(key=lambda a: (rank.get(a.asset_type, 5), -a.version_no))
        return linked[0]
    # 牌号命名资产（如 pa66-gf30-tds / pa66-gf30-formula）
    grade_keys = _grade_variants(product)
    candidates = [k for k in grade_keys if k in {a.asset_key for a in assets}]
    for k in candidates:
        for a in assets:
            if a.asset_key == k:
                return a
    return None


def resolve_process_asset(db: Session, product: Product, keys: Iterable[str], *,
                          today: date | None = None) -> KnowledgeAsset | None:
    key_list = [k for k in keys if k]
    found = pick_asset_by_keys(db, product.tenant_id, key_list, None, today)
    if found:
        return found
    # 产品关联的工艺说明
    assets = published_assets(db, product.tenant_id, PROCESS_TYPES, today)
    linked = [a for a in assets if a.product_id == product.id and a.asset_type == "process_sop"]
    if linked:
        return linked[0]
    linked = [a for a in assets if a.product_id == product.id]
    if linked:
        return linked[0]
    # 通用已发布 process_sop（按标题/内容含聚合物与注塑关键词优先）
    sops = [a for a in assets if a.asset_type == "process_sop"]
    if not sops:
        return None
    poly = (product.polymer_code or "").lower()
    scored = []
    for a in sops:
        hay = f"{a.title} {a.asset_key} {a.content_text[:4000]}".lower()
        score = (2 if poly and poly in hay else 0) + (1 if ("注塑" in hay or "injection" in hay) else 0)
        scored.append((score, -a.version_no, a))
    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return scored[0][2]


def resolve_base_formula_asset(db: Session, product: Product, formula_code: str | None = None, *,
                               today: date | None = None) -> KnowledgeAsset | None:
    """解析基准配方/产品资料的已批准证据。"""
    keys = _grade_variants(product)
    keys = [k for k in keys if k.endswith("-formula") or k.endswith("-formula-doc") or k.endswith("_formula")]
    assets = published_assets(db, product.tenant_id, None, today)
    wanted_keys = set(keys)
    for a in assets:
        if a.asset_key in wanted_keys:
            return a
    formula_docs = [a for a in assets if a.asset_type == "formula_doc" and a.product_id == product.id]
    if formula_docs:
        return formula_docs[0]
    grade = (product.grade_code or "").lower()
    poly = (product.polymer_code or "").lower()
    fc = (formula_code or "").lower()
    scored = []
    for a in assets:
        if a.asset_type != "formula_doc":
            continue
        hay = f"{a.title} {a.asset_key} {a.content_text[:6000]}".lower()
        score = 0
        if grade and grade in hay:
            score += 2
        if fc and fc in hay:
            score += 2
        if poly and poly in hay:
            score += 1
        if a.product_id == product.id:
            score += 2
        scored.append((score, -a.version_no, a))
    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    if scored and scored[0][0] > 0:
        return scored[0][2]
    # 回退：产品已批准 TDS（可核验的产品资料）
    return resolve_product_asset(db, product, today=today)


def _normalize_keywords(keywords: Iterable[str]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for kw in keywords or []:
        k = str(kw or "").strip().lower()
        if k and k not in seen:
            seen.add(k)
            out.append(k)
    return out


def _quote_limit(text: str, limit: int = 600) -> str:
    clean = re.sub(r"\s+", " ", text or "").strip()
    if len(clean) <= limit:
        return clean
    return clean[: limit - 1].rstrip() + "…"


def build_quote(db: Session, asset: KnowledgeAsset, keywords: Iterable[str], *,
                allow_first: bool = False, quote_cache: dict | None = None) -> tuple[str | None, str | None]:
    """从资产片段/正文中定位支持性原文，返回 (locator, quote)；无法命中返回 (None, None)。"""
    cache_key = ("quote", asset.id, tuple(_normalize_keywords(keywords)), allow_first)
    if quote_cache is not None and cache_key in quote_cache:
        return quote_cache[cache_key]

    kws = _normalize_keywords(keywords)
    chunks = db.scalars(
        select(KnowledgeChunk).where(KnowledgeChunk.asset_id == asset.id).order_by(KnowledgeChunk.chunk_no)
    ).all()
    best: tuple[int, int, KnowledgeChunk] | None = None
    for chunk in chunks:
        hay = f"{chunk.text or ''} {chunk.locator or ''}".lower()
        score = sum(1 for kw in kws if kw in hay)
        if score > 0 and (best is None or score > best[0]):
            best = (score, chunk.chunk_no, chunk)
    if best is not None:
        chunk = best[2]
        locator = chunk.locator or f"chunk-{chunk.chunk_no}"
        result = (locator, _quote_limit(chunk.text))
        if quote_cache is not None:
            quote_cache[cache_key] = result
        return result

    text = asset.content_text or ""
    if text.strip():
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n|\r\n\r\n|\n", text) if p.strip()]
        if len(paragraphs) <= 1:
            paragraphs = [s.strip() for s in re.split(r"(?<=[。；;.!?])\s+", text) if s.strip()]
        best_p: tuple[int, int, str] | None = None
        for idx, para in enumerate(paragraphs):
            hay = para.lower()
            score = sum(1 for kw in kws if kw in hay)
            if score > 0 and (best_p is None or score > best_p[0]):
                best_p = (score, idx, para)
        if best_p is not None:
            result = (f"正文§{best_p[1] + 1}", _quote_limit(best_p[2]))
            if quote_cache is not None:
                quote_cache[cache_key] = result
            return result
        if allow_first:
            result = ("正文§1", _quote_limit(text))
            if quote_cache is not None:
                quote_cache[cache_key] = result
            return result

    if allow_first and chunks:
        chunk = chunks[0]
        result = (chunk.locator or f"chunk-{chunk.chunk_no}", _quote_limit(chunk.text))
        if quote_cache is not None:
            quote_cache[cache_key] = result
        return result
    if allow_first and not text.strip():
        # 没有任何原文可引用时，不以资产标题伪造原文
        if quote_cache is not None:
            quote_cache[cache_key] = (None, None)
        return None, None
    if quote_cache is not None:
        quote_cache[cache_key] = (None, None)
    return None, None


def make_evidence_request(asset: KnowledgeAsset, *, kind: str, claim: str, locator: str, quote: str,
                          confidence: str = "medium", evidence_level: str | None = None,
                          change_index: int | None = None, url: str | None = None,
                          captured_at: datetime | None = None) -> dict[str, Any]:
    safe_url = ""
    candidate_url = url if url is not None else (asset.source_uri or "")
    if isinstance(candidate_url, str) and re.match(r"^https?://", candidate_url.strip(), re.I):
        safe_url = candidate_url.strip()
    return {
        "kind": kind,
        "asset_id": asset.id,
        "asset_key": asset.asset_key,
        "asset_version": asset.version_no,
        "asset_type": asset.asset_type,
        "locator": locator,
        "claim": claim,
        "evidence_level": evidence_level or asset_level(asset),
        "confidence": confidence,
        "quote": quote,
        "quote_hash": sha256_text(quote),
        "url": safe_url,
        "captured_at": captured_at or utcnow(),
        "change_index": change_index,
    }


def find_r3_assets(db: Session, tenant_id: str, terms: Iterable[str], *, today: date | None = None,
                   limit: int = 3) -> list[KnowledgeAsset]:
    """R3 探索：在已发布 patent/literature/standard/process_sop 中按关键词打分召回。"""
    assets = published_assets(db, tenant_id, ("patent", "literature", "standard", "process_sop"), today)
    clean_terms = []
    seen: set[str] = set()
    for t in terms:
        s = str(t or "").strip().lower()
        if len(s) >= 2 and s not in seen:
            seen.add(s)
            clean_terms.append(s)
    scored = []
    for a in assets:
        title = (a.title or "").lower()
        tags = " ".join(str(x) for x in (a.tags_json or [])).lower()
        body = (a.content_text or "")[:12000].lower()
        key = (a.asset_key or "").lower()
        score = 0.0
        matched = 0
        for term in clean_terms:
            hit = False
            if term in title:
                score += 3.0
                hit = True
            if term in tags or term in key:
                score += 2.0
                hit = True
            if term in body:
                score += 1.0
                hit = True
            if hit:
                matched += 1
        if score <= 0:
            continue
        if a.asset_type in ("patent", "literature"):
            score *= 1.2
        elif a.asset_type == "standard":
            score *= 1.1
        scored.append((score, matched, -a.version_no, a))
    scored.sort(key=lambda x: (x[0], x[1], x[2]), reverse=True)
    return [row[3] for row in scored[:limit]]


def asset_metadata(asset: KnowledgeAsset) -> dict[str, Any]:
    return {
        "id": asset.id,
        "asset_key": asset.asset_key,
        "title": asset.title,
        "asset_type": asset.asset_type,
        "asset_type_label": ASSET_TYPE_LABELS.get(asset.asset_type, asset.asset_type),
        "version_no": asset.version_no,
        "license": asset.license or "",
        "source_type": asset.source_type or "",
        "source_uri": asset.source_uri or "",
        "status": asset.status,
        "classification": asset.classification,
    }
