import React, { useEffect, useState } from 'react'
import { api } from '../api'

const color = v => v == null ? '' : (v >= 0 ? 'up' : 'down')
const fmt = v => v == null ? '—' : (v >= 0 ? '+' : '') + Number(v).toFixed(2) + '%'

export default function PositionCard({ symbol, name, onPickBoard, onPickChain }) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    if (!symbol) return
    setLoading(true)
    api.stockPosition(symbol).then(setData).catch(() => setData(null)).finally(() => setLoading(false))
  }, [symbol])

  if (loading) return <div className="pos-card"><div className="attr-loading">定位产业链位置…</div></div>
  if (!data) return null

  return (
    <div className="pos-card">
      <div className="pos-head">
        <span className="pos-title">🧭 产业链位置</span>
        <span className="pos-name">{data.name}</span>
        <span className="pos-total">同花顺归属 {data.board_total} 个板块/概念</span>
      </div>
      <div className="pos-summary">{data.summary}</div>

      {data.positions.length === 0 && (
        <div className="attr-loading">该股暂未归入已建产业链，可在 chains.py 追加对应产业链/环节。</div>
      )}

      <div className="pos-list">
        {data.positions.map((p, i) => (
          <div key={p.chain_id + p.node_id} className={'pos-item ' + p.role}>
            <div className="pi-left">
              <span className="pi-icon">{p.icon}</span>
              <div>
                <div className="pi-chain" onClick={() => onPickChain && onPickChain(p.chain_id)}>
                  {p.chain_name} <span className="pi-arrow">›</span> <b>{p.node_name}</b>
                </div>
                <div className="pi-note">
                  {p.role === 'leader'
                    ? <span className="pi-badge leader">环节龙头</span>
                    : <span className="pi-badge member">环节成员</span>}
                  {p.note && <span className="pi-note-text">{p.note}</span>}
                </div>
              </div>
            </div>
            <div className="pi-boards">
              {p.boards.map(b => (
                <button key={b.code} className="pi-board" onClick={() => onPickBoard && onPickBoard(b.code)}>
                  <span>{b.name}</span>
                  <span className={color(b.change)}>{fmt(b.change)}</span>
                </button>
              ))}
              {p.boards.length === 0 && <span className="pi-noboard">（知识库定位，无直接对应板块）</span>}
            </div>
          </div>
        ))}
      </div>

      {data.ranks.length > 0 && (
        <div className="pos-ranks">
          {data.ranks.map(r => (
            <div key={r.board_code} className="pos-rank">
              <span className="pr-label">「{r.board}」内今日排名</span>
              <span className="pr-val">第 <b>{r.rank}</b> / {r.total} 名</span>
              <span className={'pr-change ' + color(r.change)}>{fmt(r.change)}</span>
              <span className="pr-top">
                领涨：{r.top.slice(0, 3).map(t => `${t.name}(${fmt(t.change)})`).join(' ')}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
