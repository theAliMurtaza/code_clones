// CodeViewer — renders source code with line numbers and highlighted clone lines.
import { useState } from 'react'
import { highlightSegments } from '../utils/codeHighlight'
import { Check, Copy, Eye, FileCode2 } from 'lucide-react'

const TYPE_COLORS = {
  'Type-1': { bg: 'rgba(16, 185, 129, .14)', border: '#10b981', num: '#34d399' },
  'Type-2': { bg: 'rgba(59, 130, 246, .14)', border: '#3b82f6', num: '#60a5fa' },
  'Type-3': { bg: 'rgba(245, 158, 11, .14)', border: '#f59e0b', num: '#fbbf24' },
  'Type-4': { bg: 'rgba(139, 92, 246, .16)', border: '#8b5cf6', num: '#a78bfa' },
}

function ColourLine({ text }) {
  const colors = {
    plain:    '#dbe6f5',
    comment:  '#7c90ac',
    string:   '#4ade80',
    keyword:  '#7dd3fc',
    function: '#a7f3d0',
    number:   '#fcd34d',
  }
  return (
    <>
      {highlightSegments(text).map((segment, i) => (
        <span
          key={i}
          style={{
            color: colors[segment.kind] || colors.plain,
            fontStyle: segment.kind === 'comment' ? 'italic' : undefined,
          }}
        >
          {segment.text}
        </span>
      ))}
    </>
  )
}

export default function CodeViewer({ lines = [], cloneLines = [], cloneType = 'Type-4', file = '', lang = '', onViewFull }) {
  const [copied, setCopied] = useState(false)
  const cloneSet = new Set(cloneLines)
  const colors = TYPE_COLORS[cloneType] || TYPE_COLORS['Type-4']

  const handleCopy = () => {
    if (!file || !navigator.clipboard) return
    navigator.clipboard.writeText(file)
    setCopied(true)
    setTimeout(() => setCopied(false), 1800)
  }

  return (
    <div className="flex flex-col h-full min-h-0 min-w-0">
      {/* File header */}
      <div className="flex items-center gap-2 px-3.5 py-2.5 bg-bg border-b border-b1 flex-shrink-0">
        <FileCode2 size={14} className="text-t3 flex-shrink-0" aria-hidden="true" />
        <span className="text-xs font-mono text-t1 truncate flex-1 font-medium" title={file}>
          {file || 'unknown'}
        </span>
        {lang && (
          <span className="text-[11px] font-medium px-2 py-0.5 rounded-md bg-surface text-t2 border border-b1">
            {lang}
          </span>
        )}
        {onViewFull && (
          <button
            type="button"
            onClick={onViewFull}
            title="View full source file"
            className="inline-flex items-center gap-1 px-2 py-1 rounded-md text-xs font-medium text-emerald bg-accent/[.08] border border-accent/20 hover:bg-accent/15 transition-colors whitespace-nowrap cursor-pointer"
          >
            <Eye size={13} strokeWidth={1.9} aria-hidden="true" />
            <span>Full code</span>
          </button>
        )}
        {file && (
          <button
            type="button"
            onClick={handleCopy}
            title="Copy relative file path"
            className="inline-flex items-center gap-1 px-2 py-1 rounded-md text-xs font-medium text-t2 hover:text-t1 hover:bg-s2 transition-colors whitespace-nowrap cursor-pointer"
          >
            {copied ? <Check size={13} className="text-success" aria-hidden="true" /> : <Copy size={13} aria-hidden="true" />}
            <span className="hidden sm:inline">{copied ? 'Copied' : 'Copy'}</span>
          </button>
        )}
        <span className="text-[11px] font-mono text-t3 flex-shrink-0 tabular-nums">{lines.length}L</span>
      </div>

      {/* Code body */}
      <div className="overflow-auto flex-1 min-h-0 bg-[#0b111b]">
        <table className="w-full border-collapse text-xs font-mono">
          <tbody>
            {lines.map(({ n, text }) => {
              const isClone = cloneSet.has(n)
              return (
                <tr
                  key={n}
                  style={isClone ? { background: colors.bg } : undefined}
                  className={isClone ? '' : 'hover:bg-white/[.025]'}
                >
                  <td
                    className="select-none text-right pr-3 pl-3 py-0.5 min-w-[46px] border-r leading-6 sticky left-0 tabular-nums"
                    style={{
                      borderColor: isClone ? colors.border : '#1e293b',
                      borderLeftWidth: isClone ? 2 : 0,
                      background: isClone ? colors.bg : '#0f172a',
                      color: isClone ? colors.num : '#64748b',
                      fontWeight: isClone ? 600 : 400,
                    }}
                  >
                    {n}
                  </td>
                  <td className="pl-4 pr-6 py-0.5 leading-6 whitespace-pre">
                    <ColourLine text={text} />
                  </td>
                  <td className="pr-3 py-0.5 leading-6 whitespace-nowrap">
                    {isClone && (
                      <span
                        className="text-[10px] font-semibold font-mono opacity-80"
                        style={{ color: colors.num }}
                      >
                        ◀ match
                      </span>
                    )}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </div>
  )
}
