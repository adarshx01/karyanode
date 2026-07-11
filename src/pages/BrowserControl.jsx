import { useState } from 'react'
import { api, startVoiceInput } from '../utils/api'
import { Mic, MicOff, Globe, Plus, Search } from 'lucide-react'

export default function BrowserControl() {
  const [url, setUrl] = useState('')
  const [task, setTask] = useState('')
  const [sessions, setSessions] = useState([])
  const [result, setResult] = useState(null)
  const [listening, setListening] = useState(false)

  const navigate = async () => {
    const r = await api('/browser/navigate', { method: 'POST', body: { url } })
    setResult(r)
    loadSessions()
  }

  const runTask = async () => {
    const r = await api('/browser/task', { method: 'POST', body: { task } })
    setResult(r)
  }

  const loadSessions = async () => {
    const s = await api('/browser/sessions')
    setSessions(s)
  }

  const toggleVoice = () => {
    if (listening) { setListening(false); return }
    setListening(true)
    startVoiceInput(
      (text, isFinal) => { setTask(text); if (isFinal) setListening(false) },
      () => setListening(false)
    )
  }

  return (
    <div className="animate-fade">
      <div className="grid-2">
        <div className="card">
          <h3 className="card-title" style={{ marginBottom: 16 }}>
            <Globe size={18} /> Navigate
          </h3>
          <div style={{ display: 'flex', gap: 10, marginBottom: 16 }}>
            <input className="input" placeholder="https://example.com" value={url}
              onChange={e => setUrl(e.target.value)} onKeyDown={e => e.key === 'Enter' && navigate()} />
            <button className="btn btn-primary" onClick={navigate}>Go</button>
            <button className="btn btn-secondary" onClick={() => api('/browser/new-tab', { method: 'POST', body: { url } })}>
              <Plus size={14} /> Tab
            </button>
          </div>

          <h3 className="card-title" style={{ marginBottom: 12 }}>
            <Search size={18} /> AI Task
          </h3>
          <div style={{ display: 'flex', gap: 10, alignItems: 'flex-start' }}>
            <textarea className="input" placeholder='e.g. "Search for disaster relief guidelines in India and summarize the top 3 results"'
              value={task} onChange={e => setTask(e.target.value)} rows={3} />
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              <button className="btn btn-primary" onClick={runTask}>Run</button>
              <button className={`voice-btn ${listening ? 'listening' : ''}`} onClick={toggleVoice}>
                {listening ? <MicOff size={18} /> : <Mic size={18} />}
              </button>
            </div>
          </div>
        </div>

        <div className="card">
          <h3 className="card-title" style={{ marginBottom: 16 }}>📋 Result</h3>
          <div className="terminal">
            {result ? JSON.stringify(result, null, 2) : 'Run a browser task to see results here...'}
          </div>
        </div>
      </div>

      <div className="card" style={{ marginTop: 20 }}>
        <div className="card-header">
          <h3 className="card-title">🌐 Active Sessions</h3>
          <button className="btn btn-sm btn-secondary" onClick={loadSessions}>Refresh</button>
        </div>
        <div className="table-container">
          <table>
            <thead><tr><th>Session ID</th><th>URL</th><th>Status</th><th>Type</th><th>Created</th><th>Actions</th></tr></thead>
            <tbody>
              {sessions.map(s => (
                <tr key={s.id}>
                  <td style={{ fontFamily: 'JetBrains Mono', fontSize: 11 }}>{s.id?.slice(0, 8)}</td>
                  <td style={{ maxWidth: 200, overflow: 'hidden', textOverflow: 'ellipsis' }}>{s.url}</td>
                  <td><span className={`badge badge-${s.status === 'active' ? 'processing' : 'completed'}`}>{s.status}</span></td>
                  <td>{s.session_type}</td>
                  <td style={{ fontSize: 12 }}>{s.created_at?.slice(0, 19)}</td>
                  <td><button className="btn btn-sm btn-danger" onClick={() => api(`/browser/session/${s.id}`, { method: 'DELETE' }).then(loadSessions)}>Close</button></td>
                </tr>
              ))}
              {sessions.length === 0 && <tr><td colSpan={6} style={{ textAlign: 'center', color: 'var(--text-muted)', padding: 30 }}>No active sessions</td></tr>}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
