import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router'
import { useAuth } from '../auth/useAuth'
import { authConfigured, supabase } from '../auth/supabase'
import './history.css'

export function AuthPage({ mode }: { mode: 'login' | 'signup' | 'recover' | 'reset' | 'callback' }) {
  const { session, loading } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const [redirectPending, setRedirectPending] = useState(() => Boolean(new URLSearchParams(window.location.search).get('code')))
  const from = typeof location.state === 'object' && location.state && 'from' in location.state
    && typeof location.state.from === 'string' && location.state.from.startsWith('/') && !location.state.from.startsWith('//')
    ? location.state.from : '/dashboard'

  useEffect(() => {
    const code = new URLSearchParams(location.search).get('code')
    if (!code || !supabase || (mode !== 'callback' && mode !== 'reset')) return
    let active = true
    supabase.auth.exchangeCodeForSession(code).then(({ error }) => {
      if (!active) return
      if (error) setMessage('This sign-in link has expired or could not be verified. Request a new link.')
      window.history.replaceState(window.history.state, '', location.pathname)
      setRedirectPending(false)
    }).catch(() => { if (active) { setMessage('Could not complete sign-in. Try again.'); setRedirectPending(false) } })
    return () => { active = false }
  }, [location.pathname, location.search, mode])

  if (loading || redirectPending) return <div className="wrapper subpage"><p role="status">Checking your session…</p></div>
  if (mode === 'callback') {
    return session ? <Navigate to="/dashboard" replace /> : <div className="wrapper subpage"><h1>Sign-in could not be completed</h1><p>{message || 'Check the redirect URL in Supabase or try again.'}</p><Link to="/login">Return to login</Link></div>
  }
  if (session && mode !== 'reset') return <Navigate to={from} replace />

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!supabase) return
    setBusy(true)
    setMessage('')
    try {
      if (mode === 'login') {
        const { error } = await supabase.auth.signInWithPassword({ email, password })
        if (error) throw error
        navigate(from, { replace: true })
      } else if (mode === 'signup') {
        const { data, error } = await supabase.auth.signUp({ email, password,
          options: { emailRedirectTo: `${window.location.origin}/auth/callback` } })
        if (error) throw error
        setMessage(data.session ? 'Account created. You can open your dashboard.' : 'Check your email for a confirmation link.')
      } else if (mode === 'recover') {
        const { error } = await supabase.auth.resetPasswordForEmail(email, { redirectTo: `${window.location.origin}/reset-password` })
        if (error) throw error
        setMessage('If this address has an account, a recovery link will arrive by email.')
      } else if (mode === 'reset') {
        if (!session) throw new Error('Open the recovery link from your email before setting a new password.')
        const { error } = await supabase.auth.updateUser({ password })
        if (error) throw error
        setMessage('Password updated. You can open your dashboard.')
      }
    } catch (error) { setMessage(error instanceof Error ? error.message : 'Authentication is unavailable. Try again.') }
    finally { setBusy(false) }
  }

  async function google() {
    if (!supabase) return
    setBusy(true)
    setMessage('')
    const { error } = await supabase.auth.signInWithOAuth({ provider: 'google',
      options: { redirectTo: `${window.location.origin}/auth/callback` } })
    if (error) { setMessage(error.message); setBusy(false) }
  }

  const title = { login: 'Welcome back', signup: 'Create your account', recover: 'Recover your password', reset: 'Set a new password' }[mode]
  return <div className="wrapper subpage history-auth">
    <header className="subpage-header"><p className="eyebrow">OfferLens account</p><h1>{title}</h1><p>Guest analysis remains available without an account.</p></header>
    {!authConfigured ? <p className="analysis-notice" role="alert">Supabase is not configured. Add the project URL and publishable key to frontend/.env to enable accounts.</p> : <form className="history-card" onSubmit={submit}>
      {mode !== 'reset' && <label className="history-field">Email <input required type="email" autoComplete="email" value={email} onChange={(event) => setEmail(event.target.value)} /></label>}
      {mode !== 'recover' && <label className="history-field">{mode === 'reset' ? 'New password' : 'Password'} <input required minLength={6} type="password" autoComplete={mode === 'login' ? 'current-password' : 'new-password'} value={password} onChange={(event) => setPassword(event.target.value)} /></label>}
      <button className="button button-primary" disabled={busy} type="submit">{busy ? 'Please wait…' : mode === 'login' ? 'Log in' : mode === 'signup' ? 'Sign up' : mode === 'recover' ? 'Send recovery link' : 'Update password'}</button>
      {(mode === 'login' || mode === 'signup') && <button className="button button-secondary" disabled={busy} type="button" onClick={google}>Continue with Google</button>}
      {from !== '/dashboard' && (mode === 'login' || mode === 'signup') && <p className="report-note">Google sign-in leaves this page. Unsaved guest results will need to be analysed again after the redirect.</p>}
      {message && <p role="status" className="report-note">{message}</p>}
    </form>}
    <div className="history-links">
      {mode !== 'login' && <Link to="/login">Log in</Link>}
      {mode !== 'signup' && <Link to="/signup">Create account</Link>}
      {mode !== 'recover' && <Link to="/recover">Forgot password?</Link>}
      <Link to="/analyse">Continue as guest</Link>
    </div>
  </div>
}
