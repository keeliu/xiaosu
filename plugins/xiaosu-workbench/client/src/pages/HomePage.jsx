// 首页：问候、快捷入口、六项 KPI（口径/时间窗/范围可展开）、最近 5 条需求进展、最新任务日志、只读数据助手。
import { useMemo } from 'react'
import { h, Fragment } from '../jsx.js'
import { api } from '../api.js'
import { Icon } from '../icons.jsx'
import { AssistantPanel } from '../Assistant.jsx'
import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorState,
  LoadingBlock,
  Notice,
  Progress,
  Skeleton,
  StatusBadge,
  TableWrap,
  Th,
} from '../ui.jsx'
import {
  REQ_STATUS,
  TASK_STATUS,
  fmtDate,
  fmtDateTime,
  fmtElapsed,
  fmtNumber,
  fmtRelative,
  labelOf,
  listOf,
  statusInfo,
  useResource,
} from '../util.js'

const KPI_ICONS = ['users', 'file', 'layers', 'database', 'chart', 'clock']

function pickOne() {
  for (let i = 0; i < arguments.length; i += 1) {
    const v = arguments[i]
    if (v !== undefined && v !== null && v !== '') return v
  }
  return ''
}

function dateLong(d) {
  const now = d instanceof Date ? d : new Date()
  const weekdays = ['星期日', '星期一', '星期二', '星期三', '星期四', '星期五', '星期六']
  return `${now.getFullYear()} 年 ${now.getMonth() + 1} 月 ${now.getDate()} 日 · ${weekdays[now.getDay()]}`
}

function greeting() {
  const hh = new Date().getHours()
  if (hh < 6) return '夜深了'
  if (hh < 12) return '上午好'
  if (hh < 14) return '中午好'
  if (hh < 18) return '下午好'
  return '晚上好'
}

function normalizeKpis(data, isAdmin) {
  const raw = data && (data.kpis || data.kpi || data.metrics)
  const metaAll = (data && (data.kpi_meta || data.kpi_meta_map || data.kpiMeta)) || {}
  const getMeta = (key, label) => {
    if (!metaAll) return {}
    if (typeof metaAll === 'object' && !Array.isArray(metaAll)) {
      return metaAll[key] || (label && metaAll[label]) || {}
    }
    return {}
  }
  // 领域服务 /dashboard 固定返回 15 项 kpis + kpi_meta；首页按契约只展示六项。
  if (raw && !Array.isArray(raw) && typeof raw === 'object' && ('customers_total' in raw || 'active_requirements' in raw || 'delivered_this_month_schemes' in raw)) {
    const defs = [
      {
        key: 'customers_total',
        label: '客户总数',
        icon: 'users',
        sub: `本月新增 ${fmtNumber(raw.customers_new_this_month ?? 0)} · 待处理跟进 ${fmtNumber(raw.followups_pending ?? 0)}`,
        drill: '/customers',
      },
      {
        key: 'active_requirements',
        label: '进行中需求',
        icon: 'file',
        sub: `生成中 ${fmtNumber(raw.generating_tasks ?? 0)} · 待我确认 ${fmtNumber(raw.awaiting_my_confirmation ?? 0)}`,
        drill: '/requirements?status=active',
      },
      {
        key: 'delivered_this_month_schemes',
        label: '本周期方案',
        icon: 'layers',
        sub: `本月已交付（封存）方案 ${fmtNumber(raw.delivered_this_month_schemes ?? 0)} 个`,
        drill: '/requirements?status=delivered',
      },
      {
        key: 'published_products',
        label: '已发布产品',
        icon: 'database',
        sub: `待审核产品 ${fmtNumber(raw.pending_products ?? 0)} · 90 天内到期认证 ${fmtNumber(raw.expiring_certifications_90d ?? 0)}`,
        drill: '/master-data?tab=products&status=published',
      },
      {
        key: 'valid_property_values',
        label: '有效物性表',
        icon: 'chart',
        sub: `已发布且有效期内 · 待审物性 ${fmtNumber(raw.pending_property_reviews ?? 0)} · 数据完整度 ${fmtNumber(raw.data_completeness_pct ?? 0)}%`,
        drill: '/master-data?tab=property&status=published',
      },
      {
        key: 'scheduled_jobs_total',
        label: '定时任务',
        icon: 'clock',
        sub: `告警 ${fmtNumber(raw.scheduled_jobs_warning ?? 0)} 个（失败/警告/超时）· 含停用任务`,
        drill: isAdmin ? '/settings?tab=schedules' : '',
      },
    ]
    return defs
      .filter((d) => Object.prototype.hasOwnProperty.call(raw, d.key))
      .map((d) => {
        const meta = getMeta(d.key) || {}
        return {
          ...d,
          // 首页六项指标沿用产品约定名称（本周期方案/有效物性表/定时任务），口径说明取服务端 kpi_meta。
          label: d.label,
          value: raw[d.key],
          definition: meta.definition || '',
          window: meta.time_window || meta.window || '',
          scope: meta.scope_note || meta.scope || '',
          updatedAt: data && data.generated_at,
          error: '',
        }
      })
  }
  let entries = []
  if (Array.isArray(raw)) {
    entries = raw.map((it, i) => {
      const obj = it && typeof it === 'object' ? it : { value: it }
      return { key: obj.key || obj.id || obj.code || `kpi-${i}`, ...obj }
    })
  } else if (raw && typeof raw === 'object') {
    entries = Object.keys(raw).map((k) => {
      const v = raw[k]
      if (v && typeof v === 'object' && !Array.isArray(v)) return { key: k, ...v }
      return { key: k, value: v }
    })
  }
  const labelFor = (key) => {
    const s = String(key).toLowerCase()
    if (/customer/.test(s)) return '客户总数'
    if (/ongoing|active_require|requirement.*(active|ongoing)|进行中/.test(s)) return '进行中需求'
    if (/scheme/.test(s)) return '本周期方案'
    if (/product/.test(s)) return '已发布产品'
    if (/propert/.test(s)) return '有效物性表'
    if (/schedule|task|job/.test(s)) return '定时任务'
    return key
  }
  const list = entries.map((e, i) => {
    const meta = getMeta(e.key, e.label) || {}
    const label = e.label || e.name || e.title || meta.label || meta.name || labelFor(e.key)
    let value = e.value
    let extra = {}
    if (value && typeof value === 'object' && !Array.isArray(value)) {
      extra = value
      value = value.value !== undefined ? value.value : value.count
    }
    return {
      key: e.key || `kpi-${i}`,
      label,
      value,
      sub: pickOne(e.sub, e.subcaption, e.subtitle, e.caption, e.note, meta.sub, meta.subcaption, meta.subtitle, meta.caption, extra.sub, extra.subcaption, extra.caption),
      definition: pickOne(e.definition, e.def, e.description, meta.definition, meta.def, meta.description, extra.definition),
      window: pickOne(e.window, e.time_window, e.time_range, meta.window, meta.time_window, meta.time_range, extra.window, data && data.period, data && data.time_window),
      scope: pickOne(e.scope, e.permission_scope, e.data_scope, meta.scope, meta.permission_scope, meta.data_scope, extra.scope),
      updatedAt: pickOne(e.updated_at, e.as_of, e.generated_at, meta.updated_at, meta.as_of, extra.updated_at, data && data.generated_at),
      drill: pickOne(e.drill, e.drill_to, e.drill_url, e.link, e.href, e.route, e.target, meta.drill, meta.drill_to, meta.drill_url, meta.link, meta.href, extra.drill, extra.link),
      error: e.error || e.failed || extra.error || '',
      icon: KPI_ICONS[i % KPI_ICONS.length],
      tone: e.tone || meta.tone || 'default',
    }
  })
  // 固定六项顺序：按标签优先排序，保证与需求一致
  const order = ['客户总数', '进行中需求', '本周期方案', '已发布产品', '有效物性表', '定时任务']
  list.sort((a, b) => {
    const ia = order.findIndex((x) => a.label.includes(x) || x.includes(a.label))
    const ib = order.findIndex((x) => b.label.includes(x) || x.includes(b.label))
    return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib)
  })
  return list
}

function kpiTarget(kpi, isAdmin) {
  if (kpi.drill) {
    const d = String(kpi.drill)
    if (/^https?:\/\//i.test(d)) return { external: true, href: d }
    return { href: d.startsWith('#') ? d.slice(1) : d.startsWith('/') ? d : `/${d}` }
  }
  const s = `${kpi.key || ''} ${kpi.label || ''}`.toLowerCase()
  if (/customer|客户/.test(s)) return { href: '/customers' }
  if (/requirement|需求|方案|scheme/.test(s)) return { href: '/requirements' }
  if (/product|产品/.test(s)) return { href: '/master-data?tab=products' }
  if (/propert|物性/.test(s)) return { href: '/master-data?tab=property' }
  if (/schedule|task|job|定时|任务/.test(s)) return isAdmin ? { href: '/settings?tab=schedules' } : null
  return null
}

function KpiCard({ kpi, index, loading, error, onRetry, isAdmin }) {
  if (loading) {
    return (
      <div className="xs-kpi" aria-busy="true">
        <div className="xs-kpi__top">
          <Skeleton width="45%" height={14} />
          <Skeleton width={32} height={32} radius={8} />
        </div>
        <Skeleton width="55%" height={36} radius={8} />
        <Skeleton width="80%" height={12} />
        <Skeleton width="60%" height={10} />
        <span className="xs-sr-only">指标加载中</span>
      </div>
    )
  }
  if (error || kpi.error) {
    return (
      <div className="xs-kpi">
        <div className="xs-kpi__top">
          <span className="xs-kpi__label">{kpi.label}</span>
          <span className="xs-kpi__icon" aria-hidden="true">
            <Icon name="alert" size={16} />
          </span>
        </div>
        <div className="xs-kpi__value" style={{ fontSize: 18, lineHeight: '28px' }}>
          加载失败
        </div>
        <div className="xs-kpi__error">该指标数据源暂不可用，其余指标不受影响。</div>
        {onRetry ? (
          <div>
            <Button size="sm" icon="refresh" onClick={onRetry}>
              重试
            </Button>
          </div>
        ) : null}
      </div>
    )
  }
  const hasValue = kpi.value !== undefined && kpi.value !== null && kpi.value !== ''
  const display = hasValue ? (typeof kpi.value === 'number' ? fmtNumber(kpi.value) : String(kpi.value)) : '无数据'
  const target = kpiTarget(kpi, isAdmin)
  const inner = (
    <Fragment>
      <div className="xs-kpi__top">
        <span className="xs-kpi__label">{kpi.label}</span>
        <span className="xs-kpi__icon" aria-hidden="true">
          <Icon name={kpi.icon} size={17} />
        </span>
      </div>
      <div className="xs-kpi__value">
        {display}
        {hasValue && typeof kpi.value === 'number' ? <span className="xs-kpi__unit">项</span> : null}
      </div>
      <div className="xs-kpi__sub">{kpi.sub || (hasValue ? '点击查看当前口径下的明细' : '当前范围内暂无数据，可在对应模块查看或新建')}</div>
      <details className="xs-kpi__more" onClick={(e) => e.stopPropagation()}>
        <summary>口径 · 时间窗 · 范围</summary>
        <div className="xs-kpi__more-body">
          <div>口径：{kpi.definition || '按当前账号权限与租户范围统计，详见对应模块列表。'}</div>
          <div>时间窗：{kpi.window || '—'}</div>
          <div>范围：{kpi.scope || (isAdmin ? '管理员 · 全租户' : '当前账号数据范围')}</div>
          <div>读取时间：{kpi.updatedAt ? fmtDateTime(kpi.updatedAt) : '以本次加载时间为准'}</div>
        </div>
      </details>
    </Fragment>
  )
  if (target && target.external) {
    return (
      <a className="xs-kpi" href={target.href} target="_blank" rel="noopener noreferrer" aria-label={`${kpi.label}：查看明细（新窗口）`}>
        {inner}
      </a>
    )
  }
  if (target && target.href) {
    return (
      <a className="xs-kpi" href={`#${target.href}`} aria-label={`${kpi.label}：查看明细`}>
        {inner}
      </a>
    )
  }
  return <div className="xs-kpi">{inner}</div>
}

function normProgress(v) {
  const n = Number(v)
  if (v === null || v === undefined || v === '' || isNaN(n)) return null
  return n <= 1 && n > 0 ? Math.round(n * 100) : Math.max(0, Math.min(100, Math.round(n)))
}

function RecentRequirements({ items, loading, error, onRetry }) {
  if (loading) return <LoadingBlock label="正在加载最近需求进展" rows={4} />
  if (error) return <ErrorState error={error} title="最近需求进展加载失败" onRetry={onRetry} compact />
  if (!items.length) {
    return (
      <EmptyState
        icon="file"
        title="暂无需求进展"
        description="还没有可见的需求记录。可以新增需求，上传图片或描述工况，助手会引导澄清。"
        action={
          <a className="xs-btn xs-btn--primary" href="#/requirements?new=1">
            <Icon name="plus" size={16} />
            <span className="xs-btn__label">新增需求</span>
          </a>
        }
        compact
      />
    )
  }
  return (
    <div className="xs-requirement-progress">
      {items.slice(0, 5).map((r) => {
        const st = statusInfo(REQ_STATUS, r.status, r.status_label)
        const progress = normProgress(r.progress)
        const tone = r.status === 'failed' ? 'danger' : r.status === 'needs_evidence' ? 'warning' : r.status === 'delivered' ? 'success' : 'info'
        const rid = r.id || r.requirement_id
        const schemeId = r.latest_scheme_id || r.current_scheme_id || r.scheme_id
        const blocker = pickOne(r.blocker, r.block_reason, r.blocked_reason, r.blocking_reason)
        return (
          <div className="xs-req-row" key={rid || r.code || r.title}>
            <div className="xs-req-row__main">
              <div className="xs-req-row__title">
                {rid ? <a href={`#/requirements/${rid}`}>{r.title || r.code || '未命名需求'}</a> : r.title || '未命名需求'}
              </div>
              <div className="xs-req-row__meta">
                {r.code ? <span className="xs-mono">{r.code}</span> : null}
                {r.customer_name ? (
                  <span>
                    <Icon name="users" size={12} /> {r.customer_name}
                  </span>
                ) : null}
                {r.current_version ? <span className="xs-tag">{r.current_version}</span> : null}
                <span>{fmtRelative(r.updated_at || r.updated)}</span>
                {r.owner_name ? <span>负责人 {r.owner_name}</span> : null}
              </div>
              {blocker ? (
                <div className="xs-req-row__meta" style={{ color: 'var(--xs-color-warning)' }}>
                  <Icon name="alert" size={12} /> 阻塞：{blocker}
                </div>
              ) : null}
              {progress !== null ? (
                <div className="xs-req-row__progress">
                  <Progress value={progress} tone={tone} label="阶段进度" />
                </div>
              ) : null}
            </div>
            <div className="xs-req-row__side">
              <StatusBadge map={REQ_STATUS} status={r.status} fallback={r.status_label || st.label} />
              {schemeId ? (
                <a className="xs-small" href={`#/requirements/${rid}/solutions/${schemeId}`}>
                  查看方案 <Icon name="arrowRight" size={12} />
                </a>
              ) : rid ? (
                <a className="xs-small" href={`#/requirements/${rid}`}>
                  查看需求 <Icon name="arrowRight" size={12} />
                </a>
              ) : null}
            </div>
          </div>
        )
      })}
    </div>
  )
}

function TaskLogs({ items, loading, error, onRetry }) {
  if (loading) return <LoadingBlock label="正在加载任务日志" rows={3} />
  if (error) return <ErrorState error={error} title="任务日志加载失败" onRetry={onRetry} compact />
  if (!items.length) {
    return <EmptyState icon="clock" title="暂无任务日志" description="定时任务或手工触发的任务运行后，会在这里展示状态与耗时。" compact />
  }
  return (
    <TableWrap label="最新任务日志">
      <thead>
        <tr>
          <Th>任务</Th>
          <Th>状态</Th>
          <Th>开始 / 耗时</Th>
          <Th>摘要</Th>
          <Th>重试</Th>
        </tr>
      </thead>
      <tbody>
        {items.slice(0, 6).map((t, i) => {
            const st = statusInfo(TASK_STATUS, t.status, t.status_label)
            const start = t.started_at || t.start_time || t.started || t.created_at
            const end = t.finished_at || t.end_time || t.finished
            let dur = t.duration_ms
            if (dur === undefined || dur === null) {
              if (t.duration_s !== undefined && t.duration_s !== null) dur = Number(t.duration_s) * 1000
              else if (start && end) dur = new Date(end).getTime() - new Date(start).getTime()
            }
            const attempts = t.attempts !== undefined ? t.attempts : t.attempt !== undefined ? t.attempt : t.retry_count !== undefined ? t.retry_count : t.retries
            return (
              <tr key={t.id || `${t.name}-${i}`}>
                <td>
                  <div className="xs-table__cell--strong">{t.name || t.task_name || t.job_name || t.title || '任务'}</div>
                  <div className="xs-small xs-muted">{start ? fmtDateTime(start) : '—'}</div>
                </td>
                <td>
                  <StatusBadge map={TASK_STATUS} status={t.status} fallback={t.status_label || st.label} />
                </td>
                <td className="xs-nowrap">
                  <div>{fmtDateTime(start)}</div>
                  <div className="xs-small xs-muted">{dur !== undefined && dur !== null ? fmtElapsed(dur) : '—'}</div>
                </td>
                <td>
                  <div className="xs-small" style={{ maxWidth: 260 }}>
                    {t.summary || t.message || t.last_error || '—'}
                  </div>
                </td>
                <td className="xs-table__num">{attempts !== undefined && attempts !== null ? attempts : '—'}</td>
              </tr>
            )
        })}
      </tbody>
    </TableWrap>
  )
}

export function HomePage({ ctx }) {
  const { me, can, isAdmin } = ctx
  const dash = useResource(() => api.dashboard(), [ctx.pageNonce])
  const data = dash.data || {}
  const loading = dash.loading && !dash.data
  const kpis = useMemo(() => normalizeKpis(data, isAdmin), [data, isAdmin])
  const recent = useMemo(
    () => listOf(data.recent_requirements || data.requirements_recent || data.recent_requirement_progress || data.recent_progress || data.recent_requirements_progress || data.requirements),
    [data],
  )
  const tasks = useMemo(() => listOf(data.recent_tasks || data.latest_tasks || data.task_logs || data.tasks), [data])

  const canWriteReq = can('requirements.write')
  const canWriteCustomer = can('customers.write')
  const canImport = can('imports.write') || can('master_data.write')
  const canKnowledge = can('knowledge.write') || can('knowledge.publish')
  const canUploadKnowledge = can('knowledge.write')
  const canContinue = can('requirements.read')

  const quick = []
  if (canWriteReq) quick.push({ label: '＋ 新增需求', icon: 'plus', primary: true, href: '/requirements?new=1' })
  if (canWriteCustomer) quick.push({ label: '新增客户', icon: 'users', href: '/customers/new' })
  if (canImport) quick.push({ label: '导入物性表', icon: 'upload', href: '/master-data?tab=property&import=1' })
  if (canKnowledge) quick.push({ label: '同步知识库', icon: 'refresh', href: '/knowledge?tab=documents&sync=1' })
  if (isAdmin) quick.push({ label: '查看任务日志', icon: 'clock', href: '/settings?tab=schedules' })
  if (canUploadKnowledge) quick.push({ label: '新建知识文档', icon: 'book', href: '/knowledge?upload=1' })
  if (canContinue) quick.push({ label: '继续澄清', icon: 'message', href: '/requirements?status=clarifying' })
  if (!quick.length) quick.push({ label: '浏览需求', icon: 'file', href: '/requirements' })

  const userTitle = me ? me.title || me.role_label || '' : ''

  return (
    <div className="xs-stack">
      <section className="xs-home-hero" aria-labelledby="xs-home-greeting">
        <div>
          <div className="xs-eyebrow">工作台总览</div>
          <h1 className="xs-home-hero__title" id="xs-home-greeting">
            {greeting()}，{me ? me.name : '用户'}
          </h1>
          <div className="xs-home-hero__meta">
            {userTitle ? <span>{userTitle}</span> : null}
            <span className="xs-dot">{dateLong(new Date())}</span>
            {me && (me.tenant_name || me.tenant) ? <span className="xs-dot">租户：{me.tenant_name || me.tenant}</span> : null}
            <span className="xs-dot">数据读取于 {fmtDateTime(new Date())}</span>
          </div>
        </div>
        <div className="xs-row">
          {ctx.demo ? (
            <Badge tone="warning" icon="alert">
              演示数据 · 非生产配方
            </Badge>
          ) : null}
        </div>
      </section>

      <section aria-label="快捷操作">
        <div className="xs-quick-actions">
          {quick.map((q) =>
            q.primary ? (
              <a className="xs-btn xs-btn--primary" href={`#${q.href}`} key={q.label}>
                <Icon name={q.icon} size={16} />
                <span className="xs-btn__label">{q.label}</span>
              </a>
            ) : (
              <a className="xs-btn xs-btn--secondary" href={`#${q.href}`} key={q.label} title={`前往：${q.label}`}>
                <Icon name={q.icon} size={16} />
                <span className="xs-btn__label">{q.label}</span>
              </a>
            ),
          )}
          {!isAdmin && canContinue ? (
            <span className="xs-small xs-muted" title="任务日志在系统配置中查看，需要管理员权限">
              <Icon name="lock" size={12} /> 任务日志需管理员权限
            </span>
          ) : null}
        </div>
      </section>

      <section aria-labelledby="xs-kpi-heading">
        <div className="xs-section-title">
          <div>
            <h2 id="xs-kpi-heading">关键指标</h2>
            <p>每项均标注统计口径、时间窗与数据范围；加载失败只降级对应卡片。</p>
          </div>
          {dash.error ? (
            <Button size="sm" icon="refresh" onClick={dash.reload}>
              重新加载全部
            </Button>
          ) : null}
        </div>
        {dash.error && !dash.data ? (
          <ErrorState error={dash.error} title="首页指标加载失败" onRetry={dash.reload} />
        ) : (
          <div className="xs-kpi-grid">
            {(loading && !kpis.length ? Array.from({ length: 6 }).map((_, i) => ({ key: `sk-${i}` })) : kpis).map((k, i) => (
              <KpiCard
                key={k.key || i}
                kpi={k}
                index={i}
                loading={loading}
                error={dash.error && !dash.data}
                onRetry={dash.reload}
                isAdmin={isAdmin}
              />
            ))}
            {!loading && !kpis.length && !dash.error ? (
              <div style={{ gridColumn: '1 / -1' }}>
                <EmptyState icon="chart" title="暂无指标数据" description="服务端尚未返回指标。请稍后重试，或确认种子数据与服务状态。" action={<Button icon="refresh" onClick={dash.reload}>重新加载</Button>} compact />
              </div>
            ) : null}
          </div>
        )}
      </section>

      <div className="xs-home-grid">
        <Card
          title="最近需求进展"
          subtitle="最近更新的 5 条需求 · 显示阶段、进度、阻塞原因与负责人"
          actions={
            <a className="xs-btn xs-btn--ghost xs-btn--compact" href="#/requirements">
              查看全部 <Icon name="arrowRight" size={14} />
            </a>
          }
        >
          <RecentRequirements items={recent} loading={loading && !dash.data} error={!dash.data ? dash.error : null} onRetry={dash.reload} />
        </Card>

        <div className="xs-col xs-col--loose">
          <Card
            title="最新任务日志"
            subtitle="定时任务与后台作业的最近运行记录（只读）"
            actions={
              isAdmin ? (
                <a className="xs-btn xs-btn--ghost xs-btn--compact" href="#/settings?tab=schedules">
                  查看全部 <Icon name="arrowRight" size={14} />
                </a>
              ) : null
            }
          >
            <TaskLogs items={tasks} loading={loading && !dash.data} error={!dash.data ? dash.error : null} onRetry={dash.reload} />
          </Card>

          <Card
            title={
              <span className="xs-row xs-row--tight">
                <Icon name="bot" size={18} /> 数据助手
              </span>
            }
            subtitle="只读查询：回答附带统计口径、时间窗、表格与记录链接，不会修改任何数据"
          >
            <AssistantPanel ctx={ctx} autoFocus={false} />
          </Card>
        </div>
      </div>

      {ctx.demo ? (
        <Notice tone="warning" title="演示数据声明">
          当前工作台展示演示数据，不构成生产配方、报价或合规结论。方案中的匹配度、可信度、成本区间不是成功率或报价保证；正式使用须由授权人员复核并完成试模/量产验证。
        </Notice>
      ) : null}
    </div>
  )
}
