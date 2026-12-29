"""定时任务与任务日志测试：cron 校验、手工运行、到期扫描、重试/死信、调度扫描。"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.constants import DEMO_USER_IDS
from app.models import (
    AuditEvent,
    ImportJob,
    KnowledgeAsset,
    Notification,
    Product,
    PropertyValue,
    ScheduledJob,
    TaskRun,
    User,
)
from app.services import governance as gov
from app.services import governance_ops as ops


def H(role: str) -> dict[str, str]:
    return {"X-Xiaosu-User": DEMO_USER_IDS[role]}


def _seed_expiring(db):
    today = datetime.now(timezone.utc).date()
    db.add_all(
        [
            KnowledgeAsset(id="ka-expired", tenant_id="tenant_demo", asset_key="ka-exp", asset_type="tds", title="过期 TDS", version_no=1, status="published", valid_to=today - timedelta(days=1)),
            KnowledgeAsset(id="ka-valid", tenant_id="tenant_demo", asset_key="ka-valid", asset_type="tds", title="有效 TDS", version_no=1, status="published", valid_to=today + timedelta(days=30)),
            KnowledgeAsset(id="ka-draft", tenant_id="tenant_demo", asset_key="ka-draft", asset_type="tds", title="草稿", version_no=1, status="pending_review", valid_to=today - timedelta(days=1)),
        ]
    )
    db.add_all(
        [
            Product(id="prod-expired", tenant_id="tenant_demo", grade_code="OLD-001", name="过期产品", supplier="演示供应商", polymer_code="PA66", status="published", valid_to=today - timedelta(days=1)),
            Product(id="prod-valid", tenant_id="tenant_demo", grade_code="NEW-001", name="有效产品", supplier="演示供应商", polymer_code="PA66", status="published", valid_to=today + timedelta(days=30)),
        ]
    )
    db.flush()
    db.add_all(
        [
            PropertyValue(id="pv-expired", tenant_id="tenant_demo", product_id="prod-expired", property_code="density", property_name="密度", value_num=1.2, unit="g/cm³", status="published", valid_until=today - timedelta(days=1)),
            PropertyValue(id="pv-valid", tenant_id="tenant_demo", product_id="prod-valid", property_code="density", property_name="密度", value_num=1.3, unit="g/cm³", status="published", valid_until=None),
        ]
    )
    db.commit()


def _create_schedule(client, **payload):
    body = {"code": "property-expiry-scan", "name": "到期扫描", "cron": "30 9 * * *", "timezone": "Asia/Shanghai"}
    body.update(payload)
    return client.post("/api/v1/schedules", headers=H("admin"), json=body)


def test_schedule_crud_cron_validation_and_audit(client, db):
    assert client.get("/api/v1/schedules", headers=H("sales")).status_code == 403
    assert client.post("/api/v1/schedules", headers=H("sales"), json={"code": "x", "name": "x", "cron": "* * * * *"}).status_code == 403

    r = _create_schedule(client, code="property-expiry-scan", name="到期扫描", description="每日扫描过期", owner_id="user-admin")
    assert r.status_code == 200, r.text
    item = r.json()
    assert item["code"] == "property-expiry-scan" and item["name"] == "到期扫描"
    assert item["enabled"] is True and item["retry_limit"] == 2 and item["timeout_seconds"] == 300
    assert item["owner_id"] == "user-admin" and item["owner_name"] == "李工"
    assert item["description"] == "每日扫描过期"
    job_id = item["id"]
    nxt = datetime.fromisoformat(item["next_run_at"])
    assert nxt.utcoffset() == timedelta(0)
    assert nxt.hour == 1 and nxt.minute == 30  # 09:30 Asia/Shanghai == 01:30 UTC
    assert nxt > datetime.now(timezone.utc)

    listed = client.get("/api/v1/schedules", headers=H("admin")).json()["items"]
    assert [s["id"] for s in listed] == [job_id]
    assert listed[0]["next_run_at"] == item["next_run_at"]

    # 编码唯一 / cron / 时区 / 字段校验
    r = _create_schedule(client, code="property-expiry-scan", name="重复")
    assert r.status_code == 409 and r.json()["code"] == "DUPLICATE_CODE"
    r = _create_schedule(client, code="bad-cron", name="坏 cron", cron="not a cron")
    assert r.status_code == 422 and r.json()["code"] == "INVALID_CRON"
    assert r.json()["errors"][0]["field"] == "cron"
    r = _create_schedule(client, code="bad-tz", name="坏时区", timezone="Mars/Olympus")
    assert r.status_code == 422 and r.json()["code"] == "INVALID_TIMEZONE"
    assert r.json()["errors"][0]["field"] == "timezone"
    r = _create_schedule(client, code="bad-owner", name="坏负责人", owner_id="no-such-user")
    assert r.status_code == 422 and r.json()["errors"][0]["field"] == "owner_id"
    r = _create_schedule(client, code="bad-retry", name="坏重试", retry_limit=99)
    assert r.status_code == 422
    assert len(client.get("/api/v1/schedules", headers=H("admin")).json()["items"]) == 1

    # 修改 cron：下次运行时间重算
    r = client.patch(f"/api/v1/schedules/{job_id}", headers=H("admin"), json={"cron": "0 8 * * *"})
    assert r.status_code == 200
    nxt = datetime.fromisoformat(r.json()["next_run_at"])
    assert nxt.hour == 0 and nxt.minute == 0  # 08:00 Asia/Shanghai == 00:00 UTC
    # 停用：next_run_at 置空
    r = client.patch(f"/api/v1/schedules/{job_id}", headers=H("admin"), json={"enabled": False})
    assert r.status_code == 200 and r.json()["enabled"] is False and r.json()["next_run_at"] is None
    # 无效修改被拒绝且不覆盖原值
    r = client.patch(f"/api/v1/schedules/{job_id}", headers=H("admin"), json={"cron": "99 99 * * *"})
    assert r.status_code == 422 and r.json()["code"] == "INVALID_CRON"
    assert client.get("/api/v1/schedules", headers=H("admin")).json()["items"][0]["cron"] == "0 8 * * *"
    # 重新启用 + 时区修改 + 其余字段
    r = client.patch(
        f"/api/v1/schedules/{job_id}", headers=H("admin"),
        json={"enabled": True, "timezone": "UTC", "name": "到期扫描（UTC）", "description": None, "retry_limit": 3, "timeout_seconds": 120, "owner_id": "user-knowledge"},
    )
    assert r.status_code == 200, r.text
    updated = r.json()
    assert updated["enabled"] is True and updated["next_run_at"] is not None
    assert updated["name"] == "到期扫描（UTC）" and updated["description"] == ""
    assert updated["timezone"] == "UTC" and updated["retry_limit"] == 3 and updated["timeout_seconds"] == 120
    assert updated["owner_id"] == "user-knowledge" and updated["owner_name"] == "周老师"
    assert datetime.fromisoformat(updated["next_run_at"]).hour == 8
    assert client.patch("/api/v1/schedules/does-not-exist", headers=H("admin"), json={"name": "X"}).status_code == 404
    # code 不在可编辑字段内：忽略该字段，任务编码保持不变
    r = client.patch(f"/api/v1/schedules/{job_id}", headers=H("admin"), json={"code": "hack"})
    assert r.status_code == 200 and r.json()["code"] == "property-expiry-scan"

    # 删除
    r = client.delete(f"/api/v1/schedules/{job_id}", headers=H("admin"))
    assert r.status_code == 200 and r.json() == {"deleted": True, "id": job_id}
    assert client.get("/api/v1/schedules", headers=H("admin")).json()["items"] == []
    assert client.delete(f"/api/v1/schedules/{job_id}", headers=H("admin")).status_code == 404

    db.expire_all()
    actions = [e.action for e in db.scalars(select(AuditEvent).where(AuditEvent.object_type == "schedule")).all()]
    assert actions.count("schedule.create") == 1
    assert actions.count("schedule.update") >= 3
    assert actions.count("schedule.delete") == 1


def test_manual_run_expiry_scan_updates_data_notifications_and_tasks(client, db):
    _seed_expiring(db)
    created = _create_schedule(client).json()
    job_id = created["id"]

    r = client.post(f"/api/v1/schedules/{job_id}/run", headers=H("admin"))
    assert r.status_code == 200, r.text
    run = r.json()
    assert run["job_code"] == "property-expiry-scan" and run["job_name"] == "到期扫描"
    assert run["status"] == "succeeded" and run["trigger"] == "manual"
    assert run["attempt"] == 1 and run["requested_by"] == "user-admin"
    assert run["started_at"] and run["finished_at"] and run["duration_ms"] is not None
    assert run["summary"].startswith("物性/产品/知识到期扫描")
    assert "知识 1 项" in run["summary"] and "产品 1 项" in run["summary"] and "物性 1 项" in run["summary"]
    detail = run["detail_json"]
    assert detail["expired_assets"] == 1 and detail["expired_products"] == 1 and detail["expired_property_values"] == 1
    assert detail["notified_users"] == 2 and detail["scan_date"]

    # 过期数据被标记 expired；有效数据与未发布草稿不受影响
    db.expire_all()
    assert db.get(KnowledgeAsset, "ka-expired").status == "expired"
    assert db.get(KnowledgeAsset, "ka-valid").status == "published"
    assert db.get(KnowledgeAsset, "ka-draft").status == "pending_review"
    assert db.get(Product, "prod-expired").status == "expired"
    assert db.get(Product, "prod-valid").status == "published"
    assert db.get(PropertyValue, "pv-expired").status == "expired"
    assert db.get(PropertyValue, "pv-valid").status == "published"

    # 通知：知识管理员 + 管理员各一条；正文最小化，仅计数与受控链接
    notes = db.scalars(select(Notification).where(Notification.category == "expiry")).all()
    assert {n.user_id for n in notes} == {"user-knowledge", "user-admin"}
    for note in notes:
        assert note.title == "到期扫描：3 项已标记过期"
        assert "知识 1 项" in note.body and "产品 1 项" in note.body and "物性 1 项" in note.body
        assert note.link == "/knowledge?status=expired"
        assert note.read_at is None
        assert "过期 TDS" not in note.body  # 不携带文档标题等非必要信息

    job = db.get(ScheduledJob, job_id)
    assert job.last_run_at is not None and job.last_status == "succeeded"
    assert job.last_summary == run["summary"]
    # 手工运行不改变已计划的下次运行时间
    assert job.next_run_at is not None
    assert job.next_run_at == datetime.fromisoformat(created["next_run_at"])

    # 任务日志：admin/quality 可查，销售不可查；过滤与详情
    assert client.get("/api/v1/tasks", headers=H("sales")).status_code == 403
    r = client.get("/api/v1/tasks", headers=H("quality"), params={"job_code": "property-expiry-scan", "trigger": "manual", "status": "succeeded"})
    assert r.status_code == 200
    data = r.json()
    assert data["total"] == 1 and data["page"] == 1 and data["page_size"] == 20
    assert data["items"][0]["id"] == run["id"] and data["items"][0]["job_name"] == "到期扫描"
    assert data["items"][0]["status_label"] == "成功"
    r = client.get(f"/api/v1/tasks/{run['id']}", headers=H("admin"))
    assert r.status_code == 200
    assert r.json()["detail_json"]["expired_assets"] == 1
    assert client.get("/api/v1/tasks/does-not-exist", headers=H("admin")).status_code == 404

    # 手工运行审计：schedule.run + task.run
    db.expire_all()
    schedule_run = db.scalar(select(AuditEvent).where(AuditEvent.action == "schedule.run"))
    assert schedule_run is not None and schedule_run.actor_id == "user-admin"
    assert schedule_run.object_id == job_id and schedule_run.detail_json["task_run_id"] == run["id"]
    task_run = db.scalar(select(AuditEvent).where(AuditEvent.action == "task.run"))
    assert task_run is not None and task_run.result == "success" and task_run.actor_id == "user-admin"
    assert task_run.object_version == "1" and task_run.detail_json["status"] == "succeeded"


def test_retry_failure_dead_letter_and_cleanup(client, db, monkeypatch):
    # 未注册处理器：warning；可重试，新 TaskRun 独立且带 retry_of
    created = _create_schedule(client, code="unknown-handler", name="未知处理器").json()
    r = client.post(f"/api/v1/schedules/{created['id']}/run", headers=H("admin"))
    assert r.status_code == 200
    warning_run = r.json()
    assert warning_run["status"] == "warning"
    assert "未注册任务处理器" in warning_run["summary"]
    r = client.post(f"/api/v1/tasks/{warning_run['id']}/retry", headers=H("admin"))
    assert r.status_code == 200
    retried = r.json()
    assert retried["id"] != warning_run["id"]
    assert retried["attempt"] == 2 and retried["trigger"] == "retry"
    assert retried["status"] == "warning" and retried["job_code"] == "unknown-handler"
    assert retried["detail_json"]["retry_of"] == warning_run["id"]
    assert retried["dead_letter"] is False

    # 成功任务不可重试
    ok_job = _create_schedule(client, code="property-expiry-scan", name="到期扫描").json()
    ok_run = client.post(f"/api/v1/schedules/{ok_job['id']}/run", headers=H("admin")).json()
    assert ok_run["status"] == "succeeded"
    r = client.post(f"/api/v1/tasks/{ok_run['id']}/retry", headers=H("admin"))
    assert r.status_code == 409 and r.json()["code"] == "INVALID_STATE_TRANSITION"
    assert client.post("/api/v1/tasks/nope/retry", headers=H("admin")).status_code == 404
    assert client.post(f"/api/v1/tasks/{ok_run['id']}/retry", headers=H("sales")).status_code == 403

    # 处理器抛异常：failed + 死信（retry_limit=1）；摘要不泄露 URL 凭据/令牌
    def boom(db_session, job):
        raise RuntimeError("boom https://user:pass@internal.example/api?token=abc123")

    monkeypatch.setitem(ops.HANDLERS, "boom", boom)
    boom_job = _create_schedule(client, code="boom", name="会失败的任务", retry_limit=1).json()
    r = client.post(f"/api/v1/schedules/{boom_job['id']}/run", headers=H("admin"))
    assert r.status_code == 200
    failed = r.json()
    assert failed["status"] == "failed" and failed["dead_letter"] is True
    assert "任务执行失败：RuntimeError" in failed["summary"]
    assert "user:pass" not in failed["summary"] and "abc123" not in failed["summary"]
    assert "***" in failed["summary"]
    assert failed["detail_json"]["error_type"] == "RuntimeError"

    db.expire_all()
    job_row = db.get(ScheduledJob, boom_job["id"])
    assert job_row.last_status == "failed"
    run_row = db.get(TaskRun, failed["id"])
    assert run_row.status == "failed" and run_row.dead_letter is True
    # 失败审计 result=failed
    failed_events = db.scalars(select(AuditEvent).where(AuditEvent.action == "task.run", AuditEvent.result == "failed")).all()
    assert len(failed_events) == 1
    assert failed_events[0].object_id == failed["id"]
    assert "user:pass" not in str(failed_events[0].detail_json) and "abc123" not in str(failed_events[0].summary)

    # 人工重试仍失败：attempt=2，dead_letter 保持 true，审计 task.retry
    r = client.post(f"/api/v1/tasks/{failed['id']}/retry", headers=H("admin"))
    assert r.status_code == 200
    failed_retry = r.json()
    assert failed_retry["attempt"] == 2 and failed_retry["status"] == "failed"
    assert failed_retry["dead_letter"] is True
    assert failed_retry["detail_json"]["retry_of"] == failed["id"]
    retry_event = db.scalar(
        select(AuditEvent).where(AuditEvent.action == "task.retry", AuditEvent.object_id == failed_retry["id"])
    )
    assert retry_event is not None and retry_event.actor_id == "user-admin"
    assert retry_event.detail_json["retry_of"] == failed["id"]
    db.expire_all()
    assert db.get(TaskRun, failed_retry["id"]).attempt == 2

    # task-retry-cleanup：把达到重试上限的失败任务标记死信
    now = datetime.now(timezone.utc)
    db.add_all(
        [
            TaskRun(id="cleanup-hit", tenant_id="tenant_demo", job_code="property-expiry-scan", trigger="manual", status="failed", attempt=2, dead_letter=False, summary="达到上限", created_at=now - timedelta(minutes=10)),
            TaskRun(id="cleanup-miss", tenant_id="tenant_demo", job_code="property-expiry-scan", trigger="manual", status="failed", attempt=1, dead_letter=False, summary="尚未达到上限", created_at=now - timedelta(minutes=9)),
        ]
    )
    db.commit()
    cleanup_job = _create_schedule(client, code="task-retry-cleanup", name="重试清理").json()
    r = client.post(f"/api/v1/schedules/{cleanup_job['id']}/run", headers=H("admin"))
    assert r.status_code == 200
    cleanup = r.json()
    assert cleanup["status"] == "succeeded"
    assert cleanup["detail_json"]["marked"] == 1  # 仅 cleanup-hit 达到上限；boom 的失败运行已是死信
    db.expire_all()
    assert db.get(TaskRun, "cleanup-hit").dead_letter is True
    assert db.get(TaskRun, "cleanup-miss").dead_letter is False


def test_knowledge_review_reminder_and_degraded_handlers(client, db):
    today = datetime.now(timezone.utc).date()
    db.add_all(
        [
            KnowledgeAsset(id="ka-soon", tenant_id="tenant_demo", asset_key="ka-soon", asset_type="tds", title="即将到期", version_no=1, status="published", valid_to=today + timedelta(days=10)),
            KnowledgeAsset(id="ka-later", tenant_id="tenant_demo", asset_key="ka-later", asset_type="tds", title="较晚到期", version_no=1, status="published", valid_to=today + timedelta(days=90)),
        ]
    )
    db.commit()
    job = _create_schedule(client, code="knowledge-review-reminder", name="知识复审提醒", cron="0 9 * * *").json()
    r = client.post(f"/api/v1/schedules/{job['id']}/run", headers=H("admin"))
    assert r.status_code == 200
    first = r.json()
    assert first["status"] == "succeeded"
    assert first["detail_json"]["expiring_assets"] == 1 and first["detail_json"]["notified_users"] == 2
    assert "1 份文档将在 60 天内到期" in first["summary"]

    notes = db.scalars(select(Notification).where(Notification.category == "knowledge_expiry")).all()
    assert {n.user_id for n in notes} == {"user-knowledge", "user-admin"}
    assert all("即将到期" not in n.body for n in notes)  # 最小化：不列文档标题
    assert all(n.link == "/knowledge?filter=expiring" for n in notes)

    # 同日重复运行不重复通知
    second = client.post(f"/api/v1/schedules/{job['id']}/run", headers=H("admin")).json()
    assert second["status"] == "succeeded"
    assert second["detail_json"]["notified_users"] == 0
    assert "今日已提醒" in second["summary"]
    db.expire_all()
    assert len(db.scalars(select(Notification).where(Notification.category == "knowledge_expiry")).all()) == 2

    # 未配置外部数据源的处理器：warning 降级，不伪造成功
    for code, expected in [
        ("weknora-incremental-sync", "WeKnora 未配置，使用本地证据模式"),
        ("product-incremental-import", "未配置 PLM/ERP 数据源，跳过增量导入"),
        ("patent-legal-status-refresh", "未配置专利数据源，跳过刷新"),
    ]:
        created = _create_schedule(client, code=code, name=f"任务-{code}").json()
        r = client.post(f"/api/v1/schedules/{created['id']}/run", headers=H("admin"))
        assert r.status_code == 200
        run = r.json()
        assert run["status"] == "warning", run["summary"]
        assert expected in run["summary"]


def test_execute_due_jobs_scans_and_reschedules(db):
    now = datetime.now(timezone.utc)
    db.add_all(
        [
            ScheduledJob(id="due-job", tenant_id="tenant_demo", code="property-expiry-scan", name="到期扫描", cron="*/5 * * * *", timezone="Asia/Shanghai", enabled=True, next_run_at=now - timedelta(minutes=1)),
            ScheduledJob(id="future-job", tenant_id="tenant_demo", code="knowledge-review-reminder", name="未来任务", cron="0 9 * * *", timezone="Asia/Shanghai", enabled=True, next_run_at=now + timedelta(days=1)),
            ScheduledJob(id="disabled-job", tenant_id="tenant_demo", code="product-incremental-import", name="停用任务", cron="0 8 * * *", timezone="Asia/Shanghai", enabled=False, next_run_at=now - timedelta(minutes=1)),
        ]
    )
    db.commit()

    count = gov.execute_due_jobs()
    assert count == 1
    db.expire_all()
    due = db.get(ScheduledJob, "due-job")
    assert due.last_status == "succeeded" and due.last_run_at is not None
    assert due.next_run_at is not None and due.next_run_at > now
    assert due.last_summary.startswith("物性/产品/知识到期扫描")
    future = db.get(ScheduledJob, "future-job")
    assert future.last_run_at is None and future.last_status is None
    disabled = db.get(ScheduledJob, "disabled-job")
    assert disabled.last_run_at is None and disabled.next_run_at is not None

    runs = db.scalars(select(TaskRun).where(TaskRun.job_code == "property-expiry-scan")).all()
    assert len(runs) == 1
    assert runs[0].trigger == "schedule" and runs[0].attempt == 1
    assert runs[0].requested_by is None and runs[0].status == "succeeded"
    events = db.scalars(select(AuditEvent).where(AuditEvent.action == "task.run")).all()
    assert len(events) == 1 and events[0].actor_id is None and events[0].result == "success"
    assert events[0].detail_json["trigger"] == "schedule"

    # 下次运行时间未到，再次扫描不重复执行
    assert gov.execute_due_jobs() == 0


def test_weknora_incremental_sync_with_mock_adapter(client, db):
    r = client.put(
        "/api/v1/config", headers=H("admin"),
        json={
            "expected_version": 1,
            "connectors": {"weknora": {"base_url": "https://weknora.example.com", "api_key": "sk-sync-secret-1234", "kb_id": "kb-1", "config": {"mock": True}}},
        },
    )
    assert r.status_code == 200, r.text
    db.add_all(
        [
            KnowledgeAsset(id="ka-fail", tenant_id="tenant_demo", asset_key="ka-fail", asset_type="tds", title="同步失败文档", version_no=1, status="published", sync_status="failed"),
            KnowledgeAsset(id="ka-synced", tenant_id="tenant_demo", asset_key="ka-synced", asset_type="tds", title="已同步文档", version_no=1, status="published", sync_status="synced"),
            KnowledgeAsset(id="ka-pending", tenant_id="tenant_demo", asset_key="ka-pending", asset_type="tds", title="待审核文档", version_no=1, status="pending_review", sync_status="pending"),
        ]
    )
    db.commit()
    job = _create_schedule(client, code="weknora-incremental-sync", name="WeKnora 增量同步", cron="*/30 * * * *").json()
    r = client.post(f"/api/v1/schedules/{job['id']}/run", headers=H("admin"))
    assert r.status_code == 200, r.text
    run = r.json()
    assert run["status"] == "succeeded", run["summary"]
    assert run["detail_json"]["synced"] == 1 and run["detail_json"]["failed"] == 0
    assert run["detail_json"]["mock"] is True and run["detail_json"]["attempted"] == 1
    assert "WeKnora 增量同步" in run["summary"] and "Mock 模式" in run["summary"]
    assert "sk-sync-secret-1234" not in r.text

    # 仅已发布且 pending/failed 的文档参与同步；Mock 只记录映射，不写真实索引
    db.expire_all()
    synced_asset = db.get(KnowledgeAsset, "ka-fail")
    assert synced_asset.sync_status == "synced"
    assert synced_asset.weknora_doc_id == "mock-doc-ka-fail-v1"
    assert synced_asset.weknora_kb_id == "kb-1" and synced_asset.indexed_at is not None
    assert "sync_error" not in (synced_asset.metadata_json or {})
    assert db.get(KnowledgeAsset, "ka-pending").sync_status == "pending"  # 未发布不参与同步
    assert db.get(KnowledgeAsset, "ka-synced").weknora_doc_id is None

    # 无待同步文档时不再调用适配器，显式说明无待同步
    second = client.post(f"/api/v1/schedules/{job['id']}/run", headers=H("admin")).json()
    assert second["status"] == "succeeded"
    assert "无待同步" in second["summary"]
    assert second["detail_json"]["attempted"] == 0


def test_task_status_and_trigger_aliases_are_normalized(client, db):
    """种子/历史数据使用 success/scheduled；API 输出统一为 succeeded/schedule，筛选兼容两种写法。"""
    db.add(
        TaskRun(
            id="legacy-task", tenant_id="tenant_demo", job_code="property-expiry-scan", trigger="scheduled",
            status="success", summary="演示扫描完成", attempt=1, duration_ms=1200,
        )
    )
    db.commit()
    for params in ({"status": "succeeded", "trigger": "schedule"}, {"status": "success", "trigger": "scheduled"}):
        r = client.get("/api/v1/tasks", headers=H("admin"), params=params)
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["total"] == 1, params
        item = data["items"][0]
        assert item["id"] == "legacy-task"
        assert item["status"] == "succeeded" and item["status_label"] == "成功"
        assert item["trigger"] == "schedule"
    # 不匹配的状态/触发条件返回空
    assert client.get("/api/v1/tasks", headers=H("admin"), params={"status": "failed"}).json()["total"] == 0
    assert client.get("/api/v1/tasks", headers=H("admin"), params={"trigger": "manual"}).json()["total"] == 0


def test_execute_due_jobs_safe_without_tables():
    from app.db import drop_all

    drop_all()
    assert gov.execute_due_jobs() == 0
