import React, { useEffect, useMemo, useState } from 'react'
import { api } from '../api'

const fmt = v => v == null ? '—' : (v >= 0 ? '+' : '') + Number(v).toFixed(2) + '%'
const cls = v => v == null ? '' : (v >= 0 ? 'up' : 'down')

const TABS = [['', '全部'], ['concept', '概念'], ['industry', '行业'], ['region', '地域']]
const WINDOWS = [['1d', '今日'], ['5d', '5日'], ['10d', '10日'], ['15d', '15日'], ['30d', '30日'], ['60d', '60日']]

export default function AllBoardsPanel({ onPickBoard }) {
  const [btype, setBtype] = useState('')
  const [q, setQ] = useState('')
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [showAll, setShowAll] = useState(false)
  const [window, setWindow] = useState('1d')

  useEffect(() => {
    let alive = true
    setLoading(true)
    api.boardCatalog(btype, '', window).then(d => { if (alive) setData(d) }).catch(() => { if (alive) setData(null) }).finally(() => { if (alive) setLoading(false) })
    return () => { alive = false }
  }, [btype, window])

  // 前端再按关键词过滤（名称/代码），即时无请求
  const groups = useMemo(() => {
    const s = q.trim().toLowerCase()
    const src = data?.groups || []
    if (!s) return src
    return src.map(g => ({ ...g, items: g.items.filter(b =>
      b.name.toLowerCase().includes(s) || b.code.toLowerCase().includes(s)) }))
      .filter(g => g.items.length)
  }, [data, q])

  const totalShown = groups.reduce((n, g) => n + g.items.length, 0)

  return (
    <div className="ab-card">
      <div className="ab-head">
        <span className="ab-title">🗂 全板块速览</span>
        <div className="ab-tabs ab-win-tabs">
          {WINDOWS.map(([k, label]) => (
            <button key={k} className={window === k ? 'on' : ''} onClick={() => setWindow(k)}>{label}</button>
          ))}
        </div>
        {data && <span className="ab-stat">共 {data.total} 个板块 · {WINDOWS.find(w => w[0] === window)[1]} 涨 {data.up} / 跌 {data.down}</span>}
      </div>
      <div className="ab-toolbar">
        <div className="ab-tabs">
          {TABS.map(([k, label]) => (
            <button key={k} className={btype === k ? 'on' : ''} onClick={() => { setBtype(k); setShowAll(false) }}>{label}</button>
          ))}
        </div>
        <span className="ab-sort-note">组内已按所选窗口从高到低排列</span>
        <input className="ab-search" value={q} onChange={e => setQ(e.target.value)}
               placeholder="搜索板块名称 / 代码，如：锗、半导体、881…" />
        {q.trim() && <span className="ab-hit">命中 {totalShown}</span>}
      </div>
      {loading && <div className="ab-loading">{window === '1d' ? '加载全量板块行情…' : '正在计算全量板块区间累计涨跌幅（首次约 15–30 秒）…'}</div>}
      {!loading && data && (
        <div className="ab-body">
          {groups.map(g => (
            <div key={g.type} className="ab-group">
              <div className="ab-group-head">
                <span className={'ab-group-tag t-' + g.type}>{g.label}</span>
                <span className="ab-group-count">{g.items.length}</span>
              </div>
              <div className={'ab-grid ' + (showAll || q.trim() ? 'expanded' : '')}>
                {(showAll || q.trim() ? g.items : g.items.slice(0, 40)).map(b => {
                  const val = window === '1d' ? b.change : b['ret_' + window]
                  const tip5 = b.ret_5d != null ? ` · 5日 ${fmt(b.ret_5d)}` : ''
                  const tip10 = b.ret_10d != null ? ` · 10日 ${fmt(b.ret_10d)}` : ''
                  const tip30 = b.ret_30d != null ? ` · 30日 ${fmt(b.ret_30d)}` : ''
                  return (
                    <div key={b.code} className="ab-item" onClick={() => onPickBoard && onPickBoard(b.code, b.name)}
                         title={`${b.name} · 今日 ${fmt(b.change)}${tip5}${tip10}${tip30} · 点击查看成分股横截面`}>
                      <span className="ab-name">{b.name}</span>
                      <span className={'ab-chg ' + cls(val)}>{fmt(val)}</span>
                    </div>
                  )
                })}
              </div>
              {!q.trim() && g.items.length > 40 && (
                <button className="ab-more" onClick={() => setShowAll(v => !v)}>
                  {showAll ? '收起' : `展开全部 ${g.items.length} 个`}
                </button>
              )}
            </div>
          ))}
          {totalShown === 0 && <div className="ab-empty">没有匹配的板块，换个关键词试试</div>}
        </div>
      )}
      <div className="ab-note">默认显示所选时间窗口的累计涨跌幅（5/10/15/30/60日为板块指数近 5/10/15/30/60 个交易日累计，5日=1周），鼠标悬停可同时查看今日及多窗口对比。点击任一板块 → 查看成分股横截面排名。</div>
    </div>
  )
}
