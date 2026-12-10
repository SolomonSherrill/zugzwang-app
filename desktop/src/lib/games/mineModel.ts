/**
 * UX-2 C, "This is my game" (DESIGN.md "UX-2" C): whether a pasted game is his, before it is imported. Set on by itself when
 * White's or Black's PGN header is one of his linked usernames (Chess.com, Lichess; compared without case, spaces trimmed),
 * off otherwise; the sidecar matches again on import (with his former handles too) and stores the choice per game
 * (`games.mine`). Review's switch changes it later.
 */
import type { Color } from '../api'
import { firstGame } from './positionModel'

/** The White and Black headers of a PGN's first game (null when absent or "?"). */
export function pgnPlayers(pgn: string): { white: string | null; black: string | null } {
  const head = firstGame(pgn)
  const tag = (name: string) => {
    const m = new RegExp('^\\s*\\[' + name + '\\s+"([^"]*)"\\s*\\]', 'm').exec(head)
    const v = m ? m[1].trim() : ''
    return v && v !== '?' ? v : null
  }
  return { white: tag('White'), black: tag('Black') }
}

/** The side one of *usernames* plays in the PGN's first game, or null: no linked username, no match, or both sides (a game
 *  between two of his own names says nothing about which side was his). */
export function nameMatch(pgn: string, usernames: readonly string[]): Color | null {
  const wanted = new Set(usernames.map((u) => u.trim().toLowerCase()).filter((u) => u.length > 0))
  if (wanted.size === 0) return null
  const { white, black } = pgnPlayers(pgn)
  const w = !!white && wanted.has(white.toLowerCase())
  const b = !!black && wanted.has(black.toLowerCase())
  if (w && b) return null
  return w ? 'white' : b ? 'black' : null
}

/** His linked usernames (Settings → Accounts), the empty ones left out. */
export function linkedUsernames(a: { lichess: string; chesscom: string }): string[] {
  return [a.lichess, a.chesscom].map((u) => u.trim()).filter((u) => u.length > 0)
}

/** The dialog's state of the switch: his or not, his side (the match's, or the one he chose), and whether it must ask. */
export interface MineState {
  mine: boolean
  side: Color | null
  /** the name match's side (null: none) */
  matched: Color | null
}

/** The switch's state for a pasted game: on with the matched side when a name matches, else off. */
export function initialMine(pgn: string, usernames: readonly string[]): MineState {
  const matched = nameMatch(pgn, usernames)
  return { mine: matched !== null, side: matched, matched }
}

/** On with no side known: the dialog asks "Which side was yours?" and waits for the answer. */
export const asksSide = (s: MineState) => s.mine && s.side === null

/** What the import is told: the switch's value, and his side when it is on (the match's or the one he chose; off: none). */
export function choiceOf(s: MineState): { mine: boolean; side: Color | null } {
  return { mine: s.mine, side: s.mine ? s.side : null }
}
