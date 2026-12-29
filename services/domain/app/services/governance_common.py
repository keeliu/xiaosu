"""治理与只读助手的共享辅助：时间、范围、脱敏、通知、状态标签。

本模块不直接暴露 HTTP 路由；所有公开能力经 ``app.services.governance`` 再导出。
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import UserContext, nav_for_role, permissions_for_role
from ..constants import (
    REQ_CLARIFYING,
    REQ_RECEIVED,
    ROLE_ADMIN,
    ROLE_ENGINEER,
    ROLE_LABELS,
    ROLE_PROCESS,
    ROLE_QUALITY,
    ROLE_SALES,
    SCHEME_AWAITING_G1,
    SCHEME_AWAITING_G2,
)
from ..db_types import utcnow
from ..models import Customer, Notification, Requirement, Scheme

APP_VERSION = "0.1.0"

TASK_STATUS_LABELS = {
    "queued": "排队中",
    "running": "运行中",
    "succeeded": "成功",
    "success": "成功",  # 兼容种子/外部任务状态命名
    "warning": "警告",
    "failed": "失败",
    "error": "失败",
    "timeout": "超时",
    "cancelled": "已取消",
    "skipped": "已跳过",
}

# 兼容种子与外部任务状态命名 → 对外统一规范值
_TASK_STATUS_ALIASES = {"success": "succeeded", "error": "failed", "scheduled": "schedule"}
_TRIGGER_ALIASES = {"scheduled": "schedule", "scheduled_run": "schedule"}


def normalize_task_status(value: str | None) -> str | None:
    if value is None:
        return None
    return _TASK_STATUS_ALIASES.get(value, value)


def normalize_task_trigger(value: str | None) -> str | None:
    if value is None:
        return None
    return _TRIGGER_ALIASES.get(value, value)


def task_status_filter_values(status: str) -> list[str]:
    """筛选时同时匹配规范值与历史别名（如 succeeded / success）。"""
    canonical = normalize_task_status(status) or status
    reverse = {"succeeded": ["succeeded", "success"], "failed": ["failed", "error"]}
    return reverse.get(canonical, [canonical])


def task_trigger_filter_values(trigger: str) -> list[str]:
    canonical = normalize_task_trigger(trigger) or trigger
    if canonical == "schedule":
        return ["schedule", "scheduled", "scheduled_run"]
    return [canonical, trigger]

IMPORT_STATUS_LABELS = {
    "pending": "待处理",
    "precheck": "预检中",
    "queued": "排队中",
    "running": "运行中",
    "paused": "已暂停",
    "succeeded": "成功",
    "partial": "部分成功",
    "failed": "失败",
    "cancelled": "已取消",
}

MEMORY_SCOPES = ("user", "project", "requirement", "tenant")
MEMORY_STATUSES = ("candidate", "confirmed", "superseded", "rejected")
MEMORY_PERMISSIONS = ("private", "project", "tenant", "public")


# ---------------------------------------------------------------- 时间
def iso(value: datetime | None) -> str | None:
    """统一输出带时区的 UTC ISO 时间；无值返回 None。"""
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def month_bounds_utc(now: datetime | None = None) -> tuple[datetime, datetime]:
    """UTC 自然月边界 [start, end)。所有“本月”口径统一使用。"""
    now = now or utcnow()
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    now = now.astimezone(timezone.utc)
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    if start.month == 12:
        end = start.replace(year=start.year + 1, month=1)
    else:
        end = start.replace(month=start.month + 1)
    return start, end


def days_from_now(days: int, now: datetime | None = None) -> datetime:
    return (now or utcnow()) + timedelta(days=days)


def parse_iso_datetime(value: Any, field: str = "datetime") -> datetime | None:
    """解析 ISO 时间（无时区按 UTC）；空值返回 None；非法抛 ValueError。"""
    if value is None:
        return None
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, str):
        raw = value.strip()
        if raw == "":
            return None
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    else:
        raise ValueError("invalid datetime")
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


# ---------------------------------------------------------------- 身份展示
def role_label(role: str) -> str:
    return ROLE_LABELS.get(role, role)


def permissions_list(role: str) -> list[str]:
    perms = permissions_for_role(role)
    if "*" in perms:
        return ["*"]
    return sorted(perms)


def nav_list(role: str) -> list[dict]:
    items = nav_for_role(role)
    return sorted(
        [
            {
                "id": item["id"],
                "label": item["label"],
                "path": item["path"],
                "order": item["order"],
                "adminOnly": bool(item["adminOnly"]),
                "visible": bool(item["visible"]),
            }
            for item in items
        ],
        key=lambda x: x["order"],
    )


def scope_note(actor: UserContext) -> str:
    if actor.role == ROLE_SALES:
        return "仅本人负责客户（owner_id=当前用户）及其需求/方案；主数据、物性、定时任务为租户级公共数据。"
    return "本租户内可见数据；客户/需求/方案按角色数据范围过滤，主数据、物性、定时任务为租户级公共数据。"


def base_scope(actor: UserContext) -> dict:
    return {
        "tenant_id": actor.tenant_id,
        "user_id": actor.id,
        "role": actor.role,
        "role_label": role_label(actor.role),
    }


# ---------------------------------------------------------------- 数据范围
def customer_scope_ids(actor: UserContext):
    """当前用户可见客户 id 子查询：租户隔离 + 销售仅本人负责客户。"""
    stmt = select(Customer.id).where(Customer.tenant_id == actor.tenant_id)
    if actor.role == ROLE_SALES:
        stmt = stmt.where(Customer.owner_id == actor.id)
    return stmt


def requirement_scope_ids(actor: UserContext):
    """当前用户可见需求 id 子查询：需求继承客户归属；销售仅本人客户。"""
    stmt = (
        select(Requirement.id)
        .join(Customer, Customer.id == Requirement.customer_id)
        .where(
            Requirement.tenant_id == actor.tenant_id,
            Customer.tenant_id == actor.tenant_id,
        )
    )
    if actor.role == ROLE_SALES:
        stmt = stmt.where(Customer.owner_id == actor.id)
    return stmt


def awaiting_mode(role: str) -> str:
    """“待我确认”的角色口径。

    - admin：待 G1 + 待 G2 的方案数
    - engineer：待 G1 的方案数
    - process/quality：待 G2 的方案数
    - sales：尚未确认 G0（current_baseline_id 为空且状态为 received/clarifying）的需求数
    - 其他角色：0
    """
    if role == ROLE_ADMIN:
        return "schemes_g1_g2"
    if role == ROLE_ENGINEER:
        return "schemes_g1"
    if role in (ROLE_PROCESS, ROLE_QUALITY):
        return "schemes_g2"
    if role == ROLE_SALES:
        return "g0_requirements"
    return "none"


def awaiting_scheme_statuses(role: str) -> list[str]:
    mode = awaiting_mode(role)
    if mode == "schemes_g1_g2":
        return [SCHEME_AWAITING_G1, SCHEME_AWAITING_G2]
    if mode == "schemes_g1":
        return [SCHEME_AWAITING_G1]
    if mode == "schemes_g2":
        return [SCHEME_AWAITING_G2]
    return []


def awaiting_confirmation_count(db: Session, actor: UserContext) -> int:
    mode = awaiting_mode(actor.role)
    if mode == "none":
        return 0
    if mode == "g0_requirements":
        total = db.scalar(
            select(func.count())
            .select_from(Requirement)
            .where(
                Requirement.tenant_id == actor.tenant_id,
                Requirement.id.in_(requirement_scope_ids(actor)),
                Requirement.current_baseline_id.is_(None),
                Requirement.status.in_([REQ_RECEIVED, REQ_CLARIFYING]),
            )
        )
        return int(total or 0)
    statuses = awaiting_scheme_statuses(actor.role)
    total = db.scalar(
        select(func.count())
        .select_from(Scheme)
        .where(
            Scheme.tenant_id == actor.tenant_id,
            Scheme.requirement_id.in_(requirement_scope_ids(actor)),
            Scheme.status.in_(statuses),
        )
    )
    return int(total or 0)


def awaiting_confirmation_definition(role: str) -> str:
    mode = awaiting_mode(role)
    if mode == "schemes_g1_g2":
        return "本租户需求下状态为 awaiting_g1 或 awaiting_g2 的方案数（管理员口径）"
    if mode == "schemes_g1":
        return "本租户需求下状态为 awaiting_g1（待 G1 方向确认）的方案数（工程师口径）"
    if mode == "schemes_g2":
        return "本租户需求下状态为 awaiting_g2（待 G2 工程复核）的方案数（工艺/质量口径）"
    if mode == "g0_requirements":
        return "本人负责客户下 current_baseline_id 为空且状态为 received/clarifying 的需求数（销售口径：待确认 G0）"
    return "当前角色无待确认节点，固定为 0"


# ---------------------------------------------------------------- 文本/脱敏
_SENSITIVE_KEY_RE = re.compile(
    r"(^|[^a-z0-9])(api[_-]?key|secret|token|password|passwd|credential|authorization|"
    r"cookie|private[_-]?key|access[_-]?key|webhook)([^a-z0-9]|$)",
    re.IGNORECASE,
)
_URL_CRED_RE = re.compile(r"(?i)([a-z][a-z0-9+.\-]*://)([^/@\s]+)@")
_BEARER_RE = re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=\-]{6,}")
_QUERY_SECRET_RE = re.compile(
    r"(?i)([?&](?:api[_-]?key|access[_-]?token|token|secret|password|passwd|key)=)[^&\s]+"
)


def is_sensitive_key(key: Any) -> bool:
    return bool(isinstance(key, str) and _SENSITIVE_KEY_RE.search(key))


def redact_secrets(value: Any) -> Any:
    """递归脱敏：敏感键名对应值替换为 ***；不修改入参。"""
    if isinstance(value, dict):
        out: dict = {}
        for key, item in value.items():
            if is_sensitive_key(key):
                out[key] = "***"
            else:
                out[key] = redact_secrets(item)
        return out
    if isinstance(value, list):
        return [redact_secrets(item) for item in value]
    if isinstance(value, tuple):
        return [redact_secrets(item) for item in value]
    if isinstance(value, str):
        return _URL_CRED_RE.sub(r"\1***@", value)
    return value


def safe_text(value: Any, limit: int = 400) -> str:
    """错误/摘要文本脱敏：去除 URL 凭据与 Bearer 令牌，压缩空白并截断。"""
    text = str(value or "")
    text = _URL_CRED_RE.sub(r"\1***@", text)
    text = _BEARER_RE.sub(r"\1 ***", text)
    text = _QUERY_SECRET_RE.sub(r"\1***", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > limit:
        text = text[:limit] + "…"
    return text


def sanitize_link(link: str | None) -> str:
    """通知链接只允许站内路径，避免 javascript:/外链注入。"""
    raw = (link or "").strip()
    if not raw or raw.startswith("//"):
        return ""
    if not raw.startswith("/"):
        return ""
    return raw[:500]


# ---------------------------------------------------------------- 通知
def notify(
    db: Session,
    user_id: str | None,
    title: str,
    body: str = "",
    link: str = "",
    category: str = "general",
    tenant_id: str = "tenant_demo",
) -> Notification:
    """创建站内通知（不 commit，由调用方统一提交）。正文保持最小必要信息。"""
    row = Notification(
        tenant_id=tenant_id,
        user_id=user_id,
        title=(title or "")[:200],
        body=(body or "")[:1000],
        link=sanitize_link(link),
        category=(category or "general")[:60],
    )
    db.add(row)
    return row


def notify_roles(
    db: Session,
    roles: tuple[str, ...] | list[str],
    title: str,
    body: str = "",
    link: str = "",
    category: str = "general",
    tenant_id: str = "tenant_demo",
) -> int:
    """给租户内指定角色的启用用户各发一条站内通知，返回接收人数。"""
    from ..models import User

    users = db.scalars(
        select(User).where(
            User.tenant_id == tenant_id,
            User.active.is_(True),
            User.role.in_(list(roles)),
        )
    ).all()
    for user in users:
        notify(db, user.id, title, body, link, category, tenant_id=tenant_id)
    return len(users)


def unread_notification_count(db: Session, actor: UserContext) -> int:
    total = db.scalar(
        select(func.count())
        .select_from(Notification)
        .where(
            Notification.tenant_id == actor.tenant_id,
            Notification.read_at.is_(None),
            (Notification.user_id == actor.id) | (Notification.user_id.is_(None)),
        )
    )
    return int(total or 0)


def notification_item(row: Notification) -> dict:
    return {
        "id": row.id,
        "title": row.title,
        "body": row.body,
        "link": sanitize_link(row.link),
        "category": row.category,
        "read_at": iso(row.read_at),
        "created_at": iso(row.created_at),
        "read": row.read_at is not None,
    }
