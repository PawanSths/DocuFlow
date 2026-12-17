import { useQuery } from '@tanstack/react-query'
import { AlertTriangle, CheckCircle2, Clock, FileText, Gauge, Hourglass } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { getDashboard } from '../api/documents'
import DocumentsTable from '../components/DocumentsTable'
import { buttonClass, Card, EmptyState, ErrorBox, PageHeader } from '../components/ui'
import { formatSeconds } from '../lib/format'

function StatCard({ label, value, icon, hint }: { label: string; value: ReactNode; icon: ReactNode; hint?: string }) {
  return (
    <Card className="p-5">
      <div className="flex items-center justify-between text-sm text-slate-500">
        {label}
        <span className="text-slate-400">{icon}</span>
      </div>
      <div className="mt-2 text-2xl font-semibold tabular-nums">{value}</div>
      {hint && <div className="mt-1 text-xs text-slate-500">{hint}</div>}
    </Card>
  )
}

export default function Dashboard() {
  const { data, error, isLoading } = useQuery({ queryKey: ['dashboard'], queryFn: getDashboard, refetchInterval: 5000 })

  return (
    <>
      <PageHeader
        title="Dashboard"
        subtitle="Overview of uploaded invoices and their processing state"
        actions={<Link to="/upload" className={buttonClass}>Upload invoice</Link>}
      />
      {error && <ErrorBox error={error} />}
      {isLoading && <p className="text-sm text-slate-500">Loading…</p>}
      {data && (
        <>
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-3 xl:grid-cols-6">
            <StatCard label="Total documents" value={data.total_documents} icon={<FileText className="h-4 w-4" />} />
            <StatCard label="Processed" value={data.processed} icon={<CheckCircle2 className="h-4 w-4" />} />
            <StatCard label="Pending review" value={data.pending_review} icon={<Hourglass className="h-4 w-4" />} />
            <StatCard label="Failed" value={data.failed} icon={<AlertTriangle className="h-4 w-4" />} />
            <StatCard
              label="Avg. processing time"
              value={formatSeconds(data.average_processing_seconds)}
              icon={<Clock className="h-4 w-4" />}
              hint={data.average_processing_seconds === null ? 'No completed runs yet' : undefined}
            />
            <StatCard
              label="Field accuracy"
              value={data.field_accuracy === null ? '—' : `${(data.field_accuracy * 100).toFixed(1)}%`}
              icon={<Gauge className="h-4 w-4" />}
              hint={data.field_accuracy_source ?? 'No benchmark report yet'}
            />
          </div>
          <Card className="mt-6">
            <div className="border-b border-slate-200 px-4 py-3 text-sm font-semibold">Recent documents</div>
            {data.recent_documents.length === 0 ? (
              <EmptyState
                title="No documents yet"
                message="Upload a PDF or image invoice to get started."
                action={<Link to="/upload" className={buttonClass}>Upload invoice</Link>}
              />
            ) : (
              <DocumentsTable documents={data.recent_documents} compact />
            )}
          </Card>
        </>
      )}
    </>
  )
}
