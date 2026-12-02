/**
 * OPEN-6 C (DESIGN.md "OPEN-6"; drawings O6Repertoire, O6Explore): the Openings tabs' rules, pure so they test in Node.
 * The counts come from the sidecar (`repertoire`, `openings_explore`; zugzwang/core/repertoire.py); the scores, filters and
 * sorts are worked out here.
 */
import type { Color, ExploreOpening, RepertoireCard, RepertoireGap, RepertoirePayload } from '../api'

export type OpeningsTab = 'repertoire' | 'explore'
export type ExploreSort = 'played' | 'score' | 'yours' | 'name'
export type FirstMove = 'all' | 'e4' | 'd4' | 'other'

/** Openings opens on Your repertoire once an opening is saved, on Explore while it is empty (approved 2026-12-01). */
export function initialTab(p: Pick<RepertoirePayload, 'saved'> | null): OpeningsTab {
  return p && p.saved.white.length + p.saved.black.length > 0 ? 'repertoire' : 'explore'
}

export const pctText = (x: number) => `${Math.round(x * 100)}%`
/** A score as the drawing writes it: one decimal ("49.5%"). */
export const scoreText = (x: number) => `${(x * 100).toFixed(1)}%`
export const count = (n: number) => n.toLocaleString('en-US')

/** "1.84M games", "417k games", "3,201 games" (the drawing's style). */
export function gamesText(n: number): string {
  if (n >= 1e6) return `${(n / 1e6).toFixed(2)}M games`
  if (n >= 1e4) return `${Math.round(n / 1000).toLocaleString('en-US')}k games`
  return `${count(n)} ${n === 1 ? 'game' : 'games'}`
}

/** "N% covered · M of N lines learned" (TRAINER-2's coverage). */
export function coverText(c: Pick<RepertoireCard, 'progress'>): string {
  const p = c.progress
  return `${pctText(p.covered)} covered · ${p.learned} of ${p.lines} ${p.lines === 1 ? 'line' : 'lines'} learned`
}

/** "3 learning · 3 due", "1 learning · due 3 Dec", "Not started" (what is learning and due). */
export function stateText(c: Pick<RepertoireCard, 'progress' | 'nextDue'>, today: string): { learning: string; due: string | null } {
  const p = c.progress
  const learning = p.learning ? `${p.learning} learning` : p.learned ? `${p.learned} learned` : 'Not started'
  if (p.due) return { learning, due: `${p.due} due` }
  if (c.nextDue && c.nextDue > today) return { learning, due: `due ${shortDate(c.nextDue)}` }
  return { learning, due: null }
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
/** "3 Dec" from "2026-12-03". */
export function shortDate(iso: string): string {
  const [, m, d] = iso.split('-').map(Number)
  return `${d} ${MONTHS[m - 1]}`
}

/** The opening's own name for a line ("Austrian Defense" for "Queen's Gambit Declined: Austrian Defense"). */
export function lineShort(family: string, name: string): string {
  const i = name.indexOf(':')
  return i >= 0 && name.slice(0, i).trim() === family ? name.slice(i + 1).trim() : name === family ? 'Main line' : name
}

/** The Due today strip: "3 lines: Queen's Gambit Declined (Austrian Defense, Normal Defense, Three Knights Variation)". */
export function dueText(due: RepertoirePayload['due']): string {
  const by = new Map<string, string[]>()
  for (const l of due.lines) by.set(l.family, [...(by.get(l.family) ?? []), lineShort(l.family, l.name)])
  const parts = [...by].map(([f, names]) => `${f} (${names.join(', ')})`)
  return `${due.count === 1 ? 'line' : 'lines'}: ${parts.join('; ')}`
}

/** A gap row's second line: "after 1.e4 · 207 of your games", as Black "1,109 of your games · you usually reply 1…e5
 *  (650) or 1…c5 (215)". */
export function gapSub(g: RepertoireGap): string {
  const parts = [g.after, `${count(g.games)} of your games`]
  if (g.replies.length)
    parts.push(`you usually reply ${g.replies.map((r) => `${r.move} (${count(r.games)})`).join(' or ')}`)
  return parts.filter(Boolean).join(' · ')
}

/** "1 more: 1…d6 after 1.e4 (81 games)" (the rows past the six, in one line). */
export function moreText(more: RepertoireGap[]): string | null {
  if (!more.length) return null
  return `${more.length} more: ${more.map((g) => `${g.move}${g.after ? ` ${g.after}` : ''} (${count(g.games)} games)`).join(', ')}`
}

// ── Explore ──────────────────────────────────────────────────────────────────

/** "At your level": the score of the colour played, over the "Your level" files' games at the defining move (wins plus
 *  half the draws); null while the files are not downloaded or no game played it. */
export function levelScore(o: Pick<ExploreOpening, 'level'>, color: Color): number | null {
  const l = o.level
  if (!l || !l.games) return null
  const white = (l.white + l.draws / 2) / l.games
  return color === 'white' ? white : 1 - white
}

/** "You": the user's score with it in that colour, from `min` games (null under it). */
export function yourScore(o: Pick<ExploreOpening, 'you'>, color: Color, min: number): number | null {
  const y = o.you[color]
  if (!y || y.games < min) return null
  return (y.wins + y.draws / 2) / y.games
}

/** Whether an opening's defining moves pass through a position (Find one): they begin with its moves. */
export function passesThrough(o: Pick<ExploreOpening, 'uci'>, moves: string[]): boolean {
  return o.uci.length >= moves.length && moves.every((m, i) => o.uci[i] === m)
}

export interface ExploreFilter {
  color: Color
  first: FirstMove
  query: string
  /** Find one: the position (moves) the openings must pass through, in this colour */
  at?: string[] | null
}

function bare(s: string): string {
  return s.toLowerCase().replace(/\d+\.(\.\.)?\s*/g, '').replace(/\s+/g, ' ').trim()
}

/** The search: the name, an ECO code (in the opening's range) or the moves from the start. */
export function matches(o: Pick<ExploreOpening, 'name' | 'ecoLo' | 'ecoHi' | 'moves'>, query: string): boolean {
  const q = query.trim().toLowerCase()
  if (!q) return true
  if (o.name.toLowerCase().includes(q)) return true
  if (/^[a-e]\d{0,2}$/.test(q)) {
    const up = q.toUpperCase()
    return !(up.padEnd(3, '9') < o.ecoLo || up.padEnd(3, '0') > o.ecoHi)
  }
  return bare(o.moves).startsWith(bare(q)) && bare(q).length > 0
}

/** The openings shown: the colour's own (those it chooses), or with Find one every opening passing through the position;
 *  trainable ones only; then the first move and the search. */
export function exploreShown(all: ExploreOpening[], f: ExploreFilter): ExploreOpening[] {
  return all.filter(
    (o) =>
      o.available &&
      (f.at ? passesThrough(o, f.at) : o.side === f.color) &&
      (f.first === 'all' || o.firstMove === f.first) &&
      matches(o, f.query),
  )
}

/** Best score ranks the openings with at least this many games at your level; those with fewer follow (a score from a few
 *  thousand games is too loose to rank against millions: decided 2026-12-01, for the owner to confirm). */
export const BEST_MIN_GAMES = 10_000

/** The sorts: Most played (the book's weight), Best score (at your level; under BEST_MIN_GAMES games, then none, last), Your
 *  results (yours, openings under the minimum last), Name. Ties: the most played first. */
export function exploreSort(list: ExploreOpening[], sort: ExploreSort, color: Color, min: number): ExploreOpening[] {
  const byPlayed = (a: ExploreOpening, b: ExploreOpening) => b.popularity - a.popularity || a.name.localeCompare(b.name)
  const byScore = (f: (o: ExploreOpening) => number | null) => (a: ExploreOpening, b: ExploreOpening) => {
    const x = f(a)
    const y = f(b)
    if (x === null && y === null) return byPlayed(a, b)
    if (x === null) return 1
    if (y === null) return -1
    return y - x || byPlayed(a, b)
  }
  const out = list.slice()
  if (sort === 'name') return out.sort((a, b) => a.name.localeCompare(b.name))
  if (sort === 'score') {
    const ranked = (o: ExploreOpening) => (o.level?.games ?? 0) >= BEST_MIN_GAMES
    return out.sort((a, b) => Number(ranked(b)) - Number(ranked(a)) || byScore((o) => levelScore(o, color))(a, b))
  }
  if (sort === 'yours') return out.sort(byScore((o) => yourScore(o, color, min)))
  return out.sort(byPlayed)
}

/** A gap's position as one line of moves, for Find one's filter: "1.e4 c6" (1…c6 after 1.e4), "1.e4 e5 2.Nf3" (2.Nf3 after
 *  1.e4 e5), "1.e4". */
export function gapLine(g: Pick<RepertoireGap, 'move' | 'after'>): string {
  if (!g.after) return g.move
  const before = g.after.replace(/^after\s+/, '')
  return g.move.includes('…') ? `${before} ${g.move.replace(/^\d+…/, '')}` : `${before} ${g.move}`
}
