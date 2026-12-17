import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, Loader2, X } from 'lucide-react'
import { useEffect } from 'react'
import { getRun, isRunFinished, type Run } from '../api/runs'
import { formatSeconds } from '../lib/format'

const STAGES = [
  { key: 'UPLOADED', label: 'Uploaded' },
  { key: 'PARSING', label: 'Parsing' },
  { key: 'PARSED', label: 'Parsed' },
  { key: 'EXTRACTING', label: 'Extracting' },
  { key: 'EXTRACTED', label: 'Extracted' },
  { key: 'VALIDATED', label: 'Validated' },
]
const FAILED_AT: Record<string, string> = { PARSE_FAILED: 'PARSING', EXTRACTION_FAILED: 'EXTRACTING' }

type StageState = 'done' | 'active' | 'failed' | 'todo'

export function stageStates(run: Run): StageState[] {
  const failedStage = FAILED_AT[run.status]
  const current = STAGES.findIndex((s) => s.key === (failedStage ?? run.status))
  const finished = isRunFinished(run)
  return STAGES.map((_, i) => {
    if (i < current) return 'done'
    if (i > current) return 'todo'
    if (failedStage) return 'failed'
    return finished || !['PARSING', 'EXTRACTING'].includes(run.status) ? 'done' : 'active'
  })
}

const DOT: Record<StageState, string> = {
  done: 'bg-emerald-600 text-white',
  active: 'bg-sky-600 text-white',
  failed: 'bg-red-600 text-white',
  todo: 'bg-slate-200 text-slate-500',
}

export default function ProcessingStepper({ runId }: { runId: string }) {
  const queryClient = useQueryClient()
  const { data: run, error } = useQuery({
    queryKey: ['run', runId],
    queryFn: () => getRun(runId),
    refetchInterval: (query) => (isRunFinished(query.state.data) ? false : 2000),
  })
  const finished = isRunFinished(run)

  useEffect(() => {
    if (finished) queryClient.invalidateQueries({ queryKey: ['documents'] })
  }, [finished, queryClient])

  if (error) return <p className="text-xs text-red-700">Could not load processing status.</p>
  if (!run) return <p className="text-xs text-slate-500">Loading status…</p>
  const states = stageStates(run)

  return (
    <div className="mt-2">
      <ol className="flex flex-wrap items-center gap-x-2 gap-y-1">
        {STAGES.map((stage, i) => (
          <li key={stage.key} className="flex items-center gap-1.5 text-xs" data-state={states[i]}>
            <span className={`flex h-4 w-4 items-center justify-center rounded-full ${DOT[states[i]]}`}>
              {states[i] === 'done' && <Check className="h-3 w-3" />}
              {states[i] === 'active' && <Loader2 className="h-3 w-3 animate-spin" />}
              {states[i] === 'failed' && <X className="h-3 w-3" />}
            </span>
            <span className={states[i] === 'todo' ? 'text-slate-400' : 'text-slate-700'}>{stage.label}</span>
            {i < STAGES.length - 1 && <span className="mx-1 h-px w-4 bg-slate-300" />}
          </li>
        ))}
      </ol>
      {run.error_message && <p className="mt-1.5 text-xs text-red-700">{run.error_message}</p>}
      {finished && !run.error_message && (
        <p className="mt-1.5 text-xs text-slate-500">
          Finished at {run.status.toLowerCase()} · {run.page_count ?? '?'} page(s) via{' '}
          {run.parse_method === 'pdf_text' ? 'PDF text' : run.parse_method === 'ocr' ? `OCR (${run.ocr_engine})` : run.parse_method}
          {' · '}parse {formatSeconds(run.parse_seconds)}
        </p>
      )}
    </div>
  )
}
