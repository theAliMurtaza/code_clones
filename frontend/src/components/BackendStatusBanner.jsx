import { useApp } from '../context/AppContext'
import { Spinner } from './UI'
import { RefreshCw } from 'lucide-react'

export default function BackendStatusBanner() {
  const { backendStatus, wakeSeconds, retryBackendConnection } = useApp()

  if (backendStatus === 'connected' || backendStatus === 'checking') return null

  const isWaking = backendStatus === 'waking'

  return (
    <div className="bg-amber-50 border-b border-amber-200 px-4 sm:px-6 lg:px-8 py-2.5 text-xs">
      <div className="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-2.5">
        <div className="flex items-center gap-2.5 text-amber-900">
          <span className="relative flex h-2 w-2 flex-shrink-0">
            <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-amber-400 opacity-75" />
            <span className="relative inline-flex rounded-full h-2 w-2 bg-amber-500" />
          </span>
          <span className="font-semibold">
            {isWaking ? 'Starting analysis server…' : 'Server unreachable'}
          </span>
          <span className="text-amber-800/80">
            {isWaking
              ? `Cold-start can take up to a minute after idle time (${wakeSeconds}s elapsed).`
              : 'Unable to reach the backend API right now.'}
          </span>
        </div>
        <button
          type="button"
          onClick={retryBackendConnection}
          className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-white border border-amber-300 hover:bg-amber-100/70 text-amber-900 text-xs font-medium transition-colors cursor-pointer"
        >
          {isWaking ? <Spinner size={12} strokeWidth={3.5} className="text-amber-700" /> : <RefreshCw size={12} aria-hidden="true" />}
          Retry
        </button>
      </div>
    </div>
  )
}
