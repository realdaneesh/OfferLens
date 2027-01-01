import { ArrowLeft, FileSearch, Plus, X } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router'
import type { CompletedAnalysis, Passage } from '../api/analysis'
import { OfferInput } from '../components/OfferInput'
import { ExportReport } from '../components/ExportReport'
import { annualRateText, compareOffer, offerLetters, offerSlots, priorities, priorityNotes, rows } from '../data/comparison'
import type { ComparisonCell, ComparisonOffers, OfferSlot, Priority, RowKey } from '../data/comparison'
import './compare.css'

interface EvidenceSelection {
  offer: CompletedAnalysis
  slot: OfferSlot
  passage: Passage
}

function EvidenceDialog({ selection, onClose }: { selection: EvidenceSelection; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null)
  const { offer, slot, passage } = selection
  const characters = Array.from(offer.sourceText)
  const start = Math.max(0, passage.start - 190)
  const end = Math.min(characters.length, passage.end + 190)
  const page = offer.pageSpans.find(({ start: pageStart, end: pageEnd }) => pageStart <= passage.start && passage.end <= pageEnd)
  useEffect(() => {
    if (dialog.current && !dialog.current.open) dialog.current.showModal()
  }, [])

  return (
    <dialog ref={dialog} className="compare-evidence" aria-labelledby="compare-evidence-heading" onClose={onClose}>
      <header>
        <div>
          <p className="eyebrow">Offer {offerLetters[slot]}{page ? ` · Page ${page.page_number}` : ''}</p>
          <h2 id="compare-evidence-heading">Supporting passage</h2>
        </div>
        <form method="dialog">
          <button type="submit" className="compare-close" aria-label="Close supporting passage"><X aria-hidden="true" size={21} /></button>
        </form>
      </header>
      <p className="report-note">{offer.sourceName}</p>
      <div className="source-text" tabIndex={0} role="region" aria-label="Original offer excerpt">
        {start > 0 && '…'}
        {characters.slice(start, passage.start).join('')}
        <mark>{characters.slice(passage.start, passage.end).join('')}</mark>
        {characters.slice(passage.end, end).join('')}
        {end < characters.length && '…'}
      </div>
    </dialog>
  )
}

function CompareCell({ cell, row, slot, shorter, onEvidence }: {
  cell: ComparisonCell
  row: RowKey
  slot: OfferSlot
  shorter: boolean
  onEvidence: (passage: Passage) => void
}) {
  if (!cell.observations.length) {
    const message = row === 'concerns' ? 'None detected' : row === 'missing' ? 'No gaps in the listed fields' : 'Not stated'
    return <p className="compare-unknown">{message}</p>
  }
  return (
    <>
      {cell.conflict && <p className="compare-conflict">Conflicting terms · review both passages</p>}
      {shorter && <span className="compare-badge">Shorter stated notice</span>}
      <ul className="compare-values">
        {cell.observations.map(({ value, state, evidence, pay, supporting }, index) => (
          <li key={`${evidence?.start ?? 'missing'}-${index}`}>
            {pay && <span className="compare-basis">{pay.basis}{pay.period && ` · per ${pay.period}`}</span>}
            {state === 'absent' && <span className="compare-qualifier">Explicitly absent</span>}
            {state === 'unknown' && row !== 'missing' && <span className="compare-qualifier">Unspecified</span>}
            <p className={row === 'missing' ? 'compare-unknown' : undefined}>{value}</p>
            {pay && annualRateText(pay) && <p className="compare-rate">{annualRateText(pay)}</p>}
            {supporting?.map(({ label, evidence: detail }) => (
              <button className="compare-detail" type="button" key={`${label}-${detail.start}`} onClick={() => onEvidence(detail)}>
                <strong>{label}</strong> {detail.text}
              </button>
            ))}
            {evidence && (
              <button className="evidence-link" type="button" aria-label={`View ${row.replaceAll('_', ' ')} evidence for offer ${offerLetters[slot]}`} onClick={() => onEvidence(evidence)}>
                <FileSearch size={14} aria-hidden="true" /> Evidence
              </button>
            )}
          </li>
        ))}
      </ul>
    </>
  )
}

export function ComparePage({ offers, selectedPriorities, onPriorities, onSave }: {
  offers: ComparisonOffers
  selectedPriorities: Priority[]
  onPriorities: (selection: Priority[]) => void
  onSave: (slot: OfferSlot, offer: CompletedAnalysis | null) => void
}) {
  const [editor, setEditor] = useState<OfferSlot | null>(null)
  const [selection, setSelection] = useState<EvidenceSelection | null>(null)
  const [status, setStatus] = useState('')
  const editorHeading = useRef<HTMLHeadingElement>(null)
  const tableHeading = useRef<HTMLHeadingElement>(null)
  const columns = useMemo(() => offerSlots.flatMap((slot) => {
    const offer = offers[slot]
    return offer ? [{ offer, slot, cells: compareOffer(offer) }] : []
  }), [offers])
  const openSlot = offerSlots.find((slot) => offers[slot] === null)

  useEffect(() => {
    if (editor !== null) {
      editorHeading.current?.focus({ preventScroll: true })
      editorHeading.current?.scrollIntoView({ block: 'start' })
    }
  }, [editor])

  function save(offer: CompletedAnalysis) {
    if (editor === null) return
    onSave(editor, offer)
    setStatus(`Offer ${offerLetters[editor]} ${offers[editor] ? 'replaced' : 'added'}.`)
    setEditor(null)
    requestAnimationFrame(() => tableHeading.current?.focus())
  }

  function remove(slot: OfferSlot) {
    onSave(slot, null)
    if (editor === slot) setEditor(null)
    setStatus(`Offer ${offerLetters[slot]} removed.`)
    requestAnimationFrame(() => tableHeading.current?.focus())
  }

  return (
    <div className="wrapper subpage compare-page">
      <Link to="/" className="back-link"><ArrowLeft size={18} aria-hidden="true" /> Back to home</Link>
      <header className="subpage-header">
        <h1>Compare offers</h1>
        <p>Review up to three offers side by side. Your offers stay in this tab until you reload or close it.</p>
      </header>
      <div className="compare-workspace-bar">
        <p role="status">{columns.length} of 3 offers{status ? ` · ${status}` : ''}</p>
        {openSlot !== undefined && editor === null && (
          <button className="button button-primary" type="button" onClick={() => setEditor(openSlot)}><Plus size={18} aria-hidden="true" /> Add offer</button>
        )}
      </div>

      {editor !== null && (
        <section className="compare-editor" aria-labelledby="compare-editor-heading">
          <div className="compare-editor-header">
            <h2 id="compare-editor-heading" ref={editorHeading} tabIndex={-1}>{offers[editor] ? 'Replace' : 'Add'} offer {offerLetters[editor]}</h2>
            <button className="evidence-link" type="button" onClick={() => {
              setEditor(null)
              requestAnimationFrame(() => tableHeading.current?.focus())
            }}>Close editor</button>
          </div>
          {offers[editor] && <p className="report-note">This offer stays in the comparison until its replacement is analysed.</p>}
          <OfferInput key={editor} onComplete={save} submitLabel={offers[editor] ? 'Analyse replacement' : 'Analyse and add'} />
        </section>
      )}

      <section aria-labelledby="compare-table-heading">
        <h2 id="compare-table-heading" className="compare-heading" ref={tableHeading} tabIndex={-1}>Offer comparison</h2>
        {columns.length === 0 ? <p className="report-note">Add a document here or use Add to comparison on an analysed offer.</p> : (
          <>
            <fieldset className="compare-priorities">
              <legend>Comparison priorities</legend>
              {priorities.map(({ id, label }) => (
                <label key={id}>
                  <input type="checkbox" checked={selectedPriorities.includes(id)} onChange={(event) =>
                    onPriorities(event.currentTarget.checked ? [...selectedPriorities, id] : selectedPriorities.filter((value) => value !== id))} />
                  {label}
                </label>
              ))}
            </fieldset>
            <p className="compare-method report-note">Annualized rates compare explicit monthly and yearly pay in the stated currency. CTC and take-home pay are different pay bases. A lack of detected concerns does not establish safety.</p>
            <ExportReport kind="comparison" offers={offers} priorities={selectedPriorities} />
            {columns.length > 1 && <p className="compare-swipe report-note">Scroll the table sideways to see all offers.</p>}
            <div className="compare-scroll" role="region" aria-label="Side-by-side offers" tabIndex={0}>
              <table data-offers={columns.length}>
                <caption className="sr-only">Side-by-side comparison of analysed offers</caption>
                <thead>
                  <tr>
                    <th scope="col">Terms</th>
                    {columns.map(({ slot, offer }) => (
                      <th scope="col" key={slot}>
                        <span className="eyebrow">Offer {offerLetters[slot]}</span>
                        <strong>{offer.result.details.company_name?.value || offer.sourceName}</strong>
                        {offer.pages.some(({ method }) => method === 'ocr' || method === 'unreadable') && (
                          <p className="compare-unknown">Check values against the source document</p>
                        )}
                        <div className="compare-management">
                          <button type="button" aria-label={`Replace offer ${offerLetters[slot]}`} className="evidence-link" onClick={() => setEditor(slot)}>Replace</button>
                          <button type="button" aria-label={`Remove offer ${offerLetters[slot]}`} className="evidence-link" onClick={() => remove(slot)}>Remove</button>
                        </div>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {rows.map(({ key, title, priority }) => {
                    const notes = priority && selectedPriorities.includes(priority)
                      ? priorityNotes(key, columns.map(({ cells }) => cells[key])) : null
                    return (
                      <tr key={key} data-field={key} data-priority-difference={!!notes}>
                        <th scope="row">{title}{notes && <span className="compare-badge">{notes.message}</span>}</th>
                        {columns.map(({ offer, slot, cells }, index) => (
                          <td key={slot}>
                            <CompareCell cell={cells[key]} row={key} slot={slot} shorter={notes?.shorter?.includes(index) ?? false}
                              onEvidence={(passage) => setSelection({ offer, slot, passage })} />
                          </td>
                        ))}
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </>
        )}
      </section>
      {selection && <EvidenceDialog selection={selection} onClose={() => setSelection(null)} />}
    </div>
  )
}
