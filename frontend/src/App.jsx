import React, { useCallback, useEffect, useRef, useState } from 'react'
import { api } from './api/client'
import SetupPage from './pages/SetupPage'
import ProfileIcpPage from './pages/ProfileIcpPage'
import ProspectsPage from './pages/ProspectsPage'
import ResearchSignalsPage from './pages/ResearchSignalsPage'
import PipelinePage from './pages/PipelinePage'
import OutreachPage from './pages/OutreachPage'
import RepliesPage from './pages/RepliesPage'
import SystemLogsPage from './pages/SystemLogsPage'

const TABS = [
  { id: 'setup', label: 'Setup' },
  { id: 'profile', label: 'Profile & ICP' },
  { id: 'prospects', label: 'Prospects' },
  { id: 'research', label: 'Research & Signals' },
  { id: 'pipeline', label: 'Pipeline' },
  { id: 'outreach', label: 'Outreach' },
  { id: 'replies', label: 'Replies' },
  { id: 'system', label: 'System & Logs' },
]

export default function App() {
  const [tab, setTab] = useState('setup')
  const [theme, setTheme] = useState(() => localStorage.getItem('harvey-theme') || 'auto')
  const [status, setStatus] = useState(null)
  const [statusError, setStatusError] = useState('')
  const [toast, setToast] = useState(null)
  const toastTimerRef = useRef(null)

  useEffect(() => {
    const root = document.documentElement
    if (theme === 'auto') root.removeAttribute('data-theme')
    else root.setAttribute('data-theme', theme)
    localStorage.setItem('harvey-theme', theme)
  }, [theme])

  const notify = useCallback((message, kind = 'success') => {
    setToast({ message, kind })
    if (toastTimerRef.current) clearTimeout(toastTimerRef.current)
    toastTimerRef.current = setTimeout(() => setToast(null), 4200)
  }, [])

  const refreshStatus = useCallback(async () => {
    try {
      const s = await api.getStatus()
      setStatus(s)
      setStatusError('')
    } catch (err) {
      setStatusError(err?.message || 'Cannot reach local FastAPI server.')
    }
  }, [])

  useEffect(() => {
    refreshStatus()
    const timer = setInterval(refreshStatus, 6000)
    return () => clearInterval(timer)
  }, [refreshStatus])

  const cycleTheme = () => {
    const next = theme === 'auto' ? 'light' : theme === 'light' ? 'dark' : 'auto'
    setTheme(next)
  }

  const ollama = status?.ollama || {}
  const ollamaReady = Boolean(ollama.available && ollama.model_installed)
  const queued = status?.queued_tasks || 0
  const hwTier = status?.hardware?.recommended_tier || 'detecting'

  return (
    <div>
      <header>
        <div className="brand">
          <div className="mark">H</div>
          <div>
            <h1>Harvey Local</h1>
            <div className="tagline">Always Be Closing — Zero-Cost Local AI</div>
          </div>
        </div>

        <div className="header-controls">
          <div className="harvey-status" title="Local Ollama inference status (no external LLMs)">
            <span className={`status-dot ${ollamaReady ? 'running' : 'offline'}`} />
            <span>
              Ollama: {ollama.available ? (ollama.model_installed ? 'ready' : 'model missing') : 'offline'}
            </span>
          </div>
          <div className="harvey-status">
            <span>Model: {status?.active_model || '…'}</span>
          </div>
          <div className="harvey-status">
            <span>Tier: {hwTier}</span>
          </div>
          <div className="harvey-status">
            <span className={`status-dot ${queued > 0 ? 'waiting' : 'running'}`} />
            <span>Queue: {queued}</span>
          </div>
          <button className="icon-btn" onClick={cycleTheme} title="Toggle light / dark / auto theme">
            {theme}
          </button>
          <button className="refresh-btn" onClick={refreshStatus}>Refresh</button>
        </div>
      </header>

      {statusError && (
        <div className="status-banner">
          <div>
            <strong>Local dashboard API unreachable ({statusError}).</strong>{' '}
            Verify <span className="mono">harvey dashboard</span> is running on <span className="mono">127.0.0.1:5555</span>.
          </div>
          <button className="btn btn-secondary btn-sm" onClick={refreshStatus}>Retry</button>
        </div>
      )}

      {status && !statusError && !ollamaReady && (
        <div className="status-banner">
          <div>
            <strong>Local Ollama unavailable — zero cloud fallback active.</strong>{' '}
            {ollama.error || 'Start Ollama (`ollama serve`) and pull your active model.'}{' '}
            Deterministic rule-based workflows remain available; AI tasks are queued automatically ({queued} queued).
          </div>
          <button className="btn btn-secondary btn-sm" onClick={() => setTab('system')}>
            Open System &amp; Queue
          </button>
        </div>
      )}

      <nav>
        {TABS.map((t) => (
          <button
            key={t.id}
            className={tab === t.id ? 'active' : ''}
            onClick={() => setTab(t.id)}
          >
            {t.label}
            {t.id === 'system' && queued > 0 && <span className="nav-count">{queued}</span>}
            {t.id === 'outreach' && (status?.counts?.drafts || 0) > 0 && (
              <span className="nav-count">{status.counts.drafts}</span>
            )}
          </button>
        ))}
      </nav>

      <main>
        {tab === 'setup' && <SetupPage status={status} onRefresh={refreshStatus} notify={notify} onNavigate={setTab} />}
        {tab === 'profile' && <ProfileIcpPage onRefresh={refreshStatus} notify={notify} />}
        {tab === 'prospects' && <ProspectsPage onRefresh={refreshStatus} notify={notify} />}
        {tab === 'research' && <ResearchSignalsPage onRefresh={refreshStatus} notify={notify} />}
        {tab === 'pipeline' && <PipelinePage onRefresh={refreshStatus} notify={notify} onNavigate={setTab} />}
        {tab === 'outreach' && <OutreachPage onRefresh={refreshStatus} notify={notify} />}
        {tab === 'replies' && <RepliesPage onRefresh={refreshStatus} notify={notify} />}
        {tab === 'system' && <SystemLogsPage status={status} onRefresh={refreshStatus} notify={notify} />}
      </main>

      {toast && <div className={`toast ${toast.kind}`}>{toast.message}</div>}
    </div>
  )
}
