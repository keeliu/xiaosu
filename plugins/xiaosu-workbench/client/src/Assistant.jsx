// 只读数据助手：首页卡片与全局抽屉共用。只调用 POST /assistant/query，不产生任何写操作。
import { useEffect, useRef, useState } from 'react'
import { h, Fragment } from './jsx.js'
import { api } from './api.js'
import { Button, ErrorState, IconButton, Notice, Spinner } from './ui.jsx'
import { Icon } from './icons.jsx'
import { navigateTo } from './util.js'

export const ASSISTANT_CHIPS = [
  { label: '客户数', query: '现在有多少客户？' },
  { label: '进行中需求', query: '当前进行中的需求有哪些？' },
  { label: '待我确认', query: '哪些方案等我确认？' },
  { label: '某产品物性', query: '查询已发布产品的关键物性数据' },
  { label: '任务状态', query: '最近的定时任务运行状态如何？' },
  { label: '知识同步进度', query: '知识库同步和审核进度如何？' },
]

function safeArray(v) {
  if (Array.isArray(v)) return v
  if (v === null || v === undefined || v === '') return []
  return [v]
}

function normalizeTable(t) {
  if (!t) return null
  let cols = t.columns || t.headers || t.fields || []
  let rows = t.rows || t.items || t.data || []
  if (!Array.isArray(rows) || !rows.length) return null
  if (!Array.isArray(cols) || !cols.length) {
    if (typeof rows[0] === 'object' && !Array.isArray(rows[0])) cols = Object.keys(rows[0])
    else return null
  }
  const columns = cols.map((c) => {
    if (typeof c === 'string') return { key: c, label: c }
    return { key: c.key || c.field || c.name || c.label || '', label: c.label || c.title || c.key || c.name || '' }
  })
  const normalizedRows = rows.map((r) => {
    if (Array.isArray(r)) return r
    if (r && typeof r === 'object') return columns.map((c) => (r[c.key] === undefined || r[c.key] === null ? '—' : r[c.key]))
    return [r]
  })
  return { columns, rows: normalizedRows }
}

function normalizeDefs(defs) {
  if (!defs) return []
  if (Array.isArray(defs)) return defs.map((d) => (typeof d === 'string' ? { label: '', text: d } : { label: d.label || d.name || d.title || d.key || '', text: d.text || d.value || d.description || d.content || '' })).filter((d) => d.text)
  if (typeof defs === 'object') return Object.keys(defs).map((k) => ({ label: k, text: defs[k] }))
  return [{ label: '', text: String(defs) }]
}

function normalizeLinks(links) {
  return safeArray(links)
    .map((l) => {
      if (typeof l === 'string') return { label: l, href: l }
      return { label: l.label || l.title || l.name || '查看', href: l.href || l.url || l.path || l.link || '' }
    })
    .filter((l) => l.href)
}

function normalizeFollowUps(v) {
  return safeArray(v)
    .map((x) => (typeof x === 'string' ? x : x.label || x.question || x.query || x.text || ''))
    .filter(Boolean)
}

function scopeText(scope) {
  if (!scope) return ''
  if (typeof scope === 'string') return scope
  if (typeof scope === 'object') {
    if (scope.role_label || scope.role) {
      return `${scope.role_label || scope.role}${scope.tenant_id ? ` · 租户 ${scope.tenant_id}` : ''}`
    }
    return Object.keys(scope)
      .map((k) => `${k}: ${typeof scope[k] === 'object' ? JSON.stringify(scope[k]) : scope[k]}`)
      .join(' · ')
  }
  return String(scope)
}

function FollowLink({ href, label, ctx }) {
  const raw = String(href || '')
  if (/^https?:\/\//i.test(raw)) {
    return (
      <a href={raw} target="_blank" rel="noopener noreferrer" className="xs-btn xs-btn--secondary xs-btn--compact">
        {label}
        <Icon name="external" size={13} />
      </a>
    )
  }
  if (!raw || raw.startsWith('javascript:')) return null
  let target = raw.startsWith('#') ? raw.slice(1) : raw
  if (!target.startsWith('/')) target = `/${target}`
  return (
    <a
      href={`#${target}`}
      className="xs-btn xs-btn--secondary xs-btn--compact"
      onClick={(e) => {
        e.preventDefault()
        if (ctx && ctx.navigate) ctx.navigate(target)
        else navigateTo(target)
      }}
    >
      {label}
      <Icon name="arrowRight" size={13} />
    </a>
  )
}

export function AssistantAnswer({ result, ctx, onFollowUp }) {
  if (!result) return null
  const r = result.result && typeof result.result === 'object' && !result.answer ? result.result : result
  const answer = r.answer || r.summary || r.text || r.message || r.content || ''
  const defs = normalizeDefs(r.definitions || r.definition || r.notes || r.caliber || r.metrics_definition)
  const table = normalizeTable(r.table || r.data_table || r.rows_table || (r.columns && r.rows ? r : null))
  const links = normalizeLinks(r.links || r.actions || r.references)
  const followUps = normalizeFollowUps(r.follow_ups || r.follow_ups_questions || r.followup_questions || r.follow_up_questions || r.followups || r.suggestions || r.next_questions)
  const notice = r.notice || r.denied_reason || r.no_data_reason || (r.permission_denied ? '当前账号无权查看该数据。' : r.no_data ? '权限范围内没有匹配的数据。' : '')
  const clarify = r.clarification || r.clarify_question || r.clarification_question || ''
  const mode = r.mode || r.engine || result.mode || ''
  const trace = r.trace_id || result.trace_id || ''
  const scope = r.scope || r.permission_scope || ''
  const win = r.time_window || r.window || r.time_range || ''
  return (
    <div className="xs-assistant__result" aria-live="polite">
      <div className="xs-assistant__result-head">
        <Icon name="bot" size={16} />
        <span className="xs-small xs-strong">数据助手</span>
        {mode ? <span className="xs-tag">模式 {mode}</span> : null}
        {scope ? <span className="xs-tag">范围 {scopeText(scope)}</span> : null}
        {win ? <span className="xs-tag">时间窗 {typeof win === 'string' ? win : JSON.stringify(win)}</span> : null}
      </div>
      {notice && !answer ? <Notice tone="warning">{notice}</Notice> : null}
      {clarify ? <Notice tone="info" title="需要先澄清">{clarify}</Notice> : null}
      {answer ? <div className="xs-assistant__answer">{answer}</div> : null}
      {defs.length ? (
        <div className="xs-assistant__defs">
          {defs.map((d, i) => (
            <div key={i}>
              {d.label ? <strong>{d.label}：</strong> : null}
              <span>{typeof d.text === 'string' ? d.text : JSON.stringify(d.text)}</span>
            </div>
          ))}
        </div>
      ) : null}
      {table ? (
        <div className="xs-table-wrap xs-assistant__table" role="region" aria-label="助手查询结果表格" tabIndex={0}>
          <table className="xs-table xs-table--compact">
            <thead>
              <tr>
                {table.columns.map((c, i) => (
                  <th key={i} scope="col">
                    {c.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {table.rows.map((row, ri) => (
                <tr key={ri}>
                  {row.map((cell, ci) => (
                    <td key={ci}>{cell === null || cell === undefined || cell === '' ? '—' : typeof cell === 'object' ? JSON.stringify(cell) : String(cell)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
      {links.length ? (
        <div className="xs-assistant__links">
          {links.map((l, i) => (
            <FollowLink key={i} href={l.href} label={l.label} ctx={ctx} />
          ))}
        </div>
      ) : null}
      {followUps.length && onFollowUp ? (
        <div>
          <div className="xs-small xs-muted" style={{ marginBottom: 4 }}>
            可以继续问
          </div>
          <div className="xs-assistant__chips">
            {followUps.map((q, i) => (
              <button key={i} type="button" className="xs-chip" onClick={() => onFollowUp(q)}>
                <Icon name="sparkle" size={12} />
                {q}
              </button>
            ))}
          </div>
        </div>
      ) : null}
      <div className="xs-assistant__foot">
        <span>只读查询 · 不执行写操作</span>
        {trace ? <span>trace {trace}</span> : null}
      </div>
    </div>
  )
}

export function AssistantPanel({ ctx, seed, autoFocus = false, onClose, heading }) {
  const [query, setQuery] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [result, setResult] = useState(null)
  const taRef = useRef(null)
  const seq = useRef(0)

  useEffect(() => {
    if (seed !== undefined && seed !== null && seed !== '') {
      setQuery(String(seed))
      if (autoFocus) window.setTimeout(() => taRef.current && taRef.current.focus(), 60)
    }
  }, [seed, autoFocus])

  const ask = async (text) => {
    const q = String(text !== undefined ? text : query).trim()
    if (!q) {
      setError({ _local: true, message: '请输入要查询的问题，例如“本月新增了多少客户？”' })
      return
    }
    const my = ++seq.current
    setLoading(true)
    setError(null)
    try {
      const data = await api.assistantQuery(q)
      if (my === seq.current) setResult(data || {})
    } catch (e) {
      if (my === seq.current) {
        setError(e)
        setResult(null)
      }
    } finally {
      if (my === seq.current) setLoading(false)
    }
  }

  const submit = (e) => {
    if (e) e.preventDefault()
    ask()
  }

  return (
    <div className="xs-assistant">
      {heading ? (
        <div className="xs-row xs-row--between">
          <div className="xs-aside__title">
            <Icon name="bot" size={16} />
            {heading}
          </div>
          {onClose ? <IconButton icon="close" label="关闭数据助手" onClick={onClose} /> : null}
        </div>
      ) : null}
      <div className="xs-assistant__chips" aria-label="快捷问题">
        {ASSISTANT_CHIPS.map((c) => (
          <button key={c.label} type="button" className="xs-chip" onClick={() => { setQuery(c.query); ask(c.query) }} disabled={loading}>
            {c.label}
          </button>
        ))}
      </div>
      <form className="xs-assistant__form" onSubmit={submit}>
        <label className="xs-sr-only" htmlFor="xs-assistant-input">
          向数据助手提问
        </label>
        <div className="xs-assistant__input-row">
          <textarea
            id="xs-assistant-input"
            ref={taRef}
            className="xs-textarea"
            rows={2}
            placeholder="问一个只读数据问题，例如：哪些方案等我确认？"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
                e.preventDefault()
                ask()
              }
            }}
          />
          <Button variant="primary" type="submit" icon="send" loading={loading} disabled={loading}>
            提问
          </Button>
        </div>
        <div className="xs-small xs-tertiary">
          按 Ctrl/⌘ + Enter 发送。助手只读，不会创建、修改或删除任何数据；无权限与无数据会分别说明。
        </div>
      </form>
      {error ? (
        error._local ? (
          <Notice tone="warning">{error.message}</Notice>
        ) : (
          <ErrorState error={error} title="查询失败" compact onRetry={() => ask()} />
        )
      ) : null}
      {loading && !result ? (
        <div className="xs-row xs-small xs-muted" role="status" aria-live="polite">
          <Spinner size={14} /> 正在按当前账号权限查询…
        </div>
      ) : null}
      {result ? (
        <AssistantAnswer
          result={result}
          ctx={ctx}
          onFollowUp={(q) => {
            setQuery(q)
            ask(q)
          }}
        />
      ) : null}
    </div>
  )
}
