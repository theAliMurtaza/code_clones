import { useState, useCallback, useRef } from 'react'
import { useApp } from '../context/AppContext'
import { api } from '../utils/api'
import { Spinner } from '../components/UI'
import { SUPPORTED_EXTS } from '../utils/data'
import { beginActivity } from '../utils/activity'
import {
  CheckCircle2,
  FileCode2,
  FolderOpen,
  FolderSearch,
  GitBranch,
  Info,
  Link2,
  Search,
  SlidersHorizontal,
  Trash2,
  UploadCloud,
  X,
} from 'lucide-react'

function formatBytes(bytes) {
  if (bytes == null) return ''
  return bytes > 1024 ? `${(bytes / 1024).toFixed(1)} KB` : `${bytes} B`
}

// Recursively traverse directory entries from drag-and-drop
async function getFilesFromDataTransfer(items) {
  const filesWithPaths = []
  async function traverseEntry(entry, currentPath = '') {
    if (entry.isFile) {
      const file = await new Promise((resolve, reject) => entry.file(resolve, reject))
      const relPath = currentPath ? `${currentPath}/${file.name}` : file.name
      filesWithPaths.push({ file, path: relPath })
    } else if (entry.isDirectory) {
      const dirReader = entry.createReader()
      const entries = await new Promise((resolve, reject) => {
        const result = []
        const readBatch = () => {
          dirReader.readEntries((batch) => {
            if (!batch || batch.length === 0) {
              resolve(result)
            } else {
              result.push(...batch)
              readBatch()
            }
          }, reject)
        }
        readBatch()
      })
      const nextPath = currentPath ? `${currentPath}/${entry.name}` : entry.name
      for (const child of entries) {
        await traverseEntry(child, nextPath)
      }
    }
  }

  const entries = []
  for (let i = 0; i < items.length; i++) {
    const item = items[i]
    if (item.webkitGetAsEntry) {
      const entry = item.webkitGetAsEntry()
      if (entry) entries.push(entry)
    } else if (item.getAsFile) {
      const file = item.getAsFile()
      if (file) filesWithPaths.push({ file, path: file.name })
    }
  }

  for (const entry of entries) {
    await traverseEntry(entry)
  }

  return filesWithPaths
}

export default function Upload() {
  const {
    uploadedFiles, setUploadedFiles,
    threshold, setThreshold,
    setCurrentJobId, setJobProgress,
    setPage, toast, getToken,
    isAuthed, openAuthModal,
  } = useApp()

  const [inputTab, setInputTab] = useState('upload') // 'upload' | 'git' | 'local'
  const [localFolderPath, setLocalFolderPath] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [isDragging, setIsDragging] = useState(false)
  const [extractStats, setExtractStats] = useState(null)

  // Public Git Repository state
  const [gitUrl, setGitUrl] = useState('')
  const [gitBranch, setGitBranch] = useState('')
  const [gitSubpath, setGitSubpath] = useState('')
  const [isExtractingGit, setIsExtractingGit] = useState(false)
  const [gitExtractResult, setGitExtractResult] = useState(null) // { repo_name, provider, branch, subpath, skipped_count, truncated, files: [...] }
  const [gitSelectedFiles, setGitSelectedFiles] = useState([])

  const fileInputRef = useRef(null)
  const folderInputRef = useRef(null)

  const processAndAddFiles = useCallback((items, folderHint = '') => {
    let rawList = []
    if (items.length && items[0].file) {
      rawList = items.map(item => ({
        raw: item.file,
        path: (item.path || item.file.webkitRelativePath || item.file.name).replace(/\\/g, '/'),
      }))
    } else {
      rawList = Array.from(items).map(f => ({
        raw: f,
        path: (f.webkitRelativePath || f.name).replace(/\\/g, '/'),
      }))
    }

    let codeCount = 0
    let skippedCount = 0
    const added = []

    for (const item of rawList) {
      const f = item.raw
      const p = item.path.replace(/^\/+/, '')
      const ext = p.split('.').pop().toLowerCase()
      const isCode = SUPPORTED_EXTS.some(e => p.toLowerCase().endsWith(e.toLowerCase()))

      if (isCode) {
        codeCount++
        const parts = p.split('/')
        const name = parts[parts.length - 1]
        const dir = parts.length > 1 ? parts.slice(0, -1).join('/') + '/' : ''
        added.push({
          name,
          path: p,
          dir,
          size: formatBytes(f.size),
          ext: ext.toUpperCase(),
          valid: true,
          raw: f,
        })
      } else {
        skippedCount++
      }
    }

    if (added.length === 0) {
      toast(
        'No supported source files found',
        `Supported formats: ${SUPPORTED_EXTS.join(', ')}.`,
        'warn'
      )
      return
    }

    setUploadedFiles(prev => {
      const existing = new Set(prev.map(x => x.path || x.name))
      const fresh = added.filter(x => {
        if (existing.has(x.path)) return false
        existing.add(x.path)
        return true
      })
      return [...prev, ...fresh]
    })

    const folderName = folderHint || (added[0]?.path?.includes('/') ? added[0].path.split('/')[0] : '')
    setExtractStats({
      total: rawList.length,
      codeCount,
      skippedCount,
      folderName,
    })

    if (skippedCount > 0) {
      toast(
        `Added ${codeCount} source file${codeCount === 1 ? '' : 's'}`,
        `Skipped ${skippedCount} non-source file${skippedCount === 1 ? '' : 's'}.`,
        'success'
      )
    } else {
      toast(
        `Added ${codeCount} source file${codeCount === 1 ? '' : 's'}`,
        'Ready to run clone detection.',
        'success'
      )
    }

    if (!isAuthed) {
      openAuthModal('login')
    }
  }, [setUploadedFiles, toast, isAuthed, openAuthModal])

  const onDrop = useCallback(async (e) => {
    e.preventDefault()
    setIsDragging(false)
    if (e.dataTransfer.items && e.dataTransfer.items.length > 0) {
      const finish = beginActivity('Reading folder contents…')
      try {
        const filesWithPaths = await getFilesFromDataTransfer(e.dataTransfer.items)
        if (filesWithPaths.length > 0) {
          processAndAddFiles(filesWithPaths, 'Dropped Folder')
          return
        }
      } catch (err) {
        toast('Could not read folder', err.message || 'Please select the folder again.', 'error')
        return
      } finally {
        finish()
      }
    }
    if (e.dataTransfer.files?.length > 0) {
      processAndAddFiles(e.dataTransfer.files)
    }
  }, [processAndAddFiles, toast])

  const removeFile = (i) => {
    setUploadedFiles(p => p.filter((_, j) => j !== i))
  }

  const clearAllFiles = () => {
    setUploadedFiles([])
    setExtractStats(null)
  }

  const executeDetection = async (authToken) => {
    const valid = uploadedFiles.filter(f => f.valid)
    if (valid.length === 0) {
      toast('No source files selected', `Add ${SUPPORTED_EXTS.join(', ')} files first.`, 'warn')
      return
    }
    const token = authToken || getToken()
    if (!token) {
      openAuthModal('login', () => executeDetection())
      return
    }

    setIsSubmitting(true)
    try {
      const rawFiles = valid.map(f => f.raw)
      const filePaths = valid.map(f => f.path || f.name)
      const res = await api.detect(rawFiles, threshold, token, filePaths)
      setCurrentJobId(res.job_id)
      setJobProgress(null)
      setPage('detection')
    } catch (err) {
      toast('Could not start analysis', err.message, 'error')
    } finally {
      setIsSubmitting(false)
    }
  }

  const runAnalysis = async () => {
    const valid = uploadedFiles.filter(f => f.valid)
    if (valid.length === 0) {
      toast('No source files selected', `Add ${SUPPORTED_EXTS.join(', ')} files first.`, 'warn')
      return
    }
    if (!isAuthed) {
      toast('Sign in required', 'Sign in or create an account to run an analysis.', 'info')
      openAuthModal('login', () => executeDetection())
      return
    }
    executeDetection()
  }

  const resetGitPreview = () => {
    setGitExtractResult(null)
    setGitSelectedFiles([])
  }

  const handleGitUrlChange = (value) => {
    setGitUrl(value)
    if (gitExtractResult) resetGitPreview()
  }

  const extractGitFiles = async (authToken) => {
    const trimmedUrl = gitUrl.trim()
    if (!trimmedUrl) {
      toast('Repository URL required', 'Paste a public GitHub, GitLab, Bitbucket, or HTTPS Git URL.', 'warn')
      return
    }
    const token = authToken || getToken()
    if (!token) {
      toast('Sign in required', 'Sign in to extract files from a public Git repository.', 'info')
      openAuthModal('login', () => extractGitFiles())
      return
    }

    setIsExtractingGit(true)
    try {
      const res = await api.extractGitRepo(
        {
          repoUrl: trimmedUrl,
          branch: gitBranch.trim(),
          subpath: gitSubpath.trim(),
        },
        token
      )
      setGitExtractResult(res)
      setGitSelectedFiles(res.files || [])
      toast(
        `Extracted ${res.file_count} coding file${res.file_count === 1 ? '' : 's'}`,
        `From ${res.repo_name}${res.skipped_count ? ` (${res.skipped_count} non-source skipped)` : ''}.`,
        'success'
      )
    } catch (err) {
      toast('Repository extraction failed', err.message || 'Check that the repository URL is public and valid.', 'error')
    } finally {
      setIsExtractingGit(false)
    }
  }

  const runGitRepoAnalysis = async (authToken) => {
    const trimmedUrl = gitUrl.trim()
    if (!trimmedUrl) {
      toast('Repository URL required', 'Enter a public Git repository URL first.', 'warn')
      return
    }
    if (gitExtractResult && gitSelectedFiles.length === 0) {
      toast('No files selected', 'Extract again or keep at least one coding file selected.', 'warn')
      return
    }
    const token = authToken || getToken()
    if (!token) {
      toast('Sign in required', 'Sign in to run clone detection on a public Git repository.', 'info')
      openAuthModal('login', () => runGitRepoAnalysis())
      return
    }

    setIsSubmitting(true)
    try {
      const includePaths =
        gitExtractResult && gitSelectedFiles.length < gitExtractResult.files.length
          ? gitSelectedFiles.map(f => f.path)
          : null

      const res = await api.detectGitRepo(
        {
          repoUrl: trimmedUrl,
          branch: gitBranch.trim(),
          subpath: gitSubpath.trim(),
          threshold,
          includePaths,
        },
        token
      )
      setCurrentJobId(res.job_id)
      setJobProgress(null)
      setPage('detection')
    } catch (err) {
      toast('Repository analysis failed', err.message, 'error')
    } finally {
      setIsSubmitting(false)
    }
  }

  const removeGitFile = (path) => {
    setGitSelectedFiles(prev => prev.filter(f => f.path !== path))
  }

  const runLocalFolderAnalysis = async () => {
    const trimmed = localFolderPath.trim()
    if (!trimmed) {
      toast('Folder path required', 'Enter a local directory path to scan.', 'warn')
      return
    }
    const token = getToken()
    if (!token) {
      toast('Sign in required', 'Sign in to scan a local directory.', 'info')
      openAuthModal('login', () => runLocalFolderAnalysis())
      return
    }

    setIsSubmitting(true)
    try {
      const res = await api.detectFolder(trimmed, threshold, token)
      setCurrentJobId(res.job_id)
      setJobProgress(null)
      setPage('detection')
    } catch (err) {
      toast('Folder scan failed', err.message, 'error')
    } finally {
      setIsSubmitting(false)
    }
  }

  const validCount = uploadedFiles.filter(f => f.valid).length
  const canRunGit = Boolean(gitUrl.trim()) && (!gitExtractResult || gitSelectedFiles.length > 0)

  return (
    <div className="animate-fadeUp max-w-7xl mx-auto space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-t1">Upload Code</h1>
          <p className="mt-1 text-sm text-t2">
            Add files, drop a project folder, or extract coding files directly from a public Git repository.
          </p>
        </div>

        {/* Mode switcher */}
        <div className="inline-flex max-w-full overflow-x-auto p-1 bg-s2 border border-b1 rounded-xl gap-1">
          {[
            { id: 'upload', label: 'Files & Folders', icon: UploadCloud },
            { id: 'git',    label: 'Git Repository',  icon: GitBranch },
            { id: 'local',  label: 'Local Directory', icon: FolderOpen },
          ].map(tab => {
            const Icon = tab.icon
            const active = inputTab === tab.id
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setInputTab(tab.id)}
                className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap transition-all cursor-pointer ${
                  active
                    ? 'bg-surface text-t1 shadow-sm border border-b1/80'
                    : 'text-t2 hover:text-t1'
                }`}
              >
                <Icon size={13} className={active ? 'text-accent' : 'text-t3'} aria-hidden="true" />
                {tab.label}
              </button>
            )
          })}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left column */}
        <div className="lg:col-span-7 space-y-4">
          {inputTab === 'upload' && (
            <>
              <div
                onDrop={onDrop}
                onDragOver={e => { e.preventDefault(); if (!isDragging) setIsDragging(true) }}
                onDragLeave={e => { if (e.currentTarget === e.target) setIsDragging(false) }}
                className={`border-2 border-dashed rounded-xl p-8 sm:p-10 text-center transition-all ${
                  isDragging
                    ? 'border-accent bg-accent/[.06] scale-[1.005]'
                    : 'border-b2 bg-surface hover:border-accent/60 hover:bg-accent/[.02]'
                }`}
              >
                <input
                  ref={fileInputRef}
                  type="file"
                  multiple
                  hidden
                  accept={SUPPORTED_EXTS.join(',')}
                  onChange={e => e.target.files && processAndAddFiles(e.target.files)}
                />
                <input
                  ref={folderInputRef}
                  type="file"
                  webkitdirectory=""
                  directory=""
                  multiple
                  hidden
                  onChange={e => {
                    if (e.target.files && e.target.files.length > 0) {
                      const sample = e.target.files[0]
                      const fName = sample.webkitRelativePath ? sample.webkitRelativePath.split('/')[0] : ''
                      processAndAddFiles(e.target.files, fName)
                    }
                  }}
                />

                <div className="w-12 h-12 rounded-xl bg-accent/10 border border-accent/20 flex items-center justify-center mx-auto mb-4 text-accent">
                  <UploadCloud size={24} strokeWidth={1.8} aria-hidden="true" />
                </div>

                <div className="text-base font-semibold text-t1">
                  Drop a project folder or source files here
                </div>
                <p className="text-sm text-t2 mt-1.5 mb-5 max-w-md mx-auto leading-relaxed">
                  Subfolders are scanned automatically and non-source files are ignored.
                </p>

                <div className="flex flex-wrap items-center justify-center gap-2.5">
                  <button
                    type="button"
                    onClick={() => folderInputRef.current?.click()}
                    className="btn btn-primary btn-sm"
                  >
                    <FolderOpen size={15} aria-hidden="true" />
                    Select Folder
                  </button>

                  <button
                    type="button"
                    onClick={() => fileInputRef.current?.click()}
                    className="btn btn-ghost btn-sm"
                  >
                    <FileCode2 size={15} aria-hidden="true" />
                    Select Files
                  </button>
                </div>

                <div className="flex flex-wrap items-center justify-center gap-2 mt-6 pt-4 border-t border-b1">
                  <span className="text-xs text-t3">Supported formats:</span>
                  {SUPPORTED_EXTS.map(e => (
                    <span key={e} className="text-[11px] font-mono font-medium px-2 py-0.5 rounded-md bg-bg border border-b1 text-t2">
                      {e}
                    </span>
                  ))}
                </div>
              </div>

              {extractStats && (
                <div className="p-3.5 bg-emerald-50/80 border border-emerald-200 rounded-xl flex items-center justify-between gap-3 text-xs">
                  <div className="flex items-center gap-2.5 min-w-0">
                    <CheckCircle2 size={16} className="text-accent flex-shrink-0" aria-hidden="true" />
                    <span className="text-t1 truncate">
                      Found <strong>{extractStats.codeCount}</strong> source file{extractStats.codeCount === 1 ? '' : 's'} in{' '}
                      <span className="font-mono font-medium text-emerald">{extractStats.folderName || 'selection'}</span>
                      {extractStats.skippedCount > 0 && (
                        <span className="text-t2 ml-1">
                          ({extractStats.skippedCount} non-source skipped)
                        </span>
                      )}
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={() => setExtractStats(null)}
                    className="action-icon-btn !h-7 !w-7 flex-shrink-0"
                    aria-label="Dismiss notice"
                  >
                    <X size={14} aria-hidden="true" />
                  </button>
                </div>
              )}
            </>
          )}

          {inputTab === 'git' && (
            <>
              <div className="card p-6 space-y-5">
                <div>
                  <label htmlFor="git-repo-url" className="lbl">Public Git Repository URL</label>
                  <p className="text-xs text-t2 mb-3">
                    Paste a public GitHub, GitLab, Bitbucket, or HTTPS Git URL. Branch and subfolder links (like <span className="font-mono text-t1">/tree/main/src</span>) are detected automatically.
                  </p>

                  <div className="relative">
                    <div className="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none text-t3">
                      <Link2 size={16} aria-hidden="true" />
                    </div>
                    <input
                      id="git-repo-url"
                      type="url"
                      value={gitUrl}
                      onChange={e => handleGitUrlChange(e.target.value)}
                      onKeyDown={e => { if (e.key === 'Enter') extractGitFiles() }}
                      placeholder="https://github.com/owner/repository"
                      className="inp pl-10 pr-16 font-mono text-xs"
                    />
                    {gitUrl && (
                      <button
                        type="button"
                        onClick={() => handleGitUrlChange('')}
                        className="absolute inset-y-0 right-0 pr-3.5 flex items-center text-xs font-medium text-t3 hover:text-rose cursor-pointer"
                      >
                        Clear
                      </button>
                    )}
                  </div>
                </div>

                {/* Optional branch & subfolder overrides */}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                  <div>
                    <label htmlFor="git-branch-input" className="lbl">Branch or tag <span className="text-t3 font-normal">(optional)</span></label>
                    <input
                      id="git-branch-input"
                      type="text"
                      value={gitBranch}
                      onChange={e => { setGitBranch(e.target.value); if (gitExtractResult) resetGitPreview() }}
                      placeholder="Default branch (e.g. main)"
                      className="inp font-mono text-xs"
                    />
                  </div>
                  <div>
                    <label htmlFor="git-subpath-input" className="lbl">Subfolder <span className="text-t3 font-normal">(optional)</span></label>
                    <input
                      id="git-subpath-input"
                      type="text"
                      value={gitSubpath}
                      onChange={e => { setGitSubpath(e.target.value); if (gitExtractResult) resetGitPreview() }}
                      placeholder="e.g. src/core"
                      className="inp font-mono text-xs"
                    />
                  </div>
                </div>

                <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="text-xs text-t3">Extracts:</span>
                    {SUPPORTED_EXTS.map(e => (
                      <span key={e} className="text-[11px] font-mono font-medium px-2 py-0.5 rounded-md bg-bg border border-b1 text-t2">
                        {e}
                      </span>
                    ))}
                  </div>

                  <button
                    type="button"
                    onClick={() => extractGitFiles()}
                    disabled={!gitUrl.trim() || isExtractingGit || isSubmitting}
                    aria-busy={isExtractingGit || undefined}
                    className="btn btn-ghost btn-sm"
                  >
                    {isExtractingGit
                      ? <Spinner size={14} strokeWidth={3.2} />
                      : <FolderSearch size={15} aria-hidden="true" />
                    }
                    {isExtractingGit ? 'Extracting Files…' : 'Extract Coding Files'}
                  </button>
                </div>
              </div>

              {/* Extracted Git repo summary & files list */}
              {gitExtractResult && (
                <>
                  <div className="p-3.5 bg-emerald-50/80 border border-emerald-200 rounded-xl flex items-center justify-between gap-3 text-xs">
                    <div className="flex items-center gap-2.5 min-w-0">
                      <CheckCircle2 size={16} className="text-accent flex-shrink-0" aria-hidden="true" />
                      <span className="text-t1 truncate">
                        Extracted <strong>{gitSelectedFiles.length}</strong> coding file{gitSelectedFiles.length === 1 ? '' : 's'} from{' '}
                        <span className="font-mono font-semibold text-emerald">{gitExtractResult.repo_name}</span>
                        {gitExtractResult.branch && (
                          <span className="font-mono text-t2 ml-1.5">({gitExtractResult.branch})</span>
                        )}
                        {gitExtractResult.skipped_count > 0 && (
                          <span className="text-t2 ml-1">
                            · {gitExtractResult.skipped_count} non-source skipped
                          </span>
                        )}
                      </span>
                    </div>
                    <button
                      type="button"
                      onClick={resetGitPreview}
                      className="action-icon-btn !h-7 !w-7 flex-shrink-0"
                      aria-label="Clear extracted repository files"
                    >
                      <X size={14} aria-hidden="true" />
                    </button>
                  </div>

                  {gitExtractResult.truncated && (
                    <div className="p-3 bg-amber-50 border border-amber-200 rounded-xl text-xs text-amber-900">
                      This repository contains more than {gitExtractResult.file_count} source files. Only the first {gitExtractResult.file_count} were loaded — specify a subfolder above to target a specific directory.
                    </div>
                  )}

                  {gitSelectedFiles.length > 0 && (
                    <div className="card overflow-hidden">
                      <div className="card-header">
                        <div className="flex items-center gap-2">
                          <h2 className="card-title">Extracted Repository Files</h2>
                          <span className="text-xs font-medium text-t3 bg-s2 px-2 py-0.5 rounded-full border border-b1 tabular-nums">
                            {gitSelectedFiles.length}
                          </span>
                        </div>
                        <button
                          type="button"
                          onClick={resetGitPreview}
                          className="inline-flex items-center gap-1.5 text-xs font-medium text-t3 hover:text-rose transition-colors cursor-pointer"
                        >
                          <Trash2 size={13} aria-hidden="true" />
                          Clear
                        </button>
                      </div>

                      <div className="p-2 max-h-72 overflow-y-auto divide-y divide-b1/60">
                        {gitSelectedFiles.map(f => (
                          <div
                            key={f.path}
                            className="flex items-center gap-3 px-3 py-2.5 rounded-lg hover:bg-bg transition-colors"
                          >
                            <div className="w-8 h-8 rounded-lg bg-bg flex items-center justify-center text-[10px] font-semibold font-mono text-emerald flex-shrink-0 border border-b1">
                              {f.ext}
                            </div>

                            <div className="flex-1 min-w-0">
                              <div className="text-xs font-mono text-t1 truncate" title={f.path}>
                                {f.dir && <span className="text-t3">{f.dir}</span>}
                                <span className="font-semibold">{f.name}</span>
                              </div>
                              <div className="text-[11px] text-t3 mt-0.5 tabular-nums">
                                {formatBytes(f.size_bytes)}
                              </div>
                            </div>

                            <button
                              type="button"
                              onClick={() => removeGitFile(f.path)}
                              title="Exclude file from analysis"
                              aria-label={`Remove ${f.name}`}
                              className="action-icon-danger !h-7 !w-7 !border-transparent !shadow-none"
                            >
                              <Trash2 size={14} strokeWidth={1.85} aria-hidden="true" />
                            </button>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </>
              )}
            </>
          )}

          {inputTab === 'local' && (
            <div className="card p-6 space-y-5">
              <div>
                <label htmlFor="local-dir-input" className="lbl">Directory path on server</label>
                <p className="text-xs text-t2 mb-3">
                  Enter an absolute folder path accessible by the backend service. All supported files in nested directories will be included.
                </p>

                <div className="relative">
                  <div className="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none text-t3">
                    <FolderOpen size={16} aria-hidden="true" />
                  </div>
                  <input
                    id="local-dir-input"
                    type="text"
                    value={localFolderPath}
                    onChange={e => setLocalFolderPath(e.target.value)}
                    placeholder="e.g. D:/my_repo/src or C:\projects\sample"
                    className="inp pl-10 font-mono text-xs"
                  />
                </div>
                <div className="flex items-center justify-between text-xs text-t3 mt-2">
                  <span>Automatically detects {SUPPORTED_EXTS.join(', ')} files</span>
                  {localFolderPath && (
                    <button
                      type="button"
                      onClick={() => setLocalFolderPath('')}
                      className="text-rose font-medium hover:underline cursor-pointer"
                    >
                      Clear
                    </button>
                  )}
                </div>
              </div>

              <div className="p-4 bg-bg border border-b1 rounded-xl text-xs text-t2 space-y-2">
                <div className="font-semibold text-t1 flex items-center gap-1.5">
                  <Info size={14} className="text-accent" aria-hidden="true" />
                  <span>How directory scanning works</span>
                </div>
                <ul className="list-disc pl-4 space-y-1 text-t2 leading-relaxed">
                  <li>Scans the selected folder and all subdirectories recursively.</li>
                  <li>Includes supported source files and skips build artifacts, binaries, and docs.</li>
                  <li>Preserves relative file paths in your results for easy navigation.</li>
                </ul>
              </div>

              <button
                type="button"
                onClick={runLocalFolderAnalysis}
                disabled={!localFolderPath.trim() || isSubmitting}
                aria-busy={isSubmitting || undefined}
                className="btn btn-primary w-full justify-center btn-lg"
              >
                {isSubmitting ? (
                  <>
                    <Spinner size={16} strokeWidth={3.2} className="text-white" />
                    Scanning Directory…
                  </>
                ) : (
                  <>
                    <Search size={16} aria-hidden="true" />
                    Scan Directory &amp; Run Detection
                  </>
                )}
              </button>
            </div>
          )}

          {/* Selected local uploaded files list */}
          {inputTab === 'upload' && uploadedFiles.length > 0 && (
            <div className="card overflow-hidden">
              <div className="card-header">
                <div className="flex items-center gap-2">
                  <h2 className="card-title">Selected Files</h2>
                  <span className="text-xs font-medium text-t3 bg-s2 px-2 py-0.5 rounded-full border border-b1 tabular-nums">
                    {uploadedFiles.length}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={clearAllFiles}
                  className="inline-flex items-center gap-1.5 text-xs font-medium text-t3 hover:text-rose transition-colors cursor-pointer"
                >
                  <Trash2 size={13} aria-hidden="true" />
                  Clear all
                </button>
              </div>

              <div className="p-2 max-h-72 overflow-y-auto divide-y divide-b1/60">
                {uploadedFiles.map((f, i) => (
                  <div
                    key={f.path || i}
                    className="flex items-center gap-3 px-3 py-2.5 rounded-lg hover:bg-bg transition-colors"
                  >
                    <div className="w-8 h-8 rounded-lg bg-bg flex items-center justify-center text-[10px] font-semibold font-mono text-emerald flex-shrink-0 border border-b1">
                      {f.ext}
                    </div>

                    <div className="flex-1 min-w-0">
                      <div className="text-xs font-mono text-t1 truncate" title={f.path || f.name}>
                        {f.dir && <span className="text-t3">{f.dir}</span>}
                        <span className="font-semibold">{f.name}</span>
                      </div>
                      <div className="text-[11px] text-t3 mt-0.5 tabular-nums">
                        {f.size}
                      </div>
                    </div>

                    <button
                      type="button"
                      onClick={() => removeFile(i)}
                      title="Remove file"
                      aria-label={`Remove ${f.name}`}
                      className="action-icon-danger !h-7 !w-7 !border-transparent !shadow-none"
                    >
                      <Trash2 size={14} strokeWidth={1.85} aria-hidden="true" />
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Right column */}
        <div className="lg:col-span-5 space-y-4">
          <div className="card p-6 space-y-5">
            <div className="flex items-center gap-2 text-t1">
              <SlidersHorizontal size={16} className="text-accent" aria-hidden="true" />
              <h2 className="card-title">Detection Settings</h2>
            </div>

            <div>
              <div className="flex justify-between items-center mb-2">
                <label htmlFor="threshold-slider" className="lbl mb-0">Similarity Threshold</label>
                <span className="text-sm font-semibold font-mono text-emerald tabular-nums">
                  {Math.round(threshold * 100)}%
                </span>
              </div>
              <input
                id="threshold-slider"
                type="range"
                min={40}
                max={99}
                value={Math.round(threshold * 100)}
                onChange={e => setThreshold(Number(e.target.value) / 100)}
                className="w-full h-2 rounded-full bg-s2 appearance-none cursor-pointer accent-accent"
              />
              <div className="flex justify-between text-xs text-t3 mt-2">
                <span>40% · Broader matches</span>
                <span>99% · Exact copies</span>
              </div>
            </div>

            <div className="p-4 bg-bg rounded-xl border border-b1 space-y-2.5 text-xs text-t2">
              <div className="flex items-center gap-2.5">
                <span className="w-1.5 h-1.5 rounded-full bg-accent flex-shrink-0" />
                <span>Extracts supported code files from folders or public Git repos</span>
              </div>
              <div className="flex items-center gap-2.5">
                <span className="w-1.5 h-1.5 rounded-full bg-blue-600 flex-shrink-0" />
                <span>Preserves relative file paths for every match</span>
              </div>
              <div className="flex items-center gap-2.5">
                <span className="w-1.5 h-1.5 rounded-full bg-violet flex-shrink-0" />
                <span>Classifies Type-1 through Type-4 clone pairs</span>
              </div>
            </div>

            {inputTab === 'upload' && (
              <button
                type="button"
                onClick={runAnalysis}
                disabled={validCount === 0 || isSubmitting}
                aria-busy={isSubmitting || undefined}
                className="btn btn-primary w-full justify-center btn-lg"
              >
                {isSubmitting ? (
                  <>
                    <Spinner size={16} strokeWidth={3.2} className="text-white" />
                    Starting Analysis…
                  </>
                ) : (
                  <>
                    <Search size={16} aria-hidden="true" />
                    Run Clone Detection
                    {validCount > 0 && (
                      <span className="text-white/85 font-normal">
                        ({validCount} file{validCount === 1 ? '' : 's'})
                      </span>
                    )}
                  </>
                )}
              </button>
            )}

            {inputTab === 'git' && (
              <button
                type="button"
                onClick={() => runGitRepoAnalysis()}
                disabled={!canRunGit || isSubmitting || isExtractingGit}
                aria-busy={isSubmitting || undefined}
                className="btn btn-primary w-full justify-center btn-lg"
              >
                {isSubmitting ? (
                  <>
                    <Spinner size={16} strokeWidth={3.2} className="text-white" />
                    Fetching &amp; Starting Analysis…
                  </>
                ) : (
                  <>
                    <Search size={16} aria-hidden="true" />
                    Run Clone Detection
                    {gitExtractResult && gitSelectedFiles.length > 0 && (
                      <span className="text-white/85 font-normal">
                        ({gitSelectedFiles.length} file{gitSelectedFiles.length === 1 ? '' : 's'})
                      </span>
                    )}
                  </>
                )}
              </button>
            )}
          </div>

          <div className="card p-5 space-y-2">
            <div className="text-xs font-semibold text-t1 flex items-center gap-2">
              {inputTab === 'git'
                ? <GitBranch size={15} className="text-accent" aria-hidden="true" />
                : <FolderOpen size={15} className="text-accent" aria-hidden="true" />
              }
              <span>{inputTab === 'git' ? 'Public repository support' : 'Automatic filtering'}</span>
            </div>
            <p className="text-xs text-t2 leading-relaxed">
              {inputTab === 'git'
                ? 'Works with public GitHub, GitLab, Bitbucket, and standard HTTPS Git repositories. Non-coding files, git metadata, and dependency folders are skipped automatically.'
                : 'Images, documentation, dependencies, and git metadata are automatically skipped when you drop a full repository folder.'}
            </p>
          </div>
        </div>
      </div>
    </div>
  )
}
