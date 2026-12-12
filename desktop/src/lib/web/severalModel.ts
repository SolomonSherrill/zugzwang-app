/** WEB-1 E: "Review several…" on the website (the board WB2bSeveral): quick sets over the games not yet reviewed, newest first
 *  (Last 5, Last 20, This week, All), or ticks; All says the count, the time and that the tab stays open; stop and resume. */

export type SeveralPick = 'last5' | 'last20' | 'week' | 'all'

export const PICKS: { id: SeveralPick; label: string }[] = [
  { id: 'last5', label: 'Last 5' },
  { id: 'last20', label: 'Last 20' },
  { id: 'week', label: 'This week' },
  { id: 'all', label: 'All' },
]

/** One game's review time before this browser has measured its own (WEB-1 C in headless Chromium on this Mac, 2026-12-12:
 *  2 games reviewed one after another in 18.9 s, review/scratch/web1/c/c.md). */
export const DEFAULT_SECONDS_PER_GAME = 10

/** Monday 00:00 of *now*'s week, local time. */
export function weekStart(now: Date): Date {
  const d = new Date(now.getFullYear(), now.getMonth(), now.getDate())
  const back = (d.getDay() + 6) % 7
  d.setDate(d.getDate() - back)
  return d
}

/** The ids a pick ticks among *games* (not reviewed, newest first). All ticks every listed game; the run then takes every
 *  game not reviewed, listed or not. */
export function picked(pick: SeveralPick, games: readonly { id: number; playedAt: string }[], now: Date = new Date()): number[] {
  if (pick === 'last5') return games.slice(0, 5).map((g) => g.id)
  if (pick === 'last20') return games.slice(0, 20).map((g) => g.id)
  if (pick === 'week') {
    const from = weekStart(now).getTime()
    return games.filter((g) => Date.parse(g.playedAt) >= from).map((g) => g.id)
  }
  return games.map((g) => g.id)
}

/** "about 4 minutes", "about 2 hours 10 minutes", "under a minute". */
export function durationText(seconds: number): string {
  if (seconds < 45) return 'under a minute'
  const m = Math.max(1, Math.round(seconds / 60))
  if (m < 60) return `about ${m} minute${m === 1 ? '' : 's'}`
  const h = Math.floor(m / 60)
  const r = m % 60
  return `about ${h} hour${h === 1 ? '' : 's'}${r ? ` ${r} minute${r === 1 ? '' : 's'}` : ''}`
}

/** The footer's words for *n* games: the count, newest first, and for All (or a long run) the time and the open tab. */
export function summaryText(n: number, secondsPerGame: number, all: boolean): string {
  const games = `${n.toLocaleString('en-US')} game${n === 1 ? '' : 's'}`
  if (n === 0) return 'No games picked'
  const time = durationText(n * secondsPerGame)
  return all || n > 20
    ? `${games}, newest first: ${time} in this tab, which stays open while they run`
    : `${games}, newest first: ${time}`
}
