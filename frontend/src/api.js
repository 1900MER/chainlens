import axios from 'axios'

// 支持挂载在子路径（公网网关 /chainlens/）与根路径两种部署方式
const BASE = (typeof window !== 'undefined' && window.location.pathname.startsWith('/chainlens'))
  ? '/chainlens/api'
  : '/api'

const http = axios.create({ baseURL: BASE, timeout: 90000 })

export const api = {
  health: () => http.get('/health').then(r => r.data),
  search: (q) => http.get('/search', { params: { q } }).then(r => r.data),
  chains: () => http.get('/chains').then(r => r.data),
  chainMap: (id) => http.get(`/chains/${id}`).then(r => r.data),
  stockBoards: (symbol) => http.get(`/stock/${symbol}/boards`).then(r => r.data),
  stockPosition: (symbol) => http.get(`/stock/${symbol}/position`).then(r => r.data),
  chainVisual: (symbol, cid = '') => http.get(`/stock/${symbol}/chain-visual`, { params: cid ? { cid } : {} }).then(r => r.data),
  stockCard: (symbol) => http.get(`/stock/${symbol}/card`).then(r => r.data),
  boardDetail: (thscode, window = '1d') => http.get(`/boards/${thscode}`, { params: { window } }).then(r => r.data),
  crossrank: (boardCode, sort = 'change') => http.get(`/crossrank/${boardCode}`, { params: { sort } }).then(r => r.data),
  ranking: (btype = '', limit = 15, window = '1d') => http.get('/boards/ranking', { params: { btype, limit, window } }).then(r => r.data),
  boardCatalog: (btype = '', q = '', window = '1d') => http.get('/boards/catalog', { params: { btype, q, window } }).then(r => r.data),
  compare: (codes) => http.get('/compare', { params: { codes } }).then(r => r.data),
  marketMood: (limit = 10) => http.get('/market/mood', { params: { limit } }).then(r => r.data),
  marketStocks: (params = {}) => http.get('/market/stocks', { params }).then(r => r.data),
  etfMarket: (force = false) => http.get('/etf/market', { params: force ? { force: true } : {} }).then(r => r.data),
  etfCross: (params = {}) => http.get('/etf/cross', { params }).then(r => r.data),
  etfKline: (symbol, days = 120) => http.get(`/etf/kline/${symbol}`, { params: { days } }).then(r => r.data),
  chainResearchChains: () => http.get('/chain-research/chains').then(r => r.data),
  chainResearch: (id, force = false) => http.get(`/chain-research/${id}`, { params: force ? { force: true } : {} }).then(r => r.data),
  factorStatus: () => http.get('/factors/status').then(r => r.data),
  factorDashboard: (params = {}) => http.get('/factors/dashboard', { params }).then(r => r.data),
  factorDetail: (params = {}) => http.get('/factors/detail', { params }).then(r => r.data),
  factorRefresh: (full = false) => http.get('/factors/refresh', { params: full ? { full: true } : {} }).then(r => r.data),
}
