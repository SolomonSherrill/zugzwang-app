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
    expect(s.map((g) => g.screen)).toEqual(['Everywhere', 'Board', 'Review', 'Analyse a position', 'Play'])
    expect(new Set(SHORTCUTS.map((x) => x.id)).size).toBe(SHORTCUTS.length)
  })
})
