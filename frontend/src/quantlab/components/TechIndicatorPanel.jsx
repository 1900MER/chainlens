import React, { useEffect, useState, useMemo } from 'react'
import ReactECharts from 'echarts-for-react'
import { api } from '../api'
import { useViewport } from '../useViewport'

// 17 项技术指标，按「趋势 / 动量 / 量能」三类分组展示
const IND_GROUPS = [
  { group: '趋势', items: [
    ['macd', 'MACD'], ['boll', 'BOLL'], ['expma', 'EXPMA'], ['sar', 'SAR'],
    ['dmi', 'DMI'], ['trix', 'TRIX'], ['dma', 'DMA'],
  ] },
  { group: '动量', items: [
    ['rsi', 'RSI'], ['kdj', 'KDJ'], ['cci', 'CCI'], ['wr', 'W%R'],
    ['roc', 'ROC'], ['mtm', 'MTM'], ['bias', 'BIAS'],
  ] },
  { group: '量能', items: [
    ['obv', 'OBV'], ['vr', 'VR'], ['emv', 'EMV'],
  ] },
]
const IND_OPTIONS = IND_GROUPS.flatMap(g => g.items)

// 每个指标的一句话读法（显示在图下方，帮助理解）
const IND_DESC = {
  macd: 'DIF 上穿 DEA 为金叉、下穿为死叉；红柱放大代表多头动能增强，绿柱放大代表空头动能增强。',
  boll: '股价沿上轨运行为强势、沿下轨为弱势；布林带开口明显收窄常预示即将变盘。',
  expma: 'EXPMA12（快线）上穿 EXPMA50（慢线）为中期转多信号，反之转空；快线在慢线上方运行代表中期强势。',
  sar: 'SAR 位于价格下方为多头区间；价格跌破 SAR、SAR 翻到价格上方为止盈 / 转空信号，反向同理。',
  dmi: '+DI 高于 -DI 为多方占优；ADX>25 说明趋势明确（不管涨跌），ADX<20 多为震荡。',
  trix: 'TRIX 三重平滑过滤短期噪音：上穿 0 轴为中期多头、下穿为中期空头；TRIX 上穿 TRMA 为金叉。',
  dma: 'DDD（MA10-MA50）上穿 AMA 为金叉；两线位于 0 轴上方代表中期均线多头排列。',
  rsi: 'RSI>70 为超买、<30 为超卖；50 是多空分界线，强势行情中 RSI 可长期高位钝化。',
  kdj: 'K 线上穿 D 线为金叉、下穿为死叉；J>100 超买、J<0 超卖，适合震荡市短线节奏。',
  cci: 'CCI>+100 进入超买强势区、<-100 进入超卖弱势区；突破 ±100 常伴随趋势加速。',
  wr: 'W%R<20 超买、>80 超卖（与 RSI 反向解读）；在区间内反复穿越代表震荡。',
  roc: 'ROC 上穿 0 轴代表较 12 日前上涨加速；价格创新高而 ROC 走低为顶背离，需警惕。',
  mtm: 'MTM = 今收 - 12 日前收；上穿 MTMMA 为短线转强，0 轴上方代表价格高于 12 日前。',
  bias: 'BIAS 为价格相对均线的偏离度：正乖离过大防回踩均线，负乖离过大看技术反弹。',
  obv: 'OBV 能量潮累积多空成交量：OBV 创新高而价格未新高，常提示资金先行流入；跌破 MAOBV 为量能转弱。',
  vr: 'VR 为 N 日上涨量 / 下跌量：>160 交投偏热、<70 偏冷；低位 VR 上行配合价升更可靠。',
  emv: 'EMV 衡量量价配合的难易程度：上穿 0 轴为转强、下穿为转弱；EMV 上穿 EMVA 为金叉。',
}

// 指标全称与用途：先说明“是干什么的”，再用 IND_DESC 解释“怎么看”
const IND_INFO = {
  macd: ['指数平滑异同移动平均线', '用快慢指数均线的差值判断趋势方向和多空动能，适合观察趋势启动、延续与减弱。'],
  boll: ['布林带', '用均线和波动标准差画出价格的动态运行区间，用来判断强弱位置、支撑压力和波动是否即将放大。'],
  expma: ['指数平滑移动平均线', '对近期价格赋予更高权重，用快慢两条均线判断中期趋势方向，并观察趋势中的动态支撑和压力。'],
  sar: ['抛物线转向指标', '用跟随价格的止损点判断多空区间，主要用来跟踪趋势、设置移动止盈止损和提示趋势可能反转。'],
  dmi: ['趋向指标', '分别衡量多方、空方和趋势强度；+DI 与 -DI 看谁占优，ADX 判断当前是否有明确趋势。'],
  trix: ['三重指数平滑移动平均线', '通过三重平滑过滤短期价格波动，用来观察中期趋势方向和较早出现的趋势拐点。'],
  dma: ['平行线差指标', '比较短期与中期平均成本的差值，用来判断中期多空趋势，并用差值与其均线寻找交叉信号。'],
  rsi: ['相对强弱指标', '比较一段时间内上涨与下跌的力度，用来判断多空强弱、超买超卖以及价格与动能的背离。'],
  kdj: ['随机指标', '比较当前价格在近期高低区间中的位置，用来捕捉短线超买超卖和拐点，更适用于震荡行情。'],
  cci: ['顺势指标', '衡量价格偏离统计均值的程度，用来识别异常强势或弱势，以及趋势是否正在加速。'],
  wr: ['威廉指标', '从近期最高价与收盘价的关系衡量买卖压力，用来判断短线超买超卖和震荡区间中的反转机会。'],
  roc: ['变动率指标', '衡量当前价格相对若干日前价格的涨跌幅，用来观察上涨或下跌速度是否加快，并辅助识别背离。'],
  mtm: ['动量指标', '直接比较当前与过去的价格差，用来衡量价格运动的速度和力度，判断短期动能是增强还是衰减。'],
  bias: ['乖离率', '衡量价格偏离均线的百分比，用来判断短期涨跌是否过度，以及价格回归均线的可能。'],
  obv: ['能量潮', '按价格涨跌对成交量进行累加，用来观察资金量能的累积方向，并验证价格趋势是否有成交量支持。'],
  vr: ['成交量变异率', '比较上涨日、下跌日和平盘日的成交量，用来衡量市场买卖活跃度和资金情绪冷热。'],
  emv: ['简易波动指标', '结合价格移动距离与成交量，衡量推动价格上涨或下跌是否费力，用来判断量价配合程度。'],
}

// 取指标序列转成图线。ohlc 在响应顶层（data.ohlc），不在 series 里
function buildSeries(key, s, ohlc) {
  switch (key) {
    case 'rsi': return [
      { name: 'RSI14', data: s.rsi, color: '#c25e00' },
      { name: '超买70', data: s.rsi.map(() => 70), color: '#d70015', dash: true },
      { name: '超卖30', data: s.rsi.map(() => 30), color: '#1a7f37', dash: true },
    ]
    case 'kdj': return [
      { name: 'K', data: s.kdj.k, color: '#c25e00' },
      { name: 'D', data: s.kdj.d, color: '#8944ab' },
      { name: 'J', data: s.kdj.j, color: '#0071e3' },
    ]
    case 'cci': return [
      { name: 'CCI14', data: s.cci, color: '#c25e00' },
      { name: '+100', data: s.cci.map(() => 100), color: '#d70015', dash: true },
      { name: '-100', data: s.cci.map(() => -100), color: '#1a7f37', dash: true },
    ]
    case 'wr': return [
      { name: 'W%R10', data: s.wr, color: '#8944ab' },
      { name: '超买20', data: s.wr.map(() => 20), color: '#d70015', dash: true },
      { name: '超卖80', data: s.wr.map(() => 80), color: '#1a7f37', dash: true },
    ]
    case 'macd': return [
      { name: 'DIF', data: s.macd.dif, color: '#c25e00' },
      { name: 'DEA', data: s.macd.dea, color: '#8944ab' },
      { name: 'MACD柱', data: s.macd.macd, color: '#94661b', bar: true },
    ]
    case 'boll': return [
      { name: '上轨', data: s.boll.upper, color: '#d70015' },
      { name: '中轨', data: s.boll.mid, color: '#c25e00' },
      { name: '下轨', data: s.boll.lower, color: '#1a7f37' },
      { name: '收盘价', data: (ohlc || []).map(o => o[1]), color: '#94661b', width: 2 },
    ]
    case 'expma': return [
      { name: 'EXPMA12', data: s.expma.fast, color: '#c25e00' },
      { name: 'EXPMA50', data: s.expma.slow, color: '#0071e3' },
      { name: '收盘价', data: (ohlc || []).map(o => o[1]), color: '#94661b', width: 2 },
    ]
    case 'sar': return [
      { name: 'SAR', data: s.sar, color: '#8944ab', width: 2 },
      { name: '收盘价', data: (ohlc || []).map(o => o[1]), color: '#94661b', width: 2 },
    ]
    case 'dmi': return [
      { name: '+DI', data: s.dmi.pdi, color: '#d70015' },
      { name: '-DI', data: s.dmi.mdi, color: '#1a7f37' },
      { name: 'ADX', data: s.dmi.adx, color: '#c25e00', width: 2 },
    ]
    case 'trix': return [
      { name: 'TRIX12', data: s.trix.trix, color: '#c25e00' },
      { name: 'TRMA20', data: s.trix.trma, color: '#0071e3' },
      { name: '0轴', data: s.trix.trix.map(() => 0), color: '#8a8178', dash: true },
    ]
    case 'dma': return [
      { name: 'DDD(10-50)', data: s.dma.ddd, color: '#c25e00' },
      { name: 'AMA10', data: s.dma.ama, color: '#0071e3' },
      { name: '0轴', data: s.dma.ddd.map(() => 0), color: '#8a8178', dash: true },
    ]
    case 'roc': return [
      { name: 'ROC12', data: s.roc.roc, color: '#c25e00' },
      { name: 'MAROC6', data: s.roc.maroc, color: '#8944ab' },
      { name: '0轴', data: s.roc.roc.map(() => 0), color: '#8a8178', dash: true },
    ]
    case 'mtm': return [
      { name: 'MTM12', data: s.mtm.mtm, color: '#c25e00' },
      { name: 'MTMMA6', data: s.mtm.mtmma, color: '#0071e3' },
      { name: '0轴', data: s.mtm.mtm.map(() => 0), color: '#8a8178', dash: true },
    ]
    case 'bias': return [
      { name: 'BIAS6', data: s.bias, color: '#c25e00' },
      { name: 'BIAS12', data: s.bias12, color: '#0071e3' },
      { name: 'BIAS24', data: s.bias24, color: '#8944ab' },
    ]
    case 'obv': return [
      { name: 'OBV', data: s.obv, color: '#c25e00' },
      { name: 'MAOBV30', data: s.obv_ma, color: '#0071e3' },
    ]
    case 'vr': return [
      { name: 'VR26', data: s.vr, color: '#c25e00', width: 2 },
      { name: '偏热160', data: s.vr.map(() => 160), color: '#d70015', dash: true },
      { name: '偏冷70', data: s.vr.map(() => 70), color: '#1a7f37', dash: true },
    ]
    case 'emv': return [
      { name: 'EMV14', data: s.emv.emv, color: '#c25e00' },
      { name: 'EMVA9', data: s.emv.emva, color: '#0071e3' },
      { name: '0轴', data: s.emv.emv.map(() => 0), color: '#8a8178', dash: true },
    ]
    default: return []
  }
}

export default function TechIndicatorPanel({ symbol }) {
  const { mobile } = useViewport()
  const [data, setData] = useState(null)
  const [indKey, setIndKey] = useState('rsi')
  const [openDim, setOpenDim] = useState(0)
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    setLoading(true)
    api.getTech(symbol, 120).then(d => { setData(d); setLoading(false); setOpenDim(0) }).catch(() => setLoading(false))
  }, [symbol])

  const option = useMemo(() => {
    if (!data) return {}
    const s = data.series
    const lines = buildSeries(indKey, s, data.ohlc)
    const axisBase = { axisLine: { lineStyle: { color: '#d6ccba' } }, axisLabel: { color: '#8a8178', fontSize: mobile ? 11.5 : 10 }, splitLine: { lineStyle: { color: '#f3eee4' } } }
    return {
      backgroundColor: 'transparent', animation: false,
      grid: { left: mobile ? 34 : 52, right: mobile ? 10 : 18, top: mobile ? 32 : 26, bottom: mobile ? 26 : 22 },
      legend: { data: lines.map(l => l.name), top: 0, textStyle: { color: '#6b6259', fontSize: mobile ? 12 : 10 }, itemWidth: 12, itemHeight: 3 },
      tooltip: { trigger: 'axis', backgroundColor: '#f3eee4', borderColor: '#d6ccba', textStyle: { color: '#241f1a', fontSize: mobile ? 13 : 11 } },
      xAxis: { type: 'category', data: data.dates, ...axisBase, splitLine: { show: false } },
      yAxis: { scale: true, ...axisBase },
      series: lines.map(l => l.bar ? ({
        name: l.name, type: 'bar', data: l.data,
        itemStyle: { color: p => (p.value >= 0 ? '#d70015' : '#1a7f37') },
      }) : ({
        name: l.name, type: 'line', data: l.data, smooth: true, symbol: 'none', connectNulls: true,
        lineStyle: { width: l.dash ? 1 : (l.width || 1.6), color: l.color, type: l.dash ? 'dashed' : 'solid', opacity: l.dash ? 0.6 : 1 },
        itemStyle: { color: l.color },
      })),
    }
  }, [data, indKey, mobile])

  if (loading || !data) return <div className="panel-content"><div className="empty-hint">技术指标计算中...</div></div>

  const r = data.resonance
  const stanceColor = r.stance.includes('偏多') ? 'var(--up)' : r.stance.includes('偏空') ? 'var(--down)' : 'var(--amber)'
  const barW = Math.abs(r.score)
  const [, name] = IND_OPTIONS.find(x => x[0] === indKey) || ['', '']
  const [fullName, purpose] = IND_INFO[indKey] || ['', '']
  const cur = r.details[openDim]

  return (
    <div className="panel-content">
      <div className="control-row">
        <span className="ifind-title">多指标共振分析 · {data.name}</span>
        <span className={'data-src-badge ' + (String(data.source || '').includes('同花顺') ? 'ths' : '')}>{data.source || '数据源'}</span>
        <span className="api-badge">GET /api/tech/{symbol} ✓</span>
        <span className="snapshot">{data.updated}</span>
      </div>

      {/* 共振评分卡：横向紧凑布局 */}
      <div className="resonance-card">
        <div className="res-left">
          <div className="res-title">综合共振评分</div>
          <div className="res-score" style={{ color: stanceColor }}>{r.score > 0 ? '+' : ''}{r.score}<span className="res-unit">/100</span></div>
          <div className="res-stance" style={{ color: stanceColor }}>{r.conclusion}</div>
        </div>
        <div className="res-right">
          <div className="res-gauge">
            <div className="gauge-track">
              <div className="gauge-center"></div>
              <div className="gauge-fill" style={{ width: `${barW / 2}%`, left: r.score >= 0 ? '50%' : `${50 - barW / 2}%`, background: stanceColor }}></div>
            </div>
            <div className="gauge-labels"><span>-100 偏空</span><span>{r.bull_count} 项偏多 · {r.bear_count} 项偏空 · 共 {r.total_dims} 项指标{r.valid_dims != null && r.valid_dims < r.total_dims ? `（${r.valid_dims} 项有效）` : ''}</span><span>+100 偏多</span></div>
          </div>
          {/* 17 项指标按趋势 / 动量 / 量能分组：点击切换，下方展示完整原因讲解 */}
          <div className="res-dim-groups">
            {['趋势', '动量', '量能'].map(g => (
              <div className="res-dim-group" key={g}>
                <span className="rdg-name">{g}</span>
                <div className="res-dim-tabs">
                  {r.details.map((d, i) => d.group === g && (
                    <button key={i} className={'dim-tab ' + (i === openDim ? 'active' : '')} onClick={() => setOpenDim(i)}>
                      {d.dim}
                      <span className={'rd-sig ' + (d.score > 0 ? 'up' : d.score < 0 ? 'down' : '')}>{d.signal}</span>
                    </button>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* 选中维度的完整解读：现象 → 原因 → 含义 */}
      {cur && (
        <div className="explain-box">
          <div className="ex-head">
            <span className="ex-dim">{cur.dim}</span>
            <span className={'ex-sig ' + (cur.score > 0 ? 'up' : cur.score < 0 ? 'down' : '')}>{cur.signal}</span>
            <span className="ex-weight">等权投票 · 1/{r.valid_dims || r.total_dims}</span>
            <span className="ex-hint">点击上方指标名可切换</span>
          </div>
          <div className="ex-row"><span className="ex-tag">看到的现象</span><span className="ex-text">{cur.text}</span></div>
          <div className="ex-row"><span className="ex-tag why">为什么会这样</span><span className="ex-text">{cur.why}</span></div>
          <div className="ex-row"><span className="ex-tag meaning">这意味着什么</span><span className="ex-text">{cur.meaning}</span></div>
        </div>
      )}

      {/* 指标切换（趋势 / 动量 / 量能三组共 17 项） + 图表 + 指标读法 */}
      <div className="ind-toolbar">
        <span className="ind-label">分项指标图 · {IND_OPTIONS.length} 项</span>
        <span className="api-badge">{name}</span>
      </div>
      <div className="ind-groups">
        {IND_GROUPS.map(g => (
          <div className="ind-group" key={g.group}>
            <span className="ind-group-name">{g.group}</span>
            <div className="ind-tabs">
              {g.items.map(([k, label]) => <button key={k} className={indKey === k ? 'active' : ''} onClick={() => setIndKey(k)}>{label}</button>)}
            </div>
          </div>
        ))}
      </div>
      <div className="ind-guide">
        <div className="ind-guide-head"><b>{name}</b><span>{fullName}</span></div>
        <div className="ind-guide-purpose"><strong>这个指标是干什么的？</strong><p>{purpose}</p></div>
      </div>
      <div className="ind-chart"><ReactECharts option={option} style={{ height: '100%', width: '100%' }} notMerge={true} /></div>
      <div className="ind-desc"><b>怎么看：</b>{IND_DESC[indKey] || ''}</div>
      <div className="foot-note">共振评分由下方全部 17 项指标等权投票得出：每项指标按当前读数投 +1（偏多）/ 0（中性）/ -1（偏空），加总后除以参与投票的指标数再乘以 100，范围 -100~+100；数据不足的指标不计入分母。属于量化辅助工具，非投资建议。</div>
    </div>
  )
}
