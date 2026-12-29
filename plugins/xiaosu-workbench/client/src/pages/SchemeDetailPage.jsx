// 方案详情：候选对比（覆盖矩阵/配方/工艺/证据）、评审门禁 G1/G2、证据抽屉、版本、HTML 报告预览与反馈分诊。
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { h, Fragment } from '../jsx.js'
import { api, apiUrl, errorMeta, errorText, genKey } from '../api.js'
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
  Progress,
  ReportPreview,
  Select,
  Skeleton,
  StatusBadge,
  Tabs,
  Textarea,
  cx,
} from '../ui.jsx'
import {
  EVIDENCE_LEVELS,
  FEEDBACK_CATEGORIES,
  FEEDBACK_LABELS,
  REQ_STATUS,
  SCHEME_STATUS,
  fmtCost,
  fmtDateTime,
  fmtRelative,
  useResource,
  valueLabel,
} from '../util.js'

const ROUTE_LABELS = { R1: 'R1 现有产品推荐', R2: 'R2 同基体优化', R3: 'R3 库外探索' }
const COV = {
  met: { label: '满足', tone: 'success' },
  not_met: { label: '未满足', tone: 'danger' },
  not_comparable: { label: '不可比', tone: 'warning' },
  unknown: { label: '未知', tone: 'neutral' },
  assumed: { label: '假设（不计作满足）', tone: 'warning' },
  not_applicable: { label: '不适用', tone: 'neutral' },
}
const CONF = {
  high: { label: '高', tone: 'success', pct: 88 },
  medium: { label: '中', tone: 'warning', pct: 62 },
  low: { label: '低', tone: 'danger', pct: 32 },
}

function confInfo(v) {
  if (v === null || v === undefined || v === '') return { label: '—', tone: 'neutral', pct: null }
  if (typeof v === 'number') {
    const pct = v <= 1 ? Math.round(v * 100) : Math.round(v)
    return { label: `${pct}%`, tone: pct >= 75 ? 'success' : pct >= 50 ? 'warning' : 'danger', pct }
  }
  const k = String(v).toLowerCase()
  return CONF[k] || { label: String(v), tone: 'neutral', pct: null }
}

function matchInfo(v) {
  const n = Number(v)
  if (v === null || v === undefined || v === '' || isNaN(n)) return { label: '—', pct: null, tone: '' }
  const pct = n <= 1 && n > 0 ? Math.round(n * 100) : Math.round(n)
  return { label: String(pct), pct, tone: pct >= 75 ? '' : pct >= 50 ? 'warning' : 'danger' }
}

function objText(v) {
  if (v === null || v === undefined || v === '') return ''
  if (typeof v === 'string' || typeof v === 'number' || typeof v === 'boolean') return String(v)
  if (Array.isArray(v)) return v.map(objText).filter(Boolean).join('；')
  const keys = ['text', 'label', 'name', 'title', 'description', 'note', 'summary', 'reason', 'statement', 'value', 'effect', 'risk', 'action', 'item', 'content']
  for (let i = 0; i < keys.length; i += 1) {
    const val = v[keys[i]]
    if (val !== undefined && val !== null && val !== '' && typeof val !== 'object') return `${keys[i] === 'text' || keys[i] === 'label' || keys[i] === 'title' || keys[i] === 'name' ? '' : ''}${String(val)}`
  }
  const parts = Object.keys(v)
    .filter((k) => v[k] !== null && v[k] !== undefined && v[k] !== '' && typeof v[k] !== 'object')
    .map((k) => `${k}: ${v[k]}`)
  return parts.length ? parts.join('；') : JSON.stringify(v)
}

function listText(arr) {
  if (!Array.isArray(arr)) return arr ? [objText(arr)] : []
  return arr.map((x) => objText(x)).filter(Boolean)
}

function gapText(g) {
  if (!g) return ''
  if (typeof g === 'string') return g
  return `${g.dimension || g.property_code || g.kind || '缺口'}：${g.reason || g.gap || g.message || objText(g)}`
}

function changeText(ch) {
  if (!ch) return ''
  if (typeof ch === 'string') return ch
  const dim = ch.dimension || ch.property || ch.property_code || ch.component || ch.component_name || ch.aspect || ch.label || ch.name || '变更'
  const from = ch.from !== undefined ? ch.from : ch.before
  const to = ch.to !== undefined ? ch.to : ch.after
  const bits = []
  if (from !== undefined || to !== undefined) bits.push(`${from !== undefined ? objText(from) : '—'} → ${to !== undefined ? objText(to) : '—'}`)
  const reason = ch.reason || ch.note || ch.description || ch.rationale || ch.mechanism
  if (reason) bits.push(objText(reason))
  return `${dim}${bits.length ? `：${bits.join('；')}` : ''}`
}

function costBasisText(basis) {
  if (!basis) return ''
  if (typeof basis === 'string') return basis
  const parts = []
  const map = {
    tax_included: '含税',
    includes_tax: '含税',
    includes_mold_amortization: '含模具摊销',
    includes_mold: '含模具摊销',
    scope: '口径',
    note: '说明',
    notes: '说明',
    assumptions: '假设',
  }
  Object.keys(basis).forEach((k) => {
    const v = basis[k]
    if (v === null || v === undefined || v === '' || Array.isArray(v) ? Array.isArray(v) && !v.length : false) return
    const label = map[k] || k
    if (typeof v === 'boolean') parts.push(`${label}：${v ? '是' : '否'}`)
    else parts.push(`${label}：${objText(v)}`)
  })
  return parts.join(' · ')
}

function evidenceLevel(level) {
  if (!level) return ''
  return EVIDENCE_LEVELS[level] ? `${level} · ${EVIDENCE_LEVELS[level]}` : String(level)
}

// 反馈中的结构化约束编辑：与后端受控物性字典（property_code/operator/value/unit/condition/priority）对齐。
// 仅当用户勾选“确认按新要求更新基线并重算”时，服务端才会新建基线并重算；否则只返回待确认与影响分析。
const FB_CONSTRAINT_SCHEMA = {
  notched_izod: {
    label: '缺口冲击强度', kind: 'numeric', unit: 'kJ/m²', operators: ['>=', '<=', 'range'],
    conditions: [{ key: 'temperature_c', label: '测试温度 (℃)', type: 'number', required: true, def: '23' }],
  },
  elongation_at_break: {
    label: '断裂标称应变', kind: 'numeric', unit: '%', operators: ['>=', '<=', 'range'],
    conditions: [{ key: 'temperature_c', label: '测试温度 (℃)', type: 'number', required: true, def: '23' }],
  },
  tensile_strength: {
    label: '拉伸强度', kind: 'numeric', unit: 'MPa', operators: ['>=', '<=', 'range'],
    conditions: [{ key: 'temperature_c', label: '测试温度 (℃)', type: 'number', required: true, def: '23' }],
  },
  hdt: {
    label: '热变形温度', kind: 'numeric', unit: '°C', operators: ['>=', '<=', 'range'],
    conditions: [{ key: 'load_mpa', label: '载荷 (MPa)', type: 'number', required: true, def: '1.8' }],
  },
  heat_aging_retention: {
    label: '热老化后性能保持率', kind: 'numeric', unit: '%', operators: ['>=', '<='],
    conditions: [
      { key: 'temperature_c', label: '老化温度 (℃)', type: 'number', required: true },
      { key: 'duration_h', label: '时长 (h)', type: 'number', required: true },
      { key: 'medium', label: '介质', type: 'text', required: true, def: '热空气' },
    ],
  },
  ul94: {
    label: 'UL 94 阻燃等级', kind: 'rating', unit: '等级', operators: ['eq'],
    ratings: ['HB', 'V-2', 'V-1', 'V-0', '5VB', '5VA'],
    conditions: [{ key: 'thickness_mm', label: '试样厚度 (mm)', type: 'number', required: true }],
  },
  cost: {
    label: '单件成本', kind: 'numeric', unit: 'CNY/piece', operators: ['<=', 'range'],
    conditions: [{ key: 'tax_included', label: '含税（true/false）', type: 'boolean', required: false, def: 'true' }],
  },
  density: { label: '密度', kind: 'numeric', unit: 'g/cm³', operators: ['<=', '>=', 'range'], conditions: [] },
  water_absorption: {
    label: '吸水率', kind: 'numeric', unit: '%', operators: ['<=', 'range'],
    conditions: [
      { key: 'temperature_c', label: '测试温度 (℃)', type: 'number', required: true, def: '23' },
      { key: 'duration_h', label: '时长 (h)', type: 'number', required: true, def: '24' },
    ],
  },
  compliance: { label: '法规/合规清单', kind: 'set', unit: '标准清单', operators: ['contains_all'], conditions: [], setHint: '多个标准用逗号分隔（如 RoHS, REACH, 无卤）' },
  process: { label: '适用工艺', kind: 'set', unit: '工艺枚举', operators: ['contains'], conditions: [], setHint: '多个工艺用逗号分隔（如 注塑）' },
  color: { label: '颜色/外观', kind: 'text', unit: '', operators: ['eq'], conditions: [] },
}
const PROPERTY_KEYS = Object.keys(FB_CONSTRAINT_SCHEMA)

function newConstraintRow(property = 'notched_izod') {
  const schema = FB_CONSTRAINT_SCHEMA[property] || FB_CONSTRAINT_SCHEMA.notched_izod
  const conditions = {}
  ;(schema.conditions || []).forEach((c) => {
    if (c.def !== undefined) conditions[c.key] = String(c.def)
  })
  return { property_code: property, operator: schema.operators[0], value: '', value2: '', conditions, priority: 'hard' }
}

function buildConstraintPayload(rows) {
  const errors = []
  const list = []
  ;(rows || []).forEach((row, idx) => {
    const schema = FB_CONSTRAINT_SCHEMA[row.property_code]
    if (!schema) {
      errors.push(`第 ${idx + 1} 条约束：未知的物性属性`)
      return
    }
    const prefix = `第 ${idx + 1} 条约束（${schema.label}）`
    if (!schema.operators.includes(row.operator)) {
      errors.push(`${prefix}：比较运算符不受支持`)
      return
    }
    const rawVal = String(row.value === undefined || row.value === null ? '' : row.value).trim()
    let value
    if (schema.kind === 'numeric') {
      if (!rawVal) {
        errors.push(`${prefix}：请填写目标值`)
        return
      }
      if (row.operator === 'range') {
        const raw2 = String(row.value2 === undefined || row.value2 === null ? '' : row.value2).trim()
        const a = Number(rawVal)
        const b = Number(raw2)
        if (!raw2 || isNaN(a) || isNaN(b)) {
          errors.push(`${prefix}：range 需要填写最小与最大两个数值`)
          return
        }
        if (a > b) {
          errors.push(`${prefix}：最小值不能大于最大值`)
          return
        }
        value = [a, b]
      } else {
        const n = Number(rawVal)
        if (isNaN(n)) {
          errors.push(`${prefix}：目标值必须为数值`)
          return
        }
        if (n < 0) {
          errors.push(`${prefix}：目标值不能为负`)
          return
        }
        value = n
      }
    } else if (schema.kind === 'rating') {
      if (!rawVal || !schema.ratings.includes(rawVal)) {
        errors.push(`${prefix}：请选择受控等级（${schema.ratings.join(' / ')}）`)
        return
      }
      value = rawVal
    } else if (schema.kind === 'set') {
      const items = rawVal.split(/[,，、;；\s]+/).map((x) => x.trim()).filter(Boolean)
      if (!items.length) {
        errors.push(`${prefix}：请填写至少一个值`)
        return
      }
      value = items
    } else {
      if (!rawVal) {
        errors.push(`${prefix}：请填写目标值`)
        return
      }
      value = rawVal
    }
    const condition = {}
    let condOk = true
    ;(schema.conditions || []).forEach((c) => {
      const raw = row.conditions && row.conditions[c.key] !== undefined ? String(row.conditions[c.key]).trim() : ''
      if (!raw) {
        if (c.required) {
          errors.push(`${prefix}：缺少必需测试条件「${c.label}」`)
          condOk = false
        }
        return
      }
      if (c.type === 'number') {
        const n = Number(raw)
        if (isNaN(n)) {
          errors.push(`${prefix}：条件「${c.label}」必须为数值`)
          condOk = false
          return
        }
        condition[c.key] = n
      } else if (c.type === 'boolean') {
        condition[c.key] = /^(true|1|yes|是)$/i.test(raw)
      } else {
        condition[c.key] = raw
      }
    })
    if (!condOk) return
    list.push({
      property_code: row.property_code,
      operator: row.operator,
      value,
      unit: schema.unit || '',
      condition,
      priority: row.priority || 'hard',
      is_gate: row.property_code === 'compliance' || row.property_code === 'process',
      status: 'confirmed',
    })
  })
  return { list, errors }
}

function ConstraintRowEditor({ row, index, disabled, onChange, onRemove, canRemove }) {
  const schema = FB_CONSTRAINT_SCHEMA[row.property_code] || FB_CONSTRAINT_SCHEMA.notched_izod
  const setCond = (key, val) => onChange({ ...row, conditions: { ...(row.conditions || {}), [key]: val } })
  const changeProperty = (code) => {
    const next = newConstraintRow(code)
    onChange({ ...next, priority: row.priority || 'hard' })
  }
  return (
    <div className="xs-settings-card" style={{ padding: 'var(--xs-spacing-12)' }}>
      <div className="xs-row xs-row--between" style={{ marginBottom: 8 }}>
        <span className="xs-strong xs-small">约束 {index + 1}</span>
        <Button size="sm" variant="ghost" icon="trash" disabled={disabled || !canRemove} onClick={onRemove}>
          移除
        </Button>
      </div>
      <div className="xs-form-grid">
        <Field label="物性属性" htmlFor={`xs-fbc-prop-${index}`} className="xs-field--full">
          <Select id={`xs-fbc-prop-${index}`} value={row.property_code} disabled={disabled} onChange={(e) => changeProperty(e.target.value)}>
            {PROPERTY_KEYS.map((k) => (
              <option key={k} value={k}>
                {FB_CONSTRAINT_SCHEMA[k].label}（{k}）
              </option>
            ))}
          </Select>
        </Field>
        <Field label="比较运算符" htmlFor={`xs-fbc-op-${index}`}>
          <Select id={`xs-fbc-op-${index}`} value={row.operator} disabled={disabled} onChange={(e) => onChange({ ...row, operator: e.target.value, value2: '' })}>
            {schema.operators.map((op) => (
              <option key={op} value={op}>
                {op}{op === 'range' ? '（区间）' : ''}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="优先级" htmlFor={`xs-fbc-pri-${index}`} hint="hard 为硬约束（参与淘汰）；target/preference 为软目标">
          <Select id={`xs-fbc-pri-${index}`} value={row.priority} disabled={disabled} onChange={(e) => onChange({ ...row, priority: e.target.value })}>
            <option value="hard">hard · 硬约束</option>
            <option value="target">target · 目标</option>
            <option value="preference">preference · 偏好</option>
          </Select>
        </Field>
        {schema.kind === 'rating' ? (
          <Field label="目标等级" htmlFor={`xs-fbc-val-${index}`} required>
            <Select id={`xs-fbc-val-${index}`} value={row.value || ''} disabled={disabled} onChange={(e) => onChange({ ...row, value: e.target.value })}>
              <option value="">请选择受控等级…</option>
              {schema.ratings.map((r) => (
                <option key={r} value={r}>
                  {r}
                </option>
              ))}
            </Select>
          </Field>
        ) : schema.kind === 'set' ? (
          <Field label="目标值（多个用逗号分隔）" htmlFor={`xs-fbc-val-${index}`} required hint={schema.setHint}>
            <Input id={`xs-fbc-val-${index}`} value={row.value || ''} disabled={disabled} onChange={(e) => onChange({ ...row, value: e.target.value })} placeholder={schema.setHint} />
          </Field>
        ) : (
          <Fragment>
            <Field label={`目标值${schema.unit ? `（${schema.unit}）` : ''}`} htmlFor={`xs-fbc-val-${index}`} required>
              <Input id={`xs-fbc-val-${index}`} type={schema.kind === 'numeric' ? 'number' : 'text'} step="any" value={row.value || ''} disabled={disabled} onChange={(e) => onChange({ ...row, value: e.target.value })} placeholder={schema.kind === 'numeric' ? '例如 8' : '例如 白色'} />
            </Field>
            {row.operator === 'range' ? (
              <Field label={`最大目标值${schema.unit ? `（${schema.unit}）` : ''}`} htmlFor={`xs-fbc-val2-${index}`} required>
                <Input id={`xs-fbc-val2-${index}`} type={schema.kind === 'numeric' ? 'number' : 'text'} step="any" value={row.value2 || ''} disabled={disabled} onChange={(e) => onChange({ ...row, value2: e.target.value })} />
              </Field>
            ) : null}
          </Fragment>
        )}
        {(schema.conditions || []).map((c) => (
          <Field key={c.key} label={`${c.label}${c.required ? '' : '（可选）'}`} htmlFor={`xs-fbc-cond-${index}-${c.key}`} required={c.required}>
            <Input
              id={`xs-fbc-cond-${index}-${c.key}`}
              type={c.type === 'number' ? 'number' : 'text'}
              step="any"
              value={(row.conditions && row.conditions[c.key]) || ''}
              disabled={disabled}
              onChange={(e) => setCond(c.key, e.target.value)}
              placeholder={c.type === 'boolean' ? 'true / false' : c.label}
            />
          </Field>
        ))}
      </div>
      {schema.kind === 'numeric' || schema.kind === 'rating' ? (
        <div className="xs-small xs-muted">单位：{schema.unit || '—'}；条件必须与结果一起给出（如阻燃必须带试样厚度，热老化必须带温度/时长/介质）。</div>
      ) : null}
    </div>
  )
}

// ---------------- 候选卡 ----------------

function EvidenceRows({ evidence, onEvidence }) {
  const list = Array.isArray(evidence) ? evidence : []
  if (!list.length) return <div className="xs-small xs-muted">该候选暂无证据引用；无引用的定量主张不作为已证实结论。</div>
  return (
    <div className="xs-evidence-list">
      {list.map((e, i) => (
        <button type="button" className="xs-evidence" key={e.id || i} onClick={() => onEvidence && onEvidence(e)} aria-label={`查看证据 ${e.asset ? e.asset.title : e.claim || i + 1}`}>
          <span className="xs-tag">{e.evidence_level || '—'}</span>
          <span className="xs-evidence__body">
            <span className="xs-evidence__title">{e.asset ? e.asset.title : e.claim || '证据引用'}</span>
            <span className="xs-evidence__meta">
              {e.locator ? `定位 ${e.locator}` : ''}
              {e.asset && e.asset.version_no ? ` · 资产 v${e.asset.version_no}` : ''}
              {e.asset_version ? ` · 引用版本 ${e.asset_version}` : ''}
              {e.confidence !== undefined && e.confidence !== null ? ` · 置信 ${e.confidence}` : ''}
              {' · '}点击查看快照 <Icon name="chevronRight" size={12} />
            </span>
            {e.quote ? <span className="xs-evidence__quote">{String(e.quote).slice(0, 180)}{String(e.quote).length > 180 ? '…' : ''}</span> : null}
          </span>
        </button>
      ))}
    </div>
  )
}

function CandidateCard({ c, index, onEvidence, defaultOpen = false }) {
  const route = c.route_code || c.route || ''
  const m = matchInfo(c.match_score)
  const conf = confInfo(c.confidence)
  const gaps = c.key_gaps || []
  const cost = c.cost || {}
  const costRange = fmtCost(
    cost.min !== undefined ? cost.min : c.cost_min,
    cost.max !== undefined ? cost.max : c.cost_max,
    cost.currency || c.cost_currency || 'CNY',
  )
  const basis = costBasisText(cost.basis)
  const formula = c.formula || null
  const comps = (formula && (formula.components || [])) || []
  const pw = (c.process_window && c.process_window.rows) || []
  const product = c.product || null
  const coverage = c.coverage_matrix || []
  const changes = c.changes || []
  const expected = listText(c.expected_effects)
  const risks = listText(c.risks)
  const validation = listText(c.validation_plan)
  const unchanged = listText(c.unchanged_constraints)
  const evCount = (c.evidence || []).length
  let totalPct = formula && formula.total_pct !== undefined && formula.total_pct !== null ? Number(formula.total_pct) : null
  if (totalPct === null && comps.length) {
    const sum = comps.reduce((acc, x) => acc + (Number(x.mass_pct) || 0), 0)
    totalPct = sum
  }
  const totalOk = totalPct === null ? null : Math.abs(totalPct - 100) <= 0.1001
  const validationNote =
    c.validation_status === 'existing_product'
      ? '现有产品直推（不生成新配方）'
      : c.validation_status === 'exploratory'
        ? '探索性线索（需试验验证，不可直接量产）'
        : c.validation_status === 'draft_pending_trial'
          ? '配方草案（需试模/试验验证）'
          : ''

  return (
    <article className={cx('xs-candidate', c.is_primary || index === 0 ? 'xs-candidate--selected' : '')} aria-label={`候选 ${c.rank_no || index + 1}：${c.title || '未命名候选'}`}>
      <div className="xs-candidate__head">
        <div className="xs-grow">
          <div className="xs-candidate__rank">
            <Badge tone={c.is_primary || index === 0 ? 'accent' : 'neutral'}>#{c.rank_no || index + 1}{c.is_primary || index === 0 ? ' 推荐' : ' 备选'}</Badge>
            {route ? <Badge tone="info">{ROUTE_LABELS[route] || route}</Badge> : null}
            {validationNote ? <Badge tone="neutral">{validationNote}</Badge> : null}
            {c.formula_status === 'draft' ? <Badge tone="warning">配方草稿</Badge> : null}
            {c.product && c.product.grade_code ? <span className="xs-tag xs-mono">{c.product.grade_code}</span> : null}
          </div>
          <h3 className="xs-candidate__title">{c.title || c.summary || '未命名候选'}</h3>
          {c.summary ? <p className="xs-candidate__sub">{c.summary}</p> : null}
        </div>
        <div style={{ textAlign: 'right', flex: '0 0 auto' }}>
          <div className="xs-small xs-muted">匹配度（加权覆盖率）</div>
          <div style={{ display: 'flex', alignItems: 'baseline', gap: 4, justifyContent: 'flex-end' }}>
            <span className="xs-mono" style={{ fontSize: 24, fontWeight: 700, lineHeight: '32px' }}>{m.label}</span>
            {m.pct !== null ? <span className="xs-small xs-muted">/ 100</span> : null}
          </div>
          {m.pct !== null ? (
            <div className={`xs-match-bar ${m.tone ? `xs-match-bar--${m.tone}` : ''}`} aria-hidden="true">
              <span style={{ width: `${Math.max(0, Math.min(100, m.pct))}%` }} />
            </div>
          ) : null}
        </div>
      </div>

      <div className="xs-candidate__scores">
        <div className="xs-score">
          <div className="xs-score__label">匹配度（非成功率）</div>
          <div className="xs-score__value">{m.label}{m.pct !== null ? <span className="xs-small xs-muted"> /100</span> : null}</div>
          <div className="xs-score__bar" aria-hidden="true">
            <span style={{ width: `${Math.max(0, Math.min(100, m.pct || 0))}%` }} />
          </div>
        </div>
        <div className={`xs-score ${conf.tone === 'warning' ? 'xs-score--warning' : conf.tone === 'danger' ? 'xs-score--danger' : ''}`}>
          <div className="xs-score__label">可信度（证据强度）</div>
          <div className="xs-score__value">{conf.label}</div>
          {conf.pct !== null ? (
            <div className="xs-score__bar" aria-hidden="true">
              <span style={{ width: `${conf.pct}%` }} />
            </div>
          ) : null}
        </div>
        <div className={`xs-score ${(c.gap_count || 0) > 0 ? 'xs-score--warning' : ''}`}>
          <div className="xs-score__label">关键缺口 / 证据</div>
          <div className="xs-score__value">
            {c.gap_count !== undefined && c.gap_count !== null ? c.gap_count : gaps.length} <span className="xs-small xs-muted">项缺口 · {evCount} 条证据</span>
          </div>
        </div>
      </div>

      <div className="xs-candidate__facts">
        <span>
          <Icon name="chart" size={13} /> 成本区间（非报价）：<strong className="xs-mono">{costRange}</strong>
        </span>
        {basis ? <span className="xs-small xs-muted">口径：{basis}</span> : null}
      </div>

      {gaps.length ? (
        <div className="xs-candidate__tags" aria-label="关键缺口">
          {gaps.slice(0, 6).map((g, i) => (
            <span className={`xs-tag ${g.severity === 'high' ? 'xs-tag--danger' : g.severity === 'medium' ? 'xs-tag--warning' : ''}`} key={i} title={gapText(g)}>
              <Icon name="alert" size={11} /> {String(gpShort(g)).slice(0, 48)}{String(gpShort(g)).length > 48 ? '…' : ''}
            </span>
          ))}
          {gaps.length > 6 ? <span className="xs-small xs-muted">等 {gaps.length} 项</span> : null}
        </div>
      ) : (
        <div className="xs-candidate__tags">
          <Badge tone="success" icon="check">未列出关键缺口</Badge>
        </div>
      )}

      {c.reasoning_summary ? (
        <div className="xs-small xs-muted" style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>
          {c.reasoning_summary}
        </div>
      ) : null}

      <details className="xs-candidate__details" open={defaultOpen}>
        <summary>展开详细评估：覆盖矩阵、变更与机制、配方/工艺、证据</summary>
        <div className="xs-subsection">
          <div className="xs-subsection__title">约束覆盖矩阵（{coverage.length}）</div>
          {coverage.length ? (
            <div className="xs-matrix-wrap">
              <table className="xs-table">
                <thead>
                  <tr>
                    <th scope="col">约束</th>
                    <th scope="col">要求</th>
                    <th scope="col">候选值</th>
                    <th scope="col">状态</th>
                    <th scope="col">说明</th>
                  </tr>
                </thead>
                <tbody>
                  {coverage.map((r, i) => {
                    const st = COV[r.status] || { label: r.status || '—', tone: 'neutral' }
                    return (
                      <tr key={r.constraint_id || i}>
                        <td>
                          <div className="xs-strong">{r.dimension || r.label || r.property_code || '约束'}</div>
                          <div className="xs-small xs-muted">{r.priority === 'hard' ? '硬约束' : r.priority === 'target' ? '目标' : r.priority === 'preference' ? '偏好' : r.priority || ''}{r.is_gate ? ' · 门槛' : ''}{r.test_standard ? ` · ${r.test_standard}` : ''}</div>
                        </td>
                        <td>{r.target_display || valueLabel(r.value)}</td>
                        <td>
                          {r.product_value !== null && r.product_value !== undefined && r.product_value !== '' ? `${valueLabel(r.product_value)} ${r.product_unit || ''}` : '—'}
                          {r.projected ? <div className="xs-small xs-muted">预测值</div> : null}
                        </td>
                        <td>
                          <Badge tone={st.tone}>{st.label}</Badge>
                        </td>
                        <td style={{ minWidth: 160 }}>
                          <div className="xs-small">{r.gap || r.reason || r.note || '—'}</div>
                          {r.condition_diff ? <div className="xs-small xs-muted">条件差异：{r.condition_diff}</div> : null}
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="xs-small xs-muted">暂无覆盖矩阵数据；请以证据与验证计划为准。</div>
          )}
        </div>

        {changes.length ? (
          <div className="xs-subsection">
            <div className="xs-subsection__title">变更与机制</div>
            <ul className="xs-profile__list">
              {changes.map((ch, i) => (
                <li key={i}>
                  <Icon name="arrowRight" size={13} />
                  <span>{changeText(ch)}</span>
                </li>
              ))}
            </ul>
          </div>
        ) : null}
        {c.mechanism && (typeof c.mechanism === 'string' || Object.keys(c.mechanism || {}).length) ? (
          <div className="xs-subsection">
            <div className="xs-subsection__title">机理说明</div>
            <p className="xs-small" style={{ overflowWrap: 'anywhere', whiteSpace: 'pre-wrap' }}>{typeof c.mechanism === 'string' ? c.mechanism : listText([c.mechanism]).join('；') || objText(c.mechanism)}</p>
          </div>
        ) : null}
        {unchanged.length ? (
          <div className="xs-subsection">
            <div className="xs-subsection__title">保持不变的约束/基体</div>
            <ul className="xs-profile__list">
              {unchanged.map((x, i) => (
                <li key={i}>
                  <Icon name="check" size={13} />
                  <span>{x}</span>
                </li>
              ))}
            </ul>
            {route === 'R2' ? <div className="xs-small xs-muted">R2 候选保持基体聚合物不变；同功能助剂替换记录在变更中。</div> : null}
          </div>
        ) : null}
        {expected.length ? (
          <div className="xs-subsection">
            <div className="xs-subsection__title">预期效果</div>
            <ul className="xs-profile__list">
              {expected.map((x, i) => (
                <li key={i}>
                  <Icon name="arrowRight" size={13} />
                  <span>{x}</span>
                </li>
              ))}
            </ul>
          </div>
        ) : null}
        {risks.length ? (
          <div className="xs-subsection">
            <div className="xs-subsection__title">风险</div>
            <ul className="xs-profile__list">
              {risks.map((x, i) => (
                <li key={i}>
                  <Icon name="alert" size={13} />
                  <span>{x}</span>
                </li>
              ))}
            </ul>
          </div>
        ) : null}
        {validation.length ? (
          <div className="xs-subsection">
            <div className="xs-subsection__title">验证计划</div>
            <ol className="xs-help-list" style={{ listStyle: 'decimal', paddingLeft: 18 }}>
              {validation.map((x, i) => (
                <li key={i}>{x}</li>
              ))}
            </ol>
          </div>
        ) : null}

        <div className="xs-subsection">
          <div className="xs-subsection__title">
            <Icon name="layers" size={14} /> 配方骨架（质量分数）
            {formula ? <span className="xs-tag xs-mono">{formula.formula_code || '配方'}{formula.version_no ? ` · v${formula.version_no}` : ''}</span> : null}
            {formula && formula.status ? <span className="xs-tag">{formula.status}</span> : null}
            {totalPct !== null ? <Badge tone={totalOk ? 'success' : 'danger'}>合计 {Number(totalPct).toFixed(3)}%</Badge> : null}
          </div>
          {comps.length ? (
            <div className="xs-matrix-wrap">
              <table className="xs-table">
                <thead>
                  <tr>
                    <th scope="col">组分</th>
                    <th scope="col">角色</th>
                    <th scope="col" className="xs-table__num">质量分数 %</th>
                    <th scope="col">证据</th>
                    <th scope="col" className="xs-table__num">单位成本</th>
                  </tr>
                </thead>
                <tbody>
                  {comps.map((comp, i) => {
                    const masked = comp.mass_pct === null || comp.mass_pct === undefined
                    return (
                      <tr key={comp.id || i}>
                        <td>
                          <div className="xs-strong">{comp.component_name || comp.component_code || '组分'}</div>
                          <div className="xs-small xs-muted xs-mono">{comp.component_code || ''}{comp.add_stage ? ` · ${comp.add_stage}` : ''}</div>
                        </td>
                        <td>{comp.role || '—'}</td>
                        <td className="xs-table__num">{masked ? <span className="xs-mask">•••</span> : `${valueLabel(comp.mass_pct)}`}</td>
                        <td>
                          <span className="xs-small">{comp.evidence_asset_id ? `资产 ${comp.evidence_asset_id}` : comp.source || '—'}</span>
                        </td>
                        <td className="xs-table__num">{comp.unit_cost_per_kg !== null && comp.unit_cost_per_kg !== undefined ? `${valueLabel(comp.unit_cost_per_kg)} ${comp.price_currency || ''}` : '—'}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="xs-small xs-muted">{route === 'R1' ? 'R1 现有产品直推：不改配方、不生成新配比。' : '尚未返回配方组分；R3 不生成精确配比，R2 草案需工程复核。'}</div>
          )}
          {comps.some((x) => x.mass_pct === null || x.mass_pct === undefined) ? (
            <div className="xs-small xs-muted" style={{ marginTop: 4 }}>
              “•••”表示当前账号无该组分比例的字段级访问权限或数据被掩码；掩码值不参与合计判断，请以服务端口径为准。
            </div>
          ) : null}
          {formula && totalPct !== null && !totalOk ? (
            <div style={{ marginTop: 6 }}>
              <Notice tone="danger">质量分数合计为 {Number(totalPct).toFixed(3)}%，偏离 100%（容差 ±0.1 个百分点）；该配方不可直接用于生产，需复核。</Notice>
            </div>
          ) : null}
          {formula && formula.purpose ? <div className="xs-small xs-muted" style={{ marginTop: 4 }}>用途：{formula.purpose}</div> : null}
        </div>

        <div className="xs-subsection">
          <div className="xs-subsection__title">
            <Icon name="clock" size={14} /> 工艺窗口
            {c.process_window && c.process_window.window_group_id ? <span className="xs-tag xs-mono">{c.process_window.window_group_id}</span> : null}
            {c.process_window && c.process_window.status ? <span className="xs-tag">{c.process_window.status}</span> : null}
          </div>
          {pw.length ? (
            <div className="xs-matrix-wrap">
              <table className="xs-table">
                <thead>
                  <tr>
                    <th scope="col">阶段</th>
                    <th scope="col">参数</th>
                    <th scope="col" className="xs-table__num">最小</th>
                    <th scope="col" className="xs-table__num">典型</th>
                    <th scope="col" className="xs-table__num">最大</th>
                    <th scope="col">单位</th>
                    <th scope="col">条件 / 风险</th>
                  </tr>
                </thead>
                <tbody>
                  {pw.map((r, i) => (
                    <tr key={r.id || i}>
                      <td>{r.stage || '—'}</td>
                      <td>
                        <div className="xs-strong">{r.param_name || r.param_code || '参数'}</div>
                        <div className="xs-small xs-muted xs-mono">{r.param_code || ''}</div>
                      </td>
                      <td className="xs-table__num">{r.min_val !== null && r.min_val !== undefined ? valueLabel(r.min_val) : '—'}</td>
                      <td className="xs-table__num">{r.typ_val !== null && r.typ_val !== undefined ? valueLabel(r.typ_val) : '—'}</td>
                      <td className="xs-table__num">{r.max_val !== null && r.max_val !== undefined ? valueLabel(r.max_val) : '—'}</td>
                      <td>{r.unit || '—'}</td>
                      <td>
                        <div className="xs-small">{r.risk_notes || r.condition && typeof r.condition === 'object' ? objText(r.condition) : r.condition || '—'}</div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="xs-small xs-muted">{route === 'R1' ? 'R1 现有产品直推：不改工艺；按产品 TDS 推荐工艺执行。' : '尚未返回工艺窗口；需工艺工程师确认后使用。'}</div>
          )}
        </div>

        {product ? (
          <div className="xs-subsection">
            <div className="xs-subsection__title">
              <Icon name="database" size={14} /> 现有产品信息
            </div>
            <DetailList
              columns={3}
              items={[
                { label: '牌号', value: product.grade_code },
                { label: '名称', value: product.name },
                { label: '供应商', value: product.supplier },
                { label: '类别', value: product.material_category || product.polymer_code },
                { label: '颜色', value: product.color },
                { label: '状态 / 版本', value: `${product.status || '—'}${product.version_no ? ` · v${product.version_no}` : ''}` },
                { label: '应用', value: valueLabel(product.application_tags) },
                { label: '工艺', value: valueLabel(product.process_methods) },
                { label: '合规', value: valueLabel(product.compliance) },
                { label: '成本区间', value: fmtCost(product.cost_min, product.cost_max, product.cost_currency), wide: true },
              ]}
            />
          </div>
        ) : null}

        <div className="xs-subsection">
          <div className="xs-subsection__title">
            <Icon name="link" size={14} /> 证据与引用（{evCount}）
          </div>
          <EvidenceRows evidence={c.evidence} onEvidence={onEvidence} />
        </div>

        {(c.score_basis || (c.confidence_reasons || []).length) ? (
          <div className="xs-subsection">
            <div className="xs-subsection__title">评分口径与可信度依据</div>
            {c.score_basis ? <div className="xs-small xs-muted">评分口径：{c.score_basis}</div> : null}
            {(c.confidence_reasons || []).length ? (
              <ul className="xs-profile__list" style={{ marginTop: 4 }}>
                {c.confidence_reasons.map((x, i) => (
                  <li key={i}>
                    <Icon name="info" size={13} />
                    <span>{objText(x)}</span>
                  </li>
                ))}
              </ul>
            ) : null}
          </div>
        ) : null}
      </details>
    </article>
  )
}

function gpShort(g) {
  if (!g) return ''
  if (typeof g === 'string') return g
  return `${g.dimension || g.property_code || g.kind || '缺口'}：${g.reason || g.gap || g.message || ''}`
}

// ---------------- 证据抽屉 ----------------

function EvidenceDrawer({ evidence, onClose }) {
  const e = evidence || {}
  const asset = e.asset || {}
  const viewUrl = e.view_url ? apiUrl(e.view_url) : ''
  const srcUrl = e.url && /^https?:\/\//i.test(String(e.url)) ? String(e.url) : ''
  return (
    <Drawer
      open={!!evidence}
      title={asset.title || e.claim || '证据引用'}
      subtitle={`${asset.asset_type_label || asset.asset_type || '证据'} · 证据等级 ${e.evidence_level || '—'}`}
      size="md"
      icon="link"
      onClose={onClose}
      footer={
        <Fragment>
          {viewUrl ? (
            <Button variant="primary" icon="external" onClick={() => window.open(viewUrl, '_blank', 'noopener,noreferrer')}>
              打开证据页
            </Button>
          ) : null}
          {srcUrl ? (
            <Button icon="link" onClick={() => window.open(srcUrl, '_blank', 'noopener,noreferrer')}>
              打开来源链接
            </Button>
          ) : null}
          <Button onClick={onClose}>关闭</Button>
        </Fragment>
      }
    >
      {!evidence ? null : (
        <div className="xs-stack xs-stack--sm">
          <Notice tone="info" title="引用快照说明">
            证据引用固定在方案版本上（引用版本与快照哈希不随知识资产新版本变化）。若外部来源不可达，仍展示本地快照片段并标注“需复核”；证据不可达不代表其为真。
          </Notice>
          <div>
            <div className="xs-subsection__title">关键主张</div>
            <p style={{ overflowWrap: 'anywhere' }}>{e.claim || '—'}</p>
          </div>
          <div>
            <div className="xs-subsection__title">原文快照片段</div>
            <div className="xs-evidence__quote" style={{ fontSize: 14, lineHeight: '22px', paddingLeft: 12 }}>
              {e.quote || '（无快照片段；请打开证据页查看）'}
            </div>
          </div>
          <DetailList
            columns={2}
            items={[
              { label: '证据等级', value: e.evidence_level ? `${e.evidence_level} · ${EVIDENCE_LEVELS[e.evidence_level] || ''}` : '—' },
              { label: '置信度', value: valueLabel(e.confidence) },
              { label: '知识资产', value: asset.title || asset.asset_key || '—' },
              { label: '资产类型', value: asset.asset_type_label || asset.asset_type || '—' },
              { label: '引用资产版本', value: e.asset_version !== undefined && e.asset_version !== null ? String(e.asset_version) : asset.version_no ? String(asset.version_no) : '—' },
              { label: '当前资产状态', value: asset.status || '—' },
              { label: '定位（locator）', value: e.locator || '—' },
              { label: '许可', value: asset.license || '—' },
              { label: '抓取时间', value: fmtDateTime(e.captured_at) },
              { label: '快照哈希', value: e.quote_hash || '—' },
              { label: '来源 URL', value: srcUrl || e.url || '—', wide: true },
            ]}
          />
          {e.url && !srcUrl ? (
            <Notice tone="warning" title="来源链接不可点击">
              来源地址未通过协议白名单或不可达；已展示本地快照片段，请人工复核。不会生成可点击的非白名单链接。
            </Notice>
          ) : null}
          {!viewUrl ? <div className="xs-small xs-muted">该引用未返回受控证据页地址；可回到知识库查看对应资产（如可见）。</div> : null}
        </div>
      )}
    </Drawer>
  )
}

// ---------------- 门禁与反馈弹窗 ----------------

function GateModal({ gate, decision, scheme, onClose, onDone }) {
  const [comment, setComment] = useState('')
  const [selected, setSelected] = useState([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const isReject = decision === 'rejected'
  const isG1Approve = gate === 'G1' && decision === 'approved'
  const candidates = (scheme && scheme.candidates) || []
  useEffect(() => {
    if (gate) {
      setComment('')
      setSelected(isG1Approve ? candidates.filter((c) => c.is_primary).map((c) => c.id) : [])
      setError(null)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [gate, decision])
  const submit = async () => {
    if (!gate || busy) return
    if (isReject && !comment.trim()) {
      setError({ _local: true, message: `退回时必须填写${gate === 'G1' ? '退回原因/评审意见' : '复核意见'}` })
      return
    }
    setBusy(true)
    setError(null)
    try {
      const body = { decision, comment: comment.trim() }
      if (gate === 'G1' && decision === 'approved') body.selected_candidates = selected
      const res = gate === 'G1' ? await api.g1(scheme.id, body) : await api.g2(scheme.id, body)
      onDone(res || {})
    } catch (e) {
      setError(e)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal
      open={!!gate}
      title={gate === 'G1' ? `G1 方向确认 · ${isReject ? '退回' : '通过'}` : `G2 工程复核 · ${isReject ? '退回' : '通过并封存'}`}
      subtitle={
        gate === 'G1'
          ? 'G1 确认推荐方向与候选范围（材料/工艺工程师或管理员）。'
          : 'G2 工程复核通过后将封存方案并生成封存版报告（工艺/质量或管理员）；封存正文不可改。'
      }
      size="wide"
      icon="shield"
      onClose={onClose}
      footer={
        <Fragment>
          <Button onClick={onClose} disabled={busy}>
            取消
          </Button>
          <Button variant={isReject ? 'danger' : 'primary'} loading={busy} onClick={submit} icon={isReject ? 'xCircle' : 'check'}>
            {gate === 'G1' ? (isReject ? '确认退回' : '通过 G1') : isReject ? '确认退回' : '通过 G2 并封存'}
          </Button>
        </Fragment>
      }
    >
      <div className="xs-stack xs-stack--sm">
        {isG1Approve && candidates.length ? (
          <div>
            <div className="xs-subsection__title">限定通过范围（可选）</div>
            <div className="xs-col xs-col--tight">
              {candidates.map((c) => {
                const checked = selected.includes(c.id)
                return (
                  <label className="xs-check" key={c.id}>
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={(e) => setSelected((prev) => (e.target.checked ? [...prev, c.id] : prev.filter((x) => x !== c.id)))}
                    />
                    <span className="xs-check__label">
                      #{c.rank_no || '?'} {c.title || '候选'}
                      <span className="xs-check__hint">{ROUTE_LABELS[c.route_code] || c.route_code || ''} · 匹配度 {matchInfo(c.match_score).label}</span>
                    </span>
                  </label>
                )
              })}
            </div>
            <div className="xs-small xs-muted" style={{ marginTop: 4 }}>不勾选表示批准全部候选方向；勾选后仅通过的候选纳入后续 G2 范围。</div>
          </div>
        ) : null}
        <Field
          label={isReject ? (gate === 'G1' ? '退回原因 / 评审意见' : '退回原因 / 复核意见') : '评审意见（可选）'}
          htmlFor="xs-gate-comment"
          required={isReject}
          error={error && error._local ? error.message : ''}
          hint={isReject ? '退回原因必填；将写入审批记录、需求阻塞说明与审计，旧版本保留。' : gate === 'G1' ? '通过后方案进入待 G2 工程复核；不会自动封存。' : '通过后立即封存并生成封存版报告，旧草案保留。'}
        >
          <Textarea id="xs-gate-comment" rows={4} value={comment} onChange={(e) => { setComment(e.target.value); setError(null) }} placeholder={isReject ? '请说明需要调整/补充的内容与验证要求…' : '可填写关注点、限制条件与后续验证要求…'} autoFocus data-autofocus="true" />
        </Field>
        {error && !error._local ? (
          <Notice tone="danger" title="操作失败">
            {errorText(error)}
            {errorMeta(error) ? <div className="xs-small xs-mono">{errorMeta(error)}</div> : null}
          </Notice>
        ) : null}
        <Notice tone="info">
          {gate === 'G1'
            ? 'G1/G2 均由服务端状态机校验；无对应角色权限时按钮不可用，不能由 Agent 或前端代替批准。'
            : 'G2 通过要求 G1 已批准且基线一致；不满足时服务端会拒绝并说明原因，旧版本不受影响。'}
        </Notice>
      </div>
    </Modal>
  )
}

// ---------------- 主页面 ----------------

export function SchemeDetailPage({ ctx, requirementId, schemeKey }) {
  const reqRes = useResource(() => api.requirement(requirementId), [requirementId, ctx.pageNonce])
  const resolvedId = useMemo(() => {
    const schemes = (reqRes.data && reqRes.data.schemes) || []
    const k = String(schemeKey || '')
    const direct = schemes.find((s) => s.id === k)
    if (direct) return direct.id
    const norm = k.replace(/^[vV]/, '').toLowerCase()
    const byVer = schemes.find((s) => String(s.version_no) === norm || String(s.version_label || '').toLowerCase() === k.toLowerCase())
    if (byVer) return byVer.id
    if (reqRes.loading && !reqRes.data) return ''
    return k
  }, [reqRes.data, reqRes.loading, schemeKey])
  const schemeRes = useResource(() => (resolvedId ? api.scheme(resolvedId) : Promise.resolve(null)), [resolvedId, ctx.pageNonce])
  const data = schemeRes.data && schemeRes.data.scheme ? schemeRes.data.scheme : schemeRes.data
  const [tab, setTab] = useState(() => (['overview', 'evidence', 'versions', 'report', 'feedback'].includes(ctx.route.query.tab) ? ctx.route.query.tab : 'overview'))
  const [evidence, setEvidence] = useState(null)
  const [gate, setGate] = useState(null) // {gate, decision}
  const [repStamp, setRepStamp] = useState(() => Date.now())
  const [annotText, setAnnotText] = useState('')
  const [annotAnchor, setAnnotAnchor] = useState('')
  const [annotBusy, setAnnotBusy] = useState(false)
  const [annotError, setAnnotError] = useState(null)
  const annotRef = useRef(null)
  // 反馈
  const [fb, setFb] = useState({ rating: 0, category: '', comment: '', candidate_id: '', trial_result: '', new_requirement: '', confirm_update: false, constraints: [newConstraintRow()] })
  const [fbBusy, setFbBusy] = useState(false)
  const [fbError, setFbError] = useState(null)
  const [fbResult, setFbResult] = useState(null)

  const reloadAll = useCallback(() => {
    schemeRes.reload()
    reqRes.reload()
  }, [schemeRes, reqRes])

  useEffect(() => {
    if (ctx.route.query.tab && ['overview', 'evidence', 'versions', 'report', 'feedback'].includes(ctx.route.query.tab)) setTab(ctx.route.query.tab)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  if (reqRes.error && !reqRes.data && !schemeRes.data && !schemeRes.loading) {
    return (
      <div className="xs-stack">
        <PageHeader eyebrow="需求及方案" title="方案详情" back={{ label: '返回需求', onClick: () => navigateBack(ctx, requirementId) }} />
        <ErrorState error={reqRes.error} title="需求与方案加载失败" onRetry={() => { reqRes.reload(); schemeRes.reload() }} />
      </div>
    )
  }
  if ((schemeRes.loading || (reqRes.loading && !resolvedId)) && !data) {
    return (
      <div className="xs-stack">
        <Skeleton width={200} height={14} />
        <Skeleton width="55%" height={32} />
        <Card>
          <LoadingBlock label="正在加载方案详情" rows={6} />
        </Card>
      </div>
    )
  }
  if (schemeRes.error && !data) {
    return (
      <div className="xs-stack">
        <PageHeader eyebrow="需求及方案管理 / 方案详情" title={`方案 ${schemeKey}`} back={{ label: '返回需求', onClick: () => navigateBack(ctx, requirementId) }} />
        <ErrorState error={schemeRes.error} title="方案详情加载失败" onRetry={() => { schemeRes.reload(); reqRes.reload() }} />
        <Notice tone="info">
          如果链接中的版本号无法解析，请返回需求详情选择最新方案。{reqRes.data && (reqRes.data.schemes || []).length ? `该需求共有 ${reqRes.data.schemes.length} 个方案版本。` : ''}
        </Notice>
      </div>
    )
  }
  if (!data) return null

  const req = data.requirement || reqRes.data || {}
  const candidates = data.candidates || []
  const aa = data.allowed_actions || {}
  const report = data.report || {}
  const status = data.status
  const baseline = data.baseline || {}
  const g1 = data.g1 || {}
  const g2 = data.g2 || {}
  const annotations = data.annotations || []
  const versions = data.versions || []
  const feedbackList = data.feedback || []
  const currentLabel = data.version_label || (data.version_no ? `V${data.version_no}` : '')
  const customerName = req.customer_name || (req.customer && req.customer.name) || ''
  const reportAvailable = !!report.available && !!(report.inline_url || report.html_url)
  const reportSrc = reportAvailable ? `${apiUrl(report.inline_url || report.html_url)}${(report.inline_url || report.html_url).includes('?') ? '&' : '?'}_ts=${repStamp}` : ''
  const canG1 = !!aa.can_g1
  const canG2 = !!aa.can_g2
  const canFeedback = aa.can_feedback !== undefined ? !!aa.can_feedback : ctx.can('requirements.feedback')
  const canAnnotate = aa.can_annotate !== undefined ? !!aa.can_annotate : ctx.can('schemes.read')
  const canOpen = aa.can_open_external !== undefined ? !!aa.can_open_external : reportAvailable

  const openReport = (kind) => {
    let url = ''
    if (kind === 'annotated' || kind === 'annotatedDownload') url = report.annotated_url || ''
    else if (kind === 'download') url = report.download_url || report.inline_url || ''
    else url = report.inline_url || report.html_url || ''
    if (!url) {
      ctx.toast('warning', kind === 'annotated' ? '批注版报告尚未生成；请先添加批注后重试' : '报告地址尚未生成；请先重试加载方案')
      return
    }
    let target = apiUrl(url)
    if (kind === 'annotatedDownload') target += `${target.includes('?') ? '&' : '?'}download=1`
    try {
      window.open(target, '_blank', 'noopener,noreferrer')
    } catch (e) {
      ctx.toast('error', '浏览器阻止了新窗口，请允许弹出窗口后重试')
    }
  }

  const submitAnnotation = async () => {
    if (annotBusy) return
    if (!annotText.trim()) {
      setAnnotError({ _local: true, message: '批注内容不能为空' })
      return
    }
    setAnnotBusy(true)
    setAnnotError(null)
    try {
      await api.annotation(data.id, { comment: annotText.trim(), anchor: annotAnchor.trim() || null })
      setAnnotText('')
      setAnnotAnchor('')
      ctx.toast('success', '批注已添加（派生数据，不修改封存正文）')
      schemeRes.reload()
    } catch (e) {
      setAnnotError(e)
    } finally {
      setAnnotBusy(false)
    }
  }

  const submitFeedback = async (override) => {
    if (fbBusy) return
    const errs = []
    const confirmUpdate = override && override.confirmUpdate !== undefined ? !!override.confirmUpdate : !!fb.confirm_update
    const built = buildConstraintPayload(fb.constraints)
    if (!fb.comment.trim()) errs.push('请填写反馈说明')
    if (!fb.category) errs.push('请选择反馈分类')
    if (fb.category === 'REQUIREMENT_CHANGE') {
      if (!fb.new_requirement.trim()) errs.push('需求变更请填写新要求/约束说明')
      if (built.errors.length) errs.push(built.errors.slice(0, 3).join('；'))
      if (confirmUpdate && !built.list.length) errs.push('勾选“确认按新要求更新基线并重算”时，必须至少填写一条有效的结构化约束（含必填测试条件）')
    }
    if (errs.length) {
      setFbError({ _local: true, message: errs.join('；') })
      return
    }
    setFbBusy(true)
    setFbError(null)
    try {
      const commentForApi = (fb.comment.trim() + (fb.category === 'REQUIREMENT_CHANGE' && fb.new_requirement.trim() ? `\n新要求/约束说明：${fb.new_requirement.trim()}` : '')).slice(0, 4000)
      const body = {
        rating: fb.rating || null,
        category: fb.category || null,
        comment: commentForApi,
        selected_candidate_id: fb.candidate_id || null,
        trial_result: fb.trial_result.trim() || null,
      }
      if (fb.category === 'REQUIREMENT_CHANGE') {
        // 后端 FeedbackRequest：new_constraints 为受控结构化约束列表；confirm_baseline_change 才触发新基线+重算。
        body.new_constraints = built.list
        body.confirm_baseline_change = confirmUpdate
      }
      const res = await api.feedback(data.id, body, genKey('feedback'))
      setFbResult(res || {})
      if (confirmUpdate) setFb((f) => ({ ...f, confirm_update: true }))
      const rr = res || {}
      if (rr.new_scheme_id) ctx.toast('success', `反馈已提交并生成新方案版本（旧版本保留只读）`)
      else if (rr.next_action === 'confirm_baseline_change') ctx.toast('warning', '已分诊为需求变更，待确认；勾选“确认按新要求更新基线并重算”后重新提交才会生成新基线/新版本')
      else if (rr.failure) ctx.toast('warning', `反馈已记录，但自动重算未完成：${rr.failure.message || rr.failure.code || '请查看分诊结果'}`)
      else ctx.toast('success', '反馈已提交，已按分诊规则处理')
      schemeRes.reload()
      reqRes.reload()
    } catch (e) {
      setFbError(e)
      ctx.toast('error', `提交反馈失败：${errorText(e)}`, { error: e })
    } finally {
      setFbBusy(false)
    }
  }

  const onGateDone = (res) => {
    const g = gate && gate.gate
    const d = gate && gate.decision
    setGate(null)
    if (g === 'G1') ctx.toast(d === 'approved' ? 'G1 方向确认已通过，方案进入待 G2 工程复核' : 'G1 已退回；旧版本保留，可根据意见调整后重新生成', d === 'approved' ? 'success' : 'warning')
    else ctx.toast(d === 'approved' ? 'G2 已通过，方案已封存并生成封存版报告' : 'G2 已退回；方案状态已回退，旧版本保留', d === 'approved' ? 'success' : 'warning')
    reloadAll()
  }

  // 反馈结果归一化
  const tri = fbResult || {}
  const triage = tri.triage || tri.result || tri
  const triClass = triage.classification || (triage.feedback && triage.feedback.classification) || ''
  const triClassLabel = triage.classification_label || FEEDBACK_LABELS[triClass] || triClass
  const triRoute = triage.route_to || (triage.feedback && triage.feedback.route_to) || ''
  const triSummary = triage.triage_summary || triage.summary || (triage.feedback && triage.feedback.triage_summary) || ''
  const triNext = triage.next_action || (triage.feedback && triage.feedback.next_action) || ''
  const triImpact = triage.impact || (triage.feedback && triage.feedback.impact) || null
  const triNewScheme = triage.new_scheme_id || (triage.feedback && triage.feedback.new_scheme_id) || ''
  const triNewBaseline = triage.new_baseline_id || (triage.feedback && triage.feedback.new_baseline_id) || ''
  const triFailure = triage.failure || (triImpact && triImpact.failure) || null
  const triFollow = triage.follow_up || (triImpact && triImpact.follow_up) || []
  const triResultStatus = triage.requirement_status_label || triage.requirement_status || ''
  const triCanConfirm = triNext === 'confirm_baseline_change' && fb.category === 'REQUIREMENT_CHANGE'
  const TRI_IMPACT_KEYS = [
    'affected_constraints',
    'affected_candidates',
    'affected_evidence',
    'affected_cost',
    'existing_trials',
    'baseline_change',
    'requires_confirmation',
    'old_scheme_status',
    'authorize_external_required',
    'no_go',
  ]
  const TRI_IMPACT_LABELS = {
    affected_constraints: '受影响约束',
    affected_candidates: '受影响候选',
    affected_evidence: '受影响证据 ID',
    affected_cost: '影响成本口径',
    existing_trials: '既有试验回写数',
    baseline_change: '是否变更基线',
    requires_confirmation: '需要用户确认',
    old_scheme_status: '旧方案状态',
    authorize_external_required: '需授权库外探索（R3）',
    no_go: '证据不足，不建议推进',
  }

  const tabs = [
    { id: 'overview', label: '方案概览', icon: 'layers', count: candidates.length },
    { id: 'evidence', label: '证据与引用', icon: 'link', count: candidates.reduce((n, c) => n + ((c.evidence || []).length), 0) },
    { id: 'versions', label: '版本差异', icon: 'flow', count: versions.length },
    { id: 'report', label: 'HTML 报告', icon: 'file' },
    { id: 'feedback', label: '反馈', icon: 'message', count: feedbackList.length },
  ]

  const selectedFeedbackCandidate = candidates.find((c) => c.id === fb.candidate_id)

  return (
    <Fragment>
      <PageHeader
        eyebrow={`需求及方案管理 / 方案 ${currentLabel || data.id}`}
        title={req.title || '方案详情'}
        description={
          <span className="xs-row xs-row--tight">
            <StatusBadge map={SCHEME_STATUS} status={status} fallback={data.status_label} />
            <span>{currentLabel}</span>
            {customerName ? <span>· 客户 {customerName}</span> : null}
            {baseline.version_label || baseline.version_no ? <span>· 基线 {baseline.version_label || `R${baseline.version_no}`}</span> : null}
            {data.route_code ? <span>· {ROUTE_LABELS[data.route_code] || data.route_code}</span> : null}
            {data.confidence !== undefined && data.confidence !== null ? <span>· 可信度 {confInfo(data.confidence).label}</span> : null}
            {data.created_at ? <span>· 生成于 {fmtDateTime(data.created_at)}</span> : null}
          </span>
        }
        back={{ label: '返回需求详情', onClick: () => navigateBack(ctx, requirementId) }}
        actions={
          <Fragment>
            <Button variant="primary" icon="external" onClick={() => openReport('open')} disabled={!reportAvailable || !canOpen}>
              打开 HTML 报告
            </Button>
            <Button icon="download" onClick={() => openReport('download')} disabled={!reportAvailable || !canOpen}>
              下载
            </Button>
            <Button
              icon="message"
              onClick={() => {
                setTab('feedback')
                window.setTimeout(() => {
                  const el = document.getElementById('xs-fb-comment')
                  if (el && el.focus) el.focus()
                }, 80)
              }}
            >
              反馈
            </Button>
            <Button
              icon="edit"
              onClick={() => {
                setTab('overview')
                window.setTimeout(() => {
                  if (annotRef.current && annotRef.current.scrollIntoView) annotRef.current.scrollIntoView({ block: 'center' })
                  const el = document.getElementById('xs-annot-input')
                  if (el && el.focus) el.focus()
                }, 80)
              }}
            >
              添加批注
            </Button>
            <Button icon="refresh" onClick={reloadAll}>
              刷新
            </Button>
          </Fragment>
        }
      />

      {!reportAvailable ? (
        <div style={{ marginBottom: 16 }}>
          <Notice
            tone="warning"
            title="HTML 报告尚未就绪"
            action={
              <Button size="sm" icon="refresh" onClick={() => { schemeRes.reload(); setRepStamp(Date.now()) }}>
                重试加载
              </Button>
            }
          >
            {data.status === 'sealed'
              ? '方案已封存，但服务端尚未返回报告预览地址；请重试加载方案，或稍后从本页重新打开。'
              : '报告可能仍在生成（或生成失败）。方案内容与候选评估已可查看；报告就绪后可在此预览、打开与下载。'}
            {report.generated_at ? ` 报告生成时间：${fmtDateTime(report.generated_at)}。` : ''}
          </Notice>
        </div>
      ) : null}
      {status === 'sealed' ? (
        <div style={{ marginBottom: 16 }}>
          <Notice tone="success" title="已封存 · 仅供工程评审，不替代试模/量产验证">
            封存正文不可修改；批注与批注版报告为派生数据，不改变封存内容。旧版本与旧报告仍可回放。
          </Notice>
        </div>
      ) : null}
      {status === 'superseded' ? (
        <div style={{ marginBottom: 16 }}>
          <Notice tone="info" title="该版本已被更新版本替代">
            旧版本保留只读，旧报告仍可打开。{data.superseded_by_id ? '请从“版本差异”切换到最新版本查看当前推荐。' : ''}
          </Notice>
        </div>
      ) : null}

      <Card title="评审与门禁" subtitle="G0 基线 → G1 方向确认 → G2 工程复核/封存；每个门禁由服务端状态机与角色权限校验。" className="xs-gates-card">
        <div className="xs-gates">
          <div className="xs-gate">
            <div className="xs-gate__name">
              <Icon name="shield" size={14} /> G0 基线
            </div>
            <div className="xs-gate__status">
              {data.baseline_id || baseline.version_label ? (
                <Fragment>
                  <Badge tone="success" icon="check">已确认</Badge>
                  <span>{baseline.version_label || (baseline.version_no ? `R${baseline.version_no}` : '基线')}</span>
                </Fragment>
              ) : (
                <Badge tone="warning">未确认</Badge>
              )}
            </div>
            <div className="xs-gate__meta">
              {baseline.confirmed_at ? `确认时间 ${fmtDateTime(baseline.confirmed_at)}` : '方案创建时已绑定基线'}
              {baseline.confirmed_by_name ? ` · ${baseline.confirmed_by_name}` : ''}
            </div>
          </div>
          <div className="xs-gate">
            <div className="xs-gate__name">
              <Icon name="checkCircle" size={14} /> G1 方向确认
            </div>
            <div className="xs-gate__status">
              {g1.approved_at ? (
                <Fragment>
                  <Badge tone={status === 'awaiting_g1' ? 'warning' : 'success'} icon="check">
                    {status === 'awaiting_g1' ? '处理中' : g1.approved_by_name || '已通过'}
                  </Badge>
                </Fragment>
              ) : (
                <Badge tone={status === 'awaiting_g1' ? 'warning' : 'neutral'}>{status === 'awaiting_g1' ? '待 G1 确认' : '尚未确认'}</Badge>
              )}
            </div>
            <div className="xs-gate__meta">
              {g1.approved_at ? `${fmtDateTime(g1.approved_at)}${g1.approved_by_name ? ` · ${g1.approved_by_name}` : ''}` : '需要材料/工艺工程师或管理员确认推荐方向'}
              {g1.comment ? ` · 意见：${g1.comment}` : ''}
            </div>
            {status === 'awaiting_g1' ? (
              <div className="xs-row" style={{ marginTop: 8 }}>
                {canG1 ? (
                  <Fragment>
                    <Button size="sm" variant="primary" icon="check" onClick={() => setGate({ gate: 'G1', decision: 'approved' })}>
                      G1 通过
                    </Button>
                    <Button size="sm" variant="danger-ghost" icon="xCircle" onClick={() => setGate({ gate: 'G1', decision: 'rejected' })}>
                      退回
                    </Button>
                  </Fragment>
                ) : (
                  <span className="xs-small xs-muted">
                    <Icon name="lock" size={12} /> 当前角色无权限执行 G1（需材料/工艺工程师或管理员）
                  </span>
                )}
              </div>
            ) : null}
          </div>
          <div className="xs-gate">
            <div className="xs-gate__name">
              <Icon name="shield" size={14} /> G2 工程复核 / 封存
            </div>
            <div className="xs-gate__status">
              {status === 'sealed' ? (
                <Badge tone="success" icon="check">已封存</Badge>
              ) : g2.approved_at ? (
                <Badge tone="success" icon="check">已通过</Badge>
              ) : (
                <Badge tone={status === 'awaiting_g2' ? 'warning' : 'neutral'}>{status === 'awaiting_g2' ? '待 G2 复核' : '尚未复核'}</Badge>
              )}
            </div>
            <div className="xs-gate__meta">
              {g2.approved_at ? `${fmtDateTime(g2.approved_at)}${g2.approved_by_name ? ` · ${g2.approved_by_name}` : ''}` : '通过后自动封存并生成封存版报告（工艺/质量或管理员）'}
              {g2.comment ? ` · 意见：${g2.comment}` : ''}
              {status === 'sealed' && data.sealed_at ? ` · 封存于 ${fmtDateTime(data.sealed_at)}` : ''}
            </div>
            {status === 'awaiting_g2' ? (
              <div className="xs-row" style={{ marginTop: 8 }}>
                {canG2 ? (
                  <Fragment>
                    <Button size="sm" variant="primary" icon="check" onClick={() => setGate({ gate: 'G2', decision: 'approved' })}>
                      G2 通过并封存
                    </Button>
                    <Button size="sm" variant="danger-ghost" icon="xCircle" onClick={() => setGate({ gate: 'G2', decision: 'rejected' })}>
                      退回
                    </Button>
                  </Fragment>
                ) : (
                  <span className="xs-small xs-muted">
                    <Icon name="lock" size={12} /> 当前角色无权限执行 G2（需工艺/质量工程师或管理员）
                  </span>
                )}
              </div>
            ) : null}
          </div>
        </div>
        {status === 'rejected' ? (
          <div style={{ marginTop: 12 }}>
            <Notice tone="warning">
              方案已被退回：{g2.approved_at && g2.comment ? `G2 意见：${g2.comment}` : g1.comment ? `G1 意见：${g1.comment}` : '请查看审批记录与需求详情中的阻塞说明'}。旧版本保留；可回到需求继续澄清或重新生成新版本。
            </Notice>
          </div>
        ) : null}
      </Card>

      <div style={{ marginTop: 20 }}>
        <Tabs
          tabs={tabs}
          active={tab}
          onChange={setTab}
          label="方案详情标签"
          right={
            report.annotated_url && annotations.length ? (
              <Button size="sm" icon="external" onClick={() => openReport('annotated')}>
                批注版报告
              </Button>
            ) : null
          }
        />
      </div>

      {tab === 'overview' ? (
        <div className="xs-stack">
          <Card title="方案概览" subtitle={`${currentLabel} · ${data.status_label || (SCHEME_STATUS[status] && SCHEME_STATUS[status].label) || status} · 匹配度/可信度/成本不是成功率、报价保证`}>
            {data.summary ? <p style={{ overflowWrap: 'anywhere', whiteSpace: 'pre-wrap', marginBottom: 12 }}>{data.summary}</p> : null}
            <DetailList
              columns={3}
              items={[
                { label: '方案版本', value: currentLabel },
                { label: '状态', value: <StatusBadge map={SCHEME_STATUS} status={status} fallback={data.status_label} /> },
                { label: '路线', value: data.route_code ? ROUTE_LABELS[data.route_code] || data.route_code : '—' },
                { label: '基线', value: baseline.version_label || (baseline.version_no ? `R${baseline.version_no}` : '—') },
                { label: '可信度', value: confInfo(data.confidence).label },
                { label: '生成人', value: data.created_by_name || '—' },
                { label: '生成时间', value: fmtDateTime(data.created_at) },
                { label: '封存时间', value: data.sealed_at ? fmtDateTime(data.sealed_at) : '—' },
                { label: '父版本', value: data.parent_scheme_id || '—' },
              ]}
            />
            {req.description ? (
              <div style={{ marginTop: 12 }}>
                <div className="xs-small xs-muted">需求描述：{String(req.description).slice(0, 300)}{String(req.description).length > 300 ? '…' : ''}</div>
              </div>
            ) : null}
            {baseline.change_reason ? <div className="xs-small xs-muted" style={{ marginTop: 6 }}>基线变更原因：{baseline.change_reason}</div> : null}
          </Card>

          <section aria-labelledby="xs-candidates-heading">
            <div className="xs-section-title">
              <div>
                <h2 id="xs-candidates-heading">候选方案（{candidates.length}）</h2>
                <p>
                  同一路线内候选应有真实差异；证据只支持 1 个时如实说明，不用平均分掩盖硬门槛失败。成本为区间估算（非报价），匹配度为加权覆盖率（非成功率）。
                </p>
              </div>
              <div className="xs-section-title__actions">
                <Button size="sm" icon="refresh" onClick={reloadAll}>
                  刷新候选
                </Button>
              </div>
            </div>
            {candidates.length ? (
              <div className="xs-col xs-col--loose">
                {candidates.length === 1 ? (
                  <Notice tone="info">仅 1 个候选满足当前硬门槛与证据要求；系统未凑数，也未用平均分掩盖缺口。</Notice>
                ) : null}
                {candidates.map((c, i) => (
                  <CandidateCard key={c.id || i} c={c} index={i} onEvidence={setEvidence} defaultOpen={candidates.length <= 2 && i === 0} />
                ))}
              </div>
            ) : (
              <Card>
                <EmptyState icon="layers" title="该方案版本暂无候选" description="可能是生成未完成或证据不足。可刷新方案，或回到需求详情继续澄清/重新生成。" />
              </Card>
            )}
          </section>

          <div ref={annotRef}>
            <Card title={`报告批注（${annotations.length}）`} subtitle="批注为派生数据，不修改封存正文；可在报告标签中打开批注版报告。">
              {canAnnotate ? (
                <div className="xs-col xs-col--tight" style={{ marginBottom: 12 }}>
                  <div className="xs-form-grid">
                    <Field label="批注内容" htmlFor="xs-annot-input" required error={annotError && annotError._local ? annotError.message : ''}>
                      <Textarea id="xs-annot-input" rows={3} value={annotText} onChange={(e) => { setAnnotText(e.target.value); setAnnotError(null) }} placeholder="例如：请补充 UL 94 1.5mm 的原始 TDS 页面；或第 3 个候选成本口径需说明…" />
                    </Field>
                    <Field label="锚点/位置（可选）" htmlFor="xs-annot-anchor" hint="如：章节/候选编号/引用编号，便于对照报告">
                      <Input id="xs-annot-anchor" value={annotAnchor} onChange={(e) => setAnnotAnchor(e.target.value)} placeholder="例如：候选 #2 · 覆盖矩阵" maxLength={200} />
                    </Field>
                  </div>
                  <div className="xs-row">
                    <Button icon="edit" loading={annotBusy} disabled={annotBusy} onClick={submitAnnotation}>
                      添加批注
                    </Button>
                    {report.annotated_url ? (
                      <Button icon="external" onClick={() => openReport('annotated')}>
                        打开批注版报告
                      </Button>
                    ) : (
                      <span className="xs-small xs-muted">添加批注后，服务端如生成批注版报告可在此打开。</span>
                    )}
                  </div>
                  {annotError && !annotError._local ? (
                    <Notice tone="danger" title="添加批注失败">
                      {errorText(annotError)}
                    </Notice>
                  ) : null}
                </div>
              ) : (
                <Notice tone="neutral" title="当前角色无权限添加批注">可以查看已有批注与方案内容；只读访客不能新增批注。</Notice>
              )}
              {!annotations.length ? (
                <div className="xs-small xs-muted">暂无批注。</div>
              ) : (
                <div className="xs-col xs-col--tight">
                  {annotations.map((a) => (
                    <div className="xs-annotation" key={a.id}>
                      <div className="xs-annotation__meta">
                        <span className="xs-strong" style={{ color: 'var(--xs-color-text-primary)' }}>{a.author_name || '评审人'}</span>
                        <span>{fmtDateTime(a.created_at)}</span>
                        {a.anchor ? <span className="xs-tag">{a.anchor}</span> : null}
                      </div>
                      <div className="xs-small" style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{a.comment}</div>
                    </div>
                  ))}
                </div>
              )}
            </Card>
          </div>
        </div>
      ) : null}

      {tab === 'evidence' ? (
        <div className="xs-stack">
          <Card title="证据与引用" subtitle="每条引用绑定资产版本、定位、快照与证据等级；点击在抽屉中查看快照，或打开受控证据页。">
            {candidates.every((c) => !(c.evidence || []).length) ? (
              <EmptyState icon="link" title="暂无证据引用" description="该版本尚未返回可核验的证据引用；无引用的定量主张不作为已证实结论，请补充知识或重新生成。" compact />
            ) : (
              <div className="xs-col xs-col--loose">
                {candidates.map((c, ci) => (
                  <div key={c.id || ci}>
                    <div className="xs-subsection__title">
                      <Badge tone={c.is_primary ? 'accent' : 'neutral'}>#{c.rank_no || ci + 1}</Badge> {c.title || '候选'}
                      <span className="xs-small xs-muted" style={{ fontWeight: 400 }}>{(c.evidence || []).length} 条引用</span>
                    </div>
                    <EvidenceRows evidence={c.evidence} onEvidence={setEvidence} />
                  </div>
                ))}
              </div>
            )}
            {report.inline_url ? (
              <div style={{ marginTop: 12 }}>
                <Notice tone="info">报告中的引用编号可在“HTML 报告”标签中直接点击；如外链不可达，仍展示本地快照片段并提示需复核。</Notice>
              </div>
            ) : null}
          </Card>
        </div>
      ) : null}

      {tab === 'versions' ? (
        <div className="xs-stack">
          <Card
            title="版本差异"
            subtitle="同一需求下的方案版本历史：新版本不覆盖旧版本；父版本/被替代关系保留，旧报告可回放。"
          >
            {versions.length ? (
              <div className="xs-matrix-wrap">
                <table className="xs-table">
                  <thead>
                    <tr>
                      <th scope="col">版本</th>
                      <th scope="col">状态</th>
                      <th scope="col">路线</th>
                      <th scope="col">父版本</th>
                      <th scope="col">生成时间</th>
                      <th scope="col">封存时间</th>
                      <th scope="col">操作</th>
                    </tr>
                  </thead>
                  <tbody>
                    {versions.map((v) => {
                      const isCur = v.id === data.id || v.is_current === true && v.id === data.id
                      const parent = versions.find((x) => x.id === v.parent_scheme_id)
                      return (
                        <tr key={v.id} aria-selected={isCur ? 'true' : undefined}>
                          <td>
                            <span className="xs-strong xs-mono">{v.version_label || `V${v.version_no}`}</span>
                            {isCur ? <Badge tone="accent" className="" >当前查看</Badge> : null}
                            {v.is_current && !isCur ? <Badge tone="info">当前有效</Badge> : null}
                          </td>
                          <td>
                            <StatusBadge map={SCHEME_STATUS} status={v.status} fallback={v.status_label} />
                          </td>
                          <td>{v.route_code ? ROUTE_LABELS[v.route_code] || v.route_code : '—'}</td>
                          <td>
                            {parent ? (
                              <a href={`#/requirements/${requirementId}/solutions/${parent.id}`}>{parent.version_label || `V${parent.version_no}`}</a>
                            ) : v.parent_scheme_id ? (
                              <a href={`#/requirements/${requirementId}/solutions/${v.parent_scheme_id}`}>{v.parent_scheme_id}</a>
                            ) : (
                              '—'
                            )}
                          </td>
                          <td>{fmtDateTime(v.created_at)}</td>
                          <td>{v.sealed_at ? fmtDateTime(v.sealed_at) : '—'}</td>
                          <td>
                            {isCur ? (
                              <span className="xs-small xs-muted">当前页</span>
                            ) : (
                              <a className="xs-btn xs-btn--secondary xs-btn--compact" href={`#/requirements/${requirementId}/solutions/${v.id}`}>
                                打开该版本
                              </a>
                            )}
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            ) : (
              <EmptyState icon="flow" title="暂无版本历史" description="该方案尚只有一个版本；后续反馈或重新生成会产生新版本并保留旧版。" compact />
            )}
            <div className="xs-subsection">
              <div className="xs-subsection__title">当前版本与旧版差异摘要</div>
              <ul className="xs-profile__list">
                <li>
                  <Icon name="check" size={13} />
                  <span>
                    当前查看 {currentLabel}（{data.status_label || status}），父版本 {data.parent_scheme_id ? (versions.find((x) => x.id === data.parent_scheme_id) || {}).version_label || data.parent_scheme_id : '无（首版）'}；候选 {candidates.length} 个，证据引用 {candidates.reduce((n, c) => n + ((c.evidence || []).length), 0)} 条。
                  </span>
                </li>
                {versions.filter((v) => v.id !== data.id).slice(0, 4).map((v) => (
                  <li key={v.id}>
                    <Icon name="arrowRight" size={13} />
                    <span>
                      {v.version_label || `V${v.version_no}`}：{v.status_label || v.status || '—'}，{fmtDateTime(v.created_at)}；{v.parent_scheme_id ? `父版本 ${(versions.find((x) => x.id === v.parent_scheme_id) || {}).version_label || v.parent_scheme_id}` : '首版'}；{v.sealed_at ? '已封存' : '未封存'}。
                    </span>
                  </li>
                ))}
              </ul>
              <div className="xs-small xs-muted" style={{ marginTop: 6 }}>
                逐项差异（新增/删除/变更项）由服务端版本服务计算；本页展示版本关系与关键元数据，旧版内容可通过上方“打开该版本”回放。反馈分诊产生的新方案会在提交反馈后显示链接。
              </div>
            </div>
          </Card>
          {feedbackList.length ? (
            <Card title="反馈与版本演进" subtitle="每次反馈保留记录；产生的新版本/新基线可在此跳转。">
              <div className="xs-col xs-col--tight">
                {feedbackList.map((f) => (
                  <div className="xs-annotation" key={f.id}>
                    <div className="xs-annotation__meta">
                      <Badge tone={f.rating && f.rating <= 2 ? 'danger' : 'neutral'}>{f.rating ? `评分 ${f.rating}/5` : '未评分'}</Badge>
                      <Badge tone="info">{f.classification_label || FEEDBACK_LABELS[f.classification] || f.classification || '未分类'}</Badge>
                      {f.category ? <span className="xs-tag">{FEEDBACK_LABELS[f.category] || f.category}</span> : null}
                      <span>{f.actor_name || '用户'} · {fmtDateTime(f.created_at)}</span>
                    </div>
                    <div className="xs-small" style={{ whiteSpace: 'pre-wrap' }}>{f.comment || '—'}</div>
                    {f.triage_summary ? <div className="xs-small xs-muted" style={{ marginTop: 4 }}>分诊摘要：{f.triage_summary}</div> : null}
                    {f.next_action ? <div className="xs-small xs-muted">下一步：{f.next_action}</div> : null}
                    <div className="xs-row" style={{ marginTop: 6 }}>
                      {f.new_scheme_id ? <a className="xs-btn xs-btn--secondary xs-btn--compact" href={`#/requirements/${requirementId}/solutions/${f.new_scheme_id}`}>打开新方案</a> : null}
                      {f.new_baseline_id ? <span className="xs-tag">新基线 {f.new_baseline_id}</span> : null}
                    </div>
                  </div>
                ))}
              </div>
            </Card>
          ) : null}
        </div>
      ) : null}

      {tab === 'report' ? (
        <div className="xs-stack">
          <Card title="HTML 报告" subtitle="内嵌预览为受控 iframe（sandbox 仅允许弹窗，不开启同源/脚本/表单）；新窗口打开与下载使用服务端受控地址。">
            <ReportPreview
              src={reportSrc}
              title={`方案 ${currentLabel} HTML 报告`}
              height={640}
              onRetry={() => { schemeRes.reload(); setRepStamp(Date.now()) }}
              onOpen={() => openReport('open')}
              onDownload={() => openReport('download')}
              emptyText={reportAvailable ? '报告暂未返回预览地址' : '报告尚未生成'}
              note="报告版本与方案版本绑定；封存后正文不可修改，批注为派生数据。报告中的引用编号可点击，不可达时展示本地快照。"
            />
            <div className="xs-row" style={{ marginTop: 12 }}>
              <Button variant="primary" icon="external" onClick={() => openReport('open')} disabled={!reportAvailable || !canOpen}>
                新窗口 / 默认浏览器打开
              </Button>
              <Button icon="download" onClick={() => openReport('download')} disabled={!reportAvailable || !canOpen}>
                下载 HTML
              </Button>
              {report.annotated_url ? (
                <Fragment>
                  <Button icon="edit" onClick={() => openReport('annotated')}>
                    打开批注版报告
                  </Button>
                  <Button icon="download" onClick={() => openReport('annotatedDownload')}>
                    下载批注版
                  </Button>
                </Fragment>
              ) : null}
              <Button icon="refresh" onClick={() => { schemeRes.reload(); setRepStamp(Date.now()) }}>
                重新生成/重试加载
              </Button>
            </div>
            {!canOpen && reportAvailable ? (
              <div style={{ marginTop: 8 }}>
                <Notice tone="warning">当前账号无查看报告权限（需要 schemes.read）。</Notice>
              </div>
            ) : null}
            <div className="xs-subsection">
              <div className="xs-subsection__title">报告元数据</div>
              <DetailList
                columns={2}
                items={[
                  { label: '报告版本', value: currentLabel },
                  { label: '是否封存', value: status === 'sealed' ? '已封存（封存版报告）' : '草案 · 待评审' },
                  { label: '生成时间', value: report.generated_at ? fmtDateTime(report.generated_at) : '—' },
                  { label: '内容哈希', value: report.content_hash || '—' },
                  { label: '模板版本', value: report.template_version || '—' },
                  { label: '证据引用数', value: String(candidates.reduce((n, c) => n + ((c.evidence || []).length), 0)) },
                ]}
              />
            </div>
            {reportAvailable && !report.annotated_url ? (
              <div className="xs-small xs-muted" style={{ marginTop: 8 }}>批注版报告在添加批注后由服务端生成（派生版本，不覆盖原始报告）；当前尚未提供批注版地址。</div>
            ) : null}
          </Card>
        </div>
      ) : null}

      {tab === 'feedback' ? (
        <div className="xs-stack">
          <Card title="提交反馈" subtitle="不满意/我要调整：反馈经分诊后路由到澄清、重匹配、R2 优化、R3 补证或证据复核，并生成新版本或新基线；旧版本保留只读。">
            {!canFeedback ? (
              <div style={{ marginBottom: 12 }}>
                <Notice tone="warning" title="当前状态下不可提交反馈">
                  {status === 'rejected' ? '方案已被退回，无需再提交反馈；请按退回意见调整后重新生成。' : '当前角色无反馈权限，或方案状态不允许反馈（例如待 G1 前的草稿）。'}
                </Notice>
              </div>
            ) : null}
            <div className="xs-feedback-grid">
              <Field label="总体评分（1–5，可选）" htmlFor="xs-fb-rating" hint="1 很不满意 · 5 非常满意；评分用于质量追踪，不构成验收结论">
                <div className="xs-rating" id="xs-fb-rating" role="group" aria-label="总体评分">
                  {[
                    [1, '很不满意'],
                    [2, '不满意'],
                    [3, '一般'],
                    [4, '满意'],
                    [5, '非常满意'],
                  ].map(([v, l]) => (
                    <button
                      key={v}
                      type="button"
                      className="xs-rating__btn"
                      aria-pressed={fb.rating === v ? 'true' : 'false'}
                      aria-label={`${v} 分 ${l}`}
                      disabled={!canFeedback || fbBusy}
                      onClick={() => setFb((f) => ({ ...f, rating: f.rating === v ? 0 : v }))}
                    >
                      <Icon name="star" size={16} />
                      <span>{v} · {l}</span>
                    </button>
                  ))}
                </div>
              </Field>
              <Field label="反馈分类" htmlFor="xs-fb-category" required hint="选择最接近的场景；分诊路由由服务端分类结果决定，不直接改基线/方案">
                <Select id="xs-fb-category" value={fb.category} disabled={!canFeedback || fbBusy} onChange={(e) => { const v = e.target.value; setFb((f) => ({ ...f, category: v, confirm_update: v === 'REQUIREMENT_CHANGE' ? f.confirm_update : false })); setFbError(null) }}>
                  <option value="">请选择反馈分类…</option>
                  {FEEDBACK_CATEGORIES.map(([v, l]) => (
                    <option key={v} value={v}>
                      {l}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="相关候选（可选）" htmlFor="xs-fb-candidate" hint="用于同基体优化/更换产品时定位候选" className="xs-field--full">
                <Select id="xs-fb-candidate" value={fb.candidate_id} disabled={!canFeedback || fbBusy} onChange={(e) => setFb((f) => ({ ...f, candidate_id: e.target.value }))}>
                  <option value="">不指定候选</option>
                  {candidates.map((c) => (
                    <option key={c.id} value={c.id}>
                      #{c.rank_no || '?'} {c.title || '候选'}（{ROUTE_LABELS[c.route_code] || c.route_code || ''}）
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="反馈说明" htmlFor="xs-fb-comment" required className="xs-field--full" error={fbError && fbError._local ? fbError.message : ''}>
                <Textarea id="xs-fb-comment" rows={4} value={fb.comment} disabled={!canFeedback || fbBusy} onChange={(e) => { setFb((f) => ({ ...f, comment: e.target.value })); setFbError(null) }} placeholder="请描述哪里不满意或需要调整，以及期望结果…" />
              </Field>
              <Field label="试模/试验结果（可选）" htmlFor="xs-fb-trial" className="xs-field--full" hint="如：缺口冲击实测 7.2 kJ/m²；UL 94 1.5mm 未通过；表面浮纤…">
                <Textarea id="xs-fb-trial" rows={2} value={fb.trial_result} disabled={!canFeedback || fbBusy} onChange={(e) => setFb((f) => ({ ...f, trial_result: e.target.value }))} placeholder="记录实际试模/测试数据与条件，便于分诊与证据核验" />
              </Field>
              {fb.category === 'REQUIREMENT_CHANGE' ? (
                <div className="xs-field--full" style={{ gridColumn: '1 / -1' }}>
                  <Field label="新要求 / 约束变更说明" htmlFor="xs-fb-newreq" required hint="用于分诊、审计与影响说明；若要真正更新基线并重算，还必须在下方填写结构化约束（目标属性 + 运算符 + 数值 + 测试条件）。">
                    <Textarea id="xs-fb-newreq" rows={3} value={fb.new_requirement} disabled={!canFeedback || fbBusy} onChange={(e) => { setFb((f) => ({ ...f, new_requirement: e.target.value })); setFbError(null) }} placeholder="例如：UL 94 提升为 V-0 @1.5mm；缺口冲击 ≥8 kJ/m²（23℃）；热老化 120℃ 1000h 保持率 ≥80%…" />
                  </Field>
                  <div className="xs-subsection__title" style={{ marginTop: 8 }}>
                    <Icon name="shield" size={14} /> 结构化约束变更（用于更新基线并重算）
                    <span className="xs-small xs-muted" style={{ fontWeight: 400 }}>
                      受控物性字典 · 最多 3 条 · 未填写的约束不会被写入
                    </span>
                  </div>
                  <div className="xs-col xs-col--tight" style={{ marginBottom: 8 }}>
                    {(fb.constraints || []).map((row, idx) => (
                      <ConstraintRowEditor
                        key={idx}
                        row={row}
                        index={idx}
                        disabled={!canFeedback || fbBusy}
                        canRemove={(fb.constraints || []).length > 1}
                        onChange={(next) => {
                          setFb((f) => ({ ...f, constraints: f.constraints.map((r, i) => (i === idx ? next : r)) }))
                          setFbError(null)
                        }}
                        onRemove={() => {
                          setFb((f) => ({ ...f, constraints: f.constraints.filter((_, i) => i !== idx) }))
                          setFbError(null)
                        }}
                      />
                    ))}
                  </div>
                  <div className="xs-row" style={{ marginBottom: 10 }}>
                    <Button
                      size="sm"
                      icon="plus"
                      disabled={!canFeedback || fbBusy || (fb.constraints || []).length >= 3}
                      onClick={() => setFb((f) => ({ ...f, constraints: [...f.constraints, newConstraintRow('ul94')] }))}
                    >
                      添加约束
                    </Button>
                    <span className="xs-small xs-muted">例如：UL 94 · eq · V-0，厚度 1.5mm；缺口冲击 · ≥ · 8 kJ/m²，温度 23℃。</span>
                  </div>
                  <Checkbox
                    id="xs-fb-confirm-update"
                    checked={fb.confirm_update}
                    disabled={!canFeedback || fbBusy}
                    onChange={(v) => { setFb((f) => ({ ...f, confirm_update: v })); setFbError(null) }}
                    label="确认按新要求更新基线并重算"
                    hint="勾选后提交才会新建基线版本、重新 G0 并生成关联旧方案的新方案版本；旧基线、旧方案与旧报告保留只读。未勾选时只做分诊并返回待确认与影响分析。"
                  />
                  <div style={{ marginTop: 6 }}>
                    <Notice tone="warning" title="基线变更前请确认">
                      该操作会以新约束更新当前基线（旧基线不原地修改）并重算方案；若新约束缺少必需测试条件（如阻燃厚度、热老化温度/时长/介质），服务端会拒绝并不产生任何变更。
                    </Notice>
                  </div>
                </div>
              ) : null}
            </div>
            <div className="xs-row" style={{ marginTop: 8 }}>
              <Button variant="primary" icon="send" loading={fbBusy} disabled={!canFeedback || fbBusy} onClick={() => submitFeedback()}>
                提交反馈并分诊
              </Button>
              <span className="xs-small xs-muted">提交后会保留本版本；如产生新版本，将显示版本链接，不会覆盖旧快照。</span>
            </div>
            {fbError && !fbError._local ? (
              <div style={{ marginTop: 12 }}>
                <Notice tone="danger" title="提交反馈失败">
                  {errorText(fbError)}
                  {errorMeta(fbError) ? <div className="xs-small xs-mono">{errorMeta(fbError)}</div> : null}
                </Notice>
              </div>
            ) : null}
          </Card>

          {fbResult ? (
            <Card title="分诊结果" subtitle="由反馈分诊服务输出；不会直接改写已封存方案或基线。" className="xs-fb-result">
              <div className="xs-stack xs-stack--sm">
                <div className="xs-row">
                  {triClass ? <Badge tone="info">{triClassLabel}</Badge> : null}
                  {triRoute ? <span className="xs-tag">路由至 {String(triRoute)}</span> : null}
                  {triNewScheme ? <Badge tone="success">已生成新方案</Badge> : triNewBaseline ? <Badge tone="success">已生成新基线</Badge> : <Badge tone="neutral">未生成新版本</Badge>}
                  {triResultStatus ? <span className="xs-tag">需求状态：{triResultStatus}</span> : null}
                </div>
                {triSummary ? <p style={{ overflowWrap: 'anywhere' }}>{triSummary}</p> : null}
                {triFailure ? (
                  <Notice tone="warning" title="自动重算未完成">
                    {triFailure.message || triFailure.code || objText(triFailure)}
                    {triFailure.code === 'EXTERNAL_AUTHORIZATION_REQUIRED' || (triImpact && triImpact.authorize_external_required)
                      ? '：需显式授权库外探索（R3）；可在需求详情重新生成方案并授权，旧版本保持不变。'
                      : triFailure.code === 'EVIDENCE_INSUFFICIENT'
                        ? '：证据不足，系统不会编造引用或降低硬门槛；可补充知识/调整约束后重试。'
                        : ''}
                  </Notice>
                ) : null}
                {triFollow && triFollow.length ? (
                  <Notice tone="info" title={triNext === 'confirm_baseline_change' ? '需确认后才能生成新基线/新版本' : '后续建议'}>
                    <ul className="xs-small" style={{ paddingLeft: 16, listStyle: 'disc' }}>
                      {triFollow.map((x, i) => (
                        <li key={i}>{typeof x === 'string' ? x : objText(x)}</li>
                      ))}
                    </ul>
                  </Notice>
                ) : null}
                {triNext ? (
                  <Notice tone="info" title="下一步">
                    {triNext === 'confirm_baseline_change'
                      ? '需求变更待确认（confirm_baseline_change）：确认前未修改旧基线/旧方案，也未生成新版本。请在下方“按新要求确认并重算”中明确确认。'
                      : triNext === 'no_action'
                        ? '仅记录本次反馈，不修改需求、基线、方案或报告。'
                        : `服务端下一步动作：${triNext}`}
                  </Notice>
                ) : null}
                {triImpact ? (
                  <div>
                    <div className="xs-subsection__title">影响分析</div>
                    <ul className="xs-profile__list">
                      {TRI_IMPACT_KEYS.filter((k) => triImpact[k] !== undefined && triImpact[k] !== null && triImpact[k] !== '').map((k) => (
                        <li key={k}>
                          <Icon name="arrowRight" size={13} />
                          <span>
                            <strong>{TRI_IMPACT_LABELS[k] || k}</strong>：{typeof triImpact[k] === 'boolean' ? (triImpact[k] ? '是' : '否') : objText(triImpact[k])}
                          </span>
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : null}
                <div className="xs-row">
                  {triNewScheme ? (
                    <a className="xs-btn xs-btn--primary xs-btn--compact" href={`#/requirements/${requirementId}/solutions/${triNewScheme}`}>
                      打开新方案版本
                    </a>
                  ) : null}
                  {triCanConfirm && !triNewScheme && !fb.confirm_update ? (
                    <Button
                      variant="primary"
                      size="sm"
                      icon="refresh"
                      loading={fbBusy}
                      disabled={!canFeedback || fbBusy}
                      onClick={() => submitFeedback({ confirmUpdate: true })}
                    >
                      按新要求确认并重算
                    </Button>
                  ) : null}
                  {triNewBaseline ? <span className="xs-tag">新基线：{triNewBaseline}</span> : null}
                  <Button size="sm" icon="refresh" onClick={reloadAll}>
                    刷新本页（含版本与反馈）
                  </Button>
                  <a className="xs-btn xs-btn--ghost xs-btn--compact" href={`#/requirements/${requirementId}`}>
                    返回需求查看新基线/新版本
                  </a>
                </div>
                <div className="xs-small xs-muted">当前仍停留在原版本 {currentLabel} 的只读页面；旧版本与旧报告继续可打开。</div>
                {triCanConfirm && !triNewScheme ? (
                  <div className="xs-small xs-muted">
                    “按新要求确认并重算”会使用上方已填写的结构化约束重新提交反馈并确认基线变更；若约束不完整会提示具体缺项，不会产生任何变更。
                  </div>
                ) : null}
                {!triNewScheme && !triNewBaseline ? (
                  <div className="xs-small xs-muted">本次反馈未生成新方案/新基线；可依据“下一步”继续操作，或在需求详情重新生成方案。</div>
                ) : null}
              </div>
            </Card>
          ) : null}

          {feedbackList.length ? (
            <Card title={`历史反馈（${feedbackList.length}）`} subtitle="本方案版本的所有反馈与分诊结果（不覆盖）。">
              <div className="xs-col xs-col--tight">
                {feedbackList.map((f) => (
                  <div className="xs-annotation" key={f.id}>
                    <div className="xs-annotation__meta">
                      <Badge tone={f.rating && f.rating <= 2 ? 'danger' : 'neutral'}>{f.rating ? `评分 ${f.rating}/5` : '未评分'}</Badge>
                      <Badge tone="info">{f.classification_label || FEEDBACK_LABELS[f.classification] || f.classification || '未分类'}</Badge>
                      {f.category ? <span className="xs-tag">{FEEDBACK_LABELS[f.category] || f.category}</span> : null}
                      <span>{f.actor_name || '用户'} · {fmtDateTime(f.created_at)}</span>
                    </div>
                    <div className="xs-small" style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{f.comment || '—'}</div>
                    {f.trial_result && typeof f.trial_result === 'object' && Object.keys(f.trial_result).length ? (
                      <div className="xs-small xs-muted" style={{ marginTop: 4 }}>试模/试验：{objText(f.trial_result)}</div>
                    ) : null}
                    {f.triage_summary ? <div className="xs-small xs-muted" style={{ marginTop: 4 }}>分诊：{f.triage_summary}</div> : null}
                    {f.next_action ? <div className="xs-small xs-muted">下一步：{f.next_action}</div> : null}
                    <div className="xs-row" style={{ marginTop: 6 }}>
                      {f.new_scheme_id ? (
                        <a className="xs-btn xs-btn--secondary xs-btn--compact" href={`#/requirements/${requirementId}/solutions/${f.new_scheme_id}`}>
                          打开新方案
                        </a>
                      ) : null}
                      {f.new_baseline_id ? <span className="xs-tag">新基线 {f.new_baseline_id}</span> : null}
                    </div>
                  </div>
                ))}
              </div>
            </Card>
          ) : null}
        </div>
      ) : null}

      <EvidenceDrawer evidence={evidence} onClose={() => setEvidence(null)} />
      <GateModal
        gate={gate ? gate.gate : ''}
        decision={gate ? gate.decision : ''}
        scheme={data}
        onClose={() => setGate(null)}
        onDone={onGateDone}
      />
    </Fragment>
  )
}

function navigateBack(ctx, requirementId) {
  ctx.navigate(`/requirements/${requirementId}`)
}

export default SchemeDetailPage
