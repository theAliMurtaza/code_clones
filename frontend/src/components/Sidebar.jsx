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
    <aside className="app-sidebar w-[72px] min-w-[72px] sm:w-64 sm:min-w-[256px] bg-[#101d2b] border-r border-[#24364b] flex flex-col overflow-hidden">
      {/* Logo */}
      <div className="px-4 sm:px-5 py-5 border-b border-[#24364b] flex items-center justify-center sm:justify-start gap-3">
        <div className="w-9 h-9 rounded-lg bg-accent flex items-center justify-center flex-shrink-0 text-white">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none"
            stroke="currentColor" strokeWidth="2.5" strokeLinecap="round">
            <polyline points="16 18 22 12 16 6" />
            <polyline points="8 6 2 12 8 18" />
          </svg>
        </div>
        <div className="hidden sm:block">
          <div className="text-[15px] font-bold text-white tracking-tight">CloneScope</div>
          <div className="text-[9px] font-mono text-slate-400 tracking-[.14em] uppercase mt-0.5">Code intelligence</div>
        </div>
      </div>

      {/* Navigation */}
      <nav className="flex-1 px-2 sm:px-3 py-5 overflow-y-auto space-y-5">
        {NAV.map(sec => (
          <div key={sec.section}>
              <div className="hidden sm:block text-[9px] font-bold tracking-[.15em] uppercase text-slate-500 px-2.5 mb-2.5 font-mono">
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
                    ${active ? 'bg-[#1c3b2b] text-[#91e5b1] shadow-[inset_0_0_0_1px_rgba(91,211,137,.12)]' : 'text-slate-300 hover:bg-[#192a3b] hover:text-white'}`}>
                  {active && (
                    <div className="absolute left-0 top-1/2 -translate-y-1/2 w-0.5 h-5 bg-[#65dc93] rounded-r" />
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
      <div className="px-2 sm:px-3 pb-4 border-t border-[#24364b] pt-3">
        {isAuthed ? (
          <div className="flex items-center justify-center sm:justify-start gap-2.5 p-2 sm:p-2.5 bg-[#13263a] rounded-lg border border-[#2b425a]">
            <div className="w-8 h-8 rounded-full bg-[#173d28] border border-[#2d6d45]
              flex items-center justify-center text-[10px] font-bold text-[#8ce7ae] flex-shrink-0">
              {userName ? userName[0].toUpperCase() : 'U'}
            </div>
            <div className="hidden sm:block flex-1 min-w-0">
              <div className="text-xs font-semibold text-white truncate">{userName || 'User'}</div>
              <div className="text-[9px] text-slate-400 font-mono">researcher</div>
            </div>
            <button onClick={logout} title="Sign out" aria-label="Sign out"
              className="inline-flex text-slate-400 hover:text-rose transition-colors p-1">
              <LogOut size={15} aria-hidden="true" />
            </button>
          </div>
        ) : (
          <div className="p-2.5 bg-[#13263a] rounded-lg border border-[#2b425a] text-center space-y-2">
            <div className="hidden sm:block text-[11px] text-slate-400 font-mono">You are in guest view</div>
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
