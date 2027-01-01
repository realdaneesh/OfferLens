import type { CompanyCheckReport } from '../api/companyCheck'
import { supabase } from '../auth/supabase'
import type { SavedComparison, SavedReport } from './historySnapshot'

export type HistoryKind = 'analysis' | 'comparison' | 'company_check'
export interface HistoryRow {
  id: string
  title: string
  data: SavedReport | SavedComparison | CompanyCheckReport
  evidence_included?: boolean
  created_at: string
  kind: HistoryKind
}

const table: Record<HistoryKind, string> = {
  analysis: 'saved_analyses', comparison: 'saved_comparisons', company_check: 'saved_company_checks',
}

function client() {
  if (!supabase) throw new Error('Saved history is unavailable until Supabase is configured.')
  return supabase
}

export async function saveHistory(kind: HistoryKind, title: string, data: HistoryRow['data'], evidenceIncluded = false) {
  const payload = { title: title.trim(), data, ...(kind === 'company_check' ? {} : { evidence_included: evidenceIncluded }) }
  const { error } = await client().from(table[kind]).insert(payload)
  if (error) throw new Error('Could not save this item. Check your connection and try again.')
}

export async function listHistory(): Promise<HistoryRow[]> {
  const results = await Promise.all((Object.keys(table) as HistoryKind[]).map(async (kind) => {
    const rows: HistoryRow[] = []
    const pageSize = 200
    for (let start = 0; ; start += pageSize) {
      const { data, error } = await client().from(table[kind]).select('*').order('created_at', { ascending: false }).range(start, start + pageSize - 1)
      if (error) throw new Error('Could not load saved history. Check your connection and try again.')
      rows.push(...(data ?? []).map((row) => ({ ...row, kind })) as HistoryRow[])
      if (!data || data.length < pageSize) break
    }
    return rows
  }))
  return results.flat().sort((a, b) => b.created_at.localeCompare(a.created_at))
}

export async function deleteHistory(kind: HistoryKind, id: string) {
  const { error } = await client().from(table[kind]).delete().eq('id', id)
  if (error) throw new Error('Could not delete this item. Check your connection and try again.')
}

export function exportHistory(row: HistoryRow) {
  const file = new Blob([JSON.stringify({ kind: row.kind, title: row.title, created_at: row.created_at, data: row.data }, null, 2)], { type: 'application/json' })
  const url = URL.createObjectURL(file)
  const link = document.createElement('a')
  link.href = url
  link.download = `offerlens-${row.kind}-${row.id}.json`
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}
