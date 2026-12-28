import React, { useEffect, useState } from 'react'
import { api } from '../api'

const TYPES = [['', '全部'], ['concept', '概念'], ['industry', '行业'], ['region', '地域']]
const fmt = v => v == null ? '—' : (v >= 0 ? '+' : '') + Number(v).toFixed(2) + '%'
const cls = v => v == null ? '' : (v >= 0 ? 'up' : 'down')

export default function BoardAddPanel({ onAdded, onClose }) {
  const [btype, setBtype] = useState('concept')
  const [q, setQ] = useState('')
  const [boards, setBoards] = useState([])
  const [loadingB, setLoadingB] = useState(false)
  const [board, setBoard] = useState(null)
  const [members, setMembers] = useState([])
  const [loadingM, setLoadingM] = useState(false)
  const [picked, setPicked] = useState(new Set())
  const [adding, setAdding] = useState(false)

  useEffect(() => {
    setLoadingB(true)
    api.listBoards(btype, '', 300).then(d => setBoards(d.items || []))
      .catch(() => setBoards([])).finally(() => setLoadingB(false))
  }, [btype])

  const shownBoards = q.trim()
    ? boards.filter(b => b.name.toLowerCase().includes(q.trim().toLowerCase()) || b.code.toLowerCase().includes(q.trim().toLowerCase()))
    : boards

  const openBoard = (b) => {
    setBoard(b); setLoadingM(true); setPicked(new Set())
    api.boardMembers(b.code).then(d => {
      const items = (d.items || []).filter(m => m.key && !m.added)
      setMembers(items)
    }).catch(() => setMembers([])).finally(() => setLoadingM(false))
  }

  const toggle = (key) => setPicked(prev => {
    const n = new Set(prev)
    n.has(key) ? n.delete(key) : n.add(key)
    return n
  })

  const toggleAll = () => {
    if (picked.size === members.length) setPicked(new Set())
    else setPicked(new Set(members.map(m => m.key)))
  }

  const doAdd = () => {
    if (!picked.size) return
    setAdding(true)
    api.addBoardStocks([...picked]).then(d => {
      onAdded && onAdded(d)
      // 从列表移除已加入的
      setMembers(prev => prev.filter(m => !picked.has(m.key)))
      setPicked(new Set())
    }).finally(() => setAdding(false))
  }

  return (
    <div className="ba-mask" onMouseDown={e => { if (e.target === e.currentTarget) onClose && onClose() }}>
      <div className="ba-modal">
        <div className="ba-head">
          <div>
            <div className="ba-title">按板块加入自选</div>
            <div className="ba-sub">从 ChainLens 发现的板块，这里把成分股批量加入监控池</div>
          </div>
          <button className="ba-x" onClick={onClose}>✕</button>
        </div>

        <div className="ba-body">
          <div className="ba-left">
            <div className="ba-tabs">
              {TYPES.map(([k, label]) => (
                <button key={k} className={btype === k ? 'on' : ''} onClick={() => setBtype(k)}>{label}</button>
              ))}
            </div>
            <input className="ba-search" value={q} onChange={e => setQ(e.target.value)}
                   placeholder="搜索板块名称 / 代码" />
            <div className="ba-blist">
              {loadingB && <div className="ba-hint">加载板块…</div>}
              {!loadingB && shownBoards.length === 0 && <div className="ba-hint">未找到板块</div>}
              {!loadingB && shownBoards.map(b => (
                <div key={b.code} className={'ba-bitem ' + (board?.code === b.code ? 'on' : '')}
                     onClick={() => openBoard(b)}>
                  <span className="ba-bname">{b.name}</span>
                  <span className={'ba-bchg ' + cls(b.change)}>{fmt(b.change)}</span>
                </div>
              ))}
            </div>
          </div>

          <div className="ba-right">
            {!board && <div className="ba-empty">← 先选择一个板块<br />查看成分股并勾选加入</div>}
            {board && <>
              <div className="ba-rhead">
                <span className="ba-rname">{board.name}</span>
                <span className="ba-rtype">{board.type_label}</span>
                <span className={'ba-rchg ' + cls(board.change)}>{fmt(board.change)}</span>
                <span className="ba-rcount">{members.length} 只可加入</span>
              </div>
              <div className="ba-tools">
                <button className="ba-all" onClick={toggleAll}>
                  {picked.size === members.length && members.length ? '取消全选' : '全选'}
                </button>
                <span className="ba-picked">已选 {picked.size}</span>
                <button className="ba-add" onClick={doAdd} disabled={adding || !picked.size}>
                  {adding ? '加入中…' : `加入自选 (${picked.size})`}
                </button>
              </div>
              <div className="ba-mlist">
                {loadingM && <div className="ba-hint">加载成分股…</div>}
                {!loadingM && members.length === 0 && <div className="ba-hint">该板块暂无可加入的成分股</div>}
                {!loadingM && members.map(m => (
                  <div key={m.key} className={'ba-mitem ' + (picked.has(m.key) ? 'on' : '')} onClick={() => toggle(m.key)}>
                    <span className="ba-check">{picked.has(m.key) ? '✓' : ''}</span>
                    <span className="ba-mname">{m.name}</span>
                    <span className="ba-mcode">{m.key}</span>
                    <span className={'ba-mchg ' + cls(m.change)}>{fmt(m.change)}</span>
                  </div>
                ))}
              </div>
            </>}
          </div>
        </div>
      </div>
    </div>
  )
}
