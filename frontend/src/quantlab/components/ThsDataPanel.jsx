import React, { useEffect, useState } from 'react'
import { api } from '../api'

const money = v => {
  if (v === null || v === undefined) return '--'
  const n = Number(v)
  if (Math.abs(n) >= 1e8) return (n / 1e8).toFixed(2) + '亿'
  if (Math.abs(n) >= 1e4) return (n / 1e4).toFixed(1) + '万'
  return n.toFixed(0)
}
const pct = v => (v === null || v === undefined) ? '--' : (v >= 0 ? '+' : '') + Number(v).toFixed(2) + '%'

function SourceBar({ data, onConfig }) {
  if (!data) return null
  const real = data.source === 'real'
  return (
    <div className={'ths-source ' + (real ? 'real' : 'demo')}>
      <span className="ths-src-badge">{real ? '● 同花顺官方实时数据' : '○ 演示数据'}</span>
      <span className="ths-src-time">{data.updated}</span>
      {!real && <button className="ths-config-btn" onClick={onConfig}>配置 API Key 解锁实时数据 →</button>}
      {data.demo_notice && real === false && <span className="ths-src-note">{data.demo_notice}</span>}
    </div>
  )
}

export default function ThsDataPanel({ symbol, onConfigKey }) {
  const [tab, setTab] = useState('market')
  const [status, setStatus] = useState(null)
  const [market, setMarket] = useState(null)
  const [dragon, setDragon] = useState(null)
  const [boardType, setBoardType] = useState('all')
  const [hot, setHot] = useState(null)
  const [hotKind, setHotKind] = useState('hot')
  const [hotPeriod, setHotPeriod] = useState('day')
  const [anomaly, setAnomaly] = useState(null)
  const [news, setNews] = useState(null)
  const [loading, setLoading] = useState(false)
  const [err, setErr] = useState('')

  useEffect(() => { api.thsStatus().then(setStatus).catch(() => {}) }, [])

  const load = (t) => {
    setLoading(true); setErr('')
    const jobs = {
      market: () => api.thsMarket().then(setMarket),
      dragon: () => api.thsDragonTiger(boardType).then(setDragon),
      hot: () => api.thsHot(hotKind, hotPeriod).then(setHot),
      anomaly: () => api.thsAnomaly('').then(setAnomaly),
      news: () => api.thsNews(15).then(setNews),
    }
    Promise.resolve((jobs[t] || jobs.market)())
      .catch(e => setErr('加载失败: ' + (e.message || e)))
      .finally(() => setLoading(false))
  }

  useEffect(() => { load(tab) }, [tab, boardType, hotKind, hotPeriod])

  const curData = { market, dragon, hot, anomaly, news }[tab]

  return (
    <div className="panel-content ths-panel">
      <div className="control-row">
        <span className="ifind-title">同花顺官方数据 · 市场情绪与特色数据</span>
        <span className="api-badge">Fuyao Financial API</span>
        <button className="btn-primary" onClick={() => load(tab)} disabled={loading}>{loading ? '加载中...' : '↻ 刷新'}</button>
      </div>

      <div className="ths-tabs">
        {[['market', '涨跌停/天梯'], ['dragon', '龙虎榜'], ['hot', '热榜'], ['anomaly', '异动解读'], ['news', '资讯快讯']].map(([k, l]) => (
          <div key={k} className={'ths-tab ' + (tab === k ? 'on' : '')} onClick={() => setTab(k)}>{l}</div>
        ))}
      </div>

      {tab === 'market' && (
        <>
          <SourceBar data={market} onConfig={onConfigKey} />
          {market && (
            <div className="ths-market">
              <div className="ths-summary">
                <div className="ths-sum-card up"><div className="v">{market.limit_up_total ?? market.limit_up?.length ?? 0}</div><div className="k">涨停家数</div></div>
                <div className="ths-sum-card down"><div className="v">{market.limit_down?.length ?? 0}</div><div className="k">跌停家数</div></div>
                <div className="ths-sum-card warn"><div className="v">{market.limit_break?.length ?? 0}</div><div className="k">炸板家数</div></div>
                <div className="ths-sum-card"><div className="v">{market.ladder_window?.length ?? market.ladder?.length ?? 0}</div><div className="k">连板天梯(日)</div></div>
              </div>
              <div className="ths-two-col">
                <div className="ths-block">
                  <div className="ths-block-title">涨停梯队 <small>按连板数</small></div>
                  <table className="data-table compact">
                    <thead><tr><th>股票</th><th>连板</th><th>涨停时间</th><th>涨停原因</th></tr></thead>
                    <tbody>
                      {(market.limit_up || []).slice(0, 12).map((x, i) => (
                        <tr key={i}>
                          <td className="nm">{x.name}<span className="code-sm">{x.ticker}</span></td>
                          <td><span className={'board-tag ' + (x.continue_day_cnt >= 3 ? 'high' : '')}>{x.continue_day_text || (x.continue_day_cnt + '板')}</span></td>
                          <td>{x.limit_up_time || '--'}</td>
                          <td className="reason-cell">{x.limit_up_reason || '--'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <div className="ths-block">
                  <div className="ths-block-title">连板天梯 <small>近{market.ladder?.length || 0}日梯队分布</small></div>
                  <div className="ladder-grid">
                    {(market.ladder || []).slice(0, 8).map((row, i) => {
                      const boards = row.boards || {}
                      const top = boards.five_board?.length || boards.six_board?.length || boards.seven_over?.length
                        || boards.four_board?.length || 0
                      return (
                        <div className="ladder-row" key={i}>
                          <span className="ladder-date">{row.date?.slice(4) || ''}</span>
                          <span className={'ladder-heat ' + (top >= 3 ? 'hot' : top >= 1 ? 'warm' : '')}>{'█'.repeat(Math.min(top, 8)) || '·'}</span>
                          <span className="ladder-cnt">{top ? top + '板梯队' : '无高位'}</span>
                        </div>
                      )
                    })}
                  </div>
                </div>
              </div>
            </div>
          )}
        </>
      )}

      {tab === 'dragon' && (
        <>
          <SourceBar data={dragon} onConfig={onConfigKey} />
          <div className="ths-filter-row">
            {[['all', '全部榜单'], ['org', '机构榜'], ['hot_money', '游资榜']].map(([k, l]) => (
              <button key={k} className={'filter-btn ' + (boardType === k ? 'on' : '')} onClick={() => setBoardType(k)}>{l}</button>
            ))}
            <span className="ths-trade-date">{dragon?.trade_date ? '交易日 ' + dragon.trade_date : ''}</span>
          </div>
          {dragon && (
            <table className="data-table">
              <thead><tr><th>股票</th><th>涨跌幅</th><th>龙虎榜净买入</th><th>净占比</th><th>人气</th><th>上榜原因</th></tr></thead>
              <tbody>
                {(dragon.items || []).slice(0, 20).map((x, i) => (
                  <tr key={i}>
                    <td className="nm">{x.name}<span className="code-sm">{x.thscode}</span></td>
                    <td className={Number(x.change) >= 0 ? 'up' : 'down'}>{pct(Number(x.change) * 100)}</td>
                    <td className={Number(x.net_value) >= 0 ? 'up' : 'down'}>{money(x.net_value)}</td>
                    <td>{pct(Number(x.net_rate) * 100)}</td>
                    <td><span className="rank-badge">No.{x.hot_rank}</span></td>
                    <td className="reason-cell">{x.limit_reason || '--'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </>
      )}

      {tab === 'hot' && (
        <>
          <SourceBar data={hot} onConfig={onConfigKey} />
          <div className="ths-filter-row">
            {[['hot', '热股榜'], ['skyrocket', '飙升榜']].map(([k, l]) => (
              <button key={k} className={'filter-btn ' + (hotKind === k ? 'on' : '')} onClick={() => setHotKind(k)}>{l}</button>
            ))}
            <span style={{ width: 12 }} />
            {[['day', '日榜'], ['hour', '小时榜']].map(([k, l]) => (
              <button key={k} className={'filter-btn ' + (hotPeriod === k ? 'on' : '')} onClick={() => setHotPeriod(k)}>{l}</button>
            ))}
          </div>
          {hot && (
            <div className="hot-grid">
              {(hot.items || []).slice(0, 20).map((x, i) => (
                <div className="hot-card" key={i}>
                  <div className="hot-rank">#{x.rank}</div>
                  <div className="hot-name">{x.name}</div>
                  <div className="hot-code">{x.ticker}</div>
                  <div className={'hot-change ' + (Number(x.rank_change) > 0 ? 'up' : Number(x.rank_change) < 0 ? 'down' : '')}>
                    {x.rank_trend === 'up' ? '↑' : x.rank_trend === 'down' ? '↓' : '—'} {x.rank_change != null ? Math.abs(x.rank_change) : '--'}
                  </div>
                </div>
              ))}
            </div>
          )}
        </>
      )}

      {tab === 'anomaly' && (
        <>
          <SourceBar data={anomaly} onConfig={onConfigKey} />
          {anomaly && (
            <div className="anomaly-list">
              {(anomaly.items || []).slice(0, 15).map((x, i) => (
                <div className="anomaly-item" key={i}>
                  <div className="anomaly-head">
                    <b>{x.stock_name}</b>
                    <span className="anomaly-tag">{x.tag_name}</span>
                    <span className="code-sm">{x.thscode}</span>
                    <div className="anomaly-kw">{(x.keyword_list || []).map((k, j) => <span key={j} className="kw">{k}</span>)}</div>
                  </div>
                  <div className="anomaly-content">{x.analysis_content}</div>
                </div>
              ))}
            </div>
          )}
        </>
      )}

      {tab === 'news' && (
        <>
          <SourceBar data={news} onConfig={onConfigKey} />
          {news && (
            <div className="news-list">
              {(news.items || []).slice(0, 15).map((x, i) => (
                <div className="news-item" key={i}>
                  <div className="news-title">{x.title}</div>
                  <div className="news-summary">{x.summary}</div>
                  <div className="news-meta"><span className="src">{x.source}</span><span>{x.publish_time}</span></div>
                </div>
              ))}
            </div>
          )}
        </>
      )}

      {err && <div className="ths-error">{err}</div>}
      {status && !status.configured && (
        <div className="ths-cta">
          <div className="ths-cta-icon">🔑</div>
          <div className="ths-cta-text">
            <b>接入同花顺官方实时数据</b>
            <p>当前展示演示数据。配置你自己的 API Key 后，涨停池、龙虎榜、热榜、异动、估值将全部切换为实时官方数据。Key 仅在浏览器本地保存并直连同花顺服务器。</p>
          </div>
          <button className="ths-cta-btn" onClick={onConfigKey}>去配置</button>
        </div>
      )}
    </div>
  )
}
