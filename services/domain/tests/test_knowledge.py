"""知识资产：上传解析/切片、审核发布、职责分离、版本/回滚/退役、ACL、评测与 WeKnora 降级。"""
from __future__ import annotations

import hashlib
import io
import json
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.config import reset_settings_cache
from app.constants import DEMO_USER_IDS
from app.models import AuditEvent, KnowledgeAsset, KnowledgeChunk, KnowledgeEvalCase, KnowledgeEvalRun
from app.storage import get_storage

pytestmark = pytest.mark.usefixtures("client")


def H(role: str = "knowledge_admin") -> dict[str, str]:
    return {"X-Xiaosu-User": DEMO_USER_IDS[role]}


@pytest.fixture(autouse=True)
def _reset_settings_after():
    """weknora 相关用例会改环境变量并清缓存；结束后恢复，避免污染其他用例。"""
    yield
    reset_settings_cache()


def upload(
    client,
    headers,
    *,
    content: bytes | str | None = None,
    filename: str = "pa66-note.md",
    title: str = "PA66-GF30 湿热老化说明",
    asset_type: str = "tds",
    asset_key: str | None = None,
    classification: str = "internal",
    license: str = "内部演示许可，仅限验收使用",
    **fields,
):
    if content is None:
        content = (
            "# PA66-GF30 湿热老化说明\n\n## 湿热老化\n\n"
            "PA66-GF30 在 85°C/85%RH、1000h 湿热老化后拉伸强度保持率为 72%，低于门锁支架期望的 80%。\n"
        ).encode("utf-8")
    if isinstance(content, str):
        content = content.encode("utf-8")
    data: dict[str, str] = {
        "title": title,
        "asset_type": asset_type,
        "classification": classification,
        "license": license,
    }
    if asset_key is not None:
        data["asset_key"] = asset_key
    for key, value in fields.items():
        if value is None:
            continue
        data[key] = value if isinstance(value, str) else str(value)
    return client.post(
        "/api/v1/knowledge/assets", headers=headers, data=data, files={"file": (filename, content, "application/octet-stream")}
    )


def approve(client, headers, asset_id, comment="内容与来源核对通过"):
    return client.post(f"/api/v1/knowledge/assets/{asset_id}/approve", headers=headers, json={"comment": comment})


def publish(client, headers, asset_id, comment="同意发布"):
    return client.post(f"/api/v1/knowledge/assets/{asset_id}/publish", headers=headers, json={"comment": comment})


def publish_flow(client, asset_id, *, uploader="knowledge_admin"):
    """非高风险资产：上传人自行审核并发布（internal + tds）。"""
    r = approve(client, H("knowledge_admin"), asset_id)
    assert r.status_code == 200, r.text
    r = publish(client, H("knowledge_admin"), asset_id)
    assert r.status_code == 200, r.text
    return r.json()


def get_detail(client, headers, asset_id):
    return client.get(f"/api/v1/knowledge/assets/{asset_id}", headers=headers)


def search(client, headers, q, **params):
    return client.get("/api/v1/knowledge/search", headers=headers, params={"q": q, **params})


def test_upload_parses_chunks_hash_and_audit(client, db, knowledge_headers):
    content = "# PA66 湿热老化说明\n\n## 湿热老化\n\nPA66-GF30 拉伸强度保持率 72%，1000h 后需复核。\n".encode("utf-8")
    r = upload(
        client, knowledge_headers, content=content, asset_key="pa66-note",
        tags='["演示资料","热老化"]', acl_roles='["knowledge_admin","quality"]',
        metadata_json='{"doc_version":"2.0","owner":"周老师"}',
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["status"] == "pending_review"
    assert data["asset_key"] == "pa66-note"
    assert data["version_no"] == 1
    assert data["asset_type"] == "tds"
    assert data["asset_type_label"] == "TDS/技术数据表"
    assert data["content_hash"] == hashlib.sha256(content).hexdigest()
    assert data["uploaded_by"] == "user-knowledge"
    assert data["uploaded_by_name"] == "周老师"
    assert data["license"].startswith("内部演示许可")
    assert data["sync_status"] == "local_only"
    assert data["tags"] == ["演示资料", "热老化"]
    assert data["acl_roles"] == ["knowledge_admin", "quality"]
    assert data["metadata"]["doc_version"] == "2.0" and data["metadata"]["owner"] == "周老师"
    assert data["metadata"]["parse"]["status"] == "parsed"
    assert data["metadata"]["parse"]["chunk_count"] == 2
    # 切片带定位、可回溯原件
    locators = [c["locator"] for c in data["chunks"]]
    assert locators == ["§1", "§2"], locators
    assert any("拉伸强度保持率 72%" in c["text"] for c in data["chunks"])
    assert all(c["content_hash"] for c in data["chunks"])
    assert data["chunk_count"] == len(data["chunks"]) == 2
    assert get_storage().read_bytes(data["object_uri"]) == content
    # 版本/审核信息
    assert len(data["versions"]) == 1
    assert data["versions"][0]["is_current"] is False
    assert data["versions"][0]["is_effective"] is False
    assert data["allowed_actions"]["approve"] is True
    assert data["allowed_actions"]["reject"] is True
    assert data["allowed_actions"]["publish"] is False
    assert data["can_publish"] is False
    # 审计
    db.expire_all()
    events = db.scalars(select(AuditEvent).where(AuditEvent.action == "knowledge.upload")).all()
    assert len(events) == 1
    assert events[0].object_id == data["id"]
    assert events[0].detail_json["content_hash"] == data["content_hash"]
    assert events[0].detail_json["chunks"] == 2
    assert "parse_ok" in events[0].detail_json and events[0].detail_json["parse_ok"] is True


def test_duplicate_file_prompts_existing_and_explicit_supersede_allowed(client, knowledge_headers):
    content = "## 重复检测\n\n相同内容哈希不得重复创建已发布内容 DUP-TOKEN。".encode("utf-8")
    first = upload(client, knowledge_headers, content=content, title="重复检测文档", asset_key="dup-doc")
    assert first.status_code == 200, first.text
    first_data = first.json()
    # 不同标题/键但内容哈希相同 → 提示已有资产
    dup = upload(client, knowledge_headers, content=content, title="另一个标题", asset_key="dup-other")
    assert dup.status_code == 409, dup.text
    body = dup.json()
    assert body["code"] == "DUPLICATE_FILE"
    existing = body["errors"][0]
    assert existing["existing_asset_id"] == first_data["id"]
    assert existing["existing_asset_key"] == "dup-doc"
    # 显式声明替代该资产 → 允许新版本
    second = upload(
        client, knowledge_headers, content=content, title="重复检测文档", asset_key="dup-doc",
        supersedes_asset_id=first_data["id"],
    )
    assert second.status_code == 200, second.text
    assert second.json()["version_no"] == 2
    assert second.json()["asset_key"] == "dup-doc"


def test_derived_asset_key_and_unsafe_file_rejection(client, knowledge_headers):
    r = upload(client, knowledge_headers, title="PA66 湿热老化说明", asset_key=None)
    assert r.status_code == 200, r.text
    assert r.json()["asset_key"] == "pa66-湿热老化说明"

    exe = upload(client, knowledge_headers, content=b"MZ\x90\x00fake", filename="payload.exe", title="坏文件")
    assert exe.status_code == 422
    assert exe.json()["code"] == "UNSAFE_FILE_TYPE"
    html = upload(client, knowledge_headers, content=b"<html><script>alert(1)</script></html>", filename="x.html", title="坏网页", asset_key="bad-html")
    assert html.status_code == 422
    assert html.json()["code"] == "UNSAFE_FILE_TYPE"
    macro = upload(client, knowledge_headers, content=b"PK\x03\x04", filename="report.xlsm", title="宏文档", asset_key="bad-macro")
    assert macro.status_code == 422
    assert macro.json()["code"] == "UNSAFE_FILE_TYPE"
    # 伪装扩展名的可执行内容
    disguised = upload(client, knowledge_headers, content=b"MZ\x90\x00fake", filename="not-really.pdf", title="伪装", asset_key="bad-disguise")
    assert disguised.status_code == 422
    assert disguised.json()["code"] == "UNSAFE_FILE_TYPE"
    listing = client.get("/api/v1/knowledge/assets", headers=knowledge_headers)
    assert listing.json()["total"] == 1


def test_publish_requires_approval_and_unconfigured_publish_is_local_only(client, db, knowledge_headers, viewer_headers):
    r = upload(client, knowledge_headers, asset_key="local-doc", content="## 本地证据\n\n本地证据模式检索标记 LOCAL-EVIDENCE-TOKEN。\n")
    assert r.status_code == 200, r.text
    asset_id = r.json()["id"]

    # 跳过审核直接发布 → 409，状态保持待审核
    early = publish(client, knowledge_headers, asset_id)
    assert early.status_code == 409
    assert early.json()["code"] == "REVIEW_REQUIRED"
    assert get_detail(client, knowledge_headers, asset_id).json()["status"] == "pending_review"

    approved = approve(client, knowledge_headers, asset_id)
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"
    assert approved.json()["reviewed_by_name"] == "周老师"
    assert approved.json()["allowed_actions"]["publish"] is True
    assert approved.json()["can_publish"] is True

    published = publish(client, knowledge_headers, asset_id, comment="本地发布")
    assert published.status_code == 200, published.text
    data = published.json()
    assert data["status"] == "published"
    assert data["published_by"] == "user-knowledge"
    assert data["published_at"] is not None
    assert data["indexed_at"] is not None
    assert data["sync_status"] == "local_only"
    assert data["sync_status_label"]
    assert data["is_retrievable"] is True
    assert data["allowed_actions"]["retire"] is True
    assert data["allowed_actions"]["rollback"] is False
    assert any(a["gate"] == "REVIEW" and a["decision"] == "approved" for a in data["approvals"])
    assert any(a["gate"] == "PUBLISH" and a["decision"] == "approved" for a in data["approvals"])
    db.expire_all()
    actions = {e.action for e in db.scalars(select(AuditEvent)).all()}
    assert {"knowledge.upload", "knowledge.approve", "knowledge.publish"} <= actions

    # 未配置 WeKnora：显式降级 + 本地已发布证据
    found = search(client, viewer_headers, "LOCAL-EVIDENCE-TOKEN")
    assert found.status_code == 200, found.text
    body = found.json()
    assert body["engine"] == "local"
    assert body["degraded"] is True
    assert "WeKnora 未配置" in body["reason"]
    assert body["results"] and body["results"][0]["asset_id"] == asset_id
    assert body["notice"] and "本地证据" in body["notice"]
    assert "未检索到" not in body["notice"]
    # 检索调试写审计，且不泄露未授权内容
    db.expire_all()
    search_events = db.scalars(select(AuditEvent).where(AuditEvent.action == "knowledge.search")).all()
    assert len(search_events) == 1
    assert search_events[0].object_type == "knowledge_search"
    assert search_events[0].detail_json["result_count"] == 1
    assert search_events[0].detail_json["degraded"] is True
    # 无结果 → 明确提示
    none = search(client, viewer_headers, "ZZZ-QQQ-0000")
    assert none.status_code == 200
    assert none.json()["results"] == []
    assert none.json()["notice"] == "未检索到已发布证据"

    # 退役：原因必填；退役后退出默认检索，历史仍可查（审核角色）
    bad_retire = client.post(f"/api/v1/knowledge/assets/{asset_id}/retire", headers=knowledge_headers, json={})
    assert bad_retire.status_code == 422
    retired = client.post(
        f"/api/v1/knowledge/assets/{asset_id}/retire", headers=knowledge_headers, json={"reason": "标准换版，停止使用"}
    )
    assert retired.status_code == 200, retired.text
    assert retired.json()["status"] == "retired"
    assert retired.json()["weknora_doc_id"] is None
    assert retired.json()["indexed_at"] is None
    assert retired.json()["allowed_actions"]["rollback"] is True
    after = search(client, viewer_headers, "LOCAL-EVIDENCE-TOKEN")
    assert after.json()["results"] == []
    assert after.json()["notice"] == "未检索到已发布证据"
    assert get_detail(client, viewer_headers, asset_id).status_code == 404
    history = get_detail(client, knowledge_headers, asset_id)
    assert history.status_code == 200
    assert history.json()["status"] == "retired"
    # 再次发布/退役被拒绝
    assert publish(client, knowledge_headers, asset_id).status_code == 409
    again = client.post(f"/api/v1/knowledge/assets/{asset_id}/retire", headers=knowledge_headers, json={"reason": "重复"})
    assert again.status_code == 409


def test_high_risk_self_review_blocked_and_two_person_publish(client, db, knowledge_headers, quality_headers):
    content = "## 受控配方\n\nPA66-GF30 无卤阻燃配方基线：PA66 56%，GF-30 30%，FR-P 10%。受控配方标记 FORMULA-SECRET。\n"
    r = upload(
        client, knowledge_headers, content=content, asset_key="formula-doc", title="PA66-GF30 受控配方说明",
        asset_type="formula_doc", classification="internal",
    )
    assert r.status_code == 200, r.text
    asset_id = r.json()["id"]
    assert r.json()["is_high_risk"] is True

    # 上传人自审 → 403 SELF_REVIEW_FORBIDDEN + 审计
    self_approve = approve(client, knowledge_headers, asset_id)
    assert self_approve.status_code == 403, self_approve.text
    assert self_approve.json()["code"] == "SELF_REVIEW_FORBIDDEN"
    detail = get_detail(client, quality_headers, asset_id).json()
    assert detail["status"] == "pending_review"
    assert detail["allowed_actions"]["approve"] is True  # quality 是另一人
    db.expire_all()
    denied = db.scalars(select(AuditEvent).where(AuditEvent.action == "knowledge.approve_denied")).all()
    assert len(denied) == 1 and denied[0].result == "denied"

    # 第二名不同人员复核 → 通过
    ok = approve(client, quality_headers, asset_id, comment="第二名复核人：配方比例与来源核对")
    assert ok.status_code == 200, ok.text
    approved = ok.json()
    assert approved["status"] == "approved"
    assert approved["reviewed_by"] == "user-quality"
    assert approved["reviewed_by"] != approved["uploaded_by"]
    # 发布人（上传人 knowledge_admin）可发布，但需复核人不同
    pub = publish(client, knowledge_headers, asset_id)
    assert pub.status_code == 200, pub.text
    assert pub.json()["status"] == "published"
    assert pub.json()["allowed_actions"]["rollback"] is False


def test_missing_license_blocks_publish(client, knowledge_headers, quality_headers):
    r = upload(client, knowledge_headers, content="## 许可缺失\n\nLICENSE-BLOCK-TOKEN 内容。\n", asset_key="no-license", license="")
    assert r.status_code == 200, r.text
    asset_id = r.json()["id"]
    assert approve(client, quality_headers, asset_id).status_code == 200
    detail = get_detail(client, knowledge_headers, asset_id).json()
    assert detail["status"] == "approved"
    assert detail["allowed_actions"]["publish"] is False
    assert detail["can_publish"] is False
    assert any(b["field"] == "license" for b in detail["publish_blockers"])
    blocked = publish(client, knowledge_headers, asset_id)
    assert blocked.status_code == 409, blocked.text
    body = blocked.json()
    assert body["code"] == "METADATA_INCOMPLETE"
    assert any(e["field"] == "license" for e in body["errors"])
    still = get_detail(client, knowledge_headers, asset_id).json()
    assert still["status"] == "approved"


def test_patent_legal_status_and_source_required_and_patent_list_alias(client, knowledge_headers, quality_headers, viewer_headers):
    content = "## 专利实施例\n\n无卤阻燃 PA66-GF30 专利实施例：1.5 mm 厚度达 UL 94 V-0。PATENT-TOKEN。\n"
    # 未登记法律状态观察日与来源的专利 → 可保存为待审候选，但不能发布
    r = upload(
        client, knowledge_headers, content=content, asset_key="patent-1", title="无卤阻燃专利（演示）",
        asset_type="patent", classification="internal", license="公开专利文献（演示）",
    )
    assert r.status_code == 200, r.text
    patent_id = r.json()["id"]
    assert r.json()["is_high_risk"] is True
    assert approve(client, quality_headers, patent_id).status_code == 200
    blocked = publish(client, knowledge_headers, patent_id)
    assert blocked.status_code == 409, blocked.text
    body = blocked.json()
    assert body["code"] == "METADATA_INCOMPLETE"
    fields = {e["field"] for e in body["errors"]}
    assert {"legal_status_observed_at", "source_url"} <= fields
    # 补充观察日与来源后（"complete" 后的重传场景）可发布
    r2 = upload(
        client, knowledge_headers, content=content, asset_key="patent-1", title="无卤阻燃专利（演示）",
        asset_type="patent", classification="internal", license="公开专利文献（演示）",
        supersedes_asset_id=patent_id, source_url="https://patents.example.org/CN-DEMO-0001",
        legal_status_observed_at="2026-12-01",
    )
    assert r2.status_code == 200, r2.text
    patent2 = r2.json()
    assert patent2["legal_status_observed_at"] is not None
    assert approve(client, quality_headers, patent2["id"]).status_code == 200
    published = publish(client, knowledge_headers, patent2["id"])
    assert published.status_code == 200, published.text
    assert published.json()["status"] == "published"
    # 旧版本（已审核未发布、supersedes 目标）不因新版本发布被误标 superseded；仅已发布旧版会被替代
    assert get_detail(client, knowledge_headers, patent_id).json()["status"] == "approved"
    # 专利/标准/文献列表别名（复用知识资产 ACL/发布过滤）
    alias = client.get("/api/v1/patents-standard-literature", headers=viewer_headers)
    assert alias.status_code == 200, alias.text
    data = alias.json()
    assert data["total"] == 1 and data["items"][0]["id"] == patent2["id"]
    assert data["items"][0]["asset_type"] == "patent"
    assert {i["asset_key"] for i in data["items"]} == {"patent-1"}


def test_reject_requires_comment_and_rejected_cannot_publish(client, db, knowledge_headers, quality_headers):
    r = upload(client, knowledge_headers, content="## 驳回测试\n\nREJECT-TOKEN 内容。\n", asset_key="reject-doc")
    asset_id = r.json()["id"]
    no_comment = client.post(f"/api/v1/knowledge/assets/{asset_id}/reject", headers=quality_headers, json={})
    assert no_comment.status_code == 422
    empty_comment = client.post(f"/api/v1/knowledge/assets/{asset_id}/reject", headers=quality_headers, json={"comment": "   "})
    assert empty_comment.status_code == 422
    rejected = client.post(
        f"/api/v1/knowledge/assets/{asset_id}/reject", headers=quality_headers, json={"comment": "条件缺失，补充后重提"}
    )
    assert rejected.status_code == 200, rejected.text
    data = rejected.json()
    assert data["status"] == "rejected"
    assert data["review_comment"] == "条件缺失，补充后重提"
    assert data["allowed_actions"]["approve"] is False
    assert data["allowed_actions"]["publish"] is False
    assert approve(client, quality_headers, asset_id).status_code == 409
    assert publish(client, knowledge_headers, asset_id).status_code == 409
    db.expire_all()
    approvals = [a for a in db.scalars(select(AuditEvent).where(AuditEvent.action == "knowledge.reject")).all()]
    assert len(approvals) == 1


def test_version_supersede_and_rollback_creates_new_version(client, knowledge_headers, viewer_headers):
    v1_content = "## 干燥\n\n旧版指引：干燥温度 80°C，回火标记 ALPHA-V1。\n"
    v2_content = "## 干燥\n\n新版指引：干燥温度 85°C，回火标记 BETA-V2。\n"
    r1 = upload(client, knowledge_headers, content=v1_content, asset_key="process-guide", title="注塑工艺指引")
    assert r1.status_code == 200, r1.text
    v1_id = r1.json()["id"]
    assert publish_flow(client, v1_id)["status"] == "published"

    r2 = upload(client, knowledge_headers, content=v2_content, asset_key="process-guide", title="注塑工艺指引")
    assert r2.status_code == 200, r2.text
    v2 = r2.json()
    v2_id = v2["id"]
    assert v2["version_no"] == 2
    assert v2["supersedes_id"] is None  # 未显式 supersedes：同 asset_key 自动新版本
    assert publish_flow(client, v2_id)["status"] == "published"

    v1_detail = get_detail(client, knowledge_headers, v1_id).json()
    assert v1_detail["status"] == "superseded"
    assert v1_detail["superseded_by_id"] == v2_id
    assert v1_detail["current_version_no"] == 2
    assert [v["version_no"] for v in v1_detail["versions"]] == [2, 1]
    assert v1_detail["versions"][0]["is_current"] is True
    assert v1_detail["versions"][1]["status"] == "superseded"
    # 旧版本对普通角色不可见（仅审核角色可查历史）
    assert get_detail(client, viewer_headers, v1_id).status_code == 404
    # 默认检索只返回当前版本
    s_old = search(client, viewer_headers, "ALPHA-V1")
    assert s_old.json()["results"] == []
    s_new = search(client, viewer_headers, "BETA-V2")
    new_hits = s_new.json()["results"]
    assert new_hits and new_hits[0]["asset_id"] == v2_id
    assert new_hits[0]["version_no"] == 2

    # 回滚：以新版本恢复 v1 内容，不删除/覆盖 v2 或 v1
    bad = client.post(f"/api/v1/knowledge/assets/{v1_id}/rollback", headers=knowledge_headers, json={})
    assert bad.status_code == 422
    # 当前有效版本（v2）不能作为回滚目标
    assert client.post(
        f"/api/v1/knowledge/assets/{v2_id}/rollback", headers=knowledge_headers, json={"reason": "回滚当前版本"}
    ).status_code == 409
    rollback = client.post(
        f"/api/v1/knowledge/assets/{v1_id}/rollback", headers=knowledge_headers, json={"reason": "新版本工艺参数有误，回退到上一版"}
    )
    assert rollback.status_code == 200, rollback.text
    v3 = rollback.json()
    assert v3["version_no"] == 3
    assert v3["asset_key"] == "process-guide"
    assert v3["status"] == "published"
    assert v3["supersedes_id"] == v1_id
    assert v3["content_hash"] == v1_detail["content_hash"]
    assert "ALPHA-V1" in v3["content_preview"]
    assert any("ALPHA-V1" in c["text"] for c in v3["chunks"])
    assert [c["locator"] for c in v3["chunks"]] == [c["locator"] for c in v1_detail["chunks"]]
    assert any(a["gate"] == "ROLLBACK" for a in v3["approvals"])
    # v2 被 v3 替代，v1 保持 superseded 历史
    after_v2 = get_detail(client, knowledge_headers, v2_id).json()
    assert after_v2["status"] == "superseded"
    assert after_v2["superseded_by_id"] == v3["id"]
    after_v1 = get_detail(client, knowledge_headers, v1_id).json()
    assert after_v1["status"] == "superseded"
    all_versions = [v["version_no"] for v in v3["versions"]]
    assert all_versions == [3, 2, 1]
    # 回滚后的默认检索：v1 内容以 v3 版本出现，v2 内容不再命中
    s_alpha = search(client, viewer_headers, "ALPHA-V1").json()
    alpha_hits = s_alpha["results"]
    assert alpha_hits and alpha_hits[0]["asset_id"] == v3["id"]
    assert alpha_hits[0]["version_no"] == 3
    s_beta = search(client, viewer_headers, "BETA-V2").json()
    assert s_beta["results"] == []


def test_confidential_acl_hidden_from_low_privilege_users(client, knowledge_headers, admin_headers, quality_headers, engineer_headers, process_headers, viewer_headers, sales_headers):
    content = "## 机密配方\n\n受控配方数据 CONFIDENTIAL-LEAK-CHECK：PC 55%，ABS 23%，FR-P 14%。\n"
    r = upload(
        client, admin_headers, content=content, asset_key="secret-formula", title="机密配方数据",
        classification="confidential", license="内部受控许可", acl_roles="engineer,quality",
    )
    assert r.status_code == 200, r.text
    asset_id = r.json()["id"]
    # 高密级：上传人（admin）自审被拒，quality 复核，admin 发布
    assert approve(client, admin_headers, asset_id).status_code == 403
    assert approve(client, quality_headers, asset_id).status_code == 200
    assert publish(client, admin_headers, asset_id).status_code == 200

    # ACL 未授权角色：检索无命中、无泄露、列表/概览不可见
    for role, hdrs in (("viewer", viewer_headers), ("sales", sales_headers), ("process", process_headers)):
        found = search(client, hdrs, "CONFIDENTIAL-LEAK-CHECK")
        assert found.status_code == 200
        assert found.json()["results"] == [], role
        assert "机密配方数据" not in found.text
        assert "secret-formula" not in found.text
        listing = client.get("/api/v1/knowledge/assets", headers=hdrs).json()
        assert listing["total"] == 0, role
        assert "机密配方数据" not in json.dumps(listing, ensure_ascii=False)
        ov = client.get("/api/v1/knowledge/overview", headers=hdrs).json()
        assert ov["total"] == 0 and ov["counts"]["published"] == 0, role
        assert get_detail(client, hdrs, asset_id).status_code == 404, role

    # 授权角色：engineer/quality 可检索与查看
    for role, hdrs in (("engineer", engineer_headers), ("quality", quality_headers)):
        found = search(client, hdrs, "CONFIDENTIAL-LEAK-CHECK")
        assert found.status_code == 200
        results = found.json()["results"]
        assert results and results[0]["asset_id"] == asset_id, role
        assert results[0]["classification"] == "confidential"
        detail = get_detail(client, hdrs, asset_id)
        assert detail.status_code == 200
        assert detail.json()["classification"] == "confidential"
        ov = client.get("/api/v1/knowledge/overview", headers=hdrs).json()
        assert ov["counts"]["published"] == 1
    # 未授权角色不能通过筛选/计数泄露：admin 能看到
    assert client.get("/api/v1/knowledge/overview", headers=admin_headers).json()["counts"]["published"] == 1


def test_classification_matrix_without_explicit_acl(client, admin_headers, quality_headers, engineer_headers, process_headers, viewer_headers):
    """无显式 ACL 时：internal 全员可见；confidential 仅授权技术/质量/知识角色；restricted 仅质量/知识/管理员。"""
    assets = {}
    for key, classification, token in (
        ("matrix-internal", "internal", "MATRIX-INTERNAL"),
        ("matrix-confidential", "confidential", "MATRIX-CONFIDENTIAL"),
        ("matrix-restricted", "restricted", "MATRIX-RESTRICTED"),
    ):
        r = upload(
            client, admin_headers,
            content=f"## 分类矩阵\n\n{token} 分类测试内容，测试条件 23°C。\n",
            asset_key=key, title=f"分类矩阵 {key}", classification=classification,
        )
        assert r.status_code == 200, r.text
        asset_id = r.json()["id"]
        if classification in {"confidential", "restricted"}:
            # 高密级：上传人（admin）自审被拒，由 quality 复核
            assert approve(client, admin_headers, asset_id).status_code == 403
            assert approve(client, quality_headers, asset_id).status_code == 200
        else:
            assert approve(client, admin_headers, asset_id).status_code == 200
        assert publish(client, admin_headers, asset_id).status_code == 200
        assets[key] = asset_id

    def keys(hdrs, token="MATRIX-"):
        res = search(client, hdrs, token, top_k=10).json()["results"]
        return {r["asset_key"] for r in res}

    assert keys(viewer_headers) == {"matrix-internal"}
    assert keys(engineer_headers) == {"matrix-internal", "matrix-confidential"}
    assert keys(process_headers) == {"matrix-internal", "matrix-confidential"}
    assert keys(quality_headers) == {"matrix-internal", "matrix-confidential", "matrix-restricted"}
    # admin 检索：admin 可访问全部，但显式检查 restricted 存在
    admin_keys = keys(admin_headers)
    assert "matrix-restricted" in admin_keys
    # 敏感片段不得出现在未授权结果
    viewer_res = search(client, viewer_headers, "MATRIX-RESTRICTED").json()
    assert all(r["asset_key"] != "matrix-restricted" for r in viewer_res["results"])
    assert all(r["asset_key"] != "matrix-confidential" for r in viewer_res["results"])
    assert "RESTRICTED 分类测试内容" not in json.dumps(viewer_res["results"], ensure_ascii=False)


def test_eval_api_metrics_persistence_and_thresholds(client, db, knowledge_headers, viewer_headers):
    content = (
        "## 拉伸性能\n\nPA66-GF30 HF 的拉伸强度为 175 MPa，测试标准 ISO 527-2，条件 23°C/50%RH。\n"
    )
    r = upload(
        client, knowledge_headers, content=content, asset_key="eval-tds", title="PA66-GF30 拉伸性能",
    )
    assert r.status_code == 200, r.text
    asset_id = r.json()["id"]
    published = publish_flow(client, asset_id)
    locator = published["chunks"][0]["locator"]
    assert locator == "§1"

    cases = [
        ("case-hit", "PA66-GF30 HF 的拉伸强度是多少", "eval-tds", "§1", ["tds"]),
        ("case-miss", "不存在的材料牌号 QQQ-0000 的拉伸强度是多少", "missing-asset", "", ["tds"]),
        ("case-locator-miss", "PA66-GF30 HF 拉伸强度测试标准", "eval-tds", "§9", ["tds"]),
        ("case-no-answer", "ZZZ-UNKNOWN 无答案问题", "", "", ["no_answer"]),
    ]
    for case_id, question, expected, expected_locator, tags in cases:
        db.add(
            KnowledgeEvalCase(
                id=case_id, tenant_id="tenant_demo", question=question, expected_asset_key=expected,
                expected_locator=expected_locator, tags_json=tags, is_demo=True,
            )
        )
    db.commit()

    # 普通只读角色不能触发评测运行
    assert client.post("/api/v1/knowledge/eval/run", headers=viewer_headers, json={}).status_code == 403

    before = client.get("/api/v1/knowledge/eval", headers=viewer_headers)
    assert before.status_code == 200
    before_data = before.json()
    assert set(["cases", "runs", "latest", "thresholds"]) <= set(before_data)
    assert len(before_data["cases"]) == 4
    assert before_data["runs"] == [] and before_data["latest"] is None
    assert before_data["thresholds"] == {"recall_at_5": 0.85, "citation_accuracy": 0.95, "p95_latency_ms": 5000.0}
    assert before_data["case_count_warning"]

    run = client.post("/api/v1/knowledge/eval/run", headers=knowledge_headers, json={})
    assert run.status_code == 200, run.text
    result = run.json()
    assert result["total_cases"] == 4
    assert result["answerable_cases"] == 3
    assert result["no_answer_cases"] == 1
    assert result["recall_at_5"] == round(2 / 3, 4)
    assert result["citation_accuracy"] == round(1 / 3, 4)
    assert result["no_answer_rate"] == 1.0
    assert result["p95_latency_ms"] >= 0.0
    assert result["passed"]["recall_at_5"] is False
    assert result["passed"]["citation_accuracy"] is False
    assert result["overall_passed"] is False
    assert "case-miss" in result["missed_case_ids"]
    assert "case-locator-miss" in result["citation_missed_case_ids"]
    assert len(result["details"]) == 4
    assert len(result["blocking_issues"]) >= 2
    assert result["case_count_warning"]
    assert result["thresholds"]["recall_at_5"] == 0.85
    detail_hit = next(d for d in result["details"] if d["case_id"] == "case-hit")
    assert detail_hit["hit"] is True and detail_hit["citation_ok"] is True
    assert detail_hit["retrieved"][0]["asset_key"] == "eval-tds"
    detail_loc = next(d for d in result["details"] if d["case_id"] == "case-locator-miss")
    assert detail_loc["hit"] is True and detail_loc["citation_ok"] is False
    assert detail_loc["issue"] == "citation_miss"

    db.expire_all()
    runs = db.scalars(select(KnowledgeEvalRun)).all()
    assert len(runs) == 1
    stored = runs[0]
    assert stored.total_cases == 4
    assert float(stored.recall_at_5) == round(2 / 3, 4)
    assert float(stored.citation_accuracy) == round(1 / 3, 4)
    assert len(stored.details_json) == 4
    assert stored.params_json["thresholds"]["citation_accuracy"] == 0.95
    assert stored.params_json["missed_case_ids"] == ["case-miss"]
    # 召回未命中的用例同时计入引用失败（没有正确引用），与 citation_accuracy 分母一致
    assert set(stored.params_json["citation_missed_case_ids"]) == {"case-miss", "case-locator-miss"}
    assert stored.created_by == "user-knowledge"

    after = client.get("/api/v1/knowledge/eval", headers=knowledge_headers).json()
    assert len(after["runs"]) == 1
    assert after["latest"]["id"] == result["run_id"]
    assert after["latest"]["overall_passed"] is False
    assert after["case_count_warning"]

    ov = client.get("/api/v1/knowledge/overview", headers=knowledge_headers).json()
    summary = ov["eval_summary"]
    assert summary["latest_recall_at_5"] == round(2 / 3, 4)
    assert summary["citation_accuracy"] == round(1 / 3, 4)
    assert summary["total_cases"] == 4
    assert summary["ran_at"] is not None
    assert summary["overall_passed"] is False

    # 阈值可由 knowledge 分组配置覆盖（首次运行后配置更严格阈值）
    from app.models import SystemSetting

    db.add(SystemSetting(tenant_id="tenant_demo", group_name="knowledge", settings_json={"eval": {"recall_at_5": 0.5, "citation_accuracy": 0.2, "p95_latency_ms": 10000}}))
    db.commit()
    cfg = client.get("/api/v1/knowledge/eval", headers=knowledge_headers).json()
    assert cfg["thresholds"] == {"recall_at_5": 0.5, "citation_accuracy": 0.2, "p95_latency_ms": 10000.0}


def test_eval_with_empty_dataset_is_safe_and_never_marked_passed(client, knowledge_headers):
    before = client.get("/api/v1/knowledge/eval", headers=knowledge_headers)
    assert before.status_code == 200
    assert before.json()["cases"] == [] and before.json()["latest"] is None
    assert before.json()["case_count_warning"]
    run = client.post("/api/v1/knowledge/eval/run", headers=knowledge_headers, json={})
    assert run.status_code == 200, run.text
    result = run.json()
    assert result["total_cases"] == 0
    assert result["recall_at_5"] == 0.0 and result["citation_accuracy"] == 0.0
    assert result["overall_passed"] is False
    assert result["passed"]["recall_at_5"] is False
    assert result["details"] == []
    assert result["case_count_warning"]
    after = client.get("/api/v1/knowledge/eval", headers=knowledge_headers).json()
    assert len(after["runs"]) == 1 and after["latest"]["total_cases"] == 0
    assert after["latest"]["overall_passed"] is False
    ov = client.get("/api/v1/knowledge/overview", headers=knowledge_headers).json()
    assert ov["eval_summary"]["total_cases"] == 0
    assert ov["eval_summary"]["latest_recall_at_5"] == 0.0
    assert ov["eval_summary"]["ran_at"] is not None


def test_weknora_mock_sync_and_search(client, db, monkeypatch, knowledge_headers, viewer_headers):
    monkeypatch.setenv("WEKNORA_MOCK", "1")
    monkeypatch.setenv("WEKNORA_API_KEY", "super-secret-test-key-12345")
    monkeypatch.setenv("WEKNORA_BASE_URL", "https://weknora.internal.example/private-path")
    reset_settings_cache()

    r = upload(client, knowledge_headers, content="## Mock 同步\n\nMOCK-SYNC-TOKEN 在 Mock 模式下同步。\n", asset_key="mock-doc")
    assert r.status_code == 200, r.text
    asset_id = r.json()["id"]
    assert r.json()["sync_status"] == "pending"
    assert approve(client, knowledge_headers, asset_id).status_code == 200
    published = publish(client, knowledge_headers, asset_id)
    assert published.status_code == 200, published.text
    data = published.json()
    assert data["status"] == "published"
    assert data["sync_status"] == "synced"
    assert data["weknora_doc_id"] == "mock-doc-mock-doc-v1"
    assert data["weknora_kb_id"]
    assert data["indexed_at"] is not None
    assert data["allowed_actions"]["retry_sync"] is True

    ov = client.get("/api/v1/knowledge/overview", headers=knowledge_headers)
    assert ov.status_code == 200
    text = ov.text
    assert "super-secret-test-key-12345" not in text
    assert "private-path" not in text
    connection = ov.json()["weknora"]
    assert connection["configured"] is True
    assert connection["enabled"] is True
    assert connection["mode"] == "mock"
    assert connection["status"] == "mock"
    assert connection["kb_id"]
    assert connection["base_url_masked"] == "https://weknora.internal.example/***"
    assert "last_test_status" in connection and "last_test_message" in connection
    assert ov.json()["sync_counts"]["synced"] == 1
    assert ov.json()["demo_mode"] is True

    found = search(client, viewer_headers, "MOCK-SYNC-TOKEN")
    assert found.status_code == 200, found.text
    body = found.json()
    assert body["engine"] == "weknora+local"
    assert body["degraded"] is False
    assert body["mock"] is True
    assert body["results"] and body["results"][0]["asset_id"] == asset_id
    assert "未检索到" not in body["notice"]

    # 未配置模式之外的连接测试助手（只读）也不泄露密钥
    test = client.get("/api/v1/knowledge/weknora/test", headers=knowledge_headers)
    assert test.status_code == 200
    assert test.json()["ok"] is True
    assert test.json()["mock"] is True
    assert "super-secret-test-key-12345" not in test.text


def test_weknora_real_failure_blocks_publish_then_retry_sync_recovers(client, monkeypatch, knowledge_headers, viewer_headers):
    monkeypatch.setenv("WEKNORA_MOCK", "0")
    monkeypatch.setenv("WEKNORA_BASE_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("WEKNORA_API_KEY", "should-not-leak-key")
    monkeypatch.setenv("WEKNORA_TIMEOUT_S", "0.4")
    reset_settings_cache()

    r = upload(client, knowledge_headers, content="## 同步失败\n\nSYNC-FAIL-TOKEN 同步失败时不发布。\n", asset_key="sync-fail")
    assert r.status_code == 200, r.text
    asset_id = r.json()["id"]
    assert r.json()["sync_status"] == "pending"
    assert approve(client, knowledge_headers, asset_id).status_code == 200

    failed = publish(client, knowledge_headers, asset_id)
    assert failed.status_code == 503, failed.text
    problem = failed.json()
    assert problem["code"] == "WEKNORA_SYNC_FAILED"
    assert "should-not-leak-key" not in failed.text
    # 失败不得置为已发布：保持 approved，sync_status=failed，可重试
    detail = get_detail(client, knowledge_headers, asset_id).json()
    assert detail["status"] == "approved"
    assert detail["sync_status"] == "failed"
    assert detail["allowed_actions"]["publish"] is True
    assert detail["parse_warnings"] is not None
    assert detail["metadata"].get("sync_error")
    # 检索不可见
    assert search(client, viewer_headers, "SYNC-FAIL-TOKEN").json()["results"] == []

    # 重试同步仍失败：200 + ok=false（不抛 503、不发布）
    retry_failed = client.post(f"/api/v1/knowledge/assets/{asset_id}/retry-sync", headers=knowledge_headers)
    assert retry_failed.status_code == 200, retry_failed.text
    assert retry_failed.json()["configured"] is True
    assert retry_failed.json()["ok"] is False
    assert retry_failed.json()["sync_status"] == "failed"
    assert retry_failed.json()["status"] == "approved"

    # 切换到 Mock（模拟 WeKnora 恢复）→ retry-sync 成功，再发布
    monkeypatch.setenv("WEKNORA_MOCK", "1")
    reset_settings_cache()
    retry_ok = client.post(f"/api/v1/knowledge/assets/{asset_id}/retry-sync", headers=knowledge_headers)
    assert retry_ok.status_code == 200, retry_ok.text
    assert retry_ok.json()["ok"] is True
    assert retry_ok.json()["sync_status"] == "synced"
    assert retry_ok.json()["status"] == "approved"
    assert retry_ok.json()["weknora_doc_id"]
    final = publish(client, knowledge_headers, asset_id)
    assert final.status_code == 200, final.text
    assert final.json()["status"] == "published"
    assert final.json()["sync_status"] == "synced"
    assert search(client, viewer_headers, "SYNC-FAIL-TOKEN").json()["results"][0]["asset_id"] == asset_id


def test_parse_failure_is_not_publishable_and_reparse_flow(client, db, knowledge_headers, quality_headers):
    broken = upload(client, knowledge_headers, content=b"this is not a real pdf payload", filename="broken.pdf", title="损坏的 PDF", asset_key="broken-pdf")
    assert broken.status_code == 200, broken.text
    data = broken.json()
    assert data["status"] == "failed"
    assert data["chunks"] == []
    assert data["parse_error"]
    assert data["metadata"]["parse"]["status"] == "failed"
    assert data["sync_status"] == "local_only"
    assert data["allowed_actions"]["approve"] is False
    assert data["allowed_actions"]["reparse"] is True
    # 解析失败不得审核/发布
    assert approve(client, quality_headers, data["id"]).status_code == 409
    assert publish(client, knowledge_headers, data["id"]).status_code == 409
    # 重试解析仍失败 → 保持 failed 并记录错误（不伪造内容）
    reparsed = client.post(f"/api/v1/knowledge/assets/{data['id']}/reparse", headers=knowledge_headers)
    assert reparsed.status_code == 200, reparsed.text
    assert reparsed.json()["status"] == "failed"
    assert reparsed.json()["chunks"] == []
    assert reparsed.json()["parse_error"]

    # 图片未启用 OCR：不伪造文本，进入 failed
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (32, 32), "white").save(buf, format="PNG")
    image = upload(client, knowledge_headers, content=buf.getvalue(), filename="scan.png", title="扫描图片", asset_key="scan-image")
    assert image.status_code == 200, image.text
    image_data = image.json()
    assert image_data["status"] == "failed"
    assert image_data["chunks"] == []
    assert "OCR" in image_data["parse_error"] or "ocr" in image_data["parse_error"].lower()

    db.expire_all()
    parse_events = db.scalars(select(AuditEvent).where(AuditEvent.action == "knowledge.reparse")).all()
    assert len(parse_events) >= 1
    assert parse_events[0].result == "failed"
    # 概览 failed 计数（审核角色）
    ov = client.get("/api/v1/knowledge/overview", headers=knowledge_headers).json()
    assert ov["counts"]["failed"] == 2
    failed_tab = client.get("/api/v1/knowledge/assets", headers=knowledge_headers, params={"tab": "failed"}).json()
    assert failed_tab["total"] == 2
    assert failed_tab["counts"]["failed"] == 2


def test_parse_pdf_docx_xlsx_csv_txt(client, knowledge_headers):
    # PDF（PyMuPDF 生成）
    import fitz

    pdf = fitz.open()
    page = pdf.new_page()
    page.insert_text((72, 72), "PA66-GF30 heat aging retention 72 percent after 1000h at 85C.")
    pdf_bytes = pdf.tobytes()
    pdf.close()
    r = upload(client, knowledge_headers, content=pdf_bytes, filename="pa66.pdf", title="PA66 热老化 PDF", asset_key="parsed-pdf")
    assert r.status_code == 200, r.text
    pdf_data = r.json()
    assert pdf_data["status"] == "pending_review", pdf_data.get("parse_error")
    assert pdf_data["chunks"], "PDF 未生成片段"
    assert pdf_data["chunks"][0]["locator"].startswith("p1")
    assert "PA66-GF30" in pdf_data["content_preview"]

    # DOCX（python-docx 生成）
    from docx import Document

    document = Document()
    document.add_heading("PA66 热老化", level=2)
    document.add_paragraph("拉伸强度保持率 72%，测试条件 85°C/85%RH、1000h。")
    buf = io.BytesIO()
    document.save(buf)
    r = upload(client, knowledge_headers, content=buf.getvalue(), filename="pa66.docx", title="PA66 热老化 DOCX", asset_key="parsed-docx")
    assert r.status_code == 200, r.text
    docx_data = r.json()
    assert docx_data["status"] == "pending_review", docx_data.get("parse_error")
    assert docx_data["chunks"] and docx_data["chunks"][0]["locator"].startswith("§")
    assert any("72%" in c["text"] for c in docx_data["chunks"])

    # XLSX（openpyxl 生成）
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "物性表"
    ws.append(["属性", "数值", "单位", "方法标准"])
    ws.append(["拉伸强度", 175, "MPa", "ISO 527-2"])
    ws.append(["缺口冲击强度", 8.2, "kJ/m²", "ISO 179-1"])
    buf = io.BytesIO()
    wb.save(buf)
    r = upload(client, knowledge_headers, content=buf.getvalue(), filename="props.xlsx", title="物性表 XLSX", asset_key="parsed-xlsx")
    assert r.status_code == 200, r.text
    xlsx_data = r.json()
    assert xlsx_data["status"] == "pending_review", xlsx_data.get("parse_error")
    assert xlsx_data["chunks"]
    assert any(c["locator"].startswith("table-1:row-") for c in xlsx_data["chunks"])
    assert any("拉伸强度" in c["text"] for c in xlsx_data["chunks"])

    # CSV / TXT 直接解码
    r = upload(client, knowledge_headers, content="属性,数值\n拉伸强度,175\n".encode("utf-8"), filename="props.csv", title="物性 CSV", asset_key="parsed-csv")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "pending_review", r.json().get("parse_error")
    assert "拉伸强度" in r.json()["content_preview"]
    r = upload(client, knowledge_headers, content="PA66-GF30 热老化说明。\n\n第二段：1000h 后保持率 72%。".encode("gb18030"), filename="note.txt", title="GBK 文本", asset_key="parsed-txt")
    assert r.status_code == 200, r.text
    txt_data = r.json()
    assert txt_data["status"] == "pending_review", txt_data.get("parse_error")
    assert "保持率 72%" in txt_data["content_preview"]
    assert txt_data["chunks"][0]["locator"] == "§1"


def test_markdown_reparse_success_after_failure(client, knowledge_headers, db, monkeypatch):
    """解析失败（OCR 关闭）后启用 OCR 依赖不可用仍失败；用可解析文本验证 reparse 成功路径通过损坏原件替换不适用，
    这里验证 pending_review 的资产重解析后仍进入待审核并保留内容。"""
    r = upload(client, knowledge_headers, content="## 可重解析\n\nREPARSE-TOKEN 初始内容。\n", asset_key="reparse-ok")
    assert r.status_code == 200
    asset_id = r.json()["id"]
    # 待审核资产可重解析：重新生成片段并保持待审核（已发布/已审核不可重解析）
    again = client.post(f"/api/v1/knowledge/assets/{asset_id}/reparse", headers=knowledge_headers)
    assert again.status_code == 200, again.text
    data = again.json()
    assert data["status"] == "pending_review"
    assert any("REPARSE-TOKEN" in c["text"] for c in data["chunks"])
    assert data["chunks"][0]["locator"] == "§1"
    # 审核通过后禁止重解析
    assert approve(client, knowledge_headers, asset_id).status_code == 200
    blocked = client.post(f"/api/v1/knowledge/assets/{asset_id}/reparse", headers=knowledge_headers)
    assert blocked.status_code == 409
