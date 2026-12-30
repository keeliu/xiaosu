# 小塑 AI 技术规范

> 版本：v5.0 实现基线 · 2026-12-29  
> 关联：[架构设计](architecture.md)、[OpenSpec 设计](../openspec/changes/archive/2026-12-29-deliver-xiaosu-ai-workbench/design.md)、能力主规格 `openspec/specs/`（归档变更：`openspec/changes/archive/2026-12-29-deliver-xiaosu-ai-workbench/`）。  
> 本文是研发与验收的技术契约；若与能力规格冲突，以能力规格的行为要求为准，并回改本文。

## 1. 技术栈与版本基线

| 层 | 选型 | 版本/说明 |
|---|---|---|
| DSH 运行时 | DeepSeek Harness | 运行版本 `0.4.0-rc.1`；Bundle `engines.dsh: "^0.4.0-rc.1"` |
| Client 插件 | React + JSX → esbuild CJS → DSH `window.__ModuleLoader__` | 仅 `require('react')`；不引用宿主 UI 组件包；样式自研 `xs-` 前缀 |
| Host 插件 | Node.js ESM | 无运行时 npm 依赖；使用全局 `fetch`、`node:*`；注册 `webServer`、`tools`、`systemPrompt` |
| 领域服务 | Python 3.12+、FastAPI、Pydantic v2、SQLAlchemy 2.x、Alembic | 模块化单体；OpenAPI 3.1 |
| 数据 | SQLite（本地/测试）/ PostgreSQL 16+（生产） | SQLAlchemy 方言隔离；生产可启用 RLS、pgvector、pg_jieba（部署增强） |
| 异步 | 默认进程内 JobRunner + 持久任务表；可选 Celery 5 + Redis 7 | 业务语义与任务表不绑定实现 |
| 对象存储 | 本地目录（开发）/ S3 或 MinIO（生产） | 抽象接口；SHA-256、版本/路径、短期签名 URL |
| 文档解析 | PyMuPDF、python-docx、openpyxl、xlrd、Pillow、numpy | PDF/DOCX/XLSX/XLS/CSV/图片；OCR 可选（另行安装） |
| 图像 | Pillow + numpy | 质量检测、EXIF、归一化派生图、颜色特征；VLM/Embedding 可选 |
| 模板 | Jinja2 | 报告与证据页；自动转义；自包含 HTML/CSS |
| 安全 | HMAC 签名、Fernet（cryptography）、USCC 校验、标准库 hashlib/hmac | 报告令牌、密钥加密、脱敏；JWT/Passlib 预留生产身份接入 |
| 测试 | pytest、httpx/TestClient、OpenAPI 契约、Node 构建/静态检查 | 单元、属性、API E2E、UI 实际走查 |

## 2. 配置与环境变量

| 变量 | 默认 | 说明 |
|---|---|---|
| `XIAOSU_ENV` | `development` | `development`/`test`/`production` |
| `XIAOSU_DATA_DIR` | `<repo>/data/runtime` | SQLite、对象存储、密钥文件、报告等本地数据根；生产使用外部存储/数据库 |
| `DATABASE_URL` | `sqlite:///data/runtime/xiaosu.db` | 生产改为 PostgreSQL URL；测试用独立临时库 |
| `XIAOSU_AUTO_MIGRATE` | `1`（dev/test）/ `0`（production） | 仅本地/测试自动 `create_all`；生产通过 Alembic 升级 |
| `XIAOSU_SEED_DEMO` | `1`（dev/demo）/ `0`（production） | 首次启动自动填充演示数据；生产必须为 0 |
| `XIAOSU_DEMO_AUTH` | `1`（dev/demo）/ `0`（production） | 允许 `X-Xiaosu-User` 选择种子用户；生产关闭并由网关注入身份 |
| `XIAOSU_SERVICE_TOKEN` | 空 | 若设置，领域服务要求 `X-Xiaosu-Service-Token` 匹配（Host 代理自动附带） |
| `XIAOSU_SECRET_KEY` | 本地自动生成于数据目录 `secret.key` | 用于报告令牌/密钥加密；生产必须由环境/密钥管理提供，禁止提交 |
| `XIAOSU_PUBLIC_BASE_URL` | 空 | 可选，报告/外部链接基础 URL；同源相对路径优先 |
| `XIAOSU_API_URL`（Host 插件） | `http://127.0.0.1:8787` | Host 代理目标的领域服务地址 |
| `XIAOSU_HOST_TIMEOUT_MS` | `30000` | 代理超时（报告/导入上传可放宽） |
| `XIAOSU_JOB_BACKEND` | `thread` | `thread`/`inline`（测试）；生产中可替换为 Celery |
| `XIAOSU_JOB_CONCURRENCY` | `2` | 后台线程并发 |
| `XIAOSU_JOB_POLL_MS` | `120` | 导入任务进度回调/暂停轮询间隔（测试可调小） |
| `XIAOSU_IMPORT_MAX_ROWS` | `20000` | 单文件最大行数（可配置）；同步阈值固定 500 行/5MB（可由系统配置覆盖） |
| `XIAOSU_UPLOAD_MAX_MB` | `50` | 单文件大小上限；报告/知识/需求附件适用 |
| `XIAOSU_YIELD_TOLERANCE` | `0.1` | 配方质量分数合计容差（百分点） |
| `WEKNORA_BASE_URL` | 空 | 例：`http://124.221.124.157`（生产建议 HTTPS 反代 + 私网白名单）；未配置=本地模式 |
| `WEKNORA_API_KEY` | 空 | 仅服务端；也可在配置页加密保存（DB 中的密文优先/环境变量回退） |
| `WEKNORA_KB_ID` | `2f472cee-d30d-426f-8510-740277e8ba80` | 知识库 ID（默认来自 PRD，未连接时不生效） |
| `WEKNORA_TIMEOUT_S` | `8` | 连接/检索超时 |
| `WEKNORA_MOCK` | `0` | 测试时启用 Mock 适配器 |
| `XIAOSU_LLM_BASE_URL` / `XIAOSU_LLM_API_KEY` / `XIAOSU_LLM_MODEL` | 空 | 可选模型网关；未配置=引导式 Agent |
| `XIAOSU_OCR_ENABLED` | `0` | 可选 OCR；未启用时图片不猜测文字 |
| `XIAOSU_SCHEDULER_ENABLED` | `0`（演示）/ `1`（生产） | 进程内轻量调度开关；或由 Celery Beat 驱动 |
| `XIAOSU_CORS_ORIGINS` | 空 | 本地独立调试时允许的来源；DSH 同源不需要 |

环境变量按环境隔离；`.env` 仅用于本地，不提交真实值。仓库提供 `.env.example`。

## 3. 领域数据模型

> 所有主键为 UUID 字符串；所有业务表带 `tenant_id`（默认 `tenant_demo`）；时间使用 UTC `timestamptz`（SQLite 存储 ISO UTC）；软删除/归档以状态字段表达。完整列见 ORM 与 Alembic；以下为契约级定义。

### 3.1 核心表

| 表 | 关键字段 | 约束/说明 |
|---|---|---|
| `customers` | id, tenant_id, name, uscc, industry, region, owner_id, source, status(draft/active/archived/merged), merged_into_id, notes, version_no, is_demo, created_by, updated_by, created_at, updated_at | 非合并记录 `(tenant_id, uscc)` 唯一（应用层校验）；仅归档/合并，不物理删除；`version_no` 乐观锁 |
| `contacts` | id, tenant_id, customer_id, name, role, phone, email, is_primary, active, created_at, updated_at | 每个客户最多一个 `is_primary=true` 的有效联系人；至少一位有效联系人；电话/邮箱脱敏返回 |
| `follow_ups` | id, tenant_id, customer_id, contact_id, channel, summary, next_action, next_action_at, occurred_at, status(recorded/pending/completed), created_by, created_at, updated_at | 挂在客户/联系人时间线；草稿可编辑；已记录不静默覆盖 |
| `requirements` | id, tenant_id, code, customer_id, title, description, owner_id, status, route_code, progress, current_baseline_id, latest_scheme_id, active_scheme_id, is_demo, created_by, created_at, updated_at, archived_at | 需求稳定身份；状态与基线/方案指针由事务维护；`code` 如 `REQ-0247` |
| `requirement_baselines` | id, tenant_id, requirement_id, version_no, profile_json, weight_json, change_reason, schema_version, confirmed_by, confirmed_at, is_current, created_at | `unique(requirement_id, version_no)`；G0 后不可变；`profile_json` 校验 schema_version |
| `schemes` | id, tenant_id, requirement_id, baseline_id, parent_scheme_id, version_no, status(draft/awaiting_g1/awaiting_g2/sealed/rejected/superseded), route_code, confidence, summary, report_uri, report_hash, report_generated_at, report_template_version, report_access_key, sealed_at, created_by, created_at, updated_at | `unique(requirement_id, version_no)`；封存后写保护；重算新建版本；旧版保留 |
| `scheme_candidates` | id, tenant_id, scheme_id, rank_no, route_code, product_id, formula_version_id, process_window_id, title, summary, match_score, confidence, confidence_reasons_json, key_gaps_json, changes_json, mechanism_json, validation_plan_json, reasoning_summary, cost_min, cost_max, cost_mid, cost_currency, cost_basis_json, is_demo, created_at | `unique(scheme_id, rank_no)`；`(scheme_id)` ≤5；R2 必须带可追溯依据/缺口；`process_window_id` = 工艺窗口组 id |
| `evidence_refs` | id, tenant_id, scheme_id, candidate_id, knowledge_asset_id, asset_version, locator, claim, evidence_level, confidence, quote, quote_hash, url, captured_at, created_at | 同时关联方案/候选与知识资产版本；引用冻结到版本；`quote` 为本地快照兜底 |
| `formula_versions` | id, tenant_id, product_id, formula_code, version_no, name, purpose, base_polymer_code, base_polymer_id, source, status(draft/review/approved/published/superseded/archived), total_pct, valid_from, valid_to, confidentiality, is_demo, created_by, approved_by, approved_at, created_at | `unique(formula_code, version_no)`；`base_polymer_id` = 该产品 id（R2 锁定）；`total_pct` 服务端计算 |
| `formula_components` | id, formula_version_id, component_code, component_name, role, mass_pct numeric(6,3), min_pct, max_pct, tolerance_pct, add_stage, supplier_code, unit_cost_per_kg numeric(12,2), price_currency, price_valid_until, source, evidence_asset_id, notes | `unique(formula_version_id, component_code)`；0≤mass_pct≤100；角色含 base_polymer/glass_fiber/flame_retardant/compatibilizer/antioxidant/toughener/lubricant/hydrolysis_stabilizer/colorant/filler/other |
| `products` | id, tenant_id, grade_code, name, supplier, polymer_code, material_category, base_polymer_id, reinforcement, color, color_hex, shape_tags_json, features_json, application_tags_json, process_methods_json, compliance_json, supplier_status, commercial_status, availability_status, cost_min, cost_max, cost_currency, cost_basis, status(draft/pending_review/published/expired/archived), version_no, valid_from, valid_to, source_asset_id, is_demo, created_by, updated_by, created_at, updated_at | 身份组合 `supplier+grade_code+color`；仅 `published` 且未过期进入 R1/R2 默认召回；`base_polymer_id` 指向基体产品（本产品自身或基体牌号） |
| `property_values` | id, tenant_id, product_id, property_code, property_name, value_num numeric(14,4), value_text, unit, test_standard, condition_json, specimen, orientation, value_type(typical/guaranteed/measured), source_asset_id, revision, status(draft/pending_review/published/superseded/expired), valid_until, is_demo, created_at, updated_at | 五元组：属性名+条件+方法+数值/等级+单位；条件缺失/矛盾不得进入发布；同条件多行允许；冲突保留来源 |
| `process_windows` | id, tenant_id, window_group_id, product_id, formula_version_id, basis_formula_ref, stage, param_code, param_name, min_val numeric(14,4), typ_val, max_val, unit, condition_json, applicability_json, risk_notes, source_asset_id, status(draft/pending_review/published/superseded/expired), version_no, is_demo, created_by, created_at, updated_at | `min ≤ typ ≤ max`；单位必填；同一 `window_group_id` 为一套窗口；候选 `process_window_id` 引用组 id |
| `knowledge_assets` | id, tenant_id, asset_key, asset_type(product_document/tds/sds/formula_doc/process_sop/patent/standard/literature/regulation/report/other), title, version_no, source_type, source_uri, original_filename, object_uri, mime, size, content_hash, weknora_doc_id, weknora_kb_id, sync_status(not_configured/local_only/pending/syncing/indexed/failed), indexed_at, status, classification(public/internal/confidential/restricted), acl_json, license, product_id, tags_json, metadata_json, uploaded_by, reviewed_by, reviewed_at, review_comment, valid_from, valid_to, supersedes_id, superseded_by_id, retrieved_at, legal_status_observed_at, is_demo, created_at, updated_at | `unique(asset_key, version_no)`；状态机见 §3.2；默认召回仅 `published` 且有效；内容哈希变化产生新版本；WeKnora 映射只存 ID/状态，不跨服务外键 |

### 3.2 状态机（服务端强制）

**需求**：`received → clarifying → baseline_confirmed → matching → {recommending | optimizing | researching} → verifying → awaiting_confirm → delivered`；旁路 `needs_evidence`、`feedback_triage`、`failed`、`cancelled`、`archived`。G0 生成基线后进入 `baseline_confirmed`/`matching`；G1 拒绝回到 `matching`/`optimizing`；G2 拒绝回到 `optimizing`/`matching`；反馈按分诊结果路由。非法迁移返回 `409 INVALID_STATE_TRANSITION`。

**方案**：`draft → awaiting_g1 → awaiting_g2 → sealed`；拒绝 `rejected`（保留只读）；新版本产生时旧封存方案保持 `sealed` 并可被 `superseded_by_id` 标注（列表显示已被替代）；`sealed` 后不可改候选/证据/报告正文。

**知识资产**：`received → parsing → extracted → pending_review → approved → published → superseded/expired/archived/retrieval_blocked`；`rejected` 可重提为新版本。发布新版本时同一 `asset_key` 旧 `published` → `superseded`；`retire` → `retired` 或 `expired`（两者均退出默认召回）。高敏/机密资产（`classification in [confidential, restricted]` 或 `asset_type in [formula_doc]`）要求审核人 ≠ 上传人。

**导入任务**：`precheck → queued → running ↔ paused → {succeeded | partial | failed | cancelled}`；失败可 `retry`（新建 run/重置状态）；`processed_rows`/`progress` 单调更新；暂停/取消仅在行边界生效。

### 3.3 支撑表

- `attachments`：id, tenant_id, entity_type, entity_id, kind, original_name, mime, size, sha256, object_uri, image_quality_json, extracted_text, parse_status, ocr_text, uploaded_by, created_at。
- `image_match_runs`：id, tenant_id, requirement_id, attachment_id, quality_json, normalized_uri, params_version, engine, candidates_json, created_at。
- `assistant_drafts`：id, tenant_id, kind(customer), payload_json, source_text, attachment_ids_json, status(pending/confirmed/discarded), created_by, confirmed_customer_id, created_at。
- `import_jobs` / `import_rows`：见 §7。
- `messages`：id, tenant_id, requirement_id, run_id, role(user/assistant/system), content_json, created_at。
- `agent_runs` / `tool_runs`：运行账本；`agent_runs(run_type, status, input_summary, output_summary, agent_versions_json, skill_versions_json, model_info, trace_id, started_at, finished_at, error)`；`tool_runs(run_id, tool_name, arguments_summary, result_summary, status, duration_ms, error, created_at)`。不存私有思维链、密钥、完整保密配方。
- `scheduled_jobs` / `task_runs`：`scheduled_jobs(code, name, cron, timezone, enabled, last_run_at, last_status, last_summary, next_run_at, retry_limit, timeout_seconds, owner_id)`；`task_runs(job_code, trigger, status, started_at, finished_at, duration_ms, summary, detail_json, attempt, dead_letter, trace_id)`。`task_runs` append-only；首页聚合最新。
- `notifications`：id, tenant_id, user_id, title, body, link, read_at, created_at。正文最小化，不含保密配方/密钥。
- `users`：id, tenant_id, name, email, role, title, active, created_at。角色常量 §8。
- `approvals`：id, tenant_id, target_type(baseline/scheme/knowledge_asset/config/customer_transfer), target_id, target_version, gate(G0/G1/G2/PUBLISH/ROLLBACK/TRANSFER), decision(approved/rejected/pending), actor_id, actor_role, comment, created_at。审批记录不可改。
- `memory_entries`：id, tenant_id, scope(user/project/requirement/tenant), scope_id, user_id, key, summary, source_ref, permission, status(candidate/confirmed/rejected), confirmed_by, confirmed_at, expires_at, superseded_by, created_at。仅存已确认偏好/结论摘要/引用，不存完整配方/密钥/原始报告；用户可查看/更正/删除。
- `connector_configs`：id, tenant_id, kind(weknora/model_gateway/external_search), name, base_url, config_json, secret_ciphertext, secret_masked, enabled, last_test_status, last_test_message, last_tested_at, version_no, updated_by, updated_at。密钥列仅服务端解密，接口只返回掩码。
- `system_settings`：id, tenant_id, group_name, settings_json, version_no, updated_by, updated_at。保存基础/组织、模型与工具、通知、审批、审计保留等非密钥配置。
- `audit_events`：id, tenant_id, actor_id, actor_role, action, object_type, object_id, object_version, result, summary, detail_json, trace_id, created_at。append-only，无更新/删除 API；敏感值脱敏。
- `cost_estimates`：id, candidate_id, cost_min, cost_max, cost_mid, currency, tax_included, assumptions_json, breakdown_json, price_sources_json, valid_until, created_at。
- `report_artifacts`：id, scheme_id, scheme_version, template_version, content_hash, object_uri, kind(draft/sealed/annotated), created_at。
- `feedback`：id, tenant_id, requirement_id, scheme_id, actor_id, rating, comment, trial_result, category, classification, route_to, impact_json, new_scheme_id, new_baseline_id, created_at。
- `annotations`：id, scheme_id, author_id, anchor, comment, created_at；仅派生视图/批注 HTML，不改封存正文。
- `knowledge_chunks`：id, asset_id, chunk_no, locator, text, content_hash；本地检索与证据快照使用。
- `knowledge_eval_cases` / `knowledge_eval_runs`：问题、期望资产/定位、标签；运行结果（Recall@5、引用定位正确率、P95 延迟、明细）。
- `idempotency_keys`：key, tenant_id, actor_id, method, path, request_hash, status_code, response_json, created_at；唯一键 `(tenant, key, method, path)`。

## 4. 需求画像 schema（`profile_json`）

```json
{
  "schema_version": "1.0",
  "source": "guided",
  "scenario": "洗衣机门锁支架；85℃ 湿热、洗涤剂环境；注塑批量",
  "application_tags": ["洗衣机", "家电", "结构件"],
  "part_weight_g": 46.0,
  "annual_volume": 500000,
  "identity": {
    "material_name": "PA66-GF30", "supplier": "未指定",
    "category": "工程塑料/聚酰胺", "state": "颗粒", "appearance": "浅灰",
    "process": "注塑", "applications": "结构件",
    "compliance": ["RoHS", "REACH"]
  },
  "constraints": [
    {
      "id": "C-heat", "dimension": "耐热与湿热老化",
      "property_code": "heat_aging_retention", "operator": ">=",
      "value": 80, "unit": "%", "priority": "hard", "is_gate": false,
      "test_standard": "IEC 60216 / 供应商 TDS（85℃/85%RH，1000h）",
      "condition": {"temperature_c": 85, "humidity_pct": 85, "duration_h": 1000, "medium": "湿热"},
      "description": "85℃ 湿热老化 1000h 后关键力学性能保持率 ≥ 80%",
      "status": "confirmed", "evidence": null
    },
    {
      "id": "C-ul94", "dimension": "阻燃",
      "property_code": "ul94", "operator": "eq",
      "value": "V-0", "unit": "等级", "priority": "hard", "is_gate": false,
      "test_standard": "UL 94", "condition": {"thickness_mm": 1.5, "color": "浅灰"},
      "description": "1.5 mm 厚度下 UL 94 V-0", "status": "confirmed"
    },
    {
      "id": "C-compliance", "dimension": "法规", "property_code": "compliance",
      "operator": "contains_all", "value": ["RoHS", "REACH"], "unit": "标准",
      "priority": "hard", "is_gate": true, "condition": {}, "status": "confirmed"
    },
    {
      "id": "C-cost", "dimension": "成本", "property_code": "cost",
      "operator": "<=", "value": 18, "unit": "CNY/piece", "priority": "target",
      "is_gate": false, "condition": {"tax_included": true, "include_mold_amortization": false},
      "description": "单件成本 ≤ ¥18（含税，不含模具摊销）", "status": "confirmed"
    }
  ],
  "unknowns": [],
  "assumptions": [],
  "conflicts": [],
  "gap_questions": [],
  "external_exploration_authorized": false
}
```

- `priority`：`hard`（必须满足；R1 逐条核对）、`target`（优化目标）、`preference`（取舍偏好）。`is_gate=true` 表示合规/工艺/安全等 R2 前置门槛；gate 不满足不得进入 R2。
- `status`：`confirmed` / `assumed` / `unknown`；`assumed` 不计作满足，必须带验证方法；`unknown` 阻止 G0（除非用户显式接受为待验证假设）。
- 条件与单位规范：属性名使用受控字典；数值统一换算到基准单位（见 §5.1）；条件 JSON 必须含条件名/值/单位/标准；颜色、UL94 等级、合规清单等以受控文本/枚举保存。

### 4.1 引导式澄清规则

1. 识别材料身份九字段（牌号/通用名、厂商、类别、状态、外观、主要特性、典型应用、工艺、合规）与性能五元组；缺失进入 `gap_questions`。
2. 缺口分阻断级（身份关键字段、关键硬约束、条件/单位/方法缺失）、可后置（偏好/成本口径）、不适用（按品类/场景说明理由）；每轮最多返回 3 个高影响问题，按阻断级优先。
3. 口语到约束的受控解析：如“85℃ 湿热 1000h” → `heat_aging_retention` + 条件；仅出现“耐热/防火”而没有条件/等级/厚度时只生成缺口问题，不写默认阈值；用户回答“不知道/请推荐”转 `assumed` 并标记待验证。
4. 已确认字段不重复追问；用户修正与已有基线冲突时提示差异、影响字段、需要重新确认；变更后确认产生新基线版本。
5. 图片只作为形态/外观线索：QC 检查模糊、过曝/欠曝、遮挡；生成只读归一化派生件；候选只进入待确认，不写入材料身份/牌号。
6. 从已确认事件生成 `memory_entries` 候选（偏好/工况摘要/结论引用），显示“将记住…”；确认后才生效，支持删除/替换。

## 5. 匹配、优化与成本引擎

### 5.1 物性字典（节选，代码中以 `property_schema.py` 固化）

| property_code | 中文名 | 单位 | 比较 | 条件键 |
|---|---|---|---|---|
| density | 密度 | g/cm³ | ≥/≤ | temperature_c |
| mfi | 熔体流动速率 | g/10min | 数值 | temperature_c, load_kg |
| tensile_strength | 拉伸强度 | MPa | ≥ | temperature_c, humidity_pct, specimen, orientation |
| tensile_modulus | 拉伸模量 | MPa | ≥ | 同上 |
| flexural_modulus | 弯曲模量 | MPa | ≥ | 同上 |
| notched_izod | 缺口冲击强度 | kJ/m² | ≥ | temperature_c, specimen, notch |
| elongation_at_break | 断裂标称应变 | % | ≥ | temperature_c, specimen |
| hdt | 热变形温度 | °C | ≥ | load_mpa, method |
| heat_aging_retention | 热老化后性能保持率 | % | ≥ | temperature_c, humidity_pct, duration_h, medium, property_measured |
| ul94 | UL 94 阻燃等级 | 等级 | eq/≥ | thickness_mm, color |
| water_absorption | 吸水率 | % | ≤ | duration_h, temperature_c |
| chemical_resistance | 耐化学介质 | 等级/文本 | eq/contains | medium, concentration_pct, temperature_c, duration_h |
| cost | 单件成本 | CNY/piece | ≤ | tax_included, include_mold_amortization, region |
| compliance | 合规清单 | 标准清单 | contains_all | market |
| process | 适用工艺 | 文本/枚举 | contains | — |
| color | 颜色/外观 | 文本 | eq/近似 | light_source, delta_e |

- 单位换算：长度 mm/cm/m、温度 °C/K、时间 h/min、质量分数 %/wt.%、压力 MPa/kPa 等同量纲换算；不同量纲/等级不可换算；换算记录来源与舍入规则。温度、频率、厚度、湿度等条件独立保存；不同条件/方法/试样/厚度不得直接比较。
- 数值精度：物性 `numeric(14,4)`；质量分数 `numeric(6,3)`；金额 `numeric(12,2)`；UI 展示按属性约定舍入，保留单位且不换行。
- `value_type`：`typical`/`guaranteed`/`measured`；比较时优先同类型，typical 与 guaranteed 不可静默等同比大小；冲突展示来源并列。

### 5.2 约束评估结果

对每个产品的每条约束输出：

- `met`：同条件/方法/单位后满足；`hard` 满足才可 R1。
- `not_met`：可比且不满足。
- `not_comparable`：条件/方法/厚度/单位/VALUE TYPE 不一致，附原因；不计为满足。
- `unknown`：缺少物性记录/值或数据未发布；不计为满足。
- `not_applicable`：非 gate 且不影响可行性（例如无该属性需求）。
- `gate`：合规/工艺/安全等门槛；`not_met/unknown/not_comparable` 均使 R2 不可用。

`coverage_matrix` 会返回每条约束对每个候选的 `{status, product_value, condition_diff, gap}`，供 UI 与报告展示。

### 5.3 路由

1. **产品池**：`status=published`、未过期（`valid_to is null or valid_to >= today`）、`is_demo` 与租户/ACL 可见、`application_tags` 与 profile 交集（若 profile 指定）；未指定时取全部已发布。
2. **R1**：遍历产品，若所有 `priority=hard`（含 gate）约束均为 `met` → R1 候选；最多 5 个，按加权覆盖分排序；若 ≥2 返回全部 R1；若仅 1 个，返回该 1 个并在 `summary` 说明“仅 1 款完全满足”，不凑数；不再生成新配方。
3. **R2**：无 R1 时，筛选所有 gate 约束为 `met`（或该产品有合规/工艺证据能证明满足）且至少一项性能约束为 `met`/`not_met`/`not_comparable` 的产品。每个基体产品生成一个候选；若存在多个可优化缺口，合并适用 Playbook；未能覆盖的缺口保留。若某候选没有任何 Playbook 可应用且未满足任何性能项 → 不作为 R2 候选。
4. **R3**：无 R1 且无 R2 候选时：若 `authorize_external` 或基线 `external_exploration_authorized=true`，检索已发布知识资产（优先 `patent`/`literature`/`standard`/`process_sop`）及可选外部搜索适配器，生成探索性候选或 No-go；若未授权，返回 `authorization_required=true`，不生成候选、不静默外检。
5. **路由回退**：R2 证据审查失败或质量衡算失败 → 剔除该候选；若全部失败则回落 R3（需授权）或 `needs_evidence`。用户要求换基体/重新选材 → 记为新的需求变更，回到 G0/重新匹配，而不是 R2。

### 5.4 Playbook 与同基体优化

Playbook 为版本化演示领域知识（`matching/playbooks.py` 或数据文件），结构：

```json
{
  "id": "pb-pa66-heat-aging",
  "version": "1.0",
  "polymer_code": "PA66",
  "property_codes": ["heat_aging_retention"],
  "title": "PA66-GF30 热稳定体系优化",
  "mechanism_hypothesis": "长期湿热老化下，抗氧剂/热稳定体系不足导致力学保持率下降；需抑制热氧降解并保持玻纤/阻燃体系相容。",
  "changes": [
    {"component_code": "AO-1", "property_code": "heat_aging_retention", "delta_pct": 0.5, "direction": "increase", "rationale": "补充受阻酚/亚磷酸酯抗氧体系", "evidence_asset_key": "heat-stabilizer-tech-note"}
  ],
  "expected_effects": [{"property_code": "heat_aging_retention", "delta_numeric": 12, "unit": "%"}],
  "side_effects": ["可能影响颜色/气味与迁移，需验证"],
  "validation_plan": ["85℃/85%RH 1000h 老化后拉伸/冲击保持率", "色差与迁移测试"],
  "evidence_asset_keys": ["heat-stabilizer-tech-note", "pa66-gf30-tds"],
  "confidence": "medium"
}
```

- 生成时只允许修改 Playbook 白名单内的组分（基体/助剂/填料比例、同功能助剂替换或新增）及工艺窗口；不得更换 `polymer_code`/`base_polymer_id`/`product_id`。
- 应用变更后自动平衡基体树脂组分使质量分数合计 =100.000%（容差 ±0.1）；若新增组分不存在于基础配方，则以 `mass_pct=0` 加入再应用；若超出 Playbook 的 `max_pct` 或物料白名单则拒绝该变更并记缺口。
- 每个 R2 候选保存：`changes_json`（from/to/unit/rationale/evidence_refs）、`mechanism_json`、`unchanged_constraints`、`expected_effects`、`risks`、`validation_plan`、`reasoning_summary`。
- 候选生成新的 `formula_versions`（status `draft`/`review`，`formula_code` 加 `-R2` 后缀或沿用并递增版本；同 `product_id` 与 `base_polymer_id`），并保存新的 `formula_components`。不覆盖已发布配方。
- 工艺窗口：从该产品当前已发布窗口组克隆到新 `window_group_id`，应用 Playbook 的 `process_changes`（如干燥时间/温度上调、料筒温度收紧）；每组参数必须 `min ≤ typ ≤ max` 且带单位；若无可用窗口则标记缺口，不编造。
- 成本：读取候选配方组分单价（`unit_cost_per_kg` + `price_valid_until`），计算 `material_cost = Σ(mass_pct/100 × price_per_kg) × part_weight_g/1000`；加工费、损耗、税率来自 `system_settings`/`cost_basis`；`cost_min/mid/max` = 基于价格有效期、损耗/良率上下浮动的区间（默认 ±10% 材料、加工费固定）；缺价格/过期 → 采用更宽假设并在 `cost_basis_json.assumptions` 标注，不冒充报价。演示单价为虚构演示值。
- 评分：`match_score = round(100 × Σ(weight_i × coverage_i) / Σweight_i)`；`coverage` 取 `met=1.0`、`not_met=0.15`、`not_comparable=0.35`、`unknown=0.25`、`assumed=0.5`；`weight` 默认 hard 3、target 2、preference 1，若 profile 指定权重则使用。R2 使用“预期变更后”覆盖：Playbook 预期满足 → `met`，仍不满足 → 保留缺口。`hard` 未满足在 R1 直接淘汰；R2 中作为缺口展示，不改写为满足。
- 可信度：`high`（硬约束全覆盖且关键证据齐全、数据完整）/`medium`（1–2 个缺口或 R2 预期改善待验证）/`low`（≥3 个关键缺口或仅探索性）；附 `confidence_reasons` 与 `gap_count`。不称为成功率。

### 5.5 R3 探索

- 查询由基线约束、应用标签、基体/性能差距构造；优先检索内部已发布 `patent`/`literature`/`standard`/`process_sop`；可选外部搜索适配器仅返回题录/片段/URL，并标记外部证据等级与限制。
- 每个探索候选引用 1–3 条证据，展示来源、版本、定位、适用条件、证据等级、缺口；不输出精确配方/比例/工艺数值，除非有直接引用且注明“文献条件，需适配验证”。
- 无证据或检索不可用 → 返回 No-go/`needs_evidence` 与可操作下一步（补充授权、补充资料、咨询专家），不能捏造。

## 6. 接口规范

### 6.1 通用约定

- 所有业务接口前缀 `/api/v1`；健康检查 `/healthz`、`/readyz`（也可经 Host 以 `/xiaosu/health`、`/xiaosu/ready` 访问）。
- 请求/响应 `application/json; charset=utf-8`；文件上传 `multipart/form-data`；下载 `text/csv`/`application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`/`text/html`。
- 认证：演示模式读 `X-Xiaosu-User`（用户 id）；生产由受信任网关注入身份（见 §8）。Host 代理会透传该头。所有写操作记录 `actor`、`trace_id`、`object`、`version`、`result`。
- 追踪：入口生成/透传 `X-Trace-Id`，响应头返回；错误响应体含 `trace_id`；后续接入 OpenTelemetry。
- 错误（RFC 9457 扩展）：

```json
{
  "type": "https://xiaosu.local/problems/validation",
  "title": "请求校验失败",
  "status": 422,
  "code": "VALIDATION_ERROR",
  "message": "字段校验失败",
  "detail": "unit 不在允许的单位字典中",
  "retryable": false,
  "trace_id": "1f0d...",
  "errors": [{"field": "constraints[0].unit", "reason": "unsupported_unit"}]
}
```

常见错误码：`VALIDATION_ERROR`(422)、`UNAUTHORIZED`(401)、`FORBIDDEN`(403)、`NOT_FOUND`(404)、`CONFLICT`(409)、`DUPLICATE_USCC`(409)、`VERSION_CONFLICT`(409)、`INVALID_STATE_TRANSITION`(409)、`G0_REQUIRED`(409)、`G1_REQUIRED`/`G2_REQUIRED`(409)、`EVIDENCE_INSUFFICIENT`(409/422)、`MASS_BALANCE_FAILED`(422)、`BASE_POLYMER_LOCK_VIOLATION`(422)、`IMPORT_LIMIT_EXCEEDED`(422)、`SERVICE_UNAVAILABLE`(503)、`RATE_LIMITED`(429)。

- 幂等：关键写接口（创建客户/需求/方案/基线/G2/反馈、导入提交、知识上传/发布）支持 `Idempotency-Key`；相同 key+方法+路径+请求体哈希返回首次响应；不同请求体复用 key 返回 `409 IDEMPOTENCY_KEY_REUSED`。无 key 时不保证跨重试去重，但数据库唯一约束仍防重号。
- 版本并发：客户/需求/配置/用户等更新支持 `expected_version`；方案/基线通过版本号与状态机保护；冲突返回 `409 VERSION_CONFLICT` 并附当前版本。
- 分页：`page`（默认 1）、`page_size`（默认 20，最大 100）；响应 `{items,total,page,page_size}`。
- 异步：`POST` 返回 `{job_id|task_id, status}`；查询 `GET /imports/{id}` 或 `/tasks`；SSE/WebSocket 作为可扩展订阅方式（首版轮询即可）。
- 限流：按租户/用户/工具（生产接入）；本地演示不强制。

### 6.2 关键接口清单

#### 会话、治理与首页

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| GET | `/api/v1/me` | 登录 | 当前用户、角色、权限、租户、演示模式、六模块可见性 |
| GET | `/api/v1/demo/users` | 仅演示模式 | 可切换的演示用户（id/name/role/title） |
| GET | `/api/v1/dashboard` | 登录 | KPI、最近 5 条需求进展、最新任务日志、口径与生成时间 |
| POST | `/api/v1/assistant/query` | `assistant.query` | 只读数据助手：问题→白名单查询→口径/表格/链接 |
| GET/PUT | `/api/v1/config` | admin | 读取（密钥掩码）/保存分组配置；带 `expected_version` |
| POST | `/api/v1/config/connectors/test` | admin | 测试 WeKnora/模型网关/外部搜索；返回状态/原因，不返回密钥 |
| GET/POST/PATCH | `/api/v1/schedules` | admin | 定时任务列表/新建/编辑；cron 预览下次运行 |
| POST | `/api/v1/schedules/{id}/run` | admin | 手工触发，生成独立 task_run |
| GET | `/api/v1/tasks` / `/api/v1/tasks/{id}` | admin/授权 | 任务日志/详情；`/tasks/{id}/retry` 重试失败任务 |
| GET/POST/PATCH | `/api/v1/users` | admin | 用户邀请/启停/角色；不能移除最后一个管理员 |
| GET | `/api/v1/notifications` | 登录 | 当前用户通知；`POST /{id}/read` 标记已读 |
| GET | `/api/v1/audit` | admin/quality | 审计查询/导出；导出也写审计 |
| GET/POST/DELETE | `/api/v1/memories` | 登录 | 查看/确认/更正/删除记忆；作用域校验 |

#### 客户

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/v1/customers` | 搜索名称/USCC/联系人/脱敏电话；筛选状态/行业/地区/负责人/最近跟进；分页排序；数据范围过滤 |
| POST | `/api/v1/customers` | 创建客户 + 至少一位联系人；`Idempotency-Key`；USCC 格式/校验位与同租户重复校验；支持 `draft_id` 确认 |
| GET | `/api/v1/customers/{id}` | 360°详情：联系人、跟进、历史需求/方案（按权限）、字段脱敏 |
| PATCH | `/api/v1/customers/{id}` | 更新基本信息；`expected_version`；审计 |
| POST | `/api/v1/customers/{id}/archive` | 二次确认/原因；软归档；存在历史方案仍保留；恢复可选 |
| POST | `/api/v1/customers/{id}/merge` | `{target_customer_id, reason}`；主管/管理员；迁移联系人/跟进/需求并保留来源记录；写审计 |
| POST | `/api/v1/customers/{id}/transfer` | `{owner_id, region, reason}`；管理员直接生效，非管理员生成待审批；写审计 |
| POST/PATCH | `/api/v1/customers/{id}/contacts`、`/api/v1/contacts/{id}` | 新增/编辑联系人；主联系人唯一；至少保留一位有效联系人 |
| POST/PATCH | `/api/v1/customers/{id}/follow-ups`、`/api/v1/follow-ups/{id}` | 跟进记录/草稿；时间线 |
| POST | `/api/v1/assistant/customer-drafts` | multipart：text + 可选截图；生成字段草稿（来源/置信度/冲突/缺失），不写客户表 |
| GET | `/api/v1/customers/{id}/requirements` | 客户历史需求与方案摘要 |

#### 需求与方案

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/v1/requirements` | 筛选 customer_id/q/date_from/date_to/status/route/owner；分页；最近更新倒序 |
| POST | `/api/v1/requirements` | 创建需求草稿；`Idempotency-Key`；状态 `received` |
| GET | `/api/v1/requirements/{id}` | 详情：画像草稿、附件、消息、基线、方案版本、当前方案、审批/记忆摘要 |
| POST | `/api/v1/requirements/{id}/attachments` | multipart 图片/PDF/DOCX/XLSX/CSV；保存原件哈希、解析文本、图像 QC；返回状态/缩略图信息 |
| POST | `/api/v1/requirements/{id}/analyze` | 运行需求澄清：生成/更新画像、缺口问题、图片候选；状态 `clarifying` |
| POST | `/api/v1/requirements/{id}/dialogues` | 保存用户答复，更新画像/缺口；返回下轮问题；`Idempotency-Key` 可选 |
| POST | `/api/v1/requirements/{id}/field-validate` | 校验收到的物性字段（单位/条件/方法/值域）；不写基线 |
| POST/GET | `/api/v1/requirements/{id}/baselines` | G0 确认（`confirmed=true` + 可选 profile）生成不可变基线；校验阻断缺口；写审批/审计/记忆候选 |
| POST | `/api/v1/requirements/{id}/matches` | 需 G0；只运行路由与覆盖矩阵预览，不落方案版本 |
| POST | `/api/v1/requirements/{id}/schemes` | 需 G0；`{authorize_external?: bool, preferred_product_id?: string}`；生成方案版本/候选/证据/草案报告；R3 未授权返回 `authorization_required` |
| GET | `/api/v1/requirements/{id}/versions` | 基线与方案版本时间线、父版本关系、差异摘要 |
| POST | `/api/v1/products/image-search` | multipart 图片；QC + 归一化 + Top-K 产品候选与差异；写 `image_match_runs`；不自动绑定产品 |

#### 方案、报告与反馈

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/v1/schemes/{id}` | 方案详情：候选（含配方/工艺/成本/证据/缺口/验证）、基线、审批、版本、报告信息、允许操作 |
| POST | `/api/v1/schemes/{id}/g1` | `{decision: approved|rejected, comment, selected_candidates?}`；engineer/process/admin；状态 `awaiting_g2` 或 `rejected`；审计 |
| POST | `/api/v1/schemes/{id}/g2` | `{decision, comment}`；process/quality/admin；批准后封存并生成封存版报告；拒绝回退；审计 |
| POST | `/api/v1/schemes/{id}/seal` | 仅当 G1/G2 均批准时封存（G2 内部复用）；否则 409 |
| POST | `/api/v1/schemes/{id}/feedback` | `{rating?, comment, category?, trial_result?}`；分诊并创建新版本/回退/新基线；`Idempotency-Key` |
| POST | `/api/v1/schemes/{id}/annotations` | 新增批注（作者、锚点、内容）；不影响封存正文；返回批注 ID |
| GET | `/api/v1/reports/{scheme_id}/{version_no}/{access_key}/html` | 报告 HTML；`?download=1` 下载；`?annotated=1` 派生批注版；未授权/过期 403/404 |
| GET | `/api/v1/reports/{scheme_id}/{version_no}/{access_key}/evidence/{ref_id}` | 受控证据页：资产版本、定位、原文快照、来源/许可/抓取时间；不可达时展示本地快照并说明 |
| GET | `/api/v1/reports/{scheme_id}/{version_no}/{access_key}/annotated` | 带批注的派生 HTML（若实现；不覆盖原报告） |

#### 知识、主数据与导入

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/v1/knowledge/overview` | 已发布/待审/失败/到期计数、WeKnora 连接状态、评测摘要、降级原因 |
| GET | `/api/v1/knowledge/assets` | 文档库/审核队列/过期筛选；类型/状态/关键词/密级；分页 |
| POST | `/api/v1/knowledge/assets` | multipart 上传原件 + 元数据（title/asset_type/classification/license/source/validity/product/tags/supersedes_id）；哈希、解析、切块；状态 `pending_review`/`extracted`；审计 |
| GET | `/api/v1/knowledge/assets/{id}` | 详情：元数据、版本时间线、片段、WeKnora 映射/同步状态、审核记录 |
| POST | `/api/v1/knowledge/assets/{id}/approve\|reject\|publish\|retire\|rollback\|retry-sync` | 角色与状态机校验；高风险审核人≠上传人；发布/退役/回滚写审计并使旧映射失效/重建；WeKnora 不可用则显式降级 |
| GET | `/api/v1/knowledge/search` | 只读检索调试/证据包：query + filters + top_k；返回片段、分数、来源版本/定位、engine/degraded；只命中已发布有效且授权内容 |
| GET/POST | `/api/v1/knowledge/eval`、`/api/v1/knowledge/eval/run` | 评测集、历史结果、运行 Recall@5/引用定位/P95 延迟 |
| GET/POST/PATCH | `/api/v1/products`、`/api/v1/products/{id}` | 产品草稿/发布/停用；版本；筛选 |
| GET/POST/PATCH | `/api/v1/property-values`、`/api/v1/property-values/{id}` | 物性五元组草稿/发布/停用；条件与单位校验；列表按产品/状态/关键词 |
| GET | `/api/v1/datasheets`、`/api/v1/datasheets/{product_id}` | 已发布有效产品的物性表目录与单产品分组只读聚合；不含草稿/待审/已过期/已退役数据；详情不可见返回 404 |
| GET/POST/PATCH | `/api/v1/formulas`、`/api/v1/formulas/{id}` | 配方头+组分；草稿可编辑；`submit-review`/`approve`/`publish`；质量分数合计校验；发布后不可改 |
| GET/POST/PATCH | `/api/v1/process-windows`、`/api/v1/process-windows/{group_id}` | 窗口组（参数列表）；上下界校验；草稿/发布 |
| GET | `/api/v1/patents-standard-literature`（或 `/knowledge/assets?asset_type=...`） | 专利/标准/文献主数据列表/详情 |
| GET | `/api/v1/imports/template/{kind}` | CSV/XLSX 模板下载（产品/物性/配方/工艺/专利/文献） |
| POST | `/api/v1/imports/precheck` | multipart：kind+file；创建 precheck job，返回列、样例行、行数/大小、阈值、建议映射、问题 |
| POST | `/api/v1/imports/{id}/commit` | `{mapping?, dedupe_policy, mode?}`；同步/异步分流；返回 job/receipt |
| GET | `/api/v1/imports`、`/api/v1/imports/{id}` | 任务列表/进度/统计/错误 |
| POST | `/api/v1/imports/{id}/pause\|resume\|cancel\|retry` | 行边界暂停/恢复、取消、失败重试；幂等 |
| GET | `/api/v1/imports/{id}/rows` | 行级结果（created/pending_confirmation/duplicate/compliance_failed/error） |
| GET | `/api/v1/imports/{id}/receipt?type=errors\|duplicates\|success` | 错误/重复/成功行 CSV/XLSX 下载 |

> 完整请求/响应 schema 以运行时 `/openapi.json` 与仓库 `docs/api/openapi.json` 为准；本表为稳定路由契约。

## 7. 主数据校验与导入

### 7.1 物性校验

- 必填：`product_id`、`property_code`、`condition_json`（至少一个条件键/值/单位，或显式标记 `unconditional` 且规则允许）、`test_standard`、`unit`、`value_num` 或 `value_text`；数值属性必须为数值并带单位。
- 单位字典与换算：`%`、`MPa`、`GPa`、`kJ/m²`、`°C`、`g/cm³`、`g/10min`、`mm`、`h` 等；同量纲换算记录 `normalization_log`；未知单位拦截。
- 阻燃：`property_code=ul94` 必须带 `thickness_mm`，等级在 `V-0/V-1/V-2/HB/5VA/5VB` 等受控集合；不得无厚度单值。
- 热老化：必须带温度/湿度/时长/介质/被测性能；不得与未老化值混合。
- 典型值/保证值/实测区分；同键（product+property+condition+method+value/unit/type）同值判重复，同键异值进入 `pending_confirmation` 或人工裁决；不自动用平均/更大值覆盖。
- 数据完整率按核心属性集合计算；缺项需明确“未测/未提供”原因，不以 0 填充。

### 7.2 配方校验

- 组分质量分数 0–100，合计 =100.000 ± `XIAOSU_YIELD_TOLERANCE`（默认 0.1 个百分点）；至少一个 `role=base_polymer` 组分，其 `component_code` 与 `base_polymer_code` 一致；基体组分存在；重复组分拦截。
- `base_polymer_id` 必须是同一产品 id；R2 新版本不得更改；同功能助剂替换需保留旧/新组分与原因（变更记录）。
- 禁用/限用物质清单（演示）：如铅、镉、汞、六价铬、短链氯化石蜡等；命中拦截并记录行/原因。来源可配置，不替代法规判断。
- 已发布配方不可原地修改；修订复制为新版本；`total_pct` 由服务端计算并写入；审批记录保留。

### 7.3 导入规则

- 支持 `.xlsx`（openpyxl）、`.xls`（xlrd）、`.csv`（UTF-8/GBK 自动检测）；模板下载。文件类型/MIME/大小/行数上限校验；超限拒收。
- 同步阈值：≤500 行且 ≤5MB（可由系统配置调整）；超过任一或用户选择异步 → 入 JobRunner 队列。`precheck` 阶段不写主数据。
- 列映射：标准列名 + 常见别名；缺失必填列在 precheck 报错；映射保存在 job；预检样例展示。
- 去重键：
  - 产品：`supplier + grade_code + color`；同键同核心值 → duplicate；同键异值 → pending_confirmation。
  - 物性：`product_code + property_code + test_standard + normalized_condition + value_num/value_text + unit + value_type`；同键同值 → duplicate；同键异值 → pending_confirmation。
  - 配方：`base_polymer_code + formula_code + version_no`（按配方分组行）；合计/基体/禁用校验。
  - 工艺：`product_code/base_formula_ref + stage + param_code + version_no`；min≤typ≤max。
  - 专利/标准/文献：`asset_type + 编号/DOI + version`。
  - 去重策略：`skip`（默认跳过重复）、`overwrite_draft`（仅覆盖草稿，已发布永不覆盖）、`new_version`（创建新版本/待审）、`manual`（冲突待人工确认）。
- 合规校验：合法单位、数值范围、条件/方法完整性、质量分数范围与合计、禁用物质、文件行数/编码；违规行进入 `compliance_failed`，不写主数据；错误行带行号/列/原因。
- 写入：通过行写入草稿/待审记录并关联 `source='import'` + `import_job_id`；不直接发布；需领域审核发布（可在导入完成后通过对应标签页批量/逐条审核）。
- 回执：`import_jobs.stats_json` 保存 `total/success/created/updated/duplicate/compliance_failed/pending_confirmation/errors`；`progress` 0–100；错误/重复行可下载 CSV（及 XLSX 可用）；任务完成/部分成功/失败/取消均写 `task_log`/通知。
- 异步可恢复：按任务 ID 查询；离开页面再回来可恢复；`queued/running` 在启动时可恢复/重试；暂停/取消在行边界生效；失败不覆盖旧有效版本。
- 导入模板列（CSV 表头）：

产品：`supplier,grade_code,name,polymer_code,color,polymer_family,application_tags,process_methods,compliance,cost_min,cost_max`
物性：`product_code,property_code,value_num,value_text,unit,test_standard,condition_json,value_type,specimen,orientation,valid_until`
配方：`formula_code,version_no,base_polymer_code,component_code,component_name,role,mass_pct,unit_cost_per_kg,price_currency,evidence_asset_key`
工艺：`base_formula_ref,stage,param_code,param_name,min_val,typ_val,max_val,unit,condition_json,risk_notes`
专利：`asset_type,title,publication_number,applicant,jurisdiction,legal_status,legal_status_observed_at,source_url,license,valid_from,valid_to`
文献：`asset_type,title,authors,doi,journal,year,source_url,license,valid_from,valid_to`

## 8. RBAC 与数据范围

| 能力/操作 | admin | sales | engineer | process | quality | knowledge_admin | viewer |
|---|---|---|---|---|---|---|---|
| 首页/助手只读 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 客户读/写/归档/合并/转移 | ✓ | ✓（本人/团队） | 读 | 读 | 读 | 读 | 读 |
| 需求创建/修改/附件/澄清 | ✓ | ✓ | ✓ | ✓ | 读 | 读 | 读 |
| G0 基线确认 | ✓ | ✓ | ✓ | ✓ | ✓ | — | — |
| 生成方案/匹配/优化 | ✓ | — | ✓ | ✓ | — | — | — |
| G1 方向确认 | ✓ | — | ✓ | ✓ | — | — | — |
| G2 工程复核/封存 | ✓ | — | — | ✓ | ✓ | — | — |
| 反馈提交 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | — |
| 产品/物性/配方/工艺草稿 | ✓ | — | ✓（材料域） | ✓（工艺域） | 读 | ✓ | 读 |
| 主数据审核/发布 | ✓ | — | ✓（材料） | ✓（工艺） | ✓（质量） | ✓ | — |
| 知识读/上传 | ✓ | 读 | 读 | 读 | 读 | ✓ | 读 |
| 知识审核 | ✓ | — | — | — | ✓ | ✓ | — |
| 知识发布/退役/回滚 | ✓ | — | — | — | — | ✓ | — |
| 配置/连接器/密钥/用户/调度 | ✓ | — | — | — | — | — | — |
| 审计查看/导出 | ✓ | — | — | — | ✓ | — | — |
| 记忆查看/确认/删除 | 本人 | 本人 | 本人 | 本人 | 本人 | 本人 | 本人 |

- 角色代码常量：`admin/sales/engineer/process/quality/knowledge_admin/viewer`。
- 数据范围：租户隔离；客户归属（销售仅本人/团队，管理员跨团队）；需求继承客户归属/项目成员；知识按分类（public/internal/confidential/restricted）+ 角色 ACL；配方比例/成本/客户手机等字段级脱敏（非授权角色返回掩码/省略）。服务端过滤先于检索、统计与联想。
- 权限变更即时生效；不能停用/删除最后一个管理员；不能自行提权；所有拒绝事件写审计。
- 演示模式：`X-Xiaosu-User` 可切换种子用户；生产关闭，由网关/OIDC 注入并映射 `users`；Host 代理不自行信任浏览器角色声明。

## 9. 知识检索、WeKnora 适配与评测

### 9.1 本地检索基线

- 上传时解析文本（PDF/PyMuPDF、DOCX/python-docx、XLSX/openpyxl、TXT/MD/CSV 直接解码；图片依赖可选 OCR），按段落/标题/表格切块，保存 `locator`（如 `p{chunk_no}`/`§heading`/`table-1:row-3`）与 `quote_hash`；`content_hash` 为原件 SHA-256。
- `GET /knowledge/search`：仅对当前用户可见、`published`、有效期内的资产；按受控词/关键词 BM25 风格打分（标题、标签、正文、类型匹配），可选按类型/分类/产品过滤；返回 Top-K + 分数 + 定位 + 片段 + 版本。
- 查询预处理：去停用词、中文分词（轻量 jieba 或二字/三字 n-gram；若安装 jieba 则用 jieba）、词项权重；支持精确短语/编号（如 `PA66-GF30`、`UL 94`）。不因“语义相近”把不满足条件的片段当作数值证据。

### 9.2 WeKnora 适配层（端口）

- 配置：`base_url`、`kb_id`、`api_key`（加密/环境变量）、`top_k`、`timeout_s`、可选 `mcp_endpoint`（只读工具白名单）。所有访问仅由后端适配器发出；不从前端直连；不记录 Key。
- 健康/连接测试：尝试健康/认证与 KB 元数据探测；返回 `{ok, reachable, authenticated, version?, kb_name?, message}`；失败时保留旧配置并告警。
- 文档同步（可选）：`sync_asset` 将已授权文档上传/重建索引，保存 `weknora_doc_id/weknora_kb_id/indexed_at/sync_status`；失败重试/熔断，不把失败写成已索引；旧版映射不覆盖新事实。
- 检索：调用 `/api/v1/…`（路径以部署实例 OpenAPI 探测为准；不在代码中假设未验证路径）；将响应规范化为 `EvidenceChunk`（text、score、asset mapping、locator、url、version）；合并本地/远程结果，去重、过滤、rerank（可选）、截断；返回 `engine: "weknora+local"`。
- 降级：未配置→`local_only` 标明“WeKnora 未配置，使用本地证据”；连接失败/空索引→`degraded` + 原因 + 本地结果；若本地也无证据→明确“未检索到/证据不足”，不编造引用；R1/R2 结构化主流程不因 WeKnora 失败而中断。
- MCP：可选只读检索/文档读取白名单；不暴露写/删除工具；认证仅服务端；不可用时回退 REST/本地。

### 9.3 证据引用与快照

- 每条 `evidence_refs` 保存：`knowledge_asset_id`、`asset_version`、`locator`、`claim`、`evidence_level`（A 已发布标准/TDS、B 同行评审文献/专利实施例、C 内部演示资料/未验证线索等，按配置统一）、`confidence`、`quote`、`quote_hash`、`url`、`captured_at`。
- 证据页 `/reports/.../evidence/{ref_id}`：显示资产标题/版本/类型/许可/来源、定位、原文快照、抓取时间、证据等级、适用性说明；外链不可达时仍展示本地快照并提示“需复核”。`quote` 与 `quote_hash` 在封存时固定；后续资产新版本不改变旧引用。
- 报告中的每条关键主张绑定至少一条 `evidence_refs`；无引用的定量主张在验证阶段被降级/删除/标待证；验证结果记录 `verification_json`（如实现）或报告缺口。

### 9.4 召回评测

- 演示评测集 ≥5 条（真实上线建议 ≥30 条）：覆盖 TDS 数值/条件、工艺窗口、阻燃/合规、专利/文献、无答案拒答；标注期望资产/定位。
- `POST /knowledge/eval/run` 在已发布隔离索引/当前本地索引上运行；计算 `recall_at_5`（期望资产是否在 Top5）、`citation_accuracy`（命中资产且定位一致/可接受）、`p95_latency_ms`、无答案拒答率；保存 `knowledge_eval_runs` + 明细；报告展示指标与运行时间，明确演示集规模。
- 指标不达标或检索不可用时，不阻塞结构化匹配，但作为知识质量/上线门禁记录。

## 10. 报告与导出

- 模板：`services/domain/app/reports/templates/report.html.j2`（Jinja2，autoescape 开启）；同一模板用于草案/封存；CSS 内联；不加载外部脚本/字体/图片；打印样式隐藏导航/按钮，保留引用文本与版本。
- 章节：封面/版本与免责声明 → 结论摘要（推荐与候选速览）→ 需求基线/匹配矩阵 → 推荐理由与逐项证据 → 每候选配方骨架/工艺窗口/制备 → 可信度与风险 → 成本与口径 → 注意事项与科学验证计划 → 参考来源与可点击引用 → 反馈入口/版本历史/批注区。草案水印“草案 · 待评审”，封存版“已封存 · 仅供工程评审，不替代试模/量产验证”。
- 数据：候选、证据、成本、缺口、验证计划均来自服务端对象；模板不扩写未授权内容；所有动态文本自动转义；`href` 仅允许同源相对证据链接或 `https?://` 白名单；禁止 `javascript:`/`data:text/html`。
- 封存：G2 批准事务内更新方案状态、校验 G1/G2、生成封存版报告、写 `report_artifacts`、审计；旧草案可归档；已封存正文不可改；批注/带批注 HTML 为派生。
- 访问：`access_key` 由服务端随机生成并与 scheme/version 绑定；HTML 响应 `Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'self'`（如运行环境允许）；`X-Content-Type-Options: nosniff`；iframe `sandbox="allow-popups allow-popups-to-escape-sandbox"`；打开默认浏览器/新标签使用 `noopener,noreferrer`。
- 本地对象目录：`data/runtime/objects/reports/{scheme_id}/{version_no}/report-{kind}.html`；DB 保存 URI/hash；S3 可替换。
- 批注：`annotations` 存储，不改封存正文；`?annotated=1` 在报告末尾附派生批注区；下载另存派生文件。

## 11. Agent 编排、工具与提示词

- 运行账本：每个动作写 `agent_runs`/`tool_runs`/`messages`（输入摘要、输出摘要、agent/skill/tool 版本、模型信息、trace、耗时、错误）；不写私有思维链、密钥、完整保密配方。
- 四个角色（引导式/LLM 增强共用契约）：
  1. `requirement_clarifier`：输入图片/文本/文件 → `RequirementProfileDraft` + `gap_questions` + `image_candidates`；规则见 §4.1。
  2. `matcher_optimizer`：基线 → 路由与候选草案（含 changes/证据/风险/验证）；规则见 §5。
  3. `evidence_reviewer`：独立核验候选的引用存在性/版本/片段支持、条件/单位/基体/质量分数/硬约束；输出 `pass/needs_evidence/reject`、风险与解释；不新增数值。
  4. `feedback_triager`：分类、目标步骤、影响分析；不直接改基线/方案。
- 状态机与门禁见 §3.2；所有转换由服务端服务方法校验。
- DSH 工具（Host 插件注册，入参 JSON Schema，最小权限）：
  - `xiaosu_dashboard`：只读首页/数据助手查询（`query` 或 `intent`）。
  - `xiaosu_customers`：`action`（list/get/create/add_followup/add_contact）参数校验；写操作与 UI 共用服务层；创建等需用户确认语义（工具不自动确认 G0/G1/G2）。
  - `xiaosu_requirements`：list/get/create/analyze/answer/validate/baseline/matches/schemes/feedback 等受控 action；基线/G0/G1/G2 等授权动作不由 Agent 自行批准（返回需要人类确认的错误或仅允许 UI 调用）。
  - `xiaosu_schemes`：get/feedback/annotations；G0/G1/G2 与封存/审批仅人类 UI（工具不可调用；工具可读状态）。
  - `xiaosu_knowledge`：search/get/overview；发布/退役/回滚仅人类 UI（工具不可调用）。
  - 工具结果只含必要字段与引用；不回传密钥/跨租户/未授权保密切片。
- 提示词/Skill：`services/domain/app/agent/prompts.py` 或 `prompts/`；`skills/` 目录保存版本化方法卡（需求澄清、同基体优化、证据审查、反馈分诊、报告写作）；DSH Host 可用 `ctx.systemPrompt.section()` 注入简短领域边界（若 API 可用），完整方法通过工具返回的说明或技能文档提供。
- 模型降级：未配置 LLM → `guided`；调用失败/超时 → 重试有限次数后回落引导式，并在运行账本/响应标注 `mode`/`degraded`；不得因模型失败伪造证据或数值。
- 同操作双调用：客户/需求/方案的核心读写实现为服务层函数；UI 经 HTTP，Agent 工具经同一服务函数；授权类动作仅 UI；契约测试比较两者结果一致。

## 12. 前端（DSH Client 插件）技术规范

- 包：`@local/xiaosu-workbench`，`dsh.bundle.patch` 指向 `cordis.patch.yml`（插入 host 行），`dsh.client`：`platform: web`、`immediately: true`、`inject: ["@deepseek-ai/dsh-client-ui-slots", "@deepseek-ai/dsh-client-locale"]`。Host 行同时作为 Client 载体。
- 入口：`client/client.js` 为 `window.__ModuleLoader__.load({ id:'@local/xiaosu-workbench', factory(require){ ... return { inject:['slots'], apply(ctx){...} } } })`；`apply` 注册：
  - `main` keyed `xiaosu` → `Workbench`（`label: '小塑 AI'`）。
  - `sidebar.panellist` id `xiaosu` → `Icon`（`order: 30` 左右，`label: '小塑 AI'`）。
  - 只注册这两个 Slot；不替换根/不写 `document.body` 外内容；样式作为 React `<style>` 注入/清理。
- 源码：`client/src/index.jsx`、`App.jsx`、`api.js`、`ui.jsx`、`pages/*.jsx`、`icons.jsx`、`styles.css`；构建由 `scripts/build-client.mjs` 调用 esbuild（CJS、external react、JSX automatic/classic），包装成 loader 格式；`tokens.css` 由 `scripts/build-tokens.mjs` 从令牌 JSON 生成；CI 检查产物与令牌。
- API：`/xiaosu/api/v1`；`api.js` 统一 `fetch`、JSON/FormData、错误解析（Problem Details）、trace、Idempotency-Key、超时；用户切换头 `X-Xiaosu-User`。
- 路由：hash 路由解析/生成；列表筛选同步 URL query；返回时恢复；刷新深链可用。
- 状态：每个页面加载骨架、空态、错误+重试、无权限、演示/过期标识；写操作 loading/禁用防重复；Toast + 错误不自动消失；草稿 localStorage（需求/客户表单/上传提示）与服务端双保险。
- 样式：仅使用令牌生成的 `--xs-*` 变量；字体栈/字号/间距/圆角/阴影按设计规范；不引入旧色值；`prefers-reduced-motion` 降低动效；焦点 2px cobalt、offset 2px；按钮≥40–44px 热区；表格容器横向滚动；窄屏导航横向滚动/更多，不改为左栏；系统配置入口按权限隐藏且不改变顺序。
- 报告：iframe `src` 用服务端 `inline_url`；`title`；加载中/失败状态；另开窗口/下载按钮；报告生成失败重试保留草稿；iframe `sandbox` 最小权限；不向 iframe 注入脚本。
- 组件：`Modal`（`role=dialog aria-modal=true`、焦点陷阱、Esc、返回焦点、未保存确认）、`Drawer`、`Toast`、`Tabs`、`Pill`、`Table`、`KpiCard`、`CandidateCard`、`EvidenceDrawer`、`ImportWizard`、`Stepper`、`Skeleton`、`EmptyState`、`ErrorState`、`Badge`、`Switch` 等；图标内联 SVG + `aria-label`；图片 `alt`（产品或参考图为装饰时 `alt=""` 并提供替代文本）。
- 构建/验证：`npm run build:client` 生成 `plugins/xiaosu-workbench/client/client.js`；`npm run check:client` 校验 loader id、无宿主组件引用、无外部 React 打包、令牌/旧色值检查；安装后在 DSH 页面实际走查。

## 13. 任务、调度与通知

- `scheduled_jobs` 种子：`property-expiry-scan`（每日 09:30 Asia/Shanghai）、`weknora-incremental-sync`（每 30 分钟）、`product-incremental-import`（每日 08:00）、`patent-legal-status-refresh`（每周一 07:30）、`knowledge-review-reminder`（每日 09:00）、`task-retry-cleanup`（每小时）。支持启用/停用、cron/时区校验、下次运行预览、手工运行（独立 run）、重试次数/超时/死信标记。
- 执行器：`JobRunner` 统一调度；默认线程/轻量 scheduler；手工 `POST /schedules/{id}/run` 立即创建 `task_runs` 并执行；到期扫描将过期知识置 `expired` 并通知责任人/受影响需求；WeKnora 同步对已发布文档重试；失败写 `task_runs` 状态/摘要并生成通知/死信标记。
- 任务日志：append-only；首页展示最新若干条（名称/计划/开始结束/耗时/状态/摘要/重试）；只读；管理员可从配置页查看/筛选/重试/取消（stage boundary）。
- 通知：站内 `notifications`；待审/复核/驳回/到期/同步失败/审批待办/导入完成或失败/生成完成/报告封存/客户合并分配；可选邮件/IM 适配（本环境默认仅站内，界面注明）；正文最小化，不含敏感配方/密钥；读取状态；不可用渠道降级并留日志。

## 14. 测试、质量与验收矩阵

| 范围 | 测试 | 通过标准 |
|---|---|---|
| 规则 | pytest 单元：USCC、单位换算、五元组比较、R1/R2/R3、基体锁定、质量分数合计、成本、反馈分诊 | 全绿；关键属性测试（如总量/基体/单位）覆盖 |
| 数据库/版本 | 版本唯一、封存只读、G0 后不可变、旧版报告引用、幂等、并发冲突 | 全绿 |
| API E2E | TestClient：客户→需求→上传/澄清→G0→R2→G1→G2→报告→反馈；R1/R3；导入；知识；RBAC；配置 | 全绿；OpenAPI schema 与路由一致 |
| 报告安全 | HTML 转义、非法 URL、令牌错误/过期、证据不可达、批注不改正文 | 全绿 |
| 导入 | CSV/XLSX 样例（有效 `.xls`/BIFF 未验）、同步/异步、500 行阈值、重复/冲突/合规失败/错误行回执/暂停/取消/重试 | 全绿（`.xls` 路径未验） |
| 前端构建 | esbuild、loader id、无宿主包、令牌唯一来源/无旧色值、manifest/engines/locale/icon | 命令通过 |
| DSH 集成 | 安装 Bundle（applied）、Slot 注册（`main[xiaosu]`/`sidebar.panellist`）、六模块导航与页面（真实 Client 构建产物在本地 harness 走查）、首页快捷入口、G0/G1/G2 与报告/反馈（领域 API 验收） | 真实 DSH 窗口内页面走查因 CUA 授权超时未完成；其余已验并披露边界（见验收 §1/§5） |
| OpenSpec | `openspec validate --all --strict`；变更已归档并同步主规格 | 通过（9/9 规格） |
| 上线待办（PRD 第 8 章） | 演示数据/模板/导入/K01–K08/S01–S08/T01–T07 的已验证/待真实环境验证清单 | 见 `docs/acceptance.md` |

性能/容量目标（首期建议，最终以正式压测/业务书面接受为准）：20 并发下列表/详情 P95≤3s；报告生成 P95≤90s；5,000 行异步导入≤15 分钟；任务队列无无限堆积；超时可见可重试。生产前补充真实 PostgreSQL/Redis/WeKnora/模型网关环境压测与安全扫描。

## 15. 部署与运维规范

- 本地：`python -m app.cli init-db --seed-demo` + `python -m app.cli serve`；`npm run build:client`；`plugin_manager install_bundle` 安装 `plugins/xiaosu-workbench`（或由 DSH Plugins > Add plugin 选择本地目录）。
- Docker Compose（`infra/docker-compose.yml`）：领域服务、Worker（可选）、PostgreSQL 16、Redis 7、MinIO（可选）；WeKnora 为外部实例，不在 Compose 内伪造；本地演示可只用领域服务 + 本地目录。
- 健康：`GET /healthz`（liveness，返回版本/模式）、`GET /readyz`（检查 DB、存储、任务执行器；WeKnora/模型不可用不阻断 ready，但返回降级状态）；Host `/xiaosu/health` 代理。
- 迁移：Alembic 单向迁移；CI 检查迁移链与模型漂移；生产禁止运行时 DDL；升级前备份，保留回退点与上一版插件 Bundle。
- 备份/恢复：数据库（pg_dump/备份）、对象存储、密钥/配置快照；演练 RPO/RTO（建议首期 RPO≤24h、RTO≤4h，最终由组织确认）；过期/删除遵循留存策略。
- 可观测：结构化日志（脱敏）、`X-Trace-Id`、任务/接口错误指标、队列积压、模型/检索耗时；生产接入 OpenTelemetry/Prometheus/Grafana 或企业 APM。
- 安全基线：HTTPS 全链路（内网 mTLS/短期令牌）、依赖/镜像扫描、最小权限、密钥轮换、OWASP ASVS 检查、上传内容扫描/隔离、审计不可变、演示数据与生产隔离。

## 16. 实现状态与边界（交付时更新）

- 本仓库实现目标：以上 P0 行为在本地演示/测试环境中可运行；真实 WeKnora/模型网关/外部检索/OCR 为可选适配，未配置时按规范显式降级，不宣称已验证真实外部连通。
- 具体验证结果、演示步骤、未验证项与已知限制见根 `README.md`、`docs/demo-guide.md`、`docs/acceptance.md`。
- 任何与本规范不一致的实现缺陷都应回到 OpenSpec 变更/任务中记录并修复，而不是在文档中静默放过。
