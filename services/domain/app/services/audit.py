"""审计与审批写入辅助：调用方负责 commit/rollback。"""
from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from ..context import get_trace_id
from ..models import Approval, AuditEvent, User


def _actor_fields(actor) -> tuple[str | None, str | None, str | None]:
    if actor is None:
        return None, None, None
    if isinstance(actor, User):
        return actor.id, actor.role, actor.tenant_id
    if isinstance(actor, dict):
        return actor.get("id"), actor.get("role"), actor.get("tenant_id")
    return getattr(actor, "id", None), getattr(actor, "role", None), getattr(actor, "tenant_id", None)


def write_audit(
    db: Session,
    *,
    actor=None,
    action: str,
    object_type: str,
    object_id: str | None = None,
    object_version: str | int | None = None,
    result: str = "success",
    summary: str = "",
    detail: dict[str, Any] | None = None,
    tenant_id: str | None = None,
    trace_id: str | None = None,
) -> AuditEvent:
    actor_id, actor_role, actor_tenant = _actor_fields(actor)
    event = AuditEvent(
        tenant_id=tenant_id or actor_tenant or "tenant_demo",
        actor_id=actor_id,
        actor_role=actor_role,
        action=action,
        object_type=object_type,
        object_id=str(object_id) if object_id is not None else None,
        object_version=str(object_version) if object_version is not None else None,
        result=result,
        summary=summary[:2000],
        detail_json=detail or {},
        trace_id=trace_id or get_trace_id(),
    )
    db.add(event)
    return event


def record_approval(
    db: Session,
    *,
    actor,
    target_type: str,
    target_id: str,
    target_version: str | int | None = None,
    gate: str,
    decision: str = "approved",
    comment: str = "",
    tenant_id: str | None = None,
) -> Approval:
    actor_id, actor_role, actor_tenant = _actor_fields(actor)
    row = Approval(
        tenant_id=tenant_id or actor_tenant or "tenant_demo",
        target_type=target_type,
        target_id=str(target_id),
        target_version=str(target_version) if target_version is not None else "",
        gate=gate,
        decision=decision,
        actor_id=actor_id or "unknown",
        actor_role=actor_role or "unknown",
        comment=comment or "",
    )
    db.add(row)
    return row
