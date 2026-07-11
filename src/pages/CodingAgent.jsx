import { useState } from 'react'
import { api } from '../utils/api'
import { Terminal, GitBranch, Play, FlaskConical } from 'lucide-react'

export default function CodingAgent() {
  const [repoPath, setRepoPath] = useState('')
  const [task, setTask] = useState('')
  const [command, setCommand] = useState('')
  const [output, setOutput] = useState('')
  const [history, setHistory] = useState([])
  const [plan, setPlan] = useState(null)

  const analyze = async () => {
    const r = await api('/coding/analyze', { method: 'POST', body: { repo_path: repoPath, task } })
    setPlan(r)
    setOutput(JSON.stringify(r, null, 2))
  }

  const execute = async () => {
    const r = await api('/coding/execute', { method: 'POST', body: { project_id: plan?.project_id || 'new', task, repo_path: repoPath } })
    setOutput(JSON.stringify(r, null, 2))
  }

  const runCmd = async () => {
    const r = await api('/coding/terminal', { method: 'POST', body: { command, cwd: repoPath || '.' } })
    setOutput(`$ ${command}\n${r.stdout || ''}${r.stderr ? '\nSTDERR: ' + r.stderr : ''}\nExit: ${r.return_code}`)
    setHistory(prev => [...prev, { command, result: r }])
    setCommand('')
  }

  const runTests = async () => {
    const r = await api('/coding/test', { method: 'POST', body: { repo_path: repoPath } })
    setOutput(JSON.stringify(r, null, 2))
  }

  const gitCommit = async () => {
    const msg = prompt('Commit message:')
    if (msg) {
      const r = await api('/coding/commit', { method: 'POST', body: { repo_path: repoPath, message: msg } })
      setOutput(JSON.stringify(r, null, 2))
    }
  }

  return (
    <div className="animate-fade">
      <div className="grid-2">
        <div className="card">
          <h3 className="card-title" style={{ marginBottom: 16 }}>🤖 Code Task</h3>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <input className="input" placeholder="Repository path (e.g., C:\projects\myapp)" value={repoPath}
              onChange={e => setRepoPath(e.target.value)} />
            <textarea className="input" placeholder='Task: "Add error handling to the API endpoints" or "Create a new Flask route for user profiles"'
              value={task} onChange={e => setTask(e.target.value)} rows={3} />
            <div style={{ display: 'flex', gap: 10 }}>
              <button className="btn btn-primary" onClick={analyze}>🔍 Analyze</button>
              <button className="btn btn-success" onClick={execute}>⚡ Execute</button>
              <button className="btn btn-secondary" onClick={runTests}><FlaskConical size={14} /> Test</button>
              <button className="btn btn-secondary" onClick={gitCommit}><GitBranch size={14} /> Commit</button>
            </div>
          </div>
        </div>

        <div className="card">
          <h3 className="card-title" style={{ marginBottom: 16 }}><Terminal size={18} /> Terminal</h3>
          <div style={{ display: 'flex', gap: 10, marginBottom: 12 }}>
            <input className="input" placeholder="$ command..." value={command}
              onChange={e => setCommand(e.target.value)} onKeyDown={e => e.key === 'Enter' && runCmd()}
              style={{ fontFamily: 'JetBrains Mono' }} />
            <button className="btn btn-primary" onClick={runCmd}><Play size={14} /></button>
          </div>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 12 }}>
            {['git status', 'git log --oneline -5', 'pip list', 'python --version', 'dir'].map(cmd => (
              <button key={cmd} className="btn btn-sm btn-secondary"
                onClick={() => { setCommand(cmd); api('/coding/terminal', { method: 'POST', body: { command: cmd, cwd: repoPath || '.' } }).then(r => setOutput(`$ ${cmd}\n${r.stdout}`)) }}>
                {cmd}
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="card" style={{ marginTop: 20 }}>
        <div className="card-header">
          <h3 className="card-title">📺 Output</h3>
          <button className="btn btn-sm btn-secondary" onClick={() => setOutput('')}>Clear</button>
        </div>
        <div className="terminal">{output || 'Run a command or task to see output...'}</div>
      </div>

      {history.length > 0 && (
        <div className="card" style={{ marginTop: 20 }}>
          <h3 className="card-title" style={{ marginBottom: 16 }}>📜 History</h3>
          {history.slice(-10).reverse().map((h, i) => (
            <div key={i} style={{ padding: '8px 0', borderBottom: '1px solid var(--border-subtle)', fontSize: 13 }}>
              <span style={{ fontFamily: 'JetBrains Mono', color: 'var(--accent-primary)' }}>$ {h.command}</span>
              <span style={{ marginLeft: 12, color: h.result.success ? 'var(--accent-success)' : 'var(--accent-danger)' }}>
                {h.result.success ? '✓' : '✗'}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
