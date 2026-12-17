import { useState, useMemo } from 'react'
import { useApp } from '../context/AppContext'
import { Badge, EmptyState } from '../components/UI'
import CodeViewer from '../components/CodeViewer'
import FullSourceDialog from '../components/FullSourceDialog'
import AnalysisSummary from '../components/AnalysisSummary'
import { CLONE_TYPE_META, BADGE_CLASS } from '../utils/data'
import { api } from '../utils/api'
import { FileCode2, Folder, WandSparkles, X } from 'lucide-react'

const TYPE_FILTERS = ['All', 'Type-1', 'Type-2', 'Type-3', 'Type-4']

function buildLines(code, startLine) {
  if (!code) return []
  return code.split('\n').map((text, i) => ({ n: startLine + i, text }))
}

function copyToClipboard(text, toast) {
  if (navigator.clipboard) {
    navigator.clipboard.writeText(text)
    toast?.('Path copied to clipboard', text, 'info')
  }
}

function ClonePairCard({ pair, index, defaultOpen, toast, onViewFull }) {
  const [open, setOpen] = useState(defaultOpen)
  const meta   = CLONE_TYPE_META[pair.clone_type] || CLONE_TYPE_META['Type-4']
  const pct    = Math.round((pair.similarity || 0) * 100)
  const scoreLabel = pair.clone_type === 'Type-4' ? 'Model score' : 'Structural similarity'
  const langA  = pair.file_a?.endsWith('.py') ? 'Python' : pair.file_a?.endsWith('.java') ? 'Java' : ''
  const langB  = pair.file_b?.endsWith('.py') ? 'Python' : pair.file_b?.endsWith('.java') ? 'Java' : ''
  const isSameFile = pair.file_a === pair.file_b

  const linesA = pair.code_lines_a?.length
    ? pair.code_lines_a
    : buildLines(pair.code_a, pair.lines_a?.[0] ?? 1)
  const linesB = pair.code_lines_b?.length
    ? pair.code_lines_b
    : buildLines(pair.code_b, pair.lines_b?.[0] ?? 1)

  return (
    <div className="card overflow-hidden transition-all" style={open ? { outline: '1px solid ' + meta.color + '44' } : {}}>
      {/* Header */}
      <button
        onClick={() => setOpen(o => !o)}
        className="w-full flex items-center gap-3 sm:gap-4 px-4 sm:px-5 py-3.5 hover:bg-s2/60 transition-colors text-left"
      >
        <span className="text-[11px] font-mono text-t3 w-6 flex-shrink-0">#{index + 1}</span>
        <Badge type={BADGE_CLASS[pair.clone_type] || 'blue'}>{pair.clone_type}</Badge>

        <div className="flex-1 min-w-0 space-y-1">
          {/* File Paths Display */}
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs font-mono text-t1">
            {/* File A */}
            <span className="inline-flex items-center gap-1 bg-s2/80 px-2 py-0.5 rounded border border-b1/60 max-w-[280px] sm:max-w-none">
              <Folder size={13} className="shrink-0 text-t3 opacity-70" aria-hidden="true" />
              <span className="font-semibold truncate text-t1" title={pair.file_a}>{pair.file_a}</span>
              <span className="text-accent text-[10px] whitespace-nowrap">L{pair.lines_a?.[0]}–{pair.lines_a?.[1]}</span>
            </span>

            <span className="text-t3 font-bold">↔</span>

            {/* File B */}
            <span className="inline-flex items-center gap-1 bg-s2/80 px-2 py-0.5 rounded border border-b1/60 max-w-[280px] sm:max-w-none">
              <Folder size={13} className="shrink-0 text-t3 opacity-70" aria-hidden="true" />
              <span className="font-semibold truncate text-t1" title={pair.file_b}>{pair.file_b}</span>
              <span className="text-accent text-[10px] whitespace-nowrap">L{pair.lines_b?.[0]}–{pair.lines_b?.[1]}</span>
            </span>

            {isSameFile && (
              <span className="text-[9px] font-mono font-bold px-1.5 py-0.5 rounded bg-amber/15 text-amber border border-amber/30">
                Same File Clone
              </span>
            )}
          </div>

          {pair.description && (
            <div className="text-[10px] text-t3 font-mono truncate">{pair.description}</div>
          )}
        </div>

        {pair.cross_language && <Badge type="blue">Cross-lang</Badge>}

        {/* Similarity Score */}
        <div className="flex items-center gap-2 flex-shrink-0" title={`${scoreLabel}; not detection accuracy`}>
          <div className="hidden sm:block w-16 h-1.5 bg-s3 rounded-full overflow-hidden">
            <div className="h-full rounded-full" style={{ width: pct + '%', background: meta.color }}/>
          </div>
          <span className="text-xs font-bold font-mono w-9 text-right" style={{ color: meta.color }}>
            {pct}%
          </span>
        </div>

        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor"
          strokeWidth="2" strokeLinecap="round"
          className={'text-t3 flex-shrink-0 transition-transform ' + (open ? 'rotate-180' : '')}>
          <polyline points="6 9 12 15 18 9"/>
        </svg>
      </button>

      {/* Code view */}
      {open && (
        <div className="border-t border-b1">
          {/* Type banner */}
          <div className="flex flex-wrap items-center justify-between gap-2 px-4 sm:px-5 py-2 bg-s2 border-b border-b1">
            <div className="flex items-center gap-2">
              <div className="w-1.5 h-1.5 rounded-full flex-shrink-0" style={{ background: meta.color }}/>
              <span className="text-[10px] font-mono">
                <strong style={{ color: meta.color }}>{pair.clone_type} · {meta.label}: </strong>
                <span className="text-t3">{meta.desc}</span>
              </span>
            </div>

            <div className="flex items-center gap-3 text-[10px] font-mono text-t3">
              <button
                type="button"
                onClick={() => copyToClipboard(pair.file_a, toast)}
                className="hover:text-accent transition-colors"
                title="Copy File A path"
              >
                Copy Path A
              </button>
              <span>·</span>
              <button
                type="button"
                onClick={() => copyToClipboard(pair.file_b, toast)}
                className="hover:text-accent transition-colors"
                title="Copy File B path"
              >
                Copy Path B
              </button>
            </div>
          </div>

          {/* Side-by-side code diff */}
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

          {/* Footer */}
          <div className="flex flex-wrap gap-4 sm:gap-6 px-4 sm:px-5 py-2 bg-s2 border-t border-b1 text-[10px] font-mono text-t3">
            <span>Clone lines: <strong className="text-t2">{pair.clone_lines_a?.length ?? 0} (A) · {pair.clone_lines_b?.length ?? 0} (B)</strong></span>
            <span>{scoreLabel}: <strong style={{ color: meta.color }}>{pct}%</strong></span>
            <span>Token sim: <strong className="text-t2">{pair.token_sim != null ? Math.round(pair.token_sim * 100) + '%' : '—'}</strong></span>
            {pair.cross_language && <span className="text-accent font-semibold">Cross-language detected</span>}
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
    <div className="fixed inset-0 z-[140] flex items-center justify-center bg-[#142033]/55 p-3 backdrop-blur-sm sm:p-6" role="dialog" aria-modal="true" aria-labelledby="refactor-preview-title">
      <div className="flex h-[min(860px,calc(100dvh-1.5rem))] w-full max-w-6xl flex-col overflow-hidden rounded-2xl border border-b1 bg-surface shadow-[0_32px_100px_rgba(20,32,51,.28)] sm:h-[min(860px,calc(100dvh-3rem))]">
        <div className="flex items-start justify-between gap-4 border-b border-b1 bg-[#fbfbf8] px-5 py-4 sm:px-6">
          <div className="flex min-w-0 gap-3">
            <div className="mt-0.5 grid h-9 w-9 shrink-0 place-items-center rounded-xl border border-accent/30 bg-accent/10 text-accent"><WandSparkles size={18} aria-hidden="true" /></div>
            <div>
              <p className="text-[10px] font-bold uppercase tracking-[.16em] text-accent">Refactoring workspace</p>
              <h2 id="refactor-preview-title" className="mt-0.5 text-lg font-semibold text-t1">Review improved code</h2>
              <p className="mt-1 text-xs text-t2">Automatic changes are shown below. Type‑4 decisions remain entirely under your control.</p>
            </div>
          </div>
          <button onClick={onClose} className="grid h-9 w-9 shrink-0 place-items-center rounded-lg border border-b1 text-t3 transition-colors hover:border-b2 hover:bg-s2 hover:text-t1" aria-label="Close refactor preview"><X size={17} aria-hidden="true" /></button>
        </div>

        <div className="grid min-h-0 flex-1 lg:grid-cols-[minmax(0,1fr)_340px]">
          <main className="min-h-0 overflow-y-auto p-5 sm:p-6">
            <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 className="text-sm font-semibold text-t1">Improved code preview</h3>
                <p className="mt-1 text-xs text-t3">Only files with a generated change are listed here.</p>
              </div>
              {files.length > 1 && <select value={selected?.filename || ''} onChange={e => setSelectedFile(e.target.value)} className="max-w-full rounded-lg border border-b1 bg-s2 px-3 py-2 text-xs font-mono text-t2 outline-none focus:border-accent">{files.map(file => <option key={file.filename} value={file.filename}>{file.filename}</option>)}</select>}
            </div>
            {selected ? (
              <div className="overflow-hidden rounded-xl border border-[#29364a] bg-[#0a0f16]">
                <div className="flex items-center gap-2 border-b border-[#29364a] bg-[#101721] px-4 py-2.5">
                  <span className="h-2 w-2 rounded-full bg-success" />
                  <span className="min-w-0 truncate font-mono text-xs text-t2">{selected.filename}</span>
                  <span className="ml-auto shrink-0 text-[10px] font-medium text-success">REFINED</span>
                </div>
                <pre className="min-h-[320px] max-h-[calc(100dvh-330px)] overflow-auto p-4 font-mono text-xs leading-6 text-slate-200 whitespace-pre-wrap sm:p-5">{selected.content}</pre>
              </div>
            ) : (
              <div className="grid min-h-[340px] place-items-center rounded-xl border border-dashed border-b1 bg-s2 p-8 text-center">
                <div>
                  <div className="mx-auto grid h-11 w-11 place-items-center rounded-xl bg-s2 text-t3"><FileCode2 size={20} aria-hidden="true" /></div>
                  <h4 className="mt-4 text-sm font-semibold text-t1">No safe rewrite is ready</h4>
                  <p className="mx-auto mt-2 max-w-sm text-xs leading-5 text-t3">The detected pairs do not meet the current structural safety rules. You can still download the review report.</p>
                </div>
              </div>
            )}
          </main>

          <aside className="min-h-0 overflow-y-auto border-t border-b1 bg-[#fbfbf8] p-5 lg:border-t-0 lg:border-l sm:p-6">
            <h3 className="text-sm font-semibold text-t1">Refactoring plan</h3>
            <p className="mt-1 text-xs leading-5 text-t3">Review the summary, then approve any semantic candidates you want included.</p>

            <div className="mt-5 grid grid-cols-3 gap-2">
              <div className="rounded-lg border border-b1 bg-surface p-3">
                <div className="font-mono text-xl font-semibold text-accent">{automaticChanges}</div>
                <div className="mt-1 text-[9px] font-bold uppercase tracking-[.1em] text-t3">Automatic</div>
              </div>
              <div className="rounded-lg border border-b1 bg-surface p-3">
                <div className="font-mono text-xl font-semibold text-amber">{needsReview}</div>
                <div className="mt-1 text-[9px] font-bold uppercase tracking-[.1em] text-t3">Review</div>
              </div>
              <div className="rounded-lg border border-violet/25 bg-violet/5 p-3">
                <div className="font-mono text-xl font-semibold text-violet">{candidates.length}</div>
                <div className="mt-1 text-[9px] font-bold uppercase tracking-[.1em] text-t3">Type‑4</div>
              </div>
            </div>

            {candidates.length > 0 && (
              <section className="mt-6">
                <div className="flex items-center justify-between gap-2">
                  <h4 className="text-xs font-semibold text-t1">Type‑4 approvals</h4>
                  <span className="badge-type4">{approvedType4.length} selected</span>
                </div>
                <p className="mt-2 text-[11px] leading-5 text-t3">Select the exact candidates you approve. Same-file Python candidates can be proposed automatically; cross-file candidates are recorded for review instead of being changed unsafely.</p>
                <div className="mt-3 space-y-2">
                  {candidates.map(candidate => {
                    const isApproved = approvedType4.includes(candidate.id)
                    const source = `${candidate.files?.[0] || 'Unknown file'} · L${candidate.lines?.[0]?.[0] || '?'}–${candidate.lines?.[0]?.[1] || '?'}`
                    const target = `${candidate.files?.[1] || 'Unknown file'} · L${candidate.lines?.[1]?.[0] || '?'}–${candidate.lines?.[1]?.[1] || '?'}`
                    return (
                      <label key={candidate.id} className={'block cursor-pointer rounded-lg border p-3 transition-colors ' + (isApproved ? 'border-violet/60 bg-violet/10' : 'border-b1 bg-surface hover:border-violet/45')}>
                        <span className="flex items-start gap-3">
                          <input className="mt-0.5 h-4 w-4 accent-violet" type="checkbox" disabled={busy} checked={isApproved} onChange={() => toggleApproval(candidate.id)} />
                          <span className="min-w-0">
                            <span className="block truncate font-mono text-[11px] text-t2">{source}</span>
                            <span className="mt-1 block truncate font-mono text-[11px] text-t3">→ {target}</span>
                            <span className={'mt-2 block text-[10px] ' + (candidate.eligible ? 'text-violet' : 'text-t3')}>{candidate.eligible ? 'Automatic proposal available after approval' : 'Approval recorded for review — cross-file code is not rewritten automatically.'}</span>
                          </span>
                        </span>
                      </label>
                    )
                  })}
                </div>
                <button onClick={onRefresh} disabled={busy || approvedType4.length === 0} className="btn btn-violet btn-sm mt-3 w-full justify-center">{busy ? 'Updating decisions…' : 'Apply selected decisions'}</button>
              </section>
            )}
          </aside>
        </div>

        <div className="flex flex-col-reverse gap-3 border-t border-b1 bg-[#fbfbf8] px-5 py-3.5 sm:flex-row sm:items-center sm:justify-between sm:px-6">
          <p className="text-[11px] text-t3">Downloads contain a copy of your code; your uploaded files remain unchanged.</p>
          <div className="flex justify-end gap-2">
            <button onClick={onClose} className="btn btn-ghost btn-sm">Cancel</button>
            <button onClick={onDownload} disabled={busy} className="btn btn-primary btn-sm">{busy ? 'Preparing ZIP…' : 'Download improved code'}</button>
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

  // Extract all files with clones with their paths & metadata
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
        // A pair inside one file counts once in that file's summary.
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

  // Filter pairs by clone type and by selected file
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
          icon={<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round"><path d="M9 3H5a2 2 0 00-2 2v4m6-6h10a2 2 0 012 2v4M9 3v18m0 0h10a2 2 0 002-2V9M9 21H5a2 2 0 01-2-2V9m0 0h18"/></svg>}
          title="No results to display"
          sub="Upload a folder or source files and run an analysis to view clone detection results here."
          action={<button onClick={() => setPage('upload')} className="btn btn-primary btn-sm">Upload Folder / Code</button>}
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
    const rows = [['file_a','lines_a','file_b','lines_b','type','similarity','cross_language']]
    pairs.forEach(p => rows.push([
      p.file_a,
      p.lines_a?.join('-'),
      p.file_b,
      p.lines_b?.join('-'),
      p.clone_type,
      p.similarity,
      p.cross_language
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
          ? `${changes} conservative duplicate definition${changes === 1 ? '' : 's'} removed. Run your tests before using it.`
          : 'No clones were removed automatically. Review the refactor report included in the package.',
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
      {/* Metrics Row */}
      <div className="grid grid-cols-1 md:grid-cols-12 gap-4">
        <div className="md:col-span-5 card p-5">
          <div className="card-title mb-3">Files analyzed: {jobResults.files?.length || 0}</div>
          <p className="text-xs text-t3 mb-3">Browse the source files included in this analysis.</p>
          <div className="max-h-40 overflow-auto space-y-2">
            {(jobResults.files || []).map(file => (
              <button key={file} onClick={() => setFullSource({ file })}
                className="block text-xs font-mono text-accent text-left break-all hover:underline">
                {file} · View full code
              </button>
            ))}
          </div>
        </div>

        <div className="md:col-span-7 card p-5">
          <div className="card-title mb-4">Analysis Summary</div>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            {[
              { label: 'Fragments Analyzed', val: jobResults.total_fragments, color: '#2563eb' },
              { label: 'Clone Pairs Found', val: jobResults.total_pairs, color: '#7c3aed' },
              { label: 'Files Having Clones', val: filesWithClones.length, color: '#059669' },
              { label: 'Runtime', val: jobResults.runtime_seconds ? jobResults.runtime_seconds + 's' : '—', color: '#d97706' },
            ].map(s => (
              <div key={s.label} className="p-3 bg-s2 rounded-xl border border-b1 text-center">
                <div className="text-xl font-bold font-mono" style={{ color: s.color }}>{s.val}</div>
                <div className="text-[10px] text-t3 font-mono mt-0.5">{s.label}</div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Files Having Clones Section */}
      <div className="card p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-b1 pb-3">
          <div className="flex items-center gap-2">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" className="text-accent">
              <path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/>
            </svg>
            <span className="text-xs font-bold font-mono uppercase tracking-wider text-t1">
              Files With Clones ({filesWithClones.length})
            </span>
          </div>

          <div className="flex items-center gap-2 text-[11px] font-mono">
            {selectedFile ? (
              <div className="flex items-center gap-2 bg-accent/10 px-2.5 py-1 rounded-lg border border-accent/25">
                <span className="text-t2">Filtered by: <strong className="text-accent">{selectedFile}</strong></span>
                <button
                  onClick={() => setSelectedFile(null)}
                  className="text-t3 hover:text-rose transition-colors font-bold px-1"
                >
                  <X size={13} aria-hidden="true" />
                </button>
              </div>
            ) : (
              <span className="text-t3">Click any file to filter clone pairs</span>
            )}
          </div>
        </div>

        {filesWithClones.length === 0 ? (
          <div className="p-6 text-center text-xs text-t3 font-mono">
            No clone pairs were detected among the analysed files.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2.5 max-h-64 overflow-y-auto pr-1">
            {filesWithClones.map(f => {
              const isSelected = selectedFile === f.path
              return (
                <div
                  key={f.path}
                  onClick={() => setSelectedFile(isSelected ? null : f.path)}
                  className={`p-3 rounded-xl border text-left cursor-pointer transition-all flex flex-col justify-between ${
                    isSelected
                      ? 'bg-accent/10 border-accent shadow-sm'
                      : 'bg-s2/70 border-b1 hover:border-b2 hover:bg-s3/60'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2 mb-1.5">
                    <div className="flex items-center gap-1.5 min-w-0">
                      <span className="text-[9px] font-bold font-mono px-1.5 py-0.5 rounded bg-s3 text-accent border border-b1">
                        {f.ext}
                      </span>
                      <span className="text-xs font-semibold text-t1 truncate" title={f.path}>
                        {f.name}
                      </span>
                    </div>

                    <span className="text-[10px] font-mono font-bold px-2 py-0.5 rounded-full bg-accent/15 text-accent whitespace-nowrap">
                      {f.cloneCount} pair{f.cloneCount > 1 ? 's' : ''}
                    </span>
                  </div>

                  {/* Relative File Path */}
                  <div className="text-[10px] font-mono text-t3 truncate mb-2.5" title={f.path}>
                    {f.dir ? <span className="opacity-70">{f.dir}</span> : ''}
                    <span className="text-t2 font-medium">{f.name}</span>
                  </div>

                  <div className="flex items-center justify-between text-[9px] font-mono pt-1.5 border-t border-b1/60">
                    <div className="flex gap-1">
                      {Array.from(f.types).map(t => (
                        <span key={t} className="px-1 py-0.5 rounded bg-s3 text-t3 font-semibold">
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
                      className="text-t3 hover:text-accent transition-colors"
                      title="Copy file path"
                    >
                      Copy Path
                    </button>
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </div>

      {/* Filter and Export Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex gap-2 flex-wrap items-center">
          {TYPE_FILTERS.map(t => {
            const cnt = t === 'All' ? pairs.length : counts[t]
            const active = filter === t
            const colors = {
              All: '#2563eb',
              'Type-1': '#059669',
              'Type-2': '#2563eb',
              'Type-3': '#d97706',
              'Type-4': '#7c3aed',
            }
            return (
              <button
                key={t}
                onClick={() => setFilter(t)}
                className={'px-3 py-1.5 rounded-lg text-xs font-semibold font-mono border transition-all ' +
                  (active ? 'text-white' : 'border-b1 text-t3 hover:text-t2 hover:border-b2')}
                style={active ? { background: colors[t], borderColor: colors[t] } : {}}
              >
                {t} <span className="opacity-70">({cnt})</span>
              </button>
            )
          })}

          {selectedFile && (
            <button
              onClick={() => setSelectedFile(null)}
              className="text-xs font-mono text-rose hover:underline ml-2"
            >
              Clear file filter
            </button>
          )}
        </div>

        <div className="flex gap-2">
          <button onClick={exportJSON} className="btn btn-ghost btn-sm">Export JSON</button>
          <button onClick={exportCSV} className="btn btn-ghost btn-sm">Export CSV</button>
          <button onClick={startRefactor} disabled={buildingPackage} className="btn btn-ghost btn-sm">
            {buildingPackage ? 'Preparing refactor…' : 'Refactor Code'}
          </button>
          <button onClick={() => setPage('upload')} className="btn btn-primary btn-sm">New Analysis</button>
        </div>
      </div>

      {/* Clone Pairs Cards */}
      {filtered.length === 0 ? (
        <div className="card p-12 text-center text-sm font-mono text-t3">
          No clone pairs match the selected filters.
        </div>
      ) : (
        <div className="space-y-3">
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
      {fullSource && <FullSourceDialog key={`${jobResults.id}:${fullSource.file}`}
        jobId={jobResults.id} token={getToken()} {...fullSource} onClose={() => setFullSource(null)} />}
      {refactorPreview && <RefactorPreviewDialog
        preview={refactorPreview}
        approvedType4={approvedType4}
        setApprovedType4={setApprovedType4}
        onRefresh={refreshRefactorPreview}
        onDownload={downloadImprovedCode}
        onClose={() => setRefactorPreview(null)}
        busy={buildingPackage}
      />}
    </div>
  )
}
