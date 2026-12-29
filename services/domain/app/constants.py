"""领域常量：角色、权限、状态、导航与默认值。"""
from __future__ import annotations

ROLE_ADMIN = "admin"
ROLE_SALES = "sales"
ROLE_ENGINEER = "engineer"
ROLE_PROCESS = "process"
ROLE_QUALITY = "quality"
ROLE_KNOWLEDGE = "knowledge_admin"
ROLE_VIEWER = "viewer"

ROLE_LABELS = {
    ROLE_ADMIN: "平台管理员",
    ROLE_SALES: "销售/客户经理",
    ROLE_ENGINEER: "材料工程师",
    ROLE_PROCESS: "工艺工程师",
    ROLE_QUALITY: "质量/法规",
    ROLE_KNOWLEDGE: "知识运营管理员",
    ROLE_VIEWER: "只读访客",
}

ALL_ROLES = list(ROLE_LABELS.keys())

# 权限键集合；admin 拥有 "*"。
ROLE_PERMISSIONS: dict[str, set[str]] = {
    ROLE_ADMIN: {"*"},
    ROLE_SALES: {
        "dashboard.read", "customers.read", "customers.write", "customers.archive", "customers.transfer",
        "requirements.read", "requirements.write", "requirements.baseline", "requirements.feedback",
        "schemes.read", "knowledge.read", "master_data.read", "assistant.query", "notifications.read",
        "memory.read", "memory.confirm", "memory.write",
    },
    ROLE_ENGINEER: {
        "dashboard.read", "customers.read", "requirements.read", "requirements.write", "requirements.baseline",
        "requirements.feedback", "schemes.read", "schemes.generate", "schemes.g1", "feedback.write",
        "knowledge.read", "master_data.read", "master_data.write", "master_data.review", "master_data.publish",
        "imports.read", "imports.write", "assistant.query", "notifications.read", "memory.read",
        "memory.confirm", "memory.write",
    },
    ROLE_PROCESS: {
        "dashboard.read", "customers.read", "requirements.read", "requirements.write", "requirements.baseline",
        "requirements.feedback", "schemes.read", "schemes.generate", "schemes.g1", "schemes.g2", "feedback.write",
        "knowledge.read", "master_data.read", "master_data.write", "master_data.review", "master_data.publish",
        "imports.read", "imports.write", "assistant.query", "notifications.read", "memory.read",
        "memory.confirm", "memory.write",
    },
    ROLE_QUALITY: {
        "dashboard.read", "customers.read", "requirements.read", "schemes.read", "schemes.g2",
        "requirements.feedback", "feedback.write", "knowledge.read", "knowledge.review",
        "master_data.read", "master_data.review", "assistant.query", "audit.read", "notifications.read",
        "memory.read", "memory.confirm", "memory.write",
    },
    ROLE_KNOWLEDGE: {
        "dashboard.read", "customers.read", "requirements.read", "schemes.read", "knowledge.read",
        "knowledge.write", "knowledge.review", "knowledge.publish", "knowledge.retire",
        "master_data.read", "master_data.write", "master_data.review", "master_data.publish",
        "imports.read", "imports.write", "assistant.query", "notifications.read", "memory.read",
        "requirements.feedback", "feedback.write",
        "memory.confirm", "memory.write",
    },
    ROLE_VIEWER: {
        "dashboard.read", "customers.read", "requirements.read", "schemes.read", "knowledge.read",
        "master_data.read", "assistant.query", "notifications.read", "memory.read",
    },
}

# 导航（与 设计规范/design-tokens.json primaryNavItems 对齐）
NAV_ITEMS = [
    {"id": "home", "label": "首页", "order": 1, "path": "/", "adminOnly": False},
    {"id": "customers", "label": "客户管理", "order": 2, "path": "/customers", "adminOnly": False},
    {"id": "requirements", "label": "需求及方案管理", "order": 3, "path": "/requirements", "adminOnly": False},
    {"id": "knowledge", "label": "知识库管理", "order": 4, "path": "/knowledge", "adminOnly": False},
    {"id": "masterData", "label": "基础资料", "order": 5, "path": "/master-data", "adminOnly": False},
    {"id": "settings", "label": "系统配置", "order": 6, "path": "/settings", "adminOnly": True},
]

# 需求状态（PRD 4.1 状态机）
REQ_RECEIVED = "received"
REQ_CLARIFYING = "clarifying"
REQ_BASELINE_CONFIRMED = "baseline_confirmed"
REQ_MATCHING = "matching"
REQ_OPTIMIZING = "optimizing"
REQ_RESEARCHING = "researching"
REQ_RECOMMENDING = "recommending"
REQ_VERIFYING = "verifying"
REQ_AWAITING_CONFIRM = "awaiting_confirm"
REQ_FEEDBACK_TRIAGE = "feedback_triage"
REQ_DELIVERED = "delivered"
REQ_NEEDS_EVIDENCE = "needs_evidence"
REQ_FAILED = "failed"
REQ_CANCELLED = "cancelled"
REQ_ARCHIVED = "archived"

REQUIREMENT_STATUS_LABELS = {
    REQ_RECEIVED: "草稿",
    REQ_CLARIFYING: "对话澄清",
    REQ_BASELINE_CONFIRMED: "G0 已确认",
    REQ_MATCHING: "产品匹配",
    REQ_OPTIMIZING: "R2 同基体优化",
    REQ_RESEARCHING: "R3 库外探索",
    REQ_RECOMMENDING: "R1 现有产品推荐",
    REQ_VERIFYING: "证据校核",
    REQ_AWAITING_CONFIRM: "待评审",
    REQ_FEEDBACK_TRIAGE: "反馈分诊",
    REQ_DELIVERED: "已封存/交付",
    REQ_NEEDS_EVIDENCE: "证据不足",
    REQ_FAILED: "失败",
    REQ_CANCELLED: "已取消",
    REQ_ARCHIVED: "已归档",
}

# 方案状态
SCHEME_DRAFT = "draft"
SCHEME_AWAITING_G1 = "awaiting_g1"
SCHEME_AWAITING_G2 = "awaiting_g2"
SCHEME_SEALED = "sealed"
SCHEME_REJECTED = "rejected"
SCHEME_SUPERSEDED = "superseded"

SCHEME_STATUS_LABELS = {
    SCHEME_DRAFT: "草稿",
    SCHEME_AWAITING_G1: "待 G1 方向确认",
    SCHEME_AWAITING_G2: "待 G2 工程复核",
    SCHEME_SEALED: "已封存",
    SCHEME_REJECTED: "已退回",
    SCHEME_SUPERSEDED: "已被替代",
}

# 知识资产生命周期
KA_RECEIVED = "received"
KA_PARSING = "parsing"
KA_EXTRACTED = "extracted"
KA_PENDING_REVIEW = "pending_review"
KA_APPROVED = "approved"
KA_PUBLISHED = "published"
KA_SUPERSEDED = "superseded"
KA_EXPIRED = "expired"
KA_ARCHIVED = "archived"
KA_RETIRED = "retired"
KA_RETRIEVAL_BLOCKED = "retrieval_blocked"
KA_REJECTED = "rejected"

KA_STATUS_LABELS = {
    KA_RECEIVED: "已接收",
    KA_PARSING: "解析中",
    KA_EXTRACTED: "已抽取待校对",
    KA_PENDING_REVIEW: "待审核",
    KA_APPROVED: "已审核待发布",
    KA_PUBLISHED: "已发布",
    KA_SUPERSEDED: "已被替代",
    KA_EXPIRED: "已过期",
    KA_ARCHIVED: "已归档",
    KA_RETIRED: "已退役",
    KA_RETRIEVAL_BLOCKED: "暂停召回",
    KA_REJECTED: "审核驳回",
}

ASSET_TYPE_LABELS = {
    "product_document": "产品资料",
    "tds": "TDS/技术数据表",
    "sds": "SDS/安全数据表",
    "formula_doc": "配方资料（受控）",
    "process_sop": "工艺/SOP",
    "patent": "专利",
    "standard": "标准",
    "literature": "技术文献",
    "regulation": "法规/合规",
    "report": "检测/试验报告",
    "other": "其他",
}

CLASSIFICATIONS = {"public": "公开", "internal": "内部", "confidential": "受控", "restricted": "机密"}
HIGH_RISK_CLASSIFICATIONS = {"confidential", "restricted"}
HIGH_RISK_ASSET_TYPES = {"formula_doc", "patent", "regulation"}

# 主数据状态
MD_DRAFT = "draft"
MD_PENDING_REVIEW = "pending_review"
MD_APPROVED = "approved"
MD_PUBLISHED = "published"
MD_EXPIRED = "expired"
MD_SUPERSEDED = "superseded"
MD_ARCHIVED = "archived"
MD_REJECTED = "rejected"

# 导入任务状态
IMPORT_PRECHECK = "precheck"
IMPORT_QUEUED = "queued"
IMPORT_RUNNING = "running"
IMPORT_PAUSED = "paused"
IMPORT_SUCCEEDED = "succeeded"
IMPORT_PARTIAL = "partial"
IMPORT_FAILED = "failed"
IMPORT_CANCELLED = "cancelled"

IMPORT_KINDS = {
    "product": "产品资料",
    "property": "物性表",
    "formula": "配方库",
    "process": "工艺说明",
    "patent": "专利与标准",
    "literature": "技术文献",
}

FEEDBACK_CATEGORIES = [
    "INSUFFICIENT_INFO",
    "REQUIREMENT_CHANGE",
    "SWITCH_PRODUCT",
    "IMPROVE_PROPERTY",
    "EXTERNAL_EXPLORATION",
    "DATA_QUALITY",
    "NOISE_OR_NEW_RUN",
]
FEEDBACK_LABELS = {
    "INSUFFICIENT_INFO": "信息不足/需补充澄清",
    "REQUIREMENT_CHANGE": "需求变更",
    "SWITCH_PRODUCT": "更换现有产品",
    "IMPROVE_PROPERTY": "同基体提升物性",
    "EXTERNAL_EXPLORATION": "库外证据探索",
    "DATA_QUALITY": "数据/证据质量问题",
    "NOISE_OR_NEW_RUN": "无关或另起任务",
}

FEEDBACK_ROUTE_TO = {
    "INSUFFICIENT_INFO": "clarifying",
    "REQUIREMENT_CHANGE": "clarifying_new_baseline",
    "SWITCH_PRODUCT": "matching",
    "IMPROVE_PROPERTY": "optimizing",
    "EXTERNAL_EXPLORATION": "researching",
    "DATA_QUALITY": "evidence_review",
    "NOISE_OR_NEW_RUN": "new_run",
}

# 报告/证据等级
EVIDENCE_LEVEL_A = "A"
EVIDENCE_LEVEL_B = "B"
EVIDENCE_LEVEL_C = "C"
EVIDENCE_LEVEL_LABELS = {"A": "已发布标准/TDS/批准记录", "B": "同行评审文献/专利实施例", "C": "内部演示资料/待验证线索"}

# 默认用户（演示种子会创建同 id）
DEMO_USER_IDS = {
    "admin": "user-admin",
    "sales": "user-sales",
    "engineer": "user-engineer",
    "process": "user-process",
    "quality": "user-quality",
    "knowledge_admin": "user-knowledge",
    "viewer": "user-viewer",
}

# 系统配置默认值
DEFAULT_SETTINGS = {
    "organization": {
        "tenant_name": "小塑 AI 演示租户",
        "timezone": "Asia/Shanghai",
        "locale": "zh-CN",
        "units": "SI",
        "report_footer": "小塑 AI · 塑料方案工作台 · 仅供工程评审",
        "demo_banner": True,
    },
    "models": {
        "mode": "guided",
        "text_model": "",
        "vision_model": "",
        "embedding_model": "",
        "rerank_model": "",
        "temperature": 0.2,
        "timeout_s": 30,
        "max_retries": 2,
        "note": "未配置模型网关时使用受引导的确定性生成，不伪造模型结论。",
    },
    "tools": {
        "enabled": ["catalog.match", "formula.check", "property.compare_normalized", "evidence.verify", "cost.estimate", "risk.review"],
        "timeout_s": 20,
        "max_retries": 2,
        "budget_note": "确定性安全校验不可关闭；工具调用写运行账本。",
    },
    "notifications": {
        "in_app": True,
        "email_enabled": False,
        "email_recipients": [],
        "im_enabled": False,
        "im_webhook": "",
        "minimal_content": True,
    },
    "security": {
        "audit_retention_days": 365,
        "session_timeout_minutes": 480,
        "upload_max_mb": 50,
        "import_sync_max_rows": 500,
        "import_sync_max_bytes": 5242880,
    },
    "approvals": {
        "g0_required": True,
        "g1_required": True,
        "g2_required": True,
        "two_person_high_risk_knowledge": True,
        "two_person_master_data": True,
    },
}
