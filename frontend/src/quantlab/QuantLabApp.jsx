import React, { useEffect, useState } from 'react'
import { api } from './api'
import KLineChart from './components/KLineChart'
import FundamentalsPanel from './components/FundamentalsPanel'
import NewsPanel from './components/NewsPanel'
import TechPanel from './components/TechPanel'
import AILivePanel from './components/AILivePanel'
import ThsConfigPanel from './components/ThsConfigPanel'
import BoardAddPanel from './components/BoardAddPanel'
import './quantlab.css'

const PERIODS = [60, 120, 250, 0]
const isEtfSymbol = s => /^(sh5\d{5}|sz159\d{3})$/.test(String(s || '').toLowerCase())

// 四个主 tab：基本面 / 消息面 / 技术面（分子 tab）/ AI 三面合一解读
const TABS = [
  ['fundamentals', '基本面'],
  ['news', '消息面'],
  ['tech', '技术面'],
  ['ailive', 'AI 解读', 'cyan'],
]

export default function QuantLabApp({ externalSymbol = '', onSymbolChange = null }) {
  const [stocks, setStocks] = useState([])
  const [symbol, setSymbol] = useState(externalSymbol || 'sz002428')
  const [period, setPeriod] = useState(250)
  const [kline, setKline] = useState(null)
  const [klineTick, setKlineTick] = useState(0)
  const [showMA, setShowMA] = useState(true)
  const [bottomTab, setBottomTab] = useState(isEtfSymbol(externalSymbol) ? 'tech' : 'fundamentals')
  const [configOpen, setConfigOpen] = useState(false)
  const [toastMsg, setToastMsg] = useState('')
  const [snapshot, setSnapshot] = useState('')
  const [addCode, setAddCode] = useState('')
  const [adding, setAdding] = useState(false)
  const [refreshing, setRefreshing] = useState(false)
  const [thsStatus, setThsStatus] = useState(null)
  const [primarySource, setPrimarySource] = useState('')
  const [searchResults, setSearchResults] = useState([])
  const [searching, setSearching] = useState(false)
  const [searchFocus, setSearchFocus] = useState(false)
  const [showBoardAdd, setShowBoardAdd] = useState(false)
  const [drawerOpen, setDrawerOpen] = useState(false)

  const toast = msg => { setToastMsg(msg); setTimeout(() => setToastMsg(''), 2200) }

  // 输入名称或代码 → 防抖检索候选
  useEffect(() => {
    const q = addCode.trim()
    if (!q) { setSearchResults([]); setSearching(false); return }
    const timer = setTimeout(() => {
      setSearching(true)
      api.searchStocks(q, 8).then(d => setSearchResults(d.results || []))
        .catch(() => setSearchResults([])).finally(() => setSearching(false))
    }, 250)
    return () => clearTimeout(timer)
  }, [addCode])

  const loadStocks = () => api.getStocks().then(d => {
    setStocks(d.stocks); setSnapshot(d.quote_time)
    setPrimarySource(d.primary_source || '')
    // 若当前选中股被移除，切到第一只
    if (d.stocks.length && !d.stocks.find(s => s.key === symbol) && symbol !== externalSymbol) setSymbol(d.stocks[0].key)
  }).catch(e => toast('数据加载失败: ' + e.message))

  useEffect(() => { loadStocks() }, [])
  useEffect(() => { if (isEtfSymbol(symbol)) setBottomTab('tech') }, [symbol])

  // ChainLens 跳转联动：外部指定标的时切换；不在自选则自动加入（已在自选会 400，忽略）
  useEffect(() => {
    if (!externalSymbol) return
    setSymbol(externalSymbol)
    const code = String(externalSymbol).replace(/\D/g, '').slice(0, 6)
    if (/^\d{6}$/.test(code)) {
      // 已在自选则直接复用，未在自选才调用添加，避免重复添加返回 400 的控制台报错
      api.getStocks().then(d => {
        const exists = (d.stocks || []).some(s => s.key === externalSymbol)
        return exists ? null : api.addStock(externalSymbol).catch(() => {})
      }).catch(() => {}).finally(() => {
        loadStocks(); setSymbol(externalSymbol)
        // 入池后强制重拉一次K线，避免外部标的首次请求与入池竞态导致加载失败
        setKlineTick(t => t + 1)
      })
    }
  }, [externalSymbol])

  // 标的变化时回告 ChainLens，保持「个股查询」页与精细查询同一只票
  useEffect(() => {
    if (!onSymbolChange || !symbol) return
    const nm = (stocks.find(s => s.key === symbol) || {}).name || ''
    onSymbolChange(symbol, nm)
  }, [symbol])
  useEffect(() => { api.thsStatus().then(setThsStatus).catch(() => {}) }, [])

  // 仅在切换标的时清空旧K线；同标的重拉（入池完成后）不清空，避免闪回“加载中”
  useEffect(() => { setKline(null) }, [symbol])
  useEffect(() => {
    let alive = true
    api.getKline(symbol, period).then(d => { if (alive) setKline(d) })
      .catch(e => { if (alive) toast('K线加载失败: ' + e.message) })
    api.getQuote(symbol).then(q => {
      setStocks(prev => prev.map(s => s.key === symbol ? { ...s, price: q.price, change: q.change, quote_time: (q.date || '') + ' ' + (q.time || '') } : s))
    }).catch(() => {})
    return () => { alive = false }
  }, [symbol, period, klineTick])

  const doAdd = (codeArg) => {
    // 从候选点选传 code；否则用输入框（须为6位代码）
    const code = (codeArg || addCode).trim()
    if (!/^\d{6}$/.test(code)) { toast('请输入名称检索后点选，或直接输入 6 位代码'); return }
    setAdding(true)
    api.addStock(code).then(d => {
      toast(`已添加 ${d.name} (${d.code})${d.source ? ' · ' + d.source : ''}`)
      setAddCode(''); setSearchResults([]); setSearchFocus(false)
      loadStocks(); setSymbol(d.key); setDrawerOpen(false)
    }).catch(e => toast('添加失败: ' + (e.response?.data?.detail || e.message))).finally(() => setAdding(false))
  }

  const doRemove = (e, key) => {
    e.stopPropagation()
    api.removeStock(key).then(() => { toast('已移除'); loadStocks() })
      .catch(e => toast('移除失败: ' + e.message))
  }

  const doRefresh = () => {
    setRefreshing(true)
    api.refreshStocks().then(d => {
      toast(`已刷新 ${d.updated.length} 只标的（同花顺优先）`)
      loadStocks()
      api.getKline(symbol, period).then(setKline)
    }).catch(e => toast('刷新失败: ' + e.message)).finally(() => setRefreshing(false))
  }

  const cur = stocks.find(s => s.key === symbol)
  const etfMode = isEtfSymbol(symbol)
  // 标的刚切到 ETF 时 state 可能还没来得及重置，必须先强制落在技术面，避免误请求股票基本面。
  const activeBottomTab = etfMode ? 'tech' : bottomTab
  const color = v => v >= 0 ? 'up' : 'down'
  const isThs = primarySource.includes('同花顺') || thsStatus?.configured
  const thsLabel = thsStatus?.configured ? '● 实时' : '○ 演示'

  return (
    <div className="ql-scope">
    <div className="app">
      <header className="topbar">
        <div className="logo"><span>精细查询</span></div>
        <span className="top-tag">{etfMode ? 'ETF 场内行情 · 多指标/量价/形态技术分析' : '个股深度研究 · 基本面/消息面/技术面/AI'}</span>
        <div className="api-status"><span className="dot"></span>同花顺 Fuyao 主数据源 · 实时行情</div>
        <div className="avatar">量</div>
      </header>

      <div className="main">
        {drawerOpen && <div className="side-mask" onClick={() => setDrawerOpen(false)} />}
        <aside className={'sidebar' + (drawerOpen ? ' open' : '')}>
          <div className="side-title">
            <span>监控自选 · {stocks.length} 只</span>
            <span className="side-actions">
              <button className="side-refresh" onClick={doRefresh} disabled={refreshing} title="刷新全部行情和K线">{refreshing ? '⟳' : '↻'}</button>
              <button className="side-close" onClick={() => setDrawerOpen(false)} title="关闭自选列表">✕</button>
            </span>
          </div>
          {stocks.map(s => (
            <div key={s.key} className={'stock-item ' + (s.key === symbol ? 'active' : '')} onClick={() => { setSymbol(s.key); setDrawerOpen(false) }}>
              <div className="info"><span className="nm">{s.name}</span><span className="cd">{String(s.code).replace(/\D/g, '').slice(0, 6)}</span></div>
              <div className="px"><div className={'pr ' + color(s.change)}>{Number(s.price).toFixed(isEtfSymbol(s.key) ? 3 : 2)}</div><div className={'ch ' + color(s.change)}>{s.change >= 0 ? '+' : ''}{Number(s.change).toFixed(2)}%</div></div>
              <button className="stock-del" onClick={e => doRemove(e, s.key)} title="移除">×</button>
            </div>
          ))}
          <button className="board-add-btn" onClick={() => { setDrawerOpen(false); setShowBoardAdd(true) }}>⊞ 按板块加入自选</button>
          <div className="add-stock-wrap">
            <div className="add-stock">
              <input value={addCode} onChange={e => setAddCode(e.target.value)}
                     onFocus={() => setSearchFocus(true)}
                     onBlur={() => setTimeout(() => setSearchFocus(false), 180)}
                     onKeyDown={e => {
                       if (e.key === 'Enter') {
                         // 有候选时优先添加第一个，否则按纯代码添加
                         if (searchResults.length) doAdd(searchResults[0].code)
                         else doAdd()
                       }
                       if (e.key === 'Escape') { setSearchFocus(false); setSearchResults([]) }
                     }}
                     placeholder="输入名称或代码检索" />
              <button onClick={() => doAdd()} disabled={adding}>{adding ? '…' : '+'}</button>
            </div>
            {searchFocus && addCode.trim() && (
              <div className="search-dropdown">
                {searching && <div className="search-hint">检索中...</div>}
                {!searching && searchResults.length === 0 && <div className="search-hint">未找到匹配标的</div>}
                {searchResults.map(r => (
                  <div key={r.code} className="search-item" onMouseDown={e => { e.preventDefault(); doAdd(r.code) }}>
                    <span className="si-name">{r.name}</span>
                    <span className="si-code">{r.code}</span>
                    <span className="si-ex">{r.exchange}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
          <div className="side-title" style={{ marginTop: 20 }}>数据源</div>
          <div className="source-box">
            <div><span className="src-dot blue"></span>K线 / 行情 / 指标</div>
            <small>
              同花顺官方 Fuyao
              <span className={'src-ths ' + (isThs ? 'on' : '')}>{isThs ? '● 主' : '○ 兜底'}</span>
            </small>
            <div style={{ marginTop: 8 }}><span className="src-dot cyan"></span>特色 / 估值 / 异动</div>
            <small>
              同花顺 Fuyao
              <span className={'src-ths ' + (thsStatus?.configured ? 'on' : '')}>{thsLabel}</span>
            </small>
            <div style={{ marginTop: 8, fontSize: 9, color: 'var(--muted)' }}>新浪 / 腾讯 / iFinD 兜底</div>
          </div>
          <div className="snapshot-time">行情时间 {snapshot}</div>
        </aside>

        <main className="content">
          <div className="toolbar">
            <button className="side-toggle" onClick={() => setDrawerOpen(v => !v)} title="打开 / 收起自选列表">☰ 自选</button>
            <div className="sym-title"><span className="nm">{cur?.name || '加载中'}</span><span className="cd">{symbol.toUpperCase()}</span></div>
            {cur && <div className="quote"><span className={'p ' + color(cur.change)}>{Number(cur.price).toFixed(etfMode ? 3 : 2)}</span><span className={'c ' + color(cur.change)}>{cur.change >= 0 ? '+' : ''}{Number(cur.change).toFixed(2)}%</span></div>}
            <div className="tool-sep" />
            <div className="periods">
              {PERIODS.map(p => <button key={p} className={period === p ? 'active' : ''} onClick={() => setPeriod(p)}>{p === 0 ? '全部' : p + '日'}</button>)}
            </div>
            <button className={'tool-btn ' + (showMA ? 'on' : '')} onClick={() => setShowMA(!showMA)}>MA 均线</button>
            <div className="tool-sep" />
            <button className={'tool-btn ' + (configOpen ? 'on' : '')} onClick={() => setConfigOpen(v => !v)} title="同花顺 API Key 接入配置">⚙ 数据接入</button>
          </div>

          <div className="chart-area">
            <KLineChart kline={kline} showMA={showMA} />
          </div>

          <div className="bottom">
            <div className="btabs">
              {configOpen ? (
                <div className="bcfg-bar">
                  <span className="bcfg-title">⚙ 数据接入 · 同花顺 API Key 配置</span>
                  <button className="btn-outline" onClick={() => setConfigOpen(false)}>← 返回主视图</button>
                </div>
              ) : TABS.filter(([k]) => !etfMode || k === 'tech').map(([k, label, cls]) => (
                <div key={k} className={'btab ' + (activeBottomTab === k ? 'active ' : '') + (cls || '')} onClick={() => setBottomTab(k)}>{label}</div>
              ))}
            </div>
            <div className="bcontent">
              {configOpen ? <ThsConfigPanel onToast={toast} /> : (
                <>
                  {!etfMode && activeBottomTab === 'fundamentals' && <FundamentalsPanel symbol={symbol} onToast={toast} />}
                  {!etfMode && activeBottomTab === 'news' && <NewsPanel symbol={symbol} onToast={toast} />}
                  {activeBottomTab === 'tech' && <TechPanel symbol={symbol} />}
                  {!etfMode && activeBottomTab === 'ailive' && <AILivePanel symbol={symbol} onToast={toast} />}
                </>
              )}
            </div>
          </div>
        </main>
      </div>

      {showBoardAdd && <BoardAddPanel
        onClose={() => setShowBoardAdd(false)}
        onAdded={(d) => {
          toast(`已加入 ${d.added_count} 只${d.skipped.length ? ` · 跳过 ${d.skipped.length} 只已存在` : ''}`)
          loadStocks()
        }} />}
      {toastMsg && <div className="toast">{toastMsg}</div>}
    </div>
    </div>
  )
}
