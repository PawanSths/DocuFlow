import { apiFetch } from './client'

export interface Issue {
  id: string
  field_path: string | null
  rule_code: string
  severity: 'ERROR' | 'WARNING'
  message: string
  expected_value: string | null
  actual_value: string | null
}

export interface Evidence {
  text: string | null
  page_number: number | null
  bbox: [number, number, number, number] | null
  match_type: 'exact' | 'fuzzy' | 'not_found'
  match_score: number | null
}

export interface FieldData {
  path: string
  value: string | null
  value_type: 'string' | 'date' | 'decimal'
  original_value: string | null
  raw_value: string | null
  source: string | null
  verified: boolean
  confidence: number | null
  evidence: Evidence | null
  issues: Issue[]
}

export interface LineItemData {
  position: number
  verified: boolean
  evidence: Evidence | null
  fields: Record<'description' | 'quantity' | 'unit_price' | 'tax_amount' | 'line_total', FieldData>
  issues: Issue[]
}

export interface InvoiceDetail {
  id: string
  document_id: string
  original_filename: string
  extraction_run_id: string | null
  provider: string | null
  model_name: string | null
  parse_method: string | null
  validation_status: string | null
  review_status: string
  reviewed_at: string | null
  reject_reason: string | null
  pages: { number: number; width: number; height: number }[]
  fields: FieldData[]
  line_items: LineItemData[]
  next_line_position: number
  issues: Issue[]
}

export interface Correction {
  id: string
  field_path: string
  previous_value: string | null
  new_value: string | null
  previous_source: string | null
  action: string
  corrected_at: string
}

export interface FieldEdit {
  field_path: string
  value: string | null
}

const json = (body: unknown): RequestInit => ({
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})

export const getInvoice = (id: string) => apiFetch<InvoiceDetail>(`/api/invoices/${id}`)
export const editFields = (id: string, edits: FieldEdit[]) =>
  apiFetch<InvoiceDetail>(`/api/invoices/${id}/fields`, { method: 'PATCH', ...json(edits) })
export const verifyFields = (id: string, field_paths: string[], verified: boolean) =>
  apiFetch<InvoiceDetail>(`/api/invoices/${id}/fields/verify`, { method: 'POST', ...json({ field_paths, verified }) })
export const approveInvoice = (id: string, force = false) =>
  apiFetch<InvoiceDetail>(`/api/invoices/${id}/approve`, { method: 'POST', ...json({ force }) })
export const rejectInvoice = (id: string, reason: string) =>
  apiFetch<InvoiceDetail>(`/api/invoices/${id}/reject`, { method: 'POST', ...json({ reason }) })
export const listCorrections = (id: string) => apiFetch<Correction[]>(`/api/invoices/${id}/corrections`)

export const invoiceJsonUrl = (id: string) => `/api/export/invoices/${id}.json`
export const invoicesCsvUrl = (status: 'all' | 'approved' | 'rejected' | 'pending', lineItems = false) =>
  `/api/export/invoices.csv?status=${status}${lineItems ? '&include=line_items' : ''}`
