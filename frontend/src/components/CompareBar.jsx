import React, { useEffect, useState } from 'react'
import { api } from '../api'

const color = v => v == null ? '' : (v >= 0 ? 'up' : 'down')
const fmt = v => v == null ? '—' : (v >= 0 ? '+' : '') + Number(v).toFixed(2) + '%'

// 默认对比组：几条产业链各自的代表方向
const PRESETS = [
  { label: '科技主线', codes: '芯片概念,人工智能,算力租赁,机器人概念' },
  { label: '新能源', codes: '光伏概念,锂电池,新能源汽车,储能' },
  { label: '资源', codes: '小金属,稀土永磁,锂,军工' },
]

export default function CompareBar({ chainsList, onPickBoard }) {
  const [codes, setCodes] = useState(PRESETS[0].codes)
  const [input, setInput] = useState('')
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(false)

  const load = (c) => {
    if (!c.trim()) return
    setLoading(true)
    api.compare(c).then(setData).catch(() => setData(null)).finally(() => setLoading(false))
  }
  useEffect(() => { load(codes) }, [codes])

  const items = data?.items || []
  const maxAbs = items.length ? Math.max(...items.map(i => Math.abs(i.change || 0)), 0.5) : 1

  return (
    <div className="cmp-card">
      <div className="cmp-head">
        <span className="cmp-title">⚖️ 板块对比：为什么这个涨那个不涨</span>
        <div className="cmp-presets">
          {PRESETS.map(p => (
            <button key={p.label} className={'cmp-preset ' + (codes === p.codes ? 'on' : '')}
                    onClick={() => setCodes(p.codes)}>{p.label}</button>
          ))}
        </div>
      </div>
      <div className="cmp-input-row">
        <input className="cmp-input" value={input} placeholder="自定义：输入板块名，逗号分隔，如 芯片概念,白酒,军工"
               onChange={e => setInput(e.target.value)}
               onKeyDown={e => { if (e.key === 'Enter') { setCodes(input); } }} />
        <button className="cmp-btn" onClick={() => setCodes(input)}>对比</button>
      </div>
      {loading && <div className="attr-loading">对比中…</div>}
      {!loading && items.length > 0 && (
        <div className="cmp-bars">
          {items.map(b => {
            const w = Math.min(100, Math.abs(b.change || 0) / maxAbs * 100)
            return (
              <div key={b.code} className="cmp-row" onClick={() => onPickBoard && onPickBoard(b.code)}
                   title="点击查看该板块成分股排名">
                <span className="cmp-name">{b.name}<i className="cmp-type">{b.type_label}</i></span>
                <div className="cmp-track">
                  <div className={'cmp-fill ' + color(b.change)} style={{ width: w + '%' }}></div>
                </div>
                <span className={'cmp-val ' + color(b.change)}>{fmt(b.change)}</span>
                <span className="cmp-turn">{b.turnover ? (b.turnover / 1e8).toFixed(0) + '亿' : '—'}</span>
              </div>
            )
          })}
        </div>
      )}
      {!loading && items.length === 0 && <div className="attr-loading">未匹配到板块，请检查名称</div>}
      <div className="cmp-note">条形长度=今日涨跌幅度；右侧为成交额。成交额大而涨幅小，通常意味着分歧大、筹码在换手。</div>
    </div>
  )
}
