/**
 * BOARD-2 C2 (owner, 2026-11-29 20:17 and 20:30 rows 3, 4): the captured pieces beside each name and the material lead.
 * Pure: tested in Node (captured.test.ts). Counted from the moves played (a promotion is not a capture; en passant takes a
 * pawn); grouped by type, pawns first, rising to the queen; the lead from the material on the board (pawn 1, knight and
 * bishop 3, rook 5, queen 9).
 */
import { Chess } from 'chess.js'

export type Kind = 'p' | 'n' | 'b' | 'r' | 'q'
const ORDER: Kind[] = ['p', 'n', 'b', 'r', 'q']
const VALUE: Record<Kind, number> = { p: 1, n: 3, b: 3, r: 5, q: 9 }

export interface Captured {
  /** the pieces White took (Black's), in order */
  white: Kind[]
  /** the pieces Black took (White's), in order */
  black: Kind[]
  /** White's material minus Black's on the board reached (positive: White ahead) */
  lead: number
}

const sorted = (k: Kind[]) => [...k].sort((a, b) => ORDER.indexOf(a) - ORDER.indexOf(b))

/** From the starting FEN and the moves played (SAN or UCI), as far as they are legal; *base*: what was taken before the
 *  starting FEN (a variation from a game's position). */
export function capturedFrom(startFen: string, moves: readonly string[], base?: { white: Kind[]; black: Kind[] }): Captured {
  const c = new Chess(startFen)
  const took: Record<'w' | 'b', Kind[]> = { w: [...(base?.white ?? [])], b: [...(base?.black ?? [])] }
  for (const m of moves) {
    let mv
    try {
      mv = /^[a-h][1-8][a-h][1-8][qrbn]?$/.test(m) ? c.move({ from: m.slice(0, 2), to: m.slice(2, 4), promotion: m[4] }) : c.move(m)
    } catch {
      break
    }
    // chess.js names the piece taken (en passant: 'p'); a promotion alone takes nothing
    if (mv.captured) took[mv.color].push(mv.captured as Kind)
  }
  let lead = 0
  for (const row of c.board()) for (const sq of row) if (sq && sq.type !== 'k') lead += (sq.color === 'w' ? 1 : -1) * VALUE[sq.type as Kind]
  return { white: sorted(took.w), black: sorted(took.b), lead }
}

/** After each move of a game (index i: after i moves), computed once: stepping through a game reads, never replays. */
export function capturedSeries(startFen: string, moves: readonly string[]): Captured[] {
  const c = new Chess(startFen)
  const took: Record<'w' | 'b', Kind[]> = { w: [], b: [] }
  let lead = 0
  for (const row of c.board()) for (const sq of row) if (sq && sq.type !== 'k') lead += (sq.color === 'w' ? 1 : -1) * VALUE[sq.type as Kind]
  const out: Captured[] = [{ white: [], black: [], lead }]
  for (const m of moves) {
    let mv
    try {
      mv = /^[a-h][1-8][a-h][1-8][qrbn]?$/.test(m) ? c.move({ from: m.slice(0, 2), to: m.slice(2, 4), promotion: m[4] }) : c.move(m)
    } catch {
      break
    }
    const sign = mv.color === 'w' ? 1 : -1
    if (mv.captured) {
      took[mv.color].push(mv.captured as Kind)
      lead += sign * VALUE[mv.captured as Kind]
    }
    if (mv.promotion) lead += sign * (VALUE[mv.promotion as Kind] - 1)
    out.push({ white: sorted(took.w), black: sorted(took.b), lead })
  }
  return out
}

/** The board reached by a variation: the game's series at the position it leaves from, then the variation's moves. */
export function capturedAt(series: readonly Captured[], rootIndex: number, rootFen: string, path: readonly string[]): Captured | null {
  const base = series[rootIndex]
  if (!base) return null
  return path.length ? capturedFrom(rootFen, path, base) : base
}

/** A series kept as a game grows (Play, a friend game): a move appended costs one move, not a replay of the game (BOARD-2
 *  D3: the replay was the largest part of each arriving move's work at 60 moves). Anything else (a new game, a move taken
 *  back) starts it again. */
export class CapturedLine {
  private fen = ''
  private moves: string[] = []
  private series: Captured[] = []
  private chess: Chess | null = null
  private took: Record<'w' | 'b', Kind[]> = { w: [], b: [] }

  update(startFen: string, moves: readonly string[]): Captured[] {
    const extends_ = startFen === this.fen && this.chess && moves.length >= this.moves.length && this.moves.every((m, i) => moves[i] === m)
    if (!extends_) {
      this.fen = startFen
      this.moves = []
      this.series = capturedSeries(startFen, [])
      this.chess = new Chess(startFen)
      this.took = { w: [], b: [] }
    }
    if (moves.length === this.moves.length) return this.series
    const c = this.chess!
    let lead = this.series[this.series.length - 1].lead
    const out = [...this.series]
    for (const m of moves.slice(this.moves.length)) {
      let mv
      try {
        mv = /^[a-h][1-8][a-h][1-8][qrbn]?$/.test(m) ? c.move({ from: m.slice(0, 2), to: m.slice(2, 4), promotion: m[4] }) : c.move(m)
      } catch {
        break
      }
      const sign = mv.color === 'w' ? 1 : -1
      if (mv.captured) {
        this.took[mv.color].push(mv.captured as Kind)
        lead += sign * VALUE[mv.captured as Kind]
      }
      if (mv.promotion) lead += sign * (VALUE[mv.promotion as Kind] - 1)
      out.push({ white: sorted(this.took.w), black: sorted(this.took.b), lead })
      this.moves.push(m)
    }
    this.series = out
    return out
  }
}

const OUTLINE: Record<Kind, string> = { p: '♙', n: '♘', b: '♗', r: '♖', q: '♕' }
// U+FE0E: the text form of the black pawn (no emoji)
const SOLID: Record<Kind, string> = { p: '♟\uFE0E', n: '♞', b: '♝', r: '♜', q: '♛' }

/** What a side's strip shows: the pieces it took (White's pieces outlined, Black's solid, F11) and its lead, if ahead. */
export function stripOf(c: Captured, side: 'white' | 'black'): { glyphs: { kind: Kind; glyph: string; same: boolean }[]; lead: number } {
  const kinds = side === 'white' ? c.white : c.black
  // the pieces White took are Black's (solid); Black took White's (outline)
  const set = side === 'white' ? SOLID : OUTLINE
  const lead = side === 'white' ? c.lead : -c.lead
  return { glyphs: kinds.map((k, i) => ({ kind: k, glyph: set[k], same: i > 0 && kinds[i - 1] === k })), lead: lead > 0 ? lead : 0 }
}
