"""客户域服务：校验、脱敏序列化、数据范围、360° 聚合、录入助手字段解析。

本模块只依赖 foundation 与其他 ``app.services.*`` 辅助，不直接处理 HTTP。
调用方（router）负责 commit/rollback；所有写操作在同一事务内调用 ``write_audit``。
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import UserContext
from ..constants import (
    REQUIREMENT_STATUS_LABELS,
    ROLE_ADMIN,
    ROLE_SALES,
    SCHEME_STATUS_LABELS,
)
from ..db_types import utcnow
from ..errors import AppError, conflict, forbidden, not_found, validation_error
from ..models import (
    AuditEvent,
    AssistantDraft,
    Contact,
    Customer,
    FollowUp,
    Requirement,
    RequirementBaseline,
    Scheme,
    User,
)
from ..security import (
    mask_email,
    mask_phone,
    mask_uscc,
    normalize_uscc,
    validate_email,
    validate_phone,
    validate_uscc,
)
from .audit import write_audit

CUSTOMER_STATUS_LABELS = {
    "active": "活跃",
    "draft": "草稿",
    "archived": "已归档",
    "merged": "已合并",
}
FOLLOW_UP_STATUS_LABELS = {"recorded": "已记录", "pending": "待跟进", "done": "已完成"}
FOLLOW_UP_STATUSES = set(FOLLOW_UP_STATUS_LABELS)
DRAFT_DISCLAIMER = (
    "以上为录入助手草稿，仅供参考；请逐项核对后再确认。助手不会自动创建客户，确认前不会写入客户档案。"
)
OCR_DISABLED_WARNING = "截图 OCR 未启用，请粘贴文字或手动补全"
MAX_TEXT_FIELD = 4000


# ---------------------------------------------------------------- 通用辅助
def now_utc() -> datetime:
    return utcnow()


def full_field_access(user: UserContext) -> bool:
    """完整 USCC/电话/邮箱仅 admin 与 sales 可见；其余角色一律脱敏。"""
    return user.role in (ROLE_ADMIN, ROLE_SALES)


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def _touch(customer: Customer) -> None:
    customer.updated_at = now_utc()


def audit(
    db: Session,
    actor: UserContext,
    *,
    action: str,
    object_type: str = "customer",
    object_id: str | None = None,
    version: str | int | None = None,
    summary: str = "",
    detail: dict[str, Any] | None = None,
    result: str = "success",
) -> None:
    write_audit(
        db,
        actor=actor,
        action=action,
        object_type=object_type,
        object_id=object_id,
        object_version=version,
        result=result,
        summary=summary,
        detail=detail or {},
        tenant_id=actor.tenant_id,
    )


def _masked_contact_snapshot(contact: Contact) -> dict[str, Any]:
    """审计用联系人快照：敏感字段脱敏。"""
    return {
        "id": contact.id,
        "name": contact.name,
        "role": contact.role,
        "phone": mask_phone(contact.phone),
        "email": mask_email(contact.email),
        "is_primary": contact.is_primary,
        "active": contact.active,
    }


def _masked_customer_snapshot(customer: Customer) -> dict[str, Any]:
    return {
        "id": customer.id,
        "name": customer.name,
        "uscc": mask_uscc(customer.uscc),
        "industry": customer.industry,
        "region": customer.region,
        "owner_id": customer.owner_id,
        "source": customer.source,
        "status": customer.status,
        "merged_into_id": customer.merged_into_id,
        "notes": customer.notes,
        "version_no": customer.version_no,
    }


# ---------------------------------------------------------------- 权限/范围
def ensure_customer_scope(db: Session, user: UserContext, customer: Customer, *, write: bool = False) -> None:
    """销售仅可访问本人负责的客户；越权拒绝并写安全审计。"""
    if user.role == ROLE_SALES and customer.owner_id != user.id:
        try:
            audit(
                db,
                user,
                action="security.access_denied",
                object_type="customer",
                object_id=customer.id,
                summary="越权访问客户（不在数据范围内）",
                detail={"reason": "out_of_scope", "write": write},
                result="denied",
            )
            db.commit()
        except Exception:
            db.rollback()
        raise forbidden("当前账号无权访问该客户")
    if write and customer.status in ("archived", "merged"):
        raise conflict(
            "CUSTOMER_ARCHIVED",
            "客户已归档或已合并，只读不可修改",
            errors=[{"field": "status", "reason": customer.status}],
        )


def get_customer(db: Session, user: UserContext, customer_id: str, *, write: bool = False) -> Customer:
    customer = db.scalar(
        select(Customer).where(Customer.id == customer_id, Customer.tenant_id == user.tenant_id).limit(1)
    )
    if customer is None:
        raise not_found("客户", customer_id)
    ensure_customer_scope(db, user, customer, write=write)
    if write and customer.status in ("archived", "merged"):
        raise conflict(
            "CUSTOMER_ARCHIVED",
            "客户已归档或已合并，只读不可修改",
            errors=[{"field": "status", "reason": customer.status}],
        )
    return customer


def get_contact_for_user(db: Session, user: UserContext, contact_id: str, *, write: bool = False) -> tuple[Contact, Customer]:
    contact = db.scalar(select(Contact).where(Contact.id == contact_id, Contact.tenant_id == user.tenant_id).limit(1))
    if contact is None:
        raise not_found("联系人", contact_id)
    customer = db.scalar(
        select(Customer).where(Customer.id == contact.customer_id, Customer.tenant_id == user.tenant_id).limit(1)
    )
    if customer is None:
        raise not_found("联系人", contact_id)
    ensure_customer_scope(db, user, customer, write=write)
    if write and customer.status in ("archived", "merged"):
        raise conflict(
            "CUSTOMER_ARCHIVED",
            "客户已归档或已合并，只读不可修改",
            errors=[{"field": "status", "reason": customer.status}],
        )
    return contact, customer


def get_follow_up_for_user(db: Session, user: UserContext, follow_up_id: str, *, write: bool = False) -> tuple[FollowUp, Customer]:
    follow_up = db.scalar(select(FollowUp).where(FollowUp.id == follow_up_id, FollowUp.tenant_id == user.tenant_id).limit(1))
    if follow_up is None:
        raise not_found("跟进记录", follow_up_id)
    customer = db.scalar(
        select(Customer).where(Customer.id == follow_up.customer_id, Customer.tenant_id == user.tenant_id).limit(1)
    )
    if customer is None:
        raise not_found("跟进记录", follow_up_id)
    ensure_customer_scope(db, user, customer, write=write)
    if write and customer.status in ("archived", "merged"):
        raise conflict(
            "CUSTOMER_ARCHIVED",
            "客户已归档或已合并，只读不可修改",
            errors=[{"field": "status", "reason": customer.status}],
        )
    return follow_up, customer


# ---------------------------------------------------------------- 校验
def _clean_text(value: str | None) -> str:
    return (value or "").strip()


def validate_contact_payload(data: dict[str, Any], *, prefix: str = "contacts[0]", require_contact: bool = True) -> list[dict[str, Any]]:
    """联系人业务校验；返回 errors 列表（字段级）。"""
    errors: list[dict[str, Any]] = []
    name = _clean_text(data.get("name"))
    phone = _clean_text(data.get("phone"))
    email = _clean_text(data.get("email"))
    if require_contact and not name:
        errors.append({"field": f"{prefix}.name", "reason": "required", "message": "联系人姓名必填"})
    if not phone and not email:
        errors.append({"field": f"{prefix}.contact", "reason": "required", "message": "联系人至少需要电话或邮箱之一"})
    if phone and not validate_phone(phone):
        errors.append({"field": f"{prefix}.phone", "reason": "invalid_phone", "message": "电话号码格式不正确"})
    if email and not validate_email(email):
        errors.append({"field": f"{prefix}.email", "reason": "invalid_email", "message": "邮箱格式不正确"})
    if len(name) > 120:
        errors.append({"field": f"{prefix}.name", "reason": "too_long"})
    if len(_clean_text(data.get("role"))) > 80:
        errors.append({"field": f"{prefix}.role", "reason": "too_long"})
    return errors


def _uscc_error(reason: str = "invalid_uscc") -> AppError:
    return validation_error(
        "统一社会信用代码不合法：需为 18 位字符且校验位正确",
        errors=[{"field": "uscc", "reason": reason}],
    )


def normalize_customer_uscc(value: str | None) -> str:
    uscc = normalize_uscc(value)
    if not uscc:
        raise validation_error("统一社会信用代码必填", errors=[{"field": "uscc", "reason": "required"}])
    if not validate_uscc(uscc):
        raise _uscc_error()
    return uscc


def find_duplicate_uscc(db: Session, tenant_id: str, uscc: str, *, exclude_id: str | None = None) -> Customer | None:
    """同租户内非 merged 记录（active/draft/archived）均阻止重复。"""
    stmt = select(Customer).where(
        Customer.tenant_id == tenant_id,
        Customer.uscc == uscc,
        Customer.status != "merged",
    )
    if exclude_id:
        stmt = stmt.where(Customer.id != exclude_id)
    return db.scalars(stmt.limit(5)).first()


def duplicate_uscc_error(existing: Customer) -> AppError:
    return conflict(
        "DUPLICATE_USCC",
        f"统一社会信用代码已存在：{existing.name}（客户 {existing.id}）",
        errors=[
            {
                "field": "uscc",
                "reason": "duplicate",
                "existing_customer_id": existing.id,
                "existing_customer_name": existing.name,
            }
        ],
    )


def get_active_owner(db: Session, tenant_id: str, owner_id: str | None) -> User | None:
    if not owner_id:
        return None
    return db.scalar(
        select(User).where(User.id == owner_id, User.tenant_id == tenant_id, User.active.is_(True)).limit(1)
    )


def validate_owner(db: Session, tenant_id: str, owner_id: str | None) -> None:
    if owner_id and get_active_owner(db, tenant_id, owner_id) is None:
        raise validation_error(
            "负责人不存在或已停用",
            errors=[{"field": "owner_id", "reason": "invalid_owner"}],
        )


# ---------------------------------------------------------------- 序列化
def serialize_contact(contact: Contact, user: UserContext, *, full: bool | None = None) -> dict[str, Any]:
    show_full = full_field_access(user) if full is None else full
    return {
        "id": contact.id,
        "customer_id": contact.customer_id,
        "name": contact.name,
        "role": contact.role,
        "phone": contact.phone if show_full else mask_phone(contact.phone),
        "email": contact.email if show_full else mask_email(contact.email),
        "phone_masked": mask_phone(contact.phone),
        "email_masked": mask_email(contact.email),
        "is_primary": bool(contact.is_primary),
        "active": bool(contact.active),
        "created_at": _iso(contact.created_at),
        "updated_at": _iso(contact.updated_at),
    }


def serialize_follow_up(follow_up: FollowUp, *, contact_name: str = "", created_by_name: str = "") -> dict[str, Any]:
    return {
        "id": follow_up.id,
        "customer_id": follow_up.customer_id,
        "contact_id": follow_up.contact_id,
        "contact_name": contact_name,
        "channel": follow_up.channel,
        "summary": follow_up.summary,
        "next_action": follow_up.next_action,
        "next_action_at": _iso(follow_up.next_action_at),
        "occurred_at": _iso(follow_up.occurred_at),
        "status": follow_up.status,
        "status_label": FOLLOW_UP_STATUS_LABELS.get(follow_up.status, follow_up.status),
        "created_by": follow_up.created_by,
        "created_by_name": created_by_name,
        "created_at": _iso(follow_up.created_at),
        "updated_at": _iso(follow_up.updated_at),
    }


def _owner_names(db: Session, tenant_id: str) -> dict[str, str]:
    rows = db.scalars(select(User).where(User.tenant_id == tenant_id)).all()
    return {u.id: u.name for u in rows}


def _user_names(db: Session, tenant_id: str) -> dict[str, str]:
    return _owner_names(db, tenant_id)


def _customer_contacts(db: Session, tenant_id: str, customer_ids: list[str] | None = None) -> dict[str, list[Contact]]:
    stmt = select(Contact).where(Contact.tenant_id == tenant_id)
    if customer_ids is not None:
        if not customer_ids:
            return {}
        stmt = stmt.where(Contact.customer_id.in_(customer_ids))
    out: dict[str, list[Contact]] = {}
    for c in db.scalars(stmt.order_by(Contact.created_at.asc(), Contact.id.asc())).all():
        out.setdefault(c.customer_id, []).append(c)
    return out


def _last_follow_up(db: Session, tenant_id: str, customer_ids: list[str] | None = None) -> dict[str, datetime]:
    stmt = select(FollowUp).where(FollowUp.tenant_id == tenant_id)
    if customer_ids is not None:
        if not customer_ids:
            return {}
        stmt = stmt.where(FollowUp.customer_id.in_(customer_ids))
    out: dict[str, datetime] = {}
    for f in db.scalars(stmt).all():
        prev = out.get(f.customer_id)
        if prev is None or f.occurred_at > prev:
            out[f.customer_id] = f.occurred_at
    return out


def _follow_ups_map(db: Session, tenant_id: str, customer_ids: list[str] | None = None) -> dict[str, list[FollowUp]]:
    stmt = select(FollowUp).where(FollowUp.tenant_id == tenant_id)
    if customer_ids is not None:
        if not customer_ids:
            return {}
        stmt = stmt.where(FollowUp.customer_id.in_(customer_ids))
    out: dict[str, list[FollowUp]] = {}
    for f in db.scalars(stmt.order_by(FollowUp.occurred_at.desc(), FollowUp.created_at.desc())).all():
        out.setdefault(f.customer_id, []).append(f)
    return out


def follow_up_flags(follow_ups: list[FollowUp]) -> dict[str, Any]:
    """待跟进标记：存在 status=pending 的跟进；next_follow_up_at 取最近的计划时间。"""
    pending = [f for f in follow_ups if f.status == "pending"]
    times = [f.next_action_at for f in pending if f.next_action_at is not None]
    return {
        "follow_up_pending": bool(pending),
        "next_follow_up_at": min(times) if times else None,
        "pending_follow_up_count": len(pending),
        "overdue_follow_up": bool(times) and min(times) < now_utc(),
    }


def _requirement_counts(db: Session, tenant_id: str, customer_ids: list[str] | None = None) -> dict[str, int]:
    stmt = select(Requirement.customer_id).where(Requirement.tenant_id == tenant_id)
    if customer_ids is not None:
        if not customer_ids:
            return {}
        stmt = stmt.where(Requirement.customer_id.in_(customer_ids))
    out: dict[str, int] = {}
    for cid in db.scalars(stmt).all():
        out[cid] = out.get(cid, 0) + 1
    return out


def requirement_current_version(db: Session, requirement: Requirement) -> dict[str, Any]:
    """需求的版本显示信息：最新方案 V{n} 优先，否则当前基线 R{n}。"""
    scheme = db.scalars(
        select(Scheme)
        .where(Scheme.requirement_id == requirement.id, Scheme.tenant_id == requirement.tenant_id)
        .order_by(Scheme.version_no.desc())
        .limit(1)
    ).first()
    baseline = None
    if requirement.current_baseline_id:
        baseline = db.scalar(
            select(RequirementBaseline).where(
                RequirementBaseline.id == requirement.current_baseline_id,
                RequirementBaseline.tenant_id == requirement.tenant_id,
            )
        )
    if scheme is not None:
        current_version = f"V{scheme.version_no}"
    elif baseline is not None:
        current_version = f"R{baseline.version_no}"
    else:
        current_version = None
    return {
        "latest_scheme_id": scheme.id if scheme is not None else requirement.latest_scheme_id,
        "current_version": current_version,
        "current_baseline_version": f"R{baseline.version_no}" if baseline is not None else None,
    }


def requirement_item_for_customer(db: Session, req: Requirement) -> dict[str, Any]:
    ver = requirement_current_version(db, req)
    return {
        "id": req.id,
        "code": req.code,
        "title": req.title,
        "status": req.status,
        "status_label": REQUIREMENT_STATUS_LABELS.get(req.status, req.status),
        "progress": req.progress,
        "updated_at": _iso(req.updated_at),
        "created_at": _iso(req.created_at),
        "latest_scheme_id": ver["latest_scheme_id"],
        "route_code": req.route_code,
        "current_version": ver["current_version"],
        "current_baseline_version": ver["current_baseline_version"],
        "is_demo": bool(req.is_demo),
    }


def serialize_customer_base(
    customer: Customer,
    user: UserContext,
    *,
    owner_name: str = "",
    show_full: bool | None = None,
) -> dict[str, Any]:
    show = full_field_access(user) if show_full is None else show_full
    return {
        "id": customer.id,
        "name": customer.name,
        "uscc": customer.uscc if show else mask_uscc(customer.uscc),
        "uscc_masked": mask_uscc(customer.uscc),
        "industry": customer.industry,
        "region": customer.region,
        "owner_id": customer.owner_id,
        "owner_name": owner_name,
        "source": customer.source,
        "status": customer.status,
        "status_label": CUSTOMER_STATUS_LABELS.get(customer.status, customer.status),
        "notes": customer.notes,
        "version_no": customer.version_no,
        "is_demo": bool(customer.is_demo),
        "created_by": customer.created_by,
        "updated_by": customer.updated_by,
        "created_at": _iso(customer.created_at),
        "updated_at": _iso(customer.updated_at),
        "merged_into_id": customer.merged_into_id,
    }


def _primary_contact(contacts: list[Contact]) -> Contact | None:
    active = [c for c in contacts if c.active]
    for c in active:
        if c.is_primary:
            return c
    return active[0] if active else None


def build_customer_detail(
    db: Session,
    user: UserContext,
    customer: Customer,
    *,
    merged_from: dict[str, Any] | None = None,
) -> dict[str, Any]:
    tenant_id = customer.tenant_id
    owners = _owner_names(db, tenant_id)
    names = _user_names(db, tenant_id)
    contacts = _customer_contacts(db, tenant_id, [customer.id]).get(customer.id, [])
    follow_ups = db.scalars(
        select(FollowUp)
        .where(FollowUp.customer_id == customer.id, FollowUp.tenant_id == tenant_id)
        .order_by(FollowUp.occurred_at.desc(), FollowUp.created_at.desc())
    ).all()
    requirements = db.scalars(
        select(Requirement)
        .where(Requirement.customer_id == customer.id, Requirement.tenant_id == tenant_id)
        .order_by(Requirement.updated_at.desc(), Requirement.created_at.desc())
    ).all()
    contact_map = {c.id: c.name for c in contacts}
    last_follow = None
    for f in follow_ups:
        if last_follow is None or f.occurred_at > last_follow:
            last_follow = f.occurred_at
    detail = serialize_customer_base(customer, user, owner_name=owners.get(customer.owner_id or "", ""))
    detail.update(
        {
            "contact_count": sum(1 for c in contacts if c.active),
            "requirement_count": len(requirements),
            "last_follow_up_at": _iso(last_follow),
            "contacts": [
                serialize_contact(c, user)
                for c in sorted(contacts, key=lambda c: (not c.is_primary, not c.active, c.created_at))
            ],
            "follow_ups": [
                serialize_follow_up(
                    f,
                    contact_name=(contact_map.get(f.contact_id or "", "") if f.contact_id else ""),
                    created_by_name=names.get(f.created_by or "", ""),
                )
                for f in follow_ups
            ],
            "requirements": [requirement_item_for_customer(db, r) for r in requirements],
        }
    )
    primary = _primary_contact(contacts)
    detail["primary_contact"] = serialize_contact(primary, user) if primary is not None else None
    if customer.merged_into_id:
        target = db.scalar(
            select(Customer).where(Customer.id == customer.merged_into_id, Customer.tenant_id == tenant_id).limit(1)
        )
        if target is not None:
            detail["merged_into"] = {
                "id": target.id,
                "name": target.name,
                "status": target.status,
                "status_label": CUSTOMER_STATUS_LABELS.get(target.status, target.status),
            }
    else:
        # 合并后重新打开主档详情时，从审计账本恢复“合并了哪些客户”的入口信息
        merged_event = db.scalars(
            select(AuditEvent)
            .where(
                AuditEvent.object_id == customer.id,
                AuditEvent.action == "customer.merged",
                AuditEvent.tenant_id == tenant_id,
            )
            .order_by(AuditEvent.created_at.desc())
            .limit(5)
        ).all()
        for event in merged_event:
            detail_json = event.detail_json or {}
            if detail_json.get("role") == "target" and detail_json.get("source_id"):
                detail["merged_from"] = {
                    "id": detail_json.get("source_id"),
                    "name": detail_json.get("source_name", ""),
                    "reason": detail_json.get("reason", ""),
                    "merged_at": _iso(event.created_at),
                    "operator_id": event.actor_id,
                }
                break
    if merged_from is not None:
        detail["merged_from"] = merged_from
    # 允许前端据此判断只读；写接口仍会强制校验状态
    detail["read_only"] = customer.status in ("archived", "merged")
    return detail


def build_customer_list_item(
    customer: Customer,
    user: UserContext,
    *,
    owner_name: str,
    contacts: list[Contact],
    requirement_count: int,
    last_follow_up_at: datetime | None,
    follow_ups: list[FollowUp] | None = None,
    merged_into: dict[str, Any] | None = None,
) -> dict[str, Any]:
    base = serialize_customer_base(customer, user, owner_name=owner_name, show_full=False)
    primary = _primary_contact(contacts) or (contacts[0] if contacts else None)
    flags = follow_up_flags(follow_ups or [])
    base.update(
        {
            "contact_count": sum(1 for c in contacts if c.active),
            "requirement_count": requirement_count,
            "last_follow_up_at": _iso(last_follow_up_at),
            "follow_up_pending": flags["follow_up_pending"],
            "next_follow_up_at": _iso(flags["next_follow_up_at"]),
            "pending_follow_up_count": flags["pending_follow_up_count"],
            "overdue_follow_up": flags["overdue_follow_up"],
            "primary_contact_name": primary.name if primary is not None else "",
            "phone": mask_phone(primary.phone) if primary is not None else "",
            "email": mask_email(primary.email) if primary is not None else "",
            "contacts": [serialize_contact(c, user, full=False) for c in contacts],
            "read_only": customer.status in ("archived", "merged"),
        }
    )
    if merged_into is not None:
        base["merged_into"] = merged_into
    return base


# ---------------------------------------------------------------- 列表查询
def list_customers(
    db: Session,
    user: UserContext,
    *,
    search: str | None = None,
    status: str | None = None,
    industry: str | None = None,
    region: str | None = None,
    owner_id: str | None = None,
    last_follow_up_from: datetime | None = None,
    last_follow_up_to: datetime | None = None,
    follow_up_status: str | None = None,
    pending_follow_up: bool | None = None,
    page: int = 1,
    page_size: int = 20,
    sort: str = "updated_at",
) -> dict[str, Any]:
    tenant_id = user.tenant_id
    stmt = select(Customer).where(Customer.tenant_id == tenant_id)
    if user.role == ROLE_SALES:
        stmt = stmt.where(Customer.owner_id == user.id)
    if status:
        stmt = stmt.where(Customer.status == status)
    else:
        # 默认列表仅展示有效/草稿客户；已归档与已合并客户只读保留，需显式按 status 筛选查看
        stmt = stmt.where(Customer.status.in_(["active", "draft"]))
    if industry:
        stmt = stmt.where(Customer.industry == industry)
    if region:
        stmt = stmt.where(Customer.region == region)
    if owner_id:
        stmt = stmt.where(Customer.owner_id == owner_id)
    customers = list(db.scalars(stmt.order_by(Customer.updated_at.desc())).all())
    ids = [c.id for c in customers]
    owners = _owner_names(db, tenant_id)
    contacts_map = _customer_contacts(db, tenant_id, ids)
    req_counts = _requirement_counts(db, tenant_id, ids)
    last_follows = _last_follow_up(db, tenant_id, ids)
    follows_map = _follow_ups_map(db, tenant_id, ids)
    flags_map = {cid: follow_up_flags(follows_map.get(cid, [])) for cid in ids}
    # 合并来源指向的主档（仅在 status=merged 等显式筛选时出现）
    merged_ids = [c.merged_into_id for c in customers if c.merged_into_id]
    merged_targets: dict[str, Customer] = {}
    if merged_ids:
        for target in db.scalars(
            select(Customer).where(Customer.id.in_(merged_ids), Customer.tenant_id == tenant_id)
        ).all():
            merged_targets[target.id] = target

    # 搜索：名称/USCC/联系人/电话（电话按归一化数字匹配）；USCC 仅在合法时精确匹配
    q = (search or "").strip()
    if q:
        like = q.lower()
        q_uscc = normalize_uscc(q)
        uscc_valid = validate_uscc(q_uscc)
        q_digits = re.sub(r"\D", "", q)
        q_is_phone_like = bool(q_digits) and len(q_digits) >= 6 and not re.search(r"[\u4e00-\u9fa5A-Za-z]", q)
        filtered: list[Customer] = []
        for c in customers:
            cs = contacts_map.get(c.id, [])
            hit = False
            if like in (c.name or "").lower() or like in (c.uscc or "").lower():
                hit = True
            if uscc_valid and c.uscc == q_uscc:
                hit = True
            if not hit:
                for ct in cs:
                    if like and like in (ct.name or "").lower():
                        hit = True
                        break
                    if like and like in (ct.email or "").lower():
                        hit = True
                        break
                    digits = re.sub(r"\D", "", ct.phone or "")
                    if q_is_phone_like and q_digits in digits:
                        hit = True
                        break
            if hit:
                filtered.append(c)
        customers = filtered

    # 最近跟进时间筛选（按最大 occurred_at）
    if last_follow_up_from is not None or last_follow_up_to is not None:
        def _keep(c: Customer) -> bool:
            ts = last_follows.get(c.id)
            if ts is None:
                return False
            if last_follow_up_from is not None:
                lf = last_follow_up_from if last_follow_up_from.tzinfo else last_follow_up_from.replace(tzinfo=timezone.utc)
                if ts < lf:
                    return False
            if last_follow_up_to is not None:
                lt = last_follow_up_to if last_follow_up_to.tzinfo else last_follow_up_to.replace(tzinfo=timezone.utc)
                if ts > lt:
                    return False
            return True

        customers = [c for c in customers if _keep(c)]

    # 待跟进过滤：follow_up_status=pending 或 pending_follow_up=true
    # 支持 pending / overdue / done / recorded / any
    effective_follow = (follow_up_status or "").strip().lower() or None
    if pending_follow_up and effective_follow in (None, "", "pending", "any"):
        effective_follow = "pending"
    if effective_follow and effective_follow not in ("pending", "overdue", "done", "recorded", "any"):
        raise validation_error(
            "未知的跟进筛选状态",
            errors=[{"field": "follow_up_status", "reason": "invalid_follow_up_status"}],
        )
    if effective_follow:
        now = now_utc()

        def _follow_keep(c: Customer) -> bool:
            fups = follows_map.get(c.id, [])
            if effective_follow == "pending":
                return any(f.status == "pending" for f in fups)
            if effective_follow == "overdue":
                return any(f.status == "pending" and f.next_action_at is not None and f.next_action_at < now for f in fups)
            if effective_follow == "any":
                return bool(fups)
            return any(f.status == effective_follow for f in fups)

        customers = [c for c in customers if _follow_keep(c)]

    # 排序（默认 updated_at 倒序；支持 "-field"/"+field"/"field"）
    key = (sort or "updated_at").strip()
    desc = True
    if key.startswith("-"):
        key = key[1:]
    elif key.startswith("+"):
        key = key[1:]
        desc = False
    elif key in ("name", "status"):
        desc = False
    defaults = {
        "updated_at": lambda c: c.updated_at or datetime.min.replace(tzinfo=timezone.utc),
        "created_at": lambda c: c.created_at or datetime.min.replace(tzinfo=timezone.utc),
        "name": lambda c: (c.name or "").lower(),
        "last_follow_up_at": lambda c: last_follows.get(c.id) or datetime.min.replace(tzinfo=timezone.utc),
        "version_no": lambda c: c.version_no,
    }
    keyfn = defaults.get(key, defaults["updated_at"])
    customers.sort(key=keyfn, reverse=desc)
    # 二级排序保证稳定
    customers.sort(key=lambda c: c.id)
    customers.sort(key=keyfn, reverse=desc)

    total = len(customers)
    page = max(1, int(page or 1))
    page_size = max(1, min(100, int(page_size or 20)))
    start = (page - 1) * page_size
    page_items = customers[start : start + page_size]
    items = [
        build_customer_list_item(
            c,
            user,
            owner_name=owners.get(c.owner_id or "", ""),
            contacts=contacts_map.get(c.id, []),
            requirement_count=req_counts.get(c.id, 0),
            last_follow_up_at=last_follows.get(c.id),
            follow_ups=follows_map.get(c.id, []),
            merged_into=(
                {
                    "id": merged_targets[c.merged_into_id].id,
                    "name": merged_targets[c.merged_into_id].name,
                    "status": merged_targets[c.merged_into_id].status,
                }
                if c.merged_into_id and c.merged_into_id in merged_targets
                else None
            ),
        )
        for c in page_items
    ]
    return {"items": items, "total": total, "page": page, "page_size": page_size}


# ---------------------------------------------------------------- 联系人/跟进辅助
def normalize_contact_fields(data: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key in ("name", "role", "phone", "email"):
        if key in data:
            # PATCH 中显式传 null 表示清空该字段（前端清空输入框会发送 null）
            out[key] = _clean_text("" if data[key] is None else str(data[key]))
    for key in ("is_primary", "active"):
        if key in data and data[key] is not None:
            out[key] = bool(data[key])
    return out


def contact_to_audit(contact: Contact) -> dict[str, Any]:
    return _masked_contact_snapshot(contact)


# ---------------------------------------------------------------- 录入助手：文本解析
_FIELD_LABELS = ["客户名称", "公司名称", "单位名称", "企业名称", "联系人", "联系电话", "手机号码", "手机号", "电话", "手机",
                 "电子邮箱", "邮箱", "Email", "E-mail", "统一社会信用代码", "社会信用代码", "信用代码", "税号",
                 "公司地址", "联系地址", "地址"]
_STOP_LABELS = ["客户名称", "公司名称", "单位名称", "企业名称", "联系人", "姓名", "联系电话", "手机号码", "手机号",
                "电话", "手机", "电子邮箱", "邮箱", "Email", "E-mail", "统一社会信用代码", "社会信用代码",
                "信用代码", "税号", "公司地址", "联系地址", "地址"]
_STOP_RE = re.compile(r"\s*(?:" + "|".join(re.escape(x) for x in sorted(_STOP_LABELS, key=len, reverse=True)) + r")\s*[:：]")
_COMPANY_SUFFIX_RE = re.compile(
    r"[\u4e00-\u9fa5A-Za-z0-9（）()·]{2,40}?(?:有限责任公司|股份有限公司|有限公司|集团公司|集团|公司|厂|中心)"
)
_PHONE_MOBILE_RE = re.compile(r"(?<!\d)(1[3-9]\d{9})(?!\d)")
_PHONE_LANDLINE_RE = re.compile(r"(?<!\d)(0\d{2,3}[-\s]?\d{7,8})(?!\d)")
_EMAIL_RE = re.compile(r"(?<![A-Za-z0-9._%+\-])([A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,})")
_USCC_RE = re.compile(r"(?<![0-9A-Za-z])([0-9A-Z]{18})(?![0-9A-Za-z])")
_CONTACT_NAME_RE = re.compile(r"([\u4e00-\u9fa5]{1,2}(?:经理|总监|主管|老师|先生|女士|小姐|工|总))")
_ADDRESS_RE = re.compile(r"([\u4e00-\u9fa5]{2,}(?:省|市|区|县)[\u4e00-\u9fa5A-Za-z0-9\-号路街道镇村室栋楼单元]{2,})")


def _trim_value(value: str) -> str:
    value = value.strip()
    m = _STOP_RE.search(value)
    if m:
        value = value[: m.start()]
    return value.strip(" \t,，;；|、。").strip()


def _label_search(text: str, labels: list[str], *, colon_required: bool = True) -> tuple[str, int, int, str] | None:
    sep = r"\s*[:：]\s*" if colon_required else r"\s*[:：]?\s*"
    pattern = r"(?:" + "|".join(re.escape(x) for x in labels) + r")" + sep + r"(.+)"
    m = re.search(pattern, text)
    if not m:
        return None
    raw = _trim_value(m.group(1))
    if not raw:
        return None
    start = m.start(1)
    end = start + len(raw)
    return raw, start, end, m.group(0)[: m.start(1) - m.start(0)]


def _candidate(value: str, confidence: str, source: str, start: int, end: int, label: str = "") -> dict[str, Any]:
    return {"value": value, "confidence": confidence, "source": source, "span": [start, end], "label": label}


def _dedupe_candidates(cands: list[dict[str, Any]], normalizer=None) -> list[dict[str, Any]]:
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for c in cands:
        v = c.get("value", "")
        key = normalizer(v) if normalizer else str(v)
        if key in seen:
            continue
        seen.add(key)
        out.append(c)
    return out


def extract_customer_fields(raw_text: str) -> dict[str, Any]:
    """规则解析客户录入文本；只接受有原文证据的匹配，不猜测电话/USCC。"""
    text = (raw_text or "").replace("\r\n", "\n").replace("\r", "\n")
    warnings: list[str] = []
    fields: dict[str, dict[str, Any]] = {}
    cands: dict[str, list[dict[str, Any]]] = {k: [] for k in ("name", "uscc", "contact_name", "phone", "email", "address")}
    labeled_sources: dict[str, str] = {}

    def add(field: str, value: str, confidence: str, start: int, end: int, label: str = "") -> None:
        if not value:
            return
        snippet = text[start:end].strip() if 0 <= start < end <= len(text) else value
        cands[field].append(_candidate(value, confidence, snippet, start, end, label))

    # 1) 显式标签
    for field, labels in (
        ("name", ["客户名称", "公司名称", "单位名称", "企业名称"]),
        ("contact_name", ["联系人姓名", "联系人", "姓名"]),
        ("uscc", ["统一社会信用代码", "社会信用代码", "信用代码", "税号"]),
        ("email", ["电子邮箱", "邮箱", "Email", "E-mail"]),
        ("address", ["公司地址", "联系地址", "地址"]),
    ):
        hit = _label_search(text, labels, colon_required=(field != "contact_name"))
        if hit:
            value, start, end, label = hit
            if field == "uscc":
                norm = normalize_uscc(value)
                if validate_uscc(norm):
                    add(field, norm, "high", start, end, label)
                    labeled_sources[field] = "high"
                else:
                    warnings.append("统一社会信用代码格式或校验位错误，已忽略该字段，请人工核对")
                    labeled_sources[field] = "invalid"
            elif field == "email":
                if validate_email(value):
                    add(field, value.strip().lower(), "high", start, end, label)
                else:
                    warnings.append("邮箱格式无法识别，已留空，请手动补全")
            elif field == "address":
                add(field, value, "high", start, end, label)
            elif field == "contact_name":
                # “联系人王工 13800001234” / “联系人：王工（采购）” -> 取姓名部分
                m_name = re.match(r"^([\u4e00-\u9fa5A-Za-z·]{1,12})(?=$|[\s0-9+（(,，;；/])", value.strip())
                name_val = m_name.group(1) if m_name else re.sub(r"\s+", "", value)
                if 1 <= len(name_val) <= 12:
                    add(field, name_val, "high", start, end, label)
                else:
                    warnings.append("联系人姓名无法确认，已留空，请手动补全")
            else:
                add(field, value, "high", start, end, label)
    # 电话标签需匹配号码本身，避免把“电话：联系不上”等文本当成号码
    phone_hit = re.search(
        r"(?:联系电话|手机号码|手机号|电话|手机|Tel|TEL|Phone|phone)\s*[:：]\s*([+0-9][0-9\-\s()]{5,24})", text
    )
    if phone_hit:
        raw = _trim_value(phone_hit.group(1))
        raw = re.split(r"\s{2,}", raw)[0].strip()
        if raw and validate_phone(raw):
            start = phone_hit.start(1)
            add("phone", raw, "high", start, start + len(raw), "电话")
            labeled_sources["phone"] = "high"
        else:
            warnings.append("电话格式无法识别，已留空，请手动补全")
            labeled_sources["phone"] = "invalid"

    # 2) 回退模式（仅在无显式标签命中时使用）
    consumed_uscc: list[str] = []
    if not cands["uscc"]:
        for m in _USCC_RE.finditer(text.upper()):
            code = m.group(1)
            if validate_uscc(code) and code not in consumed_uscc:
                consumed_uscc.append(code)
                add("uscc", code, "medium", m.start(1), m.end(1), "回退识别")
        if not cands["uscc"] and labeled_sources.get("uscc") != "invalid":
            # 文本中出现 18 位疑似代码但校验失败 -> 明确警告，不采信
            for m in _USCC_RE.finditer(text.upper()):
                code = m.group(1)
                if not validate_uscc(code):
                    warnings.append("统一社会信用代码格式或校验位错误，已忽略该字段，请人工核对")
                    break
    else:
        consumed_uscc = [cands["uscc"][0]["value"]]
    stripped = text
    for code in consumed_uscc:
        # 避免 USCC 中的连续数字被误认为电话；仅用于回退电话识别
        stripped = stripped.replace(code, " " * len(code))

    if not cands["name"]:
        for m in _COMPANY_SUFFIX_RE.finditer(stripped):
            value = m.group(0).strip()
            for pref in ("我们是", "我司", "本公司", "客户是", "公司是", "客户"):
                if value.startswith(pref) and len(value) > len(pref) + 2:
                    value = value[len(pref):]
            if 2 <= len(value) <= 60:
                start = text.find(value)
                add("name", value, "medium", start if start >= 0 else m.start(), (start if start >= 0 else m.start()) + len(value), "回退识别")
                break

    if not cands["contact_name"]:
        for m in _CONTACT_NAME_RE.finditer(stripped):
            value = m.group(1)
            # 排除“总经理/经理/总监”等职位词误识别
            if value in {"总经理", "副总经理", "经理", "总监", "总工", "厂长"}:
                continue
            add("contact_name", value, "medium", m.start(1), m.end(1), "回退识别")
            break

    # 回退电话识别始终执行（与显式标签去重合并），使文本中多个号码能并列暴露为冲突
    for regex in (_PHONE_MOBILE_RE, _PHONE_LANDLINE_RE):
        for m in regex.finditer(stripped):
            raw = m.group(1).strip()
            if validate_phone(raw):
                add("phone", raw, "medium", m.start(1), m.end(1), "回退识别")

    if not cands["email"]:
        for m in _EMAIL_RE.finditer(stripped):
            add("email", m.group(1).lower(), "medium", m.start(1), m.end(1), "回退识别")
            break

    if not cands["address"]:
        for m in _ADDRESS_RE.finditer(stripped):
            add("address", m.group(1), "low", m.start(1), m.end(1), "回退识别")
            break

    # 3) 去重/冲突
    conflicts: list[dict[str, Any]] = []
    for field in ("name", "uscc", "contact_name", "phone", "email", "address"):
        norm = normalize_uscc if field == "uscc" else (lambda v: re.sub(r"\D", "", v) if field == "phone" else (lambda v: v.lower()))
        items = _dedupe_candidates(cands[field], norm)
        if items:
            chosen = dict(items[0])
            if len(items) > 1:
                chosen["confidence"] = "low"
                conflicts.append(
                    {
                        "field": field,
                        "values": [{"value": it["value"], "confidence": it["confidence"], "source": it["source"], "span": it.get("span")} for it in items],
                        "message": f"{field} 存在多个候选值，请人工选择确认",
                    }
                )
            fields[field] = chosen

    if conflicts:
        warnings.append("部分字段存在多个候选值，已标记冲突，请人工选择确认")
    if not text.strip():
        warnings.append("未识别到可用文本，请粘贴文字或上传清晰截图")
    elif not fields:
        warnings.append("未识别到可确认的字段，请粘贴文字或手动补全")

    missing_fields = [f for f in ("name", "uscc", "contact_name", "phone", "email", "address") if f not in fields]
    for f in missing_fields:
        if f == "uscc" and labeled_sources.get("uscc") == "invalid":
            continue
        if f == "phone" and labeled_sources.get("phone") == "invalid":
            continue
    preview_contact: dict[str, Any] | None = None
    contact_name = fields.get("contact_name", {}).get("value", "")
    phone = fields.get("phone", {}).get("value", "")
    email = fields.get("email", {}).get("value", "")
    if contact_name or phone or email:
        preview_contact = {
            "name": contact_name,
            "role": "",
            "phone": phone,
            "email": email,
            "is_primary": True,
        }
    preview = {
        "name": fields.get("name", {}).get("value", ""),
        "uscc": fields.get("uscc", {}).get("value", ""),
        "address": fields.get("address", {}).get("value", ""),
        "industry": "",
        "region": "",
        "contacts": [preview_contact] if preview_contact else [],
    }
    return {
        "fields": fields,
        "missing_fields": missing_fields,
        "conflicts": conflicts,
        "warnings": warnings,
        "preview": preview,
    }


def draft_payload(
    raw_text: str,
    *,
    fields: dict[str, Any],
    missing_fields: list[str],
    conflicts: list[dict[str, Any]],
    warnings: list[str],
    preview: dict[str, Any],
) -> dict[str, Any]:
    return {
        "fields": fields,
        "missing_fields": missing_fields,
        "conflicts": conflicts,
        "warnings": warnings,
        "preview": preview,
        "raw_text": raw_text,
        "disclaimer": DRAFT_DISCLAIMER,
    }


def serialize_draft(draft: AssistantDraft, attachments: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    payload = draft.payload_json or {}
    out = {
        "draft_id": draft.id,
        "kind": draft.kind,
        "status": draft.status,
        "fields": payload.get("fields", {}),
        "missing_fields": payload.get("missing_fields", []),
        "conflicts": payload.get("conflicts", []),
        "warnings": payload.get("warnings", []),
        "preview": payload.get("preview", {}),
        "raw_text": payload.get("raw_text", draft.source_text or ""),
        "disclaimer": payload.get("disclaimer", DRAFT_DISCLAIMER),
        "attachments": attachments or [],
        "created_at": _iso(draft.created_at),
    }
    return out
