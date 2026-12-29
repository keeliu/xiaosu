#!/usr/bin/env node
/**
 * 从唯一设计令牌源生成：
 *  - Client 插件内联 CSS 变量（generated-tokens.js）
 *  - 服务端报告模板使用的令牌 JSON（tokens_generated.json）
 * 不手工维护第二份颜色/字号表。
 */
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const tokenPath = path.join(root, '设计规范', 'design-tokens.json')
const clientOut = path.join(root, 'plugins', 'xiaosu-workbench', 'client', 'src', 'generated-tokens.js')
const reportOut = path.join(root, 'services', 'domain', 'app', 'reports', 'tokens_generated.json')

function fail(message) {
  console.error(`[build-tokens] ${message}`)
  process.exit(1)
}

if (!fs.existsSync(tokenPath)) fail(`令牌文件不存在: ${tokenPath}`)
const tokens = JSON.parse(fs.readFileSync(tokenPath, 'utf8'))

if (tokens.schemaVersion !== '1.2') fail(`schemaVersion 必须为 1.2，实际 ${tokens.schemaVersion}`)
if (tokens.navigationPlacement !== 'top') fail('navigationPlacement 必须为 top')
const nav = tokens.primaryNavItems
if (!Array.isArray(nav) || nav.length !== 6) fail('primaryNavItems 必须为 6 项')
const expectedNav = [
  ['home', '首页', '/'],
  ['customers', '客户管理', '/customers'],
  ['requirements', '需求及方案管理', '/requirements'],
  ['knowledge', '知识库管理', '/knowledge'],
  ['masterData', '基础资料', '/master-data'],
  ['settings', '系统配置', '/settings'],
]
expectedNav.forEach(([id, label, route], i) => {
  const item = nav[i] || {}
  if (item.id !== id || item.label !== label || item.path !== route || item.order !== i + 1) {
    fail(`primaryNavItems[${i}] 必须为 ${id}/${label}/${route}，实际 ${JSON.stringify(item)}`)
  }
  if (id === 'settings' && item.adminOnly !== true) fail('系统配置必须 adminOnly=true')
  if (id !== 'settings' && item.adminOnly === true) fail(`仅系统配置可 adminOnly=true: ${id}`)
})

const cssVars = tokens.cssVariables
if (!cssVars || typeof cssVars !== 'object' || Array.isArray(cssVars)) fail('缺少 cssVariables 映射')
const entries = Object.entries(cssVars)
if (entries.length < 300) fail(`cssVariables 数量异常: ${entries.length}`)
for (const [key, value] of entries) {
  if (!key.startsWith('--')) fail(`CSS 变量名非法: ${key}`)
  if (!['string', 'number'].includes(typeof value) || String(value).length === 0) fail(`CSS 变量值非法: ${key}`)
  if (/[;{}]/.test(String(value))) fail(`CSS 变量值包含非法分隔符: ${key}`)
}

const tokenCss = `:root{\n${entries.map(([k, v]) => `  ${k}: ${v};`).join('\n')}\n}\n`

fs.mkdirSync(path.dirname(clientOut), { recursive: true })
fs.mkdirSync(path.dirname(reportOut), { recursive: true })

const clientModule = [
  '// 该文件由 scripts/build-tokens.mjs 从 设计规范/design-tokens.json 生成，请勿手改。',
  `export const tokenCss = ${JSON.stringify(tokenCss)};`,
  `export const primaryNavItems = ${JSON.stringify(nav, null, 2)};`,
  `export const breakpoints = ${JSON.stringify(tokens.breakpoints, null, 2)};`,
  `export const designTokensMeta = ${JSON.stringify({
    schemaVersion: tokens.schemaVersion,
    tokenVersion: tokens.meta?.tokenVersion,
    cssPrefix: tokens.cssPrefix,
    source: '设计规范/design-tokens.json',
  }, null, 2)};`,
  '',
].join('\n')
fs.writeFileSync(clientOut, clientModule, 'utf8')

const reportTokens = {
  source: '设计规范/design-tokens.json',
  schemaVersion: tokens.schemaVersion,
  tokenVersion: tokens.meta?.tokenVersion,
  cssPrefix: tokens.cssPrefix,
  cssVariables: cssVars,
  breakpoints: tokens.breakpoints,
}
fs.writeFileSync(reportOut, JSON.stringify(reportTokens, null, 2) + '\n', 'utf8')

console.log(`[build-tokens] 生成 ${entries.length} 个 CSS 变量`)
console.log(`[build-tokens] ${path.relative(root, clientOut)}`)
console.log(`[build-tokens] ${path.relative(root, reportOut)}`)
