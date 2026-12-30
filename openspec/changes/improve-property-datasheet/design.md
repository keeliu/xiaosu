## Context

参考页面为普拉司网物性表详情（`https://www.plasway.com/datasheet/detail/450EDD8DFB26CF510382E6CA86F48DA3`，PC HOPELEX PC-1100 韩国乐天化学）：顶部是产品基本信息与典型应用/特性/等级，主体是固定五列、按“物理性能 / 机械性能 / 光学性能 / 热性能 / 电气性能”分组的表格；同属性多条件（如热变形温度 1.8 MPa 与 0.45 MPa）共用属性名占多行。小塑当前物性表 tab 是记录列表（65 条/4 页），字段齐全但没有产品视图、分类和中文条件呈现。

小塑已有可复用的数据与规则：产品与物性按“草稿 → 待审 → 发布 → 退役”管理，物性五元组为属性、测试条件、测试方法、数值或等级、单位，记录带 `value_type`（typical/guaranteed/measured）。物性记录本身不保存性能类别，分类属于展示字典，应放在服务端读模型，不改表结构，也不影响录入、审批与匹配逻辑。

## Goals / Non-Goals

**Goals**

- 以只读接口提供“已发布有效产品”的物性表目录与单产品分组物性表。
- 物性表 tab 默认呈现产品级阅读视图，信息层级贴近参考页，同时保留小塑的设计 token、演示数据声明与管理入口。
- 所有物性数据继续以五元组与原始精度呈现，条件/标准缺失时明确说明，不跨条件比较。

**Non-Goals**

- 不新增价格、历史价格、供应、替代型号、认证上传或 TDS 文件下载。
- 不改变数据库表结构、物性录入校验、审批门禁、搜索/方案匹配逻辑。
- 不将分类元数据持久化为可配置项；本次为固定的展示字典。

## Decisions

### 1. 新增独立只读读模型与路由，而不是扩展记录列表

- 复用 `masterdata` 域的 ORM 模型，在服务层新增目录/详情查询，路由放在 `/api/v1/datasheets`。
- 目录 `GET /api/v1/datasheets`：只返回 `Product.status == 'published'` 且 `_product_visible(product)` 为真的产品，按 `grade_code` 升序；字段为 `id, grade_code, name, supplier, polymer_code, material_category, color, features, application_tags, process_methods, compliance, property_count`。
- 详情 `GET /api/v1/datasheets/{product_id}`：产品不存在或不满足发布/有效期条件时返回 404 `not_found("物性表", product_id)`；物性查询只取 `product_id` 匹配、`status == 'published'`、当前日期有效的记录。响应包含 `product`（展示字段，不含成本/毛利）、`groups`（`code`、`label`、`order`、`items`）、`property_count`、`generated_at`。
- 选择新读模型而非复用 `/products` 与 `/property-values`：记录列表对管理员会返回非发布数据，分页和排序也不适合 TDS 汇总；独立读模型可见性口径单一、响应稳定。
- 复用 `_product_visible`、`_valid_on` 等既有时间口径，避免新写日期比较逻辑产生边界不一致。

### 2. 服务端按展示元数据分类并返回有序分组

- 在 `matching/properties.py` 为现有 11 个物性码补充类别与展示顺序的只读字典，保持 `PROPERTY_SCHEMA` 校验结构不变；未知物性码归入“其他性能”，不丢数据。
- 类别顺序：物理性能 → 机械性能 → 热性能 → 阻燃性能 → 其他性能；光学、电气等类别预留但当前无数据，空组不返回。
- 物性块按类别内展示顺序与代码排序，同属性多条件按条件签名稳定排列。分组项为 `property_code, label, rows[]`，每行包含 `id, condition, test_standard, value_num, value_text, unit, value_type, value_type_label, condition_signature`；前端据此渲染共享属性名单元格。

### 3. 前端在物性表 tab 内切换“物性表 / 物性记录”视图

- `MasterDataPage` 的物性表 tab 引入 `view` 查询参数，默认 `datasheet`；`view=records` 时才请求原列表。切 tab 或切视图时重置分页并清理不相关查询参数；记录视图的原筛选与分页行为不变。
- 新增 `plugins/xiaosu-workbench/client/src/pages/PropertyDatasheet.jsx` 负责目录、详情与表格渲染；`api.js` 增加 `datasheets()`、`datasheet(id)`。目录搜索在客户端对已加载的已发布目录过滤，不增加服务端搜索接口。
- 默认选中目录第一项；深链 `product` 参数对应目录项时优先选中；通过 `setQuery(..., { replace })` 同步 URL，自动选择用 replace，用户点选用 push。
- 只用一个 `useResource` 加载目录、一个加载详情；详情返回产品 id 与当前选中不一致时显示加载态，避免切换时旧数据闪现。

### 4. 条件中文化与值语义

- 前端提供条件键到中文标签与单位的映射（`temperature_c`→`23 °C`、`load_mpa`→`1.8 MPa`、`thickness_mm`→`1.5 mm`、`humidity_pct`→`85% RH`、`duration_h`→`1000 h`、`medium`→热空气/湿热等原值、`color`/`specimen`/`orientation` 等原值；未知键保留原样）。
- 数值使用现有 `valueLabel` 直接转字符串，不再格式化/取整；`value_num` 优先，否则 `value_text`；单位列显示记录单位，单位缺失显示 `—`。条件/方法缺失显示“未注明”。
- `typical` 不显示标签并受页脚典型值说明约束；`guaranteed/measured` 在结果旁显示中文标签。保留 `DemoNotice` 与页脚数据声明配置的既有口径。

### 5. 布局与响应式

- 桌面用 `grid-template-columns: 248px minmax(0, 1fr)`，左侧目录 sticky/限高滚动，右侧产品头部卡片 + 数据表卡片；≤900px 改单列，目录独立限高，表格容器 `overflow-x:auto`，页面容器保持既有滚动修复不被破坏。
- 表头五列固定语义：物性、测试条件、测试方法、测试结果、测试单位；同属性多行时属性名 `rowspan`，分类行跨五列，样式复用系统 token（`--xs-color-*`、`--xs-border` 等）。

## Risks / Trade-offs

- 分类与顺序为代码内字典，新增物性码未及时归类会落入“其他性能”；以“不丢数据 + 默认组兜底”降低风险。
- `value_num` 以浮点数存储/序列化，尾随零等原始文本精度受既有模型限制；本次不改变存储，接口与前端不做二次四舍五入。
- 已发布目录一次性返回 12 个产品，规模增长后可再加分页；当前和近期演示规模无需分页复杂度。
- 物性记录列表仍保留英文条件键的管理视图；阅读视图另做中文化，避免改动既有的审核/管理习惯与测试。

## Migration Plan

1. 先落盘本变更的 OpenSpec 产物（proposal、两份 spec delta、design、tasks）。
2. 后端加字典、服务读模型、路由与测试；跑 `services/domain` 的 pytest 子集。
3. 前端加 API、组件、样式与视图切换；`npm run build:client` 重建 `client/client.js`。
4. 用 `scripts/ui-harness.mjs` + 本地 Edge headless 验证默认视图、深链、搜索、空/错误态、窄屏与记录视图回归，更新 openapi 文档并勾选 tasks。

不回滚数据：无数据库迁移。若需回退，移除新增路由/组件并恢复 `MasterDataPage` 默认列表即可。

## Open Questions

- 参考页的“认证信息 / 替代型号 / 历史价格”超出本次物性表范围，是否需要另开变更由用户确认。
- 后续如果物性码需要可配置的分类/展示顺序，可再评估在系统配置或基础资料字典中维护，本次先硬编码。
