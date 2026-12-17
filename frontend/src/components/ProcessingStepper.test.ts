import { describe, expect, it } from 'vitest'
import type { Run } from '../api/runs'
import { stageStates } from './ProcessingStepper'

const run = (status: string, finished = false): Run => ({
  id: 'r', document_id: 'd', status, error_message: null, parse_method: null, ocr_engine: null, provider: null,
  model_name: null, prompt_version: null, parse_seconds: null, extract_seconds: null, prompt_tokens: null,
  completion_tokens: null, started_at: '2026-11-15T00:00:00Z', finished_at: finished ? '2026-11-15T00:00:05Z' : null,
  page_count: 1,
})

describe('stageStates', () => {
  it('marks the running stage active', () => {
    expect(stageStates(run('PARSING'))).toEqual(['done', 'active', 'todo', 'todo', 'todo', 'todo'])
  })

  it('marks a finished stage done and later stages todo', () => {
    expect(stageStates(run('PARSED', true))).toEqual(['done', 'done', 'done', 'todo', 'todo', 'todo'])
  })

  it('never shows a failure as success', () => {
    expect(stageStates(run('PARSE_FAILED', true))).toEqual(['done', 'failed', 'todo', 'todo', 'todo', 'todo'])
    expect(stageStates(run('EXTRACTION_FAILED', true))).toEqual(['done', 'done', 'done', 'failed', 'todo', 'todo'])
  })
})
