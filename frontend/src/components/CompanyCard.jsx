import React, { useEffect, useState } from 'react'
import { api } from '../api'

const color = v => v == null ? '' : (v >= 0 ? 'up' : 'down')
const fmt = v => v == null ? '—' : (v >= 0 ? '+' : '') + Number(v).toFixed(2) + '%'
const num = (v, d = 2) => (v == null || isNaN(v)) ? '—' : Number(v).toFixed(d)

function Sparkline({ dates, closes }) {
  if (!closes || closes.length < 2) return null
  const w = 260, h = 56, pad = 3
  const min = Math.min(...closes), max = Math.max(...closes)
  const span = max - min || 1
  const pts = closes.map((c, i) => {
    const x = pad + (i / (closes.length - 1)) * (w - pad * 2)
    const y = h - pad - ((c - min) / span) * (h - pad * 2)
    return `${x.toFixed(1)},${y.toFixed(1)}`
  }).join(' ')
  const rising = closes[closes.length - 1] >= closes[0]
  return (
    <svg className="spark" viewBox={`0 0 ${w} ${h}`} preserveAspectRatio="none">
      <polyline fill="none" stroke={rising ? 'var(--up)' : 'var(--down)'} strokeWidth="1.6" points={pts} />
    </svg>
  )
}

export default function CompanyCard({ symbol, name }) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [tab, setTab] = useState('tech')

  useEffect(() => {
    if (!symbol) return
    setLoading(true)
    api.stockCard(symbol).then(setData).catch(() => setData(null)).finally(() => setLoading(false))
  }, [symbol])

  if (loading) return <div className="cc-card"><div className="attr-loading">加载技术面/基本面/消息面…</div></div>
  if (!data) return null

  const t = data.tech || {}
  const res = t.resonance || {}
  const vp = t.volume_price || {}
  const st = vp.strategy || {}
  const f = data.fundamental || {}
  const interp = f.interpretation || {}
  const n = data.news || {}

  return (
    <div className="cc-card">
      <div className="cc-head">
        <span className="cc-title">📊 公司三合一：技术面 · 基本面 · 消息面</span>
        <div className="cc-tabs">
          <button className={tab === 'tech' ? 'on' : ''} onClick={() => setTab('tech')}>技术面</button>
          <button className={tab === 'fund' ? 'on' : ''} onClick={() => setTab('fund')}>基本面</button>
          <button className={tab === 'news' ? 'on' : ''} onClick={() => setTab('news')}>
            消息面{n.stat ? `（利好${n.stat.bull}/利空${n.stat.bear}）` : ''}
          </button>
        </div>
      </div>

      {tab === 'tech' && (
        t.ok ? (
          <div className="cc-tech">
            <div className="cct-top">
              <div className="cct-quote">
                <span className="cct-price">{num(t.price)}</span>
                <span className={'cct-change ' + color(t.change_1d)}>{fmt(t.change_1d)}</span>
                <span className="cct-date">{t.last_date}</span>
              </div>
              <div className="cct-kv">
                <span>换手率 <b>{t.turnover != null ? num(t.turnover) + '%' : '—'}</b></span>
                <span>量比 <b>{num(t.volume_ratio)}</b></span>
              </div>
              <Sparkline dates={t.sparkline?.dates} closes={t.sparkline?.closes} />
            </div>

            <div className="cct-res">
              <div className="cct-score">
                <span className="cs-num">{res.score}</span>
                <span className={'cs-stance ' + (res.score >= 40 ? 'up' : res.score <= -40 ? 'down' : '')}>{res.stance}</span>
                <span className="cs-sub">{res.conclusion} · 偏多 {res.bull_count} / 偏空 {res.bear_count} / 共 {res.total_dims} 维</span>
              </div>
              <div className="cct-dims">
                {(res.details || []).map((d, i) => (
                  <div key={i} className={'cct-dim ' + (d.score > 0 ? 'up' : d.score < 0 ? 'down' : '')}>
                    <div className="cd-head"><b>{d.dim}</b><span>{d.signal}</span></div>
                    <div className="cd-text">{d.text}</div>
                    <div className="cd-why"><i>原因</i>{d.why}</div>
                    <div className="cd-meaning"><i>含义</i>{d.meaning}</div>
                  </div>
                ))}
              </div>
            </div>

            {st.shape && (
              <div className="cct-vp">
                <div className="cv-head">
                  <span className="cv-shape">{st.shape}</span>
                  <span className="cv-meta">{st.trend} · 处于近60日区间 {st.position_pct}% 位置</span>
                </div>
                <div className="cv-causes">
                  {(st.causes || []).map((c, i) => (
                    <div key={i} className="cv-cause"><b>{c.title}</b>{c.text}</div>
                  ))}
                </div>
                {st.advice && (
                  <div className={'cv-advice ' + (st.advice.tone || '')}>
                    <span className="cva-action">{st.advice.action}</span>
                    <span className="cva-pos">建议仓位 {st.advice.position_size}</span>
                    <span className="cva-item">买点：{st.advice.entry}</span>
                    <span className="cva-item">止损：{st.advice.stop_loss}</span>
                    <span className="cva-item">止盈：{st.advice.take_profit}</span>
                  </div>
                )}
                <div className="cv-risk">{vp.tip}</div>
              </div>
            )}
          </div>
        ) : <div className="attr-loading">{t.reason || '技术面数据不可用'}</div>
      )}

      {tab === 'fund' && (
        <div className="cc-fund">
          <div className="ccf-val">
            {[['PE(TTM)', f.valuation?.pe_ttm], ['PB', f.valuation?.pb],
              ['PS(TTM)', f.valuation?.ps_ttm], ['PCF(TTM)', f.valuation?.pcf_ttm]].map(([k, v]) => (
              <div key={k} className="ccf-v"><span className="k">{k}</span><span className="v">{num(v)}</span></div>
            ))}
          </div>
          <div className="ccf-overall">{interp.overall}</div>
          <div className="ccf-cards">
            {(interp.cards || []).map(c => (
              <div key={c.key} className="ccf-card">
                <div className="cfc-top">
                  <span className="cfc-label">{c.label}</span>
                  <span className="cfc-value">{c.value}</span>
                  {c.yoy != null && (
                    <span className={'cfc-yoy ' + color(c.yoy)}>{c.yoy >= 0 ? '+' : ''}{num(c.yoy, 1)}%</span>
                  )}
                  {c.delta_pp != null && (
                    <span className={'cfc-yoy ' + color(c.delta_pp)}>{c.delta_pp >= 0 ? '+' : ''}{num(c.delta_pp, 1)}pp</span>
                  )}
                </div>
                {c.status && <div className="cfc-status"><span className={'cfc-badge ' + (c.tone || 'neutral')}>{c.status}</span></div>}
                <div className="cfc-text">{c.meaning || c.text}</div>
                {c.desc && <div className="cfc-desc">指标含义：{c.desc}</div>}
              </div>
            ))}
          </div>

          {(interp.valuation_cards || []).length > 0 && <>
            <div className="ccf-subhead">估值解读 <small>绝对值区间判断，需结合行业与成长性</small></div>
            <div className="ccf-cards">
              {(interp.valuation_cards || []).map(c => (
                <div key={c.key} className="ccf-card">
                  <div className="cfc-top">
                    <span className="cfc-label">{c.label}</span>
                    <span className="cfc-value">{num(c.value)}</span>
                    {c.status && <span className={'cfc-badge ' + (c.tone || 'neutral')}>{c.status}</span>}
                  </div>
                  <div className="cfc-text">{c.meaning}</div>
                  <div className="cfc-desc">指标含义：{c.desc}</div>
                </div>
              ))}
            </div>
          </>}

          {(f.groups || []).length > 0 && <>
            <div className="ccf-subhead">五类财务指标 <small>报告期 {f.report || '最新'} · 同花顺官方</small></div>
            <div className="ccf-groups">
              {f.groups.map((g, i) => (
                <div key={i} className="ccf-group">
                  <div className="cfc-g-title">{g.ability_name}</div>
                  {(g.indicators || []).map((it, j) => (
                    <div key={j} className="ccf-g-item">
                      <div className="cfc-g-row"><span>{it.label}</span><b>{it.value == null ? '—' : num(it.value, 2)}</b></div>
                      {it.meaning && <div className="cfc-g-meaning"><span className={'cfc-badge ' + (it.tone || 'neutral')}>{it.status}</span>{it.meaning}</div>}
                      {it.desc && <div className="cfc-g-desc">{it.desc}</div>}
                    </div>
                  ))}
                </div>
              ))}
            </div>
          </>}

          <div className="ccf-note">数据来源：同花顺估值快照 + 三大财务报表（{f.period === 'annual' ? '年报' : '季报'}口径）与五类财务指标。指标解读为规则化判断，仅作研究参考，不构成投资建议。</div>
        </div>
      )}

      {tab === 'news' && (
        <div className="cc-news">
          <div className="ccn-mood">
            <span className="ccn-mood-label">消息面情绪</span>
            <span className="ccn-mood-val">{n.mood}</span>
            <span className="ccn-stat bull">利好 {n.stat?.bull ?? 0}</span>
            <span className="ccn-stat bear">利空 {n.stat?.bear ?? 0}</span>
            <span className="ccn-stat neutral">中性 {n.stat?.neutral ?? 0}</span>
          </div>
          <div className="ccn-list">
            {(n.items || []).map(it => (
              <div key={it.seq || it.title} className={'ccn-item ' + it.direction}>
                <div className="ccni-head">
                  <span className={'ccni-badge ' + it.direction}>{it.label}</span>
                  <span className="ccni-cat">{it.category}</span>
                  <span className="ccni-strength">影响{it.strength === 'high' ? '高' : it.strength === 'mid' ? '中' : '低'}</span>
                  <span className="ccni-date">{String(it.date || '').slice(0, 10)}</span>
                </div>
                <div className="ccni-title">
                  {it.title}
                  {it.url && <a className="ccni-link" href={it.url} target="_blank" rel="noreferrer">↗</a>}
                </div>
                <div className="ccni-interp">{it.interpretation}</div>
              </div>
            ))}
            {(n.items || []).length === 0 && <div className="attr-loading">暂无公告数据</div>}
          </div>
          <div className="ccf-note">利好/利空为规则化研判（公告标题关键词 + 公告类型编码），存在多解，具体以公告原文为准。</div>
        </div>
      )}
    </div>
  )
}
