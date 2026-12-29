// 导入向导：1 选择类型与文件 → 2 预检与列映射/去重策略/同步异步 → 3 结果与进度（轮询、暂停/恢复/取消/重试、回执下载）。
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { h, Fragment } from './jsx.js'
import { api, errorMeta, errorText, genKey, saveBlob } from './api.js'
import { Icon } from './icons.jsx'
import {
  Badge,
  Button,
  CopyText,
  ErrorState,
  Field,
  LoadingBlock,
  Modal,
  Notice,
  Progress,
  Select,
  StatusBadge,
  Stepper,
  TableWrap,
  cx,
} from './ui.jsx'
import { IMPORT_KINDS, IMPORT_STATUS, fmtBytes, fmtDateTime, fmtElapsed, fmtRelative, labelOf, listOf } from './util.js'

const STEPS = ['选择类型与文件', '预检与列映射', '提交与进度/回执']
const DEDUPE_OPTIONS = [
  ['skip', '跳过重复', '同键同值跳过；同键异值进入待人工确认（默认）'],
  ['overwrite_draft', '覆盖草稿', '仅覆盖草稿/待审记录；已发布版本永不覆盖'],
  ['new_version', '创建新版本', '同键异值创建新版本/待审，不覆盖旧有效版本'],
  ['manual', '冲突人工确认', '所有冲突行暂存待人工确认，不自动写入'],
]
const MODE_OPTIONS = [
  ['auto', '自动（推荐）', '行数与大小均不超过阈值时同步执行，否则自动转为后台异步任务'],
  ['sync', '同步执行', '立即返回回执；超过阈值时服务端会拒绝或转异步'],
  ['async', '后台异步', '创建后台任务并返回任务 ID，可离开页面后按任务 ID 恢复'],
]
const POLL_STATUS = ['queued', 'running', 'paused']
const ACCEPT = '.csv,.xlsx,.xls'

function jobStatus(job) {
  return job && job.status ? job.status : ''
}
function statusTone(job) {
  return (IMPORT_STATUS[jobStatus(job)] || {}).tone || 'neutral'
}
function statsOf(job) {
  const j = job || {}
  const s = j.stats || {}
  return {
    total: s.total ?? j.row_count ?? 0,
    processed: s.processed ?? j.processed_rows ?? 0,
    created: s.created ?? 0,
    updated: s.updated ?? 0,
    duplicate: s.duplicate ?? 0,
    compliance_failed: s.compliance_failed ?? 0,
    pending: s.pending_confirmation ?? s.pending ?? 0,
    errors: s.errors ?? 0,
    success: s.success ?? 0,
  }
}
function isTerminal(job) {
  return ['succeeded', 'partial', 'failed', 'cancelled'].includes(jobStatus(job))
}

export function ImportWizard({ open, ctx, initialKind = 'property', resumeJobId = '', recentJobs = [], onClose, onJob, onComplete }) {
  const [step, setStep] = useState(1)
  const [kind, setKind] = useState(initialKind)
  const [file, setFile] = useState(null)
  const [drag, setDrag] = useState(false)
  const [precheck, setPrecheck] = useState(null)
  const [precheckJob, setPrecheckJob] = useState(null)
  const [mapping, setMapping] = useState({}) // canonical -> raw header
  const [dedupe, setDedupe] = useState('skip')
  const [mode, setMode] = useState('auto')
  const [job, setJob] = useState(null)
  const [busy, setBusy] = useState('') // load | precheck | commit | action | template
  const [uploadProgress, setUploadProgress] = useState(0)
  const [error, setError] = useState(null)
  const [pollError, setPollError] = useState(null)
  const [receiptBusy, setReceiptBusy] = useState('')
  const inputRef = useRef(null)
  const notifiedRef = useRef(new Set())
  const idemRef = useRef(null)

  const resetAll = useCallback(() => {
    setStep(1)
    setKind(initialKind)
    setFile(null)
    setPrecheck(null)
    setPrecheckJob(null)
    setMapping({})
    setDedupe('skip')
    setMode('auto')
    setJob(null)
    setBusy('')
    setUploadProgress(0)
    setError(null)
    setPollError(null)
    idemRef.current = null
    notifiedRef.current = new Set()
  }, [initialKind])

  const loadJob = useCallback(
    async (jobId) => {
      setBusy('load')
      setError(null)
      setPollError(null)
      try {
        const d = await api.importJob(jobId)
        if (!d || !d.id) throw new Error('未找到导入任务')
        setJob(d)
        setKind(d.kind || kind)
        if (d.status === 'precheck' && d.precheck) {
          setPrecheck(d.precheck)
          setPrecheckJob(d)
          initMapping(d.precheck)
          setStep(2)
        } else {
          setPrecheck(d.precheck || null)
          if (d.mapping_json) setMapping(Object.fromEntries(Object.entries(d.mapping_json || {}).map(([raw, can]) => [can, raw])))
          setDedupe(d.dedupe_policy || 'skip')
          if (d.precheck) setPrecheckJob({ id: d.id, precheck: d.precheck })
          setStep(3)
          if (POLL_STATUS.includes(d.status)) {
            notifiedRef.current = new Set()
            if (onJob) onJob(d.id, d)
          }
        }
        return d
      } catch (e) {
        setError(e)
        return null
      } finally {
        setBusy('')
      }
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [kind, onJob],
  )

  const initMapping = (pc) => {
    const m = {}
    Object.keys((pc && pc.suggested_mapping) || {}).forEach((raw) => {
      const can = pc.suggested_mapping[raw]
      if (can) m[can] = raw
    })
    ;(pc && pc.required_columns ? pc.required_columns : []).forEach((c) => {
      if (m[c] === undefined) m[c] = ''
    })
    setMapping(m)
  }

  // 打开：重置于初始状态，或按任务 ID 恢复
  useEffect(() => {
    if (!open) return
    resetAll()
    if (resumeJobId) {
      loadJob(resumeJobId)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, resumeJobId])

  const targets = useMemo(() => {
    const pc = precheck || {}
    const set = new Set()
    ;(pc.required_columns || []).forEach((c) => set.add(c))
    Object.values(pc.suggested_mapping || {}).forEach((c) => c && set.add(c))
    Object.keys(mapping || {}).forEach((c) => set.add(c))
    return Array.from(set)
  }, [precheck, mapping])

  const missingRequired = useMemo(() => {
    const pc = precheck || {}
    return (pc.required_columns || []).filter((c) => !mapping[c])
  }, [precheck, mapping])

  const columns = (precheck && precheck.columns) || []

  // 轮询运行中的任务
  useEffect(() => {
    if (!open) return undefined
    if (!job || !job.id) return undefined
    if (!POLL_STATUS.includes(job.status)) return undefined
    let stopped = false
    let timer = null
    const tick = async () => {
      if (stopped) return
      try {
        const d = await api.importJob(job.id)
        if (stopped) return
        if (d && d.id) {
          setJob(d)
          setPollError(null)
          if (!POLL_STATUS.includes(d.status)) {
            const key = `${d.id}:${d.status}`
            if (!notifiedRef.current.has(key)) {
              notifiedRef.current.add(key)
              const msg = d.status === 'succeeded' ? '导入已完成' : d.status === 'partial' ? '导入部分成功：存在未通过/待确认行' : d.status === 'failed' ? '导入失败，旧有效版本未被覆盖' : '导入任务已取消'
              ctx.toast(d.status === 'succeeded' ? 'success' : d.status === 'partial' ? 'warning' : d.status === 'failed' ? 'error' : 'info', msg, d.error_message ? { detail: d.error_message } : undefined)
            }
            if (onComplete) onComplete(d)
            return
          }
        }
      } catch (e) {
        if (!stopped) setPollError(e)
      }
      if (!stopped) timer = window.setTimeout(tick, 800)
    }
    timer = window.setTimeout(tick, 800)
    return () => {
      stopped = true
      if (timer) window.clearTimeout(timer)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, job && job.id, job && job.status])

  const downloadTemplate = async (fmt) => {
    setBusy('template')
    setError(null)
    try {
      const res = await api.importTemplate(kind, fmt)
      saveBlob(res.blob, `${kind}-template.${fmt}`)
      ctx.toast('success', `已下载${labelOf(Object.fromEntries(IMPORT_KINDS.map((k) => [k.value, k.label])), kind, kind)}导入模板（${fmt.toUpperCase()}）`)
    } catch (e) {
      setError(e)
      ctx.toast('error', `模板下载失败：${errorText(e)}`, { error: e })
    } finally {
      setBusy('')
    }
  }

  const pickFile = (f) => {
    if (!f) return
    const ext = (f.name.split('.').pop() || '').toLowerCase()
    if (!['csv', 'xlsx', 'xls'].includes(ext)) {
      setError({ _local: true, message: `不支持的文件类型 .${ext}；请选择 .csv / .xlsx / .xls 文件` })
      return
    }
    if (f.size > 50 * 1024 * 1024) {
      setError({ _local: true, message: '文件超过 50 MB 上限，请拆分后导入' })
      return
    }
    if (f.size === 0) {
      setError({ _local: true, message: '文件为空，请重新选择' })
      return
    }
    setFile(f)
    setError(null)
  }

  const runPrecheck = async () => {
    if (busy) return
    if (!file) {
      setError({ _local: true, message: '请先选择要导入的文件（.csv / .xlsx / .xls）' })
      return
    }
    setBusy('precheck')
    setError(null)
    setUploadProgress(0)
    try {
      const d = await api.importPrecheck(kind, file, (p) => setUploadProgress(p))
      if (!d || !d.precheck) throw new Error('预检未返回结构信息，请检查文件格式是否与所选类型匹配')
      setPrecheckJob(d)
      setPrecheck(d.precheck)
      initMapping(d.precheck)
      setDedupe('skip')
      setMode(d.precheck.async_recommended ? 'auto' : 'auto')
      setStep(2)
      ctx.toast('success', `预检完成：共 ${d.precheck.row_count} 行，请核对列映射后提交`)
    } catch (e) {
      setError(e)
      ctx.toast('error', `预检失败：${errorText(e)}`, { error: e })
    } finally {
      setBusy('')
    }
  }

  const runCommit = async () => {
    if (busy || !precheckJob || !precheckJob.id) return
    if (missingRequired.length) {
      setError({ _local: true, message: `仍缺少必填列映射：${missingRequired.join('、')}` })
      return
    }
    setBusy('commit')
    setError(null)
    if (!idemRef.current) idemRef.current = genKey('import')
    try {
      const map = {}
      Object.keys(mapping || {}).forEach((can) => {
        const raw = mapping[can]
        if (raw) map[raw] = can
      })
      const d = await api.importCommit(precheckJob.id, { mapping: Object.keys(map).length ? map : undefined, dedupe_policy: dedupe, mode })
      idemRef.current = null
      if (!d || !d.id) throw new Error('提交未返回导入任务')
      setJob(d)
      setPrecheck(d.precheck || precheck)
      setStep(3)
      if (onJob) onJob(d.id, d)
      if (POLL_STATUS.includes(d.status)) {
        notifiedRef.current = new Set()
        ctx.toast('info', `导入任务已提交（${d.id}），正在后台处理`)
      } else if (d.status === 'succeeded') {
        ctx.toast('success', '导入已完成，可下载回执')
      } else if (d.status === 'partial') {
        ctx.toast('warning', '导入部分成功，请查看统计并下载错误/待确认回执')
      } else if (d.status === 'failed') {
        ctx.toast('error', '导入失败，请查看原因与错误回执；已发布版本未被覆盖')
      } else if (d.status === 'cancelled') {
        ctx.toast('info', '导入任务已取消')
      } else {
        ctx.toast('info', `导入任务状态：${d.status_label || d.status}`)
      }
      if (onComplete) onComplete(d)
    } catch (e) {
      setError(e)
      ctx.toast('error', `提交导入失败：${errorText(e)}`, { error: e })
    } finally {
      setBusy('')
    }
  }

  const runAction = async (action) => {
    if (busy || !job) return
    setBusy('action')
    setError(null)
    setPollError(null)
    try {
      const d = await api.importAction(job.id, action)
      if (!d || !d.id) throw new Error('操作未返回任务信息')
      const isRetry = action === 'retry' && d.id !== job.id
      setJob(d)
      if (isRetry) notifiedRef.current = new Set()
      if (onJob) onJob(d.id, d)
      const label = action === 'pause' ? '已请求暂停（在行边界生效）' : action === 'resume' ? '已恢复任务' : action === 'cancel' ? '已请求取消（在行边界生效，已处理结果保留回执）' : '已创建重试任务'
      ctx.toast(action === 'cancel' || action === 'pause' ? 'info' : 'success', label)
      if (isTerminal(d) && onComplete) onComplete(d)
    } catch (e) {
      setError(e)
      ctx.toast('error', `操作失败：${errorText(e)}`, { error: e })
    } finally {
      setBusy('')
    }
  }

  const downloadReceipt = async (type) => {
    if (!job || receiptBusy) return
    setReceiptBusy(type)
    setError(null)
    try {
      const res = await api.importReceipt(job.id, type)
      const label = { errors: '错误行', duplicates: '重复行', success: '成功行', pending: '待确认行', all: '全部行' }[type] || type
      saveBlob(res.blob, `import-${job.kind || 'data'}-${type}.csv`)
      ctx.toast('success', `已下载${label}回执`)
    } catch (e) {
      setError(e)
      ctx.toast('error', `回执下载失败：${errorText(e)}`, { error: e })
    } finally {
      setReceiptBusy('')
    }
  }

  const close = () => {
    if (busy === 'precheck' || busy === 'commit') return
    if (onClose) onClose()
  }

  const st = statsOf(job)
  const jobRunning = job && POLL_STATUS.includes(job.status)
  const pc = precheck || {}
  const thresholds = pc.thresholds || {}
  const kindLabel = labelOf(Object.fromEntries(IMPORT_KINDS.map((k) => [k.value, k.label])), kind, kind)

  return (
    <Modal
      open={open}
      title="导入数据"
      subtitle="预检不写主数据；提交后通过校验的行仅进入草稿/待审，不直接发布；失败不覆盖已发布版本"
      size="wideMax"
      icon="upload"
      onClose={close}
      dirty={step === 1 && !!file && busy !== 'precheck' && busy !== 'commit'}
      footer={
        <Fragment>
          {step === 1 ? (
            <Fragment>
              <Button onClick={close} disabled={!!busy}>
                取消
              </Button>
              <Button variant="primary" icon="search" loading={busy === 'precheck'} disabled={!!busy || !file} onClick={runPrecheck}>
                {busy === 'precheck' ? `预检中 ${uploadProgress}%` : '上传并预检'}
              </Button>
            </Fragment>
          ) : step === 2 ? (
            <Fragment>
              <Button onClick={() => setStep(1)} disabled={!!busy}>
                上一步
              </Button>
              <Button variant="primary" icon="check" loading={busy === 'commit'} disabled={!!busy || missingRequired.length > 0} onClick={runCommit}>
                确认并提交导入
              </Button>
            </Fragment>
          ) : (
            <Fragment>
              <Button icon="refresh" onClick={() => job && loadJob(job.id)} disabled={!!busy}>
                刷新状态
              </Button>
              <Button variant="primary" onClick={close}>
                关闭
              </Button>
            </Fragment>
          )}
        </Fragment>
      }
    >
      <div className="xs-stack xs-stack--sm">
        <Stepper steps={STEPS} current={step} label="导入步骤" />
        {busy === 'load' ? <LoadingBlock label="正在加载导入任务" rows={4} /> : null}

        {step === 1 ? (
          <div className="xs-stack xs-stack--sm">
            <div className="xs-row xs-row--between">
              <span className="xs-small xs-muted">
                当前模块建议的导入类型：<strong>{kindLabel}</strong>；可修改以导入其他资料。
              </span>
            </div>
            <div className="xs-form-grid">
              <Field label="资料类型" htmlFor="xs-imp-kind" required hint="产品/物性/配方/工艺/专利/文献各自有对应的标准模板列">
                <Select id="xs-imp-kind" value={kind} onChange={(e) => setKind(e.target.value)} disabled={!!busy}>
                  {IMPORT_KINDS.map((k) => (
                    <option key={k.value} value={k.value}>
                      {k.label}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="下载模板" htmlFor="xs-imp-template" hint="模板仅含表头；请按模板填列，避免缺少必填列">
                <div className="xs-row" id="xs-imp-template">
                  <Button size="sm" icon="download" loading={busy === 'template'} disabled={!!busy} onClick={() => downloadTemplate('csv')}>
                    模板 CSV
                  </Button>
                  <Button size="sm" icon="download" loading={busy === 'template'} disabled={!!busy} onClick={() => downloadTemplate('xlsx')}>
                    模板 XLSX
                  </Button>
                </div>
              </Field>
            </div>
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
                pickFile(e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0])
              }}
            >
              <input
                ref={inputRef}
                type="file"
                accept={ACCEPT}
                onClick={(e) => e.stopPropagation()}
                onChange={(e) => {
                  pickFile(e.target.files && e.target.files[0])
                  e.target.value = ''
                }}
                aria-label="选择要导入的 CSV 或 Excel 文件"
              />
              <span className="xs-dropzone__title">
                <Icon name="upload" size={16} /> {file ? `已选择：${file.name}` : '点击选择或拖拽文件到此处'}
              </span>
              <span className="xs-dropzone__hint">{file ? `${fmtBytes(file.size)} · 将先做预检，不写入主数据` : '支持 .xlsx / .xls / .csv（UTF-8 或 GBK 自动识别），单个 ≤ 50 MB'}</span>
            </div>
            {error && error._local ? <Notice tone="warning">{error.message}</Notice> : null}
            {error && !error._local ? <ErrorState error={error} title="操作失败" compact onRetry={file ? runPrecheck : undefined} /> : null}
            {busy === 'precheck' ? (
              <div>
                <Progress value={uploadProgress} label="正在上传并预检…" />
              </div>
            ) : null}
            <Notice tone="info" title="导入安全边界">
              预检阶段不写主数据；提交后通过校验的行以草稿/待审状态写入（source=import，不直接发布）；合规失败/错误行不写主数据并可下载回执。重复键与冲突按去重策略处理；失败/取消不会覆盖已发布版本。
            </Notice>
            {recentJobs && recentJobs.length ? (
              <div>
                <div className="xs-subsection__title">最近导入任务</div>
                <div className="xs-col xs-col--tight">
                  {recentJobs.slice(0, 5).map((j) => (
                    <div className="xs-row xs-row--between" key={j.id} style={{ border: '1px solid var(--xs-color-border-subtle)', borderRadius: 'var(--xs-radius-md)', padding: '8px 10px' }}>
                      <div className="xs-grow" style={{ minWidth: 0 }}>
                        <div className="xs-small xs-strong">
                          {j.kind_label || j.kind} · {j.original_name || '文件'}
                        </div>
                        <div className="xs-small xs-muted">
                          <span className="xs-mono">{j.id}</span> · {fmtRelative(j.created_at)} · <StatusBadge map={IMPORT_STATUS} status={j.status} fallback={j.status_label} />
                        </div>
                      </div>
                      <Button size="sm" icon="arrowRight" onClick={() => loadJob(j.id)} disabled={!!busy}>
                        恢复查看
                      </Button>
                    </div>
                  ))}
                </div>
              </div>
            ) : null}
          </div>
        ) : null}

        {step === 2 && precheck ? (
          <div className="xs-stack xs-stack--sm">
            <div className="xs-row">
              <Badge tone="info">{pc.kind_label || kindLabel}</Badge>
              <span className="xs-small xs-muted">
                文件：{precheckJob && precheckJob.original_name ? precheckJob.original_name : file ? file.name : '—'} · 共 <strong>{pc.row_count ?? 0}</strong> 行 · {fmtBytes(pc.size ?? 0)}
              </span>
              {pc.async_recommended ? <Badge tone="warning" icon="alert">建议异步</Badge> : <Badge tone="success">可同步</Badge>}
            </div>
            {pc.async_recommended ? (
              <Notice tone="warning" title="文件超过同步阈值">
                行数 {pc.row_count}（阈值 {thresholds.max_rows ?? '—'}）或大小 {fmtBytes(pc.size)}（阈值 {thresholds.max_bytes ? fmtBytes(thresholds.max_bytes) : '—'}）超过同步阈值；选择“自动”将转为后台异步任务，可离开页面后按任务 ID 恢复。
              </Notice>
            ) : (
              <Notice tone="info">
                同步阈值：≤ {thresholds.max_rows ?? '—'} 行且 ≤ {thresholds.max_bytes ? fmtBytes(thresholds.max_bytes) : '—'}；选择“自动”时满足阈值将同步执行，否则转后台任务。
              </Notice>
            )}
            {missingRequired.length ? (
              <Notice tone="danger" title={`缺少必填列映射（${missingRequired.length}）`}>
                {missingRequired.join('、')}。请在下方为这些标准列选择对应的源文件列；未映射必填列无法提交。
              </Notice>
            ) : null}
            {(pc.missing_required_columns || []).length ? (
              <Notice tone="warning" title="预检发现的缺失必填列">
                {pc.missing_required_columns.join('、')}（系统已按列名别名自动建议映射；若源文件确实缺少，请修改文件后重新预检）
              </Notice>
            ) : null}

            <div>
              <div className="xs-subsection__title">列映射（标准列 ← 源文件列）</div>
              <div className="xs-map-grid">
                {targets.map((can) => {
                  const required = (pc.required_columns || []).includes(can)
                  const val = mapping[can] || ''
                  return (
                    <div className="xs-map-item" key={can}>
                      <label className="xs-map-item__label" htmlFor={`xs-map-${can}`}>
                        {can}
                        {required ? <span style={{ color: 'var(--xs-color-danger)' }}> *</span> : null}
                      </label>
                      <Select
                        id={`xs-map-${can}`}
                        value={val}
                        aria-invalid={required && !val ? 'true' : undefined}
                        onChange={(e) => {
                          setMapping((m) => ({ ...m, [can]: e.target.value }))
                          setError(null)
                        }}
                      >
                        <option value="">（不映射）</option>
                        {columns.map((col) => (
                          <option key={col} value={col}>
                            {col}
                          </option>
                        ))}
                        {val && !columns.includes(val) ? <option value={val}>{val}（不在源文件列中）</option> : null}
                      </Select>
                    </div>
                  )
                })}
              </div>
              <div className="xs-small xs-muted" style={{ marginTop: 6 }}>
                源文件列：{columns.length ? columns.join(' / ') : '—'}。同一源列映射到多个标准列时，服务端会以最后一个映射为准或报错；请保持一对一。
              </div>
            </div>

            {(pc.warnings || []).length ? (
              <div>
                <div className="xs-subsection__title">预检提示（{pc.warning_count ?? (pc.warnings || []).length}）</div>
                <div className="xs-col xs-col--tight" style={{ maxHeight: 160, overflowY: 'auto' }}>
                  {(pc.warnings || []).slice(0, 20).map((w, i) => (
                    <div className="xs-small" key={i} style={{ display: 'flex', gap: 6, overflowWrap: 'anywhere' }}>
                      <Badge tone="warning">提示</Badge>
                      <span>
                        {w.row_no ? `第 ${w.row_no} 行 · ` : ''}
                        {w.column ? `${w.column} · ` : ''}
                        {w.message || w.code || JSON.stringify(w)}
                      </span>
                    </div>
                  ))}
                </div>
                {pc.warnings_truncated ? <div className="xs-small xs-muted">仅展示前 { (pc.warnings || []).length } 条；完整错误行请在提交后下载回执。</div> : null}
              </div>
            ) : null}

            {(pc.sample_rows || []).length ? (
              <div>
                <div className="xs-subsection__title">样例数据（前 {Math.min(5, (pc.sample_rows || []).length)} 行，按建议映射规范化显示）</div>
                <TableWrap label="预检样例行">
<thead>
                      <tr>
                        {targets.map((c) => (
                          <th scope="col" key={c}>
                            {c}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {(pc.sample_rows || []).slice(0, 5).map((row, i) => (
                        <tr key={i}>
                          {targets.map((c) => (
                            <td key={c}>{row[c] === undefined || row[c] === null || row[c] === '' ? '—' : String(row[c])}</td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
</TableWrap>
              </div>
            ) : null}

            <div className="xs-form-grid">
              <Field label="去重策略" htmlFor="xs-imp-dedupe" hint={(DEDUPE_OPTIONS.find((x) => x[0] === dedupe) || [])[2] || ''}>
                <Select id="xs-imp-dedupe" value={dedupe} onChange={(e) => setDedupe(e.target.value)}>
                  {DEDUPE_OPTIONS.map(([v, l]) => (
                    <option key={v} value={v}>
                      {l}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="执行方式" htmlFor="xs-imp-mode" hint={(MODE_OPTIONS.find((x) => x[0] === mode) || [])[2] || ''}>
                <Select id="xs-imp-mode" value={mode} onChange={(e) => setMode(e.target.value)}>
                  {MODE_OPTIONS.map(([v, l]) => (
                    <option key={v} value={v}>
                      {l}
                    </option>
                  ))}
                </Select>
              </Field>
            </div>
            <Notice tone="warning" title="写入边界">
              合规校验通过的行仅写入草稿/待审（source=import），不会自动发布；需在对应标签页审核发布后才参与正式匹配。校验失败行进入 compliance_failed/errors，带行号/列/原因，可下载回执。
            </Notice>
            {error && error._local ? <Notice tone="warning">{error.message}</Notice> : null}
            {error && !error._local ? (
              <ErrorState error={error} title="提交失败（预检结果与映射仍保留）" compact onRetry={runCommit} />
            ) : null}
            {busy === 'commit' ? (
              <div className="xs-row xs-small xs-muted" role="status">
                <Progress value={60} label="正在提交导入…" />
              </div>
            ) : null}
          </div>
        ) : null}

        {step === 3 && job ? (
          <div className="xs-stack xs-stack--sm">
            <div className="xs-row xs-row--between">
              <div className="xs-row">
                <StatusBadge map={IMPORT_STATUS} status={job.status} fallback={job.status_label} />
                <span className="xs-small xs-muted">
                  任务 ID <span className="xs-mono">{job.id}</span> <CopyText text={job.id} label="复制任务 ID" />
                </span>
                <span className="xs-small xs-muted">· {job.kind_label || kindLabel} · {job.original_name || '文件'}</span>
              </div>
              <span className="xs-small xs-muted">{jobRunning ? `已运行 ${fmtElapsed(job.elapsed_ms || 0)}` : job.finished_at ? `完成于 ${fmtDateTime(job.finished_at)}` : ''}</span>
            </div>

            {job.status === 'succeeded' ? (
              <Notice tone="success" title="导入已完成">通过校验的行已写入草稿/待审记录，请到对应标签页审核发布后再用于正式匹配。可下载回执核对明细。</Notice>
            ) : job.status === 'partial' ? (
              <Notice tone="warning" title="导入部分成功">部分行未通过校验或待人工确认；请查看统计并下载错误/待确认回执。失败行未写入主数据，已发布版本未被覆盖。</Notice>
            ) : job.status === 'failed' ? (
              <Notice tone="danger" title="导入失败">失败原因：{job.error_message || job.error_code || '未知错误'}。失败/已取消不会覆盖已发布版本；修复后可点击“重试”创建新任务，或重新选择文件导入。</Notice>
            ) : job.status === 'cancelled' ? (
              <Notice tone="neutral" title="任务已取消">已在阶段边界停止；已处理行结果保留，可下载回执查看。</Notice>
            ) : job.status === 'paused' ? (
              <Notice tone="warning" title="任务已暂停">暂停在行边界生效；点击“恢复”继续处理。已处理行结果保留。</Notice>
            ) : (
              <Notice tone="info" title="任务处理中">
                正在后台处理（{job.status_label || job.status}）。可以关闭本窗口或离开页面——任务继续运行；稍后可从“最近导入任务”或刷新页面按任务 ID 恢复查看。运行中不会显示为成功。
              </Notice>
            )}

            <div>
              <Progress
                value={job.progress ?? 0}
                tone={job.status === 'failed' ? 'danger' : job.status === 'succeeded' ? 'success' : job.status === 'partial' || job.status === 'paused' ? 'warning' : 'info'}
                label={`进度 · ${job.status_label || job.status}${jobRunning ? ' · 处理中' : ''}`}
              />
              <div className="xs-row xs-row--between" style={{ marginTop: 6 }}>
                <span className="xs-small xs-muted">
                  已处理 {st.processed} / {st.total} 行 · 开始 {job.started_at ? fmtDateTime(job.started_at) : '—'}
                  {job.finished_at ? ` · 结束 ${fmtDateTime(job.finished_at)}` : ''}
                </span>
                <span className="xs-small xs-muted">已耗时 {fmtElapsed(job.elapsed_ms || 0)}</span>
              </div>
            </div>

            <div className="xs-import-counts">
              {[
                ['total', '总行数', st.total, 'neutral'],
                ['processed', '已处理', st.processed, 'info'],
                ['created', '新建', st.created, 'success'],
                ['updated', '更新', st.updated, 'success'],
                ['duplicate', '重复', st.duplicate, 'neutral'],
                ['pending', '待人工确认', st.pending, 'warning'],
                ['compliance_failed', '合规失败', st.compliance_failed, 'danger'],
                ['errors', '错误', st.errors, 'danger'],
              ].map(([k, label, value, tone]) => (
                <div className="xs-import-count" key={k}>
                  <div className="xs-import-count__label">
                    {label}
                    {tone === 'danger' && value > 0 ? <span style={{ color: 'var(--xs-color-danger)' }}> ⚠</span> : null}
                  </div>
                  <div className="xs-import-count__value" style={tone === 'danger' && value > 0 ? { color: 'var(--xs-color-danger)' } : undefined}>
                    {value}
                  </div>
                </div>
              ))}
            </div>
            {job.error_message && job.status !== 'failed' ? (
              <Notice tone="warning" title="任务提示">{job.error_message}</Notice>
            ) : null}
            {pollError ? (
              <ErrorState error={pollError} title="状态轮询失败（将自动重试）" compact onRetry={() => setPollError(null)} />
            ) : null}

            <div className="xs-row">
              {job.can_pause ? (
                <Button icon="pause" loading={busy === 'action'} disabled={!!busy} onClick={() => runAction('pause')}>
                  暂停
                </Button>
              ) : null}
              {job.can_resume ? (
                <Button icon="play" loading={busy === 'action'} disabled={!!busy} onClick={() => runAction('resume')}>
                  恢复
                </Button>
              ) : null}
              {job.can_cancel ? (
                <Button variant="danger-ghost" icon="stop" loading={busy === 'action'} disabled={!!busy} onClick={() => runAction('cancel')}>
                  取消任务
                </Button>
              ) : null}
              {job.can_retry ? (
                <Button icon="refresh" loading={busy === 'action'} disabled={!!busy} onClick={() => runAction('retry')}>
                  重试（新建任务）
                </Button>
              ) : null}
              <Button icon="refresh" disabled={!!busy} onClick={() => loadJob(job.id)}>
                刷新状态
              </Button>
            </div>

            {job.receipt_available && isTerminal(job) ? (
              <div>
                <div className="xs-subsection__title">下载回执（CSV）</div>
                <div className="xs-row">
                  <Button size="sm" icon="download" loading={receiptBusy === 'errors'} disabled={!!receiptBusy || !(st.errors + st.compliance_failed)} onClick={() => downloadReceipt('errors')} title={!(st.errors + st.compliance_failed) ? '没有错误/合规失败行' : ''}>
                    错误行（{st.errors + st.compliance_failed}）
                  </Button>
                  <Button size="sm" icon="download" loading={receiptBusy === 'duplicates'} disabled={!!receiptBusy || !st.duplicate} onClick={() => downloadReceipt('duplicates')} title={!st.duplicate ? '没有重复行' : ''}>
                    重复行（{st.duplicate}）
                  </Button>
                  <Button size="sm" icon="download" loading={receiptBusy === 'success'} disabled={!!receiptBusy || !st.success} onClick={() => downloadReceipt('success')} title={!st.success ? '没有成功行' : ''}>
                    成功行（{st.success}）
                  </Button>
                  <Button size="sm" icon="download" loading={receiptBusy === 'pending'} disabled={!!receiptBusy || !st.pending} onClick={() => downloadReceipt('pending')} title={!st.pending ? '没有待确认行' : ''}>
                    待确认行（{st.pending}）
                  </Button>
                  <Button size="sm" variant="ghost" icon="download" loading={receiptBusy === 'all'} disabled={!!receiptBusy} onClick={() => downloadReceipt('all')}>
                    全部行
                  </Button>
                </div>
              </div>
            ) : jobRunning ? (
              <div className="xs-small xs-muted">任务完成后可下载错误 / 重复 / 成功 / 待确认行回执；运行中不提供成功回执，避免把未完成当成功。</div>
            ) : null}
            {job.retried_from ? <div className="xs-small xs-muted">重试来源任务：<span className="xs-mono">{job.retried_from}</span></div> : null}
            {jobRunning ? (
              <div className="xs-small xs-muted">轮询间隔 0.8 秒；关闭窗口不会取消任务。刷新或重新进入基础资料后，会按任务 ID 自动恢复查看。</div>
            ) : null}
            {error && error._local ? <Notice tone="warning">{error.message}</Notice> : null}
            {error && !error._local ? <ErrorState error={error} title="操作失败" compact /> : null}
          </div>
        ) : null}
      </div>
    </Modal>
  )
}

export default ImportWizard
