import React, { useEffect, useMemo, useState } from 'react'
import { api } from '../api'

const GROUP_COLORS = {动量:'#d70015',活跃:'#c25e00',资金:'#0071e3',成长:'#0f766e',盈利:'#8944ab',财务:'#7a5c2e',估值:'#94661b',规模:'#8a8178',产业链:'#0f766e'}

function fmt(v, m){
  if(v===null||v===undefined) return '—'
  const k = m.key
  if(k==='amount'||k==='revenue'||k==='net_profit'||k==='parent_net'||k==='ocf') return Number(v).toFixed(2)
  if(k==='float_mv') return Number(v).toFixed(0)
  if(/^ret_\d+d$/.test(k)) return (Number(v)>0?'+':'')+Number(v).toFixed(2)+'%'
  if(['change','amplitude','turnover','revenue_yoy','profit_yoy','gross_margin','net_margin','roe','rd_ratio','debt_ratio'].includes(k)) return Number(v).toFixed(2)
  if(k==='pe_ttm'||k==='pb'||k==='ps_ttm'||k==='pcf_ttm') return Number(v).toFixed(2)
  if(k==='volume_ratio'||k==='eps'||k==='ocf_ratio') return Number(v).toFixed(2)
  return v
}
const VALUATION_KEYS = ['pe_ttm','pb','ps_ttm','pcf_ttm']
const isInvalid = (k,v) => v===null||v===undefined || (VALUATION_KEYS.includes(k) && v<=0)
function cls(v){ return v===null||v===undefined?'':(v>0?'up':(v<0?'down':'')) }
const pct2 = v => (v>0?'+':'')+Number(v).toFixed(2)+'%'

const PCT_KEYS = new Set(['amplitude','turnover','revenue_yoy','profit_yoy','gross_margin','net_margin','roe','rd_ratio','debt_ratio'])
function fmtStat(v, m){
  if(v===null||v===undefined||Number.isNaN(Number(v))) return '—'
  const n = Number(v), k = m.key
  if(k==='__composite') return n.toFixed(1)+'分'
  if(k==='change' || /^ret_\d+d$/.test(k)) return (n>0?'+':'')+n.toFixed(2)+'%'
  if(PCT_KEYS.has(k)) return n.toFixed(2)+(m.unit||'%')
  if(k==='float_mv') return n.toFixed(0)+(m.unit||'')
  if(m.unit==='亿') return n.toFixed(1)+'亿'
  if(m.unit) return n.toFixed(2)+m.unit
  return n.toFixed(2)
}
function quantile(sorted, q){
  if(!sorted.length) return null
  const pos = (sorted.length - 1) * q
  const lo = Math.floor(pos), hi = Math.ceil(pos)
  return lo === hi ? sorted[lo] : sorted[lo] + (sorted[hi] - sorted[lo]) * (pos - lo)
}

export default function CrossRankPanel({ boardCode, boardName, onPickStock, onClear }){
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(false)
  const [sort, setSort] = useState('change')
  const [group, setGroup] = useState('全部')
  const [market, setMarket] = useState('全部')
  const [onlyLeader, setOnlyLeader] = useState(false)
  const [q, setQ] = useState('')
  const [showExplain, setShowExplain] = useState(false)
  const [groupFocus, setGroupFocus] = useState(false)  // 点分组按钮时显示该组中位数速览
  const [colTip, setColTip] = useState(null)  // { title, unit, group, desc, guide, dirText, x, y }

  useEffect(()=>{
    const hide = ()=>setColTip(null)
    window.addEventListener('scroll', hide, true)
    return ()=>window.removeEventListener('scroll', hide, true)
  },[])

  const moveColTip = (m, e) => {
    const pad = 14
    const w = Math.min(360, window.innerWidth - pad * 2)
    const left = Math.max(pad, Math.min(window.innerWidth - w - pad, e.clientX - 40))
    const up = e.clientY > window.innerHeight - 220
    setColTip({
      title: m.label,
      unit: m.unit || '',
      group: m.group || '',
      desc: m.desc || '',
      guide: m.guide || '',
      dirText: m.key === 'leader' ? '产业链地位标签列' : (m.dir > 0 ? '排序规则：数值越高越靠前' : (m.dir < 0 ? '排序规则：数值越低越靠前' : '标签列')),
      x: left,
      y: up ? undefined : e.clientY + 22,
      bottom: up ? (window.innerHeight - e.clientY + 16) : undefined,
      width: w,
    })
  }

  const hoverCompTip = (e) => {
    const pad = 14
    const w = Math.min(360, window.innerWidth - pad * 2)
    const up = e.clientY > window.innerHeight - 220
    setColTip({
      title: '综合强度', unit: '分', group: '综合',
      desc: '把板块内所有有方向性指标（涨跌、量能、成长、盈利、财务、估值等）的横截面分位取平均，得到 0–100 的综合分。',
      guide: '分数越高说明相对同板块其他公司越强；它只是相对位置，不代表未来收益。',
      dirText: '排序规则：数值越高越靠前',
      x: Math.max(pad, Math.min(window.innerWidth - w - pad, e.clientX - 40)),
      y: up ? undefined : e.clientY + 22,
      bottom: up ? (window.innerHeight - e.clientY + 16) : undefined,
      width: w,
    })
  }

  const moveColTipEvent = (e) => {
    setColTip(t => {
      if (!t) return t
      const left = Math.max(14, Math.min(window.innerWidth - t.width - 14, e.clientX - 40))
      const up = e.clientY > window.innerHeight - 220
      return {...t, x: left, y: up ? undefined : e.clientY + 22, bottom: up ? (window.innerHeight - e.clientY + 16) : undefined}
    })
  }

  useEffect(()=>{
    if(!boardCode){ setData(null); return }
    setLoading(true)
    api.crossrank(boardCode, sort).then(setData).catch(()=>setData(null)).finally(()=>setLoading(false))
  },[boardCode])

  const metrics = data?.metrics || []
  const groups = useMemo(()=>['全部', ...Array.from(new Set(metrics.map(m=>m.group)))], [metrics])
  const shown = useMemo(()=> metrics.filter(m=> group==='全部' || m.group===group), [metrics,group])
  const markets = data?.markets || ['全部','沪主板','深主板','创业板','科创板','北交所']

  // 先按筛选条件得到基础池（分布统计跟随当前筛选池变化）
  const baseRows = useMemo(()=>{
    let list = [...(data?.rows||[])]
    if(market!=='全部') list = list.filter(r=> r.market===market)
    if(onlyLeader) list = list.filter(r=> r.vals?.leader===1)
    if(q.trim()){
      const s=q.trim().toLowerCase()
      list = list.filter(r=> r.name.toLowerCase().includes(s) || r.key.includes(s))
    }
    return list
  },[data,q,market,onlyLeader])

  const comp = (r)=>{
    const dirs = metrics.filter(m=>m.dir!==0 && m.key!=='leader')
    if(!dirs.length) return null
    const vals = dirs.map(m=>r.pct?.[m.key]).filter(v=>v!==null&&v!==undefined)
    if(!vals.length) return null
    return vals.reduce((a,b)=>a+b,0)/vals.length
  }

  // 综合强度：只对有方向性的指标(dir!=0)的分位取平均
  const rows = useMemo(()=>{
    let list = [...baseRows]
    const m = metrics.find(x=>x.key===sort)
    if(m){
      list.sort((a,b)=>{
        const av=a.vals[sort], bv=b.vals[sort]
        const ai=isInvalid(sort,av), bi=isInvalid(sort,bv)
        if(ai&&bi) return 0
        if(ai) return 1   // 无效值永远沉底
        if(bi) return -1
        return m.dir>=0 ? bv-av : av-bv
      })
    } else if(sort==='__composite'){
      list.sort((a,b)=>(comp(b) ?? -1) - (comp(a) ?? -1))
    }
    return list
  },[baseRows,sort,metrics])

  const activeMetric = sort==='__composite'
    ? {key:'__composite', label:'综合强度', unit:'分',
       desc:'把板块内所有有方向性指标（涨跌、量能、成长、盈利、财务、估值等）的横截面分位取平均，得到 0–100 的综合分。',
       guide:'分数越高说明相对同板块其他公司越强；它只是相对位置，不代表未来收益。'}
    : metrics.find(m=>m.key===sort)
  const activeSummary = sort==='__composite' ? null : data?.metric_summary?.[sort]

  // 当前排序指标的横截面分布（中位数/四分位/极值，跟随筛选池）
  const activeDist = useMemo(()=>{
    if(!activeMetric || activeMetric.key==='leader') return null
    const pairs = []
    baseRows.forEach(r=>{
      const v = activeMetric.key==='__composite' ? comp(r) : r.vals[activeMetric.key]
      if(v===null || v===undefined || (activeMetric.key!=='__composite' && isInvalid(activeMetric.key, v))) return
      pairs.push({v: Number(v), name: r.name})
    })
    if(!pairs.length) return null
    pairs.sort((a,b)=>a.v-b.v)
    const vals = pairs.map(p=>p.v)
    const n = vals.length
    return {
      n,
      min: vals[0], p25: quantile(vals, 0.25), med: quantile(vals, 0.5), p75: quantile(vals, 0.75), max: vals[n-1],
      mean: vals.reduce((a,b)=>a+b,0)/n,
      minName: pairs[0].name, maxName: pairs[n-1].name,
    }
  },[baseRows, activeMetric, metrics])

  // 分组概览：该分组下各指标在当前筛选池的中位数
  const groupStats = useMemo(()=>{
    if(group==='全部') return []
    return shown.map(m=>{
      if(m.key==='leader'){
        const cnt = baseRows.filter(r=>r.vals?.leader===1).length
        return {m, med: null, text: `${cnt} 家龙头`, cnt}
      }
      const vals = baseRows.map(r=>r.vals[m.key]).filter(v=>!isInvalid(m.key, v)).map(Number).sort((a,b)=>a-b)
      const med = vals.length ? quantile(vals, 0.5) : null
      return {m, med, text: med===null ? '—' : fmtStat(med, m), cnt: vals.length}
    })
  },[group, shown, baseRows])

  const toggleSort = (key)=>{ setGroupFocus(false); setSort(key); setData(d=>d?{...d}:d) }
  const pickWinSort = (key)=>{
    setGroupFocus(false)
    setSort(key)
    const m = metrics.find(x=>x.key===key)
    if(m && group!=='全部' && group!==m.group) setGroup('全部')
  }
  const pickGroup = (g)=>{
    setGroup(g)
    setGroupFocus(g!=='全部')
  }

  if(!boardCode){
    return <div className="cr-empty">
      <div className="cr-empty-icon">📊</div>
      <div className="cr-empty-title">从上方榜单选择一个板块</div>
      <div className="cr-empty-sub">点击任意概念/行业板块，即可看到板块内全部成分股在 <b>20+ 个逻辑指标</b>（含成长、盈利、财务、估值）下的横截面排名与指标解读</div>
    </div>
  }

  return <div className="cr-card">
    <div className="cr-head">
      <div className="cr-title">横截面排名 · <span className="cr-bname">{boardName||data?.name||boardCode}</span></div>
      {data && <div className="cr-meta">
        <span className="cr-badge">{data.type_label}</span>
        <span>成分 <b>{data.total}</b></span>
        <span className="up">涨 {data.up}</span>
        <span className="down">跌 {data.down}</span>
        <span>今日 <b className={cls(data.board_change)}>{data.board_change!==null?data.board_change+'%':'—'}</b></span>
        {data.board_ret_5d!=null && <span title="板块指数近5个交易日累计涨跌幅(1周)">5日 <b className={cls(data.board_ret_5d)}>{pct2(data.board_ret_5d)}</b></span>}
        {data.board_ret_10d!=null && <span title="板块指数近10个交易日累计涨跌幅">10日 <b className={cls(data.board_ret_10d)}>{pct2(data.board_ret_10d)}</b></span>}
        {data.board_ret_30d!=null && <span title="板块指数近30个交易日累计涨跌幅">30日 <b className={cls(data.board_ret_30d)}>{pct2(data.board_ret_30d)}</b></span>}
        {data.board_ret_60d!=null && <span title="板块指数近60个交易日累计涨跌幅">60日 <b className={cls(data.board_ret_60d)}>{pct2(data.board_ret_60d)}</b></span>}
        {data.fundamental_period && <span className="cr-fiscal">财报 {data.fundamental_period}</span>}
        <span className="cr-time">{data.updated}</span>
      </div>}
      <button className="cr-close" onClick={onClear}>✕ 关闭</button>
    </div>

    {data?.fundamental_overview && <div className="cr-fund-overview">
      <span className="cr-fo-tag">基本面现状</span>
      <span>{data.fundamental_overview}</span>
    </div>}

    {data?.leaders && <div className="cr-leaders">
      <span className="cr-lead-label">各指标冠军</span>
      {metrics.filter(m=>m.group!=='规模' && m.key!=='leader').map(m=>{
        const L=data.leaders[m.key]
        return L && <span key={m.key} className="cr-lead" title={`${m.label} · ${m.desc} ${m.guide||''}`}>
          <span className="cr-lead-k" style={{color:GROUP_COLORS[m.group]}}>{m.label}</span>
          <span className="cr-lead-v">{L.name}</span>
          <span className="cr-lead-n">{fmt(L.val,m)}{m.unit}</span>
        </span>
      })}
    </div>}

    <div className="cr-toolbar">
      <div className="cr-groups">
        {groups.map(g=><button key={g} className={g===group?'on':''} onClick={()=>pickGroup(g)}>{g}</button>)}
      </div>
      <div className="cr-groups cr-win-quick">
        {[['change','按今日'],['ret_5d','按5日'],['ret_10d','按10日'],['ret_15d','按15日'],['ret_30d','按30日'],['ret_60d','按60日']].map(([k,label])=>(
          <button key={k} className={sort===k?'on':''} onClick={()=>pickWinSort(k)}>{label}</button>
        ))}
      </div>
      <div className="cr-markets">
        {markets.map(mk=><button key={mk} className={mk===market?'on':''} onClick={()=>setMarket(mk)}>{mk}</button>)}
      </div>
      <button className={'cr-onlyleader'+(onlyLeader?' on':'')} onClick={()=>setOnlyLeader(v=>!v)}
              title="只显示知识库认定的产业链环节龙头（最正宗）">
        🏆 仅看龙头
      </button>
      <input className="cr-search" value={q} onChange={e=>setQ(e.target.value)} placeholder="在本板块内筛选股票…" />
    </div>

    {loading && <div className="cr-loading">正在拉取板块成分股横截面数据…</div>}

    {!loading && data && activeMetric && (() => {
      const showGroupOv = groupFocus && group !== '全部'
      const gColor = GROUP_COLORS[activeMetric.group] || 'var(--accent)'
      const span = activeDist ? (activeDist.max - activeDist.min) : 0
      const posOf = v => span > 0 ? Math.max(0, Math.min(100, (v - activeDist.min) / span * 100)) : 50
      return (
        <div className="cr-ov-box">
          {showGroupOv ? (
            <>
              <div className="cr-ov-head">
                <span className="cr-pin-tag" style={{color: GROUP_COLORS[group] || 'var(--accent)', borderColor: 'currentColor'}}>{group}分组</span>
                <b className="cr-pin-name">{group} 组 · 各指标横截面中位数</b>
                <span className="cr-ov-sub">基于当前筛选池 {baseRows.length} 只 · 点击任意指标直接按它排序</span>
                <button className="cr-insight-toggle cr-ov-btn" onClick={()=>setGroupFocus(false)}>看当前排序指标分布</button>
                <button className="cr-insight-toggle" onClick={()=>setShowExplain(v=>!v)}>{showExplain ? '收起说明' : '全部指标说明'}</button>
              </div>
              <div className="cr-gov-grid">
                {groupStats.map(({m, text}) => (
                  <button key={m.key} className={'cr-gov-chip' + (sort===m.key ? ' on' : '')} onClick={()=>toggleSort(m.key)}
                          title={`${m.label}：${m.desc}（点击按此列排序）`}>
                    <span className="cr-gov-dot" style={{background: GROUP_COLORS[m.group] || 'var(--accent)'}} />
                    <span className="cr-gov-k">{m.label}</span>
                    <b className="cr-gov-v">{text}</b>
                  </button>
                ))}
              </div>
            </>
          ) : (
            <>
              <div className="cr-ov-head">
                <span className="cr-pin-tag" style={{color: gColor, borderColor: 'currentColor'}}>{activeMetric.group || '综合'}</span>
                <b className="cr-pin-name">当前排序：{activeMetric.label}{activeMetric.unit ? `（${activeMetric.unit}）` : ''}</b>
                {activeSummary?.status && <span className={'cr-tone ' + (activeSummary.tone || 'neutral')}>{activeSummary.status}</span>}
                <span className="cr-ov-sub">横截面分布速览（当前筛选池 {activeDist?.n || 0} 只有效）</span>
                {group !== '全部' && <button className="cr-insight-toggle cr-ov-btn" onClick={()=>setGroupFocus(true)}>看{group}组中位数</button>}
                <button className="cr-insight-toggle" onClick={()=>setShowExplain(v=>!v)}>{showExplain ? '收起说明' : '全部指标说明'}</button>
              </div>
              {activeDist ? (
                <div className="cr-dist-row">
                  <div className="cr-dist-cells">
                    <div className="cr-dc main"><span>中位数</span><b>{fmtStat(activeDist.med, activeMetric)}</b></div>
                    <div className="cr-dc"><span>上四分位 P75</span><b>{fmtStat(activeDist.p75, activeMetric)}</b></div>
                    <div className="cr-dc"><span>下四分位 P25</span><b>{fmtStat(activeDist.p25, activeMetric)}</b></div>
                    <div className="cr-dc"><span>均值</span><b>{fmtStat(activeDist.mean, activeMetric)}</b></div>
                    <div className="cr-dc ext"><span>最高 · {activeDist.maxName}</span><b className="up">{fmtStat(activeDist.max, activeMetric)}</b></div>
                    <div className="cr-dc ext"><span>最低 · {activeDist.minName}</span><b className="down">{fmtStat(activeDist.min, activeMetric)}</b></div>
                  </div>
                  <div className="cr-iqr" title={`四分位区间（中间50%股票）：${fmtStat(activeDist.p25, activeMetric)} ~ ${fmtStat(activeDist.p75, activeMetric)}，竖线为中位数`}>
                    <div className="cr-iqr-track" />
                    <div className="cr-iqr-box" style={{left: `${posOf(activeDist.p25)}%`, width: `${Math.max(1, posOf(activeDist.p75) - posOf(activeDist.p25))}%`}} />
                    <div className="cr-iqr-med" style={{left: `${posOf(activeDist.med)}%`}} />
                  </div>
                </div>
              ) : null}
              <div className="cr-ov-def">
                <span>{activeMetric.desc}</span>
                {activeMetric.guide && <span className="cr-pin-guide">怎么看：{activeMetric.guide}</span>}
              </div>
            </>
          )}
          {showExplain && <div className="cr-explain-grid cr-ov-explain">
            {metrics.map(m=>{
              const s = data.metric_summary?.[m.key]
              return <div key={m.key} className="cr-explain-card">
                <div className="cr-ex-head">
                  <b style={{color:GROUP_COLORS[m.group]}}>{m.label}{m.unit ? `（${m.unit}）` : ''}</b>
                  {s && <span className={'cr-tone ' + (s.tone||'neutral')}>{s.status}</span>}
                </div>
                <div className="cr-ex-def">{m.desc}</div>
                {m.guide && <div className="cr-ex-guide">{m.guide}</div>}
                {s && <div className="cr-ex-now">{s.meaning}</div>}
              </div>
            })}
          </div>}
        </div>
      )
    })()}

    {!loading && data && <div className="cr-table-wrap" onScroll={()=>setColTip(null)}>
      <table className="cr-table">
        <thead>
          <tr>
            <th className="cr-th-idx">#</th>
            <th className="cr-th-name">股票</th>
            <th className="cr-th-comp" onClick={()=>toggleSort('__composite')}
              onMouseEnter={hoverCompTip}
              onMouseMove={moveColTipEvent}
              onMouseLeave={()=>setColTip(null)}>综合</th>
            {shown.map(m=><th key={m.key} onClick={()=>{ setColTip(null); toggleSort(m.key) }}
              className={sort===m.key?'sorted':''}
              onMouseEnter={e=>moveColTip(m,e)}
              onMouseMove={moveColTipEvent}
              onMouseLeave={()=>setColTip(null)}>
              {m.key==='leader'?'龙头':m.label}{m.unit&&<span className="cr-unit">{m.unit}</span>}
              {sort===m.key&&<span className="cr-arrow">▼</span>}
            </th>)}
            <th className="cr-th-go"></th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r,i)=>{
            const cv=comp(r)
            return <tr key={r.code} onClick={()=>onPickStock(r.key, r.name)} className="cr-row">
              <td className="cr-idx">{i+1}</td>
              <td className="cr-name">
                {r.vals?.leader===1 && <span className="cr-king" title={(r.chain_roles||[]).filter(x=>x.core).map(x=>`${x.chain_name}·${x.node_name}（最正宗）`).join('；')}>🏆</span>}
                <span className="cr-sname">{r.name}</span>
                <span className="cr-scode">{r.key}</span>
                {r.market && <span className="cr-mkt">{r.market}</span>}
              </td>
              <td className="cr-comp">
                {cv!==null && <><span className="cr-comp-bar" style={{width:`${Math.max(4,cv)}%`}}/><span className="cr-comp-num">{cv.toFixed(0)}</span></>}
              </td>
              {shown.map(m=>{
                const v=r.vals[m.key], rk=r.rank?.[m.key]
                if(m.key==='leader'){
                  const cores=(r.chain_roles||[]).filter(x=>x.core)
                  return <td key={m.key} className="cr-num cr-td-leader">
                    {cores.length>0
                      ? <span className="cr-king-badge"
                              title={cores.map(x=>`${x.chain_name}·${x.node_name}${x.note?'（'+x.note+'）':''}`).join('；')}>🏆 龙头</span>
                      : <span className="cr-dash">—</span>}
                  </td>
                }
                return <td key={m.key} className={`${cls(v)} cr-num`}>
                  <span className="cr-v">{fmt(v,m)}</span>
                  {rk && <span className="cr-rk" title={`${m.label}第${rk}名`}>#{rk}</span>}
                </td>
              })}
              <td className="cr-go">›</td>
            </tr>
          })}
        </tbody>
      </table>
      {rows.length===0 && <div className="cr-noresult">没有匹配的股票</div>}
    </div>}

    {colTip && (
      <div className="cr-col-tip" style={{left: colTip.x, width: colTip.width, ...(colTip.y !== undefined ? {top: colTip.y} : {}), ...(colTip.bottom !== undefined ? {bottom: colTip.bottom} : {})}}>
        <div className="cr-tip-head">
          <b>{colTip.title}{colTip.unit ? `（${colTip.unit}）` : ''}</b>
          {colTip.group && <span className="cr-tip-group" style={{color: GROUP_COLORS[colTip.group] || 'var(--accent)'}}>{colTip.group}</span>}
        </div>
        <div className="cr-tip-desc">{colTip.desc}</div>
        {colTip.guide && <div className="cr-tip-guide">怎么看：{colTip.guide}</div>}
        <div className="cr-tip-dir">{colTip.dirText} · 点击列头按此指标排序</div>
      </div>
    )}

    <div className="cr-foot">
      点击任意股票行 → 进入「个股查询」页看它的涨跌归因、产业链流程图与技术/基本面/消息面三合一。5/10/15/30/60日累计为个股前复权收盘价相对 5/10/15/30/60 个交易日前的累计涨跌幅（5日=1周）。
      <span className="cr-src">数据源：腾讯实时行情 + 同花顺 Fuyao 年报/季报 · 指标解读为规则化判断，仅作研究参考，不构成投资建议</span>
    </div>
  </div>
}
