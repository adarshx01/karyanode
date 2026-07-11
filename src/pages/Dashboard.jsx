import { useState, useEffect } from 'react'
import { api } from '../utils/api'
import { Activity, Cpu, HardDrive, Wifi, FolderOpen, AlertTriangle, CheckCircle, Clock } from 'lucide-react'

export default function Dashboard() {
  const [agentStatus, setAgentStatus] = useState(null)
  const [queueStats, setQueueStats] = useState({})
  const [humanStats, setHumanStats] = useState({})
  const [auditStats, setAuditStats] = useState({})
  const [connectivity, setConnectivity] = useState({})

  useEffect(() => {
    const load = async () => {
      try {
        const [agent, queue, human, audit, conn] = await Promise.all([
          api('/agent/status'),
          api('/queue/stats'),
          api('/human/stats'),
          api('/audit/stats'),
          api('/agent/connectivity'),
        ])
        setAgentStatus(agent)
        setQueueStats(queue)
        setHumanStats(human)
        setAuditStats(audit)
        setConnectivity(conn)
      } catch (e) { console.log('Backend not running yet') }
    }
    load()
    const interval = setInterval(load, 10000)
    return () => clearInterval(interval)
  }, [])

  return (
    <div className="animate-fade">
      <div className="stats-grid">
        <StatCard icon={<Activity size={18} />} label="Active Model"
          value={agentStatus?.active_model === 'gemma_local' ? 'Gemma 3 (Local)' :
                 agentStatus?.active_model === 'gemini_cloud' ? 'Gemini Flash' : 'Connecting...'}
          accent="primary" />
        <StatCard icon={<FolderOpen size={18} />} label="Cases Queued"
          value={queueStats.total || 0} accent="info" />
        <StatCard icon={<CheckCircle size={18} />} label="Completed"
          value={queueStats.completed || 0} accent="success" />
        <StatCard icon={<AlertTriangle size={18} />} label="Human Review"
          value={humanStats.pending || 0} accent="warning" />
        <StatCard icon={<Clock size={18} />} label="Processing"
          value={queueStats.processing || 0} accent="primary" />
        <StatCard icon={<Wifi size={18} />} label="Network"
          value={connectivity.online ? 'Online' : 'Offline'} accent={connectivity.online ? 'success' : 'danger'} />
        <StatCard icon={<Cpu size={18} />} label="Audit Events"
          value={auditStats.total_events || 0} accent="info" />
        <StatCard icon={<HardDrive size={18} />} label="Failed"
          value={queueStats.failed || 0} accent="danger" />
      </div>

      <div className="dashboard-grid">
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">🧠 Agent Status</h3>
            <span className={`badge ${agentStatus?.ollama_available ? 'badge-completed' : 'badge-pending'}`}>
              {agentStatus?.ollama_available ? 'ONLINE' : 'CONNECTING'}
            </span>
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16 }}>
            <InfoRow label="Local Model" value={agentStatus?.gemma_model || 'gemma3'} />
            <InfoRow label="Ollama" value={agentStatus?.ollama_available ? '✅ Running' : '⏳ Waiting'} />
            <InfoRow label="Gemini API" value={agentStatus?.gemini_configured ? '✅ Configured' : '❌ Missing key'} />
            <InfoRow label="Cloud Model" value={agentStatus?.gemini_model || 'gemini-2.0-flash'} />
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <h3 className="card-title">📊 Queue Breakdown</h3>
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            {Object.entries(queueStats).filter(([k]) => k !== 'total').map(([status, count]) => (
              <div key={status} style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                <span className={`badge badge-${status === 'completed' ? 'completed' : status === 'failed' ? 'failed' : status === 'processing' ? 'processing' : status === 'human_review' ? 'review' : 'pending'}`}>
                  {status}
                </span>
                <div className="progress-bar" style={{ flex: 1 }}>
                  <div className="progress-fill" style={{
                    width: `${queueStats.total ? (count / queueStats.total * 100) : 0}%`
                  }} />
                </div>
                <span style={{ color: 'var(--text-secondary)', fontSize: 13, minWidth: 30, textAlign: 'right' }}>{count}</span>
              </div>
            ))}
          </div>
        </div>

        <div className="card full-width">
          <div className="card-header">
            <h3 className="card-title">🚀 Quick Actions</h3>
          </div>
          <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap' }}>
            <QuickAction label="▶️ Generate Demo Cases" onClick={() => api('/demo/generate-cases', { method: 'POST', body: { count: 50 } })} />
            <QuickAction label="⚡ Run Full Demo" onClick={() => api('/demo/run-full-demo', { method: 'POST' })} />
            <QuickAction label="🔄 Process Next Case" onClick={() => api('/queue/process-next', { method: 'POST' })} />
            <QuickAction label="♻️ Retry Failed" onClick={() => api('/queue/retry-failed', { method: 'POST' })} />
            <QuickAction label="💥 Simulate Crash" onClick={() => api('/windows/simulate-crash', { method: 'POST' })} />
          </div>
        </div>
      </div>
    </div>
  )
}

function StatCard({ icon, label, value, accent = 'primary' }) {
  const colors = {
    primary: 'var(--accent-primary)', success: 'var(--accent-success)',
    danger: 'var(--accent-danger)', warning: 'var(--accent-warning)',
    info: 'var(--accent-info)'
  }
  return (
    <div className="stat-card">
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8 }}>
        <span style={{ color: colors[accent] }}>{icon}</span>
        <span className="stat-label" style={{ margin: 0 }}>{label}</span>
      </div>
      <div className="stat-value" style={{ fontSize: typeof value === 'string' ? 16 : 28 }}>{value}</div>
    </div>
  )
}

function InfoRow({ label, value }) {
  return (
    <div style={{ fontSize: 13 }}>
      <span style={{ color: 'var(--text-muted)' }}>{label}:</span>
      <span style={{ marginLeft: 8, color: 'var(--text-primary)' }}>{value}</span>
    </div>
  )
}

function QuickAction({ label, onClick }) {
  return (
    <button className="btn btn-secondary" onClick={onClick}>
      {label}
    </button>
  )
}
