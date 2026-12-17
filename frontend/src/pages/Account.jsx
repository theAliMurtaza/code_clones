import { useState, useEffect } from 'react'
import { useApp } from '../context/AppContext'
import { api } from '../utils/api'
import { Badge, ConfirmDialog, EmptyState, Spinner, TableSkeleton } from '../components/UI'
import { STATUS_BADGE, STATUS_LABEL, formatDate } from '../utils/data'
import {
  Eye,
  FileCode2,
  LogOut,
  Plus,
  RefreshCw,
  ShieldCheck,
  Trash2,
  UserRound,
} from 'lucide-react'

export default function Account() {
  const {
    userName, getToken, logout, setPage,
    setJobResults, setJobProgress, setCurrentJobId,
    toast, recentJobs, loadingDash, refreshDashboard,
    isAuthed, openAuthModal,
  } = useApp()

  const [deletingId, setDeletingId] = useState(null)
  const [openingId, setOpeningId] = useState(null)
  const [pendingDelete, setPendingDelete] = useState(null)

  useEffect(() => {
    if (isAuthed) refreshDashboard()
  }, [isAuthed])

  if (!isAuthed) {
    return (
      <div className="animate-fadeUp max-w-md mx-auto mt-12 card p-8 text-center">
        <div className="w-12 h-12 rounded-xl bg-accent/10 border border-accent/20 flex items-center justify-center mx-auto text-accent">
          <UserRound size={22} strokeWidth={1.9} aria-hidden="true" />
        </div>
        <h2 className="mt-4 text-lg font-semibold text-t1">Sign in to view your projects</h2>
        <p className="mt-2 text-sm text-t2 leading-relaxed">
          Your saved analyses and detection history are stored under your account so you can revisit results anytime.
        </p>
        <div className="mt-6">
          <button type="button" onClick={() => openAuthModal('login')} className="btn btn-primary btn-lg w-full">
            Sign In or Create Account
          </button>
        </div>
      </div>
    )
  }

  const openJob = async (jobId) => {
    setOpeningId(jobId)
    try {
      const data = await api.job(jobId, getToken(), { silent: true })
      setJobResults(data)
      setCurrentJobId(jobId)
      setJobProgress(data)
      setPage(['queued', 'running'].includes(data.status) ? 'detection' : 'results')
    } catch (err) {
      toast('Could not open analysis', err.message || 'Please try again.', 'error')
    } finally {
      setOpeningId(null)
    }
  }

  const confirmDelete = async () => {
    if (!pendingDelete) return
    const targetId = pendingDelete.id
    setDeletingId(targetId)
    try {
      await api.deleteJob(targetId, getToken())
      setPendingDelete(null)
      toast('Analysis deleted', 'The project and its results have been removed.')
      refreshDashboard()
    } catch (err) {
      toast('Delete failed', err.message || 'Could not remove this analysis.', 'error')
    } finally {
      setDeletingId(null)
    }
  }

  const completedCount = recentJobs.filter(j => j.status === 'done').length
  const totalPairs = recentJobs.reduce((sum, j) => sum + (j.total_pairs || 0), 0)

  return (
    <div className="animate-fadeUp max-w-7xl mx-auto space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-t1">My Projects</h1>
          <p className="mt-1 text-sm text-t2">Open previous clone detection runs or remove analyses you no longer need.</p>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-3">
        {/* Analysis History table */}
        <div className="xl:col-span-2 card">
          <div className="card-header">
            <div className="flex items-center gap-2.5">
              <h2 className="card-title">Analysis History</h2>
              <span className="text-xs font-medium text-t3 bg-s2 px-2 py-0.5 rounded-full border border-b1 tabular-nums">
                {recentJobs.length}
              </span>
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={refreshDashboard}
                disabled={loadingDash}
                aria-busy={loadingDash || undefined}
                className="btn btn-ghost btn-sm"
              >
                {loadingDash ? <Spinner size={13} strokeWidth={3.2} /> : <RefreshCw size={13} aria-hidden="true" />}
                Refresh
              </button>
              <button type="button" onClick={() => setPage('upload')} className="btn btn-primary btn-sm">
                <Plus size={14} strokeWidth={2.2} aria-hidden="true" />
                New Analysis
              </button>
            </div>
          </div>

          {loadingDash && recentJobs.length === 0 ? (
            <TableSkeleton rows={5} cols={5} />
          ) : recentJobs.length === 0 ? (
            <EmptyState
              icon={<FileCode2 size={22} strokeWidth={1.7} aria-hidden="true" />}
              title="No saved analyses yet"
              sub="Upload Python, Java, or C source files to run your first clone detection analysis."
              action={
                <button type="button" onClick={() => setPage('upload')} className="btn btn-primary btn-sm">
                  Start First Analysis
                </button>
              }
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[740px] text-[13px]">
                <thead>
                  <tr className="border-b border-b1 bg-bg/60">
                    {['Files', 'Pairs', 'Clone Types', 'Status', 'Date', 'Actions'].map((h, idx) => (
                      <th
                        key={h}
                        className={`px-5 py-3 text-[11px] font-semibold text-t3 uppercase tracking-[.04em] ${idx === 5 ? 'text-right' : 'text-left'}`}
                      >
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-b1/70">
                  {recentJobs.map(j => {
                    const isOpening = openingId === j.id
                    const isDeleting = deletingId === j.id
                    const label = j.files?.join(', ') || `Analysis ${j.id?.slice(0, 6)}`
                    const typeCounts = [
                      { t: 'T1', n: j.type1_count, cls: 'bg-emerald/10 text-emerald border-emerald/25' },
                      { t: 'T2', n: j.type2_count, cls: 'bg-blue-500/10 text-blue-700 border-blue-500/25' },
                      { t: 'T3', n: j.type3_count, cls: 'bg-amber/10 text-amber border-amber/25' },
                      { t: 'T4', n: j.type4_count, cls: 'bg-violet/10 text-violet border-violet/25' },
                    ].filter(x => x.n > 0)

                    return (
                      <tr key={j.id} className="hover:bg-bg/80 transition-colors">
                        <td className="px-5 py-3.5 max-w-[200px]">
                          <div className="truncate font-medium text-t1" title={label}>
                            {label}
                          </div>
                          <div className="text-xs text-t3 mt-0.5 tabular-nums">
                            {j.total_fragments ?? 0} fragment{j.total_fragments === 1 ? '' : 's'}
                          </div>
                        </td>
                        <td className="px-5 py-3.5 font-mono font-semibold text-t1 tabular-nums">
                          {j.total_pairs ?? '—'}
                        </td>
                        <td className="px-5 py-3.5">
                          <div className="flex gap-1.5 flex-wrap">
                            {typeCounts.length > 0 ? typeCounts.map(x => (
                              <span key={x.t} className={`text-[11px] font-mono font-medium px-2 py-0.5 rounded-md border ${x.cls}`}>
                                {x.t}: {x.n}
                              </span>
                            )) : (
                              <span className="text-t3 text-xs">—</span>
                            )}
                          </div>
                        </td>
                        <td className="px-5 py-3.5">
                          <Badge type={STATUS_BADGE[j.status] ?? 'blue'}>
                            {STATUS_LABEL[j.status] || j.status}
                          </Badge>
                        </td>
                        <td className="px-5 py-3.5 text-xs text-t2 whitespace-nowrap">
                          <div>{formatDate(j.created_at)}</div>
                          {j.runtime_seconds != null && (
                            <div className="text-[11px] text-t3 font-mono mt-0.5 tabular-nums">
                              {j.runtime_seconds}s
                            </div>
                          )}
                        </td>
                        <td className="px-5 py-3.5">
                          <div className="flex items-center justify-end gap-1.5">
                            {['done', 'running', 'queued'].includes(j.status) && (
                              <button
                                type="button"
                                onClick={() => openJob(j.id)}
                                disabled={isOpening || isDeleting}
                                aria-busy={isOpening || undefined}
                                title={j.status === 'done' ? 'View analysis results' : 'View analysis progress'}
                                className="action-pill-view"
                              >
                                {isOpening
                                  ? <Spinner size={14} strokeWidth={3.2} />
                                  : <Eye size={15} strokeWidth={1.9} aria-hidden="true" />
                                }
                                <span>{j.status === 'done' ? 'View' : 'Track'}</span>
                              </button>
                            )}
                            <button
                              type="button"
                              onClick={() => setPendingDelete({ id: j.id, label })}
                              disabled={isDeleting}
                              aria-busy={isDeleting || undefined}
                              title="Delete analysis"
                              aria-label={`Delete ${label}`}
                              className="action-icon-danger"
                            >
                              {isDeleting
                                ? <Spinner size={14} strokeWidth={3.2} className="text-rose" />
                                : <Trash2 size={15} strokeWidth={1.9} aria-hidden="true" />
                              }
                            </button>
                          </div>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {/* Account sidebar */}
        <div className="space-y-4">
          <div className="card p-6">
            <h2 className="card-title mb-5">Account</h2>

            <div className="flex items-center gap-3.5 mb-6">
              <div className="w-12 h-12 rounded-xl bg-accent/10 border border-accent/20 flex items-center justify-center text-lg font-semibold text-emerald flex-shrink-0">
                {userName ? userName[0].toUpperCase() : 'U'}
              </div>
              <div className="min-w-0">
                <div className="text-sm font-semibold text-t1 truncate">{userName || 'User'}</div>
                <div className="text-xs text-t3 mt-0.5">Personal workspace</div>
              </div>
            </div>

            <div className="divide-y divide-b1 border-t border-b border-b1 mb-5">
              {[
                { label: 'Total analyses', val: recentJobs.length },
                { label: 'Completed runs', val: completedCount },
                { label: 'Total clone pairs', val: totalPairs },
              ].map(s => (
                <div key={s.label} className="flex items-center justify-between py-2.5">
                  <span className="text-xs text-t2">{s.label}</span>
                  <span className="text-sm font-semibold font-mono text-t1 tabular-nums">{s.val}</span>
                </div>
              ))}
            </div>

            <button type="button" onClick={logout} className="btn btn-danger w-full justify-center">
              <LogOut size={15} strokeWidth={1.9} aria-hidden="true" />
              Sign Out
            </button>
          </div>

          <div className="card p-5">
            <div className="flex items-center gap-2 mb-2.5">
              <ShieldCheck size={16} className="text-accent" aria-hidden="true" />
              <h3 className="text-xs font-semibold text-t1">Workspace Privacy</h3>
            </div>
            <p className="text-xs text-t2 leading-relaxed">
              Uploaded source files and detection reports are scoped to your signed-in account. Deleting an analysis removes its stored results immediately.
            </p>
          </div>
        </div>
      </div>

      <ConfirmDialog
        open={!!pendingDelete}
        title="Delete this analysis?"
        message={
          pendingDelete
            ? `This will permanently remove "${pendingDelete.label}" and all detected clone pairs associated with it.`
            : ''
        }
        confirmLabel="Delete Analysis"
        busy={!!deletingId}
        onConfirm={confirmDelete}
        onCancel={() => setPendingDelete(null)}
      />
    </div>
  )
}
