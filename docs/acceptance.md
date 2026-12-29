# 验收报告 — 小塑 AI Agent 工作台（PRD v5.0 演示交付）

> 验收日期：2026-12-29（UTC+8） · 分支：`main` · 仓库：<https://github.com/keeliu/xiaosu>
>
> 本报告如实记录本次交付**已验证**、**部分验证**与**待真实环境验证**的范围。演示数据（客户、牌号、配方、价格、知识文档与外部链接）均为虚构样例，不构成真实牌号、生产配方、报价、法规或 FTO 结论；方案与报告仅供工程评审，不替代试模、检测、认证与人工批准。

## 0. 结论摘要

| 验证项 | 结果 | 证据 |
|---|---|---|
| 后端测试（15 个测试文件，真实 FastAPI 应用 + 独立临时 SQLite/对象目录） | **176 passed**，exit 0 | `services/domain/tests/` |
| 端到端验收冒烟（全新种子数据，9 组 70 项业务断言） | **70/70 passed**，exit 0 | [acceptance-smoke.json](verification/acceptance-smoke.json)、`scripts/acceptance-smoke.py` |
| Client 构建产物浏览器走查（真实 `client.js` + 真实后端，本地 harness） | **19/19 passed**，浏览器控制台/页面错误 **0** | [ui-verification.json](verification/ui-verification.json)、[截图](verification/) |
| 设计令牌 / Client 静态检查 | 通过：370 CSS 变量、6 个导航项、129 个变量被引用；`check-client` OK；客户端产物约 811.9 KiB | `scripts/check-tokens.mjs`、`scripts/check-client.mjs` |
| OpenAPI 导出 | OpenAPI 3.1.0，**110 个路径 / 129 个操作** | [openapi.json](api/openapi.json) |
| 知识召回评测（30 条用例，本地检索） | Recall@5 **1.0**、引用定位 **1.0**、P95 **20.99 ms**、overall passed；`degraded=true`（WeKnora 未配置，显式降级） | [knowledge-eval.json](verification/knowledge-eval.json) |
| DSH 插件安装 | `plugin_manager install_bundle` → `application: "applied"`；Host 4 个只读工具已注册；`main[xiaosu]` 与 `sidebar.panellist` 注册已确认 | 会话记录、`cordis_inspect` |
| OpenSpec | `validate --strict` 通过；变更已归档并同步主规格 | `openspec/specs/`、`openspec/changes/archive/` |

**最重要的验证边界**：本次会话无法获得 DSH 桌面应用的界面自动化授权（CUA `getApp` 返回 `APP_ACCESS_TIMED_OUT`，审批超时），因此**没有完成真实 DSH 窗口内的页面视觉与点击走查**。DSH 侧只确认了 bundle 安装、Client Slot 注册与 Host 代理/工具接入；页面级验证使用的是把**真实构建产物 `client.js`**挂载到 Edge 浏览器、同源代理到真实领域服务的本地 harness（`scripts/ui-harness.mjs`），并辅以真实 DSH 页面需要登录（`http://127.0.0.1:54275` 返回 401）的客观限制。该边界在 §1、§5 与任务清单中均有标注。

## 1. 验证环境与方法

- 环境：Windows 11、Python 3.12（`.venv`）、Node.js 24.19、Microsoft Edge（headless，Playwright Core）、DSH `0.4.0-rc.1`（运行中桌面端）。
- 后端：`services/domain` FastAPI 应用。自动化测试与验收冒烟均使用**独立临时数据目录/数据库**（`XIAOSU_ENV=test`、`XIAOSU_SEED_DEMO=1`），不读写开发库 `data/runtime`；浏览器走查与知识评测使用 2026-12-29 14:32 以最新代码与全新种子数据启动的 `127.0.0.1:8787` 演示服务。
- 前端：`plugins/xiaosu-workbench/client/src` → `scripts/build-client.mjs` 构建的 `client/client.js`。harness 只模拟 DSH 的最小 ModuleLoader/React/Slot 宿主契约，不修改生产插件、不 mock 业务 API；`/xiaosu/*` 直接代理到真实领域服务。
- 端到端验收脚本：`scripts/acceptance-smoke.py`，用 `TestClient` 走真实 HTTP 契约（客户助手 → 需求澄清/G0 → R2 方案 → G1/G2 → 报告/证据 → R3 授权 → 反馈 → 知识 → 导入 → 治理 → 权限），结果写入 `docs/verification/acceptance-smoke.json`。
- 安全/降级：`readyz` 如实返回 `weknora.configured=false / status=not_configured`、`llm.mode=guided`；所有涉及 WeKnora、LLM、OCR 的输出均标注降级，不伪造引用或数值。

## 2. 自动化验证结果明细

### 2.1 后端（pytest）

```powershell
Set-Location services\domain
..\..\.venv\Scripts\python.exe -m pytest -q
# 176 passed（exit 0）
```

覆盖 15 个测试文件：`test_customers`、`test_requirements`、`test_clarification`、`test_image_search`、`test_matching`、`test_schemes`、`test_reports`、`test_feedback`、`test_knowledge`、`test_retrieval`、`test_masterdata`、`test_imports`、`test_governance`、`test_schedule`、`test_assistant`。包含 RBAC、数据范围、字段脱敏、幂等键、乐观锁、审计、质量衡算、报告 XSS 转义与令牌、导入合规/异步任务、知识 ACL/版本/评测、配置密钥掩码、助手只读边界与降级分支。

### 2.2 端到端验收冒烟（`scripts/acceptance-smoke.py`）

70 项断言全部通过，覆盖：

- **平台/身份**：`healthz`、`readyz` 降级标注、六导航、访客无系统配置入口、非管理员配置 403、访客写操作 403。
- **客户**：录入助手把文本解析为草稿（草稿阶段不写客户表）→ 确认后建客户；重复 USCC 返回 `409 DUPLICATE_USCC` 并指向已有客户；重复确认草稿 409；客户列表待跟进筛选。
- **需求与方案**：创建 → 上传 `bracket_front.jpg` 与 `scenario_note.docx` → 签名 URL 取回/无 token 403 → 分析（≤3 缺口、裸词不写默认阈值）→ 多轮对话（每轮 ≤3 问）→ 未解决冲突时 G0 409 `BASELINE_BLOCKED`（`conflict_unresolved`）→ 用户明确“以最新值为准”后解决 → 确认单件重量/年用量并 G0 → R2 生成（3 候选，含匹配分、成本区间、证据、配方、工艺窗口、草案报告）→ G1 → G2 封存 → 报告 200（CSP、审批/证据/免责声明章节）→ 服务端 HTML sha256 与详情 `content_hash` 一致 → 证据页 200（引文/定位/等级/哈希）→ 封存后重复审批 409 → 需求交付 → V2 vs V1 diff。
- **R3**：种子 REQ-0244 未授权生成 409 `EXTERNAL_AUTHORIZATION_REQUIRED` 且需求保持 `needs_evidence`；显式 `authorize_external=true` 后 201、路线 R3、3 个探索候选。
- **反馈**：`IMPROVE_PROPERTY` → 同基体 R2 新版本（锁定原基体、父版本正确、原封存报告与哈希不变）；`REQUIREMENT_CHANGE` 未确认只做影响分析不写基线/版本；确认后新建基线并生成新方案版本；访客反馈 403；`feedback.submitted` 审计已写入。
- **知识**：上传解析 → 跳过审核发布被拒 → 审核 → 发布（本地证据；WeKnora 未配置的降级由 `readyz`/检索响应标注）→ 新知识可检索命中（引文/定位）→ 运行 30 条召回评测 → 访客运行评测 403 → 知识概览。
- **导入**：产品 CSV 预检（5 行）→ 同步提交 → 回执 → 重复提交安全处理 → 访客 403。
- **治理**：保存配置时密钥不回显/仅掩码/版本递增；旧版本号 409 `VERSION_CONFLICT`；审计查询（含 `audit.query` 自审计）与 CSV 导出；工程师/销售不可读审计 403；定时任务手工运行（`trigger=manual`、记录耗时与触发人）；非管理员运行 403；通知可读。
- **错误语义**：不存在方案 404 Problem Details + `trace_id`；空标题 422 字段级错误；访客生成方案 403；降级状态如实返回。

### 2.3 Client 浏览器走查（harness）

`node scripts/verify-ui.mjs` → **19/19**，`browser errors: 0`。检查项：`main[xiaosu]` 与 `sidebar.panellist` 注册、首页渲染与 KPI 数据、六项顶部导航、管理员可见系统配置、客户页 + 种子客户、需求页 + 种子需求、点击进入需求详情、知识库、基础资料、系统配置、390px 窄屏不崩溃、访客身份隐藏系统配置、无控制台/页面/资源错误。另以 `#/requirements?new=1` 单独确认“新增需求”对话框可打开（0 控制台错误），截图 [11-new-requirement-modal.png](verification/11-new-requirement-modal.png)。走查范围为 1440×1000 与 390px 窄屏；未逐一实测 1280/1024 断点，也未在 harness 中逐步点击完成“上传→G0→G1→G2→报告 iframe→反馈”的完整交互（这些业务状态由 §2.2 API 级验收与后端测试覆盖）。

### 2.4 知识召回评测（开发演示库）

`POST /api/v1/knowledge/eval/run`（`user-knowledge`）：**30 条用例**，Recall@5 = 1.0、引用定位准确率 = 1.0、P95 = 20.99 ms、`no_answer_rate` = 0.0、`overall_passed=true`。所有查询均由本地已发布证据检索完成，`degraded=true`（WeKnora 未配置）；该结果不代表真实 WeKnora 混合检索或真实试点资料上的召回质量。

## 3. PRD 第 8 章 D/K/S/T 对照

状态图例：**已验证（本地）** = 已在本地真实服务/真实构建产物上运行通过；**部分** = 核心能力已实现并测试，但范围、数据量或环境与试点验收标准有差距（见说明）；**待真实环境** = 依赖真实外部系统、真实试点数据或人工签认，本次未完成。

### 3.1 基础资料准备（D）

| 编号 | 优先级 | 事项 | 状态 | 说明与证据 |
|---|---|---|---|---|
| D01 | P0 | 主数据字典 | 部分 | 材料类别/应用/颜色/单位/优先级/角色等枚举与校验已落地；单位换算与不可比语义有测试；**质量/工艺负责人签认未进行**。 |
| D02 | P0 | 产品库资料 | 部分 | 演示 12 个已发布牌号（覆盖 PA66/PBT/PC-ABS/PC 等 3 个以上材料家族），字段含基体/增强/颜色/应用/工艺/合规/成本；**未达试点建议 ≥30 个真实牌号**。 |
| D03 | P0 | 物性表 | 部分 | 65 条条件化物性记录（属性+条件+方法+值/等级+单位），五元组校验、条件不一致不可比、未知不满足有测试；均为演示数据。 |
| D04 | P0 | 配方库 | 部分 | 配方版本/组分/质量分数 100%±容差/基体锁定/审批发布/新版本/停用有测试；当前 7 个配方版本（含方案生成的草案），**未达试点建议 ≥10 个获批真实配方**。 |
| D05 | P0 | 工艺说明文档 | 部分 | 工艺窗口上下界校验、克隆与变更记录有测试；当前 7 组演示工艺窗口与工艺知识文档，**未达 ≥10 份真实获批 SOP**。 |
| D06 | P0 | 专利、标准与技术文献 | 部分 | 演示知识含专利/标准/文献类文档与版本/元数据；当前 13 篇，**未达 ≥20 份真实原件**。 |
| D07 | P0 | 法规与限用物质清单 | 部分 | 合规字段（RoHS/REACH/无卤等）与“合规门槛”语义已实现；真实 UL 黄卡/证书/有效期/适用牌号未导入。 |
| D08 | P0 | 客户与试点需求样本 | 部分 | 5 个演示客户（USCC 校验位合法、手机号脱敏）+ 6 条演示需求；均为虚构样例，**未导入真实获授权试点客户与需求**。 |
| D09 | P0 | 验收集与专家标尺 | 部分 | 30 条召回评测用例、R1/R2/R3/澄清/反馈/图片找品自动化测试已覆盖；**15 条专家标注验收集与“专业上可评审”签认未完成**。 |
| D10 | P0 | 导入清洗与回执 | 部分 | 产品/物性/配方/工艺四类 CSV/XLSX 模板、预检/映射/去重/合规校验/同步与异步任务/行级错误回执/暂停取消重试已测试；**真实全量导入与有效 `.xls`（BIFF）样本未验证**（Excel 另存为的 CSV/XLSX 已覆盖）。 |

### 3.2 知识库内容准备（K，腾讯 WeKnora）

| 编号 | 优先级 | 事项 | 状态 | 说明与证据 |
|---|---|---|---|---|
| K01 | P0 | 实例、知识库与接口核验 | 待真实环境 | 适配器、配置、连接测试、Mock 契约与降级已实现并测试；**未连真实 WeKnora 实例/知识库**，真实 REST 路径未验证。 |
| K02 | P0 | 知识分类与元数据规范 | 已验证（本地） | 13 篇演示文档均带分类/版本/密级/关联产品/来源/哈希；受控/机密内容对低权限账号不可见与不可检索有测试。真实试点 10 份抽检未做。 |
| K03 | P0 | 首批知识内容上传 | 部分 | 演示 13 篇已发布（TDS、工艺、阻燃/耐热/增韧/耐水解、成本依据、专利/标准/文献），均标注演示；**未达试点建议 ≥20 份真实文档**。 |
| K04 | P0 | 解析质量与引用定位 | 部分 | Markdown/文本/Word/PDF 解析、切片、页码/段落定位、快照与引用哈希已实现并测试；扫描件 OCR、复杂表格跨页与版面错位未验证（OCR 默认关闭并提示）。 |
| K05 | P0 | 检索与召回评测集 | 已验证（本地） | 30 条领域问答对；Recall@5=1.0、引用定位=1.0、P95=20.99 ms；**本地检索（显式 degraded），WeKnora 混合检索未验证**。 |
| K06 | P0 | 权限与不可信内容防护 | 已验证（本地） | 知识角色/密级 ACL、提示注入与受控资料泄露测试、上传类型/大小限制、报告 XSS 转义与非法 URL 拒绝均通过；未做第三方渗透测试。 |
| K07 | P0 | 同步、版本与失效处置 | 部分 | 版本/审核/发布/退役/回滚/过期、旧版 superseded 默认不可检索、WeKnora 不可用时本地降级与显式声明均已测试；真实同步/重建索引/断网补偿未验证。 |
| K08 | P1 | 知识运营与周期复审 | 部分 | 定时任务/到期扫描/通知/任务日志已实现并测试；真实复审周期、SLA 与每周盘点未执行。 |

### 3.3 系统初始化与运行配置（S）

| 编号 | 优先级 | 事项 | 状态 | 说明与证据 |
|---|---|---|---|---|
| S01 | P0 | 基础设施与环境 | 部分 | 本地 SQLite/对象目录/线程 JobRunner；Compose 提供 PostgreSQL + Redis + 领域服务，Alembic 初始迁移可执行；**S3/MinIO、Celery Worker/Beat、反向代理/TLS、备份恢复演练未接入/未执行**。 |
| S02 | P0 | DSH 插件安装与页面壳 | 部分 | `install_bundle` → `applied`；Host 4 个只读工具已注册；`main[xiaosu]`、`sidebar.panellist` 注册已确认；六导航与页面在真实构建产物 harness 中通过。**真实 DSH 窗口内的页面视觉与逐页点击未验证（CUA 授权超时）**。 |
| S03 | P0 | 租户、账号与权限 | 部分 | 7 角色 RBAC/数据范围/跨租户隔离/手机号等敏感字段脱敏/最后管理员保护/禁用即失效有测试；**真实 IdP/SSO 未接入**（演示身份头，仅本地）；**成本/配方字段级脱敏未在服务端强制**（见 §5 P1-1）。 |
| S04 | P0 | 模型与网关绑定 | 部分 | 模型/工具/外部检索配置分组、密钥掩码、连接测试与 `guided` 降级已实现；**真实 LLM/VLM/Embedding/Rerank/外部检索未接入**。 |
| S05 | P0 | 对象存储、报告模板与浏览器打开 | 部分 | 本地对象存储、签名 URL、HTML 报告/证据页/批注派生/iframe 与下载均验证；**S3/MinIO 未接入**；真实 DSH `openExternal`/系统浏览器打开未验证（harness 内打开报告 URL 已验证）。 |
| S06 | P0 | 定时任务与通知 | 部分 | 定时任务 CRUD/cron 校验/手工运行/失败重试/到期扫描/通知/首页任务日志已测试；**Celery Beat 与真实 WeKnora 增量同步未接入**。 |
| S07 | P0 | 知识库连接与初始化 | 部分 | 配置保存/掩码/连接测试/降级/权限同步策略已实现；**真实 WeKnora 连接未验证**。 |
| S08 | P0 | 备份恢复、审计与监控 | 部分 | 审计只追加、查询（含 `audit.query` 自审计）、导出、权限隔离已验证；备份/恢复步骤见运维手册，**未做真实恢复演练**；监控告警未配置。 |

### 3.4 联调、业务验收与试运行（T）

| 编号 | 优先级 | 事项 | 状态 | 说明与证据 |
|---|---|---|---|---|
| T01 | P0 | 接口契约与工具联调 | 部分 | OpenAPI 3.1.0（110 路径/129 操作）、176 项后端测试、验收 70 项、Host 4 只读工具与代理冒烟（health/me/echo/404/trace）通过；WeKnora/任务回调/审批事件模拟不完整；Host 代理的上传/报告 HTML/下载未逐一走通。 |
| T02 | P0 | 核心 E2E：R1 / R2 / R3 | 部分 | 演示旗舰 REQ-0247 R2 三候选并封存（PA66-GF30/PBT-GF30/PC-ABS）、REQ-0242 R1（PC-1000）、REQ-0244 未授权 409→授权 R3 三候选，证据/成本/验证计划/缺口齐全；**15 条专家样本与专家“可评审”签认未完成**；R1 演示库仅 1 款满足硬约束（如实说明不足，未凑足 2–5）。 |
| T03 | P0 | 澄清、以图找品与报告打开 | 部分 | 多轮澄清（≤3 问）、冲突显式解决、JPG/DOCX 附件解析、图片找品 Top-K 候选且不自动绑定、报告/证据页打开均验收；**多图/模糊/强反光/色偏/遮挡的专家评估、OCR/VLM 未完成**（图片找品为本地颜色/结构启发式）。 |
| T04 | P0 | 页面级与导入验收 | 部分 | harness 19 项 + 11 张截图；导入预检/提交/回执/错误行与四类模板测试通过；**真实 DSH 页面逐页走查与完整浏览器交互链路未完成**；`.xls` 有效样本未验证。 |
| T05 | P0 | 安全、权限与审计 | 部分 | 越权/403、审批绕过（状态机 409）、非法上传、XSS/`javascript:`/`data:` URL、报告令牌篡改/过期、密钥掩码、审计自审计均有测试；**未做第三方渗透测试**；字段级脱敏与客户转移审批应用为已知缺口（§5）。 |
| T06 | P0 | 性能、容量与灰度演练 | 待真实环境 | 仅本地检索评测 P95≈21 ms；**未做 20 并发页面/接口/检索/报告/批量导入压测，未验证队列、限流、缓存失效与回滚**。 |
| T07 | P0 | 用户验收与培训 | 待真实环境 | 已提供演示脚本、运维手册、验收报告与导入模板；**角色工作坊、UAT 签认与培训未执行**。 |

## 4. 安全、降级与故障演练记录

- **越权/权限**：访客/工程师/销售对系统配置、审计、方案生成、反馈、导入提交、知识评测的 403 边界已在 `test_governance`、`test_schedule`、`test_feedback`、`test_knowledge` 与验收冒烟中验证；拒绝事件写入 `security.access_denied` 审计。
- **XSS/不可信内容**：报告模板已改为强制自动转义（`.html.j2` 曾因 autoescape 仅匹配 `.html` 而失效，已修复并由 XSS 测试证明 `<script>`/`onerror`/`javascript:` 被转义/拒绝）；证据页与报告不加载外部脚本；受控配方/机密内容对无权角色检索与列表不可见。
- **报告访问令牌**：仅 access key 可访问报告/证据页（无用户会话）；错误 key 403、错误版本/方案 404；非法/过期令牌与附件 token 缺失/篡改均 403。封存报告内容哈希冻结，反馈生成新版本不改旧封存内容与哈希。
- **上传**：可执行文件、宏、压缩包、空文件、伪造扩展名、超限等被拒（`UPLOAD_REJECTED`/`UNSAFE_FILE_TYPE`）；原件 SHA-256 保持不变。
- **密钥**：系统配置读取只返回掩码；保存响应不出现明文；审计/日志不记录明文密钥；演示配置不包含真实凭证。
- **降级**：WeKnora 未配置 → `/readyz`、知识概览、检索响应显式 `degraded`/`local_only`，不伪造引用；LLM 未配置 → `guided` 确定性角色；后端不可用 → Host 代理返回明确 503 JSON、前端显示降级横幅（Host 代理以 mock 后端验证过 503/404/trace 路径）。
- **任务**：同步/异步分流、暂停/恢复/取消/重试、失败重试与死信行、到期扫描、重启后恢复 paused 任务已由 `test_imports`/`test_schedule` 覆盖；**运行中任务在进程崩溃后的自动恢复未完全实现**（需 cancel→retry，见 §5）。
- **未执行**：第三方渗透测试、真实 IdP 会话失效/令牌攻击、备份恢复演练、生产级压测与监控告警演练；均已列入 §5 后续。

## 5. 已知偏差与未关闭项（P1/P2）

| # | 级别 | 事项 | 现状与影响 | 后续 |
|---|---|---|---|---|
| 1 | P1 | 成本/配方字段级脱敏未在服务端强制 | 方案详情/报告 API 对任何具 `schemes.read` 的角色（含只读访客）返回完整配方骨架与成本明细；前端 UI 对配方以 `•••` 掩码展示，但 API 层未按角色裁剪。演示数据均为虚构，风险可控；真实受控配方上线前必须补。 | 服务端按角色投影（成本/组分脱敏），补 viewer/quality 等契约测试。 |
| 2 | P1 | 客户转移审批无“通过后应用”端点 | 非管理员发起转移会创建 pending 审批并通知管理员，客户暂不变更；系统缺少管理员批准后把转移写回客户的接口。管理员可直接转移生效；审批回写需在界面/后续接口补齐。 | 增加审批应用端点与 UI 动作，补审计与测试。 |
| 3 | P1 | 客户 USCC 唯一性缺数据库部分唯一索引 | 事务内检查可阻止顺序重复（`DUPLICATE_USCC`），但并发提交存在竞态窗口；`customers` 表无 `(tenant_id, uscc)` 唯一约束（需排除 merged/归档策略）。 | 增加迁移：部分唯一索引（排除已归并/按策略）。 |
| 4 | P1 | G0 权限矩阵与质量角色 | `ROLE_PERMISSIONS` 中 `quality` 无 `requirements.baseline`，因此质量角色不能确认 G0（验收已断言 403）；`docs/technical-spec.md` §8 的矩阵曾标质量可 G0。质量参与 G2、审计与知识复核不受影响。 | 统一技术规范与实现：或授予 `requirements.baseline`，或修订矩阵并说明质量在 G0 仅评审。 |
| 5 | P1 | R1 演示候选仅 1 款 | 演示库仅 PC-1000 满足 REQ-0242 的全部硬约束，R1 输出 1 款（不足 2–5）并如实说明；PRD T02 建议 2–5 候选。 | 补充试点牌号数据后复验；不通过凑数/放宽硬约束规避。 |
| 6 | P1 | 演示数据量低于试点建议 | 12 产品（建议 ≥30）、7 配方版本（≥10）、13 知识（≥20）、30 评测用例（满足 ≥30）；D09 的 15 条专家标尺与专家签认未完成。 | 在真实试点数据导入（D02–D10）后重跑验收与评测。 |
| 7 | P1 | 真实外部系统未接入 | WeKnora、LLM/VLM/Embedding/Rerank、OCR、S3/MinIO、Celery+Redis Worker、组织 IdP/SSO、MCP 只读接口均未真实接入；当前以本地检索/本地存储/线程 JobRunner/演示身份/`guided` 模式运行，并在界面与接口显式标注降级。 | 按 Workflow follow-up 在下一变更接入并演练。 |
| 8 | P1 | 真实 DSH 页面视觉/交互走查受限 | CUA 访问 DSH 应用返回 `APP_ACCESS_TIMED_OUT`（审批超时），未重试；真实 DSH 页面截图与逐页点击未完成。已确认 bundle `applied`、Slot 注册、Host 工具与代理，并以真实构建产物 harness 走查。 | 在有界面自动化权限的环境按 `docs/demo-guide.md` 补做真实 DSH 页面走查并留档。 |
| 9 | P2 | 报告/配置/记忆/专利的只读或缺失动作 | 报告缺失产物时无 regenerate 端点（重试仅清缓存；真正重算需新方案版本）；系统配置无回滚端点（仅版本/重载）；全局 `/memories` 无 `requirement_id` 过滤（界面从需求详情读取）；专利与标准仅只读聚合（审核/版本经知识库）。 | 后续按使用反馈补齐；当前界面已对缺失动作做说明。 |
| 10 | P2 | 图片找品与 OCR 为本地基线 | 图片找品使用本地颜色/结构启发式与 QC（模糊/过曝/过小告警），不调用 VLM；OCR 默认关闭并提示“截图 OCR 未启用，请粘贴文字或手动补全”；不把色偏校正当真实色号。 | 接入 VLM/OCR 后在真实图片集上评测。 |
| 11 | P2 | 导入/任务边界 | 有效 `.xls`（BIFF）路径未用样本验证（CSV/XLSX 已覆盖）；运行中任务崩溃后需 cancel→retry，启动时仅自动恢复 paused 任务；`PropertyValue` 缺 `created_by`，无法对物性记录强制“上传人≠审核人”；产品无“基于已发布版本新建版本”的显式接口（以新配方/导入版本体现）。 | 后续补 BIFF 解析样本、自动恢复、审计字段与产品版本接口。 |
| 12 | P2 | 演示种子/状态细节 | `REQ-0243` 种子状态为 `baseline_confirmed` 但无基线行（详情 `baseline=null`，再次澄清并确认后才有基线）；`REQ-0244/0245` 按演示需要保留 `needs_evidence`；`REQ-0246` 保留对话澄清中。 | 演示脚本已说明；如需展示“G0 已确认且有基线”请用 REQ-0247 或走完整向导（推荐）。 |
| 13 | P2 | 演示链路数据对齐调整 | 为使“上传场景说明 + 画像合规门槛 → R2”可复现：三个无卤阻燃牌号（PA66-GF30 HF、PBT-GF30 HF、PC/ABS FR-200）的 `compliance` 增补“无卤”；G0 界面新增可选“单件重量/年用量”写入画像用于成本估算（否则成本如实标记“缺少单件重量，待补充后重算”）。 | 属于演示数据/输入完善，非业务规则放宽；在真实主数据导入后以试点字段为准。 |
| 14 | P2 | GitHub Actions 工作流未激活 | 本地 CI 同等步骤全部通过（`scripts/check-all.ps1`）；但推送所用已存 PAT 仅含 `repo` 权限、缺 `workflow` 权限，GitHub 拒绝推送包含 `.github/workflows/ci.yml` 的提交。工作流以 `ci/github-actions-ci.yml` 模板随仓库交付，未在 Actions 上真实运行。 | 按 [ci/README.md](../ci/README.md) 授予 `workflow` 权限（或改用 SSH）后复制为 `.github/workflows/ci.yml` 提交推送，并核对 Actions 结果。 |

## 6. 页面走查与视觉证据

| 截图 | 内容 |
|---|---|
| [01-home.png](verification/01-home.png) | 首页：六项 KPI、快捷入口、最近需求、最新任务日志、数据助手入口 |
| [02-customers.png](verification/02-customers.png) | 客户管理列表与筛选/待跟进 |
| [03-requirements.png](verification/03-requirements.png) | 需求及方案列表（状态双编码、路线、版本、负责人、操作） |
| [04-after-scheme-click.png](verification/04-after-scheme-click.png) | 点击需求后进入需求详情（REQ-0247） |
| [05-knowledge.png](verification/05-knowledge.png) | 知识库管理（文档库/审核队列/召回评测） |
| [06-master-data.png](verification/06-master-data.png) | 基础资料（产品库/物性表/配方库/工艺说明/专利与标准） |
| [07-settings.png](verification/07-settings.png) | 系统配置（管理员） |
| [08-home-narrow.png](verification/08-home-narrow.png) | 390px 窄屏首页 |
| [09-viewer-home.png](verification/09-viewer-home.png) | 访客身份首页（隐藏系统配置） |
| [10-final.png](verification/10-final.png) | 走查结束状态 |
| [11-new-requirement-modal.png](verification/11-new-requirement-modal.png) | 新增需求对话框（创建/上传/步骤条，单独探针确认可打开） |

走查记录见 [ui-verification.json](verification/ui-verification.json)。视觉风格为白纸浅灰卡片、黑色主按钮、浅绿状态、顶部六菜单、右侧录入助手；实测 1440×1000 与 390px 窄屏。未进行屏幕阅读器/完整键盘走查（可访问性实现包括焦点陷阱、焦点环、`aria-*`、`aria-live`、减动效与打印样式，但无人工审计记录）。

## 7. 复现命令

```powershell
# 后端测试（独立临时数据）
Set-Location services\domain
..\..\.venv\Scripts\python.exe -m pytest -q

# 端到端验收（独立临时数据；约 15–30 秒）
Set-Location ..\..
.\.venv\Scripts\python.exe scripts\acceptance-smoke.py

# 前端构建与静态检查
npm run build:client
npm run check:client
npm run check:tokens

# 浏览器走查（需后端 127.0.0.1:8787 已启动）
node scripts\ui-harness.mjs        # 终端 A：http://127.0.0.1:8898
node scripts\verify-ui.mjs         # 终端 B：生成 docs/verification/ui-verification.json 与截图

# OpenAPI 导出（后端应用 import 后 app.openapi()）
# 知识评测（需演示服务已启动）
#   POST http://127.0.0.1:8787/api/v1/knowledge/eval/run  (X-Xiaosu-User: user-knowledge)

# OpenSpec 校验（归档后）
npx @fission-ai/openspec@2.4.2 validate --all --strict
```

## 8. 证据索引

- 端到端断言：[docs/verification/acceptance-smoke.json](verification/acceptance-smoke.json)
- 浏览器走查：[docs/verification/ui-verification.json](verification/ui-verification.json) 与 §6 截图
- 知识评测：[docs/verification/knowledge-eval.json](verification/knowledge-eval.json)
- OpenAPI：[docs/api/openapi.json](api/openapi.json)
- 后端测试：`services/domain/tests/`（15 个文件，176 项）
- 规范：`openspec/specs/`（归档后的 9 个能力主规格）、`openspec/changes/archive/`（本次变更提案/设计/任务）
- 演示脚本：[docs/demo-guide.md](demo-guide.md)；运维手册：[docs/operations/runbook.md](operations/runbook.md)

## 9. 未关闭事项（进入下一变更 / Workflow follow-up）

1. 接入真实 WeKnora 凭证/实例，完成 K01–K07 的真实连通、解析质量、混合检索与召回评测。
2. 接入组织 IdP/SSO、生产 PostgreSQL/Redis/Celery Worker/Beat/S3（或 MinIO）、反向代理/TLS 与监控告警；执行 T05/T06 安全与性能压测、备份恢复演练。
3. 按 PRD 第 8 章完成真实试点数据（D02–D10，含 ≥30 牌号、≥10 配方、≥20 知识、15 条专家验收集）与业务 UAT 签认/培训（T07）。
4. 修复 §5 的 P1：服务端字段级脱敏、客户转移审批应用端点、USCC 唯一索引、G0 质量角色矩阵对齐、R1 候选补足与真实 DSH 页面走查。
