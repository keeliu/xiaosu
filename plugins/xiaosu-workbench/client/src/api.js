// 统一 API 客户端：/xiaosu/api/v1，Problem Details 解析、Idempotency-Key、超时、XHR 上传进度。
// 仅依赖浏览器 fetch / XMLHttpRequest / localStorage；不暴露任何密钥。

const API_BASE = '/xiaosu/api/v1'
const USER_KEY = 'xiaosu.user'
const DEFAULT_USER = 'user-admin'

export function getUserId() {
  try {
    return window.localStorage.getItem(USER_KEY) || DEFAULT_USER
  } catch (e) {
    return DEFAULT_USER
  }
}

export function setUserId(id) {
  try {
    if (id) window.localStorage.setItem(USER_KEY, id)
  } catch (e) {
    /* ignore */
  }
}

export function genKey(prefix = 'xs') {
  try {
    if (window.crypto && window.crypto.randomUUID) return `${prefix}-${window.crypto.randomUUID()}`
  } catch (e) {
    /* ignore */
  }
  return `${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`
}

/** 后端返回的路径以 /api/v1 开头；统一补 /xiaosu 前缀，避免重复。 */
export function apiUrl(path) {
  if (!path) return ''
  const p = String(path)
  if (/^(https?:)?\/\//i.test(p) || p.startsWith('blob:') || p.startsWith('data:')) return p
  if (p.startsWith('/xiaosu/')) return p
  if (p.startsWith('/xiaosu')) return p
  if (p.startsWith('/api/v1')) return `/xiaosu${p}`
  // 其余以 / 开头的路径视为 API 相对路径（如 /me、/customers），补全 API_BASE；
  // 只有显式 /xiaosu/... 或 /api/v1/... 才是代理绝对路径。
  if (p.startsWith('/')) return `${API_BASE}${p}`
  return `${API_BASE}/${p}`
}

export class ApiError extends Error {
  constructor(problem, status, traceId) {
    const p = problem && typeof problem === 'object' ? problem : {}
    const message = p.message || p.detail || p.title || `请求失败（HTTP ${status || '?'}）`
    super(message)
    this.name = 'ApiError'
    this.status = status || p.status || 0
    this.code = p.code || ''
    this.title = p.title || ''
    this.detail = p.detail || ''
    this.errors = Array.isArray(p.errors) ? p.errors : []
    this.traceId = traceId || p.trace_id || ''
    this.retryable = p.retryable !== undefined ? !!p.retryable : this.status >= 500
    this.problem = p
    this.payload = p
  }
}

export function errorText(err) {
  if (!err) return '未知错误'
  if (err.name === 'AbortError') return '请求超时，服务暂时没有响应，请稍后重试。'
  if (!(err instanceof ApiError)) {
    return err.message || '网络异常，无法连接小塑服务。'
  }
  let msg = err.message || '请求失败'
  const st = err.status
  if (st === 401 && !/身份|登录|凭据/.test(msg)) msg = `身份校验失败：${msg}`
  else if (st === 403 && !/权限/.test(msg)) msg = `无权限执行该操作：${msg}`
  else if (st === 404 && !/不存在|未找到/.test(msg)) msg = `资源不存在或已删除：${msg}`
  else if (st === 409 && !/冲突|已存在|重复|状态/.test(msg)) msg = `操作冲突：${msg}`
  else if (st === 422 && !/校验|格式|无效/.test(msg)) msg = `请求校验失败：${msg}`
  if (err.code && err.code !== 'VALIDATION_ERROR' && !msg.includes(err.code)) {
    // 对关键业务码给出更明确的行动指引
    if (err.code === 'DUPLICATE_USCC') msg = `统一社会信用代码已存在：${err.message}`
    else if (err.code === 'EXTERNAL_AUTHORIZATION_REQUIRED' || err.code === 'AUTHORIZATION_REQUIRED') {
      msg = '该需求需要库外探索授权（R3），请先确认授权后重试。'
    } else if (err.code === 'EXTERNAL_AUTHORIZATION_REQUIRED') msg = err.message
  }
  return msg
}

/** 错误附加信息（错误码 / trace_id / 字段错误），用于错误态与 Toast 的次级说明。 */
export function errorMeta(err) {
  if (!err || !(err instanceof ApiError)) return ''
  const bits = []
  if (err.code) bits.push(err.code)
  if (err.traceId) bits.push(`trace ${err.traceId}`)
  return bits.join(' · ')
}

function buildQuery(query) {
  if (!query) return ''
  const sp = new URLSearchParams()
  Object.keys(query).forEach((k) => {
    const v = query[k]
    if (v === undefined || v === null || v === '') return
    if (Array.isArray(v)) v.forEach((x) => x !== '' && x !== null && x !== undefined && sp.append(k, x))
    else sp.append(k, String(v))
  })
  const s = sp.toString()
  return s ? `?${s}` : ''
}

async function parseBody(res) {
  const ct = (res.headers.get('content-type') || '').toLowerCase()
  if (ct.includes('application/json') || ct.includes('+json')) {
    try {
      return await res.json()
    } catch (e) {
      return null
    }
  }
  const text = await res.text()
  return text
}

function resolveTrace(res, body) {
  const h = res && res.headers ? res.headers.get('x-trace-id') : ''
  return (body && body.trace_id) || h || ''
}

async function rawRequest(method, path, opts = {}) {
  const {
    body,
    query,
    timeoutMs = 30000,
    idempotency,
    headers: extraHeaders,
    signal,
    responseType,
  } = opts
  const url = apiUrl(path) + buildQuery(query)
  const headers = {
    Accept: 'application/json',
    'X-Xiaosu-User': getUserId(),
    ...(extraHeaders || {}),
  }
  let payload
  if (body instanceof FormData) {
    payload = body
  } else if (body !== undefined && body !== null) {
    headers['Content-Type'] = 'application/json'
    payload = JSON.stringify(body)
  }
  if (idempotency) headers['Idempotency-Key'] = idempotency

  const ctrl = new AbortController()
  const timer = window.setTimeout(() => ctrl.abort(), timeoutMs)
  const onAbort = () => ctrl.abort()
  if (signal) {
    if (signal.aborted) ctrl.abort()
    else signal.addEventListener('abort', onAbort)
  }
  let res
  try {
    res = await window.fetch(url, {
      method,
      headers,
      body: payload,
      credentials: 'same-origin',
      signal: ctrl.signal,
    })
  } catch (e) {
    window.clearTimeout(timer)
    if (signal) signal.removeEventListener('abort', onAbort)
    if (e && e.name === 'AbortError') {
      const err = new Error('请求超时或被取消')
      err.name = 'AbortError'
      throw err
    }
    const err = new Error('无法连接小塑服务，请检查后端服务或网络。')
    err.network = true
    throw err
  }
  window.clearTimeout(timer)
  if (signal) signal.removeEventListener('abort', onAbort)

  if (responseType === 'blob') {
    if (!res.ok) {
      let problem = null
      try {
        problem = await res.json()
      } catch (e) {
        problem = null
      }
      throw new ApiError(problem || { message: `下载失败（HTTP ${res.status}）` }, res.status, resolveTrace(res, problem))
    }
    return { blob: await res.blob(), response: res }
  }

  const data = await parseBody(res)
  if (!res.ok) {
    let problem = data
    if (!problem || typeof problem !== 'object') problem = { message: typeof data === 'string' && data ? data.slice(0, 300) : `请求失败（HTTP ${res.status}）` }
    throw new ApiError(problem, res.status, resolveTrace(res, problem))
  }
  return data === null || data === undefined ? {} : data
}

export function get(path, query, opts = {}) {
  return rawRequest('GET', path, { ...opts, query })
}
export function post(path, body, opts = {}) {
  return rawRequest('POST', path, { ...opts, body: body === undefined ? {} : body })
}
export function put(path, body, opts = {}) {
  return rawRequest('PUT', path, { ...opts, body: body === undefined ? {} : body })
}
export function patch(path, body, opts = {}) {
  return rawRequest('PATCH', path, { ...opts, body: body === undefined ? {} : body })
}
export function del(path, body, opts = {}) {
  return rawRequest('DELETE', path, { ...opts, body })
}

/** XHR 上传：逐文件/整体进度；返回解析后的响应。 */
export function uploadWithProgress(path, formData, opts = {}) {
  const { onProgress, idempotency, timeoutMs = 120000, method = 'POST', signal } = opts
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    const headers = { Accept: 'application/json', 'X-Xiaosu-User': getUserId() }
    if (idempotency) headers['Idempotency-Key'] = idempotency
    xhr.open(method, apiUrl(path), true)
    Object.keys(headers).forEach((k) => xhr.setRequestHeader(k, headers[k]))
    xhr.timeout = timeoutMs
    xhr.upload.onprogress = (ev) => {
      if (ev.lengthComputable && onProgress) onProgress(Math.min(100, Math.round((ev.loaded / ev.total) * 100)))
    }
    xhr.onload = () => {
      let data = null
      const ct = (xhr.getResponseHeader('content-type') || '').toLowerCase()
      if (ct.includes('json')) {
        try {
          data = JSON.parse(xhr.responseText)
        } catch (e) {
          data = null
        }
      } else {
        data = xhr.responseText
      }
      if (xhr.status >= 200 && xhr.status < 300) {
        if (onProgress) onProgress(100)
        resolve(data || {})
      } else {
        let problem = data
        if (!problem || typeof problem !== 'object') {
          problem = { message: typeof data === 'string' && data ? data.slice(0, 300) : `上传失败（HTTP ${xhr.status}）` }
        }
        reject(new ApiError(problem, xhr.status, xhr.getResponseHeader('x-trace-id') || (problem && problem.trace_id) || ''))
      }
    }
    xhr.onerror = () => {
      const err = new Error('网络异常，上传失败。')
      err.network = true
      reject(err)
    }
    xhr.ontimeout = () => {
      const err = new Error('上传超时，请重试。')
      err.name = 'AbortError'
      reject(err)
    }
    xhr.onabort = () => {
      const err = new Error('上传已取消。')
      err.name = 'AbortError'
      reject(err)
    }
    if (signal) {
      if (signal.aborted) {
        xhr.abort()
        return
      }
      signal.addEventListener('abort', () => xhr.abort())
    }
    xhr.send(formData)
  })
}

/** 下载受保护文件（带身份头），返回 Blob。 */
export function downloadBlob(path, query) {
  return rawRequest('GET', path, { query, responseType: 'blob', timeoutMs: 120000 })
}

export function saveBlob(blob, filename) {
  try {
    const url = window.URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = filename || 'download'
    a.rel = 'noopener'
    document.body.appendChild(a)
    a.click()
    a.remove()
    window.setTimeout(() => window.URL.revokeObjectURL(url), 1500)
  } catch (e) {
    /* ignore */
  }
}

/** 健康检查：兼容 Host 代理 /xiaosu/health、/xiaosu/ready 与领域服务 /healthz。 */
export async function checkHealth() {
  // Host 插件把 /xiaosu/health → /healthz、/xiaosu/ready → /readyz；只探测受支持的两个路径，避免无意义的 404 噪音。
  const candidates = ['/xiaosu/health', '/xiaosu/ready']
  let lastErr = null
  for (let i = 0; i < candidates.length; i += 1) {
    try {
      const res = await window.fetch(candidates[i], {
        method: 'GET',
        headers: { Accept: 'application/json', 'X-Xiaosu-User': getUserId() },
        credentials: 'same-origin',
        cache: 'no-store',
      })
      const ct = (res.headers.get('content-type') || '').toLowerCase()
      if (res.status === 404 || !ct.includes('json')) continue
      let data = null
      try {
        data = await res.json()
      } catch (e) {
        data = null
      }
      if (data && (data.status || data.service || data.version)) {
        return { ok: res.ok && data.status !== 'degraded' ? true : res.ok, data, url: candidates[i], degraded: data.status === 'degraded' }
      }
      // 非业务 404 页面（DSH SPA fallback）也跳过
    } catch (e) {
      lastErr = e
    }
  }
  return { ok: false, error: lastErr, data: null }
}

// ---------- 具体接口封装（路径与 docs/technical-spec.md §6.2 对齐） ----------

function formDataOf(fields, files, fileField = 'file') {
  const fd = new FormData()
  Object.keys(fields || {}).forEach((k) => {
    const v = fields[k]
    if (v === undefined || v === null || v === '') return
    if (Array.isArray(v)) v.forEach((x) => fd.append(k, x))
    else fd.append(k, String(v))
  })
  if (files) {
    if (Array.isArray(files)) files.forEach((f) => fd.append(fileField, f, f.name || 'file'))
    else fd.append(fileField, files, files.name || 'file')
  }
  return fd
}

export const api = {
  // 会话 / 首页 / 助手
  health: checkHealth,
  me: () => get('/me'),
  demoUsers: () => get('/demo/users'),
  demoSwitch: (userId) => post('/demo/switch', { user_id: userId, userId }),
  dashboard: () => get('/dashboard'),
  assistantQuery: (query, extra) => post('/assistant/query', { query, ...(extra || {}) }, { timeoutMs: 60000 }),
  notifications: (query) => get('/notifications', query),
  readNotification: (id) => post(`/notifications/${encodeURIComponent(id)}/read`, {}),

  // 客户
  customers: (query) => get('/customers', query),
  customer: (id) => get(`/customers/${encodeURIComponent(id)}`),
  createCustomer: (body, idem) => post('/customers', body, { idempotency: idem }),
  updateCustomer: (id, body) => patch(`/customers/${encodeURIComponent(id)}`, body),
  archiveCustomer: (id, body) => post(`/customers/${encodeURIComponent(id)}/archive`, body),
  mergeCustomer: (id, body) => post(`/customers/${encodeURIComponent(id)}/merge`, body),
  transferCustomer: (id, body) => post(`/customers/${encodeURIComponent(id)}/transfer`, body),
  addContact: (id, body) => post(`/customers/${encodeURIComponent(id)}/contacts`, body),
  updateContact: (id, body) => patch(`/contacts/${encodeURIComponent(id)}`, body),
  addFollowup: (id, body) => post(`/customers/${encodeURIComponent(id)}/follow-ups`, body),
  updateFollowup: (id, body) => patch(`/follow-ups/${encodeURIComponent(id)}`, body),
  customerRequirements: (id) => get(`/customers/${encodeURIComponent(id)}/requirements`),
  customerDraft: (fields, files, onProgress) => {
    const fd = formDataOf(fields, files, 'files')
    return uploadWithProgress('/assistant/customer-drafts', fd, { onProgress, timeoutMs: 90000 })
  },

  // 需求
  requirements: (query) => get('/requirements', query),
  createRequirement: (body, idem) => post('/requirements', body, { idempotency: idem }),
  requirement: (id) => get(`/requirements/${encodeURIComponent(id)}`),
  uploadAttachment: (id, file, onProgress, idem) => {
    const fd = new FormData()
    fd.append('file', file, file.name || 'file')
    return uploadWithProgress(`/requirements/${encodeURIComponent(id)}/attachments`, fd, { onProgress, idempotency: idem, timeoutMs: 120000 })
  },
  analyzeRequirement: (id, body) => post(`/requirements/${encodeURIComponent(id)}/analyze`, body || {}),
  answerDialogues: (id, body, idem) => post(`/requirements/${encodeURIComponent(id)}/dialogues`, body, { idempotency: idem }),
  validateFields: (id, body) => post(`/requirements/${encodeURIComponent(id)}/field-validate`, body || {}),
  baselines: (id) => get(`/requirements/${encodeURIComponent(id)}/baselines`),
  confirmBaseline: (id, body, idem) => post(`/requirements/${encodeURIComponent(id)}/baselines`, body, { idempotency: idem }),
  generateScheme: (id, body, idem) => post(`/requirements/${encodeURIComponent(id)}/schemes`, body, { idempotency: idem, timeoutMs: 180000 }),
  requirementVersions: (id) => get(`/requirements/${encodeURIComponent(id)}/versions`),
  runMatches: (id, body) => post(`/requirements/${encodeURIComponent(id)}/matches`, body || {}),
  imageSearch: (file) => {
    const fd = new FormData()
    fd.append('file', file, file.name || 'image')
    return uploadWithProgress('/products/image-search', fd, { timeoutMs: 90000 })
  },

  // 方案 / 报告 / 反馈
  scheme: (id) => get(`/schemes/${encodeURIComponent(id)}`),
  g1: (id, body) => post(`/schemes/${encodeURIComponent(id)}/g1`, body),
  g2: (id, body) => post(`/schemes/${encodeURIComponent(id)}/g2`, body),
  feedback: (id, body, idem) => post(`/schemes/${encodeURIComponent(id)}/feedback`, body, { idempotency: idem, timeoutMs: 120000 }),
  annotation: (id, body) => post(`/schemes/${encodeURIComponent(id)}/annotations`, body),
  evidence: (url) => get(url),

  // 知识库
  knowledgeOverview: () => get('/knowledge/overview'),
  knowledgeAssets: (query) => get('/knowledge/assets', query),
  knowledgeAsset: (id) => get(`/knowledge/assets/${encodeURIComponent(id)}`),
  knowledgeAction: (id, action, body) => post(`/knowledge/assets/${encodeURIComponent(id)}/${action}`, body || {}),
  uploadKnowledgeAsset: (fields, file, onProgress, idem) => {
    const fd = formDataOf(fields, file, 'file')
    return uploadWithProgress('/knowledge/assets', fd, { onProgress, idempotency: idem, timeoutMs: 180000 })
  },
  knowledgeSearch: (query) => get('/knowledge/search', query),
  knowledgeEval: () => get('/knowledge/eval'),
  knowledgeEvalRun: () => post('/knowledge/eval/run', {}, { timeoutMs: 180000 }),

  // 基础资料
  mdList: (resource, query) => get(`/${resource}`, query),
  mdItem: (resource, id) => get(`/${resource}/${encodeURIComponent(id)}`),
  datasheets: () => get('/datasheets'),
  datasheet: (productId) => get(`/datasheets/${encodeURIComponent(productId)}`),
  mdCreate: (resource, body) => post(`/${resource}`, body, { idempotency: genKey('md') }),
  mdUpdate: (resource, id, body) => patch(`/${resource}/${encodeURIComponent(id)}`, body),
  mdAction: (resource, id, action, body) => post(`/${resource}/${encodeURIComponent(id)}/${action}`, body || {}),
  productImageUrl: (id) => apiUrl(`/api/v1/products/${encodeURIComponent(id)}/image`),
  imageSearchForProduct: (file) => {
    const fd = new FormData()
    fd.append('file', file, file.name || 'image')
    return uploadWithProgress('/products/image-search', fd, { timeoutMs: 90000 })
  },

  // 导入
  importTemplate: (kind, format) => downloadBlob(`/imports/template/${encodeURIComponent(kind)}`, { format }),
  importPrecheck: (kind, file, onProgress) => {
    const fd = new FormData()
    fd.append('kind', kind)
    fd.append('file', file, file.name || 'file')
    return uploadWithProgress('/imports/precheck', fd, { onProgress, timeoutMs: 120000 })
  },
  importCommit: (id, body) => post(`/imports/${encodeURIComponent(id)}/commit`, body, { timeoutMs: 120000 }),
  imports: (query) => get('/imports', query),
  importJob: (id) => get(`/imports/${encodeURIComponent(id)}`),
  importAction: (id, action) => post(`/imports/${encodeURIComponent(id)}/${action}`, {}),
  importRows: (id, query) => get(`/imports/${encodeURIComponent(id)}/rows`, query),
  importReceipt: (id, type) => downloadBlob(`/imports/${encodeURIComponent(id)}/receipt`, { type }),

  // 治理 / 配置
  config: () => get('/config'),
  saveConfig: (body, idem) => put('/config', body, { idempotency: idem }),
  testConnector: (body) => post('/config/connectors/test', body || {}, { timeoutMs: 45000 }),
  users: (query) => get('/users', query),
  createUser: (body) => post('/users', body, { idempotency: genKey('user') }),
  updateUser: (id, body) => patch(`/users/${encodeURIComponent(id)}`, body),
  schedules: (query) => get('/schedules', query),
  createSchedule: (body) => post('/schedules', body, { idempotency: genKey('schedule') }),
  updateSchedule: (id, body) => patch(`/schedules/${encodeURIComponent(id)}`, body),
  runSchedule: (id) => post(`/schedules/${encodeURIComponent(id)}/run`, {}, { timeoutMs: 120000 }),
  tasks: (query) => get('/tasks', query),
  retryTask: (id) => post(`/tasks/${encodeURIComponent(id)}/retry`, {}, { timeoutMs: 60000 }),
  audit: (query) => get('/audit', query),
  auditExport: (query) => downloadBlob('/audit/export', query),
  memories: (query) => get('/memories', query),
  confirmMemory: (id, body) => post(`/memories/${encodeURIComponent(id)}/confirm`, body || {}),
  deleteMemory: (id) => del(`/memories/${encodeURIComponent(id)}`),

  // 通用
  get,
  post,
  put,
  patch,
  del,
  uploadRaw: uploadWithProgress,
}
