import { describe, expect, it } from 'vitest'
import type { ExplainCard, MoveWhyNow } from '../api'
import { cardMarks, legend, marksAt } from './cardModel'
import { cardWithWhyNow, whyNowBoard, whyNowKey, whyNowMarks, whyNowSaid } from './whyNowModel'

// WN3's shape (constructed: tests/whynow2's FEN-keyed items): their knight left d5, his rook takes on d8 with check
const G: MoveWhyNow = {
  key: 'w:1::40', kind: 'G', uci: 'd1d8', sentence: 'Their 20... Ne3 left d5, so 21. Rxd8+ wins the rook now.',
  marks: { their: 'd5e3', red: [], yellow: 'd5', check: [['d8', 'g8']] },
}
const TODAY: ExplainCard = {
  source: 'good_wins', sentence: 'Rxd8+ wins the rook.', grey: null, fen: '',
  marks: [
    { kind: 'square', sq: 'g8', color: 'red', field: 'tactic.key', position: 'after', step: 0 },
    { kind: 'arrow', from: 'g8', to: 'd8', color: 'red', dashed: false, field: 'reply', position: 'after', step: 1 },
  ],
  line: { root: 'after', startFen: '', ucis: ['g8d8'], sans: ['Rxd8'], depth: 14, label: 'Show the line' },
  why: { certainty: 'x', groups: [{ type: 'board', items: [{ text: 'y' }] }] },
}

describe('WHY-NOW-2 E: "why it works now" in the card (SHOW_WHY_NOW; on in every build since SHIP-1 Z4)', () => {
  it('the switch off, a pending answer and "none" leave today\'s card as it is', () => {
    expect(cardWithWhyNow(TODAY, G, false)).toBe(TODAY)
    expect(cardWithWhyNow(TODAY, { key: 'k', pending: true }, true)).toBe(TODAY)
    expect(cardWithWhyNow(TODAY, { key: 'k', none: true }, true)).toBe(TODAY)
    expect(cardWithWhyNow(null, { key: 'k', error: 'x' }, true)).toBeNull()
    expect(whyNowSaid(G, false)).toBeNull()
  })

  it("takes the sentence's slot (naming what it replaced), drops today's trail and own-board marks, keeps its line", () => {
    const c = cardWithWhyNow(TODAY, G, true)!
    expect(c.source).toBe('why_now')
    expect(c.replaced).toBe('good_wins')
    expect(c.sentence).toBe(G.sentence)
    expect(c.grey).toBeNull()
    expect(c.why).toBeNull()
    expect(c.line).toBe(TODAY.line)
    expect(marksAt(c.marks, 'after', 1)).toEqual([TODAY.marks[1]])
    expect(marksAt(c.marks, 'after', 0).map((m) => m.field)).toEqual(['why_now.their', 'why_now.check', 'why_now.changed'])
  })

  it('is the card on a move with no card today', () => {
    const c = cardWithWhyNow(null, G, true)!
    expect(c.source).toBe('why_now')
    expect(c.replaced).toBeNull()
    expect(c.line).toBeNull()
  })

  it('their last move a grey arrow with the short tip, his check dashed yellow, the changed square yellow; the legend names them', () => {
    const m = cardMarks(marksAt(cardWithWhyNow(TODAY, G, true)!.marks, 'after', 0))
    expect(m).toEqual([
      { kind: 'arrow', from: 'd5', to: 'e3', color: 'grey', dashed: false, short: true },
      { kind: 'arrow', from: 'd8', to: 'g8', color: 'yellow', dashed: true },
      { kind: 'square', sq: 'd5', color: 'yellow' },
    ])
    expect(legend(m).map((l) => l.label)).toEqual(['their last move', 'check', 'what changed'])
  })

  it('a fork: the forked pieces red, as today\'s cards draw them', () => {
    const f: MoveWhyNow = { key: 'k', kind: 'G', uci: 'c7e6', sentence: 's', marks: { their: 'f8e8', red: ['d8', 'g5'], yellow: null, check: [] } }
    const m = cardMarks(whyNowMarks(f, { position: 'after', step: 0 }))
    expect(m.filter((x) => x.kind === 'square')).toEqual([{ kind: 'square', sq: 'd8', color: 'red' }, { kind: 'square', sq: 'g5', color: 'red' }])
    expect(legend(m).map((l) => l.label)).toEqual(['their last move', 'attacked squares'])
  })

  it("a missed chance: its marks on the card line's first step where the line starts with the missed move, else none", () => {
    const C: MoveWhyNow = { ...G, kind: 'C', uci: 'd1d8' }
    const miss: ExplainCard = {
      ...TODAY, source: 'rules',
      marks: [
        { kind: 'arrow', from: 'd1', to: 'd8', color: 'green', dashed: false, field: 'best', position: 'before', step: 0 },
        { kind: 'square', sq: 'g8', color: 'red', field: 'x', position: 'before', step: 1 },
      ],
      line: { root: 'before', startFen: '', ucis: ['d1d8', 'g8h7'], sans: [], depth: 14, label: 'Show the tactic' },
    }
    expect(whyNowBoard(C, miss)).toEqual({ position: 'before', step: 1 })
    const c = cardWithWhyNow(miss, C, true)!
    expect(marksAt(c.marks, 'before', 0)).toEqual([miss.marks[0]])
    expect(marksAt(c.marks, 'before', 1).map((m) => m.field)).toEqual(['why_now.their', 'why_now.check', 'why_now.changed'])
    const other = { ...miss, line: { ...miss.line!, ucis: ['a1a2'] } }
    expect(whyNowBoard(C, other)).toBeNull()
    // no line of its own (an older sidecar): the sentence alone
    expect(cardWithWhyNow(other, C, true)!.marks.filter((m) => m.field.startsWith('why_now'))).toEqual([])
    expect(whyNowBoard(C, null)).toBeNull()
    // its own line: the missed move's takes the card's, today's line marks go with today's line
    const own = { root: 'before' as const, startFen: 'x', ucis: ['d1d8', 'g8h7'], sans: ['Rxd8+', 'Kh7'], depth: null, label: 'Show the tactic' }
    const c2 = cardWithWhyNow(other, { ...C, line: own }, true)!
    expect(c2.line).toBe(own)
    expect(marksAt(c2.marks, 'before', 0)).toEqual([])
    expect(marksAt(c2.marks, 'before', 1).map((m) => m.field)).toEqual(['why_now.their', 'why_now.check', 'why_now.changed'])
    const c3 = cardWithWhyNow(null, { ...C, line: own }, true)!
    expect(c3.line).toBe(own)
    expect(marksAt(c3.marks, 'before', 1)).toHaveLength(3)
  })

  it('keys by game, run and ply', () => {
    expect(whyNowKey(3, null, 40)).toBe('w:3::40')
    expect(whyNowKey(3, 7, 40)).toBe('w:3:7:40')
  })
})
