"""引导式澄清与 G0 测试：缺口顺序/每轮≤3问/受控解析/不知道不设阈值/冲突/基线冻结/新版本/记忆候选/字段校验。"""
from __future__ import annotations

import json

from sqlalchemy import select

from app.models import (
    AgentRun,
    Approval,
    AuditEvent,
    MemoryEntry,
    Message,
    Requirement,
    RequirementBaseline,
    Scheme,
)
from app.security import make_uscc

DEFAULT_ANSWERS = {
    "q-identity": "由产品库匹配（不指定）",
    "q-application": "洗衣机门锁支架",
    "q-process": "注塑",
    "q-flame": "V-0, 1.5mm",
    "q-heat": "85℃ 湿热 1000h，保持率≥80%",
    "q-toughness": "缺口冲击 ≥ 8 kJ/m²",
    "q-compliance": "RoHS、REACH",
    "q-cost": "≤ ¥18/件，含税，不含模具摊销",
    "q-color": "浅灰",
}


def uscc(n: int) -> str:
    return make_uscc("91330200MA2AB" + f"{n:04d}")


def setup_req(client, headers, n: int, title: str, description: str = ""):
    c = client.post(
        "/api/v1/customers",
        json={
            "name": f"宁波小塑澄清测试{n}有限公司",
            "uscc": uscc(n),
            "contacts": [{"name": "王工", "phone": "13800138000", "email": "wang@example.com", "is_primary": True}],
        },
        headers=headers,
    )
    assert c.status_code == 200, c.text
    r = client.post(
        "/api/v1/requirements",
        json={"customer_id": c.json()["id"], "title": title, "description": description},
        headers=headers,
    )
    assert r.status_code == 200, r.text
    return r.json()


def analyze(client, headers, rid: str, message: str | None = None):
    body = {"message": message} if message else {}
    r = client.post(f"/api/v1/requirements/{rid}/analyze", json=body, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def dialogue(client, headers, rid: str, answers=None, message=None, confirm_assumed=None):
    body = {}
    if answers:
        body["answers"] = [{"question_id": k, "value": v} for k, v in answers.items()] if isinstance(answers, dict) else answers
    if message is not None:
        body["message"] = message
    if confirm_assumed is not None:
        body["confirm_assumed"] = confirm_assumed
    r = client.post(f"/api/v1/requirements/{rid}/dialogues", json=body, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def get_detail(client, headers, rid: str):
    r = client.get(f"/api/v1/requirements/{rid}", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def gap_map(detail):
    return {g["id"]: g for g in detail["all_gap_questions"]}


def constraint_map(detail, profile_key: str = "profile"):
    profile = detail[profile_key] if profile_key == "profile" else detail["baseline"]["profile_json"]
    return {c["property_code"]: c for c in profile.get("constraints", [])}


def open_blocking(detail):
    return [g for g in detail["gap_questions"] if g["status"] == "open" and g.get("blocking")]


def test_analyze_gaps_order_no_defaults_and_agent_run(client, db, admin_headers):
    req = setup_req(client, admin_headers, 1, "洗衣机门锁支架", "白色，需要防火、要耐热，成本敏感，并需要成型加工")
    rid = req["id"]
    d = analyze(client, admin_headers, rid)
    assert d["status"] == "clarifying" and d["progress"] == 20
    prof = d["profile"]
    assert prof["identity"]["appearance"] == "白色"
    assert {"洗衣机", "家电", "支架", "结构件"} <= set(prof["application_tags"])
    # 只有颜色偏好被抽取；裸词“防火/耐热/成本敏感/成型加工”不写默认阈值/等级/标准
    props = [c["property_code"] for c in prof["constraints"]]
    assert props == ["color"]
    assert prof["constraints"][0]["value"] == "白色" and prof["constraints"][0]["priority"] == "preference"
    for absent in ("ul94", "heat_aging_retention", "cost", "notched_izod", "elongation_at_break", "process"):
        assert absent not in props, absent
    # 每轮最多 3 个问题，阻断级在前；共 6 个缺口
    round_ids = [g["id"] for g in d["gap_questions"]]
    assert len(round_ids) == 3 and round_ids == ["q-identity", "q-process", "q-flame"]
    assert all(g["blocking"] is True for g in d["gap_questions"])
    all_ids = [g["id"] for g in d["all_gap_questions"]]
    assert all_ids == ["q-identity", "q-process", "q-flame", "q-heat", "q-toughness", "q-cost"]
    assert d["open_gap_count"] == 6 and d["blocking_gap_count"] == 5
    for g in d["all_gap_questions"]:
        assert g["status"] == "open" and g["question"] and g["hint"]
    # 保存助手消息（含 gap_questions + profile）与 AgentRun；不创建基线/方案/审批
    assert len(d["messages"]) == 1
    m = d["messages"][0]
    assert m["role"] == "assistant" and m["content"]["type"] == "clarification"
    assert len(m["content"]["gap_questions"]) == 3 and "profile" in m["content"]
    assert m["content"]["profile"]["constraints"][0]["property_code"] == "color"
    db.expire_all()
    runs = db.scalars(select(AgentRun)).all()
    assert len(runs) == 1
    assert runs[0].agent_name == "requirement_clarifier" and runs[0].run_type == "requirement_clarifier"
    assert runs[0].mode == "guided" and runs[0].status == "succeeded" and runs[0].requirement_id == rid
    assert runs[0].model_info_json["llm_used"] is False and runs[0].output_summary
    assert db.scalars(select(RequirementBaseline)).all() == []
    assert db.scalars(select(Scheme)).all() == []
    assert db.scalars(select(Approval)).all() == []
    assert db.scalars(select(MemoryEntry)).all() == []
    evs = db.scalars(select(AuditEvent).where(AuditEvent.action == "requirement.analyzed")).all()
    assert len(evs) == 1 and evs[0].detail_json["agent"] == "requirement_clarifier"
    assert evs[0].detail_json["round_question_ids"] == round_ids
    assert db.get(Requirement, rid).status == "clarifying"

    # 重复 analyze 不重复抽取/不产生冲突，缺口保持稳定
    d2 = analyze(client, admin_headers, rid)
    assert len(d2["all_gap_questions"]) == 6 and d2["conflicts"] == []
    assert len(d2["profile"]["constraints"]) == 1
    assert len(d2["messages"]) == 2  # 两次均只有 assistant 消息

    # analyze 可携带用户消息：保存 user 消息并抽取补充信息（注塑/UL94）
    d3 = analyze(client, admin_headers, rid, "补充：注塑成型，UL94 V-0，1.5mm")
    cmap = constraint_map(d3)
    assert cmap["ul94"]["value"] == "V-0" and cmap["ul94"]["condition"]["thickness_mm"] == 1.5
    assert cmap["process"]["value"] == ["注塑"] and cmap["process"]["is_gate"] is True
    assert d3["profile"]["identity"]["process"] == "注塑"
    # 已关闭的问题不再追问；本轮为 identity/heat/toughness
    assert [g["id"] for g in d3["gap_questions"]] == ["q-identity", "q-heat", "q-toughness"]
    assert len(d3["messages"]) == 4
    assert [m["role"] for m in d3["messages"]] == ["assistant", "assistant", "user", "assistant"]
    assert d3["messages"][2]["content"]["text"] == "补充：注塑成型，UL94 V-0，1.5mm"
    db.expire_all()
    runs = db.scalars(select(AgentRun).order_by(AgentRun.started_at.asc())).all()
    assert len(runs) == 3
    assert len(db.scalars(select(AuditEvent).where(AuditEvent.action == "requirement.analyzed")).all()) == 3


def test_rounds_answers_unknown_assumptions_and_g0_with_assumptions(client, db, admin_headers):
    req = setup_req(client, admin_headers, 2, "洗衣机门锁支架", "白色，需要防火、要耐热，RoHS/REACH 合规，成本敏感，成型加工")
    rid = req["id"]
    d = analyze(client, admin_headers, rid)
    assert [g["id"] for g in d["gap_questions"]] == ["q-identity", "q-process", "q-flame"]
    assert d["conflicts"] == []

    # 第一轮：身份按“由产品库匹配”假设；工艺门禁；UL94 等级+厚度
    d = dialogue(client, admin_headers, rid, {"q-identity": "由产品库匹配（不指定）", "q-process": "注塑", "q-flame": "V-0, 1.5mm"})
    prof = d["profile"]
    assert prof["identity"]["material_name"] == "由产品库匹配"
    assert prof["identity"]["process"] == "注塑"
    gm = gap_map(d)
    assert gm["q-identity"]["status"] == "assumed" and gm["q-process"]["status"] == "answered" and gm["q-flame"]["status"] == "answered"
    cmap = constraint_map(d)
    ul = cmap["ul94"]
    assert ul["value"] == "V-0" and ul["operator"] == "eq" and ul["unit"] == "等级" and ul["priority"] == "hard"
    assert ul["condition"]["thickness_mm"] == 1.5 and ul["test_standard"] == "UL 94" and ul["status"] == "confirmed"
    assert cmap["process"]["value"] == ["注塑"] and cmap["process"]["is_gate"] is True and cmap["process"]["priority"] == "hard"
    # 本轮 3 问：heat/toughness（阻断）+ cost（可后置）；已答/已假设的不重复
    assert [g["id"] for g in d["gap_questions"]] == ["q-heat", "q-toughness", "q-cost"]
    assert [g["blocking"] for g in d["gap_questions"]] == [True, True, False]
    assert d["assumptions"] and any(a["gap_id"] == "q-identity" for a in d["assumptions"])
    id_assume = next(a for a in d["assumptions"] if a["gap_id"] == "q-identity")
    assert id_assume["verification"] and id_assume["assumption"] and id_assume["confirmed"] is False
    # 消息与 AgentRun 追加
    assert [m["role"] for m in d["messages"]] == ["assistant", "user", "assistant"]
    assert d["messages"][1]["content"]["answers"][0]["question_id"] == "q-identity"
    db.expire_all()
    assert len(db.scalars(select(AgentRun)).all()) == 2

    # 第二轮：“不知道/请推荐”不生成阈值；冲击按 23℃ 演示口径记为待验证假设；成本解析口径
    d = dialogue(
        client, admin_headers, rid,
        {"q-heat": "不知道/请推荐", "q-toughness": "缺口冲击 ≥ 8 kJ/m²", "q-cost": "≤ ¥18/件，含税，不含模具摊销"},
    )
    gm = gap_map(d)
    cmap = constraint_map(d)
    assert "heat_aging_retention" not in cmap
    assert gm["q-heat"]["status"] == "assumed" and gm["q-heat"]["answer"] == "不知道/请推荐"
    heat_assume = next(a for a in d["assumptions"] if a["gap_id"] == "q-heat")
    assert heat_assume["verification"] and "不生成默认阈值" in heat_assume["assumption"]
    # 用户回答“不知道”的项不计为已确认事实
    assert any(u["question_id"] == "q-heat" and u["reason"] == "user_unknown" for u in d["unknowns"])
    iz = cmap["notched_izod"]
    assert iz["operator"] == ">=" and iz["value"] == 8 and iz["unit"] == "kJ/m²" and iz["priority"] == "hard"
    assert iz["condition"]["temperature_c"] == 23 and iz["status"] == "assumed"
    assert iz["test_standard"].startswith("ISO 180") and iz["verification"]
    assert gm["q-toughness"]["status"] == "answered"
    cost = cmap["cost"]
    assert cost["operator"] == "<=" and cost["value"] == 18 and cost["unit"] == "CNY/piece"
    assert cost["priority"] == "target" and cost["is_gate"] is False and cost["status"] == "confirmed"
    assert cost["condition"] == {"tax_included": True, "include_mold_amortization": False}
    assert gm["q-cost"]["status"] == "answered"
    # 所有开放缺口已处理：本轮无问题；成本已答；heat 假设不再追问
    assert d["gap_questions"] == []
    # G0 前：无审批/记忆/基线
    assert d["approvals"] == [] and d["memories"] == [] and d["baseline"] is None

    # G0：假设显式接受后进入基线；记忆候选生成但不自动确认
    r = client.post(f"/api/v1/requirements/{rid}/baselines", json={"confirmed": True}, headers=admin_headers)
    assert r.status_code == 200, r.text
    g = r.json()
    assert g["status"] == "baseline_confirmed" and g["progress"] == 40
    base = g["baseline"]
    assert base["version_no"] == 1 and base["version_label"] == "R1" and base["is_current"] is True
    assert base["change_reason"] == "首次 G0 确认"
    bprof = base["profile_json"]
    bprops = {c["property_code"] for c in bprof["constraints"]}
    assert bprops == {"color", "compliance", "ul94", "process", "notched_izod", "cost"}
    assert "heat_aging_retention" not in bprops  # “不知道”未被写成事实阈值
    assert bprof["identity"]["material_name"] == "由产品库匹配"
    assert {a["gap_id"] for a in bprof["assumptions"]} == {"q-identity", "q-heat"}
    assert all(a["confirmed"] is True and a["verification"] for a in bprof["assumptions"])
    # 审批与审计
    assert len(g["approvals"]) == 1 and g["approvals"][0]["gate"] == "G0" and g["approvals"][0]["decision"] == "approved"
    assert g["approvals"][0]["actor_id"] == "user-admin" and g["approvals"][0]["target_version"] == "R1"
    # 记忆候选：颜色/成本/合规/工艺，project 作用域，pending 确认
    mems = g["memories"]
    assert {m["key"] for m in mems} == {"color_preference", "cost_basis", "compliance_gate", "process_gate"}
    for m in mems:
        assert m["scope"] == "project" and m["scope_id"] == rid and m["status"] == "candidate"
        assert m["confirmed_by"] is None and m["confirmed_at"] is None
        assert m["source_ref"] == f"requirement:{rid}/baseline:{base['id']}"
    # 消息与 allowed_actions
    assert g["messages"][-1]["role"] == "assistant" and g["messages"][-1]["content"]["text"] == "G0 已确认，基线 R1 已冻结"
    assert g["allowed_actions"]["can_confirm_g0"] is False
    assert g["allowed_actions"]["can_generate_scheme"] is True
    assert g["allowed_actions"]["can_analyze"] is True
    assert g["allowed_actions"]["can_g1"] is False and g["allowed_actions"]["can_g2"] is False
    # 审计 + DB 记录
    db.expire_all()
    ev = db.scalars(select(AuditEvent).where(AuditEvent.action == "requirement.baseline_confirmed")).one()
    assert ev.detail_json["version_label"] == "R1" and ev.detail_json["confirmation"]["confirmed"] is True
    assert ev.detail_json["immutable"] is True and ev.detail_json["unresolved_conflict_count"] == 0
    assert ev.detail_json["assumption_count"] == 2
    assert db.scalars(select(AuditEvent).where(AuditEvent.action == "approval.g0.approved")).one()
    assert db.scalars(select(Approval).where(Approval.gate == "G0")).one().decision == "approved"
    assert len(db.scalars(select(MemoryEntry)).all()) == 4
    # 重新读取：基线与记忆仍在；无方案
    d = get_detail(client, admin_headers, rid)
    assert d["baseline"]["id"] == base["id"] and d["baseline"]["is_current"] is True
    assert len(d["baselines"]) == 1 and d["schemes"] == []
    assert len(d["memories"]) == 4 and len(d["approvals"]) == 1


def test_heat_toughness_parsing_and_unknown_upgraded_by_later_message(client, db, admin_headers):
    req = setup_req(client, admin_headers, 3, "洗衣机门锁支架", "要求阻燃、耐热、RoHS 合规")
    rid = req["id"]
    d = analyze(client, admin_headers, rid)
    assert [g["id"] for g in d["gap_questions"]] == ["q-identity", "q-process", "q-flame"]
    # 选择“指定牌号/通用名（请填写）”占位选项但未填具体牌号：不写死身份，缺口保持 open
    d = dialogue(client, admin_headers, rid, {"q-identity": "指定牌号/通用名（请填写）"})
    assert gap_map(d)["q-identity"]["status"] == "open" and d["profile"]["identity"]["material_name"] == ""
    assert "请填写" in gap_map(d)["q-identity"]["note"]
    d = dialogue(client, admin_headers, rid, {"q-identity": "PA66-GF30", "q-process": "注塑", "q-flame": "1.5mm UL94 V-0"})
    assert d["profile"]["identity"]["material_name"] == "PA66-GF30"
    cmap = constraint_map(d)
    assert cmap["ul94"]["value"] == "V-0" and cmap["ul94"]["condition"]["thickness_mm"] == 1.5
    assert cmap["process"]["value"] == ["注塑"]
    assert [g["id"] for g in d["gap_questions"]] == ["q-heat", "q-toughness"]

    d = dialogue(
        client, admin_headers, rid,
        {"q-heat": "85℃ 湿热 1000h，保持率≥80%", "q-toughness": "断裂伸长率 ≥ 30%"},
    )
    cmap = constraint_map(d)
    heat = cmap["heat_aging_retention"]
    assert heat["operator"] == ">=" and heat["value"] == 80 and heat["unit"] == "%" and heat["priority"] == "hard"
    assert heat["condition"] == {"temperature_c": 85, "humidity_pct": 85, "duration_h": 1000, "medium": "湿热"}
    assert heat["test_standard"] == "IEC 60216 / 供应商 TDS（演示）"
    assert heat["status"] == "confirmed" and heat["is_gate"] is False
    el = cmap["elongation_at_break"]
    assert el["value"] == 30 and el["unit"] == "%" and el["operator"] == ">="
    assert el["condition"]["temperature_c"] == 23 and el["status"] == "assumed" and el["verification"]
    assert el["test_standard"].startswith("ISO 527")
    assert d["gap_questions"] == []
    assert gap_map(d)["q-heat"]["status"] == "answered" and gap_map(d)["q-toughness"]["status"] == "answered"

    # 用户先回答“不知道”，之后补充具体条件：假设被具体值替换并关闭，不再保留假设/未知
    req2 = setup_req(client, admin_headers, 4, "洗衣机支架，需要耐热", "")
    rid2 = req2["id"]
    analyze(client, admin_headers, rid2)
    d2 = dialogue(client, admin_headers, rid2, {"q-heat": "不知道"})
    assert "heat_aging_retention" not in constraint_map(d2)
    assert gap_map(d2)["q-heat"]["status"] == "assumed" and any(a["gap_id"] == "q-heat" for a in d2["assumptions"])
    d2 = dialogue(client, admin_headers, rid2, message="补充：85℃ 湿热 1000h，保持率≥80%")
    heat2 = constraint_map(d2)["heat_aging_retention"]
    assert heat2["value"] == 80 and heat2["condition"]["temperature_c"] == 85 and heat2["condition"]["duration_h"] == 1000
    assert gap_map(d2)["q-heat"]["status"] == "answered"
    assert not any(a["gap_id"] == "q-heat" for a in d2["assumptions"])
    assert not any(u["question_id"] == "q-heat" for u in d2["unknowns"])
    assert d2["status"] == "clarifying"


def test_conflict_explicit_blocked_resolution_and_keep_old(client, db, admin_headers):
    req = setup_req(client, admin_headers, 5, "洗衣机门锁支架", "85℃ 湿热 1000h，保持率≥80%，注塑成型")
    rid = req["id"]
    d = analyze(client, admin_headers, rid)
    cmap = constraint_map(d)
    assert cmap["heat_aging_retention"]["value"] == 80 and cmap["process"]["value"] == ["注塑"]
    assert [g["id"] for g in d["gap_questions"]] == ["q-identity", "q-toughness"]
    d = dialogue(client, admin_headers, rid, {"q-identity": "由产品库匹配", "q-toughness": "不知道/请推荐"})
    assert open_blocking(d) == []

    # 新值与已确认硬约束冲突：显式并列，不覆盖原值
    d = dialogue(client, admin_headers, rid, message="改为 120℃ 热空气 1000h，保持率≥60%")
    assert len(d["conflicts"]) == 1
    cf = d["conflicts"][0]
    assert cf["status"] == "open" and cf["property_code"] == "heat_aging_retention"
    assert cf["existing"]["value"] == 80 and cf["incoming"]["value"] == 60
    assert cf["field"] == "constraints.heat_aging_retention" and cf["message"] and cf["impact"]
    assert constraint_map(d)["heat_aging_retention"]["value"] == 80  # 未自动消解/覆盖
    r = client.post(f"/api/v1/requirements/{rid}/baselines", json={"confirmed": True}, headers=admin_headers)
    assert r.status_code == 409 and r.json()["code"] == "BASELINE_BLOCKED"
    errs = r.json()["errors"]
    assert any(e["reason"] == "conflict_unresolved" and e["field"] == "constraints.heat_aging_retention" for e in errs)
    assert not any(e["reason"] == "gap_open" for e in errs)
    db.expire_all()
    assert db.scalars(select(RequirementBaseline)).all() == []
    assert db.get(Requirement, rid).status == "clarifying"

    # 用户明确“以最新值为准”后才关闭冲突并替换
    d = dialogue(client, admin_headers, rid, message="以最新值为准，覆盖原值")
    heat = constraint_map(d)["heat_aging_retention"]
    assert heat["value"] == 60 and heat["condition"]["temperature_c"] == 120 and heat["condition"]["medium"] == "热空气"
    assert heat["status"] == "confirmed"
    assert d["conflicts"][0]["status"] == "resolved" and d["conflicts"][0]["resolution"]
    assert d["open_conflicts"] == []
    r = client.post(f"/api/v1/requirements/{rid}/baselines", json={"confirmed": True}, headers=admin_headers)
    assert r.status_code == 200, r.text
    base = r.json()["baseline"]
    assert base["profile_json"]["constraints"][0]["value"] == 60
    assert base["change_reason"] == "首次 G0 确认"
    assert d["assumptions"] and any(a["gap_id"] == "q-toughness" for a in d["assumptions"])

    # 保持原值：冲突关闭但画像未变，G0 再次确认不产生新版本
    d = dialogue(client, admin_headers, rid, message="改为 150℃ 热空气 1000h，保持率≥50%")
    assert d["conflicts"][-1]["status"] == "open"
    assert constraint_map(d)["heat_aging_retention"]["value"] == 60
    d = dialogue(client, admin_headers, rid, message="保持原值，不修改")
    assert d["conflicts"][-1]["status"] == "resolved" and "保持原值" in d["conflicts"][-1]["resolution"]
    assert constraint_map(d)["heat_aging_retention"]["value"] == 60
    assert d["open_conflicts"] == []
    r = client.post(f"/api/v1/requirements/{rid}/baselines", json={"confirmed": True}, headers=admin_headers)
    assert r.status_code == 200, r.text
    g = r.json()
    assert g["g0_result"]["created"] is False and g["baseline"]["version_no"] == 1
    db.expire_all()
    assert len(db.scalars(select(RequirementBaseline)).all()) == 1
    assert len(db.scalars(select(AuditEvent).where(AuditEvent.action == "requirement.baseline_reconfirmed")).all()) == 1


def test_g0_requires_explicit_confirmation_and_blocks_open_gaps(client, db, admin_headers):
    req = setup_req(client, admin_headers, 6, "洗衣机门锁支架", "需要防火、要耐热，成本敏感，成型加工")
    rid = req["id"]
    analyze(client, admin_headers, rid)
    # confirmed 缺失/false -> G0_REQUIRED（即使缺口也已清空也不允许隐式确认）
    r = client.post(f"/api/v1/requirements/{rid}/baselines", json={}, headers=admin_headers)
    assert r.status_code == 409 and r.json()["code"] == "G0_REQUIRED"
    r = client.post(f"/api/v1/requirements/{rid}/baselines", json={"confirmed": False}, headers=admin_headers)
    assert r.status_code == 409 and r.json()["code"] == "G0_REQUIRED"
    # 有阻断级缺口 -> BASELINE_BLOCKED，错误包含字段与问题
    r = client.post(f"/api/v1/requirements/{rid}/baselines", json={"confirmed": True}, headers=admin_headers)
    assert r.status_code == 409 and r.json()["code"] == "BASELINE_BLOCKED"
    errs = r.json()["errors"]
    assert errs and all(e["reason"] == "gap_open" and e["field"] and e["question_id"] for e in errs)
    assert {e["question_id"] for e in errs} <= {"q-identity", "q-process", "q-flame", "q-heat", "q-toughness"}
    db.expire_all()
    assert db.scalars(select(RequirementBaseline)).all() == []
    assert db.scalars(select(Approval)).all() == []
    assert db.scalars(select(MemoryEntry)).all() == []
    assert db.scalars(select(Scheme)).all() == []
    d = get_detail(client, admin_headers, rid)
    assert d["status"] == "clarifying" and d["baseline"] is None
    assert d["allowed_actions"]["can_confirm_g0"] is True
    assert d["allowed_actions"]["can_generate_scheme"] is False
    # 无权限角色不能 G0
    assert client.post(f"/api/v1/requirements/{rid}/baselines", json={"confirmed": True}, headers={"X-Xiaosu-User": "user-viewer"}).status_code == 403
    assert client.post(f"/api/v1/requirements/{rid}/baselines", json={"confirmed": True}, headers={"X-Xiaosu-User": "user-quality"}).status_code == 403


def test_new_baseline_versions_immutability_memory_and_changes(client, db, admin_headers):
    req = setup_req(client, admin_headers, 7, "洗衣机门锁支架", "白色，需要防火、要耐热，RoHS/REACH 合规，成本敏感，成型加工")
    rid = req["id"]
    d = analyze(client, admin_headers, rid)
    assert [g["id"] for g in d["gap_questions"]] == ["q-identity", "q-process", "q-flame"]
    # 逐轮回答所有开放问题（每轮最多 3 个；阻断级优先）
    rounds = 0
    while True:
        open_gaps = [g for g in d["gap_questions"] if g["status"] == "open"]
        if not open_gaps:
            break
        rounds += 1
        assert rounds <= 4, "缺口应能在有限轮次内关闭"
        answers = {g["id"]: DEFAULT_ANSWERS[g["id"]] for g in open_gaps}
        d = dialogue(client, admin_headers, rid, answers)
    assert rounds == 2  # 6 个缺口分 2 轮（身份/工艺/阻燃 -> 耐热/韧性/成本），每轮最多 3 问
    assert d["gap_questions"] == [] and open_blocking(d) == []

    r = client.post(f"/api/v1/requirements/{rid}/baselines", json={"confirmed": True}, headers=admin_headers)
    assert r.status_code == 200, r.text
    g1 = r.json()
    b1 = g1["baseline"]
    assert b1["version_no"] == 1 and b1["version_label"] == "R1" and b1["is_current"] is True
    assert b1["change_reason"] == "首次 G0 确认"
    assert g1["status"] == "baseline_confirmed" and g1["progress"] == 40
    props1 = {c["property_code"]: c for c in b1["profile_json"]["constraints"]}
    assert set(props1) == {"color", "ul94", "process", "heat_aging_retention", "notched_izod", "compliance", "cost"}
    assert props1["cost"]["value"] == 18 and props1["ul94"]["condition"]["thickness_mm"] == 1.5
    assert props1["color"]["value"] == "白色"
    db.expire_all()
    mem_rows = db.scalars(select(MemoryEntry)).all()
    assert len(mem_rows) == 4 and {m.key for m in mem_rows} == {"color_preference", "cost_basis", "compliance_gate", "process_gate"}
    assert all(m.source_ref == f"requirement:{rid}/baseline:{b1['id']}" and m.status == "candidate" and m.confirmed_by is None for m in mem_rows)
    r1_id = b1["id"]

    # 需求变更：成本目标 18 -> 15；与原硬约束/目标冲突 -> 先阻断 G0
    d = dialogue(client, admin_headers, rid, message="成本上限改为 ≤ ¥15/件，含税，不含模具摊销")
    assert d["status"] == "clarifying"
    assert constraint_map(d)["cost"]["value"] == 18  # 不自动覆盖
    assert any(c["status"] == "open" and c["property_code"] == "cost" for c in d["conflicts"])
    r = client.post(f"/api/v1/requirements/{rid}/baselines", json={"confirmed": True, "change_reason": "成本目标由 18 调低到 15"}, headers=admin_headers)
    assert r.status_code == 409 and r.json()["code"] == "BASELINE_BLOCKED"
    assert any(e["reason"] == "conflict_unresolved" and e["property_code"] == "cost" for e in r.json()["errors"])
    assert client.get(f"/api/v1/requirements/{rid}/baselines", headers=admin_headers).json().__len__() == 1

    d = dialogue(client, admin_headers, rid, message="以最新值为准")
    assert constraint_map(d)["cost"]["value"] == 15
    assert d["open_conflicts"] == []
    # 后续基线省略 change_reason 时默认“需求变更”
    r = client.post(f"/api/v1/requirements/{rid}/baselines", json={"confirmed": True}, headers=admin_headers)
    assert r.status_code == 200, r.text
    g2 = r.json()
    b2 = g2["baseline"]
    assert b2["version_no"] == 2 and b2["version_label"] == "R2" and b2["is_current"] is True
    assert b2["change_reason"] == "需求变更"
    p2 = {c["property_code"]: c for c in b2["profile_json"]["constraints"]}
    assert p2["cost"]["value"] == 15
    # 旧基线只读保留、is_current=False，内容未被改写
    bl = client.get(f"/api/v1/requirements/{rid}/baselines", headers=admin_headers).json()
    assert [x["version_no"] for x in bl] == [2, 1]
    old1 = next(x for x in bl if x["id"] == r1_id)
    assert old1["is_current"] is False
    old1_props = {c["property_code"]: c for c in old1["profile_json"]["constraints"]}
    assert old1_props["cost"]["value"] == 18 and old1_props["color"]["value"] == "白色"
    assert old1["confirmed_at"] == b1["confirmed_at"] and old1["change_reason"] == "首次 G0 确认"
    # 版本视图
    v = client.get(f"/api/v1/requirements/{rid}/versions", headers=admin_headers).json()
    assert [x["version_no"] for x in v["baselines"]] == [2, 1]
    assert v["current_baseline_id"] == b2["id"] and v["baselines"][0]["is_current"] is True
    # 审批/审计：每次 G0 一条 G0 审批与审计
    assert [a["target_version"] for a in g2["approvals"]] == ["R1", "R2"]
    assert [a["decision"] for a in g2["approvals"]] == ["approved", "approved"]
    db.expire_all()
    assert len(db.scalars(select(RequirementBaseline).where(RequirementBaseline.requirement_id == rid)).all()) == 2
    assert len(db.scalars(select(AuditEvent).where(AuditEvent.action == "requirement.baseline_confirmed")).all()) == 2
    assert len(db.scalars(select(Approval).where(Approval.gate == "G0", Approval.target_id == rid)).all()) == 2
    # R2 记忆候选为新来源，不覆盖 R1 候选、不自动确认
    mems = client.get(f"/api/v1/requirements/{rid}", headers=admin_headers).json()["memories"]
    assert len(mems) == 8
    assert {m["source_ref"] for m in mems} == {f"requirement:{rid}/baseline:{r1_id}", f"requirement:{rid}/baseline:{b2['id']}"}
    assert all(m["status"] == "candidate" and m["confirmed_by"] is None for m in mems)

    # R3：颜色偏好改变（白色 -> 浅灰），自定义 change_reason
    d = dialogue(client, admin_headers, rid, message="颜色偏好改为浅灰")
    assert any(c["status"] == "open" and c["property_code"] == "color" for c in d["conflicts"])
    d = dialogue(client, admin_headers, rid, message="以最新值为准，覆盖原值")
    assert constraint_map(d)["color"]["value"] == "浅灰"
    r = client.post(
        f"/api/v1/requirements/{rid}/baselines",
        json={"confirmed": True, "change_reason": "外观偏好由白色调整为浅灰"},
        headers=admin_headers,
    )
    assert r.status_code == 200, r.text
    g3 = r.json()
    b3 = g3["baseline"]
    assert b3["version_no"] == 3 and b3["version_label"] == "R3" and b3["change_reason"] == "外观偏好由白色调整为浅灰"
    p3 = {c["property_code"]: c for c in b3["profile_json"]["constraints"]}
    assert p3["color"]["value"] == "浅灰" and p3["cost"]["value"] == 15
    bl = client.get(f"/api/v1/requirements/{rid}/baselines", headers=admin_headers).json()
    assert [x["version_no"] for x in bl] == [3, 2, 1]
    p2_again = {c["property_code"]: c for c in next(x for x in bl if x["version_no"] == 2)["profile_json"]["constraints"]}
    assert p2_again["color"]["value"] == "白色" and p2_again["cost"]["value"] == 15
    # 记忆候选累计 12 条（每个基线 4 条），全部待确认
    mems = client.get(f"/api/v1/requirements/{rid}", headers=admin_headers).json()["memories"]
    assert len(mems) == 12 and all(m["status"] == "candidate" for m in mems)

    # 画像与当前基线一致时再次 G0：不生成新版本
    r = client.post(f"/api/v1/requirements/{rid}/baselines", json={"confirmed": True}, headers=admin_headers)
    assert r.status_code == 200
    again = r.json()
    assert again["g0_result"]["created"] is False and again["baseline"]["version_no"] == 3
    assert len(client.get(f"/api/v1/requirements/{rid}/baselines", headers=admin_headers).json()) == 3


def test_field_validate_conditions_units_and_no_write(client, db, admin_headers, viewer_headers):
    req = setup_req(client, admin_headers, 8, "字段校验需求")
    rid = req["id"]
    before = get_detail(client, viewer_headers, rid)
    before_updated = before["updated_at"]

    def validate(body, headers=viewer_headers):
        r = client.post(f"/api/v1/requirements/{rid}/field-validate", json=body, headers=headers)
        assert r.status_code == 200, r.text
        return r.json()

    # 合法等级 + 厚度 + 标准
    r = validate({"property_code": "ul94", "value": "V-0", "unit": "等级", "test_standard": "UL 94", "condition": {"thickness_mm": 1.5}})
    assert r["valid"] is True and r["errors"] == [] and r["gaps"] == []
    assert r["normalized"]["property_code"] == "ul94" and r["normalized"]["value_text"] == "V-0"
    assert r["normalized"]["condition"] == {"thickness_mm": 1.5} and r["normalized"]["unit"] == "等级"

    # 缺条件（耐热仅给温度）：字段/原因/可补正项明确，且不伪造标准
    r = validate({"property_code": "heat_aging_retention", "value": 80, "unit": "%", "test_standard": "IEC 60216", "condition": {"temperature_c": 85}})
    assert r["valid"] is False
    fields = {e["field"] for e in r["errors"]}
    assert {"condition.duration_h", "condition.medium"} <= fields
    gap_fields = {g["field"] for g in r["gaps"]}
    assert {"condition.duration_h", "condition.medium"} <= gap_fields
    assert r["normalized"]["condition"] == {"temperature_c": 85.0}  # 不自动补造条件
    assert "test_standard" not in fields

    # “耐热 120℃” 裸值：单位/条件/标准均失败，不写成属性
    r = validate({"property_code": "heat_aging_retention", "value": 120, "unit": "°C", "condition": {}})
    assert r["valid"] is False
    fields = {e["field"] for e in r["errors"]}
    assert {"unit", "test_standard", "condition.temperature_c", "condition.duration_h", "condition.medium"} <= fields
    assert {"unit", "test_standard"} <= {g["field"] for g in r["gaps"]}

    # 伸长率单位为 MPa：量纲不匹配，拒绝保存为该属性值
    r = validate({"property_code": "elongation_at_break", "value": 30, "unit": "MPa", "test_standard": "ISO 527", "condition": {"temperature_c": 23}})
    assert r["valid"] is False
    assert any(e["field"] == "unit" for e in r["errors"]) and any(g["field"] == "unit" for g in r["gaps"])
    assert r["normalized"]["unit"] == "MPa" and r["normalized"]["value_num"] == 30.0  # 不静默换算

    # 缺测试标准：标为校验失败并给出补正项，不自动填标准
    r = validate({"property_code": "notched_izod", "value": 8, "unit": "kJ/m²", "condition": {"temperature_c": 23}})
    assert r["valid"] is False and any(e["field"] == "test_standard" for e in r["errors"])
    assert any(g["field"] == "test_standard" for g in r["gaps"])
    assert r["normalized"]["test_standard"] == ""

    # 同量纲换算：2 GPa -> 2000 MPa；条件别名归一
    r = validate({"property_code": "tensile_strength", "value": 2, "unit": "GPa", "test_standard": "ISO 527", "condition": {"temperature": 23}})
    assert r["valid"] is True, r
    assert r["normalized"]["value_num"] == 2000.0 and r["normalized"]["unit"] == "MPa"
    assert r["normalized"]["converted_from_unit"] == "GPa"
    assert r["normalized"]["condition"] == {"temperature_c": 23.0}
    r = validate({"property_code": "mfi", "value": 20, "unit": "g/10min", "test_standard": "ISO 1133", "condition": {"temperature": 230, "load": 2.16}})
    assert r["valid"] is True, r
    assert r["normalized"]["condition"] == {"temperature_c": 230.0, "load_kg": 2.16}

    # 未识别属性 / 非法 priority -> valid False（200，不抛 422）
    r = validate({"property_code": "unknown_xyz", "value": 1})
    assert r["valid"] is False and any(e["field"] == "property_code" for e in r["errors"])
    r = validate({"property_code": "cost", "value": 18, "unit": "CNY/piece", "priority": "whenever"})
    assert r["valid"] is False and any(e["field"] == "priority" for e in r["errors"])

    # 只读：画像、更新时间、消息、AgentRun 均未改变
    after = get_detail(client, viewer_headers, rid)
    assert after["updated_at"] == before_updated and after["profile"] == before["profile"] == {}
    assert after["messages"] == before["messages"] == [] and after["gap_questions"] == before["gap_questions"]
    db.expire_all()
    assert db.scalars(select(AgentRun)).all() == []
    assert db.scalars(select(Message)).all() == []
    # 不存在的需求 -> 404
    assert client.post("/api/v1/requirements/no-such/field-validate", json={"property_code": "cost", "value": 1}, headers=viewer_headers).status_code == 404


def test_seed_style_custom_gaps_without_status_can_be_answered_and_confirmed(client, db, admin_headers):
    """兼容种子/历史画像：自定义缺口（无 status、blocking 字段）与字符串 unknowns 仍可澄清并 G0。"""
    c = client.post(
        "/api/v1/customers",
        json={
            "name": "种子风格客户有限公司",
            "uscc": uscc(9),
            "contacts": [{"name": "王工", "phone": "13800138000", "is_primary": True}],
        },
        headers=admin_headers,
    )
    assert c.status_code == 200, c.text
    draft = {
        "schema_version": "1.0",
        "source": "guided",
        "scenario": "风扇叶轮；耐热、动平衡、颜色≤3色；注塑",
        "application_tags": ["叶轮", "风扇件"],
        "constraints": [],
        "unknowns": ["最高连续温度与测试条件", "动平衡等级/测试转速", "颜色种类与色差要求"],
        "gap_questions": [
            {"id": "q-fan-heat", "field": "heat", "priority": "blocking", "blocking": True, "question": "最高连续工作温度是多少？", "options": ["80℃ 长期", "100℃ 长期"]},
            {"id": "q-fan-balance", "field": "balance", "priority": "blocking", "blocking": True, "question": "动平衡等级/测试转速？", "options": ["G6.3", "G2.5"]},
            {"id": "q-fan-color", "field": "color", "priority": "deferable", "blocking": False, "question": "颜色数量与色差要求？", "options": ["黑/灰/白", "按色板"]},
        ],
        "assumptions": [],
        "conflicts": [],
        "external_exploration_authorized": False,
    }
    req = Requirement(
        tenant_id="tenant_demo", code="REQ-0246", customer_id=c.json()["id"], title="风扇叶轮 · 耐热、动平衡",
        description="", status="clarifying", progress=20, profile_draft_json=draft, owner_id="user-sales",
        error_message="", created_by="user-sales",
    )
    db.add(req)
    db.commit()
    rid = req.id
    d = get_detail(client, admin_headers, rid)
    assert d["status"] == "clarifying"
    assert len(d["all_gap_questions"]) == 4  # 3 个自定义缺口 + 自动补入的 q-identity
    assert len(d["gap_questions"]) == 3 and d["gap_questions"][0]["id"] == "q-identity"
    assert all(g["status"] == "open" for g in d["all_gap_questions"])
    # 第一轮：身份按假设；动平衡/颜色按自定义选项关闭
    d = dialogue(client, admin_headers, rid, {"q-identity": "由产品库匹配", "q-fan-balance": "G6.3", "q-fan-color": "黑/灰/白"})
    gm = gap_map(d)
    assert gm["q-identity"]["status"] == "assumed"
    assert gm["q-fan-balance"]["status"] == "answered" and gm["q-fan-balance"]["answer"] == "G6.3"
    assert gm["q-fan-color"]["status"] == "answered"
    # 第二轮：剩余自定义缺口可被自由文本答复关闭
    assert [g["id"] for g in d["gap_questions"]] == ["q-fan-heat"]
    d = dialogue(client, admin_headers, rid, {"q-fan-heat": "80℃ 长期"})
    assert gap_map(d)["q-fan-heat"]["status"] == "answered"
    assert d["gap_questions"] == []
    assert any(isinstance(u, str) for u in d["unknowns"])  # 历史字符串 unknown 保留展示
    # 自定义缺口被回答后 G0 可确认；字符串 unknown 不阻止基线
    r = client.post(f"/api/v1/requirements/{rid}/baselines", json={"confirmed": True}, headers=admin_headers)
    assert r.status_code == 200, r.text
    g = r.json()
    assert g["baseline"]["version_no"] == 1 and g["baseline"]["profile_json"]["identity"]["material_name"] == "由产品库匹配"
    assert g["baseline"]["profile_json"]["application_tags"] == ["叶轮", "风扇件"]
    assert g["memories"] == []
