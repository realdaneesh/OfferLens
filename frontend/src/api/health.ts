import { apiUrl } from './url'

export async function checkBackend(signal: AbortSignal): Promise<boolean> {
  const response = await fetch(apiUrl('/health'), {
    cache: 'no-store',
    signal,
  })

  if (!response.ok) return false

  const data: unknown = await response.json()
  return typeof data === 'object' && data !== null && 'status' in data && data.status === 'ok'
}
