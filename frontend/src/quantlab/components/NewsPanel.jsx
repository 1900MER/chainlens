import React, { useEffect, useState } from 'react'
import { api } from '../api'

const DIR = {
  bull: { cls: 'bull', label: '利好' },
  bear: { cls: 'bear', label: '利空' },
  neutral: { cls: 'neutral', label: '中性' },
}

export default function NewsPanel({ symbol, onToast }) {
  const [news, setNews] = useState(null)
  const [loading, setLoading] = useState(true)
  const [newsFilter, setNewsFilter] = useState('all')

  useEffect(() => {
    setLoading(true); setNews(null); setNewsFilter('all')
    api.newsStock(symbol)
      .then(n => setNews(n))
      .catch(e => onToast?.('消息面加载失败: ' + e.message))
      .finally(() => setLoading(false))
  }, [symbol])

  if (loading) return <div className="panel-content"><div className="empty-hint">正在加载 {symbol} 的消息面数据…</div></div>

  const notices = news?.notices || []
  const shown = newsFilter === 'all' ? notices : notices.filter(n => n.direction === newsFilter)

  return (
    <div className="panel-content fund-panel">
      <div className="control-row">
        <span className="ifind-title">✦ {news?.name || symbol} · 消息面</span>
        <span className="api-badge">同花顺 Fuyao</span>
        {news?.updated && <span className="snapshot">更新 {news.updated}</span>}
      </div>

      <div className="news-mood-bar">
        <span className="nm-label">消息面情绪</span>
        <span className="nm-mood">{news?.mood || '—'}</span>
        <span className="nm-stat bull">利好 {news?.stat?.bull || 0}</span>
        <span className="nm-stat bear">利空 {news?.stat?.bear || 0}</span>
        <span className="nm-stat neutral">中性 {news?.stat?.neutral || 0}</span>
      </div>
      <div className="news-filter-row">
        {[['all', '全部'], ['bull', '利好'], ['bear', '利空'], ['neutral', '中性']].map(([k, label]) => (
          <button key={k} className={newsFilter === k ? 'on' : ''} onClick={() => setNewsFilter(k)}>{label}</button>
        ))}
      </div>

      <div className="news-sec-head">公司公告 · 逐条解读 <span className="fund-sub">共 {notices.length} 条，按日期倒序</span></div>
      <div className="news-list2">
        {shown.length === 0 && <div className="empty-hint" style={{ height: 120 }}>该分类暂无公告</div>}
        {shown.map((n, i) => {
          const d = DIR[n.direction] || DIR.neutral
          return (
            <div className={'news-card ' + d.cls} key={n.seq || i}>
              <div className="nc-head">
                <span className={'nc-badge ' + d.cls}>{d.label}</span>
                <span className="nc-cat">{n.category}</span>
                <span className="nc-strength">影响:{n.strength === 'high' ? '高' : n.strength === 'mid' ? '中' : '低'}</span>
                <span className="nc-date">{n.date}</span>
              </div>
              <div className="nc-title">{n.title}
                {n.url && <a href={n.url} target="_blank" rel="noreferrer" className="nc-link" title="查看公告原文">↗</a>}
              </div>
              <div className="nc-interp">{n.interpretation}</div>
            </div>
          )
        })}
      </div>

      {/* 个股异动 */}
      {(news?.anomalies || []).length > 0 && (
        <>
          <div className="news-sec-head">个股异动原因</div>
          <div className="news-list2">
            {news.anomalies.map((a, i) => (
              <div className="news-card neutral" key={i}>
                <div className="nc-head"><span className="nc-cat">{a.tag_name || '异动'}</span><span className="nc-date">{a.date || a.time || ''}</span></div>
                <div className="nc-title">{a.stock_name || news?.name}</div>
                <div className="nc-interp">{a.analysis_content || a.reason || a.content || '—'}</div>
              </div>
            ))}
          </div>
        </>
      )}

      {/* 市场快讯（背景参考） */}
      {(news?.flash || []).length > 0 && (
        <>
          <div className="news-sec-head">市场快讯 <span className="fund-sub">全局资讯，供背景参考</span></div>
          <div className="flash-list">
            {news.flash.map((f, i) => (
              <div className="flash-item" key={i}>
                <span className="fi-time">{f.publish_time}</span>
                <span className="fi-title">{f.title}</span>
                <span className="fi-src">{f.source}</span>
              </div>
            ))}
          </div>
        </>
      )}

      <div className="foot-note">数据源：同花顺官方 Fuyao（公告 / 异动 / 快讯）。利好利空为依据标题与类型的规则化研判，仅作研究参考，存在多解，不构成投资建议。公告详情以原文为准（可点 ↗ 查看）。</div>
    </div>
  )
}
