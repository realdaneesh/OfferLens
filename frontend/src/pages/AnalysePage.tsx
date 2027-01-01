import { ArrowLeft, ArrowUpRight, GitCompareArrows } from 'lucide-react'
import { Link } from 'react-router'
import type { CompletedAnalysis } from '../api/analysis'
import { AnalysisReport } from '../components/AnalysisReport'
import { OfferInput } from '../components/OfferInput'
import { ExportReport } from '../components/ExportReport'

export function AnalysePage({ report, onReport, comparisonOffers, onCompare }: {
  report: CompletedAnalysis | null
  onReport: (report: CompletedAnalysis | null) => void
  comparisonOffers: (CompletedAnalysis | null)[]
  onCompare: (offer: CompletedAnalysis) => void
}) {
  const added = report !== null && comparisonOffers.includes(report)
  const full = comparisonOffers.every(Boolean)
  return (
    <div className="wrapper subpage analyse-workspace">
      <Link className="back-link" to="/"><ArrowLeft size={18} aria-hidden="true" /> Back to home</Link>
      <header className="subpage-header">
        <h1>Analyse your offer</h1>
        <p>Upload a PDF or image, or paste your offer letter or recruitment email.</p>
      </header>
      <OfferInput showSample onReset={() => onReport(null)} onComplete={onReport} />
      {report && <AnalysisReport analysis={report} actions={(
        <div className="analysis-actions">
          <ExportReport kind="analysis" offer={report} />
          {added || full ? (
            <Link to="/compare" className="button button-secondary">Open comparison <ArrowUpRight size={18} aria-hidden="true" /></Link>
          ) : (
            <button type="button" className="button button-secondary" onClick={() => onCompare(report)}>
              <GitCompareArrows size={18} aria-hidden="true" /> Add to comparison
            </button>
          )}
          {added && <p role="status" className="report-note">Offer added to this session’s comparison.</p>}
          {!added && full && <p className="report-note">All three comparison slots are filled. Replace or remove an offer in Compare.</p>}
        </div>
      )} />}
    </div>
  )
}
