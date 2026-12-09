import React, { useEffect, useState } from 'react'
import { api } from '../api/client'

export default function SystemLogsPage({ status, onRefresh, notify }) {
  const [logs, setLogs] = useState([])
  const [stats, setStats] = useState({})
  const [queue, setQueue] = useState([])
  const [hardware, setHardware] = useState(null)
  const [tiers, setTiers] = useState({})
  const [modelInput, setModelInput] = useState('')
  const [busy, setBusy] = useState('')

  const load = async () => {
    const [lRes, qRes, hRes] = await Promise.all([
      api.getLogs(120),
      api.getQueue(),
      api.getHardware(),
    ])
    setLogs(lRes.logs || [])
    setStats(lRes.stats || {})
    setQueue(qRes.tasks || [])
    setHardware(hRes.hardware)
    setTiers(hRes.tiers || {})
    if (!modelInput && status?.active_model) setModelInput(status.active_model)
  }

  useEffect(() => {
    load().catch((e) => notify(e.message, 'error'))
  }, [])

  useEffect(() => {
    if (!modelInput && status?.active_model) setModelInput(status.active_model)
  }, [status?.active_model])

  const handleModelSwitch = async (pullViaCli = false) => {
    if (!modelInput.trim()) return
    setBusy(pullViaCli ? 'pull' : 'switch')
    try {
      const res = await api.setModel(modelInput.trim(), pullViaCli)
      await load()
      await onRefresh()
      notify(pullViaCli ? `Pulled & activated ${res.active_model}` : `Active model set to ${res.active_model}`)
    } catch (err) {
      notify(err.message, 'error')
    } finally {
      setBusy('')
    }
  }

  const handleDrainQueue = async () => {
    setBusy('drain')
    try {
      const res = await api.drainQueue()
      await load()
      await onRefresh()
      if (res.skipped_reason) {
        notify(res.skipped_reason, 'warn')
      } else {
        notify(`Drained queue: ${res.processed} done, ${res.requeued} requeued, ${res.failed} failed`)
      }
    } catch (err) {
      notify(err.message, 'error')
    } finally {
      setBusy('')
    }
  }

  const ollama = status?.ollama || {}

  return (
    <div>
      <div className="section-head">
        <div>
          <h2>System, Hardware &amp; Local Inference Logs</h2>
          <p>Zero-cost verification console: inspect detected hardware tiers, switch/pull local Qwen3 models via Ollama CLI, drain queued tasks, and audit every local model request.</p>
        </div>
      </div>

      <div className="stats-grid">
        <div className="stat-card"><div className="label">Total Local Calls</div><div className="value">{stats.total_calls || 0}</div></div>
        <div className="stat-card"><div className="label">Succeeded</div><div className="value" style={{ color: 'var(--s-good)' }}>{stats.ok_calls || 0}</div></div>
        <div className="stat-card"><div className="label">Prompt Tokens</div><div className="value">{stats.prompt_tokens || 0}</div></div>
        <div className="stat-card"><div className="label">Output Tokens</div><div className="value">{stats.output_tokens || 0}</div></div>
        <div className="stat-card"><div className="label">Avg Latency</div><div className="value">{stats.avg_latency_ms || 0}ms</div></div>
      </div>

      <div className="form-row" style={{ alignItems: 'stretch' }}>
        <div className="card" style={{ flex: 1 }}>
          <h3>Local Model &amp; Ollama CLI Control</h3>
          <div className="figures" style={{ marginBottom: 14 }}>
            <div className="figure"><span className="k">Ollama Host</span><span className="v">{ollama.host || 'http://127.0.0.1:11434'}</span></div>
            <div className="figure"><span className="k">Status</span><span className="v">{ollama.available ? 'Online' : 'Offline'}</span></div>
            <div className="figure"><span className="k">CLI Binary</span><span className="v" style={{ fontSize: 11 }}>{ollama.cli_path || 'not found'}</span></div>
            <div className="figure"><span className="k">Embeddings</span><span className="v" style={{ fontSize: 11 }}>{status?.embeddings?.mode || '—'} ({status?.embeddings?.ready ? 'cached' : 'not cached'})</span></div>
          </div>
          <div className="form-group">
            <label className="form-label">Active Model (installed: {(ollama.models || []).join(', ') || 'none'})</label>
            <input className="form-input mono" value={modelInput} onChange={(e) => setModelInput(e.target.value)} placeholder="qwen3:4b" />
          </div>
          <div className="btn-group">
            <button className="btn btn-primary btn-sm" onClick={() => handleModelSwitch(false)} disabled={!!busy}>Set Active Model</button>
            <button className="btn btn-secondary btn-sm" onClick={() => handleModelSwitch(true)} disabled={!!busy}>
              {busy === 'pull' ? 'Pulling via CLI…' : 'Pull via `ollama pull` CLI'}
            </button>
          </div>
        </div>

        <div className="card" style={{ flex: 1 }}>
          <h3>Hardware Awareness &amp; Tier Rules</h3>
          {hardware && (
            <div className="figures">
              <div className="figure"><span className="k">OS / Arch</span><span className="v">{hardware.os} ({hardware.arch})</span></div>
              <div className="figure"><span className="k">RAM</span><span className="v">{hardware.ram_available_gb} / {hardware.ram_total_gb} GB free</span></div>
              <div className="figure"><span className="k">GPU</span><span className="v" style={{ fontSize: 11.5 }}>{hardware.gpu_name} ({hardware.gpu_vram_gb} GB)</span></div>
              <div className="figure"><span className="k">Recommended Tier</span><span className="v">{hardware.recommended_tier_label}</span></div>
              <div className="figure"><span className="k">Recommended Model</span><span className="v">{hardware.recommended_model} ({hardware.model_licence})</span></div>
            </div>
          )}
          <div className="pill-list" style={{ marginTop: 12 }}>
            {Object.entries(tiers).map(([k, t]) => (
              <span key={k} className="pill">{k}: {t.recommended_model}</span>
            ))}
          </div>
        </div>
      </div>

      <div className="subhead" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <span>Task Queue ({queue.length})</span>
        <button className="btn btn-secondary btn-sm" onClick={handleDrainQueue} disabled={!!busy}>
          {busy === 'drain' ? 'Draining…' : 'Drain Queue Now'}
        </button>
      </div>
      <div className="table-card">
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>Task</th>
              <th>Status</th>
              <th className="num">Attempts</th>
              <th>Error / Result</th>
              <th>Updated</th>
            </tr>
          </thead>
          <tbody>
            {queue.map((t) => (
              <tr key={t.id}>
                <td className="mono">{t.id}</td>
                <td className="mono">{t.task_type}</td>
                <td><span className={`badge ${t.status === 'done' ? 't-good' : t.status === 'queued' ? 't-waiting' : t.status === 'failed' ? 't-bad' : 't-active'}`}>{t.status}</span></td>
                <td className="num">{t.attempts}/{t.max_attempts}</td>
                <td style={{ fontSize: 12 }}>{t.error || JSON.stringify(t.result)}</td>
                <td className="mono muted" style={{ fontSize: 11.5 }}>{t.updated_at}</td>
              </tr>
            ))}
            {queue.length === 0 && (
              <tr><td colSpan={6} className="muted">Task queue is empty. When Ollama stops, AI tasks queue here automatically.</td></tr>
            )}
          </tbody>
        </table>
      </div>

      <div className="subhead">Traceable Local Inference Log (`data/logs/inference.jsonl`)</div>
      <div className="table-card">
        <table>
          <thead>
            <tr>
              <th>Timestamp</th>
              <th>Task</th>
              <th>Model</th>
              <th>Host</th>
              <th>Transport</th>
              <th className="num">Prompt</th>
              <th className="num">Output</th>
              <th className="num">Latency</th>
              <th>OK</th>
            </tr>
          </thead>
          <tbody>
            {logs.map((l) => (
              <tr key={l.id}>
                <td className="mono muted" style={{ fontSize: 11.5 }}>{l.ts}</td>
                <td className="mono">{l.task}</td>
                <td className="mono">{l.model || '—'}</td>
                <td className="mono">{l.host}</td>
                <td className="mono">{l.transport}</td>
                <td className="num">{l.prompt_tokens}</td>
                <td className="num">{l.output_tokens}</td>
                <td className="num">{l.latency_ms}ms</td>
                <td>
                  <span className={`badge ${l.ok ? 't-good' : 't-bad'}`}>{l.ok ? 'OK' : 'ERR'}</span>
                  {l.error && <div className="muted" style={{ fontSize: 11 }}>{l.error}</div>}
                </td>
              </tr>
            ))}
            {logs.length === 0 && (
              <tr><td colSpan={9} className="muted">No local inference calls logged yet.</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}
