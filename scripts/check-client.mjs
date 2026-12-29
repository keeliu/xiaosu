#!/usr/bin/env node
/** 校验 Client 插件产物为 DSH loader 格式、仅外部化 react、未引用宿主内部组件包。 */
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const pluginDir = path.join(root, 'plugins', 'xiaosu-workbench')
const pkgPath = path.join(pluginDir, 'package.json')
const clientPath = path.join(pluginDir, 'client', 'client.js')
const errors = []
const fail = (m) => errors.push(m)

if (!fs.existsSync(pkgPath)) fail('缺少插件 package.json')
else {
  const pkg = JSON.parse(fs.readFileSync(pkgPath, 'utf8'))
  if (!pkg.name) fail('package.json 缺少 name')
  if (!pkg.exports || pkg.exports['./client'] !== './client/client.js') fail('exports 缺少 ./client → ./client/client.js')
  if (pkg.exports && pkg.exports['.'] !== './index.js') fail('exports 缺少 . → ./index.js')
  if (!pkg.dsh?.bundle?.patch) fail('dsh.bundle.patch 缺失')
  if (!pkg.dsh?.client || pkg.dsh.client.platform !== 'web') fail('dsh.client.platform 必须为 web')
  if (!/^\^?0\.4\.0-rc\.1/.test(String(pkg.engines?.dsh || ''))) fail(`engines.dsh 应兼容运行版本 0.4.0-rc.1，实际 ${pkg.engines?.dsh}`)
  if (!fs.existsSync(path.join(pluginDir, 'cordis.patch.yml'))) fail('缺少 cordis.patch.yml')
  if (!fs.existsSync(path.join(pluginDir, 'locale', 'zh.json'))) fail('缺少 locale/zh.json')
  if (!fs.existsSync(path.join(pluginDir, 'locale', 'en.json'))) fail('缺少 locale/en.json')
  if (!fs.existsSync(path.join(pluginDir, 'icon.svg'))) fail('缺少 icon.svg')
  if (!fs.existsSync(path.join(pluginDir, 'docs', 'DETAIL.md'))) fail('缺少 docs/DETAIL.md')
}

if (!fs.existsSync(clientPath)) fail('缺少构建产物 client/client.js')
else {
  const text = fs.readFileSync(clientPath, 'utf8')
  const pkg = JSON.parse(fs.readFileSync(pkgPath, 'utf8'))
  if (!text.startsWith('/**') && !text.startsWith('window.__ModuleLoader__')) fail('client.js 缺少构建头部/loader')
  if (!text.includes(`id: ${JSON.stringify(pkg.name)}`)) fail('client.js loader id 与 package name 不一致')
  if (!text.includes("require('react')") && !text.includes('require("react")')) fail('client.js 未从宿主 require react')
  if (/@deepseek-ai\/dsh-client-ui-/.test(text)) fail('client.js 不得引用宿主 UI 组件包')
  if (/react\.development|react\.production\.min|ReactDOM/.test(text)) fail('client.js 疑似打包了第二份 React')
  if (!text.includes("sidebar.panellist")) fail('client.js 未注册 sidebar.panellist')
  if (!text.includes("name: 'main'") && !text.includes('name:"main"') && !text.includes('"name":"main"')) fail('client.js 未注册 main 面板')
  if (text.length > 2_500_000) fail(`client.js 过大 (${text.length} bytes)，疑似打包了外部依赖`)
  for (const banned of ['#f0f4ff', '--old-green']) {
    if (text.toLowerCase().includes(banned)) fail(`client.js 含旧色值/变量 ${banned}`)
  }
}

if (errors.length) {
  console.error('[check-client] 失败:')
  for (const e of errors) console.error(' - ' + e)
  process.exit(1)
}
console.log('[check-client] OK')
