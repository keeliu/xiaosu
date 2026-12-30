// 应用外壳：顶部六模块导航、演示用户切换、通知、全局助手抽屉、帮助、Toast、hash 路由分发。
import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { h, Fragment } from './jsx.js'
import { api, errorText, errorMeta, setUserId } from './api.js'
import { Icon } from './icons.jsx'
import {
  Avatar,
  Button,
  Drawer,
  ErrorState,
  IconButton,
  Input,
  LoadingBlock,
  Modal,
  Notice,
  Select,
  Spinner,
  Toaster,
  cx,
} from './ui.jsx'
import {
  NAV_ITEMS,
  ROLE_LABELS,
  canDo,
  currentRoute,
  fmtDateTime,
  fmtRelative,
  listOf,
  navigateTo,
  normalizeMe,
  parseHash,
  useHashRoute,
} from './util.js'
import { AssistantPanel } from './Assistant.jsx'
import { HomePage } from './pages/HomePage.jsx'
import { CustomersPage } from './pages/CustomersPage.jsx'
import { RequirementsPage, RequirementDetailPage } from './pages/RequirementsPage.jsx'
import { SchemeDetailPage } from './pages/SchemeDetailPage.jsx'
import { KnowledgePage } from './pages/KnowledgePage.jsx'
import { MasterDataPage } from './pages/MasterDataPage.jsx'
import { SettingsPage } from './pages/SettingsPage.jsx'

const DEFAULT_USER = 'user-admin'

class AppErrorBoundary extends React.Component {
  constructor(props) {
    super(props)
    this.state = { error: null }
  }
  static getDerivedStateFromError(error) {
    return { error }
  }
  componentDidCatch(error) {
    // 仅打印到控制台，便于验收排查；不向宿主写入内容
    try {
      console.error('[xiaosu-workbench] UI error', error)
    } catch (e) {
      /* ignore */
    }
  }
  render() {
    if (this.state.error) {
      return (
        <div className="xs-app">
          {this.props.styleNode}
          <main className="xs-main" id="xs-main">
            <div className="xs-perm-banner" role="alert">
              <div className="xs-perm-banner__icon">
                <Icon name="alert" size={24} />
              </div>
              <h1 className="xs-page-header__title">界面遇到未预期的问题</h1>
              <p className="xs-muted">
                小塑 AI 工作台渲染时发生错误，已尽量保护已填写的数据。可以重试；若持续出现，请刷新页面或联系管理员。
              </p>
              <div className="xs-row" style={{ justifyContent: 'center' }}>
                <Button
                  variant="primary"
                  icon="refresh"
                  onClick={() => {
                    this.setState({ error: null })
                  }}
                >
                  重试渲染
                </Button>
                <Button
                  onClick={() => {
                    try {
                      window.location.hash = '#/'
                      window.location.reload()
                    } catch (e) {
                      /* ignore */
                    }
                  }}
                >
                  回到首页
                </Button>
              </div>
              <pre className="xs-pre" style={{ marginTop: 8, maxWidth: '100%', textAlign: 'left' }}>
                {String((this.state.error && this.state.error.message) || this.state.error || '')}
              </pre>
            </div>
          </main>
        </div>
      )
    }
    return this.props.children
  }
}

function NotificationPanel({ items, loading, error, onRead, onRefresh, onClose }) {
  return (
    <div className="xs-popover" role="dialog" aria-label="通知中心">
      <div className="xs-popover__head">
        <span className="xs-popover__title">通知</span>
        <div className="xs-row xs-row--tight">
          <IconButton icon="refresh" label="刷新通知" size={15} onClick={onRefresh} />
          <IconButton icon="close" label="关闭通知" size={15} onClick={onClose} />
        </div>
      </div>
      {loading ? (
        <div className="xs-row xs-small xs-muted" style={{ padding: 12 }}>
          <Spinner size={14} /> 正在加载通知…
        </div>
      ) : error ? (
        <div style={{ padding: 12 }}>
          <ErrorState error={error} compact onRetry={onRefresh} title="通知加载失败" />
        </div>
      ) : !items.length ? (
        <div className="xs-small xs-muted" style={{ padding: 16, textAlign: 'center' }}>
          暂无通知
        </div>
      ) : (
        <div className="xs-popover__list">
          {items.map((n) => {
            const read = !!(n.read_at || n.is_read || n.read)
            return (
              <button
                key={n.id || `${n.title}-${n.created_at}`}
                type="button"
                className={cx('xs-notif-item', read ? '' : 'xs-notif-item--unread')}
                onClick={() => onRead(n)}
              >
                <div className="xs-notif-item__title">
                  {n.title || n.kind || '通知'} {read ? null : <span className="xs-tag xs-tag--info">未读</span>}
                </div>
                <div className="xs-notif-item__body">{n.body || n.message || n.content || ''}</div>
                <div className="xs-notif-item__time">{fmtRelative(n.created_at || n.time)}</div>
              </button>
            )
          })}
        </div>
      )}
    </div>
  )
}

function HelpModal({ open, onClose, me }) {
  return (
    <Modal
      open={open}
      title="帮助与快捷键"
      subtitle="小塑 AI 工作台 · 使用说明与演示数据声明"
      onClose={onClose}
      size="wide"
      icon="help"
      footer={<Button variant="primary" onClick={onClose}>知道了</Button>}
    >
      <div className="xs-stack">
        <Notice tone="warning" title="演示数据声明">
          当前为演示环境时，首页、客户、需求、方案、知识库与基础资料中的数据均为演示数据，不构成生产配方、报价或合规结论；正式使用须由授权人员复核并完成试模/量产验证。
        </Notice>
        <div className="xs-help-grid">
          <section aria-labelledby="xs-help-kb">
            <h3 className="xs-subsection__title" id="xs-help-kb">
              键盘快捷键
            </h3>
            <div className="xs-help-list">
              <div className="xs-help-list__row">
                <span>跳到主内容</span>
                <span className="xs-kbd">Tab</span>
              </div>
              <div className="xs-help-list__row">
                <span>打开全局搜索</span>
                <span>
                  <span className="xs-kbd">Ctrl/⌘</span> + <span className="xs-kbd">K</span>
                </span>
              </div>
              <div className="xs-help-list__row">
                <span>打开本帮助</span>
                <span className="xs-kbd">?</span>
              </div>
              <div className="xs-help-list__row">
                <span>关闭弹窗 / 抽屉</span>
                <span className="xs-kbd">Esc</span>
              </div>
              <div className="xs-help-list__row">
                <span>关闭面板内菜单</span>
                <span className="xs-kbd">Esc</span>
              </div>
              <div className="xs-help-list__row">
                <span>对话框内移动焦点</span>
                <span>
                  <span className="xs-kbd">Tab</span> / <span className="xs-kbd">Shift</span>+<span className="xs-kbd">Tab</span>
                </span>
              </div>
              <div className="xs-help-list__row">
                <span>数据助手发送</span>
                <span>
                  <span className="xs-kbd">Ctrl/⌘</span> + <span className="xs-kbd">Enter</span>
                </span>
              </div>
            </div>
          </section>
          <section aria-labelledby="xs-help-flow">
            <h3 className="xs-subsection__title" id="xs-help-flow">
              需求到方案的主流程
            </h3>
            <ol className="xs-help-list" style={{ listStyle: 'decimal', paddingLeft: 18, gap: 4 }}>
              <li>客户管理：新建客户、记录联系人与跟进。</li>
              <li>需求及方案管理：新增需求，上传图片/文件，助手结构化澄清（最多 3 个问题）。</li>
              <li>确认 G0 基线并生成方案（R1 现有产品 / R2 同基体优化 / R3 库外探索需授权）。</li>
              <li>方案详情：查看候选、证据与引用、HTML 报告；G1 方向确认、G2 工程复核封存。</li>
              <li>提交反馈：分批到澄清 / 重匹配 / 优化 / 补证，生成新版本并保留旧版。</li>
            </ol>
          </section>
          <section aria-labelledby="xs-help-role">
            <h3 className="xs-subsection__title" id="xs-help-role">
              角色与权限说明
            </h3>
            <div className="xs-help-list">
              {(me && me.role) ? (
                <div className="xs-help-list__row">
                  <span>当前身份</span>
                  <span className="xs-strong">
                    {me.name} · {me.role_label || ROLE_LABELS[me.role] || me.role}
                  </span>
                </div>
              ) : null}
              <div>销售：客户与需求录入、跟进、G0、反馈；不能生成方案或执行 G1/G2。</div>
              <div>材料/工艺工程师：需求澄清、G0、生成方案、G1；工艺可执行 G2。</div>
              <div>质量/法规：G2 复核、知识审核、主数据审核、审计查看。</div>
              <div>知识运营管理员：知识审核/发布/退役、主数据、导入。</div>
              <div>只读访客：浏览首页、客户、需求、知识、基础资料；不能写入或审批。</div>
              <div>系统配置仅平台管理员可见；无权限地址会显示无权限说明，不会出现空白页。</div>
              {me && me.demo_mode ? <div>演示模式：右上角头像可切换演示用户，用于验收不同角色视图。</div> : null}
            </div>
          </section>
          <section aria-labelledby="xs-help-safe">
            <h3 className="xs-subsection__title" id="xs-help-safe">
              数据与安全说明
            </h3>
            <div className="xs-help-list">
              <div>方案中的匹配度、可信度、成本区间不是成功率或报价保证；缺口会如实展示。</div>
              <div>报告在受控 iframe 中预览，仅允许弹窗，不开启同源/脚本权限；新窗口打开使用 noopener noreferrer。</div>
              <div>密钥类配置只显示掩码；界面不会回显明文，也不会写入浏览器缓存。</div>
              <div>知识检索在 WeKnora 未配置或不可用时降级为本地证据，并明确提示。</div>
              <div>所有关键写操作写入审计；错误信息附带 trace_id 便于排查。</div>
              <div>导入物性表/配方/工艺时先预检、后提交；运行中任务不会显示为成功。</div>
            </div>
          </section>
        </div>
        <p className="xs-small xs-muted">
          使用入口：顶部导航 首页 / 客户管理 / 需求及方案管理 / 知识库管理 / 基础资料 / 系统配置（仅管理员）。更多行为契约见仓库 docs/technical-spec.md 与设计规范。
        </p>
      </div>
    </Modal>
  )
}

function permPage(title, description, ctx) {
  return (
    <div className="xs-perm-banner" role="alert">
      <div className="xs-perm-banner__icon">
        <Icon name="lock" size={24} />
      </div>
      <h1 className="xs-page-header__title">{title}</h1>
      <p className="xs-muted">{description}</p>
      <div className="xs-row" style={{ justifyContent: 'center' }}>
        <Button variant="primary" icon="home" onClick={() => ctx.navigate('/')}>
          返回首页
        </Button>
      </div>
    </div>
  )
}

export function App({ tokenCss = '', css = '' }) {
  const route = useHashRoute()
  const [me, setMe] = useState(null)
  const [meLoading, setMeLoading] = useState(true)
  const [meError, setMeError] = useState(null)
  const [demoUsers, setDemoUsers] = useState([])
  const [toasts, setToasts] = useState([])
  const [assistantOpen, setAssistantOpen] = useState(false)
  const [assistantSeed, setAssistantSeed] = useState('')
  const [helpOpen, setHelpOpen] = useState(false)
  const [notifOpen, setNotifOpen] = useState(false)
  const [notifs, setNotifs] = useState([])
  const [notifUnread, setNotifUnread] = useState(0)
  const [notifLoading, setNotifLoading] = useState(false)
  const [notifError, setNotifError] = useState(null)
  const [userMenuOpen, setUserMenuOpen] = useState(false)
  const [searchOpen, setSearchOpen] = useState(false)
  const [searchScope, setSearchScope] = useState('requirements')
  const [searchText, setSearchText] = useState('')
  const [health, setHealth] = useState({ loading: true, ok: true, data: null })
  const [switching, setSwitching] = useState(false)
  const [pageNonce, setPageNonce] = useState(0)
  const toastSeq = useRef(0)
  const timers = useRef({})
  const utilsRef = useRef(null)
  const mainRef = useRef(null)
  const shellRef = useRef(null)
  const focusSearchInput = useCallback(() => {
    const el = document.getElementById('xs-global-search')
    if (el && el.focus) el.focus()
  }, [])

  const dismissToast = useCallback((id) => {
    setToasts((list) => list.filter((t) => t.id !== id))
    if (timers.current[id]) {
      window.clearTimeout(timers.current[id])
      delete timers.current[id]
    }
  }, [])

  const pushToast = useCallback(
    (kind, message, opts = {}) => {
      const id = ++toastSeq.current
      const k = kind === 'error' ? 'error' : kind === 'success' ? 'success' : kind === 'warning' ? 'warning' : 'info'
      const item = { id, kind: k, message: String(message || ''), detail: opts.detail || errorMeta(opts.error) }
      setToasts((list) => [...list.slice(-2), item])
      if (k !== 'error' && !opts.persistent) {
        const ms = k === 'success' ? 3200 : 3800
        timers.current[id] = window.setTimeout(() => dismissToast(id), ms)
      }
      return id
    },
    [dismissToast],
  )

  useEffect(() => {
    const t = timers.current
    return () => {
      Object.keys(t).forEach((k) => window.clearTimeout(t[k]))
    }
  }, [])

  const refreshMe = useCallback(async () => {
    setMeLoading(true)
    setMeError(null)
    try {
      const data = await api.me()
      const normalized = normalizeMe(data || {})
      setMe(normalized)
      try {
        if (normalized.id && !window.localStorage.getItem('xiaosu.user')) setUserId(normalized.id)
      } catch (e) {
        /* ignore */
      }
      return normalized
    } catch (e) {
      setMeError(e)
      return null
    } finally {
      setMeLoading(false)
    }
  }, [])

  const loadDemoUsers = useCallback(async (isDemo) => {
    if (!isDemo) {
      setDemoUsers([])
      return
    }
    try {
      const data = await api.demoUsers()
      const arr = listOf(data && data.users ? data.users : data)
      setDemoUsers(
        arr.map((u) => ({
          id: u.id,
          name: u.name || u.id,
          role: u.role || '',
          role_label: u.role_label || ROLE_LABELS[u.role] || u.role || '',
          title: u.title || '',
        })),
      )
    } catch (e) {
      setDemoUsers([])
    }
  }, [])

  const loadNotifications = useCallback(async () => {
    setNotifLoading(true)
    setNotifError(null)
    try {
      const data = await api.notifications({ page_size: 20 })
      setNotifs(listOf(data))
      const list = listOf(data)
      if (data && typeof data.unread === 'number') setNotifUnread(data.unread)
      else setNotifUnread(list.filter((n) => !(n.read_at || n.is_read || n.read)).length)
    } catch (e) {
      setNotifError(e)
    } finally {
      setNotifLoading(false)
    }
  }, [])

  const checkApi = useCallback(async () => {
    setHealth({ loading: true, ok: true, data: null })
    try {
      const res = await api.health()
      setHealth({ loading: false, ok: !!(res && res.ok), data: res && res.data, error: res && res.error })
    } catch (e) {
      setHealth({ loading: false, ok: false, error: e })
    }
  }, [])

  useEffect(() => {
    let alive = true
    ;(async () => {
      const [m] = await Promise.all([refreshMe(), checkApi()])
      if (!alive) return
      if (m) {
        loadDemoUsers(m.demo_mode)
        loadNotifications()
      }
    })()
    return () => {
      alive = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // 打开任意弹层时关闭其他顶部弹出层
  useEffect(() => {
    if (!notifOpen && !userMenuOpen && !searchOpen) return undefined
    const onDoc = (e) => {
      if (utilsRef.current && !utilsRef.current.contains(e.target)) {
        setNotifOpen(false)
        setUserMenuOpen(false)
        setSearchOpen(false)
      }
    }
    document.addEventListener('mousedown', onDoc)
    return () => document.removeEventListener('mousedown', onDoc)
  }, [notifOpen, userMenuOpen, searchOpen])

  // 全局快捷键
  useEffect(() => {
    const onKey = (e) => {
      const t = e.target
      const typing = t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT' || t.isContentEditable)
      if ((e.ctrlKey || e.metaKey) && String(e.key).toLowerCase() === 'k') {
        e.preventDefault()
        setNotifOpen(false)
        setUserMenuOpen(false)
        setSearchOpen(true)
        window.setTimeout(focusSearchInput, 30)
        return
      }
      if (e.key === '?' && !typing && !e.ctrlKey && !e.metaKey && !e.altKey) {
        e.preventDefault()
        setHelpOpen(true)
        return
      }
      if (e.key === 'Escape') {
        if (notifOpen || userMenuOpen || searchOpen) {
          setNotifOpen(false)
          setUserMenuOpen(false)
          setSearchOpen(false)
        }
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [notifOpen, userMenuOpen, searchOpen, focusSearchInput])

  // 路径变化回到主内容顶部（仅路径变化，不打断筛选 query 的输入）
  const lastPath = useRef(route.path)
  useEffect(() => {
    if (lastPath.current !== route.path) {
      lastPath.current = route.path
      try {
        // 页面滚动发生在小塑根容器内（DSH 主面板不滚动文档），切页时回到该容器顶部。
        const scroller = shellRef.current
        if (scroller && typeof scroller.scrollTo === 'function') {
          scroller.scrollTo({ top: 0, behavior: 'auto' })
        } else {
          window.scrollTo({ top: 0, behavior: 'auto' })
        }
      } catch (e) {
        /* ignore */
      }
    }
  }, [route.path])

  // 用户切换后关闭顶部弹出层并重置滚动
  useEffect(() => {
    setNotifOpen(false)
    setUserMenuOpen(false)
    setSearchOpen(false)
  }, [me && me.id])

  const navigate = useCallback((path, opts) => navigateTo(path, opts), [])

  const can = useCallback(
    (perm) => {
      if (!me) return false
      return canDo(me, perm)
    },
    [me],
  )

  const switchUser = useCallback(
    async (u) => {
      if (!u || switching) return
      setSwitching(true)
      setUserMenuOpen(false)
      try {
        try {
          await api.demoSwitch(u.id)
        } catch (e) {
          // 后端未提供 /demo/switch 时仍允许在演示模式下切换本地身份头。
          if (!(e && (e.status === 404 || e.status === 405))) {
            pushToast('error', `切换身份请求失败：${errorText(e)}`, { error: e })
          }
        }
        setUserId(u.id)
        setPageNonce((n) => n + 1)
        setNotifs([])
        const next = await refreshMe()
        if (next) {
          loadNotifications()
          pushToast('success', `已切换为 ${next.name}（${next.role_label || ROLE_LABELS[next.role] || next.role}）`)
        } else {
          pushToast('warning', '已更新本地身份，但刷新当前用户信息失败，请重试。')
        }
      } catch (e) {
        pushToast('error', `切换身份失败：${errorText(e)}`)
      } finally {
        setSwitching(false)
      }
    },
    [switching, refreshMe, loadNotifications, pushToast],
  )

  const doSearch = () => {
    const q = searchText.trim()
    setSearchOpen(false)
    if (!q) {
      pushToast('info', '请输入搜索关键词')
      return
    }
    if (searchScope === 'customers') navigate(`/customers?search=${encodeURIComponent(q)}`)
    else navigate(`/requirements?q=${encodeURIComponent(q)}`)
  }

  const openAssistant = useCallback((seed) => {
    setAssistantSeed(seed || '')
    setAssistantOpen(true)
    setNotifOpen(false)
    setUserMenuOpen(false)
    setSearchOpen(false)
  }, [])

  const markRead = async (n) => {
    try {
      if (!(n.read_at || n.is_read || n.read)) {
        await api.readNotification(n.id)
        setNotifs((list) => list.map((x) => (x.id === n.id ? { ...x, is_read: true, read_at: new Date().toISOString() } : x)))
        setNotifUnread((c) => Math.max(0, Number(c || 0) - 1))
      }
    } catch (e) {
      /* 标记已读失败不阻塞跳转；下一次刷新会回到未读态 */
    }
    const target = n.link || n.url || n.href || n.action_url
    if (target) {
      setNotifOpen(false)
      const t = String(target)
      if (/^https?:\/\//i.test(t)) window.open(t, '_blank', 'noopener,noreferrer')
      else navigate(t.startsWith('#') ? t.slice(1) : t.startsWith('/') ? t : `/${t}`)
    }
  }

  const markAllRead = async () => {
    const unread = notifs.filter((n) => !(n.read_at || n.is_read || n.read))
    for (let i = 0; i < unread.length; i += 1) {
      try {
        // eslint-disable-next-line no-await-in-loop
        await api.readNotification(unread[i].id)
      } catch (e) {
        /* ignore single failure */
      }
    }
    setNotifs((list) => list.map((x) => ({ ...x, is_read: true, read_at: x.read_at || new Date().toISOString() })))
    setNotifUnread(0)
  }

  const unreadCount = useMemo(() => {
    const c = notifs.filter((n) => !(n.read_at || n.is_read || n.read)).length
    if (notifUnread) return notifUnread
    if (notifs.length) return c
    return Number(me && me.unread) || 0
  }, [notifs, me, notifUnread])

  const activeNav = useMemo(() => {
    const first = route.segs[0] || ''
    if (!first) return 'home'
    if (first === 'customers') return 'customers'
    if (first === 'requirements') return 'requirements'
    if (first === 'knowledge') return 'knowledge'
    if (first === 'master-data') return 'masterData'
    if (first === 'settings') return 'settings'
    return ''
  }, [route.segs])

  const ctx = useMemo(
    () => ({
      me,
      can,
      users: demoUsers,
      demo: !!(me && me.demo_mode),
      route,
      navigate,
      toast: pushToast,
      reloadMe: refreshMe,
      openAssistant,
      pageNonce,
      isAdmin: !!(me && (me.role === 'admin' || me.is_admin)),
    }),
    [me, can, demoUsers, route, navigate, pushToast, refreshMe, openAssistant, pageNonce],
  )

  const visibleNav = NAV_ITEMS.filter((n) => !n.adminOnly || (me && (me.role === 'admin' || me.is_admin)))

  let content = null
  let pageKey = `${pageNonce}:${route.path}`
  if (meLoading && !me) {
    content = (
      <div className="xs-card">
        <LoadingBlock label="正在加载工作台…" rows={4} />
      </div>
    )
  } else if (!me && meError) {
    content = (
      <div className="xs-stack">
        <ErrorState
          title="无法加载当前用户"
          error={meError}
          onRetry={() => {
            refreshMe()
            checkApi()
          }}
        />
        <div className="xs-card">
          <h2 className="xs-card__title">接下来可以怎么做</h2>
          <p className="xs-muted" style={{ marginTop: 6 }}>
            若演示数据库被重置，本地保存的身份可能已失效。可以尝试以默认演示管理员身份重新进入工作台，或联系管理员确认服务状态。
          </p>
          <div className="xs-row" style={{ marginTop: 12 }}>
            <Button
              icon="user"
              onClick={() => {
                setUserId(DEFAULT_USER)
                setPageNonce((n) => n + 1)
                refreshMe()
              }}
            >
              使用默认演示管理员（user-admin）
            </Button>
            <Button icon="refresh" onClick={checkApi}>
              重新检查服务健康
            </Button>
          </div>
        </div>
      </div>
    )
  } else if (me) {
    const segs = route.segs
    if (!segs.length) {
      content = <HomePage ctx={ctx} />
    } else if (segs[0] === 'customers') {
      if (segs[1] === 'new') content = <CustomersPage ctx={ctx} mode="new" />
      else if (segs[1]) content = <CustomersPage ctx={ctx} mode="detail" id={segs[1]} />
      else content = <CustomersPage ctx={ctx} mode="list" />
    } else if (segs[0] === 'requirements') {
      if (segs[1] && segs[2] === 'solutions' && segs[3]) {
        content = <SchemeDetailPage ctx={ctx} requirementId={segs[1]} schemeKey={segs[3]} />
      } else if (segs[1]) {
        content = <RequirementDetailPage ctx={ctx} id={segs[1]} />
      } else {
        content = <RequirementsPage ctx={ctx} />
      }
    } else if (segs[0] === 'knowledge') {
      content = <KnowledgePage ctx={ctx} />
    } else if (segs[0] === 'master-data') {
      content = <MasterDataPage ctx={ctx} />
    } else if (segs[0] === 'settings') {
      if (me.role !== 'admin' && !me.is_admin) {
        content = permPage('无权限访问系统配置', '系统配置仅对平台管理员开放。当前账号没有查看配置、密钥、用户与调度信息的权限；如需调整请联系管理员，或切换到有权限的演示用户。', ctx)
      } else {
        content = <SettingsPage ctx={ctx} />
      }
    } else {
      content = (
        <div className="xs-perm-banner" role="alert">
          <div className="xs-perm-banner__icon">
            <Icon name="search" size={24} />
          </div>
          <h1 className="xs-page-header__title">页面不存在</h1>
          <p className="xs-muted">没有找到该地址对应的页面。可能链接已失效，或您输入的路径有误。</p>
          <div className="xs-row" style={{ justifyContent: 'center' }}>
            <Button variant="primary" icon="home" onClick={() => navigate('/')}>
              返回首页
            </Button>
          </div>
        </div>
      )
    }
  }

  const demo = !!(me && me.demo_mode)
  const showApiBanner = !health.loading && !health.ok

  return (
    <AppErrorBoundary styleNode={<style>{tokenCss + '\n' + css}</style>}>
      <div className="xs-app" ref={shellRef}>
        <style>{tokenCss + '\n' + css}</style>
        <a
          className="xs-skip-link"
          href="#xs-main"
          onClick={(e) => {
            e.preventDefault()
            if (mainRef.current) mainRef.current.focus()
          }}
        >
          跳到主内容
        </a>
        {showApiBanner ? (
          <div className="xs-api-banner" role="alert">
            <Icon name="alert" size={15} />
            <span>小塑服务暂时不可用或健康检查失败，页面数据可能无法加载。已加载内容保持可见。</span>
            <button type="button" className="xs-btn xs-btn--secondary xs-btn--compact" onClick={checkApi}>
              <Icon name="refresh" size={14} /> 重新检查
            </button>
          </div>
        ) : null}
        <header className="xs-topbar">
          <div className="xs-topbar__inner">
            <a className="xs-brand" href="#/" aria-label="小塑 AI 工作台首页">
              <Icon size={28} />
              <span className="xs-brand__name">小塑 AI</span>
              <span className="xs-brand__tag">工作台</span>
            </a>
            <nav className="xs-nav" aria-label="主导航">
              {visibleNav.map((n) => (
                <a
                  key={n.id}
                  className="xs-nav__item"
                  href={`#${n.path}`}
                  aria-current={activeNav === n.id ? 'page' : undefined}
                  onClick={(e) => {
                    e.preventDefault()
                    navigate(n.path)
                  }}
                >
                  {n.label}
                </a>
              ))}
            </nav>
            <div className="xs-topbar__utils" ref={utilsRef}>
              {demo ? (
                <span className="xs-demo-pill" title="当前展示演示数据，不构成生产配方/报价/合规结论">
                  <Icon name="sparkle" size={13} />
                  演示数据 · 非生产配方
                </span>
              ) : null}
              <IconButton
                icon="search"
                label="全局搜索（Ctrl+K）"
                aria-haspopup="dialog"
                aria-expanded={searchOpen ? 'true' : 'false'}
                onClick={() => {
                  setUserMenuOpen(false)
                  setNotifOpen(false)
                  setSearchOpen((v) => !v)
                  window.setTimeout(focusSearchInput, 40)
                }}
              />
              <IconButton
                icon="bot"
                label="打开数据助手"
                onClick={() => openAssistant('')}
              />
              <span style={{ position: 'relative' }}>
                <IconButton
                  icon="bell"
                  label={unreadCount ? `通知，${unreadCount} 条未读` : '通知'}
                  aria-haspopup="dialog"
                  aria-expanded={notifOpen ? 'true' : 'false'}
                  onClick={() => {
                    setUserMenuOpen(false)
                    setSearchOpen(false)
                    if (!notifOpen) loadNotifications()
                    setNotifOpen((v) => !v)
                  }}
                />
                {unreadCount > 0 ? <span className="xs-icon-btn__dot" aria-hidden="true">{unreadCount > 99 ? '99+' : unreadCount}</span> : null}
              </span>
              <IconButton icon="help" label="帮助与快捷键" onClick={() => setHelpOpen(true)} />
              <button
                type="button"
                className="xs-user-btn"
                aria-haspopup="menu"
                aria-expanded={userMenuOpen ? 'true' : 'false'}
                aria-label={`当前用户 ${me ? me.name : ''}，打开用户菜单`}
                onClick={() => {
                  setNotifOpen(false)
                  setSearchOpen(false)
                  setUserMenuOpen((v) => !v)
                }}
              >
                <Avatar name={me ? me.name : '?'} size={30} />
                <span className="xs-user-btn__name">{me ? me.name : '…'}</span>
                <Icon name="chevronDown" size={14} />
              </button>
              {searchOpen ? (
                <div className="xs-popover" role="dialog" aria-label="全局搜索" style={{ width: 320 }}>
                  <div className="xs-popover__head">
                    <span className="xs-popover__title">全局搜索</span>
                    <IconButton icon="close" label="关闭搜索" size={15} onClick={() => setSearchOpen(false)} />
                  </div>
                  <div style={{ padding: '0 8px 8px' }}>
                    <label className="xs-sr-only" htmlFor="xs-global-search">
                      搜索关键词
                    </label>
                    <div className="xs-row xs-row--nowrap">
                      <Select
                        aria-label="搜索范围"
                        value={searchScope}
                        onChange={(e) => setSearchScope(e.target.value)}
                        style={{ width: 112, flex: '0 0 auto' }}
                      >
                        <option value="requirements">需求</option>
                        <option value="customers">客户</option>
                      </Select>
                      <Input
                        id="xs-global-search"
                        placeholder={searchScope === 'customers' ? '客户名称 / 联系人 / 电话' : '需求标题 / 描述关键词'}
                        value={searchText}
                        onChange={(e) => setSearchText(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter') {
                            e.preventDefault()
                            doSearch()
                          }
                        }}
                      />
                      <Button variant="primary" icon="search" onClick={doSearch}>
                        搜索
                      </Button>
                    </div>
                    <p className="xs-small xs-muted" style={{ marginTop: 8 }}>
                      回车跳转到对应列表并带上关键词筛选；搜索只返回当前账号权限范围内的记录。
                    </p>
                  </div>
                </div>
              ) : null}
              {notifOpen ? (
                <NotificationPanel
                  items={notifs}
                  loading={notifLoading}
                  error={notifError}
                  onRead={markRead}
                  onRefresh={loadNotifications}
                  onClose={() => setNotifOpen(false)}
                />
              ) : null}
              {userMenuOpen ? (
                <div className="xs-popover" role="menu" aria-label="用户菜单" style={{ width: 300 }}>
                  <div className="xs-popover__head">
                    <div>
                      <div className="xs-popover__title">{me ? me.name : ''}</div>
                      <div className="xs-small xs-muted">
                        {me ? `${me.role_label || ROLE_LABELS[me.role] || me.role}${me.email ? ` · ${me.email}` : ''}` : ''}
                      </div>
                      {me && (me.tenant_name || me.tenant) ? <div className="xs-small xs-tertiary">租户：{me.tenant_name || me.tenant}</div> : null}
                    </div>
                    <IconButton icon="close" label="关闭用户菜单" size={15} onClick={() => setUserMenuOpen(false)} />
                  </div>
                  {demo ? (
                    <div>
                      <div className="xs-small xs-muted" style={{ padding: '4px 12px 6px' }}>
                        演示模式 · 切换身份仅用于验收
                      </div>
                      <div className="xs-popover__list" role="group" aria-label="演示用户">
                        {demoUsers.map((u) => {
                          const current = me && u.id === me.id
                          return (
                            <button
                              key={u.id}
                              type="button"
                              role="menuitemradio"
                              aria-checked={current ? 'true' : 'false'}
                              className="xs-popover__item"
                              disabled={switching}
                              onClick={() => switchUser(u)}
                            >
                              <Avatar name={u.name} size={28} />
                              <span className="xs-grow">
                                <span className="xs-strong">{u.name}</span>
                                {current ? <span className="xs-tag xs-tag--accent" style={{ marginLeft: 6 }}>当前</span> : null}
                                <span className="xs-popover__meta">
                                  {u.role_label || ROLE_LABELS[u.role] || u.role}
                                  {u.title ? ` · ${u.title}` : ''}
                                </span>
                              </span>
                              {current ? <Icon name="check" size={16} /> : null}
                            </button>
                          )
                        })}
                        {!demoUsers.length ? <div className="xs-small xs-muted" style={{ padding: 12 }}>暂无可切换的演示用户</div> : null}
                      </div>
                    </div>
                  ) : (
                    <div className="xs-small xs-muted" style={{ padding: '4px 12px 8px' }}>
                      身份由企业登录 / 受信网关提供，当前环境不支持切换用户。
                    </div>
                  )}
                  <div className="xs-popover__foot">
                    <button
                      type="button"
                      className="xs-popover__item"
                      role="menuitem"
                      onClick={() => {
                        setUserMenuOpen(false)
                        setHelpOpen(true)
                      }}
                    >
                      <Icon name="help" size={16} /> 帮助与快捷键
                    </button>
                    <button
                      type="button"
                      className="xs-popover__item"
                      role="menuitem"
                      onClick={() => {
                        setUserMenuOpen(false)
                        refreshMe()
                        loadNotifications()
                        setPageNonce((n) => n + 1)
                        pushToast('info', '已刷新当前用户与页面数据')
                      }}
                    >
                      <Icon name="refresh" size={16} /> 刷新当前用户与数据
                    </button>
                  </div>
                </div>
              ) : null}
            </div>
          </div>
        </header>
        <main id="xs-main" className="xs-main" ref={mainRef} tabIndex={-1}>
          <Fragment key={pageKey}>{content}</Fragment>
        </main>
        <footer className="xs-footer">
          <div className="xs-footer__inner">
            <span>
              {demo
                ? '演示数据，不构成生产配方/报价/合规结论；仅供产品演示与工程评审。'
                : '方案与报告仅供工程评审，不替代试模、量产与合规验证。'}
            </span>
            <span>
              小塑 AI 工作台 · {fmtDateTime(new Date())}
              {me && me.tenant_name ? ` · ${me.tenant_name}` : ''}
            </span>
          </div>
        </footer>
        <Drawer
          open={assistantOpen}
          title="数据助手"
          subtitle="只读查询 · 按当前账号权限与租户范围返回口径、表格与链接"
          size="md"
          icon="bot"
          onClose={() => setAssistantOpen(false)}
        >
          <AssistantPanel ctx={ctx} seed={assistantSeed} autoFocus heading="问一个数据问题" onClose={() => setAssistantOpen(false)} />
        </Drawer>
        <HelpModal open={helpOpen} onClose={() => setHelpOpen(false)} me={me} />
        <Toaster toasts={toasts} onDismiss={dismissToast} />
      </div>
    </AppErrorBoundary>
  )
}
