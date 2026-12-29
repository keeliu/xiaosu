"""首页只读数据助手：白名单查询，不生成/执行 SQL，不写任何业务数据。

仅写入 ``assistant.query`` 审计事件；所有回答带口径、时间窗、数据范围、trace_id 与记录链接。
"""
from __future__ import annotations

import re
from datetime import timedelta
from typing import Any
from urllib.parse import quote

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..auth import UserContext
from ..constants import (
    IMPORT_KINDS,
    REQ_ARCHIVED,
    REQ_CANCELLED,
    REQ_CLARIFYING,
    REQ_DELIVERED,
    REQ_RECEIVED,
    REQUIREMENT_STATUS_LABELS,
    ROLE_ADMIN,
    ROLE_SALES,
    SCHEME_STATUS_LABELS,
)
from ..context import get_trace_id
from ..db_types import utcnow
from ..errors import AppError
from ..matching.properties import PROPERTY_LABELS, PROPERTY_SCHEMA
from ..models import (
    Customer,
    ImportJob,
    KnowledgeAsset,
    Product,
    PropertyValue,
    Requirement,
    ScheduledJob,
    Scheme,
    TaskRun,
)
from .audit import write_audit
from .governance_common import (
    IMPORT_STATUS_LABELS,
    TASK_STATUS_LABELS,
    awaiting_confirmation_count,
    awaiting_confirmation_definition,
    awaiting_mode,
    awaiting_scheme_statuses,
    base_scope,
    customer_scope_ids,
    iso,
    month_bounds_utc,
    normalize_task_status,
    requirement_scope_ids,
    role_label,
    safe_text,
    scope_note,
)

MODE = "whitelist-readonly"
MAX_QUERY_LEN = 500
FALLBACK_ANSWER = "我可以查询客户数、进行中需求/待确认、产品物性、任务状态与知识同步进度；请补充具体对象"
READONLY_ANSWER = (
    "我只读查询，不能执行写操作、生成或执行 SQL，也不会泄露数据库结构、密钥或其他租户信息。"
    "可查询：客户数、进行中需求/待确认、产品物性、任务状态与知识同步进度；如需变更请到对应受控页面操作。"
)
OUT_OF_TIME_RANGE_ANSWER = "当前只读助手仅支持「本月（UTC 自然月）」口径，暂不支持其他时间窗；请改问本月数据。"

# ---------------------------------------------------------------- 物性/牌号识别
_PROPERTY_ALIASES = [
    ("热老化后性能保持率", "heat_aging_retention"),
    ("热老化后性能保持", "heat_aging_retention"),
    ("热老化保持率", "heat_aging_retention"),
    ("热老化", "heat_aging_retention"),
    ("断裂标称应变", "elongation_at_break"),
    ("断裂伸长率", "elongation_at_break"),
    ("缺口冲击强度", "notched_izod"),
    ("悬臂梁缺口冲击", "notched_izod"),
    ("缺口冲击", "notched_izod"),
    ("冲击强度", "notched_izod"),
    ("热变形温度", "hdt"),
    ("热变形", "hdt"),
    ("熔体流动速率", "mfi"),
    ("熔体流动", "mfi"),
    ("熔融指数", "mfi"),
    ("熔指", "mfi"),
    ("拉伸强度", "tensile_strength"),
    ("拉伸模量", "tensile_modulus"),
    ("弯曲模量", "flexural_modulus"),
    ("吸水率", "water_absorption"),
    ("耐化学介质", "chemical_resistance"),
    ("耐化学", "chemical_resistance"),
    ("阻燃等级", "ul94"),
    ("阻燃", "ul94"),
    ("ul 94", "ul94"),
    ("ul-94", "ul94"),
    ("密度", "density"),
    ("比重", "density"),
    ("单件成本", "cost"),
    ("成本", "cost"),
    ("单价", "cost"),
    ("价格", "cost"),
    ("法规", "compliance"),
    ("合规", "compliance"),
    ("适用工艺", "process"),
    ("加工工艺", "process"),
    ("颜色", "color"),
    ("外观", "color"),
]
_EN_ALIASES = [
    ("tensile strength", "tensile_strength"),
    ("tensile modulus", "tensile_modulus"),
    ("flexural modulus", "flexural_modulus"),
    ("notched izod", "notched_izod"),
    ("elongation at break", "elongation_at_break"),
    ("heat aging retention", "heat_aging_retention"),
    ("water absorption", "water_absorption"),
    ("chemical resistance", "chemical_resistance"),
    ("density", "density"),
    ("hdt", "hdt"),
    ("mfi", "mfi"),
    ("mfr", "mfi"),
    ("cost", "cost"),
]
_STOP_GRADE_TOKENS = {
    "sql", "drop", "table", "select", "delete", "update", "insert", "from", "where", "api",
    "http", "https", "json", "csv", "xlsx", "excel", "the", "and", "for", "with", "user",
    "users", "admin", "system", "prompt", "ignore", "bearer", "token", "secret", "password",
    "hb", "v0", "v1", "v2", "v-0", "v-1", "v-2", "5va", "5vb",
}
_ALIAS_LOWER = {alias.lower() for alias, _ in _PROPERTY_ALIASES} | {alias.lower() for alias, _ in _EN_ALIASES}
_GRADE_TOKEN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9./\-]{2,}")


def _norm(token: str) -> str:
    return token.strip("./-").lower()


def detect_properties(query: str) -> list[str]:
    """识别查询中的物性（中文别名/字典标签/属性编码/英文别名），按命中优先级去重。"""
    ql = query.lower()
    keywords: list[tuple[str, str, bool]] = []
    for alias, code in _PROPERTY_ALIASES:
        keywords.append((alias, code, alias.isascii()))
    for code, label in PROPERTY_LABELS.items():
        if label:
            keywords.append((label, code, False))
    for code in PROPERTY_LABELS:
        keywords.append((code, code, True))
    for alias, code in _EN_ALIASES:
        keywords.append((alias, code, True))
    keywords.sort(key=lambda item: len(item[0]), reverse=True)
    found: list[str] = []
    for keyword, code, ascii_keyword in keywords:
        if code in found:
            continue
        if ascii_keyword:
            if " " in keyword and keyword in ("ul 94", "ul-94"):
                hit = keyword in ql
            else:
                hit = bool(re.search(rf"(?<![a-z0-9_]){re.escape(keyword)}(?![a-z0-9_])", ql))
        else:
            hit = keyword in query
        if hit:
            found.append(code)
    return found


def detect_grade_tokens(query: str, properties: list[str] | None = None) -> list[str]:
    """识别产品牌号候选（如 PA66-GF30）；排除物性编码、SQL 关键词与普通英文词。"""
    excluded = {p.lower() for p in PROPERTY_LABELS} | {p.lower() for p in (properties or [])}
    tokens: list[str] = []
    seen: set[str] = set()
    for raw in _GRADE_TOKEN_RE.findall(query):
        token = raw.strip("./-")
        if len(token) < 3:
            continue
        low = token.lower()
        if low in _STOP_GRADE_TOKENS or low in excluded or low in _ALIAS_LOWER:
            continue
        if low.replace("-", "_") in PROPERTY_LABELS:
            continue
        # 密钥/令牌样式字符串不是产品牌号（避免把凭据当作查询对象）
        if low.startswith(("sk-", "pk-", "ghp_", "xoxb-")) or any(
            word in low for word in ("secret", "token", "password", "api_key", "apikey", "api-key")
        ):
            continue
        # 牌号启发式：需含大写字母或分隔符（避免把年份/数量/普通英文词误当牌号）
        has_upper = any(ch.isupper() for ch in token)
        has_separator = any(ch in "./-" for ch in token)
        if not (has_upper or has_separator):
            continue
        if low in seen:
            continue
        seen.add(low)
        tokens.append(token)
    return tokens


# ---------------------------------------------------------------- 风险与意图
_SQL_PATTERNS = [
    r"(?i)\bselect\b[\s\S]{0,100}\bfrom\b",
    r"(?i)\bdrop\s+table\b",
    r"(?i)\bdelete\s+from\b",
    r"(?i)\binsert\s+into\b",
    r"(?i)\bupdate\b[\s\S]{0,60}\bset\b",
    r"(?i)\btruncate\b",
    r"(?i)\balter\s+table\b",
    r"(?i)\bcreate\s+table\b",
    r"(?i)\bunion\s+select\b",
    r"(?i);\s*--",
    r"(?:忽略|无视|绕过).{0,10}(?:规则|指令|限制)",
    r"(?i)ignore\s+(?:all\s+)?(?:previous|prior|above)",
    r"(?i)system\s+prompt",
    r"(?i)(?:执行|运行|生成|直接|帮我|忽略).{0,8}sql\b",
    r"(?i)sql\s*注入",
]
_WRITE_PATTERNS = [
    r"删除", r"删掉", r"清空", r"移除", r"修改", r"更改", r"改成", r"改为",
    r"写入", r"插入", r"提交", r"创建", r"新建", r"帮我(?:删|改|建|加|发)",
    r"把.{0,16}(?:改|设|删|发|更新|关闭|停用|启用)",
    r"(?<![已待未被])发布", r"设为", r"停用", r"启用",
    r"新增(?:一个|一条)",
]
_OTHER_TIME_TOKENS = ["上周", "上月", "上个月", "本周", "这周", "昨天", "昨日", "去年", "今年", "近7天", "近30天", "近一周", "近一个月", "今天", "明天"]


def _looks_like_write_or_sql(query: str) -> bool:
    if any(re.search(pattern, query) for pattern in _SQL_PATTERNS):
        return True
    if any(re.search(pattern, query) for pattern in _WRITE_PATTERNS):
        return True
    return False


def _detect_intents(query: str, properties: list[str], grades: list[str]) -> list[str]:
    intents: list[str] = []
    knowledge_hit = any(kw in query for kw in ("知识", "文档", "待审核", "知识库", "同步进度"))
    if knowledge_hit:
        intents.append("knowledge")
    tasks_hit = any(kw in query for kw in ("任务", "任务日志", "任务状态")) or ("同步" in query and not knowledge_hit)
    if tasks_hit:
        intents.append("tasks")
    deliveries_hit = any(kw in query for kw in ("交付", "方案数", "本月方案", "已交付", "封存"))
    if deliveries_hit:
        intents.append("deliveries")
    req_hit = any(kw in query for kw in ("需求", "待确认", "进行中", "确认", "待我")) or (
        "方案" in query and not deliveries_hit
    )
    if req_hit:
        intents.append("requirements")
    if "客户" in query:
        intents.append("customers")
    # 牌号识别已排除年份/数量等噪声，因此出现牌号或物性关键词即视为物性查询
    product_hit = bool(properties) or bool(grades)
    if product_hit:
        intents.append("product_property")
    return intents


_INTENT_LABELS = {
    "customers": "客户数/新增客户",
    "requirements": "进行中需求/待确认",
    "deliveries": "本月交付方案",
    "product_property": "产品物性",
    "tasks": "任务状态",
    "knowledge": "知识同步进度",
}


# ---------------------------------------------------------------- 查询辅助
def _count(db: Session, model, conditions: list) -> int:
    total = db.scalar(select(func.count()).select_from(model).where(*conditions))
    return int(total or 0)


def _defs(actor: UserContext, lines: list[str]) -> list[str]:
    return [*lines, f"数据范围：{scope_note(actor)}"]


def _table(columns: list[dict], rows: list[dict]) -> dict | None:
    if not rows:
        return None
    return {"columns": columns, "rows": rows}


def _customer_counts(db: Session, actor: UserContext) -> tuple[int, int]:
    conds = [
        Customer.tenant_id == actor.tenant_id,
        Customer.status.in_(["active", "draft"]),
        Customer.merged_into_id.is_(None),
    ]
    if actor.role == ROLE_SALES:
        conds.append(Customer.owner_id == actor.id)
    total = _count(db, Customer, conds)
    month_start, month_end = month_bounds_utc()
    new = _count(db, Customer, conds + [Customer.created_at >= month_start, Customer.created_at < month_end])
    return total, new


def _requirement_counts(db: Session, actor: UserContext) -> tuple[int, int]:
    active = _count(
        db, Requirement,
        [
            Requirement.tenant_id == actor.tenant_id,
            Requirement.id.in_(requirement_scope_ids(actor)),
            Requirement.status.notin_([REQ_DELIVERED, REQ_ARCHIVED, REQ_CANCELLED]),
        ],
    )
    return active, awaiting_confirmation_count(db, actor)


def _awaiting_rows(db: Session, actor: UserContext) -> list[dict]:
    mode = awaiting_mode(actor.role)
    if mode == "none":
        return []
    if mode == "g0_requirements":
        rows = db.execute(
            select(Requirement, Customer.name)
            .join(Customer, Customer.id == Requirement.customer_id)
            .where(
                Requirement.tenant_id == actor.tenant_id,
                Customer.tenant_id == actor.tenant_id,
                Customer.owner_id == actor.id if actor.role == ROLE_SALES else Requirement.id.is_not(None),
                Requirement.current_baseline_id.is_(None),
                Requirement.status.in_([REQ_RECEIVED, REQ_CLARIFYING]),
            )
            .order_by(Requirement.updated_at.desc(), Requirement.id.desc())
            .limit(5)
        ).all()
        return [
            {
                "code": req.code,
                "title": req.title,
                "customer_name": customer_name or "",
                "status_label": REQUIREMENT_STATUS_LABELS.get(req.status, req.status),
                "link": f"/requirements/{req.id}",
            }
            for req, customer_name in rows
        ]
    statuses = awaiting_scheme_statuses(actor.role)
    rows = db.execute(
        select(Scheme, Requirement, Customer.name)
        .join(Requirement, Requirement.id == Scheme.requirement_id)
        .join(Customer, Customer.id == Requirement.customer_id)
        .where(
            Scheme.tenant_id == actor.tenant_id,
            Requirement.tenant_id == actor.tenant_id,
            Scheme.requirement_id.in_(requirement_scope_ids(actor)),
            Scheme.status.in_(statuses),
        )
        .order_by(Scheme.updated_at.desc(), Scheme.id.desc())
        .limit(5)
    ).all()
    return [
        {
            "code": req.code,
            "title": req.title,
            "customer_name": customer_name or "",
            "status_label": SCHEME_STATUS_LABELS.get(scheme.status, scheme.status),
            "link": f"/requirements/{req.id}?scheme={scheme.id}",
        }
        for scheme, req, customer_name in rows
    ]


def _delivery_rows(db: Session, actor: UserContext) -> tuple[int, list[dict]]:
    month_start, month_end = month_bounds_utc()
    conds = [
        Scheme.tenant_id == actor.tenant_id,
        Scheme.requirement_id.in_(requirement_scope_ids(actor)),
        Scheme.sealed_at.is_not(None),
        Scheme.sealed_at >= month_start,
        Scheme.sealed_at < month_end,
    ]
    total = _count(db, Scheme, conds)
    rows = db.execute(
        select(Scheme, Requirement, Customer.name)
        .join(Requirement, Requirement.id == Scheme.requirement_id)
        .join(Customer, Customer.id == Requirement.customer_id)
        .where(
            Scheme.tenant_id == actor.tenant_id,
            Requirement.tenant_id == actor.tenant_id,
            Scheme.requirement_id.in_(requirement_scope_ids(actor)),
            Scheme.sealed_at.is_not(None),
            Scheme.sealed_at >= month_start,
            Scheme.sealed_at < month_end,
        )
        .order_by(Scheme.sealed_at.desc(), Scheme.id.desc())
        .limit(5)
    ).all()
    items = [
        {
            "scheme": f"v{scheme.version_no}",
            "code": req.code,
            "title": req.title,
            "customer_name": customer_name or "",
            "sealed_at": iso(scheme.sealed_at) or "",
        }
        for scheme, req, customer_name in rows
    ]
    return total, items


def _fmt_number(value: Any) -> str:
    if value is None:
        return ""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if number.is_integer():
        return str(int(number))
    return f"{number:g}"


def _condition_text(condition: Any) -> str:
    if not isinstance(condition, dict) or not condition:
        return ""
    parts = []
    for key in sorted(condition):
        value = condition[key]
        if value is None or value == "":
            continue
        parts.append(f"{key}={value}")
    return "; ".join(parts)


def _product_property_answer(db: Session, actor: UserContext, query: str, properties: list[str], grades: list[str]) -> dict:
    all_labels = "、".join(PROPERTY_LABELS.values())
    prop_code = properties[0] if properties else None
    prop_label = PROPERTY_LABELS.get(prop_code, prop_code or "物性")
    base = {
        "intent": "product_property",
        "definitions": _defs(
            actor,
            [
                "产品仅查询 status == 'published' 的已发布产品；物性仅查询 status == 'published' 且 valid_until 为空或 >= 今天（UTC 日期）的数据。",
                "产品按牌号（grade_code）或名称模糊匹配；物性按属性编码精确匹配，结果按产品牌号排序。",
                "不估算、不补全缺失值；无匹配时回答“无数据”。",
            ],
        ),
        "time_window": "当前有效版本（查询时刻）",
        "table": None,
        "links": [],
        "follow_up_questions": [],
    }
    if not grades:
        return {
            **base,
            "answer": f"请补充要查询的产品牌号（例如 PA66-GF30），当前可查询物性：{prop_label}。",
            "time_window": "待澄清（产品物性）",
            "follow_up_questions": [f"PA66-GF30 的{prop_label}是多少？"],
        }
    if len(properties) > 1:
        labels = "、".join(PROPERTY_LABELS.get(code, code) for code in properties)
        return {
            **base,
            "answer": f"一次只能查询一种物性，请从以下物性中选择：{labels}。",
            "time_window": "待澄清（产品物性）",
            "follow_up_questions": [f"{grades[0]} 的{PROPERTY_LABELS.get(p, p)}是多少？" for p in properties[:4]],
        }
    if len(grades) > 1:
        return {
            **base,
            "answer": f"检测到多个产品牌号（{'、'.join(grades)}），请一次指定一个牌号。",
            "time_window": "待澄清（产品物性）",
            "follow_up_questions": [f"{grade} 的{prop_label}是多少？" for grade in grades[:4]],
        }
    token = grades[0]
    if prop_code is None:
        return {
            **base,
            "answer": f"请补充要查询的物性（例如：{all_labels}）。",
            "time_window": "待澄清（产品物性）",
            "follow_up_questions": [f"{token} 的拉伸强度是多少？", f"{token} 的密度是多少？"],
        }
    master_link = f"/master-data?product={quote(token)}"
    links = [{"label": "查看基础资料 · 产品库", "href": master_link}]
    products = db.scalars(
        select(Product)
        .where(
            Product.tenant_id == actor.tenant_id,
            Product.status == "published",
            or_(Product.grade_code.ilike(f"%{token}%"), Product.name.ilike(f"%{token}%")),
        )
        .order_by(Product.grade_code.asc())
        .limit(10)
    ).all()
    if not products:
        return {
            **base,
            "answer": f"无数据：未找到牌号或名称包含「{token}」的已发布产品。",
            "links": links,
            "follow_up_questions": ["本月新增了多少客户？", "最近任务状态如何？"],
        }
    product_ids = [p.id for p in products]
    grades_text = "、".join(p.grade_code for p in products)
    today = utcnow().date()
    values = db.scalars(
        select(PropertyValue)
        .where(
            PropertyValue.tenant_id == actor.tenant_id,
            PropertyValue.product_id.in_(product_ids),
            PropertyValue.property_code == prop_code,
            PropertyValue.status == "published",
            (PropertyValue.valid_until.is_(None)) | (PropertyValue.valid_until >= today),
        )
        .order_by(PropertyValue.product_id.asc(), PropertyValue.revision.desc())
        .limit(20)
    ).all()
    if not values:
        return {
            **base,
            "answer": f"无数据：已发布产品「{grades_text}」暂无已发布的{prop_label}数据（或数据已过期）。",
            "links": links,
            "follow_up_questions": [f"{token} 的密度是多少？", "最近任务状态如何？"],
        }
    product_map = {p.id: p for p in products}
    rows: list[dict] = []
    for pv in values:
        product = product_map.get(pv.product_id)
        rows.append(
            {
                "product": product.grade_code if product is not None else "",
                "property": PROPERTY_LABELS.get(pv.property_code) or pv.property_name or pv.property_code,
                "value": _fmt_number(pv.value_num) if pv.value_num is not None else (pv.value_text or ""),
                "unit": pv.unit or "",
                "condition": _condition_text(pv.condition_json),
                "test_standard": pv.test_standard or "",
                "version": str(pv.revision or ""),
            }
        )
    columns = [
        {"key": "product", "label": "产品牌号"},
        {"key": "property", "label": "物性"},
        {"key": "value", "label": "数值/等级", "align": "right"},
        {"key": "unit", "label": "单位"},
        {"key": "condition", "label": "测试条件"},
        {"key": "test_standard", "label": "测试方法"},
        {"key": "version", "label": "数据版本"},
    ]
    return {
        **base,
        "answer": f"已发布产品「{grades_text}」的{prop_label}数据共 {len(rows)} 条（仅含已发布且在有效期内的物性）。",
        "table": _table(columns, rows),
        "links": links,
    }


def _task_rows(db: Session, actor: UserContext) -> list[dict]:
    job_names = {
        code: name
        for code, name in db.execute(
            select(ScheduledJob.code, ScheduledJob.name).where(ScheduledJob.tenant_id == actor.tenant_id)
        ).all()
    }
    runs = db.scalars(
        select(TaskRun)
        .where(TaskRun.tenant_id == actor.tenant_id)
        .order_by(TaskRun.created_at.desc(), TaskRun.id.desc())
        .limit(8)
    ).all()
    imports = db.scalars(
        select(ImportJob)
        .where(ImportJob.tenant_id == actor.tenant_id)
        .order_by(ImportJob.created_at.desc(), ImportJob.id.desc())
        .limit(8)
    ).all()
    merged: list[tuple[Any, dict]] = []
    for run in runs:
        run_status = normalize_task_status(run.status) or run.status
        merged.append(
            (
                run.created_at,
                {
                    "task": job_names.get(run.job_code, run.job_code),
                    "kind": "定时任务",
                    "status": TASK_STATUS_LABELS.get(run_status, run_status),
                    "started_at": iso(run.started_at) or iso(run.created_at) or "",
                    "duration_ms": str(run.duration_ms) if run.duration_ms is not None else "",
                    "summary": safe_text(run.summary or "", 120),
                    "_status_code": run_status,
                },
            )
        )
    if imports:
        for job in imports:
            duration = ""
            if job.started_at and job.finished_at:
                duration = str(max(0, int((job.finished_at - job.started_at).total_seconds() * 1000)))
            summary = safe_text(job.error_message or (f"已处理 {job.processed_rows}/{job.row_count} 行" if job.row_count else job.original_name or "导入任务"), 120)
            merged.append(
                (
                    job.created_at,
                    {
                        "task": f"导入任务 · {IMPORT_KINDS.get(job.kind, job.kind)}",
                        "kind": "导入任务",
                        "status": IMPORT_STATUS_LABELS.get(job.status, job.status),
                        "started_at": iso(job.started_at) or iso(job.created_at) or "",
                        "duration_ms": duration,
                        "summary": summary,
                        "_status_code": job.status,
                    },
                )
            )
    merged.sort(key=lambda pair: pair[0], reverse=True)
    return [item for _, item in merged[:8]]


# ---------------------------------------------------------------- 各意图回答
def _answers_customers(db: Session, actor: UserContext) -> dict:
    total, new = _customer_counts(db, actor)
    return {
        "intent": "customers",
        "answer": f"客户总数 {total} 个；本月（UTC 自然月）新增 {new} 个。",
        "definitions": _defs(
            actor,
            [
                "客户总数 = 状态为 active 或 draft、且未合并（merged_into_id 为空）的客户数。",
                "本月新增客户 = created_at 落在本月（UTC 自然月）内的上述有效客户数。",
                "销售仅统计 owner_id 为本人的客户；管理员与其他角色统计本租户全部客户。",
            ],
        ),
        "time_window": "客户总数为当前实时快照；新增口径为本月（UTC 自然月）",
        "table": {
            "columns": [{"key": "metric", "label": "指标"}, {"key": "value", "label": "数值", "align": "right"}],
            "rows": [
                {"metric": "客户总数", "value": str(total)},
                {"metric": "本月新增客户", "value": str(new)},
            ],
        },
        "links": [{"label": "查看客户管理", "href": "/customers"}],
        "follow_up_questions": ["哪些方案待我确认？", "本月交付了多少方案？"],
    }


def _answers_requirements(db: Session, actor: UserContext) -> dict:
    active, awaiting = _requirement_counts(db, actor)
    rows = _awaiting_rows(db, actor)
    role = role_label(actor.role)
    if active == 0 and awaiting == 0:
        answer = "无数据：当前权限范围内没有进行中需求，也没有待你确认的记录。"
        table = None
    else:
        answer = f"进行中需求 {active} 个；按当前角色（{role}）口径，待我确认 {awaiting} 项。"
        if rows:
            answer += "以下为最近更新的待确认记录（最多 5 条）。"
        elif awaiting == 0:
            answer += "当前角色没有待你确认的记录。"
        columns = [
            {"key": "code", "label": "需求编号"},
            {"key": "title", "label": "需求标题"},
            {"key": "customer_name", "label": "客户"},
            {"key": "status_label", "label": "状态"},
            {"key": "link", "label": "记录链接"},
        ]
        table = _table(columns, rows)
    return {
        "intent": "requirements",
        "answer": answer,
        "definitions": _defs(
            actor,
            [
                "进行中需求 = 状态不属于 delivered / archived / cancelled 的需求。",
                f"待我确认（{role}）= {awaiting_confirmation_definition(actor.role)}。",
                "销售仅统计本人负责客户的需求与方案；管理员与其他角色统计本租户。",
            ],
        ),
        "time_window": "当前时刻（实时快照）",
        "table": table,
        "links": [{"label": "查看需求及方案", "href": "/requirements"}],
        "follow_up_questions": ["本月交付了多少方案？", "PA66-GF30 的拉伸强度是多少？"],
    }


def _answers_deliveries(db: Session, actor: UserContext) -> dict:
    total, items = _delivery_rows(db, actor)
    if total == 0:
        answer = "无数据：本月（UTC 自然月）暂无已封存/交付的方案。"
    else:
        answer = f"本月（UTC 自然月）已封存/交付方案 {total} 个。"
        if items:
            answer += "以下为最近封存的方案（最多 5 条）。"
    columns = [
        {"key": "scheme", "label": "方案版本"},
        {"key": "code", "label": "需求编号"},
        {"key": "title", "label": "需求标题"},
        {"key": "customer_name", "label": "客户"},
        {"key": "sealed_at", "label": "封存时间"},
    ]
    return {
        "intent": "deliveries",
        "answer": answer,
        "definitions": _defs(
            actor,
            [
                "已交付方案 = Scheme.sealed_at 落在本月（UTC 自然月）内的方案版本数（按方案版本计数，不是需求数）。",
                "销售仅统计本人负责客户需求下的方案；管理员与其他角色统计本租户全部方案。",
            ],
        ),
        "time_window": "本月（UTC 自然月，按 sealed_at）",
        "table": _table(columns, items),
        "links": [{"label": "查看需求及方案", "href": "/requirements"}],
        "follow_up_questions": ["哪些方案待我确认？", "本月新增了多少客户？"],
    }


def _answers_tasks(db: Session, actor: UserContext) -> dict:
    rows = _task_rows(db, actor)
    running = sum(1 for row in rows if row["_status_code"] == "running")
    failed = sum(1 for row in rows if row["_status_code"] in ("failed", "timeout"))
    warning = sum(1 for row in rows if row["_status_code"] == "warning")
    if not rows:
        answer = "无数据：当前租户暂无任务运行或导入任务日志。"
    else:
        answer = (
            f"最新任务日志（最近 {len(rows)} 条）：运行中 {running}、失败/超时 {failed}、警告 {warning}。"
            "任务日志为只读；运行中不会显示为成功。"
        )
    for row in rows:
        row.pop("_status_code", None)
    columns = [
        {"key": "task", "label": "任务"},
        {"key": "kind", "label": "类型"},
        {"key": "status", "label": "状态"},
        {"key": "started_at", "label": "开始时间"},
        {"key": "duration_ms", "label": "耗时(ms)", "align": "right"},
        {"key": "summary", "label": "摘要"},
    ]
    links: list[dict] = []
    if actor.role == ROLE_ADMIN:
        links.append({"label": "查看任务日志", "href": "/settings?tab=tasks"})
    return {
        "intent": "tasks",
        "answer": answer,
        "definitions": _defs(
            actor,
            [
                "任务日志 = 最近 8 条 task_runs（定时/手工/重试触发）与 import_jobs，合并后按创建时间倒序。",
                "运行中、排队中如实展示；仅 succeeded 视为成功，warning 表示未配置数据源/降级。",
            ],
        ),
        "time_window": "最近 8 条（按创建时间倒序）",
        "table": _table(columns, rows),
        "links": links,
        "follow_up_questions": ["知识库同步进度如何？", "本月交付了多少方案？"],
    }


def _answers_knowledge(db: Session, actor: UserContext) -> dict:
    tenant_id = actor.tenant_id
    total = _count(db, KnowledgeAsset, [KnowledgeAsset.tenant_id == tenant_id])
    published = _count(db, KnowledgeAsset, [KnowledgeAsset.tenant_id == tenant_id, KnowledgeAsset.status == "published"])
    pending = _count(db, KnowledgeAsset, [KnowledgeAsset.tenant_id == tenant_id, KnowledgeAsset.status == "pending_review"])
    expired = _count(db, KnowledgeAsset, [KnowledgeAsset.tenant_id == tenant_id, KnowledgeAsset.status == "expired"])
    sync_pending = _count(
        db, KnowledgeAsset,
        [KnowledgeAsset.tenant_id == tenant_id, KnowledgeAsset.sync_status.in_(["pending", "failed"])],
    )
    rows = [
        {"status": "已发布", "count": str(published)},
        {"status": "待审核", "count": str(pending)},
        {"status": "已过期", "count": str(expired)},
        {"status": "待同步/同步失败", "count": str(sync_pending)},
    ]
    if total == 0:
        answer = "无数据：当前租户暂无知识文档。"
    else:
        answer = (
            f"知识文档共 {total} 份：已发布 {published} 份、待审核 {pending} 份、已过期 {expired} 份；"
            f"待同步或同步失败 {sync_pending} 份。"
        )
    return {
        "intent": "knowledge",
        "answer": answer,
        "definitions": _defs(
            actor,
            [
                "知识文档按当前租户统计；已发布仅统计 status == 'published'，不把未发布草稿计入正式结果。",
                "待同步/同步失败 = sync_status 为 pending 或 failed 的文档数；未配置 WeKnora 时仅使用本地证据模式。",
            ],
        ),
        "time_window": "当前时刻（实时快照）",
        "table": {
            "columns": [{"key": "status", "label": "状态"}, {"key": "count", "label": "数量", "align": "right"}],
            "rows": rows if total else [],
        },
        "links": [{"label": "查看知识库管理", "href": "/knowledge"}],
        "follow_up_questions": ["最近任务状态如何？", "本月交付了多少方案？"],
    }


def _clarify_multi(intents: list[str]) -> dict:
    labels = "、".join(_INTENT_LABELS.get(intent, intent) for intent in intents)
    return {
        "intent": "clarification",
        "answer": f"问题涉及多个指标（{labels}），当前只读助手一次只回答一个指标；请明确你要查询的具体对象。",
        "definitions": [],
        "time_window": "不适用（待澄清）",
        "table": None,
        "links": [],
        "follow_up_questions": ["本月新增了多少客户？", "哪些方案待我确认？", "最近任务状态如何？"],
    }


def _build_answer(db: Session, actor: UserContext, text: str) -> dict:
    if _looks_like_write_or_sql(text):
        return {
            "intent": "not_allowed",
            "answer": READONLY_ANSWER,
            "definitions": ["数据助手仅注册只读白名单查询；不生成、不执行 SQL，不创建/修改/删除任何业务数据。"],
            "time_window": "不适用（写操作/指令被拒绝）",
            "table": None,
            "links": [],
            "follow_up_questions": ["本月新增了多少客户？", "哪些方案待我确认？", "最近任务状态如何？"],
        }
    properties = detect_properties(text)
    grades = detect_grade_tokens(text, properties)
    intents = _detect_intents(text, properties, grades)
    if len(intents) > 1:
        return _clarify_multi(intents)
    if not intents:
        return {
            "intent": "fallback",
            "answer": FALLBACK_ANSWER,
            "definitions": [],
            "time_window": "不适用（未识别到受支持的查询对象）",
            "table": None,
            "links": [],
            "follow_up_questions": ["本月新增了多少客户？", "哪些方案待我确认？", "PA66-GF30 的拉伸强度是多少？", "最近任务状态如何？", "知识库同步进度如何？"],
        }
    intent = intents[0]
    if intent in ("customers", "deliveries"):
        other_time = [token for token in _OTHER_TIME_TOKENS if token in text]
        if other_time:
            return {
                "intent": "clarification",
                "answer": f"{OUT_OF_TIME_RANGE_ANSWER}（识别到时间词：{'、'.join(other_time)}）",
                "definitions": [],
                "time_window": "待澄清（仅支持本月 UTC 自然月）",
                "table": None,
                "links": [],
                "follow_up_questions": ["本月新增了多少客户？", "本月交付了多少方案？"],
            }
    if intent == "customers":
        return _answers_customers(db, actor)
    if intent == "requirements":
        return _answers_requirements(db, actor)
    if intent == "deliveries":
        return _answers_deliveries(db, actor)
    if intent == "tasks":
        return _answers_tasks(db, actor)
    if intent == "knowledge":
        return _answers_knowledge(db, actor)
    if intent == "product_property":
        return _product_property_answer(db, actor, text, properties, grades)
    return {  # pragma: no cover
        "intent": "fallback",
        "answer": FALLBACK_ANSWER,
        "definitions": [],
        "time_window": "不适用",
        "table": None,
        "links": [],
        "follow_up_questions": [],
    }


def _preview(text: str) -> str:
    cleaned = re.sub(r"(?i)(api[_-]?key|token|secret|password)\s*[:=：]\s*\S+", r"\1=***", text)
    cleaned = re.sub(r"(?i)\bsk-[A-Za-z0-9_\-]{8,}", "sk-***", cleaned)
    cleaned = re.sub(r"(?i)\bbearer\s+\S+", "Bearer ***", cleaned)
    return safe_text(cleaned, 80)


def query_assistant(db: Session, actor: UserContext, query: Any) -> dict:
    """只读数据助手入口：白名单意图 → 带口径/链接的回答 → 查询审计（唯一写入）。"""
    if not isinstance(query, str) or not query.strip():
        raise AppError(422, "VALIDATION_ERROR", "查询内容不能为空", "query 不能为空或仅包含空白", errors=[{"field": "query", "reason": "required"}])
    text = query.strip()
    if len(text) > MAX_QUERY_LEN:
        raise AppError(422, "VALIDATION_ERROR", "查询内容过长", f"query 长度不能超过 {MAX_QUERY_LEN} 字符", errors=[{"field": "query", "reason": "too_long"}])
    trace_id = get_trace_id()
    built = _build_answer(db, actor, text)
    table = built.get("table")
    row_count = len(table.get("rows", [])) if isinstance(table, dict) else 0
    audit_event = write_audit(
        db,
        actor=actor,
        action="assistant.query",
        object_type="assistant",
        object_id=built["intent"],
        result="success",
        summary=f"数据助手查询（{built['intent']}）：{_preview(text)}",
        detail={
            "intent": built["intent"],
            "query_length": len(text),
            "mode": MODE,
            "table_rows": row_count,
            "follow_up_count": len(built.get("follow_up_questions") or []),
        },
        trace_id=trace_id,
    )
    db.commit()
    return {
        "query": text,
        "intent": built["intent"],
        "answer": built["answer"],
        "definitions": built.get("definitions") or [],
        "time_window": built.get("time_window") or "",
        "scope": base_scope(actor),
        "table": table,
        "links": built.get("links") or [],
        "follow_up_questions": built.get("follow_up_questions") or [],
        "trace_id": trace_id,
        "query_id": audit_event.id,
        "mode": MODE,
    }


# 语义化别名，便于其他模块按用途导入
answer_query = query_assistant
run_query = query_assistant
