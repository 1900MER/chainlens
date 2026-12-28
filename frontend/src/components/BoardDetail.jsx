import React, { useEffect, useState } from 'react'
import { api } from '../api'

const color = v => v == null ? '' : (v >= 0 ? 'up' : 'down')
const fmt = v => v == null ? '—' : (v >= 0 ? '+' : '') + Number(v).toFixed(2) + '%'
const WINDOWS = [['1d', '今日'], ['5d', '5日'], ['10d', '10日'], ['15d', '15日'], ['30d', '30日'], ['60d', '60日']]
const RET_COLS = [['ret_5d', '5日'], ['ret_10d', '10日'], ['ret_15d', '15日'], ['ret_30d', '30日'], ['ret_60d', '60日']]

export default function BoardDetail({ code, onClose, onPickStock }) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [window, setWindow] = useState('1d')

  useEffect(() => {
    let alive = true
    setLoading(true)
    api.boardDetail(code, window).then(d => { if (alive) setData(d) }).catch(() => { if (alive) setData(null) }).finally(() => { if (alive) setLoading(false) })
    return () => { alive = false }
  }, [code, window])

  const valOf = r => window === '1d' ? r.change : r['ret_' + window]
  const winLabel = WINDOWS.find(w => w[0] === window)?.[1] || '今日'

  return (
    <div className="modal-mask" onClick={onClose}>
      <div className="modal" onClick={e => e.stopPropagation()}>
        <div className="modal-head">
          <span className="mh-title">{data?.name || code}</span>
          {data && <span className="mh-tag">{data.type_label}</span>}
          {data?.board_change != null && (
            <span className={'mh-change ' + color(data.board_change)} title="板块今日涨跌幅">今日 {fmt(data.board_change)}</span>
          )}
          {[['board_ret_5d', '5日'], ['board_ret_10d', '10日'], ['board_ret_30d', '30日'], ['board_ret_60d', '60日']].map(([k, l]) => (
            data?.[k] != null ? <span key={k} className={'mh-change ' + color(data[k])} title={`板块${l}累计`}>{l} {fmt(data[k])}</span> : null
          ))}
          <span className="mh-stat">
            {data ? `成分 ${data.total} · 涨 ${data.up} / 跌 ${data.down}` : ''}
          </span>
          <button className="mh-close" onClick={onClose}>✕</button>
        </div>
        <div className="bd-win-bar">
          <div className="rank-tabs">
            {WINDOWS.map(([k, label]) => <button key={k} className={window === k ? 'on' : ''} onClick={() => setWindow(k)}>{label}</button>)}
          </div>
          <span className="bd-win-hint">成分股按{winLabel}排序，点击表头/按钮切换窗口</span>
        </div>
        <div className="modal-body">
          {loading && <div className="attr-loading">{window === '1d' ? '加载成分股排名…' : '正在计算成分股区间累计涨跌幅…'}</div>}
          {!loading && !data && <div className="attr-loading">板块数据不可用</div>}
          {!loading && data && (
            <div style={{ overflowX: 'auto' }}>
              <table className="rank-table" style={{ minWidth: '720px' }}>
                <thead>
                  <tr><th>#</th><th>名称</th><th>代码</th><th>现价</th><th className={window === '1d' ? 'sorted' : ''}>今日</th>
                    {RET_COLS.map(([k, l]) => <th key={k} className={'ret_' + window === k ? 'sorted' : ''}>{l}</th>)}
                  </tr>
                </thead>
                <tbody>
                  {data.leaders.map((r, i) => (
                    <tr key={r.code} onClick={() => { onPickStock((r.code.startsWith('6') ? 'sh' : 'sz') + r.code.slice(0, 6), r.name); onClose() }}>
                      <td className="rt-idx">{i + 1}</td>
                      <td className="rt-name">{r.name}</td>
                      <td className="rt-code">{String(r.code).slice(0, 6)}</td>
                      <td className="rt-price">{r.price ?? '—'}</td>
                      <td className={'rt-change ' + color(r.change) + (window === '1d' ? ' td-sorted' : '')}>{fmt(r.change)}</td>
                      {RET_COLS.map(([k]) => (
                        <td key={k} className={'rt-change ' + color(r[k]) + ('ret_' + window === k ? ' td-sorted' : '')}>{fmt(r[k])}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {!loading && data && data.leaders.length === 0 && (
            <div className="attr-loading">该板块暂无成分股行情（可能非交易时段）</div>
          )}
        </div>
        <div className="modal-foot">5/10/15/30/60日分别为相对 5/10/15/30/60 个交易日前的前复权累计涨跌幅（5日=1周）；上方按钮切换排序窗口，表内横向并列对比各窗口涨幅，点击行进入个股涨跌归因</div>
      </div>
    </div>
  )
}
