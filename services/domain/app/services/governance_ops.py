"""定时任务、任务日志、手工执行/重试与内置任务处理器。

对外能力由 ``app.services.governance`` 统一再导出（scheduler 调用 ``execute_due_jobs``）。
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any, Callable
from zoneinfo import ZoneInfo

from croniter import croniter
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import UserContext
from ..constants import ROLE_ADMIN, ROLE_KNOWLEDGE, ROLE_QUALITY
from ..context import get_trace_id
from ..db_types import utcnow
from ..errors import AppError, conflict, not_found
from ..models import (
    ImportJob,
    KnowledgeAsset,
    Notification,
    Product,
    PropertyValue,
    ScheduledJob,
    TaskRun,
    User,
)
from .audit import write_audit
from .governance_common import (
    TASK_STATUS_LABELS,
    iso,
    normalize_task_status,
    normalize_task_trigger,
    notify,
    redact_secrets,
    safe_text,
    task_status_filter_values,
    task_trigger_filter_values,
)
from .governance_config import _test_weknora, _weknora_config

logger = logging.getLogger("xiaosu.governance.ops")

RETRYABLE_TASK_STATUSES = ("failed", "timeout", "warning")
SCHEDULE_CODE_RE = re.compile(r"^[a-z0-9][a-z0-9_.-]{1,79}$")


# ---------------------------------------------------------------- 校验辅助
def _invalid(field: str, reason: str, message: str = "定时任务参数校验失败", code: str = "VALIDATION_ERROR") -> AppError:
    return AppError(422, code, message, f"字段 {field} 不合法：{reason}", errors=[{"field": field, "reason": reason}])


def validate_cron(cron: Any) -> str:
    if not isinstance(cron, str) or not cron.strip():
        raise _invalid("cron", "required", "cron 表达式不能为空", code="INVALID_CRON")
    text = cron.strip()
    if len(text) > 100 or not croniter.is_valid(text):
        raise AppError(
            422, "INVALID_CRON", "cron 表达式无效",
            f"cron 表达式无效：{safe_text(text, 60)}",
            errors=[{"field": "cron", "reason": "invalid_cron"}],
        )
    return text


def validate_timezone(tz: Any) -> str:
    if not isinstance(tz, str) or not tz.strip():
        raise _invalid("timezone", "required", "时区不能为空", code="INVALID_TIMEZONE")
    text = tz.strip()
    try:
        ZoneInfo(text)
    except Exception:
        raise AppError(
            422, "INVALID_TIMEZONE", "时区无效",
            f"时区无效：{safe_text(text, 60)}",
            errors=[{"field": "timezone", "reason": "invalid_timezone"}],
        )
    return text


def next_run_utc(cron: str, timezone_name: str, base: datetime | None = None) -> datetime:
    """按任务时区计算下一次触发时间并转成 UTC（存入 UTCDateTime）。"""
    tz = ZoneInfo(timezone_name)
    base_utc = base or utcnow()
    if base_utc.tzinfo is None:
        base_utc = base_utc.replace(tzinfo=timezone.utc)
    local_now = base_utc.astimezone(tz)
    nxt = croniter(cron, local_now).get_next(datetime)
    if nxt.tzinfo is None:
        nxt = nxt.replace(tzinfo=tz)
    return nxt.astimezone(timezone.utc)


def _check_int(value: Any, field: str, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        if isinstance(value, float) and value.is_integer():
            value = int(value)
        else:
            raise _invalid(field, "expected_integer")
    if value < minimum or value > maximum:
        raise _invalid(field, f"out_of_range:{minimum}-{maximum}")
    return int(value)


def _check_bool(value: Any, field: str) -> bool:
    if not isinstance(value, bool):
        raise _invalid(field, "expected_boolean")
    return value


def _check_str(value: Any, field: str, *, max_len: int, allow_empty: bool = True) -> str:
    if not isinstance(value, str):
        raise _invalid(field, "expected_string")
    text = value.strip()
    if not text and not allow_empty:
        raise _invalid(field, "required")
    if len(text) > max_len:
        raise _invalid(field, "too_long")
    return text


def _owner_id(db: Session, tenant_id: str, owner_id: Any) -> str | None:
    if owner_id is None or (isinstance(owner_id, str) and owner_id.strip() == ""):
        return None
    if not isinstance(owner_id, str):
        raise _invalid("owner_id", "expected_string")
    user = db.scalar(select(User).where(User.tenant_id == tenant_id, User.id == owner_id.strip()))
    if user is None:
        raise _invalid("owner_id", "owner_not_found")
    return user.id


# ---------------------------------------------------------------- 调度序列化
def _job_names(db: Session, tenant_id: str) -> dict[str, str]:
    rows = db.execute(select(ScheduledJob.code, ScheduledJob.name).where(ScheduledJob.tenant_id == tenant_id)).all()
    return {code: name for code, name in rows}


def _user_names(db: Session, ids: set[str]) -> dict[str, str]:
    clean = {i for i in ids if i}
    if not clean:
        return {}
    rows = db.execute(select(User.id, User.name).where(User.id.in_(clean))).all()
    return {uid: name for uid, name in rows}


def _schedule_item(job: ScheduledJob, names: dict[str, str] | None = None) -> dict:
    next_run = job.next_run_at
    if next_run is None and job.enabled:
        try:
            next_run = next_run_utc(job.cron, job.timezone)
        except Exception:
            next_run = None
    return {
        "id": job.id,
        "code": job.code,
        "name": job.name,
        "description": job.description or "",
        "cron": job.cron,
        "timezone": job.timezone,
        "enabled": bool(job.enabled),
        "last_run_at": iso(job.last_run_at),
        "last_status": normalize_task_status(job.last_status),
        "last_summary": job.last_summary or "",
        "next_run_at": iso(next_run),
        "retry_limit": job.retry_limit,
        "timeout_seconds": job.timeout_seconds,
        "owner_id": job.owner_id,
        "owner_name": (names or {}).get(job.owner_id, "") if job.owner_id else "",
        "created_at": iso(job.created_at),
        "updated_at": iso(job.updated_at),
    }


def _get_job(db: Session, actor: UserContext, schedule_id: str) -> ScheduledJob:
    job = db.scalar(select(ScheduledJob).where(ScheduledJob.tenant_id == actor.tenant_id, ScheduledJob.id == schedule_id))
    if job is None:
        raise not_found("定时任务", schedule_id)
    return job


def list_schedules(db: Session, actor: UserContext) -> dict:
    jobs = db.scalars(
        select(ScheduledJob)
        .where(ScheduledJob.tenant_id == actor.tenant_id)
        .order_by(ScheduledJob.created_at.asc(), ScheduledJob.code.asc())
    ).all()
    names = _user_names(db, {job.owner_id for job in jobs if job.owner_id})
    return {"items": [_schedule_item(job, names) for job in jobs]}


def create_schedule(db: Session, actor: UserContext, data: dict) -> dict:
    if not isinstance(data, dict):
        raise _invalid("body", "expected_object")
    code = _check_str(data.get("code"), "code", max_len=80, allow_empty=False)
    if not SCHEDULE_CODE_RE.match(code):
        raise _invalid("code", "invalid_code")
    name = _check_str(data.get("name"), "name", max_len=160, allow_empty=False)
    description = _check_str(data.get("description") or "", "description", max_len=2000)
    cron = validate_cron(data.get("cron"))
    timezone_name = validate_timezone(data.get("timezone") or "Asia/Shanghai")
    enabled = _check_bool(data.get("enabled", True), "enabled")
    retry_limit = _check_int(data.get("retry_limit", 2), "retry_limit", 0, 10)
    timeout_seconds = _check_int(data.get("timeout_seconds", 300), "timeout_seconds", 1, 3600)
    owner_id = _owner_id(db, actor.tenant_id, data.get("owner_id"))

    existing = db.scalar(
        select(ScheduledJob).where(ScheduledJob.tenant_id == actor.tenant_id, ScheduledJob.code == code)
    )
    if existing is not None:
        raise conflict("DUPLICATE_CODE", f"任务编码已存在：{code}", "同一租户内任务编码必须唯一", errors=[{"field": "code", "reason": "duplicate"}])

    job = ScheduledJob(
        tenant_id=actor.tenant_id,
        code=code,
        name=name,
        description=description,
        cron=cron,
        timezone=timezone_name,
        enabled=enabled,
        retry_limit=retry_limit,
        timeout_seconds=timeout_seconds,
        owner_id=owner_id,
        next_run_at=next_run_utc(cron, timezone_name) if enabled else None,
    )
    db.add(job)
    try:
        db.flush()
        write_audit(
            db,
            actor=actor,
            action="schedule.create",
            object_type="schedule",
            object_id=job.id,
            object_version=1,
            summary=f"新建定时任务：{name}（{code}）",
            detail={
                "code": code, "name": name, "cron": cron, "timezone": timezone_name,
                "enabled": enabled, "retry_limit": retry_limit,
                "timeout_seconds": timeout_seconds, "owner_id": owner_id,
                "next_run_at": iso(job.next_run_at),
            },
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(job)
    names = _user_names(db, {owner_id} if owner_id else set())
    return _schedule_item(job, names)


def update_schedule(db: Session, actor: UserContext, schedule_id: str, changes: dict) -> dict:
    if not isinstance(changes, dict):
        raise _invalid("body", "expected_object")
    job = _get_job(db, actor, schedule_id)
    editable = {"name", "description", "cron", "timezone", "enabled", "retry_limit", "timeout_seconds", "owner_id"}
    for key in changes:
        if key not in editable:
            raise _invalid(key, "not_editable", f"字段 {key} 不可编辑")
    before = _schedule_item(job)
    new_cron = validate_cron(changes["cron"]) if "cron" in changes else job.cron
    new_tz = validate_timezone(changes["timezone"]) if "timezone" in changes else job.timezone
    new_enabled = _check_bool(changes["enabled"], "enabled") if "enabled" in changes else bool(job.enabled)
    if "name" in changes:
        job.name = _check_str(changes["name"], "name", max_len=160, allow_empty=False)
    if "description" in changes:
        job.description = "" if changes["description"] is None else _check_str(changes["description"], "description", max_len=2000)
    if "retry_limit" in changes:
        job.retry_limit = _check_int(changes["retry_limit"], "retry_limit", 0, 10)
    if "timeout_seconds" in changes:
        job.timeout_seconds = _check_int(changes["timeout_seconds"], "timeout_seconds", 1, 3600)
    if "owner_id" in changes:
        job.owner_id = _owner_id(db, actor.tenant_id, changes["owner_id"])
    cron_or_tz_changed = new_cron != job.cron or new_tz != job.timezone
    job.cron = new_cron
    job.timezone = new_tz
    job.enabled = new_enabled
    if not new_enabled:
        job.next_run_at = None
    elif cron_or_tz_changed or job.next_run_at is None or "enabled" in changes:
        job.next_run_at = next_run_utc(new_cron, new_tz)
    try:
        write_audit(
            db,
            actor=actor,
            action="schedule.update",
            object_type="schedule",
            object_id=job.id,
            object_version=1,
            summary=f"更新定时任务：{job.name}（{job.code}）",
            detail={"before": before, "after": _schedule_item(job)},
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(job)
    names = _user_names(db, {job.owner_id} if job.owner_id else set())
    return _schedule_item(job, names)


def delete_schedule(db: Session, actor: UserContext, schedule_id: str) -> dict:
    job = _get_job(db, actor, schedule_id)
    payload = {"id": job.id, "code": job.code, "name": job.name, "cron": job.cron, "timezone": job.timezone}
    try:
        write_audit(
            db,
            actor=actor,
            action="schedule.delete",
            object_type="schedule",
            object_id=job.id,
            result="success",
            summary=f"删除定时任务：{job.name}（{job.code}）",
            detail=payload,
        )
        db.delete(job)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"deleted": True, "id": schedule_id}


# ---------------------------------------------------------------- 任务执行
def _task_item(run: TaskRun, job_names: dict[str, str] | None = None) -> dict:
    status = normalize_task_status(run.status) or run.status
    return {
        "id": run.id,
        "job_code": run.job_code,
        "job_name": (job_names or {}).get(run.job_code, run.job_code),
        "status": status,
        "status_label": TASK_STATUS_LABELS.get(status, status),
        "started_at": iso(run.started_at),
        "finished_at": iso(run.finished_at),
        "duration_ms": run.duration_ms,
        "summary": run.summary or "",
        "attempt": run.attempt,
        "dead_letter": bool(run.dead_letter),
        "trigger": normalize_task_trigger(run.trigger),
        "requested_by": run.requested_by,
        "trace_id": run.trace_id,
        "created_at": iso(run.created_at),
    }


def _task_detail(db: Session, run: TaskRun, job_name: str | None = None) -> dict:
    job_names = _job_names(db, run.tenant_id)
    if job_name:
        job_names[run.job_code] = job_name
    item = _task_item(run, job_names)
    item["detail_json"] = redact_secrets(run.detail_json or {})
    return item


def run_scheduled_job(
    db: Session,
    job: ScheduledJob,
    trigger: str = "manual",
    actor: UserContext | None = None,
    *,
    attempt: int = 1,
    retry_of: str | None = None,
) -> TaskRun:
    """创建独立 TaskRun 并同步执行处理器；异常被捕获为 failed（不向请求抛 500）。"""
    job_id = job.id
    job_code = job.code
    job_name = job.name
    tenant_id = job.tenant_id
    actor_id = actor.id if actor is not None else None
    started = utcnow()
    run = TaskRun(
        tenant_id=tenant_id,
        job_code=job_code,
        trigger=trigger,
        status="running",
        started_at=started,
        attempt=max(1, int(attempt or 1)),
        requested_by=actor_id,
        trace_id=get_trace_id(),
        summary="",
        detail_json={"retry_of": retry_of} if retry_of else {},
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    run_id = run.id

    status = "failed"
    summary = ""
    detail: dict[str, Any] = {}
    handler: Callable[[Session, ScheduledJob], dict] | None = HANDLERS.get(job_code)
    if handler is None:
        status = "warning"
        summary = f"未注册任务处理器：{job_code}"
        detail = {"handler_registered": False}
    else:
        try:
            result = handler(db, job) or {}
            if not isinstance(result, dict):
                result = {"summary": str(result)}
            status = str(result.get("status") or "succeeded")
            if status not in ("succeeded", "warning", "failed", "timeout", "cancelled"):
                status = "succeeded"
            summary = str(result.get("summary") or "")
            raw_detail = result.get("detail")
            detail = raw_detail if isinstance(raw_detail, dict) else {}
            db.commit()
        except Exception as exc:  # noqa: BLE001 - 处理器异常转为任务失败
            db.rollback()
            status = "failed"
            summary = safe_text(f"任务执行失败：{type(exc).__name__}: {exc}", 300)
            detail = {"error_type": type(exc).__name__}

    finished = utcnow()
    duration_ms = max(0, int((finished - started).total_seconds() * 1000))
    run = db.get(TaskRun, run_id)
    job_row = db.get(ScheduledJob, job_id) if job_id else None
    retry_limit = max(1, int(job_row.retry_limit if job_row is not None else getattr(job, "retry_limit", 2) or 2))
    dead_letter = status == "failed" and int(attempt or 1) >= retry_limit
    if run is None:  # pragma: no cover - 极端情况
        run = db.get(TaskRun, run_id)
    if run is not None:
        merged_detail = dict(run.detail_json or {})
        merged_detail.update(detail)
        run.status = status
        run.finished_at = finished
        run.duration_ms = duration_ms
        run.summary = safe_text(summary, 2000)
        run.detail_json = merged_detail
        run.dead_letter = dead_letter
    if job_row is not None:
        job_row.last_run_at = started
        job_row.last_status = status
        job_row.last_summary = safe_text(summary, 2000)
        if trigger == "schedule":
            try:
                job_row.next_run_at = next_run_utc(job_row.cron, job_row.timezone, base=finished)
            except Exception:
                job_row.next_run_at = None
    write_audit(
        db,
        actor=actor,
        tenant_id=tenant_id,
        action="task.run",
        object_type="task_run",
        object_id=run_id,
        object_version=attempt,
        result="success" if status in ("succeeded", "warning") else "failed",
        summary=safe_text(f"任务 {job_code}（{trigger}）→ {status}：{summary}", 300),
        detail={
            "job_code": job_code,
            "job_name": job_name,
            "trigger": trigger,
            "status": status,
            "attempt": attempt,
            "dead_letter": dead_letter,
            "retry_of": retry_of,
            "handler_detail": redact_secrets(detail),
        },
    )
    db.commit()
    run = db.get(TaskRun, run_id)
    return run  # type: ignore[return-value]


def run_schedule(db: Session, actor: UserContext, schedule_id: str) -> dict:
    job = _get_job(db, actor, schedule_id)
    job_code = job.code
    job_name = job.name
    run = run_scheduled_job(db, job, trigger="manual", actor=actor)
    write_audit(
        db,
        actor=actor,
        action="schedule.run",
        object_type="schedule",
        object_id=schedule_id,
        summary=f"手工运行定时任务：{job_name}（{job_code}）→ {run.status}",
        detail={"job_code": job_code, "task_run_id": run.id, "status": run.status, "attempt": run.attempt},
    )
    db.commit()
    return _task_detail(db, run, job_name=job_name)


def execute_due_jobs() -> int:
    """调度线程入口：扫描启用且到期的任务并执行；无表/无数据时安全返回 0。"""
    try:
        from ..db import get_session_factory

        session = get_session_factory()()
    except Exception:  # pragma: no cover
        logger.exception("调度器无法创建数据库会话")
        return 0
    count = 0
    try:
        now = utcnow()
        jobs = session.scalars(
            select(ScheduledJob).where(ScheduledJob.enabled.is_(True)).order_by(ScheduledJob.created_at.asc())
        ).all()
        for job in jobs:
            try:
                due = job.next_run_at is None or job.next_run_at <= now
                if not due:
                    continue
                run_scheduled_job(session, job, trigger="schedule")
                count += 1
            except Exception:  # noqa: BLE001
                session.rollback()
                logger.exception("执行到期任务失败：%s", getattr(job, "code", "?"))
        return count
    except Exception:  # noqa: BLE001 - 表不存在/数据库未就绪
        try:
            session.rollback()
        except Exception:
            pass
        logger.exception("调度扫描失败")
        return 0
    finally:
        try:
            session.close()
        except Exception:
            pass


# ---------------------------------------------------------------- 任务日志 API
def list_tasks(
    db: Session,
    actor: UserContext,
    *,
    status: str | None = None,
    job_code: str | None = None,
    trigger: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    page = max(1, int(page or 1))
    page_size = max(1, min(100, int(page_size or 20)))
    conditions = [TaskRun.tenant_id == actor.tenant_id]
    if status:
        conditions.append(TaskRun.status.in_(task_status_filter_values(status)))
    if job_code:
        conditions.append(TaskRun.job_code == job_code)
    if trigger:
        conditions.append(TaskRun.trigger.in_(task_trigger_filter_values(trigger)))
    total = db.scalar(select(func.count()).select_from(TaskRun).where(*conditions)) or 0
    rows = db.scalars(
        select(TaskRun)
        .where(*conditions)
        .order_by(TaskRun.created_at.desc(), TaskRun.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    names = _job_names(db, actor.tenant_id)
    return {
        "items": [_task_item(run, names) for run in rows],
        "total": int(total),
        "page": page,
        "page_size": page_size,
    }


def get_task(db: Session, actor: UserContext, task_id: str) -> dict:
    run = db.scalar(select(TaskRun).where(TaskRun.tenant_id == actor.tenant_id, TaskRun.id == task_id))
    if run is None:
        raise not_found("任务", task_id)
    return _task_detail(db, run)


def retry_task(db: Session, actor: UserContext, task_id: str) -> dict:
    old = db.scalar(select(TaskRun).where(TaskRun.tenant_id == actor.tenant_id, TaskRun.id == task_id))
    if old is None:
        raise not_found("任务", task_id)
    if (normalize_task_status(old.status) or old.status) not in RETRYABLE_TASK_STATUSES:
        raise conflict(
            "INVALID_STATE_TRANSITION",
            f"仅失败、超时或警告的任务可重试，当前状态为 {old.status}",
            "任务已完成或仍在运行，无需重试",
            errors=[{"field": "status", "reason": "not_retryable", "current_status": old.status}],
        )
    job = db.scalar(
        select(ScheduledJob).where(ScheduledJob.tenant_id == actor.tenant_id, ScheduledJob.code == old.job_code)
    )
    attempt = int(old.attempt or 1) + 1
    if job is None:
        transient = ScheduledJob(
            tenant_id=old.tenant_id,
            code=old.job_code,
            name=old.job_code,
            cron="",
            timezone="UTC",
            retry_limit=2,
            timeout_seconds=300,
            enabled=False,
        )
        run = run_scheduled_job(db, transient, trigger="retry", actor=actor, attempt=attempt, retry_of=old.id)
    else:
        run = run_scheduled_job(db, job, trigger="retry", actor=actor, attempt=attempt, retry_of=old.id)
    write_audit(
        db,
        actor=actor,
        action="task.retry",
        object_type="task_run",
        object_id=run.id,
        object_version=attempt,
        result="success" if run.status in ("succeeded", "warning") else "failed",
        summary=safe_text(f"重试任务 {old.job_code}（第 {attempt} 次）→ {run.status}", 300),
        detail={
            "job_code": old.job_code,
            "retry_of": old.id,
            "previous_attempt": old.attempt,
            "attempt": attempt,
            "status": run.status,
            "dead_letter": bool(run.dead_letter),
        },
    )
    db.commit()
    return _task_detail(db, run)


# ---------------------------------------------------------------- 内置处理器
def _handler_property_expiry_scan(db: Session, job: ScheduledJob) -> dict:
    today = utcnow().date()
    tenant_id = job.tenant_id

    assets = db.scalars(
        select(KnowledgeAsset).where(
            KnowledgeAsset.tenant_id == tenant_id,
            KnowledgeAsset.status == "published",
            KnowledgeAsset.valid_to.is_not(None),
            KnowledgeAsset.valid_to < today,
        )
    ).all()
    for asset in assets:
        asset.status = "expired"

    products = db.scalars(
        select(Product).where(
            Product.tenant_id == tenant_id,
            Product.status == "published",
            Product.valid_to.is_not(None),
            Product.valid_to < today,
        )
    ).all()
    for product in products:
        product.status = "expired"

    values = db.scalars(
        select(PropertyValue).where(
            PropertyValue.tenant_id == tenant_id,
            PropertyValue.status == "published",
            PropertyValue.valid_until.is_not(None),
            PropertyValue.valid_until < today,
        )
    ).all()
    for value in values:
        value.status = "expired"

    counts = {
        "expired_assets": len(assets),
        "expired_products": len(products),
        "expired_property_values": len(values),
    }
    total = sum(counts.values())
    notified = 0
    if total > 0:
        title = f"到期扫描：{total} 项已标记过期"
        body = (
            f"本次扫描标记过期：知识 {counts['expired_assets']} 项、"
            f"产品 {counts['expired_products']} 项、物性 {counts['expired_property_values']} 项。"
            "请到对应模块复核并更新有效版本。"
        )
        link = "/knowledge?status=expired" if counts["expired_assets"] else "/master-data"
        roles = [ROLE_KNOWLEDGE, ROLE_ADMIN]
        users = db.scalars(
            select(User).where(User.tenant_id == tenant_id, User.active.is_(True), User.role.in_(roles))
        ).all()
        for user in users:
            notify(db, user.id, title, body, link=link, category="expiry", tenant_id=tenant_id)
            notified += 1
    summary = (
        f"物性/产品/知识到期扫描：知识 {counts['expired_assets']} 项、"
        f"产品 {counts['expired_products']} 项、物性 {counts['expired_property_values']} 项已标记过期"
    )
    return {
        "status": "succeeded",
        "summary": summary,
        "detail": {**counts, "notified_users": notified, "scan_date": today.isoformat()},
    }


def _handler_knowledge_review_reminder(db: Session, job: ScheduledJob) -> dict:
    today = utcnow().date()
    horizon = today + timedelta(days=60)
    tenant_id = job.tenant_id
    assets = db.scalars(
        select(KnowledgeAsset)
        .where(
            KnowledgeAsset.tenant_id == tenant_id,
            KnowledgeAsset.status == "published",
            KnowledgeAsset.valid_to.is_not(None),
            KnowledgeAsset.valid_to >= today,
            KnowledgeAsset.valid_to <= horizon,
        )
        .order_by(KnowledgeAsset.valid_to.asc())
    ).all()
    notified = 0
    if assets:
        day_start = datetime(today.year, today.month, today.day, tzinfo=timezone.utc)
        recipients = db.scalars(
            select(User).where(
                User.tenant_id == tenant_id,
                User.active.is_(True),
                User.role.in_([ROLE_KNOWLEDGE, ROLE_ADMIN]),
            )
        ).all()
        earliest = assets[0].valid_to.isoformat() if assets[0].valid_to else ""
        title = f"知识复审提醒：{len(assets)} 份文档将在 60 天内到期"
        body = (
            f"共 {len(assets)} 份已发布知识文档将在 60 天内到期，最早到期日 {earliest}。"
            "请及时复审或更新版本；本提醒每日最多发送一次。"
        )
        for user in recipients:
            already = db.scalar(
                select(func.count())
                .select_from(Notification)
                .where(
                    Notification.tenant_id == tenant_id,
                    Notification.user_id == user.id,
                    Notification.category == "knowledge_expiry",
                    Notification.created_at >= day_start,
                )
            )
            if already:
                continue
            notify(
                db, user.id, title, body,
                link="/knowledge?filter=expiring", category="knowledge_expiry", tenant_id=tenant_id,
            )
            notified += 1
    if not assets:
        summary = "知识复审提醒：未来 60 天内无到期文档，无需通知"
    elif notified == 0:
        summary = f"知识复审提醒：{len(assets)} 份文档将在 60 天内到期，今日已提醒，不重复发送"
    else:
        summary = f"知识复审提醒：{len(assets)} 份文档将在 60 天内到期，已通知 {notified} 人"
    return {
        "status": "succeeded",
        "summary": summary,
        "detail": {"expiring_assets": len(assets), "notified_users": notified, "window_days": 60},
    }


def _handler_weknora_incremental_sync(db: Session, job: ScheduledJob) -> dict:
    _, runtime = _weknora_config(db, job.tenant_id)
    if not runtime["configured"]:
        return {
            "status": "warning",
            "summary": "WeKnora 未配置，使用本地证据模式",
            "detail": {"configured": False, "enabled": runtime["enabled"]},
        }
    if not runtime["enabled"]:
        return {
            "status": "warning",
            "summary": "WeKnora 连接器已停用，使用本地证据模式",
            "detail": {"configured": True, "enabled": False},
        }
    try:
        from . import weknora

        adapter = weknora.get_adapter(db, job.tenant_id)
    except Exception:  # noqa: BLE001 - 适配器不可用时显式降级
        return {
            "status": "warning",
            "summary": "WeKnora 适配器不可用，使用本地证据模式",
            "detail": {"configured": True, "enabled": True, "adapter_available": False},
        }
    if not getattr(getattr(adapter, "config", None), "active", False):
        return {
            "status": "warning",
            "summary": "WeKnora 未配置或未启用，使用本地证据模式",
            "detail": {"configured": bool(runtime["configured"]), "enabled": bool(runtime["enabled"]), "adapter_active": False},
        }
    # 仅重试已发布且同步待处理/失败的文档，每次最多 3 份；发布流程不受影响。
    pending_total = db.scalar(
        select(func.count())
        .select_from(KnowledgeAsset)
        .where(
            KnowledgeAsset.tenant_id == job.tenant_id,
            KnowledgeAsset.status == "published",
            KnowledgeAsset.sync_status.in_(["pending", "failed"]),
        )
    ) or 0
    assets = db.scalars(
        select(KnowledgeAsset)
        .where(
            KnowledgeAsset.tenant_id == job.tenant_id,
            KnowledgeAsset.status == "published",
            KnowledgeAsset.sync_status.in_(["pending", "failed"]),
        )
        .order_by(KnowledgeAsset.updated_at.asc(), KnowledgeAsset.id.asc())
        .limit(3)
    ).all()
    is_mock = bool(getattr(adapter.config, "mock", False))
    synced = 0
    failed = 0
    errors: list[str] = []
    for asset in assets:
        try:
            result = adapter.sync_asset(asset)
        except Exception as exc:  # noqa: BLE001 - 单份失败不阻塞其余文档
            result = {"ok": False, "message": f"WeKnora 同步异常（{type(exc).__name__}）"}
        meta = dict(asset.metadata_json or {})
        if result.get("ok"):
            asset.sync_status = "synced"
            doc_id = str(result.get("doc_id") or "").strip()
            if doc_id:
                asset.weknora_doc_id = doc_id
            kb_id = str(result.get("kb_id") or "").strip()
            if kb_id:
                asset.weknora_kb_id = kb_id
            asset.indexed_at = result.get("indexed_at") or utcnow()
            meta.pop("sync_error", None)
            meta.pop("sync_error_at", None)
            asset.metadata_json = meta
            synced += 1
        else:
            asset.sync_status = "failed"
            message = safe_text(result.get("message") or "WeKnora 同步失败", 200)
            meta["sync_error"] = message
            meta["sync_error_at"] = utcnow().isoformat()
            asset.metadata_json = meta
            errors.append(message)
            failed += 1
    detail = {
        "configured": True,
        "enabled": True,
        "pending_documents": int(pending_total),
        "attempted": len(assets),
        "synced": synced,
        "failed": failed,
        "mock": is_mock,
    }
    if errors:
        detail["errors"] = errors[:3]
    if not assets:
        return {
            "status": "succeeded",
            "summary": "WeKnora 增量同步：无待同步的已发布文档",
            "detail": detail,
        }
    suffix = "（Mock 模式，未写入真实索引）" if is_mock else ""
    summary = f"WeKnora 增量同步：待同步 {int(pending_total)} 份，本次处理 {len(assets)} 份，成功 {synced} 份，失败 {failed} 份{suffix}"
    return {
        "status": "warning" if failed else "succeeded",
        "summary": safe_text(summary, 300),
        "detail": detail,
    }


def _handler_product_incremental_import(db: Session, job: ScheduledJob) -> dict:
    return {
        "status": "warning",
        "summary": "未配置 PLM/ERP 数据源，跳过增量导入",
        "detail": {"configured": False, "source": "plm/erp"},
    }


def _handler_patent_legal_status_refresh(db: Session, job: ScheduledJob) -> dict:
    return {
        "status": "warning",
        "summary": "未配置专利数据源，跳过刷新",
        "detail": {"configured": False, "source": "patent"},
    }


def _handler_task_retry_cleanup(db: Session, job: ScheduledJob) -> dict:
    runs = db.scalars(
        select(TaskRun).where(
            TaskRun.tenant_id == job.tenant_id,
            TaskRun.status.in_(["failed", "error"]),
            TaskRun.dead_letter.is_(False),
        )
    ).all()
    job_limits = {
        code: retry_limit
        for code, retry_limit in db.execute(
            select(ScheduledJob.code, ScheduledJob.retry_limit).where(ScheduledJob.tenant_id == job.tenant_id)
        ).all()
    }
    marked: list[str] = []
    for run in runs:
        limit = max(1, int(job_limits.get(run.job_code, 2) or 2))
        if int(run.attempt or 1) >= limit:
            run.dead_letter = True
            marked.append(run.id)
    summary = f"重试清理：检查 {len(runs)} 条失败任务，{len(marked)} 条进入死信"
    return {
        "status": "succeeded",
        "summary": summary,
        "detail": {"checked": len(runs), "marked": len(marked), "task_run_ids": marked[:50]},
    }


HANDLERS: dict[str, Callable[[Session, ScheduledJob], dict]] = {
    "property-expiry-scan": _handler_property_expiry_scan,
    "property_expiry_scan": _handler_property_expiry_scan,
    "knowledge-review-reminder": _handler_knowledge_review_reminder,
    "knowledge_review_reminder": _handler_knowledge_review_reminder,
    "weknora-incremental-sync": _handler_weknora_incremental_sync,
    "weknora_incremental_sync": _handler_weknora_incremental_sync,
    "product-incremental-import": _handler_product_incremental_import,
    "product_incremental_import": _handler_product_incremental_import,
    "patent-legal-status-refresh": _handler_patent_legal_status_refresh,
    "patent_legal_status_refresh": _handler_patent_legal_status_refresh,
    "task-retry-cleanup": _handler_task_retry_cleanup,
    "task_retry_cleanup": _handler_task_retry_cleanup,
}
