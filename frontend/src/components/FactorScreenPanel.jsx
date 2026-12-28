import React, { useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../api'

const MARKETS = ['全部', '主板', '创业板', '科创板', '北交所']
const POOL_OPTS = [50, 100, 200, 500]

const cls = v => (v === null || v === undefined || Number.isNaN(v) ? '' : (v > 0 ? 'up' : (v < 0 ? 'down' : '')))
const num = (v, d = 2) => (v === null || v === undefined || Number.isNaN(v) ? '—' : Number(v).toFixed(d))
const pct = (v, plus = true) => {
  if (v === null || v === undefined || Number.isNaN(v)) return '—'
  return (plus && v > 0 ? '+' : '') + Number(v).toFixed(2) + '%'
}
const zCls = v => (v === null || v === undefined || Number.isNaN(v) ? '' : (v > 0.15 ? 'up' : (v < -0.15 ? 'down' : '')))

// 原始因子值的友好格式化
function fmtRaw(key, v) {
  if (v === null || v === undefined || Number.isNaN(v)) return '—'
  if (key === 'dividend_yield') return (v * 100).toFixed(2) + '%'
  if (key === 'holder_chg1') return (v > 0 ? '+' : '') + (v * 100).toFixed(1) + '%'
  if (key === 'ocf_rev_ttm') return Number(v).toFixed(3)
  return Number(v).toFixed(3)
}

export default function FactorScreenPanel({ active = true, onPickStock, onPickQuant }) {
  const [selectedKey, setSelectedKey] = useState('four_low_corr')
  const [poolN, setPoolN] = useState(100)
  const [sortMode, setSortMode] = useState('score')   // score=回测中性口径 | raw=原始因子值
  const [excludeSt, setExcludeSt] = useState(true)
  const [market, setMarket] = useState('全部')
  const [industry, setIndustry] = useState('全部')
  const [q, setQ] = useState('')
  const [sortKey, setSortKey] = useState('factor')
  const [sortDir, setSortDir] = useState('desc')
  const [hitsMin, setHitsMin] = useState(2)
  const [hitsMode, setHitsMode] = useState('exact')   // exact=恰好命中N个 | gte=累计≥N
  const [hitsSort, setHitsSort] = useState('auto')     // auto/pct/hits/div/chg
  const [hitsShowAll, setHitsShowAll] = useState(false)
  const hitsWrapRef = useRef(null)
  const [page, setPage] = useState(1)
  const pageSize = 50

  const [dash, setDash] = useState(null)
  const [det, setDet] = useState(null)
  const [loadingDash, setLoadingDash] = useState(false)
  const [loadingDet, setLoadingDet] = useState(false)
  const [refreshing, setRefreshing] = useState(false)
  const detailRef = useRef(null)

  const resRows = dash?.resonance_rows || []
  const hitsCountMap = useMemo(() => {
    const cnt = {}
    for (const n of [2, 3, 4, 5]) {
      cnt[n] = resRows.filter(r => hitsMode === 'exact' ? r.hits_n === n : r.hits_n >= n).length
    }
    return cnt
  }, [resRows, hitsMode])

  const filteredHits = useMemo(() => {
    const arr = resRows.filter(r => hitsMode === 'exact' ? r.hits_n === hitsMin : r.hits_n >= hitsMin)
    const mode = hitsSort === 'auto' ? (hitsMode === 'exact' ? 'pct' : 'hits') : hitsSort
    return [...arr].sort((a, b) => {
      if (mode === 'pct') return (b.avg_pct - a.avg_pct) || (b.hits_n - a.hits_n)
      if (mode === 'hits') return (b.hits_n - a.hits_n) || (b.avg_pct - a.avg_pct)
      if (mode === 'div') return (b.D || 0) - (a.D || 0)
      if (mode === 'chg') return (b.change || 0) - (a.change || 0)
      return 0
    })
  }, [resRows, hitsMin, hitsMode, hitsSort])

  const changeHitsFilter = (fn) => {
    fn()
    if (hitsWrapRef.current) hitsWrapRef.current.scrollTop = 0
  }

  // 拉看板（带未就绪自动重试）
  const fetchDash = async () => {
    try {
      const d = await api.factorDashboard({ exclude_st: excludeSt, market })
      setDash(d)
      return d
    } catch (e) {
      return null
    }
  }

  useEffect(() => {
    if (!active) return
    let stop = false
    let timer = null
    setLoadingDash(true)
    const run = async () => {
      const d = await api.factorDashboard({ exclude_st: excludeSt, market }).catch(() => null)
      if (stop) return
      if (d) setDash(d)
      setLoadingDash(false)
      if (!d || !d.ready) {
        timer = setTimeout(run, 2500)
      }
    }
    run()
    return () => { stop = true; if (timer) clearTimeout(timer) }
  }, [excludeSt, market, active])

  // 定时轻量刷新（仅当前页可见时）
  useEffect(() => {
    if (!active || !dash?.ready) return
    const t = setInterval(() => { if (!refreshing) fetchDash() }, 90000)
    return () => clearInterval(t)
  }, [active, dash?.ready, refreshing, excludeSt, market])

  // 拉单因子明细
  const fetchDetail = async () => {
    setLoadingDet(true)
    try {
      const d = await api.factorDetail({ factor: selectedKey, pool_n: poolN, exclude_st: excludeSt, market, sort_mode: sortMode })
      setDet(d)
    } catch (e) {}
    setLoadingDet(false)
  }

  useEffect(() => {
    if (!active || dash && !dash.ready) return
    let stop = false
    let timer = null
    const run = async () => {
      setLoadingDet(true)
      const d = await api.factorDetail({ factor: selectedKey, pool_n: poolN, exclude_st: excludeSt, market, sort_mode: sortMode }).catch(() => null)
      if (stop) return
      if (d) setDet(d)
      setLoadingDet(false)
      if (!d || !d.ready) timer = setTimeout(run, 2500)
    }
    run()
    return () => { stop = true; if (timer) clearTimeout(timer) }
  }, [selectedKey, poolN, excludeSt, market, sortMode, dash?.ready, active])

  const doRefresh = async () => {
    setRefreshing(true)
    try {
      await api.factorRefresh(false)
      // 轮询直到后台刷新完成
      for (let i = 0; i < 40; i++) {
        await new Promise(r => setTimeout(r, 1500))
        const st = await api.factorStatus().catch(() => null)
        if (st && !st.building) break
      }
      await fetchDash()
      await fetchDetail()
    } finally {
      setRefreshing(false)
    }
  }

  const defsMap = useMemo(() => {
    const m = {}
    ;(dash?.factor_defs || []).forEach(f => { m[f.key] = f })
    return m
  }, [dash?.factor_defs])

  // 单因子表格：前端过滤 + 任意列排序 + 分页
  const filteredRows = useMemo(() => {
    if (!det?.rows) return []
    let list = [...det.rows]
    if (industry !== '全部') list = list.filter(r => r.industry === industry)
    const qs = q.trim().toLowerCase()
    if (qs) list = list.filter(r => r.name.toLowerCase().includes(qs) || r.code.includes(qs))
    const getV = (r) => {
      if (sortKey === 'factor') return sortMode === 'score' ? r.score : r.raw_value
      if (sortKey.startsWith('leg:')) return r.legs?.[sortKey.slice(4)]
      return r[sortKey]
    }
    const desc = sortDir === 'desc'
    list.sort((a, b) => {
      const va = getV(a), vb = getV(b)
      const ia = va === null || va === undefined || Number.isNaN(va)
      const ib = vb === null || vb === undefined || Number.isNaN(vb)
      if (ia && ib) return 0
      if (ia) return 1
      if (ib) return -1
      return desc ? vb - va : va - vb
    })
    return list
  }, [det, industry, q, sortKey, sortDir, sortMode])

  useEffect(() => { setPage(1) }, [industry, q, poolN, selectedKey, sortMode, market])

  const pages = Math.max(1, Math.ceil(filteredRows.length / pageSize))
  const safePage = Math.min(page, pages)
  const pageRows = filteredRows.slice((safePage - 1) * pageSize, safePage * pageSize)

  const onSort = (k) => {
    if (sortKey === k) setSortDir(d => (d === 'desc' ? 'asc' : 'desc'))
    else { setSortKey(k); setSortDir('desc') }
  }

  const exportCsv = () => {
    if (!det?.rows) return
    const legs = det.leg_defs || []
    const head = ['池内排名', '代码', '名称', '行业', '回测口径得分', '原始因子值', '去极值z', '今日涨跌%', '近20日涨跌%', '股息率%', 'PE_TTM', 'PB', '总市值(亿)',
      ...legs.map(l => l.label), '财报期', '财报公告日', '户数截止日']
    const lines = [head.join(',')]
    filteredRows.forEach(r => {
      const arr = [r.rank, r.code, r.name, r.industry, r.score, r.raw_value, r.raw_z, r.change ?? '', r.ret20d ?? '', r.D ?? '',
        r.pe ?? '', r.pb ?? '', r.mv_yi ?? '', ...legs.map(l => r.legs?.[l.key] ?? ''), r.fin_q || '', r.fin_report_date || '', r.holder_date || '']
      lines.push(arr.map(x => `"${String(x).replace(/"/g, '""')}"`).join(','))
    })
    const blob = new Blob(['﻿' + lines.join('\n')], { type: 'text/csv;charset=utf-8;' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${det.factor.name}_${sortMode === 'score' ? '回测中性' : '原始'}_Top${det.pool_n}_${new Date().toISOString().slice(0, 10)}.csv`
    a.click()
    URL.revokeObjectURL(url)
  }

  const pickFactorAndJump = (k, scroll = false) => {
    setSelectedKey(k)
    setSortKey('factor')
    if (scroll && detailRef.current) detailRef.current.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }

  if (!dash || !dash.ready) {
    return (
      <div className="fk-loading-card">
        <div className="fk-loading-title">⏳ 十大因子看板正在准备数据…</div>
        <div className="fk-loading-stage">{dash?.stage || '后台拉取全市场财报 TTM、分红股息率、股东户数、后复权 K 线并计算因子得分'}</div>
        <div className="fk-progress"><i style={{ width: `${dash?.progress || 5}%` }} /></div>
        {dash?.error && <div className="down">构建提示：{dash.error}（后台将自动重试）</div>}
        <div className="fk-muted">首次全量构建约 1.5 分钟；构建完成后缓存在磁盘，后续打开 1 秒内加载。</div>
      </div>
    )
  }

  const cardMap = {}
  dash.cards.forEach(c => { cardMap[c.key] = c })
  const mkeys = dash.matrix_keys || []
  const activeDef = defsMap[selectedKey] || det?.factor || {}
  const colLabel = (m) => '#' + (defsMap[m]?.rank_no || '')

  // 排序表头辅助
  const Th = ({ k, children, className = '', title = '' }) => (
    <th className={(k ? 'sortable ' : '') + className + (sortKey === k ? ' sorted' : '')}
        onClick={k ? () => onSort(k) : undefined} title={title}>
      {children}{k && <span className="fk-sort-ic">{sortKey === k ? (sortDir === 'desc' ? '▼' : '▲') : '⇅'}</span>}
    </th>
  )

  return (
    <div className="fk-root">
      {/* 全局口径与刷新栏 */}
      <div className="fk-topbar">
        <div className="fk-tb-left">
          <span className="fk-tb-label">截面范围：</span>
          <div className="fk-seg">
            {MARKETS.map(m => <button key={m} className={market === m ? 'on' : ''} onClick={() => { setMarket(m); setIndustry('全部') }}>{m === '主板' ? '沪深主板' : m}</button>)}
          </div>
          <label className="fk-check"><input type="checkbox" checked={excludeSt} onChange={e => setExcludeSt(e.target.checked)} /> 剔除 ST / 退市整理</label>
          <button className="fk-refresh-btn" onClick={doRefresh} disabled={refreshing}>
            {refreshing ? '⏳ 正在刷新行情与重算…' : '🔄 刷新行情与重算因子'}
          </button>
        </div>
        <div className="fk-tb-meta">
          <span>有效样本 <b>{dash.universe_n}</b> 只</span>
          <span>K线计算 {dash.mkt_built_at?.slice(5, 16)}</span>
          <span>财报/户数缓存 {dash.fund_built_at?.slice(5, 16)}</span>
        </div>
      </div>

      <div className="fk-note-bar">
        <b>口径说明：</b>当前榜单是按你给的原始公式在<strong>最新截面</strong>实时计算的 TopN 股票池（Top100 等权选股思路）；卡片上的「回测超额 / 换手」是你提供的 2018-05-02 起历史回测参考值（Top100 等权、20 日调仓、buffer 400、次日开盘成交、佣金万三+滑点千一+印花税、纯多头 vs 沪深300），<b>不是本页实时回测出来的收益</b>。财报按公告日 PIT 截断、股东户数按公告日 PIT 对齐，无未来函数。
      </div>

      {/* 10 因子卡片看板 */}
      <div className="fk-cards-grid">
        {dash.cards.map(c => {
          const on = selectedKey === c.key
          return (
            <div key={c.key} className={'fk-card' + (on ? ' on' : '')} onClick={() => pickFactorAndJump(c.key)}>
              <div className="fk-card-head">
                <span className="fk-rank">#{c.rank_no}</span>
                <div className="fk-card-titles">
                  <div className="fk-card-cn">{c.cn}</div>
                  <div className="fk-card-en">{c.name}</div>
                </div>
              </div>
              <div className="fk-bt-row" title="原策略回测口径（2018-05-02 起）：Top100 等权、20 日调仓、buffer 400、次日开盘成交、含佣金滑点印花税，纯多头超额 vs 沪深300">
                <span className="fk-bt-ex">回测超额 +{c.backtest_excess.toFixed(2)}%</span>
                <span className="fk-bt-to">换手 {c.backtest_turnover}%</span>
              </div>
              <div className="fk-live-grid">
                <div><span>Top{c.top_n} 今日</span><b className={cls(c.today_eq)}>{pct(c.today_eq)}</b></div>
                <div title={`沪深300近20日 ${dash.bench_20d == null ? '—' : pct(dash.bench_20d)}`}><span>Top 近20日</span><b className={cls(c.ret20_eq)}>{pct(c.ret20_eq)}</b></div>
                <div><span>平均股息率</span><b>{c.avg_div == null ? '—' : c.avg_div.toFixed(2) + '%'}</b></div>
                <div><span>市值中位</span><b>{c.median_mv_yi ? Math.round(c.median_mv_yi) + '亿' : '—'}</b></div>
              </div>
              <div className="fk-inds">
                {(c.top_industries || []).map(t => <span key={t.name}>{t.name} {t.count}</span>)}
              </div>
              <div className="fk-top5">
                {c.top5.map((t, idx) => (
                  <div key={t.code} className="fk-t5-row">
                    <em>{idx + 1}</em><span>{t.name}</span>
                    <b className={cls(t.change)}>{pct(t.change)}</b>
                  </div>
                ))}
              </div>
              <button className="fk-card-more" onClick={e => { e.stopPropagation(); pickFactorAndJump(c.key, true) }}>
                {on ? '查看该因子 TopN 明细 ↓' : '选中并看明细 →'}
              </button>
            </div>
          )
        })}
      </div>

      {/* 重合矩阵 + 共振榜 */}
      <div className="fk-mid-grid">
        <div className="fk-panel">
          <div className="fk-panel-head">
            <b>10 因子 Top100 重合矩阵</b>
            <span>对角线外数字 = 两个因子 Top100 里共同的股票只数（颜色越深重合越高）</span>
          </div>
          <div className="fk-mat-wrap">
            <table className="fk-mat-table">
              <thead>
                <tr>
                  <th></th>
                  {mkeys.map((k, j) => <th key={k} className={k === selectedKey ? 'fk-col-on' : ''} title={defsMap[k]?.cn || k}>#{j + 1}</th>)}
                </tr>
              </thead>
              <tbody>
                {mkeys.map((ka, i) => (
                  <tr key={ka} className={ka === selectedKey ? 'fk-row-on' : ''}>
                    <th className="fk-mat-rh" onClick={() => pickFactorAndJump(ka)} title={`点击切换到 ${defsMap[ka]?.cn}`}>
                      <span className="fk-rh-no">#{i + 1}</span>
                      <span className="fk-rh-name">{(defsMap[ka]?.cn || '').slice(0, 4)}</span>
                    </th>
                    {(dash.overlap_matrix[i] || []).map((v, j) => {
                      const isDiag = i === j
                      const alpha = isDiag ? 0.08 : Math.min(0.55, 0.03 + (v / 70) * 0.45)
                      return (
                        <td key={j} className={isDiag ? 'diag' : ''}
                            style={{ background: `rgba(148,102,27,${alpha})`, fontWeight: v >= 20 || isDiag ? 700 : 500 }}
                            title={`${defsMap[ka]?.cn} × ${defsMap[mkeys[j]]?.cn}：共同入选 ${v} 只（点击切换到 ${defsMap[ka]?.cn}）`}
                            onClick={() => pickFactorAndJump(ka)}>{v}</td>
                      )
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="fk-mat-legend">
            {mkeys.map((k, j) => (
              <button key={k} className={k === selectedKey ? 'on' : ''} onClick={() => pickFactorAndJump(k)}>#{j + 1} {defsMap[k]?.cn}</button>
            ))}
          </div>
        </div>

        <div className="fk-panel">
          <div className="fk-panel-head fk-res-head">
            <b>多因子共振榜</b>
            <span>同时进入多个因子 Top100 的股票，点击行进个股查询</span>
            <div className="fk-hits-seg">
              <button className={hitsMode === 'exact' ? 'on' : ''}
                      onClick={() => changeHitsFilter(() => setHitsMode('exact'))}>单档(恰好)</button>
              <button className={hitsMode === 'gte' ? 'on' : ''}
                      onClick={() => changeHitsFilter(() => setHitsMode('gte'))}>累计(≥)</button>
            </div>
          </div>
          <div className="fk-res-bar">
            <div className="fk-hits-seg fk-hits-seg-lg">
              {[2, 3, 4, 5].map(h => (
                <button key={h} className={hitsMin === h ? 'on' : ''}
                        onClick={() => changeHitsFilter(() => setHitsMin(h))}>
                  {hitsMode === 'exact' ? `${h} 个` : `≥${h} 个`}
                  <em className="fk-hits-cnt">{hitsCountMap[h]}</em>
                </button>
              ))}
            </div>
            <div className="fk-res-bar-right">
              <select value={hitsSort} onChange={e => changeHitsFilter(() => setHitsSort(e.target.value))} title="共振榜排序方式">
                <option value="auto">默认排序</option>
                <option value="hits">命中数优先</option>
                <option value="pct">均分位优先</option>
                <option value="div">股息率优先</option>
                <option value="chg">今日涨幅优先</option>
              </select>
              {filteredHits.length > 50 && (
                <button className="fk-res-more" onClick={() => setHitsShowAll(v => !v)}>
                  {hitsShowAll ? '收起前 50' : `展开全部 ${filteredHits.length}`}
                </button>
              )}
            </div>
          </div>
          <div className="fk-res-status">
            {hitsMode === 'exact'
              ? `恰好命中 ${hitsMin} 个因子 Top100 · 共 ${filteredHits.length} 只（切「累计(≥)」可看至少命中 ${hitsMin} 个的股票）`
              : `命中 ≥${hitsMin} 个因子 Top100 · 共 ${filteredHits.length} 只（切「单档(恰好)」可只看恰好 ${hitsMin} 个的）`}
          </div>
          <div className="fk-res-wrap" ref={hitsWrapRef}>
            <table className="fk-res-table">
              <thead>
                <tr><th>#</th><th>股票</th><th>命中因子</th><th>均分位</th><th>股息率</th><th>今日</th></tr>
              </thead>
              <tbody>
                {(hitsShowAll ? filteredHits : filteredHits.slice(0, 50)).map((r, i) => (
                  <tr key={r.code} onClick={() => onPickStock && onPickStock(r.key, r.name)}>
                    <td className="fk-muted">{i + 1}</td>
                    <td><b>{r.name}</b><div className="fk-sub-cell">{r.industry} · {r.mv_yi ? Math.round(r.mv_yi) + '亿' : ''}</div></td>
                    <td>
                      <span className="fk-hit-badge">{r.hits_n}</span>
                      <span className="fk-hit-tags">
                        {r.hit_factors.map(fk => (
                          <em key={fk} title={`${defsMap[fk]?.cn}（点击切到该因子）`}
                              onClick={e => { e.stopPropagation(); pickFactorAndJump(fk, true) }}>
                            {colLabel(fk)}
                          </em>
                        ))}
                      </span>
                    </td>
                    <td><b>{num(r.avg_pct, 1)}</b></td>
                    <td>{r.D != null ? r.D.toFixed(2) + '%' : '—'}</td>
                    <td className={cls(r.change)}>{pct(r.change)}</td>
                  </tr>
                ))}
                {filteredHits.length === 0 && (
                  <tr><td colSpan={6} className="fk-empty">当前没有{hitsMode === 'exact' ? `恰好命中 ${hitsMin} 个` : `命中 ≥${hitsMin} 个`} Top100 的股票，可切其他档位查看</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* 单因子详情区 */}
      <div className="fk-panel fk-detail-panel" ref={detailRef}>
        <div className="fk-det-head">
          <div className="fk-det-title">
            <span className="fk-rank big">#{activeDef.rank_no}</span>
            <div>
              <div className="fk-det-cn">{activeDef.cn} <span className="fk-det-en">{activeDef.name}</span></div>
              <div className="fk-det-meaning">{activeDef.meaning}</div>
            </div>
          </div>
          <div className="fk-bt-row">
            <span className="fk-bt-ex" title="用户提供的历史回测超额">原回测超额 +{activeDef.backtest_excess}%</span>
            <span className="fk-bt-to">换手 {activeDef.backtest_turnover}%</span>
          </div>
        </div>

        <div className="fk-formula-box">
          <pre>{activeDef.formula}</pre>
          <div className="fk-formula-note">
            腿得分说明：下方各腿列显示<strong>带方向的 z 贡献值</strong>（正值为加分、负值为减分，如低波腿 = −z(σ₆₀)），可直接对照公式验证合成；单因子腿显示原始值。复合腿缺失按截面中性 0 填充；含 σ₆₀ / 振幅 A 的因子要求至少 61 根日 K（上市满约 3 个月）。「回测中性口径」已做 2%/98% 去极值 + z-score + 市值/行业 OLS 中性化，因此股息率最高的股票不一定是中性化后的第 1 名，想看纯 D 排名可切右侧「原始因子值」。
          </div>
        </div>

        {det?.ready && det.factor.key === selectedKey && (
          <div className="fk-sum-row">
            <div className="fk-sum-card"><span>池内股息率中位</span><b>{det.summary?.D_median != null ? det.summary.D_median + '%' : '—'}</b></div>
            <div className="fk-sum-card"><span>池内市值中位</span><b>{det.summary?.mv_median ? Math.round(det.summary.mv_median) + ' 亿' : '—'}</b></div>
            <div className="fk-sum-card"><span>池内平均得分</span><b>{num(det.summary?.score_mean, 2)}</b></div>
            <div className="fk-sum-card"><span>因子有效样本</span><b>{det.total_valid}</b></div>
            <div className="fk-sum-inds">
              <span className="fk-muted">行业集中：</span>
              {(det.summary?.top_industries || []).map(t => (
                <button key={t.name} className={industry === t.name ? 'on' : ''}
                        onClick={() => setIndustry(industry === t.name ? '全部' : t.name)} title={`点击筛选${t.name}行业`}>
                  {t.name} {t.count}
                </button>
              ))}
            </div>
          </div>
        )}

        <div className="fk-det-toolbar">
          <div className="fk-seg">
            <button className={sortMode === 'score' ? 'on' : ''} onClick={() => { setSortMode('score'); setSortKey('factor'); setSortDir('desc') }}>回测中性口径</button>
            <button className={sortMode === 'raw' ? 'on' : ''} onClick={() => { setSortMode('raw'); setSortKey('factor'); setSortDir('desc') }}>原始因子值</button>
          </div>
          <div className="fk-seg">
            {POOL_OPTS.map(n => <button key={n} className={poolN === n ? 'on' : ''} onClick={() => setPoolN(n)}>Top{n}</button>)}
          </div>
          <select className="fk-select" value={industry} onChange={e => setIndustry(e.target.value)}>
            <option value="全部">全部行业</option>
            {(dash.industries || []).map(ind => <option key={ind} value={ind}>{ind}</option>)}
          </select>
          <input className="fk-search" value={q} onChange={e => setQ(e.target.value)} placeholder="筛选池内名称 / 代码…" />
          <button className="fk-csv-btn" onClick={exportCsv} disabled={!filteredRows.length}>⬇ 导出当前筛选 CSV</button>
        </div>

        <div className="fk-table-meta">
          <span>当前筛选 <b>{filteredRows.length}</b> 只（点击任意列头排序；点行进入「个股查询」）</span>
          {loadingDet && <span className="fk-muted">加载中…</span>}
        </div>

        <div className="fk-table-wrap">
          <table className="fk-table">
            <thead>
              <tr>
                <Th className="fk-c-idx" title="该因子当前 Top 池内的名次（点击其他列头重排时仍保留池内名次）">#</Th>
                <Th className="fk-c-name">股票</Th>
                <Th k="factor" title={sortMode === 'score' ? '回测口径：2%/98% 去极值 + z-score + 市值/行业中性化后的最终得分' : '原始因子值（未做行业/市值中性化）'}>
                  {sortMode === 'score' ? '中性因子分' : '原始因子值'}
                </Th>
                <Th k="change">今日涨跌</Th>
                <Th k="ret20d">近20日</Th>
                <Th k="D">股息率</Th>
                <Th k="pe">PE_TTM</Th>
                <Th k="pb">PB</Th>
                <Th k="mv_yi">总市值</Th>
                {(det?.leg_defs || []).map(l => (
                  <Th key={l.key} k={'leg:' + l.key} title={`${l.label}（复合因子为带方向 z 贡献；单因子为原始值）`}>{l.label.replace(' z', '')}</Th>
                ))}
                <th title="PIT 财报期与公告日期（股东户数列下附户数截止日期）">财报/户数期</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {pageRows.map(r => (
                <tr key={r.code} onClick={() => onPickStock && onPickStock(r.key, r.name)}>
                  <td className="fk-c-idx fk-muted">{r.rank}</td>
                  <td className="fk-c-name">
                    <div className="fk-name-main">{r.name}</div>
                    <div className="fk-sub-cell">{r.code} · {r.industry}</div>
                  </td>
                  <td>
                    <b className={sortMode === 'score' ? (r.score > 0 ? 'up' : 'down') : ''}>
                      {sortMode === 'score' ? num(r.score, 3) : fmtRaw(det.factor.key, r.raw_value)}
                    </b>
                    <div className="fk-sub-cell">
                      {sortMode === 'score' ? `原值 ${fmtRaw(det.factor.key, r.raw_value)}` : `中性分 ${num(r.score, 2)}`}
                    </div>
                  </td>
                  <td className={cls(r.change)}>{pct(r.change)}</td>
                  <td className={cls(r.ret20d)}>{pct(r.ret20d)}</td>
                  <td>{r.D != null ? r.D.toFixed(2) + '%' : '—'}</td>
                  <td>{num(r.pe, 2)}</td>
                  <td>{num(r.pb, 2)}</td>
                  <td>{r.mv_yi != null ? (r.mv_yi >= 10000 ? (r.mv_yi / 10000).toFixed(2) + '万亿' : Math.round(r.mv_yi) + '亿') : '—'}</td>
                  {(det?.leg_defs || []).map(l => {
                    const v = r.legs?.[l.key]
                    const isSingle = (det.leg_defs || []).length === 1
                    return (
                      <td key={l.key} className={isSingle ? '' : zCls(v)}>
                        {v == null ? '—' : (isSingle ? fmtRaw(det.factor.key, v) : ((v > 0 ? '+' : '') + num(v, 2)))}
                      </td>
                    )
                  })}
                  <td className="fk-pit-cell">
                    {r.fin_q || '—'}
                    <div className="fk-sub-cell">报 {r.fin_report_date || '—'}</div>
                    {r.holder_date && <div className="fk-sub-cell">户 {r.holder_date.slice(5)}</div>}
                  </td>
                  <td>
                    <button className="fk-go-btn" onClick={e => { e.stopPropagation(); onPickQuant && onPickQuant(r.key) }} title="跳精细查询（QuantLab）看该股深度研究">精细</button>
                  </td>
                </tr>
              ))}
              {!pageRows.length && <tr><td colSpan={20} className="fk-empty">{loadingDet ? '正在加载因子明细…' : '当前筛选条件下暂无股票'}</td></tr>}
            </tbody>
          </table>
        </div>

        <div className="fk-pager">
          <button disabled={safePage <= 1} onClick={() => setPage(1)}>« 首页</button>
          <button disabled={safePage <= 1} onClick={() => setPage(p => Math.max(1, p - 1))}>上一页</button>
          <span>第 {safePage} / {pages} 页</span>
          <button disabled={safePage >= pages} onClick={() => setPage(p => Math.min(pages, p + 1))}>下一页</button>
          <button disabled={safePage >= pages} onClick={() => setPage(pages)}>末页 »</button>
        </div>
      </div>
    </div>
  )
}
