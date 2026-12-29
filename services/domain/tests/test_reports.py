"""报告/证据页安全与内容测试（7.3）。"""
from __future__ import annotations

import hashlib
import re

from sqlalchemy import func, select

from app.models import EvidenceRef, Feedback, KnowledgeAsset, KnowledgeChunk, ReportArtifact, Scheme, SchemeCandidate
from app.reports import renderer
from app.storage import get_storage
from conftest import auth_headers
from test_matching import build_world, demo_profile
from test_schemes import ENG, QUAL, approve_g1_g2, create

CSP_DIRECTIVES = [
    "default-src 'none'", "style-src 'unsafe-inline'", "img-src data:",
    "base-uri 'none'", "form-action 'none'",
]


def _assert_report_headers(resp):
    h = resp.headers
    csp = h.get("content-security-policy", "")
    for d in CSP_DIRECTIVES:
        assert d in csp, csp
    assert "script-src" not in csp
    assert h.get("x-content-type-options") == "nosniff"
    assert h.get("cache-control") == "no-store"
    assert "text/html" in h.get("content-type", "")


def test_sealed_report_sections_headers_hash_and_self_contained(client, db):
    world = build_world(db)
    d = create(client, world["requirement"].id).json()
    draft_html = client.get(d["report"]["html_url"]).text
    assert "草案 · 待评审" in draft_html and "已封存 · 仅供工程评审" not in draft_html
    # 封存前记录一条反馈，封存报告应包含反馈与版本历史
    fb = client.post(f"/api/v1/schemes/{d['id']}/feedback",
                     json={"comment": "谢谢，方案整体不错", "rating": 4}, headers=ENG)
    assert fb.status_code == 200, fb.text
    sealed = approve_g1_g2(client, d["id"])
    url = sealed["report"]["html_url"]
    r = client.get(url)
    assert r.status_code == 200
    _assert_report_headers(r)
    html = r.text
    assert "已封存 · 仅供工程评审" in html and "草案 · 待评审" not in html
    # 内容哈希与持久化元数据
    digest = hashlib.sha256(r.content).hexdigest()
    assert digest == sealed["report"]["content_hash"] == sealed["report"]["content_hash"]
    db.expire_all()
    sch = db.get(Scheme, d["id"])
    assert sch.report_hash == digest and sch.report_uri and sch.report_generated_at and sch.sealed_at
    assert sch.report_template_version == sealed["report"]["template_version"] == "v5.0"
    assert "v5.0" in html and "v1.0" in html
    # 必需章节与关键内容
    required_phrases = [
        "小塑 AI 方案评审报告", "免责声明", "不替代试验", "不构成供应商报价",
        "结论摘要", "需求基线与匹配矩阵", "推荐理由与路线取舍", "候选详述",
        "可信度、风险与验证", "成本与计价口径", "参考来源与证据快照",
        "审批、反馈与版本历史", "批注区", "版本历史",
    ]
    for phrase in required_phrases:
        assert phrase in html, f"missing phrase: {phrase}"
    # 条件、单位、质量分数、合计、缺口、不可比说明
    for phrase in ["IEC 60216", "UL 94", "ISO 179-1", "kJ/m²", "wt.%", "CNY", "100.000%",
                   "合计（服务端独立计算）", "测试条件", "关键缺口", "质量分数", "可信度"]:
        assert phrase in html, f"missing data phrase: {phrase}"
    # 每个候选的配方合计、工艺窗口 min/typ/max 与字段
    assert "49.500" in html and "13.000" in html  # PA66 R2 质量分数
    assert "干燥时间" in html and "料筒温度上限" in html
    assert "R2 同基体优化" in html and "PA66-GF30" in html and "PC/ABS" in html
    # 审批与反馈记录出现在封存报告
    assert "G1 方向确认" in html and "G2 工程复核" in html
    assert "G1 同意方向" in html and "G2 同意，按验证计划执行" in html
    assert "谢谢，方案整体不错" in html and "NOISE_OR_NEW_RUN" in html
    # 证据引用：相对链接、引用标识 asset@version#locator、快照与哈希
    all_evidence = [e for c in sealed["candidates"] for e in c["evidence"]]
    assert all_evidence
    for e in all_evidence:
        assert f'href="evidence/{e["id"]}"' in html
        assert e["quote_hash"] in html
    assert any(f'{e["asset"]["asset_key"]}@v{e["asset"]["version_no"]}#{e["locator"]}' in html for e in all_evidence)
    # 自包含：无脚本、无外部样式/字体/图片
    low = html.lower()
    assert "<script" not in low
    assert "<link" not in low
    assert "@import" not in low
    assert 'src="http' not in low and "src='http" not in low
    assert "url(http" not in low
    assert "<iframe" not in low
    assert "onerror=" not in low and "onclick=" not in low
    # 封存产物与草稿产物同时保留
    artifacts = db.scalars(select(ReportArtifact).where(ReportArtifact.scheme_id == d["id"])).all()
    assert {a.kind for a in artifacts} == {"draft", "sealed"}
    draft = next(a for a in artifacts if a.kind == "draft")
    sealed_art = next(a for a in artifacts if a.kind == "sealed")
    assert sealed_art.content_hash == digest and draft.content_hash == d["report"]["content_hash"]
    assert draft.content_hash != sealed_art.content_hash
    # 再次访问哈希稳定（封存内容哈希稳定）
    r2 = client.get(url)
    assert r2.text == html and hashlib.sha256(r2.content).hexdigest() == digest


def test_report_download_and_access_key_denied(client, db):
    world = build_world(db)
    d = create(client, world["requirement"].id).json()
    key = d["report"]["access_key"]
    url = d["report"]["html_url"]
    inline = client.get(url)
    assert inline.status_code == 200
    dl = client.get(d["report"]["download_url"])
    assert dl.status_code == 200
    cd = dl.headers.get("content-disposition", "")
    assert cd.startswith("attachment;") and cd.endswith('.html"') and d["id"] in cd
    assert dl.text == inline.text == client.get(url).text
    # 错误 access key → 403 REPORT_ACCESS_DENIED
    bad = url.replace(key, "bad-key-000")
    rb = client.get(bad)
    assert rb.status_code == 403 and rb.json()["code"] == "REPORT_ACCESS_DENIED"
    # 版本号与方案不匹配 → 404 REPORT_ACCESS_DENIED
    wrong_ver = url.replace(f"/{d['id']}/1/", f"/{d['id']}/9/")
    rv = client.get(wrong_ver)
    assert rv.status_code == 404 and rv.json()["code"] == "REPORT_ACCESS_DENIED"
    # 不存在的方案 → 404 / 不存在的证据 → 404
    assert client.get(f"/api/v1/reports/nope/1/{key}/html").status_code == 404
    assert client.get(f"/api/v1/reports/{d['id']}/1/{key}/evidence/nope").status_code == 404
    # 报告访问不需要会话头（令牌即授权）；带任意头也不改变
    r_noauth = client.get(url, headers={})
    assert r_noauth.status_code == 200 and r_noauth.text == inline.text
    # 访问错误不计入报告内容/哈希
    assert hashlib.sha256(client.get(url).content).hexdigest() == d["report"]["content_hash"]


def test_evidence_page_metadata_reachable_and_snapshot_fallback(client, db):
    world = build_world(db)
    d = create(client, world["requirement"].id).json()
    sealed = approve_g1_g2(client, d["id"])
    pa66 = next(c for c in sealed["candidates"] if c["product"]["grade_code"] == "PA66-GF30")
    heat_ref = next(e for e in pa66["evidence"] if e["asset"]["asset_key"] == "pa66-gf30-tds")
    page = client.get(heat_ref["view_url"])
    assert page.status_code == 200
    _assert_report_headers(page)
    html = page.text
    for phrase in ["证据快照与原文定位", "引用定位", "原文片段快照", "资产元数据", "资产标题", "资产类型", "版本",
                   "许可", "定位", "获取时间", "引用哈希", "主张", "原文可达"]:
        assert phrase in html, phrase
    assert heat_ref["claim"] in html
    assert heat_ref["quote"][:25] in html
    assert heat_ref["asset"]["title"] in html
    assert "证据等级" in html and "A 已发布标准/TDS/批准记录" in html
    assert heat_ref["quote_hash"] in html
    # 原始来源链接仅 http/https；无空链接或伪造 URL
    assert 'href="javascript:' not in html and 'href="data:' not in html
    # 封存后原文不可达：标记为 superseded → 证据页仍展示本地快照与不可达原因
    db.expire_all()
    asset = db.get(KnowledgeAsset, heat_ref["asset"]["id"])
    asset.status = "superseded"
    db.commit()
    page2 = client.get(heat_ref["view_url"])
    assert page2.status_code == 200
    h2 = page2.text
    assert "原文不可达" in h2 and "不可达说明" in h2 and "superseded" in h2
    assert "原文当前可达" not in h2
    assert heat_ref["quote"][:25] in h2 and heat_ref["quote_hash"] in h2 and heat_ref["locator"] in h2
    assert "原文片段快照（本地留存）" in h2
    # 资产记录缺失（引用悬空）时也以快照兜底
    ref_row = db.get(EvidenceRef, heat_ref["id"])
    ref_row.knowledge_asset_id = None
    db.commit()
    page3 = client.get(heat_ref["view_url"])
    assert page3.status_code == 200 and "原文不可达" in page3.text and heat_ref["quote"][:25] in page3.text
    assert "知识资产记录已不存在" in page3.text
    # 证据页令牌错误 → 403；ref 不属于该方案 → 404
    assert client.get(heat_ref["view_url"].replace(sealed["report"]["access_key"], "bad")).status_code == 403
    v2 = create(client, world["requirement"].id).json()
    other_ref = next(e for c in v2["candidates"] for e in c["evidence"])
    cross = client.get(f"/api/v1/reports/{d['id']}/1/{sealed['report']['access_key']}/evidence/{other_ref['id']}")
    assert cross.status_code == 404


def test_report_escapes_xss_and_rejects_unsafe_urls(client, db):
    world = build_world(db)
    # 1) 基线场景含 XSS
    baseline = world["baseline"]
    profile = dict(baseline.profile_json or {})
    profile["scenario"] = "洗衣机门锁支架 <script>alert('scenario')</script>"
    baseline.profile_json = profile
    # 2) 产品名称含 XSS
    pa66 = world["products"]["pa66"]["product"]
    pa66.name = "PA66-GF30 <img src=x onerror=alert('product')>"
    # 3) 技术说明资产标题含 XSS
    heat_note = db.scalar(select(KnowledgeAsset).where(KnowledgeAsset.asset_key == "heat-stabilizer-tech-note"))
    heat_note.title = "<img src=x onerror=alert('title')>热稳定技术说明"
    # 4) 技术说明正文片段含 XSS，且保留 AO-1/抗氧/热稳定关键词使其成为变更证据快照
    note_chunks = db.scalars(select(KnowledgeChunk).where(KnowledgeChunk.asset_id == heat_note.id).order_by(KnowledgeChunk.chunk_no)).all()
    note_chunks[1].text = note_chunks[1].text + " <script>alert('tds-quote')</script>"
    # 5) 恶意 / 非 http(s) 原始链接不得成为可点击 URL
    tds = world["products"]["pa66"]["tds"]
    tds.source_uri = "javascript:alert('uri')"
    heat_note.source_uri = "data:text/html,<script>alert(1)</script>"
    db.commit()
    d = create(client, world["requirement"].id).json()
    # 封存前反馈内容含 XSS
    fb = client.post(f"/api/v1/schemes/{d['id']}/feedback",
                     json={"comment": "谢谢 <script>alert('feedback')</script> 方案不错"}, headers=ENG)
    assert fb.status_code == 200, fb.text
    sealed = approve_g1_g2(client, d["id"])
    html = client.get(sealed["report"]["html_url"]).text
    low = html.lower()
    # 未授权脚本/事件属性不得以可执行标签出现
    assert "<script" not in low
    assert "<img src=x onerror" not in low
    assert "javascript:" not in low
    # 动态文本被转义保留（可读）
    assert "&lt;script&gt;alert(&#39;scenario&#39;)&lt;/script&gt;" in html
    assert "&lt;script&gt;alert(&#39;feedback&#39;)&lt;/script&gt;" in html
    assert "&lt;script&gt;alert(&#39;tds-quote&#39;)&lt;/script&gt;" in html
    assert "&lt;img src=x onerror=alert(&#39;product&#39;)&gt;" in html
    assert "&lt;img src=x onerror=alert(&#39;title&#39;)&gt;" in html
    # 证据页同样转义；不安全 URL 不生成链接
    all_refs = [e for c in sealed["candidates"] for e in c["evidence"]]
    tds_ref = next(e for e in all_refs if e["asset"]["asset_key"] == "pa66-gf30-tds")
    xss_ref = next(e for e in all_refs if "tds-quote" in e["quote"])
    assert xss_ref["asset"]["asset_key"] == "heat-stabilizer-tech-note"
    page = client.get(xss_ref["view_url"])
    assert page.status_code == 200
    ph = page.text
    assert "<script" not in ph.lower()
    assert "&lt;script&gt;alert(&#39;tds-quote&#39;)&lt;/script&gt;" in ph
    assert "javascript:alert" not in ph
    # 证据引用中 url 已被服务端清洗为空（不输出 javascript: 链接）
    assert tds_ref["url"] == ""
    # 直接验证 URL 白名单
    assert renderer.safe_external_url("javascript:alert(1)") == ""
    assert renderer.safe_external_url("data:text/html,<script>alert(1)</script>") == ""
    assert renderer.safe_external_url("vbscript:msgbox(1)") == ""
    assert renderer.safe_external_url("file:///etc/passwd") == ""
    assert renderer.safe_external_url("https://example.com/tds#p12") == "https://example.com/tds#p12"
    assert renderer.safe_external_url("http://example.com/x") == "http://example.com/x"


def test_evidence_page_allows_only_http_links_with_noopener(client, db):
    world = build_world(db)
    tds = world["products"]["pa66"]["tds"]
    tds.source_uri = "https://example.com/tds/pa66#page=12"
    db.commit()
    d = create(client, world["requirement"].id).json()
    sealed = approve_g1_g2(client, d["id"])
    pa66 = next(c for c in sealed["candidates"] if c["product"]["grade_code"] == "PA66-GF30")
    tds_ref = next(e for e in pa66["evidence"] if e["asset"]["asset_key"] == "pa66-gf30-tds")
    assert tds_ref["url"] == "https://example.com/tds/pa66#page=12"
    page = client.get(tds_ref["view_url"])
    assert page.status_code == 200
    assert 'href="https://example.com/tds/pa66#page=12"' in page.text
    assert 'target="_blank"' in page.text and 'rel="noopener noreferrer"' in page.text
    # 报告中的原始来源链接同样带 noopener noreferrer；证据页链接保持相对路径
    html = client.get(sealed["report"]["html_url"]).text
    assert 'href="https://example.com/tds/pa66#page=12"' in html
    assert 'rel="noopener noreferrer"' in html
    # 篡改后的非 http(s) URL 不会渲染为链接（即使绕过引擎直接写库）
    db.expire_all()
    ref = db.get(EvidenceRef, tds_ref["id"])
    ref.url = "javascript:alert('db')"
    asset = db.get(KnowledgeAsset, tds_ref["asset"]["id"])
    asset.source_uri = "javascript:alert('db-asset')"
    db.commit()
    page2 = client.get(tds_ref["view_url"])
    assert page2.status_code == 200
    assert "javascript:" not in page2.text
    html2 = client.get(sealed["report"]["html_url"]).text
    assert "javascript:" not in html2


def test_report_hash_stable_after_feedback_and_annotation(client, db):
    world = build_world(db)
    d = create(client, world["requirement"].id).json()
    sealed = approve_g1_g2(client, d["id"])
    url = sealed["report"]["html_url"]
    base_html = client.get(url).text
    base_hash = sealed["report"]["content_hash"]
    assert hashlib.sha256(base_html.encode("utf-8")).hexdigest() == base_hash
    # 封存后批注 + 反馈（NOISE）不得改变封存报告与哈希
    assert client.post(f"/api/v1/schemes/{d['id']}/annotations",
                       json={"comment": "封存后补充批注"}, headers=ENG).status_code == 201
    fb = client.post(f"/api/v1/schemes/{d['id']}/feedback",
                     json={"comment": "谢谢，已收到报告", "rating": 5}, headers=ENG)
    assert fb.status_code == 200, fb.text
    after = client.get(url)
    assert after.status_code == 200 and after.text == base_html
    assert hashlib.sha256(after.content).hexdigest() == base_hash
    db.expire_all()
    assert db.get(Scheme, d["id"]).report_hash == base_hash
    # 批注在派生版可见，基础报告不含
    ann = client.get(sealed["report"]["annotated_url"])
    assert ann.status_code == 200 and "封存后补充批注" in ann.text and "批注派生版" in ann.text
    assert "封存后补充批注" not in after.text
    # 存储的封存文件字节未变
    from app.storage import get_storage
    stored = get_storage().read_text(db.get(Scheme, d["id"]).report_uri)
    assert hashlib.sha256(stored.encode("utf-8")).hexdigest() == base_hash


def test_report_generated_for_draft_and_sealed_versions_from_same_data(client, db):
    world = build_world(db)
    d = create(client, world["requirement"].id).json()
    draft_html = client.get(d["report"]["html_url"]).text
    assert "草案 · 待评审" in draft_html
    for c in d["candidates"]:
        assert c["title"] in draft_html
    sealed = approve_g1_g2(client, d["id"])
    sealed_html = client.get(sealed["report"]["html_url"]).text
    assert "已封存 · 仅供工程评审" in sealed_html
    for c in sealed["candidates"]:
        assert c["title"] in sealed_html
    # 同一方案版本：草案/封存版候选与配方一致（来自同一数据对象）
    assert all(c["formula"]["version_no"] == 2 for c in sealed["candidates"])
    # 草稿报告仍可访问（旧草案不删除、可回看）
    # 注：报告 URL 使用同一 access key 与版本路径，草案文件保存在存储中；封存后 URL 指向封存版
    scheme_row = db.get(Scheme, d["id"])
    artifacts = db.scalars(select(ReportArtifact).where(ReportArtifact.scheme_id == d["id"])).all()
    assert len(artifacts) == 2
    from app.storage import get_storage
    draft_art = next(a for a in artifacts if a.kind == "draft")
    draft_stored = get_storage().read_text(draft_art.object_uri)
    assert "草案 · 待评审" in draft_stored and hashlib.sha256(draft_stored.encode("utf-8")).hexdigest() == draft_art.content_hash
    _ = scheme_row
