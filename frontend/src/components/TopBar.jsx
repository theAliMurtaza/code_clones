import { useApp } from '../context/AppContext'
import { CheckCircle2, ChevronRight, CircleAlert, Info, Plus, X, XCircle } from 'lucide-react'

const TITLES = {
  dashboard: 'Dashboard',
  upload:    'Upload Code',
  detection: 'Processing Analysis',
  results:   'Clone Detection Results',
  benchmark: 'Benchmarks',
  account:   'My Projects',
}

export function TopBar() {
  const { page, setPage, isAuthed, openAuthModal, backendStatus } = useApp()

  const statusMeta =
    backendStatus === 'connected' ? { dot: 'bg-success', label: 'Connected' } :
    backendStatus === 'waking'    ? { dot: 'bg-amber animate-pulse', label: 'Connecting…' } :
    backendStatus === 'checking'  ? { dot: 'bg-t3 animate-pulse', label: 'Checking…' } :
                                    { dot: 'bg-rose', label: 'Offline' }

  return (
    <header className="app-topbar h-16 min-h-16 bg-surface/90 backdrop-blur-md border-b border-b1 flex items-center px-4 sm:px-6 lg:px-8 gap-3 sm:gap-4">
      <div className="flex items-center gap-2 flex-1 min-w-0">
        <span className="text-xs font-medium text-t3 hidden lg:block">Workspace</span>
        <ChevronRight size={14} className="text-t3/70 flex-shrink-0 hidden lg:block" aria-hidden="true" />
        <span className="text-sm font-semibold text-t1 truncate">
          {TITLES[page] || page}
        </span>

        {/* Subtle backend connection indicator */}
        <div
          className="inline-flex items-center gap-1.5 ml-2 px-2 py-0.5 rounded-full bg-s2 border border-b1 cursor-default"
          title={`API Status: ${statusMeta.label}`}
        >
          <span className={`w-2 h-2 rounded-full ${statusMeta.dot}`} />
          <span className="hidden md:inline text-[11px] font-medium text-t2">{statusMeta.label}</span>
        </div>
      </div>

      {!isAuthed && (
        <button
          type="button"
          onClick={() => openAuthModal('login')}
          className="btn btn-ghost btn-sm whitespace-nowrap"
        >
          Sign In
        </button>
      )}

      <button
        type="button"
        onClick={() => setPage('upload')}
        className="btn btn-primary btn-sm whitespace-nowrap"
      >
        <Plus size={15} strokeWidth={2.2} aria-hidden="true" />
        <span className="hidden sm:inline">New Analysis</span>
        <span className="sm:hidden">New</span>
      </button>
    </header>
  )
}

export function Toasts() {
  const { toasts, removeToast } = useApp()
  const styles = {
    success: { icon: CheckCircle2, wrap: 'bg-green-50 text-green-600 border-green-200' },
    info:    { icon: Info,         wrap: 'bg-blue-50 text-blue-600 border-blue-200' },
    warn:    { icon: CircleAlert,  wrap: 'bg-amber-50 text-amber-600 border-amber-200' },
    error:   { icon: XCircle,      wrap: 'bg-rose-50 text-rose-600 border-rose-200' },
  }

  return (
    <div className="feedback-stack" aria-live="polite">
      {toasts.slice(-2).map(t => {
        const meta = styles[t.type] || styles.success
        const Icon = meta.icon
        return (
          <div
            key={t.id}
            role={t.type === 'error' ? 'alert' : 'status'}
            className="feedback-card"
          >
            <div className={`w-8 h-8 rounded-lg border flex items-center justify-center flex-shrink-0 ${meta.wrap}`}>
              <Icon size={16} strokeWidth={2} aria-hidden="true" />
            </div>
            <div className="flex-1 min-w-0 pt-0.5">
              <div className="text-[13px] font-semibold text-t1 leading-snug">{t.msg}</div>
              {t.sub && (
                <div className="text-xs text-t2 mt-0.5 leading-relaxed break-words">{t.sub}</div>
              )}
            </div>
            <button
              type="button"
              aria-label="Dismiss notification"
              onClick={() => removeToast(t.id)}
              className="action-icon-btn !h-7 !w-7 -mr-1 -mt-0.5 flex-shrink-0"
            >
              <X size={15} aria-hidden="true" />
            </button>
          </div>
        )
      })}
    </div>
  )
}
