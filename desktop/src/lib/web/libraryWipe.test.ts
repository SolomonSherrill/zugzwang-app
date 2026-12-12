import { describe, expect, it } from 'vitest'
import { keptThroughWipe } from './library'
import { PREFS_KEY } from '../prefs.svelte'
import { WEB_SENT_KEY } from './webCount'
import { readPrefs } from '../prefsModel'

describe('"Delete everything" and the visit count (WEB-1 F, the checker\'s round 2)', () => {
  it('keeps the count off when it was off, and the periods it sent', () => {
    const sent = '{"day":"2026-12-12","week":"2026-W50","month":"2026-12"}'
    const kept = keptThroughWipe(JSON.stringify({ countInstall: false, boardTheme: 'x' }), sent)
    expect(kept).toEqual([[PREFS_KEY, '{"countInstall":false}'], [WEB_SENT_KEY, sent]])
    expect(readPrefs(kept[0][1]).countInstall).toBe(false)
  })
  it('keeps no setting when the count was on, and nothing when nothing was sent', () => {
    expect(keptThroughWipe(JSON.stringify({ countInstall: true }), null)).toEqual([])
    expect(keptThroughWipe(null, null)).toEqual([])
  })
})
