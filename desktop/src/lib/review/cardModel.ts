/**
 * EXPLAIN-1 / BOARD-2: what the board draws for a card, and the legend under the navigator. Pure: tested in Node
 * (cardModel.test.ts). The marks come from the card (core/card.py), each from a finding's field and tagged with the board
 * it is true on (BOARD-2, EXPLANATIONS.md "BOARD-2: the cards"): `position` "after" (the move's own board) or "before"
 * (the better move's), and `step`, the card line's moves played from that root. The legend names only the marks drawn.
 */
import type { Key } from 'chessground/types'
import type { CardMark } from '../api'
import type { Mark } from '../board/marks'
import { onVariation, type Place } from './explore'

export function cardMarks(marks: CardMark[]): Mark[] {
  return marks.map((m) =>
    m.kind === 'arrow'
      ? { kind: 'arrow', from: m.from as Key, to: m.to as Key, color: m.color, dashed: m.dashed }
      : { kind: 'square', sq: m.sq as Key, color: 'red' },
  )
}

/** The card's marks true on one board: the move's own board is ("after", 0); the card line's k-th move is (its root, k). */
export function marksAt(marks: CardMark[], position: 'before' | 'after', step: number): CardMark[] {
  return marks.filter((m) => (m.position ?? 'after') === position && (m.step ?? 0) === step)
}

/** Two places show the same move: the same main-line position, or the same variation node. */
export function samePlace(a: Place, b: Place): boolean {
  const va = onVariation(a)
  if (va !== onVariation(b)) return false
  if (!va) return a.cur === b.cur
  return a.cur === b.cur && a.path[a.at - 1] === b.path[b.at - 1]
}

/** Round 8's legend, in its order, naming only what is drawn (BOARD-2: no "move played" mark exists). */
export function legend(marks: Mark[]): { label: string; swatch: 'line' | 'square'; color: string }[] {
  const has = (p: (m: Mark) => boolean) => marks.some(p)
  const out: { label: string; swatch: 'line' | 'square'; color: string }[] = []
  if (has((m) => m.kind === 'arrow' && m.color === 'red')) out.push({ label: 'the threat', swatch: 'line', color: 'red' })
  if (has((m) => m.kind === 'arrow' && m.color === 'green')) out.push({ label: 'the move that works', swatch: 'line', color: 'green' })
  if (has((m) => m.kind === 'arrow' && m.color === 'yellow' && !!m.dashed)) out.push({ label: 'check', swatch: 'line', color: 'yellow' })
  if (has((m) => m.kind === 'square' && m.color === 'red')) out.push({ label: 'attacked squares', swatch: 'square', color: 'red' })
  return out
}
