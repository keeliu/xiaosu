"""导入行级校验与归一化（纯函数，不访问数据库）。

行级校验只处理字段格式/合规；产品存在性、去重与写入由 ``app.services.imports`` 负责。
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timezone
from typing import Any

from ..matching.properties import (
    PROPERTY_SCHEMA,
    condition_signature,
    convert_unit,
    normalize_condition,
    normalize_unit,
    validate_property_record,
)

DEFAULT_YIELD_TOLERANCE = 0.1


@dataclass
class Issue:
    code: str
    message: str
    column: str = ""


@dataclass
class Prepared:
    data: dict[str, Any] = field(default_factory=dict)
    issues: list[Issue] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.issues


@dataclass
class GroupCheck:
    row_issues: dict[int, Issue] = field(default_factory=dict)
    group_issues: list[Issue] = field(default_factory=list)


# ---------------------------------------------------------------- 基础工具
def cell_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, (date, time)):
        return value.isoformat()
    if isinstance(value, float):
        if math.isnan(value):
            return ""
        if value.is_integer():
            return str(int(value))
        return repr(value)
    return str(value).strip()


def clean_text(row: dict[str, Any], key: str) -> str:
    return cell_text(row.get(key)).strip()


def norm_text(value: Any) -> str:
    return re.sub(r"\s+", " ", cell_text(value)).strip().casefold()


def to_float(raw: Any, column: str, issues: list[Issue], code: str = "NUMERIC_INVALID") -> float | None:
    text = cell_text(raw)
    if text == "":
        return None
    cleaned = text.replace(",", "").replace("，", "")
    try:
        value = float(cleaned)
    except (TypeError, ValueError):
        issues.append(Issue(code, f"{column} 无法解析为数值：{text}", column))
        return None
    if not math.isfinite(value):
        issues.append(Issue(code, f"{column} 不是有限数值：{text}", column))
        return None
    return value


def to_int(raw: Any, column: str, issues: list[Issue], code: str = "NUMERIC_INVALID") -> int | None:
    text = cell_text(raw)
    if text == "":
        return None
    try:
        value = float(text.replace(",", ""))
        if not math.isfinite(value) or not value.is_integer():
            raise ValueError
        return int(value)
    except (TypeError, ValueError):
        issues.append(Issue(code, f"{column} 必须为整数：{text}", column))
        return None


_LIST_SPLIT_RE = re.compile(r"[\n\r;|,，；、]+")


def split_list(raw: Any) -> list[str]:
    """列表字段：支持 JSON 数组或 ; | ,（含中文标点）分隔；去空去重保序。"""
    if raw is None:
        return []
    if isinstance(raw, (list, tuple)):
        items = [cell_text(v) for v in raw]
    else:
        text = cell_text(raw).strip()
        if not text:
            return []
        if text.startswith("["):
            try:
                parsed = json.loads(text)
            except (ValueError, TypeError):
                parsed = None
            if isinstance(parsed, list):
                items = [cell_text(v) for v in parsed]
            else:
                items = _LIST_SPLIT_RE.split(text)
        else:
            items = _LIST_SPLIT_RE.split(text)
    out: list[str] = []
    seen: set[str] = set()
    for item in items:
        value = item.strip()
        key = value.casefold()
        if value and key not in seen:
            seen.add(key)
            out.append(value)
    return out


_SLUG_RE = re.compile(r"[^0-9a-zA-Z\u4e00-\u9fff]+")


def slugify(text: str, max_len: int = 80) -> str:
    slug = _SLUG_RE.sub("-", (text or "").strip()).strip("-").lower()
    return slug[:max_len] or "untitled"


def parse_iso_date(raw: Any) -> tuple[date | None, bool]:
    text = cell_text(raw)
    if text == "":
        return None, True
    s = text.strip().replace("/", "-").replace(".", "-")
    if "T" in s or " " in s:
        s = re.split(r"[T ]", s, maxsplit=1)[0]
    try:
        return date.fromisoformat(s), True
    except ValueError:
        pass
    for pattern in ("%Y%m%d", "%Y年%m月%d日"):
        try:
            return datetime.strptime(text.strip(), pattern).date(), True
        except ValueError:
            continue
    return None, False


def parse_datetime_text(raw: Any) -> tuple[datetime | None, bool]:
    text = cell_text(raw)
    if text == "":
        return None, True
    s = text.strip().replace("/", "-")
    date_part, ok = parse_iso_date(s)
    if ok and date_part is not None and len(s) <= 10:
        return datetime(date_part.year, date_part.month, date_part.day, tzinfo=timezone.utc), True
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None, False
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc), True


def parse_condition_value(raw: Any) -> tuple[dict[str, Any], str | None]:
    """测试条件：JSON 对象或 ``k=v;k2=v2``；键按统一别名归一。"""
    if isinstance(raw, dict):
        return normalize_condition(raw), None
    text = cell_text(raw).strip()
    if text == "":
        return {}, None
    if text.startswith("{"):
        try:
            parsed = json.loads(text)
        except (ValueError, TypeError):
            return {}, "condition_json 不是合法的 JSON"
        if not isinstance(parsed, dict):
            return {}, "condition_json 必须是 JSON 对象"
        return normalize_condition(parsed), None
    cond: dict[str, Any] = {}
    for part in re.split(r"[;|；]", text):
        piece = part.strip()
        if not piece:
            continue
        if "=" not in piece:
            return {}, f"condition_json 格式应为 JSON 对象或 k=v;k2=v2：{piece}"
        key, value = piece.split("=", 1)
        key = key.strip()
        if not key:
            return {}, "condition_json 存在空的条件名"
        cond[key] = value.strip()
    return normalize_condition(cond), None


def condition_object_key(condition: dict[str, Any] | None) -> str:
    """用于工艺窗口比较的条件指纹（保留全部键，排序后序列化）。"""
    return json.dumps(normalize_condition(condition), sort_keys=True, ensure_ascii=False, separators=(",", ":"))


# ---------------------------------------------------------------- 产品
def normalize_product(row: dict[str, Any]) -> Prepared:
    issues: list[Issue] = []
    supplier = clean_text(row, "supplier")
    grade_code = clean_text(row, "grade_code")
    name = clean_text(row, "name")
    polymer_code = clean_text(row, "polymer_code")
    color = clean_text(row, "color")
    out: dict[str, Any] = {
        "supplier": supplier,
        "grade_code": grade_code,
        "name": name,
        "polymer_code": polymer_code,
        "color": color,
        "material_category": clean_text(row, "material_category") or "工程塑料",
        "reinforcement": clean_text(row, "reinforcement"),
        "application_tags": split_list(row.get("application_tags")),
        "process_methods": split_list(row.get("process_methods")),
        "compliance": split_list(row.get("compliance")),
        "shape_tags": split_list(row.get("shape_tags")),
        "cost_min": None,
        "cost_max": None,
    }
    for col in ("supplier", "grade_code", "name", "polymer_code", "color"):
        if not out[col]:
            issues.append(Issue("REQUIRED_FIELD_MISSING", f"必填字段 {col} 不能为空", col))
    for col in ("cost_min", "cost_max"):
        raw_text = clean_text(row, col)
        if not raw_text:
            continue
        value = to_float(row.get(col), col, issues)
        if value is None:
            continue
        if value < 0:
            issues.append(Issue("NUMERIC_INVALID", f"{col} 不能为负数", col))
            continue
        out[col] = round(value, 2)
    if out["cost_min"] is not None and out["cost_max"] is not None and out["cost_min"] > out["cost_max"]:
        issues.append(Issue("COST_RANGE_INVALID", "cost_min 不能大于 cost_max", "cost_min"))
    return Prepared(out, issues)


# ---------------------------------------------------------------- 物性
VALUE_TYPE_ALIASES = {
    "typical": "typical", "typ": "typical", "典型": "typical", "典型值": "typical",
    "guaranteed": "guaranteed", "guarantee": "guaranteed", "保证": "guaranteed", "保证值": "guaranteed",
    "measured": "measured", "measure": "measured", "实测": "measured", "实测值": "measured",
}


def normalize_property(row: dict[str, Any]) -> Prepared:
    issues: list[Issue] = []
    product_code = clean_text(row, "product_code")
    code = clean_text(row, "property_code").lower()
    unit_raw = clean_text(row, "unit")
    standard = clean_text(row, "test_standard")
    value_num = to_float(row.get("value_num"), "value_num", issues)
    value_text = clean_text(row, "value_text") or None
    out: dict[str, Any] = {
        "product_code": product_code,
        "property_code": code,
        "value_num": round(value_num, 4) if value_num is not None else None,
        "value_text": value_text,
        "unit": normalize_unit(unit_raw) if unit_raw else "",
        "test_standard": standard,
        "condition_json": {},
        "value_type": "typical",
        "specimen": clean_text(row, "specimen"),
        "orientation": clean_text(row, "orientation"),
        "valid_until": None,
    }
    flagged: set[str] = set()
    for col, value in (("product_code", product_code), ("property_code", code)):
        if not value:
            issues.append(Issue("REQUIRED_FIELD_MISSING", f"必填字段 {col} 不能为空", col))
            flagged.add(col)
    if not unit_raw:
        issues.append(Issue("REQUIRED_FIELD_MISSING", "必填字段 unit 不能为空", "unit"))
        flagged.add("unit")
    if not standard:
        issues.append(Issue("REQUIRED_FIELD_MISSING", "必填字段 test_standard 不能为空", "test_standard"))
        flagged.add("test_standard")
    if clean_text(row, "value_num") == "" and value_text is None:
        issues.append(Issue("REQUIRED_FIELD_MISSING", "value_num 与 value_text 至少填写一项", "value_num/value_text"))
        flagged.add("value")

    value_type_raw = clean_text(row, "value_type").lower()
    if value_type_raw:
        mapped = VALUE_TYPE_ALIASES.get(value_type_raw)
        if mapped is None:
            issues.append(Issue("VALUE_TYPE_INVALID", f"value_type 仅支持 typical/guaranteed/measured，收到：{value_type_raw}", "value_type"))
            flagged.add("value_type")
        else:
            out["value_type"] = mapped

    valid_until, date_ok = parse_iso_date(row.get("valid_until"))
    if not date_ok:
        issues.append(Issue("DATE_INVALID", f"valid_until 不是合法日期：{clean_text(row, 'valid_until')}", "valid_until"))
        flagged.add("valid_until")
    elif valid_until is not None:
        out["valid_until"] = valid_until.isoformat()

    cond, cond_err = parse_condition_value(row.get("condition_json"))
    if cond_err:
        issues.append(Issue("CONDITION_INVALID", cond_err, "condition_json"))
        flagged.add("condition")
    out["condition_json"] = cond

    meta = PROPERTY_SCHEMA.get(code) if code else None
    if code and meta is None:
        issues.append(Issue("PROPERTY_UNKNOWN", f"未识别的物性编码：{code}", "property_code"))
        flagged.add("property_code")
    elif meta is not None and "condition" not in flagged:
        validation_errors = validate_property_record(
            property_code=code,
            value_num=value_num,
            value_text=value_text,
            unit=out["unit"] or None,
            test_standard=standard,
            condition=cond,
        )
        for err in validation_errors:
            field_name = str(err.get("field", ""))
            reason = str(err.get("reason", "校验失败"))
            if field_name.startswith("condition."):
                issues.append(Issue("CONDITION_MISSING", reason, "condition_json"))
                continue
            if field_name == "property_code":
                if "property_code" in flagged:
                    continue
                issues.append(Issue("PROPERTY_UNKNOWN", reason, "property_code"))
                continue
            if field_name == "unit":
                if "unit" in flagged:
                    continue
                issues.append(Issue("UNIT_INVALID", reason, "unit"))
                continue
            if field_name == "test_standard":
                if "test_standard" in flagged:
                    continue
                issues.append(Issue("TEST_STANDARD_MISSING", reason, "test_standard"))
                continue
            if field_name in ("value", "value_text"):
                col = "value_num" if meta.get("kind") == "numeric" else "value_text"
                if "value" in flagged:
                    continue
                # 数值解析失败已由 NUMERIC_INVALID 记录，避免重复
                if meta.get("kind") == "numeric" and clean_text(row, "value_num") != "" and value_num is None:
                    continue
                if meta.get("kind") == "numeric" and clean_text(row, "value_num") == "" and value_text is None:
                    continue
                issues.append(Issue("VALUE_INVALID", reason, col))
                continue
            issues.append(Issue("VALUE_INVALID", reason, field_name or "value_num"))

    if meta is not None and meta.get("kind") == "numeric" and value_num is not None:
        target_unit = normalize_unit(meta.get("unit"))
        source_unit = out["unit"]
        if target_unit and source_unit and source_unit != target_unit:
            converted, conv_err = convert_unit(value_num, source_unit, target_unit)
            if converted is not None and conv_err is None:
                out["normalization"] = {
                    "source_unit": source_unit,
                    "source_value": round(value_num, 6),
                    "target_unit": target_unit,
                    "target_value": round(float(converted), 4),
                }
                out["value_num"] = round(float(converted), 4)
                out["unit"] = target_unit
    return Prepared(out, issues)


# ---------------------------------------------------------------- 配方
ROLE_ALIASES = {
    "base_polymer": "base_polymer", "base polymer": "base_polymer", "basepolymer": "base_polymer",
    "base": "base_polymer", "基体": "base_polymer", "基体聚合物": "base_polymer", "基体树脂": "base_polymer",
    "主料": "base_polymer", "base_resin": "base_polymer",
    "filler": "filler", "填料": "filler", "增强": "filler", "增强填料": "filler", "reinforcement": "filler",
    "flame_retardant": "flame_retardant", "flame retardant": "flame_retardant", "阻燃剂": "flame_retardant", "阻燃": "flame_retardant",
    "toughener": "toughener", "增韧剂": "toughener", "impact_modifier": "toughener",
    "compatibilizer": "compatibilizer", "相容剂": "compatibilizer", "增容剂": "compatibilizer",
    "antioxidant": "antioxidant", "抗氧剂": "antioxidant", "抗氧化剂": "antioxidant",
    "lubricant": "lubricant", "润滑剂": "lubricant", "脱模剂": "lubricant",
    "stabilizer": "stabilizer", "稳定剂": "stabilizer", "热稳定剂": "stabilizer", "光稳定剂": "stabilizer",
    "coupling_agent": "coupling_agent", "偶联剂": "coupling_agent",
    "other": "other", "其他": "other", "其它": "other",
}

PROHIBITED_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("铅", re.compile(r"铅|(?<![a-z])lead(?![a-z])", re.IGNORECASE)),
    ("镉", re.compile(r"镉|cadmium", re.IGNORECASE)),
    ("汞", re.compile(r"汞|(?<![a-z])mercury(?![a-z])", re.IGNORECASE)),
    ("六价铬", re.compile(r"六价铬|chromium\s*\(?\s*vi\s*\)?|hexavalent\s+chromium", re.IGNORECASE)),
    ("短链氯化石蜡", re.compile(r"短链氯化石蜡|short[-\s]?chain\s+chlorinated\s+paraffin|\bsccp\b", re.IGNORECASE)),
    ("多溴联苯", re.compile(r"多溴联苯|polybrominated\s+biphenyl|\bpbb\b", re.IGNORECASE)),
    ("多溴二苯醚", re.compile(r"多溴二苯醚|polybrominated\s+diphenyl\s+ether|\bpbde\b", re.IGNORECASE)),
    ("石棉", re.compile(r"石棉|asbestos", re.IGNORECASE)),
    ("三丁基锡", re.compile(r"三丁基锡|tributyltin|\btbt\b", re.IGNORECASE)),
    ("邻苯二甲酸酯", re.compile(r"邻苯二甲酸|phthalate|\bdehp\b|\bdbp\b|\bbb[pp]\b|\bdibp\b", re.IGNORECASE)),
]
_NEGATED_SUBSTANCE_RE = re.compile(
    r"无铅|无镉|无汞|不含铅|不含镉|不含汞|lead[-\s]?free|cadmium[-\s]?free|mercury[-\s]?free",
    re.IGNORECASE,
)


def prohibited_substance(text: str | None) -> str | None:
    """命中禁用/限用物质清单时返回物质名；无铅/无镉/无汞等否定表述不误报。"""
    cleaned = _NEGATED_SUBSTANCE_RE.sub("", text or "")
    for token, pattern in PROHIBITED_PATTERNS:
        if pattern.search(cleaned):
            return token
    return None


def normalize_role(raw: str) -> str:
    text = (raw or "").strip()
    if not text:
        return ""
    key = re.sub(r"\s+", " ", text).lower()
    return ROLE_ALIASES.get(key, key.replace(" ", "_"))


def normalize_formula_row(row: dict[str, Any]) -> Prepared:
    issues: list[Issue] = []
    product_code = clean_text(row, "product_code")
    formula_code = clean_text(row, "formula_code")
    version_raw = clean_text(row, "version_no")
    base_code = clean_text(row, "base_polymer_code")
    component_code = clean_text(row, "component_code")
    component_name = clean_text(row, "component_name")
    role_raw = clean_text(row, "role")
    mass_text = clean_text(row, "mass_pct")
    out: dict[str, Any] = {
        "product_code": product_code,
        "formula_code": formula_code,
        "version_no": None,
        "base_polymer_code": base_code,
        "component_code": component_code,
        "component_name": component_name or component_code,
        "role": normalize_role(role_raw),
        "mass_pct": None,
        "unit_cost_per_kg": None,
        "price_currency": clean_text(row, "price_currency").upper() or "CNY",
        "evidence_asset_key": clean_text(row, "evidence_asset_key"),
    }
    for col, value in (
        ("product_code", product_code), ("formula_code", formula_code),
        ("base_polymer_code", base_code), ("component_code", component_code), ("role", role_raw),
    ):
        if not value:
            issues.append(Issue("REQUIRED_FIELD_MISSING", f"必填字段 {col} 不能为空", col))

    if not version_raw:
        issues.append(Issue("REQUIRED_FIELD_MISSING", "必填字段 version_no 不能为空", "version_no"))
        out["version_no"] = ""
    else:
        version = to_int(version_raw, "version_no", issues)
        if version is None:
            out["version_no"] = version_raw
        elif version < 1:
            issues.append(Issue("NUMERIC_INVALID", "version_no 必须为正整数", "version_no"))
            out["version_no"] = version_raw
        else:
            out["version_no"] = version

    if not mass_text:
        issues.append(Issue("REQUIRED_FIELD_MISSING", "必填字段 mass_pct 不能为空", "mass_pct"))
    else:
        mass = to_float(row.get("mass_pct"), "mass_pct", issues)
        if mass is not None:
            out["mass_pct"] = round(mass, 3)
            if mass < 0 or mass > 100:
                issues.append(Issue("MASS_FRACTION_INVALID", f"质量分数 {mass:g} 超出 0–100 范围", "mass_pct"))

    cost = to_float(row.get("unit_cost_per_kg"), "unit_cost_per_kg", issues)
    if cost is not None:
        if cost < 0:
            issues.append(Issue("NUMERIC_INVALID", "unit_cost_per_kg 不能为负数", "unit_cost_per_kg"))
        else:
            out["unit_cost_per_kg"] = round(cost, 2)

    hit = prohibited_substance(f"{component_name} {component_code}")
    if hit:
        issues.append(Issue("PROHIBITED_SUBSTANCE", f"组分命中禁用/限用物质：{hit}", "component_name"))
    return Prepared(out, issues)


def validate_formula_group(rows: list[Prepared], tolerance: float = DEFAULT_YIELD_TOLERANCE) -> GroupCheck:
    row_issues: dict[int, Issue] = {}
    group_issues: list[Issue] = []
    data = [r.data for r in rows]
    if not data:
        return GroupCheck()
    if len({(d.get("product_code") or "") for d in data}) > 1:
        group_issues.append(Issue("FORMULA_GROUP_INCONSISTENT", "同一配方分组内的 product_code 必须一致", "product_code"))
    if len({(d.get("formula_code") or "") for d in data}) > 1:
        group_issues.append(Issue("FORMULA_GROUP_INCONSISTENT", "同一配方分组内的 formula_code 必须一致", "formula_code"))
    if len({str(d.get("version_no")) for d in data}) > 1:
        group_issues.append(Issue("FORMULA_GROUP_INCONSISTENT", "同一配方分组内的 version_no 必须一致", "version_no"))
    if len({(d.get("base_polymer_code") or "").strip().casefold() for d in data}) > 1:
        group_issues.append(Issue("FORMULA_GROUP_INCONSISTENT", "同一配方分组内的 base_polymer_code 必须一致", "base_polymer_code"))

    seen: dict[str, int] = {}
    for idx, d in enumerate(data):
        code = (d.get("component_code") or "").strip().casefold()
        if not code:
            continue
        if code in seen:
            issue = Issue("DUPLICATE_COMPONENT", f"组分编码重复：{d.get('component_code')}", "component_code")
            row_issues[idx] = issue
            group_issues.append(Issue("DUPLICATE_COMPONENT", f"同一配方内组分编码重复：{d.get('component_code')}", "component_code"))
        else:
            seen[code] = idx

    base_code = (data[0].get("base_polymer_code") or "").strip().casefold()
    has_base = any(
        (d.get("role") == "base_polymer") and ((d.get("component_code") or "").strip().casefold() == base_code)
        for d in data
    )
    if base_code and not has_base:
        group_issues.append(Issue(
            "BASE_POLYMER_MISSING",
            f"配方必须包含 role=base_polymer 且 component_code 为 {data[0].get('base_polymer_code')} 的基体组分",
            "role",
        ))

    masses = [d.get("mass_pct") for d in data]
    if any(m is None for m in masses):
        group_issues.append(Issue("MASS_BALANCE_FAILED", "存在缺失或无法解析的质量分数，无法完成质量衡算", "mass_pct"))
    else:
        total = sum(float(m) for m in masses)
        if abs(total - 100.0) > tolerance + 1e-9:
            group_issues.append(Issue(
                "MASS_BALANCE_FAILED",
                f"组分质量分数合计为 {total:.3f}%，应在 100±{tolerance:g}% 范围内",
                "mass_pct",
            ))
    return GroupCheck(row_issues=row_issues, group_issues=group_issues)


# ---------------------------------------------------------------- 工艺窗口
PROCESS_UNITS = {
    "°C", "K", "MPa", "kPa", "bar", "Pa", "s", "min", "h", "rpm", "mm", "cm", "m", "%", "wt.%",
    "g/10min", "kg/h", "m/min", "kN", "N", "J", "kJ", "kW", "L", "mL", "kg", "g", "mm/s", "m/s",
    "°C/min", "°C/s", "µm", "μm", "mol%", "phr",
}
_PROCESS_UNIT_ALIASES = {
    "r/min": "rpm", "rpm": "rpm", "转/分": "rpm", "转每分钟": "rpm",
    "摄氏度": "°C", "度": "°C", "℃": "°C",
    "秒": "s", "分钟": "min", "小时": "h",
    "兆帕": "MPa", "千帕": "kPa", "巴": "bar",
    "毫米": "mm", "厘米": "cm", "米": "m",
    "微米": "µm", "um": "µm",
}


def normalize_process_unit(raw: str) -> str:
    text = (raw or "").strip()
    if not text:
        return ""
    if text in _PROCESS_UNIT_ALIASES:
        return _PROCESS_UNIT_ALIASES[text]
    return normalize_unit(text)


def normalize_process_row(row: dict[str, Any]) -> Prepared:
    issues: list[Issue] = []
    window_code = clean_text(row, "window_code")
    version_raw = clean_text(row, "version_no")
    product_code = clean_text(row, "product_code")
    basis_ref = clean_text(row, "basis_formula_ref")
    stage = clean_text(row, "stage") or "未指定"
    param_code = clean_text(row, "param_code")
    param_name = clean_text(row, "param_name")
    unit_raw = clean_text(row, "unit")
    out: dict[str, Any] = {
        "window_code": window_code,
        "version_no": 1,
        "product_code": product_code,
        "basis_formula_ref": basis_ref,
        "stage": stage,
        "param_code": param_code,
        "param_name": param_name,
        "min_val": None,
        "typ_val": None,
        "max_val": None,
        "unit": normalize_process_unit(unit_raw),
        "condition_json": {},
        "risk_notes": clean_text(row, "risk_notes"),
    }
    for col, value in (("window_code", window_code), ("param_code", param_code), ("param_name", param_name), ("unit", unit_raw)):
        if not value:
            issues.append(Issue("REQUIRED_FIELD_MISSING", f"必填字段 {col} 不能为空", col))

    if version_raw:
        version = to_int(version_raw, "version_no", issues)
        if version is None:
            out["version_no"] = version_raw
        elif version < 1:
            issues.append(Issue("NUMERIC_INVALID", "version_no 必须为正整数", "version_no"))
            out["version_no"] = version_raw
        else:
            out["version_no"] = version

    for col in ("min_val", "typ_val", "max_val"):
        value = to_float(row.get(col), col, issues)
        if value is not None:
            out[col] = round(value, 4)
    if not any(clean_text(row, col) for col in ("min_val", "typ_val", "max_val")):
        issues.append(Issue("REQUIRED_FIELD_MISSING", "min_val、typ_val、max_val 至少填写一项", "min_val/typ_val/max_val"))
    mn, ty, mx = out["min_val"], out["typ_val"], out["max_val"]
    if mn is not None and mx is not None and mn > mx:
        issues.append(Issue("PROCESS_RANGE_INVALID", f"最小值 {mn:g} 不能大于最大值 {mx:g}", "max_val"))
    elif mn is not None and ty is not None and mn > ty:
        issues.append(Issue("PROCESS_RANGE_INVALID", f"最小值 {mn:g} 不能大于典型值 {ty:g}", "min_val"))
    elif ty is not None and mx is not None and ty > mx:
        issues.append(Issue("PROCESS_RANGE_INVALID", f"典型值 {ty:g} 不能大于最大值 {mx:g}", "max_val"))

    if out["unit"] and out["unit"] not in PROCESS_UNITS:
        issues.append(Issue("UNIT_INVALID", f"工艺参数单位不在允许集合中：{unit_raw}（已归一为 {out['unit']}）", "unit"))

    cond, cond_err = parse_condition_value(row.get("condition_json"))
    if cond_err:
        issues.append(Issue("CONDITION_INVALID", cond_err, "condition_json"))
    out["condition_json"] = cond
    return Prepared(out, issues)


def validate_process_group(rows: list[Prepared]) -> GroupCheck:
    row_issues: dict[int, Issue] = {}
    group_issues: list[Issue] = []
    data = [r.data for r in rows]
    if not data:
        return GroupCheck()
    if len({(d.get("product_code") or "") for d in data}) > 1:
        group_issues.append(Issue("PROCESS_GROUP_INCONSISTENT", "同一工艺窗口分组内的 product_code 必须一致", "product_code"))
    if len({(d.get("basis_formula_ref") or "") for d in data}) > 1:
        group_issues.append(Issue("PROCESS_GROUP_INCONSISTENT", "同一工艺窗口分组内的 basis_formula_ref 必须一致", "basis_formula_ref"))
    if len({str(d.get("version_no")) for d in data}) > 1:
        group_issues.append(Issue("PROCESS_GROUP_INCONSISTENT", "同一工艺窗口分组内的 version_no 必须一致", "version_no"))
    seen: dict[tuple[str, str], int] = {}
    for idx, d in enumerate(data):
        code = (d.get("param_code") or "").strip().casefold()
        if not code:
            continue
        key = ((d.get("stage") or "").strip().casefold(), code)
        if key in seen:
            row_issues[idx] = Issue("DUPLICATE_PARAM", f"同一窗口组内参数重复：{d.get('stage')}/{d.get('param_code')}", "param_code")
            group_issues.append(Issue("DUPLICATE_PARAM", f"同一窗口组内参数重复：{d.get('stage')}/{d.get('param_code')}", "param_code"))
        else:
            seen[key] = idx
    return GroupCheck(row_issues=row_issues, group_issues=group_issues)


# ---------------------------------------------------------------- 专利/标准/文献
ALLOWED_ASSET_TYPES: dict[str, tuple[str, ...]] = {
    "patent": ("patent", "standard"),
    "literature": ("literature",),
}
ASSET_TYPE_ALIASES = {
    "patent": "patent", "专利": "patent", "发明专利": "patent", "实用新型": "patent",
    "standard": "standard", "标准": "standard", "技术标准": "standard",
    "literature": "literature", "文献": "literature", "技术文献": "literature", "论文": "literature", "期刊论文": "literature",
}
ASSET_FINGERPRINT_KEYS = (
    "asset_type", "title", "publication_number", "applicant", "jurisdiction", "legal_status",
    "legal_status_observed_at", "source_url", "license", "valid_from", "valid_to", "abstract",
    "authors", "doi", "journal", "year", "content_text",
)


def asset_fingerprint(data: dict[str, Any]) -> str:
    payload: dict[str, Any] = {}
    for key in ASSET_FINGERPRINT_KEYS:
        value = data.get(key)
        if key == "year":
            try:
                payload[key] = int(value) if value not in (None, "") else None
            except (TypeError, ValueError):
                payload[key] = None
        elif key in ("valid_from", "valid_to", "legal_status_observed_at"):
            payload[key] = str(value) if value else None
        else:
            payload[key] = norm_text(value) if value is not None else ""
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def normalize_asset(row: dict[str, Any], kind: str) -> Prepared:
    issues: list[Issue] = []
    kind = "literature" if kind == "literature" else "patent"
    type_raw = clean_text(row, "asset_type")
    asset_type = ASSET_TYPE_ALIASES.get(type_raw.lower(), type_raw.lower()) if type_raw else ""
    allowed = ALLOWED_ASSET_TYPES[kind]
    title = clean_text(row, "title")
    out: dict[str, Any] = {
        "asset_type": asset_type,
        "title": title,
        "publication_number": clean_text(row, "publication_number"),
        "applicant": clean_text(row, "applicant"),
        "jurisdiction": clean_text(row, "jurisdiction"),
        "legal_status": clean_text(row, "legal_status"),
        "legal_status_observed_at": None,
        "source_url": clean_text(row, "source_url"),
        "license": clean_text(row, "license"),
        "valid_from": None,
        "valid_to": None,
        "abstract": clean_text(row, "abstract"),
        "authors": clean_text(row, "authors"),
        "doi": clean_text(row, "doi"),
        "journal": clean_text(row, "journal"),
        "year": None,
        "content_text": "",
        "asset_key": None,
    }
    if not type_raw:
        issues.append(Issue("REQUIRED_FIELD_MISSING", "必填字段 asset_type 不能为空", "asset_type"))
    elif asset_type not in allowed:
        issues.append(Issue(
            "ASSET_TYPE_INVALID",
            f"asset_type 不适用于当前导入类型：{type_raw}（允许：{'/'.join(allowed)}）",
            "asset_type",
        ))
    if not title:
        issues.append(Issue("REQUIRED_FIELD_MISSING", "必填字段 title 不能为空", "title"))

    if kind == "patent":
        for col in ("valid_from", "valid_to"):
            parsed, ok = parse_iso_date(row.get(col))
            if not ok:
                issues.append(Issue("DATE_INVALID", f"{col} 不是合法日期：{clean_text(row, col)}", col))
            elif parsed is not None:
                out[col] = parsed.isoformat()
        observed, ok = parse_datetime_text(row.get("legal_status_observed_at"))
        if not ok:
            issues.append(Issue("DATE_INVALID", f"legal_status_observed_at 不是合法日期时间：{clean_text(row, 'legal_status_observed_at')}", "legal_status_observed_at"))
        elif observed is not None:
            out["legal_status_observed_at"] = observed.isoformat()
    else:
        year_raw = clean_text(row, "year")
        if year_raw:
            try:
                year = int(float(year_raw))
                if not (1500 <= year <= 2999):
                    raise ValueError
                out["year"] = year
            except (TypeError, ValueError):
                issues.append(Issue("YEAR_INVALID", f"year 不是合法年份：{year_raw}", "year"))

    out["content_text"] = out["abstract"] or title
    if asset_type in allowed:
        if asset_type in ("patent", "standard"):
            ident = out["publication_number"] or slugify(title)
        else:
            ident = out["doi"] or out["publication_number"] or slugify(title)
        out["asset_key"] = f"{asset_type}:{ident}"[:160]
        out["fingerprint"] = asset_fingerprint(out)
    return Prepared(out, issues)


# ---------------------------------------------------------------- 预检结构校验
def _distribute(
    result: list[tuple[int, Issue]],
    idxs: list[int],
    prepared: list[Prepared],
    check: GroupCheck,
) -> None:
    per_row: list[list[Issue]] = []
    for idx, item in zip(idxs, prepared):
        lst = list(item.issues)
        if idx in check.row_issues:
            lst.append(check.row_issues[idx])
        per_row.append(lst)
    fallback: Issue | None = check.group_issues[0] if check.group_issues else None
    if fallback is None:
        for lst in per_row:
            if lst:
                fallback = lst[0]
                break
    for idx, lst in zip(idxs, per_row):
        issue = lst[0] if lst else fallback
        if issue is not None:
            result.append((idx, issue))


def _group_indices(rows: list[dict[str, Any]], fields: tuple[str, ...], default: dict[str, str] | None = None) -> list[list[int]]:
    groups: dict[tuple[str, ...], list[int]] = {}
    for idx, row in enumerate(rows):
        key_parts: list[str] = []
        for name in fields:
            value = clean_text(row, name)
            if default and name in default and value == "":
                value = default[name]
            key_parts.append(value)
        groups.setdefault(tuple(key_parts), []).append(idx)
    return list(groups.values())


def structural_issues(kind: str, rows: list[dict[str, Any]], tolerance: float = DEFAULT_YIELD_TOLERANCE) -> list[tuple[int, Issue]]:
    """预检用结构校验（不访问 DB）：返回 [(row_index, Issue)]，每行最多一条。"""
    result: list[tuple[int, Issue]] = []
    if not rows:
        return result
    if kind == "product":
        for idx, row in enumerate(rows):
            prepared = normalize_product(row)
            if prepared.issues:
                result.append((idx, prepared.issues[0]))
    elif kind == "property":
        for idx, row in enumerate(rows):
            prepared = normalize_property(row)
            if prepared.issues:
                result.append((idx, prepared.issues[0]))
    elif kind == "formula":
        prepared_rows = [normalize_formula_row(row) for row in rows]
        for idxs in _group_indices(rows, ("formula_code", "version_no")):
            subset = [prepared_rows[i] for i in idxs]
            check = validate_formula_group(subset, tolerance=tolerance)
            _distribute(result, idxs, subset, check)
    elif kind == "process":
        prepared_rows = [normalize_process_row(row) for row in rows]
        for idxs in _group_indices(rows, ("window_code", "version_no"), default={"version_no": "1"}):
            subset = [prepared_rows[i] for i in idxs]
            check = validate_process_group(subset)
            _distribute(result, idxs, subset, check)
    elif kind in ("patent", "literature"):
        for idx, row in enumerate(rows):
            prepared = normalize_asset(row, kind)
            if prepared.issues:
                result.append((idx, prepared.issues[0]))
    result.sort(key=lambda pair: pair[0])
    return result
