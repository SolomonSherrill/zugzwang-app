import { describe, expect, it } from 'vitest'
import { applyQueued, premoveDests, premoveLegal } from './premove'

describe('a premove is played only if still legal (B4)', () => {
  // after 1. e4 c5, White to move
  const fen = 'rnbqkbnr/pp1ppppp/8/2p5/4P3/8/PPPP1PPP/RNBQKBNR w KQkq c6 0 2'
  it('Nf3 queued during the reply is played', () => {
    expect(premoveLegal(fen, 'g1', 'f3')).toBe(true)
  })
  it('exd5 queued for a reply that never came to d5 is cancelled', () => {
    expect(premoveLegal(fen, 'e4', 'd5')).toBe(false)
  })
  it('a piece the reply captured cannot move', () => {
    expect(premoveLegal('rnbqkbnr/pppp1ppp/8/4p3/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1', 'h5', 'f7')).toBe(false)
  })
})

describe('several premoves (owner 2026-11-29, as on Chess.com)', () => {
  // 1. e4, Black to move: White queues Nf3 then Bc4
  const fen = 'rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1'
  it('the board shows the queue played ahead, the opponent where it stands, White to move', () => {
    const v = applyQueued(fen, [{ orig: 'g1', dest: 'f3' }, { orig: 'f1', dest: 'c4' }], 'white')
    expect(v).toBe('rnbqkbnr/pppppppp/8/8/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 0 1')
  })
  it('castling brings the rook round; a pawn reaching the end becomes the chosen piece', () => {
    const v = applyQueued('4k3/1P6/8/8/8/8/8/4K2R b K - 0 1', [{ orig: 'e1', dest: 'g1' }, { orig: 'b7', dest: 'b8' }], 'white')
    expect(v.split(' ')[0]).toBe('1Q2k3/8/8/8/8/8/8/5RK1')
  })
  it('premove squares follow the queued position (the bishop on c4 can go on to f7)', () => {
    const v = applyQueued(fen, [{ orig: 'g1', dest: 'f3' }, { orig: 'f1', dest: 'c4' }], 'white')
    const d = premoveDests(v, 'white')
    expect(d.get('c4')).toContain('f7')
    expect(d.get('e1')).toContain('g1') // castling, the rights still there
    expect(d.has('e8')).toBe(false) // only the premover's pieces
  })
})
