#!/usr/bin/env node
/** 校验设计令牌唯一来源、PRD 关键色值、导航顺序、旧色值残留与客户端变量引用。 */
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const errors = []
const fail = (msg) => errors.push(msg)
const tokenPath = path.join(root, '设计规范', 'design-tokens.json')
const tokens = JSON.parse(fs.readFileSync(tokenPath, 'utf8'))

if (tokens.schemaVersion !== '1.2') fail('schemaVersion 必须为 1.2')
if (tokens.navigationPlacement !== 'top') fail('navigationPlacement 必须为 top')
if (tokens.cssPrefix !== 'xs-') fail('cssPrefix 必须为 xs-')
const nav = tokens.primaryNavItems || []
const ids = nav.map((x) => x.id).join(',')
if (ids !== 'home,customers,requirements,knowledge,masterData,settings') fail(`导航顺序错误: ${ids}`)
if (nav.map((x) => x.label).join(',') !== '首页,客户管理,需求及方案管理,知识库管理,基础资料,系统配置') fail('导航标签错误')

const requiredColors = {
  brand: '#141414',
  brandHover: '#000000',
  bgSubtle: '#F5F5F5',
  bgPage: '#FFFFFF',
  accent: '#00B24C',
  accentText: '#00753A',
  accentSoft: '#E9F8EF',
  cobalt: '#0076FD',
  cobaltSoft: '#EAF4FF',
  textPrimary: '#141414',
  textSecondary: '#595959',
  textTertiary: '#737373',
  textInverse: '#FFFFFF',
  border: '#8A8A8A',
  borderSubtle: '#E8E8E8',
  success: '#137A46',
  warning: '#A35A00',
  danger: '#C7362F',
  info: '#0066CC',
}
for (const [key, value] of Object.entries(requiredColors)) {
  const actual = tokens.color?.[key]
  if (String(actual).toUpperCase() !== value.toUpperCase()) fail(`color.${key} 应为 ${value}，实际 ${actual}`)
}

const cssVars = tokens.cssVariables || {}
const legacy = ['#f0f4ff', '--old-green']
for (const [key, value] of Object.entries(cssVars)) {
  for (const banned of legacy) {
    if (String(key).includes(banned) || String(value).toLowerCase().includes(banned)) fail(`令牌含旧色值 ${banned}: ${key}`)
  }
}

// 客户端源码中的 --xs-* 引用必须全部有定义
const clientSrc = path.join(root, 'plugins', 'xiaosu-workbench', 'client', 'src')
const defined = new Set(Object.keys(cssVars).filter((k) => k.startsWith('--xs-')))
const referenced = new Map()
if (fs.existsSync(clientSrc)) {
  const files = []
  const walk = (dir) => {
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      const p = path.join(dir, entry.name)
      if (entry.isDirectory()) walk(p)
      else if (/\.(jsx?|css)$/.test(entry.name) && entry.name !== 'generated-tokens.js') files.push(p)
    }
  }
  walk(clientSrc)
  for (const file of files) {
    const text = fs.readFileSync(file, 'utf8')
    for (const banned of legacy) {
      if (text.toLowerCase().includes(banned)) fail(`${path.relative(root, file)} 含旧色值/旧变量 ${banned}`)
    }
    for (const m of text.matchAll(/var\((--xs-[a-z0-9-]+)\)/g)) {
      const name = m[1]
      if (!defined.has(name)) fail(`${path.relative(root, file)} 引用未定义令牌 ${name}`)
      referenced.set(name, (referenced.get(name) || 0) + 1)
    }
  }
}

if (errors.length) {
  console.error('[check-tokens] 失败:')
  for (const e of errors) console.error(' - ' + e)
  process.exit(1)
}
console.log(`[check-tokens] OK: ${Object.keys(cssVars).length} CSS 变量，${nav.length} 个导航项，${referenced.size} 个变量被客户端引用`)
