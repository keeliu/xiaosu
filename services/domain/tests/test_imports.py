"""批量导入测试：模板/预检/提交、同步与异步任务、去重合规、回执与任务控制。"""
from __future__ import annotations

import csv
import io
import time
import uuid
from dataclasses import replace
from pathlib import Path

import pytest
from openpyxl import Workbook, load_workbook
from sqlalchemy import func, select

from app.config import get_settings
from app.db import get_session_factory
from app.importing import templates
from app.models import (
    AuditEvent,
    FormulaComponent,
    FormulaVersion,
    ImportJob,
    ImportRow,
    KnowledgeAsset,
    KnowledgeChunk,
    Notification,
    ProcessWindow,
    Product,
    PropertyValue,
)
from app.services import imports as import_service

ENGINEER = {"X-Xiaosu-User": "user-engineer"}
ADMIN = {"X-Xiaosu-User": "user-admin"}
VIEWER = {"X-Xiaosu-User": "user-viewer"}
SALES = {"X-Xiaosu-User": "user-sales"}
QUALITY = {"X-Xiaosu-User": "user-quality"}
KNOWLEDGE = {"X-Xiaosu-User": "user-knowledge"}
TERMINAL = {"succeeded", "partial", "failed", "cancelled"}

PRODUCT_HEADERS = templates.TEMPLATE_HEADERS["product"]
PROPERTY_HEADERS = templates.TEMPLATE_HEADERS["property"]
FORMULA_HEADERS = templates.TEMPLATE_HEADERS["formula"]
PROCESS_HEADERS = templates.TEMPLATE_HEADERS["process"]
PATENT_HEADERS = templates.TEMPLATE_HEADERS["patent"]
LITERATURE_HEADERS = templates.TEMPLATE_HEADERS["literature"]
SAMPLES = Path(__file__).resolve().parents[3] / "data" / "demo" / "samples"


# ---------------------------------------------------------------- 辅助
def session():
    return get_session_factory()()


def all_rows(model, **filters):
    s = session()
    try:
        q = select(model)
        for key, value in filters.items():
            q = q.where(getattr(model, key) == value)
        return list(s.scalars(q).all())
    finally:
        s.close()


def count(model, **filters) -> int:
    s = session()
    try:
        q = select(func.count()).select_from(model)
        for key, value in filters.items():
            if key.endswith("__like"):
                q = q.where(getattr(model, key[: -len("__like")]).like(value))
            else:
                q = q.where(getattr(model, key) == value)
        return int(s.scalar(q) or 0)
    finally:
        s.close()


def row_for(kind: str, **values) -> list:
    return [values.get(header, "") for header in templates.TEMPLATE_HEADERS[kind]]


def product_row(
    supplier="万华化学",
    grade="PA66-GF30",
    name="阻燃增强尼龙 PA66-GF30",
    polymer="PA66",
    color="本色",
    apps="家电;汽车",
    methods="注塑;挤出",
    compliance="RoHS;REACH",
    cost_min="18.5",
    cost_max="22",
    shape="颗粒",
    category="工程塑料",
    reinforcement="GF30",
):
    return [
        supplier, grade, name, polymer, color, category, reinforcement, apps, methods,
        compliance, cost_min, cost_max, shape,
    ]


def csv_bytes(rows, headers, encoding="utf-8-sig") -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    writer.writerows(rows)
    text = buf.getvalue()
    if encoding == "utf-8-sig":
        return ("\ufeff" + text).encode("utf-8")
    return text.encode(encoding)


def xlsx_bytes(rows, headers) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "数据"
    ws.append(headers)
    for row in rows:
        ws.append(row)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def precheck(client, kind, rows, headers, *, filename="data.csv", user=ENGINEER, raw=None):
    content = raw if raw is not None else csv_bytes(rows, headers)
    return client.post(
        "/api/v1/imports/precheck",
        data={"kind": kind},
        files={"file": (filename, content, "application/octet-stream")},
        headers=user,
    )


def commit(client, job_id, payload=None, *, user=ENGINEER, extra_headers=None):
    headers = {**user, **(extra_headers or {})}
    return client.post(f"/api/v1/imports/{job_id}/commit", json=payload if payload is not None else {}, headers=headers)


def wait_job(client, job_id, timeout=15.0, user=ENGINEER):
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        response = client.get(f"/api/v1/imports/{job_id}", headers=user)
        assert response.status_code == 200, response.text
        last = response.json()
        if last["status"] in TERMINAL and last.get("finished_at"):
            return last
        time.sleep(0.02)
    raise AssertionError(f"导入任务未在 {timeout}s 内结束：{last}")


def wait_until(predicate, timeout=5.0, interval=0.02):
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        last = predicate()
        if last:
            return last
        time.sleep(interval)
    raise AssertionError(f"等待条件超时（last={last}）")


def wait_processed(client, job_id, minimum=1, timeout=8.0):
    def _check():
        response = client.get(f"/api/v1/imports/{job_id}", headers=ENGINEER)
        assert response.status_code == 200, response.text
        body = response.json()
        if body["status"] in TERMINAL:
            return body
        if body["status"] == "running" and body["processed_rows"] >= minimum:
            return body
        return None

    return wait_until(_check, timeout=timeout)


def seed_product(*, grade="PA66-GF30", supplier="万华化学", color="本色", polymer="PA66", name="基础产品", status="draft"):
    product_id = f"prod-{uuid.uuid4().hex[:8]}"
    s = session()
    try:
        s.add(Product(
            id=product_id, tenant_id="tenant_demo", grade_code=grade, name=name, supplier=supplier,
            polymer_code=polymer, color=color, status=status, version_no=1, is_demo=False,
        ))
        s.commit()
        return product_id
    finally:
        s.close()


def import_sync(client, kind, rows, headers, *, policy="skip", mapping=None, extra_headers=None):
    response = precheck(client, kind, rows, headers)
    assert response.status_code == 200, response.text
    job_id = response.json()["id"]
    payload = {"dedupe_policy": policy, "mode": "sync"}
    if mapping is not None:
        payload["mapping"] = mapping
    response = commit(client, job_id, payload, extra_headers=extra_headers)
    assert response.status_code == 200, response.text
    return response.json()


def patch_settings(monkeypatch, **overrides):
    patched = replace(get_settings(), **overrides)
    monkeypatch.setattr(import_service, "get_settings", lambda: patched)
    return patched


# ---------------------------------------------------------------- 模板
def test_templates_csv_xlsx_and_kind_validation(client):
    response = client.get("/api/v1/imports/template/product", headers=VIEWER)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert 'filename="import-template-product.csv"' in response.headers["content-disposition"]
    assert response.content.startswith(b"\xef\xbb\xbf")
    assert response.content.decode("utf-8-sig").strip().splitlines() == [",".join(PRODUCT_HEADERS)]

    response = client.get("/api/v1/imports/template/property?format=xlsx", headers=VIEWER)
    assert response.status_code == 200
    assert "spreadsheetml" in response.headers["content-type"]
    assert 'filename="import-template-property.xlsx"' in response.headers["content-disposition"]
    wb = load_workbook(io.BytesIO(response.content), read_only=True)
    ws = wb[wb.sheetnames[0]]
    rows = list(ws.iter_rows(values_only=True))
    assert list(rows[0]) == PROPERTY_HEADERS
    assert len(rows) == 1  # 仅表头，无示例数据行
    wb.close()

    for kind, headers in templates.TEMPLATE_HEADERS.items():
        rr = client.get(f"/api/v1/imports/template/{kind}", headers=VIEWER)
        assert rr.status_code == 200, kind
        assert rr.content.decode("utf-8-sig").strip().splitlines() == [",".join(headers)]

    rr = client.get("/api/v1/imports/template/unknown", headers=VIEWER)
    assert rr.status_code == 422 and rr.json()["code"] == "IMPORT_KIND_INVALID"
    rr = client.get("/api/v1/imports/template/product?format=pdf", headers=VIEWER)
    assert rr.status_code == 422 and rr.json()["code"] == "IMPORT_FORMAT_INVALID"


# ---------------------------------------------------------------- 预检
def test_precheck_product_csv_and_no_master_data_write(client):
    rows = [product_row(grade="PA66-GF30", name="阻燃增强尼龙 A"), product_row(grade="PA66-GF15", name="阻燃增强尼龙 B")]
    response = precheck(client, "product", rows, PRODUCT_HEADERS)
    assert response.status_code == 200, response.text
    body = response.json()
    job_id = body["id"]
    assert body["status"] == "precheck" and body["status_label"]
    assert body["kind"] == "product" and body["kind_label"] == "产品资料"
    assert body["row_count"] == 2 and body["size"] > 0
    assert body["mapping_json"] == {} and body["progress"] == 0
    assert body["requested_by"] == "user-engineer" and body["requested_by_name"] == "王工"
    assert body["can_cancel"] is True and body["can_pause"] is False and body["can_resume"] is False
    assert body["receipt_available"] is False

    pre = body["precheck"]
    assert pre["columns"] == PRODUCT_HEADERS
    assert pre["row_count"] == 2 and len(pre["sample_rows"]) == 2
    assert pre["sample_rows"][0]["supplier"] == "万华化学"
    assert pre["sample_rows"][0]["application_tags"] == "家电;汽车"
    assert pre["sample_rows"][0]["cost_min"] == "18.5"
    assert pre["thresholds"] == {"max_rows": 500, "max_bytes": 5 * 1024 * 1024}
    assert pre["async_recommended"] is False
    assert pre["suggested_mapping"] == {header: header for header in PRODUCT_HEADERS}
    assert pre["missing_required_columns"] == []
    assert pre["warnings"] == [] and pre["warning_count"] == 0
    assert pre["kind"] == "product" and pre["kind_label"] == "产品资料"
    assert pre["required_columns"][:5] == ["supplier", "grade_code", "name", "polymer_code", "color"]
    assert pre["format"] == "csv"
    assert pre["dedupe_preview"] == {
        "total": 2, "created": 2, "updated": 0, "duplicate": 0,
        "pending_confirmation": 0, "compliance_failed": 0, "errors": 0,
    }

    # 预检不写主数据与行结果
    assert count(Product) == 0 and count(ImportRow) == 0
    s = session()
    try:
        job = s.get(ImportJob, job_id)
        assert job is not None and job.status == "precheck"
        assert job.file_uri.startswith("local://imports/")
        assert job.file_hash and len(job.file_hash) == 64
        assert job.original_name == "data.csv"
        audits = list(s.scalars(select(AuditEvent).where(AuditEvent.action == "import.precheck", AuditEvent.object_id == job_id)).all())
        assert len(audits) == 1
    finally:
        s.close()


def test_precheck_rejects_bad_files_and_limits(client, monkeypatch):
    # 不支持的扩展名：不创建任务
    response = precheck(client, "product", [], PRODUCT_HEADERS, filename="data.txt", raw=b"a,b\n1,2\n")
    assert response.status_code == 422 and response.json()["code"] == "IMPORT_FORMAT_INVALID"
    assert count(ImportJob) == 0
    # 内容与扩展名不符（xlsx 伪装 csv）
    real_xlsx = xlsx_bytes([product_row()], PRODUCT_HEADERS)
    response = precheck(client, "product", [], PRODUCT_HEADERS, filename="xlsx-as.csv", raw=real_xlsx)
    assert response.status_code == 422 and response.json()["code"] == "IMPORT_FORMAT_INVALID"
    # 非 zip 内容伪装 xlsx
    response = precheck(client, "product", [], PRODUCT_HEADERS, filename="bad.xlsx", raw=b"not-a-zip")
    assert response.status_code == 422 and response.json()["code"] == "IMPORT_FORMAT_INVALID"
    # 非 OLE 内容伪装 xls
    response = precheck(client, "product", [], PRODUCT_HEADERS, filename="bad.xls", raw=b"not-an-ole-file")
    assert response.status_code == 422 and response.json()["code"] == "IMPORT_FORMAT_INVALID"
    # 二进制内容伪装 csv
    response = precheck(client, "product", [], PRODUCT_HEADERS, filename="bin.csv", raw=b"a,b\n1,\x00\x01\x02\n")
    assert response.status_code == 422 and response.json()["code"] == "IMPORT_PARSE_FAILED"
    # 仅表头
    response = precheck(client, "product", [], PRODUCT_HEADERS, filename="empty.csv")
    assert response.status_code == 422 and response.json()["code"] == "IMPORT_PARSE_FAILED"
    # 空列名 / 重复列名
    response = precheck(client, "product", [], PRODUCT_HEADERS, filename="emptycol.csv", raw="supplier,,name\nA,B,C\n".encode("utf-8"))
    assert response.status_code == 422 and response.json()["code"] == "IMPORT_PARSE_FAILED"
    response = precheck(client, "product", [], PRODUCT_HEADERS, filename="dupcol.csv", raw="supplier,supplier\nA,B\n".encode("utf-8"))
    assert response.status_code == 422 and response.json()["code"] == "IMPORT_PARSE_FAILED"
    assert count(ImportJob) == 0

    # 行数上限（可按配置调整）
    patch_settings(monkeypatch, import_max_rows=2)
    response = precheck(client, "product", [product_row(grade=f"LIMIT-{i}") for i in range(3)], PRODUCT_HEADERS)
    assert response.status_code == 422 and response.json()["code"] == "IMPORT_LIMIT_EXCEEDED"
    assert count(ImportJob) == 0
    monkeypatch.undo()

    # 文件大小上限
    patch_settings(monkeypatch, upload_max_mb=0)
    response = precheck(client, "product", [product_row()], PRODUCT_HEADERS)
    assert response.status_code == 413 and response.json()["code"] == "IMPORT_FILE_TOO_LARGE"
    assert count(ImportJob) == 0


def test_mapping_validation_aliases_and_commit_permissions(client):
    # 中文别名表头自动映射
    cn_headers = ["供应商", "牌号", "产品名称", "基体", "颜色", "材料类别", "增强或填料", "典型应用", "加工方法", "合规", "最低成本", "最高成本", "形状规格"]
    cn_row = ["万华化学", "CN-ALIAS-1", "中文表头产品", "PA66", "本色", "工程塑料", "GF30", "家电；汽车", "注塑|挤出", "RoHS，REACH", "19.5", "23.5", "颗粒"]
    response = precheck(client, "product", [cn_row], cn_headers)
    assert response.status_code == 200, response.text
    body = response.json()
    effective = {"供应商": "supplier", "牌号": "grade_code", "产品名称": "name", "基体": "polymer_code", "颜色": "color"}
    suggested = body["precheck"]["suggested_mapping"]
    assert {raw: suggested[raw] for raw in effective} == effective
    assert suggested["典型应用"] == "application_tags"
    assert suggested["形状规格"] == "shape_tags"
    # 仅映射 5 个必填列也可以通过预检（其余列忽略）
    assert body["precheck"]["missing_required_columns"] == []
    job_id = body["id"]
    # 非发起人（knowledge_admin 有 imports.write）不能提交他人预检任务；管理员可以
    denied = commit(client, job_id, {"mode": "sync"}, user=KNOWLEDGE)
    assert denied.status_code == 403 and denied.json()["code"] == "FORBIDDEN"
    ok = commit(client, job_id, {"mode": "sync"}, user=ADMIN)
    assert ok.status_code == 200, ok.text
    assert ok.json()["status"] == "succeeded"
    products = all_rows(Product, grade_code="CN-ALIAS-1")
    assert len(products) == 1
    assert products[0].name == "中文表头产品" and products[0].application_tags_json == ["家电", "汽车"]
    assert products[0].process_methods_json == ["注塑", "挤出"] and products[0].compliance_json == ["RoHS", "REACH"]
    assert float(products[0].cost_min) == 19.5

    # 自定义映射只覆盖 5 个必填列也可提交成功（未映射列取默认值）
    partial_row = list(cn_row)
    partial_row[1] = "CN-PARTIAL-1"
    response = precheck(client, "product", [partial_row], cn_headers)
    partial_job = response.json()["id"]
    r = commit(client, partial_job, {"mode": "sync", "mapping": effective})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "succeeded" and r.json()["mapping_json"] == effective
    partial_product = all_rows(Product, grade_code="CN-PARTIAL-1")[0]
    assert partial_product.material_category == "工程塑料" and partial_product.application_tags_json == []

    # 缺少必填列：预检提示；提交 422 IMPORT_MAPPING_INVALID；任务保持 precheck
    missing_headers = ["supplier", "grade_code", "name", "polymer_code"]
    response = precheck(client, "product", [["A", "G-1", "N", "PA66"]], missing_headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["precheck"]["missing_required_columns"] == ["color"]
    codes = {(w["column"], w["code"]) for w in body["precheck"]["warnings"]}
    assert ("color", "MISSING_REQUIRED_COLUMN") in codes
    job_id = body["id"]
    r = commit(client, job_id, {"mode": "sync"})
    assert r.status_code == 422 and r.json()["code"] == "IMPORT_MAPPING_INVALID"
    fields = {e["field"] for e in r.json()["errors"]}
    assert "color" in fields
    s = session()
    try:
        assert s.get(ImportJob, job_id).status == "precheck"
    finally:
        s.close()
    assert count(Product, grade_code="G-1") == 0

    # 错误映射：源列不存在 / 目标列非法 / 同一标准列重复
    response = precheck(client, "product", [product_row(grade="MAP-1")], PRODUCT_HEADERS)
    job_id = response.json()["id"]
    for bad_mapping, expected_field in (
        ({"supplier": "supplier"}, None),
        ({"nope": "supplier"}, "mapping"),
        ({"supplier": "not_a_column"}, "mapping"),
        ({"supplier": "name", "grade_code": "name"}, "name"),
    ):
        r = commit(client, job_id, {"mode": "sync", "mapping": bad_mapping})
        assert r.status_code == 422 and r.json()["code"] == "IMPORT_MAPPING_INVALID", bad_mapping
        fields = {e["field"] for e in r.json()["errors"]}
        if expected_field:
            assert expected_field in fields, (bad_mapping, fields)
        elif bad_mapping == {"supplier": "supplier"}:
            assert {"grade_code", "name", "polymer_code", "color"} <= fields

    # 非法去重策略 / 执行模式
    r = commit(client, job_id, {"dedupe_policy": "destroy", "mode": "sync"})
    assert r.status_code == 422 and r.json()["code"] == "IMPORT_DEDUPE_POLICY_INVALID"
    r = commit(client, job_id, {"mode": "turbo"})
    assert r.status_code == 422 and r.json()["code"] == "IMPORT_MODE_INVALID"

    # 合法自定义映射提交成功
    mapping = {header: header for header in PRODUCT_HEADERS}
    r = commit(client, job_id, {"mode": "sync", "mapping": mapping})
    assert r.status_code == 200 and r.json()["status"] == "succeeded"
    assert r.json()["mapping_json"] == mapping
    assert count(Product, grade_code="MAP-1") == 1


# ---------------------------------------------------------------- 产品同步导入
def test_sync_product_import_creates_draft_and_skips_duplicates(client):
    rows = [
        product_row(grade="PA66-GF30", name="阻燃增强尼龙 A"),
        product_row(grade="PA66-GF15", name="阻燃增强尼龙 B", color="黑色", apps="汽车|电子"),
    ]
    response = precheck(client, "product", rows, PRODUCT_HEADERS)
    assert response.status_code == 200, response.text
    job_id = response.json()["id"]
    response = commit(client, job_id, {"dedupe_policy": "skip", "mode": "sync"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "succeeded", body
    assert body["progress"] == 100 and body["processed_rows"] == 2 and body["row_count"] == 2
    assert body["stats"]["total"] == 2 and body["stats"]["created"] == 2 and body["stats"]["duplicate"] == 0
    assert body["stats"]["success"] == 2 and body["row_counts_by_status"]["created"] == 2
    assert body["receipt_available"] is True and body["can_retry"] is False and body["can_cancel"] is False
    assert body["finished_at"] and body["started_at"] and body["elapsed_ms"] >= 0
    assert body["dedupe_policy"] == "skip" and len(body["mapping_json"]) == len(PRODUCT_HEADERS)
    assert body["error_code"] == "" and body["error_message"] == ""

    products = all_rows(Product)
    assert len(products) == 2
    by_grade = {p.grade_code: p for p in products}
    p = by_grade["PA66-GF30"]
    assert p.status == "draft" and p.is_demo is False and p.source_asset_id is None and p.created_by == "user-engineer"
    assert p.application_tags_json == ["家电", "汽车"] and p.process_methods_json == ["注塑", "挤出"]
    assert p.compliance_json == ["RoHS", "REACH"] and p.shape_tags_json == ["颗粒"]
    assert float(p.cost_min) == 18.5 and float(p.cost_max) == 22.0
    p2 = by_grade["PA66-GF15"]
    assert p2.color == "黑色" and p2.application_tags_json == ["汽车", "电子"]

    rr = client.get(f"/api/v1/imports/{job_id}/rows", headers=ENGINEER)
    assert rr.status_code == 200
    rows_body = rr.json()
    assert rows_body["total"] == 2 and rows_body["page"] == 1 and rows_body["page_size"] == 20
    assert [item["row_no"] for item in rows_body["items"]] == [2, 3]
    assert {item["status"] for item in rows_body["items"]} == {"created"}
    assert {item["target_id"] for item in rows_body["items"]} == {p.id, p2.id}
    assert rows_body["items"][0]["raw_json"]["supplier"] == "万华化学"
    assert rows_body["items"][0]["normalized_json"]["application_tags"] == ["家电", "汽车"]

    # 重复导入同一文件：同键同值 -> duplicate，不重复写入
    response = precheck(client, "product", rows, PRODUCT_HEADERS)
    job2 = response.json()["id"]
    body2 = commit(client, job2, {"dedupe_policy": "skip", "mode": "sync"}).json()
    assert body2["status"] == "succeeded"
    assert body2["stats"]["created"] == 0 and body2["stats"]["duplicate"] == 2
    assert count(Product) == 2
    rows2 = client.get(f"/api/v1/imports/{job2}/rows", headers=ENGINEER).json()["items"]
    assert {row["status"] for row in rows2} == {"duplicate"}
    assert {row["duplicate_of"] for row in rows2} == {p.id, p2.id}

    # 完成通知与审计
    s = session()
    try:
        notes = list(s.scalars(select(Notification).where(Notification.link == f"/master-data?import={job_id}")).all())
        assert len(notes) == 1 and notes[0].category == "import" and notes[0].user_id == "user-engineer"
        assert s.scalar(select(func.count()).select_from(AuditEvent).where(AuditEvent.action == "import.complete", AuditEvent.object_id == job_id)) == 1
        assert s.scalar(select(func.count()).select_from(AuditEvent).where(AuditEvent.action == "import.commit", AuditEvent.object_id == job_id)) == 1
    finally:
        s.close()


def test_product_same_key_conflict_policies_and_published_protection(client):
    first = import_sync(client, "product", [product_row(grade="PA66-GF30", name="初版名称")], PRODUCT_HEADERS)
    assert first["status"] == "succeeded" and first["stats"]["created"] == 1
    existing = all_rows(Product)[0]

    # 同键异值 + manual：待确认、不写入；单行任务最终为 failed（无成功写入）
    pending = import_sync(client, "product", [product_row(grade="PA66-GF30", name="变更名称")], PRODUCT_HEADERS, policy="manual")
    assert pending["status"] == "failed"
    assert pending["stats"]["pending_confirmation"] == 1 and pending["stats"]["created"] == 0
    assert pending["error_code"] == "IMPORT_NO_VALID_ROWS" and pending["error_message"]
    rows = client.get(f"/api/v1/imports/{pending['id']}/rows", headers=ENGINEER).json()["items"]
    assert rows[0]["status"] == "pending_confirmation" and rows[0]["error_code"] == "PENDING_CONFIRMATION"
    assert rows[0]["target_id"] == existing.id and rows[0]["duplicate_of"] is None
    assert len(all_rows(Product)) == 1 and all_rows(Product)[0].name == "初版名称"

    # overwrite_draft：就地更新草稿
    overwritten = import_sync(client, "product", [product_row(grade="PA66-GF30", name="草稿更新名称")], PRODUCT_HEADERS, policy="overwrite_draft")
    assert overwritten["status"] == "succeeded" and overwritten["stats"]["updated"] == 1
    products = all_rows(Product)
    assert len(products) == 1 and products[0].id == existing.id and products[0].name == "草稿更新名称"
    assert products[0].version_no == 1 and products[0].status == "draft"

    # new_version：创建版本+1 草稿，旧版本保留
    newv = import_sync(client, "product", [product_row(grade="PA66-GF30", name="新版本名称")], PRODUCT_HEADERS, policy="new_version")
    assert newv["status"] == "succeeded" and newv["stats"]["created"] == 1
    products = all_rows(Product)
    assert len(products) == 2
    latest = next(p for p in products if p.name == "新版本名称")
    assert latest.version_no == 2 and latest.status == "draft" and latest.id != existing.id

    # 已发布版本永不被覆盖：草稿已发布后，overwrite_draft 进入待确认
    s = session()
    try:
        pub = s.get(Product, existing.id)
        pub.status = "published"
        pub.name = "已发布名称"
        s.commit()
    finally:
        s.close()
    protected = import_sync(client, "product", [product_row(grade="PA66-GF30", name="试图覆盖已发布")], PRODUCT_HEADERS, policy="overwrite_draft")
    assert protected["status"] == "failed" and protected["stats"]["pending_confirmation"] == 1
    s = session()
    try:
        pub = s.get(Product, existing.id)
        assert pub.status == "published" and pub.name == "已发布名称"
    finally:
        s.close()

    # 已发布存在时，new_version 仍可创建新的草稿版本
    newv3 = import_sync(client, "product", [product_row(grade="PA66-GF30", name="发布后的新草稿")], PRODUCT_HEADERS, policy="new_version")
    assert newv3["status"] == "succeeded" and newv3["stats"]["created"] == 1
    products = all_rows(Product)
    assert len(products) == 3
    latest3 = next(p for p in products if p.name == "发布后的新草稿")
    assert latest3.version_no == 3 and latest3.status == "draft"
    s = session()
    try:
        pub = s.get(Product, existing.id)
        assert pub.status == "published" and pub.name == "已发布名称"
    finally:
        s.close()


def test_xlsx_and_gbk_csv_uploads(client):
    rows = [product_row(grade="XLSX-1", name="Excel 产品"), product_row(grade="XLSX-2", name="Excel 产品 2", color="黑色")]
    raw = xlsx_bytes(rows, PRODUCT_HEADERS)
    response = precheck(client, "product", [], PRODUCT_HEADERS, filename="data.xlsx", raw=raw)
    assert response.status_code == 200, response.text
    body = response.json()
    pre = body["precheck"]
    assert pre["format"] == "xlsx" and pre["row_count"] == 2 and pre["sample_rows"][0]["name"] == "Excel 产品"
    assert pre["columns"] == PRODUCT_HEADERS and pre["suggested_mapping"]["supplier"] == "supplier"
    result = commit(client, body["id"], {"mode": "sync"}).json()
    assert result["status"] == "succeeded" and result["stats"]["created"] == 2
    assert count(Product, grade_code="XLSX-1") == 1

    raw_gbk = csv_bytes([product_row(grade="GBK-1", name="国标编码产品")], PRODUCT_HEADERS, encoding="gbk")
    response = precheck(client, "product", [], PRODUCT_HEADERS, filename="gbk.csv", raw=raw_gbk)
    assert response.status_code == 200, response.text
    pre = response.json()["precheck"]
    assert pre["encoding"] in ("gb18030", "gbk") and pre["sample_rows"][0]["name"] == "国标编码产品"
    result = commit(client, response.json()["id"], {"mode": "sync"}).json()
    assert result["status"] == "succeeded" and result["stats"]["created"] == 1


# ---------------------------------------------------------------- 物性
def test_property_import_validates_conditions_units_and_products(client):
    product_id = seed_product(grade="PA66-GF30", polymer="PA66")
    rows = [
        # 1 有效
        row_for("property", product_code="PA66-GF30", property_code="tensile_strength", value_num="85", unit="MPa", test_standard="ISO 527-2", condition_json="temperature_c=23;humidity_pct=50", value_type="typical"),
        # 2 单位非法（kN 不可换算为 MPa）
        row_for("property", product_code="PA66-GF30", property_code="tensile_strength", value_num="8000", unit="kN", test_standard="ISO 527-2", condition_json="temperature_c=23"),
        # 3 阻燃等级缺少厚度条件
        row_for("property", product_code="PA66-GF30", property_code="ul94", value_text="V-0", unit="等级", test_standard="UL 94", condition_json=""),
        # 4 单位别名归一 g/10 min -> g/10min，条件别名 temperature -> temperature_c
        row_for("property", product_code="PA66-GF30", property_code="mfi", value_num="12", unit="g/10 min", test_standard="ISO 1133", condition_json="temperature=230;load=2.16"),
        # 5 产品不存在
        row_for("property", product_code="NO-SUCH-GRADE", property_code="density", value_num="1.2", unit="g/cm3", test_standard="ISO 1183", condition_json="temperature_c=23"),
        # 6 非法 value_type
        row_for("property", product_code="PA66-GF30", property_code="density", value_num="1.2", unit="g/cm3", test_standard="ISO 1183", condition_json="temperature_c=23", value_type="weird"),
        # 7 未知属性编码
        row_for("property", product_code="PA66-GF30", property_code="bogus_prop", value_num="1", unit="MPa", test_standard="X", condition_json=""),
        # 8 非法日期
        row_for("property", product_code="PA66-GF30", property_code="density", value_num="1.2", unit="g/cm3", test_standard="ISO 1183", condition_json="temperature_c=23", valid_until="2025-13-40"),
    ]
    body = import_sync(client, "property", rows, PROPERTY_HEADERS)
    assert body["status"] == "partial", body
    assert body["stats"]["total"] == 8
    assert body["stats"]["created"] == 2 and body["stats"]["compliance_failed"] == 6
    assert body["row_counts_by_status"]["created"] == 2 and body["row_counts_by_status"]["compliance_failed"] == 6

    row_items = client.get(f"/api/v1/imports/{body['id']}/rows?page_size=100", headers=ENGINEER).json()["items"]
    by_no = {item["row_no"]: item for item in row_items}
    assert by_no[2]["status"] == "created"
    assert by_no[3]["status"] == "compliance_failed" and by_no[3]["error_code"] == "UNIT_INVALID" and by_no[3]["error_column"] == "unit"
    assert by_no[4]["status"] == "compliance_failed" and by_no[4]["error_code"] == "CONDITION_MISSING" and by_no[4]["error_column"] == "condition_json"
    assert "thickness_mm" in by_no[4]["error_message"]
    assert by_no[5]["status"] == "created"
    assert by_no[6]["status"] == "compliance_failed" and by_no[6]["error_code"] == "PRODUCT_NOT_FOUND" and by_no[6]["error_column"] == "product_code"
    assert by_no[7]["status"] == "compliance_failed" and by_no[7]["error_code"] == "VALUE_TYPE_INVALID"
    assert by_no[8]["status"] == "compliance_failed" and by_no[8]["error_code"] == "PROPERTY_UNKNOWN"
    assert by_no[9]["status"] == "compliance_failed" and by_no[9]["error_code"] == "DATE_INVALID" and by_no[9]["error_column"] == "valid_until"

    values = all_rows(PropertyValue)
    assert len(values) == 2
    tensile = next(v for v in values if v.property_code == "tensile_strength")
    assert tensile.product_id == product_id and tensile.status == "draft" and tensile.revision == 1
    assert tensile.value_num == 85.0 and tensile.unit == "MPa" and tensile.test_standard == "ISO 527-2"
    assert tensile.condition_json == {"temperature_c": 23.0, "humidity_pct": 50.0}
    assert tensile.property_name == "拉伸强度" and tensile.is_demo is False and tensile.source_asset_id is None
    mfi = next(v for v in values if v.property_code == "mfi")
    assert mfi.value_num == 12.0 and mfi.unit == "g/10min"
    assert mfi.condition_json == {"temperature_c": 230.0, "load_kg": 2.16}
    assert mfi.property_name == "熔体流动速率"
    normalized_mfi = by_no[5]["normalized_json"]
    assert normalized_mfi["unit"] == "g/10min" and normalized_mfi["condition_json"]["temperature_c"] == 230.0


def test_property_unit_conversion_and_condition_normalization(client):
    seed_product(grade="PA66-GF30", polymer="PA66")
    rows = [
        row_for("property", product_code="PA66-GF30", property_code="tensile_modulus", value_num="3.2", unit="GPa", test_standard="ISO 527-2", condition_json='{"temperature_c": "23°C"}', value_type="保证值"),
        row_for("property", product_code="PA66-GF30", property_code="water_absorption", value_num="1.8", unit="%", test_standard="ISO 62", condition_json="temperature_c=23;duration=24h"),
    ]
    body = import_sync(client, "property", rows, PROPERTY_HEADERS)
    assert body["status"] == "succeeded", body
    values = {v.property_code: v for v in all_rows(PropertyValue)}
    modulus = values["tensile_modulus"]
    assert modulus.unit == "MPa" and modulus.value_num == 3200.0
    assert modulus.value_type == "guaranteed"
    assert modulus.condition_json == {"temperature_c": 23.0}
    rows_out = client.get(f"/api/v1/imports/{body['id']}/rows", headers=ENGINEER).json()["items"]
    first = next(item for item in rows_out if item["row_no"] == 2)
    assert first["normalized_json"]["normalization"]["source_unit"] == "GPa"
    assert first["normalized_json"]["normalization"]["target_unit"] == "MPa"
    assert first["normalized_json"]["normalization"]["target_value"] == 3200.0
    water = values["water_absorption"]
    assert water.condition_json == {"temperature_c": 23.0, "duration_h": 24.0}


def test_property_dedupe_conflict_new_version_and_published_protection(client):
    seed_product(grade="PA66-GF30", polymer="PA66")
    base = dict(product_code="PA66-GF30", property_code="tensile_strength", unit="MPa", test_standard="ISO 527-2", condition_json="temperature_c=23;humidity_pct=50")
    first = import_sync(client, "property", [row_for("property", value_num="85", **base)], PROPERTY_HEADERS)
    assert first["status"] == "succeeded" and first["stats"]["created"] == 1
    original = all_rows(PropertyValue)[0]

    # 同键同值 -> duplicate
    same = import_sync(client, "property", [row_for("property", value_num="85", **base)], PROPERTY_HEADERS)
    assert same["status"] == "succeeded" and same["stats"]["duplicate"] == 1 and same["stats"]["created"] == 0
    assert count(PropertyValue) == 1
    same_rows = client.get(f"/api/v1/imports/{same['id']}/rows", headers=ENGINEER).json()["items"]
    assert same_rows[0]["duplicate_of"] == original.id

    # 同键异值 + manual -> 待确认，不覆盖
    pending = import_sync(client, "property", [row_for("property", value_num="90", **base)], PROPERTY_HEADERS, policy="manual")
    assert pending["status"] == "failed" and pending["stats"]["pending_confirmation"] == 1
    pending_row = client.get(f"/api/v1/imports/{pending['id']}/rows", headers=ENGINEER).json()["items"][0]
    assert pending_row["status"] == "pending_confirmation" and pending_row["target_id"] == original.id
    assert all_rows(PropertyValue)[0].value_num == 85.0

    # 条件不同 -> 不同口径，单独创建
    other_cond = dict(base, condition_json="temperature_c=80;humidity_pct=50")
    other = import_sync(client, "property", [row_for("property", value_num="80", **other_cond)], PROPERTY_HEADERS)
    assert other["status"] == "succeeded" and other["stats"]["created"] == 1
    assert count(PropertyValue) == 2

    # 已发布版本：overwrite_draft 不覆盖，进入待确认
    s = session()
    try:
        row = s.get(PropertyValue, original.id)
        row.status = "published"
        s.commit()
    finally:
        s.close()
    protected = import_sync(client, "property", [row_for("property", value_num="95", **base)], PROPERTY_HEADERS, policy="overwrite_draft")
    assert protected["status"] == "failed" and protected["stats"]["pending_confirmation"] == 1
    s = session()
    try:
        row = s.get(PropertyValue, original.id)
        assert row.status == "published" and row.value_num == 85.0
    finally:
        s.close()
    assert count(PropertyValue) == 2

    # 已发布存在时 new_version 生成新草稿（revision+1），不覆盖已发布
    newv = import_sync(client, "property", [row_for("property", value_num="96", **base)], PROPERTY_HEADERS, policy="new_version")
    assert newv["status"] == "succeeded" and newv["stats"]["created"] == 1
    values = all_rows(PropertyValue, property_code="tensile_strength")
    assert len(values) == 3
    draft = next(v for v in values if v.value_num == 96.0)
    assert draft.status == "draft" and draft.revision == 2 and draft.id != original.id
    assert next(v for v in values if v.id == original.id).status == "published"

    # 存在同口径草稿时 overwrite_draft 更新草稿；已发布仍保持不变
    updated = import_sync(client, "property", [row_for("property", value_num="99", **base)], PROPERTY_HEADERS, policy="overwrite_draft")
    assert updated["status"] == "succeeded" and updated["stats"]["updated"] == 1
    values = all_rows(PropertyValue, property_code="tensile_strength")
    assert len(values) == 3
    draft = next(v for v in values if v.id == draft.id)
    assert draft.value_num == 99.0 and draft.revision == 2 and draft.status == "draft"
    assert next(v for v in values if v.id == original.id).value_num == 85.0


# ---------------------------------------------------------------- 配方
def formula_rows(
    code="FR-PA66-01",
    version="1",
    base="PA66",
    product_code="PA66-GF30",
    base_mass="60",
    filler_mass="30",
    flame_mass="10",
    base_component="PA66",
    base_role="base_polymer",
    filler_component="GF30",
    flame_component="FR-1",
    flame_name="无卤阻燃剂",
):
    return [
        row_for("formula", product_code=product_code, formula_code=code, version_no=version, base_polymer_code=base, component_code=base_component, component_name="PA66 树脂", role=base_role, mass_pct=base_mass, unit_cost_per_kg="18.5", price_currency="CNY", evidence_asset_key=""),
        row_for("formula", product_code=product_code, formula_code=code, version_no=version, base_polymer_code=base, component_code=filler_component, component_name="玻璃纤维", role="filler", mass_pct=filler_mass),
        row_for("formula", product_code=product_code, formula_code=code, version_no=version, base_polymer_code=base, component_code=flame_component, component_name=flame_name, role="flame_retardant", mass_pct=flame_mass),
    ]


def test_formula_import_validation_mass_balance_and_base(client):
    seed_product(grade="PA66-GF30", polymer="PA66")
    valid = import_sync(client, "formula", formula_rows(), FORMULA_HEADERS)
    assert valid["status"] == "succeeded", valid
    assert valid["stats"]["created"] == 3 and valid["stats"]["total"] == 3
    versions = all_rows(FormulaVersion)
    assert len(versions) == 1
    fv = versions[0]
    assert fv.formula_code == "FR-PA66-01" and fv.version_no == 1 and fv.status == "draft"
    assert fv.base_polymer_code == "PA66" and fv.total_pct == 100.0 and fv.source == "import"
    assert fv.product_id == all_rows(Product)[0].id and fv.base_polymer_id == fv.product_id
    comps = all_rows(FormulaComponent)
    assert len(comps) == 3 and {c.component_code for c in comps} == {"PA66", "GF30", "FR-1"}
    base_comp = next(c for c in comps if c.component_code == "PA66")
    assert base_comp.role == "base_polymer" and base_comp.mass_pct == 60.0
    assert base_comp.unit_cost_per_kg == 18.5 and base_comp.price_currency == "CNY" and base_comp.source == "import"

    # 同文件重复导入 -> 全部 duplicate，不新增版本/组分
    duplicate = import_sync(client, "formula", formula_rows(), FORMULA_HEADERS)
    assert duplicate["status"] == "succeeded" and duplicate["stats"]["duplicate"] == 3
    assert count(FormulaVersion) == 1 and count(FormulaComponent) == 3
    dup_rows = client.get(f"/api/v1/imports/{duplicate['id']}/rows", headers=ENGINEER).json()["items"]
    assert {r["duplicate_of"] for r in dup_rows} == {fv.id}

    # 合计 96% -> 全部 compliance_failed（MASS_BALANCE_FAILED），不写配方
    bad_total = import_sync(client, "formula", formula_rows(code="FR-PA66-02", filler_mass="26"), FORMULA_HEADERS)
    assert bad_total["status"] == "failed"
    assert bad_total["stats"]["compliance_failed"] == 3 and bad_total["stats"]["created"] == 0
    bad_rows = client.get(f"/api/v1/imports/{bad_total['id']}/rows", headers=ENGINEER).json()["items"]
    assert all(r["status"] == "compliance_failed" for r in bad_rows)
    assert all(r["error_code"] == "MASS_BALANCE_FAILED" and r["error_column"] == "mass_pct" for r in bad_rows)
    assert "96" in bad_rows[0]["error_message"]
    assert count(FormulaVersion, formula_code="FR-PA66-02") == 0

    # 负质量分数 -> 整组被拦截
    negative = import_sync(client, "formula", formula_rows(code="FR-PA66-03", base_mass="-5", filler_mass="105", flame_mass="0"), FORMULA_HEADERS)
    assert negative["status"] == "failed" and negative["stats"]["compliance_failed"] == 3
    neg_rows = client.get(f"/api/v1/imports/{negative['id']}/rows", headers=ENGINEER).json()["items"]
    assert any(r["error_code"] == "MASS_FRACTION_INVALID" and r["error_column"] == "mass_pct" for r in neg_rows)
    assert all(r["status"] == "compliance_failed" for r in neg_rows)
    assert count(FormulaVersion, formula_code="FR-PA66-03") == 0

    # 基体编码与产品不一致
    mismatch = import_sync(client, "formula", formula_rows(code="FR-PA66-04", base="PC", base_component="PC"), FORMULA_HEADERS)
    assert mismatch["status"] == "failed" and mismatch["stats"]["compliance_failed"] == 3
    mm_rows = client.get(f"/api/v1/imports/{mismatch['id']}/rows", headers=ENGINEER).json()["items"]
    assert all(r["error_code"] == "BASE_POLYMER_MISMATCH" and r["error_column"] == "base_polymer_code" for r in mm_rows)
    assert count(FormulaVersion, formula_code="FR-PA66-04") == 0

    # 缺少 base_polymer 角色
    no_base = import_sync(client, "formula", formula_rows(code="FR-PA66-05", base_role="filler"), FORMULA_HEADERS)
    assert no_base["status"] == "failed" and no_base["stats"]["compliance_failed"] == 3
    nb_rows = client.get(f"/api/v1/imports/{no_base['id']}/rows", headers=ENGINEER).json()["items"]
    assert any(r["error_code"] == "BASE_POLYMER_MISSING" and r["error_column"] == "role" for r in nb_rows)
    assert count(FormulaVersion, formula_code="FR-PA66-05") == 0

    # 禁用/限用物质
    prohibited = import_sync(client, "formula", formula_rows(code="FR-PA66-06", flame_name="铅稳定剂"), FORMULA_HEADERS)
    assert prohibited["status"] == "failed" and prohibited["stats"]["compliance_failed"] == 3
    pro_rows = client.get(f"/api/v1/imports/{prohibited['id']}/rows", headers=ENGINEER).json()["items"]
    assert pro_rows[2]["error_code"] == "PROHIBITED_SUBSTANCE" and pro_rows[2]["error_column"] == "component_name"
    assert count(FormulaVersion, formula_code="FR-PA66-06") == 0

    # 产品不存在
    missing_product = import_sync(client, "formula", formula_rows(code="FR-PA66-07", product_code="NOPE"), FORMULA_HEADERS)
    assert missing_product["status"] == "failed" and missing_product["stats"]["compliance_failed"] == 3
    mp_rows = client.get(f"/api/v1/imports/{missing_product['id']}/rows", headers=ENGINEER).json()["items"]
    assert all(r["error_code"] == "PRODUCT_NOT_FOUND" and r["error_column"] == "product_code" for r in mp_rows)
    assert count(FormulaVersion, formula_code="FR-PA66-07") == 0


def test_formula_dedupe_overwrite_new_version_and_published_protection(client):
    seed_product(grade="PA66-GF30", polymer="PA66")
    first = import_sync(client, "formula", formula_rows(), FORMULA_HEADERS)
    assert first["status"] == "succeeded"
    version = all_rows(FormulaVersion)[0]

    # 同版本不同组分 + overwrite_draft -> 更新草稿并替换组分
    changed = import_sync(client, "formula", formula_rows(filler_mass="25", flame_mass="15"), FORMULA_HEADERS, policy="overwrite_draft")
    assert changed["status"] == "succeeded" and changed["stats"]["updated"] == 3 and changed["stats"]["created"] == 0
    versions = all_rows(FormulaVersion)
    assert len(versions) == 1 and versions[0].id == version.id and versions[0].total_pct == 100.0
    comps = all_rows(FormulaComponent)
    assert len(comps) == 3
    assert next(c for c in comps if c.component_code == "GF30").mass_pct == 25.0

    # 同版本不同组分 + new_version -> 创建新版本（version 2），保留 version 1
    newv = import_sync(client, "formula", formula_rows(filler_mass="28", flame_mass="12"), FORMULA_HEADERS, policy="new_version")
    assert newv["status"] == "succeeded" and newv["stats"]["created"] == 3
    versions = sorted(all_rows(FormulaVersion), key=lambda v: v.version_no)
    assert [v.version_no for v in versions] == [1, 2]
    assert versions[1].status == "draft" and versions[1].total_pct == 100.0
    assert count(FormulaComponent) == 6
    newest = versions[1]
    assert next(c for c in all_rows(FormulaComponent, formula_version_id=newest.id) if c.component_code == "GF30").mass_pct == 28.0

    # 已发布版本不被覆盖：version 1 发布后，同版本变更 + overwrite_draft -> 待确认
    s = session()
    try:
        row = s.get(FormulaVersion, version.id)
        row.status = "published"
        s.commit()
    finally:
        s.close()
    protected = import_sync(client, "formula", formula_rows(filler_mass="20", flame_mass="20"), FORMULA_HEADERS, policy="overwrite_draft")
    assert protected["status"] == "failed" and protected["stats"]["pending_confirmation"] == 3
    protected_rows = client.get(f"/api/v1/imports/{protected['id']}/rows", headers=ENGINEER).json()["items"]
    assert all(r["status"] == "pending_confirmation" and r["error_code"] == "PENDING_CONFIRMATION" for r in protected_rows)
    s = session()
    try:
        row = s.get(FormulaVersion, version.id)
        assert row.status == "published" and row.total_pct == 100.0
    finally:
        s.close()
    assert next(c for c in all_rows(FormulaComponent, formula_version_id=version.id) if c.component_code == "GF30").mass_pct == 25.0
    assert count(FormulaVersion) == 2

    # 已发布版本冲突 + new_version -> 版本号取当前最大 +1（version 3）
    newer = import_sync(client, "formula", formula_rows(filler_mass="22", flame_mass="18"), FORMULA_HEADERS, policy="new_version")
    assert newer["status"] == "succeeded" and newer["stats"]["created"] == 3
    versions = sorted(all_rows(FormulaVersion), key=lambda v: v.version_no)
    assert [v.version_no for v in versions] == [1, 2, 3]
    assert versions[2].status == "draft" and versions[2].id != version.id
    assert count(FormulaComponent) == 9


# ---------------------------------------------------------------- 工艺窗口
def process_rows(
    code="W-INJ-01",
    version="1",
    product_code="PA66-GF30",
    basis="FR-PA66-01",
    first=("注射", "melt_temp", "熔体温度", "230", "250", "270", "°C", "machine=海天;region=华东"),
    second=("模具", "mold_temp", "模具温度", "60", "80", "100", "℃", ""),
    extra=None,
):
    spec = [item for item in (first, second) if item is not None] + list(extra or [])
    return [
        row_for("process", window_code=code, version_no=version, product_code=product_code, basis_formula_ref=basis, stage=stage, param_code=param_code, param_name=param_name, min_val=mn, typ_val=ty, max_val=mx, unit=unit, condition_json=condition, risk_notes="注意温度均匀")
        for (stage, param_code, param_name, mn, ty, mx, unit, condition) in spec
    ]


def test_process_import_validation_range_unit_and_dedupe(client):
    product_id = seed_product(grade="PA66-GF30", polymer="PA66")
    valid = import_sync(client, "process", process_rows(), PROCESS_HEADERS)
    assert valid["status"] == "succeeded", valid
    assert valid["stats"]["created"] == 2 and valid["stats"]["total"] == 2
    windows = all_rows(ProcessWindow)
    assert len(windows) == 2
    group_id = windows[0].window_group_id
    assert {w.window_group_id for w in windows} == {group_id}
    assert all(w.status == "draft" and w.version_no == 1 and w.product_id == product_id for w in windows)
    assert all(w.basis_formula_ref == "FR-PA66-01" for w in windows)
    assert all((w.applicability_json or {}).get("window_code") == "W-INJ-01" for w in windows)
    melt = next(w for w in windows if w.param_code == "melt_temp")
    assert (melt.min_val, melt.typ_val, melt.max_val) == (230.0, 250.0, 270.0)
    assert melt.unit == "°C" and melt.stage == "注射" and melt.condition_json == {"machine": "海天", "region": "华东"}
    mold = next(w for w in windows if w.param_code == "mold_temp")
    assert mold.unit == "°C"  # ℃ 归一
    assert mold.risk_notes == "注意温度均匀"

    # 同文件重复 -> duplicate
    duplicate = import_sync(client, "process", process_rows(), PROCESS_HEADERS)
    assert duplicate["status"] == "succeeded" and duplicate["stats"]["duplicate"] == 2
    assert count(ProcessWindow) == 2
    dup_rows = client.get(f"/api/v1/imports/{duplicate['id']}/rows", headers=ENGINEER).json()["items"]
    assert {r["duplicate_of"] for r in dup_rows} == {group_id}

    # 上下界无序：min > max
    bad_range = import_sync(client, "process", process_rows(code="W-BAD-01", first=("注射", "x", "异常温度", "280", "260", "270", "°C", ""), second=None), PROCESS_HEADERS)
    assert bad_range["status"] == "failed" and bad_range["stats"]["compliance_failed"] == 1
    bad_row = client.get(f"/api/v1/imports/{bad_range['id']}/rows", headers=ENGINEER).json()["items"][0]
    assert bad_row["error_code"] == "PROCESS_RANGE_INVALID" and bad_row["error_column"] == "max_val"
    assert count(ProcessWindow, window_group_id=bad_row["target_id"] or "") == 0

    # 典型值大于最大值
    bad_typ = import_sync(client, "process", process_rows(code="W-BAD-02", second=None, first=("注射", "y", "异常典型值", "230", "280", "270", "°C", "")), PROCESS_HEADERS)
    row = client.get(f"/api/v1/imports/{bad_typ['id']}/rows", headers=ENGINEER).json()["items"][0]
    assert row["status"] == "compliance_failed" and row["error_code"] == "PROCESS_RANGE_INVALID" and row["error_column"] == "max_val"

    # 单位不在允许集合
    bad_unit = import_sync(client, "process", process_rows(code="W-BAD-03", second=None, first=("注射", "z", "异常单位", "1", "2", "3", "furlong", "")), PROCESS_HEADERS)
    row = client.get(f"/api/v1/imports/{bad_unit['id']}/rows", headers=ENGINEER).json()["items"][0]
    assert row["status"] == "compliance_failed" and row["error_code"] == "UNIT_INVALID" and row["error_column"] == "unit"

    # 产品不存在
    no_product = import_sync(client, "process", process_rows(code="W-BAD-04", second=None, product_code="NOPE"), PROCESS_HEADERS)
    row = client.get(f"/api/v1/imports/{no_product['id']}/rows", headers=ENGINEER).json()["items"][0]
    assert row["status"] == "compliance_failed" and row["error_code"] == "PRODUCT_NOT_FOUND" and row["error_column"] == "product_code"
    assert count(ProcessWindow) == 2

    # overwrite_draft：同一窗口组就地更新
    updated_rows = process_rows(first=("注射", "melt_temp", "熔体温度", "235", "255", "275", "°C", "machine=海天;region=华东"))
    updated = import_sync(client, "process", updated_rows, PROCESS_HEADERS, policy="overwrite_draft")
    assert updated["status"] == "succeeded" and updated["stats"]["updated"] == 2
    windows = all_rows(ProcessWindow)
    assert len(windows) == 2 and {w.window_group_id for w in windows} == {group_id}
    assert next(w for w in windows if w.param_code == "melt_temp").typ_val == 255.0

    # new_version：创建新版本组，旧组保留
    newer = import_sync(client, "process", process_rows(first=("注射", "melt_temp", "熔体温度", "240", "260", "280", "°C", "")), PROCESS_HEADERS, policy="new_version")
    assert newer["status"] == "succeeded" and newer["stats"]["created"] == 2
    windows = all_rows(ProcessWindow)
    assert len(windows) == 4
    groups = {w.window_group_id for w in windows}
    assert len(groups) == 2
    new_group = groups - {group_id}
    assert all(w.version_no == 2 for w in windows if w.window_group_id in new_group)

    # 已发布组不被覆盖：发布 version 1 组后，同版本不同参数 + overwrite_draft -> 待确认
    s = session()
    try:
        for w in s.scalars(select(ProcessWindow).where(ProcessWindow.window_group_id == group_id)).all():
            w.status = "published"
        s.commit()
    finally:
        s.close()
    protected = import_sync(client, "process", process_rows(first=("注射", "melt_temp", "熔体温度", "245", "265", "285", "°C", "")), PROCESS_HEADERS, policy="overwrite_draft")
    assert protected["status"] == "failed" and protected["stats"]["pending_confirmation"] == 2
    published_rows = all_rows(ProcessWindow, window_group_id=group_id)
    assert all(w.status == "published" for w in published_rows)
    assert next(w for w in published_rows if w.param_code == "melt_temp").typ_val == 255.0
    assert len(all_rows(ProcessWindow)) == 4


# ---------------------------------------------------------------- 专利/标准/文献
def patent_row(**values):
    base = dict(
        asset_type="patent", title="一种阻燃聚酰胺组合物", publication_number="CN123456789A",
        applicant="万华化学集团股份有限公司", jurisdiction="CN", legal_status="有效",
        legal_status_observed_at="2025-01-15", source_url="https://example.com/patent/CN123456789A",
        license="CNIPA 公开文本", valid_from="2020-01-01", valid_to="2040-01-01",
        abstract="第一段：阻燃聚酰胺组合物。\n\n第二段：包含聚酰胺与阻燃剂。",
    )
    base.update(values)
    return row_for("patent", **base)


def literature_row(**values):
    base = dict(
        asset_type="literature", title="Flame retardant polyamide composites", authors="Zhang, San; Li, Si",
        doi="10.1000/xyz", journal="Polymer Composites", year="2024",
        source_url="https://example.com/doi/10.1000/xyz", license="CC BY 4.0",
        abstract="A study on flame retardant polyamide composites.",
    )
    base.update(values)
    return row_for("literature", **base)


def test_patent_standard_import_pending_review_chunks_and_dedupe(client):
    rows = [
        patent_row(),
        patent_row(asset_type="standard", title="塑料 拉伸性能的测定 第2部分：模塑和挤塑塑料", publication_number="GB/T 1040.2-2022", applicant="国家标准化管理委员会", legal_status="现行", abstract=""),
        patent_row(title="", publication_number="CN-MISSING-TITLE"),
        patent_row(asset_type="literature", title="类型不适用于专利导入", publication_number="LIT-1"),
        patent_row(title="观察日非法", publication_number="CN-BAD-DATE", legal_status_observed_at="2025-13-40"),
    ]
    body = import_sync(client, "patent", rows, PATENT_HEADERS, policy="skip")
    assert body["status"] == "partial", body
    assert body["stats"]["created"] == 2 and body["stats"]["compliance_failed"] == 3
    row_items = client.get(f"/api/v1/imports/{body['id']}/rows?page_size=100", headers=ENGINEER).json()["items"]
    by_no = {item["row_no"]: item for item in row_items}
    assert by_no[2]["status"] == "created" and by_no[3]["status"] == "created"
    assert by_no[4]["status"] == "compliance_failed" and by_no[4]["error_code"] == "REQUIRED_FIELD_MISSING" and by_no[4]["error_column"] == "title"
    assert by_no[5]["status"] == "compliance_failed" and by_no[5]["error_code"] == "ASSET_TYPE_INVALID" and by_no[5]["error_column"] == "asset_type"
    assert by_no[6]["status"] == "compliance_failed" and by_no[6]["error_code"] == "DATE_INVALID" and by_no[6]["error_column"] == "legal_status_observed_at"

    assets = all_rows(KnowledgeAsset)
    assert len(assets) == 2
    patent = next(a for a in assets if a.asset_type == "patent")
    assert patent.asset_key == "patent:CN123456789A" and patent.version_no == 1
    assert patent.status == "pending_review" and patent.source_type == "import" and patent.is_demo is False
    assert patent.title == "一种阻燃聚酰胺组合物" and patent.license == "CNIPA 公开文本"
    assert patent.source_uri == "https://example.com/patent/CN123456789A"
    assert patent.uploaded_by == "user-engineer"
    assert patent.legal_status_observed_at is not None and patent.legal_status_observed_at.year == 2025
    assert str(patent.valid_from) == "2020-01-01" and str(patent.valid_to) == "2040-01-01"
    assert patent.retrieved_at is not None and patent.sync_status == "local_only"
    metadata = patent.metadata_json
    assert metadata["candidate"] is True and metadata["publication_number"] == "CN123456789A"
    assert metadata["applicant"] == "万华化学集团股份有限公司" and metadata["jurisdiction"] == "CN"
    assert metadata["import_job_id"] == body["id"] and metadata["content_fingerprint"]
    chunks = sorted(all_rows(KnowledgeChunk, asset_id=patent.id), key=lambda c: c.chunk_no)
    assert len(chunks) == 2 and chunks[0].text.startswith("第一段") and chunks[1].text.startswith("第二段")
    assert all(c.content_hash for c in chunks)

    standard = next(a for a in assets if a.asset_type == "standard")
    assert standard.asset_key == "standard:GB/T 1040.2-2022"
    assert standard.status == "pending_review"
    std_chunks = all_rows(KnowledgeChunk, asset_id=standard.id)
    assert len(std_chunks) == 1 and std_chunks[0].text == standard.title
    assert standard.metadata_json["legal_status"] == "现行"

    # 重复导入 -> duplicate；不新增资产/片段
    duplicate = import_sync(client, "patent", [patent_row(), rows[1]], PATENT_HEADERS)
    assert duplicate["status"] == "succeeded" and duplicate["stats"]["duplicate"] == 2
    assert count(KnowledgeAsset) == 2 and count(KnowledgeChunk) == 3
    dup_rows = client.get(f"/api/v1/imports/{duplicate['id']}/rows", headers=ENGINEER).json()["items"]
    assert {r["duplicate_of"] for r in dup_rows} == {patent.id, standard.id}


def test_literature_import_dedupe_new_version_and_validation(client):
    valid = import_sync(client, "literature", [literature_row()], LITERATURE_HEADERS)
    assert valid["status"] == "succeeded" and valid["stats"]["created"] == 1
    asset = all_rows(KnowledgeAsset)[0]
    assert asset.asset_key == "literature:10.1000/xyz" and asset.asset_type == "literature"
    assert asset.status == "pending_review" and asset.title == "Flame retardant polyamide composites"
    meta = asset.metadata_json
    assert meta["authors"] == "Zhang, San; Li, Si" and meta["doi"] == "10.1000/xyz"
    assert meta["journal"] == "Polymer Composites" and meta["year"] == 2024
    assert asset.legal_status_observed_at is None and asset.valid_from is None
    assert len(all_rows(KnowledgeChunk, asset_id=asset.id)) == 1

    # 同 DOI 不同摘要 + manual -> 待确认，不覆盖
    pending = import_sync(client, "literature", [literature_row(abstract="Revised abstract v1")], LITERATURE_HEADERS, policy="manual")
    assert pending["status"] == "failed" and pending["stats"]["pending_confirmation"] == 1
    pending_row = client.get(f"/api/v1/imports/{pending['id']}/rows", headers=ENGINEER).json()["items"][0]
    assert pending_row["target_id"] == asset.id and pending_row["status"] == "pending_confirmation"
    assert all_rows(KnowledgeAsset)[0].content_text == "A study on flame retardant polyamide composites."

    # new_version -> 新版本（version 2）并记录 supersedes_id
    newer = import_sync(client, "literature", [literature_row(abstract="Revised abstract v2")], LITERATURE_HEADERS, policy="new_version")
    assert newer["status"] == "succeeded" and newer["stats"]["created"] == 1
    versions = sorted(all_rows(KnowledgeAsset), key=lambda a: a.version_no)
    assert [a.version_no for a in versions] == [1, 2]
    assert versions[1].status == "pending_review" and versions[1].supersedes_id == asset.id
    assert versions[1].content_text == "Revised abstract v2"
    assert versions[0].content_text == "A study on flame retardant polyamide composites."

    # 全部版本发布后 overwrite_draft 不覆盖已发布内容，进入待确认
    s = session()
    try:
        for row in s.scalars(select(KnowledgeAsset).where(KnowledgeAsset.asset_key == "literature:10.1000/xyz")).all():
            row.status = "published"
        s.commit()
    finally:
        s.close()
    protected = import_sync(client, "literature", [literature_row(abstract="Try overwrite published")], LITERATURE_HEADERS, policy="overwrite_draft")
    assert protected["status"] == "failed" and protected["stats"]["pending_confirmation"] == 1
    s = session()
    try:
        row = s.get(KnowledgeAsset, asset.id)
        assert row.status == "published" and row.content_text == "A study on flame retardant polyamide composites."
        latest = s.scalar(select(KnowledgeAsset).where(KnowledgeAsset.asset_key == "literature:10.1000/xyz", KnowledgeAsset.version_no == 2))
        assert latest.status == "published" and latest.content_text == "Revised abstract v2"
    finally:
        s.close()

    # 非法年份与不适用类型
    bad = import_sync(client, "literature", [
        literature_row(title="Bad year", doi="10.1000/bad-year", year="20xx"),
        literature_row(title="Wrong type", doi="10.1000/wrong-type", asset_type="patent"),
    ], LITERATURE_HEADERS)
    assert bad["status"] == "failed" and bad["stats"]["compliance_failed"] == 2
    bad_rows = {item["row_no"]: item for item in client.get(f"/api/v1/imports/{bad['id']}/rows", headers=ENGINEER).json()["items"]}
    assert bad_rows[2]["error_code"] == "YEAR_INVALID" and bad_rows[2]["error_column"] == "year"
    assert bad_rows[3]["error_code"] == "ASSET_TYPE_INVALID" and bad_rows[3]["error_column"] == "asset_type"


# ---------------------------------------------------------------- 异步、暂停/恢复/取消/重试
def test_async_threshold_auto_sync_override_and_manual_async(client, monkeypatch):
    patch_settings(monkeypatch, import_sync_max_rows=5)
    real_process = import_service.process_import_job

    def slow_process(job_id):
        time.sleep(0.15)
        return real_process(job_id)

    monkeypatch.setattr(import_service, "process_import_job", slow_process)

    rows = [product_row(grade=f"ASYNC-{i:03d}", name=f"异步产品 {i}") for i in range(6)]
    response = precheck(client, "product", rows, PRODUCT_HEADERS)
    assert response.status_code == 200, response.text
    job_id = response.json()["id"]
    assert response.json()["precheck"]["async_recommended"] is True
    assert response.json()["precheck"]["thresholds"]["max_rows"] == 5
    response = commit(client, job_id, {"dedupe_policy": "skip", "mode": "auto"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] in ("queued", "running"), body["status"]
    assert body["can_cancel"] is True and body["receipt_available"] is False and body["finished_at"] is None
    final = wait_job(client, job_id)
    assert final["status"] == "succeeded" and final["stats"]["created"] == 6
    assert final["progress"] == 100 and final["processed_rows"] == 6
    assert count(Product) == 6

    # 超过阈值但显式 mode=sync：在请求内完成
    sync_rows = [product_row(grade=f"SYNC-{i:02d}", name=f"同步产品 {i}") for i in range(6)]
    response = precheck(client, "product", sync_rows, PRODUCT_HEADERS)
    sync_job = response.json()["id"]
    assert response.json()["precheck"]["async_recommended"] is True
    response = commit(client, sync_job, {"dedupe_policy": "skip", "mode": "sync"})
    assert response.status_code == 200
    assert response.json()["status"] == "succeeded" and response.json()["stats"]["created"] == 6

    # 阈值内但显式 mode=async：仍走后台
    response = precheck(client, "product", [product_row(grade="MANUAL-ASYNC", name="主动异步")], PRODUCT_HEADERS)
    manual_job = response.json()["id"]
    assert response.json()["precheck"]["async_recommended"] is False
    response = commit(client, manual_job, {"dedupe_policy": "skip", "mode": "async"})
    assert response.status_code == 200 and response.json()["status"] in ("queued", "running")
    final = wait_job(client, manual_job)
    assert final["status"] == "succeeded" and final["stats"]["created"] == 1
    assert count(Product) == 13


def _stable_paused_row_count(client, job_id):
    last = None
    stable_since = time.monotonic()
    deadline = time.monotonic() + 4.0
    while time.monotonic() < deadline:
        body = client.get(f"/api/v1/imports/{job_id}", headers=ENGINEER).json()
        assert body["status"] == "paused", body["status"]
        if body["processed_rows"] != last:
            last = body["processed_rows"]
            stable_since = time.monotonic()
        elif time.monotonic() - stable_since >= 0.15:
            return body
        time.sleep(0.02)
    raise AssertionError("暂停后 processed_rows 未稳定")


def test_pause_resume_cancel_and_retry(client, monkeypatch):
    patch_settings(monkeypatch, import_sync_max_rows=2)
    real_row = import_service._process_product_row

    def slow_row(ctx, prow, prepared):
        time.sleep(0.05)
        return real_row(ctx, prow, prepared)

    monkeypatch.setattr(import_service, "_process_product_row", slow_row)

    rows = [product_row(grade=f"PAUSE-{i:02d}", name=f"暂停测试 {i}") for i in range(12)]
    response = precheck(client, "product", rows, PRODUCT_HEADERS)
    job_id = response.json()["id"]
    response = commit(client, job_id, {"dedupe_policy": "skip", "mode": "async"})
    assert response.status_code == 200 and response.json()["status"] in ("queued", "running")
    wait_processed(client, job_id, minimum=1)

    paused = client.post(f"/api/v1/imports/{job_id}/pause", headers=ENGINEER)
    assert paused.status_code == 200, paused.text
    body = paused.json()
    assert body["status"] == "paused" and body["can_resume"] is True and body["can_pause"] is False and body["can_cancel"] is True
    stable = _stable_paused_row_count(client, job_id)
    stopped_at = stable["processed_rows"]
    assert 1 <= stopped_at < 12
    time.sleep(0.1)
    still = client.get(f"/api/v1/imports/{job_id}", headers=ENGINEER).json()
    assert still["status"] == "paused" and still["processed_rows"] == stopped_at

    resumed = client.post(f"/api/v1/imports/{job_id}/resume", headers=ENGINEER)
    assert resumed.status_code == 200, resumed.text
    assert resumed.json()["status"] == "running" and resumed.json()["can_resume"] is False
    final = wait_job(client, job_id)
    assert final["status"] == "succeeded" and final["stats"]["created"] == 12 and final["processed_rows"] == 12
    assert final["progress"] == 100 and count(Product, grade_code__like="PAUSE-%") == 12

    # 取消：暂停后在行边界停止，保留已写结果
    rows2 = [product_row(grade=f"CANCEL-{i:02d}", name=f"取消测试 {i}") for i in range(12)]
    response = precheck(client, "product", rows2, PRODUCT_HEADERS)
    cancel_job = response.json()["id"]
    response = commit(client, cancel_job, {"dedupe_policy": "skip", "mode": "async"})
    assert response.status_code == 200 and response.json()["status"] in ("queued", "running")
    wait_processed(client, cancel_job, minimum=2)
    assert client.post(f"/api/v1/imports/{cancel_job}/pause", headers=ENGINEER).status_code == 200
    stable = _stable_paused_row_count(client, cancel_job)
    recorded = stable["processed_rows"]
    assert 2 <= recorded < 12
    cancelled = client.post(f"/api/v1/imports/{cancel_job}/cancel", headers=ENGINEER)
    assert cancelled.status_code == 200, cancelled.text
    cbody = cancelled.json()
    assert cbody["status"] == "cancelled" and cbody["finished_at"] is not None
    assert cbody["processed_rows"] == recorded and cbody["stats"]["created"] == recorded
    assert cbody["can_retry"] is True and cbody["can_pause"] is False and cbody["receipt_available"] is True
    assert cbody["progress"] < 100
    cancel_rows = client.get(f"/api/v1/imports/{cancel_job}/rows?page_size=100", headers=ENGINEER).json()
    assert cancel_rows["total"] == recorded and {r["status"] for r in cancel_rows["items"]} == {"created"}
    time.sleep(0.1)
    old = client.get(f"/api/v1/imports/{cancel_job}", headers=ENGINEER).json()
    assert old["status"] == "cancelled" and old["processed_rows"] == recorded
    cancel_product_count = count(Product, grade_code__like="CANCEL-%")
    assert cancel_product_count == recorded
    s = session()
    try:
        cancel_audits = s.scalar(select(func.count()).select_from(AuditEvent).where(AuditEvent.action == "import.cancel", AuditEvent.object_id == cancel_job))
        assert cancel_audits == 1
        notifications = s.scalar(select(func.count()).select_from(Notification).where(Notification.link == f"/master-data?import={cancel_job}"))
        assert notifications == 1
    finally:
        s.close()

    # 重试：新任务（新 ID），按原配置重跑；已成功写入的行变为 duplicate，避免重复写入
    retried = client.post(f"/api/v1/imports/{cancel_job}/retry", headers=ENGINEER)
    assert retried.status_code == 200, retried.text
    rbody = retried.json()
    new_job = rbody["id"]
    assert new_job != cancel_job and rbody["retried_from"] == cancel_job
    assert rbody["status"] in ("queued", "running")
    final_new = wait_job(client, new_job)
    assert final_new["status"] == "succeeded", final_new
    assert final_new["stats"]["total"] == 12
    assert final_new["stats"]["created"] == 12 - recorded and final_new["stats"]["duplicate"] == recorded
    assert final_new["processed_rows"] == 12 and final_new["stats"]["duplicate"] == recorded
    assert count(Product, grade_code__like="CANCEL-%") == 12
    old = client.get(f"/api/v1/imports/{cancel_job}", headers=ENGINEER).json()
    assert old["status"] == "cancelled" and old["processed_rows"] == recorded
    s = session()
    try:
        retry_audits = list(s.scalars(select(AuditEvent).where(AuditEvent.action == "import.retry")).all())
        assert len(retry_audits) == 1 and retry_audits[0].object_id == new_job
        assert retry_audits[0].detail_json["source_job_id"] == cancel_job
        assert s.scalar(select(func.count()).select_from(Notification).where(Notification.link == f"/master-data?import={new_job}")) == 1
    finally:
        s.close()


def test_cancel_precheck_job_and_retry_uses_suggested_mapping(client):
    response = precheck(client, "product", [product_row(grade="PRE-CANCEL", name="预检取消后重试")], PRODUCT_HEADERS)
    job_id = response.json()["id"]
    cancelled = client.post(f"/api/v1/imports/{job_id}/cancel", headers=ENGINEER)
    assert cancelled.status_code == 200, cancelled.text
    body = cancelled.json()
    assert body["status"] == "cancelled" and body["finished_at"] is not None
    assert body["processed_rows"] == 0 and body["can_retry"] is True and body["receipt_available"] is False
    assert count(Product, grade_code="PRE-CANCEL") == 0

    # 未产生行结果的已取消任务不可下载回执
    receipt = client.get(f"/api/v1/imports/{job_id}/receipt", headers=ENGINEER)
    assert receipt.status_code == 409 and receipt.json()["code"] == "IMPORT_RECEIPT_UNAVAILABLE"

    # 预检取消时未保存映射，重试应回退到预检建议映射并可成功导入
    retried = client.post(f"/api/v1/imports/{job_id}/retry", headers=ENGINEER)
    assert retried.status_code == 200, retried.text
    new_job = retried.json()["id"]
    assert new_job != job_id and retried.json()["retried_from"] == job_id
    final = wait_job(client, new_job)
    assert final["status"] == "succeeded" and final["stats"]["created"] == 1
    assert count(Product, grade_code="PRE-CANCEL") == 1


def test_resume_paused_job_without_worker_redispatches(client):
    """模拟服务重启后 paused 任务没有后台线程：resume 应设置 running 并重新提交后台处理。"""
    rows = [product_row(grade="RESUME-1", name="重启恢复 1"), product_row(grade="RESUME-2", name="重启恢复 2")]
    response = precheck(client, "product", rows, PRODUCT_HEADERS)
    job_id = response.json()["id"]
    # 直接构造“已暂停但无 worker”的持久化状态（正常暂停时 worker 会存活轮询）
    s = session()
    try:
        job = s.get(ImportJob, job_id)
        job.status = "paused"
        job.mapping_json = response.json()["precheck"]["suggested_mapping"]
        job.dedupe_policy = "skip"
        s.commit()
    finally:
        s.close()
    assert import_service.is_job_active(job_id) is False
    assert count(Product, grade_code__like="RESUME-%") == 0

    resumed = client.post(f"/api/v1/imports/{job_id}/resume", headers=ENGINEER)
    assert resumed.status_code == 200, resumed.text
    assert resumed.json()["status"] in ("running", "queued")
    final = wait_job(client, job_id)
    assert final["status"] == "succeeded" and final["stats"]["created"] == 2
    assert final["processed_rows"] == 2 and final["progress"] == 100
    assert count(Product, grade_code__like="RESUME-%") == 2


# ---------------------------------------------------------------- 回执/行结果/RBAC/幂等
def test_precheck_duplicate_conflict_hints_match_commit_on_demo_product_sample(client):
    raw = (SAMPLES / "import_products.csv").read_bytes()
    response = precheck(client, "product", [], PRODUCT_HEADERS, filename="import_products.csv", raw=raw)
    assert response.status_code == 200, response.text
    body = response.json()
    pre = body["precheck"]
    assert pre["row_count"] == 5 and pre["missing_required_columns"] == []
    hints = {(w["row_no"], w["code"]) for w in pre["warnings"]}
    assert (3, "DUPLICATE_HINT") in hints  # 文件内第 2 行与第 1 行同键同值
    assert (4, "CONFLICT_HINT") in hints  # 同键异值（HIPS-300 改名称/成本）
    assert (5, "REQUIRED_FIELD_MISSING") in hints  # 缺基体聚合物且成本为负
    assert pre["dedupe_preview"] == {
        "total": 5, "created": 2, "updated": 0, "duplicate": 1,
        "pending_confirmation": 1, "compliance_failed": 1, "errors": 0,
    }
    # 预检的模拟事务已回滚：没有主数据/行结果写入
    assert count(Product) == 0 and count(ImportRow) == 0

    result = commit(client, body["id"], {"dedupe_policy": "skip", "mode": "sync"}).json()
    assert result["status"] == "partial"
    assert result["stats"]["created"] == 2 and result["stats"]["duplicate"] == 1
    assert result["stats"]["pending_confirmation"] == 1 and result["stats"]["compliance_failed"] == 1
    assert count(Product) == 2


def test_demo_sample_files_import_all_kinds(client):
    # 为物性/配方/工艺样例准备产品 ABS-500（与演示种子一致）
    seed_product(grade="ABS-500", polymer="ABS", supplier="海川塑料（演示）", color="本色", name="ABS-500 演示基材")

    def _sample(kind, filename, policy="skip"):
        raw = (SAMPLES / filename).read_bytes()
        response = precheck(client, kind, [], templates.TEMPLATE_HEADERS[kind], filename=filename, raw=raw)
        assert response.status_code == 200, f"{filename}: {response.text}"
        body = response.json()
        assert body["precheck"]["missing_required_columns"] == [], filename
        result = commit(client, body["id"], {"dedupe_policy": policy, "mode": "sync"})
        assert result.status_code == 200, f"{filename}: {result.text}"
        return body, result.json()

    # 物性样例：3 行有效（density/mfi/ul94），psi 单位与缺条件 hdt 被拦截
    body, result = _sample("property", "import_properties.csv")
    assert body["precheck"]["dedupe_preview"]["created"] == 3 and body["precheck"]["dedupe_preview"]["compliance_failed"] == 2
    assert result["status"] == "partial"
    assert result["stats"]["created"] == 3 and result["stats"]["compliance_failed"] == 2
    values = all_rows(PropertyValue)
    assert len(values) == 3
    assert {v.property_code for v in values} == {"density", "mfi", "ul94"}
    assert all(v.status == "draft" and v.product_id for v in values)
    density = next(v for v in values if v.property_code == "density")
    assert density.unit == "g/cm³" and density.value_num == 1.05
    assert str(density.valid_until) == "2027-12-31"
    ul94 = next(v for v in values if v.property_code == "ul94")
    assert ul94.value_text == "V-0" and ul94.condition_json == {"thickness_mm": 1.5, "color": "米白"}
    prop_rows = {item["row_no"]: item for item in client.get(f"/api/v1/imports/{result['id']}/rows?page_size=100", headers=ENGINEER).json()["items"]}
    assert prop_rows[4]["status"] == "compliance_failed" and prop_rows[4]["error_code"] == "UNIT_INVALID"
    assert prop_rows[5]["status"] == "compliance_failed" and prop_rows[5]["error_code"] == "CONDITION_MISSING"

    # 配方样例：ABS-500-R2 合计 100% 通过 4 行；ABS-500-BAD 合计 90% 被拦截 2 行
    body, result = _sample("formula", "import_formula.csv")
    assert body["precheck"]["dedupe_preview"]["created"] == 4 and body["precheck"]["dedupe_preview"]["compliance_failed"] == 2
    assert result["status"] == "partial"
    assert result["stats"]["created"] == 4 and result["stats"]["compliance_failed"] == 2
    versions = all_rows(FormulaVersion)
    assert len(versions) == 1 and versions[0].formula_code == "ABS-500-R2" and versions[0].total_pct == 100.0
    assert count(FormulaComponent) == 4
    assert count(FormulaVersion, formula_code="ABS-500-BAD") == 0

    # 工艺样例：ABS-500-STD 4 行通过；ABS-500-BAD 上下界倒置被拦截
    body, result = _sample("process", "import_process.csv")
    assert body["precheck"]["dedupe_preview"]["created"] == 4 and body["precheck"]["dedupe_preview"]["compliance_failed"] == 1
    assert result["status"] == "partial"
    assert result["stats"]["created"] == 4 and result["stats"]["compliance_failed"] == 1
    windows = all_rows(ProcessWindow)
    assert len(windows) == 4
    assert {w.window_group_id for w in windows} == {windows[0].window_group_id}
    assert all(w.status == "draft" and (w.applicability_json or {}).get("window_code") == "ABS-500-STD" for w in windows)
    bad_process = next(item for item in client.get(f"/api/v1/imports/{result['id']}/rows?page_size=100", headers=ENGINEER).json()["items"] if item["row_no"] == 6)
    assert bad_process["status"] == "compliance_failed" and bad_process["error_code"] == "PROCESS_RANGE_INVALID"

    # 专利/标准样例 2 行、文献样例 1 行：待审核候选，不直接发布
    body, result = _sample("patent", "import_patents.csv")
    assert result["status"] == "succeeded" and result["stats"]["created"] == 2
    assert count(KnowledgeAsset, asset_type="patent") == 1 and count(KnowledgeAsset, asset_type="standard") == 1
    body, result = _sample("literature", "import_literature.csv")
    assert result["status"] == "succeeded" and result["stats"]["created"] == 1
    lit = all_rows(KnowledgeAsset, asset_type="literature")[0]
    assert lit.asset_key == "literature:10.0000/xiaosu.demo.2026.01" and lit.status == "pending_review"
    assert lit.metadata_json["year"] == 2026
    assert count(KnowledgeAsset) == 3


# ---------------------------------------------------------------- 回执/行结果/RBAC/幂等
def test_rows_and_receipts_errors_duplicates_pending_success(client):
    rows = [
        product_row(grade="R-001", name="回执测试 A"),
        product_row(grade="R-001", name="回执测试 A-冲突"),
        row_for("product", supplier="万华化学", grade_code="R-002", polymer_code="PA66", color="本色"),  # 缺 name
        product_row(grade="R-001", name="回执测试 A"),  # 与第 1 行重复
    ]
    response = precheck(client, "product", rows, PRODUCT_HEADERS)
    assert response.status_code == 200, response.text
    job_id = response.json()["id"]
    body = commit(client, job_id, {"dedupe_policy": "manual", "mode": "sync"}).json()
    assert body["status"] == "partial", body
    assert body["stats"]["total"] == 4 and body["stats"]["created"] == 1
    assert body["stats"]["pending_confirmation"] == 1 and body["stats"]["compliance_failed"] == 1 and body["stats"]["duplicate"] == 1
    assert body["stats"]["success"] == 1 and body["stats"]["errors"] == 0
    assert body["row_counts_by_status"] == {
        "pending": 0, "created": 1, "updated": 0, "duplicate": 1,
        "pending_confirmation": 1, "compliance_failed": 1, "error": 0,
    }
    assert body["receipt_available"] is True and body["can_retry"] is True

    # 行结果：分页与状态筛选
    page_all = client.get(f"/api/v1/imports/{job_id}/rows?page=1&page_size=2", headers=ENGINEER).json()
    assert page_all["total"] == 4 and page_all["page"] == 1 and page_all["page_size"] == 2
    assert [item["row_no"] for item in page_all["items"]] == [2, 3]
    page_two = client.get(f"/api/v1/imports/{job_id}/rows?page=2&page_size=2", headers=ENGINEER).json()
    assert [item["row_no"] for item in page_two["items"]] == [4, 5]
    pending_rows = client.get(f"/api/v1/imports/{job_id}/rows?status=pending_confirmation", headers=ENGINEER).json()
    assert pending_rows["total"] == 1 and pending_rows["items"][0]["row_no"] == 3
    failed_rows = client.get(f"/api/v1/imports/{job_id}/rows?status=compliance_failed", headers=ENGINEER).json()
    assert failed_rows["total"] == 1 and failed_rows["items"][0]["row_no"] == 4
    assert failed_rows["items"][0]["error_column"] == "name" and failed_rows["items"][0]["error_code"] == "REQUIRED_FIELD_MISSING"
    assert "name" in failed_rows["items"][0]["error_message"]
    assert client.get(f"/api/v1/imports/{job_id}/rows?status=nonsense", headers=ENGINEER).status_code == 422

    # 错误回执 CSV
    errors_csv = client.get(f"/api/v1/imports/{job_id}/receipt?type=errors&format=csv", headers=ENGINEER)
    assert errors_csv.status_code == 200, errors_csv.text
    assert errors_csv.headers["content-type"].startswith("text/csv")
    assert f'filename="import-{job_id}-errors.csv"' in errors_csv.headers["content-disposition"]
    assert errors_csv.content.startswith(b"\xef\xbb\xbf")
    parsed = list(csv.DictReader(io.StringIO(errors_csv.content.decode("utf-8-sig"))))
    assert len(parsed) == 1
    err = parsed[0]
    assert err["row_no"] == "4" and err["status"] == "compliance_failed"
    assert err["error_column"] == "name" and err["error_code"] == "REQUIRED_FIELD_MISSING"
    assert "name" in err["error_message"]
    assert err["supplier"] == "万华化学" and err["grade_code"] == "R-002" and err["polymer_code"] == "PA66"
    header_names = list(parsed[0].keys())
    assert header_names[:5] == ["row_no", "status", "error_column", "error_code", "error_message"]
    assert all(col in header_names for col in PRODUCT_HEADERS)

    # 错误回执 XLSX
    errors_xlsx = client.get(f"/api/v1/imports/{job_id}/receipt?type=errors&format=xlsx", headers=ENGINEER)
    assert errors_xlsx.status_code == 200
    assert "spreadsheetml" in errors_xlsx.headers["content-type"]
    assert f'filename="import-{job_id}-errors.xlsx"' in errors_xlsx.headers["content-disposition"]
    wb = load_workbook(io.BytesIO(errors_xlsx.content), read_only=True)
    ws = wb.active
    xlsx_rows = list(ws.iter_rows(values_only=True))
    wb.close()
    assert list(xlsx_rows[0])[:5] == ["row_no", "status", "error_column", "error_code", "error_message"]
    assert len(xlsx_rows) == 2 and xlsx_rows[1][0] == 4 and xlsx_rows[1][1] == "compliance_failed"
    assert xlsx_rows[1][2] == "name" and xlsx_rows[1][3] == "REQUIRED_FIELD_MISSING"

    # 重复 / 待确认 / 成功 / 全部
    dup_csv = client.get(f"/api/v1/imports/{job_id}/receipt?type=duplicates", headers=ENGINEER)
    dup_rows = list(csv.DictReader(io.StringIO(dup_csv.content.decode("utf-8-sig"))))
    assert len(dup_rows) == 1 and dup_rows[0]["row_no"] == "5" and dup_rows[0]["status"] == "duplicate"
    assert dup_rows[0]["error_code"] == "" and dup_rows[0]["error_column"] == ""
    pending_csv = client.get(f"/api/v1/imports/{job_id}/receipt?type=pending", headers=ENGINEER)
    pending_parsed = list(csv.DictReader(io.StringIO(pending_csv.content.decode("utf-8-sig"))))
    assert len(pending_parsed) == 1 and pending_parsed[0]["row_no"] == "3"
    assert pending_parsed[0]["status"] == "pending_confirmation" and pending_parsed[0]["error_code"] == "PENDING_CONFIRMATION"
    success_csv = client.get(f"/api/v1/imports/{job_id}/receipt?type=success", headers=ENGINEER)
    success_parsed = list(csv.DictReader(io.StringIO(success_csv.content.decode("utf-8-sig"))))
    assert len(success_parsed) == 1 and success_parsed[0]["row_no"] == "2" and success_parsed[0]["status"] == "created"
    all_csv = client.get(f"/api/v1/imports/{job_id}/receipt?type=all&format=csv", headers=ENGINEER)
    all_parsed = list(csv.DictReader(io.StringIO(all_csv.content.decode("utf-8-sig"))))
    assert len(all_parsed) == 4 and [r["row_no"] for r in all_parsed] == ["2", "3", "4", "5"]
    # 默认 type=errors
    default_receipt = client.get(f"/api/v1/imports/{job_id}/receipt", headers=ENGINEER)
    assert list(csv.DictReader(io.StringIO(default_receipt.content.decode("utf-8-sig")))) == parsed

    # 非法回执类型/格式；未完成任务的回执
    assert client.get(f"/api/v1/imports/{job_id}/receipt?type=nope", headers=ENGINEER).status_code == 422
    assert client.get(f"/api/v1/imports/{job_id}/receipt?format=pdf", headers=ENGINEER).status_code == 422
    pre = precheck(client, "product", [product_row(grade="R-003")], PRODUCT_HEADERS)
    pre_receipt = client.get(f"/api/v1/imports/{pre.json()['id']}/receipt", headers=ENGINEER)
    assert pre_receipt.status_code == 409 and pre_receipt.json()["code"] == "INVALID_STATE_TRANSITION"

    # 回执导出写审计
    s = session()
    try:
        exports = s.scalar(select(func.count()).select_from(AuditEvent).where(AuditEvent.action == "import.receipt_export", AuditEvent.object_id == job_id))
        assert exports == 7  # errors csv/xlsx + duplicates + pending + success + all + default；非法请求不写审计
    finally:
        s.close()


def test_receipt_exports_neutralize_spreadsheet_formula_injection(client):
    dangerous = "=HYPERLINK(\"http://example.invalid\",\"click\")"
    body = import_sync(client, "product", [product_row(grade="FORMULA-INJ-1", name=dangerous)], PRODUCT_HEADERS)
    assert body["status"] == "succeeded"
    job_id = body["id"]

    csv_response = client.get(f"/api/v1/imports/{job_id}/receipt?type=success", headers=ENGINEER)
    assert csv_response.status_code == 200
    parsed = list(csv.DictReader(io.StringIO(csv_response.content.decode("utf-8-sig"))))
    assert len(parsed) == 1
    assert parsed[0]["name"] == "'" + dangerous
    assert parsed[0]["grade_code"] == "FORMULA-INJ-1"

    xlsx_response = client.get(f"/api/v1/imports/{job_id}/receipt?type=success&format=xlsx", headers=ENGINEER)
    assert xlsx_response.status_code == 200
    wb = load_workbook(io.BytesIO(xlsx_response.content), read_only=False)
    ws = wb.active
    headers = [cell.value for cell in ws[1]]
    name_col = headers.index("name") + 1
    cell = ws.cell(row=2, column=name_col)
    assert cell.value == "'" + dangerous
    assert cell.data_type == "s"  # 不写成公式
    wb.close()


def test_role_permissions_state_conflicts_and_not_found(client):
    # 写权限：viewer/sales/quality 无 imports.write
    for headers in (VIEWER, SALES, QUALITY):
        response = precheck(client, "product", [product_row()], PRODUCT_HEADERS, user=headers)
        assert response.status_code == 403, headers
        assert response.json()["code"] == "FORBIDDEN"
    assert count(ImportJob) == 0

    response = precheck(client, "product", [product_row(grade="RBAC-1")], PRODUCT_HEADERS)
    assert response.status_code == 200
    job_id = response.json()["id"]
    # 读权限：engineer/admin 可读；viewer/sales/quality 无 imports.read
    for headers in (ENGINEER, ADMIN, KNOWLEDGE):
        assert client.get(f"/api/v1/imports/{job_id}", headers=headers).status_code == 200, headers
        assert client.get("/api/v1/imports", headers=headers).status_code == 200, headers
        assert client.get(f"/api/v1/imports/{job_id}/rows", headers=headers).status_code == 200, headers
    for headers in (VIEWER, SALES, QUALITY):
        assert client.get(f"/api/v1/imports/{job_id}", headers=headers).status_code == 403, headers
        assert client.get("/api/v1/imports", headers=headers).status_code == 403, headers
        assert client.get(f"/api/v1/imports/{job_id}/receipt", headers=headers).status_code == 403, headers
        assert client.post(f"/api/v1/imports/{job_id}/pause", headers=headers).status_code == 403, headers
        assert client.post(f"/api/v1/imports/{job_id}/cancel", headers=headers).status_code == 403, headers
    # 写权限用户（knowledge_admin）不是发起人：读取可以，提交被拒；管理员可代为提交
    assert commit(client, job_id, {"mode": "sync"}, user=KNOWLEDGE).status_code == 403

    # 不存在 / 跨租户不可见 -> 404
    assert client.get("/api/v1/imports/no-such-job", headers=ENGINEER).status_code == 404
    assert client.get("/api/v1/imports/no-such-job/rows", headers=ENGINEER).status_code == 404
    assert client.get("/api/v1/imports/no-such-job/receipt", headers=ENGINEER).status_code == 404
    assert commit(client, "no-such-job", {"mode": "sync"}).status_code == 404

    # 预检任务不可暂停/恢复/重试；不可重复提交
    pause = client.post(f"/api/v1/imports/{job_id}/pause", headers=ENGINEER)
    assert pause.status_code == 409 and pause.json()["code"] == "INVALID_STATE_TRANSITION"
    resume = client.post(f"/api/v1/imports/{job_id}/resume", headers=ENGINEER)
    assert resume.status_code == 409 and resume.json()["code"] == "INVALID_STATE_TRANSITION"
    retry = client.post(f"/api/v1/imports/{job_id}/retry", headers=ENGINEER)
    assert retry.status_code == 409 and retry.json()["code"] == "INVALID_STATE_TRANSITION"

    # 管理员提交后，再次提交同一任务 -> 409；任务列表筛选
    ok = commit(client, job_id, {"mode": "sync", "dedupe_policy": "skip"}, user=ADMIN)
    assert ok.status_code == 200 and ok.json()["status"] == "succeeded"
    again = commit(client, job_id, {"mode": "sync"}, user=ADMIN)
    assert again.status_code == 409 and again.json()["code"] == "INVALID_STATE_TRANSITION"
    listing = client.get("/api/v1/imports?status=succeeded&kind=product&page=1&page_size=10", headers=ENGINEER)
    assert listing.status_code == 200
    lb = listing.json()
    assert lb["total"] == 1 and len(lb["items"]) == 1 and lb["items"][0]["id"] == job_id
    assert lb["items"][0]["status"] == "succeeded" and lb["items"][0]["stats"]["created"] == 1
    assert lb["items"][0]["progress"] == 100 and "precheck" not in lb["items"][0]
    assert client.get("/api/v1/imports?status=bogus", headers=ENGINEER).status_code == 422
    assert client.get("/api/v1/imports?kind=bogus", headers=ENGINEER).status_code == 422
    empty = client.get("/api/v1/imports?status=failed", headers=ENGINEER).json()
    assert empty["total"] == 0 and empty["items"] == []


def test_commit_idempotency_key_replays_without_duplicate_writes(client):
    response = precheck(client, "product", [product_row(grade="IDEM-1", name="幂等 1"), product_row(grade="IDEM-2", name="幂等 2")], PRODUCT_HEADERS)
    job_id = response.json()["id"]
    headers = {**ENGINEER, "Idempotency-Key": "import-commit-key-1"}
    payload = {"dedupe_policy": "skip", "mode": "sync"}
    first = client.post(f"/api/v1/imports/{job_id}/commit", json=payload, headers=headers)
    assert first.status_code == 200, first.text
    assert first.json()["status"] == "succeeded" and first.json()["stats"]["created"] == 2
    assert "X-Idempotent-Replay" not in first.headers
    second = client.post(f"/api/v1/imports/{job_id}/commit", json=payload, headers=headers)
    assert second.status_code == 200
    assert second.headers.get("X-Idempotent-Replay") == "true"
    assert second.json() == first.json()
    assert count(Product) == 2
    assert count(ImportRow) == 2
    assert count(AuditEvent, action="import.commit") == 1

    third = client.post(f"/api/v1/imports/{job_id}/commit", json={"dedupe_policy": "manual", "mode": "sync"}, headers=headers)
    assert third.status_code == 409 and third.json()["code"] == "IDEMPOTENCY_KEY_REUSED"
    assert count(Product) == 2
