import { useState, useEffect } from 'react'
import { useOutletContext } from 'react-router-dom'
import { api } from '../utils/api'

export default function AuditTimeline() {
  const { events } = useOutletContext()
  const [timeline, setTimeline] = useState([])
  const [stats, setStats] = useState({})
  const [moduleFilter, setModuleFilter] = useState('')
  const [caseFilter, setCaseFilter] = useState('')

  const load = async () => {
    try {
      const params = new URLSearchParams()
      if (moduleFilter) params.set('module', moduleFilter)
      if (caseFilter) params.set('case_id', caseFilter)
      const [t, s] = await Promise.all([
        api(`/audit/timeline?${params.toString()}&limit=100`),
        api('/audit/stats')
      ])
      setTimeline(t); setStats(s)
    } catch {}
  }
  useEffect(() => { load() }, [moduleFilter, caseFilter])

  const statusColor = (status) => {
    const map = { success: 'success', passed: 'success', executed: 'processing', info: 'pending',
      failed: 'error', retrying: 'warning', human_review: 'warning' }
    return map[status] || ''
  }

  return (
    <div className="animate-fade">
      <div className="stats-grid" style={{ marginBottom: 24 }}>
        <div className="stat-card"><div className="stat-label">Total Events</div><div className="stat-value">{stats.total_events || 0}</div></div>
        {stats.by_status && Object.entries(stats.by_status).slice(0, 4).map(([k, v]) => (
          <div key={k} className="stat-card"><div className="stat-label">{k}</div><div className="stat-value">{v}</div></div>
        ))}
      </div>

      <div className="card" style={{ marginBottom: 20 }}>
        <div style={{ display: 'flex', gap: 12, alignItems: 'center' }}>
          <select className="input" style={{ width: 160 }} value={moduleFilter} onChange={e => setModuleFilter(e.target.value)}>
            <option value="">All Modules</option>
            {['agent', 'workflow', 'work_queue', 'policy_guard', 'verifier', 'browser', 'coding_agent',
              'video_editor', 'server_manager', 'human_queue', 'system', 'demo'].map(m => (
              <option key={m} value={m}>{m}</option>
            ))}
          </select>
          <input className="input" placeholder="Filter by case ID..." value={caseFilter}
            onChange={e => setCaseFilter(e.target.value)} style={{ maxWidth: 260 }} />
          <button className="btn btn-secondary" onClick={load}>🔄 Refresh</button>
        </div>
      </div>

      {events.length > 0 && (
        <div className="card" style={{ marginBottom: 20 }}>
          <h3 className="card-title" style={{ marginBottom: 16 }}>🔴 Live Events</h3>
          <div className="timeline">
            {events.slice(0, 10).map((e, i) => (
              <div key={i} className={`timeline-item ${statusColor(e.status)}`}>
                <div className="timeline-time">{e.timestamp?.slice(11, 19)}</div>
                <div className="timeline-content">
                  <span className="timeline-module">[{e.module}]</span>
                  {e.action} — <span style={{ color: 'var(--text-muted)' }}>{e.status}</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="card">
        <div className="card-header">
          <h3 className="card-title">📜 Audit Log ({timeline.length})</h3>
        </div>
        <div className="table-container" style={{ maxHeight: 500, overflow: 'auto' }}>
          <table>
            <thead><tr><th>Time</th><th>Module</th><th>Action</th><th>Status</th><th>Case</th><th>Details</th></tr></thead>
            <tbody>
              {timeline.map(e => (
                <tr key={e.id}>
                  <td style={{ fontSize: 11, fontFamily: 'JetBrains Mono', whiteSpace: 'nowrap' }}>{e.timestamp?.slice(0, 19)}</td>
                  <td><span style={{ color: 'var(--accent-primary)', fontWeight: 600, fontSize: 12 }}>{e.module}</span></td>
                  <td style={{ fontSize: 12 }}>{e.action}</td>
                  <td><span className={`badge badge-${e.status === 'info' ? 'pending' : e.status === 'failed' ? 'failed' : e.status === 'success' || e.status === 'passed' ? 'completed' : 'processing'}`}>{e.status}</span></td>
                  <td style={{ fontFamily: 'JetBrains Mono', fontSize: 10 }}>{e.case_id?.slice(0, 8) || '—'}</td>
                  <td style={{ fontSize: 11, color: 'var(--text-muted)', maxWidth: 250, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {typeof e.details === 'object' ? JSON.stringify(e.details)?.slice(0, 80) : e.details?.slice?.(0, 80) || '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
