import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useLocation } from 'react-router'
import { useAuth } from '../auth/useAuth'
import { authConfigured } from '../auth/supabase'
import { saveHistory } from '../data/history'
import { snapshotComparison, snapshotReport } from '../data/historySnapshot'
import type { CompletedAnalysis } from '../api/analysis'
import type { CompanyCheckReport } from '../api/companyCheck'
import type { ComparisonOffers, Priority } from '../data/comparison'

type Props =
  | { kind: 'analysis'; offer: CompletedAnalysis }
  | { kind: 'comparison'; offers: ComparisonOffers; priorities: Priority[] }
  | { kind: 'company_check'; report: CompanyCheckReport }

export function SaveHistory(props: Props) {
  const { session } = useAuth()
  const { pathname } = useLocation()
  const [open, setOpen] = useState(false)
  const [evidence, setEvidence] = useState(false)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const defaultTitle = props.kind === 'analysis'
    ? snapshotReport(props.offer, false).title
    : props.kind === 'comparison' ? 'Offer comparison' : props.report.company_name || 'Company Check'
  const [title, setTitle] = useState(defaultTitle)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setMessage('')
    try {
      const data = props.kind === 'analysis' ? snapshotReport(props.offer, evidence)
        : props.kind === 'comparison' ? snapshotComparison(props.offers, props.priorities, evidence)
          : props.report
      await saveHistory(props.kind, title, data, evidence)
      setOpen(false)
      setMessage('Saved to your dashboard.')
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Could not save this item.')
    } finally { setBusy(false) }
  }

  return <div className="history-save">
    {session && <button type="button" className="button button-secondary" onClick={() => { setTitle(defaultTitle); setEvidence(false); setMessage(''); setOpen(true) }}>Save {props.kind === 'comparison' ? 'comparison' : props.kind === 'analysis' ? 'report' : 'company check'}</button>}
    {!session && <Link className="button button-secondary" to={authConfigured ? '/login' : '/dashboard'} state={{ from: pathname }}>Sign in to save</Link>}
    {open && <form className="history-save-form report-finding" onSubmit={submit}>
      <h3>Save to your account</h3>
      <p className="report-note">We retain the title and {props.kind === 'company_check' ? 'company check results' : 'extracted fields, concerns and comparison terms'}. Uploaded files and full extracted text are not saved.</p>
      {props.kind !== 'company_check' && <label className="history-check"><input type="checkbox" checked={evidence} onChange={(event) => setEvidence(event.target.checked)} /> Include short supporting evidence excerpts</label>}
      <label className="history-field">Title <input required maxLength={200} value={title} onChange={(event) => setTitle(event.target.value)} /></label>
      <div className="history-controls"><button className="button button-primary" disabled={busy} type="submit">{busy ? 'Saving…' : 'Confirm save'}</button><button className="button button-secondary" type="button" onClick={() => setOpen(false)}>Cancel</button></div>
    </form>}
    {message && <p role="status" className="report-note">{message}</p>}
  </div>
}
