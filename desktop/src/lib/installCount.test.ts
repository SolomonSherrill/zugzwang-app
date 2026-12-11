/** STATS-1 (STATS.md, rulings S4, S5): the markers, once per period, never off, never from a dev build. */
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { CHECK_TIMEOUT_MS, COUNT_HEADER, DOWNLOAD_OPTIONS, checkWithCount, isoWeek, localPeriods, markerHeader, readSent, type CountStore } from './installCount'
import { DEFAULT_PREFS, readPrefs } from './prefsModel'

const here = dirname(fileURLToPath(import.meta.url))

function memStore(initial: string | null = null): CountStore & { value: string | null } {
  const s = { value: initial, get: () => s.value, set: (v: string) => void (s.value = v) }
  return s
}
/** a check that records the headers each call carried */
function fakeCheck(result: unknown = null, fail = false) {
  const sent: (string | null)[] = []
  const check = async (o?: { headers: Record<string, string> }) => {
    sent.push(o?.headers?.[COUNT_HEADER] ?? null)
    if (fail) throw new Error('both endpoints down')
    return result
  }
  return { sent, check }
}
const at = (y: number, m: number, d: number, h = 10) => new Date(y, m - 1, d, h, 0, 0)

describe('each marker once per period (ruling S4)', () => {
  it('sends day, week and month on the first check, nothing more that day', async () => {
    const store = memStore()
    const f = fakeCheck()
    for (const h of [9, 12, 18]) await checkWithCount({ beta: true, on: true, now: at(2026, 12, 9, h), store, check: f.check })
    expect(f.sent).toEqual(['day=2026-12-09, week=2026-W50, month=2026-12', null, null])
  })
  it('a new day sends the day only; a new week the day and the week; a new month all it changed', async () => {
    const store = memStore()
    const f = fakeCheck()
    // Wednesday 9, Thursday 10, Monday 14 (week 51), Tuesday 15, Friday 1 January (month, and still ISO week 2026-W53)
    for (const d of [at(2026, 12, 9), at(2026, 12, 10), at(2026, 12, 14), at(2026, 12, 15), at(2026, 12, 28), at(2027, 1, 1), at(2027, 1, 4)]) {
      await checkWithCount({ beta: true, on: true, now: d, store, check: f.check })
    }
    expect(f.sent).toEqual([
      'day=2026-12-09, week=2026-W50, month=2026-12',
      'day=2026-12-10',
      'day=2026-12-14, week=2026-W51',
      'day=2026-12-15',
      'day=2026-12-28, week=2026-W53',
      'day=2027-01-01, month=2027-01',
      'day=2027-01-04, week=2027-W01',
    ])
  })
  it('uses the computer\'s own calendar: 23:59 and 00:01 are two days', async () => {
    const store = memStore()
    const f = fakeCheck()
    await checkWithCount({ beta: true, on: true, now: new Date(2026, 11, 9, 23, 59), store, check: f.check })
    await checkWithCount({ beta: true, on: true, now: new Date(2026, 11, 10, 0, 1), store, check: f.check })
    expect(f.sent[1]).toBe('day=2026-12-10')
  })
  it('records the periods when the check goes out, even when it fails: a failed check is not sent again (no count twice)', async () => {
    const store = memStore()
    const down = fakeCheck(null, true)
    await expect(checkWithCount({ beta: true, on: true, now: at(2026, 12, 9), store, check: down.check })).rejects.toThrow()
    expect(readSent(store.value)).toEqual({ day: '2026-12-09', week: '2026-W50', month: '2026-12' })
    // GitHub down all day: every later check that day goes out with no marker
    for (const h of [11, 14, 20]) await expect(checkWithCount({ beta: true, on: true, now: at(2026, 12, 9, h), store, check: down.check })).rejects.toThrow()
    expect(down.sent).toEqual(['day=2026-12-09, week=2026-W50, month=2026-12', null, null, null])
  })
  it('records after an update was found as after none, and returns what the check returned', async () => {
    const store = memStore()
    const f = fakeCheck({ version: '0.1.0-beta.33' })
    expect(await checkWithCount({ beta: true, on: true, now: at(2026, 12, 9), store, check: f.check })).toEqual({ version: '0.1.0-beta.33' })
    expect(readSent(store.value)).toEqual({ day: '2026-12-09', week: '2026-W50', month: '2026-12' })
  })
  it('reads an unreadable stored value as never sent', () => {
    for (const raw of [null, '', '{', '[]', '"x"', '{"day":3}']) expect(markerHeader({ beta: true, on: true, now: at(2026, 12, 9), sent: readSent(raw) })).toBe('day=2026-12-09, week=2026-W50, month=2026-12')
  })
})

describe('off sends none; a dev build sends none (rulings S4, S5)', () => {
  it('off: the check goes out with no options at all, and nothing is recorded', async () => {
    const store = memStore()
    const calls: unknown[] = []
    await checkWithCount({ beta: true, on: false, now: at(2026, 12, 9), store, check: async (o?: unknown) => void calls.push(o) })
    expect(calls).toEqual([undefined])
    expect(store.value).toBeNull()
  })
  it('turned back on the same day: that day is sent then (nothing was counted while off)', async () => {
    const store = memStore()
    const f = fakeCheck()
    await checkWithCount({ beta: true, on: false, now: at(2026, 12, 9, 9), store, check: f.check })
    await checkWithCount({ beta: true, on: true, now: at(2026, 12, 9, 15), store, check: f.check })
    expect(f.sent).toEqual([null, 'day=2026-12-09, week=2026-W50, month=2026-12'])
  })
  it('a dev build: never a marker, switch on or off', async () => {
    const store = memStore()
    const f = fakeCheck()
    for (const on of [true, false]) await checkWithCount({ beta: false, on, now: at(2026, 12, 9), store, check: f.check })
    expect(f.sent).toEqual([null, null])
    expect(store.value).toBeNull()
  })
  it('the switch is on by default, and kept as a preference', () => {
    expect(DEFAULT_PREFS.countInstall).toBe(true)
    expect(readPrefs(null).countInstall).toBe(true)
    expect(readPrefs(JSON.stringify({ countInstall: false })).countInstall).toBe(false)
    expect(readPrefs(JSON.stringify({ countInstall: 'no' })).countInstall).toBe(true)
  })
})

describe('the wiring (UpdateCheck.svelte, read from its source: it runs only in a beta build with the updater plugin)', () => {
  const src = readFileSync(resolve(here, 'UpdateCheck.svelte'), 'utf8')
  it('checks through checkWithCount with the build flag, the switch and the stored periods', () => {
    // UPDATE-1 D: one wrapper (counted) for the launch's check and the required update's, each passing its timeout
    expect(src).toMatch(/checkWithCount\(\{\s*beta: BETA,\s*on: prefs\.countInstall,\s*now: new Date\(\),\s*store: localStore,\s*check: \(o\) => check\(\{ \.\.\.o, \.\.\.u \}\)/)
    expect(src).toMatch(/counted\(\{ timeout: CHECK_TIMEOUT_MS \}\)/)
    expect(src).not.toMatch(/counted\(\{ timeout: (?!CHECK_TIMEOUT_MS)/)
    expect(CHECK_TIMEOUT_MS).toBe(20_000)
    expect(src).not.toMatch(/await check\(\)/)
  })
  it('downloads with no header (the markers stay with the check)', () => {
    expect(src).toMatch(/downloadAndInstall\([\s\S]*?DOWNLOAD_OPTIONS\)/)
    expect(DOWNLOAD_OPTIONS).toEqual({ headers: {} })
  })
})

describe('the periods', () => {
  it('names ISO weeks as the server does', () => {
    expect(isoWeek(2026, 12, 9)).toBe('2026-W50')
    expect(isoWeek(2021, 1, 3)).toBe('2020-W53')
    expect(isoWeek(2024, 12, 30)).toBe('2025-W01')
    expect(isoWeek(2027, 1, 1)).toBe('2026-W53')
    expect(localPeriods(at(2026, 3, 1))).toEqual({ day: '2026-03-01', week: '2026-W09', month: '2026-03' })
  })
  it("is the server's isoWeek, line for line (server/src/updates.ts), so both name a week alike", () => {
    // CRLF on a Windows checkout (git's autocrlf): compared as LF, or the slice runs to the end (beta.32's Windows tests)
    const body = (raw: string) => {
      const src = raw.replace(/\r\n/g, '\n')
      return src.slice(src.indexOf('export function isoWeek'), src.indexOf('\n}\n', src.indexOf('export function isoWeek')))
    }
    const server = readFileSync(resolve(here, '..', '..', '..', 'server', 'src', 'updates.ts'), 'utf8')
    const app = readFileSync(resolve(here, 'installCount.ts'), 'utf8')
    expect(body(app).length).toBeGreaterThan(200)
    expect(body(app)).toBe(body(server))
  })
})
