// 新增需求 / 继续澄清对话框：创建 → 上传（逐文件进度）→ analyze → 画像与缺口（≤3）→ 答复 → G0 → 生成方案（含 R3 授权）→ Agent 输出（报告 iframe）。
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { h, Fragment } from './jsx.js'
import { api, apiUrl, errorMeta, errorText, genKey } from './api.js'
import { Icon } from './icons.jsx'
import {
  Badge,
  Button,
  ErrorState,
  Field,
  Input,
  LoadingBlock,
  Modal,
  Notice,
  Progress,
  ReportPreview,
  Select,
  StatusBadge,
  Textarea,
  cx,
} from './ui.jsx'
import { GapQuestions, ImageCandidates, ProfilePanel, gapAnswerValue, openGaps, parseProfile } from './ProfileView.jsx'
import { REQ_STATUS, SCHEME_STATUS, fmtBytes, fmtDateTime, listOf, navigateTo } from './util.js'

const FORM_DRAFT_KEY = 'xiaosu.requirementFormDraft'
const LAST_DRAFT_KEY = 'xiaosu.requirementDraft'
const ACCEPT = '.jpg,.jpeg,.png,.webp,.pdf,.docx,.xlsx,.csv'
const IMAGE_EXT = ['jpg', 'jpeg', 'png', 'webp']
const ALLOWED_EXT = ['jpg', 'jpeg', 'png', 'webp', 'pdf', 'docx', 'xlsx', 'csv']
const MAX_FILE_MB = 50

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
    /* ignore */
  }
}
function extOf(name) {
  const s = String(name || '')
  return s.includes('.') ? s.split('.').pop().toLowerCase() : ''
}
function reqIdOf(res) {
  if (!res || typeof res !== 'object') return ''
  return res.id || res.requirement_id || (res.requirement && res.requirement.id) || (res.item && res.item.id) || ''
}
function schemeIdOf(res) {
  if (!res || typeof res !== 'object') return ''
  return (
    res.scheme_id ||
    res.latest_scheme_id ||
    res.current_scheme_id ||
    (res.scheme && res.scheme.id) ||
    (res.current_scheme && res.current_scheme.id) ||
    (res.candidates !== undefined || res.version_no !== undefined || res.status !== undefined ? res.id : '') ||
    res.id ||
    ''
  )
}
function isAuthRequired(res, err) {
  const code = String((err && err.code) || (res && res.code) || '')
  if (/EXTERNAL_AUTHORIZATION|AUTHORIZATION_REQUIRED|R3_|EXTERNAL_EXPLORATION/i.test(code)) return true
  if (res && (res.authorization_required || res.requires_authorization || res.status === 'authorization_required' || res.needs_authorization)) return true
  if (err && err.status === 409 && /库外|授权|R3|外探索/.test(String(err.message || ''))) return true
  return false
}
function errorDetails(err) {
  if (!err) return []
  if (Array.isArray(err.errors)) return err.errors
  return []
}

function messageText(m) {
  if (!m) return ''
  const c = m.content !== undefined ? m.content : m.text !== undefined ? m.text : m.message
  if (typeof c === 'string') return c
  if (c && typeof c === 'object') {
    return c.text || c.message || c.summary || c.content || ''
  }
  return m.summary || ''
}

function reportOf(scheme) {
  if (!scheme) return {}
  const r =
    scheme.report ||
    scheme.report_info ||
    scheme.latest_report ||
    scheme.report_artifact ||
    (Array.isArray(scheme.reports) && scheme.reports.length ? scheme.reports[scheme.reports.length - 1] : null) ||
    {}
  return {
    ...r,
    inline_url: r.inline_url || r.view_url || r.html_url || r.url || scheme.report_inline_url || scheme.report_url || '',
    download_url: r.download_url || r.download_url_html || scheme.report_download_url || '',
  }
}

function withCacheBust(url, stamp) {
  if (!url) return ''
  const base = apiUrl(url)
  return `${base}${base.includes('?') ? '&' : '?'}_ts=${stamp}`
}

function FileRow({ item, onRemove, onRetry, disabled }) {
  const isImage = item.isImage
  const thumb = item.content_url ? apiUrl(item.content_url) : item.previewUrl
  const statusTone = item.status === 'error' ? 'danger' : item.status === 'uploaded' ? 'success' : item.status === 'uploading' ? 'info' : 'neutral'
  const statusLabel =
    item.status === 'error' ? '上传失败' : item.status === 'uploaded' ? item.parseLabel || '已上传解析' : item.status === 'uploading' ? '上传中' : '待上传'
  const extracted = item.extracted_text || item.ocr_text || item.text || ''
  return (
    <div className="xs-file xs-file--upload">
      {isImage && thumb ? (
        <img className="xs-file__thumb" src={thumb} alt={item.name ? `参考图 ${item.name}` : '参考图'} />
      ) : (
        <span className="xs-file__icon">
          <Icon name="file" size={16} />
        </span>
      )}
      <div className="xs-file__main">
        <div className="xs-file__name" title={item.name}>
          {item.name}
        </div>
        <div className="xs-file__meta">
          <span>{fmtBytes(item.size)}</span>
          <Badge tone={statusTone}>{statusLabel}</Badge>
          {item.parse_error ? <span style={{ color: 'var(--xs-color-danger)' }}>{item.parse_error}</span> : null}
          {item.width && item.height ? <span>{item.width}×{item.height}</span> : null}
        </div>
        {item.status === 'uploading' ? (
          <div style={{ marginTop: 4 }}>
            <Progress value={item.progress || 0} showValue={false} height={4} aria-label={`${item.name} 上传进度`} />
          </div>
        ) : null}
        {item.status === 'error' && item.error ? <div className="xs-small" style={{ color: 'var(--xs-color-danger)', marginTop: 2 }}>{item.error}</div> : null}
        {extracted ? (
          <details className="xs-candidate__details" style={{ marginTop: 4 }}>
            <summary>解析文本预览</summary>
            <div className="xs-pre" style={{ marginTop: 6, maxHeight: 140 }}>
              {String(extracted).slice(0, 1200)}
              {String(extracted).length > 1200 ? '…' : ''}
            </div>
          </details>
        ) : null}
      </div>
      <div className="xs-row xs-row--tight">
        {item.status === 'error' ? (
          <Button size="sm" variant="ghost" icon="refresh" onClick={() => onRetry && onRetry(item)} disabled={disabled}>
            重试
          </Button>
        ) : null}
        <Button size="sm" variant="ghost" icon="close" aria-label={`移除 ${item.name}`} onClick={() => onRemove && onRemove(item.id)} disabled={disabled || item.status === 'uploading'}>
          移除
        </Button>
      </div>
    </div>
  )
}

export function NewRequirementModal({ ctx, open, onClose, initialCustomerId = '', initialRequirementId = '', onSaved, startInOutput = false }) {
  const [customers, setCustomers] = useState([])
  const [customersLoading, setCustomersLoading] = useState(false)
  const [customersError, setCustomersError] = useState(null)
  const [reqId, setReqId] = useState('')
  const [customerId, setCustomerId] = useState('')
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [files, setFiles] = useState([])
  const [detail, setDetail] = useState(null)
  const [profile, setProfile] = useState(null)
  const [partWeight, setPartWeight] = useState('')
  const [annualVolume, setAnnualVolume] = useState('')
  const [answers, setAnswers] = useState({})
  const [step, setStep] = useState('form') // form | clarify | output
  const [scheme, setScheme] = useState(null)
  const [baseline, setBaseline] = useState(null)
  const [loadingDetail, setLoadingDetail] = useState(false)
  const [busy, setBusy] = useState('') // analyze | answers | confirm | scheme
  const [error, setError] = useState(null) // {kind, error, message}
  const [r3, setR3] = useState(null)
  const [r3Open, setR3Open] = useState(false)
  const [restored, setRestored] = useState(false)
  const [lastDraft, setLastDraft] = useState(null)
  const [drag, setDrag] = useState(false)
  const [touched, setTouched] = useState({})
  const [reportStamp, setReportStamp] = useState(() => Date.now())
  const inputRef = useRef(null)
  const bodyRef = useRef(null)
  const seqRef = useRef(0)
  const idemRef = useRef(null)
  const filesRef = useRef([])
  filesRef.current = files

  const gaps = useMemo(() => (profile ? openGaps(profile) : []), [profile])
  const hasScheme = !!(detail && (detail.latest_scheme_id || detail.current_scheme_id || (detail.schemes && detail.schemes.length)))
  const blockedByGaps = gaps.length > 0 && gaps.some((g) => g.blocking)
  const aa = (detail && detail.allowed_actions) || {}
  const canG0Action = aa.can_confirm_g0 !== undefined ? aa.can_confirm_g0 : ctx.can('requirements.baseline')
  // can_generate_scheme 在尚无基线时必为 false；角色是否可生成方案以 RBAC 权限为准。
  const roleCanGenerate = ctx.can('schemes.generate')
  const baselineBound = !!(baseline && (baseline.id || baseline.version_no || baseline.confirmed || baseline.baseline_id))
  // 需求在反馈后可能回到 clarifying/feedback_triage 并需要重新确认 G0；此时 allowed_actions.can_confirm_g0 为 true。
  const needG0 = !baselineBound || aa.can_confirm_g0 === true
  const canProceed = roleCanGenerate && (needG0 ? canG0Action : true)

  const loadCustomers = useCallback(() => {
    setCustomersLoading(true)
    setCustomersError(null)
    api
      .customers({ page_size: 100, status: 'active' })
      .then((data) => setCustomers(listOf(data)))
      .catch((e) => setCustomersError(e))
      .finally(() => setCustomersLoading(false))
  }, [])

  const applyDetail = useCallback((d, opts = {}) => {
    if (!d) return
    setDetail(d)
    const p = parseProfile(d)
    setProfile(p)
    if (p && p.part_weight_g !== undefined && p.part_weight_g !== null) {
      setPartWeight((prev) => (prev !== '' ? prev : String(p.part_weight_g)))
    }
    if (p && p.annual_volume !== undefined && p.annual_volume !== null) {
      setAnnualVolume((prev) => (prev !== '' ? prev : String(p.annual_volume)))
    }
    const sid = d.customer_id || (d.customer && d.customer.id) || ''
    if (sid) setCustomerId((prev) => prev || sid)
    if (d.title) setTitle((prev) => prev || d.title)
    if (d.description !== undefined && d.description !== null) setDescription((prev) => prev || d.description)
    // 服务端附件合并进本地列表（保留本地失败项）
    const serverFiles = (d.attachments || []).map((a) => ({
      id: `srv-${a.id || a.original_name}`,
      serverId: a.id,
      name: a.original_name || a.name || '附件',
      size: a.size || 0,
      status: a.parse_status === 'error' ? 'error' : 'uploaded',
      parseLabel: a.parse_status === 'error' ? '解析失败' : '已上传',
      error: a.parse_error || '',
      content_url: a.content_url || null,
      extracted_text: a.extracted_text || a.ocr_text || '',
      isImage: (a.mime || '').startsWith('image/') || IMAGE_EXT.includes(extOf(a.original_name || a.name)),
      progress: 100,
      server: true,
    }))
    setFiles((prev) => {
      const localKept = prev.filter((f) => !f.server)
      const localNames = new Set(localKept.map((f) => f.name))
      return [...localKept, ...serverFiles.filter((f) => !localNames.has(f.name))]
    })
    // 基线/方案信息
    const bls = d.baselines || d.baseline_versions || []
    const currentBl = d.current_baseline || d.baseline || (Array.isArray(bls) && bls.length ? bls[bls.length - 1] : null)
    if (currentBl) setBaseline(currentBl)
    else if (d.current_baseline_id || d.baseline_id) setBaseline({ id: d.current_baseline_id || d.baseline_id })
    else if (d.g0_confirmed || (d.baseline && d.baseline.confirmed)) setBaseline(d.baseline || { confirmed: true })
    if (opts.step) setStep(opts.step)
  }, [])

  const loadDetail = useCallback(
    async (id, opts = {}) => {
      if (!id) return null
      setLoadingDetail(true)
      try {
        const d = await api.requirement(id)
        applyDetail(d, opts)
        return d
      } catch (e) {
        throw e
      } finally {
        setLoadingDetail(false)
      }
    },
    [applyDetail],
  )

  // 打开时初始化
  useEffect(() => {
    if (!open) return
    setError(null)
    setR3(null)
    setR3Open(false)
    setAnswers({})
    setTouched({})
    setScheme(null)
    setBaseline(null)
    setDetail(null)
    setProfile(null)
    setRestored(false)
    setReportStamp(Date.now())
    idemRef.current = null
    loadCustomers()
    if (initialRequirementId) {
      setReqId(initialRequirementId)
      setTitle('')
      setDescription('')
      setCustomerId('')
      setFiles([])
      setStep('clarify')
      loadDetail(initialRequirementId, { step: startInOutput ? 'output' : 'clarify' }).catch((e) => setError({ kind: 'load', error: e }))
      return
    }
    const resume = readLS(LAST_DRAFT_KEY, null)
    setLastDraft(resume && resume.id ? resume : null)
    const saved = readLS(FORM_DRAFT_KEY, null)
    setReqId('')
    setFiles((prev) => {
      prev.forEach((f) => {
        if (f.previewUrl) {
          try {
            window.URL.revokeObjectURL(f.previewUrl)
          } catch (e) {
            /* ignore */
          }
        }
      })
      return []
    })
    if (saved && (saved.description || saved.title || saved.customerId)) {
      setCustomerId(saved.customerId || initialCustomerId || '')
      setTitle(saved.title || '')
      setDescription(saved.description || '')
      setRestored(true)
    } else {
      setCustomerId(initialCustomerId || '')
      setTitle('')
      setDescription('')
    }
    setStep('form')
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, initialCustomerId, initialRequirementId])

  // 表单草稿自动保存（仅新增模式、无服务端需求时）
  useEffect(() => {
    if (!open || reqId) return undefined
    const t = window.setTimeout(() => {
      if (description || title || (customerId && customerId !== (initialCustomerId || ''))) {
        writeLS(FORM_DRAFT_KEY, { customerId, title, description, savedAt: new Date().toISOString() })
      }
    }, 400)
    return () => window.clearTimeout(t)
  }, [open, reqId, customerId, title, description, initialCustomerId])

  // 步骤切换后把焦点移到对话框内容
  useEffect(() => {
    if (!open) return
    const t = window.setTimeout(() => {
      const root = bodyRef.current
      if (!root) return
      const target = root.querySelector('[data-step-focus]')
      if (target && target.focus) target.focus()
      else if (root.focus) root.focus()
    }, 60)
    return () => window.clearTimeout(t)
  }, [step, open])

  // 清理预览 URL
  useEffect(
    () => () => {
      filesRef.current.forEach((f) => {
        if (f.previewUrl) {
          try {
            window.URL.revokeObjectURL(f.previewUrl)
          } catch (e) {
            /* ignore */
          }
        }
      })
    },
    [],
  )

  const addFiles = (fileList) => {
    const arr = Array.from(fileList || []).filter(Boolean)
    if (!arr.length) return
    const accepted = []
    const rejected = []
    arr.forEach((f) => {
      const ext = extOf(f.name)
      if (!ALLOWED_EXT.includes(ext)) {
        rejected.push(`${f.name}（不支持的类型）`)
        return
      }
      if (f.size > MAX_FILE_MB * 1024 * 1024) {
        rejected.push(`${f.name}（超过 ${MAX_FILE_MB} MB）`)
        return
      }
      if (f.size === 0) {
        rejected.push(`${f.name}（空文件）`)
        return
      }
      accepted.push(f)
    })
    if (rejected.length) ctx.toast('warning', `以下文件未添加：${rejected.join('、')}`)
    if (!accepted.length) return
    const items = accepted.map((f) => {
      const isImage = f.type && f.type.startsWith('image/')
      let previewUrl = ''
      if (isImage) {
        try {
          previewUrl = window.URL.createObjectURL(f)
        } catch (e) {
          previewUrl = ''
        }
      }
      return { id: `local-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`, file: f, name: f.name, size: f.size, isImage, previewUrl, status: 'local', progress: 0, error: null, content_url: null }
    })
    setFiles((prev) => [...prev, ...items])
    setTouched((t) => ({ ...t, files: true }))
    // 已有需求时立即上传，失败仅影响该项
    if (reqId) {
      items.forEach((it) => {
        uploadItem(it, reqId)
      })
    }
  }

  const patchFile = (id, patch) => {
    setFiles((prev) => prev.map((f) => (f.id === id ? { ...f, ...patch } : f)))
  }

  const uploadItem = async (item, rid) => {
    const id = item.id
    const target = rid || reqId
    if (!target) return
    patchFile(id, { status: 'uploading', progress: 0, error: null })
    try {
      const res = await api.uploadAttachment(target, item.file || item.rawFile, (p) => patchFile(id, { progress: p }), genKey('attach'))
      const r = res && res.attachment ? res.attachment : res || {}
      const parseStatus = r.parse_status || r.status || 'uploaded'
      const contentUrl = r.content_url || r.thumbnail_url || r.preview_url || null
      patchFile(id, {
        status: parseStatus === 'error' || r.error ? 'error' : 'uploaded',
        progress: 100,
        content_url: contentUrl,
        extracted_text: r.extracted_text || r.ocr_text || r.text || r.parse_text || '',
        parse_error: r.parse_error || r.error || '',
        parseLabel: parseStatus === 'error' ? '解析失败' : parseStatus === 'parsed_with_warnings' ? '已上传（有警告）' : '已上传',
        serverId: r.id || r.attachment_id || null,
        width: r.width || (r.image_quality && r.image_quality.width) || null,
        height: r.height || (r.image_quality && r.image_quality.height) || null,
      })
      return { ok: true, response: r }
    } catch (e) {
      patchFile(id, { status: 'error', error: `${errorText(e)}${errorMeta(e) ? `（${errorMeta(e)}）` : ''}` })
      return { ok: false, error: e }
    }
  }

  const retryUpload = (item) => {
    if (reqId) {
      if (item.file) uploadItem(item, reqId)
    } else {
      patchFile(item.id, { status: 'local', error: null, progress: 0 })
    }
  }

  const removeFile = (id) => {
    setFiles((prev) => {
      const target = prev.find((f) => f.id === id)
      if (target && target.previewUrl) {
        try {
          window.URL.revokeObjectURL(target.previewUrl)
        } catch (e) {
          /* ignore */
        }
      }
      return prev.filter((f) => f.id !== id)
    })
  }

  const onPaste = (e) => {
    const items = (e.clipboardData && e.clipboardData.files) || []
    if (items && items.length) {
      e.preventDefault()
      addFiles(items)
    }
  }

  const validateForm = () => {
    const errs = {}
    if (!customerId) errs.customer = '请选择客户'
    const desc = (description || '').trim()
    if (!desc && !files.length) errs.description = '请描述需求，或至少上传一张图片/一个文件'
    if (desc.length > 8000) errs.description = '描述过长（最多 8000 字），可精简或拆分为附件'
    setTouched({ customer: true, description: true, files: true })
    return errs
  }

  const autoTitle = () => {
    const desc = (description || '').trim()
    if (title.trim()) return title.trim().slice(0, 80)
    if (!desc) return files.length ? `需求（${files.length} 个附件）` : '未命名需求'
    const first = desc.split(/[\n。；;]/)[0].trim()
    return (first || desc).slice(0, 40)
  }

  const saveDraft = async (silent = false) => {
    if (reqId) {
      writeLS(LAST_DRAFT_KEY, { id: reqId, title: title || (detail && detail.title) || '', customerId, savedAt: new Date().toISOString() })
      if (!silent) ctx.toast('success', '需求草稿已保存（可在需求列表或详情继续澄清）')
      return true
    }
    if (!customerId) {
      if (!silent) ctx.toast('warning', '保存草稿至少需要选择客户')
      return false
    }
    if (!description.trim() && !files.length) {
      if (!silent) ctx.toast('warning', '请先填写需求描述或添加附件，再保存草稿')
      return false
    }
    try {
      setBusy('save')
      if (!idemRef.current) idemRef.current = genKey('req')
      const res = await api.createRequirement({ customer_id: customerId, title: autoTitle(), description: description.trim() }, idemRef.current)
      const newId = reqIdOf(res)
      if (!newId) throw new Error('创建草稿失败：服务端未返回需求 ID')
      idemRef.current = null
      setReqId(newId)
      setDetail(res)
      writeLS(LAST_DRAFT_KEY, { id: newId, title: autoTitle(), customerId, savedAt: new Date().toISOString() })
      writeLS(FORM_DRAFT_KEY, null)
      if (!silent) ctx.toast('success', '需求草稿已保存，可在需求列表或详情中继续澄清')
      if (onSaved) onSaved(newId)
      return true
    } catch (e) {
      setError({ kind: 'create', error: e })
      if (!silent) ctx.toast('error', `保存草稿失败：${errorText(e)}`, { error: e })
      return false
    } finally {
      setBusy('')
    }
  }

  const startAnalyze = async () => {
    if (busy) return
    const errs = validateForm()
    if (Object.keys(errs).length) {
      setError({ kind: 'validation', message: Object.values(errs)[0], fields: errs })
      const el = document.getElementById(errs.customer ? 'xs-req-customer' : 'xs-req-desc')
      if (el && el.focus) el.focus()
      return
    }
    setError(null)
    setBusy('analyze')
    let rid = reqId
    try {
      if (!rid) {
        if (!idemRef.current) idemRef.current = genKey('req')
        const res = await api.createRequirement({ customer_id: customerId, title: autoTitle(), description: description.trim() }, idemRef.current)
        rid = reqIdOf(res)
        if (!rid) throw new Error('服务端未返回需求 ID')
        idemRef.current = null
        setReqId(rid)
        writeLS(LAST_DRAFT_KEY, { id: rid, title: autoTitle(), customerId, savedAt: new Date().toISOString() })
        writeLS(FORM_DRAFT_KEY, null)
        if (onSaved) onSaved(rid)
      }
      // 逐个上传本地文件（失败不阻塞其他文件）
      const pending = filesRef.current.filter((f) => f.file && !f.server && f.status !== 'uploaded')
      const failed = []
      for (let i = 0; i < pending.length; i += 1) {
        // eslint-disable-next-line no-await-in-loop
        const r = await uploadItem(pending[i], rid)
        if (r && !r.ok) failed.push(pending[i].name)
      }
      // 运行澄清分析
      const analyzed = await api.analyzeRequirement(rid, {})
      try {
        // analyze 直接返回完整需求详情；若响应异常再回退 GET 详情。
        const d = analyzed && analyzed.id ? analyzed : await api.requirement(rid)
        applyDetail(d, { step: 'clarify' })
      } catch (e) {
        setStep('clarify')
        ctx.toast('warning', '画像已生成，但读取需求详情失败；请点击“刷新”重新加载')
      }
      setAnswers({})
      ctx.toast(failed.length ? 'warning' : 'success', failed.length ? `分析完成，但有 ${failed.length} 个附件上传失败，可重试` : '已生成需求画像，请核对并回答澄清问题')
    } catch (e) {
      setError({ kind: rid ? 'analyze' : 'create', error: e })
      ctx.toast('error', `分析失败：${errorText(e)}`, { error: e })
    } finally {
      setBusy('')
    }
  }

  const submitAnswers = async () => {
    if (busy || !reqId) return
    const list = gaps.slice(0, 3)
    const payloadAnswers = []
    list.forEach((g) => {
      const id = g.id || g.question_id
      const val = answers[id] !== undefined ? answers[id] : gapAnswerValue(g)
      if (id && String(val || '').trim()) payloadAnswers.push({ question_id: id, value: String(val).trim() })
    })
    if (!payloadAnswers.length) {
      setError({ kind: 'answers', message: '请先选择或填写至少一个澄清问题的答复' })
      return
    }
    setBusy('answers')
    setError(null)
    try {
      const answered = await api.answerDialogues(reqId, { message: '', answers: payloadAnswers, confirm_assumed: false })
      const d = answered && answered.id ? answered : await api.requirement(reqId)
      applyDetail(d)
      setAnswers({})
      ctx.toast('success', '澄清答复已保存，缺口已重新计算')
    } catch (e) {
      setError({ kind: 'answers', error: e })
      ctx.toast('error', `提交答复失败：${errorText(e)}`, { error: e })
    } finally {
      setBusy('')
    }
  }

  const generateScheme = async (authorize = false) => {
    if (busy || !reqId) return
    setBusy('confirm')
    setError(null)
    try {
      // 1) G0 基线（如尚未确认）
      let bl = baseline
      if (needG0) {
        try {
          // 单件重量/年用量是成本估算的可选输入；仅在用户填写时随 G0 一起并入画像，其余情况沿用服务端画像。
          const pw = Number(partWeight)
          const av = Number(annualVolume)
          const costProfile = {}
          if (partWeight !== '' && Number.isFinite(pw) && pw > 0) costProfile.part_weight_g = pw
          if (annualVolume !== '' && Number.isFinite(av) && av > 0) costProfile.annual_volume = av
          const g0Body = { confirmed: true, ...(Object.keys(costProfile).length ? { profile: costProfile } : {}) }
          const bres = await api.confirmBaseline(reqId, g0Body, genKey('baseline'))
          const b = bres && bres.baseline ? bres.baseline : bres && bres.g0_result ? { ...bres.g0_result, confirmed: true } : bres || {}
          bl = b
          setBaseline(b)
        } catch (e) {
          setError({ kind: 'baseline', error: e })
          if (onSaved) onSaved(reqId)
          // 未解决缺口：回到澄清并引导
          if (e && (e.status === 409 || e.status === 422)) {
            try {
              const d = await api.requirement(reqId)
              applyDetail(d)
            } catch (e2) {
              /* ignore */
            }
          }
          ctx.toast('error', `G0 基线确认未通过：${errorText(e)}`, { error: e })
          return
        }
      }
      // 2) 生成方案
      let res
      try {
        res = await api.generateScheme(reqId, authorize ? { authorize_external: true } : {}, genKey('scheme'))
      } catch (e) {
        if (isAuthRequired(null, e)) {
          setR3({ message: errorText(e), error: e })
          setR3Open(true)
          ctx.toast('warning', '需要授权库外探索（R3）后才能生成方案')
          return
        }
        setError({ kind: 'scheme', error: e })
        ctx.toast('error', `生成方案失败：${errorText(e)}`, { error: e })
        return
      }
      if (isAuthRequired(res, null)) {
        setR3({ message: (res && (res.message || res.detail || '该需求需要库外证据探索授权（R3）')) || '需要授权', data: res })
        setR3Open(true)
        return
      }
      let sid = schemeIdOf(res)
      let s = res && res.candidates ? res : null
      if (sid) {
        try {
          const full = await api.scheme(sid)
          s = full && full.scheme ? full.scheme : full
        } catch (e) {
          if (!s) s = res
        }
      }
      if (!s || !sid) {
        // 兜底：重新读取需求详情，找最新方案
        try {
          const d = await api.requirement(reqId)
          applyDetail(d)
          sid = sid || (d && (d.latest_scheme_id || d.current_scheme_id)) || ''
          if (sid) {
            try {
              const full = await api.scheme(sid)
              s = full && full.scheme ? full.scheme : full
            } catch (e) {
              /* ignore */
            }
          }
        } catch (e) {
          /* ignore */
        }
      }
      if (!s && !sid) {
        setError({ kind: 'scheme', message: '方案生成请求已提交，但未返回方案版本。请稍后刷新需求详情，或重试生成。' })
        return
      }
      setScheme(s || { id: sid })
      setReqId(reqId)
      setReportStamp(Date.now())
      setStep('output')
      writeLS(LAST_DRAFT_KEY, null)
      if (onSaved) onSaved(reqId, sid)
      ctx.toast('success', '方案已生成，可在“Agent 输出”中预览报告')
    } finally {
      setBusy('')
    }
  }

  const authorizeR3 = async () => {
    setR3Open(false)
    await generateScheme(true)
  }

  const confirmAndGenerate = () => {
    if (busy) return
    if (!canProceed) {
      ctx.toast('warning', '当前角色无生成方案权限（需要材料工程师/工艺工程师/管理员）；可继续澄清并保存草稿，由有权限的同事生成方案。')
      return
    }
    if (blockedByGaps) {
      setError({ kind: 'baseline', message: '仍有阻断性缺口尚未解决；请先回答澄清问题并提交，再确认 G0。', gaps: true })
      setTouched({ gaps: true })
      ctx.toast('warning', '仍有阻断性缺口，请先回答澄清问题')
      return
    }
    generateScheme(false)
  }

  const refreshDetail = async () => {
    if (!reqId) return
    setBusy('refresh')
    setError(null)
    try {
      const d = await api.requirement(reqId)
      applyDetail(d, { step: hasScheme && startInOutput ? 'output' : undefined })
      ctx.toast('success', '已刷新需求详情')
    } catch (e) {
      setError({ kind: 'load', error: e })
    } finally {
      setBusy('')
    }
  }

  const goSchemeDetail = () => {
    const sid = (scheme && scheme.id) || (detail && (detail.latest_scheme_id || detail.current_scheme_id)) || ''
    if (!sid) {
      ctx.toast('warning', '尚未找到方案版本，请刷新后重试')
      return
    }
    if (onSaved) onSaved(reqId, sid)
    onClose && onClose()
    navigateTo(`/requirements/${reqId}/solutions/${sid}`)
  }

  const openReport = (mode) => {
    const rep = reportOf(scheme)
    const url = rep.inline_url || rep.download_url || ''
    if (!url) {
      ctx.toast('warning', '报告链接尚未生成，请稍后重试')
      return
    }
    let target = apiUrl(url)
    if (mode === 'download' && !rep.download_url) target += `${target.includes('?') ? '&' : '?'}download=1`
    else if (mode === 'download' && rep.download_url) target = apiUrl(rep.download_url)
    try {
      window.open(target, '_blank', 'noopener,noreferrer')
    } catch (e) {
      ctx.toast('error', '浏览器阻止了新窗口，请允许弹出窗口后重试')
    }
  }

  const dirty = step === 'form' && !loadingDetail && (!!(description || '').trim() || !!(title || '').trim() || files.some((f) => !f.server))
  const titleText = initialRequirementId || reqId ? '继续澄清与生成方案' : '新增需求'
  const subtitle = reqId
    ? `需求 ${reqId}${detail && detail.title ? ` · ${detail.title}` : ''} · 附件、画像与澄清记录已保存`
    : '描述工况、颜色、性能、法规与成本等要求，或上传图片/文件；助手会生成结构化画像与最多 3 个澄清问题。'

  const errorBlock =
    error && error.kind !== 'validation' ? (
      <div style={{ marginTop: 12 }}>
        {error.kind === 'load' ? (
          <ErrorState error={error.error} title="需求详情加载失败" onRetry={() => loadDetail(reqId).catch((e) => setError({ kind: 'load', error: e }))} compact />
        ) : error.kind === 'baseline' ? (
          <Notice tone="danger" title="G0 基线确认未通过">
            {error.error ? errorText(error.error) : error.message}
            {error.error && errorMeta(error.error) ? <div className="xs-small xs-mono">{errorMeta(error.error)}</div> : null}
            {errorDetails(error.error || {}).length ? (
              <ul className="xs-small" style={{ marginTop: 6 }}>
                {errorDetails(error.error).slice(0, 6).map((f, i) => (
                  <li key={i}>· {f.field || '字段'}：{f.message || f.reason || '校验失败'}</li>
                ))}
              </ul>
            ) : null}
            <div className="xs-small" style={{ marginTop: 6 }}>
              未解决的缺口或冲突会阻止基线确认：请返回澄清步骤补齐（已填写内容不会丢失）。
            </div>
          </Notice>
        ) : error.kind === 'analyze' ? (
          <ErrorState error={error.error} title="分析失败（需求与已上传附件已保存）" onRetry={startAnalyze} compact />
        ) : error.kind === 'answers' ? (
          <ErrorState error={error.error} title="提交答复失败" onRetry={submitAnswers} compact />
        ) : error.kind === 'scheme' ? (
          <ErrorState error={error.error || error.message} title="生成方案失败（G0 已确认）" onRetry={() => generateScheme(false)} compact />
        ) : error.kind === 'create' ? (
          <ErrorState error={error.error} title="创建需求失败" onRetry={saveDraft} compact />
        ) : (
          <Notice tone="danger">{error.message || errorText(error.error)}</Notice>
        )}
      </div>
    ) : null

  return (
    <Fragment>
      <Modal
        open={open}
        title={titleText}
        subtitle={subtitle}
        size="wideMax"
        icon="file"
        onClose={onClose}
        dirty={dirty}
        onSaveDraft={async () => saveDraft(true)}
        className="xs-req-modal"
        bodyClassName="xs-req-modal__body"
      >
        <div ref={bodyRef} tabIndex={-1} onPaste={onPaste} className="xs-req-modal__inner">
          <ol className="xs-req-steps" aria-label="需求处理步骤">
            <li className={cx(step === 'form' ? 'is-current' : step === 'clarify' || step === 'output' ? 'is-done' : '')}>
              <span className="xs-req-steps__num">{step === 'form' ? '1' : <Icon name="check" size={12} />}</span>描述需求与上传
            </li>
            <li className={cx(step === 'clarify' ? 'is-current' : step === 'output' ? 'is-done' : '')}>
              <span className="xs-req-steps__num">{step === 'output' ? <Icon name="check" size={12} /> : '2'}</span>结构化澄清与 G0
            </li>
            <li className={cx(step === 'output' ? 'is-current' : '')}>
              <span className="xs-req-steps__num">3</span>生成方案与 Agent 输出
            </li>
          </ol>

          {loadingDetail ? <LoadingBlock label="正在加载需求详情" rows={4} /> : null}

          {error && error.kind === 'validation' && error.fields ? (
            <Notice tone="warning" title="请先修正以下问题">
              {Object.values(error.fields).join('；')}
            </Notice>
          ) : null}

          {!loadingDetail && restructuredRestoreNotice(restored)}

          {!loadingDetail && step === 'form' && !reqId ? (
            <div className="xs-stack xs-stack--sm">
              {lastDraft ? (
                <Notice
                  tone="info"
                  title="上次保存的需求草稿"
                  action={
                    <Button
                      size="sm"
                      icon="arrowRight"
                      onClick={() => {
                        setStep('clarify')
                        loadDetail(lastDraft.id, { step: 'clarify' })
                          .then(() => {
                            setLastDraft(null)
                            if (onSaved) onSaved(lastDraft.id)
                          })
                          .catch((e) => setError({ kind: 'load', error: e }))
                      }}
                    >
                      继续编辑：{lastDraft.title || lastDraft.id}
                    </Button>
                  }
                >
                  已保存草稿于 {fmtDateTime(lastDraft.savedAt)}。也可以忽略它，新建需求。
                </Notice>
              ) : null}
              <Field
                label="客户"
                htmlFor="xs-req-customer"
                required
                error={touched.customer && !customerId ? '请选择客户' : ''}
                hint={customersLoading ? '正在加载客户…' : customersError ? '客户列表加载失败，可重试' : '需求会继承客户归属与数据范围'}
                action={customersError ? <Button size="sm" variant="ghost" icon="refresh" onClick={loadCustomers}>重试</Button> : null}
              >
                <Select
                  id="xs-req-customer"
                  value={customerId}
                  data-autofocus={undefined}
                  onChange={(e) => {
                    setCustomerId(e.target.value)
                    setError(null)
                  }}
                  disabled={customersLoading}
                >
                  <option value="">{customersLoading ? '加载中…' : '请选择客户…'}</option>
                  {customers.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                      {c.region ? `（${c.region}）` : ''}
                    </option>
                  ))}
                  {customerId && !customers.some((c) => c.id === customerId) ? <option value={customerId}>{initialCustomerId && customerId === initialCustomerId ? '当前客户' : customerId}</option> : null}
                </Select>
              </Field>
              {customersError ? (
                <ErrorState error={customersError} title="客户列表加载失败" onRetry={loadCustomers} compact />
              ) : null}
              {!customersLoading && !customersError && !customers.length ? (
                <Notice tone="warning" title="还没有可选客户">
                  请先 <a href="#/customers/new">新增客户</a>，再回到这里创建需求。也可以先在客户管理中创建客户并记录联系人。
                </Notice>
              ) : null}
              <Field label="需求标题" htmlFor="xs-req-title" hint="可留空：将根据描述首句自动生成（最多 40 字），生成后仍可在此修改">
                <Input id="xs-req-title" value={title} onChange={(e) => { setTitle(e.target.value); setError(null) }} placeholder="例如：洗衣机门锁支架用无卤阻燃 PA66 方案" maxLength={120} />
              </Field>
              <Field
                label="描述需求"
                htmlFor="xs-req-desc"
                required
                error={touched.description && !description.trim() && !files.length ? '请描述需求，或至少上传一张图片/一个文件' : ''}
                hint="建议包含：应用场景/部件、颜色、性能与测试条件、阻燃/法规要求、成本目标、成型工艺。描述越具体，画像与匹配越准确。"
              >
                <Textarea
                  id="xs-req-desc"
                  data-autofocus="true"
                  rows={5}
                  value={description}
                  invalid={touched.description && !description.trim() && !files.length}
                  onChange={(e) => {
                    setDescription(e.target.value)
                    setError(null)
                  }}
                  placeholder="例如：洗衣机门锁支架，85℃ 漂洗水，白色，无卤阻燃，耐热和延展性要好，注塑成型，符合 RoHS/REACH…"
                />
              </Field>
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
                  accept={ACCEPT}
                  onClick={(e) => e.stopPropagation()}
                  onChange={(e) => {
                    addFiles(e.target.files)
                    e.target.value = ''
                  }}
                  aria-label="选择要上传的图片或文件"
                />
                <span className="xs-dropzone__title">
                  <Icon name="upload" size={16} /> 拖拽文件到此处，或<span className="xs-dropzone__btn">点击选择</span>
                </span>
                <span className="xs-dropzone__hint">支持 JPG/PNG/WEBP/PDF/DOCX/XLSX/CSV（单个 ≤ {MAX_FILE_MB} MB）；也可直接粘贴截图（Ctrl/⌘+V）</span>
              </div>
              {files.length ? (
                <div className="xs-files">
                  {files.map((f) => (
                    <FileRow key={f.id} item={f} onRemove={removeFile} onRetry={retryUpload} disabled={busy === 'analyze'} />
                  ))}
                </div>
              ) : null}
              <Notice tone="info" title="数据与边界">
                上传的图片/文件仅用于需求澄清与方案生成；助手不会把未确认字段写成已确认，也不会在关键硬约束确认前推荐生产配方。可随时“保存草稿”，稍后继续。
              </Notice>
              {errorBlock}
            </div>
          ) : null}

          {!loadingDetail && step === 'clarify' ? (
            <div className="xs-stack xs-stack--sm">
              <div className="xs-row xs-row--between">
                <div className="xs-row">
                  <Badge tone="info">{detail && detail.code ? detail.code : reqId}</Badge>
                  {detail && detail.status ? <StatusBadge map={REQ_STATUS} status={detail.status} fallback={detail.status_label} /> : null}
                  {detail && detail.title ? <span className="xs-strong">{detail.title}</span> : null}
                  {baseline && (baseline.id || baseline.version_no || baseline.confirmed) ? (
                    <Badge tone="success" icon="check">
                      G0 已确认{baseline.version_no ? ` · R${baseline.version_no}` : ''}
                    </Badge>
                  ) : (
                    <Badge tone="warning">G0 未确认</Badge>
                  )}
                </div>
                <div className="xs-row xs-row--tight">
                  <Button size="sm" icon="refresh" onClick={refreshDetail} loading={busy === 'refresh'} disabled={!!busy}>
                    刷新
                  </Button>
                </div>
              </div>

              {reqId && detail && detail.customer_name ? (
                <div className="xs-small xs-muted">
                  客户：<span className="xs-strong">{detail.customer_name}</span>
                  {detail.description ? ` · ${String(detail.description).slice(0, 180)}${String(detail.description).length > 180 ? '…' : ''}` : ''}
                </div>
              ) : null}

              {step === 'clarify' ? (
                <div className="xs-stack xs-stack--sm">
                  {detail && detail.description && !profile ? (
                    <div className="xs-annotation">
                      <div className="xs-annotation__meta">需求描述</div>
                      <div style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{detail.description}</div>
                    </div>
                  ) : null}
                  {!profile ? (
                    <EmptyState
                      icon="sparkle"
                      title="尚未生成需求画像"
                      description="点击“开始分析”让助手提取字段、区分已确认/假设/未知，并生成最多 3 个关键澄清问题。"
                      action={
                        <Button variant="primary" icon="sparkle" loading={busy === 'analyze'} onClick={startAnalyze} disabled={!!busy}>
                          开始分析
                        </Button>
                      }
                      compact
                    />
                  ) : (
                    <div data-step-focus tabIndex={-1}>
                      <ProfilePanel profile={profile} answers={answers} onAnswer={(id, val) => setAnswers((a) => ({ ...a, [id]: val }))} disabled={busy === 'answers' || busy === 'confirm'} maxGaps={3} highlightGapIds={touched.gaps ? gaps.map((g) => g.id) : []} />
                    </div>
                  )}

                  {profile && gaps.length ? (
                    <div className="xs-row">
                      <Button icon="send" loading={busy === 'answers'} disabled={!!busy} onClick={submitAnswers}>
                        提交澄清答复
                      </Button>
                      <span className="xs-small xs-muted">答复后自动重新计算缺口；未解决的阻断性缺口会阻止 G0 基线确认。</span>
                    </div>
                  ) : null}

                  {files.filter((f) => !f.server).length ? (
                    <div className="xs-files">
                      {files.filter((f) => !f.server).map((f) => (
                        <FileRow key={f.id} item={f} onRemove={removeFile} onRetry={retryUpload} disabled={!!busy} />
                      ))}
                    </div>
                  ) : null}

                  {detail && (detail.messages || []).length ? (
                    <details className="xs-candidate__details" open>
                      <summary>澄清对话记录（{detail.messages.length}）</summary>
                      <div className="xs-chat" style={{ marginTop: 8 }}>
                        {detail.messages.slice(-6).map((m, i) => {
                          const role = m.role || m.sender || m.author_role || 'assistant'
                          const content = messageText(m)
                          return (
                            <div key={m.id || i} className={`xs-msg ${role === 'user' ? 'xs-msg--user' : 'xs-msg--assistant'}`}>
                              <div className="xs-msg__meta">
                                {role === 'user' ? '我' : '小塑助手'} · {fmtDateTime(m.created_at || m.time)}
                              </div>
                              <div className="xs-msg__content">{content}</div>
                            </div>
                          )
                        })}
                      </div>
                    </details>
                  ) : null}

                  {detail && detail.analysis_error ? (
                    <Notice tone="warning" title="结构化解析未完全成功">
                      已展示可用的原始文本/部分字段；{detail.analysis_error}
                    </Notice>
                  ) : null}
                  {profile && profile.parse_error ? (
                    <Notice tone="warning" title="结构化解析失败，已保留原文">
                      {String(profile.parse_error)}
                    </Notice>
                  ) : null}

                  {!hasScheme ? (
                    <div className="xs-req-confirm">
                      <div>
                        <div className="xs-strong">确认 G0 并生成方案</div>
                        <div className="xs-small xs-muted" style={{ marginTop: 2 }}>
                          G0 基准确认后不可变；将按画像运行 R1 现有产品推荐 / R2 同基体优化，必要时需要 R3 库外探索授权。未确认字段不会被当作已确认硬约束。
                        </div>
                        <div className="xs-row" style={{ marginTop: 8, gap: 12, flexWrap: 'wrap', alignItems: 'flex-end' }}>
                          <Field label="单件重量（g，可选）" htmlFor="xs-req-weight" hint="用于单件成本估算">
                            <Input
                              id="xs-req-weight"
                              type="number"
                              min="0"
                              step="0.1"
                              style={{ width: 130 }}
                              value={partWeight}
                              onChange={(e) => setPartWeight(e.target.value)}
                              placeholder="如 460"
                            />
                          </Field>
                          <Field label="年用量（件，可选）" htmlFor="xs-req-volume" hint="用于年采购量参考">
                            <Input
                              id="xs-req-volume"
                              type="number"
                              min="0"
                              step="1000"
                              style={{ width: 150 }}
                              value={annualVolume}
                              onChange={(e) => setAnnualVolume(e.target.value)}
                              placeholder="如 500000"
                            />
                          </Field>
                        </div>
                        {blockedByGaps ? (
                          <div className="xs-small" style={{ color: 'var(--xs-color-warning)', marginTop: 4 }}>
                            <Icon name="alert" size={12} /> 还有 {gaps.filter((g) => g.blocking).length} 个阻断性缺口待回答。
                          </div>
                        ) : null}
                        {!canProceed ? (
                          <div className="xs-small xs-muted" style={{ marginTop: 4 }}>
                            <Icon name="lock" size={12} /> 当前角色无生成方案权限（需要材料/工艺工程师或管理员）；可以先澄清并保存草稿。
                          </div>
                        ) : null}
                      </div>
                      <Button variant="primary" icon="sparkle" loading={busy === 'confirm'} disabled={!!busy || !profile || !canProceed} onClick={confirmAndGenerate}>
                        {needG0 ? '确认 G0 并生成方案' : '生成方案'}
                      </Button>
                    </div>
                  ) : (
                    <Notice tone="success" title="该需求已有方案版本">
                      <div className="xs-row">
                        <Button variant="primary" icon="file" onClick={() => navigateTo(`/requirements/${reqId}/solutions/${detail.latest_scheme_id || detail.current_scheme_id || (detail.schemes && detail.schemes.length ? detail.schemes[detail.schemes.length - 1].id : '')}`)}>
                          查看最新方案
                        </Button>
                        <Button onClick={() => navigateTo(`/requirements/${reqId}`)}>返回需求详情</Button>
                      </div>
                    </Notice>
                  )}
                  {errorBlock}
                </div>
              ) : null}
            </div>
          ) : null}

          {!loadingDetail && step === 'output' ? (
            <div className="xs-stack xs-stack--sm">
              <div className="xs-req-success" role="status">
                <span className="xs-req-success__icon" aria-hidden="true">
                  <Icon name="checkCircle" size={22} />
                </span>
                <div className="xs-grow">
                  <div className="xs-strong">方案已生成 · Agent 输出</div>
                  <div className="xs-small xs-muted" style={{ marginTop: 2 }}>
                    {scheme && scheme.version_no ? `方案 V${scheme.version_no}` : scheme && scheme.code ? scheme.code : '新方案版本'}
                    {scheme && scheme.status ? ` · ${(SCHEME_STATUS[scheme.status] && SCHEME_STATUS[scheme.status].label) || scheme.status}` : ''}
                    {scheme && scheme.route_code ? ` · 路线 ${scheme.route_code}` : ''}
                    {scheme && (scheme.confidence !== undefined && scheme.confidence !== null) ? ` · 可信度 ${typeof scheme.confidence === 'number' ? (scheme.confidence <= 1 ? `${Math.round(scheme.confidence * 100)}%` : scheme.confidence) : scheme.confidence}` : ''}
                  </div>
                  <div className="xs-small xs-muted">旧版本保留只读；后续反馈/评审将生成新版本，不覆盖本版本。</div>
                </div>
                <StatusBadge map={SCHEME_STATUS} status={scheme && scheme.status} fallback={scheme && scheme.status_label} />
              </div>

              {scheme && Array.isArray(scheme.candidates) && scheme.candidates.length ? (
                <div className="xs-row xs-row--between">
                  <div className="xs-strong">候选速览（{scheme.candidates.length}）</div>
                  <a className="xs-btn xs-btn--ghost xs-btn--compact" href={`#/requirements/${reqId}/solutions/${(scheme && scheme.id) || (detail && (detail.latest_scheme_id || detail.current_scheme_id)) || ''}`} onClick={(e) => { e.preventDefault(); goSchemeDetail() }}>
                    查看方案详情 <Icon name="arrowRight" size={14} />
                  </a>
                </div>
              ) : null}
              {scheme && Array.isArray(scheme.candidates) && scheme.candidates.length ? (
                <div className="xs-col xs-col--tight">
                  {scheme.candidates.slice(0, 5).map((c, i) => (
                    <div className="xs-annotation" key={c.id || c.rank || i}>
                      <div className="xs-annotation__meta">
                        <span className="xs-strong" style={{ color: 'var(--xs-color-text-primary)' }}>
                          #{c.rank || i + 1} {c.title || c.name || c.product_name || '候选方案'}
                        </span>
                        {c.route_code || c.route ? <Badge tone="info">{c.route_code || c.route}</Badge> : null}
                        {(c.match_score !== undefined && c.match_score !== null) ? <Badge tone="neutral">匹配 {typeof c.match_score === 'number' ? Math.round(c.match_score <= 1 ? c.match_score * 100 : c.match_score) : c.match_score}</Badge> : null}
                        {(c.gap_count !== undefined && c.gap_count !== null) ? <Badge tone={c.gap_count > 0 ? 'warning' : 'success'}>缺口 {c.gap_count}</Badge> : null}
                      </div>
                      {c.summary || c.rationale ? <div className="xs-small xs-muted">{c.summary || c.rationale}</div> : null}
                    </div>
                  ))}
                </div>
              ) : null}

              <ReportPreview
                src={scheme ? withCacheBust(reportOf(scheme).inline_url, reportStamp) : ''}
                title="Agent 输出 · HTML 报告预览"
                height={420}
                onOpen={() => openReport('open')}
                onDownload={() => openReport('download')}
                onRetry={() => setReportStamp(Date.now())}
                note="报告在沙箱 iframe 中只读预览（不开启同源与脚本权限）；如需打印或完整交互，请使用“新窗口打开”或下载。报告由服务端生成，旧版本可回放。"
                emptyText={scheme ? '报告尚未生成或未返回预览地址' : '正在获取方案报告'}
              />

              {!reportOf(scheme || {}).inline_url ? (
                <Notice tone="info" title="报告预览暂不可用">
                  方案已生成但尚未返回报告预览地址；可点击“查看方案详情”查看方案内容，或在方案详情页重试生成报告。
                </Notice>
              ) : null}

              <div className="xs-row xs-row--between">
                <div className="xs-row">
                  <Button icon="external" onClick={() => openReport('open')} disabled={!reportOf(scheme || {}).inline_url}>
                    新窗口打开
                  </Button>
                  <Button icon="download" onClick={() => openReport('download')} disabled={!reportOf(scheme || {}).inline_url}>
                    下载报告
                  </Button>
                </div>
                {errorBlock}
              </div>
            </div>
          ) : null}

          {!loadingDetail && step !== 'output' && errorBlock && step === 'form' ? null : null}
        </div>
      </Modal>

      <Modal
        open={r3Open}
        title="需要授权库外探索（R3）"
        subtitle="当前知识库与产品库证据不足以形成推荐，系统不会编造数值或引用"
        size="confirm"
        icon="shield"
        onClose={() => setR3Open(false)}
        footer={
          <Fragment>
            <Button onClick={() => setR3Open(false)}>暂不授权，返回</Button>
            <Button variant="primary" icon="shield" loading={busy === 'confirm'} onClick={authorizeR3}>
              授权库外探索并重试
            </Button>
          </Fragment>
        }
      >
        <div className="xs-stack xs-stack--sm">
          <Notice tone="warning" title="为什么需要授权">
            R3 会在公开文献/专利/标准等库外来源中检索证据，并标注「库外待验证」。这类结果只作为探索线索，不是生产配方或合规结论；未经授权的 R3 不会自动执行。
          </Notice>
          <p className="xs-muted">授权后，系统会以 <code className="xs-code">{'{authorize_external: true}'}</code> 重新生成方案；若仍无足够证据，会如实返回证据不足，而不是降低硬门槛或编造数值。</p>
          {r3 && r3.message ? <div className="xs-small xs-muted">服务端说明：{r3.message}</div> : null}
          <p className="xs-small xs-muted">已确认的 G0 基线保持不变；此次授权只作用于本次方案生成，不改变后续默认设置。</p>
        </div>
      </Modal>
    </Fragment>
  )
}

function restructuredRestoreNotice(restored) {
  if (!restored) return null
  return (
    <div style={{ marginBottom: 8 }}>
      <Notice tone="info" title="已恢复本机需求草稿">
        已恢复上次未提交的需求描述与客户选择（附件与对话不会从浏览器恢复；如已保存到服务端，请从“上次保存的需求草稿”继续）。
      </Notice>
    </div>
  )
}

export default NewRequirementModal
