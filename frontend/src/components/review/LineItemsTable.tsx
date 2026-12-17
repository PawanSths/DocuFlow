import { Plus, ShieldCheck, Trash2 } from 'lucide-react'
import type { FieldArrayWithId, FieldErrors, UseFormRegister } from 'react-hook-form'
import type { LineItemData } from '../../api/invoices'
import { FIELD_LABELS, LINE_FIELDS } from '../../lib/fields'
import { secondaryButtonClass } from '../ui'
import { IssueChips } from './FieldRow'
import type { ReviewForm } from './reviewForm'

interface Props {
  rows: FieldArrayWithId<ReviewForm, 'items', 'key'>[]
  register: UseFormRegister<ReviewForm>
  errors: FieldErrors<ReviewForm>
  saved: Map<number, LineItemData>
  selectedPath: string | null
  onSelect: (path: string) => void
  onAdd: () => void
  onRemove: (index: number) => void
  onToggleVerify: (position: number, verified: boolean) => void
  verifyDisabled: boolean
}

export default function LineItemsTable({ rows, register, errors, saved, selectedPath, onSelect, onAdd, onRemove, onToggleVerify, verifyDisabled }: Props) {
  return (
    <div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-left text-xs text-slate-500">
            <tr>
              {LINE_FIELDS.map((f) => (
                <th key={f} className={`px-1 py-1 font-medium ${f === 'description' ? 'w-2/5' : ''}`}>{FIELD_LABELS[f]}</th>
              ))}
              <th className="w-16" />
            </tr>
          </thead>
          <tbody>
            {rows.map((row, index) => {
              const item = saved.get(row.position)
              const path = `line_items[${row.position}]`
              const selected = selectedPath === path
              return (
                <tr key={row.key} onClick={() => onSelect(path)} className={`align-top ${selected ? 'bg-sky-50' : ''}`}>
                  {LINE_FIELDS.map((f) => {
                    const err = errors.items?.[index]?.[f]?.message
                    const missing = !row.isNew && item && item.fields[f].value === null && f !== 'tax_amount'
                    return (
                      <td key={f} className="px-1 py-1">
                        <input
                          aria-label={`${FIELD_LABELS[f]} row ${index + 1}`}
                          className={`w-full rounded border px-2 py-1 text-sm ${err ? 'border-red-400' : missing ? 'border-amber-300 bg-amber-50/50' : 'border-slate-200'} ${f !== 'description' ? 'text-right tabular-nums' : ''}`}
                          {...register(`items.${index}.${f}`)}
                        />
                        {err && <div className="text-xs text-red-700">{err}</div>}
                      </td>
                    )
                  })}
                  <td className="whitespace-nowrap px-1 py-1 text-right">
                    {item && (
                      <button type="button" aria-pressed={item.verified} aria-label={`Verify row ${index + 1}`} disabled={verifyDisabled}
                        onClick={(e) => { e.stopPropagation(); onToggleVerify(row.position, !item.verified) }}
                        className={`p-1 disabled:opacity-40 ${item.verified ? 'text-emerald-600' : 'text-slate-300 hover:text-slate-500'}`}>
                        <ShieldCheck className="h-4 w-4" />
                      </button>
                    )}
                    <button type="button" aria-label={`Delete row ${index + 1}`} onClick={(e) => { e.stopPropagation(); onRemove(index) }}
                      className="p-1 text-slate-400 hover:text-red-600">
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </td>
                </tr>
              )
            })}
            {rows.map((row) => {
              const item = saved.get(row.position)
              return item && item.issues.length > 0 ? (
                <tr key={`${row.key}-issues`}><td colSpan={6} className="px-1 pb-1"><IssueChips issues={item.issues} /></td></tr>
              ) : null
            })}
          </tbody>
        </table>
      </div>
      {rows.length === 0 && <p className="py-3 text-sm text-slate-500">No line items were extracted.</p>}
      <button type="button" className={`${secondaryButtonClass} mt-2`} onClick={onAdd}>
        <Plus className="h-4 w-4" /> Add line item
      </button>
    </div>
  )
}
