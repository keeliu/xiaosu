"""物性字典、条件与单位规范化（匹配引擎与澄清/校验共享）。"""
from __future__ import annotations

from typing import Any

PROPERTY_SCHEMA: dict[str, dict[str, Any]] = {
    "density": {
        "label": "密度", "unit": "g/cm³", "kind": "numeric",
        "required_conditions": [], "optional_conditions": ["temperature_c"], "direction": "range",
    },
    "mfi": {
        "label": "熔体流动速率", "unit": "g/10min", "kind": "numeric",
        "required_conditions": ["temperature_c", "load_kg"], "optional_conditions": [], "direction": "range",
    },
    "tensile_strength": {
        "label": "拉伸强度", "unit": "MPa", "kind": "numeric",
        "required_conditions": ["temperature_c"], "optional_conditions": ["humidity_pct", "specimen", "orientation"], "direction": ">=",
    },
    "tensile_modulus": {
        "label": "拉伸模量", "unit": "MPa", "kind": "numeric",
        "required_conditions": ["temperature_c"], "optional_conditions": ["humidity_pct", "specimen", "orientation"], "direction": ">=",
    },
    "flexural_modulus": {
        "label": "弯曲模量", "unit": "MPa", "kind": "numeric",
        "required_conditions": ["temperature_c"], "optional_conditions": ["specimen", "orientation"], "direction": ">=",
    },
    "notched_izod": {
        "label": "缺口冲击强度", "unit": "kJ/m²", "kind": "numeric",
        "required_conditions": ["temperature_c"], "optional_conditions": ["specimen", "notch"], "direction": ">=",
    },
    "elongation_at_break": {
        "label": "断裂标称应变", "unit": "%", "kind": "numeric",
        "required_conditions": ["temperature_c"], "optional_conditions": ["specimen", "speed_mm_min"], "direction": ">=",
    },
    "hdt": {
        "label": "热变形温度", "unit": "°C", "kind": "numeric",
        "required_conditions": ["load_mpa"], "optional_conditions": ["method"], "direction": ">=",
    },
    "heat_aging_retention": {
        "label": "热老化后性能保持率", "unit": "%", "kind": "numeric",
        "required_conditions": ["temperature_c", "duration_h", "medium"],
        "optional_conditions": ["humidity_pct", "property_measured"], "direction": ">=",
    },
    "ul94": {
        "label": "UL 94 阻燃等级", "unit": "等级", "kind": "rating",
        "required_conditions": ["thickness_mm"], "optional_conditions": ["color", "test_standard"],
        "ratings": ["HB", "V-2", "V-1", "V-0", "5VB", "5VA"], "direction": "eq",
    },
    "water_absorption": {
        "label": "吸水率", "unit": "%", "kind": "numeric",
        "required_conditions": ["temperature_c", "duration_h"], "optional_conditions": ["humidity_pct"], "direction": "<=",
    },
    "chemical_resistance": {
        "label": "耐化学介质", "unit": "等级/文本", "kind": "text",
        "required_conditions": ["medium"], "optional_conditions": ["concentration_pct", "temperature_c", "duration_h"],
        "direction": "eq",
    },
    "cost": {
        "label": "单件成本", "unit": "CNY/piece", "kind": "numeric",
        "required_conditions": [], "optional_conditions": ["tax_included", "include_mold_amortization", "region"],
        "direction": "<=",
    },
    "compliance": {
        "label": "法规/合规清单", "unit": "标准清单", "kind": "set",
        "required_conditions": [], "optional_conditions": ["market"], "direction": "contains_all",
    },
    "process": {
        "label": "适用工艺", "unit": "工艺枚举", "kind": "set",
        "required_conditions": [], "optional_conditions": [], "direction": "contains",
    },
    "color": {
        "label": "颜色/外观", "unit": "", "kind": "text",
        "required_conditions": [], "optional_conditions": ["light_source", "delta_e"], "direction": "eq",
    },
}

PROPERTY_LABELS = {k: v["label"] for k, v in PROPERTY_SCHEMA.items()}

# 物性表阅读视图的展示分类与顺序（仅展示元数据，不参与录入校验与匹配）。
# 未知物性码统一落入“其他性能”，保证不丢数据。
PROPERTY_CATEGORIES: list[dict[str, Any]] = [
    {"code": "physical", "label": "物理性能", "order": 10},
    {"code": "mechanical", "label": "机械性能", "order": 20},
    {"code": "thermal", "label": "热性能", "order": 30},
    {"code": "flame", "label": "阻燃性能", "order": 40},
    {"code": "other", "label": "其他性能", "order": 90},
]
PROPERTY_CATEGORY_BY_CODE = {item["code"]: item for item in PROPERTY_CATEGORIES}
PROPERTY_CATEGORY_MAP: dict[str, str] = {
    "density": "physical",
    "water_absorption": "physical",
    "mfi": "physical",
    "tensile_strength": "mechanical",
    "tensile_modulus": "mechanical",
    "flexural_modulus": "mechanical",
    "notched_izod": "mechanical",
    "elongation_at_break": "mechanical",
    "hdt": "thermal",
    "heat_aging_retention": "thermal",
    "ul94": "flame",
    "chemical_resistance": "other",
    "cost": "other",
    "compliance": "other",
    "process": "other",
    "color": "other",
}
PROPERTY_DISPLAY_ORDER: dict[str, int] = {
    "density": 10,
    "water_absorption": 20,
    "mfi": 30,
    "tensile_strength": 10,
    "tensile_modulus": 20,
    "flexural_modulus": 30,
    "notched_izod": 40,
    "elongation_at_break": 50,
    "hdt": 10,
    "heat_aging_retention": 20,
    "ul94": 10,
    "chemical_resistance": 10,
    "cost": 20,
    "compliance": 30,
    "process": 40,
    "color": 50,
}


def property_category(code: str | None) -> dict[str, Any]:
    """返回物性码所属展示类别；未知码归入“其他性能”。"""
    key = (code or "").strip()
    return PROPERTY_CATEGORY_BY_CODE[PROPERTY_CATEGORY_MAP.get(key, "other")]


def property_display_order(code: str | None) -> int:
    return PROPERTY_DISPLAY_ORDER.get((code or "").strip(), 999)


# 条件别名归一（外部导入/TDS/自由文本解析共用）
CONDITION_ALIASES = {
    "temperature": "temperature_c", "temp": "temperature_c", "temperature_c": "temperature_c", "温度": "temperature_c",
    "humidity": "humidity_pct", "rh": "humidity_pct", "humidity_pct": "humidity_pct", "湿度": "humidity_pct",
    "duration": "duration_h", "time": "duration_h", "hours": "duration_h", "duration_h": "duration_h", "时长": "duration_h",
    "medium": "medium", "环境": "medium", "介质": "medium",
    "thickness": "thickness_mm", "thickness_mm": "thickness_mm", "厚度": "thickness_mm",
    "load": "load_kg", "load_kg": "load_kg", "载荷": "load_kg",
    "load_mpa": "load_mpa", "stress": "load_mpa", "应力": "load_mpa",
    "specimen": "specimen", "试样": "specimen", "orientation": "orientation", "方向": "orientation",
    "property_measured": "property_measured", "notch": "notch", "method": "method", "speed_mm_min": "speed_mm_min",
    "color": "color", "颜色": "color", "test_standard": "test_standard", "standard": "test_standard",
    "temperature_c_aging": "temperature_c", "aging_temperature_c": "temperature_c", "aging_time_h": "duration_h",
    "concentration_pct": "concentration_pct", "concentration": "concentration_pct",
    "tax_included": "tax_included", "include_mold_amortization": "include_mold_amortization", "region": "region",
    "market": "market", "light_source": "light_source", "delta_e": "delta_e",
}

UNIT_ALIASES = {
    "g/cm3": "g/cm³", "g/cm^3": "g/cm³", "g·cm-3": "g/cm³",
    "g/10min": "g/10min", "g/10 min": "g/10min",
    "mpa": "MPa", "MPa": "MPa", "gpa": "GPa", "GPa": "GPa",
    "kj/m2": "kJ/m²", "kJ/m2": "kJ/m²", "kJ/m²": "kJ/m²", "j/m": "J/m", "J/m": "J/m",
    "°c": "°C", "℃": "°C", "degc": "°C", "°C": "°C", "k": "K",
    "%": "%", "pct": "%", "wt%": "wt.%", "wt.%": "wt.%", "wt%": "wt.%",
    "mm": "mm", "cm": "cm", "h": "h", "hr": "h", "min": "min",
    "cny/piece": "CNY/piece", "元/件": "CNY/piece", "元": "CNY",
    "": "",
}

# 同量纲换算到基准单位
_UNIT_FACTORS = {
    "length": {"mm": 1.0, "cm": 10.0, "m": 1000.0},
    "time": {"min": 1.0, "h": 60.0},
    "stress": {"MPa": 1.0, "GPa": 1000.0},
    "impact": {"kJ/m²": 1.0, "J/m": 0.001},  # 仅示意同量纲换算；J/m 与 kJ/m² 实际有宽度依赖，跨用需谨慎
    "temperature": {"°C": 1.0, "K": 1.0},  # 温度差/绝对温度须由业务规则处理，不在此静默平移
}


def canonical_property(code: str | None) -> str:
    return (code or "").strip()


def property_meta(code: str) -> dict[str, Any]:
    return PROPERTY_SCHEMA.get(code, {"label": code or "未知属性", "unit": "", "kind": "text", "required_conditions": []})


def normalize_unit(unit: str | None) -> str:
    raw = (unit or "").strip()
    return UNIT_ALIASES.get(raw, UNIT_ALIASES.get(raw.lower(), raw))


def normalize_condition(condition: dict[str, Any] | None) -> dict[str, Any]:
    """归一条件键/常见数值字符串；不臆造缺失值。"""
    out: dict[str, Any] = {}
    for key, value in (condition or {}).items():
        canon = CONDITION_ALIASES.get(str(key), str(key))
        if value is None:
            continue
        if isinstance(value, str):
            low = value.strip().lower()
            if low in {"", "unknown", "n/a", "na", "未提供", "待确认"}:
                out[canon] = None
                continue
            if canon in {"medium", "property_measured", "specimen", "orientation", "notch", "method", "color", "test_standard", "market", "region", "light_source"}:
                out[canon] = value.strip()
                continue
            # 支持 "85°C"、"1000h"、"1.5mm" 这类单值字符串
            import re
            m = re.match(r"^\s*(-?\d+(?:\.\d+)?)", value)
            if m:
                out[canon] = float(m.group(1))
                continue
        if isinstance(value, (int, float)):
            out[canon] = float(value)
        elif isinstance(value, bool):
            out[canon] = value
        else:
            out[canon] = value
    return out


def condition_signature(condition: dict[str, Any] | None, property_code: str | None = None) -> str:
    """生成稳定可比较的条件签名；仅包含与属性相关的条件键。"""
    meta = property_meta(property_code or "")
    allowed = set(meta.get("required_conditions", [])) | set(meta.get("optional_conditions", []))
    cond = normalize_condition(condition)
    if allowed:
        cond = {k: v for k, v in cond.items() if k in allowed or k in {"test_standard", "color"}}
    items = []
    for key in sorted(cond):
        val = cond[key]
        if isinstance(val, float) and val.is_integer():
            val = int(val)
        items.append(f"{key}={val}")
    return ";".join(items)


def convert_unit(value: float, from_unit: str | None, to_unit: str | None) -> tuple[float | None, str | None]:
    """同量纲换算；无法换算返回 (None, 原因)。"""
    src = normalize_unit(from_unit)
    dst = normalize_unit(to_unit)
    if src == dst:
        return float(value), None
    for dim, factors in _UNIT_FACTORS.items():
        if src in factors and dst in factors:
            if dim == "temperature":
                return None, "温度条件需按绝对温度/温差规则处理，不能静默换算"
            return float(value) * factors[src] / factors[dst], None
    return None, f"单位不可比：{src or '（空）'} → {dst or '（空）'}"


def validate_property_record(*, property_code: str, value_num: float | None, value_text: str | None,
                             unit: str | None, test_standard: str | None, condition: dict[str, Any] | None) -> list[dict[str, str]]:
    """返回字段级错误列表；空列表表示通过。用于澄清 field-validate 与主数据校验。"""
    errors: list[dict[str, str]] = []
    code = canonical_property(property_code)
    meta = PROPERTY_SCHEMA.get(code)
    if meta is None:
        errors.append({"field": "property_code", "reason": f"未识别的属性：{code or '（空）'}"})
        return errors
    kind = meta.get("kind", "text")
    if kind == "numeric" and value_num is None:
        errors.append({"field": "value", "reason": "数值型物性必须提供数值"})
    if kind == "numeric":
        if not (unit or "").strip():
            errors.append({"field": "unit", "reason": "数值型物性必须带单位"})
        elif normalize_unit(unit) != meta.get("unit") and not _is_convertible(normalize_unit(unit), meta.get("unit")):
            errors.append({"field": "unit", "reason": f"单位不匹配：{meta.get('label')} 期望 {meta.get('unit')}，收到 {unit}"})
    if kind == "rating":
        if not (value_text or "").strip():
            errors.append({"field": "value_text", "reason": "等级型物性必须提供等级文本"})
        elif meta.get("ratings") and value_text.strip() not in meta["ratings"]:
            errors.append({"field": "value_text", "reason": f"等级不在受控集合：{meta['ratings']}"})
    if kind == "set" and not (value_text or value_num is not None):
        errors.append({"field": "value", "reason": "集合型物性必须提供值"})
    cond = normalize_condition(condition)
    for required in meta.get("required_conditions", []):
        if cond.get(required) in (None, ""):
            errors.append({"field": f"condition.{required}", "reason": f"缺少必需测试条件 {required}（{meta.get('label')}）"})
    if not (test_standard or "").strip() and kind in {"numeric", "rating"}:
        errors.append({"field": "test_standard", "reason": "缺少测试方法标准"})
    if kind == "numeric" and value_num is not None:
        if code in {"heat_aging_retention", "elongation_at_break", "water_absorption"} and not (0 <= value_num <= 100):
            errors.append({"field": "value", "reason": "百分比数值应在 0–100 之间"})
        if value_num < 0:
            errors.append({"field": "value", "reason": "物性数值不能为负"})
    return errors


def _is_convertible(src: str, dst: str) -> bool:
    for factors in _UNIT_FACTORS.values():
        if src in factors and dst in factors and src != "K" and dst != "K":
            return True
    return False
