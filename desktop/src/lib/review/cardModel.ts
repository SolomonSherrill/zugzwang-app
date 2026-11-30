/**
 * EXPLAIN-1: what the board draws for a card, and the legend under the navigator (rulings 2 and 3). Pure: tested in
 * Node (cardModel.test.ts). The marks come from the card (core/card.py), each from a finding's field; the legend names
 * only the marks drawn. The stepper walks the proof's line: the board after the current move, that move a purple arrow,
 * and the check it gives dashed in yellow.
 */
import { Chess, type Square } from 'chess.js'
import type { Key } from 'chessground/types'
import type { CardMark, ExplainCard } from '../api'
import type { Mark } from '../board/marks'

export function cardMarks(marks: CardMark[]): Mark[] {
  return marks.map((m) =>
    m.kind === 'arrow'
      ? { kind: 'arrow', from: m.from as Key, to: m.to as Key, color: m.color, dashed: m.dashed }
      : { kind: 'square', sq: m.sq as Key, color: 'red' },
  )
}

/** Round 8's legend, in its order, naming only what is drawn. */
export function legend(marks: Mark[]): { label: string; swatch: 'line' | 'square'; color: string }[] {
  const has = (p: (m: Mark) => boolean) => marks.some(p)
  const out: { label: string; swatch: 'line' | 'square'; color: string }[] = []
  if (has((m) => m.kind === 'arrow' && m.color === 'purple')) out.push({ label: 'the move in the line', swatch: 'line', color: 'purple' })
  if (has((m) => m.kind === 'arrow' && m.color === 'red')) out.push({ label: 'the threat', swatch: 'line', color: 'red' })
  if (has((m) => m.kind === 'arrow' && m.color === 'green')) out.push({ label: 'the move that works', swatch: 'line', color: 'green' })
  if (has((m) => m.kind === 'arrow' && m.color === 'yellow' && !!m.dashed)) out.push({ label: 'check', swatch: 'line', color: 'yellow' })
  if (has((m) => m.kind === 'square' && m.color === 'red')) out.push({ label: 'attacked squares', swatch: 'square', color: 'red' })
  if (has((m) => m.kind === 'arrow' && m.color === 'grey')) out.push({ label: 'the move played', swatch: 'line', color: 'grey' })
  return out
}

export interface StepView {
  fen: string
  lastMove: [Key, Key]
  marks: Mark[]
  check: boolean
}

/** The line's moves numbered as the stepper's chips show them ("14…Qg3+", "15.Kf1"). */
export function numberedSans(startFen: string, sans: string[]): string[] {
  const parts = startFen.split(' ')
  let n = Number(parts[5]) || 1
  let white = parts[1] !== 'b'
  return sans.map((s) => {
    const out = white ? `${n}.${s}` : `${n}…${s}`
    if (!white) n++
    white = !white
    return out
  })
}

/** The stepper at move `i` (1-based) of the card's line. */
export function stepView(line: NonNullable<ExplainCard['line']>, i: number): StepView {
  const c = new Chess(line.startFen)
  let last: [Key, Key] = ['a1', 'a1']
  for (let k = 0; k < i && k < line.ucis.length; k++) {
    const u = line.ucis[k]
    c.move({ from: u.slice(0, 2), to: u.slice(2, 4), promotion: u[4] })
    last = [u.slice(0, 2) as Key, u.slice(2, 4) as Key]
  }
  const marks: Mark[] = [{ kind: 'arrow', from: last[0], to: last[1], color: 'purple' }]
  if (c.inCheck()) {
    // the check: from each piece giving it to the king (the line's own move)
    const turn = c.turn()
    const king = c.board().flat().find((p) => p && p.type === 'k' && p.color === turn)
    if (king) for (const sq of c.attackers(king.square as Square, turn === 'w' ? 'b' : 'w')) marks.push({ kind: 'arrow', from: sq as Key, to: king.square as Key, color: 'yellow', dashed: true })
  }
  return { fen: c.fen(), lastMove: last, marks, check: c.inCheck() }
}
