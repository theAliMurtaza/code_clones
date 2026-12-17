import { useApp } from '../context/AppContext'
import {
  BarChart3,
  Braces,
  Code2,
  FolderKanban,
  LayoutDashboard,
  LogIn,
  LogOut,
  ScanSearch,
  UploadCloud,
} from 'lucide-react'

const NAV = [
  {
    section: 'Workspace',
    items: [
      { id: 'dashboard', label: 'Dashboard',     icon: LayoutDashboard },
      { id: 'account',   label: 'My Projects',   icon: FolderKanban },
    ],
  },
  {
    section: 'Detection',
    items: [
      { id: 'upload',    label: 'Upload Code',   icon: UploadCloud },
      { id: 'detection', label: 'Processing',    icon: ScanSearch },
      { id: 'results',   label: 'Clone Results', icon: Braces },
    ],
  },
  {
    section: 'Evaluation',
    items: [
      { id: 'benchmark', label: 'Benchmarks',    icon: BarChart3 },
    ],
  },
]

export default function Sidebar() {
  const { page, setPage, userName, logout, isAuthed, openAuthModal } = useApp()

  return (
    <aside className="app-sidebar w-[72px] min-w-[72px] sm:w-64 sm:min-w-[256px] bg-surface border-r border-b1 flex flex-col overflow-hidden">
      {/* Brand */}
      <div className="h-16 px-4 sm:px-5 border-b border-b1 flex items-center justify-center sm:justify-start gap-3">
        <div className="w-9 h-9 rounded-xl bg-accent flex items-center justify-center flex-shrink-0 text-white shadow-[0_2px_8px_rgba(5,150,105,.28)]">
          <Code2 size={18} strokeWidth={2.2} aria-hidden="true" />
        </div>
        <div className="hidden sm:block min-w-0">
          <div className="text-[15px] font-bold text-t1 tracking-[-0.02em] leading-tight">CloneScope</div>
          <div className="text-[11px] text-t3 leading-tight mt-0.5">Code Clone Detector</div>
        </div>
      </div>

      {/* Navigation */}
      <nav className="flex-1 px-2.5 sm:px-3 py-5 overflow-y-auto space-y-6" aria-label="Main navigation">
        {NAV.map(sec => (
          <div key={sec.section}>
            <div className="hidden sm:block text-[11px] font-semibold tracking-[.06em] uppercase text-t3/80 px-3 mb-2">
              {sec.section}
            </div>
            <div className="space-y-0.5">
              {sec.items.map(item => {
                const active = page === item.id
                const Icon = item.icon
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => setPage(item.id)}
                    title={item.label}
                    aria-current={active ? 'page' : undefined}
                    className={`w-full flex items-center justify-center sm:justify-start gap-2.5 px-2.5 sm:px-3 py-2 rounded-lg
                      text-left text-[13px] transition-all duration-150 relative cursor-pointer
                      ${active
                        ? 'bg-accent/[.09] text-emerald font-semibold'
                        : 'text-t2 font-medium hover:bg-s2 hover:text-t1'
                      }`}
                  >
                    {active && (
                      <span
                        className="absolute left-0 top-1/2 -translate-y-1/2 w-[3px] h-5 bg-accent rounded-r-full"
                        aria-hidden="true"
                      />
                    )}
                    <Icon
                      size={17}
                      strokeWidth={active ? 2.1 : 1.8}
                      className={`flex-shrink-0 ${active ? 'text-accent' : 'text-t3'}`}
                      aria-hidden="true"
                    />
                    <span className="hidden sm:block flex-1 truncate">{item.label}</span>
                  </button>
                )
              })}
            </div>
          </div>
        ))}
      </nav>

      {/* Account footer */}
      <div className="p-3 border-t border-b1 bg-bg/60">
        {isAuthed ? (
          <div className="flex items-center justify-center sm:justify-start gap-2.5 p-2 rounded-xl bg-surface border border-b1">
            <div className="w-8 h-8 rounded-lg bg-accent/10 border border-accent/20 flex items-center justify-center text-xs font-semibold text-emerald flex-shrink-0">
              {userName ? userName[0].toUpperCase() : 'U'}
            </div>
            <div className="hidden sm:block flex-1 min-w-0">
              <div className="text-[13px] font-semibold text-t1 truncate leading-tight">{userName || 'User'}</div>
              <div className="text-[11px] text-t3 leading-tight mt-0.5">Signed in</div>
            </div>
            <button
              type="button"
              onClick={logout}
              title="Sign out"
              aria-label="Sign out"
              className="action-icon-btn !h-7 !w-7 hover:!text-rose hover:!bg-rose/10 hover:!border-rose/20"
            >
              <LogOut size={15} strokeWidth={1.9} aria-hidden="true" />
            </button>
          </div>
        ) : (
          <div className="p-2.5 rounded-xl bg-surface border border-b1 space-y-2.5">
            <div className="hidden sm:block text-xs text-t3 text-center">
              Sign in to save your analyses
            </div>
            <button
              type="button"
              onClick={() => openAuthModal('login')}
              className="btn btn-primary btn-sm w-full justify-center"
              aria-label="Sign in or register"
            >
              <LogIn size={14} aria-hidden="true" />
              <span className="hidden sm:inline">Sign In</span>
            </button>
          </div>
        )}
      </div>
    </aside>
  )
}
