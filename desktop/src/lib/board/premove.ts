/**
 * Premoves (BOARD-1 B4, P5; several queued as on Chess.com, owner 2026-11-29, FIXPLAN BOARD-1-PREMOVES): while the
 * opponent thinks the user queues moves; the board shows them played ahead. On the opponent's move the first is played
 * if it is still legal in the position that move made, otherwise the whole queue is cancelled (with the cancel sound).
 * Client-side: the server sees ordinary moves. The one legality rule, shared by Play against Stockfish and against a
 * friend, and by the server's test (server/test/premove.test.ts). Pure: tested in Node (premove.test.ts).
 */
import { Chess } from 'chess.js'
import { premove } from 'chessground/premove'
import { read } from 'chessground/fen'
import type { Key } from 'chessground/types'

export interface Queued {
  orig: Key
  dest: Key
  /** a promotion's piece */
  promo?: 'q' | 'r' | 'b' | 'n'
}

/** Is the queued premove a legal move in `fen` (with the side to move the premover)? */
export function premoveLegal(fen: string, orig: string, dest: string): boolean {
  try {
    return new Chess(fen).moves({ verbose: true }).some((m) => m.from === orig && m.to === dest)
  } catch {
    return false
  }
}

const sq = (k: string) => ({ f: k.charCodeAt(0) - 97, r: k.charCodeAt(1) - 49 })

/** The position with the user's queued moves played ahead, the opponent's pieces where they stand: what the board shows
 *  while premoves wait. A move that would move nothing is skipped. The side to move is the premover's. */
export function applyQueued(fen: string, queue: readonly Queued[], color: 'white' | 'black'): string {
  const parts = fen.split(' ')
  const grid: (string | null)[][] = parts[0].split('/').map((row) => {
    const out: (string | null)[] = []
    for (const ch of row) {
      if (/\d/.test(ch)) for (let i = 0; i < Number(ch); i++) out.push(null)
      else out.push(ch)
    }
    return out
  })
  const at = (k: string) => {
    const { f, r } = sq(k)
    return grid[7 - r][f]
  }
  const put = (k: string, p: string | null) => {
    const { f, r } = sq(k)
    grid[7 - r][f] = p
  }
  for (const q of queue) {
    const p = at(q.orig)
    if (!p) continue
    put(q.orig, null)
    let piece = p
    const o = sq(q.orig)
    const d = sq(q.dest)
    if (p.toLowerCase() === 'k' && Math.abs(d.f - o.f) === 2) {
      // castling: the rook comes round the king
      const rank = String(o.r + 1)
      const [rf, rt] = d.f > o.f ? ['h', 'f'] : ['a', 'd']
      const rook = at(rf + rank)
      put(rf + rank, null)
      if (rook) put(rt + rank, rook)
    }
    if (p.toLowerCase() === 'p' && (d.r === 7 || d.r === 0)) {
      const promo = q.promo ?? 'q'
      piece = p === 'P' ? promo.toUpperCase() : promo
    }
    put(q.dest, piece)
  }
  const board = grid
    .map((row) => {
      let s = ''
      let n = 0
      for (const c of row) {
        if (c === null) n++
        else {
          if (n) s += n
          n = 0
          s += c
        }
      }
      return s + (n ? n : '')
    })
    .join('/')
  return [board, color === 'white' ? 'w' : 'b', parts[2] ?? '-', '-', parts[4] ?? '0', parts[5] ?? '1'].join(' ')
}

/** Where each of the premover's pieces may be premoved in `fen` (chessground's own premove geometry). */
export function premoveDests(fen: string, color: 'white' | 'black'): Map<Key, Key[]> {
  const pieces = read(fen.split(' ')[0])
  const rights = fen.split(' ')[2] ?? '-'
  const canCastle = color === 'white' ? /[KQ]/.test(rights) : /[kq]/.test(rights)
  const out = new Map<Key, Key[]>()
  for (const [k, p] of pieces) {
    if (p.color !== color) continue
    const d = premove(pieces, k, canCastle)
    if (d.length) out.set(k, d)
  }
  return out
}
