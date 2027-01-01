import { useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import type { Session } from '@supabase/supabase-js'
import { supabase } from './supabase'
import { AuthContext } from './useAuth'

export function AuthProvider({ children, onSignOut }: { children: ReactNode; onSignOut: () => void }) {
  const [session, setSession] = useState<Session | null>(null)
  const [loading, setLoading] = useState(Boolean(supabase))

  useEffect(() => {
    const client = supabase
    if (!client) return
    let active = true
    const { data: { subscription } } = client.auth.onAuthStateChange((event, next) => {
      if (!active) return
      if (event === 'INITIAL_SESSION') return
      if (event === 'SIGNED_OUT') onSignOut()
      setSession(next)
      setLoading(false)
    })
    // getUser validates the persisted session against Auth before private data is shown.
    void client.auth.getUser().then(({ data, error }) => {
      if (!active) return
      if (error || !data.user) { setSession(null); setLoading(false); return }
      void client.auth.getSession().then(({ data: current }) => {
        if (active) {
          setSession(current.session?.user.id === data.user.id ? current.session : null)
          setLoading(false)
        }
      })
    })
    return () => { active = false; subscription.unsubscribe() }
  }, [onSignOut])

  async function signOut() {
    if (!supabase) return
    const { error } = await supabase.auth.signOut()
    if (error) throw error
    setSession(null)
  }

  return <AuthContext.Provider value={{ session, loading, signOut }}>{children}</AuthContext.Provider>
}

