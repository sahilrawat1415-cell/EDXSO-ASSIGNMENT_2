import React, { useEffect, useState } from 'react'
import { api } from '../api/client'
import { MethodBadge } from '../components/Badges'

const LABEL_BADGE = {
  interested: 't-good',
  objection: 't-waiting',
  not_now: 't-idle',
  unsubscribe: 't-bad',
  out_of_office: 't-note',
  referral: 't-active',
}

export default function RepliesPage({ onRefresh, notify }) {
  const [replies, setReplies] = useState([])
  const [samples, setSamples] = useState([])
  const [form, setForm] = useState({ prospect_name: '', company_name: '', text: '' })
  const [busy, setBusy] = useState('')

  const load = async () => {
    const res = await api.getReplies()
    setReplies(res.replies || [])
    setSamples(res.samples || [])
  }

  useEffect(() => {
    load().catch((e) => notify(e.message, 'error'))
  }, [])

  const classifyCustom = async (mode) => {
    if (!form.text.trim()) return
    setBusy(`custom-${mode}`)
    try {
      await api.classifyReplies({ ...form, mode })
      setForm({ prospect_name: '', company_name: '', text: '' })
      await load()
      await onRefresh()
      notify(`Reply classified (${mode})`)
    } catch (err) {
      if (err.status === 503 && err.detail?.queued_task_id) {
        await onRefresh()
        notify(`Ollama down — reply queued (${err.detail.queued_task_id})`, 'warn')
      } else {
        notify(err.message, 'error')
      }
    } finally {
      setBusy('')
    }
  }

  const classifySamples = async (mode, all = false) => {
    setBusy(`samples-${mode}`)
    try {
      const res = await api.classifyReplies({ classify_all_samples: all, mode })
      await load()
      await onRefresh()
      notify(`Classified ${res.replies.length} sample replies (${res.mode})`)
    } catch (err) {
      if (err.status === 503 && err.detail?.queued_task_id) {
        await onRefresh()
        notify(`Ollama down — sample reply queued (${err.detail.queued_task_id})`, 'warn')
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
          <h2>Reply Classification</h2>
          <p>Workflow 8 — classify prospect replies into interested, objection, not_now, unsubscribe, out_of_office, or referral with sentiment and next action.</p>
        </div>
        <div className="btn-group">
          <button className="btn btn-primary btn-sm" onClick={() => classifySamples('llm', false)} disabled={!!busy}>
            {busy === 'samples-llm' ? 'Classifying…' : 'Classify 6 Sample Replies (AI)'}
          </button>
          <button className="btn btn-secondary btn-sm" onClick={() => classifySamples('llm', true)} disabled={!!busy}>
            Classify All {samples.length} Samples (AI)
          </button>
          <button className="btn btn-secondary btn-sm" onClick={() => classifySamples('rule', false)} disabled={!!busy}>
            Rule-Based Fallback
          </button>
        </div>
      </div>

      <div className="card">
        <h3>Test Custom Reply</h3>
        <div className="form-row">
          <div className="form-group">
            <label className="form-label">Sender name</label>
            <input className="form-input" value={form.prospect_name} onChange={(e) => setForm({ ...form, prospect_name: e.target.value })} placeholder="Jordan Lee" />
          </div>
          <div className="form-group">
            <label className="form-label">Company</label>
            <input className="form-input" value={form.company_name} onChange={(e) => setForm({ ...form, company_name: e.target.value })} placeholder="Acme Services" />
          </div>
        </div>
        <div className="form-group">
          <label className="form-label">Reply message</label>
          <textarea
            className="form-textarea"
            value={form.text}
            onChange={(e) => setForm({ ...form, text: e.target.value })}
            placeholder="Paste any prospect email reply to classify…"
          />
        </div>
        <div className="btn-group">
          <button className="btn btn-primary btn-sm" onClick={() => classifyCustom('llm')} disabled={!!busy}>
            Classify Reply (Local AI)
          </button>
          <button className="btn btn-secondary btn-sm" onClick={() => classifyCustom('rule')} disabled={!!busy}>
            Classify via Keyword Rules
          </button>
        </div>
      </div>

      <div className="table-card">
        <table>
          <thead>
            <tr>
              <th>From</th>
              <th>Reply Text</th>
              <th>Label</th>
              <th>Sentiment</th>
              <th>Recommended Next Action</th>
              <th className="num">Conf</th>
              <th>Method</th>
            </tr>
          </thead>
          <tbody>
            {replies.map((r) => (
              <tr key={r.id}>
                <td>
                  <strong>{r.prospect_name || 'Prospect'}</strong>
                  <div className="muted" style={{ fontSize: 11.5 }}>{r.company_name}</div>
                </td>
                <td style={{ maxWidth: 340, fontSize: 12.5 }}>{r.text}</td>
                <td><span className={`badge ${LABEL_BADGE[r.label] || 't-idle'}`}>{r.label}</span></td>
                <td><span className="badge t-idle">{r.sentiment}</span></td>
                <td style={{ maxWidth: 260, fontSize: 12.5 }}>{r.next_action}</td>
                <td className="num">{Number(r.confidence || 0).toFixed(2)}</td>
                <td><MethodBadge method={r.method} model={r.model} /></td>
              </tr>
            ))}
            {replies.length === 0 && (
              <tr><td colSpan={7} className="muted">No replies classified yet. Click "Classify 6 Sample Replies" above.</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}
