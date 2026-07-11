import { useState, useEffect } from 'react'
import { api } from '../utils/api'

const MODULE_META = {
  work_queue: { icon: '📋', label: 'Work Queue', desc: 'Case lifecycle management' },
  document: { icon: '📄', label: 'Document Processing', desc: 'PDF/Image/Excel extraction' },
  windows_app: { icon: '🖥️', label: 'Windows App Control', desc: 'Legacy app automation' },
  browser: { icon: '🌐', label: 'Browser Automation', desc: 'Playwright web control' },
  coding_agent: { icon: '💻', label: 'Coding Agent', desc: 'AI code generation & CI/CD' },
  creators_hub: { icon: '🎬', label: 'Creators Hub', desc: 'Omni Flash video generation' },
  server_manager: { icon: '🖧', label: 'Server Manager', desc: 'System monitoring & SSH' },
  human_queue: { icon: '👤', label: 'Human Review', desc: 'Escalation & decisions' },
  audit: { icon: '📊', label: 'Audit Timeline', desc: 'Action logging & compliance' },
  policy_guard: { icon: '🛡️', label: 'Policy Guard', desc: 'Action enforcement & safety' },
  verifier: { icon: '✅', label: 'Independent Verifier', desc: 'Case verification' },
  offline_sync: { icon: '📡', label: 'Offline Sync', desc: 'Deferred network operations' },
  memory: { icon: '🧠', label: 'Local Memory (Mem0)', desc: 'Learned corrections & preferences' },
}

export default function Settings() {
  const [modules, setModules] = useState([])

  const load = async () => { try { const m = await api('/modules/'); setModules(m) } catch {} }
  useEffect(() => { load() }, [])

  const toggle = async (name, enabled) => {
    await api(`/modules/${name}/${enabled ? 'disable' : 'enable'}`, { method: 'POST' })
    load()
  }

  return (
    <div className="animate-fade">
      <div className="card" style={{ marginBottom: 24 }}>
        <h3 className="card-title" style={{ marginBottom: 8 }}>⚙️ KARYA Node Configuration</h3>
        <p style={{ color: 'var(--text-muted)', fontSize: 13, marginBottom: 16 }}>
          Enable or disable individual modules. Disabled modules will not be invoked by the agent.
        </p>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(300px, 1fr))', gap: 16 }}>
        {Object.entries(MODULE_META).map(([key, meta]) => {
          const mod = modules.find(m => m.module_name === key)
          const enabled = mod ? !!mod.enabled : true
          return (
            <div key={key} className="card" style={{ padding: 20, opacity: enabled ? 1 : 0.5, transition: 'opacity 0.3s' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
                <div>
                  <h4 style={{ fontSize: 14, display: 'flex', alignItems: 'center', gap: 8 }}>
                    <span style={{ fontSize: 20 }}>{meta.icon}</span>
                    {meta.label}
                  </h4>
                  <p style={{ fontSize: 12, color: 'var(--text-muted)', marginTop: 4 }}>{meta.desc}</p>
                </div>
                <label className="toggle">
                  <input type="checkbox" checked={enabled} onChange={() => toggle(key, enabled)} />
                  <span className="toggle-slider" />
                </label>
              </div>
            </div>
          )
        })}
      </div>

      <div className="card" style={{ marginTop: 24 }}>
        <h3 className="card-title" style={{ marginBottom: 16 }}>🔑 API Keys</h3>
        <div className="grid-2">
          <div>
            <label style={{ fontSize: 12, color: 'var(--text-muted)', marginBottom: 6, display: 'block' }}>Google API Key</label>
            <input className="input" type="password" placeholder="Set in .env file" disabled />
          </div>
          <div>
            <label style={{ fontSize: 12, color: 'var(--text-muted)', marginBottom: 6, display: 'block' }}>Ollama Endpoint</label>
            <input className="input" placeholder="http://localhost:11434" disabled />
          </div>
        </div>
        <p style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 12 }}>
          API keys are configured via the <code>.env</code> file in the backend directory for security.
        </p>
      </div>
    </div>
  )
}
