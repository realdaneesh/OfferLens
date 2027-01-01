import { MotionConfig } from 'motion/react'
import { BrowserRouter, Route, Routes, useLocation } from 'react-router'
import { useCallback, useEffect, useRef, useState } from 'react'
import { AuthProvider } from './auth/AuthContext'
import { PreferenceSync } from './auth/PreferenceSync'
import type { CompletedAnalysis } from './api/analysis'
import type { CompanyCheckReport } from './api/companyCheck'
import { BackendStatus } from './components/BackendStatus'
import { Footer, Navbar } from './components/SiteChrome'
import { NotFoundPage, SamplePage } from './pages/OfferPages'
import { AnalysePage } from './pages/AnalysePage'
import { CompanyCheckPage } from './pages/CompanyCheckPage'
import { ComparePage } from './pages/ComparePage'
import { offerSlots } from './data/comparison'
import type { ComparisonOffers, OfferSlot, Priority } from './data/comparison'
import { LandingPage } from './pages/LandingPage'
import { AuthPage } from './pages/AuthPage'
import { DashboardPage } from './pages/DashboardPage'

function RouteEffects() {
  const { pathname, hash, key } = useLocation()
  const previousKey = useRef(key)

  useEffect(() => {
    const titles: Record<string, string> = {
      '/': 'OfferLens — Read between the lines',
      '/analyse': 'Analyse your offer | OfferLens',
      '/company-check': 'Company Check | OfferLens',
      '/compare': 'Compare offers | OfferLens',
      '/dashboard': 'Saved history | OfferLens',
      '/sample-report': 'Sample report | OfferLens',
    }
    document.title = titles[pathname] ?? 'Page not found | OfferLens'
  }, [pathname])

  useEffect(() => {
    const navigated = previousKey.current !== key
    previousKey.current = key
    if (hash) {
      const section = document.getElementById(hash.slice(1))
      const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches
      if (!section) return
      const frame = requestAnimationFrame(() => {
        const header = document.querySelector('.site-header')
        const offset = (header?.getBoundingClientRect().height ?? 0) + 18
        section.focus({ preventScroll: true })
        window.scrollTo({
          top: window.scrollY + section.getBoundingClientRect().top - offset,
          behavior: navigated && !reducedMotion ? 'smooth' : 'instant',
        })
      })
      return () => cancelAnimationFrame(frame)
    }
    window.scrollTo({ top: 0, behavior: 'instant' })
    if (navigated) document.getElementById('main-content')?.focus({ preventScroll: true })
  }, [pathname, hash, key])

  return null
}

export default function App() {
  const [offers, setOffers] = useState<ComparisonOffers>([null, null, null])
  const [selectedPriorities, setSelectedPriorities] = useState<Priority[]>(['compensation'])
  const [currentReport, setCurrentReport] = useState<CompletedAnalysis | null>(null)
  const [currentCompanyCheck, setCurrentCompanyCheck] = useState<CompanyCheckReport | null>(null)
  const [accountEpoch, setAccountEpoch] = useState(0)
  const clearAccountState = useCallback(() => {
    setOffers([null, null, null])
    setSelectedPriorities(['compensation'])
    setCurrentReport(null)
    setCurrentCompanyCheck(null)
    setAccountEpoch((current) => current + 1)
  }, [])

  function saveOffer(slot: OfferSlot, offer: CompletedAnalysis | null) {
    setOffers((current) => {
      const next: ComparisonOffers = [...current]
      next[slot] = offer
      return next
    })
  }

  function addFromReport(offer: CompletedAnalysis) {
    setOffers((current) => {
      const slot = offerSlots.find((index) => current[index] === null)
      if (slot === undefined || current.includes(offer)) return current
      const next: ComparisonOffers = [...current]
      next[slot] = offer
      return next
    })
  }

  return (
    <BrowserRouter>
      <AuthProvider onSignOut={clearAccountState}>
      <PreferenceSync selected={selectedPriorities} onPriorities={setSelectedPriorities} />
      <MotionConfig reducedMotion="user">
        <RouteEffects />
        <a className="skip-link" href="#main-content">Skip to content</a>
        <Navbar />
        <main id="main-content" tabIndex={-1}>
          <Routes key={accountEpoch}>
            <Route path="/" element={<LandingPage />} />
            <Route path="/sample-report" element={<SamplePage />} />
            <Route path="/analyse" element={<AnalysePage report={currentReport} onReport={setCurrentReport} savedOffers={offers} onCompare={addFromReport} />} />
            <Route path="/company-check" element={<CompanyCheckPage report={currentCompanyCheck} onReport={setCurrentCompanyCheck} />} />
            <Route path="/compare" element={<ComparePage offers={offers} selectedPriorities={selectedPriorities} onPriorities={setSelectedPriorities} onSave={saveOffer} />} />
            <Route path="/dashboard" element={<DashboardPage />} />
            <Route path="/login" element={<AuthPage mode="login" />} />
            <Route path="/signup" element={<AuthPage mode="signup" />} />
            <Route path="/recover" element={<AuthPage mode="recover" />} />
            <Route path="/reset-password" element={<AuthPage mode="reset" />} />
            <Route path="/auth/callback" element={<AuthPage mode="callback" />} />
            <Route path="*" element={<NotFoundPage />} />
          </Routes>
        </main>
        <Footer>{import.meta.env.DEV && <BackendStatus />}</Footer>
      </MotionConfig>
      </AuthProvider>
    </BrowserRouter>
  )
}
