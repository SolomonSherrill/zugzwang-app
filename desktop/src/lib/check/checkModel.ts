/**
 * Check my line (CHECK-1 B3, B4; CHECK.md): the pure part. Which moves make "his line" (moves he plays on the board, one
 * after another from where the board is; a card's "Show the line", an engine-line or explorer click does not count and
 * ends it), when "Check this line?" asks, whose move it is, and a typed move read against the legal moves (SAN or a
 * square pair; an ambiguous or illegal entry is said, never guessed). Tested in Node (checkModel.test.ts).
 */
import { Chess, type Move } from 'chess.js'

export interface LineMove {
  uci: string
  san: string
  fen: string
}

/** The line he is playing: from `startFen`, his moves and theirs, in order. `id` tells one line from the next. */
export interface Built {
  id: number
  startFen: string
  moves: LineMove[]
}

/** Where a move came from: played on the board (dragged, clicked, typed, "Let them answer") or anything else. */
export type Origin = 'board' | 'other'

/** The position at the line's end. */
export const endFen = (b: Built): string => (b.moves.length ? b.moves[b.moves.length - 1].fen : b.startFen)

/** The same position (placement, side to move, castling, en passant; the clocks aside). */
export function samePosition(a: string, b: string): boolean {
  return a.split(' ').slice(0, 4).join(' ') === b.split(' ').slice(0, 4).join(' ')
}

/** A move made on the board from `fenBefore`: it extends the line when played at its end, else starts a new line.
 *  A move from anywhere else (a card's line, the engine lines, the explorer) ends the line: null. */
export function track(b: Built | null, fenBefore: string, m: LineMove, origin: Origin, nextId: () => number): Built | null {
  if (origin !== 'board') return null
  if (b && samePosition(endFen(b), fenBefore)) return { ...b, moves: [...b.moves, m] }
  return { id: nextId(), startFen: fenBefore, moves: [m] }
}

/** "Check this line?": from the second move he plays, while the board is on the line's end, off the main line, and he
 *  has not said "Not now" to this line. */
export function asks(b: Built | null, boardFen: string, offMain: boolean, dismissed: ReadonlySet<number>): boolean {
  return !!b && b.moves.length >= 2 && offMain && !dismissed.has(b.id) && samePosition(endFen(b), boardFen)
}

export const turnOf = (fen: string): 'w' | 'b' => (fen.split(' ')[1] === 'b' ? 'b' : 'w')

/** "You": the side that makes the line's first move. */
export const youOf = (b: Built): 'w' | 'b' => turnOf(b.startFen)

/** Their move in his line (after at least one move of his): "Let them answer" is offered. */
export function theirMove(b: Built | null): boolean {
  return !!b && b.moves.length > 0 && turnOf(endFen(b)) !== youOf(b)
}

/** "5... g2+" / "6. Nxh4" for each move of the line. */
export function lineLabels(b: Built): string[] {
  const parts = b.startFen.split(' ')
  let full = Math.max(1, Number.parseInt(parts[5] ?? '1', 10) || 1)
  let turn = turnOf(b.startFen)
  return b.moves.map((m) => {
    const s = turn === 'w' ? `${full}. ${m.san}` : `${full}... ${m.san}`
    if (turn === 'b') full++
    turn = turn === 'w' ? 'b' : 'w'
    return s
  })
}

/** The line as the move list writes it: "5... g2+ 6. Nxh4 gxf1=Q+". */
export function lineText(b: Built): string {
  const labels = lineLabels(b)
  return labels
    .map((l, i) => {
      if (i === 0) return l
      const black = /^\d+\.\.\. /.test(l)
      return black ? l.replace(/^\d+\.\.\. /, '') : l
    })
    .join(' ')
}

export type Typed = { ok: true; uci: string; san: string } | { ok: false; message: string }

const strip = (s: string) => s.replace(/[+#!?]/g, '').replace(/0/g, 'O').trim()

/** A move typed in the card: SAN ("Nf3", "exd5", "O-O", "e8=Q") or a square pair ("g1f3", "g1-f3", "g1 f3", "e7e8q"),
 *  read against the legal moves of `fen`. Ambiguous or illegal: said, never guessed. */
export function readTyped(fen: string, input: string): Typed {
  const raw = input.trim()
  if (!raw) return { ok: false, message: 'Type a move, as Nf3 or g1f3.' }
  let legal: Move[]
  try {
    legal = new Chess(fen).moves({ verbose: true })
  } catch {
    return { ok: false, message: 'This position has no legal moves.' }
  }
  const uciOf = (m: Move) => m.from + m.to + (m.promotion ?? '')
  // a square pair
  const pair = raw.toLowerCase().match(/^([a-h][1-8])\s*[-x ]?\s*([a-h][1-8])\s*=?\s*([qrbn])?$/)
  if (pair) {
    const hits = legal.filter((m) => m.from === pair[1] && m.to === pair[2] && (pair[3] ? m.promotion === pair[3] : true))
    if (hits.length === 1) return { ok: true, uci: uciOf(hits[0]), san: hits[0].san }
    if (hits.length > 1) return { ok: false, message: `${raw} is ambiguous: say which piece it promotes to (${hits.map((m) => m.san).join(', ')}).` }
    return { ok: false, message: `${raw} is not a legal move here.` }
  }
  const want = strip(raw)
  // SAN, as written (checks and marks aside)
  const exact = legal.filter((m) => strip(m.san) === want)
  if (exact.length === 1) return { ok: true, uci: uciOf(exact[0]), san: exact[0].san }
  // a SAN that names too little ("Nd2" with two knights able to go there; "e8" for a promotion)
  const m = want.match(/^([KQRBN])?([a-h])?([1-8])?x?([a-h][1-8])(?:=?([QRBN]))?$/i)
  if (m) {
    const piece = (m[1] ?? 'p').toLowerCase()
    const hits = legal.filter(
      (x) =>
        x.piece === piece &&
        x.to === m[4].toLowerCase() &&
        (!m[2] || x.from[0] === m[2]) &&
        (!m[3] || x.from[1] === m[3]) &&
        (!m[5] || x.promotion === m[5].toLowerCase()),
    )
    if (hits.length === 1) return { ok: true, uci: uciOf(hits[0]), san: hits[0].san }
    if (hits.length > 1) return { ok: false, message: `${raw} is ambiguous: ${hits.map((x) => x.san).join(' or ')}?` }
  }
  return { ok: false, message: `${raw} is not a legal move here.` }
}

/** The legend under the board for a check's marks (boards CK1, CK2): each colour the result draws, named once. */
export function checkLegend(marks: { kind: string; color: string }[]): { label: string; swatch: 'line' | 'square'; color: string }[] {
  const has = (kind: string, color: string) => marks.some((m) => m.kind === kind && m.color === color)
  const out: { label: string; swatch: 'line' | 'square'; color: string }[] = []
  if (has('arrow', 'purple')) out.push({ label: 'the move in the line', swatch: 'line', color: 'purple' })
  if (has('arrow', 'green')) out.push({ label: 'the move that works', swatch: 'line', color: 'green' })
  if (has('arrow', 'red')) out.push({ label: 'the threat', swatch: 'line', color: 'red' })
  // UX-2 B (his read of UX-1 item 6): Check my line's red square is where the answer lands (line_check.py tints the answer
  // arrow's destination), not "attacked squares" as on a card
  if (has('square', 'red')) out.push({ label: 'where it answers', swatch: 'square', color: 'red' })
  return out
}
