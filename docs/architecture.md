# 小塑 AI 架构设计

> 版本：v5.0 实现基线 · 2026-12-29  
> 规范来源：[PRD v5.0](../openspec/changes/archive/2026-12-29-deliver-xiaosu-ai-workbench/proposal.md)、[OpenSpec 设计](../openspec/changes/archive/2026-12-29-deliver-xiaosu-ai-workbench/design.md)、主规格 `openspec/specs/`（由归档变更的 9 个能力同步）。  
> 本文描述**如何组织系统**；行为契约以能力规格为准。

## 1. 架构总览

小塑 AI 是嵌入 DeepSeek Harness（DSH）的塑料行业方案工作台。系统采用“**DSH 控制面 + 小塑工作台插件 + Python 领域服务 + 受控数据层**”的模块化单体架构，首版不引入多套微服务、图数据库和独立训练平台。

```mermaid
flowchart LR
    subgraph User["用户 / 浏览器"]
        U["销售、工程师、审核人、知识管理员、管理员"]
    end
    subgraph DSH["DeepSeek Harness 0.4.x（唯一 Agent 运行时与交互入口）"]
        C["Client Plugin<br/>main[xiaosu] + sidebar.panellist<br/>六模块工作台 / 对话 / 报告"]
        H["Host Plugin<br/>webServer 同源代理 /xiaosu<br/>tools + systemPrompt"]
        A["DSH Agent Loop<br/>会话 · 模型适配 · 工具调度 · 审批"]
        A <--> H
        C <--> H
        A <--> U
    end
    subgraph Domain["Python 领域服务（FastAPI，模块化单体）"]
        API["/api/v1<br/>RBAC · 幂等 · 审计 · trace"]
        CUST["客户与录入助手"]
        REQ["需求澄清 / G0 / 图片质控"]
        MATCH["匹配引擎 / R1·R2·R3 / Playbook"]
        SCH["方案 / 证据 / 报告 / G1·G2 / 反馈"]
        KNOW["知识资产 / 检索 / 评测 / WeKnora 适配"]
        MD["主数据 / 导入 / 校验"]
        GOV["配置 / 任务 / 通知 / 记忆 / 数据助手"]
        API --> CUST & REQ & MATCH & SCH & KNOW & MD & GOV
    end
    subgraph Data["数据与外部能力"]
        PG["SQLite（本地/测试）<br/>PostgreSQL 16+（生产）"]
        OBJ["本地对象目录（开发）<br/>S3 / MinIO（生产）"]
        CK["Celery + Redis（可选扩展）<br/>首版：可替换 JobRunner"]
        EXT["WeKnora REST（可选）<br/>模型网关（可选）<br/>外部检索（可选）"]
    end
    C -->|"fetch /xiaosu/api/v1/*"| H
    H -->|"HTTP 代理 + 身份/trace 头"| API
    API --> PG & OBJ
    MD --> CK
    KNOW --> EXT
    GOV --> EXT
```

### 1.1 控制面与事实面

| 层 | 运行位置 | 负责 | 不负责 |
|---|---|---|---|
| DSH 运行时 | DSH Host / Desktop / Web | Agent Loop、会话、模型适配、工具注册与调度、审批钩子、Client Slot | 不存业务真相；不持有配方/物性规则 |
| 小塑 Client 插件 | DSH Web GUI `main[xiaosu]` | 六模块界面、对话、报告 iframe、证据抽屉、导入向导、配置表单 | 不直连数据库/模型/WeKnora；不持有密钥；不自行放行状态 |
| 小塑 Host 插件 | DSH Host 进程 | 同源 `/xiaosu` 代理、身份/trace 透传、工具注册、提示词段、降级错误 | 不做业务计算；不替代领域服务规则 |
| 领域服务 | Python 3.12 / FastAPI | 客户、需求、基线、匹配、配方/工艺规则、证据、报告、导入、知识、配置、审计、RBAC | 不驱动 Agent 循环；不自动发布未审核知识；不控制产线 |
| 数据层 | PostgreSQL/SQLite、对象存储、可选 Redis | 结构化主数据、版本、审批、运行账本、任务、审计；原件与报告 | 索引不是事实裁决者；对象存储不承担事务；Redis 不承载唯一持久数据 |

**依赖方向**：`Client Plugin → DSH Host RPC/HTTP → 领域服务 → 数据层`。Agent 只能通过注册工具访问领域能力；任何客户端或 Agent 都不得绕过领域服务写主库。

### 1.2 关键约束

1. **先澄清、后基线、再匹配**：G0 之前不形成推荐/配方；G0 基线不可变，变化只产生新版本。
2. **产品库优先**：R1 全部已确认硬约束满足才直推；否则 R2 同基体优化；无可用基体/路线才在授权后 R3。
3. **同基体锁定**：R2 的 `product_id` / `base_polymer_id` 不得改变；模型/提示词不能越过服务端校验。
4. **证据先行**：数值/定量主张必须有可定位引用；无依据时只能标为假设/待验证或 No-go。
5. **人机门禁**：G0 用户确认、G1 方向确认、G2 工程复核；知识发布/回滚与配置变更受角色和审计约束。
6. **版本不可变**：基线、已封存方案、已发布知识/配方/物性版本不原地覆盖；旧版可被历史报告引用。
7. **显式降级**：WeKnora、模型网关、外部检索、OCR/VLM 不可用时，界面与 API 明确标明降级/证据不足，不伪造结果。

## 2. 部署视图

### 2.1 本地/演示模式（本仓库默认）

```mermaid
flowchart LR
    B["DSH Desktop / Web GUI<br/>http://127.0.0.1:56823"] --> P["@local/xiaosu-workbench<br/>profile-installed bundle"]
    P --> H["Host: /xiaosu → http://127.0.0.1:8787"]
    H --> F["uvicorn app.main:app<br/>SQLite data/xiaosu.db"]
    F --> O["data/objects"]
    F -.->|未配置| W["WeKnora / LLM：degraded"]
```

- 一个 DSH Profile；插件以本地目录安装（`@local/xiaosu-workbench`）。
- 领域服务可用 `python -m app.cli serve` 或 `uvicorn` 启动；默认端口 8787。
- 默认 `XIAOSU_DEMO_AUTH=1`、`XIAOSU_DEMO_MODE=1`；演示用户在界面头像菜单切换。
- 演示数据由 `seed_demo` 生成，`tenant_id = tenant_demo`，核心记录带 `is_demo = true`；生产环境使用独立租户、独立数据库与独立对象存储。

### 2.2 生产模式（目标）

```mermaid
flowchart LR
    GW["企业网关 / OIDC<br/>HTTPS · 身份注入 · 审计"] --> DSH["DSH 集群 / 桌面<br/>小塑 Bundle"]
    DSH --> DOM["领域服务（多副本）<br/>FastAPI + Uvicorn"]
    DOM --> PG["托管 PostgreSQL 16+<br/>RLS · 备份 · 只读副本"]
    DOM --> S3["对象存储 S3/MinIO<br/>版本管理 · 服务端加密"]
    DOM --> REDIS["Redis 7<br/>缓存/队列/限流"]
    REDIS --> WK["Celery Worker / Beat"]
    DOM --> WK
    WK --> PG
    DOM --> WK2["WeKnora REST（私网/VPN）"]
    DOM --> MG["内部模型网关"]
    DOM --> OBS["OpenTelemetry / APM / 日志"]
```

- 生产关闭演示身份：`XIAOSU_DEMO_AUTH=0`，身份由受信任网关注入（OIDC/OAuth 2.1 + PKCE）；服务间 mTLS/短期令牌。
- 首版 JobRunner 可替换为 Celery + Redis；接口与任务表保持兼容。
- WeKnora 只经后端适配层访问，API Key 由密钥管理/环境变量托管，前端仅显示掩码。
- 密钥不进入仓库、镜像或前端构建产物；对象存储启用版本管理和加密；数据库备份与恢复演练纳入上线门禁。

### 2.3 目录结构

```text
xiaosu/
├─ openspec/                          # OpenSpec 规范（specs / changes / archive）
├─ 设计规范/                          # 设计令牌与设计规范（PRD 要求的路径）
│  ├─ design-tokens.json             # 唯一机器可读令牌源（schema 1.2）
│  ├─ xiaosu-ai-design.md
│  ├─ design-evidence.json
│  └─ design-decisions.json
├─ docs/                             # 架构、技术规范、演示、验收、运维、API
│  ├─ architecture.md
│  ├─ technical-spec.md
│  ├─ demo-guide.md
│  ├─ acceptance.md
│  ├─ api/openapi.json
│  ├─ design/design-system.md
│  └─ operations/runbook.md
├─ plugins/xiaosu-workbench/         # DSH Profile Bundle（Host + Client）
│  ├─ index.js                       # Host：代理、工具、提示词段
│  ├─ client/client.js               # 构建产物（window.__ModuleLoader__）
│  ├─ client/src/                    # JSX 源码（esbuild 构建）
│  ├─ locale/{zh,en}.json
│  ├─ docs/DETAIL.md                 # 插件详情页
│  ├─ icon.svg
│  ├─ cordis.patch.yml
│  └─ package.json
├─ services/domain/                  # Python 领域服务
│  ├─ app/
│  │  ├─ main.py                     # FastAPI 入口、路由挂载、异常/中间件
│  │  ├─ config.py                   # 环境配置
│  │  ├─ db.py                       # SQLAlchemy engine/session
│  │  ├─ models.py                   # ORM 模型
│  │  ├─ schemas.py                  # Pydantic v2 请求/响应模型
│  │  ├─ auth.py                     # 角色/权限/数据范围
│  │  ├─ errors.py                   # Problem Details
│  │  ├─ deps.py                     # 依赖注入
│  │  ├─ security.py                 # 令牌、密钥加密、脱敏
│  │  ├─ storage.py                  # 对象存储抽象（本地目录）
│  │  ├─ tasks.py                    # JobRunner、调度、任务日志
│  │  ├─ services/                   # 领域服务（客户/需求/匹配/方案/知识/导入/配置/助手）
│  │  ├─ routers/                    # 按能力域拆分的 APIRouter
│  │  ├─ matching/                   # 约束比较、路由、Playbook、质量衡算、成本
│  │  ├─ reports/                    # 报告模板与渲染、证据页
│  │  └─ seed/                       # 种子数据与演示文档
│  ├─ migrations/                    # Alembic
│  ├─ tests/                         # pytest 单元/属性/契约/API
│  ├─ pyproject.toml
│  └─ requirements.txt
├─ data/demo/knowledge/              # 可审阅的演示知识文本（明确标注演示）
├─ infra/                            # Docker Compose、Dockerfile、环境样例
├─ scripts/                          # 启动/构建/校验/演示脚本
├─ tests/                            # 跨组件 E2E / 验收脚本
├─ .github/workflows/ci.yml
├─ package.json                      # 根构建脚本（esbuild、校验）
└─ README.md
```

## 3. 领域模块与职责

| 模块 | 核心职责 | 关键规则 |
|---|---|---|
| 客户与录入助手 | 客户/联系人/跟进、USCC 校验、重复检测、合并/转移/归档、草稿 | 至少一位联系人与联系方式；同租户 USCC 唯一（非合并记录）；仅软归档；助手不直接写库 |
| 需求与澄清 | 多图/多文件接入、图像 QC、物性表驱动澄清、字段校验、G0 基线、记忆候选 | 缺项不猜；每轮 ≤3 个高影响问题；G0 前不推荐；变更产生新基线版本 |
| 匹配引擎 | 约束比较、R1/R2/R3 路由、Playbook 变更、质量衡算、成本、工艺窗口 | 先产品库后优化/探索；未知≠满足；条件不可比；R2 基体锁定；总量必须 100% |
| 方案与证据 | 候选、证据引用、G1/G2、封存、报告、反馈分诊、批注 | 已封存不可改；新版本不覆盖旧版；引用须定位；无证据不发布为推荐 |
| 知识资产 | 上传/解析/切片、版本/审核/发布/退役、检索/评测、WeKnora 适配 | 发布前审核；旧版保留；命中只返回已发布有效且有权内容；外部不可用显式降级 |
| 主数据与导入 | 产品、物性、配方、工艺、专利/标准/文献；Excel/CSV 导入与任务 | 五元组、质量分数合计、单位条件、去重/合规、失败不覆盖旧版；审核发布 |
| 治理与配置 | 用户/角色/权限、连接器/模型/工具、定时任务、通知、审计、记忆、只读助手 | 权限服务端强制；密钥只写/掩码；审计 append-only；普通用户无法访问配置 |
| Agent 编排 | 引导式/LLM 增强的四角色、运行账本、工具/Skill、门禁 | 模型只产出草稿；确定性服务校验；不展示私有思维链；模型不可用走引导式 |

## 4. 核心业务流程

### 4.1 需求到交付

```mermaid
sequenceDiagram
    actor U as 用户/工程师
    participant W as 小塑工作台
    participant D as 领域服务
    participant K as 知识检索
    participant A as DSH Agent（可选）
    U->>W: 新建需求 + 图片/文件 + 场景描述
    W->>D: POST /requirements, 上传附件, /analyze
    D->>K: 术语/物性模板（只读，可选）
    D-->>W: 画像草稿 + ≤3 个高影响缺口 + 图片候选
    U->>W: 回答澄清问题
    W->>D: POST /dialogues（保存消息/更新画像）
    D-->>W: 更新后的画像/缺口
    U->>W: 确认 G0
    W->>D: POST /baselines (confirmed=true)
    D-->>W: 基线版本 R1（不可变）
    W->>D: POST /schemes（G0 后匹配）
    D->>D: R1/R2/R3 路由 + Playbook + 衡算/成本/证据
    D-->>W: 方案草稿 + 候选 + 草案报告
    U->>W: G1 确认方向 / G2 工程复核
    W->>D: POST /g1, /g2
    D-->>W: 封存方案 + 报告 + 版本
    U->>W: 报告预览 / 打开默认浏览器 / 下载 / 反馈
    W->>D: POST /feedback
    D-->>W: 分诊结论 + 新版本/回退步骤
```

### 4.2 路由与优化

```mermaid
flowchart TD
    B["G0 已确认基线"] --> P["筛选已发布、未过期、应用标签匹配的产品"]
    P --> E["按 hard/target/preference + gate 比较条件化物性"]
    E --> R1Q{"存在全部 hard 满足的产品？"}
    R1Q -->|是| R1["R1：返回 2–5 款现有产品（不足如实说明），不生成新配方"]
    R1Q -->|否| G{"存在通过全部 gate 的可用基体？"}
    G -->|是| R2["R2：按 Playbook 生成同基体变更 + 配方克隆 + 衡算 + 工艺/成本 + 证据"]
    G -->|否| AUTH{"用户授权外部/库外探索？"}
    AUTH -->|否| WAIT["提示需要授权；不静默检索"]
    AUTH -->|是| R3["R3：WeKnora/外部/本地证据 → 探索候选或 No-go"]
    R2 --> V["确定性校验 + 独立证据审查"]
    R3 --> V
    R1 --> V
    V -->|失败| REJ["拒绝/降级为待补证，不发布"]
    V -->|通过| S["进入 G1/G2 与封存"]
```

### 4.3 反馈分诊

| 分类 | 触发示例 | 路由 |
|---|---|---|
| `INSUFFICIENT_INFO` | 无法判断需求/条件 | 回需求澄清；记录问题；不新建方案 |
| `REQUIREMENT_CHANGE` | 颜色/耐热/成本等目标变化 | 标记需求变更，回澄清确认新基线（新版本）后再匹配 |
| `SWITCH_PRODUCT` | 需求不变，对现有候选不满意，想换产品 | 新建方案版本，R1 重新匹配 |
| `IMPROVE_PROPERTY` | 想在某候选上提升指定物性 | 新版本；锁定该候选基体做 R2；证据不足转 R3/待补证 |
| `EXTERNAL_EXPLORATION` | 确认库内无解/明确要求外检 | 授权 R3，新建版本 |
| `DATA_QUALITY` | 怀疑数据/引用错误 | 转证据复核/知识维护任务；不覆盖旧版 |
| `NOISE_OR_NEW_RUN` | 与当前方案无关 | 记录并提示另起任务；不改当前版本 |

旧方案/旧基线永不原地修改；新版本带 `parent_scheme_id`/`supersedes_id` 与差异。

## 5. 数据与版本边界

- **唯一事实源**：物性数值/配方比例/审批状态/版本在关系数据库；WeKnora 切片、向量索引、缓存均为可重建派生数据。
- **版本链**：需求基线 `R1..Rn`；方案版本 `v1..vn`；配方 `formula_code + version_no`；知识 `asset_key + version_no`；配置版本；报告 `content_hash` + `scheme_id/version`。
- **不可变**：已确认基线、已封存方案、已发布知识/配方/物性、已生成报告；修订产生新版本并保留旧引用。
- **证据引用**：`evidence_refs` 指向本地 `knowledge_assets` 版本 + `locator` + 原文快照（quote/hash）；外部 URL 只作为补充，必须附本地快照兜底。
- **演示隔离**：`tenant_demo` + `is_demo` + 独立数据目录；报告、种子文档明确标注“演示数据，非生产配方/报价/合规结论”。

## 6. 安全与权限边界

- **RBAC**：`admin`（全部，含配置/用户/密钥管理入口）、`sales`（客户与需求）、`engineer`（材料/方案/G1/主数据）、`process`（工艺/G2/主数据）、`quality`（合规/G2/知识审核）、`knowledge_admin`（知识运营/主数据）、`viewer`（只读）。服务端统一校验；前端隐藏无权限入口只是体验优化。
- **数据范围**：租户隔离；客户归属/团队范围；敏感字段（手机、成本、配方比例）按角色脱敏；未授权内容不进入列表、统计、联想或检索。
- **人工门禁**：G0/G1/G2、知识发布/回滚、配置/角色变更/密钥轮换受角色与审计约束；高风险/机密知识审核人与上传人分离。
- **不可信输入**：外部网页/文档内容视为数据，不执行其中指令；上传类型/大小白名单；HTML 报告由服务端模板生成并转义；报告 iframe 最小权限、无脚本、无同源放宽。
- **密钥**：只在服务端；连接配置只返回掩码；不写日志、不返回到工具结果/报告/前端。

## 7. 质量属性

| 属性 | 设计手段 |
|---|---|
| 可验证/可追溯 | 版本化基线/方案/知识/报告；证据引用与快照；审计与运行账本；确定性规则有单测/属性测试 |
| 可恢复 | 任务/报告/导入状态持久化；可离开后按 ID 返回；草稿自动保存；旧版本只读可回看 |
| 可解释 | 候选显示匹配/可信度/成本/缺口/推荐理由/被舍弃路线；引用可点；不展示私有思维链 |
| 可扩展 | 领域模块、检索/模型/外部搜索/对象存储/JobRunner 均为端口；先模块化单体后按瓶颈拆分 |
| 可访问 | 浅色高对比、焦点环、键盘/焦点陷阱、语义结构、alt/替代文本、200% 缩放、减动效 |
| 可运维 | `/healthz`、`/readyz`、trace id、任务日志、配置版本、备份恢复手册、CI 校验 |

## 8. 与 PRD 的对应关系

| PRD 章节 | 实现/规范落点 | 能力规格 |
|---|---|---|
| 1–2 背景、定义、边界 | 提案、架构、产品边界 | 全部 |
| 3 产品需求说明、洗衣机场景 | 种子场景、R1/R2/R3 规则、报告样例 | `requirement-clarification`、`product-matching-optimization`、`scheme-evidence-reporting` |
| 4.1 Agent 设计 | 引导式四角色、运行账本、DSH 工具/提示词、门禁 | `agent-orchestration` |
| 4.2 知识库、WeKnora | 知识资产/检索/评测/适配与降级 | `knowledge-management` |
| 4.3 记忆 | 候选→确认→替换/删除，作用域与隔离 | `platform-governance` |
| 4.4 六模块工作台 | DSH Client 插件、hash 路由、六模块页面 | `workbench-experience` 及各能力规格 |
| 4.5 知识维护 | 审核发布、版本、过期复审、影响通知 | `knowledge-management`、`agent-orchestration` |
| 5 应用集成 | DSH、WeKnora、模型、对象存储、外部检索适配 | `platform-governance`、`knowledge-management` |
| 6 设计规范 | 令牌、组件、六模块、报告、可访问性 | `workbench-experience`、`设计规范/` |
| 7 技术设计 | 数据模型、接口、一致性、安全、部署 | 本文件、`docs/technical-spec.md` |
| 8 上线待办 | 演示数据、导入、测试、验收与 Runbook | `docs/acceptance.md`、`docs/operations/runbook.md` |
