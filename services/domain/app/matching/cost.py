"""成本估算：配方组分单价 × 单件用量 + 加工费，输出区间与完整假设披露。"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import SystemSetting

DEFAULT_COST_ASSUMPTIONS = {
    "processing_cost_per_piece": 3.2,
    "scrap_rate": 0.03,
    "tax_rate": 0.13,
    "price_volatility": 0.12,
}

DISCLAIMER = "成本为演示估算，不构成供应商报价、承诺价或保证价；实际成本以询价与试产核算为准。"


def _load_cost_settings(db: Session | None, tenant_id: str) -> dict[str, float]:
    out = dict(DEFAULT_COST_ASSUMPTIONS)
    if db is None:
        return out
    try:
        row = db.scalar(
            select(SystemSetting).where(
                SystemSetting.tenant_id == tenant_id,
                SystemSetting.group_name.in_(["cost", "cost_basis"]),
            ).limit(1)
        )
    except Exception:
        row = None
    if row and isinstance(row.settings_json, dict):
        for key in out:
            try:
                if row.settings_json.get(key) is not None:
                    out[key] = float(row.settings_json[key])
            except (TypeError, ValueError):
                continue
    return out


def _profile_cost_constraint(profile: dict[str, Any]) -> dict[str, Any]:
    for c in profile.get("constraints") or []:
        if isinstance(c, dict) and c.get("property_code") == "cost":
            return c
    return {}


def _is_price_valid(price: float | None, valid_until: date | None, day: date) -> bool:
    if price is None:
        return False
    if valid_until is not None:
        if isinstance(valid_until, datetime):
            valid_until = valid_until.date()
        if valid_until < day:
            return False
    return True


def estimate_candidate_cost(db: Session | None, *, product, profile: dict[str, Any],
                            components: list[dict[str, Any]], today: date | None = None) -> dict[str, Any]:
    """返回 {min,max,mid,currency,tax_included,basis,gaps,price_volatility,missing_price_codes}。

    - 有效单价：unit_cost_per_kg 非空且价格有效期未过；
    - 部分缺价/过期：扩大区间并标注假设；
    - 全部缺价或无单件重量：mid/min/max 返回 None，并给出待报价/无法估算缺口。
    """
    day = today or datetime.now(timezone.utc).date()
    tenant_id = getattr(product, "tenant_id", "tenant_demo")
    settings = _load_cost_settings(db, tenant_id)
    processing = float(settings["processing_cost_per_piece"])
    scrap_rate = float(settings["scrap_rate"])
    vol = float(settings["price_volatility"])
    cost_constraint = _profile_cost_constraint(profile)
    condition = cost_constraint.get("condition") if isinstance(cost_constraint.get("condition"), dict) else {}
    tax_included = bool(condition.get("tax_included", True))
    include_mold = bool(condition.get("include_mold_amortization", False))
    region = condition.get("region") or "中国大陆（演示假设）"

    weight_raw = profile.get("part_weight_g")
    try:
        part_weight = float(weight_raw) if weight_raw is not None else 0.0
    except (TypeError, ValueError):
        part_weight = 0.0
    annual_volume = profile.get("annual_volume")

    gaps: list[dict[str, Any]] = []
    warnings: list[str] = []
    breakdown: list[dict[str, Any]] = []
    price_sources: list[dict[str, Any]] = []
    missing_codes: list[str] = []
    expired_codes: list[str] = []
    known_material = 0.0
    price_validity: list[date] = []

    for comp in components:
        code = comp.get("component_code") or ""
        name = comp.get("component_name") or code
        try:
            mass = float(comp.get("mass_pct") or 0.0)
        except (TypeError, ValueError):
            mass = 0.0
        price_raw = comp.get("unit_cost_per_kg")
        try:
            price = float(price_raw) if price_raw is not None else None
        except (TypeError, ValueError):
            price = None
        valid_until = comp.get("price_valid_until")
        if isinstance(valid_until, datetime):
            valid_until = valid_until.date()
        if isinstance(valid_until, str):
            try:
                valid_until = date.fromisoformat(valid_until[:10])
            except ValueError:
                valid_until = None
        status = "valid"
        if price is None:
            status = "missing"
            missing_codes.append(code)
        elif not _is_price_valid(price, valid_until, day):
            status = "expired"
            expired_codes.append(code)
        if valid_until is not None:
            price_validity.append(valid_until)
        cost_piece = None
        if status == "valid" and part_weight > 0:
            cost_piece = round(mass / 100.0 * price * part_weight / 1000.0, 4)  # type: ignore[operator]
            known_material += cost_piece
        breakdown.append({
            "component_code": code,
            "component_name": name,
            "mass_pct": round(mass, 3),
            "price_per_kg": price,
            "currency": comp.get("price_currency") or "CNY",
            "price_valid_until": valid_until.isoformat() if valid_until else None,
            "price_status": status,
            "cost_per_piece": cost_piece,
            "source": comp.get("source") or "配方组分单价记录",
        })
        price_sources.append({
            "component_code": code,
            "source": comp.get("source") or "配方组分单价记录",
            "price_per_kg": price,
            "price_valid_until": valid_until.isoformat() if valid_until else None,
            "status": status,
        })

    assumptions: list[str] = [
        f"材料成本 = Σ(质量分数/100 × 组分含税单价 CNY/kg) × 单件重量 {part_weight if part_weight > 0 else '（缺失）'} g ÷ 1000",
        f"加工费按 {processing} 元/件（演示假设，含能耗、人工与设备折旧的简化估算）",
        f"损耗/良率按 {round(scrap_rate * 100, 2)}% 计入材料有效用量",
        f"含税口径：{'含税' if tax_included else '未税'}（组分单价视为含税演示价，税率 {round(float(settings['tax_rate']) * 100, 2)}% 已内含不重复加计）",
        f"模具/加工摊销：{'计入' if include_mold else '不计入'}",
        f"年产量假设：{annual_volume if annual_volume is not None else '未提供'} 件/年",
        f"价格时点：{day.isoformat()}；地区：{region}",
        "未计入运费、最小起订量、汇率波动与供应商阶梯价；实际价格以询价为准",
        DISCLAIMER,
    ]

    basis: dict[str, Any] = {
        "currency": "CNY",
        "tax_included": tax_included,
        "include_mold_amortization": include_mold,
        "part_weight_g": part_weight if part_weight > 0 else None,
        "annual_volume": annual_volume,
        "processing_cost_per_piece": processing,
        "scrap_rate": scrap_rate,
        "tax_rate": settings["tax_rate"],
        "price_volatility": vol,
        "price_timestamp": day.isoformat(),
        "region": region,
        "material_cost_per_piece": None,
        "processing_cost_per_piece": processing,
        "breakdown": breakdown,
        "price_sources": price_sources,
        "assumptions": assumptions,
        "is_estimate": True,
        "disclaimer": DISCLAIMER,
        "missing_price_codes": missing_codes,
        "expired_price_codes": expired_codes,
    }

    if part_weight <= 0:
        gap = {
            "kind": "cost", "severity": "medium", "dimension": "成本",
            "reason": "缺少单件重量 part_weight_g，无法估算单件成本（待补充后重算）",
        }
        gaps.append(gap)
        basis["assumptions"].append("缺少 part_weight_g，成本无法估算")
        return {
            "min": None, "max": None, "mid": None, "currency": "CNY", "tax_included": tax_included,
            "basis": basis, "gaps": gaps, "price_volatility": vol, "missing_price_codes": missing_codes,
            "status": "unavailable",
        }

    if not price_sources or all((ps["status"] != "valid") for ps in price_sources):
        gap = {
            "kind": "cost", "severity": "medium", "dimension": "成本",
            "reason": "待报价/无法估算：所有组分均缺少有效单价（缺失或已过期），不编造单点成本",
        }
        gaps.append(gap)
        basis["assumptions"].append("所有组分价格缺失/过期，待询价后重算")
        return {
            "min": None, "max": None, "mid": None, "currency": "CNY", "tax_included": tax_included,
            "basis": basis, "gaps": gaps, "price_volatility": vol, "missing_price_codes": missing_codes,
            "status": "unavailable",
        }

    if missing_codes or expired_codes:
        vol_eff = vol * 1.5
        widened = True
        detail_bits = []
        if missing_codes:
            detail_bits.append("缺少价格：" + "、".join(sorted(set(missing_codes))))
        if expired_codes:
            detail_bits.append("价格已过期：" + "、".join(sorted(set(expired_codes))))
        gap = {
            "kind": "cost", "severity": "medium", "dimension": "成本",
            "reason": "部分组分" + "；".join(detail_bits) + "，成本区间已扩大并标注假设（待询价更新）",
        }
        gaps.append(gap)
        assumptions.append("部分组分价格缺失/过期：其材料成本按 0 暂不计入，区间上浮系数由 "
                           f"{vol} 扩大为 {round(vol_eff, 3)}；待询价后重算")
        basis["assumptions"] = assumptions
    else:
        vol_eff = vol
        widened = False

    material_adj = known_material / (1.0 - scrap_rate) if scrap_rate < 1 else known_material
    mid = material_adj + processing
    low = material_adj * (1.0 - vol_eff) + processing
    high = material_adj * (1.0 + vol_eff) + processing
    if low > mid:
        low = mid
    if high < mid:
        high = mid
    basis["material_cost_per_piece"] = round(material_adj, 2)
    basis["material_cost_raw"] = round(known_material, 2)
    basis["widened_range"] = widened
    basis["price_validity_until"] = min(price_validity).isoformat() if price_validity else None

    return {
        "min": round(low, 2),
        "max": round(high, 2),
        "mid": round(mid, 2),
        "currency": "CNY",
        "tax_included": tax_included,
        "basis": basis,
        "gaps": gaps,
        "price_volatility": vol_eff,
        "missing_price_codes": missing_codes,
        "status": "estimated" if not (missing_codes or expired_codes) else "estimated_with_assumptions",
    }


def cost_from_product(product) -> dict[str, Any] | None:
    """R1 现有产品：使用产品目录中的成本区间（不重新计算）。"""
    cmin = getattr(product, "cost_min", None)
    cmax = getattr(product, "cost_max", None)
    if cmin is None and cmax is None:
        return None
    lo = float(cmin) if cmin is not None else float(cmax)  # type: ignore[arg-type]
    hi = float(cmax) if cmax is not None else float(cmin)  # type: ignore[arg-type]
    mid = (lo + hi) / 2.0
    currency = getattr(product, "cost_currency", "CNY") or "CNY"
    basis = {
        "currency": currency,
        "source": "产品目录成本区间",
        "product_cost_basis": getattr(product, "cost_basis", "") or "",
        "assumptions": [
            "成本来自产品目录中登记的参考成本区间（演示估算），未按本需求单件重量重新核算",
            "含税口径、是否含模具摊销、运费与最小起订量以供应商报价为准",
            DISCLAIMER,
        ],
        "is_estimate": True,
        "disclaimer": DISCLAIMER,
    }
    return {"min": round(lo, 2), "max": round(hi, 2), "mid": round(mid, 2), "currency": currency,
            "tax_included": None, "basis": basis, "gaps": [], "status": "product_reference"}
