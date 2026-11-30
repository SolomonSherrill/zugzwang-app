/**
 * The explorer panel's figures (ANALYSIS-1; DESIGN.md "Owner rulings, 2026-11-29 (ANALYSIS-1 ...)", rulings 4, 5 and 8;
 * mockups A1Explore and A1ReviewExplorer): each row's games, how often, and White · Draw · Black as whole percentages
 * that add up to 100; the top rows with "N more moves, M games" under them; the All row (ANALYSIS-2 B1: no caption or
 * source note; the credits are in Settings → About). Pure: tested in Node (explorerModel.test.ts).
 */
import type { ExplorerPlacement, ExplorerResult, ExplorerRow, ExplorerSource, ExplorerStatus } from '../api'

/** Largest-remainder rounding: whole percentages summing to 100 (0s stay 0). */
export function pctRound(parts: number[]): number[] {
  const tot = parts.reduce((a, b) => a + b, 0)
  if (tot <= 0) return parts.map(() => 0)
  const raw = parts.map((p) => (100 * p) / tot)
  const fl = raw.map(Math.floor)
  let rest = 100 - fl.reduce((a, b) => a + b, 0)
  const order = raw.map((x, i) => [x - fl[i], i] as const).sort((a, b) => b[0] - a[0] || a[1] - b[1])
  for (const [, i] of order) {
    if (rest <= 0) break
    if (parts[i] > 0) {
      fl[i]++
      rest--
    }
  }
  return fl
}

export const num = (n: number) => n.toLocaleString('en-US')

/** "75%", "<1%" */
export function share(n: number, total: number): string {
  if (total <= 0) return ''
  const s = (100 * n) / total
  return s < 1 ? '<1%' : `${Math.round(s)}%`
}

export interface ShownRow {
  uci: string
  san: string
  games: string
  share: string
  /** White, draw, Black: whole percentages adding up to 100 */
  wdb: [number, number, number]
  /** the move this game played next (ruling 8) */
  mark: boolean
}

export interface Shown {
  rows: ShownRow[]
  /** "10 more moves, 524 games" under the rows shown, or null */
  more: string | null
  all: { games: string; wdb: [number, number, number] } | null
}

export const TOP_ROWS = 6

function shownRow(r: ExplorerRow, total: number, mark: string | null): ShownRow {
  const [w, d, b] = pctRound([r.white, r.draws, r.black])
  return { uci: r.uci, san: r.san, games: num(r.games), share: share(r.games, total), wdb: [w, d, b], mark: r.uci === mark }
}

/** The rows shown: the most played first, `limit` of them (all when `expanded`), the marked move always among them. */
export function shape(res: ExplorerResult | null, mark: string | null = null, limit = TOP_ROWS, expanded = false): Shown {
  if (!res || !res.rows.length) return { rows: [], more: null, all: null }
  const total = res.total
  let pick = expanded ? res.rows : res.rows.slice(0, limit)
  if (mark && !pick.some((r) => r.uci === mark)) {
    const m = res.rows.find((r) => r.uci === mark)
    if (m) pick = [...pick, m]
  }
  const rest = res.rows.filter((r) => !pick.includes(r))
  const restGames = rest.reduce((a, r) => a + r.games, 0)
  const [w, d, b] = pctRound([res.white, res.draws, res.black])
  return {
    rows: pick.map((r) => shownRow(r, total, mark)),
    more: rest.length ? `${rest.length} more move${rest.length === 1 ? '' : 's'}, ${num(restGames)} game${restGames === 1 ? '' : 's'}` : null,
    all: { games: num(total), wdb: [w, d, b] },
  }
}

/** The files a source needs that are not downloaded, and their size. */
export function needed(source: ExplorerSource, status: ExplorerStatus | null, placement: ExplorerPlacement | null): { ids: string[]; bytes: number } {
  if (!status || source === 'games') return { ids: [], bytes: 0 }
  const want = source === 'elite' ? ['elite'] : (placement?.files ?? [])
  const files = status.files.filter((f) => want.includes(f.id) && !f.installed)
  return { ids: files.map((f) => f.id), bytes: files.reduce((a, f) => a + f.bytes, 0) }
}

export const mb = (bytes: number) => `${Math.max(1, Math.round(bytes / 1e6))} MB`

/** The band choices for Your level: each 200-point band, as the index has them (0 under 600 … 11 2600+). */
export function bandOptions(): { band: number; label: string }[] {
  const out = [{ band: -1, label: 'From your rating' }]
  for (let b = 0; b <= 11; b++) {
    const lo = b === 0 ? null : 400 + 200 * b
    out.push({ band: b, label: b === 0 ? 'Around 600' : b === 11 ? 'Around 2600+' : `Around ${lo}–${lo! + 199}` })
  }
  return out
}
