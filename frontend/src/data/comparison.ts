import type { ComparisonKey, ComparisonTerm, CompletedAnalysis, Passage } from '../api/analysis'

export const offerSlots = [0, 1, 2] as const
export type OfferSlot = (typeof offerSlots)[number]
export type ComparisonOffers = [CompletedAnalysis | null, CompletedAnalysis | null, CompletedAnalysis | null]
export const offerLetters = ['A', 'B', 'C'] as const

export const priorities = [
  { id: 'compensation', label: 'Compensation' },
  { id: 'flexibility', label: 'Flexibility' },
  { id: 'notice', label: 'Shorter notice' },
] as const
export type Priority = (typeof priorities)[number]['id']

export type RowKey = ComparisonKey | 'concerns' | 'missing'
export const rows: { key: RowKey; title: string; priority?: Priority }[] = [
  { key: 'company_name', title: 'Company' },
  { key: 'job_title', title: 'Job title' },
  { key: 'compensation', title: 'Salary or stipend', priority: 'compensation' },
  { key: 'guaranteed_pay', title: 'Guaranteed or fixed pay', priority: 'compensation' },
  { key: 'variable_pay', title: 'Variable compensation', priority: 'compensation' },
  { key: 'duration', title: 'Employment duration' },
  { key: 'work_location', title: 'Work location', priority: 'flexibility' },
  { key: 'work_mode', title: 'Work mode', priority: 'flexibility' },
  { key: 'probation_period', title: 'Probation' },
  { key: 'notice_period', title: 'Notice period', priority: 'notice' },
  { key: 'employment_bond', title: 'Employment bonds' },
  { key: 'benefits', title: 'Benefits' },
  { key: 'financial_obligations', title: 'Financial obligations' },
  { key: 'concerns', title: 'Potential concerns' },
  { key: 'missing', title: 'Missing information' },
]

const obligationLabels = {
  payroll_deduction: 'Salary deduction',
  final_settlement_deduction: 'Final settlement deduction',
  training_repayment: 'Training cost repayment',
  minimum_service: 'Minimum service commitment',
  liquidated_damages: 'Liquidated damages',
  early_exit_charge: 'Early exit charge',
  repayment: 'Repayment or financial liability',
}
const conflictRows = new Set<RowKey>(['compensation', 'guaranteed_pay', 'notice_period'])
const legacyDetailRows = ['company_name', 'job_title', 'compensation', 'duration', 'work_location', 'probation_period', 'notice_period'] as const

export interface Observation extends Omit<ComparisonTerm, 'evidence'> {
  evidence?: Passage
  supporting?: { label: string; evidence: Passage }[]
}

export interface ComparisonCell {
  observations: Observation[]
  conflict?: boolean
}

function normalized(value: string) {
  return value.trim().replace(/[.!?]$/, '').replace(/\s+/g, ' ').toLowerCase()
}

function uniqueTerms(terms: Observation[]) {
  return terms.filter((item, index) => terms.findIndex((other) =>
    other.evidence?.start === item.evidence?.start && other.value === item.value) === index)
}

function conflictingRates(observations: Observation[]) {
  const equivalents = new Map<string, string>()
  for (const { pay } of observations) {
    if (!pay?.annual_equivalent || !pay.currency) continue
    const key = `${pay.currency}:${pay.basis}`
    const previous = equivalents.get(key)
    if (previous && previous !== pay.annual_equivalent) return true
    equivalents.set(key, pay.annual_equivalent)
  }
  return false
}

export function compareOffer(analysis: CompletedAnalysis): Record<RowKey, ComparisonCell> {
  const { result } = analysis
  const terms = result.comparison_terms ?? {}
  const obligations = result.financial_obligations ?? []
  const concernConflict = result.concerns.filter(({ category }) => category === 'Conflicting employment terms')
  const cells = {} as Record<RowKey, ComparisonCell>
  for (const row of rows) {
    if (row.key === 'missing') continue
    if (row.key === 'concerns') {
      cells.concerns = {
        observations: result.concerns.map(({ category, evidence, explanation, related_evidence }) => ({
          state: 'stated', value: `${category}. ${explanation}`, evidence,
          supporting: related_evidence ? [{ label: 'Other stated term', evidence: related_evidence }] : undefined,
        })),
      }
      continue
    }

    const primary = row.key
    let observations: Observation[] = [...(terms[primary] ?? [])]
    if (!result.comparison_terms) {
      const legacyKey = legacyDetailRows.find((field) => field === primary)
      const legacy = legacyKey ? result.details[legacyKey] : null
      if (legacy) observations = [{ ...legacy, state: 'stated' }]
    }
    if (primary === 'compensation' && !observations.length) observations = [...(terms.guaranteed_pay ?? [])]
    if (primary === 'employment_bond' || primary === 'financial_obligations') {
      const relevant = primary === 'employment_bond'
        ? obligations.filter(({ kind }) => kind === 'minimum_service')
        : obligations.filter(({ kind }) => kind !== 'minimum_service')
      const structured = relevant.map(({ kind, evidence, amount, condition, responsible_party, duration }): Observation => ({
        state: 'stated', value: obligationLabels[kind], evidence,
        supporting: [
          ...(amount ? [{ label: 'Amount', evidence: amount }] : []),
          ...(condition ? [{ label: 'Trigger', evidence: condition }] : []),
          ...(responsible_party ? [{ label: 'Responsible party', evidence: responsible_party }] : []),
          ...(duration ? [{ label: 'Duration', evidence: duration }] : []),
        ],
      }))
      observations = [
        ...structured,
        ...observations.filter(({ evidence }) => !structured.some(({ evidence: matched }) =>
          evidence && matched && evidence.start < matched.end && matched.start < evidence.end)),
      ]
    }

    const overlaps = (passage: Passage, evidence?: Passage) =>
      !!evidence && passage.start < evidence.end && evidence.start < passage.end
    const conflict = conflictingRates(observations) || (conflictRows.has(primary) &&
      concernConflict.some(({ evidence, related_evidence }) =>
        observations.some((item) => overlaps(evidence, item.evidence) || (related_evidence && overlaps(related_evidence, item.evidence)))))
    cells[primary] = { observations: uniqueTerms(observations), conflict }
  }

  const missing = rows.filter(({ key }) =>
    key !== 'missing' && key !== 'concerns' && cells[key].observations.every(({ state }) => state === 'unknown'))
  cells.missing = {
    observations: missing.map(({ title }) => ({ value: title, state: 'unknown' })),
  }
  return cells
}

export function annualRateText(pay: NonNullable<Observation['pay']>): string {
  if (!pay.annual_equivalent || !pay.currency || pay.period !== 'month') return ''
  const [whole, decimal] = pay.annual_equivalent.split('.')
  const formatted = whole.replace(/\B(?=(\d{3})+(?!\d))/g, ',')
  return `${pay.currency} ${formatted}${decimal ? `.${decimal}` : ''} annualized rate`
}

function singlePay(cell: ComparisonCell) {
  const known = cell.observations.filter(({ state }) => state === 'stated')
  if (cell.conflict || known.length !== 1 || cell.observations.length !== 1) return null
  const pay = known[0].pay
  return pay?.currency ? {
    basis: pay.basis, currency: pay.currency, amount: pay.annual_equivalent,
  } : null
}

function notice(cell: ComparisonCell) {
  if (cell.conflict || cell.observations.length !== 1) return null
  const item = cell.observations[0]
  if (item.state === 'absent') return { amount: 0, unit: '' }
  if (item.state !== 'stated') return null
  const value = normalized(item.value)
  // Only an unqualified single numeric duration is suitable for comparison.
  const match = /^(\d+(?:\.\d+)?)\s+(?:(calendar|working|business)\s+)?(days?|weeks?|months?|years?)(?:\s+(?:of\s+)?(?:written\s+)?notice)?$/.exec(value)
  return match ? { amount: Number(match[1]), unit: `${match[2] ?? ''} ${match[3].replace(/s$/, '')}` } : null
}

export function priorityNotes(key: RowKey, cells: ComparisonCell[]): { message: string; shorter?: number[] } | null {
  if (cells.length < 2) return null
  if (key === 'compensation' || key === 'guaranteed_pay') {
    if (cells.some(({ conflict }) => conflict)) return { message: 'Conflicting terms need review' }
    const known = cells.map(singlePay)
    if (!known.every((value) => value !== null)) return null
    if (new Set(known.map(({ currency }) => currency)).size > 1) return { message: 'Different currencies' }
    if (new Set(known.map(({ basis }) => basis)).size > 1) return { message: 'Different pay bases' }
    if (known.every(({ amount }) => amount) && new Set(known.map(({ amount }) => amount)).size > 1) {
      return { message: 'Annualized rates differ' }
    }
    return null
  }
  if (key === 'notice_period') {
    if (cells.some(({ conflict }) => conflict)) return { message: 'Conflicting terms need review' }
    const periods = cells.map(notice)
    if (!periods.every((value) => value !== null)) return null
    if (new Set(periods.flatMap(({ unit }) => unit ? [unit] : [])).size > 1) return { message: 'Different notice units' }
    const amounts = periods.map(({ amount }) => amount)
    if (new Set(amounts).size <= 1) return null
    const shortest = Math.min(...amounts)
    return {
      message: 'Stated notice periods differ',
      shorter: amounts.flatMap((amount, index) => amount === shortest ? [index] : []),
    }
  }
  if (key === 'work_mode' || key === 'work_location' || key === 'variable_pay') {
    const values = cells.map(({ observations }) => observations
      .filter(({ state }) => state !== 'unknown').map(({ value }) => normalized(value)).sort().join(' / '))
    if (values.every(Boolean) && new Set(values).size > 1) return { message: 'Stated terms differ' }
  }
  return null
}
