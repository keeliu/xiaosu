"""方案创建/详情/G1/G2/封存/版本差异 API 测试（7.1、7.2、7.5）。"""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone

import pytest
from sqlalchemy import func, select

from app.models import (
    AgentRun,
    Annotation,
    Approval,
    AuditEvent,
    CostEstimate,
    EvidenceRef,
    Feedback,
    FormulaVersion,
    ReportArtifact,
    Requirement,
    RequirementBaseline,
    Scheme,
    SchemeCandidate,
)
from conftest import auth_headers
from test_matching import (
    build_world,
    demo_profile,
    make_requirement,
    r1_profile,
)

ENG = auth_headers("engineer")
PROC = auth_headers("process")
QUAL = auth_headers("quality")
SALES = auth_headers("sales")
VIEW = auth_headers("viewer")
ADMIN = auth_headers("admin")
KNOW = auth_headers("knowledge_admin")


def create(client, req_id: str, payload: dict | None = None, headers: dict | None = None):
    return client.post(f"/api/v1/requirements/{req_id}/schemes", json=payload or {}, headers=headers or ENG)


def approve_g1_g2(client, scheme_id: str, *, engineer: dict | None = None, quality: dict | None = None):
    r1 = client.post(f"/api/v1/schemes/{scheme_id}/g1",
                     json={"decision": "approved", "comment": "G1 同意方向"}, headers=engineer or ENG)
    assert r1.status_code == 200, r1.text
    r2 = client.post(f"/api/v1/schemes/{scheme_id}/g2",
                     json={"decision": "approved", "comment": "G2 同意，按验证计划执行"}, headers=quality or QUAL)
    assert r2.status_code == 200, r2.text
    return r2.json()


def get_scheme(client, scheme_id: str, headers: dict | None = None):
    return client.get(f"/api/v1/schemes/{scheme_id}", headers=headers or ENG)


# =========================================================================== 7.1 create & detail
def test_create_r2_scheme_persists_candidates_formula_process_evidence_cost_report(client, db):
    world = build_world(db, roles=("pa66", "pbt", "pcabs"))
    req_id = world["requirement"].id
    base_formula = world["products"]["pa66"]["formula"]
    from test_matching import base_components

    base_before = base_components(db, base_formula.id)
    resp = create(client, req_id)
    assert resp.status_code == 201, resp.text
    d = resp.json()
    assert d["version_no"] == 1 and d["version_label"] == "v1.0"
    assert d["status"] == "awaiting_g1" and d["status_label"] == "待 G1 方向确认"
    assert d["route_code"] == "R2" and d["parent_scheme_id"] is None
    assert d["baseline_id"] == world["baseline"].id
    assert d["requirement"]["status"] == "awaiting_confirm"
    assert d["requirement"]["progress"] == 60 and d["requirement"]["route_code"] == "R2"
    assert d["requirement"]["latest_scheme_id"] == d["id"] and d["requirement"]["active_scheme_id"] == d["id"]
    assert d["requirement"]["customer_name"] == "演示家电客户"
    assert d["baseline"]["profile_json"]["constraints"]
    assert d["baseline"]["confirmed_by_name"] == "王工"
    assert len(d["candidates"]) == 3
    assert [c["rank_no"] for c in d["candidates"]] == [1, 2, 3]
    scores = [c["match_score"] for c in d["candidates"]]
    assert scores == sorted(scores, reverse=True)
    assert all(0 <= s <= 100 for s in scores)
    for c in d["candidates"]:
        assert c["route_code"] == "R2" and c["formula"] and c["process_window"]
        f = c["formula"]
        assert f["status"] == "draft" and f["version_no"] == 2
        assert abs(f["total_pct"] - 100.0) <= 0.1
        assert f["base_polymer_id"] == c["product"]["id"]
        assert f["product_id"] == c["product"]["id"]
        assert any(comp["role"] == "base_polymer" for comp in f["components"])
        assert abs(sum(comp["mass_pct"] for comp in f["components"]) - 100.0) <= 0.1
        pw = c["process_window"]
        assert pw["window_group_id"] and pw["rows"]
        for row in pw["rows"]:
            vals = [row["min_val"], row["typ_val"], row["max_val"]]
            assert vals == sorted(vals) and row["unit"]
            assert row["status"] == "draft"
        assert c["cost"] and c["cost"]["currency"] == "CNY"
        assert c["cost"]["min"] < c["cost"]["mid"] < c["cost"]["max"]
        assert "不构成供应商报价" in " ".join(c["cost"]["basis"]["assumptions"])
        assert c["cost_mid"] == c["cost"]["mid"]
        assert c["evidence"], "candidate must carry evidence refs"
        for e in c["evidence"]:
            assert e["locator"] and e["claim"] and e["quote"] and e["quote_hash"]
            assert e["captured_at"] and e["asset"] and e["asset"]["asset_key"]
            assert e["asset_version"] == e["asset"]["version_no"]
            assert e["view_url"].startswith(f"/api/v1/reports/{d['id']}/1/")
            assert f"/evidence/{e['id']}" in e["view_url"]
        assert c["is_primary"] is (c["rank_no"] == 1)
        assert c["formula_status"] == "draft"
    pa66 = next(c for c in d["candidates"] if c["product"]["grade_code"] == "PA66-GF30")
    comps = {comp["component_code"]: comp["mass_pct"] for comp in pa66["formula"]["components"]}
    assert comps["AO-1"] == 1.0 and comps["FR-P"] == 13.0 and comps["TOU-1"] == 4.5 and comps["PA66"] == 49.5
    # 变更记录关联证据引用（id 存在，可点击）
    change_refs = [ch for ch in pa66["changes"] if ch.get("evidence_ref_ids")]
    assert change_refs and all(r["id"] and r["locator"] for ch in change_refs for r in ch["evidence_ref_ids"])
    # 已发布基础配方未被覆盖/修改
    db.expire_all()
    base_db = db.get(FormulaVersion, base_formula.id)
    assert base_db.status == "published" and base_db.version_no == 1
    assert base_components(db, base_formula.id) == base_before
    # 持久化对象
    sch = db.get(Scheme, d["id"])
    assert sch is not None and sch.report_hash == d["report"]["content_hash"] and sch.report_uri
    assert db.scalar(select(func.count()).select_from(SchemeCandidate).where(SchemeCandidate.scheme_id == d["id"])) == 3
    n_refs = db.scalar(select(func.count()).select_from(EvidenceRef).where(EvidenceRef.scheme_id == d["id"]))
    assert n_refs >= 3 * 5
    assert db.scalar(select(func.count()).select_from(CostEstimate)) == 3
    assert db.scalar(select(func.count()).select_from(ReportArtifact).where(
        ReportArtifact.scheme_id == d["id"], ReportArtifact.kind == "draft")) == 1
    assert db.scalar(select(func.count()).select_from(AgentRun).where(
        AgentRun.scheme_id == d["id"], AgentRun.run_type == "matcher_optimizer")) == 1
    audit_actions = [a.action for a in db.scalars(select(AuditEvent)).all()]
    assert "scheme.generated" in audit_actions
    # 报告元数据与可访问
    rep = d["report"]
    assert rep["available"] is True
    assert rep["html_url"].startswith(f"/api/v1/reports/{d['id']}/1/")
    assert rep["download_url"].endswith("?download=1") and rep["annotated_url"].endswith("/annotated")
    assert rep["template_version"] and rep["generated_at"]
    r = client.get(rep["html_url"])
    assert r.status_code == 200 and "小塑 AI 方案评审报告" in r.text
    # 草案水印
    assert "草案 · 待评审" in r.text


def test_get_scheme_detail_allowed_actions_by_role_and_404(client, db):
    world = build_world(db)
    resp = create(client, world["requirement"].id)
    assert resp.status_code == 201, resp.text
    sid = resp.json()["id"]

    viewer = get_scheme(client, sid, VIEW)
    assert viewer.status_code == 200
    va = viewer.json()["allowed_actions"]
    assert va == {"can_g1": False, "can_g2": False, "can_seal": False, "can_feedback": False,
                  "can_annotate": False, "can_view_report": True, "can_open_external": True}
    eng = get_scheme(client, sid, ENG).json()["allowed_actions"]
    assert eng["can_g1"] is True and eng["can_g2"] is False and eng["can_seal"] is False
    assert eng["can_feedback"] is True and eng["can_annotate"] is True and eng["can_view_report"] is True
    proc = get_scheme(client, sid, PROC).json()["allowed_actions"]
    assert proc["can_g1"] is True and proc["can_g2"] is False and proc["can_seal"] is False
    qual = get_scheme(client, sid, QUAL).json()["allowed_actions"]
    assert qual["can_g1"] is False and qual["can_g2"] is False and qual["can_seal"] is False
    sales = get_scheme(client, sid, SALES).json()["allowed_actions"]
    assert sales["can_g1"] is False and sales["can_g2"] is False and sales["can_feedback"] is True
    assert sales["can_annotate"] is True
    know = get_scheme(client, sid, KNOW).json()["allowed_actions"]
    assert know["can_feedback"] is True and know["can_g1"] is False
    # 方案不存在 / 跨租户语义：404
    assert client.get("/api/v1/schemes/does-not-exist", headers=ENG).status_code == 404
    # 未生成方案的需求：不允许越权路径
    assert client.get("/api/v1/schemes/does-not-exist", headers=VIEW).status_code == 404


def test_matches_preview_runs_engine_without_persisting_scheme(client, db):
    world = build_world(db)
    req_id = world["requirement"].id
    resp = client.post(f"/api/v1/requirements/{req_id}/matches", json={}, headers=ENG)
    assert resp.status_code == 200, resp.text
    p = resp.json()
    assert p["route_code"] == "R2" and p["needs_authorization"] is False and p["no_go"] is False
    assert p["candidates_count"] == 3 and len(p["candidates"]) == 3
    assert p["evaluated_products"] == 4
    assert p["generated_at"].endswith("Z") and p["run_mode"] == "guided"
    assert p["engine_version"] == "1.0" and p["playbook_version"]
    assert len(p["coverage_matrix"]) == len(demo_profile()["constraints"])
    matrix = p["coverage_matrix"]
    for entry in matrix:
        assert len(entry["candidates"]) == 3
        assert {c["route_code"] for c in entry["candidates"]} == {"R2"}
    heat = next(e for e in matrix if e["property_code"] == "heat_aging_retention")
    pa66_col = next(c for c in heat["candidates"] if c["grade_code"] == "PA66-GF30")
    assert pa66_col["status"] == "met" and pa66_col["projected"] is True and pa66_col["coverage"] == 1.0
    pcabs_col = next(c for c in heat["candidates"] if c["grade_code"] == "PC/ABS")
    assert pcabs_col["status"] == "met" and pcabs_col["projected"] is True
    for c in p["candidates"]:
        assert set(["product_id", "grade_code", "name", "route_code", "match_score", "confidence", "key_gaps"]).issubset(c)
        assert "projected_effects" in c and "expected_effects" in c
        assert "formula_spec" not in c and "evidence_requests" not in c
        assert 0 <= c["match_score"] <= 100
    # 不落方案/候选/证据/成本/报告
    for model in (Scheme, SchemeCandidate, EvidenceRef, CostEstimate, ReportArtifact, Approval, Feedback, Annotation):
        assert db.scalar(select(func.count()).select_from(model)) == 0, model.__name__
    # 需求不被改写
    db.expire_all()
    req = db.get(Requirement, req_id)
    assert req.status == "baseline_confirmed" and req.latest_scheme_id is None and req.progress == 40
    # 仅运行账本 + 审计
    assert db.scalar(select(func.count()).select_from(AgentRun).where(AgentRun.run_type == "matcher_preview")) == 1
    assert "requirement.match_preview" in [a.action for a in db.scalars(select(AuditEvent)).all()]
    # 无 generate 权限 → 403
    assert client.post(f"/api/v1/requirements/{req_id}/matches", json={}, headers=SALES).status_code == 403
    assert client.post(f"/api/v1/requirements/{req_id}/matches", json={}, headers=VIEW).status_code == 403
    # 预览强制 R2 + 无 Playbook 产品：候选 0，不报错
    pc1000_id = world["products"]["pc1000"]["product"].id
    p2 = client.post(f"/api/v1/requirements/{req_id}/matches",
                     json={"force_route": "R2", "preferred_product_id": pc1000_id}, headers=ENG).json()
    assert p2["route_code"] == "R2" and p2["candidates_count"] == 0 and p2["no_go"] is True
    assert p2["coverage_matrix"] == [] and p2["candidates"] == []


def test_g0_required_for_matches_and_scheme_create(client, db):
    world = build_world(db)
    req, _ = make_requirement(db, demo_profile(), with_baseline=False)
    r1 = client.post(f"/api/v1/requirements/{req.id}/schemes", json={}, headers=ENG)
    assert r1.status_code == 409 and r1.json()["code"] == "G0_REQUIRED"
    assert any(e.get("field") == "baseline" for e in r1.json()["errors"])
    r2 = client.post(f"/api/v1/requirements/{req.id}/matches", json={}, headers=ENG)
    assert r2.status_code == 409 and r2.json()["code"] == "G0_REQUIRED"
    assert db.scalar(select(func.count()).select_from(Scheme)) == 0
    assert db.scalar(select(func.count()).select_from(ReportArtifact)) == 0
    # 基线存在但无可判定约束 → 同样 G0_REQUIRED
    empty_profile = {"constraints": [], "scenario": "空基线"}
    req2, _ = make_requirement(db, empty_profile)
    r3 = client.post(f"/api/v1/requirements/{req2.id}/schemes", json={}, headers=ENG)
    assert r3.status_code == 409 and r3.json()["code"] == "G0_REQUIRED"
    assert any(e.get("field") == "constraints" for e in r3.json()["errors"])
    # 未知需求 → 404
    assert client.post("/api/v1/requirements/nope/schemes", json={}, headers=ENG).status_code == 404
    # 无 generate 权限 → 403
    world2 = world
    assert client.post(f"/api/v1/requirements/{world2['requirement'].id}/schemes", json={}, headers=SALES).status_code == 403
    _ = world


def test_r1_scheme_uses_existing_product_without_new_formula(client, db):
    world = build_world(db, profile=r1_profile(), roles=("pc1000",))
    req_id = world["requirement"].id
    resp = create(client, req_id)
    assert resp.status_code == 201, resp.text
    d = resp.json()
    assert d["route_code"] == "R1" and len(d["candidates"]) == 1
    c = d["candidates"][0]
    assert c["route_code"] == "R1" and c["product"]["grade_code"] == "PC-1000"
    assert c["formula"] and c["formula"]["status"] == "published" and c["formula"]["version_no"] == 1
    assert c["process_window"] and c["process_window"]["window_group_id"] == world["products"]["pc1000"]["window_group"]
    assert c["changes"] == [] and c["expected_effects"] == []
    assert c["cost"]["mid"] == 19.0 and c["cost"]["min"] == 18.0 and c["cost"]["max"] == 20.0
    assert c["formula_status"] == "existing" and c["validation_status"] == "existing_product"
    assert len(c["evidence"]) >= 2
    keys = {e["asset"]["asset_key"] for e in c["evidence"]}
    assert "cost-basis-note" in keys and "process-guide" in keys
    assert any(e["asset"]["asset_key"] == "pc-1000-tds" for e in c["evidence"])
    assert "仅 1 款" in c["summary"] or "仅 1 款" in c["summary"]
    # 未创建新配方、未新创建工艺窗口
    assert db.scalar(select(func.count()).select_from(FormulaVersion)) == 1
    from app.models import ProcessWindow
    assert db.scalar(select(func.count()).select_from(ProcessWindow)) == 2
    # 报告可用且含 R1 说明
    r = client.get(d["report"]["html_url"])
    assert r.status_code == 200
    assert "R1 现有产品直推" in r.text and "不生成新配方" in r.text
    assert "草案 · 待评审" in r.text


def test_r3_unauthorized_409_no_scheme_then_authorized_creates_exploratory_scheme(client, db):
    world = build_world(db, profile=demo_profile(), roles=("pp",), r3_assets=True, include_tech_notes=False)
    req_id = world["requirement"].id
    from app.models import KnowledgeAsset
    guide = db.scalar(select(KnowledgeAsset).where(KnowledgeAsset.asset_key == "process-guide"))
    guide.status = "retired"
    db.commit()
    # 未授权：409，不创建方案版本、不改需求
    before = db.get(Requirement, req_id)
    before_status = before.status
    r = create(client, req_id)
    assert r.status_code == 409, r.text
    body = r.json()
    assert body["code"] == "EXTERNAL_AUTHORIZATION_REQUIRED"
    assert body["errors"][0]["field"] == "authorize_external" and body["errors"][0]["route_code"] == "R3"
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(Scheme).where(Scheme.requirement_id == req_id)) == 0
    req = db.get(Requirement, req_id)
    assert req.status == before_status and req.latest_scheme_id is None
    assert db.scalar(select(func.count()).select_from(ReportArtifact)) == 0
    runs = db.scalars(select(AgentRun).where(AgentRun.requirement_id == req_id)).all()
    assert any(run.status == "blocked" for run in runs)
    # 授权后：创建 R3 探索性方案
    r2 = create(client, req_id, {"authorize_external": True})
    assert r2.status_code == 201, r2.text
    d = r2.json()
    assert d["route_code"] == "R3" and d["status"] == "awaiting_g1"
    assert 1 <= len(d["candidates"]) <= 3
    c = d["candidates"][0]
    assert c["route_code"] == "R3" and c["product"] is None and c["formula"] is None
    assert c["process_window"] is None and c["cost"] is None
    assert c["title"].startswith("库外探索线索 A ·")
    assert c["confidence"] == "low" and c["match_score"] in (45.0, 47.0, 49.0)
    assert c["evidence"] and c["evidence"][0]["asset"]["asset_type"] in ("patent", "literature", "standard", "process_sop")
    assert c["evidence"][0]["asset"]["asset_key"] in ("patent-cn-thermal-aging-pp", "lit-washing-machine-pa66")
    assert any("FTO" in x for x in c["risks"])
    assert d["requirement"]["status"] == "awaiting_confirm" and d["requirement"]["route_code"] == "R3"
    rp = client.get(d["report"]["html_url"])
    assert rp.status_code == 200 and "R3 库外探索" in rp.text and "不构成 FTO" in rp.text
    # 其他产品未生成（未跳过产品库）
    assert db.scalar(select(func.count()).select_from(Scheme).where(Scheme.requirement_id == req_id)) == 1


def test_r3_authorized_but_no_evidence_returns_422_needs_evidence(client, db):
    world = build_world(db, profile=demo_profile(), roles=("pp",), r3_assets=False, include_tech_notes=False)
    from app.models import KnowledgeAsset
    guide = db.scalar(select(KnowledgeAsset).where(KnowledgeAsset.asset_key == "process-guide"))
    guide.status = "retired"
    db.commit()
    req_id = world["requirement"].id
    r = create(client, req_id, {"authorize_external": True})
    assert r.status_code == 422, r.text
    body = r.json()
    assert body["code"] == "EVIDENCE_INSUFFICIENT"
    assert "No-go" in body["detail"] or "证据不足" in body["detail"]
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(Scheme).where(Scheme.requirement_id == req_id)) == 0
    assert db.scalar(select(func.count()).select_from(ReportArtifact)) == 0
    req = db.get(Requirement, req_id)
    assert req.status == "needs_evidence" and req.error_message
    assert "scheme.generate_blocked" in [a.action for a in db.scalars(select(AuditEvent)).all()]


def test_force_r2_preferred_without_playbook_returns_422_and_marks_needs_evidence(client, db):
    world = build_world(db)
    req_id = world["requirement"].id
    pc1000_id = world["products"]["pc1000"]["product"].id
    r = create(client, req_id, {"force_route": "R2", "preferred_product_id": pc1000_id})
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "EVIDENCE_INSUFFICIENT"
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(Scheme)) == 0
    req = db.get(Requirement, req_id)
    assert req.status == "needs_evidence" and req.error_message and req.latest_scheme_id is None
    # 补证/重试：同基线正常生成新版本仍可行
    ok = create(client, req_id)
    assert ok.status_code == 201 and ok.json()["version_no"] == 1
    db.expire_all()
    assert db.get(Requirement, req_id).status == "awaiting_confirm"


def test_create_validation_and_parent_checks(client, db):
    world = build_world(db)
    req_id = world["requirement"].id
    r = create(client, req_id, {"parent_scheme_id": "nope"})
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_ERROR"
    assert any(e["field"] == "parent_scheme_id" for e in r.json()["errors"]) if r.json()["errors"] else True
    assert db.scalar(select(func.count()).select_from(Scheme)) == 0
    r2 = create(client, req_id, {"force_route": "R9"})
    assert r2.status_code == 422 and r2.json()["code"] == "VALIDATION_ERROR"
    assert db.scalar(select(func.count()).select_from(Scheme)) == 0
    # 供应商/查看者不可生成
    for h in (VIEW, SALES, KNOW, QUAL):
        assert create(client, req_id, {}, headers=h).status_code == 403


# =========================================================================== 7.2 approvals & sealing
def test_g1_permissions_state_and_selection_audit(client, db):
    world = build_world(db)
    d = create(client, world["requirement"].id).json()
    sid = d["id"]
    cand_ids = [c["id"] for c in d["candidates"]]
    # 权限：仅 engineer/process/admin 可 G1
    for h in (SALES, VIEW, QUAL, KNOW):
        rr = client.post(f"/api/v1/schemes/{sid}/g1", json={"decision": "approved", "comment": "x"}, headers=h)
        assert rr.status_code == 403, h
    # 退回必须填写意见
    r = client.post(f"/api/v1/schemes/{sid}/g1", json={"decision": "rejected", "comment": "   "}, headers=ENG)
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_ERROR"
    assert any(e["field"] == "comment" for e in r.json()["errors"])
    # 非法候选 ID
    r = client.post(f"/api/v1/schemes/{sid}/g1",
                    json={"decision": "approved", "comment": "ok", "selected_candidates": ["bogus"]}, headers=ENG)
    assert r.status_code == 422 and any(e["field"] == "selected_candidates" for e in r.json()["errors"])
    # 尚未批准时 G2 不可执行（G1 必填）
    g2 = client.post(f"/api/v1/schemes/{sid}/g2", json={"decision": "approved", "comment": "x"}, headers=QUAL)
    assert g2.status_code == 409 and g2.json()["code"] == "G1_REQUIRED"
    # 批准 G1 + 选择候选范围
    selected = [cand_ids[0], cand_ids[1]]
    r = client.post(f"/api/v1/schemes/{sid}/g1",
                    json={"decision": "approved", "comment": "同意 R2 方向，优先前两名", "selected_candidates": selected},
                    headers=ENG)
    assert r.status_code == 200, r.text
    d1 = r.json()
    assert d1["status"] == "awaiting_g2" and d1["status_label"] == "待 G2 工程复核"
    assert d1["g1"]["approved_by"] == "user-engineer" and d1["g1"]["approved_by_name"] == "王工"
    assert d1["g1"]["comment"] == "同意 R2 方向，优先前两名"
    assert d1["requirement"]["status"] == "awaiting_confirm" and d1["requirement"]["progress"] == 75
    db.expire_all()
    g1_rows = db.scalars(select(Approval).where(Approval.target_id == sid, Approval.gate == "G1")).all()
    assert len(g1_rows) == 1 and g1_rows[0].decision == "approved" and g1_rows[0].actor_id == "user-engineer"
    assert "批准候选范围" in g1_rows[0].comment and "#1" in g1_rows[0].comment
    audit = db.scalars(select(AuditEvent).where(AuditEvent.action == "scheme.g1_approved")).all()
    assert audit and audit[0].detail_json.get("selected_candidates") == selected
    assert audit[0].actor_id == "user-engineer" and audit[0].actor_role == "engineer"
    # 已决定后再次 G1 → 409
    again = client.post(f"/api/v1/schemes/{sid}/g1", json={"decision": "approved", "comment": "again"}, headers=ENG)
    assert again.status_code == 409 and again.json()["code"] == "INVALID_STATE_TRANSITION"
    # 审计/审批记录可通过详情读取
    det = get_scheme(client, sid, ENG).json()
    assert [a["gate"] for a in det["approvals"]] == ["G1"]
    assert det["approvals"][0]["actor_role"] == "engineer"


def test_g1_reject_requires_comment_and_returns_to_matching(client, db):
    world = build_world(db)
    d = create(client, world["requirement"].id).json()
    sid = d["id"]
    r = client.post(f"/api/v1/schemes/{sid}/g1", json={"decision": "rejected"}, headers=PROC)
    assert r.status_code == 422
    r = client.post(f"/api/v1/schemes/{sid}/g1",
                    json={"decision": "rejected", "comment": "方向不符合客户成本目标，退回重新匹配"}, headers=PROC)
    assert r.status_code == 200, r.text
    d2 = r.json()
    assert d2["status"] == "rejected" and d2["status_label"] == "已退回"
    assert d2["g1"]["comment"].startswith("方向不符合")
    assert d2["sealed_at"] is None
    db.expire_all()
    req = db.get(Requirement, d["requirement_id"])
    assert req.status == "matching" and req.progress == 50
    assert "G1 退回" in req.error_message
    sch = db.get(Scheme, sid)
    assert sch.report_hash == d["report"]["content_hash"]  # 草案报告保留，不生成封存版
    artifacts = db.scalars(select(ReportArtifact).where(ReportArtifact.scheme_id == sid)).all()
    assert [a.kind for a in artifacts] == ["draft"]
    audit = db.scalars(select(AuditEvent).where(AuditEvent.action == "scheme.g1_rejected")).all()
    assert audit and audit[0].detail_json.get("comment")
    # 被退回方案不能封存 / 再 G1 / 反馈
    assert client.post(f"/api/v1/schemes/{sid}/seal", headers=PROC).status_code == 409
    assert client.post(f"/api/v1/schemes/{sid}/g1", json={"decision": "approved"}, headers=ENG).status_code == 409
    fb = client.post(f"/api/v1/schemes/{sid}/feedback", json={"comment": "谢谢"}, headers=ENG)
    assert fb.status_code == 409 and fb.json()["code"] == "INVALID_STATE_TRANSITION"
    # 重新生成新版本：旧退回版本标记 superseded，新版本 parent 指向旧版
    nv = create(client, d["requirement_id"])
    assert nv.status_code == 201 and nv.json()["version_no"] == 2
    assert nv.json()["parent_scheme_id"] == sid
    db.expire_all()
    old = db.get(Scheme, sid)
    assert old.status == "superseded" and old.superseded_by_id == nv.json()["id"]


def test_g2_permissions_approve_seals_report_and_requirement(client, db):
    world = build_world(db)
    d = create(client, world["requirement"].id).json()
    sid = d["id"]
    # G1 前不可 G2（且需要 G1 记录）
    r = client.post(f"/api/v1/schemes/{sid}/g2", json={"decision": "approved", "comment": "x"}, headers=QUAL)
    assert r.status_code == 409 and r.json()["code"] == "G1_REQUIRED"
    assert client.post(f"/api/v1/schemes/{sid}/g1", json={"decision": "approved", "comment": "G1 ok"}, headers=ENG).status_code == 200
    # 仅 process/quality/admin 可 G2
    for h in (ENG, SALES, VIEW, KNOW):
        rg = client.post(f"/api/v1/schemes/{sid}/g2", json={"decision": "approved", "comment": "x"}, headers=h)
        assert rg.status_code == 403, h
    rg = client.post(f"/api/v1/schemes/{sid}/g2",
                     json={"decision": "approved", "comment": "工程复核通过；要求 1.5 mm UL94 与 1000h 老化验证"}, headers=QUAL)
    assert rg.status_code == 200, rg.text
    d2 = rg.json()
    assert d2["status"] == "sealed" and d2["status_label"] == "已封存" and d2["sealed_at"]
    assert d2["g2"]["approved_by"] == "user-quality" and d2["g2"]["comment"].startswith("工程复核通过")
    assert d2["requirement"]["status"] == "delivered" and d2["requirement"]["progress"] == 100
    assert d2["requirement"]["error_message"] == ""
    assert d2["allowed_actions"]["can_g1"] is False and d2["allowed_actions"]["can_g2"] is False
    assert d2["allowed_actions"]["can_seal"] is False and d2["allowed_actions"]["can_view_report"] is True
    # 封存报告：哈希、模板、时间、产物
    db.expire_all()
    sch = db.get(Scheme, sid)
    assert sch.status == "sealed" and sch.sealed_at is not None
    artifacts = db.scalars(select(ReportArtifact).where(ReportArtifact.scheme_id == sid).order_by(ReportArtifact.created_at)).all()
    assert [a.kind for a in artifacts] == ["draft", "sealed"]
    assert artifacts[-1].content_hash == sch.report_hash == d2["report"]["content_hash"]
    assert artifacts[-1].template_version == d2["report"]["template_version"]
    from app.storage import get_storage
    sealed_html = get_storage().read_text(sch.report_uri)
    assert hashlib.sha256(sealed_html.encode("utf-8")).hexdigest() == sch.report_hash
    assert "已封存 · 仅供工程评审" in sealed_html
    assert "G2 工程复核" in sealed_html and "工程复核通过" in sealed_html
    assert d2["report"]["available"] is True
    # HTTP 访问返回相同内容与安全响应头
    rget = client.get(d2["report"]["html_url"])
    assert rget.status_code == 200
    assert rget.text == sealed_html
    assert hashlib.sha256(rget.content).hexdigest() == sch.report_hash
    assert "default-src 'none'" in rget.headers["content-security-policy"]
    # 审批记录完整（G1 + G2），按时间顺序
    gates = [a["gate"] for a in d2["approvals"]]
    assert gates == ["G1", "G2"]
    assert d2["approvals"][1]["actor_role"] == "quality" and d2["approvals"][1]["decision"] == "approved"
    # 重复 G2 / G1 → 409
    again = client.post(f"/api/v1/schemes/{sid}/g2", json={"decision": "approved", "comment": "again"}, headers=QUAL)
    assert again.status_code == 409 and again.json()["code"] == "INVALID_STATE_TRANSITION"
    again1 = client.post(f"/api/v1/schemes/{sid}/g1", json={"decision": "approved", "comment": "again"}, headers=ENG)
    assert again1.status_code == 409
    # 审计
    actions = [a.action for a in db.scalars(select(AuditEvent)).all()]
    assert "scheme.g2_approved" in actions and "scheme.sealed" in actions and "scheme.g1_approved" in actions
    # 封存后 seal 幂等（process 有 schemes.g2）
    seal = client.post(f"/api/v1/schemes/{sid}/seal", headers=PROC)
    assert seal.status_code == 200 and seal.json()["report"]["content_hash"] == sch.report_hash
    assert seal.json()["status"] == "sealed"
    # 封存后只读：所有写动作不可用；详情无编辑入口（allowed_actions 全 false）
    det = get_scheme(client, sid, PROC).json()
    act = det["allowed_actions"]
    assert act["can_g1"] is False and act["can_g2"] is False and act["can_seal"] is False
    assert act["can_feedback"] is True  # 反馈通过新版本回写，不改封存件
    assert act["can_view_report"] is True


def test_g2_reject_requires_comment_and_rolls_back_without_seal(client, db):
    world = build_world(db)
    d = create(client, world["requirement"].id).json()
    sid = d["id"]
    client.post(f"/api/v1/schemes/{sid}/g1", json={"decision": "approved", "comment": "G1 ok"}, headers=ENG)
    r = client.post(f"/api/v1/schemes/{sid}/g2", json={"decision": "rejected", "comment": " "}, headers=QUAL)
    assert r.status_code == 422 and any(e["field"] == "comment" for e in r.json()["errors"])
    r = client.post(f"/api/v1/schemes/{sid}/g2",
                    json={"decision": "rejected", "comment": "长期老化证据不足，退回 R2 补证"}, headers=QUAL)
    assert r.status_code == 200, r.text
    d2 = r.json()
    assert d2["status"] == "rejected" and d2["sealed_at"] is None
    assert d2["g2"]["comment"].startswith("长期老化证据不足")
    db.expire_all()
    req = db.get(Requirement, d["requirement_id"])
    assert req.status == "optimizing" and req.progress == 80
    assert "G2 退回" in req.error_message and "R2" in req.error_message
    artifacts = db.scalars(select(ReportArtifact).where(ReportArtifact.scheme_id == sid)).all()
    assert [a.kind for a in artifacts] == ["draft"]  # 不生成封存版
    sch = db.get(Scheme, sid)
    assert sch.report_hash == d["report"]["content_hash"]
    audit = db.scalars(select(AuditEvent).where(AuditEvent.action == "scheme.g2_rejected")).all()
    assert audit and "R2" in audit[0].detail_json.get("target_step", "")
    # 退回后不能封存、不能再 G2
    seal = client.post(f"/api/v1/schemes/{sid}/seal", headers=PROC)
    assert seal.status_code == 409
    g2 = client.post(f"/api/v1/schemes/{sid}/g2", json={"decision": "approved", "comment": "x"}, headers=QUAL)
    assert g2.status_code == 409
    # 已退回方案不允许直接反馈（需重新生成版本后再反馈；旧版保留）
    fb = client.post(f"/api/v1/schemes/{sid}/feedback", json={"comment": "请补强老化证据后再评审"}, headers=ENG)
    assert fb.status_code == 409 and fb.json()["code"] == "INVALID_STATE_TRANSITION"
    assert len(db.scalars(select(Scheme).where(Scheme.requirement_id == d["requirement_id"])).all()) == 1


def test_seal_gate_order_and_permissions(client, db):
    world = build_world(db)
    d = create(client, world["requirement"].id).json()
    sid = d["id"]
    # G1 未过不可封存
    r = client.post(f"/api/v1/schemes/{sid}/seal", headers=PROC)
    assert r.status_code == 409 and r.json()["code"] == "G1_REQUIRED"
    # G2 未过不可封存（G1 批准不能替代 G2）
    assert client.post(f"/api/v1/schemes/{sid}/g1", json={"decision": "approved", "comment": "ok"}, headers=ENG).status_code == 200
    r = client.post(f"/api/v1/schemes/{sid}/seal", headers=PROC)
    assert r.status_code == 409 and r.json()["code"] == "G2_REQUIRED"
    # engineer 无 schemes.g2，不能 seal
    assert client.post(f"/api/v1/schemes/{sid}/seal", headers=ENG).status_code == 403
    # G2 通过后已封存；seal 幂等
    rg = client.post(f"/api/v1/schemes/{sid}/g2", json={"decision": "approved", "comment": "ok"}, headers=PROC)
    assert rg.status_code == 200 and rg.json()["status"] == "sealed"
    again = client.post(f"/api/v1/schemes/{sid}/seal", headers=QUAL)
    assert again.status_code == 200 and again.json()["status"] == "sealed"
    assert again.json()["report"]["content_hash"] == rg.json()["report"]["content_hash"]
    assert db.scalar(select(func.count()).select_from(Scheme).where(Scheme.status == "sealed")) == 1


def test_g2_reject_route_specific_requirement_status(client, db):
    # R1 方案 G2 退回 → requirement matching
    world = build_world(db, profile=r1_profile(), roles=("pc1000",))
    d = create(client, world["requirement"].id).json()
    assert d["route_code"] == "R1"
    client.post(f"/api/v1/schemes/{d['id']}/g1", json={"decision": "approved", "comment": "ok"}, headers=ENG)
    r = client.post(f"/api/v1/schemes/{d['id']}/g2", json={"decision": "rejected", "comment": "需换牌号"}, headers=QUAL)
    assert r.status_code == 200 and r.json()["status"] == "rejected"
    db.expire_all()
    req = db.get(Requirement, world["requirement"].id)
    assert req.status == "matching"


def test_new_version_supersedes_old_keeps_sealed_report_immutable(client, db):
    world = build_world(db)
    req_id = world["requirement"].id
    v1 = create(client, req_id).json()
    v1_sealed = approve_g1_g2(client, v1["id"])
    assert v1_sealed["status"] == "sealed"
    old_hash = v1_sealed["report"]["content_hash"]
    old_html = client.get(v1_sealed["report"]["html_url"]).text
    old_formula_ids = [c["formula"]["id"] for c in v1_sealed["candidates"]]
    old_cand_ids = [c["id"] for c in v1_sealed["candidates"]]
    # 生成 v2（不授权外部）：parent 指向 v1；v2 = pending G1
    r2 = create(client, req_id)
    assert r2.status_code == 201, r2.text
    v2 = r2.json()
    assert v2["version_no"] == 2 and v2["version_label"] == "v2.0"
    assert v2["parent_scheme_id"] == v1["id"] and v2["status"] == "awaiting_g1"
    # 旧封存版本：状态保持 sealed，仅记录 superseded_by_id；报告哈希/内容不变
    db.expire_all()
    old = db.get(Scheme, v1["id"])
    assert old.status == "sealed" and old.superseded_by_id == v2["id"]
    assert old.report_hash == old_hash
    assert old.report_uri and old.sealed_at is not None
    r_old = client.get(v1_sealed["report"]["html_url"])
    assert r_old.status_code == 200 and r_old.text == old_html
    assert hashlib.sha256(r_old.content).hexdigest() == old_hash
    # 旧配方/候选保留
    db.expire_all()
    for fid in old_formula_ids:
        f = db.get(FormulaVersion, fid)
        assert f is not None and f.status == "draft"
    for cid in old_cand_ids:
        assert db.get(SchemeCandidate, cid) is not None
    # 新版本使用新配方版本（同 formula_code 递增），未覆盖旧版
    pa66 = next(c for c in v2["candidates"] if c["product"]["grade_code"] == "PA66-GF30")
    assert pa66["formula"]["version_no"] == 3
    assert pa66["formula"]["id"] not in old_formula_ids
    # 需求指向最新版本
    req = db.get(Requirement, req_id)
    assert req.latest_scheme_id == v2["id"] and req.active_scheme_id == v2["id"]
    assert req.status == "awaiting_confirm" and req.progress == 60
    # 旧版详情仍可打开；版本时间线包含两版
    old_detail = get_scheme(client, v1["id"], ENG)
    assert old_detail.status_code == 200
    versions = old_detail.json()["versions"]
    assert [(v["version_no"], v["status"]) for v in versions] == [(1, "sealed"), (2, "awaiting_g1")]
    assert old_detail.json()["report"]["content_hash"] == old_hash
    # 新版详情版本列表
    new_detail = get_scheme(client, v2["id"], ENG).json()
    assert new_detail["versions"][0]["id"] == v1["id"] and new_detail["versions"][0]["status"] == "sealed"
    # v2 尚未封存：其报告为 draft
    assert new_detail["report"]["available"] is True
    assert "草案 · 待评审" in client.get(new_detail["report"]["html_url"]).text


# =========================================================================== 7.5 diff & annotations
def test_scheme_diff_endpoint(client, db):
    world = build_world(db)
    req_id = world["requirement"].id
    v1 = create(client, req_id).json()
    v2 = create(client, req_id).json()
    r = client.get(f"/api/v1/schemes/{v2['id']}/diff", params={"against": v1["id"]}, headers=ENG)
    assert r.status_code == 200, r.text
    diff = r.json()
    assert diff["scheme"]["version_no"] == 2 and diff["against"]["version_no"] == 1
    assert diff["baseline_changed"] is False and diff["route_changed"] is False
    assert diff["status_changed"] is True and diff["against"]["status"] == "superseded"
    assert diff["added"] == [] and diff["removed"] == [] and len(diff["modified"]) == 3
    by_key = {c["key"]: c for c in diff["candidate_changes"]}
    pa66 = next(c for c in diff["modified"] if c["grade_code"] == "PA66-GF30")
    assert "formula_version_no" in pa66["changes"]
    assert pa66["changes"]["formula_version_no"]["from"] == 2 and pa66["changes"]["formula_version_no"]["to"] == 3
    assert "match_score" not in pa66["changes"]  # 相同配方/约束得分未变
    assert "2" in diff["summary"] or "v2.0" in diff["summary"]
    # 同版本对比：无变化
    same = client.get(f"/api/v1/schemes/{v2['id']}/diff", params={"against": v2["id"]}, headers=ENG).json()
    assert same["modified"] == [] and same["added"] == [] and same["removed"] == []
    # 非法 against → 404；无读权限（未登录演示为 admin 可读）→ 仍 200 由服务端权限控制
    assert client.get(f"/api/v1/schemes/{v2['id']}/diff", params={"against": "nope"}, headers=ENG).status_code == 404


def test_annotation_derivative_does_not_change_sealed_report(client, db):
    world = build_world(db)
    d = create(client, world["requirement"].id).json()
    sid = d["id"]
    sealed = approve_g1_g2(client, sid)
    base_hash = sealed["report"]["content_hash"]
    base_html = client.get(sealed["report"]["html_url"]).text
    # viewer 不可批注；空批注 422
    assert client.post(f"/api/v1/schemes/{sid}/annotations", json={"comment": "x"}, headers=VIEW).status_code == 403
    assert client.post(f"/api/v1/schemes/{sid}/annotations", json={"comment": "  "}, headers=ENG).status_code == 422
    # engineer 可批注（非反馈权限也允许）
    r = client.post(f"/api/v1/schemes/{sid}/annotations",
                    json={"comment": "请复核阻燃剂成本与薄壁阻燃的平衡", "anchor": "candidate:1"}, headers=ENG)
    assert r.status_code == 201, r.text
    ann = r.json()
    assert ann["author_name"] == "王工" and ann["anchor"] == "candidate:1"
    assert ann["id"] and ann["created_at"]
    # 详情含批注，封存正文与哈希不变
    det = get_scheme(client, sid, ENG).json()
    assert len(det["annotations"]) == 1 and det["annotations"][0]["comment"].startswith("请复核")
    assert det["report"]["content_hash"] == base_hash
    assert client.get(sealed["report"]["html_url"]).text == base_html
    assert hashlib.sha256(client.get(sealed["report"]["html_url"]).content).hexdigest() == base_hash
    # 基础报告不包含批注；批注派生版包含；?annotated=1 等价
    assert "请复核阻燃剂成本" not in base_html
    ann_html = client.get(sealed["report"]["annotated_url"])
    assert ann_html.status_code == 200
    assert "请复核阻燃剂成本与薄壁阻燃的平衡" in ann_html.text and "批注派生版" in ann_html.text
    q = client.get(sealed["report"]["html_url"], params={"annotated": 1})
    assert q.status_code == 200 and "请复核阻燃剂成本" in q.text and "批注派生版" in q.text
    # 封存文件与 DB 哈希未被批注改变
    db.expire_all()
    sch = db.get(Scheme, sid)
    assert sch.report_hash == base_hash
    from app.storage import get_storage
    assert hashlib.sha256(get_storage().read_text(sch.report_uri).encode("utf-8")).hexdigest() == base_hash
    # 服务端删/改批注不影响正文（批注是独立表）
    db.query(Annotation).filter(Annotation.scheme_id == sid).delete()
    db.commit()
    assert client.get(sealed["report"]["html_url"]).text == base_html


def test_annotations_allowed_on_superseded_old_version(client, db):
    world = build_world(db)
    v1 = create(client, world["requirement"].id).json()
    approve_g1_g2(client, v1["id"])
    v2 = create(client, world["requirement"].id).json()
    assert v2["version_no"] == 2
    # 旧封存版本仍可追加批注（派生），不改正文与哈希
    r = client.post(f"/api/v1/schemes/{v1['id']}/annotations", json={"comment": "旧版批注：保留归档"}, headers=PROC)
    assert r.status_code == 201
    old = get_scheme(client, v1["id"], PROC)
    assert old.status_code == 200 and old.json()["status"] == "sealed"
    assert "旧版批注" in client.get(old.json()["report"]["annotated_url"]).text
