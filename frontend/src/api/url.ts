const configuredBaseUrl = import.meta.env.VITE_API_BASE_URL?.trim()
const apiBaseUrl = configuredBaseUrl || (import.meta.env.DEV ? 'http://127.0.0.1:8000' : '')

export function apiUrl(path: string) {
  if (!apiBaseUrl) throw new Error('The production API URL is not configured.')
  if (import.meta.env.PROD && new URL(apiBaseUrl).protocol !== 'https:') {
    throw new Error('The production API URL must use HTTPS.')
  }
  return `${apiBaseUrl.replace(/\/+$/, '')}${path}`
}
