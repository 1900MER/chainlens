import React, { useState } from 'react'
import ReactECharts from 'echarts-for-react'
import { api } from '../api'

export default function BacktestPanel({ symbol, onToast }) {
  const [strategy, setStrategy] = useState('ma')
  const [shortN, setShortN] = useState(5)
  const [longN, setLongN] = useState(20)
  const [result, setResult] = useState(null)
  const [loading, setLoading] = useState(false)
  const [tab, setTab] = useState('curve')

  const run = async () => {
    setLoading(true)
    try {
      const data = await api.runBacktest({ symbol, strategy, short: shortN, long: longN })
      setResult(data)
      onToast('回测完成')
    } catch (e) {
      onToast('回测失败: ' + e.message)
    } finally {
      setLoading(false)
    }
  }

  const m = result?.metrics
  const color = v => v >= 0 ? 'up' : 'down'

  const equityOption = result ? {
    backgroundColor: 'transparent', animation: false,
    grid: { left: 54, right: 14, top: 30, bottom: 24 },
    legend: { data: ['策略', '买入持有'], top: 2, right: 8, textStyle: { color: '#8a8178', fontSize: 10 } },
    xAxis: { type: 'category', data: result.dates, axisLabel: { color: '#8a8178', fontSize: 9 }, axisLine: { lineStyle: { color: '#d6ccba' } } },
    yAxis: { position: 'right', axisLabel: { color: '#8a8178', fontSize: 9, formatter: v => (v / 10000).toFixed(0) + '万' }, splitLine: { lineStyle: { color: '#f3eee4' } } },
    tooltip: { trigger: 'axis', backgroundColor: '#f3eee4', borderColor: '#d6ccba', textStyle: { color: '#241f1a', fontSize: 10 } },
    series: [
      { name: '策略', type: 'line', data: result.equity, symbol: 'none', lineStyle: { color: '#94661b', width: 2 }, areaStyle: { color: 'rgba(148,102,27,.10)' } },
      { name: '买入持有', type: 'line', data: result.baseline, symbol: 'none', lineStyle: { color: '#8a8178', width: 1, type: 'dashed' } }
    ]
  } : {}

  const ddOption = result ? {
    backgroundColor: 'transparent', animation: false,
    grid: { left: 54, right: 14, top: 30, bottom: 24 },
    xAxis: { type: 'category', data: result.dates, axisLabel: { color: '#8a8178', fontSize: 9 }, axisLine: { lineStyle: { color: '#d6ccba' } } },
    yAxis: { position: 'right', axisLabel: { color: '#8a8178', fontSize: 9, formatter: v => v + '%' }, splitLine: { lineStyle: { color: '#f3eee4' } } },
    tooltip: { trigger: 'axis', backgroundColor: '#f3eee4', borderColor: '#d6ccba', textStyle: { color: '#241f1a', fontSize: 10 } },
    series: [{ type: 'line', data: result.drawdown, symbol: 'none', lineStyle: { color: '#d70015', width: 1 }, areaStyle: { color: 'rgba(215,0,21,.15)' } }]
  } : {}

  return (
    <div className="panel-content">
      <div className="control-row">
        <select value={strategy} onChange={e => setStrategy(e.target.value)} className="sel">
          <option value="ma">双均线 MA 交叉</option>
          <option value="boll">布林带均值回归</option>
          <option value="rsi">RSI 超买超卖</option>
        </select>
        <label className="param">短周期<input value={shortN} onChange={e => setShortN(+e.target.value || 5)} /></label>
        <label className="param">长周期<input value={longN} onChange={e => setLongN(+e.target.value || 20)} /></label>
        <button className="btn-primary" onClick={run} disabled={loading}>{loading ? '回测中...' : '▶ 运行回测'}</button>
        {result && <span className="api-badge">POST /api/backtest ✓</span>}
      </div>

      {m && (
        <>
          <div className="metric-grid">
            <div className="metric"><div className="k">总收益率</div><div className={'v ' + color(m.total_return)}>{m.total_return >= 0 ? '+' : ''}{m.total_return}%</div></div>
            <div className="metric"><div className="k">年化收益</div><div className={'v ' + color(m.annual_return)}>{m.annual_return >= 0 ? '+' : ''}{m.annual_return}%</div></div>
            <div className="metric"><div className="k">最大回撤</div><div className="v down">{m.max_drawdown}%</div></div>
            <div className="metric"><div className="k">夏普比率</div><div className="v">{m.sharpe}</div></div>
            <div className="metric"><div className="k">胜率</div><div className="v">{m.win_rate}%</div></div>
            <div className="metric"><div className="k">交易次数</div><div className="v">{m.trade_count}</div></div>
          </div>
          <div className="sub-tabs">
            <button className={tab === 'curve' ? 'active' : ''} onClick={() => setTab('curve')}>资金曲线 / 回撤</button>
            <button className={tab === 'trades' ? 'active' : ''} onClick={() => setTab('trades')}>逐笔交易 ({result.trades.length})</button>
          </div>
          {tab === 'curve' ? (
            <div className="dual-chart">
              <div className="mini-chart"><ReactECharts option={equityOption} style={{ height: '100%' }} notMerge /></div>
              <div className="mini-chart"><ReactECharts option={ddOption} style={{ height: '100%' }} notMerge /></div>
            </div>
          ) : (
            <table className="data-table">
              <thead><tr><th>日期</th><th>方向</th><th>价格</th><th>数量</th><th>盈亏</th><th>收益率</th></tr></thead>
              <tbody>{result.trades.slice().reverse().map((t, i) => (
                <tr key={i}>
                  <td>{t.date}</td>
                  <td><span className={'badge ' + (t.side === '买入' ? 'b' : 's')}>{t.side}</span></td>
                  <td>{t.price}</td><td>{t.qty || '-'}</td>
                  <td className={t.side === '买入' ? '' : color(t.pnl)}>{t.side === '买入' ? '-' : (t.pnl >= 0 ? '+' : '') + t.pnl}</td>
                  <td className={t.side === '买入' ? '' : color(t.ret)}>{t.side === '买入' ? '-' : (t.ret >= 0 ? '+' : '') + t.ret + '%'}</td>
                </tr>
              ))}</tbody>
            </table>
          )}
        </>
      )}
      {!m && <div className="empty-hint">点击「运行回测」查看策略表现 · 数据来自后端 POST /api/backtest</div>}
    </div>
  )
}
