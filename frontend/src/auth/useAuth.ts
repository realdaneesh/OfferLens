import { createContext, useContext } from 'react'
import type { Session } from '@supabase/supabase-js'

export interface AuthState { session: Session | null; loading: boolean; signOut: () => Promise<void> }
export const AuthContext = createContext<AuthState | null>(null)

export function useAuth() {
  const state = useContext(AuthContext)
  if (!state) throw new Error('AuthProvider is missing')
  return state
}
