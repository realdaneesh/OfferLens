import type { CompletedAnalysis, Passage } from '../api/analysis'
import type { ComparisonOffers, Priority } from './comparison'

export interface ExportDetail { value: string; excerpt?: string }
export interface ExportedReport {
  title: string
  details: Record<string, ExportDetail | null>
  concerns: { category: string; explanation: string; question: string; excerpt?: string }[]
  financial_obligations: { kind: string; amount?: string; condition?: string; duration?: string; excerpt?: string }[]
  terms: Record<string, { value: string; state: string; annual_equivalent?: string; excerpt?: string }[]>
  missing: string[]
  ocr_warning: boolean
  classification_status: 'model' | 'rules_only'
  fallback_reason: 'model_unavailable' | 'model_busy' | 'model_error' | null
}
export interface ExportedComparison { offers: (ExportedReport | null)[]; priorities: Priority[] }

function excerpt(passage: Passage | null | undefined, include: boolean) {
  return include && passage?.text ? Array.from(passage.text).slice(0, 600).join('') : undefined
}

export function snapshotReport(offer: CompletedAnalysis, includeEvidence: boolean): ExportedReport {
  const { details, concerns, financial_obligations = [], comparison_terms = {} } = offer.result
  return {
    title: [details.company_name?.value, details.job_title?.value].filter(Boolean).join(' · ') || 'Untitled offer',
    details: Object.fromEntries(Object.entries(details).filter(([key]) => key !== 'employment_conditions').map(([key, detail]) =>
      [key, detail ? { value: detail.value, excerpt: excerpt(detail.evidence, includeEvidence) } : null])),
    concerns: concerns.map(({ category, explanation, question, evidence }) =>
      ({ category, explanation, question, excerpt: excerpt(evidence, includeEvidence) })),
    financial_obligations: financial_obligations.map(({ kind, amount, condition, duration, evidence }) =>
      ({ kind, amount: amount?.text, condition: condition?.text, duration: duration?.text, excerpt: excerpt(evidence, includeEvidence) })),
    terms: Object.fromEntries(Object.entries(comparison_terms).map(([key, values]) =>
      [key, (values ?? []).map(({ value, state, pay, evidence }) =>
        ({ value, state, annual_equivalent: pay?.annual_equivalent ?? undefined, excerpt: excerpt(evidence, includeEvidence) }))])),
    missing: Object.entries(details).filter(([, detail]) => detail === null).map(([key]) => key.replaceAll('_', ' ')),
    ocr_warning: offer.pages.some(({ method }) => method === 'ocr' || method === 'unreadable'),
    classification_status: offer.result.classification_status ?? (offer.result.clause_classification ? 'model' : 'rules_only'),
    fallback_reason: offer.result.fallback_reason ?? null,
  }
}

export function snapshotComparison(offers: ComparisonOffers, priorities: Priority[], includeEvidence: boolean): ExportedComparison {
  return { offers: offers.map((offer) => offer ? snapshotReport(offer, includeEvidence) : null), priorities }
}
