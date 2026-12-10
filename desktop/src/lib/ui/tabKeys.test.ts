import { describe, expect, it } from 'vitest'
import { nextTab, tabIndex, tabKeys } from './tabKeys'

describe('tabKeys (UX-2, 16: roving arrow keys on ARIA tabs)', () => {
  it('← → wrap, Home and End go to the ends; other keys are not tab keys', () => {
    expect(nextTab('ArrowRight', 0, 2)).toBe(1)
    expect(nextTab('ArrowRight', 1, 2)).toBe(0)
    expect(nextTab('ArrowLeft', 0, 3)).toBe(2)
    expect(nextTab('Home', 2, 3)).toBe(0)
    expect(nextTab('End', 0, 3)).toBe(2)
    expect(nextTab('ArrowDown', 0, 3)).toBeNull()
    expect(nextTab('Enter', 0, 3)).toBeNull()
  })
  it('selects the neighbour and marks the key handled (so the board does not step too)', () => {
    let chosen = 'report'
    let prevented = false
    const e = { key: 'ArrowRight', currentTarget: null, preventDefault: () => (prevented = true) }
    expect(tabKeys(e, ['report', 'moves'], chosen, (v) => (chosen = v))).toBe(true)
    expect(chosen).toBe('moves')
    expect(prevented).toBe(true)
  })
  it('leaves other keys and modified arrows to the screen', () => {
    let prevented = false
    const pd = () => (prevented = true)
    expect(tabKeys({ key: 'f', currentTarget: null, preventDefault: pd }, ['a', 'b'], 'a', () => {})).toBe(false)
    expect(tabKeys({ key: 'ArrowRight', shiftKey: true, currentTarget: null, preventDefault: pd }, ['a', 'b'], 'a', () => {})).toBe(false)
    expect(prevented).toBe(false)
  })
  it('the selected tab is the one Tab stop', () => {
    expect(tabIndex(true)).toBe(0)
    expect(tabIndex(false)).toBe(-1)
  })
})
