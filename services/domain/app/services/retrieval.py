"""本地已发布证据检索 + 可选 WeKnora 混合检索（端口在 weknora.py）。

安全边界：
- 权限/密级/有效期过滤发生在召回与打分之前；未授权资产不参与打分、不进入结果、不进入审计明细。
- 本地结果是权威证据；WeKnora 命中必须能映射回本地已发布、当前用户可见的资产片段，否则丢弃。
- 未配置/禁用/不可达/空索引/无法映射时显式 degraded，并回退本地证据；绝不编造引用。
"""
from __future__ import annotations

import logging
import math
import re
import time
from functools import lru_cache
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import UserContext
from ..constants import (
    ASSET_TYPE_LABELS,
    KA_PUBLISHED,
    ROLE_ADMIN,
    ROLE_ENGINEER,
    ROLE_KNOWLEDGE,
    ROLE_PROCESS,
    ROLE_QUALITY,
    ROLE_SALES,
    ROLE_VIEWER,
)
from ..db_types import utcnow
from ..models import KnowledgeAsset, KnowledgeChunk
from ..security import sha256_text
from .audit import write_audit
from .weknora import get_adapter, load_config

logger = logging.getLogger("xiaosu.retrieval")

REVIEW_ROLES = {ROLE_ADMIN, ROLE_KNOWLEDGE, ROLE_QUALITY}
CONFIDENTIAL_ROLES = {ROLE_ADMIN, ROLE_ENGINEER, ROLE_PROCESS, ROLE_QUALITY, ROLE_KNOWLEDGE}
RESTRICTED_ROLES = {ROLE_ADMIN, ROLE_QUALITY, ROLE_KNOWLEDGE}
ALL_ROLES = {ROLE_ADMIN, ROLE_SALES, ROLE_ENGINEER, ROLE_PROCESS, ROLE_QUALITY, ROLE_KNOWLEDGE, ROLE_VIEWER}


# ---------------------------------------------------------------- 访问控制（召回前过滤）
def _acl_roles(asset: KnowledgeAsset) -> list[str]:
    acl = asset.acl_json if isinstance(asset.acl_json, dict) else {}
    roles = acl.get("roles") if isinstance(acl, dict) else None
    if roles is None:
        roles = acl.get("acl_roles") if isinstance(acl, dict) else None
    if isinstance(roles, str):
        roles = [part.strip() for part in re.split(r"[,，;；\n]", roles) if part.strip()]
    if isinstance(roles, (list, tuple, set)):
        return [str(role).strip() for role in roles if str(role).strip()]
    return []


def can_access_asset(user: UserContext | None, asset: KnowledgeAsset | None) -> bool:
    """租户 + 密级 + ACL 访问判定（不检查状态/有效期）。

    - 显式 acl roles 非空：仅列表角色 + admin + 上传人可见（roles 含 "*" 表示全部角色）。
    - 否则按密级：public/internal 所有已认证用户；confidential 为 admin/engineer/process/quality/knowledge_admin；
      restricted 为 admin/quality/knowledge_admin；上传人始终可见自己的资产。
    """
    if user is None or asset is None:
        return False
    if getattr(asset, "tenant_id", None) and asset.tenant_id != user.tenant_id:
        return False
    if user.role == ROLE_ADMIN:
        return True
    if asset.uploaded_by and asset.uploaded_by == user.id:
        return True
    roles = _acl_roles(asset)
    if roles:
        return "*" in roles or user.role in roles
    classification = (asset.classification or "internal").strip().lower()
    if classification in {"public", "internal", ""}:
        return True
    if classification == "confidential":
        return user.role in CONFIDENTIAL_ROLES
    if classification == "restricted":
        return user.role in RESTRICTED_ROLES
    return False


def is_effective(asset: KnowledgeAsset, today=None) -> bool:
    """已发布且处于有效期内（valid_from <= today <= valid_to）。"""
    if asset is None or asset.status != KA_PUBLISHED:
        return False
    from datetime import date as _date

    current = today or _date.today()
    if asset.valid_from is not None and asset.valid_from > current:
        return False
    if asset.valid_to is not None and asset.valid_to < current:
        return False
    return True


def can_view_asset(user: UserContext, asset: KnowledgeAsset) -> bool:
    """知识库列表/统计/详情可见性：审核角色（admin/knowledge/quality）可见全部；其他仅 published+有效+ACL。"""
    if asset is None or user is None:
        return False
    if asset.tenant_id != user.tenant_id:
        return False
    if user.role in REVIEW_ROLES:
        return True
    return is_effective(asset) and can_access_asset(user, asset)


def can_retrieve_asset(user: UserContext, asset: KnowledgeAsset) -> bool:
    """检索可见性：仅 published + 有效 + ACL。"""
    return is_effective(asset) and can_access_asset(user, asset)


# ---------------------------------------------------------------- 分词
_ASCII_TOKEN_RE = re.compile(r"[a-zA-Z0-9]+(?:[._/\-+][a-zA-Z0-9]+)*")
_ASCII_PHRASE_RE = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._/\-+]*(?:[ \t]+[a-zA-Z0-9][a-zA-Z0-9._/\-+]*)+")
_CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")

_STOPWORDS = frozenset(
    """
    的 了 和 与 及 或 是 在 为 对 中 后 时 下 上 有 会 能 可 可以 请 吗 呢 吧 啊 我 我们 你 您 他 她 它 这 那 这个 那个
    哪些 哪个 什么 怎么 怎样 如何 多少 几个 是否 能否 为什么 为何 以及 分别 请问 告诉 查询 一下 帮我 需要 应该 应 该
    关于 对于 通过 进行 使用 时候 之后 之前 其 之 等 被 把 让 给 到 从 以 而 并 且 也 都 就 还 又 再 很 更 最 不 没 没有
    未 无 一个 一种 适合 属于 作为 能否 能否 有没有 应如何 怎样 哪些 什么 为什么
    the a an is are was were be been being of and or to in on at for with by from as what how which who whom when where why
    does do did can could should would will shall may might about into over under than then this that these those it its
    their there here have has had not no yes
    """.split()
)
_PARTICLE_CHARS = set("的了和与及或是在为中后有能可请吗呢吧啊我你他她它这那")


@lru_cache(maxsize=1)
def _jieba_module():
    try:
        import jieba  # type: ignore

        jieba.setLogLevel(logging.ERROR)
        return jieba
    except Exception:  # pragma: no cover - 依赖缺失时的降级
        return None


def _add_term(weights: dict[str, float], term: str, weight: float) -> None:
    term = term.strip().lower()
    if not term or term in _STOPWORDS:
        return
    if term.isascii():
        if len(term) < 2 and not term.isdigit():
            return
        if len(term) == 1 and term.isdigit():
            return
    weights[term] = max(weights.get(term, 0.0), weight)


def tokenize_query(query: str) -> tuple[dict[str, float], list[str]]:
    """抽取查询词项权重与英文短语。中文用 jieba（缺失时 bigram 降级），英文按编号/型号切分。"""
    text = (query or "").strip().lower()
    weights: dict[str, float] = {}
    phrases: list[str] = []

    ascii_matches = list(_ASCII_TOKEN_RE.finditer(text))
    for match in ascii_matches:
        token = match.group(0)
        _add_term(weights, token, 1.0)
        if not token.replace(".", "", 1).isdigit():
            for part in re.split(r"[._/\-+]", token):
                if part and part != token:
                    if part.isdigit() and len(part) < 2:
                        continue
                    _add_term(weights, part, 0.55)

    # 英文/型号短语（如 "ul 94 v-0"、"pa66-gf30 hf"）
    for match in _ASCII_PHRASE_RE.finditer(text):
        tokens = [t for t in match.group(0).split() if t]
        if len(tokens) < 2:
            continue
        if all(t in _STOPWORDS for t in tokens):
            continue
        for start in range(len(tokens)):
            for end in range(start + 2, min(len(tokens), start + 4) + 1):
                seq = tokens[start:end]
                if all(t in _STOPWORDS for t in seq):
                    continue
                phrase = " ".join(seq)
                if phrase not in phrases:
                    phrases.append(phrase)

    for match in _CJK_RUN_RE.finditer(text):
        run = match.group(0)
        jieba = _jieba_module()
        words: list[str] = []
        if jieba is not None:
            try:
                words = [w.strip() for w in jieba.lcut(run, cut_all=False) if w.strip()]
            except Exception:  # pragma: no cover
                words = []
        if not words:
            if len(run) == 1:
                words = [run]
            else:
                words = [run[i:i + 2] for i in range(len(run) - 1)]
        for word in words:
            if len(word) >= 2 and word not in _STOPWORDS:
                _add_term(weights, word, 1.0)
            elif len(word) == 1 and len(run) == 1 and word not in _STOPWORDS:
                _add_term(weights, word, 0.6)
        # 二字 n-gram 提升召回（低权重），过滤纯虚词组合
        for i in range(len(run) - 1):
            bigram = run[i:i + 2]
            if bigram in _STOPWORDS:
                continue
            if all(ch in _PARTICLE_CHARS for ch in bigram):
                continue
            _add_term(weights, bigram, 0.35)
    return weights, phrases


@lru_cache(maxsize=4096)
def _ascii_pattern(term: str) -> re.Pattern:
    return re.compile(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])")


def _count_term(term: str, text_lower: str) -> int:
    if not text_lower:
        return 0
    if term.isascii():
        return len(_ascii_pattern(term).findall(text_lower))
    return text_lower.count(term)


# ---------------------------------------------------------------- 本地 BM25 风格检索
def _load_allowed(db: Session, user: UserContext, *, asset_types=None, classification=None, product_id=None):
    stmt = select(KnowledgeAsset).where(
        KnowledgeAsset.tenant_id == user.tenant_id,
        KnowledgeAsset.status == KA_PUBLISHED,
    )
    types = [t.strip() for t in asset_types if str(t).strip()] if asset_types else []
    if types:
        stmt = stmt.where(KnowledgeAsset.asset_type.in_(types))
    if classification:
        stmt = stmt.where(KnowledgeAsset.classification == classification)
    if product_id:
        stmt = stmt.where(KnowledgeAsset.product_id == product_id)
    assets = [a for a in db.scalars(stmt).all() if can_retrieve_asset(user, a)]
    chunks_by_asset: dict[str, list[KnowledgeChunk]] = {}
    if assets:
        chunk_rows = db.scalars(
            select(KnowledgeChunk)
            .where(KnowledgeChunk.asset_id.in_([a.id for a in assets]))
            .order_by(KnowledgeChunk.asset_id.asc(), KnowledgeChunk.chunk_no.asc())
        ).all()
        for chunk in chunk_rows:
            chunks_by_asset.setdefault(chunk.asset_id, []).append(chunk)
    return assets, chunks_by_asset


def _result_dict(asset: KnowledgeAsset, chunk: KnowledgeChunk, raw_score: float, *, source: str, sources: list[str]) -> dict[str, Any]:
    text = chunk.text or ""
    return {
        "asset_id": asset.id,
        "asset_key": asset.asset_key,
        "title": asset.title,
        "asset_type": asset.asset_type,
        "asset_type_label": ASSET_TYPE_LABELS.get(asset.asset_type, asset.asset_type),
        "version_no": asset.version_no,
        "classification": asset.classification,
        "product_id": asset.product_id,
        "locator": chunk.locator,
        "chunk_no": chunk.chunk_no,
        "text": text,
        "quote": text,
        "quote_hash": chunk.content_hash or sha256_text(text),
        "score": raw_score,
        "source": source,
        "sources": list(sources),
        "_score": raw_score,
    }


def _local_search(
    assets: list[KnowledgeAsset],
    chunks_by_asset: dict[str, list[KnowledgeChunk]],
    query: str,
) -> list[dict[str, Any]]:
    terms, phrases = tokenize_query(query)
    if not terms and not phrases:
        return []
    corpus: list[dict[str, Any]] = []
    for asset in assets:
        for chunk in chunks_by_asset.get(asset.id, []):
            text = (chunk.text or "").strip()
            if not text:
                continue
            first_line = text.splitlines()[0] if text.splitlines() else ""
            heading = first_line.lstrip("#").strip() if first_line.lstrip().startswith("#") else ""
            corpus.append({
                "asset": asset,
                "chunk": chunk,
                "lower": text.lower(),
                "heading": heading.lower(),
                "dl": max(1, len(text)),
            })
    if not corpus:
        return []
    n_docs = len(corpus)
    avgdl = sum(item["dl"] for item in corpus) / n_docs
    term_list = list(terms.items())
    chunk_counts: list[dict[str, int]] = []
    df: dict[str, int] = {term: 0 for term in terms}
    for item in corpus:
        counts: dict[str, int] = {}
        for term, _weight in term_list:
            count = _count_term(term, item["lower"])
            counts[term] = count
            if count:
                df[term] += 1
        chunk_counts.append(counts)
    idf = {
        term: math.log(1.0 + (n_docs - df[term] + 0.5) / (df[term] + 0.5))
        for term in terms
    }

    # 标题/标签/资产类型/文件名加权（3x 意图）
    title_bonus: dict[str, float] = {}
    for asset in assets:
        title_text = " ".join([
            asset.title or "",
            asset.asset_key or "",
            " ".join(str(t) for t in (asset.tags_json or [])),
            asset.original_filename or "",
            ASSET_TYPE_LABELS.get(asset.asset_type, ""),
        ]).lower()
        bonus = 0.0
        for term, weight in term_list:
            if _count_term(term, title_text):
                bonus += idf[term] * weight
        for phrase in phrases:
            if _count_term(phrase, title_text):
                bonus += 0.6
        title_bonus[asset.id] = bonus

    k1 = 1.4
    b = 0.7
    scored: list[tuple[float, dict[str, Any]]] = []
    for index, item in enumerate(corpus):
        score = 0.0
        for term, weight in term_list:
            tf = chunk_counts[index][term]
            if tf:
                denom = tf + k1 * (1.0 - b + b * item["dl"] / avgdl)
                score += idf[term] * weight * (tf * (k1 + 1.0)) / denom
        # 章节标题命中加权
        for term, weight in term_list:
            if item["heading"] and _count_term(term, item["heading"]):
                score += 0.35 * idf[term] * weight
        # 标题/标签/类型加权
        score += 0.65 * title_bonus.get(item["asset"].id, 0.0)
        # 精确短语/编号加权（如 "UL 94 V-0"、"PA66-GF30 HF"）
        for phrase in phrases:
            occurrences = _count_term(phrase, item["lower"])
            if occurrences:
                score += 1.1 + 0.35 * min(occurrences, 3) * (len(phrase.split()) - 1)
        if score > 0:
            scored.append((score, item))
    if not scored:
        return []
    scored.sort(key=lambda pair: (-pair[0], pair[1]["asset"].asset_key, pair[1]["chunk"].chunk_no))
    results = [
        _result_dict(item["asset"], item["chunk"], score, source="local", sources=["local"])
        for score, item in scored
    ]
    _normalize_scores(results)
    return results


def _normalize_scores(results: list[dict[str, Any]]) -> None:
    if not results:
        return
    max_score = max(float(r.get("score") or 0.0) for r in results)
    for result in results:
        raw = float(result.get("score") or 0.0)
        result["score"] = round(raw / max_score, 4) if max_score > 0 else 0.0


# ---------------------------------------------------------------- WeKnora 命中映射与合并
def _match_remote_chunk(chunks: list[KnowledgeChunk], text: str, locator: str) -> KnowledgeChunk | None:
    normalized = (text or "").strip()
    if not normalized or not chunks:
        return None
    text_hash = sha256_text(normalized)
    for chunk in chunks:
        if chunk.content_hash and chunk.content_hash == text_hash:
            return chunk
    for chunk in chunks:
        if (chunk.text or "").strip() == normalized:
            return chunk
    if locator:
        for chunk in chunks:
            if chunk.locator == locator:
                return chunk
    for chunk in chunks:
        chunk_text = (chunk.text or "").strip()
        if chunk_text and (normalized in chunk_text or chunk_text in normalized):
            return chunk
    # 远端可能截断/清洗过文本：用首段稳定匹配
    for chunk in chunks:
        chunk_text = (chunk.text or "").strip()
        if len(chunk_text) >= 24 and normalized[:24] in chunk_text:
            return chunk
    return None


def _map_remote_hits(
    remote_items: list[dict[str, Any]],
    assets: list[KnowledgeAsset],
    chunks_by_asset: dict[str, list[KnowledgeChunk]],
) -> tuple[list[dict[str, Any]], int]:
    by_doc_id = {a.weknora_doc_id: a for a in assets if a.weknora_doc_id}
    mapped: dict[tuple[str, int], dict[str, Any]] = {}
    unmapped = 0
    for item in remote_items:
        doc_id = str(item.get("doc_id") or "").strip()
        asset = by_doc_id.get(doc_id)
        if asset is None:
            unmapped += 1
            continue
        chunk = _match_remote_chunk(
            chunks_by_asset.get(asset.id, []), str(item.get("text") or ""), str(item.get("locator") or "")
        )
        if chunk is None:
            unmapped += 1
            continue
        score = float(item.get("score") or 0.0)
        key = (asset.id, int(chunk.chunk_no))
        existing = mapped.get(key)
        if existing is not None:
            if score > existing["_score"]:
                existing["_score"] = score
                existing["score"] = score
            continue
        result = _result_dict(asset, chunk, score, source="weknora", sources=["weknora"])
        mapped[key] = result
    return list(mapped.values()), unmapped


def _merge_results(local: list[dict[str, Any]], remote: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged: dict[tuple[str, int], dict[str, Any]] = {}
    for result in local:
        key = (result["asset_id"], int(result["chunk_no"]))
        merged[key] = result
    for result in remote:
        key = (result["asset_id"], int(result["chunk_no"]))
        if key in merged:
            existing = merged[key]
            existing["sources"] = sorted(set(existing.get("sources", [])) | set(result.get("sources", [])))
            existing["source"] = "local+weknora"
            existing["_remote_score"] = result["score"]
        else:
            merged[key] = result
    for result in merged.values():
        local_score = float(result.get("_score") or 0.0) if result.get("source") != "weknora" else 0.0
        remote_score = float(result.get("_remote_score") or (result.get("_score") if result.get("source") == "weknora" else 0.0) or 0.0)
        combined = max(local_score, remote_score)
        if local_score > 0 and remote_score > 0:
            combined += 0.08
        result["score"] = combined
    results = sorted(
        merged.values(),
        key=lambda r: (-float(r.get("score") or 0.0), r.get("asset_key", ""), int(r.get("chunk_no") or 0)),
    )
    _normalize_scores(results)
    for result in results:
        for key in ("_score", "_remote_score"):
            result.pop(key, None)
    return results


# ---------------------------------------------------------------- 对外检索入口
def _notice_for(results: list[dict[str, Any]], engine: str, degraded: bool, mock: bool) -> str:
    if not results:
        return "未检索到已发布证据"
    if engine == "local":
        return "当前为本地证据模式：仅返回本地已发布、有效且当前账号可见的知识片段。"
    if mock:
        return "WeKnora Mock 模式下以本地已发布证据为权威来源；未伪造外部命中。"
    return "已合并 WeKnora 与本地已发布证据；引用以资产版本 + 原文定位为准，请核对原文。"


def search_knowledge(
    db: Session,
    user: UserContext,
    query: str,
    *,
    top_k: int = 5,
    asset_types: list[str] | None = None,
    classification: str | None = None,
    product_id: str | None = None,
    record_audit: bool = False,
) -> dict[str, Any]:
    """混合检索：本地 BM25 风格召回 + 可选 WeKnora 合并；显式降级，不编造引用。"""
    started = time.perf_counter()
    top_k = max(1, min(20, int(top_k or 5)))
    assets, chunks_by_asset = _load_allowed(
        db, user, asset_types=asset_types, classification=classification, product_id=product_id
    )
    local_results = _local_search(assets, chunks_by_asset, query)

    adapter = get_adapter(db, user.tenant_id)
    cfg = adapter.config
    engine = "local"
    degraded = False
    reason = ""
    remote_mapped = 0
    remote_unmapped = 0
    remote_raw_count = 0
    mock = bool(cfg.mock)

    if not adapter.config.active:
        degraded = True
        if not cfg.configured:
            reason = "WeKnora 未配置，使用本地已发布证据检索（非外部/混合检索）"
        elif not cfg.enabled:
            reason = "WeKnora 已禁用，使用本地已发布证据检索（非外部/混合检索）"
        else:
            reason = "WeKnora 不可用，使用本地已发布证据检索（非外部/混合检索）"
    else:
        try:
            response = adapter.search(query, top_k=max(top_k, 10), filters={
                "asset_types": asset_types or [], "classification": classification, "product_id": product_id,
            })
        except Exception as exc:  # 适配器内部已有兜底，此处再防御一次
            logger.warning("WeKnora search adapter failed: %s", type(exc).__name__)
            response = {"ok": False, "items": [], "message": f"适配器异常（{type(exc).__name__}）"}
        if not response.get("ok"):
            degraded = True
            engine = "local"
            message = str(response.get("message") or "未知错误")
            reason = f"WeKnora 检索不可用：{message}；已降级为本地已发布证据检索"
        else:
            remote_items = response.get("items") or []
            remote_raw_count = len(remote_items)
            remote_hits, remote_unmapped = _map_remote_hits(remote_items, assets, chunks_by_asset)
            _normalize_scores(remote_hits)
            remote_mapped = len(remote_hits)
            if remote_hits:
                local_results = _merge_results(local_results, remote_hits)
                engine = "weknora+local"
                degraded = False
            elif cfg.mock:
                # Mock 模式：适配器工作正常但未接入外部索引；不把 empty mock 视为故障
                engine = "weknora+local"
                degraded = False
                reason = ""
            else:
                degraded = True
                engine = "local"
                if remote_raw_count == 0:
                    reason = "WeKnora 索引为空或未返回结果，已降级为本地已发布证据检索"
                else:
                    reason = "WeKnora 返回结果无法映射到本地已发布资产片段（索引可能过期或为空），已降级为本地已发布证据检索"

    for result in local_results:
        result.pop("_score", None)
        result.pop("_remote_score", None)
    final_results = local_results[:top_k]
    took_ms = round((time.perf_counter() - started) * 1000.0, 2)
    notice = _notice_for(final_results, engine, degraded, mock)
    if record_audit:
        write_audit(
            db,
            actor=user,
            action="knowledge.search",
            object_type="knowledge_search",
            object_id=None,
            summary=f"知识检索：{query[:80]}",
            detail={
                "query": query[:300],
                "top_k": top_k,
                "asset_types": asset_types or [],
                "classification": classification,
                "product_id": product_id,
                "engine": engine,
                "degraded": degraded,
                "reason": reason,
                "result_count": len(final_results),
                "result_asset_ids": [r["asset_id"] for r in final_results],
                "remote_mapped": remote_mapped,
                "remote_raw": remote_raw_count,
                "took_ms": took_ms,
            },
            tenant_id=user.tenant_id,
        )
        db.commit()
    return {
        "query": query,
        "engine": engine,
        "degraded": degraded,
        "reason": reason,
        "took_ms": took_ms,
        "results": final_results,
        "notice": notice,
        "top_k": top_k,
        "remote_count": remote_mapped,
        "remote_raw_count": remote_raw_count,
        "remote_unmapped": remote_unmapped,
        "allowed_asset_count": len(assets),
        "adapter": cfg.mode,
        "mock": mock,
        "filters": {
            "asset_types": asset_types or [],
            "classification": classification,
            "product_id": product_id,
        },
        "searched_at": utcnow(),
    }


__all__ = [
    "can_access_asset",
    "can_view_asset",
    "can_retrieve_asset",
    "is_effective",
    "tokenize_query",
    "search_knowledge",
    "REVIEW_ROLES",
    "CONFIDENTIAL_ROLES",
    "RESTRICTED_ROLES",
]
