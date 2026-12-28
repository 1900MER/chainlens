import React, { useEffect, useState } from 'react'
import { api } from '../api'

export default function ThsConfigPanel({ onToast }) {
  const [status, setStatus] = useState(null)
  const [open, setOpen] = useState(false)

  useEffect(() => { api.thsStatus().then(setStatus).catch(() => {}) }, [])

  const copy = (text, label) => {
    try {
      navigator.clipboard.writeText(text)
      onToast && onToast(label + '已复制')
    } catch (e) {
      onToast && onToast('复制失败，请手动选择')
    }
  }

  return (
    <div className="panel-content ths-config-panel">
      <div className="control-row">
        <span className="ifind-title">同花顺官方数据 · 接入配置</span>
        <span className="api-badge">Fuyao Financial API</span>
      </div>

      <div className={'ths-conn-card ' + (status?.configured ? 'on' : '')}>
        <div className="ths-conn-dot" />
        <div className="ths-conn-info">
          <b>{status?.configured ? '已接入同花顺官方实时数据' : '当前为演示数据模式'}</b>
          <p>{status?.configured
            ? `API Key: ${status.key_masked} · 全部特色数据走同花顺实时接口`
            : '未检测到 API Key，所有面板展示演示数据。配置后自动切换为官方实时数据。'}</p>
        </div>
        <span className={'ths-conn-status ' + (status?.configured ? 'on' : '')}>{status?.configured ? 'CONNECTED' : 'DEMO MODE'}</span>
      </div>

      <div className="ths-cfg-grid">
        <div className="ths-cfg-block">
          <div className="ths-cfg-title">① 能力清单</div>
          <div className="ths-cap-list">
            {(status?.capabilities || []).map((c, i) => <span className="ths-cap" key={i}>{c}</span>)}
          </div>
        </div>
        <div className="ths-cfg-block">
          <div className="ths-cfg-title">② 数据源与文档</div>
          <div className="ths-link-row"><span>Base URL</span><code>{status?.base || 'https://fuyao.aicubes.cn'}</code><button onClick={() => copy(status?.base || 'https://fuyao.aicubes.cn', '地址')}>复制</button></div>
          <div className="ths-link-row"><span>接口文档</span><a href={status?.docs || 'https://fuyao.aicubes.cn/docs/'} target="_blank" rel="noreferrer">fuyao.aicubes.cn/docs ↗</a></div>
          <div className="ths-link-row"><span>GitHub</span><a href={status?.repo || 'https://github.com/Hithink-Tech-Org/Financial-API'} target="_blank" rel="noreferrer">Hithink-Tech-Org/Financial-API ↗</a></div>
        </div>
      </div>

      <div className="ths-steps">
        <div className="ths-cfg-title">③ 如何启用实时数据（3 步）</div>
        <ol>
          <li>打开 <a href="https://fuyao.aicubes.cn/admin/" target="_blank" rel="noreferrer" className="inline-link">同花顺数据管理页 ↗</a>，用同花顺账号登录并申请 API Key（一个新用户通常有免费额度，实际权限以账号授权为准）。</li>
          <li>把 Key 发给我（在对话里贴给我即可），我配置到后端环境变量 <code>HITHINK_FINANCE_API_KEY</code>，重启后全站自动切换为官方实时数据。</li>
          <li>刷新本页面，「同花顺数据」tab 顶部会显示 <span className="ths-conn-status on" style={{ fontSize: 9 }}>REAL</span>，即可看到真实的涨停池 / 龙虎榜 / 热榜 / 异动 / 估值。</li>
        </ol>
      </div>

      <div className="ths-security-note">
        <b>🔒 安全说明</b>
        <p>API Key 属于你的私有凭据，配置在服务端环境变量中，不会写入前端代码或日志，也不会暴露给其他访问者。请勿把 Key 公开发布。数据仅供研究参考，不构成投资建议。</p>
      </div>

      <button className="ths-toggle-adv" onClick={() => setOpen(!open)}>
        {open ? '收起技术细节 ▲' : '查看技术细节（开发者）▼'}
      </button>
      {open && (
        <div className="ths-adv">
          <p>本项目后端通过 REST 调用同花顺 Fuyao 服务，统一封装在 <code>backend/fuyao.py</code>：</p>
          <ul>
            <li>鉴权：HTTP Header <code>X-api-key</code>；成功判定 HTTP 200 且业务码 <code>code==0</code>。</li>
            <li>限流：遇 <code>4001</code> 及 5xxx 自动指数退避重试（最多 3 次）。</li>
            <li>降级：无 Key / 调用失败时返回 <code>source=demo</code> 的演示数据，前端据此提示，绝不黑屏。</li>
            <li>代码归一化：<code>sz002428</code> ↔ <code>002428.SZ</code> 自动转换。</li>
          </ul>
          <p className="ths-adv-foot">参考仓库：{status?.repo}</p>
        </div>
      )}
    </div>
  )
}
