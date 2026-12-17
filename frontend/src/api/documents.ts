import { apiFetch, ApiError, toApiError } from './client'

export interface DocumentItem {
  id: string
  original_filename: string
  mime_type: string
  size_bytes: number
  sha256: string
  page_count: number | null
  doc_type: string
  status: string
  error_message: string | null
  uploaded_at: string
  updated_at: string
  latest_run_id: string | null
  invoice_id: string | null
  supplier_name: string | null
  invoice_number: string | null
  total_amount: string | null
  currency: string | null
  validation_status: string | null
  review_status: string | null
}

export interface DocumentPage {
  items: DocumentItem[]
  total: number
  page: number
  page_size: number
}

export interface DashboardStats {
  total_documents: number
  processed: number
  pending_review: number
  failed: number
  average_processing_seconds: number | null
  field_accuracy: number | null
  field_accuracy_source: string | null
  recent_documents: DocumentItem[]
}

export interface DocumentFilters {
  status?: string
  review_status?: string
  q?: string
  page?: number
  page_size?: number
}

export function listDocuments(filters: DocumentFilters): Promise<DocumentPage> {
  const params = new URLSearchParams()
  Object.entries(filters).forEach(([k, v]) => {
    if (v !== undefined && v !== '') params.set(k, String(v))
  })
  return apiFetch(`/api/documents?${params}`)
}

export const getDocument = (id: string) => apiFetch<DocumentItem>(`/api/documents/${id}`)
export const deleteDocument = (id: string) => apiFetch<void>(`/api/documents/${id}`, { method: 'DELETE' })
export const getDashboard = () => apiFetch<DashboardStats>('/api/stats/dashboard')

// XMLHttpRequest instead of fetch because fetch cannot report upload progress.
export function uploadDocument(file: File, onProgress: (percent: number) => void): Promise<DocumentItem> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('POST', '/api/documents')
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) onProgress(Math.round((e.loaded / e.total) * 100))
    }
    xhr.onload = () => {
      let body: unknown = null
      try {
        body = JSON.parse(xhr.responseText)
      } catch {
        /* non-JSON response */
      }
      if (xhr.status >= 200 && xhr.status < 300) resolve(body as DocumentItem)
      else reject(toApiError(xhr.status, body))
    }
    xhr.onerror = () => reject(new ApiError(0, 'NETWORK_ERROR', 'Upload failed: cannot reach the backend.'))
    const form = new FormData()
    form.append('file', file)
    xhr.send(form)
  })
}
