import { ArrowRight, FileText, Image as ImageIcon, LoaderCircle, Upload, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link } from 'react-router'
import { analyseText, assembleDocument, extractDocument, MAX_UPLOAD_BYTES, MAX_TEXT_CHARACTERS } from '../api/analysis'
import type { CompletedAnalysis } from '../api/analysis'
import { DocumentReview } from './DocumentReview'
import type { ReviewDraft } from './DocumentReview'
import '../pages/analysis.css'

type InputMode = 'file' | 'text'

const fileTypes = {
  pdf: { mime: ['application/pdf', 'application/x-pdf'], label: 'PDF' },
  png: { mime: ['image/png'], label: 'PNG' },
  jpg: { mime: ['image/jpeg', 'image/jpg'], label: 'JPEG' },
  jpeg: { mime: ['image/jpeg', 'image/jpg'], label: 'JPEG' },
  webp: { mime: ['image/webp'], label: 'WebP' },
}

type FileType = keyof typeof fileTypes
type SelectedFile = { file: File; kind: FileType }

function classify(file: File): FileType | undefined {
  const extension = file.name.split('.').pop()?.toLowerCase()
  if (!extension || !Object.hasOwn(fileTypes, extension)) return
  const kind = extension as FileType
  if (!file.type || file.type === 'application/octet-stream' || fileTypes[kind].mime.includes(file.type)) return kind
}

function FilePreview({ selected, onRemove, onReplace }: { selected: SelectedFile; onRemove: () => void; onReplace: () => void }) {
  const { file, kind } = selected
  const [url, setUrl] = useState<string | null>(null)
  const Icon = kind === 'pdf' ? FileText : ImageIcon

  useEffect(() => {
    if (url) return () => URL.revokeObjectURL(url)
  }, [url])

  return (
    <div className="file-preview">
      <div className="file-summary">
        <Icon size={22} aria-hidden="true" />
        <div><strong>{file.name}</strong><p>{Math.max(1, Math.ceil(file.size / 1024)).toLocaleString()} KB · {fileTypes[kind].label}</p></div>
        <div className="file-actions">
          <button type="button" className="evidence-link" onClick={onReplace}>Replace</button>
          <button type="button" className="evidence-link" onClick={onRemove}><X size={15} aria-hidden="true" /> Remove</button>
        </div>
      </div>
      <details className="pdf-preview" onToggle={(event) => {
        setUrl(event.currentTarget.open ? URL.createObjectURL(new Blob([file], { type: fileTypes[kind].mime[0] })) : null)
      }}>
        <summary>Preview selected {kind === 'pdf' ? 'PDF' : 'image'}</summary>
        {url && (
          <>
            <a className="evidence-link" href={url} target="_blank" rel="noreferrer">Open in a new tab</a>
            {kind === 'pdf'
              ? <object data={url} type="application/pdf" aria-label="Selected PDF preview"><p className="report-note">Use the link above to view the PDF in your browser.</p></object>
              : <img src={url} alt="Selected offer document" />}
          </>
        )}
      </details>
    </div>
  )
}

export function OfferInput({ onComplete, onReset, submitLabel = 'Analyse offer', showSample = false }: {
  onComplete: (analysis: CompletedAnalysis) => void
  onReset?: () => void
  submitLabel?: string
  showSample?: boolean
}) {
  const [mode, setMode] = useState<InputMode>('file')
  const [selected, setSelected] = useState<SelectedFile | null>(null)
  const [text, setText] = useState('')
  const [dragging, setDragging] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [review, setReview] = useState<ReviewDraft | null>(null)
  const fileInput = useRef<HTMLInputElement>(null)
  const dropDepth = useRef(0)
  const request = useRef<AbortController | null>(null)

  useEffect(() => () => request.current?.abort(), [])

  function cancel() {
    request.current?.abort()
    request.current = null
    setBusy(null)
  }

  function clearFeedback() {
    cancel()
    setError(null)
    onReset?.()
  }

  function chooseMode(next: InputMode) {
    if (mode === next) return
    clearFeedback()
    setDragging(false)
    dropDepth.current = 0
    setMode(next)
  }

  function selectFile(files: FileList) {
    if (!files.length) return
    clearFeedback()
    if (files.length !== 1) {
      setError('Choose one document at a time.')
      return
    }
    const file = files[0]
    const kind = classify(file)
    if (!kind) {
      setError('Choose a PDF, PNG, JPEG or WebP file, or paste the offer text.')
      return
    }
    if (!file.size || file.size > MAX_UPLOAD_BYTES) {
      setError(file.size ? 'Choose a file no larger than 5 MB.' : 'This file is empty.')
      return
    }
    setSelected({ file, kind })
    setReview(null)
  }

  function removeFile() {
    clearFeedback()
    setSelected(null)
    setReview(null)
    fileInput.current?.focus()
  }

  const needsExtraction = mode === 'file' && !review

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (request.current) return
    clearFeedback()

    if (needsExtraction && !selected) {
      setError('Choose a PDF or image to extract text from.')
      return
    }

    const documentInput = mode === 'file' && review
      ? assembleDocument(review.document.pages, review.drafts)
      : { text, pageSpans: [] }
    const sourceText = documentInput.text
    if (!needsExtraction && !sourceText.trim()) {
      setError(mode === 'file' ? 'Add the offer text to at least one page before analysing.' : 'Paste your offer letter or recruitment email to continue.')
      return
    }
    if (!needsExtraction && Array.from(sourceText).length > MAX_TEXT_CHARACTERS) {
      setError('Use no more than 100,000 characters.')
      return
    }

    const controller = new AbortController()
    request.current = controller
    try {
      if (needsExtraction && selected) {
        setBusy(selected.kind === 'pdf' ? 'Extracting PDF text and checking for scans…' : 'Reading image with OCR…')
        const document = await extractDocument(selected.file, selected.kind === 'pdf' ? 'pdf' : 'image', controller.signal)
        if (!controller.signal.aborted) setReview({ document, drafts: document.pages.map(({ text }) => text), activePage: 0 })
        return
      }

      setBusy('Analysing offer…')
      const result = await analyseText(sourceText, controller.signal, documentInput.pageSpans)
      if (controller.signal.aborted) return
      onComplete({
        sourceText,
        pageSpans: documentInput.pageSpans,
        sourceName: mode === 'file' && selected ? selected.file.name : 'Pasted offer text',
        result,
        pages: mode === 'file' && review
          ? review.document.pages.map(({ page_number, method, text }, index) => ({ page_number, method, edited: review.drafts[index] !== text }))
          : [],
      })
    } catch (cause) {
      if (!controller.signal.aborted) {
        setError(cause instanceof Error ? cause.message : 'Could not process this offer. Please try again.')
      }
    } finally {
      if (request.current === controller) {
        request.current = null
        setBusy(null)
      }
    }
  }

  return (
    <>
      <form className="analyse-card analysis-input" onSubmit={submit} aria-busy={Boolean(busy)}>
        <div className="input-modes" role="group" aria-label="Choose input type">
          <button type="button" aria-pressed={mode === 'file'} onClick={() => chooseMode('file')}>Upload document</button>
          <button type="button" aria-pressed={mode === 'text'} onClick={() => chooseMode('text')}>Paste text</button>
        </div>

        {mode === 'file' ? (
          <>
            <div
              className="drop-target"
              data-dragging={dragging}
              onDragEnter={(event) => {
                if (!event.dataTransfer.types.includes('Files')) return
                event.preventDefault()
                dropDepth.current += 1
                setDragging(true)
              }}
              onDragOver={(event) => {
                if (!event.dataTransfer.types.includes('Files')) return
                event.preventDefault()
                event.dataTransfer.dropEffect = 'copy'
              }}
              onDragLeave={() => {
                dropDepth.current = Math.max(0, dropDepth.current - 1)
                if (!dropDepth.current) setDragging(false)
              }}
              onDrop={(event) => {
                event.preventDefault()
                dropDepth.current = 0
                setDragging(false)
                selectFile(event.dataTransfer.files)
              }}
            >
              <input
                ref={fileInput}
                className="sr-only"
                type="file"
                id="offer-document"
                accept=".pdf,.png,.jpg,.jpeg,.webp,application/pdf,image/png,image/jpeg,image/webp"
                aria-describedby="document-limit"
                onChange={(event) => {
                  if (event.currentTarget.files) selectFile(event.currentTarget.files)
                  event.currentTarget.value = ''
                }}
              />
              <label htmlFor="offer-document" className="drop-label">
                <Upload size={22} aria-hidden="true" />
                <strong>{selected ? 'Drop a replacement or browse files' : 'Drop a PDF or image here, or browse files'}</strong>
                <span id="document-limit">PDF, PNG, JPEG or WebP · 5 MB max · PDF up to 25 pages</span>
              </label>
            </div>
            {selected && <FilePreview selected={selected} key={`${selected.file.name}-${selected.file.lastModified}-${selected.file.size}`} onRemove={removeFile} onReplace={() => fileInput.current?.click()} />}
            {review && (
              <DocumentReview
                review={review}
                onSelect={(activePage) => setReview({ ...review, activePage })}
                onEdit={(value) => {
                  clearFeedback()
                  setReview({ ...review, drafts: review.drafts.map((draft, index) => index === review.activePage ? value : draft) })
                }}
              />
            )}
          </>
        ) : (
          <div className="text-input">
            <label htmlFor="offer-text">Offer letter or email</label>
            <textarea id="offer-text" value={text} rows={10} aria-describedby="text-limit" onChange={(event) => {
              clearFeedback()
              setText(event.currentTarget.value)
            }} />
            <p id="text-limit">Up to 100,000 characters.</p>
          </div>
        )}

        {error && <p className="analysis-error" role="alert">{error}</p>}
        <div className="analysis-actions">
          <button className="button button-primary" type="submit" disabled={Boolean(busy)}>
            {busy ? <><LoaderCircle size={19} className="analysis-spinner" aria-hidden="true" />{busy}</> : <>{needsExtraction ? 'Extract text' : submitLabel} <ArrowRight size={19} aria-hidden="true" /></>}
          </button>
          {busy ? <button className="evidence-link" type="button" onClick={cancel}>Cancel</button> : showSample && <Link className="evidence-link" to="/sample-report">View fictional sample report</Link>}
        </div>
        <p className="analysis-input-note">OfferLens processes your document for this report without saving it permanently.</p>
      </form>
      <p role="status" className="sr-only">{busy ?? ''}</p>

    </>
  )
}
