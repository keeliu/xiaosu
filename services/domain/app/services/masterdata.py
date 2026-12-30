"""结构化主数据服务：产品、物性五元组、配方/组分、工艺窗口。

所有状态流转、字段校验、去重、合规与职责分离均在服务端强制执行；
调用方（路由/Agent 工具）共用本模块，路由层负责参数解析与权限依赖。
本模块的写操作自行 commit；被拒绝的敏感操作（自审/自发布）会先写审计再抛出。
"""
from __future__ import annotations

import json
import math
import re
import uuid
from datetime import date
from html import escape as _html_escape
from typing import Any

from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from ..auth import UserContext, user_can
from ..config import get_settings
from ..constants import (
    MD_APPROVED,
    MD_ARCHIVED,
    MD_DRAFT,
    MD_EXPIRED,
    MD_PENDING_REVIEW,
    MD_PUBLISHED,
    MD_REJECTED,
    MD_SUPERSEDED,
    ROLE_ADMIN,
    ROLE_ENGINEER,
    ROLE_KNOWLEDGE,
    ROLE_PROCESS,
    ROLE_QUALITY,
    ROLE_SALES,
    ROLE_VIEWER,
)
from ..db_types import utcnow
from ..errors import AppError, conflict, forbidden, not_found, validation_error
from ..matching.properties import (
    PROPERTY_SCHEMA,
    condition_signature,
    normalize_condition,
    normalize_unit,
    property_category,
    property_meta,
    property_display_order,
    validate_property_record,
)
from ..models import FormulaComponent, FormulaVersion, ProcessWindow, Product, PropertyValue
from ..security import parse_date
from .audit import record_approval, write_audit

PRIVILEGED_ROLES = {ROLE_ADMIN, ROLE_ENGINEER, ROLE_PROCESS, ROLE_QUALITY, ROLE_KNOWLEDGE}
MASKED_ROLES = {ROLE_VIEWER, ROLE_SALES}

MD_STATUS_LABELS = {
    MD_DRAFT: "草稿",
    MD_PENDING_REVIEW: "待审核",
    MD_APPROVED: "已审核待发布",
    MD_PUBLISHED: "已发布",
    MD_EXPIRED: "已过期",
    MD_SUPERSEDED: "已被替代",
    MD_ARCHIVED: "已归档/停用",
    MD_REJECTED: "审核驳回",
}

VALUE_TYPE_LABELS = {"typical": "典型值", "guaranteed": "保证值", "measured": "实测值"}
VALUE_TYPES = set(VALUE_TYPE_LABELS)

# 禁用/限用物质演示清单（仅数据预检，不替代法规或工程结论）
FORBIDDEN_SUBSTANCES = [
    ("铅", "铅及其化合物"),
    ("镉", "镉及其化合物"),
    ("汞", "汞及其化合物"),
    ("六价铬", "六价铬化合物"),
    ("短链氯化石蜡", "短链氯化石蜡"),
    ("多溴联苯", "多溴联苯"),
    ("多溴二苯醚", "多溴二苯醚"),
    ("石棉", "石棉"),
]
FORBIDDEN_CODES = {"PB", "CD", "HG", "CR6", "SCCP", "PBB", "PBDE", "DEHP", "DBP", "BBP", "ASBESTOS"}


# ---------------------------------------------------------------- 通用辅助
def _privileged(user: UserContext) -> bool:
    return user.role in PRIVILEGED_ROLES


def _require(actor: UserContext, permission: str) -> None:
    if not user_can(actor, permission):
        raise forbidden(f"权限不足：需要 {permission}")


def _audit(
    db: Session,
    actor: UserContext,
    action: str,
    object_type: str,
    object_id: str | None = None,
    *,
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


def _text(value: Any, default: str = "") -> str:
    if value is None:
        return default
    return str(value).strip()


def _as_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return [str(item).strip() for item in value if str(item).strip()]
    text = str(value).strip()
    if not text:
        return []
    if text.startswith("["):
        try:
            parsed = json.loads(text)
            if isinstance(parsed, list):
                return [str(item).strip() for item in parsed if str(item).strip()]
        except (ValueError, TypeError):
            pass
    return [part.strip() for part in re.split(r"[,，;；\n]", text) if part.strip()]


def _coerce_date(value: Any, field: str) -> date | None:
    if value is None or value == "":
        return None
    parsed = parse_date(value)
    if parsed is None:
        raise validation_error(
            f"{field} 日期格式无效",
            errors=[{"field": field, "reason": "日期应为 YYYY-MM-DD"}],
        )
    return parsed


def _coerce_float(value: Any, field: str) -> float | None:
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise validation_error(
            f"{field} 必须为数值",
            errors=[{"field": field, "reason": "必须为数值"}],
        )
    if not math.isfinite(number):
        raise validation_error(
            f"{field} 必须为有限数值",
            errors=[{"field": field, "reason": "必须为有限数值"}],
        )
    return number


def _coerce_int(value: Any, field: str, default: int | None = None) -> int:
    if value is None or value == "":
        if default is not None:
            return default
        raise validation_error(f"{field} 必填", errors=[{"field": field, "reason": "必填"}])
    try:
        return int(value)
    except (TypeError, ValueError):
        raise validation_error(f"{field} 必须为整数", errors=[{"field": field, "reason": "必须为整数"}])


def _status_label(status: str) -> str:
    return MD_STATUS_LABELS.get(status, status)


def _invalid_state(label: str, status: str, action: str) -> AppError:
    return conflict(
        "INVALID_STATE_TRANSITION",
        f"{label}当前状态为「{_status_label(status)}」，不允许执行「{action}」",
        detail=f"status={status}; action={action}",
        errors=[{"field": "status", "reason": "INVALID_STATE_TRANSITION", "current": status}],
    )


def _version_conflict(entity: str, expected: Any, current: int) -> AppError:
    return AppError(
        409,
        "VERSION_CONFLICT",
        f"{entity}版本冲突：期望版本 {expected}，当前版本 {current}，请刷新后重试",
        detail=f"expected_version={expected}; current_version={current}",
        errors=[{"field": "expected_version", "reason": "版本已变化", "current": current}],
        retryable=True,
    )


def _self_review_forbidden(
    db: Session,
    actor: UserContext,
    created_by: str | None,
    object_type: str,
    object_id: str,
    action: str,
    *,
    version: str | int | None = None,
) -> None:
    """审核/发布职责分离：提交人不得审核或发布自己提交的版本（管理员亦不例外）。"""
    if not created_by or created_by != actor.id:
        return
    _audit(
        db,
        actor,
        f"{object_type}.{action}_denied",
        object_type,
        object_id,
        version=version,
        result="denied",
        summary="提交人不得审核或发布本人提交的版本",
        detail={"reason": "SELF_REVIEW_FORBIDDEN", "actor_id": actor.id, "created_by": created_by},
    )
    db.commit()
    raise AppError(
        403,
        "SELF_REVIEW_FORBIDDEN",
        "提交人不得审核或发布本人提交的版本，请由其他授权人员处理",
        detail="审核人/发布人必须与提交人不同",
    )


# ---------------------------------------------------------------- 产品
_PRODUCT_TEXT_FIELDS = (
    "material_category", "reinforcement", "color", "supplier_status", "commercial_status",
    "availability_status", "cost_currency", "cost_basis", "source_asset_id",
)
_PRODUCT_LIST_FIELDS = (
    ("shape_tags", "shape_tags_json"),
    ("features", "features_json"),
    ("application_tags", "application_tags_json"),
    ("process_methods", "process_methods_json"),
    ("compliance", "compliance_json"),
)
_HEX_RE = re.compile(r"^#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")


def _normalize_hex(value: Any) -> str:
    raw = _text(value)
    match = _HEX_RE.match(raw)
    if not match:
        raise validation_error(
            "color_hex 必须为 3 位或 6 位十六进制颜色（如 #1F2937）",
            errors=[{"field": "color_hex", "reason": "invalid_hex"}],
        )
    body = match.group(1)
    if len(body) == 3:
        body = "".join(ch * 2 for ch in body)
    return "#" + body.upper()


def _normalize_product_data(data: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for field in ("grade_code", "name", "supplier", "polymer_code"):
        if field in data:
            value = _text(data.get(field))
            if not value:
                raise validation_error(f"{field} 不能为空", errors=[{"field": field, "reason": "必填"}])
            out[field] = value
    for field in _PRODUCT_TEXT_FIELDS:
        if field in data:
            out[field] = _text(data.get(field))
    if "color_hex" in data and data.get("color_hex") not in (None, ""):
        out["color_hex"] = _normalize_hex(data["color_hex"])
    for field in ("cost_min", "cost_max"):
        if field in data:
            out[field] = _coerce_float(data.get(field), field)
    for field, column in _PRODUCT_LIST_FIELDS:
        if field in data:
            out[column] = _as_list(data.get(field))
    for field in ("valid_from", "valid_to"):
        if field in data:
            out[field] = _coerce_date(data.get(field), field)
    if "is_demo" in data and data.get("is_demo") is not None:
        out["is_demo"] = bool(data["is_demo"])
    return out


def _check_cost_range(product: Product) -> None:
    if product.cost_min is not None and product.cost_max is not None and product.cost_min > product.cost_max:
        raise validation_error(
            "cost_min 不能大于 cost_max",
            errors=[{"field": "cost_min", "reason": "成本下限不能高于上限"}],
        )


def _product_visible(product: Product) -> bool:
    """非特权角色仅能看到已发布且处于有效期内的产品。"""
    if product.status != MD_PUBLISHED:
        return False
    today = date.today()
    if product.valid_from is not None and product.valid_from > today:
        return False
    if product.valid_to is not None and product.valid_to < today:
        return False
    return True


def _load_product(db: Session, user: UserContext, product_id: str) -> Product:
    product = db.get(Product, product_id) if product_id else None
    if product is None or product.tenant_id != user.tenant_id:
        raise not_found("产品", product_id)
    return product


def _find_duplicate_product(
    db: Session,
    tenant_id: str,
    supplier: str,
    grade_code: str,
    color: str,
    *,
    exclude_id: str | None = None,
) -> Product | None:
    stmt = select(Product).where(
        Product.tenant_id == tenant_id,
        Product.status != MD_ARCHIVED,
        func.lower(Product.supplier) == supplier.strip().lower(),
        func.lower(Product.grade_code) == grade_code.strip().lower(),
        func.lower(func.coalesce(Product.color, "")) == (color or "").strip().lower(),
    )
    if exclude_id:
        stmt = stmt.where(Product.id != exclude_id)
    return db.scalars(stmt.limit(1)).first()


def _duplicate_product_error(existing: Product) -> AppError:
    return conflict(
        "DUPLICATE_PRODUCT",
        f"已存在相同身份（供应商+牌号+颜色）的产品：{existing.grade_code}（{existing.status_label if hasattr(existing, 'status_label') else _status_label(existing.status)}）",
        detail=f"existing_id={existing.id}",
        errors=[{
            "field": "identity",
            "reason": "供应商+牌号+颜色已存在，请合并或修改",
            "existing_id": existing.id,
            "existing_status": existing.status,
            "existing_version": existing.version_no,
        }],
    )


def _product_counts(db: Session, tenant_id: str, product_ids: list[str], privileged: bool) -> tuple[dict[str, int], dict[str, int]]:
    prop_counts: dict[str, int] = {}
    formula_counts: dict[str, int] = {}
    if not product_ids:
        return prop_counts, formula_counts
    prop_stmt = select(PropertyValue.product_id, func.count()).where(
        PropertyValue.tenant_id == tenant_id, PropertyValue.product_id.in_(product_ids)
    )
    formula_stmt = select(FormulaVersion.product_id, func.count()).where(
        FormulaVersion.tenant_id == tenant_id, FormulaVersion.product_id.in_(product_ids)
    )
    if not privileged:
        prop_stmt = prop_stmt.where(PropertyValue.status == MD_PUBLISHED)
        formula_stmt = formula_stmt.where(FormulaVersion.status == MD_PUBLISHED)
    else:
        prop_stmt = prop_stmt.where(PropertyValue.status.notin_([MD_ARCHIVED, MD_SUPERSEDED]))
        formula_stmt = formula_stmt.where(FormulaVersion.status.notin_([MD_ARCHIVED, MD_SUPERSEDED]))
    for pid, count in db.execute(prop_stmt.group_by(PropertyValue.product_id)).all():
        prop_counts[pid] = int(count)
    for pid, count in db.execute(formula_stmt.group_by(FormulaVersion.product_id)).all():
        formula_counts[pid] = int(count)
    return prop_counts, formula_counts


def _product_actions(user: UserContext, product: Product) -> dict[str, bool]:
    can_write = user_can(user, "master_data.write")
    can_review = user_can(user, "master_data.review")
    can_publish = user_can(user, "master_data.publish")
    not_creator = not product.created_by or product.created_by != user.id
    return {
        "submit_review": bool(can_write and product.status in {MD_DRAFT, MD_REJECTED}),
        "approve": bool(can_review and product.status == MD_PENDING_REVIEW and not_creator),
        "publish": bool(can_publish and product.status == MD_APPROVED and not_creator),
        "retire": bool(can_publish and product.status in {MD_PUBLISHED, MD_APPROVED}),
    }


def _serialize_product(
    product: Product,
    user: UserContext,
    *,
    property_count: int = 0,
    formula_count: int = 0,
) -> dict[str, Any]:
    privileged = _privileged(user)
    return {
        "id": product.id,
        "grade_code": product.grade_code,
        "name": product.name,
        "supplier": product.supplier,
        "polymer_code": product.polymer_code,
        "material_category": product.material_category or "",
        "base_polymer_id": product.base_polymer_id,
        "reinforcement": product.reinforcement or "",
        "color": product.color or "",
        "color_hex": product.color_hex or "#C8C8C8",
        "shape_tags": list(product.shape_tags_json or []),
        "features": list(product.features_json or []),
        "application_tags": list(product.application_tags_json or []),
        "process_methods": list(product.process_methods_json or []),
        "compliance": list(product.compliance_json or []),
        "supplier_status": product.supplier_status or "",
        "commercial_status": product.commercial_status or "",
        "availability_status": product.availability_status or "",
        "cost_min": product.cost_min if privileged else None,
        "cost_max": product.cost_max if privileged else None,
        "cost_currency": product.cost_currency or "CNY",
        "cost_basis": (product.cost_basis or "") if privileged else "",
        "cost_masked": not privileged,
        "status": product.status,
        "status_label": _status_label(product.status),
        "version_no": product.version_no,
        "valid_from": product.valid_from,
        "valid_to": product.valid_to,
        "source_asset_id": product.source_asset_id,
        "is_demo": bool(product.is_demo),
        "created_by": product.created_by,
        "updated_by": product.updated_by,
        "created_at": product.created_at,
        "updated_at": product.updated_at,
        "image_url": f"/api/v1/products/{product.id}/image",
        "property_count": property_count,
        "formula_count": formula_count,
        "allowed_actions": _product_actions(user, product),
    }


def list_products(
    db: Session,
    user: UserContext,
    *,
    status: str | None = None,
    polymer: str | None = None,
    q: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    privileged = _privileged(user)
    stmt = select(Product).where(Product.tenant_id == user.tenant_id)
    if not privileged:
        today = date.today()
        stmt = stmt.where(
            Product.status == MD_PUBLISHED,
            or_(Product.valid_from.is_(None), Product.valid_from <= today),
            or_(Product.valid_to.is_(None), Product.valid_to >= today),
        )
    if status:
        stmt = stmt.where(Product.status == status)
    if polymer:
        stmt = stmt.where(Product.polymer_code == polymer)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Product.grade_code.ilike(like),
                Product.name.ilike(like),
                Product.supplier.ilike(like),
                Product.polymer_code.ilike(like),
                Product.color.ilike(like),
            )
        )
    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    page = max(1, int(page or 1))
    page_size = max(1, min(100, int(page_size or 20)))
    rows = list(
        db.scalars(stmt.order_by(Product.updated_at.desc(), Product.grade_code.asc()).offset((page - 1) * page_size).limit(page_size)).all()
    )
    prop_counts, formula_counts = _product_counts(db, user.tenant_id, [p.id for p in rows], privileged)
    items = [
        _serialize_product(p, user, property_count=prop_counts.get(p.id, 0), formula_count=formula_counts.get(p.id, 0))
        for p in rows
    ]
    return {"items": items, "total": total, "page": page, "page_size": page_size}


def get_product(db: Session, user: UserContext, product_id: str) -> dict[str, Any]:
    product = _load_product(db, user, product_id)
    privileged = _privileged(user)
    if not privileged and not _product_visible(product):
        raise not_found("产品", product_id)

    prop_stmt = select(PropertyValue).where(
        PropertyValue.tenant_id == user.tenant_id, PropertyValue.product_id == product.id
    )
    formula_stmt = select(FormulaVersion).where(
        FormulaVersion.tenant_id == user.tenant_id, FormulaVersion.product_id == product.id
    )
    proc_stmt = select(ProcessWindow).where(
        ProcessWindow.tenant_id == user.tenant_id, ProcessWindow.product_id == product.id
    )
    if not privileged:
        prop_stmt = prop_stmt.where(PropertyValue.status == MD_PUBLISHED)
        formula_stmt = formula_stmt.where(FormulaVersion.status == MD_PUBLISHED)
        proc_stmt = proc_stmt.where(ProcessWindow.status == MD_PUBLISHED)
    else:
        prop_stmt = prop_stmt.where(PropertyValue.status.notin_([MD_ARCHIVED]))
        formula_stmt = formula_stmt.where(FormulaVersion.status.notin_([MD_ARCHIVED]))
        proc_stmt = proc_stmt.where(ProcessWindow.status.notin_([MD_ARCHIVED]))

    props = list(db.scalars(prop_stmt.order_by(PropertyValue.property_code.asc(), PropertyValue.created_at.asc())).all())
    formulas = list(db.scalars(formula_stmt.order_by(FormulaVersion.formula_code.asc(), FormulaVersion.version_no.desc())).all())
    proc_rows = list(db.scalars(proc_stmt.order_by(ProcessWindow.created_at.asc())).all())

    prop_counts, formula_counts = _product_counts(db, user.tenant_id, [product.id], privileged)
    data = _serialize_product(
        product, user,
        property_count=prop_counts.get(product.id, 0),
        formula_count=formula_counts.get(product.id, 0),
    )
    data["properties"] = [_serialize_property(pv, product=product) for pv in props]
    data["formulas"] = [
        _serialize_formula(f, _formula_components(db, f.id), product, user, detail=False) for f in formulas
    ]
    data["process_windows"] = _group_process_rows(proc_rows, {product.id: product}, user, detail=False)
    data["allowed_actions"] = _product_actions(user, product)
    return data


def create_product(db: Session, actor: UserContext, data: dict[str, Any]) -> dict[str, Any]:
    _require(actor, "master_data.write")
    normalized = _normalize_product_data(data)
    for field in ("grade_code", "name", "supplier", "polymer_code"):
        if not normalized.get(field):
            raise validation_error(f"{field} 必填", errors=[{"field": field, "reason": "必填"}])
    existing = _find_duplicate_product(
        db, actor.tenant_id, normalized["supplier"], normalized["grade_code"], normalized.get("color", "")
    )
    if existing:
        raise _duplicate_product_error(existing)
    product = Product(
        tenant_id=actor.tenant_id,
        status=MD_DRAFT,
        version_no=1,
        created_by=actor.id,
        updated_by=actor.id,
        base_polymer_id=None,
        **normalized,
    )
    _check_cost_range(product)
    db.add(product)
    db.flush()
    product.base_polymer_id = product.id
    _audit(
        db, actor, "product.create", "product", product.id, version=product.version_no,
        summary=f"新建产品草稿：{product.supplier} / {product.grade_code}",
        detail={"grade_code": product.grade_code, "supplier": product.supplier, "color": product.color},
    )
    db.commit()
    db.refresh(product)
    return get_product(db, actor, product.id)


def update_product(
    db: Session,
    actor: UserContext,
    product_id: str,
    data: dict[str, Any],
    *,
    expected_version: int | None = None,
) -> dict[str, Any]:
    _require(actor, "master_data.write")
    product = _load_product(db, actor, product_id)
    if product.status == MD_PUBLISHED:
        raise conflict(
            "PUBLISHED_IMMUTABLE",
            "已发布产品不可就地修改；请通过修订生成新版本",
            errors=[{"field": "status", "reason": "published_immutable", "current": product.status}],
        )
    if product.status not in {MD_DRAFT, MD_REJECTED}:
        raise _invalid_state("产品", product.status, "编辑")
    if expected_version is not None and int(expected_version) != int(product.version_no):
        raise _version_conflict("产品", expected_version, product.version_no)

    normalized = _normalize_product_data(data or {})
    if not normalized:
        return get_product(db, actor, product.id)

    supplier = normalized.get("supplier", product.supplier)
    grade_code = normalized.get("grade_code", product.grade_code)
    color = normalized.get("color", product.color or "")
    existing = _find_duplicate_product(
        db, actor.tenant_id, supplier, grade_code, color, exclude_id=product.id
    )
    if existing:
        raise _duplicate_product_error(existing)

    changed: list[str] = []
    for field, value in normalized.items():
        if getattr(product, field) != value:
            changed.append(field)
        setattr(product, field, value)
    _check_cost_range(product)
    product.updated_by = actor.id
    _audit(
        db, actor, "product.update", "product", product.id, version=product.version_no,
        summary=f"更新产品草稿：{product.grade_code}",
        detail={"changed_fields": changed},
    )
    db.commit()
    db.refresh(product)
    return get_product(db, actor, product.id)


def submit_product_review(db: Session, actor: UserContext, product_id: str) -> dict[str, Any]:
    _require(actor, "master_data.write")
    product = _load_product(db, actor, product_id)
    if product.status not in {MD_DRAFT, MD_REJECTED}:
        raise _invalid_state("产品", product.status, "提交审核")
    product.status = MD_PENDING_REVIEW
    product.updated_by = actor.id
    _audit(
        db, actor, "product.submit_review", "product", product.id, version=product.version_no,
        summary=f"产品提交审核：{product.grade_code}", detail={"from": MD_DRAFT, "to": MD_PENDING_REVIEW},
    )
    db.commit()
    db.refresh(product)
    return get_product(db, actor, product.id)


def approve_product(db: Session, actor: UserContext, product_id: str, comment: str = "") -> dict[str, Any]:
    _require(actor, "master_data.review")
    product = _load_product(db, actor, product_id)
    if product.status != MD_PENDING_REVIEW:
        raise _invalid_state("产品", product.status, "审核通过")
    _self_review_forbidden(db, actor, product.created_by, "product", product.id, "approve", version=product.version_no)
    product.status = MD_APPROVED
    product.updated_by = actor.id
    _audit(
        db, actor, "product.approve", "product", product.id, version=product.version_no,
        summary=f"产品审核通过：{product.grade_code}", detail={"comment": comment},
    )
    record_approval(
        db, actor=actor, target_type="product", target_id=product.id, target_version=product.version_no,
        gate="REVIEW", decision="approved", comment=comment, tenant_id=actor.tenant_id,
    )
    db.commit()
    db.refresh(product)
    return get_product(db, actor, product.id)


def publish_product(db: Session, actor: UserContext, product_id: str, comment: str = "") -> dict[str, Any]:
    _require(actor, "master_data.publish")
    product = _load_product(db, actor, product_id)
    if product.status == MD_PUBLISHED:
        raise conflict(
            "PUBLISHED_IMMUTABLE",
            "产品已发布，不可重复发布或就地修改",
            errors=[{"field": "status", "reason": "published_immutable", "current": product.status}],
        )
    if product.status != MD_APPROVED:
        raise _invalid_state("产品", product.status, "发布")
    _self_review_forbidden(db, actor, product.created_by, "product", product.id, "publish", version=product.version_no)
    if product.valid_from is None:
        product.valid_from = date.today()
    product.status = MD_PUBLISHED
    product.updated_by = actor.id
    _audit(
        db, actor, "product.publish", "product", product.id, version=product.version_no,
        summary=f"发布产品：{product.grade_code}", detail={"comment": comment, "valid_from": str(product.valid_from)},
    )
    record_approval(
        db, actor=actor, target_type="product", target_id=product.id, target_version=product.version_no,
        gate="PUBLISH", decision="approved", comment=comment, tenant_id=actor.tenant_id,
    )
    db.commit()
    db.refresh(product)
    return get_product(db, actor, product.id)


def retire_product(db: Session, actor: UserContext, product_id: str, reason: str = "") -> dict[str, Any]:
    _require(actor, "master_data.publish")
    product = _load_product(db, actor, product_id)
    if product.status not in {MD_PUBLISHED, MD_APPROVED}:
        raise _invalid_state("产品", product.status, "停用/归档")
    product.status = MD_ARCHIVED
    product.updated_by = actor.id
    _audit(
        db, actor, "product.retire", "product", product.id, version=product.version_no,
        summary=f"停用/归档产品：{product.grade_code}", detail={"reason": reason},
    )
    record_approval(
        db, actor=actor, target_type="product", target_id=product.id, target_version=product.version_no,
        gate="RETIRE", decision="approved", comment=reason, tenant_id=actor.tenant_id,
    )
    db.commit()
    db.refresh(product)
    return get_product(db, actor, product.id)


# ---------------------------------------------------------------- 物性
_PROPERTY_FIELDS = (
    "property_code", "property_name", "value_num", "value_text", "unit", "test_standard",
    "condition_json", "specimen", "orientation", "value_type", "source_asset_id", "valid_until", "is_demo",
)


def _normalize_property_data(data: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if "property_code" in data:
        out["property_code"] = _text(data.get("property_code"))
    if "property_name" in data:
        out["property_name"] = _text(data.get("property_name"))
    if "value_num" in data:
        out["value_num"] = _coerce_float(data.get("value_num"), "value_num")
    if "value_text" in data:
        value = data.get("value_text")
        out["value_text"] = None if value is None else _text(value)
    if "unit" in data:
        out["unit"] = normalize_unit(_text(data.get("unit")))
    for field in ("test_standard", "specimen", "orientation", "source_asset_id"):
        if field in data:
            out[field] = _text(data.get(field))
    if "condition" in data or "condition_json" in data:
        raw = data.get("condition")
        if raw in (None, "") and data.get("condition_json") not in (None, ""):
            raw = data.get("condition_json")
        if isinstance(raw, str):
            try:
                raw = json.loads(raw) if raw.strip() else {}
            except ValueError:
                raise validation_error(
                    "condition 必须为 JSON 对象",
                    errors=[{"field": "condition", "reason": "必须为 JSON 对象"}],
                )
        if raw is None:
            raw = {}
        if not isinstance(raw, dict):
            raise validation_error(
                "condition 必须为 JSON 对象",
                errors=[{"field": "condition", "reason": "必须为 JSON 对象"}],
            )
        out["condition_json"] = normalize_condition(raw)
    if "value_type" in data:
        value_type = _text(data.get("value_type")) or "typical"
        if value_type not in VALUE_TYPES:
            raise validation_error(
                f"value_type 必须为 {sorted(VALUE_TYPES)} 之一",
                errors=[{"field": "value_type", "reason": "受控枚举", "allowed": sorted(VALUE_TYPES)}],
            )
        out["value_type"] = value_type
    if "valid_until" in data:
        out["valid_until"] = _coerce_date(data.get("valid_until"), "valid_until")
    if "is_demo" in data and data.get("is_demo") is not None:
        out["is_demo"] = bool(data["is_demo"])
    return out


def _validate_property_values(merged: dict[str, Any]) -> None:
    code = _text(merged.get("property_code"))
    if not code:
        raise validation_error("property_code 必填", errors=[{"field": "property_code", "reason": "必填"}])
    errors = validate_property_record(
        property_code=code,
        value_num=merged.get("value_num"),
        value_text=merged.get("value_text"),
        unit=merged.get("unit", ""),
        test_standard=merged.get("test_standard", ""),
        condition=merged.get("condition_json") or {},
    )
    has_value = merged.get("value_num") is not None or bool((merged.get("value_text") or "").strip())
    if not has_value and not any(e.get("field") == "value" for e in errors):
        errors.append({"field": "value", "reason": "必须提供数值或文本值"})
    if errors:
        first = errors[0]["reason"]
        raise AppError(
            422,
            "PROPERTY_VALIDATION_FAILED",
            f"物性记录校验失败：{first}",
            detail="; ".join(f"{e.get('field')}: {e.get('reason')}" for e in errors),
            errors=errors,
        )


def _property_key(row: PropertyValue) -> tuple:
    value_num = round(float(row.value_num), 4) if row.value_num is not None else None
    return (
        row.product_id,
        row.property_code,
        condition_signature(row.condition_json or {}, row.property_code),
        row.test_standard or "",
        value_num,
        (row.value_text or "").strip(),
        row.unit or "",
        row.value_type or "typical",
    )


def _property_replacement_key(row: PropertyValue) -> tuple:
    return (
        row.product_id,
        row.property_code,
        condition_signature(row.condition_json or {}, row.property_code),
        row.test_standard or "",
        row.value_type or "typical",
    )


def _find_duplicate_property(db: Session, tenant_id: str, candidate: PropertyValue, *, exclude_id: str | None = None) -> PropertyValue | None:
    stmt = select(PropertyValue).where(
        PropertyValue.tenant_id == tenant_id,
        PropertyValue.product_id == candidate.product_id,
        PropertyValue.property_code == candidate.property_code,
        PropertyValue.status != MD_ARCHIVED,
    )
    if exclude_id:
        stmt = stmt.where(PropertyValue.id != exclude_id)
    key = _property_key(candidate)
    for row in db.scalars(stmt).all():
        if _property_key(row) == key:
            return row
    return None


def _duplicate_property_error(existing: PropertyValue) -> AppError:
    return conflict(
        "DUPLICATE_PROPERTY",
        f"已存在相同口径的物性记录：{existing.property_code}（{_status_label(existing.status)}）",
        detail=f"existing_id={existing.id}",
        errors=[{
            "field": "property",
            "reason": "产品+属性+条件+标准+数值+单位+值类型 已存在",
            "existing_id": existing.id,
            "existing_status": existing.status,
        }],
    )


def _property_actions(user: UserContext, property_value: PropertyValue) -> dict[str, bool]:
    can_write = user_can(user, "master_data.write")
    can_review = user_can(user, "master_data.review")
    can_publish = user_can(user, "master_data.publish")
    return {
        "submit_review": bool(can_write and property_value.status in {MD_DRAFT, MD_REJECTED}),
        "approve": bool(can_review and property_value.status == MD_PENDING_REVIEW),
        "publish": bool(can_publish and property_value.status == MD_APPROVED),
        "retire": bool(can_publish and property_value.status in {MD_PUBLISHED, MD_APPROVED}),
    }


def _serialize_property(pv: PropertyValue, product: Product | None = None) -> dict[str, Any]:
    meta = property_meta(pv.property_code)
    return {
        "id": pv.id,
        "product_id": pv.product_id,
        "product_grade_code": product.grade_code if product else None,
        "product_name": product.name if product else None,
        "product_supplier": product.supplier if product else None,
        "polymer_code": product.polymer_code if product else None,
        "property_code": pv.property_code,
        "property_name": pv.property_name or meta.get("label", pv.property_code),
        "property_label": meta.get("label", pv.property_code),
        "value_num": pv.value_num,
        "value_text": pv.value_text,
        "unit": pv.unit or "",
        "test_standard": pv.test_standard or "",
        "condition": pv.condition_json or {},
        "condition_json": pv.condition_json or {},
        "condition_signature": condition_signature(pv.condition_json or {}, pv.property_code),
        "specimen": pv.specimen or "",
        "orientation": pv.orientation or "",
        "value_type": pv.value_type or "typical",
        "value_type_label": VALUE_TYPE_LABELS.get(pv.value_type or "typical", pv.value_type or ""),
        "source_asset_id": pv.source_asset_id,
        "revision": pv.revision,
        "status": pv.status,
        "status_label": _status_label(pv.status),
        "valid_until": pv.valid_until,
        "is_demo": bool(pv.is_demo),
        "created_at": pv.created_at,
        "updated_at": pv.updated_at,
    }


def _property_visible(pv: PropertyValue) -> bool:
    if pv.status != MD_PUBLISHED:
        return False
    if pv.valid_until is not None and pv.valid_until < date.today():
        return False
    return True


def _datasheet_product(product: Product) -> dict[str, Any]:
    """物性表/产品数据表可公开展示的产品字段（不含成本等内部信息）。"""
    return {
        "id": product.id,
        "grade_code": product.grade_code,
        "name": product.name,
        "supplier": product.supplier,
        "polymer_code": product.polymer_code,
        "material_category": product.material_category or "",
        "reinforcement": product.reinforcement or "",
        "color": product.color or "",
        "color_hex": product.color_hex or "#C8C8C8",
        "shape_tags": list(product.shape_tags_json or []),
        "features": list(product.features_json or []),
        "application_tags": list(product.application_tags_json or []),
        "process_methods": list(product.process_methods_json or []),
        "compliance": list(product.compliance_json or []),
        "is_demo": bool(product.is_demo),
        "status": product.status,
        "version_no": product.version_no,
        "valid_from": product.valid_from,
        "valid_to": product.valid_to,
        "updated_at": product.updated_at,
        "image_url": f"/api/v1/products/{product.id}/image",
    }


def _datasheet_row(pv: PropertyValue) -> dict[str, Any]:
    meta = property_meta(pv.property_code)
    return {
        "id": pv.id,
        "product_id": pv.product_id,
        "property_code": pv.property_code,
        "property_name": pv.property_name or meta.get("label", pv.property_code),
        "value_num": pv.value_num,
        "value_text": pv.value_text,
        "unit": pv.unit or "",
        "test_standard": pv.test_standard or "",
        "condition": dict(pv.condition_json or {}),
        "condition_signature": condition_signature(pv.condition_json or {}, pv.property_code),
        "value_type": pv.value_type or "typical",
        "value_type_label": VALUE_TYPE_LABELS.get(pv.value_type or "typical", pv.value_type or ""),
        "is_demo": bool(pv.is_demo),
    }


def _datasheet_property_rows(db: Session, tenant_id: str, product_ids: list[str], *, today: date) -> list[PropertyValue]:
    if not product_ids:
        return []
    stmt = select(PropertyValue).where(
        PropertyValue.tenant_id == tenant_id,
        PropertyValue.product_id.in_(product_ids),
        PropertyValue.status == MD_PUBLISHED,
        or_(PropertyValue.valid_until.is_(None), PropertyValue.valid_until >= today),
    )
    return list(db.scalars(stmt).all())


def list_datasheets(db: Session, user: UserContext) -> dict[str, Any]:
    """已发布且有效产品的物性表目录（只读，不区分角色）。"""
    today = date.today()
    stmt = (
        select(Product)
        .where(Product.tenant_id == user.tenant_id, Product.status == MD_PUBLISHED)
        .order_by(Product.grade_code.asc(), Product.name.asc(), Product.id.asc())
    )
    products = [p for p in db.scalars(stmt).all() if _product_visible(p)]
    ids = [p.id for p in products]
    counts: dict[str, int] = {}
    if ids:
        stmt_count = (
            select(PropertyValue.product_id, func.count())
            .where(
                PropertyValue.tenant_id == user.tenant_id,
                PropertyValue.product_id.in_(ids),
                PropertyValue.status == MD_PUBLISHED,
                or_(PropertyValue.valid_until.is_(None), PropertyValue.valid_until >= today),
            )
            .group_by(PropertyValue.product_id)
        )
        counts = {pid: int(count) for pid, count in db.execute(stmt_count).all()}
    items = []
    for product in products:
        item = _datasheet_product(product)
        item["property_count"] = counts.get(product.id, 0)
        items.append(item)
    return {"items": items, "total": len(items), "generated_at": utcnow()}


def get_datasheet(db: Session, user: UserContext, product_id: str) -> dict[str, Any]:
    """单个已发布且有效产品的物性表：按类别分组，同属性多条件归入同一属性块。"""
    today = date.today()
    product = db.get(Product, product_id) if product_id else None
    if product is None or product.tenant_id != user.tenant_id or not _product_visible(product):
        raise not_found("物性表", product_id)

    rows = _datasheet_property_rows(db, user.tenant_id, [product.id], today=today)
    by_property: dict[str, list[PropertyValue]] = {}
    for row in rows:
        code = (row.property_code or "").strip()
        by_property.setdefault(code, []).append(row)

    blocks: list[dict[str, Any]] = []
    for code, prop_rows in by_property.items():
        prop_rows.sort(
            key=lambda pv: (
                condition_signature(pv.condition_json or {}, pv.property_code),
                pv.test_standard or "",
                pv.value_type or "typical",
                pv.id,
            )
        )
        meta = property_meta(code)
        blocks.append(
            {
                "property_code": code,
                "label": meta.get("label", code) if code in PROPERTY_SCHEMA else (prop_rows[0].property_name or code),
                "category_code": property_category(code)["code"],
                "category_label": property_category(code)["label"],
                "category_order": property_category(code)["order"],
                "display_order": property_display_order(code),
                "rows": [_datasheet_row(pv) for pv in prop_rows],
            }
        )
    blocks.sort(
        key=lambda block: (
            block["category_order"],
            block["display_order"],
            block["property_code"],
        )
    )

    groups_by_code: dict[str, dict[str, Any]] = {}
    for block in blocks:
        category = property_category(block["property_code"])
        group = groups_by_code.get(category["code"])
        if group is None:
            group = {
                "code": category["code"],
                "label": category["label"],
                "order": category["order"],
                "items": [],
            }
            groups_by_code[category["code"]] = group
        group["items"].append(block)

    product_data = _datasheet_product(product)
    product_data["property_count"] = len(rows)
    return {
        "product": product_data,
        "groups": sorted(groups_by_code.values(), key=lambda g: g["order"]),
        "property_count": len(rows),
        "generated_at": utcnow(),
    }


def _load_property(db: Session, user: UserContext, property_id: str) -> PropertyValue:
    pv = db.get(PropertyValue, property_id) if property_id else None
    if pv is None or pv.tenant_id != user.tenant_id:
        raise not_found("物性记录", property_id)
    return pv


def list_property_values(
    db: Session,
    user: UserContext,
    *,
    product_id: str | None = None,
    status: str | None = None,
    q: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    privileged = _privileged(user)
    stmt = select(PropertyValue).where(PropertyValue.tenant_id == user.tenant_id)
    if not privileged:
        today = date.today()
        stmt = stmt.where(
            PropertyValue.status == MD_PUBLISHED,
            or_(PropertyValue.valid_until.is_(None), PropertyValue.valid_until >= today),
        )
        stmt = stmt.join(Product, Product.id == PropertyValue.product_id).where(Product.status == MD_PUBLISHED)
    if product_id:
        stmt = stmt.where(PropertyValue.product_id == product_id)
    if status:
        stmt = stmt.where(PropertyValue.status == status)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                PropertyValue.property_code.ilike(like),
                PropertyValue.property_name.ilike(like),
                PropertyValue.value_text.ilike(like),
                PropertyValue.test_standard.ilike(like),
            )
        )
    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    page = max(1, int(page or 1))
    page_size = max(1, min(100, int(page_size or 20)))
    rows = list(
        db.scalars(
            stmt.order_by(PropertyValue.updated_at.desc(), PropertyValue.property_code.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )
    products = {
        p.id: p
        for p in db.scalars(select(Product).where(Product.tenant_id == user.tenant_id, Product.id.in_([r.product_id for r in rows]))).all()
    } if rows else {}
    items = []
    for row in rows:
        item = _serialize_property(row, products.get(row.product_id))
        item["allowed_actions"] = _property_actions(user, row)
        items.append(item)
    return {"items": items, "total": total, "page": page, "page_size": page_size}


def get_property_value(db: Session, user: UserContext, property_id: str) -> dict[str, Any]:
    pv = _load_property(db, user, property_id)
    privileged = _privileged(user)
    if not privileged:
        if not _property_visible(pv):
            raise not_found("物性记录", property_id)
        product = db.get(Product, pv.product_id)
        if product is None or not _product_visible(product):
            raise not_found("物性记录", property_id)
    product = db.get(Product, pv.product_id)
    data = _serialize_property(pv, product)
    data["allowed_actions"] = _property_actions(user, pv)
    return data


def create_property_value(db: Session, actor: UserContext, data: dict[str, Any]) -> dict[str, Any]:
    _require(actor, "master_data.write")
    product_id = _text(data.get("product_id"))
    if not product_id:
        raise validation_error("product_id 必填", errors=[{"field": "product_id", "reason": "必填"}])
    product = _load_product(db, actor, product_id)

    fields = _normalize_property_data(data)
    merged: dict[str, Any] = {
        "product_id": product.id,
        "property_code": fields.get("property_code", ""),
        "property_name": fields.get("property_name", ""),
        "value_num": fields.get("value_num"),
        "value_text": fields.get("value_text"),
        "unit": fields.get("unit", ""),
        "test_standard": fields.get("test_standard", ""),
        "condition_json": fields.get("condition_json", {}),
        "specimen": fields.get("specimen", ""),
        "orientation": fields.get("orientation", ""),
        "value_type": fields.get("value_type", "typical"),
        "source_asset_id": fields.get("source_asset_id"),
        "valid_until": fields.get("valid_until"),
        "is_demo": fields.get("is_demo", False),
    }
    _validate_property_values(merged)
    if not merged["property_name"]:
        merged["property_name"] = property_meta(merged["property_code"]).get("label", merged["property_code"])

    candidate = PropertyValue(
        tenant_id=actor.tenant_id,
        status=MD_DRAFT,
        revision=1,
        **merged,
    )
    existing = _find_duplicate_property(db, actor.tenant_id, candidate)
    if existing:
        raise _duplicate_property_error(existing)
    db.add(candidate)
    db.flush()
    _audit(
        db, actor, "property.create", "property_value", candidate.id, version=candidate.revision,
        summary=f"新建物性草稿：{product.grade_code} / {candidate.property_code}",
        detail={
            "product_id": product.id, "property_code": candidate.property_code,
            "value_num": candidate.value_num, "value_text": candidate.value_text,
            "unit": candidate.unit, "test_standard": candidate.test_standard,
            "condition": candidate.condition_json, "value_type": candidate.value_type,
        },
    )
    db.commit()
    db.refresh(candidate)
    return get_property_value(db, actor, candidate.id)


def update_property_value(
    db: Session,
    actor: UserContext,
    property_id: str,
    data: dict[str, Any],
    *,
    expected_version: int | None = None,
) -> dict[str, Any]:
    _require(actor, "master_data.write")
    pv = _load_property(db, actor, property_id)
    if pv.status == MD_PUBLISHED:
        raise conflict(
            "PUBLISHED_IMMUTABLE",
            "已发布物性记录不可就地修改；请创建新版本",
            errors=[{"field": "status", "reason": "published_immutable", "current": pv.status}],
        )
    if pv.status not in {MD_DRAFT, MD_REJECTED}:
        raise _invalid_state("物性记录", pv.status, "编辑")
    if expected_version is not None and int(expected_version) != int(pv.revision):
        raise _version_conflict("物性记录", expected_version, pv.revision)

    fields = _normalize_property_data(data or {})
    product_id = _text(data.get("product_id")) if "product_id" in data else pv.product_id
    if product_id and product_id != pv.product_id:
        _load_product(db, actor, product_id)
    merged: dict[str, Any] = {
        "product_id": product_id or pv.product_id,
        "property_code": fields.get("property_code", pv.property_code),
        "property_name": fields.get("property_name", pv.property_name or ""),
        "value_num": fields.get("value_num", pv.value_num),
        "value_text": fields.get("value_text", pv.value_text),
        "unit": fields.get("unit", pv.unit or ""),
        "test_standard": fields.get("test_standard", pv.test_standard or ""),
        "condition_json": fields.get("condition_json", pv.condition_json or {}),
        "specimen": fields.get("specimen", pv.specimen or ""),
        "orientation": fields.get("orientation", pv.orientation or ""),
        "value_type": fields.get("value_type", pv.value_type or "typical"),
        "source_asset_id": fields.get("source_asset_id", pv.source_asset_id),
        "valid_until": fields.get("valid_until", pv.valid_until),
        "is_demo": fields.get("is_demo", pv.is_demo),
    }
    _validate_property_values(merged)
    if not merged["property_name"]:
        merged["property_name"] = property_meta(merged["property_code"]).get("label", merged["property_code"])

    for field, value in merged.items():
        setattr(pv, field, value)
    existing = _find_duplicate_property(db, actor.tenant_id, pv, exclude_id=pv.id)
    if existing:
        raise _duplicate_property_error(existing)
    pv.revision = int(pv.revision or 1) + 1
    _audit(
        db, actor, "property.update", "property_value", pv.id, version=pv.revision,
        summary=f"更新物性草稿：{pv.property_code}", detail={"changed_fields": sorted(fields.keys())},
    )
    db.commit()
    db.refresh(pv)
    return get_property_value(db, actor, pv.id)


def submit_property_review(db: Session, actor: UserContext, property_id: str) -> dict[str, Any]:
    _require(actor, "master_data.write")
    pv = _load_property(db, actor, property_id)
    if pv.status not in {MD_DRAFT, MD_REJECTED}:
        raise _invalid_state("物性记录", pv.status, "提交审核")
    pv.status = MD_PENDING_REVIEW
    _audit(
        db, actor, "property.submit_review", "property_value", pv.id, version=pv.revision,
        summary=f"物性记录提交审核：{pv.property_code}",
    )
    db.commit()
    db.refresh(pv)
    return get_property_value(db, actor, pv.id)


def approve_property(db: Session, actor: UserContext, property_id: str, comment: str = "") -> dict[str, Any]:
    _require(actor, "master_data.review")
    pv = _load_property(db, actor, property_id)
    if pv.status != MD_PENDING_REVIEW:
        raise _invalid_state("物性记录", pv.status, "审核通过")
    # PropertyValue 模型没有 created_by 字段（基础模型约束），自审校验在产品/配方/工艺层强制。
    pv.status = MD_APPROVED
    _audit(
        db, actor, "property.approve", "property_value", pv.id, version=pv.revision,
        summary=f"物性记录审核通过：{pv.property_code}", detail={"comment": comment},
    )
    record_approval(
        db, actor=actor, target_type="property_value", target_id=pv.id, target_version=pv.revision,
        gate="REVIEW", decision="approved", comment=comment, tenant_id=actor.tenant_id,
    )
    db.commit()
    db.refresh(pv)
    return get_property_value(db, actor, pv.id)


def publish_property(db: Session, actor: UserContext, property_id: str, comment: str = "") -> dict[str, Any]:
    _require(actor, "master_data.publish")
    pv = _load_property(db, actor, property_id)
    if pv.status == MD_PUBLISHED:
        raise conflict(
            "PUBLISHED_IMMUTABLE",
            "物性记录已发布，不可重复发布或就地修改",
            errors=[{"field": "status", "reason": "published_immutable", "current": pv.status}],
        )
    if pv.status != MD_APPROVED:
        raise _invalid_state("物性记录", pv.status, "发布")
    replacement_key = _property_replacement_key(pv)
    previous = [
        row for row in db.scalars(
            select(PropertyValue).where(
                PropertyValue.tenant_id == actor.tenant_id,
                PropertyValue.product_id == pv.product_id,
                PropertyValue.property_code == pv.property_code,
                PropertyValue.status == MD_PUBLISHED,
                PropertyValue.id != pv.id,
            )
        ).all()
        if _property_replacement_key(row) == replacement_key
    ]
    for old in previous:
        old.status = MD_SUPERSEDED
    pv.status = MD_PUBLISHED
    _audit(
        db, actor, "property.publish", "property_value", pv.id, version=pv.revision,
        summary=f"发布物性记录：{pv.property_code}",
        detail={"comment": comment, "superseded_ids": [old.id for old in previous]},
    )
    record_approval(
        db, actor=actor, target_type="property_value", target_id=pv.id, target_version=pv.revision,
        gate="PUBLISH", decision="approved", comment=comment, tenant_id=actor.tenant_id,
    )
    db.commit()
    db.refresh(pv)
    return get_property_value(db, actor, pv.id)


def retire_property(db: Session, actor: UserContext, property_id: str, reason: str = "") -> dict[str, Any]:
    _require(actor, "master_data.publish")
    pv = _load_property(db, actor, property_id)
    if pv.status not in {MD_PUBLISHED, MD_APPROVED}:
        raise _invalid_state("物性记录", pv.status, "停用/归档")
    pv.status = MD_ARCHIVED
    _audit(
        db, actor, "property.retire", "property_value", pv.id, version=pv.revision,
        summary=f"停用/归档物性记录：{pv.property_code}", detail={"reason": reason},
    )
    record_approval(
        db, actor=actor, target_type="property_value", target_id=pv.id, target_version=pv.revision,
        gate="RETIRE", decision="approved", comment=reason, tenant_id=actor.tenant_id,
    )
    db.commit()
    db.refresh(pv)
    return get_property_value(db, actor, pv.id)


# ---------------------------------------------------------------- 配方
_COMPONENT_FIELDS = (
    "component_code", "component_name", "role", "mass_pct", "min_pct", "max_pct", "tolerance_pct",
    "add_stage", "supplier_code", "unit_cost_per_kg", "price_currency", "price_valid_until",
    "source", "evidence_asset_id", "notes",
)


def _normalize_component(raw: Any, index: int) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise validation_error(
            f"第 {index + 1} 个组分格式无效",
            errors=[{"field": f"components[{index}]", "reason": "必须为对象"}],
        )
    code = _text(raw.get("component_code") or raw.get("code"))
    if not code:
        raise AppError(
            422, "FORMULA_VALIDATION_FAILED", f"第 {index + 1} 个组分缺少 component_code",
            errors=[{"field": f"components[{index}].component_code", "reason": "必填"}],
        )
    role = _text(raw.get("role")) or "other"
    if role in {"base", "base_resin", "基体", "基体树脂"}:
        role = "base_polymer"
    name = _text(raw.get("component_name") or raw.get("name")) or code

    def number(field: str, *, required: bool = False) -> float | None:
        value = raw.get(field)
        if value is None or value == "":
            if required:
                raise AppError(
                    422, "FORMULA_VALIDATION_FAILED", f"组分 {code} 缺少 {field}",
                    errors=[{"field": f"components[{index}].{field}", "reason": "必填"}],
                )
            return None
        try:
            parsed = float(value)
        except (TypeError, ValueError):
            raise AppError(
                422, "FORMULA_VALIDATION_FAILED", f"组分 {code} 的 {field} 必须为数值",
                errors=[{"field": f"components[{index}].{field}", "reason": "必须为数值"}],
            )
        if not math.isfinite(parsed):
            raise AppError(
                422, "FORMULA_VALIDATION_FAILED", f"组分 {code} 的 {field} 必须为有限数值",
                errors=[{"field": f"components[{index}].{field}", "reason": "必须为有限数值"}],
            )
        return parsed

    mass_pct = number("mass_pct", required=True)
    assert mass_pct is not None
    min_pct = number("min_pct")
    max_pct = number("max_pct")
    tolerance_pct = number("tolerance_pct")
    unit_cost = number("unit_cost_per_kg")
    price_valid_until = _coerce_date(raw.get("price_valid_until"), f"components[{index}].price_valid_until")
    evidence = raw.get("evidence_asset_id")
    if evidence in (None, ""):
        evidence = raw.get("evidence_asset_key")
    return {
        "component_code": code,
        "component_name": name,
        "role": role,
        "mass_pct": mass_pct,
        "min_pct": min_pct,
        "max_pct": max_pct,
        "tolerance_pct": tolerance_pct,
        "add_stage": _text(raw.get("add_stage")),
        "supplier_code": _text(raw.get("supplier_code")),
        "unit_cost_per_kg": unit_cost,
        "price_currency": _text(raw.get("price_currency")) or "CNY",
        "price_valid_until": price_valid_until,
        "source": _text(raw.get("source")),
        "evidence_asset_id": _text(evidence) or None,
        "notes": _text(raw.get("notes")),
    }


def _validate_formula_components(
    product: Product,
    base_polymer_code: str,
    base_polymer_id: str,
    components: list[dict[str, Any]],
) -> float:
    if not components:
        raise AppError(
            422, "MASS_BALANCE_FAILED", "配方至少需要一个组分",
            errors=[{"field": "components", "reason": "至少一个组分"}],
        )
    if base_polymer_id and base_polymer_id != product.id:
        raise AppError(
            422, "BASE_POLYMER_LOCK_VIOLATION", "base_polymer_id 必须等于该配方所属产品（同基体锁定）",
            detail=f"product_id={product.id}; base_polymer_id={base_polymer_id}",
            errors=[{"field": "base_polymer_id", "reason": "必须与 product_id 一致"}],
        )
    if base_polymer_code and base_polymer_code != product.polymer_code:
        raise AppError(
            422, "BASE_POLYMER_LOCK_VIOLATION", "base_polymer_code 必须等于产品基体聚合物（同基体锁定）",
            detail=f"product.polymer_code={product.polymer_code}; base_polymer_code={base_polymer_code}",
            errors=[{"field": "base_polymer_code", "reason": "必须等于产品的 polymer_code"}],
        )

    errors: list[dict[str, Any]] = []
    seen: set[str] = set()
    base_codes: set[str] = set()
    total = 0.0
    for idx, comp in enumerate(components):
        code = comp["component_code"]
        if code in seen:
            errors.append({"field": f"components[{idx}].component_code", "reason": f"组分重复：{code}"})
        seen.add(code)
        mass = comp["mass_pct"]
        if mass < 0 or mass > 100:
            errors.append({"field": f"components[{idx}].mass_pct", "reason": f"组分 {code} 质量分数必须在 0–100 之间（当前 {mass}）"})
        if comp.get("min_pct") is not None and comp["min_pct"] < 0:
            errors.append({"field": f"components[{idx}].min_pct", "reason": f"组分 {code} 下限不能为负"})
        if comp.get("max_pct") is not None and comp["max_pct"] > 100:
            errors.append({"field": f"components[{idx}].max_pct", "reason": f"组分 {code} 上限不能超过 100"})
        if comp.get("min_pct") is not None and comp.get("max_pct") is not None and comp["min_pct"] > comp["max_pct"]:
            errors.append({"field": f"components[{idx}].min_pct", "reason": f"组分 {code} 下限大于上限"})
        if comp.get("unit_cost_per_kg") is not None and comp["unit_cost_per_kg"] < 0:
            errors.append({"field": f"components[{idx}].unit_cost_per_kg", "reason": f"组分 {code} 单价不能为负"})
        # 共混基体（如 PC/ABS）允许把第二基体标记为 base_polymer_blend（与种子/导入约定一致）
        if comp["role"] in {"base_polymer", "base_polymer_blend"}:
            base_codes.add(code)
        total += mass
    if errors:
        raise AppError(
            422, "FORMULA_VALIDATION_FAILED", f"配方组分校验失败：{errors[0]['reason']}",
            detail="; ".join(f"{e['field']}: {e['reason']}" for e in errors), errors=errors,
        )

    tolerance = float(get_settings().yield_tolerance)
    total_pct = round(total, 3)
    if abs(total - 100.0) > tolerance + 1e-9:
        raise AppError(
            422, "MASS_BALANCE_FAILED",
            f"质量分数合计为 {total_pct}%，超出 100%±{tolerance} 容差",
            detail=f"total_pct={total_pct}; tolerance={tolerance}",
            errors=[{
                "field": "components.mass_pct",
                "reason": f"质量分数合计必须为 100%±{tolerance}，当前 {total_pct}%",
                "total_pct": total_pct,
                "tolerance": tolerance,
            }],
        )

    if not base_codes:
        raise AppError(
            422, "BASE_POLYMER_LOCK_VIOLATION", "配方必须包含 role=base_polymer 的基体组分",
            errors=[{"field": "components", "reason": "缺少 role=base_polymer 的基体组分"}],
        )
    target = base_polymer_code or product.polymer_code
    base_ok = target in base_codes
    if not base_ok and "/" in target:
        parts = [part.strip() for part in re.split(r"[/+]", target) if part.strip()]
        base_ok = bool(parts) and all(part in base_codes for part in parts)
    if not base_ok:
        raise AppError(
            422, "BASE_POLYMER_LOCK_VIOLATION",
            f"基体组分与 base_polymer_code（{target}）不一致，请保留基体身份",
            detail=f"base_polymer_code={target}; base_component_codes={sorted(base_codes)}",
            errors=[{"field": "components", "reason": "缺少与 base_polymer_code 一致的 base_polymer 组分"}],
        )

    hits: list[dict[str, str]] = []
    for idx, comp in enumerate(components):
        name = comp.get("component_name") or ""
        code = comp["component_code"]
        for keyword, label in FORBIDDEN_SUBSTANCES:
            if keyword in name:
                if keyword == "铅" and ("无铅" in name or "不含铅" in name):
                    continue
                if keyword == "镉" and ("无镉" in name or "不含镉" in name):
                    continue
                hits.append({"component_code": code, "component_name": name, "substance": label, "field": f"components[{idx}]"})
        if code.upper() in FORBIDDEN_CODES:
            hits.append({"component_code": code, "component_name": name, "substance": code, "field": f"components[{idx}]"})
    if hits:
        raise AppError(
            422, "COMPLIANCE_FAILED",
            f"配方命中禁用/限用物质清单：{hits[0]['substance']}（{hits[0]['component_code']}）",
            detail="; ".join(f"{h['component_code']}: {h['substance']}" for h in hits),
            errors=[{"field": h["field"], "reason": f"禁用/限用物质：{h['substance']}"} for h in hits],
        )
    return total_pct


def _formula_components(db: Session, formula_id: str) -> list[FormulaComponent]:
    return list(db.scalars(select(FormulaComponent).where(FormulaComponent.formula_version_id == formula_id)).all())


def _load_formula(db: Session, user: UserContext, formula_id: str) -> FormulaVersion:
    formula = db.get(FormulaVersion, formula_id) if formula_id else None
    if formula is None or formula.tenant_id != user.tenant_id:
        raise not_found("配方版本", formula_id)
    return formula


def _formula_visible(formula: FormulaVersion) -> bool:
    if formula.status != MD_PUBLISHED:
        return False
    today = date.today()
    if formula.valid_from is not None and formula.valid_from > today:
        return False
    if formula.valid_to is not None and formula.valid_to < today:
        return False
    return True


def _formula_actions(user: UserContext, formula: FormulaVersion) -> dict[str, bool]:
    can_write = user_can(user, "master_data.write")
    can_review = user_can(user, "master_data.review")
    can_publish = user_can(user, "master_data.publish")
    not_creator = not formula.created_by or formula.created_by != user.id
    return {
        "submit_review": bool(can_write and formula.status in {MD_DRAFT, MD_REJECTED}),
        "approve": bool(can_review and formula.status == MD_PENDING_REVIEW and not_creator),
        "publish": bool(can_publish and formula.status == MD_APPROVED and not_creator),
        "retire": bool(can_publish and formula.status in {MD_PUBLISHED, MD_APPROVED}),
    }


def _serialize_formula(
    formula: FormulaVersion,
    components: list[FormulaComponent],
    product: Product | None,
    user: UserContext,
    *,
    detail: bool,
    current: FormulaVersion | None = None,
) -> dict[str, Any]:
    masked = user.role in MASKED_ROLES
    data: dict[str, Any] = {
        "id": formula.id,
        "formula_code": formula.formula_code,
        "version_no": formula.version_no,
        "name": formula.name or "",
        "purpose": formula.purpose or "",
        "product_id": formula.product_id,
        "product_name": product.name if product else None,
        "product_grade_code": product.grade_code if product else None,
        "product_supplier": product.supplier if product else None,
        "polymer_code": product.polymer_code if product else None,
        "base_polymer_code": formula.base_polymer_code,
        "base_polymer_id": formula.base_polymer_id,
        "source": formula.source or "internal",
        "confidentiality": formula.confidentiality or "internal",
        "status": formula.status,
        "status_label": _status_label(formula.status),
        "total_pct": formula.total_pct,
        "component_count": len(components),
        "valid_from": formula.valid_from,
        "valid_to": formula.valid_to,
        "is_demo": bool(formula.is_demo),
        "created_by": formula.created_by,
        "approved_by": formula.approved_by,
        "approved_at": formula.approved_at,
        "created_at": formula.created_at,
        "updated_at": formula.updated_at,
        "masked": masked,
    }
    current_for_meta = formula if formula.status == MD_PUBLISHED else current
    data["current_version_id"] = current_for_meta.id if current_for_meta else None
    data["current_version_no"] = current_for_meta.version_no if current_for_meta else None
    data["superseded_by_id"] = (
        current_for_meta.id if (current_for_meta is not None and formula.status == MD_SUPERSEDED) else None
    )
    data["allowed_actions"] = _formula_actions(user, formula)
    if detail:
        ordered = sorted(components, key=lambda c: (-float(c.mass_pct or 0), c.component_code))
        data["components"] = [
            {
                "id": c.id,
                "component_code": c.component_code,
                "component_name": c.component_name or "",
                "role": c.role or "other",
                "mass_pct": None if masked else c.mass_pct,
                "min_pct": None if masked else c.min_pct,
                "max_pct": None if masked else c.max_pct,
                "tolerance_pct": None if masked else c.tolerance_pct,
                "add_stage": c.add_stage or "",
                "supplier_code": c.supplier_code or "",
                "unit_cost_per_kg": None if masked else c.unit_cost_per_kg,
                "price_currency": c.price_currency or "CNY",
                "price_valid_until": c.price_valid_until,
                "source": c.source or "",
                "evidence_asset_id": c.evidence_asset_id,
                "notes": c.notes or "",
                "masked": masked,
            }
            for c in ordered
        ]
    return data


def list_formulas(
    db: Session,
    user: UserContext,
    *,
    product_id: str | None = None,
    status: str | None = None,
    q: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    privileged = _privileged(user)
    stmt = select(FormulaVersion).where(FormulaVersion.tenant_id == user.tenant_id)
    if not privileged:
        today = date.today()
        stmt = stmt.where(
            FormulaVersion.status == MD_PUBLISHED,
            or_(FormulaVersion.valid_from.is_(None), FormulaVersion.valid_from <= today),
            or_(FormulaVersion.valid_to.is_(None), FormulaVersion.valid_to >= today),
        )
        stmt = stmt.join(Product, Product.id == FormulaVersion.product_id).where(Product.status == MD_PUBLISHED)
    if product_id:
        stmt = stmt.where(FormulaVersion.product_id == product_id)
    if status:
        stmt = stmt.where(FormulaVersion.status == status)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                FormulaVersion.formula_code.ilike(like),
                FormulaVersion.name.ilike(like),
                FormulaVersion.purpose.ilike(like),
                FormulaVersion.base_polymer_code.ilike(like),
            )
        )
    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    page = max(1, int(page or 1))
    page_size = max(1, min(100, int(page_size or 20)))
    rows = list(
        db.scalars(
            stmt.order_by(FormulaVersion.updated_at.desc(), FormulaVersion.formula_code.asc(), FormulaVersion.version_no.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )
    products = {
        p.id: p
        for p in db.scalars(select(Product).where(Product.tenant_id == user.tenant_id, Product.id.in_([r.product_id for r in rows]))).all()
    } if rows else {}
    items = [
        _serialize_formula(f, _formula_components(db, f.id), products.get(f.product_id), user, detail=False)
        for f in rows
    ]
    return {"items": items, "total": total, "page": page, "page_size": page_size}


def get_formula(db: Session, user: UserContext, formula_id: str) -> dict[str, Any]:
    formula = _load_formula(db, user, formula_id)
    product = db.get(Product, formula.product_id)
    if not _privileged(user):
        if not _formula_visible(formula):
            raise not_found("配方版本", formula_id)
        if product is None or not _product_visible(product):
            raise not_found("配方版本", formula_id)
    current = db.scalars(
        select(FormulaVersion).where(
            FormulaVersion.tenant_id == formula.tenant_id,
            FormulaVersion.formula_code == formula.formula_code,
            FormulaVersion.status == MD_PUBLISHED,
            FormulaVersion.id != formula.id,
        ).order_by(FormulaVersion.version_no.desc()).limit(1)
    ).first()
    return _serialize_formula(
        formula, _formula_components(db, formula.id), product, user, detail=True, current=current
    )


def _ensure_formula_unique(db: Session, formula_code: str, version_no: int, *, exclude_id: str | None = None) -> None:
    stmt = select(FormulaVersion).where(
        FormulaVersion.formula_code == formula_code, FormulaVersion.version_no == version_no
    )
    if exclude_id:
        stmt = stmt.where(FormulaVersion.id != exclude_id)
    existing = db.scalars(stmt.limit(1)).first()
    if existing:
        raise conflict(
            "DUPLICATE_FORMULA",
            f"配方编码 {formula_code} 的版本 v{version_no} 已存在",
            detail=f"existing_id={existing.id}",
            errors=[{"field": "formula_code", "reason": "配方编码+版本已存在", "existing_id": existing.id}],
        )


def create_formula(db: Session, actor: UserContext, data: dict[str, Any]) -> dict[str, Any]:
    _require(actor, "master_data.write")
    product_id = _text(data.get("product_id"))
    if not product_id:
        raise validation_error("product_id 必填", errors=[{"field": "product_id", "reason": "必填"}])
    product = _load_product(db, actor, product_id)
    formula_code = _text(data.get("formula_code"))
    if not formula_code:
        raise validation_error("formula_code 必填", errors=[{"field": "formula_code", "reason": "必填"}])
    version_no = _coerce_int(data.get("version_no"), "version_no", default=1)
    if version_no < 1:
        raise validation_error("version_no 必须 >= 1", errors=[{"field": "version_no", "reason": "必须 >= 1"}])
    base_polymer_id = _text(data.get("base_polymer_id")) or product.id
    base_polymer_code = _text(data.get("base_polymer_code")) or product.polymer_code
    raw_components = data.get("components")
    if not isinstance(raw_components, list) or not raw_components:
        raise validation_error("components 至少需要一个组分", errors=[{"field": "components", "reason": "至少一个组分"}])
    components = [_normalize_component(raw, idx) for idx, raw in enumerate(raw_components)]
    total_pct = _validate_formula_components(product, base_polymer_code, base_polymer_id, components)
    _ensure_formula_unique(db, formula_code, version_no)

    formula = FormulaVersion(
        tenant_id=actor.tenant_id,
        product_id=product.id,
        formula_code=formula_code,
        version_no=version_no,
        name=_text(data.get("name")),
        purpose=_text(data.get("purpose")),
        base_polymer_code=base_polymer_code,
        base_polymer_id=product.id,
        source=_text(data.get("source")) or "internal",
        status=MD_DRAFT,
        total_pct=total_pct,
        valid_from=_coerce_date(data.get("valid_from"), "valid_from"),
        valid_to=_coerce_date(data.get("valid_to"), "valid_to"),
        confidentiality=_text(data.get("confidentiality")) or "internal",
        is_demo=bool(data.get("is_demo", False)),
        created_by=actor.id,
    )
    db.add(formula)
    db.flush()
    for comp in components:
        db.add(FormulaComponent(formula_version_id=formula.id, **comp))
    _audit(
        db, actor, "formula.create", "formula_version", formula.id, version=f"{formula.formula_code}@v{formula.version_no}",
        summary=f"新建配方草稿：{formula.formula_code} v{formula.version_no}（{formula.name or product.grade_code}）",
        detail={
            "product_id": product.id, "formula_code": formula.formula_code, "version_no": formula.version_no,
            "base_polymer_code": formula.base_polymer_code, "total_pct": total_pct,
            "component_codes": [c["component_code"] for c in components],
        },
    )
    db.commit()
    db.refresh(formula)
    return get_formula(db, actor, formula.id)


def update_formula(
    db: Session,
    actor: UserContext,
    formula_id: str,
    data: dict[str, Any],
    *,
    expected_version: int | None = None,
) -> dict[str, Any]:
    _require(actor, "master_data.write")
    formula = _load_formula(db, actor, formula_id)
    if formula.status == MD_PUBLISHED:
        raise conflict(
            "PUBLISHED_IMMUTABLE",
            "已发布配方不可就地修改；修订请新建版本",
            errors=[{"field": "status", "reason": "published_immutable", "current": formula.status}],
        )
    if formula.status not in {MD_DRAFT, MD_REJECTED}:
        raise _invalid_state("配方版本", formula.status, "编辑")
    if expected_version is not None and int(expected_version) != int(formula.version_no):
        raise _version_conflict("配方版本", expected_version, formula.version_no)

    product_id = _text(data.get("product_id")) or formula.product_id
    product = _load_product(db, actor, product_id)
    formula_code = _text(data.get("formula_code")) or formula.formula_code
    version_no = _coerce_int(data.get("version_no"), "version_no", default=formula.version_no)
    base_polymer_id = _text(data.get("base_polymer_id")) if data.get("base_polymer_id") is not None else formula.base_polymer_id
    base_polymer_code = _text(data.get("base_polymer_code")) if data.get("base_polymer_code") is not None else formula.base_polymer_code

    if "components" in data:
        raw_components = data.get("components")
        if not isinstance(raw_components, list) or not raw_components:
            raise validation_error("components 至少需要一个组分", errors=[{"field": "components", "reason": "至少一个组分"}])
        components = [_normalize_component(raw, idx) for idx, raw in enumerate(raw_components)]
    else:
        components = [
            {
                field: getattr(c, field)
                for field in _COMPONENT_FIELDS
            }
            for c in sorted(_formula_components(db, formula.id), key=lambda c: c.component_code)
        ]
    total_pct = _validate_formula_components(product, base_polymer_code, base_polymer_id, components)
    _ensure_formula_unique(db, formula_code, version_no, exclude_id=formula.id)

    formula.product_id = product.id
    formula.formula_code = formula_code
    formula.version_no = version_no
    formula.base_polymer_code = base_polymer_code
    formula.base_polymer_id = product.id
    formula.total_pct = total_pct
    for field in ("name", "purpose", "source", "confidentiality"):
        if field in data:
            formula.__setattr__(field, _text(data.get(field)))
    for field in ("valid_from", "valid_to"):
        if field in data:
            setattr(formula, field, _coerce_date(data.get(field), field))
    if "is_demo" in data and data.get("is_demo") is not None:
        formula.is_demo = bool(data["is_demo"])

    if "components" in data:
        db.execute(delete(FormulaComponent).where(FormulaComponent.formula_version_id == formula.id))
        for comp in components:
            db.add(FormulaComponent(formula_version_id=formula.id, **comp))
    _audit(
        db, actor, "formula.update", "formula_version", formula.id, version=f"{formula.formula_code}@v{formula.version_no}",
        summary=f"更新配方草稿：{formula.formula_code} v{formula.version_no}",
        detail={"changed_fields": sorted(k for k in data.keys() if k not in {"is_demo"}), "total_pct": total_pct},
    )
    db.commit()
    db.refresh(formula)
    return get_formula(db, actor, formula.id)


def submit_formula_review(db: Session, actor: UserContext, formula_id: str) -> dict[str, Any]:
    _require(actor, "master_data.write")
    formula = _load_formula(db, actor, formula_id)
    if formula.status not in {MD_DRAFT, MD_REJECTED}:
        raise _invalid_state("配方版本", formula.status, "提交审核")
    components = _formula_components(db, formula.id)
    if not components:
        raise AppError(422, "MASS_BALANCE_FAILED", "配方没有组分，不能提交审核")
    _validate_formula_components(
        _load_product(db, actor, formula.product_id),
        formula.base_polymer_code,
        formula.base_polymer_id,
        [{field: getattr(c, field) for field in _COMPONENT_FIELDS} for c in components],
    )
    formula.status = MD_PENDING_REVIEW
    _audit(
        db, actor, "formula.submit_review", "formula_version", formula.id, version=f"{formula.formula_code}@v{formula.version_no}",
        summary=f"配方提交审核：{formula.formula_code} v{formula.version_no}",
    )
    db.commit()
    db.refresh(formula)
    return get_formula(db, actor, formula.id)


def approve_formula(db: Session, actor: UserContext, formula_id: str, comment: str = "") -> dict[str, Any]:
    _require(actor, "master_data.review")
    formula = _load_formula(db, actor, formula_id)
    if formula.status != MD_PENDING_REVIEW:
        raise _invalid_state("配方版本", formula.status, "审核通过")
    _self_review_forbidden(
        db, actor, formula.created_by, "formula_version", formula.id, "approve",
        version=f"{formula.formula_code}@v{formula.version_no}",
    )
    formula.status = MD_APPROVED
    formula.approved_by = actor.id
    formula.approved_at = utcnow()
    _audit(
        db, actor, "formula.approve", "formula_version", formula.id, version=f"{formula.formula_code}@v{formula.version_no}",
        summary=f"配方审核通过：{formula.formula_code} v{formula.version_no}", detail={"comment": comment},
    )
    record_approval(
        db, actor=actor, target_type="formula_version", target_id=formula.id,
        target_version=f"{formula.formula_code}@v{formula.version_no}",
        gate="REVIEW", decision="approved", comment=comment, tenant_id=actor.tenant_id,
    )
    db.commit()
    db.refresh(formula)
    return get_formula(db, actor, formula.id)


def publish_formula(db: Session, actor: UserContext, formula_id: str, comment: str = "") -> dict[str, Any]:
    _require(actor, "master_data.publish")
    formula = _load_formula(db, actor, formula_id)
    if formula.status == MD_PUBLISHED:
        raise conflict(
            "PUBLISHED_IMMUTABLE",
            "配方已发布，不可重复发布或就地修改",
            errors=[{"field": "status", "reason": "published_immutable", "current": formula.status}],
        )
    if formula.status != MD_APPROVED:
        raise _invalid_state("配方版本", formula.status, "发布")
    _self_review_forbidden(
        db, actor, formula.created_by, "formula_version", formula.id, "publish",
        version=f"{formula.formula_code}@v{formula.version_no}",
    )
    if formula.valid_from is None:
        formula.valid_from = date.today()
    previous = list(
        db.scalars(
            select(FormulaVersion).where(
                FormulaVersion.tenant_id == actor.tenant_id,
                FormulaVersion.formula_code == formula.formula_code,
                FormulaVersion.id != formula.id,
                FormulaVersion.status == MD_PUBLISHED,
            )
        ).all()
    )
    for old in previous:
        old.status = MD_SUPERSEDED
    formula.status = MD_PUBLISHED
    _audit(
        db, actor, "formula.publish", "formula_version", formula.id, version=f"{formula.formula_code}@v{formula.version_no}",
        summary=f"发布配方：{formula.formula_code} v{formula.version_no}",
        detail={"comment": comment, "superseded_ids": [old.id for old in previous]},
    )
    record_approval(
        db, actor=actor, target_type="formula_version", target_id=formula.id,
        target_version=f"{formula.formula_code}@v{formula.version_no}",
        gate="PUBLISH", decision="approved", comment=comment, tenant_id=actor.tenant_id,
    )
    db.commit()
    db.refresh(formula)
    return get_formula(db, actor, formula.id)


def retire_formula(db: Session, actor: UserContext, formula_id: str, reason: str = "") -> dict[str, Any]:
    _require(actor, "master_data.publish")
    formula = _load_formula(db, actor, formula_id)
    if formula.status not in {MD_PUBLISHED, MD_APPROVED}:
        raise _invalid_state("配方版本", formula.status, "停用/归档")
    formula.status = MD_ARCHIVED
    _audit(
        db, actor, "formula.retire", "formula_version", formula.id, version=f"{formula.formula_code}@v{formula.version_no}",
        summary=f"停用/归档配方：{formula.formula_code} v{formula.version_no}", detail={"reason": reason},
    )
    record_approval(
        db, actor=actor, target_type="formula_version", target_id=formula.id,
        target_version=f"{formula.formula_code}@v{formula.version_no}",
        gate="RETIRE", decision="approved", comment=reason, tenant_id=actor.tenant_id,
    )
    db.commit()
    db.refresh(formula)
    return get_formula(db, actor, formula.id)


# ---------------------------------------------------------------- 工艺窗口
def _normalize_process_param(raw: Any, idx: int, default_stage: str) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise AppError(
            422, "PROCESS_WINDOW_VALIDATION_FAILED", f"第 {idx + 1} 个工艺参数格式无效",
            errors=[{"field": f"params[{idx}]", "reason": "必须为对象"}],
        )
    code = _text(raw.get("param_code") or raw.get("code"))
    if not code:
        raise AppError(
            422, "PROCESS_WINDOW_VALIDATION_FAILED", f"第 {idx + 1} 个参数缺少 param_code",
            errors=[{"field": f"params[{idx}].param_code", "reason": "必填"}],
        )
    name = _text(raw.get("param_name") or raw.get("name")) or code
    stage = _text(raw.get("stage")) or default_stage or "注塑"
    unit = _text(raw.get("unit"))
    values: dict[str, float | None] = {}
    for field in ("min_val", "typ_val", "max_val"):
        value = raw.get(field)
        if value is None or value == "":
            values[field] = None
        else:
            try:
                parsed = float(value)
            except (TypeError, ValueError):
                raise AppError(
                    422, "PROCESS_WINDOW_VALIDATION_FAILED", f"参数 {code} 的 {field} 必须为数值",
                    errors=[{"field": f"params[{idx}].{field}", "reason": "必须为数值"}],
                )
            if not math.isfinite(parsed):
                raise AppError(
                    422, "PROCESS_WINDOW_VALIDATION_FAILED", f"参数 {code} 的 {field} 必须为有限数值",
                    errors=[{"field": f"params[{idx}].{field}", "reason": "必须为有限数值"}],
                )
            values[field] = parsed
    condition_raw = raw.get("condition")
    if condition_raw in (None, ""):
        condition_raw = raw.get("condition_json")
    if isinstance(condition_raw, str):
        try:
            condition_raw = json.loads(condition_raw) if condition_raw.strip() else {}
        except ValueError:
            raise AppError(
                422, "PROCESS_WINDOW_VALIDATION_FAILED", f"参数 {code} 的 condition 必须为 JSON 对象",
                errors=[{"field": f"params[{idx}].condition", "reason": "必须为 JSON 对象"}],
            )
    if condition_raw is None:
        condition_raw = {}
    if not isinstance(condition_raw, dict):
        raise AppError(
            422, "PROCESS_WINDOW_VALIDATION_FAILED", f"参数 {code} 的 condition 必须为 JSON 对象",
            errors=[{"field": f"params[{idx}].condition", "reason": "必须为 JSON 对象"}],
        )
    applicability_raw = raw.get("applicability")
    if applicability_raw in (None, ""):
        applicability_raw = raw.get("applicability_json")
    if isinstance(applicability_raw, str):
        try:
            applicability_raw = json.loads(applicability_raw) if applicability_raw.strip() else {}
        except ValueError:
            applicability_raw = {"text": applicability_raw}
    if applicability_raw is None:
        applicability_raw = {}
    if not isinstance(applicability_raw, dict):
        applicability_raw = {"text": str(applicability_raw)}
    return {
        "stage": stage,
        "param_code": code,
        "param_name": name,
        "min_val": values["min_val"],
        "typ_val": values["typ_val"],
        "max_val": values["max_val"],
        "unit": unit,
        "condition_json": normalize_condition(condition_raw),
        "applicability_json": applicability_raw,
        "risk_notes": _text(raw.get("risk_notes")),
        "source_asset_id": _text(raw.get("source_asset_id")) or None,
    }


def _validate_process_params(params: list[dict[str, Any]]) -> None:
    if not params:
        raise AppError(
            422, "PROCESS_WINDOW_VALIDATION_FAILED", "工艺窗口至少需要一个参数",
            errors=[{"field": "params", "reason": "至少一个参数"}],
        )
    errors: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for idx, p in enumerate(params):
        code = p["param_code"]
        key = (p["stage"], code)
        if key in seen:
            errors.append({"field": f"params[{idx}].param_code", "reason": f"同一阶段参数重复：{code}"})
        seen.add(key)
        if not p["unit"]:
            errors.append({"field": f"params[{idx}].unit", "reason": f"参数 {code} 必须带可解析的单位"})
        lo, typ, hi = p.get("min_val"), p.get("typ_val"), p.get("max_val")
        if lo is None and typ is None and hi is None:
            errors.append({"field": f"params[{idx}]", "reason": f"参数 {code} 至少提供最小值/典型值/最大值之一"})
            continue
        if lo is not None and typ is not None and lo > typ:
            errors.append({
                "field": f"params[{idx}].min_val",
                "reason": f"参数 {code} 上下界顺序错误：最小值 {lo} 大于典型值 {typ}",
            })
        if typ is not None and hi is not None and typ > hi:
            errors.append({
                "field": f"params[{idx}].max_val",
                "reason": f"参数 {code} 上下界顺序错误：典型值 {typ} 大于最大值 {hi}",
            })
        if lo is not None and hi is not None and lo > hi:
            errors.append({
                "field": f"params[{idx}].max_val",
                "reason": f"参数 {code} 上下界顺序错误：最大值 {hi} 小于最小值 {lo}",
            })
    if errors:
        raise AppError(
            422, "PROCESS_WINDOW_VALIDATION_FAILED", f"工艺窗口校验失败：{errors[0]['reason']}",
            detail="; ".join(f"{e['field']}: {e['reason']}" for e in errors), errors=errors,
        )


def _group_rows(db: Session, tenant_id: str, group_id: str) -> list[ProcessWindow]:
    return list(
        db.scalars(
            select(ProcessWindow).where(
                ProcessWindow.tenant_id == tenant_id, ProcessWindow.window_group_id == group_id
            ).order_by(ProcessWindow.created_at.asc(), ProcessWindow.param_code.asc())
        ).all()
    )


def _process_actions(user: UserContext, rows: list[ProcessWindow]) -> dict[str, bool]:
    if not rows:
        return {"submit_review": False, "approve": False, "publish": False, "retire": False}
    statuses = {r.status for r in rows}
    created_by = rows[0].created_by
    can_write = user_can(user, "master_data.write")
    can_review = user_can(user, "master_data.review")
    can_publish = user_can(user, "master_data.publish")
    not_creator = not created_by or created_by != user.id
    return {
        "submit_review": bool(can_write and statuses <= {MD_DRAFT, MD_REJECTED}),
        "approve": bool(can_review and statuses == {MD_PENDING_REVIEW} and not_creator),
        "publish": bool(can_publish and statuses == {MD_APPROVED} and not_creator),
        "retire": bool(can_publish and statuses <= {MD_PUBLISHED, MD_APPROVED}),
    }


def _serialize_process_row(row: ProcessWindow) -> dict[str, Any]:
    return {
        "id": row.id,
        "window_group_id": row.window_group_id,
        "stage": row.stage,
        "param_code": row.param_code,
        "param_name": row.param_name,
        "min_val": row.min_val,
        "typ_val": row.typ_val,
        "max_val": row.max_val,
        "unit": row.unit or "",
        "condition": row.condition_json or {},
        "condition_json": row.condition_json or {},
        "applicability": row.applicability_json or {},
        "applicability_json": row.applicability_json or {},
        "risk_notes": row.risk_notes or "",
        "source_asset_id": row.source_asset_id,
    }


def _serialize_process_group(
    rows: list[ProcessWindow],
    product: Product | None,
    user: UserContext,
    *,
    detail: bool,
) -> dict[str, Any]:
    first = rows[0]
    params = [_serialize_process_row(r) for r in sorted(rows, key=lambda r: (r.stage or "", r.param_code))]
    data: dict[str, Any] = {
        "id": first.window_group_id,
        "window_group_id": first.window_group_id,
        "product_id": first.product_id,
        "product_name": product.name if product else None,
        "product_grade_code": product.grade_code if product else None,
        "polymer_code": product.polymer_code if product else None,
        "formula_version_id": first.formula_version_id,
        "basis_formula_ref": first.basis_formula_ref or "",
        "stage": first.stage or "",
        "stages": sorted({r.stage for r in rows if r.stage}),
        "status": first.status,
        "status_label": _status_label(first.status),
        "version_no": first.version_no,
        "param_count": len(rows),
        "risk_notes": [r.risk_notes for r in rows if r.risk_notes],
        "is_demo": bool(first.is_demo),
        "created_by": first.created_by,
        "created_at": min(r.created_at for r in rows),
        "updated_at": max(r.updated_at for r in rows),
        "params": params,
    }
    if detail:
        data["allowed_actions"] = _process_actions(user, rows)
    return data


def _group_process_rows(
    rows: list[ProcessWindow],
    products: dict[str, Product],
    user: UserContext,
    *,
    detail: bool = False,
) -> list[dict[str, Any]]:
    grouped: dict[str, list[ProcessWindow]] = {}
    for row in rows:
        grouped.setdefault(row.window_group_id, []).append(row)
    result = [
        _serialize_process_group(
            group, products.get(group[0].product_id) if group[0].product_id else None, user, detail=detail
        )
        for group in grouped.values()
    ]
    result.sort(key=lambda item: (item["updated_at"], item["created_at"]), reverse=True)
    return result


def _validate_process_basis(
    db: Session,
    actor: UserContext,
    *,
    product_id: str | None,
    formula_version_id: str | None,
    basis_formula_ref: str,
    version_no: int,
    payload: dict[str, Any],
) -> dict[str, Any]:
    if version_no < 1:
        raise validation_error("version_no 必须 >= 1", errors=[{"field": "version_no", "reason": "必须 >= 1"}])
    if not product_id and not formula_version_id and not basis_formula_ref:
        raise AppError(
            422, "PROCESS_WINDOW_VALIDATION_FAILED", "工艺窗口必须关联产品、配方版本或依据文件编号",
            errors=[{"field": "basis_formula_ref", "reason": "至少提供 product_id / formula_version_id / basis_formula_ref 之一"}],
        )
    product: Product | None = None
    if product_id:
        product = _load_product(db, actor, product_id)
    formula: FormulaVersion | None = None
    if formula_version_id:
        formula = db.get(FormulaVersion, formula_version_id)
        if formula is None or formula.tenant_id != actor.tenant_id:
            raise not_found("配方版本", formula_version_id)
        if product is None:
            product = db.get(Product, formula.product_id)
            product_id = formula.product_id
        elif formula.product_id != product.id:
            raise AppError(
                422, "PROCESS_WINDOW_VALIDATION_FAILED", "formula_version_id 与 product_id 不一致",
                errors=[{"field": "formula_version_id", "reason": "配方版本不属于所选产品"}],
            )
        if not basis_formula_ref:
            basis_formula_ref = f"{formula.formula_code}@v{formula.version_no}"
    if not basis_formula_ref:
        basis_formula_ref = product.grade_code if product else ""
    return {
        "product_id": product_id or None,
        "formula_version_id": formula_version_id or None,
        "basis_formula_ref": basis_formula_ref,
        "version_no": version_no,
        "product": product,
    }


def _process_payload_params(data: dict[str, Any], default_stage: str) -> list[dict[str, Any]]:
    raw = data.get("params")
    if not isinstance(raw, list) or not raw:
        raise AppError(
            422, "PROCESS_WINDOW_VALIDATION_FAILED", "params 至少需要一个工艺参数",
            errors=[{"field": "params", "reason": "至少一个参数"}],
        )
    return [_normalize_process_param(p, idx, default_stage) for idx, p in enumerate(raw)]


def list_process_windows(
    db: Session,
    user: UserContext,
    *,
    product_id: str | None = None,
    status: str | None = None,
    q: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    privileged = _privileged(user)
    stmt = select(ProcessWindow).where(ProcessWindow.tenant_id == user.tenant_id)
    if not privileged:
        stmt = stmt.where(ProcessWindow.status == MD_PUBLISHED)
    if product_id:
        stmt = stmt.where(ProcessWindow.product_id == product_id)
    if status:
        stmt = stmt.where(ProcessWindow.status == status)
    rows = list(db.scalars(stmt.order_by(ProcessWindow.created_at.asc(), ProcessWindow.param_code.asc())).all())
    grouped: dict[str, list[ProcessWindow]] = {}
    for row in rows:
        grouped.setdefault(row.window_group_id, []).append(row)
    product_ids = {r.product_id for r in rows if r.product_id}
    products = {
        p.id: p for p in db.scalars(
            select(Product).where(Product.tenant_id == user.tenant_id, Product.id.in_(product_ids))
        ).all()
    } if product_ids else {}
    groups = [list(v) for v in grouped.values()]
    if q:
        needle = q.strip().lower()
        filtered: list[list[ProcessWindow]] = []
        for group in groups:
            product = products.get(group[0].product_id) if group[0].product_id else None
            haystack = " ".join(
                filter(
                    None,
                    [
                        group[0].basis_formula_ref or "",
                        product.name if product else "",
                        product.grade_code if product else "",
                        product.polymer_code if product else "",
                        *[f"{r.stage} {r.param_code} {r.param_name} {r.risk_notes}" for r in group],
                    ],
                )
            ).lower()
            if needle in haystack:
                filtered.append(group)
        groups = filtered
    groups.sort(key=lambda g: (max(r.updated_at for r in g), max(r.created_at for r in g)), reverse=True)
    total = len(groups)
    page = max(1, int(page or 1))
    page_size = max(1, min(100, int(page_size or 20)))
    page_groups = groups[(page - 1) * page_size: page * page_size]
    items = [
        _serialize_process_group(g, products.get(g[0].product_id) if g[0].product_id else None, user, detail=True)
        for g in page_groups
    ]
    return {"items": items, "total": total, "page": page, "page_size": page_size}


def _load_process_group(db: Session, user: UserContext, group_id: str) -> list[ProcessWindow]:
    rows = _group_rows(db, user.tenant_id, group_id)
    if not rows:
        raise not_found("工艺窗口组", group_id)
    return rows


def get_process_window_group(db: Session, user: UserContext, group_id: str) -> dict[str, Any]:
    rows = _load_process_group(db, user, group_id)
    if not _privileged(user) and any(r.status != MD_PUBLISHED for r in rows):
        raise not_found("工艺窗口组", group_id)
    product = db.get(Product, rows[0].product_id) if rows[0].product_id else None
    return _serialize_process_group(rows, product, user, detail=True)


def create_process_window_group(db: Session, actor: UserContext, data: dict[str, Any]) -> dict[str, Any]:
    _require(actor, "master_data.write")
    default_stage = _text(data.get("stage")) or "注塑"
    params = _process_payload_params(data, default_stage)
    _validate_process_params(params)
    version_no = _coerce_int(data.get("version_no"), "version_no", default=1)
    basis = _validate_process_basis(
        db, actor,
        product_id=_text(data.get("product_id")) or None,
        formula_version_id=_text(data.get("formula_version_id")) or None,
        basis_formula_ref=_text(data.get("basis_formula_ref")),
        version_no=version_no,
        payload=data,
    )
    group_id = str(uuid.uuid4())
    for p in params:
        db.add(
            ProcessWindow(
                tenant_id=actor.tenant_id,
                window_group_id=group_id,
                product_id=basis["product_id"],
                formula_version_id=basis["formula_version_id"],
                basis_formula_ref=basis["basis_formula_ref"],
                status=MD_DRAFT,
                version_no=version_no,
                is_demo=bool(data.get("is_demo", False)),
                created_by=actor.id,
                **p,
            )
        )
    _audit(
        db, actor, "process_window.create", "process_window", group_id, version=version_no,
        summary=f"新建工艺窗口草稿：{basis['basis_formula_ref'] or group_id}",
        detail={
            "product_id": basis["product_id"], "formula_version_id": basis["formula_version_id"],
            "basis_formula_ref": basis["basis_formula_ref"], "param_codes": [p["param_code"] for p in params],
        },
    )
    db.commit()
    return get_process_window_group(db, actor, group_id)


def update_process_window_group(
    db: Session,
    actor: UserContext,
    group_id: str,
    data: dict[str, Any],
    *,
    expected_version: int | None = None,
) -> dict[str, Any]:
    _require(actor, "master_data.write")
    rows = _load_process_group(db, actor, group_id)
    statuses = {r.status for r in rows}
    if MD_PUBLISHED in statuses:
        raise conflict(
            "PUBLISHED_IMMUTABLE",
            "已发布工艺窗口不可就地修改；请新建版本",
            errors=[{"field": "status", "reason": "published_immutable", "current": MD_PUBLISHED}],
        )
    if not statuses <= {MD_DRAFT, MD_REJECTED}:
        raise _invalid_state("工艺窗口组", sorted(statuses)[0], "编辑")
    first = rows[0]
    if expected_version is not None and int(expected_version) != int(first.version_no):
        raise _version_conflict("工艺窗口组", expected_version, first.version_no)

    default_stage = _text(data.get("stage")) if "stage" in data else (first.stage or "注塑")
    if "params" in data:
        params = _process_payload_params(data, default_stage)
    else:
        params = [
            {
                "stage": r.stage, "param_code": r.param_code, "param_name": r.param_name,
                "min_val": r.min_val, "typ_val": r.typ_val, "max_val": r.max_val, "unit": r.unit,
                "condition_json": r.condition_json or {}, "applicability_json": r.applicability_json or {},
                "risk_notes": r.risk_notes or "", "source_asset_id": r.source_asset_id,
            }
            for r in sorted(rows, key=lambda r: (r.stage or "", r.param_code))
        ]
    _validate_process_params(params)
    product_id = _text(data.get("product_id")) if "product_id" in data else first.product_id
    formula_version_id = _text(data.get("formula_version_id")) if "formula_version_id" in data else first.formula_version_id
    basis_ref = _text(data.get("basis_formula_ref")) if "basis_formula_ref" in data else (first.basis_formula_ref or "")
    version_no = _coerce_int(data.get("version_no"), "version_no", default=first.version_no)
    basis = _validate_process_basis(
        db, actor, product_id=product_id or None, formula_version_id=formula_version_id or None,
        basis_formula_ref=basis_ref, version_no=version_no, payload=data,
    )
    is_demo = bool(data["is_demo"]) if data.get("is_demo") is not None and "is_demo" in data else bool(first.is_demo)
    created_at = min(r.created_at for r in rows)
    created_by = first.created_by
    status = first.status
    db.execute(delete(ProcessWindow).where(ProcessWindow.tenant_id == actor.tenant_id, ProcessWindow.window_group_id == group_id))
    for p in params:
        db.add(
            ProcessWindow(
                tenant_id=actor.tenant_id,
                window_group_id=group_id,
                product_id=basis["product_id"],
                formula_version_id=basis["formula_version_id"],
                basis_formula_ref=basis["basis_formula_ref"],
                status=status,
                version_no=version_no,
                is_demo=is_demo,
                created_by=created_by,
                created_at=created_at,
                **p,
            )
        )
    _audit(
        db, actor, "process_window.update", "process_window", group_id, version=version_no,
        summary=f"更新工艺窗口草稿：{basis['basis_formula_ref'] or group_id}",
        detail={"changed_fields": sorted(data.keys()), "param_codes": [p["param_code"] for p in params]},
    )
    db.commit()
    return get_process_window_group(db, actor, group_id)


def submit_process_window_review(db: Session, actor: UserContext, group_id: str) -> dict[str, Any]:
    _require(actor, "master_data.write")
    rows = _load_process_group(db, actor, group_id)
    statuses = {r.status for r in rows}
    if not statuses <= {MD_DRAFT, MD_REJECTED}:
        raise _invalid_state("工艺窗口组", sorted(statuses)[0], "提交审核")
    for row in rows:
        row.status = MD_PENDING_REVIEW
    _audit(
        db, actor, "process_window.submit_review", "process_window", group_id, version=rows[0].version_no,
        summary=f"工艺窗口提交审核：{rows[0].basis_formula_ref or group_id}",
    )
    db.commit()
    return get_process_window_group(db, actor, group_id)


def approve_process_window(db: Session, actor: UserContext, group_id: str, comment: str = "") -> dict[str, Any]:
    _require(actor, "master_data.review")
    rows = _load_process_group(db, actor, group_id)
    statuses = {r.status for r in rows}
    if statuses != {MD_PENDING_REVIEW}:
        raise _invalid_state("工艺窗口组", sorted(statuses)[0], "审核通过")
    _self_review_forbidden(db, actor, rows[0].created_by, "process_window", group_id, "approve", version=rows[0].version_no)
    for row in rows:
        row.status = MD_APPROVED
    _audit(
        db, actor, "process_window.approve", "process_window", group_id, version=rows[0].version_no,
        summary=f"工艺窗口审核通过：{rows[0].basis_formula_ref or group_id}", detail={"comment": comment},
    )
    record_approval(
        db, actor=actor, target_type="process_window", target_id=group_id, target_version=rows[0].version_no,
        gate="REVIEW", decision="approved", comment=comment, tenant_id=actor.tenant_id,
    )
    db.commit()
    return get_process_window_group(db, actor, group_id)


def publish_process_window(db: Session, actor: UserContext, group_id: str, comment: str = "") -> dict[str, Any]:
    _require(actor, "master_data.publish")
    rows = _load_process_group(db, actor, group_id)
    statuses = {r.status for r in rows}
    if MD_PUBLISHED in statuses:
        raise conflict(
            "PUBLISHED_IMMUTABLE",
            "工艺窗口已发布，不可重复发布或就地修改",
            errors=[{"field": "status", "reason": "published_immutable", "current": MD_PUBLISHED}],
        )
    if statuses != {MD_APPROVED}:
        raise _invalid_state("工艺窗口组", sorted(statuses)[0], "发布")
    _self_review_forbidden(db, actor, rows[0].created_by, "process_window", group_id, "publish", version=rows[0].version_no)
    first = rows[0]
    superseded_groups: list[str] = []
    if first.product_id and first.basis_formula_ref:
        older = list(
            db.scalars(
                select(ProcessWindow).where(
                    ProcessWindow.tenant_id == actor.tenant_id,
                    ProcessWindow.product_id == first.product_id,
                    ProcessWindow.basis_formula_ref == first.basis_formula_ref,
                    ProcessWindow.status == MD_PUBLISHED,
                    ProcessWindow.window_group_id != group_id,
                    ProcessWindow.version_no < first.version_no,
                )
            ).all()
        )
        for row in older:
            row.status = MD_SUPERSEDED
            if row.window_group_id not in superseded_groups:
                superseded_groups.append(row.window_group_id)
    for row in rows:
        row.status = MD_PUBLISHED
    _audit(
        db, actor, "process_window.publish", "process_window", group_id, version=first.version_no,
        summary=f"发布工艺窗口：{first.basis_formula_ref or group_id}",
        detail={"comment": comment, "superseded_group_ids": superseded_groups},
    )
    record_approval(
        db, actor=actor, target_type="process_window", target_id=group_id, target_version=first.version_no,
        gate="PUBLISH", decision="approved", comment=comment, tenant_id=actor.tenant_id,
    )
    db.commit()
    return get_process_window_group(db, actor, group_id)


def retire_process_window(db: Session, actor: UserContext, group_id: str, reason: str = "") -> dict[str, Any]:
    _require(actor, "master_data.publish")
    rows = _load_process_group(db, actor, group_id)
    statuses = {r.status for r in rows}
    if not statuses <= {MD_PUBLISHED, MD_APPROVED}:
        raise _invalid_state("工艺窗口组", sorted(statuses)[0], "停用/归档")
    for row in rows:
        row.status = MD_ARCHIVED
    _audit(
        db, actor, "process_window.retire", "process_window", group_id, version=rows[0].version_no,
        summary=f"停用/归档工艺窗口：{rows[0].basis_formula_ref or group_id}", detail={"reason": reason},
    )
    record_approval(
        db, actor=actor, target_type="process_window", target_id=group_id, target_version=rows[0].version_no,
        gate="RETIRE", decision="approved", comment=reason, tenant_id=actor.tenant_id,
    )
    db.commit()
    return get_process_window_group(db, actor, group_id)


# ---------------------------------------------------------------- 产品参考图（SVG）
def _hex_luminance(hex_color: str) -> float:
    value = hex_color.lstrip("#")
    if len(value) == 3:
        value = "".join(ch * 2 for ch in value)
    try:
        r, g, b = (int(value[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    except (ValueError, IndexError):
        return 0.5

    def lin(channel: float) -> float:
        return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4

    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def _safe_hex(value: str | None) -> str:
    raw = _text(value)
    match = _HEX_RE.match(raw)
    if not match:
        return "#C8C8C8"
    body = match.group(1)
    if len(body) == 3:
        body = "".join(ch * 2 for ch in body)
    return "#" + body.upper()


def product_image_svg(product: Product) -> str:
    """根据产品颜色/牌号/聚合物生成参考图 SVG（无敏感信息，仅外观示意）。"""
    color = _safe_hex(product.color_hex)
    lum = _hex_luminance(color)
    on_color = "#0B1220" if lum > 0.55 else "#FFFFFF"
    grade = _html_escape(product.grade_code or "—")
    polymer = _html_escape(product.polymer_code or "—")
    color_name = _html_escape(product.color or "未指定颜色")
    tags = [str(t) for t in (product.shape_tags_json or [])][:3]
    tag_text = " · ".join(_html_escape(t) for t in tags) if tags else "标准粒料"
    footer = "小塑 AI · 产品参考图（仅作外观示意，非实物照片）" + (" · 演示数据" if product.is_demo else "")
    pellets = []
    for row in range(3):
        for col in range(4):
            cx = 68 + col * 50 + (row % 2) * 18
            cy = 96 + row * 54
            shade = "rgba(255,255,255,0.30)" if (row + col) % 3 == 0 else "rgba(255,255,255,0.14)"
            pellets.append(f'<circle cx="{cx}" cy="{cy}" r="17" fill="{color}" stroke="{shade}" stroke-width="3"/>')
            pellets.append(f'<ellipse cx="{cx - 5}" cy="{cy - 6}" rx="5" ry="3" fill="rgba(255,255,255,0.35)"/>')
    return "\n".join([
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 360" width="640" height="360" role="img" '
        f'aria-label="{polymer} {grade} 产品参考图">',
        "<defs>",
        '<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">',
        '<stop offset="0" stop-color="#F7F9FC"/><stop offset="1" stop-color="#E9EEF5"/>',
        "</linearGradient>",
        '<linearGradient id="swatch" x1="0" y1="0" x2="0" y2="1">',
        f'<stop offset="0" stop-color="{color}"/><stop offset="1" stop-color="{color}" stop-opacity="0.82"/>',
        "</linearGradient>",
        "</defs>",
        '<rect width="640" height="360" rx="28" fill="url(#bg)"/>',
        '<circle cx="598" cy="36" r="120" fill="#0F766E" opacity="0.06"/>',
        '<g font-family="Segoe UI, Microsoft YaHei, PingFang SC, sans-serif">',
        '<text x="40" y="44" font-size="15" fill="#64748B" letter-spacing="2">小塑 AI · 产品参考图</text>',
        f'<rect x="40" y="64" width="248" height="224" rx="30" fill="url(#swatch)"/>',
        f'<rect x="40" y="64" width="248" height="224" rx="30" fill="none" stroke="rgba(15,23,42,0.08)" stroke-width="2"/>',
        "".join(pellets),
        f'<text x="64" y="270" font-size="16" fill="{on_color}" opacity="0.85">{color_name}</text>',
        f'<text x="330" y="96" font-size="14" fill="#64748B" letter-spacing="2">POLYMER</text>',
        f'<text x="330" y="148" font-size="46" font-weight="700" fill="#0F172A">{polymer}</text>',
        f'<text x="330" y="196" font-size="28" font-weight="600" fill="#1E293B">{grade}</text>',
        f'<text x="330" y="232" font-size="17" fill="#475569">{color_name}</text>',
        f'<rect x="330" y="252" width="10" height="10" rx="2" fill="{color}" stroke="#CBD5E1"/>',
        f'<text x="348" y="262" font-size="14" fill="#64748B">{tag_text}</text>',
        '<rect x="330" y="286" width="232" height="1" fill="#CBD5E1"/>',
        f'<text x="40" y="344" font-size="12" fill="#94A3B8">{_html_escape(footer)}</text>',
        "</g>",
        "</svg>",
    ])
