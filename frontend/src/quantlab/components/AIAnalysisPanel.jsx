import React, { useEffect, useState } from 'react'
import { api } from '../api'

export default function AIAnalysisPanel({ symbol, onOverlay }) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    setLoading(true)
    api.getAI(symbol).then(d => { setData(d); setLoading(false) }).catch(() => setLoading(false))
  }, [symbol])

  if (loading || !data) return <div className="panel-content"><div className="empty-hint">AI 研判加载中...</div></div>

  const s = data.structure, ind = data.indicators, sug = data.suggestion
  const trendColor = s.trend === '偏多' ? 'up' : 'down'

  return (
    <div className="panel-content">
      <div className="control-row">
        <span className="ifind-title">✦ AI 结构化研判 · {data.name}</span>
        <span className="api-badge">GET /api/ai-analysis/{symbol} ✓</span>
        <button className="btn-outline" onClick={() => onOverlay(data.price_levels)}>在K线标注价位</button>
      </div>
      <div className="ai-grid">
        <div className="ai-card">
          <h4>市场结构研判</h4>
          <p>近 120 日结构显示当前处于<strong style={{color: trendColor === 'up' ? '#d70015' : '#1a7f37'}}>{s.trend}</strong>格局,威科夫结构为「{s.wyckoff}」,需关注关键价位突破有效性。</p>
          <div className="kv"><span>阻力 <b className="up">{s.resistance}</b></span><span>支撑 <b className="down">{s.support}</b></span><span>现价 <b>{s.current}</b></span></div>
        </div>
        <div className="ai-card">
          <h4>技术指标共振</h4>
          <p>RSI(14) = <strong>{ind.rsi}</strong>(<span style={{color:'#c25e00'}}>{ind.rsi_signal}</span>);MA20 趋势{ind.trend};综合信号强度 <strong style={{color:'#0071e3'}}>中等</strong>。</p>
          <div className="chip-row"><span className="chip">RSI {ind.rsi}</span><span className="chip">MA20 {ind.ma20}</span><span className="chip">趋势 {ind.trend}</span></div>
        </div>
        <div className="ai-card">
          <h4>关键价位地图</h4>
          <p>成交密集区与控制价(POC)已标注。上方 {s.resistance} 为近期筹码峰,突破需放量;下方 {s.support} 为强支撑,跌破则结构转弱。</p>
          <div className="chip-row"><span className="chip">POC {s.poc}</span><span className="chip">价值区 {s.support}~{s.resistance}</span><span className="chip">波动率 {s.volatility_pct}%</span></div>
        </div>
        <div className="ai-card">
          <h4>策略建议</h4>
          <p>当前波动环境建议采用<strong style={{color:'#94661b'}}>{sug.strategy}</strong>策略。仓位控制在 {sug.position_cap} 以内,等待方向确认后加仓。</p>
          <div className="chip-row"><span className="chip">仓位 ≤{sug.position_cap}</span><span className="chip">策略 {sug.strategy}</span><span className="chip">风险 {sug.risk}</span></div>
        </div>
      </div>
      <div className="foot-note">AI 研判由服务端规则引擎生成(GET /api/ai-analysis),基于价格结构与技术指标计算,仅供参考,不构成投资建议。</div>
    </div>
  )
}
