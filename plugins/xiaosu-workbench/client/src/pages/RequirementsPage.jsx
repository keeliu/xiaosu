// 需求及方案：列表（URL 可恢复筛选/排序/分页）、新增需求对话框（含首页 ?new=1 直达）、需求详情工作台。
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { h, Fragment } from '../jsx.js'
import { api, apiUrl, errorMeta, errorText } from '../api.js'
import { Icon } from '../icons.jsx'
import { NewRequirementModal } from '../NewRequirementModal.jsx'
import { ProfilePanel, parseProfile } from '../ProfileView.jsx'
import {
  Badge,
  Button,
  Card,
  ConfirmDialog,
  EmptyState,
  ErrorState,
  Field,
  Input,
  LoadingBlock,
  Notice,
  PageHeader,
  Pagination,
  Progress,
  Select,
  Skeleton,
  StatusBadge,
  TableWrap,
  Th,
  sortMeta,
} from '../ui.jsx'
import {
  REQ_STATUS,
  ROLE_LABELS,
  SCHEME_STATUS,
  fmtDateTime,
  fmtRelative,
  listOf,
  navigateTo,
  statusInfo,
  totalOf,
  useQueryParams,
  useResource,
} from '../util.js'

const ACTIVE_STATUSES = ['received', 'clarifying', 'baseline_confirmed', 'matching', 'optimizing', 'researching', 'recommending', 'verifying', 'awaiting_confirm', 'feedback_triage', 'needs_evidence', 'failed']

const STATUS_OPTIONS = [
  ['', '全部状态'],
  ['active', '进行中（不含已交付/归档/取消）'],
  ['received', '草稿'],
  ['clarifying', '对话澄清'],
  ['baseline_confirmed', 'G0 已确认'],
  ['matching', '产品匹配'],
  ['optimizing', 'R2 同基体优化'],
  ['researching', 'R3 库外探索'],
  ['recommending', 'R1 现有产品推荐'],
  ['verifying', '证据校核'],
  ['awaiting_confirm', '待评审'],
  ['feedback_triage', '反馈分诊'],
  ['delivered', '已封存/交付'],
  ['needs_evidence', '证据不足'],
  ['failed', '失败'],
  ['cancelled', '已取消'],
  ['archived', '已归档'],
]

const ROUTE_OPTIONS = [
  ['', '全部路线'],
  ['R1', 'R1 现有产品推荐'],
  ['R2', 'R2 同基体优化'],
  ['R3', 'R3 库外探索'],
]

function normProgress(v) {
  const n = Number(v)
  if (v === null || v === undefined || v === '' || isNaN(n)) return 0
  return n <= 1 && n > 0 ? Math.round(n * 100) : Math.max(0, Math.min(100, Math.round(n)))
}

function messageText(m) {
  if (!m) return ''
  const c = m.content !== undefined ? m.content : m.text !== undefined ? m.text : m.message
  if (typeof c === 'string') return c
  if (c && typeof c === 'object') return c.text || c.message || c.summary || c.content || JSON.stringify(c)
  return m.summary || ''
}

function currentSchemeId(r) {
  if (!r) return ''
  return r.latest_scheme_id || r.current_scheme_id || r.scheme_id || (r.latest_scheme && r.latest_scheme.id) || ''
}

// ---------------- 列表 ----------------

export function RequirementsPage({ ctx }) {
  const defaults = useMemo(
    () => ({ customer: '', q: '', from: '', to: '', date_field: 'updated', status: '', route: '', owner: '', page: 1, page_size: 20, sort: '-updated_at' }),
    [],
  )
  const [q, setQuery] = useQueryParams(defaults, ctx.route, '/requirements')
  const [draft, setDraft] = useState(() => ({ q: q.q || '', customer: q.customer || '', from: q.from || '', to: q.to || '', date_field: q.date_field || 'updated', status: q.status || '', route: q.route || '', owner: q.owner || '' }))
  const [advanced, setAdvanced] = useState(!!(q.status || q.route || q.owner))
  const [modal, setModal] = useState(null)
  const isAdmin = ctx.isAdmin
  const canWrite = ctx.can('requirements.write')

  useEffect(() => {
    setDraft({ q: q.q || '', customer: q.customer || '', from: q.from || '', to: q.to || '', date_field: q.date_field || 'updated', status: q.status || '', route: q.route || '', owner: q.owner || '' })
  }, [q.q, q.customer, q.from, q.to, q.date_field, q.status, q.route, q.owner])

  // 首页/客户页快捷入口：?new=1 自动打开新增需求对话框并聚焦输入
  const wantNew = ctx.route.query.new === '1'
  useEffect(() => {
    if (wantNew) {
      setModal({ customerId: ctx.route.query.customer || '', key: `new-${Date.now()}` })
      setQuery({ new: '' }, { resetPage: false })
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [wantNew, ctx.route.query.customer])

  const customersRes = useResource(() => api.customers({ page_size: 100, status: 'active' }), [ctx.pageNonce])
  const customerOptions = useMemo(() => listOf(customersRes.data), [customersRes.data])

  const load = useCallback(async () => {
    const params = {
      q: q.q || undefined,
      customer_id: q.customer || undefined,
      date_from: q.from || undefined,
      date_to: q.to || undefined,
      date_field: q.date_field === 'created' ? 'created_at' : 'updated_at',
      route: q.route || undefined,
      owner_id: q.owner || undefined,
      sort: q.sort || '-updated_at',
      page: q.page,
      page_size: q.page_size,
    }
    if (q.status === 'active') {
      // “进行中”分组：拉取可见范围后按状态集合过滤并本地分页（不依赖后端分组参数）。
      const data = await api.requirements({ ...params, status: undefined, page: 1, page_size: 100 })
      const all = listOf(data).filter((r) => ACTIVE_STATUSES.includes(r.status))
      const pageSize = Number(q.page_size) || 20
      const page = Math.max(1, Number(q.page) || 1)
      return { items: all.slice((page - 1) * pageSize, page * pageSize), total: all.length, page, page_size: pageSize, _clientFiltered: true }
    }
    return api.requirements({ ...params, status: q.status || undefined })
  }, [q.q, q.customer, q.from, q.to, q.date_field, q.status, q.route, q.owner, q.sort, q.page, q.page_size])

  const res = useResource(load, [q.q, q.customer, q.from, q.to, q.date_field, q.status, q.route, q.owner, q.sort, q.page, q.page_size, ctx.pageNonce])
  const items = listOf(res.data)
  const total = totalOf(res.data, items)
  const loading = res.loading && !res.data
  const hasFilters = !!(q.q || q.customer || q.from || q.to || q.status || q.route || q.owner)

  const apply = () => {
    const next = { ...draft }
    if (next.from && next.to && next.from > next.to) {
      ctx.toast('warning', '开始日期不能晚于结束日期')
      return
    }
    setQuery({ ...next, page: 1 })
  }
  const reset = () => {
    const empty = { q: '', customer: '', from: '', to: '', date_field: 'updated', status: '', route: '', owner: '' }
    setDraft(empty)
    setQuery({ ...empty, page: 1 })
  }
  const ownerOptions = useMemo(() => {
    const map = new Map()
    if (ctx.users && ctx.users.length) ctx.users.forEach((u) => map.set(u.id, u.name))
    if (ctx.me) map.set(ctx.me.id, `${ctx.me.name}（本人）`)
    return Array.from(map.entries()).map(([id, name]) => ({ id, name }))
  }, [ctx.users, ctx.me])

  const openNew = () => setModal({ customerId: ctx.route.query.customer || '', key: `new-${Date.now()}` })
  const closeModal = () => {
    setModal(null)
    res.reload()
  }
  const sortBtn = (field, label) => {
    const sm = sortMeta(q.sort, field)
    const toggle = () => {
      const dir = sm.dir === 'asc' ? 'desc' : 'asc'
      setQuery({ sort: `${field}_${dir}`, page: 1 })
    }
    return (
      <Th sort={sm} onSort={toggle}>
        {label}
      </Th>
    )
  }

  return (
    <Fragment>
      <PageHeader
        eyebrow="需求及方案管理"
        title="需求及方案"
        description="从需求澄清、G0 基线到方案生成与评审：所有筛选、排序与分页都写入地址栏，刷新/返回可恢复。"
        actions={
          canWrite ? (
            <Button variant="primary" icon="plus" onClick={openNew}>
              新增需求
            </Button>
          ) : (
            <Badge tone="neutral" icon="lock">
              当前角色只读
            </Badge>
          )
        }
      />

      <div className="xs-filterbar" role="search" aria-label="筛选需求">
        <div className="xs-filterbar__item xs-filterbar__item--grow">
          <label htmlFor="xs-req-q">关键词</label>
          <Input
            id="xs-req-q"
            type="search"
            placeholder="标题 / 描述 / 需求编号"
            value={draft.q}
            onChange={(e) => setDraft((d) => ({ ...d, q: e.target.value }))}
            onKeyDown={(e) => {
              if (e.key === 'Enter') {
                e.preventDefault()
                apply()
              }
            }}
          />
        </div>
        <div className="xs-filterbar__item">
          <label htmlFor="xs-req-customer">客户</label>
          <Select id="xs-req-customer" value={draft.customer} onChange={(e) => setDraft((d) => ({ ...d, customer: e.target.value }))}>
            <option value="">全部客户</option>
            {customerOptions.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
            {draft.customer && !customerOptions.some((c) => c.id === draft.customer) ? <option value={draft.customer}>当前客户（{draft.customer}）</option> : null}
          </Select>
        </div>
        <div className="xs-filterbar__item">
          <label htmlFor="xs-req-from">开始日期</label>
          <Input id="xs-req-from" type="date" value={draft.from} max={draft.to || undefined} onChange={(e) => setDraft((d) => ({ ...d, from: e.target.value }))} />
        </div>
        <div className="xs-filterbar__item">
          <label htmlFor="xs-req-to">结束日期</label>
          <Input id="xs-req-to" type="date" value={draft.to} min={draft.from || undefined} onChange={(e) => setDraft((d) => ({ ...d, to: e.target.value }))} />
        </div>
        <div className="xs-filterbar__item">
          <label htmlFor="xs-req-datefield">日期字段</label>
          <Select id="xs-req-datefield" value={draft.date_field} onChange={(e) => setDraft((d) => ({ ...d, date_field: e.target.value }))}>
            <option value="updated">最近更新</option>
            <option value="created">创建时间</option>
          </Select>
        </div>
        <div className="xs-filterbar__actions">
          <Button variant="primary" icon="search" onClick={apply}>
            应用筛选
          </Button>
          <Button icon="refresh" onClick={reset} disabled={!hasFilters && !draft.q && !draft.from && !draft.to && !draft.customer}>
            清除筛选
          </Button>
          <Button variant="ghost" icon={advanced ? 'chevronUp' : 'chevronDown'} aria-expanded={advanced ? 'true' : 'false'} onClick={() => setAdvanced((v) => !v)}>
            {advanced ? '收起高级筛选' : '高级筛选'}
          </Button>
        </div>
      </div>

      {advanced ? (
        <div className="xs-filterbar" role="group" aria-label="高级筛选">
          <div className="xs-filterbar__item">
            <label htmlFor="xs-req-status">状态</label>
            <Select id="xs-req-status" value={draft.status} onChange={(e) => setDraft((d) => ({ ...d, status: e.target.value }))}>
              {STATUS_OPTIONS.map(([v, l]) => (
                <option key={v} value={v}>
                  {l}
                </option>
              ))}
            </Select>
          </div>
          <div className="xs-filterbar__item">
            <label htmlFor="xs-req-route">路线</label>
            <Select id="xs-req-route" value={draft.route} onChange={(e) => setDraft((d) => ({ ...d, route: e.target.value }))}>
              {ROUTE_OPTIONS.map(([v, l]) => (
                <option key={v} value={v}>
                  {l}
                </option>
              ))}
            </Select>
          </div>
          <div className="xs-filterbar__item">
            <label htmlFor="xs-req-owner">负责人</label>
            <Select id="xs-req-owner" value={draft.owner} onChange={(e) => setDraft((d) => ({ ...d, owner: e.target.value }))}>
              <option value="">全部负责人</option>
              {ownerOptions.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.name}
                </option>
              ))}
              {draft.owner && !ownerOptions.some((u) => u.id === draft.owner) ? <option value={draft.owner}>{draft.owner}</option> : null}
            </Select>
          </div>
          <div className="xs-filterbar__item">
            <label htmlFor="xs-req-sort">排序</label>
            <Select id="xs-req-sort" value={q.sort} onChange={(e) => setQuery({ sort: e.target.value, page: 1 })}>
              <option value="-updated_at">最近更新（新→旧）</option>
              <option value="updated_at">最近更新（旧→新）</option>
              <option value="-created_at">最新创建</option>
              <option value="created_at">最早创建</option>
            </Select>
          </div>
          <div className="xs-filterbar__actions">
            <span className="xs-small xs-muted">高级条件点击“应用筛选”生效</span>
          </div>
        </div>
      ) : null}

      {q.status === 'active' ? (
        <div style={{ marginBottom: 12 }}>
          <Notice tone="info">当前为“进行中需求”分组（不含已交付/已归档/已取消/已合并）；与首页 KPI 口径一致。</Notice>
        </div>
      ) : null}

      {res.error && !res.data ? (
        <ErrorState error={res.error} title="需求列表加载失败" onRetry={res.reload} />
      ) : loading ? (
        <Card>
          <LoadingBlock label="正在加载需求列表" rows={5} />
        </Card>
      ) : !items.length ? (
        hasFilters ? (
          <Card>
            <EmptyState
              icon="search"
              title="没有符合条件的需求"
              description="当前筛选组合没有匹配需求。已保留您的输入，可调整条件或清除筛选查看全部。"
              action={
                <Fragment>
                  <Button variant="primary" icon="refresh" onClick={reset}>
                    清除筛选
                  </Button>
                  {canWrite ? <Button icon="plus" onClick={openNew}>新增需求</Button> : null}
                </Fragment>
              }
            />
          </Card>
        ) : (
          <Card>
            <EmptyState
              icon="file"
              title="还没有需求"
              description="新增需求后，助手会把自然语言与图片/文件整理成结构化画像，并在关键硬约束确认后生成方案。"
              action={canWrite ? <Button variant="primary" icon="plus" onClick={openNew}>新增需求</Button> : null}
            />
          </Card>
        )
      ) : (
        <div>
          <div className="xs-row xs-row--between" style={{ marginBottom: 8 }}>
            <span className="xs-filter-count">
              共 {total} 条需求{res.data && res.data._clientFiltered ? '（本地分组过滤）' : ''} · 第 {q.page} / {Math.max(1, Math.ceil(total / Number(q.page_size || 20)))} 页
            </span>
            {res.loading ? (
              <span className="xs-row xs-row--tight xs-small xs-muted" role="status">
                <Skeleton width={56} height={10} /> 更新中…
              </span>
            ) : null}
          </div>
          <TableWrap label="需求列表">
<thead>
                <tr>
                  <Th>客户</Th>
                  {sortBtn('title', '需求标题 / 摘要')}
                  <Th>阶段 / 进度</Th>
                  {sortBtn('updated_at', '当前版本')}
                  <Th>路线</Th>
                  <Th>负责人</Th>
                  {sortBtn('updated_at', '最近更新')}
                  <Th>操作</Th>
                </tr>
              </thead>
              <tbody>
                {items.map((r) => {
                  const st = statusInfo(REQ_STATUS, r.status, r.status_label)
                  const sid = currentSchemeId(r)
                  const prog = normProgress(r.progress)
                  const tone = r.status === 'failed' ? 'danger' : r.status === 'needs_evidence' ? 'warning' : r.status === 'delivered' ? 'success' : 'info'
                  return (
                    <tr key={r.id}>
                      <td>
                        <div>{r.customer_name || '—'}</div>
                        <div className="xs-small xs-muted">{r.customer_code || r.customer_id || ''}</div>
                      </td>
                      <td style={{ minWidth: 220 }}>
                        <div className="xs-table__cell--strong">
                          <a href={`#/requirements/${r.id}`}>{r.title || r.code || '未命名需求'}</a>
                        </div>
                        <div className="xs-small xs-muted">
                          {r.code ? <span className="xs-mono">{r.code} · </span> : null}
                          <span className="xs-clamp-2">{r.description || r.summary || '—'}</span>
                        </div>
                      </td>
                      <td style={{ minWidth: 150 }}>
                        <StatusBadge map={REQ_STATUS} status={r.status} fallback={r.status_label || st.label} />
                        <div style={{ marginTop: 6, maxWidth: 150 }}>
                          <Progress value={prog} tone={tone} showValue={false} height={4} />
                        </div>
                        <div className="xs-small xs-muted" style={{ marginTop: 2 }}>{prog}%</div>
                      </td>
                      <td>
                        <span className="xs-tag">{r.current_version ? (typeof r.current_version === 'number' ? `V${r.current_version}` : r.current_version) : r.current_baseline_version || '—'}</span>
                      </td>
                      <td>{r.route_code || r.route ? <Badge tone="info">{r.route_code || r.route}</Badge> : <span className="xs-muted">—</span>}</td>
                      <td>{r.owner_name || (r.owner_id ? ownerOptions.find((u) => u.id === r.owner_id)?.name || r.owner_id : '—')}</td>
                      <td>
                        <div>{fmtRelative(r.updated_at || r.updated)}</div>
                        <div className="xs-small xs-muted">{fmtDateTime(r.updated_at || r.updated)}</div>
                      </td>
                      <td>
                        <div className="xs-inline-actions">
                          <a className="xs-btn xs-btn--secondary xs-btn--compact" href={`#/requirements/${r.id}`}>
                            查看
                          </a>
                          {canWrite && ['received', 'clarifying', 'needs_evidence', 'baseline_confirmed', 'failed'].includes(r.status) ? (
                            <Button size="sm" variant="ghost" icon="message" onClick={() => setModal({ requirementId: r.id, key: `resume-${r.id}-${Date.now()}` })}>
                              继续澄清
                            </Button>
                          ) : null}
                          {sid ? (
                            <a className="xs-btn xs-btn--ghost xs-btn--compact" href={`#/requirements/${r.id}/solutions/${sid}`}>
                              打开报告
                            </a>
                          ) : null}
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
</TableWrap>
          <Pagination
            page={Number(q.page) || 1}
            pageSize={Number(q.page_size) || 20}
            total={total}
            onChange={(p) => setQuery({ page: p }, { resetPage: false })}
            onPageSize={(s) => setQuery({ page_size: s, page: 1 })}
            label="需求列表分页"
          />
        </div>
      )}

      {ctx.demo && !items.length && !res.error ? null : null}

      <NewRequirementModal
        key={modal ? modal.key : 'closed'}
        ctx={ctx}
        open={!!modal}
        initialCustomerId={modal ? modal.customerId || '' : ''}
        initialRequirementId={modal ? modal.requirementId || '' : ''}
        onClose={closeModal}
        onSaved={() => {
          // 生成/保存后刷新列表；对话框保持打开（是否关闭由用户决定）
          res.reload()
        }}
      />
    </Fragment>
  )
}

// ---------------- 版本时间线 ----------------

function normalizeVersions(data, detail) {
  const out = []
  const push = (arr, defaultKind) => {
    ;(Array.isArray(arr) ? arr : []).forEach((v) => {
      if (!v) return
      const kind = v.kind || v.type || defaultKind
      const schemeId = kind === 'scheme' ? v.scheme_id || v.id || v.scheme?.id || '' : ''
      const versionNo = v.version_no !== undefined ? v.version_no : v.version
      const isBaseline = kind === 'baseline' || kind === 'g0'
      out.push({
        kind: isBaseline ? 'baseline' : 'scheme',
        key: `${kind}-${v.id || v.scheme_id || versionNo}-${v.created_at || v.generated_at || ''}`,
        id: v.id || v.scheme_id || v.baseline_id || '',
        schemeId,
        version_no: versionNo,
        label: v.label || v.version_label || v.code || '',
        status: v.status || v.decision || '',
        status_label: v.status_label || v.decision_label || '',
        route_code: v.route_code || v.route || '',
        created_at: v.created_at || v.confirmed_at || v.generated_at || v.at || v.timestamp || '',
        parent: v.parent_version_no || v.parent_scheme_id || v.parent_id || v.supersedes_id || '',
        summary: v.summary || v.diff_summary || v.change_summary || '',
        confirmed: v.confirmed !== undefined ? v.confirmed : isBaseline,
      })
    })
  }
  if (data) {
    if (Array.isArray(data)) push(data, undefined)
    else {
      push(data.baselines || data.baseline_versions || (Array.isArray(data.items) ? data.items.filter((x) => (x.kind || '').includes('baseline')) : []), 'baseline')
      push(data.schemes || data.scheme_versions || (Array.isArray(data.items) ? data.items.filter((x) => !(x.kind || '').includes('baseline')) : []), 'scheme')
    }
  }
  if (!out.length && detail) {
    push(detail.baselines || detail.baseline_versions || (detail.current_baseline ? [detail.current_baseline] : []), 'baseline')
    push(detail.schemes || detail.scheme_versions || [], 'scheme')
  }
  out.sort((a, b) => String(b.created_at || '').localeCompare(String(a.created_at || '')))
  return out
}

function attachmentList(detail) {
  if (!detail) return []
  const atts = detail.attachments || detail.files || []
  return Array.isArray(atts) ? atts : []
}

function memoryId(m) {
  return m.id || m.memory_id
}

function memoryText(m) {
  return m.content || m.text || m.summary || m.statement || m.value || m.title || '（未命名记忆）'
}

// ---------------- 详情 ----------------

export function RequirementDetailPage({ ctx, id }) {
  const res = useResource(() => api.requirement(id), [id, ctx.pageNonce])
  const versionsRes = useResource(() => api.requirementVersions(id).catch(() => null), [id, ctx.pageNonce, res.data && res.data.updated_at])
  const [modal, setModal] = useState(null)
  const [memBusy, setMemBusy] = useState('')
  const [memError, setMemError] = useState(null)
  const [memDelete, setMemDelete] = useState(null)
  const canWrite = ctx.can('requirements.write')
  const canConfirmMemory = ctx.can('memory.confirm') || ctx.can('memory.write')
  const canDeleteMemory = ctx.can('memory.write')

  const data = res.data
  const profile = useMemo(() => parseProfile(data || {}), [data])
  const memories = useMemo(() => {
    // 需求详情已随附本次需求关联的记忆候选；不要用全局 /memories（无 requirement_id 过滤）冒充本次候选。
    const arr = (data && (data.memories || data.memory_candidates)) || []
    return Array.isArray(arr) ? arr : []
  }, [data])
  const versions = useMemo(() => normalizeVersions(versionsRes.data, data), [versionsRes.data, data])

  if (res.loading && !data) {
    return (
      <div className="xs-stack">
        <Skeleton width={200} height={14} />
        <Skeleton width="55%" height={32} />
        <Card>
          <LoadingBlock label="正在加载需求详情" rows={6} />
        </Card>
      </div>
    )
  }
  if (res.error && !data) {
    return (
      <div className="xs-stack">
        <PageHeader eyebrow="需求及方案管理" title="需求详情" back={{ label: '返回需求列表', onClick: () => navigateTo('/requirements') }} />
        <ErrorState error={res.error} title="需求详情加载失败" onRetry={res.reload} />
      </div>
    )
  }
  if (!data) return null

  const st = statusInfo(REQ_STATUS, data.status, data.status_label)
  const prog = normProgress(data.progress)
  const sid = currentSchemeId(data)
  const baseline = data.current_baseline || data.baseline || (Array.isArray(data.baselines) && data.baselines.length ? data.baselines[data.baselines.length - 1] : null)
  const g0Done = !!(baseline && (baseline.id || baseline.version_no || baseline.confirmed || baseline.status === 'confirmed')) || !!data.g0_confirmed || data.status === 'baseline_confirmed' || ['matching', 'optimizing', 'researching', 'recommending', 'verifying', 'awaiting_confirm', 'delivered', 'feedback_triage'].includes(data.status)
  const schemeList = Array.isArray(data.schemes) ? data.schemes : []
  const latestScheme = data.current_scheme || data.latest_scheme || (sid ? schemeList.find((s) => s.id === sid) || schemeList[schemeList.length - 1] : schemeList[schemeList.length - 1])
  const atts = attachmentList(data)
  const messages = data.messages || []
  const customerHref = data.customer_id || (data.customer && data.customer.id) ? `#/customers/${data.customer_id || data.customer.id}` : ''
  const customerName = data.customer_name || (data.customer && data.customer.name) || ''
  const aa = data.allowed_actions || {}
  const canDialogue = aa.can_dialogue !== undefined ? aa.can_dialogue : canWrite
  const canGenerate = aa.can_generate_scheme !== undefined ? aa.can_generate_scheme : canWrite
  const canConfirmG0 = aa.can_confirm_g0 !== undefined ? aa.can_confirm_g0 : canWrite

  const openModal = (opts) => setModal({ requirementId: id, key: `resume-${Date.now()}`, ...(opts || {}) })
  const closeModal = () => {
    setModal(null)
    res.reload()
  }

  const reopen = (error, kind) => setMemError(errorText(error))

  const actMemory = async (m, action) => {
    const mid = memoryId(m)
    if (!mid) return
    setMemBusy(`${action}-${mid}`)
    setMemError(null)
    try {
      if (action === 'confirm') await api.confirmMemory(mid, { confirmed: true })
      else if (action === 'delete') {
        await api.deleteMemory(mid)
      }
      ctx.toast('success', action === 'confirm' ? '记忆候选已确认' : '记忆候选已删除')
      res.reload()
    } catch (e) {
      reopen(e)
      ctx.toast('error', `记忆操作失败：${errorText(e)}`, { error: e })
    } finally {
      setMemBusy('')
    }
  }

  return (
    <Fragment>
      <PageHeader
        eyebrow={`需求及方案管理 / 需求 ${data.code || id}`}
        title={data.title || '未命名需求'}
        description={
          <span className="xs-row xs-row--tight">
            <StatusBadge map={REQ_STATUS} status={data.status} fallback={data.status_label || st.label} />
            {customerName ? (
              customerHref ? (
                <a href={customerHref}>{customerName}</a>
              ) : (
                <span>{customerName}</span>
              )
            ) : null}
            {data.route_code ? <Badge tone="info">{data.route_code}</Badge> : null}
            <span>最近更新 {fmtRelative(data.updated_at)}</span>
            {g0Done ? <Badge tone="success" icon="check">G0 已确认</Badge> : <Badge tone="warning">G0 未确认</Badge>}
          </span>
        }
        back={{ label: '返回需求列表', onClick: () => navigateTo('/requirements') }}
        actions={
          <Fragment>
            {sid ? (
              <a className="xs-btn xs-btn--primary" href={`#/requirements/${id}/solutions/${sid}`}>
                <Icon name="file" size={16} />
                <span className="xs-btn__label">查看最新方案</span>
              </a>
            ) : ctx.can('schemes.generate') && (canGenerate || canConfirmG0) ? (
              <Button variant="primary" icon="sparkle" onClick={() => openModal()}>
                {g0Done ? '生成方案' : '继续澄清并生成方案'}
              </Button>
            ) : null}
            {canDialogue ? (
              <Button icon="message" onClick={() => openModal()}>
                继续澄清
              </Button>
            ) : null}
            <Button icon="refresh" onClick={res.reload}>
              刷新
            </Button>
          </Fragment>
        }
      />

      {data.status === 'failed' ? (
        <div style={{ marginBottom: 16 }}>
          <Notice tone="danger" title="该需求上次处理失败">
            {data.error_message || data.last_error || '处理失败，未生成完整结果。已保存的需求画像与附件保留，可重试继续澄清/生成。'}
            {(canGenerate || canDialogue) ? (
              <div style={{ marginTop: 8 }}>
                <Button size="sm" icon="refresh" onClick={() => openModal()}>
                  重试
                </Button>
              </div>
            ) : null}
          </Notice>
        </div>
      ) : null}
      {String(data.status || '').includes('needs_evidence') ? (
        <div style={{ marginBottom: 16 }}>
          <Notice tone="warning" title="证据不足">
            当前知识库/产品库证据不足以支持硬约束；可补充知识文档、继续澄清约束，或经授权进行 R3 库外探索。系统不会编造引用或降低硬门槛。
          </Notice>
        </div>
      ) : null}
      {data.analysis_error || data.parse_error ? (
        <div style={{ marginBottom: 16 }}>
          <Notice tone="warning" title="结构化解析有缺项">
            {data.analysis_error || data.parse_error}。已保留原始文本与可用字段。
          </Notice>
        </div>
      ) : null}

      <div className="xs-stat-row">
        <div className="xs-stat">
          <div className="xs-stat__label">当前阶段</div>
          <div className="xs-stat__value" style={{ fontSize: 18, lineHeight: '28px' }}>
            {st.label}
          </div>
          <div style={{ marginTop: 6 }}>
            <Progress value={prog} tone={data.status === 'failed' ? 'danger' : data.status === 'delivered' ? 'success' : 'info'} showValue={false} height={4} />
          </div>
          <div className="xs-stat__meta">进度 {prog}%</div>
        </div>
        <div className="xs-stat">
          <div className="xs-stat__label">当前版本</div>
          <div className="xs-stat__value" style={{ fontSize: 18, lineHeight: '28px' }}>
            {latestScheme && (latestScheme.version_no || latestScheme.version_label) ? `方案 V${latestScheme.version_no || String(latestScheme.version_label).replace(/^V/i, '')}` : baseline && baseline.version_no ? `基线 R${baseline.version_no}` : '—'}
          </div>
          <div className="xs-stat__meta">{latestScheme ? <StatusBadge map={SCHEME_STATUS} status={latestScheme.status} fallback={latestScheme.status_label} /> : g0Done ? 'G0 基线已确认' : '仅需求草稿'}</div>
        </div>
        <div className="xs-stat">
          <div className="xs-stat__label">负责人</div>
          <div className="xs-stat__value" style={{ fontSize: 18, lineHeight: '28px' }}>
            {data.owner_name || '—'}
          </div>
          <div className="xs-stat__meta">{data.created_by_name ? `创建人 ${data.created_by_name}` : data.customer_name ? `客户 ${data.customer_name}` : ''}</div>
        </div>
        <div className="xs-stat">
          <div className="xs-stat__label">最近更新</div>
          <div className="xs-stat__value" style={{ fontSize: 18, lineHeight: '28px' }}>
            {fmtRelative(data.updated_at)}
          </div>
          <div className="xs-stat__meta">{fmtDateTime(data.updated_at)}</div>
        </div>
      </div>

      <div className="xs-detail-grid xs-detail-grid--2">
        <div className="xs-stack">
          <Card
            title="需求画像"
            subtitle="已确认的硬约束、假设与未知分开呈现；未确认字段不会写成已确认。"
            actions={
              canWrite ? (
                <div className="xs-row xs-row--tight">
                  <Button size="sm" icon="refresh" onClick={res.reload}>
                    刷新
                  </Button>
                  {canDialogue || canGenerate || canConfirmG0 ? (
                    <Button size="sm" icon="message" onClick={() => openModal()}>
                      {g0Done ? '补充/生成' : '继续澄清'}
                    </Button>
                  ) : null}
                </div>
              ) : null
            }
          >
            <ProfilePanel profile={profile} detail={data} showGaps maxGaps={3} />
          </Card>

          <Card title={`对话与澄清记录（${messages.length}）`} subtitle="用户消息与助手澄清回复；按时间顺序。">
            {!messages.length ? (
              <EmptyState icon="message" title="暂无澄清对话" description="开始分析后，助手的结构化问题与您的答复会记录在这里。" compact />
            ) : (
              <div className="xs-chat">
                {messages.map((m, i) => {
                  const role = m.role || m.sender || m.author_role || 'assistant'
                  const content = messageText(m)
                  return (
                    <div key={m.id || i} className={`xs-msg ${role === 'user' ? 'xs-msg--user' : 'xs-msg--assistant'}`}>
                      <div className="xs-msg__meta">
                        {role === 'user' ? '我' : '小塑助手'} · {fmtDateTime(m.created_at || m.time)}
                        {m.round ? ` · 第 ${m.round} 轮` : ''}
                      </div>
                      <div className="xs-msg__content">{typeof content === 'string' ? content : JSON.stringify(content)}</div>
                    </div>
                  )
                })}
              </div>
            )}
          </Card>

          <Card title={`附件（${atts.length}）`} subtitle="图片与文件解析结果用于画像与方案；失败项可回到继续澄清对话框重试。">
            {!atts.length ? (
              <EmptyState icon="paperclip" title="暂无附件" description="图片、PDF、DOCX、XLSX、CSV 会在上传后解析，作为需求画像的证据来源。" compact />
            ) : (
              <div className="xs-files">
                {atts.map((a, i) => {
                  const isImg = String(a.mime || '').startsWith('image/')
                  const url = a.content_url ? apiUrl(a.content_url) : ''
                  return (
                    <div className="xs-file" key={a.id || i}>
                      {isImg && url ? <img className="xs-file__thumb" src={url} alt={a.original_name || '需求附件图片'} loading="lazy" /> : <span className="xs-file__icon"><Icon name="file" size={16} /></span>}
                      <div className="xs-file__main">
                        <div className="xs-file__name" title={a.original_name || a.name}>{a.original_name || a.name || '附件'}</div>
                        <div className="xs-file__meta">
                          <span>{a.mime || ''}</span>
                          {a.size ? <span>{Math.max(1, Math.round(Number(a.size) / 1024))} KB</span> : null}
                          <Badge tone={a.parse_status === 'error' ? 'danger' : a.parse_status === 'parsed_with_warnings' ? 'warning' : 'success'}>{a.parse_status === 'error' ? '解析失败' : a.parse_status === 'parsed_with_warnings' ? '解析有警告' : '已解析'}</Badge>
                          {a.parse_error ? <span style={{ color: 'var(--xs-color-danger)' }}>{a.parse_error}</span> : null}
                        </div>
                        {(a.extracted_text || a.ocr_text) ? (
                          <details className="xs-candidate__details">
                            <summary>解析文本预览</summary>
                            <div className="xs-pre" style={{ marginTop: 6 }}>{String(a.extracted_text || a.ocr_text).slice(0, 1500)}</div>
                          </details>
                        ) : null}
                      </div>
                      {url ? (
                        <a className="xs-btn xs-btn--ghost xs-btn--compact" href={url} target="_blank" rel="noopener noreferrer">
                          查看原件 <Icon name="external" size={13} />
                        </a>
                      ) : null}
                    </div>
                  )
                })}
              </div>
            )}
          </Card>
        </div>

        <div className="xs-stack">
          <Card title="基线与版本" subtitle="G0 基线不可变；每次反馈/重算生成新版本，旧版本保留。">
            {baseline && (baseline.id || baseline.version_no || baseline.confirmed) ? (
              <div className="xs-annotation" style={{ marginBottom: 12 }}>
                <div className="xs-annotation__meta">
                  <Badge tone="success" icon="check">G0 基线已确认</Badge>
                  <span>基线 {baseline.version_no ? `R${baseline.version_no}` : baseline.code || ''}</span>
                  <span>{fmtDateTime(baseline.confirmed_at || baseline.created_at)}</span>
                </div>
                <div className="xs-small xs-muted">{baseline.summary || baseline.summary_text || 'G0 基线已写入且不可变；后续反馈可产生新基线版本。'}</div>
              </div>
            ) : (
              <Notice tone="warning" title="尚未确认 G0 基线" action={canWrite ? <Button size="sm" icon="sparkle" onClick={() => openModal()}>继续澄清并确认 G0</Button> : null}>
                在确认关键硬约束并解决阻断缺口前，不会生成生产配方或方案版本。
              </Notice>
            )}
            {latestScheme ? (
              <div className="xs-annotation" style={{ marginBottom: 12 }}>
                <div className="xs-annotation__meta">
                  <Badge tone="info">当前方案</Badge>
                  <span>V{latestScheme.version_no || latestScheme.version || '?'}</span>
                  <StatusBadge map={SCHEME_STATUS} status={latestScheme.status} fallback={latestScheme.status_label} />
                  {latestScheme.route_code ? <span className="xs-tag">{latestScheme.route_code}</span> : null}
                </div>
                <div className="xs-row" style={{ marginTop: 6 }}>
                  <a className="xs-btn xs-btn--secondary xs-btn--compact" href={`#/requirements/${id}/solutions/${latestScheme.id || sid}`}>
                    查看方案详情
                  </a>
                  <a className="xs-btn xs-btn--ghost xs-btn--compact" href={`#/requirements/${id}/solutions/${latestScheme.id || sid}`}>
                    打开报告 <Icon name="arrowRight" size={13} />
                  </a>
                </div>
              </div>
            ) : null}
            {versions.length ? (
              <ol className="xs-timeline" aria-label="版本时间线">
                {versions.map((v) => (
                  <li key={v.key} className={`xs-timeline__item ${v.kind === 'scheme' && v.id && v.id === sid ? 'xs-timeline__item--active' : ''}`}>
                    <div className="xs-timeline__head">
                      <div className="xs-timeline__title">
                        {v.kind === 'baseline' ? (
                          <Fragment>
                            <span className="xs-tag xs-tag--info">基线</span> {v.version_no !== undefined && v.version_no !== null ? `R${v.version_no}` : v.label || 'G0'}
                            <Badge tone={v.status === 'confirmed' || v.confirmed ? 'success' : 'neutral'}>{v.status === 'confirmed' || v.confirmed ? '已确认' : v.status_label || v.status || '基线'}</Badge>
                          </Fragment>
                        ) : (
                          <Fragment>
                            <span className="xs-tag xs-tag--accent">方案</span> {v.version_no !== undefined && v.version_no !== null ? `V${v.version_no}` : v.label || '方案'}
                            <StatusBadge map={SCHEME_STATUS} status={v.status} fallback={v.status_label} />
                            {v.route_code ? <span className="xs-tag">{v.route_code}</span> : null}
                          </Fragment>
                        )}
                      </div>
                      <span className="xs-timeline__time">{fmtDateTime(v.created_at)}</span>
                    </div>
                    {v.summary ? <div className="xs-timeline__body">{v.summary}</div> : null}
                    <div className="xs-timeline__meta">
                      {v.parent ? <span>父版本 {String(v.parent)}</span> : null}
                      {v.kind === 'scheme' && (v.schemeId || v.id) ? (
                        <a href={`#/requirements/${id}/solutions/${v.schemeId || v.id}`}>打开该版本 <Icon name="arrowRight" size={12} /></a>
                      ) : null}
                    </div>
                  </li>
                ))}
              </ol>
            ) : (
              <div className="xs-small xs-muted">暂无版本记录；确认 G0 后会出现基线版本，生成方案后会出现方案版本。</div>
            )}
          </Card>

          <Card title="记忆候选" subtitle="从本次需求与反馈提取的可复用信息；确认/删除仅作用于本人或授权范围。">
            {memError ? (
              <div style={{ marginBottom: 8 }}>
                <Notice tone="danger">{memError}</Notice>
              </div>
            ) : null}
            {!memories.length ? (
              <EmptyState icon="sparkle" title="暂无记忆候选" description="需求澄清或反馈完成后，助手会把可复用的偏好/约束列为候选，需人工确认后才会用于后续需求。" compact />
            ) : (
              <div className="xs-col xs-col--tight">
                {memories.map((m) => {
                  const mid = memoryId(m)
                  const confirmed = !!(m.confirmed || m.status === 'confirmed' || m.status === 'active')
                  return (
                    <div className="xs-annotation" key={mid || Math.random()}>
                      <div className="xs-annotation__meta">
                        <Badge tone={confirmed ? 'success' : 'warning'}>{confirmed ? '已确认' : m.status_label || m.status || '待确认'}</Badge>
                        {m.scope ? <span className="xs-tag">{typeof m.scope === 'string' ? m.scope : JSON.stringify(m.scope)}</span> : null}
                        {m.kind || m.memory_type ? <span className="xs-tag">{m.kind || m.memory_type}</span> : null}
                        <span>{fmtRelative(m.created_at || m.updated_at)}</span>
                      </div>
                      <div className="xs-small" style={{ overflowWrap: 'anywhere' }}>{memoryText(m)}</div>
                      {canConfirmMemory ? (
                        <div className="xs-row" style={{ marginTop: 6 }}>
                          {!confirmed ? (
                            <Button size="sm" icon="check" loading={memBusy === `confirm-${mid}`} onClick={() => actMemory(m, 'confirm')}>
                              确认可用于后续
                            </Button>
                          ) : null}
                          {canDeleteMemory ? (
                            <Button size="sm" variant="ghost" icon="trash" loading={memBusy === `delete-${mid}`} onClick={() => setMemDelete(m)}>
                              删除
                            </Button>
                          ) : null}
                        </div>
                      ) : null}
                    </div>
                  )
                })}
              </div>
            )}
          </Card>

          {data.description ? (
            <Card title="原始需求描述">
              <p style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{data.description}</p>
              <div className="xs-small xs-muted" style={{ marginTop: 8 }}>
                创建于 {fmtDateTime(data.created_at)}
                {data.source ? ` · 来源 ${data.source}` : ''}
                {data.version_no ? ` · 需求记录 v${data.version_no}` : ''}
              </div>
            </Card>
          ) : null}
        </div>
      </div>

      <NewRequirementModal
        key={modal ? modal.key : 'closed-detail'}
        ctx={ctx}
        open={!!modal}
        initialRequirementId={modal ? modal.requirementId || id : ''}
        initialCustomerId={data.customer_id || ''}
        startInOutput={!!(modal && modal.startInOutput)}
        onClose={closeModal}
        onSaved={() => {
          res.reload()
        }}
      />
      <ConfirmDialog
        open={!!memDelete}
        title="删除记忆候选"
        message="确认删除这条记忆候选？删除后将不再用于后续需求澄清；已封存报告中的引用不受影响。"
        confirmLabel="确认删除"
        tone="danger"
        icon="trash"
        loading={!!memDelete && memBusy === `delete-${memoryId(memDelete)}`}
        onClose={() => setMemDelete(null)}
        onConfirm={() => {
          const m = memDelete
          setMemDelete(null)
          actMemory(m, 'delete')
        }}
      />
    </Fragment>
  )
}
