import { describe, expect, it } from 'vitest'
import { Chess } from 'chess.js'
import { asks, checkLegend, endFen, lineLabels, lineText, readTyped, samePosition, theirMove, track, type Built, type LineMove } from './checkModel'

// CK's start (CHECK.md: the boards' position, 5... with Black to move); a FEN, no game id
const CK = 'rnb1kbnr/pppp1ppp/8/8/3PP2q/5Np1/PPP4P/RNBQKB1R b KQkq - 1 5'

function mv(fen: string, uci: string): LineMove {
  const c = new Chess(fen)
  const m = c.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] })
  return { uci, san: m.san, fen: c.fen() }
}
let n = 100
function play(start: string, ucis: string[], origin: 'board' | 'other' = 'board', b: Built | null = null): Built | null {
  let fen = b ? endFen(b) : start
  for (const u of ucis) {
    const m = mv(fen, u)
    b = track(b, fen, m, origin, () => ++n)
    fen = m.fen
  }
  return b
}

describe('the line he plays', () => {
  it('extends with each board move at its end', () => {
    const b = play(CK, ['g3g2', 'f3h4', 'g2f1q'])!
    expect(b.moves.map((m) => m.san)).toEqual(['g2+', 'Nxh4', 'gxf1=Q+'])
    expect(b.startFen).toBe(CK)
    expect(lineLabels(b)).toEqual(['5... g2+', '6. Nxh4', '6... gxf1=Q+'])
    expect(lineText(b)).toBe('5... g2+ 6. Nxh4 gxf1=Q+')
  })
  it('a move from anywhere else (a card, an engine line, the explorer) ends it', () => {
    const b = play(CK, ['g3g2'])
    expect(track(b, endFen(b!), mv(endFen(b!), 'f3h4'), 'other', () => 1)).toBeNull()
  })
  it('a board move away from its end starts a new line there', () => {
    const b = play(CK, ['g3g2', 'f3h4'])!
    const n = track(b, CK, mv(CK, 'f8b4'), 'board', () => 7)!
    expect(n.id).toBe(7)
    expect(n.startFen).toBe(CK)
    expect(n.moves.map((m) => m.san)).toEqual(['Bb4+'])
  })
  it('the clocks do not make two positions different', () => {
    expect(samePosition(CK, CK.replace(/ 1 5$/, ' 0 9'))).toBe(true)
    expect(samePosition(CK, CK.replace(' b ', ' w '))).toBe(false)
  })
})

describe('"Check this line?"', () => {
  it('asks from his second move, off the main line, at the line\'s end', () => {
    const one = play(CK, ['g3g2'])
    expect(asks(one, endFen(one!), true, new Set())).toBe(false)
    const two = play(CK, ['g3g2', 'f3h4'])!
    expect(asks(two, endFen(two), true, new Set())).toBe(true)
    expect(asks(two, endFen(two), false, new Set())).toBe(false) // on the main line
    expect(asks(two, CK, true, new Set())).toBe(false) // stepped back off its end
    expect(asks(two, endFen(two), true, new Set([two.id]))).toBe(false) // "Not now"
  })
  it('asks again for a new line after "Not now"', () => {
    const two = play(CK, ['g3g2', 'f3h4'])!
    const fresh = play(CK, ['f8b4', 'c2c3'])!
    expect(fresh.id).not.toBe(two.id)
    expect(asks(fresh, endFen(fresh), true, new Set([two.id]))).toBe(true)
  })
  it('offers "Let them answer" on their move only', () => {
    expect(theirMove(play(CK, ['g3g2']))).toBe(true)
    expect(theirMove(play(CK, ['g3g2', 'f3h4']))).toBe(false)
    expect(theirMove(null)).toBe(false)
  })
})

describe('a typed move', () => {
  const after = mv(CK, 'g3g2').fen // White to move: Nxh4 among the moves
  it('reads SAN, with or without its marks, and square pairs', () => {
    expect(readTyped(after, 'Nxh4')).toEqual({ ok: true, uci: 'f3h4', san: 'Nxh4' })
    expect(readTyped(after, 'nxh4')).toEqual({ ok: true, uci: 'f3h4', san: 'Nxh4' })
    expect(readTyped(after, 'f3h4')).toEqual({ ok: true, uci: 'f3h4', san: 'Nxh4' })
    expect(readTyped(after, 'f3-h4')).toEqual({ ok: true, uci: 'f3h4', san: 'Nxh4' })
    expect(readTyped(CK, 'g2+')).toEqual({ ok: true, uci: 'g3g2', san: 'g2+' })
  })
  it('says an illegal or empty entry, never guesses', () => {
    expect(readTyped(after, 'Qd8')).toEqual({ ok: false, message: 'Qd8 is not a legal move here.' })
    expect(readTyped(after, 'a1a8')).toEqual({ ok: false, message: 'a1a8 is not a legal move here.' })
    expect(readTyped(after, '  ')).toEqual({ ok: false, message: 'Type a move, as Nf3 or g1f3.' })
  })
  it('says which pieces an ambiguous entry could be', () => {
    const two = '4k3/8/8/8/8/8/8/1N2K1N1 w - - 0 1' // knights on b1 and g1 can both reach d2? no: e2 from g1, d2 from b1
    const amb = '4k3/8/8/8/8/2N3N1/8/4K3 w - - 0 1' // knights on c3 and g3 both reach e2 and e4
    expect(readTyped(two, 'Nd2')).toEqual({ ok: true, uci: 'b1d2', san: 'Nd2' })
    const r = readTyped(amb, 'Ne4')
    expect(r.ok).toBe(false)
    expect(!r.ok && r.message).toBe('Ne4 is ambiguous: Nce4 or Nge4?')
    expect(readTyped(amb, 'Nce4')).toEqual({ ok: true, uci: 'c3e4', san: 'Nce4' })
  })
  it('asks which piece a bare promotion pair promotes to', () => {
    const promo = '8/4P1k1/8/8/8/8/8/4K3 w - - 0 1'
    const r = readTyped(promo, 'e7e8')
    expect(r.ok).toBe(false)
    expect(!r.ok && r.message.startsWith('e7e8 is ambiguous: say which piece it promotes to')).toBe(true)
    expect(readTyped(promo, 'e7e8q')).toEqual({ ok: true, uci: 'e7e8q', san: 'e8=Q' })
    expect(readTyped(promo, 'e8=N')).toEqual({ ok: true, uci: 'e7e8n', san: 'e8=N+' })
  })
})

describe('checkLegend (CK1, CK2: the legend names the result\'s marks)', () => {
  it('names each colour once, in the boards\' order', () => {
    expect(checkLegend([{ kind: 'arrow', color: 'green' }, { kind: 'arrow', color: 'purple' }, { kind: 'arrow', color: 'green' }]).map((l) => l.label)).toEqual(['the move in the line', 'the move that works'])
    expect(checkLegend([{ kind: 'square', color: 'red' }, { kind: 'arrow', color: 'red' }]).map((l) => l.label)).toEqual(['the threat', 'where it answers'])
    expect(checkLegend([])).toEqual([])
  })
})
