import { describe, expect, it } from 'vitest'
import { trapTarget } from './focusTrap'

// UX-2 (41): where Tab and Shift+Tab go in a modal dialog (ui/focusTrap.ts); the DOM half is ux2Shell.browser.test.ts
describe('trapTarget', () => {
  const items = ['field', 'play', 'cancel', 'analyse']
  it('wraps Tab from the last control to the first, and Shift+Tab from the first to the last', () => {
    expect(trapTarget(items, 'analyse', true, false)).toBe('field')
    expect(trapTarget(items, 'field', true, true)).toBe('analyse')
  })
  it('leaves the stops between the ends to the browser', () => {
    expect(trapTarget(items, 'play', true, false)).toBeNull()
    expect(trapTarget(items, 'cancel', true, true)).toBeNull()
  })
  it('brings a Tab from outside the dialog (or from nothing) back in: the first control, or the last with Shift', () => {
    expect(trapTarget(items, 'sidebar', false, false)).toBe('field')
    expect(trapTarget(items, null, false, true)).toBe('analyse')
  })
  it("from the dialog's own box (not a stop) to its first control", () => {
    expect(trapTarget(items, 'box', true, false)).toBe('field')
  })
  it('does nothing with no control', () => {
    expect(trapTarget([], 'x', true, false)).toBeNull()
  })
})
