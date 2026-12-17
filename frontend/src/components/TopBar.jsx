import { useApp } from '../context/AppContext'
import { CheckCircle2, CircleAlert, Info, Plus, X, XCircle } from 'lucide-react'

const TITLES = {
  dashboard: 'Dashboard',
  upload:    'Upload Code',
  detection: 'Processing Analysis',
  results:   'Clone Detection Results',
  benchmark: 'Benchmarks & Comparison',
  account:   'My Projects',
}

export function TopBar() {
  const { page, setPage, isAuthed, openAuthModal, backendStatus } = useApp()
  return (
    <header className="app-topbar h-16 min-h-16 bg-surface/95 backdrop-blur border-b border-b1 flex items-center px-4 sm:px-6 lg:px-8 gap-3 sm:gap-4">
      <div className="flex items-center gap-2 flex-1 min-w-0">
        <span className="text-[10px] font-mono text-t3 hidden lg:block uppercase tracking-[.12em]">Workspace</span>
        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor"
          strokeWidth="2" className="text-t3 flex-shrink-0 hidden md:block">
          <polyline points="9 18 15 12 9 6" />
        </svg>
        <span className="text-sm font-semibold text-t1 truncate">
          {TITLES[page] || page}
        </span>

        {/* Backend health pulse dot */}
        <div
          className="flex items-center ml-2.5 cursor-default"
          title={backendStatus === 'connected' ? 'API Online' : backendStatus === 'waking' ? 'Waking API…' : 'API Offline'}
        >
          <span className={`w-2 h-2 rounded-full transition-colors ${
            backendStatus === 'connected' ? 'bg-success shadow-[0_0_8px_rgba(34,197,94,0.7)] animate-pulse2' :
            backendStatus === 'waking' ? 'bg-amber animate-pulse' :
            'bg-rose'
          }`} />
        </div>
      </div>

      {!isAuthed && (
        <button 
          onClick={() => openAuthModal('login')} 
          className="btn btn-ghost btn-sm whitespace-nowrap text-accent hover:border-accent"
        >
          Sign In
        </button>
      )}

      <button onClick={() => setPage('upload')} className="btn btn-primary btn-sm whitespace-nowrap">
        <Plus size={14} strokeWidth={2.4} aria-hidden="true" />
        <span className="hidden sm:inline">New Analysis</span>
        <span className="sm:hidden">New</span>
      </button>
    </header>
  )
}

export function Toasts() {
  const { toasts, removeToast } = useApp()
  const icons  = {
    success: CheckCircle2,
    info: Info,
    warn: CircleAlert,
    error: XCircle,
  }
  const color = {
    success: 'border-success/30 text-success',
    info:    'border-accent/30  text-accent',
    warn:    'border-amber/30   text-amber',
    error:   'border-rose/30    text-rose',
  }
  return (
    <div className="feedback-stack" aria-live="polite">
      {toasts.slice(-2).map(t => (
        <div key={t.id}
          role={t.type === 'error' ? 'alert' : 'status'}
          className={`feedback-card ${color[t.type] || color.success}`}>
          {(() => {
            const Icon = icons[t.type] || CheckCircle2
            return <Icon size={18} className="mt-0.5 flex-shrink-0" aria-hidden="true" />
          })()}
          <div className="flex-1 min-w-0">
            <div className="text-sm font-semibold text-t1">{t.msg}</div>
            {t.sub && <div className="text-xs text-t2 mt-1 leading-relaxed break-words">{t.sub}</div>}
          </div>
          <button aria-label="Dismiss notification" onClick={() => removeToast(t.id)} className="text-t3 hover:text-t1 flex-shrink-0 p-1"><X size={16} aria-hidden="true" /></button>
        </div>
      ))}
    </div>
  )
}
