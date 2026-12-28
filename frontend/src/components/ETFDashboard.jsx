import React, { useCallback, useEffect, useMemo, useState } from 'react'
import ReactECharts from 'echarts-for-react'
import { api } from '../api'
import { useViewport } from '../quantlab/useViewport'
import EtfWindowPanel from './EtfWindowPanel'

const CATEGORIES = ['全部', '宽基', '行业主题', '策略', '跨境', '商品', '债券', '货币']
const SORTS = [
  ['amount_desc', '成交额从高到低'], ['change_desc', '涨幅从高到低'],
  ['change_asc', '跌幅从大到小'], ['turnover_desc', '换手率从高到低'],
  ['cap_desc', '基金规模从大到小'], ['amplitude_desc', '振幅从高到低'],
]
const color = v => v > 0 ? 'up' : v < 0 ? 'down' : ''
const pct = v => v == null ? '—' : `${v > 0 ? '+' : ''}${Number(v).toFixed(2)}%`
const price = v => v == null ? '—' : Number(v).toFixed(Number(v) >= 100 ? 2 : 3)
const amount = v => v == null ? '—' : v >= 1e8 ? `${(v / 1e8).toFixed(v >= 1e10 ? 0 : 1)}亿` : v >= 1e4 ? `${(v / 1e4).toFixed(1)}万` : Number(v).toFixed(0)

function summarize(items) {
  const valid = (items || []).filter(x => x && x.change_pct != null && Number.isFinite(Number(x.change_pct)))
  const n = valid.length
  if (!n) return null
  const changes = valid.map(x => Number(x.change_pct)).sort((a, b) => a - b)
  const avg = changes.reduce((a, b) => a + b, 0) / n
  const median = n % 2 ? changes[(n - 1) / 2] : (changes[n / 2 - 1] + changes[n / 2]) / 2
  const up = changes.filter(v => v > 0).length
  const down = changes.filter(v => v < 0).length
  const flat = n - up - down
  const maxItem = valid.reduce((a, b) => Number(b.change_pct) > Number(a.change_pct) ? b : a)
  const minItem = valid.reduce((a, b) => Number(b.change_pct) < Number(a.change_pct) ? b : a)
  const totalAmount = valid.reduce((sum, x) => sum + (Number(x.amount) || 0), 0)
  const totalCap = valid.reduce((sum, x) => sum + (Number(x.market_cap) || 0), 0)
  const turnovers = valid.map(x => x.turnover).filter(v => v != null && Number.isFinite(Number(v))).map(Number)
  return {
    count: n, avg, median, up, down, flat,
    upRatio: up / n * 100,
    maxItem, minItem,
    totalAmount, avgAmount: totalAmount / n,
    totalCap, avgTurnover: turnovers.length ? turnovers.reduce((a, b) => a + b, 0) / turnovers.length : null,
  }
}

function EtfChart({ kline, mobile }) {
  const option = useMemo(() => {
    if (!kline) return {}
    const cut = Math.max(0, kline.dates.length - (mobile ? 60 : 120))
    const dates = kline.dates.slice(cut), ohlc = kline.ohlc.slice(cut), volume = kline.volume.slice(cut)
    const ma5 = kline.ma.ma5.slice(cut), ma20 = kline.ma.ma20.slice(cut)
    const axis = { axisLine: { lineStyle: { color: '#d6ccba' } }, axisLabel: { color: '#6b6259', fontSize: mobile ? 11 : 10 }, splitLine: { lineStyle: { color: '#f3eee4' } } }
    return {
      backgroundColor: 'transparent', animation: false,
      legend: { data: ['MA5', 'MA20'], top: 0, textStyle: { color: '#6b6259', fontSize: mobile ? 12 : 10 } },
      grid: [
        { left: mobile ? 8 : 20, right: mobile ? 52 : 62, top: mobile ? 30 : 28, height: mobile ? '52%' : '55%' },
        { left: mobile ? 8 : 20, right: mobile ? 52 : 62, top: mobile ? '68%' : '70%', height: '19%' },
      ],
      tooltip: {
        trigger: 'axis', confine: true, axisPointer: { type: 'cross' }, backgroundColor: '#fffcf6', borderColor: '#d6ccba',
        textStyle: { color: '#241f1a', fontSize: mobile ? 12.5 : 11 },
        formatter: ps => {
          const i = ps?.[0]?.dataIndex
          if (i == null || !ohlc[i]) return ''
          const [o, c, l, h] = ohlc[i], prev = i ? ohlc[i - 1][1] : o, chg = prev ? (c / prev - 1) * 100 : 0
          return `<b>${dates[i]}</b><br/>开盘 ${price(o)}　收盘 <b>${price(c)}</b><br/>最高 ${price(h)}　最低 ${price(l)}<br/>涨跌 ${pct(chg)}<br/>成交量 ${amount(volume[i])}份`
        },
      },
      xAxis: [
        { type: 'category', data: dates, gridIndex: 0, ...axis, axisLabel: { show: false }, splitLine: { show: false } },
        { type: 'category', data: dates, gridIndex: 1, ...axis, axisLabel: { ...axis.axisLabel, hideOverlap: true }, splitLine: { show: false } },
      ],
      yAxis: [
        { scale: true, gridIndex: 0, position: 'right', ...axis },
        { gridIndex: 1, position: 'right', ...axis, axisLabel: { show: false }, splitLine: { show: false } },
      ],
      dataZoom: [{ type: 'inside', xAxisIndex: [0, 1], start: 0, end: 100 }],
      series: [
        { name: 'K线', type: 'candlestick', data: ohlc, itemStyle: { color: '#d70015', color0: '#1a7f37', borderColor: '#d70015', borderColor0: '#1a7f37' } },
        { name: 'MA5', type: 'line', data: ma5, symbol: 'none', connectNulls: true, lineStyle: { width: 1.3, color: '#c25e00' }, itemStyle: { color: '#c25e00' } },
        { name: 'MA20', type: 'line', data: ma20, symbol: 'none', connectNulls: true, lineStyle: { width: 1.3, color: '#0071e3' }, itemStyle: { color: '#0071e3' } },
        { name: '成交量', type: 'bar', xAxisIndex: 1, yAxisIndex: 1, data: volume.map((v, i) => ({ value: v, itemStyle: { color: ohlc[i][1] >= ohlc[i][0] ? '#d70015' : '#1a7f37' } })) },
      ],
    }
  }, [kline, mobile])
  if (!kline) return null
  return <ReactECharts option={option} style={{ height: '100%', width: '100%' }} notMerge={true} />
}

export default function ETFDashboard({ onOpenTechnical = null, active = true }) {
  const { mobile } = useViewport()
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState('')
  const [viewTab, setViewTab] = useState('overview')   // overview | cross
  const [category, setCategory] = useState('全部')
  const [theme, setTheme] = useState('全部')
  const [themesExpanded, setThemesExpanded] = useState(false)
  const [themeSort, setThemeSort] = useState('avg')
  const [statsExpanded, setStatsExpanded] = useState(false)
  const [q, setQ] = useState('')
  const [sort, setSort] = useState('amount_desc')
  const [visible, setVisible] = useState(40)
  const [selected, setSelected] = useState(null)
  const [kline, setKline] = useState(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailError, setDetailError] = useState('')

  const load = useCallback(async (force = false) => {
    force ? setRefreshing(true) : setLoading(true)
    setError('')
    try { setData(await api.etfMarket(force)) } catch (e) { setError(e.response?.data?.detail || e.message || 'ETF行情加载失败') }
    finally { setLoading(false); setRefreshing(false) }
  }, [])
  useEffect(() => { load() }, [load])
  useEffect(() => { setVisible(40) }, [category, theme, q, sort])
  useEffect(() => {
    if (!selected) return
    const old = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    const esc = e => { if (e.key === 'Escape') setSelected(null) }
    window.addEventListener('keydown', esc)
    return () => { document.body.style.overflow = old; window.removeEventListener('keydown', esc) }
  }, [selected])

  const openEtf = item => {
    setSelected(item); setKline(null); setDetailError(''); setDetailLoading(true)
    api.etfKline(item.symbol, 120).then(setKline).catch(e => setDetailError(e.response?.data?.detail || e.message || 'K线加载失败')).finally(() => setDetailLoading(false))
  }

  // 细分主题面板：按当前一级分类重算数量与概览统计；同一只 ETF 可同时具备多个主题标签。
  const categoryItems = useMemo(() => {
    if (!data) return []
    return category === '全部' ? data.items : data.items.filter(x => x.category === category)
  }, [data, category])
  const categoryThemes = useMemo(() => {
    const counts = new Map()
    for (const x of categoryItems) {
      for (const t of new Set(x.themes || [])) counts.set(t, (counts.get(t) || 0) + 1)
    }
    const order = data?.theme_order || []
    const ordered = order.filter(t => counts.has(t)).map(t => [t, counts.get(t)])
    const extras = [...counts.keys()].filter(t => !order.includes(t)).map(t => [t, counts.get(t)])
    return [...ordered, ...extras]
  }, [categoryItems, data])
  const themeStats = useMemo(() => {
    const groups = new Map()
    for (const [t] of categoryThemes) groups.set(t, [])
    for (const x of categoryItems) {
      for (const t of new Set(x.themes || [])) {
        if (!groups.has(t)) groups.set(t, [])
        groups.get(t).push(x)
      }
    }
    const out = {}
    for (const [t, arr] of groups) out[t] = summarize(arr)
    out.__all__ = summarize(categoryItems)
    return out
  }, [categoryItems, categoryThemes])
  const currentStats = theme === '全部' ? themeStats.__all__ : themeStats[theme]
  const themeRows = useMemo(() => {
    const rows = categoryThemes.map(([t, count]) => ({ theme: t, count, ...(themeStats[t] || {}) }))
    const key = themeSort === 'count' ? 'count' : themeSort === 'amount' ? 'avgAmount' : 'avg'
    return rows.sort((a, b) => (b[key] ?? -Infinity) - (a[key] ?? -Infinity))
  }, [categoryThemes, themeStats, themeSort])
  const statsLimit = mobile ? 6 : 10
  const shownThemeRows = statsExpanded ? themeRows : themeRows.slice(0, statsLimit)
  const themeLimit = mobile ? 12 : 20
  const baseThemes = themesExpanded ? categoryThemes : categoryThemes.slice(0, themeLimit)
  const visibleThemes = theme !== '全部' && !baseThemes.some(([t]) => t === theme)
    ? [[theme, categoryThemes.find(([t]) => t === theme)?.[1] || 0], ...baseThemes]
    : baseThemes
  const chooseCategory = c => { setCategory(c); setTheme('全部'); setThemesExpanded(false); setStatsExpanded(false) }

  const filtered = useMemo(() => {
    if (!data) return []
    const query = q.trim().toLowerCase()
    const out = data.items.filter(x => {
      if (category !== '全部' && x.category !== category) return false
      if (theme !== '全部' && !(x.themes || []).includes(theme)) return false
      if (!query) return true
      return x.name.toLowerCase().includes(query) || x.code.includes(query) || x.symbol.includes(query)
        || x.category.toLowerCase().includes(query) || (x.themes || []).some(t => t.toLowerCase().includes(query))
    })
    const key = { amount_desc: 'amount', change_desc: 'change_pct', change_asc: 'change_pct', turnover_desc: 'turnover', cap_desc: 'market_cap', amplitude_desc: 'amplitude' }[sort]
    const asc = sort === 'change_asc'
    return out.sort((a, b) => {
      const av = a[key], bv = b[key]
      if (av == null && bv == null) return 0
      if (av == null) return 1
      if (bv == null) return -1
      return asc ? av - bv : bv - av
    })
  }, [data, category, theme, q, sort])
  const leaders = useMemo(() => {
    const items = (data?.items || []).filter(x => x.price != null)
    return [
      { title: '成交活跃', sub: '按成交额', items: [...items].sort((a, b) => b.amount - a.amount).slice(0, 5), kind: 'amount' },
      { title: '领涨 ETF', sub: '按当日涨幅', items: [...items].sort((a, b) => b.change_pct - a.change_pct).slice(0, 5), kind: 'change' },
      { title: '领跌 ETF', sub: '按当日跌幅', items: [...items].sort((a, b) => a.change_pct - b.change_pct).slice(0, 5), kind: 'change' },
    ]
  }, [data])
  const shown = filtered.slice(0, visible)

  if (loading) return <div className="page-etf"><div className="etf-loading">正在加载全市场 ETF 与核心指数...</div></div>
  if (error && !data) return <div className="page-etf"><div className="etf-error"><b>ETF行情加载失败</b><p>{error}</p><button onClick={() => load()}>重新加载</button></div></div>

  const s = data.stats
  return (
    <div className="page-etf">
      <div className="etf-hero">
        <div><div className="etf-title">ETF 大盘 · 用一篮子证券看市场方向</div><div className="etf-sub">{viewTab === 'overview' ? '核心指数对照 → 全市场 ETF 温度 → 一级分类与细分主题 → 点击单只 ETF 查看详情和近期走势' : '今日 / 5 / 10 / 15 / 30 / 60日窗口 + 跨窗口横向比较 → 五组稳健与防脉冲指标 → 多窗口共振与阶段结构'}</div></div>
        <div className="etf-source"><span className="dot"></span>ETF {data.sources.etf} · 指数 {data.sources.index}<small>{data.updated} · {data.ttl}秒缓存</small></div>
        <button className="etf-refresh" onClick={() => load(true)} disabled={refreshing}>{refreshing ? '刷新中…' : '刷新行情'}</button>
      </div>

      <div className="ew-view-tabs">
        <button className={viewTab === 'overview' ? 'on' : ''} onClick={() => setViewTab('overview')}>大盘与主题概览</button>
        <button className={viewTab === 'cross' ? 'on' : ''} onClick={() => setViewTab('cross')}>窗口横截面（5~60日）</button>
      </div>

      {viewTab === 'cross' ? (
        <EtfWindowPanel
          onOpenEtf={symbol => {
            const it = (data.items || []).find(x => x.symbol === symbol)
            if (it) openEtf(it)
          }}
          onOpenTechnical={onOpenTechnical}
          active={active}
        />
      ) : (
      <>
      <section className="etf-section">
        <div className="etf-section-head"><h2>核心指数</h2><span>先看市场风格，再找对应 ETF</span></div>
        <div className="etf-index-grid">{data.indices.map(x => <div className="etf-index-card" key={x.symbol}>
          <div className="eic-head"><b>{x.name}</b><span>{x.style}</span></div>
          <div className="eic-main"><strong>{x.price?.toFixed(2) || '—'}</strong><em className={color(x.change_pct)}>{pct(x.change_pct)}</em></div>
          <div className="eic-sub"><span>成交 {amount(x.amount)}</span><span>高 {x.high?.toFixed(2)} · 低 {x.low?.toFixed(2)}</span></div>
        </div>)}</div>
      </section>

      <div className="etf-stats">
        <div><span>ETF 总数</span><b>{s.total}</b><small>覆盖全市场</small></div>
        <div><span>上涨 / 下跌</span><b><i className="up">{s.up}</i><em>/</em><i className="down">{s.down}</i></b><small>平盘 {s.flat} 只</small></div>
        <div><span>ETF 总成交额</span><b>{amount(s.amount)}</b><small>含货币与债券 ETF</small></div>
        <div><span>非货币债券成交</span><b>{amount(s.equity_amount)}</b><small>观察权益与商品方向</small></div>
      </div>

      <section className="etf-section">
        <div className="etf-section-head"><h2>今日榜单</h2><span>点击任意 ETF 查看详情</span></div>
        <div className="etf-leaderboards">{leaders.map(board => <div className="etf-board" key={board.title}>
          <div className="etfb-head"><b>{board.title}</b><span>{board.sub}</span></div>
          {board.items.map((x, i) => <button className="etfb-item" key={x.symbol} onClick={() => openEtf(x)}>
            <span className="etfb-rank">{i + 1}</span><span className="etfb-name"><b>{x.name}</b><small>{x.code} · {x.theme || x.category}</small></span>
            <span className="etfb-value"><b className={color(x.change_pct)}>{board.kind === 'amount' ? amount(x.amount) : pct(x.change_pct)}</b><small>{board.kind === 'amount' ? pct(x.change_pct) : price(x.price)}</small></span>
          </button>)}
        </div>)}</div>
      </section>

      <section className="etf-section etf-market-list">
        <div className="etf-section-head"><h2>全市场 ETF</h2><span>当前 {filtered.length} 只{theme !== '全部' ? ` · 细分「${theme}」` : ''} · 点击行查看 K 线</span></div>
        <div className="etf-filter-bar">
          <div className="etf-cats">{CATEGORIES.map(c => <button key={c} className={category === c ? 'on' : ''} onClick={() => chooseCategory(c)}>{c}{c !== '全部' && <small>{data.items.filter(x => x.category === c).length}</small>}</button>)}</div>
          <div className="etf-tools"><input value={q} onChange={e => setQ(e.target.value)} placeholder="搜索 ETF / 代码 / 机器人·红利" />
            <select value={sort} onChange={e => setSort(e.target.value)}>{SORTS.map(([k, label]) => <option value={k} key={k}>{label}</option>)}</select></div>
        </div>

        {categoryThemes.length > 0 && <div className="etf-theme-box">
          <div className="etf-theme-head">
            <b>细分主题</b>
            <span>按基金简称关键词多标签归类 · {category === '全部' ? '全市场' : category}共 {categoryThemes.length} 个方向</span>
          </div>
          <div className="etf-themes">
            <button className={theme === '全部' ? 'on' : ''} onClick={() => setTheme('全部')}>全部细分</button>
            {visibleThemes.map(([t, count]) => <button key={t} className={theme === t ? 'on' : ''} onClick={() => setTheme(t)}>{t}<small>{count}</small></button>)}
            {categoryThemes.length > themeLimit && <button className="etf-theme-toggle" onClick={() => setThemesExpanded(v => !v)}>{themesExpanded ? '收起细分 ↑' : `展开全部 ${categoryThemes.length} 个 ↓`}</button>}
          </div>
          {currentStats && <div className="etf-theme-overview">
            <div className="eto-head">
              <b>{theme === '全部' ? (category === '全部' ? '全市场 ETF 概览' : `${category} ETF 概览`) : `「${theme}」主题概览`}</b>
              <span>{currentStats.count} 只标的 · 按当日涨跌幅等权统计 · 同一 ETF 可能重复计入多个主题</span>
            </div>
            <div className="eto-grid">
              <div><span>平均涨幅</span><b className={color(currentStats.avg)}>{pct(currentStats.avg)}</b><small>中位数 {pct(currentStats.median)}</small></div>
              <div><span>上涨 / 下跌</span><b><i className="up">{currentStats.up}</i><em>/</em><i className="down">{currentStats.down}</i></b><small>平盘 {currentStats.flat} 只 · 上涨占比 {currentStats.upRatio.toFixed(1)}%</small></div>
              <div><span>最大涨幅</span><b className="up">{pct(currentStats.maxItem.change_pct)}</b><small title={currentStats.maxItem.name}>{currentStats.maxItem.name}</small></div>
              <div><span>最大跌幅</span><b className="down">{pct(currentStats.minItem.change_pct)}</b><small title={currentStats.minItem.name}>{currentStats.minItem.name}</small></div>
              <div><span>平均成交额</span><b>{amount(currentStats.avgAmount)}</b><small>合计 {amount(currentStats.totalAmount)}</small></div>
              <div><span>平均换手率</span><b>{currentStats.avgTurnover == null ? '—' : currentStats.avgTurnover.toFixed(2) + '%'}</b><small>规模合计 {amount(currentStats.totalCap)}</small></div>
            </div>
          </div>}
          {themeRows.length > 0 && <div className="etf-theme-stats">
            <div className="ets-head">
              <b>细分主题统计</b>
              <div className="ets-sorts">
                {[['avg', '按平均涨幅'], ['count', '按 ETF 数'], ['amount', '按平均成交额']].map(([k, label]) => (
                  <button key={k} className={themeSort === k ? 'on' : ''} onClick={() => setThemeSort(k)}>{label}</button>
                ))}
              </div>
            </div>
            <div className="ets-hint">← 左右滑动查看完整统计 →</div>
            <div className="ets-scroll">
              <div className="ets-table">
                <div className="ets-tr ets-th"><span>细分主题</span><span>ETF 数</span><span>平均涨幅</span><span>上涨 / 下跌</span><span>最大涨幅</span><span>最大跌幅</span><span>平均成交额</span></div>
                {shownThemeRows.map(r => <button key={r.theme} className={'ets-tr' + (theme === r.theme ? ' on' : '')} onClick={() => setTheme(r.theme)}>
                  <span className="ets-name">{r.theme}</span>
                  <span>{r.count}</span>
                  <span className={'ets-num ' + color(r.avg)}>{pct(r.avg)}</span>
                  <span><i className="up">{r.up}</i> / <i className="down">{r.down}</i></span>
                  <span className={'ets-num ' + color(r.maxItem?.change_pct)}>{pct(r.maxItem?.change_pct)}</span>
                  <span className={'ets-num ' + color(r.minItem?.change_pct)}>{pct(r.minItem?.change_pct)}</span>
                  <span className="ets-num">{amount(r.avgAmount)}</span>
                </button>)}
              </div>
            </div>
            {themeRows.length > statsLimit && <button className="ets-toggle" onClick={() => setStatsExpanded(v => !v)}>{statsExpanded ? '收起主题统计 ↑' : `展开全部 ${themeRows.length} 个主题统计 ↓`}</button>}
          </div>}
          <div className="etf-theme-note">例：选「机器人」看机器人主题 ETF，选「红利」看红利/高股息类；同一只 ETF 可能同时具备多个主题标签，主题统计按标签口径等权计算，点击任意主题行或上方标签即可筛选，点击搜索框也可直接搜主题词。</div>
        </div>}

        <div className="etf-table">
          <div className="etf-tr etf-th"><span>#</span><span>ETF 名称</span><span>细分主题</span><span>最新价</span><span>涨跌幅</span><span>成交额</span><span>换手率</span><span>基金规模</span></div>
          {shown.map((x, i) => <button className="etf-tr" key={x.symbol} onClick={() => openEtf(x)}>
            <span className="etf-rank">{i + 1}</span><span className="etf-name"><b>{x.name}</b><small>{x.code} · {x.symbol.toUpperCase()}</small></span><span title={`${x.category}${x.themes?.length ? ' · ' + x.themes.join(' / ') : ''}`}><i className="etf-cat">{x.theme || x.category}</i></span>
            <span className="etf-num">{price(x.price)}</span><span className={'etf-num ' + color(x.change_pct)}>{pct(x.change_pct)}</span><span className="etf-num">{amount(x.amount)}</span><span className="etf-num">{x.turnover == null ? '—' : x.turnover.toFixed(2) + '%'}</span><span className="etf-num">{amount(x.market_cap)}</span>
          </button>)}
        </div>
        <div className="etf-mobile-list">{shown.map((x, i) => <button className="etf-mobile-card" key={x.symbol} onClick={() => openEtf(x)}>
          <div className="etfm-top"><span className="etf-rank">{i + 1}</span><span className="etf-name"><b>{x.name}</b><small>{x.code} · {x.category} · {x.theme || x.category}</small></span><span className="etfm-change"><b className={color(x.change_pct)}>{pct(x.change_pct)}</b><small>{price(x.price)}</small></span></div>
          <div className="etfm-bottom"><span>成交额 <b>{amount(x.amount)}</b></span><span>换手 <b>{x.turnover == null ? '—' : x.turnover.toFixed(2) + '%'}</b></span><span>规模 <b>{amount(x.market_cap)}</b></span></div>
        </button>)}</div>
        {!shown.length && <div className="etf-empty">没有找到匹配的 ETF，请更换关键词、一级分类或细分主题。</div>}
        {visible < filtered.length && <button className="etf-more" onClick={() => setVisible(v => v + 50)}>再显示 50 只（还有 {filtered.length - visible} 只）</button>}
      </section>
      <div className="etf-disclaimer">细分主题按基金简称关键词自动归类，适合快速找同方向 ETF，不等同于官方指数分类，也不代表持仓纯度或推荐。ETF 行情与基金规模来自公开行情接口，规模字段为行情快照口径；跨境 ETF 还需关注溢价、汇率和交易时差。数据仅供研究参考，不构成投资建议。</div>
      </>
      )}

      {selected && <div className="etf-modal-mask" onMouseDown={e => { if (e.target === e.currentTarget) setSelected(null) }}>
        <div className="etf-modal" role="dialog" aria-modal="true" aria-label={`${selected.name}详情`}>
          <div className="etf-detail-head"><div><h2>{selected.name}</h2><span>{selected.code} · {selected.category} · {selected.themes?.length ? selected.themes.slice(0, 5).join(' / ') : selected.theme} · {selected.symbol.toUpperCase()}</span></div><div className="etfd-quote"><b>{price(selected.price)}</b><em className={color(selected.change_pct)}>{pct(selected.change_pct)}</em></div><button className="etf-close" onClick={() => setSelected(null)}>×</button></div>
          <div className="etf-detail-stats">{[['今开', price(selected.open)], ['最高', price(selected.high)], ['最低', price(selected.low)], ['昨收', price(selected.prev_close)], ['成交额', amount(selected.amount)], ['换手率', selected.turnover == null ? '—' : selected.turnover.toFixed(2) + '%'], ['基金规模', amount(selected.market_cap)], ['振幅', selected.amplitude == null ? '—' : selected.amplitude.toFixed(2) + '%']].map(([k, v]) => <div key={k}><span>{k}</span><b>{v}</b></div>)}</div>
          <div className="etf-detail-chart">{detailLoading && <div className="etf-loading">正在加载近期K线...</div>}{detailError && <div className="etf-empty">{detailError}</div>}{kline && <EtfChart kline={kline} mobile={mobile} />}</div>
          <div className="etf-detail-foot">近{mobile ? 60 : 120}日K线 · MA5 / MA20 · 来源 {kline?.source || data.sources.etf}。基金价格不等于净值，交易前请留意折溢价和流动性。</div>
          <div className="etf-detail-actions">
            <div><b>继续做 ETF 技术分析</b><span>17 项指标共振、量价关系、K 线形态、背离与支撑压力</span></div>
            <button className="etf-tech-btn" onClick={() => onOpenTechnical?.(selected.symbol)}>进入精细查询 →</button>
          </div>
        </div>
      </div>}
    </div>
  )
}
