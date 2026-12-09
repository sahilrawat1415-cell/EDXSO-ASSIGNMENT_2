import React, { useEffect, useState } from 'react'
import { api } from '../api/client'
import { MethodBadge } from '../components/Badges'

export default function ProfileIcpPage({ onRefresh, notify }) {
  const [companyData, setCompanyData] = useState({ company: null, profile: null })
  const [products, setProducts] = useState([])
  const [busy, setBusy] = useState('')
  const [editingId, setEditingId] = useState(null)
  const [manualForm, setManualForm] = useState({
    industries: '', company_size: '', roles: '', pains: '', signals: '', disqualifiers: '',
  })

  const load = async () => {
    const [cRes, pRes] = await Promise.all([api.getCompany(), api.getProducts()])
    setCompanyData(cRes)
    setProducts(pRes.products || [])
  }

  useEffect(() => {
    load().catch((e) => notify(e.message, 'error'))
  }, [])

  const handleGenerateProfile = async () => {
    setBusy('profile')
    try {
      await api.generateProfile()
      await load()
      await onRefresh()
      notify('Business profile generated locally')
    } catch (err) {
      if (err.status === 503 && err.detail?.queued_task_id) {
        await onRefresh()
        notify(`Ollama down — business profile queued (${err.detail.queued_task_id})`, 'warn')
      } else {
        notify(err.message, 'error')
      }
    } finally {
      setBusy('')
    }
  }

  const handleGenerateIcp = async (productId) => {
    setBusy(`icp-${productId}`)
    try {
      await api.generateIcp(productId)
      await load()
      await onRefresh()
      notify('Product-specific ICP generated locally')
    } catch (err) {
      if (err.status === 503 && err.detail?.queued_task_id) {
        await onRefresh()
        notify(`Ollama down — ICP generation queued (${err.detail.queued_task_id})`, 'warn')
      } else {
        notify(err.message, 'error')
      }
    } finally {
      setBusy('')
    }
  }

  const openManualEdit = (prod) => {
    const icp = prod.icp || {}
    setEditingId(prod.id)
    setManualForm({
      industries: (icp.industries || []).join(', '),
      company_size: icp.company_size || '20-250 employees',
      roles: (icp.roles || []).join(', '),
      pains: (icp.pains || []).join('\n'),
      signals: (icp.signals || []).join('\n'),
      disqualifiers: (icp.disqualifiers || []).join('\n'),
    })
  }

  const saveManualIcp = async (productId) => {
    const splitComma = (s) => s.split(',').map((x) => x.trim()).filter(Boolean)
    const splitLine = (s) => s.split('\n').map((x) => x.trim()).filter(Boolean)
    setBusy(`manual-${productId}`)
    try {
      await api.updateIcpManual(productId, {
        industries: splitComma(manualForm.industries),
        company_size: manualForm.company_size.trim(),
        roles: splitComma(manualForm.roles),
        pains: splitLine(manualForm.pains),
        signals: splitLine(manualForm.signals),
        disqualifiers: splitLine(manualForm.disqualifiers),
      })
      setEditingId(null)
      await load()
      await onRefresh()
      notify('ICP saved manually')
    } catch (err) {
      notify(err.message, 'error')
    } finally {
      setBusy('')
    }
  }

  const { company, profile } = companyData

  return (
    <div>
      <div className="section-head">
        <div>
          <h2>Business Profile &amp; Product ICPs</h2>
          <p>Workflows 1 &amp; 2 — synthesize your company identity from stored local pages, then generate a dedicated Ideal Customer Profile per product.</p>
        </div>
        <button className="btn btn-primary" onClick={handleGenerateProfile} disabled={!company || !!busy}>
          {busy === 'profile' ? 'Generating Profile…' : 'Generate Business Profile'}
        </button>
      </div>

      <div className="card">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
          <h3>Company Business Profile — {company?.name || 'Not configured'}</h3>
          {profile && <MethodBadge method={profile.method} model={profile.model} />}
        </div>
        {profile ? (
          <div>
            <p style={{ marginBottom: 14 }}>{profile.summary}</p>
            <div className="form-row">
              <div className="form-group">
                <div className="form-label">Value Propositions</div>
                <div className="pill-list">{(profile.value_props || []).map((v, i) => <span key={i} className="pill">{v}</span>)}</div>
              </div>
              <div className="form-group">
                <div className="form-label">Target Industries</div>
                <div className="pill-list">{(profile.target_industries || []).map((v, i) => <span key={i} className="pill">{v}</span>)}</div>
              </div>
              <div className="form-group">
                <div className="form-label">Differentiators</div>
                <div className="pill-list">{(profile.differentiators || []).map((v, i) => <span key={i} className="pill">{v}</span>)}</div>
              </div>
            </div>
          </div>
        ) : (
          <div className="muted">No business profile generated yet. Click "Generate Business Profile" above.</div>
        )}
      </div>

      <div className="subhead">Product-Specific ICPs ({products.length})</div>

      {products.map((prod) => (
        <div className="card" key={prod.id}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, marginBottom: 12, flexWrap: 'wrap' }}>
            <div>
              <h3 style={{ marginBottom: 2 }}>{prod.name} <span className="mono muted" style={{ fontSize: 12, fontWeight: 400 }}>{prod.price_band}</span></h3>
              <div className="muted" style={{ fontSize: 12.5 }}>{prod.description}</div>
            </div>
            <div className="btn-group">
              {prod.icp && <MethodBadge method={prod.icp.method} model={prod.icp.model} />}
              <button className="btn btn-secondary btn-sm" onClick={() => openManualEdit(prod)}>
                Edit Manually
              </button>
              <button className="btn btn-primary btn-sm" onClick={() => handleGenerateIcp(prod.id)} disabled={!!busy}>
                {busy === `icp-${prod.id}` ? 'Generating…' : 'Generate Product ICP'}
              </button>
            </div>
          </div>

          {editingId === prod.id ? (
            <div style={{ borderTop: '1px solid var(--border)', paddingTop: 14 }}>
              <div className="form-row">
                <div className="form-group">
                  <label className="form-label">Target Industries (comma separated)</label>
                  <input className="form-input" value={manualForm.industries} onChange={(e) => setManualForm({ ...manualForm, industries: e.target.value })} />
                </div>
                <div className="form-group">
                  <label className="form-label">Company Size</label>
                  <input className="form-input" value={manualForm.company_size} onChange={(e) => setManualForm({ ...manualForm, company_size: e.target.value })} />
                </div>
                <div className="form-group">
                  <label className="form-label">Buyer Roles (comma separated)</label>
                  <input className="form-input" value={manualForm.roles} onChange={(e) => setManualForm({ ...manualForm, roles: e.target.value })} />
                </div>
              </div>
              <div className="form-row">
                <div className="form-group">
                  <label className="form-label">Pains (one per line)</label>
                  <textarea className="form-textarea" value={manualForm.pains} onChange={(e) => setManualForm({ ...manualForm, pains: e.target.value })} />
                </div>
                <div className="form-group">
                  <label className="form-label">Buying Signals (one per line)</label>
                  <textarea className="form-textarea" value={manualForm.signals} onChange={(e) => setManualForm({ ...manualForm, signals: e.target.value })} />
                </div>
                <div className="form-group">
                  <label className="form-label">Disqualifiers (one per line)</label>
                  <textarea className="form-textarea" value={manualForm.disqualifiers} onChange={(e) => setManualForm({ ...manualForm, disqualifiers: e.target.value })} />
                </div>
              </div>
              <div className="btn-group">
                <button className="btn btn-primary btn-sm" onClick={() => saveManualIcp(prod.id)} disabled={!!busy}>
                  {busy === `manual-${prod.id}` ? 'Saving…' : 'Save Manual ICP'}
                </button>
                <button className="btn btn-secondary btn-sm" onClick={() => setEditingId(null)} disabled={!!busy}>Cancel</button>
              </div>
            </div>
          ) : prod.icp ? (
            <div className="form-row" style={{ alignItems: 'flex-start' }}>
              <div className="form-group">
                <div className="form-label">Target Industries &amp; Size ({prod.icp.company_size})</div>
                <div className="pill-list">{(prod.icp.industries || []).map((x, i) => <span key={i} className="pill">{x}</span>)}</div>
                <div className="form-label" style={{ marginTop: 10 }}>Buyer Roles</div>
                <div className="pill-list">{(prod.icp.roles || []).map((x, i) => <span key={i} className="pill">{x}</span>)}</div>
              </div>
              <div className="form-group">
                <div className="form-label">Target Operational Pains</div>
                <ul style={{ paddingLeft: 18, fontSize: 12.5, color: 'var(--text-2)' }}>
                  {(prod.icp.pains || []).map((x, i) => <li key={i}>{x}</li>)}
                </ul>
              </div>
              <div className="form-group">
                <div className="form-label">Observable Buying Signals</div>
                <ul style={{ paddingLeft: 18, fontSize: 12.5, color: 'var(--text-2)' }}>
                  {(prod.icp.signals || []).map((x, i) => <li key={i}>{x}</li>)}
                </ul>
                <div className="form-label" style={{ marginTop: 10 }}>Disqualifiers</div>
                <div className="pill-list">{(prod.icp.disqualifiers || []).map((x, i) => <span key={i} className="pill">{x}</span>)}</div>
              </div>
            </div>
          ) : (
            <div className="muted">No ICP generated for this product yet.</div>
          )}
        </div>
      ))}
    </div>
  )
}
