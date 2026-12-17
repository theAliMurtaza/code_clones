import { MetricRing } from '../components/UI'
import { BENCHMARK_DATA } from '../utils/data'

export default function Benchmark() {
  return (
    <div className="animate-fadeUp max-w-7xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-t1">Model Benchmarks</h1>
        <p className="mt-1 text-sm text-t2">
          Reported precision, recall, F1-score, and average runtime against standard baseline detectors.
        </p>
      </div>

      {/* Key metrics */}
      <div className="card p-6">
        <h2 className="card-title mb-5">CloneScope Performance (BigCloneBench)</h2>
        <div className="grid grid-cols-2 items-center gap-6 sm:grid-cols-4">
          <MetricRing value={0.89} label="Precision" color="#059669" size={92} />
          <MetricRing value={0.93} label="Recall"    color="#2563eb" size={92} />
          <MetricRing value={0.91} label="F1-Score"  color="#d97706" size={92} />
          <div className="text-center">
            <div className="text-3xl font-semibold text-violet font-mono tabular-nums mb-1.5">4.2s</div>
            <div className="text-xs font-medium text-t2">Avg Runtime</div>
          </div>
        </div>
      </div>

      {/* Comparison table */}
      <div className="card">
        <div className="card-header">
          <h2 className="card-title">Baseline Comparison</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[700px] text-[13px]">
            <thead>
              <tr className="border-b border-b1 bg-bg/60">
                {['Tool / Model', 'Approach', 'Precision', 'Recall', 'F1-Score', 'Time (s)'].map(h => (
                  <th key={h} className="text-left px-5 py-3 text-[11px] font-semibold text-t3 uppercase tracking-[.04em]">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-b1/70">
              {BENCHMARK_DATA.map(row => (
                <tr
                  key={row.tool}
                  className={row.ours ? 'bg-accent/[.04]' : 'hover:bg-bg/80 transition-colors'}
                >
                  <td className={`px-5 py-3.5 font-semibold ${row.ours ? 'text-emerald' : 'text-t1'}`}>
                    {row.tool}
                  </td>
                  <td className="px-5 py-3.5 text-t2">{row.approach}</td>
                  <td className="px-5 py-3.5">
                    <div className="flex items-center gap-2.5">
                      <div className="w-16 h-1.5 bg-s2 rounded-full overflow-hidden">
                        <div className="h-full rounded-full" style={{ width: `${row.p * 100}%`, background: row.ours ? '#059669' : '#94a3b8' }} />
                      </div>
                      <span className={`font-mono font-semibold tabular-nums ${row.ours ? 'text-emerald' : 'text-t2'}`}>
                        {row.p.toFixed(2)}
                      </span>
                    </div>
                  </td>
                  <td className="px-5 py-3.5">
                    <div className="flex items-center gap-2.5">
                      <div className="w-16 h-1.5 bg-s2 rounded-full overflow-hidden">
                        <div className="h-full rounded-full" style={{ width: `${row.r * 100}%`, background: row.ours ? '#059669' : '#94a3b8' }} />
                      </div>
                      <span className={`font-mono font-semibold tabular-nums ${row.ours ? 'text-emerald' : 'text-t2'}`}>
                        {row.r.toFixed(2)}
                      </span>
                    </div>
                  </td>
                  <td className={`px-5 py-3.5 font-mono font-semibold tabular-nums ${row.ours ? 'text-emerald' : 'text-t1'}`}>
                    {row.f1.toFixed(2)}
                  </td>
                  <td className={`px-5 py-3.5 font-mono tabular-nums ${row.ours ? 'text-emerald font-semibold' : 'text-t2'}`}>
                    {row.time}s
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="px-5 py-3 border-t border-b1 bg-bg/60 text-xs text-t2">
          Evaluated on BigCloneBench for Type-4 semantic clone detection.
        </div>
      </div>

      {/* Pipeline overview */}
      <div className="card p-6">
        <h2 className="card-title mb-5">How Detection Works</h2>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {[
            { step: '1', title: 'Fragment Extraction', desc: 'Parses each file into functions and classes while recording exact line ranges for highlighting.' },
            { step: '2', title: 'Embedding Stage',     desc: 'Encodes each code fragment into a 768-dimension vector using data-flow graph context.' },
            { step: '3', title: 'Pairwise Scoring',    desc: 'Scores candidate pairs with the GraphCodeBERT classifier to estimate clone probability.' },
            { step: '4', title: 'Clone Classification', desc: 'Combines token similarity and model confidence to label pairs as Type-1 through Type-4.' },
          ].map(s => (
            <div key={s.step} className="p-4 bg-bg rounded-xl border border-b1">
              <div className="w-7 h-7 rounded-lg bg-accent/10 border border-accent/20 flex items-center justify-center text-xs font-semibold font-mono text-emerald mb-3">
                {s.step}
              </div>
              <div className="text-[13px] font-semibold text-t1 mb-1.5">{s.title}</div>
              <p className="text-xs text-t2 leading-relaxed">{s.desc}</p>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
