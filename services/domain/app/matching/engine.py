"""R1/R2/R3 产品匹配与同基体优化引擎（确定性、可复现、不落库）。

路由顺序：产品库 R1 → 同基体 R2 → 经授权 R3；任何一步都不得跳过产品库。
本模块只读取数据库并生成候选规格（配方/工艺/证据请求/成本），方案持久化由
`app.services.schemes` 完成。
"""
from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..constants import ASSET_TYPE_LABELS
from ..models import FormulaVersion, ProcessWindow, Product, PropertyValue
from . import cost as cost_mod
from . import evidence as ev
from . import optimizer
from . import playbooks as pb_mod
from .properties import (
    PROPERTY_LABELS,
    PROPERTY_SCHEMA,
    convert_unit,
    normalize_condition,
    normalize_unit,
    property_meta,
)

ENGINE_VERSION = "1.0"
DEFAULT_WEIGHTS = {"hard": 3.0, "target": 2.0, "preference": 1.0}
COVERAGE = {"met": 1.0, "not_met": 0.15, "not_comparable": 0.35, "unknown": 0.25, "assumed": 0.5}
STATUS_LABELS = {
    "met": "满足", "not_met": "未满足", "not_comparable": "不可比", "unknown": "未知",
    "assumed": "假设（不计作满足）", "not_applicable": "不适用",
}
GATE_PROPERTIES = {"compliance", "process"}
R1_MAX_CANDIDATES = 5
R3_MAX_CANDIDATES = 3

_EXTRA_KEYWORDS: dict[str, list[str]] = {
    "heat_aging_retention": ["保持率", "热老化", "老化", "heat aging", "retention"],
    "ul94": ["UL 94", "UL94", "阻燃", "flame", "V-0"],
    "notched_izod": ["缺口冲击", "冲击强度", "notched izod", "impact"],
    "compliance": ["RoHS", "REACH", "合规", "compliance"],
    "process": ["注塑", "injection", "工艺"],
    "cost": ["成本", "价格", "CNY", "cost"],
    "color": ["颜色", "浅灰", "color"],
    "tensile_strength": ["拉伸强度", "tensile strength"],
    "tensile_modulus": ["拉伸模量", "tensile modulus"],
    "flexural_modulus": ["弯曲模量", "flexural modulus"],
    "elongation_at_break": ["断裂标称应变", "elongation"],
    "hdt": ["热变形温度", "HDT"],
    "water_absorption": ["吸水率", "water absorption"],
    "mfi": ["熔体流动速率", "MFR", "MFI"],
    "density": ["密度", "density"],
    "chemical_resistance": ["耐化学", "chemical resistance"],
}

_METHOD_RE = re.compile(
    r"(ISO|IEC|ASTM|GB/T|GB|UL|EN|DIN|JIS|HG/T|SH/T)\s*[-]?\s*([0-9]+(?:[.\-][0-9]+)*)", re.I
)


@dataclass
class EngineResult:
    route_code: str
    route_reason: str
    needs_authorization: bool
    no_go: bool
    candidates: list[dict[str, Any]] = field(default_factory=list)
    evaluated_products: int = 0
    generated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    route_notes: list[str] = field(default_factory=list)
    engine_version: str = ENGINE_VERSION
    playbook_version: str = pb_mod.PLAYBOOK_VERSION
    preferred_product_id: str | None = None

    @property
    def candidates_count(self) -> int:
        return len(self.candidates)


# --------------------------------------------------------------------------- helpers
def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _num(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    if out != out or out in (float("inf"), float("-inf")):
        return None
    return out


def _norm_text(value: Any) -> str:
    text = unicodedata.normalize("NFKC", str(value or "")).strip().casefold()
    return re.sub(r"\s+", " ", text)


def _norm_rating(value: Any) -> str:
    text = _norm_text(value).upper()
    return re.sub(r"[\s\-_]+", "", text)


def _norm_color(value: Any) -> str:
    text = _norm_text(value)
    return text[:-1] if text.endswith("色") else text


def _rget(record: Any, key: str, default: Any = None) -> Any:
    if record is None:
        return default
    if isinstance(record, dict):
        return record.get(key, default)
    return getattr(record, key, default)


def _priority(c: dict[str, Any]) -> str:
    p = str(c.get("priority") or "target").strip().lower()
    return p if p in DEFAULT_WEIGHTS else "target"


def _weight(c: dict[str, Any]) -> float:
    w = _num(c.get("weight"))
    if w is not None and w > 0:
        return w
    return DEFAULT_WEIGHTS.get(_priority(c), 2.0)


def _is_gate(c: dict[str, Any]) -> bool:
    return bool(c.get("is_gate")) or str(c.get("property_code") or "") in GATE_PROPERTIES


def _label(c: dict[str, Any]) -> str:
    code = str(c.get("property_code") or "")
    return str(c.get("dimension") or PROPERTY_LABELS.get(code) or property_meta(code).get("label") or code)


def _is_blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and value.strip() in ("", "unknown", "n/a", "na", "未提供", "待确认"))


def _condition_equal(a: Any, b: Any) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return bool(a) == bool(b)
    na, nb = _num(a), _num(b)
    if na is not None and nb is not None:
        return abs(na - nb) <= 1e-6
    return _norm_text(a) == _norm_text(b)


def _conditions_subset(effect_conditions: dict[str, Any] | None, constraint_conditions: dict[str, Any] | None) -> bool:
    """Playbook 预期效果的条件必须被需求约束条件覆盖（条件不一致不套用预期）。"""
    eff = normalize_condition(effect_conditions or {})
    own = normalize_condition(constraint_conditions or {})
    if not eff:
        return True
    for key, value in eff.items():
        if key not in own or own.get(key) in (None, ""):
            return False
        if not _condition_equal(own[key], value):
            return False
    return True


def _method_tokens(text: Any) -> set[str]:
    tokens = set()
    for match in _METHOD_RE.finditer(str(text or "")):
        prefix = match.group(1).upper()
        number = match.group(2).replace("-", ".")
        tokens.add(prefix + number)
    return tokens


def _methods_compatible(required: Any, actual: Any) -> tuple[bool, str]:
    req_text = str(required or "").strip()
    act_text = str(actual or "").strip()
    if not req_text:
        return True, ""
    if not act_text:
        return False, "候选缺少测试方法标准，无法核对方法一致性"
    req_tokens = _method_tokens(req_text)
    act_tokens = _method_tokens(act_text)
    if not req_tokens or not act_tokens:
        # 无标准编号可抽取时退化为文本包含判断，避免无谓误判
        req_n, act_n = _norm_text(req_text), _norm_text(act_text)
        if req_n in act_n or act_n in req_n:
            return True, ""
        return False, f"测试方法不一致：需求“{req_text}” vs 候选“{act_text}”"
    for r in req_tokens:
        for a in act_tokens:
            if r == a or r.startswith(a) or a.startswith(r):
                return True, ""
    return False, f"测试方法不一致：需求 {sorted(req_tokens)} vs 候选 {sorted(act_tokens)}"


def _comparison_keys(code: str, constraint_condition: dict[str, Any] | None) -> list[str]:
    meta = property_meta(code)
    if code in ("cost", "compliance", "process", "color"):
        return []
    cond = normalize_condition(constraint_condition or {})
    required = list(meta.get("required_conditions", []))
    if code == "ul94":
        # UL94 关键口径为厚度；颜色由 color 约束单独表达，不作为等级可比性的阻断项
        return required
    optional = [k for k in meta.get("optional_conditions", []) if k in cond]
    return required + optional


def _base_info(c: dict[str, Any], code: str) -> tuple[str, str, str]:
    meta = property_meta(code)
    priority = _priority(c)
    gate = _is_gate(c)
    op = str(c.get("operator") or meta.get("direction") or "eq").strip()
    unit = str(c.get("unit") or meta.get("unit") or "").strip()
    return priority, gate, op


def _eval_result(status: str, *, reason: str, gap: str | None = None, condition_diff: str = "",
                 product_value: Any = None, product_unit: str = "", numeric_value: float | None = None,
                 value_type: str = "", note: str = "") -> dict[str, Any]:
    return {
        "status": status,
        "reason": reason,
        "gap": gap,
        "condition_diff": condition_diff,
        "product_value": product_value,
        "product_unit": product_unit,
        "numeric_value": numeric_value,
        "value_type": value_type,
        "note": note,
        "comparable": status in ("met", "not_met"),
        "coverage": COVERAGE.get(status, 0.25),
    }


def _format_value(value: Any) -> Any:
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def _parse_list_value(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, (list, tuple, set)):
        return [str(v).strip() for v in value if str(v).strip()]
    if isinstance(value, str):
        raw = value.strip()
        if not raw:
            return []
        if raw.startswith("["):
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, list):
                    return [str(v).strip() for v in parsed if str(v).strip()]
            except Exception:
                pass
        parts = re.split(r"[,，、;；|/\n]+", raw)
        return [p.strip() for p in parts if p.strip()]
    return [str(value).strip()]


def _covers(target: str, item: str) -> bool:
    t, i = _norm_text(target), _norm_text(item)
    if not t or not i:
        return False
    return i == t or t in i


# --------------------------------------------------------------------------- constraint evaluation
def evaluate_constraint(property_value: Any, constraint: dict[str, Any]) -> dict[str, Any]:
    """对单条约束评估候选物性记录。

    返回 status ∈ met/not_met/not_comparable/unknown/assumed 及原因、条件差异、缺口说明、覆盖率。
    未知/不可比/假设均不计作满足；hard 约束只有 met 才能进入 R1。
    """
    c = constraint or {}
    code = str(c.get("property_code") or "").strip()
    meta = PROPERTY_SCHEMA.get(code)
    priority, gate, operator = _base_info(c, code)
    label = _label(c)
    cstatus = str(c.get("status") or "confirmed").strip().lower()
    target = c.get("value")
    target_unit = str(c.get("unit") or (meta or {}).get("unit") or "").strip()

    if cstatus == "unknown":
        return _eval_result("unknown", reason="约束状态为 unknown（未确认），不计作满足",
                            gap=f"{label}：约束尚未确认（unknown），需补充澄清")
    if cstatus not in ("confirmed", ""):
        return _eval_result("assumed", reason="约束为 assumed 假设值，不计作满足（必须带验证方法）",
                            gap=f"{label}：约束为待验证假设，不能作为满足依据")
    if meta is None:
        return _eval_result("not_comparable", reason=f"未识别的属性定义：{code or '（空）'}，无法校验可比性",
                            gap=f"{label}：属性未纳入受控字典，无法比较")
    kind = meta.get("kind", "text")

    if property_value is None:
        return _eval_result("unknown", reason="缺少已发布物性记录", gap=f"{label}：缺少已发布物性数据（待补测/补充 TDS）")
    p_status = str(_rget(property_value, "status", "published") or "published")
    if p_status != "published":
        return _eval_result("unknown", reason=f"候选物性记录状态为 {p_status}，未发布不参与比较",
                            gap=f"{label}：候选物性数据未发布")

    value_num = _num(_rget(property_value, "value_num"))
    value_text = _rget(property_value, "value_text")
    value_list = _rget(property_value, "value_list")
    rec_unit = str(_rget(property_value, "unit", "") or "").strip()
    rec_standard = str(_rget(property_value, "test_standard", "") or "").strip()
    rec_type = str(_rget(property_value, "value_type", "") or "").strip()
    rec_condition = normalize_condition(_rget(property_value, "condition", None) or _rget(property_value, "condition_json", None) or {})
    rec_specimen = str(_rget(property_value, "specimen", "") or "").strip()
    rec_orientation = str(_rget(property_value, "orientation", "") or "").strip()
    if rec_specimen and "specimen" not in rec_condition:
        rec_condition["specimen"] = rec_specimen
    if rec_orientation and "orientation" not in rec_condition:
        rec_condition["orientation"] = rec_orientation

    # ---- 值类型口径
    req_value_type = str(c.get("value_type") or "").strip().lower()
    if req_value_type and rec_type and req_value_type != rec_type.lower():
        return _eval_result("not_comparable", value_type=rec_type,
                            reason=f"值类型口径不一致：需求要求 {req_value_type}，候选为 {rec_type}（典型值与保证值不可静默等同）",
                            gap=f"{label}：值类型口径不一致，需补充同口径（{req_value_type}）数据")

    # ---- 条件/方法/厚度可比性（cost 等无测试条件属性跳过）
    compare_keys = _comparison_keys(code, c.get("condition") if isinstance(c.get("condition"), dict) else {})
    diffs: list[str] = []
    constraint_cond = normalize_condition(c.get("condition") if isinstance(c.get("condition"), dict) else {})
    if compare_keys:
        for key in compare_keys:
            req_val = constraint_cond.get(key)
            rec_val = rec_condition.get(key)
            if _is_blank(req_val):
                if key in meta.get("required_conditions", []):
                    diffs.append(f"{key}：需求约束缺少必需条件")
                continue
            if _is_blank(rec_val):
                diffs.append(f"{key}：候选缺少该条件（需求 {req_val}）")
                continue
            if not _condition_equal(req_val, rec_val):
                diffs.append(f"{key}：需求 {req_val} ≠ 候选 {rec_val}")
        if diffs:
            diff_text = "；".join(diffs)
            return _eval_result("not_comparable", condition_diff=diff_text, value_type=rec_type,
                                reason=f"测试条件/厚度不一致，不可直接比较：{diff_text}",
                                gap=f"{label}：条件不一致（{diff_text}），需补测或补充适配证据，不得直接判为满足")
        if kind in ("numeric", "rating"):
            ok, why = _methods_compatible(c.get("test_standard"), rec_standard)
            if not ok:
                return _eval_result("not_comparable", value_type=rec_type, reason=why,
                                    gap=f"{label}：{why}，需补充同方法数据")

    # ---- 数值型
    if kind == "numeric":
        target_num = _num(target)
        target_range = _numeric_target_range(c) if operator in ("range", "between") else None
        if target_range is not None:
            target_num = 0.0  # 区间比较不使用单点目标；占位避免后续 None 判断
        if target_num is None and code != "cost":
            return _eval_result("unknown", value_type=rec_type, reason="约束缺少可解析的数值目标",
                                gap=f"{label}：需求目标值缺失或不可解析")
        if value_num is None and value_text is not None:
            try:
                value_num = float(str(value_text).strip())
            except (TypeError, ValueError):
                value_num = None
        if value_num is None and code == "cost":
            # R1 产品目录成本区间：可能只有 cost_min/cost_max 而无 value_num
            _cmin = _num(_rget(property_value, "cost_min"))
            _cmax = _num(_rget(property_value, "cost_max"))
            value_num = _cmin if _cmin is not None else _cmax
        if value_num is None:
            return _eval_result("unknown", value_type=rec_type, reason="候选缺少数值",
                                gap=f"{label}：候选物性无数值（待补测）")
        if code == "cost":
            cost_min = _num(_rget(property_value, "cost_min"))
            cost_max = _num(_rget(property_value, "cost_max"))
            if target_num is None:
                try:
                    target_num = float(str(target).strip())
                except (TypeError, ValueError):
                    return _eval_result("unknown", value_type=rec_type, reason="约束缺少可解析的成本目标",
                                        gap=f"{label}：成本目标缺失或不可解析")
            if target_unit and rec_unit:
                conv_unit, unit_err = convert_unit(1.0, rec_unit, target_unit)
                if conv_unit is None:
                    return _eval_result("not_comparable", reason=unit_err or "成本单位不可比",
                                        gap=f"{label}：成本单位不可比（{rec_unit} → {target_unit}）")
            display_unit = target_unit or rec_unit
            if cost_min is not None and cost_max is not None and abs(cost_max - cost_min) > 1e-9:
                lo, hi = min(cost_min, cost_max), max(cost_min, cost_max)
                if operator in ("<=", "<", "le", "lte"):
                    if hi <= target_num + 1e-9:
                        return _eval_result("met", product_value=f"{round(lo, 2)}–{round(hi, 2)}",
                                            product_unit=display_unit, value_type=rec_type,
                                            reason="成本区间上界不超过目标")
                    if lo > target_num + 1e-9:
                        return _eval_result("not_met", product_value=f"{round(lo, 2)}–{round(hi, 2)}",
                                            product_unit=display_unit, value_type=rec_type,
                                            reason="成本区间下界高于目标",
                                            gap=f"{label}：成本区间 {round(lo, 2)}–{round(hi, 2)} {display_unit} 高于目标 {target_num}")
                    return _eval_result("not_comparable", product_value=f"{round(lo, 2)}–{round(hi, 2)}",
                                        product_unit=display_unit, value_type=rec_type,
                                        reason="成本区间跨越目标值，无法判定（以中值估算并披露区间）",
                                        gap=f"{label}：成本区间 {round(lo, 2)}–{round(hi, 2)} {display_unit} 跨越目标 {target_num}，待报价确认")
                mid_lo, mid_hi = (lo + hi) / 2.0, (lo + hi) / 2.0
                value_num_use = mid_lo
                display_num = round(value_num_use, 2)
                target_num = target_num
                ok = _compare_numeric(value_num_use, operator, target_num)
                if ok:
                    return _eval_result("met", product_value=f"{round(lo, 2)}–{round(hi, 2)}",
                                        product_unit=display_unit, value_type=rec_type, numeric_value=value_num_use,
                                        reason="成本区间中值满足目标")
                return _eval_result("not_met", product_value=f"{round(lo, 2)}–{round(hi, 2)}",
                                    product_unit=display_unit, value_type=rec_type, numeric_value=value_num_use,
                                    reason="成本区间中值高于目标",
                                    gap=f"{label}：成本中值 {display_num} {display_unit} 高于目标 {target_num}")
        value_num_use = round(value_num, 4)
        display_unit = target_unit or rec_unit
        if target_unit and rec_unit:
            converted, unit_err = convert_unit(value_num, rec_unit, target_unit)
            if converted is None:
                return _eval_result("not_comparable", value_type=rec_type, reason=unit_err or "单位不可比",
                                    gap=f"{label}：{unit_err or '单位不可比'}；仅同量纲可换算")
            value_num_use = converted
        elif target_unit and not rec_unit:
            return _eval_result("not_comparable", value_type=rec_type, reason="候选缺少单位，无法比较",
                                gap=f"{label}：候选缺少单位，无法比较")
        if target_range is not None:
            lo_t, hi_t = target_range
            ok = (lo_t - 1e-9) <= value_num_use <= (hi_t + 1e-9)
            target_display = f"{lo_t}–{hi_t} {target_unit or rec_unit}".strip()
        else:
            ok = _compare_numeric(value_num_use, operator, target_num)
            target_display = f"{operator} {_format_value(target_num)} {target_unit or rec_unit}".strip()
        shown_unit = target_unit or rec_unit
        display = f"{_format_value(round(value_num_use, 4))} {shown_unit}".strip()
        note = "候选为典型值（typical），非保证值；用于选型比较" if rec_type.lower() == "typical" else ""
        if ok:
            return _eval_result("met", product_value=display, product_unit=shown_unit, numeric_value=value_num_use,
                                value_type=rec_type, note=note,
                                reason=f"满足：候选 {display}，需求 {target_display}")
        return _eval_result("not_met", product_value=display, product_unit=shown_unit, numeric_value=value_num_use,
                            value_type=rec_type, note=note,
                            reason=f"未满足：候选 {display}，需求 {target_display}",
                            gap=f"{label} 未达目标：候选 {display}，需求 {target_display}")

    # ---- 等级型（UL 94 等）
    if kind == "rating":
        if _is_blank(value_text):
            return _eval_result("unknown", value_type=rec_type, reason="候选缺少等级值", gap=f"{label}：候选缺少等级数据")
        ratings = [str(r) for r in meta.get("ratings", [])]
        norm_ratings = {_norm_rating(r): i for i, r in enumerate(ratings)}
        rec_norm = _norm_rating(value_text)
        tgt_norm = _norm_rating(target)
        if rec_norm not in norm_ratings:
            return _eval_result("not_comparable", product_value=str(value_text), value_type=rec_type,
                                reason=f"候选等级“{value_text}”不在受控集合 {ratings}",
                                gap=f"{label}：候选等级不在受控集合，需补充受控等级数据")
        if tgt_norm not in norm_ratings:
            return _eval_result("unknown", product_value=str(value_text), value_type=rec_type,
                                reason=f"需求目标等级“{target}”不在受控集合 {ratings}",
                                gap=f"{label}：需求目标等级不受控，需澄清")
        rec_idx, tgt_idx = norm_ratings[rec_norm], norm_ratings[tgt_norm]
        if operator in ("eq", "==", "="):
            ok = rec_norm == tgt_norm
        elif operator in (">=", "gte", "ge"):
            ok = rec_idx >= tgt_idx
        elif operator in ("<=", "lte", "le"):
            ok = rec_idx <= tgt_idx
        elif operator in (">", "gt"):
            ok = rec_idx > tgt_idx
        elif operator in ("<", "lt"):
            ok = rec_idx < tgt_idx
        else:
            return _eval_result("not_comparable", product_value=str(value_text), value_type=rec_type,
                                reason=f"不支持的等级比较运算符：{operator}",
                                gap=f"{label}：不支持的比较运算符 {operator}")
        display = str(value_text)
        if ok:
            return _eval_result("met", product_value=display, product_unit="", value_type=rec_type,
                                reason=f"满足：候选 {display}，需求 {operator} {target}")
        return _eval_result("not_met", product_value=display, product_unit="", value_type=rec_type,
                            reason=f"未满足：候选 {display}，需求 {operator} {target}",
                            gap=f"{label} 未达目标：候选 {display}，需求 {target}")

    # ---- 集合型（compliance / process）
    if kind == "set":
        items = _parse_list_value(value_list) if value_list is not None else _parse_list_value(value_text)
        if not items:
            return _eval_result("unknown", value_type=rec_type,
                                reason="候选未提供该清单/工艺数据", gap=f"{label}：候选未提供{meta.get('label')}数据（待补充）")
        targets = _parse_list_value(target)
        if not targets:
            return _eval_result("unknown", reason="约束目标清单为空", gap=f"{label}：约束缺少目标值")
        if operator == "contains_all":
            missing = [t for t in targets if not any(_covers(t, it) for it in items)]
            ok = not missing
            if ok:
                return _eval_result("met", product_value="、".join(items), value_type=rec_type,
                                    reason=f"满足：候选清单覆盖全部目标 {targets}")
            return _eval_result("not_met", product_value="、".join(items), value_type=rec_type,
                                reason=f"未满足：缺少 {missing}",
                                gap=f"{label} 未覆盖：缺少 {missing}（需求 {targets}）")
        if operator == "contains":
            if any(_covers(t, it) for t in targets for it in items):
                return _eval_result("met", product_value="、".join(items), value_type=rec_type,
                                    reason=f"满足：候选清单包含目标 {targets}")
            return _eval_result("not_met", product_value="、".join(items), value_type=rec_type,
                                reason=f"未满足：候选不含 {targets}",
                                gap=f"{label} 不包含：{targets}（候选 {items}）")
        if operator in ("eq", "=="):
            rec_set = {_norm_text(i) for i in items}
            tgt_set = {_norm_text(t) for t in targets}
            if rec_set == tgt_set:
                return _eval_result("met", product_value="、".join(items), value_type=rec_type, reason="清单一致")
            return _eval_result("not_met", product_value="、".join(items), value_type=rec_type,
                                reason="清单不一致", gap=f"{label} 清单不一致：候选 {items}，需求 {targets}")
        return _eval_result("not_comparable", reason=f"不支持的集合运算符：{operator}",
                            gap=f"{label}：不支持的比较运算符 {operator}")

    # ---- 文本型（color / chemical_resistance）
    if kind == "text":
        if _is_blank(value_text):
            return _eval_result("unknown", value_type=rec_type, reason="候选缺少文本值", gap=f"{label}：候选缺少数据（待补充）")
        norm_value = _norm_color(value_text) if code == "color" else _norm_text(value_text)
        target_texts = _parse_list_value(target) if isinstance(target, (list, tuple)) else [str(target)]
        if not target_texts or all(_is_blank(t) for t in target_texts):
            return _eval_result("unknown", reason="约束目标缺失", gap=f"{label}：约束缺少目标值")
        norm_targets = [(_norm_color(t) if code == "color" else _norm_text(t)) for t in target_texts]
        if operator in ("eq", "==", "="):
            ok = norm_value in norm_targets
        elif operator == "contains":
            ok = any(t in norm_value for t in norm_targets)
        elif operator == "contains_any":
            ok = any(t in norm_value for t in norm_targets)
        else:
            return _eval_result("not_comparable", product_value=str(value_text), value_type=rec_type,
                                reason=f"不支持的文本运算符：{operator}", gap=f"{label}：不支持的比较运算符 {operator}")
        if ok:
            return _eval_result("met", product_value=str(value_text), value_type=rec_type,
                                reason=f"满足：候选“{value_text}”符合需求 {target_texts}")
        return _eval_result("not_met", product_value=str(value_text), value_type=rec_type,
                            reason=f"未满足：候选“{value_text}”不符合需求 {target_texts}",
                            gap=f"{label} 不符合：候选“{value_text}”，需求 {operator} {target_texts}")

    return _eval_result("not_comparable", reason=f"不支持的属性类型：{kind}", gap=f"{label}：属性类型不受支持")


def _compare_numeric(value: float, operator: str, target: float) -> bool:
    op = (operator or "").strip().lower()
    if op in (">=", "gte", "ge"):
        return value >= target - 1e-9
    if op in (">", "gt"):
        return value > target + 1e-12
    if op in ("<=", "lte", "le"):
        return value <= target + 1e-9
    if op in ("<", "lt"):
        return value < target - 1e-12
    if op in ("==", "=", "eq"):
        return abs(value - target) <= 1e-6
    if op in ("!=", "ne"):
        return abs(value - target) > 1e-6
    return False


def _numeric_target_range(constraint: dict[str, Any]) -> tuple[float, float] | None:
    raw = constraint.get("value")
    if isinstance(raw, dict):
        lo, hi = _num(raw.get("min")), _num(raw.get("max"))
    elif isinstance(raw, (list, tuple)) and len(raw) == 2:
        lo, hi = _num(raw[0]), _num(raw[1])
    else:
        return None
    if lo is None or hi is None:
        return None
    return (min(lo, hi), max(lo, hi))


# --------------------------------------------------------------------------- records / product evaluation
def _product_records(db: Session, product: Product, today: date) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    rows = db.scalars(
        select(PropertyValue).where(PropertyValue.product_id == product.id, PropertyValue.status == "published")
        .order_by(PropertyValue.revision.desc(), PropertyValue.id)
    ).all()
    for pv in rows:
        if pv.valid_until and pv.valid_until < today:
            continue
        out.setdefault(pv.property_code, []).append({
            "value_num": pv.value_num,
            "value_text": pv.value_text,
            "value_list": _parse_list_value(pv.value_text) if pv.property_code in ("compliance", "process") else None,
            "unit": pv.unit or "",
            "test_standard": pv.test_standard or "",
            "condition": pv.condition_json or {},
            "value_type": pv.value_type or "typical",
            "source_asset_id": pv.source_asset_id,
            "status": pv.status,
            "revision": pv.revision,
            "specimen": pv.specimen or "",
            "orientation": pv.orientation or "",
        })
    if "cost" not in out and (product.cost_min is not None or product.cost_max is not None):
        out["cost"] = [{
            "value_num": None, "value_text": None, "value_list": None,
            "unit": "CNY/piece" if (product.cost_currency or "CNY") == "CNY" else f"{product.cost_currency}/piece",
            "test_standard": "", "condition": {}, "value_type": "estimate", "status": "published",
            "revision": 0, "cost_min": product.cost_min, "cost_max": product.cost_max,
            "source_asset_id": product.source_asset_id,
        }]
    if "compliance" not in out:
        out["compliance"] = [{
            "value_num": None, "value_text": "、".join(product.compliance_json or []),
            "value_list": list(product.compliance_json or []), "unit": "", "test_standard": "",
            "condition": {}, "value_type": "published", "status": "published", "revision": 0,
        }]
    if "process" not in out:
        out["process"] = [{
            "value_num": None, "value_text": "、".join(product.process_methods_json or []),
            "value_list": list(product.process_methods_json or []), "unit": "", "test_standard": "",
            "condition": {}, "value_type": "published", "status": "published", "revision": 0,
        }]
    if "color" not in out and (product.color or "").strip():
        out["color"] = [{
            "value_num": None, "value_text": product.color, "value_list": None, "unit": "",
            "test_standard": "", "condition": {}, "value_type": "published", "status": "published", "revision": 0,
        }]
    return out


_STATUS_RANK = {"met": 0, "not_met": 1, "not_comparable": 2, "unknown": 3, "assumed": 4}


def _evaluate_with_records(records: list[dict[str, Any]], constraint: dict[str, Any]) -> dict[str, Any]:
    if not records:
        return evaluate_constraint(None, constraint)
    results = [evaluate_constraint(rec, constraint) for rec in records]
    return min(results, key=lambda r: _STATUS_RANK.get(r["status"], 9))


def _row_from_eval(c: dict[str, Any], idx: int, result: dict[str, Any]) -> dict[str, Any]:
    code = str(c.get("property_code") or "")
    meta = property_meta(code)
    priority, gate, op = _base_info(c, code)
    return {
        "constraint_id": str(c.get("id") or f"C-{idx + 1}"),
        "dimension": str(c.get("dimension") or meta.get("label") or code),
        "property_code": code,
        "label": meta.get("label") or code,
        "priority": priority,
        "is_gate": gate,
        "operator": op,
        "value": c.get("value"),
        "unit": str(c.get("unit") or meta.get("unit") or ""),
        "condition": c.get("condition") if isinstance(c.get("condition"), dict) else {},
        "test_standard": c.get("test_standard") or "",
        "description": c.get("description") or "",
        "weight": _weight(c),
        "status": result["status"],
        "base_status": result["status"],
        "projected": False,
        "coverage": result["coverage"],
        "product_value": result.get("product_value"),
        "product_unit": result.get("product_unit") or "",
        "target_display": f"{op} {_format_value(c.get('value'))} {c.get('unit') or meta.get('unit') or ''}".strip(),
        "condition_diff": result.get("condition_diff") or "",
        "gap": result.get("gap"),
        "reason": result.get("reason") or "",
        "note": result.get("note") or "",
        "value_type": result.get("value_type") or "",
        "expected_effect": None,
        "_numeric_value": result.get("numeric_value"),
    }


def _evaluate_product(db: Session, product: Product, constraints: list[dict[str, Any]], today: date
                      ) -> tuple[dict[str, list[dict[str, Any]]], list[dict[str, Any]]]:
    records = _product_records(db, product, today)
    rows = []
    for idx, c in enumerate(constraints):
        code = str(c.get("property_code") or "")
        res = _evaluate_with_records(records.get(code, []), c)
        rows.append(_row_from_eval(c, idx, res))
    return records, rows


def _weighted_score(rows: list[dict[str, Any]]) -> float:
    total_w = sum(float(r.get("weight") or 0) for r in rows)
    if total_w <= 0:
        return 0.0
    earned = sum(float(r.get("weight") or 0) * float(r.get("coverage") if r.get("coverage") is not None else 0.0)
                 for r in rows)
    return round(100.0 * earned / total_w, 2)


def _margin_gap(row: dict[str, Any], idx: int, *, severity: str | None = None, kind: str = "constraint") -> dict[str, Any]:
    reason = row.get("gap") or row.get("reason") or f"{row.get('label')} 未满足"
    if not row.get("gap"):
        reason = f"{row.get('label')} 状态：{STATUS_LABELS.get(row.get('status'), row.get('status'))}（{row.get('reason') or ''}）"
    return {
        "constraint_id": row.get("constraint_id"),
        "property_code": row.get("property_code"),
        "dimension": row.get("dimension") or row.get("label"),
        "reason": reason,
        "severity": severity or {"hard": "high", "target": "medium", "preference": "low"}.get(row.get("priority"), "medium"),
        "kind": kind,
    }


def _evidence_gap(reason: str, *, severity: str = "medium", dimension: str = "证据") -> dict[str, Any]:
    return {"constraint_id": None, "property_code": None, "dimension": dimension, "reason": reason,
            "severity": severity, "kind": "evidence"}


def _constraint_keywords(c: dict[str, Any]) -> list[str]:
    code = str(c.get("property_code") or "")
    label = PROPERTY_LABELS.get(code) or property_meta(code).get("label") or code
    kws: list[str] = [code, label]
    kws.extend(_EXTRA_KEYWORDS.get(code, []))
    value = c.get("value")
    if isinstance(value, str):
        kws.append(value)
    elif isinstance(value, (list, tuple)):
        kws.extend(str(v) for v in value)
    cond = c.get("condition") if isinstance(c.get("condition"), dict) else {}
    medium = cond.get("medium") if isinstance(cond, dict) else None
    if isinstance(medium, str):
        kws.append(medium)
    return [k for k in kws if k]


def _condition_text(c: dict[str, Any]) -> str:
    cond = normalize_condition(c.get("condition") if isinstance(c.get("condition"), dict) else {})
    if not cond:
        return "未指定额外测试条件"
    bits = []
    for key in sorted(cond):
        val = cond[key]
        if isinstance(val, float) and val.is_integer():
            val = int(val)
        bits.append(f"{key}={val}")
    return "，".join(bits)


def _target_text(c: dict[str, Any]) -> str:
    meta = property_meta(str(c.get("property_code") or ""))
    op = c.get("operator") or meta.get("direction") or "eq"
    return f"{op} {_format_value(c.get('value'))} {c.get('unit') or meta.get('unit') or ''}".strip()


# --------------------------------------------------------------------------- product pool
def load_product_pool(db: Session, tenant_id: str, profile: dict[str, Any], today: date | None = None) -> list[Product]:
    day = today or datetime.now(timezone.utc).date()
    products = db.scalars(
        select(Product).where(Product.tenant_id == tenant_id, Product.status == "published")
        .order_by(Product.grade_code, Product.id)
    ).all()
    want_tags = {_norm_text(t) for t in (profile.get("application_tags") or []) if str(t).strip()}
    pool: list[Product] = []
    for p in products:
        if p.valid_from and p.valid_from > day:
            continue
        if p.valid_to and p.valid_to < day:
            continue
        if want_tags:
            have = {_norm_text(t) for t in (p.application_tags_json or []) if str(t).strip()}
            if not (want_tags & have):
                continue
        pool.append(p)
    return pool


# --------------------------------------------------------------------------- evidence builders
def _constraint_claim(product: Product, c: dict[str, Any], row: dict[str, Any], *, asset_title: str = "",
                      asset_kind: str = "TDS") -> str:
    code = str(c.get("property_code") or "")
    label = PROPERTY_LABELS.get(code) or property_meta(code).get("label") or code
    value = row.get("product_value") or "（见原文）"
    unit = row.get("product_unit") or ""
    source = f"已发布{asset_kind}" + (f"《{asset_title}》" if asset_title else "")
    return (
        f"{product.grade_code} {source}载明 {label}：{value} {unit}；"
        f"满足需求 {_target_text(c)}（测试条件：{_condition_text(c)}；方法：{c.get('test_standard') or '见原文'}）。"
    )


def _build_r1_evidence(db: Session, product: Product, hard_rows: list[tuple[dict[str, Any], dict[str, Any]]],
                       all_rows: list[tuple[dict[str, Any], dict[str, Any]]], today: date,
                       cache: dict, captured_at: datetime) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str | None]:
    requests: list[dict[str, Any]] = []
    gaps: list[dict[str, Any]] = []
    tds = ev.resolve_product_asset(db, product, today=today)
    if tds is None:
        return [], [_evidence_gap(f"{product.grade_code}：缺少已发布 TDS/等效已批准产品资料，无法形成 R1 证据", severity="high")], \
            "缺少已发布 TDS/等效已批准产品资料"
    missing: list[str] = []
    for row, c in hard_rows:
        code = str(c.get("property_code") or "")
        asset = tds
        keywords = _constraint_keywords(c)
        if code == "cost":
            cost_asset = ev.pick_asset_by_keys(
                db, product.tenant_id,
                ["cost-basis-note", "cost-basis", "cost-assumption-note", "cost-basis-tech-note"], today=today,
            )
            if cost_asset is not None:
                asset = cost_asset
                keywords = ["成本", "价格", "单价", "CNY", "估算", "cost", "price"] + keywords
        elif code == "process":
            proc_asset = ev.resolve_process_asset(
                db, product,
                ["process-guide", "injection-process-guide", f"{(product.grade_code or '').lower()}-process-sop"], today=today,
            )
            if proc_asset is not None:
                asset = proc_asset
                keywords = ["注塑", "工艺", "injection", "process", "成型"] + keywords
        locator, quote = ev.build_quote(db, asset, keywords, allow_first=False, quote_cache=cache)
        if (not locator or not quote) and asset is not tds:
            asset = tds
            locator, quote = ev.build_quote(db, tds, _constraint_keywords(c), allow_first=False, quote_cache=cache)
        if not locator or not quote:
            missing.append(row.get("label") or row.get("property_code") or "?")
            continue
        is_tds = asset is tds
        claim = _constraint_claim(
            product, c, row, asset_title=asset.title,
            asset_kind=("TDS" if is_tds else (ASSET_TYPE_LABELS.get(asset.asset_type) or "资料")),
        )
        requests.append(ev.make_evidence_request(
            asset, kind=("tds_claim" if is_tds else "support_claim"), claim=claim, locator=locator, quote=quote,
            confidence="high", evidence_level=("A" if is_tds else ev.asset_level(asset)), captured_at=captured_at,
        ))
    if missing:
        gaps.append(_evidence_gap(
            f"{product.grade_code}：以下 hard 约束主张未能在已发布 TDS 中定位支持片段：{'、'.join(missing)}",
            severity="high",
        ))
        return requests, gaps, f"R1 证据不足：{'、'.join(missing)} 未在 TDS 中定位"
    if len(requests) < 2:
        locator, quote = ev.build_quote(db, tds, [product.grade_code, product.name, product.polymer_code],
                                        allow_first=True, quote_cache=cache)
        if locator and quote:
            requests.append(ev.make_evidence_request(
                tds, kind="product_identity",
                claim=(f"{product.grade_code}（{product.name}）为已发布产品，版本 v{product.version_no}，有效期内；"
                       f"TDS/已批准资料《{tds.title}》版本 v{tds.version_no}。"),
                locator=locator, quote=quote, confidence="high", evidence_level="A", captured_at=captured_at,
            ))
    if len(requests) < 2:
        gaps.append(_evidence_gap(f"{product.grade_code}：可核验证据引用不足 2 条，无法满足 R1 证据要求", severity="high"))
        return requests, gaps, "R1 证据引用不足 2 条"
    return requests, gaps, None


def _project_rows(rows: list[dict[str, Any]], constraints: list[dict[str, Any]],
                  applied_playbooks: list[dict[str, Any]]) -> None:
    """按 Playbook 预期效果（条件匹配）计算 R2 预期覆盖；未覆盖缺口保留。"""
    for row, c in zip(rows, constraints):
        if row.get("is_gate") or row.get("property_code") == "cost":
            continue
        if row["status"] == "met":
            continue
        cstatus = str(c.get("status") or "confirmed").strip().lower()
        if cstatus != "confirmed":
            continue
        code = str(c.get("property_code") or "")
        own_condition = c.get("condition") if isinstance(c.get("condition"), dict) else {}
        for pb in applied_playbooks:
            matched = False
            for effect in pb.get("expected_effects") or []:
                if effect.get("property_code") != code:
                    continue
                if not _conditions_subset(effect.get("conditions"), own_condition):
                    continue
                matched = True
                note = effect.get("note") or "R2 预期改善，待试配验证"
                expected_status = effect.get("expected_status") or "met"
                effect_meta = {
                    "playbook_id": pb["id"], "playbook_version": pb["version"],
                    "expected_status": expected_status, "conditions": effect.get("conditions") or {},
                    "delta_numeric": effect.get("delta_numeric"), "expected_value": effect.get("expected_value"),
                    "unit": effect.get("unit"), "note": note,
                }
                if expected_status != "met":
                    row["note"] = note + "（部分改善，仍不满足目标）"
                    row["expected_effect"] = dict(effect_meta, projected=False)
                    break
                projected_met = False
                synth: dict[str, Any]
                if effect.get("expected_value") is not None:
                    synth = {
                        "value_num": None, "value_text": str(effect["expected_value"]), "unit": effect.get("unit") or c.get("unit") or "",
                        "test_standard": c.get("test_standard") or "", "value_type": "expected",
                        "condition": {**own_condition, **(effect.get("conditions") or {})},
                        "status": "published",
                    }
                    res = evaluate_constraint(synth, {**c, "status": "confirmed"})
                    projected_met = res["status"] == "met"
                elif effect.get("delta_numeric") is not None and row.get("_numeric_value") is not None:
                    base_val = float(row["_numeric_value"])  # type: ignore[arg-type]
                    projected_val = round(base_val + float(effect["delta_numeric"]), 4)
                    synth = {
                        "value_num": projected_val, "value_text": None, "unit": c.get("unit") or row.get("product_unit") or "",
                        "test_standard": c.get("test_standard") or "", "value_type": "expected",
                        "condition": {**own_condition, **(effect.get("conditions") or {})},
                        "status": "published",
                    }
                    res = evaluate_constraint(synth, {**c, "status": "confirmed"})
                    projected_met = res["status"] == "met"
                    effect_meta["projected_value"] = projected_val
                if projected_met:
                    row["status"] = "met"
                    row["projected"] = True
                    row["coverage"] = COVERAGE["met"]
                    row["gap"] = None
                    row["note"] = note
                    row["reason"] = "R2 预期改善（Playbook 证据支持，尚未试配验证）"
                    row["expected_effect"] = dict(effect_meta, projected=True)
                else:
                    row["note"] = note + "（按预期改善后仍不足以判为满足，保留缺口）"
                    row["expected_effect"] = dict(effect_meta, projected=False)
                break
            if matched:
                break


def _attach_cost_row(rows: list[dict[str, Any]], constraints: list[dict[str, Any]],
                     cost: dict[str, Any] | None) -> None:
    for idx, (row, c) in enumerate(zip(rows, constraints)):
        if row.get("property_code") != "cost":
            continue
        if cost and cost.get("mid") is not None:
            synth = {
                "value_num": cost["mid"], "value_text": None,
                "unit": (cost.get("currency") or "CNY") + "/piece",
                "test_standard": "", "condition": c.get("condition") if isinstance(c.get("condition"), dict) else {},
                "value_type": "estimate", "status": "published",
            }
            res = evaluate_constraint(synth, c)
        else:
            res = evaluate_constraint(None, c)
        new_row = _row_from_eval(c, idx, res)
        row.update(new_row)
        row["base_status"] = row["status"]
        row["projected"] = False


# --------------------------------------------------------------------------- R1
def _route_r1(db: Session, pool: list[Product], constraints: list[dict[str, Any]], profile: dict[str, Any], *,
              preferred: str | None, today: date) -> tuple[list[dict[str, Any]], list[str]]:
    scope = [p for p in pool if p.id == preferred] if preferred else pool
    notes: list[str] = []
    candidates: list[dict[str, Any]] = []
    cache: dict = {}
    captured_at = datetime.now(timezone.utc)
    for product in scope:
        records, rows = _evaluate_product(db, product, constraints, today)
        hard_pairs = [(r, c) for r, c in zip(rows, constraints) if r["priority"] == "hard"]
        if not hard_pairs:
            notes.append(f"{product.grade_code}：基线未包含 hard 约束，无法判定 R1")
            continue
        if not all(r["status"] == "met" for r, _ in hard_pairs):
            continue
        requests, gaps, reject = _build_r1_evidence(db, product, hard_pairs, list(zip(rows, constraints)), today,
                                                    cache, captured_at)
        if reject:
            notes.append(f"{product.grade_code}：{reject}（不进入 R1）")
            continue
        score = _weighted_score(rows)
        key_gaps = [_margin_gap(r, i) for i, r in enumerate(rows) if r["status"] != "met"]
        evidence_gaps = [g for g in gaps if g.get("severity") != "high"]
        key_gaps.extend(evidence_gaps)
        gap_count = len([g for g in key_gaps if g.get("severity") in ("high", "medium")])
        confidence = "high" if gap_count == 0 else ("medium" if gap_count <= 2 else "low")
        reasons = ["全部 hard 约束（含 gate）逐项独立满足"]
        if any(r["priority"] != "hard" and r["status"] != "met" for r in rows):
            reasons.append(f"非硬约束缺口 {len([r for r in rows if r['priority'] != 'hard' and r['status'] != 'met'])} 项（不参与 R1 淘汰）")
        reasons.append(f"已发布 TDS/已批准资料证据 {len(requests)} 条，证据缺口 {len(evidence_gaps)} 项")
        if any(r.get("value_type") == "typical" for r in rows):
            reasons.append("部分候选物性为典型值（typical），非保证值")
        cost = cost_mod.cost_from_product(product)
        base_formula = optimizer.select_base_formula(db, product)
        formula_existing_id = None
        if base_formula is not None and base_formula.status in ("published", "approved"):
            formula_existing_id = base_formula.id
        group_id, _win_rows = optimizer.find_base_process_group(db, product)
        for r in rows:
            if r["status"] == "met" and r["priority"] == "hard":
                pass
        rt = {
            "route_code": "R1",
            "product_id": product.id,
            "product_grade_code": product.grade_code,
            "product_name": product.name,
            "title": f"{product.name}（{product.grade_code}）",
            "summary": (f"现有已发布产品 {product.grade_code} 独立满足全部 hard 约束（含 gate），"
                        "按产品库优先原则直推；不生成新配方、不调整基体比例或工艺。"),
            "match_score": score,
            "confidence": confidence,
            "confidence_reasons": reasons,
            "key_gaps": key_gaps,
            "gap_count": gap_count,
            "changes": [],
            "mechanism": {"type": "existing_product", "note": "R1 现有产品直推：不生成配方、不改工艺"},
            "unchanged_constraints": [f"{r['dimension']}：保持（现有产品，未改动）" for r in rows if r["status"] == "met"],
            "expected_effects": [],
            "risks": ["现有产品直推不改变配方，需确认供应稳定性、来料一致性与批次波动",
                      "TDS 典型值不等于保证值，关键批次应开展入厂抽检"],
            "validation_plan": ["核验 TDS/合规声明原件、版本与有效期", "按来料批次开展关键物性入厂抽检",
                                "首件试模/装配验证（如适用）"],
            "coverage_matrix": rows,
            "reasoning_summary": (
                f"需求：{profile.get('scenario') or '未填写场景'}；约束：hard {sum(1 for c in constraints if c.get('priority') == 'hard' and not _is_gate(c))} 项 + gate "
                f"{sum(1 for c in constraints if _is_gate(c))} 项 + 其他 {sum(1 for c in constraints if c.get('priority') != 'hard' and not _is_gate(c))} 项；"
                f"取舍：{product.grade_code} 全部 hard 约束逐项满足 → R1 直推，不进入配方优化；"
                f"证据：已发布 TDS《{requests[0]['asset_key']}》等 {len(requests)} 条引用；"
                f"风险与验证：TDS 典型值/批次波动，需入厂抽检与首件验证。匹配度为加权覆盖率（0–100），非成功率。"
            ),
            "cost": cost,
            "formula_spec": None,
            "formula_existing_id": formula_existing_id,
            "formula_status": "existing" if formula_existing_id else "not_available",
            "process_window_spec": None,
            "process_window_existing_group_id": group_id,
            "base_formula_id": base_formula.id if base_formula else None,
            "base_window_group_id": group_id,
            "applied_playbooks": [],
            "evidence_requests": requests,
            "evidence_gaps": evidence_gaps,
            "validation_status": "existing_product",
            "score_basis": "加权覆盖率（加权 hard/target/preference 约束覆盖），非成功率",
            "reached_routes": ["R1"],
            "evaluated_route": "R1",
        }
        rt["_identity"] = {"product": product}
        candidates.append(rt)

    candidates.sort(key=lambda x: (-x["match_score"], x["product_grade_code"] or ""))
    if len(candidates) == 1:
        candidates[0]["summary"] = (
            "仅 1 款完全满足全部 hard 约束（含 gate），如实直推、不凑数；" + candidates[0]["summary"]
        )
        candidates[0]["confidence_reasons"].append("仅 1 款完全满足，如实呈现，不凑数")
    if len(candidates) > R1_MAX_CANDIDATES:
        notes.append(f"R1 全满足产品超过 {R1_MAX_CANDIDATES} 款，按加权覆盖分取前 {R1_MAX_CANDIDATES} 款（候选池如实截断）")
        candidates = candidates[:R1_MAX_CANDIDATES]
    return candidates, notes


# --------------------------------------------------------------------------- R2
def _r2_summary(product: Product, applied: list[dict[str, Any]], rows: list[dict[str, Any]]) -> str:
    residual = [r["label"] for r in rows if not r.get("is_gate") and r["status"] != "met"]
    pbs = "、".join(pb["title"] for pb in applied)
    base = (f"以 {product.grade_code} 为优化起点，锁定 {product.base_polymer_code or product.polymer_code} 基体身份"
            f"（base_polymer_id 不变），应用 {pbs}；配方/工艺为待试配草案。")
    if residual:
        base += f" 仍有残余缺口：{'、'.join(residual)}。"
    else:
        base += " 全部约束预计可满足（其中 R2 预期改善项待试配验证）。"
    return base


def _route_r2(db: Session, pool: list[Product], constraints: list[dict[str, Any]], profile: dict[str, Any], *,
              preferred: str | None, today: date) -> tuple[list[dict[str, Any]], list[str]]:
    scope = [p for p in pool if p.id == preferred] if preferred else pool
    notes: list[str] = []
    candidates: list[dict[str, Any]] = []
    cache: dict = {}
    captured_at = datetime.now(timezone.utc)
    for product in scope:
        records, rows = _evaluate_product(db, product, constraints, today)
        gate_rows = [r for r in rows if r["is_gate"]]
        bad_gates = [r for r in gate_rows if r["status"] != "met"]
        if bad_gates:
            notes.append(f"{product.grade_code}：gate 未全部满足（{'、'.join(r['label'] + '=' + STATUS_LABELS.get(r['status'], r['status']) for r in bad_gates)}），不可进入 R2")
            continue
        non_gate = [(r, c) for r, c in zip(rows, constraints) if not r["is_gate"]]
        if not any(r["status"] in ("met", "not_met", "not_comparable") for r, _ in non_gate):
            notes.append(f"{product.grade_code}：无性能约束可评估，不能作为 R2 优化起点")
            continue
        gap_pairs = [(r, c) for r, c in non_gate if r["status"] != "met"]
        selected_pbs: list[dict[str, Any]] = []
        selected_ids: set[str] = set()
        for r, c in gap_pairs:
            matches = [pb for pb in pb_mod.playbooks_for(product.polymer_code, r["property_code"])
                       if any(e.get("property_code") == r["property_code"]
                              and _conditions_subset(e.get("conditions"), c.get("condition") or {})
                              for e in pb.get("expected_effects") or [])]
            if not matches:
                continue
            pb = next((m for m in matches if m["id"] not in selected_ids), None)
            if pb is not None:
                selected_ids.add(pb["id"])
                selected_pbs.append(pb)
        if not selected_pbs:
            gap_labels = "、".join(r["label"] for r, _ in gap_pairs) or "无"
            notes.append(f"{product.grade_code}：无适用且证据可核验的 Playbook（缺口：{gap_labels}）")
            continue
        base_formula = optimizer.select_base_formula(db, product)
        if base_formula is None:
            notes.append(f"{product.grade_code}：缺少可用基础配方（published/approved 或非归档），不能进行质量衡算")
            continue
        plan = optimizer.apply_r2_plan(db, product=product, base_formula=base_formula,
                                       playbook_list=selected_pbs, today=today, quote_cache=cache)
        if not plan.get("ok"):
            notes.append(f"{product.grade_code}：{plan.get('reason')}")
            continue
        applied = plan["applied_playbooks"]
        # 先按成本估算覆盖 cost 行，再计算预期改善覆盖
        cost = cost_mod.estimate_candidate_cost(db, product=product, profile=profile,
                                                components=plan["components_out"], today=today)
        _attach_cost_row(rows, constraints, cost)
        _project_rows(rows, constraints, applied)

        key_gaps: list[dict[str, Any]] = []
        for r in rows:
            if r.get("is_gate") or r["status"] == "met":
                continue
            key_gaps.append(_margin_gap(r, 0))
        evidence_gaps: list[dict[str, Any]] = list(plan.get("gaps") or [])
        evidence_gaps.extend(cost.get("gaps") or [])

        # ---- 证据请求：基准配方、产品资料、变更、工艺、成本
        requests: list[dict[str, Any]] = []
        base_asset = ev.resolve_base_formula_asset(db, product, base_formula.formula_code, today=today)
        if base_asset is not None:
            locator, quote = ev.build_quote(
                db, base_asset,
                [base_formula.base_polymer_code, product.grade_code, "配方", "基体", base_formula.formula_code, "组分"],
                allow_first=True, quote_cache=cache,
            )
            if locator and quote:
                requests.append(ev.make_evidence_request(
                    base_asset, kind="base_formula",
                    claim=(f"基准配方 {base_formula.formula_code} v{base_formula.version_no}（状态 {base_formula.status}，"
                           f"基体 {base_formula.base_polymer_code} 锁定，product_id 不变）取自已发布/已批准配方基线记录；"
                           f"并以已发布产品资料《{base_asset.title}》v{base_asset.version_no} 作为产品侧佐证；"
                           "配方组分与质量分数由服务端独立衡算，不采用模型自报数值。"),
                    locator=locator, quote=quote, confidence="medium", captured_at=captured_at,
                ))
            else:
                evidence_gaps.append(_evidence_gap(f"{product.grade_code}：基准配方资料未包含可引用原文片段，基准配方证据待复核"))
        else:
            evidence_gaps.append(_evidence_gap(
                f"{product.grade_code}：未找到与基准配方 {base_formula.formula_code} 关联的已批准配方资料/技术文件", severity="medium"))

        for ch in plan.get("change_evidence") or []:
            asset = ch["asset"]
            requests.append(ev.make_evidence_request(
                asset, kind="change", claim=ch["claim"], locator=ch["locator"], quote=ch["quote"],
                confidence=ch.get("confidence", "medium"), change_index=ch["change_index"], captured_at=captured_at,
            ))
        for pr in plan.get("process_requests") or []:
            asset = pr["asset"]
            requests.append(ev.make_evidence_request(
                asset, kind="process", claim=pr["claim"], locator=pr["locator"], quote=pr["quote"],
                confidence=pr.get("confidence", "medium"), captured_at=captured_at,
            ))

        tds_asset = ev.resolve_product_asset(db, product, today=today)
        if tds_asset is not None:
            locator, quote = ev.build_quote(
                db, tds_asset, [product.grade_code, product.polymer_code, product.name, "TDS", "技术数据"],
                allow_first=True, quote_cache=cache,
            )
            if locator and quote:
                requests.append(ev.make_evidence_request(
                    tds_asset, kind="product",
                    claim=(f"优化起点为已发布产品 {product.grade_code}（{product.name}，版本 v{product.version_no}，有效期内）；"
                           f"产品资料《{tds_asset.title}》版本 v{tds_asset.version_no}。"),
                    locator=locator, quote=quote, confidence="medium", captured_at=captured_at,
                ))
        else:
            evidence_gaps.append(_evidence_gap(f"{product.grade_code}：缺少已发布产品资料/TDS，产品侧证据待补充", severity="medium"))

        # 成本口径说明（引用基准配方/产品资料；非独立报价证据）
        cost_asset = base_asset or tds_asset
        if cost_asset is not None and cost.get("mid") is not None:
            locator, quote = ev.build_quote(
                db, cost_asset, ["成本", "价格", "单价", "CNY", "cost", "price"],
                allow_first=True, quote_cache=cache,
            )
            if locator and quote:
                requests.append(ev.make_evidence_request(
                    cost_asset, kind="cost",
                    claim=(f"成本估算基于已批准配方 {base_formula.formula_code} v{base_formula.version_no} 的组分单价记录与公开假设"
                           f"（加工费 {cost['basis'].get('processing_cost_per_piece')} 元/件、损耗 {round(float(cost['basis'].get('scrap_rate', 0)) * 100, 2)}%、"
                           f"波动 ±{round(float(cost.get('price_volatility', 0)) * 100, 1)}%）；为演示估算，不构成供应商报价或保证价。"),
                    locator=locator, quote=quote, confidence="low", captured_at=captured_at,
                ))

        key_gaps.extend(evidence_gaps)
        gap_count = len([g for g in key_gaps if g.get("severity") in ("high", "medium")])
        confidence = "low" if gap_count >= 3 else "medium"
        reasons: list[str] = ["R2 同基体优化为草案配方与工艺，预期改善需试配/试模验证"]
        if not any(g.get("severity") in ("high", "medium") for g in key_gaps):
            reasons.append("预计覆盖全部约束，但 R2 预期改善尚待验证")
        if gap_count:
            reasons.append(f"关键缺口 {gap_count} 项：" + "；".join(g["reason"][:60] for g in key_gaps if g.get("severity") in ("high", "medium"))[:240])
        reasons.append(f"全部 gate（{'、'.join(r['label'] for r in gate_rows) or '无'}）已满足")
        reasons.append(f"证据引用 {len(requests)} 条，证据/工艺缺口 {len(evidence_gaps)} 项")
        evidence_gaps_all = list(evidence_gaps)

        expected_effects: list[dict[str, Any]] = []
        for pb in applied:
            for effect in pb.get("expected_effects") or []:
                code = effect.get("property_code")
                achieved = False
                for r, c in zip(rows, constraints):
                    if r.get("property_code") != code or r.get("is_gate"):
                        continue
                    if _conditions_subset(effect.get("conditions"), c.get("condition") or {}):
                        achieved = bool(r.get("projected"))
                        break
                expected_effects.append({
                    "property_code": code,
                    "label": PROPERTY_LABELS.get(code or "", code or ""),
                    "expected_status": effect.get("expected_status") or "met",
                    "conditions": effect.get("conditions") or {},
                    "delta_numeric": effect.get("delta_numeric"),
                    "expected_value": effect.get("expected_value"),
                    "unit": effect.get("unit") or "",
                    "note": effect.get("note") or "R2 预期改善，待试配验证",
                    "projected_met": achieved,
                    "playbook_id": pb["id"],
                    "playbook_version": pb["version"],
                })

        risks: list[str] = []
        validation_plan: list[str] = []
        for pb in applied:
            risks.extend(pb.get("side_effects") or [])
            validation_plan.extend(pb.get("validation_plan") or [])
        risks.append("R2 配方与工艺窗口为待试配草案，不构成量产批准或合规结论")
        for r in rows:
            if not r.get("is_gate") and r["status"] != "met":
                validation_plan.append(f"补证/补测：{r['label']}（当前{STATUS_LABELS.get(r['status'], r['status'])}）")
        if not risks:
            risks = ["R2 配方为草案，需试配与试模验证"]
        if not validation_plan:
            validation_plan = ["按新配方试配并检测关键物性", "试模验证工艺窗口"]
        # 去重保持顺序
        risks = list(dict.fromkeys(risks))
        validation_plan = list(dict.fromkeys(validation_plan))

        mechanisms = "；".join(f"{pb['title']}：{pb['mechanism_hypothesis']}" for pb in applied)
        mechanism = {
            "type": "same_matrix_optimization",
            "hypothesis": mechanisms,
            "playbooks": [{"id": pb["id"], "version": pb["version"], "title": pb["title"]} for pb in applied],
            "base_lock": {"product_id": product.id, "base_polymer_id": base_formula.base_polymer_id,
                          "base_polymer_code": base_formula.base_polymer_code, "locked": True},
            "boundary": "仅允许调整基体比例、助剂/填料比例与工艺窗口；不更换基体、不重新选材",
        }
        unchanged = [f"{r['dimension']}：{r['label']}（保持满足）" for r in rows if r["status"] == "met" and not r.get("projected")]
        unchanged.append(f"基体身份锁定：{base_formula.base_polymer_code} / base_polymer_id={base_formula.base_polymer_id}（不变）")
        skip_notes = [n for n in (plan.get("rejected") or [])]
        residual_labels = [r["label"] for r in rows if not r.get("is_gate") and r["status"] != "met"]
        reasoning = (
            f"需求：{profile.get('scenario') or '未填写场景'}；约束：hard {sum(1 for c in constraints if c.get('priority') == 'hard' and not _is_gate(c))} 项 + gate "
            f"{sum(1 for c in constraints if _is_gate(c))} 项 + 其他 {sum(1 for c in constraints if c.get('priority') != 'hard' and not _is_gate(c))} 项。"
            f"筛选：{product.grade_code} 通过全部 gate，但 {'、'.join(r['label'] + '=' + STATUS_LABELS.get(r['status'], r['status']) for r, _ in gap_pairs) or '无缺口'}；"
            f"应用 Playbook：{'、'.join(pb['title'] for pb in applied)}；"
            f"预期改善：{'；'.join((e['label'] + ' -> ' + ('预期满足' if e['projected_met'] else '仍待验证')) for e in expected_effects) or '无'}；"
            f"残余缺口：{'、'.join(residual_labels) or '无'}；"
            f"证据：{len(requests)} 条引用（基准配方/产品资料/变更依据/工艺说明/成本口径）；"
            f"风险与验证：{len(risks)} 项风险，{len(validation_plan)} 项验证计划。匹配度为加权覆盖率（0–100），非成功率。"
        )

        first_asset_keys = [ch.get("asset") for ch in (plan.get("change_evidence") or [])]
        candidate = {
            "route_code": "R2",
            "product_id": product.id,
            "product_grade_code": product.grade_code,
            "product_name": product.name,
            "title": f"{product.name}（{product.grade_code}）· R2 同基体优化草案",
            "summary": _r2_summary(product, applied, rows),
            "match_score": _weighted_score(rows),
            "confidence": confidence,
            "confidence_reasons": reasons,
            "key_gaps": key_gaps,
            "gap_count": gap_count,
            "changes": plan["changes"],
            "mechanism": mechanism,
            "unchanged_constraints": unchanged,
            "expected_effects": expected_effects,
            "risks": risks,
            "validation_plan": validation_plan,
            "coverage_matrix": rows,
            "reasoning_summary": reasoning,
            "cost": cost,
            "formula_spec": plan["formula_spec"],
            "formula_existing_id": None,
            "formula_status": "draft",
            "process_window_spec": plan["process_spec"],
            "process_window_existing_group_id": None,
            "base_formula_id": base_formula.id,
            "base_window_group_id": (plan["process_spec"] or {}).get("base_window_group_id"),
            "applied_playbooks": [{"id": pb["id"], "version": pb["version"], "title": pb["title"]} for pb in applied],
            "evidence_requests": requests,
            "evidence_gaps": evidence_gaps_all,
            "validation_status": "draft_pending_trial",
            "score_basis": "加权覆盖率（含 R2 预期改善项），非成功率",
            "reached_routes": ["R1", "R2"],
            "evaluated_route": "R2",
            "rejected_playbooks": skip_notes,
            "_identity": {"product": product},
        }
        candidates.append(candidate)

    candidates.sort(key=lambda x: (-x["match_score"], (x["cost"] or {}).get("mid") if x.get("cost") and (x["cost"] or {}).get("mid") is not None else float("inf"),
                                  x["product_grade_code"] or ""))
    return candidates, notes


# --------------------------------------------------------------------------- R3
def _r3_terms(profile: dict[str, Any], constraints: list[dict[str, Any]]) -> list[str]:
    terms: list[str] = []
    for c in constraints:
        code = str(c.get("property_code") or "")
        label = PROPERTY_LABELS.get(code) or property_meta(code).get("label") or ""
        if label:
            terms.append(label)
        terms.extend(_EXTRA_KEYWORDS.get(code, [])[:3])
    identity = profile.get("identity") if isinstance(profile.get("identity"), dict) else {}
    for key in ("material_name", "applications", "process", "category"):
        val = identity.get(key)
        if isinstance(val, str):
            terms.append(val)
    for tag in profile.get("application_tags") or []:
        terms.append(str(tag))
    scenario = str(profile.get("scenario") or "")
    terms.extend([t for t in re.split(r"[\s,，;；、/（）()]+", scenario) if 2 <= len(t) <= 12][:10])
    for c in constraints:
        val = c.get("value")
        if isinstance(val, str) and 2 <= len(val) <= 12:
            terms.append(val)
        elif isinstance(val, (list, tuple)):
            terms.extend(str(v) for v in val if 2 <= len(str(v)) <= 12)
    return terms


def _route_r3(db: Session, tenant_id: str, profile: dict[str, Any], constraints: list[dict[str, Any]], *,
              authorize_external: bool, today: date) -> EngineResult:
    authorized = bool(authorize_external or profile.get("external_exploration_authorized"))
    if not authorized:
        return EngineResult(
            route_code="R3", needs_authorization=True, no_go=False,
            route_reason=("无 R1 全满足产品且无可用 R2 同基体路径；R3 库外探索需用户明确授权"
                          "（authorize_external 或基线 external_exploration_authorized），未授权不执行外部检索、不生成候选。"),
            candidates=[], generated_at=datetime.now(timezone.utc),
        )
    terms = _r3_terms(profile, constraints)
    assets = ev.find_r3_assets(db, tenant_id, terms, today=today, limit=R3_MAX_CANDIDATES)
    cache: dict = {}
    captured_at = datetime.now(timezone.utc)
    candidates: list[dict[str, Any]] = []
    skipped: list[str] = []
    letters = "ABC"
    used = 0
    for asset in assets:
        locator, quote = ev.build_quote(db, asset, terms, allow_first=False, quote_cache=cache)
        if not locator or not quote:
            skipped.append(asset.asset_key)
            continue
        idx = used
        used += 1
        type_label = ASSET_TYPE_LABELS.get(asset.asset_type, asset.asset_type)
        rows = []
        for cidx, c in enumerate(constraints):
            code = str(c.get("property_code") or "")
            meta = property_meta(code)
            priority, gate, op = _base_info(c, code)
            rows.append({
                "constraint_id": str(c.get("id") or f"C-{cidx + 1}"),
                "dimension": str(c.get("dimension") or meta.get("label") or code),
                "property_code": code,
                "label": meta.get("label") or code,
                "priority": priority,
                "is_gate": gate,
                "operator": op,
                "value": c.get("value"),
                "unit": str(c.get("unit") or meta.get("unit") or ""),
                "condition": c.get("condition") if isinstance(c.get("condition"), dict) else {},
                "test_standard": c.get("test_standard") or "",
                "weight": _weight(c),
                "status": "unknown",
                "base_status": "unknown",
                "projected": False,
                "coverage": COVERAGE["unknown"],
                "product_value": None,
                "product_unit": "",
                "condition_diff": "",
                "gap": "探索性候选，尚无经核验的产品数据；不可直接判定满足",
                "reason": "R3 探索性线索，需试验验证",
                "note": "探索性证据，不可直接作为量产配方",
                "value_type": "",
                "expected_effect": None,
            })
        key_gaps = [
            {"constraint_id": None, "property_code": None, "dimension": "证据", "reason": "探索性证据，需试验验证", "severity": "high", "kind": "constraint"},
            {"constraint_id": None, "property_code": None, "dimension": "配方", "reason": "不可直接作为量产配方；未生成精确配比/工艺数值", "severity": "high", "kind": "constraint"},
            {"constraint_id": None, "property_code": None, "dimension": "合规", "reason": "不构成 FTO（自由实施）或可商用结论；外部/文献内容不视为内部已批准事实", "severity": "medium", "kind": "constraint"},
        ]
        req = ev.make_evidence_request(
            asset, kind="r3",
            claim=(f"探索性线索来源：《{asset.title}》（{type_label}，{asset.asset_key}@v{asset.version_no}）。"
                   "仅作为方向与试验设计参考；适用条件需复核，不构成 FTO 或可商用结论。"),
            locator=locator, quote=quote, confidence="low", evidence_level=ev.asset_level(asset),
            captured_at=captured_at,
        )
        summary = (f"基于已发布{type_label}《{asset.title}》（{asset.asset_key}@v{asset.version_no}）的探索性线索；"
                   "仅作方向与试验设计参考，不可直接照搬；不构成 FTO 或可商用结论。")
        candidate = {
            "route_code": "R3",
            "product_id": None,
            "product_grade_code": None,
            "product_name": None,
            "title": f"库外探索线索 {letters[idx]} · {asset.title}",
            "summary": summary,
            "match_score": 45.0 + 2.0 * idx,
            "confidence": "low",
            "confidence_reasons": ["R3 探索性候选，证据等级有限（文献/专利/内部资料）",
                                   "未生成配方与定量预期，关键性能均待试验验证"],
            "key_gaps": key_gaps,
            "gap_count": 3,
            "changes": [],
            "mechanism": {"type": "external_exploration",
                          "hypothesis": "已发布文献/专利/标准/工艺资料提示了与需求缺口相关的技术方向；需在目标基体与工况下验证适用性",
                          "note": "探索性候选；非内部已批准事实，未生成配方/配比"},
            "unchanged_constraints": ["未生成配方，基体与工艺不做任何变更；全部需求约束待验证"],
            "expected_effects": [],
            "risks": ["探索性证据，不可直接作为量产配方", "文献/专利实施例条件与目标工况可能不一致，需试验验证",
                      "不构成 FTO（自由实施）或可商用结论；外部内容不视为内部已批准事实"],
            "validation_plan": ["复核线索原文、实施例适用条件与可获取性", "在目标基体上开展小试/中试并检测关键物性",
                                "由工艺专家评估放大可行性、设备适配与法规合规要求"],
            "coverage_matrix": rows,
            "reasoning_summary": (
                f"需求：{profile.get('scenario') or '未填写场景'}；无 R1 全满足产品且无可用 R2 基体路径，经授权进入 R3；"
                f"检索已发布知识命中 {len(assets)} 条线索，取 {used} 条形成探索性候选（含引文快照）；"
                "线索仅支持方向与验证计划，不输出精确配方/工艺数值，不构成 FTO 或可商用结论。"
                "匹配度为探索性证据强度分（45–49），非产品覆盖率、非成功率。"
            ),
            "cost": None,
            "formula_spec": None,
            "formula_existing_id": None,
            "formula_status": "not_generated",
            "process_window_spec": None,
            "process_window_existing_group_id": None,
            "base_formula_id": None,
            "base_window_group_id": None,
            "applied_playbooks": [],
            "evidence_requests": [req],
            "evidence_gaps": [],
            "validation_status": "exploratory",
            "score_basis": "探索性证据强度分（非产品覆盖率/非成功率）",
            "reached_routes": ["R1", "R2", "R3"],
            "evaluated_route": "R3",
            "is_exploratory": True,
            "_identity": {},
        }
        candidates.append(candidate)
    if not candidates:
        extra = f"（已过滤缺少可引用原文的线索：{'、'.join(skipped)}）" if skipped else ""
        return EngineResult(
            route_code="R3", needs_authorization=False, no_go=True,
            route_reason=("已获授权进入 R3，但已发布知识中未检索到与需求缺口相关且具备可引用原文快照的线索"
                          f" → No-go/证据不足{extra}；建议补充资料、咨询专家或重试，不编造候选。"),
            candidates=[], generated_at=datetime.now(timezone.utc),
        )
    return EngineResult(
        route_code="R3", needs_authorization=False, no_go=False,
        route_reason=("无 R1 全满足产品且无可用 R2 同基体路径；已获授权进入 R3，"
                      f"基于已发布专利/文献/标准/工艺资料形成 {len(candidates)} 条探索性候选（均标注探索性与待验证项，不构成 FTO/可商用结论）。"),
        candidates=candidates, generated_at=datetime.now(timezone.utc),
    )


# --------------------------------------------------------------------------- entrypoint
def _finalize(result: EngineResult, constraints: list[dict[str, Any]]) -> EngineResult:
    for i, c in enumerate(result.candidates):
        c["rank_no"] = i + 1
    return result


def run_match_engine(db: Session, *, tenant_id: str, profile: dict[str, Any], authorize_external: bool = False,
                     preferred_product_id: str | None = None, force_route: str | None = None,
                     today: date | None = None) -> EngineResult:
    """运行确定性匹配引擎；不写数据库。"""
    day = today or datetime.now(timezone.utc).date()
    constraints = [c for c in (profile.get("constraints") or []) if isinstance(c, dict) and c.get("property_code")]
    now = datetime.now(timezone.utc)
    if not constraints:
        return EngineResult(route_code="R1", needs_authorization=False, no_go=True,
                            route_reason="需求基线未包含可判定约束，无法进行产品匹配；需先完成澄清并确认 G0",
                            candidates=[], evaluated_products=0, generated_at=now)
    if force_route not in (None, "R1", "R2", "R3"):
        force_route = None
    pool = load_product_pool(db, tenant_id, profile, day)
    preferred = preferred_product_id if preferred_product_id and any(p.id == preferred_product_id for p in pool) else None
    notes: list[str] = []

    def _result(route: str, route_reason: str, candidates: list[dict[str, Any]], *, needs_auth: bool = False,
                no_go: bool = False) -> EngineResult:
        res = EngineResult(route_code=route, route_reason=route_reason, needs_authorization=needs_auth,
                           no_go=no_go, candidates=candidates, evaluated_products=len(pool),
                           generated_at=datetime.now(timezone.utc), route_notes=notes,
                           preferred_product_id=preferred_product_id)
        return _finalize(res, constraints)

    if force_route == "R1":
        cands, r1_notes = _route_r1(db, pool, constraints, profile, preferred=preferred, today=day)
        notes.extend(r1_notes)
        reason = ("（强制 R1）" + ("产品库中存在完全满足全部 hard 约束的现有产品；" if cands else "产品库中没有完全满足全部 hard 约束的现有产品；")
                  + ("仅 1 款完全满足，如实直推，不凑数。" if len(cands) == 1 else ""))
        return _result("R1", reason, cands, no_go=not cands)

    if force_route == "R2":
        cands, r2_notes = _route_r2(db, pool, constraints, profile, preferred=preferred, today=day)
        notes.extend(r2_notes)
        if cands:
            reason = f"（强制 R2）无 R1 全满足产品；对通过 gate 的产品应用同基体优化 Playbook，生成 {len(cands)} 个 R2 候选（均待试配验证）。"
            return _result("R2", reason, cands)
        reason = "（强制 R2）没有可用的同基体优化路径：" + ("；".join(r2_notes) if r2_notes else "无通过 gate 且可应用 Playbook 的产品")
        return _result("R2", reason, [], no_go=True)

    if force_route == "R3":
        res = _route_r3(db, tenant_id, profile, constraints, authorize_external=authorize_external, today=day)
        res.evaluated_products = len(pool)
        res.preferred_product_id = preferred_product_id
        res.generated_at = datetime.now(timezone.utc)
        notes.extend(res.route_notes)
        res.route_notes = notes
        return _finalize(res, constraints)

    # ---- 正常路由：优先产品库 → R1 → R2 → R3
    r1_cands: list[dict[str, Any]] = []
    r1_notes: list[str] = []
    r2_cands: list[dict[str, Any]] = []
    r2_notes: list[str] = []
    if preferred:
        r1_cands, r1_notes = _route_r1(db, pool, constraints, profile, preferred=preferred, today=day)
        if r1_cands:
            notes.extend(r1_notes)
            reason = ("产品库优先：指定产品 " + (r1_cands[0]["product_grade_code"] or "") + " 完全满足全部 hard 约束（含 gate），"
                      + ("仅 1 款完全满足，如实直推，不凑数；" if len(r1_cands) == 1 else "") + "走 R1，不生成新配方。")
            return _result("R1", reason, r1_cands)
        r2_cands, r2_notes = _route_r2(db, pool, constraints, profile, preferred=preferred, today=day)
        if r2_cands:
            notes.extend(r2_notes)
            reason = (f"产品库优先：无 R1 全满足产品；对指定同基体产品应用 Playbook，生成 {len(r2_cands)} 个 R2 候选"
                      "（锁定基体、仅调整白名单助剂比例与工艺窗口，均待试配验证）。")
            return _result("R2", reason, r2_cands)
    else:
        r1_cands, r1_notes = _route_r1(db, pool, constraints, profile, preferred=None, today=day)
        if r1_cands:
            notes.extend(r1_notes)
            reason = ("产品库优先：已发布目录中 "
                      + (f"存在 {len(r1_cands)} 款完全满足全部 hard 约束（含 gate）的现有产品，按加权覆盖分排序直推，不生成新配方。" if len(r1_cands) > 1
                         else "仅 1 款完全满足全部 hard 约束，如实直推，不凑数、不凑候选；不生成新配方。"))
            return _result("R1", reason, r1_cands)

    # 记录 R1 未命中/被拒原因
    notes.extend([n for n in r1_notes if n not in notes])
    r2_cands, r2_notes2 = _route_r2(db, pool, constraints, profile, preferred=None, today=day)
    notes.extend([n for n in r2_notes2 if n not in notes])
    if r2_cands:
        reason = (f"无 R1 全满足产品；对通过 gate 的产品应用同基体优化 Playbook，生成 {len(r2_cands)} 个 R2 候选"
                  "（锁定基体、仅调整白名单助剂比例与工艺窗口，均待试配验证）")
        if any(n for n in r2_notes2):
            reason += "；未生成候选说明：" + "；".join(r2_notes2)
        reason += "。"
        return _result("R2", reason, r2_cands)

    # 既无 R1 也无 R2 → R3（需授权）
    r3 = _route_r3(db, tenant_id, profile, constraints, authorize_external=authorize_external, today=day)
    r3.evaluated_products = len(pool)
    r3.preferred_product_id = preferred_product_id
    r3.route_notes = notes
    if not r3.needs_authorization:
        prior = "无 R1 全满足产品且无可用 R2 同基体路径（" + ("；".join([n for n in r2_notes2 if n]) or "无通过 gate 且可应用 Playbook 的产品") + "）；"
        r3.route_reason = prior + r3.route_reason
    else:
        r3.route_reason = ("无 R1 全满足产品且无可用 R2 同基体路径；R3 库外探索需用户明确授权"
                           "（authorize_external 或基线 external_exploration_authorized），当前未授权：不执行外部检索、不生成候选。")
    r3.generated_at = datetime.now(timezone.utc)
    return _finalize(r3, constraints)


# --------------------------------------------------------------------------- preview
def build_preview_matrix(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not candidates:
        return []
    matrix: list[dict[str, Any]] = []
    base_rows = candidates[0].get("coverage_matrix") or []
    for idx, base in enumerate(base_rows):
        entry = {
            "constraint_id": base.get("constraint_id"),
            "property_code": base.get("property_code"),
            "label": base.get("label"),
            "dimension": base.get("dimension"),
            "priority": base.get("priority"),
            "is_gate": base.get("is_gate"),
            "operator": base.get("operator"),
            "value": base.get("value"),
            "unit": base.get("unit"),
            "condition": base.get("condition"),
            "weight": base.get("weight"),
            "candidates": [],
        }
        for cand in candidates:
            rows = cand.get("coverage_matrix") or []
            row = rows[idx] if idx < len(rows) else {}
            entry["candidates"].append({
                "candidate_key": f"{cand.get('route_code')}:{cand.get('product_id') or '-'}",
                "product_id": cand.get("product_id"),
                "grade_code": cand.get("product_grade_code"),
                "route_code": cand.get("route_code"),
                "title": cand.get("title"),
                "status": row.get("status"),
                "base_status": row.get("base_status"),
                "projected": bool(row.get("projected")),
                "coverage": row.get("coverage"),
                "product_value": row.get("product_value"),
                "condition_diff": row.get("condition_diff") or "",
                "gap": row.get("gap"),
                "note": row.get("note") or "",
            })
        matrix.append(entry)
    return matrix


def preview_payload(result: EngineResult) -> dict[str, Any]:
    cands = []
    for c in result.candidates:
        cost = c.get("cost") or None
        cands.append({
            "rank_no": c.get("rank_no"),
            "route_code": c.get("route_code"),
            "product_id": c.get("product_id"),
            "grade_code": c.get("product_grade_code"),
            "name": c.get("product_name") or c.get("title"),
            "title": c.get("title"),
            "summary": c.get("summary"),
            "match_score": c.get("match_score"),
            "confidence": c.get("confidence"),
            "confidence_reasons": c.get("confidence_reasons") or [],
            "key_gaps": c.get("key_gaps") or [],
            "expected_effects": c.get("expected_effects") or [],
            "projected_effects": c.get("expected_effects") or [],
            "changes": c.get("changes") or [],
            "cost": ({"min": cost.get("min"), "max": cost.get("max"), "mid": cost.get("mid"),
                      "currency": cost.get("currency", "CNY"), "basis": cost.get("basis") or {}} if cost else None),
            "coverage_matrix": c.get("coverage_matrix") or [],
            "reasoning_summary": c.get("reasoning_summary") or "",
            "validation_status": c.get("validation_status"),
            "evidence_count": len(c.get("evidence_requests") or []),
        })
    return {
        "route_code": result.route_code,
        "route_reason": result.route_reason,
        "needs_authorization": result.needs_authorization,
        "no_go": result.no_go,
        "candidates_count": len(result.candidates),
        "coverage_matrix": build_preview_matrix(result.candidates),
        "candidates": cands,
        "evaluated_products": result.evaluated_products,
        "generated_at": _iso(result.generated_at),
        "run_mode": "guided",
        "engine_version": result.engine_version,
        "playbook_version": result.playbook_version,
        "route_notes": result.route_notes,
    }
