import React, { useEffect, useState } from 'react'
import { api } from '../api'

const color = v => v == null ? '' : (v >= 0 ? 'up' : 'down')
const fmt = v => v == null ? '—' : (v >= 0 ? '+' : '') + Number(v).toFixed(2) + '%'

const TYPES = [['concept', '概念'], ['industry', '行业'], ['region', '地域']]
const WINDOWS = [['1d', '今日'], ['5d', '5日累计'], ['10d', '10日累计'], ['15d', '15日累计'], ['30d', '30日累计'], ['60d', '60日累计']]
const TITLES = {
  '1d': '🔥 今日板块涨跌榜', '5d': '📈 板块5日累计榜(1周)', '10d': '📈 板块10日累计榜(2周)',
  '15d': '📈 板块15日累计榜(3周)', '30d': '📈 板块30日累计榜', '60d': '📈 板块60日累计榜',
}

export default function RankingPanel({ onPickBoard }) {
  const [btype, setBtype] = useState('concept')
  const [window, setWindow] = useState('1d')
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let alive = true
    setLoading(true)
    api.ranking(btype, 15, window).then(d => { if (alive) setData(d) }).catch(() => { if (alive) setData(null) }).finally(() => { if (alive) setLoading(false) })
    return () => { alive = false }
  }, [btype, window])

  const valOf = b => window === '1d' ? b.change : b['ret_' + window]
  const winLabel = WINDOWS.find(w => w[0] === window)?.[1] || '今日'

  return (
    <div className="rank-card">
      <div className="rank-head">
        <span className="rank-title">{TITLES[window]}</span>
        <div className="rank-tabs rank-win-tabs">
          {WINDOWS.map(([k, label]) => (
            <button key={k} className={window === k ? 'on' : ''} onClick={() => setWindow(k)}>{label}</button>
          ))}
        </div>
        <div className="rank-tabs">
          {TYPES.map(([k, label]) => (
            <button key={k} className={btype === k ? 'on' : ''} onClick={() => setBtype(k)}>{label}</button>
          ))}
        </div>
        {data && <span className="rank-stat">{data.total} 个板块 · {winLabel}涨 {data.up} / 跌 {data.down}</span>}
      </div>
      {loading && <div className="attr-loading">{window === '1d' ? '加载榜单…' : '正在计算全板块区间累计涨跌幅（首次约 15–30 秒，之后缓存加速）…'}</div>}
      {!loading && data && (
        <div className="rank-cols">
          <div className="rank-col">
            <div className="rc-title up">{winLabel}领涨方向</div>
            {data.top.map((b, i) => (
              <div key={b.code} className="rc-row" onClick={() => onPickBoard && onPickBoard(b.code, b.name)}>
                <span className="rc-idx">{i + 1}</span>
                <span className="rc-name">{b.name}</span>
                <span className={'rc-change ' + color(valOf(b))}>{fmt(valOf(b))}</span>
                <span className="rc-turn">{window === '1d' ? (b.turnover ? (b.turnover / 1e8).toFixed(0) + '亿' : '') : (b.change != null ? `今日 ${fmt(b.change)}` : '')}</span>
              </div>
            ))}
          </div>
          <div className="rank-col">
            <div className="rc-title down">{winLabel}领跌方向</div>
            {data.bottom.map((b, i) => (
              <div key={b.code} className="rc-row" onClick={() => onPickBoard && onPickBoard(b.code, b.name)}>
                <span className="rc-idx">{i + 1}</span>
                <span className="rc-name">{b.name}</span>
                <span className={'rc-change ' + color(valOf(b))}>{fmt(valOf(b))}</span>
                <span className="rc-turn">{window === '1d' ? (b.turnover ? (b.turnover / 1e8).toFixed(0) + '亿' : '') : (b.change != null ? `今日 ${fmt(b.change)}` : '')}</span>
              </div>
            ))}
          </div>
        </div>
      )}
      <div className="rank-note">窗口口径：今日 = 当日涨跌幅；5/10/15/30/60日 = 板块指数近 5/10/15/30/60 个交易日累计涨跌幅（5日=1周，含当前交易日）。切到区间窗口时右侧小字显示今日涨跌作对照，点击板块进入成分股横截面。</div>
    </div>
  )
}
