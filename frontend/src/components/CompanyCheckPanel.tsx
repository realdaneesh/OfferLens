import { ArrowUpRight, Search } from 'lucide-react'
import { useEffect, useId, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { CompanyCheckError, emptyCompanyCheck, submitCompanyCheck } from '../api/companyCheck'
import type { CheckStatus, CompanyCheckInput, CompanyCheckReport } from '../api/companyCheck'
import './company-check.css'
import { ExportReport } from './ExportReport'

const fields = [
  { name: 'company_name', label: 'Company name', placeholder: 'Legal company name', maxLength: 160 },
  { name: 'company_website', label: 'Website or domain', placeholder: 'example.com', maxLength: 500, inputMode: 'url' },
  { name: 'recruiter_email', label: 'Recruiter email', placeholder: 'recruiter@example.com', maxLength: 254, inputMode: 'email' },
  { name: 'company_id', label: 'CIN or LLPIN', placeholder: 'If available', maxLength: 32 },
  { name: 'udyam_number', label: 'Udyam number', placeholder: 'UDYAM-XX-00-0000000', maxLength: 32 },
] as const

const statuses: Record<CheckStatus, string> = {
  record_found: 'Record found',
  details_match: 'Details match',
  discrepancy_detected: 'Discrepancy detected',
  unable_to_verify: 'Unable to verify',
  manual_verification_required: 'Manual verification required',
}

const registries = [
  { name: 'MCA Master Data Services', url: 'https://www.mca.gov.in/content/mca/global/en/mca/master-data/MDS.html' },
  { name: 'Udyam registration verification', url: 'https://udyamregistration.gov.in/Udyam_Verify.aspx' },
]

function SourceLink({ name, url }: { name: string; url: string }) {
  return <a className="company-source-link" href={url} target="_blank" rel="noopener noreferrer">{name}<ArrowUpRight size={15} aria-hidden="true" /></a>
}

export function CompanyCheckPanel({ initialValues, currentReport, onReport }: {
  initialValues?: CompanyCheckInput
  currentReport?: CompanyCheckReport | null
  onReport?: (report: CompanyCheckReport | null) => void
}) {
  const id = useId()
  const [input, setInput] = useState(initialValues ?? emptyCompanyCheck)
  const [localReport, setLocalReport] = useState<CompanyCheckReport | null>(null)
  const report = onReport ? currentReport ?? null : localReport
  const setReport = onReport ?? setLocalReport
  const [error, setError] = useState<CompanyCheckError | null>(null)
  const [pending, setPending] = useState(false)
  const request = useRef<AbortController | null>(null)
  const reportTitle = useRef<HTMLHeadingElement>(null)
  const form = useRef<HTMLFormElement>(null)
  const hasPrefill = !!initialValues && Object.values(initialValues).some(Boolean)
  const PanelHeading = initialValues ? 'h4' : 'h2'

  useEffect(() => () => request.current?.abort(), [])
  useEffect(() => {
    if (report) reportTitle.current?.focus()
  }, [report])
  useEffect(() => {
    const field = error?.field ? form.current?.elements.namedItem(error.field) : null
    if (field instanceof HTMLInputElement) field.focus()
  }, [error])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (request.current) return
    setReport(null)
    setError(null)
    if (!Object.values(input).some((value) => value.trim())) {
      setError(new CompanyCheckError('Enter at least one company or recruiter detail.'))
      return
    }
    const controller = new AbortController()
    request.current = controller
    setPending(true)
    try {
      const findings = await submitCompanyCheck(input, controller.signal)
      if (!controller.signal.aborted) setReport(findings)
    } catch (failure) {
      if (!controller.signal.aborted) setError(failure instanceof CompanyCheckError
        ? failure : new CompanyCheckError('Could not reach Company Check. Try again shortly.'))
    } finally {
      if (!controller.signal.aborted) {
        request.current = null
        setPending(false)
      }
    }
  }

  return (
    <div className="company-check">
      <form ref={form} className="company-form report-finding" onSubmit={submit} aria-busy={pending} aria-describedby={`${id}-privacy`}>
        {hasPrefill && <p className="company-prefill">Details from your offer are prefilled. Review and correct them before running checks.</p>}
        <fieldset disabled={pending}>
          <legend className="visually-hidden">Company and recruiter details</legend>
          <div className="company-form-grid">
            {fields.map((field) => (
              <div className="company-field" key={field.name}>
                <label htmlFor={`${id}-${field.name}`}>{field.label}</label>
                <input
                  id={`${id}-${field.name}`}
                  name={field.name}
                  value={input[field.name]}
                  placeholder={field.placeholder}
                  maxLength={field.maxLength}
                  inputMode={'inputMode' in field ? field.inputMode : undefined}
                  autoCorrect="off"
                  autoComplete="off"
                  spellCheck={false}
                  aria-invalid={error?.field === field.name || undefined}
                  aria-describedby={error?.field === field.name ? `${id}-error` : undefined}
                  onChange={(event) => {
                    setInput({ ...input, [field.name]: event.currentTarget.value })
                    setReport(null)
                    setError(null)
                  }}
                />
              </div>
            ))}
          </div>
          <div className="company-form-actions">
            <button className="button button-primary" type="submit"><Search size={18} aria-hidden="true" /> Run company checks</button>
            {pending && <p role="status">Checking public domain records…</p>}
          </div>
        </fieldset>
        <p id={`${id}-privacy`} className="report-note">External lookups use only domain names. Offer text, email addresses and registration identifiers stay out of those requests.</p>
        {error && <p id={`${id}-error`} className="analysis-notice" role="alert">{error.message}</p>}
      </form>

      {report ? (
        <section className="company-results" aria-labelledby={`${id}-report`}>
          <PanelHeading id={`${id}-report`} ref={reportTitle} tabIndex={-1}>
            Verification report{report.company_name && ` for ${report.company_name}`}
          </PanelHeading>
          <p className="report-note">These results describe individual checks. They cannot establish that a company, recruiter or offer is genuine.</p>
          <ExportReport kind="company_check" report={report} />
          <ul className="company-evidence">
            {report.checks.map(({ check, status, observed, source, source_url, limitations, next_action }, index) => (
              <li className="report-finding" key={`${index}-${check}`}>
                <div className="company-evidence-heading">
                  <h5>{check}</h5>
                  <span className="company-status" data-status={status}>{statuses[status]}</span>
                </div>
                <p>{observed}</p>
                <dl>
                  <div><dt>Source</dt><dd>{source_url ? <SourceLink name={source} url={source_url} /> : source}</dd></div>
                  <div><dt>Limitations</dt><dd>{limitations}</dd></div>
                  <div><dt>Next action</dt><dd>{next_action}</dd></div>
                </dl>
              </li>
            ))}
          </ul>
        </section>
      ) : (
        <section className="company-registry" aria-labelledby={`${id}-registries`}>
          <PanelHeading id={`${id}-registries`}>Official Indian registry checks</PanelHeading>
          <p className="report-note">Search MCA using the legal name, CIN or LLPIN. Use the Udyam number on the MSME portal. Complete any challenge on the official site, then compare the legal name and address with your offer.</p>
          <ul>{registries.map(({ name, url }) => <li key={url}><SourceLink name={name} url={url} /></li>)}</ul>
        </section>
      )}
    </div>
  )
}
