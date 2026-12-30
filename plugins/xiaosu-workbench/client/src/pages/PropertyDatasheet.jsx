// 物性表：产品级只读物性表视图。目录来自 /datasheets（仅已发布有效产品），详情按性能分类分组渲染。
import { useEffect, useMemo, useState } from 'react'
import { h, Fragment } from '../jsx.js'
import { api } from '../api.js'
import { Badge, Button, Card, EmptyState, ErrorState, Input, LoadingBlock, cx } from '../ui.jsx'
import { listOf, useResource, valueLabel } from '../util.js'

// 条件键 → 展示单位/标签（与后端 condition_json 的原始键一致；未知键原样显示，不猜测语义）。
const CONDITION_SUFFIX = {
  temperature_c: ' °C',
  load_mpa: ' MPa',
  load_kg: ' kg',
  thickness_mm: ' mm',
  humidity_pct: '% RH',
  duration_h: ' h',
  time_h: ' h',
}
const CONDITION_LABELS = {
  medium: '介质',
  property_measured: '测试项目',
  color: '颜色',
  specimen: '试样',
  orientation: '方向',
  method: '方法',
  stress_mpa: '应力',
}
const CONDITION_ORDER = [
  'temperature_c',
  'duration_h',
  'time_h',
  'humidity_pct',
  'load_mpa',
  'load_kg',
  'thickness_mm',
  'medium',
  'property_measured',
  'color',
  'specimen',
  'orientation',
  'method',
  'stress_mpa',
]

export function conditionText(condition) {
  if (!condition || typeof condition !== 'object' || Array.isArray(condition)) return '未注明'
  const entries = Object.entries(condition).filter(([, v]) => v !== null && v !== undefined && v !== '')
  if (!entries.length) return '未注明'
  const rank = (key) => {
    const i = CONDITION_ORDER.indexOf(key)
    return i === -1 ? CONDITION_ORDER.length : i
  }
  entries.sort(([a], [b]) => rank(a) - rank(b) || a.localeCompare(b))
  return entries
    .map(([key, value]) => {
      const shown = valueLabel(value)
      if (Object.prototype.hasOwnProperty.call(CONDITION_SUFFIX, key)) return `${shown}${CONDITION_SUFFIX[key]}`
      if (CONDITION_LABELS[key]) return `${CONDITION_LABELS[key]}：${shown}`
      return `${key}=${shown}`
    })
    .join('；')
}

function resultText(row) {
  if (row.value_num !== null && row.value_num !== undefined && row.value_num !== '') return valueLabel(row.value_num)
  if (row.value_text !== null && row.value_text !== undefined && String(row.value_text).trim() !== '') return String(row.value_text)
  return '—'
}

function unitText(row) {
  const unit = row.unit === null || row.unit === undefined ? '' : String(row.unit).trim()
  return unit || '—'
}

function nonTypicalLabel(row) {
  const type = row.value_type || 'typical'
  if (type === 'typical') return ''
  return row.value_type_label || row.value_type || ''
}

function ProductImage({ product }) {
  const [failed, setFailed] = useState(false)
  if (failed) {
    return (
      <div className="xs-datasheet-swatch" style={{ background: product.color_hex || 'var(--xs-color-bg-subtle)' }} aria-hidden="true">
        <span>{product.polymer_code || product.grade_code || '材料'}</span>
      </div>
    )
  }
  return (
    <img
      className="xs-datasheet-photo"
      src={api.productImageUrl(product.id)}
      alt={`${product.grade_code || product.name || '产品'} 参考图（示意，不代表真实色号或材料结论）`}
      onError={() => setFailed(true)}
    />
  )
}

function ProductHeader({ product, propertyCount }) {
  const p = product
  const features = Array.isArray(p.features) ? p.features.filter(Boolean) : []
  const applications = Array.isArray(p.application_tags) ? p.application_tags.filter(Boolean) : []
  const processes = Array.isArray(p.process_methods) ? p.process_methods.filter(Boolean).join('、') : ''
  const compliance = Array.isArray(p.compliance) ? p.compliance.filter(Boolean).join('、') : ''
  const validity = p.valid_to ? `${p.valid_from || '—'} 至 ${p.valid_to}` : p.valid_from ? `${p.valid_from} 起长期有效` : '—'
  return (
    <Card className="xs-datasheet-hero" pad={false}>
      <div className="xs-datasheet-hero__body">
        <div className="xs-datasheet-hero__media">
          <ProductImage product={p} />
        </div>
        <div className="xs-datasheet-hero__main">
          <div className="xs-datasheet-hero__eyebrow">物性表 · 已发布</div>
          <div className="xs-datasheet-hero__titleline">
            <h2 className="xs-datasheet-hero__title">{p.grade_code || p.name || '未命名产品'}</h2>
            {p.is_demo ? <Badge tone="warning">演示数据</Badge> : null}
          </div>
          <div className="xs-datasheet-hero__name">{p.name || '—'}</div>
          <dl className="xs-datasheet-hero__meta">
            <div>
              <dt>供应商</dt>
              <dd>{p.supplier || '—'}</dd>
            </div>
            <div>
              <dt>聚合物 / 材料类别</dt>
              <dd>{[p.polymer_code, p.material_category].filter(Boolean).join(' · ') || '—'}</dd>
            </div>
            <div>
              <dt>增强 / 颜色</dt>
              <dd>{[p.reinforcement, p.color].filter(Boolean).join(' · ') || '—'}</dd>
            </div>
            <div>
              <dt>成型工艺</dt>
              <dd>{processes || '—'}</dd>
            </div>
            <div>
              <dt>合规</dt>
              <dd>{compliance || '—'}</dd>
            </div>
            <div>
              <dt>版本 / 有效期</dt>
              <dd>{`v${p.version_no ?? '—'} · ${validity}`}</dd>
            </div>
          </dl>
          {features.length ? (
            <div className="xs-datasheet-tags">
              <span className="xs-datasheet-tags__label">特性</span>
              {features.map((f) => (
                <span className="xs-datasheet-tag" key={`feature-${f}`}>
                  {f}
                </span>
              ))}
            </div>
          ) : null}
          {applications.length ? (
            <div className="xs-datasheet-tags">
              <span className="xs-datasheet-tags__label">典型应用</span>
              {applications.map((a) => (
                <span className="xs-datasheet-tag" key={`application-${a}`}>
                  {a}
                </span>
              ))}
            </div>
          ) : null}
          <div className="xs-datasheet-hero__count">{`${propertyCount} 项已发布有效物性`}</div>
        </div>
      </div>
    </Card>
  )
}

function PropertyTable({ detail }) {
  const groups = Array.isArray(detail.groups) ? detail.groups : []
  const count = Number(detail.property_count || 0)
  const grade = detail.product ? detail.product.grade_code || detail.product.name || '' : ''
  if (!groups.length || !count) {
    return (
      <Card className="xs-datasheet-tablecard">
        <EmptyState compact icon="chart" title="该产品暂无可展示的已发布物性" description="仅已发布且在有效期内的物性记录会出现在物性表中；可前往物性记录视图查看草稿、待审或已过期数据。" />
      </Card>
    )
  }
  return (
    <Card className="xs-datasheet-tablecard" pad={false}>
      <div className="xs-datasheet-tablecard__head">
        <div>
          <h2>物性表</h2>
          <p>按性能分类展示已发布有效记录；不同测试条件、测试方法或来源的数据不合并、不换算、不直接比较。</p>
        </div>
        <Badge tone="neutral">{`${count} 项`}</Badge>
      </div>
      <div className="xs-datasheet-table-scroll" role="region" aria-label={`${grade} 物性表`} tabIndex={0}>
        <table className="xs-datasheet-table">
          <caption className="xs-sr-only">{`${grade} 的物性表：物性、测试条件、测试方法、测试结果、测试单位`}</caption>
          <thead>
            <tr>
              <th scope="col">物性</th>
              <th scope="col">测试条件</th>
              <th scope="col">测试方法</th>
              <th scope="col">测试结果</th>
              <th scope="col">测试单位</th>
            </tr>
          </thead>
          {groups.map((group) => (
            <tbody key={group.code}>
              <tr className="xs-datasheet-group-row">
                <th colSpan={5} scope="colgroup">
                  {group.label || group.code}
                </th>
              </tr>
              {(group.items || []).map((block) => {
                const rows = Array.isArray(block.rows) ? block.rows : []
                return rows.map((row, idx) => {
                  const label = nonTypicalLabel(row)
                  return (
                    <tr key={row.id || `${block.property_code}-${idx}`}>
                      {idx === 0 ? (
                        <th className="xs-datasheet-prop" rowSpan={rows.length} scope="rowgroup">
                          <div>{block.label || block.property_code}</div>
                          <div className="xs-datasheet-prop__code">{block.property_code}</div>
                        </th>
                      ) : null}
                      <td>{conditionText(row.condition)}</td>
                      <td>{row.test_standard && String(row.test_standard).trim() ? String(row.test_standard).trim() : '未注明'}</td>
                      <td>
                        <div className="xs-datasheet-value">
                          <span className="xs-datasheet-value__num">{resultText(row)}</span>
                          {label ? <Badge tone="info">{label}</Badge> : null}
                        </div>
                      </td>
                      <td className="xs-datasheet-unit">{unitText(row)}</td>
                    </tr>
                  )
                })
              })}
            </tbody>
          ))}
        </table>
      </div>
      <div className="xs-datasheet-footnote" role="note">
        <strong>典型值说明：</strong>典型值仅用于选材参考，不等同保证值；测试条件或方法缺失的项目显示为“未注明”，正式选型请以供应商数据表或实测复核为准。
      </div>
    </Card>
  )
}

function NotFoundCard({ onFirst, onShowRecords, hasProducts }) {
  return (
    <Card>
      <EmptyState
        icon="search"
        title="404 · 物性表不存在或不可见"
        description="该产品可能未发布、已过期、已退役，或链接有误。物性表仅展示已发布且当前有效的产品。"
        action={
          <div className="xs-row">
            {hasProducts ? (
              <Button variant="primary" icon="arrowRight" onClick={onFirst}>
                查看首个可用产品
              </Button>
            ) : null}
            {onShowRecords ? (
              <Button icon="file" onClick={onShowRecords}>
                前往物性记录
              </Button>
            ) : null}
          </div>
        }
      />
    </Card>
  )
}

export function PropertyDatasheet({ productId, refreshKey = 0, onSelect, onShowRecords }) {
  const [search, setSearch] = useState('')
  const catalogRes = useResource(() => api.datasheets(), [refreshKey])
  const items = useMemo(() => listOf(catalogRes.data), [catalogRes.data])
  const catalogLoading = catalogRes.loading && !catalogRes.data
  const catalogFailed = !!catalogRes.error && !catalogRes.data
  const wantedId = (productId || '').trim()

  // 深链没有指定有效产品时，默认选目录第一项；深链项存在时同步父级“最近选择”（仅 replace 同步，不新增历史）。
  useEffect(() => {
    if (catalogLoading || catalogFailed || !items.length) return
    if (!wantedId) {
      onSelect(items[0].id, { replace: true })
      return
    }
    if (items.some((p) => p.id === wantedId)) onSelect(wantedId, { sync: false })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [items, wantedId, catalogLoading, catalogFailed])

  const detailRes = useResource(async () => {
    if (!wantedId) return null
    return api.datasheet(wantedId)
  }, [wantedId, refreshKey])

  const filtered = useMemo(() => {
    const kw = search.trim().toLowerCase()
    if (!kw) return items
    return items.filter((p) => [p.grade_code, p.name, p.supplier, p.polymer_code, p.material_category].filter(Boolean).join(' ').toLowerCase().includes(kw))
  }, [items, search])

  if (catalogFailed) {
    return <ErrorState error={catalogRes.error} title="物性表目录加载失败" onRetry={catalogRes.reload} />
  }
  if (catalogLoading) {
    return (
      <Card>
        <LoadingBlock label="正在加载物性表目录" rows={4} />
      </Card>
    )
  }
  if (!items.length) {
    return (
      <Card>
        <EmptyState
          icon="chart"
          title="暂无已发布的物性表"
          description="物性表仅展示已发布且当前有效的产品。请先在物性记录中完成审核发布，或通过导入并发布产品与物性数据。"
          action={
            onShowRecords ? (
              <Button variant="primary" icon="file" onClick={onShowRecords}>
                前往物性记录
              </Button>
            ) : null
          }
        />
      </Card>
    )
  }

  const listed = items.some((p) => p.id === wantedId)
  const notFound = !!wantedId && !listed
  const detail = detailRes.data && detailRes.data.product && detailRes.data.product.id === wantedId ? detailRes.data : null
  const detailNotFound = !!(detailRes.error && (detailRes.error.status === 404 || detailRes.error.code === 'NOT_FOUND'))

  let right
  if (!wantedId) {
    right = (
      <Card>
        <LoadingBlock label="正在加载物性表" rows={4} />
      </Card>
    )
  } else if (notFound || detailNotFound) {
    right = (
      <NotFoundCard
        hasProducts={items.length > 0}
        onFirst={() => onSelect(items[0].id)}
        onShowRecords={onShowRecords}
      />
    )
  } else if (!detail) {
    if (detailRes.error) {
      right = <ErrorState error={detailRes.error} title="物性表加载失败" onRetry={detailRes.reload} />
    } else {
      right = (
        <Card>
          <LoadingBlock label="正在加载物性表" rows={5} />
        </Card>
      )
    }
  } else {
    const count = Number(detail.property_count ?? 0)
    right = (
      <div className="xs-datasheet__stack">
        <ProductHeader product={detail.product} propertyCount={count} />
        <PropertyTable detail={detail} />
      </div>
    )
  }

  return (
    <div className="xs-datasheet">
      <aside className="xs-datasheet__nav" aria-label="物性表产品目录">
        <div className="xs-datasheet__nav-head">
          <div className="xs-datasheet-nav__title">
            <span>产品目录</span>
            <span className="xs-datasheet-nav__count">{items.length}</span>
          </div>
          <Input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="搜索牌号 / 名称 / 供应商"
            aria-label="搜索物性表产品"
          />
          <div className="xs-datasheet-nav__hint">
            {search.trim() ? `匹配 ${filtered.length} / ${items.length} 个产品` : '仅显示已发布且有效的产品'}
          </div>
        </div>
        <div className="xs-datasheet-nav__list" role="list">
          {filtered.length ? (
            filtered.map((p) => {
              const active = p.id === wantedId
              return (
                <div role="listitem" key={p.id}>
                  <button
                    type="button"
                    className={cx('xs-datasheet-nav__item', active ? 'xs-datasheet-nav__item--active' : '')}
                    aria-current={active ? 'true' : undefined}
                    onClick={() => {
                      if (!active) onSelect(p.id)
                    }}
                  >
                    <span className="xs-datasheet-nav__grade">{p.grade_code || p.name || '未命名产品'}</span>
                    <span className="xs-datasheet-nav__name">{p.name || '—'}</span>
                    <span className="xs-datasheet-nav__meta">
                      <span>{p.supplier || '—'}</span>
                      <span className="xs-mono">{p.property_count ?? 0} 项</span>
                    </span>
                  </button>
                </div>
              )
            })
          ) : (
            <div className="xs-datasheet-nav__empty">没有匹配“{search.trim()}”的产品；右侧仍保留当前选中的物性表。</div>
          )}
        </div>
      </aside>
      <section className="xs-datasheet__content" aria-label="物性表详情" aria-live="polite">
        {right}
      </section>
    </div>
  )
}

export default PropertyDatasheet
