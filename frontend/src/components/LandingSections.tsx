import { ArrowRight, Building2, CalendarDays, CircleAlert, FileCheck2, FileSearch, FileText, GitCompareArrows, Mail, Minus, Plus, ScanLine, Upload, Wallet } from 'lucide-react'
import { motion, useReducedMotion } from 'motion/react'
import { useState } from 'react'
import { Link } from 'react-router'
import { questions } from '../data/faq'
import { sampleOffer } from '../data/sample'

const steps = [
  { title: 'Upload your offer', description: 'Upload a PDF or paste the offer letter you received.', icon: Upload },
  { title: 'Review important clauses', description: 'See pay, notice periods and terms that deserve a second look.', icon: ScanLine },
  { title: 'Make an informed decision', description: 'Take the right questions into your next recruiter conversation.', icon: FileCheck2 },
]

const [pay, fee, notice] = sampleOffer.clauses

const features = [
  { id: 'letter', title: 'Offer letter analysis', description: 'Find the terms that matter in a long offer letter.', icon: FileSearch, available: true },
  { id: 'risks', title: 'Suspicious clause detection', description: 'Spot requests and conditions worth investigating.', icon: CircleAlert, available: true },
  { id: 'pay', title: 'Compensation breakdown', description: 'See what the offer says about pay and how often it’s paid.', icon: Wallet, available: true },
  { id: 'company', title: 'Company verification', description: 'Compare recruiter domains and review public records.', icon: Building2, available: true },
  { id: 'compare', title: 'Offer comparison', description: 'Put pay, timelines and conditions side by side.', icon: GitCompareArrows, available: true },
  { id: 'questions', title: 'Suggested questions for recruiters', description: 'Turn unclear terms into specific questions to ask.', icon: Mail, available: true },
] as const

function SectionHeading({ label, title, description }: { label: string; title: string; description: string }) {
  return <div className="section-heading"><p className="eyebrow">{label}</p><h2>{title}</h2><p>{description}</p></div>
}

export function HowItWorks() {
  return (
    <section className="page-section how-section" id="how-it-works" tabIndex={-1}>
      <div className="wrapper">
        <SectionHeading label="How it works" title="From offer letter to clarity." description="From your first upload to your next recruiter conversation." />
        <ol className="steps-grid">
          {steps.map(({ title, description, icon: Icon }, index) => (
            <li className="step-card" key={title}>
              <div className="step-art" aria-hidden="true"><FileText className="step-paper" /><Icon className="step-icon" /></div>
              <div className="step-copy"><span>0{index + 1}</span><div><h3>{title}</h3><p>{description}</p></div></div>
            </li>
          ))}
        </ol>
      </div>
    </section>
  )
}

type FeatureId = (typeof features)[number]['id']

function FeatureVisual({ feature }: { feature: FeatureId }) {
  switch (feature) {
    case 'letter':
      return <div className="feature-mock mock-list"><strong><FileText /> Key terms</strong><span><Wallet /> Monthly stipend <b>{pay.value}</b></span><span><CalendarDays /> Notice period <b>{notice.value}</b></span></div>
    case 'risks':
      return <div className="feature-mock mock-message"><CircleAlert /><div><strong>{fee.heading}</strong><p>{fee.value} requested before your start date</p></div></div>
    case 'pay':
      return <div className="feature-mock mock-pay"><span>Monthly stipend</span><strong>{pay.value}</strong><p>As stated in the sample letter</p></div>
    case 'company':
      return <div className="feature-mock mock-list"><strong><Building2 /> Employer checks</strong><span>Company and recruiter domains</span><span>Public records and registry links</span></div>
    case 'compare':
      return <div className="feature-mock mock-compare">{['Offer A', 'Offer B'].map((offer) => <div key={offer}><strong>{offer}</strong><span>Monthly pay</span><span>Notice period</span></div>)}</div>
    case 'questions':
      return <div className="feature-mock mock-message"><Mail /><div><strong>Ask your recruiter</strong><p>“{pay.question}”</p></div></div>
  }
}

export function Features() {
  return (
    <section className="page-section" id="features" tabIndex={-1}>
      <div className="wrapper">
        <SectionHeading label="Features" title="Look closer at the details." description="Review an offer, check recruiter domains and compare the terms that matter to you." />
        <div className="feature-grid">
          {features.map(({ id, title, description, icon: Icon, available }) => (
            <article key={id} className={`feature-card feature-${id}`}>
              <div className="feature-header"><span className="feature-icon"><Icon size={19} aria-hidden="true" /></span><span className="feature-badge" data-available={available}>{available ? 'Available' : 'In development'}</span></div>
              <h3>{title}</h3>
              <p>{description}</p>
              <FeatureVisual feature={id} />
              {id === 'company' && <Link className="evidence-link" to="/company-check">Open Company Check</Link>}
              {id === 'compare' && <Link className="evidence-link" to="/compare">Compare offers</Link>}
            </article>
          ))}
        </div>
      </div>
    </section>
  )
}

export function Faq() {
  const [open, setOpen] = useState<number | null>(null)
  const reducedMotion = useReducedMotion()

  return (
    <section className="page-section faq-section" id="faq" tabIndex={-1}>
      <div className="wrapper faq-layout">
        <SectionHeading label="FAQ" title="Common questions." description="What OfferLens can review and how it handles your documents." />
        <div className="faq-list">
          {questions.map(({ question, answer }, index) => {
            const expanded = open === index
            return (
              <div className="faq-item" key={question}>
                <h3><button type="button" aria-expanded={expanded} aria-controls={`faq-answer-${index}`} onClick={() => setOpen(expanded ? null : index)}>
                  {question}
                  {expanded ? <Minus size={21} aria-hidden="true" /> : <Plus size={21} aria-hidden="true" />}
                </button></h3>
                <motion.div id={`faq-answer-${index}`} aria-hidden={!expanded} className="faq-answer" initial={false} animate={{ height: expanded ? 'auto' : 0 }} transition={{ duration: reducedMotion ? 0 : 0.22 }}>
                  <p>{answer}</p>
                </motion.div>
              </div>
            )
          })}
        </div>
      </div>
    </section>
  )
}

export function FinalCta() {
  return (
    <section className="wrapper final-section" aria-labelledby="final-heading">
      <div className="final-card">
        <h2 id="final-heading">Your next opportunity deserves a closer look.</h2>
        <Link className="button button-primary" to="/analyse">Analyse your offer <ArrowRight aria-hidden="true" /></Link>
      </div>
    </section>
  )
}
