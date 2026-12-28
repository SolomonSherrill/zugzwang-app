/** STATS-1 (STATS.md, rulings S2, S3): the update feed and the anonymous install count (src/updates.ts). */
import { env, exports } from 'cloudflare:workers'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { handle, type Env } from '../src/app'
import { COUNT_HEADER, FEED_URL, acceptedPeriods, isoWeek, parseMarkers, periodsOf } from '../src/updates'
import { jsonResponse, stubFetch, roomInTheMinute } from './helpers'
import installsSql from '../scripts/installs.sql?raw'

const FEED = { version: '0.1.0-beta.31', notes: 'n', pub_date: '2026-12-08T00:00:00Z', platforms: { 'darwin-aarch64': { signature: 's', url: 'https://example.test/a.tar.gz' } } }
const NOW = Date.UTC(2026, 11, 9, 15, 0, 0) // Wednesday 9 December 2026, 15:00 UTC
const PATH = '/v1/updates/darwin/aarch64/0.1.0-beta.32/latest.json'
const ALL = 'day=2026-12-09, week=2026-W50, month=2026-12'

let ipSeq = 0
async function get(path: string, header?: string, o: { now?: number; ip?: string; env?: Env; method?: string } = {}) {
  const headers: Record<string, string> = { 'CF-Connecting-IP': o.ip ?? `203.0.113.${++ipSeq % 250}`, 'User-Agent': 'tauri-updater/2.14.1' }
  if (header !== undefined) headers[COUNT_HEADER] = header
  return await handle(new Request('https://friends.test' + path, { method: o.method ?? 'GET', headers }), (o.env ?? env) as Env, o.now ?? NOW)
}
async function rows() {
  return (await env.DB.prepare('SELECT period, version, platform, count FROM install_counts ORDER BY period, platform').all()).results
}

let feed: ReturnType<typeof stubFetch>
beforeEach(async () => {
  await env.DB.prepare('DELETE FROM install_counts').run()
  feed = stubFetch((url) => (url === FEED_URL ? jsonResponse(200, FEED) : new Response('no', { status: 404 })))
})
afterEach(() => feed.restore())

describe('the feed (ruling S3)', () => {
  it("answers with GitHub's latest.json, the body itself, through the deployed entry point", async () => {
    const r = await (exports as unknown as { default: Fetcher }).default.fetch('https://friends.test' + PATH)
    expect(r.status).toBe(200)
    expect(await r.json()).toEqual(FEED)
    expect(feed.calls.map((c) => c.url)).toEqual([FEED_URL])
  })
  it('serves the feed with no markers and counts nothing', async () => {
    const r = await get(PATH)
    expect(r.status).toBe(200)
    expect(await r.json()).toEqual(FEED)
    expect(await rows()).toEqual([])
  })
  it("never passes the count header on to GitHub", async () => {
    const seen: string[] = []
    feed.restore()
    feed = stubFetch((_url, init) => {
      seen.push(JSON.stringify([...new Headers(init?.headers).entries()]))
      return jsonResponse(200, FEED)
    })
    await get(PATH, ALL)
    expect(seen.join()).not.toContain('2026-12-09')
    expect(seen.join().toLowerCase()).not.toContain('zugzwang-count')
  })
  it("is a 502 when GitHub's feed is down or not JSON, so the updater goes on to GitHub itself; the marker still counts", async () => {
    feed.restore()
    feed = stubFetch(() => new Response('down', { status: 503 }))
    expect((await get(PATH, ALL)).status).toBe(502)
    feed.restore()
    feed = stubFetch(() => new Response('<html>', { status: 200 }))
    expect((await get(PATH)).status).toBe(502)
    feed.restore()
    feed = stubFetch(() => {
      throw new Error('network')
    })
    expect((await get(PATH)).status).toBe(502)
    expect((await rows()).length).toBe(3)
  })
  it('still serves the feed when the count cannot be written', async () => {
    const broken = { ...env, DB: { prepare: () => ({ bind: () => ({}) }), batch: async () => { throw new Error('D1 down') } } } as unknown as Env
    const r = await get(PATH, ALL, { env: broken })
    expect(r.status).toBe(200)
    expect(await r.json()).toEqual(FEED)
  })
  it('405s another method and 404s another path under /v1/updates/', async () => {
    expect((await get(PATH, ALL, { method: 'POST' })).status).toBe(405)
    expect((await get('/v1/updates/latest.json', ALL)).status).toBe(404)
    expect(await rows()).toEqual([])
  })
})

describe('the count (ruling S2)', () => {
  it('adds 1 to the row of each period the markers name, by version and platform, and nothing else', async () => {
    await get(PATH, ALL)
    await get('/v1/updates/windows/x86_64/0.1.0-beta.32/latest.json', 'day=2026-12-09')
    await get('/v1/updates/windows/x86_64/0.1.0-beta.32/latest.json', 'day=2026-12-09')
    expect(await rows()).toEqual([
      { period: '2026-12', version: '0.1.0-beta.32', platform: 'darwin-aarch64', count: 1 },
      { period: '2026-12-09', version: '0.1.0-beta.32', platform: 'darwin-aarch64', count: 1 },
      { period: '2026-12-09', version: '0.1.0-beta.32', platform: 'windows-x86_64', count: 2 },
      { period: '2026-W50', version: '0.1.0-beta.32', platform: 'darwin-aarch64', count: 1 },
    ])
  })
  it('stores no address, user agent or header text: the table has exactly the four columns', async () => {
    await get(PATH, ALL, { ip: '198.51.100.77' })
    const cols = (await env.DB.prepare("SELECT name FROM pragma_table_info('install_counts')").all<{ name: string }>()).results.map((c) => c.name)
    expect(cols).toEqual(['period', 'version', 'platform', 'count'])
    const all = JSON.stringify(await rows())
    for (const never of ['198.51.100.77', 'tauri-updater', 'day=', 'week=']) expect(all).not.toContain(never)
  })
  it('counts nothing for an unknown platform or a version that is not a release', async () => {
    for (const p of ['/v1/updates/beos/aarch64/0.1.0-beta.32/latest.json', '/v1/updates/darwin/m68k/0.1.0-beta.32/latest.json',
      '/v1/updates/darwin/aarch64/0.1.0-alpha.1/latest.json', '/v1/updates/darwin/aarch64/x%20y/latest.json']) {
      const r = await get(p, ALL)
      expect(r.status, p).toBe(200)
    }
    expect(await rows()).toEqual([])
  })
  it('ignores markers that do not parse, repeat a kind, or name a period that is not now anywhere', async () => {
    for (const h of ['day=2026-12-07', 'day=2026-12-09, day=2026-12-10', 'week=2026-W49', 'month=2026-11', 'day=2026-12-9',
      'year=2026', 'day=2026-12-09; week=2026-W50', 'x'.repeat(101), '']) {
      expect((await get(PATH, h)).status, h).toBe(200)
    }
    expect(await rows()).toEqual([])
  })
  it("accepts the app's local calendar from UTC-12 to UTC+14", () => {
    // 9 December, 11:00 UTC: it is still the 8th at UTC-12 and already the 10th at UTC+14
    const t = Date.UTC(2026, 11, 9, 11, 0)
    expect([...acceptedPeriods(t).day].sort()).toEqual(['2026-12-08', '2026-12-09', '2026-12-10'])
    expect(parseMarkers('day=2026-12-10', t)).toEqual(['2026-12-10'])
    expect(parseMarkers('day=2026-12-11', t)).toEqual([])
    // the new year: the 1st of January somewhere while it is still 31 December in UTC
    const ny = Date.UTC(2026, 11, 31, 20, 0)
    expect(parseMarkers('day=2027-01-01, week=2026-W53, month=2027-01', ny)).toEqual(['2027-01-01', '2026-W53', '2027-01'])
  })
  it('names ISO weeks as the app does', () => {
    expect(isoWeek(2026, 12, 9)).toBe('2026-W50')
    expect(isoWeek(2021, 1, 3)).toBe('2020-W53')
    expect(isoWeek(2021, 1, 4)).toBe('2021-W01')
    expect(isoWeek(2024, 12, 30)).toBe('2025-W01')
    expect(isoWeek(2027, 1, 1)).toBe('2026-W53')
    expect(periodsOf(2026, 3, 1)).toEqual({ day: '2026-03-01', week: '2026-W09', month: '2026-03' })
  })
  it('answers an address sending more than 20 requests a minute with a 429 and counts none of them (the updater goes on to GitHub)', async () => {
    await roomInTheMinute()
    const codes: number[] = []
    for (let i = 0; i < 25; i++) codes.push((await get(PATH, 'day=2026-12-09', { ip: '192.0.2.9', now: NOW + i })).status)
    expect(codes).toEqual([...Array(20).fill(200), ...Array(5).fill(429)])
    expect(await rows()).toEqual([{ period: '2026-12-09', version: '0.1.0-beta.32', platform: 'darwin-aarch64', count: 20 }])
    expect((await get(PATH, 'day=2026-12-09', { ip: '192.0.2.10', now: NOW + 30 })).status).toBe(200)
  }, 20_000)
  it("the owner's query (scripts/installs.sql) gives the totals per period, days first", async () => {
    await get(PATH, ALL)
    await get('/v1/updates/windows/x86_64/0.1.0-beta.32/latest.json', ALL)
    await get('/v1/updates/windows/x86_64/0.1.0-beta.32/latest.json', 'day=2026-12-09')
    const out = (await env.DB.prepare(installsSql).all<{ kind: string; period: string; installs: number }>()).results
    expect(out.map((r) => [r.kind, r.period, r.installs])).toEqual([
      ['day', '2026-12-09', 3],
      ['week', '2026-W50', 2],
      ['month', '2026-12', 2],
    ])
  })
  it("the owner's query keeps the weeks and months when there are more days than it shows", async () => {
    const add = env.DB.prepare('INSERT INTO install_counts (period, version, platform, count) VALUES (?, ?, ?, ?)')
    const batch = []
    for (let i = 0; i < 200; i++) {
      const t = new Date(Date.UTC(2026, 0, 1) + i * 86_400_000)
      const p = periodsOf(t.getUTCFullYear(), t.getUTCMonth() + 1, t.getUTCDate())
      batch.push(add.bind(p.day, '0.1.0-beta.32', 'windows-x86_64', 1))
    }
    for (let w = 1; w <= 60; w++) batch.push(add.bind(`20${w <= 53 ? '26' : '27'}-W${String(w <= 53 ? w : w - 53).padStart(2, '0')}`, '0.1.0-beta.32', 'windows-x86_64', 2))
    for (let mth = 1; mth <= 12; mth++) batch.push(add.bind(`2026-${String(mth).padStart(2, '0')}`, '0.1.0-beta.32', 'windows-x86_64', 3))
    await env.DB.batch(batch)
    const out = (await env.DB.prepare(installsSql).all<{ kind: string; period: string }>()).results
    const kinds = out.map((r) => r.kind)
    expect([kinds.filter((k) => k === 'day').length, kinds.filter((k) => k === 'week').length, kinds.filter((k) => k === 'month').length]).toEqual([90, 53, 12])
    expect(out[0].period).toBe('2026-07-19')
    expect(out[90].period).toBe('2027-W07')
    expect(out[out.length - 1].period).toBe('2026-01')
  })
})
