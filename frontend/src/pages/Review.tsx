import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CheckCircle2, Download, RotateCcw, Trash2, XCircle } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { useFieldArray, useForm } from 'react-hook-form'
import { Link, useNavigate, useParams } from 'react-router'
import { ApiError } from '../api/client'
import { deleteDocument, getDocument } from '../api/documents'
import {
  approveInvoice, editFields, getInvoice, type InvoiceDetail, invoiceJsonUrl, rejectInvoice, verifyFields,
} from '../api/invoices'
import { reprocessDocument } from '../api/runs'
import ProcessingStepper from '../components/ProcessingStepper'
import FieldRow from '../components/review/FieldRow'
import LineItemsTable from '../components/review/LineItemsTable'
import PageViewer, { type Box } from '../components/review/PageViewer'
import { diffEdits, makeSchema, type ReviewForm, toForm } from '../components/review/reviewForm'
import { buttonClass, Card, ErrorBox, inputClass, secondaryButtonClass, StatusBadge } from '../components/ui'
import { FIELD_LABELS, SECTIONS } from '../lib/fields'

const ACTIVE = ['UPLOADED', 'PARSING', 'PARSED', 'EXTRACTING', 'EXTRACTED']

// Issues on a line-item cell select the whole row, which is what has an evidence box.
const issueTarget = (path: string) => (path.startsWith('line_items[') ? path.slice(0, path.indexOf(']') + 1) : path)

export default function Review() {
  const { id = '' } = useParams()
  const { data: doc, error: docError } = useQuery({
    queryKey: ['document', id],
    queryFn: () => getDocument(id),
    refetchInterval: (q) => (q.state.data && ACTIVE.includes(q.state.data.status) ? 2000 : false),
  })
  const actions = useDocumentActions(id)

  if (docError) return <ErrorBox error={docError} />
  if (!doc) return <p className="text-sm text-slate-500">Loading…</p>
  if (!doc.invoice_id || ACTIVE.includes(doc.status)) {
    return (
      <Card className="max-w-2xl p-6">
        <h1 className="text-lg font-semibold">{doc.original_filename}</h1>
        <div className="mt-2"><StatusBadge status={doc.status} /></div>
        {doc.latest_run_id && ACTIVE.includes(doc.status) && <ProcessingStepper runId={doc.latest_run_id} />}
        {doc.error_message && <div className="mt-4"><ErrorBox error={new Error(doc.error_message)} /></div>}
        {!ACTIVE.includes(doc.status) && (
          <div className="mt-4 flex gap-2">
            <button className={buttonClass} onClick={() => actions.rerun.mutate()} disabled={actions.rerun.isPending}>
              <RotateCcw className="h-4 w-4" /> Re-run processing
            </button>
            <button className={secondaryButtonClass} onClick={actions.confirmDelete} disabled={actions.remove.isPending}>
              <Trash2 className="h-4 w-4" /> Delete
            </button>
          </div>
        )}
        {(actions.rerun.error || actions.remove.error) && <div className="mt-3"><ErrorBox error={actions.rerun.error ?? actions.remove.error} /></div>}
      </Card>
    )
  }
  return <InvoiceReview invoiceId={doc.invoice_id} documentId={doc.id} />
}

function useDocumentActions(documentId: string) {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const rerun = useMutation({
    mutationFn: () => reprocessDocument(documentId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['document', documentId] }),
  })
  const remove = useMutation({
    mutationFn: () => deleteDocument(documentId),
    onSuccess: () => { queryClient.invalidateQueries(); navigate('/documents') },
  })
  return {
    rerun, remove,
    confirmRerun: () => {
      if (window.confirm('Re-run extraction with the current provider? Current values are replaced; correction history is kept.')) rerun.mutate()
    },
    confirmDelete: () => {
      if (window.confirm('Delete this document, its page images and all extracted data? This cannot be undone.')) remove.mutate()
    },
  }
}

function InvoiceReview({ invoiceId, documentId }: { invoiceId: string; documentId: string }) {
  const queryClient = useQueryClient()
  const { data, error } = useQuery({ queryKey: ['invoice', invoiceId], queryFn: () => getInvoice(invoiceId) })
  if (error) return <ErrorBox error={error} />
  if (!data) return <p className="text-sm text-slate-500">Loading…</p>
  return <ReviewWorkspace key={data.extraction_run_id} detail={data} documentId={documentId}
    onSaved={(d) => {
      queryClient.setQueryData(['invoice', invoiceId], d)
      queryClient.invalidateQueries({ queryKey: ['documents'] })
      queryClient.invalidateQueries({ queryKey: ['dashboard'] })
    }} />
}

function ReviewWorkspace({ detail, documentId, onSaved }: { detail: InvoiceDetail; documentId: string; onSaved: (d: InvoiceDetail) => void }) {
  const actions = useDocumentActions(documentId)
  const schema = useMemo(() => makeSchema(detail), [detail])
  const form = useForm<ReviewForm>({ resolver: zodResolver(schema), defaultValues: toForm(detail) })
  const { register, handleSubmit, reset, control, formState } = form
  const items = useFieldArray({ control, name: 'items', keyName: 'key' })
  const [deleted, setDeleted] = useState<number[]>([])
  const [selectedPath, setSelectedPath] = useState<string | null>(null)
  const [page, setPage] = useState(1)
  const [confirmForce, setConfirmForce] = useState<number | null>(null)
  const [rejecting, setRejecting] = useState(false)
  const [reason, setReason] = useState('')
  const dirty = formState.isDirty || deleted.length > 0

  const applyServer = (d: InvoiceDetail, keepEdits = false) => {
    onSaved(d)
    reset(toForm(d), { keepDirtyValues: keepEdits })
    if (!keepEdits) setDeleted([])
  }
  const save = useMutation({
    mutationFn: (values: ReviewForm) => editFields(detail.id, diffEdits(detail, values, deleted)),
    onSuccess: (d) => applyServer(d),
  })
  const verify = useMutation({
    mutationFn: ({ path, verified }: { path: string; verified: boolean }) => verifyFields(detail.id, [path], verified),
    onSuccess: (d) => applyServer(d, true),
  })
  const approve = useMutation({
    mutationFn: (force: boolean) => approveInvoice(detail.id, force),
    onSuccess: (d) => { setConfirmForce(null); applyServer(d) },
    onError: (err) => {
      if (err instanceof ApiError && err.code === 'UNRESOLVED_ERRORS') setConfirmForce((err.details as unknown[]).length)
    },
  })
  const reject = useMutation({
    mutationFn: () => rejectInvoice(detail.id, reason),
    onSuccess: (d) => { setRejecting(false); setReason(''); applyServer(d) },
  })

  const boxes: Box[] = useMemo(() => [
    ...detail.fields.filter((f) => f.evidence?.bbox && f.evidence.page_number)
      .map((f) => ({ path: f.path, page: f.evidence!.page_number!, bbox: f.evidence!.bbox! })),
    ...detail.line_items.filter((li) => li.evidence?.bbox && li.evidence.page_number)
      .map((li) => ({ path: `line_items[${li.position}]`, page: li.evidence!.page_number!, bbox: li.evidence!.bbox! })),
  ], [detail])

  const select = (path: string) => {
    setSelectedPath(path)
    const box = boxes.find((b) => b.path === path)
    if (box) setPage(box.page)
  }
  useEffect(() => { if (page > Math.max(detail.pages.length, 1)) setPage(1) }, [detail.pages.length, page])

  const fieldsByPath = new Map(detail.fields.map((f) => [f.path, f]))
  const savedItems = new Map(detail.line_items.map((li) => [li.position, li]))
  const errors = detail.issues.filter((i) => i.severity === 'ERROR')
  const warnings = detail.issues.filter((i) => i.severity === 'WARNING')
  const newCount = items.fields.filter((r) => r.isNew).length

  return (
    <form onSubmit={handleSubmit((v) => save.mutate(v))} className="-mx-8 -my-6 flex h-screen flex-col">
      <header className="flex items-center justify-between border-b border-slate-200 bg-white px-6 py-3">
        <div className="min-w-0">
          <Link to="/documents" className="text-xs text-slate-500 hover:underline">Documents</Link>
          <h1 className="truncate text-lg font-semibold">{detail.original_filename}</h1>
        </div>
        <div className="flex items-center gap-2 text-xs">
          <span className="text-slate-500">Validation</span><StatusBadge status={detail.validation_status} />
          <span className="ml-2 text-slate-500">Review</span><StatusBadge status={detail.review_status} />
          <span className="ml-2 text-slate-400">{detail.provider} · {detail.model_name}</span>
          <button type="button" className={`${secondaryButtonClass} ml-3`} onClick={actions.confirmRerun} disabled={actions.rerun.isPending}
            title="Extract again with the provider selected in Settings">
            <RotateCcw className="h-4 w-4" /> Re-run
          </button>
          <button type="button" className={secondaryButtonClass} onClick={actions.confirmDelete} disabled={actions.remove.isPending} aria-label="Delete document">
            <Trash2 className="h-4 w-4" />
          </button>
        </div>
      </header>

      <div className="grid min-h-0 flex-1 grid-cols-1 lg:grid-cols-2">
        <div className="min-h-0 border-r border-slate-200 bg-white">
          <PageViewer documentId={documentId} pages={detail.pages} page={page} onPageChange={setPage}
            boxes={boxes} selectedPath={selectedPath} onSelect={select} />
        </div>

        <div className="min-h-0 space-y-4 overflow-y-auto p-6">
          {(errors.length > 0 || warnings.length > 0) && (
            <Card className="p-4 text-sm">
              <div className="mb-2 font-medium">{errors.length} error(s), {warnings.length} warning(s)</div>
              <ul className="space-y-1">
                {detail.issues.map((i) => (
                  <li key={i.id}>
                    <button type="button" className="text-left hover:underline" onClick={() => i.field_path && select(issueTarget(i.field_path))}>
                      <span className={i.severity === 'ERROR' ? 'text-red-700' : 'text-amber-700'}>{i.rule_code.replace(/_/g, ' ')}</span>
                      <span className="text-slate-600"> · {i.field_path} · {i.message}</span>
                    </button>
                  </li>
                ))}
              </ul>
            </Card>
          )}

          {SECTIONS.map((section) => (
            <Card key={section.title} className="p-4">
              <h2 className="mb-2 text-sm font-semibold">{section.title}</h2>
              <div className="grid gap-1 sm:grid-cols-2">
                {section.fields.map((path) => {
                  const f = fieldsByPath.get(path)!
                  const err = formState.errors.fields?.[path]?.message
                  return (
                    <FieldRow key={path} label={FIELD_LABELS[path]} field={f} selected={selectedPath === path}
                      onSelect={() => select(path)} empty={f.value === null}
                      verifyDisabled={verify.isPending}
                      onToggleVerify={() => verify.mutate({ path, verified: !f.verified })}>
                      <input
                        type={f.value_type === 'date' ? 'date' : 'text'}
                        aria-label={`${section.title} ${FIELD_LABELS[path]}`}
                        className={`${inputClass} w-full py-1 ${err ? 'border-red-400' : ''}`}
                        {...register(`fields.${path}`)}
                      />
                      {err && <span className="text-xs text-red-700">{err}</span>}
                    </FieldRow>
                  )
                })}
              </div>
            </Card>
          ))}

          <Card className="p-4">
            <h2 className="mb-2 text-sm font-semibold">Line items</h2>
            <LineItemsTable
              rows={items.fields} register={register} errors={formState.errors} saved={savedItems}
              selectedPath={selectedPath} onSelect={select} verifyDisabled={verify.isPending}
              onAdd={() => items.append({ position: detail.next_line_position + newCount, isNew: true, description: '', quantity: '', unit_price: '', tax_amount: '', line_total: '' })}
              onRemove={(index) => {
                const row = items.fields[index]
                if (!row.isNew) setDeleted((d) => [...d, row.position])
                items.remove(index)
              }}
              onToggleVerify={(position, verified) => verify.mutate({ path: `line_items[${position}]`, verified })}
            />
          </Card>
          {detail.reject_reason && <p className="text-sm text-red-700">Rejected: {detail.reject_reason}</p>}
        </div>
      </div>

      <footer className="flex flex-wrap items-center gap-3 border-t border-slate-200 bg-white px-6 py-3">
        <button type="submit" className={buttonClass} disabled={!dirty || save.isPending}>
          {save.isPending ? 'Saving…' : 'Save changes'}
        </button>
        {dirty && <button type="button" className={secondaryButtonClass} onClick={() => { reset(toForm(detail)); setDeleted([]) }}>Discard</button>}
        {save.error && <span className="text-sm text-red-700">{save.error.message}</span>}
        <div className="ml-auto flex flex-wrap items-center gap-2">
          {confirmForce !== null && (
            <span className="flex items-center gap-2 text-sm text-red-700">
              {confirmForce} error(s) remain.
              <button type="button" className={secondaryButtonClass} onClick={() => approve.mutate(true)}>Approve anyway</button>
              <button type="button" className={secondaryButtonClass} onClick={() => setConfirmForce(null)}>Cancel</button>
            </span>
          )}
          {rejecting ? (
            <span className="flex items-center gap-2">
              <input autoFocus className={`${inputClass} w-64 py-1`} placeholder="Reason for rejection" value={reason}
                onChange={(e) => setReason(e.target.value)} />
              <button type="button" className={secondaryButtonClass} disabled={!reason.trim() || reject.isPending} onClick={() => reject.mutate()}>Confirm reject</button>
              <button type="button" className={secondaryButtonClass} onClick={() => setRejecting(false)}>Cancel</button>
            </span>
          ) : (
            <button type="button" className={secondaryButtonClass} onClick={() => setRejecting(true)}>
              <XCircle className="h-4 w-4" /> Reject
            </button>
          )}
          <button type="button" className={buttonClass} disabled={dirty || approve.isPending}
            title={dirty ? 'Save or discard your changes first' : undefined} onClick={() => approve.mutate(false)}>
            <CheckCircle2 className="h-4 w-4" /> Approve
          </button>
          <a href={invoiceJsonUrl(detail.id)} download className={secondaryButtonClass}>
            <Download className="h-4 w-4" /> JSON
          </a>
        </div>
        {(approve.error && !(approve.error instanceof ApiError && approve.error.code === 'UNRESOLVED_ERRORS')) && <ErrorBox error={approve.error} />}
        {reject.error && <ErrorBox error={reject.error} />}
      </footer>
    </form>
  )
}
