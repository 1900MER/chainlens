import axios from 'axios'

// QuantLab 已并入 ChainLens「精细查询」页：API 统一走 ChainLens 后端的 /ql 代理，
// 由代理转发到 QuantLab 后端（127.0.0.1:8000）。公网经网关 /chainlens 前缀。
const BASE = (typeof window !== 'undefined' && window.location.pathname.startsWith('/chainlens'))
  ? '/chainlens/ql/api'
  : '/ql/api'

const http = axios.create({
  baseURL: BASE,
  timeout: 90000
})

export const api = {
  getStocks: () => http.get('/stocks').then(r => r.data),
  searchStocks: (q, limit = 8) => http.get('/search', { params: { q, limit } }).then(r => r.data),
  addStock: (code) => http.post('/stocks/add', { code }).then(r => r.data),
  removeStock: (key) => http.delete('/stocks/' + key).then(r => r.data),
  refreshStocks: () => http.post('/stocks/refresh').then(r => r.data),
  getKline: (symbol, period = 250) => http.get(`/kline/${symbol}`, { params: { period } }).then(r => r.data),
  getQuote: (symbol) => http.get(`/quote/${symbol}`).then(r => r.data),
  getFundamentals: (symbol) => http.get(`/fundamentals/${symbol}`).then(r => r.data),
  getAllFundamentals: () => http.get('/fundamentals').then(r => r.data),
  getAI: (symbol) => http.get(`/ai-analysis/${symbol}`).then(r => r.data),
  getAILive: (symbol) => http.get(`/ai/live/${symbol}`).then(r => r.data),
  askAI: (symbol, payload) => http.post(`/ai/ask/${symbol}`, payload).then(r => r.data),
  getTech: (symbol, period = 120) => http.get(`/tech/${symbol}`, { params: { period } }).then(r => r.data),
  getChips: (symbol, period = 250) => http.get(`/chips/${symbol}`, { params: { period } }).then(r => r.data),
  runBacktest: (params) => http.post('/backtest', params).then(r => r.data),
  getScreen: () => http.get('/screen').then(r => r.data),
  getAlerts: () => http.get('/alerts').then(r => r.data),
  // 同花顺官方金融数据服务(Fuyao)
  thsStatus: () => http.get('/ths/status').then(r => r.data),
  thsMarket: () => http.get('/ths/market').then(r => r.data),
  thsDragonTiger: (boardType = 'all') => http.get('/ths/dragon-tiger', { params: { board_type: boardType } }).then(r => r.data),
  thsHot: (kind = 'hot', period = 'day') => http.get('/ths/hot', { params: { kind, period } }).then(r => r.data),
  thsAnomaly: (symbol = '') => http.get('/ths/anomaly', { params: { symbol } }).then(r => r.data),
  thsNews: (limit = 12) => http.get('/ths/news', { params: { limit } }).then(r => r.data),
  thsValuation: (symbol) => http.get(`/ths/valuation/${symbol}`).then(r => r.data),
  thsFundamentals: (symbol, report = '') => http.get(`/ths/fundamentals/${symbol}`, { params: { report } }).then(r => r.data),
  // 个股基本面全景 + 消息面（v4.1）
  fundamentalsFull: (symbol, period = 'annual') => http.get(`/fundamentals/full/${symbol}`, { params: { period } }).then(r => r.data),
  newsStock: (symbol) => http.get(`/news/stock/${symbol}`).then(r => r.data),
  // 按板块加入自选
  listBoards: (btype = '', q = '', limit = 200) => http.get('/boards', { params: { btype, q, limit } }).then(r => r.data),
  boardMembers: (code) => http.get(`/boards/${code}/members`).then(r => r.data),
  addBoardStocks: (codes) => http.post('/boards/add', { codes }).then(r => r.data)
}
