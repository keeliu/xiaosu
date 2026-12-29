"""SQLAlchemy 2.x 领域模型：PRD 14 张核心表 + 运行时支撑聚合。"""
from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from .db_types import UTCDateTime, utcnow


def new_id() -> str:
    return str(uuid.uuid4())


class Base(DeclarativeBase):
    pass


class CreatedAtMixin:
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)


class TimestampMixin(CreatedAtMixin):
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow, nullable=False)


class TenantMixin:
    tenant_id: Mapped[str] = mapped_column(String(64), default="tenant_demo", nullable=False, index=True)


# ---------------------------------------------------------------- 用户与治理
class User(Base, TenantMixin, TimestampMixin):
    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("tenant_id", "email", name="uq_users_tenant_email"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(200), nullable=False)
    role: Mapped[str] = mapped_column(String(40), nullable=False, default="viewer")
    title: Mapped[str] = mapped_column(String(120), default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class AuditEvent(Base, TenantMixin):
    __tablename__ = "audit_events"
    __table_args__ = (
        Index("ix_audit_tenant_created", "tenant_id", "created_at"),
        Index("ix_audit_object", "object_type", "object_id"),
        Index("ix_audit_trace", "trace_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    actor_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    actor_role: Mapped[str | None] = mapped_column(String(40), nullable=True)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    object_type: Mapped[str] = mapped_column(String(60), nullable=False)
    object_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    object_version: Mapped[str | None] = mapped_column(String(40), nullable=True)
    result: Mapped[str] = mapped_column(String(20), default="success", nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="")
    detail_json: Mapped[dict] = mapped_column(JSON, default=dict)
    trace_id: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)


class Approval(Base, TenantMixin):
    __tablename__ = "approvals"
    __table_args__ = (Index("ix_approvals_target", "target_type", "target_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    target_type: Mapped[str] = mapped_column(String(40), nullable=False)
    target_id: Mapped[str] = mapped_column(String(80), nullable=False)
    target_version: Mapped[str] = mapped_column(String(40), default="")
    gate: Mapped[str] = mapped_column(String(30), nullable=False)
    decision: Mapped[str] = mapped_column(String(20), nullable=False, default="approved")
    actor_id: Mapped[str] = mapped_column(String(64), nullable=False)
    actor_role: Mapped[str] = mapped_column(String(40), nullable=False)
    comment: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)


class Notification(Base, TenantMixin):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_user_unread", "tenant_id", "user_id", "read_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, default="")
    link: Mapped[str] = mapped_column(String(500), default="")
    category: Mapped[str] = mapped_column(String(60), default="general")
    read_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)


class ConnectorConfig(Base, TenantMixin, TimestampMixin):
    __tablename__ = "connector_configs"
    __table_args__ = (UniqueConstraint("tenant_id", "kind", "name", name="uq_connector_kind_name"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    kind: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False, default="default")
    base_url: Mapped[str] = mapped_column(String(500), default="")
    config_json: Mapped[dict] = mapped_column(JSON, default=dict)
    secret_ciphertext: Mapped[str | None] = mapped_column(Text, nullable=True)
    secret_masked: Mapped[str] = mapped_column(String(80), default="")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_test_status: Mapped[str] = mapped_column(String(30), default="unknown")
    last_test_message: Mapped[str] = mapped_column(Text, default="")
    last_tested_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    version_no: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    updated_by: Mapped[str | None] = mapped_column(String(64), nullable=True)


class SystemSetting(Base, TenantMixin, TimestampMixin):
    __tablename__ = "system_settings"
    __table_args__ = (UniqueConstraint("tenant_id", "group_name", name="uq_settings_group"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    group_name: Mapped[str] = mapped_column(String(60), nullable=False)
    settings_json: Mapped[dict] = mapped_column(JSON, default=dict)
    version_no: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    updated_by: Mapped[str | None] = mapped_column(String(64), nullable=True)


class ScheduledJob(Base, TenantMixin, TimestampMixin):
    __tablename__ = "scheduled_jobs"
    __table_args__ = (UniqueConstraint("tenant_id", "code", name="uq_schedule_code"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    code: Mapped[str] = mapped_column(String(80), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    cron: Mapped[str] = mapped_column(String(100), nullable=False)
    timezone: Mapped[str] = mapped_column(String(60), default="Asia/Shanghai")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_run_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    last_status: Mapped[str | None] = mapped_column(String(30), nullable=True)
    last_summary: Mapped[str] = mapped_column(Text, default="")
    next_run_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    retry_limit: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    timeout_seconds: Mapped[int] = mapped_column(Integer, default=300, nullable=False)
    owner_id: Mapped[str | None] = mapped_column(String(64), nullable=True)


class TaskRun(Base, TenantMixin):
    __tablename__ = "task_runs"
    __table_args__ = (Index("ix_taskruns_job_created", "tenant_id", "job_code", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    job_code: Mapped[str] = mapped_column(String(80), nullable=False)
    trigger: Mapped[str] = mapped_column(String(20), default="schedule")
    status: Mapped[str] = mapped_column(String(20), default="queued", nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    summary: Mapped[str] = mapped_column(Text, default="")
    detail_json: Mapped[dict] = mapped_column(JSON, default=dict)
    attempt: Mapped[int] = mapped_column(Integer, default=1)
    dead_letter: Mapped[bool] = mapped_column(Boolean, default=False)
    trace_id: Mapped[str] = mapped_column(String(64), default="")
    requested_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)


class MemoryEntry(Base, TenantMixin, TimestampMixin):
    __tablename__ = "memory_entries"
    __table_args__ = (Index("ix_memory_scope", "tenant_id", "scope", "scope_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    scope: Mapped[str] = mapped_column(String(20), default="requirement")
    scope_id: Mapped[str] = mapped_column(String(80), default="")
    user_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    key: Mapped[str] = mapped_column(String(120), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    source_ref: Mapped[str] = mapped_column(String(300), default="")
    permission: Mapped[str] = mapped_column(String(40), default="project")
    status: Mapped[str] = mapped_column(String(20), default="candidate")
    confirmed_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    superseded_by: Mapped[str | None] = mapped_column(String(36), nullable=True)


class IdempotencyKey(Base):
    __tablename__ = "idempotency_keys"
    __table_args__ = (UniqueConstraint("tenant_id", "key", "method", "path", name="uq_idempotency"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(64), default="tenant_demo", nullable=False)
    key: Mapped[str] = mapped_column(String(200), nullable=False)
    actor_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    method: Mapped[str] = mapped_column(String(10), nullable=False)
    path: Mapped[str] = mapped_column(String(300), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status_code: Mapped[int] = mapped_column(Integer, nullable=False)
    response_json: Mapped[dict | list | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)


# ---------------------------------------------------------------- 客户域
class Customer(Base, TenantMixin, TimestampMixin):
    __tablename__ = "customers"
    __table_args__ = (
        Index("ix_customers_tenant_name", "tenant_id", "name"),
        Index("ix_customers_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    uscc: Mapped[str] = mapped_column(String(18), nullable=False)
    industry: Mapped[str] = mapped_column(String(80), default="")
    region: Mapped[str] = mapped_column(String(80), default="")
    owner_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source: Mapped[str] = mapped_column(String(80), default="")
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)
    merged_into_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    version_no: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    updated_by: Mapped[str | None] = mapped_column(String(64), nullable=True)


class Contact(Base, TenantMixin, TimestampMixin):
    __tablename__ = "contacts"
    __table_args__ = (Index("ix_contacts_customer", "tenant_id", "customer_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    customer_id: Mapped[str] = mapped_column(String(36), ForeignKey("customers.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    role: Mapped[str] = mapped_column(String(80), default="")
    phone: Mapped[str] = mapped_column(String(40), default="")
    email: Mapped[str] = mapped_column(String(200), default="")
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class FollowUp(Base, TenantMixin, TimestampMixin):
    __tablename__ = "follow_ups"
    __table_args__ = (Index("ix_followups_customer", "tenant_id", "customer_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    customer_id: Mapped[str] = mapped_column(String(36), ForeignKey("customers.id"), nullable=False)
    contact_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    channel: Mapped[str] = mapped_column(String(40), default="电话")
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    next_action: Mapped[str] = mapped_column(String(300), default="")
    next_action_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="recorded", nullable=False)
    created_by: Mapped[str | None] = mapped_column(String(64), nullable=True)


class AssistantDraft(Base, TenantMixin, TimestampMixin):
    __tablename__ = "assistant_drafts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    kind: Mapped[str] = mapped_column(String(30), default="customer")
    payload_json: Mapped[dict] = mapped_column(JSON, default=dict)
    source_text: Mapped[str] = mapped_column(Text, default="")
    attachment_ids_json: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    created_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    confirmed_customer_id: Mapped[str | None] = mapped_column(String(36), nullable=True)


# ---------------------------------------------------------------- 需求域
class Requirement(Base, TenantMixin, TimestampMixin):
    __tablename__ = "requirements"
    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_requirement_code"),
        Index("ix_requirements_tenant_updated", "tenant_id", "updated_at"),
        Index("ix_requirements_customer", "tenant_id", "customer_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    customer_id: Mapped[str] = mapped_column(String(36), ForeignKey("customers.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    owner_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="received", nullable=False)
    route_code: Mapped[str | None] = mapped_column(String(10), nullable=True)
    progress: Mapped[int] = mapped_column(Integer, default=0)
    current_baseline_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    latest_scheme_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    active_scheme_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    profile_draft_json: Mapped[dict] = mapped_column(JSON, default=dict)
    error_message: Mapped[str] = mapped_column(Text, default="")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    archived_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)


class RequirementBaseline(Base, TenantMixin):
    __tablename__ = "requirement_baselines"
    __table_args__ = (
        UniqueConstraint("requirement_id", "version_no", name="uq_baseline_version"),
        Index("ix_baselines_requirement", "requirement_id", "is_current"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    requirement_id: Mapped[str] = mapped_column(String(36), ForeignKey("requirements.id"), nullable=False)
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    profile_json: Mapped[dict] = mapped_column(JSON, default=dict)
    weight_json: Mapped[dict] = mapped_column(JSON, default=dict)
    change_reason: Mapped[str] = mapped_column(Text, default="")
    schema_version: Mapped[str] = mapped_column(String(20), default="1.0")
    confirmed_by: Mapped[str] = mapped_column(String(64), nullable=False)
    confirmed_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)


class Message(Base, TenantMixin):
    __tablename__ = "messages"
    __table_args__ = (Index("ix_messages_requirement", "requirement_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    requirement_id: Mapped[str] = mapped_column(String(36), nullable=False)
    run_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    content_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)


# ---------------------------------------------------------------- 方案域
class Scheme(Base, TenantMixin, TimestampMixin):
    __tablename__ = "schemes"
    __table_args__ = (
        UniqueConstraint("requirement_id", "version_no", name="uq_scheme_version"),
        Index("ix_schemes_requirement", "requirement_id", "version_no"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    requirement_id: Mapped[str] = mapped_column(String(36), ForeignKey("requirements.id"), nullable=False)
    baseline_id: Mapped[str] = mapped_column(String(36), ForeignKey("requirement_baselines.id"), nullable=False)
    parent_scheme_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    version_no: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(30), default="draft", nullable=False)
    route_code: Mapped[str] = mapped_column(String(10), default="R2")
    confidence: Mapped[str] = mapped_column(String(20), default="medium")
    summary: Mapped[str] = mapped_column(Text, default="")
    report_uri: Mapped[str | None] = mapped_column(String(500), nullable=True)
    report_hash: Mapped[str] = mapped_column(String(64), default="")
    report_generated_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    report_template_version: Mapped[str] = mapped_column(String(20), default="v5.0")
    report_access_key: Mapped[str] = mapped_column(String(80), default="")
    sealed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    g1_approved_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    g1_approved_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    g1_comment: Mapped[str] = mapped_column(Text, default="")
    g2_approved_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    g2_approved_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    g2_comment: Mapped[str] = mapped_column(Text, default="")
    superseded_by_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[str | None] = mapped_column(String(64), nullable=True)


class SchemeCandidate(Base, TenantMixin):
    __tablename__ = "scheme_candidates"
    __table_args__ = (
        UniqueConstraint("scheme_id", "rank_no", name="uq_candidate_rank"),
        Index("ix_candidates_scheme", "scheme_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    scheme_id: Mapped[str] = mapped_column(String(36), ForeignKey("schemes.id"), nullable=False)
    rank_no: Mapped[int] = mapped_column(Integer, nullable=False)
    route_code: Mapped[str] = mapped_column(String(10), nullable=False)
    product_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    formula_version_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    process_window_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="")
    match_score: Mapped[float] = mapped_column(Numeric(6, 2, asdecimal=False), default=0)
    confidence: Mapped[str] = mapped_column(String(20), default="medium")
    confidence_reasons_json: Mapped[list] = mapped_column(JSON, default=list)
    key_gaps_json: Mapped[list] = mapped_column(JSON, default=list)
    changes_json: Mapped[list] = mapped_column(JSON, default=list)
    mechanism_json: Mapped[dict] = mapped_column(JSON, default=dict)
    unchanged_constraints_json: Mapped[list] = mapped_column(JSON, default=list)
    expected_effects_json: Mapped[list] = mapped_column(JSON, default=list)
    risks_json: Mapped[list] = mapped_column(JSON, default=list)
    validation_plan_json: Mapped[list] = mapped_column(JSON, default=list)
    coverage_matrix_json: Mapped[list] = mapped_column(JSON, default=list)
    reasoning_summary: Mapped[str] = mapped_column(Text, default="")
    cost_min: Mapped[float | None] = mapped_column(Numeric(12, 2, asdecimal=False), nullable=True)
    cost_max: Mapped[float | None] = mapped_column(Numeric(12, 2, asdecimal=False), nullable=True)
    cost_mid: Mapped[float | None] = mapped_column(Numeric(12, 2, asdecimal=False), nullable=True)
    cost_currency: Mapped[str] = mapped_column(String(10), default="CNY")
    cost_basis_json: Mapped[dict] = mapped_column(JSON, default=dict)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)


class EvidenceRef(Base, TenantMixin):
    __tablename__ = "evidence_refs"
    __table_args__ = (Index("ix_evidence_scheme", "scheme_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    scheme_id: Mapped[str] = mapped_column(String(36), ForeignKey("schemes.id"), nullable=False)
    candidate_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    knowledge_asset_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    asset_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    locator: Mapped[str] = mapped_column(String(200), default="")
    claim: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_level: Mapped[str] = mapped_column(String(10), default="C")
    confidence: Mapped[str] = mapped_column(String(20), default="medium")
    quote: Mapped[str] = mapped_column(Text, default="")
    quote_hash: Mapped[str] = mapped_column(String(64), default="")
    url: Mapped[str] = mapped_column(String(500), default="")
    captured_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)


# ---------------------------------------------------------------- 产品 / 物性 / 配方 / 工艺
class Product(Base, TenantMixin, TimestampMixin):
    __tablename__ = "products"
    __table_args__ = (Index("ix_products_tenant_status", "tenant_id", "status"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    grade_code: Mapped[str] = mapped_column(String(120), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    supplier: Mapped[str] = mapped_column(String(160), nullable=False)
    polymer_code: Mapped[str] = mapped_column(String(40), nullable=False)
    material_category: Mapped[str] = mapped_column(String(80), default="工程塑料")
    base_polymer_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    reinforcement: Mapped[str] = mapped_column(String(120), default="")
    color: Mapped[str] = mapped_column(String(60), default="")
    color_hex: Mapped[str] = mapped_column(String(20), default="#C8C8C8")
    shape_tags_json: Mapped[list] = mapped_column(JSON, default=list)
    features_json: Mapped[list] = mapped_column(JSON, default=list)
    application_tags_json: Mapped[list] = mapped_column(JSON, default=list)
    process_methods_json: Mapped[list] = mapped_column(JSON, default=list)
    compliance_json: Mapped[list] = mapped_column(JSON, default=list)
    supplier_status: Mapped[str] = mapped_column(String(40), default="正常")
    commercial_status: Mapped[str] = mapped_column(String(40), default="量产")
    availability_status: Mapped[str] = mapped_column(String(40), default="可用")
    cost_min: Mapped[float | None] = mapped_column(Numeric(12, 2, asdecimal=False), nullable=True)
    cost_max: Mapped[float | None] = mapped_column(Numeric(12, 2, asdecimal=False), nullable=True)
    cost_currency: Mapped[str] = mapped_column(String(10), default="CNY")
    cost_basis: Mapped[str] = mapped_column(String(200), default="演示估算")
    status: Mapped[str] = mapped_column(String(30), default="published", nullable=False)
    version_no: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    valid_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    valid_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    source_asset_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    updated_by: Mapped[str | None] = mapped_column(String(64), nullable=True)

    @property
    def base_polymer_code(self) -> str:
        """兼容领域引擎对基体编码的读取；产品主数据以 polymer_code 为准。"""
        return self.polymer_code


class PropertyValue(Base, TenantMixin, TimestampMixin):
    __tablename__ = "property_values"
    __table_args__ = (
        Index("ix_properties_product", "tenant_id", "product_id"),
        Index("ix_properties_property", "tenant_id", "property_code"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    product_id: Mapped[str] = mapped_column(String(36), ForeignKey("products.id"), nullable=False)
    property_code: Mapped[str] = mapped_column(String(60), nullable=False)
    property_name: Mapped[str] = mapped_column(String(120), default="")
    value_num: Mapped[float | None] = mapped_column(Numeric(14, 4, asdecimal=False), nullable=True)
    value_text: Mapped[str | None] = mapped_column(String(120), nullable=True)
    unit: Mapped[str] = mapped_column(String(40), default="")
    test_standard: Mapped[str] = mapped_column(String(160), default="")
    condition_json: Mapped[dict] = mapped_column(JSON, default=dict)
    specimen: Mapped[str] = mapped_column(String(80), default="")
    orientation: Mapped[str] = mapped_column(String(80), default="")
    value_type: Mapped[str] = mapped_column(String(20), default="typical")
    source_asset_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(30), default="published", nullable=False)
    valid_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class FormulaVersion(Base, TenantMixin, TimestampMixin):
    __tablename__ = "formula_versions"
    __table_args__ = (
        UniqueConstraint("formula_code", "version_no", name="uq_formula_code_version"),
        Index("ix_formulas_product", "tenant_id", "product_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    product_id: Mapped[str] = mapped_column(String(36), ForeignKey("products.id"), nullable=False)
    formula_code: Mapped[str] = mapped_column(String(120), nullable=False)
    version_no: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    name: Mapped[str] = mapped_column(String(200), default="")
    purpose: Mapped[str] = mapped_column(String(300), default="")
    base_polymer_code: Mapped[str] = mapped_column(String(40), nullable=False)
    base_polymer_id: Mapped[str] = mapped_column(String(36), nullable=False)
    source: Mapped[str] = mapped_column(String(160), default="internal")
    status: Mapped[str] = mapped_column(String(30), default="draft", nullable=False)
    total_pct: Mapped[float] = mapped_column(Numeric(6, 3, asdecimal=False), default=100)
    valid_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    valid_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    confidentiality: Mapped[str] = mapped_column(String(20), default="internal")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    approved_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)


class FormulaComponent(Base):
    __tablename__ = "formula_components"
    __table_args__ = (UniqueConstraint("formula_version_id", "component_code", name="uq_formula_component"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    formula_version_id: Mapped[str] = mapped_column(String(36), ForeignKey("formula_versions.id"), nullable=False)
    component_code: Mapped[str] = mapped_column(String(80), nullable=False)
    component_name: Mapped[str] = mapped_column(String(160), default="")
    role: Mapped[str] = mapped_column(String(60), default="other")
    mass_pct: Mapped[float] = mapped_column(Numeric(6, 3, asdecimal=False), nullable=False)
    min_pct: Mapped[float | None] = mapped_column(Numeric(6, 3, asdecimal=False), nullable=True)
    max_pct: Mapped[float | None] = mapped_column(Numeric(6, 3, asdecimal=False), nullable=True)
    tolerance_pct: Mapped[float | None] = mapped_column(Numeric(6, 3, asdecimal=False), nullable=True)
    add_stage: Mapped[str] = mapped_column(String(60), default="")
    supplier_code: Mapped[str] = mapped_column(String(80), default="")
    unit_cost_per_kg: Mapped[float | None] = mapped_column(Numeric(12, 2, asdecimal=False), nullable=True)
    price_currency: Mapped[str] = mapped_column(String(10), default="CNY")
    price_valid_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    source: Mapped[str] = mapped_column(String(160), default="")
    evidence_asset_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")


class ProcessWindow(Base, TenantMixin, TimestampMixin):
    __tablename__ = "process_windows"
    __table_args__ = (Index("ix_process_group", "window_group_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    window_group_id: Mapped[str] = mapped_column(String(36), nullable=False)
    product_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    formula_version_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    basis_formula_ref: Mapped[str] = mapped_column(String(160), default="")
    stage: Mapped[str] = mapped_column(String(80), nullable=False)
    param_code: Mapped[str] = mapped_column(String(80), nullable=False)
    param_name: Mapped[str] = mapped_column(String(120), nullable=False)
    min_val: Mapped[float | None] = mapped_column(Numeric(14, 4, asdecimal=False), nullable=True)
    typ_val: Mapped[float | None] = mapped_column(Numeric(14, 4, asdecimal=False), nullable=True)
    max_val: Mapped[float | None] = mapped_column(Numeric(14, 4, asdecimal=False), nullable=True)
    unit: Mapped[str] = mapped_column(String(40), default="")
    condition_json: Mapped[dict] = mapped_column(JSON, default=dict)
    applicability_json: Mapped[dict] = mapped_column(JSON, default=dict)
    risk_notes: Mapped[str] = mapped_column(Text, default="")
    source_asset_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="published", nullable=False)
    version_no: Mapped[int] = mapped_column(Integer, default=1)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[str | None] = mapped_column(String(64), nullable=True)


# ---------------------------------------------------------------- 知识域
class KnowledgeAsset(Base, TenantMixin, TimestampMixin):
    __tablename__ = "knowledge_assets"
    __table_args__ = (
        UniqueConstraint("asset_key", "version_no", name="uq_knowledge_version"),
        Index("ix_knowledge_tenant_status", "tenant_id", "status"),
        Index("ix_knowledge_type", "tenant_id", "asset_type"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    asset_key: Mapped[str] = mapped_column(String(160), nullable=False)
    asset_type: Mapped[str] = mapped_column(String(40), nullable=False, default="other")
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    version_no: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    source_type: Mapped[str] = mapped_column(String(40), default="upload")
    source_uri: Mapped[str] = mapped_column(String(500), default="")
    original_filename: Mapped[str] = mapped_column(String(260), default="")
    object_uri: Mapped[str] = mapped_column(String(500), default="")
    mime: Mapped[str] = mapped_column(String(120), default="")
    size: Mapped[int] = mapped_column(Integer, default=0)
    content_hash: Mapped[str] = mapped_column(String(64), default="")
    content_text: Mapped[str] = mapped_column(Text, default="")
    weknora_doc_id: Mapped[str | None] = mapped_column(String(160), nullable=True)
    weknora_kb_id: Mapped[str | None] = mapped_column(String(160), nullable=True)
    sync_status: Mapped[str] = mapped_column(String(40), default="local_only")
    indexed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="pending_review", nullable=False)
    classification: Mapped[str] = mapped_column(String(20), default="internal", nullable=False)
    acl_json: Mapped[dict] = mapped_column(JSON, default=dict)
    license: Mapped[str] = mapped_column(String(160), default="")
    product_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    tags_json: Mapped[list] = mapped_column(JSON, default=list)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
    uploaded_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    review_comment: Mapped[str] = mapped_column(Text, default="")
    published_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    valid_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    valid_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    supersedes_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    superseded_by_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    retrieved_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    legal_status_observed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class KnowledgeChunk(Base):
    __tablename__ = "knowledge_chunks"
    __table_args__ = (Index("ix_chunks_asset", "asset_id", "chunk_no"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    asset_id: Mapped[str] = mapped_column(String(36), ForeignKey("knowledge_assets.id"), nullable=False)
    chunk_no: Mapped[int] = mapped_column(Integer, default=0)
    locator: Mapped[str] = mapped_column(String(160), default="")
    text: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), default="")


class KnowledgeEvalCase(Base, TenantMixin, TimestampMixin):
    __tablename__ = "knowledge_eval_cases"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    expected_asset_key: Mapped[str] = mapped_column(String(160), nullable=False)
    expected_locator: Mapped[str] = mapped_column(String(160), default="")
    tags_json: Mapped[list] = mapped_column(JSON, default=list)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class KnowledgeEvalRun(Base, TenantMixin):
    __tablename__ = "knowledge_eval_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    recall_at_5: Mapped[float] = mapped_column(Numeric(6, 4, asdecimal=False), default=0)
    citation_accuracy: Mapped[float] = mapped_column(Numeric(6, 4, asdecimal=False), default=0)
    p95_latency_ms: Mapped[float] = mapped_column(Numeric(12, 2, asdecimal=False), default=0)
    no_answer_rate: Mapped[float] = mapped_column(Numeric(6, 4, asdecimal=False), default=0)
    total_cases: Mapped[int] = mapped_column(Integer, default=0)
    params_json: Mapped[dict] = mapped_column(JSON, default=dict)
    details_json: Mapped[list] = mapped_column(JSON, default=list)
    index_version: Mapped[str] = mapped_column(String(60), default="local")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)
    created_by: Mapped[str | None] = mapped_column(String(64), nullable=True)


# ---------------------------------------------------------------- 运行支撑
class Attachment(Base, TenantMixin):
    __tablename__ = "attachments"
    __table_args__ = (Index("ix_attachments_entity", "entity_type", "entity_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    entity_type: Mapped[str] = mapped_column(String(40), default="")
    entity_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    kind: Mapped[str] = mapped_column(String(40), default="requirement_upload")
    original_name: Mapped[str] = mapped_column(String(260), default="")
    mime: Mapped[str] = mapped_column(String(120), default="")
    size: Mapped[int] = mapped_column(Integer, default=0)
    sha256: Mapped[str] = mapped_column(String(64), default="")
    object_uri: Mapped[str] = mapped_column(String(500), default="")
    image_quality_json: Mapped[dict] = mapped_column(JSON, default=dict)
    extracted_text: Mapped[str] = mapped_column(Text, default="")
    parse_status: Mapped[str] = mapped_column(String(30), default="parsed")
    parse_error: Mapped[str] = mapped_column(Text, default="")
    ocr_text: Mapped[str] = mapped_column(Text, default="")
    uploaded_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)


class ImageMatchRun(Base, TenantMixin):
    __tablename__ = "image_match_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    requirement_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    attachment_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    quality_json: Mapped[dict] = mapped_column(JSON, default=dict)
    normalized_uri: Mapped[str] = mapped_column(String(500), default="")
    params_version: Mapped[str] = mapped_column(String(40), default="v1")
    engine: Mapped[str] = mapped_column(String(60), default="local-color-structure")
    candidates_json: Mapped[list] = mapped_column(JSON, default=list)
    created_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)


class CostEstimate(Base, TenantMixin):
    __tablename__ = "cost_estimates"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    candidate_id: Mapped[str] = mapped_column(String(36), nullable=False)
    cost_min: Mapped[float | None] = mapped_column(Numeric(12, 2, asdecimal=False), nullable=True)
    cost_max: Mapped[float | None] = mapped_column(Numeric(12, 2, asdecimal=False), nullable=True)
    cost_mid: Mapped[float | None] = mapped_column(Numeric(12, 2, asdecimal=False), nullable=True)
    currency: Mapped[str] = mapped_column(String(10), default="CNY")
    tax_included: Mapped[bool] = mapped_column(Boolean, default=True)
    assumptions_json: Mapped[dict] = mapped_column(JSON, default=dict)
    breakdown_json: Mapped[list] = mapped_column(JSON, default=list)
    price_sources_json: Mapped[list] = mapped_column(JSON, default=list)
    valid_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)


class ReportArtifact(Base, TenantMixin):
    __tablename__ = "report_artifacts"
    __table_args__ = (Index("ix_reports_scheme", "scheme_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    scheme_id: Mapped[str] = mapped_column(String(36), nullable=False)
    scheme_version: Mapped[int] = mapped_column(Integer, nullable=False)
    template_version: Mapped[str] = mapped_column(String(20), default="v5.0")
    content_hash: Mapped[str] = mapped_column(String(64), default="")
    object_uri: Mapped[str] = mapped_column(String(500), default="")
    kind: Mapped[str] = mapped_column(String(20), default="draft")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)


class Feedback(Base, TenantMixin):
    __tablename__ = "feedback"
    __table_args__ = (Index("ix_feedback_scheme", "scheme_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    requirement_id: Mapped[str] = mapped_column(String(36), nullable=False)
    scheme_id: Mapped[str] = mapped_column(String(36), nullable=False)
    actor_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    rating: Mapped[int | None] = mapped_column(Integer, nullable=True)
    comment: Mapped[str] = mapped_column(Text, default="")
    trial_result: Mapped[dict] = mapped_column(JSON, default=dict)
    category: Mapped[str] = mapped_column(String(40), default="")
    classification: Mapped[str] = mapped_column(String(40), nullable=False)
    route_to: Mapped[str] = mapped_column(String(60), default="")
    impact_json: Mapped[dict] = mapped_column(JSON, default=dict)
    new_scheme_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    new_baseline_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)


class Annotation(Base, TenantMixin):
    __tablename__ = "annotations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    scheme_id: Mapped[str] = mapped_column(String(36), nullable=False)
    author_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    author_name: Mapped[str] = mapped_column(String(120), default="")
    anchor: Mapped[str] = mapped_column(String(200), default="")
    comment: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)


class AgentRun(Base, TenantMixin):
    __tablename__ = "agent_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    requirement_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    scheme_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    run_type: Mapped[str] = mapped_column(String(60), nullable=False)
    agent_name: Mapped[str] = mapped_column(String(80), default="")
    status: Mapped[str] = mapped_column(String(20), default="succeeded")
    mode: Mapped[str] = mapped_column(String(20), default="guided")
    input_summary: Mapped[str] = mapped_column(Text, default="")
    output_summary: Mapped[str] = mapped_column(Text, default="")
    agent_versions_json: Mapped[dict] = mapped_column(JSON, default=dict)
    skill_versions_json: Mapped[dict] = mapped_column(JSON, default=dict)
    model_info_json: Mapped[dict] = mapped_column(JSON, default=dict)
    trace_id: Mapped[str] = mapped_column(String(64), default="")
    error: Mapped[str] = mapped_column(Text, default="")
    started_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_by: Mapped[str | None] = mapped_column(String(64), nullable=True)


class ToolRun(Base):
    __tablename__ = "tool_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    run_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    tool_name: Mapped[str] = mapped_column(String(120), nullable=False)
    arguments_summary: Mapped[dict] = mapped_column(JSON, default=dict)
    result_summary: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="succeeded")
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)


class ImportJob(Base, TenantMixin):
    __tablename__ = "import_jobs"
    __table_args__ = (Index("ix_import_jobs_tenant_status", "tenant_id", "status"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    file_uri: Mapped[str] = mapped_column(String(500), default="")
    original_name: Mapped[str] = mapped_column(String(260), default="")
    size: Mapped[int] = mapped_column(Integer, default=0)
    file_hash: Mapped[str] = mapped_column(String(64), default="")
    row_count: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), default="precheck", nullable=False)
    progress: Mapped[int] = mapped_column(Integer, default=0)
    processed_rows: Mapped[int] = mapped_column(Integer, default=0)
    dedupe_policy: Mapped[str] = mapped_column(String(30), default="skip")
    mapping_json: Mapped[dict] = mapped_column(JSON, default=dict)
    precheck_json: Mapped[dict] = mapped_column(JSON, default=dict)
    stats_json: Mapped[dict] = mapped_column(JSON, default=dict)
    receipt_uri: Mapped[str] = mapped_column(String(500), default="")
    error_code: Mapped[str] = mapped_column(String(60), default="")
    error_message: Mapped[str] = mapped_column(Text, default="")
    requested_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(200), default="")


class ImportRow(Base):
    __tablename__ = "import_rows"
    __table_args__ = (Index("ix_import_rows_job", "job_id", "row_no"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    job_id: Mapped[str] = mapped_column(String(36), ForeignKey("import_jobs.id"), nullable=False)
    row_no: Mapped[int] = mapped_column(Integer, nullable=False)
    raw_json: Mapped[dict] = mapped_column(JSON, default=dict)
    normalized_json: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(30), default="pending")
    duplicate_of: Mapped[str | None] = mapped_column(String(80), nullable=True)
    target_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    error_code: Mapped[str] = mapped_column(String(80), default="")
    error_message: Mapped[str] = mapped_column(Text, default="")
    error_column: Mapped[str] = mapped_column(String(80), default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)
