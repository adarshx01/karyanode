const API = '/api'
const WS_URL = `${location.protocol === 'https:' ? 'wss:' : 'ws:'}//${location.host}/ws`

export async function api(path, options = {}) {
  const res = await fetch(`${API}${path}`, {
    headers: { 'Content-Type': 'application/json', ...options.headers },
    ...options,
    body: options.body ? JSON.stringify(options.body) : undefined,
  })
  return res.json()
}

export function createWebSocket(onMessage, onOpen, onClose) {
  const ws = new WebSocket(WS_URL)
  ws.onmessage = (e) => {
    try { onMessage(JSON.parse(e.data)) } catch { onMessage(e.data) }
  }
  ws.onopen = () => onOpen?.()
  ws.onclose = () => { onClose?.(); setTimeout(() => createWebSocket(onMessage, onOpen, onClose), 3000) }
  ws.onerror = () => ws.close()
  return ws
}

// Voice input using Web Speech API
export function startVoiceInput(onResult, onEnd) {
  if (!('webkitSpeechRecognition' in window || 'SpeechRecognition' in window)) {
    alert('Voice input not supported in this browser')
    return null
  }
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition
  const recognition = new SR()
  recognition.continuous = false
  recognition.interimResults = true
  recognition.lang = 'en-IN'
  recognition.onresult = (e) => {
    const transcript = Array.from(e.results).map(r => r[0].transcript).join('')
    onResult(transcript, e.results[0].isFinal)
  }
  recognition.onend = () => onEnd?.()
  recognition.start()
  return recognition
}
