#!/usr/bin/env node
/**
 * 将 Client 源码构建为 DSH 所需的单文件模块：
 * window.__ModuleLoader__.load({ id, factory(require) { ... } })
 * React 由 DSH 浏览器模块表提供，绝不打包第二份 React，也不引用宿主 UI 组件包。
 */
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { build } from 'esbuild'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const pluginDir = path.join(root, 'plugins', 'xiaosu-workbench')
const entry = path.join(pluginDir, 'client', 'src', 'main.jsx')
const outfile = path.join(pluginDir, 'client', 'client.js')
const pkg = JSON.parse(fs.readFileSync(path.join(pluginDir, 'package.json'), 'utf8'))

if (!fs.existsSync(entry)) {
  console.error(`[build-client] 缺少入口 ${path.relative(root, entry)}；请先创建 Client 源码`)
  process.exit(1)
}

const result = await build({
  entryPoints: [entry],
  absWorkingDir: root,
  bundle: true,
  write: false,
  format: 'cjs',
  platform: 'browser',
  target: ['es2020'],
  jsx: 'transform',
  jsxFactory: 'h',
  jsxFragment: 'Fragment',
  external: ['react'],
  loader: { '.css': 'text' },
  logLevel: 'silent',
  legalComments: 'none',
  charset: 'utf8',
})

const cjs = result.outputFiles[0].text
const banner = [
  '/**',
  ' * 小塑 AI 工作台 Client 插件 — 构建产物。',
  ' * 源码：plugins/xiaosu-workbench/client/src/；由 scripts/build-client.mjs 生成。',
  ' * 仅依赖 DSH 浏览器模块表提供的 react；不打包宿主 UI 组件。',
  ' */',
].join('\n')
const wrapped = `${banner}\nwindow.__ModuleLoader__.load({\n  id: ${JSON.stringify(pkg.name)},\n  factory(require) {\n    const module = { exports: {} };\n    const exports = module.exports;\n${cjs}\n    return module.exports;\n  },\n});\n`
fs.mkdirSync(path.dirname(outfile), { recursive: true })
fs.writeFileSync(outfile, wrapped, 'utf8')
console.log(`[build-client] ${path.relative(root, outfile)} ${(Buffer.byteLength(wrapped) / 1024).toFixed(1)} KiB`)
