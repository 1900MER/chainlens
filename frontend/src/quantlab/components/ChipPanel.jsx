import React, { useEffect, useState, useMemo } from 'react'
import ReactECharts from 'echarts-for-react'
import { api } from '../api'
import { useViewport } from '../useViewport'

const TAG_STYLE = {
  '现象': { bg: 'rgba(148,102,27,.14)', color: '#94661b' },
  '原因': { bg: 'rgba(194,94,0,.14)', color: '#c25e00' },
  '含义': { bg: 'rgba(0,113,227,.14)', color: '#0071e3' },
  '主力': { bg: 'rgba(137,68,171,.16)', color: '#8944ab' },
}

export default function ChipPanel({ symbol }) {
  const { mobile } = useViewport()
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(false)
  const [showPrev, setShowPrev] = useState(true)

  useEffect(() => {
    setLoading(true)
    api.getChips(symbol, 250).then(d => { setData(d); setLoading(false) }).catch(() => setLoading(false))
  }, [symbol])

  const option = useMemo(() => {
    if (!data) return {}
    const { price_bins, chip_pct, poc, price, range90, evolution } = data
    // 聚焦 90% 成本区附近，保留细档位但仍给一定留白
    const pad = (range90[1] - range90[0]) * 0.25
    const lo = range90[0] - pad, hi = range90[1] + pad
    const idxs = price_bins.map((p, i) => i).filter(i => price_bins[i] >= lo && price_bins[i] <= hi)
    const bins = idxs.map(i => price_bins[i])
    const vals = idxs.map(i => chip_pct[i])
    const nearestPrice = bins.reduce((a, b) => Math.abs(b - price) < Math.abs(a - price) ? b : a, bins[0])

    // 一月前的同轴线分布（与当前共用 axis，可叠加对比）
    let prevSeries = null
    if (evolution && evolution.axis && evolution.chip_pct_prev && bins.length) {
      const [axLo, axHi] = evolution.axis
      const step = (axHi - axLo) / evolution.chip_pct_prev.length
      prevSeries = bins.map(pc => {
        const idx = Math.round((pc - axLo) / step - 0.5)
        return idx >= 0 && idx < evolution.chip_pct_prev.length ? evolution.chip_pct_prev[idx] : 0
      })
    }
    const step = Math.max(1, Math.round(bins.length / 9))

    const prPeaks = data.peak_research?.peaks || []
    const series = [{
      name: '当前筹码', type: 'bar', data: vals, barWidth: '92%',
      itemStyle: {
        borderRadius: [0, 1, 1, 0],
        color: p => {
          const pc = bins[p.dataIndex]
          const half = (bins[1] - bins[0])
          if (Math.abs(pc - poc) < half * 1.2) return '#c25e00'
          return pc <= price ? '#d70015' : '#1a7f37'
        },
      },
      markLine: {
        symbol: 'none', silent: true,
        data: [
          { yAxis: String(poc), lineStyle: { color: '#c25e00', width: 1.5 },
            label: { formatter: 'POC ' + poc, color: '#c25e00', position: 'insideEndTop', fontSize: mobile ? 12 : 10, fontWeight: 'bold' } },
          { yAxis: String(nearestPrice), lineStyle: { color: '#94661b', type: 'dashed', width: 1.5 },
            label: { formatter: '现价 ' + price, color: '#94661b', position: 'insideEndBottom', fontSize: mobile ? 12 : 10 } },
        ],
      },
    }]
    if (prevSeries) {
      series.push({
        name: '一月前', type: 'line', data: prevSeries, smooth: true, symbol: 'none',
        lineStyle: { color: '#6b6259', width: 1.4, type: 'dashed' },
        z: 5,
      })
    }
    if (prPeaks.length) {
      const peakData = prPeaks.map((pk, i) => {
        let bi = 0
        bins.forEach((b, j) => { if (Math.abs(b - pk.price) < Math.abs(bins[bi] - pk.price)) bi = j })
        return { value: [+(vals[bi] + (Math.max(...vals) * 0.02)).toFixed(3), bi], peak: pk, idx: i }
      })
      series.push({
        name: '主要筹码峰', type: 'scatter', data: peakData,
        symbol: 'circle',
        symbolSize: (val, params) => (params.data.idx === 0 ? (mobile ? 11 : 9) : (mobile ? 9 : 7)),
        itemStyle: {
          color: p => (p.data.idx === 0 ? '#8944ab' : '#94661b'),
          borderColor: '#fff', borderWidth: 1,
        },
        label: {
          show: true, position: 'right', distance: 4,
          formatter: p => {
            const halfBin = bins.length > 1 ? Math.abs(bins[1] - bins[0]) : 0
            // 主峰与 POC 重合时只保留圆点，避免与 POC 标签重叠
            if (Math.abs(p.data.peak.price - poc) <= halfBin * 1.2) return ''
            return p.data.idx === 0 ? `主峰 ${p.data.peak.price}` : `${p.data.peak.price}`
          },
          color: p => (p.data.idx === 0 ? '#8944ab' : '#6b6259'),
          fontSize: mobile ? 11 : 9, fontWeight: p => (p.data.idx === 0 ? 'bold' : 'normal'),
        },
        z: 12,
      })
    }
    const legendData = ['当前筹码']
    if (prevSeries) legendData.push('一月前')
    if (prPeaks.length) legendData.push('主要筹码峰')
    return {
      backgroundColor: 'transparent', animation: false,
      legend: { show: legendData.length > 1, top: 0, right: 6, itemWidth: 12, itemHeight: 8,
        textStyle: { color: '#6b6259', fontSize: mobile ? 12 : 9 }, data: legendData },
      grid: { left: mobile ? 50 : 58, right: mobile ? 12 : 26, top: (prevSeries || prPeaks.length) ? (mobile ? 34 : 24) : 12, bottom: mobile ? 24 : 26 },
      tooltip: {
        trigger: 'axis', axisPointer: { type: 'shadow' }, backgroundColor: '#f3eee4', borderColor: '#d6ccba',
        textStyle: { color: '#241f1a', fontSize: mobile ? 13 : 11 },
        formatter: p => {
          const bar = p.find(x => x.seriesName === '当前筹码') || p[0]
          const i = bar.dataIndex
          const pc = bins[i]
          const half = (bins[1] - bins[0])
          const tag = Math.abs(pc - poc) < half * 1.2 ? '（POC）' : pc <= price ? '（获利）' : '（套牢）'
          let s = `价格 ${Number(pc).toFixed(2)} 元 ${tag}<br/>当前 ${vals[i]}%`
          if (prevSeries) s += `<br/>一月前 ${prevSeries[i]}%`
          return s
        },
      },
      xAxis: {
        type: 'value', name: '占比%', nameLocation: 'end', nameGap: 6,
        nameTextStyle: { color: '#8a8178', fontSize: mobile ? 12 : 10 },
        axisLabel: { color: '#8a8178', fontSize: mobile ? 11 : 9, formatter: v => v + '%' },
        axisLine: { lineStyle: { color: '#d6ccba' } }, splitLine: { lineStyle: { color: '#f3eee4' } },
      },
      yAxis: {
        type: 'category', data: bins,
        axisLabel: { color: '#6b6259', fontSize: mobile ? 11 : 9, interval: step - 1, formatter: v => Number(v).toFixed(1) },
        axisLine: { lineStyle: { color: '#d6ccba' } }, splitLine: { show: false }, axisTick: { show: false },
      },
      series,
    }
  }, [data, mobile])

  if (loading || !data) return <div className="panel-content"><div className="empty-hint">筹码分布计算中...</div></div>

  const legendData = (option.legend?.data || []).filter(x => x !== '一月前')
  const chartOption = showPrev ? option : {
    ...option,
    series: option.series?.filter(s => s.name !== '一月前'),
    legend: { ...(option.legend || {}), show: legendData.length > 1, data: legendData },
  }
  const profit = data.profit_ratio
  const trapped = data.trapped_ratio != null ? data.trapped_ratio : +(100 - profit).toFixed(1)
  const evo = data.evolution
  const pr = data.peak_research
  const mf = evo?.main_force
  const tagStyle = t => TAG_STYLE[t] || TAG_STYLE['现象']

  return (
    <div className="panel-content">
      <div className="control-row">
        <span className="ifind-title">筹码峰分布 · {data.name}</span>
        <span className={'data-src-badge ' + (String(data.source || '').includes('同花顺') ? 'ths' : '')}>{data.source || '数据源'}</span>
        <span className="api-badge">GET /api/chips/{symbol} ✓</span>
        <button className={'btn-outline ' + (showPrev ? 'on' : '')} onClick={() => setShowPrev(v => !v)}>
          {showPrev ? '✓ ' : ''}叠加一月前
        </button>
        <span className="snapshot">{data.dates} 日 · {data.price_bins.length} 档</span>
      </div>

      <div className="chip-top">
        <div className="chip-metric"><div className="cm-k">获利比例</div><div className="cm-v" style={{ color: 'var(--up)' }}>{profit}%</div></div>
        <div className="chip-metric"><div className="cm-k">套牢比例</div><div className="cm-v" style={{ color: 'var(--down)' }}>{trapped}%</div></div>
        <div className="chip-metric"><div className="cm-k">平均成本</div><div className="cm-v">{data.avg_cost}</div></div>
        <div className="chip-metric"><div className="cm-k">控制价 POC</div><div className="cm-v" style={{ color: '#c25e00' }}>{data.poc}</div></div>
        <div className="chip-metric"><div className="cm-k">70%成本区</div><div className="cm-v sm">{data.range70[0]}~{data.range70[1]}</div></div>
        <div className="chip-metric"><div className="cm-k">90%集中度</div><div className="cm-v">{data.concentration90}</div></div>
        <div className="chip-metric"><div className="cm-k">现价</div><div className="cm-v" style={{ color: 'var(--accent)' }}>{data.price}</div></div>
      </div>

      <div className="chip-body">
        <div className="chip-chart"><ReactECharts option={chartOption} style={{ height: '100%', width: '100%' }} notMerge={true} /></div>
        <div className="chip-side">
          <div className="chip-legend">
            <span><i style={{ background: '#d70015' }}></i>获利筹码（成本低于现价）</span>
            <span><i style={{ background: '#1a7f37' }}></i>套牢筹码（成本高于现价）</span>
            <span><i style={{ background: '#c25e00' }}></i>POC 筹码最密集价</span>
            <span><i style={{ background: '#6b6259' }}></i>一月前筹码（虚线对比）</span>
            {pr?.peaks?.length > 0 && <span><i style={{ background: '#8944ab' }}></i>主要筹码峰（紫色=主峰圆点标记）</span>}
          </div>
          <div className="chip-read">
            <div className="chip-read-title">现状解读 · 现象 / 原因 / 含义</div>
            {(data.status || []).map((s, i) => {
              const st = tagStyle(s.tag)
              return <div className="ex-row" key={i}>
                <span className="ex-tag" style={{ color: st.color, borderColor: st.bg, background: st.bg }}>{s.tag}</span>
                <span className="ex-text"><b>{s.title}：</b>{s.text}</span>
              </div>
            })}
          </div>
          <div className="chip-tip">{data.note}</div>
        </div>
      </div>

      {pr && (
        <div className="peak-block">
          <div className="mf-head">
            <span className="chip-read-title">筹码峰型研究 · 单峰 / 双峰 / 多峰</span>
            <div className="peak-badges">
              <span className={'peak-badge ' + (pr.type || '')}>{pr.shape}</span>
              <span className="peak-pattern">{pr.pattern}</span>
            </div>
          </div>
          <div className="peak-metrics">
            <div className="peak-metric"><div className="cm-k">主要峰数量</div><div className="cm-v sm">{pr.peak_count} 个</div></div>
            <div className="peak-metric"><div className="cm-k">主峰位置</div><div className="cm-v sm" style={{ color: '#8944ab' }}>{pr.main_peak.price}</div></div>
            <div className="peak-metric"><div className="cm-k">主峰筹码占比</div><div className="cm-v sm">{pr.main_peak.weight}%</div></div>
            <div className="peak-metric"><div className="cm-k">主峰距现价</div><div className="cm-v sm" style={{ color: pr.main_peak.distance_pct >= 0 ? 'var(--up)' : 'var(--down)' }}>{pr.main_peak.distance_pct >= 0 ? '+' : ''}{pr.main_peak.distance_pct}%</div></div>
            <div className="peak-metric"><div className="cm-k">上方压力峰</div><div className="cm-v sm">{pr.resistance ? pr.resistance.price : '—'}</div></div>
            <div className="peak-metric"><div className="cm-k">下方支撑峰</div><div className="cm-v sm">{pr.support ? pr.support.price : '—'}</div></div>
          </div>
          <div className="peak-list">
            {pr.peaks.map((pk, i) => (
              <div className={'peak-card' + (i === 0 ? ' main' : '')} key={i}>
                <div className="pc-head">
                  <span className="pc-rank">{pk.role}</span>
                  <span className="pc-price">{pk.price}</span>
                  <span className={'pc-side ' + pk.side}>{pk.side_name}</span>
                </div>
                <div className="pc-bar">
                  <i style={{ width: Math.max(5, Math.round(pk.weight / Math.max(pr.peaks[0].weight, 0.01) * 100)) + '%' }} />
                </div>
                <div className="pc-meta">筹码占比 {pk.weight}% · 峰区 {pk.range[0]}~{pk.range[1]} · 距现价 {pk.distance_pct >= 0 ? '+' : ''}{pk.distance_pct}%</div>
              </div>
            ))}
          </div>
          {pr.migration && (
            <div className="peak-mig">
              <span className="peak-mig-k">近一月峰位迁移</span>
              <span>{pr.migration.text}</span>
            </div>
          )}
          <div className="mf-explain">
            {(pr.status || []).map((s, i) => {
              const st = tagStyle(s.tag)
              return <div className="ex-row" key={i}>
                <span className="ex-tag" style={{ color: st.color, borderColor: st.bg, background: st.bg }}>{s.tag}</span>
                <span className="ex-text"><b>{s.title}：</b>{s.text}</span>
              </div>
            })}
          </div>
          <div className="chip-tip">{pr.note}</div>
        </div>
      )}

      {evo && mf && (
        <div className="mf-block">
          <div className="mf-head">
            <span className="chip-read-title">近一月筹码演化 · 主力筹码推断</span>
            <span className={'mf-behavior ' + (mf.behavior_tag || 'neutral')}>{mf.behavior}</span>
          </div>
          <div className="mf-grid">
            <div className="mf-metric"><div className="cm-k">主力成本区</div><div className="cm-v sm">{mf.cost_zone[0]} ~ {mf.cost_zone[1]}</div></div>
            <div className="mf-metric"><div className="cm-k">控盘度</div><div className="cm-v sm">{mf.control}</div></div>
            <div className="mf-metric"><div className="cm-k">POC 迁移</div><div className="cm-v sm">{evo.poc_prev} → {evo.poc_now} <span style={{ color: evo.poc_shift >= 0 ? 'var(--up)' : 'var(--down)' }}>({evo.poc_shift >= 0 ? '+' : ''}{evo.poc_shift})</span></div></div>
            <div className="mf-metric"><div className="cm-k">获利盘变化</div><div className="cm-v sm">{evo.profit_prev}% → {evo.profit_now}%</div></div>
            <div className="mf-metric"><div className="cm-k">集中度变化</div><div className="cm-v sm">{evo.conc_prev} → {evo.conc_now}</div></div>
            <div className="mf-metric"><div className="cm-k">近月涨跌</div><div className="cm-v sm" style={{ color: evo.price_shift >= 0 ? 'var(--up)' : 'var(--down)' }}>{evo.price_shift >= 0 ? '+' : ''}{evo.price_shift}%</div></div>
          </div>
          <div className="mf-explain">
            {(evo.narrative || []).map((n, i) => {
              const st = tagStyle(n.tag)
              return <div className="ex-row" key={i}>
                <span className="ex-tag" style={{ color: st.color, borderColor: st.bg, background: st.bg }}>{n.tag}</span>
                <span className="ex-text">{n.text}</span>
              </div>
            })}
          </div>
          <div className="chip-tip">{evo.note}</div>
        </div>
      )}
    </div>
  )
}
