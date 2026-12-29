"""方案服务：匹配预览、方案版本生成、详情序列化、G1/G2 门禁、封存、批注与版本差异。"""
from __future__ import annotations

import copy
import uuid
from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import UserContext, user_can
from ..constants import (
    ASSET_TYPE_LABELS,
    FEEDBACK_CATEGORIES,
    FEEDBACK_LABELS,
    REQ_AWAITING_CONFIRM,
    REQ_DELIVERED,
    REQ_MATCHING,
    REQ_NEEDS_EVIDENCE,
    REQ_OPTIMIZING,
    REQ_RESEARCHING,
    REQUIREMENT_STATUS_LABELS,
    SCHEME_AWAITING_G1,
    SCHEME_AWAITING_G2,
    SCHEME_DRAFT,
    SCHEME_REJECTED,
    SCHEME_SEALED,
    SCHEME_STATUS_LABELS,
    SCHEME_SUPERSEDED,
    ROLE_VIEWER,
)
from ..context import get_trace_id
from ..errors import AppError, forbidden, not_found
from ..matching import engine, evidence as ev, optimizer
from ..matching.playbooks import PLAYBOOK_VERSION
from ..models import (
    AgentRun,
    Annotation,
    Approval,
    CostEstimate,
    Customer,
    EvidenceRef,
    Feedback,
    FormulaComponent,
    FormulaVersion,
    KnowledgeAsset,
    ProcessWindow,
    Product,
    Requirement,
    RequirementBaseline,
    Scheme,
    SchemeCandidate,
    ToolRun,
    User,
)
from ..reports.renderer import TEMPLATE_VERSION
from ..security import new_access_key
from . import reports as reports_svc
from .audit import record_approval, write_audit

SCHEME_VERSION_LABEL = lambda v: f"v{int(v)}.0"  # noqa: E731


class _PersistFailure(Exception):
    pass


# --------------------------------------------------------------------------- basic helpers
def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _date_iso(d: date | None) -> str | None:
    if d is None:
        return None
    if isinstance(d, datetime):
        return d.date().isoformat()
    return d.isoformat()


def _parse_date(value: Any) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _strip_private(value: Any) -> Any:
    """递归移除内部字段（下划线开头），保证可 JSON 序列化。"""
    if isinstance(value, dict):
        return {k: _strip_private(v) for k, v in value.items() if not str(k).startswith("_")}
    if isinstance(value, (list, tuple)):
        return [_strip_private(v) for v in value]
    if isinstance(value, (datetime, date)):
        return _iso(value) if isinstance(value, datetime) else value.isoformat()
    return value


def _user_name(db: Session, user_id: str | None) -> str | None:
    if not user_id:
        return None
    user = db.get(User, user_id)
    return user.name if user else user_id


def get_requirement_for_actor(db: Session, requirement_id: str, actor: UserContext) -> Requirement:
    req = db.get(Requirement, requirement_id)
    if req is None or req.tenant_id != actor.tenant_id:
        raise not_found("需求", requirement_id)
    return req


def get_scheme_for_actor(db: Session, scheme_id: str, actor: UserContext) -> Scheme:
    scheme = db.get(Scheme, scheme_id)
    if scheme is None or scheme.tenant_id != actor.tenant_id:
        raise not_found("方案", scheme_id)
    return scheme


def _active_baseline(db: Session, requirement: Requirement) -> RequirementBaseline | None:
    if requirement.current_baseline_id:
        b = db.get(RequirementBaseline, requirement.current_baseline_id)
        if b is not None and b.requirement_id == requirement.id and b.is_current:
            return b
    return db.scalar(
        select(RequirementBaseline).where(
            RequirementBaseline.requirement_id == requirement.id,
            RequirementBaseline.is_current == True,  # noqa: E712
        ).order_by(RequirementBaseline.version_no.desc()).limit(1)
    )


def require_ready_baseline(db: Session, requirement: Requirement) -> RequirementBaseline:
    """G0 门禁：必须存在已确认且含可判定约束的基线。"""
    baseline = _active_baseline(db, requirement)
    if baseline is None:
        raise AppError(
            409, "G0_REQUIRED", "需先确认 G0 需求基线，才能进行产品匹配或生成方案",
            "requirement has no confirmed G0 baseline",
            errors=[{"field": "baseline", "reason": "G0 基线未确认"}],
        )
    profile = baseline.profile_json or {}
    constraints = [c for c in (profile.get("constraints") or []) if isinstance(c, dict) and c.get("property_code")]
    if not constraints:
        raise AppError(
            409, "G0_REQUIRED", "需求基线尚未包含可判定的约束，请先完成澄清并确认 G0",
            "baseline has no judgeable constraints",
            errors=[{"field": "constraints", "reason": "基线缺少可判定的约束"}],
        )
    return baseline


def _can_feedback(actor: UserContext) -> bool:
    return user_can(actor, "feedback.write") or user_can(actor, "requirements.feedback")


def _can_annotate(actor: UserContext) -> bool:
    return actor.role != ROLE_VIEWER


# --------------------------------------------------------------------------- run ledger
def _write_agent_run(db: Session, *, actor: UserContext, requirement: Requirement, scheme_id: str | None,
                     result: engine.EngineResult, run_type: str, status: str, started: datetime,
                     source: str = "api", baseline_id: str | None = None, error: str = "",
                     input_note: str = "") -> AgentRun:
    finished = _utcnow()
    duration_ms = max(0, int((finished - started).total_seconds() * 1000))
    candidates = result.candidates
    input_summary = (
        f"requirement={requirement.code}; baseline={baseline_id or requirement.current_baseline_id or '—'}; "
        f"source={source}; candidates_hint={len(candidates)}; {input_note}"
    ).strip()
    output_summary = (
        f"route={result.route_code}; candidates={len(candidates)}; evaluated_products={result.evaluated_products}; "
        f"needs_authorization={result.needs_authorization}; no_go={result.no_go}; "
        f"reason={result.route_reason[:400]}"
    )
    run = AgentRun(
        tenant_id=actor.tenant_id, requirement_id=requirement.id, scheme_id=scheme_id,
        run_type=run_type, agent_name="matcher_optimizer", status=status, mode="guided",
        input_summary=input_summary[:2000], output_summary=output_summary[:4000],
        agent_versions_json={"engine": result.engine_version, "agent": "guided-deterministic"},
        skill_versions_json={"playbooks": result.playbook_version, "playbook_version": PLAYBOOK_VERSION},
        model_info_json={"mode": "guided", "llm_used": False, "note": "确定性引导式引擎；未调用外部模型"},
        trace_id=get_trace_id(), error=(error or "")[:2000], started_at=started, finished_at=finished,
        duration_ms=duration_ms, created_by=actor.id,
    )
    db.add(run)
    db.flush()
    n_constraints = len(result.candidates[0]["coverage_matrix"]) if candidates else 0
    tools: list[tuple[str, dict[str, Any], dict[str, Any]]] = [
        ("property.compare_normalized", {"constraints": n_constraints, "products": result.evaluated_products},
         {"route": result.route_code, "evaluated_products": result.evaluated_products}),
        ("catalog.match", {"pool": "published+valid+application_tags", "route_order": ["R1", "R2", "R3"]},
         {"candidates": len(candidates), "route": result.route_code}),
    ]
    if any(c.get("route_code") == "R2" for c in candidates):
        tools.append(("formula.check", {"rule": "mass_balance_100±tolerance + base_polymer_lock"},
                      {"candidates": sum(1 for c in candidates if c.get("route_code") == "R2"), "passed": True}))
    if any(c.get("cost") for c in candidates):
        tools.append(("cost.estimate", {"method": "material+processing with disclosed assumptions"},
                      {"candidates": sum(1 for c in candidates if c.get("cost"))}))
    tools.append(("evidence.verify", {"policy": "published+valid asset + located snippet"},
                  {"evidence_refs": sum(len(c.get("evidence_requests") or []) for c in candidates)}))
    for name, args, res in tools:
        db.add(ToolRun(run_id=run.id, tool_name=name, arguments_summary=args, result_summary=res,
                       status="succeeded", duration_ms=0))
    db.flush()
    return run


# --------------------------------------------------------------------------- preview
def preview_matches(db: Session, *, actor: UserContext, requirement_id: str,
                    payload: dict[str, Any] | None = None) -> dict[str, Any]:
    """运行确定性匹配引擎并返回预览；不创建方案/版本，仅写审计与运行账本。"""
    requirement = get_requirement_for_actor(db, requirement_id, actor)
    baseline = require_ready_baseline(db, requirement)
    profile = baseline.profile_json or {}
    payload = payload or {}
    started = _utcnow()
    result = engine.run_match_engine(
        db, tenant_id=actor.tenant_id, profile=profile,
        authorize_external=bool(payload.get("authorize_external")) or bool(profile.get("external_exploration_authorized")),
        preferred_product_id=payload.get("preferred_product_id"),
        force_route=payload.get("force_route"),
    )
    out = engine.preview_payload(result)
    out["requirement_id"] = requirement.id
    out["baseline_id"] = baseline.id
    out["baseline_version_no"] = baseline.version_no
    _write_agent_run(db, actor=actor, requirement=requirement, scheme_id=None, result=result,
                     run_type="matcher_preview", status="succeeded", started=started, source="api",
                     baseline_id=baseline.id,
                     input_note=(f"force_route={payload.get('force_route')}; preferred={payload.get('preferred_product_id')}; "
                                 f"authorize_external={payload.get('authorize_external')}"))
    write_audit(
        db, actor=actor, action="requirement.match_preview", object_type="requirement", object_id=requirement.id,
        summary=f"匹配预览：{result.route_code}，{len(result.candidates)} 个候选",
        detail={"route_code": result.route_code, "candidates": len(result.candidates),
                "needs_authorization": result.needs_authorization, "no_go": result.no_go,
                "evaluated_products": result.evaluated_products, "engine_version": result.engine_version},
    )
    db.commit()
    return out


# --------------------------------------------------------------------------- failure helpers
def _fail_no_candidates(db: Session, *, actor: UserContext, requirement: Requirement,
                        result: engine.EngineResult, reason: str, commit: bool, raise_on_failure: bool,
                        source: str, baseline_id: str | None, started: datetime) -> dict[str, Any]:
    requirement.status = REQ_NEEDS_EVIDENCE
    requirement.route_code = result.route_code
    requirement.error_message = reason
    if (requirement.progress or 0) >= 60:
        requirement.progress = 60
    else:
        requirement.progress = max(requirement.progress or 0, 40)
    _write_agent_run(db, actor=actor, requirement=requirement, scheme_id=None, result=result,
                     run_type="matcher_optimizer", status="needs_evidence", started=started, source=source,
                     baseline_id=baseline_id, error=reason)
    write_audit(
        db, actor=actor, action="scheme.generate_blocked", object_type="requirement", object_id=requirement.id,
        result="failure", summary="证据不足或候选校验未通过，未生成方案版本",
        detail={"route_code": result.route_code, "reason": reason, "source": source},
    )
    if commit:
        db.commit()
    if raise_on_failure:
        raise AppError(
            422, "EVIDENCE_INSUFFICIENT", "证据不足或候选未通过质量衡算，未生成方案版本；需求已标记为待补证",
            reason, errors=[{"route_code": result.route_code, "reason": reason}], title="证据不足",
        )
    return {"ok": False, "code": "EVIDENCE_INSUFFICIENT", "http_status": 422,
            "message": "证据不足或候选未通过质量衡算，未生成方案版本",
            "detail": reason, "result": result, "requirement_status": requirement.status, "new_scheme_id": None}


# --------------------------------------------------------------------------- create scheme
def create_scheme_version(db: Session, *, actor: UserContext, requirement: Requirement,
                          baseline: RequirementBaseline, authorize_external: bool = False,
                          preferred_product_id: str | None = None, force_route: str | None = None,
                          parent_scheme_id: str | None = None, source: str = "api",
                          commit: bool = True, raise_on_failure: bool = True) -> dict[str, Any]:
    """生成方案版本（max+1）、候选、配方/工艺、证据、成本与草案报告。

    失败时不留半成品方案：R3 未授权 → 409（不改需求）；无候选/质量衡算失败 → 422 + 需求 needs_evidence。
    """
    started = _utcnow()
    profile = baseline.profile_json or {}
    result = engine.run_match_engine(
        db, tenant_id=actor.tenant_id, profile=profile, authorize_external=authorize_external,
        preferred_product_id=preferred_product_id, force_route=force_route,
    )
    existing = db.scalars(
        select(Scheme).where(Scheme.requirement_id == requirement.id).order_by(Scheme.version_no)
    ).all()
    latest = existing[-1] if existing else None
    next_version = (int(latest.version_no) + 1) if latest else 1
    parent = latest
    if parent_scheme_id:
        p = db.get(Scheme, parent_scheme_id)
        if p is None or p.requirement_id != requirement.id or p.tenant_id != actor.tenant_id:
            raise AppError(422, "VALIDATION_ERROR", "parent_scheme_id 无效",
                           errors=[{"field": "parent_scheme_id", "reason": "父方案不存在或不属于该需求"}])
        parent = p
    parent_id = parent.id if parent is not None else None

    # ---- R3 未授权：不建版本、不改需求；仅审计与运行账本
    if result.needs_authorization and result.route_code == "R3":
        _write_agent_run(db, actor=actor, requirement=requirement, scheme_id=None, result=result,
                         run_type="matcher_optimizer", status="blocked", started=started, source=source,
                         baseline_id=baseline.id, error=result.route_reason,
                         input_note=f"force_route={force_route}; authorize_external={authorize_external}")
        write_audit(
            db, actor=actor, action="scheme.generate_blocked", object_type="requirement", object_id=requirement.id,
            result="blocked", summary="R3 库外探索未授权，未生成方案版本",
            detail={"route_code": "R3", "reason": result.route_reason, "source": source},
        )
        if commit:
            db.commit()
        if raise_on_failure:
            raise AppError(
                409, "EXTERNAL_AUTHORIZATION_REQUIRED", "进入 R3 库外探索需用户明确授权",
                result.route_reason,
                errors=[{"field": "authorize_external", "route_code": "R3", "reason": result.route_reason}],
                title="需授权库外探索",
            )
        return {"ok": False, "code": "EXTERNAL_AUTHORIZATION_REQUIRED", "http_status": 409,
                "message": "进入 R3 库外探索需用户明确授权", "detail": result.route_reason,
                "result": result, "requirement_status": requirement.status, "new_scheme_id": None}

    if not result.candidates:
        return _fail_no_candidates(db, actor=actor, requirement=requirement, result=result,
                                   reason=result.route_reason, commit=commit, raise_on_failure=raise_on_failure,
                                   source=source, baseline_id=baseline.id, started=started)

    # ---- 持久化（SAVEPOINT；失败不污染调用方事务/反馈记录）
    savepoint = db.begin_nested()
    scheme: Scheme | None = None
    try:
        scheme = Scheme(
            tenant_id=requirement.tenant_id, requirement_id=requirement.id, baseline_id=baseline.id,
            parent_scheme_id=parent_id, version_no=next_version, status=SCHEME_AWAITING_G1,
            route_code=result.route_code, confidence=result.candidates[0].get("confidence") or "medium",
            summary=result.route_reason, report_template_version=TEMPLATE_VERSION,
            report_access_key=new_access_key(), is_demo=False, created_by=actor.id,
        )
        db.add(scheme)
        db.flush()
        created = 0
        for idx, cand in enumerate(result.candidates):
            identity = cand.get("_identity") or {}
            product: Product | None = identity.get("product")
            formula: FormulaVersion | None = None
            if cand["route_code"] == "R2":
                spec = cand.get("formula_spec")
                base_formula = db.get(FormulaVersion, spec["base_formula_id"]) if spec else None
                errors = optimizer.validate_formula_spec(spec, base_formula=base_formula, product=product) \
                    if (spec and base_formula is not None and product is not None) else ["缺少配方规格/基础配方/产品"]
                if errors:
                    raise _PersistFailure("；".join(errors))
                max_ver = db.scalar(
                    select(func.max(FormulaVersion.version_no)).where(FormulaVersion.formula_code == spec["formula_code"])
                ) or 0
                formula = FormulaVersion(
                    tenant_id=requirement.tenant_id, product_id=product.id, formula_code=spec["formula_code"],
                    version_no=int(max_ver) + 1, name=spec.get("name") or "", purpose=spec.get("purpose") or "",
                    base_polymer_code=spec["base_polymer_code"], base_polymer_id=spec["base_polymer_id"],
                    source=spec.get("source") or "R2-optimizer", status="draft", total_pct=spec["total_pct"],
                    valid_from=None, valid_to=None, confidentiality="internal", is_demo=False, created_by=actor.id,
                )
                db.add(formula)
                db.flush()
                for comp in spec["components"]:
                    db.add(FormulaComponent(
                        formula_version_id=formula.id, component_code=comp["component_code"],
                        component_name=comp.get("component_name") or "", role=comp.get("role") or "other",
                        mass_pct=comp["mass_pct"], min_pct=comp.get("min_pct"), max_pct=comp.get("max_pct"),
                        tolerance_pct=comp.get("tolerance_pct"), add_stage=comp.get("add_stage") or "",
                        supplier_code=comp.get("supplier_code") or "", unit_cost_per_kg=comp.get("unit_cost_per_kg"),
                        price_currency=comp.get("price_currency") or "CNY", price_valid_until=comp.get("price_valid_until"),
                        source=comp.get("source") or "", evidence_asset_id=comp.get("evidence_asset_id"),
                        notes=comp.get("notes") or "",
                    ))
                db.flush()
            elif cand.get("formula_existing_id"):
                formula = db.get(FormulaVersion, cand["formula_existing_id"])

            process_group_id: str | None = None
            if cand["route_code"] == "R2" and cand.get("process_window_spec") and formula is not None and product is not None:
                ps = cand["process_window_spec"]
                process_group_id = str(uuid.uuid4())
                for row in ps["rows"]:
                    db.add(ProcessWindow(
                        tenant_id=requirement.tenant_id, window_group_id=process_group_id, product_id=product.id,
                        formula_version_id=formula.id,
                        basis_formula_ref=f"{formula.formula_code} v{formula.version_no}",
                        stage=row["stage"], param_code=row["param_code"], param_name=row["param_name"],
                        min_val=row.get("min_val"), typ_val=row.get("typ_val"), max_val=row.get("max_val"),
                        unit=row.get("unit") or "", condition_json=row.get("condition_json") or {},
                        applicability_json=row.get("applicability_json") or {},
                        risk_notes=row.get("risk_notes") or "", source_asset_id=row.get("source_asset_id"),
                        status="draft", version_no=1, is_demo=False, created_by=actor.id,
                    ))
                db.flush()
            elif cand["route_code"] == "R1" and cand.get("process_window_existing_group_id"):
                process_group_id = cand["process_window_existing_group_id"]

            cost = cand.get("cost") or None
            changes = _strip_private(copy.deepcopy(cand.get("changes") or []))
            key_gaps = _strip_private(cand.get("key_gaps") or [])
            sc = SchemeCandidate(
                tenant_id=requirement.tenant_id, scheme_id=scheme.id, rank_no=idx + 1,
                route_code=cand["route_code"], product_id=(product.id if product is not None else None),
                formula_version_id=(formula.id if formula is not None else None),
                process_window_id=process_group_id, title=cand["title"], summary=cand.get("summary") or "",
                match_score=float(cand.get("match_score") or 0), confidence=cand.get("confidence") or "medium",
                confidence_reasons_json=cand.get("confidence_reasons") or [],
                key_gaps_json=key_gaps, changes_json=[], mechanism_json=_strip_private(cand.get("mechanism") or {}),
                unchanged_constraints_json=cand.get("unchanged_constraints") or [],
                expected_effects_json=_strip_private(cand.get("expected_effects") or []),
                risks_json=cand.get("risks") or [], validation_plan_json=cand.get("validation_plan") or [],
                coverage_matrix_json=_strip_private(cand.get("coverage_matrix") or []),
                reasoning_summary=cand.get("reasoning_summary") or "",
                cost_min=(cost.get("min") if cost else None), cost_max=(cost.get("max") if cost else None),
                cost_mid=(cost.get("mid") if cost else None),
                cost_currency=((cost or {}).get("currency") or "CNY"),
                cost_basis_json=_strip_private((cost or {}).get("basis") or {}), is_demo=False,
            )
            db.add(sc)
            db.flush()

            for req in cand.get("evidence_requests") or []:
                row = EvidenceRef(
                    tenant_id=requirement.tenant_id, scheme_id=scheme.id, candidate_id=sc.id,
                    knowledge_asset_id=req.get("asset_id"), asset_version=req.get("asset_version"),
                    locator=req.get("locator") or "", claim=req.get("claim") or "",
                    evidence_level=req.get("evidence_level") or "C", confidence=req.get("confidence") or "medium",
                    quote=req.get("quote") or "", quote_hash=req.get("quote_hash") or "",
                    url=req.get("url") or "", captured_at=req.get("captured_at") or _utcnow(),
                    created_at=req.get("captured_at") or _utcnow(),
                )
                db.add(row)
                db.flush()
                ci = req.get("change_index")
                if ci is not None and 0 <= int(ci) < len(changes):
                    changes[int(ci)].setdefault("evidence_ref_ids", []).append({
                        "id": row.id, "asset_key": req.get("asset_key"),
                        "asset_version": req.get("asset_version"), "locator": req.get("locator"),
                    })
            sc.changes_json = changes

            if cost is not None:
                basis = cost.get("basis") or {}
                db.add(CostEstimate(
                    tenant_id=requirement.tenant_id, candidate_id=sc.id,
                    cost_min=cost.get("min"), cost_max=cost.get("max"), cost_mid=cost.get("mid"),
                    currency=cost.get("currency") or "CNY",
                    tax_included=bool(cost.get("tax_included")) if cost.get("tax_included") is not None else True,
                    assumptions_json={
                        "assumptions": basis.get("assumptions") or [],
                        "disclaimer": basis.get("disclaimer") or "",
                        "source": basis.get("source") or "estimate",
                        "price_timestamp": basis.get("price_timestamp"),
                    },
                    breakdown_json=_strip_private(basis.get("breakdown") or []),
                    price_sources_json=_strip_private(basis.get("price_sources") or []),
                    valid_until=_parse_date(basis.get("price_validity_until")),
                ))
                db.flush()
            created += 1

        if created == 0:
            raise _PersistFailure("全部候选未通过质量衡算/基体锁定校验")

        # 旧版本标记被替代（封存件保持 sealed 状态与内容不可变，只记录 superseded_by_id）
        if latest is not None and latest.id != scheme.id:
            latest.superseded_by_id = scheme.id
            if latest.status != SCHEME_SEALED:
                latest.status = SCHEME_SUPERSEDED
        if parent is not None and parent.id != (latest.id if latest is not None else None):
            if parent.superseded_by_id is None:
                parent.superseded_by_id = scheme.id

        requirement.route_code = result.route_code
        requirement.latest_scheme_id = scheme.id
        requirement.active_scheme_id = scheme.id
        requirement.current_baseline_id = baseline.id
        requirement.status = REQ_AWAITING_CONFIRM
        requirement.progress = 60
        requirement.error_message = ""
        db.flush()

        # 草案报告：基于同一方案版本数据对象渲染
        detail_for_report = serialize_scheme(db, scheme, actor)
        reports_svc.render_and_store(db, scheme, detail_for_report, kind="draft", generated_at=_utcnow())
        db.flush()

        _write_agent_run(db, actor=actor, requirement=requirement, scheme_id=scheme.id, result=result,
                         run_type="matcher_optimizer", status="succeeded", started=started, source=source,
                         baseline_id=baseline.id,
                         input_note=f"force_route={force_route}; preferred={preferred_product_id}; authorize_external={authorize_external}")
        write_audit(
            db, actor=actor, action="scheme.generated", object_type="scheme", object_id=scheme.id,
            object_version=SCHEME_VERSION_LABEL(scheme.version_no),
            summary=f"生成方案版本 {SCHEME_VERSION_LABEL(scheme.version_no)}（{result.route_code}，{created} 个候选）",
            detail={"route_code": result.route_code, "candidates": created, "baseline_id": baseline.id,
                    "parent_scheme_id": parent_id, "source": source, "report_hash": scheme.report_hash,
                    "superseded_scheme_id": (latest.id if latest is not None and latest.id != scheme.id else None)},
        )
        savepoint.commit()
    except _PersistFailure as exc:
        savepoint.rollback()
        scheme = None
        return _fail_no_candidates(
            db, actor=actor, requirement=requirement, result=result,
            reason=f"候选质量衡算/基体锁定校验失败，未生成方案：{exc}", commit=commit,
            raise_on_failure=raise_on_failure, source=source, baseline_id=baseline.id, started=started,
        )
    except AppError:
        savepoint.rollback()
        raise
    except Exception:
        savepoint.rollback()
        raise

    if commit:
        db.commit()
    detail = serialize_scheme(db, scheme, actor)
    return {"ok": True, "scheme_id": scheme.id, "scheme": scheme, "detail": detail, "result": result}


def create_scheme_from_api(db: Session, *, actor: UserContext, requirement_id: str,
                           payload: dict[str, Any] | None = None) -> dict[str, Any]:
    requirement = get_requirement_for_actor(db, requirement_id, actor)
    if requirement.archived_at is not None:
        raise AppError(409, "INVALID_STATE_TRANSITION", "需求已归档，不能生成方案", "requirement archived")
    baseline = require_ready_baseline(db, requirement)
    payload = payload or {}
    profile = baseline.profile_json or {}
    authorize = bool(payload.get("authorize_external")) or bool(profile.get("external_exploration_authorized"))
    out = create_scheme_version(
        db, actor=actor, requirement=requirement, baseline=baseline, authorize_external=authorize,
        preferred_product_id=payload.get("preferred_product_id"), force_route=payload.get("force_route"),
        parent_scheme_id=payload.get("parent_scheme_id"), source="api", commit=True, raise_on_failure=True,
    )
    return out["detail"]


# --------------------------------------------------------------------------- serialization
def _product_dict(product: Product | None) -> dict[str, Any] | None:
    if product is None:
        return None
    return {
        "id": product.id, "grade_code": product.grade_code, "name": product.name,
        "supplier": product.supplier, "polymer_code": product.polymer_code,
        "material_category": product.material_category, "base_polymer_id": product.base_polymer_id,
        "reinforcement": product.reinforcement, "color": product.color, "color_hex": product.color_hex,
        "shape_tags": product.shape_tags_json or [], "features": product.features_json or [],
        "application_tags": product.application_tags_json or [],
        "process_methods": product.process_methods_json or [], "compliance": product.compliance_json or [],
        "supplier_status": product.supplier_status, "commercial_status": product.commercial_status,
        "availability_status": product.availability_status,
        "cost_min": product.cost_min, "cost_max": product.cost_max, "cost_currency": product.cost_currency,
        "cost_basis": product.cost_basis, "status": product.status, "version_no": product.version_no,
        "valid_from": _date_iso(product.valid_from), "valid_to": _date_iso(product.valid_to),
        "source_asset_id": product.source_asset_id,
    }


def _formula_dict(db: Session, formula: FormulaVersion | None) -> dict[str, Any] | None:
    if formula is None:
        return None
    comps = db.scalars(
        select(FormulaComponent).where(FormulaComponent.formula_version_id == formula.id)
        .order_by(FormulaComponent.component_code)
    ).all()
    return {
        "id": formula.id, "formula_code": formula.formula_code, "version_no": formula.version_no,
        "name": formula.name, "purpose": formula.purpose, "base_polymer_code": formula.base_polymer_code,
        "base_polymer_id": formula.base_polymer_id, "product_id": formula.product_id,
        "source": formula.source, "status": formula.status, "total_pct": float(formula.total_pct or 0),
        "valid_from": _date_iso(formula.valid_from), "valid_to": _date_iso(formula.valid_to),
        "confidentiality": formula.confidentiality, "approved_by": formula.approved_by,
        "approved_at": _iso(formula.approved_at), "created_at": _iso(formula.created_at),
        "components": [{
            "id": c.id, "component_code": c.component_code, "component_name": c.component_name,
            "role": c.role, "mass_pct": c.mass_pct, "min_pct": c.min_pct, "max_pct": c.max_pct,
            "tolerance_pct": c.tolerance_pct, "add_stage": c.add_stage, "supplier_code": c.supplier_code,
            "unit_cost_per_kg": c.unit_cost_per_kg, "price_currency": c.price_currency,
            "price_valid_until": _date_iso(c.price_valid_until), "source": c.source,
            "evidence_asset_id": c.evidence_asset_id, "notes": c.notes,
        } for c in comps],
    }


def _process_window_dict(db: Session, window_group_id: str | None) -> dict[str, Any] | None:
    if not window_group_id:
        return None
    rows = db.scalars(
        select(ProcessWindow).where(ProcessWindow.window_group_id == window_group_id)
        .order_by(ProcessWindow.stage, ProcessWindow.param_code, ProcessWindow.id)
    ).all()
    if not rows:
        return None
    return {
        "window_group_id": window_group_id,
        "product_id": rows[0].product_id,
        "formula_version_id": rows[0].formula_version_id,
        "basis_formula_ref": rows[0].basis_formula_ref or "",
        "version_no": rows[0].version_no,
        "status": rows[0].status,
        "rows": [{
            "id": r.id, "window_group_id": r.window_group_id, "product_id": r.product_id,
            "formula_version_id": r.formula_version_id, "basis_formula_ref": r.basis_formula_ref,
            "stage": r.stage, "param_code": r.param_code, "param_name": r.param_name,
            "min_val": r.min_val, "typ_val": r.typ_val, "max_val": r.max_val, "unit": r.unit,
            "condition": r.condition_json or {}, "condition_json": r.condition_json or {},
            "applicability": r.applicability_json or {}, "applicability_json": r.applicability_json or {},
            "risk_notes": r.risk_notes, "source_asset_id": r.source_asset_id,
            "status": r.status, "version_no": r.version_no,
        } for r in rows],
    }


def _evidence_dict(db: Session, e: EvidenceRef, scheme: Scheme) -> dict[str, Any]:
    asset = db.get(KnowledgeAsset, e.knowledge_asset_id) if e.knowledge_asset_id else None
    view_url = None
    if scheme.report_access_key:
        view_url = f"/api/v1/reports/{scheme.id}/{scheme.version_no}/{scheme.report_access_key}/evidence/{e.id}"
    return {
        "id": e.id, "locator": e.locator, "claim": e.claim, "evidence_level": e.evidence_level,
        "confidence": e.confidence, "quote": e.quote, "quote_hash": e.quote_hash, "url": e.url,
        "captured_at": _iso(e.captured_at), "asset_version": e.asset_version,
        "asset": ({
            "id": asset.id, "asset_key": asset.asset_key, "title": asset.title, "asset_type": asset.asset_type,
            "asset_type_label": ASSET_TYPE_LABELS.get(asset.asset_type, asset.asset_type),
            "version_no": asset.version_no, "license": asset.license, "status": asset.status,
        } if asset is not None else None),
        "view_url": view_url,
    }


def _approval_dict(db: Session, a: Approval) -> dict[str, Any]:
    return {
        "id": a.id, "gate": a.gate, "decision": a.decision, "actor_id": a.actor_id,
        "actor_name": _user_name(db, a.actor_id), "actor_role": a.actor_role,
        "comment": a.comment, "created_at": _iso(a.created_at),
        "target_type": a.target_type, "target_id": a.target_id, "target_version": a.target_version,
    }


def _feedback_dict(db: Session, f: Feedback) -> dict[str, Any]:
    impact = f.impact_json or {}
    return {
        "id": f.id, "scheme_id": f.scheme_id, "requirement_id": f.requirement_id,
        "actor_id": f.actor_id, "actor_name": _user_name(db, f.actor_id), "rating": f.rating,
        "comment": f.comment, "trial_result": f.trial_result or {},
        "category": f.category, "classification": f.classification,
        "classification_label": FEEDBACK_LABELS.get(f.classification, f.classification),
        "route_to": f.route_to, "impact": impact, "triage_summary": impact.get("triage_summary", ""),
        "next_action": impact.get("next_action", ""),
        "new_scheme_id": f.new_scheme_id, "new_baseline_id": f.new_baseline_id,
        "created_at": _iso(f.created_at),
    }


def serialize_scheme(db: Session, scheme: Scheme, actor: UserContext) -> dict[str, Any]:
    requirement = db.get(Requirement, scheme.requirement_id)
    customer = db.get(Customer, requirement.customer_id) if requirement is not None and requirement.customer_id else None
    baseline = db.get(RequirementBaseline, scheme.baseline_id)
    owner = _user_name(db, requirement.owner_id) if requirement is not None else None
    candidates_rows = db.scalars(
        select(SchemeCandidate).where(SchemeCandidate.scheme_id == scheme.id).order_by(SchemeCandidate.rank_no)
    ).all()

    candidates: list[dict[str, Any]] = []
    for sc in candidates_rows:
        product = db.get(Product, sc.product_id) if sc.product_id else None
        formula = db.get(FormulaVersion, sc.formula_version_id) if sc.formula_version_id else None
        pw = _process_window_dict(db, sc.process_window_id) if sc.process_window_id else None
        evidence_rows = db.scalars(
            select(EvidenceRef).where(EvidenceRef.scheme_id == scheme.id, EvidenceRef.candidate_id == sc.id)
            .order_by(EvidenceRef.created_at, EvidenceRef.id)
        ).all()
        cost = None
        if sc.cost_mid is not None or sc.cost_min is not None or sc.cost_max is not None:
            cost = {
                "min": sc.cost_min, "max": sc.cost_max, "mid": sc.cost_mid,
                "currency": sc.cost_currency or "CNY", "basis": sc.cost_basis_json or {},
            }
        key_gaps = sc.key_gaps_json or []
        gap_count = len([g for g in key_gaps if isinstance(g, dict) and g.get("severity") in ("high", "medium")])
        cand = {
            "id": sc.id, "rank_no": sc.rank_no, "route_code": sc.route_code, "product_id": sc.product_id,
            "title": sc.title, "summary": sc.summary, "match_score": float(sc.match_score or 0),
            "confidence": sc.confidence, "confidence_reasons": sc.confidence_reasons_json or [],
            "key_gaps": key_gaps, "gap_count": gap_count,
            "changes": sc.changes_json or [], "mechanism": sc.mechanism_json or {},
            "unchanged_constraints": sc.unchanged_constraints_json or [],
            "expected_effects": sc.expected_effects_json or [],
            "risks": sc.risks_json or [], "validation_plan": sc.validation_plan_json or [],
            "coverage_matrix": sc.coverage_matrix_json or [],
            "reasoning_summary": sc.reasoning_summary,
            "cost": cost,
            "cost_min": sc.cost_min, "cost_max": sc.cost_max, "cost_mid": sc.cost_mid,
            "cost_currency": sc.cost_currency or "CNY",
            "product": _product_dict(product),
            "formula": _formula_dict(db, formula),
            "process_window": pw,
            "evidence": [_evidence_dict(db, e, scheme) for e in evidence_rows],
            "is_primary": sc.rank_no == 1,
            "formula_status": ("draft" if sc.route_code == "R2" and formula is not None else
                               ("existing" if formula is not None else "not_generated")),
            "validation_status": ("existing_product" if sc.route_code == "R1" else
                                  ("exploratory" if sc.route_code == "R3" else "draft_pending_trial")),
            "score_basis": ("探索性证据强度分（非产品覆盖率/非成功率）" if sc.route_code == "R3"
                            else "加权覆盖率（0–100），非成功率"),
        }
        candidates.append(cand)

    approval_rows = db.scalars(
        select(Approval).where(
            Approval.tenant_id == scheme.tenant_id,
            Approval.target_id.in_([scheme.id, scheme.baseline_id]),
            Approval.target_type.in_(["scheme", "requirement_baseline", "baseline", "requirement"]),
        ).order_by(Approval.created_at, Approval.id)
    ).all()
    approvals = [_approval_dict(db, a) for a in approval_rows]

    feedback_rows = db.scalars(
        select(Feedback).where(Feedback.scheme_id == scheme.id).order_by(Feedback.created_at, Feedback.id)
    ).all()
    feedback = [_feedback_dict(db, f) for f in feedback_rows]

    annotation_rows = db.scalars(
        select(Annotation).where(Annotation.scheme_id == scheme.id).order_by(Annotation.created_at, Annotation.id)
    ).all()
    annotations = [{
        "id": a.id, "scheme_id": a.scheme_id, "author_id": a.author_id, "author_name": a.author_name,
        "anchor": a.anchor, "comment": a.comment, "created_at": _iso(a.created_at),
    } for a in annotation_rows]

    version_rows = db.scalars(
        select(Scheme).where(Scheme.requirement_id == scheme.requirement_id).order_by(Scheme.version_no)
    ).all()
    versions = [{
        "id": v.id, "version_no": v.version_no, "version_label": SCHEME_VERSION_LABEL(v.version_no),
        "status": v.status, "status_label": SCHEME_STATUS_LABELS.get(v.status, v.status),
        "route_code": v.route_code, "parent_scheme_id": v.parent_scheme_id,
        "superseded_by_id": v.superseded_by_id, "created_at": _iso(v.created_at), "sealed_at": _iso(v.sealed_at),
        "is_current": v.id == scheme.id,
    } for v in version_rows]

    report = reports_svc.report_summary(scheme)
    can_g1 = user_can(actor, "schemes.g1") and scheme.status == SCHEME_AWAITING_G1
    can_g2 = user_can(actor, "schemes.g2") and scheme.status == SCHEME_AWAITING_G2
    can_seal = bool(user_can(actor, "schemes.g2") and scheme.status == SCHEME_AWAITING_G2
                    and scheme.g1_approved_at is not None)
    can_feedback = bool(_can_feedback(actor) and scheme.status != SCHEME_REJECTED)
    can_view_report = bool(report["available"] and user_can(actor, "schemes.read"))
    allowed_actions = {
        "can_g1": can_g1, "can_g2": can_g2, "can_seal": can_seal, "can_feedback": can_feedback,
        "can_annotate": _can_annotate(actor), "can_view_report": can_view_report,
        "can_open_external": can_view_report,
    }

    requirement_dict = None
    if requirement is not None:
        requirement_dict = {
            "id": requirement.id, "code": requirement.code, "title": requirement.title,
            "status": requirement.status,
            "status_label": REQUIREMENT_STATUS_LABELS.get(requirement.status, requirement.status),
            "customer_id": requirement.customer_id, "customer_name": customer.name if customer is not None else None,
            "route_code": requirement.route_code, "progress": requirement.progress,
            "owner_id": requirement.owner_id, "owner_name": owner,
            "latest_scheme_id": requirement.latest_scheme_id,
            "active_scheme_id": requirement.active_scheme_id,
            "current_baseline_id": requirement.current_baseline_id,
            "error_message": requirement.error_message or "",
        }
    baseline_dict = None
    if baseline is not None:
        baseline_dict = {
            "id": baseline.id, "version_no": baseline.version_no,
            "version_label": SCHEME_VERSION_LABEL(baseline.version_no),
            "profile_json": baseline.profile_json or {}, "weight_json": baseline.weight_json or {},
            "change_reason": baseline.change_reason, "schema_version": baseline.schema_version,
            "is_current": baseline.is_current, "confirmed_by": baseline.confirmed_by,
            "confirmed_by_name": _user_name(db, baseline.confirmed_by),
            "confirmed_at": _iso(baseline.confirmed_at),
        }

    g1 = {
        "approved_by": scheme.g1_approved_by, "approved_by_name": _user_name(db, scheme.g1_approved_by),
        "approved_at": _iso(scheme.g1_approved_at), "comment": scheme.g1_comment or "",
    }
    g2 = {
        "approved_by": scheme.g2_approved_by, "approved_by_name": _user_name(db, scheme.g2_approved_by),
        "approved_at": _iso(scheme.g2_approved_at), "comment": scheme.g2_comment or "",
    }

    return {
        "id": scheme.id, "requirement_id": scheme.requirement_id, "baseline_id": scheme.baseline_id,
        "version_no": scheme.version_no, "version_label": SCHEME_VERSION_LABEL(scheme.version_no),
        "parent_scheme_id": scheme.parent_scheme_id, "status": scheme.status,
        "status_label": SCHEME_STATUS_LABELS.get(scheme.status, scheme.status),
        "route_code": scheme.route_code, "confidence": scheme.confidence, "summary": scheme.summary,
        "created_at": _iso(scheme.created_at), "sealed_at": _iso(scheme.sealed_at),
        "superseded_by_id": scheme.superseded_by_id, "created_by": scheme.created_by,
        "created_by_name": _user_name(db, scheme.created_by),
        "g1": g1, "g2": g2,
        "g1_comment": scheme.g1_comment or "", "g2_comment": scheme.g2_comment or "",
        "requirement": requirement_dict, "baseline": baseline_dict,
        "candidates": candidates,
        "report": report,
        "approvals": approvals,
        "feedback": feedback,
        "annotations": annotations,
        "versions": versions,
        "allowed_actions": allowed_actions,
    }


# --------------------------------------------------------------------------- G1 / G2 / seal
def _scope_comment(db: Session, scheme: Scheme, comment: str, selected_ids: list[str]) -> str:
    parts: list[str] = []
    if comment:
        parts.append(comment)
    if selected_ids:
        rows = db.scalars(select(SchemeCandidate).where(SchemeCandidate.scheme_id == scheme.id)).all()
        by_id = {c.id: c for c in rows}
        labels = []
        for cid in selected_ids:
            c = by_id.get(cid)
            labels.append(f"#{c.rank_no} {c.title}" if c is not None else cid)
        parts.append("批准候选范围：" + "；".join(labels))
    return "\n".join(parts)


def _validate_selected(db: Session, scheme: Scheme, selected: list[str]) -> None:
    if not selected:
        return
    rows = db.scalars(select(SchemeCandidate).where(SchemeCandidate.scheme_id == scheme.id)).all()
    known = {c.id for c in rows}
    unknown = [cid for cid in selected if cid not in known]
    if unknown:
        raise AppError(422, "VALIDATION_ERROR", "selected_candidates 含有不属于该方案的候选",
                       errors=[{"field": "selected_candidates", "reason": f"未知候选：{', '.join(unknown)}"}])


def decide_g1(db: Session, *, actor: UserContext, scheme_id: str, decision: str, comment: str = "",
              selected_candidates: list[str] | None = None) -> dict[str, Any]:
    scheme = get_scheme_for_actor(db, scheme_id, actor)
    if scheme.status != SCHEME_AWAITING_G1:
        raise AppError(
            409, "INVALID_STATE_TRANSITION",
            f"方案当前状态为“{SCHEME_STATUS_LABELS.get(scheme.status, scheme.status)}”，不能执行 G1（可能已评审或已封存）",
            f"G1 requires awaiting_g1, current={scheme.status}",
            errors=[{"field": "status", "current": scheme.status, "expected": "awaiting_g1"}],
        )
    if decision not in ("approved", "rejected"):
        raise AppError(422, "VALIDATION_ERROR", "decision 必须为 approved 或 rejected",
                       errors=[{"field": "decision", "reason": "invalid decision"}])
    comment = (comment or "").strip()
    if decision == "rejected" and not comment:
        raise AppError(422, "VALIDATION_ERROR", "G1 退回必须填写退回原因/意见",
                       errors=[{"field": "comment", "reason": "退回时 comment 必填"}])
    if len(comment) > 4000:
        raise AppError(422, "VALIDATION_ERROR", "comment 过长（最多 4000 字符）",
                       errors=[{"field": "comment", "reason": "too long"}])
    selected = [str(x) for x in (selected_candidates or [])]
    if decision == "approved":
        _validate_selected(db, scheme, selected)
    else:
        selected = []
    now = _utcnow()
    approval_comment = comment if decision == "rejected" else _scope_comment(db, scheme, comment, selected)
    record_approval(db, actor=actor, target_type="scheme", target_id=scheme.id,
                    target_version=SCHEME_VERSION_LABEL(scheme.version_no), gate="G1", decision=decision,
                    comment=approval_comment, tenant_id=scheme.tenant_id)
    scheme.g1_approved_by = actor.id
    scheme.g1_approved_at = now
    scheme.g1_comment = comment
    requirement = db.get(Requirement, scheme.requirement_id)
    is_latest = requirement is not None and requirement.latest_scheme_id == scheme.id
    if decision == "approved":
        scheme.status = SCHEME_AWAITING_G2
        if requirement is not None and is_latest:
            requirement.status = REQ_AWAITING_CONFIRM
            requirement.progress = max(int(requirement.progress or 0), 75)
            requirement.error_message = ""
        action, summary = "scheme.g1_approved", "G1 方向确认通过"
    else:
        scheme.status = SCHEME_REJECTED
        if requirement is not None and is_latest:
            requirement.status = REQ_MATCHING
            requirement.progress = min(int(requirement.progress or 0), 50) or 50
            requirement.error_message = f"G1 退回：{comment}"
        action, summary = "scheme.g1_rejected", "G1 方向确认退回"
    write_audit(db, actor=actor, action=action, object_type="scheme", object_id=scheme.id,
                object_version=SCHEME_VERSION_LABEL(scheme.version_no), summary=summary,
                detail={"gate": "G1", "decision": decision, "comment": comment,
                        "selected_candidates": selected, "requirement_id": scheme.requirement_id})
    db.commit()
    return serialize_scheme(db, scheme, actor)


_G2_REJECT_STATUS = {"R2": REQ_OPTIMIZING, "R1": REQ_MATCHING, "R3": REQ_RESEARCHING}
_G2_REJECT_PROGRESS = {"R2": 80, "R1": 65, "R3": 70}
_G2_REJECT_STEP = {"R2": "返回 R2 补证/优化", "R1": "返回产品匹配", "R3": "补充库外证据与试验方案"}


def _seal(db: Session, scheme: Scheme, actor: UserContext, requirement: Requirement | None, *,
          now: datetime, reason: str, extra_detail: dict[str, Any] | None = None) -> None:
    """封存：状态置 sealed、渲染封存版报告、更新需求为已交付。调用方负责审批记录与 commit。"""
    scheme.status = SCHEME_SEALED
    scheme.sealed_at = now
    db.flush()
    detail = serialize_scheme(db, scheme, actor)
    reports_svc.render_and_store(db, scheme, detail, kind="sealed", generated_at=now)
    db.flush()
    if requirement is not None:
        requirement.status = REQ_DELIVERED
        requirement.progress = 100
        requirement.error_message = ""
        requirement.latest_scheme_id = scheme.id
        requirement.active_scheme_id = scheme.id
    write_audit(
        db, actor=actor, action="scheme.sealed", object_type="scheme", object_id=scheme.id,
        object_version=SCHEME_VERSION_LABEL(scheme.version_no),
        summary=f"方案版本 {SCHEME_VERSION_LABEL(scheme.version_no)} 已封存并生成封存版报告",
        detail={"reason": reason, "sealed_at": _iso(now), "report_hash": scheme.report_hash,
                "report_uri": scheme.report_uri, "template_version": scheme.report_template_version,
                **(extra_detail or {})},
    )


def decide_g2(db: Session, *, actor: UserContext, scheme_id: str, decision: str, comment: str = "") -> dict[str, Any]:
    scheme = get_scheme_for_actor(db, scheme_id, actor)
    if scheme.status == SCHEME_AWAITING_G1:
        raise AppError(409, "G1_REQUIRED", "方案尚未通过 G1 方向确认，不能进行 G2 工程复核",
                       errors=[{"field": "status", "current": scheme.status, "expected": "awaiting_g2"}])
    if scheme.status != SCHEME_AWAITING_G2:
        raise AppError(
            409, "INVALID_STATE_TRANSITION",
            f"方案当前状态为“{SCHEME_STATUS_LABELS.get(scheme.status, scheme.status)}”，不能执行 G2（可能已评审或已封存）",
            f"G2 requires awaiting_g2, current={scheme.status}",
            errors=[{"field": "status", "current": scheme.status, "expected": "awaiting_g2"}],
        )
    if scheme.g1_approved_at is None:
        raise AppError(409, "G1_REQUIRED", "方案尚未通过 G1 方向确认，G1 批准不能替代，也不能跳过",
                       errors=[{"field": "gate", "gate": "G1"}])
    if decision not in ("approved", "rejected"):
        raise AppError(422, "VALIDATION_ERROR", "decision 必须为 approved 或 rejected",
                       errors=[{"field": "decision", "reason": "invalid decision"}])
    comment = (comment or "").strip()
    if decision == "rejected" and not comment:
        raise AppError(422, "VALIDATION_ERROR", "G2 退回必须填写退回原因/意见",
                       errors=[{"field": "comment", "reason": "退回时 comment 必填"}])
    if len(comment) > 4000:
        raise AppError(422, "VALIDATION_ERROR", "comment 过长（最多 4000 字符）",
                       errors=[{"field": "comment", "reason": "too long"}])
    now = _utcnow()
    requirement = db.get(Requirement, scheme.requirement_id)
    is_latest = requirement is not None and requirement.latest_scheme_id == scheme.id
    record_approval(db, actor=actor, target_type="scheme", target_id=scheme.id,
                    target_version=SCHEME_VERSION_LABEL(scheme.version_no), gate="G2", decision=decision,
                    comment=comment, tenant_id=scheme.tenant_id)
    scheme.g2_approved_by = actor.id
    scheme.g2_approved_at = now
    scheme.g2_comment = comment
    if decision == "approved":
        db.flush()
        _seal(db, scheme, actor, requirement if is_latest else None, now=now, reason="g2_approved",
              extra_detail={"g2_comment": comment, "g2_approved_by": actor.id})
        write_audit(db, actor=actor, action="scheme.g2_approved", object_type="scheme", object_id=scheme.id,
                    object_version=SCHEME_VERSION_LABEL(scheme.version_no), summary="G2 工程复核通过并封存",
                    detail={"gate": "G2", "decision": "approved", "comment": comment,
                            "report_hash": scheme.report_hash, "requirement_id": scheme.requirement_id})
        db.commit()
    else:
        scheme.status = SCHEME_REJECTED
        target_status = _G2_REJECT_STATUS.get(scheme.route_code, REQ_OPTIMIZING)
        step = _G2_REJECT_STEP.get(scheme.route_code, "返回优化")
        if requirement is not None and is_latest:
            requirement.status = target_status
            requirement.progress = _G2_REJECT_PROGRESS.get(scheme.route_code, 80)
            requirement.error_message = f"G2 退回（目标步骤：{step}）：{comment}"
        write_audit(db, actor=actor, action="scheme.g2_rejected", object_type="scheme", object_id=scheme.id,
                    object_version=SCHEME_VERSION_LABEL(scheme.version_no),
                    summary=f"G2 工程复核退回（{step}）",
                    detail={"gate": "G2", "decision": "rejected", "comment": comment,
                            "target_step": step, "requirement_id": scheme.requirement_id})
        db.commit()
    return serialize_scheme(db, scheme, actor)


def seal_scheme(db: Session, *, actor: UserContext, scheme_id: str) -> dict[str, Any]:
    scheme = get_scheme_for_actor(db, scheme_id, actor)
    if scheme.status == SCHEME_SEALED:
        return serialize_scheme(db, scheme, actor)  # 幂等：已封存返回当前
    if scheme.status == SCHEME_AWAITING_G1 or scheme.g1_approved_at is None:
        raise AppError(409, "G1_REQUIRED", "G1 尚未通过，不能封存；封存要求 G0 有效且 G1、G2 均通过",
                       errors=[{"field": "gate", "gate": "G1", "current": scheme.status}])
    if scheme.g2_approved_at is None:
        raise AppError(409, "G2_REQUIRED", "G2 尚未通过，不能封存；G1 批准不能替代 G2",
                       errors=[{"field": "gate", "gate": "G2", "current": scheme.status}])
    if scheme.status in (SCHEME_REJECTED, SCHEME_SUPERSEDED, SCHEME_DRAFT):
        raise AppError(409, "INVALID_STATE_TRANSITION",
                       f"方案当前状态为“{SCHEME_STATUS_LABELS.get(scheme.status, scheme.status)}”，不能封存",
                       errors=[{"field": "status", "current": scheme.status}])
    requirement = db.get(Requirement, scheme.requirement_id)
    is_latest = requirement is not None and requirement.latest_scheme_id == scheme.id
    now = _utcnow()
    _seal(db, scheme, actor, requirement if is_latest else None, now=now, reason="manual_seal")
    db.commit()
    return serialize_scheme(db, scheme, actor)


# --------------------------------------------------------------------------- annotations
def add_annotation(db: Session, *, actor: UserContext, scheme_id: str, comment: str,
                   anchor: str | None = None) -> dict[str, Any]:
    scheme = get_scheme_for_actor(db, scheme_id, actor)
    if actor.role == ROLE_VIEWER:
        raise forbidden("只读访客不能添加批注")
    comment = (comment or "").strip()
    if not comment:
        raise AppError(422, "VALIDATION_ERROR", "批注内容不能为空", errors=[{"field": "comment", "reason": "required"}])
    if len(comment) > 4000:
        raise AppError(422, "VALIDATION_ERROR", "批注内容过长（最多 4000 字符）", errors=[{"field": "comment", "reason": "too long"}])
    anchor = (anchor or "").strip()[:200]
    row = Annotation(tenant_id=scheme.tenant_id, scheme_id=scheme.id, author_id=actor.id,
                     author_name=actor.name, anchor=anchor, comment=comment)
    db.add(row)
    db.flush()
    write_audit(db, actor=actor, action="scheme.annotation_added", object_type="scheme", object_id=scheme.id,
                object_version=SCHEME_VERSION_LABEL(scheme.version_no), summary="新增报告批注（派生数据，不改封存正文）",
                detail={"annotation_id": row.id, "anchor": anchor, "scheme_status": scheme.status})
    db.commit()
    return {
        "id": row.id, "scheme_id": row.scheme_id, "author_id": row.author_id, "author_name": row.author_name,
        "anchor": row.anchor, "comment": row.comment, "created_at": _iso(row.created_at),
    }


# --------------------------------------------------------------------------- diff
def _candidate_key(c: dict[str, Any]) -> str:
    return c.get("product_id") or f"{c.get('route_code')}:{c.get('title')}"


def diff_schemes(db: Session, *, actor: UserContext, scheme_id: str, against_id: str) -> dict[str, Any]:
    current = get_scheme_for_actor(db, scheme_id, actor)
    other = get_scheme_for_actor(db, against_id, actor)
    if current.requirement_id != other.requirement_id:
        raise AppError(422, "VALIDATION_ERROR", "只能比较同一需求下的方案版本",
                       errors=[{"field": "against", "reason": "different requirement"}])
    a = serialize_scheme(db, current, actor)
    b = serialize_scheme(db, other, actor)
    a_map = {_candidate_key(c): c for c in a["candidates"]}
    b_map = {_candidate_key(c): c for c in b["candidates"]}

    def _row(c: dict[str, Any]) -> dict[str, Any]:
        return {
            "title": c.get("title"), "route_code": c.get("route_code"), "match_score": c.get("match_score"),
            "confidence": c.get("confidence"), "cost_mid": (c.get("cost") or {}).get("mid"),
            "formula_id": (c.get("formula") or {}).get("id"),
            "formula_code": (c.get("formula") or {}).get("formula_code"),
            "formula_version_no": (c.get("formula") or {}).get("version_no"),
            "key_gap_codes": sorted(str(g.get("property_code") or g.get("reason")) for g in (c.get("key_gaps") or []) if isinstance(g, dict)),
            "projected_met": sorted(str(r.get("property_code")) for r in (c.get("coverage_matrix") or []) if r.get("projected")),
        }

    candidate_changes: list[dict[str, Any]] = []
    for key in sorted(set(a_map) | set(b_map)):
        ca, cb = a_map.get(key), b_map.get(key)
        if ca is not None and cb is not None:
            ra, rb = _row(ca), _row(cb)
            changed: dict[str, Any] = {}
            for field in ("title", "route_code", "match_score", "confidence", "cost_mid", "formula_id",
                          "formula_code", "formula_version_no", "key_gap_codes", "projected_met"):
                if ra.get(field) != rb.get(field):
                    changed[field] = {"from": rb.get(field), "to": ra.get(field)}
            candidate_changes.append({
                "key": key, "title": ca.get("title"), "product_id": ca.get("product_id"),
                "grade_code": (ca.get("product") or {}).get("grade_code"),
                "change_type": "modified" if changed else "unchanged",
                "changes": changed,
            })
        elif ca is not None:
            candidate_changes.append({
                "key": key, "title": ca.get("title"), "product_id": ca.get("product_id"),
                "grade_code": (ca.get("product") or {}).get("grade_code"),
                "change_type": "added", "changes": {}, "candidate": _row(ca),
            })
        else:
            candidate_changes.append({
                "key": key, "title": cb.get("title"), "product_id": cb.get("product_id"),
                "grade_code": (cb.get("product") or {}).get("grade_code"),
                "change_type": "removed", "changes": {}, "candidate": _row(cb),
            })
    modified = [c for c in candidate_changes if c["change_type"] == "modified"]
    added = [c for c in candidate_changes if c["change_type"] == "added"]
    removed = [c for c in candidate_changes if c["change_type"] == "removed"]
    summary = (f"对比 {b['version_label']} → {a['version_label']}：新增候选 {len(added)} 个，移除候选 {len(removed)} 个，"
               f"变更候选 {len(modified)} 个，"
               f"基线{'已变化' if a['baseline_id'] != b['baseline_id'] else '未变化'}，"
               f"路线 {b['route_code']} → {a['route_code']}，状态 {b['status']} → {a['status']}。")
    return {
        "scheme": {"id": a["id"], "version_no": a["version_no"], "version_label": a["version_label"],
                   "status": a["status"], "status_label": a["status_label"], "route_code": a["route_code"],
                   "summary": a["summary"], "created_at": a["created_at"], "sealed_at": a["sealed_at"]},
        "against": {"id": b["id"], "version_no": b["version_no"], "version_label": b["version_label"],
                    "status": b["status"], "status_label": b["status_label"], "route_code": b["route_code"],
                    "summary": b["summary"], "created_at": b["created_at"], "sealed_at": b["sealed_at"]},
        "baseline_changed": a["baseline_id"] != b["baseline_id"],
        "baseline": {"current": {"id": a["baseline_id"], "version_no": (a.get("baseline") or {}).get("version_no")},
                     "against": {"id": b["baseline_id"], "version_no": (b.get("baseline") or {}).get("version_no")}},
        "route_changed": a["route_code"] != b["route_code"],
        "status_changed": a["status"] != b["status"],
        "candidate_changes": candidate_changes,
        "added": added,
        "removed": removed,
        "modified": modified,
        "summary": summary,
    }
