import React, { useEffect, useMemo, useState } from 'react'
import { api } from '../api'

const color = v => v == null ? '' : (v >= 0 ? 'up' : 'down')
const fmt = v => v == null ? '—' : (v >= 0 ? '+' : '') + Number(v).toFixed(2) + '%'
const toKey = code => {
  const n = String(code || '').replace(/\D/g, '').slice(-6)
  return (n.startsWith('6') ? 'sh' : 'sz') + n
}
const shortName = n => String(n || '').split('·').slice(1).join('·') || n || ''
const STAGE_CLS = { 上游: 'cf-up', 中游: 'cf-mid', 下游: 'cf-down' }

export default function ChainFlow({ symbol, name, chainsList = [], onPickStock, onPickBoard }) {
  const [hitChains, setHitChains] = useState([])   // 命中的链（主链在前）
  const [cache, setCache] = useState({})           // chainId -> chain visual
  const [activeId, setActiveId] = useState('')
  const [summary, setSummary] = useState('')
  const [loading, setLoading] = useState(true)
  const [loadingChain, setLoadingChain] = useState(false)
  const [showHelp, setShowHelp] = useState(false)

  // 1) 拉取该股命中的产业链
  useEffect(() => {
    let alive = true
    setLoading(true); setCache({}); setActiveId(''); setSummary('')
    api.chainVisual(symbol).then(d => {
      if (!alive) return
      const list = d.chains || []
      const map = {}
      list.forEach(c => { map[c.chain_id] = c })
      setHitChains(list)
      setSummary(d.summary || '')
      setCache(map)
      setActiveId(list[0]?.chain_id || '')
    }).catch(() => { if (alive) setHitChains([]) })
      .finally(() => { if (alive) setLoading(false) })
    return () => { alive = false }
  }, [symbol])

  // 2) 切换到未加载的链时按需拉取
  useEffect(() => {
    if (!activeId || cache[activeId] || loading) return
    let alive = true
    setLoadingChain(true)
    api.chainVisual(symbol, activeId).then(d => {
      const v = (d.chains || [])[0]
      if (alive && v) setCache(m => ({ ...m, [activeId]: v }))
    }).catch(() => {}).finally(() => { if (alive) setLoadingChain(false) })
    return () => { alive = false }
  }, [activeId, loading])

  const hitIds = useMemo(() => new Set(hitChains.map(c => c.chain_id)), [hitChains])
  const mainId = hitChains[0]?.chain_id

  // 链标签：命中的链排前面（主链最前），其余按知识库顺序
  const tabs = useMemo(() => {
    if (hitChains.length === 0) return []
    const all = chainsList.length ? chainsList : hitChains.map(c => ({ id: c.chain_id, name: c.chain_name, icon: c.icon }))
    const hit = all.filter(c => hitIds.has(c.id))
    const rest = all.filter(c => !hitIds.has(c.id))
    return [...hit, ...rest]
  }, [chainsList, hitChains, hitIds])

  const noHit = !loading && hitChains.length === 0
  const chain = noHit ? null : cache[activeId]

  if (loading) return <div className="cf-card"><div className="attr-loading">正在梳理产业链上下游…</div></div>

  return <div className="cf-card">
    <div className="cf-head">
      <span className="cf-title">🧭 产业链流程图</span>
      <span className="cf-name">{name}</span>
      <button className={'cf-help-btn' + (showHelp ? ' on' : '')} onClick={() => setShowHelp(v => !v)}>
        ⓘ 各项含义
      </button>
      <span className="cf-head-sub">上中下游各环节 · 每环节最正宗龙头</span>
    </div>

    {showHelp && <div className="cf-help">
      <div className="cf-help-row"><b>上游 / 中游 / 下游</b><span>知识库按环节在产业链中的位置划分（上游＝原料/设备，中游＝制造/加工，下游＝应用/终端）。</span></div>
      <div className="cf-help-row"><b>环节 +0.47%</b><span>该环节关联的同花顺板块今日涨跌幅的简单平均，用来看「这个环节今天整体强不强」，不是环节内个股的平均。</span></div>
      <div className="cf-help-row"><b>🏆 最正宗</b><span>知识库为每个环节手工梳理的龙头公司（固定第一位），是「身份标签」，不随今日涨跌变化；右侧数字是它今天的实时涨跌幅。</span></div>
      <div className="cf-help-row"><b>环节代表</b><span>同一环节内知识库收录的其他代表公司；你查询的股票若属于此环节，会带「你」标记。</span></div>
      <div className="cf-help-row"><b>底部两行（板块）</b><span>该环节关联的同花顺行业/概念板块及今日涨跌幅，点击可看该板块成分股横截面排名。</span></div>
      <div className="cf-help-row"><b>📍 你在这里</b><span>你查询的股票被判定属于这个环节：它在知识库名单中，或它所属的板块命中了该环节的关联板块。</span></div>
    </div>}

    {noHit && (
      <div className="cf-empty">
        <div className="cf-empty-title">暂未命中产业链</div>
        <div className="cf-empty-sub">{name || '该股票'} 未归入知识库已收录的产业链，流程图已置空，不再展示其他产业链的环节与个股。</div>
      </div>
    )}

    {summary && !noHit && <div className="cf-summary">{summary}</div>}

    {tabs.length > 0 && <div className="cf-tabs">
      {tabs.map(t => (
        <button key={t.id} className={(t.id === activeId ? 'on ' : '') + (hitIds.has(t.id) ? 'hit' : '')}
                onClick={() => setActiveId(t.id)}>
          <span className="cf-tab-icon">{t.icon}</span>{t.name}
          {t.id === mainId && <span className="cf-tab-main">主链</span>}
        </button>
      ))}
    </div>}

    {!chain && loadingChain && <div className="attr-loading">加载该产业链…</div>}

    {chain && <>
      <div className="cf-caption">
        <span className="cf-caption-icon">{chain.icon}</span>
        <span><b>{chain.chain_name}</b> 产业链：{chain.summary}</span>
        <span className="cf-caption-flow">上游 → 中游 → 下游</span>
      </div>

      <div className="cf-flow">
        {chain.nodes.map((n, i) => {
          const core = (n.companies || []).find(c => c.core)
          const others = (n.companies || []).filter(c => c !== core)
          const boards = n.boards || []
          const stageCls = STAGE_CLS[n.stage] || ''
          return <React.Fragment key={n.id}>
            <div className={`cf-node ${stageCls} ${n.has_target ? 'is-target' : ''}`}>
              <div className="cf-node-top">
                <span className={`cf-stage ${stageCls}`}>{n.stage || '环节'}</span>
                {n.has_target && <span className="cf-here">📍 你在这里</span>}
              </div>
              <div className="cf-node-name">{shortName(n.name)}</div>
              <div className={'cf-node-chg ' + color(n.change)}
                   title="该环节关联板块今日涨跌幅的简单平均，不是个股平均">
                环节 {fmt(n.change)}
              </div>

              {core && <div className={'cf-core ' + (core.is_target ? 'is-you' : '')}
                             onClick={() => onPickStock && onPickStock(toKey(core.code), core.name)}
                             title="知识库手工梳理的环节龙头（固定身份），数字为其今日实时涨跌">
                <div className="cf-core-head">
                  <span className="cf-core-tag" title="每个环节手工梳理的龙头公司（知识库固定第一位），是身份标签">🏆 最正宗</span>
                  {core.is_target && <span className="cf-you">你</span>}
                </div>
                <div className="cf-core-row">
                  <span className="cf-core-name">{core.name}</span>
                  <span className={'cf-core-chg ' + color(core.change)}>{fmt(core.change)}</span>
                </div>
                {core.note && <div className="cf-core-note">{core.note}</div>}
              </div>}

              {others.length > 0 && <div className="cf-others">
                <div className="cf-others-label">环节代表</div>
                {others.map(c => (
                  <div key={c.code} className={'cf-other ' + (c.is_target ? 'is-you' : '')}
                       onClick={() => onPickStock && onPickStock(toKey(c.code), c.name)}>
                    <span className="cf-other-name">{c.is_target && <b className="cf-you-inline">你</b>}{c.name}</span>
                    <span className={'cf-other-chg ' + color(c.change)}>{fmt(c.change)}</span>
                  </div>
                ))}
              </div>}

              {boards.length > 0 && <div className="cf-boards">
                {boards.slice(0, 3).map(b => (
                  <button key={b.code} className="cf-board"
                          onClick={() => onPickBoard && onPickBoard(b.code, b.name)}
                          title="查看该板块横截面排名">
                    <span className="cf-board-name">{b.name}</span>
                    <span className={'cf-board-chg ' + color(b.change)}>{fmt(b.change)}</span>
                  </button>
                ))}
              </div>}
            </div>
            {i < chain.nodes.length - 1 && <div className="cf-arrow">→</div>}
          </React.Fragment>
        })}
      </div>

      <div className="cf-foot">
        <span className="cf-legend"><span className="cf-lg cf-lg-up"></span>上游
          <span className="cf-lg cf-lg-mid"></span>中游
          <span className="cf-lg cf-lg-down"></span>下游</span>
        <span className="cf-foot-tip">🏆 最正宗＝每个环节手工梳理的龙头公司 · 点公司看个股 · 点板块看横截面</span>
      </div>
    </>}
  </div>
}
