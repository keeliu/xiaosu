#!/usr/bin/env node
/**
 * UI 验证脚本：在本地 harness 中加载真实 Client 构建产物，走查首页/客户/需求/方案/知识/基础资料/配置；
 * 采集页面文本、截图、控制台错误与关键交互结果。要求 ui-harness.mjs 与领域服务已启动。
 */
import { chromium } from 'playwright-core'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const shotDir = path.join(root, 'docs', 'verification')
fs.mkdirSync(shotDir, { recursive: true })
const BASE = process.env.XIAOSU_HARNESS_URL || 'http://127.0.0.1:8898/'
const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe'

const browser = await chromium.launch({ headless: true, executablePath: EDGE, args: ['--no-sandbox', '--disable-gpu'] })
const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, locale: 'zh-CN' })
const page = await context.newPage()
const errors = []
page.on('pageerror', (e) => errors.push('PAGEERROR: ' + e.message))
page.on('console', (m) => { if (m.type() === 'error') errors.push('CONSOLE: ' + m.text()) })
page.on('requestfailed', (r) => errors.push('REQFAIL: ' + r.url() + ' ' + (r.failure()?.errorText || '')))
page.on('response', (r) => { if (r.status() >= 400) errors.push('HTTP ' + r.status() + ' ' + r.request().method() + ' ' + r.url()) })

const report = []
const ok = (name, cond, detail = '') => {
  report.push({ name, ok: !!cond, detail })
  console.log(`${cond ? 'PASS' : 'FAIL'} ${name}${detail ? ' :: ' + detail : ''}`)
}
const shot = async (name) => {
  await page.screenshot({ path: path.join(shotDir, name), fullPage: false })
  console.log('SHOT', name)
}
const bodyText = async () => (await page.locator('body').innerText().catch(() => '')).replace(/\s+/g, ' ')
const wait = (ms) => page.waitForTimeout(ms)
const clickText = async (text, options = {}) => {
  const loc = page.getByText(text, { exact: options.exact ?? false }).filter({ visible: true }).first()
  await loc.click({ timeout: 8000 })
  await wait(options.wait ?? 1000)
}
const hash = async () => page.evaluate(() => window.location.hash)

try {
  await page.goto(BASE, { waitUntil: 'domcontentloaded', timeout: 30000 })
  await page.waitForTimeout(3500)
  const harness = await page.evaluate(() => window.__xiaosuHarness || null)
  console.log('HARNESS', JSON.stringify(harness))
  ok('main[xiaosu] registered in harness', harness?.main?.key === 'xiaosu', JSON.stringify(harness?.main))
  ok('sidebar.panellist registration present', harness?.sidebar?.id === 'xiaosu', JSON.stringify(harness?.sidebar))
  let text = await bodyText()
  ok('home rendered', /小塑 AI/.test(text) && /客户总数/.test(text), text.slice(0, 120))
  ok('six top nav labels', ['首页', '客户管理', '需求及方案管理', '知识库管理', '基础资料', '系统配置'].every((x) => text.includes(x)))
  ok('admin sees system config nav', /系统配置/.test(text))
  ok('home KPI content from backend', /风驰|洗衣机|REQ-0247|客户/.test(text), text.slice(0, 200))
  await shot('01-home.png')

  // 客户管理
  await clickText('客户管理', { exact: true, wait: 1500 })
  text = await bodyText()
  ok('customers page opened', (await hash()).startsWith('#/customers') && /客户/.test(text), await hash())
  ok('seeded customer visible', /风驰家电制造有限公司/.test(text))
  await shot('02-customers.png')

  // 需求及方案
  await clickText('需求及方案管理', { exact: true, wait: 1500 })
  text = await bodyText()
  ok('requirements page opened', (await hash()).startsWith('#/requirements'), await hash())
  ok('seeded requirements visible', /REQ-0247/.test(text) && /洗衣机门锁支架/.test(text))
  await shot('03-requirements.png')

  // 打开方案详情（点击第一行查看方案/查看详情）
  const schemeLink = page.locator('a,button').filter({ hasText: /查看方案|方案详情|查看/ }).first()
  if (await schemeLink.count()) {
    await schemeLink.click()
    await wait(2000)
  } else {
    await page.goto(BASE + '#/requirements', { waitUntil: 'domcontentloaded' })
  }
  text = await bodyText()
  await shot('04-after-scheme-click.png')
  console.log('AFTER_CLICK_HASH', await hash(), 'TEXT', text.slice(0, 200))

  // 直接尝试通过 API 得到 active scheme URL 并访问；后端真实路径由页面路由决定
  // 返回首页，继续验证其他模块
  await page.goto(BASE + '#/', { waitUntil: 'domcontentloaded' })
  await wait(1500)

  // 知识库
  await clickText('知识库管理', { exact: true, wait: 1800 })
  text = await bodyText()
  ok('knowledge page opened', (await hash()).startsWith('#/knowledge'), await hash())
  ok('knowledge content visible', /文档库|审核队列|召回评测/.test(text) && /PA66|演示|知识/.test(text))
  await shot('05-knowledge.png')

  // 基础资料
  await clickText('基础资料', { exact: true, wait: 1800 })
  text = await bodyText()
  ok('master data page opened', (await hash()).startsWith('#/master-data'), await hash())
  ok('master data content visible', /产品库|物性表|配方库|工艺说明/.test(text) && /PA66|产品/.test(text))
  await shot('06-master-data.png')

  // 系统配置
  await clickText('系统配置', { exact: true, wait: 1800 })
  text = await bodyText()
  ok('settings page opened', (await hash()).startsWith('#/settings'), await hash())
  ok('settings content visible', /基础与组织|用户与权限|知识库|定时任务|审计/.test(text))
  await shot('07-settings.png')

  // 窄屏
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto(BASE + '#/', { waitUntil: 'domcontentloaded' })
  await wait(1500)
  text = await bodyText()
  ok('narrow viewport has no crash', text.length > 20)
  await shot('08-home-narrow.png')
  await page.setViewportSize({ width: 1440, height: 1000 })

  // 用户切换（演示身份）
  await page.goto(BASE + '#/', { waitUntil: 'domcontentloaded' })
  await wait(1200)
  const avatar = page.locator('[aria-label*="用户"], [aria-label*="账号"], [aria-label*="身份"], .xs-user-trigger, .xs-avatar').first()
  if (await avatar.count()) {
    await avatar.click().catch(() => {})
    await wait(400)
    const viewerOpt = page.getByText('访客', { exact: false }).last()
    if (await viewerOpt.count()) {
      await viewerOpt.click().catch(() => {})
      await wait(1500)
      text = await bodyText()
      ok('viewer identity switch hides settings nav', !/系统配置/.test(text), text.slice(0, 160))
      await shot('09-viewer-home.png')
    } else {
      report.push({ name: 'viewer identity switch hides settings nav', ok: false, detail: 'viewer option not found' })
    }
  } else {
    report.push({ name: 'viewer identity switch hides settings nav', ok: false, detail: 'avatar trigger not found' })
  }

  ok('no browser console/page errors', errors.length === 0, errors.slice(0, 6).join(' | '))
  await shot('10-final.png')
} catch (error) {
  report.push({ name: 'verification script completed', ok: false, detail: String(error && error.stack || error) })
  console.error('SCRIPT ERROR', error)
  try { await shot('99-error.png') } catch {}
} finally {
  await browser.close()
}

const failed = report.filter((r) => !r.ok)
fs.writeFileSync(path.join(shotDir, 'ui-verification.json'), JSON.stringify({ generatedAt: new Date().toISOString(), base: BASE, errors, report }, null, 2))
console.log(`\nSUMMARY ${report.length - failed.length}/${report.length} passed; browser errors: ${errors.length}`)
if (failed.length) {
  console.log('FAILED:', failed.map((f) => `${f.name} (${f.detail})`).join('; '))
  process.exitCode = 1
}
