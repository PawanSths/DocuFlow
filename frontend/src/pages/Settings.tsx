import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AlertTriangle, CheckCircle2, RefreshCw, XCircle } from 'lucide-react'
import { useEffect } from 'react'
import { useForm } from 'react-hook-form'
import { z } from 'zod'
import { type AppSettings, getSettings, updateSettings } from '../api/settings'
import { buttonClass, Card, ErrorBox, inputClass, PageHeader, secondaryButtonClass } from '../components/ui'

const schema = z.object({
  llm_provider: z.enum(['fixture', 'ollama', 'gemini']),
  ollama_base_url: z.string().url('Must be a URL such as http://localhost:11434'),
  ollama_model: z.string().min(1, 'Required'),
  ollama_num_ctx: z.coerce.number().int().min(2048).max(131072),
  ollama_timeout_seconds: z.coerce.number().int().min(30).max(3600),
  gemini_model: z.string().min(1, 'Required'),
  amount_tolerance: z.string().regex(/^\d+(\.\d+)?$/, 'A number such as 0.01'),
  low_ocr_confidence: z.coerce.number().min(0).max(1),
  date_dayfirst: z.boolean(),
})
type FormIn = z.input<typeof schema>
type FormOut = z.output<typeof schema>

const PROVIDERS = [
  { value: 'fixture', label: 'Built-in rules (offline)', hint: 'Regex and layout rules. Always available, no AI model.' },
  { value: 'ollama', label: 'Ollama (local AI)', hint: 'Runs a model on this computer. Private, but slow on CPU (1–4 min per invoice).' },
  { value: 'gemini', label: 'Gemini (hosted)', hint: 'Sends document text to Google. Requires opt-in in backend/.env.' },
] as const

function toForm(s: AppSettings): FormIn {
  return {
    llm_provider: s.llm_provider, ollama_base_url: s.ollama_base_url, ollama_model: s.ollama_model,
    ollama_num_ctx: s.ollama_num_ctx, ollama_timeout_seconds: s.ollama_timeout_seconds, gemini_model: s.gemini_model,
    amount_tolerance: String(s.amount_tolerance), low_ocr_confidence: s.low_ocr_confidence, date_dayfirst: s.date_dayfirst,
  }
}

function Field({ label, error, children, hint }: { label: string; error?: string; children: React.ReactNode; hint?: string }) {
  return (
    <label className="block text-sm">
      <span className="font-medium text-slate-700">{label}</span>
      <div className="mt-1">{children}</div>
      {hint && !error && <span className="mt-1 block text-xs text-slate-500">{hint}</span>}
      {error && <span className="mt-1 block text-xs text-red-700">{error}</span>}
    </label>
  )
}

export default function Settings() {
  const queryClient = useQueryClient()
  const { data, error, isLoading, refetch, isFetching } = useQuery({ queryKey: ['settings'], queryFn: getSettings })
  const form = useForm<FormIn, unknown, FormOut>({ resolver: zodResolver(schema) })
  const { register, handleSubmit, reset, watch, formState } = form
  const mutation = useMutation({
    mutationFn: (values: FormOut) => updateSettings(values),
    onSuccess: (saved) => {
      queryClient.setQueryData(['settings'], saved)
      reset(toForm(saved))
    },
  })

  useEffect(() => {
    if (data) reset(toForm(data))
  }, [data, reset])

  const provider = watch('llm_provider')
  const status = data?.provider_status

  return (
    <>
      <PageHeader title="Settings" subtitle="Extraction provider, validation tolerances and system health" />
      {error && <ErrorBox error={error} />}
      {isLoading && <p className="text-sm text-slate-500">Loading…</p>}
      {data && (
        <form onSubmit={handleSubmit((v) => mutation.mutate(v))} className="grid max-w-5xl gap-6 lg:grid-cols-3">
          <div className="space-y-6 lg:col-span-2">
            <Card className="p-5">
              <h2 className="mb-4 text-sm font-semibold">Extraction provider</h2>
              <div className="space-y-2">
                {PROVIDERS.map((p) => {
                  const disabled = p.value === 'gemini' && !data.gemini_available
                  return (
                    <label key={p.value} className={`flex gap-3 rounded-md border p-3 ${provider === p.value ? 'border-slate-900' : 'border-slate-200'} ${disabled ? 'opacity-50' : 'cursor-pointer'}`}>
                      <input type="radio" value={p.value} disabled={disabled} {...register('llm_provider')} className="mt-1" />
                      <span>
                        <span className="block text-sm font-medium">{p.label}</span>
                        <span className="block text-xs text-slate-500">{p.hint}{disabled && ' Currently disabled.'}</span>
                      </span>
                    </label>
                  )
                })}
              </div>
              {provider === 'ollama' && (
                <div className="mt-4 grid gap-4 sm:grid-cols-2">
                  <Field label="Ollama URL" error={formState.errors.ollama_base_url?.message}>
                    <input className={`${inputClass} w-full`} {...register('ollama_base_url')} />
                  </Field>
                  <Field label="Model" error={formState.errors.ollama_model?.message}>
                    <input className={`${inputClass} w-full`} {...register('ollama_model')} />
                  </Field>
                  <Field label="Context window (tokens)" error={formState.errors.ollama_num_ctx?.message} hint="Longer documents need more; uses more RAM.">
                    <input type="number" className={`${inputClass} w-full`} {...register('ollama_num_ctx')} />
                  </Field>
                  <Field label="Timeout (seconds)" error={formState.errors.ollama_timeout_seconds?.message}>
                    <input type="number" className={`${inputClass} w-full`} {...register('ollama_timeout_seconds')} />
                  </Field>
                </div>
              )}
              {(provider === 'gemini' || data.gemini_available) && (
                <div className="mt-4 flex gap-2 rounded-md border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                  <span>
                    Privacy: Gemini sends the document text to Google. On the free tier, Google may use prompts to improve
                    its products and human reviewers may read them. Do not use it for confidential invoices.
                  </span>
                </div>
              )}
              {provider === 'gemini' && (
                <div className="mt-4">
                  <Field label="Gemini model" error={formState.errors.gemini_model?.message}>
                    <input className={`${inputClass} w-full`} {...register('gemini_model')} />
                  </Field>
                </div>
              )}
            </Card>

            <Card className="p-5">
              <h2 className="mb-4 text-sm font-semibold">Validation</h2>
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="Amount tolerance" error={formState.errors.amount_tolerance?.message} hint="Allowed rounding difference when checking totals.">
                  <input className={`${inputClass} w-full`} {...register('amount_tolerance')} />
                </Field>
                <Field label="Low OCR confidence threshold" error={formState.errors.low_ocr_confidence?.message} hint="Fields read by OCR below this score need review (0–1).">
                  <input type="number" step="0.01" className={`${inputClass} w-full`} {...register('low_ocr_confidence')} />
                </Field>
              </div>
              <label className="mt-4 flex items-center gap-2 text-sm">
                <input type="checkbox" {...register('date_dayfirst')} />
                Read ambiguous dates day-first (03/04/2026 = 3 April 2026)
              </label>
            </Card>

            <div className="flex items-center gap-3">
              <button type="submit" className={buttonClass} disabled={mutation.isPending || !formState.isDirty}>
                {mutation.isPending ? 'Saving…' : 'Save settings'}
              </button>
              {mutation.isSuccess && !formState.isDirty && <span className="text-sm text-emerald-700">Saved.</span>}
              {mutation.error && <ErrorBox error={mutation.error} />}
            </div>
          </div>

          <Card className="h-fit p-5">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-sm font-semibold">Provider health</h2>
              <button type="button" className={secondaryButtonClass} onClick={() => refetch()} aria-label="Refresh health">
                <RefreshCw className={`h-4 w-4 ${isFetching ? 'animate-spin' : ''}`} />
              </button>
            </div>
            {status && (
              <div className="space-y-2 text-sm">
                <div className="flex items-center gap-2">
                  {status.reachable && status.model_installed
                    ? <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                    : <XCircle className="h-4 w-4 text-red-600" />}
                  <span className="font-medium capitalize">{status.provider}</span>
                </div>
                <div className="text-slate-600">Model: {status.model}</div>
                <div className={status.reachable && status.model_installed ? 'text-slate-600' : 'text-red-700'}>{status.message}</div>
              </div>
            )}
            <div className="mt-4 border-t border-slate-100 pt-3 text-xs text-slate-500">
              Upload limit {data.max_upload_mb} MB · max {data.max_pages} pages. Health reflects saved settings.
            </div>
          </Card>
        </form>
      )}
    </>
  )
}
