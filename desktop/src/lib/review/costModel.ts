/**
 * COST-3 C (EXPLANATIONS.md "COST-3"; build.SHOW_COST, every build since COST-6 E): how a move's cost joins what Review and Analysis show today.
 * Pure, so both builds are tested: with `show` false every function gives back today's text unchanged.
 */
import type { CardMark, ExplainCard, MoveCost } from '../api'
import { isQualityClass } from '../ui/moveQuality'

/** the labels the good-and-bad line is asked for (COST-2's L: inaccuracy, mistake, miss, blunder) */
export const COST_LABELS: ReadonlySet<string> = new Set(['inaccuracy', 'mistake', 'miss', 'blunder'])

export const isBadLabel = (cls: string | null | undefined): boolean => !!cls && isQualityClass(cls) && COST_LABELS.has(cls)

/** Review's key for a move's cost: the game, the run shown, the ply */
export const reviewCostKey = (gameId: number, runId: number | null | undefined, ply: number) => `r:${gameId}:${runId ?? ''}:${ply}`
/** Analysis's: the line's start and the moves up to and including the move */
export const analysisCostKey = (startFen: string, moves: string[]) => `a:${startFen}|${moves.join(' ')}`

/** COST-5: a middlegame mistake's marks as card marks, on the board after his move (as WHY-NOW's are drawn). SHIP-2 D: the reply the text names, a red arrow
 *  (the red a card's reply has), and a missed move's, a green one; for every text of the cost. */
export function costMarks(c: MoveCost): CardMark[] {
  const m = c.marks
  if (!m) return []
  const at = { position: 'after' as const, step: 0 }
  const arrow = (a: [string, string] | null | undefined, color: 'red' | 'green', field: string): CardMark[] =>
    a ? [{ kind: 'arrow', from: a[0], to: a[1], color, dashed: false, field, ...at }] : []
  return [
    ...arrow(m.reply, 'red', 'cost.reply'),
    ...(m.reply && m.missed && sameTwo(m.reply.join(''), m.missed.join('')) ? [] : arrow(m.missed, 'green', 'cost.missed')),
    ...m.check.map(([from, to]): CardMark => ({ kind: 'arrow', from, to, color: 'yellow', dashed: true, field: 'cost.check', ...at })),
    ...m.red.map((sq): CardMark => ({ kind: 'square', sq, color: 'red', field: 'cost.tactic', ...at })),
    ...(m.yellow ? [{ kind: 'square', sq: m.yellow, color: 'yellow', field: 'cost.changed', ...at } as CardMark] : []),
  ]
}

const onOwnBoard = (m: CardMark) => (m.position ?? 'after') === 'after' && (m.step ?? 0) === 0
const squares = (m: CardMark) => (m.kind === 'arrow' ? `${m.from}${m.to}` : (m.sq as string))

/** Whether two arrows ("e5d4") lie on the same two squares, either way round: one of them would cover the other */
export const sameTwo = (a: string, b: string): boolean => a === b || (a.slice(0, 2) === b.slice(2, 4) && a.slice(2, 4) === b.slice(0, 2))

/** Two lists of marks on one board: a second arrow on the same two squares (either way round), or a second mark of a square, is left out (SHIP-2 D) */
function joined(today: CardMark[], more: CardMark[]): CardMark[] {
  const have = today.filter(onOwnBoard).map(squares)
  return more.length ? [...today, ...more.filter((m) => !have.some((h) => sameTwo(h, squares(m))))] : today
}

/** The card with the mistake's sentence after today's (or in its place where today's is silent, or `instead`); today's card while the cost is
 *  pending, says nothing, or the build does not show it. */
export function cardWithCost(card: ExplainCard | null, cost: MoveCost | null | undefined, show: boolean): ExplainCard | null {
  const says = show && !!cost && !cost.pending && !cost.none
  const s = says ? cost!.sentence : null
  // the good-and-bad line under a card brings its arrows (SHIP-2 D); with no card, Review draws them itself (`lineOnlyMarks`)
  if (!s) return card && says && cost!.line && cost!.marks ? { ...card, marks: joined(card.marks, costMarks(cost!)) } : card
  const marks = costMarks(cost!)
  // the sentence that gives way takes its marks on the move's own board with it
  if (card && cost!.instead) return { ...card, sentence: s, marks: marks.length ? joined(card.marks.filter((m) => !onOwnBoard(m)), marks) : card.marks }
  if (card) return { ...card, sentence: `${card.sentence} ${s}`, marks: joined(card.marks, marks) }
  return { source: 'cost', sentence: s, grey: null, marks, line: null, fen: '' }
}

/** The marks of a good-and-bad line that stands alone (no card): on the board after his move */
export function lineOnlyMarks(card: ExplainCard | null, cost: MoveCost | null | undefined, show: boolean): CardMark[] {
  return show && !card && cost && !cost.pending && !cost.none && !cost.sentence && cost.line ? costMarks(cost) : []
}

/** Review's line under the move: the good-and-bad line where a cost is found; else today's (`today`: the line as FIX-2 left it,
 *  with the move's name and a full stop, or null). */
export function lineWithCost(today: string | null, cost: MoveCost | null | undefined, show: boolean): string | null {
  const l = show && cost && !cost.pending && !cost.none ? cost.line : null
  return l || today
}

/** Analysis's line after the move's name: the good-and-bad line where a cost is found; else today's (`labelledEffects`'s). */
export function analysisLineWithCost(today: string | null, cost: MoveCost | null | undefined, show: boolean): string | null {
  const l = show && cost && !cost.pending && !cost.none ? cost.lineBody : null
  return l || today
}
