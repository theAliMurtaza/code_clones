import { useApp } from '../context/AppContext'
import { BarChart3, Braces, FolderKanban, LayoutDashboard, LogIn, LogOut, ScanSearch, UploadCloud } from 'lucide-react'

const NAV = [
  {
    section: 'Overview',
    items: [
      { id: 'dashboard', label: 'Dashboard',       icon: LayoutDashboard },
    ],
  },
  {
    section: 'Analysis',
    items: [
      { id: 'upload',    label: 'Upload Code',     icon: UploadCloud },
      { id: 'detection', label: 'Processing',      icon: ScanSearch },
      { id: 'results',   label: 'Clone Results',   icon: Braces },
    ],
  },
  {
    section: 'Insights',
    items: [
      { id: 'benchmark', label: 'Benchmarks',      icon: BarChart3 },
      { id: 'account',   label: 'My Projects',     icon: FolderKanban },
    ],
  },
]

export default function Sidebar() {
  const { page, setPage, userName, logout, isAuthed, openAuthModal } = useApp()

  return (
    <aside className="app-sidebar w-[72px] min-w-[72px] sm:w-64 sm:min-w-[256px] bg-surface border-r border-b1 flex flex-col overflow-hidden">
      {/* Logo */}
      <div className="px-4 sm:px-5 py-5 border-b border-b1 flex items-center justify-center sm:justify-start gap-3">
        <div className="w-9 h-9 rounded-lg bg-accent flex items-center justify-center flex-shrink-0 text-slate-950">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none"
            stroke="currentColor" strokeWidth="2.5" strokeLinecap="round">
            <polyline points="16 18 22 12 16 6" />
            <polyline points="8 6 2 12 8 18" />
          </svg>
        </div>
        <div className="hidden sm:block">
          <div className="text-[15px] font-bold text-t1 tracking-tight">CloneScope</div>
          <div className="text-[9px] font-mono text-t3 tracking-[.14em] uppercase mt-0.5">Code intelligence</div>
        </div>
      </div>

      {/* Navigation */}
      <nav className="flex-1 px-2 sm:px-3 py-5 overflow-y-auto space-y-5">
        {NAV.map(sec => (
          <div key={sec.section}>
              <div className="hidden sm:block text-[9px] font-bold tracking-[.15em] uppercase text-t3 px-2.5 mb-2.5 font-mono">
              {sec.section}
            </div>
            {sec.items.map(item => {
              const active = page === item.id
              const Icon = item.icon
              return (
                <button key={item.id} onClick={() => setPage(item.id)}
                  title={item.label} aria-current={active ? 'page' : undefined}
                  className={`w-full flex items-center justify-center sm:justify-start gap-2.5 px-2 sm:px-3 py-2.5 rounded-lg mb-0.5
                    text-left text-xs font-medium transition-all relative
                    ${active ? 'bg-accent/10 text-accent shadow-[inset_0_0_0_1px_rgba(34,197,94,.20)]' : 'text-t2 hover:bg-s2 hover:text-t1'}`}>
                  {active && (
                    <div className="absolute left-0 top-1/2 -translate-y-1/2 w-0.5 h-5 bg-accent rounded-r" />
                  )}
                  <Icon size={17} strokeWidth={1.8} className="flex-shrink-0" aria-hidden="true" />
                  <span className="hidden sm:block flex-1">{item.label}</span>
                </button>
              )
            })}
          </div>
        ))}
      </nav>

      {/* User footer */}
      <div className="px-2 sm:px-3 pb-4 border-t border-b1 pt-3">
        {isAuthed ? (
          <div className="flex items-center justify-center sm:justify-start gap-2.5 p-2 sm:p-2.5 bg-s2 rounded-lg border border-b1">
            <div className="w-8 h-8 rounded-full bg-accent/15 border border-accent/30
              flex items-center justify-center text-[10px] font-bold text-accent flex-shrink-0">
              {userName ? userName[0].toUpperCase() : 'U'}
            </div>
            <div className="hidden sm:block flex-1 min-w-0">
              <div className="text-xs font-semibold text-t1 truncate">{userName || 'User'}</div>
              <div className="text-[9px] text-t3 font-mono">researcher</div>
            </div>
            <button onClick={logout} title="Sign out" aria-label="Sign out"
              className="inline-flex text-t3 hover:text-rose transition-colors p-1">
              <LogOut size={15} aria-hidden="true" />
            </button>
          </div>
        ) : (
          <div className="p-2.5 bg-s2 rounded-lg border border-b1 text-center space-y-2">
            <div className="hidden sm:block text-[11px] text-t3 font-mono">You are in guest view</div>
            <button
              onClick={() => openAuthModal('login')}
              className="btn btn-primary btn-sm w-full justify-center text-xs"
              aria-label="Sign in or register"
            >
              <LogIn size={15} aria-hidden="true" />
              <span className="hidden sm:inline">Sign In / Register</span>
            </button>
          </div>
        )}
      </div>
    </aside>
  )
}
