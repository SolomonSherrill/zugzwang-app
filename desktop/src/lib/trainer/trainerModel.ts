/**
 * The opening trainer's words and options (UI-BUILD-2 E3; DESIGN.md rulings 18, 21 and ruling 9
 * of 2026-11-20, third). Pure, so it can be tested.
 */
import { Chess } from 'chess.js'
import {
  TRAINER_DIFFICULTY_PRESETS, type Color, type TrainerFamilySummary, type TrainerLineProgress, type TrainerSchedule, type TrainerState,
} from '../api'

/** Accept (ruling 9): This line only / Popular moves (today's Normal, the default) / Any book
 *  move (today's Loose). Strict is dropped. */
export type Accept = 'line' | 'popular' | 'any'
export const ACCEPT_OPTIONS: { value: Accept; label: string }[] = [
  { value: 'line', label: 'This line only' },
  { value: 'popular', label: 'Popular moves' },
  { value: 'any', label: 'Any book move' },
]
export const ACCEPT_DEFAULT: Accept = 'popular'
const preset = (name: string) => TRAINER_DIFFICULTY_PRESETS.find(([n]) => n === name)![1]
/** The weight threshold a book move needs (a share of the top move's weight). */
export const ACCEPT_THRESHOLD: Record<Exclude<Accept, 'line'>, number> = {
  popular: preset('Normal'),
  any: preset('Loose'),
}

/** Replies (ruling 21): Popular = varied (weighted by the book), Any book move = random
 *  (uniform over book replies), Main line = pinned (the top reply). */
export type Replies = 'varied' | 'random' | 'pinned'
export const REPLIES_OPTIONS: { value: Replies; label: string }[] = [
  { value: 'varied', label: 'Popular' },
  { value: 'random', label: 'Any book move' },
  { value: 'pinned', label: 'Main line' },
]
export const REPLIES_WORDS: Record<Replies, string> = {
  varied: 'popular replies',
  random: 'any book reply',
  pinned: 'main-line replies',
}

export type ColorRecord = NonNullable<TrainerLineProgress['byColor']>['white']

/** Ruling 18: the progress word for one colour, each a fact the record holds. */
export function progressWord(rec: ColorRecord | null | undefined): { word: string; detail: string | null } {
  if (!rec) return { word: 'Not tried', detail: null }
  const ends = rec.distinctLines > 1 ? `${rec.distinctLines} ends` : null
  if (rec.mastered) return { word: 'Mastered', detail: ends }
  if (rec.completions > 0) return { word: 'Finished', detail: ends }
  if (rec.attempts > 0) return { word: 'Tried', detail: null }
  return { word: 'Not tried', detail: null }
}

/** The options folded into one line (ruling 21): "As Black, popular replies, this line only, from move 1". */
export function summaryLine(color: Color, replies: Replies, accept: Accept, fromMove1: boolean): string {
  const parts = [`As ${color === 'white' ? 'White' : 'Black'}`]
  if (accept !== 'line') parts.push(REPLIES_WORDS[replies])
  parts.push(ACCEPT_OPTIONS.find((o) => o.value === accept)!.label.toLowerCase())
  parts.push(fromMove1 ? 'from move 1' : 'from the line start')
  return parts.join(', ')
}

/** A line's name without its family prefix. */
export function shortName(family: string, name: string): string {
  for (const prefix of [`${family}: `, `${family}, `, `${family} `]) {
    if (name.startsWith(prefix)) return name.slice(prefix.length)
  }
  return name === family ? 'Main line' : name
}

/** SAN of a move list from the start position, numbered ("1. e4 d5 2. exd5"). */
export function movesText(uci: string[], startFen?: string): string {
  const c = startFen ? new Chess(startFen) : new Chess()
  const out: string[] = []
  for (const u of uci) {
    const white = c.turn() === 'w'
    const n = c.moveNumber()
    const m = c.move({ from: u.slice(0, 2), to: u.slice(2, 4), promotion: u[4] as 'q' | undefined })
    if (white) out.push(`${n}. ${m.san}`)
    else out.push(out.length === 0 ? `${n}… ${m.san}` : m.san)
  }
  return out.join(' ')
}

/** The last full move of a line, as the line list shows it ("3. Nc3 Qd8" or "2… Nf6 3. d4"). */
export function lineTail(uci: string[], startFen?: string): string {
  if (uci.length === 0) return ''
  const all = movesText(uci, startFen).split(' ')
  // keep from the last move number that starts a white move, or the last two tokens
  const lastNum = all.map((t, i) => (/^\d+\.$/.test(t) ? i : -1)).filter((i) => i >= 0).pop() ?? 0
  const tail = all.slice(Math.max(0, lastNum - (uci.length % 2 === 1 ? 0 : 0)))
  return tail.join(' ')
}

/** Full moves in a line ("9 moves"): the move number its last ply belongs to. */
export function fullMoves(plies: number): number {
  return Math.ceil(plies / 2)
}

/** "4… Nf6" / "5. Nf3": a ply's label from the move number and side. */
export function plyLabel(moveNumber: number, white: boolean, san: string): string {
  return white ? `${moveNumber}. ${san}` : `${moveNumber}… ${san}`
}

/** The Moves column of the families list (UI-BUILD-3 B2): the moves the family's lines share,
 *  not its most popular line (the Italian read "3. Bc4 h6"); sampleMoves stays for search. */
export function familyMovesText(f: { sharedMoves?: string }): string {
  return f.sharedMoves && f.sharedMoves.trim() ? f.sharedMoves : 'Several move orders'
}

/** FIX-B11 D (owner, 2026-11-30: "right" only on the last correct move): whether the user's move at the steered line's
 *  index *idx* finishes the line, known when it is made: "This line only" (the run ends with the line) and no move of the
 *  user's is left in it (the user's next would be two plies on). A book run's end is known only after the opponent's
 *  reply is looked up, so the book's end plays "right" when it comes (`TrainerLine`'s `bookEnd`). */
export function finishesLine(steering: boolean, accept: Accept, lineLength: number, idx: number): boolean {
  return steering && accept === 'line' && idx + 2 >= lineLength
}

// ── OPEN-2: the schedule's words (DESIGN.md "OPEN-2", ruling 18's words replaced) ─────────────────────────────

export const NEW_SCHEDULE: TrainerSchedule = { state: 'new', dueOn: null, intervalDays: null, dueInDays: null }

/** New, Learning, Due, Learned. */
export function stateWord(state: TrainerState): string {
  return { new: 'New', learning: 'Learning', due: 'Due', learned: 'Learned' }[state]
}

/** "3 Dec" from YYYY-MM-DD, read as a calendar day (no time zone shift). */
export function dayText(iso: string): string {
  const [y, m, d] = iso.split('-').map(Number)
  return new Date(y, m - 1, d).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })
}

/** When the line is next due, short: "today", "since 28 Nov", "tomorrow", "in 3 days", "14 Dec"; '' when new. */
export function dueWhen(s: TrainerSchedule): string {
  if (s.state === 'new' || s.dueOn === null || s.dueInDays === null) return ''
  const n = s.dueInDays
  if (n === 0) return 'today'
  if (n < 0) return `since ${dayText(s.dueOn)}`
  if (n === 1) return 'tomorrow'
  if (n < 7) return `in ${n} days`
  return dayText(s.dueOn)
}

/** Whole days from `todayIso` to `iso` (both YYYY-MM-DD, calendar days): negative when `iso` is before. */
export function daysBetween(todayIso: string, iso: string): number {
  const at = (s: string) => {
    const [y, m, d] = s.split('-').map(Number)
    return Date.UTC(y, m - 1, d)
  }
  return Math.round((at(iso) - at(todayIso)) / 86_400_000)
}

/** "tomorrow", "in 3 days (3 Dec)", "on 14 Dec": a scheduled line's next due date, as a phrase; "today" when due. */
export function nextDue(s: TrainerSchedule): string {
  if (s.dueOn === null || s.dueInDays === null) return ''
  const n = s.dueInDays
  if (n <= 0) return 'today'
  if (n === 1) return 'tomorrow'
  if (n < 7) return `in ${n} days (${dayText(s.dueOn)})`
  return `on ${dayText(s.dueOn)}`
}

/** The selected line's sentence: "Learning, next due in 3 days (3 Dec)", "Due today", "Due since 28 Nov", "New: …". */
export function scheduleSentence(s: TrainerSchedule): string {
  if (s.state === 'new') return 'New: not learned or tested yet'
  if (s.state === 'due') return `Due ${dueWhen(s)}`
  return `${stateWord(s.state)}, next due ${nextDue(s)}`
}

/** A family's status in the lobby: its due count first, then learned and learning; "Not started" with none. */
export function familyStatus(f: Pick<TrainerFamilySummary, 'available' | 'due' | 'learned' | 'learning'>): string {
  if (!f.available) return 'Too few book lines'
  const parts: string[] = []
  if (f.due) parts.push(`${f.due} due`)
  if (f.learned) parts.push(`${f.learned} learned`)
  if (f.learning) parts.push(`${f.learning} learning`)
  return parts.length ? parts.join(' · ') : 'Not started'
}

/** What a finished run did to the schedule, in one sentence (the result panel). `before` is the line's schedule
 *  before the run, `after` the sidecar's after it. */
export function runSentence(
  mode: 'learn' | 'test' | 'review',
  before: TrainerSchedule,
  after: TrainerSchedule,
  errors: number,
  hints: number,
): string {
  const next = after.state === 'due' ? 'due today' : `next due ${nextDue(after)}`
  if (mode === 'learn') {
    if (before.state === 'new') return 'Learning, due tomorrow: its first test shows whether it stuck.'
    return `${stateWord(after.state)}, ${next}. Learn never moves a line's date later.`
  }
  if (errors > 0 || hints > 0) {
    const what = [errors ? `${errors} wrong ${errors === 1 ? 'move' : 'moves'}` : '', hints ? `${hints} ${hints === 1 ? 'hint' : 'hints'}` : '']
      .filter(Boolean).join(' and ')
    return `${what[0].toUpperCase()}${what.slice(1)}: the line comes back tomorrow.`
  }
  if (before.state !== 'new' && before.state !== 'due')
    return `Clean, before its date: the interval stays; ${next}.`
  const learned = (after.intervalDays ?? 0) >= 14 && (before.intervalDays ?? 0) < 14 ? ' Learned.' : ''
  return `Clean: ${next}.${learned}`
}

// ── OPEN-2: Learn's two passes (owner, 2026-11-30: "it shows it to you then makes you replay it") ─────────────

/** One Learn of a line from move 1: pass 1 shows each of the user's moves (an arrow and its name) and takes only that
 *  move; pass 2 starts only once pass 1 has ended, from the line's start with nothing shown; a wrong move in pass 2 is
 *  shown, then the user plays the line's move. Both passes unscored; pass 2's moves and wrong moves are logged. */
export class LearnRun {
  pass: 1 | 2 = 1
  idx = 0
  /** pass 2's wrong moves and the user's moves in it */
  errors = 0
  moves = 0
  /** pass 2: the line's move shown after a wrong one, until it is played */
  shownAfterWrong = false
  constructor(
    readonly line: string[],
    readonly color: Color,
    /** the side to move at the line's start (OPEN-2 E3: a line from a set-up position may start with Black) */
    readonly first: Color = 'white',
  ) {}
  sideAt(i: number): Color {
    return (i % 2 === 0) === (this.first === 'white') ? 'white' : 'black'
  }
  get passEnded(): boolean {
    return this.idx >= this.line.length
  }
  get done(): boolean {
    return this.pass === 2 && this.passEnded
  }
  expected(): string {
    return this.line[this.idx]
  }
  yourTurn(): boolean {
    return !this.passEnded && this.sideAt(this.idx) === this.color
  }
  /** the move shown now (an arrow), or null: pass 1 always the user's next move; pass 2 only after a wrong one */
  shown(): string | null {
    if (!this.yourTurn()) return null
    return this.pass === 1 || this.shownAfterWrong ? this.expected() : null
  }
  /** the opponent's move of the line, played */
  opponent(): string {
    if (this.yourTurn() || this.passEnded) throw new Error('not the opponent\'s move')
    return this.line[this.idx++]
  }
  /** the user's move: 'right' advances; 'wrong' shows the line's move (pass 2 counts it) */
  play(uci: string): 'right' | 'wrong' {
    if (!this.yourTurn()) throw new Error('not your move')
    if (uci === this.expected()) {
      if (this.pass === 2) this.moves += 1
      this.idx += 1
      this.shownAfterWrong = false
      return 'right'
    }
    if (this.pass === 2 && !this.shownAfterWrong) this.errors += 1
    if (this.pass === 2) this.shownAfterWrong = true
    return 'wrong'
  }
  /** pass 2, from the line's start: only after pass 1 has ended */
  startPassTwo(): void {
    if (this.pass !== 1 || !this.passEnded) throw new Error('pass 2 starts only after pass 1 ends')
    this.pass = 2
    this.idx = 0
    this.shownAfterWrong = false
  }
}
