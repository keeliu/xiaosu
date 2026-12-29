"""导入任务服务：预检、提交分流、行级处理/去重/合规、回执与任务控制。

设计要点：
- 预检只解析文件并保存上传原件，不写任何主数据；
- 提交时按阈值/模式分流，同步在请求内处理，异步交给 tasks.submit_background；
- 后台线程使用独立数据库 session，每处理一个行/分组提交一次，暂停/取消在行边界生效；
- 所有任务状态流转都带条件更新，避免取消状态被完成写回覆盖；
- 导入数据只写草稿/待审核，绝不覆盖已发布版本。
"""
from __future__ import annotations

import csv
import io
import json
import logging
import re
import threading
import time as _time
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from ..config import get_settings
from ..constants import (
    IMPORT_CANCELLED,
    IMPORT_FAILED,
    IMPORT_KINDS,
    IMPORT_PARTIAL,
    IMPORT_PAUSED,
    IMPORT_PRECHECK,
    IMPORT_QUEUED,
    IMPORT_RUNNING,
    IMPORT_SUCCEEDED,
    KA_EXTRACTED,
    KA_PENDING_REVIEW,
    KA_RECEIVED,
    KA_REJECTED,
    MD_APPROVED,
    MD_ARCHIVED,
    MD_DRAFT,
    MD_PENDING_REVIEW,
    MD_PUBLISHED,
    MD_REJECTED,
    MD_SUPERSEDED,
)
from ..db import get_session_factory
from ..errors import AppError, not_found
from ..importing import parsers, templates, validators
from ..importing.parsers import ParsedRow
from ..importing.templates import (
    DEDUPE_POLICIES,
    IMPORT_MODES,
    RECEIPT_TYPES,
    TEMPLATE_HEADERS,
    check_mapping,
    ensure_kind,
    kind_label,
    missing_required_for_mapping,
    suggest_mapping,
)
from ..importing.validators import (
    ASSET_FINGERPRINT_KEYS,
    GroupCheck,
    Issue,
    Prepared,
    asset_fingerprint,
    clean_text,
    condition_object_key,
    norm_text,
    normalize_asset,
    normalize_formula_row,
    normalize_process_row,
    normalize_product,
    normalize_property,
    structural_issues,
    validate_formula_group,
    validate_process_group,
)
from ..matching.properties import PROPERTY_LABELS, PROPERTY_SCHEMA, condition_signature, normalize_unit
from ..models import (
    FormulaComponent,
    FormulaVersion,
    ImportJob,
    ImportRow,
    KnowledgeAsset,
    KnowledgeChunk,
    Notification,
    ProcessWindow,
    Product,
    PropertyValue,
    User,
    new_id,
)
from ..security import safe_filename, sha256_text
from ..storage import get_storage
from ..tasks import submit_background
from .audit import write_audit

logger = logging.getLogger("xiaosu.imports")

IMPORT_STATUS_LABELS: dict[str, str] = {
    IMPORT_PRECHECK: "预检完成",
    IMPORT_QUEUED: "排队中",
    IMPORT_RUNNING: "运行中",
    IMPORT_PAUSED: "已暂停",
    IMPORT_SUCCEEDED: "已完成",
    IMPORT_PARTIAL: "部分成功",
    IMPORT_FAILED: "失败",
    IMPORT_CANCELLED: "已取消",
}
IMPORT_STAGE_LABELS: dict[str, str] = {
    IMPORT_PRECHECK: "预检",
    IMPORT_QUEUED: "排队等待",
    IMPORT_RUNNING: "写入与校验",
    IMPORT_PAUSED: "已暂停（行边界）",
    IMPORT_SUCCEEDED: "已完成",
    IMPORT_PARTIAL: "已完成（部分成功）",
    IMPORT_FAILED: "已失败",
    IMPORT_CANCELLED: "已取消",
}
TERMINAL_STATUSES = {IMPORT_SUCCEEDED, IMPORT_PARTIAL, IMPORT_FAILED, IMPORT_CANCELLED}
RETRYABLE_STATUSES = {IMPORT_FAILED, IMPORT_PARTIAL, IMPORT_CANCELLED}
CANCELLABLE_STATUSES = {IMPORT_PRECHECK, IMPORT_QUEUED, IMPORT_RUNNING, IMPORT_PAUSED}
ROW_STATUSES = ("pending", "created", "updated", "duplicate", "pending_confirmation", "compliance_failed", "error")
_ROW_STATUS_TO_STAT = {
    "created": "created",
    "updated": "updated",
    "duplicate": "duplicate",
    "compliance_failed": "compliance_failed",
    "pending_confirmation": "pending_confirmation",
    "error": "errors",
}
_RECEIPT_ROW_FILTERS: dict[str, tuple[str, ...] | None] = {
    "errors": ("compliance_failed", "error"),
    "duplicates": ("duplicate",),
    "success": ("created", "updated"),
    "pending": ("pending_confirmation",),
    "all": None,
}
_ASSET_OVERWRITABLE = {KA_RECEIVED, KA_EXTRACTED, KA_PENDING_REVIEW, KA_REJECTED, "draft"}


# ---------------------------------------------------------------- 基础辅助
def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat()


def _ts(value: datetime | None) -> float:
    if value is None:
        return 0.0
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.timestamp()


def _round_opt(value: Any, digits: int = 2) -> float | None:
    if value is None or value == "":
        return None
    try:
        return round(float(value), digits)
    except (TypeError, ValueError):
        return None


_FORMULA_PREFIXES = ("=", "+", "@", "\t", "\r")
_NEGATIVE_NUMBER_RE = re.compile(r"^-\d+(?:\.\d+)?$")


def _spreadsheet_safe(value: Any) -> Any:
    """回执单元格防公式注入：疑似公式前缀的文本前加单引号按文本呈现；纯负数保持原样。"""
    if not isinstance(value, str):
        return value
    if value.startswith(_FORMULA_PREFIXES):
        return "'" + value
    if value.startswith("-") and not _NEGATIVE_NUMBER_RE.fullmatch(value):
        return "'" + value
    return value


def _date_obj(value: Any) -> date | None:
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _dt_obj(value: Any) -> datetime | None:
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _empty_stats(total: int = 0, processed: int = 0) -> dict[str, Any]:
    return {
        "total": int(total),
        "processed": int(processed),
        "success": 0,
        "created": 0,
        "updated": 0,
        "duplicate": 0,
        "compliance_failed": 0,
        "pending_confirmation": 0,
        "errors": 0,
    }


def _zero_row_counts() -> dict[str, int]:
    return {status: 0 for status in ROW_STATUSES}


def _stats_from_row_counts(counts: dict[str, int], total: int, processed: int) -> dict[str, Any]:
    stats = _empty_stats(total, processed)
    for status, key in _ROW_STATUS_TO_STAT.items():
        stats[key] = int(counts.get(status, 0))
    stats["success"] = stats["created"] + stats["updated"]
    return stats


def _with_row_counts(stats: dict[str, Any]) -> dict[str, Any]:
    out = {k: v for k, v in stats.items() if k != "row_counts_by_status"}
    counts = stats.get("row_counts_by_status") or _zero_row_counts()
    out["row_counts_by_status"] = {status: int(counts.get(status, 0) or 0) for status in ROW_STATUSES}
    return out


def _apply_outcome_to_stats(stats: dict[str, Any], status: str) -> None:
    counts = stats.setdefault("row_counts_by_status", _zero_row_counts())
    if status in counts:
        counts[status] += 1
    key = _ROW_STATUS_TO_STAT.get(status)
    if key:
        stats[key] = int(stats.get(key, 0)) + 1
    stats["success"] = int(stats.get("created", 0)) + int(stats.get("updated", 0))


def _final_status(stats: dict[str, Any]) -> str:
    problems = int(stats.get("compliance_failed", 0)) + int(stats.get("errors", 0)) + int(stats.get("pending_confirmation", 0))
    ok = int(stats.get("created", 0)) + int(stats.get("updated", 0)) + int(stats.get("duplicate", 0))
    if problems == 0:
        return IMPORT_SUCCEEDED
    if ok > 0:
        return IMPORT_PARTIAL
    return IMPORT_FAILED


def _row_counts(db: Session, job_id: str) -> dict[str, int]:
    rows = db.execute(
        select(ImportRow.status, func.count()).where(ImportRow.job_id == job_id).group_by(ImportRow.status)
    ).all()
    counts = _zero_row_counts()
    for status, count in rows:
        if status in counts:
            counts[status] = int(count)
    return counts


def _fresh_job(db: Session, job_id: str) -> ImportJob | None:
    db.expire_all()
    return db.get(ImportJob, job_id)


def _read_status(job_id: str) -> str | None:
    session = get_session_factory()()
    try:
        return session.execute(select(ImportJob.status).where(ImportJob.id == job_id)).scalar_one_or_none()
    finally:
        session.close()


def _actor_for_job(db: Session, job: ImportJob) -> dict[str, Any]:
    user = db.get(User, job.requested_by) if job.requested_by else None
    return {"id": job.requested_by, "role": user.role if user else None, "tenant_id": job.tenant_id}


def _notify_requester(db: Session, job: ImportJob, title: str, body: str) -> None:
    if not job.requested_by:
        return
    db.add(Notification(
        tenant_id=job.tenant_id,
        user_id=job.requested_by,
        title=title[:200],
        body=body[:2000],
        link=f"/master-data?import={job.id}",
        category="import",
    ))


def _audit_terminal(
    db: Session,
    job: ImportJob,
    *,
    action: str,
    result: str,
    summary: str,
    detail: dict[str, Any] | None = None,
    notify_title: str | None = None,
    notify_body: str | None = None,
) -> None:
    write_audit(
        db,
        actor=_actor_for_job(db, job),
        action=action,
        object_type="import_job",
        object_id=job.id,
        result=result,
        summary=summary,
        detail=detail or {},
        tenant_id=job.tenant_id,
    )
    if notify_title:
        _notify_requester(db, job, notify_title, notify_body or summary)


# ---------------------------------------------------------------- 后台任务调度
_active_jobs: set[str] = set()
_active_lock = threading.Lock()


def _mark_active(job_id: str) -> None:
    with _active_lock:
        _active_jobs.add(job_id)


def _mark_inactive(job_id: str) -> None:
    with _active_lock:
        _active_jobs.discard(job_id)


def is_job_active(job_id: str) -> bool:
    with _active_lock:
        return job_id in _active_jobs


def dispatch_job(job_id: str) -> bool:
    """在进程内登记并提交后台处理；同一任务不会并发提交两次。"""
    with _active_lock:
        if job_id in _active_jobs:
            return True
        _active_jobs.add(job_id)
    try:
        submit_background(process_import_job, job_id)
    except Exception:  # noqa: BLE001
        logger.exception("提交导入后台任务失败：%s", job_id)
        _mark_inactive(job_id)
        return False
    return True


def _mark_dispatch_failed(db: Session, job_id: str) -> None:
    now = _now()
    res = db.execute(
        update(ImportJob)
        .where(ImportJob.id == job_id, ImportJob.status.in_([IMPORT_QUEUED, IMPORT_RUNNING]))
        .values(status=IMPORT_FAILED, error_code="IMPORT_DISPATCH_FAILED", error_message="后台任务提交失败，请稍后重试", finished_at=now)
    )
    db.commit()
    if res.rowcount:
        job = _fresh_job(db, job_id)
        if job is not None:
            _audit_terminal(
                db, job, action="import.failed", result="failed", summary="后台导入任务提交失败",
                detail={"error_code": "IMPORT_DISPATCH_FAILED"}, notify_title="导入任务失败",
                notify_body="后台任务提交失败，请稍后重试。",
            )
            db.commit()


# ---------------------------------------------------------------- 任务查询/序列化
def get_import_job(db: Session, job_id: str, tenant_id: str) -> ImportJob:
    job = db.get(ImportJob, job_id)
    if job is None or job.tenant_id != tenant_id:
        raise not_found("导入任务", job_id)
    return job


def job_detail(db: Session, job: ImportJob, *, live: bool = True, include_precheck: bool = True) -> dict[str, Any]:
    stats_json = job.stats_json or {}
    counts = _zero_row_counts()
    if live:
        counts = _row_counts(db, job.id)
        stats = _stats_from_row_counts(counts, job.row_count, job.processed_rows)
        if "retried_from" in stats_json:
            stats["retried_from"] = stats_json["retried_from"]
    else:
        provided = stats_json.get("row_counts_by_status") or {}
        for status in ROW_STATUSES:
            try:
                counts[status] = int(provided.get(status, 0) or 0)
            except (TypeError, ValueError):
                counts[status] = 0
        stats = _empty_stats(job.row_count, job.processed_rows)
        for key in ("total", "processed", "success", "created", "updated", "duplicate", "compliance_failed", "pending_confirmation", "errors"):
            if key in stats_json:
                stats[key] = stats_json[key]
        if "retried_from" in stats_json:
            stats["retried_from"] = stats_json["retried_from"]

    terminal = job.status in TERMINAL_STATUSES
    if live:
        receipt_available = terminal and sum(counts.values()) > 0
    else:
        executed = sum(counts[s] for s in ROW_STATUSES if s != "pending")
        receipt_available = terminal and executed > 0

    elapsed_ms = 0
    if job.started_at is not None:
        end = job.finished_at or _now()
        elapsed_ms = max(0, int((end - job.started_at).total_seconds() * 1000))

    requested_by_name = None
    if job.requested_by:
        user = db.get(User, job.requested_by)
        if user is not None and user.tenant_id == job.tenant_id:
            requested_by_name = user.name

    detail: dict[str, Any] = {
        "id": job.id,
        "job_id": job.id,
        "kind": job.kind,
        "kind_label": IMPORT_KINDS.get(job.kind, job.kind),
        "original_name": job.original_name,
        "size": job.size,
        "file_hash": job.file_hash,
        "row_count": job.row_count,
        "status": job.status,
        "status_label": IMPORT_STATUS_LABELS.get(job.status, job.status),
        "stage": job.status,
        "stage_label": IMPORT_STAGE_LABELS.get(job.status, job.status),
        "progress": int(job.progress or 0),
        "processed_rows": int(job.processed_rows or 0),
        "dedupe_policy": job.dedupe_policy,
        "mapping_json": job.mapping_json or {},
        "stats": stats,
        "row_counts_by_status": counts,
        "error_code": job.error_code or "",
        "error_message": job.error_message or "",
        "requested_by": job.requested_by,
        "requested_by_name": requested_by_name,
        "created_at": _iso(job.created_at),
        "started_at": _iso(job.started_at),
        "finished_at": _iso(job.finished_at),
        "elapsed_ms": elapsed_ms,
        "can_pause": job.status in (IMPORT_QUEUED, IMPORT_RUNNING),
        "can_resume": job.status == IMPORT_PAUSED,
        "can_cancel": job.status in CANCELLABLE_STATUSES,
        "can_retry": job.status in RETRYABLE_STATUSES,
        "receipt_available": receipt_available,
        "retried_from": stats.get("retried_from"),
    }
    if include_precheck:
        detail["precheck"] = job.precheck_json or None
    return detail


def list_import_jobs(
    db: Session,
    *,
    tenant_id: str,
    status: str | None = None,
    kind: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    filters = [ImportJob.tenant_id == tenant_id]
    if status and status != "all":
        filters.append(ImportJob.status == status)
    if kind and kind != "all":
        filters.append(ImportJob.kind == kind)
    total = int(db.scalar(select(func.count()).select_from(ImportJob).where(*filters)) or 0)
    rows = db.scalars(
        select(ImportJob)
        .where(*filters)
        .order_by(ImportJob.created_at.desc(), ImportJob.id.desc())
        .offset(max(0, (page - 1) * page_size))
        .limit(page_size)
    ).all()
    return {
        "items": [job_detail(db, job, live=False, include_precheck=False) for job in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


# ---------------------------------------------------------------- 预检
def _canonical_values(raw: dict[str, Any], mapping: dict[str, str]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for raw_header, canonical in (mapping or {}).items():
        if raw_header in raw:
            out[canonical] = raw.get(raw_header, "")
    return out


def _sample_row(kind: str, raw: dict[str, Any], mapping: dict[str, str]) -> dict[str, Any]:
    by_canonical = {canonical: raw_header for raw_header, canonical in mapping.items()}
    out: dict[str, Any] = {}
    for column in TEMPLATE_HEADERS[kind]:
        raw_header = by_canonical.get(column)
        if raw_header is None:
            continue
        value = raw.get(raw_header, "")
        out[column] = value.strip() if isinstance(value, str) else value
    return out


def build_precheck(
    kind: str, parsed: parsers.ParsedFile, size: int, settings: Any
) -> dict[str, Any]:
    suggested = suggest_mapping(kind, parsed.columns)
    missing = missing_required_for_mapping(kind, set(suggested.values()))
    sample_rows = [_sample_row(kind, row.raw, suggested) for row in parsed.rows[:5]]
    canonical_rows = [_canonical_values(row.raw, suggested) for row in parsed.rows]
    warning_items: list[dict[str, Any]] = []
    for column in missing:
        warning_items.append({
            "row_no": None, "column": column, "code": "MISSING_REQUIRED_COLUMN",
            "message": f"缺少必填列：{column}",
        })
    for idx, issue in structural_issues(kind, canonical_rows, tolerance=settings.yield_tolerance):
        row_no = parsed.rows[idx].row_no if idx < len(parsed.rows) else None
        warning_items.append({"row_no": row_no, "column": issue.column, "code": issue.code, "message": issue.message})
    limit = 100
    warnings = warning_items[:limit]
    row_count = len(parsed.rows)
    return {
        "kind": kind,
        "kind_label": kind_label(kind),
        "columns": list(parsed.columns),
        "required_columns": templates.template_required_columns(kind),
        "sample_rows": sample_rows,
        "row_count": row_count,
        "size": size,
        "thresholds": {"max_rows": settings.import_sync_max_rows, "max_bytes": settings.import_sync_max_bytes},
        "async_recommended": row_count > settings.import_sync_max_rows or size > settings.import_sync_max_bytes,
        "suggested_mapping": suggested,
        "missing_required_columns": missing,
        "warnings": warnings,
        "warning_count": len(warning_items),
        "warnings_truncated": len(warning_items) > len(warnings),
        "max_rows": settings.import_max_rows,
        "encoding": parsed.encoding,
        "format": parsed.format,
    }


def create_precheck_job(
    db: Session,
    *,
    kind: str,
    filename: str,
    data: bytes,
    user: Any,
    content_type: str | None = None,
) -> ImportJob:
    kind = ensure_kind(kind)
    settings = get_settings()
    max_bytes = int(settings.upload_max_mb) * 1024 * 1024
    if len(data) > max_bytes:
        raise AppError(
            413, "IMPORT_FILE_TOO_LARGE", f"文件大小超过上限（{settings.upload_max_mb}MB）",
            f"当前文件 {len(data)} 字节，最大允许 {max_bytes} 字节；请压缩或拆分后重试",
        )
    if not filename or not (filename or "").strip():
        raise AppError(422, "IMPORT_PARSE_FAILED", "缺少文件名", "请上传带 .xlsx/.xls/.csv 扩展名的文件")
    parsed = parsers.parse_import_file(data, filename, settings.import_max_rows)
    precheck = build_precheck(kind, parsed, len(data), settings)
    # 只读模拟：用与实际提交相同的校验/去重逻辑给出重复/冲突/合规失败提示，
    # 在独立事务中执行并回滚，绝不写入主数据。
    if not precheck.get("missing_required_columns"):
        try:
            hints, estimated = _simulate_precheck(
                kind, parsed, precheck.get("suggested_mapping") or {}, settings, user,
            )
        except Exception:  # noqa: BLE001 - 预览失败不影响预检本身
            logger.exception("导入预检去重/冲突预览失败，回退为结构校验提示")
        else:
            precheck["warnings"] = hints[:100]
            precheck["warning_count"] = len(hints)
            precheck["warnings_truncated"] = len(hints) > 100
            precheck["dedupe_preview"] = {
                "total": estimated.get("total", len(parsed.rows)),
                "created": estimated.get("created", 0),
                "updated": estimated.get("updated", 0),
                "duplicate": estimated.get("duplicate", 0),
                "pending_confirmation": estimated.get("pending_confirmation", 0),
                "compliance_failed": estimated.get("compliance_failed", 0),
                "errors": estimated.get("errors", 0),
            }
    job_id = new_id()
    stored = get_storage().save_bytes(data, category=f"imports/{job_id}", filename=filename, mime=content_type, key="source")
    original_name = safe_filename(filename, max_len=200)
    job = ImportJob(
        id=job_id,
        tenant_id=user.tenant_id,
        kind=kind,
        file_uri=stored.uri,
        original_name=original_name,
        size=len(data),
        file_hash=stored.sha256,
        row_count=len(parsed.rows),
        status=IMPORT_PRECHECK,
        progress=0,
        processed_rows=0,
        dedupe_policy="skip",
        mapping_json={},
        precheck_json=precheck,
        stats_json={},
        requested_by=user.id,
        idempotency_key="",
    )
    db.add(job)
    write_audit(
        db,
        actor=user,
        action="import.precheck",
        object_type="import_job",
        object_id=job_id,
        summary=f"导入预检：{kind_label(kind)}，{len(parsed.rows)} 行，{len(data)} 字节",
        detail={
            "kind": kind,
            "file_hash": stored.sha256,
            "row_count": len(parsed.rows),
            "size": len(data),
            "original_name": original_name,
            "warning_count": precheck.get("warning_count", 0),
            "missing_required_columns": precheck.get("missing_required_columns", []),
        },
    )
    db.commit()
    db.refresh(job)
    return job


# ---------------------------------------------------------------- 提交
def commit_import_job(
    db: Session,
    job: ImportJob,
    *,
    user: Any,
    mapping: dict[str, str] | None = None,
    dedupe_policy: str = "skip",
    mode: str = "auto",
) -> ImportJob:
    if job.tenant_id != user.tenant_id:
        raise not_found("导入任务", job.id)
    if job.status != IMPORT_PRECHECK:
        raise AppError(
            409, "INVALID_STATE_TRANSITION",
            f"当前任务状态不可提交：{IMPORT_STATUS_LABELS.get(job.status, job.status)}",
            "仅预检状态（precheck）的任务可以提交；已提交任务请重试或重新上传",
        )
    if job.requested_by and job.requested_by != user.id and not getattr(user, "is_admin", False):
        raise AppError(403, "FORBIDDEN", "仅任务发起人可以提交该导入任务", "请由发起人提交，或由管理员处理")

    dedupe_policy = (dedupe_policy or "skip").strip()
    if dedupe_policy not in DEDUPE_POLICIES:
        raise AppError(
            422, "IMPORT_DEDUPE_POLICY_INVALID", f"不支持的去重策略：{dedupe_policy}",
            "可选：" + "、".join(DEDUPE_POLICIES),
            errors=[{"field": "dedupe_policy", "reason": "unsupported"}],
        )
    mode = (mode or "auto").strip()
    if mode not in IMPORT_MODES:
        raise AppError(
            422, "IMPORT_MODE_INVALID", f"不支持的执行模式：{mode}",
            "可选：auto、sync、async", errors=[{"field": "mode", "reason": "unsupported"}],
        )

    precheck = job.precheck_json or {}
    columns = list(precheck.get("columns") or [])
    suggested = precheck.get("suggested_mapping") or suggest_mapping(job.kind, columns)
    effective = dict(mapping) if mapping else dict(suggested)
    checked, errors = check_mapping(job.kind, effective, columns)
    if errors:
        missing = [
            e["field"] for e in errors
            if e.get("reason") in ("缺少必填列", "value_num 与 value_text 至少映射一列")
        ]
        detail = ("缺少必填列：" + "、".join(missing)) if missing else "列映射不符合模板要求"
        raise AppError(422, "IMPORT_MAPPING_INVALID", "列映射校验失败，未覆盖全部必填列", detail, errors=errors)

    settings = get_settings()
    over_threshold = job.row_count > settings.import_sync_max_rows or job.size > settings.import_sync_max_bytes
    is_async = mode == "async" or (mode != "sync" and over_threshold)

    job.mapping_json = checked
    job.dedupe_policy = dedupe_policy
    job.status = IMPORT_QUEUED
    job.progress = 0
    job.processed_rows = 0
    job.started_at = None
    job.finished_at = None
    job.error_code = ""
    job.error_message = ""
    job.stats_json = _with_row_counts(_empty_stats(job.row_count, 0))
    write_audit(
        db, actor=user, action="import.commit", object_type="import_job", object_id=job.id,
        summary=f"提交导入：{kind_label(job.kind)}，{job.row_count} 行，去重策略 {dedupe_policy}，{'异步' if is_async else '同步'}",
        detail={
            "kind": job.kind, "file_hash": job.file_hash, "row_count": job.row_count,
            "file_size": job.size, "dedupe_policy": dedupe_policy, "mode": mode,
            "async": is_async, "mapping": checked,
        },
    )
    db.commit()
    job_id = job.id

    if is_async:
        if not dispatch_job(job_id):
            _mark_dispatch_failed(db, job_id)
        fresh = _fresh_job(db, job_id)
        return fresh or job

    # 同步：在请求内处理完成（后台函数自管 session），随后刷新任务返回最终结果
    process_import_job(job_id)
    fresh = _fresh_job(db, job_id)
    return fresh or job


# ---------------------------------------------------------------- 暂停/恢复/取消/重试
def pause_import_job(db: Session, job: ImportJob, *, user: Any) -> ImportJob:
    if job.tenant_id != user.tenant_id:
        raise not_found("导入任务", job.id)
    previous_status = job.status
    res = db.execute(
        update(ImportJob)
        .where(ImportJob.id == job.id, ImportJob.tenant_id == user.tenant_id, ImportJob.status.in_([IMPORT_QUEUED, IMPORT_RUNNING]))
        .values(status=IMPORT_PAUSED)
    )
    if not res.rowcount:
        db.rollback()
        fresh = _fresh_job(db, job.id)
        state = fresh.status if fresh else "unknown"
        raise AppError(
            409, "INVALID_STATE_TRANSITION",
            f"当前任务状态不可暂停：{IMPORT_STATUS_LABELS.get(state, state)}",
            "仅排队中（queued）或运行中（running）的任务可以暂停",
        )
    write_audit(
        db, actor=user, action="import.pause", object_type="import_job", object_id=job.id,
        summary=f"暂停导入任务：{kind_label(job.kind)}",
        detail={"from_status": previous_status, "to_status": IMPORT_PAUSED, "processed_rows": job.processed_rows},
    )
    db.commit()
    return _fresh_job(db, job.id) or job


def resume_import_job(db: Session, job: ImportJob, *, user: Any) -> ImportJob:
    if job.tenant_id != user.tenant_id:
        raise not_found("导入任务", job.id)
    processed_snapshot = job.processed_rows
    res = db.execute(
        update(ImportJob)
        .where(ImportJob.id == job.id, ImportJob.tenant_id == user.tenant_id, ImportJob.status == IMPORT_PAUSED)
        .values(status=IMPORT_RUNNING)
    )
    if not res.rowcount:
        db.rollback()
        fresh = _fresh_job(db, job.id)
        state = fresh.status if fresh else "unknown"
        raise AppError(
            409, "INVALID_STATE_TRANSITION",
            f"当前任务状态不可恢复：{IMPORT_STATUS_LABELS.get(state, state)}",
            "仅已暂停（paused）的任务可以恢复",
        )
    write_audit(
        db, actor=user, action="import.resume", object_type="import_job", object_id=job.id,
        summary=f"恢复导入任务：{kind_label(job.kind)}",
        detail={"from_status": IMPORT_PAUSED, "to_status": IMPORT_RUNNING, "processed_rows": processed_snapshot},
    )
    db.commit()
    if not is_job_active(job.id):
        if not dispatch_job(job.id):
            _mark_dispatch_failed(db, job.id)
    return _fresh_job(db, job.id) or job


def _wait_until_finished(job_id: str, timeout: float = 2.5) -> None:
    deadline = _time.monotonic() + timeout
    while _time.monotonic() < deadline:
        session = get_session_factory()()
        try:
            row = session.execute(select(ImportJob.status, ImportJob.finished_at).where(ImportJob.id == job_id)).first()
        finally:
            session.close()
        if row is None or (row[0] in TERMINAL_STATUSES and row[1] is not None):
            return
        _time.sleep(0.02)


def cancel_import_job(db: Session, job: ImportJob, *, user: Any) -> ImportJob:
    if job.tenant_id != user.tenant_id:
        raise not_found("导入任务", job.id)
    previous_status = job.status
    allowed = list(CANCELLABLE_STATUSES)
    res = db.execute(
        update(ImportJob)
        .where(ImportJob.id == job.id, ImportJob.tenant_id == user.tenant_id, ImportJob.status.in_(allowed))
        .values(status=IMPORT_CANCELLED)
    )
    if not res.rowcount:
        db.rollback()
        fresh = _fresh_job(db, job.id)
        state = fresh.status if fresh else "unknown"
        raise AppError(
            409, "INVALID_STATE_TRANSITION",
            f"当前任务状态不可取消：{IMPORT_STATUS_LABELS.get(state, state)}",
            "仅预检、排队、运行或已暂停的任务可以取消",
        )
    write_audit(
        db, actor=user, action="import.cancel", object_type="import_job", object_id=job.id,
        summary=f"取消导入任务：{kind_label(job.kind)}",
        detail={"from_status": previous_status, "to_status": IMPORT_CANCELLED, "processed_rows": job.processed_rows},
    )
    db.commit()
    if is_job_active(job.id):
        # 等待后台线程在行边界停下并写入终态/通知；超时也不影响取消语义
        _wait_until_finished(job.id, timeout=2.5)
    else:
        _finalize_cancelled(db, job.id)
    return _fresh_job(db, job.id) or job


def retry_import_job(db: Session, job: ImportJob, *, user: Any) -> ImportJob:
    if job.tenant_id != user.tenant_id:
        raise not_found("导入任务", job.id)
    if job.status not in RETRYABLE_STATUSES:
        raise AppError(
            409, "INVALID_STATE_TRANSITION",
            f"当前任务状态不可重试：{IMPORT_STATUS_LABELS.get(job.status, job.status)}",
            "仅失败、部分成功或已取消的任务可以重试",
        )
    new_job_id = new_id()
    base_stats = _with_row_counts(_empty_stats(job.row_count, 0))
    base_stats["retried_from"] = job.id
    precheck = dict(job.precheck_json or {})
    # 预检阶段被取消的任务尚未保存映射：重试时回退到预检建议映射
    mapping_json = dict(job.mapping_json or {}) or dict(precheck.get("suggested_mapping") or {})
    new_job = ImportJob(
        id=new_job_id,
        tenant_id=job.tenant_id,
        kind=job.kind,
        file_uri=job.file_uri,
        original_name=job.original_name,
        size=job.size,
        file_hash=job.file_hash,
        row_count=job.row_count,
        status=IMPORT_QUEUED,
        progress=0,
        processed_rows=0,
        dedupe_policy=job.dedupe_policy,
        mapping_json=mapping_json,
        precheck_json=precheck,
        stats_json=base_stats,
        requested_by=user.id,
        idempotency_key="",
    )
    db.add(new_job)
    write_audit(
        db, actor=user, action="import.retry", object_type="import_job", object_id=new_job_id,
        summary=f"重试导入任务：{kind_label(job.kind)}（源任务 {job.id}）",
        detail={
            "source_job_id": job.id, "retried_from": job.id, "kind": job.kind,
            "file_hash": job.file_hash, "dedupe_policy": job.dedupe_policy,
            "row_count": job.row_count, "source_status": job.status,
        },
    )
    db.commit()
    if not dispatch_job(new_job_id):
        _mark_dispatch_failed(db, new_job_id)
    return _fresh_job(db, new_job_id) or new_job


# ---------------------------------------------------------------- 回执
def build_receipt(
    db: Session,
    job: ImportJob,
    *,
    receipt_type: str = "errors",
    fmt: str = "csv",
    user: Any,
) -> tuple[bytes, str, str]:
    if job.tenant_id != user.tenant_id:
        raise not_found("导入任务", job.id)
    receipt_type = (receipt_type or "errors").strip().lower()
    if receipt_type not in RECEIPT_TYPES:
        raise AppError(
            422, "IMPORT_RECEIPT_TYPE_INVALID", f"不支持的回执类型：{receipt_type}",
            "可选：errors、duplicates、success、pending、all",
            errors=[{"field": "type", "reason": "unsupported"}],
        )
    fmt = (fmt or "csv").strip().lower()
    if fmt not in ("csv", "xlsx"):
        raise AppError(
            422, "IMPORT_FORMAT_INVALID", f"回执仅支持 csv 或 xlsx 格式",
            f"收到的格式：{fmt}", errors=[{"field": "format", "reason": "unsupported"}],
        )
    if job.status not in TERMINAL_STATUSES:
        raise AppError(
            409, "INVALID_STATE_TRANSITION", "任务尚未结束，暂不可下载回执",
            "回执仅在任务完成、部分成功、失败或取消后可下载",
        )
    statuses = _RECEIPT_ROW_FILTERS[receipt_type]
    query = select(ImportRow).where(ImportRow.job_id == job.id)
    if statuses is not None:
        query = query.where(ImportRow.status.in_(list(statuses)))
    rows = list(db.scalars(query.order_by(ImportRow.row_no.asc(), ImportRow.id.asc())).all())
    total_rows = int(db.scalar(select(func.count()).select_from(ImportRow).where(ImportRow.job_id == job.id)) or 0)
    if total_rows == 0:
        raise AppError(
            409, "IMPORT_RECEIPT_UNAVAILABLE", "任务尚未产生任何行结果，暂无可下载回执",
            "被取消或失败且未处理任何数据行的任务没有行级回执",
        )
    mapping = job.mapping_json or {}
    mapped_canonicals = set(mapping.values())
    template_cols = [c for c in TEMPLATE_HEADERS.get(job.kind, []) if c in mapped_canonicals]
    canonical_to_raw: dict[str, str] = {}
    for raw_header, canonical in mapping.items():
        canonical_to_raw.setdefault(canonical, raw_header)
    headers = ["row_no", "status", "error_column", "error_code", "error_message"] + template_cols
    records: list[dict[str, Any]] = []
    for row in rows:
        raw = row.raw_json or {}
        record: dict[str, Any] = {
            "row_no": row.row_no,
            "status": row.status,
            "error_column": row.error_column or "",
            "error_code": row.error_code or "",
            "error_message": row.error_message or "",
        }
        for column in template_cols:
            raw_header = canonical_to_raw.get(column)
            value: Any = raw.get(raw_header, "") if raw_header is not None else ""
            if isinstance(value, (list, dict)):
                value = json.dumps(value, ensure_ascii=False)
            record[column] = value
        records.append(record)

    filename = f"import-{job.id}-{receipt_type}.{fmt}"
    if fmt == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\r\n")
        writer.writerow(headers)
        for record in records:
            writer.writerow([
                _spreadsheet_safe(record.get(h, "")) if record.get(h, "") is not None else ""
                for h in headers
            ])
        content = ("\ufeff" + buf.getvalue()).encode("utf-8")
        media_type = "text/csv; charset=utf-8"
    else:
        from openpyxl import Workbook
        from openpyxl.styles import Font
        from openpyxl.utils import get_column_letter

        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "回执"
        sheet.append(headers)
        for cell in sheet[1]:
            cell.font = Font(bold=True)
        for record in records:
            sheet.append([
                _spreadsheet_safe(record.get(h, "")) if record.get(h, "") is not None else ""
                for h in headers
            ])
        for idx, header in enumerate(headers, start=1):
            sheet.column_dimensions[get_column_letter(idx)].width = max(12, min(40, len(header) + 8))
        sheet.freeze_panes = "A2"
        out = io.BytesIO()
        workbook.save(out)
        content = out.getvalue()
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

    write_audit(
        db, actor=user, action="import.receipt_export", object_type="import_job", object_id=job.id,
        summary=f"导出导入回执：{receipt_type}（{fmt}），{len(records)} 行",
        detail={"type": receipt_type, "format": fmt, "row_count": len(records), "job_status": job.status},
    )
    db.commit()
    return content, media_type, filename


# ================================================================ 后台处理
@dataclass
class RowOutcome:
    row_no: int
    raw: dict[str, Any]
    normalized: dict[str, Any]
    status: str
    duplicate_of: str | None = None
    target_id: str | None = None
    error_code: str = ""
    error_message: str = ""
    error_column: str = ""


@dataclass
class _JobContext:
    db: Session
    job: ImportJob
    actor: dict[str, Any]
    tenant_id: str
    user_id: str | None
    settings: Any
    products_loaded: bool = False
    products_all: list[Product] = field(default_factory=list)
    property_cache: dict[str, list[PropertyValue]] = field(default_factory=dict)


def _outcome_failed(prow: ParsedRow, prepared: Prepared, issues: list[Issue]) -> RowOutcome:
    first = issues[0] if issues else Issue("COMPLIANCE_FAILED", "数据未通过校验", "")
    messages: list[str] = []
    for issue in issues:
        if issue.message not in messages:
            messages.append(issue.message)
    return RowOutcome(
        row_no=prow.row_no,
        raw=prow.raw,
        normalized=dict(prepared.data or {}),
        status="compliance_failed",
        error_code=first.code,
        error_message="；".join(messages),
        error_column=first.column,
    )


def _pending_outcome(prow: ParsedRow, prepared: Prepared, message: str, target_id: str | None = None) -> RowOutcome:
    return RowOutcome(
        row_no=prow.row_no,
        raw=prow.raw,
        normalized=dict(prepared.data or {}),
        status="pending_confirmation",
        target_id=target_id,
        error_code="PENDING_CONFIRMATION",
        error_message=message,
    )


def _group_distribution(
    prows: list[ParsedRow],
    prepared: list[Prepared],
    row_issue_lists: list[list[Issue]],
    group_issues: list[Issue],
) -> list[RowOutcome]:
    fallback: Issue | None = group_issues[0] if group_issues else None
    if fallback is None:
        for lst in row_issue_lists:
            if lst:
                fallback = lst[0]
                break
    outcomes: list[RowOutcome] = []
    for prow, item, lst in zip(prows, prepared, row_issue_lists):
        issues = list(lst)
        if not issues and fallback is not None:
            issues = [fallback]
        if not issues:
            issues = [Issue("COMPLIANCE_FAILED", "数据未通过校验", "")]
        outcomes.append(_outcome_failed(prow, item, issues))
    return outcomes


def _simple_outcomes(
    prows: list[ParsedRow],
    prepared: list[Prepared],
    status: str,
    *,
    target_id: str | None = None,
    duplicate_of: str | None = None,
    applied_version: int | None = None,
) -> list[RowOutcome]:
    outcomes: list[RowOutcome] = []
    for prow, item in zip(prows, prepared):
        data = dict(item.data or {})
        if applied_version is not None:
            data["applied_version_no"] = applied_version
        outcomes.append(RowOutcome(
            row_no=prow.row_no, raw=prow.raw, normalized=data, status=status,
            duplicate_of=duplicate_of, target_id=target_id,
        ))
    return outcomes


# ---------------------------------------------------------------- 产品
def _ensure_products(ctx: _JobContext) -> None:
    if ctx.products_loaded:
        return
    ctx.products_all = list(ctx.db.scalars(select(Product).where(Product.tenant_id == ctx.tenant_id)).all())
    ctx.products_loaded = True


def _reset_ctx_caches(ctx: _JobContext) -> None:
    ctx.products_loaded = False
    ctx.products_all = []
    ctx.property_cache = {}


def _product_identity(supplier: Any, grade_code: Any, color: Any) -> tuple[str, str, str]:
    return (norm_text(supplier), norm_text(grade_code), norm_text(color))


def _list_core(values: Any) -> tuple[str, ...]:
    return tuple(sorted({norm_text(v) for v in (values or []) if norm_text(v)}))


def _product_core_from_data(data: dict[str, Any]) -> dict[str, Any]:
    return {
        "supplier": norm_text(data.get("supplier")),
        "grade_code": norm_text(data.get("grade_code")),
        "name": norm_text(data.get("name")),
        "polymer_code": norm_text(data.get("polymer_code")),
        "color": norm_text(data.get("color")),
        "material_category": norm_text(data.get("material_category") or "工程塑料"),
        "reinforcement": norm_text(data.get("reinforcement")),
        "application_tags": _list_core(data.get("application_tags")),
        "process_methods": _list_core(data.get("process_methods")),
        "compliance": _list_core(data.get("compliance")),
        "shape_tags": _list_core(data.get("shape_tags")),
        "cost_min": _round_opt(data.get("cost_min"), 2),
        "cost_max": _round_opt(data.get("cost_max"), 2),
    }


def _product_core_from_orm(product: Product) -> dict[str, Any]:
    return {
        "supplier": norm_text(product.supplier),
        "grade_code": norm_text(product.grade_code),
        "name": norm_text(product.name),
        "polymer_code": norm_text(product.polymer_code),
        "color": norm_text(product.color),
        "material_category": norm_text(product.material_category or "工程塑料"),
        "reinforcement": norm_text(product.reinforcement),
        "application_tags": _list_core(product.application_tags_json),
        "process_methods": _list_core(product.process_methods_json),
        "compliance": _list_core(product.compliance_json),
        "shape_tags": _list_core(product.shape_tags_json),
        "cost_min": _round_opt(product.cost_min, 2),
        "cost_max": _round_opt(product.cost_max, 2),
    }


def _pick_product(items: list[Product]) -> Product | None:
    if not items:
        return None

    def rank(product: Product) -> tuple[int, int, int, float]:
        return (
            1 if product.status == MD_PUBLISHED else 0,
            1 if product.status == MD_DRAFT else 0,
            int(product.version_no or 0),
            _ts(product.updated_at or product.created_at),
        )

    return sorted(items, key=rank, reverse=True)[0]


def _apply_product_data(product: Product, data: dict[str, Any], actor_id: str | None) -> None:
    product.supplier = data["supplier"]
    product.grade_code = data["grade_code"]
    product.name = data["name"]
    product.polymer_code = data["polymer_code"]
    product.color = data["color"]
    if not product.color_hex:
        product.color_hex = "#C8C8C8"
    product.material_category = data.get("material_category") or "工程塑料"
    product.reinforcement = data.get("reinforcement") or ""
    product.application_tags_json = list(data.get("application_tags") or [])
    product.process_methods_json = list(data.get("process_methods") or [])
    product.compliance_json = list(data.get("compliance") or [])
    product.shape_tags_json = list(data.get("shape_tags") or [])
    product.cost_min = data.get("cost_min")
    product.cost_max = data.get("cost_max")
    if not product.cost_currency:
        product.cost_currency = "CNY"
    if actor_id:
        product.updated_by = actor_id


def _new_product(ctx: _JobContext, data: dict[str, Any], version: int) -> Product:
    product = Product(
        id=new_id(),
        tenant_id=ctx.tenant_id,
        status=MD_DRAFT,
        version_no=version,
        is_demo=False,
        source_asset_id=None,
        created_by=ctx.actor.get("id"),
        updated_by=ctx.actor.get("id"),
        color_hex="#C8C8C8",
        cost_currency="CNY",
        cost_basis="导入数据",
    )
    _apply_product_data(product, data, ctx.actor.get("id"))
    return product


def _process_product_row(ctx: _JobContext, prow: ParsedRow, prepared: Prepared) -> RowOutcome:
    if prepared.issues:
        return _outcome_failed(prow, prepared, prepared.issues)
    _ensure_products(ctx)
    data = prepared.data
    identity = _product_identity(data["supplier"], data["grade_code"], data["color"])
    same_identity = [p for p in ctx.products_all if p.status != MD_ARCHIVED and _product_identity(p.supplier, p.grade_code, p.color) == identity]
    all_same_identity = [p for p in ctx.products_all if _product_identity(p.supplier, p.grade_code, p.color) == identity]
    core = _product_core_from_data(data)
    matches = [p for p in same_identity if _product_core_from_orm(p) == core]
    policy = ctx.job.dedupe_policy or "skip"
    max_version = max([int(p.version_no or 0) for p in all_same_identity] or [0])

    if matches:
        target = _pick_product(matches)
        return RowOutcome(
            row_no=prow.row_no, raw=prow.raw, normalized=data, status="duplicate",
            duplicate_of=target.id, target_id=target.id,
        )
    target = _pick_product(same_identity)
    if target is not None and policy == "overwrite_draft" and target.status in (MD_DRAFT, MD_REJECTED):
        _apply_product_data(target, data, ctx.actor.get("id"))
        target.status = MD_DRAFT
        target.updated_by = ctx.actor.get("id")
        ctx.db.add(target)
        return RowOutcome(row_no=prow.row_no, raw=prow.raw, normalized=data, status="updated", target_id=target.id)
    if target is not None and policy == "new_version":
        product = _new_product(ctx, data, max_version + 1)
        ctx.db.add(product)
        ctx.products_all.append(product)
        return RowOutcome(row_no=prow.row_no, raw=prow.raw, normalized=data, status="created", target_id=product.id)
    if target is not None:
        return _pending_outcome(
            prow, prepared,
            "同供应商+牌号+颜色已存在且取值不同，待人工确认；未覆盖既有数据",
            target.id,
        )
    product = _new_product(ctx, data, max_version + 1)
    ctx.db.add(product)
    ctx.products_all.append(product)
    return RowOutcome(row_no=prow.row_no, raw=prow.raw, normalized=data, status="created", target_id=product.id)


# ---------------------------------------------------------------- 物性
_USABLE_PRODUCT_FALLBACK = {MD_PENDING_REVIEW, MD_APPROVED}


def _resolve_product(ctx: _JobContext, code: str) -> tuple[Product | None, str | None]:
    """按牌号定位产品：已发布优先，其次草稿，再次待审/已批准；多个身份视为歧义。"""
    _ensure_products(ctx)
    target = norm_text(code)
    if not target:
        return None, "not_found"
    candidates = [
        p for p in ctx.products_all
        if p.status != MD_ARCHIVED and norm_text(p.grade_code) == target
    ]
    tiers: list[list[Product]] = [
        [p for p in candidates if p.status == MD_PUBLISHED],
        [p for p in candidates if p.status == MD_DRAFT],
        [p for p in candidates if p.status in _USABLE_PRODUCT_FALLBACK],
    ]
    for pool in tiers:
        if not pool:
            continue
        identities = {_product_identity(p.supplier, p.grade_code, p.color) for p in pool}
        if len(identities) > 1:
            return None, "ambiguous"
        pool.sort(key=lambda p: (int(p.version_no or 0), _ts(p.updated_at or p.created_at)), reverse=True)
        return pool[0], None
    return None, "not_found"


def _load_property_values(ctx: _JobContext, product_id: str) -> list[PropertyValue]:
    if product_id not in ctx.property_cache:
        rows = ctx.db.scalars(
            select(PropertyValue).where(
                PropertyValue.tenant_id == ctx.tenant_id,
                PropertyValue.product_id == product_id,
                PropertyValue.status.notin_([MD_ARCHIVED, MD_SUPERSEDED]),
            )
        ).all()
        ctx.property_cache[product_id] = list(rows)
    return ctx.property_cache[product_id]


def _property_full_key_orm(value: PropertyValue) -> tuple[Any, ...]:
    code = value.property_code or ""
    return (
        value.product_id,
        code,
        condition_signature(value.condition_json or {}, code),
        norm_text(value.test_standard),
        _round_opt(value.value_num, 4),
        norm_text(value.value_text) or None,
        normalize_unit(value.unit or ""),
        (value.value_type or "typical").lower(),
    )


def _property_full_key_data(product_id: str, data: dict[str, Any]) -> tuple[Any, ...]:
    code = data.get("property_code") or ""
    return (
        product_id,
        code,
        condition_signature(data.get("condition_json") or {}, code),
        norm_text(data.get("test_standard")),
        _round_opt(data.get("value_num"), 4),
        norm_text(data.get("value_text")) or None,
        normalize_unit(data.get("unit") or ""),
        (data.get("value_type") or "typical").lower(),
    )


def _pick_property(items: list[PropertyValue]) -> PropertyValue | None:
    if not items:
        return None

    def rank(value: PropertyValue) -> tuple[int, int, float]:
        return (
            1 if value.status == MD_PUBLISHED else 0,
            1 if value.status == MD_DRAFT else 0,
            _ts(value.updated_at or value.created_at),
        )

    return sorted(items, key=rank, reverse=True)[0]


def _property_name(code: str) -> str:
    meta = PROPERTY_SCHEMA.get(code) or {}
    return PROPERTY_LABELS.get(code) or str(meta.get("label") or code)


def _apply_property_data(value: PropertyValue, data: dict[str, Any]) -> None:
    value.value_num = data.get("value_num")
    value.value_text = data.get("value_text")
    value.unit = data.get("unit") or ""
    value.test_standard = data.get("test_standard") or ""
    value.condition_json = dict(data.get("condition_json") or {})
    value.specimen = data.get("specimen") or ""
    value.orientation = data.get("orientation") or ""
    value.value_type = data.get("value_type") or "typical"
    value.valid_until = _date_obj(data.get("valid_until"))
    value.property_name = _property_name(data.get("property_code") or value.property_code)
    value.status = MD_DRAFT


def _new_property_value(ctx: _JobContext, product: Product, data: dict[str, Any], revision: int) -> PropertyValue:
    value = PropertyValue(
        id=new_id(),
        tenant_id=ctx.tenant_id,
        product_id=product.id,
        property_code=data["property_code"],
        property_name=_property_name(data["property_code"]),
        value_num=data.get("value_num"),
        value_text=data.get("value_text"),
        unit=data.get("unit") or "",
        test_standard=data.get("test_standard") or "",
        condition_json=dict(data.get("condition_json") or {}),
        specimen=data.get("specimen") or "",
        orientation=data.get("orientation") or "",
        value_type=data.get("value_type") or "typical",
        source_asset_id=None,
        revision=revision,
        status=MD_DRAFT,
        valid_until=_date_obj(data.get("valid_until")),
        is_demo=False,
    )
    _apply_property_data(value, data)
    return value


def _process_property_row(ctx: _JobContext, prow: ParsedRow, prepared: Prepared) -> RowOutcome:
    if prepared.issues:
        return _outcome_failed(prow, prepared, prepared.issues)
    data = prepared.data
    product, error = _resolve_product(ctx, data["product_code"])
    if product is None:
        if error == "ambiguous":
            return RowOutcome(
                row_no=prow.row_no, raw=prow.raw, normalized=data, status="compliance_failed",
                error_code="PRODUCT_AMBIGUOUS",
                error_message=f"产品编码对应多个可用产品，无法唯一定位：{data['product_code']}",
                error_column="product_code",
            )
        return RowOutcome(
            row_no=prow.row_no, raw=prow.raw, normalized=data, status="compliance_failed",
            error_code="PRODUCT_NOT_FOUND",
            error_message=f"未找到可用产品（草稿/待审/已发布）：{data['product_code']}",
            error_column="product_code",
        )
    data["product_id"] = product.id
    values = _load_property_values(ctx, product.id)
    full_key = _property_full_key_data(product.id, data)
    identity = full_key[:4]
    candidates = [v for v in values if _property_full_key_orm(v)[:4] == identity]
    matches = [v for v in candidates if _property_full_key_orm(v) == full_key]
    policy = ctx.job.dedupe_policy or "skip"

    if matches:
        target = _pick_property(matches)
        return RowOutcome(
            row_no=prow.row_no, raw=prow.raw, normalized=data, status="duplicate",
            duplicate_of=target.id, target_id=target.id,
        )
    draft_targets = [v for v in candidates if v.status in (MD_DRAFT, MD_REJECTED)]
    if draft_targets and policy == "overwrite_draft":
        target = sorted(draft_targets, key=lambda v: _ts(v.updated_at or v.created_at), reverse=True)[0]
        _apply_property_data(target, data)
        ctx.db.add(target)
        return RowOutcome(row_no=prow.row_no, raw=prow.raw, normalized=data, status="updated", target_id=target.id)
    if candidates and policy == "new_version":
        revision = max([int(v.revision or 0) for v in candidates] or [0]) + 1
        value = _new_property_value(ctx, product, data, revision)
        ctx.db.add(value)
        values.append(value)
        return RowOutcome(row_no=prow.row_no, raw=prow.raw, normalized=data, status="created", target_id=value.id)
    if candidates:
        target = _pick_property(candidates)
        return _pending_outcome(
            prow, prepared,
            "同一产品、属性、条件与测试方法下已有不同取值（或已发布版本受保护），待人工确认；未覆盖既有数据",
            target.id,
        )
    value = _new_property_value(ctx, product, data, 1)
    ctx.db.add(value)
    values.append(value)
    return RowOutcome(row_no=prow.row_no, raw=prow.raw, normalized=data, status="created", target_id=value.id)


# ---------------------------------------------------------------- 配方
def _formula_components_data(data_list: list[dict[str, Any]]) -> list[dict[str, Any]]:
    components: list[dict[str, Any]] = []
    for data in data_list:
        components.append({
            "component_code": data["component_code"],
            "component_name": data.get("component_name") or data["component_code"],
            "role": data.get("role") or "other",
            "mass_pct": round(float(data.get("mass_pct") or 0), 3),
            "unit_cost_per_kg": data.get("unit_cost_per_kg"),
            "price_currency": data.get("price_currency") or "CNY",
            "evidence_asset_key": data.get("evidence_asset_key") or "",
        })
    return components


def _formula_signature_data(product_id: str, data_list: list[dict[str, Any]], components: list[dict[str, Any]]) -> tuple[Any, ...]:
    base_code = data_list[0].get("base_polymer_code") or ""
    items = [
        (
            norm_text(c["component_code"]),
            norm_text(c["component_name"]),
            (c.get("role") or "").lower(),
            _round_opt(c.get("mass_pct"), 3),
            _round_opt(c.get("unit_cost_per_kg"), 2),
            norm_text(c.get("price_currency") or "CNY"),
        )
        for c in components
    ]
    return (product_id, norm_text(base_code), tuple(sorted(items)))


def _formula_signature_orm(version: FormulaVersion, components: list[FormulaComponent]) -> tuple[Any, ...]:
    items = [
        (
            norm_text(c.component_code),
            norm_text(c.component_name),
            (c.role or "").lower(),
            _round_opt(c.mass_pct, 3),
            _round_opt(c.unit_cost_per_kg, 2),
            norm_text(c.price_currency or "CNY"),
        )
        for c in components
    ]
    return (version.product_id, norm_text(version.base_polymer_code), tuple(sorted(items)))


def _find_formula(db: Session, tenant_id: str, formula_code: str, version_no: int) -> FormulaVersion | None:
    return db.scalar(
        select(FormulaVersion)
        .where(
            FormulaVersion.tenant_id == tenant_id,
            FormulaVersion.formula_code == formula_code,
            FormulaVersion.version_no == version_no,
        )
        .limit(1)
    )


def _formula_components(db: Session, formula_version_id: str) -> list[FormulaComponent]:
    return list(db.scalars(select(FormulaComponent).where(FormulaComponent.formula_version_id == formula_version_id)).all())


def _max_formula_version(db: Session, formula_code: str) -> int:
    value = db.scalar(select(func.max(FormulaVersion.version_no)).where(FormulaVersion.formula_code == formula_code))
    return int(value or 0)


def _find_evidence_asset(db: Session, tenant_id: str, asset_key: str) -> KnowledgeAsset | None:
    if not asset_key:
        return None
    return db.scalar(
        select(KnowledgeAsset)
        .where(KnowledgeAsset.tenant_id == tenant_id, KnowledgeAsset.asset_key == asset_key)
        .order_by(KnowledgeAsset.version_no.desc())
        .limit(1)
    )


def _add_formula_components(ctx: _JobContext, formula_version_id: str, components: list[dict[str, Any]]) -> None:
    for comp in components:
        evidence_key = comp.get("evidence_asset_key") or ""
        evidence = _find_evidence_asset(ctx.db, ctx.tenant_id, evidence_key)
        ctx.db.add(FormulaComponent(
            id=new_id(),
            formula_version_id=formula_version_id,
            component_code=comp["component_code"],
            component_name=comp["component_name"],
            role=comp["role"],
            mass_pct=comp["mass_pct"],
            unit_cost_per_kg=comp.get("unit_cost_per_kg"),
            price_currency=comp.get("price_currency") or "CNY",
            add_stage="",
            supplier_code="",
            source="import",
            evidence_asset_id=evidence.id if evidence else None,
            notes=(f"evidence_asset_key={evidence_key}" if evidence_key and evidence is None else ""),
        ))


def _create_formula(
    ctx: _JobContext,
    data0: dict[str, Any],
    product: Product,
    components: list[dict[str, Any]],
    *,
    version_no: int,
) -> FormulaVersion:
    formula_code = data0["formula_code"]
    version = FormulaVersion(
        id=new_id(),
        tenant_id=ctx.tenant_id,
        product_id=product.id,
        formula_code=formula_code,
        version_no=version_no,
        name=f"{formula_code} v{version_no}",
        purpose="",
        base_polymer_code=product.polymer_code,
        base_polymer_id=product.id,
        source="import",
        status=MD_DRAFT,
        total_pct=round(sum(float(c["mass_pct"]) for c in components), 3),
        confidentiality="internal",
        is_demo=False,
        created_by=ctx.actor.get("id"),
    )
    ctx.db.add(version)
    ctx.db.flush()
    _add_formula_components(ctx, version.id, components)
    return version


def _update_formula(
    ctx: _JobContext,
    version: FormulaVersion,
    data0: dict[str, Any],
    product: Product,
    components: list[dict[str, Any]],
    *,
    version_no: int,
) -> None:
    ctx.db.execute(delete(FormulaComponent).where(FormulaComponent.formula_version_id == version.id))
    version.product_id = product.id
    version.formula_code = data0["formula_code"]
    version.version_no = version_no
    version.name = f"{data0['formula_code']} v{version_no}"
    version.base_polymer_code = product.polymer_code
    version.base_polymer_id = product.id
    version.source = "import"
    version.status = MD_DRAFT
    version.total_pct = round(sum(float(c["mass_pct"]) for c in components), 3)
    version.confidentiality = "internal"
    version.approved_by = None
    version.approved_at = None
    ctx.db.add(version)
    ctx.db.flush()
    _add_formula_components(ctx, version.id, components)


def _process_formula_group(ctx: _JobContext, prows: list[ParsedRow], prepared: list[Prepared]) -> list[RowOutcome]:
    check: GroupCheck = validate_formula_group(prepared, tolerance=ctx.settings.yield_tolerance)
    row_issue_lists = [list(p.issues) for p in prepared]
    for idx, issue in check.row_issues.items():
        if 0 <= idx < len(row_issue_lists):
            row_issue_lists[idx].append(issue)
    group_issues = list(check.group_issues)
    data_list = [p.data for p in prepared]
    product: Product | None = None
    product_code = data_list[0].get("product_code") or ""
    if product_code:
        product, error = _resolve_product(ctx, product_code)
        if product is None:
            if error == "ambiguous":
                group_issues.append(Issue("PRODUCT_AMBIGUOUS", f"产品编码对应多个可用产品，无法唯一定位：{product_code}", "product_code"))
            else:
                group_issues.append(Issue("PRODUCT_NOT_FOUND", f"未找到可用产品（草稿/待审/已发布）：{product_code}", "product_code"))
        else:
            base_code = data_list[0].get("base_polymer_code") or ""
            if base_code and norm_text(base_code) != norm_text(product.polymer_code):
                group_issues.append(Issue(
                    "BASE_POLYMER_MISMATCH",
                    f"base_polymer_code（{base_code}）与产品基体聚合物（{product.polymer_code}）不一致",
                    "base_polymer_code",
                ))
    if any(row_issue_lists) or group_issues:
        return _group_distribution(prows, prepared, row_issue_lists, group_issues)
    assert product is not None

    data0 = data_list[0]
    components = _formula_components_data(data_list)
    formula_code = data0["formula_code"]
    version_no = int(data0["version_no"])
    policy = ctx.job.dedupe_policy or "skip"
    existing = _find_formula(ctx.db, ctx.tenant_id, formula_code, version_no)
    if existing is not None:
        existing_components = _formula_components(ctx.db, existing.id)
        sig_import = _formula_signature_data(product.id, data_list, components)
        if sig_import == _formula_signature_orm(existing, existing_components):
            return _simple_outcomes(prows, prepared, "duplicate", target_id=existing.id, duplicate_of=existing.id, applied_version=existing.version_no)
        if policy == "overwrite_draft" and existing.status in (MD_DRAFT, MD_REJECTED):
            _update_formula(ctx, existing, data0, product, components, version_no=existing.version_no)
            return _simple_outcomes(prows, prepared, "updated", target_id=existing.id, applied_version=existing.version_no)
        if policy == "new_version":
            new_version = max(_max_formula_version(ctx.db, formula_code), version_no) + 1
            created = _create_formula(ctx, data0, product, components, version_no=new_version)
            return _simple_outcomes(prows, prepared, "created", target_id=created.id, applied_version=new_version)
        return [
            _pending_outcome(
                prow, item,
                "同一配方编码与版本已存在且组分不同，待人工确认；未覆盖既有或已发布版本",
                existing.id,
            )
            for prow, item in zip(prows, prepared)
        ]
    created = _create_formula(ctx, data0, product, components, version_no=version_no)
    return _simple_outcomes(prows, prepared, "created", target_id=created.id, applied_version=version_no)


# ---------------------------------------------------------------- 工艺窗口
def _window_code_of(window: ProcessWindow) -> str:
    app = window.applicability_json or {}
    return str(app.get("window_code") or window.basis_formula_ref or "")


def _load_window_groups(ctx: _JobContext, product_id: str | None, window_code: str | None = None) -> dict[str, list[ProcessWindow]]:
    query = select(ProcessWindow).where(ProcessWindow.tenant_id == ctx.tenant_id)
    if product_id is None:
        query = query.where(ProcessWindow.product_id.is_(None))
    else:
        query = query.where(ProcessWindow.product_id == product_id)
    rows = ctx.db.scalars(query).all()
    groups: dict[str, list[ProcessWindow]] = {}
    for window in rows:
        if window_code is not None and norm_text(_window_code_of(window)) != norm_text(window_code):
            continue
        groups.setdefault(window.window_group_id, []).append(window)
    return groups


def _process_items_data(data_list: list[dict[str, Any]]) -> list[tuple[Any, ...]]:
    return [
        (
            norm_text(d.get("param_code")),
            norm_text(d.get("stage") or "未指定"),
            norm_text(d.get("param_name")),
            _round_opt(d.get("min_val"), 4),
            _round_opt(d.get("typ_val"), 4),
            _round_opt(d.get("max_val"), 4),
            d.get("unit") or "",
            condition_object_key(d.get("condition_json")),
            norm_text(d.get("risk_notes")),
        )
        for d in data_list
    ]


def _process_signature_data(data_list: list[dict[str, Any]], product_id: str | None) -> tuple[Any, ...]:
    data0 = data_list[0]
    code = data0.get("window_code") or ""
    basis = data0.get("basis_formula_ref") or code
    return (product_id, norm_text(code), norm_text(basis), tuple(sorted(_process_items_data(data_list))))


def _process_signature_orm(rows: list[ProcessWindow], product_id: str | None) -> tuple[Any, ...]:
    first = rows[0]
    items = [
        (
            norm_text(w.param_code),
            norm_text(w.stage or "未指定"),
            norm_text(w.param_name),
            _round_opt(w.min_val, 4),
            _round_opt(w.typ_val, 4),
            _round_opt(w.max_val, 4),
            w.unit or "",
            condition_object_key(w.condition_json),
            norm_text(w.risk_notes),
        )
        for w in rows
    ]
    return (product_id, norm_text(_window_code_of(first)), norm_text(first.basis_formula_ref or ""), tuple(sorted(items)))


def _pick_window_group(groups: dict[str, list[ProcessWindow]]) -> str | None:
    if not groups:
        return None

    def rank(item: tuple[str, list[ProcessWindow]]) -> tuple[int, int, int, float]:
        rows = item[1]
        first = rows[0]
        return (
            1 if first.status == MD_PUBLISHED else 0,
            1 if first.status == MD_DRAFT else 0,
            int(first.version_no or 0),
            max((_ts(w.updated_at or w.created_at) for w in rows), default=0.0),
        )

    return max(groups.items(), key=rank)[0]


def _create_window_rows(
    ctx: _JobContext,
    group_id: str,
    data_list: list[dict[str, Any]],
    product: Product | None,
    *,
    version_no: int,
) -> None:
    window_code = data_list[0].get("window_code") or ""
    for data in data_list:
        basis = data.get("basis_formula_ref") or window_code
        ctx.db.add(ProcessWindow(
            id=new_id(),
            tenant_id=ctx.tenant_id,
            window_group_id=group_id,
            product_id=product.id if product is not None else None,
            formula_version_id=None,
            basis_formula_ref=basis,
            stage=data.get("stage") or "未指定",
            param_code=data["param_code"],
            param_name=data["param_name"],
            min_val=data.get("min_val"),
            typ_val=data.get("typ_val"),
            max_val=data.get("max_val"),
            unit=data.get("unit") or "",
            condition_json=dict(data.get("condition_json") or {}),
            applicability_json={"window_code": window_code, "import_job_id": ctx.job.id, "source": "import"},
            risk_notes=data.get("risk_notes") or "",
            source_asset_id=None,
            status=MD_DRAFT,
            version_no=version_no,
            is_demo=False,
            created_by=ctx.actor.get("id"),
        ))


def _process_process_group(ctx: _JobContext, prows: list[ParsedRow], prepared: list[Prepared]) -> list[RowOutcome]:
    check = validate_process_group(prepared)
    row_issue_lists = [list(p.issues) for p in prepared]
    for idx, issue in check.row_issues.items():
        if 0 <= idx < len(row_issue_lists):
            row_issue_lists[idx].append(issue)
    group_issues = list(check.group_issues)
    data_list = [p.data for p in prepared]
    product: Product | None = None
    product_code = data_list[0].get("product_code") or ""
    if product_code:
        product, error = _resolve_product(ctx, product_code)
        if product is None:
            if error == "ambiguous":
                group_issues.append(Issue("PRODUCT_AMBIGUOUS", f"产品编码对应多个可用产品，无法唯一定位：{product_code}", "product_code"))
            else:
                group_issues.append(Issue("PRODUCT_NOT_FOUND", f"未找到可用产品（草稿/待审/已发布）：{product_code}", "product_code"))
    if any(row_issue_lists) or group_issues:
        return _group_distribution(prows, prepared, row_issue_lists, group_issues)

    data0 = data_list[0]
    window_code = data0["window_code"]
    version_no = int(data0["version_no"])
    product_id = product.id if product is not None else None
    policy = ctx.job.dedupe_policy or "skip"
    all_groups = _load_window_groups(ctx, product_id, window_code)
    max_version_all = max([int(rows[0].version_no or 0) for rows in all_groups.values()] or [0])

    active = {gid: rows for gid, rows in all_groups.items() if rows and rows[0].status != MD_ARCHIVED}
    requested_groups = {gid: rows for gid, rows in active.items() if int(rows[0].version_no or 0) == version_no}
    existing_id = _pick_window_group(requested_groups)
    if existing_id is not None:
        existing_rows = all_groups[existing_id]
        existing_first = existing_rows[0]
        existing_version = int(existing_first.version_no or 1)
        sig_import = _process_signature_data(data_list, product_id)
        sig_existing = _process_signature_orm(existing_rows, product_id)
        if sig_import == sig_existing:
            return _simple_outcomes(prows, prepared, "duplicate", target_id=existing_id, duplicate_of=existing_id, applied_version=existing_version)
        if policy == "overwrite_draft" and existing_first.status in (MD_DRAFT, MD_REJECTED):
            ctx.db.execute(delete(ProcessWindow).where(ProcessWindow.window_group_id == existing_id))
            _create_window_rows(ctx, existing_id, data_list, product, version_no=existing_version)
            return _simple_outcomes(prows, prepared, "updated", target_id=existing_id, applied_version=existing_version)
        if policy == "new_version":
            new_version = max(max_version_all, existing_version) + 1
            group_id = new_id()
            _create_window_rows(ctx, group_id, data_list, product, version_no=new_version)
            return _simple_outcomes(prows, prepared, "created", target_id=group_id, applied_version=new_version)
        return [
            _pending_outcome(
                prow, item,
                "同一工艺窗口编码、版本与产品已存在且参数不同，待人工确认；未覆盖既有或已发布版本",
                existing_id,
            )
            for prow, item in zip(prows, prepared)
        ]

    versions_present = {int(rows[0].version_no or 0) for rows in all_groups.values() if rows}
    effective_version = version_no
    if effective_version in versions_present:
        effective_version = max(versions_present) + 1
    group_id = new_id()
    _create_window_rows(ctx, group_id, data_list, product, version_no=effective_version)
    return _simple_outcomes(prows, prepared, "created", target_id=group_id, applied_version=effective_version)


# ---------------------------------------------------------------- 专利/标准/文献
def _existing_asset_fingerprint(asset: KnowledgeAsset) -> str:
    meta = dict(asset.metadata_json or {})
    stored = meta.get("content_fingerprint") or meta.get("fingerprint")
    if stored:
        return str(stored)
    data: dict[str, Any] = {key: meta.get(key) for key in ASSET_FINGERPRINT_KEYS}
    data["title"] = asset.title or data.get("title") or ""
    data["license"] = asset.license or data.get("license") or ""
    data["content_text"] = asset.content_text or data.get("content_text") or ""
    data["valid_from"] = asset.valid_from.isoformat() if asset.valid_from else data.get("valid_from")
    data["valid_to"] = asset.valid_to.isoformat() if asset.valid_to else data.get("valid_to")
    data["legal_status_observed_at"] = _iso(asset.legal_status_observed_at) if asset.legal_status_observed_at else data.get("legal_status_observed_at")
    return asset_fingerprint(data)


def _asset_metadata(ctx: _JobContext, data: dict[str, Any], fingerprint: str) -> dict[str, Any]:
    asset_type = data.get("asset_type") or ""
    return {
        "source_type": "import",
        "import_job_id": ctx.job.id,
        "original_filename": ctx.job.original_name,
        "content_fingerprint": fingerprint,
        "candidate": True,
        "asset_type": asset_type,
        "publication_number": data.get("publication_number") or "",
        "applicant": data.get("applicant") or "",
        "jurisdiction": data.get("jurisdiction") or "",
        "legal_status": data.get("legal_status") or "",
        "legal_status_observed_at": data.get("legal_status_observed_at"),
        "source_url": data.get("source_url") or "",
        "license": data.get("license") or "",
        "valid_from": data.get("valid_from"),
        "valid_to": data.get("valid_to"),
        "abstract": data.get("abstract") or "",
        "authors": data.get("authors") or "",
        "doi": data.get("doi") or "",
        "journal": data.get("journal") or "",
        "year": data.get("year"),
        "legal_status_note": (
            "导入题录为外部候选资料，法律状态与来源须人工复核；系统不提供法律意见。"
            if asset_type in ("patent", "standard") else ""
        ),
    }


def _apply_asset_fields(asset: KnowledgeAsset, ctx: _JobContext, data: dict[str, Any], fingerprint: str, *, version_no: int | None = None) -> None:
    asset.asset_key = data["asset_key"]
    asset.asset_type = data["asset_type"]
    asset.title = data["title"]
    if version_no is not None:
        asset.version_no = version_no
    asset.source_type = "import"
    asset.source_uri = data.get("source_url") or ""
    asset.original_filename = ctx.job.original_name
    content_text = data.get("content_text") or ""
    asset.content_text = content_text
    asset.content_hash = sha256_text(content_text)
    asset.size = len(content_text.encode("utf-8"))
    asset.mime = "text/plain; charset=utf-8"
    asset.license = data.get("license") or ""
    asset.classification = "internal"
    asset.acl_json = {}
    asset.tags_json = ["import", data["asset_type"]]
    asset.metadata_json = _asset_metadata(ctx, data, fingerprint)
    asset.status = KA_PENDING_REVIEW
    asset.sync_status = "local_only"
    asset.indexed_at = None
    asset.weknora_doc_id = None
    asset.weknora_kb_id = None
    asset.uploaded_by = ctx.actor.get("id")
    asset.reviewed_by = None
    asset.reviewed_at = None
    asset.review_comment = ""
    asset.published_by = None
    asset.published_at = None
    asset.valid_from = _date_obj(data.get("valid_from"))
    asset.valid_to = _date_obj(data.get("valid_to"))
    asset.legal_status_observed_at = _dt_obj(data.get("legal_status_observed_at"))
    asset.retrieved_at = _now()
    asset.is_demo = False


def _split_chunks(text: str, max_len: int = 800) -> list[str]:
    raw = (text or "").strip()
    if not raw:
        return []
    parts: list[str] = []
    for paragraph in re.split(r"\n\s*\n", raw):
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        if len(paragraph) <= max_len:
            parts.append(paragraph)
        else:
            for start in range(0, len(paragraph), max_len):
                parts.append(paragraph[start:start + max_len])
    return parts


def _replace_asset_chunks(db: Session, asset: KnowledgeAsset, content_text: str) -> None:
    db.execute(delete(KnowledgeChunk).where(KnowledgeChunk.asset_id == asset.id))
    for chunk_no, text in enumerate(_split_chunks(content_text), start=1):
        db.add(KnowledgeChunk(
            id=new_id(),
            asset_id=asset.id,
            chunk_no=chunk_no,
            locator=f"abstract#p{chunk_no}",
            text=text,
            content_hash=sha256_text(text),
        ))


def _new_asset(
    ctx: _JobContext,
    data: dict[str, Any],
    fingerprint: str,
    *,
    version_no: int,
    supersedes_id: str | None = None,
) -> KnowledgeAsset:
    asset = KnowledgeAsset(
        id=new_id(),
        tenant_id=ctx.tenant_id,
        asset_key=data["asset_key"],
        asset_type=data["asset_type"],
        title=data["title"],
        version_no=version_no,
        status=KA_PENDING_REVIEW,
        is_demo=False,
    )
    _apply_asset_fields(asset, ctx, data, fingerprint, version_no=version_no)
    if supersedes_id:
        asset.supersedes_id = supersedes_id
    return asset


def _process_asset_row(ctx: _JobContext, prow: ParsedRow, prepared: Prepared, kind: str) -> RowOutcome:
    if prepared.issues:
        return _outcome_failed(prow, prepared, prepared.issues)
    data = dict(prepared.data)
    fingerprint = data.get("fingerprint") or asset_fingerprint(data)
    asset_key = data["asset_key"]
    existing = ctx.db.scalar(
        select(KnowledgeAsset)
        .where(KnowledgeAsset.tenant_id == ctx.tenant_id, KnowledgeAsset.asset_key == asset_key)
        .order_by(KnowledgeAsset.version_no.desc())
        .limit(1)
    )
    policy = ctx.job.dedupe_policy or "skip"
    if existing is not None:
        if _existing_asset_fingerprint(existing) == fingerprint:
            return RowOutcome(
                row_no=prow.row_no, raw=prow.raw, normalized=data, status="duplicate",
                duplicate_of=existing.id, target_id=existing.id,
            )
        if policy == "overwrite_draft" and existing.status in _ASSET_OVERWRITABLE:
            _apply_asset_fields(existing, ctx, data, fingerprint)
            ctx.db.add(existing)
            ctx.db.flush()
            _replace_asset_chunks(ctx.db, existing, existing.content_text)
            return RowOutcome(row_no=prow.row_no, raw=prow.raw, normalized=data, status="updated", target_id=existing.id)
        if policy == "new_version":
            max_version = int(existing.version_no or 0)
            # 同 asset_key 的所有版本（包含其它资产）取最大版本号
            max_version = max(max_version, int(ctx.db.scalar(
                select(func.max(KnowledgeAsset.version_no)).where(KnowledgeAsset.asset_key == asset_key)
            ) or 0))
            new_version = max_version + 1
            asset = _new_asset(ctx, data, fingerprint, version_no=new_version, supersedes_id=existing.id)
            ctx.db.add(asset)
            ctx.db.flush()
            _replace_asset_chunks(ctx.db, asset, asset.content_text)
            normalized = dict(data)
            normalized["applied_version_no"] = new_version
            return RowOutcome(row_no=prow.row_no, raw=prow.raw, normalized=normalized, status="created", target_id=asset.id)
        return _pending_outcome(
            prow, prepared,
            "相同资产标识已存在且题录/摘要内容不同，待人工确认；未覆盖既有或已发布版本",
            existing.id,
        )
    asset = _new_asset(ctx, data, fingerprint, version_no=1)
    ctx.db.add(asset)
    ctx.db.flush()
    _replace_asset_chunks(ctx.db, asset, asset.content_text)
    return RowOutcome(row_no=prow.row_no, raw=prow.raw, normalized=data, status="created", target_id=asset.id)


# ---------------------------------------------------------------- 任务主循环
def _prepare_rows(kind: str, canonical_rows: list[dict[str, Any]]) -> list[Prepared]:
    if kind == "product":
        return [normalize_product(row) for row in canonical_rows]
    if kind == "property":
        return [normalize_property(row) for row in canonical_rows]
    if kind == "formula":
        return [normalize_formula_row(row) for row in canonical_rows]
    if kind == "process":
        return [normalize_process_row(row) for row in canonical_rows]
    return [normalize_asset(row, kind) for row in canonical_rows]


def _build_units(kind: str, items: list[tuple[ParsedRow, dict[str, Any]]]) -> list[list[int]]:
    if kind not in ("formula", "process"):
        return [[idx] for idx in range(len(items))]
    groups: dict[tuple[str, str], list[int]] = {}
    for idx, (_prow, canonical) in enumerate(items):
        if kind == "formula":
            key = (norm_text(canonical.get("formula_code")), clean_text(canonical, "version_no"))
        else:
            key = (norm_text(canonical.get("window_code")), clean_text(canonical, "version_no") or "1")
        groups.setdefault(key, []).append(idx)
    return list(groups.values())


def _process_unit(ctx: _JobContext, kind: str, prows: list[ParsedRow], prepared: list[Prepared]) -> list[RowOutcome]:
    if kind == "product":
        return [_process_product_row(ctx, prows[0], prepared[0])]
    if kind == "property":
        return [_process_property_row(ctx, prows[0], prepared[0])]
    if kind == "formula":
        return _process_formula_group(ctx, prows, prepared)
    if kind == "process":
        return _process_process_group(ctx, prows, prepared)
    return [_process_asset_row(ctx, prows[0], prepared[0], kind)]


def _simulate_precheck(
    kind: str,
    parsed: parsers.ParsedFile,
    mapping: dict[str, str],
    settings: Any,
    user: Any,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """在独立 session 中模拟一次 ``skip`` 导入并回滚，产出重复/冲突/合规失败提示。

    模拟使用与正式提交完全相同的处理器，因此预检提示与提交后的行状态一致；
    任何 SQL 变更都在 finally 中回滚，不产生主数据、审计或通知。
    """
    items: list[tuple[ParsedRow, dict[str, Any]]] = [
        (prow, _canonical_values(prow.raw, mapping)) for prow in parsed.rows
    ]
    simulated = get_session_factory()()
    try:
        transient_job = ImportJob(
            id="precheck-simulation",
            tenant_id=user.tenant_id,
            kind=kind,
            dedupe_policy="skip",
            mapping_json=dict(mapping),
            precheck_json={},
            original_name=parsed.format,
            row_count=len(items),
            requested_by=user.id,
        )
        ctx = _JobContext(
            db=simulated, job=transient_job,
            actor={"id": user.id, "role": getattr(user, "role", None), "tenant_id": user.tenant_id},
            tenant_id=user.tenant_id, user_id=user.id, settings=settings,
        )
        outcomes: list[RowOutcome] = []
        for unit in _build_units(kind, items):
            prows = [items[idx][0] for idx in unit]
            prepared = _prepare_rows(kind, [items[idx][1] for idx in unit])
            outcomes.extend(_process_unit(ctx, kind, prows, prepared))
            # 模拟逐单元提交的可见性（后续行才能看到前面行的写入）
            simulated.flush()
        counts = _zero_row_counts()
        warnings: list[dict[str, Any]] = []
        for outcome in outcomes:
            if outcome.status in counts:
                counts[outcome.status] += 1
            if outcome.status == "duplicate":
                warnings.append({
                    "row_no": outcome.row_no, "column": "", "code": "DUPLICATE_HINT",
                    "message": "与已有数据或文件内前序行同键同值，提交后将标记为重复并跳过",
                })
            elif outcome.status == "pending_confirmation":
                warnings.append({
                    "row_no": outcome.row_no, "column": outcome.error_column or "", "code": "CONFLICT_HINT",
                    "message": outcome.error_message or "同键记录已存在且取值不同，提交后需人工确认",
                })
            elif outcome.status in ("compliance_failed", "error"):
                warnings.append({
                    "row_no": outcome.row_no, "column": outcome.error_column or "",
                    "code": outcome.error_code or "COMPLIANCE_FAILED",
                    "message": outcome.error_message or "数据未通过校验，提交后不会写入",
                })
        preview = _stats_from_row_counts(counts, len(outcomes), len(outcomes))
        return warnings, preview
    finally:
        try:
            simulated.rollback()
        except Exception:  # noqa: BLE001
            pass
        try:
            simulated.close()
        except Exception:  # noqa: BLE001
            pass


def _wait_if_paused(job_id: str, poll: float) -> str:
    while True:
        state = _read_status(job_id)
        if state is None:
            return IMPORT_FAILED
        if state == IMPORT_PAUSED:
            _time.sleep(poll)
            continue
        return state


def _fail_job(db: Session, job_id: str, code: str, message: str, detail: str = "") -> None:
    try:
        db.rollback()
    except Exception:  # noqa: BLE001
        pass
    try:
        job = _fresh_job(db, job_id)
        if job is None or job.status in TERMINAL_STATUSES:
            return
        counts = _row_counts(db, job_id)
        stats = _stats_from_row_counts(counts, job.row_count, job.processed_rows)
        base = dict(job.stats_json or {})
        if "retried_from" in base:
            stats["retried_from"] = base["retried_from"]
        full_message = message + (f"：{detail}" if detail else "")
        processed = int(job.processed_rows or 0)
        total = int(job.row_count or 0)
        progress = int(round(processed / total * 100)) if total else 0
        if processed < total:
            progress = min(99, progress)
        res = db.execute(
            update(ImportJob)
            .where(ImportJob.id == job_id, ImportJob.status.in_([IMPORT_QUEUED, IMPORT_RUNNING, IMPORT_PAUSED]))
            .values(
                status=IMPORT_FAILED, error_code=code[:60], error_message=full_message[:2000],
                finished_at=_now(), progress=progress, stats_json=_with_row_counts(stats),
            )
        )
        db.commit()
        if res.rowcount:
            job = _fresh_job(db, job_id)
            if job is not None:
                summary = f"导入任务失败：{kind_label(job.kind)}，{message}"
                _audit_terminal(
                    db, job, action="import.failed", result="failed", summary=summary,
                    detail={"error_code": code, "error_message": full_message, "stats": stats, "processed_rows": processed, "total": total},
                    notify_title="导入任务失败", notify_body=summary + f"，任务 {job_id[:8]}。",
                )
                db.commit()
    except Exception:  # noqa: BLE001
        logger.exception("记录导入失败状态时出错：%s", job_id)
        try:
            db.rollback()
        except Exception:  # noqa: BLE001
            pass


def _finalize_cancelled(db: Session, job_id: str) -> bool:
    """写入取消终态（仅当 finished_at 为空时生效）并通知；不重复写审计。"""
    job = _fresh_job(db, job_id)
    if job is None or job.status != IMPORT_CANCELLED:
        return False
    counts = _row_counts(db, job_id)
    stats = _stats_from_row_counts(counts, job.row_count, job.processed_rows)
    base = dict(job.stats_json or {})
    if "retried_from" in base:
        stats["retried_from"] = base["retried_from"]
    total = int(job.row_count or 0)
    processed = int(job.processed_rows or 0)
    progress = int(round(processed / total * 100)) if total else 0
    if processed < total and progress >= 100:
        progress = 99
    res = db.execute(
        update(ImportJob)
        .where(ImportJob.id == job_id, ImportJob.status == IMPORT_CANCELLED, ImportJob.finished_at.is_(None))
        .values(
            finished_at=_now(), progress=progress, processed_rows=processed,
            stats_json=_with_row_counts(stats), error_code="", error_message="",
        )
    )
    db.commit()
    if res.rowcount:
        body = f"任务 {job_id[:8]} 已取消：已处理 {processed}/{total} 行，已写入结果保留，可重试。"
        _notify_requester(db, job, "导入任务已取消", body)
        db.commit()
        return True
    return False


def _finalize_completed(
    db: Session,
    job_id: str,
    *,
    stats: dict[str, Any],
    processed: int,
    total: int,
    final_status: str,
    error_code: str = "",
    error_message: str = "",
) -> str:
    poll = max(0.01, get_settings().job_poll_ms / 1000.0)
    payload = _with_row_counts(stats)
    while True:
        res = db.execute(
            update(ImportJob)
            .where(ImportJob.id == job_id, ImportJob.status.in_([IMPORT_RUNNING, IMPORT_QUEUED]))
            .values(
                status=final_status, stats_json=payload, processed_rows=processed, progress=100,
                finished_at=_now(), error_code=error_code, error_message=error_message,
            )
        )
        db.commit()
        if res.rowcount:
            break
        state = _read_status(job_id)
        if state == IMPORT_PAUSED:
            _time.sleep(poll)
            continue
        if state == IMPORT_CANCELLED:
            _finalize_cancelled(db, job_id)
            return IMPORT_CANCELLED
        if state in TERMINAL_STATUSES:
            return state
        _time.sleep(poll)
    job = _fresh_job(db, job_id)
    if job is None:
        return final_status
    action = "import.complete" if final_status in (IMPORT_SUCCEEDED, IMPORT_PARTIAL) else "import.failed"
    result = "success" if final_status == IMPORT_SUCCEEDED else ("partial" if final_status == IMPORT_PARTIAL else "failed")
    title_map = {
        IMPORT_SUCCEEDED: "导入任务已完成",
        IMPORT_PARTIAL: "导入任务部分成功",
        IMPORT_FAILED: "导入任务失败",
    }
    summary = (
        f"{kind_label(job.kind)}导入结束：共 {total} 行，新增 {stats.get('created', 0)}、更新 {stats.get('updated', 0)}、"
        f"重复 {stats.get('duplicate', 0)}、合规失败 {stats.get('compliance_failed', 0)}、"
        f"待确认 {stats.get('pending_confirmation', 0)}、处理异常 {stats.get('errors', 0)}"
    )
    body = summary + f"；任务 {job_id[:8]}。"
    _audit_terminal(
        db, job, action=action, result=result, summary=summary,
        detail={
            "kind": job.kind, "final_status": final_status, "stats": stats,
            "processed_rows": processed, "total": total,
            "error_code": error_code, "error_message": error_message,
        },
        notify_title=title_map.get(final_status, "导入任务结束"), notify_body=body,
    )
    db.commit()
    return final_status


def process_import_job(job_id: str) -> dict[str, Any] | None:
    """后台（或同步）执行导入任务；自带 session，逐行/逐组提交并检查暂停/取消。"""
    _mark_active(job_id)
    settings = get_settings()
    poll = max(0.01, settings.job_poll_ms / 1000.0)
    db = get_session_factory()()
    try:
        job = db.get(ImportJob, job_id)
        if job is None:
            return None
        if job.status in TERMINAL_STATUSES:
            return {"job_id": job_id, "status": job.status}
        # 启动前若已暂停或取消：暂停则等待，取消则直接收尾
        while True:
            state = _read_status(job_id)
            if state is None:
                return None
            if state == IMPORT_PAUSED:
                _time.sleep(poll)
                continue
            if state in (IMPORT_CANCELLED, *TERMINAL_STATUSES):
                if state == IMPORT_CANCELLED:
                    _finalize_cancelled(db, job_id)
                return {"job_id": job_id, "status": state}
            break

        res = db.execute(
            update(ImportJob)
            .where(ImportJob.id == job_id, ImportJob.status.in_([IMPORT_QUEUED, IMPORT_RUNNING]))
            .values(status=IMPORT_RUNNING, started_at=func.coalesce(ImportJob.started_at, _now()), error_code="", error_message="")
        )
        db.commit()
        if not res.rowcount:
            state = _read_status(job_id)
            if state == IMPORT_CANCELLED:
                _finalize_cancelled(db, job_id)
                return {"job_id": job_id, "status": IMPORT_CANCELLED}
            if state == IMPORT_PAUSED:
                while _read_status(job_id) == IMPORT_PAUSED:
                    _time.sleep(poll)
                state = _read_status(job_id)
                if state == IMPORT_CANCELLED:
                    _finalize_cancelled(db, job_id)
                    return {"job_id": job_id, "status": IMPORT_CANCELLED}
            if state in TERMINAL_STATUSES:
                return {"job_id": job_id, "status": state}

        job = _fresh_job(db, job_id)
        if job is None:
            return None
        # 读取保存的原件并解析
        raw_bytes = get_storage().read_bytes(job.file_uri)
        parsed = parsers.parse_import_file(raw_bytes, job.original_name, settings.import_max_rows)
        mapping = job.mapping_json or {}
        items: list[tuple[ParsedRow, dict[str, Any]]] = [
            (prow, _canonical_values(prow.raw, mapping)) for prow in parsed.rows
        ]
        total = len(items)
        if total == 0:
            raise AppError(422, "IMPORT_PARSE_FAILED", "文件没有数据行", "重新解析源文件未得到任何数据行")

        ctx = _JobContext(
            db=db, job=job, actor=_actor_for_job(db, job),
            tenant_id=job.tenant_id, user_id=job.requested_by, settings=settings,
        )
        base_stats = dict(job.stats_json or {})
        stats = _empty_stats(total=total, processed=0)
        stats["row_counts_by_status"] = _zero_row_counts()
        if "retried_from" in base_stats:
            stats["retried_from"] = base_stats["retried_from"]
        stats["total"] = total
        processed = 0
        units = _build_units(job.kind, items)
        cancelled = False

        for unit in units:
            state = _wait_if_paused(job_id, poll)
            if state == IMPORT_CANCELLED or state in TERMINAL_STATUSES:
                cancelled = state == IMPORT_CANCELLED
                break
            prows = [items[idx][0] for idx in unit]
            canonical_rows = [items[idx][1] for idx in unit]
            prepared = _prepare_rows(job.kind, canonical_rows)
            try:
                outcomes = _process_unit(ctx, job.kind, prows, prepared)
            except Exception as exc:  # noqa: BLE001 - 行级失败隔离
                logger.exception("导入行处理异常：job=%s rows=%s", job_id, [p.row_no for p in prows])
                db.rollback()
                _reset_ctx_caches(ctx)
                # 回滚后重新读取任务上下文（job 对象仍可用，但缓存失效）
                outcomes = [
                    RowOutcome(
                        row_no=p.row_no, raw=p.raw, normalized={}, status="error",
                        error_code="ROW_PROCESS_FAILED",
                        error_message=f"行处理异常（{type(exc).__name__}），未写入该行；请修正后重试",
                    )
                    for p in prows
                ]
            for outcome in outcomes:
                db.add(ImportRow(
                    job_id=job_id,
                    row_no=outcome.row_no,
                    raw_json=outcome.raw,
                    normalized_json=outcome.normalized,
                    status=outcome.status,
                    duplicate_of=outcome.duplicate_of,
                    target_id=outcome.target_id,
                    error_code=outcome.error_code or "",
                    error_message=outcome.error_message or "",
                    error_column=outcome.error_column or "",
                ))
                _apply_outcome_to_stats(stats, outcome.status)
            processed += len(outcomes)
            stats["processed"] = processed
            progress = min(100, int(round(processed / total * 100))) if total else 100
            db.execute(
                update(ImportJob).where(ImportJob.id == job_id).values(
                    processed_rows=processed, progress=progress, stats_json=_with_row_counts(stats),
                )
            )
            db.commit()

        if cancelled:
            _finalize_cancelled(db, job_id)
            return {"job_id": job_id, "status": IMPORT_CANCELLED}
        if processed < total:
            # 未处理完且非取消：等待暂停解除/取消/其它终态
            state = _wait_if_paused(job_id, poll)
            if state == IMPORT_CANCELLED or state in TERMINAL_STATUSES:
                if state == IMPORT_CANCELLED:
                    _finalize_cancelled(db, job_id)
                return {"job_id": job_id, "status": state}

        final_status = _final_status(stats)
        error_code = ""
        error_message = ""
        if final_status == IMPORT_FAILED:
            error_code = "IMPORT_NO_VALID_ROWS"
            error_message = "导入未产生任何成功写入（含重复）的行，请查看错误与待确认回执后修正重试"
        final = _finalize_completed(
            db, job_id, stats=stats, processed=processed, total=total,
            final_status=final_status, error_code=error_code, error_message=error_message,
        )
        return {"job_id": job_id, "status": final, "stats": stats}
    except AppError as exc:
        _fail_job(db, job_id, exc.code, exc.message, detail=exc.detail or "")
        return {"job_id": job_id, "status": IMPORT_FAILED, "error_code": exc.code}
    except Exception as exc:  # noqa: BLE001
        logger.exception("导入任务处理失败：%s", job_id)
        _fail_job(db, job_id, "IMPORT_PROCESS_FAILED", "导入处理失败", detail=f"{type(exc).__name__}: {exc}"[:600])
        return {"job_id": job_id, "status": IMPORT_FAILED, "error_code": "IMPORT_PROCESS_FAILED"}
    finally:
        try:
            db.close()
        except Exception:  # noqa: BLE001
            pass
        _mark_inactive(job_id)
