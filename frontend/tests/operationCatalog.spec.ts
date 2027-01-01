import { describe, expect, it } from 'vitest'
import { fallbackOperations } from '~/data/operationCatalog'

describe('homepage operation catalog fallback', () => {
  it('keeps every public tool visible when the API is unavailable', () => {
    expect(fallbackOperations).toHaveLength(17)
    expect(fallbackOperations.filter((operation) => operation.implemented)).toHaveLength(17)
    const keys = new Set(fallbackOperations.map((operation) => operation.key))
    expect(keys.size).toBe(17)
    expect(keys.has('page_numbers')).toBe(true)
    expect(keys.has('strip_metadata')).toBe(true)
    expect(keys.has('sign')).toBe(true)
    expect(keys.has('ocr')).toBe(true)
  })

  it('marks batch-capable tools as multiFile and batch', () => {
    const batchKeys = fallbackOperations
      .filter((operation) => operation.batch)
      .map((operation) => operation.key)
    expect(new Set(batchKeys)).toEqual(
      new Set([
        'rotate',
        'compress',
        'page_numbers',
        'protect',
        'strip_metadata',
        'ocr',
        'office_to_pdf',
      ]),
    )
    expect(fallbackOperations.filter((op) => op.batch).every((op) => op.multiFile)).toBe(true)
  })

  it('covers every homepage category', () => {
    expect(new Set(fallbackOperations.map((operation) => operation.category))).toEqual(
      new Set(['organize', 'optimize', 'convert', 'security', 'edit']),
    )
  })
})
