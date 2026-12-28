/** WEB-1c C1: what the phone Review reads from GameReview (its state and its actions), typed here so the layout and its tests
 *  name the same shape. GameReview builds it as an object of getters over its own state (no copy of the logic). */
import type { ExplainCard, ExplainResult, GameDetail, GameReport, MoveAnalysisInfo, ReportMoment } from '../../api'
import type { AnalysedReport, TryVerdict } from '../../report'
import type { EvalValue } from '../../board/evalBar'
import type { LineRow, LinesStatus } from '../engineLines'
import type { PlayerInfo, Side } from '../reviewModel'
import type Board from '../../Board.svelte'
import type { ComponentProps } from 'svelte'

export interface PhoneReviewView {
  readonly gameId: number
  readonly initialPly: number | null
  readonly game: GameDetail | null
  readonly report: GameReport | null
  readonly analysed: AnalysedReport | null
  readonly loadError: string | null
  readonly n: number
  readonly cur: number
  readonly names: Record<Side, string>
  readonly you: Side | null
  readonly ppl: Record<Side, PlayerInfo> | null
  readonly orientation: 'white' | 'black'
  readonly top: Side
  readonly bottom: Side
  readonly clocks: Record<Side, number | null> | null
  readonly toMove: Side
  readonly caps: unknown
  readonly byPly: Map<number, MoveAnalysisInfo>
  readonly startsWhite: boolean
  readonly barValue: EvalValue | null
  readonly board: ComponentProps<typeof Board>
  readonly engine: { rows: LineRow[]; status: LinesStatus; depth: number | null; live: boolean; ply: number }
  readonly onVar: boolean
  readonly varNode: { san: string; uci: string } | null | undefined
  readonly firstVarUci: string | null
  /** the first move tried off the game, and how deep the board is in the line (1: that first move) */
  readonly firstVarSan: string | null
  readonly varAt: number
  readonly curMove: { label: string; cls: string | null } | null
  readonly card: ExplainCard | null
  readonly cardDrawn: boolean
  readonly ex: ExplainResult | null
  readonly cardPly: number
  readonly lineActive: boolean
  readonly guessing: boolean
  readonly cardTry: ReportMoment | null
  readonly momentPlies: number[]
  readonly trying: ReportMoment | null
  readonly verdict: TryVerdict | null
  readonly reviewRun: { done: number; total: number } | null
  readonly runError: string | null
  readonly runId: number | null
  readonly meta: string[]
  readonly canReview: boolean
  readonly hasVariations: boolean
  flagOpen: boolean
  readonly menuCopy: 'copied' | 'failed' | null
  fenAt(p: number): string | null
  jump(position: number): void
  go(how: 'start' | 'back' | 'forward' | 'end'): void
  flip(): void
  leaveVariation(): void
  clearVariations(): void
  playUcis(ucis: string[]): void
  showLine(): void
  startTry(m: ReportMoment): void
  stopTry(advance?: boolean): void
  retryTry(): void
  showBest(m: ReportMoment): void
  review(): void
  tryFull(): void
  copyFen(): void
  onGuess(): void
  setWhy(sq: string[] | null): void
  back(): void
  bindBoard(b: Board | undefined): void
}
