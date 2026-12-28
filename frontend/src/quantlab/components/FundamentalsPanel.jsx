import React, { useEffect, useState } from 'react'
import { api } from '../api'

const color = v => v == null ? '' : (v >= 0 ? 'up' : 'down')
const num = (v, d = 2) => (v === null || v === undefined || v === '' || isNaN(v)) ? '—' : Number(v).toFixed(d)
const yoyText = v => (v === null || v === undefined || isNaN(v)) ? '—' : (v >= 0 ? '+' : '') + Number(v).toFixed(1) + '%'

export default function FundamentalsPanel({ symbol, onToast }) {
  const [fund, setFund] = useState(null)
  const [period, setPeriod] = useState('annual')
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    setLoading(true); setFund(null)
    api.fundamentalsFull(symbol, period)
      .then(f => setFund(f))
      .catch(e => onToast?.('基本面加载失败: ' + e.message))
      .finally(() => setLoading(false))
  }, [symbol, period])

  if (loading) return <div className="panel-content"><div className="empty-hint">正在加载 {symbol} 的基本面数据…</div></div>

  const q = fund?.quote || {}
  const interp = fund?.interpretation || {}

  return (
    <div className="panel-content fund-panel">
      <div className="control-row">
        <span className="ifind-title">✦ {fund?.name || symbol} · 基本面</span>
        <span className="api-badge">同花顺 Fuyao</span>
        {fund?.updated && <span className="snapshot">更新 {fund.updated}</span>}
      </div>

      {/* 估值 + 行情概览 */}
      <div className="fund-val-grid">
        <div className="fund-val"><div className="fv-k">最新价</div><div className={'fv-v ' + color(q.change)}>{num(q.price)}</div><div className={'fv-s ' + color(q.change)}>{yoyText(q.change)}</div></div>
        <div className="fund-val"><div className="fv-k">市盈率 TTM</div><div className="fv-v">{num(q.pe_ttm, 1)}</div><div className="fv-s">倍</div></div>
        <div className="fund-val"><div className="fv-k">市净率 PB</div><div className="fv-v">{num(q.pb, 2)}</div><div className="fv-s">倍</div></div>
        <div className="fund-val"><div className="fv-k">市销率 PS</div><div className="fv-v">{num(q.ps_ttm, 1)}</div><div className="fv-s">倍</div></div>
        <div className="fund-val"><div className="fv-k">市现率 PCF</div><div className="fv-v">{num(q.pcf_ttm, 1)}</div><div className="fv-s">倍</div></div>
      </div>

      {/* 财报解读 */}
      <div className="fund-sec-head">
        <span>财报数据解读</span>
        <div className="fund-period">
          <button className={period === 'annual' ? 'on' : ''} onClick={() => setPeriod('annual')}>年报</button>
          <button className={period === 'quarterly' ? 'on' : ''} onClick={() => setPeriod('quarterly')}>季报</button>
        </div>
      </div>
      {interp.overall && <div className="fund-overall">📊 {interp.overall} <span className="fund-periods">（基于近 {interp.periods} 期{period === 'annual' ? '年报' : '季报'}）</span></div>}
      <div className="fund-interp-grid">
        {(interp.cards || []).map(c => (
          <div className="fund-interp-card" key={c.key}>
            <div className="fic-top">
              <span className="fic-label">{c.label}</span>
              <span className="fic-value">{c.value}</span>
              {c.yoy != null && <span className={'fic-yoy ' + color(c.yoy)}>{yoyText(c.yoy)}</span>}
              {c.delta_pp != null && <span className={'fic-yoy ' + color(c.delta_pp)}>{(c.delta_pp >= 0 ? '+' : '') + num(c.delta_pp, 1)}pp</span>}
              {c.status && <span className={'fic-badge ' + (c.tone || 'neutral')}>{c.status}</span>}
            </div>
            <div className="fic-text">{c.meaning || c.text}</div>
            {c.desc && <div className="fic-desc">指标含义：{c.desc}</div>}
          </div>
        ))}
      </div>

      {/* 估值解读 */}
      {(interp.valuation_cards || []).length > 0 && (
        <>
          <div className="fund-sec-head"><span>估值解读</span><span className="fund-sub">绝对值区间判断，需结合行业与成长性</span></div>
          <div className="fund-interp-grid">
            {(interp.valuation_cards || []).map(c => (
              <div className="fund-interp-card" key={c.key}>
                <div className="fic-top">
                  <span className="fic-label">{c.label}</span>
                  <span className="fic-value">{num(c.value)}</span>
                  {c.status && <span className={'fic-badge ' + (c.tone || 'neutral')}>{c.status}</span>}
                </div>
                <div className="fic-text">{c.meaning}</div>
                {c.desc && <div className="fic-desc">指标含义：{c.desc}</div>}
              </div>
            ))}
          </div>
        </>
      )}

      {/* 五类财务指标 */}
      {(fund?.groups || []).length > 0 && (
        <>
          <div className="fund-sec-head"><span>五类财务指标</span><span className="fund-sub">报告期 {fund.report || '最新'} · 同花顺官方</span></div>
          <div className="fund-groups">
            {fund.groups.map((g, i) => (
              <div className="fund-group" key={i}>
                <div className="fg-title">{g.ability_name}</div>
                <div className="fg-items">
                  {(g.indicators || []).map((it, j) => (
                    <div className="fg-item" key={j}>
                      <div className="fg-row"><span>{it.label}</span><b>{it.value == null ? '—' : num(it.value, 2)}</b></div>
                      {it.meaning && <div className="fg-meaning"><span className={'fic-badge ' + (it.tone || 'neutral')}>{it.status}</span>{it.meaning}</div>}
                      {it.desc && <div className="fg-desc">{it.desc}</div>}
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </>
      )}

      {/* 分红送配 */}
      {(fund?.dividends || []).length > 0 && (
        <>
          <div className="fund-sec-head"><span>分红送配历史</span><span className="fund-sub">每股税前(元) · 送股比例</span></div>
          <div className="fund-div-list">
            {fund.dividends.slice(0, 8).map((d, i) => (
              <div className="fund-div" key={i}>
                <span className="fd-date">{d.ex_date || '—'}</span>
                <span className="fd-cash">现金分红 <b>{num(d.dividend, 3)}</b></span>
                <span className="fd-bonus">送股 <b>{d.bonus ? num(d.bonus, 1) : '—'}</b></span>
              </div>
            ))}
          </div>
        </>
      )}

      <div className="foot-note">数据源：同花顺官方 Fuyao（财报 / 估值 / 分红）。财务数据为最新报告期快照，仅作研究参考，不构成投资建议。</div>
    </div>
  )
}
