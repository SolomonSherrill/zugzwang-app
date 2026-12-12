/**
 * FIX-1 E (owner, 2026-12-02: "i want my friends to use the app because they like it"; "what about showing them around the
 * app? like a tutorial? is that weird", "yeah sure"): the first impression's words and rules, pure so they are tested in
 * Node. The welcome screen on a new install, the walkthrough while the games analyse, the one-time hints, and the words
 * of Settings → Backups. App texts only: nothing here says anything about chess.
 */
import type { BackupInfo, SyncProgressEvent } from '../api'
import { PLATFORM } from '../platform'

/** localStorage: the welcome screen has been answered (Continue or Skip); never shown again after */
export const WELCOME_KEY = 'zugzwang-welcome'
/** localStorage: the one-time hints, on for a new install (and after "Show me around again"), and those dismissed */
export const HINTS_KEY = 'zugzwang-hints'

/** A new install: no account linked, no games, and the welcome never answered. */
export function isNewInstall(s: { hasAccount: boolean; games: number; welcomed: boolean }): boolean {
  return !s.hasAccount && s.games === 0 && !s.welcomed
}

export type TourRoute = 'games' | 'coach' | 'trainer' | 'play' | 'puzzles'
export interface TourCard {
  id: string
  title: string
  text: string
  /** where "Try it" goes */
  route: TourRoute
}

/** The walkthrough's cards, in order. Openings only where the build shows Openings; friends only where it shows Friends. */
export function tourCards(o: { trainer: boolean; friends: boolean; web?: boolean }): TourCard[] {
  // WEB-1 E (the checker's round 8): the website's walkthrough is its own screens: no Focus, Spar, Openings or Play there
  if (o.web ?? PLATFORM === 'web')
    return [
      {
        id: 'reports',
        title: 'Your game reviews',
        text: 'Bring in your games from Chess.com or Lichess. A game is reviewed when you ask; its review shows the moments that decided it.',
        route: 'games',
      },
      {
        id: 'coach',
        title: 'Practice',
        text: 'The moments you missed in your reviewed games come back here, to play again until you find them.',
        route: 'coach',
      },
      { id: 'puzzles', title: 'Puzzles', text: 'Rated puzzles, chosen near your puzzle rating.', route: 'puzzles' },
    ]
  return [
    {
      id: 'reports',
      title: 'Your game reports',
      text: 'Each game you bring in is analysed. Its report shows the moments that decided it, and you can try each one again.',
      route: 'games',
    },
    {
      id: 'coach',
      title: 'The coach',
      text: 'Focus names what costs you most across your games. Practice drills those positions, and Spar plays them out against a humanlike opponent.',
      route: 'coach',
    },
    ...(o.trainer
      ? [{
          id: 'openings',
          title: 'Openings',
          text: 'Build a repertoire from the opening book and train its lines until you know them.',
          route: 'trainer' as TourRoute,
        }]
      : []),
    {
      id: 'play',
      title: 'Playing',
      text: o.friends
        ? 'Play Stockfish at the level you choose, Humanlike, which plays like a person, or your friends.'
        : 'Play Stockfish at the level you choose, or Humanlike, which plays like a person.',
      route: 'play',
    },
  ]
}

export type HintRoute = 'coach' | 'trainer' | 'analysis' | 'insights' | 'puzzles'
export interface Hint {
  /** what the section is for */
  text: string
  /** the one thing to try */
  tryText: string
}
export const HINTS: Record<HintRoute, Hint> = {
  coach: { text: 'The coach reads your analysed games and picks what to work on.', tryText: 'Once it has, press "Practise" under Focus.' },
  trainer: { text: 'Openings trains your repertoire line by line.', tryText: 'Open an opening in Explore and press "Train this opening".' },
  analysis: { text: 'Analysis is a board of your own, with the engine’s lines as you move.', tryText: 'Make a move on the board and watch the lines change.' },
  insights: { text: 'Insights shows what your analysed games have in common.', tryText: 'Once a pattern shows, open it to see the moves behind it.' },
  puzzles: { text: 'Puzzles are rated and chosen near your puzzle rating.', tryText: 'Press "Start rated" (on a new install, "Download puzzles from Lichess" comes first).' },
}

export interface HintsState {
  on: boolean
  seen: HintRoute[]
}
export function readHints(raw: string | null): HintsState {
  try {
    const v = JSON.parse(raw ?? '{}') as Partial<HintsState>
    return {
      on: v.on === true,
      seen: Array.isArray(v.seen) ? v.seen.filter((s): s is HintRoute => typeof s === 'string' && s in HINTS) : [],
    }
  } catch {
    return { on: false, seen: [] }
  }
}
/** Each "one thing to try" is true on a new install (the only installs that get hints) as on a full one: Coach's
 *  Practise once a focus holds ("Still learning your games" before), Openings' "Train this opening" on an opening's page
 *  (Explore opens first), Analysis' board, Insights' patterns once one clears the bar, and Puzzles' Start rated after the
 *  one download (FIX-1 checker E, rounds 1 and 2). */
/** The hint to show on *route*, or null: hints on, a section with one, not dismissed. */
/** WEB-1 E (the checker's round 8): the website's Practice has no Focus */
const WEB_HINTS: Partial<Record<HintRoute, Hint>> = {
  coach: { text: 'Practice brings back the moments you missed in your reviewed games.', tryText: 'Review a game in Games, then come back here.' },
  puzzles: { text: 'Puzzles are rated and chosen near your puzzle rating.', tryText: 'Press "Start rated".' },
}
export function hintFor(route: string, s: HintsState, web: boolean = PLATFORM === 'web'): (Hint & { route: HintRoute }) | null {
  if (!s.on || !(route in HINTS)) return null
  const r = route as HintRoute
  if (web && !WEB_HINTS[r]) return null
  return s.seen.includes(r) ? null : { ...(web ? WEB_HINTS[r]! : HINTS[r]), route: r }
}
export function dismiss(s: HintsState, r: HintRoute): HintsState {
  return s.seen.includes(r) ? s : { ...s, seen: [...s.seen, r] }
}

/** The walkthrough's progress line, from the sync's last progress event. */
export function tourProgressText(p: SyncProgressEvent | null, sources: string[]): string {
  const site = (s?: string | null) => (s === 'chesscom' ? 'Chess.com' : s === 'lichess' ? 'Lichess' : '')
  if (!p || p.phase === 'fetching') {
    const name = site(p?.source) || (sources.length === 1 ? site(sources[0]) : '')
    return `Bringing in your games${name ? ` from ${name}` : ''}…`
  }
  const ing = PLATFORM === 'web' ? 'Reviewing' : 'Analysing'
  if (!p.total) return `${ing} your games…`
  // the sidebar's activity line's words, so the two read the same ("analysing 2 of 6 games")
  return `${ing} ${p.done.toLocaleString('en-US')} of ${p.total.toLocaleString('en-US')} ${p.total === 1 ? 'game' : 'games'}`
}

// ── Settings → Backups ────────────────────────────────────────────────────────

export const BACKUP_KIND: Record<BackupInfo['kind'], string> = {
  weekly: 'weekly',
  update: 'before an update',
  manual: 'made by you',
  restore: 'before a restore',
  import: 'before an import',
  other: 'made outside the app',
}

export function sizeText(bytes: number): string {
  if (bytes >= 1e9) return `${(bytes / 1e9).toFixed(1)} GB`
  if (bytes >= 1e6) return `${Math.round(bytes / 1e6)} MB`
  return `${Math.max(1, Math.round(bytes / 1e3))} KB`
}

/** "YYYY-MM-DDTHH:MM:SS", local time, as a Date (null when it does not read) */
export function backupDate(at: string): Date | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})$/.exec(at)
  return m ? new Date(+m[1], +m[2] - 1, +m[3], +m[4], +m[5], +m[6]) : null
}
