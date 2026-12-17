import { useQuery } from '@tanstack/react-query'
import { ArrowRight } from 'lucide-react'
import { Link, useSearchParams } from 'react-router'
import { getDocument, listDocuments } from '../api/documents'
import { listCorrections } from '../api/invoices'
import { listDocumentRuns } from '../api/runs'
import { Card, EmptyState, ErrorBox, PageHeader, StatusBadge } from '../components/ui'
import { formatDate, formatSeconds } from '../lib/format'

export default function History() {
  const [params, setParams] = useSearchParams()
  const selected = params.get('doc')
  const docs = useQuery({ queryKey: ['documents', 'history'], queryFn: () => listDocuments({ page_size: 100 }) })

  return (
    <>
      <PageHeader title="History" subtitle="Processing runs and human corrections per document" />
      {docs.error && <ErrorBox error={docs.error} />}
      {docs.data && docs.data.items.length === 0 && (
        <Card><EmptyState title="No documents yet" message="Runs and corrections appear here after processing." /></Card>
      )}
      {docs.data && docs.data.items.length > 0 && (
        <div className="grid gap-6 lg:grid-cols-3">
          <Card className="max-h-[75vh] overflow-y-auto">
            <ul className="divide-y divide-slate-100 text-sm">
              {docs.data.items.map((d) => (
                <li key={d.id}>
                  <button type="button" onClick={() => setParams({ doc: d.id })}
                    className={`w-full px-4 py-3 text-left hover:bg-slate-50 ${selected === d.id ? 'bg-slate-100' : ''}`}>
                    <div className="truncate font-medium">{d.original_filename}</div>
                    <div className="mt-0.5 flex items-center gap-2 text-xs text-slate-500">
                      {formatDate(d.uploaded_at)} <StatusBadge status={d.review_status ?? d.status} />
                    </div>
                  </button>
                </li>
              ))}
            </ul>
          </Card>
          <div className="space-y-6 lg:col-span-2">
            {selected ? <DocumentHistory documentId={selected} /> : (
              <Card><EmptyState title="Select a document" message="Choose a document on the left to see its history." /></Card>
            )}
          </div>
        </div>
      )}
    </>
  )
}

function DocumentHistory({ documentId }: { documentId: string }) {
  const doc = useQuery({ queryKey: ['document', documentId], queryFn: () => getDocument(documentId) })
  const runs = useQuery({ queryKey: ['runs', documentId], queryFn: () => listDocumentRuns(documentId) })
  const invoiceId = doc.data?.invoice_id
  const corrections = useQuery({
    queryKey: ['corrections', invoiceId], queryFn: () => listCorrections(invoiceId!), enabled: Boolean(invoiceId),
  })

  return (
    <>
      <Card>
        <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
          <span className="text-sm font-semibold">Extraction runs</span>
          {invoiceId && <Link to={`/documents/${documentId}/review`} className="text-sm text-sky-700 hover:underline">Open review</Link>}
        </div>
        {runs.error && <div className="p-4"><ErrorBox error={runs.error} /></div>}
        {runs.data && (
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-4 py-2 font-medium">Started</th><th className="px-4 py-2 font-medium">Status</th>
                <th className="px-4 py-2 font-medium">Method</th><th className="px-4 py-2 font-medium">Provider</th>
                <th className="px-4 py-2 font-medium">Parse</th><th className="px-4 py-2 font-medium">Extract</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {runs.data.map((r) => (
                <tr key={r.id} className="align-top">
                  <td className="whitespace-nowrap px-4 py-2">{formatDate(r.started_at)}</td>
                  <td className="px-4 py-2"><StatusBadge status={r.status} />
                    {r.error_message && <div className="mt-1 text-xs text-red-700">{r.error_message}</div>}</td>
                  <td className="px-4 py-2 text-slate-600">{r.parse_method ?? '—'}</td>
                  <td className="px-4 py-2 text-slate-600">{r.provider ? `${r.provider} · ${r.model_name}` : '—'}</td>
                  <td className="px-4 py-2 tabular-nums">{formatSeconds(r.parse_seconds)}</td>
                  <td className="px-4 py-2 tabular-nums">{formatSeconds(r.extract_seconds)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>

      <Card>
        <div className="border-b border-slate-200 px-4 py-3 text-sm font-semibold">Corrections</div>
        {!invoiceId && <EmptyState title="No extracted invoice" message="Corrections are possible after a successful extraction." />}
        {corrections.data && corrections.data.length === 0 && <EmptyState title="No corrections" message="Nobody has edited or verified this invoice yet." />}
        {corrections.data && corrections.data.length > 0 && (
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-4 py-2 font-medium">When</th><th className="px-4 py-2 font-medium">Field</th>
                <th className="px-4 py-2 font-medium">Action</th><th className="px-4 py-2 font-medium">Old → new</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {corrections.data.map((c) => (
                <tr key={c.id}>
                  <td className="whitespace-nowrap px-4 py-2">{formatDate(c.corrected_at)}</td>
                  <td className="px-4 py-2 font-mono text-xs">{c.field_path}</td>
                  <td className="px-4 py-2 capitalize">{c.action}</td>
                  <td className="px-4 py-2">
                    {c.action === 'edit' || c.action === 'delete' ? (
                      <span className="flex items-center gap-2">
                        <span className="text-slate-500 line-through">{c.previous_value ?? 'empty'}</span>
                        <ArrowRight className="h-3 w-3 text-slate-400" />
                        <span className="font-medium">{c.new_value ?? 'empty'}</span>
                      </span>
                    ) : <span className="text-slate-600">{c.new_value ?? '—'}</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
    </>
  )
}
