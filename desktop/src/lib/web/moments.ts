/** WEB-1 E (WEB.md "WEB-1", E; the design's "The first screen's moment"): a curated moment for the website's first screen, from
 *  the app's full review (desktop Stockfish 18, the sentence kinds that passed his reads), precomputed into moments.json by
 *  tools/web1/moments.py. The site ships with his picks only: until he has read the candidates the set is empty and the first
 *  screen shows none. */
import data from './moments.json'

export interface Moment {
  id: string
  /** where the game is from, without names (CC0 Lichess games) or the classic's own title */
  source: string
  /** the position before the move, and the move */
  fenBefore: string
  fenAfter: string
  san: string
  /** "16... Nc3" */
  moveText: string
  uci: string
  /** the app's label for the move: brilliant, great, best, … */
  label: string
  /** the why-now sentence, from a kind that passed his reads */
  sentence: string
  /** the engine's line after the move, in SAN */
  line: string[]
  /** the evaluation before and after, White's view, in pawns (the swing; the card shows it from the mover's side) */
  evalBefore: number | null
  evalAfter: number | null
  /** Maia's share of players at each rating who find the move (0..1), by rating */
  find: Record<string, number>
  /** WEB-1 F (addendum point 6): the why-now marks the app's card draws on the board after the move, as move_why_now gives them:
   *  their last move (the grey arrow, null where it adds nothing), the tactic's pieces (red), the square that changed (yellow),
   *  his checks (from, to). Absent on a moment computed before them. */
  marks?: WhyNowBoardMarks
}

export interface WhyNowBoardMarks {
  their: string | null
  red: string[]
  yellow: string | null
  check: [string, string][]
}

/** WEB-1 F (point 6): the swing from the mover's side, as the card's board faces the mover: (before, after) in pawns, or null */
export function moverSwing(m: Pick<Moment, 'evalBefore' | 'evalAfter' | 'fenBefore'>): [number, number] | null {
  if (m.evalBefore == null || m.evalAfter == null) return null
  const s = m.fenBefore.split(' ')[1] === 'b' ? -1 : 1
  return [s * m.evalBefore, s * m.evalAfter]
}

export const MOMENTS: Moment[] = (data as { moments: Moment[] }).moments

/** A moment at random, never the one shown just before (Show another). */
export function pickMoment(list: readonly Moment[], previous: string | null, rnd: () => number = Math.random): Moment | null {
  if (list.length === 0) return null
  const pool = list.length > 1 && previous ? list.filter((m) => m.id !== previous) : list
  return pool[Math.floor(rnd() * pool.length) % pool.length]
}

/** "In the app: 14 in 100 players rated 1500 find this" at the rating nearest *rating* (1500 when none is known). */
export function findLine(m: Pick<Moment, 'find'>, rating: number | null = null): string | null {
  const keys = Object.keys(m.find).map(Number).filter((k) => Number.isFinite(k)).sort((a, b) => a - b)
  if (keys.length === 0) return null
  const share = (k: number) => Math.round(m.find[String(k)] * 100)
  if (rating !== null) {
    const at = keys.reduce((best, k) => (Math.abs(k - rating) < Math.abs(best - rating) ? k : best), keys[0])
    return `In the app: ${share(at)} in 100 players at your level (${at}) find this`
  }
  // a first visit does not know the visitor's level: each level the app measured, so they find theirs
  return `In the app: how many players at your level find this: ${keys.map((k) => `${share(k)} in 100 at ${k}`).join(', ')}`
}
