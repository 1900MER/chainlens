import React from 'react'

export const color = v => (v == null ? '' : v > 0 ? 'up' : v < 0 ? 'down' : '')
export const pct = v => (v == null ? '—' : (v > 0 ? '+' : '') + Number(v).toFixed(2) + '%')
export const num = (v, d = 2) => (v == null ? '—' : Number(v).toFixed(d))

export const WINDOWS = [['1d', '今日'], ['5d', '5日'], ['10d', '10日'], ['15d', '15日'], ['30d', '30日'], ['60d', '60日']]
export const WIN_LABEL = { '1d': '今日', '5d': '5日', '10d': '10日', '15d': '15日', '30d': '30日', '60d': '60日', compare: '跨窗对比' }
export const WIN_NUM = { '5d': '5', '10d': '10', '15d': '15', '30d': '30', '60d': '60' }
export const RET_COLS = [['ret_5d', '5日累计'], ['ret_10d', '10日累计'], ['ret_15d', '15日累计'], ['ret_30d', '30日累计'], ['ret_60d', '60日累计']]

export const RES_OPTS = [
  ['all', '全部（不按共振筛选）'], ['res_up', '双窗同涨(趋势共振)'], ['res_rebound', '短涨长跌(超跌反弹)'],
  ['res_pullback', '短跌长涨(回调蓄势)'], ['res_down', '双窗同跌(双弱)'],
]
export const RES_CLS = { res_up: 'ms-res-up', res_rebound: 'ms-res-rebound', res_pullback: 'ms-res-pullback', res_down: 'ms-res-down' }

export const CW_STAGE_OPTS = [
  ['all', '全部跨窗结构'],
  ['accel_up', '加速上行(短涨速快)'],
  ['bull_cont', '多头延续(长短同涨)'],
  ['short_reb', '短线反弹(短涨长跌)'],
  ['bull_pull', '多头回调(短跌长涨)'],
  ['bear', '空头排列(长短同跌)'],
  ['mixed', '震荡分化'],
]
export const CW_STAGE_CLS = {
  accel_up: 'cw-st-accel', bull_cont: 'cw-st-bull', short_reb: 'cw-st-reb',
  bull_pull: 'cw-st-pull', bear: 'cw-st-bear', mixed: 'cw-st-mixed', insufficient: 'cw-st-mixed',
}
const STAGE_DESC = {
  accel_up: '5/30/60日同涨，且5/10日折算日均涨速高于30/60日，涨势在加快',
  bull_cont: '5/30/60日同涨，短长涨速未明显加速，趋势平稳延续',
  short_reb: '5日收涨但30日或60日下跌：中长线仍弱、短线先走强，常对应超跌修复',
  bull_pull: '5日收跌但30/60日均收涨：中长线趋势向上中的短期回调',
  bear: '5/30/60日均收跌：短中长期方向一致向下',
  mixed: '各窗口涨跌方向交错，尚未形成一致的多头或空头结构',
}
const STAGE_CARDS = [
  ['accel_up', '加速上行', '5/30/60涨 · 短涨速更快'],
  ['bull_cont', '多头延续', '5/30/60同涨 · 节奏平稳'],
  ['short_reb', '短线反弹', '5日涨 · 30或60日跌'],
  ['bull_pull', '多头回调', '5日跌 · 30/60日涨'],
  ['bear', '空头排列', '5/30/60日同跌'],
  ['mixed', '震荡分化', '方向交错 · 未形成共振'],
]

export function fmtMetric(v, kind, decimals = 2) {
  if (v == null) return '—'
  if (kind === 'pct') return (v > 0 ? '+' : '') + Number(v).toFixed(decimals ?? 2) + '%'
  if (kind === 'plain_pct') return Number(v).toFixed(decimals ?? 2) + '%'
  if (kind === 'ratio') return Number(v).toFixed(2) + '倍'
  if (kind === 'amt') return Number(v).toFixed(2)
  return Number(v).toFixed(decimals ?? 2)
}

export function retTip(r) {
  return `区间涨幅：5日 ${pct(r.ret_5d)} · 10日 ${pct(r.ret_10d)} · 15日 ${pct(r.ret_15d)} · 30日 ${pct(r.ret_30d)} · 60日 ${pct(r.ret_60d)}`
}

export function ResonancePairSelect({ shortWin, longWin, resonance, onChange, onPairChange }) {
  const opts = [[5, '5日'], [10, '10日'], [15, '15日'], [30, '30日'], [60, '60日']]
  return (
    <div className="res-pair-wrap" title={`双窗共振筛选：比较${shortWin}日与${longWin}日累计涨跌方向。改这两个窗口会更新表格「共振」列标签；选右侧条件后才会过滤股票（不会切换主榜单的时间窗口）。`}>
      <span className="ms-mb-label" style={{ marginRight: 2 }}>双窗共振：</span>
      <select className="ew-select res-pair-sel" value={shortWin} onChange={e => onPairChange(Number(e.target.value), longWin)} title="短窗窗口（只决定共振口径，不改变主榜单窗口）">
        {opts.map(([v, l]) => <option key={v} value={v} disabled={v === longWin}>{l}</option>)}
      </select>
      <span className="res-pair-sep">×</span>
      <select className="ew-select res-pair-sel" value={longWin} onChange={e => onPairChange(shortWin, Number(e.target.value))} title="长窗窗口（只决定共振口径，不改变主榜单窗口）">
        {opts.map(([v, l]) => <option key={v} value={v} disabled={v === shortWin}>{l}</option>)}
      </select>
      <select className="ew-select ms-res-sel" value={resonance} onChange={e => onChange(e.target.value)} title="选「全部」时只更新表格共振标签、不筛股票；选具体方向后立即按这两个窗口筛选">
        {RES_OPTS.map(([k, label]) => <option key={k} value={k}>{label}</option>)}
      </select>
    </div>
  )
}

// 五个时间窗口的横向统计对比表（当前筛选范围内）
export function WindowStatsBar({ stats, activeWindow, onSelect, isCompare }) {
  if (!stats || !stats.length) return null
  return (
    <div className="wcs-box">
      <div className="wcs-head">
        <div className="wcs-title">五窗口整体温度对照 <span className="wcs-sub">当前筛选范围内 · 5日=1周、10日=2周、15日=3周、30日≈1.5月、60日≈3月 · {isCompare ? '点击某一行设为下方「参考排序窗口」' : '点击行切换窗口'}</span></div>
        <div className="wcs-hint">日均涨速已按窗口长度折算，短窗与长窗可直接比快慢</div>
      </div>
      <div className="wcs-scroll">
        <table className="wcs-table">
          <thead>
            <tr>
              <th>时间窗口</th>
              <th>平均涨幅</th>
              <th>涨幅中位数</th>
              <th>日均涨速</th>
              <th>上涨占比</th>
              <th title="区间内跑赢沪深300指数的成分标的占比">跑赢沪深300</th>
              <th title="窗口内日涨跌幅标准差的中位数">中位波动率</th>
              <th title="窗口内最大回撤深度的中位数">中位回撤</th>
              <th title="符合「趋势延续/近期稳步走强」的标的数量">稳步上涨</th>
              <th title="左侧为「脉冲爆发」数量；右侧为「脉冲+平地起爆+加速急涨」合计">脉冲 / 异动</th>
            </tr>
          </thead>
          <tbody>
            {stats.map(s => {
              const on = activeWindow === s.window
              return (
                <tr key={s.window} className={on ? 'wcs-on' : ''} onClick={() => onSelect(s.window)} title={isCompare ? `点击设为参考排序窗口：${s.label}（${s.sub}）` : `切换到${s.label}（${s.sub}）单窗口横截面`}>
                  <td className="wcs-win"><b>{s.label}</b><span>{s.sub}</span></td>
                  <td className={color(s.avg)}>{pct(s.avg)}</td>
                  <td className={color(s.median)}>{pct(s.median)}</td>
                  <td className={color(s.daily_pace)}>{s.daily_pace == null ? '—' : (s.daily_pace > 0 ? '+' : '') + s.daily_pace.toFixed(2) + '%/日'}</td>
                  <td>
                    <b className={color(s.up_ratio != null ? s.up_ratio - 50 : null)}>{s.up_ratio != null ? s.up_ratio.toFixed(1) + '%' : '—'}</b>
                    <small className="wcs-mini">涨{s.up} 跌{s.down}</small>
                  </td>
                  <td>{s.beat_idx != null ? s.beat_idx.toFixed(1) + '%' : '—'}</td>
                  <td>{s.vol_med != null ? s.vol_med.toFixed(2) + '%' : '—'}</td>
                  <td>{s.mdd_med != null ? s.mdd_med.toFixed(2) + '%' : '—'}</td>
                  <td><b className="wcs-steady-n">{s.steady_n}</b></td>
                  <td><b className={s.pulse_n > 0 ? 'up' : ''}>{s.pulse_n}</b><small className="wcs-mini">/ {s.risk_n}</small></td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </div>
  )
}

// 跨窗口模式的指标选择器：全部用分组按钮卡片展示（与单窗口对齐），只选一个指标跨 5 个时间窗口比
export function CompactMetricPicker({ mdefs, curMetric, onPick }) {
  const active = mdefs.find(m => m.key === curMetric) || mdefs[0] || {}
  const groups = [
    ['base', '基础指标'],
    ['robust', '抗极值·稳健'],
    ['path', '路径与资金质量'],
    ['rel', '相对强弱与综合'],
    ['quality', '趋势质量·防脉冲'],
  ]
  return (
    <div className="ms-metric-box cw-metric-box">
      {groups.map(([g, label], gi) => (
        <div key={g} className={`ms-metric-bar ${gi > 0 ? 'ms-mb-quality' : ''}`}>
          <span className="ms-mb-label ms-mb-label-fixed">{label}：</span>
          {mdefs.filter(m => m.group === g).map(m => (
            <button key={m.key} className={curMetric === m.key ? 'on' : ''} onClick={() => onPick(m.key)} title={m.desc}>
              {m.short}
            </button>
          ))}
        </div>
      ))}
      <div className="ms-metric-desc">
        <b>{active.label}{active.unit ? `（${active.unit}）` : ''}</b>：{active.desc || ''}
      </div>
    </div>
  )
}

// 跨窗口横向对比视图（同一只标的在 5/10/15/30/60 五个窗口并排比较）
export function CrossWindowSection({
  data, mdefs, curMetric, cmpView, onCmpView, refWindow, onRefWindow,
  cwStage, onStageChange, sort, order, onColClick, loading,
  isEtf, onRowClick, onAction, onPageGo, pageSize = 50,
}) {
  const activeMdef = mdefs.find(m => m.key === curMetric) || mdefs[0]
  const cwSummary = data?.cw_summary || {}
  const counts = cwSummary.counts || {}
  const effSort = sort || ('cw_' + WIN_NUM[refWindow])
  const cs = data?.rows || []

  const pageNums = []
  if (data) {
    const start = Math.max(1, Math.min(data.page - 2, data.pages - 4))
    const end = Math.min(data.pages, start + 4)
    for (let i = start; i <= end; i++) pageNums.push(i)
  }

  return (
    <>
      <div className="cw-ctrl-bar">
        <div className="cw-ctrl-left">
          <span className="ms-mb-label">单元格显示：</span>
          <div className="cw-seg">
            <button className={cmpView === 'raw' ? 'on' : ''} onClick={() => onCmpView('raw')} title="单元格大字显示原始指标值，下方小字 P 为该窗口横截面分位；列头排序按原始值">原始数值</button>
            <button className={cmpView === 'pct' ? 'on' : ''} onClick={() => onCmpView('pct')} title="单元格大字显示该指标在各窗口内的横截面分位(0-100，越高值越大)，下方小字为原始值；列头排序按分位">横截面分位</button>
          </div>
          <span className="cw-sep">|</span>
          <span className="ms-mb-label">参考排序窗口</span>
          <select className="ew-select" value={refWindow} onChange={e => onRefWindow(e.target.value)} title="未手动点列头排序时按此窗口排序，同时决定性质标签与性质过滤的口径">
            {['5d', '10d', '15d', '30d', '60d'].map(w => <option key={w} value={w}>{WIN_LABEL[w]}</option>)}
          </select>
          <span className="cw-ctrl-tip">点任意窗口列头可直接按该窗口排序</span>
        </div>
        <div className="cw-ctrl-right">
          <b>{activeMdef.short}</b> · 五列依次看 5→60日变化，底部横条为该指标分位高低
        </div>
      </div>

      <div className="cw-stage-strip">
        <span className="ms-mb-label">结构快筛：</span>
        {STAGE_CARDS.map(([k, label, desc]) => (
          <button key={k} className={`cw-stage-chip ${cwStage === k ? 'on' : ''}`} onClick={() => onStageChange(cwStage === k ? 'all' : k)} title={`${STAGE_DESC[k]} · 点击${cwStage === k ? '取消筛选' : '只看这一类'}`}>
            <span>{label}{cwStage === k && ' ✕'}</span>
            <b className={CW_STAGE_CLS[k]}>{counts[k] || 0}</b>
          </button>
        ))}
        <span className="cw-strip-meta">五窗齐涨 <b className="up">{cwSummary.all_up_n || 0}</b> · 平均加速度 <b className={color(cwSummary.accel_avg)}>{cwSummary.accel_avg == null ? '—' : (cwSummary.accel_avg > 0 ? '+' : '') + cwSummary.accel_avg + '%/日'}</b></span>
      </div>

      <div className="ms-table-head">
        <span>跨窗口横向明细 <b>{data?.filtered_total ?? 0}</b> 只 <span className="cw-head-sub">当前对比指标：{activeMdef.label} · 排序口径：{cmpView === 'pct' ? '各窗口横截面分位' : '原始指标值'}</span></span>
        <span className="ms-sort-tip">点击窗口列头按该窗口{cmpView === 'pct' ? '分位' : '数值'}排序 · 悬停单元格看性质标签 · {loading && <em className="ms-mini-load">刷新中…</em>}</span>
      </div>
      <div className="ms-table-wrap">
        <table className="ms-table cw-table">
          <thead>
            <tr>
              <th className="ms-c-idx">#</th>
              <th className="ms-c-name">{isEtf ? 'ETF' : '股票'}</th>
              <th onClick={() => onColClick('price')} className={effSort === 'price' ? 'sorted' : ''}>最新价{arrow(effSort, 'price', order)}</th>
              <th onClick={() => onColClick('change')} className={effSort === 'change' ? 'sorted' : ''}>今日{arrow(effSort, 'change', order)}</th>
              {windowArr().map(([ns, label, sub]) => {
                const k = 'cw_' + ns
                return (
                  <th key={k} onClick={() => onColClick(k)} className={effSort === k ? 'sorted win-col' : 'cw-win-th'}
                      title={`${label}（${sub}）· ${activeMdef.label}：点击按该窗口${cmpView === 'pct' ? '横截面分位' : '原始值'}排序`}>
                    {label}<small className="cw-th-sub">{sub}</small>{arrow(effSort, k, order)}
                  </th>
                )
              })}
              <th onClick={() => onColClick('pos_win_n')} className={effSort === 'pos_win_n' ? 'sorted' : ''} title="5个窗口中区间收涨的数量">上涨窗口{arrow(effSort, 'pos_win_n', order)}</th>
              <th onClick={() => onColClick('mom_accel')} className={effSort === 'mom_accel' ? 'sorted' : ''} title="动量加速度＝短窗(5/10日)日均对数涨速均值 − 长窗(30/60日)日均对数涨速均值。正值代表近期涨速相对前1~3个月加快，负值代表涨速放缓。">动量加速度{arrow(effSort, 'mom_accel', order)}</th>
              <th className="nosort-th" style={{ cursor: 'default' }} title="由 5日、30日、60日方向与短长涨速共同判定的跨窗口阶段">跨窗结构</th>
              <th className="ms-c-go" style={{ cursor: 'default' }}>操作</th>
            </tr>
          </thead>
          <tbody>
            {cs.map((r, i) => (
              <tr key={r.code} className="ms-tr" onClick={() => onRowClick(r)}>
                <td className="ms-td-idx">{(data.page - 1) * data.page_size + i + 1}</td>
                <td className="ms-td-name">
                  <span className="ms-nm">{r.name}</span>
                  <span className="ms-cd">{isEtf ? r.code : r.key}</span>
                  {isEtf && <span className="ms-tag">{r.theme || r.category}</span>}
                  {!isEtf && mktShort(r.market) && <span className="ms-tag">{mktShort(r.market)}</span>}
                  {r.trend_label && <span className={`ms-tg-badge ${TAG_CLS[r.trend_tag] || ''}`} title={`参考窗口(${refWindow.replace('d', '')}日)·${r.trend_label}：${r.trend_note}`}>{r.trend_label}</span>}
                </td>
                <td>{num(r.price, isEtf ? (r.price >= 100 ? 2 : 3) : 2)}</td>
                <td className={color(r.change)}>{pct(r.change)}</td>
                {windowArr().map(([ns]) => {
                  const raw = r.cw_val?.[ns]
                  const p = r.cw_pct?.[ns]
                  const main = cmpView === 'pct' ? (p == null ? '—' : Number(p).toFixed(0)) : fmtMetric(raw, activeMdef.kind, activeMdef.decimals)
                  const mainCls = cmpView === 'pct'
                    ? (p == null ? '' : p >= 70 ? 'cw-p-high' : p <= 30 ? 'cw-p-low' : '')
                    : (activeMdef.kind === 'pct' ? color(raw) : '')
                  const subTxt = cmpView === 'pct' ? fmtMetric(raw, activeMdef.kind, activeMdef.decimals) : (p == null ? '' : 'P' + Number(p).toFixed(0))
                  return (
                    <td key={ns} className={`cw-cell ${effSort === 'cw_' + ns ? 'td-sorted' : ''} ${mainCls}`}
                        title={`${ns}日 ${activeMdef.label}：${fmtMetric(raw, activeMdef.kind, activeMdef.decimals)} · 横截面分位 ${p != null ? Number(p).toFixed(1) : '—'}${r._wm ? '' : ''}`}>
                      <div className="cw-cell-main">{main}</div>
                      {subTxt && <div className="cw-cell-sub">{subTxt}</div>}
                      <div className="cw-bar-track" aria-hidden="true">
                        <i className={p != null && p >= 50 ? 'bar-strong' : 'bar-weak'} style={{ width: `${p != null ? Math.max(3, Math.min(100, Number(p))) : 0}%` }} />
                      </div>
                    </td>
                  )
                })}
                <td title={`5个窗口中有 ${r.pos_win_n} 个收涨`}><b>{r.pos_win_n}</b><span className="cw-muted">/{r.valid_win_n || 5}</span></td>
                <td className={color(r.mom_accel)} title={`短长日均涨速差 ${r.mom_accel == null ? '—' : (r.mom_accel > 0 ? '+' : '') + r.mom_accel + '%/日'}`}>
                  {r.mom_accel == null ? '—' : (r.mom_accel > 0 ? '+' : '') + Number(r.mom_accel).toFixed(3)}<small className="cw-unit">/日</small>
                </td>
                <td onClick={e => { e.stopPropagation(); onStageChange(cwStage === r.cw_stage ? 'all' : r.cw_stage) }} title={`${STAGE_DESC[r.cw_stage] || ''}\n${retTip(r)}\n点击筛选「${r.cw_stage_label}」`}>
                  <span className={`cw-stage-pill ${CW_STAGE_CLS[r.cw_stage] || ''}`}>{r.cw_stage_label || '—'}</span>
                </td>
                <td className="ms-td-go" onClick={e => { e.stopPropagation(); onAction(r) }}>
                  <button className="ms-quant-btn">精细</button>
                </td>
              </tr>
            ))}
            {!cs.length && <tr><td colSpan={14} className="ms-td-empty">没有符合条件的标的，试试切换跨窗结构或放宽过滤条件</td></tr>}
          </tbody>
        </table>
      </div>

      {data && (
        <div className="ms-pager">
          <span className="ms-pg-info">第 {data.page} / {data.pages} 页 · 每页 {data.page_size || pageSize} 只</span>
          <div className="ms-pg-btns">
            <button disabled={data.page <= 1} onClick={() => onPageGo(1)}>«</button>
            <button disabled={data.page <= 1} onClick={() => onPageGo(Math.max(1, data.page - 1))}>上一页</button>
            {pageNums.map(n => <button key={n} className={n === data.page ? 'on' : ''} onClick={() => onPageGo(n)}>{n}</button>)}
            <button disabled={data.page >= data.pages} onClick={() => onPageGo(Math.min(data.pages, data.page + 1))}>下一页</button>
            <button disabled={data.page >= data.pages} onClick={() => onPageGo(data.pages)}>»</button>
          </div>
        </div>
      )}

      <details className="cw-help-details">
        <summary>跨窗结构定义与看法说明（点击展开）</summary>
        <div className="cw-help-body">
          <p><b>怎么看：</b>每一行是一只标的在同一个指标上的 5 个时间窗口表现。五列连起来看：如果 5日、10日分位明显高于 30日、60日，说明是最近才加速走强（可能是新趋势启动，也可能是消息脉冲，结合名称旁性质标签判断）；如果五个窗口分位都高且性质标签为「稳步」，说明中长期趋势扎实。</p>
          <div className="cw-help-grid">
            {STAGE_CARDS.map(([k, label, desc]) => (
              <div key={k}><b className={CW_STAGE_CLS[k]}>{label}</b>：{desc} —— {STAGE_DESC[k]}</div>
            ))}
          </div>
        </div>
      </details>
    </>
  )
}

// 内部小工具
function windowArr() {
  return [['5', '5日', '1周'], ['10', '10日', '2周'], ['15', '15日', '3周'], ['30', '30日', '1.5月'], ['60', '60日', '3月']]
}
function arrow(effSort, k, order) {
  return effSort === k ? <span className="ms-arrow">{order === 'desc' ? ' ▼' : ' ▲'}</span> : null
}
function mktShort(m) {
  return m === '科创板' ? '科创' : m === '创业板' ? '创业' : m === '北交所' ? '北交' : ''
}
function topTitle(dir, data, refWindow, mdef, word) {
  const idx = dir === 'up' ? 0 : 1
  const lbl = data?.rank_labels?.[idx] || word
  return `参考窗 ${WIN_LABEL[refWindow]}·${mdef.short}·${lbl} TOP 20`
}
const TAG_CLS = { steady_trend: 'tg-steady', steady_recent: 'tg-steady2', pulse: 'tg-pulse', breakout: 'tg-breakout', surge: 'tg-surge', rebound: 'tg-rebound' }

export function ColResCell(r) {
  return r.res_label ? <span className={`ms-res-pill ${RES_CLS[r.resonance] || ''}`}>{r.res_label}</span> : '—'
}
export function ColStageCell(r) {
  return r.cw_stage_label
    ? <span className={`cw-stage-pill ${CW_STAGE_CLS[r.cw_stage] || ''}`} title={`${STAGE_DESC[r.cw_stage] || ''}\n${retTip(r)}`}>{r.cw_stage_label}</span>
    : '—'
}
