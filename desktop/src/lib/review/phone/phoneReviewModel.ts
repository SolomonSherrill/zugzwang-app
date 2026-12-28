/** WEB-1c C1 (WEB.md V5; boards WB6-WB9): the phone Review's rules, pure. The screen (PhoneReview.svelte) shares GameReview's
 *  state and logic; only what the phone layout decides on its own is here. */
import type { GameDetail, MoveAnalysisInfo } from '../../api'
import { QUALITY, isQualityClass } from '../../ui/moveQuality'
import { afterValue, formatEval, moveLabel, storedEvalAt } from '../reviewModel'

/** The card's three heights (WB9): one line when the move has nothing more to say, partway (by itself) when it has a
 *  sentence, the whole card on a tap or a drag up. */
export type CardHeight = 'line' | 'part' | 'full'

export function cardHeight(hasSentence: boolean, opened: boolean): CardHeight {
  if (opened) return 'full'
  return hasSentence ? 'part' : 'line'
}

/** The labels a "better move" line is shown for (WB6 (3): "for a mistake the better move") */
const BETTER_FOR = new Set(['inaccuracy', 'mistake', 'miss', 'blunder'])

export interface Verdict {
  /** "14... a4" */
  label: string
  cls: string | null
  /** the label's name ("Mistake"), null for an unlabelled move */
  name: string | null
  /** the score change from White's side: "+0.8 → −1.4", or one value when it did not change */
  change: string
  /** the better move, for an inaccuracy, mistake, miss or blunder whose stored best differs from the move played */
  better: { label: string; uci: string } | null
}

/** The verdict line of move *ply* (0-based) from the review's stored rows: its label, the score before and after it from
 *  White's side (the eval bar's numbers: the position's stored score, EXPLAIN-1 ruling 5), and the better move. */
export function verdictOf(game: GameDetail, byPly: ReadonlyMap<number, MoveAnalysisInfo>, ply: number, betterSan: (uci: string) => string | null): Verdict | null {
  const p = game.plies[ply]
  if (!p) return null
  const startsWhite = !game.startFen.includes(' b ')
  const a = byPly.get(ply)
  const cls = a?.classification ?? null
  const name = cls && isQualityClass(cls) ? QUALITY[cls].name : null
  const before = formatEval(storedEvalAt(byPly, ply, startsWhite))
  const after = formatEval(afterValue(byPly, ply, startsWhite))
  const change = !before || !after ? after || before : before === after ? after : before + ' → ' + after
  let better: Verdict['better'] = null
  if (a && cls && BETTER_FOR.has(cls) && a.bestUci && a.bestUci !== a.playedUci) {
    const san = betterSan(a.bestUci)
    if (san) better = { label: moveLabel(ply, san, startsWhite), uci: a.bestUci }
  }
  return { label: moveLabel(ply, p.san, startsWhite), cls, name, change, better }
}

/** Where Next moment goes (WB9: it names the moment it goes to, "3 of 4"): the first moment after the move shown. */
export function nextMomentOf(momentPlies: readonly number[], cur: number): { ply: number; index: number; total: number } | null {
  const sorted = [...momentPlies].sort((a, b) => a - b)
  const i = sorted.findIndex((p) => p > cur - 1)
  return i < 0 ? null : { ply: sorted[i], index: i + 1, total: sorted.length }
}

/** The board's size (a multiple of 8: chessground draws whole-pixel squares) and how many engine lines fit. Portrait: the
 *  screen's width less the thin bar, unless the height left after the fixed parts is shorter; the engine lines give way
 *  first (three where they fit at 44 px each, then one), then the board shrinks. Landscape: the height, and the lines beside the
 *  board by the same rule (three only where the fixed parts and *minRest* fit under them). */
export const BAR_PX = 10
export const GAP_PX = 4
/** An engine line's row: a 44 px touch target (DESIGN-1b, his yes on t-line-rows; 30 px before). SHIP-3 D (his ruling, 2026-12-27): 44 px where
 *  that hides nothing the 30 px rows left room for; elsewhere the tallest height, never under 30 px, that brings it back (lineRowPx). */
export const LINE_ROW_PX = 44
export const LINE_ROW_MIN_PX = 30
/** The board keeps the size it had with 30 px rows (his yes: "moves the board down", never smaller): where the height decides its size, one 30 px
 *  row is counted. How many lines show stays decided at 44 px (DESIGN-1b): three back at 360x740 and 390x750 would take the move strip away. */
export const BOARD_ROW_PX = LINE_ROW_MIN_PX
export interface PhoneSizes { landscape: boolean; fixedPx: number; linesOn: boolean; minRest?: number }
export function phoneBoard(w: number, h: number, opts: PhoneSizes): { board: number; rows: 0 | 1 | 3 } {
  const r8 = (x: number) => Math.max(160, Math.floor(x / 8) * 8)
  const byWidth = r8(w - BAR_PX - GAP_PX * 3)
  const rest = opts.minRest ?? 64
  if (opts.landscape) {
    const three = h - opts.fixedPx - 3 * LINE_ROW_PX - 8 >= rest
    return { board: r8(Math.min(h - 16, w * 0.5)), rows: !opts.linesOn ? 0 : three ? 3 : 1 }
  }
  for (const rows of (opts.linesOn ? [3, 1] : [0]) as (0 | 1 | 3)[]) {
    const left = h - opts.fixedPx - rows * (rows === 3 ? LINE_ROW_PX : BOARD_ROW_PX) - (rows ? 8 : 0) - rest
    if (left >= byWidth) return { board: byWidth, rows }
  }
  const rows: 0 | 1 = opts.linesOn ? 1 : 0
  return { board: Math.min(byWidth, r8(h - opts.fixedPx - rows * (BOARD_ROW_PX + 8) - rest)), rows }
}

/** SHIP-3 D: the height of each of the *rows* engine lines: the tallest, from 44 px down to 30, that leaves the graph and the move strip
 *  (*want*) as the 30 px rows leave them: both shown, one, or neither. By the verdict line's tallest (two lines of text, in *fixedPx*), so at one
 *  size and number of lines the rows keep one height from move to move and the board stays put: on a move with one line of verdict they are less
 *  than 44 px too, where 44 would do. *boardPx* counts in portrait only (beside the lines in landscape). */
export function lineRowPx(h: number, opts: PhoneSizes, boardPx: number, rows: number, want: { graph: boolean; strip: boolean }): number {
  const shown = (px: number) => {
    const r = restParts(h - opts.fixedPx - (opts.landscape ? 0 : boardPx) - rows * px - 8, want)
    return (r.graph ? 1 : 0) + (r.strip ? 2 : 0)
  }
  let px = LINE_ROW_PX
  while (px > LINE_ROW_MIN_PX && shown(px) !== shown(LINE_ROW_MIN_PX)) px--
  return px
}

/** ACC-FIX C5 (WEB.md "ACC-FIX", AF9): what the area under the verdict line (`.rest`, *restPx* tall) shows. Nothing in it is ever
 *  cut. The graph comes first: 64 px where there is room, else as tall as the room down to 44 px (the smallest touch target: it is
 *  a slider), else hidden; then the move strip (46 px, its 44 px targets) only whole, 4 px under the graph. The board, the bottom
 *  bar and the engine lines are decided before (phoneBoard: the board keeps its size, three lines where they fit): this area takes
 *  what they leave. */
export const GRAPH_PX = 64
export const GRAPH_MIN_PX = 44
export const MSTRIP_PX = 46
export function restParts(restPx: number, want: { graph: boolean; strip: boolean }): { graph: number; strip: boolean } {
  let room = Math.floor(restPx)
  const graph = want.graph && room >= GRAPH_MIN_PX ? Math.min(GRAPH_PX, room) : 0
  if (graph) room -= graph + GAP_PX
  const strip = want.strip && room >= MSTRIP_PX
  return { graph, strip }
}

/** ACC-FIX C5: the card partway is drawn only whole: its verdict line (*line*, measured) and its body's content (*need*, 0 until
 *  measured) within the room above the bottom bar (*room*, 0 until measured). A card that does not fit is drawn at its one line. */
export function partFits(wanted: CardHeight, need: number, line: number, room: number): boolean {
  if (wanted !== 'part' || need <= 0 || room <= 0) return true
  return line + need <= room
}

/** The reviewing animation (WB6 (1)): the position the board shows while the review has done *done* of *total* moves:
 *  the game played in step with the analysis, never past its end. */
export function replayPosition(done: number, plies: number): number {
  return Math.max(0, Math.min(plies, done))
}

/** Label counts per side for the summary (WB6 (2)), in the order of the move-quality list, from the run's summary. */
export function countsOf(summary: Record<string, { counts?: Record<string, number> }> | null | undefined, side: 'white' | 'black'): Record<string, number> {
  return { ...(summary?.[side]?.counts ?? {}) }
}

/** "+8", "−12", "0", or null for none (the rating change as WEB-1 rules it: rating_changes) */
export function signedChange(n: number | null | undefined): string | null {
  if (n === null || n === undefined) return null
  return n > 0 ? '+' + n : n < 0 ? '\u2212' + -n : '0'
}
