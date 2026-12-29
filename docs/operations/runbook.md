# 小塑 AI 运行手册（Runbook）

> 版本：v5.0 实现基线 · 2026-12-29  
> 适用：本地演示 / 单机验收环境；生产化切换项在文末明确标注。所有命令以仓库根目录 `D:\workbuddy\xiaosu` 为例。

## 1. 进程与端口

| 组件 | 本地演示 | 生产目标 |
|---|---|---|
| DSH（Desktop/Web） | 用户已登录的 DSH；Web GUI 由运行环境给出 | 企业部署的 DSH + 小塑 Bundle |
| 小塑 Host/Client 插件 | DSH Profile 中安装 `plugins/xiaosu-workbench`；Host 代理 `/xiaosu` | 同左，随 Profile 发布/回滚 |
| 领域服务 | `uvicorn app.main:app --host 127.0.0.1 --port 8787` | 容器/托管实例，HTTPS/mTLS 内网 |
| 数据库 | SQLite `data/runtime/xiaosu.db` | PostgreSQL 16+（`DATABASE_URL`） |
| 对象存储 | 本地目录 `data/runtime/objects` | S3/MinIO（生产化切换项） |
| 异步任务 | 进程内线程（`XIAOSU_JOB_BACKEND=thread`） | Celery Worker + Redis 7（生产化切换项） |

默认只监听 `127.0.0.1:8787`；不要直接暴露到公网。DSH 插件由 Host 同源代理调用，不要求额外 CORS。

## 2. 启动与停止（本地）

```powershell
# 首次：安装依赖与构建 Client
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r services\domain\requirements.txt
npm install
npm run build

# 启动后端（首次自动 seed 演示数据）
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\run-domain.ps1
# 或：
$env:PYTHONPATH="services/domain"; $env:XIAOSU_SEED_DEMO="1"; Set-Location services\domain
..\..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8787

# 健康检查
Invoke-RestMethod http://127.0.0.1:8787/healthz
Invoke-RestMethod http://127.0.0.1:8787/readyz
```

停止：在运行终端 `Ctrl+C`；后台运行时应按进程/PID 优雅终止。SQLite WAL 文件会随连接释放合并。

**重置演示数据**：停止领域服务 → 删除 `data/runtime/`（仅演示数据，先确认路径）→ 重新启动。生产禁止执行此操作；演示数据与生产数据必须使用独立数据目录/数据库/租户。

## 3. DSH 插件安装/更新/卸载

1. 先启动领域服务（默认 `http://127.0.0.1:8787`；如改端口，在 DSH 环境设置 `XIAOSU_API_URL`）。
2. 在 DSH 插件管理中选择本地目录 `plugins/xiaosu-workbench` 安装；或由平台执行 `install_bundle`。安装后应出现 `main[xiaosu]` 与 `sidebar.panellist`。
3. 打开工作台，检查首页、六模块导航、数据加载。
4. 更新：修改 `client/src` 后执行 `npm run build`，重新启用插件/刷新 DSH 页面；Host 文件变更由 DSH 重载机制处理（必要时重启 DSH）。`engines.dsh` 限制在 `^0.4.0-rc.1`，宿主升级后需重新验证。
5. 卸载/回滚：在插件管理停用/移除；回滚到上一版 Bundle 与上一版 Client 构建产物；业务数据与报告不随插件卸载删除，旧报告仍可通过其访问令牌只读打开（需领域服务可用）。

## 4. 数据库迁移（Alembic）

```powershell
Set-Location services\domain
$env:PYTHONPATH="."
$env:DATABASE_URL="postgresql+psycopg://xiaosu:***@db-host:5432/xiaosu"   # 或 sqlite:///...
..\..\.venv\Scripts\python.exe -m alembic upgrade head
..\..\.venv\Scripts\python.exe -m alembic current
```

- 迁移脚本位于 `services/domain/migrations/versions/`；当前初始迁移 `4b9ff3cb1dbc_initial_schema.py`。
- 生产禁用运行时自动建表：`XIAOSU_AUTO_MIGRATE=0`；升级前做数据库备份并保存迁移版本/回滚点；迁移只做向前兼容，回滚依赖备份恢复与回退包。
- 应用启动 `init_db()` 在开发/测试可在 `XIAOSU_AUTO_MIGRATE=1` 时 `create_all`（仅便利，不替代迁移）。

## 5. 备份与恢复

### 5.1 本地演示（SQLite + 本地对象）

1. 停止写入（停止领域服务），复制整个 `data/runtime/` 到备份目录（包含 SQLite、对象、`secret.key`）；如启用 WAL，确保先停服务或使用 SQLite 在线备份。
2. 恢复：停止服务，将备份目录还原到相同 `XIAOSU_DATA_DIR`，确认 `secret.key` 与数据库匹配（否则已加密配置/令牌不可解）；启动并检查 `/readyz`、关键页面。
3. 注意：`secret.key` 是密钥材料，备份需加密保存，不提交仓库。

### 5.2 生产目标

- PostgreSQL：定时全量备份 + WAL/增量归档；对象存储：启用版本管理与服务端加密并做跨区/异地副本；配置/密钥：密钥管理系统与加密备份。
- 首期建议目标（最终由组织确认）：RPO ≤ 24h、RTO ≤ 4h；上线前至少完成一次恢复演练并记录到 `docs/acceptance.md`。
- 恢复后检查：迁移版本一致、审计可查、报告/证据快照可用、任务队列可重试、WeKnora 映射可按 `asset_key@version` 重建。
- 审计与历史版本：不应删除封存报告、已发布知识/配方/物性版本；过期/退役只改变可召回状态并保留历史引用。

## 6. 密钥与配置

- `XIAOSU_SECRET_KEY`：本地可自动生成 `data/runtime/secret.key`；生产必须由密钥管理/环境注入，不落仓库/镜像。轮换时需评估已加密连接密钥与报告访问令牌；建议在维护窗口重新保存连接密钥并重新生成报告访问链接。
- WeKnora/模型密钥：优先环境变量；也可在系统配置页写入（服务端 Fernet 加密，接口只返回掩码）。读取顺序由适配层决定（DB 配置优先或环境变量兜底），切换后务必执行“测试连接”并查看最后测试状态。
- 连接测试失败时：保留旧有效配置与降级能力；WeKnora 不可用不阻断 R1/R2 结构化主流程，但页面/检索必须显示降级原因，不能伪造检索结果。
- 普通用户不应看到系统配置入口；服务端对所有配置 API 再次校验 admin。

## 7. 定时任务、导入与重试

- 定时任务：`scheduled_jobs` 配置 cron/时区；系统配置页可启停、预览下次运行、手工“立即执行”；`task_runs` 为追加式运行日志；失败任务支持重试（新 run，attempt+1）；超限可标死信。
- 任务处理器（首批）：物性/产品/知识到期扫描、知识复审提醒、WeKnora 增量同步（未配置时显式跳过）、产品增量导入/专利法律状态刷新（未配置外部源时告警）、任务重试/死信清理。
- 导入任务：`import_jobs/import_rows` 记录进度、统计、行级错误；支持按任务 ID 恢复、暂停/恢复/取消/重试；回执下载错误/重复/成功/待确认行。大文件阈值默认 500 行且 5MB（可配置；当前常量/默认配置为准）。
- 失败排查：按任务 ID 查询 `/api/v1/imports/{id}` 与 `/api/v1/tasks/{id}`；查看 `error_code/error_message`、行级 `error_column`、以及 `audit_events` 的 trace_id。
- 重试幂等：写接口携带 `Idempotency-Key`；任务重试创建新运行/新任务，不覆盖历史记录；失败批次不覆盖已发布数据。

## 8. 可观测性与故障排查

- 每个响应带 `X-Trace-Id`；错误体为 RFC 9457 Problem Details，包含 `code/message/detail/retryable/trace_id`。报障时提供 trace_id 与时间。
- 健康端点：`/healthz`（存活/版本/模式）、`/readyz`（DB/存储/任务/WeKnora/LLM 配置与降级）；`/xiaosu/health` 通过 Host 代理访问。
- 常见问题：
  - **页面显示“领域服务暂不可用”**：确认 `http://127.0.0.1:8787/healthz` 可访问，Host 的 `XIAOSU_API_URL` 指向正确；查看后端终端日志。
  - **插件入口未出现/页面空白**：确认 Bundle 已启用、`client/client.js` 已构建且 id 与 package name 一致；查看 DSH 日志是否 `slot entry crashed`；确认 `engines.dsh` 与宿主版本兼容；必要时重新启用插件/刷新页面。
  - **401/403**：演示模式检查头像菜单当前用户；生产检查网关注入的身份头与用户映射；403 会写审计（`security.access_denied`）。
  - **USCC 重复/校验失败**：校验 18 位、字符集与校验位；重复时按提示打开已有客户或合并流程；并发提交由服务端唯一性校验处理。
  - **R3 无法生成**：确认无 R1/R2 可用路线后，页面提示“授权库外探索”；授权后重试。若仍无证据，显示 No-go/证据不足，而非伪造方案。
  - **报告打不开/密钥失效**：报告使用 `access_key` 路径令牌；确认领域服务可用、方案版本/令牌匹配；证据不可达时打开本地快照页；重新生成方案/报告会获得新令牌。
  - **WeKnora 未配置**：知识页/检索会显示 `local_only`/降级原因；这是预期行为。配置后测试连接并重试同步。
  - **导入任务卡住**：查看 `job.status`；若为 paused 则恢复；若进程重启，worker 线程可能丢失，调用重试会创建新任务；生产应切换 Celery/Worker 并由调度器恢复。
  - **前端 404/旧代码**：重新 `npm run build`，确认插件重新加载/刷新页面；检查浏览器控制台与 DSH 插件日志。
- 日志：后端日志默认 INFO 到 stderr；不记录密钥、Token 或完整保密配方；生产接入 OpenTelemetry/Prometheus/Grafana 或企业 APM。

## 9. 生产化切换清单（与 docs/acceptance.md 对应）

1. 设置 `XIAOSU_ENV=production`、`XIAOSU_AUTO_MIGRATE=0`、`XIAOSU_SEED_DEMO=0`、`XIAOSU_DEMO_AUTH=0`、`XIAOSU_DEMO_MODE=0`。
2. 切换 `DATABASE_URL` 到 PostgreSQL，执行 Alembic 迁移；启用数据库 TLS、最小权限账号、备份与 RLS 策略（RLS 需按组织规范补充迁移/策略）。
3. 接入企业 IdP/网关：注入可信用户身份；停用演示用户切换；配置租户/角色同步与审计。
4. 对象存储切换 S3/MinIO（**当前代码仅实现本地对象存储适配，S3 适配是待完成项**）；迁移对象 URI 映射；启用版本/加密生命周期。
5. 队列/Worker：切换 Celery+Redis（**当前代码使用进程内 JobRunner，Celery 为待完成项**）；配置 Beat 调度、死信、监控与重试。
6. 接入真实 WeKnora：配置地址/知识库 ID/API Key（服务端密钥），测试连接与检索；按部署实例 OpenAPI 校正适配路径；执行召回评测与引用定位抽检。
7. 配置模型网关（可选）：文本/视觉/Embedding/Rerank；未配置时保持引导式模式并明确标注。
8. 安全与合规：HTTPS/mTLS、WAF/限流、依赖与镜像扫描、渗透测试、备份恢复演练、密钥轮换、审计留存、值班与回滚预案。
9. 灰度与验收：按 PRD 第 8 章 D/K/S/T 项逐项签认，记录于 `docs/acceptance.md`；未通过项不得对外宣称上线。

## 10. 回滚

- 插件：回退到上一版 Bundle 与 `client/client.js`；DSH 配置/Profile 的回滚按平台流程执行。
- 代码：回退提交并重新安装；数据库不自动回滚，迁移需以备份恢复或向前兼容脚本处理。
- 数据：不删除已封存报告、已发布知识/配方/物性版本；必要时通过退役/撤回/新版本处理，保留审计与影响范围。
- 任务：失败/取消任务可重试/取消；旧任务日志与回执保留，不静默覆盖。
