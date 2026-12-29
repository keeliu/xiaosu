// 知识库管理：文档库/审核队列/召回评测、上传、详情与审核发布/退役/回滚、检索调试、WeKnora 降级提示。
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { h, Fragment } from '../jsx.js'
import { api, errorMeta, errorText, genKey } from '../api.js'
import { Icon } from '../icons.jsx'
import {
  Badge,
  Button,
  Card,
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
  Pill,
  Progress,
  Select,
  Skeleton,
  StatusBadge,
  Tabs,
  TableWrap,
  Textarea,
  Th,
  cx,
} from '../ui.jsx'
import {
  ASSET_TYPES,
  CLASSIFICATIONS,
  KA_STATUS,
  fmtBytes,
  fmtDateTime,
  fmtRelative,
  listOf,
  totalOf,
  useQueryParams,
  useResource,
} from '../util.js'

const ASSET_TYPES_MAP = ASSET_TYPES
const ASSET_TYPE_LABELS = ASSET_TYPES
const CLASS_TONE = { public: 'neutral', internal: 'info', confidential: 'warning', restricted: 'danger' }
const SYNC_LABELS = { local_only: '仅本地', pending: '待同步', synced: '已同步', failed: '同步失败' }
const SYNC_TONE = { local_only: 'neutral', pending: 'warning', synced: 'success', failed: 'danger' }

const ACTION_META = {
  approve: { title: '通过审核', label: '通过审核', bodyKey: 'comment', required: false, tone: 'primary', placeholder: '可填写审核意见（将写入审核记录与审计）…', hint: '通过后资产进入“已审核待发布”，仍需发布才对外可检索；高风险内容要求审核人 ≠ 上传人。' },
  reject: { title: '驳回审核', label: '确认驳回', bodyKey: 'comment', required: true, tone: 'danger', placeholder: '请填写驳回原因与需要补充/修正的内容…', hint: '驳回原因必填；资产不会对外检索，上传人可修正后重新提交版本。' },
  publish: { title: '发布知识资产', label: '确认发布', bodyKey: 'comment', required: false, tone: 'primary', placeholder: '可填写发布说明（可选）…', hint: '发布生成不可变新版本并对外可检索；旧版保留供已封存报告引用。' },
  retire: { title: '退役知识资产', label: '确认退役', bodyKey: 'reason', required: true, tone: 'danger', placeholder: '请填写退役原因（将写入审计）…', hint: '退役后退出默认检索；历史引用与旧版报告仍保留。' },
  rollback: { title: '回滚到该版本', label: '确认回滚', bodyKey: 'reason', required: true, tone: 'danger', placeholder: '请填写回滚原因（将写入审计）…', hint: '回滚会生成新版本并重建检索映射，不覆盖历史版本。' },
  'retry-sync': { title: '重试 WeKnora 同步', label: '重试同步', bodyKey: '', required: false, tone: 'primary', noInput: true, hint: '仅重试同步，不改变资产状态与版本；WeKnora 不可用时保持本地证据并显式降级。' },
  reparse: { title: '重新解析', label: '重新解析', bodyKey: '', required: false, tone: 'primary', noInput: true, hint: '重新解析原件并重建片段；不会发布或改变审核状态。' },
}

function parseTags(s) {
  return String(s || '')
    .split(/[,，;；\s]+/)
    .map((x) => x.trim())
    .filter(Boolean)
}

// ---------------- 上传弹窗 ----------------

function UploadModal({ open, ctx, onClose, onDone }) {
  const [form, setForm] = useState({ title: '', asset_type: 'tds', classification: 'internal', license: '', source_url: '', valid_from: '', valid_to: '', tags: '', product_id: '' })
  const [file, setFile] = useState(null)
  const [progress, setProgress] = useState(0)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [result, setResult] = useState(null)
  const [products, setProducts] = useState([])
  const [drag, setDrag] = useState(false)
  const inputRef = useRef(null)
  const idemRef = useRef(null)

  useEffect(() => {
    if (!open) return
    setForm({ title: '', asset_type: 'tds', classification: 'internal', license: '', source_url: '', valid_from: '', valid_to: '', tags: '', product_id: '' })
    setFile(null)
    setProgress(0)
    setBusy(false)
    setError(null)
    setResult(null)
    idemRef.current = null
    api
      .mdList('products', { page_size: 100 })
      .then((d) => setProducts(listOf(d)))
      .catch(() => setProducts([]))
  }, [open])

  const pickFile = (f) => {
    if (!f) return
    const ext = (f.name.split('.').pop() || '').toLowerCase()
    if (!['pdf', 'docx', 'xlsx', 'xls', 'pptx', 'txt', 'md', 'csv', 'html', 'htm', 'png', 'jpg', 'jpeg', 'webp'].includes(ext)) {
      setError({ _local: true, message: `不支持的文件类型 .${ext}；支持 PDF/DOCX/XLSX/XLS/PPTX/TXT/MD/CSV/HTML/图片` })
      return
    }
    if (f.size > 50 * 1024 * 1024) {
      setError({ _local: true, message: '文件超过 50 MB 上限，请拆分或压缩后上传' })
      return
    }
    setFile(f)
    setError(null)
  }

  const submit = async () => {
    if (busy) return
    const errs = {}
    if (!form.title.trim()) errs.title = '标题必填'
    if (!form.asset_type) errs.asset_type = '请选择资料类型'
    if (!form.file && !file) errs.file = '请选择要上传的原件文件'
    if (form.source_url && !/^https?:\/\/[^\s]+$/i.test(form.source_url.trim())) errs.source_url = '来源链接需为 http(s) URL'
    if (form.valid_from && form.valid_to && form.valid_from > form.valid_to) errs.valid_to = '失效日期不能早于生效日期'
    if (Object.keys(errs).length) {
      setError({ _local: true, message: Object.values(errs)[0], fields: errs })
      return
    }
    setBusy(true)
    setError(null)
    setProgress(0)
    if (!idemRef.current) idemRef.current = genKey('knowledge')
    try {
      const fields = {
        title: form.title.trim(),
        asset_type: form.asset_type,
        classification: form.classification,
        license: form.license.trim(),
        source_url: form.source_url.trim(),
        valid_from: form.valid_from || undefined,
        valid_to: form.valid_to || undefined,
        tags: parseTags(form.tags).join(','),
        product_id: form.product_id || undefined,
      }
      const res = await api.uploadKnowledgeAsset(fields, file, (p) => setProgress(p), idemRef.current)
      idemRef.current = null
      setResult(res || {})
      ctx.toast('success', '知识文档已上传并解析；请查看详情并按需审核发布')
      if (onDone) onDone(res || {})
    } catch (e) {
      setError(e)
      ctx.toast('error', `上传失败：${errorText(e)}`, { error: e })
    } finally {
      setBusy(false)
    }
  }

  const fields = (error && error._local && error.fields) || {}
  if (result) {
    return (
      <Modal
        open={open}
        title="上传结果"
        subtitle="原件已保存并尝试解析；未审核发布前不会进入正式检索"
        size="wide"
        icon="checkCircle"
        onClose={onClose}
        footer={
          <Fragment>
            <Button
              variant="primary"
              icon="eye"
              onClick={() => {
                if (onDone) onDone(result, true)
                onClose()
              }}
            >
              查看文档详情
            </Button>
            <Button onClick={onClose}>关闭</Button>
          </Fragment>
        }
      >
        <div className="xs-stack xs-stack--sm">
          <Notice tone={result.parse_error ? 'warning' : 'success'} title={result.parse_error ? '已上传，但解析存在问题' : '上传成功'}>
            《{result.title || form.title}》 v{result.version_no || 1} · 当前状态：{result.status_label || result.status || '—'}
            {result.parse_error ? `；解析错误：${result.parse_error}` : ''}
          </Notice>
          <DetailList
            columns={2}
            items={[
              { label: '资产编号', value: result.asset_key || '—' },
              { label: '类型', value: result.asset_type_label || ASSET_TYPE_LABELS[result.asset_type] || result.asset_type },
              { label: '密级', value: result.classification_label || CLASSIFICATIONS[result.classification] || result.classification },
              { label: '可检索片段', value: `${result.chunk_count ?? (result.chunks || []).length} 段` },
              { label: '解析警告', value: (result.parse_warnings || result.warnings || []).length ? (result.parse_warnings || result.warnings).join('；') : '无', wide: true },
              { label: '同步状态', value: result.sync_status_label || SYNC_LABELS[result.sync_status] || result.sync_status || '—' },
            ]}
          />
          <div className="xs-small xs-muted">下一步：在文档详情中确认解析内容；由有审核权限的同事通过审核并发布后，才会参与正式检索。WeKnora 未配置/不可用时使用本地证据并显式标注降级。</div>
        </div>
      </Modal>
    )
  }

  return (
    <Modal
      open={open}
      title="上传知识文档"
      subtitle="上传原件并解析为可检索片段；上传后进入待审核/待校对状态，发布前不参与正式检索"
      size="wide"
      icon="upload"
      onClose={() => !busy && onClose()}
      dirty={!busy && !!(form.title || file)}
      footer={
        <Fragment>
          <Button onClick={onClose} disabled={busy}>
            取消
          </Button>
          <Button variant="primary" icon="upload" loading={busy} disabled={busy} onClick={submit}>
            {busy ? `上传中 ${progress}%` : '上传并解析'}
          </Button>
        </Fragment>
      }
    >
      <div className="xs-stack xs-stack--sm">
        <Notice tone="info" title="解析与发布说明">
          支持 PDF/DOCX/XLSX/XLS/PPTX/TXT/MD/CSV/HTML/图片；上传即保存原件并尝试解析。图片依赖可选 OCR，未启用时会提示请人工补全。发布前需审核并通过元数据/许可/内容完整性校验。
        </Notice>
        <div className="xs-form-grid">
          <Field label="标题" htmlFor="xs-ku-title" required error={fields.title} className="xs-field--full">
            <Input id="xs-ku-title" value={form.title} invalid={!!fields.title} onChange={(e) => { setForm((f) => ({ ...f, title: e.target.value })); setError(null) }} placeholder="例如：XX 牌号 PA66-GF30 TDS（2026 版）" autoFocus data-autofocus="true" />
          </Field>
          <Field label="资料类型" htmlFor="xs-ku-type" required error={fields.asset_type}>
            <Select id="xs-ku-type" value={form.asset_type} onChange={(e) => setForm((f) => ({ ...f, asset_type: e.target.value }))}>
              {Object.keys(ASSET_TYPES_MAP).map((k) => (
                <option key={k} value={k}>
                  {ASSET_TYPES_MAP[k]}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="密级 / 可见范围" htmlFor="xs-ku-class" required hint="受控/机密属于高风险，内部演示需双人审核（审核人≠上传人）">
            <Select id="xs-ku-class" value={form.classification} onChange={(e) => setForm((f) => ({ ...f, classification: e.target.value }))}>
              {(Object.keys(CLASSIFICATIONS) || []).map((k) => (
                <option key={k} value={k}>
                  {CLASSIFICATIONS[k]}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="许可 / 授权说明" htmlFor="xs-ku-license" hint="未登记许可或“unknown”会阻止发布；请据实填写">
            <Input id="xs-ku-license" value={form.license} onChange={(e) => setForm((f) => ({ ...f, license: e.target.value }))} placeholder="例如：供应商授权公开资料 / 内部使用 / CC-BY-4.0" />
          </Field>
          <Field label="来源 URL" htmlFor="xs-ku-source" error={fields.source_url} hint="仅 http(s)；专利/标准建议填写官方来源">
            <Input id="xs-ku-source" value={form.source_url} invalid={!!fields.source_url} onChange={(e) => { setForm((f) => ({ ...f, source_url: e.target.value })); setError(null) }} placeholder="https://…" inputMode="url" />
          </Field>
          <Field label="生效日期" htmlFor="xs-ku-from">
            <Input id="xs-ku-from" type="date" value={form.valid_from} onChange={(e) => setForm((f) => ({ ...f, valid_from: e.target.value }))} />
          </Field>
          <Field label="失效日期" htmlFor="xs-ku-to" error={fields.valid_to}>
            <Input id="xs-ku-to" type="date" value={form.valid_to} invalid={!!fields.valid_to} min={form.valid_from || undefined} onChange={(e) => setForm((f) => ({ ...f, valid_to: e.target.value }))} />
          </Field>
          <Field label="标签" htmlFor="xs-ku-tags" hint="逗号或空格分隔，用于检索与分类">
            <Input id="xs-ku-tags" value={form.tags} onChange={(e) => setForm((f) => ({ ...f, tags: e.target.value }))} placeholder="例如：PA66, 阻燃, 家电" />
          </Field>
          <Field label="关联产品（可选）" htmlFor="xs-ku-product" hint={products.length ? '关联后可在产品详情与以图找品中引用' : '无可用产品列表时可不选；待产品发布后再关联'}>
            <Select id="xs-ku-product" value={form.product_id} onChange={(e) => setForm((f) => ({ ...f, product_id: e.target.value }))}>
              <option value="">不关联产品</option>
              {products.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name || p.grade_code || p.id}
                </option>
              ))}
            </Select>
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
            accept=".pdf,.docx,.xlsx,.xls,.pptx,.txt,.md,.csv,.html,.htm,.png,.jpg,.jpeg,.webp"
            onClick={(e) => e.stopPropagation()}
            onChange={(e) => {
              pickFile(e.target.files && e.target.files[0])
              e.target.value = ''
            }}
            aria-label="选择要上传的知识文档原件"
          />
          <span className="xs-dropzone__title">
            <Icon name="upload" size={16} /> {file ? `已选择：${file.name}` : '点击选择或拖拽原件到此处'}
          </span>
          <span className="xs-dropzone__hint">{file ? `${fmtBytes(file.size)} · 点击可重新选择` : 'PDF / DOCX / XLSX / XLS / PPTX / TXT / MD / CSV / HTML / 图片，单个 ≤ 50 MB'}</span>
          {fields.file ? <span className="xs-field__error">{fields.file}</span> : null}
        </div>
        {busy ? (
          <div>
            <Progress value={progress} label="正在上传原件…" />
          </div>
        ) : null}
        {error && !error._local ? (
          <ErrorState error={error} title="上传失败" compact onRetry={submit} />
        ) : null}
        {result && (result.parse_warnings || result.warnings || []).length ? (
          <Notice tone="warning" title="解析提示">{(result.parse_warnings || result.warnings).join('；')}</Notice>
        ) : null}
      </div>
    </Modal>
  )
}

// ---------------- 审核 / 发布 / 退役 动作弹窗 ----------------

function ActionModal({ action, asset, ctx, onClose, onDone }) {
  const meta = action ? ACTION_META[action] : null
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  useEffect(() => {
    if (action) {
      setText('')
      setError(null)
      setBusy(false)
    }
  }, [action, asset && asset.id])
  if (!action || !asset || !meta) return null
  const submit = async () => {
    if (busy) return
    if (meta.required && !text.trim()) {
      setError({ _local: true, message: '请填写原因/意见（必填）' })
      return
    }
    setBusy(true)
    setError(null)
    try {
      const body = meta.noInput ? {} : { [meta.bodyKey]: text.trim() }
      const res = await api.knowledgeAction(asset.id, action, body)
      ctx.toast('success', `${meta.title.replace(/^确认/, '')}：操作成功`)
      onDone(action, res || {})
    } catch (e) {
      setError(e)
      if (e && e.status === 409) {
        try {
          // 状态冲突时同步最新状态提示
        } catch (e2) {
          /* ignore */
        }
      }
    } finally {
      setBusy(false)
    }
  }
  const extra = []
  if (action === 'publish' && (asset.publish_blockers || []).length) {
    extra.push(
      <Notice tone="danger" title="发布阻断项" key="blockers">
        <ul className="xs-small">
          {(asset.publish_blockers || []).map((b, i) => (
            <li key={i}>· {b.field || '字段'}：{b.reason || b.message || '校验未通过'}</li>
          ))}
        </ul>
        <div className="xs-small" style={{ marginTop: 4 }}>阻断项未修复前发布会被服务端拒绝；请先重新解析或补充元数据。</div>
      </Notice>,
    )
  }
  if (action === 'reject' && asset.review_comment) {
    extra.push(<Notice tone="info" key="prev">上次审核意见：{asset.review_comment}</Notice>)
  }
  return (
    <Modal
      open={!!action}
      title={`${meta.title} · ${asset.title || asset.asset_key || ''}`}
      subtitle={`当前状态：${asset.status_label || (KA_STATUS[asset.status] && KA_STATUS[asset.status].label) || asset.status} · 版本 v${asset.version_no || 1}`}
      size="wide"
      icon={meta.tone === 'danger' ? 'alert' : 'shield'}
      onClose={() => !busy && onClose()}
      footer={
        <Fragment>
          <Button onClick={onClose} disabled={busy}>
            取消
          </Button>
          <Button variant={meta.tone} icon={action === 'reject' || action === 'retire' ? 'xCircle' : 'check'} loading={busy} disabled={busy || (action === 'publish' && (asset.publish_blockers || []).length > 0)} onClick={submit}>
            {meta.label}
          </Button>
        </Fragment>
      }
    >
      <div className="xs-stack xs-stack--sm">
        <Notice tone={meta.tone === 'danger' ? 'warning' : 'info'}>{meta.hint}</Notice>
        {extra}
        {!meta.noInput ? (
          <Field label={meta.bodyKey === 'reason' ? '原因（必填）' : '审核意见（可选）'} htmlFor="xs-ka-action-text" required={meta.required} error={error && error._local ? error.message : ''}>
            <Textarea id="xs-ka-action-text" rows={4} value={text} onChange={(e) => { setText(e.target.value); setError(null) }} placeholder={meta.placeholder} autoFocus data-autofocus="true" />
          </Field>
        ) : null}
        {action === 'retry-sync' && asset.sync_status ? (
          <div className="xs-small xs-muted">
            当前同步状态：{SYNC_LABELS[asset.sync_status] || asset.sync_status}（{asset.sync_status_label || asset.sync_status}）{asset.weknora_doc_id ? ` · WeKnora 文档 ${asset.weknora_doc_id}` : ''}
          </div>
        ) : null}
        {error && !error._local ? (
          <Notice tone="danger" title="操作失败">
            {errorText(error)}
            {errorMeta(error) ? <div className="xs-small xs-mono">{errorMeta(error)}</div> : null}
          </Notice>
        ) : null}
      </div>
    </Modal>
  )
}

// ---------------- 文档详情抽屉 ----------------

function AssetDetailDrawer({ assetId, ctx, onClose, open, onChanged, onAction }) {
  const res = useResource(() => (assetId ? api.knowledgeAsset(assetId) : Promise.resolve(null)), [assetId, ctx.pageNonce])
  const a = res.data || null
  const aa = (a && a.allowed_actions) || {}
  const actBtn = (action, label, opts = {}) => (
    <Button size="sm" variant={opts.variant || 'secondary'} icon={opts.icon} onClick={() => onAction(action, a)}>
      {label}
    </Button>
  )
  const canAny = a && (aa.approve || aa.reject || aa.publish || aa.retire || aa.rollback || aa.retry_sync || aa.reparse)
  return (
    <Drawer
      open={open}
      title={a ? a.title || a.asset_key || '文档详情' : '文档详情'}
      subtitle={a ? `${ASSET_TYPE_LABELS[a.asset_type] || a.asset_type_label || a.asset_type || ''} · v${a.version_no || 1} · ${a.asset_key || ''}` : ''}
      size="lg"
      icon="file"
      onClose={onClose}
      footer={
        a ? (
          <Fragment>
            {aa.approve ? actBtn('approve', '通过审核', { variant: 'primary', icon: 'check' }) : null}
            {aa.reject ? actBtn('reject', '驳回', { variant: 'danger-ghost', icon: 'xCircle' }) : null}
            {aa.publish ? actBtn('publish', '发布', { variant: 'primary', icon: 'upload' }) : null}
            {aa.retire ? actBtn('retire', '退役', { variant: 'danger-ghost', icon: 'archive' }) : null}
            {aa.rollback ? actBtn('rollback', '回滚到此版本', { variant: 'danger-ghost', icon: 'refresh' }) : null}
            {aa.retry_sync ? actBtn('retry-sync', '重试同步', { icon: 'refresh' }) : null}
            {aa.reparse ? actBtn('reparse', '重新解析', { icon: 'refresh' }) : null}
            <Button size="sm" icon="refresh" onClick={res.reload}>
              刷新
            </Button>
            <Button size="sm" onClick={onClose}>
              关闭
            </Button>
          </Fragment>
        ) : (
          <Button onClick={onClose}>关闭</Button>
        )
      }
    >
      {res.loading && !a ? (
        <LoadingBlock label="正在加载文档详情" rows={5} />
      ) : res.error && !a ? (
        <ErrorState error={res.error} title="文档详情加载失败" onRetry={res.reload} />
      ) : a ? (
        <div className="xs-stack xs-stack--sm">
          {!canAny ? (
            <Notice tone="neutral" title="当前账号/状态下没有可执行的审核或发布操作">
              可查看元数据、片段与版本历史；{a.status === 'published' ? '已发布内容仅审核/发布角色可退役或回滚。' : '审核/发布/退役需要对应角色权限，或当前状态不允许该操作。'}
            </Notice>
          ) : null}
          {a.is_high_risk ? (
            <Notice tone="warning" title="高风险内容">
              受控/机密或特定类型（配方/专利/法规）属于高风险；审核人不能是上传人，发布需通过双人审核门禁。
            </Notice>
          ) : null}
          {a.status === 'published' && a.valid_to && new Date(a.valid_to) < new Date() ? (
            <Notice tone="warning" title="已过期">该已发布文档已过期，不再参与默认检索；请更新到新版本或退役。</Notice>
          ) : null}
          <div className="xs-row">
            <StatusBadge map={KA_STATUS} status={a.status} fallback={a.status_label} />
            <Badge tone={CLASS_TONE[a.classification] || 'neutral'}>{a.classification_label || CLASSIFICATIONS[a.classification] || a.classification}</Badge>
            <Badge tone={SYNC_TONE[a.sync_status] || 'neutral'}>{a.sync_status_label || SYNC_LABELS[a.sync_status] || a.sync_status || '仅本地'}</Badge>
            {a.is_effective ? <Badge tone="success">有效可检索</Badge> : <Badge tone="neutral">当前不可检索</Badge>}
            {a.is_demo ? <Badge tone="warning">演示数据</Badge> : null}
            {(a.tags || []).map((t) => (
              <span className="xs-tag" key={t}>
                {t}
              </span>
            ))}
          </div>
          {a.parse_error ? (
            <Notice tone="danger" title="解析失败/错误">{a.parse_error}。可点击“重新解析”重试；解析失败的内容不能发布。</Notice>
          ) : null}
          {(a.parse_warnings || a.warnings || []).length ? (
            <Notice tone="warning" title="解析警告">{(a.parse_warnings || a.warnings).join('；')}</Notice>
          ) : null}
          {(a.publish_blockers || []).length ? (
            <Notice tone="warning" title="发布阻断项">
              <ul className="xs-small">
                {(a.publish_blockers || []).map((b, i) => (
                  <li key={i}>· {b.field || '字段'}：{b.reason || b.message || '校验未通过'}</li>
                ))}
              </ul>
            </Notice>
          ) : null}
          {a.review_comment ? (
            <Notice tone="info" title="最近审核意见">{a.review_comment}{a.reviewed_by_name ? ` · ${a.reviewed_by_name}` : ''}{a.reviewed_at ? ` · ${fmtDateTime(a.reviewed_at)}` : ''}</Notice>
          ) : null}

          <Card title="元数据" titleClassName="" pad>
            <DetailList
              columns={2}
              items={[
                { label: '标题', value: a.title },
                { label: '资产编号', value: <span className="xs-mono">{a.asset_key || '—'}</span> },
                { label: '类型', value: a.asset_type_label || ASSET_TYPE_LABELS[a.asset_type] || a.asset_type },
                { label: '当前版本', value: `v${a.version_no || 1}` },
                { label: '密级', value: a.classification_label || CLASSIFICATIONS[a.classification] || a.classification },
                { label: '许可', value: a.license || '—' },
                { label: '来源 URL', value: a.source_url && /^https?:\/\//i.test(String(a.source_url)) ? <a href={a.source_url} target="_blank" rel="noopener noreferrer">{a.source_url} <Icon name="external" size={11} /></a> : a.source_url || '—', wide: true },
                { label: '生效日期', value: a.valid_from || '—' },
                { label: '失效日期', value: a.valid_to || '—' },
                { label: '上传人', value: a.uploaded_by_name || '—' },
                { label: '上传时间', value: fmtDateTime(a.created_at) },
                { label: '关联产品', value: a.product_name || a.product_id || '—' },
                { label: '原件', value: `${a.original_filename || '—'}${a.size ? ` · ${fmtBytes(a.size)}` : ''}`, wide: true },
                { label: '内容哈希', value: <span className="xs-mono">{a.content_hash || '—'}</span>, wide: true },
                { label: '发布人 / 时间', value: `${a.published_by_name || '—'}${a.published_at ? ` · ${fmtDateTime(a.published_at)}` : ''}` },
                { label: '最近更新', value: fmtDateTime(a.updated_at) },
              ]}
            />
          </Card>

          <Card title="WeKnora 映射与同步">
            <DetailList
              columns={2}
              items={[
                { label: '同步状态', value: <Badge tone={SYNC_TONE[a.sync_status] || 'neutral'}>{a.sync_status_label || SYNC_LABELS[a.sync_status] || a.sync_status || '仅本地'}</Badge> },
                { label: 'WeKnora 文档 ID', value: a.weknora_doc_id || '—' },
                { label: 'WeKnora KB', value: a.weknora_kb_id || '—' },
                { label: '最近索引时间', value: a.indexed_at ? fmtDateTime(a.indexed_at) : '—' },
              ]}
            />
            <div className="xs-small xs-muted" style={{ marginTop: 8 }}>
              WeKnora 未配置或不可用时，检索会显式降级为本地已发布证据；同步失败不会被记为已索引，可重试。
            </div>
          </Card>

          <Card title={`版本时间线（${(a.versions || []).length}）`} subtitle="发布生成不可变版本；旧版本保留供已封存报告引用">
            {(a.versions || []).length ? (
              <ol className="xs-timeline">
                {(a.versions || []).map((v) => (
                  <li key={v.id} className={`xs-timeline__item ${v.id === a.id ? 'xs-timeline__item--active' : ''}`}>
                    <div className="xs-timeline__head">
                      <div className="xs-timeline__title">
                        <span className="xs-mono">v{v.version_no}</span>
                        <StatusBadge map={KA_STATUS} status={v.status} fallback={v.status_label} />
                        {v.is_current ? <Badge tone="success">当前有效</Badge> : null}
                        {v.id === a.id ? <Badge tone="accent">当前查看</Badge> : null}
                      </div>
                      <span className="xs-timeline__time">{fmtDateTime(v.published_at || v.created_at)}</span>
                    </div>
                    <div className="xs-timeline__meta">
                      <span>{v.title}</span>
                      {v.uploaded_by_name ? <span>上传人 {v.uploaded_by_name}</span> : null}
                      {v.valid_to ? <span>有效期至 {v.valid_to}</span> : null}
                      {v.content_hash ? <span className="xs-mono">hash {String(v.content_hash).slice(0, 12)}…</span> : null}
                    </div>
                  </li>
                ))}
              </ol>
            ) : (
              <div className="xs-small xs-muted">暂无版本历史</div>
            )}
          </Card>

          <Card title={`审核记录（${(a.approvals || []).length}）`}>
            {(a.approvals || []).length ? (
              <ol className="xs-timeline">
                {(a.approvals || []).map((ap) => (
                  <li key={ap.id} className="xs-timeline__item">
                    <div className="xs-timeline__head">
                      <div className="xs-timeline__title">
                        {ap.gate} · {ap.decision === 'approved' ? '通过' : ap.decision === 'rejected' ? '驳回' : ap.decision} · {ap.actor_name || ap.actor_role || '—'}
                      </div>
                      <span className="xs-timeline__time">{fmtDateTime(ap.created_at)}</span>
                    </div>
                    {ap.comment ? <div className="xs-timeline__body">{ap.comment}</div> : null}
                  </li>
                ))}
              </ol>
            ) : (
              <div className="xs-small xs-muted">尚无审核记录；上传后需审核通过并发布。</div>
            )}
          </Card>

          <Card title={`检索片段（${(a.chunks || []).length}）`} subtitle="发布后可被检索；定位（locator）用于证据引用">
            {(a.chunks || []).length ? (
              <div style={{ maxHeight: 420, overflowY: 'auto' }}>
                {(a.chunks || []).map((c) => (
                  <div className="xs-chunk" key={c.id || c.chunk_no}>
                    <div className="xs-chunk__meta">
                      <span>#{c.chunk_no}</span>
                      <span>locator：{c.locator || '—'}</span>
                      {c.content_hash ? <span>hash {String(c.content_hash).slice(0, 10)}…</span> : null}
                    </div>
                    <div className="xs-chunk__text">{c.text}</div>
                  </div>
                ))}
              </div>
            ) : (
              <EmptyState icon="file" title="暂无可检索片段" description="解析失败或尚未解析；可点击“重新解析”。缺失片段会阻止发布。" compact />
            )}
          </Card>
        </div>
      ) : null}
    </Drawer>
  )
}

// ---------------- 检索调试 ----------------

function SearchDebug({ ctx, overview }) {
  const [q, setQ] = useState('')
  const [topK, setTopK] = useState(5)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [res, setRes] = useState(null)
  const run = async (e) => {
    if (e) e.preventDefault()
    if (!q.trim() || busy) return
    setBusy(true)
    setError(null)
    try {
      const data = await api.knowledgeSearch({ q: q.trim(), top_k: topK })
      setRes(data || {})
    } catch (e2) {
      setError(e2)
      setRes(null)
    } finally {
      setBusy(false)
    }
  }
  const wk = (overview && overview.weknora) || {}
  const wkKnown = !!(overview && (overview.weknora || overview.connection))
  return (
    <Card
      title="检索调试（只读）"
      subtitle="仅检索已发布、有效且当前账号有权访问的片段；不写任何数据（除检索审计日志）"
      actions={wkKnown ? <Badge tone={wk.degraded ? 'warning' : 'success'}>{wk.degraded ? 'WeKnora 降级 · 本地证据' : 'WeKnora 正常'}</Badge> : <Badge tone="neutral">正在检查连接状态…</Badge>}
    >
      {wkKnown && (wk.degraded || !wk.configured) ? (
        <div style={{ marginBottom: 10 }}>
          <Notice tone="warning" title="WeKnora 未配置/不可用">
            {wk.message || '未配置 WeKnora：使用本地已发布证据检索，结果会显式标注降级与原因；不会把未发布草稿当作正式答案。'}
          </Notice>
        </div>
      ) : null}
      <form className="xs-row xs-row--nowrap" onSubmit={run} role="search" aria-label="知识检索调试" style={{ alignItems: 'flex-end', flexWrap: 'wrap' }}>
        <div className="xs-grow" style={{ minWidth: 200 }}>
          <label className="xs-field__label" htmlFor="xs-kb-search-q">
            查询
          </label>
          <Input id="xs-kb-search-q" value={q} onChange={(e) => setQ(e.target.value)} placeholder="例如：PA66-GF30 UL 94 V-0 1.5mm 拉伸强度" />
        </div>
        <div>
          <label className="xs-field__label" htmlFor="xs-kb-search-k">
            Top-K
          </label>
          <Select id="xs-kb-search-k" value={String(topK)} onChange={(e) => setTopK(Number(e.target.value))} style={{ width: 90 }}>
            {[3, 5, 8, 10, 20].map((n) => (
              <option key={n} value={n}>
                {n}
              </option>
            ))}
          </Select>
        </div>
        <Button variant="primary" type="submit" icon="search" loading={busy} disabled={busy || !q.trim()}>
          检索
        </Button>
      </form>
      {error ? (
        <div style={{ marginTop: 12 }}>
          <ErrorState error={error} title="检索失败" compact onRetry={run} />
        </div>
      ) : null}
      {res ? (
        <div style={{ marginTop: 12 }} aria-live="polite">
          <div className="xs-row" style={{ marginBottom: 8 }}>
            <Badge tone={res.degraded ? 'warning' : 'success'}>引擎 {res.engine || '—'}</Badge>
            {res.degraded ? <Badge tone="warning">降级</Badge> : <Badge tone="success">正常</Badge>}
            <span className="xs-small xs-muted">
              命中 {res.results ? res.results.length : 0} 条 · 耗时 {res.took_ms !== undefined ? `${res.took_ms} ms` : '—'} · 可检索资产 {res.allowed_asset_count ?? '—'}
            </span>
          </div>
          {res.degraded || res.reason ? (
            <div style={{ marginBottom: 8 }}>
              <Notice tone={res.degraded ? 'warning' : 'info'} title={res.degraded ? '降级说明' : '检索说明'}>
                {res.reason || res.notice || '—'}
              </Notice>
            </div>
          ) : null}
          {res.notice ? <div className="xs-small xs-muted" style={{ marginBottom: 8 }}>{res.notice}</div> : null}
          {res.results && res.results.length ? (
            res.results.map((r, i) => (
              <div className="xs-search-result" key={`${r.asset_id}-${i}`}>
                <div className="xs-search-result__head">
                  <div>
                    <div className="xs-strong">
                      {r.asset_id && ctx.can('knowledge.read') ? (
                        <button
                          type="button"
                          className="xs-btn xs-btn--link"
                          onClick={() => {
                            const ev = new CustomEvent('xs-open-asset', { detail: r.asset_id })
                            window.dispatchEvent(ev)
                          }}
                        >
                          {r.title || r.asset_key || '资产'}
                        </button>
                      ) : (
                        r.title || '资产'
                      )}
                    </div>
                    <div className="xs-small xs-muted">
                      {r.asset_type_label || ASSET_TYPE_LABELS[r.asset_type] || r.asset_type} · 版本 v{r.version_no ?? '—'} · {CLASSIFICATIONS[r.classification] || r.classification || ''}
                      {r.locator ? ` · 定位 ${r.locator}` : ''}
                      {r.source ? ` · 来源 ${r.source}` : ''}
                    </div>
                  </div>
                  <span className="xs-search-result__score">score {typeof r.score === 'number' ? r.score.toFixed(3) : r.score}</span>
                </div>
                <div className="xs-evidence__quote" style={{ marginTop: 8 }}>
                  {String(r.quote || r.text || '').slice(0, 600)}
                  {String(r.quote || r.text || '').length > 600 ? '…' : ''}
                </div>
              </div>
            ))
          ) : (
            <EmptyState icon="search" title="未检索到匹配片段" description="可能是未发布、过期、无权限或没有匹配内容；请调整查询词或确认知识库状态。系统不会伪造引用。" compact />
          )}
        </div>
      ) : null}
    </Card>
  )
}

// ---------------- 召回评测 ----------------

function EvalTab({ ctx, overview }) {
  const res = useResource(() => api.knowledgeEval(), [ctx.pageNonce])
  const [running, setRunning] = useState(false)
  const [error, setError] = useState(null)
  const data = res.data || {}
  const latest = data.latest || null
  const runs = data.runs || []
  const cases = data.cases || []
  const thresholds = data.thresholds || {}
  const canRun = ctx.can('knowledge.write')
  const wk = (overview && overview.weknora) || {}
  const wkKnown = !!(overview && (overview.weknora || overview.connection))
  const run = async () => {
    if (running) return
    setRunning(true)
    setError(null)
    try {
      await api.knowledgeEvalRun()
      ctx.toast('success', '召回评测已运行，结果已保存')
      res.reload()
    } catch (e) {
      setError(e)
      ctx.toast('error', `评测失败：${errorText(e)}`, { error: e })
    } finally {
      setRunning(false)
    }
  }
  const pct = (v) => (v === null || v === undefined ? '—' : `${(Number(v) * 100).toFixed(1)}%`)
  const metricCards = latest
    ? [
        { key: 'recall_at_5', label: 'Recall@5', value: pct(latest.recall_at_5), threshold: `≥ ${pct(thresholds.recall_at_5)}`, pass: latest.passed && latest.passed.recall_at_5 },
        { key: 'citation_accuracy', label: '引用定位准确率', value: pct(latest.citation_accuracy), threshold: `≥ ${pct(thresholds.citation_accuracy)}`, pass: latest.passed && latest.passed.citation_accuracy },
        { key: 'p95_latency_ms', label: 'P95 延迟', value: latest.p95_latency_ms !== undefined && latest.p95_latency_ms !== null ? `${Math.round(latest.p95_latency_ms)} ms` : '—', threshold: `≤ ${thresholds.p95_latency_ms !== undefined ? Math.round(thresholds.p95_latency_ms) : '—'} ms`, pass: latest.passed && latest.passed.p95_latency_ms },
        { key: 'cases', label: '评测用例数', value: String(latest.total_cases ?? data.total_cases ?? 0), threshold: '演示建议 ≥ 30 条', pass: (latest.total_cases ?? 0) >= 30, neutral: true },
      ]
    : []
  return (
    <div className="xs-stack">
      <Card
        title="召回评测"
        subtitle="在已发布且当前账号可见的知识上运行；指标用于质量门禁记录，不阻塞结构化匹配。"
        actions={
          <Button variant="primary" icon="play" loading={running} disabled={running || !canRun} onClick={run} title={!canRun ? '需要知识库写权限' : ''}>
            {running ? '运行中…' : '运行评测'}
          </Button>
        }
      >
        {!canRun ? (
          <div style={{ marginBottom: 10 }}>
            <Notice tone="neutral">当前角色无运行评测权限（需要 knowledge.write）；可查看历史结果与用例。</Notice>
          </div>
        ) : null}
        {wkKnown && (wk.degraded || !wk.configured) ? (
          <div style={{ marginBottom: 10 }}>
            <Notice tone="warning" title="当前为本地证据 / WeKnora 降级">
              {wk.message || 'WeKnora 未配置或不可用：评测在本地已发布索引上运行，结果代表本地基线，不代表外部检索质量。'}
            </Notice>
          </div>
        ) : null}
        {error && !error._local ? <ErrorState error={error} title="评测运行失败" compact onRetry={run} /> : null}
        {res.loading && !res.data ? (
          <LoadingBlock label="正在加载评测结果" rows={3} />
        ) : res.error && !res.data ? (
          <ErrorState error={res.error} title="评测数据加载失败" onRetry={res.reload} />
        ) : !latest ? (
          <EmptyState
            icon="chart"
            title="尚未运行召回评测"
            description={`评测集共有 ${cases.length} 条问题。运行后会计算 Recall@5、引用定位准确率、P95 延迟与无答案拒答率，并保存历史。`}
            action={canRun ? <Button variant="primary" icon="play" loading={running} onClick={run}>运行评测</Button> : null}
            compact
          />
        ) : (
          <div className="xs-stack xs-stack--sm">
            <div className="xs-row">
              <Badge tone={latest.overall_passed ? 'success' : 'danger'} icon={latest.overall_passed ? 'check' : 'alert'}>
                {latest.overall_passed ? '本次评测达标' : '本次评测未全部达标'}
              </Badge>
              <span className="xs-small xs-muted">最近运行 {fmtDateTime(latest.created_at)} · 用例 {latest.total_cases} 条{latest.case_count_warning ? '（少于 30 条，建议补充）' : ''}</span>
            </div>
            {data.case_count_warning ? <Notice tone="warning">{data.case_count_warning}</Notice> : null}
            <div className="xs-stat-row" style={{ marginBottom: 0 }}>
              {metricCards.map((m) => (
                <div className="xs-stat" key={m.key}>
                  <div className="xs-stat__label">{m.label}</div>
                  <div className="xs-stat__value" style={{ fontSize: 22, lineHeight: '30px' }}>{m.value}</div>
                  <div className="xs-row xs-row--tight" style={{ marginTop: 4 }}>
                    <Badge tone={m.neutral ? (m.pass ? 'success' : 'warning') : m.pass ? 'success' : 'danger'}>{m.neutral ? (m.pass ? '充足' : '偏少') : m.pass ? '达标' : '未达标'}</Badge>
                    <span className="xs-small xs-muted">阈值 {m.threshold}</span>
                  </div>
                </div>
              ))}
            </div>
            {latest.no_answer_rate !== undefined && latest.no_answer_rate !== null ? (
              <div className="xs-small xs-muted">无答案拒答率：{pct(latest.no_answer_rate)}（无答案问题应如实拒答，不编造引用）。</div>
            ) : null}
            {(latest.blocking_issues || []).length ? (
              <Notice tone="warning" title="阻塞问题">
                <ul className="xs-small">
                  {latest.blocking_issues.map((b, i) => (
                    <li key={i}>· {typeof b === 'string' ? b : b.message || b.reason || JSON.stringify(b)}</li>
                  ))}
                </ul>
              </Notice>
            ) : null}
            {(latest.missed_case_ids || []).length || (latest.citation_missed_case_ids || []).length ? (
              <div className="xs-small xs-muted">
                未命中用例：{(latest.missed_case_ids || []).join('、') || '无'}；定位不一致用例：{(latest.citation_missed_case_ids || []).join('、') || '无'}。
              </div>
            ) : null}
          </div>
        )}
      </Card>

      {runs.length > 1 ? (
        <Card title="评测历史" subtitle="最近 20 次运行；旧结果保留，不覆盖。">
          <TableWrap label="评测历史">
<thead>
                <tr>
                  <Th>运行时间</Th>
                  <Th>用例数</Th>
                  <Th>Recall@5</Th>
                  <Th>引用定位准确率</Th>
                  <Th>P95 延迟</Th>
                  <Th>结论</Th>
                </tr>
              </thead>
              <tbody>
                {runs.map((r) => (
                  <tr key={r.id}>
                    <td>{fmtDateTime(r.created_at)}<span className="xs-small xs-muted"> · {fmtRelative(r.created_at)}</span></td>
                    <td className="xs-table__num">{r.total_cases}</td>
                    <td className="xs-table__num">{pct(r.recall_at_5)}</td>
                    <td className="xs-table__num">{pct(r.citation_accuracy)}</td>
                    <td className="xs-table__num">{r.p95_latency_ms !== undefined ? `${Math.round(r.p95_latency_ms)} ms` : '—'}</td>
                    <td>
                      <Badge tone={r.overall_passed ? 'success' : 'danger'}>{r.overall_passed ? '达标' : '未达标'}</Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
</TableWrap>
        </Card>
      ) : null}

      <Card title={`评测集用例（${cases.length}）`} subtitle="演示评测集覆盖 TDS 数值/条件、工艺窗口、阻燃/合规、专利/文献、无答案拒答；上线建议 ≥ 30 条经评审标注的问答对。">
        {cases.length ? (
          <div className="xs-col xs-col--tight">
            {cases.map((c) => (
              <div className="xs-annotation" key={c.id}>
                <div className="xs-annotation__meta">
                  {(c.tags || []).map((t) => (
                    <span className="xs-tag" key={t}>
                      {t}
                    </span>
                  ))}
                  {c.is_demo ? <Badge tone="warning">演示用例</Badge> : null}
                  <span>期望资产 {c.expected_asset_key || '—'}{c.expected_locator ? ` · 定位 ${c.expected_locator}` : ''}</span>
                </div>
                <div className="xs-small" style={{ overflowWrap: 'anywhere' }}>{c.question}</div>
              </div>
            ))}
          </div>
        ) : (
          <EmptyState icon="help" title="暂无评测用例" description="评测集尚未初始化或当前账号不可见；请联系知识运营管理员。" compact />
        )}
      </Card>
    </div>
  )
}

// ---------------- 主页面 ----------------

export function KnowledgePage({ ctx }) {
  const defaults = useMemo(
    () => ({ tab: 'documents', q: '', type: '', status: '', classification: '', bucket: 'all', review: 'pending', page: 1, page_size: 20, upload: '', sync: '' }),
    [],
  )
  const [query, setQuery] = useQueryParams(defaults, ctx.route, '/knowledge')
  const [qText, setQText] = useState(query.q || '')
  const [uploadOpen, setUploadOpen] = useState(false)
  const [detailId, setDetailId] = useState('')
  const [action, setAction] = useState(null) // {action, asset}
  const [syncNotice, setSyncNotice] = useState(false)
  const [reviewError, setReviewError] = useState(null)
  const [quickBusy, setQuickBusy] = useState('')
  const pageTab = ['documents', 'review', 'eval'].includes(query.tab) ? query.tab : 'documents'
  const canUpload = ctx.can('knowledge.write')
  const canReview = ctx.can('knowledge.review')
  const canPublish = ctx.can('knowledge.publish')
  const canRetire = ctx.can('knowledge.retire')
  const overviewRes = useResource(() => api.knowledgeOverview(), [ctx.pageNonce])

  useEffect(() => {
    setQText(query.q || '')
  }, [query.q])

  // 快速入口：?upload=1 / ?sync=1
  const wantUpload = ctx.route.query.upload === '1'
  const wantSync = ctx.route.query.sync === '1'
  useEffect(() => {
    if (wantUpload) {
      if (ctx.can('knowledge.write')) setUploadOpen(true)
      else ctx.toast('warning', '当前角色无上传知识文档权限（需要 knowledge.write）')
      setQuery({ upload: '' }, { resetPage: false })
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [wantUpload])
  useEffect(() => {
    if (wantSync) {
      setSyncNotice(true)
      setQuery({ sync: '', tab: 'documents' }, { resetPage: false })
      window.setTimeout(() => {
        const el = document.getElementById('xs-sync-area')
        if (el && el.scrollIntoView) el.scrollIntoView({ block: 'center' })
      }, 80)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [wantSync])

  // 检索结果里点击“资产标题”打开抽屉
  useEffect(() => {
    const onOpen = (e) => {
      if (e && e.detail) setDetailId(String(e.detail))
    }
    window.addEventListener('xs-open-asset', onOpen)
    return () => window.removeEventListener('xs-open-asset', onOpen)
  }, [])

  const listParams = useMemo(() => {
    const base = {
      q: query.q || undefined,
      asset_type: query.type || undefined,
      classification: query.classification || undefined,
      page: query.page,
      page_size: query.page_size,
    }
    if (pageTab === 'review') {
      if (query.review === 'rejected') return { ...base, status: 'rejected' }
      if (query.review === 'approved') return { ...base, tab: 'approved' }
      return { ...base, tab: 'pending' }
    }
    return { ...base, tab: query.bucket && query.bucket !== 'all' ? query.bucket : 'all', status: query.status || undefined }
  }, [pageTab, query.q, query.type, query.classification, query.status, query.bucket, query.review, query.page, query.page_size])

  const listRes = useResource(() => (pageTab === 'eval' ? Promise.resolve({ items: [], total: 0 }) : api.knowledgeAssets(listParams)), [pageTab, JSON.stringify(listParams), ctx.pageNonce])
  const items = listOf(listRes.data)
  const total = totalOf(listRes.data, items)
  const listLoading = listRes.loading && !listRes.data
  const reviewSub = query.review || 'pending'

  useEffect(() => {
    setReviewError(null)
  }, [pageTab, reviewSub])

  const overview = overviewRes.data || {}
  const counts = overview.counts || {}
  const evalSummary = overview.eval_summary || {}
  const wk = overview.weknora || overview.connection || {}
  const wkKnown = !!(overview.weknora || overview.connection)
  const syncCounts = overview.sync_counts || {}
  const pendingCount = (counts.pending_review || 0) + (counts.extracted || 0)

  const switchTab = (tab) => {
    setQuery({ tab, page: 1, q: '', type: '', status: '', classification: '', bucket: 'all', review: 'pending' })
    setQText('')
  }
  const applySearch = () => setQuery({ q: qText.trim(), page: 1 })
  const resetFilters = () => {
    setQText('')
    setQuery({ q: '', type: '', status: '', classification: '', bucket: 'all', review: 'pending', page: 1 })
  }
  const hasFilters = !!(query.q || query.type || query.classification || (pageTab === 'documents' && query.status) || (pageTab === 'documents' && query.bucket && query.bucket !== 'all') || (pageTab === 'review' && query.review !== 'pending'))

  const onChanged = () => {
    listRes.reload()
    overviewRes.reload()
  }
  const onAction = (act, asset) => setAction({ action: act, asset })

  // 审核队列快速操作
  const quickAction = async (act, asset, comment) => {
    if (quickBusy) return
    setReviewError(null)
    if ((act === 'reject' || act === 'retire' || act === 'rollback') && !comment.trim()) {
      setReviewError({ _local: true, message: '请填写原因/意见' })
      return
    }
    setQuickBusy(`${act}-${asset.id}`)
    try {
      const meta = ACTION_META[act]
      const body = meta.noInput ? {} : { [meta.bodyKey]: comment.trim() }
      await api.knowledgeAction(asset.id, act, body)
      ctx.toast('success', `操作成功：${meta.title}`)
      onChanged()
    } catch (e) {
      setReviewError(e)
      ctx.toast('error', `操作失败：${errorText(e)}`, { error: e })
    } finally {
      setQuickBusy('')
    }
  }

  const tableRows = (mode) => (
    <Fragment>
      {items.length ? (
        <TableWrap label={mode === 'review' ? '知识审核队列' : '知识文档列表'}>
<thead>
              <tr>
                <Th>标题 / 资产编号</Th>
                <Th>类型 / 版本</Th>
                <Th>状态</Th>
                <Th>密级</Th>
                <Th>同步</Th>
                <Th>有效期</Th>
                <Th>上传人</Th>
                <Th>更新时间</Th>
                {mode === 'review' ? <Th>审核操作</Th> : null}
              </tr>
            </thead>
            <tbody>
              {items.map((a) => {
                const syncTone = SYNC_TONE[a.sync_status] || 'neutral'
                const expired = a.status === 'published' && a.valid_to && a.to && new Date(a.valid_to) < new Date()
                return (
                  <tr
                    key={a.id}
                    className="xs-table__row--clickable"
                    tabIndex={0}
                    onClick={() => setDetailId(a.id)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault()
                        setDetailId(a.id)
                      }
                    }}
                    aria-label={`查看文档 ${a.title || a.asset_key || ''}`}
                  >
                    <td style={{ minWidth: 220 }}>
                      <div className="xs-table__cell--strong">{a.title || '（无标题）'}</div>
                      <div className="xs-small xs-muted">
                        <span className="xs-mono">{a.asset_key || '—'}</span>
                        {a.product_name ? ` · ${a.product_name}` : ''}
                        {a.is_high_risk ? <Badge tone="warning">高风险</Badge> : null}
                      </div>
                    </td>
                    <td>
                      <div>{a.asset_type_label || ASSET_TYPE_LABELS[a.asset_type] || a.asset_type}</div>
                      <div className="xs-small xs-muted xs-mono">v{a.version_no ?? '—'}</div>
                    </td>
                    <td>
                      <StatusBadge map={KA_STATUS} status={a.status} fallback={a.status_label} />
                      {expired ? <div className="xs-small" style={{ color: 'var(--xs-color-warning)' }}>已过期</div> : null}
                      {a.parse_error ? <div className="xs-small" style={{ color: 'var(--xs-color-danger)' }}>解析失败</div> : null}
                    </td>
                    <td>
                      <Badge tone={CLASS_TONE[a.classification] || 'neutral'}>{a.classification_label || CLASSIFICATIONS[a.classification] || a.classification || '—'}</Badge>
                    </td>
                    <td>
                      <Badge tone={syncTone}>{a.sync_status_label || SYNC_LABELS[a.sync_status] || a.sync_status || '仅本地'}</Badge>
                    </td>
                    <td>
                      <div className="xs-small">{a.valid_from || '—'} ~ {a.valid_to || '长期'}</div>
                    </td>
                    <td>{a.uploaded_by_name || '—'}</td>
                    <td>
                      <div>{fmtRelative(a.updated_at || a.created_at)}</div>
                      <div className="xs-small xs-muted">{fmtDateTime(a.updated_at || a.created_at)}</div>
                    </td>
                    {mode === 'review' ? (
                      <td onClick={(e) => e.stopPropagation()}>
                        <div className="xs-inline-actions">
                          {canReview && ['pending_review', 'extracted'].includes(a.status) ? (
                            <Fragment>
                              <Button size="sm" variant="primary" icon="check" loading={quickBusy === `approve-${a.id}`} onClick={() => quickAction('approve', a, '')}>
                                通过
                              </Button>
                              <Button size="sm" variant="danger-ghost" icon="xCircle" loading={quickBusy === `reject-${a.id}`} onClick={() => onAction('reject', a)}>
                                驳回
                              </Button>
                            </Fragment>
                          ) : null}
                          {canPublish && a.status === 'approved' ? (
                            <Button size="sm" variant="primary" icon="upload" loading={quickBusy === `publish-${a.id}`} onClick={() => quickAction('publish', a, '')}>
                              发布
                            </Button>
                          ) : null}
                          {canRetire && a.status === 'published' ? (
                            <Button size="sm" variant="danger-ghost" icon="archive" loading={quickBusy === `retire-${a.id}`} onClick={() => onAction('retire', a)}>
                              退役
                            </Button>
                          ) : null}
                          {!((canReview && ['pending_review', 'extracted'].includes(a.status)) || (canPublish && a.status === 'approved') || (canRetire && a.status === 'published')) ? (
                            <span className="xs-small xs-muted">打开详情查看可用操作</span>
                          ) : null}
                        </div>
                      </td>
                    ) : null}
                  </tr>
                )
              })}
            </tbody>
</TableWrap>
      ) : (
        <EmptyState
          icon={mode === 'review' ? 'shield' : 'book'}
          title={mode === 'review' ? (reviewSub === 'rejected' ? '没有已驳回的文档' : reviewSub === 'approved' ? '没有待发布的文档' : '审核队列为空') : '没有符合条件的文档'}
          description={
            hasFilters
              ? '当前筛选条件没有匹配文档。可调整关键词/类型/密级，或清除筛选查看全部。'
              : mode === 'review'
                ? '新的上传或新版本会进入审核队列；审核通过后仍需发布才参与正式检索。'
                : '上传第一份知识文档后，会解析为可检索片段；审核发布后用于方案证据。'
          }
          action={
            hasFilters ? (
              <Button variant="primary" icon="refresh" onClick={resetFilters}>
                清除筛选
              </Button>
            ) : canUpload ? (
              <Button variant="primary" icon="upload" onClick={() => setUploadOpen(true)}>
                上传知识文档
              </Button>
            ) : null
          }
        />
      )}
    </Fragment>
  )

  return (
    <Fragment>
      <PageHeader
        eyebrow="知识库管理"
        title="知识库"
        description="管理 TDS、标准、专利、文献等知识资产：审核发布、版本与同步、召回评测与只读检索调试。WeKnora 未配置时显式降级为本地证据。"
        actions={
          <Fragment>
            <Button icon="refresh" onClick={() => { overviewRes.reload(); listRes.reload() }}>
              刷新
            </Button>
            {canUpload ? (
              <Button variant="primary" icon="upload" onClick={() => setUploadOpen(true)}>
                上传文档
              </Button>
            ) : (
              <Badge tone="neutral" icon="lock">
                当前角色只读
              </Badge>
            )}
          </Fragment>
        }
      />

      <div className="xs-stat-row">
        <div className="xs-stat">
          <div className="xs-stat__label">
            <Icon name="checkCircle" size={13} /> 已发布
          </div>
          <div className="xs-stat__value">{overviewRes.loading && !overviewRes.data ? <Skeleton width={40} height={28} /> : counts.published ?? '—'}</div>
          <div className="xs-stat__meta">已通过审核并发布，参与正式检索</div>
        </div>
        <div className="xs-stat">
          <div className="xs-stat__label">
            <Icon name="clock" size={13} /> 待审核 / 待校对
          </div>
          <div className="xs-stat__value">{overviewRes.loading && !overviewRes.data ? <Skeleton width={40} height={28} /> : pendingCount}</div>
          <div className="xs-stat__meta">含待审核、已抽取待校对、解析中</div>
        </div>
        <div className="xs-stat">
          <div className="xs-stat__label">
            <Icon name="alert" size={13} /> 解析失败 / 过期
          </div>
          <div className="xs-stat__value">
            {overviewRes.loading && !overviewRes.data ? <Skeleton width={40} height={28} /> : `${counts.failed || 0} / ${counts.expired || 0}`}
          </div>
          <div className="xs-stat__meta">失败可重试解析；60 天内到期 {overview.expiring_60d ?? 0} 份</div>
        </div>
        <div className="xs-stat">
          <div className="xs-stat__label">
            <Icon name="chart" size={13} /> 召回评测（Recall@5）
          </div>
          <div className="xs-stat__value" style={{ fontSize: 22, lineHeight: '32px' }}>
            {overviewRes.loading && !overviewRes.data ? <Skeleton width={64} height={28} /> : evalSummary.latest_recall_at_5 !== null && evalSummary.latest_recall_at_5 !== undefined ? `${(Number(evalSummary.latest_recall_at_5) * 100).toFixed(1)}%` : '未运行'}
          </div>
          <div className="xs-stat__meta">
            {evalSummary.overall_passed === true ? <Badge tone="success">达标</Badge> : evalSummary.overall_passed === false ? <Badge tone="danger">未达标</Badge> : null} {evalSummary.total_cases ? `用例 ${evalSummary.total_cases} 条` : '前往“召回评测”运行'}
          </div>
        </div>
      </div>

      {overviewRes.error && !overviewRes.data ? (
        <div style={{ marginBottom: 12 }}>
          <ErrorState error={overviewRes.error} title="知识库概览加载失败" compact onRetry={overviewRes.reload} />
        </div>
      ) : null}

      <div id="xs-sync-area">
        <Notice
          tone={!wkKnown ? 'neutral' : wk.degraded ? 'warning' : 'success'}
          title={
            <span className="xs-row xs-row--tight">
              WeKnora 连接状态：
              {wkKnown ? (
                <Badge tone={wk.degraded ? 'warning' : 'success'}>{wk.status === 'mock' ? 'Mock 模式' : wk.degraded ? (wk.configured ? '降级 / 连接异常' : '未配置') : '正常'}</Badge>
              ) : (
                <Badge tone="neutral">正在读取状态…</Badge>
              )}
              {wk.mock ? <span className="xs-tag">离线契约适配器（未访问真实实例）</span> : null}
            </span>
          }
          action={
            <div className="xs-row">
              <Button size="sm" icon="refresh" onClick={overviewRes.reload}>
                刷新状态
              </Button>
              {ctx.isAdmin ? (
                <a className="xs-btn xs-btn--ghost xs-btn--compact" href="#/settings?tab=knowledge">
                  配置连接 <Icon name="arrowRight" size={13} />
                </a>
              ) : null}
            </div>
          }
        >
          <div>{!wkKnown ? '正在读取知识库连接状态；读取完成前不判断是否降级。' : wk.message || (wk.degraded ? '当前使用本地已发布证据，显式降级。' : 'WeKnora 已配置；详细连通性由管理员连接测试确认。')}</div>
          <div className="xs-small xs-muted" style={{ marginTop: 4 }}>
            同步计数：已同步 {syncCounts.synced ?? 0} · 待同步 {syncCounts.pending ?? 0} · 同步失败 {syncCounts.failed ?? 0} · 仅本地 {syncCounts.local_only ?? 0}。
            {syncNotice ? ' 单文档同步：打开文档详情 → “重试同步”；失败不会记为已索引，也不会中断结构化匹配。' : ''}
          </div>
        </Notice>
      </div>

      <div style={{ marginTop: 16 }}>
        <Tabs
          tabs={[
            { id: 'documents', label: '文档库', icon: 'book', count: overview.total ?? undefined },
            { id: 'review', label: '审核队列', icon: 'shield', count: pendingCount || undefined },
            { id: 'eval', label: '召回评测', icon: 'chart' },
          ]}
          active={pageTab}
          onChange={switchTab}
          label="知识库标签"
        />
      </div>

      {pageTab === 'eval' ? <EvalTab ctx={ctx} overview={overview} /> : null}

      {pageTab !== 'eval' ? (
        <Fragment>
          {pageTab === 'review' ? (
            <div className="xs-filter-pills" role="group" aria-label="审核队列分组" style={{ marginBottom: 12 }}>
              <Pill selected={reviewSub === 'pending'} onClick={() => setQuery({ review: 'pending', page: 1 })}>
                待审核 / 待校对
              </Pill>
              <Pill selected={reviewSub === 'approved'} onClick={() => setQuery({ review: 'approved', page: 1 })}>
                已审核待发布
              </Pill>
              <Pill selected={reviewSub === 'rejected'} onClick={() => setQuery({ review: 'rejected', page: 1 })}>
                已驳回
              </Pill>
              <span className="xs-small xs-muted">审核/发布需对应角色；高风险（受控/机密、配方/专利/法规）要求审核人 ≠ 上传人。</span>
            </div>
          ) : (
            <div className="xs-filter-pills" role="group" aria-label="文档库快捷筛选" style={{ marginBottom: 12 }}>
              {[
                ['all', '全部'],
                ['published', '已发布'],
                ['pending', '待审核'],
                ['approved', '待发布'],
                ['expiring', '即将到期'],
                ['failed', '解析失败'],
                ['expired', '已过期'],
                ['retired', '已退役'],
              ].map(([v, l]) => (
                <Pill key={v} selected={(query.bucket || 'all') === v} onClick={() => setQuery({ bucket: v, page: 1 })}>
                  {l}
                  {listRes.data && listRes.data.counts && listRes.data.counts[v] !== undefined ? <span className="xs-pill__count">{listRes.data.counts[v]}</span> : null}
                </Pill>
              ))}
            </div>
          )}

          <div className="xs-filterbar" role="search" aria-label="筛选知识文档">
            <div className="xs-filterbar__item xs-filterbar__item--grow">
              <label htmlFor="xs-k-q">关键词</label>
              <Input
                id="xs-k-q"
                type="search"
                placeholder="标题 / 资产编号 / 标签 / 正文"
                value={qText}
                onChange={(e) => setQText(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') {
                    e.preventDefault()
                    applySearch()
                  }
                }}
              />
            </div>
            <div className="xs-filterbar__item">
              <label htmlFor="xs-k-type">资料类型</label>
              <Select id="xs-k-type" value={query.type || ''} onChange={(e) => setQuery({ type: e.target.value, page: 1 })}>
                <option value="">全部类型</option>
                {Object.keys(ASSET_TYPES_MAP).map((k) => (
                  <option key={k} value={k}>
                    {ASSET_TYPES_MAP[k]}
                  </option>
                ))}
              </Select>
            </div>
            <div className="xs-filterbar__item">
              <label htmlFor="xs-k-class">密级</label>
              <Select id="xs-k-class" value={query.classification || ''} onChange={(e) => setQuery({ classification: e.target.value, page: 1 })}>
                <option value="">全部密级</option>
                {Object.keys(CLASSIFICATIONS).map((k) => (
                  <option key={k} value={k}>
                    {CLASSIFICATIONS[k]}
                  </option>
                ))}
              </Select>
            </div>
            {pageTab === 'documents' ? (
              <div className="xs-filterbar__item">
                <label htmlFor="xs-k-status">状态</label>
                <Select id="xs-k-status" value={query.status || ''} onChange={(e) => setQuery({ status: e.target.value, page: 1 })}>
                  <option value="">全部状态</option>
                  {Object.keys(KA_STATUS).map((k) => (
                    <option key={k} value={k}>
                      {KA_STATUS[k].label}
                    </option>
                  ))}
                </Select>
              </div>
            ) : null}
            <div className="xs-filterbar__actions">
              <Button variant="primary" icon="search" onClick={applySearch}>
                查询
              </Button>
              <Button icon="refresh" onClick={resetFilters} disabled={!hasFilters}>
                清除筛选
              </Button>
            </div>
          </div>

          {reviewError && reviewError._local ? (
            <div style={{ marginBottom: 10 }}>
              <Notice tone="warning">{reviewError.message}</Notice>
            </div>
          ) : null}
          {reviewError && !reviewError._local ? (
            <div style={{ marginBottom: 10 }}>
              <ErrorState error={reviewError} title="审核操作失败" compact onRetry={() => setReviewError(null)} />
            </div>
          ) : null}

          {listRes.error && !listRes.data ? (
            <ErrorState error={listRes.error} title="知识文档列表加载失败" onRetry={listRes.reload} />
          ) : listLoading ? (
            <Card>
              <LoadingBlock label="正在加载知识文档" rows={5} />
            </Card>
          ) : (
            <div>
              <div className="xs-row xs-row--between" style={{ marginBottom: 8 }}>
                <span className="xs-filter-count">
                  共 {total} 份文档{pageTab === 'review' ? ` · ${reviewSub === 'pending' ? '待审核/待校对' : reviewSub === 'approved' ? '已审核待发布' : '已驳回'}` : ''} · 第 {query.page} / {Math.max(1, Math.ceil(total / Number(query.page_size || 20)))} 页
                </span>
                {listRes.loading ? (
                  <span className="xs-row xs-row--tight xs-small xs-muted" role="status">
                    <Skeleton width={56} height={10} /> 更新中…
                  </span>
                ) : null}
              </div>
              {tableRows(pageTab)}
              {items.length ? (
                <Pagination
                  page={Number(query.page) || 1}
                  pageSize={Number(query.page_size) || 20}
                  total={total}
                  onChange={(p) => setQuery({ page: p }, { resetPage: false })}
                  onPageSize={(s) => setQuery({ page_size: s, page: 1 })}
                  label="知识文档分页"
                />
              ) : null}
            </div>
          )}

          {pageTab === 'documents' ? (
            <div style={{ marginTop: 24 }}>
              <SearchDebug ctx={ctx} overview={overview} />
            </div>
          ) : null}
        </Fragment>
      ) : null}

      <UploadModal
        open={uploadOpen}
        ctx={ctx}
        onClose={() => setUploadOpen(false)}
        onDone={(res, openDetail) => {
          overviewRes.reload()
          listRes.reload()
          if (openDetail && res && res.id) setDetailId(res.id)
        }}
      />
      <AssetDetailDrawer
        assetId={detailId}
        open={!!detailId}
        ctx={ctx}
        onClose={() => setDetailId('')}
        onChanged={onChanged}
        onAction={(act, asset) => {
          if (act === 'retry-sync' || act === 'reparse') setAction({ action: act, asset })
          else if (act === 'rollback') setAction({ action: 'rollback', asset, detail: true })
          else setAction({ action: act, asset })
        }}
      />
      <ActionModal
        action={action ? action.action : ''}
        asset={action ? action.asset : null}
        ctx={ctx}
        onClose={() => setAction(null)}
        onDone={(act, res) => {
          setAction(null)
          overviewRes.reload()
          listRes.reload()
          if (action && action.detail && action.asset) {
            // 抽屉内动作：强制刷新详情
            setDetailId('')
            window.setTimeout(() => setDetailId(action.asset.id), 30)
          }
          if (act === 'reparse' || act === 'retry-sync') {
            if (action && action.asset) {
              setDetailId('')
              window.setTimeout(() => setDetailId(action.asset.id), 30)
            }
          }
        }}
      />
    </Fragment>
  )
}

export default KnowledgePage
