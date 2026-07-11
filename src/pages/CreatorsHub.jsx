import { useState, useEffect } from 'react'
import { api } from '../utils/api'
import { Video, Sparkles, Image, Edit3, Wand2 } from 'lucide-react'

export default function CreatorsHub() {
  const [prompt, setPrompt] = useState('')
  const [editPrompt, setEditPrompt] = useState('')
  const [aspect, setAspect] = useState('16:9')
  const [mode, setMode] = useState('text_to_video')
  const [jobs, setJobs] = useState([])
  const [result, setResult] = useState(null)
  const [loading, setLoading] = useState(false)
  const [activeJobId, setActiveJobId] = useState(null)
  const [imagePrompt, setImagePrompt] = useState('')
  const [trending, setTrending] = useState([])

  useEffect(() => { loadJobs() }, [])

  const loadJobs = async () => { try { const j = await api('/creators/jobs'); setJobs(j) } catch {} }

  const generate = async () => {
    setLoading(true)
    const r = await api('/creators/generate', {
      method: 'POST',
      body: { topic: prompt, style: 'cinematic', duration: 60, mode, aspect_ratio: aspect }
    })
    setResult(r)
    setActiveJobId(r.job_id)
    setLoading(false)
    loadJobs()
  }

  const editVideo = async () => {
    if (!activeJobId) { alert('Generate a video first'); return }
    setLoading(true)
    const r = await api('/creators/edit', {
      method: 'POST',
      body: { job_id: activeJobId, edit_prompt: editPrompt }
    })
    setResult(r)
    setLoading(false)
    loadJobs()
  }

  const pipelineGenerate = async () => {
    setLoading(true)
    const r = await api('/creators/pipeline', {
      method: 'POST',
      body: { image_prompt: imagePrompt, video_prompt: prompt }
    })
    setResult(r)
    setLoading(false)
    loadJobs()
  }

  const loadTrending = async () => {
    const t = await api('/creators/trending', { method: 'POST', body: { category: 'technology' } })
    setTrending(t)
  }

  return (
    <div className="animate-fade">
      <div className="grid-2">
        <div className="card">
          <h3 className="card-title" style={{ marginBottom: 16 }}>
            <Video size={18} /> Video Generation
          </h3>

          <div style={{ display: 'flex', gap: 8, marginBottom: 16 }}>
            {[
              { id: 'text_to_video', icon: '✏️', label: 'Text→Video' },
              { id: 'image_to_video', icon: '🖼️', label: 'Image→Video' },
              { id: 'pipeline', icon: '🔗', label: 'NB2→Omni' },
            ].map(m => (
              <button key={m.id} className={`btn btn-sm ${mode === m.id ? 'btn-primary' : 'btn-secondary'}`}
                onClick={() => setMode(m.id)}>
                {m.icon} {m.label}
              </button>
            ))}
          </div>

          {mode === 'pipeline' && (
            <div style={{ marginBottom: 12 }}>
              <label style={{ fontSize: 12, color: 'var(--text-muted)', marginBottom: 6, display: 'block' }}>
                <Image size={12} /> Image Prompt (Nano Banana 2)
              </label>
              <input className="input" placeholder="e.g., A futuristic city at sunset, cyberpunk style"
                value={imagePrompt} onChange={e => setImagePrompt(e.target.value)} />
            </div>
          )}

          <textarea className="input" placeholder={
            mode === 'text_to_video' ? 'Describe the video scene: lighting, camera movement, subject, mood...' :
            mode === 'image_to_video' ? 'Describe how to animate the image: motion, effects...' :
            'Describe the video animation for the generated image...'
          } value={prompt} onChange={e => setPrompt(e.target.value)} rows={4} />

          <div style={{ display: 'flex', gap: 10, marginTop: 12, alignItems: 'center' }}>
            <select className="input" style={{ width: 100 }} value={aspect} onChange={e => setAspect(e.target.value)}>
              <option value="16:9">16:9</option>
              <option value="9:16">9:16</option>
            </select>
            <button className="btn btn-primary" onClick={mode === 'pipeline' ? pipelineGenerate : generate} disabled={loading}>
              {loading ? '⏳ Generating...' : '🎬 Generate'}
            </button>
          </div>

          <div style={{ marginTop: 20, padding: '16px', background: 'rgba(108,99,255,0.05)', borderRadius: 12, border: '1px solid var(--border-subtle)' }}>
            <h4 style={{ fontSize: 13, marginBottom: 10, display: 'flex', alignItems: 'center', gap: 8 }}>
              <Edit3 size={14} /> Conversational Edit
            </h4>
            <p style={{ fontSize: 11, color: 'var(--text-muted)', marginBottom: 8 }}>
              Edit the last generated video by describing changes. The AI preserves unchanged elements.
            </p>
            <div style={{ display: 'flex', gap: 10 }}>
              <input className="input" placeholder='e.g., "Make the sky purple and add rain"' value={editPrompt}
                onChange={e => setEditPrompt(e.target.value)} />
              <button className="btn btn-secondary" onClick={editVideo} disabled={!activeJobId || loading}>
                <Wand2 size={14} /> Edit
              </button>
            </div>
          </div>
        </div>

        <div className="card">
          <h3 className="card-title" style={{ marginBottom: 16 }}>📊 Result</h3>
          <div className="terminal" style={{ minHeight: 200 }}>
            {result ? JSON.stringify(result, null, 2) : 'Generate a video to see results...'}
          </div>

          <div style={{ marginTop: 16 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
              <h4 style={{ fontSize: 13 }}>💡 Trending Ideas</h4>
              <button className="btn btn-sm btn-secondary" onClick={loadTrending}>
                <Sparkles size={12} /> Analyze
              </button>
            </div>
            {trending.length > 0 && (
              <div style={{ maxHeight: 200, overflow: 'auto' }}>
                {trending.map((t, i) => (
                  <div key={i} style={{ padding: '8px 0', borderBottom: '1px solid var(--border-subtle)', fontSize: 12 }}>
                    <strong>{t.title || t}</strong>
                    {t.hook && <span style={{ color: 'var(--text-muted)', marginLeft: 8 }}>— {t.hook}</span>}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      <div className="card" style={{ marginTop: 20 }}>
        <div className="card-header">
          <h3 className="card-title">🎞️ Video Jobs</h3>
          <button className="btn btn-sm btn-secondary" onClick={loadJobs}>Refresh</button>
        </div>
        <div className="table-container">
          <table>
            <thead><tr><th>ID</th><th>Topic</th><th>Status</th><th>Output</th><th>Created</th></tr></thead>
            <tbody>
              {jobs.map(j => (
                <tr key={j.id} onClick={() => setActiveJobId(j.id)} style={{ cursor: 'pointer' }}>
                  <td style={{ fontFamily: 'JetBrains Mono', fontSize: 11 }}>{j.id?.slice(0, 8)}</td>
                  <td style={{ maxWidth: 250, overflow: 'hidden', textOverflow: 'ellipsis' }}>{j.topic}</td>
                  <td><span className={`badge badge-${j.status === 'completed' ? 'completed' : j.status === 'failed' ? 'failed' : 'processing'}`}>{j.status}</span></td>
                  <td style={{ fontSize: 11 }}>{j.output_path?.split(/[\\/]/).pop() || '—'}</td>
                  <td style={{ fontSize: 12, color: 'var(--text-muted)' }}>{j.created_at?.slice(0, 19)}</td>
                </tr>
              ))}
              {jobs.length === 0 && <tr><td colSpan={5} style={{ textAlign: 'center', color: 'var(--text-muted)', padding: 30 }}>No video jobs yet</td></tr>}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
