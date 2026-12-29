"""治理能力测试：身份/演示模式、首页、配置密钥、用户、审计、通知、记忆。"""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from app.constants import DEMO_USER_IDS, ROLE_PERMISSIONS
from app.models import (
    AuditEvent,
    ConnectorConfig,
    Customer,
    FollowUp,
    ImportJob,
    KnowledgeAsset,
    MemoryEntry,
    Notification,
    Product,
    PropertyValue,
    Requirement,
    RequirementBaseline,
    ScheduledJob,
    Scheme,
    SystemSetting,
    TaskRun,
    User,
)
from app.security import decrypt_secret
from app.services.audit import write_audit
from app.services.governance import KPI_KEYS, notify


def H(role: str) -> dict[str, str]:
    return {"X-Xiaosu-User": DEMO_USER_IDS[role]}


# ================================================================ /me 与演示模式
def test_me_nav_permissions_and_unread(client, db):
    r = client.get("/api/v1/me", headers=H("admin"))
    assert r.status_code == 200
    me = r.json()
    assert me["user"]["id"] == "user-admin"
    assert me["user"]["role"] == "admin"
    assert me["user"]["role_label"] == "平台管理员"
    assert me["user"]["is_demo"] is True
    assert set(me["user"]) >= {"id", "name", "email", "role", "role_label", "title", "tenant_id", "is_demo"}
    assert me["permissions"] == ["*"]
    assert [n["id"] for n in me["nav"]] == ["home", "customers", "requirements", "knowledge", "masterData", "settings"]
    assert [n["order"] for n in me["nav"]] == [1, 2, 3, 4, 5, 6]
    assert all(n["visible"] for n in me["nav"])
    assert me["app_version"] == "0.1.0"
    assert me["demo_mode"] is True and me["demo_auth"] is True and me["source"] == "demo"
    assert me["tenant_id"] == "tenant_demo"
    assert me["tenant_name"] == "小塑 AI 演示租户"
    assert me["unread_notifications"] == 0

    sales_me = client.get("/api/v1/me", headers=H("sales")).json()
    assert sales_me["permissions"] == sorted(ROLE_PERMISSIONS["sales"])
    assert [n["id"] for n in sales_me["nav"]] == ["home", "customers", "requirements", "knowledge", "masterData", "settings"]
    settings_item = sales_me["nav"][-1]
    assert settings_item["visible"] is False and settings_item["adminOnly"] is True
    assert [n["visible"] for n in sales_me["nav"]].count(False) == 1

    # 未读通知：自己的 + 公共的（user_id 为空），不含他人的
    notify(db, "user-sales", "销售专属通知", "正文", "/customers", "general")
    notify(db, None, "公共通知", "正文", "/", "general")
    notify(db, "user-admin", "管理员专属通知", "正文", "/settings", "general")
    db.commit()
    sales_me = client.get("/api/v1/me", headers=H("sales")).json()
    assert sales_me["unread_notifications"] == 2
    admin_me = client.get("/api/v1/me", headers=H("admin")).json()
    assert admin_me["unread_notifications"] == 2


def test_demo_users_and_switch_audit(client, db):
    r = client.get("/api/v1/demo/users", headers=H("admin"))
    assert r.status_code == 200
    users = r.json()["users"]
    assert {u["id"] for u in users} == set(DEMO_USER_IDS.values())
    assert all({"id", "name", "role", "role_label", "title"} <= set(u) for u in users)

    # 前端同时发送 user_id 与 userId：以 user_id 为准，多余字段忽略
    r = client.post("/api/v1/demo/switch", headers=H("admin"), json={"user_id": "user-sales", "userId": "user-admin"})
    assert r.status_code == 200
    data = r.json()
    assert data["user"]["id"] == "user-sales"
    assert data["user"]["role"] == "sales"
    assert data["permissions"] == sorted(ROLE_PERMISSIONS["sales"])
    assert [n["id"] for n in data["nav"]][-1] == "settings"
    assert [n["visible"] for n in data["nav"]].count(False) == 1

    db.expire_all()
    event = db.scalar(select(AuditEvent).where(AuditEvent.action == "demo.identity.switch"))
    assert event is not None
    assert event.actor_id == "user-admin" and event.actor_role == "admin"
    assert event.result == "success"
    assert event.detail_json["target_user_id"] == "user-sales"
    assert event.detail_json["target_role"] == "sales"
    assert event.object_id == "user-sales"

    # 不存在的目标与停用的演示用户均不可切换，且不泄露原因
    assert client.post("/api/v1/demo/switch", headers=H("admin"), json={"user_id": "no-such-user"}).status_code == 404
    target = db.get(User, "user-sales")
    target.active = False
    db.commit()
    r = client.post("/api/v1/demo/switch", headers=H("admin"), json={"user_id": "user-sales"})
    assert r.status_code == 404 and r.json()["code"] == "DEMO_USER_NOT_FOUND"


def test_demo_endpoints_disabled_without_demo_auth(client, monkeypatch):
    import app.auth as auth_module
    import app.services.governance as gov
    from app.config import get_settings

    fake = replace(get_settings(), demo_auth=False)
    monkeypatch.setattr(auth_module, "get_settings", lambda: fake)
    monkeypatch.setattr(gov, "get_settings", lambda: fake)

    me = client.get("/api/v1/me", headers=H("admin"))
    assert me.status_code == 200
    assert me.json()["source"] == "idp"
    assert me.json()["demo_auth"] is False

    r = client.get("/api/v1/demo/users", headers=H("admin"))
    assert r.status_code == 403 and r.json()["code"] == "DEMO_MODE_DISABLED"
    r = client.post("/api/v1/demo/switch", headers=H("admin"), json={"user_id": "user-sales"})
    assert r.status_code == 403 and r.json()["code"] == "DEMO_MODE_DISABLED"


# ================================================================ 首页
def test_dashboard_empty(client):
    r = client.get("/api/v1/dashboard", headers=H("admin"))
    assert r.status_code == 200
    data = r.json()
    assert set(data["kpis"]) == set(KPI_KEYS)
    assert all(v == 0 for k, v in data["kpis"].items() if k != "data_completeness_pct")
    assert data["kpis"]["data_completeness_pct"] == 0.0
    assert set(data["kpi_meta"]) == set(KPI_KEYS)
    for meta in data["kpi_meta"].values():
        assert {"label", "definition", "time_window", "scope_note"} <= set(meta)
        assert meta["label"] and meta["definition"] and meta["time_window"] and meta["scope_note"]
    assert data["recent_requirements"] == []
    assert data["latest_tasks"] == []
    assert data["recent_tasks"] == data["latest_tasks"] and data["task_logs"] == data["latest_tasks"]
    assert data["scope"] == {
        "tenant_id": "tenant_demo", "user_id": "user-admin", "role": "admin", "role_label": "平台管理员",
    }
    assert data["generated_at"]
    assert data["app_version"] == "0.1.0"
    assert data["demo_mode"] is True


def _seed_dashboard(db):
    now = datetime.now(timezone.utc)
    today = now.date()
    db.add_all(
        [
            Customer(id="cust-sales", tenant_id="tenant_demo", name="销售客户", uscc="91330200MA2AAAAAA1", owner_id="user-sales", status="active"),
            Customer(id="cust-admin", tenant_id="tenant_demo", name="管理员客户", uscc="91330200MA2AAAAAA2", owner_id="user-admin", status="active"),
            Customer(id="cust-draft", tenant_id="tenant_demo", name="草稿客户", uscc="91330200MA2AAAAAA3", owner_id="user-sales", status="draft"),
            Customer(id="cust-archived", tenant_id="tenant_demo", name="归档客户", uscc="91330200MA2AAAAAA4", owner_id="user-sales", status="archived"),
        ]
    )
    db.flush()
    db.add_all(
        [
            FollowUp(id="fu-1", tenant_id="tenant_demo", customer_id="cust-sales", summary="待跟进 A", status="pending"),
            FollowUp(id="fu-2", tenant_id="tenant_demo", customer_id="cust-sales", summary="已记录", status="recorded"),
            FollowUp(id="fu-3", tenant_id="tenant_demo", customer_id="cust-admin", summary="待跟进 B", status="pending"),
            FollowUp(id="fu-4", tenant_id="tenant_demo", customer_id="cust-sales", summary="待跟进 C", status="pending"),
        ]
    )
    db.flush()
    db.add_all(
        [
            Requirement(id="req-1", tenant_id="tenant_demo", code="REQ-001", customer_id="cust-sales", title="耐热改性", owner_id="user-sales", status="matching", current_baseline_id="bl-1", updated_at=now - timedelta(hours=1)),
            Requirement(id="req-2", tenant_id="tenant_demo", code="REQ-002", customer_id="cust-sales", title="阻燃需求", owner_id="user-sales", status="clarifying", latest_scheme_id="scheme-r2", updated_at=now - timedelta(hours=2)),
            Requirement(id="req-3", tenant_id="tenant_demo", code="REQ-003", customer_id="cust-admin", title="已交付需求", owner_id="user-admin", status="delivered", latest_scheme_id="scheme-r3", updated_at=now - timedelta(hours=3)),
            Requirement(id="req-4", tenant_id="tenant_demo", code="REQ-004", customer_id="cust-sales", title="已取消需求", owner_id="user-sales", status="cancelled", updated_at=now - timedelta(hours=4)),
            Requirement(id="req-5", tenant_id="tenant_demo", code="REQ-005", customer_id="cust-admin", title="管理员进行中", owner_id="user-admin", status="matching", updated_at=now - timedelta(hours=5)),
        ]
    )
    db.flush()
    db.add_all(
        [
            RequirementBaseline(id="bl-1", tenant_id="tenant_demo", requirement_id="req-1", version_no=1, confirmed_by="user-sales", is_current=True),
            RequirementBaseline(id="bl-2", tenant_id="tenant_demo", requirement_id="req-2", version_no=1, confirmed_by="user-sales", is_current=True),
            RequirementBaseline(id="bl-3", tenant_id="tenant_demo", requirement_id="req-3", version_no=1, confirmed_by="user-admin", is_current=True),
            RequirementBaseline(id="bl-5", tenant_id="tenant_demo", requirement_id="req-5", version_no=1, confirmed_by="user-admin", is_current=True),
        ]
    )
    db.flush()
    db.add_all(
        [
            Scheme(id="scheme-r1", tenant_id="tenant_demo", requirement_id="req-1", baseline_id="bl-1", version_no=1, status="awaiting_g1", summary="待 G1"),
            Scheme(id="scheme-r5", tenant_id="tenant_demo", requirement_id="req-5", baseline_id="bl-5", version_no=1, status="awaiting_g2", summary="待 G2"),
            Scheme(id="scheme-r2", tenant_id="tenant_demo", requirement_id="req-2", baseline_id="bl-2", version_no=1, status="sealed", summary="已封存", sealed_at=now),
            Scheme(id="scheme-r3", tenant_id="tenant_demo", requirement_id="req-3", baseline_id="bl-3", version_no=1, status="sealed", summary="已封存", sealed_at=now),
        ]
    )
    db.add_all(
        [
            Product(id="prod-1", tenant_id="tenant_demo", grade_code="PA66-GF30", name="PA66-GF30 玻纤增强", supplier="演示供应商", polymer_code="PA66", status="published", valid_to=today + timedelta(days=30)),
            Product(id="prod-2", tenant_id="tenant_demo", grade_code="ABS-101", name="ABS 通用", supplier="演示供应商", polymer_code="ABS", status="published", valid_to=None),
            Product(id="prod-3", tenant_id="tenant_demo", grade_code="PC-200", name="PC 已过期", supplier="演示供应商", polymer_code="PC", status="expired", valid_to=today - timedelta(days=1)),
            Product(id="prod-4", tenant_id="tenant_demo", grade_code="PP-300", name="PP 待审核", supplier="演示供应商", polymer_code="PP", status="pending_review"),
            Product(id="prod-5", tenant_id="tenant_demo", grade_code="PA6-400", name="PA6 草稿", supplier="演示供应商", polymer_code="PA6", status="draft"),
        ]
    )
    db.add_all(
        [
            PropertyValue(id="pv-1", tenant_id="tenant_demo", product_id="prod-1", property_code="tensile_strength", property_name="拉伸强度", value_num=150, unit="MPa", status="published"),
            PropertyValue(id="pv-2", tenant_id="tenant_demo", product_id="prod-1", property_code="density", property_name="密度", value_num=1.32, unit="g/cm³", status="published"),
            PropertyValue(id="pv-3", tenant_id="tenant_demo", product_id="prod-1", property_code="hdt", property_name="热变形温度", value_num=245, unit="°C", status="published"),
            PropertyValue(id="pv-4", tenant_id="tenant_demo", product_id="prod-2", property_code="tensile_strength", property_name="拉伸强度", value_num=45, unit="MPa", status="published"),
            PropertyValue(id="pv-5", tenant_id="tenant_demo", product_id="prod-2", property_code="density", property_name="密度", value_num=1.05, unit="g/cm³", status="published"),
            PropertyValue(id="pv-6", tenant_id="tenant_demo", product_id="prod-2", property_code="ul94", property_name="UL 94 阻燃等级", value_text="HB", unit="等级", status="pending_review"),
        ]
    )
    db.add_all(
        [
            ScheduledJob(id="job-1", tenant_id="tenant_demo", code="property-expiry-scan", name="到期扫描", cron="30 9 * * *", timezone="Asia/Shanghai", last_status="failed", last_summary="失败"),
            ScheduledJob(id="job-2", tenant_id="tenant_demo", code="knowledge-review-reminder", name="知识复审提醒", cron="0 9 * * *", timezone="Asia/Shanghai", last_status="warning", last_summary="警告"),
            ScheduledJob(id="job-3", tenant_id="tenant_demo", code="task-retry-cleanup", name="重试清理", cron="0 * * * *", timezone="Asia/Shanghai", last_status="succeeded", last_summary="成功"),
        ]
    )
    db.add_all(
        [
            TaskRun(id="task-1", tenant_id="tenant_demo", job_code="property-expiry-scan", trigger="manual", status="succeeded", summary="扫描完成", attempt=1, created_at=now - timedelta(hours=1), started_at=now - timedelta(hours=1), finished_at=now - timedelta(hours=1) + timedelta(milliseconds=120), duration_ms=120, requested_by="user-admin"),
            TaskRun(id="task-2", tenant_id="tenant_demo", job_code="knowledge-review-reminder", trigger="schedule", status="failed", summary="执行失败", attempt=1, created_at=now - timedelta(hours=2), started_at=now - timedelta(hours=2), finished_at=now - timedelta(hours=2) + timedelta(milliseconds=80), duration_ms=80),
            ImportJob(id="imp-1", tenant_id="tenant_demo", kind="property", status="succeeded", row_count=10, processed_rows=10, original_name="物性表.xlsx", created_at=now - timedelta(minutes=30), started_at=now - timedelta(minutes=30), finished_at=now - timedelta(minutes=29)),
        ]
    )
    db.commit()


def test_dashboard_counts_and_roles(client, db):
    _seed_dashboard(db)

    data = client.get("/api/v1/dashboard", headers=H("admin")).json()
    k = data["kpis"]
    assert k["customers_total"] == 3  # active + draft，排除 archived；sales 的草稿也计入
    assert k["customers_new_this_month"] == 3
    assert k["followups_pending"] == 3
    assert k["active_requirements"] == 3
    assert k["awaiting_my_confirmation"] == 2  # admin：awaiting_g1 + awaiting_g2
    assert k["delivered_this_month_schemes"] == 2
    assert k["generating_tasks"] == 2
    assert k["published_products"] == 2
    assert k["pending_products"] == 2
    assert k["expiring_certifications_90d"] == 1
    assert k["valid_property_values"] == 5
    assert k["pending_property_reviews"] == 1
    assert k["data_completeness_pct"] == 50.0  # prod-1 有 3 条，prod-2 只有 2 条
    assert k["scheduled_jobs_total"] == 3
    assert k["scheduled_jobs_warning"] == 2
    assert "awaiting_g1 或 awaiting_g2" in data["kpi_meta"]["awaiting_my_confirmation"]["definition"]
    assert "owner_id" in data["kpi_meta"]["customers_total"]["definition"]

    recent = data["recent_requirements"]
    assert [item["id"] for item in recent] == ["req-1", "req-2", "req-3", "req-4", "req-5"]
    first = recent[0]
    assert first["code"] == "REQ-001" and first["customer_name"] == "销售客户"
    assert first["status_label"] == "产品匹配"
    assert first["current_version"] == 1
    assert first["route_code"] is None and first["is_demo"] is False
    assert recent[1]["latest_scheme_id"] == "scheme-r2"
    assert recent[1]["status_label"] == "对话澄清"

    tasks = data["latest_tasks"]
    assert [t["kind"] for t in tasks] == ["import", "task", "task"]
    assert tasks[0]["job_name"] == "导入任务 · 物性表"
    assert tasks[0]["job_code"] == "import-property"
    assert tasks[0]["summary"] == "已处理 10/10 行"
    assert tasks[0]["status_label"] == "成功"
    assert tasks[0]["duration_ms"] == 60000
    assert tasks[1]["job_name"] == "到期扫描" and tasks[1]["job_code"] == "property-expiry-scan"
    assert tasks[1]["trigger"] == "manual" and tasks[1]["attempt"] == 1
    assert tasks[2]["job_name"] == "知识复审提醒" and tasks[2]["status_label"] == "失败"
    assert data["recent_tasks"] == tasks and data["task_logs"] == tasks

    # 销售：仅本人负责客户及其需求/方案；主数据与任务为租户级
    sales = client.get("/api/v1/dashboard", headers=H("sales")).json()
    sk = sales["kpis"]
    assert sk["customers_total"] == 2 and sk["customers_new_this_month"] == 2
    assert sk["followups_pending"] == 2
    assert sk["active_requirements"] == 2
    assert sk["awaiting_my_confirmation"] == 1  # 销售口径：待确认 G0（REQ-002）
    assert sk["delivered_this_month_schemes"] == 1
    assert sk["generating_tasks"] == 1
    assert sk["published_products"] == 2  # 租户级主数据
    assert sk["scheduled_jobs_total"] == 3
    assert sales["scope"]["role"] == "sales"
    assert "仅本人负责客户" in sales["kpi_meta"]["customers_total"]["scope_note"]
    assert [item["id"] for item in sales["recent_requirements"]] == ["req-1", "req-2", "req-4"]
    assert len(sales["latest_tasks"]) == 3

    # 角色口径：engineer / process / quality 的待确认分别为 awaiting_g1 / awaiting_g2 / awaiting_g2
    assert client.get("/api/v1/dashboard", headers=H("engineer")).json()["kpis"]["awaiting_my_confirmation"] == 1
    assert client.get("/api/v1/dashboard", headers=H("process")).json()["kpis"]["awaiting_my_confirmation"] == 1
    assert client.get("/api/v1/dashboard", headers=H("quality")).json()["kpis"]["awaiting_my_confirmation"] == 1
    assert client.get("/api/v1/dashboard", headers=H("viewer")).json()["kpis"]["awaiting_my_confirmation"] == 0
    assert client.get("/api/v1/dashboard", headers=H("knowledge_admin")).json()["kpis"]["awaiting_my_confirmation"] == 0
    # 工程师可见全部客户/需求
    eng = client.get("/api/v1/dashboard", headers=H("engineer")).json()
    assert eng["kpis"]["customers_total"] == 3
    assert eng["kpis"]["active_requirements"] == 3


# ================================================================ 配置 / 密钥 / 连接测试
def test_config_masking_version_conflict_and_audit(client, db):
    # 非管理员：读取/写入均 403，并留下拒绝审计、不泄露配置
    r = client.get("/api/v1/config", headers=H("sales"))
    assert r.status_code == 403 and r.json()["code"] == "FORBIDDEN"
    r = client.put("/api/v1/config", headers=H("sales"), json={"groups": {"organization": {"tenant_name": "越权"}}})
    assert r.status_code == 403
    db.expire_all()
    denied = db.scalars(select(AuditEvent).where(AuditEvent.action == "security.access_denied")).all()
    assert len(denied) >= 2 and all(e.result == "denied" for e in denied)

    r = client.get("/api/v1/config", headers=H("admin"))
    assert r.status_code == 200
    cfg = r.json()
    assert cfg["version_no"] == 1 and cfg["version"] == 1
    assert set(cfg["groups"]) == {"organization", "models", "tools", "notifications", "security", "approvals"}
    assert cfg["groups"]["organization"]["timezone"] == "Asia/Shanghai"
    assert cfg["groups"]["security"]["audit_retention_days"] == 365
    wk = cfg["connectors"]["weknora"]
    assert wk["configured"] is False and wk["api_key_masked"] == "" and wk["api_key_saved"] is False
    assert wk["last_test_status"] == "unknown"
    assert cfg["updated_at"] is None and cfg["updated_by"] is None
    # 环境变量未配置时的模型网关/外部检索状态
    assert cfg["connectors"]["model_gateway"]["configured"] is False
    assert cfg["connectors"]["external_search"]["configured"] is False

    secret = "sk-super-secret-123456"
    body = {
        "expected_version": 1,
        "groups": {
            "organization": {"tenant_name": "测试租户", "timezone": "Asia/Shanghai"},
            "security": {"audit_retention_days": 180},
            "notifications": {"email_enabled": True, "email_recipients": ["ops@xiaosu.demo"]},
        },
        "connectors": {
            "weknora": {
                "enabled": True,
                "base_url": "https://weknora.example.com",
                "kb_id": "kb-1",
                "api_key": secret,
                "top_k": 8,
                "timeout_s": 6,
                "retrieval_mode": "hybrid",
                "mcp_endpoint": "https://weknora.example.com/mcp",
            }
        },
    }
    r = client.put("/api/v1/config", headers=H("admin"), json=body)
    assert r.status_code == 200, r.text
    assert secret not in r.text
    cfg = r.json()
    assert cfg["version_no"] == 2 and cfg["version"] == 2
    assert cfg["updated_by"] == "user-admin"
    assert cfg["updated_at"] is not None
    assert cfg["groups"]["organization"]["tenant_name"] == "测试租户"
    # 合并保留未提交的默认值
    assert cfg["groups"]["organization"]["report_footer"] == "小塑 AI · 塑料方案工作台 · 仅供工程评审"
    assert cfg["groups"]["security"]["audit_retention_days"] == 180
    assert cfg["groups"]["security"]["upload_max_mb"] == 50
    assert cfg["groups"]["notifications"]["email_recipients"] == ["ops@xiaosu.demo"]
    assert cfg["groups"]["notifications"]["in_app"] is True
    wk = cfg["connectors"]["weknora"]
    assert wk["configured"] is True and wk["enabled"] is True
    assert wk["base_url"] == "https://weknora.example.com"
    assert wk["kb_id"] == "kb-1" and wk["top_k"] == 8 and wk["timeout_s"] == 6.0
    assert wk["retrieval_mode"] == "hybrid" and wk["mcp_endpoint"] == "https://weknora.example.com/mcp"
    assert wk["api_key_masked"] == "••••••••3456"
    assert wk["api_key_saved"] is True
    assert "api_key" not in wk["config_json"]
    assert secret not in str(cfg)

    # DB 仅保存密文 + 掩码，可解密回原值
    db.expire_all()
    row = db.scalar(select(ConnectorConfig).where(ConnectorConfig.kind == "weknora", ConnectorConfig.name == "default"))
    assert row is not None
    assert row.secret_ciphertext and secret not in row.secret_ciphertext
    assert row.secret_masked == "••••••••3456"
    assert decrypt_secret(row.secret_ciphertext, "unit-test-secret-key-not-for-production") == secret
    assert row.version_no == 2 and row.updated_by == "user-admin"
    meta = db.scalar(select(SystemSetting).where(SystemSetting.group_name == "config_meta"))
    assert meta is not None and meta.version_no == 2
    org_row = db.scalar(select(SystemSetting).where(SystemSetting.group_name == "organization"))
    assert org_row is not None and org_row.settings_json["tenant_name"] == "测试租户"

    # 审计：含前后值但不含密钥明文
    update_events = db.scalars(select(AuditEvent).where(AuditEvent.action == "config.update")).all()
    assert len(update_events) == 1
    ev = update_events[0]
    assert ev.actor_id == "user-admin" and ev.result == "success" and ev.object_version == "2"
    assert secret not in str(ev.detail_json)
    assert ev.detail_json["key_action"] == "rotated"
    assert ev.detail_json["groups"]["before"]["organization"]["tenant_name"] == "小塑 AI 演示租户"
    assert ev.detail_json["groups"]["after"]["organization"]["tenant_name"] == "测试租户"
    assert ev.detail_json["connector"]["before"]["exists"] is False
    assert ev.detail_json["connector"]["after"]["key_saved"] is True

    # 版本冲突：409，不覆盖
    r = client.put("/api/v1/config", headers=H("admin"), json={"expected_version": 1, "groups": {"organization": {"tenant_name": "旧版本写入"}}})
    assert r.status_code == 409
    err = r.json()
    assert err["code"] == "VERSION_CONFLICT"
    assert err["errors"][0]["current_version"] == 2
    db.expire_all()
    org_row = db.scalar(select(SystemSetting).where(SystemSetting.group_name == "organization"))
    assert org_row.settings_json["tenant_name"] == "测试租户"
    conflict_events = db.scalars(
        select(AuditEvent).where(AuditEvent.action == "config.update", AuditEvent.result == "conflict")
    ).all()
    assert len(conflict_events) == 1

    # 不提交 api_key：保留旧密钥；仅更新 kb_id
    r = client.put(
        "/api/v1/config", headers=H("admin"),
        json={"expected_version": 2, "connectors": {"weknora": {"kb_id": "kb-2", "top_k": 5}}, "groups": {"organization": {"report_footer": "新页脚"}}},
    )
    assert r.status_code == 200, r.text
    cfg = r.json()
    assert cfg["version_no"] == 3
    assert cfg["connectors"]["weknora"]["kb_id"] == "kb-2" and cfg["connectors"]["weknora"]["top_k"] == 5
    assert cfg["connectors"]["weknora"]["api_key_masked"] == "••••••••3456"
    assert secret not in r.text
    db.expire_all()
    row = db.scalar(select(ConnectorConfig).where(ConnectorConfig.kind == "weknora", ConnectorConfig.name == "default"))
    assert decrypt_secret(row.secret_ciphertext, "unit-test-secret-key-not-for-production") == secret

    # 无效配置不落库、不覆盖旧有效配置
    r = client.put("/api/v1/config", headers=H("admin"), json={"expected_version": 3, "groups": {"security": {"audit_retention_days": 0}}})
    assert r.status_code == 422 and r.json()["errors"][0]["field"] == "security.audit_retention_days"
    r = client.put("/api/v1/config", headers=H("admin"), json={"expected_version": 3, "groups": {"organization": {"timezone": "Mars/Olympus"}}})
    assert r.status_code == 422 and r.json()["errors"][0]["field"] == "organization.timezone"
    r = client.put("/api/v1/config", headers=H("admin"), json={"expected_version": 3, "groups": {"organization": {"api_key": "should-not-store"}}})
    assert r.status_code == 422
    assert client.get("/api/v1/config", headers=H("admin")).json()["version_no"] == 3
    db.expire_all()
    org_row = db.scalar(select(SystemSetting).where(SystemSetting.group_name == "organization"))
    assert org_row.settings_json["report_footer"] == "新页脚"
    assert org_row.settings_json["tenant_name"] == "测试租户"

    # clear_secret：清空密文与掩码
    r = client.put("/api/v1/config", headers=H("admin"), json={"expected_version": 3, "connectors": {"weknora": {"clear_secret": True}}})
    assert r.status_code == 200, r.text
    cfg = r.json()
    assert cfg["version_no"] == 4
    assert cfg["connectors"]["weknora"]["api_key_masked"] == ""
    assert cfg["connectors"]["weknora"]["api_key_saved"] is False
    db.expire_all()
    row = db.scalar(select(ConnectorConfig).where(ConnectorConfig.kind == "weknora", ConnectorConfig.name == "default"))
    assert row.secret_ciphertext is None and row.secret_masked == ""
    last = db.scalars(select(AuditEvent).where(AuditEvent.action == "config.update").order_by(AuditEvent.created_at.desc())).first()
    assert last.detail_json["key_action"] == "cleared"


def test_connector_test_not_configured_and_mock(client, db, monkeypatch):
    r = client.post("/api/v1/config/connectors/test", headers=H("admin"), json={"kind": "weknora"})
    assert r.status_code == 200
    data = r.json()
    assert data["kind"] == "weknora" and data["ok"] is False
    assert data["status"] == "not_configured"
    assert "WeKnora" in data["message"] and "本地证据模式" in data["message"]

    db.expire_all()
    row = db.scalar(select(ConnectorConfig).where(ConnectorConfig.kind == "weknora", ConnectorConfig.name == "default"))
    assert row is not None
    assert row.last_test_status == "not_configured" and row.last_test_message
    assert row.last_tested_at is not None
    event = db.scalar(select(AuditEvent).where(AuditEvent.action == "config.connector_test"))
    assert event is not None and event.actor_id == "user-admin"
    assert event.object_id == "weknora" and event.result == "failed"
    assert event.detail_json["status"] == "not_configured"

    # 其他连接器未配置
    for kind in ("model_gateway", "external_search"):
        r = client.post("/api/v1/config/connectors/test", headers=H("admin"), json={"kind": kind})
        assert r.status_code == 200
        assert r.json()["status"] == "not_configured" and r.json()["ok"] is False
    assert client.post("/api/v1/config/connectors/test", headers=H("admin"), json={"kind": "nope"}).status_code == 422
    assert client.post("/api/v1/config/connectors/test", headers=H("sales"), json={"kind": "weknora"}).status_code == 403

    # 配置 base_url 且 config.mock=true：走 WeKnora 适配器 Mock，不访问真实网络
    r = client.put(
        "/api/v1/config", headers=H("admin"),
        json={"expected_version": 1, "connectors": {"weknora": {"base_url": "https://weknora.example.com", "api_key": "sk-mock-secret-987654", "config": {"mock": True}}}},
    )
    assert r.status_code == 200
    secret = "sk-mock-secret-987654"
    r = client.post("/api/v1/config/connectors/test", headers=H("admin"), json={"kind": "weknora"})
    assert r.status_code == 200
    data = r.json()
    assert data["ok"] is True and data["status"] == "ok"
    assert "Mock" in data["message"]
    assert data["details"]["mode"] == "mock" and data["details"]["mock"] is True
    assert secret not in r.text
    db.expire_all()
    row = db.scalar(select(ConnectorConfig).where(ConnectorConfig.kind == "weknora", ConnectorConfig.name == "default"))
    assert row.last_test_status == "ok"
    events = db.scalars(select(AuditEvent).where(AuditEvent.action == "config.connector_test", AuditEvent.result == "success")).all()
    assert len(events) == 1 and secret not in str(events[0].detail_json)


# ================================================================ 用户 / 角色 / 最后管理员
def test_users_crud_email_validation_and_last_admin(client, db):
    # 非管理员不可读写用户
    assert client.get("/api/v1/users", headers=H("sales")).status_code == 403
    assert client.post("/api/v1/users", headers=H("sales"), json={"name": "X", "email": "x@x.demo", "role": "sales"}).status_code == 403
    assert client.patch("/api/v1/users/user-admin", headers=H("sales"), json={"role": "viewer"}).status_code == 403

    r = client.get("/api/v1/users", headers=H("admin"))
    assert r.status_code == 200
    data = r.json()
    assert len(data["items"]) == 7
    assert {item["role"] for item in data["items"]} >= {"admin", "sales", "engineer", "process", "quality", "knowledge_admin", "viewer"}
    assert all("email" in item and "is_demo" in item and "active" in item for item in data["items"])
    assert len(data["roles"]) == 7
    admin_role = next(role for role in data["roles"] if role["id"] == "admin")
    assert admin_role["permissions"] == ["*"]
    assert "customers.write" in next(role for role in data["roles"] if role["id"] == "sales")["permissions"]
    roles = client.get("/api/v1/roles", headers=H("admin"))
    assert roles.status_code == 200 and len(roles.json()["items"]) == 7

    # 创建：邮箱格式、角色、租户内唯一
    r = client.post("/api/v1/users", headers=H("admin"), json={"name": "新销售", "email": "New.Sales@Xiaosu.Demo", "role": "sales", "title": "销售代表"})
    assert r.status_code == 200, r.text
    created = r.json()
    assert created["name"] == "新销售" and created["email"] == "new.sales@xiaosu.demo"
    assert created["role"] == "sales" and created["active"] is True and created["is_demo"] is False
    created_id = created["id"]
    r = client.post("/api/v1/users", headers=H("admin"), json={"name": "重复邮箱", "email": "new.sales@xiaosu.demo", "role": "viewer"})
    assert r.status_code == 409 and r.json()["code"] == "EMAIL_EXISTS"
    assert client.post("/api/v1/users", headers=H("admin"), json={"name": "坏邮箱", "email": "not-an-email", "role": "viewer"}).status_code == 422
    assert client.post("/api/v1/users", headers=H("admin"), json={"name": "坏角色", "email": "bad-role@xiaosu.demo", "role": "superuser"}).status_code == 422

    # 编辑、停用、重新启用
    r = client.patch(f"/api/v1/users/{created_id}", headers=H("admin"), json={"role": "engineer", "title": "材料工程师"})
    assert r.status_code == 200 and r.json()["role"] == "engineer" and r.json()["title"] == "材料工程师"
    r = client.patch(f"/api/v1/users/{created_id}", headers=H("admin"), json={"active": False})
    assert r.status_code == 200 and r.json()["active"] is False
    # 停用账号立即失效
    assert client.get("/api/v1/me", headers={"X-Xiaosu-User": created_id}).status_code == 403
    r = client.patch(f"/api/v1/users/{created_id}", headers=H("admin"), json={"active": True})
    assert r.status_code == 200 and r.json()["active"] is True

    # 最后一名启用管理员不可停用/降级
    r = client.patch("/api/v1/users/user-admin", headers=H("admin"), json={"active": False})
    assert r.status_code == 409 and r.json()["code"] == "LAST_ADMIN_PROTECTED"
    r = client.patch("/api/v1/users/user-admin", headers=H("admin"), json={"role": "sales"})
    assert r.status_code == 409 and r.json()["code"] == "LAST_ADMIN_PROTECTED"
    db.expire_all()
    admin = db.get(User, "user-admin")
    assert admin.active is True and admin.role == "admin"

    # 新增第二名管理员后，允许降级/停用原管理员（其他管理员仍在）
    r = client.post("/api/v1/users", headers=H("admin"), json={"name": "第二管理员", "email": "admin2@xiaosu.demo", "role": "admin"})
    assert r.status_code == 200
    r = client.patch("/api/v1/users/user-admin", headers=H("admin"), json={"role": "sales"})
    assert r.status_code == 200 and r.json()["role"] == "sales"
    db.expire_all()
    events = db.scalars(select(AuditEvent).where(AuditEvent.action.in_(["user.create", "user.update"]))).all()
    assert any(e.action == "user.create" for e in events)
    assert any(e.action == "user.update" and e.object_id == "user-admin" for e in events)


# ================================================================ 审计
def test_audit_query_sanitize_and_export(client, db):
    # 产生若干审计：切换演示身份 + 创建用户
    assert client.post("/api/v1/demo/switch", headers=H("admin"), json={"user_id": "user-sales"}).status_code == 200
    assert client.post("/api/v1/users", headers=H("admin"), json={"name": "审计用户", "email": "audit@xiaosu.demo", "role": "viewer"}).status_code == 200

    # 直接写入带敏感字段的审计，验证查询输出脱敏
    write_audit(
        db, tenant_id="tenant_demo", action="test.secret", object_type="probe", object_id="probe-1",
        detail={"api_key": "leak-me-123456", "nested": {"password": "pw-leak-987"}, "safe": "ok"},
    )
    # 其他租户审计不可见
    write_audit(db, tenant_id="tenant_other", action="test.other_tenant", object_type="probe", detail={"x": 1})
    db.commit()

    # 权限：销售 403；质量（audit.read）与管理员可读
    assert client.get("/api/v1/audit", headers=H("sales")).status_code == 403
    assert client.get("/api/v1/audit/export", headers=H("sales")).status_code == 403
    assert client.get("/api/v1/audit", headers=H("engineer")).status_code == 403

    r = client.get("/api/v1/audit", headers=H("quality"))
    assert r.status_code == 200
    data = r.json()
    assert {"items", "total", "page", "page_size"} <= set(data)
    assert data["total"] >= 4 and data["total"] == len(data["items"])
    assert "test.other_tenant" not in r.text

    # 查询本身也被审计：先计算返回页再写 audit.query，当前页不被本次查询污染
    db.expire_all()
    query_events = db.scalars(select(AuditEvent).where(AuditEvent.action == "audit.query")).all()
    assert len(query_events) == 1
    qe = query_events[0]
    assert qe.actor_id == "user-quality" and qe.actor_role == "quality"
    assert qe.object_type == "audit" and qe.result == "success"
    assert qe.trace_id == r.headers["x-trace-id"]
    assert qe.detail_json["count"] == data["total"] == qe.detail_json["total"]
    assert qe.detail_json["filters"] == {} and qe.detail_json["page"] == 1 and qe.detail_json["page_size"] == 20
    # 再次无过滤查询：能看到上一次 audit.query，但不包含本次自身的审计
    r2 = client.get("/api/v1/audit", headers=H("admin"))
    data2 = r2.json()
    assert data2["total"] == data["total"] + 1
    assert data2["items"][0]["action"] == "audit.query"
    assert data2["items"][0]["trace_id"] == r.headers["x-trace-id"]
    assert all(item["trace_id"] != r2.headers["x-trace-id"] for item in data2["items"])

    # 审计追加式：不提供修改/删除接口（405/404），原记录保持不变
    db.expire_all()
    before_audit_count = db.scalar(select(func.count()).select_from(AuditEvent))
    assert client.patch("/api/v1/audit", headers=H("admin"), json={"summary": "篡改"}).status_code == 405
    assert client.delete("/api/v1/audit", headers=H("admin")).status_code == 405
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(AuditEvent)) == before_audit_count

    # 过滤 action / actor / result / trace_id / 日期
    r = client.get("/api/v1/audit", headers=H("admin"), params={"action": "demo.identity.switch"})
    assert r.status_code == 200
    data = r.json()
    assert data["total"] == 1
    item = data["items"][0]
    assert item["actor_id"] == "user-admin" and item["actor_name"] == "李工" and item["actor_role"] == "admin"
    assert item["result"] == "success" and item["trace_id"]
    assert item["detail"]["target_role"] == "sales"
    assert item["created_at"] and item["action"] == "demo.identity.switch"
    assert {"id", "object_type", "object_id", "object_version", "summary"} <= set(item)

    r = client.get("/api/v1/audit", headers=H("admin"), params={"action": "test.secret", "actor_id": "none"})
    assert r.json()["total"] == 0
    r = client.get("/api/v1/audit", headers=H("admin"), params={"action": "test.secret"})
    item = r.json()["items"][0]
    assert item["actor_id"] is None and item["actor_name"] == "系统"
    assert item["detail"]["api_key"] == "***"
    assert item["detail"]["nested"]["password"] == "***"
    assert item["detail"]["safe"] == "ok"
    assert "leak-me-123456" not in r.text and "pw-leak-987" not in r.text

    # 日期过滤：未来区间无结果
    future = (datetime.now(timezone.utc) + timedelta(days=2)).date().isoformat()
    r = client.get("/api/v1/audit", headers=H("admin"), params={"date_from": future})
    assert r.status_code == 200 and r.json()["total"] == 0
    # 校验失败（422）不产生 audit.query；成功查询才写审计
    db.expire_all()
    query_count_before = db.scalar(select(func.count()).select_from(AuditEvent).where(AuditEvent.action == "audit.query"))
    assert client.get("/api/v1/audit", headers=H("admin"), params={"date_from": "not-a-date"}).status_code == 422
    assert client.get("/api/v1/audit", headers=H("admin"), params={"date_from": "2026-13-40"}).status_code == 422
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(AuditEvent).where(AuditEvent.action == "audit.query")) == query_count_before

    # 过滤值中的密钥样式内容不进入 audit.query（白名单字段 + 值脱敏）
    secret_filter = "sk-querysecretvalue123456"
    r = client.get(
        "/api/v1/audit", headers=H("admin"),
        params={"action": "audit.query", "object_id": secret_filter, "page_size": 5},
    )
    assert r.status_code == 200 and r.json()["total"] == 0
    db.expire_all()
    latest_query = db.scalars(
        select(AuditEvent).where(AuditEvent.action == "audit.query").order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
    ).first()
    assert latest_query is not None
    assert latest_query.detail_json["filters"] == {"action": "audit.query", "object_id": "sk-***"}
    assert latest_query.detail_json["count"] == 0 and latest_query.detail_json["total"] == 0
    assert latest_query.detail_json["page_size"] == 5
    assert secret_filter not in str(latest_query.detail_json) and secret_filter not in str(latest_query.summary)

    # 导出：CSV + BOM；导出动作本身写审计；同样过滤
    r = client.get("/api/v1/audit/export", headers=H("quality"), params={"action": "demo.identity.switch"})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"] and "audit-" in r.headers["content-disposition"]
    assert r.headers["x-export-count"] == "1"
    text = r.content.decode("utf-8")
    assert text.startswith("\ufeff")
    assert "demo.identity.switch" in text and "李工" in text and "system" not in text
    lines = [line for line in text.splitlines() if line.strip()]
    assert len(lines) == 2  # 表头 + 1 条
    assert "exported_by" in lines[0] and "exported_at" in lines[0]
    db.expire_all()
    export_event = db.scalar(select(AuditEvent).where(AuditEvent.action == "audit.export"))
    assert export_event is not None
    assert export_event.actor_id == "user-quality" and export_event.actor_role == "quality"
    assert export_event.result == "success"
    assert export_event.detail_json["count"] == 1
    assert export_event.detail_json["filters"]["action"] == "demo.identity.switch"

    # 导出敏感审计时同样脱敏
    r = client.get("/api/v1/audit/export", headers=H("admin"), params={"action": "test.secret"})
    assert r.status_code == 200
    text = r.content.decode("utf-8")
    assert "leak-me-123456" not in text and "pw-leak-987" not in text
    assert "***" in text


# ================================================================ 通知
def test_notifications_scope_read_and_link_safety(client, db):
    own = notify(db, "user-admin", "管理员通知", "任务失败通知", "/settings", "task")
    sales_only = notify(db, "user-sales", "销售通知", "仅销售可见", "/customers", "general")
    public = notify(db, None, "公共通知", "所有人可见", "/", "general")
    notify(db, "user-admin", "其他租户通知", "不可见", "/", "general", tenant_id="tenant_other")
    notify(db, "user-admin", "危险链接", "不应可点击", "javascript:alert(1)", "general")
    notify(db, "user-admin", "外链", "不应可点击", "https://evil.example.com", "general")
    db.commit()

    data = client.get("/api/v1/notifications", headers=H("admin")).json()
    assert {"items", "total", "unread"} <= set(data)
    titles = [item["title"] for item in data["items"]]
    assert "管理员通知" in titles and "公共通知" in titles
    assert "销售通知" not in titles and "其他租户通知" not in titles
    assert data["total"] == 4 and data["unread"] == 4
    admin_item = next(item for item in data["items"] if item["title"] == "管理员通知")
    assert admin_item["read"] is False and admin_item["read_at"] is None
    assert {"id", "title", "body", "link", "category", "read_at", "created_at", "read"} <= set(admin_item)
    # 危险协议与外链被清空，站内链接保留
    assert next(item for item in data["items"] if item["title"] == "危险链接")["link"] == ""
    assert next(item for item in data["items"] if item["title"] == "外链")["link"] == ""
    assert next(item for item in data["items"] if item["title"] == "公共通知")["link"] == "/"

    # 标记已读：自己的；管理员可读租户内通知（非管理员读他人定向通知视为不存在）；公共通知可读
    r = client.post(f"/api/v1/notifications/{admin_item['id']}/read", headers=H("admin"))
    assert r.status_code == 200 and r.json()["read"] is True and r.json()["read_at"] is not None
    assert client.get("/api/v1/notifications", headers=H("admin")).json()["unread"] == 3
    assert client.post(f"/api/v1/notifications/{sales_only.id}/read", headers=H("engineer")).status_code == 404
    assert client.post(f"/api/v1/notifications/{sales_only.id}/read", headers=H("admin")).status_code == 200
    assert client.post(f"/api/v1/notifications/{sales_only.id}/read", headers=H("sales")).status_code == 200
    assert client.post(f"/api/v1/notifications/{public.id}/read", headers=H("viewer")).status_code == 200

    # 销售只看到自己的 + 公共
    sales_data = client.get("/api/v1/notifications", headers=H("sales")).json()
    assert {item["title"] for item in sales_data["items"]} == {"销售通知", "公共通知"}
    # 公共通知已被 viewer 标记已读，因此销售未读为 0（共享行语义）；销售自己的已读
    assert sales_data["unread"] == 0

    # 全部已读
    notify(db, "user-admin", "待读 1", "", "/", "general")
    notify(db, "user-admin", "待读 2", "", "/", "general")
    notify(db, "user-sales", "销售待读", "", "/", "general")
    db.commit()
    r = client.post("/api/v1/notifications/read-all", headers=H("admin"))
    assert r.status_code == 200 and r.json()["updated"] == 4 and r.json()["unread"] == 0
    assert client.get("/api/v1/notifications", headers=H("admin")).json()["unread"] == 0
    # 销售自己的通知未被管理员 read-all 影响
    assert client.get("/api/v1/notifications", headers=H("sales")).json()["unread"] == 1

    # /me 未读与通知中心一致
    assert client.get("/api/v1/me", headers=H("sales")).json()["unread_notifications"] == 1

    db.expire_all()
    actions = {e.action for e in db.scalars(select(AuditEvent)).all()}
    assert "notification.read" in actions and "notification.read_all" in actions


# ================================================================ 记忆
def _create_memory(client, role: str, **payload):
    return client.post("/api/v1/memories", headers=H(role), json=payload)


def test_memories_candidate_confirm_supersede_delete(client, db):
    r = _create_memory(
        client, "sales", scope="user", key="颜色偏好", summary="颜色浅灰，本项目沿用", source_ref="requirement:req-1#baseline:1",
    )
    assert r.status_code == 200, r.text
    mem = r.json()
    assert mem["status"] == "candidate"
    assert mem["user_id"] == "user-sales" and mem["scope"] == "user" and mem["scope_id"] == "user-sales"
    assert mem["permission"] == "private"
    assert mem["confirmed_by"] is None and mem["confirmed_at"] is None and mem["superseded_by"] is None
    mem_id = mem["id"]

    # 候选未确认：可被本人/管理员查看；其他用户不可见
    assert any(item["id"] == mem_id for item in client.get("/api/v1/memories", headers=H("sales")).json()["items"])
    assert any(item["id"] == mem_id for item in client.get("/api/v1/memories", headers=H("admin")).json()["items"])
    assert all(item["id"] != mem_id for item in client.get("/api/v1/memories", headers=H("engineer")).json()["items"])
    # 跨用户确认：视为不存在
    assert client.post(f"/api/v1/memories/{mem_id}/confirm", headers=H("engineer")).status_code == 404

    # 本人确认：记录确认人/时间
    r = client.post(f"/api/v1/memories/{mem_id}/confirm", headers=H("sales"))
    assert r.status_code == 200
    confirmed = r.json()
    assert confirmed["status"] == "confirmed" and confirmed["confirmed_by"] == "user-sales" and confirmed["confirmed_at"] is not None
    # 重复确认幂等
    assert client.post(f"/api/v1/memories/{mem_id}/confirm", headers=H("sales")).json()["status"] == "confirmed"

    # 更正摘要：生成新版本并取代旧条（历史保留）
    r = client.patch(f"/api/v1/memories/{mem_id}", headers=H("sales"), json={"summary": "颜色深灰"})
    assert r.status_code == 200, r.text
    new_mem = r.json()
    assert new_mem["id"] != mem_id
    assert new_mem["summary"] == "颜色深灰" and new_mem["status"] == "candidate"
    assert new_mem["superseded_from"] == mem_id
    assert new_mem["confirmed_by"] is None and new_mem["confirmed_at"] is None
    db.expire_all()
    old = db.get(MemoryEntry, mem_id)
    assert old.status == "superseded" and old.superseded_by == new_mem["id"]
    assert old.summary == "颜色浅灰，本项目沿用"  # 旧条内容不被覆盖

    # 仅改有效期：原地更新，不产生新版本
    future = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
    r = client.patch(f"/api/v1/memories/{new_mem['id']}", headers=H("sales"), json={"expires_at": future})
    assert r.status_code == 200 and r.json()["id"] == new_mem["id"] and r.json()["expires_at"] is not None
    # 启用新版本后可确认
    assert client.post(f"/api/v1/memories/{new_mem['id']}/confirm", headers=H("sales")).json()["status"] == "confirmed"

    # 删除（硬删除）后不再出现在列表/数据库
    r = client.delete(f"/api/v1/memories/{new_mem['id']}", headers=H("sales"))
    assert r.status_code == 200 and r.json()["deleted"] is True
    remaining = [item["id"] for item in client.get("/api/v1/memories", headers=H("sales")).json()["items"]]
    assert new_mem["id"] not in remaining and mem_id in remaining
    db.expire_all()
    assert db.get(MemoryEntry, new_mem["id"]) is None
    # 非本人/非管理员不能删除他人 user 作用域记忆
    assert client.delete(f"/api/v1/memories/{mem_id}", headers=H("engineer")).status_code == 404
    assert client.delete(f"/api/v1/memories/{mem_id}", headers=H("admin")).status_code == 200
    db.expire_all()
    assert db.get(MemoryEntry, mem_id) is None

    events = db.scalars(select(AuditEvent).where(AuditEvent.object_type == "memory")).all()
    actions = {e.action for e in events}
    assert {"memory.create", "memory.confirm", "memory.supersede", "memory.update", "memory.delete"} <= actions
    for event in events:
        assert "颜色浅灰" not in str(event.detail_json)  # 审计不记录记忆正文


def test_memories_scope_isolation_and_sensitive_content(client, db):
    # user 作用域跨用户隔离；project 作用域项目内可见；viewer 无写权限
    assert _create_memory(client, "viewer", scope="user", key="k", summary="v").status_code == 403
    r = _create_memory(client, "admin", scope="project", scope_id="proj-1", key="交付偏好", summary="交付报告使用中文")
    assert r.status_code == 200, r.text
    project_id = r.json()["id"]
    assert r.json()["permission"] == "project" and r.json()["user_id"] == "user-admin"
    engineer_items = client.get("/api/v1/memories", headers=H("engineer")).json()["items"]
    assert any(item["id"] == project_id for item in engineer_items)
    # 工程师可确认项目记忆（memory.confirm），并可按项目作用域筛选
    assert client.post(f"/api/v1/memories/{project_id}/confirm", headers=H("engineer")).json()["status"] == "confirmed"
    filtered = client.get("/api/v1/memories", headers=H("engineer"), params={"scope": "project", "scope_id": "proj-1", "status": "confirmed"}).json()
    assert [item["id"] for item in filtered["items"]] == [project_id]

    # 候选 → 确认流程：不能保存完整配方比例/报告全文/密钥
    before = db.query(MemoryEntry).count()
    r = _create_memory(client, "sales", scope="requirement", scope_id="req-1", key="配方", summary="配方：PA66 60%、GF30 30%、阻燃剂 10%")
    assert r.status_code == 422 and r.json()["code"] == "MEMORY_CONTENT_REJECTED"
    r = _create_memory(client, "sales", scope="requirement", scope_id="req-1", key="密钥", summary="我的 api_key=sk-abcdefghijklmnop1234")
    assert r.status_code == 422 and r.json()["code"] == "MEMORY_CONTENT_REJECTED"
    r = _create_memory(client, "sales", scope="requirement", scope_id="req-1", key="长文", summary="检测报告全文：" + "数据" * 1500)
    assert r.status_code == 422 and r.json()["code"] == "MEMORY_CONTENT_REJECTED"
    db.expire_all()
    assert db.query(MemoryEntry).count() == before

    # 作用域校验
    assert _create_memory(client, "sales", scope="world", key="k", summary="v").status_code == 422
    assert _create_memory(client, "sales", scope="project", key="k", summary="v").status_code == 422
    assert _create_memory(client, "sales", scope="tenant", key="租户偏好", summary="默认单位采用 SI").status_code == 200

    # 无效筛选参数
    assert client.get("/api/v1/memories", headers=H("sales"), params={"scope": "world"}).status_code == 422
    assert client.get("/api/v1/memories", headers=H("sales"), params={"status": "unknown"}).status_code == 422

    # PATCH 敏感内容同样被拒绝
    r = _create_memory(client, "sales", scope="user", key="无害", summary="颜色浅灰")
    mid = r.json()["id"]
    r = client.patch(f"/api/v1/memories/{mid}", headers=H("sales"), json={"summary": "secret=abcdef123456"})
    assert r.status_code == 422 and r.json()["code"] == "MEMORY_CONTENT_REJECTED"

    # 显式 supersede_by 指向同租户新条目（租户内其它记忆）
    other = _create_memory(client, "sales", scope="user", key="颜色", summary="颜色改为深灰").json()["id"]
    r = client.patch(f"/api/v1/memories/{mid}", headers=H("sales"), json={"supersede_by": other})
    assert r.status_code == 200 and r.json()["status"] == "superseded" and r.json()["superseded_by"] == other
    # 指向不存在条目 → 422
    assert client.patch(f"/api/v1/memories/{other}", headers=H("sales"), json={"supersede_by": "missing-id"}).status_code == 422
    # 已被取代的记忆不可确认
    r = client.post(f"/api/v1/memories/{mid}/confirm", headers=H("sales"))
    assert r.status_code == 409 and r.json()["code"] == "INVALID_STATE_TRANSITION"
