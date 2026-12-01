import { describe, expect, it } from 'vitest'
import type { CardMark } from '../api'
import { cardMarks, legend, marksAt, planEvidence, planOf, samePlace } from './cardModel'

describe('the card on the board (EXPLAIN-1, BOARD-2)', () => {
  // the Round 8 case 5...Qxe4+ (S4, S5: EXPLAIN-1's first case, keyed in EXPLANATIONS.md): the card core/card.py builds
  const raw: CardMark[] = [
    { kind: 'arrow', from: 'g3', to: 'g2', color: 'green', dashed: false, field: 'about (best)', position: 'before', step: 0 },
    { kind: 'square', sq: 'h1', color: 'red', field: 'pieces[0]', position: 'before', step: 1, piece: 'R', pieceColor: 'white' },
    { kind: 'square', sq: 'f1', color: 'red', field: 'pieces[1]', position: 'before', step: 1, piece: 'B', pieceColor: 'white' },
    { kind: 'arrow', from: 'h4', to: 'e1', color: 'yellow', dashed: true, field: 'check', position: 'before', step: 1 },
  ]
  it('S4: the move\'s own board (after, step 0) draws none of the better move\'s marks, and no legend', () => {
    expect(marksAt(raw, 'after', 0)).toEqual([])
    expect(legend(cardMarks(marksAt(raw, 'after', 0)))).toEqual([])
  })
  it('S5: on the line\'s first move the uncovered check and the forked rook and bishop', () => {
    const m = cardMarks(marksAt(raw, 'before', 1))
    expect(m).toEqual([
      { kind: 'square', sq: 'h1', color: 'red' },
      { kind: 'square', sq: 'f1', color: 'red' },
      { kind: 'arrow', from: 'h4', to: 'e1', color: 'yellow', dashed: true },
    ])
    expect(legend(m).map((l) => l.label)).toEqual(['check', 'attacked squares'])
  })
  it('S6: the line\'s end draws nothing', () => {
    expect(marksAt(raw, 'before', 3)).toEqual([])
  })
  it('the legend names only the marks drawn, in Round 8\'s order; no "move played" exists', () => {
    const all = cardMarks(raw)
    expect(legend(all).map((l) => l.label)).toEqual(['the move that works', 'check', 'attacked squares'])
    expect(legend(cardMarks([{ kind: 'arrow', from: 'd8', to: 'g5', color: 'red', dashed: false, field: 'about (reply)', position: 'after', step: 0 }])).map((l) => l.label)).toEqual(['the threat'])
  })
  it('a mark without a position (an older sidecar) is the move\'s own board\'s', () => {
    expect(marksAt([{ kind: 'square', sq: 'g5', color: 'red', field: 'pieces[0]' }], 'after', 0).length).toBe(1)
  })
  it('samePlace: the same main-line position, or the same variation node whatever the displayed line', () => {
    expect(samePlace({ cur: 9, path: [], at: 0 }, { cur: 9, path: [], at: 0 })).toBe(true)
    expect(samePlace({ cur: 9, path: ['v1'], at: 1 }, { cur: 9, path: ['v1', 'v2', 'v3'], at: 1 })).toBe(true)
    expect(samePlace({ cur: 9, path: ['v1', 'v2'], at: 2 }, { cur: 9, path: ['v1', 'v2', 'v3'], at: 1 })).toBe(false)
    expect(samePlace({ cur: 9, path: [], at: 0 }, { cur: 9, path: ['v1'], at: 1 })).toBe(false)
  })
})

describe('POS-2 C / EXPLAIN-3 D: the plan line (the engine panel)', () => {
  const plan = { rule: 'P', feature: 'passed', text: "The engine's line pushes the passed b-pawn (b5).", ucis: ['b4b5'], line: '23.b5', depth: 14, at: 0, target: 'b4' }
  it('is read from the explain_move result only when the sidecar sent one (POS_PLANS on)', () => {
    expect(planOf({ sentence: 'x', plan })).toEqual(plan)
    expect(planOf({ sentence: 'x' })).toBeNull()
    expect(planOf({ sentence: 'x', plan: null })).toBeNull()
    expect(planOf(null)).toBeNull()
  })
  it('opens to its evidence: the stored line with its depth', () => {
    expect(planEvidence(plan)).toBe("The engine's line at depth 14: 23.b5")
    expect(planEvidence({ ...plan, depth: null })).toBe("The engine's line: 23.b5")
  })
})


describe('EXPLAIN-2 D: the evidence trail', () => {
  const why = {
    certainty: 'x',
    groups: [
      { type: 'board' as const, items: [{ text: 'a', squares: ['e4', 'd5'] }, { text: 'b', squares: ['e4', 'zz'] }] },
      { type: 'engine' as const, items: [{ text: 'line', line: true }] },
    ],
  }
  it('reads the trail, or null without one', async () => {
    const { whyOf } = await import('./cardModel')
    expect(whyOf({ why })).toBe(why)
    expect(whyOf({ why: { certainty: 'x', groups: [] } })).toBeNull()
    expect(whyOf({})).toBeNull()
    expect(whyOf(null)).toBeNull()
  })
  it('draws each board square once, blue, and names it in the legend', async () => {
    const { whySquares, whyMarks, legend } = await import('./cardModel')
    expect(whySquares(why, null)).toEqual(['e4', 'd5'])
    const marks = whyMarks(['e4'])
    expect(marks).toEqual([{ kind: 'square', sq: 'e4', color: 'blue' }])
    expect(legend(marks).map((l) => l.label)).toEqual(['what the explanation rests on'])
  })
})

describe('arrows to what a piece attacks (EXPLAIN-4 D)', () => {
  it('two arrows into one square stop short of its centre; a single arrow does not', () => {
    const m = cardMarks([
      { kind: 'arrow', from: 'b5', to: 'b2', color: 'red', dashed: false, field: 'attackers[0]', position: 'after', step: 0 },
      { kind: 'arrow', from: 'g7', to: 'b2', color: 'red', dashed: false, field: 'attackers[1]', position: 'after', step: 0 },
      { kind: 'arrow', from: 'd5', to: 'a8', color: 'red', dashed: false, field: 'tactic.targets[1]', position: 'after', step: 1 },
    ] as never)
    expect(m.map((x) => (x.kind === 'arrow' ? !!x.short : null))).toEqual([true, true, false])
    expect(legend(m).map((l) => l.label)).toEqual(['the threat'])
  })
})
