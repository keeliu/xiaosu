"""知识资产服务：上传/解析/切片/哈希、版本与状态机、审核发布、退役回滚、同步、概览与评测。"""
from __future__ import annotations

import json
import math
import re
import unicodedata
from datetime import date, datetime, time, timedelta, timezone
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..auth import UserContext, user_can
from ..config import get_settings
from ..constants import (
    ALL_ROLES,
    ASSET_TYPE_LABELS,
    CLASSIFICATIONS,
    HIGH_RISK_ASSET_TYPES,
    HIGH_RISK_CLASSIFICATIONS,
    KA_APPROVED,
    KA_ARCHIVED,
    KA_EXTRACTED,
    KA_EXPIRED,
    KA_PENDING_REVIEW,
    KA_PUBLISHED,
    KA_RECEIVED,
    KA_REJECTED,
    KA_RETIRED,
    KA_RETRIEVAL_BLOCKED,
    KA_STATUS_LABELS,
    KA_SUPERSEDED,
    ROLE_ADMIN,
    ROLE_KNOWLEDGE,
)
from ..db_types import utcnow
from ..errors import AppError, conflict, forbidden, not_found, validation_error
from ..models import (
    Approval,
    EvidenceRef,
    KnowledgeAsset,
    KnowledgeChunk,
    KnowledgeEvalCase,
    KnowledgeEvalRun,
    Product,
    SystemSetting,
    User,
)
from ..security import parse_date, sha256_bytes, sha256_text
from ..storage import get_storage
from .audit import record_approval, write_audit
from .knowledge_parsing import build_chunks, parse_document, validate_upload
from .retrieval import (
    REVIEW_ROLES,
    _acl_roles,
    can_access_asset,
    can_retrieve_asset,
    can_view_asset,
    is_effective,
    search_knowledge,
)
from . import weknora

# 解析失败状态（基础 constants 未定义；与前端 KA_STATUS.failed=解析失败 对齐）
KA_FAILED = "failed"
KA_LABELS = dict(KA_STATUS_LABELS)
KA_LABELS[KA_FAILED] = "解析失败"

SYNC_LABELS = {
    "local_only": "本地证据（未同步 WeKnora）",
    "pending": "待同步 WeKnora",
    "synced": "已同步 WeKnora",
    "failed": "同步失败",
    "retired": "已退役并移除索引映射",
    "delete_failed": "远端索引映射移除失败",
}
UNKNOWN_LICENSES = {"", "unknown", "n/a", "na", "none", "tbd", "不明", "待确认", "未提供", "无"}
TAB_STATUS_ALIASES = {"approved", "retired", "rejected", "retrieval_blocked", "superseded", "archived", "received", "parsing", "extracted", "pending_review"}


# ---------------------------------------------------------------- 通用辅助
def _audit(
    db: Session,
    actor: UserContext,
    action: str,
    object_id: str | None,
    *,
    version: str | int | None = None,
    summary: str = "",
    detail: dict[str, Any] | None = None,
    result: str = "success",
    object_type: str = "knowledge_asset",
) -> None:
    write_audit(
        db,
        actor=actor,
        action=action,
        object_type=object_type,
        object_id=object_id,
        object_version=version,
        result=result,
        summary=summary,
        detail=detail or {},
        tenant_id=actor.tenant_id,
    )


def _require(actor: UserContext, permission: str) -> None:
    if not user_can(actor, permission):
        raise forbidden(f"权限不足：需要 {permission}")


def _text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _asset_label(status: str) -> str:
    return KA_LABELS.get(status, status)


def _is_high_risk(asset: KnowledgeAsset) -> bool:
    return (asset.classification or "").lower() in HIGH_RISK_CLASSIFICATIONS or asset.asset_type in HIGH_RISK_ASSET_TYPES


def _high_risk_review_gate(asset: KnowledgeAsset) -> bool:
    """高风险/高密级资产必须至少两名不同人员：上传人与审核人不同且均非空。"""
    if not _is_high_risk(asset):
        return True
    return bool(asset.uploaded_by and asset.reviewed_by and asset.reviewed_by != asset.uploaded_by)


def _parse_tags(raw: Any) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, (list, tuple)):
        values = [str(item).strip() for item in raw]
    else:
        text = str(raw).strip()
        if not text:
            return []
        values: list[str] = []
        if text.startswith("["):
            try:
                parsed = json.loads(text)
                if isinstance(parsed, list):
                    values = [str(item).strip() for item in parsed]
                else:
                    values = [text]
            except ValueError:
                values = re.split(r"[,，;；\n]", text)
        else:
            values = re.split(r"[,，;；\n]", text)
    result: list[str] = []
    for value in values:
        value = _text(value)
        if value and value not in result:
            result.append(value[:80])
    if len(result) > 50:
        raise validation_error("tags 最多 50 个", errors=[{"field": "tags", "reason": "最多 50 个标签"}])
    return result


def _parse_acl_roles(raw: Any) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, (list, tuple)):
        values = [str(item).strip() for item in raw]
    else:
        text = str(raw).strip()
        if not text:
            return []
        values = []
        if text.startswith("["):
            try:
                parsed = json.loads(text)
                if isinstance(parsed, list):
                    values = [str(item).strip() for item in parsed]
                else:
                    values = [text]
            except ValueError:
                values = re.split(r"[,，;；\n]", text)
        else:
            values = re.split(r"[,，;；\n]", text)
    roles: list[str] = []
    for role in values:
        role = _text(role)
        if not role:
            continue
        if role != "*" and role not in ALL_ROLES:
            raise validation_error(
                f"未知的访问角色：{role}",
                errors=[{"field": "acl_roles", "reason": f"未知角色 {role}", "allowed": sorted(ALL_ROLES) + ["*"]}],
            )
        if role not in roles:
            roles.append(role)
    return roles


def _parse_json_object(raw: Any, field: str) -> dict[str, Any]:
    if raw is None or raw == "":
        return {}
    if isinstance(raw, dict):
        return dict(raw)
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except ValueError:
            raise validation_error(f"{field} 必须为 JSON 对象", errors=[{"field": field, "reason": "JSON 格式无效"}])
        if not isinstance(parsed, dict):
            raise validation_error(f"{field} 必须为 JSON 对象", errors=[{"field": field, "reason": "必须为对象"}])
        return parsed
    raise validation_error(f"{field} 必须为 JSON 对象", errors=[{"field": field, "reason": "必须为对象"}])


def _parse_date_opt(value: Any, field: str) -> date | None:
    if value is None or value == "":
        return None
    parsed = parse_date(value)
    if parsed is None:
        raise validation_error(f"{field} 日期格式无效", errors=[{"field": field, "reason": "应为 YYYY-MM-DD"}])
    return parsed


def _parse_datetime_opt(value: Any, field: str) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    text = str(value).strip()
    try:
        if len(text) <= 10:
            day = date.fromisoformat(text)
            return datetime.combine(day, time.min, tzinfo=timezone.utc)
        normalized = text.replace("Z", "+00:00")
        parsed = datetime.fromisoformat(normalized)
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except ValueError:
        raise validation_error(
            f"{field} 时间格式无效", errors=[{"field": field, "reason": "应为 ISO 日期/时间"}]
        )


def _slugify(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text or "").strip().lower()
    normalized = re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "-", normalized)
    normalized = re.sub(r"-{2,}", "-", normalized).strip("-")
    return normalized[:120]


def _derive_asset_key(title: str, content_hash: str) -> str:
    key = _slugify(title)
    if key:
        return key
    return "asset-" + (content_hash or "unknown")[:10]


def _user_names(db: Session, ids: set[str | None]) -> dict[str, str]:
    clean = {str(item) for item in ids if item}
    if not clean:
        return {}
    rows = db.scalars(select(User).where(User.id.in_(clean))).all()
    return {user.id: user.name for user in rows}


def _next_version(db: Session, asset_key: str) -> int:
    current = db.scalar(select(func.max(KnowledgeAsset.version_no)).where(KnowledgeAsset.asset_key == asset_key))
    return int(current or 0) + 1


def _load_asset(db: Session, user: UserContext, asset_id: str) -> KnowledgeAsset:
    asset = db.get(KnowledgeAsset, asset_id) if asset_id else None
    if asset is None or asset.tenant_id != user.tenant_id:
        raise not_found("知识资产", asset_id)
    return asset


def _chunks_for_asset(db: Session, asset_id: str) -> list[KnowledgeChunk]:
    return list(
        db.scalars(
            select(KnowledgeChunk).where(KnowledgeChunk.asset_id == asset_id).order_by(KnowledgeChunk.chunk_no.asc())
        ).all()
    )


def _approval_rows(db: Session, asset: KnowledgeAsset) -> list[Approval]:
    return list(
        db.scalars(
            select(Approval).where(
                Approval.tenant_id == asset.tenant_id,
                Approval.target_type == "knowledge_asset",
                Approval.target_id == asset.id,
            ).order_by(Approval.created_at.asc())
        ).all()
    )


# ---------------------------------------------------------------- 序列化
def _serialize_summary(asset: KnowledgeAsset, names: dict[str, str], *, product_name: str | None = None) -> dict[str, Any]:
    meta = asset.metadata_json if isinstance(asset.metadata_json, dict) else {}
    return {
        "id": asset.id,
        "asset_key": asset.asset_key,
        "title": asset.title,
        "asset_type": asset.asset_type,
        "asset_type_label": ASSET_TYPE_LABELS.get(asset.asset_type, asset.asset_type),
        "version_no": asset.version_no,
        "status": asset.status,
        "status_label": _asset_label(asset.status),
        "classification": asset.classification,
        "classification_label": CLASSIFICATIONS.get(asset.classification, asset.classification),
        "sync_status": asset.sync_status or "local_only",
        "sync_status_label": SYNC_LABELS.get(asset.sync_status or "local_only", asset.sync_status or ""),
        "weknora_doc_id": asset.weknora_doc_id,
        "indexed_at": asset.indexed_at,
        "valid_from": asset.valid_from,
        "valid_to": asset.valid_to,
        "uploaded_by": asset.uploaded_by,
        "uploaded_by_name": names.get(asset.uploaded_by or "", ""),
        "reviewed_by": asset.reviewed_by,
        "reviewed_by_name": names.get(asset.reviewed_by or "", ""),
        "published_by": asset.published_by,
        "published_by_name": names.get(asset.published_by or "", ""),
        "published_at": asset.published_at,
        "updated_at": asset.updated_at,
        "created_at": asset.created_at,
        "content_hash": asset.content_hash,
        "license": asset.license or "",
        "tags": list(asset.tags_json or []),
        "product_id": asset.product_id,
        "product_name": product_name,
        "is_demo": bool(asset.is_demo),
        "original_filename": asset.original_filename or "",
        "mime": asset.mime or "",
        "size": asset.size or 0,
        "source_type": asset.source_type or "upload",
        "source_url": asset.source_uri or _text(meta.get("source_url")),
        "source_uri": asset.source_uri or "",
        "supersedes_id": asset.supersedes_id,
        "superseded_by_id": asset.superseded_by_id,
        "parse_error": _text(meta.get("parse_error")),
        "parse_warnings": list((meta.get("parse") or {}).get("warnings") or []) if isinstance(meta.get("parse"), dict) else [],
        "is_effective": is_effective(asset),
        "is_high_risk": _is_high_risk(asset),
    }


def _publish_blockers(db: Session, asset: KnowledgeAsset) -> list[dict[str, str]]:
    """发布前元数据/内容完整性校验（不含状态流转与高风险审核门禁，由 publish 单独判定）。"""
    blockers: list[dict[str, str]] = []
    license_value = (asset.license or "").strip()
    if license_value.lower() in UNKNOWN_LICENSES:
        blockers.append({"field": "license", "reason": "未登记许可或许可不明，不能发布"})
    if not (asset.title or "").strip():
        blockers.append({"field": "title", "reason": "缺少标题"})
    if asset.asset_type not in ASSET_TYPE_LABELS:
        blockers.append({"field": "asset_type", "reason": "资产类型不在受控集合中"})
    if asset.classification not in CLASSIFICATIONS:
        blockers.append({"field": "classification", "reason": "密级不在受控集合中"})
    if not (asset.content_text or "").strip():
        blockers.append({"field": "content", "reason": "未成功解析出文本内容，不能发布；请修复原件或重试解析"})
    else:
        chunk_count = int(
            db.scalar(select(func.count()).select_from(KnowledgeChunk).where(KnowledgeChunk.asset_id == asset.id)) or 0
        )
        if chunk_count == 0:
            blockers.append({"field": "chunks", "reason": "缺少可检索片段，不能发布；请重试解析"})
    if asset.valid_from and asset.valid_to and asset.valid_to < asset.valid_from:
        blockers.append({"field": "valid_to", "reason": "失效日期早于生效日期"})
    if asset.asset_type == "patent":
        if asset.legal_status_observed_at is None:
            blockers.append({"field": "legal_status_observed_at", "reason": "专利资产必须登记法律状态观察日"})
        meta = asset.metadata_json if isinstance(asset.metadata_json, dict) else {}
        if not ((asset.source_uri or "").strip() or _text(meta.get("source_url")) or _text(meta.get("source"))):
            blockers.append({"field": "source_url", "reason": "专利资产必须登记来源"})
    return blockers


def _allowed_actions(db: Session, user: UserContext, asset: KnowledgeAsset) -> dict[str, bool]:
    can_write = user_can(user, "knowledge.write")
    can_review = user_can(user, "knowledge.review")
    can_publish = user_can(user, "knowledge.publish")
    can_retire = user_can(user, "knowledge.retire")
    high = _is_high_risk(asset)
    self_uploader = bool(asset.uploaded_by and asset.uploaded_by == user.id)
    approve_gate = (not high) or (not self_uploader)
    publish_gate = _high_risk_review_gate(asset)
    has_content = bool((asset.content_text or "").strip())
    blockers = _publish_blockers(db, asset)
    return {
        "approve": bool(can_review and asset.status in {KA_PENDING_REVIEW, KA_EXTRACTED} and approve_gate and has_content),
        "reject": bool(can_review and asset.status in {KA_PENDING_REVIEW, KA_EXTRACTED}),
        "publish": bool(can_publish and asset.status == KA_APPROVED and publish_gate and not blockers),
        "retire": bool(can_retire and asset.status == KA_PUBLISHED),
        "rollback": bool(
            can_publish
            and asset.status in {KA_SUPERSEDED, KA_RETIRED, KA_EXPIRED, KA_ARCHIVED}
            and (not high or user.role in {ROLE_ADMIN, ROLE_KNOWLEDGE})
        ),
        "retry_sync": bool((can_write or can_publish) and asset.status in {KA_APPROVED, KA_PUBLISHED} and has_content),
        "reparse": bool(
            can_write and asset.status in {KA_FAILED, KA_EXTRACTED, KA_PENDING_REVIEW, KA_REJECTED} and bool(asset.object_uri)
        ),
    }


def _can_see_version(user: UserContext, version: KnowledgeAsset) -> bool:
    if user.role in REVIEW_ROLES:
        return True
    return can_access_asset(user, version) and version.status in {KA_PUBLISHED, KA_SUPERSEDED, KA_RETIRED, KA_EXPIRED}


def _serialize_detail(db: Session, user: UserContext, asset: KnowledgeAsset) -> dict[str, Any]:
    chunks = _chunks_for_asset(db, asset.id)
    all_versions = list(
        db.scalars(
            select(KnowledgeAsset).where(
                KnowledgeAsset.tenant_id == asset.tenant_id, KnowledgeAsset.asset_key == asset.asset_key
            ).order_by(KnowledgeAsset.version_no.desc())
        ).all()
    )
    visible_versions = [v for v in all_versions if _can_see_version(user, v)]
    names = _user_names(
        db,
        {asset.uploaded_by, asset.reviewed_by, asset.published_by}
        | {v.uploaded_by for v in visible_versions}
        | {v.reviewed_by for v in visible_versions}
        | {v.published_by for v in visible_versions},
    )
    product = db.get(Product, asset.product_id) if asset.product_id else None
    product_name = product.name if product else None
    meta = asset.metadata_json if isinstance(asset.metadata_json, dict) else {}
    acl = asset.acl_json if isinstance(asset.acl_json, dict) else {}
    approvals = _approval_rows(db, asset)
    approval_actor_ids = {row.actor_id for row in approvals}
    if approval_actor_ids:
        names.update(_user_names(db, approval_actor_ids))

    current = next((v for v in all_versions if v.status == KA_PUBLISHED and is_effective(v)), None)
    if current is None:
        current = next((v for v in all_versions if v.status == KA_PUBLISHED), None)
    superseded_by_id = asset.superseded_by_id or (
        current.id if current is not None and current.id != asset.id and asset.status in {
            KA_SUPERSEDED, KA_RETIRED, KA_EXPIRED, KA_ARCHIVED
        } else None
    )

    data = _serialize_summary(asset, names, product_name=product_name)
    data.update({
        "superseded_by_id": superseded_by_id,
        "content_text_length": len(asset.content_text or ""),
        "content_preview": (asset.content_text or "")[:400],
        "metadata": meta,
        "acl": acl,
        "acl_roles": _acl_roles(asset),
        "review_comment": asset.review_comment or "",
        "reviewed_at": asset.reviewed_at,
        "published_by_name": names.get(asset.published_by or "", ""),
        "published_at": asset.published_at,
        "updated_at": asset.updated_at,
        "created_at": asset.created_at,
        "legal_status_observed_at": asset.legal_status_observed_at,
        "weknora_kb_id": asset.weknora_kb_id,
        "object_uri": asset.object_uri,
        "pages": meta.get("parse", {}).get("pages") if isinstance(meta.get("parse"), dict) else None,
        "chunk_count": len(chunks),
        "chunks": [
            {
                "id": chunk.id,
                "chunk_no": chunk.chunk_no,
                "locator": chunk.locator,
                "text": chunk.text,
                "content_hash": chunk.content_hash,
            }
            for chunk in chunks
        ],
        "versions": [
            {
                "id": v.id,
                "version_no": v.version_no,
                "title": v.title,
                "status": v.status,
                "status_label": _asset_label(v.status),
                "is_current": v.status == KA_PUBLISHED and is_effective(v),
                "is_effective": is_effective(v),
                "is_accessible": can_access_asset(user, v),
                "published_at": v.published_at,
                "created_at": v.created_at,
                "updated_at": v.updated_at,
                "content_hash": v.content_hash,
                "superseded_by_id": v.superseded_by_id or (current.id if current and current.id != v.id and v.status == KA_SUPERSEDED else None),
                "uploaded_by": v.uploaded_by,
                "uploaded_by_name": names.get(v.uploaded_by or "", ""),
                "license": v.license or "",
                "valid_from": v.valid_from,
                "valid_to": v.valid_to,
            }
            for v in visible_versions
        ],
        "approvals": [
            {
                "id": row.id,
                "gate": row.gate,
                "decision": row.decision,
                "actor_id": row.actor_id,
                "actor_name": names.get(row.actor_id, ""),
                "actor_role": row.actor_role,
                "comment": row.comment or "",
                "created_at": row.created_at,
            }
            for row in approvals
        ],
        "publish_blockers": _publish_blockers(db, asset),
        "can_publish": False,
        "allowed_actions": _allowed_actions(db, user, asset),
        "is_retrievable": bool(is_effective(asset) and can_access_asset(user, asset)),
        "current_version_id": current.id if current else None,
        "current_version_no": current.version_no if current else None,
    })
    data["can_publish"] = bool(data["allowed_actions"]["publish"])
    return data


def get_asset_detail(db: Session, user: UserContext, asset_id: str) -> dict[str, Any]:
    asset = _load_asset(db, user, asset_id)
    if not can_view_asset(user, asset):
        raise not_found("知识资产", asset_id)
    return _serialize_detail(db, user, asset)


# ---------------------------------------------------------------- 列表 / 概览
def _effective_bucket(asset: KnowledgeAsset, today: date) -> str:
    """统计/筛选用的有效状态桶：已发布但已过有效期的资产按过期处理。"""
    if asset.status == KA_PUBLISHED and asset.valid_to is not None and asset.valid_to < today:
        return KA_EXPIRED
    return asset.status


def list_assets(
    db: Session,
    user: UserContext,
    *,
    q: str | None = None,
    asset_type: str | list[str] | None = None,
    status: str | None = None,
    classification: str | None = None,
    tab: str = "all",
    product_id: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    if isinstance(asset_type, str):
        types = [part.strip() for part in asset_type.split(",") if part.strip()]
    elif asset_type:
        types = [str(part).strip() for part in asset_type if str(part).strip()]
    else:
        types = []
    today = date.today()
    tab = (tab or "all").strip()
    known_tabs = {"all", "pending", "published", "expiring", "failed", "expired"} | TAB_STATUS_ALIASES
    if tab not in known_tabs:
        raise validation_error(
            f"未知的 tab：{tab}",
            errors=[{"field": "tab", "reason": "不支持的筛选标签", "allowed": sorted(known_tabs)}],
        )

    all_assets = list(
        db.scalars(
            select(KnowledgeAsset).where(KnowledgeAsset.tenant_id == user.tenant_id).order_by(
                KnowledgeAsset.updated_at.desc(), KnowledgeAsset.created_at.desc()
            )
        ).all()
    )
    visible = [a for a in all_assets if can_view_asset(user, a)]
    needle = (q or "").strip().lower()

    def matches_base(asset: KnowledgeAsset) -> bool:
        if types and asset.asset_type not in types:
            return False
        if classification and asset.classification != classification:
            return False
        if product_id and asset.product_id != product_id:
            return False
        if needle:
            haystack = " ".join([
                asset.title or "", asset.asset_key or "", asset.original_filename or "",
                " ".join(str(t) for t in (asset.tags_json or [])), asset.content_text or "",
            ]).lower()
            if needle not in haystack:
                return False
        return True

    base = [a for a in visible if matches_base(a)]

    def matches_tab(asset: KnowledgeAsset, bucket: str) -> bool:
        if tab == "all":
            return True
        if tab == "pending":
            return asset.status in {KA_PENDING_REVIEW, KA_EXTRACTED, KA_RECEIVED, "parsing"}
        if tab == "published":
            return bucket == KA_PUBLISHED
        if tab == "expiring":
            return (
                asset.status == KA_PUBLISHED
                and asset.valid_to is not None
                and today <= asset.valid_to <= today + timedelta(days=60)
            )
        if tab == "failed":
            return asset.status == KA_FAILED
        if tab == "expired":
            return bucket == KA_EXPIRED
        return asset.status == tab

    buckets = {a.id: _effective_bucket(a, today) for a in base}
    counts = {
        "all": len(base),
        "pending": sum(1 for a in base if a.status in {KA_PENDING_REVIEW, KA_EXTRACTED, KA_RECEIVED, "parsing"}),
        "published": sum(1 for a in base if buckets[a.id] == KA_PUBLISHED),
        "expiring": sum(
            1 for a in base
            if a.status == KA_PUBLISHED and a.valid_to is not None and today <= a.valid_to <= today + timedelta(days=60)
        ),
        "failed": sum(1 for a in base if a.status == KA_FAILED),
        "expired": sum(1 for a in base if buckets[a.id] == KA_EXPIRED),
        "approved": sum(1 for a in base if a.status == KA_APPROVED),
        "superseded": sum(1 for a in base if a.status == KA_SUPERSEDED),
        "retired": sum(1 for a in base if a.status == KA_RETIRED),
        "rejected": sum(1 for a in base if a.status == KA_REJECTED),
        "retrieval_blocked": sum(1 for a in base if a.status == KA_RETRIEVAL_BLOCKED),
    }
    status_counts = {key: 0 for key in KA_LABELS}
    for asset in base:
        bucket = buckets[asset.id]
        status_counts[bucket] = status_counts.get(bucket, 0) + 1

    filtered = [a for a in base if matches_tab(a, buckets[a.id])]
    if status:
        filtered = [a for a in filtered if a.status == status]
    total = len(filtered)
    page = max(1, int(page or 1))
    page_size = max(1, min(100, int(page_size or 20)))
    page_rows = filtered[(page - 1) * page_size: page * page_size]
    names = _user_names(
        db,
        {a.uploaded_by for a in page_rows} | {a.reviewed_by for a in page_rows} | {a.published_by for a in page_rows},
    )
    products = {}
    product_ids = {a.product_id for a in page_rows if a.product_id}
    if product_ids:
        products = {
            p.id: p.name for p in db.scalars(
                select(Product).where(Product.tenant_id == user.tenant_id, Product.id.in_(product_ids))
            ).all()
        }
    items = [_serialize_summary(a, names, product_name=products.get(a.product_id)) for a in page_rows]
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "counts": counts,
        "status_counts": status_counts,
    }


def _latest_eval_run(db: Session, tenant_id: str) -> KnowledgeEvalRun | None:
    return db.scalars(
        select(KnowledgeEvalRun).where(KnowledgeEvalRun.tenant_id == tenant_id).order_by(
            KnowledgeEvalRun.created_at.desc()
        ).limit(1)
    ).first()


def _eval_thresholds(db: Session, tenant_id: str) -> dict[str, float]:
    thresholds = {"recall_at_5": 0.85, "citation_accuracy": 0.95, "p95_latency_ms": 5000.0}
    try:
        rows = db.scalars(
            select(SystemSetting).where(
                SystemSetting.tenant_id == tenant_id,
                SystemSetting.group_name.in_(["knowledge", "evaluation", "eval", "knowledge_eval"]),
            )
        ).all()
    except Exception:
        rows = []
    sources: list[dict[str, Any]] = []
    for row in rows:
        data = row.settings_json if isinstance(row.settings_json, dict) else {}
        sources.append(data)
        for nested_key in ("eval", "evaluation", "knowledge_eval", "retrieval_eval"):
            if isinstance(data.get(nested_key), dict):
                sources.append(data[nested_key])
    aliases = {
        "recall_at_5": ("eval_recall_at_5", "recall_at_5", "recallAt5"),
        "citation_accuracy": ("eval_citation_accuracy", "citation_accuracy", "citationAccuracy"),
        "p95_latency_ms": ("eval_p95_latency_ms", "p95_latency_ms", "p95LatencyMs"),
    }
    for key, names in aliases.items():
        for source in sources:
            for name in names:
                if name in source and source[name] not in (None, ""):
                    try:
                        value = float(source[name])
                    except (TypeError, ValueError):
                        continue
                    if key == "p95_latency_ms":
                        thresholds[key] = max(1.0, value)
                    else:
                        thresholds[key] = min(1.0, max(0.0, value))
                    break
            else:
                continue
            break
    return thresholds


def _serialize_eval_run(run: KnowledgeEvalRun, thresholds: dict[str, float]) -> dict[str, Any]:
    recall = float(run.recall_at_5 or 0.0)
    citation = float(run.citation_accuracy or 0.0)
    p95 = float(run.p95_latency_ms or 0.0)
    passed = {
        "recall_at_5": recall >= thresholds["recall_at_5"],
        "citation_accuracy": citation >= thresholds["citation_accuracy"],
        "p95_latency_ms": p95 <= thresholds["p95_latency_ms"],
    }
    params = run.params_json if isinstance(run.params_json, dict) else {}
    return {
        "id": run.id,
        "recall_at_5": recall,
        "citation_accuracy": citation,
        "p95_latency_ms": p95,
        "no_answer_rate": float(run.no_answer_rate or 0.0),
        "total_cases": run.total_cases,
        "params": params,
        "index_version": run.index_version,
        "created_at": run.created_at,
        "created_by": run.created_by,
        "passed": passed,
        "overall_passed": bool(run.total_cases > 0 and all(passed.values())),
        "case_count_warning": bool(run.total_cases < 30),
        "missed_case_ids": params.get("missed_case_ids", []),
        "citation_missed_case_ids": params.get("citation_missed_case_ids", []),
        "blocking_issues": params.get("blocking_issues", []),
    }


def get_eval(db: Session, user: UserContext) -> dict[str, Any]:
    thresholds = _eval_thresholds(db, user.tenant_id)
    cases = list(
        db.scalars(
            select(KnowledgeEvalCase).where(KnowledgeEvalCase.tenant_id == user.tenant_id).order_by(
                KnowledgeEvalCase.created_at.asc(), KnowledgeEvalCase.id.asc()
            )
        ).all()
    )
    runs = list(
        db.scalars(
            select(KnowledgeEvalRun).where(KnowledgeEvalRun.tenant_id == user.tenant_id).order_by(
                KnowledgeEvalRun.created_at.desc()
            ).limit(20)
        ).all()
    )
    serialized_runs = [_serialize_eval_run(run, thresholds) for run in runs]
    return {
        "cases": [
            {
                "id": case.id,
                "question": case.question,
                "expected_asset_key": case.expected_asset_key,
                "expected_locator": case.expected_locator or "",
                "tags": list(case.tags_json or []),
                "is_demo": bool(case.is_demo),
                "created_at": case.created_at,
            }
            for case in cases
        ],
        "runs": serialized_runs,
        "latest": serialized_runs[0] if serialized_runs else None,
        "thresholds": thresholds,
        "total_cases": len(cases),
        "case_count_warning": "评测集少于 30 条，建议补充经评审标注的问答对" if len(cases) < 30 else "",
    }


def overview(db: Session, user: UserContext) -> dict[str, Any]:
    assets = list(db.scalars(select(KnowledgeAsset).where(KnowledgeAsset.tenant_id == user.tenant_id)).all())
    visible = [a for a in assets if can_view_asset(user, a)]
    today = date.today()
    counts = {key: 0 for key in [
        "published", "pending_review", "extracted", "approved", KA_FAILED, "expired", "superseded", "retired",
        "retrieval_blocked", "rejected", "received", "parsing", "archived",
    ]}
    for asset in visible:
        bucket = _effective_bucket(asset, today)
        counts[bucket] = counts.get(bucket, 0) + 1
    expiring_60d = sum(
        1 for a in visible
        if a.status == KA_PUBLISHED and a.valid_to is not None and today <= a.valid_to <= today + timedelta(days=60)
    )
    expiring_30d = sum(
        1 for a in visible
        if a.status == KA_PUBLISHED and a.valid_to is not None and today <= a.valid_to <= today + timedelta(days=30)
    )
    sync_counts = {"local_only": 0, "pending": 0, "synced": 0, "failed": 0}
    for asset in visible:
        status = asset.sync_status or "local_only"
        sync_counts[status] = sync_counts.get(status, 0) + 1

    config = weknora.load_config(db, user.tenant_id)
    connection = weknora.connection_info(config)
    latest_run = _latest_eval_run(db, user.tenant_id)
    thresholds = _eval_thresholds(db, user.tenant_id)
    eval_summary: dict[str, Any] = {
        "latest_recall_at_5": None,
        "citation_accuracy": None,
        "p95_latency_ms": None,
        "total_cases": 0,
        "ran_at": None,
        "run_id": None,
        "overall_passed": None,
        "thresholds": thresholds,
    }
    if latest_run is not None:
        serialized = _serialize_eval_run(latest_run, thresholds)
        eval_summary.update({
            "latest_recall_at_5": serialized["recall_at_5"],
            "citation_accuracy": serialized["citation_accuracy"],
            "p95_latency_ms": serialized["p95_latency_ms"],
            "total_cases": serialized["total_cases"],
            "ran_at": serialized["created_at"],
            "run_id": serialized["id"],
            "overall_passed": serialized["overall_passed"],
        })
    settings = get_settings()
    return {
        "counts": counts,
        "total": len(visible),
        "expiring_60d": expiring_60d,
        "expiring_30d": expiring_30d,
        "sync_counts": sync_counts,
        "sync_status_counts": sync_counts,
        "weknora": connection,
        "connection": connection,
        "eval_summary": eval_summary,
        "eval": eval_summary,
        "demo_mode": bool(settings.demo_mode),
        "degraded": bool(connection.get("degraded")),
        "degraded_reason": "" if not connection.get("degraded") else connection.get("message", ""),
        "generated_at": utcnow(),
    }


# ---------------------------------------------------------------- 上传
def _find_duplicate_hash(db: Session, tenant_id: str, content_hash: str, *, exclude_id: str | None = None) -> KnowledgeAsset | None:
    stmt = select(KnowledgeAsset).where(
        KnowledgeAsset.tenant_id == tenant_id,
        KnowledgeAsset.content_hash == content_hash,
        KnowledgeAsset.status.in_([KA_PUBLISHED, KA_APPROVED, KA_PENDING_REVIEW, KA_EXTRACTED]),
    )
    if exclude_id:
        stmt = stmt.where(KnowledgeAsset.id != exclude_id)
    return db.scalars(stmt.order_by(KnowledgeAsset.created_at.desc()).limit(1)).first()


def upload_asset(
    db: Session,
    actor: UserContext,
    *,
    filename: str,
    data: bytes,
    title: str,
    asset_type: str,
    asset_key: str | None = None,
    classification: str = "internal",
    license: str = "",
    source_url: str = "",
    source_type: str = "upload",
    valid_from: Any = None,
    valid_to: Any = None,
    product_id: str | None = None,
    tags: Any = None,
    acl_roles: Any = None,
    supersedes_asset_id: str | None = None,
    legal_status_observed_at: Any = None,
    metadata_json: Any = None,
    is_demo: bool = False,
) -> dict[str, Any]:
    _require(actor, "knowledge.write")
    title = _text(title)
    if not title:
        raise validation_error("title 必填", errors=[{"field": "title", "reason": "必填"}])
    if len(title) > 300:
        raise validation_error("title 不能超过 300 个字符", errors=[{"field": "title", "reason": "超过 300 字符"}])
    asset_type = _text(asset_type)
    if asset_type not in ASSET_TYPE_LABELS:
        raise validation_error(
            f"未知的资产类型：{asset_type or '（空）'}",
            errors=[{"field": "asset_type", "reason": "不在受控集合", "allowed": list(ASSET_TYPE_LABELS)}],
        )
    classification = _text(classification) or "internal"
    if classification not in CLASSIFICATIONS:
        raise validation_error(
            f"未知的密级：{classification}",
            errors=[{"field": "classification", "reason": "不在受控集合", "allowed": list(CLASSIFICATIONS)}],
        )
    license = _text(license)
    if len(license) > 160:
        raise validation_error("license 不能超过 160 个字符", errors=[{"field": "license", "reason": "过长"}])
    source_url = _text(source_url)
    if len(source_url) > 500:
        raise validation_error("source_url 不能超过 500 个字符", errors=[{"field": "source_url", "reason": "过长"}])
    source_type = _text(source_type) or "upload"
    valid_from_date = _parse_date_opt(valid_from, "valid_from")
    valid_to_date = _parse_date_opt(valid_to, "valid_to")
    if valid_from_date and valid_to_date and valid_to_date < valid_from_date:
        raise validation_error(
            "valid_to 不能早于 valid_from",
            errors=[{"field": "valid_to", "reason": "失效日期早于生效日期"}],
        )
    legal_dt = _parse_datetime_opt(legal_status_observed_at, "legal_status_observed_at")
    tag_list = _parse_tags(tags)
    role_list = _parse_acl_roles(acl_roles)
    user_meta = _parse_json_object(metadata_json, "metadata_json")

    product: Product | None = None
    if product_id:
        product = db.get(Product, product_id)
        if product is None or product.tenant_id != actor.tenant_id:
            raise not_found("产品", product_id)

    target: KnowledgeAsset | None = None
    if supersedes_asset_id:
        target = db.get(KnowledgeAsset, supersedes_asset_id)
        if target is None or target.tenant_id != actor.tenant_id:
            raise not_found("被替代资产", supersedes_asset_id)

    ext, mime = validate_upload(filename, data)
    content_hash = sha256_bytes(data)

    # 重复文件：相同哈希的已发布/审核中内容不重复创建（显式 supersedes 该资产除外）
    duplicate = _find_duplicate_hash(db, actor.tenant_id, content_hash)
    if duplicate is not None and not (target is not None and target.id == duplicate.id):
        raise conflict(
            "DUPLICATE_FILE",
            f"已存在内容哈希相同的资产：{duplicate.title}（v{duplicate.version_no}，{_asset_label(duplicate.status)}），请勿重复上传",
            detail=f"existing_asset_id={duplicate.id}",
            errors=[{
                "field": "file",
                "reason": "内容哈希与已有资产相同",
                "existing_asset_id": duplicate.id,
                "existing_asset_key": duplicate.asset_key,
                "existing_version_no": duplicate.version_no,
                "existing_status": duplicate.status,
                "existing_title": duplicate.title,
            }],
        )

    explicit_key = _slugify(asset_key or "")
    if asset_key and asset_key.strip() and not explicit_key:
        raise validation_error("asset_key 无效", errors=[{"field": "asset_key", "reason": "无法生成合法标识"}])
    if target is not None:
        if explicit_key and explicit_key != target.asset_key:
            raise validation_error(
                "asset_key 必须与被替代资产一致",
                errors=[{"field": "asset_key", "reason": f"应为 {target.asset_key}"}],
            )
        resolved_key = target.asset_key
    elif explicit_key:
        resolved_key = explicit_key
    else:
        resolved_key = _derive_asset_key(title, content_hash)
    if len(resolved_key) > 160:
        resolved_key = resolved_key[:160].rstrip("-")
    version_no = _next_version(db, resolved_key)

    parsed = parse_document(filename, data)
    parsed_text = parsed.text if not parsed.error else ""
    chunks = build_chunks(parsed) if parsed.error is None else []
    if parsed.error is None and (not parsed_text.strip() or not chunks):
        parsed.error = "未抽取到可检索文本或片段"
        parsed_text = ""
        chunks = []
    parse_ok = parsed.error is None and bool(parsed_text.strip()) and bool(chunks)
    status = KA_PENDING_REVIEW if parse_ok else KA_FAILED

    stored = get_storage().save_bytes(
        data, category=f"knowledge/{resolved_key}/v{version_no}", filename=filename, mime=mime
    )
    now = utcnow()
    meta: dict[str, Any] = dict(user_meta)
    meta["parse"] = {
        "status": "parsed" if parse_ok else "failed",
        "parser": parsed.parser,
        "warnings": list(parsed.warnings),
        "pages": parsed.pages,
        "char_count": len(parsed_text),
        "chunk_count": len(chunks),
        "ocr_used": bool(parsed.ocr_used),
        "parsed_at": now.isoformat(),
    }
    if parse_ok:
        meta.pop("parse_error", None)
    else:
        meta["parse_error"] = parsed.error or "解析失败"
        meta["parse"]["error"] = meta["parse_error"]
    if source_url:
        meta.setdefault("source_url", source_url)

    adapter = weknora.get_adapter(db, actor.tenant_id)
    sync_status = "pending" if (parse_ok and adapter.config.active) else "local_only"

    asset = KnowledgeAsset(
        tenant_id=actor.tenant_id,
        asset_key=resolved_key,
        asset_type=asset_type,
        title=title,
        version_no=version_no,
        source_type=source_type,
        source_uri=source_url,
        original_filename=filename[:260],
        object_uri=stored.uri,
        mime=mime,
        size=len(data),
        content_hash=content_hash,
        content_text=parsed_text,
        weknora_doc_id=None,
        weknora_kb_id=None,
        sync_status=sync_status,
        indexed_at=None,
        status=status,
        classification=classification,
        acl_json={
            "roles": role_list,
            "classification": classification,
            "owner": actor.id,
            "owner_name": actor.name,
        },
        license=license,
        product_id=product.id if product else None,
        tags_json=tag_list,
        metadata_json=meta,
        uploaded_by=actor.id,
        reviewed_by=None,
        reviewed_at=None,
        review_comment="",
        published_by=None,
        published_at=None,
        valid_from=valid_from_date,
        valid_to=valid_to_date,
        supersedes_id=target.id if target else None,
        superseded_by_id=None,
        retrieved_at=None,
        legal_status_observed_at=legal_dt,
        is_demo=bool(is_demo),
    )
    db.add(asset)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise conflict(
            "VERSION_CONFLICT", "资产版本写入冲突，请重试",
            detail=f"asset_key={resolved_key}; version_no={version_no}",
        ) from exc
    for chunk in chunks:
        db.add(
            KnowledgeChunk(
                asset_id=asset.id,
                chunk_no=chunk["chunk_no"],
                locator=chunk["locator"],
                text=chunk["text"],
                content_hash=chunk["content_hash"],
            )
        )
    _audit(
        db, actor, "knowledge.upload", asset.id, version=version_no,
        summary=f"上传知识资产：{title}（{resolved_key} v{version_no}）",
        detail={
            "asset_key": resolved_key,
            "asset_type": asset_type,
            "classification": classification,
            "license": license,
            "content_hash": content_hash,
            "size": len(data),
            "original_filename": filename[:260],
            "status": status,
            "chunks": len(chunks),
            "parse_ok": parse_ok,
            "parse_error": "" if parse_ok else meta.get("parse_error", ""),
            "warnings": list(parsed.warnings),
            "supersedes_id": target.id if target else None,
            "acl_roles": role_list,
            "tags": tag_list,
            "product_id": product.id if product else None,
            "sync_status": sync_status,
        },
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise conflict(
            "VERSION_CONFLICT", "资产版本写入冲突，请重试",
            detail=f"asset_key={resolved_key}; version_no={version_no}",
        ) from exc
    db.refresh(asset)
    return get_asset_detail(db, actor, asset.id)


# ---------------------------------------------------------------- 审核 / 发布
def approve_asset(db: Session, actor: UserContext, asset_id: str, comment: str = "") -> dict[str, Any]:
    _require(actor, "knowledge.review")
    asset = _load_asset(db, actor, asset_id)
    if asset.status not in {KA_PENDING_REVIEW, KA_EXTRACTED}:
        raise conflict(
            "INVALID_STATE_TRANSITION",
            f"当前状态「{_asset_label(asset.status)}」不允许审核通过",
            errors=[{"field": "status", "reason": "INVALID_STATE_TRANSITION", "current": asset.status}],
        )
    if _is_high_risk(asset) and asset.uploaded_by and asset.uploaded_by == actor.id:
        _audit(
            db, actor, "knowledge.approve_denied", asset.id, version=asset.version_no, result="denied",
            summary="高风险/高密级资产上传人不得自审",
            detail={"reason": "SELF_REVIEW_FORBIDDEN", "actor_id": actor.id, "uploaded_by": asset.uploaded_by, "classification": asset.classification, "asset_type": asset.asset_type},
        )
        db.commit()
        raise AppError(403, "SELF_REVIEW_FORBIDDEN", "高风险或高密级资产须由第二名不同人员复核，上传人不得审核本人提交的资产")
    if not (asset.content_text or "").strip():
        raise conflict(
            "CONTENT_EMPTY", "资产尚未成功解析出文本，不能审核通过；请先重试解析",
            errors=[{"field": "content", "reason": "未解析出文本"}],
        )
    comment = _text(comment)
    asset.status = KA_APPROVED
    asset.reviewed_by = actor.id
    asset.reviewed_at = utcnow()
    asset.review_comment = comment
    _audit(
        db, actor, "knowledge.approve", asset.id, version=asset.version_no,
        summary=f"知识资产审核通过：{asset.title}（v{asset.version_no}）",
        detail={"comment": comment, "reviewed_by": actor.id, "high_risk": _is_high_risk(asset)},
    )
    record_approval(
        db, actor=actor, target_type="knowledge_asset", target_id=asset.id, target_version=asset.version_no,
        gate="REVIEW", decision="approved", comment=comment, tenant_id=actor.tenant_id,
    )
    db.commit()
    db.refresh(asset)
    return _serialize_detail(db, actor, asset)


def reject_asset(db: Session, actor: UserContext, asset_id: str, comment: str) -> dict[str, Any]:
    _require(actor, "knowledge.review")
    asset = _load_asset(db, actor, asset_id)
    if asset.status not in {KA_PENDING_REVIEW, KA_EXTRACTED}:
        raise conflict(
            "INVALID_STATE_TRANSITION",
            f"当前状态「{_asset_label(asset.status)}」不允许驳回",
            errors=[{"field": "status", "reason": "INVALID_STATE_TRANSITION", "current": asset.status}],
        )
    comment = _text(comment)
    if not comment:
        raise validation_error("驳回必须填写意见", errors=[{"field": "comment", "reason": "驳回意见必填"}])
    asset.status = KA_REJECTED
    asset.reviewed_by = actor.id
    asset.reviewed_at = utcnow()
    asset.review_comment = comment
    _audit(
        db, actor, "knowledge.reject", asset.id, version=asset.version_no,
        summary=f"知识资产审核驳回：{asset.title}（v{asset.version_no}）",
        detail={"comment": comment, "reviewed_by": actor.id},
    )
    record_approval(
        db, actor=actor, target_type="knowledge_asset", target_id=asset.id, target_version=asset.version_no,
        gate="REVIEW", decision="rejected", comment=comment, tenant_id=actor.tenant_id,
    )
    db.commit()
    db.refresh(asset)
    return _serialize_detail(db, actor, asset)


def _apply_sync(db: Session, asset: KnowledgeAsset) -> tuple[str, str, dict[str, Any] | None]:
    """尝试同步资产到 WeKnora。返回 (status, message, result)，status ∈ skipped|synced|failed。"""
    adapter = weknora.get_adapter(db, asset.tenant_id)
    if not adapter.config.active:
        return "skipped", "WeKnora 未配置/未启用，仅本地发布", None
    try:
        result = adapter.sync_asset(asset)
    except Exception as exc:  # 适配器内部有兜底，此处再防御
        result = {"ok": False, "message": f"WeKnora 同步异常（{type(exc).__name__}）"}
    meta = dict(asset.metadata_json or {})
    if result.get("ok"):
        asset.sync_status = "synced"
        asset.weknora_doc_id = _text(result.get("doc_id")) or asset.weknora_doc_id
        asset.weknora_kb_id = _text(result.get("kb_id")) or adapter.config.kb_id or asset.weknora_kb_id
        asset.indexed_at = result.get("indexed_at") or utcnow()
        meta.pop("sync_error", None)
        meta.pop("sync_error_at", None)
        asset.metadata_json = meta
        return "synced", _text(result.get("message")) or "WeKnora 同步成功", result
    message = _text(result.get("message")) or "WeKnora 同步失败"
    asset.sync_status = "failed"
    meta["sync_error"] = message
    meta["sync_error_at"] = utcnow().isoformat()
    asset.metadata_json = meta
    return "failed", message, result


def _remote_cleanup(adapter, old_assets: list[KnowledgeAsset]) -> tuple[list[str], list[str]]:
    removed: list[str] = []
    failed: list[str] = []
    if not adapter.config.active:
        return removed, failed
    for old in old_assets:
        if not old.weknora_doc_id:
            continue
        try:
            result = adapter.delete_asset(old.weknora_doc_id)
        except Exception as exc:
            result = {"ok": False, "message": type(exc).__name__}
        if result.get("ok"):
            removed.append(old.id)
        else:
            failed.append(old.id)
            meta = dict(old.metadata_json or {})
            meta["weknora_stale_doc_id"] = old.weknora_doc_id
            old.metadata_json = meta
    return removed, failed


def publish_asset(db: Session, actor: UserContext, asset_id: str, comment: str = "") -> dict[str, Any]:
    _require(actor, "knowledge.publish")
    asset = _load_asset(db, actor, asset_id)
    if asset.status == KA_PUBLISHED:
        raise conflict(
            "PUBLISHED_IMMUTABLE", "资产已发布；已发布版本不可就地修改或重复发布",
            errors=[{"field": "status", "reason": "published_immutable", "current": asset.status}],
        )
    if asset.status in {KA_PENDING_REVIEW, KA_EXTRACTED, KA_REJECTED, KA_FAILED}:
        raise conflict(
            "REVIEW_REQUIRED", "资产尚未通过审核，须先完成审核再发布",
            detail=f"status={asset.status}",
            errors=[{"field": "status", "reason": "REVIEW_REQUIRED", "current": asset.status}],
        )
    if asset.status != KA_APPROVED:
        raise conflict(
            "INVALID_STATE_TRANSITION",
            f"当前状态「{_asset_label(asset.status)}」不允许发布",
            errors=[{"field": "status", "reason": "INVALID_STATE_TRANSITION", "current": asset.status}],
        )
    if _is_high_risk(asset) and not _high_risk_review_gate(asset):
        raise conflict(
            "REVIEW_REQUIRED",
            "高风险/高密级资产须由与上传人不同的第二名人员复核通过后方可发布",
            detail="reviewed_by 必须非空且与 uploaded_by 不同",
            errors=[{"field": "reviewed_by", "reason": "需要两名不同人员复核"}],
        )
    blockers = _publish_blockers(db, asset)
    if blockers:
        first = blockers[0]
        raise conflict(
            "METADATA_INCOMPLETE",
            f"发布前元数据/内容不完整：{first['reason']}",
            detail="; ".join(f"{b['field']}: {b['reason']}" for b in blockers),
            errors=blockers,
        )

    comment = _text(comment)
    adapter = weknora.get_adapter(db, asset.tenant_id)
    now = utcnow()
    cleanup_removed: list[str] = []
    cleanup_failed: list[str] = []
    if adapter.config.active:
        if asset.sync_status == "synced" and asset.weknora_doc_id:
            sync_state, sync_message = "synced", "沿用已完成的 WeKnora 同步"
        else:
            sync_state, sync_message, _sync_result = _apply_sync(db, asset)
        if sync_state == "failed":
            _audit(
                db, actor, "knowledge.sync_failed", asset.id, version=asset.version_no, result="failed",
                summary=f"WeKnora 同步失败，资产保持已审核未发布：{asset.title}",
                detail={"message": sync_message, "mode": adapter.config.mode, "sync_status": asset.sync_status},
            )
            db.commit()
            raise AppError(
                503, "WEKNORA_SYNC_FAILED",
                f"WeKnora 同步失败，资产保持「已审核待发布」未发布：{sync_message}",
                detail="同步失败不会将版本置为已发布；请稍后重试同步或发布",
                retryable=True,
            )
    else:
        sync_state, sync_message = "skipped", "WeKnora 未配置/未启用，本地证据发布"
        asset.sync_status = "local_only"
        asset.weknora_doc_id = None
        asset.weknora_kb_id = None
        meta = dict(asset.metadata_json or {})
        meta.pop("sync_error", None)
        meta.pop("sync_error_at", None)
        asset.metadata_json = meta

    # 当前同 asset_key 的其他已发布版本 → superseded（保留历史）
    previous = list(
        db.scalars(
            select(KnowledgeAsset).where(
                KnowledgeAsset.tenant_id == actor.tenant_id,
                KnowledgeAsset.asset_key == asset.asset_key,
                KnowledgeAsset.id != asset.id,
                KnowledgeAsset.status == KA_PUBLISHED,
            )
        ).all()
    )
    for old in previous:
        old.status = KA_SUPERSEDED
        old.superseded_by_id = asset.id
    if previous:
        cleanup_removed, cleanup_failed = _remote_cleanup(adapter, previous)

    asset.status = KA_PUBLISHED
    asset.published_by = actor.id
    asset.published_at = now
    if asset.indexed_at is None:
        asset.indexed_at = now
    if asset.valid_from is None:
        asset.valid_from = date.today()
    if sync_state == "skipped":
        asset.sync_status = "local_only"
    elif sync_state == "synced":
        asset.sync_status = "synced"
    asset.retrieved_at = now

    removed_doc_ids = {old.id: old.weknora_doc_id for old in previous if old.id in cleanup_removed}
    _audit(
        db, actor, "knowledge.publish", asset.id, version=asset.version_no,
        summary=f"发布知识资产：{asset.title}（{asset.asset_key} v{asset.version_no}）",
        detail={
            "comment": comment,
            "sync_state": sync_state,
            "sync_message": sync_message,
            "sync_status": asset.sync_status,
            "mode": adapter.config.mode,
            "superseded_ids": [old.id for old in previous],
            "superseded_versions": [old.version_no for old in previous],
            "remote_cleanup_removed": cleanup_removed,
            "remote_cleanup_failed": cleanup_failed,
            "removed_doc_ids": removed_doc_ids,
            "published_at": now.isoformat(),
        },
    )
    record_approval(
        db, actor=actor, target_type="knowledge_asset", target_id=asset.id, target_version=asset.version_no,
        gate="PUBLISH", decision="approved", comment=comment, tenant_id=actor.tenant_id,
    )
    db.commit()
    db.refresh(asset)
    return _serialize_detail(db, actor, asset)


def retire_asset(db: Session, actor: UserContext, asset_id: str, reason: str) -> dict[str, Any]:
    _require(actor, "knowledge.retire")
    asset = _load_asset(db, actor, asset_id)
    reason = _text(reason)
    if not reason:
        raise validation_error("退役必须填写原因", errors=[{"field": "reason", "reason": "退役原因必填"}])
    if asset.status != KA_PUBLISHED:
        raise conflict(
            "INVALID_STATE_TRANSITION",
            f"仅已发布资产可退役，当前状态「{_asset_label(asset.status)}」",
            errors=[{"field": "status", "reason": "INVALID_STATE_TRANSITION", "current": asset.status}],
        )
    adapter = weknora.get_adapter(db, asset.tenant_id)
    meta = dict(asset.metadata_json or {})
    old_doc_id = asset.weknora_doc_id
    old_kb_id = asset.weknora_kb_id
    remote_result: dict[str, Any] | None = None
    if adapter.config.active and old_doc_id:
        try:
            remote_result = adapter.delete_asset(old_doc_id)
        except Exception as exc:
            remote_result = {"ok": False, "message": f"适配器异常（{type(exc).__name__}）"}
        if remote_result.get("ok"):
            asset.sync_status = "retired"
        else:
            asset.sync_status = "delete_failed"
            meta["sync_error"] = _text(remote_result.get("message")) or "WeKnora 索引映射移除失败"
            meta["sync_error_at"] = utcnow().isoformat()
        meta["weknora_retired_doc_id"] = old_doc_id
        meta["weknora_retired_kb_id"] = old_kb_id
    else:
        asset.sync_status = "local_only"

    asset.status = KA_RETIRED
    asset.weknora_doc_id = None
    asset.weknora_kb_id = None
    asset.indexed_at = None
    asset.metadata_json = meta
    try:
        affected_schemes = sorted({
            str(scheme_id) for scheme_id in db.scalars(
                select(EvidenceRef.scheme_id).where(
                    EvidenceRef.tenant_id == actor.tenant_id,
                    EvidenceRef.knowledge_asset_id == asset.id,
                )
            ).all() if scheme_id
        })
    except Exception:
        affected_schemes = []
    _audit(
        db, actor, "knowledge.retire", asset.id, version=asset.version_no,
        summary=f"退役知识资产：{asset.title}（{asset.asset_key} v{asset.version_no}）",
        detail={
            "reason": reason,
            "previous_status": KA_PUBLISHED,
            "old_doc_id": old_doc_id,
            "old_kb_id": old_kb_id,
            "remote_delete_ok": bool(remote_result.get("ok")) if remote_result else None,
            "remote_message": _text(remote_result.get("message")) if remote_result else "",
            "sync_status": asset.sync_status,
            "index_mapping_invalidated": True,
            "affected_schemes": affected_schemes,
            "note": "历史方案/报告对旧版本的引用保留只读快照，不回写；默认检索立即排除该版本",
        },
    )
    record_approval(
        db, actor=actor, target_type="knowledge_asset", target_id=asset.id, target_version=asset.version_no,
        gate="RETIRE", decision="approved", comment=reason, tenant_id=actor.tenant_id,
    )
    db.commit()
    db.refresh(asset)
    result = _serialize_detail(db, actor, asset)
    result["affected_scheme_ids"] = affected_schemes
    return result


# ---------------------------------------------------------------- 回滚（以新版本恢复历史内容）
def rollback_asset(db: Session, actor: UserContext, asset_id: str, reason: str) -> dict[str, Any]:
    _require(actor, "knowledge.publish")
    target = _load_asset(db, actor, asset_id)
    reason = _text(reason)
    if not reason:
        raise validation_error("回滚必须填写原因", errors=[{"field": "reason", "reason": "回滚原因必填"}])
    if target.status not in {KA_SUPERSEDED, KA_RETIRED, KA_EXPIRED, KA_ARCHIVED}:
        raise conflict(
            "INVALID_STATE_TRANSITION",
            f"仅历史版本（已替代/已退役/已过期/已归档）可回滚，当前状态「{_asset_label(target.status)}」",
            errors=[{"field": "status", "reason": "INVALID_STATE_TRANSITION", "current": target.status}],
        )
    if _is_high_risk(target) and actor.role not in {ROLE_ADMIN, ROLE_KNOWLEDGE}:
        raise forbidden("高风险/高密级资产回滚仅限管理员或知识运营管理员")
    old_versions = _chunks_for_asset(db, target.id)
    blockers: list[dict[str, str]] = []
    if (target.license or "").strip().lower() in UNKNOWN_LICENSES:
        blockers.append({"field": "license", "reason": "目标版本缺少许可，回滚发布将导致许可不明"})
    if not (target.content_text or "").strip() or not old_versions:
        blockers.append({"field": "content", "reason": "目标版本缺少可用文本/片段，无法回滚为可检索版本"})
    if blockers:
        raise conflict(
            "METADATA_INCOMPLETE",
            f"回滚前校验失败：{blockers[0]['reason']}",
            detail="; ".join(f"{b['field']}: {b['reason']}" for b in blockers),
            errors=blockers,
        )
    version_no = _next_version(db, target.asset_key)
    today = date.today()
    now = utcnow()
    new_meta = dict(target.metadata_json or {})
    new_meta["rollback"] = {
        "from_asset_id": target.id,
        "from_version_no": target.version_no,
        "reason": reason,
        "at": now.isoformat(),
        "by": actor.id,
    }
    new_meta.pop("parse_error", None)
    new_meta.pop("sync_error", None)
    new_meta.pop("sync_error_at", None)
    new_asset = KnowledgeAsset(
        tenant_id=actor.tenant_id,
        asset_key=target.asset_key,
        asset_type=target.asset_type,
        title=target.title,
        version_no=version_no,
        source_type=target.source_type or "upload",
        source_uri=target.source_uri or "",
        original_filename=target.original_filename or "",
        object_uri=target.object_uri,
        mime=target.mime or "",
        size=target.size or 0,
        content_hash=target.content_hash or "",
        content_text=target.content_text or "",
        weknora_doc_id=None,
        weknora_kb_id=None,
        sync_status="local_only",
        indexed_at=None,
        status=KA_PUBLISHED,
        classification=target.classification,
        acl_json=dict(target.acl_json or {}),
        license=target.license or "",
        product_id=target.product_id,
        tags_json=list(target.tags_json or []),
        metadata_json=new_meta,
        uploaded_by=actor.id,
        reviewed_by=actor.id,
        reviewed_at=now,
        review_comment=f"回滚发布（源版本 v{target.version_no}）：{reason}",
        published_by=actor.id,
        published_at=now,
        valid_from=today,
        valid_to=target.valid_to if target.valid_to and target.valid_to >= today else None,
        supersedes_id=target.id,
        superseded_by_id=None,
        retrieved_at=now,
        legal_status_observed_at=target.legal_status_observed_at,
        is_demo=bool(target.is_demo),
    )
    adapter = weknora.get_adapter(db, actor.tenant_id)
    cleanup_removed: list[str] = []
    cleanup_failed: list[str] = []
    if adapter.config.active:
        sync_state, sync_message, _sync_result = _apply_sync(db, new_asset)
        if sync_state == "failed":
            # 尚未写入任何新版本：丢弃同步元数据变更，保持原有效版本不变
            db.rollback()
            _audit(
                db, actor, "knowledge.rollback_failed", target.id, version=target.version_no, result="failed",
                summary=f"回滚同步 WeKnora 失败，未发布新版本：{target.title}",
                detail={"message": sync_message, "mode": adapter.config.mode, "source_version_no": target.version_no,
                        "reason": reason},
            )
            db.commit()
            raise AppError(
                503, "WEKNORA_SYNC_FAILED",
                f"回滚发布时 WeKnora 同步失败，未创建新版本：{sync_message}",
                detail="同步失败不会将版本置为已发布；原有已发布版本保持不变",
                retryable=True,
            )
    # 当前已发布版本 → superseded
    previous = list(
        db.scalars(
            select(KnowledgeAsset).where(
                KnowledgeAsset.tenant_id == actor.tenant_id,
                KnowledgeAsset.asset_key == target.asset_key,
                KnowledgeAsset.status == KA_PUBLISHED,
            )
        ).all()
    )
    db.add(new_asset)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise conflict(
            "VERSION_CONFLICT", "回滚版本写入冲突，请重试",
            detail=f"asset_key={target.asset_key}; version_no={version_no}",
        ) from exc
    for chunk in old_versions:
        db.add(
            KnowledgeChunk(
                asset_id=new_asset.id,
                chunk_no=chunk.chunk_no,
                locator=chunk.locator,
                text=chunk.text,
                content_hash=chunk.content_hash,
            )
        )
    for old in previous:
        old.status = KA_SUPERSEDED
        old.superseded_by_id = new_asset.id
    if previous:
        cleanup_removed, cleanup_failed = _remote_cleanup(adapter, previous)
    _audit(
        db, actor, "knowledge.rollback", new_asset.id, version=version_no,
        summary=f"回滚发布知识资产：{new_asset.title}（{new_asset.asset_key} v{version_no} ← v{target.version_no}）",
        detail={
            "reason": reason,
            "source_asset_id": target.id,
            "source_version_no": target.version_no,
            "source_status": target.status,
            "new_version_no": version_no,
            "superseded_ids": [old.id for old in previous],
            "remote_cleanup_removed": cleanup_removed,
            "remote_cleanup_failed": cleanup_failed,
            "sync_status": new_asset.sync_status,
        },
    )
    record_approval(
        db, actor=actor, target_type="knowledge_asset", target_id=new_asset.id, target_version=version_no,
        gate="ROLLBACK", decision="approved", comment=reason, tenant_id=actor.tenant_id,
    )
    db.commit()
    db.refresh(new_asset)
    return _serialize_detail(db, actor, new_asset)


# ---------------------------------------------------------------- 同步重试 / 重新解析
def retry_sync(db: Session, actor: UserContext, asset_id: str) -> dict[str, Any]:
    if not (user_can(actor, "knowledge.write") or user_can(actor, "knowledge.publish")):
        raise forbidden("权限不足：需要 knowledge.write 或 knowledge.publish")
    asset = _load_asset(db, actor, asset_id)
    if not can_view_asset(actor, asset):
        raise not_found("知识资产", asset_id)
    if asset.status not in {KA_APPROVED, KA_PUBLISHED}:
        raise conflict(
            "INVALID_STATE_TRANSITION",
            f"仅「已审核待发布」或「已发布」资产可重试同步，当前状态「{_asset_label(asset.status)}」",
            errors=[{"field": "status", "reason": "INVALID_STATE_TRANSITION", "current": asset.status}],
        )
    if not (asset.content_text or "").strip() or not _chunks_for_asset(db, asset.id):
        raise conflict("CONTENT_EMPTY", "资产没有可同步的文本/片段，无法同步到 WeKnora")
    adapter = weknora.get_adapter(db, asset.tenant_id)
    detail = _serialize_detail(db, actor, asset)
    if not adapter.config.active:
        message = (
            "WeKnora 未配置，当前为本地证据模式；无需同步"
            if not adapter.config.configured
            else "WeKnora 连接已禁用，当前为本地证据模式；无需同步"
        )
        _audit(
            db, actor, "knowledge.retry_sync", asset.id, version=asset.version_no,
            summary=f"重试同步（未配置/未启用，保持本地证据）：{asset.title}",
            detail={"configured": False, "enabled": adapter.config.enabled, "message": message},
        )
        db.commit()
        return {
            **detail,
            "configured": False,
            "ok": False,
            "message": message,
            "sync_status": asset.sync_status or "local_only",
        }
    sync_state, sync_message, _result = _apply_sync(db, asset)
    if sync_state == "synced":
        _audit(
            db, actor, "knowledge.retry_sync", asset.id, version=asset.version_no,
            summary=f"重试同步 WeKnora 成功：{asset.title}",
            detail={"configured": True, "ok": True, "mode": adapter.config.mode, "doc_id": asset.weknora_doc_id, "kb_id": asset.weknora_kb_id},
        )
    else:
        _audit(
            db, actor, "knowledge.retry_sync", asset.id, version=asset.version_no, result="failed",
            summary=f"重试同步 WeKnora 失败：{asset.title}",
            detail={"configured": True, "ok": False, "mode": adapter.config.mode, "message": sync_message},
        )
    db.commit()
    db.refresh(asset)
    fresh = _serialize_detail(db, actor, asset)
    return {
        **fresh,
        "configured": True,
        "ok": sync_state == "synced",
        "message": sync_message,
        "sync_status": asset.sync_status,
    }


def reparse_asset(db: Session, actor: UserContext, asset_id: str) -> dict[str, Any]:
    _require(actor, "knowledge.write")
    asset = _load_asset(db, actor, asset_id)
    if asset.status not in {KA_FAILED, KA_EXTRACTED, KA_PENDING_REVIEW, KA_REJECTED}:
        raise conflict(
            "INVALID_STATE_TRANSITION",
            f"当前状态「{_asset_label(asset.status)}」不允许重新解析；已审核/已发布版本不可变",
            errors=[{"field": "status", "reason": "INVALID_STATE_TRANSITION", "current": asset.status}],
        )
    if not asset.object_uri:
        raise conflict("ORIGINAL_MISSING", "资产缺少原件对象地址，无法重新解析")
    try:
        data = get_storage().read_bytes(asset.object_uri)
    except Exception as exc:
        raise conflict("ORIGINAL_MISSING", f"原件不可读取，无法重新解析：{type(exc).__name__}")
    parsed = parse_document(asset.original_filename or f"{asset.asset_key}.bin", data)
    old_status = asset.status
    db.execute(delete(KnowledgeChunk).where(KnowledgeChunk.asset_id == asset.id))
    meta = dict(asset.metadata_json or {})
    now = utcnow()
    adapter = weknora.get_adapter(db, asset.tenant_id)
    if parsed.error is None:
        chunks = build_chunks(parsed)
        if not parsed.text.strip() or not chunks:
            parsed.error = "未抽取到可检索文本或片段"
    if parsed.error is not None:
        asset.content_text = ""
        asset.status = KA_FAILED
        meta["parse"] = {
            "status": "failed", "parser": parsed.parser, "warnings": list(parsed.warnings), "pages": parsed.pages,
            "char_count": 0, "chunk_count": 0, "ocr_used": bool(parsed.ocr_used), "parsed_at": now.isoformat(),
            "error": parsed.error,
        }
        meta["parse_error"] = parsed.error
        asset.metadata_json = meta
        _audit(
            db, actor, "knowledge.reparse", asset.id, version=asset.version_no, result="failed",
            summary=f"重新解析失败：{asset.title}（v{asset.version_no}）",
            detail={"previous_status": old_status, "status": KA_FAILED, "error": parsed.error},
        )
        db.commit()
        db.refresh(asset)
        return _serialize_detail(db, actor, asset)
    chunks = build_chunks(parsed)
    asset.content_text = parsed.text
    for chunk in chunks:
        db.add(
            KnowledgeChunk(
                asset_id=asset.id,
                chunk_no=chunk["chunk_no"],
                locator=chunk["locator"],
                text=chunk["text"],
                content_hash=chunk["content_hash"],
            )
        )
    meta["parse"] = {
        "status": "parsed", "parser": parsed.parser, "warnings": list(parsed.warnings), "pages": parsed.pages,
        "char_count": len(parsed.text), "chunk_count": len(chunks), "ocr_used": bool(parsed.ocr_used),
        "parsed_at": now.isoformat(),
    }
    meta.pop("parse_error", None)
    asset.metadata_json = meta
    asset.status = KA_PENDING_REVIEW
    asset.reviewed_by = None
    asset.reviewed_at = None
    asset.review_comment = ""
    asset.sync_status = "pending" if adapter.config.active else "local_only"
    _audit(
        db, actor, "knowledge.reparse", asset.id, version=asset.version_no,
        summary=f"重新解析成功，进入待审核：{asset.title}（v{asset.version_no}）",
        detail={
            "previous_status": old_status, "status": KA_PENDING_REVIEW, "parser": parsed.parser,
            "chunks": len(chunks), "warnings": list(parsed.warnings), "content_hash": asset.content_hash,
        },
    )
    db.commit()
    db.refresh(asset)
    return _serialize_detail(db, actor, asset)


# ---------------------------------------------------------------- 评测
def _locator_matches(actual: str, expected: str) -> bool:
    actual = _text(actual)
    expected = _text(expected)
    if not expected:
        return True
    if actual == expected:
        return True
    for sep in ("-", ":", "|", " ", "#"):
        if actual.startswith(expected + sep) or expected.startswith(actual + sep):
            return True
    return False


def _p95(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, math.ceil(0.95 * len(ordered)) - 1))
    return round(float(ordered[index]), 2)


def _is_no_answer_case(case: KnowledgeEvalCase) -> bool:
    expected = _text(case.expected_asset_key).lower()
    tags = {str(t).lower() for t in (case.tags_json or [])}
    return expected in {"", "none", "__none__", "no_answer", "n/a", "na", "-"} or bool(tags & {"no_answer", "no-answer", "insufficient", "拒答", "证据不足"})


def run_eval(db: Session, actor: UserContext) -> dict[str, Any]:
    _require(actor, "knowledge.write")
    thresholds = _eval_thresholds(db, actor.tenant_id)
    cases = list(
        db.scalars(
            select(KnowledgeEvalCase).where(KnowledgeEvalCase.tenant_id == actor.tenant_id).order_by(
                KnowledgeEvalCase.created_at.asc(), KnowledgeEvalCase.id.asc()
            )
        ).all()
    )
    details: list[dict[str, Any]] = []
    latencies: list[float] = []
    answerable = 0
    hits = 0
    citation_hits = 0
    no_answer_total = 0
    no_answer_correct = 0
    engines: set[str] = set()
    any_degraded = False
    missed_case_ids: list[str] = []
    citation_missed_case_ids: list[str] = []
    blocking_issues: list[dict[str, Any]] = []

    for case in cases:
        expected = _text(case.expected_asset_key)
        expected_locator = _text(case.expected_locator)
        no_answer = _is_no_answer_case(case)
        response = search_knowledge(
            db, actor, case.question, top_k=5, record_audit=False,
        )
        top5 = response.get("results", [])[:5]
        latency = float(response.get("took_ms") or 0.0)
        latencies.append(latency)
        engines.add(str(response.get("engine") or "local"))
        any_degraded = any_degraded or bool(response.get("degraded"))
        hit = False
        citation_ok = False
        issue = ""
        if no_answer:
            no_answer_total += 1
            if not top5:
                no_answer_correct += 1
            else:
                issue = "no_answer_not_refused"
        else:
            answerable += 1
            hit = any(r.get("asset_key") == expected for r in top5)
            citation_ok = any(
                r.get("asset_key") == expected and _locator_matches(str(r.get("locator") or ""), expected_locator)
                for r in top5
            )
            if hit:
                hits += 1
            else:
                missed_case_ids.append(case.id)
                issue = "recall_miss"
            if citation_ok:
                citation_hits += 1
            else:
                citation_missed_case_ids.append(case.id)
                if issue != "recall_miss":
                    issue = "citation_miss"
        if issue in {"recall_miss", "citation_miss", "no_answer_not_refused"}:
            blocking_issues.append({
                "case_id": case.id,
                "type": issue,
                "question": case.question,
                "expected_asset_key": expected,
                "expected_locator": expected_locator,
                "top_asset_key": top5[0].get("asset_key") if top5 else None,
                "top_locator": top5[0].get("locator") if top5 else None,
                "message": {
                    "recall_miss": "期望证据未出现在 Top5 中",
                    "citation_miss": "命中资产但引用定位不一致",
                    "no_answer_not_refused": "无答案用例返回了证据，应拒答/标注证据不足",
                }[issue],
            })
        details.append({
            "case_id": case.id,
            "question": case.question,
            "tags": list(case.tags_json or []),
            "expected_asset_key": expected,
            "expected_locator": expected_locator,
            "no_answer_expected": no_answer,
            "hit": hit,
            "citation_ok": citation_ok,
            "issue": issue,
            "latency_ms": round(latency, 2),
            "engine": response.get("engine"),
            "degraded": bool(response.get("degraded")),
            "degraded_reason": response.get("reason") or "",
            "top_asset_key": top5[0].get("asset_key") if top5 else None,
            "top_locator": top5[0].get("locator") if top5 else None,
            "retrieved": [
                {
                    "asset_id": r.get("asset_id"),
                    "asset_key": r.get("asset_key"),
                    "title": r.get("title"),
                    "version_no": r.get("version_no"),
                    "locator": r.get("locator"),
                    "score": r.get("score"),
                }
                for r in top5
            ],
        })

    recall = round(hits / answerable, 4) if answerable else 0.0
    citation = round(citation_hits / answerable, 4) if answerable else 0.0
    p95 = _p95(latencies)
    no_answer_rate = round(no_answer_correct / no_answer_total, 4) if no_answer_total else 0.0
    passed = {
        "recall_at_5": recall >= thresholds["recall_at_5"],
        "citation_accuracy": citation >= thresholds["citation_accuracy"],
        "p95_latency_ms": p95 <= thresholds["p95_latency_ms"],
    }
    overall_passed = bool(cases and all(passed.values()))
    case_count_warning = "" if len(cases) >= 30 else "评测集少于 30 条，建议补充经评审标注的问答对"
    adapter = weknora.get_adapter(db, actor.tenant_id)
    index_version = "local"
    if any("weknora" in engine for engine in engines):
        index_version = f"weknora+local:{adapter.config.kb_id}" if adapter.config.kb_id else "weknora+local"
    now = utcnow()
    params = {
        "top_k": 5,
        "thresholds": thresholds,
        "answerable_cases": answerable,
        "no_answer_cases": no_answer_total,
        "engines": sorted(engines),
        "degraded": any_degraded,
        "case_count_warning": case_count_warning,
        "missed_case_ids": missed_case_ids,
        "citation_missed_case_ids": citation_missed_case_ids,
        "blocking_issues": blocking_issues,
        "dataset_size": len(cases),
        "demo_mode": bool(get_settings().demo_mode),
    }
    run = KnowledgeEvalRun(
        tenant_id=actor.tenant_id,
        recall_at_5=recall,
        citation_accuracy=citation,
        p95_latency_ms=p95,
        no_answer_rate=no_answer_rate,
        total_cases=len(cases),
        params_json=params,
        details_json=details,
        index_version=index_version,
        created_at=now,
        created_by=actor.id,
    )
    db.add(run)
    db.flush()
    _audit(
        db, actor, "knowledge.eval_run", run.id, version=run.index_version,
        summary=(
            f"运行检索评测：{len(cases)} 条，Recall@5={recall}，引用准确率={citation}，P95={p95}ms，"
            f"{'通过' if overall_passed else '未通过'}"
        ),
        detail={
            "run_id": run.id, "total_cases": len(cases), "answerable_cases": answerable,
            "recall_at_5": recall, "citation_accuracy": citation, "p95_latency_ms": p95,
            "no_answer_rate": no_answer_rate, "thresholds": thresholds, "passed": passed,
            "overall_passed": overall_passed, "index_version": index_version,
            "engines": sorted(engines), "degraded": any_degraded,
            "missed_case_ids": missed_case_ids, "citation_missed_case_ids": citation_missed_case_ids,
        },
        object_type="knowledge_eval_run",
    )
    db.commit()
    db.refresh(run)
    return {
        "run_id": run.id,
        "metrics": {
            "recall_at_5": recall,
            "citation_accuracy": citation,
            "p95_latency_ms": p95,
            "no_answer_rate": no_answer_rate,
        },
        "recall_at_5": recall,
        "citation_accuracy": citation,
        "p95_latency_ms": p95,
        "no_answer_rate": no_answer_rate,
        "total_cases": len(cases),
        "answerable_cases": answerable,
        "no_answer_cases": no_answer_total,
        "thresholds": thresholds,
        "passed": passed,
        "overall_passed": overall_passed,
        "case_count_warning": case_count_warning,
        "missed_case_ids": missed_case_ids,
        "citation_missed_case_ids": citation_missed_case_ids,
        "blocking_issues": blocking_issues,
        "details": details,
        "index_version": index_version,
        "params": params,
        "engine": "weknora+local" if any("weknora" in engine for engine in engines) else "local",
        "degraded": any_degraded,
        "ran_at": now,
        "created_by": actor.id,
    }


__all__ = [
    "KA_FAILED",
    "overview",
    "list_assets",
    "get_asset_detail",
    "upload_asset",
    "approve_asset",
    "reject_asset",
    "publish_asset",
    "retire_asset",
    "rollback_asset",
    "retry_sync",
    "reparse_asset",
    "get_eval",
    "run_eval",
    "can_access_asset",
    "can_view_asset",
    "can_retrieve_asset",
]
