import { describe, expect, it } from 'vitest'
import { gameEndView, kingSquares } from './gameEnd'

const FEN = 'rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3' // fool's mate

describe('game end on the board (B6, R9GameEnd)', () => {
  it("finds both kings", () => {
    expect(kingSquares(FEN)).toEqual({ white: 'e1', black: 'e8' })
  })
  it('mate: a crown for the winner, # for the loser, the loser tips over', () => {
    const v = gameEndView({ result: '0-1', termination: 'checkmate' }, FEN, 'tip', false)
    expect(v.badges).toEqual([
      { sq: 'e8', badge: 'crown', color: 'black' },
      { sq: 'e1', badge: 'mate', color: 'white' },
    ])
    expect(v.tip).toBe('white')
  })
  it('resigned: a flag, and the tip; Play and the Friends server name it differently', () => {
    for (const t of ['resignation', 'resign']) {
      const v = gameEndView({ result: '1-0', termination: t }, FEN, 'tip', false)
      expect(v.badges.map((b) => b.badge)).toEqual(['crown', 'resign'])
      expect(v.tip).toBe('black')
    }
  })
  it('on time: a clock, and no tip', () => {
    const v = gameEndView({ result: '1-0', termination: 'timeout' }, FEN, 'tip', false)
    expect(v.badges.map((b) => b.badge)).toEqual(['crown', 'time'])
    expect(v.tip).toBeNull()
  })
  it('a draw: ½ on both, no tip', () => {
    for (const t of ['stalemate', 'draw_agreed', 'threefold_repetition', 'insufficient_material', 'timeout_vs_insufficient']) {
      const v = gameEndView({ result: '1/2-1/2', termination: t }, FEN, 'tip', false)
      expect(v.badges.map((b) => b.badge)).toEqual(['draw', 'draw'])
      expect(v.tip).toBeNull()
    }
  })
  it('another ending (abandoned): crown and a plain mark, no tip', () => {
    const v = gameEndView({ result: '0-1', termination: 'abandoned' }, FEN, 'tip', false)
    expect(v.badges.map((b) => b.badge)).toEqual(['crown', 'lost'])
    expect(v.tip).toBeNull()
  })
  it('"Badges only", reduced motion: badges, no tip; "Off": nothing', () => {
    expect(gameEndView({ result: '0-1', termination: 'checkmate' }, FEN, 'badges', false).tip).toBeNull()
    const r = gameEndView({ result: '0-1', termination: 'checkmate' }, FEN, 'tip', true)
    expect(r.tip).toBeNull()
    expect(r.badges).toHaveLength(2)
    expect(gameEndView({ result: '0-1', termination: 'checkmate' }, FEN, 'off', false)).toEqual({ badges: [], tip: null })
    expect(gameEndView(null, FEN, 'tip', false)).toEqual({ badges: [], tip: null })
  })
})
