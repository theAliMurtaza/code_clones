import { useEffect, useState } from 'react'
import { Check, ArrowRight } from 'lucide-react'
import { useApp } from '../context/AppContext'
import { pollJob } from '../utils/api'
import { ProgressBar, Spinner } from '../components/UI'

const STEPS = [
  ['queued',     'Queued'],
  ['extracting', 'Fragments'],
  ['tokenizing', 'Tokenizing'],
  ['structural', 'Comparing'],
  ['semantic',   'Model analysis'],
  ['preparing',  'Results'],
  ['complete',   'Complete'],
]

const DESCRIPTIONS = {
  queued:     'Your files are queued for analysis.',
  extracting: 'Extracting functions and classes from your source files.',
  tokenizing: 'Normalizing tokens and identifiers for comparison.',
  structural: 'Checking fragments for Type-1, Type-2, and Type-3 clones.',
  semantic:   'Running semantic inference for Type-4 candidates.',
  preparing:  'Compiling clone pairs and saving your report.',
}

export default function Detection() {
  const { currentJobId, jobProgress, setJobProgress, setJobResults, setPage, toast, getToken } = useApp()
  const [seconds, setSeconds] = useState(0)
  // Polling can first observe a job at "structural" because extraction and
  // tokenization are fast.  Advance the display one stage at a time so the
  // user sees the actual processing flow rather than a visual jump.
  const [displayStage, setDisplayStage] = useState('queued')

  useEffect(() => {
    if (!currentJobId) { setPage('upload'); return }
    let finished = false
    setSeconds(0)
    setDisplayStage('queued')
    const started = Date.now()
    const timer = setInterval(() => {
      if (!finished) setSeconds(Math.floor((Date.now() - started) / 1000))
    }, 1000)
    const cancel = pollJob(currentJobId, getToken(), {
      onProgress: setJobProgress,
      onDone: data => {
        finished = true
        setJobResults(data)
        setJobProgress(data)
      },
      onError: err => {
        toast('Analysis could not finish', err.message, 'error')
        setPage('upload')
      },
      intervalMs: 2000,
    })
    return () => { cancel(); clearInterval(timer) }
  }, [currentJobId])

  const status = jobProgress?.status || 'queued'
  const isDone = status === 'done'
  const progress = jobProgress?.analysis_info?.progress
  const reportedStage = isDone ? 'complete' : status === 'queued' ? 'queued' : (progress?.stage || 'queued')
  const reportedIndex = STEPS.findIndex(([key]) => key === reportedStage)
  const displayedIndex = STEPS.findIndex(([key]) => key === displayStage)

  useEffect(() => {
    if (isDone) {
      setDisplayStage('complete')
      return undefined
    }
    if (reportedIndex <= displayedIndex || reportedIndex < 0) return undefined
    const timer = setTimeout(() => {
      setDisplayStage(STEPS[displayedIndex + 1][0])
    }, 500)
    return () => clearTimeout(timer)
  }, [isDone, reportedIndex, displayedIndex])

  const stage = isDone ? 'complete' : displayStage
  const stepIdx = STEPS.findIndex(([key]) => key === stage)
  const skipped = progress?.skipped_stages || []
  const pct = stepIdx < 0 ? 0 : (stepIdx / (STEPS.length - 1)) * 100

  return (
    <div className="animate-fadeUp max-w-4xl mx-auto py-4 sm:py-8">
      <div className="mb-6 text-center">
        <h1 className="text-2xl font-semibold tracking-tight text-t1">
          {isDone ? 'Analysis Ready' : 'Processing Your Code'}
        </h1>
        <p className="mt-1.5 text-sm text-t2">
          Track each stage as the detector scans and compares your source files.
        </p>
      </div>

      <section className="card p-6 sm:p-8" aria-label="Analysis progress">
        <div className="flex justify-center mb-5">
          <div
            className={`w-14 h-14 rounded-2xl flex items-center justify-center border ${
              isDone
                ? 'bg-green-50 border-green-200 text-success'
                : 'bg-accent/10 border-accent/20 text-accent'
            }`}
          >
            {isDone ? <Check size={28} strokeWidth={2.2} /> : <Spinner size={28} strokeWidth={3} />}
          </div>
        </div>

        <div role="status" aria-live="polite" className="text-center mb-6">
          <h2 className="text-lg font-semibold text-t1 mb-1.5">
            {isDone ? 'Analysis Complete' : 'Analyzing Your Code…'}
          </h2>
          <p className="text-sm text-t2">
            {isDone
              ? `${jobProgress.total_pairs} clone pair${jobProgress.total_pairs === 1 ? '' : 's'} detected in ${jobProgress.runtime_seconds ?? seconds}s.`
              : DESCRIPTIONS[stage] || 'Comparing your source files for duplicate code.'}
          </p>
        </div>

        <div
          className="mb-7"
          aria-label="Analysis stages"
          role="progressbar"
          aria-valuemin={0}
          aria-valuemax={6}
          aria-valuenow={stepIdx >= 0 ? stepIdx : undefined}
          aria-valuetext={isDone ? 'Complete' : STEPS[stepIdx]?.[1] || 'Analysis in progress'}
        >
          <ProgressBar pct={pct} color={isDone ? '#16a34a' : '#059669'} animated={!isDone} />
        </div>

        <ol className="grid grid-cols-4 sm:grid-cols-7 gap-y-5 mb-8" aria-label="Processing steps">
          {STEPS.map(([key, label], i) => {
            const isSkipped = skipped.includes(key)
            const complete = !isSkipped && (isDone || i < stepIdx)
            const active = !isDone && i === stepIdx
            return (
              <li
                key={key}
                className="relative flex flex-col items-center text-center min-w-0"
                aria-current={active ? 'step' : undefined}
              >
                {i < STEPS.length - 1 && (
                  <div
                    aria-hidden="true"
                    className={`hidden sm:block absolute h-0.5 top-3.5 left-1/2 w-full ${
                      i < stepIdx ? 'bg-accent' : 'bg-b1'
                    }`}
                  />
                )}
                <div
                  className={`relative z-10 w-7 h-7 rounded-full border-2 flex items-center justify-center text-xs font-semibold transition-colors ${
                    complete
                      ? 'bg-accent border-accent text-white'
                      : active
                      ? 'border-accent text-accent bg-surface ring-4 ring-accent/15'
                      : 'border-b2 text-t3 bg-surface'
                  }`}
                >
                  {isSkipped ? '–' : complete ? <Check size={14} strokeWidth={2.5} /> : i + 1}
                </div>
                <span className={`text-xs font-medium mt-2 px-1 ${active || complete ? 'text-t1' : 'text-t3'}`}>
                  {label}
                </span>
                <span className="text-[11px] text-t3 mt-0.5">
                  {isSkipped ? 'Skipped' : complete ? 'Done' : active ? (key === 'queued' ? 'Waiting' : 'Running') : 'Pending'}
                </span>
              </li>
            )
          })}
        </ol>

        <div className="grid grid-cols-3 gap-3 mb-6">
          {[
            ['Fragments', jobProgress?.total_fragments > 0 || isDone ? jobProgress.total_fragments : '—'],
            ['Pairs Found', isDone ? jobProgress.total_pairs : '—'],
            [isDone ? 'Runtime' : 'Elapsed', `${isDone ? jobProgress.runtime_seconds ?? seconds : seconds}s`],
          ].map(([label, value]) => (
            <div key={label} className="text-center p-3.5 bg-bg rounded-xl border border-b1">
              <div className="text-xl font-semibold font-mono text-t1 tabular-nums" aria-live="off">{value}</div>
              <div className="text-xs text-t3 mt-1">{label}</div>
            </div>
          ))}
        </div>

        {isDone ? (
          <button
            type="button"
            onClick={() => setPage('results')}
            className="btn btn-primary w-full justify-center btn-lg"
          >
            View Clone Results
            <ArrowRight size={16} aria-hidden="true" />
          </button>
        ) : (
          <button
            type="button"
            onClick={() => setPage('account')}
            className="btn btn-ghost w-full justify-center"
          >
            Continue in Background
          </button>
        )}
      </section>
    </div>
  )
}
