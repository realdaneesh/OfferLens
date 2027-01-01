import { useEffect, useRef } from 'react'
import type { ExtractedDocument, ExtractedPage } from '../api/analysis'

const extractionLabels: Record<ExtractedPage['method'], string> = {
  text: 'PDF text',
  ocr: 'OCR',
  unreadable: 'No extracted text',
}

export interface ReviewDraft {
  document: ExtractedDocument
  drafts: string[]
  activePage: number
}

export function DocumentReview({ review, onSelect, onEdit }: {
  review: ReviewDraft
  onSelect: (index: number) => void
  onEdit: (text: string) => void
}) {
  const heading = useRef<HTMLHeadingElement>(null)
  const { document, drafts, activePage } = review
  const page = document.pages[activePage]
  const edited = drafts[activePage] !== page.text

  useEffect(() => {
    heading.current?.focus({ preventScroll: true })
    heading.current?.scrollIntoView({ block: 'start' })
  }, [])

  return (
    <section className="document-review" aria-labelledby="review-heading">
      <h2 id="review-heading" ref={heading} tabIndex={-1}>Review extracted text</h2>
      {document.pages.some(({ method }) => method === 'ocr') && (
        <p className="analysis-notice">OCR can misread names, dates and amounts. Check the recognised text against your document before analysing.</p>
      )}
      {document.pages.some(({ method }) => method === 'unreadable') && (
        <p className="report-note">Some pages had no readable text. You can add any missing text on the affected page.</p>
      )}

      <div className="review-page-controls">
        {document.pages.length > 1 ? (
          <label>
            Page
            <select value={activePage} onChange={(event) => onSelect(Number(event.currentTarget.value))}>
              {document.pages.map((item, index) => (
                <option value={index} key={item.page_number}>Page {item.page_number} · {extractionLabels[item.method]}{drafts[index] !== item.text ? ' · Edited' : ''}</option>
              ))}
            </select>
          </label>
        ) : <p>Page {page.page_number} · {extractionLabels[page.method]}{edited ? ' · Edited' : ''}</p>}
        {edited && <button className="evidence-link" type="button" onClick={() => onEdit(page.text)}>Restore extracted text</button>}
      </div>

      {page.issue && <p id="page-extraction-issue" className="analysis-notice">{page.issue}</p>}
      <div className="text-input">
        <label htmlFor="reviewed-page-text">Text for page {page.page_number}</label>
        <textarea
          id="reviewed-page-text"
          rows={11}
          value={drafts[activePage]}
          aria-describedby={page.issue ? 'page-extraction-issue' : undefined}
          onChange={(event) => onEdit(event.currentTarget.value)}
        />
      </div>
    </section>
  )
}
