import { describe, expect, it } from 'vitest'
import { SHORTCUTS, isShortcut, sheet, whichShortcut } from './shortcuts'

const key = (k: string, m: Partial<{ metaKey: boolean; ctrlKey: boolean; altKey: boolean }> = {}) => ({ key: k, metaKey: false, ctrlKey: false, altKey: false, ...m })

describe('the keyboard registry (BOARD-1 C8)', () => {
  it('a letter matches either case; modifiers never match', () => {
    expect(isShortcut('play.focus', key('z'))).toBe(true)
    expect(isShortcut('play.focus', key('Z'))).toBe(true)
    expect(isShortcut('play.focus', key('z', { metaKey: true }))).toBe(false)
    expect(isShortcut('review.back', key('ArrowLeft'))).toBe(true)
  })
  it('a handler asks which of its shortcuts a press is', () => {
    expect(whichShortcut(['play.flip', 'play.focus'] as const, key('f'))).toBe('play.flip')
    expect(whichShortcut(['play.flip', 'play.focus'] as const, key('q'))).toBeNull()
  })
  it('the sheet lists every shortcut once, by screen', () => {
    const s = sheet()
    expect(s.flatMap((g) => g.items).length).toBe(SHORTCUTS.length)
    expect(s.map((g) => g.screen)).toEqual(['Everywhere', 'Board', 'Review', 'Analysis', 'Play', 'Openings', 'Practice'])
    expect(new Set(SHORTCUTS.map((x) => x.id)).size).toBe(SHORTCUTS.length)
  })
  it('UX-1 C: the sheet names no run code and calls the Analysis screen by its sidebar name', () => {
    expect(SHORTCUTS.filter((s) => /\([A-Z0-9]+-[A-Z0-9]+\)/.test(s.does)).map((s) => s.id)).toEqual([])
    expect(sheet().map((g) => g.screen)).not.toContain('Analyse a position')
  })
  it('UX-2 (18): the Analysis group names the keyboard way to annotate a move, and no window key acts on it', () => {
    const analysis = sheet().find((g) => g.screen === 'Analysis')!.items
    expect(analysis).toContainEqual({ keys: '⇧F10 or ⇧↵', does: 'Annotate the focused move (or right-click it)' })
    expect(isShortcut('analyse.annotate', key('Enter'))).toBe(false)
    expect(isShortcut('analyse.annotate', key('F10'))).toBe(false)
  })
  it("UX-2 (25): an Openings group and a Practice group, each with only the keys those screens handle", () => {
    const group = (screen: string) => sheet().find((g) => g.screen === screen)!.items
    // trainer/TrainerLine.svelte's onKey: ↵ (the opening's page), H, F, ← and →
    expect(group('Openings')).toEqual([
      { keys: '↵', does: 'Train this opening' },
      { keys: 'H', does: 'Hint' },
      { keys: 'F', does: 'Flip the board' },
      { keys: '← / →', does: 'Back and forward through the move list' },
    ])
    // coach/PracticeSession.svelte's onKey: ↵ (once answered), H, F
    expect(group('Practice')).toEqual([
      { keys: '↵', does: 'Next position' },
      { keys: 'H', does: 'Hint' },
      { keys: 'F', does: 'Flip the board' },
    ])
    expect(isShortcut('openings.moves', key('ArrowLeft'))).toBe(true)
    expect(isShortcut('openings.moves', key('ArrowRight'))).toBe(true)
    expect(isShortcut('practice.hint', key('H'))).toBe(true)
  })
  it('CHECK-2 B: where Check my line is off (SHOW_LINE_CHECK false) the sheet has none of it; where it is on (every build since FIX-2 C) it has L and R', () => {
    const off = sheet(false).flatMap((g) => g.items)
    expect(off.filter((i) => /check my line/i.test(i.does))).toEqual([])
    expect(off.some((i) => i.keys === 'L' || i.keys === 'R')).toBe(false)
    expect(off.length).toBe(SHORTCUTS.length - 4)
    expect(off.filter((i) => i.keys === 'Esc').map((i) => i.does)).toEqual(['Leave the line, the try or the variation', 'Back to the main line'])
    const on = sheet(true).flatMap((g) => g.items)
    expect(on.length).toBe(SHORTCUTS.length)
    expect(on.filter((i) => i.keys === 'L').length).toBe(2)
    // the tests run as a dev build: the default is on
    expect(sheet()).toEqual(sheet(true))
  })
  it("the website's sheet lists its own screens and no Show threat (WEB-1 E, the checker's round 5)", () => {
    const web = sheet(true, true)
    expect(web.map((g) => g.screen)).toEqual(['Everywhere', 'Board', 'Review', 'Practice'])
    expect(web.flatMap((g) => g.items.map((i) => i.does))).not.toContain('Show threat')
    expect(sheet(true, false).map((g) => g.screen)).toContain('Analysis')
  })
})
