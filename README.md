# 小塑 AI Agent 工作台

> 构建在 DeepSeek Harness（DSH）上的塑料行业方案工作台：**先澄清、产品库优先、同基体优化、证据先行、反馈分诊**。

本仓库是 [小塑 AI Agent PRD v5.0](https://github.com/keeliu/xiaosu) 的规范与实现基线，按 **OpenSpec** 流程先输出规范文档，再按规范实现。包含：

- **DSH Profile Bundle**：`@local/xiaosu-workbench`（Host 代理/工具 + Client 六模块工作台）
- **Python 领域服务**：FastAPI 模块化单体（需求澄清、R1/R2/R3 匹配、同基体优化、证据与 HTML 报告、知识资产、批量导入、治理与只读助手）
- **OpenSpec 规范**：已归档变更（proposal / design / 70 项任务）与同步后的 9 个能力主规格（89 需求 / 251 场景）
- **设计规范**：`设计规范/design-tokens.json`（schema 1.2，唯一令牌源）及设计规范正文/证据/决策
- **演示数据**：洗衣机门锁支架 R2 三候选、R1 现有产品直推、R3 库外探索、客户/知识/导入样例

> 演示数据与文档均为虚构样例，**不构成真实牌号、生产配方、报价、法规或 FTO 结论**。系统输出仅供工程评审，不替代试模、检测、认证与人工批准。

## 1. 快速开始（本地演示）

前置：Windows/PowerShell（或等价 shell）、Python 3.12+、Node.js 24+；DSH 桌面/Web（运行版本 0.4.x，本仓库以 `0.4.0-rc.1` 验证）。

```powershell
# 1) 安装后端依赖
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r services\domain\requirements.txt

# 2) 构建 Client 与令牌
npm install
npm run build

# 3) 启动领域服务（首次启动自动创建演示数据）
$env:PYTHONPATH = "services/domain"
$env:XIAOSU_ENV = "development"
$env:XIAOSU_SEED_DEMO = "1"
Set-Location services\domain
..\..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8787
```

或直接运行 `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\run-domain.ps1`（会创建 venv、安装依赖并启动；已在 PowerShell 7 且执行策略允许时可简写为 `pwsh -File`）。

后端健康检查：`http://127.0.0.1:8787/healthz`、`/readyz`；OpenAPI 文档：`http://127.0.0.1:8787/docs`。
首次启动会在 `data/runtime/` 生成 SQLite、对象目录与本地密钥（已 gitignore）。重置演示数据：停止服务后删除 `data/runtime/`，重新启动。

**安装 DSH 插件**：

1. 确认领域服务已启动，DSH Web GUI 可访问。
2. 在 DSH 的 **Plugins / 插件管理** 中使用“添加本地插件（Add plugin → local directory）”，选择本仓库的 `plugins/xiaosu-workbench` 目录；或由平台执行等价的 `install_bundle`。
3. 在侧栏点击“小塑 AI”入口进入工作台；默认打开首页，顶部六模块为：首页 → 客户管理 → 需求及方案管理 → 知识库管理 → 基础资料 → 系统配置。
4. Host 代理默认转发到 `http://127.0.0.1:8787`，可用环境变量 `XIAOSU_API_URL` 修改；插件默认以演示身份运行，头像菜单可切换演示用户。

> Client 构建产物 `plugins/xiaosu-workbench/client/client.js` 已随仓库提交；修改 `client/src` 后请重新运行 `npm run build`。若 DSH 已加载旧页面，重新打开/刷新页面或重新启用插件。

完整演示脚本见 [docs/demo-guide.md](docs/demo-guide.md)。

## 2. 功能范围

| 模块 | 已实现的关键能力 |
|---|---|
| 首页 | 六项 KPI（口径/时间窗/权限范围/加载骨架/下钻）、6–8 个快捷入口（新增需求自动打开居中对话框并聚焦）、最近 5 条需求进展、最新任务日志、只读数据助手、演示提示 |
| 客户管理 | 列表搜索/筛选/分页、新增整页（必填 + 18 位 USCC 校验位 + 租户唯一 + 重复提示）、360° 详情、联系人唯一主联系人、跟进时间线、合并/转移/归档（软归档、二次确认、审计）、对话/截图录入助手（草稿 → 预览 → 确认后写入） |
| 需求及方案 | 可筛选列表（客户/关键词/时间/状态/路线/负责人，URL 恢复）、新增需求居中对话框（多图/文件上传进度、解析状态、引导式澄清 ≤3 问、画像卡、G0 确认、生成方案、HTML 预览）、方案详情（候选对比/配方/工艺/成本/证据/缺口/验证/G1/G2/版本差异/反馈/批注） |
| 知识库管理 | 文档库/审核队列/召回评测、上传解析切块/哈希、版本/审核/发布/退役/回滚、只读检索调试、Recall@5/引用定位/P95 评测、WeKnora 适配与显式降级 |
| 基础资料 | 产品库/物性表/配方库/工艺说明/专利与标准；五元组校验、配方质量分数 100%±容差与基体锁定、工艺窗口上下界；三步 Excel/CSV 导入向导、预检/映射/去重/合规校验、同步/异步任务、暂停/恢复/取消/重试、错误/重复回执下载 |
| 系统配置 | 基础与组织、用户与权限、知识库与 MCP、模型与工具、定时任务、通知与审批、审计；配置版本化、密钥只写/掩码、连接测试、cron 校验/预览、任务手动运行/重试、最后管理员保护 |
| 领域规则 | G0/G1/G2 人工门禁；R1 硬约束逐项满足；R2 基体锁定 + Playbook 质量衡算 + 工艺窗口；R3 授权后证据探索/No-go；匹配度/可信度/成本分离；封存不可变；反馈七类分诊与新版本 |
| 安全与治理 | 七角色 RBAC、数据范围、字段脱敏、幂等键、乐观锁、RFC 9457 错误、审计追加、记忆确认/删除、只读助手、健康检查、临时报告令牌 + iframe 最小权限 |

## 3. 架构

```text
DSH Web GUI
  └─ Client Plugin @local/xiaosu-workbench（main[xiaosu] + sidebar.panellist）
       └─ /xiaosu/api/v1/*（同源） → Host Plugin 代理
            └─ Python 领域服务 FastAPI /api/v1（SQLite 本地 / PostgreSQL 生产）
                 ├─ 客户 / 需求澄清 / G0 基线
                 ├─ 匹配引擎 R1/R2/R3 + Playbook + 质量衡算 + 成本
                 ├─ 方案 / 证据 / HTML 报告 / G1/G2 / 反馈
                 ├─ 知识资产 / 检索 / 评测 / WeKnora 适配
                 ├─ 主数据 / 导入 JobRunner
                 └─ 配置 / 任务 / 通知 / 审计 / 记忆 / 助手
```

- DSH 是唯一 Agent 运行时与交互入口；领域服务不复制 Agent Loop，但提供四类「引导式 Agent」确定性角色（无模型密钥也可完成结构化流程），并注册 DSH 只读工具。
- 控制面与事实面分离：Client 不直连数据库/模型/WeKnora；领域 API 是唯一业务写入入口。
- 详细架构、技术规范与设计见 [docs/architecture.md](docs/architecture.md)、[docs/technical-spec.md](docs/technical-spec.md)、[设计规范/xiaoshu-ai-design.md](设计规范/xiaoshu-ai-design.md)。

## 4. 规范与文档

| 交付物 | 路径 |
|---|---|
| 已归档变更（proposal/design/tasks） | [openspec/changes/archive/2026-12-29-deliver-xiaosu-ai-workbench](openspec/changes/archive/2026-12-29-deliver-xiaosu-ai-workbench) |
| 9 个能力主规格（89 需求 / 251 场景） | [openspec/specs](openspec/specs) |
| 架构设计 | [docs/architecture.md](docs/architecture.md) |
| 技术规范（数据模型/API/规则/安全/测试） | [docs/technical-spec.md](docs/technical-spec.md) |
| 设计规范正文 / 令牌 / 证据 / 决策 | [设计规范/xiaoshu-ai-design.md](设计规范/xiaoshu-ai-design.md) · [design-tokens.json](设计规范/design-tokens.json) · [design-evidence.json](设计规范/design-evidence.json) · [design-decisions.json](设计规范/design-decisions.json) |
| 设计实现指南 | [docs/design/design-system.md](docs/design/design-system.md) |
| 演示脚本 | [docs/demo-guide.md](docs/demo-guide.md) |
| 验收与上线待办对照 | [docs/acceptance.md](docs/acceptance.md) |
| 运维手册 | [docs/operations/runbook.md](docs/operations/runbook.md) |
| OpenAPI | [docs/api/openapi.json](docs/api/openapi.json)（以运行中服务 `/openapi.json` 为准） |

验证规范：

```powershell
npm run validate:openspec   # 或 npx @fission-ai/openspec@2.4.2 validate --all --strict
```

## 5. 测试与检查

```powershell
# 后端（独立临时数据库与对象目录）
Set-Location services\domain
..\..\.venv\Scripts\python.exe -m pytest -q

# 前端构建与静态检查
Set-Location ..\..
npm run check:tokens
npm run build:client
npm run check:client

# 端到端验收冒烟（独立临时数据，70 项断言）
.\.venv\Scripts\python.exe scripts\acceptance-smoke.py

# 浏览器走查（需后端 127.0.0.1:8787 已启动；真实 client.js + 本地 harness）
node scripts\ui-harness.mjs      # 终端 A
node scripts\verify-ui.mjs       # 终端 B

# 全部本地回归（脚本自动探测 node/openspec，带本机回退路径；Windows PowerShell 5+ 即可）
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\check-all.ps1
```

**本次交付实测结果（2026-12-29）**：后端 **176 passed**；验收冒烟 **70/70**；浏览器走查 **19/19**、0 控制台/页面错误；设计令牌 370 变量 / 6 导航 / 129 引用；Client 构建产物约 811.9 KiB；OpenAPI 3.1.0 共 110 路径 / 129 操作；知识召回评测 30 用例 Recall@5=1.0、引用定位=1.0、P95≈21 ms（本地检索，WeKnora 未配置显式降级）；OpenSpec `validate --all --strict` 9/9 通过。

- 后端测试覆盖：客户/USCC/合并归档、需求澄清/G0、图片 QC/找品、R1/R2/R3、基体锁定、质量衡算、成本、证据、报告 XSS/令牌、G1/G2、反馈、导入去重/合规/异步/回执、知识版本/ACL/评测/降级、配置/密钥/审计/任务/助手、RBAC。
- **验证边界**：DSH 插件已安装（`applied`）、Host 只读工具已注册、`main[xiaosu]` 与 `sidebar.panellist` 已确认；但本次会话 CUA 访问 DSH 桌面应用授权超时，**未在真实 DSH 窗口内做页面视觉/逐页点击走查**，页面级验证使用真实 `client.js` + 真实后端 + 本地 harness，并在 [docs/acceptance.md](docs/acceptance.md) §1/§5 如实披露。真实 WeKnora/LLM/OCR/S3/Celery/IdP、真实试点数据量、压测与 UAT 均为后续项。

## 6. 生产化与边界

- 本地演示默认：`XIAOSU_DEMO_AUTH=1`、SQLite、本地对象目录、引导式 Agent、本地检索/颜色结构找品。**生产必须关闭演示身份**，由受信网关/OIDC 注入身份（`XIAOSU_DEMO_AUTH=0`）。
- PostgreSQL：`DATABASE_URL=postgresql+psycopg://...`，用 Alembic `alembic upgrade head` 迁移；Docker 参考编排见 [infra/docker-compose.yml](infra/docker-compose.yml) 与 [infra/Dockerfile.domain](infra/Dockerfile.domain)。
- WeKnora：通过环境变量或系统配置接入；未配置/不可用/空索引时显式降级到本地证据与结构化数据，**不会伪造检索结果**。适配层与 Mock 契约测试已包含；真实实例连通性需在部署环境补验。
- 模型：未配置 LLM 时使用受引导确定性角色；配置网关后可增强语言生成，但仍由服务端校验数值/引用/门禁。真实 VLM/Embedding/OCR 为后续增强。
- 对象存储/队列：本地目录与进程内 JobRunner 满足演示与验收；S3/MinIO 适配、Celery+Redis Worker 作为生产化切换项，当前 Compose 提供 PostgreSQL/Redis 基础，不宣称已完成真实 S3/Celery 联调。
- 不支持：产线 PLC/DCS 控制、自动下单、CAD/结构仿真、FTO 法律意见、未审核外部内容自动发布；首版不引入图数据库/训练平台。
- 详细限制与未验证项见 [docs/acceptance.md](docs/acceptance.md)。
- 已知 P1 差异（上线前需处理）：服务端成本/配方字段级脱敏未强制（当前仅前端掩码）、客户转移审批缺“通过后应用”端点、USCC 缺数据库部分唯一索引、质量角色 G0 权限矩阵待对齐、R1 演示候选仅 1 款；详见验收报告 §5。
- CI 工作流以 [ci/github-actions-ci.yml](ci/github-actions-ci.yml) 模板交付（本地同等步骤已通过 `scripts/check-all.ps1`）。**当前推送凭据缺少 GitHub `workflow` 权限，未直接放置 `.github/workflows/ci.yml`，Actions 尚未真实运行**；启用步骤见 [ci/README.md](ci/README.md)。

## 7. 仓库结构

```text
openspec/                     OpenSpec 主规格与归档变更
设计规范/                     设计令牌、设计规范、证据、决策
docs/                         架构/技术/设计/演示/验收/运维/API
plugins/xiaosu-workbench/     DSH Host/Client 插件（@local/xiaosu-workbench）
services/domain/              Python FastAPI 领域服务 + Alembic + pytest
data/demo/                    演示知识文档与 30 条召回评测用例
infra/                        Dockerfile / docker-compose
scripts/                      构建、令牌生成、校验、启动脚本
tests/                        跨组件/验收脚本（如有）
ci/github-actions-ci.yml      CI 工作流模板（启用方式见 ci/README.md）
```

## 8. 提交与协作

- 仓库：<https://github.com/keeliu/xiaosu>（main 分支）
- 规范先于实现：[openspec/changes/archive/2026-12-29-deliver-xiaosu-ai-workbench](openspec/changes/archive/2026-12-29-deliver-xiaosu-ai-workbench) 记录了完整提案、能力契约、技术设计、任务清单与验证要求；主规格位于 [openspec/specs](openspec/specs)；实现与验收结果见 [docs/acceptance.md](docs/acceptance.md)。
- 本仓库使用 MIT License；演示数据与第三方名称/牌号无关，均为虚构。
