import React, { useEffect, useState } from 'react'
import { api } from '../api'

const SECTION_STYLE = {
  '趋势与动能': '#94661b', '量能与换手': '#0071e3', '筹码与主力': '#c25e00',
  '主力行为推断': '#8944ab', '风险提示': '#d70015', '基本面': '#1a7f37', '消息面': '#8944ab',
}

export default function AILivePanel({ symbol, onToast }) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(false)
  const [err, setErr] = useState('')

  useEffect(() => { load() }, [symbol])

  const load = () => {
    setLoading(true); setErr('')
    api.getAILive(symbol).then(d => { setData(d); setLoading(false) })
      .catch(e => { setErr(e.response?.data?.detail || e.message); setLoading(false) })
  }

  const copyBrief = async () => {
    if (!data?.brief) return
    try {
      await navigator.clipboard.writeText(data.brief)
      onToast?.('研判简报已复制，可直接粘贴到 WorkBuddy 让它深度解读')
    } catch {
      onToast?.('复制失败，请手动选择文本复制')
    }
  }

  if (loading || !data) return <div className="panel-content">
    <div className="empty-hint">{err ? '加载失败：' + err : '实时研判生成中...'}</div>
    {err && <button className="btn-outline" style={{ marginTop: 10 }} onClick={load}>重试</button>}
  </div>

  const stance = data.stance || '中性'
  const score = data.score || 0
  const stanceColor = stance.includes('多') ? 'var(--up)' : stance.includes('空') ? 'var(--down)' : 'var(--muted)'

  return (
    <div className="panel-content">
      <div className="control-row">
        <span className="ifind-title">✦ AI 解读 · 技术面 / 基本面 / 消息面 三面合一 · {data.name}</span>
        <span className="api-badge">GET /api/ai/live/{symbol} ✓</span>
        <span className="live-badge"><span className="live-dot"></span>实时</span>
        <button className="btn-outline" onClick={load}>↻ 刷新研判</button>
        <button className="btn-outline" onClick={copyBrief}>复制简报到 WorkBuddy</button>
      </div>

      <div className="ail-headline">
        <div className="ail-score">
          <div className="ail-score-num" style={{ color: stanceColor }}>{score > 0 ? '+' : ''}{score}</div>
          <div className="ail-score-label">综合评分</div>
        </div>
        <div className="ail-headline-text">
          <div className="ail-stance" style={{ color: stanceColor }}>{stance}</div>
          <p>{data.headline}</p>
        </div>
      </div>

      <div className="ail-sections">
        {(data.sections || []).map((sec, i) => {
          const accent = SECTION_STYLE[sec.title] || '#94661b'
          return (
            <div className="ail-sec" key={i} style={{ borderLeftColor: accent }}>
              <div className="ail-sec-title" style={{ color: accent }}>{sec.title}</div>
              {sec.phenomenon && <p className="ail-sec-p">{sec.phenomenon}</p>}
              {sec.why && <div className="ex-row"><span className="ex-tag why">原因</span><span className="ex-text">{sec.why}</span></div>}
              {sec.meaning && <div className="ex-row"><span className="ex-tag meaning">含义</span><span className="ex-text">{sec.meaning}</span></div>}
              {(sec.bullets || []).map((b, j) => <div className="ail-bullet" key={j}>• {b}</div>)}
            </div>
          )
        })}
      </div>

      <div className="ail-bridge">
        <div className="ail-bridge-txt">
          <b>想让真正的 AI 深度解读？</b>
          <span>点「复制简报到 WorkBuddy」，把这份实时数据粘贴给 WorkBuddy，即可获得基于同花顺实时数据的 AI 深度研判。</span>
        </div>
      </div>
      <div className="foot-note">内置实时引擎基于服务端规则生成，随行情刷新；数据为模型估算与公开行情，仅供参考，不构成投资建议。</div>
    </div>
  )
}
