import { apiFetch } from './client'

export interface BenchmarkSummary {
  provider: string
  model: string | null
  generated_at: string
  documents: number
  file: string | null
  field_accuracy: number | null
  date_accuracy: number | null
  numeric_accuracy: number | null
  line_item_f1: number | null
  schema_valid_rate: number | null
  missing_field_detection: number | null
  unsupported_value_rate: number | null
  avg_seconds: number | null
  p95_seconds: number | null
  per_field: Record<string, number | null>
  groups: Record<string, number | null>
}

export interface Analytics {
  totals: { documents: number; processed: number; failed: number; approved: number; rejected: number }
  timing: { avg_parse_seconds: number | null; avg_extract_seconds: number | null }
  human_correction_rate: { edited_fields: number; extracted_fields: number; reviewed_invoices: number; rate: number | null }
  most_corrected_fields: { field_path: string; count: number }[]
  providers: { provider: string; model: string; runs: number; failed: number; avg_extract_seconds: number | null }[]
  benchmarks: BenchmarkSummary[]
}

export const getAnalytics = () => apiFetch<Analytics>('/api/stats/analytics')
