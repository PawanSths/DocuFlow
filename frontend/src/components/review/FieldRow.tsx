import { AlertTriangle, ShieldCheck, XCircle } from 'lucide-react'
import type { ReactNode } from 'react'
import type { FieldData } from '../../api/invoices'

const MATCH_LABEL = { exact: 'exact match', fuzzy: 'approximate match', not_found: 'not found in document' }

export function IssueChips({ issues }: { issues: FieldData['issues'] }) {
  if (!issues.length) return null
  return (
    <div className="mt-1 flex flex-wrap gap-1">
      {issues.map((i) => (
        <span
          key={i.id}
          role="status"
          title={i.expected_value ? `Expected ${i.expected_value}, found ${i.actual_value ?? '—'}` : undefined}
          className={`inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-xs ${i.severity === 'ERROR' ? 'bg-red-50 text-red-700' : 'bg-amber-50 text-amber-800'}`}
        >
          {i.severity === 'ERROR' ? <XCircle className="h-3 w-3" /> : <AlertTriangle className="h-3 w-3" />}
          {i.message}
          {i.expected_value && <span className="opacity-75">(expected {i.expected_value})</span>}
        </span>
      ))}
    </div>
  )
}

interface Props {
  label: string
  field: FieldData
  selected: boolean
  onSelect: () => void
  onToggleVerify: () => void
  verifyDisabled?: boolean
  children: ReactNode // the input
  empty: boolean
}

// One reviewable field: input, evidence quote, verify toggle, warnings, missing highlight.
export default function FieldRow({ label, field, selected, onSelect, onToggleVerify, verifyDisabled, children, empty }: Props) {
  const ev = field.evidence
  return (
    <div
      onClick={onSelect}
      data-testid={`field-${field.path}`}
      className={`rounded-md border px-3 py-2 ${selected ? 'border-sky-500 ring-1 ring-sky-200' : 'border-transparent hover:border-slate-200'} ${empty ? 'border-l-4 border-l-amber-300 bg-amber-50/40' : ''}`}
    >
      <div className="flex items-center justify-between gap-2">
        <label className="text-xs font-medium text-slate-600">{label}</label>
        <div className="flex items-center gap-2">
          {empty && <span className="text-xs text-amber-700">Missing</span>}
          {field.source === 'human' && <span className="text-xs text-indigo-700">Edited</span>}
          {field.confidence !== null && <span className="text-xs text-slate-500" title="OCR confidence">OCR {Math.round(field.confidence * 100)}%</span>}
          <button
            type="button"
            aria-pressed={field.verified}
            aria-label={field.verified ? `Unverify ${label}` : `Verify ${label}`}
            disabled={verifyDisabled}
            onClick={(e) => { e.stopPropagation(); onToggleVerify() }}
            className={`rounded p-0.5 disabled:opacity-40 ${field.verified ? 'text-emerald-600' : 'text-slate-300 hover:text-slate-500'}`}
          >
            <ShieldCheck className="h-4 w-4" />
          </button>
        </div>
      </div>
      <div className="mt-1">{children}</div>
      {ev?.text && (
        <p className="mt-1 truncate text-xs text-slate-500" title={ev.text}>
          “{ev.text}” <span className={ev.match_type === 'not_found' ? 'text-amber-700' : 'text-slate-400'}>· {MATCH_LABEL[ev.match_type]}</span>
        </p>
      )}
      {field.original_value !== null && field.source === 'human' && field.original_value !== field.value && (
        <p className="text-xs text-slate-400">Extracted: {field.original_value}</p>
      )}
      <IssueChips issues={field.issues} />
    </div>
  )
}
