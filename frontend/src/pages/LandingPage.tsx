import { ArrowRight, FileText, Play } from 'lucide-react'
import { Link } from 'react-router'
import { Faq, Features, FinalCta, HowItWorks } from '../components/LandingSections'
import { OfferPreview } from '../components/OfferPreview'

export function LandingPage() {
  return (
    <>
      <section className="hero" aria-labelledby="hero-heading">
        <div className="wrapper hero-layout">
          <div className="hero-copy">
            <p className="eyebrow hero-eyebrow"><FileText aria-hidden="true" /> Job &amp; internship offer analysis</p>
            <h1 id="hero-heading"><span>Read between</span><br /><em>the lines.</em></h1>
            <p className="hero-description">Understand your offer letter, uncover potential red flags and make confident career decisions before you sign.</p>
            <div className="hero-actions">
              <Link className="button button-primary" to="/analyse">Analyse your offer <ArrowRight aria-hidden="true" /></Link>
              <Link className="button button-secondary" to="/sample-report"><Play aria-hidden="true" /> View sample report</Link>
            </div>
            <p className="hero-note">Explore the sample without uploading a document.</p>
          </div>
          <OfferPreview />
        </div>
      </section>
      <HowItWorks />
      <Features />
      <Faq />
      <FinalCta />
    </>
  )
}
