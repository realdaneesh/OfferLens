import { ArrowLeft, ArrowUpRight } from 'lucide-react'
import { Link } from 'react-router'
import { sampleOffer } from '../data/sample'

function BackHome() {
  return <Link className="back-link" to="/"><ArrowLeft size={18} aria-hidden="true" /> Back to home</Link>
}

export function SamplePage() {
  return (
    <div className="wrapper subpage">
      <BackHome />
      <header className="subpage-header">
        <p className="eyebrow">Sample offer / {sampleOffer.company}</p>
        <h1>Sample offer report</h1>
        <p>Key terms from a fictional offer for a {sampleOffer.role}.</p>
      </header>
      <div className="report-grid">
        {sampleOffer.clauses.map((clause) => (
          <article className="report-finding" key={clause.id} data-clause={clause.id}>
            <div>
              <p className="eyebrow">{clause.id === 'payment' ? 'Potential red flag' : clause.heading}</p>
              <h2>{clause.value}</h2>
            </div>
            <div>
              <blockquote>{clause.text}</blockquote>
              <p className="report-note">{clause.explanation}</p>
            </div>
          </article>
        ))}
      </div>
      <section className="report-questions" aria-labelledby="report-questions">
        <h2 id="report-questions">Questions to ask your recruiter</h2>
        <ul>{sampleOffer.clauses.map(({ id, question }) => <li key={id}>{question}</li>)}</ul>
      </section>
      <Link className="button button-primary report-cta" to="/analyse">Analyse your offer <ArrowUpRight aria-hidden="true" /></Link>
    </div>
  )
}

export function NotFoundPage() {
  return (
    <div className="wrapper subpage">
      <header className="subpage-header">
        <p className="eyebrow">404</p>
        <h1>Page not found</h1>
      </header>
      <BackHome />
    </div>
  )
}
