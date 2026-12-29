"""版本化 R2 同基体优化 Playbook（确定性演示领域知识）。

Playbook 只允许调整白名单内的助剂比例与工艺窗口，不允许更换基体。
每条会改变配比的变更都绑定知识资产键；解析不到已发布证据时，引擎不会应用该数值变更。
"""
from __future__ import annotations

from typing import Any

PLAYBOOK_VERSION = "1.0"

# 资产键别名（首选主键优先，找不到时按序回退；便于演示种子资产键略有差异时仍可核验）
HEAT_NOTE_KEYS = [
    "heat-stabilizer-tech-note",
    "pa66-heat-stabilizer-tech-note",
    "pbt-heat-stabilizer-tech-note",
    "heat-stabilizer-note",
    "thermal-stabilizer-tech-note",
]
FLAME_NOTE_KEYS = [
    "flame-retardant-tech-note",
    "pa66-flame-retardant-tech-note",
    "pc-abs-flame-retardant-tech-note",
    "flame-retardant-note",
    "fr-tech-note",
]
TOUGH_NOTE_KEYS = [
    "toughening-tech-note",
    "toughening-note",
    "impact-modifier-tech-note",
]
HYDROLYSIS_NOTE_KEYS = [
    "hydrolysis-stabilizer-tech-note",
    "pbt-hydrolysis-tech-note",
    "pbt-hydrolysis-heat-tech-note",
    "hydrolysis-stabilizer-note",
    "heat-stabilizer-tech-note",
]
PROCESS_KEYS_PA66 = [
    "process-guide", "pa66-process-guide", "pa66-process-sop", "process-guide-pa66", "injection-process-guide",
]
PROCESS_KEYS_PBT = [
    "process-guide", "pbt-process-guide", "pbt-process-sop", "process-guide-pbt", "injection-process-guide",
]
PROCESS_KEYS_PCABS = [
    "process-guide", "pc-abs-process-guide", "pcabs-process-guide", "pc-abs-process-sop", "injection-process-guide",
]

# 新增组分默认属性（仅当基础配方中不存在该组分时使用）
COMPONENT_DEFAULTS: dict[str, dict[str, Any]] = {
    "AO-1": {"component_name": "复合抗氧剂 AO-1", "role": "antioxidant", "unit_cost_per_kg": 68.0,
             "max_pct": 1.5, "add_stage": "助剂侧喂"},
    "FR-P": {"component_name": "无卤阻燃剂 FR-P", "role": "flame_retardant", "unit_cost_per_kg": 42.0,
             "max_pct": 16.0, "add_stage": "主喂料"},
    "TOU-1": {"component_name": "增韧剂 TOU-1", "role": "toughener", "unit_cost_per_kg": 55.0,
              "max_pct": 12.0, "add_stage": "助剂侧喂"},
    "HYD-1": {"component_name": "耐水解稳定剂 HYD-1", "role": "hydrolysis_stabilizer", "unit_cost_per_kg": 48.0,
              "max_pct": 2.0, "add_stage": "助剂侧喂"},
}

HEAT_CONDITIONS = {"temperature_c": 85, "duration_h": 1000, "medium": "湿热"}


def _change(code: str, delta: float, *, property_code: str, rationale: str, evidence_keys: list[str],
            max_pct: float | None = None, keywords: list[str] | None = None) -> dict[str, Any]:
    defaults = COMPONENT_DEFAULTS.get(code, {})
    return {
        "component_code": code,
        "component_name": defaults.get("component_name", code),
        "role": defaults.get("role", "additive"),
        "property_code": property_code,
        "delta_pct": delta,
        "direction": "increase",
        "max_pct": max_pct if max_pct is not None else defaults.get("max_pct"),
        "unit_cost_per_kg": defaults.get("unit_cost_per_kg"),
        "rationale": rationale,
        "evidence_asset_key": evidence_keys[0],
        "evidence_asset_keys": evidence_keys,
        "keywords": keywords or [],
    }


def _process(param_codes: list[str], keywords_groups: list[list[str]], delta: float, *, property_code: str,
             rationale: str, evidence_keys: list[str], keywords: list[str]) -> dict[str, Any]:
    return {
        "match": {"param_codes": param_codes, "keyword_groups": keywords_groups},
        "delta": delta,
        "direction": "increase" if delta >= 0 else "decrease",
        "property_code": property_code,
        "rationale": rationale,
        "evidence_asset_key": evidence_keys[0],
        "evidence_asset_keys": evidence_keys,
        "keywords": keywords,
    }


PLAYBOOKS: list[dict[str, Any]] = [
    # ------------------------------------------------------------------ PA66
    {
        "id": "pb-pa66-heat-aging",
        "version": "1.0",
        "polymer_codes": ["PA66"],
        "property_codes": ["heat_aging_retention"],
        "title": "PA66-GF30 热稳定体系优化",
        "mechanism_hypothesis": "长期湿热老化下抗氧剂/热稳定体系不足导致力学保持率下降；补充受阻酚/亚磷酸酯抗氧体系以抑制热氧降解，并保持玻纤与阻燃体系相容。",
        "changes": [
            _change(
                "AO-1", 0.5, property_code="heat_aging_retention",
                rationale="补充受阻酚/亚磷酸酯复合抗氧体系，抑制 85℃/85%RH 长期老化中的热氧降解",
                evidence_keys=HEAT_NOTE_KEYS, max_pct=1.5,
                keywords=["AO-1", "抗氧", "热稳定", "老化", "heat", "stabiliz"],
            ),
        ],
        "process_changes": [
            _process(
                ["drying_time"], [["dry", "time"], ["干燥", "时间"]], 1.0,
                property_code="heat_aging_retention",
                rationale="延长干燥时间以降低 PA66 粒料含水对湿热老化与力学保持率的影响（需按设备与初始含水率复核）",
                evidence_keys=PROCESS_KEYS_PA66, keywords=["干燥", "drying", "含水", "工艺"],
            ),
        ],
        "expected_effects": [
            {"property_code": "heat_aging_retention", "conditions": dict(HEAT_CONDITIONS),
             "expected_status": "met", "delta_numeric": 12.0, "unit": "percentage_points",
             "note": "R2 预期改善，待试配验证"},
        ],
        "side_effects": ["抗氧剂增加可能影响颜色/气味与迁移，需验证色差与迁移", "长期耐热提升需通过 85℃/85%RH 1000h 老化验证"],
        "validation_plan": ["85℃/85%RH 1000h 老化后拉伸/冲击保持率测试", "色差、气味与迁移测试", "按新配方试配并复核质量分数与分散性"],
        "evidence_asset_keys": HEAT_NOTE_KEYS + ["pa66-gf30-tds"],
        "confidence": "medium",
    },
    {
        "id": "pb-pa66-ul94",
        "version": "1.0",
        "polymer_codes": ["PA66"],
        "property_codes": ["ul94"],
        "title": "PA66-GF30 薄壁阻燃体系优化",
        "mechanism_hypothesis": "薄壁 1.5 mm 下现有阻燃体系成炭/气相阻燃不足；提高无卤阻燃剂 FR-P 用量并收紧料筒温度，以在薄壁条件下达到 UL 94 V-0。",
        "changes": [
            _change(
                "FR-P", 3.0, property_code="ul94",
                rationale="提高无卤阻燃剂 FR-P 用量以增强薄壁成炭与气相阻燃，目标 1.5 mm UL 94 V-0",
                evidence_keys=FLAME_NOTE_KEYS, max_pct=16.0,
                keywords=["FR-P", "阻燃", "UL 94", "UL94", "V-0", "flame"],
            ),
        ],
        "process_changes": [
            _process(
                ["barrel_max_temp", "barrel_temp"], [["barrel", "temp"], ["料筒", "温度"]], -5.0,
                property_code="ul94",
                rationale="适当降低料筒温度上限，减少阻燃剂分解与挥发，保证薄壁样条阻燃一致性",
                evidence_keys=PROCESS_KEYS_PA66, keywords=["料筒", "温度", "barrel", "阻燃", "工艺"],
            ),
        ],
        "expected_effects": [
            {"property_code": "ul94", "conditions": {"thickness_mm": 1.5},
             "expected_status": "met", "expected_value": "V-0", "unit": "等级",
             "note": "R2 预期改善（1.5 mm V-0），待试配验证"},
        ],
        "side_effects": ["阻燃剂增加可能降低冲击韧性、提高熔体黏度与成本", "需验证 1.5 mm 薄壁样条的阻燃与力学平衡"],
        "validation_plan": ["1.5 mm 试样 UL 94 垂直燃烧测试（目标 V-0）", "阻燃剂分散性与力学性能复核", "薄壁注塑工艺窗口验证"],
        "evidence_asset_keys": FLAME_NOTE_KEYS + ["pa66-gf30-tds"],
        "confidence": "medium",
    },
    {
        "id": "pb-pa66-toughening",
        "version": "1.0",
        "polymer_codes": ["PA66"],
        "property_codes": ["notched_izod"],
        "title": "PA66-GF30 增韧体系优化",
        "mechanism_hypothesis": "玻纤增强 PA66 缺口冲击偏低的短板来自基体韧性不足；加入增韧剂 TOU-1 以吸收裂纹扩展能量，同时保持刚度与耐热的平衡。",
        "changes": [
            _change(
                "TOU-1", 3.0, property_code="notched_izod",
                rationale="加入增韧剂 TOU-1 提升缺口冲击强度，预期 +1.5 kJ/m²",
                evidence_keys=TOUGH_NOTE_KEYS, max_pct=12.0,
                keywords=["TOU-1", "增韧", "冲击", "tough", "impact"],
            ),
        ],
        "process_changes": [],
        "expected_effects": [
            {"property_code": "notched_izod", "conditions": {"temperature_c": 23},
             "expected_status": "met", "delta_numeric": 1.5, "unit": "kJ/m²",
             "note": "R2 预期改善，待试配验证"},
        ],
        "side_effects": ["增韧可能降低模量与耐热，需验证刚度与 HDT", "可能影响颜色与成本"],
        "validation_plan": ["23℃ 缺口冲击强度（kJ/m²）测试", "弯曲模量/热变形温度复核", "色差与耐热老化联合验证"],
        "evidence_asset_keys": TOUGH_NOTE_KEYS + ["pa66-gf30-tds"],
        "confidence": "medium",
    },
    # ------------------------------------------------------------------ PBT
    {
        "id": "pb-pbt-heat-hydrolysis",
        "version": "1.0",
        "polymer_codes": ["PBT"],
        "property_codes": ["heat_aging_retention", "water_absorption"],
        "title": "PBT 耐水解/热稳定体系优化",
        "mechanism_hypothesis": "PBT 酯键在湿热环境下易水解、端羧基自催化降解；复配抗氧剂 AO-1 并新增耐水解稳定剂 HYD-1 以封闭端基、抑制水解与热氧降解。",
        "changes": [
            _change(
                "AO-1", 0.5, property_code="heat_aging_retention",
                rationale="补充抗氧体系，抑制湿热老化过程中的热氧降解",
                evidence_keys=HYDROLYSIS_NOTE_KEYS + HEAT_NOTE_KEYS, max_pct=1.5,
                keywords=["AO-1", "抗氧", "热稳定", "老化", "heat", "stabiliz"],
            ),
            _change(
                "HYD-1", 0.8, property_code="heat_aging_retention",
                rationale="新增耐水解稳定剂 HYD-1，抑制 PBT 酯键水解与端羧基自催化降解，预期湿热老化保持率 +8%",
                evidence_keys=HYDROLYSIS_NOTE_KEYS + HEAT_NOTE_KEYS, max_pct=2.0,
                keywords=["HYD-1", "耐水解", "水解", "hydrolysis", "稳定"],
            ),
        ],
        "process_changes": [
            _process(
                ["drying_time"], [["dry", "time"], ["干燥", "时间"]], 1.0,
                property_code="heat_aging_retention",
                rationale="PBT 酯键对水分敏感，延长干燥时间以控制含水率（需按设备与初始含水率复核）",
                evidence_keys=PROCESS_KEYS_PBT, keywords=["干燥", "drying", "含水", "工艺"],
            ),
        ],
        "expected_effects": [
            {"property_code": "heat_aging_retention", "conditions": dict(HEAT_CONDITIONS),
             "expected_status": "met", "delta_numeric": 8.0, "unit": "percentage_points",
             "note": "R2 预期改善，待试配验证"},
        ],
        "side_effects": ["耐水解体系可能影响颜色、气味与加工流动性", "需验证长期湿热老化与力学保持率"],
        "validation_plan": ["85℃/85%RH 1000h 老化后拉伸/冲击保持率测试", "色差、气味与熔体流动性复核", "端羧基含量/水解稳定性验证（如适用）"],
        "evidence_asset_keys": HYDROLYSIS_NOTE_KEYS + HEAT_NOTE_KEYS + ["pbt-tds"],
        "confidence": "medium",
    },
    {
        "id": "pb-pbt-toughening",
        "version": "1.0",
        "polymer_codes": ["PBT"],
        "property_codes": ["notched_izod"],
        "title": "PBT 增韧体系优化",
        "mechanism_hypothesis": "PBT 缺口冲击偏低；加入增韧剂 TOU-1 吸收裂纹扩展能量，同时兼顾耐热与加工性。",
        "changes": [
            _change(
                "TOU-1", 2.0, property_code="notched_izod",
                rationale="加入增韧剂 TOU-1 提升缺口冲击强度，预期 +1.5 kJ/m²",
                evidence_keys=TOUGH_NOTE_KEYS, max_pct=12.0,
                keywords=["TOU-1", "增韧", "冲击", "tough", "impact"],
            ),
        ],
        "process_changes": [],
        "expected_effects": [
            {"property_code": "notched_izod", "conditions": {"temperature_c": 23},
             "expected_status": "met", "delta_numeric": 1.5, "unit": "kJ/m²",
             "note": "R2 预期改善，待试配验证"},
        ],
        "side_effects": ["增韧可能降低模量与耐热", "可能影响颜色与成本"],
        "validation_plan": ["23℃ 缺口冲击强度（kJ/m²）测试", "弯曲模量/热变形温度复核"],
        "evidence_asset_keys": TOUGH_NOTE_KEYS + ["pbt-tds"],
        "confidence": "medium",
    },
    # ------------------------------------------------------------------ PC/ABS
    {
        "id": "pb-pcabs-heat-aging",
        "version": "1.0",
        "polymer_codes": ["PC/ABS"],
        "property_codes": ["heat_aging_retention"],
        "title": "PC/ABS 热稳定体系优化",
        "mechanism_hypothesis": "PC 相在长期湿热/热氧环境下易发生水解与黄变，ABS 相丁二烯链段易氧化；补充抗氧体系以提升老化后力学保持率并控制色变。",
        "changes": [
            _change(
                "AO-1", 0.4, property_code="heat_aging_retention",
                rationale="补充抗氧体系，抑制 PC/ABS 两相在长期老化中的热氧降解，预期保持率 +8%",
                evidence_keys=HEAT_NOTE_KEYS, max_pct=1.5,
                keywords=["AO-1", "抗氧", "热稳定", "老化", "heat", "stabiliz"],
            ),
        ],
        "process_changes": [],
        "expected_effects": [
            {"property_code": "heat_aging_retention", "conditions": dict(HEAT_CONDITIONS),
             "expected_status": "met", "delta_numeric": 8.0, "unit": "percentage_points",
             "note": "R2 预期改善，待试配验证"},
        ],
        "side_effects": ["抗氧剂增加可能影响颜色/气味与迁移", "PC 相水解风险需通过干燥与老化验证控制"],
        "validation_plan": ["85℃/85%RH 1000h 老化后拉伸/冲击保持率测试", "色差与黄变指数测试", "熔体流动性与冲击韧性复核"],
        "evidence_asset_keys": HEAT_NOTE_KEYS + ["pc-abs-tds"],
        "confidence": "medium",
    },
    {
        "id": "pb-pcabs-ul94",
        "version": "1.0",
        "polymer_codes": ["PC/ABS"],
        "property_codes": ["ul94"],
        "title": "PC/ABS 薄壁阻燃体系优化",
        "mechanism_hypothesis": "薄壁 1.5 mm 下 PC/ABS 阻燃体系成炭不足；提高无卤阻燃剂 FR-P 用量并适当降低料筒温度，以在薄壁条件下达到 UL 94 V-0。",
        "changes": [
            _change(
                "FR-P", 2.0, property_code="ul94",
                rationale="提高无卤阻燃剂 FR-P 用量以增强薄壁成炭与气相阻燃，目标 1.5 mm UL 94 V-0",
                evidence_keys=FLAME_NOTE_KEYS, max_pct=16.0,
                keywords=["FR-P", "阻燃", "UL 94", "UL94", "V-0", "flame"],
            ),
        ],
        "process_changes": [
            _process(
                ["barrel_max_temp", "barrel_temp"], [["barrel", "temp"], ["料筒", "温度"]], -5.0,
                property_code="ul94",
                rationale="适当降低料筒温度上限，减少阻燃剂分解与 PC 相降解，保证薄壁阻燃一致性",
                evidence_keys=PROCESS_KEYS_PCABS, keywords=["料筒", "温度", "barrel", "阻燃", "工艺"],
            ),
        ],
        "expected_effects": [
            {"property_code": "ul94", "conditions": {"thickness_mm": 1.5},
             "expected_status": "met", "expected_value": "V-0", "unit": "等级",
             "note": "R2 预期改善（1.5 mm V-0），待试配验证"},
        ],
        "side_effects": ["阻燃剂增加可能降低冲击韧性、提高熔体黏度与成本", "PC/ABS 加工窗口变窄，需验证薄壁充填"],
        "validation_plan": ["1.5 mm 试样 UL 94 垂直燃烧测试（目标 V-0）", "冲击韧性与熔体流动性复核", "薄壁注塑工艺窗口验证"],
        "evidence_asset_keys": FLAME_NOTE_KEYS + ["pc-abs-tds"],
        "confidence": "medium",
    },
]


def _norm_polymer(code: str | None) -> str:
    raw = (code or "").upper().strip()
    for ch in (" ", "_", "-", "/", "\\"):
        raw = raw.replace(ch, "")
    return raw


def polymer_matches(product_polymer_code: str | None, playbook: dict[str, Any]) -> bool:
    """PA66 兼容 'PA66-GF30'，PC/ABS 兼容 'PC-ABS' 等写法；不做前缀反向匹配（PC 不等于 PC/ABS）。"""
    product = _norm_polymer(product_polymer_code)
    if not product:
        return False
    for candidate in playbook.get("polymer_codes", []):
        want = _norm_polymer(candidate)
        if not want:
            continue
        if product == want or product.startswith(want):
            return True
    return False


def playbooks_for(polymer_code: str | None, property_code: str | None) -> list[dict[str, Any]]:
    """返回与聚合物及目标属性匹配的 Playbook（按声明顺序）。"""
    if not property_code:
        return []
    out = []
    for pb in PLAYBOOKS:
        if property_code in pb.get("property_codes", []) and polymer_matches(polymer_code, pb):
            out.append(pb)
    return out


def get_playbook(playbook_id: str) -> dict[str, Any] | None:
    for pb in PLAYBOOKS:
        if pb["id"] == playbook_id:
            return pb
    return None


def playbook_summary() -> dict[str, str]:
    return {"version": PLAYBOOK_VERSION, "count": str(len(PLAYBOOKS))}
