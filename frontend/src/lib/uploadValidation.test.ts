import { describe, expect, it } from 'vitest'
import { MAX_UPLOAD_BYTES, validateUploadFile } from './uploadValidation'

describe('validateUploadFile', () => {
  it('accepts pdf, png, jpg and jpeg in any case', () => {
    for (const name of ['a.pdf', 'b.PNG', 'c.jpg', 'd.JpEg']) {
      expect(validateUploadFile({ name, size: 100 })).toBeNull()
    }
  })

  it('rejects other extensions and names without one', () => {
    expect(validateUploadFile({ name: 'evil.exe', size: 100 })).toMatch(/Only PDF/)
    expect(validateUploadFile({ name: 'noextension', size: 100 })).toMatch(/Only PDF/)
  })

  it('rejects empty and oversized files', () => {
    expect(validateUploadFile({ name: 'a.pdf', size: 0 })).toMatch(/empty/)
    expect(validateUploadFile({ name: 'a.pdf', size: MAX_UPLOAD_BYTES + 1 })).toMatch(/10 MB/)
    expect(validateUploadFile({ name: 'a.pdf', size: MAX_UPLOAD_BYTES })).toBeNull()
  })
})
