import React from 'react'

const color = v => v == null ? '' : (v >= 0 ? 'up' : 'down')
const fmt = v => v == null ? '—' : (v >= 0 ? '+' : '') + Number(v).toFixed(2) + '%'

export default function AttributionCard({ symbol, name, data, loading, onPickBoard }) {
  const boards = (data?.boards?.length ? data.boards : data?.boards_empty) || []
  return (
    <div className="attr-card">
      <div className="attr-head">
        <span className="attr-title">个股涨跌归因</span>
        <span className="attr-name">{data?.name || name}</span>
        <span className="attr-sym">{symbol}</span>
        {data?.updated && <span className="attr-time">{data.updated}</span>}
      </div>
      {loading && <div className="attr-loading">分析所属板块今日表现…</div>}
      {!loading && data && (
        <>
          <div className="attr-reason">{data.reason}</div>
          <div className="attr-boards">
            {boards.map(b => (
              <button key={b.code} className={'ab-chip ' + color(b.change)} onClick={() => onPickBoard(b.code)}
                      title="点击查看该板块成分股排名">
                <span className="ab-name">{b.name}</span>
                <span className="ab-type">{b.type_label}</span>
                <span className={'ab-change ' + color(b.change)}>{fmt(b.change)}</span>
              </button>
            ))}
            {boards.length === 0 && <div className="attr-loading">未取到板块数据</div>}
          </div>
        </>
      )}
    </div>
  )
}
