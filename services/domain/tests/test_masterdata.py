"""结构化主数据：产品、物性五元组、配方质量衡算与脱敏、工艺窗口上下界、审核发布职责分离与产品参考图。"""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from app.constants import DEMO_USER_IDS
from app.models import Approval, AuditEvent

pytestmark = pytest.mark.usefixtures("client")


def H(role: str = "engineer") -> dict[str, str]:
    return {"X-Xiaosu-User": DEMO_USER_IDS[role]}


def product_payload(**overrides):
    payload = {
        "grade_code": "PA66-GF30 HF",
        "name": "PA66-GF30 HF 无卤阻燃注塑级",
        "supplier": "华东新材料（演示）",
        "polymer_code": "PA66",
        "material_category": "工程塑料",
        "reinforcement": "30% 玻璃纤维",
        "color": "浅灰",
        "color_hex": "#9CA3AF",
        "shape_tags": ["颗粒", "注塑"],
        "features": ["无卤阻燃", "高强度"],
        "application_tags": ["家电结构件", "门锁支架"],
        "process_methods": ["注塑"],
        "compliance": ["RoHS", "REACH"],
        "cost_min": 22.0,
        "cost_max": 28.0,
        "cost_currency": "CNY",
        "cost_basis": "演示估算，含税，不含模具摊销",
        "valid_from": "2020-01-01",
        "valid_to": "2099-12-31",
        "is_demo": True,
    }
    payload.update(overrides)
    return payload


def create_published_product(client, creator="engineer", reviewer="quality", publisher="knowledge_admin", **overrides) -> str:
    r = client.post("/api/v1/products", headers=H(creator), json=product_payload(**overrides))
    assert r.status_code == 200, r.text
    product_id = r.json()["id"]
    assert client.post(f"/api/v1/products/{product_id}/submit-review", headers=H(creator)).status_code == 200
    r = client.post(f"/api/v1/products/{product_id}/approve", headers=H(reviewer), json={"comment": "身份与来源核对通过"})
    assert r.status_code == 200, r.text
    r = client.post(f"/api/v1/products/{product_id}/publish", headers=H(publisher), json={"comment": "同意发布"})
    assert r.status_code == 200, r.text
    return product_id


def components_base():
    return [
        {"component_code": "PA66", "component_name": "PA66 基体树脂", "role": "base_polymer", "mass_pct": 56.0, "min_pct": 54.0, "max_pct": 58.0, "unit_cost_per_kg": 28.0},
        {"component_code": "GF-30", "component_name": "无碱玻璃纤维 GF-30", "role": "glass_fiber", "mass_pct": 30.0},
        {"component_code": "FR-P", "component_name": "无卤磷系阻燃剂 FR-P", "role": "flame_retardant", "mass_pct": 10.0, "unit_cost_per_kg": 48.0},
        {"component_code": "COMP-1", "component_name": "相容剂 COMP-1", "role": "compatibilizer", "mass_pct": 2.0},
        {"component_code": "AO-1", "component_name": "抗氧体系 AO-1", "role": "antioxidant", "mass_pct": 0.5},
        {"component_code": "TOU-1", "component_name": "增韧剂 TOU-1", "role": "toughener", "mass_pct": 1.5},
    ]


def formula_payload(product_id: str, **overrides):
    payload = {
        "product_id": product_id,
        "formula_code": "PA66-GF30-HF-BASE",
        "version_no": 1,
        "name": "PA66-GF30 HF 无卤阻燃基线",
        "purpose": "基线配方（演示）",
        "components": components_base(),
        "source": "内部演示基线",
        "confidentiality": "internal",
        "valid_from": "2020-01-01",
        "valid_to": "2099-12-31",
        "is_demo": True,
    }
    payload.update(overrides)
    return payload


def process_payload(product_id: str, **overrides):
    payload = {
        "product_id": product_id,
        "basis_formula_ref": "PA66-GF30-HF-BASE@v1",
        "stage": "注塑",
        "version_no": 1,
        "params": [
            {"stage": "干燥", "param_code": "drying_temp_c", "param_name": "干燥温度", "min_val": 80, "typ_val": 85, "max_val": 90, "unit": "°C"},
            {"stage": "塑化", "param_code": "barrel_temp_c", "param_name": "料筒温度", "min_val": 245, "typ_val": 258, "max_val": 270, "unit": "°C"},
        ],
        "is_demo": True,
    }
    payload.update(overrides)
    return payload


# ---------------------------------------------------------------- 产品
def test_product_create_duplicate_patch_workflow_self_review_and_audit(client, db, engineer_headers, quality_headers, knowledge_headers, viewer_headers):
    r = client.post("/api/v1/products", headers=engineer_headers, json=product_payload())
    assert r.status_code == 200, r.text
    product = r.json()
    pid = product["id"]
    assert product["status"] == "draft"
    assert product["status_label"] == "草稿"
    assert product["version_no"] == 1
    assert product["base_polymer_id"] == pid  # 单体产品以自身为基体身份
    assert product["created_by"] == "user-engineer"
    assert product["allowed_actions"] == {"submit_review": True, "approve": False, "publish": False, "retire": False}
    assert product["image_url"] == f"/api/v1/products/{pid}/image"

    # 身份重复：供应商+牌号+颜色
    dup = client.post("/api/v1/products", headers=engineer_headers, json=product_payload(name="另一个名称"))
    assert dup.status_code == 409, dup.text
    assert dup.json()["code"] == "DUPLICATE_PRODUCT"
    assert dup.json()["errors"][0]["existing_id"] == pid
    other_color = client.post("/api/v1/products", headers=engineer_headers, json=product_payload(grade_code="PA66-GF30 HF", color="黑色", color_hex="#111827"))
    assert other_color.status_code == 200, other_color.text

    # 草稿可编辑：expected_version 乐观锁
    patch = client.patch(
        f"/api/v1/products/{pid}", headers=engineer_headers,
        json={"name": "PA66-GF30 HF 无卤阻燃注塑级（修订）", "expected_version": 1},
    )
    assert patch.status_code == 200, patch.text
    assert patch.json()["name"].endswith("（修订）")
    stale = client.patch(f"/api/v1/products/{pid}", headers=engineer_headers, json={"name": "x", "expected_version": 99})
    assert stale.status_code == 409 and stale.json()["code"] == "VERSION_CONFLICT"
    bad_hex = client.patch(f"/api/v1/products/{pid}", headers=engineer_headers, json={"color_hex": "not-a-color"})
    assert bad_hex.status_code == 422
    bad_cost = client.patch(f"/api/v1/products/{pid}", headers=engineer_headers, json={"cost_min": 30, "cost_max": 20})
    assert bad_cost.status_code == 422 and "cost_min" in bad_cost.text

    # 提交审核后不可编辑
    assert client.post(f"/api/v1/products/{pid}/submit-review", headers=engineer_headers).status_code == 200
    pending = client.get(f"/api/v1/products/{pid}", headers=quality_headers).json()
    assert pending["status"] == "pending_review"
    assert pending["allowed_actions"]["approve"] is True
    assert pending["allowed_actions"]["submit_review"] is False
    locked = client.patch(f"/api/v1/products/{pid}", headers=engineer_headers, json={"name": "不应生效"})
    assert locked.status_code == 409 and locked.json()["code"] == "INVALID_STATE_TRANSITION"
    assert client.post(f"/api/v1/products/{pid}/publish", headers=knowledge_headers, json={}).status_code == 409

    # 提交人自审 → 403 SELF_REVIEW_FORBIDDEN
    self_approve = client.post(f"/api/v1/products/{pid}/approve", headers=engineer_headers, json={"comment": "自审"})
    assert self_approve.status_code == 403, self_approve.text
    assert self_approve.json()["code"] == "SELF_REVIEW_FORBIDDEN"
    assert client.get(f"/api/v1/products/{pid}", headers=engineer_headers).json()["status"] == "pending_review"
    db.expire_all()
    denied = db.scalars(select(AuditEvent).where(AuditEvent.action == "product.approve_denied")).all()
    assert len(denied) == 1 and denied[0].result == "denied"

    # 质量审核通过
    approved = client.post(f"/api/v1/products/{pid}/approve", headers=quality_headers, json={"comment": "身份、物性与法规状态核对通过"})
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"
    assert approved.json()["status_label"] == "已审核待发布"
    assert approved.json()["allowed_actions"]["publish"] is False  # quality 无发布权限
    # 提交人即使有 publish 权限也不能发布自己的版本
    self_publish = client.post(f"/api/v1/products/{pid}/publish", headers=engineer_headers, json={})
    assert self_publish.status_code == 403
    assert self_publish.json()["code"] == "SELF_REVIEW_FORBIDDEN"
    # 无 publish 权限的审核人 → 403
    assert client.post(f"/api/v1/products/{pid}/publish", headers=quality_headers, json={}).status_code == 403

    # 另一名有发布权限的人发布
    published = client.post(f"/api/v1/products/{pid}/publish", headers=knowledge_headers, json={"comment": "同意发布"})
    assert published.status_code == 200, published.text
    data = published.json()
    assert data["status"] == "published" and data["status_label"] == "已发布"
    assert data["valid_from"] == "2020-01-01"
    assert data["allowed_actions"]["retire"] is True
    assert data["allowed_actions"]["submit_review"] is False
    assert data["allowed_actions"]["publish"] is False

    # 已发布不可就地修改/重复发布
    immutable = client.patch(f"/api/v1/products/{pid}", headers=knowledge_headers, json={"name": "改已发布"})
    assert immutable.status_code == 409 and immutable.json()["code"] == "PUBLISHED_IMMUTABLE"
    assert client.post(f"/api/v1/products/{pid}/publish", headers=knowledge_headers, json={}).status_code == 409

    # 审批与审计留痕
    db.expire_all()
    actions = {e.action for e in db.scalars(select(AuditEvent)).all()}
    assert {"product.create", "product.update", "product.submit_review", "product.approve", "product.publish"} <= actions
    approvals = client.get(f"/api/v1/products/{pid}", headers=knowledge_headers).json()
    assert approvals["allowed_actions"]["retire"] is True

    # 停用/归档：非创建人可停用；已归档不再对普通角色可见
    retired = client.post(f"/api/v1/products/{pid}/retire", headers=knowledge_headers, json={"reason": "供应商停产"})
    assert retired.status_code == 200, retired.text
    assert retired.json()["status"] == "archived"
    assert client.get(f"/api/v1/products/{pid}", headers=viewer_headers).status_code == 404
    # 停用后同身份可重新建档（重复检查排除已归档）
    reborn = client.post("/api/v1/products", headers=engineer_headers, json=product_payload())
    assert reborn.status_code == 200, reborn.text
    assert reborn.json()["id"] != pid


def test_product_visibility_detail_children_and_public_svg_image(client, engineer_headers, viewer_headers):
    # 草稿对 viewer 不可见；特权角色可见
    draft = client.post(
        "/api/v1/products", headers=engineer_headers,
        json=product_payload(grade_code="PA66-DRAFT-01", name="草稿牌号 PA66-DRAFT-01", color="本色", color_hex="#F5F5F5"),
    ).json()
    draft_id = draft["id"]
    assert client.get(f"/api/v1/products/{draft_id}", headers=viewer_headers).status_code == 404
    viewer_list = client.get("/api/v1/products", headers=viewer_headers).json()
    assert viewer_list["total"] == 0 and viewer_list["items"] == []
    engineer_list = client.get("/api/v1/products", headers=engineer_headers).json()
    assert engineer_list["total"] == 1 and engineer_list["items"][0]["status"] == "draft"

    pid = create_published_product(client)
    published = client.get(f"/api/v1/products/{pid}", headers=viewer_headers)
    assert published.status_code == 200, published.text
    data = published.json()
    assert data["status_label"] == "已发布"
    # 非特权角色成本字段脱敏/省略
    assert data["cost_min"] is None and data["cost_max"] is None and data["cost_masked"] is True
    assert data["allowed_actions"] == {"submit_review": False, "approve": False, "publish": False, "retire": False}
    assert {"properties", "formulas", "process_windows", "allowed_actions"} <= set(data)
    assert data["properties"] == [] and data["formulas"] == [] and data["process_windows"] == []
    # 特权角色可看到成本与动作
    eng_detail = client.get(f"/api/v1/products/{pid}", headers=engineer_headers).json()
    assert eng_detail["cost_min"] == 22.0 and eng_detail["cost_masked"] is False
    assert eng_detail["allowed_actions"]["retire"] is True and eng_detail["allowed_actions"]["submit_review"] is False
    # 列表筛选
    filtered = client.get("/api/v1/products", headers=viewer_headers, params={"polymer": "PA66", "q": "GF30", "status": "published"}).json()
    assert filtered["total"] == 1 and filtered["items"][0]["id"] == pid
    assert filtered["items"][0]["property_count"] == 0 and filtered["items"][0]["formula_count"] == 0
    assert client.get("/api/v1/products", headers=viewer_headers, params={"status": "draft"}).json()["total"] == 0

    # 参考图：不带认证；返回 SVG；颜色/牌号来自产品；不泄露成本等敏感字段
    image = client.get(f"/api/v1/products/{pid}/image")
    assert image.status_code == 200
    assert image.headers["content-type"].startswith("image/svg+xml")
    svg = image.text
    assert svg.lstrip().startswith("<svg")
    assert "PA66" in svg and "#9CA3AF" in svg
    assert "华东新材料" not in svg and "22.0" not in svg
    assert image.headers.get("x-content-type-options") == "nosniff"

    # SVG 注入防护：牌号中的 HTML 被转义
    xss = client.post(
        "/api/v1/products", headers=engineer_headers,
        json=product_payload(grade_code="<script>alert(1)</script>", name="XSS 测试", supplier="测试供应商", color="白", color_hex="#FFFFFF"),
    )
    assert xss.status_code == 200, xss.text
    xss_svg = client.get(f"/api/v1/products/{xss.json()['id']}/image").text
    assert "<script>alert(1)</script>" not in xss_svg
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in xss_svg


# ---------------------------------------------------------------- 物性
def test_property_five_tuple_validation_duplicate_and_publish_supersede(client, db, engineer_headers, quality_headers, knowledge_headers, viewer_headers):
    pid = create_published_product(client)
    base = {
        "product_id": pid, "property_code": "tensile_strength", "value_num": 175,
        "unit": "MPa", "test_standard": "ISO 527-2",
        "condition": {"temperature_c": 23, "humidity_pct": 50},
    }
    # 缺单位 → 拒绝；缺条件 → 拒绝；UL94 缺厚度 → 拒绝
    no_unit = client.post("/api/v1/property-values", headers=engineer_headers, json={**base, "unit": ""})
    assert no_unit.status_code == 422, no_unit.text
    body = no_unit.json()
    assert body["code"] == "PROPERTY_VALIDATION_FAILED"
    assert any(e["field"] == "unit" for e in body["errors"])
    no_cond = client.post("/api/v1/property-values", headers=engineer_headers, json={**base, "condition": {}})
    assert no_cond.status_code == 422 and no_cond.json()["code"] == "PROPERTY_VALIDATION_FAILED"
    assert any(e["field"] == "condition.temperature_c" for e in no_cond.json()["errors"])
    no_thickness = client.post(
        "/api/v1/property-values", headers=engineer_headers,
        json={"product_id": pid, "property_code": "ul94", "value_text": "V-0", "unit": "等级", "test_standard": "UL 94", "condition": {}},
    )
    assert no_thickness.status_code == 422
    assert any(e["field"] == "condition.thickness_mm" for e in no_thickness.json()["errors"])
    bad_unit = client.post("/api/v1/property-values", headers=engineer_headers, json={**base, "unit": "banana"})
    assert bad_unit.status_code == 422
    # 只读角色不能写
    assert client.post("/api/v1/property-values", headers=viewer_headers, json=base).status_code == 403

    # 合法记录：五元组 + 条件/方法/单位/值类型
    created = client.post("/api/v1/property-values", headers=engineer_headers, json=base)
    assert created.status_code == 200, created.text
    pv = created.json()
    pv_id = pv["id"]
    assert pv["status"] == "draft" and pv["revision"] == 1
    assert pv["property_name"] == "拉伸强度" and pv["property_label"] == "拉伸强度"
    assert pv["unit"] == "MPa" and pv["value_type"] == "typical" and pv["value_type_label"] == "典型值"
    assert pv["condition"]["temperature_c"] == 23 and pv["condition"]["humidity_pct"] == 50
    assert pv["product_grade_code"] == "PA66-GF30 HF"
    assert pv["allowed_actions"]["submit_review"] is True

    # 同键同值 → 409 DUPLICATE_PROPERTY
    dup = client.post("/api/v1/property-values", headers=engineer_headers, json=base)
    assert dup.status_code == 409, dup.text
    assert dup.json()["code"] == "DUPLICATE_PROPERTY"
    # 同产品不同条件可并存；典型值/保证值分别保存
    other_cond = client.post("/api/v1/property-values", headers=engineer_headers, json={**base, "value_num": 160, "condition": {"temperature_c": 80, "humidity_pct": 50}})
    assert other_cond.status_code == 200, other_cond.text
    guaranteed = client.post("/api/v1/property-values", headers=engineer_headers, json={**base, "value_num": 165, "value_type": "guaranteed"})
    assert guaranteed.status_code == 200, guaranteed.text
    assert guaranteed.json()["value_type_label"] == "保证值"

    # 草稿可改；revision 乐观锁；已发布不可改
    patched = client.patch(f"/api/v1/property-values/{pv_id}", headers=engineer_headers, json={"value_num": 180, "expected_version": 1})
    assert patched.status_code == 200, patched.text
    assert patched.json()["value_num"] == 180 and patched.json()["revision"] == 2
    stale = client.patch(f"/api/v1/property-values/{pv_id}", headers=engineer_headers, json={"value_num": 181, "expected_version": 1})
    assert stale.status_code == 409 and stale.json()["code"] == "VERSION_CONFLICT"
    # 编辑成缺条件 → 422
    bad_edit = client.patch(f"/api/v1/property-values/{pv_id}", headers=engineer_headers, json={"test_standard": ""})
    assert bad_edit.status_code == 422
    # 草稿/待审对普通角色不可见
    assert client.get("/api/v1/property-values", headers=viewer_headers, params={"product_id": pid}).json()["total"] == 0

    # 审核发布：engineer 提交 → quality 审核 → knowledge_admin 发布
    assert client.post(f"/api/v1/property-values/{pv_id}/submit-review", headers=engineer_headers).status_code == 200
    # 说明：PropertyValue 基础模型无 created_by 字段，物性自审校验无法按人区分（已在交付说明中记录偏差）。
    assert client.post(f"/api/v1/property-values/{pv_id}/approve", headers=quality_headers, json={"comment": "数值与条件核对通过"}).status_code == 200
    assert client.post(f"/api/v1/property-values/{pv_id}/publish", headers=quality_headers, json={}).status_code == 403
    published = client.post(f"/api/v1/property-values/{pv_id}/publish", headers=knowledge_headers, json={"comment": "发布"})
    assert published.status_code == 200, published.text
    assert published.json()["status"] == "published"
    assert client.get(f"/api/v1/property-values/{pv_id}", headers=viewer_headers).status_code == 200

    # 只读列表只含 published；条件/方法/数值完整
    visible = client.get("/api/v1/property-values", headers=viewer_headers, params={"product_id": pid}).json()
    assert visible["total"] == 1, visible
    item = visible["items"][0]
    assert item["id"] == pv_id and item["value_num"] == 180 and item["test_standard"] == "ISO 527-2"
    assert item["condition_signature"] and item["property_label"] == "拉伸强度"
    assert item["allowed_actions"] == {"submit_review": False, "approve": False, "publish": False, "retire": False}
    assert client.get("/api/v1/property-values", headers=viewer_headers, params={"q": "拉伸"}).json()["total"] == 1
    assert client.get("/api/v1/property-values", headers=viewer_headers, params={"q": "不存在的属性"}).json()["total"] == 0

    # 发布后不可改
    locked = client.patch(f"/api/v1/property-values/{pv_id}", headers=knowledge_headers, json={"value_num": 190})
    assert locked.status_code == 409 and locked.json()["code"] == "PUBLISHED_IMMUTABLE"

    # 修订：新记录同口径不同值，发布后旧 published 记录 superseded（不覆盖/不平均）
    new_row = client.post("/api/v1/property-values", headers=engineer_headers, json={**base, "value_num": 182})
    assert new_row.status_code == 200, new_row.text
    new_id = new_row.json()["id"]
    assert new_id != pv_id
    assert client.post(f"/api/v1/property-values/{new_id}/submit-review", headers=engineer_headers).status_code == 200
    assert client.post(f"/api/v1/property-values/{new_id}/approve", headers=quality_headers, json={"comment": "复测值"}).status_code == 200
    republished = client.post(f"/api/v1/property-values/{new_id}/publish", headers=knowledge_headers, json={})
    assert republished.status_code == 200, republished.text
    admin_view = client.get(f"/api/v1/property-values/{pv_id}", headers=knowledge_headers).json()
    assert admin_view["status"] == "superseded"
    assert client.get("/api/v1/property-values", headers=viewer_headers, params={"product_id": pid}).json()["total"] == 1
    assert client.get("/api/v1/property-values", headers=viewer_headers, params={"product_id": pid}).json()["items"][0]["value_num"] == 182

    # 停用/归档
    retired = client.post(f"/api/v1/property-values/{new_id}/retire", headers=knowledge_headers, json={"reason": "数据撤回"})
    assert retired.status_code == 200 and retired.json()["status"] == "archived"
    assert client.get("/api/v1/property-values", headers=viewer_headers, params={"product_id": pid}).json()["total"] == 0

    db.expire_all()
    actions = {e.action for e in db.scalars(select(AuditEvent)).all()}
    assert {"property.create", "property.update", "property.submit_review", "property.approve", "property.publish", "property.retire"} <= actions


# ---------------------------------------------------------------- 配方
def test_formula_validation_mass_balance_base_lock_compliance_and_self_review(client, db, engineer_headers, quality_headers, knowledge_headers, viewer_headers):
    pid = create_published_product(client)
    other_pid = create_published_product(client, grade_code="PBT-GF30 HF", supplier="华东新材料（演示）", polymer_code="PBT", color="浅灰")

    def post_formula(payload):
        return client.post("/api/v1/formulas", headers=engineer_headers, json=payload)

    # 合计 96% → MASS_BALANCE_FAILED
    bad_sum = components_base()[:3]  # 56 + 30 + 10 = 96
    r = post_formula(formula_payload(pid, components=bad_sum))
    assert r.status_code == 422, r.text
    body = r.json()
    assert body["code"] == "MASS_BALANCE_FAILED"
    assert body["errors"][0]["total_pct"] == 96.0
    assert "质量分数合计" in body["message"]

    # 负值/超过 100 → 拒绝
    negative = [
        {"component_code": "PA66", "role": "base_polymer", "mass_pct": -5},
        {"component_code": "GF-30", "role": "glass_fiber", "mass_pct": 105},
        {"component_code": "FR-P", "role": "flame_retardant", "mass_pct": 0},
    ]
    r = post_formula(formula_payload(pid, components=negative))
    assert r.status_code == 422 and r.json()["code"] == "FORMULA_VALIDATION_FAILED"
    assert any("0–100" in e["reason"] for e in r.json()["errors"])

    # 基体锁定：base_polymer_id 必须是产品自身；base_polymer_code 必须等于产品基体
    r = post_formula(formula_payload(pid, base_polymer_id=other_pid))
    assert r.status_code == 422 and r.json()["code"] == "BASE_POLYMER_LOCK_VIOLATION"
    r = post_formula(formula_payload(pid, base_polymer_code="PBT"))
    assert r.status_code == 422 and r.json()["code"] == "BASE_POLYMER_LOCK_VIOLATION"
    # 缺少 base_polymer 角色
    no_base = [
        {"component_code": "PA66", "component_name": "PA66 树脂", "role": "resin", "mass_pct": 60},
        {"component_code": "GF-30", "component_name": "玻纤", "role": "glass_fiber", "mass_pct": 30},
        {"component_code": "FR-P", "component_name": "阻燃剂", "role": "flame_retardant", "mass_pct": 10},
    ]
    r = post_formula(formula_payload(pid, components=no_base))
    assert r.status_code == 422 and r.json()["code"] == "BASE_POLYMER_LOCK_VIOLATION"
    # 重复组分
    duplicate = components_base() + [{"component_code": "PA66", "role": "other", "mass_pct": 0}]
    r = post_formula(formula_payload(pid, components=duplicate))
    assert r.status_code == 422 and r.json()["code"] == "FORMULA_VALIDATION_FAILED"

    # 禁用物质（铅稳定剂）→ COMPLIANCE_FAILED
    with_lead = [
        {"component_code": "PA66", "component_name": "PA66 基体树脂", "role": "base_polymer", "mass_pct": 51.0},
        {"component_code": "GF-30", "component_name": "无碱玻璃纤维", "role": "glass_fiber", "mass_pct": 30.0},
        {"component_code": "FR-P", "component_name": "无卤磷系阻燃剂", "role": "flame_retardant", "mass_pct": 10.0},
        {"component_code": "STAB-1", "component_name": "铅稳定剂", "role": "stabilizer", "mass_pct": 5.0},
        {"component_code": "COMP-1", "component_name": "相容剂", "role": "compatibilizer", "mass_pct": 2.0},
        {"component_code": "AO-1", "component_name": "抗氧体系", "role": "antioxidant", "mass_pct": 0.5},
        {"component_code": "TOU-1", "component_name": "增韧剂", "role": "toughener", "mass_pct": 1.5},
    ]
    r = post_formula(formula_payload(pid, components=with_lead))
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "COMPLIANCE_FAILED"
    assert any(e["field"].startswith("components[") for e in r.json()["errors"])

    # 合法配方（合计 100±0.1）
    created = post_formula(formula_payload(pid))
    assert created.status_code == 200, created.text
    formula = created.json()
    formula_id = formula["id"]
    assert formula["status"] == "draft" and formula["status_label"] == "草稿"
    assert formula["total_pct"] == 100.0
    assert formula["component_count"] == 6
    assert formula["base_polymer_code"] == "PA66" and formula["base_polymer_id"] == pid
    mass_by_code = {c["component_code"]: c["mass_pct"] for c in formula["components"]}
    assert mass_by_code["PA66"] == 56.0 and mass_by_code["TOU-1"] == 1.5
    assert formula["masked"] is False
    assert formula["allowed_actions"]["submit_review"] is True and formula["allowed_actions"]["approve"] is False
    # 编码+版本唯一
    dup = post_formula(formula_payload(pid))
    assert dup.status_code == 409 and dup.json()["code"] == "DUPLICATE_FORMULA"

    # 草稿编辑：PATCH 组分与名称（重新做质量衡算）；并发冲突
    edited_components = components_base()
    edited_components[4]["mass_pct"] = 0.6
    edited_components[5]["mass_pct"] = 1.4
    patch = client.patch(
        f"/api/v1/formulas/{formula_id}", headers=engineer_headers,
        json={"name": "基线配方（修订）", "components": edited_components, "expected_version": 1},
    )
    assert patch.status_code == 200, patch.text
    edited = patch.json()
    assert edited["name"] == "基线配方（修订）" and edited["total_pct"] == 100.0
    mass_after = {c["component_code"]: c["mass_pct"] for c in edited["components"]}
    assert mass_after["AO-1"] == 0.6 and mass_after["TOU-1"] == 1.4
    stale = client.patch(f"/api/v1/formulas/{formula_id}", headers=engineer_headers, json={"name": "旧版本冲突", "expected_version": 99})
    assert stale.status_code == 409 and stale.json()["code"] == "VERSION_CONFLICT"
    # 非法合计的编辑也被拒绝，原数据不变
    bad_edit = client.patch(
        f"/api/v1/formulas/{formula_id}", headers=engineer_headers, json={"components": components_base()[:3]},
    )
    assert bad_edit.status_code == 422 and bad_edit.json()["code"] == "MASS_BALANCE_FAILED"
    assert client.get(f"/api/v1/formulas/{formula_id}", headers=engineer_headers).json()["component_count"] == 6

    # 审核发布 + 职责分离
    assert client.post(f"/api/v1/formulas/{formula_id}/submit-review", headers=engineer_headers).status_code == 200
    assert client.patch(f"/api/v1/formulas/{formula_id}", headers=engineer_headers, json={"name": "待审不可改"}).status_code == 409
    self_approve = client.post(f"/api/v1/formulas/{formula_id}/approve", headers=engineer_headers, json={"comment": "自审"})
    assert self_approve.status_code == 403 and self_approve.json()["code"] == "SELF_REVIEW_FORBIDDEN"
    approved = client.post(f"/api/v1/formulas/{formula_id}/approve", headers=quality_headers, json={"comment": "质量衡算与基体核对通过"})
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"
    self_publish = client.post(f"/api/v1/formulas/{formula_id}/publish", headers=engineer_headers, json={})
    assert self_publish.status_code == 403 and self_publish.json()["code"] == "SELF_REVIEW_FORBIDDEN"
    published = client.post(f"/api/v1/formulas/{formula_id}/publish", headers=knowledge_headers, json={"comment": "批准发布"})
    assert published.status_code == 200, published.text
    pub = published.json()
    assert pub["status"] == "published"
    assert pub["approved_by"] == "user-quality" and pub["approved_at"] is not None

    # 已发布不可就地修改
    locked = client.patch(f"/api/v1/formulas/{formula_id}", headers=knowledge_headers, json={"name": "改已发布"})
    assert locked.status_code == 409 and locked.json()["code"] == "PUBLISHED_IMMUTABLE"
    assert client.post(f"/api/v1/formulas/{formula_id}/publish", headers=knowledge_headers, json={}).status_code == 409

    db.expire_all()
    actions = {e.action for e in db.scalars(select(AuditEvent)).all()}
    assert {"formula.create", "formula.update", "formula.submit_review", "formula.approve", "formula.publish"} <= actions
    approvals = db.scalars(
        select(Approval).where(Approval.target_type == "formula_version", Approval.target_id == formula_id)
    ).all()
    gates = {(a.gate, a.decision) for a in approvals}
    assert ("REVIEW", "approved") in gates and ("PUBLISH", "approved") in gates


def test_formula_viewer_masking_and_version_supersede(client, engineer_headers, quality_headers, knowledge_headers, viewer_headers, sales_headers):
    pid = create_published_product(client)
    v1 = client.post("/api/v1/formulas", headers=engineer_headers, json=formula_payload(pid)).json()
    v1_id = v1["id"]
    assert client.post(f"/api/v1/formulas/{v1_id}/submit-review", headers=engineer_headers).status_code == 200
    assert client.post(f"/api/v1/formulas/{v1_id}/approve", headers=quality_headers, json={}).status_code == 200
    assert client.post(f"/api/v1/formulas/{v1_id}/publish", headers=knowledge_headers, json={}).status_code == 200

    # viewer/sales 字段级脱敏：比例与成本为 null 且 masked=true；其他角色为真实值
    for role, hdrs in (("viewer", viewer_headers), ("sales", sales_headers)):
        detail = client.get(f"/api/v1/formulas/{v1_id}", headers=hdrs)
        assert detail.status_code == 200, detail.text
        data = detail.json()
        assert data["masked"] is True
        assert data["component_count"] == 6 and len(data["components"]) == 6
        for comp in data["components"]:
            assert comp["mass_pct"] is None and comp["min_pct"] is None and comp["max_pct"] is None
            assert comp["unit_cost_per_kg"] is None and comp["masked"] is True
        assert data["total_pct"] == 100.0
        assert data["allowed_actions"] == {"submit_review": False, "approve": False, "publish": False, "retire": False}
    for role, hdrs in (("engineer", engineer_headers), ("quality", quality_headers), ("knowledge_admin", knowledge_headers)):
        data = client.get(f"/api/v1/formulas/{v1_id}", headers=hdrs).json()
        assert data["masked"] is False, role
        mass = {c["component_code"]: c["mass_pct"] for c in data["components"]}
        assert mass["PA66"] == 56.0 and mass["TOU-1"] == 1.5, role
        assert any(c["unit_cost_per_kg"] == 28.0 for c in data["components"]), role

    # 列表：viewer 只看到 published；特权角色看到草稿/历史
    viewer_list = client.get("/api/v1/formulas", headers=viewer_headers, params={"product_id": pid}).json()
    assert viewer_list["total"] == 1 and viewer_list["items"][0]["masked"] is True
    assert "components" not in viewer_list["items"][0]

    # v2：同 formula_code，version_no=2，修改配比
    comps_v2 = components_base()
    comps_v2[4]["mass_pct"] = 0.7
    comps_v2[5]["mass_pct"] = 1.3
    v2 = client.post(
        "/api/v1/formulas", headers=engineer_headers,
        json=formula_payload(pid, version_no=2, name="PA66-GF30 HF 无卤阻燃基线 v2", components=comps_v2),
    )
    assert v2.status_code == 200, v2.text
    v2_id = v2.json()["id"]
    assert v2.json()["version_no"] == 2
    # 修订发布前，默认列表仍只有 v1；v2 草稿对 viewer 不可见
    assert client.get("/api/v1/formulas", headers=viewer_headers, params={"product_id": pid}).json()["total"] == 1
    assert client.get(f"/api/v1/formulas/{v2_id}", headers=viewer_headers).status_code == 404
    # 审核发布 v2
    assert client.post(f"/api/v1/formulas/{v2_id}/submit-review", headers=engineer_headers).status_code == 200
    assert client.post(f"/api/v1/formulas/{v2_id}/approve", headers=quality_headers, json={}).status_code == 200
    rep = client.post(f"/api/v1/formulas/{v2_id}/publish", headers=knowledge_headers, json={})
    assert rep.status_code == 200, rep.text
    # v1 → superseded，v2 为当前有效；viewer 默认只看到 v2
    old = client.get(f"/api/v1/formulas/{v1_id}", headers=knowledge_headers).json()
    assert old["status"] == "superseded" and old["status_label"] == "已被替代"
    assert old["superseded_by_id"] == v2_id
    viewer_list = client.get("/api/v1/formulas", headers=viewer_headers, params={"product_id": pid}).json()
    assert viewer_list["total"] == 1 and viewer_list["items"][0]["id"] == v2_id
    engineer_list = client.get("/api/v1/formulas", headers=engineer_headers, params={"product_id": pid}).json()
    assert engineer_list["total"] == 2
    # 旧版本仍可按 ID 追溯，且历史内容未被改写
    old_detail = client.get(f"/api/v1/formulas/{v1_id}", headers=engineer_headers).json()
    mass_old = {c["component_code"]: c["mass_pct"] for c in old_detail["components"]}
    assert mass_old["AO-1"] == 0.5 and mass_old["TOU-1"] == 1.5
    mass_v2 = {c["component_code"]: c["mass_pct"] for c in client.get(f"/api/v1/formulas/{v2_id}", headers=engineer_headers).json()["components"]}
    assert mass_v2["AO-1"] == 0.7 and mass_v2["TOU-1"] == 1.3

    # 停用 v2 → 归档；viewer 列表为空
    retired = client.post(f"/api/v1/formulas/{v2_id}/retire", headers=knowledge_headers, json={"reason": "基线升级为 v3"})
    assert retired.status_code == 200, retired.text
    assert retired.json()["status"] == "archived"
    assert client.get("/api/v1/formulas", headers=viewer_headers, params={"product_id": pid}).json()["total"] == 0
    assert client.get(f"/api/v1/formulas/{v2_id}", headers=viewer_headers).status_code == 404


def test_formula_blend_base_polymer_and_base_polymer_blend_roles(client, engineer_headers):
    """共混基体（PC/ABS）允许 base_polymer + base_polymer_blend 两个基体组分，与种子数据/导入约定一致。"""
    pid = create_published_product(
        client, grade_code="PC/ABS FR-200", name="PC/ABS FR-200 无卤阻燃", polymer_code="PC/ABS",
        supplier="华东新材料（演示）", color="浅灰", color_hex="#9CA3AF",
    )
    blend_components = [
        {"component_code": "PC", "component_name": "PC 基体树脂", "role": "base_polymer", "mass_pct": 55.0},
        {"component_code": "ABS", "component_name": "ABS 树脂", "role": "base_polymer_blend", "mass_pct": 23.0},
        {"component_code": "FR-P", "component_name": "无卤磷系阻燃剂", "role": "flame_retardant", "mass_pct": 14.0},
        {"component_code": "COMP-1", "component_name": "相容剂", "role": "compatibilizer", "mass_pct": 2.0},
        {"component_code": "AO-1", "component_name": "抗氧体系", "role": "antioxidant", "mass_pct": 0.8},
        {"component_code": "TOU-1", "component_name": "增韧剂", "role": "toughener", "mass_pct": 5.0},
        {"component_code": "LUB-1", "component_name": "润滑剂", "role": "lubricant", "mass_pct": 0.2},
    ]
    r = client.post(
        "/api/v1/formulas", headers=engineer_headers,
        json=formula_payload(pid, formula_code="PC-ABS-FR200", name="PC/ABS FR-200 无卤阻燃基线", components=blend_components, base_polymer_code="PC/ABS"),
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["base_polymer_code"] == "PC/ABS" and data["base_polymer_id"] == pid
    assert data["total_pct"] == 100.0 and data["component_count"] == 7
    mass = {c["component_code"]: c["mass_pct"] for c in data["components"]}
    assert mass["PC"] == 55.0 and mass["ABS"] == 23.0
    # 不匹配的基体组分仍然被拒绝
    bad = [dict(c) for c in blend_components]
    bad[1]["role"] = "other"
    r = client.post(
        "/api/v1/formulas", headers=engineer_headers,
        json=formula_payload(pid, formula_code="PC-ABS-FR200-BAD", components=bad, base_polymer_code="PC/ABS"),
    )
    assert r.status_code == 422 and r.json()["code"] == "BASE_POLYMER_LOCK_VIOLATION"


# ---------------------------------------------------------------- 工艺窗口
def test_process_window_validation_and_workflow(client, db, engineer_headers, quality_headers, knowledge_headers, viewer_headers):
    pid = create_published_product(client)
    base = process_payload(pid)

    def post(payload):
        return client.post("/api/v1/process-windows", headers=engineer_headers, json=payload)

    # 上下界无序 → 拒绝
    bad_bounds = process_payload(pid)
    bad_bounds["params"][0] = {"stage": "干燥", "param_code": "drying_temp_c", "param_name": "干燥温度", "min_val": 90, "typ_val": 85, "max_val": 80, "unit": "°C"}
    r = post(bad_bounds)
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "PROCESS_WINDOW_VALIDATION_FAILED"
    assert any("上下界顺序" in e["reason"] for e in r.json()["errors"])
    # 缺单位
    no_unit = process_payload(pid)
    no_unit["params"][0]["unit"] = ""
    r = post(no_unit)
    assert r.status_code == 422 and r.json()["code"] == "PROCESS_WINDOW_VALIDATION_FAILED"
    assert any(e["field"] == "params[0].unit" for e in r.json()["errors"])
    # 参数重复
    dup_param = process_payload(pid)
    dup_param["params"].append({"stage": "干燥", "param_code": "drying_temp_c", "param_name": "重复", "min_val": 70, "typ_val": 75, "max_val": 80, "unit": "°C"})
    r = post(dup_param)
    assert r.status_code == 422
    # 无依据（产品/配方/依据编号都缺）
    no_basis = process_payload(pid)
    no_basis["product_id"] = None
    no_basis["basis_formula_ref"] = ""
    r = post(no_basis)
    assert r.status_code == 422 and r.json()["code"] == "PROCESS_WINDOW_VALIDATION_FAILED"
    # 不存在产品
    missing_product = post(process_payload("no-such-product"))
    assert missing_product.status_code == 404

    # 合法创建 → 草稿
    created = post(base)
    assert created.status_code == 200, created.text
    group = created.json()
    group_id = group["window_group_id"]
    assert group["status"] == "draft" and group["status_label"] == "草稿"
    assert group["version_no"] == 1 and group["param_count"] == 2
    assert group["product_name"] == "PA66-GF30 HF 无卤阻燃注塑级"
    assert group["basis_formula_ref"] == "PA66-GF30-HF-BASE@v1"
    codes = {p["param_code"]: p for p in group["params"]}
    assert codes["drying_temp_c"]["min_val"] == 80 and codes["drying_temp_c"]["max_val"] == 90
    assert codes["drying_temp_c"]["unit"] == "°C"
    assert group["allowed_actions"]["submit_review"] is True and group["allowed_actions"]["approve"] is False
    # 草稿对 viewer 不可见
    assert client.get("/api/v1/process-windows", headers=viewer_headers, params={"product_id": pid}).json()["total"] == 0
    assert client.get(f"/api/v1/process-windows/{group_id}", headers=viewer_headers).status_code == 404

    # 草稿 PATCH：新增模温参数；上下界/乐观锁校验
    patched_params = base["params"] + [{"stage": "模具", "param_code": "mold_temp_c", "param_name": "模温", "min_val": 70, "typ_val": 80, "max_val": 90, "unit": "°C"}]
    patch = client.patch(
        f"/api/v1/process-windows/{group_id}", headers=engineer_headers,
        json={"params": patched_params, "expected_version": 1},
    )
    assert patch.status_code == 200, patch.text
    assert patch.json()["param_count"] == 3
    stale = client.patch(f"/api/v1/process-windows/{group_id}", headers=engineer_headers, json={"version_no": 2, "expected_version": 99})
    assert stale.status_code == 409 and stale.json()["code"] == "VERSION_CONFLICT"
    bad_patch = client.patch(
        f"/api/v1/process-windows/{group_id}", headers=engineer_headers,
        json={"params": [{"stage": "干燥", "param_code": "drying_temp_c", "param_name": "干燥温度", "min_val": 100, "typ_val": 85, "max_val": 90, "unit": "°C"}]},
    )
    assert bad_patch.status_code == 422
    assert client.get(f"/api/v1/process-windows/{group_id}", headers=engineer_headers).json()["param_count"] == 3

    # 审核发布 + 职责分离
    assert client.post(f"/api/v1/process-windows/{group_id}/submit-review", headers=engineer_headers).status_code == 200
    self_approve = client.post(f"/api/v1/process-windows/{group_id}/approve", headers=engineer_headers, json={"comment": "自审"})
    assert self_approve.status_code == 403 and self_approve.json()["code"] == "SELF_REVIEW_FORBIDDEN"
    approved = client.post(f"/api/v1/process-windows/{group_id}/approve", headers=quality_headers, json={"comment": "窗口范围核对通过"})
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"
    self_publish = client.post(f"/api/v1/process-windows/{group_id}/publish", headers=engineer_headers, json={})
    assert self_publish.status_code == 403 and self_publish.json()["code"] == "SELF_REVIEW_FORBIDDEN"
    published = client.post(f"/api/v1/process-windows/{group_id}/publish", headers=knowledge_headers, json={"comment": "发布"})
    assert published.status_code == 200, published.text
    assert published.json()["status"] == "published"

    # viewer：仅 published；可看参数但无写操作
    viewer_list = client.get("/api/v1/process-windows", headers=viewer_headers, params={"product_id": pid}).json()
    assert viewer_list["total"] == 1
    item = viewer_list["items"][0]
    assert item["window_group_id"] == group_id and item["param_count"] == 3
    assert {p["param_code"] for p in item["params"]} == {"drying_temp_c", "barrel_temp_c", "mold_temp_c"}
    assert item["allowed_actions"] == {"submit_review": False, "approve": False, "publish": False, "retire": False}
    detail = client.get(f"/api/v1/process-windows/{group_id}", headers=viewer_headers)
    assert detail.status_code == 200
    assert detail.json()["status_label"] == "已发布"
    assert client.get("/api/v1/process-windows", headers=viewer_headers, params={"q": "料筒"}).json()["total"] == 1

    # 已发布不可改/重复发布
    locked = client.patch(f"/api/v1/process-windows/{group_id}", headers=knowledge_headers, json={"version_no": 2})
    assert locked.status_code == 409 and locked.json()["code"] == "PUBLISHED_IMMUTABLE"
    assert client.post(f"/api/v1/process-windows/{group_id}/publish", headers=knowledge_headers, json={}).status_code == 409

    # v2 发布：同产品+同依据、更高版本 → v1 整组 superseded，默认只返回 v2
    v2_payload = process_payload(pid, version_no=2)
    v2_payload["params"][0]["typ_val"] = 86
    v2 = post(v2_payload)
    assert v2.status_code == 200, v2.text
    v2_group = v2.json()["window_group_id"]
    assert v2.json()["version_no"] == 2
    assert client.post(f"/api/v1/process-windows/{v2_group}/submit-review", headers=engineer_headers).status_code == 200
    assert client.post(f"/api/v1/process-windows/{v2_group}/approve", headers=quality_headers, json={}).status_code == 200
    assert client.post(f"/api/v1/process-windows/{v2_group}/publish", headers=knowledge_headers, json={}).status_code == 200
    old_detail = client.get(f"/api/v1/process-windows/{group_id}", headers=knowledge_headers)
    assert old_detail.status_code == 200
    assert old_detail.json()["status"] == "superseded"
    viewer_list = client.get("/api/v1/process-windows", headers=viewer_headers, params={"product_id": pid}).json()
    assert viewer_list["total"] == 1 and viewer_list["items"][0]["window_group_id"] == v2_group

    # 停用 v2 → viewer 列表为空；历史仍可查
    retired = client.post(f"/api/v1/process-windows/{v2_group}/retire", headers=knowledge_headers, json={"reason": "工艺换线"})
    assert retired.status_code == 200 and retired.json()["status"] == "archived"
    assert client.get("/api/v1/process-windows", headers=viewer_headers, params={"product_id": pid}).json()["total"] == 0
    assert client.get(f"/api/v1/process-windows/{v2_group}", headers=knowledge_headers).json()["status"] == "archived"

    db.expire_all()
    actions = {e.action for e in db.scalars(select(AuditEvent)).all()}
    assert {"process_window.create", "process_window.update", "process_window.submit_review", "process_window.approve", "process_window.publish", "process_window.retire"} <= actions


def test_product_detail_aggregates_published_children(client, engineer_headers, quality_headers, knowledge_headers, viewer_headers):
    pid = create_published_product(client)
    pv = client.post(
        "/api/v1/property-values", headers=engineer_headers,
        json={"product_id": pid, "property_code": "density", "value_num": 1.36, "unit": "g/cm3", "test_standard": "ISO 1183", "condition": {"temperature_c": 23}},
    )
    assert pv.status_code == 200, pv.text
    pv_id = pv.json()["id"]
    assert pv.json()["unit"] == "g/cm³"  # 单位别名归一
    assert client.post(f"/api/v1/property-values/{pv_id}/submit-review", headers=engineer_headers).status_code == 200
    assert client.post(f"/api/v1/property-values/{pv_id}/approve", headers=quality_headers, json={}).status_code == 200
    assert client.post(f"/api/v1/property-values/{pv_id}/publish", headers=knowledge_headers, json={}).status_code == 200

    formula = client.post("/api/v1/formulas", headers=engineer_headers, json=formula_payload(pid)).json()
    fid = formula["id"]
    assert client.post(f"/api/v1/formulas/{fid}/submit-review", headers=engineer_headers).status_code == 200
    assert client.post(f"/api/v1/formulas/{fid}/approve", headers=quality_headers, json={}).status_code == 200
    assert client.post(f"/api/v1/formulas/{fid}/publish", headers=knowledge_headers, json={}).status_code == 200

    window = client.post("/api/v1/process-windows", headers=engineer_headers, json=process_payload(pid, basis_formula_ref=formula["formula_code"])).json()
    gid = window["window_group_id"]
    assert client.post(f"/api/v1/process-windows/{gid}/submit-review", headers=engineer_headers).status_code == 200
    assert client.post(f"/api/v1/process-windows/{gid}/approve", headers=quality_headers, json={}).status_code == 200
    assert client.post(f"/api/v1/process-windows/{gid}/publish", headers=knowledge_headers, json={}).status_code == 200

    # 特权角色详情聚合子表；计数一致
    detail = client.get(f"/api/v1/products/{pid}", headers=engineer_headers).json()
    assert detail["property_count"] == 1 and detail["formula_count"] == 1
    assert len(detail["properties"]) == 1 and detail["properties"][0]["property_code"] == "density"
    assert len(detail["formulas"]) == 1 and detail["formulas"][0]["id"] == fid
    assert len(detail["process_windows"]) == 1 and detail["process_windows"][0]["window_group_id"] == gid
    assert detail["allowed_actions"]["retire"] is True
    # 列表计数：仅当前有效（非 archived/superseded）子记录
    listing = client.get("/api/v1/products", headers=engineer_headers, params={"q": "PA66-GF30"}).json()
    assert listing["total"] == 1
    assert listing["items"][0]["property_count"] == 1 and listing["items"][0]["formula_count"] == 1
    # viewer 详情也能看到已发布子记录，但成本仍脱敏
    viewer_detail = client.get(f"/api/v1/products/{pid}", headers=viewer_headers).json()
    assert len(viewer_detail["properties"]) == 1 and len(viewer_detail["formulas"]) == 1
    assert len(viewer_detail["process_windows"]) == 1
    assert viewer_detail["cost_masked"] is True and viewer_detail["cost_min"] is None


# ---------------------------------------------------------------- 物性表（TDS 读模型）
def _publish_property(client, engineer_headers, quality_headers, knowledge_headers, product_id, **overrides):
    payload = {
        "product_id": product_id,
        "property_code": "density",
        "value_num": 1.2,
        "unit": "g/cm³",
        "test_standard": "ISO 1183",
        "condition": {"temperature_c": 23},
        "value_type": "typical",
    }
    payload.update(overrides)
    created = client.post("/api/v1/property-values", headers=engineer_headers, json=payload)
    assert created.status_code == 200, created.text
    prop_id = created.json()["id"]
    assert client.post(f"/api/v1/property-values/{prop_id}/submit-review", headers=engineer_headers).status_code == 200
    approved = client.post(f"/api/v1/property-values/{prop_id}/approve", headers=quality_headers, json={})
    assert approved.status_code == 200, approved.text
    published = client.post(f"/api/v1/property-values/{prop_id}/publish", headers=knowledge_headers, json={})
    assert published.status_code == 200, published.text
    return prop_id


def test_datasheet_directory_visibility_and_detail_grouping(client, engineer_headers, quality_headers, knowledge_headers, viewer_headers):
    # 已发布有效产品 + 已发布但过期的产品 + 草稿产品
    pid = create_published_product(client, grade_code="PA66-GF30 HF")
    other_id = create_published_product(client, grade_code="PA66-GF30 HF-B", color="黑色", color_hex="#111827")
    expired_pid = create_published_product(
        client, grade_code="EXP-01", color="本色", color_hex="#F5F5F5",
        valid_from="2019-01-01", valid_to="2020-01-01",
    )
    draft = client.post(
        "/api/v1/products", headers=engineer_headers,
        json=product_payload(grade_code="PA66-DRAFT", name="草稿牌号", color="白色", color_hex="#FFFFFF"),
    )
    assert draft.status_code == 200, draft.text
    draft_pid = draft.json()["id"]

    # HDT 同属性不同测试条件：一行一个条件，不相互合并/平均
    _publish_property(client, engineer_headers, quality_headers, knowledge_headers, pid, property_code="density", value_num=1.2)
    _publish_property(
        client, engineer_headers, quality_headers, knowledge_headers, pid,
        property_code="tensile_strength", value_num=60.0, unit="MPa", test_standard="ISO 527-2",
        condition={"temperature_c": 23}, value_type="guaranteed",
    )
    _publish_property(
        client, engineer_headers, quality_headers, knowledge_headers, pid,
        property_code="hdt", value_num=125, unit="°C", test_standard="ISO 75-2", condition={"load_mpa": 1.8},
    )
    _publish_property(
        client, engineer_headers, quality_headers, knowledge_headers, pid,
        property_code="hdt", value_num=136, unit="°C", test_standard="ISO 75-2", condition={"load_mpa": 0.45},
    )
    # 草稿、过期、已退役物性记录都不得进入物性表
    draft_prop = client.post(
        "/api/v1/property-values", headers=engineer_headers,
        json={
            "product_id": pid, "property_code": "density", "value_num": 1.25, "unit": "g/cm³",
            "test_standard": "ISO 1183", "condition": {"temperature_c": 23},
        },
    )
    assert draft_prop.status_code == 200, draft_prop.text
    _publish_property(
        client, engineer_headers, quality_headers, knowledge_headers, pid,
        property_code="density", value_num=1.3, condition={"temperature_c": 40}, valid_until="2020-12-31",
    )
    retired_prop_id = _publish_property(
        client, engineer_headers, quality_headers, knowledge_headers, pid,
        property_code="mfi", value_num=10.0, unit="g/10min", test_standard="ISO 1133",
        condition={"temperature_c": 230, "load_kg": 2.16},
    )
    retired = client.post(
        f"/api/v1/property-values/{retired_prop_id}/retire", headers=knowledge_headers, json={"reason": "数据撤回"},
    )
    assert retired.status_code == 200, retired.text
    # 其他已发布产品只有 1 条物性，目录计数按产品独立统计
    _publish_property(
        client, engineer_headers, quality_headers, knowledge_headers, other_id,
        property_code="density", value_num=1.18, condition={"temperature_c": 23},
    )

    # 目录：无论是只读访客还是特权角色，都只返回已发布且有效的产品
    for headers in (viewer_headers, engineer_headers):
        directory = client.get("/api/v1/datasheets", headers=headers)
        assert directory.status_code == 200, directory.text
        body = directory.json()
        ids = [item["id"] for item in body["items"]]
        assert ids == [pid, other_id], body
        assert body["total"] == 2
        first = body["items"][0]
        assert first["grade_code"] == "PA66-GF30 HF" and first["property_count"] == 4
        assert body["items"][1]["property_count"] == 1
        assert "generated_at" in body
        assert not any(key.startswith("cost") for key in first)
        assert draft_pid not in ids and expired_pid not in ids

    detail = client.get(f"/api/v1/datasheets/{pid}", headers=viewer_headers)
    assert detail.status_code == 200, detail.text
    data = detail.json()
    assert data["property_count"] == 4
    assert data["product"]["id"] == pid and data["product"]["grade_code"] == "PA66-GF30 HF"
    assert not any(key.startswith("cost") for key in data["product"])
    assert data["product"]["image_url"] == f"/api/v1/products/{pid}/image"
    assert "generated_at" in data

    # 分类顺序 + 空组不返回
    assert [group["code"] for group in data["groups"]] == ["physical", "mechanical", "thermal"]
    assert [group["label"] for group in data["groups"]] == ["物理性能", "机械性能", "热性能"]
    by_code = {group["code"]: group for group in data["groups"]}
    assert [item["property_code"] for item in by_code["physical"]["items"]] == ["density"]
    density_block = by_code["physical"]["items"][0]
    assert density_block["label"] == "密度" and len(density_block["rows"]) == 1
    assert density_block["rows"][0]["value_num"] == 1.2 and density_block["rows"][0]["value_type"] == "typical"
    assert density_block["rows"][0]["condition"] == {"temperature_c": 23}
    # 草稿/过期密度记录不出现
    assert {row["value_num"] for row in density_block["rows"]} == {1.2}

    tensile_block = by_code["mechanical"]["items"][0]
    assert tensile_block["property_code"] == "tensile_strength" and tensile_block["label"] == "拉伸强度"
    assert tensile_block["rows"][0]["value_type"] == "guaranteed"
    assert tensile_block["rows"][0]["value_type_label"] == "保证值"
    assert tensile_block["rows"][0]["value_num"] == 60.0 and tensile_block["rows"][0]["unit"] == "MPa"
    assert tensile_block["rows"][0]["test_standard"] == "ISO 527-2"

    # 同属性不同条件：一个属性块两行，按条件签名稳定排序
    hdt_block = by_code["thermal"]["items"][0]
    assert hdt_block["property_code"] == "hdt" and hdt_block["label"] == "热变形温度"
    assert len(hdt_block["rows"]) == 2
    assert [row["condition"]["load_mpa"] for row in hdt_block["rows"]] == [0.45, 1.8]
    assert [row["value_num"] for row in hdt_block["rows"]] == [136, 125]

    # 未公开/无效产品不返回物性表，也不泄露数据
    for hidden_id in (draft_pid, expired_pid, "not-exist"):
        for headers in (viewer_headers, engineer_headers):
            hidden = client.get(f"/api/v1/datasheets/{hidden_id}", headers=headers)
            assert hidden.status_code == 404, hidden.text
            assert hidden.json()["code"] == "NOT_FOUND"
