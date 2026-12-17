// Form model for the review page and the diff that turns it into PATCH edits.
import { z } from 'zod'
import type { FieldEdit, InvoiceDetail } from '../../api/invoices'
import { checkValue, LINE_FIELDS } from '../../lib/fields'

export interface ItemRow {
  position: number
  isNew: boolean
  description: string
  quantity: string
  unit_price: string
  tax_amount: string
  line_total: string
}

export interface ReviewForm {
  fields: Record<string, string>
  items: ItemRow[]
}

const ITEM_TYPES = { description: 'string', quantity: 'decimal', unit_price: 'decimal', tax_amount: 'decimal', line_total: 'decimal' } as const

export function toForm(detail: InvoiceDetail): ReviewForm {
  return {
    fields: Object.fromEntries(detail.fields.map((f) => [f.path, f.value ?? ''])),
    items: detail.line_items.map((li) => ({
      position: li.position,
      isNew: false,
      description: li.fields.description.value ?? '',
      quantity: li.fields.quantity.value ?? '',
      unit_price: li.fields.unit_price.value ?? '',
      tax_amount: li.fields.tax_amount.value ?? '',
      line_total: li.fields.line_total.value ?? '',
    })),
  }
}

export function makeSchema(detail: InvoiceDetail) {
  const types = Object.fromEntries(detail.fields.map((f) => [f.path, f.value_type]))
  return z
    .object({
      fields: z.record(z.string(), z.string()),
      items: z.array(z.object({
        position: z.number(), isNew: z.boolean(), description: z.string(), quantity: z.string(),
        unit_price: z.string(), tax_amount: z.string(), line_total: z.string(),
      })),
    })
    .superRefine((v, ctx) => {
      for (const [path, value] of Object.entries(v.fields)) {
        const err = checkValue(types[path] ?? 'string', value)
        if (err) ctx.addIssue({ code: 'custom', path: ['fields', path], message: err })
      }
      v.items.forEach((item, i) => {
        for (const f of LINE_FIELDS) {
          const err = checkValue(ITEM_TYPES[f], item[f])
          if (err) ctx.addIssue({ code: 'custom', path: ['items', i, f], message: err })
        }
      })
    })
}

/** Only changed values are sent, so unchanged fields never count as corrections. */
export function diffEdits(detail: InvoiceDetail, values: ReviewForm, deleted: number[]): FieldEdit[] {
  const edits: FieldEdit[] = []
  for (const f of detail.fields) {
    const next = (values.fields[f.path] ?? '').trim()
    if (next !== (f.value ?? '')) edits.push({ field_path: f.path, value: next || null })
  }
  const saved = new Map(detail.line_items.map((li) => [li.position, li]))
  for (const item of values.items) {
    for (const f of LINE_FIELDS) {
      const next = item[f].trim()
      const before = item.isNew ? '' : (saved.get(item.position)?.fields[f].value ?? '')
      if (next !== before) edits.push({ field_path: `line_items[${item.position}].${f}`, value: next || null })
    }
  }
  for (const pos of deleted) edits.push({ field_path: `line_items[${pos}]`, value: null })
  return edits
}
