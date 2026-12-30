// 基础资料：产品库/物性表/配方库/工艺说明/专利与标准；详情抽屉与审核发布动作；导入向导入口；最近导入任务。
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { h, Fragment } from '../jsx.js'
import { api, apiUrl, errorMeta, errorText } from '../api.js'
import { Icon } from '../icons.jsx'
import { ImportWizard } from '../ImportWizard.jsx'
import { PropertyDatasheet } from './PropertyDatasheet.jsx'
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
  IMPORT_KINDS,
  IMPORT_STATUS,
  KA_STATUS,
  MD_STATUS,
  ROLE_LABELS,
  fmtBytes,
  fmtCost,
  fmtDateTime,
  fmtRelative,
  labelOf,
  listOf,
  totalOf,
  useQueryParams,
  useResource,
  valueLabel,
} from '../util.js'

const TABS = [
  { id: 'products', label: '产品库', icon: 'database', resource: 'products', importKind: 'product' },
  { id: 'property', label: '物性表', icon: 'chart', resource: 'property-values', importKind: 'property' },
  { id: 'formula', label: '配方库', icon: 'layers', resource: 'formulas', importKind: 'formula' },
  { id: 'process', label: '工艺说明', icon: 'clock', resource: 'process-windows', importKind: 'process' },
  { id: 'patents', label: '专利与标准', icon: 'book', importKind: 'patent' },
]
const TAB_BY_ID = Object.fromEntries(TABS.map((t) => [t.id, t]))
const MD_STATUS_OPTIONS = ['draft', 'pending_review', 'approved', 'published', 'expired', 'superseded', 'archived', 'rejected']
const KA_STATUS_OPTIONS = ['published', 'pending_review', 'approved', 'rejected', 'extracted', 'superseded', 'expired', 'retired', 'archived']
const ROLE_MAP = {
  base_polymer: '基体聚合物',
  compatibilizer: '相容剂',
  flame_retardant: '阻燃剂',
  filler: '填料',
  impact_modifier: '增韧剂',
  stabilizer: '稳定剂',
  lubricant: '润滑剂',
  pigment: '着色剂',
  other: '其他',
}
const ACTION_META = {
  'submit-review': { label: '提交审核', title: '提交审核', bodyKey: '', required: false, tone: 'primary', noInput: true, hint: '提交后进入待审核状态，需审核角色通过并由发布角色发布后生效。' },
  approve: { label: '审核通过', title: '审核通过', bodyKey: 'comment', required: false, tone: 'primary', placeholder: '可填写审核意见（可选）…', hint: '审核通过后进入“已审核待发布”；创建人不能审核自己创建的记录（服务端强制）。' },
  publish: { label: '发布', title: '发布', bodyKey: 'comment', required: false, tone: 'primary', placeholder: '可填写发布说明（可选）…', hint: '发布后记录对外生效；已发布内容不可原地修改，修订请创建新版本/草稿。' },
  retire: { label: '退役', title: '退役', bodyKey: 'reason', required: true, tone: 'danger', placeholder: '请填写退役原因（必填，将写入审计）…', hint: '退役后不再参与正式匹配；历史方案/报告引用仍保留，旧有效版本不被覆盖。' },
}
const JOB_POLL = ['queued', 'running', 'paused']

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
    if (!value) window.localStorage.removeItem(key)
    else window.localStorage.setItem(key, JSON.stringify(value))
  } catch (e) {
    /* ignore */
  }
}
function normalizeTab(t) {
  const s = String(t || '').toLowerCase()
  if (['products', 'product', '产品库'].includes(s)) return 'products'
  if (['property', 'properties', 'property-values', '物性表'].includes(s)) return 'property'
  if (['formula', 'formulas', '配方库'].includes(s)) return 'formula'
  if (['process', 'process-windows', '工艺说明'].includes(s)) return 'process'
  if (['patents', 'patent', 'standard', 'standards', '专利与标准'].includes(s)) return 'patents'
  return 'products'
}
function conditionText(cond) {
  if (!cond || typeof cond !== 'object') return cond ? String(cond) : '—'
  const keys = Object.keys(cond).filter((k) => cond[k] !== null && cond[k] !== undefined && cond[k] !== '')
  if (!keys.length) return '—'
  return keys
    .map((k) => {
      const v = cond[k]
      return `${k}=${typeof v === 'object' ? JSON.stringify(v) : v}`
    })
    .join('，')
}
function actionLabels(actions, resource) {
  const a = actions || {}
  const out = []
  if (a.submit_review) out.push('submit-review')
  if (a.approve) out.push('approve')
  if (a.publish) out.push('publish')
  if (a.retire) out.push('retire')
  return out
}
// 列表项未返回 allowed_actions 时，按与后端一致的角色+状态规则推导（最终以服务端校验为准）。
function deriveActions(item, kind, ctx) {
  if (!item) return {}
  if (item.allowed_actions) return item.allowed_actions
  const status = item.status
  const canWrite = ctx.can('master_data.write')
  const canReview = ctx.can('master_data.review')
  const canPublish = ctx.can('master_data.publish')
  const meId = ctx.me ? ctx.me.id : ''
  const notCreator = !item.created_by || item.created_by !== meId
  const notCreatorRev = kind === 'products' || kind === 'formula' ? notCreator : true
  return {
    submit_review: !!(canWrite && ['draft', 'rejected'].includes(status)),
    approve: !!(canReview && status === 'pending_review' && notCreatorRev),
    publish: !!(canPublish && status === 'approved' && notCreatorRev),
    retire: !!(canPublish && ['published', 'approved'].includes(status)),
  }
}

// ---------------- 通用动作弹窗 ----------------

function MdActionModal({ action, target, ctx, onClose, onDone }) {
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
  }, [action, target && target.id])
  if (!action || !target || !meta) return null
  const submit = async () => {
    if (busy) return
    if (meta.required && !text.trim()) {
      setError({ _local: true, message: '请填写原因（必填）' })
      return
    }
    setBusy(true)
    setError(null)
    try {
      const body = meta.noInput ? {} : { [meta.bodyKey]: text.trim() }
      await api.mdAction(target.resource, target.id, action, body)
      ctx.toast('success', `${meta.title}成功：${target.title || target.id}`)
      onDone(action)
    } catch (e) {
      setError(e)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal
      open={!!action}
      title={`${meta.title} · ${target.title || target.id}`}
      subtitle={`当前状态：${target.status_label || (MD_STATUS[target.status] && MD_STATUS[target.status].label) || target.status || '—'}`}
      size="wide"
      icon={meta.tone === 'danger' ? 'alert' : 'shield'}
      onClose={() => !busy && onClose()}
      footer={
        <Fragment>
          <Button onClick={onClose} disabled={busy}>
            取消
          </Button>
          <Button variant={meta.tone} icon={action === 'retire' ? 'archive' : 'check'} loading={busy} disabled={busy} onClick={submit}>
            确认{meta.label}
          </Button>
        </Fragment>
      }
    >
      <div className="xs-stack xs-stack--sm">
        <Notice tone={meta.tone === 'danger' ? 'warning' : 'info'}>{meta.hint}</Notice>
        {!meta.noInput ? (
          <Field label={meta.bodyKey === 'reason' ? '原因（必填）' : '审核/发布意见（可选）'} htmlFor="xs-md-action-text" required={meta.required} error={error && error._local ? error.message : ''}>
            <Textarea id="xs-md-action-text" rows={4} value={text} onChange={(e) => { setText(e.target.value); setError(null) }} placeholder={meta.placeholder} autoFocus data-autofocus="true" />
          </Field>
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

// ---------------- 详情抽屉 ----------------

function MdDetailDrawer({ kind, id, ctx, open, onClose, onAction, refreshKey }) {
  const tab = TAB_BY_ID[kind] || TABS[0]
  const res = useResource(() => (id && kind !== 'patents' ? api.mdItem(tab.resource, id) : Promise.resolve(null)), [kind, id, ctx.pageNonce, refreshKey])
  const d = res.data || null
  const actions = d ? (d.allowed_actions || deriveActions(d, kind, ctx)) : {}
  const acts = actionLabels(actions, tab.resource)
  const canAny = acts.length > 0
  const [imgError, setImgError] = useState(false)
  useEffect(() => {
    setImgError(false)
  }, [id])
  const title =
    !d && res.loading
      ? '加载中…'
      : kind === 'products'
        ? d && d.name
        ? `${d.name}（${d.grade_code || ''}）`
        : '产品详情'
        : kind === 'property'
          ? d && (d.property_name || d.property_label || d.property_code)
          : kind === 'formula'
            ? d && `${d.formula_code || '配方'} · v${d.version_no ?? '—'}`
            : d && `工艺窗口 · ${d.product_grade_code || d.basis_formula_ref || d.window_group_id || ''}`
  const subtitle =
    d && kind === 'products'
      ? `${d.supplier || '—'} · ${d.polymer_code || '—'} · v${d.version_no ?? 1}`
      : d && kind === 'property'
        ? `${d.product_grade_code || d.product_name || ''} · ${d.property_code || ''}`
        : d && kind === 'formula'
          ? `${d.product_name || d.product_grade_code || ''} · 状态 ${d.status_label || d.status}`
          : d && kind === 'process'
            ? `${d.basis_formula_ref || '—'} · ${d.param_count ?? (d.params || []).length} 个参数 · v${d.version_no ?? 1}`
            : ''
  const actionBtn = (act, variant, icon) => (
    <Button size="sm" variant={variant} icon={icon} onClick={() => onAction(act, { resource: tab.resource, id: d.id || d.window_group_id || id, title, status: d.status, status_label: d.status_label })}>
      {ACTION_META[act].label}
    </Button>
  )
  return (
    <Drawer
      open={open}
      title={title}
      subtitle={subtitle}
      size="lg"
      icon={tab.icon}
      onClose={onClose}
      footer={
        d ? (
          <Fragment>
            {actions.submit_review ? actionBtn('submit-review', 'secondary', 'send') : null}
            {actions.approve ? actionBtn('approve', 'primary', 'check') : null}
            {actions.publish ? actionBtn('publish', 'primary', 'upload') : null}
            {actions.retire ? actionBtn('retire', 'danger-ghost', 'archive') : null}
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
      {res.loading && !d ? (
        <LoadingBlock label="正在加载详情" rows={5} />
      ) : res.error && !d ? (
        <ErrorState error={res.error} title="详情加载失败" onRetry={res.reload} />
      ) : d ? (
        <div className="xs-stack xs-stack--sm">
          <div className="xs-row">
            <StatusBadge map={MD_STATUS} status={d.status} fallback={d.status_label} />
            {d.version_no !== undefined && d.version_no !== null ? <Badge tone="neutral" icon="layers">v{d.version_no}</Badge> : null}
            {d.is_demo ? <Badge tone="warning">演示数据</Badge> : null}
            {kind === 'products' && d.cost_masked ? <Badge tone="warning" icon="lock">成本/配方比例已掩码</Badge> : null}
            {kind === 'formula' && d.masked ? <Badge tone="warning" icon="lock">比例与成本已掩码</Badge> : null}
            {!canAny ? (
              <span className="xs-small xs-muted">
                <Icon name="lock" size={12} /> 当前角色/状态下无可执行动作（需对应审核/发布权限，或记录处于不可操作状态）
              </span>
            ) : null}
          </div>

          {kind === 'products' ? (
            <Fragment>
              <div className="xs-row xs-row--top" style={{ alignItems: 'flex-start', gap: 16 }}>
                {!imgError ? (
                  <img className="xs-product-thumb" src={api.productImageUrl(d.id)} alt={`${d.name || d.grade_code || '产品'} 参考图（示意，不代表真实色号或材料结论）`} onError={() => setImgError(true)} />
                ) : (
                  <div className="xs-product-thumb xs-row" style={{ justifyContent: 'center', margin: 0 }}>
                    <span className="xs-small xs-muted">参考图不可用</span>
                  </div>
                )}
                <div className="xs-grow">
                  <DetailList
                    columns={2}
                    items={[
                      { label: '牌号', value: d.grade_code },
                      { label: '产品名称', value: d.name },
                      { label: '供应商', value: d.supplier },
                      { label: '聚合物', value: d.polymer_code },
                      { label: '材料类别', value: d.material_category || '—' },
                      { label: '增强/填充', value: d.reinforcement || '—' },
                      { label: '颜色', value: d.color || '—' },
                      { label: '工艺方法', value: valueLabel(d.process_methods) },
                      { label: '应用标签', value: valueLabel(d.application_tags) },
                      { label: '特性', value: valueLabel(d.features) },
                      { label: '合规', value: valueLabel(d.compliance) },
                      { label: '供应/商业/可用', value: `${d.supplier_status || '—'} / ${d.commercial_status || '—'} / ${d.availability_status || '—'}` },
                    ]}
                  />
                </div>
              </div>
              <div className="xs-small xs-muted">参考图为示意 SVG，仅用于识别卡片；相同外观不等于同一牌号。</div>
              <Card title="成本与有效性">
                <DetailList
                  columns={2}
                  items={[
                    { label: '成本区间（非报价）', value: d.cost_masked ? <span className="xs-mask">•••</span> : fmtCost(d.cost_min, d.cost_max, d.cost_currency) },
                    { label: '成本口径', value: d.cost_masked ? <span className="xs-mask">•••</span> : d.cost_basis || '—' },
                    { label: '有效期', value: `${d.valid_from || '—'} ~ ${d.valid_to || '长期'}` },
                    { label: '物性 / 配方数', value: `${d.properties ? d.properties.length : d.property_count ?? 0} 条物性 · ${d.formulas ? d.formulas.length : d.formula_count ?? 0} 个配方` },
                    { label: '版本 / 状态', value: `v${d.version_no ?? 1} · ${d.status_label || d.status}` },
                    { label: '最近更新', value: fmtDateTime(d.updated_at) },
                  ]}
                />
              </Card>
              {(d.properties || []).length ? (
                <Card title={`物性列表（${d.properties.length}）`} actions={<a className="xs-btn xs-btn--ghost xs-btn--compact" href={`#/master-data?tab=property&product=${encodeURIComponent(d.id)}`} onClick={onClose}>在物性表标签查看 <Icon name="arrowRight" size={13} /></a>}>
                  <TableWrap label="产品物性列表">
<thead>
                        <tr>
                          <Th>物性</Th>
                          <Th>数值</Th>
                          <Th>测试标准</Th>
                          <Th>条件</Th>
                          <Th>状态</Th>
                        </tr>
                      </thead>
                      <tbody>
                        {d.properties.map((p) => (
                          <tr key={p.id}>
                            <td>
                              <div className="xs-strong">{p.property_name || p.property_label || p.property_code}</div>
                              <div className="xs-small xs-muted xs-mono">{p.property_code}</div>
                            </td>
                            <td>
                              {p.value_num !== null && p.value_num !== undefined && p.value_num !== '' ? `${valueLabel(p.value_num)} ${p.unit || ''}` : p.value_text || '—'}
                              {p.value_type_label ? <div className="xs-small xs-muted">{p.value_type_label}</div> : null}
                            </td>
                            <td>{p.test_standard || '—'}</td>
                            <td className="xs-small">{conditionText(p.condition)}</td>
                            <td>
                              <StatusBadge map={MD_STATUS} status={p.status} fallback={p.status_label} />
                            </td>
                          </tr>
                        ))}
                      </tbody>
</TableWrap>
                </Card>
              ) : (
                <Card title="物性列表">
                  <div className="xs-small xs-muted">该产品暂无物性值；可通过导入物性表或新增物性记录补充。</div>
                </Card>
              )}
              {(d.formulas || []).length ? (
                <Card title={`配方列表（${d.formulas.length}）`} actions={<a className="xs-btn xs-btn--ghost xs-btn--compact" href={`#/master-data?tab=formula&product=${encodeURIComponent(d.id)}`}>在配方库标签查看 <Icon name="arrowRight" size={13} /></a>}>
                  <div className="xs-list">
                    {d.formulas.map((f) => (
                      <div className="xs-list__item" key={f.id}>
                        <div className="xs-list__main">
                          <div className="xs-list__title">
                            {f.formula_code} · v{f.version_no} <span className="xs-muted">{f.name || ''}</span>
                          </div>
                          <div className="xs-list__meta">
                            <StatusBadge map={MD_STATUS} status={f.status} fallback={f.status_label} />
                            <span>合计 {f.total_pct !== undefined && f.total_pct !== null ? `${Number(f.total_pct).toFixed(3)}%` : '—'}</span>
                            <span>{f.component_count ?? 0} 个组分</span>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                </Card>
              ) : (
                <Card title="配方列表">
                  <div className="xs-small xs-muted">该产品暂无配方版本；配方需严格校验质量分数合计、基体锁定与禁用物质。</div>
                </Card>
              )}
              {(d.process_windows || []).length ? (
                <Card title={`工艺窗口（${d.process_windows.length}）`}>
                  <div className="xs-list">
                    {d.process_windows.map((g) => (
                      <div className="xs-list__item" key={g.id || g.window_group_id}>
                        <div className="xs-list__main">
                          <div className="xs-list__title">{g.basis_formula_ref || g.window_group_id || '工艺窗口'}</div>
                          <div className="xs-list__meta">
                            <StatusBadge map={MD_STATUS} status={g.status} fallback={g.status_label} />
                            <span>{(g.stages || []).join(' / ') || g.stage || '—'}</span>
                            <span>{g.param_count ?? (g.params || []).length} 个参数</span>
                            <span>v{g.version_no ?? 1}</span>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                </Card>
              ) : null}
            </Fragment>
          ) : null}

          {kind === 'property' ? (
            <Fragment>
              <Card title="物性五元组与条件">
                <DetailList
                  columns={2}
                  items={[
                    { label: '物性名称', value: `${d.property_name || d.property_label || ''}（${d.property_code || ''}）` },
                    { label: '数值', value: d.value_num !== null && d.value_num !== undefined && d.value_num !== '' ? `${valueLabel(d.value_num)} ${d.unit || ''}` : d.value_text || '—' },
                    { label: '单位', value: d.unit || '—' },
                    { label: '值类型', value: d.value_type_label || d.value_type || '—' },
                    { label: '测试标准', value: d.test_standard || '—' },
                    { label: '测试条件', value: conditionText(d.condition), wide: true },
                    { label: '试样/取向', value: `${d.specimen || '—'} / ${d.orientation || '—'}` },
                    { label: '条件签名', value: <span className="xs-mono">{d.condition_signature || '—'}</span> },
                    { label: '有效期至', value: d.valid_until || '—' },
                    { label: '来源资产', value: d.source_asset_id || '—' },
                    { label: '修订号', value: d.revision !== undefined && d.revision !== null ? `r${d.revision}` : '—' },
                    { label: '最近更新', value: fmtDateTime(d.updated_at) },
                  ]}
                />
                <div className="xs-small xs-muted" style={{ marginTop: 8 }}>
                  物性按“产品 + 物性 + 条件 + 方法 + 值/单位/类型”五元组比较；典型值/保证值/实测值区分展示，不得无厚度单值给阻燃结论，热老化必须带完整条件。
                </div>
              </Card>
              <Card title="所属产品">
                <DetailList
                  columns={2}
                  items={[
                    { label: '牌号', value: d.product_grade_code || '—' },
                    { label: '产品名称', value: d.product_name || '—' },
                    { label: '供应商', value: d.product_supplier || '—' },
                    { label: '聚合物', value: d.polymer_code || '—' },
                  ]}
                />
                {d.product_id ? (
                  <div style={{ marginTop: 8 }}>
                    <a className="xs-btn xs-btn--ghost xs-btn--compact" href={`#/master-data?tab=products&product=${encodeURIComponent(d.product_id)}`}>
                      查看产品 <Icon name="arrowRight" size={13} />
                    </a>
                  </div>
                ) : null}
              </Card>
            </Fragment>
          ) : null}

          {kind === 'formula' ? (
            <Fragment>
              <Card title="配方头">
                <DetailList
                  columns={2}
                  items={[
                    { label: '配方编码', value: d.formula_code },
                    { label: '版本', value: `v${d.version_no}` },
                    { label: '名称', value: d.name || '—' },
                    { label: '用途', value: d.purpose || '—' },
                    { label: '产品', value: `${d.product_name || '—'}${d.product_grade_code ? `（${d.product_grade_code}）` : ''}` },
                    { label: '基体聚合物', value: d.base_polymer_code || '—' },
                    { label: '来源 / 保密', value: `${d.source || '—'} / ${d.confidentiality || '—'}` },
                    { label: '有效期', value: `${d.valid_from || '—'} ~ ${d.valid_to || '长期'}` },
                    { label: '批准人 / 时间', value: `${d.approved_by || '—'}${d.approved_at ? ` · ${fmtDateTime(d.approved_at)}` : ''}` },
                    { label: '最近更新', value: fmtDateTime(d.updated_at) },
                  ]}
                />
              </Card>
              <Card title={`组分表（质量分数合计）`}>
                {(d.components || []).length ? (
                  <Fragment>
                    <div className="xs-row" style={{ marginBottom: 8 }}>
                      <Badge tone={d.total_pct !== null && d.total_pct !== undefined && Math.abs(Number(d.total_pct) - 100) <= 0.1001 ? 'success' : 'danger'}>
                        合计 {d.total_pct !== null && d.total_pct !== undefined ? `${Number(d.total_pct).toFixed(3)}%` : '—'}
                      </Badge>
                      <span className="xs-small xs-muted">容差 ±0.1 个百分点；至少 1 个基体组分且与 base_polymer_code 一致；已发布配方不可原地修改。</span>
                    </div>
                    <TableWrap label="配方组分">
<thead>
                          <tr>
                            <Th>组分</Th>
                            <Th>角色</Th>
                            <Th>质量分数 %</Th>
                            <Th>范围</Th>
                            <Th>单位成本</Th>
                            <Th>证据/来源</Th>
                          </tr>
                        </thead>
                        <tbody>
                          {(d.components || []).map((c) => (
                            <tr key={c.id}>
                              <td>
                                <div className="xs-strong">{c.component_name || c.component_code || '—'}</div>
                                <div className="xs-small xs-muted xs-mono">{c.component_code}{c.add_stage ? ` · ${c.add_stage}` : ''}</div>
                              </td>
                              <td>{ROLE_MAP[c.role] || c.role || '—'}</td>
                              <td className="xs-table__num">{c.mass_pct === null || c.mass_pct === undefined ? <span className="xs-mask">•••</span> : `${valueLabel(c.mass_pct)}%`}</td>
                              <td className="xs-table__num">{c.min_pct === null || c.min_pct === undefined ? '—' : valueLabel(c.min_pct)} ~ {c.max_pct === null || c.max_pct === undefined ? '—' : valueLabel(c.max_pct)}</td>
                              <td className="xs-table__num">{c.unit_cost_per_kg === null || c.unit_cost_per_kg === undefined ? '—' : `${valueLabel(c.unit_cost_per_kg)} ${c.price_currency || ''}`}</td>
                              <td>
                                <span className="xs-small">{c.evidence_asset_id ? `资产 ${c.evidence_asset_id}` : c.source || '—'}</span>
                                {c.notes ? <div className="xs-small xs-muted">{c.notes}</div> : null}
                              </td>
                            </tr>
                          ))}
                        </tbody>
</TableWrap>
                    {(d.masked || (d.components || []).some((c) => c.mass_pct === null)) ? (
                      <div style={{ marginTop: 8 }}>
                        <Notice tone="warning" title="字段级掩码">“•••”表示当前账号无权查看该比例/成本（或数据被掩码）。掩码值不参与客户端合计判断；已发布配方的真实合计由服务端校验。</Notice>
                      </div>
                    ) : null}
                  </Fragment>
                ) : (
                  <div className="xs-small xs-muted">暂无组分数据。配方草稿需包含至少一个组分并满足质量分数合计 100%±0.1。</div>
                )}
              </Card>
            </Fragment>
          ) : null}

          {kind === 'process' ? (
            <Fragment>
              <Card title="工艺窗口组">
                <DetailList
                  columns={2}
                  items={[
                    { label: '窗口组 ID', value: <span className="xs-mono">{d.window_group_id || d.id}</span> },
                    { label: '依据配方', value: d.basis_formula_ref || '—' },
                    { label: '产品', value: `${d.product_name || '—'}${d.product_grade_code ? `（${d.product_grade_code}）` : ''}` },
                    { label: '阶段', value: (d.stages || []).join(' / ') || d.stage || '—' },
                    { label: '版本', value: `v${d.version_no ?? 1}` },
                    { label: '状态', value: <StatusBadge map={MD_STATUS} status={d.status} fallback={d.status_label} /> },
                    { label: '参数数量', value: `${d.param_count ?? (d.params || []).length}` },
                    { label: '最近更新', value: fmtDateTime(d.updated_at) },
                  ]}
                />
              </Card>
              <Card title={`参数表（${(d.params || []).length}）`}>
                {(d.params || []).length ? (
                  <Fragment>
                    <TableWrap label="工艺窗口参数">
<thead>
                          <tr>
                            <Th>阶段</Th>
                            <Th>参数</Th>
                            <Th>最小</Th>
                            <Th>典型</Th>
                            <Th>最大</Th>
                            <Th>单位</Th>
                            <Th>条件 / 风险</Th>
                          </tr>
                        </thead>
                        <tbody>
                          {(d.params || []).map((p) => (
                            <tr key={p.id}>
                              <td>{p.stage || '—'}</td>
                              <td>
                                <div className="xs-strong">{p.param_name || p.param_code}</div>
                                <div className="xs-small xs-muted xs-mono">{p.param_code}</div>
                              </td>
                              <td className="xs-table__num">{p.min_val === null || p.min_val === undefined ? '—' : valueLabel(p.min_val)}</td>
                              <td className="xs-table__num">{p.typ_val === null || p.typ_val === undefined ? '—' : valueLabel(p.typ_val)}</td>
                              <td className="xs-table__num">{p.max_val === null || p.max_val === undefined ? '—' : valueLabel(p.max_val)}</td>
                              <td>{p.unit || '—'}</td>
                              <td>
                                <div className="xs-small">{conditionText(p.condition)}</div>
                                {p.risk_notes ? <div className="xs-small" style={{ color: 'var(--xs-color-warning)' }}>风险：{p.risk_notes}</div> : null}
                              </td>
                            </tr>
                          ))}
                        </tbody>
</TableWrap>
                    <div className="xs-small xs-muted" style={{ marginTop: 8 }}>上下界必须满足 min ≤ typ ≤ max；来源与风险提示随参数保留。工艺窗口需工艺工程师确认后用于试模。</div>
                  </Fragment>
                ) : (
                  <div className="xs-small xs-muted">暂无参数数据。</div>
                )}
              </Card>
            </Fragment>
          ) : null}

          <div className="xs-small xs-muted">
            记录 ID <span className="xs-mono">{d.id || d.window_group_id}</span> · 更新于 {fmtDateTime(d.updated_at)} · 写操作记录操作人、版本与审计；已发布内容不可原地修改。
          </div>
        </div>
      ) : null}
    </Drawer>
  )
}

// ---------------- 专利/标准只读详情 ----------------

function PatentDrawer({ id, open, ctx, onClose }) {
  const res = useResource(() => (id ? api.knowledgeAsset(id) : Promise.resolve(null)), [id, ctx.pageNonce])
  const a = res.data || null
  return (
    <Drawer
      open={open}
      title={a ? a.title || a.asset_key || '专利/标准详情' : '专利/标准详情'}
      subtitle={a ? `${a.asset_type_label || ASSET_TYPES[a.asset_type] || a.asset_type} · v${a.version_no || 1}` : ''}
      size="md"
      icon="book"
      onClose={onClose}
      footer={
        <Fragment>
          {a ? (
            <a className="xs-btn xs-btn--secondary xs-btn--compact" href={`#/knowledge?tab=documents&q=${encodeURIComponent(a.asset_key || a.title || '')}`} onClick={onClose}>
              前往知识库查看审核与版本
            </a>
          ) : null}
          <Button onClick={onClose}>关闭</Button>
        </Fragment>
      }
    >
      {res.loading && !a ? (
        <LoadingBlock label="正在加载详情" rows={4} />
      ) : res.error && !a ? (
        <ErrorState error={res.error} title="详情加载失败" onRetry={res.reload} />
      ) : a ? (
        <div className="xs-stack xs-stack--sm">
          <Notice tone="info">专利/标准/文献为知识资产，本条仅只读展示；审核、发布、退役与版本回滚请在知识库管理中进行。</Notice>
          <div className="xs-row">
            <StatusBadge map={KA_STATUS} status={a.status} fallback={a.status_label} />
            <Badge tone="neutral">v{a.version_no || 1}</Badge>
            <Badge tone="neutral">{a.classification_label || a.classification || '—'}</Badge>
            {a.is_retrievable ? <Badge tone="success">可检索</Badge> : <Badge tone="neutral">未进入检索</Badge>}
          </div>
          <DetailList
            columns={2}
            items={[
              { label: '资产编号', value: a.asset_key || '—' },
              { label: '类型', value: a.asset_type_label || ASSET_TYPES[a.asset_type] || a.asset_type },
              { label: '标题', value: a.title },
              { label: '许可', value: a.license || '—' },
              { label: '来源 URL', value: a.source_url && /^https?:\/\//i.test(String(a.source_url)) ? <a href={a.source_url} target="_blank" rel="noopener noreferrer">{a.source_url}</a> : a.source_url || '—', wide: true },
              { label: '生效 / 失效', value: `${a.valid_from || '—'} ~ ${a.valid_to || '长期'}` },
              { label: '上传人', value: a.uploaded_by_name || '—' },
              { label: '更新时间', value: fmtDateTime(a.updated_at || a.created_at) },
              { label: '标签', value: (a.tags || []).join('、') || '—', wide: true },
            ]}
          />
          {(a.chunks || []).length ? (
            <div>
              <div className="xs-subsection__title">片段预览（{a.chunks.length}）</div>
              <div style={{ maxHeight: 360, overflowY: 'auto' }}>
                {a.chunks.slice(0, 8).map((c) => (
                  <div className="xs-chunk" key={c.id || c.chunk_no}>
                    <div className="xs-chunk__meta">
                      <span>#{c.chunk_no}</span>
                      <span>locator：{c.locator || '—'}</span>
                    </div>
                    <div className="xs-chunk__text">{c.text}</div>
                  </div>
                ))}
              </div>
              {a.chunks.length > 8 ? <div className="xs-small xs-muted">仅预览前 8 段；完整片段请前往知识库详情。</div> : null}
            </div>
          ) : (
            <div className="xs-small xs-muted">暂无片段（未解析或解析失败）。</div>
          )}
        </div>
      ) : null}
    </Drawer>
  )
}

// ---------------- 新增产品草稿 ----------------

function ProductDraftModal({ open, ctx, onClose, onDone }) {
  const [form, setForm] = useState({ grade_code: '', name: '', supplier: '', polymer_code: '', material_category: '工程塑料', color: '', cost_min: '', cost_max: '', features: '', application_tags: '', process_methods: '', compliance: '' })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  useEffect(() => {
    if (open) {
      setForm({ grade_code: '', name: '', supplier: '', polymer_code: '', material_category: '工程塑料', color: '', cost_min: '', cost_max: '', features: '', application_tags: '', process_methods: '', compliance: '' })
      setError(null)
      setBusy(false)
    }
  }, [open])
  const submit = async () => {
    if (busy) return
    const errs = []
    if (!form.grade_code.trim()) errs.push('牌号必填')
    if (!form.name.trim()) errs.push('产品名称必填')
    if (!form.supplier.trim()) errs.push('供应商必填')
    if (!form.polymer_code.trim()) errs.push('聚合物代码必填（如 PA66）')
    if (errs.length) {
      setError({ _local: true, message: errs.join('；') })
      return
    }
    setBusy(true)
    setError(null)
    try {
      const payload = {
        grade_code: form.grade_code.trim(),
        name: form.name.trim(),
        supplier: form.supplier.trim(),
        polymer_code: form.polymer_code.trim(),
        material_category: form.material_category.trim() || '工程塑料',
        color: form.color.trim(),
        cost_min: form.cost_min === '' ? null : Number(form.cost_min),
        cost_max: form.cost_max === '' ? null : Number(form.cost_max),
        features: form.features.split(/[,，、;；]+/).map((x) => x.trim()).filter(Boolean),
        application_tags: form.application_tags.split(/[,，、;；]+/).map((x) => x.trim()).filter(Boolean),
        process_methods: form.process_methods.split(/[,，、;；]+/).map((x) => x.trim()).filter(Boolean),
        compliance: form.compliance.split(/[,，、;；]+/).map((x) => x.trim()).filter(Boolean),
        cost_currency: 'CNY',
        cost_basis: '手工录入（非报价）',
      }
      const res = await api.mdCreate('products', payload)
      ctx.toast('success', `产品草稿已创建：${res.name || payload.name}`)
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
      title="新增产品草稿"
      subtitle="仅创建草稿（draft），需提交审核 → 审核通过 → 发布后才参与正式匹配"
      size="wide"
      icon="database"
      onClose={() => !busy && onClose()}
      dirty={!busy && !!(form.grade_code || form.name || form.supplier)}
      footer={
        <Fragment>
          <Button onClick={onClose} disabled={busy}>
            取消
          </Button>
          <Button variant="primary" icon="check" loading={busy} disabled={busy} onClick={submit}>
            创建草稿
          </Button>
        </Fragment>
      }
    >
      <div className="xs-stack xs-stack--sm">
        <Notice tone="info">导入仍是主路径；手工表单适用于少量补录。完整字段（增强、形状、成本口径等）可在导入模板中维护。</Notice>
        <div className="xs-form-grid">
          <Field label="牌号" htmlFor="xs-pd-grade" required>
            <Input id="xs-pd-grade" value={form.grade_code} onChange={(e) => setForm((f) => ({ ...f, grade_code: e.target.value }))} placeholder="例如 PA66-GF30-FR" autoFocus data-autofocus="true" />
          </Field>
          <Field label="产品名称" htmlFor="xs-pd-name" required>
            <Input id="xs-pd-name" value={form.name} onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))} placeholder="例如 无卤阻燃增强尼龙 66" />
          </Field>
          <Field label="供应商" htmlFor="xs-pd-supplier" required>
            <Input id="xs-pd-supplier" value={form.supplier} onChange={(e) => setForm((f) => ({ ...f, supplier: e.target.value }))} />
          </Field>
          <Field label="聚合物代码" htmlFor="xs-pd-polymer" required hint="如 PA66、ABS、PC/ABS">
            <Input id="xs-pd-polymer" value={form.polymer_code} onChange={(e) => setForm((f) => ({ ...f, polymer_code: e.target.value }))} />
          </Field>
          <Field label="材料类别" htmlFor="xs-pd-cat">
            <Input id="xs-pd-cat" value={form.material_category} onChange={(e) => setForm((f) => ({ ...f, material_category: e.target.value }))} />
          </Field>
          <Field label="颜色" htmlFor="xs-pd-color">
            <Input id="xs-pd-color" value={form.color} onChange={(e) => setForm((f) => ({ ...f, color: e.target.value }))} />
          </Field>
          <Field label="成本下限（CNY/kg，可选）" htmlFor="xs-pd-costmin">
            <Input id="xs-pd-costmin" type="number" min="0" step="0.01" value={form.cost_min} onChange={(e) => setForm((f) => ({ ...f, cost_min: e.target.value }))} />
          </Field>
          <Field label="成本上限（CNY/kg，可选）" htmlFor="xs-pd-costmax">
            <Input id="xs-pd-costmax" type="number" min="0" step="0.01" value={form.cost_max} onChange={(e) => setForm((f) => ({ ...f, cost_max: e.target.value }))} />
          </Field>
          <Field label="特性（逗号分隔）" htmlFor="xs-pd-features">
            <Input id="xs-pd-features" value={form.features} onChange={(e) => setForm((f) => ({ ...f, features: e.target.value }))} placeholder="无卤阻燃, 高流动, 耐热" />
          </Field>
          <Field label="应用（逗号分隔）" htmlFor="xs-pd-apps">
            <Input id="xs-pd-apps" value={form.application_tags} onChange={(e) => setForm((f) => ({ ...f, application_tags: e.target.value }))} placeholder="家电, 汽车结构件" />
          </Field>
          <Field label="工艺方法（逗号分隔）" htmlFor="xs-pd-process">
            <Input id="xs-pd-process" value={form.process_methods} onChange={(e) => setForm((f) => ({ ...f, process_methods: e.target.value }))} placeholder="注塑" />
          </Field>
          <Field label="合规（逗号分隔）" htmlFor="xs-pd-compliance">
            <Input id="xs-pd-compliance" value={form.compliance} onChange={(e) => setForm((f) => ({ ...f, compliance: e.target.value }))} placeholder="RoHS, REACH, 无卤" />
          </Field>
        </div>
        {error && error._local ? <Notice tone="warning">{error.message}</Notice> : null}
        {error && !error._local ? (
          <Notice tone="danger" title="创建失败">
            {errorText(error)}
            {errorMeta(error) ? <div className="xs-small xs-mono">{errorMeta(error)}</div> : null}
          </Notice>
        ) : null}
      </div>
    </Modal>
  )
}

// ---------------- 主页面 ----------------

export function MasterDataPage({ ctx }) {
  const defaults = useMemo(() => ({ tab: 'products', q: '', status: '', page: 1, page_size: 20, import: '', job: '', product: '', view: '' }), [])
  const [query, setQuery] = useQueryParams(defaults, ctx.route, '/master-data')
  const tab = normalizeTab(query.tab)
  const tabConf = TAB_BY_ID[tab] || TABS[0]
  // 物性表 tab 默认进入产品级阅读视图；view=records 才显示原有记录管理列表。
  const propertyView = tab === 'property' ? (query.view === 'records' ? 'records' : 'datasheet') : ''
  const propertyReading = propertyView === 'datasheet'
  const [qText, setQText] = useState(query.q || '')
  const [detail, setDetail] = useState(null) // {kind, id}
  const [action, setAction] = useState(null) // {action, target}
  const [wizard, setWizard] = useState(null) // {kind, resumeJobId}
  const [wizardKey, setWizardKey] = useState(0)
  const [activeJob, setActiveJob] = useState(null)
  const [productModal, setProductModal] = useState(false)
  const [detailRefresh, setDetailRefresh] = useState(0)
  const [datasheetRefresh, setDatasheetRefresh] = useState(0)
  const lastDatasheetRef = useRef('')
  const wizardOpenRef = useRef(false)
  wizardOpenRef.current = !!wizard
  const resumedRef = useRef(false)
  const canImport = ctx.can('imports.write') || ctx.can('master_data.write')
  const canReadImports = ctx.can('imports.read')
  const canWriteMd = ctx.can('master_data.write')

  useEffect(() => {
    setQText(query.q || '')
  }, [query.q])

  const listRes = useResource(async () => {
    // 阅读视图只请求 /datasheets，不拉取按记录展开的 property-values 管理列表。
    if (propertyReading) return { items: [], total: 0 }
    if (tab === 'patents') {
      return api.knowledgeAssets({ asset_type: 'patent,standard,literature', q: query.q || undefined, status: query.status || undefined, page: query.page, page_size: query.page_size, tab: 'all' })
    }
    return api.mdList(tabConf.resource, {
      // 助手/深链可能以 product=<牌号或关键词> 打开产品库；产品库把它当作关键词检索。
      q: query.q || (tab === 'products' && query.product ? query.product : undefined) || undefined,
      status: query.status || undefined,
      product_id: tab !== 'products' && query.product ? query.product : undefined,
      page: query.page,
      page_size: query.page_size,
    })
  }, [tab, propertyReading, query.q, query.status, query.page, query.page_size, query.product, ctx.pageNonce])
  const items = listOf(listRes.data)
  const total = totalOf(listRes.data, items)
  const loading = listRes.loading && !listRes.data

  const recentRes = useResource(() => (canReadImports ? api.imports({ page_size: 10 }) : Promise.resolve({ items: [] })), [ctx.pageNonce, canReadImports])
  const recentJobs = listOf(recentRes.data)

  // ?import=1 打开导入向导（类型按当前标签映射）
  const wantImport = ctx.route.query.import === '1'
  useEffect(() => {
    if (!wantImport) return
    if (canImport) {
      setWizard({ kind: tabConf.importKind, resumeJobId: '' })
      setWizardKey((n) => n + 1)
    } else {
      ctx.toast('warning', '当前角色无导入权限（需要 imports.write / master_data.write）')
    }
    setQuery({ import: '' }, { resetPage: false })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [wantImport])

  // ?job=<id> 或 localStorage 中未完成任务：恢复导入任务视图
  useEffect(() => {
    const jid = ctx.route.query.job
    if (!jid || wizardOpenRef.current || !canReadImports) return
    setWizard({ kind: tabConf.importKind, resumeJobId: jid })
    setWizardKey((n) => n + 1)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ctx.route.query.job])

  useEffect(() => {
    if (resumedRef.current) return
    resumedRef.current = true
    if (!canReadImports || ctx.route.query.job || ctx.route.query.import) return
    const saved = readLS('xiaosu.importJob', null)
    if (saved && saved.id && JOB_POLL.includes(saved.status)) {
      setQuery({ job: saved.id }, { resetPage: false })
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const reloadAll = () => {
    listRes.reload()
    recentRes.reload()
    setDatasheetRefresh((n) => n + 1)
  }

  const switchTab = (next) => {
    if (tab === 'property' && next !== 'property') lastDatasheetRef.current = ''
    setQuery({ tab: next, q: '', status: '', page: 1, product: '', view: '' })
    setQText('')
  }
  const applySearch = () => setQuery({ q: qText.trim(), page: 1, product: tab === 'products' ? '' : query.product })
  const resetFilters = () => {
    setQText('')
    setQuery({ q: '', status: '', page: 1, product: '' })
  }
  const onDatasheetSelect = (id, opts = {}) => {
    lastDatasheetRef.current = id || ''
    // sync:false 只同步“最近选择”，不重复写 URL。
    if (opts.sync === false) return
    setQuery({ product: id || '' }, { replace: !!opts.replace, resetPage: false })
  }
  const switchPropertyView = (next) => {
    if (next === 'records') {
      setQuery({ view: 'records', q: '', status: '', page: 1, product: '' })
      return
    }
    setQuery({ view: '', q: '', status: '', page: 1, product: lastDatasheetRef.current || '' })
  }

  const onJob = (jobId, jobDetail) => {
    setActiveJob(jobDetail || { id: jobId, status: 'queued' })
    writeLS('xiaosu.importJob', { id: jobId, ts: Date.now(), status: (jobDetail && jobDetail.status) || 'queued' })
    if (ctx.route.query.job !== jobId) setQuery({ job: jobId }, { resetPage: false })
  }
  const onJobComplete = (d) => {
    setActiveJob(d || null)
    writeLS('xiaosu.importJob', null)
    if (ctx.route.query.job) setQuery({ job: '' }, { resetPage: false })
    reloadAll()
  }
  const closeWizard = () => {
    const running = activeJob && JOB_POLL.includes(activeJob.status)
    setWizard(null)
    if (running) {
      writeLS('xiaosu.importJob', { id: activeJob.id, ts: Date.now(), status: activeJob.status })
      if (activeJob.id && ctx.route.query.job !== activeJob.id) setQuery({ job: activeJob.id }, { resetPage: false })
      ctx.toast('info', `后台导入任务 ${activeJob.id} 继续运行；可从页面提示或“最近导入任务”恢复查看`)
    } else {
      writeLS('xiaosu.importJob', null)
      if (ctx.route.query.job) setQuery({ job: '' }, { resetPage: false })
      if (activeJob) reloadAll()
    }
  }

  const statusOptions = tab === 'patents' ? KA_STATUS_OPTIONS : MD_STATUS_OPTIONS
  const hasFilters = !!(query.q || query.status || query.product)
  const pendingJob = activeJob && JOB_POLL.includes(activeJob.status) ? activeJob : !wizard ? readLS('xiaosu.importJob', null) : null

  const rowActions = (item, kind) => deriveActions(item, kind, ctx)

  const quickAction = (act, item) => {
    const target = {
      resource: tabConf.resource,
      id: kind === 'process' ? item.window_group_id || item.id : item.id,
      title: kind === 'products' ? `${item.name || ''}（${item.grade_code || ''}）` : kind === 'formula' ? `${item.formula_code} v${item.version_no}` : item.property_name || item.property_code || item.id,
      status: item.status,
      status_label: item.status_label,
    }
    setAction({ action: act, target, ref: { kind: tab, id: target.id } })
  }
  const kind = tab

  return (
    <Fragment>
      <PageHeader
        eyebrow="基础资料"
        title="基础资料"
        description="产品、物性、配方与工艺窗口的结构化主数据：草稿 → 审核 → 发布；批量导入先预检后提交，合规通过的行仅入草稿/待审。"
        actions={
          <Fragment>
            <Button icon="refresh" onClick={reloadAll}>
              刷新
            </Button>
            {canImport ? (
              <Button
                variant="primary"
                icon="upload"
                onClick={() => {
                  setWizard({ kind: tabConf.importKind, resumeJobId: '' })
                  setWizardKey((n) => n + 1)
                }}
              >
                导入数据
              </Button>
            ) : (
              <Badge tone="neutral" icon="lock">
                当前角色只读 · 无导入权限
              </Badge>
            )}
          </Fragment>
        }
      />

      {pendingJob ? (
        <div style={{ marginBottom: 12 }}>
          <Notice
            tone="warning"
            title="有导入任务在后台运行"
            action={
              <Button
                size="sm"
                icon="arrowRight"
                onClick={() => {
                  setWizard({ kind: pendingJob.kind || tabConf.importKind, resumeJobId: pendingJob.id })
                  setWizardKey((n) => n + 1)
                  if (ctx.route.query.job !== pendingJob.id) setQuery({ job: pendingJob.id }, { resetPage: false })
                }}
              >
                恢复查看任务 {pendingJob.id}
              </Button>
            }
          >
            关闭导入窗口不会取消任务；可随时恢复查看进度、暂停/取消或下载回执。
          </Notice>
        </div>
      ) : null}

      <Tabs tabs={TABS.map((t) => ({ id: t.id, label: t.label, icon: t.icon }))} active={tab} onChange={switchTab} label="基础资料标签" />

      {tab === 'property' ? (
        <div className="xs-datasheet-views" role="group" aria-label="物性表视图切换">
          <div className="xs-datasheet-views__group">
            <button
              type="button"
              className={cx('xs-datasheet-views__btn', propertyReading ? 'xs-datasheet-views__btn--active' : '')}
              aria-pressed={propertyReading ? 'true' : 'false'}
              onClick={() => switchPropertyView('datasheet')}
            >
              物性表
            </button>
            <button
              type="button"
              className={cx('xs-datasheet-views__btn', !propertyReading ? 'xs-datasheet-views__btn--active' : '')}
              aria-pressed={!propertyReading ? 'true' : 'false'}
              onClick={() => switchPropertyView('records')}
            >
              物性记录
            </button>
          </div>
          <span className="xs-small xs-muted">
            {propertyReading ? '按产品查看已发布且有效的物性；目录可搜索，阅读视图不展示草稿、待审、已过期或已退役数据。' : '记录管理：关键词/状态筛选、分页、查看详情、按权限编辑/退役，以及页头“导入数据”。'}
          </span>
        </div>
      ) : null}

      {tab === 'patents' ? (
        <div style={{ marginBottom: 12 }}>
          <Notice tone="info" title="专利与标准（含技术文献）">
            该标签以只读方式展示知识资产中的专利/标准/文献（状态、版本、密级与来源）。审核、发布、退役、版本回滚与全文片段请在 <a href="#/knowledge?tab=documents">知识库管理</a> 中操作；此处不重复提供编辑入口，避免绕过知识审核门禁。
          </Notice>
        </div>
      ) : (
        <div className="xs-small xs-muted" style={{ marginBottom: 8 }}>
          {tab === 'products' ? '产品库：牌号、供应商、聚合物、增强/颜色、应用、工艺、合规与成本区间；参考图为示意。' : tab === 'property' ? propertyReading ? '物性表：按产品查看已发布且有效的物性数据；数值/文字值 + 单位 + 测试标准 + 条件 + 值类型，典型值不等同保证值。' : '物性记录：保留原记录管理列表；数值/文字值 + 单位 + 测试标准 + 条件 + 值类型，按五元组比较，典型值不等同保证值。' : tab === 'formula' ? '配方库：质量分数合计 100%±0.1、基体锁定、禁用物质拦截；非授权角色看到比例/成本掩码 “•••”。' : '工艺说明：按阶段分组的参数窗口（min ≤ typ ≤ max）、条件与风险；需工艺工程师确认。'}
        </div>
      )}

      {propertyReading ? (
        <PropertyDatasheet
          productId={query.product || ''}
          refreshKey={datasheetRefresh}
          onSelect={onDatasheetSelect}
          onShowRecords={() => switchPropertyView('records')}
        />
      ) : (
        <Fragment>
      {tab === 'products' && canWriteMd ? (
        <div className="xs-row" style={{ marginBottom: 12 }}>
          <Button icon="plus" onClick={() => setProductModal(true)}>
            新增产品草稿
          </Button>
          <span className="xs-small xs-muted">导入仍是主路径；手工草稿需提交审核并发布后生效。</span>
        </div>
      ) : null}

      {hasFilters ? (
        <div className="xs-row" style={{ marginBottom: 8 }}>
          <Badge tone="info" icon="filter">
            当前筛选：{query.q ? `关键词“${query.q}”` : tab === 'products' && query.product ? `关键词“${query.product}”` : ''}{query.status ? ` 状态 ${labelOf(Object.fromEntries(Object.entries(tab === 'patents' ? KA_STATUS : MD_STATUS).map(([k, v]) => [k, v.label])), query.status, query.status)}` : ''}{query.product && tab !== 'products' ? ` 产品 ${query.product}` : ''}
          </Badge>
          <Button size="sm" variant="ghost" icon="close" onClick={resetFilters}>
            清除筛选
          </Button>
        </div>
      ) : null}

      <div className="xs-filterbar" role="search" aria-label="筛选基础资料">
        <div className="xs-filterbar__item xs-filterbar__item--grow">
          <label htmlFor="xs-md-q">关键词</label>
          <Input
            id="xs-md-q"
            type="search"
            placeholder={tab === 'patents' ? '标题 / 编号 / DOI / 正文' : tab === 'products' ? '牌号 / 名称 / 供应商 / 聚合物 / 颜色' : tab === 'property' ? '物性代码 / 名称 / 测试标准' : tab === 'formula' ? '配方编码 / 名称' : '配方编号 / 产品 / 参数'}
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
          <label htmlFor="xs-md-status">状态</label>
          <Select id="xs-md-status" value={query.status || ''} onChange={(e) => setQuery({ status: e.target.value, page: 1 })}>
            <option value="">全部状态</option>
            {statusOptions.map((s) => (
              <option key={s} value={s}>
                {(tab === 'patents' ? KA_STATUS[s] : MD_STATUS[s]) ? (tab === 'patents' ? KA_STATUS[s] : MD_STATUS[s]).label : s}
              </option>
            ))}
          </Select>
        </div>
        <div className="xs-filterbar__actions">
          <Button variant="primary" icon="search" onClick={applySearch}>
            查询
          </Button>
          <Button icon="refresh" onClick={resetFilters} disabled={!hasFilters}>
            清除筛选
          </Button>
        </div>
      </div>

      {listRes.error && !listRes.data ? (
        <ErrorState error={listRes.error} title="基础资料列表加载失败" onRetry={listRes.reload} />
      ) : loading ? (
        <Card>
          <LoadingBlock label="正在加载基础资料" rows={5} />
        </Card>
      ) : !items.length ? (
        <Card>
          <EmptyState
            icon={hasFilters ? 'search' : tabConf.icon}
            title={hasFilters ? '没有符合条件的记录' : tab === 'patents' ? '暂无专利/标准/文献' : `暂无${tabConf.label}数据`}
            description={
              hasFilters
                ? '当前筛选组合没有匹配记录；已保留输入，可调整条件或清除筛选。'
                : tab === 'patents'
                  ? '请在知识库上传专利/标准/文献并通过审核发布，或通过导入向导导入后审核。'
                  : `可通过导入数据批量导入；导入后为草稿/待审状态，需审核发布后才用于正式匹配。${canWriteMd && tab === 'products' ? '也可以先新增一个产品草稿。' : ''}`
            }
            action={
              hasFilters ? (
                <Button variant="primary" icon="refresh" onClick={resetFilters}>
                  清除筛选
                </Button>
              ) : canImport ? (
                <Button variant="primary" icon="upload" onClick={() => { setWizard({ kind: tabConf.importKind, resumeJobId: '' }); setWizardKey((n) => n + 1) }}>
                  导入数据
                </Button>
              ) : null
            }
          />
        </Card>
      ) : (
        <div>
          <div className="xs-row xs-row--between" style={{ marginBottom: 8 }}>
            <span className="xs-filter-count">
              共 {total} 条{tab === 'property' ? '物性' : tab === 'formula' ? '个配方版本' : tab === 'process' ? '个工艺窗口组' : tab === 'patents' ? '份资料' : '个产品'} · 第 {query.page} / {Math.max(1, Math.ceil(total / Number(query.page_size || 20)))} 页
              {tab === 'patents' ? ' · 只读' : ''}
            </span>
            {listRes.loading ? (
              <span className="xs-row xs-row--tight xs-small xs-muted" role="status">
                <Skeleton width={56} height={10} /> 更新中…
              </span>
            ) : null}
          </div>

          {tab === 'products' ? (
            <TableWrap label="产品库">
<thead>
                  <tr>
                    <Th>牌号 / 名称</Th>
                    <Th>供应商 / 聚合物</Th>
                    <Th>颜色 / 特性</Th>
                    <Th>成本区间（非报价）</Th>
                    <Th>物性 / 配方</Th>
                    <Th>状态 / 版本</Th>
                    <Th>操作</Th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((p) => {
                    const acts = actionLabels(rowActions(p, 'products'))
                    return (
                      <tr key={p.id}>
                        <td style={{ minWidth: 200 }}>
                          <div className="xs-table__cell--strong">
                            <button type="button" className="xs-btn xs-btn--link" onClick={() => setDetail({ kind: 'products', id: p.id })}>
                              {p.grade_code || p.name || '产品'}
                            </button>
                          </div>
                          <div className="xs-small xs-muted">{p.name || '—'}</div>
                        </td>
                        <td>
                          <div>{p.supplier || '—'}</div>
                          <div className="xs-small xs-muted">{p.polymer_code || '—'} · {p.material_category || '—'}</div>
                        </td>
                        <td>
                          <div>{p.color || '—'}</div>
                          <div className="xs-small xs-muted xs-clamp-1" style={{ maxWidth: 160 }}>{(p.features || []).join('、') || '—'}</div>
                        </td>
                        <td className="xs-table__num">{p.cost_masked ? <span className="xs-mask">•••</span> : fmtCost(p.cost_min, p.cost_max, p.cost_currency)}</td>
                        <td>
                          <span className="xs-mono">{p.property_count ?? 0}</span> 条物性 · <span className="xs-mono">{p.formula_count ?? 0}</span> 个配方
                        </td>
                        <td>
                          <StatusBadge map={MD_STATUS} status={p.status} fallback={p.status_label} />
                          <div className="xs-small xs-muted">v{p.version_no ?? 1}</div>
                        </td>
                        <td>
                          <div className="xs-inline-actions">
                            <Button size="sm" variant="secondary" icon="eye" onClick={() => setDetail({ kind: 'products', id: p.id })}>
                              查看
                            </Button>
                            {acts.slice(0, 2).map((a) => (
                              <Button key={a} size="sm" variant={a === 'retire' ? 'danger-ghost' : a === 'approve' || a === 'publish' ? 'primary' : 'secondary'} onClick={() => quickAction(a, p)}>
                                {ACTION_META[a].label}
                              </Button>
                            ))}
                          </div>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
</TableWrap>
          ) : null}

          {tab === 'property' ? (
            <TableWrap label="物性表">
<thead>
                  <tr>
                    <Th>物性</Th>
                    <Th>所属产品</Th>
                    <Th>数值 / 单位</Th>
                    <Th>测试标准 / 条件</Th>
                    <Th>值类型</Th>
                    <Th>有效期</Th>
                    <Th>状态</Th>
                    <Th>操作</Th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((p) => {
                    const acts = actionLabels(rowActions(p, 'property'))
                    return (
                      <tr key={p.id}>
                        <td style={{ minWidth: 150 }}>
                          <div className="xs-table__cell--strong">
                            <button type="button" className="xs-btn xs-btn--link" onClick={() => setDetail({ kind: 'property', id: p.id })}>
                              {p.property_name || p.property_label || p.property_code}
                            </button>
                          </div>
                          <div className="xs-small xs-muted xs-mono">{p.property_code}</div>
                        </td>
                        <td>
                          <div>{p.product_grade_code || '—'}</div>
                          <div className="xs-small xs-muted">{p.product_name || ''}</div>
                        </td>
                        <td className="xs-table__num" style={{ textAlign: 'left' }}>
                          {p.value_num !== null && p.value_num !== undefined && p.value_num !== '' ? `${valueLabel(p.value_num)} ${p.unit || ''}` : p.value_text || '—'}
                        </td>
                        <td style={{ minWidth: 150 }}>
                          <div className="xs-small">{p.test_standard || '—'}</div>
                          <div className="xs-small xs-muted">{conditionText(p.condition)}</div>
                        </td>
                        <td>
                          <span className="xs-tag">{p.value_type_label || p.value_type || '—'}</span>
                        </td>
                        <td className="xs-small">{p.valid_until || '长期'}</td>
                        <td>
                          <StatusBadge map={MD_STATUS} status={p.status} fallback={p.status_label} />
                          {p.revision !== undefined && p.revision !== null ? <div className="xs-small xs-muted">r{p.revision}</div> : null}
                        </td>
                        <td>
                          <div className="xs-inline-actions">
                            <Button size="sm" variant="secondary" icon="eye" onClick={() => setDetail({ kind: 'property', id: p.id })}>
                              查看
                            </Button>
                            {acts.slice(0, 2).map((a) => (
                              <Button key={a} size="sm" variant={a === 'retire' ? 'danger-ghost' : a === 'approve' || a === 'publish' ? 'primary' : 'secondary'} onClick={() => quickAction(a, p)}>
                                {ACTION_META[a].label}
                              </Button>
                            ))}
                          </div>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
</TableWrap>
          ) : null}

          {tab === 'formula' ? (
            <TableWrap label="配方库">
<thead>
                  <tr>
                    <Th>配方</Th>
                    <Th>产品 / 基体</Th>
                    <Th>合计</Th>
                    <Th>组分</Th>
                    <Th>保密 / 来源</Th>
                    <Th>状态 / 版本</Th>
                    <Th>操作</Th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((f) => {
                    const acts = actionLabels(rowActions(f, 'formula'))
                    const totalOk = f.total_pct !== null && f.total_pct !== undefined && Math.abs(Number(f.total_pct) - 100) <= 0.1001
                    return (
                      <tr key={f.id}>
                        <td style={{ minWidth: 170 }}>
                          <div className="xs-table__cell--strong">
                            <button type="button" className="xs-btn xs-btn--link" onClick={() => setDetail({ kind: 'formula', id: f.id })}>
                              {f.formula_code || '配方'}
                            </button>
                          </div>
                          <div className="xs-small xs-muted">{f.name || '—'}</div>
                        </td>
                        <td>
                          <div>{f.product_grade_code || '—'} <span className="xs-muted">{f.product_name || ''}</span></div>
                          <div className="xs-small xs-muted">基体 {f.base_polymer_code || '—'}</div>
                        </td>
                        <td className="xs-table__num">
                          {f.masked ? <span className="xs-mask">•••</span> : f.total_pct !== null && f.total_pct !== undefined ? <Badge tone={totalOk ? 'success' : 'danger'}>{Number(f.total_pct).toFixed(3)}%</Badge> : '—'}
                        </td>
                        <td className="xs-table__num">{f.component_count ?? '—'}</td>
                        <td>
                          <span className="xs-tag">{f.confidentiality || '—'}</span> <span className="xs-small xs-muted">{f.source || ''}</span>
                        </td>
                        <td>
                          <StatusBadge map={MD_STATUS} status={f.status} fallback={f.status_label} />
                          <div className="xs-small xs-muted">v{f.version_no ?? '—'}</div>
                        </td>
                        <td>
                          <div className="xs-inline-actions">
                            <Button size="sm" variant="secondary" icon="eye" onClick={() => setDetail({ kind: 'formula', id: f.id })}>
                              查看
                            </Button>
                            {acts.slice(0, 2).map((a) => (
                              <Button key={a} size="sm" variant={a === 'retire' ? 'danger-ghost' : a === 'approve' || a === 'publish' ? 'primary' : 'secondary'} onClick={() => quickAction(a, f)}>
                                {ACTION_META[a].label}
                              </Button>
                            ))}
                          </div>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
</TableWrap>
          ) : null}

          {tab === 'process' ? (
            <TableWrap label="工艺说明">
<thead>
                  <tr>
                    <Th>工艺窗口</Th>
                    <Th>产品 / 依据</Th>
                    <Th>阶段</Th>
                    <Th>参数数</Th>
                    <Th>状态 / 版本</Th>
                    <Th>最近更新</Th>
                    <Th>操作</Th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((g) => {
                    const gid = g.window_group_id || g.id
                    const acts = actionLabels(rowActions(g, 'process'))
                    return (
                      <tr key={gid}>
                        <td style={{ minWidth: 160 }}>
                          <div className="xs-table__cell--strong">
                            <button type="button" className="xs-btn xs-btn--link" onClick={() => setDetail({ kind: 'process', id: gid })}>
                              {g.basis_formula_ref || gid}
                            </button>
                          </div>
                          <div className="xs-small xs-muted xs-mono">{gid}</div>
                        </td>
                        <td>
                          <div>{g.product_grade_code || '—'} <span className="xs-muted">{g.product_name || ''}</span></div>
                          <div className="xs-small xs-muted">依据 {g.basis_formula_ref || '—'}</div>
                        </td>
                        <td>{(g.stages || []).length ? (g.stages || []).join(' / ') : g.stage || '—'}</td>
                        <td className="xs-table__num">{g.param_count ?? (g.params || []).length}</td>
                        <td>
                          <StatusBadge map={MD_STATUS} status={g.status} fallback={g.status_label} />
                          <div className="xs-small xs-muted">v{g.version_no ?? 1}</div>
                        </td>
                        <td>
                          <div>{fmtRelative(g.updated_at)}</div>
                          <div className="xs-small xs-muted">{fmtDateTime(g.updated_at)}</div>
                        </td>
                        <td>
                          <div className="xs-inline-actions">
                            <Button size="sm" variant="secondary" icon="eye" onClick={() => setDetail({ kind: 'process', id: gid })}>
                              查看
                            </Button>
                            {acts.slice(0, 2).map((a) => (
                              <Button key={a} size="sm" variant={a === 'retire' ? 'danger-ghost' : a === 'approve' || a === 'publish' ? 'primary' : 'secondary'} onClick={() => quickAction(a, g)}>
                                {ACTION_META[a].label}
                              </Button>
                            ))}
                          </div>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
</TableWrap>
          ) : null}

          {tab === 'patents' ? (
            <TableWrap label="专利与标准">
<thead>
                  <tr>
                    <Th>标题 / 编号</Th>
                    <Th>类型</Th>
                    <Th>版本</Th>
                    <Th>状态</Th>
                    <Th>密级</Th>
                    <Th>有效期</Th>
                    <Th>上传人</Th>
                    <Th>更新时间</Th>
                    <Th>操作</Th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((a) => (
                    <tr key={a.id} className="xs-table__row--clickable" onClick={() => setDetail({ kind: 'patents', id: a.id })} onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setDetail({ kind: 'patents', id: a.id }) } }} tabIndex={0}>
                      <td style={{ minWidth: 220 }}>
                        <div className="xs-table__cell--strong">{a.title || '（无标题）'}</div>
                        <div className="xs-small xs-muted xs-mono">{a.asset_key || '—'}</div>
                      </td>
                      <td>{a.asset_type_label || ASSET_TYPES[a.asset_type] || a.asset_type}</td>
                      <td className="xs-mono">v{a.version_no ?? '—'}</td>
                      <td>
                        <StatusBadge map={KA_STATUS} status={a.status} fallback={a.status_label} />
                      </td>
                      <td>{a.classification_label || a.classification || '—'}</td>
                      <td className="xs-small">{a.valid_from || '—'} ~ {a.valid_to || '长期'}</td>
                      <td>{a.uploaded_by_name || '—'}</td>
                      <td>
                        <div>{fmtRelative(a.updated_at || a.created_at)}</div>
                      </td>
                      <td>
                        <Button size="sm" variant="secondary" icon="eye" onClick={(e) => { e.stopPropagation(); setDetail({ kind: 'patents', id: a.id }) }}>
                          查看
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
</TableWrap>
          ) : null}

          <Pagination
            page={Number(query.page) || 1}
            pageSize={Number(query.page_size) || 20}
            total={total}
            onChange={(p) => setQuery({ page: p }, { resetPage: false })}
            onPageSize={(s) => setQuery({ page_size: s, page: 1 })}
            label="基础资料分页"
          />
        </div>
      )}
        </Fragment>
      )}

      {canReadImports ? (
        <div style={{ marginTop: 24 }}>
          <Card
            title="最近导入任务"
            subtitle="导入任务与回执记录；点击“恢复查看”查看进度、暂停/取消/重试或下载回执"
            actions={<Button size="sm" icon="refresh" onClick={recentRes.reload}>刷新任务</Button>}
          >
            {recentRes.loading && !recentRes.data ? (
              <LoadingBlock label="正在加载导入任务" rows={2} />
            ) : recentRes.error && !recentRes.data ? (
              <ErrorState error={recentRes.error} title="导入任务加载失败" compact onRetry={recentRes.reload} />
            ) : !recentJobs.length ? (
              <div className="xs-small xs-muted">暂无导入任务。点击页头“导入数据”开始：先预检、再确认提交；超过同步阈值会自动转后台任务。</div>
            ) : (
              <TableWrap label="最近导入任务" tableClassName="xs-table--compact">
<thead>
                    <tr>
                      <Th>类型 / 文件</Th>
                      <Th>状态</Th>
                      <Th>进度</Th>
                      <Th>处理行</Th>
                      <Th>创建时间</Th>
                      <Th>操作</Th>
                    </tr>
                  </thead>
                  <tbody>
                    {recentJobs.map((j) => {
                      const s = j.stats || {}
                      return (
                        <tr key={j.id}>
                          <td>
                            <div className="xs-strong">{j.kind_label || labelOf(Object.fromEntries(IMPORT_KINDS.map((k) => [k.value, k.label])), j.kind, j.kind)}</div>
                            <div className="xs-small xs-muted xs-mono">{j.id}</div>
                            <div className="xs-small xs-muted">{j.original_name || '—'}</div>
                          </td>
                          <td>
                            <StatusBadge map={IMPORT_STATUS} status={j.status} fallback={j.status_label} />
                          </td>
                          <td style={{ minWidth: 90 }}>
                            <div className="xs-small xs-mono">{j.progress ?? 0}%</div>
                          </td>
                          <td className="xs-small">
                            {s.processed ?? j.processed_rows ?? 0} / {s.total ?? j.row_count ?? 0}
                            {s.pending_confirmation ? <div style={{ color: 'var(--xs-color-warning)' }}>待确认 {s.pending_confirmation}</div> : null}
                            {s.errors || s.compliance_failed ? <div style={{ color: 'var(--xs-color-danger)' }}>错误 {(s.errors || 0) + (s.compliance_failed || 0)}</div> : null}
                          </td>
                          <td>
                            <div>{fmtRelative(j.created_at)}</div>
                            <div className="xs-small xs-muted">{fmtDateTime(j.created_at)}</div>
                          </td>
                          <td>
                            <Button
                              size="sm"
                              icon="arrowRight"
                              onClick={() => {
                                const saved = ctx.route.query.job
                                const next = { kind: j.kind, resumeJobId: j.id }
                                setWizard(next)
                                setWizardKey((n) => n + 1)
                                if (saved !== j.id) setQuery({ job: j.id }, { resetPage: false })
                              }}
                            >
                              恢复查看
                            </Button>
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
</TableWrap>
            )}
          </Card>
        </div>
      ) : null}

      <MdDetailDrawer
        kind={detail ? detail.kind : tab}
        id={detail ? detail.id : ''}
        open={!!detail && detail.kind !== 'patents'}
        ctx={ctx}
        refreshKey={detailRefresh}
        onClose={() => setDetail(null)}
        onAction={(act, target) => setAction({ action: act, target, dlgKind: detail ? detail.kind : tab, dlgId: detail ? detail.id : '' })}
      />
      <PatentDrawer id={detail && detail.kind === 'patents' ? detail.id : ''} open={!!detail && detail.kind === 'patents'} ctx={ctx} onClose={() => setDetail(null)} />
      <MdActionModal
        action={action ? action.action : ''}
        target={action ? action.target : null}
        ctx={ctx}
        onClose={() => setAction(null)}
        onDone={() => {
          const act = action
          setAction(null)
          reloadAll()
          const detailId = act && (act.dlgId || (act.ref && act.ref.id))
          if (detailId) {
            setDetailRefresh((n) => n + 1)
            setDetail((d) => (d ? { ...d } : d))
          }
        }}
      />
      <ProductDraftModal
        open={productModal}
        ctx={ctx}
        onClose={() => setProductModal(false)}
        onDone={(res) => {
          setProductModal(false)
          reloadAll()
          if (res && res.id) setDetail({ kind: 'products', id: res.id })
        }}
      />
      <ImportWizard
        key={`wiz-${wizardKey}`}
        open={!!wizard}
        ctx={ctx}
        initialKind={wizard ? wizard.kind : tabConf.importKind}
        resumeJobId={wizard ? wizard.resumeJobId : ''}
        recentJobs={recentJobs}
        onClose={closeWizard}
        onJob={onJob}
        onComplete={onJobComplete}
      />
    </Fragment>
  )
}

export default MasterDataPage
