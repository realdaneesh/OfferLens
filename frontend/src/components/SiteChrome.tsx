import { ArrowUpRight, Menu, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { Link, useLocation } from 'react-router'
import { useAuth } from '../auth/useAuth'

const sectionLinks = [
  { label: 'How it works', target: '/#how-it-works' },
  { label: 'Features', target: '/#features' },
  { label: 'FAQ', target: '/#faq' },
  { label: 'Company Check', target: '/company-check' },
  { label: 'Compare', target: '/compare' },
]

export function Brand({ onNavigate }: { onNavigate?: () => void }) {
  return (
    <Link className="brand" to="/" onClick={onNavigate} aria-label="OfferLens home">
      <img src="/offerlens.svg" alt="" width={43} height={43} />
      <span>OfferLens</span>
    </Link>
  )
}

export function Navbar() {
  const { session, signOut } = useAuth()
  const [logoutError, setLogoutError] = useState('')
  const [openFor, setOpenFor] = useState<string | null>(null)
  const toggle = useRef<HTMLButtonElement>(null)
  const header = useRef<HTMLElement>(null)
  const { key } = useLocation()
  const open = openFor === key

  async function logout() {
    setLogoutError('')
    try { await signOut(); setOpenFor(null) }
    catch { setLogoutError('Could not log out. Check your connection and try again.') }
  }

  useEffect(() => {
    const element = header.current
    if (!element) return
    const root = document.documentElement
    const measure = () => root.style.setProperty('--sticky-height', `${element.getBoundingClientRect().height}px`)
    const observer = new ResizeObserver(measure)
    observer.observe(element)
    measure()
    return () => {
      observer.disconnect()
      root.style.removeProperty('--sticky-height')
    }
  }, [])

  useEffect(() => {
    if (!open) return
    function closeOnEscape(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        setOpenFor(null)
        toggle.current?.focus()
      }
    }
    window.addEventListener('keydown', closeOnEscape)
    return () => window.removeEventListener('keydown', closeOnEscape)
  }, [open])

  return (
    <header className="site-header" ref={header}>
      <div className="wrapper nav-inner">
        <Brand onNavigate={() => setOpenFor(null)} />
        <nav className="desktop-nav" aria-label="Main navigation">
          {sectionLinks.map(({ label, target }) => <Link key={target} to={target}>{label}</Link>)}
          <Link to={session ? '/dashboard' : '/login'}>{session ? 'Dashboard' : 'Log in'}</Link>
        </nav>
        <div className="nav-account"><Link className="button button-primary nav-cta" to="/analyse">Analyse offer <ArrowUpRight aria-hidden="true" /></Link>{session && <button type="button" className="evidence-link" onClick={() => void logout()}>Log out</button>}</div>
        <button ref={toggle} type="button" className="menu-toggle" aria-expanded={open} aria-controls="mobile-nav" aria-label={open ? 'Close menu' : 'Open menu'} onClick={() => setOpenFor(open ? null : key)}>
          {open ? <X size={22} aria-hidden="true" /> : <Menu size={22} aria-hidden="true" />}
        </button>
      </div>
      <nav className="mobile-nav" id="mobile-nav" aria-label="Mobile navigation" hidden={!open}>
        <div className="wrapper">
          {sectionLinks.map(({ label, target }) => <Link key={target} to={target} onClick={() => setOpenFor(null)}>{label}</Link>)}
          <Link to={session ? '/dashboard' : '/login'} onClick={() => setOpenFor(null)}>{session ? 'Dashboard' : 'Log in'}</Link>
          {session && <button type="button" className="evidence-link" onClick={() => void logout()}>Log out</button>}
          <Link className="button button-primary" to="/analyse" onClick={() => setOpenFor(null)}>Analyse offer <ArrowUpRight aria-hidden="true" /></Link>
        </div>
      </nav>
      {logoutError && <p className="wrapper analysis-notice" role="alert">{logoutError}</p>}
    </header>
  )
}

export function Footer({ children }: { children?: ReactNode }) {
  const { session } = useAuth()
  return (
    <footer className="site-footer">
      <div className="wrapper">
        <div className="footer-top">
          <Brand />
          <nav aria-label="Footer navigation">
            {sectionLinks.map(({ label, target }) => <Link key={target} to={target}>{label}</Link>)}
            <Link to="/sample-report">Sample report</Link>
            <Link to={session ? '/dashboard' : '/login'}>{session ? 'Dashboard' : 'Log in'}</Link>
          </nav>
        </div>
        {children}
      </div>
    </footer>
  )
}
