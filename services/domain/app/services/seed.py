"""演示种子：小塑 AI 的客户/主数据/知识/需求/任务样例（全部明确标注演示）。

所有数据仅用于验收与演示，不构成真实牌号、配方、报价或合规结论。
seed_demo_data() 幂等：已有用户时直接返回；需要重建请使用独立演示数据目录。
"""
from __future__ import annotations

import json
import re
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import REPO_ROOT, get_settings
from ..constants import ALL_ROLES, DEMO_USER_IDS
from ..db import get_session_factory
from ..matching.properties import PROPERTY_LABELS
from ..models import (
    Approval,
    Contact,
    Customer,
    FollowUp,
    FormulaComponent,
    FormulaVersion,
    KnowledgeAsset,
    KnowledgeChunk,
    KnowledgeEvalCase,
    MemoryEntry,
    Message,
    Notification,
    ProcessWindow,
    Product,
    PropertyValue,
    Requirement,
    RequirementBaseline,
    ScheduledJob,
    TaskRun,
    User,
)
from ..security import make_uscc, sha256_bytes, sha256_text
from ..storage import get_storage

DEMO_KNOWLEDGE_DIR = REPO_ROOT / "data" / "demo" / "knowledge"
DEMO_EVAL_CASES = REPO_ROOT / "data" / "demo" / "knowledge_eval_cases.json"

ASSET_TYPES = {
    "pa66-gf30-tds": "tds",
    "pbt-gf30-tds": "tds",
    "pc-abs-tds": "tds",
    "pc-1000-tds": "tds",
    "process-guide": "process_sop",
    "heat-stabilizer-tech-note": "literature",
    "flame-retardant-tech-note": "patent",
    "toughening-tech-note": "literature",
    "hydrolysis-stabilizer-tech-note": "literature",
    "chemical-resistance-research": "literature",
    "cost-basis-note": "other",
    "material-testing-standard": "standard",
    "dishwasher-alternative-literature": "literature",
}

PRODUCT_IMAGES = {
    "PA66-GF30 HF": ("#B8BAB8", ["支架", "卡扣", "长条"]),
    "PBT-GF30 HF": ("#E4DFD3", ["支架", "卡扣", "浅灰"]),
    "PC/ABS FR-200": ("#BFC2C1", ["支架", "卡扣", "浅灰"]),
    "PC-1000": ("#D7E4EC", ["观察窗", "透明", "方形"]),
    "ABS-500": ("#D9D4C8", ["外壳", "浅色"]),
    "PP-T20": ("#5F6468", ["结构件", "深灰"]),
    "PA6-GF30": ("#3E4245", ["汽车件", "深色"]),
    "POM-M90": ("#ECE9E2", ["精密件", "白色"]),
    "PPS-GF40": ("#6B5A45", ["耐热件", "棕色"]),
    "TPU-85A": ("#C9B48E", ["密封件", "米色"]),
    "PPO-PP": ("#A7B0B5", ["洗碗机", "浅灰"]),
    "PC-ABS-GF10": ("#59636B", ["汽车饰件", "深灰"]),
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _uscc(first17: str) -> str:
    return make_uscc(first17)


def _chunk_sections(content: str) -> list[tuple[str, str]]:
    """按 ## 标题切块，保留定位 locator。"""
    parts = re.split(r"(?m)^##\s+", content)
    chunks: list[tuple[str, str]] = []
    head = parts[0].strip()
    if head:
        chunks.append(("§0", head))
    for idx, part in enumerate(parts[1:], start=1):
        text = "## " + part.strip()
        if text.strip():
            chunks.append((f"§{idx}", text))
    return chunks or [("§0", content.strip() or "（空文档）")]


def _seed_users(session: Session) -> None:
    users = [
        (DEMO_USER_IDS["admin"], "李工", "li@xiaosu.demo", "admin", "平台管理员"),
        (DEMO_USER_IDS["sales"], "张经理", "zhang@xiaosu.demo", "sales", "销售/客户经理"),
        (DEMO_USER_IDS["engineer"], "王工", "wang@xiaosu.demo", "engineer", "材料工程师"),
        (DEMO_USER_IDS["process"], "陈工", "chen@xiaosu.demo", "process", "工艺工程师"),
        (DEMO_USER_IDS["quality"], "赵工", "zhao@xiaosu.demo", "quality", "质量/法规"),
        (DEMO_USER_IDS["knowledge_admin"], "周老师", "zhou@xiaosu.demo", "knowledge_admin", "知识运营管理员"),
        (DEMO_USER_IDS["viewer"], "访客", "viewer@xiaosu.demo", "viewer", "只读访客"),
    ]
    for uid, name, email, role, title in users:
        if session.get(User, uid) is None:
            session.add(User(id=uid, tenant_id="tenant_demo", name=name, email=email, role=role, title=title, active=True, is_demo=True))
    session.flush()


def _seed_knowledge(session: Session) -> dict[str, KnowledgeAsset]:
    storage = get_storage()
    assets: dict[str, KnowledgeAsset] = {}
    now = _now()
    for path in sorted(DEMO_KNOWLEDGE_DIR.glob("*.md")):
        key = path.stem
        asset = session.scalar(select(KnowledgeAsset).where(KnowledgeAsset.asset_key == key, KnowledgeAsset.version_no == 1))
        content_bytes = path.read_bytes()
        content_text = content_bytes.decode("utf-8")
        title = content_text.splitlines()[0].lstrip("# ").strip() if content_text.splitlines() else key
        if asset is None:
            stored = storage.save_bytes(content_bytes, category=f"knowledge/{key}", filename=path.name)
            asset = KnowledgeAsset(
                tenant_id="tenant_demo",
                asset_key=key,
                asset_type=ASSET_TYPES.get(key, "literature"),
                title=title,
                version_no=1,
                source_type="demo_seed",
                source_uri=f"data/demo/knowledge/{path.name}",
                original_filename=path.name,
                object_uri=stored.uri,
                mime="text/markdown; charset=utf-8",
                size=stored.size,
                content_hash=sha256_bytes(content_bytes),
                content_text=content_text,
                sync_status="local_only",
                indexed_at=now,
                status="published",
                classification="internal",
                acl_json={"roles": list(ALL_ROLES)},
                license="演示资料，仅限内部验收，不构成生产/采购/合规依据",
                tags_json=["演示资料", key],
                metadata_json={"doc_version": "1.0", "demo": True, "source_file": path.name},
                uploaded_by=DEMO_USER_IDS["knowledge_admin"],
                reviewed_by=DEMO_USER_IDS["quality"],
                reviewed_at=now,
                published_by=DEMO_USER_IDS["knowledge_admin"],
                published_at=now,
                valid_from=date(2026, 1, 1),
                valid_to=date(2027, 12, 31),
                retrieved_at=now,
                is_demo=True,
            )
            session.add(asset)
            session.flush()
            for idx, (locator, text) in enumerate(_chunk_sections(content_text)):
                session.add(KnowledgeChunk(asset_id=asset.id, chunk_no=idx, locator=locator, text=text, content_hash=sha256_text(text)))
        assets[key] = asset
    session.flush()
    return assets


def _seed_eval_cases(session: Session) -> None:
    if session.scalar(select(KnowledgeEvalCase).limit(1)) is not None:
        return
    if not DEMO_EVAL_CASES.exists():
        return
    raw = json.loads(DEMO_EVAL_CASES.read_text(encoding="utf-8"))
    for item in raw:
        session.add(
            KnowledgeEvalCase(
                id=item.get("id") or str(uuid.uuid4()),
                tenant_id="tenant_demo",
                question=item["question"],
                expected_asset_key=item["expected_asset_key"],
                expected_locator=item.get("expected_locator", ""),
                tags_json=item.get("tags", []),
                is_demo=True,
            )
        )
    session.flush()


def _seed_customers(session: Session) -> dict[str, Customer]:
    specs = [
        ("fengchi", "风驰家电制造有限公司", "91330200MA2K8F3D2", "家电制造", "浙江宁波", "展会", "重点客户，洗衣机门锁支架项目", "王工", "13800004821", "wang@fengchi.demo"),
        ("chengming", "澄明杯业有限公司", "91331000MA2P7H4E6", "日用消费品", "浙江台州", "老客户转介绍", "咖啡杯盖与透明件项目", "周女士", "13900005632", "zhou@chengming.demo"),
        ("donglan", "东岚风机有限公司", "91320500MA2Q9J5W8", "工业设备", "江苏苏州", "官网询盘", "风扇叶轮项目", "孙工", "13700006743", "sun@donglan.demo"),
        ("haichuan", "海川家电有限公司", "91440600MA2R3B7C9", "家电制造", "广东佛山", "合作伙伴推荐", "洗碗机支架项目", "陈经理", "13600007854", "chen@haichuan.demo"),
        ("keyuan", "科源储能科技有限公司", "91320400MA2T6N8L4", "新能源", "江苏常州", "行业展会", "储能外壳项目", "刘工", "13500008965", "liu@keyuan.demo"),
    ]
    out: dict[str, Customer] = {}
    now = _now()
    for idx, (key, name, first17, industry, region, source, notes, contact, phone, email) in enumerate(specs):
        existing = session.scalar(select(Customer).where(Customer.name == name, Customer.tenant_id == "tenant_demo"))
        if existing is None:
            existing = Customer(
                tenant_id="tenant_demo",
                name=name,
                uscc=_uscc(first17),
                industry=industry,
                region=region,
                owner_id=DEMO_USER_IDS["sales"],
                source=source,
                status="active",
                notes=notes,
                version_no=1,
                is_demo=True,
                created_by=DEMO_USER_IDS["sales"],
                updated_by=DEMO_USER_IDS["sales"],
                created_at=now - timedelta(days=40 - idx * 3),
                updated_at=now - timedelta(days=1 + idx),
            )
            session.add(existing)
            session.flush()
            session.add(
                Contact(
                    tenant_id="tenant_demo",
                    customer_id=existing.id,
                    name=contact,
                    role="主联系人" if idx == 0 else "项目联系人",
                    phone=phone,
                    email=email,
                    is_primary=True,
                    active=True,
                )
            )
            if idx == 0:
                session.add(
                    Contact(
                        tenant_id="tenant_demo",
                        customer_id=existing.id,
                        name="李经理",
                        role="采购联系人",
                        phone="13800004822",
                        email="li@fengchi.demo",
                        is_primary=False,
                        active=True,
                    )
                )
        out[key] = existing
    session.flush()
    # 跟进记录
    fengchi = out["fengchi"]
    if session.scalar(select(FollowUp).where(FollowUp.customer_id == fengchi.id).limit(1)) is None:
        fc = session.scalar(select(Contact).where(Contact.customer_id == fengchi.id, Contact.is_primary == True))  # noqa: E712
        session.add_all(
            [
                FollowUp(
                    tenant_id="tenant_demo", customer_id=fengchi.id, contact_id=fc.id if fc else None, channel="微信",
                    summary="已确认耐清洗剂要求：高温水+碱性洗涤剂，需补充介质浓度与接触时间。", next_action="补充清洗剂验证方案",
                    next_action_at=now + timedelta(days=2), occurred_at=now - timedelta(days=1), status="pending", created_by=DEMO_USER_IDS["sales"],
                ),
                FollowUp(
                    tenant_id="tenant_demo", customer_id=fengchi.id, contact_id=fc.id if fc else None, channel="电话",
                    summary="确认门锁支架载荷与卡扣装配方式；客户希望优先复用现有产品。", next_action="发送需求澄清问题清单",
                    next_action_at=now - timedelta(hours=3), occurred_at=now - timedelta(days=4), status="recorded", created_by=DEMO_USER_IDS["sales"],
                ),
            ]
        )
    session.flush()
    return out


def _product_specs() -> list[dict[str, Any]]:
    base_app = ["门锁支架", "结构件"]
    specs: list[dict[str, Any]] = [
        dict(
            key="PA66-GF30 HF", supplier="华东新材料（演示）", name="PA66-GF30 HF 无卤阻燃玻纤增强", polymer="PA66",
            category="工程塑料/聚酰胺", reinforcement="30% 玻璃纤维", color="浅灰", color_hex="#B8BAB8",
            shape_tags=["支架", "卡扣", "长条", "浅灰"], features=["无卤阻燃", "玻纤增强", "高耐热", "高强度"],
    app_tags=base_app, process=["注塑"], compliance=["RoHS", "REACH", "无卤"], cost=(17.3, 22.0),
            source_key="pa66-gf30-tds", tags_extra=["家电", "洗衣机"],
        ),
        dict(
            key="PBT-GF30 HF", supplier="江南工程塑料（演示）", name="PBT-GF30 HF 无卤阻燃玻纤增强", polymer="PBT",
            category="工程塑料/聚酯", reinforcement="30% 玻璃纤维", color="本白/浅灰", color_hex="#E4DFD3",
            shape_tags=["支架", "卡扣", "浅灰"], features=["低吸湿", "耐化学性较好", "无卤阻燃"],
    app_tags=base_app, process=["注塑"], compliance=["RoHS", "REACH", "无卤"], cost=(15.6, 19.8),
            source_key="pbt-gf30-tds", tags_extra=["家电", "洗衣机"],
        ),
        dict(
            key="PC/ABS FR-200", supplier="东岚高分子（演示）", name="PC/ABS FR-200 无卤阻燃合金", polymer="PC/ABS",
            category="工程塑料/合金", reinforcement="无玻纤", color="浅灰", color_hex="#BFC2C1",
            shape_tags=["支架", "卡扣", "浅灰", "无玻纤"], features=["外观与流动性较好", "无卤阻燃", "可着色"],
    app_tags=base_app, process=["注塑"], compliance=["RoHS", "REACH", "无卤"], cost=(16.2, 21.0),
            source_key="pc-abs-tds", tags_extra=["家电", "洗衣机"],
        ),
        dict(
            key="PC-1000", supplier="澄明材料（演示）", name="PC-1000 透明注塑级", polymer="PC",
            category="工程塑料/聚碳酸酯", reinforcement="无玻纤", color="透明", color_hex="#D7E4EC",
            shape_tags=["观察窗", "透明", "方形"], features=["高透明", "较高耐热", "高缺口冲击"],
            app_tags=["观察窗", "透明件"], process=["注塑"], compliance=["RoHS", "REACH"], cost=(24.0, 30.0),
            source_key="pc-1000-tds", tags_extra=["家电", "洗衣机"],
        ),
        dict(
            key="ABS-500", supplier="海川塑料（演示）", name="ABS-500 通用注塑级", polymer="ABS",
            category="通用塑料/ABS", reinforcement="无", color="米白", color_hex="#D9D4C8",
            shape_tags=["外壳", "浅色"], features=["易加工", "外观良好"], app_tags=["小家电外壳", "外观件"],
            process=["注塑"], compliance=["RoHS"], cost=(11.0, 15.0), source_key="material-testing-standard", tags_extra=["家电"],
        ),
        dict(
            key="PP-T20", supplier="海川塑料（演示）", name="PP-T20 滑石粉填充级", polymer="PP",
            category="通用塑料/聚丙烯", reinforcement="20% 滑石粉", color="深灰", color_hex="#5F6468",
            shape_tags=["结构件", "深灰"], features=["低成本", "耐化学性较好"], app_tags=["包装", "通用结构件"],
            process=["注塑"], compliance=["RoHS"], cost=(8.0, 11.0), source_key="material-testing-standard", tags_extra=[],
        ),
        dict(
            key="PA6-GF30", supplier="华东新材料（演示）", name="PA6-GF30 玻纤增强级", polymer="PA6",
            category="工程塑料/聚酰胺", reinforcement="30% 玻璃纤维", color="深色", color_hex="#3E4245",
            shape_tags=["汽车件", "深色"], features=["高强度", "耐热"], app_tags=["汽车前端模块", "汽车结构件"],
            process=["注塑"], compliance=["RoHS", "REACH"], cost=(16.0, 20.0), source_key="material-testing-standard", tags_extra=["汽车"],
        ),
        dict(
            key="POM-M90", supplier="江南工程塑料（演示）", name="POM-M90 精密注塑级", polymer="POM",
            category="工程塑料/聚甲醛", reinforcement="无", color="白色", color_hex="#ECE9E2",
            shape_tags=["精密件", "白色"], features=["耐磨", "尺寸稳定"], app_tags=["精密齿轮", "传动件"],
            process=["注塑"], compliance=["RoHS"], cost=(13.0, 17.0), source_key="material-testing-standard", tags_extra=[],
        ),
        dict(
            key="PPS-GF40", supplier="东岚高分子（演示）", name="PPS-GF40 耐高温级", polymer="PPS",
            category="特种工程塑料/PPS", reinforcement="40% 玻璃纤维", color="棕色", color_hex="#6B5A45",
            shape_tags=["耐热件", "棕色"], features=["耐高温", "耐化学"], app_tags=["汽车热管理", "电子耐热件"],
            process=["注塑"], compliance=["RoHS", "REACH"], cost=(42.0, 55.0), source_key="material-testing-standard", tags_extra=["汽车", "电子"],
        ),
        dict(
            key="TPU-85A", supplier="海川塑料（演示）", name="TPU-85A 软质注塑级", polymer="TPU",
            category="热塑性弹性体", reinforcement="无", color="米色", color_hex="#C9B48E",
            shape_tags=["密封件", "米色"], features=["高回弹", "耐磨"], app_tags=["密封圈", "缓冲件"],
            process=["注塑"], compliance=["RoHS"], cost=(20.0, 26.0), source_key="material-testing-standard", tags_extra=[],
        ),
        dict(
            key="PPO-PP", supplier="澄明材料（演示）", name="PPO/PP 共混耐热级", polymer="PPO/PP",
            category="工程塑料/合金", reinforcement="无玻纤", color="浅灰", color_hex="#A7B0B5",
            shape_tags=["洗碗机", "浅灰"], features=["低吸湿", "耐水解", "尺寸稳定"], app_tags=["洗碗机支架", "耐化学"],
            process=["注塑"], compliance=["RoHS", "REACH"], cost=(26.0, 33.0), source_key="material-testing-standard", tags_extra=["洗碗机"],
        ),
        dict(
            key="PC/ABS-GF10", supplier="东岚高分子（演示）", name="PC/ABS-GF10 玻纤增强级", polymer="PC/ABS",
            category="工程塑料/合金", reinforcement="10% 玻璃纤维", color="深灰", color_hex="#59636B",
            shape_tags=["汽车饰件", "深灰"], features=["刚度提升", "外观良好"], app_tags=["汽车内饰件", "汽车结构件"],
            process=["注塑"], compliance=["RoHS", "REACH"], cost=(22.0, 28.0), source_key="material-testing-standard", tags_extra=["汽车"],
        ),
    ]
    return specs


def _seed_products(session: Session, assets: dict[str, KnowledgeAsset]) -> dict[str, Product]:
    out: dict[str, Product] = {}
    now = _now()
    for spec in _product_specs():
        grade = spec["key"]
        existing = session.scalar(
            select(Product).where(Product.supplier == spec["supplier"], Product.grade_code == grade, Product.color == spec["color"], Product.tenant_id == "tenant_demo")
        )
        if existing is None:
            asset = assets.get(spec["source_key"])
            p = Product(
                tenant_id="tenant_demo", grade_code=grade, name=spec["name"], supplier=spec["supplier"], polymer_code=spec["polymer"],
                material_category=spec["category"], reinforcement=spec["reinforcement"], color=spec["color"], color_hex=spec["color_hex"],
                shape_tags_json=spec["shape_tags"], features_json=spec["features"] + spec.get("tags_extra", []),
                application_tags_json=spec["app_tags"], process_methods_json=spec["process"], compliance_json=spec["compliance"],
                supplier_status="正常", commercial_status="量产", availability_status="可用",
                cost_min=spec["cost"][0], cost_max=spec["cost"][1], cost_currency="CNY", cost_basis="演示估算，含税，不含模具摊销与运费",
                status="published", version_no=1, valid_from=date(2026, 1, 1), valid_to=date(2027, 12, 31),
                source_asset_id=asset.id if asset else None, is_demo=True,
                created_by=DEMO_USER_IDS["knowledge_admin"], updated_by=DEMO_USER_IDS["knowledge_admin"],
                created_at=now - timedelta(days=20), updated_at=now - timedelta(days=2),
            )
            session.add(p)
            session.flush()
            p.base_polymer_id = p.id
            existing = p
        out[grade] = existing
    session.flush()
    return out


def _prop(product_id: str, code: str, value_num: float | None = None, value_text: str | None = None, unit: str = "",
          condition: dict | None = None, standard: str = "", source_asset_id: str | None = None, value_type: str = "typical") -> PropertyValue:
    return PropertyValue(
        tenant_id="tenant_demo", product_id=product_id, property_code=code, property_name=PROPERTY_LABELS.get(code, code),
        value_num=value_num, value_text=value_text, unit=unit, test_standard=standard, condition_json=condition or {},
        value_type=value_type, source_asset_id=source_asset_id, revision=1, status="published", valid_until=date(2027, 12, 31), is_demo=True,
    )


def _seed_properties(session: Session, products: dict[str, Product], assets: dict[str, KnowledgeAsset]) -> None:
    if session.scalar(select(PropertyValue).limit(1)) is not None:
        return
    a66 = assets.get("pa66-gf30-tds")
    apbt = assets.get("pbt-gf30-tds")
    apcabs = assets.get("pc-abs-tds")
    apc = assets.get("pc-1000-tds")
    astd = assets.get("material-testing-standard")
    rows: list[PropertyValue] = []
    p = products["PA66-GF30 HF"].id
    rows += [
        _prop(p, "density", 1.36, unit="g/cm³", condition={"temperature_c": 23}, standard="ISO 1183", source_asset_id=a66.id if a66 else None),
        _prop(p, "mfi", 28, unit="g/10min", condition={"temperature_c": 275, "load_kg": 2.16}, standard="ISO 1133", source_asset_id=a66.id if a66 else None),
        _prop(p, "tensile_strength", 175, unit="MPa", condition={"temperature_c": 23, "humidity_pct": 50}, standard="ISO 527-2", source_asset_id=a66.id if a66 else None),
        _prop(p, "tensile_modulus", 10500, unit="MPa", condition={"temperature_c": 23, "humidity_pct": 50}, standard="ISO 527-2", source_asset_id=a66.id if a66 else None),
        _prop(p, "flexural_modulus", 9200, unit="MPa", condition={"temperature_c": 23}, standard="ISO 178", source_asset_id=a66.id if a66 else None),
        _prop(p, "notched_izod", 8.2, unit="kJ/m²", condition={"temperature_c": 23}, standard="ISO 179-1", source_asset_id=a66.id if a66 else None),
        _prop(p, "elongation_at_break", 4.5, unit="%", condition={"temperature_c": 23, "humidity_pct": 50}, standard="ISO 527-2", source_asset_id=a66.id if a66 else None),
        _prop(p, "hdt", 245, unit="°C", condition={"load_mpa": 1.8}, standard="ISO 75-2", source_asset_id=a66.id if a66 else None),
        _prop(p, "heat_aging_retention", 72, unit="%", condition={"temperature_c": 85, "humidity_pct": 85, "duration_h": 1000, "medium": "湿热", "property_measured": "tensile_strength"}, standard="IEC 60216 / 供应商 TDS（演示）", source_asset_id=a66.id if a66 else None),
        _prop(p, "ul94", None, "V-0", "等级", condition={"thickness_mm": 0.8, "color": "浅灰"}, standard="UL 94", source_asset_id=a66.id if a66 else None),
        _prop(p, "water_absorption", 1.2, unit="%", condition={"temperature_c": 23, "duration_h": 24}, standard="ISO 62", source_asset_id=a66.id if a66 else None),
    ]
    p = products["PBT-GF30 HF"].id
    rows += [
        _prop(p, "density", 1.55, unit="g/cm³", condition={"temperature_c": 23}, standard="ISO 1183", source_asset_id=apbt.id if apbt else None),
        _prop(p, "mfi", 22, unit="g/10min", condition={"temperature_c": 250, "load_kg": 2.16}, standard="ISO 1133", source_asset_id=apbt.id if apbt else None),
        _prop(p, "tensile_strength", 135, unit="MPa", condition={"temperature_c": 23, "humidity_pct": 50}, standard="ISO 527-2", source_asset_id=apbt.id if apbt else None),
        _prop(p, "notched_izod", 6.8, unit="kJ/m²", condition={"temperature_c": 23}, standard="ISO 179-1", source_asset_id=apbt.id if apbt else None),
        _prop(p, "elongation_at_break", 3.2, unit="%", condition={"temperature_c": 23, "humidity_pct": 50}, standard="ISO 527-2", source_asset_id=apbt.id if apbt else None),
        _prop(p, "hdt", 205, unit="°C", condition={"load_mpa": 1.8}, standard="ISO 75-2", source_asset_id=apbt.id if apbt else None),
        _prop(p, "heat_aging_retention", 65, unit="%", condition={"temperature_c": 85, "humidity_pct": 85, "duration_h": 1000, "medium": "湿热", "property_measured": "tensile_strength"}, standard="IEC 60216 / 供应商 TDS（演示）", source_asset_id=apbt.id if apbt else None),
        _prop(p, "ul94", None, "V-0", "等级", condition={"thickness_mm": 1.5, "color": "本白"}, standard="UL 94", source_asset_id=apbt.id if apbt else None),
        _prop(p, "water_absorption", 0.08, unit="%", condition={"temperature_c": 23, "duration_h": 24}, standard="ISO 62", source_asset_id=apbt.id if apbt else None),
    ]
    p = products["PC/ABS FR-200"].id
    rows += [
        _prop(p, "density", 1.18, unit="g/cm³", condition={"temperature_c": 23}, standard="ISO 1183", source_asset_id=apcabs.id if apcabs else None),
        _prop(p, "mfi", 18, unit="g/10min", condition={"temperature_c": 260, "load_kg": 5.0}, standard="ISO 1133", source_asset_id=apcabs.id if apcabs else None),
        _prop(p, "tensile_strength", 62, unit="MPa", condition={"temperature_c": 23, "humidity_pct": 50}, standard="ISO 527-2", source_asset_id=apcabs.id if apcabs else None),
        _prop(p, "flexural_modulus", 2300, unit="MPa", condition={"temperature_c": 23}, standard="ISO 178", source_asset_id=apcabs.id if apcabs else None),
        _prop(p, "notched_izod", 45, unit="kJ/m²", condition={"temperature_c": 23}, standard="ISO 179-1", source_asset_id=apcabs.id if apcabs else None),
        _prop(p, "elongation_at_break", 45, unit="%", condition={"temperature_c": 23, "humidity_pct": 50}, standard="ISO 527-2", source_asset_id=apcabs.id if apcabs else None),
        _prop(p, "hdt", 105, unit="°C", condition={"load_mpa": 1.8}, standard="ISO 75-2", source_asset_id=apcabs.id if apcabs else None),
        _prop(p, "heat_aging_retention", 68, unit="%", condition={"temperature_c": 85, "humidity_pct": 85, "duration_h": 1000, "medium": "湿热", "property_measured": "tensile_strength"}, standard="IEC 60216 / 供应商 TDS（演示）", source_asset_id=apcabs.id if apcabs else None),
        _prop(p, "ul94", None, "V-1", "等级", condition={"thickness_mm": 1.5, "color": "浅灰"}, standard="UL 94", source_asset_id=apcabs.id if apcabs else None),
        _prop(p, "water_absorption", 0.25, unit="%", condition={"temperature_c": 23, "duration_h": 24}, standard="ISO 62", source_asset_id=apcabs.id if apcabs else None),
    ]
    p = products["PC-1000"].id
    rows += [
        _prop(p, "density", 1.20, unit="g/cm³", condition={"temperature_c": 23}, standard="ISO 1183", source_asset_id=apc.id if apc else None),
        _prop(p, "mfi", 10, unit="g/10min", condition={"temperature_c": 300, "load_kg": 1.2}, standard="ISO 1133", source_asset_id=apc.id if apc else None),
        _prop(p, "tensile_strength", 65, unit="MPa", condition={"temperature_c": 23, "humidity_pct": 50}, standard="ISO 527-2", source_asset_id=apc.id if apc else None),
        _prop(p, "flexural_modulus", 2350, unit="MPa", condition={"temperature_c": 23}, standard="ISO 178", source_asset_id=apc.id if apc else None),
        _prop(p, "notched_izod", 65, unit="kJ/m²", condition={"temperature_c": 23}, standard="ISO 179-1", source_asset_id=apc.id if apc else None),
        _prop(p, "hdt", 128, unit="°C", condition={"load_mpa": 1.8}, standard="ISO 75-2", source_asset_id=apc.id if apc else None),
        _prop(p, "ul94", None, "V-2", "等级", condition={"thickness_mm": 1.5, "color": "透明"}, standard="UL 94", source_asset_id=apc.id if apc else None),
        _prop(p, "water_absorption", 0.15, unit="%", condition={"temperature_c": 23, "duration_h": 24}, standard="ISO 62", source_asset_id=apc.id if apc else None),
    ]
    # 其他产品给少量已发布物性，保证目录/主数据可演示；不作为目标场景推荐依据。
    extra = {
        "ABS-500": [("density", 1.05, "g/cm³", {"temperature_c": 23}), ("tensile_strength", 45, "MPa", {"temperature_c": 23}), ("hdt", 95, "°C", {"load_mpa": 1.8})],
        "PP-T20": [("density", 1.05, "g/cm³", {"temperature_c": 23}), ("tensile_strength", 28, "MPa", {"temperature_c": 23}), ("hdt", 110, "°C", {"load_mpa": 0.45})],
        "PA6-GF30": [("density", 1.35, "g/cm³", {"temperature_c": 23}), ("tensile_strength", 165, "MPa", {"temperature_c": 23}), ("notched_izod", 9.0, "kJ/m²", {"temperature_c": 23}), ("hdt", 210, "°C", {"load_mpa": 1.8})],
        "POM-M90": [("density", 1.41, "g/cm³", {"temperature_c": 23}), ("tensile_strength", 62, "MPa", {"temperature_c": 23}), ("hdt", 100, "°C", {"load_mpa": 1.8})],
        "PPS-GF40": [("density", 1.65, "g/cm³", {"temperature_c": 23}), ("tensile_strength", 190, "MPa", {"temperature_c": 23}), ("hdt", 260, "°C", {"load_mpa": 1.8})],
        "TPU-85A": [("density", 1.12, "g/cm³", {"temperature_c": 23}), ("tensile_strength", 30, "MPa", {"temperature_c": 23}), ("elongation_at_break", 450, "%", {"temperature_c": 23})],
        "PPO-PP": [("density", 1.08, "g/cm³", {"temperature_c": 23}), ("tensile_strength", 60, "MPa", {"temperature_c": 23}), ("hdt", 135, "°C", {"load_mpa": 1.8}), ("ul94", None, "HB", "等级", {"thickness_mm": 1.5})],
        "PC/ABS-GF10": [("density", 1.24, "g/cm³", {"temperature_c": 23}), ("tensile_strength", 80, "MPa", {"temperature_c": 23}), ("notched_izod", 20, "kJ/m²", {"temperature_c": 23}), ("hdt", 112, "°C", {"load_mpa": 1.8})],
    }
    for grade, values in extra.items():
        pid = products[grade].id
        for item in values:
            if item[0] == "ul94":
                _, _, text, unit, cond = item
                rows.append(_prop(pid, "ul94", None, text, unit, condition=cond, standard="UL 94", source_asset_id=astd.id if astd else None))
            else:
                code, val, unit, cond = item
                rows.append(_prop(pid, code, val, unit=unit, condition=cond, standard="ISO 527-2 / ISO 75-2（演示）" if code in {"tensile_strength", "notched_izod"} else ("ISO 75-2" if code == "hdt" else "ISO 1183"), source_asset_id=astd.id if astd else None))
    session.add_all(rows)
    session.flush()


# 配方组分单价（与 cost-basis-note 对齐，演示）
_PRICES = {
    "PA66": 28.0, "PBT": 24.0, "PC": 32.0, "ABS": 18.0, "PC/ABS": 26.0, "GF-30": 7.0, "FR-P": 48.0,
    "COMP-1": 32.0, "AO-1": 60.0, "TOU-1": 36.0, "HYD-1": 85.0, "LUB-1": 22.0,
}
_ROLE = {
    "PA66": "base_polymer", "PBT": "base_polymer", "PC": "base_polymer", "ABS": "base_polymer_blend", "PC/ABS": "base_polymer",
    "GF-30": "glass_fiber", "FR-P": "flame_retardant", "COMP-1": "compatibilizer", "AO-1": "antioxidant",
    "TOU-1": "toughener", "HYD-1": "hydrolysis_stabilizer", "LUB-1": "lubricant",
}
_NAMES = {
    "PA66": "PA66 基体树脂", "PBT": "PBT 基体树脂", "PC": "PC 基体树脂", "ABS": "ABS 树脂", "PC/ABS": "PC/ABS 合金基体", "GF-30": "无碱玻璃纤维 GF-30",
    "FR-P": "无卤磷系阻燃剂 FR-P", "COMP-1": "相容剂 COMP-1", "AO-1": "抗氧体系 AO-1", "TOU-1": "MAH-g-POE 增韧剂 TOU-1",
    "HYD-1": "抗水解剂 HYD-1", "LUB-1": "润滑剂 LUB-1",
}


def _seed_formulas(session: Session, products: dict[str, Product], assets: dict[str, KnowledgeAsset]) -> dict[str, FormulaVersion]:
    out: dict[str, FormulaVersion] = {}
    now = _now()
    specs = {
        "PA66-GF30 HF": ("PA66-GF30-HF", "PA66-GF30 HF 无卤阻燃基线", [("PA66", 56.0), ("GF-30", 30.0), ("FR-P", 10.0), ("COMP-1", 2.0), ("AO-1", 0.5), ("TOU-1", 1.5)], "heat-stabilizer-tech-note"),
        "PBT-GF30 HF": ("PBT-GF30-HF", "PBT-GF30 HF 无卤阻燃基线", [("PBT", 55.0), ("GF-30", 30.0), ("FR-P", 10.0), ("COMP-1", 2.0), ("AO-1", 1.0), ("TOU-1", 2.0)], "hydrolysis-stabilizer-tech-note"),
        "PC/ABS FR-200": ("PC-ABS-FR200", "PC/ABS FR-200 无卤阻燃基线", [("PC/ABS", 78.0), ("FR-P", 14.0), ("COMP-1", 2.0), ("AO-1", 0.8), ("TOU-1", 5.0), ("LUB-1", 0.2)], "flame-retardant-tech-note"),
        "PC-1000": ("PC-1000", "PC-1000 透明基线", [("PC", 99.5), ("AO-1", 0.3), ("LUB-1", 0.2)], "pc-1000-tds"),
    }
    for grade, (code, name, comps, ev_key) in specs.items():
        product = products[grade]
        existing = session.scalar(select(FormulaVersion).where(FormulaVersion.formula_code == code, FormulaVersion.version_no == 1))
        if existing is not None:
            out[grade] = existing
            continue
        total = round(sum(round(m, 3) for _, m in comps), 3)
        formula = FormulaVersion(
            tenant_id="tenant_demo", product_id=product.id, formula_code=code, version_no=1, name=name,
            purpose="基线配方（演示）" if grade != "PC-1000" else "透明 PC 基线（演示）", base_polymer_code=product.polymer_code,
            base_polymer_id=product.id, source="演示批准配方基线", status="published", total_pct=total,
            valid_from=date(2026, 1, 1), valid_to=date(2027, 12, 31), confidentiality="internal", is_demo=True,
            created_by=DEMO_USER_IDS["engineer"], approved_by=DEMO_USER_IDS["quality"], approved_at=now - timedelta(days=5),
            created_at=now - timedelta(days=10), updated_at=now - timedelta(days=5),
        )
        session.add(formula)
        session.flush()
        ev_asset = assets.get(ev_key)
        for comp_code, mass in comps:
            session.add(
                FormulaComponent(
                    formula_version_id=formula.id, component_code=comp_code, component_name=_NAMES.get(comp_code, comp_code),
                    role=_ROLE.get(comp_code, "other"), mass_pct=mass, min_pct=None, max_pct=None, tolerance_pct=0.1,
                    add_stage="混料" if comp_code not in {"GF-30"} else "侧喂/增强", supplier_code="DEMO",
                    unit_cost_per_kg=_PRICES.get(comp_code), price_currency="CNY", price_valid_until=date(2027, 12, 31),
                    source="演示成本口径", evidence_asset_id=ev_asset.id if ev_asset else None, notes="演示数据，非真实配方",
                )
            )
        out[grade] = formula
    session.flush()
    return out


def _seed_process_windows(session: Session, products: dict[str, Product], formulas: dict[str, FormulaVersion], assets: dict[str, KnowledgeAsset]) -> None:
    if session.scalar(select(ProcessWindow).limit(1)) is not None:
        return
    a = assets.get("process-guide")
    now = _now()
    params = {
        "PA66-GF30 HF": [("干燥", "drying_temp_c", "干燥温度", 80, 85, 90, "°C"), ("干燥", "drying_time_h", "干燥时间", 4, 5, 6, "h"), ("塑化", "barrel_temp_c", "料筒温度", 245, 258, 270, "°C"), ("模具", "mold_temp_c", "模温", 70, 80, 90, "°C"), ("充填", "injection_pressure_mpa", "注射压力", 60, 85, 110, "MPa"), ("保压", "holding_pressure_mpa", "保压压力", 30, 45, 60, "MPa"), ("冷却", "cycle_time_s", "成型周期", 25, 35, 45, "s")],
        "PBT-GF30 HF": [("干燥", "drying_temp_c", "干燥温度", 120, 125, 130, "°C"), ("干燥", "drying_time_h", "干燥时间", 4, 5, 6, "h"), ("塑化", "barrel_temp_c", "料筒温度", 240, 250, 260, "°C"), ("模具", "mold_temp_c", "模温", 70, 80, 90, "°C"), ("充填", "injection_pressure_mpa", "注射压力", 50, 75, 100, "MPa"), ("保压", "holding_pressure_mpa", "保压压力", 25, 40, 55, "MPa"), ("冷却", "cycle_time_s", "成型周期", 25, 35, 45, "s")],
        "PC/ABS FR-200": [("干燥", "drying_temp_c", "干燥温度", 100, 105, 110, "°C"), ("干燥", "drying_time_h", "干燥时间", 3, 3.5, 4, "h"), ("塑化", "barrel_temp_c", "料筒温度", 230, 245, 260, "°C"), ("模具", "mold_temp_c", "模温", 70, 80, 90, "°C"), ("充填", "injection_pressure_mpa", "注射压力", 50, 75, 100, "MPa"), ("保压", "holding_pressure_mpa", "保压压力", 25, 40, 55, "MPa"), ("冷却", "cycle_time_s", "成型周期", 25, 35, 45, "s")],
        "PC-1000": [("干燥", "drying_temp_c", "干燥温度", 115, 120, 125, "°C"), ("干燥", "drying_time_h", "干燥时间", 4, 5, 6, "h"), ("塑化", "barrel_temp_c", "料筒温度", 280, 295, 310, "°C"), ("模具", "mold_temp_c", "模温", 90, 100, 110, "°C"), ("充填", "injection_pressure_mpa", "注射压力", 60, 85, 110, "MPa"), ("保压", "holding_pressure_mpa", "保压压力", 30, 45, 60, "MPa"), ("冷却", "cycle_time_s", "成型周期", 30, 40, 55, "s")],
    }
    for grade, rows in params.items():
        product = products[grade]
        formula = formulas.get(grade)
        group_id = str(uuid.uuid4())
        for stage, code, name, mn, typ, mx, unit in rows:
            session.add(
                ProcessWindow(
                    tenant_id="tenant_demo", window_group_id=group_id, product_id=product.id, formula_version_id=formula.id if formula else None,
                    basis_formula_ref=formula.formula_code if formula else grade, stage=stage, param_code=code, param_name=name,
                    min_val=mn, typ_val=typ, max_val=mx, unit=unit,
                    condition_json={"equipment": "通用注塑机（演示）", "mold": "演示模具", "applicability": "需工艺工程师复核"},
                    applicability_json={"product_id": product.id, "demo": True}, risk_notes="超出窗口需工艺专家复核，不构成现场安全操作规程",
                    source_asset_id=a.id if a else None, status="published", version_no=1, is_demo=True,
                    created_by=DEMO_USER_IDS["process"], created_at=now - timedelta(days=8), updated_at=now - timedelta(days=4),
                )
            )
    session.flush()


def _profile_main() -> dict[str, Any]:
    return {
        "schema_version": "1.0", "source": "guided",
        "scenario": "洗衣机门锁支架；85℃ 湿热与洗涤剂环境；注塑批量；外观浅灰；目标成本 ≤¥18/件、50 万件/年",
        "application_tags": ["门锁支架", "结构件"], "part_weight_g": 460.0, "annual_volume": 500000,
        "identity": {"material_name": "由产品库优先匹配（不指定基体）", "supplier": "未指定", "category": "工程塑料", "state": "颗粒", "appearance": "浅灰", "process": "注塑", "applications": "洗衣机门锁支架", "compliance": ["RoHS", "REACH"]},
        "constraints": [
            {"id": "C-heat", "dimension": "耐热与湿热老化", "property_code": "heat_aging_retention", "operator": ">=", "value": 80, "unit": "%", "priority": "hard", "is_gate": False, "test_standard": "IEC 60216 / 供应商 TDS（85℃/85%RH，1000h）", "condition": {"temperature_c": 85, "humidity_pct": 85, "duration_h": 1000, "medium": "湿热", "property_measured": "tensile_strength"}, "description": "85℃ 湿热老化 1000h 后拉伸强度保持率 ≥80%", "status": "confirmed"},
            {"id": "C-ul94", "dimension": "阻燃", "property_code": "ul94", "operator": "eq", "value": "V-0", "unit": "等级", "priority": "hard", "is_gate": False, "test_standard": "UL 94", "condition": {"thickness_mm": 1.5, "color": "浅灰"}, "description": "1.5 mm 厚度下 UL 94 V-0", "status": "confirmed"},
            {"id": "C-impact", "dimension": "延展性与韧性", "property_code": "notched_izod", "operator": ">=", "value": 7.5, "unit": "kJ/m²", "priority": "hard", "is_gate": False, "test_standard": "ISO 179-1/1eA", "condition": {"temperature_c": 23}, "description": "23℃ 缺口冲击强度 ≥7.5 kJ/m²（卡扣装配不脆断的初始口径）", "status": "confirmed"},
            {"id": "C-cost", "dimension": "成本", "property_code": "cost", "operator": "<=", "value": 18, "unit": "CNY/piece", "priority": "target", "is_gate": False, "test_standard": "", "condition": {"tax_included": True, "include_mold_amortization": False}, "description": "单件成本 ≤ ¥18（含税，不含模具摊销）", "status": "confirmed"},
            {"id": "C-color", "dimension": "颜色与外观", "property_code": "color", "operator": "eq", "value": "浅灰", "unit": "", "priority": "preference", "is_gate": False, "test_standard": "", "condition": {}, "description": "浅灰，外观不能发黄", "status": "confirmed"},
            {"id": "C-compliance", "dimension": "法规", "property_code": "compliance", "operator": "contains_all", "value": ["RoHS", "REACH"], "unit": "标准", "priority": "hard", "is_gate": True, "test_standard": "", "condition": {}, "description": "RoHS / REACH 合规", "status": "confirmed"},
            {"id": "C-process", "dimension": "工艺", "property_code": "process", "operator": "contains", "value": "注塑", "unit": "工艺", "priority": "hard", "is_gate": True, "test_standard": "", "condition": {}, "description": "注塑成型，50 万件/年", "status": "confirmed"},
        ],
        "unknowns": [], "assumptions": [], "conflicts": [], "gap_questions": [], "external_exploration_authorized": False,
    }


def _profile_r1() -> dict[str, Any]:
    return {
        "schema_version": "1.0", "source": "guided", "scenario": "洗衣机观察窗；透明、耐热、抗冲击；注塑批量；目标成本 ≤¥35/件",
        "application_tags": ["观察窗", "透明件"], "part_weight_g": 58.0, "annual_volume": 300000,
        "identity": {"material_name": "由产品库优先匹配（不指定基体）", "supplier": "未指定", "category": "工程塑料", "state": "颗粒", "appearance": "透明", "process": "注塑", "applications": "洗衣机观察窗", "compliance": ["RoHS", "REACH"]},
        "constraints": [
            {"id": "R1C-hdt", "dimension": "耐热性", "property_code": "hdt", "operator": ">=", "value": 120, "unit": "°C", "priority": "hard", "is_gate": False, "test_standard": "ISO 75-2", "condition": {"load_mpa": 1.8}, "description": "HDT ≥120℃（1.8 MPa）", "status": "confirmed"},
            {"id": "R1C-tensile", "dimension": "力学强度", "property_code": "tensile_strength", "operator": ">=", "value": 60, "unit": "MPa", "priority": "hard", "is_gate": False, "test_standard": "ISO 527-2", "condition": {"temperature_c": 23}, "description": "拉伸强度 ≥60 MPa", "status": "confirmed"},
            {"id": "R1C-impact", "dimension": "韧性", "property_code": "notched_izod", "operator": ">=", "value": 50, "unit": "kJ/m²", "priority": "hard", "is_gate": False, "test_standard": "ISO 179-1/1eA", "condition": {"temperature_c": 23}, "description": "缺口冲击强度 ≥50 kJ/m²", "status": "confirmed"},
            {"id": "R1C-color", "dimension": "颜色与外观", "property_code": "color", "operator": "eq", "value": "透明", "unit": "", "priority": "preference", "is_gate": False, "test_standard": "", "condition": {}, "description": "透明，无明显发黄", "status": "confirmed"},
            {"id": "R1C-cost", "dimension": "成本", "property_code": "cost", "operator": "<=", "value": 35, "unit": "CNY/piece", "priority": "target", "is_gate": False, "test_standard": "", "condition": {"tax_included": True, "include_mold_amortization": False}, "description": "单件成本 ≤ ¥35（含税，不含模具摊销）", "status": "confirmed"},
            {"id": "R1C-compliance", "dimension": "法规", "property_code": "compliance", "operator": "contains_all", "value": ["RoHS", "REACH"], "unit": "标准", "priority": "hard", "is_gate": True, "test_standard": "", "condition": {}, "description": "RoHS / REACH 合规", "status": "confirmed"},
            {"id": "R1C-process", "dimension": "工艺", "property_code": "process", "operator": "contains", "value": "注塑", "unit": "工艺", "priority": "hard", "is_gate": True, "test_standard": "", "condition": {}, "description": "注塑成型", "status": "confirmed"},
        ],
        "unknowns": [], "assumptions": [], "conflicts": [], "gap_questions": [], "external_exploration_authorized": False,
    }


def _profile_r3() -> dict[str, Any]:
    return {
        "schema_version": "1.0", "source": "guided", "scenario": "洗碗机支架；高温水与碱性清洗剂环境；注塑；目标成本 ≤¥15/件",
        "application_tags": ["洗碗机支架", "耐化学"], "part_weight_g": 52.0, "annual_volume": 200000,
        "identity": {"material_name": "由产品库优先匹配（不指定基体）", "supplier": "未指定", "category": "工程塑料", "state": "颗粒", "appearance": "浅灰", "process": "注塑", "applications": "洗碗机支架", "compliance": ["RoHS", "REACH"]},
        "constraints": [
            {"id": "R3C-heat", "dimension": "耐热与湿热老化", "property_code": "heat_aging_retention", "operator": ">=", "value": 90, "unit": "%", "priority": "hard", "is_gate": False, "test_standard": "IEC 60216 / 供应商 TDS", "condition": {"temperature_c": 85, "humidity_pct": 85, "duration_h": 1500, "medium": "湿热", "property_measured": "tensile_strength"}, "description": "85℃/85%RH、1500h 后保持率 ≥90%", "status": "confirmed"},
            {"id": "R3C-chemical", "dimension": "耐化学与清洗", "property_code": "chemical_resistance", "operator": "eq", "value": "耐碱性清洗剂", "unit": "等级/文本", "priority": "hard", "is_gate": True, "test_standard": "ISO 22088（参考）", "condition": {"medium": "碱性清洗剂", "concentration_pct": 1.0, "temperature_c": 70, "duration_h": 500}, "description": "70℃、1% 碱性清洗剂 500h 后无开裂/明显劣化", "status": "confirmed"},
            {"id": "R3C-cost", "dimension": "成本", "property_code": "cost", "operator": "<=", "value": 15, "unit": "CNY/piece", "priority": "target", "is_gate": False, "test_standard": "", "condition": {"tax_included": True, "include_mold_amortization": False}, "description": "单件成本 ≤ ¥15（含税，不含模具摊销）", "status": "confirmed"},
            {"id": "R3C-compliance", "dimension": "法规", "property_code": "compliance", "operator": "contains_all", "value": ["RoHS", "REACH"], "unit": "标准", "priority": "hard", "is_gate": True, "test_standard": "", "condition": {}, "description": "RoHS / REACH 合规", "status": "confirmed"},
            {"id": "R3C-process", "dimension": "工艺", "property_code": "process", "operator": "contains", "value": "注塑", "unit": "工艺", "priority": "hard", "is_gate": True, "test_standard": "", "condition": {}, "description": "注塑成型", "status": "confirmed"},
        ],
        "unknowns": [], "assumptions": [], "conflicts": [], "gap_questions": [], "external_exploration_authorized": False,
    }


def _profile_coffee() -> dict[str, Any]:
    return {
        "schema_version": "1.0", "source": "guided", "scenario": "咖啡杯盖；食品接触、透明、耐清洗；注塑批量",
        "application_tags": ["杯盖", "食品接触"], "part_weight_g": 24.0, "annual_volume": 1000000,
        "identity": {"material_name": "由产品库优先匹配（不指定基体）", "supplier": "未指定", "category": "工程塑料", "state": "颗粒", "appearance": "透明", "process": "注塑", "applications": "咖啡杯盖", "compliance": ["GB 4806", "FDA"]},
        "constraints": [
            {"id": "CFC-food", "dimension": "食品接触", "property_code": "compliance", "operator": "contains_all", "value": ["GB 4806", "FDA"], "unit": "标准", "priority": "hard", "is_gate": True, "test_standard": "", "condition": {}, "description": "食品接触合规（GB 4806 / FDA 适用声明）", "status": "confirmed"},
            {"id": "CFC-color", "dimension": "外观", "property_code": "color", "operator": "eq", "value": "透明", "unit": "", "priority": "preference", "is_gate": False, "test_standard": "", "condition": {}, "description": "透明，外观良好", "status": "confirmed"},
            {"id": "CFC-clean", "dimension": "耐清洗", "property_code": "chemical_resistance", "operator": "eq", "value": "耐咖啡/清洗剂", "unit": "等级/文本", "priority": "hard", "is_gate": True, "test_standard": "内部清洗试验（演示）", "condition": {"medium": "咖啡/清洗剂", "temperature_c": 70, "duration_h": 200}, "description": "耐咖啡与清洗剂，无明显应力开裂", "status": "confirmed"},
        ],
        "unknowns": ["杯盖是否接触热咖啡（温度/时间）"], "assumptions": [], "conflicts": [], "gap_questions": [], "external_exploration_authorized": False,
    }


def _seed_requirements(session: Session, customers: dict[str, Customer]) -> dict[str, Requirement]:
    if session.scalar(select(Requirement).limit(1)) is not None:
        return {}
    now = _now()
    out: dict[str, Requirement] = {}
    plans = [
        dict(key="main", code="REQ-0247", customer="fengchi", title="洗衣机门锁支架", description="洗衣机门锁支架，85℃ 漂洗水＋洗涤剂，长期使用；要求无卤阻燃、白色、耐热、延展性较好，目标成本 ≤ ¥18/件、50 万件/年。", status="baseline_confirmed", progress=45, profile=_profile_main, baseline=True, owner=DEMO_USER_IDS["sales"], updated=now - timedelta(minutes=20)),
        dict(key="r1", code="REQ-0242", customer="fengchi", title="洗衣机观察窗", description="洗衣机观察窗，透明、耐热、抗冲击，目标成本 ≤ ¥35/件，注塑批量。", status="baseline_confirmed", progress=45, profile=_profile_r1, baseline=True, owner=DEMO_USER_IDS["sales"], updated=now - timedelta(days=3)),
        dict(key="r3", code="REQ-0244", customer="haichuan", title="洗碗机支架 · 高温高湿耐化学", description="洗碗机支架，长期接触 70℃ 热水与碱性清洗剂，要求 85℃/85%RH 1500h 后保持率 ≥90%，目标成本 ≤¥15/件。", status="needs_evidence", progress=55, profile=_profile_r3, baseline=True, owner=DEMO_USER_IDS["sales"], updated=now - timedelta(days=2), error="库内无可用匹配，需用户授权 R3 库外探索或补充证据"),
        dict(key="coffee", code="REQ-0245", customer="chengming", title="咖啡杯盖 · 食品接触、透明、耐清洗", description="咖啡杯盖，要求食品接触合规、透明、耐咖啡与清洗剂，注塑批量。", status="needs_evidence", progress=55, profile=_profile_coffee, baseline=True, owner=DEMO_USER_IDS["sales"], updated=now - timedelta(days=4), error="食品接触合规与耐清洗证据不足，待补证"),
        dict(key="energy", code="REQ-0243", customer="keyuan", title="储能外壳 · 阻燃、耐候、成本", description="储能外壳，要求 1.5 mm UL 94 V-0、耐候与长期热老化，目标成本待确认。", status="baseline_confirmed", progress=45, profile=None, baseline=False, owner=DEMO_USER_IDS["sales"], updated=now - timedelta(days=1)),
        dict(key="fan", code="REQ-0246", customer="donglan", title="风扇叶轮 · 耐热、动平衡、颜色≤3色", description="风扇叶轮，耐热、动平衡、颜色不超过 3 色，需要进一步澄清测试条件与指标。", status="clarifying", progress=20, profile=None, baseline=False, owner=DEMO_USER_IDS["sales"], updated=now - timedelta(days=1, hours=2)),
    ]
    for idx, plan in enumerate(plans):
        req = Requirement(
            tenant_id="tenant_demo", code=plan["code"], customer_id=customers[plan["customer"]].id, title=plan["title"],
            description=plan["description"], owner_id=plan["owner"], status=plan["status"], progress=plan["progress"],
            profile_draft_json={}, error_message=plan.get("error", ""), is_demo=True, created_by=DEMO_USER_IDS["sales"],
            created_at=plan["updated"] - timedelta(days=2), updated_at=plan["updated"],
        )
        session.add(req)
        session.flush()
        out[plan["key"]] = req
        if plan.get("profile") is not None:
            profile = plan["profile"]()
            req.profile_draft_json = profile
            baseline = RequirementBaseline(
                tenant_id="tenant_demo", requirement_id=req.id, version_no=1, profile_json=profile,
                weight_json={c["id"]: 3 if c.get("priority") == "hard" else 2 if c.get("priority") == "target" else 1 for c in profile.get("constraints", [])},
                change_reason="G0 初始需求基线（演示）", schema_version="1.0", confirmed_by=DEMO_USER_IDS["sales"],
                confirmed_at=plan["updated"] - timedelta(days=1), is_current=True, created_at=plan["updated"] - timedelta(days=1),
            )
            session.add(baseline)
            session.flush()
            req.current_baseline_id = baseline.id
            session.add(Approval(tenant_id="tenant_demo", target_type="baseline", target_id=baseline.id, target_version="1", gate="G0", decision="approved", actor_id=DEMO_USER_IDS["sales"], actor_role="sales", comment="演示 G0 确认：需求与测试口径已确认（演示数据）", created_at=plan["updated"] - timedelta(days=1)))
            # 记忆候选：颜色/成本等已确认偏好，待用户确认后生效
            for key, summary in [("color", "颜色偏好：浅灰（演示项目）"), ("cost", "成本口径：含税、不含模具摊销（演示项目）")]:
                if key == "color" and not any(c.get("property_code") == "color" for c in profile.get("constraints", [])):
                    continue
                session.add(MemoryEntry(tenant_id="tenant_demo", scope="project", scope_id=req.id, user_id=plan["owner"], key=key, summary=summary, source_ref=f"requirement:{req.id}/baseline:{baseline.id}", permission="project", status="candidate"))
            session.add(Message(tenant_id="tenant_demo", requirement_id=req.id, role="assistant", content_json={"text": f"G0 已确认，基线 R1 已冻结；{plan['title']} 进入产品库优先匹配。", "kind": "baseline_confirmed"}))
        elif plan["key"] == "fan":
            draft = {
                "schema_version": "1.0", "source": "guided", "scenario": "风扇叶轮；耐热、动平衡、颜色≤3色；注塑",
                "application_tags": ["叶轮", "风扇件"], "constraints": [], "unknowns": ["最高连续温度与测试条件", "动平衡等级/测试转速", "颜色种类与色差要求"],
                "gap_questions": [
                    {"id": "q-fan-heat", "field": "heat", "priority": "blocking", "blocking": True, "question": "叶轮最高连续工作温度是多少？是长期热老化还是 HDT？测试条件与目标保持率是什么？", "options": ["80℃ 长期", "100℃ 长期", "仅 HDT 要求", "不确定"]},
                    {"id": "q-fan-balance", "field": "balance", "priority": "blocking", "blocking": True, "question": "动平衡要求采用什么标准/等级与测试转速？允许的残余不平衡量是多少？", "options": ["G6.3", "G2.5", "按图纸/客户标准", "不确定"]},
                    {"id": "q-fan-color", "field": "color", "priority": "deferable", "blocking": False, "question": "颜色不超过 3 色的具体颜色与色差要求是什么？是否有指定色板？", "options": ["黑/灰/白", "按色板", "不确定"]},
                ],
                "assumptions": [], "conflicts": [], "external_exploration_authorized": False,
            }
            req.profile_draft_json = draft
            session.add(Message(tenant_id="tenant_demo", requirement_id=req.id, role="assistant", content_json={"text": "已收到风扇叶轮需求。为便于判断可行路线，请先确认以下最高影响的 3 个问题。", "gap_questions": draft["gap_questions"]}))
        else:
            # 储能外壳：仅草稿，等待澄清
            req.profile_draft_json = {"schema_version": "1.0", "source": "guided", "scenario": "储能外壳；阻燃、耐候、成本待确认", "application_tags": ["储能外壳", "户外件"], "constraints": [], "unknowns": ["阻燃等级/厚度", "耐候测试条件", "成本口径"], "gap_questions": []}
        session.flush()
    return out


def _cron_next(cron: str, timezone_name: str = "Asia/Shanghai") -> datetime:
    from croniter import croniter
    from zoneinfo import ZoneInfo

    tz = ZoneInfo(timezone_name)
    base = datetime.now(tz)
    nxt = croniter(cron, base).get_next(datetime)
    return nxt.astimezone(timezone.utc)


def _seed_schedules(session: Session) -> None:
    if session.scalar(select(ScheduledJob).limit(1)) is not None:
        return
    now = _now()
    jobs = [
        ("property-expiry-scan", "物性表到期扫描", "每日扫描物性表、产品认证与知识资产有效期，到期项退出默认推荐并生成复审提醒。", "30 9 * * *", "Asia/Shanghai", True, "success", "扫描完成：0 条过期（演示环境）"),
        ("weknora-incremental-sync", "WeKnora 文档增量同步", "每 30 分钟增量同步已发布知识资产到 WeKnora；未配置时显式降级为本地证据模式。", "*/30 * * * *", "Asia/Shanghai", True, "success", "WeKnora 未配置：使用本地证据模式（演示）"),
        ("product-incremental-import", "产品库增量导入", "每日从 PLM/ERP 增量同步产品与认证候选；未配置时跳过。", "0 8 * * *", "Asia/Shanghai", True, "success", "增量同步任务完成：新增 4（演示）"),
        ("patent-legal-status-refresh", "专利法律状态刷新", "每周刷新专利法律状态与观察日；来源超时进入告警。", "30 7 * * 1", "Asia/Shanghai", True, "warning", "未配置外部专利数据源，本轮跳过；已保留上次观察日"),
        ("knowledge-review-reminder", "知识到期复审提醒", "提前 60/30 天提醒 TDS、标准、认证与 SOP 责任人复审。", "0 9 * * *", "Asia/Shanghai", True, "success", "已生成复审提醒：1 条知识资产将于 30 天内到期（演示）"),
        ("task-retry-cleanup", "任务重试与死信清理", "清理超过重试上限的任务并标记死信，保留人工处理入口。", "0 * * * *", "Asia/Shanghai", False, "success", "无待清理死信任务"),
    ]
    for code, name, desc, cron, tz, enabled, last_status, summary in jobs:
        session.add(
            ScheduledJob(
                tenant_id="tenant_demo", code=code, name=name, description=desc, cron=cron, timezone=tz, enabled=enabled,
                last_run_at=now - timedelta(hours=2), last_status=last_status, last_summary=summary,
                next_run_at=_cron_next(cron, tz), retry_limit=2, timeout_seconds=300, owner_id=DEMO_USER_IDS["admin"],
            )
        )
    session.flush()
    runs = [
        ("property-expiry-scan", "物性表到期扫描", "success", now - timedelta(minutes=35), 2100, "扫描 48 条已发布物性记录：0 条过期，1 条 30 天内到期", "scheduled"),
        ("weknora-incremental-sync", "WeKnora 文档增量同步", "success", now - timedelta(minutes=50), 430, "WeKnora 未配置：使用本地证据模式（演示）", "scheduled"),
        ("product-incremental-import", "产品库增量导入", "success", now - timedelta(hours=2), 1200, "增量同步完成：新增 4 条演示产品草稿", "scheduled"),
        ("patent-legal-status-refresh", "专利法律状态刷新", "warning", now - timedelta(hours=3), 800, "未配置外部专利数据源，本轮跳过；保留上次观察日", "scheduled"),
        ("knowledge-review-reminder", "知识到期复审提醒", "success", now - timedelta(hours=4), 610, "生成 1 条复审提醒通知", "scheduled"),
    ]
    for code, name, status, created, duration_ms, summary, trigger in runs:
        session.add(TaskRun(tenant_id="tenant_demo", job_code=code, trigger=trigger, status=status, started_at=created, finished_at=created + timedelta(milliseconds=duration_ms), duration_ms=duration_ms, summary=summary, detail_json={"demo": True, "job_name": name}, attempt=1, dead_letter=False, trace_id=f"seed-{code}", requested_by=DEMO_USER_IDS["admin"], created_at=created))
    session.flush()


def _seed_notifications(session: Session) -> None:
    if session.scalar(select(Notification).limit(1)) is not None:
        return
    now = _now()
    session.add_all(
        [
            Notification(tenant_id="tenant_demo", user_id=DEMO_USER_IDS["admin"], title="定时任务需要关注", body="专利法律状态刷新未配置外部数据源，本轮已跳过并保留上次观察日。", link="/settings?tab=schedules", category="schedule", read_at=None, created_at=now - timedelta(hours=3)),
            Notification(tenant_id="tenant_demo", user_id=DEMO_USER_IDS["knowledge_admin"], title="知识资产即将到期", body="1 条已发布 TDS/标准资料将在 30 天内到期，请安排复审。", link="/knowledge?tab=documents", category="knowledge", read_at=None, created_at=now - timedelta(hours=4)),
            Notification(tenant_id="tenant_demo", user_id=DEMO_USER_IDS["engineer"], title="方案待评审", body="洗衣机门锁支架方案已生成，等待 G1 方向确认。", link="/requirements", category="approval", read_at=now - timedelta(hours=1), created_at=now - timedelta(hours=5)),
        ]
    )
    session.flush()


def seed_demo_data() -> None:
    """首次启动（空库）时填充完整演示数据；已有用户则跳过。"""
    session = get_session_factory()()
    try:
        if session.scalar(select(User).limit(1)) is not None:
            return
        _seed_users(session)
        assets = _seed_knowledge(session)
        _seed_eval_cases(session)
        customers = _seed_customers(session)
        products = _seed_products(session, assets)
        _seed_properties(session, products, assets)
        formulas = _seed_formulas(session, products, assets)
        _seed_process_windows(session, products, formulas, assets)
        _seed_schedules(session)
        _seed_notifications(session)
        _seed_requirements(session, customers)
        session.commit()
        # 方案/报告依赖匹配引擎；在独立事务中尝试生成，失败不阻塞核心演示数据。
        try:
            seed_demo_schemes()
        except Exception as exc:  # noqa: BLE001
            import logging

            logging.getLogger("xiaosu.seed").warning("演示方案生成暂不可用（可在引擎就绪后重跑 seed_demo_schemes）：%s", exc)
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def seed_demo_schemes() -> None:
    """为演示需求生成 R2/R1 门面方案；依赖 schemes 服务，由匹配模块实现后可用。"""
    # 由后续集成步骤填充/调用 ``app.services.seed_schemes``（如尚不存在则静默跳过）。
    try:
        from .seed_schemes import seed_flag_schemes  # type: ignore

        seed_flag_schemes()
    except ModuleNotFoundError:
        return
