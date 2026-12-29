"""客户域测试：创建/校验/重复 USCC/脱敏/数据范围/主联系人/跟进/合并/转移/归档/录入助手。"""
from __future__ import annotations

import io
import json
import uuid

import pytest
from PIL import Image, ImageDraw
from sqlalchemy import select

from app.models import (
    Approval,
    AssistantDraft,
    Attachment,
    AuditEvent,
    Contact,
    Customer,
    FollowUp,
    Notification,
    Requirement,
    User,
)
from app.security import make_uscc, mask_phone, sha256_bytes, validate_uscc


def uscc(n: int) -> str:
    return make_uscc("91330200MA2AB" + f"{n:04d}")


def admin(admin_headers):
    return admin_headers


def base_payload(n: int = 1, **over):
    payload = {
        "name": f"宁波小塑测试{n}有限公司",
        "uscc": uscc(n),
        "industry": "家电",
        "region": "华东",
        "source": "展会",
        "notes": "测试客户",
        "contacts": [
            {"name": "王工", "role": "采购经理", "phone": "13800138000", "email": "wang@example.com", "is_primary": True}
        ],
    }
    payload.update(over)
    return payload


def post_customer(client, headers, n: int = 1, **over):
    return client.post("/api/v1/customers", json=base_payload(n, **over), headers=headers)


def make_requirement(client, headers, customer_id: str, title: str = "门锁支架需求"):
    r = client.post(
        "/api/v1/requirements",
        json={"customer_id": customer_id, "title": title},
        headers=headers,
    )
    assert r.status_code == 200, r.text
    return r.json()


def test_create_customer_with_primary_contact_and_audit(client, db, admin_headers, viewer_headers):
    r = post_customer(client, admin_headers, 1)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["name"] == "宁波小塑测试1有限公司"
    assert data["uscc"] == uscc(1)
    assert data["uscc_masked"] == uscc(1)[:6] + "••••••" + uscc(1)[-2:]
    assert data["status"] == "active" and data["status_label"] == "活跃"
    assert data["version_no"] == 1
    assert data["owner_id"] == "user-admin" and data["owner_name"] == "李工"
    assert len(data["contacts"]) == 1 and data["contacts"][0]["is_primary"] is True
    assert data["contacts"][0]["phone"] == "13800138000"  # admin 可见完整值
    assert data["read_only"] is False
    db.expire_all()
    events = db.scalars(select(AuditEvent).where(AuditEvent.action == "customer.created")).all()
    assert len(events) == 1
    detail = events[0].detail_json
    assert events[0].object_id == data["id"] and events[0].actor_id == "user-admin"
    # 审计中的敏感字段脱敏
    assert uscc(1) not in json.dumps(detail, ensure_ascii=False)
    assert "13800138000" not in json.dumps(detail, ensure_ascii=False)
    assert "•" in detail["after"]["uscc"]

    # 低权限角色看到脱敏字段；完整值不出现在响应中
    r2 = client.get(f"/api/v1/customers/{data['id']}", headers=viewer_headers)
    assert r2.status_code == 200
    v = r2.json()
    assert v["uscc"].startswith("913302") and "•" in v["uscc"]
    assert v["uscc_masked"] == data["uscc_masked"]
    assert v["contacts"][0]["phone"] == mask_phone("13800138000")
    assert "13800138000" not in r2.text
    assert uscc(1) not in r2.text
    # engineer 也只见脱敏
    r3 = client.get(f"/api/v1/customers/{data['id']}", headers={"X-Xiaosu-User": "user-engineer"})
    assert r3.status_code == 200 and "13800138000" not in r3.text


def test_create_validation_required_fields_uscc_and_primary(client, db, admin_headers):
    # 缺少 contacts -> 422（pydantic）
    r = client.post("/api/v1/customers", json={k: v for k, v in base_payload(2).items() if k != "contacts"}, headers=admin_headers)
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_ERROR"
    assert any(e["field"] == "contacts" for e in r.json()["errors"])
    # 空 contacts
    r = post_customer(client, admin_headers, 2, contacts=[])
    assert r.status_code == 422 and any(e["field"] == "contacts" for e in r.json()["errors"])
    # 非法 USCC 校验位
    bad = uscc(3)[:-1] + ("0" if uscc(3)[-1] != "0" else "1")
    assert not validate_uscc(bad)
    r = post_customer(client, admin_headers, 3, uscc=bad)
    assert r.status_code == 422
    assert any(e["field"] == "uscc" and e["reason"] == "invalid_uscc" for e in r.json()["errors"])
    # 缺名称
    r = post_customer(client, admin_headers, 4, name="   ")
    assert r.status_code == 422 and any(e["field"] == "name" for e in r.json()["errors"])
    # 联系人既无电话也无邮箱
    r = post_customer(client, admin_headers, 5, contacts=[{"name": "李工", "phone": "", "email": ""}])
    assert r.status_code == 422
    assert any(e["field"] == "contacts[0].contact" for e in r.json()["errors"])
    # 联系人缺姓名
    r = post_customer(client, admin_headers, 5, contacts=[{"name": "", "phone": "13800138000"}])
    assert r.status_code == 422 and any(e["field"] == "contacts[0].name" for e in r.json()["errors"])
    # 非法电话/邮箱
    r = post_customer(client, admin_headers, 5, contacts=[{"name": "李工", "phone": "abc", "email": "bad"}])
    fields = {e["field"] for e in r.json()["errors"]}
    assert "contacts[0].phone" in fields and "contacts[0].email" in fields
    # 多个主联系人
    r = post_customer(
        client, admin_headers, 6,
        contacts=[{"name": "A", "phone": "13800138000", "is_primary": True}, {"name": "B", "phone": "13800138001", "is_primary": True}],
    )
    assert r.status_code == 422 and any(e["reason"] == "multiple_primary" for e in r.json()["errors"])
    db.expire_all()
    assert db.scalars(select(Customer)).all() == []
    # 未指定主联系人时第一位自动为主联系人
    r = post_customer(
        client, admin_headers, 7,
        contacts=[{"name": "A", "phone": "13800138000"}, {"name": "B", "email": "b@example.com"}],
    )
    assert r.status_code == 200, r.text
    cs = r.json()["contacts"]
    assert len(cs) == 2 and cs[0]["is_primary"] is True and cs[1]["is_primary"] is False


def test_duplicate_uscc_blocks_even_archived_and_normalizes(client, db, admin_headers):
    r = post_customer(client, admin_headers, 10)
    assert r.status_code == 200
    first = r.json()
    # 小写+空格归一化后仍判定重复
    raw = uscc(10)
    spaced = " " + raw[:6].lower() + " " + raw[6:].lower() + " "
    dup = base_payload(10, uscc=spaced, name="重复客户")
    r2 = client.post("/api/v1/customers", json=dup, headers=admin_headers)
    assert r2.status_code == 409 and r2.json()["code"] == "DUPLICATE_USCC"
    err = r2.json()["errors"][0]
    assert err["field"] == "uscc" and err["reason"] == "duplicate"
    assert err["existing_customer_id"] == first["id"] and err["existing_customer_name"] == first["name"]
    assert first["name"] in r2.json()["message"]
    db.expire_all()
    assert len(db.scalars(select(Customer)).all()) == 1
    # 归档后仍阻止重复（active/draft/archived 均阻断）
    r = client.post(f"/api/v1/customers/{first['id']}/archive", json={"reason": "客户停止合作"}, headers=admin_headers)
    assert r.status_code == 200
    r3 = post_customer(client, admin_headers, 10, name="另一个名字")
    assert r3.status_code == 409 and r3.json()["code"] == "DUPLICATE_USCC"
    db.expire_all()
    assert len(db.scalars(select(Customer)).all()) == 1


def test_list_data_scope_search_masking_and_counts(client, db, admin_headers, sales_headers, engineer_headers, viewer_headers):
    # A 归属销售；B 归属管理员
    a = post_customer(
        client, admin_headers, 20, owner_id="user-sales",
        contacts=[{"name": "张工", "phone": "138 0013 8000", "email": "zhang@example.com", "is_primary": True}],
    )
    assert a.status_code == 200, a.text
    a = a.json()
    b = post_customer(
        client, admin_headers, 21, owner_id="user-admin",
        contacts=[{"name": "李工", "phone": "13900139000", "email": "li@example.com", "is_primary": True}],
    )
    assert b.status_code == 200
    b = b.json()
    make_requirement(client, admin_headers, a["id"], "A 的支架需求")
    make_requirement(client, admin_headers, a["id"], "A 的第二需求")

    # 销售只看到自己的客户；总数不含未授权客户
    r = client.get("/api/v1/customers", headers=sales_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["total"] == 1 and [it["id"] for it in d["items"]] == [a["id"]]
    assert "13800138000" not in r.text
    it = d["items"][0]
    # 列表接口即使对管理员/销售也始终脱敏：uscc 字段仅为掩码值，不含完整值
    assert it["uscc"] == a["uscc_masked"] and a["uscc"] not in r.text
    assert it["uscc_masked"] == a["uscc_masked"]
    assert it["phone"] == mask_phone("138 0013 8000")
    assert it["contact_count"] == 1 and it["requirement_count"] == 2
    assert it["owner_name"] == "张经理" and it["primary_contact_name"] == "张工"
    assert it["follow_up_pending"] is False and it["next_follow_up_at"] is None

    # 管理员/工程师可见全部（演示租户），但列表仍脱敏
    for headers in (admin_headers, engineer_headers):
        r = client.get("/api/v1/customers", headers=headers)
        assert r.json()["total"] == 2
        assert "13800138000" not in r.text and a["uscc"] not in r.text
    # 搜索：手机号带空格/连字符归一化匹配；联系人名；信用代码仅合法时精确匹配
    r = client.get("/api/v1/customers", params={"search": "138-0013-8000"}, headers=admin_headers)
    assert r.status_code == 200 and [it["id"] for it in r.json()["items"]] == [a["id"]]
    r = client.get("/api/v1/customers", params={"search": "张工"}, headers=admin_headers)
    assert [it["id"] for it in r.json()["items"]] == [a["id"]]
    r = client.get("/api/v1/customers", params={"search": uscc(20).lower()}, headers=admin_headers)
    assert [it["id"] for it in r.json()["items"]] == [a["id"]]
    r = client.get("/api/v1/customers", params={"search": "不存在的客户"}, headers=admin_headers)
    assert r.status_code == 200 and r.json()["total"] == 0 and r.json()["items"] == []
    # 筛选：owner/industry/region/status
    r = client.get("/api/v1/customers", params={"owner_id": "user-sales"}, headers=admin_headers)
    assert [it["id"] for it in r.json()["items"]] == [a["id"]]
    r = client.get("/api/v1/customers", params={"industry": "家电", "region": "华东", "status": "active"}, headers=admin_headers)
    assert r.json()["total"] == 2
    # 分页
    r = client.get("/api/v1/customers", params={"page": 2, "page_size": 1, "sort": "name"}, headers=admin_headers)
    assert r.status_code == 200 and r.json()["total"] == 2 and len(r.json()["items"]) == 1 and r.json()["page"] == 2

    # 越权访问：销售访问他人客户被拒绝并记录安全审计
    r = client.get(f"/api/v1/customers/{b['id']}", headers=sales_headers)
    assert r.status_code == 403 and r.json()["code"] == "FORBIDDEN"
    assert b["name"] not in r.text
    db.expire_all()
    denied = db.scalars(select(AuditEvent).where(AuditEvent.action == "security.access_denied")).all()
    assert any(e.object_id == b["id"] and e.result == "denied" for e in denied)
    # 销售不能读取/修改他人客户
    assert client.patch(f"/api/v1/customers/{b['id']}", json={"notes": "x"}, headers=sales_headers).status_code == 403
    assert client.post(f"/api/v1/customers/{b['id']}/contacts", json={"name": "X", "phone": "13800138000"}, headers=sales_headers).status_code == 403


def test_permissions_for_customer_writes(client, db, admin_headers, sales_headers, viewer_headers, engineer_headers):
    assert post_customer(client, viewer_headers, 30).status_code == 403
    assert post_customer(client, engineer_headers, 30).status_code == 403
    # 销售只能把客户归属自己
    r = post_customer(client, sales_headers, 31, owner_id="user-admin")
    assert r.status_code == 403
    r = post_customer(client, sales_headers, 32)
    assert r.status_code == 200 and r.json()["owner_id"] == "user-sales"
    cid = r.json()["id"]
    # 无 customers.write 的角色不能新增联系人/跟进；无归档权限不能归档
    assert client.post(f"/api/v1/customers/{cid}/contacts", json={"name": "X", "phone": "13800138000"}, headers=viewer_headers).status_code == 403
    assert client.post(f"/api/v1/customers/{cid}/follow-ups", json={"summary": "x"}, headers=viewer_headers).status_code == 403
    assert client.post(f"/api/v1/customers/{cid}/archive", json={"reason": "x"}, headers=engineer_headers).status_code == 403
    # 非管理员不能合并
    r2 = post_customer(client, sales_headers, 33)
    assert r2.status_code == 200
    r = client.post(f"/api/v1/customers/{r2.json()['id']}/merge", json={"target_id": cid, "reason": "x"}, headers=sales_headers)
    assert r.status_code == 403
    # 工程师只读：GET 可用
    assert client.get(f"/api/v1/customers/{cid}", headers=engineer_headers).status_code == 200


def test_patch_version_conflict_and_audit(client, db, admin_headers):
    c = post_customer(client, admin_headers, 40).json()
    # 版本冲突
    r = client.patch(f"/api/v1/customers/{c['id']}", json={"notes": "新备注", "expected_version": 99}, headers=admin_headers)
    assert r.status_code == 409 and r.json()["code"] == "VERSION_CONFLICT"
    assert r.json()["errors"][0] == {"field": "version_no", "current": 1}
    # 正确版本更新
    r = client.patch(
        f"/api/v1/customers/{c['id']}",
        json={"notes": "更新后的备注", "region": "华南", "expected_version": 1},
        headers=admin_headers,
    )
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["notes"] == "更新后的备注" and d["region"] == "华南" and d["version_no"] == 2
    db.expire_all()
    ev = db.scalars(select(AuditEvent).where(AuditEvent.action == "customer.updated")).one()
    assert ev.detail_json["before"]["notes"] == "测试客户"
    assert ev.detail_json["after"]["notes"] == "更新后的备注"
    assert "13800138000" not in json.dumps(ev.detail_json, ensure_ascii=False)
    # 版本号别名 version_no 也可用
    r = client.patch(f"/api/v1/customers/{c['id']}", json={"notes": "再次更新", "version_no": 2}, headers=admin_headers)
    assert r.status_code == 200 and r.json()["version_no"] == 3
    # 重复 USCC 在编辑时也被阻止
    c2 = post_customer(client, admin_headers, 41).json()
    r = client.patch(f"/api/v1/customers/{c2['id']}", json={"uscc": uscc(40), "expected_version": 1}, headers=admin_headers)
    assert r.status_code == 409 and r.json()["code"] == "DUPLICATE_USCC"
    # 非法 USCC
    r = client.patch(f"/api/v1/customers/{c2['id']}", json={"uscc": "91330200MA2AB0000", "expected_version": 1}, headers=admin_headers)
    assert r.status_code == 422 and any(e["field"] == "uscc" for e in r.json()["errors"])
    # 销售不能通过 PATCH 改负责人（须走转移审批）
    cs = post_customer(client, admin_headers, 42, owner_id="user-sales").json()
    r = client.patch(f"/api/v1/customers/{cs['id']}", json={"owner_id": "user-admin", "expected_version": 1}, headers={"X-Xiaosu-User": "user-sales"})
    assert r.status_code == 422 and any(e["field"] == "owner_id" for e in r.json()["errors"])


def test_archive_soft_keeps_history_readonly_and_audited(client, db, admin_headers, viewer_headers):
    c = post_customer(client, admin_headers, 50).json()
    req = make_requirement(client, admin_headers, c["id"], "归档前需求")
    # reason 必填
    r = client.post(f"/api/v1/customers/{c['id']}/archive", json={"reason": "  "}, headers=admin_headers)
    assert r.status_code == 422 and any(e["field"] == "reason" for e in r.json()["errors"])
    r = client.post(f"/api/v1/customers/{c['id']}/archive", json={"reason": "客户停止合作"}, headers=admin_headers)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["status"] == "archived" and d["read_only"] is True and d["version_no"] == 2
    assert len(d["requirements"]) == 1 and d["requirements"][0]["id"] == req["id"]
    assert len(d["contacts"]) == 1  # 历史联系人保留
    # 归档后只读
    assert client.patch(f"/api/v1/customers/{c['id']}", json={"notes": "x", "expected_version": 2}, headers=admin_headers).status_code == 409
    r2 = client.post(f"/api/v1/customers/{c['id']}/archive", json={"reason": "再归档"}, headers=admin_headers)
    assert r2.status_code == 409 and r2.json()["code"] == "CUSTOMER_ARCHIVED"
    r3 = client.post(f"/api/v1/customers/{c['id']}/contacts", json={"name": "新增", "phone": "13800138001"}, headers=admin_headers)
    assert r3.status_code == 409 and r3.json()["code"] == "CUSTOMER_ARCHIVED"
    r4 = client.post(f"/api/v1/customers/{c['id']}/follow-ups", json={"summary": "x"}, headers=admin_headers)
    assert r4.status_code == 409
    # 归档客户仍可读（含完整脱敏行为）
    assert client.get(f"/api/v1/customers/{c['id']}", headers=viewer_headers).status_code == 200
    # 默认列表不包含归档；按 status=archived 可见
    ids_default = [it["id"] for it in client.get("/api/v1/customers", headers=admin_headers).json()["items"]]
    assert c["id"] not in ids_default
    r5 = client.get("/api/v1/customers", params={"status": "archived"}, headers=admin_headers)
    assert [it["id"] for it in r5.json()["items"]] == [c["id"]]
    # 归档不删除需求
    db.expire_all()
    assert db.scalars(select(Requirement).where(Requirement.id == req["id"])).one() is not None
    ev = db.scalars(select(AuditEvent).where(AuditEvent.action == "customer.archived")).one()
    assert ev.detail_json["reason"] == "客户停止合作"
    assert ev.detail_json["before"]["status"] == "active" and ev.detail_json["after"]["status"] == "archived"
    assert ev.detail_json["confirmation"]["confirmed"] is True


def test_contacts_primary_switching_and_deactivation_rules(client, db, admin_headers):
    c = post_customer(client, admin_headers, 60).json()
    cid = c["id"]
    c1 = c["contacts"][0]["id"]
    # 新增第二位联系人设为非主联系人：原主联系人保持唯一
    r = client.post(f"/api/v1/customers/{cid}/contacts", json={"name": "李经理", "phone": "13900139000"}, headers=admin_headers)
    assert r.status_code == 200, r.text
    c2 = r.json()
    assert c2["is_primary"] is False and c2["active"] is True
    # 新增第三位联系人并设为主联系人：同一操作切换
    r = client.post(f"/api/v1/customers/{cid}/contacts", json={"name": "赵总", "email": "zhao@example.com", "is_primary": True}, headers=admin_headers)
    assert r.status_code == 200
    c3 = r.json()
    d = client.get(f"/api/v1/customers/{cid}", headers=admin_headers).json()
    primaries = [x for x in d["contacts"] if x["is_primary"] and x["active"]]
    assert len(primaries) == 1 and primaries[0]["id"] == c3["id"]
    assert all(not x["is_primary"] for x in d["contacts"] if x["id"] in (c1, c2["id"]))
    # 停用主联系人但未指定新主联系人 -> 409 PRIMARY_REQUIRED
    r = client.patch(f"/api/v1/contacts/{c3['id']}", json={"active": False, "is_primary": True}, headers=admin_headers)
    assert r.status_code == 409 and r.json()["code"] == "PRIMARY_REQUIRED"
    d = client.get(f"/api/v1/customers/{cid}", headers=admin_headers).json()
    assert [x["id"] for x in d["contacts"] if x["is_primary"] and x["active"]] == [c3["id"]]
    # 停用主联系人并指定新主联系人 -> 同一操作完成切换
    r = client.patch(
        f"/api/v1/contacts/{c3['id']}",
        json={"active": False, "new_primary_id": c2["id"]},
        headers=admin_headers,
    )
    assert r.status_code == 200, r.text
    assert r.json()["active"] is False and r.json()["is_primary"] is False
    d = client.get(f"/api/v1/customers/{cid}", headers=admin_headers).json()
    active = [x for x in d["contacts"] if x["active"]]
    assert {x["id"] for x in active} == {c1, c2["id"]}
    assert [x["id"] for x in active if x["is_primary"]] == [c2["id"]]
    # 停用非主联系人可行
    r = client.patch(f"/api/v1/contacts/{c1}", json={"active": False}, headers=admin_headers)
    assert r.status_code == 200 and r.json()["active"] is False
    # 停用最后一位有效联系人 -> 409 LAST_CONTACT
    r = client.patch(f"/api/v1/contacts/{c2['id']}", json={"active": False}, headers=admin_headers)
    assert r.status_code == 409 and r.json()["code"] == "LAST_CONTACT"
    # 联系方式不能同时为空；姓名必填；字段清空语义（null）
    r = client.patch(f"/api/v1/contacts/{c2['id']}", json={"phone": None, "email": None}, headers=admin_headers)
    assert r.status_code == 422 and any(e["field"] == "contact" for e in r.json()["errors"])
    r = client.patch(f"/api/v1/contacts/{c2['id']}", json={"name": "  "}, headers=admin_headers)
    assert r.status_code == 422 and any(e["field"] == "name" for e in r.json()["errors"])
    r = client.patch(f"/api/v1/contacts/{c2['id']}", json={"email": None}, headers=admin_headers)
    assert r.status_code == 200 and r.json()["email"] == ""
    # 审计记录前后值且敏感字段脱敏
    db.expire_all()
    evs = db.scalars(select(AuditEvent).where(AuditEvent.action == "contact.updated")).all()
    assert len(evs) >= 3
    text = json.dumps([e.detail_json for e in evs], ensure_ascii=False)
    assert "13900139000" not in text and "13800138000" not in text
    assert any(e.detail_json.get("before", {}).get("active") is True for e in evs)
    assert db.scalars(select(AuditEvent).where(AuditEvent.action == "contact.created")).all()
    # 仅一位有效主联系人恒成立
    d = client.get(f"/api/v1/customers/{cid}", headers=admin_headers).json()
    assert len([x for x in d["contacts"] if x["is_primary"] and x["active"]]) == 1


def test_follow_ups_pending_filter_next_follow_up_and_audit(client, db, admin_headers):
    c = post_customer(client, admin_headers, 70).json()
    cid = c["id"]
    other = post_customer(client, admin_headers, 71).json()
    contact_id = c["contacts"][0]["id"]
    future = "2030-01-02T03:04:05+00:00"
    # 待跟进
    r = client.post(
        f"/api/v1/customers/{cid}/follow-ups",
        json={"channel": "电话", "summary": "首次沟通", "next_action": "寄样", "next_action_at": future, "contact_id": contact_id},
        headers=admin_headers,
    )
    assert r.status_code == 200, r.text
    fu = r.json()
    assert fu["status"] == "pending" and fu["status_label"] == "待跟进"
    assert fu["next_action_at"] == "2030-01-02T03:04:05+00:00"
    assert fu["contact_name"] == "王工" and fu["created_by_name"] == "李工"
    fuid = fu["id"]
    # 已记录（不带下次跟进时间）
    r = client.post(f"/api/v1/customers/{cid}/follow-ups", json={"summary": "已发资料"}, headers=admin_headers)
    assert r.status_code == 200 and r.json()["status"] == "recorded"
    # 联系人必须属于该客户
    r = client.post(f"/api/v1/customers/{other['id']}/follow-ups", json={"summary": "x", "contact_id": contact_id}, headers=admin_headers)
    assert r.status_code == 422 and any(e["field"] == "contact_id" for e in r.json()["errors"])
    # 摘要必填
    assert client.post(f"/api/v1/customers/{cid}/follow-ups", json={"summary": " "}, headers=admin_headers).status_code == 422
    # 非法状态
    assert client.post(f"/api/v1/customers/{cid}/follow-ups", json={"summary": "x", "status": "weird"}, headers=admin_headers).status_code == 422

    # 列表：默认含全部有效客户，即使没有待跟进；带 follow_up_pending/next_follow_up_at
    items = {it["id"]: it for it in client.get("/api/v1/customers", headers=admin_headers).json()["items"]}
    assert items[cid]["follow_up_pending"] is True
    assert items[cid]["next_follow_up_at"] == future
    assert items[cid]["last_follow_up_at"] is not None
    assert items[other["id"]]["follow_up_pending"] is False and items[other["id"]]["next_follow_up_at"] is None

    # 服务端过滤：follow_up_status=pending 与 pending_follow_up=true
    for params in ({"follow_up_status": "pending"}, {"pending_follow_up": "true"}, {"follow_up_status": "pending", "pending_follow_up": "true"}):
        r = client.get("/api/v1/customers", params=params, headers=admin_headers)
        assert r.status_code == 200
        assert [it["id"] for it in r.json()["items"]] == [cid] and r.json()["total"] == 1
    r = client.get("/api/v1/customers", params={"follow_up_status": "done"}, headers=admin_headers)
    assert r.status_code == 200 and r.json()["total"] == 0
    r = client.get("/api/v1/customers", params={"follow_up_status": "bogus"}, headers=admin_headers)
    assert r.status_code == 422
    # 销售范围与待跟进过滤叠加：销售看不到管理员客户的待跟进
    r = client.get("/api/v1/customers", params={"follow_up_status": "pending"}, headers={"X-Xiaosu-User": "user-sales"})
    assert r.status_code == 200 and r.json()["total"] == 0

    # 更新跟进：标记已完成并清空下次时间 -> 不再 pending；审计
    future2 = "2030-02-02T03:04:05+00:00"
    r = client.patch(f"/api/v1/follow-ups/{fuid}", json={"status": "done", "next_action_at": None, "summary": "已完成寄样"}, headers=admin_headers)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "done" and r.json()["next_action_at"] is None and r.json()["summary"] == "已完成寄样"
    r = client.get("/api/v1/customers", params={"follow_up_status": "pending"}, headers=admin_headers)
    assert r.json()["total"] == 0
    items = {it["id"]: it for it in client.get("/api/v1/customers", headers=admin_headers).json()["items"]}
    assert items[cid]["follow_up_pending"] is False
    # 已记录状态也能被 follow_up_status 过滤
    r = client.get("/api/v1/customers", params={"follow_up_status": "recorded"}, headers=admin_headers)
    assert [it["id"] for it in r.json()["items"]] == [cid]
    # 跟进详情展示
    d = client.get(f"/api/v1/customers/{cid}", headers=admin_headers).json()
    assert len(d["follow_ups"]) == 2
    assert d["follow_ups"][0]["contact_name"] == "王工" or d["follow_ups"][0]["contact_name"] == ""
    db.expire_all()
    assert db.scalars(select(AuditEvent).where(AuditEvent.action == "follow_up.created")).all()
    ev = db.scalars(select(AuditEvent).where(AuditEvent.action == "follow_up.updated")).one()
    assert ev.detail_json["before"]["status"] == "pending" and ev.detail_json["after"]["status"] == "done"


def test_transfer_admin_applies_immediately_and_sales_requests_approval(client, db, admin_headers, sales_headers):
    c = post_customer(client, admin_headers, 80).json()
    # 管理员直接生效
    r = client.post(
        f"/api/v1/customers/{c['id']}/transfer",
        json={"owner_id": "user-sales", "region": "华南", "reason": "区域调整"},
        headers=admin_headers,
    )
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["status"] == "applied" and d["approval_id"] is None
    assert d["customer"]["owner_id"] == "user-sales" and d["customer"]["region"] == "华南"
    assert d["customer"]["version_no"] == 2
    assert d["customer"]["owner_name"] == "张经理"
    db.expire_all()
    ev = db.scalars(select(AuditEvent).where(AuditEvent.action == "customer.transferred")).one()
    assert ev.detail_json["reason"] == "区域调整"
    assert ev.detail_json["before"]["owner_id"] == "user-admin" and ev.detail_json["after"]["owner_id"] == "user-sales"
    # 无变化 -> 422
    r = client.post(f"/api/v1/customers/{c['id']}/transfer", json={"owner_id": "user-sales", "region": "华南", "reason": "x"}, headers=admin_headers)
    assert r.status_code == 422
    # 非管理员：仅创建待审批，不改客户
    cs = post_customer(client, sales_headers, 81).json()
    r = client.post(
        f"/api/v1/customers/{cs['id']}/transfer",
        json={"owner_id": "user-admin", "region": "华东", "reason": "客户由总部接手"},
        headers=sales_headers,
    )
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["status"] == "pending" and p["approval_id"] and "审批" in p["message"]
    db.expire_all()
    cust = db.get(Customer, cs["id"])
    assert cust.owner_id == "user-sales" and cust.region == "华东" and cust.version_no == 1
    ap = db.scalars(select(Approval).where(Approval.id == p["approval_id"])).one()
    assert ap.target_type == "customer" and ap.target_id == cs["id"] and ap.gate == "TRANSFER"
    assert ap.decision == "pending" and ap.actor_id == "user-sales"
    assert "客户由总部接手" in ap.comment and "张经理" in ap.comment and "李工" in ap.comment
    notes = db.scalars(select(Notification).where(Notification.user_id == "user-admin")).all()
    assert any("待审批" in n.title for n in notes)
    assert db.scalars(select(AuditEvent).where(AuditEvent.action == "customer.transfer_requested")).one().detail_json["approval_id"] == p["approval_id"]
    # 无原因 -> 422
    assert client.post(f"/api/v1/customers/{cs['id']}/transfer", json={"owner_id": "user-admin", "reason": ""}, headers=sales_headers).status_code == 422
    # 工程师无转移权限
    assert client.post(f"/api/v1/customers/{c['id']}/transfer", json={"region": "华北", "reason": "x"}, headers={"X-Xiaosu-User": "user-engineer"}).status_code == 403


def test_merge_migrates_contacts_followups_requirements_and_is_traceable(client, db, admin_headers, sales_headers):
    source = post_customer(client, admin_headers, 90).json()
    target = post_customer(client, admin_headers, 91).json()
    # 来源：跟进 + 需求
    assert client.post(f"/api/v1/customers/{source['id']}/follow-ups", json={"summary": "来源客户的跟进"}, headers=admin_headers).status_code == 200
    req = make_requirement(client, admin_headers, source["id"], "来源客户需求")
    assert client.post(f"/api/v1/customers/{source['id']}/contacts", json={"name": "来源第二联系人", "phone": "13700137000"}, headers=admin_headers).status_code == 200

    # 非管理员不能合并
    r = client.post(f"/api/v1/customers/{source['id']}/merge", json={"target_id": target["id"], "reason": "重复建档"}, headers=sales_headers)
    assert r.status_code == 403
    # 合并到自身 / 目标不存在 / 原因为空
    assert client.post(f"/api/v1/customers/{source['id']}/merge", json={"target_id": source["id"], "reason": "x"}, headers=admin_headers).status_code == 422
    assert client.post(f"/api/v1/customers/{source['id']}/merge", json={"target_id": "no-such-id", "reason": "x"}, headers=admin_headers).status_code == 404
    assert client.post(f"/api/v1/customers/{source['id']}/merge", json={"target_id": target["id"], "reason": " "}, headers=admin_headers).status_code == 422

    r = client.post(
        f"/api/v1/customers/{source['id']}/merge",
        json={"target_id": target["id"], "target_customer_id": target["id"], "reason": "同一集团重复建档"},
        headers=admin_headers,
    )
    assert r.status_code == 200, r.text
    merged = r.json()
    assert merged["id"] == target["id"] and merged["name"] == target["name"]
    assert merged["merged_from"]["id"] == source["id"] and merged["merged_from"]["reason"] == "同一集团重复建档"
    assert merged["merged_from"]["merged_at"]
    # 联系人迁移：目标原有主联系人保持唯一主联系人，迁移联系人置为非主
    names = {c["name"] for c in merged["contacts"]}
    assert {"王工", "来源第二联系人"} <= names
    assert len(names) >= 2
    active_primaries = [c for c in merged["contacts"] if c["is_primary"] and c["active"]]
    assert len(active_primaries) == 1 and active_primaries[0]["customer_id"] == target["id"]
    assert all(c["customer_id"] == target["id"] for c in merged["contacts"])
    # 跟进与需求迁移，ledger 保留
    assert any(f["summary"] == "来源客户的跟进" for f in merged["follow_ups"])
    assert any(x["id"] == req["id"] for x in merged["requirements"])
    assert merged["requirement_count"] == 1
    # 来源客户只读、保留指向主档入口
    src = client.get(f"/api/v1/customers/{source['id']}", headers=admin_headers).json()
    assert src["status"] == "merged" and src["read_only"] is True and src["merged_into_id"] == target["id"]
    assert src["merged_into"]["id"] == target["id"] and src["merged_into"]["name"] == target["name"]
    assert src["contacts"] == [] and src["follow_ups"] == []
    # 再次合并/修改/归档来源均被拒绝
    assert client.post(f"/api/v1/customers/{source['id']}/merge", json={"target_id": target["id"], "reason": "x"}, headers=admin_headers).status_code == 409
    assert client.post(f"/api/v1/customers/{source['id']}/archive", json={"reason": "x"}, headers=admin_headers).status_code == 409
    # 合并后的目标详情再次读取时仍能追溯来源
    t = client.get(f"/api/v1/customers/{target['id']}", headers=admin_headers).json()
    assert t.get("merged_from", {}).get("id") == source["id"]
    # 列表默认排除已合并；status=merged 可查且带 merged_into
    ids = [it["id"] for it in client.get("/api/v1/customers", headers=admin_headers).json()["items"]]
    assert source["id"] not in ids and target["id"] in ids
    r = client.get("/api/v1/customers", params={"status": "merged"}, headers=admin_headers)
    assert [it["id"] for it in r.json()["items"]] == [source["id"]]
    assert r.json()["items"][0]["merged_into"]["id"] == target["id"]
    # 审计：来源与目标各一条，记录原因/前后值/操作人/moved
    db.expire_all()
    evs = db.scalars(select(AuditEvent).where(AuditEvent.action == "customer.merged")).all()
    assert len(evs) == 2 and {e.object_id for e in evs} == {source["id"], target["id"]}
    source_ev = next(e for e in evs if e.object_id == source["id"])
    target_ev = next(e for e in evs if e.object_id == target["id"])
    assert source_ev.detail_json["reason"] == "同一集团重复建档"
    assert source_ev.detail_json["before"]["status"] == "active" and source_ev.detail_json["after"]["status"] == "merged"
    assert source_ev.detail_json["operator_id"] if "operator_id" in source_ev.detail_json else source_ev.detail_json["confirmation"]["operator_id"] == "user-admin"
    assert target_ev.detail_json["moved"]["follow_ups"] == 1 and target_ev.detail_json["moved"]["requirements"] == 1
    assert source_ev.detail_json["moved"]["contacts"] == 2
    # 归并后需求仍归属目标客户
    rr = client.get(f"/api/v1/requirements/{req['id']}", headers=admin_headers).json()
    assert rr["customer_id"] == target["id"]


def test_customer_requirements_endpoint_returns_items(client, db, admin_headers):
    c = post_customer(client, admin_headers, 100).json()
    assert client.get(f"/api/v1/customers/{c['id']}/requirements", headers=admin_headers).json() == []
    req = make_requirement(client, admin_headers, c["id"], "门锁支架")
    items = client.get(f"/api/v1/customers/{c['id']}/requirements", headers=admin_headers).json()
    assert isinstance(items, list) and len(items) == 1
    it = items[0]
    assert it["id"] == req["id"] and it["code"] == req["code"] and it["title"] == "门锁支架"
    assert it["status"] == "received" and it["status_label"] == "草稿"
    assert it["latest_scheme_id"] is None and it["current_version"] is None
    assert it["route_code"] is None and it["progress"] == 0
    # 详情内 requirements 同形状
    d = client.get(f"/api/v1/customers/{c['id']}", headers=admin_headers).json()
    assert d["requirements"][0]["id"] == req["id"] and d["requirement_count"] == 1


def test_assistant_draft_parse_conflicts_missing_and_no_customer_written(client, db, admin_headers):
    text = (
        "客户名称：宁波华翔电子股份有限公司\n"
        "统一社会信用代码：" + uscc(110) + "\n"
        "联系人：王工\n"
        "电话：13800001234\n"
        "邮箱：wang@huaxiang.example.com\n"
        "地址：浙江省宁波市鄞州区科技路88号"
    )
    r = client.post("/api/v1/assistant/customer-drafts", data={"text": text}, headers=admin_headers)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["draft_id"] and d["fields"]["name"]["value"] == "宁波华翔电子股份有限公司"
    assert d["fields"]["uscc"]["value"] == uscc(110) and d["fields"]["uscc"]["confidence"] == "high"
    assert d["fields"]["contact_name"]["value"] == "王工"
    assert d["fields"]["phone"]["value"] == "13800001234"
    assert d["fields"]["email"]["value"] == "wang@huaxiang.example.com"
    assert "宁波华翔" in d["fields"]["name"]["source"]
    assert d["missing_fields"] == []
    assert d["preview"]["name"] == "宁波华翔电子股份有限公司"
    assert d["preview"]["contacts"][0]["name"] == "王工" and d["preview"]["contacts"][0]["phone"] == "13800001234"
    assert d["preview"]["contacts"][0]["is_primary"] is True
    assert d["disclaimer"] and "不会自动创建客户" in d["disclaimer"]
    # 草稿阶段不得写客户表
    db.expire_all()
    assert db.scalars(select(Customer)).all() == []
    draft = db.get(AssistantDraft, d["draft_id"])
    assert draft.status == "pending" and draft.kind == "customer" and draft.source_text == text
    assert db.scalars(select(AuditEvent).where(AuditEvent.action == "assistant.customer_draft_created")).one()

    # 缺失/非法字段：不猜测电话/USCC
    bad_text = "客户是宁波小塑科技有限公司，联系人 李经理，电话：0571-88889999；另一个号码 13912345678；信用代码 91330200MA2AB00000"
    r = client.post("/api/v1/assistant/customer-drafts", data={"text": bad_text}, headers=admin_headers)
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["fields"]["name"]["value"] == "宁波小塑科技有限公司"
    assert b["fields"]["name"]["confidence"] == "medium"
    assert "uscc" not in b["fields"]
    assert "uscc" in b["missing_fields"]
    assert any("信用代码" in w for w in b["warnings"])
    # 两个号码并列冲突，不被自动选择为确认值
    assert any(c["field"] == "phone" for c in b["conflicts"])
    conflict_phone = next(c for c in b["conflicts"] if c["field"] == "phone")
    assert len(conflict_phone["values"]) == 2
    assert b["fields"]["phone"]["confidence"] == "low"
    assert b["fields"]["contact_name"]["value"] == "李经理"

    # 无电话无邮箱 -> missing_fields 追问，不生成猜测值
    r = client.post("/api/v1/assistant/customer-drafts", data={"text": "公司名称：杭州测试材料有限公司 联系人：赵总"}, headers=admin_headers)
    c = r.json()
    assert "phone" in c["missing_fields"] and "email" in c["missing_fields"]
    assert "phone" not in c["fields"] and "email" not in c["fields"]
    assert c["preview"]["contacts"][0]["phone"] == "" and c["preview"]["contacts"][0]["email"] == ""

    # 自然语言（无冒号）：客户是…，联系人王工 13800001234，邮箱 …
    natural = "客户是宁波小塑科技有限公司，联系人王工 13800001234，邮箱 wang@xiaosu.example.com"
    r = client.post("/api/v1/assistant/customer-drafts", data={"text": natural}, headers=admin_headers)
    n = r.json()
    assert n["fields"]["name"]["value"] == "宁波小塑科技有限公司"
    assert n["fields"]["contact_name"]["value"] == "王工"
    assert n["fields"]["phone"]["value"] == "13800001234"
    assert n["fields"]["email"]["value"] == "wang@xiaosu.example.com"

    # 文本+文件混合：txt 提取内容参与解析
    intake_text = "客户名称：苏州样例精密有限公司\n统一社会信用代码：" + uscc(111) + "\n联系人：钱女士 手机：13600006666\n"
    files = {"files": ("intake.txt", intake_text.encode("utf-8"), "text/plain")}
    r = client.post("/api/v1/assistant/customer-drafts", data={"text": "补充：来源展会"}, files=files, headers=admin_headers)
    assert r.status_code == 200, r.text
    f = r.json()
    assert f["fields"]["name"]["value"] == "苏州样例精密有限公司"
    assert f["fields"]["uscc"]["value"] == uscc(111)
    assert f["fields"]["contact_name"]["value"] == "钱女士"
    assert f["fields"]["phone"]["value"] == "13600006666"
    assert len(f["attachments"]) == 1
    att = f["attachments"][0]
    assert att["kind"] == "customer_intake" and att["original_name"] == "intake.txt"
    assert att["parse_status"] == "parsed" and att["content_url"]
    db.expire_all()
    row = db.get(Attachment, att["id"])
    assert row.entity_type == "assistant_draft" and row.entity_id == f["draft_id"] and len(row.sha256) == 64

    # 空请求 -> 422；不支持的扩展名 -> 422；非图片伪装成 png 不崩溃
    assert client.post("/api/v1/assistant/customer-drafts", data={"text": ""}, headers=admin_headers).status_code == 422
    r = client.post("/api/v1/assistant/customer-drafts", files={"files": ("evil.exe", b"MZ90", "application/octet-stream")}, headers=admin_headers)
    assert r.status_code == 422 and r.json()["code"] == "UPLOAD_REJECTED"
    r = client.post("/api/v1/assistant/customer-drafts", files={"files": ("broken.png", b"not an image", "image/png")}, headers=admin_headers)
    assert r.status_code == 200
    assert any("图片无法解析" in w for w in r.json()["warnings"])


def test_assistant_draft_image_no_ocr_warning_and_confirm_flow(client, db, admin_headers):
    img = Image.new("RGB", (320, 200), "#F5F5F5")
    draw = ImageDraw.Draw(img)
    draw.rectangle((40, 40, 280, 160), fill="#C8C8C8")
    draw.rectangle((60, 60, 110, 90), fill="#222222")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    files = {"files": ("名片截图.png", buf.getvalue(), "image/png")}
    r = client.post("/api/v1/assistant/customer-drafts", files=files, headers=admin_headers)
    assert r.status_code == 200, r.text
    d = r.json()
    assert "截图 OCR 未启用，请粘贴文字或手动补全" in d["warnings"]
    assert d["fields"] == {}
    assert set(d["missing_fields"]) == {"name", "uscc", "contact_name", "phone", "email", "address"}
    assert d["preview"]["contacts"] == []
    att = d["attachments"][0]
    assert att["mime"].startswith("image/") and att["content_url"].startswith("/api/v1/attachments/")
    assert att["original_name"] == "名片截图.png"
    # 附件内容可通过签名 token 无登录访问（缩略图）；错误 token -> 403
    url = att["content_url"]
    rr = client.get(url)
    assert rr.status_code == 200 and rr.content == buf.getvalue()
    bad = url.split("token=")[0] + "token=invalid.token"
    assert client.get(bad).status_code == 403
    tampered = url.replace(att["id"], "00000000-0000-0000-0000-000000000000")
    assert client.get(tampered).status_code == 403
    assert client.get(url.split("?")[0]).status_code == 403
    # 草稿仍不写客户
    db.expire_all()
    assert db.scalars(select(Customer)).all() == []

    # 用户随后手工补齐并确认：POST /customers 带 draft_id
    payload = base_payload(120, name="确认后的客户有限公司")
    payload["draft_id"] = d["draft_id"]
    r = client.post("/api/v1/customers", json=payload, headers=admin_headers)
    assert r.status_code == 200, r.text
    cust = r.json()
    assert cust["name"] == "确认后的客户有限公司"
    db.expire_all()
    draft = db.get(AssistantDraft, d["draft_id"])
    assert draft.status == "confirmed" and draft.confirmed_customer_id == cust["id"]
    created_ev = db.scalars(select(AuditEvent).where(AuditEvent.action == "customer.created")).one()
    assert created_ev.detail_json["draft_id"] == d["draft_id"]
    assert created_ev.detail_json["source"] == "assistant_draft_confirmed"
    assert db.scalars(select(AuditEvent).where(AuditEvent.action == "assistant.customer_draft_confirmed")).one()
    # 重复确认同一草稿 -> 409
    r = client.post("/api/v1/customers", json=payload, headers=admin_headers)
    assert r.status_code == 409 and r.json()["code"] == "DRAFT_ALREADY_CONFIRMED"
    # 复核时发现的重复 USCC 仍然阻断（草稿不绕过唯一性）
    d2 = client.post(
        "/api/v1/assistant/customer-drafts",
        data={"text": "客户名称：重复测试有限公司\n统一社会信用代码：" + uscc(120) + "\n联系人：王工\n电话：13800138000"},
        headers=admin_headers,
    ).json()
    dup_payload = base_payload(121, draft_id=d2["draft_id"])
    dup_payload["uscc"] = uscc(120)
    r = client.post("/api/v1/customers", json=dup_payload, headers=admin_headers)
    assert r.status_code == 409 and r.json()["code"] == "DUPLICATE_USCC"
    assert r.json()["errors"][0]["existing_customer_id"] == cust["id"]
    db.expire_all()
    assert db.get(AssistantDraft, d2["draft_id"]).status == "pending"
    assert len(db.scalars(select(Customer)).all()) == 1
