import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { describe, expect, it } from 'vitest'
import type { DocumentItem } from '../api/documents'
import DocumentsTable from './DocumentsTable'

const base: DocumentItem = {
  id: '1', original_filename: 'acme-invoice.pdf', mime_type: 'application/pdf', size_bytes: 1000, sha256: 'x',
  page_count: 1, doc_type: 'invoice', status: 'UPLOADED', error_message: null,
  uploaded_at: '2026-11-15T10:00:00Z', updated_at: '2026-11-15T10:00:00Z', latest_run_id: null, invoice_id: null,
  supplier_name: null, invoice_number: null, total_amount: null, currency: null,
  validation_status: null, review_status: null,
}

describe('DocumentsTable', () => {
  it('renders rows with status and shows dashes for missing values', () => {
    render(<MemoryRouter><DocumentsTable documents={[base]} /></MemoryRouter>)
    expect(screen.getByText('acme-invoice.pdf')).toBeInTheDocument()
    expect(screen.getByText('UPLOADED')).toBeInTheDocument()
    expect(screen.getAllByText('—').length).toBeGreaterThanOrEqual(3)
  })

  it('shows extracted values, failure message and review status', () => {
    const doc: DocumentItem = {
      ...base, id: '2', status: 'EXTRACTION_FAILED', error_message: 'Model returned invalid JSON',
      supplier_name: 'Acme Ltd', invoice_number: 'INV-42', total_amount: '1234.5', currency: 'USD', review_status: 'PENDING',
    }
    render(<MemoryRouter><DocumentsTable documents={[doc]} /></MemoryRouter>)
    expect(screen.getByText('EXTRACTION FAILED')).toBeInTheDocument()
    expect(screen.getByText('Model returned invalid JSON')).toBeInTheDocument()
    expect(screen.getByText('Acme Ltd')).toBeInTheDocument()
    expect(screen.getByText('INV-42')).toBeInTheDocument()
    expect(screen.getByText(/USD 1,234\.50/)).toBeInTheDocument()
    expect(screen.getByText('PENDING')).toBeInTheDocument()
  })
})
