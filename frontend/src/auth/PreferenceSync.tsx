import { useEffect, useState } from 'react'
import type { Dispatch, SetStateAction } from 'react'
import { priorities } from '../data/comparison'
import type { Priority } from '../data/comparison'
import { supabase } from './supabase'
import { useAuth } from './useAuth'

export function PreferenceSync({ selected, onPriorities }: {
  selected: Priority[]
  onPriorities: Dispatch<SetStateAction<Priority[]>>
}) {
  const { session } = useAuth()
  const [readyUser, setReadyUser] = useState<string | null>(null)
  const userId = session?.user.id

  useEffect(() => {
    if (!userId || !supabase) return
    let active = true
    supabase.from('user_preferences').select('comparison_priorities').eq('user_id', userId).single()
      .then(({ data, error }) => {
        if (!active || error) return
        const allowed = new Set(priorities.map(({ id }) => id))
        const values = Array.isArray(data.comparison_priorities)
          ? data.comparison_priorities.filter((value): value is Priority => allowed.has(value)) : []
        onPriorities(values)
        setReadyUser(userId)
      })
    return () => { active = false }
  }, [userId, onPriorities])

  useEffect(() => {
    const client = supabase
    if (!userId || readyUser !== userId || !client) return
    const timer = window.setTimeout(() => {
      void client.from('user_preferences').update({ comparison_priorities: selected }).eq('user_id', userId)
    }, 400)
    return () => window.clearTimeout(timer)
  }, [userId, readyUser, selected])

  return null
}
