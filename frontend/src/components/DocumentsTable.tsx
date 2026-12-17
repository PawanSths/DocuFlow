import { Link } from 'react-router'
import type { DocumentItem } from '../api/documents'
import { formatDate, formatMoney } from '../lib/format'
import { StatusBadge } from './ui'

export default function DocumentsTable({ documents, compact = false }: { documents: DocumentItem[]; compact?: boolean }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
          <tr>
            <th className="px-4 py-3 font-medium">File name</th>
            <th className="px-4 py-3 font-medium">Uploaded</th>
            {!compact && <th className="px-4 py-3 font-medium">Type</th>}
            <th className="px-4 py-3 font-medium">Status</th>
            <th className="px-4 py-3 font-medium">Supplier</th>
            {!compact && <th className="px-4 py-3 font-medium">Invoice no.</th>}
            <th className="px-4 py-3 text-right font-medium">Total</th>
            <th className="px-4 py-3 font-medium">Review</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {documents.map((d) => (
            <tr key={d.id} className="hover:bg-slate-50">
              <td className="max-w-xs truncate px-4 py-3 font-medium" title={d.original_filename}>
                <Link to={`/documents/${d.id}/review`} className="text-slate-900 hover:underline">{d.original_filename}</Link>
                {d.error_message && <div className="truncate text-xs font-normal text-red-600">{d.error_message}</div>}
              </td>
              <td className="whitespace-nowrap px-4 py-3 text-slate-600">{formatDate(d.uploaded_at)}</td>
              {!compact && <td className="px-4 py-3 capitalize text-slate-600">{d.doc_type}</td>}
              <td className="px-4 py-3">
                <StatusBadge status={d.status} />
              </td>
              <td className="px-4 py-3 text-slate-600">{d.supplier_name ?? '—'}</td>
              {!compact && <td className="px-4 py-3 text-slate-600">{d.invoice_number ?? '—'}</td>}
              <td className="whitespace-nowrap px-4 py-3 text-right tabular-nums">{formatMoney(d.total_amount, d.currency)}</td>
              <td className="px-4 py-3">
                <StatusBadge status={d.review_status} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
