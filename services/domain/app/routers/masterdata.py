"""结构化主数据 API：产品、物性、配方、工艺窗口（前缀 /api/v1）。"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from ..auth import UserContext
from ..db import get_db
from ..deps import get_current_user, require_permission
from ..errors import not_found
from ..models import Product
from ..services import masterdata as svc

router = APIRouter(prefix="/api/v1", tags=["masterdata"])


# ---------------------------------------------------------------- 请求模型
class _Base(BaseModel):
    model_config = ConfigDict(extra="ignore")


class ActionBody(_Base):
    comment: str = ""


class RetireBody(_Base):
    reason: str = ""


class ProductCreate(_Base):
    grade_code: str
    name: str
    supplier: str
    polymer_code: str
    material_category: str = "工程塑料"
    reinforcement: str = ""
    color: str = ""
    color_hex: str = "#C8C8C8"
    shape_tags: list[str] | str = Field(default_factory=list)
    features: list[str] | str = Field(default_factory=list)
    application_tags: list[str] | str = Field(default_factory=list)
    process_methods: list[str] | str = Field(default_factory=list)
    compliance: list[str] | str = Field(default_factory=list)
    supplier_status: str = "正常"
    commercial_status: str = "量产"
    availability_status: str = "可用"
    cost_min: float | str | None = None
    cost_max: float | str | None = None
    cost_currency: str = "CNY"
    cost_basis: str = "演示估算"
    valid_from: Any = None
    valid_to: Any = None
    source_asset_id: str | None = None
    is_demo: bool = False


class ProductUpdate(_Base):
    grade_code: str | None = None
    name: str | None = None
    supplier: str | None = None
    polymer_code: str | None = None
    material_category: str | None = None
    reinforcement: str | None = None
    color: str | None = None
    color_hex: str | None = None
    shape_tags: list[str] | str | None = None
    features: list[str] | str | None = None
    application_tags: list[str] | str | None = None
    process_methods: list[str] | str | None = None
    compliance: list[str] | str | None = None
    supplier_status: str | None = None
    commercial_status: str | None = None
    availability_status: str | None = None
    cost_min: float | str | None = None
    cost_max: float | str | None = None
    cost_currency: str | None = None
    cost_basis: str | None = None
    valid_from: Any = None
    valid_to: Any = None
    source_asset_id: str | None = None
    is_demo: bool | None = None
    expected_version: int | None = None


class PropertyCreate(_Base):
    product_id: str
    property_code: str
    property_name: str = ""
    value_num: float | str | None = None
    value_text: str | None = None
    unit: str | None = ""
    test_standard: str | None = ""
    condition: dict[str, Any] | str | None = None
    condition_json: dict[str, Any] | str | None = None
    specimen: str = ""
    orientation: str = ""
    value_type: str = "typical"
    source_asset_id: str | None = None
    valid_until: Any = None
    is_demo: bool = False


class PropertyUpdate(_Base):
    product_id: str | None = None
    property_code: str | None = None
    property_name: str | None = None
    value_num: float | str | None = None
    value_text: str | None = None
    unit: str | None = None
    test_standard: str | None = None
    condition: dict[str, Any] | str | None = None
    condition_json: dict[str, Any] | str | None = None
    specimen: str | None = None
    orientation: str | None = None
    value_type: str | None = None
    source_asset_id: str | None = None
    valid_until: Any = None
    is_demo: bool | None = None
    expected_version: int | None = None


class FormulaComponentIn(_Base):
    component_code: str
    component_name: str = ""
    role: str = "other"
    mass_pct: float | str
    min_pct: float | str | None = None
    max_pct: float | str | None = None
    tolerance_pct: float | str | None = None
    add_stage: str = ""
    supplier_code: str = ""
    unit_cost_per_kg: float | str | None = None
    price_currency: str = "CNY"
    price_valid_until: Any = None
    source: str = ""
    evidence_asset_id: str | None = None
    evidence_asset_key: str | None = None
    notes: str = ""


class FormulaCreate(_Base):
    product_id: str
    formula_code: str
    version_no: int = 1
    name: str = ""
    purpose: str = ""
    base_polymer_code: str | None = None
    base_polymer_id: str | None = None
    components: list[FormulaComponentIn]
    source: str = "internal"
    confidentiality: str = "internal"
    valid_from: Any = None
    valid_to: Any = None
    is_demo: bool = False


class FormulaUpdate(_Base):
    product_id: str | None = None
    formula_code: str | None = None
    version_no: int | None = None
    name: str | None = None
    purpose: str | None = None
    base_polymer_code: str | None = None
    base_polymer_id: str | None = None
    components: list[FormulaComponentIn] | None = None
    source: str | None = None
    confidentiality: str | None = None
    valid_from: Any = None
    valid_to: Any = None
    is_demo: bool | None = None
    expected_version: int | None = None


class ProcessParamIn(_Base):
    stage: str | None = None
    param_code: str
    param_name: str = ""
    min_val: float | str | None = None
    typ_val: float | str | None = None
    max_val: float | str | None = None
    unit: str = ""
    condition: dict[str, Any] | str | None = None
    condition_json: dict[str, Any] | str | None = None
    applicability: dict[str, Any] | str | None = None
    applicability_json: dict[str, Any] | str | None = None
    risk_notes: str = ""
    source_asset_id: str | None = None


class ProcessCreate(_Base):
    product_id: str | None = None
    formula_version_id: str | None = None
    basis_formula_ref: str = ""
    stage: str = "注塑"
    version_no: int = 1
    is_demo: bool = False
    params: list[ProcessParamIn]


class ProcessUpdate(_Base):
    product_id: str | None = None
    formula_version_id: str | None = None
    basis_formula_ref: str | None = None
    stage: str | None = None
    version_no: int | None = None
    is_demo: bool | None = None
    params: list[ProcessParamIn] | None = None
    expected_version: int | None = None


def _dump(model: BaseModel, *, exclude: set[str] | None = None) -> dict[str, Any]:
    data = model.model_dump(exclude_unset=True)
    for key in exclude or set():
        data.pop(key, None)
    return data


# ---------------------------------------------------------------- 产品
@router.get("/products")
def list_products(
    status: str | None = Query(default=None),
    polymer: str | None = Query(default=None),
    q: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: UserContext = Depends(require_permission("master_data.read")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.list_products(db, user, status=status, polymer=polymer, q=q, page=page, page_size=page_size)


@router.post("/products")
def create_product(
    body: ProductCreate,
    user: UserContext = Depends(require_permission("master_data.write")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.create_product(db, user, body.model_dump())


@router.get("/products/{product_id}/image")
def product_image(product_id: str, db: Session = Depends(get_db)) -> Response:
    """产品参考图：无敏感信息，按约定不要求认证。"""
    product = db.get(Product, product_id)
    if product is None:
        raise not_found("产品", product_id)
    svg = svc.product_image_svg(product)
    return Response(
        content=svg,
        media_type="image/svg+xml; charset=utf-8",
        headers={
            "Cache-Control": "public, max-age=300",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'",
        },
    )


@router.get("/products/{product_id}")
def get_product(
    product_id: str,
    user: UserContext = Depends(require_permission("master_data.read")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.get_product(db, user, product_id)


@router.patch("/products/{product_id}")
def update_product(
    product_id: str,
    body: ProductUpdate,
    expected_version: int | None = Query(default=None),
    user: UserContext = Depends(require_permission("master_data.write")),
    db: Session = Depends(get_db),
) -> dict:
    data = _dump(body, exclude={"expected_version"})
    expected = expected_version if expected_version is not None else body.expected_version
    return svc.update_product(db, user, product_id, data, expected_version=expected)


@router.post("/products/{product_id}/submit-review")
def submit_product_review(
    product_id: str,
    user: UserContext = Depends(require_permission("master_data.write")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.submit_product_review(db, user, product_id)


@router.post("/products/{product_id}/approve")
def approve_product(
    product_id: str,
    body: ActionBody | None = None,
    user: UserContext = Depends(require_permission("master_data.review")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.approve_product(db, user, product_id, comment=(body.comment if body else ""))


@router.post("/products/{product_id}/publish")
def publish_product(
    product_id: str,
    body: ActionBody | None = None,
    user: UserContext = Depends(require_permission("master_data.publish")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.publish_product(db, user, product_id, comment=(body.comment if body else ""))


@router.post("/products/{product_id}/retire")
def retire_product(
    product_id: str,
    body: RetireBody | None = None,
    user: UserContext = Depends(require_permission("master_data.publish")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.retire_product(db, user, product_id, reason=(body.reason if body else ""))


# ---------------------------------------------------------------- 物性
@router.get("/datasheets")
def list_datasheets(
    user: UserContext = Depends(require_permission("master_data.read")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.list_datasheets(db, user)


@router.get("/datasheets/{product_id}")
def get_datasheet(
    product_id: str,
    user: UserContext = Depends(require_permission("master_data.read")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.get_datasheet(db, user, product_id)


@router.get("/property-values")
def list_property_values(
    product_id: str | None = Query(default=None),
    status: str | None = Query(default=None),
    q: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: UserContext = Depends(require_permission("master_data.read")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.list_property_values(db, user, product_id=product_id, status=status, q=q, page=page, page_size=page_size)


@router.post("/property-values")
def create_property_value(
    body: PropertyCreate,
    user: UserContext = Depends(require_permission("master_data.write")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.create_property_value(db, user, body.model_dump())


@router.get("/property-values/{property_id}")
def get_property_value(
    property_id: str,
    user: UserContext = Depends(require_permission("master_data.read")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.get_property_value(db, user, property_id)


@router.patch("/property-values/{property_id}")
def update_property_value(
    property_id: str,
    body: PropertyUpdate,
    expected_version: int | None = Query(default=None),
    user: UserContext = Depends(require_permission("master_data.write")),
    db: Session = Depends(get_db),
) -> dict:
    data = _dump(body, exclude={"expected_version"})
    expected = expected_version if expected_version is not None else body.expected_version
    return svc.update_property_value(db, user, property_id, data, expected_version=expected)


@router.post("/property-values/{property_id}/submit-review")
def submit_property_review(
    property_id: str,
    user: UserContext = Depends(require_permission("master_data.write")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.submit_property_review(db, user, property_id)


@router.post("/property-values/{property_id}/approve")
def approve_property(
    property_id: str,
    body: ActionBody | None = None,
    user: UserContext = Depends(require_permission("master_data.review")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.approve_property(db, user, property_id, comment=(body.comment if body else ""))


@router.post("/property-values/{property_id}/publish")
def publish_property(
    property_id: str,
    body: ActionBody | None = None,
    user: UserContext = Depends(require_permission("master_data.publish")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.publish_property(db, user, property_id, comment=(body.comment if body else ""))


@router.post("/property-values/{property_id}/retire")
def retire_property(
    property_id: str,
    body: RetireBody | None = None,
    user: UserContext = Depends(require_permission("master_data.publish")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.retire_property(db, user, property_id, reason=(body.reason if body else ""))


# ---------------------------------------------------------------- 配方
@router.get("/formulas")
def list_formulas(
    product_id: str | None = Query(default=None),
    status: str | None = Query(default=None),
    q: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: UserContext = Depends(require_permission("master_data.read")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.list_formulas(db, user, product_id=product_id, status=status, q=q, page=page, page_size=page_size)


@router.post("/formulas")
def create_formula(
    body: FormulaCreate,
    user: UserContext = Depends(require_permission("master_data.write")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.create_formula(db, user, body.model_dump())


@router.get("/formulas/{formula_id}")
def get_formula(
    formula_id: str,
    user: UserContext = Depends(require_permission("master_data.read")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.get_formula(db, user, formula_id)


@router.patch("/formulas/{formula_id}")
def update_formula(
    formula_id: str,
    body: FormulaUpdate,
    expected_version: int | None = Query(default=None),
    user: UserContext = Depends(require_permission("master_data.write")),
    db: Session = Depends(get_db),
) -> dict:
    data = _dump(body, exclude={"expected_version"})
    expected = expected_version if expected_version is not None else body.expected_version
    return svc.update_formula(db, user, formula_id, data, expected_version=expected)


@router.post("/formulas/{formula_id}/submit-review")
def submit_formula_review(
    formula_id: str,
    user: UserContext = Depends(require_permission("master_data.write")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.submit_formula_review(db, user, formula_id)


@router.post("/formulas/{formula_id}/approve")
def approve_formula(
    formula_id: str,
    body: ActionBody | None = None,
    user: UserContext = Depends(require_permission("master_data.review")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.approve_formula(db, user, formula_id, comment=(body.comment if body else ""))


@router.post("/formulas/{formula_id}/publish")
def publish_formula(
    formula_id: str,
    body: ActionBody | None = None,
    user: UserContext = Depends(require_permission("master_data.publish")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.publish_formula(db, user, formula_id, comment=(body.comment if body else ""))


@router.post("/formulas/{formula_id}/retire")
def retire_formula(
    formula_id: str,
    body: RetireBody | None = None,
    user: UserContext = Depends(require_permission("master_data.publish")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.retire_formula(db, user, formula_id, reason=(body.reason if body else ""))


# ---------------------------------------------------------------- 工艺窗口
@router.get("/process-windows")
def list_process_windows(
    product_id: str | None = Query(default=None),
    status: str | None = Query(default=None),
    q: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: UserContext = Depends(require_permission("master_data.read")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.list_process_windows(db, user, product_id=product_id, status=status, q=q, page=page, page_size=page_size)


@router.post("/process-windows")
def create_process_window(
    body: ProcessCreate,
    user: UserContext = Depends(require_permission("master_data.write")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.create_process_window_group(db, user, body.model_dump())


@router.get("/process-windows/{group_id}")
def get_process_window(
    group_id: str,
    user: UserContext = Depends(require_permission("master_data.read")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.get_process_window_group(db, user, group_id)


@router.patch("/process-windows/{group_id}")
def update_process_window(
    group_id: str,
    body: ProcessUpdate,
    expected_version: int | None = Query(default=None),
    user: UserContext = Depends(require_permission("master_data.write")),
    db: Session = Depends(get_db),
) -> dict:
    data = _dump(body, exclude={"expected_version"})
    expected = expected_version if expected_version is not None else body.expected_version
    return svc.update_process_window_group(db, user, group_id, data, expected_version=expected)


@router.post("/process-windows/{group_id}/submit-review")
def submit_process_window_review(
    group_id: str,
    user: UserContext = Depends(require_permission("master_data.write")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.submit_process_window_review(db, user, group_id)


@router.post("/process-windows/{group_id}/approve")
def approve_process_window(
    group_id: str,
    body: ActionBody | None = None,
    user: UserContext = Depends(require_permission("master_data.review")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.approve_process_window(db, user, group_id, comment=(body.comment if body else ""))


@router.post("/process-windows/{group_id}/publish")
def publish_process_window(
    group_id: str,
    body: ActionBody | None = None,
    user: UserContext = Depends(require_permission("master_data.publish")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.publish_process_window(db, user, group_id, comment=(body.comment if body else ""))


@router.post("/process-windows/{group_id}/retire")
def retire_process_window(
    group_id: str,
    body: RetireBody | None = None,
    user: UserContext = Depends(require_permission("master_data.publish")),
    db: Session = Depends(get_db),
) -> dict:
    return svc.retire_process_window(db, user, group_id, reason=(body.reason if body else ""))
