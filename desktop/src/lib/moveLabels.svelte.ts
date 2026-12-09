/**
 * Labels on dragged moves and on Analysis's moves (ANALYSIS-2 C; BRILLIANT.md / CLASSIFICATION.md "ANALYSIS-2: labels on
 * dragged moves and in Analysis"): `label_line` asks the sidecar's label worker for a line's labels by the game's
 * classifier at depth 14, and they arrive as `move_labels` events, a move at a time as its positions are searched; a
 * brilliant candidate shows its ladder label (`checking`) until its depth-22 check, then its final one. A line is asked
 * for once per key and moves; a move still being searched has no label.
 */
import { api, sidecar, type MoveLabel, type MoveLabelsEvent } from './api'

export interface LineRequest {
  key: string
  startFen: string
  moves: string[]
  fromIndex: number
  screen: 'review' | 'analysis'
  gameId?: number
}

/** A move's key: the line's start and the moves up to and including it. */
/** The labels kept with a saved board: per line asked, what was asked and whether its labels were final; the labels by
 *  move. */
export interface SavedMoveLabels {
  lines: Record<string, { sig: string; final: boolean }>
  byMove: Record<string, MoveLabel>
}
export const moveKeyOf = (startFen: string, moves: string[]) => `${startFen}|${moves.join(' ')}`

export class MoveLabels {
  /** by the sidecar's key (`<key>@<n>`, one per line asked): the labels by index */
  results = $state<Record<string, Record<number, MoveLabel>>>({})
  /** ANALYSIS-2 B (check-B round 1): the newest label of each move by the moves that reach it (`moveKeyOf`), so a label
   *  stays on its move while its line is asked again (a move played after it, a variation extended or cleared and
   *  replayed, a board restored) and only changes when the new answer comes */
  byMove = $state<Record<string, MoveLabel>>({})
  /** the line each sidecar key was asked for */
  private lines = new Map<string, { startFen: string; moves: string[] }>()
  /** sidecar keys whose line the sidecar has finished (every move labelled that can be) */
  private done = new Set<string>()
  /** sidecar keys a saved board's final lines were restored under */
  private restored = new Set<string>()
  /** by key: the line asked for under it now, and the sidecar's key it was asked under */
  private asked = new Map<string, { sig: string; full: string }>()
  /** bumped whenever `asked` changes, so what reads a label follows a line asked anew (check-C round 2) */
  private version = $state(0)
  private n = 0
  /** LEVEL-1 D3 (dev builds only, build.SHOW_LABEL_COUNTER): the lines asked of the sidecar while the screen is open; how many it
   *  answered (the line's last move labelled, or the sidecar done with it: an event carrying only earlier moves' labels is not an
   *  answer); how many failed; and when the last answer was counted (ms since 1970; a partial or failed event moves nothing). Not reset by `clear` (New board): the
   *  count runs for as long as the screen is open. A line the board asks for anew (the next move) replaces the one before it,
   *  which the sidecar drops unanswered, so the stop the counter is for shows in `waiting()`, not in asked minus answered. */
  counts = $state({ asked: 0, answered: 0, failed: 0, last: null as number | null })
  /** by the sidecar's key: the line's length, for every line asked (kept across `clear`, for the counter) */
  private asks = new Map<string, number>()
  /** sidecar keys counted as answered or failed */
  private settled = new Set<string>()

  /** Ask for a line unless the same line was asked for under its key already. A different line under the same key (a
   *  variation cleared and played again) is asked under a new sidecar key, so no label of the old line shows on it. */
  request(r: LineRequest): void {
    const sig = JSON.stringify([r.startFen, r.moves, r.fromIndex, r.screen, r.gameId ?? null])
    if (this.asked.get(r.key)?.sig === sig) return
    const full = `${r.key}@${++this.n}`
    this.asked.set(r.key, { sig, full })
    this.lines.set(full, { startFen: r.startFen, moves: r.moves })
    this.version++
    this.counts.asked++
    this.asks.set(full, r.moves.length)
    api.labelLine(full, r.startFen, r.moves, r.fromIndex, r.screen, r.gameId).catch(() => {
      if (!this.settled.has(full)) {
        this.settled.add(full)
        this.counts.failed++
      }
      if (this.asked.get(r.key)?.full === full) {
        this.asked.delete(r.key)
        this.version++
      }
    })
  }

  /** The counter (dev builds): the lines this board shows now that the sidecar has not answered yet. A line asked moments ago
   *  waits while its move is searched; one that keeps waiting is the stop. */
  waiting(): number {
    void this.version
    void this.counts.answered
    void this.counts.failed
    let n = 0
    for (const a of this.asked.values()) if (this.asks.has(a.full) && !this.settled.has(a.full)) n++
    return n
  }

  /** The label of move `index` of the line asked for under `key`, or null (not known yet). */
  label(key: string, index: number): MoveLabel | null {
    // read the state first, so a derived value that asks before the line is asked for still updates when it answers
    void this.version
    const results = this.results
    const a = this.asked.get(key)
    return a ? (results[a.full]?.[index] ?? null) : null
  }

  /** The newest label of the last of `moves` (from `startFen`), whichever line it came with; null when none yet. */
  labelAt(startFen: string, moves: string[]): MoveLabel | null {
    return moves.length ? (this.byMove[moveKeyOf(startFen, moves)] ?? null) : null
  }

  /** Forget everything (a new board, a new game). */
  clear(): void {
    this.asked.clear()
    this.lines.clear()
    this.done.clear()
    this.restored.clear()
    this.version++
    this.results = {}
    this.byMove = {}
  }

  private current(full: string): boolean {
    for (const a of this.asked.values()) if (a.full === full) return true
    return false
  }

  /** What to keep with a saved board (Analysis, ANALYSIS-2 B4): per line, what was asked; and the labels by move. */
  snapshot(): SavedMoveLabels {
    const lines: SavedMoveLabels['lines'] = {}
    // final: the sidecar said it was done and no brilliant check is still running (check-B round 2)
    for (const [key, a] of this.asked) {
      const ls = Object.values(this.results[a.full] ?? {})
      // a line restored as final keeps that mark (its labels are kept by move, not under its new key: check-B round 3)
      lines[key] = { sig: a.sig, final: this.done.has(a.full) && !ls.some((l) => l.checking) && (ls.length > 0 || this.restored.has(a.full)) }
    }
    return { lines, byMove: { ...this.byMove } }
  }

  /** A saved board's labels, shown at once. A line whose labels were all final is not asked for again; one with a
   *  brilliant check still running is asked again, its labels shown (by move) until the answer. */
  restore(saved: SavedMoveLabels): void {
    if (!saved || typeof saved !== 'object') return
    if (saved.byMove && typeof saved.byMove === 'object') this.byMove = { ...saved.byMove }
    for (const [key, v] of Object.entries(saved.lines ?? {})) {
      if (v && typeof v.sig === 'string' && v.final) {
        const full = `${key}@r${++this.n}`
        this.asked.set(key, { sig: v.sig, full })
        this.done.add(full)
        this.restored.add(full)
      }
    }
    this.version++
  }

  private onLabels = (d: Record<string, unknown>) => {
    const ev = d as unknown as MoveLabelsEvent
    // the counter (dev builds): every line this board asked for, whether still current or not
    const len = this.asks.get(ev.key)
    if (len !== undefined) {
      if (!this.settled.has(ev.key)) {
        if (ev.error) {
          this.settled.add(ev.key)
          this.counts.failed++
        } else if (ev.done || (ev.labels ?? []).some((l) => l.index === len - 1)) {
          this.settled.add(ev.key)
          this.counts.answered++
          this.counts.last = Date.now()
        }
      }
    }
    if (!this.current(ev.key)) return
    if (ev.error) {
      for (const [k, a] of this.asked) if (a.full === ev.key) this.asked.delete(k)
      return
    }
    this.results = { ...this.results, [ev.key]: Object.fromEntries(ev.labels.map((l) => [l.index, l])) }
    if (ev.done) this.done.add(ev.key)
    const line = this.lines.get(ev.key)
    if (line && ev.labels.length) {
      const next = { ...this.byMove }
      for (const l of ev.labels) next[moveKeyOf(line.startFen, line.moves.slice(0, l.index + 1))] = l
      this.byMove = next
    }
  }

  attach(): () => void {
    sidecar.on('move_labels', this.onLabels)
    return () => sidecar.off('move_labels', this.onLabels)
  }
}
