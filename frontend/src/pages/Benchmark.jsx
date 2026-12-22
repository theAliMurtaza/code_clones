import { useEffect, useMemo, useState } from 'react'
import { CheckCircle2, ChevronDown, ChevronUp, Database, RefreshCw } from 'lucide-react'
import { MetricRing, Spinner } from '../components/UI'
import { useApp } from '../context/AppContext'
import { api } from '../utils/api'

const pct = (value) => typeof value === 'number' ? value.toFixed(3) : '—'
const seconds = (value) => typeof value === 'number' ? `${value.toFixed(value < 10 ? 2 : 1)}s` : '—'

export default function Benchmark() {
  const { getToken } = useApp()
  const [report, setReport] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [showDetails, setShowDetails] = useState(false)

  const load = async () => {
    setLoading(true)
    setError('')
    try { setReport(await api.benchmarks(getToken())) }
    catch (err) { setError(err.message || 'Could not load measured evaluations.') }
    finally { setLoading(false) }
  }

  useEffect(() => { load() }, [])

  const rows = useMemo(() => (report?.runs || []).flatMap(run =>
    (run.evaluations || []).map(evaluation => ({ ...evaluation, run }))
  ), [report])
  const summary = report?.summary
  const macro = summary?.macro
  const pooled = summary?.pooled

  return (
    <div className="animate-fadeUp max-w-7xl mx-auto space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-t1">Java &amp; Python Evaluations</h1>
          <p className="mt-1 text-sm text-t2">Precision, recall, and F1 are calculated from labelled held-out Java/Python pairs recorded by evaluation runs.</p>
        </div>
        <button type="button" className="btn btn-ghost btn-sm" onClick={load} disabled={loading}>
          {loading ? <Spinner size={13} strokeWidth={3} /> : <RefreshCw size={14} />}
          Refresh results
        </button>
      </div>

      {loading && !report ? (
        <div className="card p-12 flex justify-center"><Spinner size={26} /></div>
      ) : error ? (
        <div className="card p-6 text-sm text-rose-600">{error}</div>
      ) : !rows.length ? (
        <div className="card p-8 text-center">
          <Database size={25} className="mx-auto text-t3 mb-3" />
          <h2 className="card-title">No measured evaluation is available</h2>
          <p className="mt-2 text-sm text-t2 max-w-xl mx-auto">This screen intentionally does not invent accuracy values. Run a labelled held-out Java or Python evaluation to record precision, recall, F1, confusion-matrix counts, and timing.</p>
        </div>
      ) : <>
        <div className="card p-6">
          <div className="flex items-center justify-between gap-3 mb-5">
            <div>
              <h2 className="card-title">Average across recorded evaluations</h2>
              <p className="mt-1 text-xs text-t2">Macro average: each validation or test evaluation has equal weight.</p>
            </div>
            <span className="badge badge-green">{summary.evaluation_count} evaluations</span>
          </div>
          <div className="grid grid-cols-2 items-center gap-6 sm:grid-cols-4">
            <MetricRing value={macro?.precision ?? 0} label="Avg Precision" color="#059669" size={92} />
            <MetricRing value={macro?.recall ?? 0} label="Avg Recall" color="#2563eb" size={92} />
            <MetricRing value={macro?.f1 ?? 0} label="Avg F1-Score" color="#d97706" size={92} />
            <div className="text-center">
              <div className="text-3xl font-semibold text-violet font-mono tabular-nums mb-1.5">{seconds(summary.average_experiment_seconds)}</div>
              <div className="text-xs font-medium text-t2">Avg experiment time</div>
            </div>
          </div>
        </div>

        <div className="card">
          <div className="card-header flex-wrap gap-3">
            <div>
              <h2 className="card-title">Evaluation evidence</h2>
              <p className="mt-1 text-xs text-t2">Validation/test counts and confidence details for the recorded runs.</p>
            </div>
            <div className="flex items-center gap-3">
              {pooled && <span className="text-xs text-t2 font-mono">Pooled: {pooled.examples} labelled pairs</span>}
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={() => setShowDetails(open => !open)}
                aria-expanded={showDetails}
                aria-controls="evaluation-details"
              >
                {showDetails ? <>Hide evaluation details <ChevronUp size={14} /></> : <>View evaluation details <ChevronDown size={14} /></>}
              </button>
            </div>
          </div>
          {showDetails && <div id="evaluation-details" className="border-t border-b1">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[1100px] text-[13px]">
                <thead><tr className="border-b border-b1 bg-bg/60">
                  {['Model / scope', 'Split', 'Pairs', 'TP', 'FP', 'FN', 'TN', 'Precision', 'Recall', 'F1', '95% P lower'].map(h => (
                    <th key={h} className="text-left px-4 py-3 text-[11px] font-semibold text-t3 uppercase tracking-[.04em]">{h}</th>
                  ))}
                </tr></thead>
                <tbody className="divide-y divide-b1/70">
                  {rows.map(({ run, ...evaluation }) => (
                    <tr key={`${run.id}-${evaluation.split}`} className="hover:bg-bg/80 transition-colors">
                      <td className="px-4 py-3.5 max-w-[260px]"><div className="font-semibold text-t1 truncate">{run.encoder}</div><div className="text-[11px] text-t3 truncate">{run.language_pairs?.join(', ') || 'Scope not recorded'} · {run.id}</div></td>
                      <td className="px-4 py-3.5"><span className={run.eligible_for_serving ? 'badge badge-green capitalize' : 'badge badge-amber capitalize'}>{evaluation.split}{run.eligible_for_serving ? '' : ' · pilot'}</span></td>
                      <td className="px-4 py-3.5 font-mono tabular-nums">{evaluation.examples}</td>
                      <td className="px-4 py-3.5 font-mono tabular-nums text-emerald">{evaluation.tp}</td>
                      <td className="px-4 py-3.5 font-mono tabular-nums text-rose-600">{evaluation.fp}</td>
                      <td className="px-4 py-3.5 font-mono tabular-nums text-rose-600">{evaluation.fn}</td>
                      <td className="px-4 py-3.5 font-mono tabular-nums">{evaluation.tn}</td>
                      <td className="px-4 py-3.5 font-mono font-semibold tabular-nums">{pct(evaluation.precision)}</td>
                      <td className="px-4 py-3.5 font-mono font-semibold tabular-nums">{pct(evaluation.recall)}</td>
                      <td className="px-4 py-3.5 font-mono font-semibold tabular-nums text-emerald">{pct(evaluation.f1)}</td>
                      <td className="px-4 py-3.5 font-mono tabular-nums">{pct(evaluation.precision_wilson_lower_95)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="px-5 py-3 border-t border-b1 bg-bg/60 text-xs text-t2 flex items-start gap-2">
              <CheckCircle2 size={14} className="text-emerald mt-px shrink-0" />
              <span>These values come from the recorded model artifact. “Experiment time” is end-to-end offline evaluation time, not live API latency.</span>
            </div>
          </div>}
        </div>

        <div className="card p-5">
          <h2 className="card-title mb-2">Pooled confusion matrix</h2>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            {[['True positives', pooled?.tp, 'text-emerald'], ['False positives', pooled?.fp, 'text-rose-600'], ['False negatives', pooled?.fn, 'text-rose-600'], ['True negatives', pooled?.tn, 'text-t1']].map(([label, value, color]) => (
              <div key={label} className="rounded-xl border border-b1 bg-bg p-4"><div className={`font-mono text-xl font-semibold ${color}`}>{value ?? '—'}</div><div className="text-xs text-t2 mt-1">{label}</div></div>
            ))}
          </div>
          <p className="mt-4 text-xs text-t2">{report.runs[0]?.scope}</p>
        </div>
      </>}
    </div>
  )
}
