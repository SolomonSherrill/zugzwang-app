/** WEB-1 F (WEB.md Y13): the website's anonymous visit count and the site's CORS (src/updates.ts, src/app.ts). */
import { env } from 'cloudflare:workers'
import { roomInTheMinute } from './helpers'
import { beforeEach, describe, expect, it } from 'vitest'
import { handle, type Env } from '../src/app'
import { SITE_ORIGIN } from '../src/updates'

const NOW = Date.UTC(2026, 11, 12, 15, 0, 0) // Saturday 12 December 2026, 15:00 UTC
const ALL = 'day=2026-12-12, week=2026-W50, month=2026-12'
const SITE = 'https://zugzwangapp.com'

let ipSeq = 0
async function send(path: string, o: { body?: string; method?: string; origin?: string | null; ip?: string; type?: string } = {}) {
  const headers: Record<string, string> = { 'CF-Connecting-IP': o.ip ?? `198.51.100.${++ipSeq % 250}` }
  if (o.origin !== null) headers.Origin = o.origin ?? SITE
  if (o.body !== undefined) headers['Content-Type'] = o.type ?? 'text/plain;charset=UTF-8'
  return await handle(new Request('https://friends.test' + path, { method: o.method ?? 'POST', headers, body: o.body }), env as Env, NOW)
}
const count = (version: string, marks: string, o = {}) => send('/v1/count/web', { body: JSON.stringify({ version, count: marks }), ...o })
async function rows() {
  return (await env.DB.prepare('SELECT period, version, platform, count FROM install_counts ORDER BY period').all()).results
}

beforeEach(async () => {
  await env.DB.prepare('DELETE FROM install_counts').run()
})

describe('the visit count', () => {
  it('adds 1 per period to the (version, "web") rows and stores nothing else', async () => {
    const r = await count('0.1.0-beta.38', ALL)
    expect(r.status).toBe(204)
    expect(await rows()).toEqual([
      { period: '2026-12', version: '0.1.0-beta.38', platform: 'web', count: 1 },
      { period: '2026-12-12', version: '0.1.0-beta.38', platform: 'web', count: 1 },
      { period: '2026-W50', version: '0.1.0-beta.38', platform: 'web', count: 1 },
    ])
    await count('0.1.0-beta.38', 'day=2026-12-12')
    expect((await rows()).find((x) => x.period === '2026-12-12')?.count).toBe(2)
  })
  it('counts nothing for a bad version, a bad or far-off marker, or a body that is not the object', async () => {
    for (const r of [
      await count('dev', ALL),
      await count('0.1.0-beta.38', 'day=2026-11-01'),
      await count('0.1.0-beta.38', 'day=2026-12-12, day=2026-12-12'),
      await send('/v1/count/web', { body: 'day=2026-12-12' }),
      await send('/v1/count/web', { body: '{"version": "0.1.0-beta.38"}' }),
    ])
      expect(r.status).toBe(204)
    expect(await rows()).toEqual([])
  })
  it('refuses another method, a large body, and too many from one address', async () => {
    await roomInTheMinute()
    expect((await send('/v1/count/web', { method: 'GET' })).status).toBe(405)
    expect((await send('/v1/count/web', { body: 'x'.repeat(201) })).status).toBe(413)
    let last = 0
    for (let i = 0; i < 21; i++) last = (await count('0.1.0-beta.38', 'day=2026-12-12', { ip: '192.0.2.77' })).status
    expect(last).toBe(429)
  }, 20_000)
})

describe("the website's CORS", () => {
  it('answers the site, www and the previews, and no one else', () => {
    for (const o of [SITE, 'https://www.zugzwangapp.com', 'https://zugzwang-site.pages.dev', 'https://web1-preview.zugzwang-site.pages.dev', 'https://abc123.zugzwang-site.pages.dev'])
      expect(SITE_ORIGIN.test(o)).toBe(true)
    for (const o of ['http://zugzwangapp.com', 'https://zugzwangapp.com.evil.test', 'https://evil.test', 'https://x.zugzwang-web0.pages.dev', 'https://zugzwangapp.com:8443'])
      expect(SITE_ORIGIN.test(o)).toBe(false)
  })
  it("sets Access-Control-Allow-Origin and Cross-Origin-Resource-Policy on the site's routes for the site only", async () => {
    const ok = await count('0.1.0-beta.38', ALL)
    expect(ok.headers.get('Access-Control-Allow-Origin')).toBe(SITE)
    expect(ok.headers.get('Cross-Origin-Resource-Policy')).toBe('cross-origin')
    const other = await count('0.1.0-beta.38', ALL, { origin: 'https://evil.test' })
    expect(other.headers.get('Access-Control-Allow-Origin')).toBeNull()
    const none = await send('/v1/rules', { method: 'GET', origin: null })
    expect(none.headers.get('Access-Control-Allow-Origin')).toBeNull()
    const rules = await send('/v1/rules', { method: 'GET' })
    expect(rules.headers.get('Access-Control-Allow-Origin')).toBe(SITE)
  })
  it("answers the browser's preflight for a report from the site, and refuses it from elsewhere", async () => {
    const p = await send('/v1/reports', { method: 'OPTIONS' })
    expect(p.status).toBe(204)
    expect(p.headers.get('Access-Control-Allow-Origin')).toBe(SITE)
    expect(p.headers.get('Access-Control-Allow-Headers')).toBe('Content-Type')
    expect((await send('/v1/reports', { method: 'OPTIONS', origin: 'https://evil.test' })).status).toBe(403)
  })
})
