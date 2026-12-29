"""反馈分诊（七类）与版本化回写：不就地修改旧基线/旧方案/旧报告。

分类：INSUFFICIENT_INFO / REQUIREMENT_CHANGE / SWITCH_PRODUCT / IMPROVE_PROPERTY /
EXTERNAL_EXPLORATION / DATA_QUALITY / NOISE_OR_NEW_RUN。
"""
from __future__ import annotations

import copy
import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import UserContext
from ..constants import (
    FEEDBACK_CATEGORIES,
    FEEDBACK_LABELS,
    FEEDBACK_ROUTE_TO,
    REQ_BASELINE_CONFIRMED,
    REQ_CLARIFYING,
    REQ_DELIVERED,
    REQ_NEEDS_EVIDENCE,
    REQUIREMENT_STATUS_LABELS,
    ROLE_ADMIN,
    ROLE_KNOWLEDGE,
)
from ..errors import AppError
from ..matching.properties import PROPERTY_LABELS, PROPERTY_SCHEMA, condition_signature, normalize_condition, normalize_unit
from ..models import (
    Approval,
    EvidenceRef,
    Feedback,
    KnowledgeAsset,
    Message,
    Notification,
    Requirement,
    RequirementBaseline,
    Scheme,
    SchemeCandidate,
    User,
)
from .audit import record_approval, write_audit
from .schemes import create_scheme_version, get_scheme_for_actor

ALLOWED_OPERATORS = {">=", "<=", ">", "<", "==", "eq", "contains", "contains_all", "range", "between"}
GENERIC_FOLLOW_UPS = [
    "请补充具体的目标性能指标、测试条件（温度/湿度/时长/厚度）与优先级（hard/target/preference）；",
    "请确认成本上限、单件重量/年产量，以及含税/是否含模具摊销口径；",
    "请说明是否允许库外探索（R3）以及可接受的验证周期。",
]


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


# --------------------------------------------------------------------------- classification
def _trial_failed(trial: Any) -> bool:
    if trial is None:
        return False
    if isinstance(trial, dict):
        for key in ("passed", "pass", "ok"):
            if key in trial and trial[key] is False:
                return True
        for key in ("failed", "is_failed"):
            if trial.get(key) is True:
                return True
        for key in ("result", "status", "outcome", "verdict", "conclusion"):
            val = trial.get(key)
            if isinstance(val, str) and val.strip().lower() in ("fail", "failed", "failure", "ng", "未达标", "不达标", "不合格", "未通过", "fail"):
                return True
        raw = json.dumps(trial, ensure_ascii=False).lower()
    else:
        raw = str(trial).lower()
    return any(token in raw for token in ("未达标", "不达标", "不合格", "未通过", "failed", "fail"))


def _trial_text(trial: Any) -> str:
    if trial is None:
        return ""
    if isinstance(trial, str):
        return trial
    try:
        return json.dumps(trial, ensure_ascii=False)
    except Exception:
        return str(trial)


def classify_feedback(*, comment: str = "", trial_result: Any = None, new_constraints: Any = None,
                      confirm_baseline_change: bool = False, selected_candidate_id: str | None = None,
                      rating: int | None = None) -> str:
    """关键词/事件规则分诊；显式 category 优先（由调用方处理）。"""
    text = f"{comment or ''} {_trial_text(trial_result)}".lower()

    def has(words: list[str]) -> bool:
        return any(w.lower() in text for w in words)

    if new_constraints or confirm_baseline_change:
        return "REQUIREMENT_CHANGE"
    trial_present = trial_result is not None and _trial_text(trial_result).strip() not in ("", "{}", "[]")
    # 试验/打样结果回写（无论通过与否）都必须产生新版本并以修订方式回写，不覆盖旧版
    if trial_present:
        return "IMPROVE_PROPERTY"
    if has(["需求变更", "变更需求", "约束改为", "约束改成", "约束调整", "成本上限", "预算", "价格上限",
            "降到", "降至", "降为", "改为", "改成", "调整为", "调整到", "调整至", "提升到", "提升至", "提高到",
            "提高至", "增加到", "增加至", "年产量改", "年产量调整", "交期改", "目标改", "change requirement",
            "requirement change", "change the target", "lower the budget", "cost cap", "new constraint"]):
        return "REQUIREMENT_CHANGE"
    if has(["证据不对", "引用错误", "数据错误", "数据有误", "数据质量", "标准号错", "标准号错误", "文号错", "参数错",
            "写错", "抄错", "价格过期", "已过期", "找不到原文", "链接失效", "原文打不开", "证据缺失", "证据不存在",
            "错误引用", "data quality", "wrong citation", "broken link", "evidence missing", "invalid source",
            "wrong data", "citation error", "outdated price"]):
        return "DATA_QUALITY"
    if has(["无关", "另起", "另一个需求", "另一个项目", "新需求", "不用了", "取消", "不需要", "谢谢", "先这样",
            "先不用", "测试一下", "测试反馈", "hello", "test", "noise", "new run", "ignore", "nothing to change"]):
        return "NOISE_OR_NEW_RUN"
    if has(["不知道", "不清楚", "缺少", "信息不足", "没说", "没说明", "还需要补充", "补充一下", "不够清楚", "待确认",
            "not enough", "missing info", "unclear", "need more info", "ambiguous", "insufficient"]):
        return "INSUFFICIENT_INFO"
    if has(["换产品", "更换产品", "换一款", "换牌号", "换成", "换成其他", "另一款", "其他产品", "其它产品", "切换产品",
            "改用", "换成别的", "switch product", "another product", "change product", "replace product"]):
        return "SWITCH_PRODUCT"
    if has(["库外", "外部", "外检", "查专利", "查文献", "找文献", "找专利", "专利", "文献", "探索", "external",
            "patent", "literature", "explore", "outside", "open innovation"]):
        return "EXTERNAL_EXPLORATION"
    if has(["提升", "改善", "提高", "增强", "优化", "加强", "再提升", "好一点", "更好", "再高", "更耐", "toughen",
            "improve", "enhance", "increase", "strength"]) and has(
            ["韧性", "冲击", "强度", "耐热", "阻燃", "耐化学", "耐水解", "物性", "性能", "成本", "property", "impact",
             "heat", "flame", "strength", "cost", "performance"]):
        return "IMPROVE_PROPERTY"
    if has(["候选", "方案", "评价", "打分", "不错", "还行", "可以", "通过", "同意", "满意", "好评", "good", "ok", "approved"]):
        return "NOISE_OR_NEW_RUN"
    _ = selected_candidate_id, rating
    return "NOISE_OR_NEW_RUN"


# --------------------------------------------------------------------------- new constraints validation
def _validate_new_constraints(raw: Any, existing_constraints: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    errors: list[dict[str, str]] = []
    out: list[dict[str, Any]] = []
    if not isinstance(raw, list) or not raw:
        return [], [{"field": "new_constraints", "reason": "confirm_baseline_change=true 时必须提供非空的 new_constraints 列表"}]
    for i, item in enumerate(raw):
        prefix = f"new_constraints[{i}]"
        if not isinstance(item, dict):
            errors.append({"field": prefix, "reason": "约束必须为对象"})
            continue
        code = str(item.get("property_code") or "").strip()
        meta = PROPERTY_SCHEMA.get(code)
        if not code:
            errors.append({"field": f"{prefix}.property_code", "reason": "缺少 property_code"})
            continue
        if meta is None:
            errors.append({"field": f"{prefix}.property_code", "reason": f"未识别的属性 {code}，不在受控物性字典中"})
            continue
        same = [c for c in existing_constraints if c.get("property_code") == code]
        matched = None
        if item.get("id"):
            matched = next((c for c in same if c.get("id") == item.get("id")), None)
        if matched is None and len(same) == 1:
            matched = same[0]
        kind = meta.get("kind", "text")
        operator = str(
            item.get("operator")
            or (matched.get("operator") if matched else None)
            or meta.get("direction")
            or "eq"
        ).strip()
        if operator not in ALLOWED_OPERATORS:
            errors.append({"field": f"{prefix}.operator", "reason": f"不支持的比较运算符 {operator}"})
        if "value" not in item or item.get("value") is None:
            errors.append({"field": f"{prefix}.value", "reason": "缺少 value"})
            value = None
        else:
            value = item.get("value")
        if kind == "numeric":
            if value is not None:
                nums: list[float] = []
                try:
                    if isinstance(value, (list, tuple)) and len(value) == 2:
                        nums = [float(value[0]), float(value[1])]
                    elif isinstance(value, dict):
                        nums = [float(value.get("min")), float(value.get("max"))]
                    else:
                        nums = [float(value)]
                except (TypeError, ValueError):
                    errors.append({"field": f"{prefix}.value", "reason": "数值型属性的目标值必须为数值（区间为两元素数组或 {min,max}）"})
                if operator in ("range", "between") and len(nums) != 2:
                    errors.append({"field": f"{prefix}.value", "reason": "range 运算符要求 [min,max] 或 {min,max} 目标值"})
                if operator not in ("range", "between") and len(nums) == 1 and nums[0] < 0:
                    errors.append({"field": f"{prefix}.value", "reason": "目标值不能为负"})
        if kind == "rating":
            if value is not None and str(value) not in (meta.get("ratings") or []) and operator in ("eq", "=="):
                errors.append({"field": f"{prefix}.value", "reason": f"等级不在受控集合 {meta.get('ratings')}"})
        if operator == "contains_all" and not isinstance(value, (list, tuple)):
            errors.append({"field": f"{prefix}.value", "reason": "contains_all 要求列表目标值"})
        # 单位
        unit = str(item.get("unit") or (matched.get("unit") if matched else "") or meta.get("unit") or "").strip()
        if kind == "numeric" and not unit:
            errors.append({"field": f"{prefix}.unit", "reason": "数值型属性必须带单位"})
        if kind == "numeric" and unit and meta.get("unit") and normalize_unit(unit) != meta.get("unit"):
            from ..matching.properties import convert_unit

            conv, why = convert_unit(1.0, unit, meta.get("unit"))
            if conv is None:
                errors.append({"field": f"{prefix}.unit", "reason": why or f"单位 {unit} 与属性基准单位 {meta.get('unit')} 不可换算"})
        # 条件补全：缺失必需条件时从同属性既有约束补齐，否则报错
        condition = item.get("condition") if isinstance(item.get("condition"), dict) else {}
        cond = normalize_condition(condition)
        source_cond = normalize_condition((matched or {}).get("condition") if matched else {})
        for req_key in meta.get("required_conditions", []):
            if cond.get(req_key) in (None, ""):
                if source_cond.get(req_key) not in (None, ""):
                    cond[req_key] = source_cond[req_key]
                else:
                    errors.append({"field": f"{prefix}.condition.{req_key}", "reason": f"缺少必需测试条件 {req_key}（{meta.get('label')}）"})
        priority = str(item.get("priority") or (matched or {}).get("priority") or "target").strip().lower()
        if priority not in ("hard", "target", "preference"):
            errors.append({"field": f"{prefix}.priority", "reason": "priority 必须为 hard/target/preference"})
        if code in ("compliance", "process"):
            is_gate = bool(item.get("is_gate", (matched or {}).get("is_gate", True)))
        else:
            is_gate = bool(item.get("is_gate", (matched or {}).get("is_gate", False)))
        test_standard = str(item.get("test_standard") or (matched or {}).get("test_standard") or "")
        weight = item.get("weight", (matched or {}).get("weight"))
        cid = item.get("id") or (matched or {}).get("id") or f"C-{code}-{i + 1}"
        dim = item.get("dimension") or (matched or {}).get("dimension") or PROPERTY_LABELS.get(code, code)
        normalized: dict[str, Any] = {
            **{k: v for k, v in item.items() if k not in ("condition", "unit", "operator", "priority", "is_gate")},
            "id": cid, "dimension": dim, "property_code": code, "operator": operator, "value": value,
            "unit": unit, "priority": priority, "is_gate": is_gate, "condition": cond,
            "test_standard": test_standard, "status": item.get("status") or "confirmed",
        }
        if weight is not None:
            normalized["weight"] = weight
        if "description" not in normalized and matched and matched.get("description"):
            normalized["description"] = matched.get("description")
        out.append(normalized)
    return out, errors


def _merge_constraints(existing: list[dict[str, Any]], normalized: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged = [copy.deepcopy(c) for c in existing]
    for nc in normalized:
        target = None
        if nc.get("id"):
            for idx, c in enumerate(merged):
                if c.get("id") == nc["id"]:
                    target = idx
                    break
        if target is None:
            same = [i for i, c in enumerate(merged) if c.get("property_code") == nc["property_code"]]
            if len(same) == 1:
                target = same[0]
            elif len(same) > 1:
                sig = condition_signature(nc.get("condition"), nc["property_code"])
                for i in same:
                    if condition_signature(merged[i].get("condition"), nc["property_code"]) == sig:
                        target = i
                        break
        if target is not None:
            old = merged[target]
            keep_id = old.get("id") or nc.get("id")
            new_c = {**old, **nc}
            new_c["id"] = keep_id
            merged[target] = new_c
        else:
            merged.append(copy.deepcopy(nc))
    return merged


# --------------------------------------------------------------------------- helpers
def _normalize_trial(trial: Any) -> dict[str, Any]:
    if trial is None:
        return {}
    if isinstance(trial, dict):
        return trial
    if isinstance(trial, list):
        return {"items": trial}
    return {"summary": str(trial)}


def _existing_trials(db: Session, requirement_id: str) -> int:
    rows = db.scalars(select(Feedback).where(Feedback.requirement_id == requirement_id)).all()
    return sum(1 for r in rows if r.trial_result)


def _cand_ref(c: SchemeCandidate) -> dict[str, Any]:
    return {"id": c.id, "rank_no": c.rank_no, "title": c.title, "route_code": c.route_code,
            "product_id": c.product_id}


def _add_assistant_message(db: Session, requirement: Requirement, text: str, extra: dict[str, Any]) -> Message:
    msg = Message(
        tenant_id=requirement.tenant_id, requirement_id=requirement.id, role="assistant",
        content_json={"kind": "feedback_triage", "text": text, **extra},
    )
    db.add(msg)
    db.flush()
    return msg


def _try_generate(db: Session, actor: UserContext, requirement: Requirement, baseline: RequirementBaseline, *,
                  authorize_external: bool, preferred_product_id: str | None, force_route: str | None,
                  parent_scheme_id: str) -> dict[str, Any]:
    gen_started = _utcnow()
    try:
        out = create_scheme_version(
            db, actor=actor, requirement=requirement, baseline=baseline,
            authorize_external=authorize_external, preferred_product_id=preferred_product_id,
            force_route=force_route, parent_scheme_id=parent_scheme_id, source="feedback",
            commit=False, raise_on_failure=False,
        )
        return out
    except AppError as exc:
        return {"ok": False, "code": exc.code, "http_status": exc.status_code,
                "message": exc.message, "detail": exc.detail or exc.message, "new_scheme_id": None}


def _failure_dict(out: dict[str, Any]) -> dict[str, Any]:
    return {"code": out.get("code") or "EVIDENCE_INSUFFICIENT",
            "http_status": out.get("http_status") or 422,
            "message": out.get("message") or "未能生成新方案版本",
            "detail": str(out.get("detail") or out.get("message") or "")[:1200]}


# --------------------------------------------------------------------------- submit
def submit_feedback(db: Session, *, actor: UserContext, scheme_id: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    scheme = get_scheme_for_actor(db, scheme_id, actor)
    if scheme.status == "rejected":
        raise AppError(409, "INVALID_STATE_TRANSITION", "已退回的方案不能直接反馈，请重新生成方案版本后再反馈",
                       "feedback requires a non-rejected scheme",
                       errors=[{"field": "scheme_id", "reason": "方案已退回", "status": scheme.status}])
    payload = payload or {}
    now = _utcnow()
    rating = payload.get("rating")
    if rating is not None:
        try:
            rating = int(rating)
        except (TypeError, ValueError):
            raise AppError(422, "VALIDATION_ERROR", "rating 必须为 1–5 的整数", errors=[{"field": "rating", "reason": "invalid"}])
        if rating < 1 or rating > 5:
            raise AppError(422, "VALIDATION_ERROR", "rating 必须为 1–5 的整数", errors=[{"field": "rating", "reason": "out of range"}])
    comment = str(payload.get("comment") or "").strip()
    if len(comment) > 4000:
        raise AppError(422, "VALIDATION_ERROR", "comment 过长（最多 4000 字符）", errors=[{"field": "comment", "reason": "too long"}])
    trial_result_raw = payload.get("trial_result")
    if not comment and rating is None and trial_result_raw is None:
        raise AppError(422, "VALIDATION_ERROR", "反馈至少需要 comment、rating 或 trial_result 之一",
                       errors=[{"field": "comment", "reason": "required"}])
    category_raw = payload.get("category")
    if category_raw is not None and str(category_raw).strip() != "":
        category_in = str(category_raw).strip().upper()
        if category_in not in FEEDBACK_CATEGORIES:
            raise AppError(422, "VALIDATION_ERROR", f"未知的反馈分类：{category_raw}",
                           errors=[{"field": "category", "reason": f"必须为 {FEEDBACK_CATEGORIES} 之一"}])
    else:
        category_in = None
    new_constraints_raw = payload.get("new_constraints")
    confirm = bool(payload.get("confirm_baseline_change"))
    selected_candidate_id = payload.get("selected_candidate_id")

    candidates = list(db.scalars(
        select(SchemeCandidate).where(SchemeCandidate.scheme_id == scheme.id).order_by(SchemeCandidate.rank_no)
    ).all())
    candidate_by_id = {c.id: c for c in candidates}
    selected_candidate: SchemeCandidate | None = None
    if selected_candidate_id:
        selected_candidate = candidate_by_id.get(selected_candidate_id)
        if selected_candidate is None:
            raise AppError(422, "VALIDATION_ERROR", "selected_candidate_id 不属于该方案",
                           errors=[{"field": "selected_candidate_id", "reason": "unknown candidate"}])
    chosen_candidate = selected_candidate or (candidates[0] if candidates else None)

    requirement = db.get(Requirement, scheme.requirement_id)
    if requirement is None:
        raise AppError(404, "NOT_FOUND", "需求不存在", scheme.requirement_id)
    baseline = db.get(RequirementBaseline, scheme.baseline_id)
    profile = (baseline.profile_json or {}) if baseline is not None else {}
    baseline_constraints = [c for c in (profile.get("constraints") or []) if isinstance(c, dict)]
    all_evidence_ids = [
        e_id for e_id in db.scalars(
            select(EvidenceRef.id).where(EvidenceRef.scheme_id == scheme.id)
        ).all()
    ]

    classification = category_in or classify_feedback(
        comment=comment, trial_result=trial_result_raw, new_constraints=new_constraints_raw,
        confirm_baseline_change=confirm, selected_candidate_id=selected_candidate_id, rating=rating,
    )
    route_to = FEEDBACK_ROUTE_TO.get(classification, "new_run")
    next_action = "no_action"
    new_scheme_id: str | None = None
    new_baseline_id: str | None = None
    failure: dict[str, Any] | None = None
    follow_up: list[str] = []
    message_text = ""
    action_note = ""
    requires_confirmation = False
    baseline_change = False
    affected_constraints: list[str] = []
    affected_candidate_ids = [c.id for c in candidates]
    selected_impact = [selected_candidate] if selected_candidate is not None else candidates

    # ---- REQUIREMENT_CHANGE：先校验（无效则 422 且不落任何反馈/基线）
    normalized_new: list[dict[str, Any]] | None = None
    if classification == "REQUIREMENT_CHANGE" and confirm:
        normalized_new, errors = _validate_new_constraints(new_constraints_raw, baseline_constraints)
        if errors:
            raise AppError(422, "VALIDATION_ERROR", "new_constraints 校验失败，未变更基线、未生成新版本",
                           errors=errors + [{"field": "confirm_baseline_change", "reason": "约束无效，需修正后重试"}])
        if not normalized_new:
            raise AppError(422, "VALIDATION_ERROR", "confirm_baseline_change=true 时必须提供有效的 new_constraints",
                           errors=[{"field": "new_constraints", "reason": "required"}])

    try:
        # ================================================================ 各类路由
        if classification == "INSUFFICIENT_INFO":
            requirement.status = REQ_CLARIFYING
            requirement.progress = min(int(requirement.progress or 0), 25) or 20
            requirement.error_message = ""
            raw_gaps = profile.get("gap_questions") or []
            for q in raw_gaps:
                text_q = q if isinstance(q, str) else (q.get("question") or q.get("text") or q.get("message") or "")
                if text_q and text_q not in follow_up:
                    follow_up.append(str(text_q))
            for q in GENERIC_FOLLOW_UPS:
                if len(follow_up) >= 3:
                    break
                if q not in follow_up:
                    follow_up.append(q)
            follow_up = follow_up[:4]
            message_text = ("已收到反馈，当前信息不足以继续优化。为继续推进方案，请补充以下信息：\n"
                            + "\n".join(f"{i + 1}. {q}" for i, q in enumerate(follow_up)))
            _add_assistant_message(db, requirement, message_text, {
                "feedback_classification": classification, "scheme_id": scheme.id, "scheme_version": scheme.version_no,
                "follow_up_questions": follow_up, "user_comment": comment[:500],
            })
            next_action = "clarify"
            action_note = "需求回到澄清状态，已追加助手追问；未创建新方案版本。"
            write_audit(db, actor=actor, action="feedback.triage", object_type="scheme", object_id=scheme.id,
                        object_version=f"v{scheme.version_no}.0", summary="反馈分诊：INSUFFICIENT_INFO → 澄清",
                        detail={"classification": classification, "route_to": route_to, "next_action": next_action,
                                "scheme_id": scheme.id, "comment": comment[:500], "selected_candidate_id": selected_candidate_id})

        elif classification == "REQUIREMENT_CHANGE" and (not confirm or not normalized_new):
            baseline_change = True
            requires_confirmation = True
            route_to = "clarifying_new_baseline"
            requirement.status = REQ_CLARIFYING
            requirement.progress = min(int(requirement.progress or 0), 35) or 30
            requirement.error_message = ""
            proposed_codes: list[str] = []
            if isinstance(new_constraints_raw, list):
                for item in new_constraints_raw:
                    if isinstance(item, dict) and item.get("property_code"):
                        proposed_codes.append(str(item["property_code"]))
            affected_constraints = sorted(set(proposed_codes))
            follow_up = [
                "请确认是否将以下需求变更写入新需求基线并重新执行 G0、重新匹配产品库："
                + ("、".join(affected_constraints) if affected_constraints else "（未提供结构化 new_constraints，请补充目标属性/运算符/数值/条件）") + "；",
                "确认后需提交 confirm_baseline_change=true 与有效 new_constraints；系统将新建基线版本与关联旧方案的新方案版本，旧基线、旧方案与旧报告保持不变；",
                "影响分析：受影响约束=" + ("、".join(affected_constraints) or "待确认")
                + "；受影响候选=" + "、".join(f"#{c.rank_no} {c.title}" for c in candidates)
                + "；受影响证据=" + str(len(all_evidence_ids)) + " 条；既有试验回写=" + str(_existing_trials(db, requirement.id)) + " 条。",
            ]
            message_text = ("该反馈被分诊为需求变更（REQUIREMENT_CHANGE）。按影响分析，需先确认新基线并重新执行 G0，"
                            "确认前不会修改旧基线/旧方案，也不会生成新版本。\n" + "\n".join(f"- {q}" for q in follow_up))
            _add_assistant_message(db, requirement, message_text, {
                "feedback_classification": classification, "scheme_id": scheme.id, "scheme_version": scheme.version_no,
                "follow_up_questions": follow_up, "requires_confirmation": True,
                "impact_preview": {"affected_constraints": affected_constraints, "baseline_change": True,
                                   "existing_trials": _existing_trials(db, requirement.id)},
            })
            next_action = "confirm_baseline_change"
            action_note = "需求变更待用户确认；已展示影响分析并追问确认，未修改旧基线、未创建新版本。"
            write_audit(db, actor=actor, action="feedback.triage", object_type="scheme", object_id=scheme.id,
                        object_version=f"v{scheme.version_no}.0", summary="反馈分诊：REQUIREMENT_CHANGE → 待确认新基线",
                        detail={"classification": classification, "route_to": route_to, "next_action": next_action,
                                "scheme_id": scheme.id, "comment": comment[:500], "affected_constraints": affected_constraints})

        elif classification == "REQUIREMENT_CHANGE":
            # ---- 已确认：新建基线 → 重新匹配 → 关联旧版新方案
            assert normalized_new is not None
            baseline_change = True
            affected_constraints = sorted({nc["property_code"] for nc in normalized_new})
            old_baseline = baseline
            max_b_ver = db.scalar(
                select(func.max(RequirementBaseline.version_no)).where(
                    RequirementBaseline.requirement_id == requirement.id)
            ) or 0
            new_ver = int(max_b_ver) + 1
            merged_constraints = _merge_constraints(baseline_constraints, normalized_new)
            new_profile = copy.deepcopy(profile)
            new_profile["constraints"] = merged_constraints
            new_profile["source"] = new_profile.get("source") or "feedback"
            new_profile["feedback_revision"] = {
                "from_baseline_id": old_baseline.id if old_baseline is not None else None,
                "from_version_no": old_baseline.version_no if old_baseline is not None else None,
                "comment": comment[:500], "confirmed_by": actor.id, "confirmed_at": _iso(now),
                "new_constraints": normalized_new,
            }
            # 旧基线保留（is_current=False），绝不原地修改
            for old in db.scalars(select(RequirementBaseline).where(
                    RequirementBaseline.requirement_id == requirement.id,
                    RequirementBaseline.is_current == True)).all():  # noqa: E712
                old.is_current = False
            new_baseline = RequirementBaseline(
                requirement_id=requirement.id, version_no=new_ver, profile_json=new_profile,
                weight_json=(old_baseline.weight_json if old_baseline is not None else {}) or {},
                change_reason=f"反馈驱动需求变更：{comment[:300] or '（无文字说明）'}",
                schema_version=(old_baseline.schema_version if old_baseline is not None else "1.0") or "1.0",
                confirmed_by=actor.id, confirmed_at=now, is_current=True,
            )
            new_baseline.tenant_id = requirement.tenant_id
            db.add(new_baseline)
            db.flush()
            new_baseline_id = new_baseline.id
            requirement.current_baseline_id = new_baseline.id
            requirement.status = REQ_BASELINE_CONFIRMED
            requirement.progress = 40
            requirement.error_message = ""
            record_approval(
                db, actor=actor, target_type="requirement_baseline", target_id=new_baseline.id,
                target_version=f"v{new_ver}.0", gate="G0", decision="approved",
                comment=f"用户反馈中明确确认基线变更并授权重走 G0：{comment[:500]}",
                tenant_id=requirement.tenant_id,
            )
            write_audit(
                db, actor=actor, action="requirement.baseline_created", object_type="requirement_baseline",
                object_id=new_baseline.id, object_version=f"v{new_ver}.0",
                summary=f"反馈驱动新建需求基线 v{new_ver}.0（旧基线 v{(old_baseline.version_no if old_baseline is not None else 0)}.0 保留）",
                detail={"requirement_id": requirement.id, "old_baseline_id": old_baseline.id if old_baseline is not None else None,
                        "new_baseline_id": new_baseline.id, "new_constraints": normalized_new,
                        "scheme_id": scheme.id, "comment": comment[:500], "source": "feedback"},
            )
            out = _try_generate(
                db, actor, requirement, new_baseline,
                authorize_external=bool(new_profile.get("external_exploration_authorized")),
                preferred_product_id=None, force_route=None, parent_scheme_id=scheme.id,
            )
            if out.get("ok"):
                new_scheme_id = out["scheme_id"]
                next_action = "new_version_created"
                action_note = f"已新建需求基线 v{new_ver}.0 并生成关联旧版的新方案版本。"
                route_to = "new_baseline_and_scheme"
            else:
                failure = _failure_dict(out)
                if failure["code"] == "EXTERNAL_AUTHORIZATION_REQUIRED":
                    next_action = "authorize_external"
                    route_to = "researching"
                    action_note = f"已新建需求基线 v{new_ver}.0；无 R1/R2 路径，需用户授权库外探索后才能生成新方案。"
                else:
                    next_action = "supplement_evidence"
                    route_to = "evidence_review"
                    action_note = f"已新建需求基线 v{new_ver}.0，但证据不足未能生成新方案（需求标记为待补证）。"
            write_audit(db, actor=actor, action="feedback.requirement_change_applied", object_type="scheme",
                        object_id=scheme.id, object_version=f"v{scheme.version_no}.0",
                        summary="反馈分诊：已确认需求变更，创建新基线并尝试生成新方案版本",
                        detail={"classification": classification, "route_to": route_to, "next_action": next_action,
                                "new_baseline_id": new_baseline_id, "new_scheme_id": new_scheme_id,
                                "affected_constraints": affected_constraints, "failure": failure})

        elif classification == "SWITCH_PRODUCT":
            preferred = chosen_candidate.product_id if chosen_candidate is not None else None
            if selected_candidate is not None:
                affected_candidate_ids = [selected_candidate.id]
            out = _try_generate(
                db, actor, requirement, baseline,
                authorize_external=bool(profile.get("external_exploration_authorized")),
                preferred_product_id=preferred, force_route=None, parent_scheme_id=scheme.id,
            )
            if out.get("ok"):
                new_scheme_id = out["scheme_id"]
                next_action = "new_version_created"
                route_to = "matching"
                action_note = "已按同一基线重新匹配产品库（优先指定候选产品）并生成新方案版本；旧版本保留。"
            else:
                failure = _failure_dict(out)
                if failure["code"] == "EXTERNAL_AUTHORIZATION_REQUIRED":
                    next_action = "authorize_external"
                    route_to = "researching"
                    action_note = "产品重配未找到 R1/R2 路径，需用户授权库外探索；未生成新版本。"
                else:
                    next_action = "supplement_evidence"
                    route_to = "evidence_review"
                    action_note = "产品重配因证据不足未生成新方案；需求标记为待补证。"
            write_audit(db, actor=actor, action="feedback.triage", object_type="scheme", object_id=scheme.id,
                        object_version=f"v{scheme.version_no}.0",
                        summary=f"反馈分诊：SWITCH_PRODUCT → {'新版本已生成' if new_scheme_id else '未生成新版本'}",
                        detail={"classification": classification, "route_to": route_to, "next_action": next_action,
                                "preferred_product_id": preferred, "selected_candidate_id": selected_candidate_id,
                                "new_scheme_id": new_scheme_id, "failure": failure, "comment": comment[:500]})

        elif classification == "IMPROVE_PROPERTY":
            affected_candidate_ids = [chosen_candidate.id] if chosen_candidate is not None else []
            preferred = chosen_candidate.product_id if chosen_candidate is not None else None
            if preferred is None:
                preferred = next((c.product_id for c in candidates if c.product_id), None)
            # 受影响约束：所选候选的残余缺口/未满足项
            for c in selected_impact:
                for row in (c.coverage_matrix_json or []):
                    if isinstance(row, dict) and not row.get("is_gate") and row.get("status") != "met":
                        code = row.get("property_code") or row.get("constraint_id")
                        if code and code not in affected_constraints:
                            affected_constraints.append(str(code))
            if preferred is not None:
                out = _try_generate(
                    db, actor, requirement, baseline, authorize_external=False,
                    preferred_product_id=preferred, force_route="R2", parent_scheme_id=scheme.id,
                )
            else:
                requirement.status = REQ_NEEDS_EVIDENCE
                requirement.error_message = "反馈要求提升物性，但所选候选没有可锁定的现有基体/产品，无法执行 R2 同基体优化；可授权库外探索。"
                requirement.progress = 60 if (requirement.progress or 0) >= 60 else max(requirement.progress or 0, 40)
                out = {"ok": False, "code": "EVIDENCE_INSUFFICIENT", "http_status": 422,
                       "message": "无法锁定同基体优化起点", "detail": requirement.error_message, "new_scheme_id": None}
            if out.get("ok"):
                new_scheme_id = out["scheme_id"]
                next_action = "new_version_created"
                route_to = "optimizing"
                action_note = "已在所选候选的原基体与目标差距上创建关联旧版的新 R2 修订草稿；旧基线、旧配方与旧报告保持不变。"
            else:
                failure = _failure_dict(out)
                if failure["code"] == "EXTERNAL_AUTHORIZATION_REQUIRED":
                    next_action = "authorize_external"
                    route_to = "researching"
                    action_note = "同基体优化需库外证据授权，未生成新版本。"
                else:
                    next_action = "authorize_external"
                    route_to = "researching"
                    action_note = "所选候选在原基体上无适用且证据可核验的 Playbook，未生成新版本；建议改用库外探索（EXTERNAL_EXPLORATION）反馈或补充证据。"
            write_audit(db, actor=actor, action="feedback.triage", object_type="scheme", object_id=scheme.id,
                        object_version=f"v{scheme.version_no}.0",
                        summary=f"反馈分诊：IMPROVE_PROPERTY → {'新 R2 版本已生成' if new_scheme_id else '未生成新版本'}",
                        detail={"classification": classification, "route_to": route_to, "next_action": next_action,
                                "preferred_product_id": preferred, "selected_candidate_id": selected_candidate_id,
                                "affected_constraints": affected_constraints, "new_scheme_id": new_scheme_id,
                                "failure": failure, "comment": comment[:500]})

        elif classification == "EXTERNAL_EXPLORATION":
            route_to = "researching"
            out = _try_generate(
                db, actor, requirement, baseline, authorize_external=True,
                preferred_product_id=None, force_route="R3", parent_scheme_id=scheme.id,
            )
            if out.get("ok"):
                new_scheme_id = out["scheme_id"]
                next_action = "new_version_created"
                action_note = "已获授权进入 R3 库外探索并生成关联旧版的探索性方案版本；候选仅作方向参考，不构成 FTO/可商用结论。"
            else:
                failure = _failure_dict(out)
                next_action = "supplement_evidence"
                route_to = "evidence_review"
                action_note = "已获授权进入 R3，但检索不可用/证据不足，输出 No-go；未生成新版本，需求标记为待补证。"
            write_audit(db, actor=actor, action="feedback.triage", object_type="scheme", object_id=scheme.id,
                        object_version=f"v{scheme.version_no}.0",
                        summary=f"反馈分诊：EXTERNAL_EXPLORATION → {'探索性新版本已生成' if new_scheme_id else 'No-go/证据不足'}",
                        detail={"classification": classification, "route_to": route_to, "next_action": next_action,
                                "authorize_external": True, "new_scheme_id": new_scheme_id, "failure": failure,
                                "comment": comment[:500]})

        elif classification == "DATA_QUALITY":
            requirement.status = REQ_NEEDS_EVIDENCE
            requirement.error_message = f"反馈数据/证据质量问题，待知识运营与质量复核：{comment[:200]}"
            requirement.progress = 60 if (requirement.progress or 0) >= 60 else max(requirement.progress or 0, 40)
            users = db.scalars(select(User).where(
                User.tenant_id == actor.tenant_id, User.active == True,  # noqa: E712
                User.role.in_([ROLE_KNOWLEDGE, ROLE_ADMIN]),
            )).all()
            for u in users:
                db.add(Notification(
                    tenant_id=actor.tenant_id, user_id=u.id,
                    title=f"数据/证据质量反馈待复核 · {requirement.code}",
                    body=(f"方案 v{scheme.version_no}.0 收到数据/证据质量反馈（提交人：{actor.name}）：{comment[:600]}\n"
                          "请知识运营/管理员复核引用、资产版本与价格有效期，必要时修订知识或触发新版本。"),
                    link=f"/requirements/{requirement.id}", category="data_quality",
                ))
            follow_up = ["请指出具体证据引用/字段与期望值，便于知识运营与质量复核；如需复现，请附原报告条款定位。"]
            _add_assistant_message(db, requirement, "该反馈被分诊为数据/证据质量问题，已通知知识运营管理员与平台管理员复核；"
                                                     "未修改基线、配方或原方案，复核结论将产生新版本。", {
                "feedback_classification": classification, "scheme_id": scheme.id,
                "scheme_version": scheme.version_no, "notified_user_ids": [u.id for u in users],
            })
            next_action = "review_data_quality"
            route_to = "evidence_review"
            action_note = "需求标记为待补证，已通知知识运营/管理员复核；未修改基线、配方或原方案。"
            write_audit(db, actor=actor, action="feedback.triage", object_type="scheme", object_id=scheme.id,
                        object_version=f"v{scheme.version_no}.0", summary="反馈分诊：DATA_QUALITY → 证据/知识复核",
                        detail={"classification": classification, "route_to": route_to, "next_action": next_action,
                                "scheme_id": scheme.id, "comment": comment[:500],
                                "notified": [u.id for u in users]})

        else:  # NOISE_OR_NEW_RUN
            route_to = "new_run"
            next_action = "no_action"
            action_note = "记录为普通反馈/另起任务，不修改需求、基线、方案或报告；如需新任务请新建需求。"
            write_audit(db, actor=actor, action="feedback.triage", object_type="scheme", object_id=scheme.id,
                        object_version=f"v{scheme.version_no}.0", summary="反馈分诊：NOISE_OR_NEW_RUN → 仅记录",
                        detail={"classification": classification, "route_to": route_to, "next_action": next_action,
                                "scheme_id": scheme.id, "comment": comment[:500]})

        # ================================================================ 影响分析与分诊摘要
        existing_trials = _existing_trials(db, requirement.id)
        cost_affected = any(c.get("property_code") == "cost" for c in baseline_constraints) or "cost" in affected_constraints
        triage_summary = (
            f"用户原话：“{(comment[:160] or '（仅评分/试验结果，无文字说明）')}”；关联旧方案 v{scheme.version_no}.0"
            f"（{scheme.route_code}，旧状态 {scheme.status}）。"
            f"分诊为 {classification}（{FEEDBACK_LABELS.get(classification, classification)}），路由 {route_to}。{action_note}"
        )
        impact = {
            "classification": classification,
            "classification_label": FEEDBACK_LABELS.get(classification, classification),
            "route_to": route_to,
            "next_action": next_action,
            "triage_summary": triage_summary,
            "source_quote": comment[:300],
            "scheme_id": scheme.id,
            "scheme_version": scheme.version_no,
            "scheme_version_label": f"v{scheme.version_no}.0",
            "old_scheme_status": scheme.status,
            "affected_constraints": affected_constraints or [str(c.get("property_code")) for c in baseline_constraints],
            "affected_candidates": [_cand_ref(c) for c in selected_impact] if selected_impact else [],
            "affected_evidence": all_evidence_ids,
            "affected_cost": cost_affected,
            "existing_trials": existing_trials,
            "baseline_change": baseline_change,
            "requires_confirmation": requires_confirmation,
            "new_baseline_id": new_baseline_id,
            "new_scheme_id": new_scheme_id,
            "follow_up": follow_up,
            "failure": failure,
            "authorize_external_required": bool(failure and failure.get("code") == "EXTERNAL_AUTHORIZATION_REQUIRED"),
            "no_go": bool(failure and failure.get("code") == "EVIDENCE_INSUFFICIENT"),
            "new_constraints": normalized_new,
            "old_baseline_id": baseline.id if baseline is not None else None,
        }

        fb = Feedback(
            tenant_id=requirement.tenant_id, requirement_id=requirement.id, scheme_id=scheme.id,
            actor_id=actor.id, rating=rating, comment=comment, trial_result=_normalize_trial(trial_result_raw),
            category=(category_in or classification), classification=classification, route_to=route_to,
            impact_json=impact, new_scheme_id=new_scheme_id, new_baseline_id=new_baseline_id, created_at=now,
        )
        db.add(fb)
        db.flush()
        write_audit(
            db, actor=actor, action="feedback.submitted", object_type="scheme", object_id=scheme.id,
            object_version=f"v{scheme.version_no}.0",
            summary=f"提交反馈并分诊为 {classification}（{route_to}）",
            detail={"feedback_id": fb.id, "classification": classification, "route_to": route_to,
                    "next_action": next_action, "rating": rating, "new_scheme_id": new_scheme_id,
                    "new_baseline_id": new_baseline_id, "selected_candidate_id": selected_candidate_id,
                    "baseline_changed": baseline_change, "failure": failure},
        )
        db.commit()
        db.refresh(requirement)
    except AppError:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise

    return {
        "feedback_id": fb.id,
        "scheme_id": scheme.id,
        "classification": classification,
        "classification_label": FEEDBACK_LABELS.get(classification, classification),
        "route_to": route_to,
        "impact": impact,
        "triage_summary": triage_summary,
        "next_action": next_action,
        "new_scheme_id": new_scheme_id,
        "new_baseline_id": new_baseline_id,
        "requirement_status": requirement.status,
        "requirement_status_label": REQUIREMENT_STATUS_LABELS.get(requirement.status, requirement.status),
        "failure": failure,
        "follow_up": follow_up,
        "selected_candidate_id": selected_candidate_id,
        "feedback": {
            "id": fb.id, "rating": fb.rating, "comment": fb.comment, "category": fb.category,
            "classification": fb.classification, "route_to": fb.route_to, "impact": fb.impact_json,
            "new_scheme_id": fb.new_scheme_id, "new_baseline_id": fb.new_baseline_id,
            "created_at": _iso(fb.created_at),
        },
    }
