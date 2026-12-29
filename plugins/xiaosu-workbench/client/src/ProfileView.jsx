// 需求画像展示：已确认/假设/未知、硬约束、缺口问题（可交互）、冲突、图片候选（Top-K，待确认不自动绑定）。
import { h, Fragment } from './jsx.js'
import { Icon } from './icons.jsx'
import { Badge, EmptyState, Notice } from './ui.jsx'
import { apiUrl } from './api.js'
import { valueLabel } from './util.js'

export function parseProfile(detail) {
  let raw = detail && (detail.profile || detail.profile_draft || detail.profile_json || detail.profile_draft_json)
  if (typeof raw === 'string') {
    try {
      raw = JSON.parse(raw)
    } catch (e) {
      raw = {}
    }
  }
  const p = raw && typeof raw === 'object' ? { ...raw } : {}
  // 服务端 detail.gap_questions 是“本轮最多 3 个”的问题；优先使用它，避免把历史已答/假设问题重复展示。
  if (detail && Array.isArray(detail.gap_questions)) {
    p.gap_questions = detail.gap_questions
  } else if (!Array.isArray(p.gap_questions) || !p.gap_questions.length) {
    const alt = detail && detail.profile && detail.profile.gap_questions
    if (Array.isArray(alt)) p.gap_questions = alt
  }
  if (!Array.isArray(p.constraints)) p.constraints = []
  if (!Array.isArray(p.assumptions)) p.assumptions = []
  if (!Array.isArray(p.unknowns)) p.unknowns = []
  if (!Array.isArray(p.conflicts)) p.conflicts = []
  if (!p.identity || typeof p.identity !== 'object') p.identity = {}
  if (!Array.isArray(p.application_tags)) p.application_tags = []
  if (!Array.isArray(p.notes)) p.notes = []
  return p
}

const RESOLVED = ['resolved', 'answered', 'skipped', 'done', 'closed']

export function openGaps(profile) {
  const list = (profile && profile.gap_questions) || []
  return list.filter((g) => g && !RESOLVED.includes(String(g.status || 'open')))
}

export function gapAnswerValue(gap) {
  if (!gap) return ''
  const v = gap.value !== undefined ? gap.value : gap.answer !== undefined ? gap.answer : gap.answer_text !== undefined ? gap.answer_text : gap.user_answer
  return v === undefined || v === null ? '' : String(v)
}

export function constraintText(c, fallbackName) {
  if (c === null || c === undefined) return fallbackName || ''
  if (typeof c === 'string') return c
  const name = c.property_name || c.label || c.dimension || c.name || c.property_code || fallbackName || '约束'
  let val = ''
  if (c.display !== undefined && c.display !== null && c.display !== '') val = String(c.display)
  else if (c.value_text !== undefined && c.value_text !== null && c.value_text !== '') val = String(c.value_text)
  else if (c.text) val = String(c.text)
  else if (c.value_num !== undefined && c.value_num !== null) val = `${c.operator || ''}${c.value_num}${c.unit || ''}`
  else if (c.value !== undefined && c.value !== null) val = `${c.operator || ''}${valueLabel(c.value)}${c.unit || ''}`
  let cond = ''
  if (c.condition !== undefined && c.condition !== null && c.condition !== '') {
    if (typeof c.condition === 'string') cond = c.condition
    else if (typeof c.condition === 'object') {
      cond = Object.keys(c.condition)
        .map((k) => {
          const v = c.condition[k]
          if (v === null || v === undefined || v === '') return ''
          return typeof v === 'object' ? `${k} ${JSON.stringify(v)}` : `${k} ${v}`
        })
        .filter(Boolean)
        .join('，')
    }
  } else if (c.condition_summary) cond = c.condition_summary
  const std = c.test_standard || c.standard || c.method || ''
  let out = name
  if (val) out += `：${val}`
  const extra = []
  if (cond) extra.push(cond)
  if (std) extra.push(std)
  if (extra.length) out += `（${extra.join(' · ')}）`
  if (c.source && !['text', 'user', 'dialog', 'clarify'].includes(String(c.source))) out += ` · 来源 ${c.source}`
  return out
}

function assumptionText(a, i) {
  if (!a) return ''
  if (typeof a === 'string') return a
  return a.statement || a.text || a.description || a.summary || a.assumption || a.label || `${a.dimension || a.field || '假设'}：${valueLabel(a.value !== undefined ? a.value : a.default)}`
}

function unknownText(u, i) {
  if (!u) return ''
  if (typeof u === 'string') return u
  return u.question || u.text || u.description || u.statement || u.dimension || u.label || `${u.field || '未知项'}尚未确认`
}

export function GapQuestions({ gaps, answers = {}, onChange, disabled = false, max = 3, title = '需要澄清的问题', highlight = false }) {
  const list = (gaps || []).slice(0, max)
  if (!list.length) return null
  return (
    <div className="xs-gap-list">
      <div className="xs-subsection__title">
        <Icon name="message" size={15} />
        {title}
        <span className="xs-small xs-muted" style={{ fontWeight: 400 }}>
          最多 {max} 个高影响问题 · 已选 {Object.keys(answers || {}).filter((k) => answers[k]).length}/{list.length}
        </span>
      </div>
      {list.map((g, idx) => {
        const id = g.id || g.question_id || `gap-${idx}`
        const value = answers[id] !== undefined ? answers[id] : gapAnswerValue(g)
        const options = Array.isArray(g.options) ? g.options : []
        const isCustom = !!value && !options.includes(value)
        return (
          <div className={`xs-gap ${highlight ? 'xs-gap--highlight' : ''}`} key={id}>
            <div className="xs-gap__head">
              <span className="xs-gap__num" aria-hidden="true">
                {idx + 1}
              </span>
              <div className="xs-grow">
                <div className="xs-gap__q">
                  {g.dimension ? <span className="xs-tag">{g.dimension}</span> : null} {g.question || g.label || '请补充信息'}
                  {g.blocking ? <Badge tone="warning">阻断 G0</Badge> : null}
                </div>
                {g.hint ? <div className="xs-gap__hint">{g.hint}</div> : null}
              </div>
            </div>
            {options.length ? (
              <div className="xs-gap__options" role="group" aria-label={`${g.dimension || '问题'} 选项`}>
                {options.map((opt) => (
                  <button
                    key={opt}
                    type="button"
                    className={`xs-chip ${value === opt ? 'xs-chip--selected' : ''}`}
                    aria-pressed={value === opt ? 'true' : 'false'}
                    disabled={disabled}
                    onClick={() => !disabled && onChange && onChange(id, opt)}
                  >
                    {value === opt ? <Icon name="check" size={12} /> : null}
                    {opt}
                  </button>
                ))}
              </div>
            ) : null}
            {onChange ? (
              <div className="xs-gap__free">
                <label className="xs-sr-only" htmlFor={`xs-gap-free-${id}`}>
                  {g.dimension || '问题'} 自定义答复
                </label>
                <input
                  id={`xs-gap-free-${id}`}
                  className="xs-input"
                  type="text"
                  placeholder={options.length ? '或填写自己的答复（覆盖上方选项）' : '请填写答复'}
                  value={isCustom ? value : ''}
                  disabled={disabled}
                  onChange={(e) => onChange && onChange(id, e.target.value)}
                />
              </div>
            ) : null}
            {g.verification ? <div className="xs-gap__verify">验证提示：{g.verification}</div> : null}
          </div>
        )
      })}
    </div>
  )
}

export function ImageCandidates({ candidates, note = '相同外观不等于同一牌号；候选仅供参考，不会自动绑定产品，需人工确认。' }) {
  const list = Array.isArray(candidates) ? candidates : []
  if (!list.length) return null
  return (
    <div className="xs-image-candidates-wrap">
      <div className="xs-subsection__title">
        <Icon name="eye" size={15} /> 图片外观候选（Top-K · 待确认）
        <Badge tone="warning">不自动绑定</Badge>
      </div>
      <Notice tone="warning">{note}</Notice>
      <div className="xs-image-candidates" style={{ marginTop: 8 }}>
        {list.map((c, i) => {
          const img = c.reference_image_url || c.content_url || c.image_url || c.thumbnail_url || c.reference_url || c.image
          const url = img ? apiUrl(img) : ''
          const score = c.similarity !== undefined ? c.similarity : c.score !== undefined ? c.score : c.match_score
          return (
            <div className="xs-image-candidate" key={c.id || c.product_id || i}>
              {url ? <img src={url} alt={c.product_name || c.name || `参考图候选 ${i + 1}`} loading="lazy" /> : <div className="xs-image-candidate__noimg">无参考图</div>}
              <div className="xs-image-candidate__meta">
                <div className="xs-strong">{c.product_name || c.name || c.title || c.product_id || `候选 ${i + 1}`}</div>
                {score !== undefined && score !== null ? (
                  <div>
                    相似度 <span className="xs-mono">{typeof score === 'number' ? `${Math.round(score <= 1 ? score * 100 : score)}%` : score}</span>
                  </div>
                ) : null}
                {c.differences || c.diff || c.note ? <div>差异：{Array.isArray(c.differences) ? c.differences.join('；') : c.differences || c.diff || c.note}</div> : null}
                <div>
                  <Badge tone="warning">{c.status_label || c.confirmation_status || '待确认'}</Badge>
                </div>
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}

/** 只读/交互共用的需求画像面板。 */
export function ProfilePanel({ profile, detail, answers, onAnswer, disabled = false, showGaps = true, maxGaps = 3, highlightGapIds = [] }) {
  const p = profile || parseProfile(detail)
  const identity = p.identity || {}
  const identityRows = [
    ['物料/牌号', identity.material_name],
    ['供应商', identity.supplier],
    ['类别', identity.category],
    ['状态', identity.state],
    ['外观/颜色', identity.appearance],
    ['成型工艺', identity.process],
    ['应用', identity.applications],
    ['合规', Array.isArray(identity.compliance) ? identity.compliance.join('、') : identity.compliance],
  ].filter(([, v]) => v !== undefined && v !== null && v !== '' && !(Array.isArray(v) && !v.length))
  const constraints = p.constraints || []
  const assumptions = p.assumptions || []
  const unknowns = p.unknowns || []
  const gaps = openGaps(p)
  const conflicts = (p.conflicts || []).filter((c) => c && (c.status || 'open') === 'open')
  const candidates = p.image_candidates || (detail && detail.image_candidates) || []
  const scenario = p.scenario || (p.application_tags || []).join(' / ')
  const hasAny = scenario || identityRows.length || constraints.length || assumptions.length || unknowns.length || gaps.length || (p.notes || []).length

  return (
    <div className="xs-profile">
      {conflicts.length ? (
        <Notice tone="warning" title={`有 ${conflicts.length} 项冲突待确认`}>
          {conflicts.map((c, i) => (
            <div key={i}>
              · {c.dimension || c.field || '冲突'}：{c.message || c.description || '存在多个候选值'}
              {Array.isArray(c.values) ? `（候选：${c.values.map((v) => (typeof v === 'object' ? v.value || v.text || JSON.stringify(v) : String(v))).join(' / ')}）` : ''}
            </div>
          ))}
        </Notice>
      ) : null}

      {!hasAny ? (
        <EmptyState icon="file" title="尚未形成结构画像" description="描述工况、颜色、性能、法规与成本等要求，或上传图片/文件后开始分析；助手会生成字段卡与澄清问题。" compact />
      ) : (
        <div className="xs-stack xs-stack--sm">
          {(scenario || identityRows.length) ? (
            <div className="xs-profile__block">
              <div className="xs-profile__title">
                <Icon name="layers" size={15} /> 场景与物料身份
              </div>
              {scenario ? (
                <div className="xs-profile__scenario">
                  <span className="xs-strong">场景：</span>
                  {scenario}
                  {(p.application_tags || []).map((t) => (
                    <span className="xs-tag" key={t}>
                      {t}
                    </span>
                  ))}
                </div>
              ) : null}
              {identityRows.length ? (
                <dl className="xs-profile__grid">
                  {identityRows.map(([k, v]) => (
                    <div key={k}>
                      <dt>{k}</dt>
                      <dd>{Array.isArray(v) ? v.join('、') : String(v)}</dd>
                    </div>
                  ))}
                </dl>
              ) : null}
            </div>
          ) : null}

          {constraints.length ? (
            <div className="xs-profile__block">
              <div className="xs-profile__title">
                <Icon name="shield" size={15} /> 已确认的硬约束（{constraints.length}）
                <Badge tone="success">已确认</Badge>
              </div>
              <ul className="xs-profile__list">
                {constraints.map((c, i) => (
                  <li key={c.id || i}>
                    <Icon name="check" size={13} />
                    <span>{constraintText(c)}</span>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}

          {assumptions.length ? (
            <div className="xs-profile__block">
              <div className="xs-profile__title">
                <Icon name="info" size={15} /> 假设（{assumptions.length}）
                <Badge tone="warning">未确认 · 不写成已确认</Badge>
              </div>
              <ul className="xs-profile__list">
                {assumptions.map((a, i) => (
                  <li key={a.id || i}>
                    <Icon name="alert" size={13} />
                    <span>
                      {assumptionText(a, i)}
                      {a.confirmed ? <Badge tone="accent">已确认用于基线</Badge> : null}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}

          {unknowns.length ? (
            <div className="xs-profile__block">
              <div className="xs-profile__title">
                <Icon name="help" size={15} /> 未知/待确认（{unknowns.length}）
              </div>
              <ul className="xs-profile__list">
                {unknowns.map((u, i) => (
                  <li key={u.id || u.question_id || i}>
                    <Icon name="alert" size={13} />
                    <span>{unknownText(u, i)}</span>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}

          {showGaps && gaps.length ? (
            <div className="xs-profile__block">
              {onAnswer ? (
                <GapQuestions gaps={gaps} answers={answers} onChange={onAnswer} disabled={disabled} max={maxGaps} highlight={highlightGapIds.length > 0} />
              ) : (
                <Fragment>
                  <div className="xs-profile__title">
                    <Icon name="message" size={15} /> 待澄清问题（{gaps.length}）
                  </div>
                  {gaps.slice(0, maxGaps).map((g, i) => (
                    <div className="xs-gap" key={g.id || i}>
                      <div className="xs-gap__q">
                        {g.blocking ? <Badge tone="warning">阻断 G0</Badge> : null} {g.question || g.label}
                      </div>
                      {g.hint ? <div className="xs-gap__hint">{g.hint}</div> : null}
                      {Array.isArray(g.options) && g.options.length ? <div className="xs-gap__hint">可选：{g.options.join(' / ')}</div> : null}
                    </div>
                  ))}
                </Fragment>
              )}
            </div>
          ) : null}

          {showGaps && !gaps.length && hasAny ? (
            <Notice tone="success">当前没有待澄清的高影响缺口，可在核对画像后确认 G0 并生成方案。</Notice>
          ) : null}

          {(p.notes || []).length ? (
            <div className="xs-profile__block">
              <div className="xs-profile__title">备注</div>
              <ul className="xs-profile__list">
                {p.notes.map((n, i) => (
                  <li key={i}>
                    <Icon name="info" size={13} />
                    <span>{typeof n === 'string' ? n : JSON.stringify(n)}</span>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}

          <ImageCandidates candidates={candidates} />
        </div>
      )}
    </div>
  )
}
