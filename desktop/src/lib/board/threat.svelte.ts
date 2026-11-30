/**
 * Show threat (BOARD-1 B8): a toggle that draws, as a red arrow, the move the opponent would play if it were their turn
 * (the sidecar's null-move search, `threat` → `threat_found`); off in check. Offered in Review, the analysis views
 * and Play against Stockfish; never in a game against a friend, a rated puzzle or the trainer. Answers are kept per FEN.
 */
import { Chess } from 'chess.js'
import { api, sidecar } from '../api'
import { uciArrow, type Mark } from './marks'

export interface ThreatFound {
  token: number
  fen: string
  uci: string | null
  san?: string
  reason?: 'check' | 'none'
  error?: string
}

/** The side to move is in check: no null move, so no threat is shown. */
export function inCheck(fen: string): boolean {
  try {
    return new Chess(fen).inCheck()
  } catch {
    return false
  }
}

/** The red arrow for a found threat, or nothing. */
export function threatMarks(found: ThreatFound | null): Mark[] {
  return found?.uci ? [uciArrow(found.uci, 'red')] : []
}

export class ThreatSearch {
  on = $state(false)
  private results = $state<Record<string, ThreatFound>>({})
  private tokens = new Map<number, string>()

  toggle(): void {
    this.on = !this.on
  }

  /** The threat in `fen` while the toggle is on: asked once per position. */
  marks(fen: string): Mark[] {
    if (!this.on || inCheck(fen)) return []
    const r = this.results[fen]
    if (!r) this.request(fen)
    return threatMarks(r ?? null)
  }

  found(fen: string): ThreatFound | null {
    return this.results[fen] ?? null
  }

  private asked = new Set<string>()
  private request(fen: string): void {
    if (this.asked.has(fen)) return
    this.asked.add(fen)
    api
      .threat(fen)
      .then((r) => this.tokens.set(r.token, fen))
      .catch(() => this.asked.delete(fen))
  }

  private onFound = (d: Record<string, unknown>) => {
    const e = d as unknown as ThreatFound
    if (typeof e.fen !== 'string') return
    if (e.error) {
      this.asked.delete(e.fen)
      return
    }
    this.results = { ...this.results, [e.fen]: e }
  }

  attach(): () => void {
    sidecar.on('threat_found', this.onFound)
    return () => sidecar.off('threat_found', this.onFound)
  }
}
