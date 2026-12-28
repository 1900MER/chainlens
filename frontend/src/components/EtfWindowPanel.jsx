import React, { useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../api'
import {
  WINDOWS, WIN_LABEL, fmtMetric, color, pct, num,
  WindowStatsBar, CrossWindowSection, CompactMetricPicker, ResonancePairSelect,
} from './windowCrossShared'

const amtYi = v => (v == null ? '—' : Number(v) >= 1000 ? (Number(v) / 1000).toFixed(2) + '千亿' : Number(v).toFixed(1) + '亿')
const CATEGORIES = ['全部', '宽基', '行业主题', '策略', '跨境', '商品', '债券', '货币']

const FALLBACK_MDEFS = [
  { key: 'ret', label: '区间涨幅', short: '涨幅', group: 'base', field: 'm_ret', unit: '%', kind: 'pct' },
  { key: 'up_ratio', label: '上涨天数占比', short: '上涨占比', group: 'base', field: 'm_up_ratio', unit: '%', kind: 'plain_pct' },
  { key: 'vol', label: '波动率', short: '波动率', group: 'base', field: 'm_vol', unit: '%', kind: 'plain_pct' },
  { key: 'amp', label: '区间振幅', short: '区间振幅', group: 'base', field: 'm_amp', unit: '%', kind: 'plain_pct' },
  { key: 'mdd', label: '最大回撤', short: '最大回撤', group: 'base', field: 'm_mdd', unit: '%', kind: 'plain_pct' },
  { key: 'mvr', label: '动量波动比', short: '动量波动比', group: 'base', field: 'm_mvr', unit: '', kind: 'num' },
  { key: 'amt_ratio', label: '放量倍数', short: '放量倍数', group: 'base', field: 'm_amt_ratio', unit: '倍', kind: 'ratio' },
  { key: 'avg_amt', label: '日均成交额', short: '日均成交', group: 'base', field: 'm_avg_amt', unit: '亿', kind: 'amt' },
  { key: 'ret_no_max', label: '剔单日涨幅', short: '剔单日涨幅', group: 'quality', field: 'm_ret_no_max', unit: '%', kind: 'pct' },
  { key: 'top_day_share', label: '涨幅集中度', short: '涨幅集中度', group: 'quality', field: 'm_top_day_share', unit: '%', kind: 'plain_pct' },
  { key: 'vol_surge', label: '爆量倍数(对比60日)', short: '爆量倍数', group: 'quality', field: 'm_vol_surge', unit: '倍', kind: 'ratio' },
  { key: 'prev_60d_ret', label: '前60日涨幅', short: '前60日涨幅', group: 'quality', field: 'm_prev_60d_ret', unit: '%', kind: 'pct' },
  { key: 'med_ret', label: '中位日涨幅', short: '中位日涨幅', group: 'robust', field: 'm_med_ret', unit: '%', kind: 'pct' },
  { key: 'trim_ret', label: '掐头去尾涨幅', short: '掐头去尾', group: 'robust', field: 'm_trim_ret', unit: '%', kind: 'pct' },
  { key: 'mad', label: '典型日波幅(MAD)', short: '典型波幅', group: 'robust', field: 'm_mad', unit: '%', kind: 'plain_pct' },
  { key: 'rmvr', label: '稳健动量比', short: '稳健动量比', group: 'robust', field: 'm_rmvr', unit: '', kind: 'num' },
  { key: 'eff_ratio', label: '趋势直度(位移效率)', short: '趋势直度', group: 'path', field: 'm_eff_ratio', unit: '%', kind: 'pct' },
  { key: 'up_vol_share', label: '上涨日成交占比', short: '涨日量占比', group: 'path', field: 'm_up_vol_share', unit: '%', kind: 'plain_pct' },
  { key: 'dist_high', label: '距区间高点距离', short: '距高点距离', group: 'path', field: 'm_dist_high', unit: '%', kind: 'pct' },
  { key: 'underwater', label: '水下时间占比', short: '水下占比', group: 'path', field: 'm_underwater', unit: '%', kind: 'plain_pct' },
  { key: 'excess_ret', label: '超额收益(对沪深300)', short: '超额收益', group: 'rel', field: 'm_excess_ret', unit: '%', kind: 'pct' },
  { key: 'win_rate', label: '跑赢基准天数占比', short: '跑赢天数', group: 'rel', field: 'm_win_rate', unit: '%', kind: 'plain_pct' },
  { key: 'robust_score', label: '稳健趋势综合分', short: '稳健综合分', group: 'rel', field: 'm_robust_score', unit: '分', kind: 'num' },
]

const METRIC_GROUPS = [
  ['base', '基础指标'],
  ['robust', '抗极值 · 稳健'],
  ['path', '路径与资金质量'],
  ['rel', '相对强弱与综合'],
  ['quality', '趋势质量 · 防脉冲'],
]

const GROUP_TABLE_KEYS = {
  base: ['ret', 'up_ratio', 'vol', 'amp', 'mdd', 'mvr', 'amt_ratio', 'avg_amt'],
  quality: ['ret', 'ret_no_max', 'top_day_share', 'vol_surge', 'prev_60d_ret', 'up_ratio', 'mdd', 'vol'],
  robust: ['ret', 'med_ret', 'trim_ret', 'mad', 'rmvr', 'vol', 'mdd', 'up_ratio'],
  path: ['ret', 'eff_ratio', 'up_vol_share', 'dist_high', 'underwater', 'mdd', 'up_ratio', 'vol'],
  rel: ['ret', 'excess_ret', 'win_rate', 'robust_score', 'med_ret', 'up_ratio', 'dist_high', 'amt_ratio'],
}
const TAG_CLS = { steady_trend: 'tg-steady', steady_recent: 'tg-steady2', pulse: 'tg-pulse', breakout: 'tg-breakout', surge: 'tg-surge', rebound: 'tg-rebound' }
const KIND_BY_KEY = {
  ret: 'pct', up_ratio: 'plain_pct', vol: 'plain_pct', amp: 'plain_pct',
  mdd: 'plain_pct', mvr: 'num', amt_ratio: 'ratio', avg_amt: 'amt',
  ret_no_max: 'pct', top_day_share: 'plain_pct', vol_surge: 'ratio', prev_60d_ret: 'pct',
  med_ret: 'pct', trim_ret: 'pct', mad: 'plain_pct', rmvr: 'num',
  eff_ratio: 'pct', up_vol_share: 'plain_pct', dist_high: 'pct', underwater: 'plain_pct',
  excess_ret: 'pct', win_rate: 'plain_pct', robust_score: 'num',
}
const SHORT_BY_KEY = {
  ret: '涨幅', up_ratio: '上涨占比', vol: '波动率', amp: '区间振幅',
  mdd: '最大回撤', mvr: '动量波动比', amt_ratio: '放量倍数', avg_amt: '日均成交',
  ret_no_max: '剔单日涨幅', top_day_share: '涨幅集中度', vol_surge: '爆量倍数', prev_60d_ret: '前60日涨幅',
  med_ret: '中位日涨幅', trim_ret: '掐头去尾', mad: '典型波幅', rmvr: '稳健动量比',
  eff_ratio: '趋势直度', up_vol_share: '涨日量占比', dist_high: '距高点距离', underwater: '水下占比',
  excess_ret: '超额收益', win_rate: '跑赢天数', robust_score: '稳健综合分',
}
const DEC_BY_KEY = { up_ratio: 1, top_day_share: 1, eff_ratio: 0, up_vol_share: 1, underwater: 1, win_rate: 1, robust_score: 1 }

export default function EtfWindowPanel({ onOpenEtf, onOpenTechnical, active = true }) {
  const [mode, setMode] = useState('single')   // single | compare
  const [window, setWindow] = useState('5d')
  const [metric, setMetric] = useState('ret')
  const [category, setCategory] = useState('全部')
  const [theme, setTheme] = useState('全部')
  const [quality, setQuality] = useState('all')
  const [resonance, setResonance] = useState('all')
  const [resShort, setResShort] = useState(5)
  const [resLong, setResLong] = useState(30)
  const [refWindow, setRefWindow] = useState('30d')
  const [cwStage, setCwStage] = useState('all')
  const [cmpView, setCmpView] = useState('raw')
  const [excludeMb, setExcludeMb] = useState(true)
  const [minAmt, setMinAmt] = useState(0)
  const [q, setQ] = useState('')
  const [qDebounced, setQDebounced] = useState('')
  const [sort, setSort] = useState('')
  const [order, setOrder] = useState('desc')
  const [page, setPage] = useState(1)
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(false)
  const [err, setErr] = useState('')
  const seqRef = useRef(0)

  useEffect(() => {
    const t = setTimeout(() => { setQDebounced(q); setPage(1) }, 280)
    return () => clearTimeout(t)
  }, [q])

  const isCompare = mode === 'compare'
  const isWin = !isCompare && window !== '1d'
  const hasTrend = isCompare || isWin
  const curMetric = hasTrend ? metric : 'ret'
  const metricField = isWin ? ('m_' + curMetric) : 'change'
  const effectiveSort = sort || (isCompare ? ('cw_' + refWindow.replace('d', '')) : metricField)
  const effQuality = hasTrend ? quality : 'all'

  const params = useMemo(() => ({
    window: isCompare ? 'compare' : window,
    category, theme, exclude_mb: excludeMb, min_avg_amt: minAmt,
    q: qDebounced, sort: effectiveSort, order, page, page_size: 50,
    metric: curMetric, quality: effQuality, resonance: isCompare ? resonance : 'all',
    res_short: isCompare ? resShort : 5, res_long: isCompare ? resLong : 30, ref_window: refWindow,
    cw_stage: isCompare ? cwStage : 'all', cmp_view: cmpView,
  }), [isCompare, window, category, theme, excludeMb, minAmt, qDebounced, effectiveSort, order, page, curMetric, effQuality, resonance, resShort, resLong, refWindow, cwStage, cmpView])

  useEffect(() => {
    const seq = ++seqRef.current
    setLoading(true)
    setErr('')
    api.etfCross(params).then(d => {
      if (seq !== seqRef.current) return
      setData(d)
      if (d.wm_cached != null && d.wm_cached < d.universe_total * 0.95) {
        setTimeout(() => {
          api.etfCross(params)
            .then(d2 => { if (seq === seqRef.current) setData(d2) }).catch(() => {})
        }, 3600)
      }
    }).catch(e => {
      if (seq === seqRef.current) setErr(e?.response?.data?.detail || e.message || '加载失败')
    }).finally(() => {
      if (seq === seqRef.current) setLoading(false)
    })
  }, [params])

  useEffect(() => {
    if (!active) return
    const t = setInterval(() => {
      api.etfCross(params).then(setData).catch(() => {})
    }, 60000)
    return () => clearInterval(t)
  }, [params, active])

  const changeSingleWin = w => {
    setMode('single'); setWindow(w); setMetric('ret'); setSort(''); setOrder('desc'); setQuality('all'); setPage(1)
  }
  const switchMode = m => {
    if (m === mode) return
    setMode(m); setMetric('ret'); setSort(''); setOrder('desc'); setQuality('all'); setCwStage('all'); setPage(1)
  }
  const pickMetric = k => { setMetric(k); setSort(''); setOrder('desc'); setPage(1) }
  const clickCol = k => {
    if (effectiveSort === k) setOrder(o => (o === 'desc' ? 'asc' : 'desc'))
    else { setSort(k); setOrder('desc') }
    setPage(1)
  }

  const mdefs = useMemo(() => {
    const backend = data?.metric_defs || []
    return FALLBACK_MDEFS.map(f => {
      const b = backend.find(x => x.key === f.key) || {}
      return {
        ...f, ...b,
        short: b.short || SHORT_BY_KEY[f.key] || f.short,
        group: b.group || f.group || 'base',
        field: 'm_' + f.key,
        kind: KIND_BY_KEY[f.key] || 'num',
        decimals: DEC_BY_KEY[f.key] ?? b.decimals ?? 2,
      }
    })
  }, [data])
  const activeMdef = mdefs.find(m => m.key === curMetric) || mdefs[0]
  const unitSuffix = activeMdef.unit && activeMdef.unit !== '%' ? `（${activeMdef.unit}）` : ''

  const themeOptions = useMemo(() => {
    const counts = data?.theme_counts || {}
    const order = data?.theme_order || []
    const keys = Object.keys(counts).filter(k => counts[k] > 0)
    keys.sort((a, b) => {
      const ia = order.indexOf(a), ib = order.indexOf(b)
      if (ia !== -1 && ib !== -1) return ia - ib
      if (ia !== -1) return -1
      if (ib !== -1) return 1
      return counts[b] - counts[a]
    })
    return keys.map(k => [k, counts[k]])
  }, [data])

  const cols = useMemo(() => {
    if (!isWin) {
      return [
        { key: 'price', label: '最新价', render: r => num(r.price, r.price >= 100 ? 2 : 3) },
        { key: 'change', label: '今日涨跌', render: r => pct(r.change), c: true },
        { key: 'amplitude', label: '今日振幅', render: r => (r.amplitude == null ? '—' : num(r.amplitude) + '%') },
        { key: 'amount', label: '成交额(亿)', render: r => num(r.amount, 2) },
        { key: 'turnover', label: '换手率', render: r => (r.turnover == null ? '—' : num(r.turnover) + '%') },
        { key: 'market_cap', label: '规模(亿)', render: r => num(r.market_cap, 1) },
        { key: 'cur_pct', label: '分位', desc: '当前筛选范围内当前排序指标的横截面百分位（0-100，越大值越大）', render: r => (r.cur_pct == null ? '—' : num(r.cur_pct, 0)) },
      ]
    }
    const keys = GROUP_TABLE_KEYS[activeMdef.group] || GROUP_TABLE_KEYS.base
    const list = keys.map(k => mdefs.find(m => m.key === k)).filter(Boolean)
    return [
      { key: 'price', label: '最新价', render: r => num(r.price, r.price >= 100 ? 2 : 3) },
      { key: 'change', label: '今日涨跌', render: r => pct(r.change), c: true },
      ...list.map(m => ({
        key: m.field,
        label: m.key === 'ret' ? `${WIN_LABEL[window]}涨幅` : m.short,
        full: m.label, desc: m.desc,
        render: r => fmtMetric(r[m.field], m.kind, m.decimals),
        c: m.kind === 'pct',
        highlight: m.key === curMetric,
      })),
      { key: 'cur_pct', label: '分位', desc: '当前筛选范围内当前指标的横截面百分位（0-100，越大值越大）', render: r => (r.cur_pct == null ? '—' : num(r.cur_pct, 0)) },
    ]
  }, [isWin, mdefs, curMetric, window])

  const s = data?.summary
  const openRow = r => onOpenEtf && onOpenEtf(r.symbol)
  const openItem = it => it && onOpenEtf && onOpenEtf(it.key)
  const wmReadyPct = data && data.wm_cached != null && data.universe_total
    ? Math.min(100, Math.round(data.wm_cached / data.universe_total * 100)) : 100

  const pageNums = useMemo(() => {
    if (!data) return []
    const { page: p, pages } = data
    const arr = []
    const start = Math.max(1, Math.min(p - 2, pages - 4))
    const end = Math.min(pages, start + 4)
    for (let i = start; i <= end; i++) arr.push(i)
    return arr
  }, [data])

  const topLabel = isWin ? (data?.rank_labels?.[0] || '领涨') : '领涨'
  const bottomLabel = isWin ? (data?.rank_labels?.[1] || '领跌') : '领跌'
  const onPairChange = (ns, nl) => { setResShort(ns); setResLong(nl); setPage(1) }

  const renderCatFilters = () => (
    <>
      <div className="ms-toolbar">
        <div className="ms-mkts">
          {CATEGORIES.map(m => (
            <button key={m} className={category === m ? 'on' : ''} onClick={() => { setCategory(m); setTheme('全部'); setPage(1) }}>
              {m}{m !== '全部' && data.cat_counts?.[m] != null && <small className="ew-cnt">{data.cat_counts[m]}</small>}
            </button>
          ))}
        </div>
      </div>
      <div className="ew-subfilter">
        <label className="ew-lbl">细分主题
          <select value={theme} onChange={e => { setTheme(e.target.value); setPage(1) }} className="ew-select">
            <option value="全部">全部细分（{themeOptions.reduce((a, x) => Math.max(a, x[1]), 0) || '—'}）</option>
            {themeOptions.map(([t, n]) => <option key={t} value={t}>{t}（{n}）</option>)}
          </select>
        </label>
        <label className="ew-lbl">日均成交门槛
          <select value={minAmt} onChange={e => { setMinAmt(Number(e.target.value)); setPage(1) }} className="ew-select">
            <option value={0}>不限</option>
            <option value={0.1}>≥ 0.1 亿（过滤迷你盘）</option>
            <option value={0.5}>≥ 0.5 亿</option>
            <option value={1}>≥ 1 亿（高流动性）</option>
          </select>
        </label>
        <label className="ms-st-toggle" title="债券与货币 ETF 波动极小，容易占据低波动/低回撤榜，默认剔除">
          <input type="checkbox" checked={excludeMb} onChange={e => { setExcludeMb(e.target.checked); setPage(1) }} />
          剔除货币/债券 ETF
        </label>
        {isCompare && (
          <ResonancePairSelect shortWin={resShort} longWin={resLong} resonance={resonance} onChange={v => { setResonance(v); setPage(1) }} onPairChange={onPairChange} />
        )}
        <input className="ms-search" value={q} onChange={e => setQ(e.target.value)} placeholder="搜索 ETF 名称 / 代码 / 主题…" />
      </div>
    </>
  )

  return (
    <div className="ms-card ew-panel">
      <div className="ms-head">
        <div className="ms-title-wrap">
          <span className="ms-title">ETF 窗口横截面 · 多指标与趋势质量榜</span>
          {data && (
            <span className="ms-sub">
              存续 ETF 共 <b>{data.universe_total}</b> 只（已剔除 {data.stale_skipped || 0} 只退市残留标的） · 当前范围 <b>{data.summary?.scope_count ?? data.filtered_total}</b> 只
              {excludeMb ? ' · 不含货币/债券' : ''}{theme !== '全部' ? ` · 主题「${theme}」` : ''} · 更新 {data.updated?.slice(11)}
            </span>
          )}
        </div>
        <div className="ms-head-switches">
          <div className="ms-mode-tabs">
            <button className={!isCompare ? 'on' : ''} onClick={() => switchMode('single')}>单窗口横截面</button>
            <button className={isCompare ? 'on' : ''} onClick={() => switchMode('compare')}>跨窗口横向比较</button>
          </div>
          {!isCompare && (
            <div className="ms-win-tabs">
              {WINDOWS.map(([k, label]) => (
                <button key={k} className={window === k ? 'on' : ''} onClick={() => changeSingleWin(k)}>{label}</button>
              ))}
            </div>
          )}
        </div>
      </div>

      <div className={`ms-mode-banner ${isCompare ? 'cmp' : 'sgl'}`}>
        {isCompare
          ? '跨窗口视角：只选一个指标（如涨幅或回撤），横向看同一只 ETF 在 5 → 10 → 15 → 30 → 60日 上的强弱变化——分辨它是长期一直强，还是最近突然爆发。'
          : `单窗口视角：只聚焦「${WIN_LABEL[window]}」这一个时间窗口，把不同 ETF 在这个窗口里的涨幅、波动、回撤、量能等多个指标摆在一起比——回答这段时间谁最强、最稳。`}
      </div>

      {isWin && (
        <div className="ms-metric-box">
          {METRIC_GROUPS.map(([g, label], gi) => (
            <div key={g} className={`ms-metric-bar ${gi > 0 ? 'ms-mb-quality' : ''}`}>
              <span className="ms-mb-label ms-mb-label-fixed">{g === 'base' ? `${WIN_LABEL[window]}${label}` : label}：</span>
              {mdefs.filter(m => m.group === g).map(m => (
                <button key={m.key} className={curMetric === m.key ? 'on' : ''} onClick={() => pickMetric(m.key)} title={m.desc}>
                  {m.short}
                </button>
              ))}
            </div>
          ))}
          <div className="ms-metric-desc">
            <b>{activeMdef.label}{activeMdef.unit ? `（${activeMdef.unit}）` : ''}</b>：{activeMdef.desc || ''}
          </div>
        </div>
      )}

      {isCompare && (
        <CompactMetricPicker mdefs={mdefs} curMetric={curMetric} onPick={pickMetric} />
      )}

      {err && <div className="ms-err">加载失败：{err}</div>}
      {!data && loading && <div className="ms-loading">正在拉取 ETF 窗口横截面行情…</div>}

      {data && s && (
        <>
          {isWin && wmReadyPct < 95 && (
            <div className="ms-progress-tip">
              ⏳ ETF 5/10/15/30/60 日窗口指标正在后台计算，已就绪 <b>{wmReadyPct}%</b>，完成后自动刷新…
            </div>
          )}

          {!isCompare ? (
            <>
              {isWin ? (
                <div className="ms-stats-grid">
                  <div className="ms-stat">
                    <span>平均{activeMdef.short}{unitSuffix}</span>
                    <b className={activeMdef.kind === 'pct' ? color(s.m_avg) : 'ms-plain-b'}>{fmtMetric(s.m_avg, activeMdef.kind, activeMdef.decimals)}</b>
                    <small>中位数 {fmtMetric(s.m_median, activeMdef.kind, activeMdef.decimals)}</small>
                  </div>
                  <div className="ms-stat clickable" onClick={() => openItem(s.max_item)} title="点击查看该 ETF K线详情">
                    <span>{activeMdef.short}最高{unitSuffix}</span>
                    <b className={activeMdef.kind === 'pct' ? color(s.max_item?.val) : 'ms-plain-b'}>{s.max_item ? fmtMetric(s.max_item.val, activeMdef.kind, activeMdef.decimals) : '—'}</b>
                    <small className="ell">{s.max_item?.name || '—'}</small>
                  </div>
                  <div className="ms-stat clickable" onClick={() => openItem(s.min_item)} title="点击查看该 ETF K线详情">
                    <span>{activeMdef.short}最低{unitSuffix}</span>
                    <b className={activeMdef.kind === 'pct' ? color(s.min_item?.val) : 'ms-plain-b'}>{s.min_item ? fmtMetric(s.min_item.val, activeMdef.kind, activeMdef.decimals) : '—'}</b>
                    <small className="ell">{s.min_item?.name || '—'}</small>
                  </div>
                  <div className="ms-stat">
                    <span>{WIN_LABEL[window]}上涨 / 下跌</span>
                    <b><em className="up">{s.ret_up}</em><i>/</i><em className="down">{s.ret_down}</em></b>
                    <small>区间平均涨幅 {pct(s.ret_avg)}</small>
                  </div>
                  <div className="ms-stat">
                    <span>指标有效样本</span>
                    <b className="ms-flat-b">{s.count}</b>
                    <small>{s.missing} 只暂缺（上市不足窗口天数）</small>
                  </div>
                  <div className="ms-stat">
                    <span>今日成交额合计</span>
                    <b className="ms-amt-b">{amtYi(s.total_amount)}</b>
                    <small>范围 {s.scope_count} 只 ETF</small>
                  </div>
                </div>
              ) : (
                <div className="ms-stats-grid">
                  <div className="ms-stat">
                    <span>今日平均涨幅</span>
                    <b className={color(s.avg)}>{pct(s.avg)}</b>
                    <small>中位数 {pct(s.median)}</small>
                  </div>
                  <div className="ms-stat">
                    <span>上涨 / 下跌</span>
                    <b><em className="up">{s.up}</em><i>/</i><em className="down">{s.down}</em></b>
                    <div className="ms-bar"><i className="u" style={{ width: `${s.up_ratio || 0}%` }} /><i className="f" style={{ width: `${s.count ? s.flat / s.count * 100 : 0}%` }} /></div>
                    <small>上涨占比 {s.up_ratio != null ? s.up_ratio + '%' : '—'}</small>
                  </div>
                  <div className="ms-stat clickable" onClick={() => openItem(s.max_item)}>
                    <span>今日最大涨幅</span>
                    <b className="up">{s.max_item ? pct(s.max_item.val) : '—'}</b>
                    <small className="ell">{s.max_item?.name || '—'}</small>
                  </div>
                  <div className="ms-stat clickable" onClick={() => openItem(s.min_item)}>
                    <span>今日最大跌幅</span>
                    <b className="down">{s.min_item ? pct(s.min_item.val) : '—'}</b>
                    <small className="ell">{s.min_item?.name || '—'}</small>
                  </div>
                  <div className="ms-stat">
                    <span>平盘 / 无报价</span>
                    <b className="ms-flat-b">{s.flat}<small className="ms-unit"> 平</small></b>
                    <small>{s.missing} 只无有效涨跌</small>
                  </div>
                  <div className="ms-stat">
                    <span>今日成交额合计</span>
                    <b className="ms-amt-b">{amtYi(s.total_amount)}</b>
                    <small>统计样本 {s.count} / {s.scope_count} 只</small>
                  </div>
                </div>
              )}

              {renderCatFilters()}

              {isWin && (
                <div className="ms-q-bar">
                  <div className="ms-q-btns">
                    <span className="ms-mb-label">上涨性质：</span>
                    {[['all', '全部性质'], ['steady', '✓ 只看稳步上涨'], ['no_pulse', '剔除脉冲与急涨']].map(([k, label]) => (
                      <button key={k} className={`ms-q-btn ${quality === k ? 'on ' + k : ''}`} onClick={() => { setQuality(k); setPage(1) }}>{label}</button>
                    ))}
                  </div>
                  <div className="ms-tag-stats">
                    <span title="窗口内均匀收涨、不靠单日独大、前60日也有涨幅">趋势延续 <b className="tg-c-steady">{data.tag_counts?.steady_trend || 0}</b></span>
                    <span title="窗口内均匀收涨、剔单日极值保留高">稳步走强 <b className="tg-c-steady">{data.tag_counts?.steady_recent || 0}</b></span>
                    <span title="涨幅集中在个别单日">脉冲爆发 <b className="tg-c-pulse">{data.tag_counts?.pulse || 0}</b></span>
                    <span title="前60日平淡、近期突然爆量/急涨">平地起爆 <b className="tg-c-breakout">{data.tag_counts?.breakout || 0}</b></span>
                    <span title="短期累计涨幅过大">加速急涨 <b className="tg-c-surge">{data.tag_counts?.surge || 0}</b></span>
                  </div>
                </div>
              )}

              <div className="ms-cols">
                <div className="ms-col">
                  <div className="ms-col-title up">{WIN_LABEL[window]}·{topLabel} TOP 20</div>
                  {data.top.map((r, i) => (
                    <div key={r.code} className="ms-rc-row" onClick={() => openRow(r)} title={isWin && r.trend_note ? `${r.trend_label}：${r.trend_note}` : `${r.name} · 点击查看 K 线详情`}>
                      <span className="ms-rc-idx">{i + 1}</span>
                      <span className="ms-rc-name">{r.name}</span>
                      <span className="ms-rc-mkt">{r.theme || ''}</span>
                      <span className={'ms-rc-val ' + (isWin && activeMdef.kind !== 'pct' ? 'ms-val-plain' : color(r[metricField]))}>
                        {isWin ? fmtMetric(r[metricField], activeMdef.kind, activeMdef.decimals) : pct(r.change)}
                      </span>
                      <span className="ms-rc-ref">
                        {!isWin ? `${num(r.amount, 1)}亿`
                          : curMetric === 'ret' ? `今日 ${pct(r.change)}` : `涨幅 ${pct(r.m_ret)}`}
                      </span>
                    </div>
                  ))}
                  {data.top.length === 0 && <div className="ms-empty">暂无数据</div>}
                </div>
                <div className="ms-col">
                  <div className="ms-col-title down">{WIN_LABEL[window]}·{bottomLabel} TOP 20</div>
                  {data.bottom.map((r, i) => (
                    <div key={r.code} className="ms-rc-row" onClick={() => openRow(r)} title={isWin && r.trend_note ? `${r.trend_label}：${r.trend_note}` : `${r.name} · 点击查看 K 线详情`}>
                      <span className="ms-rc-idx">{i + 1}</span>
                      <span className="ms-rc-name">{r.name}</span>
                      <span className="ms-rc-mkt">{r.theme || ''}</span>
                      <span className={'ms-rc-val ' + (isWin && activeMdef.kind !== 'pct' ? 'ms-val-plain' : color(r[metricField]))}>
                        {isWin ? fmtMetric(r[metricField], activeMdef.kind, activeMdef.decimals) : pct(r.change)}
                      </span>
                      <span className="ms-rc-ref">
                        {!isWin ? `${num(r.amount, 1)}亿`
                          : curMetric === 'ret' ? `今日 ${pct(r.change)}` : `涨幅 ${pct(r.m_ret)}`}
                      </span>
                    </div>
                  ))}
                  {data.bottom.length === 0 && <div className="ms-empty">暂无数据</div>}
                </div>
              </div>

              <div className="ms-table-head">
                <span>ETF 明细排行 <b>{data.filtered_total}</b> 只{theme !== '全部' ? ` · 主题「${theme}」` : ''}{qDebounced ? ` · 筛选「${qDebounced}」` : ''}</span>
                <span className="ms-sort-tip">点击列头切换排序 · 点行查看 K 线详情 · 「精细」直达精细查询 {loading && <em className="ms-mini-load">刷新中…</em>}</span>
              </div>
              <div className="ms-table-wrap">
                <table className="ms-table" style={isWin ? { minWidth: '1340px' } : { minWidth: '1380px' }}>
                  <thead>
                    <tr>
                      <th className="ms-c-idx">#</th>
                      <th className="ms-c-name">ETF 名称</th>
                      {cols.map(c => (
                        <th key={c.key} onClick={() => { if (!c.nosort) clickCol(c.key) }}
                            style={c.nosort ? { cursor: 'default' } : undefined}
                            className={(effectiveSort === c.key ? 'sorted ' : '') + (c.highlight ? 'win-col' : '')}
                            title={c.desc || `按${c.full || c.label}排序`}>
                          {c.label}{!c.nosort && effectiveSort === c.key && <span className="ms-arrow">{order === 'desc' ? ' ▼' : ' ▲'}</span>}
                        </th>
                      ))}
                      <th className="ms-c-go">精细</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.rows.map((r, i) => (
                      <tr key={r.code} onClick={() => openRow(r)} className="ms-tr">
                        <td className="ms-td-idx">{(data.page - 1) * data.page_size + i + 1}</td>
                        <td className="ms-td-name">
                          <span className="ms-nm">{r.name}</span>
                          <span className="ms-cd">{r.code}</span>
                          <span className="ms-tag">{r.theme || r.category}</span>
                          {isWin && r.trend_label && (
                            <span className={`ms-tg-badge ${TAG_CLS[r.trend_tag] || ''}`} title={`${r.trend_label}：${r.trend_note}`}>
                              {r.trend_label}
                            </span>
                          )}
                        </td>
                        {cols.map(c => {
                          const m = String(c.key).startsWith('m_') ? mdefs.find(x => x.field === c.key) : null
                          const v = m ? r[m.field] : r[c.key]
                          const clsN = c.c ? color(v) : ''
                          return <td key={c.key} className={`${clsN} ${effectiveSort === c.key ? 'td-sorted' : ''}`}>{c.render(r)}</td>
                        })}
                        <td className="ms-td-go" onClick={e => { e.stopPropagation(); onOpenTechnical && onOpenTechnical(r.symbol) }}>
                          <button className="ms-quant-btn">精细</button>
                        </td>
                      </tr>
                    ))}
                    {data.rows.length === 0 && (
                      <tr><td colSpan={cols.length + 3} className="ms-td-empty">没有符合条件的 ETF，试试放宽主题、成交额门槛或关闭性质过滤</td></tr>
                    )}
                  </tbody>
                </table>
              </div>

              <div className="ms-pager">
                <span className="ms-pg-info">第 {data.page} / {data.pages} 页 · 每页 {data.page_size} 只</span>
                <div className="ms-pg-btns">
                  <button disabled={data.page <= 1} onClick={() => setPage(1)}>«</button>
                  <button disabled={data.page <= 1} onClick={() => setPage(p => Math.max(1, p - 1))}>上一页</button>
                  {pageNums.map(n => (
                    <button key={n} className={n === data.page ? 'on' : ''} onClick={() => setPage(n)}>{n}</button>
                  ))}
                  <button disabled={data.page >= data.pages} onClick={() => setPage(p => Math.min(data.pages, p + 1))}>下一页</button>
                  <button disabled={data.page >= data.pages} onClick={() => setPage(data.pages)}>»</button>
                </div>
              </div>
            </>
          ) : (
            <>
              {renderCatFilters()}
              <div className="cw-top-wcs"><WindowStatsBar stats={data.window_stats} activeWindow={refWindow} onSelect={w => { setRefWindow(w); setSort(''); setPage(1) }} isCompare={true} /></div>
              <div className="ms-q-bar">
                <div className="ms-q-btns">
                  <span className="ms-mb-label">参考窗性质：</span>
                  {[['all', '全部性质'], ['steady', '✓ 只看稳步上涨'], ['no_pulse', '剔除脉冲与急涨']].map(([k, label]) => (
                    <button key={k} className={`ms-q-btn ${quality === k ? 'on ' + k : ''}`} onClick={() => { setQuality(k); setPage(1) }}>{label}</button>
                  ))}
                </div>
                <div className="ms-tag-stats">
                  <span>稳步合计 <b className="tg-c-steady">{(data.tag_counts?.steady_trend || 0) + (data.tag_counts?.steady_recent || 0)}</b></span>
                  <span>脉冲 <b className="tg-c-pulse">{data.tag_counts?.pulse || 0}</b></span>
                  <span>起爆 <b className="tg-c-breakout">{data.tag_counts?.breakout || 0}</b></span>
                  <span>急涨 <b className="tg-c-surge">{data.tag_counts?.surge || 0}</b></span>
                </div>
              </div>

              <CrossWindowSection
                data={data} mdefs={mdefs} curMetric={curMetric}
                cmpView={cmpView} onCmpView={v => { setCmpView(v); setPage(1) }}
                refWindow={refWindow} onRefWindow={w => { setRefWindow(w); setSort(''); setPage(1) }}
                cwStage={cwStage} onStageChange={k => { setCwStage(k); setPage(1) }}
                sort={sort} order={order} onColClick={clickCol} loading={loading}
                isEtf={true} onRowClick={openRow} onAction={r => onOpenTechnical && onOpenTechnical(r.symbol)}
                onPageGo={n => setPage(n)}
              />
            </>
          )}

          <div className="ms-note">
            ETF 窗口口径（5/10/15/30/60 个交易日，分别对应约1周/2周/3周/1.5个月/3个月）与防脉冲逻辑同「全场个股」，标签阈值按 ETF 一篮子证券波动特点校准：脉冲集中度阈值5日55%、其余50%（区间涨&gt;2.5%，或区间涨≥5%但剔最猛一日后不足40%）；加速急涨＝5日≥10%、10日≥18%、15日≥24%、30日≥30%、60日≥45%；平地起爆＝前60日在-6%~+8%间平淡、近期涨≥5%/7%/8%/10%/15%（按窗口）且爆量≥2倍或红盘不足一半；稳步上涨＝窗口涨幅≥1.5%/2.2%/2.8%/4%/6%、红盘≥55%、集中度&lt;35%且剔最猛一日后保留≥60%。已剔除 {data.stale_skipped || 0} 只日 K 停留在历史日期的退市残留 ETF，避免旧行情冒充近期涨幅。ETF 前复权已计入分红拆分影响；跨境 ETF 还需留意折溢价与汇率。仅作研究参考，不构成投资建议。
          </div>
        </>
      )}
    </div>
  )
}
