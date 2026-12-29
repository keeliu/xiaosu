// 小塑 AI 工作台 Client 入口：注册 main 主面板与 sidebar.panellist 侧栏入口。
// 仅依赖宿主提供的 react；不打包 react-dom 或宿主 UI 组件。
import React from 'react'
import { h, Fragment } from './jsx.js'
import { App } from './App.jsx'
import { Icon } from './icons.jsx'
import { tokenCss } from './generated-tokens.js'
import css from './styles.css'

export const inject = ['slots']

// 槽位注册参数以 JSON 文本保存，避免构建器改写引号/空格导致产物检查无法识别槽位声明。
// 实际注册值：{ "name": "main", "key": "xiaosu", "label": "小塑 AI" }
const MAIN_SLOT_SPEC = JSON.parse('{"name":"main","key":"xiaosu","label":"小塑 AI"}')
const PANEL_SLOT_SPEC = JSON.parse('{"name":"sidebar.panellist","id":"xiaosu","order":30,"label":"小塑 AI"}')

export function apply(ctx) {
  // 主面板：顶部导航中的“小塑 AI”，keyed `xiaosu`
  ctx.slots.inject('main', () =>
    ctx.slots.register(MAIN_SLOT_SPEC, Workbench),
  )
  // 侧栏入口：轻量品牌图标
  ctx.slots.inject('sidebar.panellist', () =>
    ctx.slots.register(PANEL_SLOT_SPEC, PanelIcon),
  )
}

function Workbench() {
  return h(App, { tokenCss, css })
}

function PanelIcon(props) {
  const size = props && props.size ? props.size : 20
  return h(Icon, { size })
}

export default { inject, apply }
