import { useQueryClient } from '@tanstack/react-query'
import { CheckCircle2, FileUp, Loader2, XCircle } from 'lucide-react'
import { useCallback, useState } from 'react'
import { useDropzone } from 'react-dropzone'
import { ApiError } from '../api/client'
import { type DocumentItem, uploadDocument } from '../api/documents'
import ProcessingStepper from '../components/ProcessingStepper'
import { Card, PageHeader } from '../components/ui'
import { formatBytes } from '../lib/format'
import { validateUploadFile } from '../lib/uploadValidation'

type UploadState = { id: string } & (
  | { kind: 'uploading'; name: string; progress: number }
  | { kind: 'done'; doc: DocumentItem }
  | { kind: 'error'; name: string; message: string }
)

let nextId = 0

export default function Upload() {
  const queryClient = useQueryClient()
  const [uploads, setUploads] = useState<UploadState[]>([])

  const update = (state: UploadState) => setUploads((prev) => prev.map((u) => (u.id === state.id ? state : u)))

  const onDrop = useCallback(
    (files: File[]) => {
      files.forEach((file) => {
        const id = String(nextId++)
        const problem = validateUploadFile(file)
        if (problem) {
          setUploads((prev) => [...prev, { id, kind: 'error', name: file.name, message: problem }])
          return
        }
        setUploads((prev) => [...prev, { id, kind: 'uploading', name: file.name, progress: 0 }])
        uploadDocument(file, (progress) => update({ id, kind: 'uploading', name: file.name, progress }))
          .then((doc) => {
            update({ id, kind: 'done', doc })
            queryClient.invalidateQueries()
          })
          .catch((err: unknown) => {
            let message = err instanceof Error ? err.message : 'Upload failed.'
            if (err instanceof ApiError && err.code === 'DUPLICATE_DOCUMENT') {
              const id = (err.details as { existing_id?: string } | null)?.existing_id
              message = `Duplicate: this exact file was already uploaded${id ? ` (document ${id.slice(0, 8)}…)` : ''}.`
            }
            update({ id, kind: 'error', name: file.name, message })
          })
      })
    },
    [queryClient],
  )

  const { getRootProps, getInputProps, isDragActive } = useDropzone({ onDrop })

  return (
    <>
      <PageHeader title="Upload" subtitle="PDF, PNG or JPG invoices, up to 10 MB each" />
      <div
        {...getRootProps()}
        className={`flex cursor-pointer flex-col items-center justify-center rounded-lg border-2 border-dashed px-6 py-14 text-center ${
          isDragActive ? 'border-sky-400 bg-sky-50' : 'border-slate-300 bg-white hover:border-slate-400'
        }`}
      >
        <input {...getInputProps()} data-testid="file-input" />
        <FileUp className="mb-3 h-8 w-8 text-slate-400" />
        <p className="font-medium text-slate-700">Drag and drop invoices here</p>
        <p className="mt-1 text-sm text-slate-500">or click to choose files</p>
      </div>

      {uploads.length > 0 && (
        <Card className="mt-6 divide-y divide-slate-100">
          {uploads.map((u) => (
            <div key={u.id} className="flex items-start gap-3 px-4 py-3 text-sm">
              {u.kind === 'uploading' && <Loader2 className="h-4 w-4 animate-spin text-sky-600" />}
              {u.kind === 'done' && <CheckCircle2 className="h-4 w-4 text-emerald-600" />}
              {u.kind === 'error' && <XCircle className="h-4 w-4 text-red-600" />}
              <div className="min-w-0 flex-1">
                <div className="truncate font-medium">{u.kind === 'done' ? u.doc.original_filename : u.name}</div>
                {u.kind === 'uploading' && (
                  <div className="mt-1.5 h-1.5 w-full rounded bg-slate-100">
                    <div className="h-1.5 rounded bg-sky-600" style={{ width: `${u.progress}%` }} />
                  </div>
                )}
                {u.kind === 'error' && <div className="text-red-700">{u.message}</div>}
                {u.kind === 'done' && (
                  <>
                    <div className="text-slate-500">{formatBytes(u.doc.size_bytes)}</div>
                    {u.doc.latest_run_id && <ProcessingStepper runId={u.doc.latest_run_id} />}
                  </>
                )}
              </div>
              {u.kind === 'uploading' && <span className="tabular-nums text-slate-500">{u.progress}%</span>}
            </div>
          ))}
        </Card>
      )}
    </>
  )
}
