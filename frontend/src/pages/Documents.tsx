import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { ChevronLeft, ChevronRight, Download, Search } from 'lucide-react'
import { invoicesCsvUrl } from '../api/invoices'
import { useState } from 'react'
import { Link } from 'react-router'
import { listDocuments } from '../api/documents'
import DocumentsTable from '../components/DocumentsTable'
import { buttonClass, Card, EmptyState, ErrorBox, inputClass, PageHeader, secondaryButtonClass } from '../components/ui'

const STATUSES = ['UPLOADED', 'PARSING', 'PARSED', 'EXTRACTING', 'EXTRACTED', 'VALIDATED', 'PARSE_FAILED', 'EXTRACTION_FAILED']
const REVIEW_STATUSES = ['PENDING', 'APPROVED', 'REJECTED']
const PAGE_SIZE = 20

export default function Documents() {
  const [status, setStatus] = useState('')
  const [reviewStatus, setReviewStatus] = useState('')
  const [q, setQ] = useState('')
  const [page, setPage] = useState(1)

  const { data, error, isLoading } = useQuery({
    queryKey: ['documents', status, reviewStatus, q, page],
    queryFn: () => listDocuments({ status, review_status: reviewStatus, q, page, page_size: PAGE_SIZE }),
    placeholderData: keepPreviousData,
    refetchInterval: 5000,
  })
  const pages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1
  const filtered = Boolean(status || reviewStatus || q)

  return (
    <>
      <PageHeader
        title="Documents"
        subtitle="All uploaded files and their extraction results"
        actions={
          <div className="flex gap-2">
            <a href={invoicesCsvUrl('all')} download className={secondaryButtonClass}><Download className="h-4 w-4" /> CSV (all)</a>
            <a href={invoicesCsvUrl('approved')} download className={secondaryButtonClass}><Download className="h-4 w-4" /> CSV (approved)</a>
            <a href={invoicesCsvUrl('approved', true)} download className={secondaryButtonClass}><Download className="h-4 w-4" /> Approved + line items</a>
          </div>
        }
      />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            className={`${inputClass} w-72 pl-9`}
            placeholder="Search file, supplier, invoice no."
            value={q}
            onChange={(e) => { setQ(e.target.value); setPage(1) }}
          />
        </div>
        <select aria-label="Processing status" className={inputClass} value={status}
          onChange={(e) => { setStatus(e.target.value); setPage(1) }}>
          <option value="">All statuses</option>
          {STATUSES.map((s) => <option key={s} value={s}>{s.replace(/_/g, ' ')}</option>)}
        </select>
        <select aria-label="Review status" className={inputClass} value={reviewStatus}
          onChange={(e) => { setReviewStatus(e.target.value); setPage(1) }}>
          <option value="">All review states</option>
          {REVIEW_STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
        </select>
      </div>
      {error && <ErrorBox error={error} />}
      <Card>
        {isLoading && <p className="p-4 text-sm text-slate-500">Loading…</p>}
        {data && data.items.length === 0 && (
          filtered ? (
            <EmptyState title="No matching documents" message="Try a different filter or search term." />
          ) : (
            <EmptyState title="No documents yet" message="Uploaded invoices will appear here."
              action={<Link to="/upload" className={buttonClass}>Upload invoice</Link>} />
          )
        )}
        {data && data.items.length > 0 && <DocumentsTable documents={data.items} />}
      </Card>
      {data && data.total > PAGE_SIZE && (
        <div className="mt-4 flex items-center justify-end gap-3 text-sm text-slate-600">
          <span>Page {page} of {pages} · {data.total} documents</span>
          <button className={secondaryButtonClass} disabled={page <= 1} onClick={() => setPage(page - 1)} aria-label="Previous page">
            <ChevronLeft className="h-4 w-4" />
          </button>
          <button className={secondaryButtonClass} disabled={page >= pages} onClick={() => setPage(page + 1)} aria-label="Next page">
            <ChevronRight className="h-4 w-4" />
          </button>
        </div>
      )}
    </>
  )
}
