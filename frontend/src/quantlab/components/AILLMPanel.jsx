import React, { useEffect, useState } from 'react'
import { api } from '../api'

const PRESET_LIST = [
  { key: 'deepseek', label: 'DeepSeek' },
  { key: 'dashscope', label: '通义千问' },
  { key: 'zhipu', label: '智谱 GLM' },
  { key: 'moonshot', label: 'Moonshot' },
  { key: 'openai', label: 'OpenAI' },
  { key: 'custom', label: '自定义' },
]

const STORE = 'quantlab_llm_cfg'

export default function AILLMPanel({ symbol, onToast }) {
  const [cfg, setCfg] = useState({ preset: 'deepseek', base: '', api_key: '', model: '' })
  const [question, setQuestion] = useState('')
  const [answer, setAnswer] = useState('')
  const [mode, setMode] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    try {
      const saved = localStorage.getItem(STORE)
      if (saved) {
        const s = JSON.parse(saved)
        setCfg({ preset: s.preset || 'deepseek', base: s.base || '', api_key: s.api_key || '', model: s.model || '' })
      }
    } catch { /* ignore */ }
  }, [])

  const update = (k, v) => {
    setCfg(prev => {
      const next = { ...prev, [k]: v }
      localStorage.setItem(STORE, JSON.stringify(next))
      return next
    })
  }

  const choosePreset = (key) => {
    update('preset', key)
    if (key !== 'custom') {
      // 让后端按预设填 base/model；这里清空手填项
      update('base', ''); update('model', '')
    }
  }

  const ask = async (q) => {
    setLoading(true); setError(''); setAnswer(''); setMode('')
    const payload = {
      question: q || question,
      preset: cfg.preset === 'custom' ? '' : cfg.preset,
      base: cfg.base, api_key: cfg.api_key, model: cfg.model,
    }
    try {
      const d = await api.askAI(symbol, payload)
      setMode(d.mode); setAnswer(d.answer || (d.headline || ''))
      if (d.error) setError('大模型调用失败，已回退内置引擎：' + d.error)
      if (d.mode === 'llm') onToast?.('大模型研判完成')
    } catch (e) {
      setError(e.response?.data?.detail || e.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="panel-content">
      <div className="control-row">
        <span className="ifind-title">大模型实时解读 · {symbol.toUpperCase()}</span>
        <span className="api-badge">POST /api/ai/ask/{symbol} ✓</span>
        <span className="llm-note">Key 仅存本地、直连厂商，不经过第三方</span>
      </div>

      <div className="llm-config">
        <div className="llm-config-grid">
          <label className="llm-field">
            <span>服务商预设</span>
            <select className="sel" value={cfg.preset} onChange={e => choosePreset(e.target.value)}>
              {PRESET_LIST.map(p => <option key={p.key} value={p.key}>{p.label}</option>)}
            </select>
          </label>
          <label className="llm-field">
            <span>模型</span>
            <input className="sel" value={cfg.model} placeholder={cfg.preset === 'custom' ? '如 deepseek-chat' : '留空用预设默认'}
              onChange={e => update('model', e.target.value)} />
          </label>
          <label className="llm-field wide">
            <span>API Base URL</span>
            <input className="sel" value={cfg.base} placeholder={cfg.preset === 'custom' ? 'https://.../v1' : '留空用预设地址'}
              onChange={e => update('base', e.target.value)} />
          </label>
          <label className="llm-field wide">
            <span>API Key</span>
            <input className="sel" type="password" value={cfg.api_key} placeholder="sk-..." onChange={e => update('api_key', e.target.value)} />
          </label>
        </div>
        <div className="llm-actions">
          <button className="btn-primary" onClick={() => ask('')} disabled={loading}>{loading ? '生成中...' : '✦ 生成实时研判'}</button>
        </div>
      </div>

      <div className="llm-ask-row">
        <input className="sel" style={{ flex: 1 }} value={question} onChange={e => setQuestion(e.target.value)}
          onKeyDown={e => e.key === 'Enter' && ask(question)} placeholder="追问，例如：结合筹码峰和主力成本区，现在适合加仓吗？" />
        <button className="btn-outline" onClick={() => ask(question)} disabled={loading}>提问</button>
      </div>

      {error && <div className="llm-error">{error}</div>}
      {answer && (
        <div className="llm-answer">
          <div className="llm-answer-head">
            <span className="chip-read-title">研判结果</span>
            <span className={'llm-mode ' + mode}>{mode === 'llm' ? '大模型' : mode === 'fallback' ? '内置引擎（已回退）' : mode}</span>
          </div>
          <div className="llm-answer-body">{answer}</div>
        </div>
      )}
      {!answer && !error && (
        <div className="llm-empty">
          填入你的大模型 API Key 后点「生成实时研判」，即可用真正的 AI 结合本应用的实时指标、筹码与主力推断做解读。<br />
          不填 Key 也能用：切到「实时解读」页有内置引擎，或直接把简报复制给 WorkBuddy。
        </div>
      )}
    </div>
  )
}
