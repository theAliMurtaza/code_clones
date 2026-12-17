import { useState, useMemo } from 'react'
import { useApp } from '../context/AppContext'
import { Badge, EmptyState, Spinner } from '../components/UI'
import CodeViewer from '../components/CodeViewer'
import FullSourceDialog from '../components/FullSourceDialog'
import AnalysisSummary from '../components/AnalysisSummary'
import { CLONE_TYPE_META, BADGE_CLASS } from '../utils/data'
import { api } from '../utils/api'
import {
  ArrowLeftRight,
  ChevronDown,
  Copy,
  Download,
  Eye,
  FileCode2,
  Folder,
  FolderOpen,
  Plus,
  WandSparkles,
  X,
} from 'lucide-react'

const TYPE_FILTERS = ['All', 'Type-1', 'Type-2', 'Type-3', 'Type-4']

function buildLines(code, startLine) {
  if (!code) return []
  return code.split('\n').map((text, i) => ({ n: startLine + i, text }))
}

function copyToClipboard(text, toast) {
  if (navigator.clipboard) {
    navigator.clipboard.writeText(text)
    toast?.('Path copied', text, 'info')
  }
}

function ClonePairCard({ pair, index, defaultOpen, toast, onViewFull }) {
  const [open, setOpen] = useState(defaultOpen)
  const meta = CLONE_TYPE_META[pair.clone_type] || CLONE_TYPE_META['Type-4']
  const pct = Math.round((pair.similarity || 0) * 100)
  const scoreLabel = pair.clone_type === 'Type-4' ? 'Model score' : 'Structural similarity'
  const langA = pair.file_a?.endsWith('.py') ? 'Python' : pair.file_a?.endsWith('.java') ? 'Java' : pair.file_a?.endsWith('.c') || pair.file_a?.endsWith('.h') ? 'C' : ''
  const langB = pair.file_b?.endsWith('.py') ? 'Python' : pair.file_b?.endsWith('.java') ? 'Java' : pair.file_b?.endsWith('.c') || pair.file_b?.endsWith('.h') ? 'C' : ''
  const isSameFile = pair.file_a === pair.file_b

  const linesA = pair.code_lines_a?.length
    ? pair.code_lines_a
    : buildLines(pair.code_a, pair.lines_a?.[0] ?? 1)
  const linesB = pair.code_lines_b?.length
    ? pair.code_lines_b
    : buildLines(pair.code_b, pair.lines_b?.[0] ?? 1)

  return (
    <div
      className="card overflow-hidden transition-all"
      style={open ? { borderColor: `${meta.color}55` } : undefined}
    >
      {/* Header */}
      <button
        type="button"
        onClick={() => setOpen(o => !o)}
        className="w-full flex items-center gap-3 sm:gap-4 px-4 sm:px-5 py-3.5 hover:bg-bg/80 transition-colors text-left cursor-pointer"
      >
        <span className="text-xs font-mono text-t3 w-7 flex-shrink-0 tabular-nums">#{index + 1}</span>
        <Badge type={BADGE_CLASS[pair.clone_type] || 'blue'}>{pair.clone_type}</Badge>

        <div className="flex-1 min-w-0 space-y-1">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1.5 text-xs font-mono text-t1">
            <span className="inline-flex items-center gap-1.5 bg-bg px-2.5 py-1 rounded-md border border-b1 max-w-[280px] sm:max-w-none">
              <Folder size={13} className="shrink-0 text-t3" aria-hidden="true" />
              <span className="font-medium truncate text-t1" title={pair.file_a}>{pair.file_a}</span>
              <span className="text-emerald font-semibold text-[11px] whitespace-nowrap">L{pair.lines_a?.[0]}–{pair.lines_a?.[1]}</span>
            </span>

            <ArrowLeftRight size={13} className="text-t3 flex-shrink-0" aria-hidden="true" />

            <span className="inline-flex items-center gap-1.5 bg-bg px-2.5 py-1 rounded-md border border-b1 max-w-[280px] sm:max-w-none">
              <Folder size={13} className="shrink-0 text-t3" aria-hidden="true" />
              <span className="font-medium truncate text-t1" title={pair.file_b}>{pair.file_b}</span>
              <span className="text-emerald font-semibold text-[11px] whitespace-nowrap">L{pair.lines_b?.[0]}–{pair.lines_b?.[1]}</span>
            </span>

            {isSameFile && (
              <span className="text-[11px] font-sans font-medium px-2 py-0.5 rounded-full bg-amber-50 text-amber-700 border border-amber-200">
                Same file
              </span>
            )}
          </div>

          {pair.description && (
            <div className="text-xs text-t2 truncate">{pair.description}</div>
          )}
        </div>

        {pair.cross_language && <Badge type="blue">Cross-lang</Badge>}

        {/* Similarity score */}
        <div className="flex items-center gap-2.5 flex-shrink-0" title={`${scoreLabel}; not detection accuracy`}>
          <div className="hidden sm:block w-16 h-1.5 bg-s2 rounded-full overflow-hidden">
            <div className="h-full rounded-full" style={{ width: `${pct}%`, background: meta.color }} />
          </div>
          <span className="text-xs font-semibold font-mono w-9 text-right tabular-nums" style={{ color: meta.color }}>
            {pct}%
          </span>
        </div>

        <ChevronDown
          size={16}
          className={`text-t3 flex-shrink-0 transition-transform duration-200 ${open ? 'rotate-180' : ''}`}
          aria-hidden="true"
        />
      </button>

      {/* Side-by-side comparison */}
      {open && (
        <div className="border-t border-b1">
          <div className="flex flex-wrap items-center justify-between gap-2 px-4 sm:px-5 py-2.5 bg-bg border-b border-b1">
            <div className="flex items-center gap-2 text-xs">
              <span className="w-2 h-2 rounded-full flex-shrink-0" style={{ background: meta.color }} />
              <strong style={{ color: meta.color }}>{pair.clone_type} · {meta.label}:</strong>
              <span className="text-t2">{meta.desc}</span>
            </div>

            <div className="flex items-center gap-3 text-xs text-t2">
              <button
                type="button"
                onClick={() => copyToClipboard(pair.file_a, toast)}
                className="inline-flex items-center gap-1 hover:text-emerald transition-colors cursor-pointer"
                title="Copy File A path"
              >
                <Copy size={12} aria-hidden="true" />
                Copy path A
              </button>
              <span className="text-b2">·</span>
              <button
                type="button"
                onClick={() => copyToClipboard(pair.file_b, toast)}
                className="inline-flex items-center gap-1 hover:text-emerald transition-colors cursor-pointer"
                title="Copy File B path"
              >
                <Copy size={12} aria-hidden="true" />
                Copy path B
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 auto-rows-[360px] divide-y md:divide-y-0 md:divide-x divide-b1">
            <CodeViewer
              lines={linesA}
              cloneLines={pair.clone_lines_a || []}
              cloneType={pair.clone_type}
              file={pair.file_a}
              lang={langA}
              onViewFull={() => onViewFull({ file: pair.file_a, cloneLines: pair.clone_lines_a, cloneType: pair.clone_type })}
            />
            <CodeViewer
              lines={linesB}
              cloneLines={pair.clone_lines_b || []}
              cloneType={pair.clone_type}
              file={pair.file_b}
              lang={langB}
              onViewFull={() => onViewFull({ file: pair.file_b, cloneLines: pair.clone_lines_b, cloneType: pair.clone_type })}
            />
          </div>

          <div className="flex flex-wrap gap-4 sm:gap-6 px-4 sm:px-5 py-2.5 bg-bg border-t border-b1 text-xs text-t2">
            <span>
              Matched lines:{' '}
              <strong className="font-mono text-t1 tabular-nums">
                {pair.clone_lines_a?.length ?? 0} (A) · {pair.clone_lines_b?.length ?? 0} (B)
              </strong>
            </span>
            <span>
              {scoreLabel}:{' '}
              <strong className="font-mono tabular-nums" style={{ color: meta.color }}>{pct}%</strong>
            </span>
            <span>
              Token similarity:{' '}
              <strong className="font-mono text-t1 tabular-nums">
                {pair.token_sim != null ? `${Math.round(pair.token_sim * 100)}%` : '—'}
              </strong>
            </span>
            {pair.cross_language && <span className="text-emerald font-medium">Cross-language match</span>}
          </div>
        </div>
      )}
    </div>
  )
}

function RefactorPreviewDialog({ preview, approvedType4, setApprovedType4, onRefresh, onDownload, onClose, busy }) {
  const [selectedFile, setSelectedFile] = useState(preview.files?.[0]?.filename || '')
  const files = preview.files || []
  const report = preview.report || {}
  const selected = files.find(file => file.filename === selectedFile) || files[0]
  const candidates = report.type4_approval_candidates || []
  const automaticChanges = report.automatic_change_count || 0
  const needsReview = (report.review_plans || []).length
  const toggleApproval = (id) => {
    setApprovedType4(current => current.includes(id) ? current.filter(value => value !== id) : [...current, id])
  }

  return (
    <div
      className="fixed inset-0 z-[140] flex items-center justify-center bg-slate-900/50 p-3 backdrop-blur-[3px] sm:p-6"
      role="dialog"
      aria-modal="true"
      aria-labelledby="refactor-preview-title"
    >
      <div className="flex h-[min(860px,calc(100dvh-1.5rem))] w-full max-w-6xl flex-col overflow-hidden rounded-2xl border border-b1 bg-surface shadow-[0_32px_90px_rgba(15,23,42,.26)] sm:h-[min(860px,calc(100dvh-3rem))]">
        <div className="flex items-start justify-between gap-4 border-b border-b1 bg-bg px-5 py-4 sm:px-6">
          <div className="flex min-w-0 gap-3">
            <div className="mt-0.5 grid h-9 w-9 shrink-0 place-items-center rounded-xl border border-accent/25 bg-accent/10 text-accent">
              <WandSparkles size={18} aria-hidden="true" />
            </div>
            <div>
              <h2 id="refactor-preview-title" className="text-base font-semibold text-t1">Review refactored code</h2>
              <p className="mt-0.5 text-xs text-t2">
                Automatic rewrites are shown below. Type-4 candidates remain opt-in under your control.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="action-icon-btn"
            aria-label="Close refactor preview"
          >
            <X size={17} aria-hidden="true" />
          </button>
        </div>

        <div className="grid min-h-0 flex-1 lg:grid-cols-[minmax(0,1fr)_340px]">
          <main className="min-h-0 overflow-y-auto p-5 sm:p-6">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 className="text-sm font-semibold text-t1">Updated file preview</h3>
                <p className="mt-0.5 text-xs text-t2">Only files with generated changes appear here.</p>
              </div>
              {files.length > 1 && (
                <select
                  value={selected?.filename || ''}
                  onChange={e => setSelectedFile(e.target.value)}
                  className="sel max-w-xs font-mono"
                >
                  {files.map(file => (
                    <option key={file.filename} value={file.filename}>{file.filename}</option>
                  ))}
                </select>
              )}
            </div>

            {selected ? (
              <div className="overflow-hidden rounded-xl border border-slate-700 bg-[#0b111b]">
                <div className="flex items-center gap-2 border-b border-slate-800 bg-[#111827] px-4 py-2.5">
                  <span className="h-2 w-2 rounded-full bg-emerald-400" />
                  <span className="min-w-0 truncate font-mono text-xs text-slate-200">{selected.filename}</span>
                  <span className="ml-auto shrink-0 text-[11px] font-medium text-emerald-400">Refactored</span>
                </div>
                <pre className="min-h-[320px] max-h-[calc(100dvh-330px)] overflow-auto p-4 font-mono text-xs leading-6 text-slate-200 whitespace-pre-wrap sm:p-5">
                  {selected.content}
                </pre>
              </div>
            ) : (
              <div className="grid min-h-[340px] place-items-center rounded-xl border border-dashed border-b2 bg-bg p-8 text-center">
                <div>
                  <div className="mx-auto grid h-11 w-11 place-items-center rounded-xl bg-surface border border-b1 text-t2">
                    <FileCode2 size={20} aria-hidden="true" />
                  </div>
                  <h4 className="mt-4 text-sm font-semibold text-t1">No automatic rewrite generated</h4>
                  <p className="mx-auto mt-1.5 max-w-sm text-xs leading-relaxed text-t2">
                    The detected pairs did not meet conservative rewrite safety rules. You can still download the detailed review report.
                  </p>
                </div>
              </div>
            )}
          </main>

          <aside className="min-h-0 overflow-y-auto border-t border-b1 bg-bg p-5 lg:border-t-0 lg:border-l sm:p-6">
            <h3 className="text-sm font-semibold text-t1">Refactoring plan</h3>
            <p className="mt-1 text-xs leading-relaxed text-t2">
              Check the summary and optionally approve Type-4 candidates to include in the export.
            </p>

            <div className="mt-5 grid grid-cols-3 gap-2">
              <div className="rounded-lg border border-b1 bg-surface p-3">
                <div className="font-mono text-xl font-semibold text-emerald tabular-nums">{automaticChanges}</div>
                <div className="mt-1 text-[11px] font-medium text-t3">Automatic</div>
              </div>
              <div className="rounded-lg border border-b1 bg-surface p-3">
                <div className="font-mono text-xl font-semibold text-amber tabular-nums">{needsReview}</div>
                <div className="mt-1 text-[11px] font-medium text-t3">Review</div>
              </div>
              <div className="rounded-lg border border-violet/25 bg-violet/[.05] p-3">
                <div className="font-mono text-xl font-semibold text-violet tabular-nums">{candidates.length}</div>
                <div className="mt-1 text-[11px] font-medium text-t3">Type-4</div>
              </div>
            </div>

            {candidates.length > 0 && (
              <section className="mt-6">
                <div className="flex items-center justify-between gap-2">
                  <h4 className="text-xs font-semibold text-t1">Type-4 approvals</h4>
                  <span className="badge-type4">{approvedType4.length} selected</span>
                </div>
                <p className="mt-2 text-xs leading-relaxed text-t2">
                  Select candidates you approve. Same-file Python pairs can be proposed automatically; cross-file pairs are documented for manual review.
                </p>
                <div className="mt-3 space-y-2">
                  {candidates.map(candidate => {
                    const isApproved = approvedType4.includes(candidate.id)
                    const source = `${candidate.files?.[0] || 'Unknown file'} · L${candidate.lines?.[0]?.[0] || '?'}–${candidate.lines?.[0]?.[1] || '?'}`
                    const target = `${candidate.files?.[1] || 'Unknown file'} · L${candidate.lines?.[1]?.[0] || '?'}–${candidate.lines?.[1]?.[1] || '?'}`
                    return (
                      <label
                        key={candidate.id}
                        className={`block cursor-pointer rounded-lg border p-3 transition-colors ${
                          isApproved
                            ? 'border-violet/60 bg-violet/[.08]'
                            : 'border-b1 bg-surface hover:border-violet/45'
                        }`}
                      >
                        <span className="flex items-start gap-2.5">
                          <input
                            className="mt-0.5 h-4 w-4 accent-violet"
                            type="checkbox"
                            disabled={busy}
                            checked={isApproved}
                            onChange={() => toggleApproval(candidate.id)}
                          />
                          <span className="min-w-0">
                            <span className="block truncate font-mono text-xs text-t1">{source}</span>
                            <span className="mt-0.5 block truncate font-mono text-xs text-t2">→ {target}</span>
                            <span className={`mt-1.5 block text-[11px] ${candidate.eligible ? 'text-violet font-medium' : 'text-t3'}`}>
                              {candidate.eligible
                                ? 'Automatic proposal available after approval'
                                : 'Recorded for review — cross-file code is not rewritten automatically.'}
                            </span>
                          </span>
                        </span>
                      </label>
                    )
                  })}
                </div>
                <button
                  type="button"
                  onClick={onRefresh}
                  disabled={busy || approvedType4.length === 0}
                  aria-busy={busy || undefined}
                  className="btn btn-violet btn-sm mt-3 w-full justify-center"
                >
                  {busy && <Spinner size={13} strokeWidth={3.2} className="text-white" />}
                  {busy ? 'Updating preview…' : 'Apply selected decisions'}
                </button>
              </section>
            )}
          </aside>
        </div>

        <div className="flex flex-col-reverse gap-3 border-t border-b1 bg-bg px-5 py-3.5 sm:flex-row sm:items-center sm:justify-between sm:px-6">
          <p className="text-xs text-t2">Downloads contain a copy of your code; original uploaded files remain unchanged.</p>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={onClose} className="btn btn-ghost btn-sm">Cancel</button>
            <button
              type="button"
              onClick={onDownload}
              disabled={busy}
              aria-busy={busy || undefined}
              className="btn btn-primary btn-sm"
            >
              {busy ? <Spinner size={13} strokeWidth={3.2} className="text-white" /> : <Download size={14} aria-hidden="true" />}
              {busy ? 'Preparing ZIP…' : 'Download Improved Code'}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}

export default function Results() {
  const { jobResults, setPage, toast, getToken } = useApp()
  const [filter, setFilter] = useState('All')
  const [selectedFile, setSelectedFile] = useState(null)
  const [fullSource, setFullSource] = useState(null)
  const [buildingPackage, setBuildingPackage] = useState(false)
  const [refactorPreview, setRefactorPreview] = useState(null)
  const [approvedType4, setApprovedType4] = useState([])

  const pairs = useMemo(() => [...(jobResults?.clone_pairs || [])].sort((a, b) =>
    Number(b.clone_type === 'Type-4') - Number(a.clone_type === 'Type-4') || b.similarity - a.similarity
  ), [jobResults])

  const filesWithClones = useMemo(() => {
    const fileMap = new Map()

    pairs.forEach(p => {
      const candidates = [
        { file: p.file_a, lines: p.lines_a, type: p.clone_type },
        { file: p.file_b, lines: p.lines_b, type: p.clone_type },
      ]

      const seenFiles = new Set()
      candidates.forEach(({ file, type }) => {
        if (!file) return
        const norm = file.replace(/\\/g, '/')
        if (seenFiles.has(norm)) return
        seenFiles.add(norm)
        if (!fileMap.has(norm)) {
          const parts = norm.split('/')
          const name = parts[parts.length - 1]
          const dir = parts.length > 1 ? parts.slice(0, -1).join('/') + '/' : ''
          const ext = name.split('.').pop().toLowerCase()
          fileMap.set(norm, {
            path: norm,
            name,
            dir,
            ext: ext.toUpperCase(),
            cloneCount: 0,
            types: new Set(),
          })
        }
        const item = fileMap.get(norm)
        item.cloneCount++
        item.types.add(type)
      })
    })

    return Array.from(fileMap.values()).sort((a, b) => b.cloneCount - a.cloneCount)
  }, [pairs])

  const counts = TYPE_FILTERS.slice(1).reduce(
    (a, t) => ({ ...a, [t]: pairs.filter(p => p.clone_type === t).length }),
    {}
  )

  const filtered = useMemo(() => {
    return pairs.filter(p => {
      if (filter !== 'All' && p.clone_type !== filter) return false
      if (selectedFile) {
        const normA = (p.file_a || '').replace(/\\/g, '/')
        const normB = (p.file_b || '').replace(/\\/g, '/')
        if (normA !== selectedFile && normB !== selectedFile) return false
      }
      return true
    })
  }, [pairs, filter, selectedFile])

  if (!jobResults) {
    return (
      <div className="animate-fadeUp max-w-4xl mx-auto mt-10">
        <EmptyState
          icon={<FileCode2 size={22} strokeWidth={1.7} aria-hidden="true" />}
          title="No results selected"
          sub="Upload a folder or source files and run an analysis, or open a saved run from My Projects."
          action={
            <button type="button" onClick={() => setPage('upload')} className="btn btn-primary btn-sm">
              Upload Code
            </button>
          }
        />
      </div>
    )
  }

  const exportJSON = () => {
    const blob = new Blob([JSON.stringify(pairs, null, 2)], { type: 'application/json' })
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob)
    a.download = 'clone-results.json'; a.click()
  }

  const exportCSV = () => {
    const rows = [['file_a', 'lines_a', 'file_b', 'lines_b', 'type', 'similarity', 'cross_language']]
    pairs.forEach(p => rows.push([
      p.file_a,
      p.lines_a?.join('-'),
      p.file_b,
      p.lines_b?.join('-'),
      p.clone_type,
      p.similarity,
      p.cross_language,
    ]))
    const blob = new Blob([rows.map(r => r.join(',')).join('\n')], { type: 'text/csv' })
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob)
    a.download = 'clone-results.csv'; a.click()
  }

  const startRefactor = async () => {
    setBuildingPackage(true)
    try {
      setApprovedType4([])
      setRefactorPreview(await api.refactorPreview(jobResults.id, [], getToken()))
    } catch (error) {
      toast('Could not prepare refactor preview', error.message || 'Try again after analysis completes.', 'error')
    } finally {
      setBuildingPackage(false)
    }
  }

  const refreshRefactorPreview = async () => {
    setBuildingPackage(true)
    try {
      setRefactorPreview(await api.refactorPreview(jobResults.id, approvedType4, getToken()))
    } catch (error) {
      toast('Could not refresh refactor preview', error.message || 'Try again.', 'error')
    } finally {
      setBuildingPackage(false)
    }
  }

  const downloadImprovedCode = async () => {
    setBuildingPackage(true)
    try {
      const { blob, filename, changes } = await api.refactorPackage(jobResults.id, approvedType4, getToken())
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url; link.download = filename; link.click()
      URL.revokeObjectURL(url)
      toast(
        changes ? 'Improved code package downloaded' : 'Review package downloaded',
        changes
          ? `${changes} duplicate definition${changes === 1 ? '' : 's'} cleaned up. Run your tests before deploying.`
          : 'No code was rewritten automatically. Check the review report included in the ZIP.',
        changes ? 'success' : 'info'
      )
      setRefactorPreview(null)
    } catch (error) {
      toast('Could not build improved code package', error.message || 'Try again after analysis completes.', 'error')
    } finally {
      setBuildingPackage(false)
    }
  }

  return (
    <div className="animate-fadeUp space-y-6 max-w-6xl mx-auto">
      <AnalysisSummary result={jobResults} />

      {/* Files & Run Metrics */}
      <div className="grid grid-cols-1 md:grid-cols-12 gap-4">
        <div className="md:col-span-5 card p-5">
          <div className="flex items-center justify-between mb-2">
            <h2 className="card-title">Files Analyzed</h2>
            <span className="text-xs font-medium text-t3 bg-s2 px-2 py-0.5 rounded-full border border-b1 tabular-nums">
              {jobResults.files?.length || 0}
            </span>
          </div>
          <p className="text-xs text-t2 mb-3">Open any file to inspect its full source code.</p>
          <div className="max-h-44 overflow-auto divide-y divide-b1/60 -mx-1 px-1">
            {(jobResults.files || []).map(file => (
              <div key={file} className="flex items-center justify-between gap-2 py-2">
                <span className="text-xs font-mono text-t1 truncate" title={file}>{file}</span>
                <button
                  type="button"
                  onClick={() => setFullSource({ file })}
                  className="action-pill-view !h-7 !px-2 flex-shrink-0"
                  title={`View ${file}`}
                >
                  <Eye size={13} strokeWidth={1.9} aria-hidden="true" />
                  <span>View</span>
                </button>
              </div>
            ))}
          </div>
        </div>

        <div className="md:col-span-7 card p-5">
          <h2 className="card-title mb-4">Run Metrics</h2>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            {[
              { label: 'Fragments',      val: jobResults.total_fragments, color: '#2563eb' },
              { label: 'Clone Pairs',    val: jobResults.total_pairs,     color: '#7c3aed' },
              { label: 'Affected Files', val: filesWithClones.length,     color: '#059669' },
              { label: 'Runtime',        val: jobResults.runtime_seconds ? `${jobResults.runtime_seconds}s` : '—', color: '#d97706' },
            ].map(s => (
              <div key={s.label} className="p-3.5 bg-bg rounded-xl border border-b1 text-center">
                <div className="text-xl font-semibold font-mono tabular-nums" style={{ color: s.color }}>{s.val}</div>
                <div className="text-xs text-t2 mt-1">{s.label}</div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Affected Files filter cards */}
      <div className="card p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-b1 pb-3">
          <div className="flex items-center gap-2">
            <FolderOpen size={17} className="text-accent" aria-hidden="true" />
            <h2 className="card-title">
              Files With Clones ({filesWithClones.length})
            </h2>
          </div>

          <div className="flex items-center gap-2 text-xs">
            {selectedFile ? (
              <div className="flex items-center gap-2 bg-accent/10 px-3 py-1 rounded-full border border-accent/25">
                <span className="text-t2">
                  Filtered by: <strong className="font-mono text-emerald">{selectedFile}</strong>
                </span>
                <button
                  type="button"
                  onClick={() => setSelectedFile(null)}
                  className="text-t3 hover:text-rose transition-colors cursor-pointer"
                  aria-label="Clear file filter"
                >
                  <X size={14} aria-hidden="true" />
                </button>
              </div>
            ) : (
              <span className="text-t3">Click a file card to filter pairs below</span>
            )}
          </div>
        </div>

        {filesWithClones.length === 0 ? (
          <div className="py-6 text-center text-sm text-t2">
            No clone pairs were detected in these files.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3 max-h-64 overflow-y-auto pr-1">
            {filesWithClones.map(f => {
              const isSelected = selectedFile === f.path
              return (
                <div
                  key={f.path}
                  onClick={() => setSelectedFile(isSelected ? null : f.path)}
                  className={`p-3.5 rounded-xl border text-left cursor-pointer transition-all flex flex-col justify-between ${
                    isSelected
                      ? 'bg-accent/[.07] border-accent shadow-sm'
                      : 'bg-bg border-b1 hover:border-b2 hover:bg-s2/60'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2 mb-1.5">
                    <div className="flex items-center gap-2 min-w-0">
                      <span className="text-[10px] font-semibold font-mono px-1.5 py-0.5 rounded bg-surface text-emerald border border-b1">
                        {f.ext}
                      </span>
                      <span className="text-[13px] font-semibold text-t1 truncate" title={f.path}>
                        {f.name}
                      </span>
                    </div>

                    <span className="text-[11px] font-mono font-semibold px-2 py-0.5 rounded-full bg-accent/10 text-emerald whitespace-nowrap tabular-nums">
                      {f.cloneCount} pair{f.cloneCount > 1 ? 's' : ''}
                    </span>
                  </div>

                  <div className="text-xs font-mono text-t3 truncate mb-3" title={f.path}>
                    {f.dir && <span>{f.dir}</span>}
                    <span className="text-t2">{f.name}</span>
                  </div>

                  <div className="flex items-center justify-between pt-2 border-t border-b1/80">
                    <div className="flex gap-1.5 flex-wrap">
                      {Array.from(f.types).map(t => (
                        <span key={t} className="text-[10px] font-mono font-medium px-1.5 py-0.5 rounded bg-surface border border-b1 text-t2">
                          {t}
                        </span>
                      ))}
                    </div>

                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation()
                        copyToClipboard(f.path, toast)
                      }}
                      className="inline-flex items-center gap-1 text-xs font-medium text-t3 hover:text-emerald transition-colors cursor-pointer"
                      title="Copy file path"
                    >
                      <Copy size={12} aria-hidden="true" />
                      Copy
                    </button>
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </div>

      {/* Filter & Export toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex gap-2 flex-wrap items-center">
          {TYPE_FILTERS.map(t => {
            const cnt = t === 'All' ? pairs.length : counts[t]
            const active = filter === t
            const colors = {
              All:      '#0f172a',
              'Type-1': '#059669',
              'Type-2': '#2563eb',
              'Type-3': '#d97706',
              'Type-4': '#7c3aed',
            }
            return (
              <button
                key={t}
                type="button"
                onClick={() => setFilter(t)}
                className={`px-3 py-1.5 rounded-lg text-xs font-medium border transition-all cursor-pointer ${
                  active
                    ? 'text-white shadow-sm'
                    : 'bg-surface border-b1 text-t2 hover:text-t1 hover:border-b2'
                }`}
                style={active ? { background: colors[t], borderColor: colors[t] } : undefined}
              >
                {t} <span className={`font-mono ${active ? 'opacity-85' : 'text-t3'}`}>({cnt})</span>
              </button>
            )
          })}

          {selectedFile && (
            <button
              type="button"
              onClick={() => setSelectedFile(null)}
              className="text-xs font-medium text-rose hover:underline ml-1 cursor-pointer"
            >
              Clear filter
            </button>
          )}
        </div>

        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={exportJSON} className="btn btn-ghost btn-sm">
            <Download size={13} aria-hidden="true" />
            JSON
          </button>
          <button type="button" onClick={exportCSV} className="btn btn-ghost btn-sm">
            <Download size={13} aria-hidden="true" />
            CSV
          </button>
          <button
            type="button"
            onClick={startRefactor}
            disabled={buildingPackage}
            aria-busy={buildingPackage || undefined}
            className="btn btn-ghost btn-sm"
          >
            {buildingPackage ? <Spinner size={13} strokeWidth={3.2} /> : <WandSparkles size={13} aria-hidden="true" />}
            {buildingPackage ? 'Preparing…' : 'Refactor Code'}
          </button>
          <button type="button" onClick={() => setPage('upload')} className="btn btn-primary btn-sm">
            <Plus size={14} strokeWidth={2.2} aria-hidden="true" />
            New Analysis
          </button>
        </div>
      </div>

      {/* Clone pair cards */}
      {filtered.length === 0 ? (
        <div className="card p-12 text-center text-sm text-t2">
          No clone pairs match the selected filters.
        </div>
      ) : (
        <div className="space-y-3.5">
          {filtered.map((pair, i) => (
            <ClonePairCard
              key={pair.id || i}
              pair={pair}
              index={i}
              defaultOpen={i === 0}
              toast={toast}
              onViewFull={setFullSource}
            />
          ))}
        </div>
      )}

      {fullSource && (
        <FullSourceDialog
          key={`${jobResults.id}:${fullSource.file}`}
          jobId={jobResults.id}
          token={getToken()}
          {...fullSource}
          onClose={() => setFullSource(null)}
        />
      )}

      {refactorPreview && (
        <RefactorPreviewDialog
          preview={refactorPreview}
          approvedType4={approvedType4}
          setApprovedType4={setApprovedType4}
          onRefresh={refreshRefactorPreview}
          onDownload={downloadImprovedCode}
          onClose={() => setRefactorPreview(null)}
          busy={buildingPackage}
        />
      )}
    </div>
  )
}
