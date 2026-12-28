import React, { useEffect, useState } from 'react'
import { api } from '../api'

const color = v => v == null ? '' : (v >= 0 ? 'up' : 'down')
const fmt = v => v == null ? '—' : (v >= 0 ? '+' : '') + Number(v).toFixed(2) + '%'

export default function ChainMap({ chainId, onPickBoard, onPickStock }) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    setLoading(true)
    api.chainMap(chainId).then(setData).catch(() => setData(null)).finally(() => setLoading(false))
  }, [chainId])

  if (loading) return <div className="chain-map"><div className="attr-loading">加载产业链地图…</div></div>
  if (!data) return <div className="chain-map"><div className="attr-loading">产业链数据不可用</div></div>

  // 找最强/最弱环节
  const valid = data.nodes.filter(n => n.change != null)
  const best = valid.length ? valid.reduce((a, b) => a.change >= b.change ? a : b) : null
  const worst = valid.length ? valid.reduce((a, b) => a.change <= b.change ? a : b) : null

  return (
    <div className="chain-map">
      <div className="cm-head">
        <span className="cm-icon">{data.icon}</span>
        <span className="cm-title">{data.name} 产业链</span>
        <span className="cm-summary">{data.summary}</span>
        {data.updated && <span className="attr-time">{data.updated}</span>}
      </div>
      {best && worst && best.id !== worst.id && (
        <div className="cm-insight">
          今日 <b className="up">{best.name}</b> 环节最强（{fmt(best.change)}），
          <b className="down">{worst.name}</b> 环节最弱（{fmt(worst.change)}）
        </div>
      )}
      <div className="cm-nodes">
        {data.nodes.map((n, i) => (
          <React.Fragment key={n.id}>
            <div className={'cm-node ' + color(n.change)}>
              <div className="cmn-head">
                <span className="cmn-name">{n.name}</span>
                <span className={'cmn-change ' + color(n.change)}>{fmt(n.change)}</span>
              </div>
              <div className="cmn-boards">
                {n.boards.map(b => (
                  <button key={b.code} className="cmn-board" onClick={() => onPickBoard(b.code)} title="查看成分股">
                    <span>{b.name}</span><span className={color(b.change)}>{fmt(b.change)}</span>
                  </button>
                ))}
              </div>
              <div className="cmn-leaders">
                {n.leaders.map(l => (
                  <div key={l.code} className="cmn-leader" onClick={() => onPickStock((l.code.startsWith('6') ? 'sh' : 'sz') + l.code.slice(0, 6), l.name)}>
                    <div className="cl-top">
                      <span className="cl-name">{l.name}</span>
                      <span className={'cl-change ' + color(l.change)}>{fmt(l.change)}</span>
                    </div>
                    <div className="cl-note">{l.note}</div>
                  </div>
                ))}
              </div>
            </div>
            {i < data.nodes.length - 1 && <div className="cm-arrow">→</div>}
          </React.Fragment>
        ))}
      </div>
    </div>
  )
}
