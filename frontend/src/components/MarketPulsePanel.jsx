import React, { useEffect, useMemo, useState } from 'react'
import { api } from '../api'

const num = (v) => (v === null || v === undefined ? '—' : Number(v))

// 002428.SZ -> sz002428（与个股页 symbol 格式一致）
const keyOf = (thscode) => {
  if (!thscode) return ''
  const [n, s] = String(thscode).split('.')
  return s ? s.toLowerCase() + n : thscode
}
const fmtPct = (v) => (v === null || v === undefined || isNaN(Number(v))) ? '—' : (Number(v) >= 0 ? '+' : '') + Number(v).toFixed(2) + '%'
const fmtPrice = (v) => (v === null || v === undefined || isNaN(Number(v))) ? '—' : Number(v).toFixed(2)
const fmtMoney = (v) => {
  if (v === null || v === undefined || isNaN(Number(v))) return '—'
  const n = Number(v)
  if (Math.abs(n) >= 1e8) return (n / 1e8).toFixed(2) + '亿'
  if (Math.abs(n) >= 1e4) return (n / 1e4).toFixed(0) + '万'
  return String(n)
}
const fmtTurn = (v) => (v === null || v === undefined || isNaN(Number(v))) ? '—' : Number(v).toFixed(2) + '%'

const POOLS = [
  ['limit_up', '涨停', 'up'],
  ['limit_down', '跌停', 'down'],
  ['limit_break', '炸板', 'warn'],
]
const POOL_EMPTY = { limit_up: [], limit_down: [], limit_break: [] }

export default function MarketPulsePanel({ onPickStock }) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [err, setErr] = useState('')
  const [showAllAnomaly, setShowAllAnomaly] = useState(false)
  const [showAllFlash, setShowAllFlash] = useState(false)
  const [pool, setPool] = useState('limit_up')
  const [kw, setKw] = useState('')

  const load = () => {
    setLoading(true); setErr('')
    api.marketMood(20)
      .then(d => setData(d))
      .catch(e => setErr(e.response?.data?.detail || e.message))
      .finally(() => setLoading(false))
  }
  useEffect(() => { load() }, [])

  const pulse = data?.pulse || {}
  const leaders = data?.leaders || []
  const anomalies = data?.anomalies || []
  const flash = data?.flash || []
  const pools = data?.pools || POOL_EMPTY
  const shownAnomalies = showAllAnomaly ? anomalies : anomalies.slice(0, 6)
  const shownFlash = showAllFlash ? flash : flash.slice(0, 8)

  const poolCount = (k) => (pools[k] || []).length
  const curPool = pools[pool] || []
  const filtered = useMemo(() => {
    const q = kw.trim().toLowerCase()
    let arr = curPool
    if (q) {
      arr = arr.filter(x =>
        (x.name || '').toLowerCase().includes(q) ||
        (x.ticker || '').toLowerCase().includes(q) ||
        (x.reason || '').toLowerCase().includes(q) ||
        (x.continue_day_text || '').toLowerCase().includes(q))
    }
    if (pool === 'limit_up') {
      arr = [...arr].sort((a, b) => (b.continue_day_cnt || 0) - (a.continue_day_cnt || 0))
    }
    return arr
  }, [curPool, kw, pool])

  const pick = (x) => {
    if (!x || !onPickStock) return
    const code = x.thscode ? keyOf(x.thscode)
      : (x.ticker ? ((x.ticker.startsWith('6') ? 'sh' : (x.ticker.startsWith('8') || x.ticker.startsWith('4')) ? 'bj' : 'sz') + x.ticker) : '')
    code && onPickStock(code, x.name)
  }

  const gotoPool = (k) => { setPool(k); setKw('') }

  return (
    <div className="mp-card">
      <div className="mp-head">
        <span className="mp-title">⚡ 大盘温度 · 异动与快讯</span>
        <span className="mp-sub">今日涨跌停情绪 / 涨跌停·炸板全名单 / 个股为什么异动 / 市场刚发生了什么</span>
        <span className="mp-updated">{data?.updated || ''}</span>
        <button className="mp-refresh" onClick={load} disabled={loading}>{loading ? '加载中…' : '↻ 刷新'}</button>
      </div>

      {/* 情绪条：涨停 / 跌停 / 炸板 + 连板高标（三张卡可点击切到对应明细） */}
      {data?.pulse && (
        <div className="mp-pulse-row">
          <div className={'mp-pulse-card up' + (pool === 'limit_up' ? ' active' : '')} onClick={() => gotoPool('limit_up')} title="查看全部涨停股">
            <div className="mp-pulse-v">{num(pulse.limit_up)}</div>
            <div className="mp-pulse-k">涨停家数</div>
          </div>
          <div className={'mp-pulse-card down' + (pool === 'limit_down' ? ' active' : '')} onClick={() => gotoPool('limit_down')} title="查看全部跌停股">
            <div className="mp-pulse-v">{num(pulse.limit_down)}</div>
            <div className="mp-pulse-k">跌停家数</div>
          </div>
          <div className={'mp-pulse-card warn' + (pool === 'limit_break' ? ' active' : '')} onClick={() => gotoPool('limit_break')} title="查看全部炸板股">
            <div className="mp-pulse-v">{num(pulse.limit_break)}</div>
            <div className="mp-pulse-k">炸板家数</div>
          </div>
          <div className="mp-leaders">
            <span className="mp-leaders-label">连板高标</span>
            {leaders.length === 0 && <span className="mp-leaders-empty">暂无</span>}
            {leaders.map((l, i) => (
              <span
                key={i}
                className="mp-leader-chip"
                title={l.reason ? '涨停原因：' + l.reason : ''}
                onClick={() => pick(l)}
              >
                {l.name}
                <span className="mp-leader-boards">{l.continue_day_text || (l.continue_day_cnt ? l.continue_day_cnt + '板' : '')}</span>
              </span>
            ))}
          </div>
        </div>
      )}

      {err && !data && (
        <div className="mp-err">加载失败：{err} <button className="mp-refresh" onClick={load}>重试</button></div>
      )}

      {/* 涨跌停 / 炸板 全名单 */}
      {data && (
        <div className="mp-pool">
          <div className="mp-pool-head">
            <span className="mp-pool-title">📋 涨跌停 · 炸板全名单</span>
            <div className="mp-pool-tabs">
              {POOLS.map(([k, label, cls]) => (
                <button
                  key={k}
                  className={'mp-pool-tab ' + cls + (pool === k ? ' active' : '')}
                  onClick={() => gotoPool(k)}
                >
                  {label} <b>{poolCount(k)}</b>
                </button>
              ))}
            </div>
            <input
              className="mp-pool-search"
              placeholder="筛选名称 / 代码 / 原因"
              value={kw}
              onChange={e => setKw(e.target.value)}
            />
            <span className="mp-pool-count">
              {kw ? `匹配 ${filtered.length} / ${curPool.length}` : `共 ${curPool.length} 只`}
            </span>
          </div>

          <div className="mp-pool-scroll">
            {filtered.length === 0 ? (
              <div className="mp-empty">{curPool.length === 0 ? '暂无数据' : '无匹配结果'}</div>
            ) : (
              <table className="mp-pool-table">
                <thead>
                  <tr>
                    <th className="c-idx">#</th>
                    <th className="c-name">名称 / 代码</th>
                    <th className="c-num">涨跌幅</th>
                    <th className="c-num">现价</th>
                    {pool === 'limit_up' && <><th className="c-num">连板</th><th className="c-mid">首封</th><th className="c-num">封单额</th><th className="c-reason">涨停原因</th></>}
                    {pool === 'limit_down' && <th className="c-num">换手率</th>}
                    {pool === 'limit_break' && <><th className="c-num">开板次数</th><th className="c-num">换手率</th></>}
                  </tr>
                </thead>
                <tbody>
                  {filtered.map((x, i) => (
                    <tr key={(x.thscode || x.ticker || '') + i} className="mp-pool-row" onClick={() => pick(x)} title="点击查看个股页">
                      <td className="c-idx">{i + 1}</td>
                      <td className="c-name">
                        <span className="mp-pool-nm">{x.name || '—'}</span>
                        <span className="mp-pool-cd">{x.ticker || '—'}</span>
                      </td>
                      <td className={'c-num c-pct ' + (Number(x.pct) >= 0 ? 'up' : 'down')}>{fmtPct(x.pct)}</td>
                      <td className="c-num">{fmtPrice(x.last_price)}</td>
                      {pool === 'limit_up' && (
                        <>
                          <td className="c-num">
                            {(x.continue_day_cnt || 0) >= 2
                              ? <span className="mp-pool-board">{x.continue_day_cnt}连板</span>
                              : <span className="mp-pool-dim">{x.continue_day_text || '首板'}</span>}
                          </td>
                          <td className="c-mid">{x.limit_up_time || '—'}</td>
                          <td className="c-num">{fmtMoney(x.seal_money)}</td>
                          <td className="c-reason" title={x.reason}>{x.reason || '—'}</td>
                        </>
                      )}
                      {pool === 'limit_down' && <td className="c-num">{fmtTurn(x.turnover)}</td>}
                      {pool === 'limit_break' && (
                        <>
                          <td className="c-num">{x.open_times != null ? x.open_times + ' 次' : '—'}</td>
                          <td className="c-num">{fmtTurn(x.turnover)}</td>
                        </>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </div>
      )}

      {data && (
        <div className="mp-cols">
          {/* 左：异动解读 */}
          <div className="mp-col">
            <div className="mp-col-head">
              <span className="mp-col-title">📌 异动解读</span>
              <span className="mp-col-count">{anomalies.length} 条</span>
            </div>
            <div className="mp-anomaly-list">
              {anomalies.length === 0 && <div className="mp-empty">暂无当日异动</div>}
              {shownAnomalies.map((a, i) => (
                <div className="mp-anomaly" key={i}>
                  <div className="mp-anomaly-head">
                    <span className="mp-tag">{a.tag_name || '异动'}</span>
                    <b
                      className="mp-anomaly-name"
                      onClick={() => onPickStock && onPickStock(keyOf(a.thscode), a.stock_name)}
                      title="点击查看该股个股页"
                    >{a.stock_name}</b>
                    <span className="mp-anomaly-code">{a.ticker}</span>
                    {(a.keyword_list || []).slice(0, 3).map((k, j) => (
                      <span className="mp-kw" key={j}>{k}</span>
                    ))}
                  </div>
                  <div className="mp-anomaly-text">{a.analysis_content || '—'}</div>
                </div>
              ))}
              {anomalies.length > 6 && (
                <button className="mp-more" onClick={() => setShowAllAnomaly(v => !v)}>
                  {showAllAnomaly ? '收起' : `展开全部 ${anomalies.length} 条`}
                </button>
              )}
            </div>
          </div>

          {/* 右：资讯快讯 */}
          <div className="mp-col">
            <div className="mp-col-head">
              <span className="mp-col-title">📰 资讯快讯</span>
              <span className="mp-col-count">{flash.length} 条</span>
            </div>
            <div className="mp-flash-list">
              {flash.length === 0 && <div className="mp-empty">暂无快讯</div>}
              {shownFlash.map((f, i) => (
                <div className="mp-flash" key={i}>
                  <span className="mp-flash-time">{f.publish_time || '—'}</span>
                  <div className="mp-flash-body">
                    <div className="mp-flash-title">{f.title}</div>
                    {f.source && <span className="mp-flash-src">{f.source}</span>}
                  </div>
                </div>
              ))}
              {flash.length > 8 && (
                <button className="mp-more" onClick={() => setShowAllFlash(v => !v)}>
                  {showAllFlash ? '收起' : `展开全部 ${flash.length} 条`}
                </button>
              )}
            </div>
          </div>
        </div>
      )}

      <div className="mp-foot">
        数据源：同花顺 Fuyao（涨停池 / 跌停池 / 炸板池 / 异动分析 / 7×24 快讯）。涨跌停与炸板为全量名单，异动解读与快讯为官方原文摘要，仅作研究参考，不构成投资建议。
      </div>
    </div>
  )
}
