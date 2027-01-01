import { ClauseClassifications } from './ClauseClassifications'
import { CompanyCheckPanel } from './CompanyCheckPanel'
import { EvidenceButton } from './EvidenceButton'
import { ImportantClauses } from './ImportantClauses'
import { useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import type { CompletedAnalysis, EmploymentDetails, Passage } from '../api/analysis'
import { companyPrefill } from '../data/companyPrefill'

const fields = [
  ['company_name', 'Company name', 'What is the legal name of the employer?'],
  ['job_title', 'Job title', 'What is the official job title?'],
  ['employment_type', 'Employment type', 'How will this role be classified?'],
  ['compensation', 'Compensation', 'What is the guaranteed pay, currency and payment schedule?'],
  ['duration', 'Duration', 'Is the engagement ongoing or fixed-term, and what are the dates?'],
  ['joining_date', 'Joining date', 'What is the expected start date?'],
  ['work_location', 'Work location', 'Where will I work, and what is the remote or on-site policy?'],
  ['notice_period', 'Notice period', 'What notice must either party give to end the arrangement?'],
  ['probation_period', 'Probation period', 'Is there a probation period and how long is it?'],
] as const satisfies ReadonlyArray<readonly [Exclude<keyof EmploymentDetails, 'employment_conditions'>, string, string]>

export function AnalysisReport({ analysis, actions }: { analysis: CompletedAnalysis; actions?: ReactNode }) {
  const [selected, setSelected] = useState<Passage | null>(null)
  const heading = useRef<HTMLHeadingElement>(null)
  const highlight = useRef<HTMLElement>(null)
  const { result, sourceText, sourceName, pages } = analysis
  const ocrPages = pages.filter(({ method }) => method === 'ocr').map(({ page_number }) => page_number)
  const incomplete = pages.filter(({ method, edited }) => method === 'unreadable' && !edited).map(({ page_number }) => page_number)
  const missing = fields.filter(([key]) => !result.details[key])
  const conditions = result.details.employment_conditions
  const questions = [
    ...new Set([
      ...result.concerns.map(({ question }) => question),
      ...missing.map(([, , question]) => question),
      ...(!conditions ? ['Are there any employment conditions I should review before signing?'] : []),
    ]),
  ]
  const detailedFields = fields.filter(([key]) => result.details[key])
  const company = companyPrefill(sourceText, result.details.company_name?.value)
  const characters = selected ? Array.from(sourceText) : null

  useEffect(() => {
    heading.current?.focus({ preventScroll: true })
    heading.current?.scrollIntoView({ block: 'start' })
  }, [])

  useEffect(() => {
    if (!selected || !highlight.current) return
    highlight.current.focus({ preventScroll: true })
    highlight.current.scrollIntoView({ block: 'center' })
  }, [selected])

  function selectPassage(passage: Passage) {
    if (passage === selected && highlight.current) {
      highlight.current.focus({ preventScroll: true })
      highlight.current.scrollIntoView({ block: 'center' })
      return
    }
    setSelected(passage)
  }

  return (
    <section className="analysis-report" aria-labelledby="analysis-report-heading">
      <header className="subpage-header">
        <p className="eyebrow">{sourceName}</p>
        <h2 ref={heading} id="analysis-report-heading" tabIndex={-1}>Your offer report</h2>
        <p>Review these findings against the original offer. They cannot establish whether an employer is genuine.</p>
        {result.fallback_reason && <p className="analysis-notice" role="status">
          {result.fallback_reason === 'model_busy'
            ? 'The local topic model was busy. This report uses deterministic checks. You can try analysis again later for clause classification.'
            : result.fallback_reason === 'model_error'
              ? 'The local topic model could not complete this analysis. Deterministic checks remain available.'
              : 'The local topic model is unavailable. This report uses deterministic checks.'}
        </p>}
        {!!ocrPages.length && <p className="analysis-notice">Pages read with OCR ({ocrPages.join(', ')}) may contain recognition errors. Verify important terms against your document.</p>}
        {!!incomplete.length && <p className="analysis-notice">Pages without readable text ({incomplete.join(', ')}) were not included in the analysis.</p>}
        {actions}
      </header>

      <section aria-labelledby="employment-details-heading">
        <h3 id="employment-details-heading">Employment details</h3>
        {detailedFields.length ? (
          <dl className="report-grid analysis-details">
            {detailedFields.map(([key, label]) => {
              const detail = result.details[key]!
              return (
                <div key={key} className="report-finding">
                  <dt className="eyebrow">{label}</dt>
                  <dd className="analysis-value">{detail.value}</dd>
                  <dd><EvidenceButton passage={detail.evidence} onSelect={selectPassage} label={`Show ${label.toLowerCase()} passage`} /></dd>
                </div>
              )
            })}
          </dl>
        ) : <p className="report-note">No employment details were identified.</p>}
      </section>

      <section aria-labelledby="conditions-heading">
        <h3 id="conditions-heading">Employment conditions</h3>
        {conditions?.length ? (
          <ul className="analysis-findings">
            {conditions.map((condition) => (
              <li className="report-finding" key={condition.start}>
                <blockquote>{condition.text}</blockquote>
                <EvidenceButton passage={condition} onSelect={selectPassage} label="Show condition passage" />
              </li>
            ))}
          </ul>
        ) : <p className="report-note">No employment conditions were identified.</p>}
      </section>

      <section aria-labelledby="concerns-heading">
        <h3 id="concerns-heading">Potential concerns</h3>
        {result.concerns.length ? (
          <ul className="analysis-findings">
            {result.concerns.map(({ category, explanation, question, evidence, requires_review, related_evidence }) => (
              <li className="report-finding" data-clause="payment" key={`${evidence.start}-${category}`}>
                <h4>{category}</h4>
                <blockquote>{evidence.text}</blockquote>
                <p className="report-note">{explanation}</p>
                <p className="analysis-question"><strong>Ask the recruiter</strong> {question}</p>
                <EvidenceButton passage={evidence} onSelect={selectPassage} label={`Show ${category.toLowerCase()} passage`} />
                {related_evidence && <EvidenceButton passage={related_evidence} onSelect={selectPassage} label="Show other employment term" />}
                {requires_review && <p className="report-note">Needs review. Confirm how this wording applies to your offer.</p>}
              </li>
            ))}
          </ul>
        ) : <p className="report-note">No potential concerns were identified in the available text. This does not establish that the offer is safe or genuine.</p>}
      </section>

      <ImportantClauses result={result} onSelect={selectPassage} />

      <section className="company-report-section" aria-labelledby="company-report-heading">
        <h3 id="company-report-heading">Company Check</h3>
        <details>
          <summary>Review company and recruiter details</summary>
          <CompanyCheckPanel key={JSON.stringify(company)} initialValues={company} />
        </details>
      </section>

      <section className="report-questions" aria-labelledby="missing-heading">
        <h3 id="missing-heading">Missing information</h3>
        {missing.length || !conditions ? (
          <ul>{missing.map(([key, label]) => <li key={key}>{label}</li>)}{!conditions && <li>Employment conditions</li>}</ul>
        ) : <p className="report-note">All supported fields were identified.</p>}
      </section>

      <section className="report-questions" aria-labelledby="recruiter-heading">
        <h3 id="recruiter-heading">Questions to ask your recruiter</h3>
        <ul>{(questions.length ? questions : ['Can you confirm these terms in the final written offer?']).map((question) => <li key={question}>{question}</li>)}</ul>
      </section>

      {result.clause_classification && <ClauseClassifications classification={result.clause_classification} onSelect={selectPassage} />}

      <section className="report-questions source-section" aria-labelledby="source-heading">
        <h3 id="source-heading">{pages.length ? 'Reviewed document text' : 'Original text'}</h3>
        <div className="source-text" tabIndex={0} role="region" aria-label="Original offer text">
          {selected && characters ? (
            <>
              {characters.slice(0, selected.start).join('')}
              <mark ref={highlight} tabIndex={-1} aria-label={`Supporting passage: ${selected.text}`}>
                {characters.slice(selected.start, selected.end).join('')}
              </mark>
              {characters.slice(selected.end).join('')}
            </>
          ) : sourceText}
        </div>
      </section>
    </section>
  )
}
