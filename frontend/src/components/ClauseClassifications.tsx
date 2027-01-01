import type { ClauseClassification, Passage } from '../api/analysis'
import { clauseLabelNames } from '../data/clauseLabels'
import { EvidenceButton } from './EvidenceButton'

export function ClauseClassifications({ classification, onSelect }: {
  classification: ClauseClassification
  onSelect: (passage: Passage) => void
}) {
  const labelled = classification.clauses.filter((clause) => clause.labels.length > 0)
  const abstained = classification.clauses.length - labelled.length
  const omitted = classification.total_clauses - classification.clauses.length

  return (
    <section className="report-questions clause-classifications" aria-labelledby="clause-classifications-heading">
      <h3 id="clause-classifications-heading">AI-assisted clause categories</h3>
      <p className="report-note">A local model suggests topics for review. Potential concerns are assessed separately.</p>
      {labelled.length > 0 ? (
        <details>
          <summary>View {labelled.length} categorised {labelled.length === 1 ? 'clause' : 'clauses'}</summary>
          <ul className="analysis-findings">
            {labelled.map(({ evidence, labels }) => (
              <li className="report-finding" key={evidence.start}>
                <div className="clause-labels">{labels.map((label) => <span key={label}>{clauseLabelNames[label]}</span>)}</div>
                {evidence.page_number !== null && <p className="report-note">Page {evidence.page_number}</p>}
                <blockquote>{evidence.text}</blockquote>
                <EvidenceButton passage={evidence} onSelect={onSelect} label="Show clause passage" />
              </li>
            ))}
          </ul>
        </details>
      ) : <p className="report-note">The model did not assign any clause categories.</p>}
      {!!abstained && <p className="report-note">{abstained} {abstained === 1 ? 'clause was' : 'clauses were'} left unclassified.</p>}
      {!!omitted && <p className="report-note">The classifier reviewed the first {classification.clauses.length} clauses. The rules reviewed the full document text.</p>}
    </section>
  )
}
