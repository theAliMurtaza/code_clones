// Shared primitive components — buttons, cards, badges, loaders, dialogs.
import { useEffect } from 'react'
import { createPortal } from 'react-dom'
import { Trash2, X } from 'lucide-react'

export function Btn({ children, variant = 'primary', size = '', onClick, disabled, busy = false, className = '', type = 'button' }) {
  const v = { primary: 'btn-primary', ghost: 'btn-ghost', danger: 'btn-danger', violet: 'btn-violet' }[variant] || 'btn-primary'
  const s = size === 'sm' ? 'btn-sm' : size === 'lg' ? 'btn-lg' : ''
  return (
    <button type={type} className={`btn ${v} ${s} ${className}`} onClick={onClick} disabled={disabled || busy} aria-busy={busy || undefined}>
      {children}
    </button>
  )
}

export function Badge({ children, type = 'blue' }) {
  const cls = {
    'Type-1': 'badge-type1', 'Type-2': 'badge-type2',
    'Type-3': 'badge-type3', 'Type-4': 'badge-type4',
    'badge-type1': 'badge-type1', 'badge-type2': 'badge-type2',
    'badge-type3': 'badge-type3', 'badge-type4': 'badge-type4',
    'badge-green': 'badge-green', 'badge-blue': 'badge-blue',
    'badge-amber': 'badge-amber', 'badge-rose': 'badge-rose',
    green: 'badge-green', blue: 'badge-blue',
    amber: 'badge-amber', rose: 'badge-rose',
  }[type] || 'badge bg-s2 text-t2 border border-b1'
  return <span className={`badge ${cls}`}>{children}</span>
}

export function Card({ children, className = '', style }) {
  return <div className={`card ${className}`} style={style}>{children}</div>
}

export function CardHeader({ children }) {
  return <div className="card-header">{children}</div>
}

export function CardTitle({ children }) {
  return <div className="card-title">{children}</div>
}

export function CardBody({ children, className = '' }) {
  return <div className={`card-body ${className}`}>{children}</div>
}

export function SectionH({ children }) {
  return <div className="section-h">{children}</div>
}

/**
 * Professional eased circular loader (Stripe / Material style)
 * with subtle track and variable-length animated stroke.
 */
export function Spinner({ size = 18, strokeWidth = 3, className = '' }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 44 44"
      fill="none"
      className={`cs-spinner flex-shrink-0 ${className}`}
      aria-hidden="true"
    >
      <circle
        cx="22"
        cy="22"
        r="18"
        stroke="currentColor"
        strokeWidth={strokeWidth}
        strokeOpacity="0.18"
      />
      <circle
        cx="22"
        cy="22"
        r="18"
        stroke="currentColor"
        strokeWidth={strokeWidth}
        className="cs-spinner-arc"
      />
    </svg>
  )
}

export function TableSkeleton({ rows = 4, cols = 5 }) {
  return (
    <div className="p-5 space-y-3" role="status" aria-label="Loading">
      {Array.from({ length: rows }).map((_, r) => (
        <div key={r} className="flex items-center gap-4 py-1.5">
          <div className="skeleton h-4 flex-[2]" />
          {Array.from({ length: Math.max(1, cols - 1) }).map((__, c) => (
            <div key={c} className="skeleton h-4 flex-1" />
          ))}
        </div>
      ))}
    </div>
  )
}

export function MetricRing({ value, label, color, size = 88 }) {
  const r = 32
  const c = 2 * Math.PI * r
  return (
    <div className="flex flex-col items-center gap-2.5">
      <div style={{ width: size, height: size, position: 'relative' }}>
        <svg width={size} height={size} viewBox="0 0 80 80" style={{ transform: 'rotate(-90deg)' }}>
          <circle cx="40" cy="40" r={r} fill="none" stroke="#e2e8f0" strokeWidth="6.5" />
          <circle cx="40" cy="40" r={r} fill="none" stroke={color} strokeWidth="6.5"
            strokeDasharray={c} strokeDashoffset={c - value * c} strokeLinecap="round"
            style={{ transition: 'stroke-dashoffset .8s cubic-bezier(.22,1,.36,1)' }} />
        </svg>
        <div className="absolute inset-0 flex items-center justify-center text-base font-semibold font-mono tabular-nums"
          style={{ color }}>
          {value.toFixed(2)}
        </div>
      </div>
      <div className="text-xs font-medium text-t2 text-center leading-tight">{label}</div>
    </div>
  )
}

export function ProgressBar({ pct, color = '#059669', animated = false }) {
  return (
    <div className="w-full h-2 bg-s2 rounded-full overflow-hidden border border-b1/60">
      <div
        className={`h-full rounded-full transition-all duration-500 ease-out ${animated ? 'animate-pulse2' : ''}`}
        style={{ width: `${Math.min(100, Math.max(0, pct))}%`, background: color }}
      />
    </div>
  )
}

export function StatCard({ label, value, color = '#0f172a', sub, icon: Icon }) {
  return (
    <div className="card p-5 hover:border-b2 transition-colors">
      <div className="flex items-start justify-between gap-3">
        <div className="text-xs font-medium text-t3">{label}</div>
        {Icon && (
          <div
            className="w-8 h-8 rounded-lg flex items-center justify-center flex-shrink-0"
            style={{ background: `${color}14`, color }}
          >
            <Icon size={16} strokeWidth={1.9} aria-hidden="true" />
          </div>
        )}
      </div>
      <div className="text-2xl sm:text-[28px] font-semibold tracking-tight tabular-nums text-t1 mt-2.5 leading-none">
        {value}
      </div>
      {sub && <div className="text-xs text-t3 mt-2">{sub}</div>}
    </div>
  )
}

export function Toggle({ label, checked, onChange }) {
  return (
    <div className="flex items-center justify-between py-2.5 border-b border-b1 last:border-0">
      <span className="text-sm text-t2">{label}</span>
      <label className="relative w-9 h-5 cursor-pointer flex-shrink-0">
        <input type="checkbox" className="absolute opacity-0 w-0 h-0"
          checked={checked} onChange={e => onChange(e.target.checked)} />
        <div className={`absolute inset-0 rounded-full border transition-all duration-200
          ${checked ? 'bg-accent border-accent' : 'bg-s2 border-b2'}`} />
        <div className={`absolute top-0.5 w-4 h-4 rounded-full bg-white shadow transition-all duration-200
          ${checked ? 'left-[18px]' : 'left-0.5'}`} />
      </label>
    </div>
  )
}

export function EmptyState({ icon, title, sub, action }) {
  return (
    <div className="flex flex-col items-center justify-center py-14 px-6 text-center">
      <div className="w-12 h-12 rounded-xl bg-s2 border border-b1 flex items-center justify-center mb-4 text-t2">
        {icon}
      </div>
      <div className="text-sm font-semibold text-t1 mb-1">{title}</div>
      {sub && <div className="text-xs sm:text-[13px] text-t3 mb-5 max-w-sm leading-relaxed">{sub}</div>}
      {action}
    </div>
  )
}

export function ConfirmDialog({ open, title, message, confirmLabel = 'Delete', busy = false, onConfirm, onCancel }) {
  useEffect(() => {
    if (!open) return
    const onKey = e => { if (e.key === 'Escape' && !busy) onCancel?.() }
    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('keydown', onKey)
      document.body.style.overflow = previousOverflow
    }
  }, [open, busy, onCancel])

  if (!open) return null
  return createPortal(
    <div className="fixed inset-0 z-[9999] overflow-y-auto bg-slate-900/45 p-4 backdrop-blur-[3px]">
      <div
        className="flex min-h-[calc(100dvh-2rem)] items-center justify-center"
        role="dialog"
        aria-modal="true"
        aria-labelledby="confirm-dialog-title"
        onClick={() => !busy && onCancel?.()}
      >
        <div
          className="w-full max-w-md max-h-[calc(100dvh-2rem)] overflow-y-auto rounded-2xl border border-b1 bg-surface p-6 shadow-[0_24px_60px_rgba(15,23,42,.2)] animate-slideIn"
          onClick={e => e.stopPropagation()}
        >
          <div className="flex items-start justify-between gap-4">
            <div className="w-10 h-10 rounded-xl bg-rose/10 border border-rose/20 text-rose flex items-center justify-center flex-shrink-0">
              <Trash2 size={18} strokeWidth={1.9} aria-hidden="true" />
            </div>
            <button
              type="button"
              onClick={onCancel}
              disabled={busy}
              aria-label="Close confirmation dialog"
              className="action-icon-btn -mt-1 -mr-1"
            >
              <X size={16} aria-hidden="true" />
            </button>
          </div>

          <h3 id="confirm-dialog-title" className="mt-4 text-base font-semibold text-t1">
            {title}
          </h3>
          <p className="mt-1.5 text-sm text-t2 leading-relaxed">
            {message}
          </p>

          <div className="mt-6 flex items-center justify-end gap-2.5">
            <button type="button" onClick={onCancel} disabled={busy} className="btn btn-ghost btn-sm">
              Cancel
            </button>
            <button
              type="button"
              onClick={onConfirm}
              disabled={busy}
              aria-busy={busy || undefined}
              className="btn btn-sm bg-rose text-white border-rose hover:bg-[#be123c] hover:border-[#be123c]"
            >
              {busy ? <Spinner size={14} className="text-white" /> : <Trash2 size={14} aria-hidden="true" />}
              {busy ? 'Deleting…' : confirmLabel}
            </button>
          </div>
        </div>
      </div>
    </div>,
    document.body,
  )
}
