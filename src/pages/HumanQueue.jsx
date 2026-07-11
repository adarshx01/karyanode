import { useState, useEffect } from 'react'
import { api } from '../utils/api'

export default function HumanQueue() {
  const [pending, setPending] = useState([])
  const [resolved, setResolved] = useState([])
  const [stats, setStats] = useState({})
  const [selected, setSelected] = useState(null)

  const load = async () => {
    try {
      const [p, r, s] = await Promise.all([api('/human/queue'), api('/human/resolved'), api('/human/stats')])
      setPending(p); setResolved(r); setStats(s)
    } catch {}
  }
  useEffect(() => { load() }, [])

  const decide = async (entryId, decision) => {
    await api(`/human/decide/${entryId}`, { method: 'POST', body: { decision, officer: 'operator' } })
    load()
    setSelected(null)
  }

  return (
    <div className="animate-fade">
      <div className="stats-grid" style={{ marginBottom: 24 }}>
        <div className="stat-card"><div className="stat-label">Pending</div><div className="stat-value">{stats.pending || 0}</div></div>
        <div className="stat-card"><div className="stat-label">Resolved</div><div className="stat-value">{stats.resolved || 0}</div></div>
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">⚠️ Pending Review ({pending.length})</h3>
            <button className="btn btn-sm btn-secondary" onClick={load}>Refresh</button>
          </div>
          {pending.map(item => (
            <div key={item.id} onClick={() => setSelected(item)}
              style={{
                padding: '14px', marginBottom: 10, borderRadius: 12,
                border: `1px solid ${selected?.id === item.id ? 'var(--accent-primary)' : 'var(--border-subtle)'}`,
                background: selected?.id === item.id ? 'rgba(108,99,255,0.06)' : 'transparent',
                cursor: 'pointer', transition: 'all 0.15s'
              }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 6 }}>
                <span style={{ fontWeight: 600, fontSize: 13 }}>Case: {item.case_id?.slice(0, 8)}...</span>
                <span className="badge badge-review">REVIEW</span>
              </div>
              <p style={{ fontSize: 12, color: 'var(--text-secondary)', lineHeight: 1.5 }}>
                {item.reason?.slice(0, 120)}...
              </p>
            </div>
          ))}
          {pending.length === 0 && <p style={{ color: 'var(--text-muted)', textAlign: 'center', padding: 40 }}>No cases awaiting review ✅</p>}
        </div>

        <div className="card">
          <h3 className="card-title" style={{ marginBottom: 16 }}>📋 Case Details</h3>
          {selected ? (
            <div>
              <div style={{ marginBottom: 16 }}>
                <InfoBlock label="Case ID" value={selected.case_id} />
                <InfoBlock label="Reason" value={selected.reason} />
                <InfoBlock label="Created" value={selected.created_at} />
                {selected.source_file && <InfoBlock label="Source" value={selected.source_file} />}
              </div>

              <h4 style={{ fontSize: 13, marginBottom: 8 }}>Evidence:</h4>
              <div className="terminal" style={{ maxHeight: 200, marginBottom: 16 }}>
                {JSON.stringify(selected.evidence, null, 2)}
              </div>

              {selected.attempted_actions && (
                <>
                  <h4 style={{ fontSize: 13, marginBottom: 8 }}>Attempted Actions:</h4>
                  <div className="terminal" style={{ maxHeight: 150, marginBottom: 16 }}>
                    {JSON.stringify(selected.attempted_actions, null, 2)}
                  </div>
                </>
              )}

              <div style={{ display: 'flex', gap: 10 }}>
                <button className="btn btn-success" onClick={() => decide(selected.id, 'approve')}>✅ Approve</button>
                <button className="btn btn-danger" onClick={() => decide(selected.id, 'reject')}>❌ Reject</button>
                <button className="btn btn-primary" onClick={() => decide(selected.id, 'override')}>🔄 Override</button>
              </div>
            </div>
          ) : (
            <p style={{ color: 'var(--text-muted)', textAlign: 'center', padding: 40 }}>Select a case to review</p>
          )}
        </div>
      </div>

      {resolved.length > 0 && (
        <div className="card" style={{ marginTop: 20 }}>
          <h3 className="card-title" style={{ marginBottom: 16 }}>✅ Recently Resolved</h3>
          <div className="table-container">
            <table>
              <thead><tr><th>Case ID</th><th>Decision</th><th>Officer</th><th>Resolved At</th></tr></thead>
              <tbody>
                {resolved.map(r => (
                  <tr key={r.id}>
                    <td style={{ fontFamily: 'JetBrains Mono', fontSize: 11 }}>{r.case_id?.slice(0, 8)}</td>
                    <td><span className={`badge badge-${r.decision === 'approve' ? 'completed' : r.decision === 'reject' ? 'failed' : 'processing'}`}>{r.decision}</span></td>
                    <td>{r.decision_by}</td>
                    <td style={{ fontSize: 12 }}>{r.resolved_at?.slice(0, 19)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}

function InfoBlock({ label, value }) {
  return (
    <div style={{ marginBottom: 8, fontSize: 13 }}>
      <span style={{ color: 'var(--text-muted)', fontWeight: 500 }}>{label}:</span>
      <span style={{ marginLeft: 8 }}>{typeof value === 'string' ? value : JSON.stringify(value)}</span>
    </div>
  )
}
