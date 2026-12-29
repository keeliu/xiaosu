# 小塑 AI 工作台设计规范（v5.0）

| 项目 | 内容 |
|---|---|
| 文档版本 | 5.0.0（与 PRD v5.0 对齐） |
| 发布日期 | 2026-12-27 |
| 状态 | 已批准实施（approved-for-implementation） |
| 依据 | PRD v5.0 §6.1–§6.9，以及 §4.4 界面原型、§4.4.3–§4.4.7 页面结构与路由 |
| 机器可读令牌 | [`设计规范/design-tokens.json`](./design-tokens.json)（schemaVersion 1.2，`navigationPlacement="top"`） |
| 证据索引 | [`设计规范/design-evidence.json`](./design-evidence.json)（REF-001、GAP-01～GAP-03、对比度审计） |
| 决策记录 | [`设计规范/design-decisions.json`](./design-decisions.json)（DD-001～DD-022） |
| 实现指南 | [`docs/design/design-system.md`](../docs/design/design-system.md) |
| 适用范围 | DSH 内小塑 AI Client 插件的六模块页面、对话助手、证据抽屉、HTML 方案报告与批注视图 |

> **真源声明**：颜色、字体、间距、圆角、阴影、布局、断点、焦点、动效、热区与组件模式的唯一机器可读来源是 `设计规范/design-tokens.json`。本文正文解释如何使用这些令牌并给出验收口径；如正文示例与令牌文件不一致，以令牌文件为准并应在评审中修正正文。PRD 的业务规则、状态机与证据责任优先于纯视觉偏好。

---

## 1. 文档说明与证据基础

### 1.1 设计对象与边界

小塑 AI 是嵌入 DeepSeek Harness（DSH）Web GUI 的桌面优先工作台插件，不是独立营销站，也不是手机 App。界面服务于：销售/客服、材料与工艺工程师、知识管理员、审核人与管理员；核心信息结构是“客户 → 需求版本 → 方案版本 → 报告 → 反馈”。

本规范覆盖：

- 全局顶部六模块导航、页头、内容区与响应式降级；
- 首页、客户管理、需求及方案管理、知识库管理、基础资料、系统配置的页面模板；
- 按钮、输入、卡片、筛选胶囊、标签页、表格、弹窗、抽屉、Toast、徽标、KPI、步骤条、助手对话、业务专用组件与报告设计；
- 状态表达、交互反馈、可恢复性、可访问性、治理与验收。

不在本规范内：WeKnora 原页面自身的样式（可保留原样但须注明来源）；DSH 宿主外壳的样式；移动端正式应用；深色主题；对第三方品牌素材的移植。

### 1.2 直接证据：REF-001

本规范的设计语言来自用户提供的 **LeapAvid 设计风格库页面截图（REF-001，1127×873）**，其观察结论经 PRD §6.1 转述：

| 维度 | 直接观察（PRD §6.1 转述） | 置信度 |
|---|---|---|
| 纸面 | 近白背景为主，约 62.5% | 高 |
| 主色 | 标题/选中态为近黑 `#141414`、白 `#FFFFFF`、浅灰 `#F5F5F5` 等 | 高 |
| 筛选 | 浅灰大圆角搜索/筛选胶囊；选中筛选器黑底白字 | 高 |
| 卡片 | 白卡细描边，约 12–16px 圆角 | 高 |
| 气质 | 充分留白、少装饰 | 高 |

**证据边界**：REF-001 是“风格库展示页”，不等于小塑 AI 实际工作台；它只作为设计语言参照，不作为品牌移植依据。截图原图未随仓库提交，本次交付未从仓库读取或重新采样原图；所有像素级结论均来自 PRD 转述，不声称存在额外截图、Figma 源或真实界面稿。

### 1.3 三类设计决策：直接继承、工程化补齐、不继承

| 类别 | 内容 | 证据 / 处理 |
|---|---|---|
| 直接继承（高置信） | 白色页面为主；近黑粗体无衬线大标题；中灰说明；浅灰大圆角胶囊；选中黑底白字；白卡细描边（12–16px 圆角）；充分留白、少装饰 | REF-001 + PRD §6.1/§6.2/§6.3；落在 `color.brand*`、`color.bg*`、`color.text*`、`radius.*`、`shadow.card`、`components.pill`、`components.navigation.itemActive` |
| 工程化补齐（推断） | 成功/警告/危险/信息语义色及软底；44px 热区；4px 间距基准（PRD §6.1 旧述为 8px，见 DD-007）；顶部 64px 导航/56px 页头/360px 助手；五类状态反馈；键盘焦点；200% 缩放；断点与窄屏降级；图标尺寸；层级 | PRD §6.2–§6.7 的方向或精确取值 + 可访问性计算；逐项记录在 `design-evidence.json` 的 `inferredTokens`，待可用性测试确认 |
| 不继承 / 禁止 | LeapAvid 名称、Logo、专有素材、第三方品牌字体；粉/橙/蓝/绿多主题叠加；紫色渐变、玻璃拟态、强投影堆叠、无信息价值的自动动效；左侧一级导航；营销式大标题 | PRD §6.1/§6.4；见 §4.5、§12 禁用清单 |

### 1.4 证据缺口（GAP-01～GAP-03）

PRD §6.1 记录的三项已知缺口在本文 **§11.5** 展开，并在 `design-evidence.json` 中逐项建账：

- **GAP-01**：没有小塑真实工作台使用截图；组件状态、六模块模板与响应式均为工程推断。
- **GAP-02**：无深色主题、品牌专有字体、Figma 源；v5.0 只交付浅色。
- **GAP-03**：窄屏属于降级推断，不承诺完整手机端配置操作。

任何评审结论都不得把“工程推断”表述为“真实界面验证”；需要真实截图或可用性测试才能升级置信度。

### 1.5 阅读约定

- **MUST / 必须**：验收硬项，违反即不通过。
- **SHOULD / 应**：默认遵守；偏离需在设计决策或代码注释中说明理由并评审。
- **MAY / 可**：可选优化。
- “令牌路径”指 JSON 中的路径（如 `color.brand`、`components.button.primary.background`）；“规范变量”指 `--xs-*`；“兼容别名”指无前缀变量（如 `--color-brand`）。
- 本规范中的页面名称、按钮文案、列名、状态名来自 PRD §4.4 与 §6.6/§6.9；示例中的客户名、需求号、数字均为演示数据，不代表真实业务数据或统计口径。

---

## 2. 设计原则

PRD §6.1 的五条原则是本规范的“宪法”。任何组件取舍先看原则，再看美观。

### 2.1 认知状态可见

已确认、假设、待验证、无匹配、被驳回、草案、待试配、待试模等状态，必须用**文字 + 图标/形状/描边 + 颜色**三重编码；禁止只靠绿/红/蓝区分。状态词用业务语言（如“待补证”“证据不足”），不要用“正常/异常”一笔带过。

- **Do**：`已发布` 徽标带对勾图标、`success` 深字、`successSoft` 浅底；不可达证据显示“证据不可达/待复核”文字与本地快照。
- **Don't**：只在表格单元格放一个绿点或红点；把“生成中”显示为“已完成”；用灰色小字隐藏硬门槛失败。

### 2.2 先结论后证据

先呈现推荐、匹配度/可信度、关键缺口与下一步，再逐层展开证据与推导。候选卡、KPI 卡、报告摘要均遵循“结论在前、口径与证据可下钻”。

- **Do**：候选卡顶部给出 A/B/C 排名、路线、推荐语、匹配度与可信度；下方给“为什么推荐”“关键缺口”“下一步验证”。
- **Don't**：先铺 10 页背景再给结论；用大段模型文字替代结构化字段与证据链接。

### 2.3 可信优先于热闹

不把“生成中”做成成功；不用装饰性大屏、渐变光晕、夸张动效压过业务内容；不省略单位、测试条件、质量分数、成本口径来换取简洁。空数据就说“无数据”，无权限就说“无权限”，不要把二者混为“0”或“暂无”。

- **Do**：加载用骨架（skeleton）；失败只降级对应卡片并给出重试；未知/缺口显式展示。
- **Don't**：加载时显示 `0`；把部分加载失败伪装成正常；用匹配度冒充成功率。

### 2.4 表格/报告可读

数值、单位、测试条件、质量分数、成本口径、版本号不因简洁而省略。数值右对齐、等宽展示、与单位之间不换行；质量分数合计必须显示 100%（或显式展示公差与失败原因）；长表在容器内横向滚动并保留首列/表头。

- **Do**：表格行高 44–48px；表头 13/600 中灰、`bgSubtle` 底；数值列等宽右对齐；超 6 类图表改分面或表格。
- **Don't**：无斑马纹 + 无边框 + 无表头；把 wt.% 与百分比混排；把成本区间只写一个数且不写口径。

### 2.5 对话只是入口，交付中心是结构化报告

对话用于澄清与追问，不是最终交付物。交付物是版本化、可打开、可打印、可带批注的 HTML 方案报告与结构化候选；对话中的回答必须能回溯到需求基线、数据版本、工具证据与人工确认。

- **Do**：生成后提供“打开 HTML 报告（默认浏览器）”“应用内阅读”“下载”；保留版本与反馈入口；不展示私有思维链，只给可审计的推理摘要与证据。
- **Don't**：把长对话当作报告；把模型生成的 HTML 直接当可信内容执行；用对话回答替代审批门 G0/G1/G2 与版本记录。

### 2.6 视觉气质与比例

- 白/浅灰约 **85%**，黑与深灰文字约 **12%**，蓝/绿/状态强调 **≤3%**。
- 大标题粗体无衬线、正文 1.6 行高、中灰说明、细边白卡、充足留白；界面克制、可信、偏工程工具而非营销页。
- 圆角克制在 8/12/16px（卡片 12px，主卡/报告封面 16px）；阴影只有 `shadow.card` 与 `shadow.raised` 两档。

---

## 3. 令牌体系与 CSS 变量映射

### 3.1 令牌文件结构

`设计规范/design-tokens.json`（schemaVersion **1.2**）共 22 个顶层字段：

| 字段 | 作用 |
|---|---|
| `schemaVersion` | 令牌 schema 版本，固定 `"1.2"` |
| `cssPrefix` | CSS 变量规范前缀 `"xs-"` |
| `meta` | 版本、日期、来源、命名规则、禁用策略、证据政策 |
| `theme` | 主题能力：`default=light`、`supported=["light"]`、`darkMode="out-of-scope-in-v5.0"` |
| `navigationPlacement` | 固定 `"top"` |
| `primaryNavItems` | 六项一级导航（id/label/order/path/adminOnly），顺序不可变 |
| `color` `chart` `typography` `spacing` `radius` `shadow` `layout` `breakpoints` `zIndex` `focus` `motion` `touchTarget` `icon` | 全局令牌组（13 组） |
| `cssVariables` | 完整发射清单（370 项 = 185 规范变量 + 185 无前缀兼容别名） |
| `cssAliases` | 别名 → 规范变量映射（185 项） |
| `components` | 21 个组件令牌组（745 个叶子令牌），值为 `var(--xs-*)` 引用或字面量，不单独发射变量 |

> 当前规模（2026-12-27）：185 条规范变量、185 条兼容别名、21 个组件组、745 个组件叶子令牌；组件与全局令牌中的 137 个唯一 `var()` 引用全部可解析，无未定义变量名。

### 3.2 命名与生成规则

1. **规范变量**：`--xs-` + 令牌路径各段以 `-` 连接，每段 camelCase 转 kebab-case。
   - `color.brand` → `--xs-color-brand`
   - `color.brandHover` → `--xs-color-brand-hover`
   - `color.bgSubtle` → `--xs-color-bg-subtle`
   - `typography.scale.cardTitle.fontSize` → `--xs-typography-scale-card-title-font-size`
   - `spacing.16` → `--xs-spacing-16`
   - `layout.topNavHeight` → `--xs-layout-top-nav-height`
   - `components.*` 不生成变量；例如 `components.button.radius` 的值为 `var(--xs-radius-md)`、`components.button.heightDefault` 的值为 `var(--xs-touch-target-button-height)`。
2. **兼容别名**：去掉 `--xs-` 前缀的同路径变量（`--color-brand`、`--typography-scale-body-font-size`、`--spacing-16`、`--radius-md`、`--shadow-card`、`--layout-top-nav-height`、`--breakpoints-lg` 等），值恒为 `var(--xs-*)`。别名只用于兼容 PRD §6.2 字面量与旧模板；新代码、报告、批注层统一写 `--xs-*`。
3. **构建消费方式**：直接遍历 `cssVariables` 输出 `:root { ... }`；不要把 `components` 展平成变量，也不要在别处另造变量。`breakpoints` 的 CSS 变量只作 JS/文档/预处理器常量，CSS 媒体查询不能使用 `var()`，须写与断点一致的像素值。
4. **禁止**：组件/页面/报告模板中的裸 hex、rgb、hsl 与任意 `--*` 变量；禁止手写未列入 `cssVariables` 的名字；禁止旧版变量回流；禁止在组件令牌中改全局色值。

**构建伪代码**（任何等价的实现均可）：

```js
const tokens = JSON.parse(readFileSync("设计规范/design-tokens.json", "utf8"));
const root = ":root {\n" + Object.entries(tokens.cssVariables)
  .map(([name, value]) => `  ${name}: ${value};`).join("\n") + "\n}\n";
```

**校验断言**：`schemaVersion === "1.2"`；`navigationPlacement === "top"`；`primaryNavItems` 长度 6 且标签/顺序/adminOnly 与 §7.1 一致；`var(--...)` 引用全部存在于 `cssVariables`；页面 CSS/组件代码中不得出现未列入令牌的色值或旧版变量。

### 3.3 颜色令牌 → CSS 变量映射

| 令牌路径 | 规范 CSS 变量 | 兼容别名 | 值 | 用途 / 约束 |
|---|---|---|---|---|
| `color.brand` | `--xs-color-brand` | `--color-brand` | `#141414` | 主按钮底、选中筛选项底、当前导航 3px 底标、粗体主标题；每屏一个主按钮 |
| `color.brandHover` | `--xs-color-brand-hover` | `--color-brand-hover` | `#000000` | 主按钮/选中胶囊 hover、active |
| `color.brandSoft` | `--xs-color-brand-soft` | `--color-brand-soft` | `#F5F5F5` | 选中导航项底、品牌相关浅灰面 |
| `color.bgSubtle` | `--xs-color-bg-subtle` | `--color-bg-subtle` | `#F5F5F5` | 表头、未选筛选胶囊、只读区、hover 行、进度轨道 |
| `color.bgPage` | `--xs-color-bg-page` | `--color-bg-page` | `#FFFFFF` | 页面/卡片/报告纸面白底 |
| `color.bgPressed` | `--xs-color-bg-pressed` | `--color-bg-pressed` | `#ECECEC` | 中性控件按下态、浅灰胶囊 hover/active（推断） |
| `color.accent` | `--xs-color-accent` | `--color-accent` | `#00B24C` | 成功/高匹配图形强调、图表第二色、细线；不作白底正文 |
| `color.accentText` | `--xs-color-accent-text` | `--color-accent-text` | `#00753A` | 白底成功小字、匹配度“高”、accent 徽标文字（5.82:1） |
| `color.accentSoft` | `--xs-color-accent-soft` | `--color-accent-soft` | `#E9F8EF` | 成功/高匹配浅底、推荐标签底 |
| `color.cobalt` | `--xs-color-cobalt` | `--color-cobalt` | `#0076FD` | 2px 焦点环、选中描边、图表主序列、引用高亮、链接悬停下划线；不作白底正文 |
| `color.cobaltSoft` | `--xs-color-cobalt-soft` | `--color-cobalt-soft` | `#EAF4FF` | 引用/证据锚点/选中行浅底、信息浅底 |
| `color.textPrimary` | `--xs-color-text-primary` | `--color-text-primary` | `#141414` | 标题与正文 |
| `color.textSecondary` | `--xs-color-text-secondary` | `--color-text-secondary` | `#595959` | 说明、元信息、表头、帮助文字 |
| `color.textTertiary` | `--xs-color-text-tertiary` | `--color-text-tertiary` | `#737373` | 占位符/非必要辅助；仅白底可用，bgSubtle 上禁用正文 |
| `color.textInverse` | `--xs-color-text-inverse` | `--color-text-inverse` | `#FFFFFF` | 品牌黑/危险/选中胶囊上的反白文字 |
| `color.border` | `--xs-color-border` | `--color-border` | `#8A8A8A` | 控件边界、次按钮/输入框/toast/表格容器边（≥3:1） |
| `color.borderSubtle` | `--xs-color-border-subtle` | `--color-border-subtle` | `#E8E8E8` | 卡片/表格/分隔线等装饰细边；不作控件边界 |
| `color.success` | `--xs-color-success` | `--color-success` | `#137A46` | 已发布/通过/成功文字与图标 |
| `color.successSoft` | `--xs-color-success-soft` | `--color-success-soft` | `#E9F8EF` | 成功徽标/提示浅底（推断） |
| `color.warning` | `--xs-color-warning` | `--color-warning` | `#A35A00` | 待确认/部分满足/警告文字与图标 |
| `color.warningSoft` | `--xs-color-warning-soft` | `--color-warning-soft` | `#FFF4E5` | 警告徽标/提示浅底（推断） |
| `color.danger` | `--xs-color-danger` | `--color-danger` | `#C7362F` | 错误/阻断/危险按钮/必填标记 |
| `color.dangerSoft` | `--xs-color-danger-soft` | `--color-danger-soft` | `#FCEDEC` | 危险徽标/提示浅底（推断） |
| `color.dangerHover` | `--xs-color-danger-hover` | `--color-danger-hover` | `#B22F29` | 危险按钮 hover（推断） |
| `color.dangerActive` | `--xs-color-danger-active` | `--color-danger-active` | `#9B2823` | 危险按钮 active（推断） |
| `color.info` | `--xs-color-info` | `--color-info` | `#0066CC` | 链接/信息/处理中文字 |
| `color.infoSoft` | `--xs-color-info-soft` | `--color-info-soft` | `#EAF4FF` | 信息徽标/提示浅底（推断） |
| `color.overlay` | `--xs-color-overlay` | `--color-overlay` | `rgba(20, 20, 20, 0.48)` | 弹窗/抽屉遮罩（推断） |
| `color.link` | `--xs-color-link` | `--color-link` | `var(--xs-color-info)` | 链接文字（= info） |
| `color.linkHover` | `--xs-color-link-hover` | `--color-link-hover` | `var(--xs-color-info)` | 链接悬停文字（保持 info，保证对比度） |
| `color.linkHoverDecoration` | `--xs-color-link-hover-decoration` | `--color-link-hover-decoration` | `var(--xs-color-cobalt)` | 链接悬停下划线与装饰（cobalt） |

> 规范变量 31 条（含派生/链接别名）；其中 20 条 PRD §6.2 明文语义色全部逐值保留。别名 `--color-*` 与规范变量一一对应。

### 3.4 字体与字号映射

| 字体族 | 令牌 | 规范变量 | 值 |
|---|---|---|---|
| sans | `typography.family.sans` | `--xs-typography-family-sans` | `"Inter", "PingFang SC", "Microsoft YaHei", "Noto Sans SC", "Segoe UI", sans-serif` |
| mono | `typography.family.mono` | `--xs-typography-family-mono` | `"JetBrains Mono", "Cascadia Code", Consolas, monospace` |

| 角色 | 字号 / 行高 / 字重 | 字体 | 规范变量（字号 / 行高 / 字重） | 用途 |
|---|---|---|---|---|
| `eyebrow` | 11px / 16px / 600 | mono | `--xs-typography-scale-eyebrow-font-size`<br>`--xs-typography-scale-eyebrow-line-height`<br>`--xs-typography-scale-eyebrow-font-weight` | 英文眉题/报告小标/页头眉题（唯一允许 11px，等宽大写） |
| `caption` | 12px / 18px / 400 | sans | `--xs-typography-scale-caption-font-size`<br>`--xs-typography-scale-caption-line-height`<br>`--xs-typography-scale-caption-font-weight` | 辅助说明、帮助/错误、脚注、时间戳（最小 12px） |
| `kpiLabel` | 12px / 18px / 500 | sans | `--xs-typography-scale-kpi-label-font-size`<br>`--xs-typography-scale-kpi-label-line-height`<br>`--xs-typography-scale-kpi-label-font-weight` | KPI 小标题 |
| `badge` | 12px / 18px / 500 | sans | `--xs-typography-scale-badge-font-size`<br>`--xs-typography-scale-badge-line-height`<br>`--xs-typography-scale-badge-font-weight` | 状态徽标（高 24px） |
| `version` | 12px / 18px / 500 | mono | `--xs-typography-scale-version-font-size`<br>`--xs-typography-scale-version-line-height`<br>`--xs-typography-scale-version-font-weight` | 版本胶囊（等宽） |
| `label` | 14px / 20px / 500 | sans | `--xs-typography-scale-label-font-size`<br>`--xs-typography-scale-label-line-height`<br>`--xs-typography-scale-label-font-weight` | 表单标签 |
| `body` | 14px / 22px / 400 | sans | `--xs-typography-scale-body-font-size`<br>`--xs-typography-scale-body-line-height`<br>`--xs-typography-scale-body-font-weight` | 正文、表格单元、说明 |
| `button` | 14px / 20px / 600 | sans | `--xs-typography-scale-button-font-size`<br>`--xs-typography-scale-button-line-height`<br>`--xs-typography-scale-button-font-weight` | 按钮文字 |
| `navItem` | 14px / 20px / 500 | sans | `--xs-typography-scale-nav-item-font-size`<br>`--xs-typography-scale-nav-item-line-height`<br>`--xs-typography-scale-nav-item-font-weight` | 导航项（未选） |
| `navItemActive` | 14px / 20px / 700 | sans | `--xs-typography-scale-nav-item-active-font-size`<br>`--xs-typography-scale-nav-item-active-line-height`<br>`--xs-typography-scale-nav-item-active-font-weight` | 导航项（当前，加粗） |
| `tableHeader` | 13px / 20px / 600 | sans | `--xs-typography-scale-table-header-font-size`<br>`--xs-typography-scale-table-header-line-height`<br>`--xs-typography-scale-table-header-font-weight` | 表头（13px 中灰 600） |
| `reportBody` | 16px / 28px / 400 | sans | `--xs-typography-scale-report-body-font-size`<br>`--xs-typography-scale-report-body-line-height`<br>`--xs-typography-scale-report-body-font-weight` | 报告正文（16/28，最大 78ch） |
| `cardTitle` | 16px / 24px / 600 | sans | `--xs-typography-scale-card-title-font-size`<br>`--xs-typography-scale-card-title-line-height`<br>`--xs-typography-scale-card-title-font-weight` | 卡片标题、报告小节副标题 |
| `sectionTitle` | 18px / 26px / 700 | sans | `--xs-typography-scale-section-title-font-size`<br>`--xs-typography-scale-section-title-line-height`<br>`--xs-typography-scale-section-title-font-weight` | 区段标题、报告小节标题 |
| `drawerTitle` | 18px / 26px / 700 | sans | `--xs-typography-scale-drawer-title-font-size`<br>`--xs-typography-scale-drawer-title-line-height`<br>`--xs-typography-scale-drawer-title-font-weight` | 抽屉标题 |
| `dialogTitle` | 20px / 28px / 700 | sans | `--xs-typography-scale-dialog-title-font-size`<br>`--xs-typography-scale-dialog-title-line-height`<br>`--xs-typography-scale-dialog-title-font-weight` | 弹窗标题 |
| `h1` | 24px / 32px / 700 | sans | `--xs-typography-scale-h1-font-size`<br>`--xs-typography-scale-h1-line-height`<br>`--xs-typography-scale-h1-font-weight` | 页面 H1（24/32/700） |
| `kpiValue` | 32px / 40px / 700 | mono | `--xs-typography-scale-kpi-value-font-size`<br>`--xs-typography-scale-kpi-value-line-height`<br>`--xs-typography-scale-kpi-value-font-weight` | KPI 数字（32/40/700 等宽） |
| `display` | 32px / 40px / 700 | sans | `--xs-typography-scale-display-font-size`<br>`--xs-typography-scale-display-line-height`<br>`--xs-typography-scale-display-font-weight` | 展示标题（32/40/700） |
| `displayLarge` | 40px / 48px / 700 | sans | `--xs-typography-scale-display-large-font-size`<br>`--xs-typography-scale-display-large-line-height`<br>`--xs-typography-scale-display-large-font-weight` | 报告封面标题（40/48/700，允许上限） |

> 基础五级（PRD §6.3）：`caption 12/18`、`body 14/22`、`cardTitle 16/24/600`、`h1 24/32/700`、`display 32/40/700`；报告封面可至 `displayLarge 40/48/700`。其余角色是落在组件上的最小必要补齐，均未突破 PRD 范围。`eyebrow` 是唯一允许 11px 的文字，且仅用于等宽大写英文眉题。

### 3.5 间距、圆角与阴影

| 阶梯 | 令牌 | 规范变量 | 值 | 备注 |
|---|---|---|---|---|
| base | `spacing.base` | `--xs-spacing-base` | 4px | 4px 基准别名（与 4 同值） |
| 4 | `spacing.4` | `--xs-spacing-4` | 4px |  |
| 8 | `spacing.8` | `--xs-spacing-8` | 8px |  |
| 12 | `spacing.12` | `--xs-spacing-12` | 12px |  |
| 16 | `spacing.16` | `--xs-spacing-16` | 16px |  |
| 20 | `spacing.20` | `--xs-spacing-20` | 20px |  |
| 24 | `spacing.24` | `--xs-spacing-24` | 24px |  |
| 32 | `spacing.32` | `--xs-spacing-32` | 32px |  |
| 40 | `spacing.40` | `--xs-spacing-40` | 40px |  |
| 48 | `spacing.48` | `--xs-spacing-48` | 48px |  |
| 64 | `spacing.64` | `--xs-spacing-64` | 64px |  |

| 令牌 | 规范变量 | 值 | 使用 |
|---|---|---|---|
| `radius.sm` | `--xs-radius-sm` | 4px | 小标签/复选框、引用高亮、证据锚点、代码片段 |
| `radius.md` | `--xs-radius-md` | 8px | 按钮、输入框、Toast 内小元素、提示条、下拉项 |
| `radius.lg` | `--xs-radius-lg` | 12px | 卡片默认、表格容器、业务卡、候选卡、Toast、助手气泡 |
| `radius.xl` | `--xs-radius-xl` | 16px | 首页主卡/KPI 卡、报告封面、弹窗、助手面板 |
| `radius.pill` | `--xs-radius-pill` | 999px | 筛选胶囊、状态徽标、版本胶囊、步骤指示、进度条 |

| 令牌 | 规范变量 | 值 | 使用 |
|---|---|---|---|
| `shadow.card` | `--xs-shadow-card` | `0 1px 2px rgba(20, 20, 20, 0.04), 0 1px 3px rgba(20, 20, 20, 0.06)` | 卡片/KPI 轻微浮层（可选；白卡以细边为主） |
| `shadow.raised` | `--xs-shadow-raised` | `0 8px 24px rgba(20, 20, 20, 0.12)` | 抽屉、助手、弹窗、Toast、下拉菜单 |

> 阴影只保留两档；`shadow.card` 用于卡片/KPI；`shadow.raised` 用于抽屉、助手、弹窗与 Toast。表格本体、按钮、输入框不加投影。

### 3.6 布局、断点与层级

| 指标 | 令牌 | 规范变量 | 值 | 用途 |
|---|---|---|---|---|
| topNavHeight | `layout.topNavHeight` | `--xs-layout-top-nav-height` | 64px | 顶部主菜单固定高度 |
| pageHeaderHeight | `layout.pageHeaderHeight` | `--xs-layout-page-header-height` | 56px | 页头高度（眉题/面包屑 → H1 → 说明 → 主操作） |
| pageHeaderMaxHeight | `layout.pageHeaderMaxHeight` | `--xs-layout-page-header-max-height` | 160px | 首屏标题区上限 |
| contentMaxWidth | `layout.contentMaxWidth` | `--xs-layout-content-max-width` | 1440px | 内容最大宽度 |
| contentCenterMinWidth | `layout.contentCenterMinWidth` | `--xs-layout-content-center-min-width` | 1600px | 内容居中的触发宽度 |
| reportMaxWidth | `layout.reportMaxWidth` | `--xs-layout-report-max-width` | 960px | 报告版心最大宽度 |
| reportEvidenceWidth | `layout.reportEvidenceWidth` | `--xs-layout-report-evidence-width` | 320px | 报告证据/批注栏宽 |
| assistantWidth | `layout.assistantWidth` | `--xs-layout-assistant-width` | 360px | 助手栏/抽屉宽（360px） |
| drawerWidthMin | `layout.drawerWidthMin` | `--xs-layout-drawer-width-min` | 360px | 抽屉最小宽 |
| drawerWidthDefault | `layout.drawerWidthDefault` | `--xs-layout-drawer-width-default` | 360px | 抽屉默认宽 |
| drawerWidthMax | `layout.drawerWidthMax` | `--xs-layout-drawer-width-max` | 520px | 抽屉最大宽 |
| dialogWidthConfirm | `layout.dialogWidthConfirm` | `--xs-layout-dialog-width-confirm` | 480px | 轻量确认弹窗宽 |
| dialogWidthWideMin | `layout.dialogWidthWideMin` | `--xs-layout-dialog-width-wide-min` | 720px | 新增需求宽对话框最小宽 |
| dialogWidthWide | `layout.dialogWidthWide` | `--xs-layout-dialog-width-wide` | 840px | 新增需求宽对话框默认宽 |
| dialogWidthWideMax | `layout.dialogWidthWideMax` | `--xs-layout-dialog-width-wide-max` | 960px | 新增需求宽对话框最大宽 |
| gridColumns | `layout.gridColumns` | `--xs-layout-grid-columns` | 12 | 桌面栅格列数 |
| gridGutter | `layout.gridGutter` | `--xs-layout-grid-gutter` | 24px | 栅格列间距 |
| pageSafeX | `layout.pageSafeX` | `--xs-layout-page-safe-x` | 32px | 桌面左右安全边距 |
| pageSafeNarrow | `layout.pageSafeNarrow` | `--xs-layout-page-safe-narrow` | 16px | 窄屏左右安全边距（推断） |
| sectionGapMin | `layout.sectionGapMin` | `--xs-layout-section-gap-min` | 24px | 区段最小间距 |
| sectionGapMax | `layout.sectionGapMax` | `--xs-layout-section-gap-max` | 32px | 区段最大间距 |

| 名称 | 令牌 | 规范变量 | 值 | 语义区间 |
|---|---|---|---|---|
| xs | `breakpoints.xs` | `--xs-breakpoints-xs` | 390px | 390–767px：窄屏单列查看/应急；<390 仅 200% 缩放等效检查（不承诺） |
| sm | `breakpoints.sm` | `--xs-breakpoints-sm` | 768px | 768–959px：单栏；次要入口可进“更多”或横向滚动 |
| md | `breakpoints.md` | `--xs-breakpoints-md` | 960px | 960–1279px：助手转右侧抽屉；六模块完整可点 |
| lg | `breakpoints.lg` | `--xs-breakpoints-lg` | 1280px | 1280–1599px：六模块完整；主区 + 可选 360px 助手；KPI 3 列 |
| xl | `breakpoints.xl` | `--xs-breakpoints-xl` | 1600px | ≥1600px：内容居中最大 1440px（与 lg 同一导航/助手规则） |

| 层级 | 令牌 | 规范变量 | 值 | 用途 |
|---|---|---|---|---|
| base | `zIndex.base` | `--xs-z-index-base` | 0 | 普通内容 |
| sticky | `zIndex.sticky` | `--xs-z-index-sticky` | 10 | 表头/首列等 sticky 内容 |
| nav | `zIndex.nav` | `--xs-z-index-nav` | 100 | 顶部固定导航 |
| drawer | `zIndex.drawer` | `--xs-z-index-drawer` | 200 | 抽屉/助手/侧栏 |
| dialog | `zIndex.dialog` | `--xs-z-index-dialog` | 300 | 弹窗 |
| toast | `zIndex.toast` | `--xs-z-index-toast` | 400 | Toast（高于弹窗） |
| skipLink | `zIndex.skipLink` | `--xs-z-index-skip-link` | 500 | “跳到主内容”链接（首次 Tab 可见） |

> `breakpoints.xs=390px` 是最小走查宽度，`xl=1600px` 是“内容居中、最大 1440px”的触发阈值；中间语义见 §7.4。断点不加 `--xs-breakpoints-*` 之外的新名称。

### 3.7 焦点、动效、热区、图标与图表

| 项 | 令牌 | 规范变量 | 值 | 用途 |
|---|---|---|---|---|
| ringWidth | `focus.ringWidth` | `--xs-focus-ring-width` | `2px` | 焦点环宽度（:focus-visible outline-width） |
| ringOffset | `focus.ringOffset` | `--xs-focus-ring-offset` | `2px` | 焦点环与控件的偏移（outline-offset） |
| ringColor | `focus.ringColor` | `--xs-focus-ring-color` | `var(--xs-color-cobalt)` | 焦点环颜色（cobalt；非文本 ≥3:1） |
| ringStyle | `focus.ringStyle` | `--xs-focus-ring-style` | `solid` | 焦点环线型（outline-style） |

| 项 | 令牌 | 规范变量 | 值 | 用途 |
|---|---|---|---|---|
| durationFast | `motion.durationFast` | `--xs-motion-duration-fast` | `120ms` | hover/按下/小状态切换 |
| durationBase | `motion.durationBase` | `--xs-motion-duration-base` | `160ms` | 提示条/展开等一般过渡 |
| durationSlow | `motion.durationSlow` | `--xs-motion-duration-slow` | `200ms` | 较大的内容过渡上限 |
| durationDrawer | `motion.durationDrawer` | `--xs-motion-duration-drawer` | `240ms` | 抽屉/助手滑入滑出（覆盖 120–200ms 常规上限） |
| easing | `motion.easing` | `--xs-motion-easing` | `cubic-bezier(0, 0, 0.2, 1)` | ease-out 曲线；所有交互过渡统一使用 |
| reducedMotionDuration | `motion.reducedMotionDuration` | `--xs-motion-reduced-motion-duration` | `0.01ms` | prefers-reduced-motion: reduce 时的过渡/动画时长 |

| 项 | 令牌 | 规范变量 | 值 | 用途 |
|---|---|---|---|---|
| min | `touchTarget.min` | `--xs-touch-target-min` | 44px | 所有可点击/触控目标的最小热区（通过 padding/伪元素扩展） |
| buttonHeight | `touchTarget.buttonHeight` | `--xs-touch-target-button-height` | 36px | 按钮默认视觉高 |
| buttonHeightCompact | `touchTarget.buttonHeightCompact` | `--xs-touch-target-button-height-compact` | 32px | 桌面紧凑按钮视觉高 |
| iconButtonHeight | `touchTarget.iconButtonHeight` | `--xs-touch-target-icon-button-height` | 36px | 图标按钮视觉高 |
| inputHeightMin | `touchTarget.inputHeightMin` | `--xs-touch-target-input-height-min` | 36px | 输入框最小高 |
| inputHeightMax | `touchTarget.inputHeightMax` | `--xs-touch-target-input-height-max` | 40px | 输入框最大高（选择器等可用 40px） |

| 项 | 令牌 | 规范变量 | 值 | 用途 |
|---|---|---|---|---|
| sizeSm | `icon.sizeSm` | `--xs-icon-size-sm` | 16px | 导航/按钮/徽标内图标（PRD：16px 线性） |
| sizeMd | `icon.sizeMd` | `--xs-icon-size-md` | 20px | 助手入口、KPI、Toast、对话框关闭、右上工具 |
| sizeLg | `icon.sizeLg` | `--xs-icon-size-lg` | 24px | 空态/表格空态图标 |
| strokeWidth | `icon.strokeWidth` | `--xs-icon-stroke-width` | 1.5 | 线性图标描边宽度（推断；16px 视图） |

| 项 | 令牌 | 规范变量 | 值 | 用途 |
|---|---|---|---|---|
| seriesOne | `chart.seriesOne` | `--xs-chart-series-one` | `var(--xs-color-cobalt)` | 主序列（蓝） |
| seriesTwo | `chart.seriesTwo` | `--xs-chart-series-two` | `var(--xs-color-accent)` | 对照序列（绿） |
| seriesThree | `chart.seriesThree` | `--xs-chart-series-three` | `var(--xs-color-border)` | 第三序列（灰） |
| grid | `chart.grid` | `--xs-chart-grid` | `var(--xs-color-border-subtle)` | 网格线 |
| axis | `chart.axis` | `--xs-chart-axis` | `var(--xs-color-border)` | 轴线 |
| label | `chart.label` | `--xs-chart-label` | `var(--xs-color-text-secondary)` | 图例/标签文字（textSecondary） |
| maxSeries | `chart.maxSeries` | `--xs-chart-max-series` | `6` | 超过 6 类改分面或表格 |

### 3.8 组件令牌组

组件令牌是“消费模式”：它们引用全局变量或给出组件级字面量（如 480/840px、24px 徽标高、1200ms 骨架动画），不发射新的 CSS 变量。实现时按 `components.<group>.<property>` 取值，并用 `var()` 引用全局变量；需要自定义样式时先从组件令牌取值，缺项时先补令牌再编码。

| 组件组 | 叶子令牌数 | 引用的全局变量数 | 覆盖内容 |
|---|---|---|---|
| `components.iconButton` | 12 | 12 | 图标按钮/关闭按钮：36px 视觉、44px 热区、hover/active、焦点环 |
| `components.navigation` | 39 | 27 | 顶部六模块导航、品牌字标、当前态（浅灰底+3px 黑底标+加粗）、右侧工具、溢出菜单 |
| `components.button` | 58 | 35 | primary/secondary/ghost/danger/link、disabled、loading、focus、紧凑高度 |
| `components.input` | 78 | 36 | 输入框、文本域、复选/单选/开关、上传区、标签/帮助/错误/禁用、焦点 |
| `components.card` | 24 | 21 | 白卡、只读卡、可点击卡、标题/描述、hover/焦点 |
| `components.pill` | 24 | 21 | 筛选胶囊未选/选中/hover、图标、焦点、44px 热区 |
| `components.tab` | 19 | 16 | 下划线标签页、当前 2px 指示线（黑/蓝可选）、键盘、焦点 |
| `components.table` | 45 | 24 | 表头/行高/数值/首列冻结/选中行/分页/空态/容器横向滚动 |
| `components.emptyState` | 10 | 10 | 通用空态：图标/标题/说明/操作 |
| `components.dialog` | 30 | 20 | 轻量 480 / 宽 720–960、标题/说明/footer/遮罩、焦点陷阱、关闭策略、层级 |
| `components.drawer` | 29 | 22 | 360–520 / 证据 320、标题/说明/footer、240ms 动画、焦点、关闭策略、层级 |
| `components.toast` | 25 | 17 | 宽度/表面/图标/2–4s 成功时序/错误常驻/右上位置/最多 3 条/层级 |
| `components.badge` | 30 | 24 | neutral/success/accent/warning/danger/info + 版本胶囊（等宽） |
| `components.kpi` | 41 | 30 | 卡面/标签/数值/单位/差异/口径/图标/网格列数/下钻焦点 |
| `components.step` | 22 | 14 | 5–7 步、完成/当前/未来、连接线、可回看规则、热区 |
| `components.assistant` | 35 | 22 | 360 面板、用户/助手气泡、工具进度、引用、输入区 |
| `components.progress` | 11 | 10 | 轨道/进度条/成功/警告/危险、数值文字 |
| `components.skeleton` | 8 | 2 | 骨架底色/圆角/动画/标题/文本/KPI/头像占位高度 |
| `components.notice` | 20 | 14 | info/success/warning/danger 内联提示：软底+左 3px 色边 |
| `components.report` | 101 | 49 | 版心/正文/封面/标题/引用/证据锚点/提示/表格/图/图表/证据栏/打印/链接策略/iframe |
| `components.domain` | 84 | 35 | 可信度/匹配度/候选卡/成本区间/配方合计/注意项与草案标签 |

### 3.9 实现示例（可直接落入 `xs-` 样式）

```css
.xs-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: var(--xs-spacing-8);
  min-height: var(--xs-touch-target-button-height);
  padding-inline: var(--xs-spacing-16);
  font-family: var(--xs-typography-family-sans);
  font-size: var(--xs-typography-scale-button-font-size);
  line-height: var(--xs-typography-scale-button-line-height);
  font-weight: var(--xs-typography-scale-button-font-weight);
  border: 1px solid transparent;
  border-radius: var(--xs-radius-md);
  cursor: pointer;
  transition: background-color var(--xs-motion-duration-fast) var(--xs-motion-easing),
    border-color var(--xs-motion-duration-fast) var(--xs-motion-easing),
    color var(--xs-motion-duration-fast) var(--xs-motion-easing);
}
.xs-btn:focus-visible {
  outline: var(--xs-focus-ring-width) var(--xs-focus-ring-style) var(--xs-focus-ring-color);
  outline-offset: var(--xs-focus-ring-offset);
}
.xs-btn--primary { background: var(--xs-color-brand); border-color: var(--xs-color-brand); color: var(--xs-color-text-inverse); }
.xs-btn--primary:hover { background: var(--xs-color-brand-hover); border-color: var(--xs-color-brand-hover); }
.xs-btn--secondary { background: var(--xs-color-bg-page); border-color: var(--xs-color-border); color: var(--xs-color-text-primary); }
.xs-btn--secondary:hover { background: var(--xs-color-bg-subtle); }

.xs-table { width: 100%; border-collapse: collapse; font-size: var(--xs-typography-scale-body-font-size); }
.xs-table th {
  background: var(--xs-color-bg-subtle);
  color: var(--xs-color-text-secondary);
  font-size: var(--xs-typography-scale-table-header-font-size);
  line-height: var(--xs-typography-scale-table-header-line-height);
  font-weight: var(--xs-typography-scale-table-header-font-weight);
  padding: var(--xs-spacing-12);
  text-align: left;
}
.xs-table td { padding: var(--xs-spacing-12); border-top: 1px solid var(--xs-color-border-subtle); }
.xs-table .xs-num { text-align: right; font-family: var(--xs-typography-family-mono); font-variant-numeric: tabular-nums; }
```

> 注：`components.table.rowBorder` 是组件令牌，不是 CSS 变量；其值为 `1px solid var(--xs-color-border-subtle)`，组件样式应展开为实际 CSS 声明（如上例）或由组件层映射为私有样式常量。**不得**把组件令牌路径拼成 `--xs-*` 变量名使用；只有 `cssVariables` 中列出的变量才存在。

---

## 4. 色彩系统

### 4.1 角色与比例

| 层级 | 令牌 | 比例 | 用途 |
|---|---|---|---|
| 纸面 | `color.bgPage` #FFFFFF、`color.bgSubtle` #F5F5F5、`color.brandSoft` #F5F5F5 | 约 85% | 页面、卡片、报告纸面；表头、筛选胶囊、只读区、hover 行 |
| 墨色 | `color.brand` #141414、`color.textPrimary`、`color.textSecondary`、`color.textTertiary` | 约 12% | 主按钮、当前导航底标、标题、正文、说明、占位 |
| 强调 | `color.accent*`、`color.cobalt*`、`color.success/warning/danger/info` 及软底 | ≤3% | 成功/匹配、焦点/选中/引用、状态与风险；不做大面积底色 |

主色只有一个近黑品牌黑；蓝色与绿色是**语义强调**，不是第二品牌色。紫色渐变、玻璃拟态、霓虹光晕、强投影堆叠一律禁止。

### 4.2 语义色使用规则

- **品牌黑 `brand` / `brandHover`**：主按钮底、选中筛选器底、当前导航 3px 底标、粗体主标题。主按钮每屏一个；hover 变为纯黑 `#000000`，active 与 hover 同值（按压用轻微位移或内阴影亦可，但不得改变文字对比度）。
- **浅灰面 `brandSoft` / `bgSubtle`**：语义不同、值相同（`#F5F5F5`）。`brandSoft` 用于选中导航项/品牌相关的浅灰底；`bgSubtle` 用于表头、未选胶囊、只读区、轨道、hover 行。**不得**在 `bgSubtle` 上使用 `textTertiary` 作为必要文字（4.35:1 < 4.5:1）。
- **绿色**：`accent #00B24C` 只作图/细线/图表/匹配度图形强调；白底小字成功语义用 `accentText #00753A`（5.82:1）或 `success #137A46`（5.38:1）；浅底用 `accentSoft #E9F8EF` / `successSoft #E9F8EF`。**不要**用 `accent` 写白底正文或按钮文字。
- **蓝色**：`cobalt #0076FD` 只作 2px 焦点环、选中描边、图表主序列、引用高亮、链接悬停下划线（非文本 ≥3:1 通过）；白底链接/信息正文用 `info #0066CC`（5.57:1）；浅底用 `cobaltSoft` / `infoSoft #EAF4FF`。**不要**用 `cobalt` 写白底正文（4.19:1）。
- **中性文字**：`textPrimary` 标题正文 → `textSecondary` 说明/元信息/表头/表单标签说明 → `textTertiary` 占位符/非必要辅助（仅白底）。黑底/品牌底/危险按钮上使用 `textInverse #FFFFFF`。
- **边界**：控件边界（输入、按钮、toast、复选框等）一律 `border #8A8A8A`（白底 3.45:1，浅灰底 3.17:1）；`borderSubtle #E8E8E8` 仅作卡片/表格/分隔线等装饰边，不得用于控件边界。
- **状态**：`success #137A46` 已发布/通过；`warning #A35A00` 待确认/部分满足；`danger #C7362F` 错误/阻断/危险；`info #0066CC` 处理中/系统提示。四者均 ≥4.5:1，且必须配文字或图标；软底见 §4.3。
- **链接**：`link` 与 `linkHover` 均为 `info #0066CC`；悬停时下划线变为 `cobalt`（`linkHoverDecoration`），保证文字对比度不下降。这是对 PRD“cobalt 用于链接悬停”的对比度安全落地（DD-004）。

**业务状态 → 徽标变体**（必须带文字；必要时加图标）：

| 业务状态（示例） | 徽标变体 | 文字色 / 底色 | 说明 |
|---|---|---|---|
| 草稿、已取消、已归档、已停用、未知、跳过 | neutral | textSecondary / bgSubtle | 低强调，不代表失败 |
| 已发布、已封存、已交付、通过、已生成、正常、成功、高可信 | success | success / successSoft | 需真实成功，不用于“生成中” |
| 待确认、待校对、待审核、待复审、部分满足、警告、降级、高亮缺口 | warning | warning / warningSoft | 需用户行动或存在缺口 |
| 错误、失败、驳回、阻断、不可用、硬门槛失败、低可信 | danger | danger / dangerSoft | 危险操作按钮同色系 |
| 排队、运行中、解析中、同步中、处理中、信息、提示 | info | info / infoSoft | 运行中显示进度，不显示完成 |
| 匹配度“高”、已发布强调、推荐标签 | accent | accentText / accentSoft | 与 success 同色相；不要与 success 在同组件中混用造成歧义 |

> 版本号、`v1.2`、`草稿`、`已封存` 等“版本胶囊”使用 `components.badge.version`（等宽 12/500、bgSubtle 底、textPrimary 字），与生命周期状态徽标可并列但不要重复同一信息。

### 4.3 对比度与派生浅底

按 WCAG 2.2 AA 计算（sRGB 相对亮度；结果见 `design-evidence.json` 的 `contrastAudit`）：

| 前景 / 背景 | 对比度 | 结论与用法 |
|---|---|---|
| textPrimary / bgPage | 18.42:1 | 通过；标题正文 |
| textPrimary / bgSubtle | 16.90:1 | 通过；浅灰底上的正文用主文字 |
| textPrimary / bgPressed | 15.59:1 | 通过 |
| textSecondary / bgPage | 7.00:1 | 通过；说明、元信息 |
| textSecondary / bgSubtle | 6.42:1 | 通过；表头、浅灰底说明 |
| textTertiary / bgPage | 4.74:1 | 通过；占位符、非必要辅助 |
| **textTertiary / bgSubtle** | **4.35:1** | **不通过**：禁止在 bgSubtle 上作正文/必要说明；改用 textPrimary 或 textSecondary |
| textInverse / brand | 18.42:1 | 通过；主按钮 |
| textInverse / brandHover | 21.00:1 | 通过 |
| **accent / bgPage** | **2.81:1** | **不通过**：不作文字；仅图形/细线/图表 |
| **cobalt / bgPage** | **4.19:1** | **不通过**：不作文字；焦点环、选中描边、图表、高亮可用（非文本 ≥3:1） |
| accentText / bgPage | 5.82:1 | 通过；成功小字 |
| info / bgPage | 5.57:1 | 通过；链接/信息 |
| success / bgPage | 5.38:1 | 通过 |
| success / successSoft | 4.91:1 | 通过；成功徽标 |
| warning / bgPage | 5.22:1 | 通过 |
| warning / warningSoft | 4.81:1 | 通过；警告徽标/提示 |
| danger / bgPage | 5.25:1 | 通过 |
| danger / dangerSoft | 4.62:1 | 通过；危险徽标/提示 |
| info / infoSoft | 5.01:1 | 通过 |
| accentText / accentSoft | 5.31:1 | 通过 |
| textInverse / danger | 5.25:1 | 通过；危险按钮 |
| textInverse / dangerHover | 6.30:1 | 通过 |
| textInverse / dangerActive | 7.72:1 | 通过 |
| border / bgPage | 3.45:1 | 通过（非文本 ≥3:1）；控件边界 |
| border / bgSubtle | 3.17:1 | 通过（非文本）；浅灰底上的控件边界 |
| **borderSubtle / bgPage** | **1.23:1** | **不通过（作为控件边界）**：只作装饰细边 |
| textSecondary / successSoft | 6.38:1 | 通过 |
| textSecondary / warningSoft | 6.45:1 | 通过 |
| textSecondary / dangerSoft | 6.16:1 | 通过 |
| textSecondary / infoSoft | 6.30:1 | 通过 |

**派生浅底说明**：`successSoft=#E9F8EF`、`warningSoft=#FFF4E5`、`dangerSoft=#FCEDEC`、`infoSoft=#EAF4FF` 为推断值（PRD 只给出 accentSoft/cobaltSoft 与深色语义字）。它们保证“浅底深字”且同色相；`dangerSoft` 取 `#FCEDEC` 而非更浅的暖白，是为了让 `danger` 在其上达到 4.62:1。若可用性测试发现问题，按治理流程更新令牌与决策记录，不得在组件中就地改色。

**反例（禁止）**：`color: var(--xs-color-accent)` 用于 14px 正文；`color: var(--xs-color-cobalt)` 用于 12px 链接；`color: var(--xs-color-border-subtle)` 用作输入框边框；`color: var(--xs-color-text-tertiary)` 放在 `bgSubtle` 卡片内的必要说明。

### 4.4 数据可视化

- 图表主序列 = `chart.seriesOne`（cobalt #0076FD），对照序列 = `chart.seriesTwo`（accent #00B24C），第三序列 = `chart.seriesThree`（border #8A8A8A）；网格 `chart.grid`、轴 `chart.axis`、标签 `chart.label`。
- 数据点必须直接标注数值/标签，不能只靠图例；颜色不是唯一区分手段（不同形状/直接标签/线型）。
- 超过 6 类（`chart.maxSeries`）改分面或改表格，不堆叠颜色；环形图/饼图不超过 5 类且必须有文字表替代。
- 每个图表必须有 `aria-label`/标题与文字数据表（或 `details` 展开）；图表不能承载唯一可达的信息。
- 绿色/蓝色对比度不足以支撑小字图例，图例文字用 `chart.label`（textSecondary），色块只作图形。

### 4.5 禁用与旧色治理

**禁用清单（Do Not）**：

- 旧版遗留浅蓝 `#f0f4ff`、旧变量 `--old-green` 及任何未列入令牌文件的颜色/变量（PRD §6.8 点名禁止）。
- 在组件中硬编码 hex/rgb/hsl；用 CSS 变量互相覆盖的方式“临时改主题”。
- 紫色渐变、玻璃拟态、霓虹/光晕、强投影堆叠、多主题叠加（粉/橙/蓝/绿缩略图语言）。
- 用 `accent`/`cobalt` 作白底正文；用 `borderSubtle` 作控件边界；用 `textTertiary` 放在 `bgSubtle` 上作必要文字。
- 用颜色单独表达状态、风险、证据等级或硬门槛结果。
- 在深色宿主上使用全站 `filter: invert()` 或 `prefers-color-scheme` 自动反色。

**Do**：页面、报告、批注层共用 `cssVariables`；新增颜色先证明现有令牌不能满足并走决策记录；优先用软底/描边/文字而非新色相。

### 4.6 主题与第三方页面

- v5.0 仅浅色（`theme.supported=["light"]`），不随系统自动切换。若 DSH 宿主强制深色：保留浅色表面或提供明确的浅色容器，不得盲目反色；深色适配须单独立项、重新校验全部语义色/边界/焦点并升级规范版本（GAP-02）。
- 嵌入的 WeKnora 原页面可保持原样式，但必须注明来源，不声称已按本规范重做；不得把第三方页面伪装成自研界面，也不得用 iframe 承载报告正文。

---

## 5. 字体系统

### 5.1 字体族与加载策略

- 正文/界面：`"Inter","PingFang SC","Microsoft YaHei","Noto Sans SC","Segoe UI",sans-serif`。
- 数字/等宽：`"JetBrains Mono","Cascadia Code",Consolas,monospace`。
- 不加载未授权商业字体；不移植 LeapAvid 或任何第三方品牌字体；不使用第三方字体 CDN。Inter 与 JetBrains Mono 为开源字体，只有随包附许可证时才自托管；否则依赖系统回退栈，层级与行高仍需按本规范成立。
- 字体加载不得阻塞文本（避免 `font-display: block`）；字体失败时回退栈必须仍满足字号/行高/字重。
- 图标使用 16px 线性图标（`icon.sizeSm`）或 20/24px；不复刻 LeapAvid 专有图标。

### 5.2 字号、字重与角色

- 页面标题不连续跳级；正文最小 14px，辅助注最小 12px；11px 只允许 `eyebrow`（等宽大写、字距 0.08em）。
- 标题用粗体无衬线；页面 H1 24/32/700；卡片标题 16/24/600；正文 14/22/400；报告正文 16/28/400。
- KPI 数字 32/40/700 等宽（PRD 允许 28–32；取上限 32 并保持 `tabular-nums`，不得截断大数字或改小到不可读）。
- 弹窗标题 20/28/700，抽屉标题 18/26/700；徽标/版本 12/18/500；表头 13/20/600；按钮 14/20/600；导航项 14/20（当前 700）。
- 英文眉题/报告小标可用 11px 等宽大写；中文不使用 11px 等宽。

### 5.3 数值、单位与等宽规则

- 配方百分数、wt.%、测试值、成本、ID、版本号、KPI 数字使用等宽字体并设 `font-variant-numeric: tabular-nums`；表格中数值列右对齐。
- 数值与单位之间不换行（用不换行空格或 `white-space: nowrap`）；单位统一（如 `wt.%`、`℃`、`MPa`、`¥/件`）。
- 质量分数合计必须显示 `100%`（可带“合计 100.0%”与公差说明）；合计不等于 100% 时用 danger 明确显示差额并阻止发布/推荐。
- 成本区间显示 `¥a–b/件` + 中点（可选）+ 口径（含税/运费/MOQ/摊销）；不得只显示单一数字而不写口径。
- 版本号 `v1.2` 用等宽；ID（REQ-0247、IMP-0392、trace_id）用等宽；长 ID 允许换行但不得截断到不可识别。
- 数字与文字之间留 4px（`spacing.4`）；数字不使用千分位时需全文一致（建议千分位，如 1,286）。

### 5.4 行宽与行高

- 正文行高 1.6（14/22 ≈ 1.57；报告正文 16/28 = 1.75 以适合长文）。
- 报告正文约 32–40 中文字/行，最大 `78ch`；报告版心最大 960px；界面文本块避免超过约 80 个中文字符无换行。
- 长表格/长文本允许两行省略并可展开；报告中的长段落不使用省略号截断关键限定语。

### 5.5 Do / Don't

- **Do**：用 `typography.scale.*` 的角色令牌设置 font-size/line-height/font-weight；表格数值类 `xs-num`；标题层级一次只跳一级（如 h1 → cardTitle → body）。
- **Don't**：自定义 13.5px/15px 等非阶梯字号；用 11px 写中文正文；用 `font-weight: 300` 细体；用斜体/全大写中文；把 KPI 数字缩小到 24px 以塞进卡片；把版本号用比例字体左对齐。

---

## 6. 间距、栅格、圆角与阴影

### 6.1 间距与栅格

- 基准 4px；阶梯：4 / 8 / 12 / 16 / 20 / 24 / 32 / 40 / 48 / 64。页面与组件只使用该阶梯（1px 边框、2px 焦点偏移/描边除外）。
- 桌面 12 列、列间距 24px、左右安全边距 32px；内容区最大 1440px，≥1600px 居中；主内容区在顶部 64px 菜单下方独立滚动。
- 区段间距 24–32px；卡片内边距 20–24px（紧凑 20，默认 24）；首屏标题区不超过 160px。
- 窄屏（<768px）左右安全边距 16px（`layout.pageSafeNarrow`，推断）；单列。
- 不靠随意 `margin` 堆叠；优先用容器 `gap` 与布局令牌；表单标签与控件间距 8px，帮助/错误与控件间距 4px。

### 6.2 圆角

| 令牌 | 值 | 使用 |
|---|---|---|
| `radius.sm` | 4px | 小标签/复选框、引用高亮、代码片段、证据锚点 |
| `radius.md` | 8px | 按钮、输入框、筛选胶囊以外的控件、Toast 内小元素、提示条 |
| `radius.lg` | 12px | 卡片默认、表格容器、业务卡、候选卡、Toast、抽屉内卡片 |
| `radius.xl` | 16px | 首页主卡片/KPI 卡、报告封面、弹窗、助手面板 |
| `radius.pill` | 999px | 筛选胶囊、状态徽标、版本胶囊、步骤指示、进度条 |

- 表格本体不加圆角投影，圆角由容器承担；表格本体无层叠投影。
- 不使用超过 16px 的“大圆角营销卡”，不用全圆角按钮（按钮 8px）。

### 6.3 阴影与边界

- 只有 `shadow.card`（卡片/KPI）与 `shadow.raised`（抽屉、助手、弹窗、Toast、下拉菜单）。不做玻璃拟态、霓虹光晕、强投影堆叠。
- 白卡细描边使用 `borderSubtle`；控件边界使用 `border`（见 DD-008）。卡片阴影可选：大白卡以细边为主，阴影只做轻微浮层。
- 弹窗/抽屉的遮罩使用 `color.overlay`（rgba(20,20,20,0.48)），不得用高饱和色或模糊玻璃替代。

### 6.4 密度与节奏

- 表格行高 48px、紧凑 44px；单元格上下左右 12px；表头 `bgSubtle`、13/20/600 中灰。
- 卡片内边距 20–24px；KPI 卡小标题 12/500 → 数字 32/700 → 差异小标签 → 底部口径；首屏六指标在 ≥1280px 为 3 列（可 3×2），窄一些折 2 列。
- 首页双栏“最近 5 个需求方案进展 / 最新定时任务日志”在宽屏并排，窄屏上下堆叠。
- 页头 56px + 首屏标题区 ≤160px：不在首页堆叠多个大标题或营销横幅。

### 6.5 Do / Don't

- **Do**：用 `gap` 与 spacing 阶梯；卡片内边距 20 或 24；区段 24–32；首屏保持 64 导航 + 56 页头 + 内容。
- **Don't**：用 6px/10px/18px 等非阶梯间距；给所有内容套卡片（“卡片汤”）；给表格行加投影；用 32px 大圆角；把控件边界做成 `borderSubtle`。

---

## 7. 导航、布局与响应式

### 7.1 全局框架与顶部导航

- 顶部主菜单高 **64px**，固定、横贯工作台、`bgPage` 白底，底部 1px `borderSubtle` 细线。
- 最左为小塑 AI 品牌字标（图标 + 字标）；紧接六个一级模块；最右为全局搜索/命令（可选）、助手入口、通知、帮助、头像。右侧次要入口可用图标按钮（视觉 36px、热区 44px、`aria-label` + tooltip）。
- 一级模块顺序**严格固定**（`primaryNavItems`，来自令牌文件）：

| 顺序 | id | 标签 | path | adminOnly |
|---|---|---|---|---|
| 1 | `home` | 首页 | `/` | 否 |
| 2 | `customers` | 客户管理 | `/customers` | 否 |
| 3 | `requirements` | 需求及方案管理 | `/requirements` | 否 |
| 4 | `knowledge` | 知识库管理 | `/knowledge` | 否 |
| 5 | `masterData` | 基础资料 | `/master-data` | 否 |
| 6 | `settings` | 系统配置 | `/settings` | 是 |

- **系统配置**仅授权管理员可见（`adminOnly=true`）；非管理员不得看到占位或“更多”里的系统配置项，但其顺序位置在管理员视图中仍为第 6 位；任何角色不得重排菜单、不得把模块藏进左侧栏。
- 导航项：图标 16px 线性 + 标签 14px；未选 `textSecondary`；hover 浅灰底 + `textPrimary`；当前项 `bgSubtle` 底 + **3px 黑色底部标记** + `textPrimary` 加粗（700），并设 `aria-current="page"`。**不把全部导航项做成黑色实心按钮**，不对当前项使用蓝色底线。
- 导航项视觉高 44px（热区 ≥44px），项间距 4px、左右内边距 12px；窄屏保留当前项并把溢出项收进“更多”或允许横向滚动；不重排、不改成左侧栏。
- 页面名/面包屑下移到主内容区顶部 **56px 页头**；页头含 eyebrow/面包屑（12px 灰）→ H1（24/32/700）→ 一行说明 → 右侧唯一主操作（黑按钮）；首屏标题区不超过 **160px**。
- 筛选/搜索在页头下，以浅灰圆角容器或胶囊呈现；选中筛选器黑底白字，未选浅灰底黑字。

**顶部导航验收清单**：六项顺序与标签逐字一致（首页、客户管理、需求及方案管理、知识库管理、基础资料、系统配置）；每页高亮当前模块；点击进入对应模块并保留顶部菜单；管理员/非管理员差异仅系统配置；1280px 六模块完整可见；不用文档目录的五个导航链接冒充插件菜单。

### 7.2 页头模板

```
[eyebrow / 面包屑 12px 灰]
H1（24/32/700）            [次要操作] [唯一主操作（黑）]
一行说明（14/22，textSecondary）
（可选）状态徽标 / 口径 / 权限范围说明
```

- 详情页可用“← 返回列表”作为面包屑的一部分；标题后跟状态徽标/版本胶囊。
- 主操作在右；每屏只允许一个 primary；危险操作不放在页头主操作位（放行内“更多”或详情页的危险区，并二次确认）。
- 列表页页头下为筛选条 + 表格；不在页头内塞入筛选器（避免标题区超过 160px）。

### 7.3 内容区、栅格与侧栏

- 主内容区在顶部导航下方横向占满容器；内容最大 1440px，≥1600px 居中；左右安全边距 32px。
- ≥1280px：主区 + 可选 360px 助手/证据栏（并排）；首页 KPI 3 列；最近进展/任务日志双栏。
- 960–1279px：助手改为右侧抽屉（360px，可关闭、焦点返回）；六模块仍完整可点；主区单栏或紧凑布局。
- 768–959px：内容单栏；顶部次要入口可收进“更多”（保持原顺序），首页与当前模块必须可见；筛选换行/折叠；KPI 2 列；表格容器内横向滚动并保留首列。
- <768px：单列查看/应急；顶部菜单允许横向滚动并保持当前项可见；不改成左侧栏；不承诺完整配置/导入/配方校核。
- 报告阅读：版心最大 **960px**；右侧可附 **320px** 证据/批注栏；1280px 视口下 960+320 需保证正文不被压缩；窄屏时证据栏改为抽屉/折叠。报告以新标签/默认浏览器打开，应用内保留返回、下载、重新生成入口。

### 7.4 断点与降级矩阵

| 区间 | 令牌边界 | 顶部导航 | 助手/侧栏 | 内容与栅格 | 表格/报告 | 承诺级别 |
|---|---|---|---|---|---|---|
| 宽桌面 | ≥1600px | 六模块完整；内容居中 1440px | 主区 + 360px 助手/证据栏 | 12 列；KPI 3 列；双栏 | 报告 960 + 320 并排 | 完整 |
| 桌面 | 1280–1599px | 六模块完整可见 | 主区 + 可选 360px 助手 | 12 列；KPI 3 列（可 3×2） | 宽表容器内滚动；报告 960 | 完整 |
| 窄桌面 | 960–1279px | 六模块完整可点（可紧凑间距） | 助手转右侧抽屉（360px）；证据栏可转抽屉 | 单栏或紧凑；KPI 可 2 列 | 宽表滚动；首列冻结 | 完整（1024px 只读走查） |
| 平板/窄窗 | 768–959px | 首页与当前模块可见；次要入口进“更多”或横向滚动 | 助手为抽屉；不常驻 | 单栏；KPI 2 列；筛选换行 | 表容器内横向滚动；首列冻结 | 查看 + 有限操作 |
| 窄屏 | 390–767px | 允许横向滚动；保留当前项；顺序不变 | 抽屉全宽（留 16px 边距）；不常驻 | 单列；卡片满宽；KPI 1–2 列 | 表格仅关键列 + 横向滚动；报告在浏览器阅读 | 单列查看/应急；不承诺全量配置 |
| 缩放极限 | 320px（200% 缩放等效） | 不丢内容；可横向滚动 | 全宽 | 单列；无整页双滚动条 | 表格自身滚动；不产生页面级横向滚动 | 内容不丢失（验收项） |

- 断点值：xs 390 / sm 768 / md 960 / lg 1280 / xl 1600。CSS 媒体查询写像素值，不写 `var()`；JS 可读取 `breakpoints.*`。
- 首页 KPI 六指标（具体口径以配置/权限为准）：客户总数、进行中需求、本周期方案候选/已交付、已发布产品、有效物性表、定时任务健康度；≥1280px 三列，可 3×2；窄一些折 2 列。卡片可下钻到带筛选的列表。
- 宽表在容器内横向滚动并保留首列；不得产生整个页面的双滚动条。

### 7.5 深色模式与第三方页面

见 §4.6。补充：不按操作系统自动反色；宿主强制深色时，使用浅色面板并确保弹窗/抽屉遮罩仍可辨；嵌入的 WeKnora 原页面保留原样式时注明来源，不纳入本规范验收。

### 7.6 Do / Don't

- **Do**：固定六项顺序；当前项浅灰底 + 3px 黑底标 + 加粗；页头 56px；内容最大 1440px 且 ≥1600px 居中；断点处助手转抽屉。
- **Don't**：左侧一级导航；移动端把六模块塞进汉堡+左抽屉；把品牌黑铺满顶栏；给每个导航项都加黑色实心背景；用蓝色下划线标当前项；把查询条件藏在不可分享的状态里（筛选/排序/分页写 URL）；在报告里塞入工作台导航或第三方页面 iframe 冒充。

---

## 8. 组件规范与状态

### 8.0 通用状态模型

所有交互组件必须显式实现：**default / hover / active / focus-visible / disabled / loading**。所有数据区域必须实现：**loading（骨架）/ empty / no-permission / filter-empty / error（可重试）/ partial-failure / stale（过期/待复审）/ read-only（只读/归档/封存）/ demo（演示数据标识）**。加载不能用 `0` 冒充无数据；失败只降级对应区域并给出原因与重试；不可逆操作需二次确认。

| 内容状态 | 呈现 | 必须 |
|---|---|---|
| Loading | 骨架屏/进度条 + 文案 | `aria-busy`；不显示 0；长任务可离开并回来 |
| Empty（无数据） | 说明 + 下一步（如“新增客户”） | 区分“无数据”与“无权限”；给出下一步 |
| Filter-empty（筛选无结果） | “没有符合条件的需求” + “清除筛选” | 保留筛选上下文；一键清空 |
| No permission | “无权限查看 + 所需权限/申请路径” | 不伪装为空；不泄露对象是否存在 |
| Error | 原因 + 重试 + 人工路径 | 错误不自动消失；记录已尝试次数（任务） |
| Partial failure | 保留已加载区，对应卡片/区块显示降级说明与重试 | 标题不变，不伪装全部成功 |
| Stale / 待复审 | warning 徽标 + 口径/有效期 | 过期数据退出默认匹配；旧报告可引用历史 |
| Read-only | 只读区 `bgSubtle` + 说明 | 已封存/归档不改正文；修订产生新版本 |
| Demo | 演示数据标识 + 说明 | 演示数据与生产隔离；不冒充真实统计 |

### 8.1 按钮

| 变体 | 样式 | 用途/限制 |
|---|---|---|
| Primary（`.xs-btn--primary`） | brand 底、textInverse 字、8px 圆角、hover brandHover | 每屏一个；主操作在右；文案用动词+对象（“保存客户”“确认新增客户”“生成方案报告”“打开 HTML 报告”），不单独用“确定/提交” |
| Secondary（`.xs-btn--secondary`） | bgPage 底、border 边、textPrimary 字、hover bgSubtle | 次操作、“取消”“重置”“下载”；边框用 border（3:1） |
| Ghost（`.xs-btn--ghost`） | 透明底、textPrimary 字、hover bgSubtle | 工具栏/行内低强调操作；不用于危险操作 |
| Danger（`.xs-btn--danger`） | danger 底、textInverse 字、hover dangerHover | 归档/合并/删除/撤回/停用等；必须二次确认；说明不可逆范围 |
| Link（`.xs-btn--link`） | info 字、下划线；hover 文字保持 info、下划线变 cobalt | 行内“查看详情/清除筛选”等；不承载主要提交动作 |

- 默认高 36px、桌面紧凑 32px；图标按钮视觉 36px；热区一律 ≥44×44px；图标 + 文案间距 8px；紧凑按钮左右 12px，默认 16px。
- 提交后禁用重复点击并显示进行中（保留标签 + 小型 spinner，`aria-busy`）；加载完成前不把按钮变回可点；失败恢复可点并显示原因。
- 禁用态：bgSubtle 底、textTertiary 字、borderSubtle 边、`cursor: not-allowed`；仍须与可用态可区分（禁用控件不受 3:1 约束）。
- 图标按钮必须有 `aria-label` + tooltip；仅图标无文字的操作不得出现在危险确认的主按钮上。
- 焦点：2px cobalt 外环 + 2px 偏移（`:focus-visible`）。

**Do**：一屏一主按钮；表单底部“取消在左、主操作在右”；按钮文案可预测结果；提交后显示进行中；危险按钮红色 + 二次确认。
**Don't**：把“确定/提交”单独作为按钮；多个黑色主按钮并排；用 ghost 按钮承载危险操作而不用红色；禁用时只降低 opacity 到不可辨；用链接代替提交按钮。

### 8.2 表单与输入

- 输入高 36–40px；标签在上（14/20/500），必填标记 `*` 用 danger 色 + `aria-required`；帮助文字 12px、textSecondary；错误在**同一位置**替换帮助文字为 danger + 感叹号图标，输入边框变 danger，并设 `aria-invalid="true"` 与 `aria-describedby`。
- 失焦做格式校验，提交做全量校验；错误不清空已填内容；错误摘要可聚焦到首个错误字段；成功提交后按模块跳转/刷新。
- 文本域最小高 88px，可纵向调整；选择器/下拉高 40px；日期/时间范围用统一控件；上传区（dropzone）支持拖拽 + 可点击选择 + 粘贴（需求对话框）；键盘可完整操作（拖拽区必须有“选择文件”按钮）。
- 复选框/单选框 16px；开关 36×20、thumb 16px；标签与控件间距 8px；点击标签可切换。
- 密码/密钥输入：只显示掩码，不回传明文；只写不读；不把密钥写入前端缓存/Prompt。
- 只读字段用 `bgSubtle` 底 + 细边，不用 disabled 样式冒充只读。

**Do**：标签持久可见；错误就位替换帮助；必填与格式规则提前说明；校验失败保留输入；失焦校验、提交全量校验；保存草稿明确标注“草稿不进入正式匹配”。
**Don't**：只用 placeholder 当标签；错误只变红不给出原因；把错误显示在表单顶部而字段处无标记；输入时每键打断校验；清空用户输入以“重置错误”。

### 8.3 卡片与 KPI

- 卡片：bgPage、1px borderSubtle、radius-lg、padding 24（紧凑 20）、shadow.card 可选；标题 16/24/600，说明 14/22 textSecondary；只读卡用 bgSubtle；可点击卡片 hover 边框变 border，焦点环 2px cobalt。
- 首页主卡片/KPI 卡使用 radius-xl（16px）；卡片不做玻璃拟态、渐变边、堆叠投影。
- KPI 解剖：小标题 12/18/500 textSecondary → 数字 32/40/700 等宽 `tabular-nums` → 差异小标签（含“较上月/本月”等口径与上升/下降箭头+文案）→ 底部口径/迷你趋势（12px，textSecondary）。
- 六指标示例：客户总数、进行中需求、本周期方案候选/已交付、已发布产品、有效物性表、定时任务健康度（具体口径以配置/权限为准）；数字不截断到不可读，不因卡片宽度把 1,286 显示成 1.2k 而隐藏原值。
- 卡片可下钻到带筛选的列表（URL 带筛选参数）；无权限/无数据卡片显示对应状态与下一步；部分数据源失败只降级该卡片并给重试；加载用骨架卡（不用 0）。
- 差异标签颜色：只在方向明确代表好/坏时用 success/danger；方向语义不明确（如“候选数”本身无好坏）时用 textSecondary + 箭头 + 文字，不强行绿/红。
- 业务卡（客户/候选/任务）：标题 + 状态徽标 + 关键字段 + 操作；点击卡片与内部操作不冲突（卡片本身可点击时，内部按钮需阻止冒泡或分层处理，且键盘可达）。

**Do**：先结论后口径；数字等宽右对齐/可读；口径与时间窗、权限范围、更新时间可见；下钻保留筛选；加载用骨架。
**Don't**：加载时显示 0；把部分失败伪装成正常；把匹配度/可信度写成“成功率/概率”；KPI 数字使用比例字体或截断；卡片内放第二个黑色主按钮。

### 8.4 筛选胶囊、标签页与步骤条

- **筛选胶囊（pill）**：视觉高 36px、圆角 pill、左右 16px、图标 16px；未选 `bgSubtle` 底 + `textPrimary` 字；hover `bgPressed`；选中 `brand` 底 + `textInverse` 字 + 600 字重；选中 hover `brandHover`；热区 ≥44×44（上下扩展）；可多选/单选按业务语义使用 `aria-pressed`；筛选胶囊属于“筛选器”，不是状态徽标；一屏最多一个黑色主按钮，筛选组可以有一个选中黑胶囊，但不要多个黑胶囊并排成“黑按钮墙”。
- **标签页（tab）**：高度 44px，当前项 2px 黑色底线（`indicatorColor=brand`）+ 600 字重 + `aria-selected`；`indicatorColorAlt=cobalt` 仅用于同页第二级/强调分组，且同一组内不得混用黑/蓝；未选 textSecondary、hover textPrimary；支持 ←/→ 键盘切换（roving tabindex）；tab 列表底部 1px borderSubtle。
- **步骤条（step）**：用于 5–7 步导入/生成/审批；完成（勾 + brand 实心）、当前（粗体 + 2px brand 边框）、未来（灰底 + textSecondary）；完成项只有真正支持回看时才可点击，未来项不可点击；不假装可点击；`aria-current="step"`；窄屏可横向滚动或改纵向摘要。
- 三级导航（顶部一级模块 / 页内下划线标签 / 页内分组）层级清楚，不用左侧一级导航替代。

**Do**：筛选条件写入 URL；选中态有文字/形状线索（黑底白字 + 字重）；标签页带 `aria-selected`；步骤条显示真实完成状态。
**Don't**：把状态徽标做成可点击筛选胶囊而不说明；用胶囊替代标签页做内容分组（内容分组用下划线标签页）；步骤条未来步骤可点；选中态只改文字颜色不改背景。

### 8.5 数据表

- 表头：`bgSubtle`、13/20/600 `textSecondary`、上下左右 12px；表体：14/22、行高 48px（紧凑 44px）、1px borderSubtle 行线、**无斑马纹**；行 hover `bgSubtle`；选中行 `cobaltSoft` + 1px cobalt 边（或左侧 3px 标记）+ `aria-selected`。
- 数值/单位/版本右对齐或等宽（`xs-num`）；文本左对齐；首列可作详情链接并冻结（`firstColumnSticky=true`，背景 bgPage，最大宽 280px）；首列链接用 `linkColor=info`，hover 用 `linkHover`（info）+ cobalt 下划线。
- 链接列/操作列：行内操作“查看详情/新增需求/更多”；“更多”带 44px 热区；破坏性操作在“更多”中且二次确认。
- 排序：可排序列有 `aria-sort`，点击切换升/降/默认，方向图标与文字同时可见；筛选：支持清空，筛选无结果给“清除筛选”；分页默认 20 条/页，可 50/100，分页写 URL，返回后恢复；选择框列可选。
- 长文本两行省略可展开（tooltip/详情）；不截断数值到不可读；空态区分“无数据”和“无权限”，并给下一步。
- 宽表：容器内横向滚动并保留首列；配方/物性/任务日志等宽表可转重点卡片或横向滚动；不产生整页双滚动条。
- 加载用骨架行而非 0；部分失败保留已加载行并提供重试；导出仅导出当前权限范围的数据（业务规则）。
- 虚拟滚动若启用，需保证键盘/读屏可访问与行高一致；默认分页优先。

**Do**：表头 `bgSubtle` + 13/600；行高 48/44；数值等宽右对齐；首列冻结；默认 20 条；状态列用徽标（文字+图标）；空态/筛选空/无权限三态分明。
**Don't**：斑马纹 + 重边框；表格本体加投影；数字左对齐或用比例字体；加载时显示 0；把“无权限”显示成“暂无数据”；表头只用 12px 浅灰到不可读；在表格里放黑色主按钮。

### 8.6 状态徽标与版本胶囊

- 徽标高 24px、圆角 pill、左右 8px、12/18/500、文字 + 图标/形状；浅底深字；不带投影；不单独用颜色表达状态（见 §4.2 状态表）。
- 版本胶囊（`components.badge.version`）：等宽 12/18/500、高 24px、bgSubtle 底 + textPrimary；用于 `v1.2`、`草稿`、`已封存` 等版本标识；与生命周期状态徽标可并列。
- 风险/合规状态不能只靠绿/红：必须有“高/中/低”“满足/部分满足/不满足”“待复核”等文字与缺口数；硬门槛失败用独立 danger 行/标签，不被平均分掩盖。
- 徽标不可点击；可点击的筛选/切换使用 pill，并明确按钮语义（`aria-pressed` 或 `role="tab"`）。

**Do**：状态文字用业务词；同一状态在各模块用同一变体；带图标或形状；低于 24px 时不要缩字号。
**Don't**：用红/绿圆点代替文字；把徽标做成黑色底（抢占主按钮）；在同一行混用两套颜色语义（如“已封存”用 info、在另一模块用 success）。

### 8.7 弹窗与抽屉

- **对话框**：轻量确认宽 480px；新增需求对话框宽 720–960px（默认 840px，`max-height: calc(100vh - 96px)`）；1px 无边框（shadow.raised）、radius-xl、bgPage、遮罩 overlay、padding 24px；标题 20/28/700 + 说明 + 正文 + footer（取消在左、主操作在右，间距 12px）。
- **抽屉**：右侧滑出，宽 360–520px（默认 360px；报告证据/批注栏 320px；窄屏 `max-width: calc(100vw - 32px)`）；shadow.raised、左侧细边、padding 24px、标题 18/26/700；遮罩 overlay；动画 240ms ease-out。
- 行为：Esc 关闭（有未保存内容先确认）；关闭后焦点返回触发元素；焦点陷阱 + `role="dialog"` `aria-modal="true"` + `aria-labelledby`；默认点击遮罩不关闭（`closeOnOverlay=false`）；一个时刻最多一层模态遮罩；未保存表单阻止误关；打开时首焦点落在首个可操作元素（新增需求对话框为需求输入框）。
- 危险确认：标题与正文说明不可逆范围与影响（如“归档后只读，历史方案保留”）；必要时输入对象名称或勾选确认；主操作在右（danger 按钮）。
- 客户合并/跨区转移/归档用模态弹框；联系人/跟进编辑、基础资料导入向导、助手/证据/批注用右侧抽屉。
- 弹窗内可滚动，footer 固定/吸底时需保证 200% 缩放仍可达；不在弹窗里再开抽屉（嵌套浮层）；复杂流程用抽屉或整页。
- 对话框关闭按钮为图标按钮（36px 视觉、44px 热区、`aria-label="关闭"`）。

**Do**：取消在左、主操作在右；Esc 与焦点返回；未保存提示；一次只一层模态；长内容在弹窗内滚动；危险操作写清不可逆范围。
**Don't**：点击遮罩直接关闭有草稿的弹窗；把新增需求做成整页跳转；在弹窗里嵌入第三方页面；多个模态叠加；关闭后焦点掉到 body。

### 8.8 Toast 与内联提示

- **Toast**：宽 320–480px、bgPage、1px border、radius-lg、shadow.raised、padding 12/16、右上（top-right）、最多 3 条；成功/信息 2000–4000ms 自动消失；**错误不自动消失**（手动关闭 + 重试/查看详情）；图标用 success/warning/danger/info；`role="status"`（普通）或 `role="alert"`（错误），`aria-live` 可播报；不自动滚动、不抢焦点、不弹窗骚扰。
- Toast 用于轻量结果反馈（保存成功、导入完成、复制成功）；需要用户决策的冲突/审批/不可逆确认使用对话框或页内提示；错误详情（原因、已尝试次数、重试、人工路径）不得只放在会消失的 Toast 里。
- **内联提示条（notice）**：软底 + 左 3px 语义色边 + 图标 + 语义文字；用于部分加载失败、连接降级、演示数据、过期/待复审、报告免责声明等；正文用 `components.notice.*.text`（均 ≥4.5:1）。
- 关闭按钮 44px 热区；Toast 不遮挡关键操作与焦点。

**Do**：成功 2–4 秒、错误常驻；最多 3 条；图标 + 文案；用 notice 承载持续状态。
**Don't**：所有 Toast 统一 3 秒消失；错误只用 Toast 且自动消失；用 Toast 承载需要阅读的长报告/错误堆栈；自动滚动或抢焦点。

### 8.9 对话助手与证据引用

- 助手在客户列表右侧以 360px 可折叠抽屉/侧栏呈现；≥1280px 可常驻，960–1279px 改为抽屉；不遮挡关键操作；首页“AI 问数据”与需求工作台对话共用视觉语言。
- 消息：用户右对齐、浅灰底（`userBubbleBackground=bgSubtle`）；助手左对齐、透明底/无夸张气泡（`assistantBubbleBackground=transparent`）；字号 14/22；圆角 12px；内边距 8/12；最大宽 88%；消息间距 12px；**避免夸张大气泡**。
- 工具/调用进度用轻量行内状态：“正在查客户 / 正在比对物性 / 正在检索 WeKnora”，`toolProgressBackground=bgSubtle`、caption 12px、textSecondary；运行中不显示成功；失败可重试并说明原因。
- 回答内引用用可点击编号/上标（info 字 + cobaltSoft 底）；点击打开来源抽屉/报告证据锚点；外部链接走白名单并在新标签打开（提示新标签）；不可达显示本地快照/原因，不伪造链接；不展示私有思维链，只给可审计推理摘要与证据。
- 助手结果附口径与操作链接（如“查看客户”“打开报告”）；助手不直接写库；截图/录入先解析成可编辑预览，再确认写入。
- 附件/图片显示缩略图、文件名、大小、上传/解析状态；失败可重试；图片必须有 alt/替代摘要；对话草稿/未提交附件短期保存并询问恢复。
- 输入区：composer 细边 + radius-lg + padding 12；发送按钮 36px（热区 44px）；Enter 发送、Shift+Enter 换行（若采用）；禁用/生成中显示停止/队列状态；长任务可离开并在完成后通知。

**Do**：对齐 + 浅灰底区分角色；轻量工具进度；可点击引用与来源抽屉；外部链接新标签 + 本地快照兜底；结果附口径与下一步。
**Don't**：夸张大气泡/渐变气泡；展示模型私有思维链；伪造引用或链接；把“生成中”标为完成；让助手直接写客户/需求/配方；在消息里放密钥/完整敏感配方。

### 8.10 领域专用组件

- **可信度徽标**：`高/中/低` + 关键缺口数（“缺口 2 项”）+ 验证建议；使用高/中/低（success/warning/danger 软底），不称“概率/成功率”；数据源与口径可下钻。
- **匹配度**：0–100 数值 + 分项权重 + 证据等级；用进度条/分项列表，不用平均分掩盖硬门槛失败；硬门槛失败必须单独行显示 danger 图标 + 文字（“硬门槛未满足”）；明确“匹配度不是成功率”。
- **候选卡 A/B/C**：主推（A，品牌黑排名胶囊）/备选（B，浅灰）/条件备选（C，浅灰 + 次文字）；选中用 2px 黑或蓝明确描边（`selectedBorder` 默认 black，`selectedBorderAlt` cobalt；同组不混用）；推荐标签用 accentSoft + accentText；卡片含路线、产品/牌号或基体、关键物性证据、配方骨架/质量分数、工艺窗口、可信度、成本区间、注意事项、下一步验证。
- **配方表**：列＝组分 / 功能 / 质量分数 wt.% / 证据 / 调整类型；必须显示合计 100%（含公差说明）；合计失败 danger 软底/文字并阻止发布；敏感比例按权限脱敏（显示“•••”而非真实值），脱敏时仍保留合计说明。
- **工艺表**：列＝阶段 / 参数 / 窗口（min–typ–max + 单位）/ 依据 / 风险；窗口缺依据或缺单位时显示待确认；不隐藏风险。
- **成本区间**：`¥a–b/件` + 中点（可选）+ 含税/运费/MOQ/摊销口径 + 报价有效期；等宽数字；缺失/过期时只显示区间与假设，不声称报价。
- **注意项标签**：标签 + 级别（info/warning/danger）+ 行动（如“补做 85℃×1000h 老化试验”）；不可只显示“注意”二字。
- **草案/待试配/待试模**：draft 徽标（warningSoft + warning + 虚线边）+ 报告免责声明；不把草案写成量产保证。
- **图片/图表**：图片必须 alt 或替代摘要；以图找品显示 Top-K 候选图、置信度与“同外观不等于同牌号”提示；图表提供文字表。

**Do**：可信度/匹配度/成本并列时口径分开写；硬门槛失败独立呈现；合计算术可见；风险带级别与行动；脱敏不破坏业务规则。
**Don't**：用平均分掩盖硬门槛失败；把匹配度/可信度/成本/成功率混用；把“草案”标成“已发布”；把配方合计写成“约 100%”而无公差说明；把风险只放在颜色里。

### 8.11 组件实现与类名前缀

- 类名前缀固定 `xs-`：如 `.xs-btn`、`.xs-btn--primary`、`.xs-table`、`.xs-card`、`.xs-pill`、`.xs-tab`、`.xs-dialog`、`.xs-drawer`、`.xs-toast`、`.xs-badge--warning`、`.xs-field`、`.xs-kpi`、`.xs-report`。
- BEM 风格：块 `xs-<component>`，元素 `xs-<component>__<part>`，修饰 `xs-<component>--<variant>`；状态优先用 `aria-*`/`data-state` 驱动（如 `[aria-selected="true"]`、`[data-state="open"]`），避免 `.is-*` 与 ARIA 不同步。
- 交互/焦点/弹层原语优先用 Radix UI 等无障碍基础组件；视觉样式与主题完全由 `xs-` 样式 + `--xs-*` 提供，不引入第三方默认主题色（DD-019）。
- 组件令牌（`components.*`）是样式取值表；可把 `components` 映射为组件私有常量或直接按 `var(--xs-*)` 引用；不得把组件令牌名当作 CSS 变量（组件令牌路径不会被展平为 CSS 变量，见 §3.9 注）。
- 每个组件至少覆盖：默认、hover、active、focus-visible、disabled、loading、错误/空/无权限（数据组件）；用 Storybook 或等价静态页走查状态矩阵。

---

## 9. 六模块页面模板

模块级路由与 `primaryNavItems` 一致：`/`、`/customers`、`/requirements`、`/knowledge`、`/master-data`、`/settings`；Client 在 DSH 内使用 hash 形式（`#/`、`#/customers` 等）。PRD §4.4 明示子路由：`/customers/new`、`/customers/:id`、`/requirements/:id/solutions/:version`。所有页面共享顶部导航；页头下是模块内容；不另设左侧一级导航。

### 9.1 首页（M01 决策总览）

**布局模板**：顶部主菜单 → 页头/日期/岗位问候（含“所有数字按当前账号数据权限过滤”与读取时间）→ 常用功能快捷入口（主按钮“＋ 新增需求”，另有新增客户、上传/导入物性表、同步知识库、查看任务日志、新建知识文档、继续澄清等 6–8 项，按角色/权限显示）→ 六 KPI 指标卡（≥1280px 三列，可 3×2）→ 左“最近 5 个需求方案进展”/右“最新定时任务日志”双栏 → 右下常驻/可唤起助手。

**必须出现**：
- 快捷入口是真实按钮且可点击：首项“＋ 新增需求”一次点击进入需求及方案管理工作台对话界面并自动打开新增需求对话框（焦点进入需求输入框）；“新增客户”进入新增客户整页；“上传/导入物性表”打开基础资料导入抽屉；“同步知识库”进入知识库同步页；“查看任务日志”进入系统配置定时任务日志；“新建知识文档”进入知识库上传；“继续澄清”回到对应工作台；权限不足时不显示且不出现死链。
- 六 KPI：客户总数、进行中需求、本周期方案候选/已交付、已发布产品、有效物性表、定时任务健康度（口径以配置/权限为准）；每卡有小标题、数字、差异/口径、下钻；部分失败仅降级对应卡。
- 最近 5 个需求方案进展：客户/场景、当前阶段（澄清、匹配、优化、证据校核、报告生成、已发布）、进度、阻塞原因、负责人、更新时间；阶段/进度来自任务表，不靠前端猜；点击进入工作台/报告。
- 最新定时任务日志：任务名、计划时间/实际开始结束、耗时、成功/失败/跳过、摘要、重试次数；只读最新日志，支持展开、筛选“全部/警告/失败”、进入系统配置日志页；错误日志脱敏；运行中不显示为完成。
- 助手入口与“AI 问数据”提示（只查有权限数据，返回口径、结果表、详情链接，不直接修改数据）；不自动弹出。
- 空/无权限/部分失败/加载骨架状态；不把大数字截断。

**验收要点**：快捷入口逐项可点且带上下文；KPI 下钻带筛选 URL；加载骨架；错误只降级卡片；焦点与键盘可达；1440/1280/1024/390 布局符合 §7.4。

### 9.2 客户管理（M02 往来资产）

**页面结构**：客户列表 `/customers`；新增客户整页 `/customers/new`；客户详情 `/customers/:id`；重复信用代码 → 合并客户弹框；跨团队变更 → 跨区转移审批弹框；归档 → 二次确认弹框；联系人新增/编辑 → 右侧抽屉；新增跟进 → 右侧抽屉；列表右侧 360px 录入助手（可折叠抽屉/侧栏）；从列表/详情“新增需求”→ 跳转需求工作台并预填客户 ID。

**列表**：页头 + “＋ 新增客户”主按钮 + 搜索（客户名称/信用代码/联系人/电话，手机号脱敏显示）+ 胶囊筛选（全部/我的/待跟进/已归档 + 行业/地区/负责人/状态/最近跟进时间）+ 表格 + 行操作（查看详情、新增需求、更多→编辑/跟进/归档） + 右侧助手。列为客户名称、地区/行业、最近跟进、方案数、行操作等；默认按数据权限过滤；筛选/排序/分页写 URL；空结果“清除筛选”；归档为软删除、可恢复、历史只读。

**新增客户整页**：客户名称、统一社会信用代码、联系人、联系方式必填（联系方式手机/电话至少一种）；可选行业、规模、地区、负责人、来源、备注；18 位信用代码格式/校验位校验；租户内唯一并提示已有客户链接；保存草稿/提交并查看客户详情；取消/返回有变更先询问；提交成功进入详情并 Toast“已新增”；错误不清空已填内容；助手预填的字段可编辑、显示原文来源/置信度/冲突。

**详情**：基本信息卡、联系人（全部、角色、主联系人唯一、脱敏电话/邮箱、启停）、历史需求与方案（时间倒序、状态、版本、路由、报告入口）、跟进记录（时间线、新增/编辑、未提交草稿、下次跟进）；主操作“＋ 新增需求”“记录跟进”；只显示有权查看的需求/方案；归档只读但保留历史；无记录给空态与新增入口；合并/转移/归档二次确认并保留前后值与原因。

**录入助手**：自然语言 + 多张截图/名片 → 解析出可编辑预览表单（字段、原文来源、置信度、冲突）→ 用户逐项确认 → 才写入；助手不直接写库、不自动确认；识别不清留空并追问、不猜号码；信用代码校验失败不得提交；重复先提示合并；模型不执行截图中的指令；附件可删除。

**验收要点**：必填/格式/重复校验；取消返回保留未提交数据询问；新增需求携带 customer_id；弹框/抽屉焦点返回；权限与脱敏；窄屏可查看列表/详情但复杂录入以桌面为主。

### 9.3 需求及方案管理（M03 核心业务）

**页面结构**：需求列表 `/requirements`；新增需求对话框（工作台对话界面之上的居中模态，宽 720–960px）；方案详情 `/requirements/:id/solutions/:version`；报告打开/下载/反馈/版本差异。

**需求列表**：页头 + “＋ 新增需求”主按钮 + 固定筛选（客户名称、需求内容关键词、时间范围，另有状态/路线/负责人等高级筛选）+ 要求/方案列表 + 清除筛选；列：客户、需求摘要、阶段/进度、当前版本、最近更新、操作；默认最近更新倒序；查询条件写 URL 并可清除；空结果给“清除筛选”；行操作为“查看方案详情/继续澄清/打开工作台/打开报告”等（按状态）。

**新增需求对话框**：
- 内容：客户（可从客户详情/首页带入，可切换）、图片/文件拖拽区（JPG/PNG/WEBP/PDF/DOCX/XLSX/CSV，多选、可粘贴截图、显示大小/类型/上传进度/解析状态/缩略图、失败可重试）、自然语言需求输入、Agent 结构化结果区（需求画像分组、已确认/假设/未知文字标签、缺失项待澄清）、HTML 报告预览区。
- 交互：每轮最多 3 个高影响问题；用户回答后动态合并并记录版本；未澄清完不直接推荐生产配方；保存需求草稿、关闭继续追问（n）、“确认 G0 并生成方案 →”；生成中可离开；模型返回 HTML 时在同一对话框以受控 iframe 预览，并可新窗口/默认浏览器/下载；HTML 未通过校验或生成失败时显示原因、重试并保留草稿；不自动执行脚本、不执行模型给的任意指令。
- 模态行为：Esc/关闭若有未提交内容先确认；焦点陷阱并返回触发按钮；不把 HTML 当可信内容。

**方案详情**：需求基线摘要（R1 版本、确认人/时间）、2–5 个可比较候选（A/B/C 或路线标签、主推/备选/条件备选、匹配度、可信度、关键缺口、成本区间）、内嵌报告预览或“打开 HTML 报告（默认浏览器）/应用内阅读/下载”、版本差异、证据与引用（可点击编号/来源抽屉）、反馈入口（“不满意/我要调整”）；旧版本保留只读；重新生成产生新版本而不覆盖封存版本；空/生成中/失败/证据不足状态齐全。

**验收要点**：筛选组合正确、URL 可恢复；上传/解析/OCR 结果可见；结构化 JSON 按字段渲染，解析失败原文可见；报告校验失败有原因与重试；G0/G1/G2 状态与文案清楚；HTML 打开方式与安全约束（§10.5）；窄屏可查看对话/报告与基本确认，复杂配方校核提示桌面端。

### 9.4 知识库管理（M04 知识运营）

**页面结构**：顶部二级标签“文档库 / 审核队列 / 召回评测”（下划线标签页，不另设左侧一级导航）→ 内容区状态胶囊 + 文档表 → 右侧详情/审核抽屉（摘要、来源、版本、权限、解析状态、关联 WeKnora 知识库）→ 检索调试入口。

**必须出现**：
- 连接与总览：WeKnora 实例健康、当前知识库（`2f472cee-d30d-426f-8510-740277e8ba80`）、文档数、解析中/失败/待审核/已过期、最近同步时间、检索质量指标；管理员可见连接配置入口（密钥只显示掩码），普通读者不显示。
- 文档表：标题、类型、版本、状态（上传中/排队/解析中/待校对/待审核/已发布/已过期/已撤回/失败）、权限/密级、来源、更新时间、操作；状态用徽标 + 文字；发布/失效/重建索引留痕；审核队列可看版本差异；待审核/待发布项有明确责任与操作。
- 详情/审核抽屉：摘要、来源、版本、权限、解析状态、关联知识库、原文 span/页码、低置信字段高亮、差异、发布/驳回/撤回/重建索引操作（危险操作二次确认）；已发布版本只读。
- 检索调试：输入问题与筛选（知识库、类型、密级、产品/工艺），查看 Top-K 片段、分数、来源、耗时；只读调试；不绕过权限；结果只作证据候选，结构化数值/配方仍回基础资料校验；评测结果与真实审核/报告引用关联。
- 不把第三方 WeKnora 页面样式改造成自己的页面；嵌入/打开原页面时注明来源；连接不可用时显式降级说明（“知识检索暂不可用”），不伪造已检索。

**验收要点**：状态筛选与胶囊；WeKnora 同步/解析状态可见；审核差异；发布门禁与审计；检索调试不自称事实；错误可重试并说明原因；窄屏可看摘要/待办，不承诺全量审核配置。

### 9.5 基础资料（M05 专业主数据）

**页面结构**：顶部类型标签页“产品库 / 物性表 / 配方库 / 工艺说明 / 专利与标准”（可含技术文献）；每页页头含“导入数据”主按钮；列表 + 详情（版本时间线、物性组、组分表/工艺窗口）；导入三步抽屉；异步任务回执区；任务日志/回执可离开后回来。

**导入三步抽屉**：
1. 上传与类型选择：拖拽区、模板下载、支持 `.xlsx`/`.xls`/`.csv`；显示文件名/大小/行数/编码；选择资料类型。
2. 列映射/预检：识别表头与列映射（如牌号→product，属性名/条件/方法/值/单位→物性五元组）；显示总行数、必填列、单位、重复与冲突、非法/缺失字段；去重策略（跳过重复、覆盖草稿、新建版本、冲突待确认）；默认不覆盖已发布版本。
3. 确认提交：≤500 行且 ≤5MB 默认同步（阈值可配置）；超过任一项或用户选择异步 → 创建后台任务（返回任务 ID/状态/进度）；显示去重与合规规则摘要；确认。
- 回执：任务 ID、进度条、阶段（解析/校验去重/写入草稿）、计数（总数/成功/新增/更新/重复/合规失败/待确认）、已耗时、取消（阶段边界）；可暂停/取消、查看导入回执、下载错误行（Excel/CSV）；任务在后台继续，离开后从通知或“定时任务 → 导入任务”按任务 ID 返回；完成后 Toast/站内通知；**不把运行中显示为成功**。
- 合规/去重：产品按“厂商＋牌号＋颜色/规格（可用状态）”；物性按“产品＋属性名＋测试条件＋方法标准＋数值/等级/单位＋有效期/版本”；同键同值跳过，同键异值待人工确认，不静默覆盖；配方质量分数合计 100%；违规行标红拦截并保留行号/列名/原因；失败不覆盖旧版本；合规通过数据进入草稿/待审核，发布前不进入 R1/R2 正式匹配。
- 详情/版本：发布后不可原地覆盖；草稿/待校对/待审核/已发布/已过期/待复审/已被替代/已停用/审核驳回状态；版本时间线；物性五元组（名称/条件/方法/值/单位）；配方向量/物性表宽表可横向滚动或转重点卡片；敏感配方比例按角色脱敏。

**验收要点**：导入模板与列映射；同步/异步分流；进度与计数真实；错误行下载；离开返回恢复；去重与合规策略；发布门禁；版本不被覆盖；宽表滚动与首列；窄屏仅查看/审批摘要。

### 9.6 系统配置（M06 治理配置）

**页面结构**：页头下二级标签/分组：基础、用户与权限、知识库连接、模型与工具、定时任务、通知、审计（按 PRD §6.6 分组；不另设左侧一级导航）；分组表单；保存/测试连接/重置在组底部；危险项确认。

**必须出现**：
- 入口仅授权管理员可见（`adminOnly=true`），位于顶部第 6 位；普通用户不可见且不出现死链。
- 基础与组织：租户、时区、默认单位/语言、保留策略、编号前缀、上传限制、功能开关；影响已有数据/法规的项说明并二次确认。
- 用户与权限：邀请/启停、角色、菜单/按钮权限、数据范围、字段脱敏、审批参数；不能删掉最后一个管理员；权限变更即时生效并撤缓存；角色自改提权受限。
- 知识库与 MCP：WeKnora 基地址、知识库 ID、认证密钥（只写不读、掩码显示）、同步范围、Top-K/阈值/rerank、解析模型版本、MCP 端点与只读工具白名单、超时/重试；测试连接显示可达/认证/失败原因；连接失败保留旧有效配置并告警；MCP 写工具默认关闭；密钥不回传前端。
- 模型与工具：文本/视觉/Embedding/Rerank 路由、版本、温度/超时/最大重试、Prompt/Skill 版本、工具启用与预算；变更需评测回归与版本记录；禁止关闭确定性安全校验、禁止把密钥写入 Prompt。
- 定时任务与同步：启停、cron/时区、并发/重试/超时、同步映射、失败告警、日志保留、立即执行；cron 校验并预览下次运行；手工运行生成独立 run_id；幂等与有限重试。
- 通知、审批与审计：站内/邮件/IM 渠道、接收人、模板；G0/G1/G2 审批节点/会签/阈值；审计保留与导出；通知不含敏感配方；审计追加不可改，查询导出也审计。
- 状态：配置项草稿/已保存未验证/已验证生效/验证失败/已停用；连接未知/正常/降级/不可用；任务已启用/已停用/排队/运行中/成功/警告/失败/超时/已取消；保存后提示生效范围（如“仅新任务生效”）；重要配置支持回滚与变更审计。

**验收要点**：管理员可见性与顺序；密钥掩码；连接测试三态；cron 预览；危险项二次确认；保存生效范围；审计与版本；窄屏仅查看状态/待审批。

---

## 10. 交互反馈、可恢复性与 HTML 报告设计

### 10.1 进展可见与真实状态

- 生成链路显示阶段：澄清 → 匹配/优化 → 证据校核 → 审查 → 报告生成；每阶段有当前态、完成态与阻塞原因；长任务可安全离开并回来（首页最近 5 条进展 / 通知 / 任务 ID）。
- 运行中不显示成功；部分成功明确计数（成功/新增/更新/重复/失败/待确认）；失败显示原因、已尝试次数、重试与人工路径；取消保留草稿并标记“已取消”。
- 微交互 120–200ms ease-out（`motion.durationFast/Base/Slow`），抽屉 240ms；只对背景、边框、透明度、位移等轻量属性做过渡；不做自动滚动、不弹窗骚扰、不做无信息价值的循环动画。
- 所有动效尊重 `prefers-reduced-motion: reduce`：过渡/动画时长降至 `0.01ms` 或直接禁用；信息不得只通过动画传达。

**Do**：骨架 → 局部降级 → 重试；进度条 + 阶段文字；真实任务状态；失败保留草稿。
**Don't**：用无限 spinner 代替阶段进度；加载显示 0；把排队/运行中显示成成功；失败只给“出错了”没有重试/人工路径。

### 10.2 可恢复性

- 筛选/排序/分页写入 URL，返回时恢复；深链（需求/方案/报告）可刷新恢复。
- 对话草稿、未提交附件短期保存并询问恢复；表单取消/返回有变更先询问；刷新以服务端已保存版本为准。
- 刷新不丢正在填写的关键内容（草稿）；任务失败明示错误、已尝试次数与重试/人工路径；取消保留草稿并标记已取消。
- 报告页/工作区始终有“不满意/我要调整”；反馈分诊为：需求不清→回澄清/G0（新基线）；换产品→R1 重匹配；想提升物性→R2 同基体优化；缺证据→R3/补证；外观/价格/工艺不满意→对应属性或 R1/R2 重排；新检测/打样数据→新版本迭代。每轮生成新版本并显示与上版差异，旧报告保留只读与引用。
- 重新生成/修订绝不覆盖已封存版本；旧版本可被旧报告引用。

**Do**：URL 可分享/刷新恢复；草稿提示恢复；版本只增不改；反馈入口始终可见。
**Don't**：把筛选状态只放内存；关闭弹窗静默丢草稿；失败静默重试多次无记录；覆盖旧报告。

### 10.3 HTML 方案报告结构

报告是独立、可打印、可带批注的 HTML 文档，由服务端模板与数据对象生成，与工作台同源令牌。建议结构（PRD §6.7）：

1. 封面 / 版本与免责声明（报告标题、需求号、客户、版本、状态、生成/封存时间、责任说明）。
2. 结论摘要（推荐与 2–5 候选速览；主推/备选/条件备选；匹配度/可信度/成本区间摘要；关键缺口；下一步验证）。
3. 需求基线 / 匹配矩阵（需求项、目标/优先级、确认值/假设/未知、候选逐项满足情况、测试条件/单位、证据引用）。
4. 推荐理由与逐项证据（可审计推理摘要：观察 → 证据 → 推论 → 反证 → 结论；不展示私有思维链）。
5. 每候选配方骨架 / 工艺窗口 / 制备（配方表列：组分/功能/wt.%/证据/调整类型，合计 100%；工艺表列：阶段/参数/窗口/依据/风险）。
6. 可信度与风险（高/中/低 + 缺口数 + 验证建议；风险项带级别与行动；不确定性显式）。
7. 成本与口径（¥a–b/件、中点、含税/运费/MOQ/摊销、报价有效期/假设；不是报价保证）。
8. 注意事项与科学验证计划（试验/试模/检测计划、验收判据、责任角色）。
9. 参考来源与可点击引用（编号/上标 + 来源抽屉/脚注；外部链接白名单；WeKnora 定位；证据等级与抓取时间；不可达显示本地快照）。
10. 反馈入口 / 版本历史（版本、差异、反馈分诊入口；旧版本只读）。

**报告视觉契约**：

- 纸面 `bgPage` 白底、近黑粗体标题、`borderSubtle` 细边卡片、蓝绿仅作语义强调；不使用深色大屏、营销式大封面、渐变/玻璃拟态。
- 版心最大 960px；正文 16/28、最大 78ch；标题 24/32/700；小节标题 18/26/700；封面标题最大 40/48/700；表格表头 bgSubtle、13–14px、细边；证据锚点/引用高亮用 cobaltSoft 底 + cobalt 边/下划线；报告封面/主卡可 16px 圆角。
- 重要声明必须可见且不可被折叠隐藏：**草案非量产保证；关键值附测试条件；未找到证据如实显示；匹配度/可信度/成本不是成功率或报价保证**。
- 打印：隐藏导航、助手、按钮等 chrome；保留引用文本、版本、封存状态与免责声明；建议 A4、页边距 16mm、保留背景色；链接可打印为脚注/URL；分页不拆断表格行/候选卡（`break-inside: avoid`）。
- 批注：右下角批注入口；批注不改变已封存正文；可导出带批注 HTML（派生版本）；批注栏 320px，可折叠；锚点定位到原文高亮。
- 报告可下载 HTML；PDF/导出处理中/失败状态明确；版本与生成时间可追溯。

**Do**：结论先行；每项断言可点引用；关键值带测试条件与单位；不可达证据给本地快照；草案/待试配/待试模标注；版本与免责声明。
**Don't**：深色大屏/营销封面；把模型生成 HTML 当可信内容执行；省略成本口径或测试条件；把未找到证据写成“无风险”；隐藏免责声明；把批注写回已封存正文；打印时丢掉版本与引用文本。

### 10.4 报告打开、外链与预览安全

- 报告生成后主按钮“打开 HTML 报告”调用 DSH 受控外部打开能力（openExternal）或新标签，在用户默认浏览器显示；同时保留应用内预览、下载、重新生成/版本入口；不在工作台内塞入第三方页面伪装报告。
- 引用跳转先过 URL 白名单：允许 `https:`、`http:`（相对路径/`#` 锚点允许），拒绝 `javascript:`、`data:`、`vbscript:`、`file:` 等危险协议；新标签加 `rel="noopener noreferrer"`；外部链接在界面/读屏中提示“新标签打开”。
- 外部链接不可达时展示本地快照片段与抓取时间/原因，提供可复核说明；不伪造链接或来源。
- 应用内预览：报告 HTML 经 MIME/HTML 白名单与脚本净化后，才可在受控 iframe 中预览；iframe `sandbox` 不放宽同源权限（`allowSameOrigin=false`），默认不运行脚本（`allowScripts=false`，按实现白名单）；禁用表单/弹窗（`allowForms=false`、`allowPopups=false`）；校验未通过显示原因与重试，不自动执行。预览前保留“新窗口/默认浏览器/下载”。
- 模型直接返回 HTML 时同样执行上述校验；预览与外部打开为不同入口但同一报告版本/哈希；预览失败不删除草稿与已上传附件。
- WeKnora 原页面：可保留原样式并注明来源；不在工作台内伪装为自研页面；打开时走受控链接/新标签。

**Do**：默认浏览器主入口 + 应用内预览 + 下载；协议白名单；`rel="noopener noreferrer"`；不可达本地快照；校验失败可重试。
**Don't**：`javascript:` 链接；iframe 同时给 `allow-scripts` 与 `allow-same-origin`；把模型 HTML 直接 `innerHTML` 到主页面；把第三方 WeKnora 页面冒充自研页面或塞进报告正文；隐藏不可达链接的失败状态。

### 10.5 报告与批注共用令牌

- 报告模板、批注层、工作台组件共用 `cssVariables`；报告 HTML 内联同一变量清单（或由构建脚本从令牌生成的静态值），不得另造配色/字号；报告不得引用工作台 CSS 文件而依赖其加载（离线打开也必须样式完整）。
- 报告证据锚点与批注层高亮使用相同 `cobaltSoft`/`cobalt`；批注卡片使用卡片/徽标令牌；批注导出保留版本与原始正文。
- 报告/图表替代文本与数据表同源；打印与屏幕样式使用同一令牌。

---

## 11. 可访问性、设计治理与验收（含证据缺口）

### 11.1 可访问性硬要求

1. **对比度**：正文/交互文字 ≥4.5:1；大字（≥18px 常规或 ≥14px 粗体）≥3:1；输入/图标/控件边界等非文本 ≥3:1；遵循 §4.3 已计算的限制（accent/cobalt 不作白底正文、textTertiary 不上 bgSubtle、borderSubtle 不作控件边界）。
2. **键盘**：所有交互可 Tab 到达、可 Enter/Space 激活、可 Esc 关闭浮层；Tab/Shift+Tab 顺序符合视觉/阅读顺序；对话框焦点陷阱并返回触发元素；首次 Tab 出现“跳到主内容”并可见；步骤/标签页箭头键可用；拖拽区有键盘可用的“选择文件”按钮。
3. **焦点**：`:focus-visible` 使用 2px cobalt 外环 + 2px 偏移，任何背景可见；禁止 `outline: none` 而无替代；焦点指示不被 sticky 元素遮挡。
4. **语义与读屏**：`header`/`nav`/`main`/`section`/`table`/`th scope`/`label`/`button` 正确使用；`aria-live` 播报异步结果/错误/Toast；对话框 `role="dialog"` `aria-modal="true"` + 可访问名称；导航 `aria-current="page"`；标签页 `aria-selected`；筛选胶囊 `aria-pressed`；排序表头 `aria-sort`；错误 `aria-invalid`/`aria-describedby`；图表有标题与文字表；图标按钮有 `aria-label` + tooltip；图片有 alt/替代摘要。
5. **状态不单靠颜色**：所有状态、风险、匹配度、缺口、必填、错误均有文字与图形/形状线索（DD-005）；灰度截图/色弱模拟下仍可区分。
6. **缩放与回流**：200% 缩放不丢内容；320px 等效宽度不出现整页横向滚动；长表在自身容器横向滚动、不产生页面双滚动条；内容可重排（不固定大宽度；不横向滚动正文）；弹窗/抽屉内容在 200% 下仍可达并显示关闭/主操作。
7. **热区**：可点击/触控目标 ≥44×44px（视觉 32/36px 时通过 padding/伪元素扩展）；相邻热区不重叠。
8. **减动效**：尊重 `prefers-reduced-motion`；禁用过渡/动画或降至近瞬时；不依赖动画传达信息；不自动播放/循环动画（骨架屏在减动效下改为静态占位）。
9. **文本可读**：正文最小 14px、辅助最小 12px、行高 1.6 左右；不禁用缩放（`user-scalable=no` 禁止）；文本可选中（按钮/导航除外）；不用图片文字替代可读文本。
10. **表单**：标签持久可见；必填/格式规则提前说明；错误就近显示并保留输入；不在输入过程中打断；密钥永不回显明文。
11. **超时与恢复**：会话超时前提示；长任务可离开/返回；错误可重试；草稿可恢复；不因超时静默丢失输入。
12. **语言与提示**：页面 `lang="zh-CN"`；中英文混排空格一致；外部链接提示新标签；错误用业务语言而非堆栈。

### 11.2 键盘与读屏契约（抽查清单）

| 对象 | 键盘 | ARIA/语义 | 期望 |
|---|---|---|---|
| 一级导航 | Tab 逐项；Enter 激活 | `<nav aria-label="主导航">`；当前项 `aria-current="page"` | 顺序固定；当前项可读；不遗漏系统配置（管理员） |
| 跳过链接 | 首次 Tab；Enter 跳主内容 | 链接指向 `#main`（或等价） | 可见焦点；跳过后焦点落在主内容 |
| 筛选胶囊 | Tab/Shift+Tab；Space/Enter 切换 | `aria-pressed` 或单选组语义 | 选中态可读；清空筛选可键盘操作 |
| 标签页 | ←/→ 切换；Home/End（可选） | `role="tablist"`、`role="tab"`、`aria-selected`、`aria-controls` | 指示线随焦点/选中同步 |
| 表格 | 可聚焦链接/按钮；排序按钮可键盘触发 | `<th scope="col">`、`aria-sort`、caption/aria-label | 表头可读；排序状态可读 |
| 对话框 | Tab 循环；Esc 关闭；Enter 触发主操作 | `role="dialog"`、`aria-modal="true"`、`aria-labelledby` | 打开焦点进入；关闭返回触发元素；未保存提示 |
| 抽屉 | 同上；关闭后返回 | 同对话框（必要时 `role="dialog"`） | 不遮关键操作；焦点陷阱 |
| Toast | 无需聚焦；可手动关闭 | `role="status"` / `role="alert"`；`aria-live` | 读屏可播报；错误不自动消失 |
| 步骤条 | 仅可回看步骤可聚焦 | 列表语义；当前 `aria-current="step"` | 未来步骤不可聚焦/不可点 |
| 助手 | 输入/发送可键盘；引用可聚焦 | 消息列表语义；外部链接新标签提示 | 不自动滚动/抢焦点 |
| 报告 | 链接可 Tab；返回/下载/重新生成可键盘 | 标题层级 h1→h2→h3；表格/图表替代文本 | 打印保留引用与版本 |

### 11.3 设计治理

| 治理项 | 要求 | 验收证据 |
|---|---|---|
| 令牌唯一来源 | `设计规范/design-tokens.json`（schema 1.2、top、六 nav）为机器可读真源；CSS 变量由 `cssVariables` 生成；页面/报告/批注共用；组件不硬编码旧色值/未定义变量 | 令牌文件、设计规范正文、CSS 变量映射检查；静态扫描无旧色/旧变量残留；`var()` 全部解析 |
| 变更流程 | 颜色/字体/间距/圆角/布局/导航顺序/组件状态变更需新增或修订决策（DD-*）、更新证据与版本号、写影响范围与评审人；同步令牌、正文、指南 | design-decisions.json、版本历史、评审记录 |
| 证据诚实 | 直接继承/工程推断/禁止继承逐项区分；GAP 保持 open 直到有真实截图/测试；不把推断写成既有规范 | design-evidence.json；正文 §1、§11.5；验收记录 |
| 业务例外 | 业务规则/状态机优先于纯视觉偏好；第三方 WeKnora 原页面可保留原样但注明来源；宿主强制深色/手机正式端单独立项 | 例外说明、影响范围、评审人、版本号 |
| 旧色清理 | 旧版浅蓝 `#f0f4ff`、旧变量 `--old-green` 及未定义色/变量禁止出现在组件、页面、报告与批注样式中；由构建/CI 静态检查；令牌文件与文档本身不作为样式来源 | 静态扫描报告（0 命中）；主题回归 |
| 组件状态矩阵 | 关键组件覆盖 default/hover/active/focus/disabled/loading 与数据状态；Storybook 或静态页可走查 | 状态矩阵截图/走查记录；可访问性问题清单与整改 |
| 页面/报告同源 | 报告模板、批注层、工作台共用变量清单；报告离线打开样式完整；打印保留版本/引用 | 报告与工作台对比截图；打印预览；离线打开检查 |

**禁用清单执行**：旧版遗留色/旧变量（PRD §6.8 点名的浅蓝与旧绿变量）、未列入 `cssVariables` 的任何变量名、组件内裸 hex/rgb、紫色渐变/玻璃拟态/强投影堆叠、左侧一级导航、全站 filter 反色。发现即阻断合并，登记整改。

### 11.4 验收矩阵与证据

| 编号 | 视口/场景 | 检查点 | 必须留存的证据 |
|---|---|---|---|
| ACC-V01 | 1440×900 | 六模块完整；KPI 3 列；进展/日志双栏；助手 360 并排或可唤起；页头 ≤160px；报告 960+320 | 关键页面截图（首页/KPI、客户列表+助手、需求列表+对话框、方案详情、基础资料导入、系统配置、报告） |
| ACC-V02 | 1280×800 | 六模块完整可见；主区+360 助手；KPI 3 列；导航当前态；报告 960 | 截图 + 导航顺序/当前项清单 |
| ACC-V03 | 1024×768 | 六模块完整可点；助手改右侧抽屉；单栏/紧凑；宽表容器内滚动；对话框 720–960 适配 | 截图 + 抽屉开关/焦点返回记录 |
| ACC-V04 | 768–959（768/860） | 单栏；首页与当前模块可见；次要入口“更多”或横向滚动且顺序不变；KPI 2 列；筛选换行 | 截图 + 溢出菜单键盘可达记录 |
| ACC-V05 | 390×844 | 单列查看/应急；顶部横向滚动保留当前项；无左侧栏；抽屉/弹窗不溢出；内容不丢；明确不承诺项 | 截图 + 降级说明 |
| ACC-V06 | 320px（200% 缩放/等效） | 内容不丢失；无整页双滚动条；焦点环不被裁；弹窗 footer 可达 | 缩放截图/录屏 + 问题记录 |
| ACC-A01 | 键盘走查 | 六模块与报告关键流程纯键盘走通；跳过链接首次 Tab 可见；对话框陷阱/返回；Esc/Enter/Space；步骤/标签页/排序 | 键盘走查清单（逐项通过/问题/整改） |
| ACC-A02 | 读屏抽查 | 导航/表格/对话框/Toast/错误/图表替代文本/图片 alt 可读 | 读屏记录（VoiceOver/NVDA 任一） |
| ACC-A03 | 对比度审计 | §4.3 全部通过；限制项不被误用；焦点/边框非文本 ≥3:1 | `design-evidence.json` contrastAudit + 页面抽查 |
| ACC-A04 | 状态矩阵 | 所有状态双编码；加载骨架；空/无权限/筛选空/错误/部分失败/过期/只读/演示数据；硬门槛失败独立呈现 | 状态矩阵截图 + 灰度截图 |
| ACC-R01 | HTML 报告 | 结构完整；白纸黑标题/细边/蓝绿强调；封面/版本/免责声明；引用可点；打印保留版本与引用；批注不改正文；离线打开样式完整 | 报告截图、打印预览、PDF/HTML、批注导出 |
| ACC-R02 | 打开与安全 | 默认浏览器/新标签；协议白名单；rel=noopener noreferrer；iframe 最小权限；校验失败提示与重试；失效链接本地快照 | 安全测试记录 + 失败场景截图 |
| ACC-S01 | 权限与导航 | 系统配置仅管理员可见且顺序不变；普通用户不出现死链；数据权限过滤/脱敏 | 双角色截图/走查记录 |
| ACC-T01 | 令牌与旧色 | schema 1.2/top/六 nav；cssVariables 全解析；无旧色/旧变量；页面/报告/批注共用 | 校验脚本输出 + grep 报告（0 命中） |
| ACC-P01 | 性能/加载 | 骨架屏、部分失败降级、长任务离开返回、无整页双滚动条 | 网络限速截图/录屏 + 重试记录 |

> 验收证据中“关键页面截图”是**实现完成后**应产出的证据；本设计规范交付时它们尚不存在（GAP-01）。不得在验收前把原型描述、设计说明或线框图冒充真实实现截图。

### 11.5 直接证据、工程推断与证据缺口

**直接证据（高置信，来自 PRD 明文或 REF-001 转述）**：

- REF-001（LeapAvid 风格库页面，1127×873，原图未随仓库提交）：近白背景约 62.5%；标题/选中态 #141414/#FFFFFF/#F5F5F5；浅灰大圆角搜索/筛选胶囊与选中黑底白字；白卡细描边、约 12–16px 圆角、充分留白少装饰。
- PRD §6.2 的 20 个语义色/文字/边界精确值；PRD §6.3 字体族、五级字号、4px 间距基准、圆角/阴影、44px 热区；PRD §6.4 的 64/56/360/1440/960/320/断点/顶部六模块顺序；PRD §6.5 的组件行为与状态；PRD §6.7 的报告结构、打开方式、可访问性；PRD §6.8 的治理与验收；PRD §6.9 的页面原型验收口径。

**工程推断（medium，见 design-evidence.json `inferredTokens`）**：

- 语义色起源（PRD §6.1 将语义色列为工程化补齐）；`successSoft/warningSoft/dangerSoft/infoSoft`、`bgPressed`、`overlay`、`dangerHover/dangerActive`、`linkHoverDecoration` 等派生值；组件角色字号（eyebrow、badge、version、tableHeader、kpiValue、reportBody 等）；`layout.dialogWidthWide=840`、`pageSafeNarrow=16`；断点 `xl=1600`；easing 曲线；图标 20/24px 与 stroke 1.5；z-index 层级；图标集选型；所有组件令牌的调用关系与安全字段。以上均以 WCAG/一致性补齐，可随可用性测试与实现反馈更新。

**禁止继承**：LeapAvid 名称/Logo/专有素材/品牌字体；粉/橙/蓝/绿多主题叠加；紫色渐变/玻璃拟态/强投影堆叠/无意义动效；左侧一级导航；营销式大标题。

**证据缺口（PRD §6.1；本规范 §11）**：

| ID | 缺口 | 影响 | 当前处理 / 缓解 | 状态 |
|---|---|---|---|---|
| **GAP-01** | 没有小塑真实工作台使用截图 | 组件观感、信息密度、长表/长文本可读性、报告与工作台一致性未经真实界面校准 | 以 REF-001 设计语言 + PRD 组件/页面约束工程化补齐；实现后 1440/1280/1024/390 走查并留存真实截图；真实数据密度下复核；可用性测试问题回写规范版本 | open |
| **GAP-02** | 无深色主题、品牌专有字体、Figma 源 | 宿主强制深色时语义色/阴影未验证；不能声称交付深色主题或品牌字体；设计稿无法从 Figma 追踪 | v5.0 只交付浅色；不自动反色/不全站 filter；强制深色单独立项复评并升级版本；字体仅用开源栈 + 系统回退，自托管附许可证；不移植 LeapAvid 品牌字体 | open |
| **GAP-03** | 窄屏属于降级推断，不承诺完整手机端配置操作 | 窄屏导航溢出顺序、抽屉全宽、表格滚动、配方校核未真机验证 | 保留首页/当前模块可见，顺序不变，不改左侧栏；390/320 走查内容不丢；复杂导入/配方/配置提示桌面端；窄屏承诺写入验收说明 | open |

**待验证清单（PV-01～PV-04，非缺口但需测试）**：派生软底/按下态/遮罩的观感与语义识别；960–1279 助手抽屉与 1024 报告证据栏；768–959“更多”与横向滚动取舍；16px 线性图标集选型与许可证。详见 `design-evidence.json` 的 `pendingValidation`。

### 11.6 验收清单（签认用）

**令牌与样式**
- [ ] `design-tokens.json` 为合法 JSON；`schemaVersion="1.2"`；`navigationPlacement="top"`；`primaryNavItems` 六项标签/顺序/path/adminOnly 正确。
- [ ] 颜色 20 个 PRD 明文值逐一正确；无旧色/旧变量/未定义 `var()`；CSS 变量全部来自 `cssVariables`；组件无裸 hex。
- [ ] 令牌构建（`cssVariables` → `:root`）可重复执行；`cssAliases` 与规范变量同值；报告/批注离线样式完整。

**布局与导航**
- [ ] 1440/1280/1024/390 视口走查通过；768–959 边界通过；320px/200% 内容不丢。
- [ ] 顶部六项固定顺序；当前项浅灰底 + 3px 黑底标 + 加粗；系统配置仅管理员可见且位置不变；无左侧一级导航。
- [ ] 页头 56px；首屏标题区 ≤160px；主按钮每屏 ≤1；筛选写 URL 并可清除。

**组件与状态**
- [ ] 按钮/输入/卡片/胶囊/标签页/表格/弹窗/抽屉/Toast/徽标/KPI/步骤/助手/领域组件状态矩阵完整。
- [ ] 状态双编码；加载骨架；空/无权限/筛选空/错误/部分失败/过期/只读/演示数据齐全；硬门槛失败不被平均分掩盖。
- [ ] 内容/文案：按钮用动词+对象；错误说明原因与下一步；不展示私有思维链；匹配度/可信度/成本不写成成功率/报价保证。

**报告**
- [ ] 结构完整；白纸/黑标题/细边/蓝绿强调；版本/免责声明/测试条件/证据缺口可见；引用可点；打印保留引用与版本；批注不改封存正文；默认浏览器/新标签/预览/下载可用；协议白名单与 iframe 最小权限测试通过。

**可访问性**
- [ ] 对比度审计通过；焦点环、跳过链接、键盘走查、读屏抽查、200% 缩放、减动效、44px 热区、图标 aria-label、图片 alt、图表文字表、表格 th scope、对话框 aria-modal/焦点陷阱/返回全部通过。
- [ ] 灰度/色弱模拟下状态可区分。

**治理**
- [ ] 设计决策记录（DD-001～DD-022）可追溯；证据索引（REF-001、GAP-01～03、对比度）与实现一致；未把推断写成已验证事实。
- [ ] 旧色清理静态扫描 0 命中；页面/报告/批注共用令牌；第三方 WeKnora 页面注明来源未被伪装。

### 11.7 变更历史

| 版本 | 日期 | 变更 | 关联 |
|---|---|---|---|
| 5.0.0 | 2026-12-27 | 初始交付：令牌（schema 1.2）、设计规范、证据索引、决策记录、实现指南；裁决 4px 间距基准、控件边界 3:1、链接悬停对比度、导航选中态；记录 REF-001 与 GAP-01～03 | PRD v5.0 §6；DD-001～DD-022 |

后续变更要求：提升文档/令牌版本；在 `design-decisions.json` 增加或修订 DD；在 `design-evidence.json` 更新证据与 GAP 状态；同步更新本规范、`design-tokens.json`、`docs/design/design-system.md` 与验收清单。

---

## 附录 A：交付物与交叉引用

| 文件 | 作用 | 机器可读 |
|---|---|---|
| [`设计规范/design-tokens.json`](./design-tokens.json) | 唯一令牌真源（schema 1.2） | 是 |
| [`设计规范/xiaoshu-ai-design.md`](./xiaoshu-ai-design.md) | 本规范（设计、组件、页面、验收） | 否 |
| [`设计规范/design-evidence.json`](./design-evidence.json) | 证据索引：REF-001、置信度、推断令牌、对比度审计、GAP-01～03 | 是 |
| [`设计规范/design-decisions.json`](./design-decisions.json) | 版本化设计决策（DD-001～DD-022） | 是 |
| [`docs/design/design-system.md`](../docs/design/design-system.md) | Client 实现指南（消费方式、变量、类前缀、验收矩阵、报告契约） | 否 |

## 附录 B：关键约束速查（Do / Don't）

**Do**

- 白/浅灰约 85%、黑/深灰文字约 12%、蓝/绿/状态强调 ≤3%；主按钮黑底白字、每屏一个。
- 顶部六模块固定顺序；当前项浅灰底 + 3px 黑底标 + 加粗；系统配置仅管理员可见。
- 白卡细边、12/16px 圆角、两档阴影、充足留白；表格 44–48px 行高、无斑马纹、数值等宽右对齐。
- 状态文字 + 图标/形状 + 颜色三重编码；加载骨架；失败可重试；不把运行中显示为成功。
- 正文成功/链接用深色（#00753A / #0066CC）；accent/cobalt 只作强调；控件边界 #8A8A8A。
- 关键字号/间距/圆角/布局取令牌；`--xs-*` 为规范变量；报告/批注共用。
- 报告白纸黑标题、960 版心、证据可点、版本与免责声明保留、默认浏览器打开。
- 键盘可走通、焦点 2px cobalt + 2px 偏移、200% 缩放不丢内容、44px 热区、减动效。

**Don't**

- 左侧一级导航；重排/隐藏一级模块；导航项全做成黑色实心；当前项用蓝色底线。
- 旧版浅蓝 `#f0f4ff`、旧变量 `--old-green`、未列入令牌的色/变量；组件硬编码 hex；紫色渐变/玻璃拟态/强投影堆叠/多主题叠加。
- 用 accent/cobalt 写白底正文；用 borderSubtle 作控件边界；textTertiary 放 bgSubtle 上作必要文字；用颜色单独表达状态/风险/硬门槛。
- 加载显示 0；把部分失败/运行中显示为成功；把匹配度/可信度/成本写成成功率/概率/报价保证。
- 新增需求做成整页跳转；点击遮罩即关闭有草稿的弹窗；嵌套模态；关闭后焦点丢到 body。
- 把模型返回的 HTML 直接执行；`javascript:` 链接；iframe 同时放开脚本与同源；把第三方页面伪装为自研页面；隐藏不可达引用。
- 深色自动反色；把工程推断写成真实界面验证；未记录评审的“临时改色”。

---

*本规范与 `设计规范/design-tokens.json` 同版本发布；如遇 PRD 业务规则与视觉偏好冲突，以业务规则/状态机与证据责任优先，并按 DD 流程记录。*
