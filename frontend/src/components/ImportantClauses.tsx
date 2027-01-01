import type { AnalysisResult, ClauseClassification, ClauseLabel, FinancialObligation, Passage } from '../api/analysis'
import { clauseLabelNames } from '../data/clauseLabels'
import { EvidenceButton } from './EvidenceButton'

const obligationNames: Record<FinancialObligation['kind'], string> = {
  payroll_deduction: 'Salary deduction',
  final_settlement_deduction: 'Final settlement deduction',
  training_repayment: 'Training cost repayment',
  minimum_service: 'Minimum service commitment',
  liquidated_damages: 'Liquidated damages',
  early_exit_charge: 'Early exit charge',
  repayment: 'Repayment or financial liability',
}

const fields = [
  ['amount', 'Amount or basis'],
  ['condition', 'Trigger'],
  ['responsible_party', 'Responsible party'],
  ['duration', 'Stated duration'],
] as const

const reviewLabels = new Set<ClauseLabel>([
  'financial_penalty', 'employment_bond', 'termination', 'notice_period', 'compensation', 'upfront_payment',
])

export function ImportantClauses({ result, onSelect }: {
  result: AnalysisResult
  onSelect: (passage: Passage) => void
}) {
  const obligations = result.financial_obligations ?? []
  const alreadyShown = [
    ...obligations.map(({ evidence }) => evidence),
    ...result.concerns.flatMap(({ evidence, related_evidence }) => related_evidence ? [evidence, related_evidence] : [evidence]),
  ].sort((left, right) => left.start - right.start)
  const manualReview: ClauseClassification['clauses'] = []
  let reviewedThrough = 0
  let rangeIndex = 0
  // Classifier evidence arrives in source order.
  for (const { evidence, labels } of result.clause_classification?.clauses ?? []) {
    while (rangeIndex < alreadyShown.length && alreadyShown[rangeIndex].start < evidence.end) {
      reviewedThrough = Math.max(reviewedThrough, alreadyShown[rangeIndex].end)
      rangeIndex += 1
    }
    const relevant = labels.filter((label) => reviewLabels.has(label))
    if (relevant.length && reviewedThrough <= evidence.start) {
      manualReview.push({ evidence, labels: relevant })
    }
  }

  return (
    <section className="important-clauses" aria-labelledby="important-clauses-heading">
      <h3 id="important-clauses-heading">Important clauses to review</h3>
      {obligations.length > 0 && (
        <ul className="analysis-findings">
          {obligations.map((obligation) => (
            <li className="report-finding" key={`${obligation.evidence.start}-${obligation.kind}`}>
              <h4>{obligationNames[obligation.kind]}</h4>
              <blockquote>{obligation.evidence.text}</blockquote>
              {fields.some(([key]) => obligation[key]) && (
                <dl className="obligation-details">
                  {fields.map(([key, label]) => {
                    const value = obligation[key]
                    return value ? (
                      <div key={key}>
                        <dt>{label}</dt>
                        <dd><EvidenceButton passage={value} onSelect={onSelect} label={value.text} /></dd>
                      </div>
                    ) : null
                  })}
                </dl>
              )}
              <EvidenceButton passage={obligation.evidence} onSelect={onSelect} label="Show obligation passage" />
            </li>
          ))}
        </ul>
      )}
      {manualReview.length > 0 && (
        <>
          <p className="report-note">The topic classifier selected these terms for manual review. They may be ordinary offer terms.</p>
          <ul className="analysis-findings">
            {manualReview.map(({ evidence, labels }) => (
              <li className="report-finding" key={evidence.start}>
                <div className="clause-labels">{labels.map((label) => <span key={label}>{clauseLabelNames[label]}</span>)}</div>
                {evidence.page_number !== null && <p className="report-note">Page {evidence.page_number}</p>}
                <blockquote>{evidence.text}</blockquote>
                <EvidenceButton passage={evidence} onSelect={onSelect} label="Show review passage" />
              </li>
            ))}
          </ul>
        </>
      )}
      {obligations.length === 0 && manualReview.length === 0 && (
        <p className="report-note">No passages were selected here. Check repayment, notice and compensation terms in the original offer.</p>
      )}
    </section>
  )
}
