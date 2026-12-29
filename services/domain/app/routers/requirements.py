"""需求与澄清路由：需求 CRUD、附件、澄清、字段校验、G0 基线、版本、附件内容。"""
from __future__ import annotations

import mimetypes
from typing import Any

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import UserContext, get_current_user, require_permission
from ..config import get_settings
from ..constants import REQUIREMENT_STATUS_LABELS
from ..deps import get_db
from ..errors import AppError, conflict, not_found, validation_error
from ..models import Attachment, Message
from ..security import TokenError, verify_token
from ..storage import get_storage
from ..services import requirements as svc
from ..services import images as image_svc
from ..services.requirement_tokens import attachment_content_url

router = APIRouter(prefix="/api/v1", tags=["requirements"])


# ---------------------------------------------------------------- Schemas
class RequirementCreate(BaseModel):
    customer_id: str
    title: str
    description: str | None = None
    owner_id: str | None = None


class AnalyzeIn(BaseModel):
    message: str | None = None


class AnswerIn(BaseModel):
    question_id: str | None = None
    id: str | None = None
    value: Any = None


class DialogueIn(BaseModel):
    message: str | None = None
    answers: list[AnswerIn] | None = None
    confirm_assumed: bool | None = None


class FieldValidateIn(BaseModel):
    property_code: str | None = None
    field: str | None = None
    value: Any = None
    value_text: str | None = None
    unit: str | None = None
    test_standard: str | None = None
    condition: dict[str, Any] | None = None
    priority: str | None = None


class BaselineIn(BaseModel):
    confirmed: bool = False
    profile: dict[str, Any] | None = None
    change_reason: str | None = None


# ================================================================ 以图找品
@router.post("/products/image-search")
async def product_image_search(
    file: UploadFile = File(...),
    requirement_id: str | None = Form(None),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
):
    """以图找品：QC + 归一化 + Top-K 候选；只返回待确认线索，不写产品/需求画像。"""
    data = await file.read()
    if not data:
        raise AppError(
            422,
            "UPLOAD_REJECTED",
            "上传图片为空",
            errors=[{"field": "file", "reason": "empty"}],
        )
    return image_svc.run_image_search(
        db,
        user,
        data=data,
        filename=file.filename or "image",
        content_type=file.content_type,
        requirement_id=(requirement_id or "").strip() or None,
    )


# ================================================================ 列表/创建
@router.get("/requirements")
def get_requirements(
    customer_id: str | None = Query(None, max_length=64),
    q: str | None = Query(None, max_length=200),
    date_from: str | None = Query(None, max_length=40),
    date_to: str | None = Query(None, max_length=40),
    date_field: str = Query("updated_at", max_length=20),
    status: str | None = Query(None, max_length=30),
    route: str | None = Query(None, max_length=10),
    owner_id: str | None = Query(None, max_length=64),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    sort: str = Query("updated_at", max_length=40),
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_permission("requirements.read")),
):
    if status and status not in REQUIREMENT_STATUS_LABELS:
        raise validation_error("未知的需求状态", errors=[{"field": "status", "reason": "invalid_status"}])
    return svc.list_requirements(
        db,
        user,
        customer_id=customer_id,
        q=q,
        date_from=date_from,
        date_to=date_to,
        date_field=date_field,
        status=status,
        route=route,
        owner_id=owner_id,
        page=page,
        page_size=page_size,
        sort=sort,
    )


@router.post("/requirements")
def create_requirement(
    body: RequirementCreate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_permission("requirements.write")),
):
    req = svc.create_requirement(
        db, user, customer_id=body.customer_id, title=body.title, description=body.description, owner_id=body.owner_id
    )
    db.commit()
    db.refresh(req)
    return svc.build_requirement_detail(db, user, req)


@router.get("/requirements/{requirement_id}")
def get_requirement_detail(
    requirement_id: str,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_permission("requirements.read")),
):
    req = svc.get_requirement(db, user, requirement_id)
    return svc.build_requirement_detail(db, user, req)


# ================================================================ 附件
@router.post("/requirements/{requirement_id}/attachments")
async def upload_requirement_attachment(
    requirement_id: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_permission("requirements.write")),
):
    req = svc.get_requirement(db, user, requirement_id)
    data = await file.read()
    att = svc.store_requirement_attachment(
        db, user, req, filename=file.filename, content_type=file.content_type, data=data
    )
    db.commit()
    db.refresh(att)
    return svc.attachment_to_dict(att)


@router.get("/attachments/{attachment_id}/content")
def get_attachment_content(
    attachment_id: str,
    token: str | None = Query(None),
    db: Session = Depends(get_db),
):
    """签名令牌访问附件内容（无登录依赖；用于缩略图/预览）。令牌无效/过期 -> 403。"""
    settings = get_settings()
    if not token:
        raise AppError(403, "INVALID_ATTACHMENT_TOKEN", "缺少附件访问令牌")
    try:
        payload = verify_token(token, settings.secret_key)
    except TokenError as exc:
        raise AppError(403, "INVALID_ATTACHMENT_TOKEN", f"附件访问令牌无效或已过期：{exc}") from exc
    if payload.get("scope") != "attachment" or str(payload.get("attachment_id") or "") != str(attachment_id):
        raise AppError(403, "INVALID_ATTACHMENT_TOKEN", "附件访问令牌与请求的附件不匹配")
    att = db.scalar(
        select(Attachment).where(Attachment.id == attachment_id).limit(1)
    )
    if att is None:
        raise not_found("附件", attachment_id)
    storage = get_storage()
    if not att.object_uri or not storage.exists(att.object_uri):
        raise not_found("附件内容", attachment_id)
    path = storage.local_path(att.object_uri)
    media_type = att.mime or mimetypes.guess_type(att.original_name)[0] or "application/octet-stream"
    return FileResponse(
        path,
        media_type=media_type,
        headers={"Cache-Control": "private, max-age=600", "X-Content-Type-Options": "nosniff"},
    )


# ================================================================ 澄清
@router.post("/requirements/{requirement_id}/analyze")
def analyze_requirement(
    requirement_id: str,
    body: AnalyzeIn | None = None,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_permission("requirements.write")),
):
    req = svc.get_requirement(db, user, requirement_id)
    message = body.message if body is not None else None
    result = svc.analyze_requirement(db, user, req, message)
    db.commit()
    db.refresh(req)
    detail = svc.build_requirement_detail(db, user, req)
    detail["run_id"] = result.get("run_id")
    return detail


@router.post("/requirements/{requirement_id}/dialogues")
def answer_dialogues(
    requirement_id: str,
    body: DialogueIn | None = None,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_permission("requirements.write")),
):
    req = svc.get_requirement(db, user, requirement_id)
    message = body.message if body is not None else None
    raw_answers = (body.answers if body is not None else None) or []
    answers: list[dict[str, Any]] = []
    for item in raw_answers:
        qid = (item.question_id or item.id or "").strip()
        if not qid:
            raise validation_error(
                "answers 中每条必须包含 question_id",
                errors=[{"field": "answers", "reason": "question_id_required"}],
            )
        answers.append({"question_id": qid, "value": item.value})
    confirm_assumed = bool(body.confirm_assumed) if body is not None else False
    result = svc.dialogue_requirement(
        db, user, req, message=message, answers=answers, confirm_assumed=confirm_assumed
    )
    db.commit()
    db.refresh(req)
    detail = svc.build_requirement_detail(db, user, req)
    detail["run_id"] = result.get("run_id")
    detail["answers_applied"] = result.get("results", [])
    return detail


@router.post("/requirements/{requirement_id}/field-validate")
def field_validate(
    requirement_id: str,
    body: FieldValidateIn | None = None,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_permission("requirements.read")),
):
    req = svc.get_requirement(db, user, requirement_id)  # 校验需求存在且租户隔离；不写库
    payload = body.model_dump(exclude_unset=True) if body is not None else {}
    result = svc.validate_field(payload)
    result["requirement_id"] = req.id
    return result


# ================================================================ G0 基线
@router.post("/requirements/{requirement_id}/baselines")
def create_baseline(
    requirement_id: str,
    body: BaselineIn,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_permission("requirements.baseline")),
):
    req = svc.get_requirement(db, user, requirement_id)
    result = svc.confirm_baseline(
        db,
        user,
        req,
        confirmed=body.confirmed,
        profile=body.profile,
        change_reason=body.change_reason,
    )
    db.commit()
    db.refresh(req)
    detail = svc.build_requirement_detail(db, user, req)
    baseline = result["baseline"]
    detail["g0_result"] = {
        "created": bool(result["created"]),
        "baseline_id": baseline.id,
        "version_no": baseline.version_no,
        "version_label": result["version_label"],
        "change_reason": result.get("change_reason") or baseline.change_reason,
    }
    detail["message"] = (
        f"G0 已确认，基线 {result['version_label']} 已冻结"
        if result["created"]
        else f"画像未变化，当前基线 {result['version_label']} 保持不变"
    )
    return detail


@router.get("/requirements/{requirement_id}/baselines")
def list_baselines(
    requirement_id: str,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_permission("requirements.read")),
):
    req = svc.get_requirement(db, user, requirement_id)
    names = svc._names(db, req.tenant_id)
    return [svc.baseline_to_dict(b, names) for b in svc.all_baselines(db, req)]


@router.get("/requirements/{requirement_id}/versions")
def get_versions(
    requirement_id: str,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_permission("requirements.read")),
):
    req = svc.get_requirement(db, user, requirement_id)
    names = svc._names(db, req.tenant_id)
    baselines = svc.all_baselines(db, req)
    schemes = svc.all_schemes(db, req)
    scheme = svc.current_scheme(db, req, schemes)
    current_scheme_id = scheme.id if scheme is not None else None
    out_baselines = [svc.baseline_to_dict(b, names) for b in baselines]
    out_schemes = [svc.scheme_summary(s, current_scheme_id) for s in schemes]
    return {
        "requirement_id": req.id,
        "baselines": out_baselines,
        "schemes": out_schemes,
        "current_baseline_id": req.current_baseline_id,
        "current_scheme_id": current_scheme_id,
        "total": len(out_baselines) + len(out_schemes),
    }
