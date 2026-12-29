"""图片质控、归一化与以图找品测试：合成图片、候选阈值、质量门禁、不自动绑定/不改画像。"""
from __future__ import annotations

import io
import math
import types
from datetime import date, timedelta

from PIL import Image, ImageDraw, ImageFilter
from sqlalchemy import select

from app.models import AuditEvent, Customer, ImageMatchRun, Product, Requirement, Scheme
from app.security import make_uscc, sha256_bytes
from app.services import images as image_svc

DISCLAIMER = "相同外观不等于同一牌号；仅待确认线索"


def uscc(n: int) -> str:
    return make_uscc("91330200MA2AB" + f"{n:04d}")


def sharp_image(fill: str = "#C8C8C8", size=(360, 360)) -> Image.Image:
    img = Image.new("RGB", size, "#F0F0F0")
    d = ImageDraw.Draw(img)
    d.rectangle((40, 40, size[0] - 40, size[1] - 40), fill=fill)
    d.line((60, 60, size[0] - 60, size[1] - 60), fill="#202020", width=8)
    d.line((60, size[1] - 60, size[0] - 60, 60), fill="#303030", width=8)
    d.rectangle((90, 90, 150, 120), fill="#111111")
    return img


def png_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def add_product(db, *, grade: str, color: str, tags: list[str], status: str = "published", version_no: int = 1,
                features: list[str] | None = None, valid_to: date | None = None, name: str | None = None):
    p = Product(
        tenant_id="tenant_demo",
        grade_code=grade,
        name=name or f"演示材料 {grade}",
        supplier="小塑演示材料",
        polymer_code="PA66",
        color_hex=color,
        shape_tags_json=tags,
        features_json=features if features is not None else ["阻燃"],
        application_tags_json=[],
        process_methods_json=["注塑"],
        compliance_json=["RoHS"],
        status=status,
        version_no=version_no,
        valid_to=valid_to,
    )
    db.add(p)
    db.commit()
    db.refresh(p)
    return p


def search(client, headers, data: bytes, filename: str = "photo.png", mime: str = "image/png", **form):
    return client.post(
        "/api/v1/products/image-search",
        files={"file": (filename, data, mime)},
        data=form,
        headers=headers,
    )


def make_req(client, headers, n: int = 1):
    c = client.post(
        "/api/v1/customers",
        json={
            "name": f"宁波小塑图片测试{n}有限公司",
            "uscc": uscc(n),
            "contacts": [{"name": "王工", "phone": "13800138000", "is_primary": True}],
        },
        headers=headers,
    )
    assert c.status_code == 200, c.text
    r = client.post("/api/v1/requirements", json={"customer_id": c.json()["id"], "title": "支架外观线索"}, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def test_analyze_image_metrics_sharp_vs_blurry_overexposed():
    sharp = sharp_image()
    sharp_data = png_bytes(sharp)
    info = image_svc.analyze_image(sharp_data, "sharp.png")
    q = info["quality"]
    for key in ("blur_score", "brightness", "contrast", "overexposed", "underexposed", "clipping_ratio", "warnings", "passed", "severe_issues"):
        assert key in q
    assert q["passed"] is True and q["severe_issues"] == []
    assert q["blur_score"] > 200 and 180 < q["brightness"] < 230 and q["contrast"] > 20
    assert q["overexposed"] is False and q["underexposed"] is False and q["clipping_ratio"] < 0.05
    # 归一化派生件：PNG、只读派生（不等于原件字节），记录前后差异与处理参数
    assert info["normalized_mime"] == "image/png" and info["normalized_bytes"].startswith(b"\x89PNG")
    assert info["normalized_bytes"] != sharp_data
    diff = info["differences"]
    for key in ("brightness_before", "brightness_after", "contrast_before", "contrast_after", "mean_rgb_before", "mean_rgb_after", "white_balance_gains_rgb", "operations", "note"):
        assert key in diff
    assert len(diff["white_balance_gains_rgb"]) == 3
    assert "gray_world_white_balance" in diff["operations"] and "disclaimer" not in diff
    # 模糊图：Laplacian 方差显著降低，质量不通过并给出补拍建议（不得据此给高置信候选）
    blurry_data = png_bytes(sharp.filter(ImageFilter.GaussianBlur(10)))
    bi = image_svc.analyze_image(blurry_data, "blurry.png")
    bq = bi["quality"]
    assert bq["passed"] is False
    assert bq["blur_score"] < q["blur_score"] / 10
    assert "模糊" in bq["severe_issues"]
    assert any("补拍" in w for w in bq["warnings"])
    # 过曝图（近纯白）：过曝告警、不通过
    oq = image_svc.analyze_image(png_bytes(Image.new("RGB", (360, 360), "#FFFFFF")), "white.png")["quality"]
    assert oq["overexposed"] is True and oq["passed"] is False and oq["clipping_ratio"] > 0.9
    assert any("过曝" in w for w in oq["warnings"])
    # 欠曝图（近纯黑）：欠曝告警、不通过
    uq = image_svc.analyze_image(png_bytes(Image.new("RGB", (360, 360), "#0A0A0A")), "dark.png")["quality"]
    assert uq["underexposed"] is True and uq["passed"] is False
    assert any("欠曝" in w for w in uq["warnings"])
    # 纯色图无法评估清晰度：不误报严重模糊，但提示低细节（不推断材质）
    sq = image_svc.analyze_image(png_bytes(Image.new("RGB", (360, 360), "#C8C8C8")), "solid.png")["quality"]
    assert sq["low_detail"] is True and sq["passed"] is True
    assert any("细节" in w for w in sq["warnings"])
    # 损坏图片 -> ValueError（由路由转为 422）
    try:
        image_svc.analyze_image(b"not an image", "bad.png")
    except ValueError as exc:
        assert "无法解析" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("损坏图片应抛出 ValueError")


def test_image_search_returns_ranked_candidates_and_never_auto_binds(client, db, admin_headers, viewer_headers):
    a = add_product(db, grade="PA66-GF30-A", color="#C8C8C8", tags=["方形", "支架"], features=["阻燃", "高强度"], version_no=3)
    b = add_product(db, grade="PA66-GF30-B", color="#101010", tags=["长条"], features=[])
    draft = add_product(db, grade="PA66-GF30-DRAFT", color="#C8C8C8", tags=["方形"], status="draft", version_no=1)
    expired = add_product(db, grade="PA66-GF30-EXP", color="#C8C8C8", tags=["方形"], valid_to=date.today() - timedelta(days=1))
    req = make_req(client, admin_headers, 1)
    rid = req["id"]
    before_product = (a.updated_at, a.version_no, len(db.scalars(select(Product)).all()))
    data = png_bytes(sharp_image())
    r = search(client, admin_headers, data, requirement_id=rid)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["disclaimer"] == DISCLAIMER
    assert d["requirement_id"] == rid and d["run_id"] and d["attachment_id"]
    assert d["quality"]["passed"] is True
    assert d["normalized"]["mime"] == "image/png"
    assert d["normalized"]["differences"]["brightness_before"] > 0
    assert isinstance(d["candidates"], list) and len(d["candidates"]) == 1
    c = d["candidates"][0]
    assert c["rank"] == 1 and c["product_id"] == a.id
    assert c["grade_code"] == "PA66-GF30-A" and c["supplier"] == "小塑演示材料" and c["polymer_code"] == "PA66"
    assert 0.9 <= c["similarity"] <= 1.0
    assert c["confidence"] == "high" and 0 < c["color_score"] <= 1
    assert c["evidence_version"] == 3 and c["reference_image_url"] == f"/api/v1/products/{a.id}/image"
    assert c["note"] == DISCLAIMER and c["status"] == "pending_confirmation"
    assert any("参考色" in f or "主色" in f for f in c["hit_features"])
    assert any("结构" in f for f in c["hit_features"])
    assert any("材质" in f or "材料" in f for f in c["differences"])
    assert "待确认" in d["message"] and "不会自动写入" in d["message"]
    assert d["threshold"] == 0.35
    # 草稿/过期产品不作为候选；低分产品被阈值过滤
    ids = [x["product_id"] for x in d["candidates"]]
    assert b.id not in ids and draft.id not in ids and expired.id not in ids

    # 运行记录与附件：保存原件哈希与归一化派生；不修改产品、不改需求画像
    db.expire_all()
    run = db.scalars(select(ImageMatchRun).where(ImageMatchRun.id == d["run_id"])).one()
    assert run.requirement_id == rid and run.engine == "local-color-structure"
    assert run.normalized_uri.startswith("local://") and run.candidates_json[0]["product_id"] == a.id
    assert run.quality_json["quality"]["passed"] is True and run.attachment_id == d["attachment_id"]
    from app.models import Attachment

    att = db.get(Attachment, d["attachment_id"])
    assert att.entity_type == "image_search" and att.kind == "image_search" and att.sha256 == sha256_bytes(data)
    assert att.image_quality_json["normalized_uri"].startswith("local://")
    # 原件哈希不变：content_url 返回上传原始字节（不是归一化派生图）
    rr = client.get(d["content_url"])
    assert rr.status_code == 200 and rr.content == data and sha256_bytes(rr.content) == att.sha256
    # 产品未被修改
    db.expire_all()
    a2 = db.get(Product, a.id)
    assert (a2.updated_at, a2.version_no, len(db.scalars(select(Product)).all())) == before_product
    # 需求画像未被自动写入（无牌号/基体/性能结论），状态仍为 received，无方案/基线
    req_after = client.get(f"/api/v1/requirements/{rid}", headers=admin_headers).json()
    assert req_after["profile"] == {} and req_after["status"] == "received"
    assert req_after["baseline"] is None and req_after["schemes"] == []
    assert "PA66" not in str(req_after["profile"])
    ia = req_after["image_analysis"]
    assert isinstance(ia, list) and len(ia) == 1
    assert ia[0]["run_id"] == d["run_id"] and ia[0]["status"] == "pending_confirmation"
    assert ia[0]["candidates"][0]["product_id"] == a.id and ia[0]["disclaimer"] == DISCLAIMER
    assert ia[0]["content_url"] == d["content_url"]
    # 审计：记录运行与候选，但 auto_bound=False
    ev = db.scalars(select(AuditEvent).where(AuditEvent.action == "product.image_search")).one()
    assert ev.detail_json["auto_bound"] is False and ev.detail_json["profile_modified"] is False
    assert ev.detail_json["candidate_product_ids"] == [a.id]

    # 任意已认证角色可调用（viewer）；仍不写产品/画像
    r2 = search(client, viewer_headers, data, filename="another.png")
    assert r2.status_code == 200 and r2.json()["candidates"] and r2.json()["requirement_id"] is None
    # 未传 requirement_id 时不影响任何需求
    assert client.get(f"/api/v1/requirements/{rid}", headers=admin_headers).json()["image_analysis"][0]["run_id"] == d["run_id"]


def test_severe_quality_returns_no_candidates_and_message(client, db, admin_headers):
    add_product(db, grade="PA66-GF30-A", color="#C8C8C8", tags=["方形", "支架"], features=["阻燃", "高强度"], version_no=2)
    req = make_req(client, admin_headers, 2)
    rid = req["id"]
    # 严重模糊：不得给出候选/高置信
    blurry = png_bytes(sharp_image().filter(ImageFilter.GaussianBlur(10)))
    r = search(client, admin_headers, blurry, requirement_id=rid)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["quality"]["passed"] is False and "模糊" in d["quality"]["severe_issues"]
    assert d["candidates"] == []
    assert "质量不足" in d["message"] and "补拍" in d["message"]
    assert d["disclaimer"] == DISCLAIMER
    # 严重过曝：同样不返回候选
    over = png_bytes(Image.new("RGB", (360, 360), "#FFFFFF"))
    r = search(client, admin_headers, over, requirement_id=rid, filename="over.png")
    d2 = r.json()
    assert d2["quality"]["passed"] is False and d2["quality"]["overexposed"] is True
    assert d2["candidates"] == [] and "过曝" in "、".join(d2["quality"]["severe_issues"])
    assert "补拍" in d2["message"]
    # 运行仍被记录，但候选为空；需求画像未被写入
    db.expire_all()
    runs = db.scalars(select(ImageMatchRun).where(ImageMatchRun.requirement_id == rid)).all()
    assert len(runs) == 2 and all(x.candidates_json == [] for x in runs)
    req_after = client.get(f"/api/v1/requirements/{rid}", headers=admin_headers).json()
    assert req_after["profile"] == {} and req_after["status"] == "received" and req_after["schemes"] == []


def test_image_search_with_no_products_and_bad_inputs(client, db, admin_headers, monkeypatch):
    req = make_req(client, admin_headers, 3)
    data = png_bytes(sharp_image())
    # 无产品数据：空候选 + 明确说明，不报错
    r = search(client, admin_headers, data, requirement_id=req["id"])
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["candidates"] == [] and d["disclaimer"] == DISCLAIMER
    assert "未找到" in d["message"] and "阈值" in d["message"]
    db.expire_all()
    assert len(db.scalars(select(ImageMatchRun)).all()) == 1
    # 不支持的类型 / 空文件 / 损坏图片 / 不存在需求
    r = search(client, admin_headers, b"GIF89a", filename="anim.gif", mime="image/gif")
    assert r.status_code == 422 and r.json()["code"] == "UPLOAD_REJECTED"
    r = search(client, admin_headers, b"hello", filename="note.txt", mime="text/plain")
    assert r.status_code == 422 and r.json()["code"] == "UPLOAD_REJECTED"
    r = search(client, admin_headers, b"", filename="empty.png", mime="image/png")
    assert r.status_code == 422 and r.json()["code"] == "UPLOAD_REJECTED"
    r = search(client, admin_headers, b"not an image", filename="broken.png", mime="image/png")
    assert r.status_code == 422 and r.json()["code"] == "UPLOAD_REJECTED"
    assert any(e["field"] == "file" for e in r.json()["errors"])
    r = search(client, admin_headers, data, requirement_id="no-such-requirement")
    assert r.status_code == 404
    # 缺少 file -> FastAPI 422
    r = client.post("/api/v1/products/image-search", data={}, headers=admin_headers)
    assert r.status_code == 422
    # 超限 -> 413（替换 images 服务中的 settings 上限）
    monkeypatch.setattr(
        "app.services.images.get_settings",
        lambda: types.SimpleNamespace(upload_max_mb=1, ocr_enabled=False, secret_key="x", data_dir=None),
    )
    r = search(client, admin_headers, data[: 2 * 1024 * 1024] + b"\x00" * (2 * 1024 * 1024), filename="big.png", mime="image/png")
    assert r.status_code in (413, 422)  # 超大字节若先被解码失败也必须是明确拒绝
    if r.status_code == 422:
        # 构造一个合法但超过 1MB 的 PNG
        big = Image.new("RGB", (1600, 1600), "#C8C8C8")
        ImageDraw.Draw(big).rectangle((100, 100, 1500, 1500), fill="#808080")
        big_data = png_bytes(big)
        assert len(big_data) > 1024 * 1024  # 若压缩后仍超限
        r = search(client, admin_headers, big_data, filename="big2.png", mime="image/png")
        assert r.status_code == 413 and r.json()["code"] == "UPLOAD_REJECTED"
    else:
        assert r.json()["code"] == "UPLOAD_REJECTED"
    monkeypatch.undo()
    # 失败请求不产生运行记录或附件；成功运行仅 1 条
    db.expire_all()
    assert len(db.scalars(select(ImageMatchRun)).all()) == 1
    assert len(db.scalars(select(Requirement)).all()) == 1
    assert len(db.scalars(select(Scheme)).all()) == 0
    assert len(db.scalars(select(Customer)).all()) == 1
