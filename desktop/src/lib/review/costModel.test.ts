import { describe, expect, it } from 'vitest'
import type { ExplainCard, MoveCost } from '../api'
import { analysisCostKey, analysisLineWithCost, cardWithCost, isBadLabel, lineOnlyMarks, lineWithCost, reviewCostKey, sameTwo } from './costModel'

// COST-3 C (EXPLANATIONS.md "COST-3"): how a move's cost joins today's card and line; `show` is build.SHOW_COST (true in every build
// since COST-6 E; false gives back today's text unchanged from every function)
const card: ExplainCard = { source: 'rules', sentence: 'This drops the pawn on e3 — Bxe3 takes it.', grey: null, marks: [], line: null, fen: 'x' }
const said: MoveCost = {
  key: 'k',
  sentence: 'Their 24. Rd2 was a mistake: 24... Bc1 would have won a rook for the bishop a move later (25... Rxd8).',
  line: '24... e3 lets them win a pawn at once (25. Bxe3).',
  lineBody: 'lets them win a pawn at once (25. Bxe3)',
  form: 'cost (no effect)',
}
const today = '24... e3 pushes your pawn.'

describe('the card with the cost', () => {
  it('a dev build: the sentence after today\'s card', () => {
    expect(cardWithCost(card, said, true)!.sentence).toBe(`${card.sentence} ${said.sentence}`)
    expect(cardWithCost(card, said, true)!.marks).toBe(card.marks)
  })
  it('a dev build: the sentence in the card\'s place where today\'s is silent', () => {
    expect(cardWithCost(null, said, true)).toEqual({ source: 'cost', sentence: said.sentence, grey: null, marks: [], line: null, fen: '' })
  })
  it('the switch off: today\'s card, unchanged', () => {
    expect(cardWithCost(card, said, false)).toBe(card)
    expect(cardWithCost(null, said, false)).toBeNull()
  })
  it('pending, none, or nothing said: today\'s card', () => {
    for (const c of [{ key: 'k', pending: true }, { key: 'k', none: true }, { key: 'k', sentence: null }, null, undefined]) {
      expect(cardWithCost(card, c, true)).toBe(card)
      expect(cardWithCost(null, c, true)).toBeNull()
    }
  })
})

describe("COST-5: a middlegame mistake's marks", () => {
  const five: MoveCost = { key: 'k', sentence: '16. Qb4 stops guarding d3, which allows 16... Nd3, forking your queen and your rook.', line: null, marks: { red: ['b4', 'e1'], yellow: 'd3', check: [['f2', 'g1']] } }
  it('a dev build: the marks on the board after his move, with the sentence', () => {
    const c = cardWithCost(null, five, true)!
    expect(c.sentence).toBe(five.sentence)
    expect(c.marks.map((m) => [m.kind, m.kind === 'square' ? m.sq : `${m.from}${m.to}`, m.color, m.position, m.step])).toEqual([
      ['arrow', 'f2g1', 'yellow', 'after', 0], ['square', 'b4', 'red', 'after', 0], ['square', 'e1', 'red', 'after', 0], ['square', 'd3', 'yellow', 'after', 0],
    ])
    expect(cardWithCost(card, five, true)!.sentence).toBe(`${card.sentence} ${five.sentence}`)
    expect(cardWithCost(card, five, true)!.marks).toHaveLength(4)
    // it names the capture today's card names: it takes that sentence's place
    expect(cardWithCost(card, { ...five, instead: true }, true)!.sentence).toBe(five.sentence)
  })
  it('the switch off: nothing', () => {
    expect(cardWithCost(null, five, false)).toBeNull()
    expect(cardWithCost(card, five, false)).toBe(card)
  })
})

describe("SHIP-2 D: the reply's and the missed move's arrows", () => {
  const drawn = (c: ExplainCard | null) => c!.marks.map((m) => [m.kind, m.kind === 'square' ? m.sq : `${m.from}${m.to}`, m.color, m.position, m.step])
  const reply: MoveCost = { key: 'k', sentence: '19... Qh4 stops guarding d6, which allows 20. Nd6.', marks: { red: ['e8', 'b7'], yellow: 'd6', check: [], reply: ['f5', 'd6'] } }
  const missed: MoveCost = { key: 'k', sentence: null, line: '14. h3 is safe, but it misses 14. Nd5.', lineBody: null, marks: { red: [], yellow: null, check: [], missed: ['c3', 'd5'] } }
  it('the reply the text names is red, with the pieces it hits and the yellow square', () => {
    expect(drawn(cardWithCost(null, reply, true))).toEqual([
      ['arrow', 'f5d6', 'red', 'after', 0], ['square', 'e8', 'red', 'after', 0], ['square', 'b7', 'red', 'after', 0], ['square', 'd6', 'yellow', 'after', 0],
    ])
  })
  it('the missed move is green: with a card, and with the line alone', () => {
    expect(drawn(cardWithCost(card, missed, true))).toEqual([['arrow', 'c3d5', 'green', 'after', 0]])
    expect(cardWithCost(card, missed, true)!.sentence).toBe(card.sentence)
    expect(lineOnlyMarks(null, missed, true)).toHaveLength(1)
    expect(lineOnlyMarks(card, missed, true)).toEqual([])
    expect(lineOnlyMarks(null, missed, false)).toEqual([])
  })
  it('no two arrows on the same squares: the card has the reply already', () => {
    const has: ExplainCard = { ...card, marks: [{ kind: 'arrow', from: 'f5', to: 'd6', color: 'red', dashed: false, field: 'line', position: 'after', step: 0 }] }
    expect(drawn(cardWithCost(has, reply, true)).filter((m) => m[1] === 'f5d6')).toHaveLength(1)
  })
  it('nor two either way round: his C7, exd4 the reply and dxe5 the better move (the reply stays)', () => {
    const both: MoveCost = { key: 'k', sentence: '7. e4 lets Black win a pawn at once (7... exd4).', marks: { red: ['d4'], yellow: null, check: [], reply: ['e5', 'd4'], missed: ['d4', 'e5'] } }
    expect(drawn(cardWithCost(null, both, true)).map((m) => m[1])).toEqual(['e5d4', 'd4'])
    expect(sameTwo('e5d4', 'd4e5') && sameTwo('e5d4', 'e5d4') && !sameTwo('e5d4', 'e5d6')).toBe(true)
  })
  it('a sentence that takes the card\'s place takes its own-board marks away too', () => {
    const has: ExplainCard = { ...card, marks: [{ kind: 'square', sq: 'a1', color: 'red', field: 'x', position: 'after', step: 0 }] }
    expect(drawn(cardWithCost(has, { ...reply, instead: true }, true)).map((m) => m[1])).toEqual(['f5d6', 'e8', 'b7', 'd6'])
  })
})

describe('the line with the cost', () => {
  it('a dev build: the good-and-bad line where a cost is found, else today\'s', () => {
    expect(lineWithCost(today, said, true)).toBe(said.line)
    expect(lineWithCost(null, said, true)).toBe(said.line)
    expect(lineWithCost(today, { key: 'k', line: null }, true)).toBe(today)
    expect(lineWithCost(null, { key: 'k', pending: true }, true)).toBeNull()
  })
  it('the switch off: today\'s line, unchanged (none on a mistake, miss or blunder)', () => {
    expect(lineWithCost(today, said, false)).toBe(today)
    expect(lineWithCost(null, said, false)).toBeNull()
  })
  it('Analysis: the line without the move\'s name', () => {
    expect(analysisLineWithCost('pushes your pawn', said, true)).toBe(said.lineBody)
    expect(analysisLineWithCost(null, said, true)).toBe(said.lineBody)
    expect(analysisLineWithCost('pushes your pawn', said, false)).toBe('pushes your pawn')
    expect(analysisLineWithCost(null, { key: 'k', none: true }, true)).toBeNull()
  })
})

describe('keys and labels', () => {
  it('the labels the line is asked for', () => {
    for (const l of ['inaccuracy', 'mistake', 'miss', 'blunder']) expect(isBadLabel(l)).toBe(true)
    for (const l of ['best', 'good', 'great', 'brilliant', 'excellent', 'book', 'forced', null, undefined, 'nonsense']) expect(isBadLabel(l)).toBe(false)
  })
  it('keys', () => {
    expect(reviewCostKey(3, null, 17)).toBe('r:3::17')
    expect(reviewCostKey(3, 9, 17)).toBe('r:3:9:17')
    expect(analysisCostKey('f', ['e2e4', 'e7e5'])).toBe('a:f|e2e4 e7e5')
  })
})
