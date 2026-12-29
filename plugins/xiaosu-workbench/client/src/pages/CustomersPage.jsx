// 客户管理：列表（含右侧录入助手）、新增页（含删选校验/本地草稿/重复信用代码）、详情页（联系人/跟进抽屉、历史需求、合并/转移/归档）。
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { h, Fragment } from '../jsx.js'
import { api, apiUrl, errorText, errorMeta, genKey } from '../api.js'
import { Icon } from '../icons.jsx'
import {
  ActionsMenu,
  Badge,
  Button,
  Card,
  Checkbox,
  ConfirmDialog,
  DetailList,
  Drawer,
  EmptyState,
  ErrorState,
  Field,
  Input,
  LoadingBlock,
  Notice,
  PageHeader,
  Pagination,
  Pill,
  Progress,
  Select,
  Skeleton,
  StatusBadge,
  TableWrap,
  Textarea,
  Th,
  cx,
} from '../ui.jsx'
import {
  REQ_STATUS,
  ROLE_LABELS,
  buildQueryString,
  fmtBytes,
  fmtDate,
  fmtDateTime,
  fmtRelative,
  labelOf,
  listOf,
  navigateTo,
  totalOf,
  useQueryParams,
  useResource,
  useMedia,
} from '../util.js'

const CUSTOMER_STATUS = {
  active: { label: '活跃', tone: 'success' },
  draft: { label: '草稿', tone: 'neutral' },
  archived: { label: '已归档', tone: 'neutral' },
  merged: { label: '已合并', tone: 'neutral' },
}

const FOLLOWUP_STATUS = {
  recorded: { label: '已记录', tone: 'neutral' },
  pending: { label: '待跟进', tone: 'warning' },
  done: { label: '已完成', tone: 'success' },
}

const CHANNELS = [
  ['phone', '电话'],
  ['wechat', '微信'],
  ['email', '邮件'],
  ['meeting', '会议'],
  ['visit', '拜访'],
  ['onsite', '现场'],
  ['other', '其他'],
]

const CHANNEL_LABELS = Object.fromEntries(CHANNELS)

const CONF_TONE = { high: 'success', medium: 'warning', low: 'danger' }
const CONF_LABEL = { high: '高置信', medium: '中置信', low: '低置信' }
const INTAKE_FIELD_LABELS = {
  name: '客户名称',
  uscc: '统一社会信用代码',
  contact_name: '联系人',
  phone: '联系电话',
  email: '邮箱',
  address: '地址',
  industry: '行业',
  region: '地区',
  role: '职位',
}

const PENDING_INTENT_KEY = 'xiaosu.customerDraft'
const FORM_DRAFT_KEY = 'xiaosu.customerFormDraft'

function readLS(key, fallback) {
  try {
    const raw = window.localStorage.getItem(key)
    return raw ? JSON.parse(raw) : fallback
  } catch (e) {
    return fallback
  }
}
function writeLS(key, value) {
  try {
    if (value === null || value === undefined) window.localStorage.removeItem(key)
    else window.localStorage.setItem(key, JSON.stringify(value))
  } catch (e) {
    /* ignore quota / privacy mode */
  }
}

function toLocalInput(iso) {
  if (!iso) return ''
  const d = new Date(iso)
  if (isNaN(d.getTime())) return ''
  const p = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`
}
function fromLocalInput(v) {
  if (!v) return null
  const d = new Date(v)
  if (isNaN(d.getTime())) return null
  return d.toISOString()
}

async function mapLimit(items, limit, fn) {
  const out = new Array(items.length)
  let cursor = 0
  const workers = Array.from({ length: Math.min(limit, items.length) }, async () => {
    while (cursor < items.length) {
      const idx = cursor
      cursor += 1
      try {
        // eslint-disable-next-line no-await-in-loop
        out[idx] = await fn(items[idx], idx)
      } catch (e) {
        out[idx] = null
      }
    }
  })
  await Promise.all(workers)
  return out
}

// ---------------- 录入助手 ----------------

function IntakeAssistant({ ctx, onClose }) {
  const [text, setText] = useState('')
  const [files, setFiles] = useState([])
  const [busy, setBusy] = useState(false)
  const [progress, setProgress] = useState(0)
  const [error, setError] = useState(null)
  const [result, setResult] = useState(null)
  const [drag, setDrag] = useState(false)
  const inputRef = useRef(null)
  const canWrite = ctx.can('customers.write')

  const addFiles = (list) => {
    const arr = Array.from(list || []).filter(Boolean)
    if (!arr.length) return
    const ok = []
    const rejected = []
    arr.forEach((f) => {
      const ext = (f.name.split('.').pop() || '').toLowerCase()
      if (['jpg', 'jpeg', 'png', 'webp', 'txt', 'csv', 'pdf', 'docx', 'xlsx', 'xls'].includes(ext)) ok.push(f)
      else rejected.push(f.name)
    })
    setFiles((prev) => [...prev, ...ok].slice(0, 10))
    if (rejected.length) setError({ _local: true, message: `不支持的文件类型：${rejected.join('、')}；支持 jpg/png/webp、txt/csv、pdf/docx/xlsx/xls` })
    else if (ok.length) setError(null)
  }

  const submit = async () => {
    if (busy) return
    if (!text.trim() && !files.length) {
      setError({ _local: true, message: '请粘贴聊天记录/名片文字，或上传截图/文件' })
      return
    }
    setBusy(true)
    setError(null)
    setProgress(0)
    try {
      const res = await api.customerDraft({ text: text.trim() }, files, (p) => setProgress(p))
      setResult(res || {})
    } catch (e) {
      setError(e)
    } finally {
      setBusy(false)
      setProgress(0)
    }
  }

  const openPrefill = () => {
    if (!result) return
    const fields = result.fields || {}
    const preview = result.preview || {}
    const val = (k) => {
      const f = fields[k]
      if (f && typeof f === 'object') return f.value || ''
      return f || ''
    }
    const contactName = val('contact_name')
    const phone = val('phone')
    const email = val('email')
    let contacts = Array.isArray(preview.contacts) ? preview.contacts.filter(Boolean) : []
    if (!contacts.length && (contactName || phone || email)) {
      contacts = [{ name: contactName, role: '', phone, email, is_primary: true }]
    }
    contacts = contacts.map((c, i) => ({ name: c.name || '', role: c.role || '', phone: c.phone || '', email: c.email || '', is_primary: i === 0 }))
    const address = val('address') || preview.address || ''
    const prefill = {
      name: val('name') || preview.name || '',
      uscc: val('uscc') || preview.uscc || '',
      industry: val('industry') || preview.industry || '',
      region: val('region') || preview.region || '',
      address,
      owner_id: ctx.me ? ctx.me.id : '',
      source: '录入助手',
      notes: address ? `地址：${address}` : '',
      contacts,
    }
    writeLS(PENDING_INTENT_KEY, {
      prefill,
      draft_id: result.draft_id || '',
      missing_fields: result.missing_fields || [],
      savedAt: new Date().toISOString(),
    })
    if (onClose) onClose()
    navigateTo('/customers/new')
  }

  if (!canWrite) {
    return (
      <div className="xs-assistant">
        <Notice tone="warning" title="当前角色无客户录入权限">
          录入助手会生成待确认的客户草稿，需要客户写权限（销售/管理员）。当前账号可以浏览客户与详情；如需录入请联系有权限的同事。
        </Notice>
        {onClose ? <Button onClick={onClose}>关闭</Button> : null}
      </div>
    )
  }

  const fields = result ? Object.keys(result.fields || {}) : []
  const conflicts = (result && result.conflicts) || []
  const missing = (result && result.missing_fields) || []
  const warnings = (result && result.warnings) || []
  const attachments = (result && result.attachments) || []

  return (
    <div className="xs-assistant">
      <div className="xs-aside__desc">
        粘贴聊天记录/名片文字，或上传截图、文本、PDF 等。助手只生成<strong>待确认草稿</strong>，不会直接写入客户档案；请核对后再创建。
      </div>
      <label className="xs-sr-only" htmlFor="xs-intake-text">
        客户录入文字
      </label>
      <Textarea
        id="xs-intake-text"
        rows={5}
        value={text}
        disabled={busy}
        placeholder="例如：客户是宁波华翔电子股份有限公司，统一社会信用代码 91330200XXXXXXXXXX，联系人王工 13800001234，做汽车内饰件……"
        onChange={(e) => setText(e.target.value)}
        onPaste={(e) => {
          const items = (e.clipboardData && e.clipboardData.files) || []
          if (items && items.length) addFiles(items)
        }}
      />
      <div
        className={cx('xs-dropzone', drag ? 'is-drag' : '')}
        role="button"
        tabIndex={0}
        onClick={() => inputRef.current && inputRef.current.click()}
        onKeyDown={(e) => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault()
            inputRef.current && inputRef.current.click()
          }
        }}
        onDragOver={(e) => {
          e.preventDefault()
          setDrag(true)
        }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => {
          e.preventDefault()
          setDrag(false)
          addFiles(e.dataTransfer && e.dataTransfer.files)
        }}
      >
        <input
          ref={inputRef}
          type="file"
          multiple
          accept=".jpg,.jpeg,.png,.webp,.txt,.csv,.pdf,.docx,.xlsx,.xls"
          onClick={(e) => e.stopPropagation()}
          onChange={(e) => {
            addFiles(e.target.files)
            e.target.value = ''
          }}
          aria-label="选择截图或文件"
        />
        <span className="xs-dropzone__title">
          <Icon name="paperclip" size={15} /> 上传名片/聊天截图或文件
        </span>
        <span className="xs-dropzone__hint">支持 jpg/png/webp、txt/csv、pdf/docx/xlsx/xls，单次最多 10 个</span>
      </div>
      {files.length ? (
        <div className="xs-files">
          {files.map((f, i) => (
            <div className="xs-file" key={`${f.name}-${i}`}>
              <span className="xs-file__icon">
                <Icon name="file" size={16} />
              </span>
              <div className="xs-file__main">
                <div className="xs-file__name">{f.name}</div>
                <div className="xs-file__meta">{fmtBytes(f.size)}</div>
              </div>
              <Button size="sm" variant="ghost" icon="close" aria-label={`移除 ${f.name}`} onClick={() => setFiles((prev) => prev.filter((_, x) => x !== i))} />
            </div>
          ))}
        </div>
      ) : null}
      {busy ? (
        <div>
          <Progress value={progress} label="正在上传并识别…" tone="info" />
        </div>
      ) : null}
      {error ? (
        error._local ? (
          <Notice tone="warning">{error.message}</Notice>
        ) : (
          <ErrorState error={error} title="录入助手识别失败" compact onRetry={submit} />
        )
      ) : null}
      <div className="xs-row">
        <Button variant="primary" icon="sparkle" loading={busy} disabled={busy} onClick={submit}>
          生成客户草稿
        </Button>
        {files.length || text ? (
          <Button
            variant="ghost"
            disabled={busy}
            onClick={() => {
              setText('')
              setFiles([])
              setResult(null)
              setError(null)
            }}
          >
            清空
          </Button>
        ) : null}
      </div>

      {result ? (
        <div className="xs-stack xs-stack--sm" aria-live="polite">
          <div className="xs-divider" style={{ margin: '4px 0' }} />
          <div className="xs-row xs-row--between">
            <div className="xs-aside__title">
              <Icon name="checkCircle" size={16} /> 识别结果（草稿）
            </div>
            <Badge tone="warning">未写入客户档案</Badge>
          </div>
          {fields.length ? (
            <div className="xs-col xs-col--tight">
              {fields.map((k) => {
                const f = result.fields[k]
                const value = f && typeof f === 'object' ? f.value : f
                const conf = f && typeof f === 'object' ? f.confidence : ''
                const source = f && typeof f === 'object' ? f.source : ''
                return (
                  <div className="xs-annotation" key={k}>
                    <div className="xs-annotation__meta">
                      <span className="xs-strong" style={{ color: 'var(--xs-color-text-primary)' }}>
                        {INTAKE_FIELD_LABELS[k] || k}
                      </span>
                      {conf ? <Badge tone={CONF_TONE[conf] || 'neutral'}>{CONF_LABEL[conf] || conf}</Badge> : null}
                      {source ? <span>来源：{source}</span> : null}
                    </div>
                    <div style={{ overflowWrap: 'anywhere' }}>{value || '—'}</div>
                  </div>
                )
              })}
            </div>
          ) : (
            <Notice tone="warning">未识别到字段，请补充文字或上传更清晰的图片；也可以直接前往新增页手动填写。</Notice>
          )}
          {conflicts.length ? (
            <div>
              <div className="xs-subsection__title">
                <Icon name="alert" size={14} /> 冲突字段（需人工确认）
              </div>
              {conflicts.map((c, i) => (
                <Notice tone="warning" key={i} title={`${INTAKE_FIELD_LABELS[c.field] || c.field}：存在多个候选值`}>
                  <div>
                    {(c.values || []).map((v, vi) => (
                      <div key={vi}>
                        · {v.value} <span className="xs-small xs-muted">（{CONF_LABEL[v.confidence] || v.confidence || ''}{v.source ? ` · ${v.source}` : ''}）</span>
                      </div>
                    ))}
                  </div>
                  <div className="xs-small xs-muted" style={{ marginTop: 4 }}>
                    请在新增加载页选择正确值，助手不会自动决定。
                  </div>
                </Notice>
              ))}
            </div>
          ) : null}
          {missing.length ? (
            <div className="xs-small">
              <span className="xs-strong">缺失/待补充：</span>
              {missing.map((m) => INTAKE_FIELD_LABELS[m] || m).join('、')}
            </div>
          ) : null}
          {warnings.length ? (
            <div>
              {warnings.map((w, i) => (
                <div className="xs-small xs-muted" key={i} style={{ display: 'flex', gap: 6, alignItems: 'flex-start' }}>
                  <Icon name="alert" size={13} style={{ marginTop: 2, flex: '0 0 auto', color: 'var(--xs-color-warning)' }} />
                  <span>{typeof w === 'string' ? w : JSON.stringify(w)}</span>
                </div>
              ))}
            </div>
          ) : null}
          {attachments.length ? (
            <div>
              <div className="xs-subsection__title">附件识别情况</div>
              <div className="xs-files">
                {attachments.map((a, i) => (
                  <div className="xs-file" key={a.id || i}>
                    {a.content_url && (a.mime || '').startsWith('image/') ? (
                      <img className="xs-file__thumb" src={apiUrl(a.content_url)} alt={`上传的参考图 ${a.original_name || ''}`} />
                    ) : (
                      <span className="xs-file__icon">
                        <Icon name="file" size={16} />
                      </span>
                    )}
                    <div className="xs-file__main">
                      <div className="xs-file__name">{a.original_name || a.name || '附件'}</div>
                      <div className="xs-file__meta">
                        <Badge tone={a.parse_status === 'error' ? 'danger' : a.parse_status === 'parsed_with_warnings' ? 'warning' : 'success'}>{a.parse_status || '已解析'}</Badge>
                        {a.parse_error ? <span>{a.parse_error}</span> : null}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          ) : null}
          {result.raw_text ? (
            <details className="xs-candidate__details">
              <summary>查看解析原文 / OCR 文本</summary>
              <div className="xs-pre" style={{ marginTop: 8 }}>
                {result.raw_text}
              </div>
            </details>
          ) : null}
          {result.disclaimer ? <p className="xs-small xs-tertiary">{result.disclaimer}</p> : null}
          <div className="xs-row">
            <Button variant="primary" icon="user" onClick={openPrefill}>
              打开新增客户页并预填
            </Button>
            <Button
              onClick={() => {
                setResult(null)
                setError(null)
              }}
            >
              重新识别
            </Button>
          </div>
          <p className="xs-small xs-muted">下一步：在新增客户页逐项核对/修改后点击“创建客户”，才会写入客户档案与联系人。</p>
        </div>
      ) : null}
    </div>
  )
}

// ---------------- 客户操作弹窗 ----------------

function ArchiveDialog({ ctx, customer, onClose, onDone }) {
  const [reason, setReason] = useState('')
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const submit = async () => {
    if (!reason.trim()) {
      setError({ _local: true, message: '请填写归档原因' })
      return
    }
    setBusy(true)
    setError(null)
    try {
      const res = await api.archiveCustomer(customer.id, { reason: reason.trim() })
      ctx.toast('success', `客户「${customer.name}」已归档，历史记录保留且只读`)
      if (onDone) onDone(res || {}, 'archive')
    } catch (e) {
      setError(e)
    } finally {
      setBusy(false)
    }
  }
  return (
    <ConfirmDialog
      open={!!customer}
      title="归档客户"
      confirmLabel="确认归档"
      tone="danger"
      loading={busy}
      onConfirm={submit}
      onClose={onClose}
      icon="archive"
    >
      <p className="xs-confirm__msg">
        确认归档客户「{customer && customer.name}」？归档后客户记录变为<strong>只读</strong>，不再出现在默认列表，但历史联系人、跟进与需求方案引用会保留，不会被硬删除。
      </p>
      <Field label="归档原因" htmlFor="xs-archive-reason" required error={error && error._local ? error.message : ''}>
        <Textarea id="xs-archive-reason" rows={3} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="请说明归档原因（将写入审计）" autoFocus />
      </Field>
      {error && !error._local ? (
        <Notice tone="danger" title="归档失败">
          {errorText(error)}
          {errorMeta(error) ? <div className="xs-small xs-mono">{errorMeta(error)}</div> : null}
        </Notice>
      ) : null}
    </ConfirmDialog>
  )
}

function MergeDialog({ ctx, customer, onClose, onDone }) {
  const [targets, setTargets] = useState([])
  const [loading, setLoading] = useState(false)
  const [loadError, setLoadError] = useState(null)
  const [targetId, setTargetId] = useState('')
  const [reason, setReason] = useState('')
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const open = !!customer
  const load = useCallback(() => {
    setLoading(true)
    setLoadError(null)
    api
      .customers({ page_size: 100, status: 'active' })
      .then((data) => {
        const arr = listOf(data).filter((c) => c.id !== (customer && customer.id) && ['active', 'draft'].includes(c.status))
        setTargets(arr)
      })
      .catch((e) => setLoadError(e))
      .finally(() => setLoading(false))
  }, [customer])
  useEffect(() => {
    if (open) {
      setTargetId('')
      setReason('')
      setError(null)
      load()
    }
  }, [open, load])
  const submit = async () => {
    if (!targetId) {
      setError({ _local: true, message: '请选择合并目标客户' })
      return
    }
    if (!reason.trim()) {
      setError({ _local: true, message: '请填写合并原因' })
      return
    }
    const target = targets.find((t) => t.id === targetId)
    setBusy(true)
    setError(null)
    try {
      const res = await api.mergeCustomer(customer.id, { target_id: targetId, target_customer_id: targetId, reason: reason.trim() })
      ctx.toast('success', `已合并到「${res.name || (target && target.name) || '目标客户'}」，原客户记录只读保留`)
      if (onDone) onDone(res || {}, 'merge')
    } catch (e) {
      setError(e)
    } finally {
      setBusy(false)
    }
  }
  return (
    <ConfirmDialog
      open={open}
      title="合并客户"
      confirmLabel="确认合并"
      tone="danger"
      loading={busy}
      onConfirm={submit}
      onClose={onClose}
      icon="merge"
    >
      <p className="xs-confirm__msg">
        将被合并方「{customer && customer.name}」的联系人、跟进记录与需求迁移到目标客户，被合并方保留为<strong>只读</strong>并记录来源。合并后不可撤销，需要管理员权限。
      </p>
      {loading ? (
        <LoadingBlock label="正在加载可合并的客户" rows={2} />
      ) : loadError ? (
        <ErrorState error={loadError} compact onRetry={load} title="目标客户加载失败" />
      ) : (
        <Field label="合并目标客户" htmlFor="xs-merge-target" required hint={`仅列出有效/草稿状态客户（${targets.length} 个可选）`}>
          <Select id="xs-merge-target" value={targetId} onChange={(e) => { setTargetId(e.target.value); setError(null) }}>
            <option value="">请选择目标客户…</option>
            {targets.map((t) => (
              <option key={t.id} value={t.id}>
                {t.name}（{t.region || '未填地区'} · {t.owner_name || '未分配'}）
              </option>
            ))}
          </Select>
        </Field>
      )}
      <Field label="合并原因" htmlFor="xs-merge-reason" required error={error && error._local ? error.message : ''}>
        <Textarea id="xs-merge-reason" rows={3} value={reason} onChange={(e) => { setReason(e.target.value); setError(null) }} placeholder="例如：同一集团重复建档，保留主档" />
      </Field>
      {error && !error._local ? (
        <Notice tone="danger" title="合并失败">
          {errorText(error)}
          {errorMeta(error) ? <div className="xs-small xs-mono">{errorMeta(error)}</div> : null}
        </Notice>
      ) : null}
    </ConfirmDialog>
  )
}

function TransferDialog({ ctx, customer, onClose, onDone }) {
  const [ownerId, setOwnerId] = useState('')
  const [region, setRegion] = useState('')
  const [reason, setReason] = useState('')
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const open = !!customer
  const [users, setUsers] = useState(ctx.users || [])
  useEffect(() => {
    if (ctx.users && ctx.users.length) {
      setUsers(ctx.users)
    } else if (ctx.isAdmin) {
      api
        .users({ page_size: 100 })
        .then((d) => setUsers(listOf(d)))
        .catch(() => {})
    }
  }, [ctx.users, ctx.isAdmin])
  useEffect(() => {
    if (open) {
      setOwnerId((customer && customer.owner_id) || '')
      setRegion((customer && customer.region) || '')
      setReason('')
      setError(null)
    }
  }, [open, customer])
  const submit = async () => {
    if (!ownerId) {
      setError({ _local: true, message: '请选择新的负责人' })
      return
    }
    if (!reason.trim()) {
      setError({ _local: true, message: '请填写转移原因' })
      return
    }
    setBusy(true)
    setError(null)
    try {
      const res = await api.transferCustomer(customer.id, { owner_id: ownerId, region: region.trim() || null, reason: reason.trim() })
      if (res && res.status === 'pending') {
        ctx.toast('warning', (res && res.message) || '转移申请已提交，等待管理员审批')
      } else {
        ctx.toast('success', '已转移客户负责人/区域')
      }
      if (onDone) onDone(res || {}, 'transfer')
    } catch (e) {
      setError(e)
    } finally {
      setBusy(false)
    }
  }
  const isAdmin = ctx.isAdmin
  return (
    <ConfirmDialog
      open={open}
      title="转移客户归属"
      confirmLabel={isAdmin ? '确认转移' : '提交转移申请'}
      tone="primary"
      loading={busy}
      onConfirm={submit}
      onClose={onClose}
      icon="transfer"
    >
      <p className="xs-confirm__msg">
        {isAdmin
          ? '管理员转移将立即生效，并写入审计。'
          : '非管理员提交后会生成待审批记录与管理员通知，审批通过前客户归属与权限保持不变。'}
      </p>
      <Field label="新负责人" htmlFor="xs-transfer-owner" required hint={!users.length ? '当前环境无法列出用户；仅可保留本人或由管理员在系统配置中调整' : undefined}>
        <Select id="xs-transfer-owner" value={ownerId} onChange={(e) => { setOwnerId(e.target.value); setError(null) }}>
          <option value="">请选择负责人…</option>
          {users.length ? (
            users.map((u) => (
              <option key={u.id} value={u.id}>
                {u.name}
                {u.role_label || u.role ? `（${u.role_label || ROLE_LABELS[u.role] || u.role}）` : ''}
              </option>
            ))
          ) : ctx.me ? (
            <option value={ctx.me.id}>{ctx.me.name}（本人）</option>
          ) : null}
        </Select>
      </Field>
      <Field label="区域" htmlFor="xs-transfer-region">
        <Input id="xs-transfer-region" value={region} onChange={(e) => setRegion(e.target.value)} placeholder="例如：华东" />
      </Field>
      <Field label="转移原因" htmlFor="xs-transfer-reason" required error={error && error._local ? error.message : ''}>
        <Textarea id="xs-transfer-reason" rows={3} value={reason} onChange={(e) => { setReason(e.target.value); setError(null) }} placeholder="请说明转移原因（将写入审计）" />
      </Field>
      {error && !error._local ? (
        <Notice tone="danger" title="转移失败">
          {errorText(error)}
          {errorMeta(error) ? <div className="xs-small xs-mono">{errorMeta(error)}</div> : null}
        </Notice>
      ) : null}
    </ConfirmDialog>
  )
}

function CustomerActionDialogs({ ctx, action, onClose, onDone }) {
  const [archive, setArchive] = useState(null)
  const [merge, setMerge] = useState(null)
  const [transfer, setTransfer] = useState(null)
  useEffect(() => {
    if (!action) return
    setArchive(action.type === 'archive' ? action.customer : null)
    setMerge(action.type === 'merge' ? action.customer : null)
    setTransfer(action.type === 'transfer' ? action.customer : null)
  }, [action])
  const finish = (res, type) => {
    setArchive(null)
    setMerge(null)
    setTransfer(null)
    if (onDone) onDone(res, type)
  }
  const close = () => {
    setArchive(null)
    setMerge(null)
    setTransfer(null)
    if (onClose) onClose()
  }
  return (
    <Fragment>
      <ArchiveDialog ctx={ctx} customer={archive} onClose={close} onDone={finish} />
      <MergeDialog ctx={ctx} customer={merge} onClose={close} onDone={finish} />
      <TransferDialog ctx={ctx} customer={transfer} onClose={close} onDone={finish} />
    </Fragment>
  )
}

// ---------------- 列表 ----------------

function filterPending(list) {
  return list.filter((c) => {
    if (c.follow_up_pending !== undefined) return !!c.follow_up_pending
    if (c.next_follow_up_at !== undefined) return !!c.next_follow_up_at
    const fups = c.follow_ups || []
    return fups.some((f) => f.status === 'pending')
  })
}

export function CustomerListPage({ ctx }) {
  const defaults = useMemo(() => ({ view: '', search: '', industry: '', region: '', owner: '', page: 1, page_size: 20, sort: '-updated_at' }), [])
  const [q, setQuery] = useQueryParams(defaults, ctx.route, '/customers')
  const [searchInput, setSearchInput] = useState(q.search || '')
  const [dlg, setDlg] = useState(null)
  const [intakeOpen, setIntakeOpen] = useState(false)
  const wide = useMedia('(min-width: 1280px)')
  const isAdmin = ctx.isAdmin
  const canWrite = ctx.can('customers.write')
  const canArchive = ctx.can('customers.archive')
  const canTransfer = ctx.can('customers.transfer')
  const canReq = ctx.can('requirements.write')
  const meId = ctx.me ? ctx.me.id : ''

  useEffect(() => {
    setSearchInput(q.search || '')
  }, [q.search])

  const load = useCallback(async () => {
    const ownerId = q.view === 'mine' ? meId : q.owner
    const baseParams = {
      search: q.search || undefined,
      industry: q.industry || undefined,
      region: q.region || undefined,
      owner_id: ownerId || undefined,
      sort: q.sort || '-updated_at',
    }
    if (q.view === 'pending') {
      // 后端支持 follow_up_status=pending 时直接服务端过滤；旧版本忽略未知参数时回退为逐条查详情。
      const data = await api.customers({ ...baseParams, status: 'active', follow_up_status: 'pending', pending_follow_up: 'true', page: 1, page_size: 100 })
      let items = listOf(data)
      const serverFlagged = items.some((it) => it.follow_up_pending !== undefined || it.next_follow_up_at !== undefined)
      const needsDetail = !serverFlagged && items.length > 0
      if (needsDetail) {
        const details = await mapLimit(items, 6, (it) => api.customer(it.id))
        items = items.map((it, i) => {
          const d = details[i]
          if (!d) return it
          const pending = (d.follow_ups || []).filter((f) => f.status === 'pending').sort((a, b) => String(a.next_action_at || '').localeCompare(String(b.next_action_at || '')))
          return { ...it, follow_up_pending: pending.length > 0, follow_ups: d.follow_ups || [], next_follow_up_at: pending[0] ? pending[0].next_action_at : null }
        })
      }
      const filtered = serverFlagged
        ? items.filter((it) => (it.follow_up_pending !== undefined ? !!it.follow_up_pending : !!it.next_follow_up_at))
        : filterPending(items)
      const pageSize = Number(q.page_size) || 20
      const page = Math.max(1, Number(q.page) || 1)
      return { items: filtered.slice((page - 1) * pageSize, page * pageSize), total: filtered.length, page, page_size: pageSize }
    }
    return api.customers({
      ...baseParams,
      status: q.view === 'archived' ? 'archived' : undefined,
      page: q.page,
      page_size: q.page_size,
    })
  }, [q.view, q.search, q.industry, q.region, q.owner, q.page, q.page_size, q.sort, meId])

  const res = useResource(load, [q.view, q.search, q.industry, q.region, q.owner, q.page, q.page_size, q.sort, ctx.pageNonce])
  const items = listOf(res.data)
  const total = totalOf(res.data, items)
  const loading = res.loading && !res.data

  // 筛选项样本（行业/地区/负责人）
  const optionsRes = useResource(() => api.customers({ page_size: 100, sort: '-updated_at' }), [ctx.pageNonce])
  const options = useMemo(() => {
    const arr = listOf(optionsRes.data)
    const inds = new Set()
    const regs = new Set()
    const owners = new Map()
    arr.forEach((c) => {
      if (c.industry) inds.add(c.industry)
      if (c.region) regs.add(c.region)
      if (c.owner_id) owners.set(c.owner_id, c.owner_name || c.owner_id)
    })
    if (ctx.users && ctx.users.length) ctx.users.forEach((u) => owners.set(u.id, u.name))
    if (ctx.me) owners.set(ctx.me.id, ctx.me.name)
    return { industries: Array.from(inds), regions: Array.from(regs), owners: Array.from(owners.entries()).map(([id, name]) => ({ id, name })) }
  }, [optionsRes.data, ctx.users, ctx.me])

  const applySearch = (e) => {
    if (e) e.preventDefault()
    setQuery({ search: searchInput.trim() })
  }
  const clearFilters = () => {
    setSearchInput('')
    setQuery({ view: '', search: '', industry: '', region: '', owner: '', page: 1 })
  }
  const viewPill = (view, label) => (
    <Pill selected={(q.view || '') === view} onClick={() => setQuery({ view, page: 1 })}>
      {label}
    </Pill>
  )

  const onActionDone = (payload, type) => {
    setDlg(null)
    res.reload()
    optionsRes.reload()
    if (type === 'merge' && payload && payload.id) {
      navigateTo(`/customers/${payload.id}`)
    }
  }

  return (
    <Fragment>
      <PageHeader
        eyebrow="客户管理"
        title="客户"
        description="维护客户档案、联系人与跟进记录；从录入助手生成草稿，核对后再创建。"
        actions={
          <Fragment>
            {!wide ? (
              <Button icon="bot" onClick={() => setIntakeOpen(true)}>
                录入助手
              </Button>
            ) : null}
            {canWrite ? (
              <a className="xs-btn xs-btn--primary" href="#/customers/new">
                <Icon name="plus" size={16} />
                <span className="xs-btn__label">新增客户</span>
              </a>
            ) : (
              <Badge tone="neutral" icon="lock">
                当前角色只读
              </Badge>
            )}
          </Fragment>
        }
      />

      <div className={cx('xs-split', wide ? 'xs-split--with-aside' : '')}>
        <div className="xs-stack">
          <div className="xs-filter-pills" role="group" aria-label="客户快捷筛选">
            {viewPill('', '全部')}
            {viewPill('mine', '我的')}
            {viewPill('pending', '待跟进')}
            {viewPill('archived', '已归档')}
            {q.view === 'pending' ? (
              <span className="xs-small xs-muted">
                <Icon name="info" size={12} /> 展示存在“待跟进”跟进记录的客户
              </span>
            ) : null}
          </div>
          <form className="xs-filterbar" onSubmit={applySearch} role="search" aria-label="筛选客户">
            <div className="xs-filterbar__item xs-filterbar__item--grow">
              <label htmlFor="xs-cust-search">搜索客户</label>
              <Input
                id="xs-cust-search"
                type="search"
                placeholder="客户名称 / 联系人 / 电话 / 信用代码"
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
              />
            </div>
            <div className="xs-filterbar__item">
              <label htmlFor="xs-cust-industry">行业</label>
              <Select id="xs-cust-industry" value={q.industry || ''} onChange={(e) => setQuery({ industry: e.target.value })}>
                <option value="">全部行业</option>
                {options.industries.map((x) => (
                  <option key={x} value={x}>
                    {x}
                  </option>
                ))}
                {q.industry && !options.industries.includes(q.industry) ? <option value={q.industry}>{q.industry}</option> : null}
              </Select>
            </div>
            <div className="xs-filterbar__item">
              <label htmlFor="xs-cust-region">地区</label>
              <Select id="xs-cust-region" value={q.region || ''} onChange={(e) => setQuery({ region: e.target.value })}>
                <option value="">全部地区</option>
                {options.regions.map((x) => (
                  <option key={x} value={x}>
                    {x}
                  </option>
                ))}
                {q.region && !options.regions.includes(q.region) ? <option value={q.region}>{q.region}</option> : null}
              </Select>
            </div>
            <div className="xs-filterbar__item">
              <label htmlFor="xs-cust-owner">负责人</label>
              <Select id="xs-cust-owner" value={q.owner || ''} onChange={(e) => setQuery({ owner: e.target.value })}>
                <option value="">全部负责人</option>
                {options.owners.map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.name}
                  </option>
                ))}
                {q.owner && !options.owners.some((o) => o.id === q.owner) ? <option value={q.owner}>{q.owner}</option> : null}
              </Select>
            </div>
            <div className="xs-filterbar__actions">
              <Button variant="primary" type="submit" icon="search">
                查询
              </Button>
              <Button icon="refresh" onClick={clearFilters} disabled={!q.search && !q.industry && !q.region && !q.owner && !q.view && Number(q.page) <= 1}>
                清除筛选
              </Button>
            </div>
          </form>

          {res.error && !res.data ? (
            <ErrorState error={res.error} title="客户列表加载失败" onRetry={res.reload} />
          ) : loading ? (
            <Card>
              <LoadingBlock label="正在加载客户列表" rows={5} />
            </Card>
          ) : !items.length ? (
            q.search || q.industry || q.region || q.owner || q.view ? (
              <Card>
                <EmptyState
                  icon="search"
                  title={q.view === 'archived' ? '没有已归档的客户' : q.view === 'pending' ? '没有待跟进的客户' : '没有符合筛选条件的客户'}
                  description="可调整关键词或筛选条件，或清除筛选查看全部客户。"
                  action={
                    <Button variant="primary" icon="refresh" onClick={clearFilters}>
                      清除筛选
                    </Button>
                  }
                />
              </Card>
            ) : (
              <Card>
                <EmptyState
                  icon="users"
                  title="还没有客户"
                  description="新增第一个客户后，即可记录联系人、跟进和需求。也可以先使用录入助手生成草稿。"
                  action={
                    canWrite ? (
                      <Fragment>
                        <a className="xs-btn xs-btn--primary" href="#/customers/new">
                          <Icon name="plus" size={16} /> 新增客户
                        </a>
                        {!wide ? <Button icon="bot" onClick={() => setIntakeOpen(true)}>录入助手</Button> : null}
                      </Fragment>
                    ) : null
                  }
                />
              </Card>
            )
          ) : (
            <div>
              <div className="xs-row xs-row--between" style={{ marginBottom: 8 }}>
                <span className="xs-filter-count">
                  共 {total} 个客户{q.page_size ? ` · 第 ${q.page} / ${Math.max(1, Math.ceil(total / Number(q.page_size || 20)))} 页` : ''}
                </span>
                {res.loading ? (
                  <span className="xs-small xs-muted xs-row xs-row--tight" role="status">
                    <Skeleton width={60} height={10} /> 更新中…
                  </span>
                ) : null}
              </div>
              <TableWrap label="客户列表">
<thead>
                    <tr>
                      <Th>客户名称</Th>
                      <Th>地区 / 行业</Th>
                      <Th>负责人 / 来源</Th>
                      <Th>最近跟进</Th>
                      <Th>需求 / 联系人</Th>
                      <Th>状态</Th>
                      <Th>操作</Th>
                    </tr>
                  </thead>
                  <tbody>
                    {items.map((c) => {
                      const readOnly = c.status === 'archived' || c.status === 'merged' || c.read_only
                      const pendingFups = (c.follow_ups || []).filter((f) => f.status === 'pending')
                      return (
                        <tr key={c.id}>
                          <td>
                            <div className="xs-table__cell--strong">
                              <a href={`#/customers/${c.id}`}>{c.name}</a>
                            </div>
                            <div className="xs-small xs-muted">
                              {c.primary_contact_name || (c.primary_contact && c.primary_contact.name) || '暂无联系人'}
                              {c.phone ? ` · ${c.phone}` : ''}
                            </div>
                          </td>
                          <td>
                            <div>{c.region || '—'}</div>
                            <div className="xs-small xs-muted">{c.industry || '—'}</div>
                          </td>
                          <td>
                            <div>{c.owner_name || '未分配'}</div>
                            <div className="xs-small xs-muted">{c.source || '—'}</div>
                          </td>
                          <td>
                            <div>{c.last_follow_up_at ? fmtDate(c.last_follow_up_at) : '暂无跟进'}</div>
                            {c.follow_up_pending || pendingFups.length ? (
                              <div className="xs-small">
                                <Badge tone="warning">待跟进</Badge>
                                {c.next_follow_up_at ? <span className="xs-muted"> {fmtDate(c.next_follow_up_at)}</span> : null}
                              </div>
                            ) : null}
                          </td>
                          <td>
                            <div>
                              <span className="xs-mono">{c.requirement_count ?? 0}</span> 个需求
                            </div>
                            <div className="xs-small xs-muted">{c.contact_count ?? (c.contacts || []).length} 位联系人</div>
                          </td>
                          <td>
                            <StatusBadge map={CUSTOMER_STATUS} status={c.status} fallback={c.status_label} />
                            {c.merged_into && c.merged_into.id ? (
                              <div className="xs-small" style={{ marginTop: 4 }}>
                                <a href={`#/customers/${c.merged_into.id}`}>已并入 {c.merged_into.name}</a>
                              </div>
                            ) : null}
                          </td>
                          <td>
                            <div className="xs-inline-actions">
                              <a className="xs-btn xs-btn--secondary xs-btn--compact" href={`#/customers/${c.id}`}>
                                查看详情
                              </a>
                              {canReq && !readOnly ? (
                                <a className="xs-btn xs-btn--ghost xs-btn--compact" href={`#/requirements?customer=${encodeURIComponent(c.id)}&new=1`}>
                                  新增需求
                                </a>
                              ) : null}
                              <ActionsMenu
                                label={`${c.name} 更多操作`}
                                items={[
                                  { label: '查看详情', icon: 'eye', onClick: () => navigateTo(`/customers/${c.id}`) },
                                  canReq && !readOnly ? { label: '新增需求', icon: 'plus', onClick: () => navigateTo(`/requirements?customer=${encodeURIComponent(c.id)}&new=1`) } : null,
                                  { divider: true },
                                  canArchive && !readOnly
                                    ? { label: '归档客户', icon: 'archive', danger: true, onClick: () => setDlg({ type: 'archive', customer: c }) }
                                    : { label: '归档客户', icon: 'archive', disabled: true, hint: readOnly ? '已归档/已合并客户只读' : '需要客户归档权限' },
                                  canTransfer && !readOnly
                                    ? { label: '转移归属', icon: 'transfer', onClick: () => setDlg({ type: 'transfer', customer: c }) }
                                    : { label: '转移归属', icon: 'transfer', disabled: true, hint: readOnly ? '已归档/已合并客户只读' : '需要客户转移权限' },
                                  isAdmin && !readOnly
                                    ? { label: '合并客户', icon: 'merge', danger: true, onClick: () => setDlg({ type: 'merge', customer: c }) }
                                    : { label: '合并客户', icon: 'merge', disabled: true, hint: readOnly ? '已归档/已合并客户只读' : '仅管理员可合并' },
                                ]}
                              />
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
                label="客户列表分页"
              />
            </div>
          )}
        </div>

        {wide ? (
          <aside className="xs-aside" aria-label="客户录入助手">
            <div className="xs-aside__head">
              <div>
                <div className="xs-aside__title">
                  <Icon name="bot" size={16} /> 客户录入助手
                </div>
                <div className="xs-aside__desc">先预览、后确认：助手不直接创建客户。</div>
              </div>
            </div>
            <IntakeAssistant ctx={ctx} />
          </aside>
        ) : null}
      </div>

      {!wide ? (
        <Drawer open={intakeOpen} title="客户录入助手" subtitle="先预览、后确认：助手不直接创建客户" size="md" icon="bot" onClose={() => setIntakeOpen(false)}>
          <IntakeAssistant ctx={ctx} onClose={() => setIntakeOpen(false)} />
        </Drawer>
      ) : null}

      <CustomerActionDialogs
        ctx={ctx}
        action={dlg}
        onClose={() => setDlg(null)}
        onDone={onActionDone}
      />
    </Fragment>
  )
}

// ---------------- 新增客户 ----------------

function validateContact(c, idx) {
  const errors = {}
  if (!c.name || !c.name.trim()) errors.name = '联系人姓名必填'
  else if (c.name.trim().length > 120) errors.name = '姓名过长（最多 120 字）'
  const phone = (c.phone || '').trim()
  const email = (c.email || '').trim()
  if (!phone && !email) {
    errors.contact = '至少填写电话或邮箱之一'
  } else {
    if (phone && !/^[0-9+\-\s()]{6,24}$/.test(phone)) errors.phone = '电话格式不正确（6–24 位数字/常见分隔符）'
    if (email && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) errors.email = '邮箱格式不正确'
  }
  if (c.email && c.email.length > 200) errors.email = '邮箱过长'
  return errors
}

function validateCustomerForm(form) {
  const errors = {}
  if (!form.name || !form.name.trim()) errors.name = '客户名称必填'
  else if (form.name.trim().length > 200) errors.name = '客户名称过长（最多 200 字）'
  const uscc = (form.uscc || '').trim().toUpperCase()
  if (!uscc) errors.uscc = '统一社会信用代码必填'
  else if (!/^[0-9A-HJ-NPQRTUWXY]{18}$/.test(uscc)) errors.uscc = '信用代码需为 18 位数字/大写字母（不含 I、O、S、V、Z）'
  const contacts = form.contacts || []
  if (!contacts.length) {
    errors.contacts = '至少需要一位联系人'
  } else {
    const active = contacts.filter((c) => c && (c.name || c.phone || c.email))
    if (!active.length) errors.contacts = '至少填写一位联系人的姓名与联系方式'
    contacts.forEach((c, i) => {
      const ce = validateContact(c, i)
      Object.keys(ce).forEach((k) => {
        errors[`contacts[${i}].${k}`] = ce[k]
      })
    })
    const primaries = contacts.filter((c) => c.is_primary)
    if (primaries.length !== 1) errors.contacts = '有且仅能有一位主联系人'
  }
  return errors
}

function emptyContact(primary) {
  return { name: '', role: '', phone: '', email: '', is_primary: !!primary }
}

export function CustomerNewPage({ ctx }) {
  const [form, setForm] = useState({ name: '', uscc: '', industry: '', region: '', owner_id: ctx.me ? ctx.me.id : '', source: '', notes: '', contacts: [emptyContact(true)], draft_id: '' })
  const [errors, setErrors] = useState({})
  const [serverError, setServerError] = useState(null)
  const [dup, setDup] = useState(null)
  const [busy, setBusy] = useState(false)
  const [prefilled, setPrefilled] = useState(false)
  const [restored, setRestored] = useState(false)
  const [ownerUsers, setOwnerUsers] = useState(ctx.users || [])
  const idemRef = useRef(null)
  const dirtyRef = useRef(false)
  const [usersNote, setUsersNote] = useState('')
  const [exiting, setExiting] = useState(false)

  // 初始化：录入助手草稿优先，其次本地表单草稿
  useEffect(() => {
    let usedIntent = false
    const intent = readLS(PENDING_INTENT_KEY, null)
    const saved = readLS(FORM_DRAFT_KEY, null)
    if (intent && intent.prefill) {
      const p = intent.prefill || {}
      const contacts = Array.isArray(p.contacts) && p.contacts.length ? p.contacts.map((c, i) => ({ name: c.name || '', role: c.role || '', phone: c.phone || '', email: c.email || '', is_primary: i === 0 || !!c.is_primary })) : [emptyContact(true)]
      // 保证仅一位主联系人
      const primIdx = Math.max(0, contacts.findIndex((c) => c.is_primary))
      contacts.forEach((c, i) => {
        c.is_primary = i === primIdx
      })
      setForm({
        name: p.name || '',
        uscc: (p.uscc || '').toUpperCase(),
        industry: p.industry || '',
        region: p.region || '',
        owner_id: p.owner_id || (ctx.me ? ctx.me.id : ''),
        source: p.source || '录入助手',
        notes: p.notes || '',
        contacts,
        draft_id: intent.draft_id || '',
      })
      setPrefilled(true)
      usedIntent = true
      writeLS(PENDING_INTENT_KEY, null)
    } else if (saved && saved.form) {
      setForm({ ...saved.form, contacts: saved.form.contacts && saved.form.contacts.length ? saved.form.contacts : [emptyContact(true)] })
      setRestored(true)
    }
    try {
      if (usedIntent) window.localStorage.removeItem(PENDING_INTENT_KEY)
    } catch (e) {
      /* ignore */
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // 负责人选项
  useEffect(() => {
    if (ctx.users && ctx.users.length) {
      setOwnerUsers(ctx.users)
    } else if (ctx.isAdmin) {
      api
        .users({ page_size: 100 })
        .then((d) => {
          const arr = listOf(d).filter((u) => u.active !== false)
          setOwnerUsers(arr)
        })
        .catch(() => setUsersNote('无法加载用户列表，仅可选择本人'))
    } else {
      setUsersNote('非管理员仅可选择本人；如需转交请联系管理员')
    }
  }, [ctx.users, ctx.isAdmin])

  // 自动保存本地草稿
  useEffect(() => {
    const t = window.setTimeout(() => {
      if (dirtyRef.current) writeLS(FORM_DRAFT_KEY, { form, savedAt: new Date().toISOString() })
    }, 350)
    return () => window.clearTimeout(t)
  }, [form])

  const update = (patch) => {
    dirtyRef.current = true
    idemRef.current = null
    setDup(null)
    setForm((f) => ({ ...f, ...patch }))
  }
  const clearError = (key) => {
    setErrors((e) => {
      if (!e[key]) return e
      const next = { ...e }
      delete next[key]
      return next
    })
  }
  const updateContactField = (idx, key, value) => {
    dirtyRef.current = true
    idemRef.current = null
    setForm((f) => {
      const contacts = f.contacts.map((c, i) => (i === idx ? { ...c, [key]: value } : c))
      return { ...f, contacts }
    })
    clearError(`contacts[${idx}].${key}`)
    clearError('contacts')
  }
  const setPrimary = (idx) => {
    dirtyRef.current = true
    idemRef.current = null
    setForm((f) => ({ ...f, contacts: f.contacts.map((c, i) => ({ ...c, is_primary: i === idx })) }))
    clearError('contacts')
  }
  const addContact = () => {
    dirtyRef.current = true
    idemRef.current = null
    setForm((f) => ({ ...f, contacts: [...f.contacts, emptyContact(f.contacts.length === 0)] }))
  }
  const removeContact = (idx) => {
    dirtyRef.current = true
    idemRef.current = null
    setForm((f) => {
      let contacts = f.contacts.filter((_, i) => i !== idx)
      if (!contacts.length) contacts = [emptyContact(true)]
      if (!contacts.some((c) => c.is_primary)) contacts = contacts.map((c, i) => ({ ...c, is_primary: i === 0 }))
      return { ...f, contacts }
    })
  }

  const saveDraft = (showToast = true) => {
    writeLS(FORM_DRAFT_KEY, { form, savedAt: new Date().toISOString() })
    dirtyRef.current = false
    if (showToast) ctx.toast('success', '客户表单草稿已保存到本机（未提交，不会进入业务选择）')
  }
  const clearDraft = () => {
    writeLS(FORM_DRAFT_KEY, null)
    writeLS(PENDING_INTENT_KEY, null)
  }

  const submit = async (e) => {
    if (e) e.preventDefault()
    if (busy) return
    const errs = validateCustomerForm(form)
    setErrors(errs)
    setDup(null)
    setServerError(null)
    if (Object.keys(errs).length) {
      ctx.toast('warning', '请先修正标出的字段再提交')
      const first = document.querySelector('.xs-field--error input, .xs-field--error textarea, .xs-field--error select')
      if (first && first.focus) first.focus()
      return
    }
    setBusy(true)
    if (!idemRef.current) idemRef.current = genKey('customer')
    const payload = {
      name: form.name.trim(),
      uscc: form.uscc.trim().toUpperCase(),
      industry: form.industry.trim() || null,
      region: form.region.trim() || null,
      owner_id: form.owner_id || null,
      source: form.source.trim() || null,
      notes: form.notes.trim() || null,
      contacts: form.contacts.map((c, i) => ({ name: (c.name || '').trim(), role: (c.role || '').trim() || null, phone: (c.phone || '').trim() || null, email: (c.email || '').trim() || null, is_primary: i === (form.contacts.findIndex((x) => x.is_primary) >= 0 ? form.contacts.findIndex((x) => x.is_primary) : 0) })),
      draft_id: form.draft_id || null,
    }
    try {
      const res = await api.createCustomer(payload, idemRef.current)
      dirtyRef.current = false
      clearDraft()
      ctx.toast('success', `客户「${res.name || payload.name}」已创建`)
      setBusy(false)
      if (res && res.id) navigateTo(`/customers/${res.id}`)
      else navigateTo('/customers')
    } catch (err) {
      setBusy(false)
      if (err && err.status === 409 && (err.code === 'DUPLICATE_USCC' || /信用代码/.test(err.message || ''))) {
        const e0 = (err.errors || []).find((x) => x.existing_customer_id || x.field === 'uscc') || {}
        const existing = { id: e0.existing_customer_id || (err.problem && err.problem.existing_customer_id) || '', name: e0.existing_customer_name || (err.problem && err.problem.existing_customer_name) || '' }
        setDup(existing)
        setErrors((x) => ({ ...x, uscc: '该统一社会信用代码已存在，不能重复创建' }))
        ctx.toast('warning', '统一社会信用代码已存在，请查看下方已有客户')
      } else if (err && err.status === 422 && Array.isArray(err.errors) && err.errors.length) {
        const fieldErrs = {}
        err.errors.forEach((f) => {
          if (!f || !f.field) return
          const key = f.field
          if (!fieldErrs[key]) fieldErrs[key] = f.message || f.reason || '校验失败'
        })
        setErrors((x) => ({ ...x, ...fieldErrs }))
        setServerError(err)
        ctx.toast('error', `提交失败：${errorText(err)}`, { error: err })
      } else {
        setServerError(err)
        ctx.toast('error', `创建客户失败：${errorText(err)}`, { error: err })
      }
    }
  }

  const ownerOptions = useMemo(() => {
    const map = new Map()
    ;(ownerUsers || []).forEach((u) => map.set(u.id, `${u.name}${u.role_label || u.role ? `（${u.role_label || ROLE_LABELS[u.role] || u.role}）` : ''}`))
    if (ctx.me) map.set(ctx.me.id, `${ctx.me.name}（本人）`)
    return Array.from(map.entries()).map(([id, label]) => ({ id, label }))
  }, [ownerUsers, ctx.me])

  const goBack = () => {
    if (dirtyRef.current) {
      setExiting(true)
    } else {
      navigateTo('/customers')
    }
  }

  return (
    <Fragment>
      <PageHeader
        eyebrow="客户管理 / 新增客户"
        title="新增客户"
        description="填写客户基本信息与至少一位联系人。带 * 为必填；草稿仅保存在本机，提交后才会写入客户档案。"
        back={{ label: '返回客户列表', onClick: goBack }}
        actions={
          <Fragment>
            <Button icon="archive" onClick={() => saveDraft()} disabled={busy}>
              保存草稿
            </Button>
            <Button icon="trash" variant="ghost" onClick={() => { clearDraft(); setForm({ name: '', uscc: '', industry: '', region: '', owner_id: ctx.me ? ctx.me.id : '', source: '', notes: '', contacts: [emptyContact(true)], draft_id: '' }); setErrors({}); setServerError(null); setDup(null); dirtyRef.current = false; idemRef.current = null; ctx.toast('info', '已清空本地草稿与表单') }} disabled={busy}>
              清除草稿
            </Button>
          </Fragment>
        }
      />

      {prefilled ? (
        <div style={{ marginBottom: 16 }}>
          <Notice tone="info" title="已从录入助手预填">
            以下字段来自录入助手草稿，尚未写入客户档案。请逐项核对（特别是名称、信用代码与联系方式），补齐后点击“创建客户”。
          </Notice>
        </div>
      ) : null}
      {restored ? (
        <div style={{ marginBottom: 16 }}>
          <Notice tone="info" title="已恢复本机草稿">
            已恢复上次未提交的表单内容（仅保存在当前浏览器）。
          </Notice>
        </div>
      ) : null}

      <form onSubmit={submit} noValidate>
        <div className="xs-stack">
          <Card title="基本信息" subtitle="信用代码需为 18 位且校验位正确；同租户内不可重复。">
            <div className="xs-form-grid">
              <Field label="客户名称" htmlFor="xs-c-name" required error={errors.name} className="xs-field--full">
                <Input id="xs-c-name" value={form.name} invalid={!!errors.name} onChange={(e) => { update({ name: e.target.value }); clearError('name') }} placeholder="请填写营业执照上的客户全称" autoFocus />
              </Field>
              <Field label="统一社会信用代码（USCC）" htmlFor="xs-c-uscc" required error={errors.uscc} hint="18 位数字/大写字母；提交时由服务端校验校验位与租户内唯一性">
                <Input
                  id="xs-c-uscc"
                  value={form.uscc}
                  invalid={!!errors.uscc}
                  maxLength={18}
                  autoComplete="off"
                  onChange={(e) => { update({ uscc: e.target.value.toUpperCase() }); clearError('uscc') }}
                  placeholder="例如 91330200XXXXXXXXXX"
                />
              </Field>
              <Field label="行业" htmlFor="xs-c-industry">
                <Input id="xs-c-industry" value={form.industry} onChange={(e) => update({ industry: e.target.value })} placeholder="例如：汽车零部件 / 家电" />
              </Field>
              <Field label="地区" htmlFor="xs-c-region">
                <Input id="xs-c-region" value={form.region} onChange={(e) => update({ region: e.target.value })} placeholder="例如：华东 / 浙江宁波" />
              </Field>
              <Field label="负责人" htmlFor="xs-c-owner" hint={usersNote || '默认归属本人；管理员可指定其他有效用户'}>
                <Select id="xs-c-owner" value={form.owner_id || ''} onChange={(e) => update({ owner_id: e.target.value })}>
                  <option value="">默认归属本人</option>
                  {ownerOptions.map((o) => (
                    <option key={o.id} value={o.id}>
                      {o.label}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="来源" htmlFor="xs-c-source">
                <Input id="xs-c-source" value={form.source} onChange={(e) => update({ source: e.target.value })} placeholder="例如：展会 / 转介绍 / 录入助手" />
              </Field>
              <Field label="备注" htmlFor="xs-c-notes" className="xs-field--full">
                <Textarea id="xs-c-notes" rows={3} value={form.notes} onChange={(e) => update({ notes: e.target.value })} placeholder="补充地址、合作背景、特别约定等" />
              </Field>
            </div>
            {dup ? (
              <Notice
                tone="warning"
                title="统一社会信用代码已存在"
                action={
                  dup.id ? (
                    <Fragment>
                      <a className="xs-btn xs-btn--secondary xs-btn--compact" href={`#/customers/${dup.id}`}>
                        查看已有客户{dup.name ? `：${dup.name}` : ''}
                      </a>
                      <a className="xs-btn xs-btn--ghost xs-btn--compact" href={`#/customers/${dup.id}`}>
                        建议：在已有客户中补充联系人/跟进
                      </a>
                    </Fragment>
                  ) : null
                }
              >
                该信用代码已对应一个现有客户，未创建重复档案。请打开已有客户补充信息；如确认是同一集团的不同主体，请核对信用代码后再试。
              </Notice>
            ) : null}
          </Card>

          <Card
            title="联系人"
            subtitle="至少一位；需填写姓名与电话/邮箱之一。有且仅有一位主联系人。"
            actions={
              <Button icon="plus" size="sm" onClick={addContact}>
                添加联系人
              </Button>
            }
          >
            {errors.contacts ? (
              <div style={{ marginBottom: 12 }}>
                <Notice tone="danger">{errors.contacts}</Notice>
              </div>
            ) : null}
            <div className="xs-col xs-col--loose">
              {form.contacts.map((c, idx) => {
                const eName = errors[`contacts[${idx}].name`]
                const ePhone = errors[`contacts[${idx}].phone`]
                const eEmail = errors[`contacts[${idx}].email`]
                const eContact = errors[`contacts[${idx}].contact`]
                return (
                  <div key={idx} className="xs-settings-card">
                    <div className="xs-row xs-row--between" style={{ marginBottom: 8 }}>
                      <label className="xs-check">
                        <input type="radio" name="xs-primary-contact" checked={!!c.is_primary} onChange={() => setPrimary(idx)} />
                        <span className="xs-check__label">
                          <span className="xs-strong">联系人 {idx + 1}{c.is_primary ? ' · 主联系人' : ''}</span>
                          <span className="xs-check__hint">选择为主联系人</span>
                        </span>
                      </label>
                      <Button size="sm" variant="ghost" icon="trash" onClick={() => removeContact(idx)} disabled={form.contacts.length <= 1} title={form.contacts.length <= 1 ? '至少保留一位联系人' : '移除该联系人'}>
                        移除
                      </Button>
                    </div>
                    <div className="xs-form-grid">
                      <Field label="姓名" htmlFor={`xs-ct-name-${idx}`} required error={eName}>
                        <Input id={`xs-ct-name-${idx}`} value={c.name} invalid={!!eName} onChange={(e) => updateContactField(idx, 'name', e.target.value)} placeholder="联系人姓名" />
                      </Field>
                      <Field label="职位/角色" htmlFor={`xs-ct-role-${idx}`}>
                        <Input id={`xs-ct-role-${idx}`} value={c.role} onChange={(e) => updateContactField(idx, 'role', e.target.value)} placeholder="例如：采购经理 / 研发工程师" />
                      </Field>
                      <Field label="电话" htmlFor={`xs-ct-phone-${idx}`} error={ePhone || (eContact && !c.phone && !c.email ? '请填写电话或邮箱' : '')} required={!c.email}>
                        <Input id={`xs-ct-phone-${idx}`} value={c.phone} invalid={!!ePhone} onChange={(e) => updateContactField(idx, 'phone', e.target.value)} placeholder="手机或座机" inputMode="tel" />
                      </Field>
                      <Field label="邮箱" htmlFor={`xs-ct-email-${idx}`} error={eEmail} required={!c.phone}>
                        <Input id={`xs-ct-email-${idx}`} value={c.email} invalid={!!eEmail} onChange={(e) => updateContactField(idx, 'email', e.target.value)} placeholder="name@company.com" inputMode="email" />
                      </Field>
                    </div>
                  </div>
                )
              })}
            </div>
          </Card>

          {serverError ? (
            <Notice tone="danger" title="提交失败，已保留您填写的内容">
              {errorText(serverError)}
              {errorMeta(serverError) ? <div className="xs-small xs-mono" style={{ marginTop: 4 }}>{errorMeta(serverError)}</div> : null}
              {serverError.errors && serverError.errors.length ? (
                <ul className="xs-small" style={{ marginTop: 6 }}>
                  {serverError.errors.slice(0, 8).map((f, i) => (
                    <li key={i}>· {f.field || '字段'}：{f.message || f.reason || '校验失败'}</li>
                  ))}
                </ul>
              ) : null}
            </Notice>
          ) : null}
        </div>

        <div className="xs-row xs-row--between" style={{ marginTop: 20 }}>
          <span className="xs-small xs-muted">提交后创建客户与联系人并进入详情；未提交内容不会进入业务选择。</span>
          <div className="xs-row">
            <Button onClick={goBack} disabled={busy}>
              取消
            </Button>
            <Button icon="archive" onClick={() => saveDraft()} disabled={busy}>
              保存草稿
            </Button>
            <Button type="submit" variant="primary" icon="check" loading={busy} disabled={busy}>
              创建客户
            </Button>
          </div>
        </div>
      </form>

      <ConfirmDialog
        open={exiting}
        title="放弃未保存的客户信息？"
        message="当前表单有未提交的内容。返回客户列表后，未保存的修改会丢失（已保存的本地草稿仍可恢复）。"
        confirmLabel="放弃并返回列表"
        tone="danger"
        onConfirm={() => {
          setExiting(false)
          navigateTo('/customers')
        }}
        onClose={() => setExiting(false)}
        icon="alert"
      >
        <div className="xs-row" style={{ marginTop: 8 }}>
          <Button
            onClick={() => {
              setExiting(false)
              saveDraft()
            }}
          >
            保存草稿后返回
          </Button>
        </div>
      </ConfirmDialog>
    </Fragment>
  )
}

// ---------------- 详情 ----------------

function ContactDrawer({ open, ctx, customerId, contact, onClose, onDone }) {
  const editing = !!contact
  const [form, setForm] = useState({ name: '', role: '', phone: '', email: '', is_primary: false, active: true })
  const [errors, setErrors] = useState({})
  const [serverError, setServerError] = useState(null)
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    if (!open) return
    setErrors({})
    setServerError(null)
    if (contact) {
      setForm({ name: contact.name || '', role: contact.role || '', phone: contact.phone || '', email: contact.email || '', is_primary: !!contact.is_primary, active: contact.active !== false })
    } else {
      setForm({ name: '', role: '', phone: '', email: '', is_primary: false, active: true })
    }
  }, [open, contact])
  const submit = async () => {
    const errs = validateContact(form)
    setErrors(errs)
    if (Object.keys(errs).length) return
    setBusy(true)
    setServerError(null)
    try {
      const payload = { name: form.name.trim(), role: form.role.trim() || null, phone: form.phone.trim() || null, email: form.email.trim() || null, is_primary: !!form.is_primary, active: !!form.active }
      let res
      if (editing) {
        res = await api.updateContact(contact.id, payload)
      } else {
        res = await api.addContact(customerId, payload)
      }
      ctx.toast('success', editing ? '联系人已更新' : '联系人已添加')
      if (onDone) onDone(res || {})
    } catch (e) {
      if (e && e.status === 422 && Array.isArray(e.errors)) {
        const fe = {}
        e.errors.forEach((f) => {
          if (f && f.field) fe[f.field === 'contact' ? 'contact' : f.field] = f.message || f.reason || '校验失败'
        })
        setErrors(fe)
      }
      setServerError(e)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Drawer
      open={open}
      title={editing ? '编辑联系人' : '添加联系人'}
      subtitle="同一客户仅允许一位主联系人；至少保留一位有效联系人。"
      icon="user"
      size="md"
      onClose={onClose}
      footer={
        <Fragment>
          <Button onClick={onClose} disabled={busy}>
            取消
          </Button>
          <Button variant="primary" icon="check" loading={busy} onClick={submit}>
            保存联系人
          </Button>
        </Fragment>
      }
    >
      <Field label="姓名" htmlFor="xs-ct-d-name" required error={errors.name}>
        <Input id="xs-ct-d-name" value={form.name} invalid={!!errors.name} onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))} placeholder="联系人姓名" autoFocus />
      </Field>
      <Field label="职位/角色" htmlFor="xs-ct-d-role">
        <Input id="xs-ct-d-role" value={form.role} onChange={(e) => setForm((f) => ({ ...f, role: e.target.value }))} placeholder="例如：采购经理" />
      </Field>
      <Field label="电话" htmlFor="xs-ct-d-phone" error={errors.phone || (errors.contact && !form.phone && !form.email ? '请填写电话或邮箱' : '')}>
        <Input id="xs-ct-d-phone" value={form.phone} invalid={!!errors.phone} onChange={(e) => setForm((f) => ({ ...f, phone: e.target.value }))} placeholder="手机或座机" inputMode="tel" />
      </Field>
      <Field label="邮箱" htmlFor="xs-ct-d-email" error={errors.email}>
        <Input id="xs-ct-d-email" value={form.email} invalid={!!errors.email} onChange={(e) => setForm((f) => ({ ...f, email: e.target.value }))} placeholder="name@company.com" inputMode="email" />
      </Field>
      <Checkbox
        id="xs-ct-d-primary"
        checked={!!form.is_primary}
        onChange={(v) => setForm((f) => ({ ...f, is_primary: v }))}
        label="设为主联系人"
        hint="保存后其他联系人会自动取消主联系人标记（若停用当前主联系人，请先指定新的主联系人）。"
      />
      {editing ? (
        <Checkbox
          id="xs-ct-d-active"
          checked={!!form.active}
          onChange={(v) => setForm((f) => ({ ...f, active: v }))}
          label="有效联系人"
          hint="停用后不计入有效联系人；不能停用最后一位有效联系人。"
        />
      ) : null}
      {serverError ? (
        <Notice tone="danger" title="保存失败">
          {errorText(serverError)}
          {errorMeta(serverError) ? <div className="xs-small xs-mono">{errorMeta(serverError)}</div> : null}
        </Notice>
      ) : null}
    </Drawer>
  )
}

function FollowupDrawer({ open, ctx, customerId, contacts, followup, onClose, onDone }) {
  const editing = !!followup
  const [form, setForm] = useState({ channel: 'phone', summary: '', next_action: '', next_action_at: '', status: 'recorded', contact_id: '', occurred_at: '' })
  const [errors, setErrors] = useState({})
  const [serverError, setServerError] = useState(null)
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    if (!open) return
    setErrors({})
    setServerError(null)
    if (followup) {
      setForm({
        channel: followup.channel || 'phone',
        summary: followup.summary || '',
        next_action: followup.next_action || '',
        next_action_at: toLocalInput(followup.next_action_at),
        status: followup.status || 'recorded',
        contact_id: followup.contact_id || '',
        occurred_at: toLocalInput(followup.occurred_at),
      })
    } else {
      setForm({ channel: 'phone', summary: '', next_action: '', next_action_at: '', status: 'recorded', contact_id: '', occurred_at: toLocalInput(new Date().toISOString()) })
    }
  }, [open, followup])
  const submit = async () => {
    const errs = {}
    if (!form.summary.trim()) errs.summary = '跟进摘要必填'
    if (form.status === 'pending' && !form.next_action_at) errs.next_action_at = '待跟进状态需要填写下次跟进时间'
    if (Object.keys(errs).length) {
      setErrors(errs)
      return
    }
    setBusy(true)
    setServerError(null)
    try {
      let res
      if (editing) {
        res = await api.updateFollowup(followup.id, {
          summary: form.summary.trim(),
          next_action: form.next_action.trim() || null,
          next_action_at: fromLocalInput(form.next_action_at),
          status: form.status,
        })
      } else {
        res = await api.addFollowup(customerId, {
          channel: form.channel || null,
          summary: form.summary.trim(),
          next_action: form.next_action.trim() || null,
          next_action_at: fromLocalInput(form.next_action_at),
          occurred_at: fromLocalInput(form.occurred_at) || null,
          contact_id: form.contact_id || null,
          status: form.status,
        })
      }
      ctx.toast('success', editing ? '跟进记录已更新' : '跟进记录已保存')
      if (onDone) onDone(res || {})
    } catch (e) {
      if (e && e.status === 422 && Array.isArray(e.errors)) {
        const fe = {}
        e.errors.forEach((f) => {
          if (f && f.field) fe[f.field] = f.message || f.reason || '校验失败'
        })
        setErrors(fe)
      }
      setServerError(e)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Drawer
      open={open}
      title={editing ? '编辑跟进记录' : '记录跟进'}
      subtitle="渠道、摘要与下次跟进安排；待跟进且超过计划时间会标记为逾期。"
      icon="message"
      size="md"
      onClose={onClose}
      footer={
        <Fragment>
          <Button onClick={onClose} disabled={busy}>
            取消
          </Button>
          <Button variant="primary" icon="check" loading={busy} onClick={submit}>
            保存跟进
          </Button>
        </Fragment>
      }
    >
      {!editing ? (
        <Field label="渠道" htmlFor="xs-fu-channel">
          <Select id="xs-fu-channel" value={form.channel} onChange={(e) => setForm((f) => ({ ...f, channel: e.target.value }))}>
            {CHANNELS.map(([v, l]) => (
              <option key={v} value={v}>
                {l}
              </option>
            ))}
          </Select>
        </Field>
      ) : null}
      <Field label="跟进摘要" htmlFor="xs-fu-summary" required error={errors.summary}>
        <Textarea id="xs-fu-summary" rows={4} value={form.summary} invalid={!!errors.summary} onChange={(e) => { setForm((f) => ({ ...f, summary: e.target.value })); setErrors((x) => ({ ...x, summary: '' })) }} placeholder="沟通内容、客户反馈、关键约束与待办…" autoFocus />
      </Field>
      <Field label="下一步行动" htmlFor="xs-fu-next">
        <Input id="xs-fu-next" value={form.next_action} onChange={(e) => setForm((f) => ({ ...f, next_action: e.target.value }))} placeholder="例如：寄样 / 安排试模 / 补充阻燃测试报告" />
      </Field>
      <div className="xs-form-grid">
        <Field label="下次跟进时间" htmlFor="xs-fu-nextat" error={errors.next_action_at} hint="填写后可按“待跟进”跟踪，到期未完成会标记逾期">
          <Input id="xs-fu-nextat" type="datetime-local" value={form.next_action_at} invalid={!!errors.next_action_at} onChange={(e) => { setForm((f) => ({ ...f, next_action_at: e.target.value })); setErrors((x) => ({ ...x, next_action_at: '' })) }} />
        </Field>
        <Field label="跟进状态" htmlFor="xs-fu-status">
          <Select id="xs-fu-status" value={form.status} onChange={(e) => setForm((f) => ({ ...f, status: e.target.value }))}>
            <option value="recorded">已记录</option>
            <option value="pending">待跟进</option>
            <option value="done">已完成</option>
          </Select>
        </Field>
      </div>
      {!editing ? (
        <div className="xs-form-grid">
          <Field label="发生时间" htmlFor="xs-fu-occurred">
            <Input id="xs-fu-occurred" type="datetime-local" value={form.occurred_at} onChange={(e) => setForm((f) => ({ ...f, occurred_at: e.target.value }))} />
          </Field>
          <Field label="关联联系人（可选）" htmlFor="xs-fu-contact">
            <Select id="xs-fu-contact" value={form.contact_id} onChange={(e) => setForm((f) => ({ ...f, contact_id: e.target.value }))}>
              <option value="">不指定</option>
              {(contacts || []).filter((c) => c.active !== false).map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                  {c.is_primary ? '（主联系人）' : ''}
                </option>
              ))}
            </Select>
          </Field>
        </div>
      ) : null}
      {serverError ? (
        <Notice tone="danger" title="保存失败">
          {errorText(serverError)}
          {errorMeta(serverError) ? <div className="xs-small xs-mono">{errorMeta(serverError)}</div> : null}
        </Notice>
      ) : null}
    </Drawer>
  )
}

function EditCustomerDrawer({ open, ctx, customer, users, onClose, onDone }) {
  const [form, setForm] = useState({ name: '', uscc: '', industry: '', region: '', owner_id: '', source: '', notes: '' })
  const [errors, setErrors] = useState({})
  const [serverError, setServerError] = useState(null)
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    if (!open || !customer) return
    setErrors({})
    setServerError(null)
    setForm({
      name: customer.name || '',
      uscc: customer.uscc && !String(customer.uscc).includes('*') ? customer.uscc : '',
      industry: customer.industry || '',
      region: customer.region || '',
      owner_id: customer.owner_id || '',
      source: customer.source || '',
      notes: customer.notes || '',
    })
  }, [open, customer])
  const submit = async () => {
    const errs = {}
    if (!form.name.trim()) errs.name = '客户名称必填'
    if (form.uscc && !/^[0-9A-HJ-NPQRTUWXY]{18}$/.test(form.uscc.trim().toUpperCase())) errs.uscc = '信用代码需为 18 位数字/大写字母'
    setErrors(errs)
    if (Object.keys(errs).length) return
    setBusy(true)
    setServerError(null)
    try {
      const payload = {
        name: form.name.trim(),
        industry: form.industry.trim() || null,
        region: form.region.trim() || null,
        owner_id: form.owner_id || null,
        source: form.source.trim() || null,
        notes: form.notes.trim() || null,
        expected_version: customer.version_no,
      }
      // 脱敏显示时留空表示不修改信用代码；仅在有完整值时提交。
      if (form.uscc && form.uscc.trim()) payload.uscc = form.uscc.trim().toUpperCase()
      const res = await api.updateCustomer(customer.id, payload)
      ctx.toast('success', '客户基本信息已更新')
      if (onDone) onDone(res || {})
    } catch (e) {
      if (e && e.status === 409 && e.code === 'DUPLICATE_USCC') {
        setErrors({ uscc: '统一社会信用代码已存在' })
      } else if (e && e.status === 422 && Array.isArray(e.errors)) {
        const fe = {}
        e.errors.forEach((f) => {
          if (f && f.field) fe[f.field] = f.message || f.reason || '校验失败'
        })
        setErrors(fe)
      }
      setServerError(e)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Drawer
      open={open}
      title="编辑基本信息"
      subtitle="变更会记录版本、操作人与审计；不会覆盖历史方案引用。"
      icon="edit"
      size="md"
      onClose={onClose}
      footer={
        <Fragment>
          <Button onClick={onClose} disabled={busy}>
            取消
          </Button>
          <Button variant="primary" icon="check" loading={busy} onClick={submit}>
            保存修改
          </Button>
        </Fragment>
      }
    >
      <Field label="客户名称" htmlFor="xs-ec-name" required error={errors.name}>
        <Input id="xs-ec-name" value={form.name} invalid={!!errors.name} onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))} autoFocus />
      </Field>
      <Field label="统一社会信用代码" htmlFor="xs-ec-uscc" error={errors.uscc} hint={customer && customer.uscc_masked && customer.uscc !== customer.uscc_masked ? `当前仅显示脱敏值：${customer.uscc_masked}` : undefined}>
        <Input id="xs-ec-uscc" value={form.uscc} invalid={!!errors.uscc} maxLength={18} onChange={(e) => setForm((f) => ({ ...f, uscc: e.target.value.toUpperCase() }))} />
      </Field>
      <div className="xs-form-grid">
        <Field label="行业" htmlFor="xs-ec-industry">
          <Input id="xs-ec-industry" value={form.industry} onChange={(e) => setForm((f) => ({ ...f, industry: e.target.value }))} />
        </Field>
        <Field label="地区" htmlFor="xs-ec-region">
          <Input id="xs-ec-region" value={form.region} onChange={(e) => setForm((f) => ({ ...f, region: e.target.value }))} />
        </Field>
        <Field label="负责人" htmlFor="xs-ec-owner">
          <Select id="xs-ec-owner" value={form.owner_id} onChange={(e) => setForm((f) => ({ ...f, owner_id: e.target.value }))}>
            <option value="">未分配</option>
            {(users || []).map((u) => (
              <option key={u.id} value={u.id}>
                {u.name}
                {u.role_label || u.role ? `（${u.role_label || ROLE_LABELS[u.role] || u.role}）` : ''}
              </option>
            ))}
            {form.owner_id && !(users || []).some((u) => u.id === form.owner_id) ? <option value={form.owner_id}>{form.owner_id}</option> : null}
          </Select>
        </Field>
        <Field label="来源" htmlFor="xs-ec-source">
          <Input id="xs-ec-source" value={form.source} onChange={(e) => setForm((f) => ({ ...f, source: e.target.value }))} />
        </Field>
      </div>
      <Field label="备注" htmlFor="xs-ec-notes">
        <Textarea id="xs-ec-notes" rows={3} value={form.notes} onChange={(e) => setForm((f) => ({ ...f, notes: e.target.value }))} />
      </Field>
      {serverError ? (
        <Notice tone="danger" title="保存失败">
          {errorText(serverError)}
          {errorMeta(serverError) ? <div className="xs-small xs-mono">{errorMeta(serverError)}</div> : null}
        </Notice>
      ) : null}
    </Drawer>
  )
}

export function CustomerDetailPage({ ctx, id }) {
  const res = useResource(() => api.customer(id), [id, ctx.pageNonce])
  const data = res.data
  const [dlg, setDlg] = useState(null)
  const [contactDrawer, setContactDrawer] = useState(null) // {contact} or {}
  const [followupDrawer, setFollowupDrawer] = useState(null)
  const [editOpen, setEditOpen] = useState(false)
  const [ownerUsers, setOwnerUsers] = useState(ctx.users || [])
  useEffect(() => {
    if (ctx.users && ctx.users.length) {
      setOwnerUsers(ctx.users)
    } else if (ctx.isAdmin) {
      api
        .users({ page_size: 100 })
        .then((d) => setOwnerUsers(listOf(d)))
        .catch(() => {})
    }
  }, [ctx.users, ctx.isAdmin])

  if (res.loading && !data) {
    return (
      <div className="xs-stack">
        <Skeleton width={180} height={14} />
        <Skeleton width="50%" height={32} />
        <Card>
          <LoadingBlock label="正在加载客户详情" rows={5} />
        </Card>
      </div>
    )
  }
  if (res.error && !data) {
    return (
      <div className="xs-stack">
        <PageHeader eyebrow="客户管理" title="客户详情" back={{ label: '返回客户列表', onClick: () => navigateTo('/customers') }} />
        <ErrorState error={res.error} title="客户详情加载失败" onRetry={res.reload} />
      </div>
    )
  }
  if (!data) return null

  const status = data.status
  const readOnly = !!data.read_only || status === 'archived' || status === 'merged'
  const canWrite = ctx.can('customers.write')
  const canArchive = ctx.can('customers.archive')
  const canTransfer = ctx.can('customers.transfer')
  const canReq = ctx.can('requirements.write')
  const contacts = data.contacts || []
  const followUps = data.follow_ups || []
  const requirements = data.requirements || []
  const now = Date.now()

  const onActionDone = (payload, type) => {
    setDlg(null)
    if (type === 'merge' && payload && payload.id) {
      ctx.toast('success', '已跳转到合并后的主档客户')
      navigateTo(`/customers/${payload.id}`)
      return
    }
    res.reload()
  }

  return (
    <Fragment>
      <PageHeader
        eyebrow={`客户管理 / 客户档案${data.code ? ` · ${data.code}` : ''}`}
        title={data.name}
        description={
          <span className="xs-row xs-row--tight">
            <StatusBadge map={CUSTOMER_STATUS} status={status} fallback={data.status_label} />
            <span>{data.region || '未填地区'}</span>
            <span>·</span>
            <span>{data.industry || '未填行业'}</span>
            <span>·</span>
            <span>负责人 {data.owner_name || '未分配'}</span>
          </span>
        }
        back={{ label: '返回客户列表', onClick: () => navigateTo('/customers') }}
        actions={
          <Fragment>
            {canReq && !readOnly ? (
              <a className="xs-btn xs-btn--primary" href={`#/requirements?customer=${encodeURIComponent(data.id)}&new=1`}>
                <Icon name="plus" size={16} />
                <span className="xs-btn__label">新增需求</span>
              </a>
            ) : null}
            {canWrite && !readOnly ? (
              <Button icon="message" onClick={() => setFollowupDrawer({})}>
                记录跟进
              </Button>
            ) : null}
            {canWrite && !readOnly ? (
              <Button icon="edit" onClick={() => setEditOpen(true)}>
                编辑
              </Button>
            ) : null}
            <ActionsMenu
              label="客户更多操作"
              buttonLabel="更多"
              items={[
                { label: '返回列表', icon: 'arrowLeft', onClick: () => navigateTo('/customers') },
                { label: '刷新详情', icon: 'refresh', onClick: res.reload },
                { divider: true },
                canArchive && !readOnly
                  ? { label: '归档客户', icon: 'archive', danger: true, onClick: () => setDlg({ type: 'archive', customer: data }) }
                  : { label: '归档客户', icon: 'archive', disabled: true, hint: readOnly ? '已归档/已合并客户只读' : '需要客户归档权限' },
                canTransfer && !readOnly
                  ? { label: '转移归属', icon: 'transfer', onClick: () => setDlg({ type: 'transfer', customer: data }) }
                  : { label: '转移归属', icon: 'transfer', disabled: true, hint: readOnly ? '已归档/已合并客户只读' : '需要客户转移权限' },
                ctx.isAdmin && !readOnly
                  ? { label: '合并客户', icon: 'merge', danger: true, onClick: () => setDlg({ type: 'merge', customer: data }) }
                  : { label: '合并客户', icon: 'merge', disabled: true, hint: readOnly ? '已归档/已合并客户只读' : '仅管理员可合并' },
              ]}
            />
          </Fragment>
        }
      />

      {readOnly ? (
        <div style={{ marginBottom: 16 }}>
          <Notice tone="warning" title={status === 'merged' ? '该客户已合并，记录只读' : '该客户已归档，记录只读'}>
            {status === 'merged' && data.merged_into && data.merged_into.id ? (
              <span>
                已并入 <a href={`#/customers/${data.merged_into.id}`}>{data.merged_into.name}</a>。
              </span>
            ) : null}
            历史联系人、跟进与需求引用仍保留；如需继续跟进，请在合并后的主档客户中操作，或由管理员处理恢复/转移。
          </Notice>
        </div>
      ) : null}
      {data.merged_from ? (
        <div style={{ marginBottom: 16 }}>
          <Notice tone="info" title="该客户合并了其他客户">
            <span>
              已合并来源：{data.merged_from.name || data.merged_from.id}
              {data.merged_from.reason ? `；原因：${data.merged_from.reason}` : ''}
              {data.merged_from.merged_at ? `；时间：${fmtDateTime(data.merged_from.merged_at)}` : ''}
            </span>
          </Notice>
        </div>
      ) : null}

      <div className="xs-detail-grid xs-detail-grid--2">
        <div className="xs-stack">
          <Card
            title={`联系人（${contacts.filter((c) => c.active !== false).length} 位有效）`}
            subtitle="主联系人用于默认联络；编辑在右侧抽屉完成。"
            actions={canWrite && !readOnly ? <Button size="sm" icon="plus" onClick={() => setContactDrawer({})}>添加联系人</Button> : null}
          >
            {!contacts.length ? (
              <EmptyState
                icon="user"
                title="还没有联系人"
                description="每个客户至少应保留一位有效联系人，用于默认联络与跟进关联。"
                action={canWrite && !readOnly ? <Button variant="primary" icon="plus" onClick={() => setContactDrawer({})}>添加联系人</Button> : null}
                compact
              />
            ) : (
              <div className="xs-list">
                {contacts.map((c) => (
                  <div className="xs-list__item" key={c.id}>
                    <span className="xs-avatar xs-avatar--soft" style={{ width: 36, height: 36 }} aria-hidden="true">
                      {String(c.name || '?').slice(0, 1)}
                    </span>
                    <div className="xs-list__main">
                      <div className="xs-list__title">
                        {c.name}
                        {c.is_primary && c.active !== false ? <Badge tone="accent" className="" >主联系人</Badge> : null}
                        {c.active === false ? <Badge tone="neutral">已停用</Badge> : null}
                      </div>
                      <div className="xs-list__meta">
                        <span>{c.role || '职位未填'}</span>
                        {c.phone ? (
                          <span>
                            <Icon name="phone" size={12} /> {c.phone}
                          </span>
                        ) : null}
                        {c.email ? (
                          <span>
                            <Icon name="mail" size={12} /> {c.email}
                          </span>
                        ) : null}
                      </div>
                    </div>
                    {canWrite && !readOnly ? (
                      <div className="xs-list__side">
                        <Button size="sm" variant="ghost" icon="edit" onClick={() => setContactDrawer({ contact: c })}>
                          编辑
                        </Button>
                      </div>
                    ) : null}
                  </div>
                ))}
              </div>
            )}
          </Card>

          <Card
            title={`跟进记录（${followUps.length}）`}
            subtitle="按发生时间倒序；待跟进且已超过计划时间会标记为逾期。"
            actions={canWrite && !readOnly ? <Button size="sm" icon="plus" onClick={() => setFollowupDrawer({})}>记录跟进</Button> : null}
          >
            {!followUps.length ? (
              <EmptyState
                icon="message"
                title="还没有跟进记录"
                description="记录每次沟通的渠道、摘要与下一步安排，形成可追溯的客户时间线。"
                action={canWrite && !readOnly ? <Button variant="primary" icon="plus" onClick={() => setFollowupDrawer({})}>记录跟进</Button> : null}
                compact
              />
            ) : (
              <ol className="xs-timeline">
                {followUps.map((f) => {
                  const overdue = f.status === 'pending' && f.next_action_at && new Date(f.next_action_at).getTime() < now
                  return (
                    <li className={cx('xs-timeline__item', overdue ? 'xs-timeline__item--overdue' : f.status === 'pending' ? 'xs-timeline__item--active' : '')} key={f.id}>
                      <div className="xs-timeline__head">
                        <div className="xs-timeline__title">
                          {labelOf(CHANNEL_LABELS, f.channel, f.channel || '跟进')} · {f.contact_name || '未指定联系人'}
                          <span style={{ marginLeft: 6 }}>
                            <StatusBadge map={FOLLOWUP_STATUS} status={f.status} fallback={f.status_label} />
                          </span>
                          {overdue ? <Badge tone="danger">已逾期</Badge> : null}
                        </div>
                        <div className="xs-row xs-row--tight">
                          <span className="xs-timeline__time">{fmtDateTime(f.occurred_at || f.created_at)}</span>
                          {canWrite && !readOnly ? (
                            <Button size="sm" variant="ghost" icon="edit" onClick={() => setFollowupDrawer({ followup: f })} aria-label="编辑跟进记录">
                              编辑
                            </Button>
                          ) : null}
                        </div>
                      </div>
                      <div className="xs-timeline__body">{f.summary}</div>
                      <div className="xs-timeline__meta">
                        {f.next_action ? (
                          <span>
                            <Icon name="arrowRight" size={12} /> 下一步：{f.next_action}
                            {f.next_action_at ? `（${fmtDateTime(f.next_action_at)}）` : ''}
                          </span>
                        ) : null}
                        {f.created_by_name ? <span>记录人 {f.created_by_name}</span> : null}
                      </div>
                    </li>
                  )
                })}
              </ol>
            )}
          </Card>
        </div>

        <div className="xs-stack">
          <Card title="基本信息" subtitle={`版本 v${data.version_no ?? 1} · 最近更新 ${fmtRelative(data.updated_at)}`}>
            <DetailList
              columns={1}
              items={[
                { label: '客户名称', value: data.name },
                { label: '统一社会信用代码', value: data.uscc || data.uscc_masked || '—' },
                { label: '行业 / 地区', value: `${data.industry || '—'} / ${data.region || '—'}` },
                { label: '负责人', value: data.owner_name || data.owner_id || '未分配' },
                { label: '来源', value: data.source || '—' },
                { label: '创建时间', value: fmtDateTime(data.created_at) },
                { label: '最近更新', value: fmtDateTime(data.updated_at) },
                { label: '备注', value: data.notes || '—', wide: true },
              ]}
            />
          </Card>

          <Card
            title={`历史需求与方案（${requirements.length}）`}
            actions={canReq && !readOnly ? <a className="xs-btn xs-btn--ghost xs-btn--compact" href={`#/requirements?customer=${encodeURIComponent(data.id)}&new=1`}>新增需求 <Icon name="arrowRight" size={13} /></a> : null}
          >
            {!requirements.length ? (
              <EmptyState
                icon="file"
                title="还没有历史需求"
                description="从客户发起需求后，会在此汇总需求状态、版本与最新方案入口。"
                action={canReq && !readOnly ? <a className="xs-btn xs-btn--primary" href={`#/requirements?customer=${encodeURIComponent(data.id)}&new=1`}><Icon name="plus" size={16} /> 新增需求</a> : null}
                compact
              />
            ) : (
              <div className="xs-list">
                {requirements.map((r) => {
                  const st = REQ_STATUS[r.status]
                  const prog = Number(r.progress)
                  const pct = isNaN(prog) ? null : prog <= 1 && prog > 0 ? Math.round(prog * 100) : Math.max(0, Math.min(100, Math.round(prog)))
                  return (
                    <div className="xs-list__item" key={r.id}>
                      <div className="xs-list__main">
                        <div className="xs-list__title">
                          <a href={`#/requirements/${r.id}`}>{r.title || r.code || '未命名需求'}</a>
                        </div>
                        <div className="xs-list__meta">
                          {r.code ? <span className="xs-mono">{r.code}</span> : null}
                          <StatusBadge map={REQ_STATUS} status={r.status} fallback={r.status_label || (st && st.label)} />
                          {r.current_version ? <span className="xs-tag">{r.current_version}</span> : null}
                          {r.route_code ? <span className="xs-tag">{r.route_code}</span> : null}
                          <span>{fmtRelative(r.updated_at)}</span>
                        </div>
                        {pct !== null ? <Progress value={pct} showValue={false} height={4} className="" style={{ marginTop: 6 }} /> : null}
                        <div className="xs-row" style={{ marginTop: 6 }}>
                          {r.latest_scheme_id ? (
                            <a className="xs-btn xs-btn--secondary xs-btn--compact" href={`#/requirements/${r.id}/solutions/${r.latest_scheme_id}`}>
                              查看方案
                            </a>
                          ) : null}
                          <a className="xs-btn xs-btn--ghost xs-btn--compact" href={`#/requirements/${r.id}`}>
                            查看需求
                          </a>
                        </div>
                      </div>
                    </div>
                  )
                })}
              </div>
            )}
          </Card>
        </div>
      </div>

      <ContactDrawer
        open={!!contactDrawer}
        ctx={ctx}
        customerId={id}
        contact={contactDrawer && contactDrawer.contact}
        onClose={() => setContactDrawer(null)}
        onDone={() => {
          setContactDrawer(null)
          res.reload()
        }}
      />
      <FollowupDrawer
        open={!!followupDrawer}
        ctx={ctx}
        customerId={id}
        contacts={contacts}
        followup={followupDrawer && followupDrawer.followup}
        onClose={() => setFollowupDrawer(null)}
        onDone={() => {
          setFollowupDrawer(null)
          res.reload()
        }}
      />
      <EditCustomerDrawer
        open={editOpen}
        ctx={ctx}
        customer={data}
        users={ownerUsers}
        onClose={() => setEditOpen(false)}
        onDone={() => {
          setEditOpen(false)
          res.reload()
        }}
      />
      <CustomerActionDialogs ctx={ctx} action={dlg} onClose={() => setDlg(null)} onDone={onActionDone} />
    </Fragment>
  )
}

export function CustomersPage({ ctx, mode = 'list', id }) {
  if (mode === 'new') return <CustomerNewPage ctx={ctx} />
  if (mode === 'detail') return <CustomerDetailPage ctx={ctx} id={id} />
  return <CustomerListPage ctx={ctx} />
}
