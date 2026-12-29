# Proposal

## Why

塑料件选材与配方工艺决策依赖分散的产品物性、配方、工艺、法规和文献证据；仅凭一句话或一张照片直接生成配方，容易把部分满足写成全部满足、把检索片段写成事实，甚至跨基体拼凑方案。本变更把 PRD v5.0 的“先澄清、产品库优先、同基体优化、证据先行、反馈分诊”落成一个可运行、可追溯、可审计的 DSH 插件工作台，并以 OpenSpec 规格作为实现和验收的单一契约。

当前仓库只有初始 README 与 LICENSE，没有规范、代码或可验证入口；本次从零交付规范文档、DSH Host/Client 插件、Python 领域服务、演示数据、测试与部署说明，代码统一提交到 `keeliu/xiaosu`。

## What Changes

- 新增 OpenSpec 规范体系：1 个变更提案、9 个能力规格、整体技术设计与任务拆解；以 `design.md` 和 `docs/` 记录架构、技术规范、数据模型、接口契约、部署与验收基线，以 `设计规范/` 记录唯一设计令牌来源和设计决策。
- 新增小塑 AI 工作台 DSH Profile Bundle：Host 插件提供同源 API 代理、工具注册与健康检查；Client 插件注册 `main` 面板与 `sidebar.panellist` 入口，在 DSH Web GUI 中提供顶部六模块（首页、客户管理、需求及方案管理、知识库管理、基础资料、系统配置）。
- 新增 Python FastAPI 领域服务（模块化单体）：客户与联系人、需求澄清与 G0 基线、产品/物性/配方/工艺/知识资产、确定性匹配与三档路由、同基体优化与质量衡算、证据引用与 HTML 报告、反馈分诊与版本迭代、导入任务、召回评测、RBAC、审计、系统配置与只读数据助手。
- 新增演示数据与可重复初始化的数据层：基于 PRD 洗衣机门锁支架场景的客户、需求、基线、候选、配方、工艺窗口、证据与报告，同时提供 R1/R2/R3 分支样本；演示数据与生产数据以标志位和独立数据目录隔离。
- 新增验证体系：Python 单元/属性/契约/API 测试，前端构建与静态校验，OpenSpec 严格校验，关键流程端到端走查与可访问性检查；增加 Docker Compose、环境变量样例、CI 与运维手册。
- 明确不做的边界：不控制产线 PLC/DCS，不自动向供应商下单，不替代工程审批、法规认证或实验室验证，不提供 FTO 法律意见，不把未经审核的外部内容发布为知识。首版不引入图数据库和独立训练平台。

## Capabilities

### New Capabilities

- `customer-management`: 客户档案、联系人、跟进记录、统一社会信用代码校验与重复处理、合并/转移/归档、对话与截图录入草稿的确认后写入。
- `requirement-clarification`: 需求接收与对话澄清、物性表驱动的字段与条件校验、图片质控与以图找品候选、G0 需求基线冻结与版本管理。
- `product-matching-optimization`: 产品库优先匹配、R1/R2/R3 路由、基体锁定的同基体优化、质量分数与工艺窗口校核、成本区间与证据缺口。
- `scheme-evidence-reporting`: 方案候选与证据引用、G1 方向确认与 G2 工程复核、封存与版本、HTML 报告打开/下载、反馈分诊与重算版本。
- `knowledge-management`: 五类知识资产与支撑文献的接入、版本/审核/发布/退役、WeKnora 适配与降级、混合检索证据包、召回评测与过期复审。
- `structured-master-data`: 产品库、物性表、配方库、工艺说明、专利/标准/文献的结构化维护，以及 Excel/CSV 批量导入、去重、合规校验、异步进度与回执。
- `workbench-experience`: DSH 内的六模块顶部导航与页面模板、首页快捷入口、对话与报告预览、设计令牌与组件状态、URL 可恢复状态和无障碍/响应式验收。
- `platform-governance`: 身份与 RBAC、数据范围与字段脱敏、系统配置与密钥掩码、定时任务与通知、审计、记忆、只读数据助手、API 契约与幂等/版本并发控制、健康与运维基线。
- `agent-orchestration`: DSH 受控编排下的需求澄清、匹配优化、证据审查、反馈分诊四类专业角色，工具/Skill/运行账本、状态机门禁、结构化草稿边界与模型降级。

### Modified Capabilities

无。当前项目没有已归档的主规格。

## Impact

- 规范：`openspec/`、`设计规范/`、`docs/`。
- 应用：`plugins/xiaosu-workbench/`（DSH Host/Client Bundle）、`services/domain/`（Python 领域服务）、`data/`（演示与初始化数据）、`infra/`（Docker Compose 与部署配置）。
- 测试与工具：`tests/`、`scripts/`、`.github/workflows/`、根 `package.json`/`pyproject.toml` 或等价脚本入口。
- 外部依赖：DSH 0.4.x Host/Client API、Python 3.12、FastAPI、SQLAlchemy、Alembic、PostgreSQL 16+（开发可用 SQLite）、可选 Redis/Celery、S3/MinIO、WeKnora REST。WeKnora 与外部检索在未配置或不可用时按规格显式降级，不阻塞 R1/R2 结构化主流程。
- 数据与安全：本变更仅使用演示/脱敏数据；真实部署密钥只存服务端密钥管理，前端只显示掩码，所有写操作留审计。
