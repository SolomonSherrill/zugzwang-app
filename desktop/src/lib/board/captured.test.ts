import { describe, expect, it } from 'vitest'
import { CapturedLine, capturedFrom, capturedSeries, stripOf } from './captured'

const START = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1'

describe('captured pieces and the lead (BOARD-2 C2)', () => {
  it('equal material: the same pieces taken each way, no lead', () => {
    const c = capturedFrom(START, ['e4', 'd5', 'exd5', 'Qxd5', 'Nc3', 'Qxd2+', 'Bxd2'])
    expect(c.white).toEqual(['p', 'q'])
    expect(c.black).toEqual(['p', 'p'])
    expect(c.lead).toBe(8)
    expect(stripOf(c, 'white').lead).toBe(8)
    expect(stripOf(c, 'black').lead).toBe(0)
    const even = capturedFrom(START, ['e4', 'd5', 'exd5', 'Qxd5'])
    expect(even.lead).toBe(0)
    expect(stripOf(even, 'white')).toEqual({ glyphs: [{ kind: 'p', glyph: '♟\uFE0E', same: false }], lead: 0 })
    expect(stripOf(even, 'black')).toEqual({ glyphs: [{ kind: 'p', glyph: '♙', same: false }], lead: 0 })
  })
  it('en passant takes a pawn', () => {
    const c = capturedFrom(START, ['e4', 'a6', 'e5', 'd5', 'exd6'])
    expect(c.white).toEqual(['p'])
    expect(c.lead).toBe(1)
  })
  it('a promotion is not a capture, but the new queen counts in the lead', () => {
    const fen = '8/P6k/8/8/8/8/7K/8 w - - 0 1'
    const c = capturedFrom(fen, ['a7a8q'])
    expect(c.white).toEqual([])
    expect(c.lead).toBe(9)
    // a capture that promotes: the rook taken counts, the promotion does not
    const fen2 = '1r5k/P7/8/8/8/8/7K/8 w - - 0 1'
    const d = capturedFrom(fen2, ['axb8=Q'])
    expect(d.white).toEqual(['r'])
    expect(d.lead).toBe(9)
  })
  it('grouped by type, pawns first rising to the queen; the same type stacked', () => {
    // the queen takes them in the order queen, rook, bishop, pawn
    const c = capturedFrom('7k/8/8/p7/b7/r7/q7/Q5K1 w - - 0 1', ['a1a2', 'h8h7', 'a2a3', 'h7h8', 'a3a4', 'h8h7', 'a4a5'])
    expect(c.white).toEqual(['p', 'b', 'r', 'q'])
    expect(c.lead).toBe(9)
    expect(stripOf(c, 'white').glyphs.map((g) => g.glyph).join('')).toBe('♟\uFE0E♝♜♛')
  })
  it('the series equals the replay at every position', () => {
    const moves = ['e4', 'd5', 'exd5', 'Qxd5', 'Nc3', 'Qxd2+', 'Bxd2', 'e5', 'Qg4', 'Bxg4']
    const s = capturedSeries(START, moves)
    expect(s.length).toBe(moves.length + 1)
    for (let i = 0; i <= moves.length; i++) expect(s[i]).toEqual(capturedFrom(START, moves.slice(0, i)))
    expect(capturedSeries('8/P6k/8/8/8/8/7K/8 w - - 0 1', ['a7a8q'])[1]).toEqual({ white: [], black: [], lead: 9 })
  })
  it('a growing line: each appended move extends the series, which equals the replay; a take-back starts again', () => {
    const moves = ['e4', 'd5', 'exd5', 'Qxd5', 'Nc3', 'Qxd2+', 'Bxd2', 'e5']
    const line = new CapturedLine()
    for (let n = 0; n <= moves.length; n++) expect(line.update(START, moves.slice(0, n))).toEqual(capturedSeries(START, moves.slice(0, n)))
    expect(line.update(START, moves.slice(0, 3))).toEqual(capturedSeries(START, moves.slice(0, 3)))
    expect(line.update(START, ['d4', 'e5', 'dxe5'])).toEqual(capturedSeries(START, ['d4', 'e5', 'dxe5']))
  })
  it('UCI and SAN alike; stops at the first illegal move', () => {
    expect(capturedFrom(START, ['e2e4', 'd7d5', 'e4d5']).white).toEqual(['p'])
    expect(capturedFrom(START, ['e4', 'Ke7??', 'Qh5']).white).toEqual([])
  })
})
