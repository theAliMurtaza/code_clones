import { useEffect, useRef, useState } from 'react'
import { api } from '../utils/api'
import CodeViewer from './CodeViewer'
import { Spinner } from './UI'
import { FileCode2, X } from 'lucide-react'

export default function FullSourceDialog({ jobId, file, token, cloneLines = [], cloneType, onClose }) {
  const dialog = useRef(null)
  const [source, setSource] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    dialog.current.showModal()
    let active = true
    api.source(jobId, file, token).then(data => {
      if (active) setSource(data)
    }).catch(err => {
      if (active) setError(err.message)
    })
    return () => { active = false }
  }, [jobId, file, token])

  const lines = source?.content.split(/\r\n|\n|\r/).map((text, i) => ({ n: i + 1, text })) || []
  return (
    <dialog
      ref={dialog}
      onCancel={onClose}
      aria-labelledby="source-title"
      className="w-[95vw] max-w-6xl bg-surface text-t1 rounded-2xl border border-b1 p-0 shadow-[0_24px_70px_rgba(15,23,42,.28)] backdrop:bg-slate-900/55 backdrop:backdrop-blur-[2px]"
    >
      <div className="flex items-center justify-between gap-3 px-5 py-4 border-b border-b1">
        <div className="flex items-center gap-3 min-w-0">
          <div className="w-9 h-9 rounded-lg bg-bg border border-b1 flex items-center justify-center text-accent flex-shrink-0">
            <FileCode2 size={18} aria-hidden="true" />
          </div>
          <div className="min-w-0">
            <h2 id="source-title" className="text-sm font-semibold text-t1">Full source code</h2>
            <p className="text-xs font-mono text-t2 break-all mt-0.5">{file}</p>
          </div>
        </div>
        <button
          type="button"
          autoFocus
          onClick={onClose}
          aria-label="Close source dialog"
          className="action-icon-btn"
        >
          <X size={17} aria-hidden="true" />
        </button>
      </div>
      <div style={{ height: '72vh' }}>
        {error ? (
          <p role="alert" className="p-6 text-sm text-rose">{error}</p>
        ) : source ? (
          <CodeViewer
            lines={lines}
            file={file}
            lang={source.language}
            cloneLines={cloneLines}
            cloneType={cloneType}
          />
        ) : (
          <div role="status" className="h-full flex flex-col items-center justify-center gap-3 text-t2 text-sm">
            <Spinner size={26} strokeWidth={3} className="text-accent" />
            <p>Loading source code…</p>
          </div>
        )}
      </div>
    </dialog>
  )
}
