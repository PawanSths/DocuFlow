import { apiFetch } from './client'

export interface ProviderStatus {
  provider: string
  model: string
  reachable: boolean
  model_installed: boolean
  message: string
}

export interface AppSettings {
  llm_provider: 'fixture' | 'ollama' | 'gemini'
  ollama_base_url: string
  ollama_model: string
  ollama_num_ctx: number
  ollama_timeout_seconds: number
  gemini_model: string
  gemini_available: boolean
  amount_tolerance: string
  low_ocr_confidence: number
  date_dayfirst: boolean
  max_upload_mb: number
  max_pages: number
  provider_status: ProviderStatus
}

export type SettingsUpdate = Partial<
  Pick<AppSettings, 'llm_provider' | 'ollama_base_url' | 'ollama_model' | 'ollama_num_ctx' | 'ollama_timeout_seconds'
    | 'gemini_model' | 'amount_tolerance' | 'low_ocr_confidence' | 'date_dayfirst'>
>

export const getSettings = () => apiFetch<AppSettings>('/api/settings')
export const updateSettings = (body: SettingsUpdate) =>
  apiFetch<AppSettings>('/api/settings', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
