import { describe, expect, it } from 'vitest'
import { libraryFileName } from './library'

describe('the library file (WEB-1 D)', () => {
  it('is named for the local day it was downloaded', () => {
    expect(libraryFileName(new Date(2026, 11, 2, 23, 59))).toBe('zugzwang-library-2026-12-02.db')
    expect(libraryFileName(new Date(2027, 0, 31, 0, 1))).toBe('zugzwang-library-2027-01-31.db')
  })
})
