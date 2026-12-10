/**
 * EXPLAIN-1 / BOARD-2: what the board draws for a card, and the legend under the navigator. Pure: tested in Node
 * (cardModel.test.ts). The marks come from the card (core/card.py), each from a finding's field and tagged with the board
 * it is true on (BOARD-2, EXPLANATIONS.md "BOARD-2: the cards"): `position` "after" (the move's own board) or "before"
 * (the better move's), and `step`, the card line's moves played from that root. The legend names only the marks drawn.
 */
import type { Key } from 'chessground/types'
import type { CardMark, CardWhy } from '../api'
import type { Mark } from '../board/marks'
import { onVariation, type Place } from './explore'

/** POS-2 C (POSITIONAL.md "POS-2", C): the engine's plan line. EXPLAIN-3 D (owner, 2026-12-01): no longer on the card; the
 *  sidecar's explain_move sends it (`plan`, the top line from the position after the move) while its POS_PLANS switch is on
 *  (off until the owner's read), and Review's engine panel shows it beside the engine's top line. */
export interface CardPlan {
  rule: string
  feature: string
  text: string
  ucis: string[]
  line: string
  depth: number | null
  at: number
  target: string
  /** EXPLAIN-3 D: the piece a pawn push also anchors, [name, square] */
  anchors?: [string, string] | null
}

/** The plan line of an explain_move result, or null (no field: the switch off, an older sidecar, or no plan here). */
export function planOf(result: unknown): CardPlan | null {
  const p = (result as { plan?: CardPlan | null } | null)?.plan
  return p && typeof p.text === 'string' && p.text ? p : null
}

/** The plan's evidence, for its tooltip: the stored line it rests on, with its depth. */
export function planEvidence(p: CardPlan): string {
  return `The engine's line${p.depth ? ` at depth ${p.depth}` : ''}: ${p.line}`
}

/** The card's marks of one board as board marks. EXPLAIN-4 D: arrows from each piece a sentence names to what it attacks (a
 *  stopped threat's attackers, a tactic's piece to each piece it hits) are red ("the threat") or dashed yellow at a king
 *  ("check"), as the legend says; where two or more arrows end on one square their tips stop short (`short`: 0.3 of a square
 *  before its centre, still inside it, heads smaller; board/marks.ts), so their heads stay apart. */
export function cardMarks(marks: CardMark[]): Mark[] {
  const into = new Map<string, number>()
  for (const m of marks) if (m.kind === 'arrow' && m.to) into.set(m.to, (into.get(m.to) ?? 0) + 1)
  return marks.map((m) =>
    m.kind === 'arrow'
      ? { kind: 'arrow', from: m.from as Key, to: m.to as Key, color: m.color, dashed: m.dashed, ...(m.short || (into.get(m.to as string) ?? 0) > 1 ? { short: true } : {}) }
      : { kind: 'square', sq: m.sq as Key, color: m.color === 'yellow' ? 'yellow' : 'red' },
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
  // WHY-NOW-2 E (Y7; every build since SHIP-1 Z4): their last move first, as the WN mockups list it (visual check of WN1)
  if (has((m) => m.kind === 'arrow' && m.color === 'grey')) out.push({ label: 'their last move', swatch: 'line', color: 'grey' })
  if (has((m) => m.kind === 'arrow' && m.color === 'red')) out.push({ label: 'the threat', swatch: 'line', color: 'red' })
  if (has((m) => m.kind === 'arrow' && m.color === 'green')) out.push({ label: 'the move that works', swatch: 'line', color: 'green' })
  if (has((m) => m.kind === 'arrow' && m.color === 'yellow' && !!m.dashed)) out.push({ label: 'check', swatch: 'line', color: 'yellow' })
  if (has((m) => m.kind === 'square' && m.color === 'red')) out.push({ label: 'attacked squares', swatch: 'square', color: 'red' })
  if (has((m) => m.kind === 'square' && m.color === 'blue')) out.push({ label: 'what the explanation rests on', swatch: 'square', color: 'blue' })
  // WHY-NOW-2 E (Y7): the square that changed, last
  if (has((m) => m.kind === 'square' && m.color === 'yellow')) out.push({ label: 'what changed', swatch: 'square', color: 'yellow' })
  return out
}

/** EXPLAIN-2 D: the headings of the evidence trail's groups, in their order. */
export const WHY_HEADINGS: Record<'board' | 'engine' | 'game' | 'inference', string> = {
  board: 'On the board',
  engine: 'From the engine',
  game: 'From the game',
  inference: 'Reasoning',
}

/** The card's evidence trail, or null (an older sidecar sends none). */
export function whyOf(card: unknown): CardWhy | null {
  const w = (card as { why?: CardWhy | null } | null)?.why
  return w && Array.isArray(w.groups) && w.groups.length ? w : null
}

/** Every square the open trail names (its board items), each once: the board draws them while "Why?" is open. */
export function whySquares(...whys: (CardWhy | null | undefined)[]): string[] {
  const out: string[] = []
  for (const w of whys)
    for (const g of w?.groups ?? [])
      if (g.type === 'board') for (const it of g.items) for (const s of it.squares ?? []) if (/^[a-h][1-8]$/.test(s) && !out.includes(s)) out.push(s)
  return out
}

/** The trail's squares as board marks: blue, so they never read as a threat (red) or a move (green). */
export function whyMarks(squares: string[]): Mark[] {
  return squares.map((sq) => ({ kind: 'square', sq: sq as Key, color: 'blue' }))
}
