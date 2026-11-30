import { describe, expect, it } from 'vitest'
import { DEFAULT_PREFS, animationMs, readPrefs } from './prefsModel'

describe('preferences (BOARD-1 B3, D1)', () => {
  it("the defaults are R9SettingsPlay's selected options", () => {
    expect(DEFAULT_PREFS).toMatchObject({
      promotion: 'premove',
      moveInput: 'both',
      coordinates: 'inside',
      animation: 'normal',
      gameEnd: 'tip',
      lowTimeSeconds: 20,
      premoves: true,
      legalMoves: true,
      confirmResign: true,
      drawing: true,
      tenths: true,
      followReducedMotion: true,
      evalBar: true,
      labelColour: true,
      zen: false,
      guessFirst: false,
    })
  })
  it('a stored value reads back; junk falls back to the default', () => {
    expect(readPrefs(JSON.stringify({ promotion: 'ask', coordinates: 'off', volume: 0.3 }))).toMatchObject({ promotion: 'ask', coordinates: 'off', volume: 0.3 })
    expect(readPrefs(JSON.stringify({ promotion: 'king', drawing: 'yes', volume: 9 }))).toMatchObject({ promotion: 'premove', drawing: true, volume: 1 })
    expect(readPrefs('not json')).toEqual(DEFAULT_PREFS)
    expect(readPrefs(null)).toEqual(DEFAULT_PREFS)
  })
  it('animation: off, fast, normal; none under reduced motion', () => {
    expect(animationMs('normal', false)).toBe(220)
    expect(animationMs('fast', false)).toBe(120)
    expect(animationMs('off', false)).toBe(0)
    expect(animationMs('normal', true)).toBe(0)
  })
})

describe('the sound set (FIX-B11 D: Wood, the default)', () => {
  it('Wood by default; a "none" saved by beta.16 (never picked) reads as Wood; a picked None stays None', () => {
    expect(DEFAULT_PREFS.soundSet).toBe('wood')
    expect(readPrefs(JSON.stringify({ soundSet: 'none', zen: true })).soundSet).toBe('wood')
    expect(readPrefs(JSON.stringify({ soundSet: 'none', soundChosen: true })).soundSet).toBe('none')
    expect(readPrefs(JSON.stringify({ soundSet: 'nes' })).soundSet).toBe('nes')
  })
})
