"""导入 API：模板、预检、提交、任务查询、行结果、回执与暂停/恢复/取消/重试。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import UserContext, get_current_user, require_permission
from ..config import get_settings
from ..constants import IMPORT_KINDS
from ..deps import get_db
from ..errors import AppError
from ..importing import templates
from ..models import ImportRow
from ..services import imports as import_service

router = APIRouter(prefix="/api/v1", tags=["imports"])


class CommitIn(BaseModel):
    mapping: dict[str, str] | None = Field(default=None, description="列映射：原始表头 -> 标准列")
    dedupe_policy: str | None = Field(default="skip", description="skip | overwrite_draft | new_version | manual")
    mode: str | None = Field(default="auto", description="auto | sync | async")


def _detail(db: Session, job) -> dict:
    return import_service.job_detail(db, job, live=True, include_precheck=True)


@router.get("/imports/template/{kind}")
def download_import_template(
    kind: str,
    format: str = Query("csv", description="csv 或 xlsx"),
    user: UserContext = Depends(get_current_user),
):
    """下载导入模板（仅表头）；任意已登录用户可下载模板。"""
    content, media_type, filename = templates.build_template(kind, format)
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/imports/precheck", status_code=200)
async def precheck_import(
    kind: str = Form(..., description="product/property/formula/process/patent/literature"),
    file: UploadFile = File(...),
    user: UserContext = Depends(require_permission("imports.write")),
    db: Session = Depends(get_db),
):
    """上传文件并预检：解析文件、识别表头与建议映射、校验结构；不写主数据。"""
    settings = get_settings()
    limit = int(settings.upload_max_mb) * 1024 * 1024 + 1
    try:
        data = await file.read(limit)
    finally:
        try:
            await file.close()
        except Exception:  # noqa: BLE001
            pass
    job = import_service.create_precheck_job(
        db,
        kind=kind,
        filename=file.filename or "",
        data=data,
        user=user,
        content_type=file.content_type,
    )
    return _detail(db, job)


@router.post("/imports/{job_id}/commit")
def commit_import(
    job_id: str,
    payload: CommitIn | None = None,
    user: UserContext = Depends(require_permission("imports.write")),
    db: Session = Depends(get_db),
):
    """提交导入：校验列映射/去重策略，按阈值/模式同步或异步执行；返回任务详情。"""
    job = import_service.get_import_job(db, job_id, user.tenant_id)
    payload = payload or CommitIn()
    job = import_service.commit_import_job(
        db,
        job,
        user=user,
        mapping=payload.mapping,
        dedupe_policy=payload.dedupe_policy or "skip",
        mode=payload.mode or "auto",
    )
    return _detail(db, job)


@router.get("/imports")
def list_imports(
    status: str | None = Query(None, description="任务状态；all 表示不过滤"),
    kind: str | None = Query(None, description="导入类型；all 表示不过滤"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: UserContext = Depends(require_permission("imports.read")),
    db: Session = Depends(get_db),
):
    """导入任务列表（按创建时间倒序，含进度与统计）。"""
    if status and status != "all" and status not in import_service.IMPORT_STATUS_LABELS:
        raise AppError(
            422, "VALIDATION_ERROR", f"不支持的任务状态筛选：{status}",
            "可选：" + "、".join(import_service.IMPORT_STATUS_LABELS),
            errors=[{"field": "status", "reason": "unsupported"}],
        )
    if kind and kind != "all" and kind not in IMPORT_KINDS:
        raise AppError(
            422, "VALIDATION_ERROR", f"不支持的导入类型筛选：{kind}",
            "可选：" + "、".join(IMPORT_KINDS),
            errors=[{"field": "kind", "reason": "unsupported"}],
        )
    return import_service.list_import_jobs(
        db, tenant_id=user.tenant_id, status=status, kind=kind, page=page, page_size=page_size,
    )


@router.get("/imports/{job_id}")
def get_import(
    job_id: str,
    user: UserContext = Depends(require_permission("imports.read")),
    db: Session = Depends(get_db),
):
    """导入任务详情：状态、进度、统计、预检、可执行操作与回执可用性。"""
    job = import_service.get_import_job(db, job_id, user.tenant_id)
    return _detail(db, job)


@router.get("/imports/{job_id}/rows")
def list_import_rows(
    job_id: str,
    status: str | None = Query(None, description="行状态筛选"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: UserContext = Depends(require_permission("imports.read")),
    db: Session = Depends(get_db),
):
    """导入行级结果（含原始值、归一化值、目标记录、错误列/原因）。"""
    job = import_service.get_import_job(db, job_id, user.tenant_id)
    if status and status != "all" and status not in import_service.ROW_STATUSES:
        raise AppError(
            422, "VALIDATION_ERROR", f"不支持的行状态筛选：{status}",
            "可选：" + "、".join(import_service.ROW_STATUSES),
            errors=[{"field": "status", "reason": "unsupported"}],
        )
    filters = [ImportRow.job_id == job.id]
    if status and status != "all":
        filters.append(ImportRow.status == status)
    total = int(db.scalar(select(func.count()).select_from(ImportRow).where(*filters)) or 0)
    rows = db.scalars(
        select(ImportRow)
        .where(*filters)
        .order_by(ImportRow.row_no.asc(), ImportRow.id.asc())
        .offset(max(0, (page - 1) * page_size))
        .limit(page_size)
    ).all()
    items = [
        {
            "id": row.id,
            "row_no": row.row_no,
            "status": row.status,
            "raw_json": row.raw_json or {},
            "normalized_json": row.normalized_json or {},
            "duplicate_of": row.duplicate_of,
            "target_id": row.target_id,
            "error_code": row.error_code or "",
            "error_message": row.error_message or "",
            "error_column": row.error_column or "",
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }
        for row in rows
    ]
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/imports/{job_id}/receipt")
def download_import_receipt(
    job_id: str,
    type: str = Query("errors", description="errors | duplicates | success | pending | all"),
    format: str = Query("csv", description="csv 或 xlsx"),
    user: UserContext = Depends(require_permission("imports.read")),
    db: Session = Depends(get_db),
):
    """下载回执：错误行（compliance_failed+error）、重复行、成功行（created+updated）、待确认行或全部。"""
    job = import_service.get_import_job(db, job_id, user.tenant_id)
    content, media_type, filename = import_service.build_receipt(
        db, job, receipt_type=type, fmt=format, user=user,
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/imports/{job_id}/pause")
def pause_import(
    job_id: str,
    user: UserContext = Depends(require_permission("imports.write")),
    db: Session = Depends(get_db),
):
    """暂停任务：在行边界生效；排队/运行中可暂停。"""
    job = import_service.get_import_job(db, job_id, user.tenant_id)
    job = import_service.pause_import_job(db, job, user=user)
    return _detail(db, job)


@router.post("/imports/{job_id}/resume")
def resume_import(
    job_id: str,
    user: UserContext = Depends(require_permission("imports.write")),
    db: Session = Depends(get_db),
):
    """恢复已暂停任务；若后台线程已不存在（如服务重启）则重新提交后台处理。"""
    job = import_service.get_import_job(db, job_id, user.tenant_id)
    job = import_service.resume_import_job(db, job, user=user)
    return _detail(db, job)


@router.post("/imports/{job_id}/cancel")
def cancel_import(
    job_id: str,
    user: UserContext = Depends(require_permission("imports.write")),
    db: Session = Depends(get_db),
):
    """取消任务：预检/排队可立即取消，运行/暂停在行边界停止并保留已写结果。"""
    job = import_service.get_import_job(db, job_id, user.tenant_id)
    job = import_service.cancel_import_job(db, job, user=user)
    return _detail(db, job)


@router.post("/imports/{job_id}/retry")
def retry_import(
    job_id: str,
    user: UserContext = Depends(require_permission("imports.write")),
    db: Session = Depends(get_db),
):
    """重试失败/部分成功/已取消任务：创建新任务（新 ID）复制原文件、映射与去重策略，保留源任务记录。"""
    job = import_service.get_import_job(db, job_id, user.tenant_id)
    new_job = import_service.retry_import_job(db, job, user=user)
    return _detail(db, new_job)

