import React, { useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../api'
import { useViewport } from '../quantlab/useViewport'

const color = v => v == null ? '' : (v > 0 ? 'up' : v < 0 ? 'down' : '')
const sign = v => v == null ? '—' : `${v > 0 ? '+' : ''}${Number(v).toFixed(2)}%`
const price = v => v == null ? '—' : Number(v).toFixed(2)
const amount = v => v == null ? '—' : Number(v) >= 100 ? Number(v).toFixed(0) + '亿' : Number(v).toFixed(1) + '亿'
const memberships = r => r.segments?.length ? r.segments : [{ id: r.segment_id, name: r.segment, stage: r.stage }]
const inSegment = (r, id) => id === 'all' || memberships(r).some(s => s.id === id)
const segmentText = r => memberships(r).map(s => s.name).join(' / ')

function factorText(f, v) {
  if (v == null) return '—'
  if (!f) return String(v)
  if (f.key === 'chg_1d' || f.key === 'mom_5' || f.key === 'mom_20' || f.key === 'mom_60'
    || f.key === 'vol_surge' || f.key === 'high_gap60') return sign(v)
  if (f.key === 'ma_bias20') return `${v > 0 ? '+' : ''}${Number(v).toFixed(2)}%`
  if (f.key === 'turnover' || f.key === 'vol_20') return `${Number(v).toFixed(2)}%`
  if (f.key === 'amount' || f.key === 'float_mv') return amount(v)
  if (f.key === 'ma_align') return `${Number(v).toFixed(0)}/4`
  if (f.key === 'rsi_14' || f.key === 'pe_ttm' || f.key === 'pb') return Number(v).toFixed(1)
  if (/^score_/.test(f.key)) return Number(v).toFixed(1)
  return String(v)
}

function dirLabel(f) {
  if (!f) return ''
  if (f.dir > 0) return '越大越好'
  if (f.dir < 0) return '越小越好'
  return '方向中性'
}

// 表格里可以直接点击切换的快捷因子列
const QUICK_COLS = [
  ['mom_5', '5日'],
  ['mom_20', '20日'],
  ['turnover', '换手'],
  ['amount', '成交额'],
]

export default function ChainResearchPanel({ onPickStock, initialChain = '' }) {
  const { mobile } = useViewport()
  const [catalog, setCatalog] = useState([])
  const [chainId, setChainId] = useState(initialChain || 'humanoid')
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState('')
  const [segment, setSegment] = useState('all')
  const [group, setGroup] = useState('动量')
  const [factor, setFactor] = useState('chg_1d')
  const [q, setQ] = useState('')
  const [segExpanded, setSegExpanded] = useState(false)
  const tabsRef = useRef(null)
  const [tabNav, setTabNav] = useState({ left: false, right: false })

  const syncTabNav = () => {
    const el = tabsRef.current
    if (!el) return
    const left = el.scrollLeft > 2
    const right = el.scrollLeft + el.clientWidth < el.scrollWidth - 2
    setTabNav(prev => (prev.left === left && prev.right === right ? prev : { left, right }))
  }

  useEffect(() => {
    const el = tabsRef.current
    if (!el) return undefined
    syncTabNav()
    el.addEventListener('scroll', syncTabNav, { passive: true })
    const ro = typeof ResizeObserver !== 'undefined' ? new ResizeObserver(syncTabNav) : null
    ro?.observe(el)
    window.addEventListener('resize', syncTabNav)
    return () => {
      el.removeEventListener('scroll', syncTabNav)
      ro?.disconnect()
      window.removeEventListener('resize', syncTabNav)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [catalog.length])

  // 切换后把当前产业链滚到可见区中部，避免选中项藏在边缘之外。
  useEffect(() => {
    const el = tabsRef.current
    const active = el?.querySelector('button.on')
    if (!el || !active) return
    const er = el.getBoundingClientRect()
    const ar = active.getBoundingClientRect()
    const target = el.scrollLeft + (ar.left - er.left) - (el.clientWidth - active.offsetWidth) / 2
    el.scrollTo({ left: Math.max(0, target), behavior: 'smooth' })
  }, [chainId, catalog.length])

  const scrollTabs = dir => {
    const el = tabsRef.current
    if (!el) return
    el.scrollBy({ left: dir * Math.max(210, el.clientWidth * 0.72), behavior: 'smooth' })
  }

  useEffect(() => {
    api.chainResearchChains().then(d => {
      setCatalog(d.items || [])
      if (!(d.items || []).some(x => x.id === chainId) && d.items?.length) setChainId(d.items[0].id)
    }).catch(() => {})
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const load = (id, force = false) => {
    force ? setRefreshing(true) : setLoading(true)
    setError('')
    api.chainResearch(id, force).then(d => {
      setData(d)
      setSegment('all')
      setQ('')
      // 默认因子落在当前分组内，避免切链后停在空分组
      if (!(d.factors || []).some(f => f.key === factor && f.group === group)) {
        setGroup('动量'); setFactor('chg_1d')
      }
    }).catch(e => {
      setError(e.response?.data?.detail || e.message || '产业链数据加载失败')
      setData(null)
    }).finally(() => { setLoading(false); setRefreshing(false) })
  }

  useEffect(() => { if (chainId) load(chainId) }, [chainId]) // eslint-disable-line react-hooks/exhaustive-deps

  const factors = data?.factors || []
  const groups = data?.groups || []
  const curFactor = factors.find(f => f.key === factor) || factors[0]
  const groupFactors = useMemo(() => factors.filter(f => f.group === group), [factors, group])

  const segments = data?.segments || []
  const segLimit = mobile ? 10 : 14
  const shownSegments = segExpanded ? segments : segments.slice(0, segLimit)
  const segSorted = useMemo(() => [...segments].sort((a, b) => (b.avg_change ?? -999) - (a.avg_change ?? -999)), [segments])

  const rows = useMemo(() => {
    if (!data) return []
    const query = q.trim().toLowerCase()
    let list = data.rows.filter(r => {
      if (!inSegment(r, segment)) return false
      if (!query) return true
      return r.name.toLowerCase().includes(query) || r.key.includes(query) || r.code.toLowerCase().includes(query)
        || segmentText(r).toLowerCase().includes(query)
    })
    const f = curFactor
    if (f) {
      const validOf = v => v !== undefined && v !== null
      list = [...list].sort((a, b) => {
        const av = a.vals[f.key], bv = b.vals[f.key]
        const ai = !validOf(av), bi = !validOf(bv)
        if (ai && bi) return 0
        if (ai) return 1
        if (bi) return -1
        return f.dir < 0 ? av - bv : bv - av
      })
    }
    return list
  }, [data, segment, q, curFactor])

  // 图谱选中节点的公司预览：不受下方搜索词影响，跟随当前因子排序。
  const selectedMapRows = useMemo(() => {
    if (!data || segment === 'all') return []
    const f = curFactor
    return data.rows.filter(r => inSegment(r, segment)).sort((a, b) => {
      if (!f) return (b.change ?? -999) - (a.change ?? -999)
      const av = a.vals[f.key], bv = b.vals[f.key]
      if (av == null && bv == null) return 0
      if (av == null) return 1
      if (bv == null) return -1
      return f.dir < 0 ? av - bv : bv - av
    })
  }, [data, segment, curFactor])

  // 当前视图内：给有效值计算排名与相对进度条（长条=更优）
  const ranks = useMemo(() => {
    const f = curFactor
    const map = {}, bar = {}
    if (!f) return { map, bar }
    const valid = rows.filter(r => r.vals[f.key] != null)
    valid.forEach((r, i) => { map[r.code] = i + 1 })
    const vals = valid.map(r => r.vals[f.key])
    if (vals.length > 1) {
      const lo = Math.min(...vals), hi = Math.max(...vals)
      valid.forEach(r => {
        const v = r.vals[f.key]
        const raw = hi === lo ? 0.6 : f.dir < 0 ? (hi - v) / (hi - lo) : (v - lo) / (hi - lo)
        bar[r.code] = Math.max(6, Math.round(raw * 100))
      })
    } else {
      valid.forEach(r => { bar[r.code] = 60 })
    }
    return { map, bar }
  }, [rows, curFactor])

  const chooseGroup = g => {
    setGroup(g)
    const first = factors.find(f => f.group === g)
    if (first) setFactor(first.key)
  }
  const chooseChain = id => {
    if (id === chainId) return
    setChainId(id); setSegment('all'); setQ(''); setSegExpanded(false); setGroup('动量'); setFactor('chg_1d')
  }
  const scrollToRanking = () => document.getElementById('chn-cross-section')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  const curSegment = segment === 'all' ? null : segments.find(s => s.id === segment)
  const s = data?.stats

  return (
    <div className="page-chain">
      <div className="chn-hero">
        <div>
          <div className="chn-title">产业链研究 · 图谱看清上下游，因子穿透每个环节</div>
          <div className="chn-sub">韭研公社公开资料联动 → 交互产业图 → 点环节看公司与实时强弱 → 选因子横截面排名 → 点个股进入精细查询</div>
        </div>
        <div className="chn-source"><span className="dot"></span>{data?.source || '腾讯行情 + 新浪日K'}<small>{data?.updated || ''}{data ? ' · 75秒缓存' : ''}</small></div>
        <button className="chn-refresh" onClick={() => load(chainId, true)} disabled={refreshing || loading}>{refreshing ? '刷新中…' : '刷新行情'}</button>
      </div>

      <div className="chn-chain-bar">
        <button type="button" className="chn-tab-nav" onClick={() => scrollTabs(-1)} disabled={!tabNav.left} aria-label="向左查看产业链">←</button>
        <div className="chn-chain-tabs" ref={tabsRef}>
          {catalog.map(c => (
            <button key={c.id} className={chainId === c.id ? 'on' : ''} onClick={() => chooseChain(c.id)}>
              <span className="chn-ct-icon">{c.icon}</span>
              <span className="chn-ct-name">{c.name}</span>
              <small>{c.total} 只</small>
            </button>
          ))}
        </div>
        <button type="button" className="chn-tab-nav" onClick={() => scrollTabs(1)} disabled={!tabNav.right} aria-label="向右查看产业链">→</button>
        {catalog.length > 0 && <span className="chn-tab-pos" aria-live="polite">{Math.max(0, catalog.findIndex(c => c.id === chainId)) + 1}/{catalog.length}</span>}
      </div>
      <div className="chn-tab-tip">共 {catalog.length} 条产业链 · 触屏左右滑动，或用两侧箭头切换</div>

      {loading && <div className="chn-state">正在拉取产业链行情与日K计算因子…</div>}
      {error && !loading && <div className="chn-state chn-error"><b>产业链数据加载失败</b><p>{error}</p><button onClick={() => load(chainId)}>重新加载</button></div>}

      {!loading && data && (
        <>
          <div className="chn-stats">
            <div><span>链内标的</span><b>{s.total}</b><small>{data.name} · {segments.length} 个环节</small></div>
            <div><span>上涨 / 下跌</span><b><i className="up">{s.up}</i><em>/</em><i className="down">{s.down}</i></b><small>平盘 {s.flat} 只</small></div>
            <div><span>平均涨跌</span><b className={color(s.avg_change)}>{sign(s.avg_change)}</b><small>最强环节：{s.best_segment?.name || '—'} {s.best_segment ? sign(s.best_segment.avg_change) : ''}</small></div>
            <div><span>链内总成交额</span><b>{amount(s.amount)}</b><small>领涨 {s.top_gainer?.name || '—'} {s.top_gainer ? sign(s.top_gainer.change) : ''}</small></div>
          </div>

          <section className="chn-section chn-map-section">
            <div className="chn-sec-head">
              <h2>产业链图谱 <span className="chn-live-badge">行情实时联动</span></h2>
              <span>从上游到下游阅读 · 点节点展开公司池 · 再点股票看精细研究</span>
            </div>
            <div className="chn-map-source">
              <div className="chn-ms-label"><b>图谱参考</b><span>韭研公社公开产业资料</span><small>非官方实时 API</small></div>
              <div className="chn-ms-links">
                <a href={data.jiuyan_url} target="_blank" rel="noreferrer">在韭研公社查原图 ↗</a>
                {(data.sources || []).map((src, i) => <a key={src.url} href={src.url} target="_blank" rel="noreferrer" title={src.label} aria-label={src.label}>参考{i + 1}{src.date ? ` · ${src.date}` : ''} ↗</a>)}
              </div>
            </div>
            <div className="chn-map-flow">
              {(data.map_lanes || []).map((lane, li) => (
                <React.Fragment key={lane.name}>
                  {li > 0 && <div className="chn-map-arrow"><span>↓</span></div>}
                  <div className={'chn-map-lane chn-lane-' + li}>
                    <div className="chn-lane-head"><span>{String(li + 1).padStart(2, '0')}</span><b>{lane.name}</b><small>{lane.sub}</small></div>
                    <div className="chn-map-nodes">
                      {lane.segments.map(sid => segments.find(sg => sg.id === sid)).filter(Boolean).map(sg => (
                        <button key={sg.id} className={'chn-map-node' + (segment === sg.id ? ' on' : '')} onClick={() => setSegment(segment === sg.id ? 'all' : sg.id)}>
                          <div className="chn-mn-head"><b>{sg.name}</b><span>{sg.count}只</span></div>
                          <p>{sg.desc || lane.sub}</p>
                          <div className="chn-mn-quote"><strong className={color(sg.avg_change)}>{sign(sg.avg_change)}</strong><span><i className="up">{sg.up}涨</i><i className="down">{sg.down}跌</i></span></div>
                          <div className="chn-mn-leader">{sg.leader ? `领涨 ${sg.leader.name} ${sign(sg.leader.change)}` : '暂无行情'}<em>查看分支 →</em></div>
                        </button>
                      ))}
                    </div>
                  </div>
                </React.Fragment>
              ))}
            </div>
            {curSegment ? (
              <div className="chn-map-detail">
                <div className="chn-md-main">
                  <span>当前分支 · {curSegment.stage || '产业环节'}</span>
                  <h3>{curSegment.name}<small>{selectedMapRows.length} 只可交易标的</small></h3>
                  <p>{curSegment.desc}</p>
                </div>
                <div className="chn-md-quote">
                  <span>环节平均</span><b className={color(curSegment.avg_change)}>{sign(curSegment.avg_change)}</b><small>当前按「{curFactor?.label}」排序</small>
                </div>
                <div className="chn-md-stocks">
                  {selectedMapRows.slice(0, 6).map(r => (
                    <button key={r.code} onClick={() => onPickStock?.(r.key, r.name)} title={`进入${r.name}精细查询`}>
                      <b>{r.name}</b><span className={color(r.change)}>{sign(r.change)}</span><small>{curFactor?.label} {factorText(curFactor, r.vals[factor])}</small>
                    </button>
                  ))}
                </div>
                <button className="chn-md-more" onClick={scrollToRanking}>查看该环节完整因子排名 ↓</button>
              </div>
            ) : <div className="chn-map-tip">点击图谱中的环节，即可展开代表公司；同一公司可跨多个环节，但全链排名只计算一次。</div>}
          </section>

          <section className="chn-section">
            <div className="chn-sec-head"><h2>环节强度</h2><span>按环节平均涨跌幅排序 · 点击卡片只看该环节</span></div>
            <div className="chn-seg-grid">
              {segSorted.map(sg => (
                <button key={sg.id} className={'chn-seg-card' + (segment === sg.id ? ' on' : '')} onClick={() => setSegment(segment === sg.id ? 'all' : sg.id)}>
                  <div className="chn-sc-top"><b>{sg.name}</b><span className="chn-sc-stage">{sg.stage || '环节'}</span></div>
                  <div className="chn-sc-main">
                    <strong className={color(sg.avg_change)}>{sign(sg.avg_change)}</strong>
                    <span>{sg.count} 只</span>
                  </div>
                  <div className="chn-sc-sub"><span className="up">涨 {sg.up}</span><span className="down">跌 {sg.down}</span><span className="chn-sc-lead">{sg.leader ? `领涨 ${sg.leader.name} ${sign(sg.leader.change)}` : '—'}</span></div>
                </button>
              ))}
            </div>
          </section>

          <section className="chn-section" id="chn-cross-section">
            <div className="chn-sec-head"><h2>因子横截面</h2><span>选一个因子，当前范围内所有股票按该因子重新排名（1 = 最优）</span></div>

            <div className="chn-seg-box">
              <div className="chn-box-head"><b>环节细分</b><span>{curSegment ? `当前只看「${curSegment.name}」${rows.length} 只` : `全链 ${s.total} 只 · ${segments.length} 个环节`}</span></div>
              <div className="chn-segs">
                <button className={segment === 'all' ? 'on' : ''} onClick={() => setSegment('all')}>全部环节<small>{s.total}</small></button>
                {shownSegments.map(sg => (
                  <button key={sg.id} className={segment === sg.id ? 'on' : ''} onClick={() => setSegment(sg.id)}>
                    {sg.name}<small>{sg.count}</small>
                  </button>
                ))}
                {segments.length > segLimit && (
                  <button className="chn-seg-toggle" onClick={() => setSegExpanded(v => !v)}>{segExpanded ? '收起 ↑' : `展开全部 ${segments.length} 个 ↓`}</button>
                )}
              </div>
            </div>

            <div className="chn-factor-panel">
              <div className="chn-groups">
                {groups.map(g => <button key={g} className={group === g ? 'on' : ''} onClick={() => chooseGroup(g)}>{g}</button>)}
              </div>
              <div className="chn-factors">
                {groupFactors.map(f => (
                  <button key={f.key} className={'chn-factor-btn' + (factor === f.key ? ' on' : '')} onClick={() => setFactor(f.key)} title={f.desc}>
                    <b>{f.label}</b>
                    <small>{f.dir > 0 ? '↑ 越大越好' : f.dir < 0 ? '↓ 越小越好' : '– 中性'}</small>
                  </button>
                ))}
              </div>
              {curFactor && (
                <div className="chn-factor-note">
                  <span className="chn-fn-icon">💡</span>
                  <div>
                    <b>{curFactor.label}</b>
                    <p>{curFactor.desc}</p>
                    {/^score_/.test(curFactor.key) && <small>由 {curFactor.parts.map(p => factors.find(x => x.key === p)?.label || p).join(' + ')} 的链内分位等权平均构成；分位缺失的项自动剔除。</small>}
                  </div>
                </div>
              )}
            </div>

            <div className="chn-toolbar">
              <div className="chn-sort-info">当前排序：<b>{curFactor?.label}</b><span>{dirLabel(curFactor)}</span><em>{curSegment ? `范围：${curSegment.name}` : '范围：全链'} · {rows.length} 只</em></div>
              <input className="chn-search" value={q} onChange={e => setQ(e.target.value)} placeholder="在当前范围内搜名称 / 代码 / 环节…" />
            </div>

            <div className="chn-table">
              <div className="chn-tr chn-th">
                <span>#</span><span>股票 / 环节</span><span>现价</span><span>涨跌幅</span>
                <span className={'chn-th-factor' + (factor === curFactor?.key ? ' sorted' : '')}>{curFactor?.label || '因子'}</span>
                {QUICK_COLS.map(([k, label]) => (
                  <span key={k} className={'chn-th-q' + (factor === k ? ' sorted' : '')} onClick={() => { setFactor(k); const f = factors.find(x => x.key === k); if (f && f.group !== group) setGroup(f.group) }}>{label}</span>
                ))}
              </div>
              {rows.map((r, i) => {
                const rk = ranks.map[r.code]
                const fv = r.vals[factor]
                return (
                  <button className="chn-tr" key={r.code} onClick={() => onPickStock?.(r.key, r.name)}>
                    <span className="chn-rank">{rk ?? '—'}</span>
                    <span className="chn-name">
                      <b>{r.name}</b>
                      <small>{r.key.toUpperCase()} · <i className="chn-seg-tag" title={segmentText(r)}>{segmentText(r)}</i></small>
                    </span>
                    <span className="chn-num">{price(r.price)}</span>
                    <span className={'chn-num ' + color(r.change)}>{sign(r.change)}</span>
                    <span className="chn-factor-cell">
                      <span className="chn-fv">{factorText(curFactor, fv)}</span>
                      {rk && <small>#{rk}</small>}
                      <span className="chn-bar"><i style={{ width: `${ranks.bar[r.code] || 0}%` }} /></span>
                    </span>
                    <span className="chn-num chn-qcol">{factorText(factors.find(f => f.key === 'mom_5'), r.vals.mom_5)}</span>
                    <span className="chn-num chn-qcol">{factorText(factors.find(f => f.key === 'mom_20'), r.vals.mom_20)}</span>
                    <span className="chn-num chn-qcol">{r.vals.turnover == null ? '—' : Number(r.vals.turnover).toFixed(2) + '%'}</span>
                    <span className="chn-num chn-qcol">{amount(r.vals.amount)}</span>
                  </button>
                )
              })}
            </div>

            <div className="chn-mobile-list">
              {rows.map((r, i) => {
                const rk = ranks.map[r.code]
                return (
                  <button className="chn-card" key={r.code} onClick={() => onPickStock?.(r.key, r.name)}>
                    <div className="chnc-top">
                      <span className="chn-rank">{rk ?? '—'}</span>
                      <span className="chn-name"><b>{r.name}</b><small title={segmentText(r)}>{r.key.toUpperCase()} · {segmentText(r)}</small></span>
                      <span className="chnc-price"><b className={color(r.change)}>{sign(r.change)}</b><small>{price(r.price)}</small></span>
                    </div>
                    <div className="chnc-factor">
                      <span className="chnc-fl">{curFactor?.label}</span>
                      <b>{factorText(curFactor, r.vals[factor])}</b>
                      {rk && <em>#{rk}</em>}
                      <span className="chn-bar"><i style={{ width: `${ranks.bar[r.code] || 0}%` }} /></span>
                    </div>
                    <div className="chnc-bottom">
                      <span>5日 <b className={color(r.vals.mom_5)}>{factorText(factors.find(f => f.key === 'mom_5'), r.vals.mom_5)}</b></span>
                      <span>20日 <b className={color(r.vals.mom_20)}>{factorText(factors.find(f => f.key === 'mom_20'), r.vals.mom_20)}</b></span>
                      <span>换手 <b>{r.vals.turnover == null ? '—' : Number(r.vals.turnover).toFixed(1) + '%'}</b></span>
                      <span>成交 <b>{amount(r.vals.amount)}</b></span>
                    </div>
                  </button>
                )
              })}
            </div>

            {!rows.length && <div className="chn-empty">没有匹配的股票，换个关键词或环节试试。</div>}
            <div className="chn-table-note">表格列头「5日 / 20日 / 换手 / 成交额」可直接点击切换因子；点任意行进入个股查询，再用「精细查询」做技术面深度研究。</div>
          </section>

          <div className="chn-disclaimer">
            产业链环节与个股归属为研究梳理（{data.note}），不是官方指数成分或持仓分类；个股可跨环节，公司业务、送样、认证与供应关系需以公告为准。韭研公社内容通过公开链接溯源，未冒充官方实时数据接口。行情和因子由本地基于真实日K与实时行情计算；排名只反映当前截面下的相对位置，不代表未来收益，不构成投资建议。
          </div>
        </>
      )}
    </div>
  )
}
