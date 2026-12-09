import React, { useEffect, useState } from 'react'
import { api } from '../api/client'
import { MethodBadge } from '../components/Badges'

export default function ResearchSignalsPage({ onRefresh, notify }) {
  const [products, setProducts] = useState([])
  const [prospects, setProspects] = useState([])
  const [productId, setProductId] = useState('')
  const [limit, setLimit] = useState(6)
  const [research, setResearch] = useState([])
  const [signals, setSignals] = useState([])
  const [busy, setBusy] = useState('')

  const load = async (pid = productId, autoSelectFirst = false) => {
    const [pRes, prRes] = await Promise.all([api.getProducts(), api.getProspects()])
    const prods = pRes.products || []
    setProducts(prods)
    setProspects(prRes.prospects || [])
    let effectivePid = pid
    if (autoSelectFirst && !pid && prods.length) {
      effectivePid = prods[0].id
      setProductId(effectivePid)
    }
    const [rRes, sRes] = await Promise.all([
      api.getResearch(effectivePid),
      api.getSignals(effectivePid),
    ])
    setResearch(rRes.research || [])
    setSignals(sRes.signals || [])
  }

  useEffect(() => {
    load('', true).catch((e) => notify(e.message, 'error'))
  }, [])

  const handleProductChange = async (pid) => {
    setProductId(pid)
    try {
      await load(pid, false)
    } catch (e) {
      notify(e.message, 'error')
    }
  }

  const runStep = async (action, mode) => {
    setBusy(`${action}-${mode}`)
    const payload = { product_id: productId || null, limit: Number(limit) || 6, mode }
    try {
      const fn = action === 'research' ? api.runResearch : api.runSignals
      const res = await fn(payload)
      await load(productId)
      await onRefresh()
      notify(`${action === 'research' ? 'Research' : 'Signals'}: ${res.count} items (${res.mode})`)
    } catch (err) {
      if (err.status === 503 && err.detail?.queued_task_id) {
        await onRefresh()
        notify(`Ollama down — ${action} queued (${err.detail.queued_task_id})`, 'warn')
      } else {
        notify(err.message, 'error')
      }
    } finally {
      setBusy('')
    }
  }

  const prospectMap = Object.fromEntries(prospects.map((p) => [p.id, p]))

  return (
    <div>
      <div className="section-head">
        <div>
          <h2>Research &amp; Buying Signals</h2>
          <p>Workflows 3 &amp; 4 — analyse locally saved prospect data per product and classify ICP buying signals with verbatim evidence.</p>
        </div>
      </div>

      <div className="card">
        <div className="form-row">
          <div className="form-group">
            <label className="form-label">Target Product</label>
            <select className="form-select" value={productId} onChange={(e) => handleProductChange(e.target.value)}>
              <option value="">All products</option>
              {products.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </div>
          <div className="form-group" style={{ maxWidth: 160 }}>
            <label className="form-label">Prospect batch size</label>
            <input type="number" min={1} max={30} className="form-input" value={limit} onChange={(e) => setLimit(e.target.value)} />
          </div>
        </div>
        <div className="btn-group">
          <button className="btn btn-primary btn-sm" onClick={() => runStep('research', 'llm')} disabled={!!busy}>
            {busy === 'research-llm' ? 'Researching…' : 'Run Local AI Research'}
          </button>
          <button className="btn btn-primary btn-sm" onClick={() => runStep('signals', 'llm')} disabled={!!busy}>
            {busy === 'signals-llm' ? 'Classifying…' : 'Classify Buying Signals (AI)'}
          </button>
          <button className="btn btn-secondary btn-sm" onClick={() => runStep('research', 'rule')} disabled={!!busy}>
            Rule-Based Research Fallback
          </button>
          <button className="btn btn-secondary btn-sm" onClick={() => runStep('signals', 'rule')} disabled={!!busy}>
            Rule-Based Signals Fallback
          </button>
        </div>
      </div>

      <div className="subhead">Prospect Research Summaries ({research.length})</div>
      <div className="table-card">
        <table>
          <thead>
            <tr>
              <th>Prospect</th>
              <th>Summary</th>
              <th>Tech &amp; Events</th>
              <th>Method</th>
            </tr>
          </thead>
          <tbody>
            {research.map((r) => (
              <tr key={r.id}>
                <td>
                  <strong>{prospectMap[r.prospect_id]?.company_name || r.prospect_id}</strong>
                  <div className="muted" style={{ fontSize: 11.5 }}>{prospectMap[r.prospect_id]?.industry}</div>
                </td>
                <td style={{ maxWidth: 440 }}>{r.summary}</td>
                <td>
                  <div className="pill-list">
                    {(r.tech_hints || []).map((t, i) => <span key={i} className="pill">{t}</span>)}
                    {(r.news || []).map((n, i) => <span key={`n-${i}`} className="pill">{n}</span>)}
                  </div>
                </td>
                <td><MethodBadge method={r.method} model={r.model} /></td>
              </tr>
            ))}
            {research.length === 0 && (
              <tr><td colSpan={4} className="muted">No prospect research recorded yet.</td></tr>
            )}
          </tbody>
        </table>
      </div>

      <div className="subhead">Buying Signals &amp; Evidence ({signals.length})</div>
      <div className="table-card">
        <table>
          <thead>
            <tr>
              <th>Prospect</th>
              <th>Product</th>
              <th>Signal</th>
              <th>Status</th>
              <th>Evidence</th>
              <th className="num">Conf</th>
              <th>Method</th>
            </tr>
          </thead>
          <tbody>
            {signals.map((s) => (
              <tr key={s.id}>
                <td><strong>{s.company_name}</strong></td>
                <td className="muted">{s.product_name}</td>
                <td>{s.signal_name}</td>
                <td>
                  <span className={`badge ${s.status === 'present' ? 't-good' : 't-idle'}`}>
                    {s.status}
                  </span>
                </td>
                <td style={{ maxWidth: 340, fontSize: 12.5 }}>{s.evidence}</td>
                <td className="num">{Number(s.confidence || 0).toFixed(2)}</td>
                <td><MethodBadge method={s.method} model={s.model} /></td>
              </tr>
            ))}
            {signals.length === 0 && (
              <tr><td colSpan={7} className="muted">No signals classified yet.</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}
