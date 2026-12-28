import React, { useMemo } from 'react'
import ReactECharts from 'echarts-for-react'
import { useViewport } from '../useViewport'

export default function KLineChart({ kline, showMA = true, aiLevels = null }) {
  const { mobile } = useViewport()
  const option = useMemo(() => {
    if (!kline) return {}
    const { dates, ohlc, volume, ma } = kline
    const etf = /^(sh5\d{5}|sz159\d{3})$/.test(String(kline.symbol || '').toLowerCase())
    const digits = etf ? 3 : 2
    const series = [
      {
        name: 'K线', type: 'candlestick', data: ohlc,
        itemStyle: { color: '#d70015', color0: '#1a7f37', borderColor: '#d70015', borderColor0: '#1a7f37' }
      }
    ]
    if (showMA) {
      series.push(
        { name: 'MA5', type: 'line', data: ma.ma5, smooth: true, symbol: 'none', lineStyle: { width: 1, color: '#c25e00' } },
        { name: 'MA10', type: 'line', data: ma.ma10, smooth: true, symbol: 'none', lineStyle: { width: 1, color: '#8944ab' } },
        { name: 'MA20', type: 'line', data: ma.ma20, smooth: true, symbol: 'none', lineStyle: { width: 1, color: '#0071e3' } }
      )
    }
    // AI 价位标注
    if (aiLevels && aiLevels.length >= 3) {
      const [sup, poc, res] = aiLevels
      const closes = ohlc.map(o => o[1])
      const hi = Math.max(...ohlc.map(o => o[3])), lo = Math.min(...ohlc.map(o => o[2]))
      series[0].markArea = {
        silent: true, itemStyle: { color: 'rgba(0,113,227,.07)' },
        data: [[{ yAxis: sup, name: '价值区' }, { yAxis: res }]]
      }
      series[0].markLine = {
        symbol: 'none',
        data: [
          { yAxis: res, lineStyle: { color: '#c25e00', type: 'dashed' }, label: { color: '#c25e00', formatter: `阻力 ${res}` } },
          { yAxis: sup, lineStyle: { color: '#1a7f37', type: 'dashed' }, label: { color: '#1a7f37', formatter: `支撑 ${sup}` } }
        ]
      }
    }

    const volColors = ohlc.map(o => o[1] >= o[0] ? '#d70015' : '#1a7f37')
    // 手机端加大坐标轴 / 提示字号与拖拽条高度，折叠屏展开或横竖屏切换时自动适配
    const fs = mobile ? 12.5 : 10
    const axisBase = { axisLine: { lineStyle: { color: '#d6ccba' } }, axisLabel: { color: '#8a8178', fontSize: fs, margin: mobile ? 7 : 8 } }
    const padL = mobile ? 34 : 58
    const padR = mobile ? 8 : 18
    const topGap = mobile ? 26 : 36

    return {
      backgroundColor: 'transparent',
      animation: false,
      grid: [
        { left: padL, right: padR, top: topGap, height: mobile ? '56%' : '58%' },
        { left: padL, right: padR, top: mobile ? '64%' : '66%', height: mobile ? '21%' : '20%' }
      ],
      xAxis: [
        { type: 'category', data: dates, gridIndex: 0, ...axisBase, axisLabel: { show: false }, splitLine: { show: false } },
        { type: 'category', data: dates, gridIndex: 1, ...axisBase, splitLine: { show: false } }
      ],
      yAxis: [
        { scale: true, gridIndex: 0, position: 'right', ...axisBase, splitLine: { lineStyle: { color: '#f3eee4' } } },
        { gridIndex: 1, position: 'right', ...axisBase, axisLabel: { show: false }, splitLine: { show: false } }
      ],
      tooltip: {
        trigger: 'axis', confine: true, axisPointer: { type: 'cross' }, backgroundColor: '#fffcf6', borderColor: '#d6ccba',
        textStyle: { color: '#241f1a', fontSize: mobile ? 13.5 : 11 },
        formatter: ps => {
          const p = ps?.find(x => x.seriesName === 'K线') || ps?.[0]
          const i = p?.dataIndex
          if (i == null || !ohlc[i]) return ''
          const [o, c, l, h] = ohlc[i], prev = i ? ohlc[i - 1][1] : o
          const chg = prev ? (c / prev - 1) * 100 : 0
          const vol = volume[i] >= 1e8 ? `${(volume[i] / 1e8).toFixed(2)}亿` : `${(volume[i] / 1e4).toFixed(1)}万`
          return `<b>${dates[i]}</b><br/>开盘 ${o.toFixed(digits)}　收盘 <b>${c.toFixed(digits)}</b><br/>最高 ${h.toFixed(digits)}　最低 ${l.toFixed(digits)}<br/>涨跌 ${chg >= 0 ? '+' : ''}${chg.toFixed(2)}%<br/>成交量 ${vol}${etf ? '份' : '股'}`
        },
      },
      dataZoom: [
        { type: 'inside', xAxisIndex: [0, 1], start: 0, end: 100 },
        { type: 'slider', xAxisIndex: [0, 1], height: mobile ? 26 : 16, bottom: mobile ? 4 : 2, backgroundColor: '#fffcf6', fillerColor: 'rgba(148,102,27,.15)', borderColor: '#d6ccba', textStyle: { color: '#8a8178', fontSize: mobile ? 11.5 : 9 } }
      ],
      series: [
        ...series.map((s, i) => ({ ...s, xAxisIndex: 0, yAxisIndex: 0 })),
        { name: '成交量', type: 'bar', xAxisIndex: 1, yAxisIndex: 1, data: volume.map((v, i) => ({ value: v, itemStyle: { color: volColors[i] } })) }
      ]
    }
  }, [kline, showMA, aiLevels, mobile])

  if (!kline) return <div className="chart-empty">加载中...</div>
  return <ReactECharts option={option} style={{ height: '100%', width: '100%' }} notMerge={true} />
}
