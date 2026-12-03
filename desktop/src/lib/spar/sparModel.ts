/**
 * COACH-3 D/E: Spar's words and choices, kept apart from the screens so they are testable without the sidecar: the
 * card's time controls and strength line, the game's breadcrumb and aside line, the end panel's rows, the fallback
 * line, "Your Spar games" rows. The screens are `coach/SparCard.svelte` and `play/PlayView.svelte`.
 */
import type { Color, SparEngine, SparGame, SparLevel, SparMoment, SparPlan } from '../api'
import { PLAY_TIME_CONTROLS, tcLabel, tcPgn } from '../play/playModel'

/** Spar's four time controls (C3Coach): 3+2, 5+0, 10+0, 15+10, as indexes into PLAY_TIME_CONTROLS */
export const SPAR_TCS: number[] = [
  [180, 2],
  [300, 0],
  [600, 0],
  [900, 10],
].map(([s, inc]) => PLAY_TIME_CONTROLS.findIndex((t) => t.initialS === s && t.incrementS === inc))
/** 5+0, as the mockup selects it */
export const SPAR_TC_DEFAULT = SPAR_TCS[1]

export type SparColor = Color | 'random'
export const SPAR_COLORS: { value: SparColor; label: string }[] = [
  { value: 'white', label: 'White' },
  { value: 'random', label: 'Random' },
  { value: 'black', label: 'Black' },
]
export const SPAR_STRENGTHS: { value: 'stronger' | 'equal'; label: string }[] = [
  { value: 'stronger', label: 'A little stronger' },
  { value: 'equal', label: 'Equal' },
]

/** What the card sends to Play: one Spar game's settings */
export interface SparConfig {
  opponent: 'coach' | 'humanlike'
  color: SparColor
  tc: number
  option: 'stronger' | 'equal' | 'rating'
  /** "all" or a Focus item's key (the coach only) */
  aim: string
  /** the aimed item's title ("Hanging pieces against you"); null for all */
  aimTitle: string | null
  /** Play's "Set a rating" (Maia's setting) */
  rating?: number
}

export function tcValue(i: number): string {
  return tcPgn(PLAY_TIME_CONTROLS[i])
}

/** "Starts at ≈1200 (your Chess.com blitz is 1034) and adjusts to your results." (the spec's words; N is where the next
 *  game starts, after any adjustment) */
export function strengthLine(plan: SparPlan | null, level: SparLevel | null): string {
  if (!plan || !level || plan.shown == null) return 'Adjusts to your results.'
  return `Starts at ≈${plan.shown} (${level.sentence}) and adjusts to your results.`
}

/** Play's Humanlike panel: "≈1200 to start (your Chess.com blitz is 1034); it adjusts to your results." (C3Play) */
export function humanlikeStrengthLine(plan: SparPlan | null, level: SparLevel | null): string {
  if (!plan || !level || plan.shown == null) return 'It adjusts to your results.'
  return `≈${plan.shown} to start (${level.sentence}); it adjusts to your results.`
}

/** The user's rating in his strip: his Chess.com rating at the time control, or the ChessGoals conversion from Lichess
 *  with "≈" (ruling 7); nothing when none is linked */
export function ratingText(level: SparLevel | null): number | string | null {
  if (!level || level.shown == null) return null
  return level.approx ? `≈${level.shown}` : level.shown
}

/** Aim at's label for a Focus item (C3Coach: "Loose pieces", "Mates in one", "Loose pieces you could have won"): its title without
 *  "against you" */
export function aimLabel(title: string): string {
  // FIX-1 C: the chance items' titles (FIX-1 B: "<theme> you could have played") made the row wrap; the chip says it
  // short ("Your discovered attacks"), the button's title keeps the whole name
  const played = / you could have played$/.exec(title)
  if (played) return 'Your ' + title.slice(0, played.index).charAt(0).toLowerCase() + title.slice(1, played.index)
  return title.replace(/ against you$/, '').replace(/ you could have won$/, ' to win')
}

/** "all your weak spots", or the item's title in lower case */
export function aimWords(aimTitle: string | null): string {
  return aimTitle ? aimTitle.charAt(0).toLowerCase() + aimTitle.slice(1) : 'all your weak spots'
}

/** The aside's line under the opening: "C60 · Spar, aiming at all your weak spots" (C3Over) */
export function sparSub(eco: string | null, aimTitle: string | null): string {
  return `${eco ? eco + ' · ' : ''}Spar, aiming at ${aimWords(aimTitle)}`
}

/** The breadcrumb's title: "Spar" and the time control ("Coach / Spar 5+0") */
export function sparCrumb(tc: number): string {
  return `Spar ${tcLabel(PLAY_TIME_CONTROLS[tc])}`
}

/** Stockfish's weakest setting (UCI_Elo; spar_game.UCI_ELO_MIN): a target under it is played at it */
export const STOCKFISH_ELO_MIN = 1320

/** When Stockfish plays in Maia's place: the line saying so, and why. FIX-1 C4 (APPROVED 2026-12-02): "at the same
 *  strength" only when Stockfish's weakest setting reaches the *target* (the plan's, Lichess scale, as the sidecar sets
 *  UCI_Elo to it); under it, that it plays as weak as it can, which is stronger than *who* would be; no target known, no
 *  claim about the strength. */
export function fallbackLine(engine: SparEngine | null, target: number | null = null, who = 'the coach'): string | null {
  if (!engine || engine.engine !== 'stockfish') return null
  const strength =
    target == null
      ? ''
      : target >= STOCKFISH_ELO_MIN
        ? ', at the same strength'
        : `, as weak as it can play, which is still stronger than ${who} would be`
  return `Stockfish plays this game in the humanlike model's place${strength}. ${engine.reason ?? ''}`.trim()
}

/** The end panel's rows: "Move 16" | "a loose knight on g5" | "caught" / "missed, now in Practice" (C3Over) */
export function momentRows(ms: SparMoment[] | undefined): { key: string; move: string; what: string; outcome: string; caught: boolean }[] {
  return (ms ?? []).map((m) => ({
    key: `${m.ply}:${m.item}`,
    move: m.moveNumber != null ? `Move ${m.moveNumber}` : m.label,
    // FIX-1 C2: a chance is what the coach left him, counted as set up ("It left you a fork: you found it")
    what: m.item.startsWith('chance:') ? `It left you ${m.what}` : m.what,
    outcome:
      m.outcome === 'caught'
        ? m.item.startsWith('chance:') ? 'you found it' : 'caught'
        : m.practice ? 'missed, now in Practice' : 'missed',
    caught: m.outcome === 'caught',
  }))
}

/** "Your Spar games": a row each, newest first */
export function sparGameRow(g: SparGame): { date: string; result: string; strength: string; moments: string } {
  const d = new Date(g.playedAt.replace(' ', 'T'))
  const date = Number.isNaN(d.getTime()) ? g.playedAt.slice(0, 10) : d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })
  const result = g.score === 1 ? 'Won' : g.score === 0 ? 'Lost' : g.score === 0.5 ? 'Drawn' : 'Unfinished'
  const strength = g.option === 'rating' ? `Maia ${g.label}` : g.shown != null ? `≈${g.shown}` : `Maia ${g.label}`
  const moments = g.moments === 0 ? 'No moments' : `${g.caught} of ${g.moments} caught`
  return { date, result, strength, moments }
}

/** Play's Humanlike strengths (C3Play): Set a rating is Maia's own setting, labelled so */
export const HUMAN_STRENGTHS: { value: 'stronger' | 'equal' | 'rating'; label: string }[] = [
  { value: 'stronger', label: 'A little stronger' },
  { value: 'equal', label: 'Equal' },
  { value: 'rating', label: 'Set a rating' },
]
/** Maia's labels (spar_strength.LABEL_MIN, LABEL_MAX) */
export const RATING_MIN = 600
export const RATING_MAX = 2600

/** Play's remembered Humanlike settings (and whether Humanlike was the opponent last time) */
export function readHumanPrefs(raw: string | null): {
  opponent: 'stockfish' | 'humanlike'
  color: SparColor
  option: 'stronger' | 'equal' | 'rating'
  rating: number | null
} {
  let p: Record<string, unknown> = {}
  try {
    p = raw ? (JSON.parse(raw) as Record<string, unknown>) : {}
  } catch {
    p = {}
  }
  const r = Number(p.rating)
  return {
    opponent: p.opponent === 'humanlike' ? 'humanlike' : 'stockfish',
    color: p.color === 'white' || p.color === 'black' ? p.color : 'random',
    option: p.option === 'equal' || p.option === 'rating' ? p.option : 'stronger',
    rating: p.rating != null && Number.isFinite(r) ? Math.max(RATING_MIN, Math.min(RATING_MAX, Math.round(r / 100) * 100)) : null,
  }
}

/** Play's Humanlike option (C3Play) */
export const HUMANLIKE_SENTENCE = 'Humanlike plays the moves people at that level play, mistakes included.'

/** The card's empty "Your Spar games" (C3Coach) */
export const NO_SPAR_GAMES = 'No Spar games yet. Each one is saved to Games as a Coach game, kept out of Insights, with its report.'
/** Under the end panel (C3Over) */
export const SPAR_SAVED = 'Saved to Games as a Coach game, kept out of Insights.'

/** COACH-3: the opponent of a game played here, from its source and the PGN's name for the other side: Humanlike or Coach as
 *  the PGN says, else Stockfish (a local game) or Coach (a Spar game); null for a game from Chess.com or Lichess (its own name) */
export function hereOpponent(source: string | null | undefined, name: string | null | undefined): string | null {
  if (source !== 'local' && source !== 'coach') return null
  if (name === 'Humanlike' || name === 'Coach') return name
  return source === 'coach' ? 'Coach' : 'Stockfish'
}
