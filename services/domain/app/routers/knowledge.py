"""知识资产 API（前缀 /api/v1）：概览、上传、审核发布、检索、评测。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..auth import UserContext, get_current_user
from ..db import get_db
from ..deps import require_permission
from ..services import knowledge as svc
from ..services import retrieval
from ..services import weknora

router = APIRouter(prefix="/api/v1", tags=["knowledge"])


class CommentBody(BaseModel):
    comment: str = ""


class RejectBody(BaseModel):
    comment: str


class ReasonBody(BaseModel):
    reason: str


@router.get("/knowledge/overview")
def knowledge_overview(
    user: UserContext = Depends(require_permission("knowledge.read")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.overview(db, user)


@router.get("/knowledge/assets")
def list_knowledge_assets(
    q: str | None = Query(default=None),
    asset_type: str | None = Query(default=None),
    status: str | None = Query(default=None),
    classification: str | None = Query(default=None),
    tab: str = Query(default="all"),
    product_id: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: UserContext = Depends(require_permission("knowledge.read")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.list_assets(
        db, user, q=q, asset_type=asset_type, status=status, classification=classification,
        tab=tab, product_id=product_id, page=page, page_size=page_size,
    )


@router.post("/knowledge/assets")
async def upload_knowledge_asset(
    file: UploadFile = File(...),
    title: str = Form(...),
    asset_type: str = Form(...),
    asset_key: str | None = Form(default=None),
    classification: str = Form(default="internal"),
    license: str = Form(default=""),
    source_url: str | None = Form(default=None),
    source: str | None = Form(default=None),
    source_type: str = Form(default="upload"),
    valid_from: str | None = Form(default=None),
    valid_to: str | None = Form(default=None),
    product_id: str | None = Form(default=None),
    tags: str | None = Form(default=None),
    acl_roles: str | None = Form(default=None),
    supersedes_asset_id: str | None = Form(default=None),
    supersedes_id: str | None = Form(default=None),
    legal_status_observed_at: str | None = Form(default=None),
    metadata_json: str | None = Form(default=None),
    is_demo: bool = Form(default=False),
    user: UserContext = Depends(require_permission("knowledge.write")),
    db: Session = Depends(get_db),
) -> dict:
    data = await file.read()
    try:
        await file.close()
    except Exception:
        pass
    resolved_source_url = (source_url or source or "").strip()
    resolved_supersedes = (supersedes_asset_id or supersedes_id or "").strip() or None
    return svc.upload_asset(
        db,
        user,
        filename=file.filename or "",
        data=data,
        title=title,
        asset_type=asset_type,
        asset_key=asset_key,
        classification=classification,
        license=license,
        source_url=resolved_source_url,
        source_type=source_type,
        valid_from=valid_from,
        valid_to=valid_to,
        product_id=(product_id or "").strip() or None,
        tags=tags,
        acl_roles=acl_roles,
        supersedes_asset_id=resolved_supersedes,
        legal_status_observed_at=legal_status_observed_at,
        metadata_json=metadata_json,
        is_demo=is_demo,
    )


@router.get("/knowledge/assets/{asset_id}")
def get_knowledge_asset(
    asset_id: str,
    user: UserContext = Depends(require_permission("knowledge.read")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.get_asset_detail(db, user, asset_id)


@router.post("/knowledge/assets/{asset_id}/approve")
def approve_knowledge_asset(
    asset_id: str,
    body: CommentBody | None = None,
    user: UserContext = Depends(require_permission("knowledge.review")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.approve_asset(db, user, asset_id, comment=(body.comment if body else ""))


@router.post("/knowledge/assets/{asset_id}/reject")
def reject_knowledge_asset(
    asset_id: str,
    body: RejectBody,
    user: UserContext = Depends(require_permission("knowledge.review")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.reject_asset(db, user, asset_id, comment=body.comment)


@router.post("/knowledge/assets/{asset_id}/publish")
def publish_knowledge_asset(
    asset_id: str,
    body: CommentBody | None = None,
    user: UserContext = Depends(require_permission("knowledge.publish")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.publish_asset(db, user, asset_id, comment=(body.comment if body else ""))


@router.post("/knowledge/assets/{asset_id}/retire")
def retire_knowledge_asset(
    asset_id: str,
    body: ReasonBody,
    user: UserContext = Depends(require_permission("knowledge.retire")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.retire_asset(db, user, asset_id, reason=body.reason)


@router.post("/knowledge/assets/{asset_id}/rollback")
def rollback_knowledge_asset(
    asset_id: str,
    body: ReasonBody,
    user: UserContext = Depends(require_permission("knowledge.publish")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.rollback_asset(db, user, asset_id, reason=body.reason)


@router.post("/knowledge/assets/{asset_id}/retry-sync")
def retry_sync_knowledge_asset(
    asset_id: str,
    user: UserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return svc.retry_sync(db, user, asset_id)


@router.post("/knowledge/assets/{asset_id}/reparse")
def reparse_knowledge_asset(
    asset_id: str,
    user: UserContext = Depends(require_permission("knowledge.write")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.reparse_asset(db, user, asset_id)


@router.get("/knowledge/search")
def knowledge_search(
    q: str = Query(..., min_length=1),
    top_k: int = Query(default=5, ge=1, le=20),
    asset_type: str | None = Query(default=None),
    classification: str | None = Query(default=None),
    product_id: str | None = Query(default=None),
    user: UserContext = Depends(require_permission("knowledge.read")),
    db: Session = Depends(get_db),
) -> dict:
    types = [part.strip() for part in (asset_type or "").split(",") if part.strip()]
    return retrieval.search_knowledge(
        db, user, q, top_k=top_k, asset_types=types or None,
        classification=(classification or "").strip() or None,
        product_id=(product_id or "").strip() or None,
        record_audit=True,
    )


@router.get("/knowledge/eval")
def knowledge_eval(
    user: UserContext = Depends(require_permission("knowledge.read")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.get_eval(db, user)


@router.post("/knowledge/eval/run")
def run_knowledge_eval(
    user: UserContext = Depends(require_permission("knowledge.write")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.run_eval(db, user)


@router.get("/patents-standard-literature")
def patents_standard_literature(
    q: str | None = Query(default=None),
    status: str | None = Query(default=None),
    classification: str | None = Query(default=None),
    tab: str = Query(default="all"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: UserContext = Depends(require_permission("knowledge.read")),
    db: Session = Depends(get_db),
) -> dict:
    """专利/标准/文献元数据列表（复用知识资产与 ACL/发布状态过滤）。"""
    return svc.list_assets(
        db, user, q=q, asset_type="patent,standard,literature", status=status,
        classification=classification, tab=tab, page=page, page_size=page_size,
    )


@router.get("/knowledge/weknora/test")
def weknora_test(
    user: UserContext = Depends(require_permission("knowledge.read")),
    db: Session = Depends(get_db),
) -> dict:
    """只读连接探测助手（不保存配置、不下发密钥）；完整配置/测试仍由治理接口负责。"""
    return weknora.test_connection(db, user.tenant_id)
