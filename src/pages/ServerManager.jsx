import { useState, useEffect } from 'react'
import { api } from '../utils/api'
import { Cpu, HardDrive, MemoryStick, Wifi, Activity, Terminal, Brain, AlertTriangle } from 'lucide-react'

export default function ServerManager() {
  const [stats, setStats] = useState(null)
  const [sshHost, setSshHost] = useState('localhost')
  const [sshUser, setSshUser] = useState('root')
  const [sshCmd, setSshCmd] = useState('')
  const [sshOutput, setSshOutput] = useState('')
  const [connId, setConnId] = useState(null)
  const [analysis, setAnalysis] = useState(null)
  const [diagIssue, setDiagIssue] = useState('')

  const loadStats = async () => {
    try { const s = await api('/server/local/stats'); setStats(s) } catch {}
  }

  useEffect(() => { loadStats(); const t = setInterval(loadStats, 5000); return () => clearInterval(t) }, [])

  const connectSSH = async () => {
    const r = await api('/server/ssh/connect', { method: 'POST', body: { host: sshHost, username: sshUser } })
    if (r.success) setConnId(r.connection_id)
    setSshOutput(JSON.stringify(r, null, 2))
  }

  const execSSH = async () => {
    if (!connId) { setSshOutput('Connect first!'); return }
    const r = await api('/server/ssh/execute', { method: 'POST', body: { connection_id: connId, command: sshCmd } })
    setSshOutput(`$ ${sshCmd}\n${r.stdout || r.error || ''}`)
    setSshCmd('')
  }

  const runAnalysis = async () => {
    const r = await api('/server/ai/analyze', { method: 'POST', body: { context: 'Full system health check' } })
    setAnalysis(r)
  }

  const diagnose = async () => {
    const r = await api('/server/ai/diagnose', { method: 'POST', body: { issue: diagIssue } })
    setAnalysis(r)
  }

  return (
    <div className="animate-fade">
      {stats && !stats.error && (
        <div className="stats-grid" style={{ marginBottom: 24 }}>
          <StatGauge icon={<Cpu size={18} />} label="CPU" value={`${stats.cpu?.total?.toFixed(1)}%`} percent={stats.cpu?.total} />
          <StatGauge icon={<MemoryStick size={18} />} label="Memory" value={`${stats.memory?.used_gb}/${stats.memory?.total_gb} GB`} percent={stats.memory?.percent} />
          <StatGauge icon={<HardDrive size={18} />} label="Disk" value={`${stats.disk?.used_gb}/${stats.disk?.total_gb} GB`} percent={stats.disk?.percent} />
          <StatGauge icon={<Wifi size={18} />} label="Network" value={`↑${stats.network?.bytes_sent_mb}MB ↓${stats.network?.bytes_recv_mb}MB`} percent={0} />
        </div>
      )}

      <div className="grid-2">
        <div className="card">
          <h3 className="card-title" style={{ marginBottom: 16 }}>
            <Brain size={18} /> AI Server Advisor
          </h3>
          <div style={{ display: 'flex', gap: 10, marginBottom: 12 }}>
            <button className="btn btn-primary" onClick={runAnalysis}>🔍 Full Analysis</button>
          </div>
          <div style={{ display: 'flex', gap: 10, marginBottom: 12 }}>
            <input className="input" placeholder="Describe an issue: e.g., 'high memory usage on port 3000'" value={diagIssue}
              onChange={e => setDiagIssue(e.target.value)} />
            <button className="btn btn-secondary" onClick={diagnose}>
              <AlertTriangle size={14} /> Diagnose
            </button>
          </div>
          {analysis && (
            <div className="terminal" style={{ maxHeight: 300 }}>
              {JSON.stringify(analysis, null, 2)}
            </div>
          )}
        </div>

        <div className="card">
          <h3 className="card-title" style={{ marginBottom: 16 }}>
            <Terminal size={18} /> SSH Console
          </h3>
          <div style={{ display: 'flex', gap: 10, marginBottom: 12 }}>
            <input className="input" placeholder="host" value={sshHost} onChange={e => setSshHost(e.target.value)} style={{ width: 140 }} />
            <input className="input" placeholder="user" value={sshUser} onChange={e => setSshUser(e.target.value)} style={{ width: 100 }} />
            <button className="btn btn-primary" onClick={connectSSH}>Connect</button>
          </div>
          <div style={{ display: 'flex', gap: 10, marginBottom: 12 }}>
            <input className="input" placeholder="$ command" value={sshCmd} onChange={e => setSshCmd(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && execSSH()} style={{ fontFamily: 'JetBrains Mono' }} />
            <button className="btn btn-secondary" onClick={execSSH}>Run</button>
          </div>
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginBottom: 12 }}>
            {['uptime', 'df -h', 'free -m', 'top -bn1 | head', 'systemctl list-units --failed'].map(c => (
              <button key={c} className="btn btn-sm btn-secondary"
                onClick={() => { setSshCmd(c); if (connId) execSSH() }}>{c}</button>
            ))}
          </div>
          <div className="terminal" style={{ minHeight: 150 }}>
            {sshOutput || 'Connect to a server to start...'}
          </div>
        </div>
      </div>

      {stats?.top_processes?.length > 0 && (
        <div className="card" style={{ marginTop: 20 }}>
          <h3 className="card-title" style={{ marginBottom: 16 }}>
            <Activity size={18} /> Top Processes
          </h3>
          <div className="table-container">
            <table>
              <thead><tr><th>PID</th><th>Name</th><th>CPU %</th><th>Memory %</th></tr></thead>
              <tbody>
                {stats.top_processes.map((p, i) => (
                  <tr key={i}>
                    <td>{p.pid}</td>
                    <td>{p.name}</td>
                    <td>{p.cpu_percent?.toFixed(1)}</td>
                    <td>{p.memory_percent?.toFixed(1)}</td>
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

function StatGauge({ icon, label, value, percent }) {
  const color = percent > 80 ? 'var(--accent-danger)' : percent > 60 ? 'var(--accent-warning)' : 'var(--accent-success)'
  return (
    <div className="stat-card">
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8 }}>
        <span style={{ color }}>{icon}</span>
        <span className="stat-label" style={{ margin: 0 }}>{label}</span>
      </div>
      <div style={{ fontSize: 15, fontWeight: 600, marginBottom: 8 }}>{value}</div>
      <div className="progress-bar">
        <div className="progress-fill" style={{ width: `${Math.min(percent || 0, 100)}%`, background: color }} />
      </div>
    </div>
  )
}
