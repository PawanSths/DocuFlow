import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { getAnalytics, type BenchmarkSummary } from '../api/analytics'
import HBarChart from '../components/HBarChart'
import { Card, EmptyState, ErrorBox, PageHeader, secondaryButtonClass } from '../components/ui'
import { FIELD_LABELS } from '../lib/fields'
import { formatDate, formatSeconds } from '../lib/format'

const pct = (v: number | null | undefined) => (v === null || v === undefined ? '—' : `${(v * 100).toFixed(1)}%`)

function Tile({ label, value, hint }: { label: string; value: string | number; hint?: string }) {
  return (
    <Card className="p-5">
      <div className="text-sm text-slate-500">{label}</div>
      <div className="mt-2 text-2xl font-semibold tabular-nums">{value}</div>
      {hint && <div className="mt-1 text-xs text-slate-500">{hint}</div>}
    </Card>
  )
}

const fieldLabel = (path: string) => {
  const name = path.replace('line_items[].', '')
  const base = FIELD_LABELS[name] ?? name
  if (path.startsWith('line_items')) return `Line item ${base.toLowerCase()}`
  if (path.startsWith('supplier_')) return `Supplier ${base.toLowerCase()}`
  if (path.startsWith('buyer_')) return `Buyer ${base.toLowerCase()}`
  return base
}

function BenchmarkCard({ reports }: { reports: BenchmarkSummary[] }) {
  const [provider, setProvider] = useState(reports[0].provider)
  const [asTable, setAsTable] = useState(false)
  const r = reports.find((x) => x.provider === provider) ?? reports[0]
  const rows = Object.entries(r.per_field)
    .filter(([, v]) => v !== null)
    .map(([f, v]) => ({ label: fieldLabel(f), value: v as number }))
  return (
    <Card className="p-5">
      <div className="mb-3 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold">Field-level accuracy (latest benchmark)</h2>
          <p className="mt-0.5 text-xs text-slate-500">
            {r.provider} · {r.model} · {r.documents} synthetic invoices · {formatDate(r.generated_at)}
          </p>
        </div>
        <div className="flex gap-2">
          {reports.length > 1 && reports.map((x) => (
            <button key={x.provider} type="button" onClick={() => setProvider(x.provider)}
              className={`${secondaryButtonClass} ${x.provider === provider ? 'border-slate-900' : ''}`}>{x.provider}</button>
          ))}
          <button type="button" className={secondaryButtonClass} onClick={() => setAsTable(!asTable)}>
            {asTable ? 'Show chart' : 'Show table'}
          </button>
        </div>
      </div>
      <dl className="mb-4 grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
        {[['Field exact match', pct(r.field_accuracy)], ['Dates', pct(r.date_accuracy)], ['Amounts', pct(r.numeric_accuracy)],
          ['Line-item F1', pct(r.line_item_f1)], ['Missing-field detection', pct(r.missing_field_detection)],
          ['Unsupported values', pct(r.unsupported_value_rate)], ['Avg time / doc', formatSeconds(r.avg_seconds)],
          ['p95 time / doc', formatSeconds(r.p95_seconds)]].map(([k, v]) => (
          <div key={k}><dt className="text-xs text-slate-500">{k}</dt><dd className="font-medium tabular-nums">{v}</dd></div>
        ))}
      </dl>
      {asTable ? (
        <table className="w-full text-sm">
          <thead className="text-left text-xs text-slate-500"><tr><th className="py-1 font-medium">Field</th><th className="py-1 text-right font-medium">Accuracy</th></tr></thead>
          <tbody className="divide-y divide-slate-100">
            {rows.map((row) => <tr key={row.label}><td className="py-1">{row.label}</td><td className="py-1 text-right tabular-nums">{pct(row.value)}</td></tr>)}
          </tbody>
        </table>
      ) : (
        <HBarChart data={rows} max={1} format={(v) => `${Math.round(v * 100)}%`} />
      )}
      <p className="mt-3 text-xs text-slate-500">
        Measured on generated invoices with known answers ({Object.entries(r.groups).filter(([k]) => !k.startsWith('layout'))
          .map(([k, v]) => `${k} ${pct(v)}`).join(', ')}). Real invoices may score lower. Run{' '}
        <code className="rounded bg-slate-100 px-1">python benchmark/run_benchmark.py --provider ollama</code> to measure another provider.
      </p>
    </Card>
  )
}

export default function Analytics() {
  const { data, error, isLoading } = useQuery({ queryKey: ['analytics'], queryFn: getAnalytics })
  const hcr = data?.human_correction_rate

  return (
    <>
      <PageHeader title="Analytics" subtitle="Accuracy from benchmark runs, and how much humans correct real extractions" />
      {error && <ErrorBox error={error} />}
      {isLoading && <p className="text-sm text-slate-500">Loading…</p>}
      {data && (
        <div className="space-y-6">
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
            <Tile label="Total processed" value={data.totals.processed} hint={`${data.totals.documents} uploaded`} />
            <Tile label="Failed" value={data.totals.failed} />
            <Tile label="Approved / rejected" value={`${data.totals.approved} / ${data.totals.rejected}`} />
            <Tile label="Human correction rate" value={pct(hcr?.rate)}
              hint={hcr && hcr.rate !== null ? `${hcr.edited_fields} edited of ${hcr.extracted_fields} extracted fields` : 'No reviews yet'} />
            <Tile label="Avg extraction time" value={formatSeconds(data.timing.avg_extract_seconds)}
              hint={data.timing.avg_parse_seconds !== null ? `parsing ${formatSeconds(data.timing.avg_parse_seconds)}` : 'No completed runs yet'} />
          </div>

          {data.benchmarks.length > 0 ? <BenchmarkCard reports={data.benchmarks} /> : (
            <Card><EmptyState title="No benchmark report yet"
              message="Run: backend\.venv\Scripts\python benchmark\run_benchmark.py --provider fixture" /></Card>
          )}

          <div className="grid gap-6 lg:grid-cols-2">
            <Card className="p-5">
              <h2 className="mb-3 text-sm font-semibold">Most frequently corrected fields</h2>
              {data.most_corrected_fields.length === 0 ? (
                <EmptyState title="No corrections yet" message="Edits made on the review page are counted here." />
              ) : (
                <HBarChart data={data.most_corrected_fields.map((f) => ({ label: fieldLabel(f.field_path), value: f.count, detail: 'edits' }))}
                  format={(v) => String(Math.round(v))} />
              )}
            </Card>

            <Card className="p-5">
              <h2 className="mb-3 text-sm font-semibold">Provider / model comparison</h2>
              {data.providers.length === 0 && data.benchmarks.length === 0 ? (
                <EmptyState title="No runs yet" />
              ) : (
                <div className="space-y-4 text-sm">
                  {data.providers.length > 0 && (
                    <table className="w-full">
                      <caption className="mb-1 text-left text-xs text-slate-500">Your documents</caption>
                      <thead className="text-left text-xs text-slate-500"><tr><th className="py-1 font-medium">Provider</th><th className="py-1 text-right font-medium">Runs</th><th className="py-1 text-right font-medium">Failed</th><th className="py-1 text-right font-medium">Avg extract</th></tr></thead>
                      <tbody className="divide-y divide-slate-100">
                        {data.providers.map((p) => (
                          <tr key={`${p.provider}-${p.model}`}><td className="py-1">{p.provider} · {p.model}</td><td className="py-1 text-right tabular-nums">{p.runs}</td>
                            <td className="py-1 text-right tabular-nums">{p.failed}</td><td className="py-1 text-right tabular-nums">{formatSeconds(p.avg_extract_seconds)}</td></tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                  {data.benchmarks.length > 0 && (
                    <table className="w-full">
                      <caption className="mb-1 text-left text-xs text-slate-500">Benchmark (synthetic invoices)</caption>
                      <thead className="text-left text-xs text-slate-500"><tr><th className="py-1 font-medium">Provider</th><th className="py-1 text-right font-medium">Field acc.</th><th className="py-1 text-right font-medium">Line F1</th><th className="py-1 text-right font-medium">Avg / doc</th></tr></thead>
                      <tbody className="divide-y divide-slate-100">
                        {data.benchmarks.map((b) => (
                          <tr key={b.provider}><td className="py-1">{b.provider} · {b.model} <span className="text-xs text-slate-400">({b.documents} docs)</span></td>
                            <td className="py-1 text-right tabular-nums">{pct(b.field_accuracy)}</td><td className="py-1 text-right tabular-nums">{pct(b.line_item_f1)}</td>
                            <td className="py-1 text-right tabular-nums">{formatSeconds(b.avg_seconds)}</td></tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                </div>
              )}
            </Card>
          </div>
        </div>
      )}
    </>
  )
}
