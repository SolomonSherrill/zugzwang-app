import { describe, expect, it } from 'vitest'
import { cardMarks, legend, stepView } from './cardModel'

describe('the card on the board (EXPLAIN-1)', () => {
  // the Round 8 case 5...Qxe4+ (EXPLAIN-1's first case, keyed in EXPLANATIONS.md): the card core/card.py builds for it
  const marks = cardMarks([
    { kind: 'arrow', from: 'h4', to: 'e4', color: 'grey', dashed: false, field: 'played' },
    { kind: 'arrow', from: 'g3', to: 'g2', color: 'green', dashed: false, field: 'about (best)' },
    { kind: 'square', sq: 'h1', color: 'red', field: 'pieces[0]' },
    { kind: 'square', sq: 'f1', color: 'red', field: 'pieces[1]' },
    { kind: 'arrow', from: 'h4', to: 'e1', color: 'yellow', dashed: true, field: 'check' },
  ])
  it('the legend names only the marks drawn, in Round 8\'s order', () => {
    expect(legend(marks).map((l) => l.label)).toEqual(['the move that works', 'check', 'attacked squares', 'the move played'])
    expect(legend([marks[0]]).map((l) => l.label)).toEqual(['the move played'])
  })
  it('the stepper: the board after the current move, that move purple, its check dashed yellow', () => {
    const line = { startFen: 'rnb1kbnr/pppp1ppp/8/8/3PP2q/5Np1/PPP4P/RNBQKB1R b KQkq - 1 5', ucis: ['g3g2', 'f3h4', 'g2h1q'], sans: ['g2+', 'Nxh4', 'gxh1=Q'], depth: 14, label: 'Show the tactic' as const }
    const s1 = stepView(line, 1)
    expect(s1.lastMove).toEqual(['g3', 'g2'])
    expect(s1.check).toBe(true)
    expect(s1.marks).toEqual([
      { kind: 'arrow', from: 'g3', to: 'g2', color: 'purple' },
      { kind: 'arrow', from: 'h4', to: 'e1', color: 'yellow', dashed: true },
    ])
    const s3 = stepView(line, 3)
    expect(s3.lastMove).toEqual(['g2', 'h1'])
    expect(s3.fen.startsWith('rnb1kbnr/pppp1ppp/8/8/3PP2N/8/PPP4P/RNBQKB1q')).toBe(true)
  })
})
