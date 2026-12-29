"""平台治理 API：/api/v1 下的身份、首页、配置、调度、任务、通知、用户、审计、记忆与只读助手。"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from ..auth import UserContext
from ..deps import get_current_user, get_db, require_admin, require_permission
from ..services import assistant as assistant_service
from ..services import governance as gov

router = APIRouter(prefix="/api/v1", tags=["governance"])


class Body(BaseModel):
    model_config = ConfigDict(extra="ignore")


class DemoSwitchBody(Body):
    user_id: str = Field(min_length=1, max_length=64)


class AssistantQueryBody(Body):
    query: str = Field(min_length=1, max_length=500)


class ConfigUpdateBody(Body):
    groups: dict[str, dict[str, Any]] | None = None
    connectors: dict[str, dict[str, Any]] | None = None
    expected_version: int | None = None


class ConnectorTestBody(Body):
    kind: str = "weknora"


class ScheduleCreateBody(Body):
    code: str
    name: str
    description: str | None = ""
    cron: str
    timezone: str | None = "Asia/Shanghai"
    enabled: bool | None = True
    retry_limit: int | None = 2
    timeout_seconds: int | None = 300
    owner_id: str | None = None


class ScheduleUpdateBody(Body):
    name: str | None = None
    description: str | None = None
    cron: str | None = None
    timezone: str | None = None
    enabled: bool | None = None
    retry_limit: int | None = None
    timeout_seconds: int | None = None
    owner_id: str | None = None


class UserCreateBody(Body):
    name: str
    email: str
    role: str
    title: str | None = ""


class UserUpdateBody(Body):
    name: str | None = None
    title: str | None = None
    role: str | None = None
    active: bool | None = None


class MemoryCreateBody(Body):
    scope: str
    scope_id: str | None = None
    key: str
    summary: str
    source_ref: str | None = ""
    permission: str | None = None
    expires_at: datetime | None = None


class MemoryUpdateBody(Body):
    summary: str | None = None
    key: str | None = None
    expires_at: datetime | None = None
    supersede_by: str | None = None


# ================================================================ 身份 / 演示 / 首页
@router.get("/me")
def get_me(user: UserContext = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    return gov.me_payload(db, user)


@router.get("/demo/users")
def get_demo_users(user: UserContext = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    return gov.demo_users(db, user)


@router.post("/demo/switch")
def post_demo_switch(
    body: DemoSwitchBody,
    user: UserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return gov.switch_demo_user(db, user, body.user_id)


@router.get("/dashboard")
def get_dashboard(user: UserContext = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    return gov.dashboard_payload(db, user)


# ================================================================ 只读数据助手
@router.post("/assistant/query")
def post_assistant_query(
    body: AssistantQueryBody,
    user: UserContext = Depends(require_permission("assistant.query")),
    db: Session = Depends(get_db),
) -> dict:
    return assistant_service.query_assistant(db, user, body.query)


# ================================================================ 配置 / 连接器
@router.get("/config")
def get_config(user: UserContext = Depends(require_admin()), db: Session = Depends(get_db)) -> dict:
    return gov.get_config(db, user)


@router.put("/config")
def put_config(
    body: ConfigUpdateBody,
    user: UserContext = Depends(require_admin()),
    db: Session = Depends(get_db),
) -> dict:
    return gov.update_config(db, user, body.model_dump())


@router.post("/config/connectors/test")
def post_connector_test(
    body: ConnectorTestBody,
    user: UserContext = Depends(require_admin()),
    db: Session = Depends(get_db),
) -> dict:
    return gov.test_connector(db, user, body.kind)


# ================================================================ 定时任务
@router.get("/schedules")
def get_schedules(user: UserContext = Depends(require_admin()), db: Session = Depends(get_db)) -> dict:
    return gov.list_schedules(db, user)


@router.post("/schedules")
def post_schedule(
    body: ScheduleCreateBody,
    user: UserContext = Depends(require_admin()),
    db: Session = Depends(get_db),
) -> dict:
    return gov.create_schedule(db, user, body.model_dump())


@router.patch("/schedules/{schedule_id}")
def patch_schedule(
    schedule_id: str,
    body: ScheduleUpdateBody,
    user: UserContext = Depends(require_admin()),
    db: Session = Depends(get_db),
) -> dict:
    return gov.update_schedule(db, user, schedule_id, body.model_dump(exclude_unset=True))


@router.delete("/schedules/{schedule_id}")
def delete_schedule(
    schedule_id: str,
    user: UserContext = Depends(require_admin()),
    db: Session = Depends(get_db),
) -> dict:
    return gov.delete_schedule(db, user, schedule_id)


@router.post("/schedules/{schedule_id}/run")
def post_run_schedule(
    schedule_id: str,
    user: UserContext = Depends(require_admin()),
    db: Session = Depends(get_db),
) -> dict:
    return gov.run_schedule(db, user, schedule_id)


# ================================================================ 任务日志
@router.get("/tasks")
def get_tasks(
    status: str | None = Query(default=None),
    job_code: str | None = Query(default=None),
    trigger: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: UserContext = Depends(require_permission("audit.read")),
    db: Session = Depends(get_db),
) -> dict:
    return gov.list_tasks(
        db, user, status=status, job_code=job_code, trigger=trigger, page=page, page_size=page_size
    )


@router.get("/tasks/{task_id}")
def get_task(
    task_id: str,
    user: UserContext = Depends(require_permission("audit.read")),
    db: Session = Depends(get_db),
) -> dict:
    return gov.get_task(db, user, task_id)


@router.post("/tasks/{task_id}/retry")
def post_retry_task(
    task_id: str,
    user: UserContext = Depends(require_admin()),
    db: Session = Depends(get_db),
) -> dict:
    return gov.retry_task(db, user, task_id)


# ================================================================ 站内通知
@router.get("/notifications")
def get_notifications(
    user: UserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return gov.list_notifications(db, user)


@router.post("/notifications/read-all")
def post_read_all_notifications(
    user: UserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return gov.mark_all_notifications_read(db, user)


@router.post("/notifications/{notification_id}/read")
def post_read_notification(
    notification_id: str,
    user: UserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return gov.mark_notification_read(db, user, notification_id)


# ================================================================ 用户 / 角色
@router.get("/users")
def get_users(user: UserContext = Depends(require_admin()), db: Session = Depends(get_db)) -> dict:
    return gov.list_users(db, user)


@router.post("/users")
def post_user(
    body: UserCreateBody,
    user: UserContext = Depends(require_admin()),
    db: Session = Depends(get_db),
) -> dict:
    return gov.create_user(db, user, body.model_dump())


@router.patch("/users/{user_id}")
def patch_user(
    user_id: str,
    body: UserUpdateBody,
    user: UserContext = Depends(require_admin()),
    db: Session = Depends(get_db),
) -> dict:
    return gov.update_user(db, user, user_id, body.model_dump(exclude_unset=True))


@router.get("/roles")
def get_roles(user: UserContext = Depends(require_admin())) -> dict:
    return gov.list_roles()


# ================================================================ 审计
@router.get("/audit/export")
def get_audit_export(
    action: str | None = Query(default=None),
    object_type: str | None = Query(default=None),
    object_id: str | None = Query(default=None),
    actor_id: str | None = Query(default=None),
    result: str | None = Query(default=None),
    trace_id: str | None = Query(default=None),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    user: UserContext = Depends(require_permission("audit.read")),
    db: Session = Depends(get_db),
) -> Response:
    filters = {
        "action": action,
        "object_type": object_type,
        "object_id": object_id,
        "actor_id": actor_id,
        "result": result,
        "trace_id": trace_id,
        "date_from": date_from,
        "date_to": date_to,
    }
    exported = gov.export_audit(db, user, filters)
    return Response(
        content=exported["content"].encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{exported["filename"]}"',
            "Cache-Control": "no-store",
            "X-Export-Count": str(exported["count"]),
            "X-Export-Truncated": "true" if exported["truncated"] else "false",
        },
    )


@router.get("/audit")
def get_audit(
    action: str | None = Query(default=None),
    object_type: str | None = Query(default=None),
    object_id: str | None = Query(default=None),
    actor_id: str | None = Query(default=None),
    result: str | None = Query(default=None),
    trace_id: str | None = Query(default=None),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: UserContext = Depends(require_permission("audit.read")),
    db: Session = Depends(get_db),
) -> dict:
    filters = {
        "action": action,
        "object_type": object_type,
        "object_id": object_id,
        "actor_id": actor_id,
        "result": result,
        "trace_id": trace_id,
        "date_from": date_from,
        "date_to": date_to,
        "page": page,
        "page_size": page_size,
    }
    return gov.query_audit(db, user, filters)


# ================================================================ 记忆
@router.get("/memories")
def get_memories(
    scope: str | None = Query(default=None),
    scope_id: str | None = Query(default=None),
    status: str | None = Query(default=None),
    user: UserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return gov.list_memories(db, user, scope=scope, scope_id=scope_id, status=status)


@router.post("/memories")
def post_memory(
    body: MemoryCreateBody,
    user: UserContext = Depends(require_permission("memory.write")),
    db: Session = Depends(get_db),
) -> dict:
    return gov.create_memory(db, user, body.model_dump())


@router.post("/memories/{memory_id}/confirm")
def post_confirm_memory(
    memory_id: str,
    user: UserContext = Depends(require_permission("memory.confirm")),
    db: Session = Depends(get_db),
) -> dict:
    return gov.confirm_memory(db, user, memory_id)


@router.patch("/memories/{memory_id}")
def patch_memory(
    memory_id: str,
    body: MemoryUpdateBody,
    user: UserContext = Depends(require_permission("memory.write")),
    db: Session = Depends(get_db),
) -> dict:
    return gov.update_memory(db, user, memory_id, body.model_dump(exclude_unset=True))


@router.delete("/memories/{memory_id}")
def delete_memory(
    memory_id: str,
    user: UserContext = Depends(require_permission("memory.write")),
    db: Session = Depends(get_db),
) -> dict:
    return gov.delete_memory(db, user, memory_id)
