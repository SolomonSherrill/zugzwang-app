/**
 * Typed surface over the sidecar protocol, plus the chess display constants
 * shared by screens. Display constants mirror zugzwang/config.py.
 */
import { Sidecar, type SidecarStatus } from './sidecar'
import type { JobsSnapshot } from './background/jobsModel'

export type { SidecarStatus }

export const sidecar = new Sidecar()

// ── protocol types ──────────────────────────────────────────────────────────

export type Color = 'white' | 'black'

export type GameSource = 'local' | 'imported' | 'lichess' | 'chesscom' | 'friends' | 'coach'

export interface GameEndInfo {
  result: string // '1-0' | '0-1' | '1/2-1/2' | '*'
  termination: string
  gameId: number
  /** COACH-3 D/E: a game against Spar's coach or Play's Humanlike opponent: its strength line, and the coach's moments */
  spar?: SparEnd
}

// ── COACH-3 D/E: Spar's coach and Play's Humanlike opponent (core/spar.py, spar_game.py, spar_strength.py) ──
export type Opponent = 'coach' | 'humanlike'
export type StrengthOption = 'stronger' | 'equal' | 'rating'
/** the user's level at a time control: the rating shown ("your Chess.com blitz is 1034") and Maia's (Lichess) scale */
export interface SparLevel {
  lichess: number
  shown: number | null
  approx: boolean
  source: 'chesscom' | 'lichess' | 'none'
  speed: string
  platformSpeed: string
  sentence: string
}
/** one strength option's next game: ≈shown on the user's scale, Maia's label, games played and since the last move */
export interface SparPlan {
  target: number
  label: number
  shown: number | null
  delta: number
  since: number
  games: number
  lastMove: number
}
/** who plays: Maia (its model), or Stockfish and why */
export interface SparEngine {
  engine: 'maia' | 'stockfish'
  model: string | null
  reason: string | null
}
export interface SparFocusItem {
  key: string
  title: string
  name: string
  kind: 'threat' | 'chance'
}
export interface SparGame {
  gameId: number
  playedAt: string
  result: string
  playerColor: Color
  score: number | null
  shown: number | null
  label: number
  option: StrengthOption
  engine: 'maia' | 'stockfish'
  aim: string | null
  speed: string
  moments: number
  caught: number
}
export interface SparSetup {
  level: SparLevel
  plans: Record<'stronger' | 'equal', SparPlan>
  engine: SparEngine
  focus: SparFocusItem[]
  games: SparGame[]
}
export interface SparNewGameResult extends NewGameResult {
  color: Color
  opponent: { strip: string; shown: number | null; label: number } & SparEngine
  you: SparLevel
  aims: string[]
}
/** one moment the coach set up: its move, the item, what the user did ("caught" | "missed") */
export interface SparMoment {
  ply: number
  move: string
  san: string
  item: string
  theme: string
  name: string
  label: string
  moveNumber: number | null
  what: string
  outcome: 'caught' | 'missed'
  practice?: boolean
}
export interface SparEnd {
  opponent: Opponent
  strengthLine: string
  next: { shown: number | null; label: number }
  /** the coach only: "The coach set up N moments. You caught M." and the moments */
  summary?: string
  moments?: SparMoment[]
}

export interface MoveResult {
  ok: boolean
  san?: string
  fen: string
  end: GameEndInfo | null
}

export interface NewGameResult {
  fen: string
  engineToMove: boolean
}

export interface ReadyEvent {
  ok: boolean
  error?: string
  protocol?: number
  stockfish?: string
}

export interface EngineMoveEvent {
  uci: string
  san: string
  fen: string
  end: GameEndInfo | null
  /** the engine's clock after this move, increment included, as the sidecar measured it
   *  (UI-BUILD-3 F); null in an untimed game, absent from an older sidecar */
  clockMs?: number | null
}

export interface MoveAnalysisInfo {
  ply: number
  playedUci: string
  // null when no best move was established — not the same as "the played move
  // was best". Every consumer must handle it; the type is what enforces that.
  bestUci: string | null
  pvUci: string
  scoreBeforeCp: number | null
  scoreBeforeMate: number | null
  scoreAfterCp: number | null
  scoreAfterMate: number | null
  classification: string
  // The book probe: the move is in the book in use. Not the label: past the game's book
  // prefix (BOOK-PREFIX) a move the book holds is not labelled book.
  isBook: boolean
  lines: EngineLine[]
}

// ── move explanations ──────────────────────────────────────────────────────
//
// The rule layer emits structured findings and renders them to sentences; both
// cross the wire because the sentences are what the screen shows and the findings
// are what makes a sentence checkable against the position. Nothing here is
// generated text — see `zugzwang/core/explain_text.py`.

export interface FindingPiece {
  piece: 'P' | 'N' | 'B' | 'R' | 'Q' | 'K'
  square: string
  color: Color
}

export interface FindingMove {
  uci: string
  san: string
}

export interface Finding {
  kind: string
  // "played" | "best" — which move the finding is about. Not which move the
  // *sentence* names: `missed_material` is about the played move and its sentence
  // names the best one.
  subject: string
  basis: string
  pieces: FindingPiece[]
  moves: Record<string, FindingMove>
  material: number | null
  mateIn: number | null
  pattern: string | null
  ruleVersion: number
}

// Layer 5 (ANALYSIS_ARCHITECTURE.md §2): the two kinds of text are different types,
// so a description can never be handed to the component that shows claims. A claim
// says what a move did and passed a proof (the rules, or gate P on a forcing engine
// line); a description is a board fact about the two branches, with no causation.
export type ClaimText = string & { readonly __brand: 'ClaimText' }
export type DescriptionText = string & { readonly __brand: 'DescriptionText' }

export interface ExplainClaim {
  type: 'claim'
  source: 'rules' | 'engine_line' | 'only_move'
  text: ClaimText
  line?: string[]
}

export interface ExplainDescription {
  type: 'description'
  descriptor: string
  text: DescriptionText
}

/** EXPLAIN-1: a mark the board draws for the card, with the finding's field it comes from (core/card.py); BOARD-2: the
 *  board it is true on (`position`, `step`: the card line's moves played from that root). */
type MarkWhere = { position?: 'before' | 'after'; step?: number }
export type CardMark =
  | ({ kind: 'arrow'; from: string; to: string; color: 'green' | 'red' | 'yellow'; dashed: boolean; field: string } & MarkWhere)
  | ({ kind: 'square'; sq: string; color: 'red'; field: string; piece?: string; pieceColor?: 'white' | 'black' } & MarkWhere)

/** EXPLAIN-2 D: what a card sentence rests on ("Why?"), grouped by source type; only what the sentence already used. */
export interface CardWhyItem {
  text: string
  /** squares the item is about, drawn on the board while "Why?" is open */
  squares?: string[]
  /** the card's own line: a click plays it into the move list, as the card's button does */
  line?: boolean
}
export interface CardWhy {
  certainty: string
  groups: { type: 'board' | 'engine' | 'game' | 'inference'; items: CardWhyItem[] }[]
}

export interface ExplainCard {
  source: 'rules' | 'engine_line' | 'only_move' | 'avoids_mate' | 'good_mates' | 'good_wins' | 'good_traps' | 'good_parries' | 'good_setup'
  sentence: string
  /** what the played move got, from its own stored line; null where nothing is proven */
  grey: string | null
  marks: CardMark[]
  /** BOARD-2: the line its button plays into the move list as a variation, from `startFen`: rooted `before` the move (a
   *  better move's line, or a one-move "Show <SAN>") or `after` it (the opponent's); null where there is none */
  line: { root: 'before' | 'after'; startFen: string; ucis: string[]; sans: string[]; depth: number | null; label: string } | null
  /** the position before the move */
  fen: string
  /** EXPLAIN-2 D: the sentence's evidence trail (absent from an older sidecar) */
  why?: CardWhy | null
}

export interface ExplainResult {
  ply: number
  card?: ExplainCard | null
  findings: Finding[]
  sentences: string[]
  claims?: ExplainClaim[]
  descriptions?: ExplainDescription[]
  bestSan?: string | null
  // false when the game has no analysis run, or the run has no row for this ply.
  // Distinct from an empty `sentences` on an analysed ply, which means the rules
  // had nothing provable to say — the common and correct outcome.
  analysed: boolean
  ruleVersion?: number
  /** EXPLAIN-3 D: the plan line of the engine's top line from the position after this move, for Review's engine panel;
   *  only while the sidecar's POS_PLANS is on (null or absent otherwise) */
  plan?: import('./review/cardModel').CardPlan | null
}

export type GameSpeed = 'bullet' | 'blitz' | 'rapid' | 'classical'

export interface GameSummary {
  id: number
  playedAt: string
  /** null = the user's side could not be attributed (FIXPLAN O5) — never guessed. */
  playerColor: Color | null
  skillLevel: number
  /** Which level→Elo ladder `skillLevel` was chosen on; null = before it was
   *  recorded, so the number can't be compared with a current one. */
  ladderVersion: number | null
  result: string
  termination: string
  moveCount: number
  openingEco: string | null
  openingName: string | null
  source: GameSource
  /** The platform's own game id (chess.com numeric, Lichess 8 characters); null for local games. */
  externalId: string | null
  speed: GameSpeed | null
  rated: boolean | null
  white: string | null
  black: string | null
  whiteElo: number | null
  blackElo: number | null
  /** FRIENDS-2 (R1-R3): a friend game's ratings at its start, apart from whiteElo/blackElo; "≈" when
   *  estimated; null when neither is known */
  startRatings?: { white: { rating: number; estimated: boolean } | null; black: { rating: number; estimated: boolean } | null } | null
  whiteAccuracy: number | null
  blackAccuracy: number | null
  analyzed: boolean
}

/** One game in an imported PGN that did not come through cleanly. */
export interface ImportIssue {
  /** 1-based position in the file, so the user can find it again. */
  index: number
  /** From the headers only — "Magnus vs Hikaru, 2026.01.01". */
  label: string
  reason: string
  /** True = stored anyway, but truncated at the point parsing stopped. That is
   *  the case worth showing: it used to be counted as a plain success. */
  imported: boolean
}

export interface ImportResult {
  gameId: number
  gameIds: number[]
  count: number
  issues: ImportIssue[]
}

export interface PlyInfo {
  san: string
  uci: string
  fen: string
  check: boolean
  opening: { eco: string; name: string } | null
}

export interface GameAnalysis {
  /** the run shown (RUNS-DEPTH: the deepest complete run unless another was asked for) */
  runId: number
  depth: number
  whiteAccuracy: number | null
  blackAccuracy: number | null
  summary: Record<string, { counts: Record<string, number>; accuracy: number | null }>
  moves: MoveAnalysisInfo[]
}

/** One moment in the game report: a move that swung the game by at least 20 points
 *  of win probability on both stored searches. `before`/`after`/bands are from
 *  the report's point of view (`basis.pov`: the user, else White). */
export interface ReportMoment {
  ply: number
  side: 'white' | 'black'
  yours: boolean | null
  san: string | null
  bestSan: string | null
  label: string
  classification: string
  swing: number
  before: number
  after: number
  bandBefore: Band
  bandAfter: Band
  /** What the Review callout shows for this move (AUDIT-2): the engine-line claim where
   *  there is one, else the rule sentences. */
  sentences: string[]
  /** The callout's descriptions for this move, shown under their own heading. */
  descriptions?: string[]
  /** Seconds spent on the move, from [%clk]; null with no clocks, or when the clock
   *  rose (time added mid-game) so the time spent is unknown. */
  spent: number | null
  /** Clock left after the move, seconds. */
  clockLeft: number | null
  /** The stored best move, for judging a Try with no engine. */
  bestUci: string | null
  /** The stored best beats the stored second-best by the `great` gap: the only
   *  moments a Try is offered on when no engine is available. */
  unique: boolean
  /** GR2-6: on an opponent's card, the user's reply — "You answered X, the engine's move."
   *  or, where the reply is labelled an error, "You played X; the engine's move was Y." */
  reply?: string | null
  /** GR2-7: under a callout that names only a pawn on a swing of 0.30 or more. */
  qualifier?: string | null
}

/** `move_judged` — the live verdict on a Try (core/retry.py: errs toward accepting). */
export interface MoveJudgedEvent {
  token: number
  fen?: string
  error?: string
  accepted?: boolean
  loss?: number
  uci?: string
  san?: string
  bestUci?: string
  bestSan?: string
}

export type Band = 'winning' | 'better' | 'balanced' | 'worse' | 'losing'

/** Where the game left the book (core/game_report.opening_exit). Only `deviated`
 *  means anyone left anything; the others mean the book had nothing more to say. */
export interface ReportOpening {
  case: 'deviated' | 'no_book_move' | 'book_ended' | 'all_book'
  /** Ply of the first non-book move; null when every move was book. */
  ply: number | null
  side: 'white' | 'black' | null
  yours?: boolean | null
  label: string | null
  bookSans: string[]
  band?: Band | null
}

/** `rpc_game_report` — see core/game_report.py and GAME_REPORT.md. An unanalysed
 *  game still carries the opening line: it needs the book, not the engine. */
/** "Found it" (GR2-8): W1 brilliant, W2s a hard only move every stored alternative to which
 *  is 20 points worse, W4c a combination the user carried out after the opponent's error. */
export interface ReportFound {
  ply: number
  kind: 'brilliant' | 'only_move' | 'combination'
  side: 'white' | 'black'
  classification: string
  san: string | null
  label: string
  sentence: string
  /** combination: the opponent's move the engine proved the line after. */
  afterPly?: number
  linePlies?: number
  ownMoves?: number
}

/** COACH-1 C: a moment behind a focus item (core/coach.py build_overview) */
export interface CoachRow {
  gameId: number
  ply: number
  date: string
  opponent: string | null
  /** the user's move, numbered: "21... Nd5" */
  move: string
  theme: string
  kind: 'chance' | 'threat'
  outcome: 'caught' | 'missed'
  key: string
}
/** One Focus item (COACH-2 ruling CF1: what cost the user most in the window, its place held in the bootstrap) */
export interface CoachFocusItem {
  key: string
  kind: 'chance' | 'threat'
  theme: string
  /** "Knight forks against you", "Your own discovered attacks" */
  title: string
  name: string
  /** its missed moments, of all its moments, in the window: "Missed X of Y" */
  missed: number
  total: number
  /** the sum of the win probability lost on its missed moments in the window */
  cost?: number
  /** the share of bootstrap resamples it stayed in the top three in */
  held?: number
  recentCaught: number
  recentTotal: number
  rows: CoachRow[]
  rowCount: number
}
export type CoachOverview =
  | { status: 'building' }
  | {
      status: 'ready'
      games: number
      /** the analysed games in Focus's window (the last windowDays days) */
      windowGames?: number
      windowStart?: string
      windowDays?: number
      pending: number
      moments: number
      focus: CoachFocusItem[]
      behind: CoachRow[]
    }
/** COACH-2 C: the Coach page's Practice panel and the sidebar's due count (sidecar practice_status) */
export interface PracticeStatus {
  due: number
  reviews: number
  new: number
  find: number
  threat: number
  minutes: number
  /** share right first time over the last 7 days, null with no attempt */
  rightWeek: number | null
  weekAttempts: number
  learned: number
  items: number
  next: string | null
  nextText: string | null
  probes: boolean
  newPerDay: number
}
/** COACH-2 C: one position to answer; no theme before the answer (ruling 6) */
export interface PracticeItem {
  id: number
  kind: 'find' | 'threat'
  source: 'game' | 'probe'
  fen: string
  side: 'white' | 'black'
  hintSquare: string | null
  gameId: number | null
  ply: number | null
  date: string | null
  opponent: string | null
  /** the user's move in the game, numbered */
  played: string | null
  /** the opponent's move before the position, numbered */
  oppMove: string | null
  puzzleRating: number | null
}
/** COACH-2 C: what an item shows once answered */
export interface PracticeReveal {
  verdict: 'right' | 'notQuite'
  sentence: string
  theme: string
  focus: boolean
  comesBack: string
  due: string
  dueText: string
  answerUci: string
  line: string[]
  revealed: boolean
}
/** COACH-1 C: one line of the report's "Your patterns in this game" */
export interface ReportPattern {
  ply: number
  kind: 'chance' | 'threat'
  outcome: 'caught' | 'missed'
  theme: string
  name: string
  focus: boolean
  sentence: string
  /** "You had missed this 6 of the last 9 times." — focus themes only (ruling 5) */
  history: string | null
  move: string
  /** COACH-2 C (ruling 5): a missed moment Practice holds ("Added to Practice") */
  practice?: boolean
}

/** COACH-3 D: what the coach set up in a Spar game, as the report marks it ("Set up by the coach") */
export interface ReportSpar {
  summary: string
  moments: (SparMoment & { replyPly: number })[]
}

export type GameReport =
  | { analysed: false; opening: ReportOpening | null; lines: string[]; spar?: ReportSpar | null }
  | {
      analysed: true
      spar?: ReportSpar | null
      /** COACH-1 C: null until the coach has read this game */
      patterns?: { items: ReportPattern[] } | null
      basis: {
        depth: number
        analysedPlies: number
        gamePlies: number
        complete: boolean
        pov: 'white' | 'black'
        /** PGN TimeControl, e.g. "600" or "180+2"; null when the game has no clocks. */
        timeControl: string | null
      }
      /** White's win probability per position, 0 = start; null where unscored. */
      series: (number | null)[]
      moments: { total: number; shown: ReportMoment[]; groups: number[][] }
      /** byPiece (GR2-2): byPly is the loser's move into the decided position that dropped a
       *  piece by its own callout, not a moment by the swing. */
      decided: {
        position: number
        side: 'white' | 'black'
        byPly: number | null
        byPiece?: boolean
        /** R5: the piece the deciding move dropped, by its callout; null to leave it unsaid. */
        piece?: string | null
        moveNumber?: number
      } | null
      ending: { loser: 'white' | 'black'; loserWp: number; termination: string } | null
      /** `peakMove` (lead_lost) and `fromMove` (saved, E1) are read by the headline. */
      fortune: {
        kind: 'lead_lost' | 'saved'; from: number; to: number; byPly: number | null
        peakMove?: number; fromMove?: number; endedBeforeGame?: boolean
      }[]
      lowClock: { ply: number; position: number; threshold: number; momentsAfter: number } | null
      opening: ReportOpening | null
      /** A decided game with no moment: where the loser's standing fell furthest. */
      slide: {
        from: number
        to: number
        side: 'white' | 'black'
        fromWp: number
        toWp: number
        /** 'game': no moment anywhere, said as the game's story. 'stretch': moments
         *  elsewhere, so it is said of this stretch only. */
        scope: 'game' | 'stretch'
      } | null
      /** A window that was computed but held a moment, so no slide was said. */
      slideGated: { from: number; to: number; blockedBy: number[] } | null
      /** GR2-3: the slide not shown because the loser climbed back to 40 % or more after it. */
      slideReversed?: { from: number; to: number } | null
      /** GR2-8 (R4): the game's one "found it" moment of the user's, or null. */
      found?: ReportFound | null
      /** R5 (GR2-12, -13): two sentences at most, every clause read off a field
       *  (core/game_report.headline). Shown first. */
      headline?: string[]
      /** R5: the lines shown after the cards (opening, clock). The per-game pattern line
       *  left the report when the Insights patterns card shipped (R6-5). */
      context?: string[]
      /** R5: the user's moves from the decided position to the end, and the errors among them. */
      conversion?: { moves: number; errors: number } | null
      /** The story lines as they were before R5; not rendered (headline and context are). */
      lines: string[]
    }

/** `rpc_home_summary` (core/home_summary.py). */
export interface HomeRating {
  platform: string
  speed: 'bullet' | 'blitz' | 'rapid' | 'classical' | 'daily' | 'puzzles'
  rating: number
  /** latest minus the last rating before the 30-day window; null when there is none */
  change: number | null
  games: number
  lastPlayed: string
  newPeak?: boolean
  series: { t: string; rating: number }[]
}
export interface HomeRecent {
  id: number
  playedAt: string
  playerColor: Color | null
  outcome: 'win' | 'loss' | 'draw' | null
  result: string
  termination: string
  source: GameSource
  opponent: string | null
  openingEco: string | null
  openingName: string | null
  timeControl: string | null
  accuracy: number | null
  opponentAccuracy: number | null
}
export interface HomeSummary {
  games: number
  analysed: number
  avgAccuracy: number | null
  winRate: number | null
  ratings: HomeRating[]
  puzzles: HomeRating | null
  recent: HomeRecent[]
}

/** `rpc_review_extras` (core/review_extras.py). */
export interface ReviewExtras {
  analysed: boolean
  depth: number | null
  plies: number
  /** the first ply of each phase by core/divider.py; null when the game never reached it */
  phases: { middlegame: number | null; endgame: number | null }
  clock: {
    timeControl: string | null
    base: number | null
    increment: number | null
    /** clock left after each ply, seconds */
    clocks: (number | null)[]
    /** seconds spent on each ply; null where unknown */
    spent: (number | null)[]
  }
  accuracyByPhase: Record<'white' | 'black', Record<'opening' | 'middlegame' | 'endgame', number | null>> | null
  errors: { ply: number; side: 'white' | 'black'; classification: string; kind: 'tactical' | null }[]
  errorCounts: Record<'white' | 'black', { tactical: number; errors: number }> | null
}

export interface GameDetail
  extends Omit<GameSummary, 'whiteAccuracy' | 'blackAccuracy' | 'analyzed' | 'white' | 'black'> {
  startFen: string
  plies: PlyInfo[]
  white: string
  black: string
  analysis: GameAnalysis | null
  /** every complete run of the game, deepest first (RUNS-DEPTH); `standard` is the depth-14
   *  run every aggregate reads */
  runs: RunInfo[]
}

export interface RunInfo {
  id: number
  depth: number
  engine: string
  completedAt: string
  standard: boolean
}

export interface AnalysisPlyEvent {
  gameId: number
  ply: number
  total: number
  analysis: MoveAnalysisInfo | null
  /** the run's depth (ruling CB1: every analysis event names its run); null when the sidecar has no job record */
  depth?: number | null
  runId?: number
}

export interface AnalysisDoneEvent {
  gameId: number
  summary: GameAnalysis['summary']
  whiteAccuracy: number | null
  blackAccuracy: number | null
}

export interface EngineLine {
  /** score from the side-to-move's perspective */
  cp: number | null
  mate: number | null
  uci: string[]
  san: string[]
}

export interface FenAnalyzedEvent {
  fen: string
  bestUci: string | null
  cp: number | null
  mate: number | null
  lines: EngineLine[]
  /** the live search's depth (config.ANALYSIS_DEPTH); absent from an older sidecar */
  depth?: number
}

/** ANALYSIS-1: one explorer row (a move from the position with its results). */
export interface ExplorerRow {
  uci: string
  san: string
  games: number
  white: number
  draws: number
  black: number
}
export type ExplorerSource = 'elite' | 'level' | 'games'
/** ANALYSIS-1 ruling 5: where "Your level" draws from. */
export interface ExplorerPlacement {
  speed: GameSpeed
  mostPlayed: GameSpeed
  speeds: GameSpeed[]
  band: number
  bands: number[]
  lichessRating: number | null
  belowFloor: boolean
  origin: 'lichess' | 'chesscom' | 'chosen' | 'none'
  source: string
  label: string
  files: string[]
}
export interface ExplorerResult {
  source: ExplorerSource
  rows: ExplorerRow[]
  total: number
  white: number
  draws: number
  black: number
  /** files not downloaded yet: no rows until they are */
  missing?: string[]
  /** Your games while they are being indexed */
  pending?: boolean
  error?: string | null
  /** Your games: how many of them you had White in */
  asWhite?: number
  placement?: ExplorerPlacement
}
export interface ExplorerFileInfo {
  id: string
  kind: 'elite' | 'level'
  band: number | null
  speed: GameSpeed | null
  bytes: number
  installed: boolean
}
export interface ExplorerStatus {
  files: ExplorerFileInfo[]
  release: string | null
  sources: Record<string, string>
  placement: ExplorerPlacement
  job: { ids: string[]; done: number; total: number } | null
  last: { ok: boolean; message?: string; ids?: string[] } | null
  gamesReady: boolean
}
/** ANALYSIS-1 C (ruling 3): the analysis board's live lines, one event per completed depth */
/** ANALYSIS-2 C: a line's labels (dragged moves in Review, moves in Analysis), by the game's classifier at depth 14; a
 *  move whose brilliant check is still running is `checking` (its ladder label until then) */
export interface MoveLabel {
  index: number
  label: string
  checking: boolean
}
export interface MoveLabelsEvent {
  key: string
  labels: MoveLabel[]
  done: boolean
  error?: string
}

export interface AnalysisLiveEvent {
  fen: string
  depth: number
  final: boolean
  lines: EngineLine[]
  bestUci: string | null
  cp: number | null
  mate: number | null
  error?: string
}

export type ProbedMove =
  | { legal: false }
  | { legal: true; fen: string; san: string; check: boolean; gameOver: boolean }

// ── the Games screen (UI-BUILD-3 E) ─────────────────────────────────────────

export type GamesSpeed = 'bullet' | 'blitz' | 'rapid' | 'classical' | 'daily'
export type GamesSort = 'recent' | 'oldest' | 'accuracy_low' | 'accuracy_high' | 'opening'

export interface GamesPageParams {
  search?: string
  result?: 'all' | 'win' | 'draw' | 'loss'
  color?: 'all' | Color
  speeds?: GamesSpeed[]
  source?: 'all' | GameSource
  rated?: 'all' | 'rated' | 'casual'
  analysis?: 'all' | 'analyzed' | 'unanalyzed'
  opening?: string
  /** ISO instants: since inclusive, until exclusive */
  since?: string
  until?: string
  sort?: GamesSort
  offset?: number
  limit?: number
}

/** One listed game: list_games's fields plus what the Games screen shows. */
export interface GamesItem extends GameSummary {
  speedBucket: GamesSpeed | null
  /** the PGN's TimeControl ("180+2", "1/86400"); null for none, "-" or "?" */
  timeControl: string | null
  /** the user's result; null when unfinished or the side is unknown */
  outcome: 'win' | 'loss' | 'draw' | null
}

export interface GamesMonth {
  /** "2026-11", local calendar month */
  month: string
  games: number
  won: number
  lost: number
  drawn: number
}

export interface GamesPage {
  games: GamesItem[]
  /** games the filters keep */
  total: number
  /** every stored game */
  all: number
  offset: number
  /** each month's record over every game the filters keep, newest first */
  months: GamesMonth[]
}

// ── platform sync ────────────────────────────────────────────────────────────

export interface SyncSourceCounts {
  synced: number
  /** Everything the bulk action would queue: unanalysed + belowDepth. */
  pending: number
  /** Games with no analysis run at all. */
  unanalysed: number
  /** Games analysed below `depth`, which the bulk action re-analyses (W15). */
  belowDepth: number
  /** The depth the counts were taken against — the one selected in Settings. */
  depth: number
  /** Games the engine crashed on in repeated runs; no longer queued (VAL-DEATH-2). */
  needsAttention: number
}

export interface SyncStatus {
  syncing: boolean
  /** the current or last sync run's id; every sync_ event carries it (COACH-2 D, ruling CB2) */
  run?: number
  lichess: SyncSourceCounts
  chesscom: SyncSourceCounts
}

export interface SyncProgressEvent {
  phase: 'fetching' | 'analyzing'
  source?: GameSource
  done: number
  total: number
}

export interface SyncDoneEvent {
  source: GameSource
  new: number
  analyzed: number
}

export interface SyncErrorEvent {
  source: GameSource
  message: string
}

/** A game skipped or not analysed during a sync; the run carries on. */
export interface SyncWarningEvent {
  source: GameSource
  message: string
}

// ── insights ─────────────────────────────────────────────────────────────────

export type InsightsColor = 'all' | 'white' | 'black'
export type InsightsSpeed = 'bullet' | 'blitz' | 'rapid' | 'classical'
export type InsightsRated = 'all' | 'rated' | 'casual'

export interface InsightsOverview {
  total: number
  analyzed: number
  pending: number
  /** Games left out by the source rule — those played here against Stockfish.
   *  Zero when they are being included. */
  excluded: number
}

export interface InsightsOpening {
  eco: string
  name: string
  games: number
  accuracy: number
  win: number
  draw: number
  loss: number
  winRate: number
}

export interface InsightsTrendPoint {
  gameId: number
  date: string
  accuracy: number
  opening: string
  result: string
  color: Color
  outcome: 'win' | 'draw' | 'loss' | 'unknown'
}

export interface InsightsMoveAccuracyPoint {
  move: number
  accuracy: number
  samples: number
  /** True for the final bucket, which is every move from `move` onward. */
  cumulative: boolean
}

export interface InsightsMoveAccuracy {
  all: InsightsMoveAccuracyPoint[]
  white: InsightsMoveAccuracyPoint[]
  black: InsightsMoveAccuracyPoint[]
}

export interface InsightsCastlingRow {
  side: 'kingside' | 'queenside' | 'none'
  label: string
  win: number
  draw: number
  loss: number
  total: number
  winRate: number
}

export interface InsightsSummary {
  avgAccuracy: number | null
  gamesAnalyzed: number
  winRate: number
  totalGames: number
}

export interface InsightsQualityItem {
  key: string
  glyph: string
  color: string
  count: number
  pct: number
}

export interface InsightsQualityColumn {
  total: number
  items: InsightsQualityItem[]
}

export interface InsightsWdl {
  win: number
  draw: number
  loss: number
  total: number
  winRate: number
}

export interface InsightsResults {
  overall: InsightsWdl
  white: InsightsWdl
  black: InsightsWdl
}

export interface InsightsTerminationItem {
  label: string
  count: number
  pct: number
}

export interface InsightsTerminations {
  win: InsightsTerminationItem[]
  loss: InsightsTerminationItem[]
}

export interface InsightsTimeCell {
  label: string
  games: number
  winRate: number
  accuracy: number | null
}

export interface InsightsByTime {
  dayOfWeek: InsightsTimeCell[]
  timeOfDay: InsightsTimeCell[]
}

export interface InsightsPhase {
  phase: string
  total: number
  items: InsightsQualityItem[]
}

/** The single phase claim the screen is allowed to make, or null when the data
 *  cannot separate any phase from the next — see `_phase_verdict`. Null is the
 *  normal case for a small history and must be rendered as "can't tell yet",
 *  never as "no weakness". */
export interface InsightsPhaseVerdict {
  phase: string
  comparedTo: string
  rate: number
  comparedRate: number
  total: number
  comparedTotal: number
}

/** R6 (PATTERNS.md §6a): one ply behind a pattern sentence, which opens Review there. */
export interface InsightsPatternItem {
  gameId: number
  ply: number
  move: string | null
  label: string | null
  date: string
  opponent: string | null
}

/** A sentence of the patterns card. Only sentences that pass (a game-clustered interval
 *  excluding 1.0 in the measured direction, and Benjamini–Hochberg) are sent. */
export interface InsightsPatternSentence {
  key: 'punish' | 'decided'
  text: string
  link: { label: string; count: number; items: InsightsPatternItem[] }
}

export interface InsightsPatterns {
  /** Games under the filters with stored pattern facts — what the card covers. */
  covered: number
  /** Analysed games under the filters. */
  analysed: number
  sentences: InsightsPatternSentence[]
  /** Every sentence tested, shown or not, with its figures (for the record, not shown). */
  tested: {
    key: string; shown: boolean; rr: number; lo: number; hi: number; p: number
    nx: number; yx: number; no: number; yo: number; games: number
  }[]
}

/** The sidecar's answer when a newer insights request overtook this one before
 *  it ran. No data is built; the caller should keep what it has and wait for the
 *  newer reply. Every field but `superseded` is absent. */
export interface InsightsSuperseded {
  superseded: true
}

export interface InsightsResult {
  superseded?: false
  overview: InsightsOverview
  ready: boolean
  summary: InsightsSummary
  openings: InsightsOpening[]
  trend: InsightsTrendPoint[]
  move_quality: {
    white: InsightsQualityColumn
    black: InsightsQualityColumn
  }
  move_accuracy: InsightsMoveAccuracy
  results: InsightsResults
  terminations: InsightsTerminations
  by_time: InsightsByTime
  phase_quality: InsightsPhase[]
  phase_verdict: InsightsPhaseVerdict | null
  castling: InsightsCastlingRow[]
  /** R6: patterns across games, from stored per-run facts. */
  patterns: InsightsPatterns
}

// ── insights, redesigned (UI-BUILD-2 C; core/insights_v2.py) ─────────────────

export type InsightsSpeedV2 = InsightsSpeed | 'daily'
export type QualityClassV2 =
  | 'brilliant' | 'great' | 'best' | 'excellent' | 'good' | 'inaccuracy' | 'mistake' | 'miss' | 'blunder'
export interface QualityShares {
  moves: number
  counts: Record<QualityClassV2, number>
  pct: Record<QualityClassV2, number | null>
}
export interface InsightsMonth {
  month: string
  games: number
  analysed: number
  accuracy: number | null
  winRate: number | null
  blundersPerGame: number | null
}
export interface InsightsOpeningFamily {
  name: string
  eco: string | null
  games: number
  won: number | null
  drawn: number | null
  lost: number | null
  score: number | null
  accuracy: number | null
}
export interface InsightsEnd {
  games: number
  pct: number | null
  mate: number | null
  resigned: number | null
  time: number | null
  other: number | null
}
export interface InsightsV2 {
  view: 'v2'
  overview: { total: number; analyzed: number; pending: number; excluded: number }
  ready: boolean
  summary: { accuracy: number | null; winRate: number | null; games: number; analysed: number; blundersPerGame: number | null }
  monthly: InsightsMonth[]
  daily: { day: string; games: number; accuracy: number | null }[]
  heat: {
    cells: { day: number; block: number; games: number; accuracy: number | null }[]
    hours: string[]
    days: string[]
    minGames: number
    best: { day: number; block: number; games: number; accuracy: number; dayName: string; hours: string } | null
  }
  openings: { white: InsightsOpeningFamily[]; black: InsightsOpeningFamily[] }
  ends: { win: InsightsEnd; draw: InsightsEnd; loss: InsightsEnd }
  moveQuality: { you: QualityShares; opponents: QualityShares }
  byPhase: {
    phases: {
      phase: 'opening' | 'middlegame' | 'endgame'
      games: number
      accuracy: { you: number | null; opponents: number | null }
      quality: { you: QualityShares; opponents: QualityShares }
    }[]
  }
  castling: { side: string; label: string; games: number; share: number | null; winRate: number | null }[]
  patterns: InsightsPatterns
}

// ── puzzles ──────────────────────────────────────────────────────────────────

export interface PuzzleStatus {
  imported: boolean
  count: number
  importing: boolean
  /** the current or last import's id; its events carry it (COACH-2 D: an announced end is never revived) */
  importRun?: number
  /** what is importing: a download from Lichess or a file (FIX-B6 B); null when idle */
  importKind?: 'lichess' | 'file' | null
  /** where the copy you have came from, its file's date (Lichess's Last-Modified), when imported */
  source?: 'lichess' | 'file' | null
  sourceDate?: string | null
  importedAt?: string | null
  rating: number
  rd: number
  csvPath: string
  csvExists: boolean
}

/** `puzzle_check_update`: what Lichess serves now, and whether it is not the copy you have. */
export interface PuzzleUpdateInfo {
  date: string | null
  bytes: number | null
  newer: boolean
}

/** `puzzle_import_progress`: bytes of the file read (compressed, for a download) and rows imported. */
export interface PuzzleImportProgress {
  kind: 'lichess' | 'file'
  bytes: number
  totalBytes: number | null
  imported: number
}

export interface PuzzleRecord {
  id: string
  fen: string
  movesUci: string[]
  rating: number
  ratingDeviation: number
  themes: string
  /** Every move that mates in place of the final solution move, computed by the
   *  sidecar at fetch time. Empty unless the intended last move is itself mate.
   *  Optional so a reply from an older sidecar still type-checks. */
  finalMates?: string[]
}

export interface PuzzleMode {
  mode: 'rated' | 'theme' | 'rush' | 'survival'
  themes: string[]
  rushSeconds: number
  ratingRange: number
}

/** One row of the Puzzles lobby's recent sessions (`rpc_puzzle_summary`, core/puzzle_summary.py). */
export interface PuzzleSessionRow {
  /** null for an inferred session (attempts with no stored session, grouped by time) */
  id: number | null
  startedAt: string
  mode: 'rated' | 'theme' | 'rush' | 'survival' | string
  timeLimit: number | null
  tried: number
  /** solved without a miss */
  solved: number
  /** Rush and Survival: the session's score */
  score: number | null
  /** rated: last rating after minus first rating before */
  ratingChange: number | null
  /** Rush and Survival: equals that board's best */
  best: boolean
  inferred: boolean
}

/** `rpc_puzzle_summary`: the Puzzles lobby's figures. */
export interface PuzzleSummary {
  /** Home's puzzle row; null before any attempt in the last 30 days */
  rating: HomeRating | null
  tries: number
  solved: number
  /** best finished Rush score per length in seconds ("180", "300") */
  rushBest: Record<string, number | null>
  survivalBest: number | null
  sessions: PuzzleSessionRow[]
  sessionGapMin: number
}

export interface LeaderboardResult {
  entries: { score: number; date: string }[]
  newRank: number
}

// ── opening trainer ──────────────────────────────────────────────────────────

/** OPEN-3: an approved opening description (sidecar `opening_descriptions`): the text, its credit ("From Wikipedia" or
 *  "Adapted from Wikipedia" when the owner edited it) and the link to the article's revision it came from. */
export interface OpeningDescription {
  family: string
  text: string
  /** "From Wikipedia" / "Adapted from Wikipedia"; a borrowed text names its article: "From Wikipedia's article on the
   *  Danish Gambit" (OPEN-5) */
  credit: string
  adapted: boolean
  url: string
  title: string
  licence: string
  licenceUrl: string
  /** OPEN-5: the approved short text, or the article's lead paragraph (reviewed on its own, then shown in its place) */
  what?: 'short' | 'paragraph'
  /** OPEN-5: a family without an article of its own: its parent's paragraph, or a section of a broader article */
  borrowed?: 'parent' | 'section' | null
  /** OPEN-6 C: an Explore card's text: from the second sentence when the first only restates the name and the moves */
  card?: string
}

export interface TrainerFamilySummary {
  name: string
  ecoLo: string
  ecoHi: string
  firstMove: 'e4' | 'd4' | 'other'
  popularity: number
  lineCount: number
  threshold: number
  available: boolean
  sampleMoves: string
  /** the moves 90 % of the family's curated lines share, in order; '' when they share none (UI-BUILD-3 B2) */
  sharedMoves: string
  drilled: number
  mastered: number
  /** OPEN-2: lines (a line and colour each) by the schedule's shown state; absent from an older sidecar */
  due?: number
  learned?: number
  learning?: number
  /** TRAINER-2: the colour the lobby shows the opening in, its distinct extended lines (null until the lines' index
   *  has counted them) and, for an opening with schedule rows, its progress in that colour */
  color?: Color
  distinctLines?: number | null
  progress?: TrainerProgress | null
}

/** TRAINER-2 C (DESIGN.md "TRAINER-2", the coverage rule): an opening's progress in one colour. */
export interface TrainerProgress {
  lines: number
  learned: number
  learning: number
  due: number
  /** the share of games at the user's level (else elite) whose opponent moves stay inside the learned lines */
  covered: number
  /** what the lines still being learned would add */
  coveredLearning: number
}

/** TRAINER-2 B: a move of an extended line. */
export interface TrainerMoveShare {
  uci: string
  san: string
  share: number
  games?: number
  checked?: boolean
}
export interface TrainerStep {
  uci: string
  san: string
  side: 'you' | 'opp'
  /** "name": the name's own moves; "line": past the name */
  part: 'name' | 'line'
  source: 'name' | 'elite' | 'level' | 'strong' | 'engine' | 'choice'
  /** the move's share: the user's among strong players (elite), the opponent's at the user's level */
  share?: number | null
  /** the user's other good moves (elite games, engine-checked) */
  alts?: TrainerMoveShare[]
  /** the most played move the engine check passed over */
  replaced?: { uci: string; san: string }
  /** the opponent's other replies at the user's level, and the strong players' main reply */
  others?: TrainerMoveShare[]
  strong?: TrainerMoveShare | null
  /** true: the line plays the most common reply at the user's level and the engine judges it a mistake (depth 14);
   *  false: it is not a mistake, or the line plays another reply here; null: not judged yet, or no level data here */
  mistake?: boolean | null
}

/** OPEN-2 (DESIGN.md "OPEN-2"): one line and colour's place on the review schedule, as the sidecar reads it today. */
export type TrainerState = 'new' | 'learning' | 'due' | 'learned'
export interface TrainerSchedule {
  state: TrainerState
  /** YYYY-MM-DD; null when new */
  dueOn: string | null
  intervalDays: number | null
  /** days from today to the due date (0 or less: due); null when new */
  dueInDays: number | null
}
export type TrainerLineSchedule = { white: TrainerSchedule; black: TrainerSchedule }

/** A line due for review (Review's queue, oldest due first). */
export interface TrainerDueItem {
  family: string
  eco: string
  name: string
  color: Color
  fen: string
  uci: string[]
  dueOn: string
  state: 'due'
  intervalDays: number
  lastRunAt: string | null
}

export type TrainerMode = 'learn' | 'test' | 'review'

export interface TrainerLineRecord {
  attempts: number
  completions: number
  distinctLines: number
  bestAccuracy: number | null
  mastered: boolean
}

export interface TrainerLineProgress {
  distinctLines: number
  bestAccuracy: number | null
  mastered: boolean
  /** ruling 18: the record per colour (UI-BUILD-2 E3) */
  byColor?: { white: TrainerLineRecord; black: TrainerLineRecord }
}

export interface TrainerLine {
  eco: string
  name: string
  fen: string
  pgn: string
  uci: string[]
  coverage: { white: boolean; black: boolean }
  progress: TrainerLineProgress
  /** OPEN-2: the schedule per colour; absent = new */
  schedule?: TrainerLineSchedule
  /** OPEN-2 E3: a line sent from a set-up position in Analysis starts there (absent: the standard start) */
  startFen?: string
  /** TRAINER-2 B: the line past its name: SAN, the plies of its name, each move's step, why it stops, its share of
   *  games, the names merged into it, the first ply past its name where the line plays the most common reply at the
   *  user's level and the engine judges it a mistake (B8's badge) */
  san?: string[]
  named?: number
  steps?: TrainerStep[]
  stop?: 'cap' | 'thin' | 'end'
  weight?: number
  also?: { eco: string; name: string }[]
  mistakePly?: number | null
}

export interface TrainerFamily {
  label: string
  /** OPEN-2: the day the schedule was read (YYYY-MM-DD) */
  today?: string
  lines: TrainerLine[]
  mastered: number
  drilled: number
  /** TRAINER-2: the colour these lines are for, the opening's progress in it, its Replies, the sources */
  color?: Color
  progress?: TrainerProgress
  root?: number
  replies?: TrainerReplies
  level?: { label: string; installed: boolean; missing: string[]; rating: number | null }
  strong?: { installed: boolean; missing: string[]; bytes: number; wanted: boolean }
  engine?: { available: boolean; running: boolean; done: number; total: number }
  /** after "Use this move instead": the lines that changed, New again */
  reset?: { eco: string; name: string }[]
}

// ── OPEN-6 C: your repertoire and Explore (DESIGN.md "OPEN-6"; zugzwang/core/repertoire.py) ───────────────────

/** A saved opening's card (Your repertoire). */
export interface RepertoireCard {
  family: string
  color: Color
  /** whose opening it is (the side that chooses it) and its defining moves (UCI, and as text) */
  side: Color
  uci: string[]
  moves: string
  progress: TrainerProgress
  /** the earliest due date of its lines in this colour (YYYY-MM-DD), null when none is scheduled */
  nextDue: string | null
  /** "in N of your games" (the last 12 months) */
  games: number
  available: boolean
  how: 'saved' | 'trained'
  addedAt: string
}
/** A move of the opponent's nothing saved answers (Not covered yet). */
export interface RepertoireGap {
  uci: string[]
  /** "1…d5", "1.e4" */
  move: string
  /** "after 1.e4 e5 2.Nf3", null for a first move */
  after: string | null
  /** the opening the move starts (as White), null as Black */
  opening: string | null
  games: number
  /** as Black: your usual replies there */
  replies: { uci: string; move: string; games: number }[]
}
export interface RepertoirePayload {
  today: string
  saved: { white: RepertoireCard[]; black: RepertoireCard[] }
  notCovered: Record<Color, { rows: RepertoireGap[]; more: RepertoireGap[] }>
  due: { count: number; lines: { family: string; name: string; eco: string; color: Color }[] }
  games: { white: number; black: number }
  window: { days: number; minGames: number; maxRows: number }
}
/** An opening in Explore: the counts its scores are worked out from. */
export interface ExploreOpening {
  name: string
  ecoLo: string
  ecoHi: string
  firstMove: 'e4' | 'd4' | 'other'
  popularity: number
  available: boolean
  side: Color
  uci: string[]
  moves: string
  lines: number | null
  /** the "Your level" files' games at its defining move (null: not downloaded) */
  level: { games: number; white: number; draws: number } | null
  you: Record<Color, { games: number; wins: number; draws: number }>
  saved: Record<Color, boolean>
}
export interface ExplorePayload {
  families: ExploreOpening[]
  levelInstalled: boolean
  levelMissing: string[]
  placement: { label: string; source?: string; speed: string; rating?: number | null }
  youMin: number
  windowDays: number
}

/** TRAINER-2 B5: whose replies an opening's lines follow. */
export type TrainerReplies = 'level' | 'elite'

export interface TrainerConfig {
  color: Color
  mode: 'varied' | 'random' | 'pinned'
  threshold: number
  startFromMove1: boolean
  allowOffBook: boolean
}

export interface PuzzleAttempt {
  puzzle_id: string
  session_id: number | null
  mode: string
  solved: boolean
  failed: boolean
  used_hint: boolean
  gave_up: boolean
  solve_time_s: number | null
  rating_before: number | null
  rating_after: number | null
}

/** The sidecar's own answer about whether a game session survives. An
 *  unfinished game lives only in the sidecar's memory — it reaches the database
 *  when it ends — so after a backend restart this reports `active: false` and
 *  the fields below are absent. */
export interface GameState {
  active: boolean
  fen?: string
  playerColor?: Color
  skill?: number
}

export interface EngineStatus {
  ok: boolean
  path: string | null
  /** how find_stockfish found it: env, bundled, path (on PATH) or chosen (the user's pick) */
  source?: 'env' | 'bundled' | 'path' | 'chosen' | null
  /** the running engine's UCI name ("Stockfish 18"), when it is this binary */
  name?: string | null
}

export interface RelabelResult {
  runs: number
  labelsChanged: number
  backup: string | null
  integrity: string | null
  unstamped: number
  from: string[]
  seconds?: number
}

/** One opening book of the manifest (BOOK-DL, `books_status`). */
export interface BookInfo {
  id: string
  label: string
  minGames: number
  bytes: number
  sha256: string
  url: string
  default: boolean
  /** Downloaded and verified in this data folder. */
  installed: boolean
  /** The book in use. */
  active: boolean
  /** Whether the opening trainer may read it (OPEN-1: not the elite book, which is for Review's book moves). */
  trainer?: boolean
  /** One line under the book in Settings: where its games come from. */
  note?: string
}

/** A book job in flight: downloading, backing up, or relabelling the book plies. */
export interface BookJob {
  id: string
  phase: 'download' | 'backup' | 'relabel'
  done: number
  total: number
}

/** MAIA-1B D: Maia-3, behind a switch (off): {enabled: false} until a feature turns it on (COACH-3) */
export interface MaiaModel {
  id: string
  label: string
  bytes: number
  sha256: string
  url: string
  default: boolean
  licence: string
  installed: boolean
}
export type MaiaStatus =
  | { enabled: false }
  | {
      enabled: true
      /** COACH-3 C: false on a Mac with Apple silicon before macOS 14 (Spar and Humanlike play Stockfish there) */
      available: boolean
      reason: string | null
      /** the model that plays: the larger when both are installed; null when none is */
      plays: string | null
      models: MaiaModel[]
      defaultId: string
      runtime: { loaded: string | null; loadSeconds: number | null; bytes: number | null; threads: number; idleSeconds: number } | null
      job: { id: string; done: number; total: number } | null
      last: { id: string; ok: boolean; message?: string } | null
    }
/** one position's prediction: the legal moves most likely first, each [uci, probability] */
export interface MaiaPosition {
  ply: number
  fen: string
  moves: [string, number][]
  /** [loss, draw, win] for the side to move, when asked */
  value?: [number, number, number] | null
}

export interface BooksStatus {
  books: BookInfo[]
  active: string | null
  defaultId: string
  /** The book the opening trainer reads (OPEN-1): the book in use, or the one before the elite book. */
  trainerId?: string | null
  job: BookJob | null
  last: { id: string; ok: boolean; message?: string; labelsChanged?: number } | null
}

export interface BookDoneEvent {
  id: string
  ok: true
  runs: number
  labelsChanged: number
  backup: string
  seconds: number
}

export interface RelabelStatus {
  state: 'idle' | 'manual' | 'running' | 'done' | 'error'
  done: number
  total: number
  result: RelabelResult | null
  error: string | null
}

/** What this build is and where it keeps things (BETA, `rpc_app_info`). */
export interface AppInfo {
  version: string
  beta: boolean
  commit: string | null
  builtAt: string | null
  target: string | null
  frozen: boolean
  dataDir: string
  dbPath: string | null
  logPath: string
  flagsPath: string
  flagsDir: string
  classifierVersion: number
  ruleVersion: number
  stockfish: string | null
  stockfishSource: string
  /** Zugzwang's own source for this exact version (the public repo's tag). */
  source: string
  licence: string
}

/** One site's answer to the username check (UI-BUILD-3 G): found, not found, or the site could
 *  not be asked (message: why, e.g. "HTTP 503", "timed out"). */
export interface UsernameCheck {
  status: 'found' | 'not_found' | 'unreachable'
  message: string | null
}
/** check_usernames' reply: null for a name that was empty (not checked). */
export interface UsernameChecks {
  chesscom: UsernameCheck | null
  lichess: UsernameCheck | null
}

/** The user_move params (UI-BUILD-3 F): the move and, when the game has a clock, the user's clock
 *  after it in whole milliseconds; a missing or unusable clock is left out, as an older frontend
 *  sent it, and the sidecar then saves the game without clocks. */
export function userMoveParams(uci: string, clockMs?: number | null): { uci: string; clock_ms?: number } {
  return typeof clockMs === 'number' && Number.isFinite(clockMs) && clockMs >= 0
    ? { uci, clock_ms: Math.round(clockMs) }
    : { uci }
}

/** What a sidecar from before UI-BUILD-3 F answers a user_move carrying clock_ms: Python's own
 *  TypeError for the unknown keyword, raised while binding the arguments, before the move is
 *  touched (measured on 42bfa69's dispatch: "Server.rpc_user_move() got an unexpected keyword
 *  argument 'clock_ms'"). Matched narrowly: any other error is a real one. */
export const CLOCK_REFUSED = /rpc_user_move\(\) got an unexpected keyword argument 'clock_ms'/

/** user_move, tolerant of an older sidecar (the dev run hot-reloads the frontend while its
 *  sidecar keeps running): when the sidecar refuses clock_ms, the move is sent again once without
 *  it, and no clock is sent for the rest of that sidecar's life (until it is restarted). The game
 *  then saves without clocks, as an untimed one does. */
export function userMoveSender(
  request: (params: { uci: string; clock_ms?: number }) => Promise<MoveResult>,
  onStatus: (fn: (s: SidecarStatus) => void) => unknown,
): (uci: string, clockMs?: number | null) => Promise<MoveResult> {
  let refused = false
  // a new sidecar process may be a newer one: ask again with the clock
  onStatus((s) => {
    if (s !== 'up') refused = false
  })
  return async (uci, clockMs) => {
    const params = userMoveParams(uci, refused ? null : clockMs)
    try {
      return await request(params)
    } catch (e) {
      if (params.clock_ms === undefined || !(e instanceof Error) || !CLOCK_REFUSED.test(e.message)) throw e
      refused = true
      return request(userMoveParams(uci))
    }
  }
}
const sendUserMove = userMoveSender(
  (params) => sidecar.request<MoveResult>('user_move', params),
  (fn) => sidecar.onStatus(fn),
)

export const api = {
  engineStatus: () => sidecar.request<EngineStatus>('engine_status'),
  /** FIX-B7 (ruling HF2): a screen failed while drawing; the sidecar logs it at ERROR in logs/sidecar.log */
  clientError: (screen: string, message: string, stack: string) =>
    sidecar.request<{ ok: boolean }>('client_error', { screen, message, stack }),
  appInfo: () => sidecar.request<AppInfo>('app_info'),
  /** Relabel on update (BETA item 5). */
  relabelStatus: () => sidecar.request<RelabelStatus>('relabel_status'),
  /** Opening books (BOOK-DL): the manifest, what is installed, the one in use. */
  booksStatus: () => sidecar.request<BooksStatus>('books_status'),
  /** Download (if needed), verify and switch to a book; progress arrives as book_progress. */
  bookUse: (id: string) => sidecar.request<{ started: boolean }>('book_use', { id }),
  bookCancel: () => sidecar.request<{ cancelled: boolean }>('book_cancel'),
  /** MAIA-1B D: Maia-3 (off until COACH-3). Status, a download (progress as maia_progress), cancel, remove, unload. */
  maiaStatus: () => sidecar.request<MaiaStatus>('maia_status'),
  maiaDownload: (id?: string) => sidecar.request<{ started: boolean; id: string; installed?: boolean }>('maia_download', { id }),
  maiaCancel: () => sidecar.request<{ cancelled: boolean }>('maia_cancel'),
  maiaRemove: (id: string) => sidecar.request<{ removed: string }>('maia_remove', { id }),
  maiaUnload: () => sidecar.request<{ unloaded: boolean }>('maia_unload'),
  /** COACH-3 D/E: Spar's card and Play's Humanlike panel (the user's level, each option's start, who plays, the Focus
   *  items, the last games); a game against either; the games played. */
  sparSetup: (opponent: Opponent, timeControl: string) =>
    sidecar.request<SparSetup>('spar_setup', { opponent, time_control: timeControl }),
  sparGames: (opponent: Opponent, limit = 20) => sidecar.request<{ games: SparGame[] }>('spar_games', { opponent, limit }),
  sparNewGame: (p: {
    opponent: Opponent
    color: Color | 'random'
    timeControl: string
    option: StrengthOption
    aim?: string
    rating?: number
    fallbackReason?: string | null
  }) =>
    sidecar.request<SparNewGameResult>('spar_new_game', {
      opponent: p.opponent,
      color: p.color,
      time_control: p.timeControl,
      option: p.option,
      aim: p.aim ?? 'all',
      rating: p.rating ?? null,
      fallback_reason: p.fallbackReason ?? null,
    }),
  /** Maia's move probabilities at the positions `plies` (index i = before move i; default: after the last move) of
   *  the game `moves` (UCI) from `startFen`, each side at its rating. Loads the model on first use. */
  maiaPredict: (p: {
    moves: string[]
    startFen?: string | null
    plies?: number[]
    whiteElo: number
    blackElo: number
    model?: string
    value?: boolean
    top?: number
  }) =>
    sidecar.request<{ model: string; positions: MaiaPosition[] }>(
      'maia_predict',
      {
        moves: p.moves,
        start_fen: p.startFen ?? null,
        plies: p.plies,
        white_elo: p.whiteElo,
        black_elo: p.blackElo,
        model: p.model,
        value: p.value ?? false,
        top: p.top,
      },
    ),
  /** BOOK1 (FIX-B10): put this install on the default book (the elite book) once; asked at every start. */
  bookDefault: () =>
    sidecar.request<{ started: boolean; done?: boolean; waiting?: string; id?: string }>('book_default'),
  /** "Flag this" (BETA): appended to a local file, never sent anywhere. */
  flagItem: (p: {
    kind: string
    shown: string
    note: string
    gameId: number | null
    ply: number | null
    label: string | null
    context?: string | null
  }) =>
    sidecar.request<{ path: string; count: number }>('flag_item', {
      kind: p.kind,
      shown: p.shown,
      note: p.note,
      game_id: p.gameId,
      ply: p.ply,
      label: p.label,
      context: p.context ?? null,
    }),
  /** The screen on view, so the sidecar's engine budget reserves live play and the
   *  FEN path only while their screens are open (FIXPLAN ENG-ALLOC). */
  setActiveScreen: (screen: string) =>
    sidecar.request<{ screen: string; bulkSlots: number; cores: number; ceiling: number }>(
      'set_active_screen', { screen },
    ),
  /** Adopt a user-picked Stockfish binary. Rejects anything that does not
   *  complete a UCI handshake, and on success the sidecar re-emits `ready`, so
   *  callers recover through their existing `ready` handler rather than here. */
  setStockfishPath: (path: string) =>
    sidecar.request<{ ok: boolean; path: string; name: string }>('set_stockfish_path', { path }),
  /** timeControl: the PGN TimeControl ("600+0") written into the saved game */
  newGame: (color: Color, skill: number, fen?: string, timeControl?: string) =>
    sidecar.request<NewGameResult>('new_game', {
      color,
      skill,
      ...(fen ? { fen } : {}),
      ...(timeControl ? { time_control: timeControl } : {}),
    }),
  getState: () => sidecar.request<GameState>('get_state'),
  /** Settings' check on Save (UI-BUILD-3 G, ruling 5): whether each name is a player on its site;
   *  an empty name is not sent and comes back null. The sidecar answers within a few seconds
   *  whatever the network does. */
  checkUsernames: (names: { chesscom: string; lichess: string }) =>
    sidecar.request<UsernameChecks>('check_usernames', {
      ...(names.chesscom.trim() ? { chesscom: names.chesscom.trim() } : {}),
      ...(names.lichess.trim() ? { lichess: names.lichess.trim() } : {}),
    }),
  /** clockMs: the user's clock after this move, increment included, saved as its [%clk]
   *  (UI-BUILD-3 F); left out when there is none, or when the running sidecar is older than the
   *  clocks (userMoveSender) */
  userMove: (uci: string, clockMs?: number | null) => sendUserMove(uci, clockMs),
  resign: () => sidecar.request<{ end: GameEndInfo }>('resign'),
  /** COACH.md ruling 8: accepted only from move 30 and when the engine's own evaluation does not favour it;
   *  otherwise end is null and declined holds the exact message to show (it never states an evaluation) */
  draw: () => sidecar.request<{ end: GameEndInfo | null; declined?: string }>('draw'),
  flag: (loser: Color) => sidecar.request<{ end: GameEndInfo }>('flag', { loser }),
  abandon: () => sidecar.request<{ end: GameEndInfo }>('abandon'),
  listGames: (limit?: number) =>
    sidecar.request<{ games: GameSummary[] }>('list_games', limit === undefined ? {} : { limit }),
  /** runId: one of the game's complete runs (Review's run switch, RUNS-DEPTH); none, the deepest */
  getGame: (gameId: number, runId?: number | null) =>
    sidecar.request<GameDetail>('get_game', { game_id: gameId, ...(runId != null ? { run_id: runId } : {}) }),
  // Takes the game and ply, not the position: the sidecar reads the stored row so
  // that the engine scores the rules need cannot be silently omitted here.
  explainMove: (gameId: number, ply: number, runId?: number | null) =>
    sidecar.request<ExplainResult>('explain_move', { game_id: gameId, ply, ...(runId != null ? { run_id: runId } : {}) }),
  judgeMove: (fen: string, uci: string) =>
    sidecar.request<{ token: number }>('judge_move', { fen, uci }),
  gameReport: (gameId: number, runId?: number | null) =>
    sidecar.request<GameReport>('game_report', { game_id: gameId, ...(runId != null ? { run_id: runId } : {}) }),
  /** The redesigned Home's figures (UI-BUILD C, core/home_summary.py). Read-only. */
  homeSummary: () => sidecar.request<HomeSummary>('home_summary'),
  /** The redesigned Review's figures (UI-BUILD B3): phases, accuracy by phase,
   *  tactical errors, N of M (gate P, ruling 3; never "positional"), clocks. Read-only. */
  reviewExtras: (gameId: number, runId?: number | null) =>
    sidecar.request<ReviewExtras>('review_extras', { game_id: gameId, ...(runId != null ? { run_id: runId } : {}) }),
  analyzeGame: (gameId: number, depth?: number) =>
    sidecar.request<{ runId: number; depth: number }>('analyze_game', {
      game_id: gameId,
      ...(depth ? { depth } : {}),
    }),
  cancelAnalysis: () => sidecar.request<{ ok: boolean }>('cancel_analysis'),
  importPgn: (pgn: string, usernames: string[] = []) =>
    sidecar.request<ImportResult>('import_pgn', {
      pgn,
      usernames,
    }),
  /** Import from a file the sidecar opens itself. An archive export runs to tens
   *  of megabytes and there is no reason to carry it through the RPC pipe. */
  importPgnFile: (path: string, usernames: string[] = []) =>
    sidecar.request<ImportResult>('import_pgn', { path, usernames }),
  analyzeFen: (fen: string) => sidecar.request<{ ok: boolean }>('analyze_fen', { fen }),
  /** ANALYSIS-1 C: the analysis board's live lines, deepening to `maxDepth`, as `analysis_live` events */
  analysisLive: (fen: string, maxDepth: number) => sidecar.request<{ generation: number }>('analysis_live', { fen, maxDepth }),
  analysisLiveStop: () => sidecar.request<{ ok: boolean }>('analysis_live_stop'),
  /** ANALYSIS-2 C: label a line's moves from `fromIndex` on (Review: the game's stored analysis up to it), as
   *  `move_labels` events for `key` */
  labelLine: (key: string, startFen: string, moves: string[], fromIndex: number, screen: 'review' | 'analysis', gameId?: number) =>
    sidecar.request<{ ok: boolean }>('label_line', { key, startFen, moves, fromIndex, screen, ...(gameId !== undefined ? { gameId } : {}) }),
  /** ANALYSIS-1 B: the explorer's files, where Your level draws from, any download in flight */
  explorerStatus: (speed?: string | null, band?: number | null) =>
    sidecar.request<ExplorerStatus>('explorer_status', { speed: speed || null, band: band ?? null }),
  explorerLookup: (fen: string, source: ExplorerSource, speed?: string | null, band?: number | null) =>
    sidecar.request<ExplorerResult>('explorer_lookup', { fen, source, speed: speed || null, band: band ?? null }),
  /** only on the user's click: progress as `explorer_progress`, then `explorer_done` / `explorer_error` */
  explorerDownload: (ids: string[]) => sidecar.request<{ started: boolean; total?: number }>('explorer_download', { ids }),
  explorerCancel: () => sidecar.request<{ ok: boolean }>('explorer_cancel'),
  /** Show threat (BOARD-1 B8): a null-move search; the answer arrives as `threat_found` with this token. */
  threat: (fen: string) => sidecar.request<{ token: number }>('threat', { fen }),
  /** Where one move lands, decided in Python. An illegal move answers `legal: false`
   *  and nothing else, so a variation node can never hold an unreachable position. */
  probeMove: (fen: string, uci: string) => sidecar.request<ProbedMove>('probe_move', { fen, uci }),
  // Sync and "analyse pending" send no depth: every game is analysed at depth 14 (ruling 17;
  // the sidecar ignores any depth sent, Server._clamp_depth). One game goes deeper only
  // through Analyse again (analyzeGame).
  syncStatus: () => sidecar.request<SyncStatus>('sync_status', {}),
  /** COACH-2 D (ruling CB1): what runs in the background, for the store in background/jobs.svelte.ts */
  backgroundJobs: () => sidecar.request<JobsSnapshot>('background_jobs'),
  startSync: (lichess: string, chesscom = '') =>
    sidecar.request<{ started: boolean; sources: GameSource[] }>('start_sync', { lichess, chesscom }),
  cancelSync: () => sidecar.request<{ ok: boolean }>('cancel_sync'),
  /** Analyse synced games still pending, newest first. *count* is one "Analyse more"
   *  step (the *count* most recent pending games); omitted, all of them (BETA-PUB Q4). */
  analyzePending: (source?: 'lichess' | 'chesscom', count?: number) =>
    sidecar.request<{ started: boolean; sources: GameSource[]; count: number | null }>(
      'analyze_pending',
      {
        ...(source ? { source } : {}),
        ...(count != null ? { count } : {}),
      },
    ),
  /** Analyse exactly these games at depth 14 through the bulk queue and its sync_* events
   *  (Import PGN's games, UI-BUILD-3 E); those already analysed are skipped. */
  analyzeGames: (gameIds: number[]) =>
    sidecar.request<{ started: boolean; sources: GameSource[]; count: number }>('analyze_pending', {
      game_ids: gameIds,
    }),
  /** The Games screen's page (UI-BUILD-3 E, core/games_list.py): the games under the filters,
   *  the count they keep, and each month's record over all of them. Read-only. */
  gamesPage: (params: GamesPageParams) => sidecar.request<GamesPage>('games_page', { ...params }),
  repairColors: (lichess: string, chesscom = '') =>
    sidecar.request<{ changed: number }>('repair_colors', { lichess, chesscom }),
  coachOverview: () => sidecar.request<CoachOverview>('coach_overview'),
  practiceStatus: (group?: string) => sidecar.request<PracticeStatus>('practice_status', group ? { group } : {}),
  practiceSession: (group?: string) =>
    sidecar.request<{ items: PracticeItem[]; secondsEach: number; session: string }>('practice_session', group ? { group } : {}),
  practiceAnswer: (p: {
    item_id: number
    answer_uci: string | null
    correct: boolean
    time_ms: number
    hint: boolean
    revealed: boolean
    loss: number | null
    session: string | null
  }) => sidecar.request<PracticeReveal>('practice_answer', p),
  insights: (
    opts: {
      color?: InsightsColor
      speeds?: InsightsSpeed[]
      since?: string
      rated?: InsightsRated
      includeLocal?: boolean
    } = {},
  ) =>
    sidecar.request<InsightsResult | InsightsSuperseded>('insights', {
      color: opts.color ?? 'all',
      ...(opts.speeds && opts.speeds.length ? { speeds: opts.speeds } : {}),
      ...(opts.since ? { since: opts.since } : {}),
      ...(opts.rated && opts.rated !== 'all' ? { rated: opts.rated } : {}),
      ...(opts.includeLocal ? { include_local: true } : {}),
    }),
  /** The redesigned Insights (UI-BUILD-2 C): one payload under the filter bar's filters. */
  insightsV2: (
    opts: { color?: InsightsColor; speeds?: InsightsSpeedV2[]; since?: string; rated?: InsightsRated; includeLocal?: boolean } = {},
  ) =>
    sidecar.request<InsightsV2 | InsightsSuperseded>('insights', {
      view: 'v2',
      color: opts.color ?? 'all',
      ...(opts.speeds && opts.speeds.length ? { speeds: opts.speeds } : {}),
      ...(opts.since ? { since: opts.since } : {}),
      ...(opts.rated && opts.rated !== 'all' ? { rated: opts.rated } : {}),
      ...(opts.includeLocal ? { include_local: true } : {}),
    }),
  puzzleStatus: () => sidecar.request<PuzzleStatus>('puzzle_status'),
  puzzleSummary: () => sidecar.request<PuzzleSummary>('puzzle_summary'),
  importPuzzles: (csvPath?: string) =>
    sidecar.request<{ started: boolean }>('import_puzzles', csvPath ? { csv_path: csvPath } : {}),
  cancelPuzzleImport: () => sidecar.request<{ ok: boolean }>('cancel_puzzle_import'),
  downloadPuzzles: () => sidecar.request<{ started: boolean }>('download_puzzles'),
  puzzleCheckUpdate: () => sidecar.request<PuzzleUpdateInfo>('puzzle_check_update'),
  getPuzzleRating: () =>
    sidecar.request<{ rating: number; rd: number; volatility: number }>('get_puzzle_rating'),
  nextPuzzles: (targetRating: number, ratingRange: number, themes?: string[]) =>
    sidecar.request<{ puzzles: PuzzleRecord[] }>('next_puzzles', {
      target_rating: targetRating,
      rating_range: ratingRange,
      ...(themes && themes.length ? { themes } : {}),
    }),
  ratePuzzle: (puzzleRating: number, puzzleRd: number, outcome: number) =>
    sidecar.request<{ before: number; rating: number; rd: number }>('rate_puzzle', {
      puzzle_rating: puzzleRating,
      puzzle_rd: puzzleRd,
      outcome,
    }),
  savePuzzleAttempt: (attempt: PuzzleAttempt) =>
    sidecar.request<{ attemptId: number }>('save_puzzle_attempt', { ...attempt }),
  startPuzzleSession: (mode: string, timeLimitS: number | null) =>
    sidecar.request<{ sessionId: number }>('start_puzzle_session', {
      mode,
      time_limit_s: timeLimitS,
    }),
  updatePuzzleSession: (sessionId: number, score: number, peakRating?: number) =>
    sidecar.request<{ ok: boolean }>('update_puzzle_session', {
      session_id: sessionId,
      score,
      ...(peakRating !== undefined ? { peak_rating: peakRating } : {}),
    }),
  countThemePuzzles: (themes: string[], ratingRange: number) =>
    sidecar.request<{ count: number }>('count_theme_puzzles', {
      themes,
      rating_range: ratingRange,
    }),
  puzzleLeaderboard: (mode: string, timeLimitS: number | null, limit = 10) =>
    sidecar.request<LeaderboardResult>('puzzle_leaderboard', {
      mode,
      time_limit_s: timeLimitS,
      limit,
    }),
  trainerLobby: () =>
    sidecar.request<{
      indexed: boolean
      indexing: boolean
      /** False when no Polyglot book loaded, which makes every family untrainable. */
      bookAvailable: boolean
      bookPath: string
      /** The manifest id of the book in use, or null (BOOK-DL). */
      bookId: string | null
      /** BOOK1 (FIX-B10): the book the trainer downloads on its first open without one (the Standard book). */
      trainerBook?: { id: string; label: string; bytes: number }
      /** That download, while it runs. */
      trainerBookJob?: { id: string; done: number; total: number } | null
      families: TrainerFamilySummary[]
      /** OPEN-2: the day the schedule was read, and Review's queue length (Home's count is the same) */
      today?: string
      due?: number
      /** TRAINER-2: whether every opening's line count is in (trainer_lines_index_done when it is) */
      linesIndexed?: boolean
    }>('trainer_lobby'),
  /** OPEN-2: the lines due for review, oldest due first */
  /** OPEN-6 C: Your repertoire (the saved openings, Due today, Not covered yet) and Explore (the openings with their counts) */
  repertoire: () => sidecar.request<RepertoirePayload>('repertoire'),
  openingsExplore: () => sidecar.request<ExplorePayload>('openings_explore'),
  repertoireSave: (family: string, color: Color) => sidecar.request<{ saved: boolean }>('repertoire_save', { family, color }),
  /** starting to train an opening: it joins on its own (not when it was removed by hand) */
  repertoireJoin: (family: string, color: Color) => sidecar.request<{ joined: boolean }>('repertoire_join', { family, color }),
  repertoireRemove: (family: string, color: Color) =>
    sidecar.request<{ removed: boolean }>('repertoire_remove', { family, color }),
  repertoireChangeColor: (family: string, color: Color) =>
    sidecar.request<{ color: Color }>('repertoire_change_color', { family, color }),
  trainerDue: () =>
    sidecar.request<{ today: string; count: number; queue: TrainerDueItem[] }>('trainer_due'),
  /** OPEN-2: a finished run (Learn after its second pass; Test or Review at its end): the schedule moves, the run is logged */
  trainerRun: (params: {
    eco: string
    name: string
    color: Color
    mode: TrainerMode
    moves: number
    errors: number
    hints: number
    ended: 'line_end' | 'book_end'
    accept?: string
    replies?: string
  }) =>
    sidecar.request<{ schedule: TrainerLineSchedule; today: string; run: { result: 'clean' | 'hard' | 'miss' | 'learned'; accuracy: number | null } }>(
      'trainer_run',
      { ...params },
    ),
  /** BOOK1 (FIX-B10): download the trainer's book (the Standard book); progress arrives as trainer_book_progress. */
  trainerBookInstall: () =>
    sidecar.request<{ started: boolean; installed?: boolean; id?: string }>('trainer_book_install'),
  trainerIndexCoverage: () =>
    sidecar.request<{ started: boolean }>('trainer_index_coverage'),
  trainerFamily: (name: string, color?: Color) =>
    sidecar.request<TrainerFamily>('trainer_family', color ? { name, color } : { name }),
  /** TRAINER-2 B4: "Use this move instead" (uci) or back to the curated move (null) at fen, for this opening and colour */
  trainerChoose: (family: string, color: Color, fen: string, uci: string | null) =>
    sidecar.request<TrainerFamily>('trainer_choose', { family, color, fen, uci }),
  /** TRAINER-2 B5: the opening's Replies */
  trainerReplies: (family: string, replies: TrainerReplies, color: Color) =>
    sidecar.request<TrainerFamily>('trainer_replies', { family, replies, color }),
  /** TRAINER-2 B1: the engine judges the opening's positions in the background (trainer_check_progress / _done) */
  trainerCheck: (family: string, color: Color) =>
    sidecar.request<{ started: boolean; running?: boolean; checked?: boolean; reason?: string }>('trainer_check', { family, color }),
  /** OPEN-6 D4: the background check while the app is idle (trainer_background_progress / _done); idle=false stops it */
  trainerBackground: (idle: boolean) =>
    sidecar.request<{ started?: boolean; running?: boolean; checked?: boolean; busy?: string; reason?: string; openings?: number; yielded?: boolean }>(
      'trainer_background', { idle }),
  /** OPEN-5 F1: the picked line's positions judged first (trainer_check_line_progress / _done); Learn and Test wait for it */
  trainerCheckLine: (family: string, color: Color, eco: string, name: string) =>
    sidecar.request<{ started: boolean; running?: boolean; checked?: boolean; reason?: string }>('trainer_check_line', { family, color, eco, name }),
  bookMoves: (fen: string, threshold: number) =>
    sidecar.request<{ accepted: string[] }>('book_moves', { fen, threshold }),
  bookReply: (fen: string, mode: string) =>
    sidecar.request<{ uci: string | null }>('book_reply', { fen, mode }),
  /** OPEN-3: the opening descriptions the owner approved, by family (DESIGN.md "OPEN-3"); none until he has */
  openingDescriptions: () =>
    sidecar.request<{ entries: Record<string, OpeningDescription>; licence: string; licenceUrl: string }>('opening_descriptions', {}),
  /** OPEN-3: the opening family the board is at or inside: the first named of fens (the board's, then each one before it) */
  openingFamilyAt: (fens: string[]) =>
    sidecar.request<{ opening: { eco: string; name: string; family: string } | null }>('opening_family_at', { fens }),
  openingAt: (fen: string) =>
    sidecar.request<{ opening: { eco: string; name: string } | null }>('opening_at', { fen }),
  trainerAttempt: (eco: string, name: string, color: Color) =>
    sidecar.request<{ ok: boolean }>('trainer_attempt', { eco, name, color }),
  trainerComplete: (params: {
    eco: string
    name: string
    color: Color
    mode: string
    terminal_fen: string
    moves_played: number
    errors_made: number
    accuracy: number | null
  }) => sidecar.request<{ progress: TrainerLineProgress }>('trainer_complete', { ...params }),
}

// ── trainer display constants (mirrors config.py) ───────────────────────────

export const TRAINER_DIFFICULTY_PRESETS: [string, number][] = [
  ['Strict', 0.3],
  ['Normal', 0.1],
  ['Loose', 0.02],
]
export const TRAINER_DIFFICULTY_DEFAULT = 1

// ── puzzle display constants (mirrors config.py + puzzle_lobby.py) ──────────

export const PUZZLE_RATING_RANGES = [50, 100, 200, 300]
export const PUZZLE_RATING_RANGE_DEFAULT = 1 // ±100

// ── survival difficulty ramp (personalized start) ──────────────────────────
// Start below the player's level for a warm-up, then climb +step per solve so
// difficulty passes their true rating after ~20 puzzles. Strong players get a
// shorter warm-up because of the absolute floor.
export const PUZZLE_SURVIVAL_START_OFFSET = -500
export const PUZZLE_SURVIVAL_FLOOR = 700
export const PUZZLE_SURVIVAL_STEP = 25
export const PUZZLE_SURVIVAL_RANGE = 50
export const PUZZLE_RUSH_TIMES: [number, string][] = [
  [180, '3 min'],
  [300, '5 min'],
]

// ── display constants (mirrors config.py) ───────────────────────────────────

export function describeTermination(termination: string): string {
  const names: Record<string, string> = {
    checkmate: 'checkmate',
    stalemate: 'stalemate',
    insufficient_material: 'insufficient material',
    fifty_moves: 'fifty-move rule',
    threefold_repetition: 'threefold repetition',
    resignation: 'resignation',
    draw_agreed: 'draw agreed',
    timeout: 'time forfeit',
    abandoned: 'abandoned',
  }
  return names[termination] ?? termination.replace(/_/g, ' ')
}
