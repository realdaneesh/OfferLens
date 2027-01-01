import { ArrowUpRight, CalendarDays, CircleAlert, FileText, ScanLine, Triangle, Wallet } from 'lucide-react'
import { motion, useReducedMotion } from 'motion/react'
import { useState } from 'react'
import { Link } from 'react-router'
import { sampleOffer } from '../data/sample'
import type { ClauseId } from '../data/sample'

const icons = { compensation: Wallet, payment: CircleAlert, notice: CalendarDays }

export function OfferPreview() {
  const [selected, setSelected] = useState<ClauseId>('compensation')
  const reducedMotion = useReducedMotion()
  const activeClause = sampleOffer.clauses.find((clause) => clause.id === selected) ?? sampleOffer.clauses[0]

  return (
    <div className="preview" role="region" aria-label="Interactive sample analysis">
      <div className="preview-top">
        <span className="preview-file"><FileText aria-hidden="true" /> {sampleOffer.fileName}</span>
        <span className="sample-chip"><span /> Sample analysis</span>
      </div>
      <div className="preview-scene">
        <div className="offer-paper">
          <div className="paper-brand"><span className="studio-mark"><Triangle aria-hidden="true" /></span><span>{sampleOffer.company}<small>People &amp; Talent</small></span></div>
          <div className="paper-rule" />
          <p className="paper-kicker">Internship offer letter</p>
          <p className="paper-title">{sampleOffer.role}</p>
          <p className="paper-intro">Dear Alex,<br />We’re pleased to offer you a position on our design team.</p>
          {sampleOffer.clauses.map((clause) => (
            <div className="paper-clause" key={clause.id}>
              <p>{clause.heading}</p>
              <button type="button" aria-pressed={selected === clause.id} data-clause={clause.id} onClick={() => setSelected(clause.id)}>
                {clause.text}
              </button>
            </div>
          ))}
          {!reducedMotion && (
            <motion.div className="scan-line" aria-hidden="true"
              initial={{ top: '16%', opacity: 0 }}
              animate={{ top: ['16%', '20%', '93%', '95%'], opacity: [0, 0.4, 0.4, 0] }}
              transition={{ duration: 2.5, delay: 0.5, times: [0, 0.12, 0.86, 1], ease: 'easeInOut' }}
            />
          )}
        </div>
        <div className="analysis-panel">
          <div className="analysis-title"><span><ScanLine aria-hidden="true" /></span><div><strong>Offer Insights</strong><small>Key terms from the letter</small></div></div>
          <div className="analysis-rows" role="group" aria-label="Sample findings">
            {sampleOffer.clauses.map((clause) => {
              const Icon = icons[clause.id]
              return (
                <button type="button" className="analysis-row" key={clause.id} data-clause={clause.id} aria-pressed={selected === clause.id} onClick={() => setSelected(clause.id)}>
                  <Icon aria-hidden="true" />
                  <span><small>{clause.id === 'payment' ? 'Potential red flag' : clause.heading}</small><strong>{clause.value}</strong></span>
                </button>
              )
            })}
          </div>
          <div className="analysis-context" aria-live="polite"><p>{activeClause.explanation}</p></div>
        </div>
      </div>
      <div className="preview-bottom">
        <span>Fictional offer · Interactive preview</span>
        <Link to="/sample-report">Open report <ArrowUpRight aria-hidden="true" /></Link>
      </div>
    </div>
  )
}
