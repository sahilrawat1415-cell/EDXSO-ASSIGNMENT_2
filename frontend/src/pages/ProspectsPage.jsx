import React, { useEffect, useState } from 'react'
import { api } from '../api/client'

export default function ProspectsPage({ onRefresh, notify }) {
  const [prospects, setProspects] = useState([])
  const [selected, setSelected] = useState(null)
  const [csvText, setCsvText] = useState('')
  const [scrapeForm, setScrapeForm] = useState({
    url: '', company_name: '', industry: '', size: '', contact_name: '', role: '', method: 'bs4',
  })
  const [busy, setBusy] = useState('')

  const load = async () => {
    const res = await api.getProspects()
    setProspects(res.prospects || [])
  }

  useEffect(() => {
    load().catch((e) => notify(e.message, 'error'))
  }, [])

  const handleImportCsv = async (e) => {
    e.preventDefault()
    if (!csvText.trim()) return
    setBusy('import')
    try {
      const res = await api.importProspects({ csv_text: csvText })
      setCsvText('')
      await load()
      await onRefresh()
      notify(`Imported ${res.imported} prospects into SQLite`)
    } catch (err) {
      notify(err.message, 'error')
    } finally {
      setBusy('')
    }
  }

  const handleScrape = async (e) => {
    e.preventDefault()
    if (!scrapeForm.url.trim()) return
    setBusy('scrape')
    try {
      const res = await api.scrapeProspect(scrapeForm)
      setScrapeForm({
        url: '', company_name: '', industry: '', size: '', contact_name: '', role: '', method: scrapeForm.method,
      })
      await load()
      await onRefresh()
      notify(`Fetched ${res.prospect.company_name} via ${res.method} (stored locally for offline AI)`)
    } catch (err) {
      notify(err.message, 'error')
    } finally {
      setBusy('')
    }
  }

  const handleInspect = async (id) => {
    try {
      const detail = await api.getProspectDetail(id)
      setSelected(detail)
    } catch (err) {
      notify(err.message, 'error')
    }
  }

  return (
    <div>
      <div className="section-head">
        <div>
          <h2>Prospects &amp; Public Web Collection</h2>
          <p>Store prospects locally in SQLite for offline AI workflows, import CSV data, or optionally collect public website pages while online (Scrapy, BeautifulSoup, Playwright — zero AI calls).</p>
        </div>
      </div>

      <div className="form-row" style={{ alignItems: 'stretch' }}>
        <form className="card" style={{ flex: 1 }} onSubmit={handleScrape}>
          <h3>Optional Public Website Collector <span className="badge t-waiting" style={{ marginLeft: 8 }}>Online Only · Zero AI</span></h3>
          <p className="lede">Fetches public HTML and extracts clean text + tech stack into SQLite. Never calls any LLM.</p>
          <div className="form-row">
            <div className="form-group">
              <label className="form-label">Website URL</label>
              <input className="form-input" value={scrapeForm.url} onChange={(e) => setScrapeForm({ ...scrapeForm, url: e.target.value })} placeholder="https://example.com" />
            </div>
            <div className="form-group" style={{ maxWidth: 180 }}>
              <label className="form-label">Collector engine</label>
              <select className="form-select" value={scrapeForm.method} onChange={(e) => setScrapeForm({ ...scrapeForm, method: e.target.value })}>
                <option value="bs4">BeautifulSoup4 + httpx</option>
                <option value="scrapy">Scrapy Spider</option>
                <option value="playwright">Playwright Browser</option>
              </select>
            </div>
          </div>
          <div className="form-row">
            <div className="form-group">
              <label className="form-label">Company name (optional)</label>
              <input className="form-input" value={scrapeForm.company_name} onChange={(e) => setScrapeForm({ ...scrapeForm, company_name: e.target.value })} />
            </div>
            <div className="form-group">
              <label className="form-label">Industry</label>
              <input className="form-input" value={scrapeForm.industry} onChange={(e) => setScrapeForm({ ...scrapeForm, industry: e.target.value })} />
            </div>
            <div className="form-group">
              <label className="form-label">Size</label>
              <input className="form-input" value={scrapeForm.size} onChange={(e) => setScrapeForm({ ...scrapeForm, size: e.target.value })} placeholder="40 employees" />
            </div>
          </div>
          <button className="btn btn-secondary btn-sm" type="submit" disabled={!!busy}>
            {busy === 'scrape' ? 'Collecting…' : 'Fetch Public Site into SQLite'}
          </button>
        </form>

        <form className="card" style={{ flex: 1 }} onSubmit={handleImportCsv}>
          <h3>Offline CSV Import <span className="badge t-good" style={{ marginLeft: 8 }}>Works Offline</span></h3>
          <p className="lede">Paste CSV rows (`company_name,domain,industry,size,location,contact_name,role,email,raw_text`) to add prospects without internet.</p>
          <div className="form-group">
            <textarea
              className="form-textarea"
              value={csvText}
              onChange={(e) => setCsvText(e.target.value)}
              placeholder="company_name,domain,industry,size,location,contact_name,role,email,raw_text"
            />
          </div>
          <button className="btn btn-secondary btn-sm" type="submit" disabled={!!busy}>Import CSV</button>
        </form>
      </div>

      {selected && (
        <div className="card">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
            <h3>{selected.prospect.company_name} <span className="mono muted" style={{ fontSize: 12 }}>({selected.prospect.domain})</span></h3>
            <button className="btn btn-secondary btn-sm" onClick={() => setSelected(null)}>Close</button>
          </div>
          <p style={{ fontSize: 13, color: 'var(--text-2)', marginBottom: 10 }}>{selected.prospect.raw_text}</p>
          <div className="pill-list">
            {(selected.prospect.tech_stack || []).map((t, i) => <span key={i} className="pill">{t}</span>)}
          </div>
        </div>
      )}

      <div className="table-card">
        <table>
          <thead>
            <tr>
              <th>Company</th>
              <th>Industry</th>
              <th>Size</th>
              <th>Contact</th>
              <th>Detected Tech</th>
              <th>Source</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {prospects.map((p) => (
              <tr key={p.id}>
                <td>
                  <strong>{p.company_name}</strong>
                  <div className="mono muted" style={{ fontSize: 11.5 }}>{p.domain} · {p.location}</div>
                </td>
                <td>{p.industry || '—'}</td>
                <td className="mono">{p.size || '—'}</td>
                <td>
                  <div>{p.contact_name || '—'}</div>
                  <div className="muted" style={{ fontSize: 11.5 }}>{p.role}</div>
                </td>
                <td>
                  <div className="pill-list">
                    {(p.tech_stack || []).slice(0, 4).map((t, i) => <span key={i} className="pill">{t}</span>)}
                  </div>
                </td>
                <td><span className="badge t-idle">{p.source}</span></td>
                <td><button className="btn btn-secondary btn-sm" onClick={() => handleInspect(p.id)}>Inspect</button></td>
              </tr>
            ))}
            {prospects.length === 0 && (
              <tr><td colSpan={7} className="muted">No prospects stored yet. Load the offline seed demo on Setup or import CSV above.</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}
