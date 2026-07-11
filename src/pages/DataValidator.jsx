import { useState, useEffect } from 'react'
import { api } from '../utils/api'
import { Database, Search, Zap, CheckCircle } from 'lucide-react'

export default function DataValidator() {
  const [sourceUrl, setSourceUrl] = useState('')
  const [targetUrl, setTargetUrl] = useState('')
  const [rules, setRules] = useState('')
  const [nlQuery, setNlQuery] = useState('')
  const [dbUrl, setDbUrl] = useState('')
  const [result, setResult] = useState(null)
  const [status, setStatus] = useState(null)
  const [loading, setLoading] = useState(false)

  useEffect(() => { loadStatus() }, [])

  const loadStatus = async () => { try { setStatus(await api('/valetl/status')) } catch {} }

  const validate = async () => {
    setLoading(true)
    const r = await api('/valetl/validate', {
      method: 'POST', body: {
        rules, source_url: sourceUrl, target_url: targetUrl,
        name: 'KARYA Validation'
      }
    })
    setResult(r); setLoading(false)
  }

  const discoverSchema = async (url) => {
    setLoading(true)
    const r = await api('/valetl/schema', { method: 'POST', body: { db_url: url } })
    setResult(r); setLoading(false)
  }

  const aiQuery = async () => {
    setLoading(true)
    const r = await api('/valetl/ai-query', { method: 'POST', body: { query: nlQuery, db_url: dbUrl } })
    setResult(r); setLoading(false)
  }

  const migrationValidation = async () => {
    setLoading(true)
    const r = await api('/valetl/validate-migration', {
      method: 'POST', body: { source_url: sourceUrl, target_url: targetUrl, description: rules || 'Full migration validation' }
    })
    setResult(r); setLoading(false)
  }

  return (
    <div className="animate-fade">
      <div className="stats-grid" style={{ marginBottom: 24 }}>
        <div className="stat-card">
          <div className="stat-label">ValETL</div>
          <div className="stat-value" style={{ fontSize: 16 }}>{status?.running ? '✅ Running' : '⏳ Offline'}</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Capabilities</div>
          <div className="stat-value" style={{ fontSize: 14 }}>Schema · Rules · SQL · Migrate</div>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <h3 className="card-title" style={{ marginBottom: 16 }}>
            <Database size={18} /> ETL Validation
          </h3>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div>
              <label style={{ fontSize: 11, color: 'var(--text-muted)' }}>Source Database URL</label>
              <input className="input" placeholder="postgresql://user:pass@localhost:5432/source_db"
                value={sourceUrl} onChange={e => setSourceUrl(e.target.value)} />
            </div>
            <div>
              <label style={{ fontSize: 11, color: 'var(--text-muted)' }}>Target Database URL</label>
              <input className="input" placeholder="postgresql://user:pass@localhost:5432/target_db"
                value={targetUrl} onChange={e => setTargetUrl(e.target.value)} />
            </div>
            <div>
              <label style={{ fontSize: 11, color: 'var(--text-muted)' }}>Business Rules (natural language)</label>
              <textarea className="input" placeholder={'1. All records from source should exist in target\n2. Email addresses in lowercase\n3. Row counts should match'}
                value={rules} onChange={e => setRules(e.target.value)} rows={4} />
            </div>
            <div style={{ display: 'flex', gap: 10 }}>
              <button className="btn btn-primary" onClick={validate} disabled={loading}>
                <CheckCircle size={14} /> Validate ETL
              </button>
              <button className="btn btn-success" onClick={migrationValidation} disabled={loading}>
                <Zap size={14} /> Auto-Validate Migration
              </button>
              <button className="btn btn-secondary" onClick={() => discoverSchema(sourceUrl)}>
                📋 Discover Schema
              </button>
            </div>
          </div>

          <div style={{ marginTop: 20, padding: '16px', background: 'rgba(108,99,255,0.05)', borderRadius: 12, border: '1px solid var(--border-subtle)' }}>
            <h4 style={{ fontSize: 13, marginBottom: 10, display: 'flex', alignItems: 'center', gap: 8 }}>
              <Search size={14} /> AI SQL Query
            </h4>
            <p style={{ fontSize: 11, color: 'var(--text-muted)', marginBottom: 8 }}>
              Describe what you want to query in natural language. AI generates and executes the SQL.
            </p>
            <input className="input" placeholder="Database URL" value={dbUrl}
              onChange={e => setDbUrl(e.target.value)} style={{ marginBottom: 8 }} />
            <div style={{ display: 'flex', gap: 10 }}>
              <input className="input" placeholder='e.g., "Show me all customers with orders > $1000"' value={nlQuery}
                onChange={e => setNlQuery(e.target.value)} />
              <button className="btn btn-primary" onClick={aiQuery} disabled={loading}>
                🤖 Query
              </button>
            </div>
          </div>
        </div>

        <div className="card">
          <h3 className="card-title" style={{ marginBottom: 16 }}>📊 Result</h3>
          <div className="terminal" style={{ minHeight: 400 }}>
            {result ? JSON.stringify(result, null, 2) : 'Run a validation or query to see results...'}
          </div>
          <div style={{ marginTop: 12 }}>
            <button className="btn btn-sm btn-secondary" onClick={() => api('/valetl/start', { method: 'POST' }).then(loadStatus)}>
              🚀 Start ValETL Server
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
