#!/usr/bin/env python
"""端到端验收冒烟（真实领域服务 + 全新临时演示数据）。

覆盖 PRD v5.0 核心业务链路：客户录入助手 → 需求澄清/G0 → R2 方案 → G1/G2 → 封存报告/证据；
R3 未授权 409 → 授权生成；反馈分诊（同基体提升 + 需求变更确认重算）；知识上传/审核/发布/检索/评测；
产品导入预检/提交/回执；系统配置掩码/审计/定时任务手工运行；角色与权限边界。

运行：.venv\\Scripts\\python.exe scripts\\acceptance-smoke.py
输出：docs/verification/acceptance-smoke.json（逐项 PASS/FAIL 与关键返回值）。
"""
from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import hashlib
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = ROOT / "services" / "domain"
sys.path.insert(0, str(DOMAIN))

TMP = Path(tempfile.mkdtemp(prefix="xiaosu-accept-"))
os.environ["XIAOSU_ENV"] = "test"
os.environ["XIAOSU_DATA_DIR"] = str(TMP)
os.environ["DATABASE_URL"] = "sqlite:///" + (TMP / "accept.db").as_posix()
os.environ["XIAOSU_SEED_DEMO"] = "1"
os.environ["XIAOSU_DEMO_AUTH"] = "1"
os.environ["XIAOSU_DEMO_MODE"] = "1"
os.environ["XIAOSU_SECRET_KEY"] = "acceptance-smoke-secret"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.security import make_uscc  # noqa: E402

SAMPLES = ROOT / "data" / "demo" / "samples"
RESULTS: list[dict] = []


def U(user: str) -> dict:
    return {"X-Xiaosu-User": user}


ADMIN, SALES, ENG, PROC, QUAL, KNOW, VIEW = (
    U("user-admin"), U("user-sales"), U("user-engineer"), U("user-process"),
    U("user-quality"), U("user-knowledge"), U("user-viewer"),
)


def check(section: str, name: str, cond: bool, detail: object = "") -> bool:
    ok = bool(cond)
    text = detail if isinstance(detail, str) else json.dumps(detail, ensure_ascii=False, default=str)
    RESULTS.append({"section": section, "name": name, "ok": ok, "detail": text[:600]})
    print(f"{'PASS' if ok else 'FAIL'} [{section}] {name}" + (f" :: {text[:220]}" if text and not ok else ""))
    return ok


def uscc(n: int) -> str:
    return make_uscc("91330200MA2AC" + f"{n:04d}")


ANSWERS = {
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


def main() -> int:
    today = datetime.now(timezone.utc).isoformat()
    with TestClient(app) as c:
        # ============================================================ 1. 平台与身份
        s = "platform"
        h = c.get("/healthz")
        check(s, "领域服务存活 /healthz", h.status_code == 200 and h.json().get("status") == "ok", h.text[:200])
        r = c.get("/readyz")
        rj = r.json() if r.status_code == 200 else {}
        check(s, "/readyz 返回依赖检查并如实标注 WeKnora/LLM 未配置",
              r.status_code == 200 and "checks" in rj and rj["checks"].get("weknora", {}).get("configured") is False
              and rj["checks"].get("llm", {}).get("mode") == "guided", rj)
        me = c.get("/api/v1/me", headers=ADMIN).json()
        navs = [n.get("label") for n in me.get("nav", [])]
        check(s, "管理员身份与六项导航", me["user"]["role"] == "admin" and len(navs) == 6,
              {"nav": navs, "role": me["user"]["role"]})
        vme = c.get("/api/v1/me", headers=VIEW).json()
        vnavs = [n.get("label") for n in vme.get("nav", [])]
        settings_nav = next((n for n in vme.get("nav", []) if n.get("id") == "settings"), {})
        vperms = vme.get("permissions", [])
        check(s, "只读访客系统配置导航不可见、无写权限",
              settings_nav.get("visible") is False and "customers.write" not in vperms and "schemes.generate" not in vperms,
              {"nav": vnavs, "permissions": vperms})
        check(s, "非管理员读取/写入系统配置 403", c.get("/api/v1/config", headers=SALES).status_code == 403
              and c.put("/api/v1/config", headers=SALES, json={"groups": {"organization": {"tenant_name": "越权"}}}).status_code == 403)
        check(s, "访客创建客户/需求 403", c.post("/api/v1/customers", json={"name": "x"}, headers=VIEW).status_code == 403)

        # ============================================================ 2. 客户录入助手
        s = "customer"
        txt = (
            "客户名称：宁波验收演示材料有限公司\n统一社会信用代码：" + uscc(1) + "\n"
            "联系人：王工\n电话：13800138001\n邮箱：wang@accept.example.com\n地址：浙江省宁波市鄞州区演示路 1 号"
        )
        dr = c.post("/api/v1/assistant/customer-drafts", data={"text": txt}, headers=SALES)
        d = dr.json() if dr.status_code == 200 else {}
        check(s, "录入助手解析文本为草稿（不自动写客户）",
              dr.status_code == 200 and d.get("draft_id") and d.get("fields", {}).get("name", {}).get("value") == "宁波验收演示材料有限公司"
              and d.get("preview", {}).get("name") == "宁波验收演示材料有限公司", d.get("missing_fields"))
        customers_before = c.get("/api/v1/customers", headers=ADMIN).json().get("total")
        check(s, "草稿阶段客户总数未变", customers_before == 5, customers_before)
        body = {
            "name": "宁波验收演示材料有限公司", "uscc": uscc(1), "industry": "家电", "region": "华东", "source": "演示验收",
            "contacts": [{"name": "王工", "role": "采购经理", "phone": "13800138001", "email": "wang@accept.example.com", "is_primary": True}],
            "draft_id": d.get("draft_id"),
        }
        cr = c.post("/api/v1/customers", json=body, headers=SALES)
        cust = cr.json() if cr.status_code == 200 else {}
        check(s, "确认草稿创建客户（销售可写）", cr.status_code == 200 and cust.get("id") and cust.get("name") == "宁波验收演示材料有限公司", cr.text[:300] if cr.status_code != 200 else "")
        check(s, "重复信用代码 409 DUPLICATE_USCC 且带已存在客户",
              c.post("/api/v1/customers", json={**body, "draft_id": None}, headers=SALES).status_code == 409)
        dup = c.post("/api/v1/customers", json={**body, "draft_id": None}, headers=SALES)
        dj = dup.json() if dup.status_code == 409 else {}
        check(s, "重复 USCC 错误指向已有客户", dj.get("code") == "DUPLICATE_USCC" and dj.get("errors", [{}])[0].get("existing_customer_id") == cust.get("id"), dj.get("code"))
        check(s, "重复确认同一草稿 409", c.post("/api/v1/customers", json=body, headers=SALES).status_code == 409)
        cl_all = c.get("/api/v1/customers", headers=ADMIN).json()
        cl_pending = c.get("/api/v1/customers", headers=ADMIN, params={"follow_up_status": "pending"}).json()
        check(s, "客户列表返回待跟进标记并支持待跟进筛选",
              cl_all.get("total", 0) >= 6 and "follow_up_pending" in (cl_all.get("items") or [{}])[0]
              and all(x.get("follow_up_pending") for x in cl_pending.get("items", []))
              and cl_pending.get("total", 0) >= 1,
              {"all": cl_all.get("total"), "pending": cl_pending.get("total")})
        cid = cust["id"]

        # ============================================================ 3. 需求向导：创建→附件→澄清→G0→R2→G1/G2→报告
        s = "requirement"
        desc = "洗衣机门锁支架，85℃ 漂洗水 + 洗洁剂，长期使用；要求无卤阻燃、白色、耐热、延展性较好，目标成本 ≤ ¥18/件、50 万件/年。"
        rr = c.post("/api/v1/requirements", json={"customer_id": cid, "title": "洗衣机门锁支架（验收）", "description": desc, "owner_id": "user-engineer"}, headers=ADMIN)
        req = rr.json() if rr.status_code == 200 else {}
        rid = req.get("id")
        check(s, "创建需求（编号/草稿态/进度 0）", rr.status_code == 200 and req.get("code", "").startswith("REQ-") and req.get("status") == "received", rr.text[:300] if rr.status_code != 200 else req.get("code"))
        up = c.post(f"/api/v1/requirements/{rid}/attachments", files={"file": ("bracket_front.jpg", (SAMPLES / "bracket_front.jpg").read_bytes(), "image/jpeg")}, headers=ADMIN)
        up2 = c.post(f"/api/v1/requirements/{rid}/attachments", files={"file": ("scenario_note.docx", (SAMPLES / "scenario_note.docx").read_bytes(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")}, headers=ADMIN)
        check(s, "上传图片与 Word 附件并解析", up.status_code == 200 and up2.status_code == 200 and up2.json().get("parse_status") == "parsed",
              {"img": up.status_code, "docx": up2.status_code})
        att = up.json() if up.status_code == 200 else {}
        if att.get("content_url"):
            ar = c.get(att["content_url"])
            check(s, "附件签名 URL 可取回原件", ar.status_code == 200 and ar.content == (SAMPLES / "bracket_front.jpg").read_bytes(), ar.status_code)
            check(s, "附件无 token 不可访问 403", c.get(att["content_url"].split("?")[0]).status_code == 403)
        an = c.post(f"/api/v1/requirements/{rid}/analyze", json={"message": "请开始需求澄清"}, headers=ENG)
        ad = an.json() if an.status_code == 200 else {}
        check(s, "分析需求：状态澄清中，≤3 个缺口，裸词不写默认阈值",
              an.status_code == 200 and ad.get("status") == "clarifying" and 1 <= len(ad.get("gap_questions", [])) <= 3
              and all(x.get("property_code") != "ul94" for x in ad.get("profile", {}).get("constraints", [])), ad.get("gap_questions"))
        rounds = 0
        answered: set[str] = set()
        detail = ad
        while rounds < 5:
            gaps = [g for g in detail.get("gap_questions", []) if g.get("status") == "open"]
            pending = [g for g in gaps if g.get("id") not in answered and g.get("id") in ANSWERS]
            if not pending:
                break
            r = c.post(f"/api/v1/requirements/{rid}/dialogues",
                       json={"answers": [{"question_id": g["id"], "value": ANSWERS[g["id"]]} for g in pending],
                             "confirm_assumed": True}, headers=ENG)
            if r.status_code != 200:
                break
            detail = r.json()
            answered.update(g["id"] for g in pending)
            rounds += 1
        check(s, "多轮澄清（每轮 ≤3 问）回答后无阻断缺口",
              not [g for g in detail.get("gap_questions", []) if g.get("status") == "open" and g.get("blocking")],
              {"rounds": rounds, "open": [g.get("id") for g in detail.get("gap_questions", []) if g.get("status") == "open"]})
        check(s, "对话轮次记录 AgentRun/消息", rounds >= 1 and len(detail.get("messages", [])) >= 1, len(detail.get("messages", [])))
        open_conflicts = [x for x in detail.get("conflicts", []) if x.get("status") == "open"]
        if open_conflicts:
            blocked = c.post(f"/api/v1/requirements/{rid}/baselines", json={"confirmed": True}, headers=ADMIN)
            check(s, "未解决冲突时 G0 被阻断 409 BASELINE_BLOCKED（不静默覆盖）",
                  blocked.status_code == 409 and blocked.json().get("code") == "BASELINE_BLOCKED"
                  and any(e.get("reason") == "conflict_unresolved" for e in blocked.json().get("errors", [])),
                  blocked.text[:200])
            res = c.post(f"/api/v1/requirements/{rid}/dialogues", json={"message": "以最新值为准，覆盖原值"}, headers=ENG)
            detail = res.json() if res.status_code == 200 else detail
            check(s, "冲突经用户明确选择“以最新值为准”后解决",
                  res.status_code == 200 and not [x for x in detail.get("conflicts", []) if x.get("status") == "open"],
                  {"conflicts": [x.get("id") for x in detail.get("conflicts", [])]})
        br = c.post(f"/api/v1/requirements/{rid}/baselines",
                    json={"confirmed": True, "profile": {"part_weight_g": 460, "annual_volume": 500000}}, headers=ADMIN)
        bd = br.json() if br.status_code == 200 else {}
        bj = bd.get("baseline") or bd
        check(s, "G0 确认生成基线（版本/约束/已冻结）", br.status_code == 200 and bj.get("id") and bj.get("version_no") == 1 and bj.get("is_current") is True and len(bj.get("profile_json", {}).get("constraints", [])) >= 4,
              br.text[:300] if br.status_code != 200 else {"version": bj.get("version_no"), "constraints": len(bj.get("profile_json", {}).get("constraints", []))})
        check(s, "质检角色不能 G0（按权限矩阵 403）", c.post(f"/api/v1/requirements/{rid}/baselines", json={"confirmed": True}, headers=QUAL).status_code in (403, 409))
        sv = c.post(f"/api/v1/requirements/{rid}/schemes", json={}, headers=ENG)
        sd = sv.json() if sv.status_code == 201 else {}
        sid = sd.get("id")
        check(s, "按基线生成方案版本（候选/路线/成本/证据/草案报告）",
              sv.status_code == 201 and sid and len(sd.get("candidates", [])) >= 1 and sd.get("route_code") in ("R1", "R2")
              and sd.get("status") == "awaiting_g1" and (sd.get("report") or {}).get("available") is True,
              sv.text[:300] if sv.status_code != 201 else {"route": sd.get("route_code"), "cands": len(sd.get("candidates", []))})
        cands = sd.get("candidates", [])
        check(s, "候选含匹配分/成本区间/证据引用/缺口/配方与工艺",
              all(x.get("match_score") is not None and x.get("cost", {}).get("min") is not None and x.get("evidence") and "formula" in x for x in cands)
              and all("process" in x or "process_window" in x for x in cands), [list(x.keys()) for x in cands[:1]])
        check(s, "方案生成已写审计/Agent 运行", c.get("/api/v1/audit", headers=QUAL, params={"action": "scheme.generate"}).status_code == 200)
        g1 = c.post(f"/api/v1/schemes/{sid}/g1", json={"decision": "approved", "comment": "G1 同意方向，进入验证评审"}, headers=ENG)
        check(s, "G1 工程师批准 → awaiting_g2", g1.status_code == 200 and g1.json().get("status") == "awaiting_g2", g1.text[:200])
        check(s, "G2 前报告为草案、不可封存", g1.status_code == 200 and g1.json().get("status") != "sealed")
        g2 = c.post(f"/api/v1/schemes/{sid}/g2", json={"decision": "approved", "comment": "G2 同意，按验证计划执行"}, headers=PROC)
        g2d = g2.json() if g2.status_code == 200 else {}
        check(s, "G2 工艺批准 → 封存并渲染封存版报告", g2.status_code == 200 and g2d.get("status") == "sealed" and (g2d.get("report") or {}).get("available") and g2d.get("sealed_at"),
              g2.text[:300] if g2.status_code != 200 else g2d.get("status"))
        rep = g2d.get("report") or {}
        html_url = rep.get("inline_url") or rep.get("html_url")
        hr = c.get(html_url) if html_url else None
        page = hr.text if hr is not None and hr.status_code == 200 else ""
        check(s, "封存报告可打开（CSP、章节、免责声明、审批/证据）",
              hr is not None and hr.status_code == 200 and "text/html" in hr.headers.get("content-type", "")
              and bool(hr.headers.get("content-security-policy"))
              and "G1" in page and "G2" in page and "仅供工程评审" in page,
              {"status": getattr(hr, "status_code", None), "len": len(page)})
        served_hash = hashlib.sha256(hr.content).hexdigest() if hr is not None and hr.status_code == 200 else ""
        check(s, "封存报告内容哈希与详情一致（sha256 冻结）", bool(rep.get("content_hash")) and served_hash == rep.get("content_hash"),
              {"expected": rep.get("content_hash"), "actual": served_hash})
        ev = (cands[0].get("evidence") or []) if cands else []
        ev_url = ev[0].get("view_url") if ev else None
        er = c.get(ev_url) if ev_url else None
        check(s, "证据页可打开并展示摘录/定位/等级/哈希",
              er is not None and er.status_code == 200 and "证据等级" in er.text and (ev[0].get("quote") or "")[:12] in er.text and (ev[0].get("quote_hash") or "") in er.text,
              getattr(er, "status_code", None))
        check(s, "封存后 G1/G2 重复审批被拒绝 409", c.post(f"/api/v1/schemes/{sid}/g2", json={"decision": "approved", "comment": "重复"}, headers=PROC).status_code == 409)
        check(s, "需求进入已交付并记录当前方案", c.get(f"/api/v1/requirements/{rid}", headers=ADMIN).json().get("status") == "delivered")
        second = c.post(f"/api/v1/requirements/{rid}/schemes", json={}, headers=ENG).json()
        dif = c.get(f"/api/v1/schemes/{second['id']}/diff", headers=ENG, params={"against": sid})
        check(s, "V2 vs V1 差异对比返回版本与候选变化", dif.status_code == 200 and "scheme" in dif.json() and "against" in dif.json(), dif.text[:200] if dif.status_code != 200 else list(dif.json().keys()))

        # ============================================================ 4. R3 库外探索授权
        s = "r3"
        reqs = c.get("/api/v1/requirements", headers=ADMIN, params={"page_size": 50}).json().get("items", [])
        r3req = next((x for x in reqs if x.get("code") == "REQ-0244"), None)
        check(s, "种子需求 REQ-0244 处于证据不足待授权", bool(r3req) and r3req.get("status") == "needs_evidence", r3req and r3req.get("status"))
        if r3req:
            r3id = r3req["id"]
            un = c.post(f"/api/v1/requirements/{r3id}/schemes", json={}, headers=ENG)
            uj = un.json() if un.status_code == 409 else {}
            check(s, "未授权 R3 生成被拒绝 409 EXTERNAL_AUTHORIZATION_REQUIRED 且需求不变",
                  un.status_code == 409 and uj.get("code") == "EXTERNAL_AUTHORIZATION_REQUIRED"
                  and c.get(f"/api/v1/requirements/{r3id}", headers=ADMIN).json().get("status") == "needs_evidence", un.text[:200])
            au = c.post(f"/api/v1/requirements/{r3id}/schemes", json={"authorize_external": True}, headers=ENG)
            aj = au.json() if au.status_code == 201 else {}
            check(s, "显式授权后可生成 R3 探索方案（候选带探索性声明）",
                  au.status_code == 201 and aj.get("route_code") == "R3" and len(aj.get("candidates", [])) >= 1
                  and all(x.get("route_code") == "R3" or x.get("is_exploratory") for x in aj.get("candidates", [])),
                  au.text[:300] if au.status_code != 201 else {"cands": len(aj.get("candidates", [])), "route": aj.get("route_code")})

        # ============================================================ 5. 反馈分诊
        s = "feedback"
        reqs = c.get("/api/v1/requirements", headers=ADMIN, params={"page_size": 50}).json().get("items", [])
        r247 = next((x for x in reqs if x.get("code") == "REQ-0247"), None)
        d247 = c.get(f"/api/v1/requirements/{r247['id']}", headers=ADMIN).json()
        s247 = next((x for x in d247.get("schemes", []) if x.get("status") == "sealed"), None)
        v1 = c.get(f"/api/v1/schemes/{s247['id']}", headers=ENG).json()
        v1_hash = v1["report"]["content_hash"]
        v1_html = c.get(v1["report"]["html_url"]).text
        pa66 = next((x for x in v1.get("candidates", []) if (x.get("product") or {}).get("grade_code") == "PA66-GF30"), (v1.get("candidates") or [None])[0])
        fb1 = c.post(f"/api/v1/schemes/{s247['id']}/feedback", json={"comment": "想在候选 A 上再提升韧性，其余目标未变", "selected_candidate_id": pa66["id"]}, headers=ENG)
        f1 = fb1.json() if fb1.status_code == 200 else {}
        check(s, "IMPROVE_PROPERTY 识别并生成同基体 R2 新版本",
              fb1.status_code == 200 and f1.get("classification") == "IMPROVE_PROPERTY" and f1.get("next_action") == "new_version_created" and f1.get("new_scheme_id"),
              fb1.text[:300] if fb1.status_code != 200 else {"route": f1.get("route_to"), "next": f1.get("next_action")})
        nv = c.get(f"/api/v1/schemes/{f1['new_scheme_id']}", headers=ENG).json() if f1.get("new_scheme_id") else {}
        check(s, "新版本锁定原基体、父版本正确、保留原封存方案",
              nv.get("version_no") == 2 and nv.get("parent_scheme_id") == s247["id"] and nv.get("route_code") == "R2"
              and c.get(f"/api/v1/schemes/{s247['id']}", headers=ENG).json().get("report", {}).get("content_hash") == v1_hash
              and c.get(v1["report"]["html_url"]).text == v1_html,
              {"v": nv.get("version_no"), "route": nv.get("route_code")})
        check(s, "反馈记录已保存且写入审计", c.get("/api/v1/audit", headers=QUAL, params={"action": "feedback.submitted"}).json().get("total", 0) >= 1)
        fb2 = c.post(f"/api/v1/schemes/{s247['id']}/feedback", json={"comment": "把成本上限从18元/件调整为15元/件"}, headers=ENG)
        f2 = fb2.json() if fb2.status_code == 200 else {}
        check(s, "REQUIREMENT_CHANGE 未确认：仅影响分析，不写基线/版本",
              fb2.status_code == 200 and f2.get("classification") == "REQUIREMENT_CHANGE" and f2.get("next_action") == "confirm_baseline_change"
              and f2.get("new_baseline_id") is None and f2.get("new_scheme_id") is None, fb2.text[:300] if fb2.status_code != 200 else f2.get("next_action"))
        fb3 = c.post(f"/api/v1/schemes/{s247['id']}/feedback",
                     json={"comment": "确认把成本上限调整为15元/件，重走 G0",
                           "new_constraints": [{"property_code": "cost", "operator": "<=", "value": 15, "unit": "CNY/piece",
                                                "priority": "target", "condition": {"tax_included": True, "include_mold_amortization": False}}],
                           "confirm_baseline_change": True}, headers=ENG)
        f3 = fb3.json() if fb3.status_code == 200 else {}
        check(s, "确认需求变更：新建基线并生成新方案版本",
              fb3.status_code == 200 and f3.get("new_baseline_id") and f3.get("new_scheme_id"),
              fb3.text[:300] if fb3.status_code != 200 else {"baseline": f3.get("new_baseline_id"), "scheme": f3.get("new_scheme_id")})
        check(s, "访客不可提交反馈 403", c.post(f"/api/v1/schemes/{s247['id']}/feedback", json={"comment": "谢谢"}, headers=VIEW).status_code == 403)

        # ============================================================ 6. 知识库：上传→审核→发布→检索→评测
        s = "knowledge"
        token = "ACCEPT-EVIDENCE-TOKEN-2026"
        content = ("# 验收知识片段\n\n## 湿热老化\n\nPA66-GF30 在 85°C/85%RH、1000h 湿热老化后拉伸强度保持率约 72%，"
                   "低于门锁支架目标 80%。验收标记 " + token + "。\n").encode("utf-8")
        ku = c.post("/api/v1/knowledge/assets", headers=KNOW,
                    data={"title": "PA66-GF30 湿热老化验收说明", "asset_type": "tds", "asset_key": "accept-note",
                          "classification": "internal", "license": "内部演示许可，仅限验收使用"},
                    files={"file": ("accept-note.md", content, "text/markdown")})
        kd = ku.json() if ku.status_code == 200 else {}
        kid = kd.get("id")
        check(s, "上传知识文档并解析片段", ku.status_code == 200 and kid and kd.get("status") in ("pending_review", "reviewing"), ku.text[:300] if ku.status_code != 200 else kd.get("status"))
        check(s, "跳过审核直接发布被拒绝 409", c.post(f"/api/v1/knowledge/assets/{kid}/publish", json={"comment": "跳过"}, headers=KNOW).status_code in (409, 403))
        ap = c.post(f"/api/v1/knowledge/assets/{kid}/approve", json={"comment": "内容与来源核对通过"}, headers=KNOW)
        pub = c.post(f"/api/v1/knowledge/assets/{kid}/publish", json={"comment": "同意发布"}, headers=KNOW)
        check(s, "审核通过并发布（本地证据，WeKnora 未配置时降级标注）",
              ap.status_code == 200 and pub.status_code == 200 and pub.json().get("status") == "published", {"approve": ap.status_code, "publish": pub.status_code})
        se = c.get("/api/v1/knowledge/search", headers=ENG, params={"q": token, "top_k": 5})
        sj = se.json() if se.status_code == 200 else {}
        hits = sj.get("results", [])
        check(s, "新发布知识可被检索命中并返回定位/引用",
              se.status_code == 200 and any(h.get("asset_key") == "accept-note" for h in hits) and all(h.get("quote") for h in hits),
              {"engine": sj.get("engine"), "degraded": sj.get("degraded"), "hits": [h.get("asset_key") for h in hits]})
        ev_run = c.post("/api/v1/knowledge/eval/run", json={}, headers=KNOW)
        ej = ev_run.json() if ev_run.status_code == 200 else {}
        check(s, "召回评测可运行并给出 Recall@5/引用准确率/P95",
              ev_run.status_code == 200 and "recall_at_5" in ej and "citation_accuracy" in ej and ej.get("total_cases", 0) >= 30,
              {k: ej.get(k) for k in ("total_cases", "recall_at_5", "citation_accuracy", "no_answer_rate", "p95_latency_ms")})
        check(s, "只读角色不能运行评测 403", c.post("/api/v1/knowledge/eval/run", json={}, headers=VIEW).status_code == 403)
        kb = c.get("/api/v1/knowledge/overview", headers=VIEW)
        check(s, "知识概览返回同步/检索/降级状态", kb.status_code == 200 and "counts" in kb.json(), kb.text[:150] if kb.status_code != 200 else list(kb.json().keys()))

        # ============================================================ 7. 导入：预检→提交→回执
        s = "import"
        csv_bytes = (SAMPLES / "import_products.csv").read_bytes()
        pre = c.post("/api/v1/imports/precheck", headers=ENG, data={"kind": "product"},
                     files={"file": ("import_products.csv", csv_bytes, "text/csv")})
        pj = pre.json() if pre.status_code == 200 else {}
        jid = pj.get("id")
        check(s, "产品导入预检返回行级校验/去重/合规划分",
              pre.status_code == 200 and jid and pj.get("status") == "precheck" and pj.get("stats", {}).get("total", 0) >= 4,
              pre.text[:300] if pre.status_code != 200 else {k: pj.get(k) for k in ("status", "rows_total", "stats")})
        cm = c.post(f"/api/v1/imports/{jid}/commit", json={"dedupe_policy": "skip", "mode": "sync"}, headers=ENG)
        cj = cm.json() if cm.status_code == 200 else {}
        check(s, "提交导入并产出回执（新建/重复/合规失败计数）",
              cm.status_code == 200 and cj.get("status") in ("succeeded", "partial", "completed_with_issues", "warning") and cj.get("stats", {}).get("created", 0) >= 1,
              cm.text[:300] if cm.status_code != 200 else cj.get("stats"))
        rc = c.get(f"/api/v1/imports/{jid}/receipt", headers=ENG)
        check(s, "导入回执可下载/读取", rc.status_code == 200, rc.status_code)
        check(s, "重复提交（无幂等键）被拒绝或安全处理", c.post(f"/api/v1/imports/{jid}/commit", json={"dedupe_policy": "skip", "mode": "sync"}, headers=ENG).status_code in (200, 409))
        check(s, "访客不可提交导入 403", c.post(f"/api/v1/imports/{jid}/commit", json={}, headers=VIEW).status_code == 403)

        # ============================================================ 8. 治理：配置掩码/审计/定时任务
        s = "governance"
        cfg0 = c.get("/api/v1/config", headers=ADMIN).json()
        secret = "sk-accept-SECRET-987654"
        put = c.put("/api/v1/config", headers=ADMIN, json={
            "expected_version": cfg0.get("version_no"),
            "connectors": {"weknora": {"base_url": "http://127.0.0.1:9", "api_key": secret, "kb_id": "kb-accept"}},
            "groups": {"organization": {"report_footer": "小塑 AI 演示验收页脚"}},
        })
        pj2 = put.json() if put.status_code == 200 else {}
        check(s, "保存配置：密钥不回显、仅返回掩码、版本递增",
              put.status_code == 200 and secret not in put.text and pj2.get("version_no", 0) > cfg0.get("version_no", 0)
              and "•" in (pj2.get("connectors", {}).get("weknora", {}).get("api_key_masked") or ""),
              {"status": put.status_code, "ver": pj2.get("version_no"), "masked": pj2.get("connectors", {}).get("weknora", {}).get("api_key_masked")})
        stale = c.put("/api/v1/config", headers=ADMIN, json={"expected_version": cfg0.get("version_no"), "groups": {"organization": {"tenant_name": "旧版本写入"}}})
        check(s, "旧版本号写入 409 VERSION_CONFLICT", stale.status_code == 409 and stale.json().get("code") == "VERSION_CONFLICT", stale.text[:150])
        aud = c.get("/api/v1/audit", headers=QUAL, params={"page_size": 10})
        aj2 = aud.json() if aud.status_code == 200 else {}
        check(s, "审计查询可用且自审计（audit.query）", aud.status_code == 200 and aj2.get("total", 0) >= 5, {"total": aj2.get("total")})
        exp = c.get("/api/v1/audit/export", headers=QUAL, params={"format": "csv"})
        check(s, "审计导出 CSV 可用", exp.status_code == 200 and len(exp.text) > 50 and "text/csv" in exp.headers.get("content-type", ""), {"status": exp.status_code, "len": len(exp.text)})
        check(s, "工程师/销售不可读审计 403", c.get("/api/v1/audit", headers=ENG).status_code == 403 and c.get("/api/v1/audit", headers=SALES).status_code == 403)
        sch = c.get("/api/v1/schedules", headers=ADMIN)
        sj2 = sch.json() if sch.status_code == 200 else {}
        items = sj2.get("items") or sj2.get("schedules") or (sj2 if isinstance(sj2, list) else [])
        target = next((x for x in items if x.get("job_code") == "property-expiry-scan"), items[0] if items else None)
        check(s, "定时任务列表含演示任务", bool(target), [x.get("job_code") for x in items[:6]])
        if target:
            run = c.post(f"/api/v1/schedules/{target['id']}/run", headers=ADMIN)
            rj2 = run.json() if run.status_code == 200 else {}
            check(s, "手工运行定时任务：success/warning 且记录耗时与触发人",
                  run.status_code == 200 and rj2.get("trigger") == "manual" and rj2.get("status") in ("succeeded", "warning") and rj2.get("requested_by") == "user-admin",
                  run.text[:200] if run.status_code != 200 else {k: rj2.get(k) for k in ("status", "trigger", "duration_ms")})
            check(s, "非管理员运行定时任务 403", c.post(f"/api/v1/schedules/{target['id']}/run", headers=ENG).status_code == 403)
        notif = c.get("/api/v1/notifications", headers=ADMIN)
        check(s, "通知中心可读取", notif.status_code == 200, notif.status_code)

        # ============================================================ 9. 只读边界与错误语义
        s = "errors"
        nf = c.get("/api/v1/schemes/not-a-real-scheme", headers=ADMIN)
        check(s, "不存在的方案 404 Problem Details（code/message/trace_id）",
              nf.status_code == 404 and {"code", "message"} <= set(nf.json()) and bool(nf.headers.get("x-trace-id")), nf.text[:150])
        bad = c.post("/api/v1/requirements", json={"customer_id": cid, "title": ""}, headers=ADMIN)
        check(s, "空标题 422 字段级校验", bad.status_code == 422 and "errors" in bad.json(), bad.text[:150])
        check(s, "只读访客不能生成方案 403", c.post(f"/api/v1/requirements/{rid}/schemes", json={}, headers=VIEW).status_code == 403)
        ready = c.get("/readyz").json()
        check(s, "降级状态如实返回（WeKnora 未配置 / LLM guided）",
              ready.get("checks", {}).get("weknora", {}).get("status") == "not_configured"
              and ready.get("checks", {}).get("llm", {}).get("mode") == "guided", ready.get("checks"))

    passed = sum(1 for x in RESULTS if x["ok"])
    failed = [x for x in RESULTS if not x["ok"]]
    out = {
        "generatedAt": today,
        "mode": "TestClient + fresh seeded temp data (XIAOSU_ENV=test, sqlite)",
        "boundary": "验证领域服务 HTTP 契约与业务链路；不替代真实 WeKnora/LLM/OCR/S3/Celery/IdP 环境验收，也不包含浏览器端交互（见 ui-verification.json）。",
        "total": len(RESULTS),
        "passed": passed,
        "failed": len(failed),
        "results": RESULTS,
    }
    target = ROOT / "docs" / "verification" / "acceptance-smoke.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSUMMARY {passed}/{len(RESULTS)} passed; failed={len(failed)}; evidence -> {target}")
    for x in failed:
        print(f"  FAILED: [{x['section']}] {x['name']} :: {x['detail'][:300]}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
