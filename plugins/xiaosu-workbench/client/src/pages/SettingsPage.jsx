// 系统配置（仅管理员）：基础与组织/安全、用户与权限、知识库与 MCP、模型与工具、定时任务与同步、通知/审批与审计。
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { h, Fragment } from '../jsx.js'
import { api, errorMeta, errorText, saveBlob } from '../api.js'
import { Icon } from '../icons.jsx'
import {
  Badge,
  Button,
  Card,
  Checkbox,
  CopyText,
  DetailList,
  Drawer,
  EmptyState,
  ErrorState,
  Field,
  Input,
  LoadingBlock,
  Modal,
  Notice,
  PageHeader,
  Pagination,
  Select,
  Skeleton,
  StatusBadge,
  Switch,
  TableWrap,
  Tabs,
  Textarea,
  Th,
  cx,
} from '../ui.jsx'
import { ROLE_LABELS, TASK_STATUS, fmtBytes, fmtDateTime, fmtElapsed, fmtRelative, listOf, totalOf, useQueryParams, useResource } from '../util.js'

const TABS = [
  { id: 'org', label: '基础与组织', icon: 'settings' },
  { id: 'users', label: '用户与权限', icon: 'users' },
  { id: 'knowledge', label: '知识库与 MCP', icon: 'book' },
  { id: 'models', label: '模型与工具', icon: 'bot' },
  { id: 'schedules', label: '定时任务与同步', icon: 'clock' },
  { id: 'governance', label: '通知/审批与审计', icon: 'shield' },
]
const TAB_IDS = TABS.map((t) => t.id)
const TZ_OPTIONS = ['Asia/Shanghai', 'UTC', 'Asia/Tokyo', 'Asia/Singapore', 'Europe/London', 'America/New_York', 'America/Los_Angeles']
const TOOL_OPTIONS = [
  ['catalog.match', '产品目录匹配（catalog.match）'],
  ['formula.check', '配方校验（formula.check）'],
  ['property.compare_normalized', '归一化物性比较（property.compare_normalized）'],
  ['evidence.verify', '证据核验（evidence.verify）'],
  ['cost.estimate', '成本估算（cost.estimate）'],
  ['risk.review', '风险审查（risk.review）'],
]
// 与后端 TASK_STATUS_LABELS / RETRYABLE_TASK_STATUSES 对齐（failed、timeout、warning 可重试；dead_letter 是布尔标记而非状态）。
const TASK_FILTER_STATUS = ['succeeded', 'failed', 'running', 'queued', 'warning', 'timeout', 'cancelled', 'skipped']
const AUDIT_RESULT_OPTIONS = ['', 'success', 'failed', 'denied', 'conflict']
const CRON_EXAMPLES = [
  ['0 9 * * *', '每天 09:00'],
  ['*/30 * * * *', '每 30 分钟'],
  ['0 8 * * 1', '每周一 08:00'],
  ['0 * * * *', '每小时整点'],
  ['30 9 * * 1-5', '工作日 09:30'],
]
const ROLE_OPTIONS = ['admin', 'sales', 'engineer', 'process', 'quality', 'knowledge_admin', 'viewer']

function normalizeTab(t) {
  const s = String(t || '').toLowerCase()
  if (['org', 'organization', 'basic', '基础与组织'].includes(s)) return 'org'
  if (['users', 'user', '用户与权限'].includes(s)) return 'users'
  if (['knowledge', 'weknora', 'mcp', '知识库与 mcp', '知识库与mcp'].includes(s)) return 'knowledge'
  if (['models', 'model', 'tools', '模型与工具'].includes(s)) return 'models'
  if (['schedules', 'schedule', 'tasks', '定时任务与同步'].includes(s)) return 'schedules'
  if (['governance', 'notifications', 'approvals', 'audit', '通知/审批与审计'].includes(s)) return 'governance'
  return 'org'
}

function SaveRow({ busy, error, onSave, onReload, note, label = '保存配置' }) {
  return (
    <div className="xs-stack xs-stack--sm">
      {error && error._local ? <Notice tone="warning">{error.message}</Notice> : null}
      {error && !error._local ? (
        <Notice
          tone={error.status === 409 ? 'warning' : 'danger'}
          title={error.status === 409 ? '配置版本冲突，未写入任何变更' : '保存失败'}
          action={error.status === 409 ? <Button size="sm" icon="refresh" onClick={onReload}>重新加载最新配置</Button> : null}
        >
          {errorText(error)}
          {errorMeta(error) ? <div className="xs-small xs-mono" style={{ marginTop: 4 }}>{errorMeta(error)}</div> : null}
        </Notice>
      ) : null}
      <div className="xs-row">
        <Button variant="primary" icon="check" loading={!!busy} disabled={!!busy} onClick={onSave}>
          {busy ? '保存中…' : label}
        </Button>
        <span className="xs-small xs-muted">{note || '保存会生成新的配置版本并写入审计；仅提交本页分组。密钥类字段只提交新值，不回显已保存明文。'}</span>
      </div>
    </div>
  )
}

function cronHint(cron) {
  if (!cron || !String(cron).trim()) return '请输入 5 段 cron 表达式（分 时 日 月 周），如 0 9 * * *。'
  const ex = CRON_EXAMPLES.find(([c]) => c === String(cron).trim())
  return ex ? `示例匹配：${ex[1]}；保存后由服务端校验 cron/时区并计算下次运行时间。` : '5 段 cron：分 时 日 月 周；支持 * 、*/n、列表与范围；保存后由服务端校验并预览下次运行。'
}

// ---------------- 用户 ----------------

function UserModal({ modal, ctx, roles, onClose, onDone }) {
  const open = !!modal
  const editing = modal && modal.mode === 'edit'
  const u = modal && modal.user
  const [form, setForm] = useState({ name: '', email: '', role: 'sales', title: '', active: true })
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    if (!open) return
    setError(null)
    setBusy(false)
    if (editing && u) setForm({ name: u.name || '', email: u.email || '', role: u.role || 'sales', title: u.title || '', active: u.active !== false })
    else setForm({ name: '', email: '', role: 'sales', title: '', active: true })
  }, [open, editing, u && u.id])
  const submit = async () => {
    if (busy) return
    const errs = []
    if (!form.name.trim()) errs.push('姓名必填')
    if (!editing && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.email.trim())) errs.push('邮箱格式不正确')
    if (!ROLE_OPTIONS.includes(form.role)) errs.push('请选择有效角色')
    if (errs.length) {
      setError({ _local: true, message: errs.join('；') })
      return
    }
    setBusy(true)
    setError(null)
    try {
      let res
      if (editing) {
        res = await api.updateUser(u.id, { name: form.name.trim(), title: form.title.trim() || '', role: form.role, active: !!form.active })
      } else {
        res = await api.createUser({ name: form.name.trim(), email: form.email.trim(), role: form.role, title: form.title.trim() || '' })
      }
      ctx.toast('success', editing ? `用户「${res.name || form.name}」已更新` : `用户「${res.name || form.name}」已创建`)
      onDone(res || {})
    } catch (e) {
      setError(e)
      if (e && e.status === 409 && e.code === 'EMAIL_EXISTS') ctx.toast('warning', '该邮箱已存在，请更换邮箱')
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal
      open={open}
      title={editing ? `编辑用户 · ${u ? u.name : ''}` : '新增用户'}
      subtitle={editing ? '角色/启用状态变更将即时生效并写审计；不能停用或降级最后一个管理员。' : '新增用户为非演示账号；演示认证下请通过种子演示用户切换验收角色，生产接入 OIDC 后使用。'}
      size="wide"
      icon="user"
      onClose={() => !busy && onClose()}
      dirty={!busy && !!(form.name && form.name !== (editing && u ? u.name || '' : ''))}
      footer={
        <Fragment>
          <Button onClick={onClose} disabled={busy}>
            取消
          </Button>
          <Button variant="primary" icon="check" loading={busy} disabled={busy} onClick={submit}>
            {editing ? '保存修改' : '创建用户'}
          </Button>
        </Fragment>
      }
    >
      <div className="xs-stack xs-stack--sm">
        <div className="xs-form-grid">
          <Field label="姓名" htmlFor="xs-us-name" required>
            <Input id="xs-us-name" value={form.name} onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))} placeholder="用户姓名" autoFocus data-autofocus="true" />
          </Field>
          <Field label="邮箱" htmlFor="xs-us-email" required={!editing} hint={editing ? '邮箱作为登录映射键，创建后不可修改' : '同租户内唯一；用于身份映射'}>
            <Input id="xs-us-email" type="email" value={form.email} disabled={editing} onChange={(e) => setForm((f) => ({ ...f, email: e.target.value }))} placeholder="name@company.com" />
          </Field>
          <Field label="角色" htmlFor="xs-us-role" required hint="角色决定可见模块与可执行操作；后端强制校验">
            <Select id="xs-us-role" value={form.role} onChange={(e) => setForm((f) => ({ ...f, role: e.target.value }))}>
              {ROLE_OPTIONS.map((r) => (
                <option key={r} value={r}>
                  {ROLE_LABELS[r] || r}（{r}）
                </option>
              ))}
            </Select>
          </Field>
          <Field label="职位 / 标题" htmlFor="xs-us-title">
            <Input id="xs-us-title" value={form.title} onChange={(e) => setForm((f) => ({ ...f, title: e.target.value }))} placeholder="例如：材料工程师 / 采购经理" />
          </Field>
        </div>
        {editing ? (
          <Switch
            id="xs-us-active"
            checked={!!form.active}
            onChange={(v) => setForm((f) => ({ ...f, active: v }))}
            label="启用账号（停用后该用户无法访问，已产生的审计/记录保留）"
          />
        ) : null}
        {editing && u && u.is_demo ? (
          <Notice tone="info">该用户为演示种子用户：仅演示模式下可通过右上角头像切换；停用/改角色会影响演示验收。</Notice>
        ) : null}
        {error && error._local ? <Notice tone="warning">{error.message}</Notice> : null}
        {error && !error._local ? (
          <Notice tone="danger" title="保存失败">
            {errorText(error)}
            {errorMeta(error) ? <div className="xs-small xs-mono">{errorMeta(error)}</div> : null}
          </Notice>
        ) : null}
      </div>
    </Modal>
  )
}

function UsersTab({ ctx, reloadTick }) {
  const res = useResource(() => api.users(), [ctx.pageNonce, reloadTick])
  const [modal, setModal] = useState(null)
  const users = listOf(res.data)
  const roles = (res.data && res.data.roles) || []
  const activeAdmins = users.filter((u) => u.active && u.role === 'admin').length
  return (
    <div className="xs-stack">
      <Card
        title="用户与角色"
        subtitle="角色标签与权限由后端 RBAC 定义；不能移除最后一个管理员，不能自行提权。"
        actions={
          <Button variant="primary" icon="plus" onClick={() => setModal({ mode: 'create' })}>
            新增用户
          </Button>
        }
      >
        {res.loading && !res.data ? (
          <LoadingBlock label="正在加载用户" rows={4} />
        ) : res.error && !res.data ? (
          <ErrorState error={res.error} title="用户列表加载失败" onRetry={res.reload} />
        ) : !users.length ? (
          <EmptyState icon="users" title="暂无用户" description="至少需要保留一位启用状态的管理员；可点击“新增用户”邀请成员。" compact />
        ) : (
          <TableWrap label="用户列表">
<thead>
                <tr>
                  <Th>姓名 / 邮箱</Th>
                  <Th>角色</Th>
                  <Th>职位</Th>
                  <Th>状态</Th>
                  <Th>创建时间</Th>
                  <Th>操作</Th>
                </tr>
              </thead>
              <tbody>
                {users.map((u) => (
                  <tr key={u.id}>
                    <td>
                      <div className="xs-table__cell--strong">
                        {u.name} {u.id === (ctx.me && ctx.me.id) ? <Badge tone="accent">当前用户</Badge> : null} {u.is_demo ? <Badge tone="neutral">演示</Badge> : null}
                      </div>
                      <div className="xs-small xs-muted">{u.email}</div>
                    </td>
                    <td>
                      <Badge tone={u.role === 'admin' ? 'warning' : 'neutral'}>{u.role_label || ROLE_LABELS[u.role] || u.role}</Badge>
                      <div className="xs-small xs-muted xs-mono">{u.role}</div>
                    </td>
                    <td>{u.title || '—'}</td>
                    <td>
                      {u.active ? <Badge tone="success">启用</Badge> : <Badge tone="danger">停用</Badge>}
                    </td>
                    <td className="xs-small">{fmtDateTime(u.created_at)}</td>
                    <td>
                      <Button size="sm" variant="secondary" icon="edit" onClick={() => setModal({ mode: 'edit', user: u })}>
                        编辑
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
</TableWrap>
        )}
        {res.error && res.data ? (
          <div style={{ marginTop: 10 }}>
            <ErrorState error={res.error} title="刷新用户失败（显示上次加载结果）" compact onRetry={res.reload} />
          </div>
        ) : null}
        <div style={{ marginTop: 10 }}>
          <Notice tone="info">当前启用管理员 {activeAdmins} 位；保存用户变更前请确认至少保留一位启用管理员，否则服务端会拒绝。</Notice>
        </div>
      </Card>

      <Card title="角色权限说明" subtitle="权限键由服务端强制校验；前端隐藏/禁用仅用于避免误操作，不作为安全边界。">
        {roles.length ? (
          <div className="xs-col xs-col--tight">
            {roles.map((r) => (
              <details className="xs-candidate__details" key={r.id}>
                <summary>
                  {r.label || ROLE_LABELS[r.id] || r.id} <span className="xs-tag xs-mono">{r.id}</span>
                  <span className="xs-small xs-muted" style={{ fontWeight: 400 }}> · {r.permissions.length} 项权限</span>
                </summary>
                <div className="xs-small xs-muted" style={{ marginTop: 6, display: 'flex', gap: 4, flexWrap: 'wrap' }}>
                  {(r.permissions || []).map((p) => (
                    <span className="xs-code" key={p}>
                      {p}
                    </span>
                  ))}
                </div>
              </details>
            ))}
          </div>
        ) : (
          <div className="xs-small xs-muted">角色权限说明随用户接口一并返回；当前未加载。</div>
        )}
      </Card>

      <UserModal
        modal={modal}
        ctx={ctx}
        roles={roles}
        onClose={() => setModal(null)}
        onDone={() => {
          setModal(null)
          res.reload()
          if (ctx.reloadMe) ctx.reloadMe()
        }}
      />
    </div>
  )
}

// ---------------- 定时任务 ----------------

function ScheduleModal({ modal, ctx, onClose, onDone }) {
  const open = !!modal
  const editing = modal && modal.mode === 'edit'
  const job = modal && modal.job
  const [form, setForm] = useState({ code: '', name: '', description: '', cron: '0 9 * * *', timezone: 'Asia/Shanghai', enabled: true, retry_limit: 2, timeout_seconds: 300 })
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    if (!open) return
    setError(null)
    setBusy(false)
    if (editing && job) {
      setForm({ code: job.code || '', name: job.name || '', description: job.description || '', cron: job.cron || '', timezone: job.timezone || 'Asia/Shanghai', enabled: job.enabled !== false, retry_limit: job.retry_limit ?? 2, timeout_seconds: job.timeout_seconds ?? 300 })
    } else {
      setForm({ code: '', name: '', description: '', cron: '0 9 * * *', timezone: 'Asia/Shanghai', enabled: true, retry_limit: 2, timeout_seconds: 300 })
    }
  }, [open, editing, job && job.id])
  const submit = async () => {
    if (busy) return
    const errs = []
    if (!editing && !/^[a-z][a-z0-9_-]{1,79}$/.test(form.code.trim())) errs.push('任务编码需以小写字母开头，仅含小写字母/数字/_/-（2–80 位）')
    if (!form.name.trim()) errs.push('任务名称必填')
    if (!form.cron.trim()) errs.push('cron 表达式必填（5 段：分 时 日 月 周）')
    const retry = Number(form.retry_limit)
    const timeout = Number(form.timeout_seconds)
    if (isNaN(retry) || retry < 0 || retry > 10) errs.push('重试次数需为 0–10 的整数')
    if (isNaN(timeout) || timeout < 1 || timeout > 86400) errs.push('超时时间需为 1–86400 秒')
    if (errs.length) {
      setError({ _local: true, message: errs.join('；') })
      return
    }
    setBusy(true)
    setError(null)
    try {
      const payload = { name: form.name.trim(), description: form.description.trim(), cron: form.cron.trim(), timezone: form.timezone, enabled: !!form.enabled, retry_limit: Math.round(retry), timeout_seconds: Math.round(timeout) }
      const res = editing ? await api.updateSchedule(job.id, payload) : await api.createSchedule({ ...payload, code: form.code.trim() })
      ctx.toast('success', editing ? `定时任务「${res.name || payload.name}」已更新` : `定时任务「${res.name || payload.name}」已创建`)
      onDone(res || {})
    } catch (e) {
      setError(e)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal
      open={open}
      title={editing ? `编辑定时任务 · ${job ? job.name : ''}` : '新建定时任务'}
      subtitle="cron 与时区由服务端校验并计算下次运行；手工运行会创建独立 task_run，不影响调度计划。"
      size="wide"
      icon="clock"
      onClose={() => !busy && onClose()}
      dirty={!busy && !!(form.name && editing && job && form.name !== (job.name || ''))}
      footer={
        <Fragment>
          <Button onClick={onClose} disabled={busy}>
            取消
          </Button>
          <Button variant="primary" icon="check" loading={busy} disabled={busy} onClick={submit}>
            {editing ? '保存修改' : '创建任务'}
          </Button>
        </Fragment>
      }
    >
      <div className="xs-stack xs-stack--sm">
        <div className="xs-form-grid">
          {!editing ? (
            <Field label="任务编码" htmlFor="xs-sc-code" required hint="小写字母开头，2–80 位；创建后不可修改">
              <Input id="xs-sc-code" value={form.code} onChange={(e) => setForm((f) => ({ ...f, code: e.target.value }))} placeholder="例如 nightly-data-check" autoFocus data-autofocus="true" />
            </Field>
          ) : null}
          <Field label="任务名称" htmlFor="xs-sc-name" required>
            <Input id="xs-sc-name" value={form.name} onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))} placeholder="例如 物性有效期扫描" />
          </Field>
          <Field label="cron 表达式" htmlFor="xs-sc-cron" required hint={cronHint(form.cron)}>
            <Input id="xs-sc-cron" className="xs-mono" value={form.cron} onChange={(e) => setForm((f) => ({ ...f, cron: e.target.value }))} placeholder="0 9 * * *" />
          </Field>
          <Field label="时区" htmlFor="xs-sc-tz" required>
            <Select id="xs-sc-tz" value={form.timezone} onChange={(e) => setForm((f) => ({ ...f, timezone: e.target.value }))}>
              {Array.from(new Set([...TZ_OPTIONS, form.timezone].filter(Boolean))).map((tz) => (
                <option key={tz} value={tz}>
                  {tz}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="失败重试次数" htmlFor="xs-sc-retry" hint="0–10 次；失败写任务日志并可重试">
            <Input id="xs-sc-retry" type="number" min="0" max="10" value={form.retry_limit} onChange={(e) => setForm((f) => ({ ...f, retry_limit: e.target.value }))} />
          </Field>
          <Field label="超时（秒）" htmlFor="xs-sc-timeout" hint="1–86400；超时记为失败/死信">
            <Input id="xs-sc-timeout" type="number" min="1" max="86400" value={form.timeout_seconds} onChange={(e) => setForm((f) => ({ ...f, timeout_seconds: e.target.value }))} />
          </Field>
          <Field label="任务描述" htmlFor="xs-sc-desc" className="xs-field--full">
            <Input id="xs-sc-desc" value={form.description} onChange={(e) => setForm((f) => ({ ...f, description: e.target.value }))} placeholder="用途与注意事项（可选）" />
          </Field>
        </div>
        <div>
          <Switch id="xs-sc-enabled" checked={!!form.enabled} onChange={(v) => setForm((f) => ({ ...f, enabled: v }))} label="启用调度（停用后不自动触发，仍可手工运行）" />
        </div>
        <div className="xs-small xs-muted">常用 cron：{CRON_EXAMPLES.map(([c, l]) => `${c}（${l}）`).join('；')}。</div>
        {error && error._local ? <Notice tone="warning">{error.message}</Notice> : null}
        {error && !error._local ? (
          <Notice tone="danger" title="保存失败">
            {errorText(error)}
            {errorMeta(error) ? <div className="xs-small xs-mono">{errorMeta(error)}</div> : null}
          </Notice>
        ) : null}
      </div>
    </Modal>
  )
}

function SchedulesTab({ ctx, onChanged }) {
  const [tick, setTick] = useState(0)
  const res = useResource(() => api.schedules(), [ctx.pageNonce, tick])
  const [taskFilter, setTaskFilter] = useState({ status: '', page: 1 })
  const tasksRes = useResource(() => api.tasks({ status: taskFilter.status || undefined, page: taskFilter.page, page_size: 10 }), [ctx.pageNonce, tick, taskFilter.status, taskFilter.page])
  const [modal, setModal] = useState(null)
  const [busyId, setBusyId] = useState('')
  const [runResult, setRunResult] = useState(null)
  const [actionError, setActionError] = useState(null)
  const jobs = listOf(res.data)
  const tasks = listOf(tasksRes.data)
  const taskTotal = totalOf(tasksRes.data, tasks)
  const refresh = () => {
    setTick((n) => n + 1)
    if (onChanged) onChanged()
  }
  const runJob = async (job) => {
    if (busyId) return
    setBusyId(job.id)
    setActionError(null)
    try {
      const t = await api.runSchedule(job.id)
      setRunResult(t || {})
      const st = (TASK_STATUS[t && t.status] || {}).label || (t && t.status) || '完成'
      ctx.toast(t && t.status === 'succeeded' ? 'success' : t && t.status === 'failed' ? 'error' : 'info', `手工运行「${job.name}」：${st}${t && t.duration_ms !== undefined && t.duration_ms !== null ? `（${fmtElapsed(t.duration_ms)}）` : ''}`, t && t.summary ? { detail: t.summary } : undefined)
      refresh()
    } catch (e) {
      setActionError(e)
      ctx.toast('error', `运行失败：${errorText(e)}`, { error: e })
    } finally {
      setBusyId('')
    }
  }
  const toggleJob = async (job, enabled) => {
    if (busyId) return
    setBusyId(job.id)
    setActionError(null)
    try {
      const r = await api.updateSchedule(job.id, { enabled })
      ctx.toast('success', `已${enabled ? '启用' : '停用'}定时任务「${r.name || job.name}」`)
      refresh()
    } catch (e) {
      setActionError(e)
      ctx.toast('error', `切换失败：${errorText(e)}`, { error: e })
    } finally {
      setBusyId('')
    }
  }
  const retry = async (task) => {
    if (busyId) return
    setBusyId(task.id)
    setActionError(null)
    try {
      const r = await api.retryTask(task.id)
      ctx.toast('success', `已重试任务：${(r && r.status_label) || (r && r.status) || '已创建重试记录'}`)
      refresh()
    } catch (e) {
      setActionError(e)
      ctx.toast('error', `重试失败：${errorText(e)}`, { error: e })
    } finally {
      setBusyId('')
    }
  }
  return (
    <div className="xs-stack">
      <Card
        title="定时任务"
        subtitle="物性到期扫描、WeKnora 增量同步、专利法律状态刷新等；可启停、编辑 cron/时区、手工运行；变更由服务端校验并写审计。"
        actions={
          <Fragment>
            <Button icon="refresh" onClick={refresh}>
              刷新
            </Button>
            <Button variant="primary" icon="plus" onClick={() => setModal({ mode: 'create' })}>
              新建任务
            </Button>
          </Fragment>
        }
      >
        {res.loading && !res.data ? (
          <LoadingBlock label="正在加载定时任务" rows={4} />
        ) : res.error && !res.data ? (
          <ErrorState error={res.error} title="定时任务加载失败" onRetry={res.reload} />
        ) : !jobs.length ? (
          <EmptyState icon="clock" title="还没有定时任务" description="新建定时任务以扫描物性有效期、同步知识库或刷新专利状态；也可以等待种子初始化。" action={<Button variant="primary" icon="plus" onClick={() => setModal({ mode: 'create' })}>新建任务</Button>} compact />
        ) : (
          <TableWrap label="定时任务列表">
<thead>
                <tr>
                  <Th>任务</Th>
                  <Th>cron / 时区</Th>
                  <Th>下次运行</Th>
                  <Th>上次运行 / 状态</Th>
                  <Th>启用</Th>
                  <Th>操作</Th>
                </tr>
              </thead>
              <tbody>
                {jobs.map((j) => {
                  const st = TASK_STATUS[j.last_status] || null
                  const busy = busyId === j.id
                  return (
                    <tr key={j.id}>
                      <td style={{ minWidth: 190 }}>
                        <div className="xs-table__cell--strong">{j.name || j.code}</div>
                        <div className="xs-small xs-muted xs-mono">{j.code}</div>
                        {j.description ? <div className="xs-small xs-muted xs-clamp-1" style={{ maxWidth: 240 }} title={j.description}>{j.description}</div> : null}
                      </td>
                      <td>
                        <span className="xs-code">{j.cron}</span>
                        <div className="xs-small xs-muted">{j.timezone || '—'}</div>
                      </td>
                      <td>
                        <div>{j.next_run_at ? fmtDateTime(j.next_run_at) : j.enabled ? '—' : '已停用'}</div>
                        <div className="xs-small xs-muted">{j.next_run_at ? fmtRelative(j.next_run_at) : ''}</div>
                      </td>
                      <td>
                        <div>{j.last_run_at ? fmtDateTime(j.last_run_at) : '从未运行'}</div>
                        <div className="xs-row xs-row--tight">
                          {j.last_status ? <StatusBadge map={TASK_STATUS} status={j.last_status} fallback={j.last_status} /> : <Badge tone="neutral">尚无状态</Badge>}
                          {j.last_summary ? <span className="xs-small xs-muted xs-clamp-1" style={{ maxWidth: 180 }} title={j.last_summary}>{j.last_summary}</span> : null}
                        </div>
                      </td>
                      <td>
                        <Switch
                          id={`xs-job-enabled-${j.id}`}
                          checked={!!j.enabled}
                          disabled={busy}
                          onChange={(v) => toggleJob(j, v)}
                          label={j.enabled ? '已启用' : '已停用'}
                        />
                      </td>
                      <td>
                        <div className="xs-inline-actions">
                          <Button size="sm" variant="primary" icon="play" loading={busy} disabled={!!busyId} onClick={() => runJob(j)}>
                            立即运行
                          </Button>
                          <Button size="sm" variant="secondary" icon="edit" onClick={() => setModal({ mode: 'edit', job: j })}>
                            编辑
                          </Button>
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
</TableWrap>
        )}
        {actionError ? (
          <div style={{ marginTop: 10 }}>
            <ErrorState error={actionError} title="操作失败" compact onRetry={() => setActionError(null)} />
          </div>
        ) : null}
        {runResult ? (
          <div style={{ marginTop: 12 }} aria-live="polite">
            <Notice
              tone={runResult.status === 'succeeded' ? 'success' : runResult.status === 'failed' ? 'danger' : runResult.status === 'partial' ? 'warning' : 'info'}
              title={
                <span className="xs-row xs-row--tight">
                  <span>手工运行结果：{runResult.job_name || runResult.job_code || '任务'}</span>
                  <StatusBadge map={TASK_STATUS} status={runResult.status} fallback={runResult.status_label} />
                </span>
              }
              onClose={() => setRunResult(null)}
              action={
                <div className="xs-row">
                  <span className="xs-small xs-muted">本次运行已写入任务日志（独立 task_run，不影响调度计划）。</span>
                </div>
              }
            >
              <div className="xs-small">
                任务 ID <span className="xs-mono">{runResult.id}</span>
                {runResult.attempt !== undefined ? ` · 第 ${runResult.attempt} 次尝试` : ''}
                {runResult.duration_ms !== undefined && runResult.duration_ms !== null ? ` · 耗时 ${fmtElapsed(runResult.duration_ms)}` : ''}
                {runResult.trigger ? ` · 触发方式 ${runResult.trigger}` : ''}
              </div>
              {runResult.summary ? <div className="xs-small" style={{ marginTop: 4 }}>摘要：{runResult.summary}</div> : null}
              {runResult.trace_id ? <div className="xs-small xs-mono" style={{ marginTop: 2 }}>trace {runResult.trace_id}</div> : null}
            </Notice>
          </div>
        ) : null}
      </Card>

      <Card
        title="任务日志"
        subtitle="append-only 运行账本；失败/部分成功/取消的任务可由管理员重试（生成新的尝试记录，保留源任务）。"
        actions={
          <div className="xs-row">
            <label className="xs-small xs-muted" htmlFor="xs-task-status">
              状态
            </label>
            <Select id="xs-task-status" value={taskFilter.status} onChange={(e) => setTaskFilter({ status: e.target.value, page: 1 })} style={{ width: 130 }}>
              <option value="">全部状态</option>
              {TASK_FILTER_STATUS.map((s) => (
                <option key={s} value={s}>
                  {(TASK_STATUS[s] && TASK_STATUS[s].label) || s}
                </option>
              ))}
            </Select>
            <Button size="sm" icon="refresh" onClick={() => tasksRes.reload()}>
              刷新日志
            </Button>
          </div>
        }
      >
        {tasksRes.loading && !tasksRes.data ? (
          <LoadingBlock label="正在加载任务日志" rows={4} />
        ) : tasksRes.error && !tasksRes.data ? (
          <ErrorState error={tasksRes.error} title="任务日志加载失败" onRetry={tasksRes.reload} />
        ) : !tasks.length ? (
          <EmptyState icon="clock" title="暂无任务日志" description="手工运行定时任务或后台作业执行后，会在此显示状态、耗时、摘要与重试记录。" compact />
        ) : (
          <Fragment>
            <TableWrap label="任务日志列表">
<thead>
                  <tr>
                    <Th>任务</Th>
                    <Th>状态</Th>
                    <Th>触发 / 尝试</Th>
                    <Th>开始时间 / 耗时</Th>
                    <Th>摘要</Th>
                    <Th>操作</Th>
                  </tr>
                </thead>
                <tbody>
                  {tasks.map((t) => {
                    const canRetry = ['failed', 'error', 'timeout', 'warning'].includes(String(t.status || '').toLowerCase()) || !!t.dead_letter
                    return (
                      <tr key={t.id}>
                        <td>
                          <div className="xs-table__cell--strong">{t.job_name || t.job_code || '任务'}</div>
                          <div className="xs-small xs-muted xs-mono">{t.id}</div>
                        </td>
                        <td>
                          <StatusBadge map={TASK_STATUS} status={t.status} fallback={t.status_label} />
                          {t.dead_letter ? <Badge tone="danger">死信</Badge> : null}
                        </td>
                        <td>
                          {t.trigger || '—'} · 第 {t.attempt ?? 1} 次
                        </td>
                        <td>
                          <div>{fmtDateTime(t.started_at || t.created_at)}</div>
                          <div className="xs-small xs-muted">{t.duration_ms !== undefined && t.duration_ms !== null ? fmtElapsed(t.duration_ms) : '—'}{t.finished_at ? ` · 结束 ${fmtDateTime(t.finished_at)}` : ''}</div>
                        </td>
                        <td style={{ minWidth: 180 }}>
                          <div className="xs-small xs-clamp-2" title={t.summary || ''}>{t.summary || '—'}</div>
                          {t.trace_id ? <div className="xs-small xs-muted xs-mono">trace {t.trace_id}</div> : null}
                        </td>
                        <td>
                          {canRetry ? (
                            <Button size="sm" icon="refresh" loading={busyId === t.id} disabled={!!busyId} onClick={() => retry(t)}>
                              重试
                            </Button>
                          ) : (
                            <span className="xs-small xs-muted">无需重试</span>
                          )}
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
</TableWrap>
            <Pagination
              page={taskFilter.page}
              pageSize={10}
              total={taskTotal}
              onChange={(p) => setTaskFilter((f) => ({ ...f, page: p }))}
              label="任务日志分页"
            />
          </Fragment>
        )}
      </Card>

      <ScheduleModal
        modal={modal}
        ctx={ctx}
        onClose={() => setModal(null)}
        onDone={() => {
          setModal(null)
          refresh()
        }}
      />
    </div>
  )
}

// ---------------- 审计 ----------------

function AuditDrawer({ item, onClose }) {
  const a = item || {}
  return (
    <Drawer
      open={!!item}
      title="审计事件详情"
      subtitle={a.action ? `${a.action} · ${a.result || ''}` : ''}
      size="md"
      icon="shield"
      onClose={onClose}
      footer={
        <Fragment>
          {a.trace_id ? <CopyText text={a.trace_id} label="复制 trace_id" /> : null}
          <Button onClick={onClose}>关闭</Button>
        </Fragment>
      }
    >
      {!item ? null : (
        <div className="xs-stack xs-stack--sm">
          <Notice tone={a.result === 'failed' || a.result === 'denied' ? 'warning' : 'info'}>
            审计记录为追加式只读；详情已二次脱敏，不包含密钥。导出审计本身也会写入审计。
          </Notice>
          <DetailList
            columns={2}
            items={[
              { label: '时间', value: fmtDateTime(a.created_at) },
              { label: '结果', value: a.result || '—' },
              { label: '操作人', value: `${a.actor_name || '系统'}${a.actor_role ? `（${a.actor_role}）` : ''}` },
              { label: '操作人 ID', value: a.actor_id || '—' },
              { label: '动作', value: a.action || '—' },
              { label: '对象类型', value: a.object_type || '—' },
              { label: '对象 ID', value: a.object_id || '—' },
              { label: '对象版本', value: a.object_version || '—' },
              { label: 'trace_id', value: a.trace_id || '—', wide: true },
              { label: '摘要', value: a.summary || '—', wide: true },
            ]}
          />
          <div>
            <div className="xs-subsection__title">详情（脱敏 JSON）</div>
            <pre className="xs-pre">{JSON.stringify(a.detail || {}, null, 2)}</pre>
          </div>
        </div>
      )}
    </Drawer>
  )
}

function AuditSection({ ctx }) {
  const empty = { action: '', object_type: '', trace_id: '', result: '', date_from: '', date_to: '', page: 1 }
  const [draft, setDraft] = useState(empty)
  const [applied, setApplied] = useState(empty)
  const [detail, setDetail] = useState(null)
  const [exportBusy, setExportBusy] = useState(false)
  const [exportError, setExportError] = useState(null)
  const res = useResource(
    () =>
      api.audit({
        action: applied.action || undefined,
        object_type: applied.object_type || undefined,
        trace_id: applied.trace_id || undefined,
        result: applied.result || undefined,
        date_from: applied.date_from || undefined,
        date_to: applied.date_to || undefined,
        page: applied.page,
        page_size: 20,
      }),
    [applied.action, applied.object_type, applied.trace_id, applied.result, applied.date_from, applied.date_to, applied.page, ctx.pageNonce],
  )
  const items = listOf(res.data)
  const total = totalOf(res.data, items)
  const apply = () => {
    if (draft.date_from && draft.date_to && draft.date_from > draft.date_to) {
      ctx.toast('warning', '开始日期不能晚于结束日期')
      return
    }
    setApplied({ ...draft, page: 1 })
  }
  const reset = () => {
    setDraft(empty)
    setApplied(empty)
  }
  const hasFilters = !!(applied.action || applied.object_type || applied.trace_id || applied.result || applied.date_from || applied.date_to)
  const exportCsv = async () => {
    if (exportBusy) return
    setExportBusy(true)
    setExportError(null)
    try {
      const res2 = await api.auditExport({
        action: applied.action || undefined,
        object_type: applied.object_type || undefined,
        trace_id: applied.trace_id || undefined,
        result: applied.result || undefined,
        date_from: applied.date_from || undefined,
        date_to: applied.date_to || undefined,
      })
      const count = res2.response && res2.response.headers ? res2.response.headers.get('x-export-count') : ''
      const truncated = res2.response && res2.response.headers ? res2.response.headers.get('x-export-truncated') : ''
      const stamp = fmtDateTime(new Date()).replace(/[^0-9]/g, '')
      saveBlob(res2.blob, `audit-${stamp}.csv`)
      ctx.toast(truncated === 'true' ? 'warning' : 'success', `已导出审计记录${count ? ` ${count} 条` : ''}${truncated === 'true' ? '（单次导出上限 5000 条，已截断；可按时间缩小范围）' : ''}；导出动作本身已写入审计`)
    } catch (e) {
      setExportError(e)
      ctx.toast('error', `导出失败：${errorText(e)}`, { error: e })
    } finally {
      setExportBusy(false)
    }
  }
  const resultTone = (r) => (r === 'success' ? 'success' : r === 'failed' ? 'danger' : r === 'denied' ? 'warning' : r === 'conflict' ? 'warning' : 'neutral')
  return (
    <div className="xs-stack">
      <Card
        title="审计日志"
        subtitle="只读追加式；支持按动作/对象/trace/结果/日期筛选。导出 CSV 使用当前账号权限并写入审计（导出的也是审计事实）。"
        actions={
          <Button variant="primary" icon="download" loading={exportBusy} disabled={exportBusy} onClick={exportCsv} title="导出当前筛选条件下的审计记录（最多 5000 条）">
            导出 CSV（当前筛选）
          </Button>
        }
      >
        <div className="xs-filterbar" role="search" aria-label="筛选审计日志">
          <div className="xs-filterbar__item">
            <label htmlFor="xs-au-action">动作</label>
            <Input id="xs-au-action" value={draft.action} onChange={(e) => setDraft((d) => ({ ...d, action: e.target.value }))} placeholder="如 customer.created" />
          </div>
          <div className="xs-filterbar__item">
            <label htmlFor="xs-au-object">对象类型</label>
            <Input id="xs-au-object" value={draft.object_type} onChange={(e) => setDraft((d) => ({ ...d, object_type: e.target.value }))} placeholder="如 customer / scheme" />
          </div>
          <div className="xs-filterbar__item">
            <label htmlFor="xs-au-trace">trace ID</label>
            <Input id="xs-au-trace" value={draft.trace_id} onChange={(e) => setDraft((d) => ({ ...d, trace_id: e.target.value }))} placeholder="精确或前缀匹配" />
          </div>
          <div className="xs-filterbar__item">
            <label htmlFor="xs-au-result">结果</label>
            <Select id="xs-au-result" value={draft.result} onChange={(e) => setDraft((d) => ({ ...d, result: e.target.value }))}>
              {AUDIT_RESULT_OPTIONS.map((r) => (
                <option key={r} value={r}>
                  {r === '' ? '全部结果' : r}
                </option>
              ))}
            </Select>
          </div>
          <div className="xs-filterbar__item">
            <label htmlFor="xs-au-from">开始日期</label>
            <Input id="xs-au-from" type="date" value={draft.date_from} onChange={(e) => setDraft((d) => ({ ...d, date_from: e.target.value }))} />
          </div>
          <div className="xs-filterbar__item">
            <label htmlFor="xs-au-to">结束日期</label>
            <Input id="xs-au-to" type="date" value={draft.date_to} onChange={(e) => setDraft((d) => ({ ...d, date_to: e.target.value }))} />
          </div>
          <div className="xs-filterbar__actions">
            <Button variant="primary" icon="search" onClick={apply}>
              查询
            </Button>
            <Button icon="refresh" onClick={reset} disabled={!hasFilters && !draft.action && !draft.object_type && !draft.trace_id && !draft.result && !draft.date_from && !draft.date_to}>
              清除筛选
            </Button>
          </div>
        </div>
        {exportError ? (
          <div style={{ marginBottom: 10 }}>
            <Notice tone="danger" title="导出失败">
              {errorText(exportError)}
              {exportMetaSafe(exportError)}
            </Notice>
          </div>
        ) : null}
        {res.error && !res.data ? (
          <ErrorState error={res.error} title="审计日志加载失败" onRetry={res.reload} />
        ) : res.loading && !res.data ? (
          <LoadingBlock label="正在加载审计日志" rows={5} />
        ) : !items.length ? (
          <EmptyState
            icon="shield"
            title={hasFilters ? '没有符合条件的审计记录' : '暂无审计记录'}
            description={hasFilters ? '可调整动作/对象/trace/日期条件，或清除筛选查看全部。' : '关键写操作、权限拒绝、配置与导出动作都会写入审计。'}
            action={hasFilters ? <Button variant="primary" icon="refresh" onClick={reset}>清除筛选</Button> : null}
            compact
          />
        ) : (
          <Fragment>
            <div className="xs-row xs-row--between" style={{ marginBottom: 8 }}>
              <span className="xs-filter-count">共 {total} 条审计事件 · 第 {applied.page} / {Math.max(1, Math.ceil(total / 20))} 页</span>
              {res.loading ? (
                <span className="xs-row xs-row--tight xs-small xs-muted" role="status">
                  <Skeleton width={56} height={10} /> 更新中…
                </span>
              ) : null}
            </div>
            <TableWrap label="审计日志">
<thead>
                  <tr>
                    <Th>时间</Th>
                    <Th>操作人</Th>
                    <Th>动作</Th>
                    <Th>对象</Th>
                    <Th>结果</Th>
                    <Th>摘要</Th>
                    <Th>trace</Th>
                    <Th>操作</Th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((a) => (
                    <tr key={a.id}>
                      <td className="xs-nowrap">
                        <div>{fmtDateTime(a.created_at)}</div>
                        <div className="xs-small xs-muted">{fmtRelative(a.created_at)}</div>
                      </td>
                      <td>
                        <div>{a.actor_name || '系统'}</div>
                        <div className="xs-small xs-muted">{a.actor_role || '—'}</div>
                      </td>
                      <td>
                        <span className="xs-code">{a.action}</span>
                      </td>
                      <td>
                        <div>{a.object_type || '—'}</div>
                        <div className="xs-small xs-muted xs-mono">{a.object_id || ''}{a.object_version ? ` · v${a.object_version}` : ''}</div>
                      </td>
                      <td>
                        <Badge tone={resultTone(a.result)}>{a.result || '—'}</Badge>
                      </td>
                      <td style={{ minWidth: 180 }}>
                        <div className="xs-small xs-clamp-2" title={a.summary || ''}>{a.summary || '—'}</div>
                      </td>
                      <td>
                        {a.trace_id ? <span className="xs-small xs-mono" title={a.trace_id}>{String(a.trace_id).slice(0, 14)}…</span> : '—'}
                      </td>
                      <td>
                        <Button size="sm" variant="secondary" icon="eye" onClick={() => setDetail(a)}>
                          详情
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
</TableWrap>
            <Pagination page={applied.page} pageSize={20} total={total} onChange={(p) => setApplied((f) => ({ ...f, page: p }))} label="审计日志分页" />
          </Fragment>
        )}
      </Card>
      <AuditDrawer item={detail} onClose={() => setDetail(null)} />
    </div>
  )
}

function exportMetaSafe(error) {
  return errorMeta(error) ? <div className="xs-small xs-mono">{errorMeta(error)}</div> : null
}

// ---------------- 主页面 ----------------

function buildConfigState(data) {
    const g = (data && data.groups) || {}
    const conn = (data && data.connectors) || {}
    const w = conn.weknora || {}
  const form = {
      organization: {
        tenant_name: (g.organization || {}).tenant_name || '',
        timezone: (g.organization || {}).timezone || 'Asia/Shanghai',
        locale: (g.organization || {}).locale || 'zh-CN',
        units: (g.organization || {}).units || 'SI',
        report_footer: (g.organization || {}).report_footer || '',
        demo_banner: (g.organization || {}).demo_banner !== false,
      },
      models: {
        mode: (g.models || {}).mode || 'guided',
        text_model: (g.models || {}).text_model || '',
        vision_model: (g.models || {}).vision_model || '',
        embedding_model: (g.models || {}).embedding_model || '',
        rerank_model: (g.models || {}).rerank_model || '',
        temperature: (g.models || {}).temperature ?? 0.2,
        timeout_s: (g.models || {}).timeout_s ?? 30,
        max_retries: (g.models || {}).max_retries ?? 2,
        note: (g.models || {}).note || '',
      },
      tools: {
        enabled: Array.isArray((g.tools || {}).enabled) ? [...g.tools.enabled] : [],
        timeout_s: (g.tools || {}).timeout_s ?? 20,
        max_retries: (g.tools || {}).max_retries ?? 2,
        budget_note: (g.tools || {}).budget_note || '',
      },
      notifications: {
        in_app: (g.notifications || {}).in_app !== false,
        email_enabled: !!(g.notifications || {}).email_enabled,
        email_recipients: Array.isArray((g.notifications || {}).email_recipients) ? (g.notifications || {}).email_recipients.join(', ') : '',
        im_enabled: !!(g.notifications || {}).im_enabled,
        im_webhook: (g.notifications || {}).im_webhook || '',
        minimal_content: (g.notifications || {}).minimal_content !== false,
      },
      security: {
        audit_retention_days: (g.security || {}).audit_retention_days ?? 365,
        session_timeout_minutes: (g.security || {}).session_timeout_minutes ?? 480,
        upload_max_mb: (g.security || {}).upload_max_mb ?? 50,
        import_sync_max_rows: (g.security || {}).import_sync_max_rows ?? 500,
        import_sync_max_bytes: (g.security || {}).import_sync_max_bytes ?? 5242880,
      },
      approvals: {
        g0_required: (g.approvals || {}).g0_required !== false,
        g1_required: (g.approvals || {}).g1_required !== false,
        g2_required: (g.approvals || {}).g2_required !== false,
        two_person_high_risk_knowledge: (g.approvals || {}).two_person_high_risk_knowledge !== false,
        two_person_master_data: (g.approvals || {}).two_person_master_data !== false,
      },
    }
  const wk = {
      enabled: w.enabled !== false,
      base_url: w.base_url || '',
      kb_id: w.kb_id || '',
      mcp_endpoint: w.mcp_endpoint || '',
      top_k: w.top_k ?? 5,
      timeout_s: w.timeout_s ?? 5,
      retrieval_mode: w.retrieval_mode || 'hybrid',
      api_key: '',
      clear_secret: false,
      api_key_masked: w.api_key_masked || '',
      api_key_saved: !!w.api_key_saved,
      configured: !!w.configured,
      last_test_status: w.last_test_status || 'unknown',
      last_test_message: w.last_test_message || '',
      last_tested_at: w.last_tested_at || null,
    }
  return { form, wk }
}

export function SettingsPage({ ctx }) {
  const defaults = useMemo(() => ({ tab: 'org' }), [])
  const [query, setQuery] = useQueryParams(defaults, ctx.route, '/settings')
  const tab = normalizeTab(query.tab || ctx.route.query.tab)
  const setTab = (id) => setQuery({ tab: id }, { resetPage: false })
  const configRes = useResource(() => api.config(), [ctx.pageNonce])
  // 首次渲染若已有配置（正常加载后重渲染 / 测试预置），直接同步初始化表单，避免空渲染；否则由下方 effect 在配置到达时初始化。
  const bootConfig = configRes.data || null
  const bootState = bootConfig ? buildConfigState(bootConfig) : null
  const [cfg, setCfg] = useState(bootConfig)
  const [form, setForm] = useState(() => (bootState ? bootState.form : null))
  const [wk, setWk] = useState(() => (bootState ? bootState.wk : null))
  const [saveBusy, setSaveBusy] = useState('')
  const [saveError, setSaveError] = useState(null)
  const [testBusy, setTestBusy] = useState('')
  const [testResult, setTestResult] = useState(null)
  const [testError, setTestError] = useState(null)
  const [usersTick, setUsersTick] = useState(0)
  const initedRef = useRef(false)

  const initFromConfig = useCallback((data) => {
    const built = buildConfigState(data)
    setForm(built.form)
    setWk(built.wk)
  }, [])

  useEffect(() => {
    if (configRes.data) {
      setCfg(configRes.data)
      initFromConfig(configRes.data)
      initedRef.current = true
    }
  }, [configRes.data, initFromConfig])

  const reloadConfig = () => {
    setSaveError(null)
    configRes.reload()
  }

  const setGroup = (group, key, value) => {
    setForm((f) => (f ? { ...f, [group]: { ...f[group], [key]: value } } : f))
  }
  const setWkField = (key, value) => {
    setWk((w) => ({ ...w, [key]: value }))
    if (key === 'api_key' && value) setWk((w) => ({ ...w, clear_secret: false }))
  }

  const handleSaved = (res, okMsg) => {
    if (res) {
      // 更新版本与连接器元数据，不覆盖其他分组尚未保存的编辑
      setCfg(res)
      const w = ((res.connectors || {}).weknora) || null
      if (w) {
        setWk((cur) => ({
          ...cur,
          api_key: '',
          clear_secret: false,
          api_key_masked: w.api_key_masked || '',
          api_key_saved: !!w.api_key_saved,
          base_url: cur && cur.base_url !== undefined ? cur.base_url : w.base_url || '',
          enabled: cur ? cur.enabled : w.enabled,
          kb_id: cur ? cur.kb_id : w.kb_id || '',
          mcp_endpoint: cur ? cur.mcp_endpoint : w.mcp_endpoint || '',
          top_k: cur ? cur.top_k : w.top_k,
          timeout_s: cur ? cur.timeout_s : w.timeout_s,
          retrieval_mode: cur ? cur.retrieval_mode : w.retrieval_mode,
          configured: !!w.configured,
          last_test_status: w.last_test_status || cur.last_test_status,
          last_test_message: w.last_test_message || cur.last_test_message,
          last_tested_at: w.last_tested_at || cur.last_tested_at,
        }))
      }
      if (ctx.reloadMe) ctx.reloadMe()
    }
    setSaveError(null)
    setSaveBusy('')
    setTestResult(null)
    ctx.toast('success', okMsg || `配置已保存${res && (res.version_no || res.version) ? `（v${res.version_no || res.version}）` : ''}；变更即时生效并已写入审计`)
  }

  const saveGroups = async (names, opts = {}) => {
    if (!form || !cfg || saveBusy) return
    // 客户端基础校验
    const errs = []
    if (names.includes('organization')) {
      if (!form.organization.tenant_name.trim()) errs.push('租户名称必填')
      if (!form.organization.timezone) errs.push('时区必填')
      if (!form.organization.locale.trim()) errs.push('语言/区域必填')
      if (!form.organization.units.trim()) errs.push('单位制必填')
    }
    if (names.includes('models')) {
      const t = Number(form.models.temperature)
      if (isNaN(t) || t < 0 || t > 2) errs.push('temperature 需在 0–2 之间')
      if (isNaN(Number(form.models.timeout_s)) || Number(form.models.timeout_s) < 0.1 || Number(form.models.timeout_s) > 600) errs.push('模型超时需在 0.1–600 秒之间')
      const r = Number(form.models.max_retries)
      if (isNaN(r) || r < 0 || r > 10) errs.push('模型最大重试需为 0–10 的整数')
      if (form.models.mode === 'llm' && !form.models.text_model.trim()) errs.push('模式为 LLM 增强时请填写文本模型名称（环境变量需已配置模型网关）')
    }
    if (names.includes('tools')) {
      if (isNaN(Number(form.tools.timeout_s)) || Number(form.tools.timeout_s) < 0.1 || Number(form.tools.timeout_s) > 600) errs.push('工具超时需在 0.1–600 秒之间')
      const r = Number(form.tools.max_retries)
      if (isNaN(r) || r < 0 || r > 10) errs.push('工具最大重试需为 0–10 的整数')
    }
    if (names.includes('notifications')) {
      if (form.notifications.email_enabled) {
        const recips = form.notifications.email_recipients.split(/[,，;；\s]+/).map((x) => x.trim()).filter(Boolean)
        if (!recips.length) errs.push('启用邮件通知时至少填写一个收件邮箱')
        const bad = recips.find((x) => !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(x))
        if (bad) errs.push(`收件邮箱格式不正确：${bad}`)
      }
      if (form.notifications.im_enabled && form.notifications.im_webhook && !/^https?:\/\/[^\s]+$/i.test(form.notifications.im_webhook.trim())) errs.push('IM Webhook 需为 http(s) URL')
      if (form.notifications.im_enabled && !form.notifications.im_webhook.trim()) errs.push('启用 IM 通知时请填写 Webhook 地址')
    }
    if (names.includes('security')) {
      const sec = form.security
      if (!(Number(sec.audit_retention_days) >= 1 && Number(sec.audit_retention_days) <= 3650)) errs.push('审计保留天数需为 1–3650')
      if (!(Number(sec.session_timeout_minutes) >= 5 && Number(sec.session_timeout_minutes) <= 10080)) errs.push('会话超时需为 5–10080 分钟')
      if (!(Number(sec.upload_max_mb) >= 1 && Number(sec.upload_max_mb) <= 1024)) errs.push('上传上限需为 1–1024 MB')
      if (!(Number(sec.import_sync_max_rows) >= 1 && Number(sec.import_sync_max_rows) <= 100000)) errs.push('导入同步行数阈值需为 1–100000')
      if (!(Number(sec.import_sync_max_bytes) >= 1)) errs.push('导入同步大小阈值需大于 0')
    }
    if (errs.length) {
      setSaveError({ _local: true, message: errs.join('；') })
      return
    }
    setSaveBusy(names.join(','))
    setSaveError(null)
    try {
      const groups = {}
      if (names.includes('organization')) {
        groups.organization = {
          tenant_name: form.organization.tenant_name.trim(),
          timezone: form.organization.timezone,
          locale: form.organization.locale.trim(),
          units: form.organization.units.trim(),
          report_footer: form.organization.report_footer || '',
          demo_banner: !!form.organization.demo_banner,
        }
      }
      if (names.includes('models')) {
        groups.models = {
          mode: form.models.mode,
          text_model: form.models.text_model.trim(),
          vision_model: form.models.vision_model.trim(),
          embedding_model: form.models.embedding_model.trim(),
          rerank_model: form.models.rerank_model.trim(),
          temperature: Number(form.models.temperature),
          timeout_s: Number(form.models.timeout_s),
          max_retries: Math.round(Number(form.models.max_retries)),
        }
      }
      if (names.includes('tools')) {
        groups.tools = {
          enabled: form.tools.enabled.filter((x) => TOOL_OPTIONS.some(([k]) => k === x) || x),
          timeout_s: Number(form.tools.timeout_s),
          max_retries: Math.round(Number(form.tools.max_retries)),
          budget_note: form.tools.budget_note || '',
        }
      }
      if (names.includes('notifications')) {
        groups.notifications = {
          in_app: !!form.notifications.in_app,
          email_enabled: !!form.notifications.email_enabled,
          email_recipients: form.notifications.email_recipients.split(/[,，;；\s]+/).map((x) => x.trim()).filter(Boolean),
          im_enabled: !!form.notifications.im_enabled,
          im_webhook: form.notifications.im_webhook.trim(),
          minimal_content: !!form.notifications.minimal_content,
        }
      }
      if (names.includes('security')) {
        groups.security = {
          audit_retention_days: Math.round(Number(form.security.audit_retention_days)),
          session_timeout_minutes: Math.round(Number(form.security.session_timeout_minutes)),
          upload_max_mb: Math.round(Number(form.security.upload_max_mb)),
          import_sync_max_rows: Math.round(Number(form.security.import_sync_max_rows)),
          import_sync_max_bytes: Math.round(Number(form.security.import_sync_max_bytes)),
        }
      }
      if (names.includes('approvals')) {
        groups.approvals = { ...form.approvals }
      }
      const res = await api.saveConfig({ groups, expected_version: cfg.version_no ?? cfg.version ?? 1 })
      handleSaved(res, opts.okMsg)
    } catch (e) {
      setSaveError(e)
      setSaveBusy('')
      if (e && e.status === 409) ctx.toast('warning', '配置已被他人更新，版本冲突；未写入任何变更')
      else ctx.toast('error', `保存配置失败：${errorText(e)}`, { error: e })
    }
  }

  const saveWeKnora = async () => {
    if (!wk || !cfg || saveBusy) return
    const errs = []
    if (wk.base_url && !/^https?:\/\/[^\s]+$/i.test(wk.base_url.trim())) errs.push('WeKnora 地址需为 http(s) URL')
    if (wk.mcp_endpoint && !/^https?:\/\/[^\s]+$/i.test(wk.mcp_endpoint.trim())) errs.push('MCP 端点需为 http(s) URL')
    if (!(Number(wk.top_k) >= 1 && Number(wk.top_k) <= 50)) errs.push('top_k 需为 1–50 的整数')
    if (!(Number(wk.timeout_s) >= 0.1 && Number(wk.timeout_s) <= 300)) errs.push('超时需在 0.1–300 秒之间')
    if (wk.enabled && !wk.base_url.trim()) errs.push('启用 WeKnora 时需填写服务地址 base_url')
    if (errs.length) {
      setSaveError({ _local: true, message: errs.join('；') })
      return
    }
    setSaveBusy('weknora')
    setSaveError(null)
    try {
      const payload = {
        enabled: !!wk.enabled,
        base_url: wk.base_url.trim(),
        kb_id: wk.kb_id.trim(),
        mcp_endpoint: wk.mcp_endpoint.trim(),
        top_k: Math.round(Number(wk.top_k)),
        timeout_s: Number(wk.timeout_s),
        retrieval_mode: wk.retrieval_mode,
      }
      if (wk.api_key.trim()) payload.api_key = wk.api_key.trim()
      if (wk.clear_secret) payload.clear_secret = true
      const res = await api.saveConfig({ connectors: { weknora: payload }, expected_version: cfg.version_no ?? cfg.version ?? 1 })
      handleSaved(res, `知识库连接配置已保存${res && (res.version_no || res.version) ? `（v${res.version_no || res.version}）` : ''}；密钥仅保存密文，不会回显明文`)
    } catch (e) {
      setSaveError(e)
      setSaveBusy('')
      if (e && e.status === 409) ctx.toast('warning', '配置已被他人更新，版本冲突；未写入任何变更')
      else ctx.toast('error', `保存连接配置失败：${errorText(e)}`, { error: e })
    }
  }

  const testConnector = async (kind) => {
    if (testBusy) return
    setTestBusy(kind)
    setTestError(null)
    setTestResult(null)
    try {
      const res = await api.testConnector({ kind })
      setTestResult({ kind, ...(res || {}) })
      ctx.toast(res && res.ok ? 'success' : 'warning', res && res.ok ? `连接测试通过：${kind}` : `连接测试未通过：${kind}（${(res && (res.message || res.status)) || '请查看原因'}）`)
    } catch (e) {
      setTestError(e)
      ctx.toast('error', `连接测试失败：${errorText(e)}`, { error: e })
    } finally {
      setTestBusy('')
    }
  }

  if (configRes.loading && !cfg) {
    return (
      <Fragment>
        <PageHeader eyebrow="系统配置" title="系统配置" description="仅平台管理员可见；密钥只显示掩码，保存生成配置版本并写审计。" />
        <Card>
          <LoadingBlock label="正在加载系统配置" rows={6} />
        </Card>
      </Fragment>
    )
  }
  if (configRes.error && !cfg) {
    return (
      <Fragment>
        <PageHeader eyebrow="系统配置" title="系统配置" description="仅平台管理员可见。" />
        <ErrorState error={configRes.error} title="系统配置加载失败" onRetry={configRes.reload} />
      </Fragment>
    )
  }
  if (!cfg || !form || !wk) return null

  const version = cfg.version_no ?? cfg.version ?? 1
  const groupLabel = (id) => (TABS.find((t) => t.id === id) || {}).label || id
  const need = () => {
    if (tab === 'org') return saveGroups(['organization', 'security'])
    if (tab === 'models') return saveGroups(['models', 'tools'])
    return undefined
  }

  return (
    <Fragment>
      <PageHeader
        eyebrow="系统配置"
        title="系统配置"
        description="配置当前租户的组织、安全、用户与角色、知识库连接、模型与工具、定时任务与通知审批；密钥仅以掩码展示。"
        actions={
          <Fragment>
            <Badge tone="neutral" icon="layers">
              配置版本 v{version}
            </Badge>
            <Button icon="refresh" loading={configRes.loading} onClick={reloadConfig}>
              重新加载配置
            </Button>
          </Fragment>
        }
      />
      <div style={{ marginBottom: 12 }}>
        <div className="xs-small xs-muted">
          最近保存：{cfg.updated_at ? fmtDateTime(cfg.updated_at) : '—'}
          {cfg.updated_by ? ` · 操作人 ${cfg.updated_by}` : ''}。保存时携带 expected_version；如配置已被他人更新会返回 409，不会覆盖他人变更。
        </div>
      </div>
      <Tabs tabs={TABS} active={tab} onChange={setTab} label="系统配置分组" />

      {saveError && saveError._local ? (
        <div style={{ marginBottom: 12 }}>
          <Notice tone="warning">{saveError.message}</Notice>
        </div>
      ) : null}

      {tab === 'org' ? (
        <div className="xs-stack">
          <Card title="组织与显示" subtitle="组织名称用于页面、报告与审计标识；时区/区域影响日期展示与调度解释。">
            <div className="xs-form-grid">
              <Field label="租户/组织名称" htmlFor="xs-set-tenant" required className="xs-field--full">
                <Input id="xs-set-tenant" value={form.organization.tenant_name} onChange={(e) => setGroup('organization', 'tenant_name', e.target.value)} placeholder="例如：小塑 AI 演示租户" />
              </Field>
              <Field label="时区" htmlFor="xs-set-tz" required hint="IANA 时区名，如 Asia/Shanghai">
                <Select id="xs-set-tz" value={form.organization.timezone} onChange={(e) => setGroup('organization', 'timezone', e.target.value)}>
                  {Array.from(new Set([...TZ_OPTIONS, form.organization.timezone].filter(Boolean))).map((tz) => (
                    <option key={tz} value={tz}>
                      {tz}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="语言 / 区域" htmlFor="xs-set-locale" required>
                <Select id="xs-set-locale" value={form.organization.locale} onChange={(e) => setGroup('organization', 'locale', e.target.value)}>
                  {Array.from(new Set(['zh-CN', 'en-US', form.organization.locale].filter(Boolean))).map((l) => (
                    <option key={l} value={l}>
                      {l}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="单位制" htmlFor="xs-set-units" required hint="展示单位偏好；物性校验仍按受控单位字典换算">
                <Select id="xs-set-units" value={form.organization.units} onChange={(e) => setGroup('organization', 'units', e.target.value)}>
                  {Array.from(new Set(['SI', 'metric', 'imperial', form.organization.units].filter(Boolean))).map((u) => (
                    <option key={u} value={u}>
                      {u}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="报告页脚 / 免责声明" htmlFor="xs-set-footer" className="xs-field--full" hint="出现在 HTML 报告页脚；不得写“可量产保证”等误导性承诺">
                <Input id="xs-set-footer" value={form.organization.report_footer} onChange={(e) => setGroup('organization', 'report_footer', e.target.value)} maxLength={500} />
              </Field>
            </div>
            <div>
              <Switch id="xs-set-demo-banner" checked={!!form.organization.demo_banner} onChange={(v) => setGroup('organization', 'demo_banner', v)} label="始终展示演示数据声明（演示数据 · 非生产配方）" />
              <div className="xs-small xs-muted">演示数据声明同时出现在页头标识与页脚；正式环境可关闭横幅，但报告中的演示声明仍按数据来源展示。</div>
            </div>
          </Card>

          <Card title="安全与导入阈值" subtitle="上传/导入限制与保留策略；改动影响所有用户与导入任务的分流阈值。">
            <div className="xs-form-grid">
              <Field label="审计保留天数" htmlFor="xs-set-retention" hint="1–3650 天；删除/归档策略由运维执行">
                <Input id="xs-set-retention" type="number" min="1" max="3650" value={form.security.audit_retention_days} onChange={(e) => setGroup('security', 'audit_retention_days', e.target.value)} />
              </Field>
              <Field label="会话超时（分钟）" htmlFor="xs-set-session" hint="5–10080 分钟；生产接入 OIDC 后生效">
                <Input id="xs-set-session" type="number" min="5" max="10080" value={form.security.session_timeout_minutes} onChange={(e) => setGroup('security', 'session_timeout_minutes', e.target.value)} />
              </Field>
              <Field label="单文件上传上限（MB）" htmlFor="xs-set-upload" hint="1–1024；知识、附件与导入文件共用">
                <Input id="xs-set-upload" type="number" min="1" max="1024" value={form.security.upload_max_mb} onChange={(e) => setGroup('security', 'upload_max_mb', e.target.value)} />
              </Field>
              <Field label="导入同步阈值（行数）" htmlFor="xs-set-syncrows" hint="超过即自动转异步任务（当前默认 500 行）">
                <Input id="xs-set-syncrows" type="number" min="1" max="100000" value={form.security.import_sync_max_rows} onChange={(e) => setGroup('security', 'import_sync_max_rows', e.target.value)} />
              </Field>
              <Field label="导入同步阈值（MB）" htmlFor="xs-set-syncmb" hint="按字节保存；显示为 MB（1 MB = 1048576 字节）">
                <Input
                  id="xs-set-syncmb"
                  type="number"
                  min="0.1"
                  step="0.5"
                  value={Number((Number(form.security.import_sync_max_bytes) || 0) / 1048576).toFixed(1)}
                  onChange={(e) => {
                    const mb = Number(e.target.value)
                    setGroup('security', 'import_sync_max_bytes', isNaN(mb) ? 0 : Math.round(mb * 1048576))
                  }}
                />
              </Field>
              <Field label="阈值说明" htmlFor="xs-set-threshold-note">
                <Input id="xs-set-threshold-note" disabled value={`行数 ≤ ${form.security.import_sync_max_rows} 且大小 ≤ ${fmtBytes(Math.round(Number(form.security.import_sync_max_bytes) || 0))} 时同步执行`} />
              </Field>
            </div>
            <SaveRow busy={saveBusy === 'organization,security'} error={saveError} onSave={() => saveGroups(['organization', 'security'])} onReload={reloadConfig} note="保存分组：组织与显示、安全与导入阈值。" />
          </Card>
        </div>
      ) : null}

      {tab === 'users' ? <UsersTab ctx={ctx} reloadTick={usersTick} /> : null}

      {tab === 'knowledge' ? (
        <div className="xs-stack">
          <Card
            title="WeKnora / MCP 连接"
            subtitle="密钥仅保存在服务端密文；页面只显示掩码与“已保存”。连接失败/不可用时保留旧有效配置并显式降级为本地证据。"
          >
            <div className="xs-stack xs-stack--sm">
              <Notice tone="warning" title="密钥安全">
                已保存密钥：{wk.api_key_saved ? <span className="xs-mono">{wk.api_key_masked || '••••••••'}</span> : '未保存'}。{wk.api_key_saved ? '页面不提供“查看明文”；此处只展示掩码。' : '未设置 API Key；如 WeKnora 需要认证请填写。'}
                {wk.last_tested_at ? ` 最近测试：${wk.last_test_status} · ${fmtDateTime(wk.last_tested_at)}` : ''}
              </Notice>
              <div className="xs-form-grid">
                <Field label="连接地址（base_url）" htmlFor="xs-wk-url" hint="仅服务端适配器访问；前端不直连。留空并保存=清除地址（自动降级本地证据）">
                  <Input id="xs-wk-url" value={wk.base_url} onChange={(e) => setWkField('base_url', e.target.value)} placeholder="https://weknora.example.com" inputMode="url" />
                </Field>
                <Field label="知识库 ID（kb_id）" htmlFor="xs-wk-kb">
                  <Input id="xs-wk-kb" value={wk.kb_id} onChange={(e) => setWkField('kb_id', e.target.value)} placeholder="WeKnora 知识库标识" />
                </Field>
                <Field label="API Key（写入后仅显示掩码）" htmlFor="xs-wk-key" hint="留空表示保持已保存密钥不变；不会回显明文，也不会写入浏览器缓存">
                  <Input id="xs-wk-key" type="password" autoComplete="new-password" value={wk.api_key} onChange={(e) => setWkField('api_key', e.target.value)} placeholder={wk.api_key_saved ? '已保存（••••••••），留空保持不变' : '尚未保存密钥'} />
                </Field>
                <Field label="MCP 端点（可选，只读工具白名单）" htmlFor="xs-wk-mcp" hint="仅允许只读检索/文档读取工具；认证仅服务端">
                  <Input id="xs-wk-mcp" value={wk.mcp_endpoint} onChange={(e) => setWkField('mcp_endpoint', e.target.value)} placeholder="https://weknora.example.com/mcp" inputMode="url" />
                </Field>
                <Field label="检索 Top-K" htmlFor="xs-wk-topk" hint="1–50；合并本地/远端后截断">
                  <Input id="xs-wk-topk" type="number" min="1" max="50" value={wk.top_k} onChange={(e) => setWkField('top_k', e.target.value)} />
                </Field>
                <Field label="超时（秒）" htmlFor="xs-wk-timeout" hint="0.1–300 秒；超时/失败自动降级本地证据">
                  <Input id="xs-wk-timeout" type="number" min="0.1" max="300" step="0.5" value={wk.timeout_s} onChange={(e) => setWkField('timeout_s', e.target.value)} />
                </Field>
                <Field label="检索模式" htmlFor="xs-wk-mode" hint="hybrid 混合 / vector 向量 / keyword 关键词；含本地与远端合并/降级">
                  <Select id="xs-wk-mode" value={wk.retrieval_mode} onChange={(e) => setWkField('retrieval_mode', e.target.value)}>
                    <option value="hybrid">hybrid（混合）</option>
                    <option value="vector">vector（向量）</option>
                    <option value="keyword">keyword（关键词）</option>
                  </Select>
                </Field>
                <Field label="启用 / 清除密钥" htmlFor="xs-wk-enabled">
                  <div className="xs-col xs-col--tight">
                    <Switch id="xs-wk-enabled" checked={!!wk.enabled} onChange={(v) => setWkField('enabled', v)} label="启用 WeKnora 连接（停用即本地证据）" />
                    <Checkbox
                      id="xs-wk-clear"
                      checked={!!wk.clear_secret}
                      disabled={!!wk.api_key}
                      onChange={(v) => setWkField('clear_secret', v)}
                      label="清除已保存的 API Key"
                      hint={wk.api_key ? '已填写新 Key，不能同时清除；保存后将替换为新 Key' : '勾选后保存会清除服务端密文；不会影响其他配置'}
                    />
                  </div>
                </Field>
              </div>
              <div className="xs-row">
                <Button variant="primary" icon="check" loading={saveBusy === 'weknora'} disabled={!!saveBusy} onClick={saveWeKnora}>
                  保存连接配置
                </Button>
                <Button icon="bolt" loading={testBusy === 'weknora'} disabled={!!testBusy} onClick={() => testConnector('weknora')}>
                  测试 WeKnora 连接
                </Button>
                <span className="xs-small xs-muted">测试使用<strong>已保存</strong>配置，不保存表单；修改后请先保存再测试。失败不会覆盖旧有效配置。</span>
              </div>
              {saveError && saveError._local ? <Notice tone="warning">{saveError.message}</Notice> : null}
              {saveError && !saveError._local ? (
                <Notice tone={saveError.status === 409 ? 'warning' : 'danger'} title={saveError.status === 409 ? '配置版本冲突，未写入任何变更' : '保存失败'} action={saveError.status === 409 ? <Button size="sm" icon="refresh" onClick={reloadConfig}>重新加载最新配置</Button> : null}>
                  {errorText(saveError)}
                  {errorMeta(saveError) ? <div className="xs-small xs-mono" style={{ marginTop: 4 }}>{errorMeta(saveError)}</div> : null}
                </Notice>
              ) : null}
              {testError ? (
                <ErrorState error={testError} title="连接测试请求失败" compact onRetry={() => testConnector('weknora')} />
              ) : null}
              {testResult && testResult.kind === 'weknora' ? (
                <Notice
                  tone={testResult.ok ? 'success' : 'warning'}
                  title={
                    <span className="xs-row xs-row--tight">
                      <span>WeKnora 连接测试结果</span>
                      <Badge tone={testResult.ok ? 'success' : 'warning'}>{testResult.status || (testResult.ok ? 'ok' : 'failed')}</Badge>
                      {testResult.reachable !== undefined ? <Badge tone={testResult.reachable ? 'success' : 'danger'}>可达 {testResult.reachable ? '是' : '否'}</Badge> : null}
                      {testResult.authenticated !== undefined ? <Badge tone={testResult.authenticated ? 'success' : 'warning'}>认证 {testResult.authenticated ? '成功' : '失败/未提供'}</Badge> : null}
                    </span>
                  }
                  onClose={() => setTestResult(null)}
                >
                  <div>{testResult.message || '—'}</div>
                  {testResult.details ? <div className="xs-small xs-mono" style={{ marginTop: 4 }}>{JSON.stringify(testResult.details)}</div> : null}
                  <div className="xs-small xs-muted" style={{ marginTop: 4 }}>测试结果不包含密钥；失败时会保留旧有效配置并在检索时显式降级。</div>
                </Notice>
              ) : null}
            </div>
          </Card>

          <Card title="其他连接器（只读环境变量配置）" subtitle="模型网关与外部检索由部署环境变量提供；此处只能测试连通性，不能在前端写入密钥。">
            <div className="xs-col xs-col--tight">
              {[
                ['model_gateway', '模型网关', (cfg.connectors || {}).model_gateway || {}],
                ['external_search', '外部检索（R3）', (cfg.connectors || {}).external_search || {}],
              ].map(([k, label, c]) => (
                <div className="xs-row xs-row--between" key={k} style={{ border: '1px solid var(--xs-color-border-subtle)', borderRadius: 'var(--xs-radius-md)', padding: '10px 12px' }}>
                  <div className="xs-grow">
                    <div className="xs-strong">
                      {label} <Badge tone={c.configured ? 'success' : 'neutral'}>{c.configured ? '已配置' : '未配置'}</Badge>
                      {c.api_key_saved ? <span className="xs-tag xs-mono">{c.api_key_masked || '••••••••'}</span> : null}
                    </div>
                    <div className="xs-small xs-muted">{c.base_url || '—'}{c.model ? ` · 模型 ${c.model}` : ''}{c.note ? ` · ${c.note}` : ''}</div>
                  </div>
                  <Button size="sm" icon="bolt" loading={testBusy === k} disabled={!!testBusy} onClick={() => testConnector(k)}>
                    测试连接
                  </Button>
                </div>
              ))}
            </div>
            {testResult && testResult.kind !== 'weknora' ? (
              <div style={{ marginTop: 10 }}>
                <Notice tone={testResult.ok ? 'success' : 'warning'} title={`${testResult.kind === 'model_gateway' ? '模型网关' : '外部检索'}测试：${testResult.status || (testResult.ok ? 'ok' : 'failed')}`} onClose={() => setTestResult(null)}>
                  {testResult.message || '—'}
                </Notice>
              </div>
            ) : null}
            <div className="xs-small xs-muted" style={{ marginTop: 8 }}>
              WeKnora 未配置/连接失败时：检索显式降级为本地已发布证据（engine=local、degraded=true 并附原因）；R1/R2 结构化匹配不中断。
            </div>
          </Card>
        </div>
      ) : null}

      {tab === 'models' ? (
        <div className="xs-stack">
          <Card title="模型模式与路由" subtitle="未配置模型网关时使用受引导的确定性生成；LLM 失败/超时会回落引导式，不伪造证据或数值。">
            {(() => {
              const mg = ((cfg.connectors || {}).model_gateway) || {}
              return (
                <div style={{ marginBottom: 12 }}>
                  <Notice tone={mg.configured ? 'info' : 'warning'} title={mg.configured ? '模型网关已配置（环境变量）' : '模型网关未配置'}>
                    {mg.configured ? `网关地址 ${mg.base_url}${mg.model ? ` · 默认模型 ${mg.model}` : ''}；密钥掩码 ${mg.api_key_saved ? mg.api_key_masked || '••••••••' : '未提供'}。` : '未配置模型网关时使用受引导的确定性生成（mode=guided）；可选择“LLM 增强”但不会伪造模型结论，实际调用失败将回落引导式并标注 degraded。'}
                    <div style={{ marginTop: 4 }}>模型网关与 API Key 由部署环境变量配置；本页仅保存模式/模型名/参数。</div>
                  </Notice>
                </div>
              )
            })()}
            <div className="xs-form-grid">
              <Field label="生成模式" htmlFor="xs-set-mode" hint="guided：受引导确定性生成；llm：在网关已配置时启用 LLM 增强（失败回落 guided）">
                <Select id="xs-set-mode" value={form.models.mode} onChange={(e) => setGroup('models', 'mode', e.target.value)}>
                  <option value="guided">guided · 受引导确定性生成（默认）</option>
                  <option value="llm">llm · LLM 增强（需环境变量配置网关）</option>
                </Select>
              </Field>
              <Field label="文本模型" htmlFor="xs-set-textmodel" hint="LLM 增强时使用；guided 模式可留空">
                <Input id="xs-set-textmodel" value={form.models.text_model} onChange={(e) => setGroup('models', 'text_model', e.target.value)} placeholder="例如 deepseek-chat" />
              </Field>
              <Field label="视觉模型（图片理解，可选）" htmlFor="xs-set-visionmodel">
                <Input id="xs-set-visionmodel" value={form.models.vision_model} onChange={(e) => setGroup('models', 'vision_model', e.target.value)} placeholder="用于截图/图片字段提取（需网关支持）" />
              </Field>
              <Field label="Embedding 模型（可选）" htmlFor="xs-set-embmodel">
                <Input id="xs-set-embmodel" value={form.models.embedding_model} onChange={(e) => setGroup('models', 'embedding_model', e.target.value)} placeholder="检索向量化（本地检索不依赖）" />
              </Field>
              <Field label="Rerank 模型（可选）" htmlFor="xs-set-rerankmodel">
                <Input id="xs-set-rerankmodel" value={form.models.rerank_model} onChange={(e) => setGroup('models', 'rerank_model', e.target.value)} placeholder="召回重排（可选）" />
              </Field>
              <Field label="温度（0–2）" htmlFor="xs-set-temp">
                <Input id="xs-set-temp" type="number" min="0" max="2" step="0.1" value={form.models.temperature} onChange={(e) => setGroup('models', 'temperature', e.target.value)} />
              </Field>
              <Field label="模型超时（秒）" htmlFor="xs-set-mtimeout" hint="0.1–600 秒；超时后有限重试并回落引导式">
                <Input id="xs-set-mtimeout" type="number" min="0.1" max="600" step="1" value={form.models.timeout_s} onChange={(e) => setGroup('models', 'timeout_s', e.target.value)} />
              </Field>
              <Field label="最大重试次数" htmlFor="xs-set-mretry" hint="0–10 次">
                <Input id="xs-set-mretry" type="number" min="0" max="10" value={form.models.max_retries} onChange={(e) => setGroup('models', 'max_retries', e.target.value)} />
              </Field>
            </div>
            {form.models.note ? <div className="xs-small xs-muted" style={{ marginBottom: 8 }}>系统说明：{form.models.note}</div> : null}
          </Card>

          <Card title="工具与运行约束" subtitle="确定性安全校验不可关闭；工具调用写运行账本。可启停辅助工具并设置超时/重试预算。">
            <div className="xs-col xs-col--tight" style={{ marginBottom: 12 }}>
              {TOOL_OPTIONS.map(([key, label]) => {
                const checked = form.tools.enabled.includes(key)
                return (
                  <Checkbox
                    key={key}
                    id={`xs-tool-${key}`}
                    checked={checked}
                    onChange={(v) => setGroup('tools', 'enabled', v ? Array.from(new Set([...form.tools.enabled, key])) : form.tools.enabled.filter((x) => x !== key))}
                    label={label}
                    hint=""
                  />
                )
              })}
              {form.tools.enabled.filter((x) => !TOOL_OPTIONS.some(([k]) => k === x)).map((x) => (
                <span className="xs-tag" key={x}>
                  额外工具：{x}
                </span>
              ))}
            </div>
            <div className="xs-form-grid">
              <Field label="工具超时（秒）" htmlFor="xs-set-ttimeout" hint="0.1–600 秒">
                <Input id="xs-set-ttimeout" type="number" min="0.1" max="600" step="1" value={form.tools.timeout_s} onChange={(e) => setGroup('tools', 'timeout_s', e.target.value)} />
              </Field>
              <Field label="工具最大重试" htmlFor="xs-set-tretry" hint="0–10 次">
                <Input id="xs-set-tretry" type="number" min="0" max="10" value={form.tools.max_retries} onChange={(e) => setGroup('tools', 'max_retries', e.target.value)} />
              </Field>
              <Field label="预算/边界说明" htmlFor="xs-set-toolsnote" className="xs-field--full" hint="仅说明性文本，记录在配置版本中">
                <Input id="xs-set-toolsnote" value={form.tools.budget_note} onChange={(e) => setGroup('tools', 'budget_note', e.target.value)} />
              </Field>
            </div>
            <SaveRow busy={saveBusy === 'models,tools'} error={saveError} onSave={() => saveGroups(['models', 'tools'])} onReload={reloadConfig} note="保存分组：模型模式与路由、工具与运行约束。" />
          </Card>
        </div>
      ) : null}

      {tab === 'schedules' ? <SchedulesTab ctx={ctx} onChanged={() => setUsersTick((n) => n + 1)} /> : null}

      {tab === 'governance' ? (
        <div className="xs-stack">
          <Card title="通知设置" subtitle="当前环境默认仅站内通知；邮件/IM 为可选适配，未接入时不会发送外部消息，通知正文最小化且不含敏感配方/密钥。">
            <div className="xs-stack xs-stack--sm">
              <div className="xs-col xs-col--tight">
                <Switch id="xs-notif-inapp" checked={!!form.notifications.in_app} onChange={(v) => setGroup('notifications', 'in_app', v)} label="站内通知（默认开启；待审/复核/驳回/到期/同步失败/导入完成或失败等）" />
                <Switch id="xs-notif-min" checked={!!form.notifications.minimal_content} onChange={(v) => setGroup('notifications', 'minimal_content', v)} label="正文最小化（不包含敏感配方/密钥/客户隐私，仅摘要与链接）" />
              </div>
              <div className="xs-form-grid">
                <Field label="邮件通知" htmlFor="xs-notif-email">
                  <Switch id="xs-notif-email" checked={!!form.notifications.email_enabled} onChange={(v) => setGroup('notifications', 'email_enabled', v)} label="启用邮件通知（可选适配）" />
                </Field>
                <Field label="邮件收件人（逗号分隔）" htmlFor="xs-notif-recips" hint="启用邮件通知时必填；每项为合法邮箱">
                  <Input id="xs-notif-recips" value={form.notifications.email_recipients} disabled={!form.notifications.email_enabled} onChange={(e) => setGroup('notifications', 'email_recipients', e.target.value)} placeholder="ops@example.com, pm@example.com" />
                </Field>
                <Field label="IM 通知" htmlFor="xs-notif-im">
                  <Switch id="xs-notif-im" checked={!!form.notifications.im_enabled} onChange={(v) => setGroup('notifications', 'im_enabled', v)} label="启用 IM Webhook（可选适配）" />
                </Field>
                <Field label="IM Webhook 地址" htmlFor="xs-notif-webhook" hint="仅 http(s)；启用时必填。未接入会降级为站内并留日志">
                  <Input id="xs-notif-webhook" value={form.notifications.im_webhook} disabled={!form.notifications.im_enabled} onChange={(e) => setGroup('notifications', 'im_webhook', e.target.value)} placeholder="https://im.example.com/hook/…" />
                </Field>
              </div>
              <Notice tone="info">当前环境默认仅站内通知。邮件/IM 适配未接入时会降级为站内通知并保留日志，不会假装已发送；通知列表在右上角铃铛查看。</Notice>
              <SaveRow busy={saveBusy === 'notifications'} error={saveError} onSave={() => saveGroups(['notifications'])} onReload={reloadConfig} note="保存分组：通知设置。" />
            </div>
          </Card>

          <Card title="审批与门禁" subtitle="G0 基线、G1 方向确认、G2 工程复核/封存与双人审核门禁；关键变更写审计。">
            <div className="xs-col xs-col--tight" style={{ marginBottom: 10 }}>
              <Switch id="xs-app-g0" checked={!!form.approvals.g0_required} onChange={(v) => setGroup('approvals', 'g0_required', v)} label="启用 G0 基准确认门禁（建议保持开启；关闭后仍只允许有权限角色执行）" />
              <Switch id="xs-app-g1" checked={!!form.approvals.g1_required} onChange={(v) => setGroup('approvals', 'g1_required', v)} label="启用 G1 方向确认门禁（不影响历史审批记录）" />
              <Switch id="xs-app-g2" checked={!!form.approvals.g2_required} onChange={(v) => setGroup('approvals', 'g2_required', v)} label="启用 G2 工程复核/封存门禁" />
              <Switch id="xs-app-risk-k" checked={!!form.approvals.two_person_high_risk_knowledge} onChange={(v) => setGroup('approvals', 'two_person_high_risk_knowledge', v)} label="高风险知识双人审核（审核人 ≠ 上传人）" />
              <Switch id="xs-app-risk-m" checked={!!form.approvals.two_person_master_data} onChange={(v) => setGroup('approvals', 'two_person_master_data', v)} label="主数据双人审核（审核/发布人 ≠ 创建人）" />
            </div>
            <Notice tone="warning">G0/G1/G2 授权动作仅由人类 UI 触发并由服务端强制校验；Agent/工具不能代替人工批准。关闭门禁会降低流程约束并写审计，请谨慎操作。</Notice>
            <div style={{ marginTop: 10 }}>
              <SaveRow busy={saveBusy === 'approvals'} error={saveError} onSave={() => saveGroups(['approvals'])} onReload={reloadConfig} note="保存分组：审批与门禁。" />
            </div>
          </Card>

          <AuditSection ctx={ctx} />
        </div>
      ) : null}
    </Fragment>
  )
}

export default SettingsPage
