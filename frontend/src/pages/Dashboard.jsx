import { useEffect, useState } from 'react'
import { BarChart, Bar, XAxis, Tooltip, ResponsiveContainer, Cell } from 'recharts'
import { useApp } from '../context/AppContext'
import { StatCard, Spinner, Badge, EmptyState, TableSkeleton } from '../components/UI'
import { STATUS_BADGE, STATUS_LABEL, CLONE_TYPE_META, formatDate } from '../utils/data'
import { api } from '../utils/api'
import {
  ArrowRight,
  CopyCheck,
  Cpu,
  Eye,
  FileCode2,
  FolderSearch,
  RefreshCw,
} from 'lucide-react'

export default function Dashboard() {
  const {
    recentJobs, dashStats, loadingDash, refreshDashboard,
    setPage, getToken, setJobResults, setJobProgress, setCurrentJobId, toast,
  } = useApp()

  const [openingId, setOpeningId] = useState(null)

  useEffect(() => { refreshDashboard() }, [])

  const dist = dashStats ? [
    { type: 'Type-1', n: dashStats.type_distribution?.['Type-1'] ?? 0, color: '#059669' },
    { type: 'Type-2', n: dashStats.type_distribution?.['Type-2'] ?? 0, color: '#2563eb' },
    { type: 'Type-3', n: dashStats.type_distribution?.['Type-3'] ?? 0, color: '#d97706' },
    { type: 'Type-4', n: dashStats.type_distribution?.['Type-4'] ?? 0, color: '#7c3aed' },
  ] : []
  const total = dist.reduce((a, d) => a + d.n, 0)
  const weeklyActivity = dashStats?.weekly_activity || []

  const openProject = async (jobId) => {
    setOpeningId(jobId)
    try {
      const project = await api.job(jobId, getToken(), { silent: true })
      setCurrentJobId(jobId)
      setJobProgress(project)
      setJobResults(project)
      setPage(['queued', 'running'].includes(project.status) ? 'detection' : 'results')
    } catch (error) {
      toast('Could not open this analysis', error.message || 'Please try again.', 'error')
    } finally {
      setOpeningId(null)
    }
  }

  const STATS = [
    { label: 'Total Analyses',    value: dashStats?.total_jobs      ?? '—', color: '#059669', sub: 'Saved runs',           icon: FolderSearch },
    { label: 'Clone Pairs Found', value: dashStats?.total_pairs     ?? '—', color: '#7c3aed', sub: 'Across all projects',  icon: CopyCheck },
    { label: 'Code Fragments',    value: dashStats?.total_fragments ?? '—', color: '#2563eb', sub: 'Functions & classes',  icon: FileCode2 },
    { label: 'Detection Engine',  value: 'GCB',                             color: '#d97706', sub: 'GraphCodeBERT',        icon: Cpu },
  ]

  return (
    <div className="animate-fadeUp max-w-7xl mx-auto space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-t1">Dashboard</h1>
          <p className="mt-1 text-sm text-t2">Review recent analyses and track code duplication across your projects.</p>
        </div>
      </div>

      {/* Key stats */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {STATS.map(s => <StatCard key={s.label} {...s} />)}
      </div>

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-5">
        {/* Recent analyses */}
        <div className="xl:col-span-3 card">
          <div className="card-header">
            <h2 className="card-title">Recent Analyses</h2>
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
              <button type="button" onClick={() => setPage('account')} className="btn btn-ghost btn-sm">
                View All
                <ArrowRight size={13} aria-hidden="true" />
              </button>
            </div>
          </div>

          {loadingDash && recentJobs.length === 0 ? (
            <TableSkeleton rows={4} cols={5} />
          ) : recentJobs.length === 0 ? (
            <EmptyState
              icon={<FileCode2 size={22} strokeWidth={1.7} aria-hidden="true" />}
              title="No analyses yet"
              sub="Upload Python, Java, or C source files to detect code clones."
              action={
                <button type="button" onClick={() => setPage('upload')} className="btn btn-primary btn-sm">
                  Start First Analysis
                </button>
              }
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[580px] text-[13px]">
                <thead>
                  <tr className="border-b border-b1 bg-bg/60">
                    {['Files', 'Pairs', 'Status', 'Date', ''].map((h, i) => (
                      <th
                        key={h || i}
                        className={`px-5 py-3 text-[11px] font-semibold text-t3 uppercase tracking-[.04em] ${i === 4 ? 'text-right' : 'text-left'}`}
                      >
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-b1/70">
                  {recentJobs.slice(0, 8).map(j => {
                    const isOpening = openingId === j.id
                    return (
                      <tr
                        key={j.id}
                        className="hover:bg-bg/80 transition-colors cursor-pointer"
                        onClick={() => openProject(j.id)}
                      >
                        <td className="px-5 py-3.5 font-medium text-t1 max-w-[200px]">
                          <div className="truncate" title={j.files?.join(', ') || 'Analysis'}>
                            {j.files?.join(', ') || 'Analysis'}
                          </div>
                        </td>
                        <td className="px-5 py-3.5 font-mono font-semibold text-t1 tabular-nums">
                          {j.total_pairs ?? '—'}
                        </td>
                        <td className="px-5 py-3.5">
                          <Badge type={STATUS_BADGE[j.status] ?? 'blue'}>
                            {STATUS_LABEL[j.status] || j.status}
                          </Badge>
                        </td>
                        <td className="px-5 py-3.5 text-xs text-t2 whitespace-nowrap">
                          {formatDate(j.created_at)}
                        </td>
                        <td className="px-5 py-3.5 text-right">
                          <button
                            type="button"
                            onClick={e => { e.stopPropagation(); openProject(j.id) }}
                            disabled={isOpening}
                            aria-busy={isOpening || undefined}
                            className="action-pill-view"
                          >
                            {isOpening
                              ? <Spinner size={14} strokeWidth={3.2} />
                              : <Eye size={15} strokeWidth={1.9} aria-hidden="true" />
                            }
                            <span>View</span>
                          </button>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {/* Right column */}
        <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 xl:col-span-2 xl:block xl:space-y-5">
          <div className="card">
            <div className="card-header">
              <h2 className="card-title">Clone Distribution</h2>
            </div>
            <div className="card-body space-y-3.5">
              {total === 0 ? (
                <p className="text-xs text-t3 text-center py-5">
                  Run an analysis to see the breakdown by clone type.
                </p>
              ) : dist.map(d => (
                <div key={d.type}>
                  <div className="flex justify-between text-xs mb-1.5">
                    <span className="font-medium text-t2">{d.type}</span>
                    <span className="font-mono font-semibold tabular-nums" style={{ color: d.color }}>
                      {Math.round((d.n / total) * 100)}%
                    </span>
                  </div>
                  <div className="h-2 bg-s2 rounded-full overflow-hidden">
                    <div className="h-full rounded-full transition-all duration-500" style={{ width: `${(d.n / total) * 100}%`, background: d.color }} />
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="card">
            <div className="card-header">
              <h2 className="card-title">Weekly Activity</h2>
            </div>
            <div className="px-4 pb-4 pt-3">
              <ResponsiveContainer width="100%" height={110}>
                <BarChart data={weeklyActivity} barSize={16}>
                  <XAxis dataKey="day" tick={{ fontSize: 11, fill: '#64748b' }} axisLine={false} tickLine={false} />
                  <Tooltip
                    contentStyle={{
                      background: '#ffffff',
                      border: '1px solid #e2e8f0',
                      borderRadius: 10,
                      fontSize: 12,
                      color: '#0f172a',
                      boxShadow: '0 8px 24px rgba(15,23,42,.08)',
                    }}
                    cursor={{ fill: 'rgba(5, 150, 105, .07)' }}
                  />
                  <Bar dataKey="analyses" name="Completed analyses" radius={[4, 4, 0, 0]}>
                    {weeklyActivity.map((_, i) => (
                      <Cell key={i} fill={i === weeklyActivity.length - 1 ? '#059669' : '#cbd5e1'} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      </div>

      {/* Clone type guide */}
      <div className="card p-5 sm:p-6">
        <h2 className="card-title mb-4">Clone Type Reference</h2>
        <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 xl:grid-cols-4">
          {Object.entries(CLONE_TYPE_META).map(([type, meta]) => (
            <div key={type} className="p-4 bg-bg rounded-xl border border-b1 hover:border-b2 transition-colors">
              <div className="flex items-center gap-2 mb-2">
                <span className="w-2.5 h-2.5 rounded-full flex-shrink-0" style={{ background: meta.color }} />
                <span className="text-xs font-semibold font-mono" style={{ color: meta.color }}>{type}</span>
              </div>
              <div className="text-[13px] font-semibold text-t1 mb-1">{meta.label}</div>
              <p className="text-xs text-t2 leading-relaxed">{meta.desc}</p>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
