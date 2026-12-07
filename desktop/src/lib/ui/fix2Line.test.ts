/**
 * FIX-2 B (EVAL.md "FIX-2"; owner, 2026-12-06: "if a move is a mistake, we shouldn't be praising it"): the "what the move does"
 * line is not shown on a mistake, miss or blunder, in Review's card (effectsLineShown) and under Analysis's move line
 * (labelledEffects, which also waits for the move's final label). Every one of the ten labels.
 */
import { describe, expect, it } from 'vitest'
import { NO_EFFECTS_LINE, QUALITIES, effectsLineShown, labelledEffects } from './moveQuality'

const HIDDEN = ['mistake', 'miss', 'blunder']
const KEPT = ['brilliant', 'great', 'book', 'best', 'excellent', 'good', 'inaccuracy']

describe('FIX-2 B: no line on bad moves', () => {
  it('hides it on exactly mistake, miss and blunder', () => {
    expect([...NO_EFFECTS_LINE].sort()).toEqual([...HIDDEN].sort())
    expect(QUALITIES.map((q) => q.cls).sort()).toEqual([...HIDDEN, ...KEPT].sort())
  })
  for (const cls of HIDDEN) {
    it(`${cls}: no line in Review's card or in Analysis`, () => {
      expect(effectsLineShown(cls)).toBe(false)
      expect(labelledEffects({ label: cls, checking: false, line: 'threatens their queen' })).toBeNull()
    })
  }
  for (const cls of KEPT) {
    it(`${cls}: the line kept`, () => {
      expect(effectsLineShown(cls)).toBe(true)
      expect(labelledEffects({ label: cls, checking: false, line: 'develops your knight' })).toBe('develops your knight')
    })
  }
  it('Analysis: no line while the label is still being checked, so it never shows and then vanishes', () => {
    expect(labelledEffects({ label: 'best', checking: true, line: 'develops your knight' })).toBeNull()
    expect(labelledEffects(undefined)).toBeNull()
    expect(labelledEffects({ label: 'good', checking: false })).toBeNull()
  })
  it("Review: a move with no label known keeps the sidecar's line (the sidecar sends none on a book move)", () => {
    expect(effectsLineShown(null)).toBe(true)
  })
})
