import React, { useEffect, useState } from 'react'
import { api } from '../api/client'

export default function SetupPage({ status, onRefresh, notify, onNavigate }) {
  const [companyForm, setCompanyForm] = useState({ name: '', website: '', about_text: '' })
  const [products, setProducts] = useState([])
  const [newProd, setNewProd] = useState({ name: '', price_band: '', description: '', featuresText: '' })
  const [busy, setBusy] = useState('')
  const [prospectLimit, setProspectLimit] = useState(6)
  const [replaceExistingProducts, setReplaceExistingProducts] = useState(true)

  const load = async () => {
    const [cRes, pRes] = await Promise.all([api.getCompany(), api.getProducts()])
    if (cRes.company) {
      setCompanyForm({
        name: cRes.company.name || '',
        website: cRes.company.website || '',
        about_text: cRes.company.about_text || '',
      })
    }
    setProducts(pRes.products || [])
  }

  useEffect(() => {
    load().catch((e) => notify(e.message, 'error'))
  }, [])

  const handleSeed = async () => {
    setBusy('seed')
    try {
      const res = await api.seedDemo()
      await load()
      await onRefresh()
      notify(`Loaded ${res.company}: ${res.products_loaded} products, ${res.prospects_loaded} prospects`)
    } catch (e) {
      notify(e.message, 'error')
    } finally {
      setBusy('')
    }
  }

  const handleSaveCompany = async (e) => {
    e.preventDefault()
    if (!companyForm.name.trim()) {
      notify('Enter a company name first.', 'error')
      return
    }
    setBusy('company')
    try {
      await api.saveCompany(companyForm)
      await load()
      await onRefresh()
      notify('Company saved locally in SQLite')
    } catch (err) {
      notify(err.message, 'error')
    } finally {
      setBusy('')
    }
  }

  const handleDiscoverProducts = async (scrapeWebsite) => {
    if (!companyForm.name.trim()) {
      notify('Enter a company name first.', 'error')
      return
    }
    setBusy(scrapeWebsite ? 'discover-web' : 'discover-local')
    try {
      await api.saveCompany(companyForm)
      const res = await api.discoverProducts({
        scrape_website: scrapeWebsite,
        url: companyForm.website,
        replace_existing: replaceExistingProducts,
      })
      await load()
      await onRefresh()
      notify(
        `Extracted ${res.count} product${res.count === 1 ? '' : 's'} using ${res.model}${res.scrape_source ? ` (scraped via ${res.scrape_source})` : ' (offline local text)'}`
      )
    } catch (err) {
      if (err.status === 503 && err.detail?.queued_task_id) {
        await onRefresh()
        notify(`Ollama unavailable — product discovery queued (${err.detail.queued_task_id})`, 'warn')
      } else {
        notify(err.message, 'error')
      }
    } finally {
      setBusy('')
    }
  }

  const handleAddProduct = async (e) => {
    e.preventDefault()
    if (!newProd.name.trim()) return
    setBusy('product')
    try {
      await api.saveProduct({
        name: newProd.name,
        price_band: newProd.price_band,
        description: newProd.description,
        features: newProd.featuresText.split('\n').map((s) => s.trim()).filter(Boolean),
      })
      setNewProd({ name: '', price_band: '', description: '', featuresText: '' })
      await load()
      await onRefresh()
      notify('Product added')
    } catch (err) {
      notify(err.message, 'error')
    } finally {
      setBusy('')
    }
  }

  const handleDeleteProduct = async (id) => {
    setBusy(`delete-${id}`)
    try {
      await api.deleteProduct(id)
      await load()
      await onRefresh()
      notify('Product removed')
    } catch (err) {
      notify(err.message, 'error')
    } finally {
      setBusy('')
    }
  }

  const handleRunFullPipeline = async () => {
    setBusy('pipeline')
    try {
      const res = await api.runAllPipeline({ prospect_limit: Number(prospectLimit) || 6, email_limit: 4, reply_limit: 6 })
      await onRefresh()
      notify(`Full local pipeline finished: ${res.scores_computed} scores, ${res.emails_generated} drafts, ${res.replies_classified} replies`)
      onNavigate('pipeline')
    } catch (err) {
      if (err.status === 503 && err.detail?.queued_task_id) {
        await onRefresh()
        notify(`Ollama unavailable — full pipeline queued (${err.detail.queued_task_id})`, 'warn')
      } else {
        notify(err.message, 'error')
      }
    } finally {
      setBusy('')
    }
  }

  const hw = status?.hardware || {}
  const counts = status?.counts || {}

  return (
    <div className="today-grid">
      <div className="today-main">
        <div className="section-head">
          <div>
            <h2>Setup &amp; Multi-Product Workspace</h2>
            <p>Configure your business and product catalog, verify local hardware, or load the offline demo dataset to run all 8 local AI workflows.</p>
          </div>
          <div className="btn-group">
            <button className="btn btn-secondary" onClick={handleSeed} disabled={!!busy}>
              {busy === 'seed' ? 'Loading…' : 'Load Offline Seed Demo'}
            </button>
            <button className="btn btn-primary" onClick={handleRunFullPipeline} disabled={!!busy}>
              {busy === 'pipeline' ? 'Running 8 Workflows…' : 'Run Full Pipeline'}
            </button>
          </div>
        </div>

        <div className="card">
          <h3>End-to-End Demo Control</h3>
          <p className="lede">
            Runs all 8 local AI steps sequentially against <span className="mono">{status?.active_model || 'qwen3:4b'}</span> on <span className="mono">127.0.0.1:11434</span>.
          </p>
          <div className="form-row">
            <div className="form-group" style={{ maxWidth: 220, marginBottom: 0 }}>
              <label className="form-label">Prospects to process</label>
              <input
                type="number"
                min={1}
                max={30}
                className="form-input"
                value={prospectLimit}
                onChange={(e) => setProspectLimit(e.target.value)}
              />
            </div>
            <button className="btn btn-primary" onClick={handleRunFullPipeline} disabled={!!busy}>
              {busy === 'pipeline' ? 'Running locally…' : 'Execute Steps 1–8 Locally'}
            </button>
          </div>
        </div>

        <form className="card" onSubmit={handleSaveCompany}>
          <h3>Seller Company Configuration</h3>
          <div className="form-row">
            <div className="form-group">
              <label className="form-label">Company name</label>
              <input
                className="form-input"
                value={companyForm.name}
                onChange={(e) => setCompanyForm({ ...companyForm, name: e.target.value })}
                placeholder="Northstar Revenue Systems"
              />
            </div>
            <div className="form-group">
              <label className="form-label">Website</label>
              <input
                className="form-input"
                value={companyForm.website}
                onChange={(e) => setCompanyForm({ ...companyForm, website: e.target.value })}
                placeholder="https://example.com"
              />
            </div>
          </div>
          <div className="form-group">
            <label className="form-label">Company overview / about text</label>
            <textarea
              className="form-textarea"
              value={companyForm.about_text}
              onChange={(e) => setCompanyForm({ ...companyForm, about_text: e.target.value })}
              placeholder="What your company builds, differentiators, and target customers…"
            />
          </div>
          <div className="btn-group" style={{ alignItems: 'center', flexWrap: 'wrap' }}>
            <button className="btn btn-primary btn-sm" type="submit" disabled={!!busy}>
              Save Company
            </button>
            <button
              className="btn btn-secondary btn-sm"
              type="button"
              disabled={!!busy}
              onClick={() => handleDiscoverProducts(false)}
            >
              {busy === 'discover-local' ? 'Extracting locally…' : 'Auto-Extract Products from Text (Offline AI)'}
            </button>
            <button
              className="btn btn-secondary btn-sm"
              type="button"
              disabled={!!busy || !companyForm.website.trim()}
              onClick={() => handleDiscoverProducts(true)}
            >
              {busy === 'discover-web' ? 'Scraping & Extracting…' : 'Scrape Website & Extract Products (Online)'}
            </button>
            <label className="muted" style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 12, marginLeft: 4 }}>
              <input
                type="checkbox"
                checked={replaceExistingProducts}
                onChange={(e) => setReplaceExistingProducts(e.target.checked)}
              />
              Replace existing products
            </label>
          </div>
        </form>

        <div className="card">
          <h3>Products ({products.length})</h3>
          <p className="lede">Each product gets its own ICP, buying-signal classification, prospect fit score, and personalised outreach.</p>
          {products.length > 0 && (
            <div className="table-card">
              <table>
                <thead>
                  <tr>
                    <th>Product</th>
                    <th>Price Band</th>
                    <th>Features</th>
                    <th>ICP</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  {products.map((p) => (
                    <tr key={p.id}>
                      <td>
                        <strong>{p.name}</strong>
                        <div className="muted" style={{ fontSize: 12, marginTop: 2 }}>{p.description}</div>
                      </td>
                      <td className="mono">{p.price_band || '—'}</td>
                      <td>
                        <div className="pill-list">
                          {(p.features || []).map((f, i) => <span key={i} className="pill">{f}</span>)}
                        </div>
                      </td>
                      <td>
                        {p.icp ? <span className="badge t-good">Ready</span> : <span className="badge t-waiting">Pending</span>}
                      </td>
                      <td>
                        <button className="btn btn-danger btn-sm" onClick={() => handleDeleteProduct(p.id)} disabled={!!busy}>Remove</button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <form onSubmit={handleAddProduct}>
            <div className="form-row">
              <div className="form-group">
                <label className="form-label">New product name</label>
                <input
                  className="form-input"
                  value={newProd.name}
                  onChange={(e) => setNewProd({ ...newProd, name: e.target.value })}
                  placeholder="PulseDesk Booking Engine"
                />
              </div>
              <div className="form-group" style={{ maxWidth: 200 }}>
                <label className="form-label">Price band</label>
                <input
                  className="form-input"
                  value={newProd.price_band}
                  onChange={(e) => setNewProd({ ...newProd, price_band: e.target.value })}
                  placeholder="$299–$799 / mo"
                />
              </div>
            </div>
            <div className="form-group">
              <label className="form-label">Description</label>
              <input
                className="form-input"
                value={newProd.description}
                onChange={(e) => setNewProd({ ...newProd, description: e.target.value })}
                placeholder="Who it helps and what problem it solves"
              />
            </div>
            <div className="form-group">
              <label className="form-label">Features (one per line)</label>
              <textarea
                className="form-textarea"
                style={{ minHeight: 68 }}
                value={newProd.featuresText}
                onChange={(e) => setNewProd({ ...newProd, featuresText: e.target.value })}
                placeholder="Instant calendar widget&#10;Automated SMS follow-up"
              />
            </div>
            <button className="btn btn-secondary btn-sm" type="submit" disabled={!!busy}>Add Product</button>
          </form>
        </div>
      </div>

      <aside className="today-rail">
        <div className="rail-block">
          <div className="subhead">Pipeline Ledger</div>
          <div className="figures">
            <div className="figure"><span className="k">Company configured</span><span className="v">{counts.has_company ? 'Yes' : 'No'}</span></div>
            <div className="figure"><span className="k">Products</span><span className="v">{counts.products || 0}</span></div>
            <div className="figure"><span className="k">Product ICPs</span><span className="v">{counts.icps || 0}</span></div>
            <div className="figure"><span className="k">Saved prospects</span><span className="v">{counts.prospects || 0}</span></div>
            <div className="figure"><span className="k">Scored prospects</span><span className="v">{counts.scored || 0}</span></div>
            <div className="figure"><span className="k">Email drafts</span><span className="v">{counts.drafts || 0}</span></div>
            <div className="figure"><span className="k">Classified replies</span><span className="v">{counts.replies || 0}</span></div>
          </div>
        </div>

        <div className="rail-block">
          <div className="subhead">Detected Hardware</div>
          <div className="figures">
            <div className="figure"><span className="k">RAM</span><span className="v">{hw.ram_total_gb || '—'} GB</span></div>
            <div className="figure"><span className="k">CPU cores</span><span className="v">{hw.cpu_cores_logical || '—'}</span></div>
            <div className="figure"><span className="k">GPU</span><span className="v" style={{ fontSize: 11.5, textAlign: 'right' }}>{hw.gpu_name || 'CPU only'}</span></div>
            <div className="figure"><span className="k">VRAM</span><span className="v">{hw.gpu_vram_gb ? `${hw.gpu_vram_gb} GB` : '0 GB'}</span></div>
            <div className="figure"><span className="k">Tier</span><span className="v">{hw.recommended_tier || '—'}</span></div>
            <div className="figure"><span className="k">Recommended</span><span className="v">{hw.recommended_model || '—'}</span></div>
          </div>
        </div>
      </aside>
    </div>
  )
}
