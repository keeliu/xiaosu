// 共享常量、文案、格式化、hash 路由与查询参数同步工具。
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'

export const ROLE_LABELS = {
  admin: '平台管理员',
  sales: '销售/客户经理',
  engineer: '材料工程师',
  process: '工艺工程师',
  quality: '质量/法规',
  knowledge_admin: '知识运营管理员',
  viewer: '只读访客',
}

export const NAV_ITEMS = [
  { id: 'home', label: '首页', path: '/', adminOnly: false },
  { id: 'customers', label: '客户管理', path: '/customers', adminOnly: false },
  { id: 'requirements', label: '需求及方案管理', path: '/requirements', adminOnly: false },
  { id: 'knowledge', label: '知识库管理', path: '/knowledge', adminOnly: false },
  { id: 'masterData', label: '基础资料', path: '/master-data', adminOnly: false },
  { id: 'settings', label: '系统配置', path: '/settings', adminOnly: true },
]

export const REQ_STATUS = {
  received: { label: '草稿', tone: 'neutral' },
  clarifying: { label: '对话澄清', tone: 'info' },
  baseline_confirmed: { label: 'G0 已确认', tone: 'accent' },
  matching: { label: '产品匹配', tone: 'info' },
  optimizing: { label: 'R2 同基体优化', tone: 'info' },
  researching: { label: 'R3 库外探索', tone: 'info' },
  recommending: { label: 'R1 现有产品推荐', tone: 'info' },
  verifying: { label: '证据校核', tone: 'info' },
  awaiting_confirm: { label: '待评审', tone: 'warning' },
  feedback_triage: { label: '反馈分诊', tone: 'warning' },
  delivered: { label: '已封存/交付', tone: 'success' },
  needs_evidence: { label: '证据不足', tone: 'warning' },
  failed: { label: '失败', tone: 'danger' },
  cancelled: { label: '已取消', tone: 'neutral' },
  archived: { label: '已归档', tone: 'neutral' },
}

export const SCHEME_STATUS = {
  draft: { label: '草稿', tone: 'neutral' },
  awaiting_g1: { label: '待 G1 方向确认', tone: 'warning' },
  awaiting_g2: { label: '待 G2 工程复核', tone: 'warning' },
  sealed: { label: '已封存', tone: 'success' },
  rejected: { label: '已退回', tone: 'danger' },
  superseded: { label: '已被替代', tone: 'neutral' },
}

export const KA_STATUS = {
  received: { label: '已接收', tone: 'neutral' },
  parsing: { label: '解析中', tone: 'info' },
  extracted: { label: '已抽取待校对', tone: 'info' },
  pending_review: { label: '待审核', tone: 'warning' },
  approved: { label: '已审核待发布', tone: 'accent' },
  published: { label: '已发布', tone: 'success' },
  superseded: { label: '已被替代', tone: 'neutral' },
  expired: { label: '已过期', tone: 'warning' },
  archived: { label: '已归档', tone: 'neutral' },
  retired: { label: '已退役', tone: 'neutral' },
  retrieval_blocked: { label: '暂停召回', tone: 'danger' },
  rejected: { label: '审核驳回', tone: 'danger' },
  failed: { label: '解析失败', tone: 'danger' },
}

export const ASSET_TYPES = {
  product_document: '产品资料',
  tds: 'TDS/技术数据表',
  sds: 'SDS/安全数据表',
  formula_doc: '配方资料（受控）',
  process_sop: '工艺/SOP',
  patent: '专利',
  standard: '标准',
  literature: '技术文献',
  regulation: '法规/合规',
  report: '检测/试验报告',
  other: '其他',
}

export const CLASSIFICATIONS = { public: '公开', internal: '内部', confidential: '受控', restricted: '机密' }

export const MD_STATUS = {
  draft: { label: '草稿', tone: 'neutral' },
  pending_review: { label: '待审核', tone: 'warning' },
  approved: { label: '已审核', tone: 'accent' },
  published: { label: '已发布', tone: 'success' },
  expired: { label: '已过期', tone: 'warning' },
  superseded: { label: '已被替代', tone: 'neutral' },
  archived: { label: '已归档', tone: 'neutral' },
  rejected: { label: '已退回', tone: 'danger' },
  failed: { label: '失败', tone: 'danger' },
  error: { label: '失败', tone: 'danger' },
}

export const IMPORT_STATUS = {
  precheck: { label: '预检中', tone: 'info' },
  queued: { label: '排队中', tone: 'info' },
  running: { label: '运行中', tone: 'info' },
  paused: { label: '已暂停', tone: 'warning' },
  succeeded: { label: '已完成', tone: 'success' },
  partial: { label: '部分成功', tone: 'warning' },
  failed: { label: '失败', tone: 'danger' },
  cancelled: { label: '已取消', tone: 'neutral' },
}

export const FEEDBACK_CATEGORIES = [
  ['INSUFFICIENT_INFO', '信息不足/需补充澄清'],
  ['REQUIREMENT_CHANGE', '需求变更'],
  ['SWITCH_PRODUCT', '更换现有产品'],
  ['IMPROVE_PROPERTY', '同基体提升物性'],
  ['EXTERNAL_EXPLORATION', '库外证据探索'],
  ['DATA_QUALITY', '数据/证据质量问题'],
  ['NOISE_OR_NEW_RUN', '无关或另起任务'],
]

export const FEEDBACK_LABELS = Object.fromEntries(FEEDBACK_CATEGORIES)

export const EVIDENCE_LEVELS = {
  A: '已发布标准/TDS/批准记录',
  B: '同行评审文献/专利实施例',
  C: '内部演示资料/待验证线索',
}

export const IMPORT_KINDS = [
  { value: 'product', label: '产品库' },
  { value: 'property', label: '物性表' },
  { value: 'formula', label: '配方库' },
  { value: 'process', label: '工艺说明' },
  { value: 'patent', label: '专利与标准' },
  { value: 'literature', label: '技术文献' },
]

export const MD_KINDS = {
  products: 'product',
  'property-values': 'property',
  formulas: 'formula',
  'process-windows': 'process',
  patents: 'patent',
}

export const TASK_STATUS = {
  queued: { label: '排队中', tone: 'info' },
  pending: { label: '待执行', tone: 'info' },
  running: { label: '运行中', tone: 'info' },
  succeeded: { label: '成功', tone: 'success' },
  success: { label: '成功', tone: 'success' },
  completed: { label: '已完成', tone: 'success' },
  partial: { label: '部分成功', tone: 'warning' },
  failed: { label: '失败', tone: 'danger' },
  error: { label: '失败', tone: 'danger' },
  cancelled: { label: '已取消', tone: 'neutral' },
  paused: { label: '已暂停', tone: 'warning' },
  dead_letter: { label: '死信', tone: 'danger' },
  skipped: { label: '已跳过', tone: 'neutral' },
  warning: { label: '有警告', tone: 'warning' },
}

export function statusInfo(map, key, fallbackLabel) {
  if (key === undefined || key === null || key === '') return { label: fallbackLabel || '未知', tone: 'neutral' }
  return map[key] || { label: fallbackLabel || String(key), tone: 'neutral' }
}

export function labelOf(map, key, fallback = '—') {
  if (key === undefined || key === null || key === '') return fallback
  return map[key] || fallback
}

export function isAdminRole(role) {
  return role === 'admin'
}

// ---------- 格式化 ----------

function toDate(v) {
  if (!v) return null
  if (v instanceof Date) return isNaN(v.getTime()) ? null : v
  const d = new Date(v)
  return isNaN(d.getTime()) ? null : d
}

const pad = (n) => String(n).padStart(2, '0')

export function fmtDate(v) {
  const d = toDate(v)
  if (!d) return '—'
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}

export function fmtDateTime(v) {
  const d = toDate(v)
  if (!d) return '—'
  return `${fmtDate(d)} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

export function fmtTime(v) {
  const d = toDate(v)
  if (!d) return '—'
  return `${pad(d.getHours())}:${pad(d.getMinutes())}`
}

export function fmtNumber(v) {
  const n = Number(v)
  if (v === null || v === undefined || v === '' || isNaN(n)) return '—'
  return n.toLocaleString('zh-CN', { maximumFractionDigits: 2 })
}

export function fmtBytes(n) {
  const v = Number(n)
  if (isNaN(v) || v < 0) return '—'
  if (v < 1024) return `${v} B`
  if (v < 1024 * 1024) return `${(v / 1024).toFixed(1)} KB`
  return `${(v / 1024 / 1024).toFixed(1)} MB`
}

export function fmtElapsed(ms) {
  const v = Number(ms)
  if (isNaN(v) || v < 0) return '—'
  const total = Math.floor(v / 1000)
  const m = Math.floor(total / 60)
  const s = total % 60
  return m > 0 ? `${m} 分 ${pad(s)} 秒` : `${s} 秒`
}

export function fmtDuration(start, end) {
  const a = toDate(start)
  const b = end ? toDate(end) : null
  if (!a) return '—'
  const diff = (b || new Date()).getTime() - a.getTime()
  if (diff < 0) return '—'
  return fmtElapsed(diff)
}

export function fmtRelative(v) {
  const d = toDate(v)
  if (!d) return '—'
  const diff = Date.now() - d.getTime()
  const abs = Math.abs(diff)
  if (abs < 60 * 1000) return diff >= 0 ? '刚刚' : '即将'
  if (abs < 3600 * 1000) return diff > 0 ? `${Math.floor(abs / 60000)} 分钟前` : `${Math.floor(abs / 60000)} 分钟后`
  if (abs < 86400 * 1000) return diff > 0 ? `${Math.floor(abs / 3600000)} 小时前` : `${Math.floor(abs / 3600000)} 小时后`
  if (abs < 7 * 86400 * 1000) return diff > 0 ? `${Math.floor(abs / 86400000)} 天前` : `${Math.floor(abs / 86400000)} 天后`
  return fmtDate(d)
}

export function fmtCost(min, max, currency) {
  if ((min === null || min === undefined || min === '') && (max === null || max === undefined || max === '')) return '—'
  const cur = currency || 'CNY'
  const f = (x) => (x === null || x === undefined || x === '' ? '—' : fmtNumber(x))
  if (min !== null && min !== undefined && max !== null && max !== undefined && Number(min) !== Number(max)) return `${cur} ${f(min)}–${f(max)}`
  return `${cur} ${f(min !== null && min !== undefined ? min : max)}`
}

export function todayISO() {
  return fmtDate(new Date())
}

export function daysAgoISO(days) {
  const d = new Date()
  d.setDate(d.getDate() - days)
  return fmtDate(d)
}

export function initials(name) {
  const s = String(name || '').trim()
  if (!s) return '?'
  if (/^[\x00-\x7f]+$/.test(s)) {
    const parts = s.split(/\s+/).filter(Boolean)
    if (parts.length > 1) return (parts[0][0] + parts[1][0]).toUpperCase()
    return s.slice(0, 2).toUpperCase()
  }
  return s.slice(0, 2)
}

export function truncate(s, n = 80) {
  const t = String(s === null || s === undefined ? '' : s)
  return t.length > n ? `${t.slice(0, n - 1)}…` : t
}

export function asText(v) {
  if (v === null || v === undefined) return ''
  if (typeof v === 'string') return v
  if (typeof v === 'number' || typeof v === 'boolean') return String(v)
  try {
    return JSON.stringify(v)
  } catch (e) {
    return String(v)
  }
}

export function valueLabel(v) {
  if (v === null || v === undefined || v === '') return '—'
  if (typeof v === 'boolean') return v ? '是' : '否'
  if (Array.isArray(v)) return v.length ? v.map(valueLabel).join('、') : '—'
  if (typeof v === 'object') return asText(v)
  return String(v)
}

// ---------- 列表/响应规范化（容忍后端包装差异） ----------

export function listOf(data) {
  if (!data) return []
  if (Array.isArray(data)) return data
  const keys = ['items', 'results', 'data', 'rows', 'records', 'list']
  for (const k of keys) {
    if (Array.isArray(data[k])) return data[k]
  }
  return []
}

export function totalOf(data, arr) {
  if (data && typeof data === 'object') {
    for (const k of ['total', 'count', 'total_count']) {
      if (typeof data[k] === 'number') return data[k]
    }
  }
  return (arr || []).length
}

export function normalizeMe(data) {
  const raw = data && data.user ? data.user : data || {}
  const permissions = data && (data.permissions || raw.permissions)
  const perms = Array.isArray(permissions) ? permissions : permissions && typeof permissions === 'object' ? Object.keys(permissions).filter((k) => permissions[k]) : []
  const role = raw.role || 'viewer'
  return {
    ...raw,
    id: raw.id || '',
    name: raw.name || '用户',
    role,
    role_label: raw.role_label || ROLE_LABELS[role] || role,
    permissions: perms,
    is_admin: role === 'admin' || perms.includes('*'),
    demo_mode: !!(data && (data.demo_mode !== undefined ? data.demo_mode : data.is_demo)) || !!raw.is_demo,
    tenant: (data && (data.tenant || data.tenant_name)) || raw.tenant || raw.tenant_id || '',
    tenant_name: (data && (data.tenant_name || (data.tenant && data.tenant.name))) || raw.tenant_name || '',
    unread: (data && (data.unread_notifications ?? data.unread ?? data.notifications_unread)) ?? raw.unread ?? 0,
  }
}

export function canDo(me, perm) {
  if (!me) return false
  if (me.role === 'admin' || me.is_admin) return true
  const perms = me.permissions || []
  if (perms.includes('*')) return true
  if (perm === 'admin') return me.role === 'admin'
  if (perm === 'settings.read' || perm === 'settings.write') return me.role === 'admin'
  return perms.includes(perm)
}

// ---------- Hash 路由 ----------

export function parseHash(hash) {
  let raw = String(hash || '').replace(/^#/, '')
  if (!raw) raw = '/'
  if (raw.startsWith('dsh-app://')) {
    // 某些 DSH 上下文可能使用自定义协议；只取其 hash/路径部分。
    try {
      const u = new URL(raw)
      raw = u.hash ? u.hash.replace(/^#/, '') : u.pathname
    } catch (e) {
      raw = '/'
    }
  }
  if (!raw.startsWith('/')) raw = `/${raw}`
  const qi = raw.indexOf('?')
  const pathPart = qi >= 0 ? raw.slice(0, qi) : raw
  const search = qi >= 0 ? raw.slice(qi + 1) : ''
  const segs = pathPart.split('/').filter(Boolean).map((s) => {
    try {
      return decodeURIComponent(s)
    } catch (e) {
      return s
    }
  })
  const query = {}
  if (search) {
    const sp = new URLSearchParams(search)
    sp.forEach((v, k) => {
      query[k] = v
    })
  }
  return { raw: `/${segs.join('/')}`, path: `/${segs.join('/')}`, segs, query, search: qi >= 0 ? search : '' }
}

export function currentRoute() {
  try {
    const h = window.location.hash
    if (h) return parseHash(h)
  } catch (e) {
    /* ignore */
  }
  return parseHash('/')
}

export function buildHref(path) {
  if (!path) return '#/'
  if (path.startsWith('#')) return path
  return `#${path.startsWith('/') ? path : `/${path}`}`
}

export function navigateTo(path, opts = {}) {
  const href = buildHref(path)
  try {
    if (opts.replace) {
      const url = `${window.location.pathname}${window.location.search}${href}`
      window.history.replaceState(null, '', url)
      window.dispatchEvent(new Event('hashchange'))
    } else if (window.location.hash === href) {
      // 同一 hash：手动通知监听者，保证“再次点击当前模块”仍能重置子状态。
      window.dispatchEvent(new Event('hashchange'))
    } else {
      window.location.hash = href
    }
  } catch (e) {
    /* ignore */
  }
}

export function useHashRoute() {
  const [route, setRoute] = useState(() => currentRoute())
  useEffect(() => {
    const onChange = () => setRoute(currentRoute())
    window.addEventListener('hashchange', onChange)
    return () => window.removeEventListener('hashchange', onChange)
  }, [])
  return route
}

export function buildQueryString(values, defaults) {
  const sp = new URLSearchParams()
  Object.keys(values || {}).forEach((k) => {
    const v = values[k]
    if (v === undefined || v === null || v === '') return
    if (defaults && Object.prototype.hasOwnProperty.call(defaults, k) && String(defaults[k]) === String(v)) return
    sp.append(k, String(v))
  })
  return sp.toString()
}

/**
 * URL 驱动的筛选/分页状态：`q` 从 route.query 合并默认值派生；`setQuery` 写回 hash。
 * 页面内输入框用本地 state 承接，提交时调用 setQuery。
 */
export function useQueryParams(defaults, route, basePath) {
  const q = useMemo(() => ({ ...defaults, ...route.query }), [route.search, basePath])
  const defaultsRef = useRef(defaults)
  defaultsRef.current = defaults
  const setQuery = useCallback(
    (patch, opts = {}) => {
      const next = { ...q, ...patch }
      if (opts.resetPage !== false) next.page = defaultsRef.current.page || 1
      const qs = buildQueryString(next, defaultsRef.current)
      navigateTo(qs ? `${basePath}?${qs}` : basePath, { replace: !!opts.replace })
    },
    [q, basePath],
  )
  const queryString = useMemo(() => {
    const qs = buildQueryString(q, defaults)
    return qs ? `?${qs}` : ''
  }, [q])
  return [q, setQuery, queryString]
}

export function useMedia(query) {
  const get = () => {
    try {
      return window.matchMedia(query).matches
    } catch (e) {
      return true
    }
  }
  const [matches, setMatches] = useState(get)
  useEffect(() => {
    let mq
    try {
      mq = window.matchMedia(query)
    } catch (e) {
      return undefined
    }
    const onChange = () => setMatches(mq.matches)
    onChange()
    if (mq.addEventListener) mq.addEventListener('change', onChange)
    else if (mq.addListener) mq.addListener(onChange)
    return () => {
      if (mq.removeEventListener) mq.removeEventListener('change', onChange)
      else if (mq.removeListener) mq.removeListener(onChange)
    }
  }, [query])
  return matches
}

/** 挂起异步请求的加载/错误/数据状态（自动忽略过期响应）。 */
export function useResource(loader, deps) {
  const [state, setState] = useState({ loading: true, error: null, data: null })
  const [tick, setTick] = useState(0)
  const seq = useRef(0)
  useEffect(() => {
    const my = ++seq.current
    setState((s) => ({ loading: true, error: null, data: s.data }))
    Promise.resolve()
      .then(loader)
      .then((data) => {
        if (my === seq.current) setState({ loading: false, error: null, data })
      })
      .catch((error) => {
        if (my === seq.current) setState({ loading: false, error, data: null })
      })
    return () => {
      seq.current += 1
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...(deps || []), tick])
  const reload = useCallback(() => setTick((t) => t + 1), [])
  return { ...state, reload, setState }
}

export function setBodyClass(on) {
  // 仅用于滚动锁定：在弹窗打开时给根元素加类，不写入业务内容。
  try {
    if (on) document.documentElement.classList.add('xs-modal-open')
    else document.documentElement.classList.remove('xs-modal-open')
  } catch (e) {
    /* ignore */
  }
}

export function uid(prefix = 'xs') {
  return `${prefix}-${Math.random().toString(36).slice(2, 10)}`
}

export function clamp(v, min, max) {
  return Math.max(min, Math.min(max, v))
}

export function pick(obj, keys) {
  const out = {}
  keys.forEach((k) => {
    if (obj && obj[k] !== undefined) out[k] = obj[k]
  })
  return out
}

export function safeArray(v) {
  if (Array.isArray(v)) return v
  if (v === null || v === undefined || v === '') return []
  return [v]
}

export function getPath(obj, path, fallback) {
  if (!obj) return fallback
  const parts = String(path).split('.')
  let cur = obj
  for (let i = 0; i < parts.length; i += 1) {
    if (cur === null || cur === undefined) return fallback
    cur = cur[parts[i]]
  }
  return cur === undefined ? fallback : cur
}
