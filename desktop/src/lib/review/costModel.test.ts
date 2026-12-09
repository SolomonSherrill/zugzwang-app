import { describe, expect, it } from 'vitest'
import type { ExplainCard, MoveCost } from '../api'
import { analysisCostKey, analysisLineWithCost, cardWithCost, isBadLabel, lineWithCost, reviewCostKey } from './costModel'

// COST-3 C (EXPLANATIONS.md "COST-3"): how a move's cost joins today's card and line; `show` is build.SHOW_COST (true in a dev build,
// false in a packaged one, where every function gives back today's text unchanged: what beta.30 shows)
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
  it('a packaged build: today\'s card, unchanged', () => {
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

describe('the line with the cost', () => {
  it('a dev build: the good-and-bad line where a cost is found, else today\'s', () => {
    expect(lineWithCost(today, said, true)).toBe(said.line)
    expect(lineWithCost(null, said, true)).toBe(said.line)
    expect(lineWithCost(today, { key: 'k', line: null }, true)).toBe(today)
    expect(lineWithCost(null, { key: 'k', pending: true }, true)).toBeNull()
  })
  it('a packaged build: today\'s line, unchanged (none on a mistake, miss or blunder)', () => {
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
