"""HTML 报告与证据页渲染：Jinja2 自动转义、内联设计令牌 CSS、自包含、可打印。

安全约定：
- 所有动态文本经 autoescape；模板中仅对服务端生成的令牌 CSS 使用 |safe；
- 外部链接仅允许 http/https，其余协议在进入模板前被替换为空（不输出 javascript: 等）；
- 证据链接一律使用相对路径 `evidence/{ref_id}`；不加载任何外部脚本/字体/图片。
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape

TEMPLATE_VERSION = "v5.0"
TEMPLATE_DIR = Path(__file__).resolve().parent / "templates"
TOKENS_PATH = Path(__file__).resolve().parent / "tokens_generated.json"

_EXTERNAL_URL_RE = re.compile(r"^https?://", re.I)

ROUTE_LABELS = {"R1": "R1 现有产品直推", "R2": "R2 同基体优化", "R3": "R3 库外探索"}
GATE_LABELS = {"G0": "G0 需求基线确认", "G1": "G1 方向确认", "G2": "G2 工程复核"}
DECISION_LABELS = {"approved": "通过", "rejected": "退回"}
STATUS_LABELS = {
    "met": "满足", "not_met": "未满足", "not_comparable": "不可比", "unknown": "未知",
    "assumed": "假设（不计作满足）", "not_applicable": "不适用",
}
PRIORITY_LABELS = {"hard": "硬约束", "target": "目标", "preference": "偏好"}
PRIORITY_RANK = {"hard": 0, "target": 1, "preference": 2}
SCHEME_STATUS_LABELS = {
    "draft": "草稿", "awaiting_g1": "待 G1 方向确认", "awaiting_g2": "待 G2 工程复核",
    "sealed": "已封存", "rejected": "已退回", "superseded": "已被替代",
}

DISCLAIMER = ("本报告仅供工程评审参考，不替代试验、认证、试模或量产批准；"
              "匹配度为加权覆盖率（0–100），不是成功率、合规结论或量产保证；"
              "成本为演示估算，不构成供应商报价或保证价；R2 配方与工艺为草案，须经试配/试模与评审验证。")


@lru_cache(maxsize=1)
def _env() -> Environment:
    return Environment(
        loader=FileSystemLoader(str(TEMPLATE_DIR)),
        # 模板文件名为 *.html.j2，不能依赖按扩展名判断的 select_autoescape；强制全局自动转义。
        autoescape=True,
        trim_blocks=True,
        lstrip_blocks=True,
        auto_reload=False,
    )


@lru_cache(maxsize=1)
def tokens_css() -> str:
    """把设计令牌（单一来源 tokens_generated.json）转成 :root CSS 变量。"""
    try:
        data = json.loads(TOKENS_PATH.read_text(encoding="utf-8"))
    except Exception:
        return ":root{}"
    variables = data.get("cssVariables") or {}
    parts: list[str] = []
    for key in sorted(variables):
        if not key.startswith("--xs-"):
            continue
        value = variables[key]
        if isinstance(value, bool):
            value = "1" if value else "0"
        parts.append(f"{key}:{value}")
    return ":root{" + ";".join(parts) + "}"


def safe_external_url(value: Any) -> str:
    """仅允许 http/https 外链；javascript:/data: 等一律拒绝（返回空串，不输出）。"""
    if not isinstance(value, str):
        return ""
    raw = value.strip()
    if not raw:
        return ""
    if _EXTERNAL_URL_RE.match(raw):
        return raw
    return ""


def _fmt_dt(value: Any) -> str:
    if not value:
        return "—"
    if isinstance(value, datetime):
        dt = value
    else:
        text = str(value)
        try:
            dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return text
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _fmt_num(value: Any, digits: int = 2) -> str:
    if value is None:
        return "—"
    try:
        return f"{float(value):.{digits}f}"
    except (TypeError, ValueError):
        return str(value)


def _condition_text(condition: Any) -> str:
    if not isinstance(condition, dict) or not condition:
        return "—"
    bits = []
    for key in sorted(condition):
        val = condition[key]
        if isinstance(val, float) and val.is_integer():
            val = int(val)
        bits.append(f"{key}={val}")
    return "；".join(bits)


def _target_text(value: Any, unit: Any) -> str:
    if isinstance(value, (list, tuple)):
        shown = "、".join(str(v) for v in value)
    elif isinstance(value, dict):
        shown = "~".join(str(value.get(k)) for k in ("min", "max") if value.get(k) is not None)
    else:
        shown = str(value) if value is not None else "—"
    u = str(unit or "").strip()
    return f"{shown} {u}".strip()


def _resource_uri(uri: Any) -> str:
    """对象存储 URI（local://...）不作为链接输出；仅展示为受控文件引用。"""
    if not isinstance(uri, str) or not uri:
        return ""
    if uri.startswith("local://") or uri.startswith("s3://"):
        return uri
    return ""


def _build_context(detail: dict[str, Any], *, kind: str, generated_at: str,
                   is_annotated: bool = False, annotation_generated_at: str | None = None) -> dict[str, Any]:
    sealed = kind == "sealed"
    profile = (detail.get("baseline") or {}).get("profile_json") or {}
    baseline_constraints = []
    for idx, c in enumerate(profile.get("constraints") or []):
        if not isinstance(c, dict):
            continue
        code = c.get("property_code") or ""
        baseline_constraints.append({
            "index": idx + 1,
            "id": c.get("id") or f"C-{idx + 1}",
            "dimension": c.get("dimension") or code,
            "property_code": code,
            "operator": c.get("operator") or "",
            "value": c.get("value"),
            "unit": c.get("unit") or "",
            "target_text": _target_text(c.get("value"), c.get("unit")),
            "priority": c.get("priority") or "target",
            "priority_label": PRIORITY_LABELS.get(c.get("priority") or "target", c.get("priority") or ""),
            "is_gate": bool(c.get("is_gate")),
            "test_standard": c.get("test_standard") or "",
            "condition_text": _condition_text(c.get("condition")),
            "description": c.get("description") or "",
            "status": c.get("status") or "confirmed",
            "weight": c.get("weight"),
        })
    constraints_sorted = sorted(
        baseline_constraints,
        key=lambda r: (PRIORITY_RANK.get(r["priority"], 9), not r["is_gate"], r["index"]),
    )

    candidates = []
    for c in detail.get("candidates") or []:
        cand = dict(c)
        cand["rank_no"] = c.get("rank_no")
        cand["route_label"] = ROUTE_LABELS.get(c.get("route_code"), c.get("route_code") or "")
        cand["cost"] = c.get("cost") or None
        cand["evidence_view"] = []
        for ev in c.get("evidence") or []:
            item = dict(ev)
            item["view_href"] = f"evidence/{ev.get('id')}"
            item["safe_url"] = safe_external_url(ev.get("url"))
            item["captured_at_display"] = _fmt_dt(ev.get("captured_at"))
            asset = ev.get("asset") or {}
            item["asset_ref"] = (f"{asset.get('asset_key') or '未知资产'}@v"
                                 f"{asset.get('version_no', ev.get('asset_version') or '?')}#{ev.get('locator') or ''}")
            item["asset_type_label"] = asset.get("asset_type_label") or asset.get("asset_type") or ""
            item["level_label"] = {"A": "A 已发布标准/TDS/批准记录", "B": "B 同行评审文献/专利/内部工艺资料",
                                   "C": "C 内部演示资料/待验证线索"}.get(ev.get("evidence_level"), ev.get("evidence_level") or "")
            cand["evidence_view"].append(item)
        cov_rows = []
        for row in c.get("coverage_matrix") or []:
            r = dict(row)
            r["status_label"] = STATUS_LABELS.get(row.get("status"), row.get("status") or "")
            r["base_status_label"] = STATUS_LABELS.get(row.get("base_status"), row.get("base_status") or "")
            r["priority_label"] = PRIORITY_LABELS.get(row.get("priority"), row.get("priority") or "")
            r["condition_text"] = _condition_text(row.get("condition"))
            r["target_text"] = _target_text(row.get("value"), row.get("unit"))
            r["weight_display"] = _fmt_num(row.get("weight"), 1) if row.get("weight") is not None else "—"
            cov_rows.append(r)
        cand["coverage_view"] = cov_rows
        formula = c.get("formula") or None
        if formula:
            f = dict(formula)
            comps = []
            for comp in formula.get("components") or []:
                cc = dict(comp)
                cc["old_mass_pct"] = comp.get("old_mass_pct")
                cc["mass_display"] = _fmt_num(comp.get("mass_pct"), 3)
                cc["price_display"] = _fmt_num(comp.get("unit_cost_per_kg"), 2) if comp.get("unit_cost_per_kg") is not None else "待报价"
                cc["valid_until_display"] = comp.get("price_valid_until") or "—"
                if comp.get("min_pct") is not None or comp.get("max_pct") is not None:
                    cc["range_display"] = f"{_fmt_num(comp.get('min_pct'), 2) if comp.get('min_pct') is not None else '—'}–{_fmt_num(comp.get('max_pct'), 2) if comp.get('max_pct') is not None else '—'}%"
                else:
                    cc["range_display"] = "—"
                comps.append(cc)
            f["components_view"] = comps
            f["total_display"] = _fmt_num(formula.get("total_pct"), 3)
            cand["formula_view"] = f
        else:
            cand["formula_view"] = None
        pw = c.get("process_window") or None
        if pw:
            p = dict(pw)
            rows = []
            for row in pw.get("rows") or []:
                rr = dict(row)
                rr["min_display"] = _fmt_num(row.get("min_val"), 2)
                rr["typ_display"] = _fmt_num(row.get("typ_val"), 2)
                rr["max_display"] = _fmt_num(row.get("max_val"), 2)
                rr["condition_text"] = _condition_text(row.get("condition_json") or row.get("condition") or {})
                rows.append(rr)
            p["rows_view"] = rows
            cand["process_view"] = p
        else:
            cand["process_view"] = None
        changes_view = []
        for ch in c.get("changes") or []:
            chv = dict(ch)
            if ch.get("change_scope") == "process":
                chv["kind_label"] = "工艺调整"
                chv["from_text"] = _condition_text(ch.get("from") or {})
                chv["to_text"] = _condition_text(ch.get("to") or {})
            else:
                chv["kind_label"] = {"new_component": "新增组分", "dosage_increase": "提高用量",
                                     "dosage_decrease": "降低用量", "base_balance": "基体自动平衡"}.get(
                    ch.get("change_type"), "配方调整")
                if ch.get("from_mass_pct") is not None:
                    chv["from_text"] = f"{_fmt_num(ch.get('from_mass_pct'), 3)} wt.%"
                    chv["to_text"] = f"{_fmt_num(ch.get('to_mass_pct'), 3)} wt.%"
                else:
                    chv["from_text"] = "—"
                    chv["to_text"] = "—"
            changes_view.append(chv)
        cand["changes_view"] = changes_view
        effects_view = []
        for eff in c.get("expected_effects") or []:
            evv = dict(eff)
            evv["condition_text"] = _condition_text(eff.get("conditions"))
            effects_view.append(evv)
        cand["expected_effects_view"] = effects_view
        gaps_view = []
        for g in c.get("key_gaps") or []:
            if isinstance(g, dict):
                gv = dict(g)
                gv["severity_label"] = {"high": "高", "medium": "中", "low": "低"}.get(g.get("severity"), g.get("severity") or "")
                gaps_view.append(gv)
            else:
                gaps_view.append({"reason": str(g), "severity_label": "", "dimension": "", "property_code": ""})
        cand["key_gaps_view"] = gaps_view
        cost = cand.get("cost")
        if cost:
            cost_v = dict(cost)
            cost_v["min_display"] = _fmt_num(cost.get("min"))
            cost_v["max_display"] = _fmt_num(cost.get("max"))
            cost_v["mid_display"] = _fmt_num(cost.get("mid"))
            basis = cost.get("basis") or {}
            breakdown = []
            for b in basis.get("breakdown") or []:
                bb = dict(b)
                bb["price_display"] = _fmt_num(b.get("price_per_kg")) if b.get("price_per_kg") is not None else "待报价"
                bb["cost_display"] = _fmt_num(b.get("cost_per_piece"), 4) if b.get("cost_per_piece") is not None else "—"
                breakdown.append(bb)
            cost_v["breakdown_view"] = breakdown
            cand["cost_view"] = cost_v
        else:
            cand["cost_view"] = None
        product = c.get("product") or None
        cand["product_view"] = product
        candidates.append(cand)

    approvals = []
    for a in detail.get("approvals") or []:
        aa = dict(a)
        aa["gate_label"] = GATE_LABELS.get(a.get("gate"), a.get("gate") or "")
        aa["decision_label"] = DECISION_LABELS.get(a.get("decision"), a.get("decision") or "")
        aa["created_at_display"] = _fmt_dt(a.get("created_at"))
        approvals.append(aa)
    feedback_view = []
    for f in detail.get("feedback") or []:
        ff = dict(f)
        ff["created_at_display"] = _fmt_dt(f.get("created_at"))
        feedback_view.append(ff)
    annotations = []
    for a in detail.get("annotations") or []:
        aa = dict(a)
        aa["created_at_display"] = _fmt_dt(a.get("created_at"))
        annotations.append(aa)
    versions = []
    for v in detail.get("versions") or []:
        vv = dict(v)
        vv["status_label"] = SCHEME_STATUS_LABELS.get(v.get("status"), v.get("status") or "")
        vv["created_at_display"] = _fmt_dt(v.get("created_at"))
        vv["sealed_at_display"] = _fmt_dt(v.get("sealed_at")) if v.get("sealed_at") else "—"
        vv["is_current"] = v.get("id") == detail.get("id")
        versions.append(vv)

    req = detail.get("requirement") or {}
    base = detail.get("baseline") or {}
    conf_reasons = []
    watermark = "草案 · 待评审" if not sealed else "已封存 · 仅供工程评审，不替代试模/量产验证"
    if detail.get("status") == "rejected":
        watermark = "已退回 · 非交付件"
    ctx = {
        "template_version": TEMPLATE_VERSION,
        "generated_at_display": _fmt_dt(generated_at),
        "generated_at": generated_at,
        "kind": kind,
        "is_sealed": sealed,
        "is_annotated": is_annotated,
        "annotation_generated_at_display": _fmt_dt(annotation_generated_at) if annotation_generated_at else "",
        "watermark": watermark,
        "disclaimer": DISCLAIMER,
        "scheme": detail,
        "scheme_id": detail.get("id"),
        "version_no": detail.get("version_no"),
        "version_label": detail.get("version_label") or f"v{detail.get('version_no')}.0",
        "status_label": detail.get("status_label") or SCHEME_STATUS_LABELS.get(detail.get("status"), detail.get("status") or ""),
        "route_label": ROUTE_LABELS.get(detail.get("route_code"), detail.get("route_code") or ""),
        "requirement": req,
        "baseline": base,
        "baseline_constraints": constraints_sorted,
        "candidates": candidates,
        "approvals": approvals,
        "feedback": feedback_view,
        "annotations": annotations,
        "versions": versions,
        "report_meta": {
            "content_hash": detail.get("report", {}).get("content_hash") or "",
            "generated_at_display": _fmt_dt(generated_at),
        },
        "tokens_css": tokens_css(),
        "evidence_total": sum(len(c.get("evidence_view") or []) for c in candidates),
    }
    # 对候选的置信度说明做镜像，避免模板重复计算
    _ = conf_reasons
    return ctx


def render_report_html(detail: dict[str, Any], *, kind: str, generated_at: str) -> str:
    ctx = _build_context(detail, kind=kind, generated_at=generated_at)
    return _env().get_template("report.html.j2").render(**ctx)


def render_annotated_html(detail: dict[str, Any], *, generated_at: str) -> str:
    kind = "sealed" if detail.get("status") == "sealed" else "draft"
    # 以基础报告生成时间为准，批注派生件另行标注生成时间
    base_generated = (detail.get("report") or {}).get("generated_at") or generated_at
    ctx = _build_context(detail, kind=kind, generated_at=detail.get("report", {}).get("generated_at") or generated_at,
                         is_annotated=True, annotation_generated_at=generated_at)
    _ = base_generated
    return _env().get_template("report.html.j2").render(**ctx)


def render_evidence_html(*, ref: dict[str, Any], asset: dict[str, Any] | None, scheme: dict[str, Any],
                         reachable: bool, unreachable_reason: str, generated_at: str) -> str:
    level_labels = {"A": "A 已发布标准/TDS/批准记录", "B": "B 同行评审文献/专利/内部工艺资料",
                    "C": "C 内部演示资料/待验证线索"}
    asset = asset or {}
    ctx = {
        "template_version": TEMPLATE_VERSION,
        "generated_at_display": _fmt_dt(generated_at),
        "ref": ref,
        "asset": asset,
        "scheme": scheme,
        "reachable": reachable,
        "unreachable_reason": unreachable_reason,
        "level_label": level_labels.get(ref.get("evidence_level"), ref.get("evidence_level") or ""),
        "captured_at_display": _fmt_dt(ref.get("captured_at")),
        "safe_source_url": safe_external_url(asset.get("source_uri") or ref.get("url")),
        "safe_ref_url": safe_external_url(ref.get("url")),
        "asset_ref": f"{asset.get('asset_key') or '未知资产'}@v{ref.get('asset_version') or asset.get('version_no') or '?'}#{ref.get('locator') or ''}",
        "tokens_css": tokens_css(),
    }
    return _env().get_template("evidence.html.j2").render(**ctx)
