import React, { useEffect, useState } from 'react'
import TechIndicatorPanel from './TechIndicatorPanel'
import VolumePricePanel from './VolumePricePanel'
import ChipPanel from './ChipPanel'
import PatternPanel from './PatternPanel'

const SUB_TABS = [
  ['tech', '多指标共振', '综合打分 · 买卖信号'],
  ['vp', '量价换手', '量价关系 · 换手率'],
  ['chips', '筹码峰', '成本分布 · 主力推断'],
  ['patterns', '形态与关键位', 'K线形态 · 背离 · 支撑压力'],
]

export default function TechPanel({ symbol }) {
  const [sub, setSub] = useState('tech')
  const isEtf = /^(sh5\d{5}|sz159\d{3})$/.test(String(symbol || '').toLowerCase())
  const tabs = isEtf ? SUB_TABS.filter(([k]) => k !== 'chips') : SUB_TABS
  useEffect(() => { if (isEtf && sub === 'chips') setSub('tech') }, [isEtf, sub])

  return (
    <div className="tech-panel">
      <div className="tech-subtabs">
        {tabs.map(([k, label, desc]) => (
          <button key={k} className={'tech-subtab ' + (sub === k ? 'on' : '')} onClick={() => setSub(k)} title={desc}>
            <span className="tst-label">{label}</span>
            <span className="tst-desc">{desc}</span>
          </button>
        ))}
      </div>
      {isEtf && <div className="foot-note etf-tech-note">ETF 技术指标基于场内交易价格与成交量计算；股票筹码峰和财务估值模型不适用于 ETF，已隐藏。跨境、商品和债券 ETF 还需结合折溢价、跟踪误差及底层资产风险判断。</div>}
      <div className="tech-subbody">
        {sub === 'tech' && <TechIndicatorPanel symbol={symbol} />}
        {sub === 'vp' && <VolumePricePanel symbol={symbol} />}
        {sub === 'chips' && <ChipPanel symbol={symbol} />}
        {sub === 'patterns' && <PatternPanel symbol={symbol} />}
      </div>
    </div>
  )
}
