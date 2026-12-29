"""需求域服务：附件解析、需求 360 详情、澄清编排、G0 基线冻结与记忆候选。

调用方（router）负责 commit；所有写操作在同一事务内写审计。
"""
from __future__ import annotations

import copy
import io
import mimetypes
import re
from datetime import date, datetime, time, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..auth import UserContext, user_can
from ..config import get_settings
from ..constants import REQUIREMENT_STATUS_LABELS, SCHEME_STATUS_LABELS
from ..context import get_trace_id
from ..db_types import utcnow
from ..errors import AppError, conflict, not_found, validation_error
from ..matching.properties import (
    PROPERTY_SCHEMA,
    convert_unit,
    normalize_condition,
    normalize_unit,
    property_meta,
    validate_property_record,
)
from ..models import (
    AgentRun,
    Approval,
    Attachment,
    AuditEvent,
    Customer,
    ImageMatchRun,
    MemoryEntry,
    Message,
    Requirement,
    RequirementBaseline,
    Scheme,
    User,
)
from ..security import sha256_bytes, sha256_text
from ..storage import get_storage
from . import clarification as clar
from . import customers as cust_svc
from . import images as image_svc
from .audit import record_approval, write_audit
from .requirement_tokens import attachment_content_url

IMAGE_EXTS = {"jpg", "jpeg", "png", "webp"}
TEXT_EXTS = {"txt", "csv"}
DOC_EXTS = {"pdf", "docx", "xlsx", "xls"}
ALLOWED_EXTS = IMAGE_EXTS | TEXT_EXTS | DOC_EXTS
BLOCKED_EXTS = {
    "exe", "dll", "msi", "bat", "cmd", "com", "scr", "ps1", "vbs", "vbe", "js", "jse", "jar", "sh", "app",
    "pif", "cpl", "hta", "wsf", "lnk", "reg", "docm", "xlsm", "xltm", "xlam", "pptm", "ppsm", "potm", "dotm", "ppam",
}
ALLOWED_IMAGE_MIMES = {"image/jpeg", "image/png", "image/webp"}
MAX_EXTRACTED_CHARS = 200_000
CLOSED_REQUIREMENT_STATUSES = {"archived", "cancelled"}
POST_BASELINE_STATUSES = {
    "baseline_confirmed", "matching", "optimizing", "researching", "recommending", "verifying",
    "needs_evidence", "failed", "feedback_triage", "awaiting_confirm",
}
FEEDBACK_SCHEME_STATUSES = {"awaiting_g1", "awaiting_g2", "sealed", "rejected"}


# ---------------------------------------------------------------- 基础工具
def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def _audit(db: Session, actor: UserContext, *, action: str, object_type: str, object_id: str | None, summary: str,
           detail: dict[str, Any] | None = None, version: str | int | None = None, result: str = "success") -> None:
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


def _ext(name: str) -> str:
    base = (name or "").replace("\\", "/").split("/")[-1]
    return base.rsplit(".", 1)[-1].lower() if "." in base else ""


def _safe_original_name(name: str | None) -> str:
    raw = (name or "file").replace("\\", "/").split("/")[-1].strip()
    return raw[:240] or "file"


def ensure_requirement_open(req: Requirement) -> None:
    if req.status in CLOSED_REQUIREMENT_STATUSES or req.archived_at is not None:
        raise conflict(
            "INVALID_STATE",
            "需求已归档或已取消，不能继续修改",
            errors=[{"field": "status", "reason": req.status}],
        )


# ---------------------------------------------------------------- 文本/文件解析
def decode_text_bytes(data: bytes) -> str:
    if not data:
        return ""
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return data.decode("utf-16")
        except UnicodeDecodeError:
            pass
    for enc in ("utf-8-sig", "utf-8", "gb18030", "big5"):
        try:
            return data.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return data.decode("utf-8", errors="replace")


def document_text(filename: str, data: bytes) -> str:
    """解析文档文本（pdf/docx/xlsx/xls/csv/txt）；失败抛 ValueError（由调用方决定是否容错）。"""
    ext = _ext(filename)
    text = ""
    if ext in TEXT_EXTS:
        text = decode_text_bytes(data)
    elif ext == "pdf":
        try:
            import pymupdf  # type: ignore
        except Exception:  # pragma: no cover - 兼容旧包名
            import fitz as pymupdf  # type: ignore
        try:
            doc = pymupdf.open(stream=data, filetype="pdf")
        except Exception as exc:
            raise ValueError(f"PDF 无法打开：{exc}") from exc
        try:
            parts: list[str] = []
            for page in doc:
                parts.append(page.get_text("text") or "")
                if sum(len(p) for p in parts) > MAX_EXTRACTED_CHARS:
                    break
            text = "\n".join(parts)
        finally:
            try:
                doc.close()
            except Exception:
                pass
    elif ext == "docx":
        try:
            from docx import Document  # type: ignore
        except Exception as exc:  # pragma: no cover
            raise ValueError("缺少 python-docx 组件，无法解析 DOCX") from exc
        try:
            document = Document(io.BytesIO(data))
        except Exception as exc:
            raise ValueError(f"DOCX 无法打开：{exc}") from exc
        parts = [p.text for p in document.paragraphs if p.text]
        for table in document.tables:
            for row in table.rows:
                cells = [c.text.strip() for c in row.cells]
                if any(cells):
                    parts.append("\t".join(cells))
        text = "\n".join(parts)
    elif ext == "xlsx":
        try:
            import openpyxl  # type: ignore
        except Exception as exc:  # pragma: no cover
            raise ValueError("缺少 openpyxl 组件，无法解析 XLSX") from exc
        try:
            wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        except Exception as exc:
            raise ValueError(f"XLSX 无法打开：{exc}") from exc
        try:
            parts = []
            for ws in wb.worksheets:
                parts.append(f"[{ws.title}]")
                for idx, row in enumerate(ws.iter_rows(values_only=True)):
                    if idx >= 2000:
                        parts.append("…（行数过多，已截断）")
                        break
                    cells = ["" if v is None else str(v) for v in row[:60]]
                    if any(c.strip() for c in cells):
                        parts.append("\t".join(cells))
                    if sum(len(p) for p in parts) > MAX_EXTRACTED_CHARS:
                        break
            text = "\n".join(parts)
        finally:
            try:
                wb.close()
            except Exception:
                pass
    elif ext == "xls":
        try:
            import xlrd  # type: ignore
        except Exception as exc:  # pragma: no cover
            raise ValueError("缺少 xlrd 组件，无法解析 XLS") from exc
        try:
            book = xlrd.open_workbook(file_contents=data)
        except Exception as exc:
            raise ValueError(f"XLS 无法打开：{exc}") from exc
        parts = []
        for sheet in book.sheets():
            parts.append(f"[{sheet.name}]")
            for r in range(min(sheet.nrows, 2000)):
                cells = [str(sheet.cell_value(r, c)) for c in range(min(sheet.ncols, 60))]
                if any(c.strip() for c in cells):
                    parts.append("\t".join(cells))
        text = "\n".join(parts)
    else:
        raise ValueError(f"不支持的文档类型：{ext or '未知'}")
    text = (text or "").strip()
    if len(text) > MAX_EXTRACTED_CHARS:
        text = text[:MAX_EXTRACTED_CHARS] + "\n…（内容过长，已截断）"
    return text


def attachment_to_dict(att: Attachment, *, content_url: str | None = None) -> dict[str, Any]:
    ext = _ext(att.original_name)
    is_image = ext in IMAGE_EXTS or (att.mime or "").startswith("image/")
    iq = att.image_quality_json if isinstance(att.image_quality_json, dict) else {}
    return {
        "id": att.id,
        "entity_type": att.entity_type,
        "entity_id": att.entity_id,
        "kind": att.kind,
        "original_name": att.original_name,
        "mime": att.mime,
        "size": att.size,
        "sha256": att.sha256,
        "parse_status": att.parse_status,
        "parse_error": att.parse_error,
        "is_image": is_image,
        "image_quality": iq.get("quality"),
        "image_analysis": iq,
        "extracted_text": att.extracted_text or "",
        "ocr_text": att.ocr_text or "",
        "content_url": content_url if content_url is not None else attachment_content_url(att.id),
        "uploaded_by": att.uploaded_by,
        "created_at": _iso(att.created_at),
    }


# ---------------------------------------------------------------- 需求读取/版本
def get_requirement(db: Session, user: UserContext, requirement_id: str) -> Requirement:
    req = db.scalar(
        select(Requirement).where(Requirement.id == requirement_id, Requirement.tenant_id == user.tenant_id).limit(1)
    )
    if req is None:
        raise not_found("需求", requirement_id)
    return req


def current_baseline(db: Session, req: Requirement) -> RequirementBaseline | None:
    if req.current_baseline_id:
        row = db.scalar(
            select(RequirementBaseline).where(
                RequirementBaseline.id == req.current_baseline_id,
                RequirementBaseline.requirement_id == req.id,
                RequirementBaseline.tenant_id == req.tenant_id,
            ).limit(1)
        )
        if row is not None:
            return row
    return db.scalar(
        select(RequirementBaseline)
        .where(RequirementBaseline.requirement_id == req.id, RequirementBaseline.tenant_id == req.tenant_id)
        .order_by(RequirementBaseline.is_current.desc(), RequirementBaseline.version_no.desc())
        .limit(1)
    )


def all_baselines(db: Session, req: Requirement) -> list[RequirementBaseline]:
    return list(
        db.scalars(
            select(RequirementBaseline)
            .where(RequirementBaseline.requirement_id == req.id, RequirementBaseline.tenant_id == req.tenant_id)
            .order_by(RequirementBaseline.version_no.desc())
        ).all()
    )


def all_schemes(db: Session, req: Requirement) -> list[Scheme]:
    return list(
        db.scalars(
            select(Scheme)
            .where(Scheme.requirement_id == req.id, Scheme.tenant_id == req.tenant_id)
            .order_by(Scheme.version_no.desc())
        ).all()
    )


def current_scheme(db: Session, req: Requirement, schemes: list[Scheme] | None = None) -> Scheme | None:
    rows = schemes if schemes is not None else all_schemes(db, req)
    if not rows:
        return None
    by_id = {s.id: s for s in rows}
    if req.active_scheme_id and req.active_scheme_id in by_id:
        return by_id[req.active_scheme_id]
    return rows[0]


def baseline_to_dict(b: RequirementBaseline, names: dict[str, str]) -> dict[str, Any]:
    return {
        "id": b.id,
        "requirement_id": b.requirement_id,
        "version_no": b.version_no,
        "version_label": f"R{b.version_no}",
        "profile_json": b.profile_json or {},
        "weight_json": b.weight_json or {},
        "schema_version": b.schema_version,
        "change_reason": b.change_reason,
        "confirmed_by": b.confirmed_by,
        "confirmed_by_name": names.get(b.confirmed_by or "", ""),
        "confirmed_at": _iso(b.confirmed_at),
        "is_current": bool(b.is_current),
        "created_at": _iso(b.created_at),
    }


def baseline_summary(b: RequirementBaseline, names: dict[str, str]) -> dict[str, Any]:
    full = baseline_to_dict(b, names)
    full.pop("profile_json", None)
    full.pop("weight_json", None)
    return full


def scheme_summary(s: Scheme, current_id: str | None) -> dict[str, Any]:
    return {
        "id": s.id,
        "requirement_id": s.requirement_id,
        "baseline_id": s.baseline_id,
        "parent_scheme_id": s.parent_scheme_id,
        "version_no": s.version_no,
        "version_label": f"V{s.version_no}",
        "status": s.status,
        "status_label": SCHEME_STATUS_LABELS.get(s.status, s.status),
        "route_code": s.route_code,
        "confidence": s.confidence,
        "summary": s.summary,
        "created_at": _iso(s.created_at),
        "updated_at": _iso(s.updated_at),
        "sealed_at": _iso(s.sealed_at),
        "report_generated_at": _iso(s.report_generated_at),
        "is_current": bool(current_id is not None and s.id == current_id),
        "is_demo": bool(s.is_demo),
    }


def _names(db: Session, tenant_id: str) -> dict[str, str]:
    return {u.id: u.name for u in db.scalars(select(User).where(User.tenant_id == tenant_id)).all()}


def requirement_item(req: Requirement, customer_name: str, owner_name: str, ver: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": req.id,
        "code": req.code,
        "title": req.title,
        "customer_id": req.customer_id,
        "customer_name": customer_name,
        "description": req.description,
        "status": req.status,
        "status_label": REQUIREMENT_STATUS_LABELS.get(req.status, req.status),
        "route_code": req.route_code,
        "progress": req.progress,
        "current_version": ver.get("current_version"),
        "latest_scheme_id": ver.get("latest_scheme_id"),
        "current_baseline_version": ver.get("current_baseline_version"),
        "owner_id": req.owner_id,
        "owner_name": owner_name,
        "updated_at": _iso(req.updated_at),
        "created_at": _iso(req.created_at),
        "is_demo": bool(req.is_demo),
    }


# ---------------------------------------------------------------- 需求列表
def _parse_bound(raw: Any, end: bool, field: str) -> datetime | None:
    if raw is None or str(raw).strip() == "":
        return None
    s = str(raw).strip()
    try:
        if len(s) <= 10:
            d = date.fromisoformat(s)
            return datetime.combine(d, time.max if end else time.min, tzinfo=timezone.utc)
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError as exc:
        raise validation_error(
            "日期筛选格式不正确（应为 YYYY-MM-DD 或 ISO 时间）",
            errors=[{"field": field, "reason": "invalid_datetime"}],
        ) from exc


def list_requirements(
    db: Session,
    user: UserContext,
    *,
    customer_id: str | None = None,
    q: str | None = None,
    date_from: Any = None,
    date_to: Any = None,
    date_field: str = "updated_at",
    status: str | None = None,
    route: str | None = None,
    owner_id: str | None = None,
    page: int = 1,
    page_size: int = 20,
    sort: str = "updated_at",
) -> dict[str, Any]:
    if date_field not in ("updated_at", "created_at"):
        raise validation_error("date_field 仅支持 updated_at / created_at", errors=[{"field": "date_field", "reason": "invalid"}])
    d_from = _parse_bound(date_from, False, "date_from")
    d_to = _parse_bound(date_to, True, "date_to")
    tenant_id = user.tenant_id
    stmt = (
        select(Requirement, Customer.name)
        .join(Customer, Customer.id == Requirement.customer_id)
        .where(Requirement.tenant_id == tenant_id)
    )
    if customer_id:
        stmt = stmt.where(Requirement.customer_id == customer_id)
    if status:
        stmt = stmt.where(Requirement.status == status)
    if route:
        stmt = stmt.where(Requirement.route_code == route)
    if owner_id:
        stmt = stmt.where(Requirement.owner_id == owner_id)
    col = Requirement.updated_at if date_field == "updated_at" else Requirement.created_at
    if d_from is not None:
        stmt = stmt.where(col >= d_from)
    if d_to is not None:
        stmt = stmt.where(col <= d_to)
    rows = db.execute(stmt).all()
    names = _names(db, tenant_id)
    ql = (q or "").strip().lower()
    filtered: list[tuple[Requirement, str]] = []
    for req, customer_name in rows:
        if ql:
            hay = "\n".join([req.code or "", req.title or "", req.description or "", customer_name or ""]).lower()
            if ql not in hay:
                continue
        filtered.append((req, customer_name or ""))

    # 排序
    key = (sort or "updated_at").strip()
    desc = True
    if key.startswith("-"):
        key = key[1:]
    elif key.startswith("+"):
        key = key[1:]
        desc = False
    elif key in ("code", "title"):
        desc = False
    min_dt = datetime.min.replace(tzinfo=timezone.utc)
    sort_map = {
        "updated_at": lambda pair: pair[0].updated_at or min_dt,
        "created_at": lambda pair: pair[0].created_at or min_dt,
        "code": lambda pair: (pair[0].code or ""),
        "title": lambda pair: (pair[0].title or "").lower(),
        "progress": lambda pair: pair[0].progress or 0,
        "status": lambda pair: (pair[0].status or ""),
    }
    keyfn = sort_map.get(key, sort_map["updated_at"])
    filtered.sort(key=lambda pair: pair[0].id)
    filtered.sort(key=keyfn, reverse=desc)

    total = len(filtered)
    page = max(1, int(page or 1))
    page_size = max(1, min(100, int(page_size or 20)))
    start = (page - 1) * page_size
    items = []
    for req, customer_name in filtered[start : start + page_size]:
        ver = cust_svc.requirement_current_version(db, req)
        items.append(requirement_item(req, customer_name, names.get(req.owner_id or "", ""), ver))
    return {"items": items, "total": total, "page": page, "page_size": page_size}


# ---------------------------------------------------------------- 需求详情
def current_profile(db: Session, req: Requirement) -> dict[str, Any]:
    if req.profile_draft_json:
        return req.profile_draft_json
    baseline = current_baseline(db, req)
    if baseline is not None and baseline.profile_json:
        return baseline.profile_json
    # 新建且尚未澄清时画像草稿为空对象（按契约返回 {}；缺口在读取时按信号重算）
    return {}


def _comparable_profile(profile: dict[str, Any] | None) -> dict[str, Any]:
    """用于“画像是否变化”的比较：忽略已关闭冲突的历史条目（保持原值不应产生新基线版本）。"""
    p = clar.normalize_profile(copy.deepcopy(profile or {}))
    p["conflicts"] = [c for c in p.get("conflicts", []) if c.get("status", "open") == "open"]
    return clar.freeze_profile(p)


def profiles_equivalent(a: dict[str, Any] | None, b: dict[str, Any] | None) -> bool:
    if not a and not b:
        return True
    return _comparable_profile(a) == _comparable_profile(b)


def allowed_actions(user: UserContext, req: Requirement, baseline: RequirementBaseline | None, scheme: Scheme | None) -> dict[str, bool]:
    status = req.status
    open_req = status not in CLOSED_REQUIREMENT_STATUSES and req.archived_at is None
    can_write = user_can(user, "requirements.write")
    same_baseline = scheme is not None and baseline is not None and scheme.baseline_id == baseline.id
    return {
        "can_analyze": bool(can_write and open_req and status != "delivered"),
        "can_confirm_g0": bool(
            user_can(user, "requirements.baseline") and status in ("received", "clarifying", "feedback_triage")
        ),
        "can_generate_scheme": bool(
            user_can(user, "schemes.generate")
            and baseline is not None
            and status in POST_BASELINE_STATUSES
            and (scheme is None or scheme.baseline_id == baseline.id or status in ("feedback_triage", "failed", "needs_evidence"))
        ),
        "can_g1": bool(user_can(user, "schemes.g1") and scheme is not None and scheme.status == "awaiting_g1" and same_baseline),
        "can_g2": bool(user_can(user, "schemes.g2") and scheme is not None and scheme.status == "awaiting_g2" and same_baseline),
        "can_feedback": bool(
            user_can(user, "requirements.feedback") and scheme is not None and scheme.status in FEEDBACK_SCHEME_STATUSES
        ),
        "can_upload_attachment": bool(can_write and open_req and status != "delivered"),
        "can_dialogue": bool(can_write and open_req and status != "delivered"),
    }


def build_requirement_detail(db: Session, user: UserContext, req: Requirement) -> dict[str, Any]:
    tenant_id = req.tenant_id
    names = _names(db, tenant_id)
    customer = db.scalar(select(Customer).where(Customer.id == req.customer_id, Customer.tenant_id == tenant_id).limit(1))
    customer_name = customer.name if customer is not None else ""
    baseline = current_baseline(db, req)
    baselines = all_baselines(db, req)
    schemes = all_schemes(db, req)
    scheme = current_scheme(db, req, schemes)
    current_scheme_id = scheme.id if scheme is not None else None
    ver = cust_svc.requirement_current_version(db, req)

    raw_profile = current_profile(db, req)
    p_copy = clar.normalize_profile(copy.deepcopy(raw_profile))
    round_gaps = clar.current_round(p_copy, 3)
    all_gaps = list(copy.deepcopy(p_copy.get("gap_questions", [])))
    profile_out = clar.freeze_profile(p_copy) if raw_profile else {}
    open_gaps = [g for g in all_gaps if g.get("status") == "open"]
    open_conflicts = [c for c in profile_out.get("conflicts", []) if c.get("status", "open") == "open"]

    customer_obj: dict[str, Any] = {
        "id": customer.id if customer is not None else req.customer_id,
        "name": customer_name,
        "uscc_masked": cust_svc.mask_uscc(customer.uscc) if customer is not None else "",
        "industry": customer.industry if customer is not None else "",
        "region": customer.region if customer is not None else "",
        "status": customer.status if customer is not None else "",
        "owner_id": customer.owner_id if customer is not None else None,
        "owner_name": names.get((customer.owner_id if customer is not None else None) or "", ""),
    }
    if customer is not None and cust_svc.full_field_access(user):
        customer_obj["uscc"] = customer.uscc

    detail: dict[str, Any] = {
        "id": req.id,
        "code": req.code,
        "title": req.title,
        "customer_id": req.customer_id,
        "customer_name": customer_name,
        "description": req.description,
        "owner_id": req.owner_id,
        "owner_name": names.get(req.owner_id or "", ""),
        "status": req.status,
        "status_label": REQUIREMENT_STATUS_LABELS.get(req.status, req.status),
        "route_code": req.route_code,
        "progress": req.progress,
        "current_version": ver.get("current_version"),
        "latest_scheme_id": ver.get("latest_scheme_id"),
        "current_baseline_version": ver.get("current_baseline_version"),
        "current_baseline_id": req.current_baseline_id,
        "active_scheme_id": req.active_scheme_id,
        "current_scheme_id": current_scheme_id,
        "is_demo": bool(req.is_demo),
        "error_message": req.error_message or "",
        "created_by": req.created_by,
        "created_at": _iso(req.created_at),
        "updated_at": _iso(req.updated_at),
        "archived_at": _iso(req.archived_at),
        "customer": customer_obj,
        "profile": profile_out,
        "baseline": baseline_to_dict(baseline, names) if baseline is not None else None,
        "baselines": [baseline_summary(b, names) for b in baselines],
        "gap_questions": round_gaps,
        "all_gap_questions": all_gaps,
        "gaps": all_gaps,
        "open_gap_count": len(open_gaps),
        "blocking_gap_count": len([g for g in open_gaps if g.get("blocking")]),
        "conflicts": profile_out.get("conflicts", []),
        "open_conflicts": open_conflicts,
        "assumptions": profile_out.get("assumptions", []),
        "unknowns": profile_out.get("unknowns", []),
        "schemes": [scheme_summary(s, current_scheme_id) for s in schemes],
        "attachments": [],
        "messages": [],
        "image_analysis": None,
        "memories": [],
        "approvals": [],
        "allowed_actions": allowed_actions(user, req, baseline, scheme),
    }

    # 附件
    atts = db.scalars(
        select(Attachment)
        .where(Attachment.entity_type == "requirement", Attachment.entity_id == req.id, Attachment.tenant_id == tenant_id)
        .order_by(Attachment.created_at.asc(), Attachment.id.asc())
    ).all()
    detail["attachments"] = [attachment_to_dict(a) for a in atts]

    # 消息
    msgs = db.scalars(
        select(Message)
        .where(Message.requirement_id == req.id, Message.tenant_id == tenant_id)
        .order_by(Message.created_at.asc(), Message.id.asc())
    ).all()
    detail["messages"] = [
        {
            "id": m.id,
            "role": m.role,
            "content": m.content_json if isinstance(m.content_json, dict) else {"text": str(m.content_json or "")},
            "created_at": _iso(m.created_at),
            "run_id": m.run_id,
        }
        for m in msgs
    ]

    # 以图找品运行记录作为图片分析线索（不写入画像；只读展示）
    runs = db.scalars(
        select(ImageMatchRun)
        .where(ImageMatchRun.requirement_id == req.id, ImageMatchRun.tenant_id == tenant_id)
        .order_by(ImageMatchRun.created_at.desc())
    ).all()
    detail["image_candidates"] = []
    if runs:
        analysis = [
            {
                "run_id": r.id,
                "attachment_id": r.attachment_id,
                "quality": (r.quality_json or {}).get("quality"),
                "differences": (r.quality_json or {}).get("differences"),
                "candidates": r.candidates_json or [],
                "engine": r.engine,
                "params_version": r.params_version,
                "created_at": _iso(r.created_at),
                "content_url": attachment_content_url(r.attachment_id) if r.attachment_id else None,
                "disclaimer": image_svc.DISCLAIMER,
                "status": "pending_confirmation",
            }
            for r in runs
        ]
        detail["image_analysis"] = analysis
        # 前端 ProfileView 读取 image_candidates；候选均为待确认线索，不写入画像
        detail["image_candidates"] = [c for run in analysis for c in run.get("candidates", [])]

    # 项目记忆（候选/已确认/已撤回等全部列示，由记忆治理接口确认）
    mems = db.scalars(
        select(MemoryEntry)
        .where(MemoryEntry.scope_id == req.id, MemoryEntry.tenant_id == tenant_id)
        .order_by(MemoryEntry.created_at.desc())
    ).all()
    detail["memories"] = [
        {
            "id": m.id,
            "scope": m.scope,
            "scope_id": m.scope_id,
            "user_id": m.user_id,
            "key": m.key,
            "summary": m.summary,
            "source_ref": m.source_ref,
            "permission": m.permission,
            "status": m.status,
            "confirmed_by": m.confirmed_by,
            "confirmed_at": _iso(m.confirmed_at),
            "created_at": _iso(m.created_at),
            "updated_at": _iso(m.updated_at),
        }
        for m in mems
    ]

    # 审批（G0 等；含反馈流程在 requirement_baseline 上记录的 G0 审批）
    approval_target_ids = [req.id] + [b.id for b in baselines]
    approvals = db.scalars(
        select(Approval)
        .where(
            Approval.target_type.in_(["requirement", "requirement_baseline", "baseline"]),
            Approval.target_id.in_(approval_target_ids),
            Approval.tenant_id == tenant_id,
        )
        .order_by(Approval.created_at.asc())
    ).all()
    detail["approvals"] = [
        {
            "id": a.id,
            "target_type": a.target_type,
            "target_id": a.target_id,
            "target_version": a.target_version,
            "gate": a.gate,
            "decision": a.decision,
            "actor_id": a.actor_id,
            "actor_name": names.get(a.actor_id or "", ""),
            "actor_role": a.actor_role,
            "comment": a.comment,
            "created_at": _iso(a.created_at),
        }
        for a in approvals
    ]
    return detail


# ---------------------------------------------------------------- 附件上传
def store_requirement_attachment(
    db: Session,
    user: UserContext,
    req: Requirement,
    *,
    filename: str | None,
    content_type: str | None,
    data: bytes,
) -> Attachment:
    settings = get_settings()
    original_name = _safe_original_name(filename)
    ext = _ext(original_name)
    if ext in BLOCKED_EXTS or data[:2] == b"MZ" or data[:4] == b"\x7fELF":
        raise AppError(
            422,
            "UPLOAD_REJECTED",
            f"不支持的文件类型：{original_name}（禁止可执行文件/宏文件）",
            errors=[{"field": "file", "reason": "unsupported_type", "filename": original_name}],
        )
    if ext not in ALLOWED_EXTS:
        raise AppError(
            422,
            "UPLOAD_REJECTED",
            f"不支持的文件类型：{original_name}；支持图片 jpg/jpeg/png/webp 与 pdf/docx/xlsx/xls/csv/txt",
            errors=[{"field": "file", "reason": "unsupported_type", "filename": original_name}],
        )
    if len(data) == 0:
        raise AppError(422, "UPLOAD_REJECTED", f"文件为空：{original_name}", errors=[{"field": "file", "reason": "empty"}])
    if len(data) > settings.upload_max_mb * 1024 * 1024:
        raise AppError(
            413,
            "UPLOAD_REJECTED",
            f"文件过大：{original_name}（上限 {settings.upload_max_mb} MB）",
            errors=[{"field": "file", "reason": "too_large", "filename": original_name}],
        )
    ensure_requirement_open(req)

    mime = (content_type or "").split(";")[0].strip() or mimetypes.guess_type(original_name)[0] or "application/octet-stream"
    storage = get_storage()
    stored = storage.save_bytes(data, category=f"requirements/{req.id}", filename=original_name, mime=mime)
    att = Attachment(
        tenant_id=user.tenant_id,
        entity_type="requirement",
        entity_id=req.id,
        kind="requirement_upload",
        original_name=original_name,
        mime=mime,
        size=len(data),
        sha256=sha256_bytes(data),
        object_uri=stored.uri,
        parse_status="parsed",
        parse_error="",
        extracted_text="",
        ocr_text="",
        uploaded_by=user.id,
    )
    if ext in IMAGE_EXTS:
        try:
            info = image_svc.analyze_image(data, original_name)
            quality = info["quality"]
            normalized_bytes = info["normalized_bytes"]
            normalized_mime = info["normalized_mime"]
            stored_norm = storage.save_bytes(
                normalized_bytes,
                category=f"requirements/{req.id}/normalized",
                filename=f"normalized_{original_name.rsplit('.', 1)[0]}.png",
                mime=normalized_mime,
            )
            att.image_quality_json = {
                "quality": quality,
                "differences": info["differences"],
                "normalized_uri": stored_norm.uri,
                "normalized_mime": normalized_mime,
                "note": "归一化派生图仅用于可读性参考，不代表真实色号或材料结论；原件与哈希保持不变",
            }
            ocr_text, ocr_warning = image_svc.ocr_image_bytes(data, original_name)
            att.image_quality_json["ocr"] = {
                "enabled": bool(settings.ocr_enabled),
                "text_length": len(ocr_text),
                "warning": ocr_warning,
                "note": "" if ocr_text else "未执行/未取得 OCR 文本，图片仅作为形态与外观线索，不推断材质",
            }
            att.ocr_text = ocr_text or ""
            att.extracted_text = ocr_text or ""
            att.parse_status = "parsed"
        except Exception as exc:
            # 解析失败不使整个上传失败：原件保留，错误记录在附件上
            att.parse_status = "error"
            att.parse_error = f"图片解析失败：{exc}"[:500]
            att.image_quality_json = {}
    else:
        try:
            text = document_text(original_name, data)
            att.extracted_text = text or ""
            if text.strip():
                att.parse_status = "parsed"
                att.parse_error = ""
            else:
                att.parse_status = "empty"
                att.parse_error = "未提取到文本（可能为扫描件/图片型文档或空文件）；可补拍或重新上传可复制文本的版本"
        except Exception as exc:
            att.parse_status = "error"
            att.parse_error = f"解析失败：{exc}"[:500]
    db.add(att)
    db.flush()
    req.updated_at = utcnow()
    _audit(
        db,
        user,
        action="requirement.attachment_uploaded",
        object_type="requirement",
        object_id=req.id,
        summary=f"上传需求附件：{original_name}",
        detail={
            "attachment_id": att.id,
            "original_name": original_name,
            "mime": mime,
            "size": att.size,
            "sha256": att.sha256,
            "parse_status": att.parse_status,
            "parse_error": att.parse_error,
            "image_quality": (att.image_quality_json or {}).get("quality"),
            "ocr_text_length": len(att.ocr_text or ""),
            "original_hash_preserved": True,
        },
    )
    return att


# ---------------------------------------------------------------- 澄清编排
def _record_run(db: Session, user: UserContext, req: Requirement, *, input_summary: str, output_summary: str,
                started_at: datetime, mode: str = "guided") -> AgentRun:
    now = utcnow()
    run = AgentRun(
        tenant_id=req.tenant_id,
        requirement_id=req.id,
        run_type="requirement_clarifier",
        agent_name="requirement_clarifier",
        status="succeeded",
        mode=mode,
        input_summary=input_summary[:4000],
        output_summary=output_summary[:4000],
        agent_versions_json={"requirement_clarifier": "rules-v1"},
        skill_versions_json={"clarification": "spec-1.0"},
        model_info_json={"strategy": "guided_deterministic", "llm_used": False, "note": "未配置模型网关时使用确定性受控解析，不伪造模型结论"},
        trace_id=get_trace_id(),
        started_at=started_at,
        finished_at=now,
        duration_ms=max(0, int((now - started_at).total_seconds() * 1000)),
        created_by=user.id,
    )
    db.add(run)
    db.flush()
    return run


def _requirement_attachments(db: Session, req: Requirement) -> list[Attachment]:
    return list(
        db.scalars(
            select(Attachment)
            .where(Attachment.entity_type == "requirement", Attachment.entity_id == req.id, Attachment.tenant_id == req.tenant_id)
            .order_by(Attachment.created_at.asc())
        ).all()
    )


def _summary_line(profile: dict[str, Any], round_gaps: list[dict[str, Any]]) -> str:
    gaps = profile.get("gap_questions", [])
    constraints = profile.get("constraints", [])
    hard = [c for c in constraints if c.get("priority") == "hard"]
    open_gaps = [g for g in gaps if g.get("status") == "open"]
    blocking = [g for g in open_gaps if g.get("blocking")]
    open_conf = [c for c in profile.get("conflicts", []) if c.get("status", "open") == "open"]
    return (
        f"约束 {len(constraints)} 条（硬约束 {len(hard)} 条）；"
        f"本轮问题 {len(round_gaps)} 个；剩余缺口 {len(open_gaps)} 个（阻断 {len(blocking)} 个）；"
        f"未解决冲突 {len(open_conf)} 个；假设 {len(profile.get('assumptions', []))} 条"
    )


def _assistant_content(profile: dict[str, Any], round_gaps: list[dict[str, Any]], *, text: str,
                       answers: list[dict[str, Any]] | None = None, resolved_conflicts: list[str] | None = None) -> dict[str, Any]:
    return {
        "text": text,
        "type": "clarification",
        "gap_questions": round_gaps,
        "all_gap_questions": copy.deepcopy(profile.get("gap_questions", [])),
        "profile": clar.freeze_profile(profile),
        "summary": clarify_summary_for_message(profile),
        "answers": answers or [],
        "resolved_conflicts": resolved_conflicts or [],
        "conflicts": profile.get("conflicts", []),
        "assumptions": profile.get("assumptions", []),
        "unknowns": profile.get("unknowns", []),
        "open_gap_count": len([g for g in profile.get("gap_questions", []) if g.get("status") == "open"]),
        "blocking_gap_count": len([g for g in profile.get("gap_questions", []) if g.get("status") == "open" and g.get("blocking")]),
        "can_confirm_g0": len([g for g in profile.get("gap_questions", []) if g.get("status") == "open" and g.get("blocking")]) == 0
        and not [c for c in profile.get("conflicts", []) if c.get("status", "open") == "open"],
    }


def clarify_summary_for_message(profile: dict[str, Any]) -> str:
    hard = [c for c in profile.get("constraints", []) if c.get("priority") == "hard"]
    bits = []
    ident = profile.get("identity", {})
    if ident.get("material_name"):
        bits.append(f"身份={ident['material_name']}")
    for c in hard:
        bits.append(f"{c.get('property_code')}={c.get('value')}" + (f"（{c.get('status')}）" if c.get("status") == "assumed" else ""))
    return "；".join(bits)


def analyze_requirement(db: Session, user: UserContext, req: Requirement, message: str | None = None) -> dict[str, Any]:
    """运行引导式澄清：合并标题/描述/附件/消息，更新画像草稿与缺口；不创建基线。"""
    ensure_requirement_open(req)
    started = utcnow()
    previous_status = req.status
    baseline = current_baseline(db, req)
    profile = clar.normalize_profile(copy.deepcopy(current_profile(db, req)))
    msg = (message or "").strip()
    attachments = _requirement_attachments(db, req)

    clar.apply_source(profile, f"title:{sha256_text(req.title or '')[:12]}", req.title or "")
    if req.description:
        clar.apply_source(profile, f"description:{sha256_text(req.description)[:12]}", req.description)
    for att in attachments:
        text = (att.extracted_text or att.ocr_text or "").strip()
        if text:
            clar.apply_source(profile, f"attachment:{att.id}:{(att.sha256 or '')[:12]}", text)
    if msg:
        clar.apply_text(profile, msg, source="analyze_message")
        clar.resolve_conflicts(profile, msg)
    clar.recompute_gaps(profile)
    round_gaps = clar.current_round(profile)
    content_text = clar.build_assistant_content(profile, title=req.title)

    user_msg: Message | None = None
    if msg:
        user_msg = Message(
            tenant_id=user.tenant_id,
            requirement_id=req.id,
            role="user",
            content_json={"text": msg, "type": "user_message", "source": "analyze"},
        )
        db.add(user_msg)
        db.flush()

    req.profile_draft_json = profile
    req.status = "clarifying"
    if baseline is None:
        req.progress = max(int(req.progress or 0), 20)
    req.error_message = ""
    req.updated_at = utcnow()

    run = _record_run(
        db,
        user,
        req,
        input_summary=f"title={req.title}；附件 {len(attachments)} 个；消息={msg[:200] if msg else '-'}",
        output_summary=_summary_line(profile, round_gaps),
        started_at=started,
    )
    if user_msg is not None:
        user_msg.run_id = run.id
    db.add(
        Message(
            tenant_id=user.tenant_id,
            requirement_id=req.id,
            run_id=run.id,
            role="assistant",
            content_json=_assistant_content(profile, round_gaps, text=content_text),
        )
    )
    _audit(
        db,
        user,
        action="requirement.analyzed",
        object_type="requirement",
        object_id=req.id,
        summary=f"需求澄清分析：{req.code}，本轮 {len(round_gaps)} 个问题",
        detail={
            "agent": "requirement_clarifier",
            "mode": "guided",
            "run_id": run.id,
            "previous_status": previous_status,
            "status": req.status,
            "progress": req.progress,
            "constraints_count": len(profile.get("constraints", [])),
            "hard_constraints": len([c for c in profile.get("constraints", []) if c.get("priority") == "hard"]),
            "round_question_ids": [g["id"] for g in round_gaps],
            "open_gap_count": len([g for g in profile.get("gap_questions", []) if g.get("status") == "open"]),
            "blocking_gap_count": len([g for g in profile.get("gap_questions", []) if g.get("status") == "open" and g.get("blocking")]),
            "open_conflict_count": len([c for c in profile.get("conflicts", []) if c.get("status", "open") == "open"]),
            "assumption_count": len(profile.get("assumptions", [])),
            "attachment_ids": [a.id for a in attachments],
            "title": req.title,
            "llm_used": False,
        },
    )
    return {"run_id": run.id, "round_gaps": round_gaps}


def dialogue_requirement(
    db: Session,
    user: UserContext,
    req: Requirement,
    *,
    message: str | None = None,
    answers: list[dict[str, Any]] | None = None,
    confirm_assumed: bool = False,
) -> dict[str, Any]:
    """应用用户答复/消息，增量更新画像；每轮最多 3 问，不重复已答/已假设的问题。"""
    ensure_requirement_open(req)
    started = utcnow()
    previous_status = req.status
    baseline = current_baseline(db, req)
    profile = clar.normalize_profile(copy.deepcopy(current_profile(db, req)))
    msg = (message or "").strip()

    user_msg: Message | None = None
    if msg or answers or confirm_assumed:
        user_msg = Message(
            tenant_id=user.tenant_id,
            requirement_id=req.id,
            role="user",
            content_json={
                "text": msg,
                "type": "user_message",
                "answers": [
                    {"question_id": str(a.get("question_id") or a.get("id") or ""), "value": a.get("value")}
                    for a in (answers or [])
                ],
                "confirm_assumed": bool(confirm_assumed),
                "source": "dialogues",
            },
        )
        db.add(user_msg)
        db.flush()

    applied = clar.apply_dialogue(
        profile,
        message=msg or None,
        answers=answers or [],
        confirm_assumed=bool(confirm_assumed),
        actor_id=user.id,
    )
    clar.recompute_gaps(profile)
    round_gaps = clar.current_round(profile)
    results = applied.get("results", [])

    # 状态：未建基线或画像与已确认基线不一致 -> clarifying；无变化则保留原状态（如 baseline_confirmed）
    if baseline is None:
        req.status = "clarifying"
        req.progress = max(int(req.progress or 0), 20)
    else:
        if not profiles_equivalent(clar.freeze_profile(profile), baseline.profile_json):
            req.status = "clarifying"
        else:
            req.status = previous_status
    req.profile_draft_json = profile
    req.error_message = ""
    req.updated_at = utcnow()

    extra: list[str] = []
    if results:
        extra.append("已处理答复：" + "；".join(f"{r['question_id']}→{r['status']}" for r in results))
    if applied.get("resolved_conflicts"):
        extra.append("已关闭冲突：" + "、".join(str(x) for x in applied["resolved_conflicts"]))
    if applied.get("open_conflicts"):
        extra.append("仍有未解决冲突：" + "；".join(c.get("message", "") for c in applied["open_conflicts"]))
    content_text = ("\n".join(extra) + "\n" if extra else "") + clar.build_assistant_content(profile, title=req.title)

    run = _record_run(
        db,
        user,
        req,
        input_summary=f"message={msg[:200] if msg else '-'}；answers={len(answers or [])}；confirm_assumed={bool(confirm_assumed)}",
        output_summary=_summary_line(profile, round_gaps),
        started_at=started,
    )
    if user_msg is not None:
        user_msg.run_id = run.id
    db.add(
        Message(
            tenant_id=user.tenant_id,
            requirement_id=req.id,
            run_id=run.id,
            role="assistant",
            content_json=_assistant_content(
                profile,
                round_gaps,
                text=content_text,
                answers=results,
                resolved_conflicts=applied.get("resolved_conflicts", []),
            ),
        )
    )
    _audit(
        db,
        user,
        action="requirement.dialogue",
        object_type="requirement",
        object_id=req.id,
        summary=f"需求澄清对话：{req.code}，处理 {len(results)} 条答复，本轮 {len(round_gaps)} 个问题",
        detail={
            "run_id": run.id,
            "previous_status": previous_status,
            "status": req.status,
            "answers": [{"question_id": r["question_id"], "status": r["status"], "resolved": bool(r.get("resolved"))} for r in results],
            "message_chars": len(msg),
            "round_question_ids": [g["id"] for g in round_gaps],
            "open_gap_count": len([g for g in profile.get("gap_questions", []) if g.get("status") == "open"]),
            "blocking_gap_count": len([g for g in profile.get("gap_questions", []) if g.get("status") == "open" and g.get("blocking")]),
            "assumption_count": len(profile.get("assumptions", [])),
            "open_conflict_count": len([c for c in profile.get("conflicts", []) if c.get("status", "open") == "open"]),
            "resolved_conflicts": applied.get("resolved_conflicts", []),
            "confirm_assumed": bool(confirm_assumed),
            "llm_used": False,
        },
    )
    return {"run_id": run.id, "round_gaps": round_gaps, "results": results}


# ---------------------------------------------------------------- 字段校验（只读）
def validate_field(payload: dict[str, Any]) -> dict[str, Any]:
    code = str(payload.get("property_code") or payload.get("field") or "").strip()
    meta = property_meta(code)
    raw_value = payload.get("value")
    value_text_raw = payload.get("value_text")
    unit_raw = payload.get("unit")
    unit = normalize_unit(str(unit_raw)) if unit_raw not in (None, "") else (meta.get("unit") or "")
    test_standard = str(payload.get("test_standard") or "").strip()
    condition = normalize_condition(payload.get("condition") or {})
    priority = payload.get("priority")
    errors: list[dict[str, Any]] = []
    if priority is not None and priority not in ("hard", "target", "preference"):
        errors.append({"field": "priority", "reason": "invalid_priority", "message": "priority 仅支持 hard/target/preference"})

    kind = meta.get("kind", "text") if code in PROPERTY_SCHEMA else "text"
    value_num: float | None = None
    value_text: str | None = None
    converted_from: str | None = None
    if kind == "numeric":
        if isinstance(raw_value, bool):
            errors.append({"field": "value", "reason": "not_numeric", "message": "数值型物性不接受布尔值"})
        elif isinstance(raw_value, (int, float)):
            value_num = float(raw_value)
        elif isinstance(raw_value, str):
            s = raw_value.strip()
            m = re.match(r"^([+-]?\d+(?:\.\d+)?)\s*(.*)$", s)
            if m:
                value_num = float(m.group(1))
                if m.group(2).strip() and unit_raw in (None, ""):
                    unit_raw = m.group(2).strip()
                    unit = normalize_unit(unit_raw)
            else:
                value_num = None
        # 仅同量纲换算；不可换算时保留原单位，由 validate_property_record 报不匹配
        if value_num is not None and unit_raw not in (None, "") and code in PROPERTY_SCHEMA and unit != meta.get("unit"):
            converted, conv_err = convert_unit(value_num, unit, meta.get("unit"))
            if converted is not None:
                value_num = converted
                converted_from = unit
                unit = meta.get("unit") or unit
        if value_num is None and not any(e.get("field") == "value" for e in errors):
            errors.append({"field": "value", "reason": "not_numeric", "message": "数值型物性需要有效数值"})
    elif kind == "rating":
        value_text = str(value_text_raw) if value_text_raw not in (None, "") else (str(raw_value) if raw_value is not None else "")
    elif kind == "set":
        if value_text_raw not in (None, ""):
            value_text = str(value_text_raw)
        elif isinstance(raw_value, (list, tuple, set)):
            value_text = "、".join(str(x) for x in raw_value)
        elif raw_value is not None:
            value_text = str(raw_value)
    else:
        value_text = str(value_text_raw) if value_text_raw not in (None, "") else (str(raw_value) if raw_value is not None else "")

    rec_errors = validate_property_record(
        property_code=code,
        value_num=value_num,
        value_text=value_text,
        unit=unit,
        test_standard=test_standard,
        condition=condition,
    )
    errors.extend(rec_errors)

    # 可补正项/追问（不自动补造标准、阈值或条件）
    gaps: list[dict[str, Any]] = []
    for e in errors:
        f = e.get("field", "")
        reason = e.get("reason", "")
        if f.startswith("condition."):
            gaps.append({"field": f, "reason": "missing_condition", "question": f"请补充测试条件 {f.split('.', 1)[1]}（如温度/时长/介质/厚度/载荷）"})
        elif f == "test_standard":
            gaps.append({"field": "test_standard", "reason": "missing_test_standard", "question": "请提供测试方法/标准编号；系统不会自动补造标准"})
        elif f == "unit":
            gaps.append({"field": "unit", "reason": "unit_missing_or_mismatch", "question": "请确认单位与量纲（仅同量纲可换算，跨条件不可等同）"})
        elif f == "value_text":
            gaps.append({"field": "value_text", "reason": "value_text_required", "question": "请提供受控等级/文本值"})
        elif f == "value":
            gaps.append({"field": "value", "reason": "value_required", "question": "请提供有效数值（含量纲与合理范围）"})
        elif f == "property_code":
            gaps.append({"field": "property_code", "reason": "unknown_property", "question": "请使用受控物性字典中的属性代码"})
        elif f == "priority":
            gaps.append({"field": "priority", "reason": "invalid_priority", "question": "请选择 hard / target / preference"})
    normalized = {
        "property_code": code or None,
        "label": meta.get("label", code),
        "value": value_num if kind == "numeric" else (value_text if value_text not in (None, "") else None),
        "value_num": value_num,
        "value_text": value_text,
        "unit": unit or "",
        "test_standard": test_standard,
        "condition": condition,
        "priority": priority,
        "converted_from_unit": converted_from,
        "kind": kind,
    }
    return {"valid": len(errors) == 0, "errors": errors, "normalized": normalized, "gaps": gaps}


# ---------------------------------------------------------------- G0 基线确认
def _memory_summary(prop: str, c: dict[str, Any]) -> str:
    value = c.get("value")
    cond = c.get("condition") or {}
    if prop == "color":
        return f"颜色偏好：{value}（来自已确认需求基线；仅作偏好提示，可取舍，需用户确认后生效）"
    if prop == "cost":
        return f"成本目标：{c.get('description') or value}（优先沿用该成本口径，需用户确认后生效）"
    if prop == "compliance":
        vals = "、".join(str(v) for v in value) if isinstance(value, list) else str(value)
        return f"合规门槛：{vals}（后续同类需求默认沿用该门槛，需用户确认后生效）"
    if prop == "process":
        vals = "、".join(str(v) for v in value) if isinstance(value, list) else str(value)
        return f"成型工艺门槛：{vals}（后续同类需求默认沿用该工艺门槛，需用户确认后生效）"
    return f"{c.get('description') or value}"


MEMORY_KEYS = {
    "color": "color_preference",
    "cost": "cost_basis",
    "compliance": "compliance_gate",
    "process": "process_gate",
}


def confirm_baseline(
    db: Session,
    user: UserContext,
    req: Requirement,
    *,
    confirmed: bool,
    profile: dict[str, Any] | None = None,
    change_reason: str | None = None,
) -> dict[str, Any]:
    """G0：显式确认后冻结当前画像为不可变基线；变更时创建新版本，旧基线只读保留。"""
    if confirmed is not True:
        raise conflict(
            "G0_REQUIRED",
            "需显式确认 G0（confirmed=true）才能创建基线",
            errors=[{"field": "confirmed", "reason": "required", "message": "必须显式确认当前画像范围"}],
        )
    ensure_requirement_open(req)
    if req.status == "delivered":
        raise conflict("INVALID_STATE", "需求已交付封存，如需变更请通过反馈流程发起", errors=[{"field": "status", "reason": req.status}])
    started = utcnow()
    previous_status = req.status
    baseline_current = current_baseline(db, req)
    draft = copy.deepcopy(current_profile(db, req))
    merged = clar.merge_profile(draft, profile)
    errors = clar.prepare_for_baseline(merged)
    if errors:
        raise conflict(
            "BASELINE_BLOCKED",
            "存在阻断级缺口或未解决冲突，暂不能确认 G0 基线",
            errors=errors,
        )
    frozen = clar.freeze_profile(merged)
    now = utcnow()

    if baseline_current is not None and profiles_equivalent(frozen, baseline_current.profile_json):
        # 画像与当前基线一致：不重复生成版本，但记录用户再次确认并恢复/保持 G0 已确认状态
        req.profile_draft_json = merged
        req.current_baseline_id = baseline_current.id
        req.status = "baseline_confirmed"
        req.progress = 40
        req.error_message = ""
        req.updated_at = now
        _audit(
            db,
            user,
            action="requirement.baseline_reconfirmed",
            object_type="requirement",
            object_id=req.id,
            version=f"R{baseline_current.version_no}",
            summary=f"G0 再次确认：画像未变化，基线 R{baseline_current.version_no} 保持冻结",
            detail={
                "baseline_id": baseline_current.id,
                "version_no": baseline_current.version_no,
                "version_label": f"R{baseline_current.version_no}",
                "previous_status": previous_status,
                "status": req.status,
                "created_new_version": False,
                "confirmation": {"confirmed": True, "confirmed_by": user.id, "confirmed_by_name": user.name, "confirmed_at": now.isoformat()},
            },
        )
        return {"created": False, "baseline": baseline_current, "version_label": f"R{baseline_current.version_no}", "change_reason": baseline_current.change_reason}

    baselines = all_baselines(db, req)
    version_no = max([b.version_no for b in baselines], default=0) + 1
    for b in baselines:
        b.is_current = False
    reason = (change_reason or "").strip()
    if not reason:
        reason = "需求变更" if baseline_current is not None else "首次 G0 确认"
    if len(reason) > 1000:
        reason = reason[:1000]

    baseline = RequirementBaseline(
        tenant_id=req.tenant_id,
        requirement_id=req.id,
        version_no=version_no,
        profile_json=frozen,
        weight_json={},
        change_reason=reason,
        schema_version="1.0",
        confirmed_by=user.id,
        confirmed_at=now,
        is_current=True,
    )
    db.add(baseline)
    db.flush()

    req.current_baseline_id = baseline.id
    req.status = "baseline_confirmed"
    req.progress = 40
    req.profile_draft_json = merged
    req.error_message = ""
    req.updated_at = now

    approval = record_approval(
        db,
        actor=user,
        target_type="requirement",
        target_id=req.id,
        target_version=f"R{version_no}",
        gate="G0",
        decision="approved",
        comment=reason,
        tenant_id=user.tenant_id,
    )
    db.flush()

    # 记忆候选：颜色/成本/合规/工艺（仅候选，不自动确认，不写回基线）
    source_ref = f"requirement:{req.id}/baseline:{baseline.id}"
    created_memory_ids: list[str] = []
    for c in frozen.get("constraints", []):
        prop = c.get("property_code")
        if prop not in MEMORY_KEYS:
            continue
        key = MEMORY_KEYS[prop]
        exists = db.scalar(
            select(MemoryEntry).where(
                MemoryEntry.tenant_id == req.tenant_id,
                MemoryEntry.scope == "project",
                MemoryEntry.scope_id == req.id,
                MemoryEntry.key == key,
                MemoryEntry.source_ref == source_ref,
            ).limit(1)
        )
        if exists is not None:
            continue
        mem = MemoryEntry(
            tenant_id=req.tenant_id,
            scope="project",
            scope_id=req.id,
            user_id=user.id,
            key=key,
            summary=_memory_summary(prop, c),
            source_ref=source_ref,
            permission="project",
            status="candidate",
        )
        db.add(mem)
        db.flush()
        created_memory_ids.append(mem.id)

    label = f"R{version_no}"
    message_text = f"G0 已确认，基线 {label} 已冻结"
    remaining_open = [g for g in frozen.get("gap_questions", []) if g.get("status") == "open"]
    db.add(
        Message(
            tenant_id=req.tenant_id,
            requirement_id=req.id,
            role="assistant",
            content_json={
                "text": message_text,
                "type": "baseline_confirmed",
                "baseline_id": baseline.id,
                "version_no": version_no,
                "version_label": label,
                "change_reason": reason,
                "approval_id": approval.id,
                "confirmed_by": user.id,
                "confirmed_by_name": user.name,
                "confirmed_at": now.isoformat(),
                "profile": frozen,
                "assumptions": frozen.get("assumptions", []),
                "gaps_remaining": remaining_open,
                "memory_candidates_created": len(created_memory_ids),
            },
        )
    )
    previous_baseline_id = baseline_current.id if baseline_current is not None else None
    previous_label = f"R{baseline_current.version_no}" if baseline_current is not None else None
    _audit(
        db,
        user,
        action="requirement.baseline_confirmed",
        object_type="requirement",
        object_id=req.id,
        version=label,
        summary=f"G0 已确认：{req.code} 基线 {label} 冻结",
        detail={
            "baseline_id": baseline.id,
            "version_no": version_no,
            "version_label": label,
            "change_reason": reason,
            "previous_baseline_id": previous_baseline_id,
            "previous_version_label": previous_label,
            "previous_status": previous_status,
            "status": req.status,
            "progress": req.progress,
            "before": {"current_baseline_id": previous_baseline_id, "version_label": previous_label},
            "after": {"current_baseline_id": baseline.id, "version_label": label, "is_current": True},
            "approval_id": approval.id,
            "confirmation": {
                "confirmed": True,
                "gate": "G0",
                "confirmed_by": user.id,
                "confirmed_by_name": user.name,
                "confirmed_at": now.isoformat(),
                "scope": "当前画像全部约束、假设、缺口与冲突状态",
            },
            "constraints_count": len(frozen.get("constraints", [])),
            "assumption_count": len(frozen.get("assumptions", [])),
            "assumptions": frozen.get("assumptions", []),
            "unresolved_conflict_count": 0,
            "open_nonblocking_gap_ids": [g["id"] for g in remaining_open],
            "memory_candidate_ids": created_memory_ids,
            "immutable": True,
            "old_baseline_preserved": baseline_current is not None,
        },
    )
    _audit(
        db,
        user,
        action="approval.g0.approved",
        object_type="approval",
        object_id=approval.id,
        version=label,
        summary=f"G0 审批通过：{req.code} / {label}",
        detail={"requirement_id": req.id, "baseline_id": baseline.id, "version_label": label, "gate": "G0", "decision": "approved", "reason": reason},
    )
    return {"created": True, "baseline": baseline, "version_label": label, "change_reason": reason}


# ---------------------------------------------------------------- 代码生成
def next_requirement_code(db: Session, tenant_id: str) -> str:
    codes = db.scalars(select(Requirement.code).where(Requirement.tenant_id == tenant_id)).all()
    max_no = 0
    for code in codes:
        m = re.match(r"^REQ-(\d+)$", (code or "").strip())
        if m:
            max_no = max(max_no, int(m.group(1)))
    return f"REQ-{max_no + 1:04d}"


def create_requirement(db: Session, user: UserContext, *, customer_id: str, title: str, description: str | None,
                       owner_id: str | None) -> Requirement:
    """创建需求草稿（generated code >= max+1）；不 commit。"""
    name = (title or "").strip()
    errors: list[dict] = []
    if not name:
        errors.append({"field": "title", "reason": "required", "message": "需求标题必填"})
    elif len(name) > 200:
        errors.append({"field": "title", "reason": "too_long"})
    desc = (description or "").strip()
    if len(desc) > 20000:
        errors.append({"field": "description", "reason": "too_long"})
    if errors:
        raise validation_error("需求信息校验失败", errors=errors)
    customer = db.scalar(
        select(Customer).where(Customer.id == customer_id, Customer.tenant_id == user.tenant_id).limit(1)
    )
    if customer is None:
        raise not_found("客户", customer_id)
    if customer.status in ("archived", "merged"):
        raise conflict(
            "CUSTOMER_ARCHIVED",
            "客户已归档或已合并，不能新建需求",
            errors=[{"field": "customer_id", "reason": customer.status}],
        )
    owner = (owner_id or "").strip() or user.id
    cust_svc.validate_owner(db, user.tenant_id, owner)

    req: Requirement | None = None
    for _ in range(5):
        code = next_requirement_code(db, user.tenant_id)
        candidate = Requirement(
            tenant_id=user.tenant_id,
            code=code,
            customer_id=customer.id,
            title=name,
            description=desc,
            owner_id=owner,
            status="received",
            progress=0,
            profile_draft_json={},
            error_message="",
            created_by=user.id,
        )
        db.add(candidate)
        try:
            db.flush()
            req = candidate
            break
        except IntegrityError:
            db.rollback()
            customer = db.scalar(
                select(Customer).where(Customer.id == customer_id, Customer.tenant_id == user.tenant_id).limit(1)
            )
            if customer is None:
                raise not_found("客户", customer_id)
            if customer.status in ("archived", "merged"):
                raise conflict("CUSTOMER_ARCHIVED", "客户已归档或已合并，不能新建需求")
            continue
    if req is None:
        raise AppError(409, "CONFLICT", "需求编号生成冲突，请重试", retryable=True)
    _audit(
        db,
        user,
        action="requirement.created",
        object_type="requirement",
        object_id=req.id,
        summary=f"新建需求草稿：{req.code} {req.title}",
        detail={
            "before": None,
            "after": {
                "id": req.id,
                "code": req.code,
                "title": req.title,
                "customer_id": customer.id,
                "customer_name": customer.name,
                "owner_id": owner,
                "status": req.status,
                "progress": req.progress,
            },
            "initial_status": "received",
        },
    )
    return req
