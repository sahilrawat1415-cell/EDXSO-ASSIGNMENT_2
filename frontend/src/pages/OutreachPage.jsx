import React, { useEffect, useState } from 'react'
import { api } from '../api/client'
import { MethodBadge } from '../components/Badges'

export default function OutreachPage({ onRefresh, notify }) {
  const [drafts, setDrafts] = useState([])
  const [selectedId, setSelectedId] = useState(null)
  const [editSubject, setEditSubject] = useState('')
  const [editBody, setEditBody] = useState('')
  const [pipeline, setPipeline] = useState([])
  const [genPair, setGenPair] = useState({ prospect_id: '', product_id: '' })
  const [busy, setBusy] = useState(false)

  const load = async () => {
    const [dRes, pRes] = await Promise.all([api.getEmails(), api.getPipeline('', true)])
    const list = dRes.drafts || []
    setDrafts(list)
    setPipeline(pRes.pipeline || [])
    if (list.length > 0 && !list.some((d) => d.id === selectedId)) {
      selectDraft(list[0])
    } else if (list.length > 0 && selectedId) {
      const cur = list.find((d) => d.id === selectedId)
      if (cur) selectDraft(cur)
    }
    if ((pRes.pipeline || []).length > 0 && !genPair.prospect_id) {
      setGenPair({ prospect_id: pRes.pipeline[0].prospect_id, product_id: pRes.pipeline[0].product_id })
    }
  }

  const selectDraft = (d) => {
    setSelectedId(d.id)
    setEditSubject(d.subject || '')
    setEditBody(d.body || '')
  }

  useEffect(() => {
    load().catch((e) => notify(e.message, 'error'))
  }, [])

  const current = drafts.find((d) => d.id === selectedId) || drafts[0]

  const updateStatus = async (status) => {
    if (!current) return
    try {
      await api.patchEmail(current.id, { subject: editSubject, body: editBody, status })
      await load()
      await onRefresh()
      notify(`Draft marked ${status}`)
    } catch (err) {
      notify(err.message, 'error')
    }
  }

  useEffect(() => {
    const onKey = (e) => {
      if (e.ctrlKey || e.metaKey || e.altKey) return
      if (['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement?.tagName)) return
      if (!current || drafts.length === 0) return
      const idx = drafts.findIndex((d) => d.id === current.id)
      const k = e.key.toLowerCase()
      if (k === 'j' && idx < drafts.length - 1) selectDraft(drafts[idx + 1])
      if (k === 'k' && idx > 0) selectDraft(drafts[idx - 1])
      if (k === 'a') updateStatus('approved')
      if (k === 'r') updateStatus('rejected')
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [current, drafts, editSubject, editBody])

  const handleGenerate = async () => {
    if (!genPair.prospect_id || !genPair.product_id) return
    setBusy(true)
    try {
      const res = await api.generateEmail(genPair)
      await load()
      await onRefresh()
      if (res.draft?.id) selectDraft(res.draft)
      notify('Problem statement & email draft generated locally')
    } catch (err) {
      if (err.status === 503 && err.detail?.queued_task_id) {
        await onRefresh()
        notify(`Ollama down — email generation queued (${err.detail.queued_task_id}); no fake email generated`, 'warn')
      } else {
        notify(err.message, 'error')
      }
    } finally {
      setBusy(false)
    }
  }

  return (
    <div>
      <div className="section-head">
        <div>
          <h2>Outreach Desk</h2>
          <p>
            Workflows 5 &amp; 6 — prospect problem statements &amp; personalised email drafts.
            <span className="badge t-idle" style={{ marginLeft: 8 }}>Draft-Only · Email Sending Not Implemented</span>
            <span style={{ marginLeft: 10 }}>
              <kbd>A</kbd> approve, <kbd>R</kbd> reject, <kbd>J</kbd>/<kbd>K</kbd> navigate.
            </span>
          </p>
        </div>
      </div>

      <div className="card">
        <div className="form-row">
          <div className="form-group" style={{ marginBottom: 0 }}>
            <label className="form-label">Generate draft for ranked prospect</label>
            <select
              className="form-select"
              value={`${genPair.prospect_id}::${genPair.product_id}`}
              onChange={(e) => {
                const [prospect_id, product_id] = e.target.value.split('::')
                setGenPair({ prospect_id, product_id })
              }}
            >
              {pipeline.map((p) => (
                <option key={p.id} value={`${p.prospect_id}::${p.product_id}`}>
                  [Tier {p.tier} · {p.total_score}] {p.company_name} → {p.product_name}
                </option>
              ))}
            </select>
          </div>
          <button className="btn btn-primary btn-sm" onClick={handleGenerate} disabled={busy || pipeline.length === 0}>
            {busy ? 'Writing Locally…' : 'Generate Problem + Email Draft'}
          </button>
        </div>
      </div>

      {drafts.length === 0 ? (
        <div className="empty">
          <div className="title">No email drafts yet</div>
          <div className="copy">Score prospects on Pipeline or run the full pipeline on Setup to generate personalised drafts.</div>
        </div>
      ) : (
        <div className="desk">
          <div className="desk-list">
            {drafts.map((d) => (
              <div
                key={d.id}
                className={`desk-item ${current?.id === d.id ? 'active' : ''}`}
                onClick={() => selectDraft(d)}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', gap: 6 }}>
                  <span className="to">{d.company_name}</span>
                  <span className={`badge ${d.status === 'approved' ? 't-good' : d.status === 'rejected' ? 't-bad' : 't-waiting'}`}>
                    {d.status}
                  </span>
                </div>
                <div className="sub">{d.product_name} · {d.subject || '(problem only)'}</div>
              </div>
            ))}
          </div>

          {current && (
            <div className="desk-pane">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
                <div className="to-line">
                  TO: {current.contact_name} &lt;{current.contact_email || 'no-email'}&gt; · {current.role} @ {current.company_name}
                </div>
                <MethodBadge method={current.method} model={current.model} />
              </div>

              {current.problem_statement && (
                <div style={{ marginTop: 12, padding: '10px 12px', background: 'var(--panel-raised)', borderLeft: '2px solid var(--ink)', fontSize: 13 }}>
                  <div className="form-label" style={{ marginBottom: 2 }}>Generated Problem Statement ({current.product_name})</div>
                  {current.problem_statement}
                </div>
              )}

              <div className="form-group" style={{ marginTop: 14 }}>
                <label className="form-label">Subject</label>
                <input className="form-input subject" style={{ fontSize: 18, margin: 0 }} value={editSubject} onChange={(e) => setEditSubject(e.target.value)} />
              </div>

              <div className="form-group">
                <label className="form-label">Email Body (Draft-only; not sent)</label>
                <textarea className="form-textarea" style={{ minHeight: 190 }} value={editBody} onChange={(e) => setEditBody(e.target.value)} />
              </div>

              {(current.personalisation_points || []).length > 0 && (
                <div>
                  <div className="form-label">Personalisation Hooks Grounded in Local Data</div>
                  <div className="pill-list">
                    {current.personalisation_points.map((pt, i) => <span key={i} className="pill">{pt}</span>)}
                  </div>
                </div>
              )}

              <div className="desk-actions">
                <button className="btn btn-primary btn-sm" onClick={() => updateStatus('approved')}>Approve Draft</button>
                <button className="btn btn-secondary btn-sm" onClick={() => updateStatus('draft')}>Save Edits</button>
                <button className="btn btn-danger btn-sm" onClick={() => updateStatus('rejected')}>Reject</button>
                <span className="muted" style={{ fontSize: 12 }}>Status: <strong>{current.status}</strong></span>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
