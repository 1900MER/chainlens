import React, { useEffect, useState } from 'react'
import { api } from '../api'

const color = v => v == null ? '' : (v >= 0 ? 'up' : 'down')
const fmt = v => v == null ? '—' : (v >= 0 ? '+' : '') + Number(v).toFixed(2) + '%'
const STAGE_ICON = {上游:'⬆',中游:'⚙',下游:'⬇','':'·'}

export default function ChainPositionMap({ symbol, name, onPickStock, onPickBoard }){
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [chainIdx, setChainIdx] = useState(0)

  useEffect(()=>{
    setLoading(true); setChainIdx(0)
    api.chainVisual(symbol).then(setData).catch(()=>setData(null)).finally(()=>setLoading(false))
  },[symbol])

  if(loading) return <div className="cpm-card"><div className="attr-loading">正在绘制产业链位置图…</div></div>
  if(!data) return <div className="cpm-card"><div className="attr-loading">产业链位置数据不可用</div></div>
  if(!data.chains || data.chains.length===0)
    return <div className="cpm-card"><div className="cpm-head"><span className="cpm-title">🧭 产业链位置图</span></div><div className="cpm-empty">{data.summary}</div></div>

  const chain = data.chains[chainIdx] || data.chains[0]
  const nodes = chain.nodes || []
  const targetNodes = nodes.filter(n=>n.has_target)

  const pickCode = (code, nm) => {
    const k = (String(code).startsWith('6')?'sh':'sz') + String(code).replace(/\D/g,'').slice(0,6)
    onPickStock && onPickStock(k, nm)
  }

  return <div className="cpm-card">
    <div className="cpm-head">
      <span className="cpm-title">🧭 产业链位置图</span>
      <span className="cpm-name">{data.name}</span>
      <span className="cpm-time">{data.updated}</span>
    </div>
    <div className="cpm-summary">{data.summary}</div>

    <div className="cpm-chain-tabs">
      {data.chains.map((c,i)=>(
        <button key={c.chain_id} className={(i===chainIdx?'on ':'')+(c.focus?'focus':'')}
                onClick={()=>setChainIdx(i)}>
          <span className="cpm-ct-icon">{c.icon}</span>{c.chain_name}
          {c.focus && <span className="cpm-ct-star">主链</span>}
          <span className="cpm-ct-hit">{c.hit_count}环</span>
        </button>
      ))}
    </div>

    <div className="cpm-chain-caption">{chain.icon} {chain.chain_summary || chain.summary}</div>

    <div className="cpm-lane">
      {nodes.map((n,i)=>{
        const stageCls = n.stage==='上游'?'up-stream':(n.stage==='中游'?'mid-stream':(n.stage==='下游'?'down-stream':''))
        return <React.Fragment key={n.id}>
          <div className={`cpm-node ${stageCls} ${n.has_target?'target':''}`}>
            <div className="cpm-node-head">
              <span className="cpm-stage">{STAGE_ICON[n.stage]} {n.stage}</span>
              {n.has_target && <span className={'cpm-here '+(n.target_role==='leader'?'leader':'member')}>
                📍{n.target_role==='leader'?'龙头':'成员'}
              </span>}
            </div>
            <div className="cpm-node-name">{n.name.split('·').slice(1).join('·')||n.name}</div>
            <div className={'cpm-node-change '+color(n.change)}>{fmt(n.change)}</div>
            <div className="cpm-node-boards">
              {n.boards.slice(0,3).map(b=>(
                <button key={b.code} className="cpm-board" onClick={()=>onPickBoard&&onPickBoard(b.code,b.name)}
                        title="查看该板块成分股横截面">
                  {b.name}<span className={color(b.change)}>{fmt(b.change)}</span>
                </button>
              ))}
            </div>
            <div className="cpm-co-list">
              {n.companies.map(c=>(
                <div key={c.code} className={'cpm-co '+(c.is_target?'is-target':'')}
                     onClick={()=>pickCode(c.code,c.name)}>
                  <span className="cpm-co-name">{c.is_target&&<b className="cpm-co-you">你</b>}{c.name}</span>
                  <span className={'cpm-co-chg '+color(c.change)}>{fmt(c.change)}</span>
                  <span className="cpm-co-note">{c.note}</span>
                </div>
              ))}
            </div>
          </div>
          {i<nodes.length-1 && <div className="cpm-arrow">›</div>}
        </React.Fragment>
      })}
    </div>

    <div className="cpm-foot">
      <span className="cpm-legend"><i className="lg-target"></i>高亮＝{data.name}所在环节 · 点公司看详情 · 点板块看横截面排名</span>
      <span className="cpm-src">产业链层级为内置知识库，行情/归属/板块为同花顺实时数据</span>
    </div>
  </div>
}
