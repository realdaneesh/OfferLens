import { useEffect, useState } from 'react'
import { Link, Navigate, useLocation } from 'react-router'
import { useAuth } from '../auth/useAuth'
import { authConfigured } from '../auth/supabase'
import { deleteHistory, exportHistory, listHistory } from '../data/history'
import type { HistoryKind, HistoryRow } from '../data/history'
import type { SavedComparison, SavedReport } from '../data/historySnapshot'
import type { CompanyCheckReport } from '../api/companyCheck'
import './history.css'

const names: Record<HistoryKind, string> = { analysis: 'Analysis', comparison: 'Comparison', company_check: 'Company Check' }

function SavedReportView({ report }: { report: SavedReport }) {
  return <div className="history-detail">
    <h3>{report.title}</h3>
    {report.fallback_reason && <p className="analysis-notice">This report used deterministic topic checks. The local model was {report.fallback_reason === 'model_busy' ? 'busy' : report.fallback_reason === 'model_unavailable' ? 'unavailable' : 'unable to complete classification'}.</p>}
    {report.ocr_warning && <p className="analysis-notice">OCR was used. Confirm important terms against the original document.</p>}
    <h4>Employment details</h4>
    <dl className="history-data">{Object.entries(report.details).map(([key, detail]) => <div key={key}><dt>{key.replaceAll('_', ' ')}</dt><dd>{detail?.value ?? 'Not stated'}{detail?.excerpt && <blockquote>{detail.excerpt}</blockquote>}</dd></div>)}</dl>
    <h4>Comparison terms</h4>
    <dl className="history-data">{Object.entries(report.terms).map(([key, terms]) => <div key={key}><dt>{key.replaceAll('_', ' ')}</dt><dd>{terms.map((term, index) => <p key={index}>{term.value}{term.annual_equivalent && ` · Annual equivalent ${term.annual_equivalent}`}{term.excerpt && <blockquote>{term.excerpt}</blockquote>}</p>)}</dd></div>)}</dl>
    <h4>Potential concerns</h4>
    {report.concerns.length ? <ul>{report.concerns.map((concern, index) => <li key={index}><strong>{concern.category}</strong><p>{concern.explanation}</p><p>Ask: {concern.question}</p>{concern.excerpt && <blockquote>{concern.excerpt}</blockquote>}</li>)}</ul> : <p>None detected. This does not establish safety or authenticity.</p>}
    <h4>Financial obligations</h4>
    {report.financial_obligations.length ? <ul>{report.financial_obligations.map((item, index) => <li key={index}>{item.kind.replaceAll('_', ' ')}{item.amount && ` · ${item.amount}`}{item.condition && ` · ${item.condition}`}{item.duration && ` · ${item.duration}`}{item.excerpt && <blockquote>{item.excerpt}</blockquote>}</li>)}</ul> : <p>None detected.</p>}
    <h4>Missing information</h4><p>{report.missing.length ? report.missing.join(', ') : 'No supported fields missing'}</p>
  </div>
}

function HistoryDetail({ row }: { row: HistoryRow }) {
  if (row.kind === 'analysis') return <SavedReportView report={row.data as SavedReport} />
  if (row.kind === 'comparison') return <div className="history-detail"><h3>{row.title}</h3><p>Saved priorities: {(row.data as SavedComparison).priorities.join(', ') || 'None'}</p><div className="history-comparison">{(row.data as SavedComparison).offers.map((offer, index) => offer && <SavedReportView key={index} report={offer} />)}</div></div>
  const report = row.data as CompanyCheckReport
  return <div className="history-detail"><h3>{report.company_name || row.title}</h3><ul>{report.checks.map((check, index) => <li key={index}><strong>{check.check}</strong><p>{check.observed}</p><p>{check.limitations}</p><p>Next action: {check.next_action}</p></li>)}</ul></div>
}

export function DashboardPage() {
  const { session, loading } = useAuth()
  const location = useLocation()
  const [items, setItems] = useState<HistoryRow[]>([])
  const [selected, setSelected] = useState<HistoryRow | null>(null)
  const [query, setQuery] = useState('')
  const [filter, setFilter] = useState<HistoryKind | 'all'>('all')
  const [busy, setBusy] = useState(false)
  const [loadingItems, setLoadingItems] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!session?.user.id) return
    let active = true
    listHistory().then((rows) => { if (active) setItems(rows) }).catch((failure) => { if (active) setError(failure.message) })
      .finally(() => { if (active) setLoadingItems(false) })
    return () => { active = false }
  }, [session?.user.id])

  if (loading) return <div className="wrapper subpage"><p role="status">Checking your session…</p></div>
  if (!session) return <Navigate to={authConfigured ? '/login' : '/signup'} state={{ from: location.pathname }} replace />

  async function remove(row: HistoryRow) {
    if (!window.confirm(`Permanently delete “${row.title}”?`)) return
    setBusy(true); setError('')
    try { await deleteHistory(row.kind, row.id); setItems((current) => current.filter((item) => item.id !== row.id)); setSelected(null) }
    catch (failure) { setError(failure instanceof Error ? failure.message : 'Delete failed.') }
    finally { setBusy(false) }
  }

  const visible = items.filter((row) => (filter === 'all' || row.kind === filter) && row.title.toLowerCase().includes(query.toLowerCase()))
  return <div className="wrapper subpage history-page">
    <header className="subpage-header"><p className="eyebrow">Your workspace</p><h1>Saved history</h1><p>Only items you explicitly save appear here. Uploaded documents and full extracted text are not stored.</p></header>
    <div className="history-toolbar"><label className="history-field">Search <input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search saved titles" /></label><label className="history-field">Show <select value={filter} onChange={(event) => setFilter(event.target.value as HistoryKind | 'all')}><option value="all">All saved items</option>{(Object.keys(names) as HistoryKind[]).map((kind) => <option key={kind} value={kind}>{names[kind]}</option>)}</select></label></div>
    {error && <p className="analysis-notice" role="alert">{error}</p>}
    {loadingItems ? <p role="status" className="report-note">Loading saved history…</p> : visible.length ? <ul className="history-list">{visible.map((row) => <li className="history-card" key={`${row.kind}-${row.id}`}><span className="eyebrow">{names[row.kind]}</span><h2>{row.title}</h2><p className="report-note">Saved {new Date(row.created_at).toLocaleDateString()} · Evidence excerpts {row.evidence_included ? 'included' : 'not included'}</p><div className="history-controls"><button type="button" className="button button-secondary" onClick={() => setSelected(row)}>Open</button><button type="button" className="evidence-link" onClick={() => exportHistory(row)}>Export JSON</button><button type="button" className="evidence-link" disabled={busy} onClick={() => remove(row)}>Delete</button></div></li>)}</ul> : <p className="report-note">{items.length ? 'No saved items match this search.' : 'No saved items yet. Analyse an offer, compare offers or run a Company Check to save results.'}</p>}
    <p className="history-links"><Link to="/analyse">Analyse an offer</Link><Link to="/compare">Compare offers</Link><Link to="/company-check">Company Check</Link></p>
    {selected && <section className="history-open" aria-label="Saved item"><div className="history-controls"><button className="evidence-link" type="button" onClick={() => setSelected(null)}>Close saved item</button><button className="evidence-link" type="button" onClick={() => exportHistory(selected)}>Export JSON</button></div><HistoryDetail row={selected} /></section>}
  </div>
}
