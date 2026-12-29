"""需求域测试：创建/编号/列表/详情/附件多格式提取/权限/版本视图。"""
from __future__ import annotations

import io
import json
from datetime import datetime, timezone

from PIL import Image, ImageDraw
from sqlalchemy import select

from app.models import (
    AgentRun,
    Approval,
    Attachment,
    AuditEvent,
    Customer,
    MemoryEntry,
    Message,
    Requirement,
    RequirementBaseline,
    Scheme,
)
from app.security import make_uscc, sha256_bytes


def uscc(n: int) -> str:
    return make_uscc("91330200MA2AB" + f"{n:04d}")


def make_customer(client, headers, n: int = 1):
    r = client.post(
        "/api/v1/customers",
        json={
            "name": f"宁波小塑需求测试{n}有限公司",
            "uscc": uscc(n),
            "industry": "家电",
            "region": "华东",
            "contacts": [{"name": "王工", "phone": "13800138000", "email": "wang@example.com", "is_primary": True}],
        },
        headers=headers,
    )
    assert r.status_code == 200, r.text
    return r.json()


def make_requirement(client, headers, customer_id: str, title: str = "门锁支架需求", description: str | None = None, **extra):
    body = {"customer_id": customer_id, "title": title, **extra}
    if description is not None:
        body["description"] = description
    r = client.post("/api/v1/requirements", json=body, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def sharp_png(fill: str = "#C8C8C8", size=(360, 360)) -> bytes:
    img = Image.new("RGB", size, "#F0F0F0")
    d = ImageDraw.Draw(img)
    d.rectangle((40, 40, size[0] - 40, size[1] - 40), fill=fill)
    d.line((60, 60, size[0] - 60, size[1] - 60), fill="#202020", width=8)
    d.line((60, size[1] - 60, size[0] - 60, 60), fill="#303030", width=8)
    d.rectangle((90, 90, 150, 120), fill="#111111")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def make_pdf() -> bytes:
    import pymupdf

    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Requirement: UL94 V-0 at 1.5 mm thickness")
    page.insert_text((72, 100), "Heat aging 85C damp heat 1000h retention >= 80%; RoHS REACH")
    data = doc.tobytes()
    doc.close()
    return data


def make_docx() -> bytes:
    from docx import Document

    d = Document()
    d.add_paragraph("Customer requirement: flame retardant UL94 V-0, 1.5mm")
    t = d.add_table(rows=1, cols=2)
    t.cell(0, 0).text = "RoHS"
    t.cell(0, 1).text = "REACH"
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def make_xlsx() -> bytes:
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "requirements"
    ws.append(["property", "value"])
    ws.append(["UL94", "V-0"])
    ws.append(["thickness_mm", 1.5])
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def upload(client, headers, rid: str, name: str, data: bytes, mime: str = "application/octet-stream"):
    return client.post(
        f"/api/v1/requirements/{rid}/attachments",
        files={"file": (name, data, mime)},
        headers=headers,
    )


def test_create_requirement_sequence_and_audit(client, db, admin_headers):
    c = make_customer(client, admin_headers, 1)
    r = make_requirement(client, admin_headers, c["id"], "洗衣机门锁支架", "需要阻燃与耐热")
    assert r["code"] == "REQ-0001"
    assert r["status"] == "received" and r["status_label"] == "草稿"
    assert r["progress"] == 0 and r["profile"] == {}
    assert r["customer_id"] == c["id"] and r["customer_name"] == c["name"]
    assert r["owner_id"] == "user-admin" and r["owner_name"] == "李工"
    assert r["latest_scheme_id"] is None and r["current_baseline_version"] is None and r["current_version"] is None
    assert r["is_demo"] is False and r["error_message"] == ""
    db.expire_all()
    ev = db.scalars(select(AuditEvent).where(AuditEvent.action == "requirement.created")).one()
    assert ev.object_id == r["id"] and ev.detail_json["after"]["code"] == "REQ-0001"

    r2 = make_requirement(client, admin_headers, c["id"], "第二个需求")
    assert r2["code"] == "REQ-0002"
    # 已存在接近种子的编号 REQ-0247 时，从最大数字 +1 生成并零填充
    db.add(
        Requirement(
            tenant_id="tenant_demo", code="REQ-0247", customer_id=c["id"], title="历史种子编号", status="delivered",
            description="", owner_id="user-admin", progress=100, profile_draft_json={},
        )
    )
    db.commit()
    r3 = make_requirement(client, admin_headers, c["id"], "第三个需求")
    assert r3["code"] == "REQ-0248"

    # 缺标题 / 客户不存在 / 归档客户 -> 校验错误
    assert client.post("/api/v1/requirements", json={"customer_id": c["id"], "title": "  "}, headers=admin_headers).status_code == 422
    assert client.post("/api/v1/requirements", json={"customer_id": "no-such", "title": "x"}, headers=admin_headers).status_code == 404
    assert client.post("/api/v1/requirements", json={"customer_id": c["id"], "title": "x"}, headers={"X-Xiaosu-User": "user-viewer"}).status_code == 403
    # 归档客户不能新建需求
    c2 = make_customer(client, admin_headers, 2)
    assert client.post(f"/api/v1/customers/{c2['id']}/archive", json={"reason": "停止合作"}, headers=admin_headers).status_code == 200
    r4 = client.post("/api/v1/requirements", json={"customer_id": c2["id"], "title": "x"}, headers=admin_headers)
    assert r4.status_code == 409 and r4.json()["code"] == "CUSTOMER_ARCHIVED"
    # 工程师/销售可创建需求（按角色权限）
    c3 = make_customer(client, admin_headers, 3)
    r5 = client.post("/api/v1/requirements", json={"customer_id": c3["id"], "title": "工程师需求"}, headers={"X-Xiaosu-User": "user-engineer"})
    assert r5.status_code == 200 and r5.json()["owner_id"] == "user-engineer"
    # Idempotency-Key：相同 key+路径+请求体返回首次响应；不同请求体复用 key -> 409
    body = {"customer_id": c3["id"], "title": "幂等需求"}
    k = "req-idem-key-0001"
    a = client.post("/api/v1/requirements", json=body, headers={**admin_headers, "Idempotency-Key": k})
    b = client.post("/api/v1/requirements", json=body, headers={**admin_headers, "Idempotency-Key": k})
    assert a.status_code == 200 and b.status_code == 200 and a.json()["id"] == b.json()["id"]
    assert b.headers.get("X-Idempotent-Replay") == "true"
    c4 = client.post("/api/v1/requirements", json={**body, "title": "不同内容"}, headers={**admin_headers, "Idempotency-Key": k})
    assert c4.status_code == 409 and c4.json()["code"] == "IDEMPOTENCY_KEY_REUSED"
    db.expire_all()
    assert len(db.scalars(select(Requirement).where(Requirement.title == "幂等需求")).all()) == 1


def test_list_filters_sort_pagination_and_read_roles(client, db, admin_headers, viewer_headers, quality_headers, sales_headers):
    c1 = make_customer(client, admin_headers, 10)
    c2 = make_customer(client, admin_headers, 11)
    r1 = make_requirement(client, admin_headers, c1["id"], "洗衣机门锁支架", "阻燃 V-0 1.5mm")
    r2 = make_requirement(client, admin_headers, c2["id"], "汽车连接器", "耐受温度与振动")
    r3 = make_requirement(client, admin_headers, c1["id"], "小家电外壳", "浅灰外观")
    # 手工设置更新时间/路由/状态/负责人以验证过滤与排序
    db.expire_all()
    rows = {r.id: r for r in db.scalars(select(Requirement)).all()}
    rows[r1["id"]].updated_at = datetime(2025, 1, 1, tzinfo=timezone.utc)
    rows[r2["id"]].updated_at = datetime(2025, 6, 1, tzinfo=timezone.utc)
    rows[r2["id"]].route_code = "R1"
    rows[r2["id"]].status = "clarifying"
    rows[r3["id"]].updated_at = datetime(2025, 12, 1, tzinfo=timezone.utc)
    rows[r1["id"]].owner_id = "user-engineer"
    db.commit()

    r = client.get("/api/v1/requirements", headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["total"] == 3 and d["page"] == 1 and d["page_size"] == 20
    assert [it["id"] for it in d["items"]] == [r3["id"], r2["id"], r1["id"]]  # 默认按 updated_at 倒序
    item = d["items"][0]
    for key in (
        "id", "code", "title", "customer_id", "customer_name", "description", "status", "status_label", "route_code",
        "progress", "current_version", "latest_scheme_id", "current_baseline_version", "owner_id", "owner_name",
        "updated_at", "created_at", "is_demo",
    ):
        assert key in item, key
    assert item["customer_name"] == c1["name"] and item["status_label"] == "草稿"

    # 过滤：customer_id / status / route / owner_id / q
    assert [it["id"] for it in client.get("/api/v1/requirements", params={"customer_id": c1["id"]}, headers=admin_headers).json()["items"]] == [r3["id"], r1["id"]]
    assert [it["id"] for it in client.get("/api/v1/requirements", params={"status": "clarifying"}, headers=admin_headers).json()["items"]] == [r2["id"]]
    assert [it["id"] for it in client.get("/api/v1/requirements", params={"route": "R1"}, headers=admin_headers).json()["items"]] == [r2["id"]]
    assert [it["id"] for it in client.get("/api/v1/requirements", params={"owner_id": "user-engineer"}, headers=admin_headers).json()["items"]] == [r1["id"]]
    # q 匹配标题/描述/编号/客户名，大小写不敏感
    assert [it["id"] for it in client.get("/api/v1/requirements", params={"q": "阻燃"}, headers=admin_headers).json()["items"]] == [r1["id"]]
    assert [it["id"] for it in client.get("/api/v1/requirements", params={"q": "小塑需求测试11"}, headers=admin_headers).json()["items"]] == [r2["id"]]
    assert [it["id"] for it in client.get("/api/v1/requirements", params={"q": r3["code"].lower()}, headers=admin_headers).json()["items"]] == [r3["id"]]
    assert client.get("/api/v1/requirements", params={"q": "无匹配关键词"}, headers=admin_headers).json()["total"] == 0
    # 日期过滤：date_from / date_to（按 updated_at / created_at）
    d_from = client.get("/api/v1/requirements", params={"date_from": "2025-05-01"}, headers=admin_headers).json()
    assert [it["id"] for it in d_from["items"]] == [r3["id"], r2["id"]]
    d_to = client.get("/api/v1/requirements", params={"date_to": "2025-06-01"}, headers=admin_headers).json()
    assert [it["id"] for it in d_to["items"]] == [r2["id"], r1["id"]]
    d_both = client.get("/api/v1/requirements", params={"date_from": "2025-02-01", "date_to": "2025-11-01"}, headers=admin_headers).json()
    assert [it["id"] for it in d_both["items"]] == [r2["id"]]
    # 按 created_at（均为当前时间附近，全部命中）
    d_created = client.get("/api/v1/requirements", params={"date_field": "created_at", "date_from": "2020-01-01"}, headers=admin_headers).json()
    assert d_created["total"] == 3
    # 排序
    assert [it["id"] for it in client.get("/api/v1/requirements", params={"sort": "code"}, headers=admin_headers).json()["items"]] == [r1["id"], r2["id"], r3["id"]]
    assert [it["id"] for it in client.get("/api/v1/requirements", params={"sort": "-updated_at"}, headers=admin_headers).json()["items"]] == [r3["id"], r2["id"], r1["id"]]
    # 分页
    p = client.get("/api/v1/requirements", params={"page": 2, "page_size": 2}, headers=admin_headers).json()
    assert p["total"] == 3 and p["page"] == 2 and p["page_size"] == 2 and len(p["items"]) == 1 and p["items"][0]["id"] == r1["id"]
    # 非法参数
    assert client.get("/api/v1/requirements", params={"date_from": "not-a-date"}, headers=admin_headers).status_code == 422
    assert client.get("/api/v1/requirements", params={"date_field": "title"}, headers=admin_headers).status_code == 422
    assert client.get("/api/v1/requirements", params={"status": "nonsense"}, headers=admin_headers).status_code == 422
    # viewer/quality/sales 均可读（演示租户内不做额外数据范围）
    for headers in (viewer_headers, quality_headers, sales_headers):
        rr = client.get("/api/v1/requirements", headers=headers)
        assert rr.status_code == 200 and rr.json()["total"] == 3


def test_requirement_detail_shape_and_allowed_actions_by_role(client, db, admin_headers, viewer_headers, engineer_headers, quality_headers, sales_headers):
    c = make_customer(client, admin_headers, 20)
    req = make_requirement(client, admin_headers, c["id"], "洗衣机门锁支架", "需要阻燃")
    rid = req["id"]
    d = client.get(f"/api/v1/requirements/{rid}", headers=admin_headers).json()
    # 必含字段
    for key in (
        "id", "code", "title", "description", "customer", "customer_id", "customer_name", "owner_name", "status",
        "status_label", "route_code", "progress", "current_version", "latest_scheme_id", "current_baseline_version",
        "owner_id", "is_demo", "error_message", "created_at", "updated_at", "profile", "baseline", "baselines",
        "gap_questions", "all_gap_questions", "attachments", "messages", "schemes", "image_analysis", "memories",
        "approvals", "allowed_actions",
    ):
        assert key in d, key
    assert d["profile"] == {}
    assert d["baseline"] is None and d["baselines"] == []
    assert d["attachments"] == [] and d["messages"] == [] and d["schemes"] == []
    assert d["image_analysis"] is None and d["memories"] == [] and d["approvals"] == []
    assert d["customer"]["id"] == c["id"] and d["customer"]["uscc_masked"] == c["uscc_masked"]
    assert d["customer"]["uscc"] == c["uscc"]  # admin 可见完整值
    # 新建需求在读取时按信号重算：身份/应用缺口最多 3 个且阻断在前
    gap_ids = [g["id"] for g in d["gap_questions"]]
    assert 1 <= len(gap_ids) <= 3 and "q-identity" in gap_ids
    assert all(g["status"] == "open" for g in d["gap_questions"])
    assert [g["blocking"] for g in d["gap_questions"]] == sorted([g["blocking"] for g in d["gap_questions"]], reverse=True)

    # 各角色 allowed_actions
    a_admin = d["allowed_actions"]
    assert a_admin["can_analyze"] is True and a_admin["can_confirm_g0"] is True
    assert a_admin["can_generate_scheme"] is False and a_admin["can_g1"] is False and a_admin["can_g2"] is False and a_admin["can_feedback"] is False
    eng = client.get(f"/api/v1/requirements/{rid}", headers=engineer_headers).json()
    assert eng["allowed_actions"]["can_analyze"] is True and eng["allowed_actions"]["can_confirm_g0"] is True
    assert eng["allowed_actions"]["can_generate_scheme"] is False
    assert "uscc" not in eng["customer"]  # 非 admin/sales 的嵌入客户仅脱敏
    assert eng["customer"]["uscc_masked"] == c["uscc_masked"]
    assert c["uscc"] not in client.get(f"/api/v1/requirements/{rid}", headers=engineer_headers).text
    viewer = client.get(f"/api/v1/requirements/{rid}", headers=viewer_headers).json()
    assert all(v is False for v in viewer["allowed_actions"].values())
    assert "uscc" not in viewer["customer"]
    assert c["uscc"] not in client.get(f"/api/v1/requirements/{rid}", headers=viewer_headers).text
    qual = client.get(f"/api/v1/requirements/{rid}", headers=quality_headers).json()
    assert qual["allowed_actions"]["can_analyze"] is False and qual["allowed_actions"]["can_confirm_g0"] is False
    assert qual["allowed_actions"]["can_feedback"] is False  # 尚无方案
    sales = client.get(f"/api/v1/requirements/{rid}", headers=sales_headers).json()
    assert sales["allowed_actions"]["can_analyze"] is True and sales["allowed_actions"]["can_confirm_g0"] is True
    assert sales["customer"]["uscc"] == c["uscc"]  # sales 可见完整值
    # 404
    assert client.get("/api/v1/requirements/no-such-id", headers=admin_headers).status_code == 404
    assert client.get(f"/api/v1/requirements/{rid}", headers=viewer_headers).status_code == 200


def test_attachment_upload_all_formats_extraction_qc_and_token_access(client, db, admin_headers, viewer_headers):
    c = make_customer(client, admin_headers, 30)
    req = make_requirement(client, admin_headers, c["id"], "多格式附件需求", "原始描述")
    rid = req["id"]
    png = sharp_png()
    samples = [
        ("需求说明.txt", "客户要求：阻燃 V-0 1.5mm；耐热 85℃ 湿热 1000h".encode("gbk"), "text/plain", "客户要求"),
        ("物性表.csv", "项目,要求\nUL94,V-0\n厚度mm,1.5\n".encode("gb18030"), "text/csv", "UL94"),
        ("需求单.pdf", make_pdf(), "application/pdf", "Requirement: UL94 V-0"),
        ("技术协议.docx", make_docx(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "flame retardant UL94"),
        ("物性清单.xlsx", make_xlsx(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "UL94"),
        ("产品照片.png", png, "image/png", ""),
    ]
    uploaded = {}
    for name, data, mime, expect in samples:
        r = upload(client, admin_headers, rid, name, data, mime)
        assert r.status_code == 200, f"{name}: {r.text}"
        a = r.json()
        uploaded[name] = (a, data)
        assert a["original_name"] == name
        assert a["sha256"] == sha256_bytes(data)
        assert a["size"] == len(data)
        assert a["entity_type"] == "requirement" and a["entity_id"] == rid
        assert a["parse_status"] == "parsed"
        assert a["content_url"].startswith(f"/api/v1/attachments/{a['id']}/content?token=")
        if expect:
            assert expect in a["extracted_text"], (name, a["extracted_text"][:200])
        # 原件内容可通过签名 URL 原样取回（哈希不变）
        rr = client.get(a["content_url"])
        assert rr.status_code == 200 and rr.content == data
        assert rr.headers["content-type"].startswith(mime.split(";")[0])
    # 图片：QC + 归一化派生件 + 原件哈希不变
    img_att, png_bytes = uploaded["产品照片.png"]
    q = img_att["image_quality"]
    assert q["passed"] is True
    for key in ("blur_score", "brightness", "contrast", "overexposed", "underexposed", "clipping_ratio", "warnings"):
        assert key in q
    ia = img_att["image_analysis"]
    assert "brightness_before" in ia["differences"] and "brightness_after" in ia["differences"]
    assert ia["normalized_uri"].startswith("local://") and ia["normalized_mime"] == "image/png"
    assert ia["ocr"]["enabled"] is False
    assert ia["ocr"]["text_length"] == 0
    # OCR 未启用：不猜测图片内容，extracted_text 为空
    assert img_att["extracted_text"] == "" and img_att["ocr_text"] == ""
    # 原始图片字节未被 QC/归一化改写
    assert sha256_bytes(png_bytes) == img_att["sha256"]

    # 详情：附件按上传顺序出现，需求 updated_at 已推进；无敏感越权
    d = client.get(f"/api/v1/requirements/{rid}", headers=admin_headers).json()
    assert [a["original_name"] for a in d["attachments"]] == [s[0] for s in samples]
    assert all(a["content_url"] for a in d["attachments"])
    assert d["image_analysis"] is None  # 仅上传附件不产生以图找品运行
    # 签名 token：无登录可访问；错误/缺失/错配/篡改 -> 403
    url = img_att["content_url"]
    assert client.get(url).status_code == 200
    assert client.get(url.split("?")[0]).status_code == 403
    assert client.get(url.split("token=")[0] + "token=abc.def").status_code == 403
    tampered = url.replace(img_att["id"], req["id"])
    assert client.get(tampered).status_code == 403
    db.expire_all()
    assert len(db.scalars(select(Attachment).where(Attachment.entity_id == rid)).all()) == len(samples)
    evs = db.scalars(select(AuditEvent).where(AuditEvent.action == "requirement.attachment_uploaded")).all()
    assert len(evs) == len(samples)
    assert all(e.object_id == rid for e in evs)
    # 非写权限角色不能上传
    assert upload(client, viewer_headers, rid, "x.txt", b"abc").status_code == 403
    assert upload(client, {"X-Xiaosu-User": "user-quality"}, rid, "x.txt", b"abc").status_code == 403


def test_attachment_rejects_bad_files_and_stores_parse_failures(client, db, admin_headers, monkeypatch):
    import types

    c = make_customer(client, admin_headers, 40)
    req = make_requirement(client, admin_headers, c["id"], "坏文件测试")
    rid = req["id"]
    # 可执行 / 宏 / 不支持类型
    for name, data in (("evil.exe", b"MZ\x90\x00abc"), ("run.bat", b"@echo off"), ("macro.xlsm", b"PK\x03\x04"), ("archive.zip", b"PK\x03\x04")):
        r = upload(client, admin_headers, rid, name, data)
        assert r.status_code == 422 and r.json()["code"] == "UPLOAD_REJECTED", name
        assert any(e["field"] == "file" for e in r.json()["errors"])
    # 空文件
    r = upload(client, admin_headers, rid, "empty.txt", b"")
    assert r.status_code == 422 and r.json()["code"] == "UPLOAD_REJECTED"
    # 超限 -> 413（通过替换服务内 settings 的 upload 上限）
    monkeypatch.setattr(
        "app.services.requirements.get_settings",
        lambda: types.SimpleNamespace(upload_max_mb=1, ocr_enabled=False, secret_key="x", data_dir=None),
    )
    r = upload(client, admin_headers, rid, "big.txt", b"x" * (2 * 1024 * 1024))
    assert r.status_code == 413 and r.json()["code"] == "UPLOAD_REJECTED"
    monkeypatch.undo()

    # 解析失败：附件仍保留，parse_status=error 且带 parse_error，不使整个请求失败
    r = upload(client, admin_headers, rid, "broken.pdf", b"%PDF-1.4 this is not a valid pdf", "application/pdf")
    assert r.status_code == 200, r.text
    bad = r.json()
    assert bad["parse_status"] == "error" and bad["parse_error"] and bad["original_name"] == "broken.pdf"
    assert bad["extracted_text"] == ""
    # 损坏图片同样保留附件并记录错误
    r = upload(client, admin_headers, rid, "broken.png", b"not an image at all", "image/png")
    assert r.status_code == 200
    bi = r.json()
    assert bi["parse_status"] == "error" and "图片解析失败" in bi["parse_error"]
    # 空文本文件可上传但标记 empty，便于前端提示
    r = upload(client, admin_headers, rid, "blank.txt", b"   \n", "text/plain")
    assert r.status_code == 200 and r.json()["parse_status"] == "empty"
    d = client.get(f"/api/v1/requirements/{rid}", headers=admin_headers).json()
    names = [a["original_name"] for a in d["attachments"]]
    assert names == ["broken.pdf", "broken.png", "blank.txt"]
    assert d["attachments"][0]["parse_status"] == "error"
    # 失败件不影响已上传成功件存在
    r = upload(client, admin_headers, rid, "ok.txt", "正常文本".encode("utf-8"), "text/plain")
    assert r.status_code == 200 and r.json()["parse_status"] == "parsed"
    assert len(client.get(f"/api/v1/requirements/{rid}", headers=admin_headers).json()["attachments"]) == 4


def test_versions_and_baseline_endpoints_empty_and_after_g0(client, db, admin_headers):
    c = make_customer(client, admin_headers, 50)
    req = make_requirement(client, admin_headers, c["id"], "测试需求")
    rid = req["id"]
    assert client.get(f"/api/v1/requirements/{rid}/baselines", headers=admin_headers).json() == []
    v = client.get(f"/api/v1/requirements/{rid}/versions", headers=admin_headers).json()
    assert v["baselines"] == [] and v["schemes"] == [] and v["total"] == 0
    # 无 G0 时不允许方案生成（由 allowed_actions 与方案路由共同约束；此处确认状态门禁字段）
    d = client.get(f"/api/v1/requirements/{rid}", headers=admin_headers).json()
    assert d["allowed_actions"]["can_generate_scheme"] is False
    # 以 profile 覆盖补齐身份/应用后 G0
    r = client.post(
        f"/api/v1/requirements/{rid}/baselines",
        json={"confirmed": True, "profile": {"identity": {"material_name": "PA66-GF30"}, "application_tags": ["家电"]}},
        headers=admin_headers,
    )
    assert r.status_code == 200, r.text
    g = r.json()
    assert g["status"] == "baseline_confirmed" and g["progress"] == 40
    base = g["baseline"]
    assert base["version_no"] == 1 and base["version_label"] == "R1" and base["is_current"] is True
    assert base["confirmed_by"] == "user-admin" and base["confirmed_by_name"] == "李工"
    assert base["profile_json"]["identity"]["material_name"] == "PA66-GF30"
    assert base["profile_json"]["application_tags"] == ["家电"]
    assert g["g0_result"]["created"] is True and g["g0_result"]["version_label"] == "R1"
    # GET baselines 返回列表；GET versions 同时含基线与方案
    bl = client.get(f"/api/v1/requirements/{rid}/baselines", headers=admin_headers).json()
    assert isinstance(bl, list) and len(bl) == 1 and bl[0]["id"] == base["id"] and bl[0]["profile_json"]["identity"]["material_name"] == "PA66-GF30"
    v = client.get(f"/api/v1/requirements/{rid}/versions", headers=admin_headers).json()
    assert len(v["baselines"]) == 1 and v["baselines"][0]["version_no"] == 1 and v["schemes"] == []
    assert v["current_baseline_id"] == base["id"] and v["current_scheme_id"] is None
    # 方案摘要形状：直接插入 Scheme 记录验证 versions/详情聚合（方案业务由 schemes 路由实现）
    db.expire_all()
    sch = Scheme(
        tenant_id="tenant_demo", requirement_id=rid, baseline_id=base["id"], version_no=1, status="awaiting_g1",
        route_code="R2", confidence="medium", summary="演示方案", created_by="user-engineer",
    )
    db.add(sch)
    db.flush()
    row = db.get(Requirement, rid)
    row.latest_scheme_id = sch.id
    row.active_scheme_id = sch.id
    row.route_code = "R2"
    db.commit()
    d = client.get(f"/api/v1/requirements/{rid}", headers=admin_headers).json()
    assert len(d["schemes"]) == 1
    s = d["schemes"][0]
    for key in ("id", "version_no", "version_label", "status", "status_label", "route_code", "confidence", "created_at", "sealed_at", "report_generated_at", "is_current"):
        assert key in s
    assert s["version_label"] == "V1" and s["is_current"] is True and s["status_label"] == "待 G1 方向确认"
    assert d["current_scheme_id"] == sch.id and d["latest_scheme_id"] == sch.id
    assert d["current_version"] == "V1" and d["current_baseline_version"] == "R1"
    # allowed_actions：工程师可 G1（awaiting_g1），质量不可 G1；process 可 G1；admin 可 G1
    actions_eng = client.get(f"/api/v1/requirements/{rid}", headers={"X-Xiaosu-User": "user-engineer"}).json()["allowed_actions"]
    assert actions_eng["can_g1"] is True and actions_eng["can_g2"] is False and actions_eng["can_feedback"] is True
    actions_q = client.get(f"/api/v1/requirements/{rid}", headers={"X-Xiaosu-User": "user-quality"}).json()["allowed_actions"]
    assert actions_q["can_g1"] is False and actions_q["can_feedback"] is True
    actions_sales = client.get(f"/api/v1/requirements/{rid}", headers={"X-Xiaosu-User": "user-sales"}).json()["allowed_actions"]
    assert actions_sales["can_g1"] is False and actions_sales["can_feedback"] is True
    # 方案状态更新为 awaiting_g2 后 G2 权限
    db.expire_all()
    sch_row = db.get(Scheme, sch.id)
    sch_row.status = "awaiting_g2"
    db.commit()
    actions_proc = client.get(f"/api/v1/requirements/{rid}", headers={"X-Xiaosu-User": "user-process"}).json()["allowed_actions"]
    assert actions_proc["can_g2"] is True and actions_proc["can_g1"] is False
    # versions 中方案按版本倒序
    db.expire_all()
    db.add(
        Scheme(
            tenant_id="tenant_demo", requirement_id=rid, baseline_id=base["id"], version_no=2, status="draft",
            route_code="R2", confidence="high", summary="第二版", created_by="user-engineer",
        )
    )
    db.commit()
    v = client.get(f"/api/v1/requirements/{rid}/versions", headers=admin_headers).json()
    assert [s["version_no"] for s in v["schemes"]] == [2, 1]
    assert v["current_scheme_id"] == sch.id  # active_scheme_id 指向 V1
