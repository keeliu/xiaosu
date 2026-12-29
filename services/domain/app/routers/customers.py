"""客户管理路由：客户 360、联系人、跟进、合并/转移/归档、录入助手草稿。"""
from __future__ import annotations

import mimetypes
import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import UserContext, get_current_user, require_admin, require_permission
from ..config import get_settings
from ..db_types import utcnow
from ..deps import get_db
from ..errors import AppError, conflict, forbidden, not_found, validation_error
from ..models import (
    Approval,
    AssistantDraft,
    Attachment,
    Contact,
    Customer,
    FollowUp,
    Notification,
    Requirement,
    User,
)
from ..security import mask_email, mask_phone, mask_uscc, normalize_uscc, sha256_bytes, validate_email, validate_phone, validate_uscc
from ..storage import get_storage
from ..services import customers as svc
from ..services.audit import write_audit

router = APIRouter(prefix="/api/v1", tags=["customers"])

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
TEXT_EXTS = {".txt", ".csv"}
DOC_EXTS = {".pdf", ".docx", ".xlsx", ".xls"}
INTAKE_ALLOWED = IMAGE_EXTS | TEXT_EXTS | DOC_EXTS


# ---------------------------------------------------------------- Schemas
class ContactIn(BaseModel):
    name: str | None = ""
    role: str | None = None
    phone: str | None = None
    email: str | None = None
    is_primary: bool | None = None


class CustomerCreate(BaseModel):
    name: str
    uscc: str
    industry: str | None = None
    region: str | None = None
    owner_id: str | None = None
    source: str | None = None
    notes: str | None = None
    contacts: list[ContactIn]  # 必填；缺省由 pydantic 直接返回 422
    draft_id: str | None = None


class CustomerPatch(BaseModel):
    name: str | None = None
    uscc: str | None = None
    industry: str | None = None
    region: str | None = None
    owner_id: str | None = None
    source: str | None = None
    notes: str | None = None
    expected_version: int | None = None
    version_no: int | None = None


class ArchiveIn(BaseModel):
    reason: str


class MergeIn(BaseModel):
    target_id: str | None = None
    target_customer_id: str | None = None
    reason: str


class TransferIn(BaseModel):
    owner_id: str | None = None
    region: str | None = None
    reason: str


class ContactCreate(BaseModel):
    name: str
    role: str | None = None
    phone: str | None = None
    email: str | None = None
    is_primary: bool | None = None


class ContactPatch(BaseModel):
    name: str | None = None
    role: str | None = None
    phone: str | None = None
    email: str | None = None
    is_primary: bool | None = None
    active: bool | None = None
    new_primary_id: str | None = None
    expected_version: int | None = None


class FollowUpCreate(BaseModel):
    channel: str | None = None
    summary: str
    next_action: str | None = None
    next_action_at: datetime | None = None
    occurred_at: datetime | None = None
    contact_id: str | None = None
    status: str | None = None


class FollowUpPatch(BaseModel):
    summary: str | None = None
    next_action: str | None = None
    next_action_at: datetime | None = None
    status: str | None = None


# ---------------------------------------------------------------- 小工具
def _to_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _require_reason(reason: str | None, field: str = "reason") -> str:
    value = (reason or "").strip()
    if not value:
        raise validation_error("操作原因必填", errors=[{"field": field, "reason": "required", "message": "请填写原因"}])
    if len(value) > 1000:
        raise validation_error("原因过长", errors=[{"field": field, "reason": "too_long"}])
    return value


def _clean(value: str | None) -> str:
    return (value or "").strip()


def _customer_for_user(db: Session, user: UserContext, customer_id: str, *, write: bool = False) -> Customer:
    return svc.get_customer(db, user, customer_id, write=write)


# ================================================================ 客户列表/创建
@router.get("/customers")
def get_customers(
    search: str | None = Query(None, max_length=200),
    status: str | None = Query(None, max_length=30),
    industry: str | None = Query(None, max_length=80),
    region: str | None = Query(None, max_length=80),
    owner_id: str | None = Query(None, max_length=64),
    last_follow_up_from: datetime | None = Query(None),
    last_follow_up_to: datetime | None = Query(None),
    follow_up_status: str | None = Query(None, max_length=20),
    pending_follow_up: bool | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    sort: str = Query("updated_at", max_length=40),
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_permission("customers.read")),
):
    if status and status not in svc.CUSTOMER_STATUS_LABELS:
        raise validation_error("未知的客户状态", errors=[{"field": "status", "reason": "invalid_status"}])
    return svc.list_customers(
        db,
        user,
        search=search,
        status=status,
        industry=industry,
        region=region,
        owner_id=owner_id,
        last_follow_up_from=_to_utc(last_follow_up_from),
        last_follow_up_to=_to_utc(last_follow_up_to),
        follow_up_status=follow_up_status,
        pending_follow_up=pending_follow_up,
        page=page,
        page_size=page_size,
        sort=sort,
    )


@router.post("/customers")
def create_customer(
    body: CustomerCreate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_permission("customers.write")),
):
    errors: list[dict] = []
    name = _clean(body.name)
    if not name:
        errors.append({"field": "name", "reason": "required", "message": "客户名称必填"})
    if len(name) > 200:
        errors.append({"field": "name", "reason": "too_long"})
    uscc = normalize_uscc(body.uscc)
    if not uscc:
        errors.append({"field": "uscc", "reason": "required", "message": "统一社会信用代码必填"})
    elif not validate_uscc(uscc):
        errors.append({"field": "uscc", "reason": "invalid_uscc", "message": "信用代码需为 18 位且校验位正确"})
    if not body.contacts:
        errors.append({"field": "contacts", "reason": "required", "message": "至少需要一位联系人"})
    primary_flags = 0
    for idx, contact in enumerate(body.contacts):
        errors.extend(svc.validate_contact_payload(contact.model_dump(), prefix=f"contacts[{idx}]"))
        if contact.is_primary:
            primary_flags += 1
    if primary_flags > 1:
        errors.append({"field": "contacts", "reason": "multiple_primary", "message": "有且仅能有一位主联系人"})
    owner_id = _clean(body.owner_id) or user.id
    if user.role == "sales" and owner_id != user.id:
        raise forbidden("销售只能创建归属自己的客户")
    if errors:
        raise validation_error("客户信息校验失败", errors=errors)
    svc.validate_owner(db, user.tenant_id, owner_id)

    draft: AssistantDraft | None = None
    if body.draft_id:
        draft = db.scalar(
            select(AssistantDraft).where(
                AssistantDraft.id == body.draft_id,
                AssistantDraft.tenant_id == user.tenant_id,
                AssistantDraft.kind == "customer",
            ).limit(1)
        )
        if draft is None:
            raise not_found("录入草稿", body.draft_id)
        if draft.created_by and draft.created_by != user.id and not user.is_admin:
            raise forbidden("无权确认他人的录入草稿")
        if draft.status != "pending":
            raise conflict("DRAFT_ALREADY_CONFIRMED", "该录入草稿已确认或已失效，不能重复创建客户")

    existing = svc.find_duplicate_uscc(db, user.tenant_id, uscc)
    if existing is not None:
        raise svc.duplicate_uscc_error(existing)

    customer = Customer(
        tenant_id=user.tenant_id,
        name=name,
        uscc=uscc,
        industry=_clean(body.industry),
        region=_clean(body.region),
        owner_id=owner_id,
        source=_clean(body.source),
        notes=_clean(body.notes),
        status="active",
        version_no=1,
        created_by=user.id,
        updated_by=user.id,
    )
    db.add(customer)
    db.flush()

    created_contacts: list[Contact] = []
    has_primary = any(bool(c.is_primary) for c in body.contacts)
    for idx, contact in enumerate(body.contacts):
        is_primary = bool(contact.is_primary) if has_primary else (idx == 0)
        row = Contact(
            tenant_id=user.tenant_id,
            customer_id=customer.id,
            name=_clean(contact.name),
            role=_clean(contact.role),
            phone=_clean(contact.phone),
            email=_clean(contact.email).lower(),
            is_primary=is_primary,
            active=True,
        )
        db.add(row)
        created_contacts.append(row)
    db.flush()

    if draft is not None:
        draft.status = "confirmed"
        draft.confirmed_customer_id = customer.id

    svc.audit(
        db,
        user,
        action="customer.created",
        object_id=customer.id,
        version=customer.version_no,
        summary=f"新增客户：{customer.name}",
        detail={
            "before": None,
            "after": svc._masked_customer_snapshot(customer),
            "contacts": [svc._masked_contact_snapshot(c) for c in created_contacts],
            "draft_id": draft.id if draft is not None else None,
            "source": "assistant_draft_confirmed" if draft is not None else "form",
        },
    )
    if draft is not None:
        svc.audit(
            db,
            user,
            action="assistant.customer_draft_confirmed",
            object_type="assistant_draft",
            object_id=draft.id,
            summary="录入草稿经用户确认后创建客户",
            detail={"draft_id": draft.id, "customer_id": customer.id, "customer_name": customer.name},
        )
    db.commit()
    db.refresh(customer)
    return svc.build_customer_detail(db, user, customer)


# ================================================================ 客户详情/编辑
@router.get("/customers/{customer_id}")
def get_customer_detail(
    customer_id: str,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_permission("customers.read")),
):
    customer = _customer_for_user(db, user, customer_id)
    return svc.build_customer_detail(db, user, customer)


@router.patch("/customers/{customer_id}")
def patch_customer(
    customer_id: str,
    body: CustomerPatch,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_permission("customers.write")),
):
    customer = _customer_for_user(db, user, customer_id, write=True)
    data = body.model_dump(exclude_unset=True)
    expected = data.pop("expected_version", None)
    version_alias = data.pop("version_no", None)
    if expected is None:
        expected = version_alias
    if expected is not None and int(expected) != customer.version_no:
        raise conflict(
            "VERSION_CONFLICT",
            "客户信息已被其他用户更新，请刷新后重试",
            errors=[{"field": "version_no", "current": customer.version_no}],
        )
    before = svc._masked_customer_snapshot(customer)
    errors: list[dict] = []
    if "name" in data:
        name = _clean(data["name"])
        if not name:
            errors.append({"field": "name", "reason": "required", "message": "客户名称必填"})
        elif len(name) > 200:
            errors.append({"field": "name", "reason": "too_long"})
        else:
            customer.name = name
    if "uscc" in data:
        uscc = normalize_uscc(data["uscc"])
        if not uscc:
            errors.append({"field": "uscc", "reason": "required"})
        elif not validate_uscc(uscc):
            errors.append({"field": "uscc", "reason": "invalid_uscc", "message": "信用代码需为 18 位且校验位正确"})
        elif uscc != customer.uscc:
            existing = svc.find_duplicate_uscc(db, user.tenant_id, uscc, exclude_id=customer.id)
            if existing is not None:
                raise svc.duplicate_uscc_error(existing)
            customer.uscc = uscc
    if "owner_id" in data:
        owner_id = _clean(data["owner_id"]) or None
        if user.role == "sales" and owner_id != customer.owner_id:
            errors.append({"field": "owner_id", "reason": "forbidden", "message": "负责人变更请通过客户转移流程提交审批"})
        else:
            svc.validate_owner(db, user.tenant_id, owner_id)
            customer.owner_id = owner_id
    for field in ("industry", "region", "source", "notes"):
        if field in data:
            value = _clean(data[field])
            if len(value) > 4000 and field == "notes":
                errors.append({"field": field, "reason": "too_long"})
            else:
                setattr(customer, field, value)
    if errors:
        db.rollback()
        raise validation_error("客户信息校验失败", errors=errors)

    customer.version_no = (customer.version_no or 1) + 1
    customer.updated_by = user.id
    customer.updated_at = utcnow()
    svc.audit(
        db,
        user,
        action="customer.updated",
        object_id=customer.id,
        version=customer.version_no,
        summary=f"编辑客户：{customer.name}",
        detail={"before": before, "after": svc._masked_customer_snapshot(customer)},
    )
    db.commit()
    db.refresh(customer)
    return svc.build_customer_detail(db, user, customer)


# ================================================================ 归档
@router.post("/customers/{customer_id}/archive")
def archive_customer(
    customer_id: str,
    body: ArchiveIn,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_permission("customers.archive")),
):
    reason = _require_reason(body.reason)
    customer = _customer_for_user(db, user, customer_id, write=True)
    before = svc._masked_customer_snapshot(customer)
    customer.status = "archived"
    customer.version_no = (customer.version_no or 1) + 1
    customer.updated_by = user.id
    customer.updated_at = utcnow()
    svc.audit(
        db,
        user,
        action="customer.archived",
        object_id=customer.id,
        version=customer.version_no,
        summary=f"归档客户：{customer.name}",
        detail={
            "reason": reason,
            "before": before,
            "after": svc._masked_customer_snapshot(customer),
            "confirmation": {"confirmed": True, "operator_id": user.id, "operator_name": user.name},
        },
    )
    db.commit()
    db.refresh(customer)
    return svc.build_customer_detail(db, user, customer)


# ================================================================ 合并
@router.post("/customers/{customer_id}/merge")
def merge_customer(
    customer_id: str,
    body: MergeIn,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_admin()),
):
    reason = _require_reason(body.reason)
    target_id = _clean(body.target_id) or _clean(body.target_customer_id)
    if not target_id:
        raise validation_error("请选择合并目标客户", errors=[{"field": "target_id", "reason": "required"}])
    source = db.scalar(
        select(Customer).where(Customer.id == customer_id, Customer.tenant_id == user.tenant_id).limit(1)
    )
    if source is None:
        raise not_found("客户", customer_id)
    if source.status == "merged":
        raise conflict("CUSTOMER_ARCHIVED", "该客户已被合并，不能再次合并", errors=[{"field": "status", "reason": "merged"}])
    if source.status == "archived":
        raise conflict("CUSTOMER_ARCHIVED", "已归档客户为只读，不能合并", errors=[{"field": "status", "reason": "archived"}])
    if target_id == source.id:
        raise validation_error("不能将客户合并到自身", errors=[{"field": "target_id", "reason": "self_merge"}])
    target = db.scalar(
        select(Customer).where(Customer.id == target_id, Customer.tenant_id == user.tenant_id).limit(1)
    )
    if target is None:
        raise not_found("目标客户", target_id)
    if target.status not in ("active", "draft"):
        raise conflict(
            "INVALID_MERGE_TARGET",
            "目标客户必须为有效或草稿状态，不能是已归档或已合并客户",
            errors=[{"field": "target_id", "reason": "invalid_target_status", "status": target.status}],
        )

    source_before = svc._masked_customer_snapshot(source)
    target_before = svc._masked_customer_snapshot(target)
    now = utcnow()

    source_contacts = list(
        db.scalars(select(Contact).where(Contact.customer_id == source.id, Contact.tenant_id == user.tenant_id)).all()
    )
    target_contacts = list(
        db.scalars(select(Contact).where(Contact.customer_id == target.id, Contact.tenant_id == user.tenant_id)).all()
    )
    # 目标已有有效主联系人则迁移的联系人全部置为非主；否则优先让来源主联系人成为新主联系人
    target_has_primary = any(c.active and c.is_primary for c in target_contacts)
    moved_primary: Contact | None = None
    if not target_has_primary:
        moved_primary = next((c for c in source_contacts if c.active and c.is_primary), None) or next(
            (c for c in source_contacts if c.active), None
        )
    for c in source_contacts:
        c.customer_id = target.id
        c.is_primary = bool(c.active and c is moved_primary)
    if moved_primary is not None:
        for c in target_contacts:
            if c.active:
                c.is_primary = False
    # 保证目标有且仅有一位有效主联系人
    all_target_contacts = target_contacts + source_contacts
    active_contacts = [c for c in all_target_contacts if c.active]
    if active_contacts and not any(c.is_primary for c in active_contacts):
        active_contacts[0].is_primary = True
    for c in all_target_contacts:
        if not c.active:
            c.is_primary = False
    primaries = [c for c in all_target_contacts if c.active and c.is_primary]
    for c in primaries[1:]:
        c.is_primary = False

    follow_ups = list(
        db.scalars(select(FollowUp).where(FollowUp.customer_id == source.id, FollowUp.tenant_id == user.tenant_id)).all()
    )
    for f in follow_ups:
        f.customer_id = target.id
    requirements = list(
        db.scalars(select(Requirement).where(Requirement.customer_id == source.id, Requirement.tenant_id == user.tenant_id)).all()
    )
    for r in requirements:
        r.customer_id = target.id
    drafts = list(
        db.scalars(
            select(AssistantDraft).where(
                AssistantDraft.confirmed_customer_id == source.id, AssistantDraft.tenant_id == user.tenant_id
            )
        ).all()
    )
    for d in drafts:
        d.confirmed_customer_id = target.id

    source.status = "merged"
    source.merged_into_id = target.id
    source.version_no = (source.version_no or 1) + 1
    source.updated_by = user.id
    source.updated_at = now
    target.version_no = (target.version_no or 1) + 1
    target.updated_by = user.id
    target.updated_at = now

    moved_info = {
        "contacts": len(source_contacts),
        "follow_ups": len(follow_ups),
        "requirements": len(requirements),
        "drafts": len(drafts),
    }
    svc.audit(
        db,
        user,
        action="customer.merged",
        object_id=source.id,
        version=source.version_no,
        summary=f"客户合并（被合并方）：{source.name} → {target.name}",
        detail={
            "role": "source",
            "reason": reason,
            "target_id": target.id,
            "target_name": target.name,
            "before": source_before,
            "after": svc._masked_customer_snapshot(source),
            "moved": moved_info,
            "confirmation": {"confirmed": True, "operator_id": user.id, "operator_name": user.name},
        },
    )
    svc.audit(
        db,
        user,
        action="customer.merged",
        object_id=target.id,
        version=target.version_no,
        summary=f"客户合并（主档）：接收 {source.name}",
        detail={
            "role": "target",
            "reason": reason,
            "source_id": source.id,
            "source_name": source.name,
            "before": target_before,
            "after": svc._masked_customer_snapshot(target),
            "moved": moved_info,
            "confirmation": {"confirmed": True, "operator_id": user.id, "operator_name": user.name},
        },
    )
    db.commit()
    db.refresh(target)
    db.refresh(source)
    merged_from = {
        "id": source.id,
        "name": source.name,
        "uscc_masked": mask_uscc(source.uscc),
        "reason": reason,
        "merged_at": now.isoformat(),
        "operator_id": user.id,
        "operator_name": user.name,
    }
    return svc.build_customer_detail(db, user, target, merged_from=merged_from)


# ================================================================ 转移
@router.post("/customers/{customer_id}/transfer")
def transfer_customer(
    customer_id: str,
    body: TransferIn,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_permission("customers.transfer")),
):
    reason = _require_reason(body.reason)
    customer = _customer_for_user(db, user, customer_id, write=True)
    owners = {u.id: u.name for u in db.scalars(select(User).where(User.tenant_id == user.tenant_id)).all()}
    new_owner_id = _clean(body.owner_id) or customer.owner_id
    new_region = customer.region if body.region is None else _clean(body.region)
    if body.owner_id is None and body.region is None:
        raise validation_error("请提交负责人或区域的变更", errors=[{"field": "owner_id", "reason": "required"}])
    if new_owner_id != customer.owner_id:
        svc.validate_owner(db, user.tenant_id, new_owner_id)
    if new_owner_id == customer.owner_id and new_region == customer.region:
        raise validation_error("负责人与区域均未发生变化", errors=[{"field": "owner_id", "reason": "no_change"}])
    before = {
        "owner_id": customer.owner_id,
        "owner_name": owners.get(customer.owner_id or "", ""),
        "region": customer.region,
    }
    requested = {
        "owner_id": new_owner_id,
        "owner_name": owners.get(new_owner_id or "", ""),
        "region": new_region,
    }

    if user.is_admin:
        customer.owner_id = new_owner_id
        customer.region = new_region
        customer.version_no = (customer.version_no or 1) + 1
        customer.updated_by = user.id
        customer.updated_at = utcnow()
        svc.audit(
            db,
            user,
            action="customer.transferred",
            object_id=customer.id,
            version=customer.version_no,
            summary=f"客户转移生效（管理员直接生效）：{customer.name}",
            detail={"reason": reason, "before": before, "after": requested, "mode": "direct"},
        )
        db.commit()
        db.refresh(customer)
        return {"status": "applied", "customer": svc.build_customer_detail(db, user, customer), "approval_id": None}

    # 非管理员：仅创建待审批记录，不修改客户
    approval = Approval(
        tenant_id=user.tenant_id,
        target_type="customer",
        target_id=customer.id,
        target_version=str(customer.version_no),
        gate="TRANSFER",
        decision="pending",
        actor_id=user.id,
        actor_role=user.role,
        comment=(
            f"{reason}\n变更内容：负责人 {before['owner_name'] or before['owner_id'] or '未分配'} → "
            f"{requested['owner_name'] or requested['owner_id'] or '未分配'}；区域 {before['region'] or '-'} → {requested['region'] or '-'}"
        ),
    )
    db.add(approval)
    db.flush()
    admins = db.scalars(
        select(User).where(User.tenant_id == user.tenant_id, User.role == "admin", User.active.is_(True))
    ).all()
    for admin_user in admins:
        db.add(
            Notification(
                tenant_id=user.tenant_id,
                user_id=admin_user.id,
                title="客户转移待审批",
                body=f"{user.name} 申请将客户「{customer.name}」的负责人/区域转移；原因：{reason}",
                link=f"/customers/{customer.id}",
                category="approval",
            )
        )
    svc.audit(
        db,
        user,
        action="customer.transfer_requested",
        object_id=customer.id,
        version=customer.version_no,
        summary=f"提交客户转移申请：{customer.name}",
        detail={
            "reason": reason,
            "before": before,
            "requested": requested,
            "approval_id": approval.id,
            "mode": "approval_required",
            "status": "pending",
        },
    )
    db.commit()
    return {
        "status": "pending",
        "approval_id": approval.id,
        "message": "转移申请已提交，等待管理员审批；审批通过前客户归属与权限保持不变",
        "before": before,
        "requested": requested,
    }


# ================================================================ 联系人
@router.post("/customers/{customer_id}/contacts")
def create_contact(
    customer_id: str,
    body: ContactCreate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_permission("customers.write")),
):
    customer = _customer_for_user(db, user, customer_id, write=True)
    errors = svc.validate_contact_payload(body.model_dump(), prefix="contacts[0]")
    if errors:
        raise validation_error("联系人信息校验失败", errors=errors)
    all_contacts = list(
        db.scalars(select(Contact).where(Contact.customer_id == customer.id, Contact.tenant_id == user.tenant_id)).all()
    )
    active_contacts = [c for c in all_contacts if c.active]
    if body.is_primary:
        for c in all_contacts:
            c.is_primary = False
        is_primary = True
    else:
        is_primary = not any(c.is_primary for c in active_contacts)
    contact = Contact(
        tenant_id=user.tenant_id,
        customer_id=customer.id,
        name=_clean(body.name),
        role=_clean(body.role),
        phone=_clean(body.phone),
        email=_clean(body.email).lower(),
        is_primary=is_primary,
        active=True,
    )
    db.add(contact)
    db.flush()
    _touch_customer(customer)
    svc.audit(
        db,
        user,
        action="contact.created",
        object_type="contact",
        object_id=contact.id,
        summary=f"新增联系人：{contact.name}",
        detail={"customer_id": customer.id, "before": None, "after": svc._masked_contact_snapshot(contact)},
    )
    db.commit()
    db.refresh(contact)
    return svc.serialize_contact(contact, user)


@router.patch("/contacts/{contact_id}")
def patch_contact(
    contact_id: str,
    body: ContactPatch,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_permission("customers.write")),
):
    contact, customer = svc.get_contact_for_user(db, user, contact_id, write=True)
    data = body.model_dump(exclude_unset=True)
    data.pop("expected_version", None)
    new_primary_id = data.pop("new_primary_id", None)
    updates = svc.normalize_contact_fields(data)
    before = svc._masked_contact_snapshot(contact)
    before_primary = bool(contact.is_primary and contact.active)
    for field, value in updates.items():
        setattr(contact, field, value)

    errors: list[dict] = []
    if not _clean(contact.name):
        errors.append({"field": "name", "reason": "required", "message": "联系人姓名必填"})
    if not _clean(contact.phone) and not _clean(contact.email):
        errors.append({"field": "contact", "reason": "required", "message": "联系人至少需要电话或邮箱之一"})
    if contact.phone and not validate_phone(contact.phone):
        errors.append({"field": "phone", "reason": "invalid_phone", "message": "电话号码格式不正确"})
    if contact.email and not validate_email(contact.email):
        errors.append({"field": "email", "reason": "invalid_email", "message": "邮箱格式不正确"})
    if len(contact.name or "") > 120:
        errors.append({"field": "name", "reason": "too_long"})
    if len(contact.role or "") > 80:
        errors.append({"field": "role", "reason": "too_long"})
    if errors:
        db.rollback()
        raise validation_error("联系人信息校验失败", errors=errors)

    contacts = list(
        db.scalars(select(Contact).where(Contact.customer_id == customer.id, Contact.tenant_id == user.tenant_id)).all()
    )
    others_active = [c for c in contacts if c.active and c.id != contact.id]
    chosen: Contact | None = None
    if new_primary_id:
        if new_primary_id == contact.id:
            if not contact.active:
                db.rollback()
                raise validation_error(
                    "停用当前联系人时不能将其指定为主联系人",
                    errors=[{"field": "new_primary_id", "reason": "inactive"}],
                )
            chosen = contact
        else:
            new_primary = next((c for c in contacts if c.id == new_primary_id), None)
            if new_primary is None:
                db.rollback()
                raise validation_error("指定的新主联系人不存在", errors=[{"field": "new_primary_id", "reason": "not_found"}])
            if not new_primary.active:
                db.rollback()
                raise validation_error("指定的新主联系人已停用", errors=[{"field": "new_primary_id", "reason": "inactive"}])
            chosen = new_primary
    elif not contact.active and before_primary and others_active:
        # 停用主联系人且仍有其他有效联系人：必须先指定新的主联系人
        db.rollback()
        raise conflict(
            "PRIMARY_REQUIRED",
            "停用主联系人前请先指定新的主联系人",
            errors=[{"field": "new_primary_id", "reason": "required", "message": "请指定新的主联系人"}],
        )

    active_contacts = [c for c in contacts if c.active]
    if not active_contacts:
        db.rollback()
        raise conflict(
            "LAST_CONTACT",
            "客户必须至少保留一位有效联系人，不能停用最后一位有效联系人",
            errors=[{"field": "active", "reason": "last_active_contact"}],
        )
    if chosen is None:
        if contact.active and contact.is_primary:
            chosen = contact
        else:
            chosen = next((c for c in active_contacts if c.is_primary and c.id != contact.id), None)
        if chosen is None:
            chosen = contact if contact.active else active_contacts[0]
    for c in contacts:
        c.is_primary = bool(c.active and c.id == chosen.id)

    _touch_customer(customer)
    svc.audit(
        db,
        user,
        action="contact.updated",
        object_type="contact",
        object_id=contact.id,
        summary=f"编辑联系人：{contact.name}",
        detail={
            "customer_id": customer.id,
            "before": before,
            "after": svc._masked_contact_snapshot(contact),
            "new_primary_id": chosen.id if chosen is not None else None,
        },
    )
    db.commit()
    db.refresh(contact)
    return svc.serialize_contact(contact, user)


# ================================================================ 跟进
@router.post("/customers/{customer_id}/follow-ups")
def create_follow_up(
    customer_id: str,
    body: FollowUpCreate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_permission("customers.write")),
):
    customer = _customer_for_user(db, user, customer_id, write=True)
    summary = _clean(body.summary)
    errors: list[dict] = []
    if not summary:
        errors.append({"field": "summary", "reason": "required", "message": "跟进摘要必填"})
    status = _clean(body.status) or ("pending" if body.next_action_at is not None else "recorded")
    if status not in svc.FOLLOW_UP_STATUSES:
        errors.append({"field": "status", "reason": "invalid_status", "message": "跟进状态仅支持 recorded/pending/done"})
    contact_name = ""
    if body.contact_id:
        contact = db.scalar(
            select(Contact).where(
                Contact.id == body.contact_id, Contact.customer_id == customer.id, Contact.tenant_id == user.tenant_id
            ).limit(1)
        )
        if contact is None:
            errors.append({"field": "contact_id", "reason": "not_belongs_to_customer", "message": "联系人不属于该客户"})
        else:
            contact_name = contact.name
    if errors:
        raise validation_error("跟进记录校验失败", errors=errors)
    occurred_at = _to_utc(body.occurred_at) or utcnow()
    row = FollowUp(
        tenant_id=user.tenant_id,
        customer_id=customer.id,
        contact_id=body.contact_id or None,
        channel=_clean(body.channel) or "电话",
        summary=summary[:4000],
        next_action=_clean(body.next_action),
        next_action_at=_to_utc(body.next_action_at),
        occurred_at=occurred_at,
        status=status,
        created_by=user.id,
    )
    db.add(row)
    db.flush()
    _touch_customer(customer)
    svc.audit(
        db,
        user,
        action="follow_up.created",
        object_type="follow_up",
        object_id=row.id,
        summary=f"新增跟进记录：{customer.name}",
        detail={
            "customer_id": customer.id,
            "after": {
                "id": row.id,
                "channel": row.channel,
                "summary": row.summary,
                "next_action": row.next_action,
                "next_action_at": row.next_action_at.isoformat() if row.next_action_at else None,
                "occurred_at": row.occurred_at.isoformat(),
                "status": row.status,
                "contact_id": row.contact_id,
            },
        },
    )
    db.commit()
    db.refresh(row)
    return svc.serialize_follow_up(row, contact_name=contact_name, created_by_name=user.name)


@router.patch("/follow-ups/{follow_up_id}")
def patch_follow_up(
    follow_up_id: str,
    body: FollowUpPatch,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_permission("customers.write")),
):
    row, customer = svc.get_follow_up_for_user(db, user, follow_up_id, write=True)
    data = body.model_dump(exclude_unset=True)
    before = {
        "summary": row.summary,
        "next_action": row.next_action,
        "next_action_at": row.next_action_at.isoformat() if row.next_action_at else None,
        "status": row.status,
    }
    errors: list[dict] = []
    if "summary" in data:
        summary = _clean(data["summary"])
        if not summary:
            errors.append({"field": "summary", "reason": "required", "message": "跟进摘要必填"})
        else:
            row.summary = summary[:4000]
    if "next_action" in data:
        row.next_action = _clean(data["next_action"])
    if "next_action_at" in data:
        row.next_action_at = _to_utc(data["next_action_at"])
    if "status" in data:
        status = _clean(data["status"])
        if status not in svc.FOLLOW_UP_STATUSES:
            errors.append({"field": "status", "reason": "invalid_status", "message": "跟进状态仅支持 recorded/pending/done"})
        else:
            row.status = status
    if errors:
        db.rollback()
        raise validation_error("跟进记录校验失败", errors=errors)
    row.updated_at = utcnow()
    _touch_customer(customer)
    svc.audit(
        db,
        user,
        action="follow_up.updated",
        object_type="follow_up",
        object_id=row.id,
        summary=f"编辑跟进记录：{customer.name}",
        detail={"customer_id": customer.id, "before": before, "after": {
            "summary": row.summary,
            "next_action": row.next_action,
            "next_action_at": row.next_action_at.isoformat() if row.next_action_at else None,
            "status": row.status,
        }},
    )
    db.commit()
    db.refresh(row)
    contact_name = ""
    if row.contact_id:
        contact = db.get(Contact, row.contact_id)
        contact_name = contact.name if contact is not None else ""
    creator = db.get(User, row.created_by) if row.created_by else None
    return svc.serialize_follow_up(row, contact_name=contact_name, created_by_name=creator.name if creator else "")


# ================================================================ 客户历史需求
@router.get("/customers/{customer_id}/requirements")
def get_customer_requirements(
    customer_id: str,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_permission("customers.read")),
):
    customer = _customer_for_user(db, user, customer_id)
    reqs = db.scalars(
        select(Requirement)
        .where(Requirement.customer_id == customer.id, Requirement.tenant_id == user.tenant_id)
        .order_by(Requirement.updated_at.desc(), Requirement.created_at.desc())
    ).all()
    return [svc.requirement_item_for_customer(db, r) for r in reqs]


def _touch_customer(customer: Customer) -> None:
    customer.updated_at = utcnow()


# ================================================================ 录入助手草稿
def _draft_attachment_response(att: Attachment, content_url: str | None = None) -> dict:
    return {
        "id": att.id,
        "entity_type": att.entity_type,
        "entity_id": att.entity_id,
        "kind": att.kind,
        "original_name": att.original_name,
        "mime": att.mime,
        "size": att.size,
        "sha256": att.sha256,
        "parse_status": att.parse_status,
        "parse_error": att.parse_error,
        "content_url": content_url,
        "created_at": att.created_at.isoformat() if att.created_at else None,
    }


@router.post("/assistant/customer-drafts")
async def create_customer_draft(
    text: str | None = Form(None),
    files: list[UploadFile] | None = File(None),
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_permission("customers.write")),
):
    """解析文本/截图生成客户草稿；只写 assistant_drafts 与附件，不写客户表。"""
    from ..services.requirements import (
        attachment_content_url,
        document_text,
        decode_text_bytes,
    )
    from ..services.images import analyze_image, ocr_image_bytes

    settings = get_settings()
    raw_form_text = (text or "").strip()
    uploads = [u for u in (files or []) if u is not None and (u.filename or "").strip()]
    if not raw_form_text and not uploads:
        raise validation_error(
            "请提供文本或上传截图/文件",
            errors=[{"field": "text", "reason": "required", "message": "至少提供文本或一个文件"}],
        )
    if len(uploads) > 10:
        raise validation_error("单次最多上传 10 个文件", errors=[{"field": "files", "reason": "too_many"}])
    max_bytes = settings.upload_max_mb * 1024 * 1024

    prepared: list[dict] = []
    for upload in uploads:
        original_name = (upload.filename or "file").replace("\\", "/").split("/")[-1]
        ext = "." + original_name.rsplit(".", 1)[-1].lower() if "." in original_name else ""
        if ext not in INTAKE_ALLOWED:
            raise AppError(
                422,
                "UPLOAD_REJECTED",
                f"不支持的文件类型：{original_name}；支持图片 jpg/png/webp、文本 txt/csv 与 pdf/docx/xlsx/xls",
                errors=[{"field": "files", "reason": "unsupported_type", "filename": original_name}],
            )
        data = await upload.read()
        if len(data) > max_bytes:
            raise AppError(
                413,
                "UPLOAD_REJECTED",
                f"文件过大：{original_name}（上限 {settings.upload_max_mb} MB）",
                errors=[{"field": "files", "reason": "too_large", "filename": original_name}],
            )
        if not data:
            raise AppError(
                422,
                "UPLOAD_REJECTED",
                f"文件为空：{original_name}",
                errors=[{"field": "files", "reason": "empty", "filename": original_name}],
            )
        mime = (upload.content_type or "").split(";")[0].strip() or mimetypes.guess_type(original_name)[0] or "application/octet-stream"
        prepared.append({"name": original_name, "ext": ext, "data": data, "mime": mime})

    draft = AssistantDraft(
        tenant_id=user.tenant_id,
        kind="customer",
        payload_json={},
        source_text="",
        attachment_ids_json=[],
        status="pending",
        created_by=user.id,
    )
    db.add(draft)
    db.flush()

    storage = get_storage()
    warnings: list[str] = []
    attachment_payloads: list[dict] = []
    attachment_ids: list[str] = []
    extracted_parts: list[str] = []
    ocr_disabled_warning = svc.OCR_DISABLED_WARNING
    image_count = 0
    for item in prepared:
        original_name, ext, data, mime = item["name"], item["ext"], item["data"], item["mime"]
        stored = storage.save_bytes(data, category="customer_intake", filename=original_name, mime=mime)
        att = Attachment(
            tenant_id=user.tenant_id,
            entity_type="assistant_draft",
            entity_id=draft.id,
            kind="customer_intake",
            original_name=original_name,
            mime=mime,
            size=len(data),
            sha256=sha256_bytes(data),
            object_uri=stored.uri,
            parse_status="parsed",
            parse_error="",
            uploaded_by=user.id,
        )
        if ext in IMAGE_EXTS:
            image_count += 1
            try:
                info = analyze_image(data, original_name)
                quality = info.get("quality", {})
                normalized = info.get("normalized_bytes")
                normalized_mime = info.get("normalized_mime") or "image/png"
                normalized_uri = ""
                if normalized:
                    stored_norm = storage.save_bytes(
                        normalized,
                        category=f"customer_intake/{draft.id}",
                        filename=f"normalized_{original_name.rsplit('.', 1)[0]}.png",
                        mime=normalized_mime,
                    )
                    normalized_uri = stored_norm.uri
                att.image_quality_json = {
                    "quality": quality,
                    "differences": info.get("differences", {}),
                    "normalized_uri": normalized_uri,
                    "normalized_mime": normalized_mime,
                    "note": "归一化派生图仅用于可读性参考，不代表真实色号或材料结论",
                }
                att.parse_status = "parsed" if quality.get("passed", True) else "parsed_with_warnings"
                if not quality.get("passed", True):
                    for w in quality.get("warnings", []) or []:
                        if w not in warnings:
                            warnings.append(w)
            except Exception as exc:
                att.parse_status = "error"
                att.parse_error = f"图片解析失败：{type(exc).__name__}"
                warnings.append(f"图片无法解析：{original_name}")
            ocr_text = ""
            ocr_warning: str | None = None
            try:
                ocr_text, ocr_warning = ocr_image_bytes(data, original_name)
            except Exception as exc:  # OCR 失败不影响草稿生成
                ocr_text, ocr_warning = "", f"截图 OCR 不可用：{type(exc).__name__}"
            if ocr_text:
                att.ocr_text = ocr_text
                att.extracted_text = ocr_text
                extracted_parts.append(ocr_text)
            else:
                if ocr_disabled_warning not in warnings:
                    warnings.append(ocr_disabled_warning)
        else:
            try:
                if ext in TEXT_EXTS:
                    file_text = decode_text_bytes(data)
                else:
                    file_text = document_text(original_name, data)
                att.extracted_text = file_text or ""
                att.parse_status = "parsed"
                if file_text and file_text.strip():
                    extracted_parts.append(file_text)
                else:
                    att.parse_status = "empty"
                    warnings.append(f"文件未解析出可用文本：{original_name}")
            except Exception as exc:
                att.parse_status = "error"
                att.parse_error = f"解析失败：{exc}"[:500]
                warnings.append(f"文件解析失败：{original_name}（{type(exc).__name__}）")
        db.add(att)
        db.flush()
        attachment_ids.append(att.id)
        attachment_payloads.append(
            {
                "att": att,
                "content_url": attachment_content_url(att.id),
            }
        )

    combined = "\n\n".join([part for part in [raw_form_text, *extracted_parts] if part.strip()]).strip()
    parsed = svc.extract_customer_fields(combined)
    all_warnings = list(dict.fromkeys([*warnings, *parsed["warnings"]]))
    payload = svc.draft_payload(
        combined,
        fields=parsed["fields"],
        missing_fields=parsed["missing_fields"],
        conflicts=parsed["conflicts"],
        warnings=all_warnings,
        preview=parsed["preview"],
    )
    draft.source_text = combined
    draft.attachment_ids_json = attachment_ids
    draft.payload_json = payload
    combined_warnings = all_warnings
    if image_count and not any(a["att"].ocr_text for a in attachment_payloads):
        if ocr_disabled_warning not in combined_warnings:
            combined_warnings.append(ocr_disabled_warning)
    draft.payload_json = dict(payload, warnings=combined_warnings)

    svc.audit(
        db,
        user,
        action="assistant.customer_draft_created",
        object_type="assistant_draft",
        object_id=draft.id,
        summary="生成客户录入草稿（未写入客户档案）",
        detail={
            "field_names": sorted(parsed["fields"].keys()),
            "missing_fields": parsed["missing_fields"],
            "conflict_fields": [c.get("field") for c in parsed["conflicts"]],
            "attachment_count": len(attachment_payloads),
            "image_count": image_count,
            "warnings_count": len(combined_warnings),
            "customer_written": False,
        },
    )
    db.commit()
    db.refresh(draft)
    attachments = [_draft_attachment_response(p["att"], p["content_url"]) for p in attachment_payloads]
    return svc.serialize_draft(draft, attachments)
