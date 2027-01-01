import type { CompletedAnalysis } from '../api/analysis'
import type { CompanyCheckReport } from '../api/companyCheck'
import type { ComparisonOffers, Priority } from './comparison'
import { snapshotComparison, snapshotReport } from './exportSnapshot.ts'

export type ExportSource =
  | { kind: 'analysis'; offer: CompletedAnalysis }
  | { kind: 'comparison'; offers: ComparisonOffers; priorities: Priority[] }
  | { kind: 'company_check'; report: CompanyCheckReport }

export function buildExportPayload(source: ExportSource, includeEvidence: boolean, exportedAt = new Date().toISOString()) {
  const data = source.kind === 'analysis' ? snapshotReport(source.offer, includeEvidence)
    : source.kind === 'comparison' ? snapshotComparison(source.offers, source.priorities, includeEvidence)
      : source.report
  return { format: 'offerlens-report', version: 1, kind: source.kind, exported_at: exportedAt, data }
}

export function downloadExport(payload: ReturnType<typeof buildExportPayload>) {
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `offerlens-${payload.kind.replaceAll('_', '-')}.json`
  document.body.append(link)
  link.click()
  link.remove()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}
