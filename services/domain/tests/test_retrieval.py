"""本地已发布证据检索、访问控制前置过滤、WeKnora 合并/降级与适配器契约。"""
from __future__ import annotations

import hashlib
import json
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.config import reset_settings_cache
from app.constants import DEMO_USER_IDS
from app.models import AuditEvent, KnowledgeAsset
from app.services import weknora
from app.services.retrieval import tokenize_query
from app.services.weknora import WeKnoraConfig

pytestmark = pytest.mark.usefixtures("client")


def H(role: str = "knowledge_admin") -> dict[str, str]:
    return {"X-Xiaosu-User": DEMO_USER_IDS[role]}


@pytest.fixture(autouse=True)
def _reset_settings_after():
    yield
    reset_settings_cache()


def upload(
    client,
    headers,
    *,
    content: str | bytes,
    filename: str = "doc.md",
    title: str,
    asset_type: str = "tds",
    asset_key: str,
    license: str = "内部演示许可",
    classification: str = "internal",
    **fields,
):
    if isinstance(content, str):
        content = content.encode("utf-8")
    data = {
        "title": title, "asset_type": asset_type, "asset_key": asset_key,
        "classification": classification, "license": license,
    }
    for key, value in fields.items():
        if value is not None:
            data[key] = value if isinstance(value, str) else str(value)
    return client.post(
        "/api/v1/knowledge/assets", headers=headers, data=data, files={"file": (filename, content, "application/octet-stream")}
    )


def approve(client, headers, asset_id):
    return client.post(f"/api/v1/knowledge/assets/{asset_id}/approve", headers=headers, json={"comment": "核对通过"})


def publish(client, headers, asset_id):
    return client.post(f"/api/v1/knowledge/assets/{asset_id}/publish", headers=headers, json={"comment": "发布"})


def publish_flow(client, asset_id):
    r = approve(client, H("knowledge_admin"), asset_id)
    assert r.status_code == 200, r.text
    r = publish(client, H("knowledge_admin"), asset_id)
    assert r.status_code == 200, r.text
    return r.json()


def search(client, headers, q, **params):
    return client.get("/api/v1/knowledge/search", headers=headers, params={"q": q, **params})


def test_tokenize_query_terms_phrases_and_stopwords():
    terms, phrases = tokenize_query("PA66-GF30 HF 的 UL 94 V-0 拉伸强度是多少？")
    assert "pa66-gf30" in terms and "pa66" in terms and "gf30" in terms and "hf" in terms
    assert "ul" in terms and "94" in terms and "v-0" in terms
    # jieba 将“拉伸强度”切为“拉伸/强度”；两词均进入查询项
    assert "拉伸" in terms and "强度" in terms
    assert "多少" not in terms and "的" not in terms
    assert "ul 94 v-0" in phrases and "ul 94" in phrases
    assert "pa66-gf30 hf" in phrases
    # 单字/无意义查询不会因大词表产生大量噪声
    weights, _ = tokenize_query("的 是 什么")
    assert weights == {}


def test_local_search_ranking_fields_locator_and_top_k(client, engineer_headers):
    content = (
        "# PA66-GF30 技术数据表\n\n"
        "## 热老化性能\n\n"
        "PA66-GF30 在 85°C/85%RH、1000h 湿热老化后拉伸强度保持率 72%，测试标准 IEC 60216。\n\n"
        "## 阻燃性能\n\n"
        "UL 94 V-0，1.5 mm 厚度，无卤阻燃体系；无卤阻燃专利实施例仅作线索。\n"
    )
    r = upload(client, H("knowledge_admin"), content=content, title="PA66-GF30 技术数据表", asset_key="rank-tds")
    assert r.status_code == 200, r.text
    asset_id = r.json()["id"]
    published = publish_flow(client, asset_id)
    chunk_by_locator = {c["locator"]: c for c in published["chunks"]}
    assert set(["§1", "§2", "§3"]) <= set(chunk_by_locator)

    found = search(client, engineer_headers, "PA66-GF30 湿热老化后拉伸强度保持率")
    assert found.status_code == 200, found.text
    body = found.json()
    assert body["engine"] == "local" and body["degraded"] is True
    assert "WeKnora 未配置" in body["reason"]
    assert "本地证据" in body["notice"]
    assert body["took_ms"] >= 0
    results = body["results"]
    assert results
    first = results[0]
    # 片段包含资产标识、版本、原文定位、分数、引用与哈希
    assert first["asset_id"] == asset_id
    assert first["asset_key"] == "rank-tds" and first["title"] == "PA66-GF30 技术数据表"
    assert first["asset_type"] == "tds" and first["asset_type_label"] == "TDS/技术数据表"
    assert first["version_no"] == 1 and first["classification"] == "internal"
    assert first["chunk_no"] == chunk_by_locator["§2"]["chunk_no"]
    assert first["locator"] == "§2"
    assert first["quote"] == first["text"] == chunk_by_locator["§2"]["text"]
    assert first["quote_hash"] == chunk_by_locator["§2"]["content_hash"] == hashlib.sha256(first["quote"].encode("utf-8")).hexdigest()
    assert 0.0 < first["score"] <= 1.0
    assert first["score"] == 1.0  # 归一化后 Top1 为 1.0
    scores = [r["score"] for r in results]
    assert scores == sorted(scores, reverse=True)
    assert all(0.0 <= s <= 1.0 for s in scores)
    assert "热老化" in first["text"]

    # 精确短语/编号加权：UL 94 V-0 命中阻燃章节
    flame = search(client, engineer_headers, "UL 94 V-0 阻燃等级").json()["results"]
    assert flame and flame[0]["locator"] == "§3"
    assert "V-0" in flame[0]["text"]

    # top_k 生效
    one = search(client, engineer_headers, "PA66-GF30 热老化 阻燃", top_k=1).json()
    assert len(one["results"]) == 1 and one["top_k"] == 1
    two = search(client, engineer_headers, "PA66-GF30 热老化 阻燃", top_k=2).json()
    assert len(two["results"]) == 2
    # 未授权/无命中查询：明确“未检索到”，不编造
    none = search(client, engineer_headers, "QQQ-0000 无关查询").json()
    assert none["results"] == [] and none["notice"] == "未检索到已发布证据"
    no_terms = search(client, engineer_headers, "的 是 什么")
    assert no_terms.status_code == 200
    assert no_terms.json()["results"] == []


def test_search_scope_published_valid_acl_filters_counts_and_no_leak(
    client, db, knowledge_headers, admin_headers, quality_headers, engineer_headers, viewer_headers, sales_headers
):
    token = "SCOPE-ALPHA"
    today = date.today()

    # A：当前有效 internal TDS，关联产品
    a = upload(
        client, knowledge_headers, content=f"# SCOPE 通用\n\n## 热老化\n\n{token} 通用热老化说明。\n",
        title="SCOPE 通用热老化数据", asset_key="scope-a", product_id=None,
    )
    assert a.status_code == 200, a.text
    # 产品：engineer 建草稿（不发布；检索过滤 product_id 不依赖产品状态）
    product = client.post(
        "/api/v1/products", headers=engineer_headers,
        json={"grade_code": "SCOPE-PA66", "name": "SCOPE 产品", "supplier": "SCOPE 供应商", "polymer_code": "PA66", "color": "本色", "color_hex": "#FFFFFF"},
    )
    assert product.status_code == 200, product.text
    product_id = product.json()["id"]
    a2 = upload(
        client, knowledge_headers, content=f"# SCOPE 产品\n\n## 物性\n\n{token} 产品关联资料。\n",
        title="SCOPE 产品资料", asset_key="scope-a2", product_id=product_id,
    )
    assert a2.status_code == 200, a2.text
    for asset in (a, a2):
        assert approve(client, knowledge_headers, asset.json()["id"]).status_code == 200
        assert publish(client, knowledge_headers, asset.json()["id"]).status_code == 200

    # B：已发布但已过有效期 → 默认检索排除；审核角色概览计入 expired
    b = upload(
        client, knowledge_headers,
        content=f"# SCOPE 过期\n\n## 热老化\n\n{token} 过期数据。\n",
        title="SCOPE 过期数据", asset_key="scope-b", valid_from=(today - timedelta(days=30)).isoformat(), valid_to=(today - timedelta(days=1)).isoformat(),
    )
    assert b.status_code == 200, b.text
    assert approve(client, knowledge_headers, b.json()["id"]).status_code == 200
    assert publish(client, knowledge_headers, b.json()["id"]).status_code == 200
    assert client.get(f"/api/v1/knowledge/assets/{b.json()['id']}", headers=knowledge_headers).json()["status"] == "published"

    # C：尚未生效（valid_from 明天）→ 默认检索排除
    c = upload(
        client, knowledge_headers,
        content=f"# SCOPE 未来\n\n## 热老化\n\n{token} 未来数据。\n",
        title="SCOPE 未来数据", asset_key="scope-c", valid_from=(today + timedelta(days=1)).isoformat(), valid_to="2099-12-31",
    )
    assert c.status_code == 200, c.text
    assert approve(client, knowledge_headers, c.json()["id"]).status_code == 200
    assert publish(client, knowledge_headers, c.json()["id"]).status_code == 200

    # D：待审核 → 排除
    d = upload(client, knowledge_headers, content=f"# SCOPE 待审\n\n{token} 待审数据。\n", title="SCOPE 待审数据", asset_key="scope-d")
    assert d.status_code == 200
    assert d.json()["status"] == "pending_review"

    # E：confidential（无显式 ACL）：viewer/sales 不可见，engineer/process/quality 可见
    e = upload(
        client, admin_headers,
        content=f"# SCOPE 机密\n\n## 热老化\n\n{token} 机密配方热老化数据。\n",
        title="SCOPE 机密数据", asset_key="scope-e", classification="confidential",
    )
    assert e.status_code == 200, e.text
    e_id = e.json()["id"]
    assert approve(client, admin_headers, e_id).status_code == 403  # 高密级上传人自审被拒
    assert approve(client, quality_headers, e_id).status_code == 200
    assert publish(client, admin_headers, e_id).status_code == 200

    # F：已发布后退役 → 排除
    f = upload(client, knowledge_headers, content=f"# SCOPE 退役\n\n## 热老化\n\n{token} 已退役数据。\n", title="SCOPE 退役数据", asset_key="scope-f")
    assert f.status_code == 200
    assert approve(client, knowledge_headers, f.json()["id"]).status_code == 200
    assert publish(client, knowledge_headers, f.json()["id"]).status_code == 200
    assert client.post(
        f"/api/v1/knowledge/assets/{f.json()['id']}/retire", headers=knowledge_headers, json={"reason": "失效退役"}
    ).status_code == 200

    # G：process_sop，当前有效 internal
    g = upload(
        client, knowledge_headers, content=f"# SCOPE 工艺\n\n## 干燥\n\n{token} 工艺指引数据。\n",
        title="SCOPE 工艺指引", asset_key="scope-g", asset_type="process_sop",
    )
    assert g.status_code == 200
    assert approve(client, knowledge_headers, g.json()["id"]).status_code == 200
    assert publish(client, knowledge_headers, g.json()["id"]).status_code == 200

    # H：即将到期（20 天后）→ expiring 计数
    h = upload(
        client, knowledge_headers, content=f"# SCOPE 临期\n\n## 热老化\n\n{token} 临期数据。\n",
        title="SCOPE 临期数据", asset_key="scope-h",
        valid_from=(today - timedelta(days=10)).isoformat(), valid_to=(today + timedelta(days=20)).isoformat(),
    )
    assert h.status_code == 200
    assert approve(client, knowledge_headers, h.json()["id"]).status_code == 200
    assert publish(client, knowledge_headers, h.json()["id"]).status_code == 200

    ids = {key: obj.json()["id"] for key, obj in {"a": a, "a2": a2, "b": b, "c": c, "d": d, "e": e, "f": f, "g": g, "h": h}.items()}

    def keys(hdrs, **params):
        res = search(client, hdrs, token, top_k=10, **params).json()
        return {r["asset_key"] for r in res["results"]}

    # viewer/sales：仅 internal + 已发布 + 当前有效（B/C/D/E/F 全部排除）
    assert keys(viewer_headers) == {"scope-a", "scope-a2", "scope-g", "scope-h"}
    assert keys(sales_headers) == {"scope-a", "scope-a2", "scope-g", "scope-h"}
    # engineer：额外可见 confidential（E），但仍看不到受限草稿/过期/退役
    assert keys(engineer_headers) == {"scope-a", "scope-a2", "scope-e", "scope-g", "scope-h"}
    # quality/admin：published+有效+ACL（B/C/D/F 仍排除）
    assert keys(quality_headers) == {"scope-a", "scope-a2", "scope-e", "scope-g", "scope-h"}
    admin_keys = keys(admin_headers)
    assert admin_keys == {"scope-a", "scope-a2", "scope-e", "scope-g", "scope-h"}

    # 过滤：类型 / 密级 / 产品
    assert keys(viewer_headers, asset_type="tds") == {"scope-a", "scope-a2", "scope-h"}
    assert keys(viewer_headers, asset_type="process_sop") == {"scope-g"}
    assert keys(engineer_headers, asset_type="tds,process_sop") == {"scope-a", "scope-a2", "scope-e", "scope-g", "scope-h"}
    assert keys(viewer_headers, classification="confidential") == set()
    assert keys(engineer_headers, classification="confidential") == {"scope-e"}
    assert keys(viewer_headers, product_id=product_id) == {"scope-a2"}
    assert keys(admin_headers, product_id=product_id) == {"scope-a2"}

    # 未授权内容不出现在结果、列表、概览、历史版本中
    viewer_res = search(client, viewer_headers, f"{token} 机密配方", top_k=10).json()
    assert all(r["asset_key"] != "scope-e" for r in viewer_res["results"])
    assert ids["e"] not in json.dumps(viewer_res["results"])
    assert "SCOPE 机密数据" not in json.dumps(viewer_res, ensure_ascii=False)
    for asset_key in ("scope-b", "scope-c", "scope-d", "scope-f"):
        assert all(r["asset_key"] != asset_key for r in viewer_res["results"])

    # 列表与概览按权限过滤
    viewer_list = client.get("/api/v1/knowledge/assets", headers=viewer_headers, params={"tab": "all"}).json()
    assert viewer_list["total"] == 4
    assert {i["asset_key"] for i in viewer_list["items"]} == {"scope-a", "scope-a2", "scope-g", "scope-h"}
    assert viewer_list["counts"]["published"] == 4 and viewer_list["counts"]["pending"] == 0 and viewer_list["counts"]["expired"] == 0
    assert viewer_list["counts"]["expiring"] == 1
    eng_list = client.get("/api/v1/knowledge/assets", headers=engineer_headers, params={"tab": "all"}).json()
    assert eng_list["total"] == 5
    admin_list = client.get("/api/v1/knowledge/assets", headers=admin_headers, params={"tab": "all"}).json()
    assert admin_list["total"] == 9
    assert admin_list["counts"]["published"] == 6  # a, a2, c, e, g, h（c 未生效但仍为 published 状态桶）
    assert admin_list["counts"]["expired"] == 1 and admin_list["counts"]["pending"] == 1 and admin_list["counts"]["retired"] == 1
    assert {i["asset_key"] for i in client.get("/api/v1/knowledge/assets", headers=admin_headers, params={"tab": "expired"}).json()["items"]} == {"scope-b"}
    assert {i["asset_key"] for i in client.get("/api/v1/knowledge/assets", headers=admin_headers, params={"tab": "pending"}).json()["items"]} == {"scope-d"}
    assert {i["asset_key"] for i in client.get("/api/v1/knowledge/assets", headers=admin_headers, params={"tab": "expiring"}).json()["items"]} == {"scope-h"}
    assert {i["asset_key"] for i in client.get("/api/v1/knowledge/assets", headers=viewer_headers, params={"tab": "expiring"}).json()["items"]} == {"scope-h"}
    assert client.get("/api/v1/knowledge/assets", headers=viewer_headers, params={"tab": "failed"}).json()["total"] == 0
    bad_tab = client.get("/api/v1/knowledge/assets", headers=viewer_headers, params={"tab": "nonsense"})
    assert bad_tab.status_code == 422

    # 详情：viewer 看不到待审/过期/退役/机密；quality 可看历史
    assert client.get(f"/api/v1/knowledge/assets/{ids['d']}", headers=viewer_headers).status_code == 404
    assert client.get(f"/api/v1/knowledge/assets/{ids['b']}", headers=viewer_headers).status_code == 404
    assert client.get(f"/api/v1/knowledge/assets/{ids['f']}", headers=viewer_headers).status_code == 404
    assert client.get(f"/api/v1/knowledge/assets/{ids['e']}", headers=viewer_headers).status_code == 404
    assert client.get(f"/api/v1/knowledge/assets/{ids['e']}", headers=engineer_headers).status_code == 200
    assert client.get(f"/api/v1/knowledge/assets/{ids['b']}", headers=quality_headers).status_code == 200
    assert client.get(f"/api/v1/knowledge/assets/{ids['d']}", headers=quality_headers).json()["status"] == "pending_review"

    # 概览：统计在权限过滤之后；含审计角色要求的全部字段
    ov_viewer = client.get("/api/v1/knowledge/overview", headers=viewer_headers).json()
    assert ov_viewer["total"] == 4
    assert ov_viewer["counts"]["published"] == 4
    for key in ("published", "pending_review", "extracted", "approved", "failed", "expired", "superseded", "retired", "retrieval_blocked"):
        assert key in ov_viewer["counts"]
    assert ov_viewer["counts"]["pending_review"] == 0 and ov_viewer["counts"]["failed"] == 0
    assert ov_viewer["expiring_60d"] == 1 and ov_viewer["expiring_30d"] == 1
    assert ov_viewer["demo_mode"] is True
    wn = ov_viewer["weknora"]
    for key in ("configured", "enabled", "status", "message", "base_url_masked", "kb_id", "last_test_status", "last_test_message"):
        assert key in wn
    assert wn["configured"] is False and wn["enabled"] is True and wn["status"] == "not_configured"
    assert wn["base_url_masked"] == ""
    assert "eval_summary" in ov_viewer
    for key in ("latest_recall_at_5", "citation_accuracy", "p95_latency_ms", "total_cases", "ran_at"):
        assert key in ov_viewer["eval_summary"]
    assert ov_viewer["eval_summary"]["latest_recall_at_5"] is None

    ov_admin = client.get("/api/v1/knowledge/overview", headers=admin_headers).json()
    assert ov_admin["total"] == 9
    assert ov_admin["counts"]["published"] == 6
    assert ov_admin["counts"]["expired"] == 1
    assert ov_admin["counts"]["retired"] == 1
    assert ov_admin["counts"]["pending_review"] == 1
    assert ov_admin["expiring_60d"] == 1 and ov_admin["expiring_30d"] == 1
    assert ov_admin["sync_counts"]["local_only"] == 9

    # 检索审计不泄露未授权资产 id
    db.expire_all()
    viewer_search_events = db.scalars(
        select(AuditEvent).where(AuditEvent.action == "knowledge.search", AuditEvent.actor_role == "viewer")
    ).all()
    assert viewer_search_events
    for event in viewer_search_events:
        for leaked in (ids["e"], ids["b"], ids["c"], ids["d"], ids["f"]):
            assert leaked not in event.detail_json.get("result_asset_ids", [])
        assert set(event.detail_json.get("result_asset_ids", [])) <= {ids["a"], ids["a2"], ids["g"], ids["h"]}


class _FakeAdapter:
    """测试用 WeKnora 适配器替身：控制检索命中/失败/空索引。"""

    mode = "rest"

    def __init__(self, items=None, ok=True, message=""):
        self.config = WeKnoraConfig(mock=False, base_url="http://weknora.test", enabled=True, kb_id="kb-test", timeout_s=1.0)
        self._items = items or []
        self._ok = ok
        self._message = message
        self.calls = []

    def search(self, query, top_k=5, filters=None):
        self.calls.append({"query": query, "top_k": top_k, "filters": filters})
        return {"ok": self._ok, "items": list(self._items), "message": self._message, "mock": False}


def _mock_publish(client, headers, *, title, asset_key, content, classification="internal", admin=False):
    """在 Mock WeKnora 下发布一个已同步资产，返回 (asset_id, doc_id, chunks)。"""
    hdrs_upload = H("admin") if admin else headers
    r = upload(client, hdrs_upload, content=content, title=title, asset_key=asset_key, classification=classification)
    assert r.status_code == 200, r.text
    asset_id = r.json()["id"]
    if admin and classification in {"confidential", "restricted"}:
        assert approve(client, H("quality"), asset_id).status_code == 200
        assert publish(client, H("admin"), asset_id).status_code == 200
    else:
        assert approve(client, hdrs_upload, asset_id).status_code == 200
        assert publish(client, hdrs_upload, asset_id).status_code == 200
    detail = client.get(f"/api/v1/knowledge/assets/{asset_id}", headers=H("admin")).json()
    return asset_id, detail["weknora_doc_id"], {c["locator"]: c for c in detail["chunks"]}, detail


def test_weknora_merge_remote_only_acl_and_degrade_modes(client, db, monkeypatch, admin_headers, knowledge_headers, viewer_headers, engineer_headers, quality_headers):
    monkeypatch.setenv("WEKNORA_MOCK", "1")
    reset_settings_cache()

    heat_id, heat_doc, heat_chunks, _ = _mock_publish(
        client, H("knowledge_admin"), title="热老化指南", asset_key="guide-heat",
        content="# 热老化指南\n\n## 热老化\n\n热老化后拉伸强度保持率 72%，长期热老化性能说明。\n",
    )
    flame_id, flame_doc, flame_chunks, _ = _mock_publish(
        client, H("knowledge_admin"), title="阻燃指南", asset_key="guide-flame",
        content="# 阻燃指南\n\n## 阻燃\n\n无卤阻燃体系在 1.5 mm 厚度下达 UL 94 V-0。\n",
    )
    secret_id, secret_doc, secret_chunks, _ = _mock_publish(
        client, H("admin"), title="机密热老化数据", asset_key="guide-secret",
        content="# 机密热老化数据\n\n## 热老化\n\n机密热老化配方数据，不得向低权限用户展示。\n",
        classification="confidential", admin=True,
    )
    assert heat_doc and flame_doc and secret_doc

    heat_text = heat_chunks["§2"]["text"]
    flame_text = flame_chunks["§2"]["text"]
    secret_text = secret_chunks["§2"]["text"]

    # 1) 合并：本命中的热老化片段（本地+远端去重合并） + 远端独有的阻燃片段 + 未映射命中（丢弃）
    items = [
        {"doc_id": heat_doc, "text": heat_text, "score": 0.92, "locator": "§2"},
        {"doc_id": flame_doc, "text": flame_text, "score": 0.80, "locator": "§2"},
        {"doc_id": "unknown-doc", "text": "不应出现的未映射内容", "score": 0.99, "locator": "§1"},
    ]
    fake = _FakeAdapter(items=items, ok=True)
    monkeypatch.setattr("app.services.retrieval.get_adapter", lambda db=None, tenant_id="tenant_demo": fake)

    merged = search(client, engineer_headers, "热老化 保持率").json()
    assert merged["engine"] == "weknora+local"
    assert merged["degraded"] is False and merged["reason"] == ""
    assert merged["remote_count"] == 2 and merged["remote_raw_count"] == 3 and merged["remote_unmapped"] == 1
    assert fake.calls and fake.calls[0]["query"] == "热老化 保持率"
    results = merged["results"]
    by_id = {r["asset_id"]: r for r in results}
    assert heat_id in by_id and flame_id in by_id
    assert "unknown-doc" not in json.dumps(merged, ensure_ascii=False)
    assert "不应出现的未映射内容" not in json.dumps(merged, ensure_ascii=False)
    # 本地+远端重合 → 去重为一条并标记双来源
    heat_result = next(r for r in results if r["asset_id"] == heat_id and r["locator"] == "§2")
    assert set(heat_result["sources"]) == {"local", "weknora"}
    assert heat_result["source"] == "local+weknora"
    assert heat_result["locator"] == "§2" and heat_result["version_no"] == 1
    assert heat_result["quote_hash"] == hashlib.sha256(heat_result["quote"].encode("utf-8")).hexdigest()
    # 远端独有片段可进入证据包，但仍映射到本地已发布版本+原文定位+完整引用
    flame_result = by_id[flame_id]
    assert flame_result["sources"] == ["weknora"] and flame_result["source"] == "weknora"
    assert flame_result["locator"] == "§2"
    assert flame_result["quote"] == flame_text
    assert flame_result["quote_hash"] == hashlib.sha256(flame_text.encode("utf-8")).hexdigest()
    assert 0.0 < flame_result["score"] <= 1.0
    scores = [r["score"] for r in results]
    assert scores == sorted(scores, reverse=True)
    assert all("_score" not in r and "_remote_score" not in r for r in results)

    # 2) 远端命中受 ACL 前置过滤：同一批远端结果，viewer 看不到机密资产；engineer 能看到
    acl_items = [
        {"doc_id": heat_doc, "text": heat_text, "score": 0.9, "locator": "§2"},
        {"doc_id": secret_doc, "text": secret_text, "score": 0.95, "locator": "§2"},
    ]
    monkeypatch.setattr("app.services.retrieval.get_adapter", lambda db=None, tenant_id="tenant_demo": _FakeAdapter(items=acl_items))
    viewer_res = search(client, viewer_headers, "热老化 保持率").json()
    assert viewer_res["engine"] == "weknora+local"
    viewer_ids = {r["asset_id"] for r in viewer_res["results"]}
    assert secret_id not in viewer_ids and "机密热老化" not in json.dumps(viewer_res, ensure_ascii=False)
    assert viewer_res["remote_unmapped"] == 1
    eng_res = search(client, engineer_headers, "热老化 保持率").json()
    eng_ids = {r["asset_id"] for r in eng_res["results"]}
    assert secret_id in eng_ids and heat_id in eng_ids

    # 3) WeKnora 检索失败 → 显式降级，仅本地结果
    monkeypatch.setattr(
        "app.services.retrieval.get_adapter",
        lambda db=None, tenant_id="tenant_demo": _FakeAdapter(ok=False, message="WeKnora 超时"),
    )
    failed = search(client, engineer_headers, "热老化 保持率").json()
    assert failed["engine"] == "local" and failed["degraded"] is True
    assert "WeKnora 检索不可用" in failed["reason"] and "WeKnora 超时" in failed["reason"]
    assert "降级" in failed["notice"] or "本地证据" in failed["notice"]
    failed_ids = {r["asset_id"] for r in failed["results"]}
    assert heat_id in failed_ids and secret_id in failed_ids  # engineer 本地可见机密；不返回 flame（远端独有）
    assert flame_id not in failed_ids

    # 4) 索引为空 → 显式降级（不伪称已混合检索）
    monkeypatch.setattr(
        "app.services.retrieval.get_adapter",
        lambda db=None, tenant_id="tenant_demo": _FakeAdapter(items=[], ok=True),
    )
    empty = search(client, engineer_headers, "热老化 保持率").json()
    assert empty["engine"] == "local" and empty["degraded"] is True
    assert "索引为空" in empty["reason"]
    assert {r["asset_id"] for r in empty["results"]} == {heat_id, secret_id}

    # 5) 远端有结果但全部无法映射 → 显式降级，不编造引用
    monkeypatch.setattr(
        "app.services.retrieval.get_adapter",
        lambda db=None, tenant_id="tenant_demo": _FakeAdapter(items=[{"doc_id": "ghost", "text": "幽灵内容", "score": 0.99}]),
    )
    ghost = search(client, engineer_headers, "热老化 保持率").json()
    assert ghost["engine"] == "local" and ghost["degraded"] is True
    assert "无法映射" in ghost["reason"]
    assert "幽灵内容" not in json.dumps(ghost, ensure_ascii=False)
    assert {r["asset_id"] for r in ghost["results"]} == {heat_id, secret_id}

    # 6) 无任何证据时仍是明确“未检索到”，不编造
    monkeypatch.setattr(
        "app.services.retrieval.get_adapter",
        lambda db=None, tenant_id="tenant_demo": _FakeAdapter(ok=False, message="offline"),
    )
    nothing = search(client, engineer_headers, "QQQ-0000 完全无关").json()
    assert nothing["results"] == [] and nothing["notice"] == "未检索到已发布证据"


def test_weknora_unconfigured_disabled_and_connection_info(monkeypatch, db):
    # 未配置（环境默认）
    reset_settings_cache()
    cfg = weknora.load_config(db, "tenant_demo")
    assert cfg.configured is False and cfg.active is False
    info = weknora.connection_info(cfg)
    assert info["configured"] is False and info["status"] == "not_configured" and info["degraded"] is True
    assert info["base_url_masked"] == ""
    adapter = weknora.get_adapter(db, "tenant_demo")
    assert adapter.mode == "none" and adapter.config.active is False
    assert adapter.health()["ok"] is False
    assert adapter.sync_asset(type("A", (), {"asset_key": "x", "version_no": 1})())["ok"] is False
    assert adapter.search("x")["ok"] is False
    test = adapter.test_connection()
    assert test["ok"] is False and test["last_test_status"] == "failed"

    # 环境变量配置了 base_url（未配置 key/真实实例）→ configured，但连接测试失败且不泄露密钥
    monkeypatch.setenv("WEKNORA_BASE_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("WEKNORA_API_KEY", "env-super-secret-key")
    monkeypatch.setenv("WEKNORA_TIMEOUT_S", "0.3")
    monkeypatch.setenv("WEKNORA_MOCK", "0")
    reset_settings_cache()
    cfg = weknora.load_config(db, "tenant_demo")
    assert cfg.configured is True and cfg.active is True and cfg.source == "env" and cfg.mode == "rest"
    info = weknora.connection_info(cfg)
    assert info["status"] == "configured" and info["available"] is True and info["degraded"] is False
    assert info["base_url_masked"] == "http://127.0.0.1:9/***"
    assert "env-super-secret-key" not in json.dumps(info, ensure_ascii=False)
    adapter = weknora.get_adapter(db, "tenant_demo")
    assert adapter.mode == "rest"
    result = weknora.test_connection(db, "tenant_demo")
    assert result["ok"] is False and result["last_test_status"] == "failed"
    assert result["reachable"] is False
    assert "env-super-secret-key" not in json.dumps(result, ensure_ascii=False)
    assert result["base_url_masked"] == "http://127.0.0.1:9/***"
    assert result["mode"] == "rest" and result["mock"] is False

    # 连接器禁用：configured 但仍显式降级
    cfg_disabled = WeKnoraConfig(base_url="https://weknora.example", mock=False, enabled=False, kb_id="kb")
    info = weknora.connection_info(cfg_disabled)
    assert info["configured"] is True and info["enabled"] is False and info["available"] is False
    assert info["status"] == "disabled" and info["degraded"] is True
    assert weknora.mask_base_url("https://user:pass@weknora.example:8443/secret/path?key=abc") == "https://weknora.example:8443/***"
    # Mock 配置：可用且状态 mock
    cfg_mock = WeKnoraConfig(mock=True, enabled=True, kb_id="kb")
    info = weknora.connection_info(cfg_mock)
    assert info["configured"] is True and info["available"] is True and info["status"] == "mock"
    assert info["degraded"] is False


def test_local_retrieval_with_seed_dataset_quality_gate():
    """可选的种子数据评测：验证交付演示知识/评测集在本地检索下达到首期阈值。

    独立临时库运行种子脚本，不影响其他用例；无种子文件时跳过。
    """
    import os
    import tempfile
    from pathlib import Path

    demo_dir = Path(__file__).resolve().parents[3] / "data" / "demo" / "knowledge"
    if not demo_dir.exists():
        pytest.skip("缺少演示知识文件")
    # 该用例在独立进程/数据目录中运行，避免污染 conftest 的临时库
    env = os.environ.copy()
    tmp = tempfile.mkdtemp(prefix="xiaosu-seed-eval-")
    try:
        from app.config import get_settings
        from app.db import reset_engine, drop_all, create_all
        from app.storage import reset_storage_cache
        from app.services.seed import seed_demo_data
        from app.services.knowledge import run_eval, get_eval
        from app.auth import UserContext
        from app.db import get_session_factory

        monkeypatch_env = {"XIAOSU_DATA_DIR": tmp, "DATABASE_URL": "sqlite:///" + (Path(tmp) / "seed.db").as_posix()}
        old = {k: os.environ.get(k) for k in monkeypatch_env}
        os.environ.update(monkeypatch_env)
        reset_settings_cache()
        reset_storage_cache()
        reset_engine()
        try:
            create_all()
            seed_demo_data()
            session = get_session_factory()()
            try:
                admin = UserContext(
                    id="user-admin", tenant_id="tenant_demo", name="李工", email="li@xiaosu.demo",
                    role="admin", title="平台管理员", active=True, is_demo_user=True,
                )
                result = run_eval(session, admin)
                assert result["total_cases"] >= 30, result["total_cases"]
                assert result["overall_passed"] is True, (
                    f"Recal@5={result['recall_at_5']}, citation={result['citation_accuracy']}, p95={result['p95_latency_ms']}, "
                    f"missed={result['missed_case_ids']}, citation_missed={result['citation_missed_case_ids']}"
                )
                assert result["recall_at_5"] >= 0.85
                assert result["citation_accuracy"] >= 0.95
                assert result["p95_latency_ms"] <= 5000
                stored = get_eval(session, admin)
                assert stored["runs"] and stored["latest"]["overall_passed"] is True
            finally:
                session.close()
        finally:
            reset_engine()
            for key, value in old.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
            reset_settings_cache()
            reset_storage_cache()
            reset_engine()
    finally:
        import shutil

        shutil.rmtree(tmp, ignore_errors=True)
