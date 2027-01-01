import { ArrowUpRight } from 'lucide-react'
import type { Passage } from '../api/analysis'

export function EvidenceButton({ passage, onSelect, label = 'Show passage' }: {
  passage: Passage
  onSelect: (passage: Passage) => void
  label?: string
}) {
  return (
    <button className="evidence-link" type="button" onClick={() => onSelect(passage)}>
      {label}<ArrowUpRight size={15} aria-hidden="true" />
    </button>
  )
}
