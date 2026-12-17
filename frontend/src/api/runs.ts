import { apiFetch } from './client'

export interface Run {
  id: string
  document_id: string
  status: string
  error_message: string | null
  parse_method: string | null
  ocr_engine: string | null
  provider: string | null
  model_name: string | null
  prompt_version: string | null
  parse_seconds: number | null
  extract_seconds: number | null
  prompt_tokens: number | null
  completion_tokens: number | null
  started_at: string
  finished_at: string | null
  page_count: number | null
}

export const getRun = (id: string) => apiFetch<Run>(`/api/runs/${id}`)
export const listDocumentRuns = (documentId: string) => apiFetch<Run[]>(`/api/documents/${documentId}/runs`)
export const reprocessDocument = (documentId: string) =>
  apiFetch<Run>(`/api/documents/${documentId}/process`, { method: 'POST' })

export const isRunFinished = (run: Run | undefined) => Boolean(run?.finished_at) || Boolean(run?.status.endsWith('_FAILED'))
