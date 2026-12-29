# @local/xiaosu-workbench

小塑 AI 工作台的 DSH Profile Bundle（Host + Client）。Host 负责 `/xiaosu` 同源代理、只读 DSH 工具与系统提示词段；Client 负责 `main` 主面板与侧栏入口。本包不包含业务数据库、模型密钥或写接口，业务事实全部由 Python 领域服务持有。

- 包名：`@local/xiaosu-workbench`，版本 `0.1.0`，私有、ESM。
- 兼容的 DSH：`engines.dsh = "^0.4.0-rc.1"`（已用运行中的 `0.4.0-rc.1` 核对 Host API）。
- 运行时零依赖；React 由 DSH 浏览器模块表提供，不打包第二份 React，也不引用宿主 UI 组件包。
- 用户使用说明见 `docs/DETAIL.md`（同时由 locale `meta.detail` 指向，显示在插件详情页）。

## 1. 目录结构

| 路径 | 说明 |
|---|---|
| `package.json` | Bundle manifest：exports、files、`dsh.bundle.patch`、`dsh.client`、`engines.dsh`。 |
| `index.js` | Host 插件：`/xiaosu` 代理、四个只读工具、系统提示词段。 |
| `cordis.patch.yml` | Loader 补丁：插入 `xiaosu-workbench` 行，名称为 `@local/xiaosu-workbench`。 |
| `locale/zh.json`、`locale/en.json` | 插件标题、描述、详情路径与 UI 文案；`meta.detail` 指向 `docs/DETAIL.md`。 |
| `icon.svg` | 原创几何图标（品牌黑/绿/蓝的层叠树脂立方体），viewBox 64×64，无外部资源。 |
| `docs/DETAIL.md` | 面向用户的使用指南。 |
| `client/src/**` | Client 源码（由 Client 负责人维护；本包 README 不修改其内容）。 |
| `client/client.js` | 根目录 `npm run build:client` 生成的单文件 loader 产物；不要手改。 |

## 2. 构建 Client

在仓库根目录执行（需要根目录 `npm install` 安装 esbuild）：

```powershell
npm install
npm run build:client    # esbuild 打包 client/src/main.jsx -> client/client.js（external: react）
npm run check:client    # 校验 loader id、无宿主 UI 包引用、无第二份 React、令牌/旧色值
```

构建产物 `client/client.js` 是 `window.__ModuleLoader__.load({ id: '@local/xiaosu-workbench', ... })`，其 `id` 必须与包名一致；`check-client.mjs` 会检查 `exports['./client']`、`main[xiaosu]`、`sidebar.panellist` 与 manifest 字段。修改 Client 源码后重新运行构建；Host 的 `index.js` 变更无需构建。

> 本包 `files` 已包含 `client/client.js` 与 `client/src`；本地目录安装不经过 `npm pack` 过滤，实际加载的是目录内文件，因此安装前务必确认 `client/client.js` 已生成且为最新。

## 3. 安装与卸载（由平台/用户执行；开发脚本不要代为修改 profile）

1. 先启动领域服务（默认 `http://127.0.0.1:8787`），确认 `/healthz`、`/readyz` 正常。
2. 在 DSH 的 **Plugins / 插件管理 → Add plugin → 本地目录** 选择本目录（`plugins/xiaosu-workbench`）；或由平台调用 `plugin_manager install_bundle`，目标为该目录的绝对路径。
3. 确认插件启用并加载成功；侧栏应出现“小塑 AI”，点击进入工作台。
4. 卸载/停用使用 DSH 插件管理；不要手工编辑 profile 的 `package.json`、`cordis.patch.yml` 或向 profile 目录执行 `pnpm`。

Host 与 Client 共用同一行 `xiaosu-workbench`；`dsh.client` 声明 `platform: "web"`、`immediately: true` 并注入 `@deepseek-ai/dsh-client-ui-slots` 与 `@deepseek-ai/dsh-client-locale`。

## 4. 环境变量（在启动 DSH 的进程环境中设置）

| 变量 | 默认值 | 作用 |
|---|---|---|
| `XIAOSU_API_URL` | `http://127.0.0.1:8787` | 领域服务基地址。Host 代理与工具都使用它；只接受 `http`/`https`，无效值回退默认地址。末尾斜杠会被去掉。 |
| `XIAOSU_SERVICE_TOKEN` | 空 | 若非空，Host 为代理请求与工具请求附加 `X-Xiaosu-Service-Token`。必须与领域服务的 `XIAOSU_SERVICE_TOKEN` 一致；令牌只在 Host 进程内使用，不下发浏览器、不写入日志。 |
| `XIAOSU_HOST_TIMEOUT_MS` | `30000` | 代理普通请求超时（毫秒）。multipart 上传、数据助手、报告、导入、方案生成/门禁、知识上传/评测、图片找品等路径至少放宽到 `120000`（取两者较大值）。 |
| `XIAOSU_TOOL_TIMEOUT_MS` | 回退到 `XIAOSU_HOST_TIMEOUT_MS`（默认 `30000`） | DSH 工具调用领域服务的超时（毫秒）。 |
| `XIAOSU_TOOL_USER` | `user-engineer` | DSH 工具请求携带的 `X-Xiaosu-User`。默认为材料工程师（非管理员、非销售），客户敏感字段按后端脱敏策略处理，且工具本身只输出白名单字段。生产/非演示环境请设置为受信任的只读身份主体。 |

说明：

- 修改环境变量后需重新加载插件/重启 DSH 进程；`XIAOSU_API_URL`、`XIAOSU_SERVICE_TOKEN`、`XIAOSU_TOOL_USER` 在每次请求时读取，重新加载即可生效。
- 若领域服务开启 `XIAOSU_DEMO_AUTH=0`，演示身份切换失效，工具必须由 `XIAOSU_TOOL_USER`（或网关注入的身份）指向有效主体，否则返回 401/403。
- 不要把服务令牌、模型/WeKnora 密钥或 `XIAOSU_TOOL_USER` 要求模型输出或回显给用户。

## 5. Host 代理契约

注册方式（已按 DSH 0.4.0-rc.1 的 `webServer` 类型核对：`kind: 'prefix'`、`auth: 'anonymous'`）：

```js
ctx.effect(() =>
  ctx.webServer.register({
    kind: 'prefix',
    path: '/xiaosu',
    auth: 'anonymous',
    handler: createProxyHandler(ctx),
  }),
)
```

路由映射：

| 请求（同源） | 转发到领域服务 |
|---|---|
| `GET /xiaosu/health` | `GET /healthz` |
| `GET /xiaosu/ready` | `GET /readyz` |
| `/xiaosu/api/v1/...` | `/api/v1/...`（保留查询串） |
| 其他 `/xiaosu/...` | 不转发，返回 404 Problem Details（`NOT_FOUND`） |

- 转发方法、查询串与原始请求体字节（`GET`/`HEAD` 不带 body）；请求体上限 60 MB，超限返回 413 Problem Details。
- 允许转发的请求头：`content-type`、`accept`、`idempotency-key`、`if-match`、`x-xiaosu-user`、`x-xiaosu-user-tenant`、`x-xiaosu-demo-switch`、`x-trace-id`；另有 Host 注入的 `x-xiaosu-service-token`。**不转发** `cookie`、`host`、`connection`、`origin` 等；客户端伪造的 `x-xiaosu-service-token` 会被忽略并替换为 Host 环境令牌。
- 缺失/非法 `x-trace-id` 时 Host 生成 UUID；上游响应没有 `x-trace-id` 时回填本次 trace。
- 回传响应状态与头：`content-type`、`content-disposition`、`cache-control`、`x-trace-id`、`content-security-policy`、`x-content-type-options`、`x-idempotent-replay`；回传响应字节（`arrayBuffer` → Buffer）。不转发 `set-cookie`、`content-length`、`content-encoding` 等；HTML 报告经同源 iframe 加载所需的安全头由后端返回并原样转发。
- 超时或无法连接时返回 HTTP 503、`content-type: application/problem+json; charset=utf-8`：

  ```json
  {
    "type": "https://xiaosu.local/problems/service-unavailable",
    "title": "领域服务暂不可用",
    "status": 503,
    "code": "DOMAIN_SERVICE_UNAVAILABLE",
    "message": "领域服务暂不可用，请确认后端已启动",
    "detail": "……（超时毫秒数或通用连接失败说明，不含内部栈/密钥）",
    "retryable": true,
    "trace_id": "……",
    "errors": []
  }
  ```

- 错误日志只记录方法、后端路径（不含查询串）、trace 与错误类别；不打印请求体、令牌或上游响应。客户端中断会中止上游请求且不写响应。
- 404/413 同样使用 Problem Details 形状（`type` 分别为 `.../not-found`、`.../payload-too-large`）。

## 6. DSH 工具（只读）

通过 `ctx.tools.register()` 全局注册（若 `tools` 服务稍后加载，使用 `ctx.inject(['tools'], ...)`）。每个工具包含 `name`、`description`、`parameters`、`output.schema`、`output.render`、`execute(args, exec)`；`exec.signal` 与超时信号合并，超时/网络/HTTP 错误均抛出带状态码、错误码与 trace 的明确错误。工具结果只含声明的字段，不回传密钥、内部栈或私有思维链。

| 工具 | 领域端点 | 参数 | 返回摘要 |
|---|---|---|---|
| `xiaosu_dashboard` | `POST /api/v1/assistant/query`，body `{query}` | `query?`、`intent?`（`customers`/`requirements`/`pending`/`overview`）；空则默认问“客户数、进行中需求、待确认事项” | `answer`、`table`（行对象数组）、`links`（`{label,href}`，拒绝 `javascript:`/`data:` 等）、`caliber`、`time_window`、`mode`、`degraded`、`notes`、`trace_id`。 |
| `xiaosu_lookup` | `GET /api/v1/customers`、`/requirements`、`/products`、`/knowledge/assets` 及 `/{id}` | `scope`（必填：`customers`/`requirements`/`products`/`knowledge`）、`query?`、`id?`、`limit?`（1–50，默认 10） | 白名单字段记录：`id`、`code`、名称/标题、状态、行业/地区/负责人、产品分类/版本、知识类型/密级/有效期等；客户仅返回计数与安全字段，**绝不返回**手机号、USCC、邮箱、联系人姓名或联系人明细。 |
| `xiaosu_scheme` | `GET /api/v1/schemes/{scheme_id}`；`GET /api/v1/requirements/{id}/versions`；`POST /api/v1/requirements/{id}/matches`（body `{}`） | `action`（必填：`get`/`versions`/`matches`）、`scheme_id?`、`requirement_id?` | `candidates[]`（名称、路线、匹配分、可信度、证据数、未验证缺口）、`route`、`status`、`version_no`、`gates{g1,g2}`、`report{available,url,title,status}`、`versions[]`、`notes[]`、`disclaimer`、`trace_id`。`matches` 只做确定性预览，不落方案版本。 |
| `xiaosu_knowledge_search` | `GET /api/v1/knowledge/search` | `query`（必填）、`top_k?`（1–20，默认 5） | `results[]`（`rank`、`asset_id`、`title`、`version`、`locator`、`score`、`source`、`snippet`）、`engine`、`degraded`、`reason`、`total`、`notes[]`、`trace_id`。 |

只读边界：

- 工具不会调用任何写接口，也不提供 G0/G1/G2、封存、方案生成、知识发布/退役/回滚、导入提交、客户/需求编辑等 action；这些只能由用户在工作台 UI 中完成。
- `xiaosu_scheme(action="matches")` 是服务端确定性匹配预览，可能写审计/运行记录，但不创建方案版本、不生成报告、不改变门禁状态。
- 默认工具用户为 `user-engineer`（`XIAOSU_TOOL_USER` 可覆盖）。这是演示身份方案；生产环境请以受信任只读主体运行工具，并由领域服务继续做 RBAC 与字段脱敏。
- 工具输出中的未验证缺口、`degraded`、模式与免责声明必须如实转述；后端返回结构如与预期不同，`normalize*` 函数会尽量兼容并在缺失时给出说明，不会伪造字段。

系统提示词段：通过 `ctx.systemPrompt.section({ name: 'xiaosu:workbench', order: 1300, text: SYSTEM_PROMPT, interpolate: false })` 注入，说明六模块、只读工具、G0/G1/G2 人工门禁、R1/R2/R3 约束与降级诚实性；`systemPrompt` 不可用时插件仍可加载，服务稍后出现时通过 `ctx.inject(['systemPrompt'], ...)` 补注册。

## 7. 验证方法

```powershell
# Host 语法与 manifest/locale JSON
node --check plugins/xiaosu-workbench/index.js
node -e "const fs=require('fs'); for (const f of ['plugins/xiaosu-workbench/package.json','plugins/xiaosu-workbench/locale/zh.json','plugins/xiaosu-workbench/locale/en.json']) { JSON.parse(fs.readFileSync(f,'utf8')); console.log('OK', f) }"

# Client 构建与静态检查（需要根目录 npm install 与 Client 源码）
npm run build:client
npm run check:client
```

- `cordis.patch.yml` 为简单 YAML：`- insert: [ { id: xiaosu-workbench, name: '@local/xiaosu-workbench' } ]`；安装时由 DSH 解析校验。
- 集成验证（由平台/负责人执行）：DSH 插件管理添加本地目录 → 侧栏出现入口 → 打开主面板 → `/xiaosu/health` 经代理可达 → 会话中工具列表出现四个 `xiaosu_*` 工具 → 停掉后端验证 503 降级 → 验证工具只读与客户脱敏。
- 本次 Host 交付已用临时脚本（不在仓库内）对模拟 `ctx` 与模拟上游做了冒烟：代理头白名单/响应头过滤/404/413/503、trace、服务令牌注入，四个工具的输入输出与渲染、客户脱敏、G1/G2 与缺口/免责声明、`ctx.inject` 延迟注册。真实 DSH 安装、真实后端联调与页面走查由负责人完成。

## 8. 已知集成注意点与风险

1. **Client 产物未由 Host 负责人构建**：`client/src` 与 `client/client.js` 由 Client 负责人产出；安装前需执行根目录 `npm run build:client`。`package.json` 的 `exports/./client` 已指向 `./client/client.js`。
2. **后端响应结构以实际实现为准**：工具按 `docs/technical-spec.md` 的路由契约调用，并对常见的列表/详情/方案/检索包裹结构做防御式归一化；字段名变化时请优先调整 `index.js` 中的 `normalize*`/`build*Record` 函数。当前兼容策略：列表查询同时发送 `q` 与 `search`（客户列表用 `search`，产品列表用 `q`）；知识检索同时发送 `q` 与 `query` 作为别名。若后端确定唯一参数名，可收敛为一处。
3. **工具默认身份与生产模式**：`XIAOSU_TOOL_USER` 默认 `user-engineer` 仅适用于演示模式（`XIAOSU_DEMO_AUTH=1`）。生产关闭演示身份后，请配置可信身份或服务网关断言，并确认 `XIAOSU_SERVICE_TOKEN` 一致。
4. **写操作/审批不在工具中**：如需让 Agent 代执行写操作，必须另行评审并复用服务层与人工确认机制；当前故意不实现，避免越过 G0/G1/G2 与 RBAC。
5. **超时策略**：普通请求 30s；数据助手、multipart、报告、导入、方案/门禁、知识资产/评测、图片找品至少 120s。若上游更慢，可通过 `XIAOSU_HOST_TIMEOUT_MS` 调高基础超时（长操作取 `max(基础, 120000)`）。工具侧 `xiaosu_dashboard` 单独享有至少 60s 的 fetch 预算（与 Client 的 60s 对齐、工具总超时 75s），其余工具默认使用 `XIAOSU_TOOL_TIMEOUT_MS`/`XIAOSU_HOST_TIMEOUT_MS`（30s）。
6. **报告 URL 归一化**：后端返回的 `/api/v1/reports/...` 链接在工具输出中会改写为 `/xiaosu/api/v1/reports/...`，便于在 DSH 同源环境打开；外部 `http(s)` 链接保留，`javascript:`/`data:` 等被丢弃。
7. **不转发 Cookie**：`/xiaosu` 为匿名代理路由，认证与授权由领域服务 RBAC、演示身份头与服务令牌承担；若未来改用 Cookie 会话，需要重新评审代理的头策略。
