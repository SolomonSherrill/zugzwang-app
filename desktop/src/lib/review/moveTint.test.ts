import { describe, expect, it } from 'vitest'
import type { Mark } from '../board/marks'
import { tintCovered } from './moveTint'
import { whyNowMarks } from './whyNowModel'

describe('SHIP-1 Z3: the move keeps its label colour under marks', () => {
  it('stays under arrows and under square marks elsewhere', () => {
    const marks: Mark[] = [
      { kind: 'arrow', from: 'd5', to: 'e3', color: 'grey', short: true },
      { kind: 'square', sq: 'd5', color: 'yellow' },
      { kind: 'square', sq: 'a2', color: 'red' },
    ] as Mark[]
    expect(tintCovered(['d1', 'd8'], marks)).toBe(false)
  })
  it('goes where a square mark colours one of the move\'s two squares', () => {
    expect(tintCovered(['d1', 'd8'], [{ kind: 'square', sq: 'd8', color: 'red' }] as Mark[])).toBe(true)
    expect(tintCovered(['d1', 'd8'], [{ kind: 'square', sq: 'd1', color: 'red' }] as Mark[])).toBe(true)
  })
  it('no move, no tint question', () => {
    expect(tintCovered(null, [{ kind: 'square', sq: 'd8', color: 'red' }] as Mark[])).toBe(false)
  })
})

describe('SHIP-1 Z2: no grey arrow where the sidecar leaves it out', () => {
  it('their: null draws no grey arrow; the rest as before', () => {
    const out = whyNowMarks(
      { key: 'k', kind: 'G', uci: 'a5d8', sentence: 's', marks: { their: null, red: ['b7'], yellow: null, check: [] } },
      { position: 'after', step: 0 },
    )
    expect(out.some((m) => m.kind === 'arrow' && m.color === 'grey')).toBe(false)
    expect(out.map((m) => (m.kind === 'square' ? m.sq : ''))).toEqual(['b7'])
  })
})
