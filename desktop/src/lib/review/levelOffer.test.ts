import { describe, expect, it } from 'vitest'
import type { MaiaStatus, ReportMoment } from '../api'
import { LEVEL_OFFER_KEY, levelOfferDone, levelOfferLine, markLevelOffer } from './levelOffer'

const st = (installed: boolean, extra: Partial<Extract<MaiaStatus, { enabled: true }>> = {}): MaiaStatus =>
  ({
    enabled: true, available: true, reason: null, plays: installed ? '23m' : null, defaultId: '23m', runtime: null, job: null, last: null,
    models: [{ id: '23m', label: 'Maia-3 23M', bytes: 90_756_674, sha256: '', url: '', default: true, licence: '', installed }],
    ...extra,
  }) as MaiaStatus
const miss = { ply: 10, yours: true, classification: 'blunder', san: 'Kd7', bestSan: 'Rxa4+' } as ReportMoment
const theirs = { ...miss, yours: false } as ReportMoment

describe('LEVEL-1 C: the report offers the Maia model once', () => {
  it('offers it with its size on a report with a miss of his, without the model', () => {
    expect(levelOfferLine(st(false), [miss], false)).toBe(
      'See how often players at your level find the moves you missed: download the humanlike model (91 MB, once).',
    )
  })
  it('says nothing with the model, after the offer was taken or declined, or with no miss of his', () => {
    expect(levelOfferLine(st(true), [miss], false)).toBeNull()
    expect(levelOfferLine(st(false), [miss], true)).toBeNull()
    expect(levelOfferLine(st(false), [theirs], false)).toBeNull()
    expect(levelOfferLine(st(false), [{ ...miss, classification: 'good' }], false)).toBeNull()
    expect(levelOfferLine(st(false, { available: false }), [miss], false)).toBeNull()
    expect(levelOfferLine({ enabled: false } as MaiaStatus, [miss], false)).toBeNull()
    expect(levelOfferLine(null, [miss], false)).toBeNull()
  })
  it('is remembered once answered', () => {
    const m = new Map<string, string>()
    const store = { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => void m.set(k, v) }
    expect(levelOfferDone(store)).toBe(false)
    markLevelOffer('declined', store)
    expect(m.get(LEVEL_OFFER_KEY)).toBe('declined')
    expect(levelOfferDone(store)).toBe(true)
  })
})
