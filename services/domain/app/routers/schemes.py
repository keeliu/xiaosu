"""方案、报告、审批与反馈 API（/api/v1）。"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..auth import UserContext, get_current_user, require_permission, user_can
from ..db import get_db
from ..errors import forbidden
from ..reports import renderer
from ..services import feedback as feedback_svc
from ..services import reports as reports_svc
from ..services import schemes as schemes_svc

router = APIRouter(prefix="/api/v1", tags=["schemes"])


# --------------------------------------------------------------------------- request models
class MatchRequest(BaseModel):
    authorize_external: bool | None = None
    preferred_product_id: str | None = None
    force_route: Literal["R1", "R2", "R3"] | None = None


class SchemeCreateRequest(MatchRequest):
    parent_scheme_id: str | None = None


class G1Request(BaseModel):
    decision: Literal["approved", "rejected"]
    comment: str = ""
    selected_candidates: list[str] | None = None


class G2Request(BaseModel):
    decision: Literal["approved", "rejected"]
    comment: str = ""


class AnnotationRequest(BaseModel):
    comment: str
    anchor: str | None = ""


class FeedbackRequest(BaseModel):
    rating: int | None = Field(default=None, ge=1, le=5)
    comment: str = ""
    category: str | None = None
    trial_result: Any | None = None
    selected_candidate_id: str | None = None
    new_constraints: list[dict[str, Any]] | None = None
    confirm_baseline_change: bool = False


# --------------------------------------------------------------------------- helpers
def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _require_feedback_user(db: Session = Depends(get_db),
                           user: UserContext = Depends(get_current_user)) -> UserContext:
    """反馈提交：feedback.write 或 requirements.feedback（PRD RBAC：除只读访客外可提交）。"""
    if user_can(user, "feedback.write") or user_can(user, "requirements.feedback"):
        return user
    raise forbidden("权限不足：需要 feedback.write 或 requirements.feedback")


def _report_actor(scheme) -> UserContext:
    """报告/证据页以 access_key 受控访问；序列化时使用最小只读投影。"""
    return UserContext(
        id="report-access", tenant_id=scheme.tenant_id, name="报告访问", email="",
        role="viewer", title="", active=True, is_demo_user=False,
    )


def _html_response(html: str, *, filename: str | None = None) -> HTMLResponse:
    headers = dict(reports_svc.REPORT_HEADERS)
    if filename:
        headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    return HTMLResponse(content=html, status_code=200, media_type="text/html; charset=utf-8", headers=headers)


# --------------------------------------------------------------------------- matching / schemes
@router.post("/requirements/{requirement_id}/matches")
def match_preview(
    requirement_id: str,
    payload: MatchRequest | None = None,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_permission("schemes.generate")),
):
    """运行确定性匹配引擎预览（不落方案）；需 G0 基线与 schemes.generate。"""
    return schemes_svc.preview_matches(
        db, actor=user, requirement_id=requirement_id, payload=payload.model_dump() if payload else {},
    )


@router.post("/requirements/{requirement_id}/schemes", status_code=201)
def create_scheme(
    requirement_id: str,
    payload: SchemeCreateRequest | None = None,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_permission("schemes.generate")),
):
    """生成方案版本 = max+1，落库候选/证据/成本/配方/工艺并渲染草案报告。"""
    return schemes_svc.create_scheme_from_api(
        db, actor=user, requirement_id=requirement_id,
        payload=payload.model_dump() if payload else {},
    )


@router.get("/schemes/{scheme_id}")
def get_scheme(
    scheme_id: str,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_permission("schemes.read")),
):
    scheme = schemes_svc.get_scheme_for_actor(db, scheme_id, user)
    return schemes_svc.serialize_scheme(db, scheme, user)


@router.post("/schemes/{scheme_id}/g1")
def decide_g1(
    scheme_id: str,
    payload: G1Request,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_permission("schemes.g1")),
):
    return schemes_svc.decide_g1(
        db, actor=user, scheme_id=scheme_id, decision=payload.decision,
        comment=payload.comment, selected_candidates=payload.selected_candidates,
    )


@router.post("/schemes/{scheme_id}/g2")
def decide_g2(
    scheme_id: str,
    payload: G2Request,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_permission("schemes.g2")),
):
    return schemes_svc.decide_g2(db, actor=user, scheme_id=scheme_id, decision=payload.decision, comment=payload.comment)


@router.post("/schemes/{scheme_id}/seal")
def seal_scheme(
    scheme_id: str,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_permission("schemes.g2")),
):
    return schemes_svc.seal_scheme(db, actor=user, scheme_id=scheme_id)


@router.get("/schemes/{scheme_id}/diff")
def diff_scheme(
    scheme_id: str,
    against: str = Query(..., description="对比的另一个方案版本 id"),
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_permission("schemes.read")),
):
    return schemes_svc.diff_schemes(db, actor=user, scheme_id=scheme_id, against_id=against)


@router.post("/schemes/{scheme_id}/annotations", status_code=201)
def add_annotation(
    scheme_id: str,
    payload: AnnotationRequest,
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
):
    """新增批注（派生数据，不改封存正文）；只读访客不可写。"""
    if user.role == "viewer":
        raise forbidden("只读访客不能添加批注")
    return schemes_svc.add_annotation(db, actor=user, scheme_id=scheme_id, comment=payload.comment, anchor=payload.anchor)


@router.post("/schemes/{scheme_id}/feedback")
def submit_feedback(
    scheme_id: str,
    payload: FeedbackRequest,
    db: Session = Depends(get_db),
    user: UserContext = Depends(_require_feedback_user),
):
    """反馈分诊与版本化回写（新方案版本/新基线/澄清/通知/仅记录）；不改旧版。"""
    return feedback_svc.submit_feedback(db, actor=user, scheme_id=scheme_id, payload=payload.model_dump())


# --------------------------------------------------------------------------- reports (access-key controlled, no user session)
def _serve_report(db: Session, scheme_id: str, version_no: int, access_key: str, *, annotated: bool,
                  download: bool) -> HTMLResponse:
    scheme = reports_svc.validate_report_access(db, scheme_id, version_no, access_key)
    detail = schemes_svc.serialize_scheme(db, scheme, _report_actor(scheme))
    base_html = reports_svc.ensure_report_html(db, scheme, detail)
    if annotated:
        html = renderer.render_annotated_html(detail, generated_at=_iso(datetime.now(timezone.utc)) or "")
    else:
        html = base_html
    db.commit()
    filename = None
    if download:
        sealed = scheme.status == "sealed"
        filename = (f"xiaosu-report-{scheme_id}-v{scheme.version_no}-"
                    f"{'sealed' if sealed else 'draft'}{'-annotated' if annotated else ''}.html")
    return _html_response(html, filename=filename)


@router.get("/reports/{scheme_id}/{version_no}/{access_key}/html")
def report_html(
    scheme_id: str,
    version_no: int,
    access_key: str,
    annotated: bool = Query(False, description="=1 返回附批注的派生 HTML"),
    download: bool = Query(False, description="=1 以附件下载"),
    db: Session = Depends(get_db),
):
    return _serve_report(db, scheme_id, version_no, access_key, annotated=annotated, download=download)


@router.get("/reports/{scheme_id}/{version_no}/{access_key}/annotated")
def report_annotated(
    scheme_id: str,
    version_no: int,
    access_key: str,
    download: bool = Query(False, description="=1 以附件下载"),
    db: Session = Depends(get_db),
):
    return _serve_report(db, scheme_id, version_no, access_key, annotated=True, download=download)


@router.get("/reports/{scheme_id}/{version_no}/{access_key}/evidence/{ref_id}")
def report_evidence(
    scheme_id: str,
    version_no: int,
    access_key: str,
    ref_id: str,
    db: Session = Depends(get_db),
):
    scheme = reports_svc.validate_report_access(db, scheme_id, version_no, access_key)
    html = reports_svc.get_evidence_page(db, scheme, ref_id)
    return _html_response(html)
