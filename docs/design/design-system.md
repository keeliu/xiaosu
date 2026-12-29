# 小塑 AI 工作台设计系统 — Client 实现指南

> 面向：DSH Client 插件（React/TypeScript）、报告模板、批注层与验收同学。
> 版本：5.0.0 ｜ 日期：2026-12-27 ｜ 对应 PRD v5.0 §6 ｜ 令牌 schema：1.2。
> **真源**：[`设计规范/design-tokens.json`](../../设计规范/design-tokens.json)。完整设计规范：[`设计规范/xiaoshu-ai-design.md`](../../设计规范/xiaoshu-ai-design.md)。证据与缺口：[`设计规范/design-evidence.json`](../../设计规范/design-evidence.json)。决策记录：[`设计规范/design-decisions.json`](../../设计规范/design-decisions.json)。
> 本文是**实现速查**，不替代完整规范；组件细节以规范 §8、六模块模板以 §9、报告以 §10、验收以 §11 为准。

---

## 1. 五分钟接入

1. **发射 CSS 变量**：遍历 `design-tokens.json` 的 `cssVariables` 输出 `:root`（不要只挑颜色；不要展平 `components`）。

   ```js
   import fs from "node:fs";
   const tokens = JSON.parse(fs.readFileSync("设计规范/design-tokens.json", "utf8"));
   const css = ":root {\n" +
     Object.entries(tokens.cssVariables).map(([k, v]) => `  ${k}: ${v};`).join("\n") +
     "\n}\n";
   // 输出路径以 Client 工程为准（示例）：
   fs.writeFileSync("plugins/xiaosu-workbench/src/styles/tokens.css", css);
   ```

2. **引入顺序**：`tokens.css` → 基础样式（reset/typography）→ `xs-` 组件样式。不引入第三方组件库默认主题色；Radix 等只作无障碍/交互原语（DD-019）。
3. **只用 `--xs-*`**：组件内禁止裸 hex/rgb/hsl、禁止未在 `cssVariables` 中出现的变量、禁止旧版变量回流；新代码不要用兼容别名。
4. **类名前缀 `xs-`**：`.xs-btn`、`.xs-table`、`.xs-dialog` 等（见 §3）。
5. **验收前跑校验**：JSON 可解析；schema 1.2；`navigationPlacement="top"`；六项导航顺序/标签/adminOnly；所有 `var()` 可解析；旧色/旧变量 0 命中（见 §8）。

**当前规模**：185 条规范变量 + 185 条无前缀兼容别名 = 370 条 `cssVariables`；21 个组件组、745 个组件叶子令牌；137 个唯一 `var()` 引用。

---

## 2. CSS 变量命名约定（务必对齐）

| 规则 | 说明 | 示例 |
|---|---|---|
| 规范变量 | `--` + `cssPrefix`（`xs-`）+ 令牌路径各段 kebab-case | `color.brand` → `--xs-color-brand`；`layout.topNavHeight` → `--xs-layout-top-nav-height`；`typography.scale.cardTitle.fontSize` → `--xs-typography-scale-card-title-font-size`；`spacing.16` → `--xs-spacing-16` |
| 兼容别名 | 去掉 `--xs-` 前缀的同路径变量，值恒为 `var(--xs-*)` | `--color-brand: var(--xs-color-brand)`；`--spacing-16: var(--xs-spacing-16)`；`--radius-md: var(--xs-radius-md)` |
| 使用建议 | **新代码、报告、批注层统一 `--xs-*`**；无前缀别名仅兼容 PRD §6.2 字面量与旧模板 | 推荐 `var(--xs-color-brand)`；兼容 `var(--color-brand)` |
| 组件令牌 | `components.*` **不发射** CSS 变量，是样式取值表；值引用 `--xs-*` 或字面量 | `components.button.primary.background` = `var(--xs-color-brand)`；`components.button.heightDefault` = `var(--xs-touch-target-button-height)`；`components.table.rowBorder` = `1px solid var(--xs-color-border-subtle)` |
| 禁止 | 把组件路径拼成 CSS 变量（如 `--xs-button-primary-background` 不存在）；`breakpoints` 用 `var()` 写媒体查询 | 媒体查询写 `@media (min-width: 960px)`；JS 可读 `--xs-breakpoints-md`/`breakpoints.md` |
| 颜色 | 20 个 PRD 明文语义色 + 派生状态色；禁止旧版浅蓝/旧绿色变量与任何未列出色值 | 旧色/旧变量清单见规范 §4.5、§11.3；CI 静态扫描必须 0 命中 |

> `components` 消费示例：按钮 `background: components.button.primary.background` 即 `var(--xs-color-brand)`；圆角 `components.button.radius` 即 `var(--xs-radius-md)`。实现时可用组件私有常量承接，但值必须与 JSON 一致；缺令牌先补令牌再编码。

### 2.1 关键令牌速查

**颜色（规范变量；括号为兼容别名去掉 `xs-` 后的形式）**

| 语义 | 规范变量 | 值 | 约束 |
|---|---|---|---|
| 品牌黑 / hover | `--xs-color-brand` / `--xs-color-brand-hover` | `#141414` / `#000000` | 主按钮每屏一个；选中胶囊/导航底标 |
| 品牌浅灰 / 页面底 | `--xs-color-brand-soft` / `--xs-color-bg-subtle` / `--xs-color-bg-page` | `#F5F5F5` / `#F5F5F5` / `#FFFFFF` | 选中导航、表头、只读区、纸面 |
| 按下态 | `--xs-color-bg-pressed` | `#ECECEC` | 中性控件 active（推断） |
| 绿强调 / 成功字 / 成功浅底 | `--xs-color-accent` / `--xs-color-accent-text` / `--xs-color-accent-soft` | `#00B24C` / `#00753A` / `#E9F8EF` | accent 不作白底正文；小字用 accentText |
| 钴蓝 / 钴蓝浅底 | `--xs-color-cobalt` / `--xs-color-cobalt-soft` | `#0076FD` / `#EAF4FF` | 焦点环、选中描边、图表、引用高亮；不作白底正文 |
| 文字 | `--xs-color-text-primary` / `--xs-color-text-secondary` / `--xs-color-text-tertiary` / `--xs-color-text-inverse` | `#141414` / `#595959` / `#737373` / `#FFFFFF` | tertiary 仅白底；bgSubtle 上改用 secondary |
| 边界 | `--xs-color-border` / `--xs-color-border-subtle` | `#8A8A8A` / `#E8E8E8` | 控件边界用 border；subtle 只作装饰细边 |
| 成功 / 警告 / 危险 / 信息 | `--xs-color-success` / `--xs-color-warning` / `--xs-color-danger` / `--xs-color-info` | `#137A46` / `#A35A00` / `#C7362F` / `#0066CC` | 必须配文字/图标；不得只用颜色 |
| 状态浅底 | `--xs-color-success-soft` / `--xs-color-warning-soft` / `--xs-color-danger-soft` / `--xs-color-info-soft` | `#E9F8EF` / `#FFF4E5` / `#FCEDEC` / `#EAF4FF` | 推断值；与同色深字组合均 ≥4.5:1 |
| 危险按钮 hover/active | `--xs-color-danger-hover` / `--xs-color-danger-active` | `#B22F29` / `#9B2823` | 推断值；反白对比度通过 |
| 遮罩 | `--xs-color-overlay` | `rgba(20, 20, 20, 0.48)` | 弹窗/抽屉 |
| 链接文字 / 悬停文字 / 悬停下划线 | `--xs-color-link` / `--xs-color-link-hover` / `--xs-color-link-hover-decoration` | `var(--xs-color-info)` / `var(--xs-color-info)` / `var(--xs-color-cobalt)` | 悬停文字保持 #0066CC；下划线变 cobalt（DD-004） |

兼容别名：`--color-brand`、`--color-brand-hover`、`--color-text-primary`、`--color-bg-subtle` 等（完整映射在 `cssAliases`）。PRD §6.2 字面量全部可用。

**字体与字号**

- `--xs-typography-family-sans`：`"Inter","PingFang SC","Microsoft YaHei","Noto Sans SC","Segoe UI",sans-serif`
- `--xs-typography-family-mono`：`"JetBrains Mono","Cascadia Code",Consolas,monospace`
- 角色变量模式：`--xs-typography-scale-<role>-font-size | -line-height | -font-weight`（mono 角色另有 `-font-family`）。角色：`eyebrow(11/16/600/等宽大写)`、`caption(12/18/400)`、`kpiLabel(12/18/500)`、`badge(12/18/500)`、`version(12/18/500/等宽)`、`label(14/20/500)`、`body(14/22/400)`、`button(14/20/600)`、`navItem(14/20/500)`、`navItemActive(14/20/700)`、`tableHeader(13/20/600)`、`reportBody(16/28/400)`、`cardTitle(16/24/600)`、`sectionTitle(18/26/700)`、`drawerTitle(18/26/700)`、`dialogTitle(20/28/700)`、`h1(24/32/700)`、`kpiValue(32/40/700/等宽)`、`display(32/40/700)`、`displayLarge(40/48/700)`。
- 数值类：`font-family: var(--xs-typography-family-mono); font-variant-numeric: tabular-nums;`，表格数值列右对齐；数值与单位不换行。
- 字体不要从第三方 CDN 加载；自托管须附许可证。禁止 11px 中文正文（eyebrow 除外）。

**间距 / 圆角 / 阴影**

- `--xs-spacing-4 | -8 | -12 | -16 | -20 | -24 | -32 | -40 | -48 | -64`；4px 基准（DD-007）。
- `--xs-radius-sm(4) | -md(8) | -lg(12) | -xl(16) | -pill(999px)`；按钮/输入 8，卡片/表格容器/候选卡 12，首页主卡/KPI/弹窗/助手/报告封面 16，胶囊/徽标/版本 999。
- `--xs-shadow-card`（卡片/KPI，可选）、`--xs-shadow-raised`（抽屉/助手/弹窗/Toast/下拉）；只有这两档，不做强投影/玻璃拟态。

**布局 / 断点 / 层级**

- `--xs-layout-top-nav-height(64px)`、`--xs-layout-page-header-height(56px)`、`--xs-layout-page-header-max-height(160px)`、`--xs-layout-content-max-width(1440px)`、`--xs-layout-content-center-min-width(1600px)`、`--xs-layout-report-max-width(960px)`、`--xs-layout-report-evidence-width(320px)`、`--xs-layout-assistant-width(360px)`、`--xs-layout-drawer-width-min/default/max(360/360/520px)`、`--xs-layout-dialog-width-confirm(480px)`、`--xs-layout-dialog-width-wide-min/wide/wide-max(720/840/960px)`、`--xs-layout-grid-columns(12)`、`--xs-layout-grid-gutter(24px)`、`--xs-layout-page-safe-x(32px)`、`--xs-layout-page-safe-narrow(16px)`、`--xs-layout-section-gap-min/max(24/32px)`。
- `--xs-breakpoints-xs/sm/md/lg/xl` = 390/768/960/1280/1600px；**媒体查询写像素值**。
- `--xs-z-index-base(0)/sticky(10)/nav(100)/drawer(200)/dialog(300)/toast(400)/skip-link(500)`。
- 焦点：`--xs-focus-ring-width(2px)`、`--xs-focus-ring-offset(2px)`、`--xs-focus-ring-color(var(--xs-color-cobalt))`、`--xs-focus-ring-style(solid)`。
- 动效：`--xs-motion-duration-fast(120ms)/base(160ms)/slow(200ms)/drawer(240ms)`、`--xs-motion-easing(cubic-bezier(0, 0, 0.2, 1))`、`--xs-motion-reduced-motion-duration(0.01ms)`。
- 热区/图标：`--xs-touch-target-min(44px)`、`--xs-touch-target-button-height(36px)`、`--xs-touch-target-button-height-compact(32px)`、`--xs-touch-target-icon-button-height(36px)`、`--xs-touch-target-input-height-min/max(36/40px)`、`--xs-icon-size-sm/md/lg(16/20/24px)`、`--xs-icon-stroke-width(1.5)`。
- 图表：`--xs-chart-series-one(var(--xs-color-cobalt))`、`--xs-chart-series-two(var(--xs-color-accent))`、`--xs-chart-series-three(var(--xs-color-border))`、`--xs-chart-grid`、`--xs-chart-axis`、`--xs-chart-label`、`--xs-chart-max-series(6)`。

**组件令牌（21 组；值在 `components.*`，不发射变量）**

| 组件组 | 关键令牌 → 值（示例） |
|---|---|
| `components.iconButton` | `size` → `var(--xs-touch-target-icon-button-height)`；`hitAreaMin` → `var(--xs-touch-target-min)`；`focusRing` → 2px cobalt |
| `components.navigation` | `height` → `var(--xs-layout-top-nav-height)`；`itemActive.background` → `var(--xs-color-bg-subtle)`；`itemActive.indicatorHeight` = `3px`；`itemActive.indicatorColor` → `var(--xs-color-brand)`；`item.fontWeight` → navItem 500；`itemActive.fontWeight` → 700 |
| `components.button` | `primary.background` → `var(--xs-color-brand)`；`secondary.border` → `var(--xs-color-border)`；`danger.background` → `var(--xs-color-danger)`；`radius` → `var(--xs-radius-md)`；`heightDefault` → `var(--xs-touch-target-button-height)`；`disabled.background` → `var(--xs-color-bg-subtle)` |
| `components.input` | `border` → `var(--xs-color-border)`；`borderFocus` → `var(--xs-color-cobalt)`；`heightMin/Max` → 36/40px；`error.color` → `var(--xs-color-danger)`；`dropzone` 背景/虚线边/激活 cobaltSoft |
| `components.card` | `radius` → `var(--xs-radius-lg)`；`padding` → 24px；`paddingCompact` → 20px；`heroRadius` → `var(--xs-radius-xl)`；`border` → `1px solid var(--xs-color-border-subtle)` |
| `components.pill` | `height` = `36px`；`hitAreaMin` → 44px；`background` → bgSubtle；`selectedBackground` → brand；`selectedText` → textInverse；`radius` → pill |
| `components.tab` | `height` = `44px`；`indicatorHeight` = `2px`；`indicatorColor` → brand；`indicatorColorAlt` → cobalt；`fontWeightSelected` → 600 |
| `components.table` | `headerBackground` → bgSubtle；`headerFontSize` → 13px；`rowHeight` = `48px`；`rowHeightCompact` = `44px`；`rowBorder` → `1px solid var(--xs-color-border-subtle)`；`rowSelectedBackground` → cobaltSoft；`pagination.pageSizeDefault` = `20`；`pagination.pageSizes` = `[20, 50, 100]`；`striped` = `false`；`firstColumnSticky` = `true` |
| `components.emptyState` | `iconSize` → 24px；`paddingY` → 48px；标题 cardTitle；说明 textSecondary |
| `components.dialog` | `widthConfirm` → 480px；`widthWide` → 840px（范围 720–960）；`maxHeight` = `calc(100vh - 96px)`；`radius` → xl；`overlay` → `var(--xs-color-overlay)`；`closeOnEsc` = `true`；`closeOnOverlay` = `false`；`unsavedGuard` = `true`；`role` = `dialog`；`ariaModal` = `true`；`zIndex` → 300 |
| `components.drawer` | `widthMin/Default/Max` → 360/360/520px；`widthEvidence` → 320px；`widthMaxViewport` = `calc(100vw - 32px)`；`animationDuration` → 240ms；`shadow` → raised；`zIndex` → 200 |
| `components.toast` | `widthMin/Max` → 320/480px；`position` = `top-right`；`maxVisible` = `3`；`successDurationMin/Max` → 2000/4000ms；`errorAutoDismiss` = `false`；`zIndex` → 400 |
| `components.badge` | `height` = `24px`；变体 `neutral/success/accent/warning/danger/info`（浅底深字）；`version` 用等宽 12/500 + bgSubtle |
| `components.kpi` | `radius` → xl；`paddingMin/padding` → 20/24px；`value.fontSize` → 32px 等宽 700；`delta` 正/负色 → success/danger；`grid.columnsWide/Medium` = `3/2`；`grid.gap` → 16px |
| `components.step` | `indicatorSize` = `24px`；`currentBorder` = `2px solid var(--xs-color-brand)`；`futureClickable` = `false`；`minSteps/maxSteps` = `5/7` |
| `components.assistant` | `width` → 360px；`userBubbleBackground` → bgSubtle；`assistantBubbleBackground` = `transparent`；`bubbleMaxWidth` = `88%`；`panelRadius` → xl |
| `components.progress` | `height` = `6px`；`track` → bgSubtle；`bar` → cobalt；`barSuccess` → accent；`barWarning/Danger` → warning/danger |
| `components.skeleton` | `background` → bgSubtle；`animationDuration` = `1200ms`；`titleHeight/textHeight/kpiHeight` = 16/12/32px |
| `components.notice` | 变体 info/success/warning/danger：软底 + 同色深字 + 左 3px 色边；padding 8/12px；radius 8px |
| `components.report` | `maxWidth` → 960px；`bodyMaxWidth` = `78ch`；`bodyFontSize/LineHeight` → 16/28px；`coverTitle` → 40/48/700；`coverRadius` → xl；`evidenceRail.width` → 320px；`print.hideChrome` = `true`；`linkPolicy`/`iframe` 见 §6 |
| `components.domain` | `credibility.high/medium/low` → success/warning/danger 软底；`matchScore.barHigh/Medium/Low` → accent/warning/danger；`candidate.selectedBorder` = `2px solid var(--xs-color-brand)`（备选 cobalt）；`formulaTotal.pass/fail` → success/danger；`costRange` 等宽；`cautionTag` 三级别 |

> 全部 745 个组件叶子令牌见 `design-tokens.json` 的 `components`；规范 §3.8 有分组计数。

---

## 3. 组件与类名前缀 `xs-`

- **块**：`xs-topbar`、`xs-brand`、`xs-nav`、`xs-page-header`、`xs-filterbar`、`xs-btn`、`xs-icon-btn`、`xs-field`、`xs-input`、`xs-select`、`xs-textarea`、`xs-card`、`xs-kpi`、`xs-pill`、`xs-tab`、`xs-table`、`xs-dialog`、`xs-drawer`、`xs-toast`、`xs-badge`、`xs-step`、`xs-assistant`、`xs-progress`、`xs-skeleton`、`xs-notice`、`xs-empty`、`xs-candidate`、`xs-credibility`、`xs-match`、`xs-cost`、`xs-report`。
- **元素/修饰**：`xs-table__cell`、`xs-btn--primary`、`xs-badge--warning`、`xs-dialog__footer`。
- **状态**：优先 `aria-*` / `data-state`，不要只靠 `.is-*`：`:hover`、`:active`、`:focus-visible`、`:disabled`、`.xs-btn[aria-busy="true"]`、`[aria-selected="true"]`、`[aria-current="page"]`、`[aria-invalid="true"]`、`[data-state="open"]`。
- **图标按钮**：必须 `aria-label` + tooltip；视觉 36px、热区 44px。
- **焦点**（所有交互元素）：

  ```css
  .xs-btn:focus-visible,
  .xs-pill:focus-visible,
  .xs-tab:focus-visible,
  .xs-nav__item:focus-visible {
    outline: var(--xs-focus-ring-width) var(--xs-focus-ring-style) var(--xs-focus-ring-color);
    outline-offset: var(--xs-focus-ring-offset);
  }
  ```

- **每屏一个 primary**（`xs-btn--primary`）；主操作在右；对话框/表单 footer 取消在左。
- **加载**：提交后 `disabled` + `aria-busy="true"`，保留按钮标签并显示小型 spinner；完成前不可重复点。
- **44px 热区**：如 `xs-btn--compact` 视觉 32px，可用 `::after` 透明扩展或上下 padding 使命中区 ≥44px；相邻按钮热区不重叠。
- 组件状态的完整表见规范 §8；六模块页面结构见 §9。

**导航骨架示例**（hash 路由；`aria-current` 驱动当前态）：

```html
<a class="xs-skip-link" href="#main">跳到主内容</a>
<header class="xs-topbar">
  <a class="xs-brand" href="#/" aria-label="小塑 AI 首页">…</a>
  <nav class="xs-nav" aria-label="主导航">
    <a class="xs-nav__item" href="#/" aria-current="page">首页</a>
    <a class="xs-nav__item" href="#/customers">客户管理</a>
    <a class="xs-nav__item" href="#/requirements">需求及方案管理</a>
    <a class="xs-nav__item" href="#/knowledge">知识库管理</a>
    <a class="xs-nav__item" href="#/master-data">基础资料</a>
    <!-- 仅管理员渲染：<a class="xs-nav__item" href="#/settings">系统配置</a> -->
  </nav>
  <div class="xs-topbar__utils">…助手 / 通知 / 帮助 / 头像…</div>
</header>
<main id="main" class="xs-main">
  <header class="xs-page-header">…eyebrow / H1 / 说明 / 右侧唯一主操作…</header>
  …
</main>
```

---

## 4. 导航、路由与页面骨架契约

`primaryNavItems` 固定顺序（令牌 `path` 为无 hash 规范形式；Client 使用 `#` 前缀）：

| order | id | label | path（令牌） | Client hash 路由 | adminOnly |
|---|---|---|---|---|---|
| 1 | `home` | 首页 | `/` | `#/` | 否 |
| 2 | `customers` | 客户管理 | `/customers` | `#/customers`（`#/customers/new`、`#/customers/:id`） | 否 |
| 3 | `requirements` | 需求及方案管理 | `/requirements` | `#/requirements`（`#/requirements/:id/solutions/:version`） | 否 |
| 4 | `knowledge` | 知识库管理 | `/knowledge` | `#/knowledge` | 否 |
| 5 | `masterData` | 基础资料 | `/master-data` | `#/master-data` | 否 |
| 6 | `settings` | 系统配置 | `/settings` | `#/settings` | **是** |

- 顶部菜单 64px 固定；当前项 `bgSubtle` 底 + 3px 黑色底标 + 加粗 + `aria-current="page"`；未选 `textSecondary`；hover 浅灰底 + `textPrimary`。
- 系统配置只对管理员渲染；非管理员不得出现占位或死链，其余五项顺序不变。**不得**重排、不得改成左侧栏或汉堡+左抽屉。
- 页头 56px（eyebrow/面包屑 12px 灰 → H1 24/32/700 → 一行说明 → 右侧唯一主操作）；首屏标题区 ≤160px。
- 筛选/搜索在页头下；筛选条件、排序、分页写 URL（hash query，如 `#/requirements?customer=…&q=…&from=…&to=…`），返回/刷新可恢复；筛选无结果时提供“清除筛选”。
- 六模块模板、字段与交互细节按规范 §9；关键路由/入口不可指向死链。

---

## 5. 可访问性清单（实现自测）

- [ ] 正文/交互文字 ≥4.5:1；大字 ≥3:1；输入/图标/边界/焦点 ≥3:1；不把 accent/cobalt 用作白底正文；不把 textTertiary 放在 bgSubtle 上作必要文字；不用 borderSubtle 作控件边界。
- [ ] 所有交互可键盘到达；Tab/Shift+Tab 顺序正确；Enter/Space 激活；Esc 关闭弹窗/抽屉；对话框焦点陷阱 + 关闭后返回触发元素。
- [ ] 首次 Tab 出现“跳到主内容”链接；`<main id="main">` 为跳转目标。
- [ ] 所有 `:focus-visible` 有 2px cobalt 外环 + 2px 偏移；无 `outline: none` 无替代。
- [ ] 弹窗 `role="dialog"`、`aria-modal="true"`、`aria-labelledby`；导航 `aria-current="page"`；标签页 `aria-selected`；胶囊 `aria-pressed`；排序表头 `aria-sort`；表单错误 `aria-invalid` + `aria-describedby`；Toast `role="status"`/`role="alert"` + `aria-live`。
- [ ] 状态/风险/硬门槛/必填/错误均文字+图标/形状+颜色双编码（灰度截图可辨）。
- [ ] 图标按钮 `aria-label` + tooltip；图片 `alt` 或替代摘要；图表有标题/`aria-label` 与文字数据表。
- [ ] 热区 ≥44×44px（视觉 32/36px 时用 padding/伪元素扩展）；相邻热区不重叠。
- [ ] 200% 缩放/320px 等效宽度内容不丢、无整页横向滚动；长表在自身容器滚动；无页面双滚动条。
- [ ] `prefers-reduced-motion: reduce` 下过渡近瞬时/禁用，骨架屏改静态；不靠动画传信息。
- [ ] 弹窗打开焦点进入首个可操作元素（新增需求为需求输入框）；关闭返回触发按钮；未保存草稿有确认。
- [ ] 表格 `<th scope>`、caption/aria-label；分页/筛选可键盘操作；空/无权限/筛选空三态可读。
- [ ] 上传支持拖拽 + 点击 + 键盘按钮；文件/图片解析状态及失败可读；不把截图里的指令当命令执行。

完整清单与验收口径见规范 §11.1–§11.2。

---

## 6. 视口与验收矩阵

| 视口 | 必须满足 | 证据（实现后） |
|---|---|---|
| 1440×900 | 六模块完整；KPI 3 列；最近进展/任务日志双栏；助手 360 可并排或唤起；页头 ≤160px；报告 960+320 | 关键页面截图：首页、客户列表+助手、需求列表+新增需求对话框、方案详情、基础资料导入、系统配置、报告 |
| 1280×800 | 六模块完整可见；主区+可选 360 助手；KPI 3 列；当前导航态正确 | 截图 + 导航顺序/当前项检查 |
| 1024×768 | 六模块完整可点；助手改右侧抽屉；单栏/紧凑；宽表容器内横向滚动；对话框不溢出 | 截图 + 抽屉开合/焦点返回记录 |
| 768–959（768/860） | 内容单栏；首页与当前模块可见；次要入口进“更多”或横向滚动且顺序不变；KPI 2 列；筛选换行 | 截图 + 溢出菜单键盘可达记录 |
| 390×844 | 单列查看/应急；顶部横向滚动保留当前项；无左侧栏；弹窗/抽屉不溢出；内容不丢；明确不承诺完整配置 | 截图 + 降级说明 |
| 320px（200% 缩放等效） | 内容不丢失；无整页双滚动条；焦点环不被裁；弹窗 footer 可达 | 缩放截图/录屏 + 问题记录 |
| 键盘/读屏 | 六模块与报告关键流程键盘走通；跳过链接、对话框陷阱/返回、Esc/Enter/Space、标签页/步骤/排序 | 键盘走查清单 + 读屏记录（NVDA 或 VoiceOver） |
| 状态矩阵 | 默认/hover/active/focus/disabled/loading；加载骨架；空/无权限/筛选空/错误/部分失败/过期/只读/演示数据；硬门槛失败独立呈现 | 状态截图 + 灰度截图 |
| 报告 | 结构、白纸黑标题/细边/蓝绿强调；版本/免责声明/测试条件；引用可点；打印保留引用与版本；批注不改正文；离线样式完整 | 报告截图、打印预览、PDF/HTML、批注导出 |
| 报告安全 | 默认浏览器/新标签；协议白名单；`rel="noopener noreferrer"`；iframe 最小权限；校验失败有原因与重试；失效链接本地快照 | 安全测试记录 + 失败场景截图 |
| 权限/导航 | 系统配置仅管理员且顺序不变；普通用户无死链；数据权限过滤/脱敏 | 双角色截图/走查 |
| 令牌/旧色 | schema 1.2/top/六 nav；`var()` 全解析；旧色/旧变量 0 命中；页面/报告/批注同源 | 校验输出 + grep 报告 |

**说明**：上表“证据”是**实现完成后的验收证据**；本指南交付时尚无实现截图（GAP-01）。不得用原型文字/设计说明冒充真实实现截图。旧版浅蓝/旧绿变量等禁用清单见规范 §4.5、§11.3；CI 应对 `plugins/` 等样式源码做静态扫描（0 命中），设计规范/证据文档中的“禁用说明”不属于样式残留。

---

## 7. 报告视觉契约（报告模板/批注层必读）

报告是独立 HTML（默认浏览器打开/应用内预览/下载/打印），与工作台**共用同一令牌**，不另造配色/字号（DD-006、DD-018）。

- **令牌**：`components.report.*`；纸面 `--xs-color-bg-page`、标题 `--xs-color-text-primary`、细边 `--xs-color-border-subtle`、成功/强调 `--xs-color-accent*`、信息/引用 `--xs-color-cobalt*`/`--xs-color-info`。报告 HTML 内联 `cssVariables`（或构建时生成的等价静态值），**离线打开样式完整**，不依赖工作台 CSS 加载。
- **版式**：`.xs-report` 版心最大 960px；正文 16/28、最大 78ch（`components.report.bodyMaxWidth`）；标题 24/32/700；小节 18/26/700；封面标题可至 40/48/700；封面/主卡可 16px 圆角；表格表头 bgSubtle、细边、数值等宽右对齐。
- **结构**（规范 §10.3）：封面/版本与免责声明 → 结论摘要 → 需求基线/匹配矩阵 → 推荐理由与逐项证据 → 每候选配方/工艺/制备 → 可信度与风险 → 成本与口径 → 注意事项与科学验证计划 → 参考来源与可点击引用 → 反馈/版本历史。
- **必须可见**：草案非量产保证；关键值附测试条件与单位；未找到证据如实显示；匹配度/可信度/成本不是成功率/报价保证；缺口数；版本/封存状态/生成时间。
- **引用**：`components.report.citation`（info 字 + cobalt 悬停下划线 + cobaltSoft 高亮）；证据锚点 `evidenceAnchor`（cobaltSoft 底 + 1px cobalt 边 + 4px 圆角）；引用编号可点，可达时跳原文/证据抽屉，不可达显示本地快照片段 + 抓取时间/原因，不伪造链接；不展示私有思维链。
- **打印**：`@media print` 隐藏导航/助手/按钮/批注编辑入口（`print.hideChrome=true`），保留引用文本、版本、封存状态、免责声明与页码；A4 / 16mm 页边距、保留背景；表格行/候选卡 `break-inside: avoid`；打印链接保留可读 URL 或脚注。
- **打开与安全**：主按钮“打开 HTML 报告”经 DSH 受控 openExternal/新标签在默认浏览器打开；保留应用内预览、下载、重新生成/版本；外链仅允许 `https:`/`http:`（相对路径与 `#` 允许），拒绝 `javascript:`/`data:`/`vbscript:`/`file:`，新标签 `rel="noopener noreferrer"`；应用内预览 iframe 必须经 MIME/HTML 白名单与净化，**不放宽同源**、默认不运行脚本（`allowSameOrigin=false`、`allowScripts=false`、`allowForms=false`、`allowPopups=false`）；校验失败显示原因与重试并保留草稿。
- **批注**：右下角入口；320px 证据/批注栏可折叠；批注不改变已封存正文；可导出带批注 HTML（派生版本，保留原始版本）；锚点高亮与报告证据高亮同源。
- **反馈**：报告页与工作区始终有“不满意/我要调整”；分诊路径由业务状态机决定（澄清/G0、R1 重匹配、R2 同基体优化、R3 补证、新版本迭代）；重新生成产生新版本，不覆盖旧报告。
- **图表**：主序列蓝/对照绿/第三灰；直接标注数据标签；>6 类改分面/表格；每图有文字表或替代摘要；颜色不是唯一区分。

> 完整验收清单见规范 §10、§11.4 ACC-R01/R02。

---

## 8. 校验与治理（合并前最小检查）

```bash
# 仅示意：由 scripts/ 下的构建/校验脚本实现；以下是必须断言的规则
# 1) JSON 可解析，schemaVersion === "1.2"，navigationPlacement === "top"
# 2) primaryNavItems == [首页, 客户管理, 需求及方案管理, 知识库管理, 基础资料, 系统配置]
#    且 order=[1..6]、adminOnly=[false,false,false,false,false,true]
# 3) 所有 var(--...) 引用的名字都在 cssVariables 中（当前 370 项）
# 4) 所有 cssVariables 的 key 都能由路径按 --xs-<kebab> 规则推导；cssAliases 值指向已存在规范变量
# 5) 颜色 20 个 PRD 明文值逐项相等；页面/报告/批注样式中旧色/旧变量 0 命中
# 6) 所有交互组件实现 focus-visible + 状态矩阵；关键页面在 1440/1280/1024/390 走查
```

- 新增/修改令牌：先改 `design-tokens.json` → 重新生成 `cssVariables`/`cssAliases` → 更新规范/指南/证据/决策 → 版本号递增并评审；不得在组件里“临时改色”。
- 不删除历史决策；被替代项用 `supersedes` 关联（见 `design-decisions.json` 的 `versioning`）。
- 业务规则/状态机优先于视觉偏好；WeKnora 原页面可保留原样但必须注明来源；宿主强制深色或需要手机正式端时单独立项更新版本（GAP-02/03）。
- 实现完成后的截图、键盘走查、读屏记录、对比度审计、状态矩阵、报告打印/批注样本，按规范 §11.4 归档；在此之前 GAP-01～03 保持 open。

---

## 9. 文件索引

| 文件 | 用途 |
|---|---|
| [`设计规范/design-tokens.json`](../../设计规范/design-tokens.json) | 唯一令牌真源（schema 1.2；`cssPrefix`、`cssVariables`、`cssAliases`、`components`） |
| [`设计规范/xiaoshu-ai-design.md`](../../设计规范/xiaoshu-ai-design.md) | 完整设计规范：原则、色彩、字体、布局、组件、六模块、报告、可访问性、治理、GAP |
| [`设计规范/design-evidence.json`](../../设计规范/design-evidence.json) | REF-001、直接/推断令牌、对比度审计、GAP-01～03、待验证项 |
| [`设计规范/design-decisions.json`](../../设计规范/design-decisions.json) | DD-001～DD-022（顶部导航、浅色、黑主按钮、蓝绿强调、报告复用、双编码、4px 基准、边框 3:1、链接悬停、`--xs-*` 等） |
| `docs/design/design-system.md`（本文） | Client/报告实现速查与验收矩阵 |
