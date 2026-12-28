import React, { useEffect, useMemo, useState } from 'react'
import ReactECharts from 'echarts-for-react'
import { api } from '../api'
import { useViewport } from '../useViewport'

const fmt = (v, digits = 2) => Number.isFinite(v) ? Number(v).toFixed(digits) : '—'
const avg = arr => arr.length ? arr.reduce((a, b) => a + b, 0) / arr.length : null

function pivots(ohlc, dif) {
  const highs = [], lows = []
  for (let i = Math.max(3, ohlc.length - 130); i < ohlc.length - 3; i++) {
    const win = ohlc.slice(i - 3, i + 4)
    if (ohlc[i][3] >= Math.max(...win.map(o => o[3]))) highs.push({ i, price: ohlc[i][3], dif: dif[i] })
    if (ohlc[i][2] <= Math.min(...win.map(o => o[2]))) lows.push({ i, price: ohlc[i][2], dif: dif[i] })
  }
  return { highs, lows }
}

function analyze(data, digits = 2) {
  const { dates, ohlc, volume, ma, macd } = data
  const f = v => fmt(v, digits)
  const n = ohlc.length, last = n - 1, price = ohlc[last][1]
  const p = pivots(ohlc, macd.dif)
  const low20 = Math.min(...ohlc.slice(-20).map(o => o[2]))
  const high20 = Math.max(...ohlc.slice(-20).map(o => o[3]))
  const low60 = Math.min(...ohlc.slice(-60).map(o => o[2]))
  const high60 = Math.max(...ohlc.slice(-60).map(o => o[3]))
  const supportCandidates = [...p.lows.map(x => x.price), low20, low60].filter(v => v < price * .995)
  const resistanceCandidates = [...p.highs.map(x => x.price), high20, high60, ohlc[last][3]].filter(v => v > price * 1.005)
  const support = supportCandidates.length ? Math.max(...supportCandidates) : null
  const resistance = resistanceCandidates.length ? Math.min(...resistanceCandidates) : null
  const position = high20 > low20 ? Math.max(0, Math.min(100, (price - low20) / (high20 - low20) * 100)) : 50
  const m5 = ma.ma5[last], m10 = ma.ma10[last], m20 = ma.ma20[last], m60 = ma.ma60[last]
  const trend = m5 > m10 && m10 > m20 ? '短期多头排列' : m5 < m10 && m10 < m20 ? '短期空头排列' : price > m20 && m20 > m60 ? '中期趋势偏强' : price < m20 && m20 < m60 ? '中期趋势偏弱' : '均线交织 · 震荡'

  const events = []
  const add = (i, name, signal, text, kind = 'candle') => events.push({ i, date: dates[i], name, signal, text, kind })
  for (let i = Math.max(20, n - 12); i < n; i++) {
    const [open, close, low, high] = ohlc[i]
    const [po, pc, pl, ph] = ohlc[i - 1]
    const range = high - low, body = Math.abs(close - open)
    if (range <= 0) continue
    const upper = high - Math.max(open, close), lower = Math.min(open, close) - low
    const volRatio = avg(volume.slice(i - 20, i)) ? volume[i] / avg(volume.slice(i - 20, i)) : null
    if (close > open && pc < po && open <= pc && close >= po) add(i, '看涨吞没', 'up', '当日阳线实体覆盖前一日阴线实体，显示多方短线重新取得主动。')
    if (close < open && pc > po && open >= pc && close <= po) add(i, '看跌吞没', 'down', '当日阴线实体覆盖前一日阳线实体，显示空方短线下压力量增强。')
    if (body <= range * .1) add(i, '十字星', 'neutral', '开盘价与收盘价接近，反映多空分歧加大；需结合次日方向确认。')
    if (lower >= body * 2 && upper <= Math.max(body, range * .12) && close >= low + range * .6) add(i, '锤头线 / 长下影', 'up', '盘中下探后被明显买回，下方出现承接，但不等于趋势已经反转。')
    if (upper >= body * 2 && lower <= Math.max(body, range * .12) && close <= low + range * .4) add(i, '射击之星 / 长上影', 'down', '盘中冲高后回落，上方抛压较明显，需观察随后能否收复上影线。')
    const first = ohlc[i - 2], middle = ohlc[i - 1]
    const firstBody = Math.abs(first[1] - first[0])
    if (first[1] < first[0] && Math.abs(middle[1] - middle[0]) < firstBody * .45 && close > open && close > (first[0] + first[1]) / 2) add(i, '早晨之星', 'up', '长阴、小实体、阳线三段组合，提示下跌动能缓和并出现修复迹象。')
    if (first[1] > first[0] && Math.abs(middle[1] - middle[0]) < firstBody * .45 && close < open && close < (first[0] + first[1]) / 2) add(i, '黄昏之星', 'down', '长阳、小实体、阴线三段组合，提示上涨动能缓和并出现回落风险。')
    if (low > ph && (low - ph) / ph >= .003) add(i, '向上跳空缺口', 'up', `缺口区间 ${f(ph)}–${f(low)}，反映开盘定价明显上移；缺口下沿可观察承接。`, 'gap')
    if (high < pl && (pl - high) / pl >= .003) add(i, '向下跳空缺口', 'down', `缺口区间 ${f(high)}–${f(pl)}，反映开盘定价明显下移；缺口上沿可能形成压力。`, 'gap')
    const prevHigh = Math.max(...ohlc.slice(i - 20, i).map(o => o[3]))
    const prevLow = Math.min(...ohlc.slice(i - 20, i).map(o => o[2]))
    if (close > prevHigh) add(i, volRatio >= 1.2 ? '放量突破20日高点' : '突破20日高点', 'up', `收盘突破前20日高点 ${f(prevHigh)}，当日量能约为20日均量的 ${volRatio ? volRatio.toFixed(2) : '—'} 倍。`, 'break')
    if (close < prevLow) add(i, volRatio >= 1.2 ? '放量跌破20日低点' : '跌破20日低点', 'down', `收盘跌破前20日低点 ${f(prevLow)}，当日量能约为20日均量的 ${volRatio ? volRatio.toFixed(2) : '—'} 倍。`, 'break')
  }
  events.sort((a, b) => b.i - a.i)

  let divergence = { signal: 'neutral', name: '暂未发现经典 MACD 背离', text: '最近两个有效波段高点或低点未形成“价格与 DIF 明显反向”的组合。' }
  const ph = p.highs.slice(-2), pl = p.lows.slice(-2)
  if (ph.length === 2 && ph[1].i - ph[0].i >= 5 && ph[1].price > ph[0].price * 1.003 && ph[1].dif < ph[0].dif - .01) {
    divergence = { signal: 'down', name: 'MACD 顶背离', text: `${dates[ph[1].i]} 价格高点高于前高，但 DIF 低于前高，提示上涨动能减弱，需等待价格确认。` }
  } else if (pl.length === 2 && pl[1].i - pl[0].i >= 5 && pl[1].price < pl[0].price * .997 && pl[1].dif > pl[0].dif + .01) {
    divergence = { signal: 'up', name: 'MACD 底背离', text: `${dates[pl[1].i]} 价格低点低于前低，但 DIF 高于前低，提示下跌动能减弱，需等待价格确认。` }
  }
  return { price, support, resistance, position, low20, high20, trend, events: events.slice(0, 6), divergence }
}

export default function PatternPanel({ symbol }) {
  const { mobile } = useViewport()
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const digits = /^(sh5\d{5}|sz159\d{3})$/.test(String(symbol || '').toLowerCase()) ? 3 : 2
  const f = v => fmt(v, digits)

  useEffect(() => {
    setLoading(true); setError(''); setData(null)
    api.getKline(symbol, 250).then(setData).catch(e => setError(e.message || '形态数据加载失败')).finally(() => setLoading(false))
  }, [symbol])

  // 手机聚焦最近40根、桌面90根，避免久远的大波动把近期K线压扁
  const chartData = useMemo(() => {
    if (!data?.ohlc?.length) return null
    const cut = Math.max(0, data.ohlc.length - (mobile ? 40 : 90))
    const slice = arr => (Array.isArray(arr) ? arr.slice(cut) : arr)
    return {
      ...data,
      dates: data.dates.slice(cut), ohlc: data.ohlc.slice(cut), volume: data.volume.slice(cut),
      ma: Object.fromEntries(Object.entries(data.ma).map(([k, v]) => [k, slice(v)])),
      macd: { dif: slice(data.macd.dif), dea: slice(data.macd.dea), macd: slice(data.macd.macd) },
    }
  }, [data, mobile])
  const result = useMemo(() => chartData?.ohlc?.length >= 30 ? analyze(chartData, digits) : null, [chartData, digits])
  const option = useMemo(() => {
    if (!chartData || !result) return {}
    const { dates, ohlc } = chartData
    // 同一日期只保留一个编号，圆点放在对应K线下方/上方，避免遮住蜡烛
    const marks = result.events.filter((e, i, arr) => arr.findIndex(x => x.i === e.i) === i).slice(0, 3).map((e, idx) => ({
      name: e.name, coord: [dates[e.i], e.signal === 'down' ? ohlc[e.i][3] : ohlc[e.i][2]],
      value: idx + 1, symbol: 'circle', symbolSize: mobile ? 18 : 20,
      symbolOffset: e.signal === 'down' ? [0, -11] : [0, 11],
      itemStyle: { color: e.signal === 'up' ? '#d70015' : e.signal === 'down' ? '#1a7f37' : '#94661b', borderColor: '#fffcf6', borderWidth: 2 },
      label: { show: true, formatter: String(idx + 1), color: '#fff', fontSize: 10, fontWeight: 700 },
    }))
    const lines = [
      result.support && { yAxis: result.support, lineStyle: { color: '#1a7f37', type: 'dashed', width: 1.3, opacity: .9 } },
      result.resistance && { yAxis: result.resistance, lineStyle: { color: '#d70015', type: 'dashed', width: 1.3, opacity: .9 } },
    ].filter(Boolean)
    const lows = [...ohlc.map(o => o[2]), result.support].filter(Number.isFinite)
    const highs = [...ohlc.map(o => o[3]), result.resistance].filter(Number.isFinite)
    const lo = Math.min(...lows), hi = Math.max(...highs), pad = Math.max((hi - lo) * .06, .01)
    return {
      backgroundColor: 'transparent', animation: false,
      grid: { left: mobile ? 8 : 18, right: mobile ? 50 : 64, top: 12, bottom: mobile ? 28 : 24 },
      tooltip: {
        trigger: 'axis', confine: true, transitionDuration: 0,
        axisPointer: { type: 'cross', label: { backgroundColor: '#6b6259' }, crossStyle: { color: '#b9ad9b' } },
        backgroundColor: '#fffcf6', borderColor: '#d6ccba', borderWidth: 1,
        padding: mobile ? [9, 11] : [9, 12],
        extraCssText: 'border-radius:8px;box-shadow:0 6px 20px rgba(60,45,25,.16);',
        textStyle: { color: '#241f1a', fontSize: mobile ? 12.5 : 11.5, lineHeight: mobile ? 19 : 17 },
        formatter: params => {
          const i = params?.[0]?.dataIndex
          if (i == null || !ohlc[i]) return ''
          const [o, c, l, h] = ohlc[i], prev = i ? ohlc[i - 1][1] : o
          const chg = prev ? (c / prev - 1) * 100 : 0
          const amp = prev ? (h - l) / prev * 100 : 0
          const col = chg >= 0 ? '#d70015' : '#1a7f37'
          const vol = chartData.volume?.[i]
          const volTxt = vol == null ? '—' : (vol >= 1e8 ? `${(vol / 1e8).toFixed(2)}亿` : `${(vol / 1e4).toFixed(1)}万`)
          const row = (k, v, color) => `<div style="display:flex;justify-content:space-between;gap:18px;line-height:${mobile ? 19 : 17}px"><span style="color:#8a8178">${k}</span><b style="font-weight:600;color:${color || '#241f1a'};font-variant-numeric:tabular-nums">${v}</b></div>`
          const maRow = ['ma5', 'ma10', 'ma20'].map(k => {
            const v = chartData.ma?.[k]?.[i]
            const color = k === 'ma5' ? '#c25e00' : k === 'ma10' ? '#8944ab' : '#0071e3'
            return v == null ? '' : `<span style="color:${color}">${k.toUpperCase()} ${f(v)}</span>`
          }).filter(Boolean).join('<span style="color:#d6ccba"> · </span>')
          const dayEvents = (result.events || []).filter(e => e.i === i)
          const evHtml = dayEvents.length ? `<div style="margin-top:6px;padding-top:6px;border-top:1px dashed #e2d7c5"><span style="display:inline-block;padding:1px 6px;border-radius:4px;background:rgba(148,102,27,.12);color:#94661b;font-size:${mobile ? 11.5 : 10.5};line-height:1.5">${dayEvents.map(e => e.name).join(' / ')}</span></div>` : ''
          return `<div style="min-width:${mobile ? 164 : 176}px">
            <div style="display:flex;justify-content:space-between;align-items:baseline;gap:14px;margin-bottom:5px;padding-bottom:5px;border-bottom:1px solid #e9dfcf;line-height:${mobile ? 20 : 18}px">
              <b style="font-size:${mobile ? 13 : 12}px">${dates[i]}</b>
              <b style="color:${col};font-size:${mobile ? 13 : 12}px;font-variant-numeric:tabular-nums">${chg >= 0 ? '+' : ''}${chg.toFixed(2)}%</b>
            </div>
            ${row('开盘', f(o))}
            ${row('收盘', f(c), col)}
            ${row('最高', f(h))}
            ${row('最低', f(l))}
            ${row('振幅', `${amp.toFixed(2)}%`)}
            ${row('成交量', `${volTxt}${/^(sh5\d{5}|sz159\d{3})$/.test(String(symbol || '').toLowerCase()) ? '份' : '股'}`)}
            ${maRow ? `<div style="margin-top:5px;padding-top:5px;border-top:1px solid #e9dfcf;line-height:${mobile ? 19 : 17}px;display:flex;gap:8px;flex-wrap:wrap;font-size:${mobile ? 11.5 : 10.5}px">${maRow}</div>` : ''}
            ${evHtml}
          </div>`
        },
      },
      xAxis: { type: 'category', data: dates, boundaryGap: true, axisLine: { lineStyle: { color: '#d6ccba' } }, axisTick: { show: false }, axisLabel: { color: '#6b6259', fontSize: mobile ? 11 : 10, hideOverlap: true, margin: 9 } },
      yAxis: { type: 'value', min: +(lo - pad).toFixed(digits), max: +(hi + pad).toFixed(digits), position: 'right', axisLine: { show: false }, axisTick: { show: false }, axisLabel: { color: '#6b6259', fontSize: mobile ? 11.5 : 10 }, splitLine: { lineStyle: { color: '#eee6d8' } } },
      series: [{
        name: 'K线', type: 'candlestick', data: ohlc,
        itemStyle: { color: '#d70015', color0: '#1a7f37', borderColor: '#d70015', borderColor0: '#1a7f37' },
        markLine: { silent: true, symbol: 'none', label: { show: false }, data: lines },
        markPoint: { data: marks },
      }],
    }
  }, [chartData, result, mobile])

  if (loading) return <div className="panel-content"><div className="empty-hint">正在识别K线形态与关键价位...</div></div>
  if (error || !result) return <div className="panel-content"><div className="empty-hint">{error || 'K线数据不足，暂时无法识别形态'}</div></div>

  const signalName = { up: '偏多观察', down: '偏空观察', neutral: '中性观察' }
  return (
    <div className="panel-content">
      <div className="control-row">
        <span className="ifind-title">形态与关键位 · {data.name}</span>
        <span className={'data-src-badge ' + (String(data.source || '').includes('同花顺') ? 'ths' : '')}>{data.source || '数据源'}</span>
        <span className="snapshot">截至 {data.dates[data.dates.length - 1]}</span>
      </div>

      <div className="pattern-summary">
        <div className="pattern-metric"><span>当前价格</span><b>{f(result.price)}</b><small>{result.trend}</small></div>
        <div className="pattern-metric"><span>最近支撑</span><b className="down">{f(result.support)}</b><small>{result.support ? `距现价 ${(result.support / result.price * 100 - 100).toFixed(2)}%` : '下方暂无有效波段低点'}</small></div>
        <div className="pattern-metric"><span>最近压力</span><b className="up">{f(result.resistance)}</b><small>{result.resistance ? `距现价 +${(result.resistance / result.price * 100 - 100).toFixed(2)}%` : '上方暂无有效波段高点'}</small></div>
        <div className="pattern-metric"><span>20日区间位置</span><b>{result.position.toFixed(0)}%</b><small>{f(result.low20)} – {f(result.high20)}</small></div>
      </div>

      <div className="pattern-layout">
        <div className="pattern-chart-box">
          <div className="pattern-legend">
            <span className="pat-leg-title">近{mobile ? 40 : 90}日K线</span>
            {result.support && <span><i className="pat-sup"></i>支撑 <b>{f(result.support)}</b></span>}
            {result.resistance && <span><i className="pat-res"></i>压力 <b>{f(result.resistance)}</b></span>}
            <span><i className="pat-mark">1</i>形态编号</span>
          </div>
          <div className="pattern-chart"><ReactECharts option={option} style={{ height: '100%', width: '100%' }} notMerge={true} /></div>
        </div>
        <div className="pattern-side">
          <div className="pattern-side-title">动能背离检测</div>
          <div className={'pattern-divergence ' + result.divergence.signal}>
            <b>{result.divergence.name}</b><p>{result.divergence.text}</p>
          </div>
          <div className="pattern-side-title">关键位怎么理解？</div>
          <p className="pattern-help"><strong>支撑位</strong>是历史波段低点或区间低点密集区，跌近时观察承接，不代表一定止跌。</p>
          <p className="pattern-help"><strong>压力位</strong>是历史波段高点或区间高点密集区，涨近时观察抛压，突破需价格和量能确认。</p>
        </div>
      </div>

      <div className="pattern-section-title">近期形态与突破信号 <span>最近12个交易日 · 最多展示6项</span></div>
      {result.events.length ? <div className="pattern-events">{result.events.map((e, i) => (
        <div className="pattern-event" key={`${e.i}-${e.name}-${i}`}>
          <div className="pattern-event-head">{i < 3 && <span className="pattern-num">{i + 1}</span>}<b>{e.name}</b><span className={e.signal}>{signalName[e.signal]}</span></div>
          <div className="pattern-event-date">{e.date}</div><p>{e.text}</p>
        </div>
      ))}</div> : <div className="pattern-empty">近期未识别到经典K线组合、明显缺口或20日区间突破，可继续观察后续确认。</div>}
      <div className="foot-note">K线图聚焦近期走势，形态编号对应下方事件列表。关键位结合最近波段高低点与20日区间；背离比较最近两个有效波段的价格与 MACD DIF。形态识别是概率工具，不是目标价预测或单独买卖依据，请结合趋势、量能和基本面判断。</div>
    </div>
  )
}
