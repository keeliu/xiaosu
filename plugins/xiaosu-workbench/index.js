/**
 * 小塑 AI 工作台 — DSH Host 插件（DSH 0.4.0-rc.1）。
 *
 * 职责：
 * 1. 同源代理 `/xiaosu` → 领域服务（默认 http://127.0.0.1:8787）。
 * 2. 注册只读 DSH 工具（dashboard / lookup / scheme / knowledge search），复用同一领域 API。
 * 3. 注入简短系统提示词段，声明只读边界与 G0/G1/G2 人工门禁。
 *
 * 本文件不保存业务数据、不持有模型/WeKnora 密钥，也不实现写操作或审批。
 */

import { randomUUID } from 'node:crypto'

export const inject = ['webServer']

export const name = 'xiaosu-workbench'

const DEFAULT_BACKEND_URL = 'http://127.0.0.1:8787'
const DEFAULT_TIMEOUT_MS = 30000
const LONG_TIMEOUT_MS = 120000
const MAX_REQUEST_BYTES = 60 * 1024 * 1024
const DEFAULT_TOOL_USER = 'user-engineer'
const DEFAULT_DASHBOARD_QUERY = '客户数、进行中需求、待确认事项'
const TRACE_ID_PATTERN = /^[A-Za-z0-9._:-]{1,128}$/
const PROXY_PREFIX = '/xiaosu'

const REQUEST_HEADER_WHITELIST = [
  'content-type',
  'accept',
  'idempotency-key',
  'if-match',
  'x-xiaosu-user',
  'x-xiaosu-user-tenant',
  'x-xiaosu-demo-switch',
  'x-trace-id',
]

const RESPONSE_HEADER_WHITELIST = [
  'content-type',
  'content-disposition',
  'cache-control',
  'x-trace-id',
  'content-security-policy',
  'x-content-type-options',
  'x-idempotent-replay',
]

// 报告、导入/上传、方案生成、方案门禁、知识发布、数据助手（可能走 LLM）等较慢的路径使用放宽后的超时。
const LONG_OPERATION_PATH =
  /\/(reports|imports)(\/|$)|\/assistant\/|\/requirements\/[^/]+\/(attachments|schemes)$|\/schemes\/[^/]+\/(g1|g2|seal|feedback)$|\/knowledge\/(eval\/run|assets)|\/products\/image-search$/

const TECH_DISCLAIMER =
  '候选、匹配度与成本均为工程参考，不构成生产配方、成功率或供应商报价保证；未验证缺口须经补测或补充证据核验，G0/G1/G2 审批与封存只能由授权用户在小塑 AI 工作台界面完成。'

const SYSTEM_PROMPT = `## 小塑 AI 工作台（xiaosu）

- 小塑 AI 是 DSH 插件形态的塑料材料方案工作台，覆盖首页/数据助手、客户、需求及方案、知识库、基础资料、系统配置六个模块，以及 R1 现有产品推荐、R2 同基体优化、R3 库外探索三条路线与证据报告。
- 查询客户、需求、方案、产品或知识时，优先调用只读工具 xiaosu_dashboard、xiaosu_lookup、xiaosu_scheme、xiaosu_knowledge_search；回答中的数字、状态、缺口与证据引用必须来自工具返回值或用户提供的事实，不得编造、补全或把“未检索到”说成“已检索”。
- 工具只读：创建/修改客户与需求、上传附件、生成方案、提交反馈、知识发布/退役、导入，以及 G0/G1/G2 审批与封存等写操作和人工门禁，一律引导用户在“小塑 AI 工作台”界面中完成；不要绕过、代替或声称已批准任何门禁。
- R1 先查目录内现有产品；R2 只允许在锁定基体与变量白名单内优化，基体不得变更；R3 库外探索需用户明确授权，且未核验的线索不得冒充已验证证据。
- 客户手机号、统一社会信用代码等敏感字段不通过工具返回；不要索取或输出密钥、服务令牌、完整保密配方或私有思维链。
- 工具结果中的未验证缺口、降级标记（如 WeKnora/LLM 不可用）、模式（guided/llm）与“演示/待验证”标识必须如实转述；领域服务不可用时说明需先启动后端服务，不要伪造数据或假设工具成功。`

const TOOL_TIMEOUT_NOTE = '只读：不会创建、修改或删除任何数据；写操作与 G0/G1/G2 审批须由用户在工作台界面完成。'

// ---------------------------------------------------------------------------
// 通用小工具
// ---------------------------------------------------------------------------

function positiveIntEnv(envName, fallback) {
  const raw = process.env[envName]
  if (raw === undefined || raw === null || String(raw).trim() === '') return fallback
  const value = Number(raw)
  return Number.isFinite(value) && value > 0 ? Math.floor(value) : fallback
}

function serviceTokenValue() {
  return (process.env.XIAOSU_SERVICE_TOKEN || '').trim()
}

function toolUser() {
  const raw = (process.env.XIAOSU_TOOL_USER || '').trim()
  if (raw && /^[\x21-\x7e]{1,128}$/.test(raw)) return raw
  return DEFAULT_TOOL_USER
}

function toolTimeoutMs() {
  return positiveIntEnv('XIAOSU_TOOL_TIMEOUT_MS', positiveIntEnv('XIAOSU_HOST_TIMEOUT_MS', DEFAULT_TIMEOUT_MS))
}

function backendBaseUrl() {
  const configured = (process.env.XIAOSU_API_URL || '').trim()
  const candidate = configured || DEFAULT_BACKEND_URL
  try {
    const parsed = new URL(candidate)
    if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') return DEFAULT_BACKEND_URL
    return candidate.replace(/\/+$/, '')
  } catch {
    return DEFAULT_BACKEND_URL
  }
}

function firstHeaderValue(headers, headerName) {
  if (!headers || typeof headers !== 'object') return ''
  const raw = headers[headerName] ?? headers[headerName.toLowerCase()] ?? headers[headerName.toUpperCase()]
  if (Array.isArray(raw)) return raw.length ? String(raw[0]).trim() : ''
  if (raw === undefined || raw === null) return ''
  return String(raw).trim()
}

function traceIdOf(headers) {
  const incoming = firstHeaderValue(headers, 'x-trace-id')
  return TRACE_ID_PATTERN.test(incoming) ? incoming : randomUUID()
}

function asRecord(value) {
  return value !== null && typeof value === 'object' && !Array.isArray(value) ? value : {}
}

function textOf(value, max = 500) {
  if (value === undefined || value === null) return ''
  let text
  if (typeof value === 'string') text = value
  else if (typeof value === 'number' || typeof value === 'boolean') text = String(value)
  else if (Array.isArray(value)) {
    text = value
      .map((entry) => (typeof entry === 'string' ? entry : textOf(entry, 160)))
      .filter(Boolean)
      .join('；')
  } else {
    const obj = asRecord(value)
    text = pickText(
      obj.message,
      obj.text,
      obj.label,
      obj.question,
      obj.title,
      obj.description,
      obj.name,
      obj.content,
      obj.value,
      obj.code,
      obj.summary,
    )
    if (!text) {
      try {
        text = JSON.stringify(obj)
      } catch {
        text = ''
      }
    }
  }
  return String(text)
    .replace(/\s+/g, ' ')
    .trim()
    .slice(0, max)
}

function pickText(...values) {
  for (const value of values) {
    const text = textOf(value)
    if (text) return text
  }
  return ''
}

function pickFirstValue(...values) {
  for (const value of values) {
    if (value !== undefined && value !== null && value !== '') return value
  }
  return undefined
}

function labelOf(value) {
  if (value === undefined || value === null) return ''
  if (typeof value === 'string' || typeof value === 'number' || typeof value === 'boolean') {
    return String(value).trim()
  }
  if (Array.isArray(value)) return textOf(value, 200)
  const obj = asRecord(value)
  return pickText(obj.label, obj.name, obj.status, obj.value, obj.code, obj.decision, obj.result, obj.state)
}

function routeOf(value) {
  if (value !== null && typeof value === 'object' && !Array.isArray(value)) {
    const obj = asRecord(value)
    return pickText(
      obj.route,
      obj.route_code,
      obj.route_label,
      obj.code,
      obj.label,
      obj.name,
      obj.decision,
      obj.value,
    )
  }
  return labelOf(value)
}

function numberOrUndefined(value) {
  if (typeof value === 'number') return Number.isFinite(value) ? value : undefined
  if (typeof value === 'string' && value.trim() !== '') {
    const parsed = Number(value.trim().replace(/%$/, ''))
    return Number.isFinite(parsed) ? parsed : undefined
  }
  return undefined
}

function clampInt(value, min, max, fallback) {
  const parsed = numberOrUndefined(value)
  if (parsed === undefined) return fallback
  return Math.min(max, Math.max(min, Math.round(parsed)))
}

function compact(value) {
  const out = {}
  for (const [key, entry] of Object.entries(asRecord(value))) {
    if (entry === undefined || entry === null) continue
    if (typeof entry === 'string' && entry === '') continue
    out[key] = entry
  }
  return out
}

function stringList(value, max = 8) {
  if (value === undefined || value === null || value === '') return []
  const list = Array.isArray(value) ? value : [value]
  const out = []
  const seen = new Set()
  for (const entry of list) {
    const text = textOf(entry, 240)
    if (!text || seen.has(text)) continue
    seen.add(text)
    out.push(text)
    if (out.length >= max) break
  }
  return out
}

function limitNotes(notes, max = 8) {
  const out = []
  const seen = new Set()
  for (const note of notes) {
    const text = textOf(note, 280)
    if (!text || seen.has(text)) continue
    seen.add(text)
    out.push(text)
    if (out.length >= max) break
  }
  return out
}

function isSafeHref(value) {
  const href = String(value ?? '').trim()
  if (!href || /[\u0000-\u001f\s]/.test(href)) return false
  if (href.startsWith('#')) return true
  if (href.startsWith('//')) return false
  if (href.startsWith('/')) return true
  return /^https?:\/\//i.test(href)
}

/** 工作台 Client 使用 hash 路由（`#/customers` 等），与 Client 的链接归一化保持一致。 */
const WORKBENCH_UI_ROUTES = ['/', '/customers', '/requirements', '/knowledge', '/master-data', '/settings']

/** 后端返回的 `/api/v1/...` 同源链接在 DSH 页面里应走 `/xiaosu` 代理；工作台 UI 路由转为 hash 链接。 */
function toClientHref(value) {
  const href = String(value ?? '').trim()
  if (!href) return ''
  if (href.startsWith('/api/v1/')) return `${PROXY_PREFIX}${href}`
  if (href.startsWith('#') || /^https?:\/\//i.test(href)) return isSafeHref(href) ? href : ''
  const pathOnly = href.split(/[?#]/, 1)[0]
  const isUiRoute =
    WORKBENCH_UI_ROUTES.includes(pathOnly) ||
    WORKBENCH_UI_ROUTES.some((route) => route !== '/' && pathOnly.startsWith(`${route}/`))
  if (isUiRoute) return `#${href}`
  return isSafeHref(href) ? href : ''
}

function textBlocks(lines) {
  return [{ type: 'text', text: lines.filter((line) => line !== undefined && line !== null && line !== '').join('\n') }]
}

// ---------------------------------------------------------------------------
// `/xiaosu` 同源代理
// ---------------------------------------------------------------------------

function mapProxyPath(pathname) {
  if (pathname === '/xiaosu/health' || pathname === '/xiaosu/health/') return '/healthz'
  if (pathname === '/xiaosu/ready' || pathname === '/xiaosu/ready/') return '/readyz'
  if (pathname === '/xiaosu/api/v1') return '/api/v1'
  if (pathname.startsWith('/xiaosu/api/v1/')) return pathname.slice(PROXY_PREFIX.length)
  return null
}

function isLongOperation(method, backendPath, contentType) {
  if (method !== 'GET' && method !== 'HEAD' && /^multipart\/form-data\b/i.test(contentType)) return true
  return LONG_OPERATION_PATH.test(backendPath)
}

function readRequestBody(req, limit) {
  return new Promise((resolve, reject) => {
    const chunks = []
    let size = 0
    let settled = false

    function cleanup() {
      req.off('data', onData)
      req.off('end', onEnd)
      req.off('error', onError)
      req.off('aborted', onAborted)
    }

    function onData(chunk) {
      if (settled) return
      size += chunk.length
      if (size > limit) {
        settled = true
        cleanup()
        // 继续排空客户端数据，避免直接销毁连接导致 413 无法送达。
        req.resume()
        reject(Object.assign(new Error('请求体超过大小限制'), { code: 'PAYLOAD_TOO_LARGE' }))
        return
      }
      chunks.push(chunk)
    }

    function onEnd() {
      if (settled) return
      settled = true
      cleanup()
      resolve(Buffer.concat(chunks))
    }

    function onError(error) {
      if (settled) return
      settled = true
      cleanup()
      const failure = error instanceof Error ? error : new Error('读取请求体失败')
      failure.code = failure.code || 'REQUEST_READ_FAILED'
      reject(failure)
    }

    function onAborted() {
      if (settled) return
      settled = true
      cleanup()
      reject(Object.assign(new Error('请求已中断'), { code: 'REQUEST_ABORTED' }))
    }

    req.on('data', onData)
    req.on('end', onEnd)
    req.on('error', onError)
    req.on('aborted', onAborted)
  })
}

function problemType(code) {
  return `https://xiaosu.local/problems/${String(code).toLowerCase().replace(/_/g, '-')}`
}

function sendProblem(res, input) {
  if (res.writableEnded || res.destroyed) return
  const body = {
    type: input.type || problemType(input.code),
    title: input.title,
    status: input.status,
    code: input.code,
    message: input.message,
    detail: input.detail || input.message,
    retryable: Boolean(input.retryable),
    trace_id: input.traceId,
    errors: [],
  }
  const text = JSON.stringify(body)
  res.statusCode = body.status
  res.setHeader('content-type', 'application/problem+json; charset=utf-8')
  res.setHeader('cache-control', 'no-store')
  res.setHeader('x-trace-id', input.traceId)
  res.end(text)
}

function sendServiceUnavailable(res, ctx, { method, backendPath, traceId, timeoutMs, timedOut, reason }) {
  ctx.logger?.warn?.(
    `[xiaosu] proxy ${method} ${backendPath} unavailable (trace=${traceId}, reason=${timedOut ? 'timeout' : reason})`,
  )
  sendProblem(res, {
    type: 'https://xiaosu.local/problems/service-unavailable',
    status: 503,
    code: 'DOMAIN_SERVICE_UNAVAILABLE',
    title: '领域服务暂不可用',
    message: '领域服务暂不可用，请确认后端已启动',
    detail: timedOut ? `请求领域服务超时（${timeoutMs} ms）` : '无法连接领域服务或读取其响应，请确认服务地址与网络可达后重试',
    retryable: true,
    traceId,
  })
}

function buildForwardHeaders(reqHeaders, traceId) {
  const headers = new Headers()
  for (const key of REQUEST_HEADER_WHITELIST) {
    const value = firstHeaderValue(reqHeaders, key)
    if (value) headers.set(key, value)
  }
  headers.set('x-trace-id', traceId)
  const token = serviceTokenValue()
  if (token) headers.set('x-xiaosu-service-token', token)
  return headers
}

function createProxyHandler(ctx) {
  return async function xiaosuProxy(req, res) {
    const method = String(req.method || 'GET').toUpperCase()
    const requestUrl = new URL(req.url || '/', 'http://localhost')
    const traceId = traceIdOf(req.headers)
    const backendPath = mapProxyPath(requestUrl.pathname)

    if (backendPath === null) {
      sendProblem(res, {
        status: 404,
        code: 'NOT_FOUND',
        title: '接口不存在',
        message: '请求的接口不存在',
        detail: `未知的小塑代理路径：${requestUrl.pathname}`,
        retryable: false,
        traceId,
      })
      return
    }

    let body = null
    if (method !== 'GET' && method !== 'HEAD') {
      try {
        body = await readRequestBody(req, MAX_REQUEST_BYTES)
      } catch (error) {
        if (error?.code === 'PAYLOAD_TOO_LARGE') {
          sendProblem(res, {
            status: 413,
            code: 'PAYLOAD_TOO_LARGE',
            title: '请求体过大',
            message: '请求体超过大小限制',
            detail: `请求体不得超过 ${MAX_REQUEST_BYTES} 字节`,
            retryable: false,
            traceId,
          })
          return
        }
        if (error?.code === 'REQUEST_ABORTED') return
        sendProblem(res, {
          status: 400,
          code: 'INVALID_REQUEST',
          title: '请求无效',
          message: '无法读取请求体',
          detail: '读取请求体失败，请重试',
          retryable: true,
          traceId,
        })
        return
      }
    }

    const contentType = firstHeaderValue(req.headers, 'content-type')
    const baseTimeoutMs = positiveIntEnv('XIAOSU_HOST_TIMEOUT_MS', DEFAULT_TIMEOUT_MS)
    const timeoutMs = isLongOperation(method, backendPath, contentType)
      ? Math.max(baseTimeoutMs, LONG_TIMEOUT_MS)
      : baseTimeoutMs

    const target = `${backendBaseUrl()}${backendPath}${requestUrl.search}`
    const headers = buildForwardHeaders(req.headers, traceId)
    const controller = new AbortController()
    let timedOut = false
    let clientGone = false
    const timer = setTimeout(() => {
      timedOut = true
      controller.abort()
    }, timeoutMs)
    timer.unref?.()

    const onResClose = () => {
      if (!res.writableEnded) {
        clientGone = true
        controller.abort()
      }
    }
    res.on('close', onResClose)

    try {
      const init = {
        method,
        headers,
        redirect: 'manual',
        signal: controller.signal,
      }
      if (body && body.length > 0 && method !== 'GET' && method !== 'HEAD') init.body = body

      let upstream
      try {
        upstream = await fetch(target, init)
      } catch (error) {
        if (clientGone) return
        sendServiceUnavailable(res, ctx, {
          method,
          backendPath,
          traceId,
          timeoutMs,
          timedOut,
          reason: error?.name || 'fetch_failed',
        })
        return
      }

      let payload
      try {
        payload = Buffer.from(await upstream.arrayBuffer())
      } catch (error) {
        if (clientGone) return
        sendServiceUnavailable(res, ctx, {
          method,
          backendPath,
          traceId,
          timeoutMs,
          timedOut,
          reason: error?.name || 'response_read_failed',
        })
        return
      }

      if (clientGone || res.writableEnded || res.destroyed) return

      res.statusCode = upstream.status
      for (const key of RESPONSE_HEADER_WHITELIST) {
        const value = upstream.headers.get(key)
        if (value !== null && value !== undefined) res.setHeader(key, value)
      }
      if (!upstream.headers.get('x-trace-id')) res.setHeader('x-trace-id', traceId)

      if (method === 'HEAD') {
        res.end()
      } else {
        res.end(payload)
      }
    } catch (error) {
      if (clientGone) return
      ctx.logger?.warn?.(
        `[xiaosu] proxy ${method} ${backendPath} failed (trace=${traceId}, reason=${timedOut ? 'timeout' : error?.name || 'error'})`,
      )
      sendProblem(res, {
        type: 'https://xiaosu.local/problems/service-unavailable',
        status: 503,
        code: 'DOMAIN_SERVICE_UNAVAILABLE',
        title: '领域服务暂不可用',
        message: '领域服务暂不可用，请确认后端已启动',
        detail: '代理请求处理失败，请稍后重试',
        retryable: true,
        traceId,
      })
    } finally {
      clearTimeout(timer)
      res.off('close', onResClose)
    }
  }
}

// ---------------------------------------------------------------------------
// 工具调用的领域服务客户端（只读；默认以 user-engineer 身份读取）
// ---------------------------------------------------------------------------

function buildSearch(query) {
  if (!query || typeof query !== 'object') return ''
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query)) {
    if (value === undefined || value === null || value === '') continue
    if (Array.isArray(value)) {
      for (const entry of value) params.append(key, String(entry))
    } else {
      params.append(key, String(value))
    }
  }
  const search = params.toString()
  return search ? `?${search}` : ''
}

async function callBackend({ method = 'GET', path, query, body, signal, timeoutMs: timeoutOverride }) {
  const httpMethod = String(method || 'GET').toUpperCase()
  const url = `${backendBaseUrl()}${path}${buildSearch(query)}`
  const traceId = randomUUID()
  const headers = new Headers()
  headers.set('accept', 'application/json')
  headers.set('x-xiaosu-user', toolUser())
  headers.set('x-trace-id', traceId)
  const token = serviceTokenValue()
  if (token) headers.set('x-xiaosu-service-token', token)

  let payload
  if (body !== undefined && httpMethod !== 'GET' && httpMethod !== 'HEAD') {
    headers.set('content-type', 'application/json')
    payload = JSON.stringify(body)
  }

  const timeoutMs =
    typeof timeoutOverride === 'number' && Number.isFinite(timeoutOverride) && timeoutOverride > 0
      ? Math.floor(timeoutOverride)
      : toolTimeoutMs()
  const timeoutSignal = AbortSignal.timeout(timeoutMs)
  let combined = timeoutSignal
  if (signal && typeof AbortSignal.any === 'function') {
    try {
      combined = AbortSignal.any([signal, timeoutSignal])
    } catch {
      combined = timeoutSignal
    }
  }

  const init = { method: httpMethod, headers, signal: combined, redirect: 'manual' }
  if (payload !== undefined) init.body = payload

  let response
  try {
    response = await fetch(url, init)
  } catch {
    if (signal && signal.aborted) throw new Error('请求已取消')
    if (timeoutSignal.aborted) {
      throw new Error(`领域服务响应超时（${timeoutMs} ms）；请确认后端已启动且可访问（trace ${traceId}）`)
    }
    throw new Error(`无法连接领域服务；请确认后端已启动，并检查 XIAOSU_API_URL 配置（trace ${traceId}）`)
  }

  let rawText
  try {
    rawText = await response.text()
  } catch {
    if (signal && signal.aborted) throw new Error('请求已取消')
    if (timeoutSignal.aborted) throw new Error(`读取领域服务响应超时（${timeoutMs} ms，trace ${traceId}）`)
    throw new Error(`读取领域服务响应失败（trace ${traceId}）`)
  }

  const trace = response.headers.get('x-trace-id') || traceId
  let data
  let parsed = true
  try {
    data = rawText ? JSON.parse(rawText) : null
  } catch {
    parsed = false
  }

  if (!response.ok) {
    const problem = asRecord(data)
    const message = pickText(problem.message, problem.title, problem.detail) || response.statusText || '请求失败'
    const code = pickText(problem.code)
    const suffix = code ? `（${code}）` : ''
    throw new Error(`领域服务返回 HTTP ${response.status}${suffix}：${textOf(message, 240)}（trace ${trace}）`)
  }
  if (!parsed) throw new Error(`领域服务返回了无法解析的响应（HTTP ${response.status}，trace ${trace}）`)
  return { data, traceId: trace }
}

function unwrapPayload(data) {
  const raw = asRecord(data)
  const usefulKeys = [
    'scheme',
    'candidates',
    'versions',
    'baselines',
    'matches',
    'timeline',
    'items',
    'results',
    'hits',
    'chunks',
    'snippets',
    'route',
    'engine',
    'degraded',
    'answer',
    'table',
    'links',
    'report',
    'gates',
    'approvals',
  ]
  if (usefulKeys.some((key) => raw[key] !== undefined)) return raw
  for (const key of ['data', 'result']) {
    const nested = asRecord(raw[key])
    if (Object.keys(nested).length > 0) return { ...raw, ...nested }
  }
  return raw
}

function extractList(data) {
  if (Array.isArray(data)) return data
  const root = asRecord(data)
  for (const key of ['items', 'results', 'records', 'list', 'assets', 'products', 'customers', 'requirements', 'rows']) {
    if (Array.isArray(root[key])) return root[key]
  }
  for (const key of ['data', 'result']) {
    const nested = root[key]
    if (Array.isArray(nested)) return nested
    const nestedRecord = asRecord(nested)
    if (Object.keys(nestedRecord).length > 0) {
      const inner = extractList(nestedRecord)
      if (inner.length > 0) return inner
    }
  }
  return []
}

function extractTotal(data, fallback) {
  const root = asRecord(data)
  const sources = [
    root,
    asRecord(root.data),
    asRecord(root.result),
    asRecord(root.pagination),
    asRecord(root.meta),
  ]
  for (const source of sources) {
    const direct = numberOrUndefined(source.total ?? source.total_count ?? source.count)
    if (direct !== undefined) return direct
    const pagination = asRecord(source.pagination)
    const nested = numberOrUndefined(pagination.total ?? pagination.total_count ?? pagination.count)
    if (nested !== undefined) return nested
  }
  return fallback
}

// ---------------------------------------------------------------------------
// 记录规范化：只保留必要业务字段，客户敏感字段一律不返回
// ---------------------------------------------------------------------------

function unwrapRecord(data, scope) {
  let current = asRecord(data)
  const keysByScope = {
    customers: ['customer', 'item', 'record', 'data'],
    requirements: ['requirement', 'item', 'record', 'data'],
    products: ['product', 'item', 'record', 'data'],
    knowledge: ['asset', 'document', 'item', 'record', 'data'],
  }
  const keys = keysByScope[scope] || ['item', 'data']
  for (const key of keys) {
    const candidate = asRecord(current[key])
    if (Object.keys(candidate).length === 0) continue
    // 避免把自带 data 字段的真实记录误当包装层。
    if (key === 'data' && (current.id !== undefined || current.name !== undefined || current.title !== undefined || current.code !== undefined)) break
    current = candidate
    break
  }
  return current
}

function buildCustomerRecord(record, detail) {
  const base = asRecord(record)
  const out = {
    id: pickText(base.id, base.customer_id),
    code: pickText(base.code, base.customer_no, base.customer_code),
    name: pickText(base.name, base.customer_name, base.display_name),
    status: pickText(base.status, base.status_label, base.state),
    industry: pickText(base.industry, base.industry_name),
    region: pickText(base.region, base.region_name),
    owner_name: pickText(base.owner_name, asRecord(base.owner).name, base.owner),
    updated_at: pickText(base.updated_at, base.updatedAt, base.last_follow_up_at),
  }
  // 计数类字段可安全返回；联系人姓名、电话、邮箱、USCC 一律不返回。
  const contactCount = numberOrUndefined(
    pickFirstValue(base.contact_count, Array.isArray(base.contacts) ? base.contacts.length : undefined),
  )
  if (contactCount !== undefined) out.contact_count = contactCount
  const requirementCount = numberOrUndefined(base.requirement_count)
  if (requirementCount !== undefined) out.requirement_count = requirementCount
  const lastFollowUp = pickText(base.last_follow_up_at)
  if (lastFollowUp) out.last_follow_up_at = lastFollowUp
  if (base.is_demo === true) out.is_demo = true
  if (detail) {
    // 即使后端返回完整客户对象，也不把手机号、USCC、邮箱或联系人明细带出工具。
    out.level = pickText(base.level, base.grade, base.customer_level)
    out.tags = stringList(base.tags, 8)
  }
  return compact(out)
}

function buildRequirementRecord(record, detail) {
  const base = asRecord(record)
  const customer = asRecord(base.customer)
  const out = {
    id: pickText(base.id, base.requirement_id),
    code: pickText(base.code, base.requirement_no, base.requirement_code),
    title: pickText(base.title, base.name, base.summary, base.subject, base.requirement_title),
    customer_id: pickText(base.customer_id, customer.id),
    customer_name: pickText(base.customer_name, customer.name),
    status: pickText(base.status, base.status_label, base.state),
    route: routeOf(pickFirstValue(base.route, base.route_code, base.current_route, base.routing)),
    owner_name: pickText(base.owner_name, asRecord(base.owner).name, base.owner),
    updated_at: pickText(base.updated_at, base.updatedAt),
  }
  const currentSchemeId = pickText(
    base.current_scheme_id,
    base.latest_scheme_id,
    asRecord(base.current_scheme).id,
    typeof base.current_scheme === 'string' ? base.current_scheme : undefined,
  )
  if (currentSchemeId) out.current_scheme_id = currentSchemeId
  const baseline = asRecord(base.baseline) && Object.keys(asRecord(base.baseline)).length > 0
    ? asRecord(base.baseline)
    : asRecord(base.current_baseline)
  const baselineVersion = pickText(
    baseline.version_no,
    baseline.version,
    baseline.id,
    base.current_baseline_version,
    base.baseline_version,
  )
  if (baselineVersion) {
    out.baseline_version = baselineVersion
    out.baseline_confirmed = true
  } else if (base.baseline_confirmed !== undefined) {
    out.baseline_confirmed = Boolean(base.baseline_confirmed)
  }
  if (base.is_demo === true) out.is_demo = true
  if (detail) {
    const gaps = Array.isArray(base.gaps)
      ? base.gaps
      : Array.isArray(base.gap_questions)
        ? base.gap_questions
        : undefined
    if (gaps) out.gap_count = gaps.length
    out.notes = stringList(base.notes ?? base.caveats ?? base.warnings, 4)
  }
  return compact(out)
}

function buildProductRecord(record, detail) {
  const base = asRecord(record)
  const out = {
    id: pickText(base.id, base.product_id),
    code: pickText(base.code, base.product_code, base.sku, base.grade_code),
    name: pickText(base.name, base.product_name, base.display_name),
    status: pickText(base.status, base.status_label, base.state),
    category: pickText(
      base.material_category,
      base.polymer_code,
      base.category,
      base.family,
      base.material_family,
      base.category_name,
    ),
    version: pickText(base.version_no, base.version),
    updated_at: pickText(base.updated_at, base.updatedAt),
  }
  if (base.is_demo === true) out.is_demo = true
  if (detail) {
    out.polymer_code = pickText(base.polymer_code)
    out.supplier = pickText(base.supplier)
    out.base_polymer_id = pickText(
      base.base_polymer_id,
      base.base_polymer,
      base.base_polymer_code,
      asRecord(base.base_polymer_ref).code,
    )
    out.published_at = pickText(base.published_at, base.valid_from)
    const propertyCount = numberOrUndefined(
      pickFirstValue(base.property_count, Array.isArray(base.properties) ? base.properties.length : undefined, Array.isArray(base.property_values) ? base.property_values.length : undefined),
    )
    if (propertyCount !== undefined) out.property_count = propertyCount
    const formulaCount = numberOrUndefined(base.formula_count)
    if (formulaCount !== undefined) out.formula_count = formulaCount
  }
  return compact(out)
}

function buildKnowledgeRecord(record, detail) {
  const base = asRecord(record)
  const out = {
    id: pickText(base.id, base.asset_id),
    title: pickText(base.title, base.name, base.document_title),
    asset_type: pickText(base.asset_type, base.type, base.asset_type_label),
    status: pickText(base.status, base.status_label, base.state),
    classification: pickText(base.classification, base.security_level),
    version: pickText(base.version_no, base.version, base.current_version_no),
    updated_at: pickText(base.updated_at, base.updatedAt),
    validity: pickText(base.validity, base.valid_until, base.expires_at, base.valid_to),
    source: pickText(base.source, base.source_name),
  }
  if (base.is_demo === true) out.is_demo = true
  if (detail) {
    const chunkCount = numberOrUndefined(
      pickFirstValue(base.chunk_count, Array.isArray(base.chunks) ? base.chunks.length : undefined),
    )
    if (chunkCount !== undefined) out.chunk_count = chunkCount
    out.sync_status = pickText(base.sync_status, base.weknora_sync_status, base.index_status)
    out.license = pickText(base.license, base.license_name)
  }
  return compact(out)
}

const LOOKUP_SCOPES = {
  customers: { base: '/api/v1/customers', builder: buildCustomerRecord, label: '客户' },
  requirements: { base: '/api/v1/requirements', builder: buildRequirementRecord, label: '需求' },
  products: { base: '/api/v1/products', builder: buildProductRecord, label: '产品/基础资料' },
  knowledge: { base: '/api/v1/knowledge/assets', builder: buildKnowledgeRecord, label: '知识资产' },
}

const INTENT_QUERIES = {
  customers: '客户数',
  requirements: '进行中需求',
  pending: '待确认事项',
  overview: DEFAULT_DASHBOARD_QUERY,
}

function resolveDashboardQuery(input) {
  const explicit = textOf(input.query, 500)
  if (explicit) return explicit
  const intentRaw = textOf(input.intent, 120)
  if (!intentRaw) return DEFAULT_DASHBOARD_QUERY
  return INTENT_QUERIES[intentRaw.toLowerCase()] || intentRaw
}

// ---------------------------------------------------------------------------
// 数据助手（dashboard）
// ---------------------------------------------------------------------------

function cellValue(value) {
  if (value === null || value === undefined) return ''
  if (typeof value === 'string' || typeof value === 'number' || typeof value === 'boolean') return value
  if (Array.isArray(value)) return value.slice(0, 5).map((entry) => textOf(entry, 60)).join('；')
  return textOf(value, 140)
}

/** 数据助手 `scope` 是 { tenant_id, user_id, role, role_label }；只输出角色与范围描述，不暴露内部 id。 */
function normalizeScope(value) {
  if (value === undefined || value === null || value === '') return ''
  if (typeof value === 'string') return value.slice(0, 200)
  if (Array.isArray(value)) return textOf(value, 200)
  const obj = asRecord(value)
  const role = pickText(obj.role_label, obj.role)
  const tenant = pickText(obj.tenant_name, obj.tenant, obj.scope_note)
  const extras = stringList(pickFirstValue(obj.notes, obj.note, obj.description), 2)
  const parts = [role, tenant, ...extras].filter(Boolean)
  return (parts.join(' · ') || textOf(value, 160)).slice(0, 240)
}

function normalizeTableRows(value, columnsValue) {
  let rows = []
  let columns = []

  // 后端 table.columns 为 [{ key, label, align }]；字符串列名也兼容。
  const collectColumns = (rawColumns) => {
    if (!Array.isArray(rawColumns)) return []
    return rawColumns.map((column, index) => {
      if (typeof column === 'string') return { key: column, label: column }
      const obj = asRecord(column)
      const label =
        pickText(obj.label, obj.title, obj.name, obj.field, obj.column, obj.key) || `列${index + 1}`
      const key = pickText(obj.key, obj.field, obj.name, obj.column) || label
      return { key, label }
    })
  }

  const consume = (source) => {
    if (source === undefined || source === null) return
    if (Array.isArray(source)) {
      rows = source
      return
    }
    const obj = asRecord(source)
    if (Array.isArray(obj.rows)) rows = obj.rows
    else if (Array.isArray(obj.items)) rows = obj.items
    else if (Array.isArray(obj.data)) rows = obj.data
    else if (Array.isArray(obj.results)) rows = obj.results
    if (Array.isArray(obj.columns)) columns = collectColumns(obj.columns)
    else if (Array.isArray(obj.headers)) columns = collectColumns(obj.headers)
  }

  consume(value)
  if (columns.length === 0) columns = collectColumns(columnsValue)

  return rows.slice(0, 20).map((row) => {
    if (Array.isArray(row)) {
      const out = {}
      row.slice(0, 16).forEach((cell, index) => {
        out[columns[index]?.label || `col_${index + 1}`] = cellValue(cell)
      })
      return out
    }
    const obj = asRecord(row)
    if (Object.keys(obj).length === 0) return { value: cellValue(row) }
    if (columns.length > 0) {
      // 行对象按列 key 取值，输出用可读的列 label 作为键；未声明的列原样保留。
      const out = {}
      const used = new Set()
      for (const column of columns) {
        if (Object.prototype.hasOwnProperty.call(obj, column.key)) {
          out[column.label || column.key] = cellValue(obj[column.key])
          used.add(column.key)
        }
      }
      for (const [key, cell] of Object.entries(obj)) {
        if (!used.has(key)) out[key] = cellValue(cell)
      }
      if (Object.keys(out).length > 0) return out
    }
    const out = {}
    for (const [key, cell] of Object.entries(obj).slice(0, 16)) out[key] = cellValue(cell)
    return out
  })
}

function normalizeLinks(value) {
  const list = Array.isArray(value)
    ? value
    : value === undefined || value === null || value === ''
      ? []
      : [value]
  const out = []
  for (const entry of list) {
    if (typeof entry === 'string') {
      const href = toClientHref(entry)
      if (href) out.push({ label: textOf(entry, 80) || href, href })
      continue
    }
    const obj = asRecord(entry)
    const href = toClientHref(pickFirstValue(obj.href, obj.url, obj.link, obj.path, obj.to, obj.route))
    if (!href) continue
    const label = pickText(obj.label, obj.title, obj.name, obj.text, obj.record_label) || href
    out.push({ label: textOf(label, 80), href })
    if (out.length >= 10) break
  }
  return out
}

function normalizeAssistant(data, responseTraceId) {
  const raw = asRecord(data)
  const nested = Object.keys(asRecord(raw.result)).length > 0 ? asRecord(raw.result) : asRecord(raw.data)
  const root =
    ['answer', 'table', 'links', 'rows', 'results', 'clarification', 'question'].some((key) => raw[key] !== undefined)
      ? raw
      : { ...raw, ...nested }

  const clarification = pickText(
    root.clarification,
    root.clarify_question,
    root.clarification_question,
    root.clarifications,
  )
  let answer = pickText(root.answer, root.summary, root.text, root.message, root.content, root.question)
  let answerIsClarification = false
  if (!answer && clarification) {
    answer = clarification
    answerIsClarification = true
  }
  if (!answer) answer = '数据助手未返回文本回答；请查看表格与链接，或换用更明确的指标问题重试。'

  const tableSource = pickFirstValue(
    root.table,
    root.data_table,
    root.rows_table,
    root.rows,
    root.columns && root.rows ? { columns: root.columns, rows: root.rows } : undefined,
    Array.isArray(root.results) ? root.results : undefined,
    Array.isArray(root.data) ? root.data : undefined,
  )
  const table = normalizeTableRows(tableSource, pickFirstValue(root.columns, root.headers))
  const links = normalizeLinks(pickFirstValue(root.links, root.actions, root.references, root.records))

  // 数据助手把“口径/指标定义”放在 definitions 或 caliber/notes 中。
  const definitionParts = []
  for (const entry of (Array.isArray(root.definitions) ? root.definitions : []).slice(0, 6)) {
    if (typeof entry === 'string') {
      definitionParts.push(entry)
      continue
    }
    const obj = asRecord(entry)
    const label = pickText(obj.label, obj.name, obj.title)
    const content = pickText(obj.text, obj.description, obj.value, obj.definition)
    definitionParts.push(label && content ? `${label}：${content}` : content || label)
  }
  const caliber =
    definitionParts.filter(Boolean).join('；') ||
    pickText(
      root.caliber,
      root.calibration,
      root.metric_definition,
      root.metrics_definition,
      root.definition,
      root.scope_note,
    )
  const scope = normalizeScope(pickFirstValue(root.scope, root.permission_scope))
  const timeWindow = pickText(root.time_window, root.timeWindow, root.window, root.time_range, root.period, root.as_of)
  const mode = pickText(root.mode, root.engine, root.mode_label)
  const degradation = asRecord(root.degradation)
  const degraded =
    root.degraded === true ||
    root.is_degraded === true ||
    root.fallback === true ||
    degradation.degraded === true

  const notes = stringList(pickFirstValue(root.notes, root.caveats, root.warnings, root.assumptions), 6)
  const notice = pickText(
    root.notice,
    root.denied_reason,
    root.no_data_reason,
    root.permission_denied ? '当前账号无权查看该数据。' : '',
    root.no_data ? '权限范围内没有匹配的数据。' : '',
  )
  if (notice) notes.push(notice)
  if (clarification && !answerIsClarification) notes.push(`需要先澄清：${clarification}`)
  for (const followUp of stringList(
    pickFirstValue(
      root.follow_up_questions,
      root.follow_ups,
      root.followups,
      root.next_questions,
      root.suggestions,
    ),
    3,
  )) {
    notes.push(`可继续追问：${followUp}`)
  }
  if (degraded) {
    const reason = pickText(root.reason, root.degrade_reason, root.degraded_reason, degradation.reason)
    if (reason) notes.push(`降级说明：${reason}`)
  }

  return {
    answer,
    table,
    links,
    caliber,
    scope,
    time_window: timeWindow,
    mode,
    degraded,
    notes: limitNotes(notes, 8),
    trace_id: pickText(root.trace_id, root.traceId, responseTraceId) || responseTraceId,
  }
}

// ---------------------------------------------------------------------------
// 方案（scheme）：详情、版本时间线、只读匹配预览
// ---------------------------------------------------------------------------

function normalizeCandidate(entry, index) {
  const obj = asRecord(entry)
  const product = asRecord(obj.product)
  const match = asRecord(obj.match)
  const evidence = pickFirstValue(obj.evidence, obj.evidence_refs, obj.citations, obj.references)
  const evidenceCount = numberOrUndefined(
    pickFirstValue(
      obj.evidence_count,
      obj.evidenceCount,
      obj.evidence_total,
      Array.isArray(evidence) ? evidence.length : undefined,
      match.evidence_count,
    ),
  )

  const rawGaps = []
  for (const source of [
    obj.unverified_gaps,
    obj.gaps,
    obj.evidence_gaps,
    obj.missing,
    obj.open_gaps,
    obj.verification_gaps,
    obj.known_gaps,
  ]) {
    if (Array.isArray(source)) rawGaps.push(...source)
    else if (source !== undefined && source !== null && source !== '') rawGaps.push(source)
  }
  const gaps = stringList(rawGaps, 6)

  const out = {
    name:
      pickText(
        obj.product_name,
        obj.name,
        obj.title,
        obj.candidate_name,
        obj.display_name,
        product.name,
        product.grade_code,
        obj.grade_code,
        obj.product_code,
        obj.code,
        obj.candidate_id,
        obj.id,
      ) || `候选 ${index + 1}`,
    route: routeOf(pickFirstValue(obj.route, obj.route_code, obj.route_label, obj.routing, obj.strategy)),
    gaps,
  }
  const candidateId = pickText(obj.candidate_id, obj.id, obj.candidate_no, obj.code)
  if (candidateId) out.candidate_id = candidateId
  const confidence = pickText(
    obj.confidence_label,
    obj.confidence,
    obj.confidence_level,
    obj.credibility,
    match.confidence,
  )
  if (confidence) out.confidence = confidence
  const score = numberOrUndefined(
    pickFirstValue(
      obj.match_score,
      obj.match_score_pct,
      obj.match_percent,
      obj.score,
      obj.similarity,
      match.score,
      match.match_score,
    ),
  )
  if (score !== undefined) out.match_score = score
  if (evidenceCount !== undefined) out.evidence_count = evidenceCount
  return out
}

function normalizeGates(record) {
  const gates = {}
  const assign = (key, value) => {
    const rawKey = String(key || '').toLowerCase()
    let target = ''
    if (rawKey.includes('g1') || rawKey.includes('gate1') || rawKey.includes('gate_1') || rawKey.includes('direction')) target = 'g1'
    else if (rawKey.includes('g2') || rawKey.includes('gate2') || rawKey.includes('gate_2') || rawKey.includes('review')) target = 'g2'
    if (!target) return
    const text = labelOf(value)
    if (text) gates[target] = text
  }

  for (const container of [
    record.gates,
    record.approvals,
    record.approval,
    record.gate_status,
    record.gate_statuses,
  ]) {
    if (Array.isArray(container)) {
      for (const entry of container) {
        const obj = asRecord(entry)
        const gate = pickText(obj.gate, obj.gate_key, obj.stage, obj.type, obj.name).toUpperCase()
        const decision = pickText(obj.decision, obj.status, obj.result, obj.state, obj.outcome, obj.label)
        if (gate.includes('G1') && decision) gates.g1 = decision
        else if (gate.includes('G2') && decision) gates.g2 = decision
      }
      continue
    }
    const containerRecord = asRecord(container)
    if (Object.keys(containerRecord).length === 0) continue
    for (const [key, value] of Object.entries(containerRecord)) {
      if (value !== null && typeof value === 'object' && !Array.isArray(value)) {
        assign(key, pickText(value.decision, value.status, value.result, value.state, value.label) || value)
      } else {
        assign(key, value)
      }
    }
  }

  for (const [key, value] of Object.entries(asRecord(record))) {
    if (/^(g1|g2)(_|$)/i.test(key) || /^gate_(g1|g2)/i.test(key)) assign(key, value)
  }
  return gates
}

function normalizeReport(record) {
  const infoCandidates = [
    record.report,
    record.report_info,
    record.report_artifact,
    record.current_report,
    record.report_meta,
    record.report_summary,
  ]
    .map(asRecord)
    .filter((entry) => Object.keys(entry).length > 0)
  const info = infoCandidates[0] || {}
  const urlCandidates = [
    info.inline_url,
    info.url,
    info.html_url,
    info.href,
    info.access_url,
    info.download_url,
    record.report_url,
    record.report_inline_url,
  ]
  let url = ''
  for (const candidate of urlCandidates) {
    const href = toClientHref(candidate)
    if (href) {
      url = href
      break
    }
  }
  const status = pickText(info.status, info.state, record.report_status)
  const title = pickText(info.title, info.name, info.report_title, record.report_title)
  const available =
    Boolean(url) ||
    info.available === true ||
    record.report_available === true ||
    /sealed|ready|published|generated|available/i.test(status)
  return { available, url, title, status }
}

function emptyReport() {
  return { available: false, url: '', title: '', status: '' }
}

function normalizeSchemeDetail(data, responseTraceId) {
  const payload = unwrapPayload(Array.isArray(data) ? { items: data } : data)
  const scheme = Object.keys(asRecord(payload.scheme)).length > 0 ? asRecord(payload.scheme) : payload
  const view = { ...payload, ...scheme }

  const rawCandidates =
    [view.candidates, view.candidate_list, view.options, view.results, view.items].find(Array.isArray) || []
  const candidates = rawCandidates.slice(0, 8).map(normalizeCandidate)
  const gates = normalizeGates(view)
  const report = normalizeReport(view)

  const requirement = asRecord(view.requirement)
  const requirementId = pickText(view.requirement_id, requirement.id, payload.requirement_id)
  const schemeId = pickText(view.id, view.scheme_id, payload.scheme_id)
  const route = routeOf(pickFirstValue(view.route, view.route_code, view.route_label, view.routing, view.strategy, view.decision_route))
  const status = pickText(view.status, view.status_label, view.state)
  const versionNo = pickText(view.version_no, view.version, view.current_version_no, view.scheme_version)

  const notes = []
  const gapCount = candidates.reduce((sum, candidate) => sum + candidate.gaps.length, 0)
  if (rawCandidates.length === 0) {
    notes.push('未返回候选；方案可能尚未生成，或需要先在需求详情完成 G0 与方案生成。')
  } else if (gapCount > 0) {
    notes.push(`候选共标注 ${gapCount} 项未验证缺口；缺口不代表已满足，须补测或补充证据后由人工复核。`)
  }
  if (!gates.g1 || !gates.g2) notes.push('G1/G2 门禁状态不完整；请以工作台方案详情为准。')
  if (view.degraded === true || payload.degraded === true) {
    const reason = pickText(view.degrade_reason, payload.reason, view.reason)
    notes.push(`降级说明：${reason || '部分能力未启用或不可用，结果可能不完整'}`)
  }

  return {
    action: 'get',
    trace_id: pickText(view.trace_id, payload.trace_id, responseTraceId) || responseTraceId,
    requirement_id: requirementId,
    scheme_id: schemeId,
    version_no: versionNo,
    status,
    route,
    candidates,
    gates,
    report,
    versions: [],
    notes: limitNotes(notes, 8),
    disclaimer: TECH_DISCLAIMER,
  }
}

function normalizeSchemeVersions(data, responseTraceId, requirementIdArg) {
  const payload = Array.isArray(data) ? { versions: data } : unwrapPayload(data)
  let rawVersions = []
  if (Array.isArray(data)) rawVersions = data
  else if (Array.isArray(payload.timeline)) rawVersions = payload.timeline
  else if (Array.isArray(payload.items)) rawVersions = payload.items
  else if (Array.isArray(payload.results)) rawVersions = payload.results
  else if (Array.isArray(payload.versions) || Array.isArray(payload.schemes) || Array.isArray(payload.baselines)) {
    const schemeVersions = Array.isArray(payload.versions)
      ? payload.versions
      : Array.isArray(payload.schemes)
        ? payload.schemes
        : []
    rawVersions = [
      ...(Array.isArray(payload.baselines)
        ? payload.baselines.map((entry) => ({ ...asRecord(entry), __source: 'baseline' }))
        : []),
      ...schemeVersions.map((entry) => ({ ...asRecord(entry), __source: 'scheme' })),
    ]
  }

  const schemeStatuses = new Set(['draft', 'awaiting_g1', 'awaiting_g2', 'sealed', 'rejected', 'superseded'])
  const versions = rawVersions.slice(0, 20).map((entry) => {
    const obj = asRecord(entry)
    const explicitKind = pickText(obj.kind, obj.type, obj.version_kind, obj.entity_type)
    const statusText = labelOf(pickFirstValue(obj.status, obj.status_label, obj.state))
    const sourceTag = obj.__source
    const baselineFlag =
      /baseline|基线/i.test(explicitKind) ||
      sourceTag === 'baseline' ||
      obj.baseline_id !== undefined ||
      obj.confirmed_at !== undefined
    const schemeFlag =
      /scheme|方案/i.test(explicitKind) ||
      sourceTag === 'scheme' ||
      obj.scheme_id !== undefined ||
      Object.keys(asRecord(obj.scheme)).length > 0 ||
      schemeStatuses.has(statusText)
    const kind = baselineFlag ? 'baseline' : schemeFlag ? 'scheme' : explicitKind || 'version'
    const schemeId = baselineFlag
      ? ''
      : pickText(obj.scheme_id, asRecord(obj.scheme).id, kind === 'scheme' ? obj.id : '')
    return compact({
      version_no: pickText(obj.version_no, obj.version, obj.baseline_version, obj.scheme_version, obj.version_label),
      kind,
      status: statusText,
      created_at: pickText(obj.created_at, obj.createdAt, obj.confirmed_at, obj.time, obj.updated_at),
      summary: textOf(
        pickFirstValue(obj.summary, obj.diff_summary, obj.change_summary, obj.note, obj.description, obj.title),
        220,
      ),
      scheme_id: schemeId,
      parent_version_no: pickText(obj.parent_version_no, obj.parent_version, obj.parent),
    })
  })

  const requirementId = pickText(
    payload.requirement_id,
    asRecord(payload.requirement).id,
    requirementIdArg,
  )
  const notes = []
  if (versions.length === 0) {
    notes.push('未返回版本记录；可能尚未生成基线或方案版本，请确认需求已通过 G0。')
  } else {
    notes.push('版本时间线仅返回摘要；完整基线、差异与报告请在工作台需求/方案详情查看。')
  }

  return {
    action: 'versions',
    trace_id: pickText(payload.trace_id, responseTraceId) || responseTraceId,
    requirement_id: requirementId,
    scheme_id: '',
    version_no: '',
    status: '',
    route: '',
    candidates: [],
    gates: {},
    report: emptyReport(),
    versions,
    notes: limitNotes(notes, 8),
    disclaimer: TECH_DISCLAIMER,
  }
}

function normalizeMatches(data, responseTraceId, requirementIdArg, schemeIdArg) {
  const basePayload = Array.isArray(data) ? { candidates: data } : unwrapPayload(data)
  // 兼容 { matches: { route, candidates, ... } } 或 { preview: {...} } 这类包裹。
  const nestedMatches = Object.keys(asRecord(basePayload.matches)).length > 0 ? asRecord(basePayload.matches) : asRecord(basePayload.match_preview || basePayload.preview)
  const payload = Object.keys(nestedMatches).length > 0 ? { ...nestedMatches, ...basePayload } : basePayload
  const rawCandidates =
    [
      payload.candidates,
      payload.matches,
      asRecord(payload.match_preview).candidates,
      asRecord(payload.preview).candidates,
      payload.results,
      payload.options,
      payload.items,
    ].find(Array.isArray) || []
  const candidates = rawCandidates.slice(0, 8).map(normalizeCandidate)
  const route = routeOf(
    pickFirstValue(payload.route, payload.route_code, payload.routing, payload.decision, payload.strategy),
  )
  const notes = []
  const authorizationRequired =
    payload.authorization_required === true ||
    payload.authorization_required === 'true' ||
    payload.code === 'AUTHORIZATION_REQUIRED' ||
    payload.status === 'authorization_required'
  if (authorizationRequired) {
    notes.push('R3 库外探索需要用户明确授权；工具不会代为授权，请在需求/方案界面由用户确认。')
  }
  const rawNotes = stringList(
    pickFirstValue(payload.notes, payload.caveats, payload.warnings, payload.routing_notes),
    4,
  )
  notes.push(...rawNotes)
  if (candidates.length === 0) {
    notes.push('未返回匹配候选；请确认需求已通过 G0 基线确认，并检查必填需求参数是否完整。')
  }
  const topGaps = stringList(
    pickFirstValue(payload.unverified_gaps, payload.gaps_summary, payload.unverified, payload.gaps),
    4,
  )
  for (const gap of topGaps) notes.push(`未验证缺口：${gap}`)
  const gapCount = candidates.reduce((sum, candidate) => sum + candidate.gaps.length, 0)
  if (gapCount > 0) notes.push(`候选共标注 ${gapCount} 项未验证缺口；缺口不代表已满足。`)
  const coverage = pickFirstValue(payload.coverage_summary, payload.coverage, payload.coverage_matrix, payload.matrix)
  if (coverage !== undefined) {
    const coverageText = textOf(coverage, 260)
    if (coverageText) notes.push(`覆盖矩阵摘要：${coverageText}`)
  }
  if (payload.degraded === true) {
    notes.push(`降级说明：${pickText(payload.reason, payload.degrade_reason) || '部分能力未启用或不可用'}`)
  }
  notes.push('匹配预览仅运行路由与覆盖矩阵，不落方案版本、不生成报告；生成方案与 G0/G1/G2 门禁须在工作台由用户操作。')

  return {
    action: 'matches',
    trace_id: pickText(payload.trace_id, responseTraceId) || responseTraceId,
    requirement_id: pickText(payload.requirement_id, asRecord(payload.requirement).id, requirementIdArg),
    scheme_id: pickText(payload.scheme_id, schemeIdArg),
    version_no: '',
    status: labelOf(pickFirstValue(payload.status, payload.state)),
    route,
    candidates,
    gates: normalizeGates(payload),
    report: emptyReport(),
    versions: [],
    notes: limitNotes(notes, 8),
    disclaimer: TECH_DISCLAIMER,
  }
}

// ---------------------------------------------------------------------------
// 知识检索（knowledge search）
// ---------------------------------------------------------------------------

function normalizeSearchHit(entry, index) {
  const obj = asRecord(entry)
  const asset = asRecord(obj.asset)
  const document = asRecord(obj.document)
  const title =
    pickText(
      obj.title,
      obj.asset_title,
      obj.document_title,
      obj.asset_name,
      asset.title,
      asset.name,
      document.title,
      document.name,
      obj.name,
    ) || '未命名文档'
  const snippet = textOf(
    pickFirstValue(
      obj.snippet,
      obj.text,
      obj.content,
      obj.chunk,
      obj.chunk_text,
      obj.excerpt,
      obj.quote,
      obj.passage,
    ),
    500,
  )
  const hit = { rank: index + 1, title, snippet: snippet || '' }
  const assetId = pickText(obj.asset_id, obj.document_id, obj.knowledge_id, asset.id, document.id)
  if (assetId) hit.asset_id = assetId
  const version = pickText(
    obj.version_no,
    obj.asset_version,
    obj.version,
    obj.version_label,
    asset.version_no,
    asset.version,
    document.version_no,
  )
  if (version) hit.version = version
  const locatorRaw = pickFirstValue(
    obj.locator,
    obj.location,
    obj.position,
    obj.chunk_locator,
    obj.locator_text,
    obj.position_text,
  )
  const locator = textOf(locatorRaw, 160)
  if (locator) hit.locator = locator
  const score = numberOrUndefined(
    pickFirstValue(obj.score, obj.rank_score, obj.similarity, obj.relevance, obj.bm25_score),
  )
  if (score !== undefined) hit.score = score
  const source = pickText(obj.source, obj.source_name, asset.source, document.source)
  if (source) hit.source = source
  return hit
}

function normalizeKnowledgeSearch(data, responseTraceId, query, topK) {
  const root = Array.isArray(data) ? { results: data } : unwrapPayload(data)
  const rawResults =
    [root.results, root.items, root.hits, root.chunks, root.snippets, Array.isArray(root.data) ? root.data : undefined].find(
      Array.isArray,
    ) || []
  const results = rawResults.slice(0, topK).map(normalizeSearchHit)
  const degradation = asRecord(root.degradation)
  const degraded =
    root.degraded === true ||
    root.is_degraded === true ||
    root.fallback === true ||
    degradation.degraded === true
  const reason = pickText(root.reason, root.degrade_reason, root.degraded_reason, degradation.reason)
  const engine = pickText(root.engine, root.retrieval_engine, root.engine_name, root.mode)
  const total = numberOrUndefined(
    pickFirstValue(root.total, root.total_count, root.count),
  )
  const notes = stringList(pickFirstValue(root.notes, root.caveats, root.warnings), 4)
  const notice = pickText(root.notice)
  if (notice) notes.push(notice)
  if (degraded && reason) notes.push(`降级说明：${reason}`)
  if (results.length === 0) {
    notes.push('未检索到已发布、有效且当前账号有权访问的知识片段；请调整关键词，或确认文档已发布且未过期。')
  }

  return {
    query,
    top_k: topK,
    engine,
    degraded,
    reason,
    total: total ?? rawResults.length,
    results,
    notes: limitNotes(notes, 6),
    trace_id: pickText(root.trace_id, responseTraceId) || responseTraceId,
  }
}

// ---------------------------------------------------------------------------
// 工具渲染（模型看到的文本摘要）
// ---------------------------------------------------------------------------

function renderDashboardTool(_args, value) {
  const v = asRecord(value)
  const lines = []
  lines.push(
    `小塑数据助手（mode=${textOf(v.mode) || '未标注'}，degraded=${v.degraded ? '是' : '否'}，trace=${textOf(v.trace_id) || '-'}）`,
  )
  lines.push(`回答：${textOf(v.answer, 1200) || '（无）'}`)
  if (v.caliber) lines.push(`口径：${textOf(v.caliber, 300)}`)
  if (v.scope) lines.push(`范围：${textOf(v.scope, 200)}`)
  if (v.time_window) lines.push(`时间窗：${textOf(v.time_window, 160)}`)
  const table = Array.isArray(v.table) ? v.table : []
  if (table.length > 0) {
    lines.push(`表格（${table.length} 行）：`)
    table.forEach((row, index) => {
      const obj = asRecord(row)
      const parts = Object.entries(obj)
        .slice(0, 10)
        .map(([key, cell]) => `${key}=${textOf(cell, 70)}`)
      lines.push(`${index + 1}. ${parts.join('；')}`)
    })
  }
  const links = Array.isArray(v.links) ? v.links : []
  if (links.length > 0) {
    lines.push('相关记录：')
    for (const link of links) {
      const obj = asRecord(link)
      const href = textOf(obj.href)
      const label = textOf(obj.label)
      lines.push(label && label !== href ? `- ${label}：${href}` : `- ${href}`)
    }
  }
  for (const note of Array.isArray(v.notes) ? v.notes : []) lines.push(`注意：${textOf(note, 260)}`)
  lines.push('说明：只读查询结果，未修改任何业务数据；写操作与审批请在小塑 AI 工作台界面完成。')
  return textBlocks(lines)
}

function renderLookupTool(_args, value) {
  const v = asRecord(value)
  const scopeInfo = LOOKUP_SCOPES[v.scope]
  const label = scopeInfo ? scopeInfo.label : textOf(v.scope) || '记录'
  const lines = []
  lines.push(
    `小塑${label}查询（共 ${v.total ?? 0} 条，返回 ${v.count ?? 0} 条${v.truncated ? '，结果已截断' : ''}，trace=${textOf(v.trace_id) || '-'}）`,
  )
  const items = Array.isArray(v.items) ? v.items : []
  items.forEach((item, index) => {
    const obj = asRecord(item)
    const idText = obj.id ? `[${obj.id}] ` : ''
    const parts = Object.entries(obj)
      .filter(([key]) => key !== 'id')
      .slice(0, 9)
      .map(([key, cell]) => `${key}=${textOf(cell, 80)}`)
    lines.push(`${index + 1}. ${idText}${parts.join('；')}`)
  })
  if (items.length === 0) {
    lines.push('未查询到记录；请调整查询条件，或确认当前工具服务用户有权查看。')
  }
  if (v.note) lines.push(`说明：${textOf(v.note, 220)}`)
  lines.push('说明：只读查询，未修改任何业务数据；详细字段与写操作请在小塑 AI 工作台界面查看。')
  return textBlocks(lines)
}

function renderCandidateLines(lines, candidates) {
  const list = Array.isArray(candidates) ? candidates : []
  list.forEach((candidate, index) => {
    const obj = asRecord(candidate)
    const bits = [`路线 ${textOf(obj.route) || '未标注'}`]
    if (obj.match_score !== undefined) bits.push(`匹配分 ${obj.match_score}`)
    if (obj.confidence) bits.push(`可信度 ${textOf(obj.confidence)}`)
    if (obj.evidence_count !== undefined) bits.push(`证据 ${obj.evidence_count} 条`)
    const gaps = Array.isArray(obj.gaps) ? obj.gaps : []
    bits.push(`未验证缺口 ${gaps.length} 项`)
    lines.push(`${index + 1}. ${textOf(obj.name) || '未命名候选'}（${bits.join('，')}）`)
    for (const gap of gaps.slice(0, 3)) lines.push(`   - ${textOf(gap, 200)}`)
  })
}

function renderSchemeTool(_args, value) {
  const v = asRecord(value)
  const action = textOf(v.action)
  const lines = []
  const candidates = Array.isArray(v.candidates) ? v.candidates : []
  const gates = asRecord(v.gates)
  const report = asRecord(v.report)

  if (action === 'versions') {
    lines.push(`方案版本时间线（需求 ${textOf(v.requirement_id) || '未标注'}，trace=${textOf(v.trace_id) || '-'}）`)
    const versions = Array.isArray(v.versions) ? v.versions : []
    versions.forEach((entry) => {
      const obj = asRecord(entry)
      const bits = []
      if (obj.kind) bits.push(`类型=${textOf(obj.kind)}`)
      if (obj.status) bits.push(`状态=${textOf(obj.status)}`)
      if (obj.scheme_id) bits.push(`方案=${textOf(obj.scheme_id)}`)
      if (obj.created_at) bits.push(`时间=${textOf(obj.created_at)}`)
      if (obj.parent_version_no) bits.push(`父版本=${textOf(obj.parent_version_no)}`)
      lines.push(`- v${textOf(obj.version_no) || '?'}：${bits.join('，') || '无更多字段'}`)
      if (obj.summary) lines.push(`  摘要：${textOf(obj.summary, 220)}`)
    })
    if (versions.length === 0) lines.push('未返回版本记录。')
  } else {
    const heading = action === 'matches' ? '方案匹配预览' : '方案详情'
    lines.push(`${heading}（trace=${textOf(v.trace_id) || '-'}）`)
    lines.push(
      `需求：${textOf(v.requirement_id) || '未标注'}；方案：${textOf(v.scheme_id) || '未标注'}；版本：${textOf(v.version_no) || '未标注'}；状态：${textOf(v.status) || '未标注'}；路线：${textOf(v.route) || '未标注'}`,
    )
    if (candidates.length > 0) {
      lines.push(`候选（${candidates.length} 个）：`)
      renderCandidateLines(lines, candidates)
    } else {
      lines.push('候选：未返回')
    }
    if (action === 'get') {
      lines.push(`门禁：G1=${textOf(gates.g1) || '未标注'}；G2=${textOf(gates.g2) || '未标注'}`)
      const reportText = report.available
        ? `报告：可查看${report.title ? `（${textOf(report.title)}）` : ''}${report.url ? ` ${textOf(report.url)}` : ''}`
        : '报告：暂不可用或尚未生成'
      lines.push(reportText)
    }
  }
  for (const note of Array.isArray(v.notes) ? v.notes : []) lines.push(`注意：${textOf(note, 260)}`)
  lines.push(`声明：${textOf(v.disclaimer, 260)}`)
  return textBlocks(lines)
}

function renderKnowledgeSearchTool(_args, value) {
  const v = asRecord(value)
  const lines = []
  const results = Array.isArray(v.results) ? v.results : []
  lines.push(
    `知识检索「${textOf(v.query, 200)}」（engine=${textOf(v.engine) || '未标注'}，degraded=${v.degraded ? '是' : '否'}，返回 ${results.length}/${v.total ?? results.length} 条，trace=${textOf(v.trace_id) || '-'}）`,
  )
  results.forEach((entry) => {
    const obj = asRecord(entry)
    const meta = []
    if (obj.asset_id) meta.push(`asset=${textOf(obj.asset_id)}`)
    if (obj.version) meta.push(`版本=${textOf(obj.version)}`)
    if (obj.locator) meta.push(`位置=${textOf(obj.locator, 100)}`)
    if (obj.score !== undefined) meta.push(`分数=${obj.score}`)
    if (obj.source) meta.push(`来源=${textOf(obj.source, 80)}`)
    lines.push(`${obj.rank || ''}. ${textOf(obj.title) || '未命名文档'}${meta.length ? `（${meta.join('，')}）` : ''}`)
    lines.push(`   片段：${textOf(obj.snippet, 260) || '（无片段文本）'}`)
  })
  if (v.reason) lines.push(`降级原因：${textOf(v.reason, 200)}`)
  for (const note of Array.isArray(v.notes) ? v.notes : []) lines.push(`注意：${textOf(note, 260)}`)
  lines.push('说明：仅检索已发布、有效且当前账号有权访问的内容；片段是证据线索，须结合版本与定位核验，不得改写为已验证结论。')
  return textBlocks(lines)
}

// ---------------------------------------------------------------------------
// 工具定义
// ---------------------------------------------------------------------------

function createTools() {
  const dashboardTool = {
    name: 'xiaosu_dashboard',
    description:
      '读取小塑 AI 工作台的只读数据助手：客户数、进行中需求、待确认事项、产品物性、任务状态、文档同步等概览查询。返回回答、口径、时间窗、结果表与记录链接；查询由领域服务按工具服务用户的权限执行，不生成 SQL、不写数据。' +
      TOOL_TIMEOUT_NOTE,
    parameters: {
      type: 'object',
      additionalProperties: false,
      properties: {
        query: {
          type: 'string',
          description: `自然语言问题；留空时使用 intent 或默认问题“${DEFAULT_DASHBOARD_QUERY}”。`,
        },
        intent: {
          type: 'string',
          description:
            '可选的意图简写：customers、requirements、pending、overview；仅在 query 为空时生效，其他值按原问题处理。',
        },
      },
    },
    output: {
      schema: {
        type: 'object',
        additionalProperties: false,
        properties: {
          answer: { type: 'string' },
          table: { type: 'array', items: { type: 'object', additionalProperties: true } },
          links: {
            type: 'array',
            items: {
              type: 'object',
              additionalProperties: false,
              properties: { label: { type: 'string' }, href: { type: 'string' } },
              required: ['label', 'href'],
            },
          },
          caliber: { type: 'string' },
          scope: { type: 'string' },
          time_window: { type: 'string' },
          mode: { type: 'string' },
          degraded: { type: 'boolean' },
          notes: { type: 'array', items: { type: 'string' } },
          trace_id: { type: 'string' },
        },
        required: ['answer', 'table', 'links', 'caliber', 'scope', 'time_window', 'mode', 'degraded', 'notes', 'trace_id'],
      },
      render: renderDashboardTool,
    },
    timeoutMs: 75000,
    isConcurrencySafe() {
      return true
    },
    async execute(args, exec) {
      const input = asRecord(args)
      const query = resolveDashboardQuery(input)
      const { data, traceId } = await callBackend({
        method: 'POST',
        path: '/api/v1/assistant/query',
        body: { query },
        signal: exec?.signal,
        // 与 Client 的数据助手超时对齐（可能走 LLM，最多约 60s）。
        timeoutMs: Math.max(toolTimeoutMs(), 60000),
      })
      return normalizeAssistant(data, traceId)
    },
  }

  const lookupTool = {
    name: 'xiaosu_lookup',
    description:
      '查询小塑 AI 工作台中的客户、需求、产品/基础资料或知识资产。提供 id 时返回该记录的精简详情；否则按 query 搜索并返回最多 limit 条记录。工具只读、不写数据，且不会返回客户手机号、统一社会信用代码、邮箱或联系人明细等敏感字段；知识全文检索请用 xiaosu_knowledge_search。' +
      TOOL_TIMEOUT_NOTE,
    parameters: {
      type: 'object',
      additionalProperties: false,
      properties: {
        scope: {
          type: 'string',
          enum: ['customers', 'requirements', 'products', 'knowledge'],
          description:
            '要查询的对象：customers（客户）、requirements（需求）、products（产品/基础资料）、knowledge（知识资产列表或详情；全文检索请用 xiaosu_knowledge_search）。',
        },
        query: {
          type: 'string',
          description: '关键词；列表查询时使用，留空则列出最近的记录（受 limit 限制）。提供 id 时忽略。',
        },
        id: { type: 'string', description: '记录 ID；提供时返回该记录的精简详情，忽略 query 与 limit。' },
        limit: { type: 'integer', minimum: 1, maximum: 50, description: '列表返回条数，默认 10，范围 1–50。' },
      },
      required: ['scope'],
    },
    output: {
      schema: {
        type: 'object',
        additionalProperties: false,
        properties: {
          scope: { type: 'string', enum: ['customers', 'requirements', 'products', 'knowledge'] },
          count: { type: 'number' },
          total: { type: 'number' },
          truncated: { type: 'boolean' },
          items: { type: 'array', items: { type: 'object', additionalProperties: true } },
          note: { type: 'string' },
          trace_id: { type: 'string' },
        },
        required: ['scope', 'count', 'total', 'truncated', 'items', 'note', 'trace_id'],
      },
      render: renderLookupTool,
    },
    timeoutMs: 45000,
    isConcurrencySafe() {
      return true
    },
    async execute(args, exec) {
      const input = asRecord(args)
      const scope = textOf(input.scope).toLowerCase()
      const scopeInfo = LOOKUP_SCOPES[scope]
      if (!scopeInfo) {
        throw new Error('scope 必填，且必须为 customers、requirements、products 或 knowledge 之一')
      }
      const id = textOf(input.id, 200)
      const query = textOf(input.query, 200)
      const limit = clampInt(input.limit, 1, 50, 10)
      const note =
        scope === 'customers'
          ? '客户敏感字段（手机号、统一社会信用代码、邮箱、联系人明细）不通过工具返回；请在客户详情页查看。'
          : ''

      if (id) {
        const { data, traceId } = await callBackend({
          method: 'GET',
          path: `${scopeInfo.base}/${encodeURIComponent(id)}`,
          signal: exec?.signal,
        })
        const record = compact(scopeInfo.builder(unwrapRecord(data, scope), true))
        const items = Object.keys(record).length > 0 ? [record] : []
        return {
          scope,
          count: items.length,
          total: items.length,
          truncated: false,
          items,
          note,
          trace_id: traceId,
        }
      }

      const params = { page: 1, page_size: limit }
      if (query) {
        // 后端不同列表的搜索参数名可能为 q / search / keyword；同时携带以兼容，未知参数会被忽略。
        params.q = query
        params.search = query
        params.keyword = query
      }
      const { data, traceId } = await callBackend({
        method: 'GET',
        path: scopeInfo.base,
        query: params,
        signal: exec?.signal,
      })
      const rawItems = extractList(data)
      const total = extractTotal(data, rawItems.length)
      const items = rawItems
        .slice(0, limit)
        .map((entry) => compact(scopeInfo.builder(unwrapRecord(entry, scope), false)))
        .filter((entry) => Object.keys(entry).length > 0)
      return {
        scope,
        count: items.length,
        total,
        truncated: total > items.length || rawItems.length > limit,
        items,
        note,
        trace_id: traceId,
      }
    },
  }

  const schemeTool = {
    name: 'xiaosu_scheme',
    description:
      '只读查看小塑 AI 工作台的方案信息。action=get：读取方案状态、路线、候选摘要、G1/G2 门禁与报告可用性（需 scheme_id）；action=versions：查看需求的基线与方案版本时间线（需 requirement_id）；action=matches：运行需求的确定性匹配预览，只返回路由与候选摘要，不落方案版本（需 requirement_id，且需求已通过 G0）。本工具不会生成方案、提交反馈、批准或封存；G0/G1/G2、方案生成与报告操作必须由用户在工作台界面完成。结果包含未验证缺口与参考性声明。',
    parameters: {
      type: 'object',
      additionalProperties: false,
      properties: {
        action: {
          type: 'string',
          enum: ['get', 'versions', 'matches'],
          description:
            'get：读取方案详情摘要（需 scheme_id）；versions：查看需求的基线与方案版本时间线（需 requirement_id）；matches：运行需求的只读匹配预览（需 requirement_id）。',
        },
        scheme_id: { type: 'string', description: '方案 ID；action=get 时必填。' },
        requirement_id: { type: 'string', description: '需求 ID；action=versions 或 action=matches 时必填。' },
      },
      required: ['action'],
    },
    output: {
      schema: {
        type: 'object',
        additionalProperties: false,
        properties: {
          action: { type: 'string', enum: ['get', 'versions', 'matches'] },
          trace_id: { type: 'string' },
          requirement_id: { type: 'string' },
          scheme_id: { type: 'string' },
          version_no: { type: 'string' },
          status: { type: 'string' },
          route: { type: 'string' },
          candidates: {
            type: 'array',
            items: {
              type: 'object',
              additionalProperties: false,
              properties: {
                candidate_id: { type: 'string' },
                name: { type: 'string' },
                route: { type: 'string' },
                match_score: { type: 'number' },
                confidence: { type: 'string' },
                evidence_count: { type: 'number' },
                gaps: { type: 'array', items: { type: 'string' } },
              },
              required: ['name', 'route', 'gaps'],
            },
          },
          gates: {
            type: 'object',
            additionalProperties: false,
            properties: { g1: { type: 'string' }, g2: { type: 'string' } },
          },
          report: {
            type: 'object',
            additionalProperties: false,
            properties: {
              available: { type: 'boolean' },
              url: { type: 'string' },
              title: { type: 'string' },
              status: { type: 'string' },
            },
            required: ['available', 'url', 'title', 'status'],
          },
          versions: { type: 'array', items: { type: 'object', additionalProperties: true } },
          notes: { type: 'array', items: { type: 'string' } },
          disclaimer: { type: 'string' },
        },
        required: [
          'action',
          'trace_id',
          'requirement_id',
          'scheme_id',
          'version_no',
          'status',
          'route',
          'candidates',
          'gates',
          'report',
          'versions',
          'notes',
          'disclaimer',
        ],
      },
      render: renderSchemeTool,
    },
    timeoutMs: 45000,
    isConcurrencySafe() {
      return true
    },
    async execute(args, exec) {
      const input = asRecord(args)
      const action = textOf(input.action).toLowerCase()
      if (!['get', 'versions', 'matches'].includes(action)) {
        throw new Error('action 必须为 get、versions 或 matches')
      }

      if (action === 'get') {
        const schemeId = textOf(input.scheme_id, 200)
        if (!schemeId) {
          throw new Error(
            'xiaosu_scheme(action="get") 需要 scheme_id；可先通过 xiaosu_lookup(scope="requirements", id=...) 或工作台需求详情获取当前方案 ID',
          )
        }
        const { data, traceId } = await callBackend({
          method: 'GET',
          path: `/api/v1/schemes/${encodeURIComponent(schemeId)}`,
          signal: exec?.signal,
        })
        return normalizeSchemeDetail(data, traceId)
      }

      const requirementId = textOf(input.requirement_id, 200)
      if (!requirementId) {
        throw new Error(`xiaosu_scheme(action="${action}") 需要 requirement_id`)
      }

      if (action === 'versions') {
        const { data, traceId } = await callBackend({
          method: 'GET',
          path: `/api/v1/requirements/${encodeURIComponent(requirementId)}/versions`,
          signal: exec?.signal,
        })
        return normalizeSchemeVersions(data, traceId, requirementId)
      }

      const { data, traceId } = await callBackend({
        method: 'POST',
        path: `/api/v1/requirements/${encodeURIComponent(requirementId)}/matches`,
        body: {},
        signal: exec?.signal,
      })
      return normalizeMatches(data, traceId, requirementId, '')
    },
  }

  const knowledgeSearchTool = {
    name: 'xiaosu_knowledge_search',
    description:
      '检索小塑 AI 工作台知识库中已发布、有效且当前工具用户有权访问的知识片段，用于方案证据查证。返回片段、分数、资产 ID、版本与定位，以及检索引擎和 degraded 降级标记。工具只读，不发布、退役或回滚文档；没有命中时必须如实说明未检索到，不得编造证据。' +
      TOOL_TIMEOUT_NOTE,
    parameters: {
      type: 'object',
      additionalProperties: false,
      properties: {
        query: { type: 'string', description: '检索问题或关键词，必填。' },
        top_k: { type: 'integer', minimum: 1, maximum: 20, description: '返回片段数，默认 5，范围 1–20。' },
      },
      required: ['query'],
    },
    output: {
      schema: {
        type: 'object',
        additionalProperties: false,
        properties: {
          query: { type: 'string' },
          top_k: { type: 'number' },
          engine: { type: 'string' },
          degraded: { type: 'boolean' },
          reason: { type: 'string' },
          total: { type: 'number' },
          results: {
            type: 'array',
            items: {
              type: 'object',
              additionalProperties: false,
              properties: {
                rank: { type: 'number' },
                asset_id: { type: 'string' },
                title: { type: 'string' },
                version: { type: 'string' },
                locator: { type: 'string' },
                score: { type: 'number' },
                source: { type: 'string' },
                snippet: { type: 'string' },
              },
              required: ['rank', 'title', 'snippet'],
            },
          },
          notes: { type: 'array', items: { type: 'string' } },
          trace_id: { type: 'string' },
        },
        required: ['query', 'top_k', 'engine', 'degraded', 'reason', 'total', 'results', 'notes', 'trace_id'],
      },
      render: renderKnowledgeSearchTool,
    },
    timeoutMs: 45000,
    isConcurrencySafe() {
      return true
    },
    async execute(args, exec) {
      const input = asRecord(args)
      const query = textOf(input.query, 500)
      if (!query) throw new Error('query 不能为空')
      const topK = clampInt(input.top_k, 1, 20, 5)
      const { data, traceId } = await callBackend({
        method: 'GET',
        path: '/api/v1/knowledge/search',
        // 后端参数名以部署实例 OpenAPI 为准；同时携带 q/query 两个常见别名，互相兼容。
        query: { q: query, query, top_k: topK },
        signal: exec?.signal,
      })
      return normalizeKnowledgeSearch(data, traceId, query, topK)
    },
  }

  return [dashboardTool, lookupTool, schemeTool, knowledgeSearchTool]
}

// ---------------------------------------------------------------------------
// 可选服务注册（tools / systemPrompt），保持插件在缺少它们时仍可加载
// ---------------------------------------------------------------------------

function whenServiceAvailable(ctx, serviceName, callback) {
  let service
  try {
    service = typeof ctx.get === 'function' ? ctx.get(serviceName) : ctx[serviceName]
  } catch {
    service = undefined
  }
  if (service) {
    try {
      callback(ctx, service)
    } catch (error) {
      ctx.logger?.warn?.(`[xiaosu] ${serviceName} registration failed: ${error?.message || error}`)
    }
    return
  }
  if (typeof ctx.inject !== 'function') return
  try {
    ctx.inject([serviceName], (subCtx) => {
      let resolved
      try {
        resolved = typeof subCtx.get === 'function' ? subCtx.get(serviceName) : subCtx[serviceName]
      } catch {
        resolved = undefined
      }
      if (!resolved) return
      try {
        callback(subCtx, resolved)
      } catch (error) {
        subCtx.logger?.warn?.(`[xiaosu] ${serviceName} registration failed: ${error?.message || error}`)
      }
    })
  } catch (error) {
    ctx.logger?.warn?.(`[xiaosu] optional service ${serviceName} unavailable: ${error?.message || error}`)
  }
}

export function apply(ctx) {
  ctx.effect(() =>
    ctx.webServer.register({
      kind: 'prefix',
      path: PROXY_PREFIX,
      auth: 'anonymous',
      handler: createProxyHandler(ctx),
    }),
  )

  whenServiceAvailable(ctx, 'tools', (serviceCtx, tools) => {
    if (typeof tools.register !== 'function') return
    for (const tool of createTools()) {
      serviceCtx.effect(() => tools.register(tool))
    }
  })

  whenServiceAvailable(ctx, 'systemPrompt', (serviceCtx, systemPrompt) => {
    if (typeof systemPrompt.section !== 'function') return
    serviceCtx.effect(() =>
      systemPrompt.section({
        name: 'xiaosu:workbench',
        order: 1300,
        text: SYSTEM_PROMPT,
        interpolate: false,
      }),
    )
  })

  ctx.logger?.info?.('[xiaosu] host plugin ready: /xiaosu proxy, read-only tools, prompt section')
}
