# Design

## Context

本变更从仅有 README/LICENSE 的空仓库起步，目标是把 PRD v5.0（《小塑 AI Agent 产品需求规格说明书》，2026-12-27）落成一个可运行、可验证、可提交到 GitHub 的 DSH 插件工作台。完整需求见 [proposal.md](proposal.md)；能力行为契约见 `specs/` 下的九个规格。

约束条件：

- 运行环境为 DeepSeek Harness 0.4.0-rc.1（桌面/Web Profile），插件必须运行在 DSH Web GUI 内，遵循 Client Slot 与 Host `webServer`/`tools` 的装配方式，不能另起与 DSH 割裂的门户。
- 组织/部署环境尚未提供真实的 PostgreSQL、Redis、S3、WeKnora API Key 或模型网关密钥。系统必须能以本地演示模式启动并完成端到端验证，同时在配置接入真实基础设施后切换到生产形态。
- PRD 明确区分“模型负责理解、规划、解释”和“确定性服务负责数值、约束、版本、权限与审计”。即使模型不可用，R1/R2/R3 的结构化主流程也不能被阻断；证据不足时必须显式降级为缺口或 No-go，不能编造。
- 本仓库是可公开提交的代码仓库，演示数据必须标识为演示用途，真实配方、密钥、客户隐私不得入库。
- PRD 第 6 章要求浅色纸面、黑白主色、蓝绿语义强调、顶部六模块导航；设计令牌文件 `设计规范/design-tokens.json`（schema 1.2）为机器可读唯一来源。

## Goals / Non-Goals

**Goals:**

- 在一个 DSH 插件内完成“首页 → 客户 → 需求及方案 → 报告 → 反馈”的完整可点击主链路，并以真实服务端状态与版本为准。
- 以可测试的确定性规则实现 G0 基线、R1/R2/R3 路由、同基体锁定、质量分数合计、物性条件可比性、G1/G2 审批、封存与版本不可变。
- 提供可追溯的证据链：候选的每条重要主张都能定位到 `asset_id@version#locator`；报告、HTML 预览、证据抽屉与下载使用同一份服务端产物。
- 在没有真实 PostgreSQL/Redis/WeKnora/模型密钥的本地环境，使用 SQLite、本地对象目录、本地关键词/颜色检索、引导式 Agent 输出完成演示；所有降级状态对用户可见。
- 将架构、技术、接口、数据、设计、测试、部署与验收规范写入仓库，并让 OpenSpec 严格校验通过。

**Non-Goals:**

- 不实现产线 PLC/DCS 控制、CAD 建模、结构强度仿真、自动下单、自动发布外部抓取内容。
- 不承诺模型输出可直接量产；不提供法规认证结论或 FTO 法律意见。
- 首版不引入图数据库、独立训练平台、向量数据库集群；不实现多租户计费与外部专利数据库的商业接入。
- 不在本变更中接入真实 WeKnora 实例密钥或调用真实生产模型；只交付适配层、Mock/契约测试和可配置入口。
- 不实现移动端全量操作；窄屏只做查看与必要确认的降级体验。

## Decisions

### D1. DSH 原生工作台，而非独立站点

**决定**：交付一个 DSH Profile Bundle：Host 插件（注册 `/xiaosu` 同源代理、DSH 工具与提示词段） + Client 插件（注册 `main` 主面板与 `sidebar.panellist` 入口）。工作台在 `main` 内使用 hash 路由承载六模块，报告 HTML 通过同源 `/xiaosu/api/v1/reports/...` 以受控 iframe 打开，也可在新窗口/默认浏览器打开。

**理由**：PRD 4.4 与 7.1 明确要求 DSH 为唯一交互入口与 Agent 运行时；DSH 提供 Agent Loop、会话、模型适配、工具注册与审批钩子，小塑负责业务工作台。复用现有 `main` 面板与 `sidebar.panellist` 模式（已安装的 pmdesk/market/worktree 插件均采用同类扩展点）可避免替换 DSH 应用根，保留宿主导航、主题与插件管理能力。

**备选**：独立 React 门户（部署简单但割裂 DSH 会话/模型/工具，违背 PRD）；替换整个 DSH UI（风险高、破坏宿主能力）。

### D2. 控制面与领域事实面分离

**决定**：

- DSH Host/Client 插件是控制面与界面：Host 只做同源代理、身份/租户头注入、工具注册与少量运行信息；Client 不持有数据库/模型/WeKnora 密钥，只调用 `/xiaosu/api/v1`。
- Python 领域服务（FastAPI 模块化单体）是领域事实面：客户、需求、基线、方案、候选、证据、报告、导入、知识、配置、审计、RBAC 都由它持有；内部按 `customers`、`requirements`、`matching`、`schemes`、`knowledge`、`masterdata`、`imports`、`governance`、`assistant` 包边界组织。
- 依赖方向固定为 `Client → DSH Host → /xiaosu/api/v1 → 领域服务 → 数据层`；Agent 只能通过注册工具调用领域能力，不得直接读主库。

**理由**：PRD 4.1、7.1 的硬边界；Python 侧承载确定性规则、数值、版本、审计和后续可拆分的领域模块，TypeScript 插件保持薄与稳定。单进程模块化单体避免首版多微服务运维成本。

**备选**：全部逻辑塞进 Node Host 插件（部署最少，但违背 PRD 技术栈与 Python 领域服务边界）；直接多微服务（首版过重）。

### D3. 数据层：PostgreSQL 生产 / SQLite 开发，Alembic 管理迁移

**决定**：SQLAlchemy 2.x 声明式模型；金额 `Numeric(12,2)`、物性数值 `Numeric(14,4)`、质量分数 `Numeric(6,3)`、时间 `DateTime(timezone=True)`；所有业务表带 `tenant_id`。本地默认 `sqlite:///data/xiaosu.db`（可改为 PostgreSQL URL），生产走 PostgreSQL 16+；Alembic 提供初始迁移与升级路径；应用启动不自动改生产 schema（`XIAOSU_AUTO_MIGRATE=1` 仅用于本地/测试）。

**理由**：本地必须零依赖运行以完成端到端验收；生产必须满足 PRD 的强一致、行级隔离、JSONB、numeric 与可迁移要求。ORM 兼容两种方言可减少分叉；PostgreSQL 专属的 RLS、JSONB 索引、pgvector 作为部署增强在文档与迁移中保留。

**备选**：只支持 PostgreSQL（本地验收阻塞）；只支持 SQLite（不满足生产要求）。

### D4. 异步任务：可替换 JobRunner，首版进程内线程 + DB 状态

**决定**：导入、过期扫描、WeKnora 同步、索引重建等长任务统一落 `import_jobs`/`task_runs` 表，由 `JobRunner` 接口调度。首版默认使用进程内后台线程（受 `XIAOSU_JOB_CONCURRENCY` 控制），支持排队、运行、暂停、恢复、取消、重试、进度、回执与按任务 ID 恢复查看。`XIAOSU_JOB_BACKEND=inline` 可在测试中同步执行；Celery + Redis 作为生产扩展保留在 `infra/` 与接口契约中，后续可替换 JobRunner 实现而不改业务语义。

**理由**：PRD 要求异步、可离开页面、可回来查看、失败可重试；同时当前环境未提供 Redis/Celery。可替换 JobRunner + 持久任务表已经满足可观察的行为契约，并避免在首版为不可用的 Redis 阻塞 P0 验收。任务状态与幂等键在数据库而非线程内存中，进程重启后可按 queued/running 恢复或标记失败。

**备选**：强依赖 Celery/Redis（当前环境无法验证）；全同步（大数据量导入与超时不可接受）。

### D5. 证据检索：本地混合检索为基线，WeKnora 为可替换上游

**决定**：知识资产原件、SHA-256、版本、状态、ACL 与结构化物性/配方真值都在本地数据层；`KnowledgeRetriever` 端口先做本地关键词/段落检索（BM25 风格打分 + 类型/密级/有效期过滤），当 `connector_configs` 配置 WeKnora 且开启时，经后端适配器调用 REST（`/api/v1/…`，`X-API-Key` 服务端托管）并合并/重排；返回 `engine`、`degraded`、`reason`。未配置、不可达、空索引时显式降级为本地证据、已发布结构化数据或“未检索到”，绝不伪造“已检索”。

**理由**：PRD 4.2 要求 WeKnora 只是可重建索引、不是事实裁决者，且不可用时降级不阻塞结构化主流程；当前没有密钥，必须能验证无 WeKnora 模式。适配层 + Mock 契约测试覆盖真实接入路径。

**备选**：硬依赖 WeKnora（无法本地验收、不可用时主流程中断）；只用向量库（数值不可比较、无版本定位）。

### D6. Agent：引导式确定性生成 + 可选 LLM，均受服务端门禁约束

**决定**：需求澄清、匹配优化、证据审查、反馈分诊四个角色以统一的结构化服务实现。首版在无 LLM 配置时采用“引导式 Agent”：从图片/文件/文本提取字段、规则化生成澄清问题、基于目录与 Playbook 生成候选、独立证据审查器核验引用与缺口、关键词/规则 + 明确分类完成反馈分诊；所有输出都标注 `mode: "guided"`。配置模型网关后可通过 `LLMProvider` 端口增强语言生成与抽取，但仍输出同一 JSON Schema，并由确定性工具复核；任何数值/引用/审批不经模型直接落库。DSH 侧注册工具与系统提示词段，使当前 DSH Agent 可调用同一操作层。

**理由**：PRD 要求不编造、可审计、模型不可用时降级；引导式路径可在无密钥环境完整验证业务规则与 UX，且为后续 LLM 增强保留同一契约。所有 Agent 输出是草稿，R1/R2/R3 路由、基体锁定、质量分数、证据核验、审批权限由代码强制。

**备选**：首版只做 LLM 路径（无法验证、易编造）；纯规则且不保留 Agent 结构（无法满足角色/运行账本/技能要求）。

### D7. R1/R2/R3 路由与同基体优化的确定性算法

**决定**：

1. 从 G0 `profile_json` 读取机器可判定约束 `constraints[]`，每条包含 `property_code`、`operator`、`value`、`unit`、`priority`（hard/target/preference）、`is_gate`、`test_standard`、`condition`、`weight`、`description`。颜色、法规、工艺等非数值项以受控枚举/文本 + `is_gate` 表达；未知项不当作满足。
2. 产品池只取已发布、未过期、ACL 可见且有应用标签交集的牌号（若需求未给应用标签则取全部已发布）。对每条硬约束按“品类/单位/方法/条件/厚度”对齐后比较；条件或厚度不一致为 `not_comparable`，数值缺失为 `unknown`，都不得包装为满足。
3. **R1**：全部 hard 约束（含 gate）满足的产品；若存在则路由 R1，返回 2–5 款（不足如实说明），不再生成新配方。
4. **R2**：无 R1 时，筛选通过全部 gate（合规/适用工艺/安全等）且至少一项性能约束可评估或已满足的产品；同一基体产品生成一个同基体优化候选。基体身份锁定为 `product_id` + `polymer_code`，只允许调整基体比例、助剂/填料比例、同功能且相容的助剂替换、工艺窗口；每次变更来自版本化 Playbook 的 `changes[]`，含目标属性、方向、证据、预期改善、副作用与验证计划。无 Playbook 或证据不足的缺口只能标为待验证/条件候选，不输出无依据精确比例。
5. **R3**：无 R1 且无可用 R2 基体时，若用户授权外部探索，则从已发布知识资产与受控外部搜索适配器形成探索性候选；仅给出来源、适用条件、机理假设与验证项，不编造配方/数值，不给 FTO 结论；无证据则 No-go/needs_evidence。未授权时明确要求授权，不静默外检。
6. **质量衡算**：R2 从该产品最新已批准配方版本克隆新 `formula_versions`（status=draft），应用 Playbook 变更并自动平衡基体树脂比例，校验各组分 0–100、合计 100%±0.1%、基体组分身份与 `base_polymer_id` 不变、无禁用物质。失败则拒绝候选并返回失败原因。
7. **成本**：按变更后配方各组分单价 × 单件用量 + 加工费/损耗/税率计算区间；缺少有效价格或价格过期时扩大区间并标注假设，不冒充供应商报价。
8. **评分与可信度**：`match_score` 为加权覆盖分（0–100，非成功率），硬约束失败不能被平均分掩盖；`confidence` 为高/中/低 + 缺口数，按证据覆盖、数据完整性与条件可比性判定；两者分开。R2 的覆盖分基于“变更后期望覆盖”，未达目标的缺口保留并降低可信度。
9. **工艺窗口**：候选固定到具体工艺窗口组（`process_windows.window_group_id`），R2 克隆基础窗口并应用联动调整；每个参数保留 min/typ/max/unit/条件/依据/风险，越界或矛盾由规则拒绝。

**理由**：PRD 3.1、3.2、4.1.2 与 T02 要求按顺序不可跳过产品库、R2 不换基体、无证据不定量值、匹配度/可信度/成本不混用。将“硬约束不满足”与“R2 可优化缺口”分开，需要 `is_gate` 与可优化缺口语义；在种子数据与基线中显式区分法规/工艺门槛与性能目标，避免把“部分满足”包装成“全部满足”。用 Playbook 而非模型记忆生成变更，使每个比例区间可回溯到演示知识证据与版本。

**备选**：纯 LLM 决策路由（不可复现、易编造）；只按总分排序（掩盖硬失败）；R2 允许换基体（违背 PRD 红线）。

### D8. 数据模型：PRD 14 张核心表 + 支撑聚合

**决定**：核心表与 PRD 7.2 对齐：`customers`、`contacts`、`follow_ups`、`requirements`、`requirement_baselines`、`schemes`、`scheme_candidates`、`evidence_refs`、`formula_versions`、`formula_components`、`products`、`property_values`、`process_windows`、`knowledge_assets`；另设支撑表：`attachments`、`image_match_runs`、`import_jobs`、`import_rows`、`conversations`/`messages`、`agent_runs`、`tool_runs`、`scheduled_jobs`/`task_runs`、`notifications`、`users`/`roles`（角色代码常量 + 用户表）、`approvals`、`memory_entries`、`connector_configs`/`system_settings`、`audit_events`、`cost_estimates`、`report_artifacts`、`feedback`、`knowledge_chunks`、`knowledge_eval_cases`/`knowledge_eval_runs`、`idempotency_keys`、`craft_drafts`/`annotations` 等。`process_windows` 每行一个参数，另设 `window_group_id` 将同一配方/标准的整套窗口分组，候选引用 `process_window_id = window_group_id`；此实现细节在 `docs/technical-spec.md` 展开。

**理由**：满足 PRD 7.2/7.3 的实体职责与版本边界，同时支撑 HTML 报告、异步导入、检索评测、审批与审计。版本表通过 `unique(...)` 与“新建版本 + 事务切换有效指针”实现不可变；`is_demo`/租户/数据目录用于演示与生产隔离。

**备选**：把条件/配方/版本塞进单个 JSON 表（无法约束与审计）；直接照搬 DDL 而不建支撑表（无法承载导入、报告、任务与审计）。

### D9. 身份、RBAC 与演示模式

**决定**：角色常量：`admin`、`sales`、`engineer`、`process`、`quality`、`knowledge_admin`、`viewer`。所有权限在服务端校验：G0 由需求提报者/有需求写权限者确认；G1 限 engineer/process/admin；G2 限 process/quality/admin；知识审核限 quality/knowledge_admin/admin，高风险/机密资产要求审核人 ≠ 上传人；配置、用户与密钥仅 admin；只读身份不可写。演示模式（`XIAOSU_DEMO_AUTH=1`，默认用于本地）允许通过受控 `X-Xiaosu-User` 头选择种子用户，便于验收多角色；生产关闭演示模式，由受信任网关注入用户身份（规划接 OIDC/OAuth 2.1 + PKCE），并在文档中声明这是生产接入待办。Host 插件转发用户头；不把演示身份当作生产安全边界。

**理由**：PRD 要求 G1/G2/发布/配置的权限分离与审计，同时本地验收需要切换角色演示；把演示与生产开关分开，避免将简化鉴权伪装成完整 IdP。

**备选**：首版无 RBAC（无法验收权限）；立即实现完整 OIDC（无 IdP 可验证、超出本地范围）。

### D10. 报告访问与 iframe 安全

**决定**：报告由服务端 Jinja2 模板（或等价模板引擎）基于已审核数据对象渲染，生成自包含 HTML，记录 `scheme_id`、`version_no`、`template_version`、`content_hash`。封存时在同一事务冻结候选/证据/报告产物；G2 批准前生成“草案”水印报告，G2 后生成封存版，旧版报告保持只读可回看。报告通过 `/api/v1/reports/{scheme_id}/{version_no}/{access_key}/html` 和相对证据链接 `evidence/{ref_id}` 访问，`access_key` 为服务端生成的不可预测令牌；未授权或过期返回明确错误，不暴露其他租户内容。UI 在受控 iframe 中加载（`sandbox="allow-popups allow-popups-to-escape-sandbox"`，不放宽同源、不执行脚本），报告 HTML 仅由服务端模板生成并进行转义；外部 URL 仅允许 `https/http`，带 `rel="noopener noreferrer"`；下载与另开窗口复用同一令牌 URL。批注是派生数据/派生 HTML，不改封存正文。

**理由**：PRD 6.7、7.4 要求受控 iframe、最小权限、可点击引用与断网可用；自包含报告在断网时仍可读正文与本地证据快照。签名令牌支持新标签页/浏览器窗口无会话访问，同时避免完全匿名。

**备选**：把模型返回的任意 HTML 直接注入 DOM（XSS 风险）；iframe 允许同源+脚本（违背最小权限）。

### D11. 设计令牌单一来源与前端实现

**决定**：`设计规范/design-tokens.json`（schema 1.2，`navigationPlacement: "top"`，六个 `primaryNavItems`）为唯一来源；构建脚本把 camelCase 令牌生成 `:root` CSS 变量（`--xs-*`），Client 页面、HTML 报告与批注层共用；组件内不硬编码旧色值。浅色为 v5.0 唯一承诺主题；窄屏按 1280/960/768/390 断点降级，顶部导航不改为左侧栏。Client 源码用 JSX + 原生 React（仅 `require('react')`），由 esbuild 打成 DSH 所需的 `window.__ModuleLoader__.load` 单文件 `client/client.js`；不引入 UI 组件库依赖，组件样式统一前缀 `xs-`。报告模板在服务端复用同一组令牌生成独立 CSS，保持白纸/黑标题/细边/蓝绿语义强调。

**理由**：PRD 6.8 明确要求令牌为机器可读唯一来源；DSH Client 插件不能用外部构建的 React 副本或宿主内部组件包（会随宿主变化崩溃），自研轻量组件更稳；报告离线自包含不能依赖外部 CSS。

**备选**：在组件里写死颜色（违反治理验收）；构建时使用宿主 UI 组件库（dsh-doc 明确警告易崩溃）；在浏览器里加载远程样式（离线报告失效）。

### D12. 接口契约、幂等与并发

**决定**：REST/JSON `/api/v1`（FastAPI 自动生成 OpenAPI 3.1，仓库提交 `docs/api/openapi.json` 供契约测试）；错误统一 RFC 9457 Problem Details 形状并附 `code/message/retryable/trace_id`；关键写接口支持 `Idempotency-Key`（重复请求返回首次结果，不重复建客户/版本）；更新接口使用 `version_no`/`expected_version` 乐观锁，冲突返回 409；异步接口返回 `task_id`/`job_id` 并支持状态查询；所有请求带 `X-Trace-Id`（可由入口生成）并写审计；认证/密钥在服务端。DSH Tool 入参用 JSON Schema 包装同一服务方法，工具结果只返回必要业务字段与引用，不回传密钥或跨租户数据。

**理由**：PRD 7.6 对幂等、并发、错误形状和工具契约的要求；UI 操作与 Agent 工具共享同一操作层，避免两套逻辑漂移。

**备选**：任意 POST 无幂等（重复生成版本/客户）；只靠前端禁用按钮（不可靠）。

### D13. 设计留白与未接入真实外部服务的处理

**决定**：在交付说明与 README 中明确列出当前环境的验证范围：不调用真实 WeKnora、真实模型网关或真实外部专利/文献 API，不把引导式/本地检索结果宣称为真实检索或生产配方；提供配置入口、健康检查、Mock 契约测试与后续接入步骤。图像检索首版以图像质控 + 颜色/结构标签的本地可解释候选为基线，VLM/Embedding 检索作为可替换端口。客户截图 OCR 为可选依赖，未启用 OCR 时必须保留原文并显示未解析原因，不猜测电话/USCC。

**理由**：诚实披露能力边界是 PRD 的核心（证据不足即披露）；本地环境没有密钥，必须区分“已实现接口/行为”与“已验证真实外部集成”。

**备选**：伪装外部检索/OCR 已接入（违背可信原则）；因外部依赖缺失不做可运行系统（无法验收主流程）。

## 架构与数据流

```
DSH Web GUI
  └─ Client Plugin (@local/xiaosu-workbench)
       ├─ main[xiaosu] 六模块工作台（hash 路由、对话、报告、证据、导入、配置）
       ├─ sidebar.panellist 入口
       └─ 同源 fetch /xiaosu/api/v1/*
            └─ Host Plugin (index.js)
                 ├─ /xiaosu 代理 → 领域服务（用户/租户头、trace、超时、降级错误）
                 ├─ DSH tools（xiaosu_assistant / xiaosu_customers / xiaosu_requirements / xiaosu_schemes / xiaosu_knowledge）
                 └─ system prompt section（领域边界与工具使用）
                      └─ FastAPI 领域服务（/api/v1）
                           ├─ RBAC/审计/幂等/错误/追踪
                           ├─ 客户与助手草稿
                           ├─ 需求/澄清/G0/图片质控与找品
                           ├─ 匹配引擎（R1/R2/R3/Playbook/质量衡算/成本）
                           ├─ 方案/证据/报告/审批/反馈分诊
                           ├─ 知识资产/检索/评测/WeKnora 适配
                           ├─ 主数据/导入 JobRunner
                           └─ 配置/任务/通知/助手查询
                                ├─ SQLAlchemy → SQLite(本地)/PostgreSQL(生产)
                                ├─ 本地对象目录（原件/派生图/报告）→ S3/MinIO 可替换
                                └─ WeKnora REST / 模型网关 / 外部搜索（可选、可降级）
```

关键数据流：

1. **建需求**：UI 创建需求草稿 → 上传附件（保存原件哈希、解析文本、图片 QC）→ 引导式澄清生成画像/缺口 → 用户逐轮回答 → `field-validate` → 显式 G0 写入不可变基线 → 匹配引擎 → R1/R2/R3 → 方案草稿 + 证据 + 草案报告 → G1 → G2 → 封存/交付 → 反馈分诊 → 新版本。
2. **R1**：基线硬约束全部满足 → 候选引用已发布产品/配方/工艺窗口/物性证据/成本估算 → 报告。
3. **R2**：部分满足基体 → Playbook 变更 + 配方克隆 + 质量衡算 + 工艺窗口克隆/调整 + 成本区间 → 独立证据审查（引用/缺口/风险）→ 候选。
4. **R3**：库内无可用路线 → 用户授权 → 本地/WeKnora 证据检索与可选外部检索 → 探索性候选/No-go。
5. **知识维护**：上传/同步 → 解析/抽取 → 待审 → 审核 → 发布新版本（旧版 superseded）→ 检索/评测/过期扫描 → 影响通知/重审。
6. **导入**：预检（表头/映射/阈值）→ 提交 → 同步或 JobRunner 异步 → 行级校验/去重/合规 → 草稿/待审 → 回执/错误行 → 领域审核发布。
7. **反馈**：评分/文字/试验结果 → 分诊枚举 → 回澄清/新基线/换产品/R2 优化/R3 授权/证据复核 → 新建方案版本或新的运行 → 旧版保持只读。

## 运行状态与门禁

需求主状态（服务端持久化，非法迁移拒绝）：`received` → `clarifying` → `baseline_confirmed` → `matching` → `recommending` / `optimizing` / `researching` → `verifying` → `awaiting_confirm`（G1/G2）→ `delivered`；旁路：`needs_evidence`、`feedback_triage`、`failed`、`cancelled`、`archived`。方案状态：`draft` → `awaiting_g1` → `awaiting_g2` → `sealed` → `superseded`；拒绝为 `rejected`。知识状态：`received` → `parsing` → `extracted` → `pending_review` → `approved` → `published` → `superseded`/`expired`/`archived`/`retrieval_blocked`。G0/G1/G2 以及知识发布/回滚均写 `approvals` 与 `audit_events`，并附带操作者、角色、意见与时间。

## 数据模型摘要

核心 14 表（字段与约束见 `docs/technical-spec.md` 与迁移）：`customers`、`contacts`、`follow_ups`、`requirements`、`requirement_baselines`、`schemes`、`scheme_candidates`、`evidence_refs`、`formula_versions`、`formula_components`、`products`、`property_values`、`process_windows`、`knowledge_assets`。

支撑表：`attachments`、`image_match_runs`、`import_jobs`、`import_rows`、`messages`、`agent_runs`、`tool_runs`、`scheduled_jobs`、`task_runs`、`notifications`、`users`、`approvals`、`memory_entries`、`connector_configs`、`system_settings`、`audit_events`、`cost_estimates`、`report_artifacts`、`feedback`、`annotations`、`knowledge_chunks`、`knowledge_eval_cases`、`knowledge_eval_runs`、`idempotency_keys`、`assistant_drafts`、`user_preferences`。

版本与并发：基线 `unique(requirement_id, version_no)`；方案 `unique(requirement_id, version_no)`（或 `unique(baseline_id, version_no)`）、`scheme_candidates unique(scheme_id, rank_no)`；配方 `unique(formula_code, version_no)`；知识资产 `asset_key + version_no`；写接口 `Idempotency-Key` + 期望版本号，冲突 409；已封存方案/已发布版本只读，重算新建版本。

## 接口契约摘要

完整 OpenAPI 由领域服务生成并提交到 `docs/api/openapi.json`。接口分组：

- 会话与治理：`GET /api/v1/me`、`GET /api/v1/demo/users`（仅演示模式）、`GET /api/v1/health`（或 `/healthz`）、`GET/PUT /api/v1/config`、`POST /api/v1/config/connectors/test`、`GET/POST/PATCH /api/v1/schedules`、`POST /api/v1/schedules/{id}/run`、`GET /api/v1/tasks`、`POST /api/v1/tasks/{id}/retry`、`GET /api/v1/notifications`、`GET /api/v1/audit`、`GET/POST/PATCH /api/v1/users`、`GET/POST/DELETE /api/v1/memories`。
- 首页与助手：`GET /api/v1/dashboard`、`POST /api/v1/assistant/query`、`POST /api/v1/assistant/customer-drafts`。
- 客户：`GET/POST /api/v1/customers`、`GET/PATCH /api/v1/customers/{id}`、`POST /api/v1/customers/{id}/archive|merge|transfer`、`POST /api/v1/customers/{id}/contacts`、`PATCH /api/v1/contacts/{id}`、`POST /api/v1/customers/{id}/follow-ups`、`PATCH /api/v1/follow-ups/{id}`。
- 需求：`GET/POST /api/v1/requirements`、`GET /api/v1/requirements/{id}`、`POST /{id}/attachments`、`POST /{id}/analyze`、`POST /{id}/dialogues`、`POST /{id}/field-validate`、`POST/GET /{id}/baselines`、`POST /{id}/matches`、`POST /{id}/schemes`、`GET /{id}/versions`、`POST /api/v1/products/image-search`。
- 方案与报告：`GET /api/v1/schemes/{id}`、`POST /{id}/g1`、`POST /{id}/g2`、`POST /{id}/seal`、`POST /{id}/feedback`、`POST /{id}/annotations`、`GET /api/v1/reports/{scheme_id}/{version_no}/{access_key}/html`、`.../download`、`.../evidence/{ref_id}`、`.../annotated`。
- 知识与评测：`GET /api/v1/knowledge/overview`、`GET/POST /api/v1/knowledge/assets`、`GET /api/v1/knowledge/assets/{id}`、`POST /{id}/approve|publish|reject|retire|rollback|retry-sync`、`GET /api/v1/knowledge/search`、`POST /api/v1/knowledge/eval/run`、`GET /api/v1/knowledge/eval`。
- 主数据与导入：`GET/POST /api/v1/products`、`GET/PATCH /api/v1/products/{id}`、`POST /{id}/publish|retire`、`GET/POST /api/v1/property-values`、`GET/PATCH/POST /api/v1/formulas...`、`/api/v1/process-windows`、`POST /api/v1/imports/precheck`、`POST /api/v1/imports/{id}/commit|pause|resume|cancel|retry`、`GET /api/v1/imports/{id}`、`GET /api/v1/imports/{id}/rows`、`GET /api/v1/imports/{id}/receipt`、`GET /api/v1/imports/template/{kind}`。

所有写接口要求认证上下文并写审计；关键写接口支持幂等键与期望版本；错误为 Problem Details 并带 `trace_id`。

## 前端信息架构

- 顶部固定导航 64px：品牌字标 + 首页 / 客户管理 / 需求及方案管理 / 知识库管理 / 基础资料 / 系统配置（仅管理员可见）；右侧全局搜索、助手、通知、帮助、头像/用户切换。页面头 56px，主内容最大 1440px，报告版心 960px。
- hash 路由：`#/home`、`#/customers`、`#/customers/new`、`#/customers/:id`、`#/requirements`、`#/requirements/:id`、`#/requirements/:id/solutions/:version`、`#/knowledge`、`#/master-data`、`#/config`。列表筛选/分页/排序写入 query string，刷新后恢复；详情返回不丢上下文。
- 首页：六 KPI 卡、常用功能快捷入口（新需求/新客户/导入物性表/同步知识库/查看任务日志/新建知识文档/继续澄清）、最近 5 条需求进展、最新任务日志、助手查询。快捷入口由服务端返回的权限过滤；首项新需求进入需求页并自动打开居中对话框、聚焦输入框。
- 客户：列表 + 右侧录入助手（文本/截图 → 草稿预览 → 确认）；新增整页；详情 360°；合并/转移/归档模态；联系人/跟进抽屉。
- 需求及方案：可筛选列表；居中新增需求模态（多图/文件上传进度、解析状态、对话澄清、画像卡、HTML 预览）；方案详情（候选对比、推荐理由、证据、成本、版本差异、G1/G2、反馈、报告操作）。G0 在对话框内显式确认；G1/G2 在详情按角色显示并记录意见。
- 知识库：文档库/审核队列/召回评测三标签 + 详情/审核抽屉 + 检索调试；WeKnora 连接状态与降级说明。
- 基础资料：产品库/物性表/配方库/工艺说明/专利与标准标签；三步导入抽屉（上传与类型 → 映射/预检 → 确认）；异步任务进度、暂停/取消/重试、回执下载；详情含版本时间线、物性五元组、配方组分、工艺窗口。
- 系统配置：分组标签（基础与组织、用户与权限、知识库与 MCP、模型与工具、定时任务、通知与审批、审计）；密钥只写只显示掩码；测试连接/保存/恢复；cron 预览；危险操作确认。
- 状态与反馈：加载骨架、空态（给下一步/清除筛选）、错误（原因+重试）、无权限（解释+返回）、过期/演示标识；Toast 2–4s，错误不自动消失；所有对话/报告有明确进行中/失败/重试与草稿保留。

## 测试与验收策略

- **后端单元/属性测试**：质量分数合计与容差、基体锁定、单位换算、条件不可比、USCC 校验位、R1/R2/R3 路由、R2 Playbook 质量衡算、幂等键、版本冲突、报告转义、导入去重/合规、ACL、发布双人复核、反馈分诊。
- **API 契约/E2E 测试**：pytest + FastAPI TestClient 覆盖主链路：客户创建/重复 → 需求创建/上传/澄清 → G0 → R2 方案 → G1/G2 → 报告/证据 → 反馈新版本；R1/R3 分支；导入同步/异步/错误回执；知识发布/退役/检索/评测；角色权限。保存 OpenAPI 并做 schema 快照校验。
- **前端/插件验证**：构建产物静态检查（`window.__ModuleLoader__.load`、id、无外部 React/宿主组件导入、令牌唯一来源检查、无旧色值）；安装到 DSH Profile 后，在已打开的 DSH Web GUI 中用真实浏览器验证六模块导航、首页快捷入口、新增需求对话框、G0、R2、报告 iframe/新窗口、反馈、客户新增/重复校验、导入任务、配置权限与窄屏/键盘/可访问性检查。
- **OpenSpec**：`openspec validate deliver-xiaosu-ai-workbench --strict` 通过；归档时任务全部完成、主规格更新到 `openspec/specs/`。
- **交付验证边界**：真实 WeKnora/模型网关/外部专利检索不由本仓库凭据验证，以 Mock 契约测试 + 配置入口 + 降级行为证明；交付报告明确未验证项。

## Migration Plan

1. **初始化本地环境**：`python -m venv .venv`、安装 `services/domain` 依赖；运行 `python -m app.cli init-db --seed-demo` 生成演示数据与本地对象目录；启动 `uvicorn app.main:app --port 8787`。
2. **构建并安装插件**：`npm install`、`npm run build:client`；在 DSH 中安装 `plugins/xiaosu-workbench` Bundle（或开发时通过插件管理添加本地目录），确认 `main` 与侧栏入口出现，配置 `XIAOSU_API_URL`（默认 `http://127.0.0.1:8787`）。
3. **生产化切换**：切换 `DATABASE_URL` 到 PostgreSQL、执行 Alembic 升级；配置对象存储（S3/MinIO）、WeKnora/模型网关连接与密钥；关闭 `XIAOSU_DEMO_AUTH` 并由可信网关注入身份；启用调度/可选 Celery Worker；按 `docs/operations/runbook.md` 做备份恢复与权限验收。
4. **回滚**：保留上一版插件 Bundle 与数据迁移回退点；知识发布/配置变更按版本回滚；已封存报告与历史版本不删除。数据库迁移向前兼容；若需回滚，使用升级前备份与迁移版本清单。
5. **归档**：全部任务勾选且验证通过后，归档 OpenSpec change，将九个能力规格合并进 `openspec/specs/`。

## Risks / Trade-offs

- [本地 SQLite 与生产 PostgreSQL 行为差异] → 使用 SQLAlchemy 兼容类型、避免方言专属查询；PostgreSQL 相关约束/RLS 在迁移与部署清单中单独验证；关键的 `LIKE`/JSON 行为有测试；生产前做一次 PostgreSQL 集成验证。
- [演示身份/RBAC 不是完整 IdP] → 明确 `XIAOSU_DEMO_AUTH` 开关与生产接入待办，服务端仍强制角色校验与审计；生产网关负责身份注入与传输加密。
- [引导式 Agent 无法达到真实 LLM 的语言能力] → 保留同一结构化契约与模型端口；核心业务规则、数值、证据、门禁不依赖模型；后续启用 LLM 只需替换生成层并通过评测集回归。
- [本地图像检索/VLM 能力有限] → 以可解释的质控 + 颜色/结构候选为基线，必须人工确认，不作为牌号结论；真实 VLM/Embedding 接入作为后续增强并在界面标明引擎。
- [WeKnora 真实 API 与部署版本差异] → 适配层隔离、Mock 契约测试；连接测试先探测版本/健康，不硬编码未知路径；不可用时显式降级，不阻塞 R1/R2。
- [同基体优化 Playbook 是演示知识，不是真实配方] → 所有演示数据带明确标识；报告/候选标注“演示/待验证”；Playbook 版本化、每条变更绑定证据；生产接入需材料/工艺专家审核后替换。
- [进程内 JobRunner 在服务重启时丢线程] → 任务状态持久化，启动时恢复 queued/running 或标记可重试；生产切换 Celery；任务可重试、幂等。
- [报告令牌/证据链接过期或跨环境路径] → 使用相对证据链接 + 可配置基础路径；令牌可刷新；报告自包含正文与快照；测试覆盖 403/过期/证据不可达。
- [大型导入/并发下的 SQLite 锁竞争] → 写操作短事务、批量提交、限制并发；生产 PostgreSQL；异步任务逐行记录；测试使用小批量并验证 500 行阈值。
- [插件升级导致 Client/Host API 不兼容] → `engines.dsh` 约束在 `^0.4.0-rc.1`；Client 只依赖公开 Slot/React 分配，不引用宿主组件包；安装前后验证真实页面；记录兼容矩阵。
- [范围大、P0 验收项多] → 按能力拆任务与测试，优先打通 R1/R2 主链路与报告，再补 R3/导入/知识运营；交付报告按 T01–T07 与 K/D/S 清单列出已验证/部分验证/待真实环境验证项，不夸大完成度。

## Open Questions

以下问题不影响规范、架构或任务拆解，可在真实部署时决策：

- 组织正式 IdP 的协议细节（OIDC 提供方、SCIM 同步范围）与审批链配置，待生产部署确认。
- 真实 WeKnora 实例的 API 版本、认证头与文档上传/检索路径，需在接入时用部署实例 OpenAPI 探测确认；当前按适配层与 Mock 契约实现。
- 视觉/嵌入模型的具体选型与基准结果，需在真实试点数据上评测；当前保留模型端口与本地可解释基线。
- 生产 Celery/Redis 的并发、重试与死信参数，待压测与容量规划确定；当前采用可替换 JobRunner 接口。
