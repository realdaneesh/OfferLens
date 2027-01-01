import { Download } from 'lucide-react'
import { useState } from 'react'
import { buildExportPayload, downloadExport } from '../data/exportPayload'
import type { ExportSource } from '../data/exportPayload'
import './export.css'

export function ExportReport(props: ExportSource) {
  const [open, setOpen] = useState(false)
  const [evidence, setEvidence] = useState(false)
  const [message, setMessage] = useState('')
  const label = props.kind === 'comparison' ? 'comparison' : props.kind === 'analysis' ? 'report' : 'company check'

  function exportFile() {
    try {
      downloadExport(buildExportPayload(props, evidence))
      setOpen(false)
      setMessage('JSON report downloaded to this device.')
    } catch {
      setMessage('Could not prepare the download. Try again.')
    }
  }

  return <div className="report-export">
    <button type="button" className="button button-secondary" onClick={() => { setOpen((current) => !current); setMessage('') }} aria-expanded={open}>
      <Download size={18} aria-hidden="true" /> Export {label}
    </button>
    {open && <div className="report-export-options report-finding">
      <h3>Export {label}</h3>
      <p className="report-note">Download a JSON summary to your device. OfferLens does not save this report in browser storage. The full uploaded document and extracted text are excluded.</p>
      {props.kind !== 'company_check' && <label className="report-export-check">
        <input type="checkbox" checked={evidence} onChange={(event) => setEvidence(event.currentTarget.checked)} />
        Include short supporting evidence excerpts
      </label>}
      <div className="report-export-actions">
        <button className="button button-primary" type="button" onClick={exportFile}>Download JSON</button>
        <button className="button button-secondary" type="button" onClick={() => setOpen(false)}>Cancel</button>
      </div>
    </div>}
    {message && <p role="status" className="report-note">{message}</p>}
  </div>
}
