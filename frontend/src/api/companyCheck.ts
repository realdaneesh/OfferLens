import { apiUrl } from './url'

export interface CompanyCheckInput {
  company_name: string
  company_website: string
  recruiter_email: string
  company_id: string
  udyam_number: string
}

export type CheckStatus = 'record_found' | 'details_match' | 'discrepancy_detected' | 'unable_to_verify' | 'manual_verification_required'

export interface CompanyCheckReport {
  company_name: string
  company_domain: string | null
  recruiter_domain: string | null
  checks: {
    check: string
    status: CheckStatus
    observed: string
    source: string
    source_url: string | null
    limitations: string
    next_action: string
  }[]
}

export const emptyCompanyCheck: CompanyCheckInput = {
  company_name: '', company_website: '', recruiter_email: '', company_id: '', udyam_number: '',
}

export class CompanyCheckError extends Error {
  field?: keyof CompanyCheckInput

  constructor(message: string, field?: keyof CompanyCheckInput) {
    super(message)
    this.field = field
  }
}

export async function submitCompanyCheck(input: CompanyCheckInput, signal: AbortSignal): Promise<CompanyCheckReport> {
  const response = await fetch(apiUrl('/api/company-check'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(input),
    cache: 'no-store',
    signal,
  })
  if (response.ok) return await response.json() as CompanyCheckReport
  const payload: { detail?: { message?: string; field?: string } } | null = await response.json().catch(() => null)
  const field = payload?.detail?.field
  throw new CompanyCheckError(
    payload?.detail?.message || 'Company Check is unavailable right now. Try again shortly.',
    field && Object.hasOwn(emptyCompanyCheck, field) ? field as keyof CompanyCheckInput : undefined,
  )
}
