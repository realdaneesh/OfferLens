import { RefreshCw } from 'lucide-react'
import { useEffect, useState } from 'react'
import { checkBackend } from '../api/health'

const statusLabels = {
  checking: 'Checking backend connection',
  connected: 'Backend connected',
  unavailable: 'Backend unavailable',
}

export function BackendStatus() {
  const [status, setStatus] = useState<keyof typeof statusLabels>('checking')
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    const timeout = window.setTimeout(() => {
      setStatus('unavailable')
      controller.abort()
    }, 5000)

    void checkBackend(controller.signal)
      .then((healthy) => {
        if (!controller.signal.aborted) setStatus(healthy ? 'connected' : 'unavailable')
      })
      .catch(() => {
        if (!controller.signal.aborted) setStatus('unavailable')
      })
      .finally(() => window.clearTimeout(timeout))

    return () => {
      window.clearTimeout(timeout)
      controller.abort()
    }
  }, [attempt])

  return (
    <div className="dev-status">
      <span>Dev</span>
      <span className="dev-indicator" data-status={status} aria-hidden="true" />
      <span role="status">{statusLabels[status]}</span>
      <button type="button" aria-label="Recheck backend" disabled={status === 'checking'} onClick={() => {
        setStatus('checking')
        setAttempt((previous) => previous + 1)
      }}>
        <RefreshCw size={13} aria-hidden="true" />
      </button>
    </div>
  )
}
