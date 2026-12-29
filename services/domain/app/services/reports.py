"""报告产物：渲染、存储、哈希、受控访问与证据快照。调用方负责 commit。"""
from __future__ import annotations

import hmac
from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..errors import AppError
from ..matching import evidence as ev
from ..models import EvidenceRef, KnowledgeAsset, ReportArtifact, Scheme
from ..reports import renderer
from ..security import new_access_key, sha256_text
from ..storage import get_storage

REPORT_CSP = "default-src 'none'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'"
REPORT_HEADERS = {
    "Content-Security-Policy": REPORT_CSP,
    "X-Content-Type-Options": "nosniff",
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def report_summary(scheme: Scheme) -> dict[str, Any]:
    available = bool(scheme.report_uri and scheme.report_hash)
    base = f"/api/v1/reports/{scheme.id}/{scheme.version_no}/{scheme.report_access_key}" if scheme.report_access_key else ""
    return {
        "available": available,
        "inline_url": (base + "/html") if available and base else None,
        "html_url": (base + "/html") if available and base else None,
        "download_url": (base + "/html?download=1") if available and base else None,
        "annotated_url": (base + "/annotated") if available and base else None,
        "content_hash": scheme.report_hash or "",
        "generated_at": _iso(scheme.report_generated_at),
        "template_version": scheme.report_template_version or renderer.TEMPLATE_VERSION,
        "access_key": scheme.report_access_key or "",
    }


def render_and_store(db: Session, scheme: Scheme, detail: dict[str, Any], *, kind: str,
                     generated_at: datetime | None = None) -> ReportArtifact:
    """渲染报告、写入对象存储与 ReportArtifact，并更新 scheme 的报告元数据。"""
    now = generated_at or _utcnow()
    html = renderer.render_report_html(detail, kind=kind, generated_at=_iso(now) or "")
    digest = sha256_text(html)
    storage = get_storage()
    stored = storage.save_bytes(
        html.encode("utf-8"), category="reports", filename=f"{kind}.html",
        mime="text/html; charset=utf-8", key=f"{scheme.id}/v{scheme.version_no}/{kind}.html",
    )
    artifact = ReportArtifact(
        tenant_id=scheme.tenant_id, scheme_id=scheme.id, scheme_version=scheme.version_no,
        template_version=renderer.TEMPLATE_VERSION, content_hash=digest, object_uri=stored.uri, kind=kind,
    )
    db.add(artifact)
    db.flush()
    if not scheme.report_access_key:
        scheme.report_access_key = new_access_key()
    scheme.report_uri = stored.uri
    scheme.report_hash = digest
    scheme.report_generated_at = now
    scheme.report_template_version = renderer.TEMPLATE_VERSION
    db.flush()
    return artifact


def ensure_report_html(db: Session, scheme: Scheme, detail: dict[str, Any]) -> str:
    """读取已生成报告；缺失时重建草案（封存件重建必须与记录哈希一致，否则拒绝提供）。"""
    storage = get_storage()
    if scheme.report_uri and storage.exists(scheme.report_uri):
        return storage.read_text(scheme.report_uri)
    kind = "sealed" if scheme.status == "sealed" else "draft"
    generated = scheme.report_generated_at or _utcnow()
    html = renderer.render_report_html(detail, kind=kind, generated_at=_iso(generated) or "")
    digest = sha256_text(html)
    if kind == "sealed" and scheme.report_hash and digest != scheme.report_hash:
        raise AppError(
            409, "REPORT_INTEGRITY_ERROR",
            "封存报告文件缺失且重建内容与记录哈希不一致，拒绝提供不一致内容，请联系管理员恢复归档产物",
            "sealed report missing and re-render hash mismatch",
        )
    stored = storage.save_bytes(
        html.encode("utf-8"), category="reports", filename=f"{kind}.html",
        mime="text/html; charset=utf-8", key=f"{scheme.id}/v{scheme.version_no}/{kind}.html",
    )
    if not scheme.report_hash:
        scheme.report_hash = digest
        scheme.report_uri = stored.uri
        scheme.report_generated_at = generated
        scheme.report_template_version = renderer.TEMPLATE_VERSION
    db.add(ReportArtifact(
        tenant_id=scheme.tenant_id, scheme_id=scheme.id, scheme_version=scheme.version_no,
        template_version=renderer.TEMPLATE_VERSION, content_hash=digest, object_uri=stored.uri, kind=kind,
    ))
    db.flush()
    return html


def validate_report_access(db: Session, scheme_id: str, version_no: int, access_key: str) -> Scheme:
    scheme = db.get(Scheme, scheme_id)
    if scheme is None or int(scheme.version_no) != int(version_no):
        raise AppError(404, "REPORT_ACCESS_DENIED", "报告不存在或方案版本不匹配", "report not found or version mismatch")
    expected = scheme.report_access_key or ""
    provided = access_key or ""
    if not expected or not hmac.compare_digest(expected.encode("utf-8"), provided.encode("utf-8")):
        raise AppError(403, "REPORT_ACCESS_DENIED", "报告访问令牌无效或已失效，无权访问该报告", "invalid report access key")
    return scheme


def get_evidence_page(db: Session, scheme: Scheme, ref_id: str, *, today: date | None = None) -> str:
    ref = db.scalar(select(EvidenceRef).where(EvidenceRef.id == ref_id, EvidenceRef.scheme_id == scheme.id))
    if ref is None:
        raise AppError(404, "NOT_FOUND", "证据引用不存在或不属于该方案版本", f"evidence ref {ref_id} not found")
    asset = db.get(KnowledgeAsset, ref.knowledge_asset_id) if ref.knowledge_asset_id else None
    day = today or _utcnow().date()
    reachable = False
    reason = ""
    if asset is None:
        reason = "知识资产记录已不存在（可能被删除或迁移）"
    elif asset.status != "published":
        reason = f"知识资产当前状态为 {asset.status}（非 published），原文不可直接访问"
    elif ref.asset_version is not None and asset.version_no != ref.asset_version:
        reason = f"资产当前版本为 v{asset.version_no}，引用版本 v{ref.asset_version} 已被替代或更新"
    elif asset.valid_from and asset.valid_from > day:
        reason = "资产尚未生效"
    elif asset.valid_to and asset.valid_to < day:
        reason = f"资产已于 {asset.valid_to.isoformat()} 过期"
    else:
        reachable = True
    resource = ev.asset_metadata(asset) if asset is not None else {}
    ref_dict = {
        "id": ref.id,
        "locator": ref.locator,
        "claim": ref.claim,
        "evidence_level": ref.evidence_level,
        "confidence": ref.confidence,
        "quote": ref.quote,
        "quote_hash": ref.quote_hash,
        "url": ref.url,
        "captured_at": _iso(ref.captured_at),
        "asset_version": ref.asset_version,
    }
    scheme_dict = {
        "id": scheme.id,
        "code": "",
        "version_label": f"v{scheme.version_no}.0",
        "route_code": scheme.route_code,
    }
    # 方案编号（如存在需求）仅用于展示
    try:
        from ..models import Requirement

        req = db.get(Requirement, scheme.requirement_id)
        if req is not None:
            scheme_dict["code"] = req.code
    except Exception:
        pass
    return renderer.render_evidence_html(
        ref=ref_dict, asset=resource, scheme=scheme_dict, reachable=reachable,
        unreachable_reason=reason, generated_at=_iso(_utcnow()) or "",
    )
