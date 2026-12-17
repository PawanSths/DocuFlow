import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import type { FieldData } from '../../api/invoices'
import FieldRow from './FieldRow'

const base: FieldData = {
  path: 'total_amount', value: '1280', value_type: 'decimal', original_value: '1280', raw_value: '1,280.00',
  source: 'rule_based', verified: false, confidence: null,
  evidence: { text: 'Total GBP 1,280.00', page_number: 1, bbox: [1, 2, 3, 4], match_type: 'exact', match_score: 100 },
  issues: [],
}

function renderRow(field: FieldData, empty = false) {
  const onVerify = vi.fn()
  render(<FieldRow label="Total" field={field} selected={false} onSelect={() => {}} onToggleVerify={onVerify} empty={empty}><input /></FieldRow>)
  return onVerify
}

describe('FieldRow', () => {
  it('shows the warning chip with the expected value', () => {
    renderRow({ ...base, issues: [{ id: 'i1', field_path: 'total_amount', rule_code: 'TOTAL_MISMATCH', severity: 'ERROR',
      message: 'Total does not equal subtotal − discount + tax + other charges', expected_value: '1180.00', actual_value: '1280.00' }] })
    const chip = screen.getByRole('status')
    expect(chip).toHaveTextContent('Total does not equal')
    expect(chip).toHaveTextContent('expected 1180.00')
  })

  it('shows the evidence quote and no chip when there are no issues', () => {
    renderRow(base)
    expect(screen.getByText(/Total GBP 1,280.00/)).toBeInTheDocument()
    expect(screen.queryByRole('status')).toBeNull()
  })

  it('highlights a missing field and an unsupported quote', () => {
    renderRow({ ...base, value: null, evidence: { ...base.evidence!, match_type: 'not_found' } }, true)
    expect(screen.getByText('Missing')).toBeInTheDocument()
    expect(screen.getByText(/not found in document/)).toBeInTheDocument()
  })

  it('shows the original value after a human edit and toggles verify', () => {
    const onVerify = renderRow({ ...base, value: '1180', source: 'human', verified: true })
    expect(screen.getByText('Edited')).toBeInTheDocument()
    expect(screen.getByText('Extracted: 1280')).toBeInTheDocument()
    const toggle = screen.getByRole('button', { name: 'Unverify Total' })
    expect(toggle).toHaveAttribute('aria-pressed', 'true')
    fireEvent.click(toggle)
    expect(onVerify).toHaveBeenCalledOnce()
  })
})
