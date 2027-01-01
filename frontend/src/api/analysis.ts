import { apiUrl } from './url'

export const MAX_UPLOAD_BYTES = 5 * 1024 * 1024
export const MAX_TEXT_CHARACTERS = 100_000

export interface Passage {
  text: string
  start: number
  end: number
}

export interface Detail {
  value: string
  evidence: Passage
}

export interface EmploymentDetails {
  company_name: Detail | null
  job_title: Detail | null
  employment_type: Detail | null
  compensation: Detail | null
  duration: Detail | null
  joining_date: Detail | null
  work_location: Detail | null
  notice_period: Detail | null
  probation_period: Detail | null
  employment_conditions: Passage[] | null
}

export type ClauseLabel =
  | 'compensation' | 'upfront_payment' | 'fee_exemption' | 'probation' | 'notice_period'
  | 'employment_bond' | 'financial_penalty' | 'termination' | 'working_conditions'
  | 'personal_information' | 'acceptance_deadline' | 'benefits' | 'confidentiality' | 'general'

export interface PageSpan {
  page_number: number
  start: number
  end: number
}

export interface ClauseClassification {
  model: 'tfidf' | 'minilm' | 'hybrid'
  total_clauses: number
  clauses: { evidence: Passage & { page_number: number | null }; labels: ClauseLabel[] }[]
}

export interface FinancialObligation {
  kind: 'payroll_deduction' | 'final_settlement_deduction' | 'training_repayment'
    | 'minimum_service' | 'liquidated_damages' | 'early_exit_charge' | 'repayment'
  evidence: Passage
  amount: Passage | null
  condition: Passage | null
  responsible_party: Passage | null
  duration: Passage | null
}

export type ComparisonKey =
  | 'company_name' | 'job_title' | 'compensation' | 'guaranteed_pay' | 'variable_pay'
  | 'duration' | 'work_location' | 'work_mode' | 'probation_period' | 'notice_period'
  | 'employment_bond' | 'benefits' | 'financial_obligations'

export interface ComparisonTerm extends Detail {
  state: 'stated' | 'absent' | 'unknown'
  pay?: {
    basis: string
    currency: string | null
    period: string | null
    annual_equivalent: string | null
  } | null
}

export interface AnalysisResult {
  classification_status?: 'model' | 'rules_only'
  fallback_reason?: 'model_unavailable' | 'model_busy' | 'model_error' | null
  model_inference_ms?: number | null
  clause_classification: ClauseClassification | null
  details: EmploymentDetails
  concerns: {
    category: string
    explanation: string
    question: string
    evidence: Passage
    requires_review?: boolean
    related_evidence?: Passage | null
  }[]
  financial_obligations?: FinancialObligation[]
  comparison_terms?: Partial<Record<ComparisonKey, ComparisonTerm[]>>
}

export interface ExtractedPage {
  page_number: number
  method: 'text' | 'ocr' | 'unreadable'
  text: string
  issue: string | null
}

export interface ExtractedDocument {
  text: string
  page_count: number
  image_only_pages: number[]
  pages: ExtractedPage[]
  ocr_duration_ms?: number
}

export interface CompletedAnalysis {
  sourceText: string
  sourceName: string
  result: AnalysisResult
  pageSpans: PageSpan[]
  pages: (Pick<ExtractedPage, 'page_number' | 'method'> & { edited: boolean })[]
}

function errorMessage(payload: unknown): string | undefined {
  if (typeof payload !== 'object' || payload === null || !('detail' in payload)) return
  const detail = payload.detail
  if (typeof detail === 'object' && detail !== null && 'message' in detail && typeof detail.message === 'string') {
    return detail.message
  }
}

async function request<T>(path: string, options: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(apiUrl(path), { ...options, method: 'POST', cache: 'no-store' })
  } catch (error) {
    if (options.signal?.aborted) throw error
    throw new Error('Could not reach the analysis service. Check your connection and try again.', { cause: error })
  }

  if (!response.ok) {
    const payload: unknown = await response.json().catch(() => null)
    throw new Error(errorMessage(payload) ?? 'The analysis service could not complete this request. Please try again.')
  }

  return response.json().catch((error: unknown) => {
    throw new Error('The analysis service returned an unreadable response. Please try again.', { cause: error })
  }) as Promise<T>
}

export function extractDocument(file: File, type: 'pdf' | 'image', signal: AbortSignal) {
  const body = new FormData()
  body.set('file', file)
  return request<ExtractedDocument>(`/api/extract-${type}`, { body, signal })
}

export function assembleDocument(pages: ExtractedPage[], drafts: string[]) {
  const parts: string[] = []
  const pageSpans: PageSpan[] = []
  let offset = 0
  pages.forEach(({ page_number }, index) => {
    const text = drafts[index].trim()
    if (!text) return
    const start = offset + (parts.length ? 2 : 0)
    offset = start + Array.from(text).length
    parts.push(text)
    pageSpans.push({ page_number, start, end: offset })
  })
  return { text: parts.join('\n\n'), pageSpans }
}

export function analyseText(text: string, signal: AbortSignal, pageSpans: PageSpan[] = []) {
  return request<AnalysisResult>('/api/analyse-text', {
    body: JSON.stringify({ text, page_spans: pageSpans }),
    headers: { 'Content-Type': 'application/json' },
    signal,
  })
}
