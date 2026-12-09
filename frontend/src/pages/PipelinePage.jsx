import React, { useEffect, useState } from 'react'
import { api } from '../api/client'
import { MethodBadge, TierBadge } from '../components/Badges'

export default function PipelinePage({ onRefresh, notify, onNavigate }) {
  const [products, setProducts] = useState([])
  const [productFilter, setProductFilter] = useState('')
  const [bestOnly, setBestOnly] = useState(true)
  const [rows, setRows] = useState([])
  const [tiers, setTiers] = useState({ A: 0, B: 0, C: 0 })
  const [limit, setLimit] = useState(8)
  const [busy, setBusy] = useState('')

  const load = async (pid = productFilter, bo = bestOnly) => {
    const [pRes, pipeRes] = await Promise.all([
      api.getProducts(),
      api.getPipeline(pid, bo),
    ])
    setProducts(pRes.products || [])
    setRows(pipeRes.pipeline || [])
    setTiers(pipeRes.tiers || { A: 0, B: 0, C: 0 })
  }

  useEffect(() => {
    load().catch((e) => notify(e.message, 'error'))
  }, [])

  const runScoring = async (mode) => {
    setBusy(mode)
    try {
      const res = await api.runScoring({ product_id: productFilter || null, limit: Number(limit) || 8, mode })
      await load()
      await onRefresh()
      notify(`Scored ${res.count} prospect-product pairs (${res.mode})`)
    } catch (err) {
      if (err.status === 503 && err.detail?.queued_task_id) {
        await onRefresh()
        notify(`Ollama down — scoring queued (${err.detail.queued_task_id})`, 'warn')
      } else {
        notify(err.message, 'error')
      }
    } finally {
      setBusy('')
    }
  }

  const handleDraftForPair = async (row) => {
    setBusy(`draft-${row.id}`)
    try {
      await api.generateEmail({ prospect_id: row.prospect_id, product_id: row.product_id })
      await onRefresh()
      notify(`Drafted email for ${row.company_name} (${row.product_name})`)
      onNavigate('outreach')
    } catch (err) {
      if (err.status === 503 && err.detail?.queued_task_id) {
        await onRefresh()
        notify(`Ollama down — email draft queued (${err.detail.queued_task_id})`, 'warn')
      } else {
        notify(err.message, 'error')
      }
    } finally {
      setBusy('')
    }
  }

  return (
    <div>
      <div className="section-head">
        <div>
          <h2>Ranked Pipeline</h2>
          <p>Workflow 7 — hybrid scoring combining Sentence Transformers semantic fit (0–50), signal intent (0–50), and bounded local LLM calibration (±10). Default view shows the single best-fit product per prospect.</p>
        </div>
      </div>

      <div className="stats-grid">
        <div className="stat-card"><div className="label">Total Ranked</div><div className="value">{rows.length}</div></div>
        <div className="stat-card"><div className="label">Tier A (70+)</div><div className="value" style={{ color: 'var(--s-good)' }}>{tiers.A}</div></div>
        <div className="stat-card"><div className="label">Tier B (45–69)</div><div className="value" style={{ color: 'var(--s-active)' }}>{tiers.B}</div></div>
        <div className="stat-card"><div className="label">Tier C (&lt;45)</div><div className="value" style={{ color: 'var(--text-3)' }}>{tiers.C}</div></div>
      </div>

      <div className="card">
        <div className="form-row">
          <div className="form-group">
            <label className="form-label">Filter by Product</label>
            <select
              className="form-select"
              value={productFilter}
              onChange={(e) => {
                const v = e.target.value
                setProductFilter(v)
                load(v, bestOnly).catch((err) => notify(err.message, 'error'))
              }}
            >
              <option value="">All products</option>
              {products.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </div>
          <div className="form-group" style={{ maxWidth: 220 }}>
            <label className="form-label">Deduplication</label>
            <select
              className="form-select"
              value={bestOnly ? 'best' : 'all'}
              onChange={(e) => {
                const bo = e.target.value === 'best'
                setBestOnly(bo)
                load(productFilter, bo).catch((err) => notify(err.message, 'error'))
              }}
            >
              <option value="best">Best-fit product per prospect</option>
              <option value="all">Show all (prospect × product)</option>
            </select>
          </div>
          <div className="form-group" style={{ maxWidth: 140 }}>
            <label className="form-label">Batch limit</label>
            <input type="number" min={1} max={30} className="form-input" value={limit} onChange={(e) => setLimit(e.target.value)} />
          </div>
        </div>
        <div className="btn-group">
          <button className="btn btn-primary btn-sm" onClick={() => runScoring('llm')} disabled={!!busy}>
            {busy === 'llm' ? 'Scoring…' : 'Score & Calibrate (Local AI)'}
          </button>
          <button className="btn btn-secondary btn-sm" onClick={() => runScoring('rule')} disabled={!!busy}>
            {busy === 'rule' ? 'Computing…' : 'Formula-Only Fallback (No LLM)'}
          </button>
        </div>
      </div>

      <div className="table-card">
        <table>
          <thead>
            <tr>
              <th>Tier</th>
              <th>Prospect</th>
              <th>Best Product</th>
              <th className="num">Fit /50</th>
              <th className="num">Intent /50</th>
              <th className="num">Adj</th>
              <th className="num">Total</th>
              <th>Rationale</th>
              <th>Method</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <td><TierBadge tier={r.tier} /></td>
                <td>
                  <strong>{r.company_name}</strong>
                  <div className="muted" style={{ fontSize: 11.5 }}>{r.contact_name} · {r.industry}</div>
                </td>
                <td>{r.product_name}</td>
                <td className="num">{r.fit_score}</td>
                <td className="num">{r.intent_score}</td>
                <td className="num">{r.llm_adjustment > 0 ? `+${r.llm_adjustment}` : r.llm_adjustment}</td>
                <td className="num"><strong>{r.total_score}</strong></td>
                <td style={{ maxWidth: 320, fontSize: 12.5 }}>{r.rationale}</td>
                <td><MethodBadge method={r.method} model={r.model} /></td>
                <td>
                  <button className="btn btn-secondary btn-sm" onClick={() => handleDraftForPair(r)} disabled={!!busy}>
                    Draft Email
                  </button>
                </td>
              </tr>
            ))}
            {rows.length === 0 && (
              <tr><td colSpan={10} className="muted">No scored prospects yet. Run Research &amp; Signals first or score now.</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}
