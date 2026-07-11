import { useState, useEffect } from 'react'
import { api } from '../utils/api'
import { Brain, Play, Eye, FolderOpen } from 'lucide-react'

const TASKS = {
  classification: ["resnet", "efficientnet", "vgg", "inception", "mobilenet", "densenet", "vit", "convnext"],
  detection: ["yolov3", "yolov4", "yolov5", "yolov8", "fasterrcnn", "ssd", "retinanet", "efficientdet", "detr", "maskrcnn"],
  segmentation: ["unet", "deeplabv3", "pspnet", "segnet", "fcn", "maskrcnn", "yolact", "segformer", "mask2former"]
}

export default function ModelTraining() {
  const [task, setTask] = useState('classification')
  const [model, setModel] = useState('resnet')
  const [datasetPath, setDatasetPath] = useState('')
  const [epochs, setEpochs] = useState(50)
  const [imgSize, setImgSize] = useState(640)
  const [batchSize, setBatchSize] = useState(16)
  const [lr, setLr] = useState(0.001)
  const [optimizer, setOptimizer] = useState('adam')
  const [nlRequest, setNlRequest] = useState('')
  const [result, setResult] = useState(null)
  const [jobs, setJobs] = useState([])
  const [status, setStatus] = useState(null)
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    loadStatus(); loadJobs()
  }, [])

  const loadStatus = async () => { try { setStatus(await api('/training/status')) } catch {} }
  const loadJobs = async () => { try { setJobs(await api('/training/jobs')) } catch {} }

  const plan = async () => {
    setLoading(true)
    const r = await api('/training/plan', { method: 'POST', body: { request: nlRequest } })
    setResult(r)
    setLoading(false)
  }

  const train = async () => {
    setLoading(true)
    const r = await api('/training/train', {
      method: 'POST', body: {
        task, model, dataset_path: datasetPath,
        epochs, image_size: imgSize, batch_size: batchSize,
        learning_rate: lr, optimizer
      }
    })
    setResult(r); setLoading(false); loadJobs()
  }

  const infer = async () => {
    const path = prompt('Path to image for inference:')
    if (!path) return
    const r = await api('/training/infer', { method: 'POST', body: { image_path: path } })
    setResult(r)
  }

  return (
    <div className="animate-fade">
      <div className="stats-grid" style={{ marginBottom: 24 }}>
        <div className="stat-card">
          <div className="stat-label">StratifyLabs</div>
          <div className="stat-value" style={{ fontSize: 16 }}>{status?.running ? '✅ Running' : '⏳ Not Running'}</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Tasks</div>
          <div className="stat-value">{Object.keys(TASKS).length}</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Models</div>
          <div className="stat-value">{Object.values(TASKS).flat().length}</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Jobs</div>
          <div className="stat-value">{jobs.length}</div>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <h3 className="card-title" style={{ marginBottom: 16 }}>
            <Brain size={18} /> AI Training Planner
          </h3>
          <textarea className="input" placeholder='e.g., "Train a YOLOv8 model on my pothole detection dataset at C:\data\potholes with 100 epochs"'
            value={nlRequest} onChange={e => setNlRequest(e.target.value)} rows={3} />
          <button className="btn btn-primary" onClick={plan} disabled={loading} style={{ marginTop: 12 }}>
            {loading ? '⏳...' : '🧠 Plan Training'}
          </button>

          <div style={{ marginTop: 20, borderTop: '1px solid var(--border-subtle)', paddingTop: 16 }}>
            <h4 style={{ fontSize: 13, marginBottom: 12 }}>Manual Configuration</h4>
            <div className="grid-2" style={{ gap: 10 }}>
              <div>
                <label style={{ fontSize: 11, color: 'var(--text-muted)' }}>Task</label>
                <select className="input" value={task} onChange={e => { setTask(e.target.value); setModel(TASKS[e.target.value][0]) }}>
                  {Object.keys(TASKS).map(t => <option key={t} value={t}>{t}</option>)}
                </select>
              </div>
              <div>
                <label style={{ fontSize: 11, color: 'var(--text-muted)' }}>Model</label>
                <select className="input" value={model} onChange={e => setModel(e.target.value)}>
                  {TASKS[task].map(m => <option key={m} value={m}>{m}</option>)}
                </select>
              </div>
              <div style={{ gridColumn: '1/-1' }}>
                <label style={{ fontSize: 11, color: 'var(--text-muted)' }}>Dataset Path</label>
                <input className="input" placeholder="C:\data\my_dataset" value={datasetPath}
                  onChange={e => setDatasetPath(e.target.value)} />
              </div>
              <div>
                <label style={{ fontSize: 11, color: 'var(--text-muted)' }}>Epochs</label>
                <input className="input" type="number" value={epochs} onChange={e => setEpochs(+e.target.value)} />
              </div>
              <div>
                <label style={{ fontSize: 11, color: 'var(--text-muted)' }}>Image Size</label>
                <input className="input" type="number" value={imgSize} onChange={e => setImgSize(+e.target.value)} />
              </div>
              <div>
                <label style={{ fontSize: 11, color: 'var(--text-muted)' }}>Batch Size</label>
                <input className="input" type="number" value={batchSize} onChange={e => setBatchSize(+e.target.value)} />
              </div>
              <div>
                <label style={{ fontSize: 11, color: 'var(--text-muted)' }}>Learning Rate</label>
                <input className="input" type="number" step="0.0001" value={lr} onChange={e => setLr(+e.target.value)} />
              </div>
            </div>
            <div style={{ display: 'flex', gap: 10, marginTop: 12 }}>
              <button className="btn btn-success" onClick={train} disabled={loading}>
                <Play size={14} /> Start Training
              </button>
              <button className="btn btn-secondary" onClick={infer}>
                <Eye size={14} /> Run Inference
              </button>
              <button className="btn btn-secondary" onClick={() => api('/training/start', { method: 'POST' }).then(loadStatus)}>
                🚀 Start StratifyLabs
              </button>
            </div>
          </div>
        </div>

        <div className="card">
          <h3 className="card-title" style={{ marginBottom: 16 }}>📊 Result</h3>
          <div className="terminal" style={{ minHeight: 300 }}>
            {result ? JSON.stringify(result, null, 2) : 'Plan or start a training job to see results...'}
          </div>
        </div>
      </div>

      {jobs.length > 0 && (
        <div className="card" style={{ marginTop: 20 }}>
          <div className="card-header">
            <h3 className="card-title">📋 Training Jobs</h3>
            <button className="btn btn-sm btn-secondary" onClick={loadJobs}>Refresh</button>
          </div>
          <div className="table-container">
            <table>
              <thead><tr><th>ID</th><th>Task</th><th>Model</th><th>Epochs</th><th>Status</th><th>Created</th></tr></thead>
              <tbody>
                {jobs.map(j => (
                  <tr key={j.id}>
                    <td style={{ fontFamily: 'JetBrains Mono', fontSize: 11 }}>{j.id?.slice(0, 8)}</td>
                    <td>{j.task}</td>
                    <td><strong>{j.model_name}</strong></td>
                    <td>{j.epochs}</td>
                    <td><span className={`badge badge-${j.status === 'completed' ? 'completed' : j.status === 'failed' ? 'failed' : 'processing'}`}>{j.status}</span></td>
                    <td style={{ fontSize: 12 }}>{j.created_at?.slice(0, 19)}</td>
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
