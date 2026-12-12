import { describe, expect, it } from 'vitest'
import { FULL_DOWNLOAD_BYTES, KEYS, beforeReview, isPhone, lostOnOpen, readKept, sizeLabel, startOnGames, type Kept } from './webEngineModel'

const none: Kept = { sheetOff: false, fallback: null, reviewing: null, leftNormally: false }

describe('WEB-1 B2/B5: the website engine rules', () => {
  it('a phone is a coarse pointer on a small screen', () => {
    expect(isPhone({ coarse: true, screenW: 390, screenH: 844 })).toBe(true)
    expect(isPhone({ coarse: true, screenW: 820, screenH: 1180 })).toBe(false)     // a tablet
    expect(isPhone({ coarse: false, screenW: 390, screenH: 844 })).toBe(false)    // a narrow desktop window
  })
  it('computers download when games come in, phones never before their first Review', () => {
    expect(startOnGames({ phone: false, kept: none })).toBe(true)
    expect(startOnGames({ phone: true, kept: none })).toBe(false)
    expect(startOnGames({ phone: false, kept: { ...none, fallback: 'failed' } })).toBe(false)
  })
  it('a phone sees the sheet once the full engine is not here, unless turned off', () => {
    expect(beforeReview({ phone: true, fullLoaded: false, kept: none })).toBe('sheet')
    expect(beforeReview({ phone: true, fullLoaded: true, kept: none })).toBe('full')
    expect(beforeReview({ phone: true, fullLoaded: false, kept: { ...none, sheetOff: true } })).toBe('full')
    expect(beforeReview({ phone: false, fullLoaded: false, kept: none })).toBe('full')
  })
  it('a refused, failed or lost full engine reviews with the lite one', () => {
    for (const f of ['refused', 'failed', 'lost'] as const) expect(beforeReview({ phone: false, fullLoaded: true, kept: { ...none, fallback: f } })).toBe('lite')
  })
  it('a review marked as running is lost only when the page did not leave normally', () => {
    expect(lostOnOpen({ ...none, reviewing: 12 })).toBe(true)
    expect(lostOnOpen({ ...none, reviewing: 12, leftNormally: true })).toBe(false)
    expect(lostOnOpen(none)).toBe(false)
  })
  it('reads what the page kept', () => {
    const store: Record<string, string> = { [KEYS.sheetOff]: '1', [KEYS.fallback]: 'lost', [KEYS.reviewing]: '7', [KEYS.left]: '1' }
    expect(readKept((k) => store[k] ?? null)).toEqual({ sheetOff: true, fallback: 'lost', reviewing: 7, leftNormally: true })
    expect(readKept(() => null)).toEqual(none)
    expect(readKept((k) => (k === KEYS.fallback ? 'bogus' : null)).fallback).toBe(null)
  })
  it('the size in decimal megabytes', () => {
    expect(sizeLabel(FULL_DOWNLOAD_BYTES)).toBe('75 MB')
    expect(sizeLabel(null)).toBe('about 75 MB')
  })
})
