/**
 * COST-3 C (EXPLANATIONS.md "COST-3"; dev builds only, build.SHOW_COST): how a move's cost joins what Review and Analysis show today.
 * Pure, so both builds are tested: with `show` false every function gives back today's text unchanged.
 */
import type { ExplainCard, MoveCost } from '../api'
import { isQualityClass } from '../ui/moveQuality'

/** the labels the good-and-bad line is asked for (COST-2's L: inaccuracy, mistake, miss, blunder) */
export const COST_LABELS: ReadonlySet<string> = new Set(['inaccuracy', 'mistake', 'miss', 'blunder'])

export const isBadLabel = (cls: string | null | undefined): boolean => !!cls && isQualityClass(cls) && COST_LABELS.has(cls)

/** Review's key for a move's cost: the game, the run shown, the ply */
export const reviewCostKey = (gameId: number, runId: number | null | undefined, ply: number) => `r:${gameId}:${runId ?? ''}:${ply}`
/** Analysis's: the line's start and the moves up to and including the move */
export const analysisCostKey = (startFen: string, moves: string[]) => `a:${startFen}|${moves.join(' ')}`

/** The card with the mistake's sentence after today's (or in its place where today's is silent); today's card while the cost is
 *  pending, says nothing, or the build does not show it. */
export function cardWithCost(card: ExplainCard | null, cost: MoveCost | null | undefined, show: boolean): ExplainCard | null {
  const s = show && cost && !cost.pending && !cost.none ? cost.sentence : null
  if (!s) return card
  if (card) return { ...card, sentence: `${card.sentence} ${s}` }
  return { source: 'cost', sentence: s, grey: null, marks: [], line: null, fen: '' }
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
