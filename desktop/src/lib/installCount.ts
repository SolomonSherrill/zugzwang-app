/**
 * STATS-1 (STATS.md, rulings S2-S5; owner 2026-12-09): the anonymous count of active installs, the app's half.
 *
 * The beta's updater asks Zugzwang's counter first and GitHub's feed second (tauri.beta.conf.json's endpoints, in order;
 * the plugin goes on to the next endpoint when the request fails before the answer's headers arrive (the counter cannot be
 * reached, or does not start answering within CHECK_TIMEOUT_MS), when the status is not a success, or when a 200's JSON is not a
 * release's description; a 204, a 200 whose body is not JSON, or one that stalls or breaks off ends that check instead (the next
 * launch checks again; the counter never sends any of those: it answers 200 only with GitHub's description, read whole and
 * checked). STATS.md "C as built"; src-tauri/src/updater_order_test.rs runs each case.) On the first update check of a
 * calendar day, of an ISO week and of a month, by this computer's own calendar, the check carries one header naming those
 * periods, `Zugzwang-Count: day=2026-12-09, week=2026-W50, month=2026-12` (only the ones not yet sent); the counter adds 1
 * per period, version and platform (server/src/updates.ts). The app remembers, in its own storage, the last day, week and
 * month it sent. Nothing else is sent: no identifier of any kind.
 *
 * Never from a dev build (`beta` false: the dev run has no updater either), never with Settings → About's switch "Count this
 * install in Zugzwang's anonymous daily total" off (prefs.countInstall, on by default). The periods are recorded as sent when
 * the check carrying them goes out, whatever its outcome: the first check of a period is the one that carries it, and a
 * failed check is not sent again (the counter counts before it knows whether GitHub answered it, so re-sending after a
 * failure would count an install again at every launch while GitHub is down). A period whose first check fails goes
 * uncounted, even when a later check that period succeeds (decided, for the owner to confirm: undercounting over counting
 * the same install again and again).
 */

/** The update check's limit: a counter that takes the connection and does not start answering is given up on, and the updater
 *  goes on to GitHub's feed (tauri-plugin-updater 2.14 asks the next endpoint when a request fails before its answer's
 *  headers arrive; a body that stalls after a 200 ends the check instead, and the next launch checks again). */
export const CHECK_TIMEOUT_MS = 20_000

export const COUNT_HEADER = 'Zugzwang-Count'
/** localStorage: the periods last sent, `{"day":"2026-12-09","week":"2026-W50","month":"2026-12"}` */
export const SENT_KEY = 'zugzwang.installCount'

export type PeriodKind = 'day' | 'week' | 'month'
export type Periods = Record<PeriodKind, string>
const KINDS: PeriodKind[] = ['day', 'week', 'month']

const pad = (n: number) => String(n).padStart(2, '0')

/** The ISO week of a calendar date (Monday first; week 1 holds the year's first Thursday), as 2026-W50; the server's
 *  isoWeek (server/src/updates.ts) is the same rule. */
export function isoWeek(y: number, m: number, d: number): string {
  const t = new Date(Date.UTC(y, m - 1, d))
  const dow = (t.getUTCDay() + 6) % 7 // Monday 0
  t.setUTCDate(t.getUTCDate() - dow + 3) // that week's Thursday
  const wy = t.getUTCFullYear()
  const week = 1 + Math.floor((t.getTime() - Date.UTC(wy, 0, 1)) / 86_400_000 / 7)
  return `${wy}-W${pad(week)}`
}

/** This computer's calendar day, ISO week and month at `now` (local time) */
export function localPeriods(now: Date): Periods {
  const y = now.getFullYear()
  const m = now.getMonth() + 1
  const d = now.getDate()
  return { day: `${y}-${pad(m)}-${pad(d)}`, week: isoWeek(y, m, d), month: `${y}-${pad(m)}` }
}

/** The stored periods read back; anything unreadable reads as never sent */
export function readSent(raw: string | null): Partial<Periods> {
  try {
    const v = raw ? JSON.parse(raw) : null
    if (!v || typeof v !== 'object' || Array.isArray(v)) return {}
    const out: Partial<Periods> = {}
    for (const k of KINDS) if (typeof v[k] === 'string') out[k] = v[k]
    return out
  } catch {
    return {}
  }
}

/** The header for this check, or null: only in a beta build, only with the switch on, only the periods not yet sent. */
export function markerHeader(o: { beta: boolean; on: boolean; now: Date; sent: Partial<Periods> }): string | null {
  if (!o.beta || !o.on) return null
  const p = localPeriods(o.now)
  const due = KINDS.filter((k) => o.sent[k] !== p[k])
  return due.length ? due.map((k) => `${k}=${p[k]}`).join(', ') : null
}

export interface CountStore {
  get(): string | null
  set(value: string): void
}

/** localStorage, as prefs are kept (prefs.svelte.ts); private mode: the markers go again next launch */
export const localStore: CountStore = {
  get: () => {
    try {
      return globalThis.localStorage?.getItem(SENT_KEY) ?? null
    } catch {
      return null
    }
  },
  set: (v) => {
    try {
      globalThis.localStorage?.setItem(SENT_KEY, v)
    } catch {
      /* the markers go again next launch */
    }
  },
}

/**
 * One update check with the markers due: `check` is the updater plugin's (or a test's). The periods are recorded as sent as
 * the check goes out, whether it then answers or throws. With no header the check goes out as before, with no options, and
 * nothing is recorded.
 */
export async function checkWithCount<T>(o: {
  beta: boolean
  on: boolean
  now: Date
  store: CountStore
  check: (options?: { headers: Record<string, string> }) => Promise<T>
}): Promise<T> {
  const header = markerHeader({ beta: o.beta, on: o.on, now: o.now, sent: readSent(o.store.get()) })
  if (!header) return await o.check()
  o.store.set(JSON.stringify(localPeriods(o.now)))
  return await o.check({ headers: { [COUNT_HEADER]: header } })
}

/** The download's options: no header at all. The plugin keeps the check's headers for the download unless it is given its
 *  own (tauri-plugin-updater 2.14, commands.rs), and the download comes from GitHub: the markers stay with the check. */
export const DOWNLOAD_OPTIONS = { headers: {} as Record<string, string> }
