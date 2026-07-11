import { useState, useEffect } from 'react'
import { api } from '../utils/api'

export default function WorkQueue() {
  const [cases, setCases] = useState([])
  const [stats, setStats] = useState({})
  const [dirPath, setDirPath] = useState('')

  const load = async () => {
    try {
      const [q, s] = await Promise.all([api('/queue/'), api('/queue/stats')])
      setCases(q); setStats(s)
    } catch {}
  }
  useEffect(() => { load() }, [])

  return (
    <div className="animate-fade">
      <div className="stats-grid" style={{ marginBottom: 24 }}>
        {['pending', 'processing', 'completed', 'failed', 'human_review'].map(s => (
          <div key={s} className="stat-card">
            <div className="stat-label">{s.replace('_', ' ')}</div>
            <div className="stat-value">{stats[s] || 0}</div>
          </div>
        ))}
      </div>

      <div className="card" style={{ marginBottom: 20 }}>
        <div className="card-header">
          <h3 className="card-title">📁 Enqueue Directory</h3>
        </div>
        <div style={{ display: 'flex', gap: 12 }}>
          <input className="input" placeholder="Path to directory with cases..." value={dirPath}
            onChange={e => setDirPath(e.target.value)} />
          <button className="btn btn-primary" onClick={async () => {
            await api('/queue/enqueue-directory', { method: 'POST', body: { dir_path: dirPath } })
            load()
          }}>Enqueue</button>
          <button className="btn btn-secondary" onClick={async () => {
            await api('/queue/process-batch', { method: 'POST', body: { max_concurrent: 3 } })
            load()
          }}>▶️ Process All</button>
          <button className="btn btn-success" onClick={async () => {
            await api('/queue/retry-failed', { method: 'POST' })
            load()
          }}>♻️ Retry Failed</button>
        </div>
      </div>

      <div className="card">
        <div className="card-header">
          <h3 className="card-title">📋 Cases ({cases.length})</h3>
          <button className="btn btn-sm btn-secondary" onClick={load}>🔄 Refresh</button>
        </div>
        <div className="table-container">
          <table>
            <thead><tr>
              <th>Case ID</th><th>File</th><th>Type</th><th>Status</th><th>Retries</th><th>Created</th>
            </tr></thead>
            <tbody>
              {cases.map(c => (
                <tr key={c.id}>
                  <td style={{ fontFamily: 'JetBrains Mono', fontSize: 11 }}>{c.id?.slice(0, 8)}...</td>
                  <td>{c.source_file?.split(/[\\/]/).pop()}</td>
                  <td>{c.case_type}</td>
                  <td><span className={`badge badge-${c.status === 'completed' ? 'completed' : c.status === 'failed' ? 'failed' : c.status === 'human_review' ? 'review' : c.status === 'processing' ? 'processing' : 'pending'}`}>{c.status}</span></td>
                  <td>{c.retry_count || 0}</td>
                  <td style={{ fontSize: 12, color: 'var(--text-muted)' }}>{c.created_at?.slice(0, 19)}</td>
                </tr>
              ))}
              {cases.length === 0 && <tr><td colSpan={6} style={{ textAlign: 'center', color: 'var(--text-muted)', padding: 40 }}>No cases in queue. Enqueue a directory to begin.</td></tr>}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
