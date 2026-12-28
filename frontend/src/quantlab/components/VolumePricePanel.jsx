import React, { useEffect, useState, useMemo } from 'react'
import ReactECharts from 'echarts-for-react'
import { api } from '../api'
import { useViewport } from '../useViewport'

export default function VolumePricePanel({ symbol }) {
  const { mobile } = useViewport()
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    setLoading(true)
    api.getTech(symbol, 120).then(d => { setData(d); setLoading(false) }).catch(() => setLoading(false))
  }, [symbol])

  const option = useMemo(() => {
    if (!data) return {}
    const { dates, ohlc, volume, series } = data
    const turnover = series.turnover
    const axisBase = { axisLine: { lineStyle: { color: '#d6ccba' } }, axisLabel: { color: '#8a8178', fontSize: mobile ? 11.5 : 10 }, splitLine: { show: false } }
    const upColor = '#d70015', downColor = '#1a7f37'
    return {
      backgroundColor: 'transparent', animation: false,
      grid: [
        { left: mobile ? 34 : 52, right: mobile ? 10 : 46, top: mobile ? 34 : 28, height: '46%' },
        { left: mobile ? 34 : 52, right: mobile ? 10 : 46, top: '68%', height: '22%' },
      ],
      legend: { data: ['成交量(万手)', '换手率(%)'], top: 0, textStyle: { color: '#6b6259', fontSize: mobile ? 12 : 10 } },
      tooltip: { trigger: 'axis', axisPointer: { type: 'cross' }, backgroundColor: '#f3eee4', borderColor: '#d6ccba', textStyle: { color: '#241f1a', fontSize: mobile ? 13 : 11 } },
      xAxis: [
        { type: 'category', data: dates, gridIndex: 0, ...axisBase, axisLabel: { show: false } },
        { type: 'category', data: dates, gridIndex: 1, ...axisBase },
      ],
      yAxis: [
        { gridIndex: 0, scale: true, name: '万手', ...axisBase, splitLine: { lineStyle: { color: '#f3eee4' } } },
        { gridIndex: 1, scale: true, name: '%', ...axisBase, splitLine: { show: false } },
      ],
      dataZoom: [{ type: 'inside', xAxisIndex: [0, 1] }, { type: 'slider', xAxisIndex: [0, 1], height: mobile ? 24 : 12, bottom: 2, backgroundColor: '#fffcf6', fillerColor: 'rgba(148,102,27,.15)', borderColor: '#d6ccba', textStyle: { color: '#8a8178', fontSize: mobile ? 11 : 9 } }],
      series: [
        {
          name: '成交量(万手)', type: 'bar', xAxisIndex: 0, yAxisIndex: 0,
          data: volume.map((v, i) => ({ value: +(v / 10000 / 100).toFixed(2), itemStyle: { color: ohlc[i][1] >= ohlc[i][0] ? upColor : downColor } })),
        },
        {
          name: '换手率(%)', type: 'line', xAxisIndex: 1, yAxisIndex: 1,
          data: turnover, smooth: true, symbol: 'none', connectNulls: true,
          lineStyle: { color: '#c25e00', width: 1.6 }, itemStyle: { color: '#c25e00' },
          areaStyle: { color: 'rgba(194,94,0,.12)' },
        },
      ],
    }
  }, [data, mobile])

  if (loading || !data) return <div className="panel-content"><div className="empty-hint">量价数据计算中...</div></div>

  const vp = data.volume_price
  const st = vp.strategy
  const lt = data.latest.turnover
  const lvr = data.latest.volume_ratio
  const counts = vp.counts
  const maxCount = Math.max(...Object.values(counts), 1)
  const toneColor = { buy: 'var(--up)', sell: 'var(--down)', warn: '#c25e00', neutral: 'var(--cyan)' }
  const positionColor = { 高位: 'var(--up)', 低位: 'var(--down)', 中位: '#c25e00' }

  return (
    <div className="panel-content">
      <div className="control-row">
        <span className="ifind-title">量价结合 · 换手率 · {data.name}</span>
        <span className={'data-src-badge ' + (String(data.source || '').includes('同花顺') ? 'ths' : '')}>{data.source || '数据源'}</span>
        <span className="api-badge">GET /api/tech/{symbol} ✓</span>
        <span className="snapshot">换手率来源 {data.turnover_source}</span>
      </div>

      <div className="vp-top">
        <div className="vp-metric">
          <div className="vpm-k">当日换手率</div>
          <div className="vpm-v" style={{ color: lt > 5 ? 'var(--up)' : 'var(--txt)' }}>{lt != null ? lt + '%' : '—'}</div>
          <div className="vpm-sub">{lt == null ? '无流通股本数据' : lt > 5 ? '交投活跃' : lt > 1.5 ? '温和活跃' : lt < 0.5 ? '缩量低迷' : '正常水平'}</div>
        </div>
        <div className="vp-metric">
          <div className="vpm-k">量比(5日)</div>
          <div className="vpm-v" style={{ color: lvr > 1.5 ? 'var(--up)' : 'var(--txt)' }}>{lvr != null ? lvr : '—'}</div>
          <div className="vpm-sub">{lvr == null ? '—' : lvr > 1.5 ? '明显放量' : lvr < 0.7 ? '缩量' : '量能平稳'}</div>
        </div>
        <div className="vp-metric wide">
          <div className="vpm-k">近20日主导量价关系</div>
          <div className="vpm-v" style={{ color: 'var(--cyan)', fontSize: 16 }}>
            {vp.dominant}
            {st && <span style={{ fontSize: 10, color: 'var(--muted)', fontWeight: 400, marginLeft: 8 }}>形态：{st.shape}</span>}
          </div>
          <div className="vpm-sub">{vp.interpretation}</div>
          {vp.meaning && <div className="vpm-sub" style={{ marginTop: 4, opacity: .85 }}>{vp.meaning}</div>}
        </div>
      </div>

      <div className="vp-body">
        <div className="vp-chart"><ReactECharts option={option} style={{ height: '100%', width: '100%' }} notMerge={true} /></div>
        <div className="vp-side">
          <div className="vp-side-title">量价关系分布（近20日）</div>
          {Object.entries(counts).sort((a, b) => b[1] - a[1]).map(([k, n]) => (
            <div className="vp-bar-row" key={k}>
              <span className="vp-bar-label">{k}</span>
              <div className="vp-bar-track"><div className="vp-bar-fill" style={{ width: `${n / maxCount * 100}%` }}></div></div>
              <span className="vp-bar-num">{n}</span>
            </div>
          ))}
          <div className="vp-tip">{vp.tip}</div>
        </div>
      </div>

      {st && (
        <div className="vp-strategy">
          <div className="vps-head">
            <span className="chip-read-title">实战解读 · 结合当前情境</span>
            <span className="vps-tags">
              <span className="vps-tag" style={{ color: positionColor[st.position] }}>位置 {st.position} {st.position_pct}%</span>
              <span className="vps-tag">{st.trend}</span>
              <span className="vps-tag">{st.turnover_state}</span>
            </span>
          </div>
          <div className="vps-situation">{st.situation}</div>

          <div className="vps-cols">
            <div className="vps-col">
              <div className="vps-col-title">可能的原因</div>
              {st.causes.map((c, i) => (
                <div className="vps-cause" key={i}>
                  <div className="vps-cause-t">{c.title}</div>
                  <div className="vps-cause-x">{c.text}</div>
                </div>
              ))}
            </div>
            <div className="vps-col advice">
              <div className="vps-col-title">操作建议</div>
              <div className="vps-action" style={{ color: toneColor[st.advice.tone] }}>
                {st.advice.action}
                <span className="vps-size">建议仓位 {st.advice.position_size}</span>
              </div>
              <div className="vps-adv-row"><span className="vps-adv-k buy">买/卖点</span><span className="vps-adv-v">{st.advice.entry}</span></div>
              <div className="vps-adv-row"><span className="vps-adv-k stop">止损</span><span className="vps-adv-v">{st.advice.stop_loss}</span></div>
              <div className="vps-adv-row"><span className="vps-adv-k target">止盈/目标</span><span className="vps-adv-v">{st.advice.take_profit}</span></div>
              <div className="vps-levels">支撑 {st.advice.support} · 阻力 {st.advice.resistance}</div>
            </div>
          </div>
          <div className="chip-tip">{st.risk_note}</div>
        </div>
      )}
    </div>
  )
}
