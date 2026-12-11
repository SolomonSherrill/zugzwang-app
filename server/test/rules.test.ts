/** UPDATE-1 C (UPDATES.md U8, U15): the rules file's route, and the update route's offer and withdrawn versions. */
import { env } from 'cloudflare:workers'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { handle, type Env } from '../src/app'
import { FEED_URL, releaseFeedUrl } from '../src/updates'
import { forgetRules } from '../src/rules'
import { jsonResponse, stubFetch } from './helpers'
import uptakeSql from '../scripts/uptake.sql?raw'

const NOW = Date.UTC(2026, 11, 10, 15, 0, 0)
const b64 = (s: string) => btoa(String.fromCharCode(...new TextEncoder().encode(s)))
const envelope = (doc: object) => JSON.stringify({ rules: b64(JSON.stringify(doc)), sig: 'c2ln', key: '0123456789abcdef' })
const doc = (beta: object) => ({ schema: 1, serial: 4, channels: { beta } })

async function publish(body: string, serial = 4) {
  await env.DB.prepare(
    'INSERT INTO rules_file (id, serial, body, published) VALUES (1, ?, ?, 1) ON CONFLICT (id) DO UPDATE SET serial = excluded.serial, body = excluded.body',
  ).bind(serial, body).run()
  forgetRules()
}
async function get(path: string, now = NOW, method = 'GET') {
  return await handle(new Request('https://friends.test' + path, { method, headers: { 'CF-Connecting-IP': '203.0.113.9' } }), env as Env, now)
}

beforeEach(async () => {
  await env.DB.prepare('DELETE FROM rules_file').run()
  forgetRules()
})

describe('GET /v1/rules', () => {
  it('is a 404 with no file, so the app keeps what it has', async () => {
    const r = await get('/v1/rules')
    expect(r.status).toBe(404)
  })
  it('serves the stored envelope byte for byte, cached a minute', async () => {
    const body = envelope(doc({ min_version: '0.1.0-beta.37', offer: null, withdrawn: [] }))
    await publish(body)
    const r = await get('/v1/rules')
    expect(r.status).toBe(200)
    expect(await r.text()).toBe(body)
    expect(r.headers.get('Cache-Control')).toBe('public, max-age=60')
    expect(r.headers.get('Content-Type')).toBe('application/json')
  })
  it('reads D1 at most once a minute per instance', async () => {
    await publish(envelope(doc({ min_version: null, offer: null, withdrawn: [] })), 4)
    const first = await (await get('/v1/rules')).text()
    await env.DB.prepare("UPDATE rules_file SET body = 'changed'").run()
    expect(await (await get('/v1/rules', NOW + 30_000)).text()).toBe(first)
    expect(await (await get('/v1/rules', NOW + 61_000)).text()).toBe('changed')
  })
  it('answers only GET and HEAD', async () => {
    await publish(envelope(doc({ min_version: null, offer: null, withdrawn: [] })))
    expect((await get('/v1/rules', NOW, 'POST')).status).toBe(405)
    const h = await get('/v1/rules', NOW, 'HEAD')
    expect(h.status).toBe(200)
  })
  it('writes nothing when it is read', async () => {
    await publish(envelope(doc({ min_version: null, offer: null, withdrawn: [] })))
    const before = await env.DB.prepare('SELECT COUNT(*) AS n FROM install_counts').first<{ n: number }>()
    await get('/v1/rules')
    const after = await env.DB.prepare('SELECT COUNT(*) AS n FROM install_counts').first<{ n: number }>()
    expect(after).toEqual(before)
    expect(await env.DB.prepare('SELECT COUNT(*) AS n FROM rules_file').first<{ n: number }>()).toEqual({ n: 1 })
  })
})

describe('the update route reads the rules (U15)', () => {
  const PATH = '/v1/updates/windows/x86_64/0.1.0-beta.33/latest.json'
  const latest = { version: '0.1.0-beta.38', notes: 'n', pub_date: '2026-12-11T00:00:00Z', platforms: {} }
  const older = { version: '0.1.0-beta.37', notes: 'o', pub_date: '2026-12-10T00:00:00Z', platforms: {} }
  let gh: ReturnType<typeof stubFetch>
  beforeEach(() => {
    gh = stubFetch((url) =>
      url === FEED_URL ? jsonResponse(200, latest) : url === releaseFeedUrl('0.1.0-beta.37') ? jsonResponse(200, older) : new Response('no', { status: 404 }),
    )
  })
  afterEach(() => gh.restore())

  it("serves GitHub's latest with no file", async () => {
    expect(await (await get(PATH)).json()).toEqual(latest)
  })
  it('serves the offered release instead', async () => {
    await publish(envelope(doc({ min_version: null, offer: '0.1.0-beta.37', withdrawn: ['0.1.0-beta.38'] })))
    const r = await get(PATH)
    expect(r.status).toBe(200)
    expect(await r.json()).toEqual(older)
    expect(gh.calls.map((c) => c.url)).toContain(releaseFeedUrl('0.1.0-beta.37'))
  })
  it('a withdrawn latest with no offer is "no update" (204)', async () => {
    await publish(envelope(doc({ min_version: null, offer: null, withdrawn: ['0.1.0-beta.38'] })))
    expect((await get(PATH)).status).toBe(204)
  })
  it('a file it cannot read leaves the feed as it was', async () => {
    await publish('not json at all')
    expect(await (await get(PATH)).json()).toEqual(latest)
  })
})

describe('uptake (U18): npm run installs also prints each version\'s share of a day', () => {
  it('per day, installs per version and the share, newest day first, the most used version first', async () => {
    await env.DB.prepare('DELETE FROM install_counts').run()
    const add = env.DB.prepare('INSERT INTO install_counts (period, version, platform, count) VALUES (?, ?, ?, ?)')
    await env.DB.batch([
      add.bind('2026-12-10', '0.1.0-beta.37', 'darwin-aarch64', 3), add.bind('2026-12-10', '0.1.0-beta.33', 'windows-x86_64', 1),
      add.bind('2026-12-10', '0.1.0-beta.37', 'windows-x86_64', 1),
      add.bind('2026-12-09', '0.1.0-beta.33', 'windows-x86_64', 2), add.bind('2026-W50', '0.1.0-beta.33', 'windows-x86_64', 9),
    ])
    const out = (await env.DB.prepare(uptakeSql).all()).results
    expect(out).toEqual([
      { day: '2026-12-10', version: '0.1.0-beta.37', installs: 4, share_pct: 80 },
      { day: '2026-12-10', version: '0.1.0-beta.33', installs: 1, share_pct: 20 },
      { day: '2026-12-09', version: '0.1.0-beta.33', installs: 2, share_pct: 100 },
    ])
  })
})
