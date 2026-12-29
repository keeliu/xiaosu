// 共享 UI 组件：按钮、表单、Modal、Drawer、Toast、Tabs、表格/分页、状态组件、菜单、报告预览。
// 所有类名以 xs- 为前缀；不使用宿主 UI 组件包。
import { useEffect, useId, useMemo, useRef, useState } from 'react'
import { h, Fragment } from './jsx.js'
import { Icon } from './icons.jsx'
import { errorText, errorMeta } from './api.js'
import { setBodyClass, statusInfo, initials } from './util.js'

export function cx(...parts) {
  return parts.filter(Boolean).join(' ')
}

// ---------------- 按钮 ----------------

export function Button({
  variant = 'secondary',
  size = 'md',
  icon,
  iconRight,
  loading = false,
  disabled = false,
  children,
  className = '',
  type = 'button',
  title,
  ...rest
}) {
  const cls = cx('xs-btn', `xs-btn--${variant}`, size === 'sm' ? 'xs-btn--compact' : '', className)
  return (
    <button
      type={type}
      className={cls}
      disabled={disabled || loading}
      aria-busy={loading ? 'true' : undefined}
      title={title}
      {...rest}
    >
      {loading ? <Spinner size={14} /> : icon ? <Icon name={icon} size={16} /> : null}
      {children !== undefined && children !== null && children !== false ? <span className="xs-btn__label">{children}</span> : null}
      {iconRight && !loading ? <Icon name={iconRight} size={16} /> : null}
    </button>
  )
}

export function IconButton({ icon, label, onClick, size = 18, className = '', disabled, variant = 'ghost', ...rest }) {
  return (
    <button
      type="button"
      className={cx('xs-icon-btn', `xs-icon-btn--${variant}`, className)}
      aria-label={label}
      title={label}
      onClick={onClick}
      disabled={disabled}
      {...rest}
    >
      <Icon name={icon} size={size} />
    </button>
  )
}

export function Spinner({ size = 16, label }) {
  return (
    <span className="xs-spinner" style={{ width: size, height: size }} role={label ? 'status' : undefined} aria-label={label || undefined} aria-hidden={label ? undefined : 'true'} />
  )
}

// ---------------- 徽标 / 胶囊 ----------------

export function Badge({ tone = 'neutral', children, icon, className = '', title }) {
  return (
    <span className={cx('xs-badge', `xs-badge--${tone}`, className)} title={title}>
      {icon ? <Icon name={icon} size={12} /> : <span className="xs-badge__dot" aria-hidden="true" />}
      <span>{children}</span>
    </span>
  )
}

export function StatusBadge({ map, status, fallback, title }) {
  const info = statusInfo(map, status, fallback)
  return (
    <Badge tone={info.tone} title={title}>
      {info.label}
    </Badge>
  )
}

export function Pill({ selected = false, onClick, children, className = '', ...rest }) {
  return (
    <button
      type="button"
      className={cx('xs-pill', selected ? 'xs-pill--selected' : '', className)}
      aria-pressed={selected ? 'true' : 'false'}
      onClick={onClick}
      {...rest}
    >
      {children}
    </button>
  )
}

export function Tag({ children, tone = 'neutral', title }) {
  return (
    <span className={cx('xs-tag', `xs-tag--${tone}`)} title={title}>
      {children}
    </span>
  )
}

// ---------------- 表单 ----------------

export const Input = (props) => {
  const { invalid, className = '', ...rest } = props
  return <input className={cx('xs-input', className)} aria-invalid={invalid ? 'true' : undefined} {...rest} />
}

export const Textarea = (props) => {
  const { invalid, className = '', rows = 4, ...rest } = props
  return <textarea className={cx('xs-textarea', className)} rows={rows} aria-invalid={invalid ? 'true' : undefined} {...rest} />
}

export const Select = (props) => {
  const { invalid, className = '', children, ...rest } = props
  return (
    <select className={cx('xs-select', className)} aria-invalid={invalid ? 'true' : undefined} {...rest}>
      {children}
    </select>
  )
}

export function Field({ label, htmlFor, required, error, hint, children, className = '', hideLabel, action }) {
  const errorId = error ? `${htmlFor || 'xs-field'}-error` : undefined
  const hintId = hint ? `${htmlFor || 'xs-field'}-hint` : undefined
  return (
    <div className={cx('xs-field', error ? 'xs-field--error' : '', className)}>
      {!hideLabel ? (
        <div className="xs-field__top">
          <label className="xs-field__label" htmlFor={htmlFor}>
            {label}
            {required ? <span className="xs-field__req" aria-hidden="true"> *</span> : null}
          </label>
          {action}
        </div>
      ) : null}
      {children}
      {hint ? (
        <div className="xs-field__hint" id={hintId}>
          {hint}
        </div>
      ) : null}
      {error ? (
        <div className="xs-field__error" id={errorId} role="alert">
          <Icon name="alert" size={13} />
          <span>{error}</span>
        </div>
      ) : null}
    </div>
  )
}

export function Checkbox({ checked, onChange, label, disabled, hint, id, ...rest }) {
  return (
    <label className={cx('xs-check', disabled ? 'is-disabled' : '')} htmlFor={id}>
      <input
        id={id}
        type="checkbox"
        checked={!!checked}
        disabled={disabled}
        onChange={(e) => onChange && onChange(e.target.checked, e)}
        {...rest}
      />
      <span className="xs-check__label">
        {label}
        {hint ? <span className="xs-check__hint">{hint}</span> : null}
      </span>
    </label>
  )
}

export function Switch({ checked, onChange, label, disabled, id, describedBy }) {
  return (
    <label className={cx('xs-switch', disabled ? 'is-disabled' : '')} htmlFor={id}>
      <input
        id={id}
        type="checkbox"
        role="switch"
        className="xs-switch__input"
        checked={!!checked}
        disabled={disabled}
        aria-describedby={describedBy}
        onChange={(e) => onChange && onChange(e.target.checked, e)}
      />
      <span className="xs-switch__track" aria-hidden="true">
        <span className="xs-switch__thumb" />
      </span>
      {label ? <span className="xs-switch__label">{label}</span> : null}
    </label>
  )
}

// ---------------- 页面/卡片/状态 ----------------

export function PageHeader({ eyebrow, title, description, actions, children, back }) {
  return (
    <header className="xs-page-header">
      <div className="xs-page-header__main">
        {back ? (
          <button type="button" className="xs-back" onClick={back.onClick}>
            <Icon name="arrowLeft" size={14} />
            {back.label || '返回'}
          </button>
        ) : null}
        {eyebrow ? <div className="xs-eyebrow">{eyebrow}</div> : null}
        <h1 className="xs-page-header__title">{title}</h1>
        {description ? <p className="xs-page-header__desc">{description}</p> : null}
        {children}
      </div>
      {actions ? <div className="xs-page-header__actions">{actions}</div> : null}
    </header>
  )
}

export function Card({ title, subtitle, actions, children, className = '', bodyClassName = '', as = 'section', pad = true, ...rest }) {
  const Tag = as
  return (
    <Tag className={cx('xs-card', pad ? '' : 'xs-card--flush', className)} {...rest}>
      {title || actions ? (
        <div className="xs-card__head">
          <div className="xs-card__heading">
            {title ? <h2 className="xs-card__title">{title}</h2> : null}
            {subtitle ? <p className="xs-card__subtitle">{subtitle}</p> : null}
          </div>
          {actions ? <div className="xs-card__actions">{actions}</div> : null}
        </div>
      ) : null}
      <div className={bodyClassName}>{children}</div>
    </Tag>
  )
}

export function Skeleton({ width, height = 12, radius = 6, className = '', style }) {
  return (
    <span
      className={cx('xs-skeleton', className)}
      style={{ width: width === undefined ? '100%' : width, height, borderRadius: radius, ...(style || {}) }}
      aria-hidden="true"
    />
  )
}

export function LoadingBlock({ label = '正在加载…', rows = 3 }) {
  return (
    <div className="xs-loading-block" role="status" aria-live="polite" aria-label={label}>
      <span className="xs-sr-only">{label}</span>
      {Array.from({ length: rows }).map((_, i) => (
        <div className="xs-loading-block__row" key={i}>
          <Skeleton width={i === 0 ? '38%' : `${60 + ((i * 13) % 28)}%`} height={i === 0 ? 16 : 12} />
          <Skeleton width="100%" height={10} />
        </div>
      ))}
    </div>
  )
}

export function EmptyState({ icon = 'inbox', title, description, action, children, compact = false, tone = 'neutral' }) {
  return (
    <div className={cx('xs-empty', compact ? 'xs-empty--compact' : '', `xs-empty--${tone}`)}>
      <div className="xs-empty__icon" aria-hidden="true">
        <Icon name={icon} size={24} />
      </div>
      <div className="xs-empty__title">{title}</div>
      {description ? <p className="xs-empty__desc">{description}</p> : null}
      {action ? <div className="xs-empty__action">{action}</div> : null}
      {children}
    </div>
  )
}

export function ErrorState({ error, onRetry, title = '加载失败', compact = false, children }) {
  const msg = typeof error === 'string' ? error : errorText(error)
  const meta = typeof error === 'string' ? '' : errorMeta(error)
  return (
    <div className={cx('xs-error-state', compact ? 'xs-error-state--compact' : '')} role="alert">
      <div className="xs-error-state__icon" aria-hidden="true">
        <Icon name="alert" size={22} />
      </div>
      <div className="xs-error-state__body">
        <div className="xs-error-state__title">{title}</div>
        <p className="xs-error-state__msg">{msg}</p>
        {meta ? <p className="xs-error-state__meta">{meta}</p> : null}
        {children}
        {onRetry ? (
          <div className="xs-error-state__actions">
            <Button icon="refresh" onClick={onRetry}>
              重试
            </Button>
          </div>
        ) : null}
      </div>
    </div>
  )
}

export function Notice({ tone = 'info', title, children, icon, action, onClose, className = '' }) {
  const ico = icon || (tone === 'danger' ? 'alert' : tone === 'warning' ? 'alert' : tone === 'success' ? 'checkCircle' : 'info')
  return (
    <div className={cx('xs-notice', `xs-notice--${tone}`, className)} role={tone === 'danger' ? 'alert' : 'note'}>
      <span className="xs-notice__icon" aria-hidden="true">
        <Icon name={ico} size={16} />
      </span>
      <div className="xs-notice__body">
        {title ? <div className="xs-notice__title">{title}</div> : null}
        {children ? <div className="xs-notice__content">{children}</div> : null}
        {action ? <div className="xs-notice__action">{action}</div> : null}
      </div>
      {onClose ? <IconButton icon="close" label="关闭提示" onClick={onClose} size={16} /> : null}
    </div>
  )
}

export function Progress({ value, tone = 'info', label, showValue = true, height, className = '' }) {
  const raw = Number(value)
  const pct = isNaN(raw) ? 0 : Math.max(0, Math.min(100, raw))
  return (
    <div className={cx('xs-progress-wrap', className)}>
      {label || showValue ? (
        <div className="xs-progress-head">
          {label ? <span className="xs-progress-label">{label}</span> : <span />}
          {showValue ? <span className="xs-progress-value">{Math.round(pct)}%</span> : null}
        </div>
      ) : null}
      <div
        className={cx('xs-progress', `xs-progress--${tone}`)}
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(pct)}
        aria-label={label || '进度'}
        style={height ? { height } : undefined}
      >
        <span className="xs-progress__bar" style={{ width: `${pct}%` }} />
      </div>
    </div>
  )
}

export function Tabs({ tabs, active, onChange, label = '页面标签', className = '', right }) {
  return (
    <div className={cx('xs-tabs-row', className)}>
      <div className="xs-tabs" role="tablist" aria-label={label}>
        {tabs.map((t) => {
          const id = t.id
          const selected = active === id
          return (
            <button
              key={id}
              type="button"
              role="tab"
              id={`xs-tab-${id}`}
              aria-selected={selected ? 'true' : 'false'}
              aria-controls={t.panelId || `xs-tabpanel-${id}`}
              tabIndex={selected ? 0 : -1}
              className={cx('xs-tab', selected ? 'xs-tab--active' : '')}
              onClick={() => onChange(id)}
              onKeyDown={(e) => {
                if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return
                e.preventDefault()
                const idx = tabs.findIndex((x) => x.id === active)
                const next = tabs[(idx + (e.key === 'ArrowRight' ? 1 : tabs.length - 1)) % tabs.length]
                if (next) {
                  onChange(next.id)
                  window.setTimeout(() => {
                    const el = document.getElementById(`xs-tab-${next.id}`)
                    if (el) el.focus()
                  }, 0)
                }
              }}
            >
              {t.icon ? <Icon name={t.icon} size={16} /> : null}
              <span>{t.label}</span>
              {t.count !== undefined && t.count !== null ? <span className="xs-tab__count">{t.count}</span> : null}
            </button>
          )
        })}
      </div>
      {right ? <div className="xs-tabs-row__right">{right}</div> : null}
    </div>
  )
}

export function Pagination({ page = 1, pageSize = 20, total = 0, onChange, onPageSize, pageSizes = [20, 50, 100], label = '分页' }) {
  const totalPages = Math.max(1, Math.ceil((Number(total) || 0) / (Number(pageSize) || 20)))
  const cur = Math.min(Math.max(1, Number(page) || 1), totalPages)
  return (
    <nav className="xs-pagination" aria-label={label}>
      <div className="xs-pagination__info">
        共 <strong>{Number(total) || 0}</strong> 条 · 第 {cur} / {totalPages} 页
      </div>
      <div className="xs-pagination__controls">
        {onPageSize ? (
          <label className="xs-pagination__size">
            <span>每页</span>
            <Select value={String(pageSize)} onChange={(e) => onPageSize(Number(e.target.value))} aria-label="每页条数">
              {pageSizes.map((s) => (
                <option key={s} value={s}>
                  {s} 条
                </option>
              ))}
            </Select>
          </label>
        ) : null}
        <Button size="sm" icon="chevronLeft" disabled={cur <= 1} onClick={() => onChange && onChange(cur - 1)}>
          上一页
        </Button>
        <Button size="sm" iconRight="chevronRight" disabled={cur >= totalPages} onClick={() => onChange && onChange(cur + 1)}>
          下一页
        </Button>
      </div>
    </nav>
  )
}

export function Stepper({ steps, current = 1, label = '步骤' }) {
  return (
    <ol className="xs-steps" aria-label={label}>
      {steps.map((s, i) => {
        const n = i + 1
        const state = n < current ? 'done' : n === current ? 'current' : 'todo'
        return (
          <li key={n} className={cx('xs-step', `xs-step--${state}`)} aria-current={state === 'current' ? 'step' : undefined}>
            <span className="xs-step__num">{state === 'done' ? <Icon name="check" size={13} /> : n}</span>
            <span className="xs-step__label">{s}</span>
          </li>
        )
      })}
    </ol>
  )
}

export function Avatar({ name, size = 32, title }) {
  const s = typeof size === 'number' ? `${size}px` : size
  return (
    <span className="xs-avatar" style={{ width: s, height: s, fontSize: Math.max(11, Number(size) * 0.36 || 12) }} aria-hidden={title ? undefined : 'true'} aria-label={title || undefined} title={title || undefined}>
      {initials(name)}
    </span>
  )
}

export function CopyText({ text, label = '复制', className = '' }) {
  const [done, setDone] = useState(false)
  return (
    <button
      type="button"
      className={cx('xs-copy', className)}
      title={label}
      aria-label={label}
      onClick={async () => {
        try {
          if (navigator.clipboard && navigator.clipboard.writeText) await navigator.clipboard.writeText(String(text || ''))
          setDone(true)
          window.setTimeout(() => setDone(false), 1600)
        } catch (e) {
          /* ignore */
        }
      }}
    >
      <Icon name={done ? 'check' : 'copy'} size={13} />
      <span className="xs-sr-only">{done ? '已复制' : label}</span>
    </button>
  )
}

// ---------------- 弹窗 / 抽屉 焦点管理 ----------------

const dialogStack = []
let lockCount = 0

function lockScroll() {
  lockCount += 1
  setBodyClass(true)
}
function unlockScroll() {
  lockCount = Math.max(0, lockCount - 1)
  if (lockCount === 0) setBodyClass(false)
}

const FOCUSABLE =
  'a[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'

function getFocusable(root) {
  if (!root) return []
  return Array.from(root.querySelectorAll(FOCUSABLE)).filter((el) => el.offsetParent !== null || el === document.activeElement)
}

function useDialog(open, onEscape, containerRef) {
  const escRef = useRef(onEscape)
  escRef.current = onEscape
  useEffect(() => {
    if (!open) return undefined
    const id = Symbol('dialog')
    dialogStack.push(id)
    const prev = document.activeElement
    lockScroll()
    const timer = window.setTimeout(() => {
      const root = containerRef.current
      if (!root) return
      const target = root.querySelector('[data-autofocus]') || getFocusable(root)[0] || root
      if (target && target.focus) {
        try {
          target.focus({ preventScroll: false })
        } catch (e) {
          target.focus()
        }
      }
    }, 40)
    const onKey = (e) => {
      if (dialogStack[dialogStack.length - 1] !== id) return
      const root = containerRef.current
      if (!root) return
      if (e.key === 'Escape') {
        e.preventDefault()
        e.stopPropagation()
        if (escRef.current) escRef.current()
        return
      }
      if (e.key === 'Tab') {
        const items = getFocusable(root)
        if (!items.length) {
          e.preventDefault()
          root.focus()
          return
        }
        const first = items[0]
        const last = items[items.length - 1]
        const activeEl = document.activeElement
        if (e.shiftKey) {
          if (activeEl === first || !root.contains(activeEl)) {
            e.preventDefault()
            last.focus()
          }
        } else if (activeEl === last || !root.contains(activeEl)) {
          e.preventDefault()
          first.focus()
        }
      }
    }
    document.addEventListener('keydown', onKey, true)
    return () => {
      window.clearTimeout(timer)
      document.removeEventListener('keydown', onKey, true)
      const idx = dialogStack.indexOf(id)
      if (idx >= 0) dialogStack.splice(idx, 1)
      unlockScroll()
      if (prev && prev.focus && document.contains(prev)) {
        try {
          prev.focus()
        } catch (e) {
          /* ignore */
        }
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open])
}

function useUnsavedGuard({ dirty, onSaveDraft, onClose }) {
  const [confirming, setConfirming] = useState(false)
  const [saving, setSaving] = useState(false)
  useEffect(() => {
    if (!confirming) return
    // 数据变异后 dirty 变 false 时自动恢复
  }, [confirming])
  const requestClose = () => {
    if (dirty) {
      if (onSaveDraft) {
        setConfirming(true)
        return
      }
    }
    if (onClose) onClose()
  }
  const confirmButtons = confirming ? (
    <div className="xs-guard" role="alertdialog" aria-label="未保存内容确认">
      <div className="xs-guard__icon" aria-hidden="true">
        <Icon name="alert" size={22} />
      </div>
      <h3 className="xs-guard__title">有未保存的内容</h3>
      <p className="xs-guard__desc">关闭后本次填写的内容会丢失。可以保存草稿后关闭，或继续编辑。</p>
      <div className="xs-guard__actions">
        <Button onClick={() => setConfirming(false)} disabled={saving}>
          继续编辑
        </Button>
        {onSaveDraft ? (
          <Button
            variant="primary"
            loading={saving}
            onClick={async () => {
              setSaving(true)
              try {
                const ok = await onSaveDraft()
                if (ok !== false) {
                  setConfirming(false)
                  if (onClose) onClose()
                }
              } catch (e) {
                /* 由调用方 Toast 提示；保留在确认界面 */
              } finally {
                setSaving(false)
              }
            }}
          >
            保存草稿并关闭
          </Button>
        ) : null}
        <Button
          variant="danger"
          disabled={saving}
          onClick={() => {
            setConfirming(false)
            if (onClose) onClose()
          }}
        >
          放弃并关闭
        </Button>
      </div>
    </div>
  ) : null
  return { confirming, requestClose, confirmView: confirmButtons, setConfirming, saving }
}

export function Modal({
  open,
  title,
  subtitle,
  children,
  footer,
  onClose,
  size = 'wide',
  labelledBy,
  icon,
  dirty = false,
  onSaveDraft,
  discardLabel,
  className = '',
  bodyClassName = '',
  hideClose = false,
  guardTitle,
}) {
  const ref = useRef(null)
  const titleId = useId()
  const guard = useUnsavedGuard({ dirty, onSaveDraft, onClose: () => onClose && onClose() })
  useDialog(open, () => {
    if (guard.confirming) guard.setConfirming(false)
    else guard.requestClose()
  }, ref)
  if (!open) return null
  return (
    <div className={cx('xs-overlay', 'xs-overlay--dialog')} role="presentation">
      <div
        ref={ref}
        className={cx('xs-dialog', `xs-dialog--${size}`, className)}
        role="dialog"
        aria-modal="true"
        aria-labelledby={labelledBy || titleId}
        tabIndex={-1}
      >
        {guard.confirming ? (
          guard.confirmView
        ) : (
          <Fragment>
            <div className="xs-dialog__head">
              <div className="xs-dialog__heading">
                {icon ? (
                  <span className="xs-dialog__icon" aria-hidden="true">
                    <Icon name={icon} size={20} />
                  </span>
                ) : null}
                <div>
                  <h2 className="xs-dialog__title" id={titleId}>
                    {title}
                  </h2>
                  {subtitle ? <p className="xs-dialog__subtitle">{subtitle}</p> : null}
                </div>
              </div>
              {!hideClose ? <IconButton icon="close" label="关闭对话框" onClick={guard.requestClose} /> : null}
            </div>
            <div className={cx('xs-dialog__body', bodyClassName)}>{children}</div>
            {footer ? <div className="xs-dialog__footer">{footer}</div> : null}
          </Fragment>
        )}
      </div>
    </div>
  )
}

export function Drawer({
  open,
  title,
  subtitle,
  children,
  footer,
  onClose,
  size = 'md',
  dirty = false,
  onSaveDraft,
  labelledBy,
  icon,
  bodyClassName = '',
}) {
  const ref = useRef(null)
  const titleId = useId()
  const guard = useUnsavedGuard({ dirty, onSaveDraft, onClose: () => onClose && onClose() })
  useDialog(open, () => {
    if (guard.confirming) guard.setConfirming(false)
    else guard.requestClose()
  }, ref)
  if (!open) return null
  return (
    <div className="xs-overlay xs-overlay--drawer" role="presentation" onMouseDown={(e) => e.target === e.currentTarget && guard.requestClose()}>
      <aside
        ref={ref}
        className={cx('xs-drawer', `xs-drawer--${size}`)}
        role="dialog"
        aria-modal="true"
        aria-labelledby={labelledBy || titleId}
        tabIndex={-1}
      >
        {guard.confirming ? (
          guard.confirmView
        ) : (
          <Fragment>
            <div className="xs-drawer__head">
              <div className="xs-drawer__heading">
                {icon ? (
                  <span className="xs-drawer__icon" aria-hidden="true">
                    <Icon name={icon} size={18} />
                  </span>
                ) : null}
                <div>
                  <h2 className="xs-drawer__title" id={titleId}>
                    {title}
                  </h2>
                  {subtitle ? <p className="xs-drawer__subtitle">{subtitle}</p> : null}
                </div>
              </div>
              <IconButton icon="close" label="关闭抽屉" onClick={guard.requestClose} />
            </div>
            <div className={cx('xs-drawer__body', bodyClassName)}>{children}</div>
            {footer ? <div className="xs-drawer__footer">{footer}</div> : null}
          </Fragment>
        )}
      </aside>
    </div>
  )
}

export function ConfirmDialog({
  open,
  title,
  children,
  message,
  confirmLabel = '确认',
  cancelLabel = '取消',
  tone = 'primary',
  loading = false,
  onConfirm,
  onClose,
  icon = 'alert',
}) {
  return (
    <Modal
      open={open}
      title={title}
      onClose={onClose}
      size="confirm"
      icon={icon}
      footer={
        <Fragment>
          <Button onClick={onClose} disabled={loading}>
            {cancelLabel}
          </Button>
          <Button variant={tone} loading={loading} onClick={onConfirm}>
            {confirmLabel}
          </Button>
        </Fragment>
      }
    >
      {message ? <p className="xs-confirm__msg">{message}</p> : null}
      {children}
    </Modal>
  )
}

// ---------------- 菜单 ----------------

export function ActionsMenu({ items = [], label = '更多操作', icon = 'more', align = 'right', buttonLabel, variant = 'secondary', size = 'md', className = '' }) {
  const [open, setOpen] = useState(false)
  const ref = useRef(null)
  useEffect(() => {
    if (!open) return undefined
    const onDoc = (e) => {
      if (ref.current && !ref.current.contains(e.target)) setOpen(false)
    }
    const onKey = (e) => {
      if (e.key === 'Escape') {
        setOpen(false)
        const btn = ref.current && ref.current.querySelector('button')
        if (btn) btn.focus()
      }
    }
    document.addEventListener('mousedown', onDoc)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onDoc)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])
  const visible = items.filter(Boolean)
  if (!visible.length) return null
  return (
    <div className={cx('xs-menu-wrap', className)} ref={ref}>
      {buttonLabel ? (
        <Button size={size} icon={icon} iconRight="chevronDown" aria-haspopup="menu" aria-expanded={open ? 'true' : 'false'} onClick={() => setOpen((v) => !v)}>
          {buttonLabel}
        </Button>
      ) : (
        <IconButton icon={icon} label={label} aria-haspopup="menu" aria-expanded={open ? 'true' : 'false'} onClick={() => setOpen((v) => !v)} />
      )}
      {open ? (
        <div className={cx('xs-menu', align === 'left' ? 'xs-menu--left' : '')} role="menu" aria-label={label}>
          {visible.map((it, i) =>
            it.divider ? (
              <div className="xs-menu__divider" key={`d${i}`} role="separator" />
            ) : (
              <button
                key={it.key || it.label || i}
                type="button"
                role="menuitem"
                className={cx('xs-menu__item', it.danger ? 'xs-menu__item--danger' : '')}
                disabled={it.disabled}
                title={it.title || it.hint}
                onClick={() => {
                  setOpen(false)
                  if (it.onClick) it.onClick()
                }}
              >
                {it.icon ? <Icon name={it.icon} size={16} /> : null}
                <span className="xs-menu__text">
                  {it.label}
                  {it.hint ? <span className="xs-menu__hint">{it.hint}</span> : null}
                </span>
              </button>
            ),
          )}
        </div>
      ) : null}
    </div>
  )
}

// ---------------- Toast ----------------

export function Toaster({ toasts, onDismiss }) {
  return (
    <div className="xs-toaster" aria-live="polite" aria-atomic="false">
      {toasts.map((t) => (
        <div key={t.id} className={cx('xs-toast', `xs-toast--${t.kind || 'info'}`)} role={t.kind === 'error' ? 'alert' : 'status'}>
          <span className="xs-toast__icon" aria-hidden="true">
            <Icon name={t.kind === 'error' ? 'xCircle' : t.kind === 'success' ? 'checkCircle' : t.kind === 'warning' ? 'alert' : 'info'} size={18} />
          </span>
          <div className="xs-toast__body">
            <div className="xs-toast__msg">{t.message}</div>
            {t.detail ? <div className="xs-toast__detail">{t.detail}</div> : null}
          </div>
          <IconButton icon="close" label="关闭通知" size={15} onClick={() => onDismiss && onDismiss(t.id)} />
        </div>
      ))}
    </div>
  )
}

// ---------------- 报告 iframe ----------------

export function ReportPreview({ src, title = 'HTML 报告预览', onRetry, onOpen, onDownload, height = 560, note, className = '', emptyText }) {
  const [state, setState] = useState(src ? 'loading' : 'empty')
  const [nonce, setNonce] = useState(0)
  const iframeRef = useRef(null)
  useEffect(() => {
    setState(src ? 'loading' : 'empty')
  }, [src, nonce])
  if (!src) {
    return (
      <div className={cx('xs-report-frame xs-report-frame--empty', className)}>
        <EmptyState icon="file" title={emptyText || '报告尚未生成'} description="生成方案后，这里会显示服务端渲染的 HTML 报告预览。" action={onRetry ? <Button icon="refresh" onClick={onRetry}>重试生成</Button> : null} compact />
      </div>
    )
  }
  return (
    <div className={cx('xs-report-frame', className)}>
      <div className="xs-report-frame__bar">
        <div className="xs-report-frame__status" role="status" aria-live="polite">
          {state === 'loading' ? <Fragment><Spinner size={14} /> 报告加载中…</Fragment> : null}
          {state === 'ready' ? <Fragment><Icon name="checkCircle" size={14} /> 报告已加载（沙箱内只读预览）</Fragment> : null}
          {state === 'error' ? <Fragment><Icon name="alert" size={14} /> 报告加载失败或被浏览器拦截</Fragment> : null}
        </div>
        <div className="xs-report-frame__actions">
          {onOpen ? <Button size="sm" icon="external" onClick={onOpen}>新窗口打开</Button> : null}
          {onDownload ? <Button size="sm" icon="download" onClick={onDownload}>下载</Button> : null}
          <Button
            size="sm"
            icon="refresh"
            onClick={() => {
              setNonce((n) => n + 1)
              setState('loading')
              if (onRetry) onRetry()
            }}
          >
            重试
          </Button>
        </div>
      </div>
      {state === 'error' ? (
        <div className="xs-report-frame__fallback">
          <ErrorState
            title="报告未能在内嵌预览中显示"
            error="可能是报告仍在生成、访问密钥已失效，或浏览器阻止了内嵌页面。可重试，或使用“新窗口打开”/“下载”查看。"
            onRetry={() => {
              setNonce((n) => n + 1)
              setState('loading')
            }}
            compact
          />
        </div>
      ) : null}
      <iframe
        key={nonce}
        ref={iframeRef}
        className={cx('xs-report-frame__iframe', state === 'error' ? 'is-hidden' : '')}
        src={src}
        title={title}
        sandbox="allow-popups allow-popups-to-escape-sandbox"
        referrerPolicy="no-referrer"
        loading="lazy"
        onLoad={() => {
          // 某些环境下错误页也会触发 load；用 contentWindow 可访问性辅助判断不可靠，因此只标记已加载。
          setState('ready')
        }}
        onError={() => setState('error')}
        style={{ height }}
      />
      {note ? <p className="xs-report-frame__note">{note}</p> : null}
    </div>
  )
}

// ---------------- 表格辅助 ----------------

export function TableWrap({ children, label, className = '', tableClassName = '' }) {
  return (
    <div className={cx('xs-table-wrap', className)} role="region" aria-label={label || '数据表格'} tabIndex={0}>
      <table className={cx('xs-table', tableClassName)}>{children}</table>
    </div>
  )
}

export function Th({ children, className = '', sort, onSort, align, scope = 'col', ...rest }) {
  return (
    <th scope={scope} className={cx(align === 'right' ? 'xs-table__num' : '', className)} aria-sort={sort ? sort.ariaSort : undefined} {...rest}>
      {onSort ? (
        <button type="button" className="xs-th-sort" onClick={onSort} title={sort && sort.title ? sort.title : '点击排序'}>
          {children}
          <Icon name={sort && sort.dir === 'asc' ? 'chevronUp' : 'chevronDown'} size={12} />
        </button>
      ) : (
        children
      )}
    </th>
  )
}

export function DetailList({ items, columns = 2, className = '' }) {
  return (
    <dl className={cx('xs-detail-list', `xs-detail-list--cols-${columns}`, className)}>
      {(items || [])
        .filter((it) => it)
        .map((it, i) => (
          <div key={it.label || i} className={cx('xs-detail-list__item', it.wide ? 'xs-detail-list__item--wide' : '')}>
            <dt>{it.label}</dt>
            <dd>{it.value === undefined || it.value === null || it.value === '' ? '—' : it.value}</dd>
          </div>
        ))}
    </dl>
  )
}

// 表头排序：把当前 sort（如 updated_desc）拆成 {dir, ariaSort}
export function sortMeta(sort, field) {
  const parts = String(sort || '').split('_')
  const isThis = parts[0] === field
  return {
    dir: isThis ? parts[1] : '',
    ariaSort: isThis ? (parts[1] === 'asc' ? 'ascending' : 'descending') : 'none',
    title: isThis ? (parts[1] === 'asc' ? '当前升序，点击切换为降序' : '当前降序，点击切换为升序') : '点击按此列排序',
  }
}

export function SectionTitle({ children, description, actions, id }) {
  return (
    <div className="xs-section-title" id={id}>
      <div>
        <h2>{children}</h2>
        {description ? <p>{description}</p> : null}
      </div>
      {actions ? <div className="xs-section-title__actions">{actions}</div> : null}
    </div>
  )
}
