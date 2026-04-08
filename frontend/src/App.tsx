import React, { useState, useEffect, useRef, useCallback } from 'react'
import { QueryClient, QueryClientProvider, useQuery } from '@tanstack/react-query'
import axios from 'axios'
import toast, { Toaster } from 'react-hot-toast'
import './App.css'

const API = process.env.REACT_APP_API_URL || ''
const qc = new QueryClient({ defaultOptions: { queries: { retry: 1 } } })

interface CareEvent {
  id: string
  type: string
  event_type: string
  description: string
  severity: string
  ts: string
}

interface AgentResults {
  health_agent?: any
  schedule_agent?: any
  journal_agent?: any
  crisis_agent?: any
}

interface OrchestratorResult {
  success: boolean
  response: string
  agent_results: AgentResults
  patient_id: string
}

const AGENTS = ['Health', 'Schedule', 'Journal', 'Crisis']

const QUICK_FILLS = [
  'Missed blood pressure medication this morning',
  'Had a fall — no visible injury',
  'Confused and disoriented since yesterday',
  'Cardiology appointment next Thursday',
  'Chest pain — monitoring closely',
]

function AgentPill({ name, active }: { name: string; active: boolean }) {
  return (
    <span className={`agent-pill${active ? ' active' : ''}`}>
      {name}
    </span>
  )
}

function AgentResultCard({ name, data }: { name: string; data: any }) {
  if (!data) return null
  const summaries: Record<string, string> = {
    health_agent: data.event_type
      ? `Logged ${data.event_type} · ${data.severity || 'normal'} severity${data.pattern_alert ? ' · PATTERN ALERT' : ''}`
      : JSON.stringify(data).slice(0, 80),
    schedule_agent: data.recommendation
      ? `${data.recommendation}${data.reminder_created ? ' · reminder created' : ''}`
      : JSON.stringify(data).slice(0, 80),
    journal_agent: data.journaled
      ? `Entry saved · ${new Date().toLocaleTimeString()}`
      : JSON.stringify(data).slice(0, 80),
    crisis_agent: data.summary
      ? data.summary
      : JSON.stringify(data).slice(0, 80),
  }
  const labels: Record<string, string> = {
    health_agent: 'Health',
    schedule_agent: 'Schedule',
    journal_agent: 'Journal',
    crisis_agent: 'Crisis',
  }
  return (
    <div className="agent-result-card">
      <div className="ar-name">{labels[name] || name}</div>
      <div className="ar-text">{summaries[name] || JSON.stringify(data).slice(0, 80)}</div>
    </div>
  )
}

function Timeline({ patientId }: { patientId: string }) {
  const { data, isLoading } = useQuery({
    queryKey: ['timeline', patientId],
    queryFn: () => axios.get(`${API}/api/patients/${patientId}/timeline`).then(r => r.data),
    refetchInterval: 8000,
  })

  if (isLoading) return <p style={{ color: '#9e9a93', fontSize: 13 }}>Loading...</p>

  const events: CareEvent[] = data?.events || []

  if (events.length === 0) {
    return (
      <div className="tl-empty">
        No events yet — log your first care event above.
      </div>
    )
  }

  return (
    <div>
      {events.slice(0, 25).map(e => (
        <div
          key={e.id}
          className={`tl-item severity-${e.severity || 'normal'} type-${e.type}`}
        >
          <div className="tl-top">
            <span className="tl-type">{e.event_type || e.type}</span>
            <span className="tl-date">
              {e.ts ? new Date(e.ts).toLocaleDateString('en-IN', {
                day: 'numeric', month: 'short', year: 'numeric'
              }) : ''}
            </span>
          </div>
          <div className="tl-desc">{e.description}</div>
          {e.severity && e.severity !== 'normal' && (
            <span className={`severity-pill ${e.severity}`}>{e.severity}</span>
          )}
        </div>
      ))}
    </div>
  )
}

function StatsBar({ patientId }: { patientId: string }) {
  const { data } = useQuery({
    queryKey: ['timeline', patientId],
    queryFn: () => axios.get(`${API}/api/patients/${patientId}/timeline`).then(r => r.data),
  })

  const events: CareEvent[] = data?.events || []
  const thisWeek = events.filter(e => {
    const d = new Date(e.ts)
    return Date.now() - d.getTime() < 7 * 24 * 60 * 60 * 1000
  })
  const missedMeds = events.filter(e => e.event_type === 'missed_medication')
  const highSev = events.filter(e => ['high', 'critical'].includes(e.severity))

  return (
    <div className="stats">
      <div className="stat">
        <div className="stat-label">Events this week</div>
        <div className="stat-value">{thisWeek.length}</div>
        <div className="stat-sub">last 7 days</div>
      </div>
      <div className={`stat${missedMeds.length >= 2 ? ' warn' : ''}`}>
        <div className="stat-label">Missed meds (30d)</div>
        <div className="stat-value">{missedMeds.length}</div>
        <div className="stat-sub">{missedMeds.length >= 2 ? 'needs attention' : 'on track'}</div>
      </div>
      <div className={`stat${highSev.length > 0 ? ' warn' : ''}`}>
        <div className="stat-label">High severity</div>
        <div className="stat-value">{highSev.length}</div>
        <div className="stat-sub">last 30 days</div>
      </div>
      <div className="stat">
        <div className="stat-label">Total events</div>
        <div className="stat-value">{events.length}</div>
        <div className="stat-sub">all time</div>
      </div>
    </div>
  )
}

function Dashboard({ patientId }: { patientId: string }) {
  const [input, setInput] = useState('')
  const [isProcessing, setIsProcessing] = useState(false)
  const [activeAgents, setActiveAgents] = useState<string[]>([])
  const [result, setResult] = useState<OrchestratorResult | null>(null)
  const wsRef = useRef<WebSocket | null>(null)
  const qcRef = useRef(qc)

  const wsUrl = API.replace('https://', 'wss://').replace('http://', 'ws://')

  useEffect(() => {
    let ws: WebSocket
    let retryTimer: ReturnType<typeof setTimeout>

    const connect = () => {
      try {
        ws = new WebSocket(`${wsUrl}/ws/${patientId}`)
        wsRef.current = ws

        ws.onmessage = (e: MessageEvent) => {
          const data = JSON.parse(e.data)
          if (data.type === 'thinking') {
            setActiveAgents(AGENTS)
          } else if (data.type === 'result') {
            setIsProcessing(false)
            setActiveAgents([])
            setResult(data as OrchestratorResult)
            qcRef.current.invalidateQueries({ queryKey: ['timeline'] })
            toast.dismiss('processing')
            toast.success('All agents responded')
          } else if (data.type === 'error') {
            setIsProcessing(false)
            setActiveAgents([])
            toast.dismiss('processing')
            toast.error(data.message || 'Something went wrong')
          }
        }
        ws.onclose = () => {
          retryTimer = setTimeout(connect, 3000)
        }
      } catch (err) {
        retryTimer = setTimeout(connect, 3000)
      }
    }

    connect()
    return () => {
      ws?.close()
      clearTimeout(retryTimer)
    }
  }, [patientId, wsUrl])

  const submitHTTP = useCallback(async (message: string) => {
    try {
      const res = await axios.post(`${API}/api/care/process`, {
        message,
        patient_id: patientId,
      })
      setResult(res.data)
      qcRef.current.invalidateQueries({ queryKey: ['timeline'] })
      toast.dismiss('processing')
      toast.success('All agents responded')
    } catch (err: any) {
      toast.dismiss('processing')
      toast.error(err?.response?.data?.detail || 'Failed to reach backend')
    } finally {
      setIsProcessing(false)
      setActiveAgents([])
    }
  }, [patientId])

  const handleSend = useCallback(() => {
    if (!input.trim() || isProcessing) return
    const message = input.trim()
    setInput('')
    setResult(null)
    setIsProcessing(true)
    setActiveAgents(AGENTS)
    toast.loading('Agents coordinating...', { id: 'processing' })

    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ message }))
    } else {
      submitHTTP(message)
    }
  }, [input, isProcessing, submitHTTP])

  const handleKey = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSend()
    }
  }

  return (
    <>
      <StatsBar patientId={patientId} />

      <div className="input-card">
        <div className="section-label">Log a care event</div>

        <div className="agents-row">
          {AGENTS.map(a => (
            <AgentPill key={a} name={a} active={activeAgents.length > 0} />
          ))}
          {isProcessing && (
            <span style={{ fontSize: 11, color: '#9e9a93', alignSelf: 'center' }}>
              <span className="loading-dots">coordinating</span>
            </span>
          )}
        </div>

        <div className="input-row">
          <textarea
            className="care-input"
            value={input}
            onChange={e => setInput(e.target.value)}
            onKeyDown={handleKey}
            disabled={isProcessing}
            placeholder="Describe what happened — e.g. Dad fell yesterday, seemed confused this morning, has neurology next week..."
            rows={3}
          />
          <button
            className="send-btn"
            onClick={handleSend}
            disabled={isProcessing || !input.trim()}
          >
            {isProcessing ? 'Running...' : 'Send →'}
          </button>
        </div>

        <div className="quick-row">
          {QUICK_FILLS.map(q => (
            <button key={q} className="quick-chip" onClick={() => setInput(q)}>
              {q}
            </button>
          ))}
        </div>

        {result && (
          <div className="response-box">
            <div className="response-header">CareThread — {Object.keys(result.agent_results || {}).length} agents responded</div>
            <div className="response-text">{result.response}</div>
            {result.agent_results && Object.keys(result.agent_results).length > 0 && (
              <details>
                <summary>Agent details</summary>
                <div className="agent-grid" style={{ marginTop: 10 }}>
                  {Object.entries(result.agent_results).map(([k, v]) => (
                    <AgentResultCard key={k} name={k} data={v} />
                  ))}
                </div>
              </details>
            )}
          </div>
        )}
      </div>

      <div className="timeline-card">
        <div className="section-label">Recent events</div>
        <Timeline patientId={patientId} />
      </div>
    </>
  )
}

function App() {
  const [tab, setTab] = useState<'dashboard' | 'timeline'>('dashboard')
  const patientId = 'demo-patient-001'

  return (
    <QueryClientProvider client={qc}>
      <Toaster
        position="top-right"
        toastOptions={{
          style: { fontSize: 13, fontFamily: 'inherit', borderRadius: 8 }
        }}
      />
      <div className="app">
        <header className="header">
          <div className="logo">
            <div className="logo-mark">CT</div>
            <div>
              <div className="logo-name">CareThread</div>
              <div className="logo-sub">multi-agent care coordinator</div>
            </div>
          </div>
          <nav className="nav">
            {(['dashboard', 'timeline'] as const).map(t => (
              <button
                key={t}
                className={`nav-btn${tab === t ? ' active' : ''}`}
                onClick={() => setTab(t)}
              >
                {t.charAt(0).toUpperCase() + t.slice(1)}
              </button>
            ))}
          </nav>
        </header>

        <main className="main">
          <div className="patient-bar">
            <div className="patient-info">
              <div className="avatar">P</div>
              <div>
                <div className="patient-name">Demo Patient</div>
                <div className="patient-meta">Patient ID: {patientId}</div>
              </div>
            </div>
            <div className="risk-badge">Active monitoring</div>
          </div>

          {tab === 'dashboard' && <Dashboard patientId={patientId} />}
          {tab === 'timeline' && (
            <div className="timeline-card">
              <div className="section-label">Full care timeline</div>
              <Timeline patientId={patientId} />
            </div>
          )}
        </main>
      </div>
    </QueryClientProvider>
  )
}

export default App
