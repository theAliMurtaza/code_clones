import { AppProvider, useApp } from './context/AppContext'
import Sidebar from './components/Sidebar'
import { TopBar, Toasts } from './components/TopBar'
import AuthModal from './components/AuthModal'
import ActivityOverlay from './components/ActivityOverlay'
import BackendStatusBanner from './components/BackendStatusBanner'
import Dashboard from './pages/Dashboard'
import Upload    from './pages/Upload'
import Detection from './pages/Detection'
import Results   from './pages/Results'
import Benchmark from './pages/Benchmark'
import Account   from './pages/Account'
import './index.css'

const PAGES = { dashboard: Dashboard, upload: Upload, detection: Detection, results: Results, benchmark: Benchmark, account: Account }

function TopLoadingBar() {
  const { isNetworkBusy } = useApp()
  if (!isNetworkBusy) return null
  return (
    <div className="top-progress-track" role="progressbar" aria-label="Loading">
      <div className="top-progress-bar" />
    </div>
  )
}

function Layout() {
  const { page, authModalOpen, authModalMode, closeAuthModal, authPendingAction } = useApp()
  const Page = PAGES[page] || Dashboard

  return (
    <div className="workspace-shell flex min-h-[100dvh] bg-bg">
      <TopLoadingBar />
      <div className="flex w-full min-w-0" style={{ display: authModalOpen ? 'none' : undefined }}>
        <Sidebar />
        <div className="flex-1 flex flex-col min-w-0">
          <BackendStatusBanner />
          <TopBar />
          <main id="main-content" className="app-content flex-1 p-4 sm:p-6 lg:p-8"><Page key={page} /></main>
        </div>
      </div>
      <Toasts />
      <ActivityOverlay />
      <AuthModal
        isOpen={authModalOpen}
        initialMode={authModalMode}
        onClose={closeAuthModal}
        onSuccess={() => {
          if (authPendingAction) authPendingAction()
        }}
      />
    </div>
  )
}

export default function App() {
  return <AppProvider><Layout /></AppProvider>
}
