import { describe, expect, it } from 'vitest'
import { aKeyMatches, isTypingTarget } from './aKeyModel'

describe('FIX-1 G1, the A key', () => {
  it('is the A key by position or by letter, whatever the modifiers type', () => {
    expect(aKeyMatches({ code: 'KeyA', key: 'a' })).toBe(true)
    expect(aKeyMatches({ code: 'KeyA', key: 'å' })).toBe(true) // Option+A on a Mac
    expect(aKeyMatches({ code: 'KeyQ', key: 'a' })).toBe(true) // AZERTY
    expect(aKeyMatches({ code: 'KeyA', key: 'A' })).toBe(true)
    expect(aKeyMatches({ code: 'KeyS', key: 's' })).toBe(false)
  })
  it('leaves text fields alone', () => {
    expect(isTypingTarget({ tagName: 'INPUT' } as unknown as EventTarget)).toBe(true)
    expect(isTypingTarget({ tagName: 'TEXTAREA' } as unknown as EventTarget)).toBe(true)
    expect(isTypingTarget({ tagName: 'DIV', isContentEditable: true } as unknown as EventTarget)).toBe(true)
    expect(isTypingTarget({ tagName: 'BODY' } as unknown as EventTarget)).toBe(false)
    expect(isTypingTarget(null)).toBe(false)
  })
})
