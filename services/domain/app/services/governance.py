"""平台治理服务：身份/演示模式、首页、配置、用户角色、审计、记忆、通知。

配置与调度/任务实现位于 ``governance_config`` / ``governance_ops``，在此统一再导出，
供路由、调度器（``tasks.execute_due_jobs``）与测试使用。
"""
from __future__ import annotations

import csv
import io
import json
import re
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import UserContext
from ..config import get_settings
from ..constants import (
    ALL_ROLES,
    DEFAULT_SETTINGS,
    DEMO_USER_IDS,
    IMPORT_KINDS,
    REQ_ARCHIVED,
    REQ_CANCELLED,
    REQ_CLARIFYING,
    REQ_DELIVERED,
    REQ_MATCHING,
    REQ_OPTIMIZING,
    REQ_RECEIVED,
    REQ_RESEARCHING,
    REQ_VERIFYING,
    REQUIREMENT_STATUS_LABELS,
    ROLE_ADMIN,
    ROLE_SALES,
)
from ..db_types import utcnow
from ..errors import AppError, conflict, forbidden, not_found
from ..models import (
    AuditEvent,
    Customer,
    FollowUp,
    ImportJob,
    MemoryEntry,
    Notification,
    Product,
    PropertyValue,
    Requirement,
    RequirementBaseline,
    ScheduledJob,
    Scheme,
    SystemSetting,
    TaskRun,
    User,
)
from ..security import validate_email
from .audit import write_audit
from .governance_common import (
    APP_VERSION,
    IMPORT_STATUS_LABELS,
    MEMORY_PERMISSIONS,
    MEMORY_SCOPES,
    MEMORY_STATUSES,
    TASK_STATUS_LABELS,
    awaiting_confirmation_count,
    awaiting_confirmation_definition,
    base_scope,
    customer_scope_ids,
    iso,
    month_bounds_utc,
    nav_list,
    normalize_task_status,
    normalize_task_trigger,
    notification_item,
    notify,
    notify_roles,
    parse_iso_datetime,
    permissions_list,
    redact_secrets,
    requirement_scope_ids,
    role_label,
    safe_text,
    sanitize_link,
    scope_note,
    unread_notification_count,
)
from .governance_config import get_config, test_connector, update_config  # noqa: F401 (re-export)
from .governance_ops import (  # noqa: F401 (re-export)
    HANDLERS,
    create_schedule,
    delete_schedule,
    execute_due_jobs,
    get_task,
    list_schedules,
    list_tasks,
    next_run_utc,
    retry_task,
    run_schedule,
    run_scheduled_job,
    update_schedule,
    validate_cron,
    validate_timezone,
)

__all__ = [
    "APP_VERSION",
    "HANDLERS",
    "execute_due_jobs",
    "run_scheduled_job",
    "notify",
    "notify_roles",
    "me_payload",
    "demo_users",
    "switch_demo_user",
    "dashboard_payload",
    "get_config",
    "update_config",
    "test_connector",
    "list_schedules",
    "create_schedule",
    "update_schedule",
    "delete_schedule",
    "run_schedule",
    "list_tasks",
    "get_task",
    "retry_task",
    "list_notifications",
    "mark_notification_read",
    "mark_all_notifications_read",
    "list_users",
    "list_roles",
    "create_user",
    "update_user",
    "query_audit",
    "export_audit",
    "list_memories",
    "create_memory",
    "confirm_memory",
    "update_memory",
    "delete_memory",
]


# ================================================================ 身份 / 演示模式
def _tenant_name(db: Session, tenant_id: str) -> str:
    name = DEFAULT_SETTINGS["organization"]["tenant_name"]
    row = db.scalar(
        select(SystemSetting).where(SystemSetting.tenant_id == tenant_id, SystemSetting.group_name == "organization")
    )
    if row is not None and isinstance(row.settings_json, dict) and row.settings_json.get("tenant_name"):
        name = str(row.settings_json["tenant_name"])
    return name


def _user_public(user: User) -> dict:
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "role": user.role,
        "role_label": role_label(user.role),
        "title": user.title or "",
        "tenant_id": user.tenant_id,
        "is_demo": bool(user.is_demo),
    }


def me_payload(db: Session, actor: UserContext) -> dict:
    """当前登录用户、角色权限、导航、未读通知与演示模式标识。"""
    settings = get_settings()
    return {
        "user": {
            "id": actor.id,
            "name": actor.name,
            "email": actor.email,
            "role": actor.role,
            "role_label": role_label(actor.role),
            "title": actor.title or "",
            "tenant_id": actor.tenant_id,
            "is_demo": bool(actor.is_demo_user),
        },
        "permissions": permissions_list(actor.role),
        "nav": nav_list(actor.role),
        "demo_mode": bool(settings.demo_mode),
        "demo_auth": bool(settings.demo_auth),
        "tenant_id": actor.tenant_id,
        "tenant_name": _tenant_name(db, actor.tenant_id),
        "app_version": APP_VERSION,
        "unread_notifications": unread_notification_count(db, actor),
        "source": "demo" if settings.demo_auth else "idp",
    }


def _require_demo() -> None:
    if not get_settings().demo_auth:
        raise AppError(403, "DEMO_MODE_DISABLED", "演示模式未启用，不能列出或切换演示身份")


def demo_users(db: Session, actor: UserContext) -> dict:
    """仅演示认证模式可用：列出当前租户内可切换的启用演示用户。"""
    _require_demo()
    users = db.scalars(
        select(User)
        .where(
            User.tenant_id == actor.tenant_id,
            User.active.is_(True),
            User.is_demo.is_(True),
        )
        .order_by(User.created_at.asc(), User.id.asc())
    ).all()
    return {
        "users": [
            {
                "id": user.id,
                "name": user.name,
                "role": user.role,
                "role_label": role_label(user.role),
                "title": user.title or "",
            }
            for user in users
        ]
    }


def switch_demo_user(db: Session, actor: UserContext, user_id: str) -> dict:
    """演示身份切换：仅演示模式、仅同租户启用演示用户；记录审计。"""
    _require_demo()
    if not isinstance(user_id, str) or not user_id.strip():
        raise AppError(422, "VALIDATION_ERROR", "user_id 不能为空", "缺少目标演示用户", errors=[{"field": "user_id", "reason": "required"}])
    target = db.get(User, user_id.strip())
    # 不泄露其他租户/非演示用户是否存在
    if (
        target is None
        or target.tenant_id != actor.tenant_id
        or not target.active
        or not target.is_demo
    ):
        raise AppError(404, "DEMO_USER_NOT_FOUND", "演示用户不存在或不可切换", "目标必须是同租户内启用的演示用户")
    write_audit(
        db,
        actor=actor,
        action="demo.identity.switch",
        object_type="user",
        object_id=target.id,
        result="success",
        summary=f"演示身份切换：{actor.name}（{actor.role}）→ {target.name}（{target.role}）",
        detail={
            "target_user_id": target.id,
            "target_name": target.name,
            "target_role": target.role,
            "previous_user_id": actor.id,
            "previous_role": actor.role,
        },
    )
    db.commit()
    return {
        "user": _user_public(target),
        "permissions": permissions_list(target.role),
        "nav": nav_list(target.role),
    }


# ================================================================ 首页
KPI_KEYS = [
    "customers_total",
    "customers_new_this_month",
    "followups_pending",
    "active_requirements",
    "awaiting_my_confirmation",
    "delivered_this_month_schemes",
    "generating_tasks",
    "published_products",
    "pending_products",
    "expiring_certifications_90d",
    "valid_property_values",
    "pending_property_reviews",
    "data_completeness_pct",
    "scheduled_jobs_total",
    "scheduled_jobs_warning",
]


def _count(db: Session, model, conditions: list) -> int:
    total = db.scalar(select(func.count()).select_from(model).where(*conditions))
    return int(total or 0)


def _kpi_meta(actor: UserContext) -> dict:
    sn = scope_note(actor)
    awaiting_scope = f"{awaiting_confirmation_definition(actor.role)}；{sn}"

    def meta(label: str, definition: str, time_window: str, note: str | None = None) -> dict:
        return {
            "label": label,
            "definition": definition,
            "time_window": time_window,
            "scope_note": note if note is not None else sn,
        }

    return {
        "customers_total": meta(
            "客户总数",
            "状态为 active 或 draft、merged_into_id 为空（未合并）的客户数；销售仅统计 owner_id 为本人（或本人团队）的客户。",
            "当前时刻（实时快照）",
        ),
        "customers_new_this_month": meta(
            "本月新增客户",
            "上述有效客户中 created_at 落在本月（UTC 自然月）内的数量；销售仅统计本人客户。",
            "本月（UTC 自然月）",
        ),
        "followups_pending": meta(
            "待处理跟进",
            "FollowUp.status == 'pending' 的跟进记录数；销售仅统计本人客户下的跟进。",
            "当前时刻（实时快照）",
        ),
        "active_requirements": meta(
            "进行中需求",
            "状态不属于 delivered / archived / cancelled 的需求数；销售仅统计本人负责客户的需求。",
            "当前时刻（实时快照）",
        ),
        "awaiting_my_confirmation": meta(
            "待我确认",
            awaiting_confirmation_definition(actor.role) + "。",
            "当前时刻（实时快照）",
            awaiting_scope,
        ),
        "delivered_this_month_schemes": meta(
            "本月已交付方案",
            "sealed_at 落在本月（UTC 自然月）内的方案版本数；销售仅统计本人负责客户需求下的方案。",
            "本月（UTC 自然月，按 sealed_at）",
        ),
        "generating_tasks": meta(
            "生成中任务",
            "状态属于 matching / optimizing / researching / verifying 的需求数；销售仅统计本人客户需求。",
            "当前时刻（实时快照）",
        ),
        "published_products": meta(
            "已发布产品",
            "Product.status == 'published' 的产品数（租户级主数据，不按销售归属过滤）。",
            "当前时刻（实时快照）",
        ),
        "pending_products": meta(
            "待审核产品",
            "Product.status 为 pending_review 或 draft 的产品数（租户级主数据）。",
            "当前时刻（实时快照）",
        ),
        "expiring_certifications_90d": meta(
            "90 天内到期认证",
            "已发布产品中 valid_to 落在 [今天, 今天+90 天]（UTC 日期，含边界）内的产品数。",
            "今天起 90 天内（UTC 日期）",
        ),
        "valid_property_values": meta(
            "有效物性值",
            "status == 'published' 且 valid_until 为空或 >= 今天（UTC 日期）的物性值数。",
            "当前时刻（有效期内）",
        ),
        "pending_property_reviews": meta(
            "待审核物性",
            "status == 'pending_review' 的物性值数。",
            "当前时刻（实时快照）",
        ),
        "data_completeness_pct": meta(
            "数据完整度",
            "已发布产品中，拥有至少 3 条已发布物性值（不校验有效期）的产品占比，四舍五入保留 1 位小数；无已发布产品时为 0.0。",
            "当前时刻（实时快照）",
        ),
        "scheduled_jobs_total": meta(
            "定时任务总数",
            "本租户 ScheduledJob 总数（含停用任务）。",
            "当前时刻（实时快照）",
        ),
        "scheduled_jobs_warning": meta(
            "定时任务告警",
            "本租户 ScheduledJob 中 last_status 为 failed / warning / timeout 的任务数（含停用任务）。",
            "当前时刻（最近一次运行状态）",
        ),
    }


def _dashboard_task_item(run: TaskRun, job_names: dict[str, str]) -> dict:
    status = normalize_task_status(run.status) or run.status
    return {
        "id": run.id,
        "kind": "task",
        "job_code": run.job_code,
        "job_name": job_names.get(run.job_code, run.job_code),
        "status": status,
        "status_label": TASK_STATUS_LABELS.get(status, status),
        "started_at": iso(run.started_at),
        "finished_at": iso(run.finished_at),
        "duration_ms": run.duration_ms,
        "summary": run.summary or "",
        "attempt": run.attempt,
        "trigger": normalize_task_trigger(run.trigger),
        "created_at": iso(run.created_at),
    }


def _dashboard_import_item(job: ImportJob) -> dict:
    if job.started_at and job.finished_at:
        duration_ms = max(0, int((job.finished_at - job.started_at).total_seconds() * 1000))
    else:
        duration_ms = None
    if job.error_message:
        summary = safe_text(job.error_message, 300)
    elif job.row_count:
        summary = f"已处理 {job.processed_rows}/{job.row_count} 行"
    else:
        summary = safe_text(job.original_name or "导入任务", 300)
    return {
        "id": job.id,
        "kind": "import",
        "job_code": f"import-{job.kind}",
        "job_name": f"导入任务 · {IMPORT_KINDS.get(job.kind, job.kind)}",
        "status": job.status,
        "status_label": IMPORT_STATUS_LABELS.get(job.status, job.status),
        "started_at": iso(job.started_at),
        "finished_at": iso(job.finished_at),
        "duration_ms": duration_ms,
        "summary": summary,
        "attempt": 1,
        "trigger": "import",
        "created_at": iso(job.created_at),
    }


def dashboard_payload(db: Session, actor: UserContext) -> dict:
    """首页只读聚合：15 项 KPI + 最近 5 个需求 + 最新 8 条任务日志。"""
    now = utcnow()
    month_start, month_end = month_bounds_utc(now)
    today = now.date()
    horizon = today + timedelta(days=90)
    tenant_id = actor.tenant_id
    is_sales = actor.role == ROLE_SALES

    # 客户 / 跟进（销售仅本人客户）
    customer_conds = [
        Customer.tenant_id == tenant_id,
        Customer.status.in_(["active", "draft"]),
        Customer.merged_into_id.is_(None),
    ]
    if is_sales:
        customer_conds.append(Customer.owner_id == actor.id)
    customers_total = _count(db, Customer, customer_conds)
    customers_new = _count(
        db, Customer,
        customer_conds + [Customer.created_at >= month_start, Customer.created_at < month_end],
    )
    followup_conds = [FollowUp.tenant_id == tenant_id, FollowUp.status == "pending"]
    if is_sales:
        followup_conds.append(FollowUp.customer_id.in_(customer_scope_ids(actor)))
    followups_pending = _count(db, FollowUp, followup_conds)

    # 需求（继承客户归属）
    req_base = [Requirement.tenant_id == tenant_id, Requirement.id.in_(requirement_scope_ids(actor))]
    active_requirements = _count(
        db, Requirement,
        req_base + [Requirement.status.notin_([REQ_DELIVERED, REQ_ARCHIVED, REQ_CANCELLED])],
    )
    generating_tasks = _count(
        db, Requirement,
        req_base + [Requirement.status.in_([REQ_MATCHING, REQ_OPTIMIZING, REQ_RESEARCHING, REQ_VERIFYING])],
    )
    awaiting = awaiting_confirmation_count(db, actor)
    delivered_this_month = _count(
        db, Scheme,
        [
            Scheme.tenant_id == tenant_id,
            Scheme.requirement_id.in_(requirement_scope_ids(actor)),
            Scheme.sealed_at.is_not(None),
            Scheme.sealed_at >= month_start,
            Scheme.sealed_at < month_end,
        ],
    )

    # 主数据（租户级）
    published_products = _count(
        db, Product, [Product.tenant_id == tenant_id, Product.status == "published"]
    )
    pending_products = _count(
        db, Product,
        [Product.tenant_id == tenant_id, Product.status.in_(["pending_review", "draft"])],
    )
    expiring = _count(
        db, Product,
        [
            Product.tenant_id == tenant_id,
            Product.status == "published",
            Product.valid_to.is_not(None),
            Product.valid_to >= today,
            Product.valid_to <= horizon,
        ],
    )
    valid_property_values = _count(
        db, PropertyValue,
        [
            PropertyValue.tenant_id == tenant_id,
            PropertyValue.status == "published",
            (PropertyValue.valid_until.is_(None)) | (PropertyValue.valid_until >= today),
        ],
    )
    pending_property_reviews = _count(
        db, PropertyValue,
        [PropertyValue.tenant_id == tenant_id, PropertyValue.status == "pending_review"],
    )
    if published_products:
        complete_subq = (
            select(PropertyValue.product_id)
            .where(PropertyValue.tenant_id == tenant_id, PropertyValue.status == "published")
            .group_by(PropertyValue.product_id)
            .having(func.count(PropertyValue.id) >= 3)
            .subquery()
        )
        complete_products = _count(
            db, Product,
            [
                Product.tenant_id == tenant_id,
                Product.status == "published",
                Product.id.in_(select(complete_subq.c.product_id)),
            ],
        )
        completeness_pct = round(complete_products * 100.0 / published_products, 1)
    else:
        completeness_pct = 0.0

    # 定时任务
    jobs_total = _count(db, ScheduledJob, [ScheduledJob.tenant_id == tenant_id])
    jobs_warning = _count(
        db, ScheduledJob,
        [ScheduledJob.tenant_id == tenant_id, ScheduledJob.last_status.in_(["failed", "error", "warning", "timeout"])],
    )

    kpis = {
        "customers_total": customers_total,
        "customers_new_this_month": customers_new,
        "followups_pending": followups_pending,
        "active_requirements": active_requirements,
        "awaiting_my_confirmation": awaiting,
        "delivered_this_month_schemes": delivered_this_month,
        "generating_tasks": generating_tasks,
        "published_products": published_products,
        "pending_products": pending_products,
        "expiring_certifications_90d": expiring,
        "valid_property_values": valid_property_values,
        "pending_property_reviews": pending_property_reviews,
        "data_completeness_pct": completeness_pct,
        "scheduled_jobs_total": jobs_total,
        "scheduled_jobs_warning": jobs_warning,
    }

    # 最近 5 个需求（按 updated_at 倒序，遵循数据范围）
    req_stmt = (
        select(Requirement, Customer.name)
        .join(Customer, Customer.id == Requirement.customer_id)
        .where(
            Requirement.tenant_id == tenant_id,
            Customer.tenant_id == tenant_id,
        )
    )
    if is_sales:
        req_stmt = req_stmt.where(Customer.owner_id == actor.id)
    req_rows = db.execute(
        req_stmt.order_by(Requirement.updated_at.desc(), Requirement.id.desc()).limit(5)
    ).all()
    req_ids = [req.id for req, _ in req_rows]
    scheme_versions: dict[str, int] = {}
    baseline_versions: dict[str, int] = {}
    if req_ids:
        scheme_versions = {
            rid: int(version or 0)
            for rid, version in db.execute(
                select(Scheme.requirement_id, func.max(Scheme.version_no))
                .where(Scheme.tenant_id == tenant_id, Scheme.requirement_id.in_(req_ids))
                .group_by(Scheme.requirement_id)
            ).all()
        }
        baseline_versions = {
            rid: int(version or 0)
            for rid, version in db.execute(
                select(RequirementBaseline.requirement_id, func.max(RequirementBaseline.version_no))
                .where(RequirementBaseline.tenant_id == tenant_id, RequirementBaseline.requirement_id.in_(req_ids))
                .group_by(RequirementBaseline.requirement_id)
            ).all()
        }
    recent_requirements = []
    for req, customer_name in req_rows:
        current_version = scheme_versions.get(req.id) or baseline_versions.get(req.id) or 0
        recent_requirements.append(
            {
                "id": req.id,
                "code": req.code,
                "title": req.title,
                "customer_name": customer_name or "",
                "status": req.status,
                "status_label": REQUIREMENT_STATUS_LABELS.get(req.status, req.status),
                "route_code": req.route_code,
                "progress": int(req.progress or 0),
                "current_version": int(current_version),
                "updated_at": iso(req.updated_at),
                "latest_scheme_id": req.latest_scheme_id or req.active_scheme_id,
                "is_demo": bool(req.is_demo),
            }
        )

    # 最新 8 条任务日志：task_runs + import_jobs 合并排序
    job_names = {
        code: name
        for code, name in db.execute(
            select(ScheduledJob.code, ScheduledJob.name).where(ScheduledJob.tenant_id == tenant_id)
        ).all()
    }
    task_runs = db.scalars(
        select(TaskRun)
        .where(TaskRun.tenant_id == tenant_id)
        .order_by(TaskRun.created_at.desc(), TaskRun.id.desc())
        .limit(8)
    ).all()
    import_jobs = db.scalars(
        select(ImportJob)
        .where(ImportJob.tenant_id == tenant_id)
        .order_by(ImportJob.created_at.desc(), ImportJob.id.desc())
        .limit(8)
    ).all()
    merged: list[tuple[datetime, dict]] = []
    for run in task_runs:
        merged.append((run.created_at, _dashboard_task_item(run, job_names)))
    for job in import_jobs:
        merged.append((job.created_at, _dashboard_import_item(job)))
    merged.sort(key=lambda pair: pair[0], reverse=True)
    latest_tasks = [item for _, item in merged[:8]]

    return {
        "kpis": kpis,
        "kpi_meta": _kpi_meta(actor),
        "recent_requirements": recent_requirements,
        "latest_tasks": latest_tasks,
        # 前端兼容别名：最近任务日志（与 latest_tasks 同源同序）
        "recent_tasks": latest_tasks,
        "task_logs": latest_tasks,
        "generated_at": iso(now),
        "scope": base_scope(actor),
        "demo_mode": bool(get_settings().demo_mode),
        "app_version": APP_VERSION,
    }


# ================================================================ 用户与角色
def _roles_payload() -> list[dict]:
    return [
        {"id": role, "label": role_label(role), "permissions": permissions_list(role)}
        for role in ALL_ROLES
    ]


def _user_item(user: User) -> dict:
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "role": user.role,
        "role_label": role_label(user.role),
        "title": user.title or "",
        "active": bool(user.active),
        "is_demo": bool(user.is_demo),
        "created_at": iso(user.created_at),
    }


def list_users(db: Session, actor: UserContext) -> dict:
    users = db.scalars(
        select(User)
        .where(User.tenant_id == actor.tenant_id)
        .order_by(User.created_at.asc(), User.id.asc())
    ).all()
    return {"items": [_user_item(user) for user in users], "roles": _roles_payload()}


def list_roles() -> dict:
    return {"items": _roles_payload()}


def _active_admin_count(db: Session, tenant_id: str, exclude_user_id: str | None = None) -> int:
    conditions = [
        User.tenant_id == tenant_id,
        User.role == ROLE_ADMIN,
        User.active.is_(True),
    ]
    if exclude_user_id:
        conditions.append(User.id != exclude_user_id)
    total = db.scalar(select(func.count()).select_from(User).where(*conditions))
    return int(total or 0)


def _clean_name(value: Any, field: str = "name") -> str:
    if not isinstance(value, str) or not value.strip():
        raise AppError(422, "VALIDATION_ERROR", "请求参数校验失败", f"{field} 不能为空", errors=[{"field": field, "reason": "required"}])
    text = value.strip()
    if len(text) > 120:
        raise AppError(422, "VALIDATION_ERROR", "请求参数校验失败", f"{field} 过长", errors=[{"field": field, "reason": "too_long"}])
    return text


def _clean_title(value: Any) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise AppError(422, "VALIDATION_ERROR", "请求参数校验失败", "title 必须为字符串", errors=[{"field": "title", "reason": "expected_string"}])
    text = value.strip()
    if len(text) > 120:
        raise AppError(422, "VALIDATION_ERROR", "请求参数校验失败", "title 过长", errors=[{"field": "title", "reason": "too_long"}])
    return text


def _clean_role(value: Any) -> str:
    if not isinstance(value, str) or value not in ALL_ROLES:
        raise AppError(
            422, "VALIDATION_ERROR", "角色无效",
            f"role 必须为以下之一：{', '.join(ALL_ROLES)}",
            errors=[{"field": "role", "reason": "invalid_role"}],
        )
    return value


def create_user(db: Session, actor: UserContext, data: dict) -> dict:
    if not isinstance(data, dict):
        raise AppError(422, "VALIDATION_ERROR", "请求参数校验失败", "请求体必须为对象")
    name = _clean_name(data.get("name"))
    title = _clean_title(data.get("title"))
    role = _clean_role(data.get("role"))
    raw_email = data.get("email")
    if not isinstance(raw_email, str) or not validate_email(raw_email):
        raise AppError(422, "VALIDATION_ERROR", "邮箱格式无效", "email 必须为合法邮箱地址", errors=[{"field": "email", "reason": "invalid_email"}])
    email = raw_email.strip().lower()
    if len(email) > 200:
        raise AppError(422, "VALIDATION_ERROR", "邮箱过长", "email 过长", errors=[{"field": "email", "reason": "too_long"}])
    existing = db.scalar(
        select(User).where(User.tenant_id == actor.tenant_id, func.lower(User.email) == email)
    )
    if existing is not None:
        raise conflict(
            "EMAIL_EXISTS", "该邮箱在租户内已存在", "同一租户内邮箱必须唯一",
            errors=[{"field": "email", "reason": "duplicate", "existing_user_id": existing.id}],
        )
    user = User(
        id=str(uuid.uuid4()),
        tenant_id=actor.tenant_id,
        name=name,
        email=email,
        role=role,
        title=title,
        active=True,
        is_demo=False,
    )
    db.add(user)
    try:
        db.flush()
        write_audit(
            db,
            actor=actor,
            action="user.create",
            object_type="user",
            object_id=user.id,
            object_version=1,
            summary=f"创建用户：{user.name}（{role_label(role)}，{email}）",
            detail={"name": user.name, "email": user.email, "role": user.role, "title": user.title, "active": True, "is_demo": False},
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(user)
    return _user_item(user)


def update_user(db: Session, actor: UserContext, user_id: str, changes: dict) -> dict:
    if not isinstance(changes, dict):
        raise AppError(422, "VALIDATION_ERROR", "请求参数校验失败", "请求体必须为对象")
    user = db.scalar(select(User).where(User.id == user_id, User.tenant_id == actor.tenant_id))
    if user is None:
        raise not_found("用户", user_id)
    allowed = {"name", "title", "role", "active"}
    for key in changes:
        if key not in allowed:
            raise AppError(422, "VALIDATION_ERROR", "请求参数校验失败", f"字段 {key} 不可修改", errors=[{"field": key, "reason": "not_editable"}])
    new_name = _clean_name(changes["name"]) if "name" in changes else user.name
    new_title = _clean_title(changes["title"]) if "title" in changes else (user.title or "")
    new_role = _clean_role(changes["role"]) if "role" in changes else user.role
    if "active" in changes and not isinstance(changes["active"], bool):
        raise AppError(422, "VALIDATION_ERROR", "请求参数校验失败", "active 必须为布尔值", errors=[{"field": "active", "reason": "expected_boolean"}])
    new_active = bool(changes["active"]) if "active" in changes else bool(user.active)

    # 最后一名启用管理员保护：不可停用或降级。
    removing_admin = user.role == ROLE_ADMIN and user.active and (
        new_role != ROLE_ADMIN or not new_active
    )
    if removing_admin and _active_admin_count(db, actor.tenant_id, exclude_user_id=user.id) == 0:
        raise conflict(
            "LAST_ADMIN_PROTECTED",
            "系统至少需要保留一名启用的管理员，不能停用或降级最后一名管理员",
            "请先创建或启用另一名管理员后再执行该操作",
            errors=[{"field": "role" if new_role != ROLE_ADMIN else "active", "reason": "last_admin_protected"}],
        )

    before = {
        "name": user.name, "title": user.title or "", "role": user.role, "active": bool(user.active),
    }
    user.name = new_name
    user.title = new_title
    user.role = new_role
    user.active = new_active
    try:
        write_audit(
            db,
            actor=actor,
            action="user.update",
            object_type="user",
            object_id=user.id,
            object_version=1,
            summary=f"更新用户：{user.name}（{role_label(user.role)}，{'启用' if user.active else '停用'}）",
            detail={
                "before": before,
                "after": {"name": user.name, "title": user.title, "role": user.role, "active": bool(user.active)},
                "is_demo": bool(user.is_demo),
            },
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(user)
    return _user_item(user)


# ================================================================ 审计
def _audit_parse_bound(value: Any, field: str, is_end: bool) -> tuple[datetime | None, bool]:
    """返回 (时间边界, 是否闭区间)。日期字符串的结束边界按次日 0 点开区间处理。"""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None, True
    raw = str(value).strip()
    try:
        if len(raw) == 10:
            d = date.fromisoformat(raw)
            dt = datetime(d.year, d.month, d.day, tzinfo=timezone.utc)
            if is_end:
                return dt + timedelta(days=1), False
            return dt, True
        dt = parse_iso_datetime(raw, field)
        return dt, True
    except Exception:
        raise AppError(
            422, "VALIDATION_ERROR", f"{field} 时间格式无效",
            f"{field} 需为 ISO 日期（YYYY-MM-DD）或 ISO 时间",
            errors=[{"field": field, "reason": "invalid_datetime"}],
        )


def _audit_conditions(actor: UserContext, filters: dict) -> list:
    conds: list[Any] = [AuditEvent.tenant_id == actor.tenant_id]
    if filters.get("action"):
        conds.append(AuditEvent.action == str(filters["action"]))
    if filters.get("object_type"):
        conds.append(AuditEvent.object_type == str(filters["object_type"]))
    if filters.get("object_id"):
        conds.append(AuditEvent.object_id == str(filters["object_id"]))
    if filters.get("actor_id"):
        conds.append(AuditEvent.actor_id == str(filters["actor_id"]))
    if filters.get("result"):
        conds.append(AuditEvent.result == str(filters["result"]))
    if filters.get("trace_id"):
        conds.append(AuditEvent.trace_id == str(filters["trace_id"]))
    date_from, from_inclusive = _audit_parse_bound(filters.get("date_from"), "date_from", False)
    date_to, to_inclusive = _audit_parse_bound(filters.get("date_to"), "date_to", True)
    if date_from is not None:
        conds.append(AuditEvent.created_at >= date_from if from_inclusive else AuditEvent.created_at > date_from)
    if date_to is not None:
        conds.append(AuditEvent.created_at <= date_to if to_inclusive else AuditEvent.created_at < date_to)
    if date_from is not None and date_to is not None and date_from > date_to:
        raise AppError(422, "VALIDATION_ERROR", "时间范围无效", "date_from 不能晚于 date_to", errors=[{"field": "date_from", "reason": "range_invalid"}])
    return conds


def _audit_actor_names(db: Session, actor_ids: set[str]) -> dict[str, str]:
    ids = {i for i in actor_ids if i}
    if not ids:
        return {}
    rows = db.execute(select(User.id, User.name).where(User.id.in_(ids))).all()
    return {uid: name for uid, name in rows}


def _audit_item(event: AuditEvent, names: dict[str, str]) -> dict:
    if event.actor_id:
        actor_name = names.get(event.actor_id) or event.actor_id
    else:
        actor_name = "系统"
    return {
        "id": event.id,
        "actor_id": event.actor_id,
        "actor_name": actor_name,
        "actor_role": event.actor_role,
        "action": event.action,
        "object_type": event.object_type,
        "object_id": event.object_id,
        "object_version": event.object_version,
        "result": event.result,
        "summary": event.summary or "",
        "detail": redact_secrets(event.detail_json or {}),
        "trace_id": event.trace_id or "",
        "created_at": iso(event.created_at),
    }


def _audit_query_rows(db: Session, actor: UserContext, filters: dict) -> tuple[list[dict], int]:
    conds = _audit_conditions(actor, filters)
    page = max(1, int(filters.get("page") or 1))
    page_size = max(1, min(100, int(filters.get("page_size") or 20)))
    total = db.scalar(select(func.count()).select_from(AuditEvent).where(*conds)) or 0
    events = db.scalars(
        select(AuditEvent)
        .where(*conds)
        .order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    names = _audit_actor_names(db, {event.actor_id for event in events if event.actor_id})
    return [_audit_item(event, names) for event in events], int(total)


def query_audit(db: Session, actor: UserContext, filters: dict | None = None) -> dict:
    """审计查询：追加式只读；详情输出前再次脱敏；查询动作本身写入 audit.query。

    先计算返回页，再写入 audit.query，因此本次查询不会出现在自己的结果里。
    """
    filters = dict(filters or {})
    items, total = _audit_query_rows(db, actor, filters)
    page = max(1, int(filters.get("page") or 1))
    page_size = max(1, min(100, int(filters.get("page_size") or 20)))
    write_audit(
        db,
        actor=actor,
        action="audit.query",
        object_type="audit",
        result="success",
        summary=f"查询审计日志：返回 {len(items)} 条（匹配 {int(total)} 条）",
        detail={
            "filters": _audit_query_log_filters(filters),
            "count": len(items),
            "total": int(total),
            "page": page,
            "page_size": page_size,
        },
    )
    db.commit()
    return {"items": items, "total": total, "page": page, "page_size": page_size}


AUDIT_QUERY_FILTER_KEYS = (
    "action", "object_type", "object_id", "actor_id", "result", "trace_id", "date_from", "date_to",
)


def _audit_filter_value_for_log(value: Any) -> str:
    """审计查询过滤值脱敏：密钥样式字节、URL 凭据、Bearer/查询参数令牌均不落日志。"""
    text = safe_text(str(value), 160)
    text = re.sub(r"(?i)\bsk-[A-Za-z0-9_\-]{8,}", "sk-***", text)
    text = re.sub(r"(?i)\b(api[_-]?key|token|secret|password)\s*[:=：]\s*\S+", r"\1=***", text)
    return text


def _audit_query_log_filters(filters: dict) -> dict:
    """只记录白名单过滤字段，且值经脱敏/截断；不落未知字段与分页参数。"""
    logged: dict[str, str] = {}
    for key in AUDIT_QUERY_FILTER_KEYS:
        value = filters.get(key)
        if value in (None, ""):
            continue
        logged[key] = _audit_filter_value_for_log(value)
    return logged


AUDIT_EXPORT_LIMIT = 5000
AUDIT_CSV_COLUMNS = [
    "id", "created_at", "actor_id", "actor_name", "actor_role", "action", "object_type",
    "object_id", "object_version", "result", "summary", "detail", "trace_id",
    "exported_by", "exported_at",
]


def export_audit(db: Session, actor: UserContext, filters: dict | None = None) -> dict:
    """导出审计 CSV（BOM、最多 5000 条）；导出动作本身写入审计后再返回内容。"""
    filters = dict(filters or {})
    filters.pop("page", None)
    filters.pop("page_size", None)
    conds = _audit_conditions(actor, filters)
    total = db.scalar(select(func.count()).select_from(AuditEvent).where(*conds)) or 0
    events = db.scalars(
        select(AuditEvent)
        .where(*conds)
        .order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
        .limit(AUDIT_EXPORT_LIMIT)
    ).all()
    names = _audit_actor_names(db, {event.actor_id for event in events if event.actor_id})
    exported_at = utcnow()
    exported_by = f"{actor.name}（{actor.id}）"
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(AUDIT_CSV_COLUMNS)
    for event in events:
        item = _audit_item(event, names)
        writer.writerow(
            [
                item["id"],
                item["created_at"] or "",
                item["actor_id"] or "",
                item["actor_name"],
                item["actor_role"] or "",
                item["action"],
                item["object_type"],
                item["object_id"] or "",
                item["object_version"] or "",
                item["result"],
                item["summary"],
                json.dumps(item["detail"], ensure_ascii=False, default=str),
                item["trace_id"],
                exported_by,
                iso(exported_at),
            ]
        )
    content = "\ufeff" + buffer.getvalue()
    filename = f"audit-{exported_at.strftime('%Y%m%d-%H%M%S')}.csv"
    try:
        write_audit(
            db,
            actor=actor,
            action="audit.export",
            object_type="audit",
            result="success",
            summary=f"导出审计日志 {len(events)} 条（匹配 {int(total)} 条，上限 {AUDIT_EXPORT_LIMIT}）",
            detail=redact_secrets(
                {
                    "filters": {k: v for k, v in filters.items() if v not in (None, "")},
                    "count": len(events),
                    "total_matched": int(total),
                    "truncated": int(total) > AUDIT_EXPORT_LIMIT,
                    "filename": filename,
                    "exported_by": actor.id,
                }
            ),
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {
        "filename": filename,
        "content": content,
        "count": len(events),
        "total": int(total),
        "truncated": int(total) > AUDIT_EXPORT_LIMIT,
    }


# ================================================================ 通知
def list_notifications(db: Session, actor: UserContext) -> dict:
    rows = db.scalars(
        select(Notification)
        .where(
            Notification.tenant_id == actor.tenant_id,
            (Notification.user_id == actor.id) | (Notification.user_id.is_(None)),
        )
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .limit(50)
    ).all()
    total = db.scalar(
        select(func.count())
        .select_from(Notification)
        .where(
            Notification.tenant_id == actor.tenant_id,
            (Notification.user_id == actor.id) | (Notification.user_id.is_(None)),
        )
    ) or 0
    return {
        "items": [notification_item(row) for row in rows],
        "total": int(total),
        "unread": unread_notification_count(db, actor),
    }


def mark_notification_read(db: Session, actor: UserContext, notification_id: str) -> dict:
    row = db.scalar(
        select(Notification).where(Notification.id == notification_id, Notification.tenant_id == actor.tenant_id)
    )
    if row is None:
        raise not_found("通知", notification_id)
    if not (row.user_id == actor.id or row.user_id is None or actor.role == ROLE_ADMIN):
        # 他人的定向通知视为不存在，避免泄露
        raise not_found("通知", notification_id)
    changed = False
    if row.read_at is None:
        row.read_at = utcnow()
        changed = True
    if changed:
        write_audit(
            db,
            actor=actor,
            action="notification.read",
            object_type="notification",
            object_id=row.id,
            summary="标记通知已读",
            detail={"category": row.category},
        )
        db.commit()
    db.refresh(row)
    return notification_item(row)


def mark_all_notifications_read(db: Session, actor: UserContext) -> dict:
    rows = db.scalars(
        select(Notification).where(
            Notification.tenant_id == actor.tenant_id,
            Notification.read_at.is_(None),
            (Notification.user_id == actor.id) | (Notification.user_id.is_(None)),
        )
    ).all()
    now = utcnow()
    for row in rows:
        row.read_at = now
    if rows:
        write_audit(
            db,
            actor=actor,
            action="notification.read_all",
            object_type="notification",
            object_id=None,
            summary=f"全部标记已读：{len(rows)} 条通知",
            detail={"updated": len(rows)},
        )
        db.commit()
    return {"updated": len(rows), "unread": 0}


# ================================================================ 记忆
_MEMORY_SECRET_PATTERNS = [
    r"(?i)api[_-]?key\s*[:=：]",
    r"(?i)\bsecret\s*[:=：]",
    r"(?i)\bpassword\s*[:=：]",
    r"(?i)\btoken\s*[:=：]",
    r"(?i)\bsk-[A-Za-z0-9_\-]{12,}",
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    r"(?i)\bbearer\s+[A-Za-z0-9._\-]{10,}",
]


def _memory_sensitive(text: str) -> bool:
    """拒绝完整配方比例、报告全文与密钥等敏感内容进入长期记忆。"""
    for pattern in _MEMORY_SECRET_PATTERNS:
        if re.search(pattern, text):
            return True
    # 完整配方/配比：同时出现配方语境与 >=2 个百分比，或 >=3 个百分比与组分语境
    pct_count = len(re.findall(r"\d+(?:\.\d+)?\s*%", text))
    formula_context = any(word in text for word in ("配方", "配比", "组分", "质量分数", "wt%", "份数"))
    if formula_context and pct_count >= 2:
        return True
    if pct_count >= 3 and any(word in text for word in ("PA", "PC", "PBT", "PP", "ABS", "GF", "阻燃", "填充", "基体")):
        return True
    if len(text) > 2000:
        return True
    return False


def _memory_item(entry: MemoryEntry) -> dict:
    return {
        "id": entry.id,
        "scope": entry.scope,
        "scope_id": entry.scope_id or "",
        "user_id": entry.user_id,
        "key": entry.key,
        "summary": entry.summary,
        "source_ref": entry.source_ref or "",
        "permission": entry.permission,
        "status": entry.status,
        "confirmed_by": entry.confirmed_by,
        "confirmed_at": iso(entry.confirmed_at),
        "expires_at": iso(entry.expires_at),
        "superseded_by": entry.superseded_by,
        "created_at": iso(entry.created_at),
        "updated_at": iso(entry.updated_at),
    }


def _memory_visible(entry: MemoryEntry, actor: UserContext) -> bool:
    if actor.role == ROLE_ADMIN:
        return True
    if entry.scope == "user":
        return entry.user_id == actor.id
    if entry.permission in ("private", "user"):
        return entry.user_id == actor.id
    return True


def _memory_modifiable(entry: MemoryEntry, actor: UserContext) -> bool:
    if actor.role == ROLE_ADMIN:
        return True
    if entry.user_id == actor.id:
        return True
    if entry.scope != "user" and entry.permission not in ("private", "user"):
        return True
    return False


def _get_memory(db: Session, actor: UserContext, memory_id: str) -> MemoryEntry:
    entry = db.scalar(
        select(MemoryEntry).where(MemoryEntry.tenant_id == actor.tenant_id, MemoryEntry.id == memory_id)
    )
    if entry is None:
        raise not_found("记忆", memory_id)
    return entry


def _memory_visible_or_404(entry: MemoryEntry, actor: UserContext) -> None:
    if not _memory_visible(entry, actor):
        raise not_found("记忆", entry.id)


def _memory_text(value: Any, field: str, *, max_len: int, allow_empty: bool = False) -> str:
    if not isinstance(value, str):
        raise AppError(422, "VALIDATION_ERROR", "请求参数校验失败", f"{field} 必须为字符串", errors=[{"field": field, "reason": "expected_string"}])
    text = value.strip()
    if not text and not allow_empty:
        raise AppError(422, "VALIDATION_ERROR", "请求参数校验失败", f"{field} 不能为空", errors=[{"field": field, "reason": "required"}])
    if len(text) > max_len:
        raise AppError(422, "VALIDATION_ERROR", "请求参数校验失败", f"{field} 过长", errors=[{"field": field, "reason": "too_long"}])
    return text


def _memory_parse_expiry(value: Any) -> datetime | None:
    try:
        return parse_iso_datetime(value, "expires_at")
    except Exception:
        raise AppError(422, "VALIDATION_ERROR", "expires_at 格式无效", "expires_at 需为 ISO 时间", errors=[{"field": "expires_at", "reason": "invalid_datetime"}])


def _memory_summary_text(value: Any) -> str:
    """记忆正文校验：非空；完整配方/报告全文/密钥按 MEMORY_CONTENT_REJECTED 拒绝。"""
    if not isinstance(value, str):
        raise AppError(422, "VALIDATION_ERROR", "请求参数校验失败", "summary 必须为字符串", errors=[{"field": "summary", "reason": "expected_string"}])
    text = value.strip()
    if not text:
        raise AppError(422, "VALIDATION_ERROR", "请求参数校验失败", "summary 不能为空", errors=[{"field": "summary", "reason": "required"}])
    if _memory_sensitive(text):
        raise AppError(
            422, "MEMORY_CONTENT_REJECTED",
            "记忆内容包含敏感信息，不能保存",
            "长期记忆不得包含完整配方比例、报告全文或密钥；仅可保存受控引用",
            errors=[{"field": "summary", "reason": "sensitive_content"}],
        )
    return text


def list_memories(
    db: Session,
    actor: UserContext,
    *,
    scope: str | None = None,
    scope_id: str | None = None,
    status: str | None = None,
) -> dict:
    if scope and scope not in MEMORY_SCOPES:
        raise AppError(422, "VALIDATION_ERROR", "scope 无效", f"scope 必须为：{', '.join(MEMORY_SCOPES)}", errors=[{"field": "scope", "reason": "invalid_scope"}])
    if status and status not in MEMORY_STATUSES:
        raise AppError(422, "VALIDATION_ERROR", "status 无效", f"status 必须为：{', '.join(MEMORY_STATUSES)}", errors=[{"field": "status", "reason": "invalid_status"}])
    conds: list[Any] = [MemoryEntry.tenant_id == actor.tenant_id]
    if scope:
        conds.append(MemoryEntry.scope == scope)
    if scope_id:
        conds.append(MemoryEntry.scope_id == scope_id)
    if status:
        conds.append(MemoryEntry.status == status)
    rows = db.scalars(
        select(MemoryEntry).where(*conds).order_by(MemoryEntry.updated_at.desc(), MemoryEntry.id.desc())
    ).all()
    items = [_memory_item(entry) for entry in rows if _memory_visible(entry, actor)]
    return {"items": items, "total": len(items)}


def create_memory(db: Session, actor: UserContext, data: dict) -> dict:
    if not isinstance(data, dict):
        raise AppError(422, "VALIDATION_ERROR", "请求参数校验失败", "请求体必须为对象")
    scope = data.get("scope")
    if scope not in MEMORY_SCOPES:
        raise AppError(422, "VALIDATION_ERROR", "scope 无效", f"scope 必须为：{', '.join(MEMORY_SCOPES)}", errors=[{"field": "scope", "reason": "invalid_scope"}])
    key = _memory_text(data.get("key"), "key", max_len=120)
    summary = _memory_summary_text(data.get("summary"))
    raw_scope_id = data.get("scope_id")
    if raw_scope_id is not None and not isinstance(raw_scope_id, str):
        raise AppError(422, "VALIDATION_ERROR", "scope_id 无效", "scope_id 必须为字符串", errors=[{"field": "scope_id", "reason": "expected_string"}])
    scope_id = (raw_scope_id or "").strip()
    if not scope_id:
        if scope == "user":
            scope_id = actor.id
        elif scope == "tenant":
            scope_id = actor.tenant_id
        else:
            raise AppError(422, "VALIDATION_ERROR", "scope_id 不能为空", "project / requirement 作用域必须提供 scope_id", errors=[{"field": "scope_id", "reason": "required"}])
    if len(scope_id) > 80:
        raise AppError(422, "VALIDATION_ERROR", "scope_id 过长", "scope_id 过长", errors=[{"field": "scope_id", "reason": "too_long"}])
    permission = data.get("permission")
    if permission is None or permission == "":
        permission = "private" if scope == "user" else "project"
    if permission not in MEMORY_PERMISSIONS:
        raise AppError(422, "VALIDATION_ERROR", "permission 无效", f"permission 必须为：{', '.join(MEMORY_PERMISSIONS)}", errors=[{"field": "permission", "reason": "invalid_permission"}])
    source_ref = data.get("source_ref") or ""
    if not isinstance(source_ref, str):
        raise AppError(422, "VALIDATION_ERROR", "source_ref 无效", "source_ref 必须为字符串", errors=[{"field": "source_ref", "reason": "expected_string"}])
    source_ref = source_ref.strip()
    if len(source_ref) > 300:
        raise AppError(422, "VALIDATION_ERROR", "source_ref 过长", "source_ref 过长", errors=[{"field": "source_ref", "reason": "too_long"}])
    expires_at = _memory_parse_expiry(data.get("expires_at")) if "expires_at" in data else None
    entry = MemoryEntry(
        tenant_id=actor.tenant_id,
        scope=scope,
        scope_id=scope_id,
        user_id=actor.id,
        key=key,
        summary=summary,
        source_ref=source_ref,
        permission=permission,
        status="candidate",
        expires_at=expires_at,
    )
    db.add(entry)
    try:
        db.flush()
        write_audit(
            db,
            actor=actor,
            action="memory.create",
            object_type="memory",
            object_id=entry.id,
            object_version=1,
            summary=f"创建记忆候选：{key}（{scope}）",
            detail={"scope": scope, "scope_id": scope_id, "key": key, "permission": permission, "status": "candidate"},
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(entry)
    return _memory_item(entry)


def confirm_memory(db: Session, actor: UserContext, memory_id: str) -> dict:
    entry = _get_memory(db, actor, memory_id)
    _memory_visible_or_404(entry, actor)
    if entry.status in ("superseded", "rejected"):
        raise conflict(
            "INVALID_STATE_TRANSITION",
            f"记忆当前状态为 {entry.status}，不能确认",
            "已被取代或已拒绝的记忆不可确认",
            errors=[{"field": "status", "reason": "not_confirmable", "current_status": entry.status}],
        )
    if entry.status == "confirmed":
        return _memory_item(entry)
    entry.status = "confirmed"
    entry.confirmed_by = actor.id
    entry.confirmed_at = utcnow()
    write_audit(
        db,
        actor=actor,
        action="memory.confirm",
        object_type="memory",
        object_id=entry.id,
        object_version=1,
        summary=f"确认记忆：{entry.key}（{entry.scope}）",
        detail={"scope": entry.scope, "scope_id": entry.scope_id, "key": entry.key},
    )
    db.commit()
    db.refresh(entry)
    return _memory_item(entry)


def _resolve_supersede_target(db: Session, actor: UserContext, target_id: Any) -> MemoryEntry:
    if not isinstance(target_id, str) or not target_id.strip():
        raise AppError(422, "VALIDATION_ERROR", "superseded_by 无效", "superseded_by 必须为目标记忆 id", errors=[{"field": "superseded_by", "reason": "invalid"}])
    target = db.scalar(
        select(MemoryEntry).where(MemoryEntry.tenant_id == actor.tenant_id, MemoryEntry.id == target_id.strip())
    )
    if target is None:
        raise AppError(422, "VALIDATION_ERROR", "supersede_by 目标不存在", "目标记忆不存在或不在当前租户", errors=[{"field": "supersede_by", "reason": "target_not_found"}])
    return target


def update_memory(db: Session, actor: UserContext, memory_id: str, changes: dict) -> dict:
    """更正记忆：内容变更生成新版本并取代旧条；仅有效期变更则原地更新。"""
    if not isinstance(changes, dict):
        raise AppError(422, "VALIDATION_ERROR", "请求参数校验失败", "请求体必须为对象")
    allowed = {"summary", "key", "expires_at", "supersede_by"}
    for key_name in changes:
        if key_name not in allowed:
            raise AppError(422, "VALIDATION_ERROR", "请求参数校验失败", f"字段 {key_name} 不可修改", errors=[{"field": key_name, "reason": "not_editable"}])
    entry = _get_memory(db, actor, memory_id)
    _memory_visible_or_404(entry, actor)
    if not _memory_modifiable(entry, actor):
        raise forbidden("仅记忆归属人或管理员可修改该记忆")

    new_key = entry.key
    new_summary = entry.summary
    text_changed = False
    if "key" in changes:
        new_key = _memory_text(changes["key"], "key", max_len=120)
        text_changed = text_changed or new_key != entry.key
    if "summary" in changes:
        new_summary = _memory_summary_text(changes["summary"])
        text_changed = text_changed or new_summary != entry.summary
    new_expiry = entry.expires_at
    expiry_provided = "expires_at" in changes
    if expiry_provided:
        new_expiry = _memory_parse_expiry(changes["expires_at"])

    target: MemoryEntry | None = None
    if "supersede_by" in changes and changes["supersede_by"] not in (None, ""):
        target = _resolve_supersede_target(db, actor, changes["supersede_by"])
        if target.id == entry.id:
            raise AppError(422, "VALIDATION_ERROR", "supersede_by 无效", "不能将记忆取代为自身", errors=[{"field": "supersede_by", "reason": "self_reference"}])
        entry.key = new_key
        entry.summary = new_summary
        entry.expires_at = new_expiry
        entry.superseded_by = target.id
        entry.status = "superseded"
        write_audit(
            db,
            actor=actor,
            action="memory.supersede",
            object_type="memory",
            object_id=entry.id,
            object_version=1,
            summary=f"记忆被指定条目取代：{entry.key}",
            detail={"key": entry.key, "scope": entry.scope, "scope_id": entry.scope_id, "superseded_by": target.id},
        )
        db.commit()
        db.refresh(entry)
        return _memory_item(entry)

    if text_changed:
        # 更正产生新版本：旧条保留并标记 superseded，新条为候选待确认。
        new_entry = MemoryEntry(
            tenant_id=entry.tenant_id,
            scope=entry.scope,
            scope_id=entry.scope_id,
            user_id=entry.user_id or actor.id,
            key=new_key,
            summary=new_summary,
            source_ref=entry.source_ref or "",
            permission=entry.permission,
            status="candidate",
            expires_at=new_expiry,
            superseded_by=None,
        )
        db.add(new_entry)
        db.flush()
        old_id = entry.id
        entry.superseded_by = new_entry.id
        entry.status = "superseded"
        write_audit(
            db,
            actor=actor,
            action="memory.supersede",
            object_type="memory",
            object_id=old_id,
            object_version=1,
            summary=f"记忆更正生成新版本：{new_key}",
            detail={
                "key": new_key,
                "scope": entry.scope,
                "scope_id": entry.scope_id,
                "old_id": old_id,
                "new_id": new_entry.id,
            },
        )
        db.commit()
        db.refresh(new_entry)
        item = _memory_item(new_entry)
        item["superseded_from"] = old_id
        return item

    # 仅有效期等元数据变更：原地更新，不产生新版本。
    entry.expires_at = new_expiry
    write_audit(
        db,
        actor=actor,
        action="memory.update",
        object_type="memory",
        object_id=entry.id,
        object_version=1,
        summary=f"更新记忆有效期/元数据：{entry.key}",
        detail={"key": entry.key, "scope": entry.scope, "scope_id": entry.scope_id, "expires_at": iso(entry.expires_at)},
    )
    db.commit()
    db.refresh(entry)
    return _memory_item(entry)


def delete_memory(db: Session, actor: UserContext, memory_id: str) -> dict:
    entry = _get_memory(db, actor, memory_id)
    _memory_visible_or_404(entry, actor)
    if not _memory_modifiable(entry, actor):
        raise forbidden("仅记忆归属人或管理员可删除该记忆")
    detail = {"key": entry.key, "scope": entry.scope, "scope_id": entry.scope_id, "status": entry.status}
    try:
        write_audit(
            db,
            actor=actor,
            action="memory.delete",
            object_type="memory",
            object_id=entry.id,
            object_version=1,
            summary=f"删除记忆条目：{entry.key}（{entry.scope}）",
            detail=detail,
        )
        db.delete(entry)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"deleted": True, "id": memory_id}
