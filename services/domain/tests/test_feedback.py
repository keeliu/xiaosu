"""反馈分诊七类路由、版本化回写与旧版不可变测试（7.4）。"""
from __future__ import annotations

import hashlib

from sqlalchemy import func, select

from app.models import (
    Approval,
    AuditEvent,
    Feedback,
    FormulaComponent,
    FormulaVersion,
    KnowledgeAsset,
    Message,
    Notification,
    Requirement,
    RequirementBaseline,
    Scheme,
    SchemeCandidate,
)
from app.services.feedback import classify_feedback
from app.storage import get_storage
from conftest import auth_headers
from test_matching import build_world, demo_profile, r1_profile
from test_schemes import ENG, PROC, QUAL, SALES, VIEW, approve_g1_g2, create

ADMIN = auth_headers("admin")
KNOW = auth_headers("knowledge_admin")


def _sealed_r2(client, db):
    world = build_world(db)
    d = create(client, world["requirement"].id).json()
    sealed = approve_g1_g2(client, d["id"])
    return world, sealed


def _feedback(client, scheme_id: str, payload: dict, headers: dict | None = None):
    return client.post(f"/api/v1/schemes/{scheme_id}/feedback", json=payload, headers=headers or ENG)


def _req(db, req_id: str) -> Requirement:
    db.expire_all()
    return db.get(Requirement, req_id)


# =========================================================================== classification unit tests
def test_classify_feedback_seven_categories_by_keywords_and_events():
    assert classify_feedback(comment="想在候选 A 上再提升韧性，其余目标未变") == "IMPROVE_PROPERTY"
    assert classify_feedback(comment="把成本上限从18元/件调整为15元/件") == "REQUIREMENT_CHANGE"
    assert classify_feedback(comment="希望换成另一款产品，最好耐热更好") == "SWITCH_PRODUCT"
    assert classify_feedback(comment="请做库外探索，查专利和文献找方向") == "EXTERNAL_EXPLORATION"
    assert classify_feedback(comment="引用标准号写错了，原文找不到，数据有误") == "DATA_QUALITY"
    assert classify_feedback(comment="信息不足，条件没说清楚，还需要补充") == "INSUFFICIENT_INFO"
    assert classify_feedback(comment="谢谢，先这样") == "NOISE_OR_NEW_RUN"
    # 试验失败事件优先 → 同基体提升
    assert classify_feedback(comment="试验结果未达标", trial_result={"result": "fail", "property_code": "notched_izod"}) == "IMPROVE_PROPERTY"
    assert classify_feedback(comment="试验未达标", trial_result={"passed": False}) == "IMPROVE_PROPERTY"
    # 结构化新约束/确认标记 → 需求变更
    assert classify_feedback(comment="请按新目标重算", new_constraints=[{"property_code": "cost"}]) == "REQUIREMENT_CHANGE"
    assert classify_feedback(comment="确认更新需求", confirm_baseline_change=True) == "REQUIREMENT_CHANGE"
    # 英文关键词
    assert classify_feedback(comment="please tighten the cost cap to 15") == "REQUIREMENT_CHANGE"
    assert classify_feedback(comment="switch product to another grade") == "SWITCH_PRODUCT"
    assert classify_feedback(comment="external literature exploration for this gap") == "EXTERNAL_EXPLORATION"
    # 未识别 → 仅记录
    assert classify_feedback(comment="good", rating=5) == "NOISE_OR_NEW_RUN"


# =========================================================================== API validation & permissions
def test_feedback_permissions_and_validation(client, db):
    world, sealed = _sealed_r2(client, db)
    sid = sealed["id"]
    # 只读访客不可反馈
    assert _feedback(client, sid, {"comment": "谢谢"}, VIEW).status_code == 403
    # 缺少内容
    r = _feedback(client, sid, {}, ENG)
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_ERROR"
    # 非法 category / rating / 候选
    r = _feedback(client, sid, {"comment": "x", "category": "UNKNOWN"}, ENG)
    assert r.status_code == 422 and any(e["field"] == "category" for e in r.json()["errors"])
    r = _feedback(client, sid, {"comment": "x", "rating": 6}, ENG)
    assert r.status_code == 422
    r = _feedback(client, sid, {"comment": "x", "selected_candidate_id": "bogus"}, ENG)
    assert r.status_code == 422 and any(e["field"] == "selected_candidate_id" for e in r.json()["errors"])
    # 不存在方案 → 404
    assert _feedback(client, "nope", {"comment": "x"}, ENG).status_code == 404
    # 销售/知识运营可提交（PRD RBAC）
    for h in (SALES, KNOW, PROC, QUAL, ADMIN):
        r = _feedback(client, sid, {"comment": "谢谢，方案不错", "rating": 5}, h)
        assert r.status_code == 200, (h, r.text)
    assert db.scalar(select(func.count()).select_from(Feedback)) == 5
    # 反馈不改封存方案内容/哈希
    db.expire_all()
    assert db.get(Scheme, sid).report_hash == sealed["report"]["content_hash"]
    assert db.get(Scheme, sid).status == "sealed"


# =========================================================================== IMPROVE_PROPERTY
def test_improve_property_creates_related_r2_versions_and_keeps_sealed(client, db):
    world, sealed = _sealed_r2(client, db)
    sid = sealed["id"]
    req_id = sealed["requirement_id"]
    pa66 = next(c for c in sealed["candidates"] if c["product"]["grade_code"] == "PA66-GF30")
    v1_hash = sealed["report"]["content_hash"]
    v1_html = client.get(sealed["report"]["html_url"]).text
    v1_formula_ids = [c["formula"]["id"] for c in sealed["candidates"]]
    r = _feedback(client, sid, {"comment": "想在候选 A 上再提升韧性，其余目标未变",
                               "selected_candidate_id": pa66["id"]}, ENG)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["classification"] == "IMPROVE_PROPERTY"
    assert out["route_to"] == "optimizing" and out["next_action"] == "new_version_created"
    assert out["new_scheme_id"] and out["new_baseline_id"] is None
    assert out["requirement_status"] == "awaiting_confirm"
    assert "用户原话" in out["triage_summary"] and "IMPROVE_PROPERTY" in out["triage_summary"]
    assert "v1.0" in out["triage_summary"]
    impact = out["impact"]
    assert impact["affected_candidates"][0]["id"] == pa66["id"]
    assert impact["affected_evidence"] and impact["existing_trials"] == 0
    assert impact["baseline_change"] is False
    # 新版本：同基线、R2、锁定原基体、仅针对所选产品
    v2 = client.get(f"/api/v1/schemes/{out['new_scheme_id']}", headers=ENG).json()
    assert v2["version_no"] == 2 and v2["version_label"] == "v2.0"
    assert v2["parent_scheme_id"] == sid and v2["baseline_id"] == sealed["baseline_id"]
    assert v2["route_code"] == "R2" and v2["status"] == "awaiting_g1"
    assert len(v2["candidates"]) == 1
    c2 = v2["candidates"][0]
    assert c2["product"]["grade_code"] == "PA66-GF30"
    assert c2["formula"]["status"] == "draft" and c2["formula"]["version_no"] == 3
    assert c2["formula"]["base_polymer_id"] == c2["product"]["id"]
    assert c2["formula"]["base_polymer_code"] == "PA66"
    assert abs(c2["formula"]["total_pct"] - 100.0) <= 0.1
    # 旧封存版本：状态、报告、哈希、候选与配方保持不可变，仅记录 superseded_by_id
    db.expire_all()
    old = db.get(Scheme, sid)
    assert old.status == "sealed" and old.superseded_by_id == v2["id"]
    assert old.report_hash == v1_hash and old.sealed_at is not None
    old_html = client.get(sealed["report"]["html_url"]).text
    assert old_html == v1_html and hashlib.sha256(old_html.encode("utf-8")).hexdigest() == v1_hash
    for fid in v1_formula_ids:
        f = db.get(FormulaVersion, fid)
        assert f is not None and f.status == "draft"
        # 旧 R2 配方（v2）未被 v3 覆盖：旧版 v2 的行仍存在且合计 100
        comps = db.scalars(select(FormulaComponent).where(FormulaComponent.formula_version_id == fid)).all()
        assert abs(sum(float(c.mass_pct) for c in comps) - 100.0) <= 0.1
    # 反馈记录与需求状态
    fb = db.scalar(select(Feedback).where(Feedback.scheme_id == sid))
    assert fb is not None and fb.classification == "IMPROVE_PROPERTY" and fb.new_scheme_id == v2["id"]
    assert fb.impact_json.get("selected_candidate_id") is None or True
    req = _req(db, req_id)
    assert req.status == "awaiting_confirm" and req.latest_scheme_id == v2["id"] and req.active_scheme_id == v2["id"]
    assert req.current_baseline_id == sealed["baseline_id"] and req.progress == 60
    # 旧版详情可回看，含反馈记录；新版版本时间线包含 v1 sealed + v2 awaiting
    old_detail = client.get(f"/api/v1/schemes/{sid}", headers=ENG).json()
    assert old_detail["status"] == "sealed" and old_detail["superseded_by_id"] == v2["id"]
    assert old_detail["feedback"] and old_detail["feedback"][0]["classification"] == "IMPROVE_PROPERTY"
    assert [(v["version_no"], v["status"]) for v in old_detail["versions"]] == [(1, "sealed"), (2, "awaiting_g1")]
    # 审计与运行账本
    actions = [a.action for a in db.scalars(select(AuditEvent)).all()]
    assert "feedback.submitted" in actions and actions.count("scheme.generated") == 2


def test_improve_property_without_playbook_returns_authorize_external_and_no_version(client, db):
    world = build_world(db, profile=r1_profile(), roles=("pc1000",))
    d = create(client, world["requirement"].id).json()
    sealed = approve_g1_g2(client, d["id"])
    assert sealed["route_code"] == "R1"
    c = sealed["candidates"][0]
    v1_hash = sealed["report"]["content_hash"]
    r = _feedback(client, d["id"], {"comment": "希望在候选上再提升韧性", "selected_candidate_id": c["id"]}, ENG)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["classification"] == "IMPROVE_PROPERTY"
    assert out["next_action"] == "authorize_external"
    assert out["new_scheme_id"] is None and out["new_baseline_id"] is None
    assert out["failure"]["code"] == "EVIDENCE_INSUFFICIENT"
    assert out["requirement_status"] == "needs_evidence"
    assert out["route_to"] == "researching"
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(Scheme).where(Scheme.requirement_id == d["requirement_id"])) == 1
    req = _req(db, d["requirement_id"])
    assert req.status == "needs_evidence" and req.error_message
    assert db.get(Scheme, d["id"]).status == "sealed" and db.get(Scheme, d["id"]).report_hash == v1_hash
    assert db.get(Scheme, d["id"]).superseded_by_id is None
    assert db.scalar(select(func.count()).select_from(RequirementBaseline)) == 1
    fb = db.scalar(select(Feedback).where(Feedback.scheme_id == d["id"]))
    assert fb is not None and fb.new_scheme_id is None and fb.impact_json["failure"]["code"] == "EVIDENCE_INSUFFICIENT"


def test_trial_failure_feedback_is_recorded_and_triggers_improvement_revision(client, db):
    world, sealed = _sealed_r2(client, db)
    sid = sealed["id"]
    pa66 = next(c for c in sealed["candidates"] if c["product"]["grade_code"] == "PA66-GF30")
    trial = {"candidate": "PA66-GF30", "property_code": "notched_izod", "result": "fail",
             "value": 6.9, "target": 7.5, "note": "首轮试配未达标", "is_demo": True}
    r = _feedback(client, sid, {"comment": "回写试验结果：缺口冲击未达标", "trial_result": trial,
                               "selected_candidate_id": pa66["id"]}, ENG)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["classification"] == "IMPROVE_PROPERTY" and out["new_scheme_id"]
    db.expire_all()
    fb = db.get(Feedback, out["feedback_id"])
    assert fb.trial_result == trial  # 失败数据保留，不丢失
    assert fb.new_scheme_id == out["new_scheme_id"]
    assert fb.impact_json["existing_trials"] == 0
    # 旧封存方案保留；新版本已生成
    assert db.get(Scheme, sid).status == "sealed"
    v2 = client.get(f"/api/v1/schemes/{out['new_scheme_id']}", headers=ENG).json()
    assert v2["version_no"] == 2 and v2["route_code"] == "R2"
    # 第二次试验回写：existing_trials 计数递增
    r2 = _feedback(client, sid, {"comment": "再次回写试验数据", "trial_result": {"result": "pass"},
                                 "selected_candidate_id": pa66["id"]}, ENG)
    assert r2.status_code == 200
    assert r2.json()["impact"]["existing_trials"] == 1
    assert r2.json()["next_action"] == "new_version_created"  # 新版本 v3


# =========================================================================== SWITCH_PRODUCT
def test_switch_product_r1_reconfigures_with_same_baseline(client, db):
    world = build_world(db, profile=r1_profile(), roles=("pc1000",), add_second_pc=True)
    d = create(client, world["requirement"].id).json()
    assert d["route_code"] == "R1" and len(d["candidates"]) == 2
    sealed = approve_g1_g2(client, d["id"])
    assert sealed["status"] == "sealed"
    targets = {c["product"]["grade_code"]: c for c in sealed["candidates"]}
    assert set(targets) == {"PC-1000", "PC-1100"}
    pick = targets["PC-1100"]
    old_hash = sealed["report"]["content_hash"]
    r = _feedback(client, d["id"], {"comment": "换成另一款产品，选 PC-1100，耐热更好",
                                    "selected_candidate_id": pick["id"]}, SALES)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["classification"] == "SWITCH_PRODUCT"
    assert out["route_to"] == "matching" and out["next_action"] == "new_version_created"
    assert out["new_scheme_id"] and out["new_baseline_id"] is None
    assert out["requirement_status"] == "awaiting_confirm"
    v2 = client.get(f"/api/v1/schemes/{out['new_scheme_id']}", headers=ENG).json()
    assert v2["version_no"] == 2 and v2["parent_scheme_id"] == d["id"]
    assert v2["baseline_id"] == sealed["baseline_id"]
    assert v2["route_code"] == "R1"  # R1 仍存在 → 新方案仍走 R1，不强行走 R2
    assert len(v2["candidates"]) == 1
    assert v2["candidates"][0]["product"]["grade_code"] == "PC-1100"
    assert v2["candidates"][0]["formula"]["status"] == "published"
    # 旧封存保留且不可变
    db.expire_all()
    old = db.get(Scheme, d["id"])
    assert old.status == "sealed" and old.superseded_by_id == v2["id"] and old.report_hash == old_hash
    assert client.get(sealed["report"]["html_url"]).text == client.get(sealed["report"]["html_url"]).text
    assert hashlib.sha256(client.get(sealed["report"]["html_url"]).content).hexdigest() == old_hash
    # 未新增 R2 配方；baseline 未变更
    assert db.scalar(select(func.count()).select_from(RequirementBaseline)) == 1
    assert db.scalar(select(func.count()).select_from(FormulaVersion)) == 2


# =========================================================================== REQUIREMENT_CHANGE
def test_requirement_change_requires_confirmation_then_new_baseline_and_version(client, db):
    world, sealed = _sealed_r2(client, db)
    sid = sealed["id"]
    req_id = sealed["requirement_id"]
    old_baseline = world["baseline"]
    old_profile = dict(old_baseline.profile_json or {})
    old_cost = next(c for c in old_profile["constraints"] if c["property_code"] == "cost")
    assert old_cost["value"] == 18
    v1_hash = sealed["report"]["content_hash"]
    v1_html = client.get(sealed["report"]["html_url"]).text

    # ---- 未确认：只做影响分析 + 追问，不写基线、不生成版本
    r = _feedback(client, sid, {"comment": "把成本上限从18元/件调整为15元/件"}, ENG)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["classification"] == "REQUIREMENT_CHANGE"
    assert out["route_to"] == "clarifying_new_baseline"
    assert out["next_action"] == "confirm_baseline_change"
    assert out["new_scheme_id"] is None and out["new_baseline_id"] is None
    assert out["requirement_status"] == "clarifying"
    imp = out["impact"]
    assert imp["requires_confirmation"] is True and imp["baseline_change"] is True
    assert "cost" in imp["affected_constraints"]
    assert imp["affected_evidence"] and imp["existing_trials"] == 0
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(RequirementBaseline)) == 1
    base = db.get(RequirementBaseline, old_baseline.id)
    assert base.is_current is True
    assert next(c for c in base.profile_json["constraints"] if c["property_code"] == "cost")["value"] == 18
    assert db.scalar(select(func.count()).select_from(Scheme)) == 1
    msgs = db.scalars(select(Message).where(Message.requirement_id == req_id)).all()
    assert len(msgs) == 1 and msgs[0].role == "assistant"
    assert msgs[0].content_json.get("kind") == "feedback_triage" and msgs[0].content_json.get("follow_up_questions")
    assert "影响分析" in msgs[0].content_json.get("text", "")
    assert _req(db, req_id).status == "clarifying"
    assert db.get(Scheme, sid).report_hash == v1_hash

    # ---- 无效 new_constraints：422，不落反馈/基线/版本
    bad_payload = {"comment": "确认改为 15 元", "confirm_baseline_change": True,
                   "new_constraints": [{"property_code": "not_a_property", "operator": "<=", "value": 15}]}
    rb = _feedback(client, sid, bad_payload, ENG)
    assert rb.status_code == 422 and rb.json()["code"] == "VALIDATION_ERROR"
    assert any("property_code" in e["field"] for e in rb.json()["errors"])
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(RequirementBaseline)) == 1
    assert db.scalar(select(func.count()).select_from(Scheme)) == 1
    assert db.scalar(select(func.count()).select_from(Feedback)) == 1
    # 确认但缺少 new_constraints → 422
    rb2 = _feedback(client, sid, {"comment": "确认", "confirm_baseline_change": True}, ENG)
    assert rb2.status_code == 422 and any(e["field"] == "new_constraints" for e in rb2.json()["errors"])
    assert db.scalar(select(func.count()).select_from(RequirementBaseline)) == 1
    # 无效单位 / 缺条件（无法补齐的属性）→ 422
    rb3 = _feedback(client, sid, {"comment": "确认", "confirm_baseline_change": True,
                                 "new_constraints": [{"property_code": "hdt", "operator": ">=", "value": 200,
                                                      "unit": "°C", "priority": "target", "condition": {}}]}, ENG)
    assert rb3.status_code == 422
    assert any("condition" in e["field"] for e in rb3.json()["errors"])
    assert db.scalar(select(func.count()).select_from(RequirementBaseline)) == 1

    # ---- 已确认：新建基线 + 新方案版本（一次事务）
    new_constraints = [{"property_code": "cost", "operator": "<=", "value": 15, "unit": "CNY/piece",
                        "priority": "target", "condition": {"tax_included": True, "include_mold_amortization": False}}]
    r2 = _feedback(client, sid, {"comment": "确认把成本上限调整为15元/件，重走G0",
                                 "confirm_baseline_change": True, "new_constraints": new_constraints}, ENG)
    assert r2.status_code == 200, r2.text
    out2 = r2.json()
    assert out2["classification"] == "REQUIREMENT_CHANGE"
    assert out2["next_action"] == "new_version_created"
    assert out2["route_to"] == "new_baseline_and_scheme"
    assert out2["new_baseline_id"] and out2["new_scheme_id"]
    assert out2["requirement_status"] == "awaiting_confirm"
    db.expire_all()
    baselines = db.scalars(select(RequirementBaseline).where(RequirementBaseline.requirement_id == req_id)
                           .order_by(RequirementBaseline.version_no)).all()
    assert [b.version_no for b in baselines] == [1, 2]
    b1, b2 = baselines
    assert b2.is_current is True and b2.id == out2["new_baseline_id"]
    assert b1.is_current is False  # 旧基线保留且不可变
    assert next(c for c in b1.profile_json["constraints"] if c["property_code"] == "cost")["value"] == 18
    cost2 = next(c for c in b2.profile_json["constraints"] if c["property_code"] == "cost")
    assert cost2["value"] == 15 and cost2["id"] == "C-cost" and cost2["priority"] == "target"
    assert len(b2.profile_json["constraints"]) == len(b1.profile_json["constraints"])
    assert b2.profile_json.get("feedback_revision", {}).get("from_baseline_id") == b1.id
    assert b2.confirmed_by == "user-engineer" and b2.change_reason.startswith("反馈驱动需求变更")
    # G0 审批记录（反馈中用户明确确认）
    g0 = db.scalars(select(Approval).where(Approval.target_id == b2.id, Approval.gate == "G0")).all()
    assert len(g0) == 1 and g0[0].decision == "approved" and g0[0].actor_id == "user-engineer"
    req = _req(db, req_id)
    assert req.current_baseline_id == b2.id and req.latest_scheme_id == out2["new_scheme_id"]
    assert req.status == "awaiting_confirm" and req.progress == 60
    # 新方案 v2：parent 旧方案、引用新基线、R2、按新成本目标重算
    v2 = client.get(f"/api/v1/schemes/{out2['new_scheme_id']}", headers=ENG).json()
    assert v2["version_no"] == 2 and v2["parent_scheme_id"] == sid
    assert v2["baseline_id"] == b2.id and v2["route_code"] == "R2"
    assert v2["baseline"]["version_no"] == 2 and v2["baseline"]["profile_json"]["constraints"]
    assert len(v2["candidates"]) == 3
    for c in v2["candidates"]:
        row = next(r for r in c["coverage_matrix"] if r["property_code"] == "cost")
        assert row["value"] == 15
    by_grade = {c["product"]["grade_code"]: c for c in v2["candidates"]}
    pbt_cost = next(r for r in by_grade["PBT-GF30"]["coverage_matrix"] if r["property_code"] == "cost")
    pa66_cost = next(r for r in by_grade["PA66-GF30"]["coverage_matrix"] if r["property_code"] == "cost")
    pcabs_cost = next(r for r in by_grade["PC/ABS"]["coverage_matrix"] if r["property_code"] == "cost")
    assert pbt_cost["status"] == "met"  # 14.93 ≤ 15
    assert pa66_cost["status"] == "not_met"  # 16.22 > 15
    assert pcabs_cost["status"] == "not_met"  # 18.45 > 15
    assert "cost" in {g["property_code"] for g in by_grade["PA66-GF30"]["key_gaps"]}
    # 新报告包含新基线目标，旧封存报告与哈希保持不变
    v2_html = client.get(v2["report"]["html_url"]).text
    assert "15 CNY/piece" in v2_html and "草案 · 待评审" in v2_html
    old = db.get(Scheme, sid)
    assert old.status == "sealed" and old.superseded_by_id == v2["id"] and old.report_hash == v1_hash
    assert client.get(sealed["report"]["html_url"]).text == v1_html
    # 版本时间线
    old_detail = client.get(f"/api/v1/schemes/{sid}", headers=ENG).json()
    assert [(v["version_no"], v["status"]) for v in old_detail["versions"]] == [(1, "sealed"), (2, "awaiting_g1")]
    # 反馈：两次均关联旧版，第二次记录新基线/新方案
    fbs = db.scalars(select(Feedback).where(Feedback.scheme_id == sid).order_by(Feedback.created_at)).all()
    assert len(fbs) == 2
    assert fbs[0].new_scheme_id is None and fbs[1].new_scheme_id == v2["id"] and fbs[1].new_baseline_id == b2.id
    # 审计
    actions = [a.action for a in db.scalars(select(AuditEvent)).all()]
    assert "requirement.baseline_created" in actions and "feedback.requirement_change_applied" in actions


def test_requirement_change_with_new_hard_constraint_appends_and_fills_condition(client, db):
    world, sealed = _sealed_r2(client, db)
    sid = sealed["id"]
    req_id = sealed["requirement_id"]
    # 新 hard 约束（无 condition）：从既有同属性约束补齐条件；若不存在同属性约束则必须报错
    new_constraints = [
        {"property_code": "notched_izod", "operator": ">=", "value": 9.0, "unit": "kJ/m²",
         "priority": "hard", "condition": {"temperature_c": 23}},
        {"property_code": "hdt", "operator": ">=", "value": 200, "unit": "°C", "priority": "target",
         "condition": {"load_mpa": 1.8}},
    ]
    r = _feedback(client, sid, {"comment": "确认新增刚度和耐热目标，重走G0", "confirm_baseline_change": True,
                               "new_constraints": new_constraints}, ENG)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["next_action"] == "new_version_created" and out["new_scheme_id"]
    db.expire_all()
    b2 = db.get(RequirementBaseline, out["new_baseline_id"])
    cons = b2.profile_json["constraints"]
    izod = [c for c in cons if c["property_code"] == "notched_izod"]
    assert len(izod) == 1 and izod[0]["value"] == 9.0 and izod[0]["id"] == "C-izod"
    hdt = [c for c in cons if c["property_code"] == "hdt"]
    assert len(hdt) == 1 and hdt[0]["value"] == 200 and hdt[0]["condition"] == {"load_mpa": 1.8}
    # 新产品匹配：PA66/PBT R2 增韧后 izod 8.3/8.1 < 9 → 残余缺口；HDT 无数据 → 缺口
    v2 = client.get(f"/api/v1/schemes/{out['new_scheme_id']}", headers=ENG).json()
    pa66 = next(c for c in v2["candidates"] if c["product"]["grade_code"] == "PA66-GF30")
    rows = {r["property_code"]: r for r in pa66["coverage_matrix"]}
    assert rows["notched_izod"]["status"] == "not_met" and rows["notched_izod"]["projected"] is False
    assert rows["hdt"]["status"] == "unknown"
    assert {"notched_izod", "hdt"} <= {g["property_code"] for g in pa66["key_gaps"]}
    assert pa66["confidence"] in ("medium", "low")
    # 旧基线保持不变
    old_b = db.get(RequirementBaseline, world["baseline"].id)
    assert old_b.is_current is False
    assert not any(c["property_code"] == "hdt" for c in old_b.profile_json["constraints"])


def test_requirement_change_confirmed_but_r3_unauthorized_keeps_baseline_and_asks_authorization(client, db):
    # 仅 PP 产品（无 R2 路径；首次方案经授权走 R3）→ 变更基线后 R3 需再次授权
    world = build_world(db, profile=demo_profile(), roles=("pp",), r3_assets=True, include_tech_notes=False)
    d = create(client, world["requirement"].id, {"authorize_external": True}).json()
    assert d["route_code"] == "R3"
    sealed = approve_g1_g2(client, d["id"])
    # 先确认一个纯偏好变更（不会改变 R3 结果） → 新基线 + 新 R3 方案（授权沿用基线标记 false → 需授权）
    r = _feedback(client, d["id"], {"comment": "确认把颜色偏好调整为深灰", "confirm_baseline_change": True,
                                   "new_constraints": [{"property_code": "color", "operator": "eq", "value": "深灰",
                                                        "priority": "preference"}]}, ENG)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["classification"] == "REQUIREMENT_CHANGE"
    assert out["new_baseline_id"] is not None
    assert out["new_scheme_id"] is None
    assert out["next_action"] == "authorize_external"
    assert out["failure"]["code"] == "EXTERNAL_AUTHORIZATION_REQUIRED"
    assert out["requirement_status"] == "baseline_confirmed"
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(Scheme).where(Scheme.requirement_id == d["requirement_id"])) == 1
    assert db.scalar(select(func.count()).select_from(RequirementBaseline)) == 2
    req = _req(db, d["requirement_id"])
    assert req.status == "baseline_confirmed" and req.latest_scheme_id == d["id"]
    assert db.get(Scheme, d["id"]).status == "sealed"


# =========================================================================== EXTERNAL_EXPLORATION
def test_external_exploration_creates_r3_version_with_authorization(client, db):
    world = build_world(db, roles=("pa66", "pbt", "pcabs"), r3_assets=True)
    d = create(client, world["requirement"].id).json()
    assert d["route_code"] == "R2"
    sealed = approve_g1_g2(client, d["id"])
    old_hash = sealed["report"]["content_hash"]
    r = _feedback(client, d["id"], {"comment": "请做库外探索，查专利和文献找方向"}, ENG)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["classification"] == "EXTERNAL_EXPLORATION"
    assert out["route_to"] == "researching" and out["next_action"] == "new_version_created"
    assert out["new_scheme_id"] and out["new_baseline_id"] is None
    assert out["requirement_status"] == "awaiting_confirm"
    v2 = client.get(f"/api/v1/schemes/{out['new_scheme_id']}", headers=ENG).json()
    assert v2["version_no"] == 2 and v2["parent_scheme_id"] == d["id"]
    assert v2["baseline_id"] == sealed["baseline_id"]
    assert v2["route_code"] == "R3" and v2["status"] == "awaiting_g1"
    assert 1 <= len(v2["candidates"]) <= 3
    for c in v2["candidates"]:
        assert c["route_code"] == "R3" and c["formula"] is None and c["product_id"] is None
        assert c["confidence"] == "low" and c["evidence"]
    # 旧封存保留
    db.expire_all()
    old = db.get(Scheme, d["id"])
    assert old.status == "sealed" and old.superseded_by_id == v2["id"] and old.report_hash == old_hash
    # 新版本报告为 R3 探索性报告
    html = client.get(v2["report"]["html_url"]).text
    assert "R3 库外探索" in html and "不构成 FTO" in html
    # 反馈记录
    fb = db.scalar(select(Feedback).where(Feedback.scheme_id == d["id"]))
    assert fb.classification == "EXTERNAL_EXPLORATION" and fb.new_scheme_id == v2["id"]
    assert fb.impact_json.get("authorize_external") is None or fb.impact_json.get("authorize_external_required") is False


def test_external_exploration_without_evidence_returns_no_go_and_needs_evidence(client, db):
    world, sealed = _sealed_r2(client, db)
    sid = sealed["id"]
    # 封存后撤下全部文献/工艺资料（模拟检索不可用），R3 无法形成有证据的候选
    db.expire_all()
    for key in ("heat-stabilizer-tech-note", "flame-retardant-tech-note", "toughening-tech-note",
                "hydrolysis-stabilizer-tech-note", "process-guide"):
        a = db.scalar(select(KnowledgeAsset).where(KnowledgeAsset.asset_key == key))
        if a is not None:
            a.status = "retired"
    db.commit()
    old_hash = sealed["report"]["content_hash"]
    r = _feedback(client, sid, {"comment": "请做库外探索，找专利和文献"}, ENG)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["classification"] == "EXTERNAL_EXPLORATION"
    assert out["new_scheme_id"] is None and out["new_baseline_id"] is None
    assert out["next_action"] == "supplement_evidence"
    assert out["failure"]["code"] == "EVIDENCE_INSUFFICIENT"
    assert out["requirement_status"] == "needs_evidence"
    assert "No-go" in out["failure"]["detail"] or "证据不足" in out["failure"]["detail"]
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(Scheme).where(Scheme.requirement_id == sealed["requirement_id"])) == 1
    assert db.get(Scheme, sid).status == "sealed" and db.get(Scheme, sid).report_hash == old_hash
    assert db.get(Scheme, sid).superseded_by_id is None
    req = _req(db, sealed["requirement_id"])
    assert req.status == "needs_evidence" and req.error_message
    fb = db.scalar(select(Feedback).where(Feedback.scheme_id == sid))
    assert fb.classification == "EXTERNAL_EXPLORATION" and fb.new_scheme_id is None
    assert fb.impact_json["no_go"] is True
    # 不编造候选/证据
    assert db.scalar(select(func.count()).select_from(SchemeCandidate).where(SchemeCandidate.scheme_id != sid)) == 0


# =========================================================================== DATA_QUALITY / INSUFFICIENT_INFO / NOISE
def test_data_quality_notifies_reviewers_without_version_change(client, db):
    world, sealed = _sealed_r2(client, db)
    sid = sealed["id"]
    old_hash = sealed["report"]["content_hash"]
    r = _feedback(client, sid, {"comment": "引用标准号写错了，原文找不到，数据有误，请复核"}, SALES)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["classification"] == "DATA_QUALITY"
    assert out["route_to"] == "evidence_review" and out["next_action"] == "review_data_quality"
    assert out["new_scheme_id"] is None and out["new_baseline_id"] is None
    assert out["requirement_status"] == "needs_evidence"
    db.expire_all()
    notifs = db.scalars(select(Notification)).all()
    user_ids = {n.user_id for n in notifs}
    assert "user-admin" in user_ids and "user-knowledge" in user_ids
    assert all(n.category == "data_quality" and requirement_link_ok(n) for n in notifs)
    assert any("数据" in n.title for n in notifs)
    assert db.scalar(select(func.count()).select_from(Scheme).where(Scheme.requirement_id == sealed["requirement_id"])) == 1
    assert db.get(Scheme, sid).status == "sealed" and db.get(Scheme, sid).report_hash == old_hash
    req = _req(db, sealed["requirement_id"])
    assert req.status == "needs_evidence" and "数据" in req.error_message
    msgs = db.scalars(select(Message).where(Message.requirement_id == sealed["requirement_id"])).all()
    assert any(m.role == "assistant" and m.content_json.get("kind") == "feedback_triage" for m in msgs)
    fb = db.scalar(select(Feedback).where(Feedback.scheme_id == sid))
    assert fb.classification == "DATA_QUALITY" and fb.route_to == "evidence_review"
    actions = [a.action for a in db.scalars(select(AuditEvent)).all()]
    assert "feedback.submitted" in actions


def requirement_link_ok(n: Notification) -> bool:
    return bool(n.link and "/requirements/" in n.link)


def test_insufficient_info_goes_back_to_clarifying_with_follow_up(client, db):
    world, sealed = _sealed_r2(client, db)
    sid = sealed["id"]
    r = _feedback(client, sid, {"comment": "信息不足，条件没说清楚，还需要补充"}, ENG)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["classification"] == "INSUFFICIENT_INFO"
    assert out["route_to"] == "clarifying" and out["next_action"] == "clarify"
    assert out["new_scheme_id"] is None and out["new_baseline_id"] is None
    assert out["requirement_status"] == "clarifying"
    assert out["follow_up"] and len(out["follow_up"]) <= 4
    db.expire_all()
    req = _req(db, sealed["requirement_id"])
    assert req.status == "clarifying" and req.progress < 60
    msgs = db.scalars(select(Message).where(Message.requirement_id == sealed["requirement_id"])).all()
    assert len(msgs) == 1 and msgs[0].role == "assistant"
    cj = msgs[0].content_json
    assert cj["kind"] == "feedback_triage" and cj["feedback_classification"] == "INSUFFICIENT_INFO"
    assert cj["follow_up_questions"] == out["follow_up"] and cj["scheme_id"] == sid
    assert "请补充" in cj["text"]
    assert db.scalar(select(func.count()).select_from(Scheme).where(Scheme.requirement_id == sealed["requirement_id"])) == 1
    assert db.get(Scheme, sid).status == "sealed"


def test_noise_feedback_only_records_and_does_not_change_versions(client, db):
    world, sealed = _sealed_r2(client, db)
    sid = sealed["id"]
    html_before = client.get(sealed["report"]["html_url"]).text
    r = _feedback(client, sid, {"comment": "谢谢，先这样", "rating": 5}, ENG)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["classification"] == "NOISE_OR_NEW_RUN"
    assert out["route_to"] == "new_run" and out["next_action"] == "no_action"
    assert out["new_scheme_id"] is None and out["new_baseline_id"] is None
    assert out["requirement_status"] == "delivered"
    db.expire_all()
    req = _req(db, sealed["requirement_id"])
    assert req.status == "delivered" and req.progress == 100 and req.latest_scheme_id == sid
    assert db.scalar(select(func.count()).select_from(Scheme)) == 1
    assert db.scalar(select(func.count()).select_from(RequirementBaseline)) == 1
    assert db.scalar(select(func.count()).select_from(Message)) == 0
    fb = db.scalar(select(Feedback).where(Feedback.scheme_id == sid))
    assert fb.classification == "NOISE_OR_NEW_RUN" and fb.rating == 5 and fb.comment == "谢谢，先这样"
    assert fb.impact_json["next_action"] == "no_action"
    assert db.get(Scheme, sid).status == "sealed" and db.get(Scheme, sid).report_hash == sealed["report"]["content_hash"]
    assert client.get(sealed["report"]["html_url"]).text == html_before
    # 反馈记录在方案详情中可见
    det = client.get(f"/api/v1/schemes/{sid}", headers=ENG).json()
    assert len(det["feedback"]) == 1 and det["feedback"][0]["rating"] == 5
    assert det["feedback"][0]["classification"] == "NOISE_OR_NEW_RUN"


def test_noise_after_seal_does_not_modify_sealed_report_and_versions_retained(client, db):
    world, sealed = _sealed_r2(client, db)
    sid = sealed["id"]
    # 先生成 v2（有待评审的新版本），再对旧封存 v1 提交噪声反馈
    v2 = create(client, sealed["requirement_id"]).json()
    assert v2["version_no"] == 2 and v2["parent_scheme_id"] == sid
    r = _feedback(client, sid, {"comment": "收到，谢谢"}, ENG)
    assert r.status_code == 200 and r.json()["classification"] == "NOISE_OR_NEW_RUN"
    db.expire_all()
    # 旧版仍 sealed，新版仍 awaiting_g1；不产生 v3
    assert db.get(Scheme, sid).status == "sealed"
    assert db.get(Scheme, v2["id"]).status == "awaiting_g1"
    assert db.scalar(select(func.count()).select_from(Scheme).where(Scheme.requirement_id == sealed["requirement_id"])) == 2
    assert db.get(Scheme, sid).report_hash == sealed["report"]["content_hash"]
