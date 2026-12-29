"""R2 同基体优化器：Playbook 应用、配方克隆、质量衡算、工艺窗口克隆与变更记录。

红线：
- 基体标识（base_polymer_id / base_polymer_code / product_id）锁定不变；
- 只修改 Playbook 白名单内组分比例与工艺窗口；
- 质量分数合计 100% ± 容差、组分 0–100、不超上限；失败即拒绝候选；
- 无已发布证据的数值变更不应用；无已发布工艺窗口不编造参数。
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import FormulaComponent, FormulaVersion, ProcessWindow, Product
from . import evidence as ev
from .playbooks import COMPONENT_DEFAULTS


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def select_base_formula(db: Session, product: Product) -> FormulaVersion | None:
    """最新已发布/已批准配方；否则最新非归档配方。"""
    rows = db.scalars(
        select(FormulaVersion).where(FormulaVersion.product_id == product.id)
        .order_by(FormulaVersion.version_no.desc())
    ).all()
    published = [f for f in rows if f.status in ("published", "approved")]
    if published:
        return published[0]
    fallback = [f for f in rows if f.status not in ("archived", "retired", "rejected", "obsolete")]
    return fallback[0] if fallback else None


def load_base_components(db: Session, formula: FormulaVersion) -> list[FormulaComponent]:
    return list(
        db.scalars(
            select(FormulaComponent).where(FormulaComponent.formula_version_id == formula.id)
            .order_by(FormulaComponent.component_code)
        ).all()
    )


def find_base_process_group(db: Session, product: Product) -> tuple[str | None, list[ProcessWindow]]:
    """返回最新已发布（或已批准）工艺窗口组及其行。"""
    rows = db.scalars(
        select(ProcessWindow).where(ProcessWindow.product_id == product.id)
        .order_by(ProcessWindow.version_no.desc(), ProcessWindow.id)
    ).all()
    if not rows:
        return None, []
    for statuses in (("published",), ("published", "approved")):
        eligible = [r for r in rows if r.status in statuses]
        if eligible:
            groups: dict[str, list[ProcessWindow]] = {}
            for r in eligible:
                groups.setdefault(r.window_group_id, []).append(r)
            # 取版本号最高的组
            group_id = max(groups, key=lambda gid: max((r.version_no or 0) for r in groups[gid]))
            return group_id, sorted(groups[group_id], key=lambda r: (r.stage or "", r.param_code or ""))
    return None, []


def validate_formula_spec(spec: dict[str, Any], *, base_formula: FormulaVersion, product: Product,
                          tolerance: float | None = None) -> list[str]:
    """独立校验质量衡算与基体锁定；返回错误列表（空表示通过）。"""
    errors: list[str] = []
    tol = get_settings().yield_tolerance if tolerance is None else tolerance
    comps = spec.get("components") or []
    if not comps:
        return ["配方无有效组分"]
    if spec.get("base_polymer_id") != base_formula.base_polymer_id:
        errors.append("基体锁定校验失败：base_polymer_id 发生变化")
    if spec.get("base_polymer_code") != base_formula.base_polymer_code:
        errors.append("基体锁定校验失败：base_polymer_code 发生变化")
    if spec.get("product_id") != product.id:
        errors.append("基体锁定校验失败：product_id 发生变化")
    codes: set[str] = set()
    has_base_component = False
    has_base_role = False
    total = 0.0
    for comp in comps:
        code = comp.get("component_code")
        if not code:
            errors.append("存在缺少 component_code 的组分")
            continue
        if code in codes:
            errors.append(f"组分重复：{code}")
        codes.add(code)
        try:
            mass = float(comp.get("mass_pct"))
        except (TypeError, ValueError):
            errors.append(f"组分 {code} 质量分数非法")
            continue
        if mass < -1e-9 or mass > 100 + 1e-9:
            errors.append(f"组分 {code} 质量分数越界：{mass}")
        if comp.get("min_pct") is not None and mass < float(comp["min_pct"]) - 1e-6:
            errors.append(f"组分 {code} 低于下限 {comp['min_pct']}：{mass}")
        if comp.get("max_pct") is not None and mass > float(comp["max_pct"]) + 1e-6:
            errors.append(f"组分 {code} 超出上限 {comp['max_pct']}：{mass}")
        if comp.get("role") == "base_polymer" and code == spec.get("base_polymer_code"):
            has_base_component = True
        if comp.get("role") == "base_polymer":
            has_base_role = True
        total += mass
    # 合金基体（如 PC/ABS）的 base_polymer_code 可能写作 "PC/ABS" 而基体组分为 "PC"：
    # 此时以“存在 role=base_polymer 的基体组分 + base_polymer_id 锁定不变”为准，不更换基体。
    if not has_base_component and not has_base_role:
        errors.append("缺少与 base_polymer_code 一致的 base_polymer 基体组分")
    if abs(total - 100.0) > tol + 1e-9:
        errors.append(f"质量分数合计 {round(total, 3)}% 超出 100%±{tol} 容差（差额 {round(100 - total, 3)}%）")
    return errors


def _effective_max(comp: dict[str, Any], change: dict[str, Any]) -> float | None:
    limits = [v for v in (comp.get("max_pct"), change.get("max_pct")) if v is not None]
    return min(limits) if limits else None


def _component_state_from_orm(comp: FormulaComponent) -> dict[str, Any]:
    return {
        "component_code": comp.component_code,
        "component_name": comp.component_name,
        "role": comp.role,
        "mass_pct": float(comp.mass_pct),
        "min_pct": float(comp.min_pct) if comp.min_pct is not None else None,
        "max_pct": float(comp.max_pct) if comp.max_pct is not None else None,
        "tolerance_pct": float(comp.tolerance_pct) if comp.tolerance_pct is not None else None,
        "add_stage": comp.add_stage or "",
        "supplier_code": comp.supplier_code or "",
        "unit_cost_per_kg": float(comp.unit_cost_per_kg) if comp.unit_cost_per_kg is not None else None,
        "price_currency": comp.price_currency or "CNY",
        "price_valid_until": comp.price_valid_until,
        "source": comp.source or "",
        "evidence_asset_id": comp.evidence_asset_id,
        "notes": comp.notes or "",
        "_old_mass_pct": float(comp.mass_pct),
    }


def _new_component_state(change: dict[str, Any], asset_id: str, playbook: dict[str, Any]) -> dict[str, Any]:
    defaults = COMPONENT_DEFAULTS.get(change.get("component_code"), {})
    return {
        "component_code": change["component_code"],
        "component_name": change.get("component_name") or defaults.get("component_name") or change["component_code"],
        "role": change.get("role") or defaults.get("role") or "additive",
        "mass_pct": 0.0,
        "min_pct": change.get("min_pct", 0.0),
        "max_pct": change.get("max_pct", defaults.get("max_pct")),
        "tolerance_pct": None,
        "add_stage": change.get("add_stage") or defaults.get("add_stage") or "",
        "supplier_code": "",
        "unit_cost_per_kg": change.get("unit_cost_per_kg", defaults.get("unit_cost_per_kg")),
        "price_currency": "CNY",
        "price_valid_until": None,
        "source": f"playbook:{playbook['id']}@{playbook['version']}",
        "evidence_asset_id": asset_id,
        "notes": "R2 Playbook 新增组分（待试配验证）",
        "_old_mass_pct": 0.0,
        "_new": True,
    }


def _row_matches(row: ProcessWindow, rule: dict[str, Any]) -> bool:
    codes = rule.get("param_codes") or []
    if row.param_code in codes:
        return True
    hay = f"{row.param_code or ''} {row.param_name or ''} {row.stage or ''}".lower()
    for group in rule.get("keyword_groups") or []:
        if group and all(str(k).lower() in hay for k in group):
            return True
    return False


def _apply_process_delta(value: float | None, delta: float) -> float | None:
    if value is None:
        return None
    return round(float(value) + float(delta), 4)


def apply_r2_plan(db: Session, *, product: Product, base_formula: FormulaVersion,
                  playbook_list: list[dict[str, Any]], today: date | None = None,
                  quote_cache: dict | None = None) -> dict[str, Any]:
    """应用若干 Playbook，返回 R2 优化计划；不可行时 ok=False 并给出原因。"""
    day = today or datetime.now(timezone.utc).date()
    cache = quote_cache if quote_cache is not None else {}
    base_components = load_base_components(db, base_formula)
    if not base_components:
        return {"ok": False, "reason": f"基础配方 {base_formula.formula_code} v{base_formula.version_no} 没有有效组分"}
    state: dict[str, dict[str, Any]] = {c.component_code: _component_state_from_orm(c) for c in base_components}
    initial_state = {k: dict(v) for k, v in state.items()}

    changes: list[dict[str, Any]] = []
    change_evidence: list[dict[str, Any]] = []
    applied_playbooks: list[dict[str, Any]] = []
    gaps: list[dict[str, Any]] = []
    rejected: list[str] = []

    for pb in playbook_list:
        trial = {k: dict(v) for k, v in state.items()}
        pb_changes: list[dict[str, Any]] = []
        pb_evidence: list[tuple[dict[str, Any], dict[str, Any]]] = []
        failed_reason: str | None = None
        for change in pb.get("changes") or []:
            code = change.get("component_code")
            keys = change.get("evidence_asset_keys") or [change.get("evidence_asset_key", "")]
            asset = ev.pick_asset_by_keys(db, product.tenant_id, keys, today=day)
            if asset is None:
                failed_reason = f"缺少可核验证据资产（{' / '.join([k for k in keys if k])}），不应用精确添加量"
                break
            locator, quote = ev.build_quote(db, asset, change.get("keywords") or [code], allow_first=False,
                                            quote_cache=cache)
            if not locator or not quote:
                failed_reason = f"证据资产 {asset.asset_key}@v{asset.version_no} 中未定位到支持该变更的片段，不应用精确添加量"
                break
            if code not in trial:
                trial[code] = _new_component_state(change, asset.id, pb)
            comp = trial[code]
            delta = float(change.get("delta_pct") or 0.0)
            direction = change.get("direction") or "increase"
            old_mass = float(comp.get("mass_pct") or 0.0)
            if direction == "decrease":
                new_mass = old_mass - delta
            else:
                new_mass = old_mass + delta
            if new_mass < -1e-9:
                failed_reason = f"组分 {code} 调整后质量分数为负（{round(new_mass, 3)}%）"
                break
            if new_mass > 100 + 1e-9:
                failed_reason = f"组分 {code} 调整后质量分数超过 100%"
                break
            max_pct = _effective_max(comp, change)
            if max_pct is not None and new_mass > max_pct + 1e-9:
                failed_reason = f"组分 {code} 超出上限 {max_pct}%（重算后 {round(new_mass, 3)}%），拒绝该变更"
                break
            if comp.get("min_pct") is not None and new_mass < float(comp["min_pct"]) - 1e-9:
                failed_reason = f"组分 {code} 低于下限 {comp['min_pct']}%（重算后 {round(new_mass, 3)}%）"
                break
            # 同一 Playbook 内同一组分多次变更时基于已更新值继续
            comp["mass_pct"] = round(new_mass, 4)
            is_new = bool(comp.get("_new")) and abs(old_mass) < 1e-12
            rec = {
                "change_index": len(changes) + len(pb_changes),
                "change_scope": "formula",
                "change_type": "new_component" if is_new else ("dosage_increase" if direction != "decrease" else "dosage_decrease"),
                "component_code": code,
                "component_name": comp.get("component_name"),
                "role": comp.get("role"),
                "property_code": change.get("property_code"),
                "direction": direction,
                "delta_pct": delta,
                "unit": "wt.%",
                "from_mass_pct": round(old_mass, 3),
                "to_mass_pct": round(new_mass, 3),
                "max_pct": max_pct,
                "rationale": change.get("rationale") or "",
                "playbook_id": pb["id"],
                "playbook_version": pb["version"],
                "evidence_asset_key": asset.asset_key,
                "evidence_asset_version": asset.version_no,
                "evidence_ref_ids": [],
            }
            pb_changes.append(rec)
            pb_evidence.append((rec, {
                "asset": asset, "locator": locator, "quote": quote,
                "claim": (f"Playbook《{pb['title']}》（{pb['id']} v{pb['version']}）：{code} "
                          f"{'增加' if direction != 'decrease' else '减少'} {delta} wt.%；{change.get('rationale', '')}"),
                "confidence": "medium",
            }))
        if failed_reason:
            rejected.append(f"{pb['id']}: {failed_reason}")
            gaps.append({"dimension": "证据", "property_code": (pb.get("property_codes") or [None])[0],
                         "reason": f"{pb['title']} 未应用：{failed_reason}", "severity": "medium", "kind": "evidence"})
            continue
        # 提交该 Playbook 的配方变更
        state = trial
        for rec, req in pb_evidence:
            rec["change_index"] = len(changes)
            changes.append(rec)
            change_evidence.append({
                "change_index": rec["change_index"],
                **req,
            })
        applied_playbooks.append(pb)

    if not applied_playbooks:
        return {"ok": False, "reason": "无 Playbook 成功应用：" + ("；".join(rejected) if rejected else "无可适用优化路径"),
                "gaps": gaps, "rejected": rejected}

    # ---- 平衡基体组分，使合计 = 100%
    base_code = base_formula.base_polymer_code
    balance_key = None
    for key, comp in state.items():
        if comp.get("role") == "base_polymer" and key == base_code:
            balance_key = key
            break
    if balance_key is None:
        for key, comp in state.items():
            if comp.get("role") == "base_polymer":
                balance_key = key
                break
    if balance_key is None and base_code in state:
        balance_key = base_code
    if balance_key is None:
        return {"ok": False, "reason": "质量衡算失败：未找到可平衡的基体（base_polymer）组分", "gaps": gaps, "rejected": rejected}
    others_total = sum(float(c["mass_pct"]) for k, c in state.items() if k != balance_key)
    new_base_mass = round(100.0 - others_total, 4)
    base_comp = state[balance_key]
    if new_base_mass < 0:
        return {"ok": False, "reason": f"质量衡算失败：非基体组分合计 {round(others_total, 3)}% 超过 100%，基体质量分数将为负",
                "gaps": gaps, "rejected": rejected}
    if base_comp.get("min_pct") is not None and new_base_mass < float(base_comp["min_pct"]) - 1e-6:
        return {"ok": False, "reason": f"质量衡算失败：基体 {balance_key} 需降至 {round(new_base_mass, 3)}%，低于下限 {base_comp['min_pct']}%",
                "gaps": gaps, "rejected": rejected}
    if base_comp.get("max_pct") is not None and new_base_mass > float(base_comp["max_pct"]) + 1e-6:
        return {"ok": False, "reason": f"质量衡算失败：基体 {balance_key} 需升至 {round(new_base_mass, 3)}%，超过上限 {base_comp['max_pct']}%",
                "gaps": gaps, "rejected": rejected}
    old_base_mass = float(base_comp["mass_pct"])
    base_comp["mass_pct"] = round(new_base_mass, 3)
    if abs(old_base_mass - new_base_mass) > 1e-9:
        changes.append({
            "change_index": len(changes),
            "change_scope": "formula",
            "change_type": "base_balance",
            "component_code": balance_key,
            "component_name": base_comp.get("component_name"),
            "role": base_comp.get("role"),
            "property_code": None,
            "direction": "decrease" if new_base_mass < old_base_mass else "increase",
            "delta_pct": round(abs(new_base_mass - old_base_mass), 3),
            "unit": "wt.%",
            "from_mass_pct": round(old_base_mass, 3),
            "to_mass_pct": round(new_base_mass, 3),
            "max_pct": base_comp.get("max_pct"),
            "rationale": "自动平衡基体比例，使配方质量分数合计为 100%（基体标识不变）",
            "playbook_id": None,
            "playbook_version": None,
            "evidence_asset_key": None,
            "evidence_ref_ids": [],
        })

    # 重新按汇总合计并做最终舍入
    components_out: list[dict[str, Any]] = []
    for key in state:
        comp = state[key]
        mass = round(float(comp["mass_pct"]), 3)
        comp["mass_pct"] = mass
        components_out.append({
            "component_code": comp["component_code"],
            "component_name": comp.get("component_name") or comp["component_code"],
            "role": comp.get("role") or "other",
            "mass_pct": mass,
            "min_pct": comp.get("min_pct"),
            "max_pct": comp.get("max_pct"),
            "tolerance_pct": comp.get("tolerance_pct"),
            "add_stage": comp.get("add_stage") or "",
            "supplier_code": comp.get("supplier_code") or "",
            "unit_cost_per_kg": comp.get("unit_cost_per_kg"),
            "price_currency": comp.get("price_currency") or "CNY",
            "price_valid_until": comp.get("price_valid_until"),
            "source": comp.get("source") or "",
            "evidence_asset_id": comp.get("evidence_asset_id"),
            "notes": comp.get("notes") or "",
            "old_mass_pct": round(float(initial_state.get(key, {}).get("mass_pct", comp.get("_old_mass_pct", 0.0)) or 0.0), 3),
        })
    total = round(sum(c["mass_pct"] for c in components_out), 3)

    # 下一版本号在持久化时计算；spec 中仅保存公式代码与目标版本规划
    spec: dict[str, Any] = {
        "base_formula_id": base_formula.id,
        "base_formula_version_no": base_formula.version_no,
        "base_formula_code": base_formula.formula_code,
        "formula_code": base_formula.formula_code,
        "version_no": None,
        "name": f"{base_formula.name or product.name}（R2 同基体优化草案）",
        "purpose": "R2 同基体优化草案：" + "、".join(pb["title"] for pb in applied_playbooks),
        "base_polymer_code": base_formula.base_polymer_code,
        "base_polymer_id": base_formula.base_polymer_id,
        "product_id": product.id,
        "source": "R2-optimizer",
        "status": "draft",
        "total_pct": total,
        "components": components_out,
    }
    errors = validate_formula_spec(spec, base_formula=base_formula, product=product)
    if errors:
        return {"ok": False, "reason": "质量衡算/基体锁定校验失败：" + "；".join(errors), "gaps": gaps, "rejected": rejected}

    # ---- 工艺窗口克隆与 Playbook 工艺调整
    process_spec: dict[str, Any] | None = None
    process_requests: list[dict[str, Any]] = []
    base_group_id, base_rows = find_base_process_group(db, product)
    process_asset_used = None
    if base_group_id and base_rows:
        rows_out: list[dict[str, Any]] = []
        for r in base_rows:
            rows_out.append({
                "stage": r.stage,
                "param_code": r.param_code,
                "param_name": r.param_name,
                "min_val": float(r.min_val) if r.min_val is not None else None,
                "typ_val": float(r.typ_val) if r.typ_val is not None else None,
                "max_val": float(r.max_val) if r.max_val is not None else None,
                "unit": r.unit or "",
                "condition_json": r.condition_json or {},
                "applicability_json": r.applicability_json or {},
                "risk_notes": r.risk_notes or "",
                "source_asset_id": r.source_asset_id,
                "status": "draft",
                "version_no": (r.version_no or 1),
            })
        for pb in applied_playbooks:
            for pchg in pb.get("process_changes") or []:
                keys = pchg.get("evidence_asset_keys") or [pchg.get("evidence_asset_key", "")]
                asset = ev.resolve_process_asset(db, product, keys, today=day)
                if asset is None:
                    gaps.append({"dimension": "工艺", "property_code": pchg.get("property_code"),
                                 "reason": f"{pb['title']} 工艺调整依据缺失，未应用：{pchg.get('rationale', '')}",
                                 "severity": "low", "kind": "process"})
                    continue
                locator, quote = ev.build_quote(db, asset, pchg.get("keywords") or ["工艺", "注塑"],
                                                allow_first=True, quote_cache=cache)
                if not locator or not quote:
                    gaps.append({"dimension": "工艺", "property_code": pchg.get("property_code"),
                                 "reason": f"{pb['title']} 未在工艺资料中定位到支持片段，未应用工艺调整",
                                 "severity": "low", "kind": "process"})
                    continue
                target = None
                for row in rows_out:
                    if _row_matches_plain(row, pchg.get("match") or {}):
                        target = row
                        break
                if target is None:
                    gaps.append({"dimension": "工艺", "property_code": pchg.get("property_code"),
                                 "reason": f"工艺窗口未包含匹配参数（{pchg.get('match')}），未应用：{pchg.get('rationale', '')}",
                                 "severity": "low", "kind": "process"})
                    continue
                old_vals = {"min": target["min_val"], "typ": target["typ_val"], "max": target["max_val"]}
                new_vals = {
                    "min": _apply_process_delta(old_vals["min"], pchg.get("delta") or 0.0),
                    "typ": _apply_process_delta(old_vals["typ"], pchg.get("delta") or 0.0),
                    "max": _apply_process_delta(old_vals["max"], pchg.get("delta") or 0.0),
                }
                vals = [v for v in (new_vals["min"], new_vals["typ"], new_vals["max"]) if v is not None]
                invalid = False
                if new_vals["min"] is not None and new_vals["typ"] is not None and new_vals["min"] > new_vals["typ"] + 1e-9:
                    invalid = True
                if new_vals["typ"] is not None and new_vals["max"] is not None and new_vals["typ"] > new_vals["max"] + 1e-9:
                    invalid = True
                if new_vals["min"] is not None and new_vals["max"] is not None and new_vals["min"] > new_vals["max"] + 1e-9:
                    invalid = True
                if any(v < 0 for v in vals if v is not None):
                    invalid = True
                if invalid:
                    gaps.append({"dimension": "工艺", "property_code": pchg.get("property_code"),
                                 "reason": f"工艺调整后 min≤typ≤max 校验失败，未应用：{pchg.get('rationale', '')}",
                                 "severity": "low", "kind": "process"})
                    continue
                target["min_val"], target["typ_val"], target["max_val"] = new_vals["min"], new_vals["typ"], new_vals["max"]
                rec = {
                    "change_index": len(changes),
                    "change_scope": "process",
                    "change_type": "process_adjustment",
                    "component_code": None,
                    "component_name": None,
                    "role": None,
                    "property_code": pchg.get("property_code"),
                    "stage": target["stage"],
                    "param_code": target["param_code"],
                    "param_name": target["param_name"],
                    "unit": target["unit"],
                    "direction": pchg.get("direction") or "increase",
                    "delta": pchg.get("delta"),
                    "from": old_vals,
                    "to": new_vals,
                    "rationale": pchg.get("rationale") or "",
                    "playbook_id": pb["id"],
                    "playbook_version": pb["version"],
                    "evidence_asset_key": asset.asset_key,
                    "evidence_asset_version": asset.version_no,
                    "evidence_ref_ids": [],
                }
                changes.append(rec)
                change_evidence.append({
                    "change_index": rec["change_index"],
                    "asset": asset,
                    "locator": locator,
                    "quote": quote,
                    "claim": (f"Playbook《{pb['title']}》（{pb['id']} v{pb['version']}）工艺调整："
                              f"{target['stage']} / {target['param_name']}（{target['param_code']}）"
                              f"由 {old_vals} 调整为 {new_vals}（{target['unit']}）；{pchg.get('rationale', '')}"),
                    "confidence": "medium",
                })
                process_asset_used = asset
        process_spec = {
            "base_window_group_id": base_group_id,
            "product_id": product.id,
            "window_group_id": None,
            "formula_version_id": None,
            "basis_formula_ref": "",
            "rows": rows_out,
            "status": "draft",
        }
        # 基准工艺窗口声明（若工艺变更已引用资产则复用，否则解析已发布工艺说明）
        claim_asset = process_asset_used or ev.resolve_process_asset(
            db, product, ["process-guide", "injection-process-guide"], today=day)
        if claim_asset is not None:
            locator, quote = ev.build_quote(
                db, claim_asset,
                ["注塑", "干燥", "料筒", "温度", "injection", "drying", "工艺"],
                allow_first=True, quote_cache=cache,
            )
            if locator and quote:
                process_requests.append({
                    "asset": claim_asset, "locator": locator, "quote": quote,
                    "claim": (f"候选工艺窗口克隆自已发布工艺窗口组 {base_group_id}（产品 {product.grade_code}，"
                              f"基于配方 {base_formula.formula_code} v{base_formula.version_no}）；"
                              "窗口参数带 min/typ/max 与单位，设备适配需工艺专家复核与试模验证。"),
                    "confidence": "medium", "kind": "process",
                })
            else:
                gaps.append({"dimension": "工艺", "property_code": None,
                             "reason": "工艺资料未定位到支持片段，工艺窗口仍沿用已发布窗口，需工艺专家复核",
                             "severity": "low", "kind": "process"})
        else:
            gaps.append({"dimension": "工艺", "property_code": None,
                         "reason": "未找到已发布工艺说明资产，工艺窗口沿用已发布窗口参数，依据待补证",
                         "severity": "low", "kind": "process"})
    else:
        gaps.append({"dimension": "工艺", "property_code": None,
                     "reason": "未找到已发布工艺窗口组，不编造工艺参数；需工艺专家补充并复核",
                     "severity": "medium", "kind": "process"})

    return {
        "ok": True,
        "formula_spec": spec,
        "process_spec": process_spec,
        "changes": changes,
        "change_evidence": change_evidence,
        "process_requests": process_requests,
        "gaps": gaps,
        "rejected": rejected,
        "applied_playbooks": applied_playbooks,
        "components_out": components_out,
        "base_formula": base_formula,
    }


def _row_matches_plain(row: dict[str, Any], rule: dict[str, Any]) -> bool:
    codes = rule.get("param_codes") or []
    if row.get("param_code") in codes:
        return True
    hay = f"{row.get('param_code') or ''} {row.get('param_name') or ''} {row.get('stage') or ''}".lower()
    for group in rule.get("keyword_groups") or []:
        if group and all(str(k).lower() in hay for k in group):
            return True
    return False
