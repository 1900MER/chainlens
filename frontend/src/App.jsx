import React, { useEffect, useRef, useState } from 'react'
import { api } from './api'
import RankingPanel from './components/RankingPanel'
import AllBoardsPanel from './components/AllBoardsPanel'
import MarketPulsePanel from './components/MarketPulsePanel'
import CrossRankPanel from './components/CrossRankPanel'
import FactorScreenPanel from './components/FactorScreenPanel'
import AttributionCard from './components/AttributionCard'
import ChainFlow from './components/ChainFlow'
import CompareBar from './components/CompareBar'
import CompanyCard from './components/CompanyCard'
import BoardDetail from './components/BoardDetail'
import ETFDashboard from './components/ETFDashboard'
import ChainResearchPanel from './components/ChainResearchPanel'
import MarketStocksPanel from './components/MarketStocksPanel'
import QuantLabApp from './quantlab/QuantLabApp'

const isEtfKey = s => /^(sh5\d{5}|sz159\d{3})$/.test(String(s || '').toLowerCase())

export default function App() {
  // 支持 URL 参数直达：?board=881157.TI / ?stock=sz002428&name=云南锗业（便于分享链接）
  const _params = new URLSearchParams(typeof window !== 'undefined' ? window.location.search : '')
  const _boardParam = _params.get('board')
  const _stockParam = _params.get('stock')

  const initPage = ['board', 'stocks', 'etf', 'chain', 'stock', 'factor', 'quant'].includes(_params.get('page')) ? _params.get('page') : _stockParam ? 'stock' : 'board'
  const [page, setPage] = useState(initPage)  // board | stocks | etf | chain | stock | quant
  // 顶部各页面：首次进入才挂载，切走后仅 display:none 隐藏不卸载，保留筛选/页码/展开状态与数据
  const [visited, setVisited] = useState(() => ({ [initPage]: true }))
  const [qlSymbol, setQlSymbol] = useState(_stockParam || 'sz002428')
  const scrollMapRef = useRef({})       // 每个顶部页面离开时的滚动位置
  const fromNavRef = useRef(false)      // 本次切换是否来自顶部导航（恢复滚动位置 vs 跳顶部）
  const attrForRef = useRef(null)       // 个股归因已加载过的标的，避免切回标签页重复请求
  const [health, setHealth] = useState(null)
  const [toast, setToast] = useState('')

  // 板块横截面
  const [boardCode, setBoardCode] = useState(_boardParam || null)
  const [boardName, setBoardName] = useState(_params.get('bname') || '')

  // 个股查询
  const [symbol, setSymbol] = useState(_stockParam || 'sz002428')
  const [symbolName, setSymbolName] = useState(_params.get('name') || '云南锗业')
  const [attr, setAttr] = useState(null)
  const [attrLoading, setAttrLoading] = useState(false)
  const [q, setQ] = useState('')
  const [results, setResults] = useState([])
  const [open, setOpen] = useState(false)
  const [searching, setSearching] = useState(false)

  // 产业链列表（个股页流程图切换 + 板块对比）
  const [chainsList, setChainsList] = useState([])

  // 板块详情弹窗
  const [detailCode, setDetailCode] = useState(null)

  const notify = m => { setToast(m); setTimeout(() => setToast(''), 2400) }

  useEffect(() => { api.health().then(setHealth).catch(() => {}) }, [])
  useEffect(() => { api.chains().then(d => setChainsList(d.items || [])).catch(() => {}) }, [])

  const loadAttr = (key) => {
    setAttrLoading(true)
    api.stockBoards(key).then(setAttr).catch(e => notify('归因加载失败: ' + e.message)).finally(() => setAttrLoading(false))
  }
  useEffect(() => {
    if (page === 'stock' && attrForRef.current !== symbol) {
      attrForRef.current = symbol
      loadAttr(symbol)
    }
  }, [symbol, page])

  useEffect(() => {
    const s = q.trim()
    if (!s) { setResults([]); setSearching(false); return }
    const t = setTimeout(() => {
      setSearching(true)
      api.search(s).then(d => setResults(d.results || [])).catch(() => setResults([])).finally(() => setSearching(false))
    }, 250)
    return () => clearTimeout(t)
  }, [q])

  const pick = (r) => {
    setSymbol(r.key); setSymbolName(r.name); setQ(''); setResults([]); setOpen(false); setPage('stock')
    notify(`已切换到 ${r.name}`)
  }
  const onEnter = () => {
    if (results.length) pick(results[0])
    else if (/^\d{6}$/.test(q.trim())) {
      const c = q.trim()
      const key = (c.startsWith('6') ? 'sh' : 'sz') + c
      setSymbol(key); setSymbolName(c); setQ(''); setOpen(false); setPage('stock')
    }
  }
  // 顶部导航切换：记住当前页滚动位置，切回时恢复上次离开的位置（再次点击当前按钮不动）
  const navTab = target => {
    if (target === page) return
    scrollMapRef.current[page] = window.scrollY
    fromNavRef.current = true
    setPage(target)
  }

  useEffect(() => {
    setVisited(v => (v[page] ? v : { ...v, [page]: true }))
    const y = fromNavRef.current ? (scrollMapRef.current[page] || 0) : 0
    const restore = () => window.scrollTo({ top: y, left: 0, behavior: 'instant' })
    const t1 = setTimeout(() => {
      // 从 display:none 切回时 ECharts / 表格需要重新测量容器
      window.dispatchEvent(new Event('resize'))
      restore()
      fromNavRef.current = false
    }, 60)
    return () => clearTimeout(t1)
  }, [page])

  // 从横截面/产业链点个股 → 跳个股页
  const gotoStock = (key, nm) => {
    scrollMapRef.current[page] = window.scrollY
    fromNavRef.current = false
    setSymbol(key); setSymbolName(nm || key); setPage('stock')
  }
  // 精细查询入口：从个股查询/横截面带着指定标的进入 QuantLab（顶部导航请用 navTab('quant')）
  const gotoQuant = (key) => {
    scrollMapRef.current[page] = window.scrollY
    fromNavRef.current = false
    setQlSymbol(key || symbol)
    setPage('quant')
  }

  // 板块点选 → 主页横截面
  const pickBoard = (code, name) => {
    scrollMapRef.current[page] = window.scrollY
    fromNavRef.current = false
    setBoardCode(code); setBoardName(name || ''); setPage('board')
  }

  return (
    <div className="app">
      <header className="topbar">
        <div className="logo"><div className="mark">⛓</div><span>ChainLens</span></div>
        <span className="top-tag">产业链图谱</span>
        <nav className="top-nav">
          <button className={page === 'board' ? 'on' : ''} onClick={() => navTab('board')}>📊 板块横截面</button>
          <button className={page === 'stocks' ? 'on' : ''} onClick={() => navTab('stocks')}>全场个股</button>
          <button className={page === 'etf' ? 'on' : ''} onClick={() => navTab('etf')}>ETF 大盘</button>
          <button className={page === 'chain' ? 'on' : ''} onClick={() => navTab('chain')}>产业链研究</button>
          <button className={page === 'stock' ? 'on' : ''} onClick={() => navTab('stock')}>个股查询</button>
          <button className={page === 'factor' ? 'on' : ''} onClick={() => navTab('factor')}>因子选股</button>
          <button className={page === 'quant' ? 'on' : ''} onClick={() => navTab('quant')}>精细查询</button>
        </nav>
        <div className="search-wrap">
          <input className="top-search" value={q} placeholder="搜个股：名称/代码 → 进入个股查询页"
                 onChange={e => setQ(e.target.value)}
                 onFocus={() => setOpen(true)}
                 onBlur={() => setTimeout(() => setOpen(false), 180)}
                 onKeyDown={e => { if (e.key === 'Enter') onEnter(); if (e.key === 'Escape') setOpen(false) }} />
          {open && q.trim() && (
            <div className="search-dropdown">
              {searching && <div className="search-hint">检索中…</div>}
              {!searching && results.length === 0 && <div className="search-hint">未找到，回车可直接用6位代码</div>}
              {results.map(r => (
                <div key={r.code} className="search-item" onMouseDown={e => { e.preventDefault(); pick(r) }}>
                  <span className="si-name">{r.name}</span><span className="si-code">{r.code}</span><span className="si-ex">{r.exchange}</span>
                </div>
              ))}
            </div>
          )}
        </div>
        <div className="api-status"><span className="dot"></span>{health ? `同花顺 Fuyao · ${health.chains} 条产业链` : '连接中…'}</div>
      </header>

      {visited.board && (
        <div className="page-board" style={{ display: page === 'board' ? 'block' : 'none' }}>
          <div className="board-intro">
            <div className="bi-title">板块横截面 · 今天谁在涨、谁领涨</div>
            <div className="bi-sub">大盘温度（涨跌停情绪 / 异动解读 / 资讯快讯）→ 板块涨跌榜前 15 名 → 全板块速览（搜索框查任意概念/行业/地域）→ 点进任意板块看成分股横截面排名</div>
          </div>
          <MarketPulsePanel onPickStock={gotoStock} />
          <RankingPanel onPickBoard={(code, name) => pickBoard(code, name)} />
          <AllBoardsPanel onPickBoard={(code, name) => pickBoard(code, name)} />
          <CrossRankPanel boardCode={boardCode} boardName={boardName}
                          onPickStock={gotoStock} onClear={() => { setBoardCode(null); setBoardName('') }} />
        </div>
      )}
      {visited.stocks && (
        <div className="page-board" style={{ display: page === 'stocks' ? 'block' : 'none' }}>
          <div className="board-intro">
            <div className="bi-title">全场个股 · 全市场多窗口指标横截面</div>
            <div className="bi-sub">覆盖沪深北全部 A 股 → 今日 / 5 / 10 / 15 / 30 / 60日窗口 + 跨窗口横向比较 → 五组稳健与防脉冲指标 → 性质、双窗共振与跨窗阶段筛选</div>
          </div>
          <MarketStocksPanel active={page === 'stocks'} onPickStock={gotoStock} onPickQuant={gotoQuant} />
        </div>
      )}
      {visited.etf && (
        <div style={{ display: page === 'etf' ? 'block' : 'none' }}>
          <ETFDashboard active={page === 'etf'} onOpenTechnical={gotoQuant} />
        </div>
      )}
      {visited.chain && (
        <div style={{ display: page === 'chain' ? 'block' : 'none' }}>
          <ChainResearchPanel onPickStock={gotoStock} initialChain={_params.get('chain') || ''} />
        </div>
      )}
      {visited.stock && (
        <div className="page-stock" style={{ display: page === 'stock' ? 'block' : 'none' }}>
          <div className="stock-hero">
            <div className="sh-copy">
              <div className="sh-title">个股查询 · {symbolName}</div>
              <div className="sh-sub">涨跌归因、产业链定位，以及技术 / 基本面 / 消息面综合研究</div>
            </div>
            <span className="sh-code">{symbol}</span>
            <button className="sh-quant-btn" onClick={() => gotoQuant(symbol)} title="进入 QuantLab 做个股深度研究（K线/17项指标/筹码/消息面/AI）">精细查询 →</button>
          </div>
          <AttributionCard symbol={symbol} name={symbolName} data={attr} loading={attrLoading}
                           onPickBoard={(code, name) => { setDetailCode(code) }} />
          <ChainFlow symbol={symbol} name={symbolName} chainsList={chainsList}
                     onPickStock={gotoStock} onPickBoard={(code, nm) => pickBoard(code, nm)} />
          <CompareBar chainsList={chainsList} onPickBoard={(code) => setDetailCode(code)} />
          <CompanyCard symbol={symbol} name={symbolName} />
        </div>
      )}
      {visited.factor && (
        <div className="page-board" style={{ display: page === 'factor' ? 'block' : 'none' }}>
          <div className="board-intro">
            <div className="bi-title">因子选股 · 十大稳健低相关因子看板</div>
            <div className="bi-sub">红利/低波/振幅/BP/现金流/股东户数十大原式因子 → 10 因子 Top100 重合矩阵与多因子共振榜 → 单因子 TopN 明细与各腿得分拆解</div>
          </div>
          <FactorScreenPanel active={page === 'factor'} onPickStock={gotoStock} onPickQuant={gotoQuant} />
        </div>
      )}
      {visited.quant && (
        <div className="page-quant" style={{ display: page === 'quant' ? 'block' : 'none' }}>
          <QuantLabApp externalSymbol={qlSymbol}
                       onSymbolChange={(k, nm) => {
                         setQlSymbol(k)
                         if (!isEtfKey(k)) { setSymbol(k); if (nm) setSymbolName(nm) }
                       }} />
        </div>
      )}

      {detailCode && <BoardDetail code={detailCode} onClose={() => setDetailCode(null)} onPickStock={gotoStock} />}
      {toast && <div className="toast">{toast}</div>}
    </div>
  )
}
