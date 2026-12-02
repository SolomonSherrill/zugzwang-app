/**
 * The opening trainer's words and options (UI-BUILD-2 E3; DESIGN.md rulings 18, 21 and ruling 9
 * of 2026-11-20, third). Pure, so it can be tested.
 */
import { Chess } from 'chess.js'
import {
  TRAINER_DIFFICULTY_PRESETS, type Color, type TrainerFamilySummary, type TrainerLineProgress, type TrainerLineSchedule, type TrainerSchedule,
  type TrainerState,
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
  // OPEN-6 D2 (T3Train): when to review next shows with the result ("Clean: next review in 3 days (4 Dec)")
  const next = after.state === 'due' ? 'due today' : `next review ${nextDue(after)}`
  if (mode === 'learn') {
    if (before.state === 'new') return 'Learning, due tomorrow: its first test shows whether it stuck.'
    return `${stateWord(after.state)}, ${next}. Learn never moves a line's date later.`
  }
  if (errors > 0) {
    const what = [`${errors} wrong ${errors === 1 ? 'move' : 'moves'}`, hints ? `${hints} ${hints === 1 ? 'hint' : 'hints'}` : '']
      .filter(Boolean).join(' and ')
    return `${what[0].toUpperCase()}${what.slice(1)}: the line comes back tomorrow.`
  }
  // TRAINER-2 E1 (owner, 2026-12-01; the schedule's rule, version 2): a hint alone is "hard": the interval stays
  if (hints > 0) {
    const what = `${hints} ${hints === 1 ? 'hint' : 'hints'}`
    if (before.state !== 'new' && before.state !== 'due') return `${what[0].toUpperCase()}${what.slice(1)}, before its date: the interval stays; ${next}.`
    return `${what[0].toUpperCase()}${what.slice(1)}: counted as hard, the interval stays; ${next}.`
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


// ── TRAINER-2: lines past their names (DESIGN.md "TRAINER-2") ─────────────────────────────────────────────────

/** A share of games as the lists show it: "18%", "5.5%", "0.4%" (one decimal under 10 %). */
export function pctText(share: number | null | undefined): string {
  if (share === null || share === undefined) return ''
  const p = share * 100
  if (p >= 10) return `${Math.round(p)}%`
  return `${(Math.round(p * 10) / 10).toLocaleString('en-US', { maximumFractionDigits: 1 })}%`
}

/** The move number a ply (0-based from the start) belongs to. */
export function moveOfPly(ply: number): number {
  return Math.floor(ply / 2) + 1
}

/** "4… Bc5" / "5. c3": ply *i* of a line from the start position. */
export function stepLabel(i: number, san: string): string {
  return plyLabel(moveOfPly(i), i % 2 === 0, san)
}

/** B8: "Common mistake at move 6", or null. */
export function mistakeBadge(l: { mistakePly?: number | null }): string | null {
  return l.mistakePly === null || l.mistakePly === undefined ? null : `Common mistake at move ${moveOfPly(l.mistakePly)}`
}

/** The selected line's moves in two parts: what the name covers, and the rest (numbered from the start). */
export function namedParts(l: { uci: string[]; named?: number }): { named: string; rest: string } {
  const all = movesText(l.uci)
  const n = Math.min(l.named ?? l.uci.length, l.uci.length)
  if (n >= l.uci.length) return { named: all, rest: '' }
  const head = movesText(l.uci.slice(0, n))
  return { named: head, rest: all.slice(head.length).trim() }
}

/** "10 moves. The name covers 3; after that, your moves are what elite players play and Black's are the most common at
 *  your level." (T2Opening), from the line's steps. */
export function lineNote(l: { uci: string[]; named?: number; steps?: { side: string; part: string; source: string }[] },
  color: Color, replies: 'level' | 'elite' = 'level'): string {
  const moves = fullMoves(l.uci.length)
  const named = fullMoves(Math.min(l.named ?? l.uci.length, l.uci.length))
  const head = `${moves} ${moves === 1 ? 'move' : 'moves'}.`
  if ((l.named ?? l.uci.length) >= l.uci.length) return `${head} The line is its name's moves.`
  const ext = (l.steps ?? []).filter((s) => s.part === 'line')
  const yours = new Set(ext.filter((s) => s.side === 'you').map((s) => s.source))
  const theirs = new Set(ext.filter((s) => s.side === 'opp').map((s) => s.source))
  const opp = color === 'white' ? 'Black' : 'White'
  const yourWords = yours.has('choice') ? 'your moves are your own choices where you made one, else what elite players play'
    : yours.has('strong') || yours.has('engine') ? 'your moves are what elite players play, then strong Lichess players or the engine'
      : 'your moves are what elite players play'
  const theirWords = theirs.has('level') && replies === 'level' ? `${opp}'s are the most common at your level`
    : `${opp}'s are what strong players play`
  return `${head} The name covers ${named}; after that, ${yourWords} and ${theirWords}.`
}

/** B5, B6: what Learn says about the opponent's move just played (its step at ply *i*). */
export function replyInfo(step: { san: string; side: string; share?: number | null; others?: { san: string; share: number }[];
  strong?: { san: string; share: number } | null; mistake?: boolean | null; source: string }, i: number, color: Color):
  { lead: string; also: string; strong: string; mistake: string } | null {
  if (step.side !== 'opp') return null
  const opp = color === 'white' ? 'Black' : 'White'
  const label = stepLabel(i, step.san)
  const lead = step.source === 'level' && step.share
    ? `${label} is the most common reply at your level (${pctText(step.share)}).`
    : step.source === 'elite' ? `${label} is what strong players play most here.` : `${label} is the name's move.`
  const also = step.others?.length
    ? `Also at your level: ${step.others.map((o) => `${stepLabel(i, o.san)} ${pctText(o.share)}`).join(' · ')}.` : ''
  const strong = step.strong && step.source !== 'elite' ? `Strong players: ${stepLabel(i, step.strong.san)} ${pctText(step.strong.share)}.` : ''
  // the step's flag is set only where the line plays the most common reply at the user's level (trainer_lines.extend)
  const mistake = step.mistake ? `${opp}'s most common reply here is a mistake; this is how to punish it.` : ''
  return { lead, also, strong, mistake }
}


// ── TRAINER-2 C: progress per opening (DESIGN.md "TRAINER-2", the coverage rule) ─────────────────────────────

/** "Covers 62% of games at your level" (else, with no level files, "of strong players' games"). */
export function coverHeadline(p: { covered: number }, levelInstalled = true): string {
  return `Covers ${pctText(p.covered)} of ${levelInstalled ? 'games at your level' : "strong players' games"}`
}

/** "12 of 31 lines learned · 3 learning". */
export function countLine(p: { lines: number; learned: number; learning: number }): string {
  return `${p.learned} of ${p.lines} ${p.lines === 1 ? 'line' : 'lines'} learned${p.learning ? ` · ${p.learning} learning` : ''}`
}

/** The lobby's Progress cell (T2Lobby): "0% covered · 0 of 25 learned · 1 due". */
export function lobbyProgress(p: { covered: number; lines: number; learned: number; due: number }): string {
  return `${pctText(p.covered)} covered · ${p.learned} of ${p.lines} learned${p.due ? ` · ${p.due} due` : ''}`
}

/** "Your level: Lichess blitz ~1450" (the placement's rating, to 50), or the bands' label. */
export function levelText(level: { label: string; installed: boolean; rating: number | null } | undefined): string {
  if (!level) return ''
  if (!level.installed) return 'Your level: not downloaded (Analysis → Explorer); strong players\' games meanwhile'
  const speed = /Lichess (\w+)/.exec(level.label)?.[1]
  if (level.rating && speed) return `Your level: Lichess ${speed} ~${Math.round(level.rating / 50) * 50}`
  return `Your level: ${level.label}`
}


// ── TRAINER-2 D: Train this opening (DESIGN.md "TRAINER-2") ──────────────────────────────────────────────────

export interface OpeningItem {
  eco: string
  name: string
  /** due lines are reviewed (a Test of the line, scored, its schedule moved); lines not yet learned (New, or Learning and
   *  not due) are learned (both passes) */
  mode: 'review' | 'learn'
}

/** "Train this opening"'s order: the due lines first, the oldest due first (then the most played), then the lines not yet
 *  learned (New, or Learning and not due), the most played first; Learned lines not due wait for their date; lines done in
 *  this session (*done*, "eco|name") are skipped. The order of the opening's lines list is unchanged. */
export function openingQueue(
  lines: { eco: string; name: string; weight?: number; schedule?: TrainerLineSchedule }[],
  color: Color,
  done: Set<string> = new Set(),
): OpeningItem[] {
  const s = (l: { schedule?: TrainerLineSchedule }) => l.schedule?.[color] ?? NEW_SCHEDULE
  const open = lines.filter((l) => !done.has(`${l.eco}|${l.name}`))
  const due = open.filter((l) => s(l).state === 'due')
    .sort((a, b) => (s(a).dueOn ?? '').localeCompare(s(b).dueOn ?? '') || (b.weight ?? 0) - (a.weight ?? 0))
  const fresh = open.filter((l) => s(l).state === 'new' || s(l).state === 'learning').sort((a, b) => (b.weight ?? 0) - (a.weight ?? 0))
  return [
    ...due.map((l) => ({ eco: l.eco, name: l.name, mode: 'review' as const })),
    ...fresh.map((l) => ({ eco: l.eco, name: l.name, mode: 'learn' as const })),
  ]
}

/** One queue item in words: "Berlin Defense, due since 30 Nov" / "Morphy Defense, new, 18% of games". */
export function itemText(
  item: OpeningItem,
  lines: { eco: string; name: string; weight?: number; schedule?: TrainerLineSchedule }[],
  family: string,
  color: Color,
): string {
  const l = lines.find((x) => x.eco === item.eco && x.name === item.name)
  const name = shortName(family, item.name)
  if (!l) return name
  if (item.mode === 'review') return `${name}, due ${dueWhen(l.schedule?.[color] ?? NEW_SCHEDULE)}`
  const st = (l.schedule?.[color] ?? NEW_SCHEDULE).state === 'learning' ? 'learning' : 'new'
  return `${name}, ${st}${l.weight !== undefined ? `, ${pctText(l.weight)} of games` : ''}`
}

/** T2Opening: "Next: Berlin Defense, due since 30 Nov. Then Morphy Defense, new, 18% of games." */
export function nextText(
  queue: OpeningItem[],
  lines: { eco: string; name: string; weight?: number; schedule?: TrainerLineSchedule }[],
  family: string,
  color: Color,
): string {
  if (!queue.length) return 'Every line is learned or waiting for its date.'
  const first = `Next: ${itemText(queue[0], lines, family, color)}.`
  return queue[1] ? `${first} Then ${itemText(queue[1], lines, family, color)}.` : first
}

/** A queue item's name and the rest, apart (the name bold in T2Opening's Next and T2Train's Up next). */
export function itemParts(
  item: OpeningItem,
  lines: { eco: string; name: string; weight?: number; schedule?: TrainerLineSchedule }[],
  family: string,
  color: Color,
): { name: string; rest: string } {
  const full = itemText(item, lines, family, color)
  const name = shortName(family, item.name)
  return { name, rest: full.slice(name.length).replace(/^, /, '') }
}

const LADDER_DAYS = [1, 3, 7, 14, 30, 60, 120]
/** T2Train's "If clean": what a clean run on its date does ("Next in 3 days"); a new line: "Due tomorrow". */
export function ifClean(s: TrainerSchedule): string {
  if (s.state === 'new' || s.intervalDays === null) return 'Due tomorrow'
  if (s.state !== 'due') return 'Interval stays'
  const i = LADDER_DAYS.indexOf(s.intervalDays)
  const n = LADDER_DAYS[Math.min(i + 1, LADDER_DAYS.length - 1)] ?? s.intervalDays
  return `Next in ${n} days`
}
