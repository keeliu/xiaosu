"""匹配/优化引擎测试与测试夹具构建器（6.1–6.5）。

本模块同时导出构建器与 fixture，供 test_schemes.py / test_reports.py / test_feedback.py 复用。
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone

import pytest

from app.matching import cost as cost_mod
from app.matching import engine
from app.matching import evidence as ev
from app.matching import optimizer
from app.matching import playbooks as pb_mod
from app.models import (
    Customer,
    FormulaComponent,
    FormulaVersion,
    KnowledgeAsset,
    KnowledgeChunk,
    ProcessWindow,
    Product,
    PropertyValue,
    Requirement,
    RequirementBaseline,
)

TENANT = "tenant_demo"

# --------------------------------------------------------------------------- fixtures data
HEAT_NOTE = (
    "热稳定技术说明（演示）\n\n"
    "AO-1 复合抗氧剂（受阻酚/亚磷酸酯复配）可抑制 PA66、PBT、PC-ABS 在 85℃/85%RH 湿热老化中的热氧降解。"
    "建议添加 0.4–0.5 wt.%，可提升热老化后力学保持率约 8–12 个百分点。\n\n"
    "抗氧体系可能影响颜色、气味与迁移，需验证色差、气味与迁移；实际效果以试配验证为准。"
)
FLAME_NOTE = (
    "阻燃体系技术说明（演示）\n\n"
    "提高无卤阻燃剂 FR-P 用量（+2.0–3.0 wt.%）可增强薄壁成炭与气相阻燃，使 1.5 mm 试样达到 UL 94 V-0。\n\n"
    "阻燃剂增加可能降低冲击韧性、提高熔体黏度与成本，需验证薄壁阻燃与力学平衡。"
)
TOUGH_NOTE = (
    "增韧技术说明（演示）\n\n"
    "加入增韧剂 TOU-1（+2.0–3.0 wt.%）可提升缺口冲击强度约 1.5 kJ/m²；需关注模量与耐热下降、颜色与成本变化。"
)
HYDRO_NOTE = (
    "PBT 耐水解技术说明（演示）\n\n"
    "PBT 酯键易水解；新增耐水解稳定剂 HYD-1 0.8 wt.% 并复配抗氧剂 AO-1 0.5 wt.% 可抑制水解与热氧降解，"
    "预期湿热老化保持率提升约 8 个百分点。\n\n"
    "耐水解体系可能影响颜色、气味与加工流动性，需试配验证。"
)
PROCESS_GUIDE = (
    "注塑工艺指南（演示）\n\n"
    "PA66/PBT 加工前需干燥，干燥时间建议 4–6 h；料筒温度上限需结合阻燃体系控制。\n\n"
    "工艺窗口必须按设备与模具条件复核并开展试模验证，不得跨设备通用。"
)
COST_NOTE = (
    "成本估算说明（演示）\n\n"
    "成本按配方组分单价 × 单件重量 + 加工费估算，含损耗 3% 与 ±12% 波动区间；"
    "为演示估算，不构成供应商报价或保证价。"
)

PA66_TDS = (
    "PA66-GF30 技术数据表（演示）\n\n"
    "23℃ 拉伸强度 160 MPa（ISO 527-2）；23℃ 缺口冲击强度 6.8 kJ/m²（ISO 179-1）；"
    "23℃ 弯曲模量 6500 MPa（ISO 178）。\n\n"
    "85℃/85%RH、1000h 湿热老化后拉伸强度保持率 70%（IEC 60216 / 供应商 TDS（演示））。\n\n"
    "UL 94 阻燃等级：1.5 mm 试样 V-1（UL 94）。\n\n"
    "合规：RoHS、REACH；适用工艺：注塑成型；耐化学：耐洗涤剂。\n\n"
    "参考成本区间：13.0–15.0 CNY/件（演示估算）。\n\n"
    "颜色：浅灰。"
)
PBT_TDS = (
    "PBT-GF30 技术数据表（演示）\n\n"
    "23℃ 拉伸强度 140 MPa（ISO 527-2）；23℃ 缺口冲击强度 6.6 kJ/m²（ISO 179-1）；"
    "23℃ 弯曲模量 6000 MPa（ISO 178）。\n\n"
    "85℃/85%RH、1000h 湿热老化后拉伸强度保持率 73%（IEC 60216 / 供应商 TDS（演示））。\n\n"
    "UL 94 阻燃等级：1.5 mm 试样 V-0（UL 94）。\n\n"
    "合规：RoHS、REACH；适用工艺：注塑成型；耐化学：耐洗涤剂。\n\n"
    "参考成本区间：12.0–14.0 CNY/件（演示估算）。\n\n"
    "颜色：浅灰。"
)
PCABS_TDS = (
    "PC/ABS 技术数据表（演示）\n\n"
    "23℃ 拉伸强度 55 MPa（ISO 527-2）；23℃ 缺口冲击强度 8.6 kJ/m²（ISO 179-1）；"
    "23℃ 弯曲模量 2100 MPa（ISO 178）。\n\n"
    "85℃/85%RH、1000h 湿热老化后拉伸强度保持率 72%（IEC 60216 / 供应商 TDS（演示））。\n\n"
    "UL 94 阻燃等级：1.5 mm 试样 V-1（UL 94）。\n\n"
    "合规：RoHS、REACH；适用工艺：注塑成型；耐化学：不耐洗涤剂。\n\n"
    "参考成本区间：16.0–18.0 CNY/件（演示估算）。\n\n"
    "颜色：浅灰。"
)
PC1000_TDS = (
    "PC-1000 技术数据表（演示）\n\n"
    "23℃ 密度 1.20 g/cm³（ISO 1183）；23℃ 拉伸强度 62 MPa（ISO 527-2）。\n\n"
    "合规：RoHS、REACH；适用工艺：注塑成型。\n\n"
    "颜色：浅灰；透明注塑级。"
)
PP_TDS = (
    "PP-T20 技术数据表（演示）\n\n"
    "23℃ 缺口冲击强度 8.2 kJ/m²（ISO 179-1）；23℃ 弯曲模量 2800 MPa（ISO 178）。\n\n"
    "85℃/85%RH、1000h 湿热老化后拉伸强度保持率 58%（IEC 60216 / 供应商 TDS（演示））。\n\n"
    "合规：RoHS、REACH；适用工艺：注塑成型；耐化学：耐洗涤剂。\n\n"
    "颜色：浅灰。"
)


def demo_profile() -> dict:
    return {
        "schema_version": "1.0", "source": "guided",
        "scenario": "洗衣机门锁支架；85℃ 湿热、洗涤剂环境；注塑批量",
        "application_tags": ["洗衣机", "家电", "结构件"],
        "part_weight_g": 460.0, "annual_volume": 500000,
        "identity": {"material_name": "PA66-GF30", "supplier": "未指定", "category": "工程塑料/聚酰胺",
                     "process": "注塑", "applications": "结构件", "compliance": ["RoHS", "REACH"]},
        "constraints": [
            {"id": "C-heat", "dimension": "耐热与湿热老化", "property_code": "heat_aging_retention",
             "operator": ">=", "value": 80, "unit": "%", "priority": "hard", "is_gate": False,
             "test_standard": "IEC 60216 / 供应商 TDS（演示）",
             "condition": {"temperature_c": 85, "humidity_pct": 85, "duration_h": 1000, "medium": "湿热"},
             "description": "85℃ 湿热老化 1000h 后关键力学性能保持率 ≥ 80%", "status": "confirmed"},
            {"id": "C-ul94", "dimension": "阻燃", "property_code": "ul94", "operator": "eq", "value": "V-0",
             "unit": "等级", "priority": "hard", "is_gate": False, "test_standard": "UL 94",
             "condition": {"thickness_mm": 1.5}, "description": "1.5 mm 厚度下 UL 94 V-0", "status": "confirmed"},
            {"id": "C-izod", "dimension": "韧性", "property_code": "notched_izod", "operator": ">=", "value": 7.5,
             "unit": "kJ/m²", "priority": "hard", "is_gate": False, "test_standard": "ISO 179-1",
             "condition": {"temperature_c": 23}, "status": "confirmed"},
            {"id": "C-chem", "dimension": "耐化学", "property_code": "chemical_resistance", "operator": "contains",
             "value": "洗涤剂", "unit": "", "priority": "hard", "is_gate": False, "test_standard": "",
             "condition": {"medium": "洗涤剂"}, "status": "confirmed"},
            {"id": "C-stiff", "dimension": "刚度", "property_code": "flexural_modulus", "operator": ">=",
             "value": 2500, "unit": "MPa", "priority": "hard", "is_gate": False, "test_standard": "ISO 178",
             "condition": {"temperature_c": 23}, "status": "confirmed"},
            {"id": "C-compliance", "dimension": "法规", "property_code": "compliance", "operator": "contains_all",
             "value": ["RoHS", "REACH"], "unit": "标准", "priority": "hard", "is_gate": True, "condition": {},
             "status": "confirmed"},
            {"id": "C-process", "dimension": "工艺", "property_code": "process", "operator": "contains",
             "value": "注塑", "unit": "工艺", "priority": "hard", "is_gate": True, "condition": {},
             "status": "confirmed"},
            {"id": "C-cost", "dimension": "成本", "property_code": "cost", "operator": "<=", "value": 18,
             "unit": "CNY/piece", "priority": "target", "is_gate": False,
             "condition": {"tax_included": True, "include_mold_amortization": False},
             "description": "单件成本 ≤ ¥18（含税，不含模具摊销）", "status": "confirmed"},
            {"id": "C-color", "dimension": "外观", "property_code": "color", "operator": "eq", "value": "浅灰",
             "unit": "", "priority": "preference", "is_gate": False, "condition": {}, "status": "confirmed"},
        ],
        "unknowns": [], "assumptions": [], "conflicts": [], "gap_questions": [],
        "external_exploration_authorized": False,
    }


def r1_profile() -> dict:
    return {
        "schema_version": "1.0", "source": "guided",
        "scenario": "家电结构件 PC 透明/浅灰牌号直选；注塑批量",
        "application_tags": ["洗衣机", "家电", "结构件"],
        "part_weight_g": 300.0, "annual_volume": 200000,
        "identity": {"material_name": "PC", "process": "注塑", "applications": "结构件", "compliance": ["RoHS", "REACH"]},
        "constraints": [
            {"id": "C-compliance", "dimension": "法规", "property_code": "compliance", "operator": "contains_all",
             "value": ["RoHS", "REACH"], "unit": "标准", "priority": "hard", "is_gate": True, "condition": {},
             "status": "confirmed"},
            {"id": "C-process", "dimension": "工艺", "property_code": "process", "operator": "contains",
             "value": "注塑", "unit": "工艺", "priority": "hard", "is_gate": True, "condition": {}, "status": "confirmed"},
            {"id": "C-cost", "dimension": "成本", "property_code": "cost", "operator": "<=", "value": 24,
             "unit": "CNY/piece", "priority": "hard", "is_gate": False,
             "condition": {"tax_included": True, "include_mold_amortization": False}, "status": "confirmed"},
            {"id": "C-density", "dimension": "密度", "property_code": "density", "operator": "range",
             "value": [1.15, 1.25], "unit": "g/cm³", "priority": "hard", "is_gate": False,
             "test_standard": "ISO 1183", "condition": {"temperature_c": 23}, "status": "confirmed"},
            {"id": "C-color", "dimension": "外观", "property_code": "color", "operator": "eq", "value": "浅灰",
             "unit": "", "priority": "preference", "is_gate": False, "condition": {}, "status": "confirmed"},
        ],
        "unknowns": [], "assumptions": [], "conflicts": [], "gap_questions": [],
        "external_exploration_authorized": False,
    }


# --------------------------------------------------------------------------- builders
def make_asset(db, *, asset_key: str, title: str, asset_type: str = "tds", content: str = "",
               chunks: list[dict] | None = None, product_id: str | None = None, status: str = "published",
               version_no: int = 1, tenant_id: str = TENANT, license: str = "演示资料（仅测试）",
               source_uri: str = "", tags: list[str] | None = None) -> KnowledgeAsset:
    asset = KnowledgeAsset(
        tenant_id=tenant_id, asset_key=asset_key, asset_type=asset_type, title=title, version_no=version_no,
        source_type="upload", source_uri=source_uri, content_text=content, status=status,
        classification="internal", license=license, product_id=product_id, tags_json=tags or [],
        content_hash="", is_demo=True,
    )
    db.add(asset)
    db.flush()
    if chunks is None:
        paras = [p.strip() for p in content.split("\n\n") if p.strip()] or ([content] if content else [])
        chunks = [{"locator": f"§{i + 1}", "text": p} for i, p in enumerate(paras)]
    for i, ch in enumerate(chunks):
        db.add(KnowledgeChunk(
            asset_id=asset.id, chunk_no=i + 1, locator=ch.get("locator") or f"§{i + 1}",
            text=ch.get("text") or "", content_hash="",
        ))
    db.flush()
    return asset


def make_shared_assets(db, *, include_cost_note: bool = True, include_tech_notes: bool = True) -> dict[str, KnowledgeAsset]:
    assets: dict[str, KnowledgeAsset] = {}
    note_defs = [
        ("heat-stabilizer-tech-note", "热稳定技术说明（演示）", "literature", HEAT_NOTE),
        ("flame-retardant-tech-note", "阻燃体系技术说明（演示）", "literature", FLAME_NOTE),
        ("toughening-tech-note", "增韧技术说明（演示）", "literature", TOUGH_NOTE),
        ("hydrolysis-stabilizer-tech-note", "PBT 耐水解技术说明（演示）", "literature", HYDRO_NOTE),
    ]
    for key, title, atype, content in note_defs:
        if include_tech_notes:
            assets[key] = make_asset(db, asset_key=key, title=title, asset_type=atype, content=content)
    for key, title, atype, content in [
        ("process-guide", "注塑工艺指南（演示）", "process_sop", PROCESS_GUIDE),
    ]:
        assets[key] = make_asset(db, asset_key=key, title=title, asset_type=atype, content=content)
    if include_cost_note:
        assets["cost-basis-note"] = make_asset(
            db, asset_key="cost-basis-note", title="成本估算说明（演示）", asset_type="other", content=COST_NOTE,
        )
    return assets


def default_pa66_components(product_id: str) -> list[dict]:
    return [
        {"code": "PA66", "name": "PA66 树脂", "role": "base_polymer", "mass": 56.0, "price": 30.0},
        {"code": "GF-30", "name": "玻璃纤维 GF-30", "role": "reinforcement", "mass": 30.0, "price": 12.0},
        {"code": "FR-P", "name": "无卤阻燃剂 FR-P", "role": "flame_retardant", "mass": 10.0, "price": 42.0},
        {"code": "COMP-1", "name": "相容剂 COMP-1", "role": "compatibilizer", "mass": 2.0, "price": 20.0},
        {"code": "AO-1", "name": "复合抗氧剂 AO-1", "role": "antioxidant", "mass": 0.5, "price": 68.0},
        {"code": "TOU-1", "name": "增韧剂 TOU-1", "role": "toughener", "mass": 1.5, "price": 55.0},
    ]


def default_pbt_components() -> list[dict]:
    return [
        {"code": "PBT", "name": "PBT 树脂", "role": "base_polymer", "mass": 55.0, "price": 25.0},
        {"code": "GF-30", "name": "玻璃纤维 GF-30", "role": "reinforcement", "mass": 30.0, "price": 12.0},
        {"code": "FR-P", "name": "无卤阻燃剂 FR-P", "role": "flame_retardant", "mass": 10.0, "price": 42.0},
        {"code": "COMP-1", "name": "相容剂 COMP-1", "role": "compatibilizer", "mass": 2.0, "price": 20.0},
        {"code": "AO-1", "name": "复合抗氧剂 AO-1", "role": "antioxidant", "mass": 1.0, "price": 68.0},
        {"code": "TOU-1", "name": "增韧剂 TOU-1", "role": "toughener", "mass": 2.0, "price": 55.0},
    ]


def default_pcabs_components() -> list[dict]:
    return [
        {"code": "PC", "name": "PC 树脂", "role": "base_polymer", "mass": 55.0, "price": 32.0},
        {"code": "ABS", "name": "ABS 树脂", "role": "base_polymer_blend", "mass": 23.0, "price": 20.0},
        {"code": "FR-P", "name": "无卤阻燃剂 FR-P", "role": "flame_retardant", "mass": 14.0, "price": 42.0},
        {"code": "COMP-1", "name": "相容剂 COMP-1", "role": "compatibilizer", "mass": 2.0, "price": 20.0},
        {"code": "AO-1", "name": "复合抗氧剂 AO-1", "role": "antioxidant", "mass": 0.8, "price": 68.0},
        {"code": "TOU-1", "name": "增韧剂 TOU-1", "role": "toughener", "mass": 5.0, "price": 55.0},
        {"code": "LUB-1", "name": "润滑剂 LUB-1", "role": "lubricant", "mass": 0.2, "price": 25.0},
    ]


def default_pc1000_components() -> list[dict]:
    return [
        {"code": "PC", "name": "PC 树脂", "role": "base_polymer", "mass": 99.5, "price": 32.0},
        {"code": "AO-1", "name": "复合抗氧剂 AO-1", "role": "antioxidant", "mass": 0.3, "price": 68.0},
        {"code": "LUB-1", "name": "润滑剂 LUB-1", "role": "lubricant", "mass": 0.2, "price": 25.0},
    ]


def _props_for(role: str) -> list[dict]:
    heat_cond = {"temperature_c": 85, "humidity_pct": 85, "duration_h": 1000, "medium": "湿热"}
    if role == "pa66":
        return [
            {"code": "heat_aging_retention", "value_num": 70, "unit": "%", "test_standard": "IEC 60216 / 供应商 TDS（演示）", "condition": heat_cond},
            {"code": "ul94", "value_text": "V-1", "unit": "等级", "test_standard": "UL 94", "condition": {"thickness_mm": 1.5}},
            {"code": "notched_izod", "value_num": 6.8, "unit": "kJ/m²", "test_standard": "ISO 179-1", "condition": {"temperature_c": 23}},
            {"code": "chemical_resistance", "value_text": "耐洗涤剂", "unit": "", "test_standard": "", "condition": {"medium": "洗涤剂"}},
            {"code": "flexural_modulus", "value_num": 6500, "unit": "MPa", "test_standard": "ISO 178", "condition": {"temperature_c": 23}},
        ]
    if role == "pbt":
        return [
            {"code": "heat_aging_retention", "value_num": 73, "unit": "%", "test_standard": "IEC 60216 / 供应商 TDS（演示）", "condition": heat_cond},
            {"code": "ul94", "value_text": "V-0", "unit": "等级", "test_standard": "UL 94", "condition": {"thickness_mm": 1.5}},
            {"code": "notched_izod", "value_num": 6.6, "unit": "kJ/m²", "test_standard": "ISO 179-1", "condition": {"temperature_c": 23}},
            {"code": "chemical_resistance", "value_text": "耐洗涤剂", "unit": "", "test_standard": "", "condition": {"medium": "洗涤剂"}},
            {"code": "flexural_modulus", "value_num": 6000, "unit": "MPa", "test_standard": "ISO 178", "condition": {"temperature_c": 23}},
        ]
    if role == "pcabs":
        return [
            {"code": "heat_aging_retention", "value_num": 72, "unit": "%", "test_standard": "IEC 60216 / 供应商 TDS（演示）", "condition": heat_cond},
            {"code": "ul94", "value_text": "V-1", "unit": "等级", "test_standard": "UL 94", "condition": {"thickness_mm": 1.5}},
            {"code": "notched_izod", "value_num": 8.6, "unit": "kJ/m²", "test_standard": "ISO 179-1", "condition": {"temperature_c": 23}},
            {"code": "chemical_resistance", "value_text": "差", "unit": "", "test_standard": "", "condition": {"medium": "洗涤剂"}},
            {"code": "flexural_modulus", "value_num": 2100, "unit": "MPa", "test_standard": "ISO 178", "condition": {"temperature_c": 23}},
        ]
    if role == "pc1000":
        return [
            {"code": "density", "value_num": 1.20, "unit": "g/cm³", "test_standard": "ISO 1183", "condition": {"temperature_c": 23}},
            {"code": "tensile_strength", "value_num": 62, "unit": "MPa", "test_standard": "ISO 527-2", "condition": {"temperature_c": 23}},
        ]
    if role == "pp":
        return [
            {"code": "heat_aging_retention", "value_num": 58, "unit": "%", "test_standard": "IEC 60216 / 供应商 TDS（演示）", "condition": heat_cond},
            {"code": "notched_izod", "value_num": 8.2, "unit": "kJ/m²", "test_standard": "ISO 179-1", "condition": {"temperature_c": 23}},
            {"code": "flexural_modulus", "value_num": 2800, "unit": "MPa", "test_standard": "ISO 178", "condition": {"temperature_c": 23}},
            {"code": "chemical_resistance", "value_text": "耐洗涤剂", "unit": "", "test_standard": "", "condition": {"medium": "洗涤剂"}},
        ]
    return []


def _default_process_rows() -> list[dict]:
    return [
        {"stage": "干燥", "param_code": "drying_time", "param_name": "干燥时间", "min_val": 4, "typ_val": 5, "max_val": 6, "unit": "h"},
        {"stage": "注塑", "param_code": "barrel_max_temp", "param_name": "料筒温度上限", "min_val": 270, "typ_val": 280, "max_val": 290, "unit": "°C"},
    ]


def add_product(db, *, grade_code: str, name: str, polymer_code: str, properties: list[dict] | None = None,
                components: list[dict] | None = None, formula_status: str = "published",
                window_rows: list[dict] | None = None, tds_key: str | None = None, tds_title: str | None = None,
                tds_content: str = "", temperature_tags: tuple = ("洗衣机", "家电", "结构件"),
                color: str = "浅灰", compliance: tuple = ("RoHS", "REACH"), processes: tuple = ("注塑",),
                cost_min: float | None = None, cost_max: float | None = None, process_asset_id: str | None = None,
                status: str = "published", valid_to=None, formula_code: str | None = None,
                tds_source_uri: str = "", product_id: str | None = None, tds_asset: KnowledgeAsset | None = None,
                version_no: int = 1) -> dict:
    product = Product(
        tenant_id=TENANT, grade_code=grade_code, name=name, supplier="演示供应商", polymer_code=polymer_code,
        material_category="工程塑料", base_polymer_id=None, reinforcement="GF30" if "GF30" in grade_code else "",
        color=color, color_hex="#C8C8C8", shape_tags_json=[], features_json=[],
        application_tags_json=list(temperature_tags), process_methods_json=list(processes),
        compliance_json=list(compliance), supplier_status="正常", commercial_status="量产",
        availability_status="可用", cost_min=cost_min, cost_max=cost_max, cost_currency="CNY",
        cost_basis="演示估算", status=status, version_no=version_no, valid_to=valid_to,
        is_demo=True, created_by="user-engineer",
    )
    if product_id:
        product.id = product_id
    db.add(product)
    db.flush()
    for p in properties or []:
        db.add(PropertyValue(
            tenant_id=TENANT, product_id=product.id, property_code=p["code"],
            property_name=p.get("name", p["code"]), value_num=p.get("value_num"), value_text=p.get("value_text"),
            unit=p.get("unit", ""), test_standard=p.get("test_standard", ""),
            condition_json=p.get("condition") or {}, value_type=p.get("value_type", "typical"),
            specimen=p.get("specimen", ""), orientation=p.get("orientation", ""), source_asset_id=None,
            revision=1, status="published", is_demo=True,
        ))
    formula = None
    if components:
        formula_code = formula_code or f"{grade_code}-F1"
        formula = FormulaVersion(
            tenant_id=TENANT, product_id=product.id, formula_code=formula_code, version_no=1,
            name=f"{grade_code} 基础配方", purpose="演示基础配方", base_polymer_code=polymer_code,
            base_polymer_id=product.id, source="internal", status=formula_status,
            total_pct=round(sum(c["mass"] for c in components), 3), is_demo=True, created_by="user-engineer",
        )
        db.add(formula)
        db.flush()
        for c in components:
            db.add(FormulaComponent(
                formula_version_id=formula.id, component_code=c["code"], component_name=c.get("name", c["code"]),
                role=c.get("role", "other"), mass_pct=c["mass"], max_pct=c.get("max_pct"),
                min_pct=c.get("min_pct"), add_stage="", supplier_code="", unit_cost_per_kg=c.get("price"),
                price_currency="CNY", price_valid_until=c.get("price_valid_until"), source="internal",
                evidence_asset_id=None, notes="",
            ))
        db.flush()
    window_group = None
    if window_rows is not None:
        window_group = str(uuid.uuid4())
        for row in window_rows:
            db.add(ProcessWindow(
                tenant_id=TENANT, window_group_id=window_group, product_id=product.id,
                formula_version_id=formula.id if formula else None,
                basis_formula_ref=(f"{formula.formula_code} v{formula.version_no}" if formula else ""),
                stage=row["stage"], param_code=row["param_code"], param_name=row["param_name"],
                min_val=row.get("min_val"), typ_val=row.get("typ_val"), max_val=row.get("max_val"),
                unit=row.get("unit", ""), condition_json=row.get("condition") or {},
                applicability_json={"equipment": "演示注塑机/螺杆构型，需复核"},
                risk_notes="设备条件不匹配时需工艺专家复核与试模验证",
                source_asset_id=process_asset_id, status="published", version_no=1, is_demo=True,
                created_by="user-engineer",
            ))
        db.flush()
    tds = tds_asset
    if tds_key and tds_content:
        tds = make_asset(db, asset_key=tds_key, title=tds_title or f"{grade_code} 技术数据表（演示）",
                         asset_type="tds", content=tds_content, product_id=product.id,
                         source_uri=tds_source_uri)
    if tds is not None:
        product.source_asset_id = tds.id
    db.flush()
    return {"product": product, "formula": formula, "window_group": window_group, "tds": tds}


def build_world(db, *, profile: dict | None = None, roles: tuple = ("pa66", "pbt", "pcabs", "pc1000"),
                include_cost_note: bool = True, include_tech_notes: bool = True, r3_assets: bool = False,
                add_second_pc: bool = False) -> dict:
    """构建一个与演示种子结构一致的测试世界。"""
    shared = make_shared_assets(db, include_cost_note=include_cost_note, include_tech_notes=include_tech_notes)
    process_asset_id = shared["process-guide"].id
    products: dict[str, dict] = {}
    rows = _default_process_rows()

    def _add(role: str) -> dict:
        if role == "pa66":
            out = add_product(db, grade_code="PA66-GF30", name="PA66-GF30 增强阻燃尼龙", polymer_code="PA66",
                              properties=_props_for("pa66"), components=default_pa66_components(""), window_rows=rows,
                              tds_key="pa66-gf30-tds", tds_content=PA66_TDS, cost_min=13.0, cost_max=15.0,
                              process_asset_id=process_asset_id)
        elif role == "pbt":
            out = add_product(db, grade_code="PBT-GF30", name="PBT-GF30 增强阻燃聚酯", polymer_code="PBT",
                              properties=_props_for("pbt"), components=default_pbt_components(), window_rows=rows,
                              tds_key="pbt-gf30-tds", tds_content=PBT_TDS, cost_min=12.0, cost_max=14.0,
                              process_asset_id=process_asset_id)
        elif role == "pcabs":
            out = add_product(db, grade_code="PC/ABS", name="PC/ABS 阻燃合金", polymer_code="PC/ABS",
                              properties=_props_for("pcabs"), components=default_pcabs_components(), window_rows=rows,
                              tds_key="pc-abs-tds", tds_content=PCABS_TDS, cost_min=16.0, cost_max=18.0,
                              process_asset_id=process_asset_id)
        elif role == "pc1000":
            out = add_product(db, grade_code="PC-1000", name="PC-1000 透明注塑级", polymer_code="PC",
                              properties=_props_for("pc1000"), components=default_pc1000_components(),
                              window_rows=rows, tds_key="pc-1000-tds", tds_content=PC1000_TDS,
                              cost_min=18.0, cost_max=20.0, process_asset_id=process_asset_id)
        elif role == "pp":
            out = add_product(db, grade_code="PP-T20", name="PP-T20 增强聚丙烯", polymer_code="PP",
                              properties=_props_for("pp"), components=None, window_rows=rows,
                              tds_key="pp-t20-tds", tds_content=PP_TDS, cost_min=9.0, cost_max=11.0,
                              process_asset_id=process_asset_id)
        else:
            raise ValueError(role)
        products[role] = out
        return out

    for role in roles:
        _add(role)
    if add_second_pc:
        products["pc1100"] = add_product(
            db, grade_code="PC-1100", name="PC-1100 透明注塑级（第二牌号）", polymer_code="PC",
            properties=self_pc1100_props(), components=default_pc1000_components(), window_rows=rows,
            tds_key="pc-1100-tds", tds_content=PC1100_TDS, cost_min=19.0, cost_max=22.0,
            process_asset_id=process_asset_id,
        )

    r3_assets_created = []
    if r3_assets:
        r3_assets_created.append(make_asset(
            db, asset_key="patent-cn-thermal-aging-pp", title="一种耐湿热老化聚丙烯组合物（演示专利）",
            asset_type="patent",
            content=("一种耐湿热老化聚丙烯组合物（演示专利）\n\n"
                     "实施例：引入抗氧体系后，90℃/85%RH、1000h 老化后拉伸强度保持率可达 85%；"
                     "适用于洗衣机结构件等长期湿热场景。\n\n"
                     "注意：专利实施例的基体与测试条件与目标需求存在差异，需试验验证；不构成 FTO（自由实施）结论。"),
        ))
        r3_assets_created.append(make_asset(
            db, asset_key="lit-washing-machine-pa66", title="洗衣机结构件用聚酰胺湿热老化研究（演示文献）",
            asset_type="literature",
            content=("洗衣机结构件用聚酰胺湿热老化研究（演示文献）\n\n"
                     "文献指出：85℃/85%RH 长期老化下，PA66 的力学保持率与抗氧体系、玻纤界面密切相关；"
                     "薄壁阻燃件需兼顾 UL 94 V-0 与冲击韧性。\n\n"
                     "文献条件与目标工况可能不一致，需适配验证。"),
        ))
        # 未发布与无关资料：不得进入 R3 候选
        make_asset(db, asset_key="patent-draft-only", title="未发布专利草稿：耐湿热聚丙烯",
                   asset_type="patent", status="pending_review",
                   content="一种耐湿热老化聚丙烯组合物，保持率 99%，洗衣机结构件。")
        make_asset(db, asset_key="patent-unrelated-mold", title="模具冷却水道设计（演示专利）",
                   asset_type="patent", content="该专利涉及模具冷却水道结构设计与加工效率，不涉及材料性能或配方。")
    req, baseline = make_requirement(db, profile or demo_profile())
    db.commit()
    return {"requirement": req, "baseline": baseline, "products": products, "assets": shared,
            "r3_assets": r3_assets_created, "customer_id": req.customer_id}


PC1100_TDS = (
    "PC-1100 技术数据表（演示）\n\n"
    "23℃ 密度 1.19 g/cm³（ISO 1183）；23℃ 拉伸强度 60 MPa（ISO 527-2）。\n\n"
    "合规：RoHS、REACH；适用工艺：注塑成型。\n\n"
    "颜色：浅灰。"
)


def self_pc1100_props() -> list[dict]:
    return [
        {"code": "density", "value_num": 1.19, "unit": "g/cm³", "test_standard": "ISO 1183", "condition": {"temperature_c": 23}},
        {"code": "tensile_strength", "value_num": 60, "unit": "MPa", "test_standard": "ISO 527-2", "condition": {"temperature_c": 23}},
    ]


def make_requirement(db, profile: dict, *, status: str = "baseline_confirmed", code: str | None = None,
                     title: str = "洗衣机门锁支架材料选型", with_baseline: bool = True) -> tuple[Requirement, RequirementBaseline | None]:
    code = code or f"REQ-TEST-{uuid.uuid4().hex[:6].upper()}"
    customer = Customer(
        tenant_id=TENANT, name="演示家电客户", uscc="91330200MA2DEMO001", industry="家电", region="浙江宁波",
        owner_id="user-sales", status="active", is_demo=True, created_by="user-sales",
    )
    db.add(customer)
    db.flush()
    req = Requirement(
        tenant_id=TENANT, code=code, customer_id=customer.id, title=title, description="",
        owner_id="user-sales", status=status, progress=40, is_demo=True, created_by="user-sales",
    )
    db.add(req)
    db.flush()
    baseline = None
    if with_baseline:
        baseline = RequirementBaseline(
            tenant_id=TENANT, requirement_id=req.id, version_no=1, profile_json=profile, weight_json={},
            change_reason="G0 确认（测试）", schema_version="1.0", confirmed_by="user-engineer", is_current=True,
        )
        db.add(baseline)
        db.flush()
        req.current_baseline_id = baseline.id
    db.commit()
    return req, baseline


def run_engine(db, profile: dict, **kwargs):
    return engine.run_match_engine(db, tenant_id=TENANT, profile=profile, **kwargs)


def cand_for(result, grade: str):
    for c in result.candidates:
        if c.get("product_grade_code") == grade:
            return c
    raise AssertionError(f"candidate {grade} not found; have {[c.get('product_grade_code') for c in result.candidates]}")


def base_components(db, formula_id: str) -> dict[str, float]:
    from sqlalchemy import select

    rows = db.scalars(select(FormulaComponent).where(FormulaComponent.formula_version_id == formula_id)).all()
    return {r.component_code: float(r.mass_pct) for r in rows}


# =========================================================================== 6.1 constraint evaluation
def test_evaluate_same_condition_met_and_unit_conversion():
    cond = {"temperature_c": 85, "humidity_pct": 85, "duration_h": 1000, "medium": "湿热"}
    c = {"property_code": "heat_aging_retention", "operator": ">=", "value": 80, "unit": "%", "priority": "hard",
         "test_standard": "IEC 60216", "condition": cond}
    rec = {"value_num": 82, "unit": "%", "test_standard": "IEC 60216", "condition": cond, "value_type": "typical"}
    res = engine.evaluate_constraint(rec, c)
    assert res["status"] == "met" and res["comparable"] is True and res["coverage"] == 1.0
    assert res["reason"]
    # 同量纲单位换算：0.16 GPa >= 0.15 GPa
    c_gpa = {"property_code": "tensile_strength", "operator": ">=", "value": 0.15, "unit": "GPa",
             "priority": "hard", "test_standard": "ISO 527-2", "condition": {"temperature_c": 23}}
    rec_mpa = {"value_num": 160, "unit": "MPa", "test_standard": "ISO 527-2", "condition": {"temperature_c": 23}}
    assert engine.evaluate_constraint(rec_mpa, c_gpa)["status"] == "met"
    # 不同量纲 → 不可比
    rec_bad_unit = {"value_num": 160, "unit": "%", "test_standard": "ISO 527-2", "condition": {"temperature_c": 23}}
    bad = engine.evaluate_constraint(rec_bad_unit, c_gpa)
    assert bad["status"] == "not_comparable" and bad["comparable"] is False


def test_condition_thickness_and_value_type_mismatch_not_comparable():
    heat_cond = {"temperature_c": 85, "humidity_pct": 85, "duration_h": 1000, "medium": "湿热"}
    c_heat = {"property_code": "heat_aging_retention", "operator": ">=", "value": 80, "unit": "%",
              "priority": "hard", "test_standard": "IEC 60216", "condition": heat_cond}
    rec_short = {"value_num": 90, "unit": "%", "test_standard": "IEC 60216",
                 "condition": {**heat_cond, "duration_h": 500}}
    res = engine.evaluate_constraint(rec_short, c_heat)
    assert res["status"] == "not_comparable" and "duration_h" in res["condition_diff"] and res["gap"]
    c_ul = {"property_code": "ul94", "operator": "eq", "value": "V-0", "unit": "等级", "priority": "hard",
            "test_standard": "UL 94", "condition": {"thickness_mm": 1.5}}
    rec_3mm = {"value_text": "V-0", "unit": "", "test_standard": "UL 94", "condition": {"thickness_mm": 3.0}}
    res_ul = engine.evaluate_constraint(rec_3mm, c_ul)
    assert res_ul["status"] == "not_comparable" and "thickness_mm" in res_ul["condition_diff"]
    # 典型值 vs 保证值口径不一致
    c_guar = {**c_heat, "value_type": "guaranteed"}
    rec_typ = {"value_num": 90, "unit": "%", "test_standard": "IEC 60216", "value_type": "typical",
               "condition": heat_cond}
    res_type = engine.evaluate_constraint(rec_typ, c_guar)
    assert res_type["status"] == "not_comparable" and "值类型" in res_type["reason"]
    # 方法不一致
    rec_wrong_method = {"value_num": 90, "unit": "%", "test_standard": "ISO 527-2", "condition": heat_cond}
    assert engine.evaluate_constraint(rec_wrong_method, c_heat)["status"] == "not_comparable"


def test_unknown_missing_assumed_constraint_never_met():
    c = {"property_code": "heat_aging_retention", "operator": ">=", "value": 80, "unit": "%", "priority": "hard",
         "test_standard": "IEC 60216", "condition": {"temperature_c": 85, "duration_h": 1000, "medium": "湿热"}}
    assert engine.evaluate_constraint(None, c)["status"] == "unknown"
    assert engine.evaluate_constraint(None, c)["coverage"] == 0.25
    assert engine.evaluate_constraint(None, {**c, "status": "assumed"})["status"] == "assumed"
    assert engine.evaluate_constraint(None, {**c, "status": "unknown"})["status"] == "unknown"
    # 缺物性记录（unknown）与 not_met 均不得视为满足
    rec_low = {"value_num": 70, "unit": "%", "test_standard": "IEC 60216",
               "condition": {"temperature_c": 85, "duration_h": 1000, "medium": "湿热"}}
    low = engine.evaluate_constraint(rec_low, c)
    assert low["status"] == "not_met" and low["coverage"] == 0.15 and low["gap"]


def test_gate_and_set_semantics():
    gate = {"property_code": "compliance", "operator": "contains_all", "value": ["RoHS", "REACH"],
            "priority": "hard", "is_gate": True}
    rec = {"value_list": ["RoHS", "REACH", "ELV"], "value_text": "RoHS、REACH、ELV"}
    assert engine.evaluate_constraint(rec, gate)["status"] == "met"
    assert engine.evaluate_constraint({"value_list": ["RoHS"]}, gate)["status"] == "not_met"
    assert engine.evaluate_constraint({"value_list": []}, gate)["status"] == "unknown"
    process = {"property_code": "process", "operator": "contains", "value": "注塑", "priority": "hard", "is_gate": True}
    assert engine.evaluate_constraint({"value_list": ["注塑成型"]}, process)["status"] == "met"
    assert engine.evaluate_constraint({"value_list": ["挤出"]}, process)["status"] == "not_met"


def test_range_and_text_and_rating():
    c = {"property_code": "density", "operator": "range", "value": [1.15, 1.25], "unit": "g/cm³",
         "priority": "hard", "test_standard": "ISO 1183", "condition": {"temperature_c": 23}}
    rec = {"value_num": 1.20, "unit": "g/cm³", "test_standard": "ISO 1183", "condition": {"temperature_c": 23}}
    assert engine.evaluate_constraint(rec, c)["status"] == "met"
    rec_out = {**rec, "value_num": 1.30}
    assert engine.evaluate_constraint(rec_out, c)["status"] == "not_met"
    color = {"property_code": "color", "operator": "eq", "value": "浅灰", "priority": "preference"}
    assert engine.evaluate_constraint({"value_text": "浅灰色"}, color)["status"] == "met"
    assert engine.evaluate_constraint({"value_text": "黑色"}, color)["status"] == "not_met"
    ul = {"property_code": "ul94", "operator": "eq", "value": "V-0", "unit": "等级", "priority": "hard",
          "test_standard": "UL 94", "condition": {"thickness_mm": 1.5}}
    v1 = {"value_text": "V-1", "unit": "", "test_standard": "UL 94", "condition": {"thickness_mm": 1.5}}
    assert engine.evaluate_constraint(v1, ul)["status"] == "not_met"
    assert engine.evaluate_constraint({"value_text": "V0", "unit": "", "test_standard": "UL 94",
                                       "condition": {"thickness_mm": 1.5}}, ul)["status"] == "met"


def test_polymer_and_playbook_matching_not_misjudged():
    heat_cond = {"temperature_c": 85, "humidity_pct": 85, "duration_h": 1000, "medium": "湿热"}
    pa66 = pb_mod.playbooks_for("PA66", "heat_aging_retention")
    pbt = pb_mod.playbooks_for("PBT", "heat_aging_retention")
    pcabs = pb_mod.playbooks_for("PC/ABS", "heat_aging_retention")
    assert {p["id"] for p in pa66} == {"pb-pa66-heat-aging"}
    assert {p["id"] for p in pbt} == {"pb-pbt-heat-hydrolysis"}
    assert {p["id"] for p in pcabs} == {"pb-pcabs-heat-aging"}
    assert pb_mod.playbooks_for("PP", "heat_aging_retention") == []
    assert pb_mod.polymer_matches("PC-ABS", pb_mod.get_playbook("pb-pcabs-ul94"))
    assert not pb_mod.polymer_matches("PBT", pb_mod.get_playbook("pb-pa66-ul94"))
    assert engine._conditions_subset({"temperature_c": 85, "duration_h": 1000, "medium": "湿热"}, heat_cond)
    assert not engine._conditions_subset({"temperature_c": 120, "duration_h": 1000, "medium": "湿热"}, heat_cond)


# =========================================================================== 6.2 routing
def test_r1_two_products_direct_recommendation_no_new_formula(db):
    world = build_world(db, profile=r1_profile(), roles=("pc1000",), add_second_pc=True)
    res = run_engine(db, r1_profile())
    assert res.route_code == "R1" and res.needs_authorization is False and res.no_go is False
    assert [c["product_grade_code"] for c in res.candidates] == ["PC-1000", "PC-1100"] or \
        {c["product_grade_code"] for c in res.candidates} == {"PC-1000", "PC-1100"}
    assert len(res.candidates) == 2
    for c in res.candidates:
        assert c["route_code"] == "R1" and c["formula_spec"] is None
        assert c["formula_existing_id"] is not None
        assert len(c["evidence_requests"]) >= 2
        assert all(r["priority"] == "hard" and r["status"] == "met" for r in c["coverage_matrix"] if r["priority"] == "hard")
        assert c["match_score"] >= 90
    # R1 不落库、不生成新配方
    from sqlalchemy import func, select
    assert db.scalar(select(func.count()).select_from(FormulaVersion)) == 2
    # 硬失败不得被平均分抵消：把 PC-1100 的密度改为不合格 → 仅 1 款 R1，如实说明
    from app.models import PropertyValue
    pv = db.scalar(select(PropertyValue).where(PropertyValue.product_id == world["products"]["pc1100"]["product"].id,
                                               PropertyValue.property_code == "density"))
    pv.value_num = 1.60
    db.commit()
    res2 = run_engine(db, r1_profile())
    assert res2.route_code == "R1" and len(res2.candidates) == 1
    assert res2.candidates[0]["product_grade_code"] == "PC-1000"
    assert "仅 1 款" in res2.route_reason
    assert "仅 1 款" in res2.candidates[0]["summary"]


def test_r1_only_one_product_honest_and_drafts_excluded(db):
    world = build_world(db, profile=r1_profile(), roles=("pc1000",))
    res = run_engine(db, r1_profile())
    assert res.route_code == "R1" and len(res.candidates) == 1
    assert "仅 1 款" in res.route_reason and "不凑" in res.route_reason
    # 草稿产品（即使满足全部硬约束）不得进入产品池 / R1
    whitelist = add_product(db, grade_code="PC-9000", name="PC-9000 草稿牌号", polymer_code="PC",
                            properties=self_pc1100_props(), components=default_pc1000_components(),
                            cost_min=10, cost_max=12, tds_key="pc-9000-tds", tds_content=PC1100_TDS,
                            status="draft", temperature_tags=("洗衣机", "家电", "结构件"))
    db.commit()
    res2 = run_engine(db, r1_profile())
    assert res2.route_code == "R1" and len(res2.candidates) == 1
    assert res2.evaluated_products == 1
    assert all(c["product_grade_code"] != "PC-9000" for c in res2.candidates)
    _ = whitelist, world


def test_r1_requires_tds_evidence_else_rejected(db):
    build_world(db, profile=r1_profile(), roles=("pc1000",))
    # 删除 TDS（source_asset_id 悬空）→ R1 无证据，不得直推
    from sqlalchemy import select
    asset = db.scalar(select(KnowledgeAsset).where(KnowledgeAsset.asset_key == "pc-1000-tds"))
    product = db.scalar(select(Product).where(Product.grade_code == "PC-1000"))
    product.source_asset_id = None
    asset.product_id = None
    asset.status = "retired"
    db.commit()
    res = run_engine(db, r1_profile())
    assert res.candidates == []
    assert res.route_code == "R3"
    assert any("证据" in n for n in res.route_notes)
    assert res.needs_authorization is True


def test_r2_demo_candidates_playbooks_mass_balance_and_gaps(db):
    world = build_world(db)
    res = run_engine(db, demo_profile())
    assert res.route_code == "R2" and res.needs_authorization is False
    assert len(res.candidates) == 3
    grades = {c["product_grade_code"] for c in res.candidates}
    assert grades == {"PA66-GF30", "PBT-GF30", "PC/ABS"}
    assert [c["rank_no"] for c in res.candidates] == [1, 2, 3]
    assert all(c["route_code"] == "R2" for c in res.candidates)

    pa66 = cand_for(res, "PA66-GF30")
    base = world["products"]["pa66"]["formula"]
    base_before = base_components(db, base.id)
    spec = pa66["formula_spec"]
    comps = {c["component_code"]: c["mass_pct"] for c in spec["components"]}
    assert abs(sum(comps.values()) - 100.0) <= 0.1
    assert comps["AO-1"] == 1.0 and comps["FR-P"] == 13.0 and comps["TOU-1"] == 4.5
    assert comps["PA66"] == 49.5
    assert spec["base_polymer_code"] == "PA66" and spec["base_polymer_id"] == base.base_polymer_id
    assert spec["product_id"] == world["products"]["pa66"]["product"].id
    assert spec["base_formula_id"] == base.id
    assert spec["status"] == "draft"
    # 基础已发布配方未被原地修改
    assert base_components(db, base.id) == base_before
    assert base_before["AO-1"] == 0.5 and base_before["FR-P"] == 10.0
    # 预期覆盖：heat 70+12=82 met；UL94→V-0；izod 6.8+1.5=8.3
    rows = {r["property_code"]: r for r in pa66["coverage_matrix"]}
    assert rows["heat_aging_retention"]["status"] == "met" and rows["heat_aging_retention"]["projected"] is True
    assert rows["ul94"]["status"] == "met" and rows["ul94"]["projected"] is True
    assert rows["notched_izod"]["status"] == "met" and rows["notched_izod"]["projected"] is True
    assert rows["ul94"]["base_status"] == "not_met"
    assert "待试配" in rows["ul94"]["note"]
    assert pa66["confidence"] == "medium" and pa66["gap_count"] == 0
    assert any("R2" in r for r in pa66["confidence_reasons"])
    assert pa66["match_score"] == 100.0
    assert pa66["changes"] and any(c["change_type"] == "base_balance" for c in pa66["changes"])
    assert pa66["mechanism"]["base_lock"]["locked"] is True
    pbt = cand_for(res, "PBT-GF30")
    pbt_comps = {c["component_code"]: c["mass_pct"] for c in pbt["formula_spec"]["components"]}
    assert abs(sum(pbt_comps.values()) - 100.0) <= 0.1
    assert pbt_comps["AO-1"] == 1.5 and pbt_comps["TOU-1"] == 4.0 and pbt_comps["HYD-1"] == 0.8
    assert abs(pbt_comps["PBT"] - 51.7) <= 0.001
    assert pbt["match_score"] == 100.0 and pbt["confidence"] == "medium"

    pcabs = cand_for(res, "PC/ABS")
    pc_comps = {c["component_code"]: c["mass_pct"] for c in pcabs["formula_spec"]["components"]}
    assert abs(sum(pc_comps.values()) - 100.0) <= 0.1
    assert pc_comps["PC"] == 52.6 and pc_comps["FR-P"] == 16.0 and pc_comps["AO-1"] == 1.2
    pc_rows = {r["property_code"]: r for r in pcabs["coverage_matrix"]}
    assert pc_rows["heat_aging_retention"]["status"] == "met" and pc_rows["heat_aging_retention"]["projected"]
    assert pc_rows["ul94"]["status"] == "met" and pc_rows["ul94"]["projected"]
    assert pc_rows["chemical_resistance"]["status"] == "not_met"
    assert pc_rows["flexural_modulus"]["status"] == "not_met"
    gap_codes = {g["property_code"] for g in pcabs["key_gaps"]}
    assert {"chemical_resistance", "flexural_modulus"} <= gap_codes
    assert pcabs["confidence"] == "low" and pcabs["gap_count"] >= 3
    assert pcabs["match_score"] < pa66["match_score"]
    assert "残余缺口" in pcabs["summary"]
    # 同级排序按匹配度降序
    scores = [c["match_score"] for c in res.candidates]
    assert scores == sorted(scores, reverse=True)
    # 所有候选都不把 R2 预期改善列为 key_gaps
    for c in res.candidates:
        for g in c["key_gaps"]:
            assert "预期改善" not in str(g.get("reason"))


def test_r2_condition_mismatch_blocks_projection(db):
    build_world(db, roles=("pa66",))
    profile = demo_profile()
    profile["constraints"][0]["condition"] = {"temperature_c": 120, "humidity_pct": 85, "duration_h": 1000, "medium": "湿热"}
    res = run_engine(db, profile)
    assert res.route_code == "R2"
    pa66 = cand_for(res, "PA66-GF30")
    rows = {r["property_code"]: r for r in pa66["coverage_matrix"]}
    # 120℃ 与产品 85℃ 条件不一致 → 不可比且不得用 85℃ Playbook 预期覆盖
    assert rows["heat_aging_retention"]["status"] == "not_comparable"
    assert rows["heat_aging_retention"]["projected"] is False
    assert rows["heat_aging_retention"]["expected_effect"] is None
    assert "heat_aging_retention" in {g["property_code"] for g in pa66["key_gaps"]}
    # 但其他缺口（UL94/izod）仍有适用 Playbook → 仍为 R2 候选
    assert rows["ul94"]["projected"] is True
    assert pa66["confidence"] in ("medium", "low")


def test_r2_preferred_and_forced_routes(db):
    build_world(db)
    res = run_engine(db, demo_profile(), preferred_product_id="__invalid__")
    assert res.route_code == "R2" and len(res.candidates) == 3  # 无效 preferred 回退完整路由
    pcabs_id = res.candidates[0]["product_id"]
    pa66 = cand_for(res, "PA66-GF30")
    pbt = cand_for(res, "PBT-GF30")
    pcabs = cand_for(res, "PC/ABS")
    r2_pcabs = run_engine(db, demo_profile(), force_route="R2", preferred_product_id=pcabs["product_id"])
    assert r2_pcabs.route_code == "R2" and [c["product_grade_code"] for c in r2_pcabs.candidates] == ["PC/ABS"]
    r2_pa66 = run_engine(db, demo_profile(), force_route="R2", preferred_product_id=pa66["product_id"])
    assert [c["product_grade_code"] for c in r2_pa66.candidates] == ["PA66-GF30"]
    # 强制 R2 且选定产品没有 Playbook → 不回落 R3，不编造候选
    pc1000_id = db.scalar(__import__("sqlalchemy").select(Product.id).where(Product.grade_code == "PC-1000"))
    r2_none = run_engine(db, demo_profile(), force_route="R2", preferred_product_id=pc1000_id)
    assert r2_none.route_code == "R2" and r2_none.candidates == [] and r2_none.no_go is True
    assert r2_none.needs_authorization is False
    # 指定 PC-1000 普通路由：R1/R2 指定产品失败 → 回退完整路由（不跳过产品库）
    normal_pref = run_engine(db, demo_profile(), preferred_product_id=pc1000_id)
    assert normal_pref.route_code == "R2" and len(normal_pref.candidates) == 3
    # 强制 R1 且无全满足 → 空且 no_go
    r1_none = run_engine(db, demo_profile(), force_route="R1")
    assert r1_none.route_code == "R1" and r1_none.candidates == [] and r1_none.no_go
    _ = pbt, pcabs_id


def test_r2_all_playbooks_fail_or_evidence_missing(db):
    world = build_world(db, roles=("pa66",))
    # 删掉阻燃技术说明 → UL94 缺口无证据，不应用 FR-P 增量
    asset = db.scalar(__import__("sqlalchemy").select(KnowledgeAsset).where(
        KnowledgeAsset.asset_key == "flame-retardant-tech-note"))
    asset.status = "retired"
    db.commit()
    res = run_engine(db, demo_profile())
    assert res.route_code == "R2"
    pa66 = cand_for(res, "PA66-GF30")
    comps = {c["component_code"]: c["mass_pct"] for c in pa66["formula_spec"]["components"]}
    assert comps["FR-P"] == 10.0  # 未被修改
    rows = {r["property_code"]: r for r in pa66["coverage_matrix"]}
    assert rows["ul94"]["status"] == "not_met" and rows["ul94"]["projected"] is False
    assert "ul94" in {g["property_code"] for g in pa66["key_gaps"]}
    # 所有技术说明都不可用 → 无 R2 → R3（未授权）
    for key in ("heat-stabilizer-tech-note", "toughening-tech-note"):
        a = db.scalar(__import__("sqlalchemy").select(KnowledgeAsset).where(KnowledgeAsset.asset_key == key))
        a.status = "retired"
    db.commit()
    res2 = run_engine(db, demo_profile())
    assert res2.route_code == "R3" and res2.needs_authorization is True and res2.candidates == []
    assert "R3" in res2.route_reason and "未授权" in res2.route_reason


def test_r2_mass_balance_max_pct_and_validation(db):
    world = build_world(db, roles=("pa66",))
    base = world["products"]["pa66"]["formula"]
    from sqlalchemy import select
    fr = db.scalar(select(FormulaComponent).where(FormulaComponent.formula_version_id == base.id,
                                                  FormulaComponent.component_code == "FR-P"))
    fr.max_pct = 11.0
    db.commit()
    pb = pb_mod.get_playbook("pb-pa66-ul94")
    plan = optimizer.apply_r2_plan(db, product=world["products"]["pa66"]["product"], base_formula=base,
                                   playbook_list=[pb])
    assert plan["ok"] is False and "超出上限" in plan["reason"]
    # 直接校验质量分数越界：98.5% 必须被拒绝
    spec = {"base_polymer_id": base.base_polymer_id, "base_polymer_code": "PA66",
            "product_id": world["products"]["pa66"]["product"].id,
            "components": [{"component_code": "PA66", "role": "base_polymer", "mass_pct": 98.5}]}
    errors = optimizer.validate_formula_spec(
        spec, base_formula=base, product=world["products"]["pa66"]["product"])
    assert any("合计" in e for e in errors)
    # 基体锁定：换 base_polymer_id 必须被拒绝
    spec_bad = {"base_polymer_id": "other-product", "base_polymer_code": "PA66",
                "product_id": world["products"]["pa66"]["product"].id,
                "components": [{"component_code": "PA66", "role": "base_polymer", "mass_pct": 100.0}]}
    errs = optimizer.validate_formula_spec(spec_bad, base_formula=base,
                                          product=world["products"]["pa66"]["product"])
    assert any("基体锁定" in e for e in errs)
    # 基体组分缺失 / 重复组分 / 上下限
    spec_dup = {"base_polymer_id": base.base_polymer_id, "base_polymer_code": "PA66",
                "product_id": world["products"]["pa66"]["product"].id,
                "components": [{"component_code": "PA66", "role": "base_polymer", "mass_pct": 50},
                               {"component_code": "PA66", "role": "base_polymer", "mass_pct": 50}]}
    errs_dup = optimizer.validate_formula_spec(spec_dup, base_formula=base,
                                               product=world["products"]["pa66"]["product"])
    assert any("重复" in e for e in errs_dup)


def test_process_window_clone_and_bounds(db):
    world = build_world(db, roles=("pa66",))
    base = world["products"]["pa66"]["formula"]
    pbs = [pb_mod.get_playbook("pb-pa66-heat-aging"), pb_mod.get_playbook("pb-pa66-ul94")]
    plan = optimizer.apply_r2_plan(db, product=world["products"]["pa66"]["product"], base_formula=base,
                                   playbook_list=pbs)
    assert plan["ok"] is True
    ps = plan["process_spec"]
    assert ps is not None and ps["base_window_group_id"]
    rows = {r["param_code"]: r for r in ps["rows"]}
    # drying_time +1h；barrel 温度 -5°C；且 min<=typ<=max
    assert rows["drying_time"]["min_val"] == 5 and rows["drying_time"]["typ_val"] == 6 and rows["drying_time"]["max_val"] == 7
    assert rows["barrel_max_temp"]["min_val"] == 265 and rows["barrel_max_temp"]["typ_val"] == 275 and rows["barrel_max_temp"]["max_val"] == 285
    for r in ps["rows"]:
        vals = [r["min_val"], r["typ_val"], r["max_val"]]
        assert vals == sorted(vals) and r["unit"]
    proc_changes = [c for c in plan["changes"] if c.get("change_scope") == "process"]
    assert len(proc_changes) == 2
    assert all(c["evidence_asset_key"] for c in proc_changes)
    # 无工艺窗口 → 不编造
    no_win = add_product(db, grade_code="PA66-NW", name="PA66 无窗口", polymer_code="PA66",
                         properties=_props_for("pa66"), components=default_pa66_components(""),
                         window_rows=None, tds_key="pa66-nw-tds", tds_content=PA66_TDS,
                         cost_min=13, cost_max=15)
    db.commit()
    plan2 = optimizer.apply_r2_plan(db, product=no_win["product"], base_formula=no_win["formula"],
                                    playbook_list=[pb_mod.get_playbook("pb-pa66-heat-aging")])
    assert plan2["ok"] is True and plan2["process_spec"] is None
    assert any("工艺窗口" in g["reason"] for g in plan2["gaps"])


# =========================================================================== 6.4 cost & scoring
def test_cost_formula_missing_and_expired_prices(db):
    product_stub = type("P", (), {"tenant_id": TENANT})()
    profile = {"part_weight_g": 460.0, "annual_volume": 500000,
               "constraints": [{"property_code": "cost", "condition": {"tax_included": True}}]}
    comps = [
        {"component_code": "A", "component_name": "A", "mass_pct": 50, "unit_cost_per_kg": 30.0, "price_valid_until": None},
        {"component_code": "B", "component_name": "B", "mass_pct": 50, "unit_cost_per_kg": 20.0, "price_valid_until": None},
    ]
    cost = cost_mod.estimate_candidate_cost(db, product=product_stub, profile=profile, components=comps)
    material = (50 / 100 * 30 + 50 / 100 * 20) * 460 / 1000  # 11.5
    material_adj = material / 0.97
    assert cost["mid"] == round(material_adj + 3.2, 2)
    assert cost["min"] == round(material_adj * 0.88 + 3.2, 2)
    assert cost["max"] == round(material_adj * 1.12 + 3.2, 2)
    assert cost["min"] < cost["mid"] < cost["max"]
    assert cost["currency"] == "CNY" and cost["tax_included"] is True
    assert any("不构成供应商报价" in a for a in cost["basis"]["assumptions"])
    assert cost["basis"]["is_estimate"] is True
    # 缺价：区间扩大并标假设
    comps_missing = [dict(comps[0]), {**comps[1], "unit_cost_per_kg": None}]
    cm = cost_mod.estimate_candidate_cost(db, product=product_stub, profile=profile, components=comps_missing)
    material_known = 50 / 100 * 30 * 460 / 1000  # 缺失组分按 0 暂不计入（并披露缺口）
    assert cm["mid"] == round(material_known / 0.97 + 3.2, 2)
    assert cm["mid"] == 10.31
    # 区间上浮系数由 12% 扩大为 18%
    assert cm["max"] == round(material_known / 0.97 * 1.18 + 3.2, 2)
    assert cm["basis"]["widened_range"] is True
    assert any("待询价" in g["reason"] for g in cm["gaps"])
    assert cm["missing_price_codes"] == ["B"]
    assert cm["basis"]["widened_range"] is True
    # 价格过期按缺失处理
    comps_expired = [dict(comps[0]), {**comps[1], "price_valid_until": date(2020, 1, 1)}]
    ce = cost_mod.estimate_candidate_cost(db, product=product_stub, profile=profile, components=comps_expired)
    assert ce["basis"]["expired_price_codes"] == ["B"] and any("过期" in g["reason"] for g in ce["gaps"])
    # 全部缺价 → 待报价/无法估算，不给单点
    comps_none = [{**comps[0], "unit_cost_per_kg": None}, {**comps[1], "unit_cost_per_kg": None}]
    cn = cost_mod.estimate_candidate_cost(db, product=product_stub, profile=profile, components=comps_none)
    assert cn["mid"] is None and cn["min"] is None and cn["max"] is None
    assert any("待报价" in g["reason"] for g in cn["gaps"])
    # 缺单件重量 → 无法估算
    cp = cost_mod.estimate_candidate_cost(db, product=product_stub, profile={"constraints": []}, components=comps)
    assert cp["mid"] is None and any("part_weight_g" in g["reason"] for g in cp["gaps"])


def test_r2_cost_and_score_and_confidence_separation(db):
    build_world(db)
    res = run_engine(db, demo_profile())
    pa66 = cand_for(res, "PA66-GF30")
    cost = pa66["cost"]
    assert cost["mid"] is not None and cost["min"] < cost["mid"] < cost["max"]
    assert cost["currency"] == "CNY"
    assert cost["basis"]["processing_cost_per_piece"] == 3.2
    assert 10 <= cost["mid"] <= 30
    # 回算：PA66 R2 配方 mid = 材料成本 /(1-3%) + 3.2
    components = {c["component_code"]: c for c in pa66["formula_spec"]["components"]}
    material = sum(c["mass_pct"] / 100 * c["unit_cost_per_kg"] for c in components.values()) * 460 / 1000
    assert cost["mid"] == round(material / 0.97 + 3.2, 2)
    assert cost["mid"] == 16.22
    # R2 后成本行按候选成本重算，且成本中值 <= 18 时 cost 约束 met
    crow = {r["property_code"]: r for r in pa66["coverage_matrix"]}["cost"]
    assert crow["status"] == "met" and crow["projected"] is False
    # 匹配度 0–100，且匹配度与可信度为独立维度
    assert 0 <= pa66["match_score"] <= 100
    assert "score_basis" in pa66 and "非成功率" in pa66["score_basis"]
    pcabs = cand_for(res, "PC/ABS")
    assert pcabs["confidence"] == "low" and pa66["confidence"] == "medium"
    assert pcabs["match_score"] < pa66["match_score"]
    assert pcabs["cost"]["mid"] == 18.45
    prow = {r["property_code"]: r for r in pcabs["coverage_matrix"]}["cost"]
    assert prow["status"] == "not_met"


def test_r1_confidence_high_and_cost_product_reference(db):
    build_world(db, profile=r1_profile(), roles=("pc1000",))
    res = run_engine(db, r1_profile())
    c = res.candidates[0]
    assert c["confidence"] == "high" and c["gap_count"] == 0
    assert c["match_score"] == 100.0
    assert c["cost"] and c["cost"]["currency"] == "CNY"
    assert c["cost"]["min"] == 18.0 and c["cost"]["max"] == 20.0 and c["cost"]["mid"] == 19.0
    assert c["cost"]["basis"]["is_estimate"] is True
    assert len(c["evidence_requests"]) >= 2
    kinds = {r["kind"] for r in c["evidence_requests"]}
    assert "support_claim" in kinds  # 成本/工艺引用 cost-basis-note / process-guide


# =========================================================================== 6.5 R3
def test_r3_authorization_and_exploratory_candidates(db):
    build_world(db, profile=demo_profile(), roles=("pp",), r3_assets=True, include_tech_notes=False)
    # 未授权：不检索、不生成候选
    unauth = run_engine(db, demo_profile())
    assert unauth.route_code == "R3" and unauth.needs_authorization is True
    assert unauth.candidates == [] and unauth.no_go is False
    assert "授权" in unauth.route_reason
    # 授权：仅命中已发布且相关的证据；草稿/无关资料被排除
    auth = run_engine(db, demo_profile(), authorize_external=True)
    assert auth.route_code == "R3" and auth.needs_authorization is False and auth.no_go is False
    assert 1 <= len(auth.candidates) <= 3
    c = auth.candidates[0]
    assert c["route_code"] == "R3" and c["product_id"] is None and c["formula_spec"] is None
    assert c["title"].startswith("库外探索线索 A ·")
    assert c["confidence"] == "low" and c["match_score"] in (45.0, 47.0, 49.0)
    assert 0 <= c["match_score"] <= 100
    assert all(row["status"] == "unknown" for row in c["coverage_matrix"])
    assert "不构成 FTO" in str(c["risks"]) or any("FTO" in r for r in c["risks"])
    assert any("不可直接作为量产配方" in g["reason"] for g in c["key_gaps"])
    assert len(c["evidence_requests"]) == 1
    req = c["evidence_requests"][0]
    assert req["locator"] and req["quote"] and req["quote_hash"] and req["evidence_level"] == "B"
    keys = [r["asset_key"] for r in c["evidence_requests"]]
    assert "patent-draft-only" not in keys and "patent-unrelated-mold" not in keys
    # 授权也接受基线 external_exploration_authorized
    p2 = demo_profile()
    p2["external_exploration_authorized"] = True
    auth2 = run_engine(db, p2)
    assert auth2.route_code == "R3" and auth2.needs_authorization is False and len(auth2.candidates) >= 1
    # 强制 R3 且未授权 → 仍拦截（需显式授权）
    forced = run_engine(db, demo_profile(), force_route="R3")
    assert forced.needs_authorization is True and forced.candidates == []


def test_r3_no_go_when_no_evidence_and_no_fabrication(db):
    build_world(db, profile=demo_profile(), roles=("pp",), r3_assets=False, include_tech_notes=False)
    # 无工艺/技术资料可用（仅保留与 R3 检索无关的资产），确保检索不到任何线索
    from sqlalchemy import select
    guide = db.scalar(select(KnowledgeAsset).where(KnowledgeAsset.asset_key == "process-guide"))
    guide.status = "retired"
    db.commit()
    res = run_engine(db, demo_profile(), authorize_external=True)
    assert res.route_code == "R3" and res.no_go is True and res.needs_authorization is False
    assert res.candidates == []
    assert "No-go" in res.route_reason or "证据不足" in res.route_reason
    # 仅有不相关已发布资料 → 仍 No-go，不把无关资料当证据
    make_asset(db, asset_key="patent-unrelated", title="模具冷却水道设计（演示专利）", asset_type="patent",
               content="涉及模具冷却水道结构设计与加工效率，不涉及材料性能或配方。")
    db.commit()
    res2 = run_engine(db, demo_profile(), authorize_external=True)
    assert res2.candidates == [] and res2.no_go is True


def test_r3_skips_asset_without_quotable_snapshot(db):
    build_world(db, profile=demo_profile(), roles=("pp",), r3_assets=False, include_tech_notes=False)
    from sqlalchemy import select
    guide = db.scalar(select(KnowledgeAsset).where(KnowledgeAsset.asset_key == "process-guide"))
    guide.status = "retired"
    db.commit()
    # 标题/标签命中关键词，但正文为空 → 无可引用原文 → 不得伪造引用
    make_asset(db, asset_key="patent-empty", title="耐湿热老化聚丙烯专利（空正文）", asset_type="patent", content="")
    db.commit()
    res = run_engine(db, demo_profile(), authorize_external=True)
    assert res.candidates == [] and res.no_go is True
    assert "No-go" in res.route_reason
