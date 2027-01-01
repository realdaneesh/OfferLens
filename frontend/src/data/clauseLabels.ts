import type { ClauseLabel } from '../api/analysis'

export const clauseLabelNames: Record<ClauseLabel, string> = {
  compensation: 'Compensation',
  upfront_payment: 'Upfront payments',
  fee_exemption: 'Fee exemptions',
  probation: 'Probation',
  notice_period: 'Notice period',
  employment_bond: 'Employment bonds',
  financial_penalty: 'Financial penalties',
  termination: 'Termination',
  working_conditions: 'Working conditions',
  personal_information: 'Personal information requests',
  acceptance_deadline: 'Acceptance deadlines',
  benefits: 'Benefits',
  confidentiality: 'Confidentiality',
  general: 'General clauses',
}
