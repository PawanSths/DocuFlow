// Labels and form sections for the review page.

export const FIELD_LABELS: Record<string, string> = {
  invoice_number: 'Invoice number', invoice_date: 'Invoice date', due_date: 'Due date', currency: 'Currency',
  purchase_order_number: 'PO number', payment_terms: 'Payment terms',
  supplier_name: 'Name', supplier_address: 'Address', supplier_tax_id: 'Tax ID', supplier_email: 'Email',
  supplier_phone: 'Phone', bank_details: 'Bank details',
  buyer_name: 'Name', buyer_address: 'Address', buyer_tax_id: 'Tax ID',
  subtotal: 'Subtotal', discount: 'Discount', other_charges: 'Other charges', total_amount: 'Total',
  amount_due: 'Amount due', tax_rate: 'Tax rate (%)', tax_amount: 'Tax amount',
  description: 'Description', quantity: 'Qty', unit_price: 'Unit price', line_total: 'Line total',
}

export const SECTIONS: { title: string; fields: string[] }[] = [
  { title: 'Invoice', fields: ['invoice_number', 'invoice_date', 'due_date', 'purchase_order_number', 'currency', 'payment_terms'] },
  { title: 'Supplier', fields: ['supplier_name', 'supplier_address', 'supplier_tax_id', 'supplier_email', 'supplier_phone', 'bank_details'] },
  { title: 'Buyer', fields: ['buyer_name', 'buyer_address', 'buyer_tax_id'] },
  { title: 'Amounts', fields: ['subtotal', 'discount', 'other_charges', 'total_amount', 'amount_due'] },
  { title: 'Tax', fields: ['tax_rate', 'tax_amount'] },
]

export const LINE_FIELDS = ['description', 'quantity', 'unit_price', 'tax_amount', 'line_total'] as const

const NUMBER_LIKE = /^\(?-?[$€£₹]?\s?[\d\s.,']*\d[\d\s.,']*\)?\s?%?$/

export function checkValue(type: 'string' | 'date' | 'decimal', value: string): string | null {
  const v = value.trim()
  if (!v) return null
  if (type === 'decimal' && !NUMBER_LIKE.test(v)) return 'Enter a number'
  if (type === 'date' && !/^\d{4}-\d{2}-\d{2}$/.test(v)) return 'Use YYYY-MM-DD'
  return null
}
