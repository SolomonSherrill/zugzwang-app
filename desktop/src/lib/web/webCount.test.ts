import { describe, expect, it } from 'vitest'
import { sendWebCount, webCountBody, SITE_ORIGIN } from './webCount'
import serverSrc from '../../../../server/src/updates.ts?raw'

const NOW = new Date(2026, 11, 12, 15, 0, 0)
const SITE = 'https://zugzwangapp.com'
const mem = (v: string | null = null) => ({ v, get() { return this.v }, set(x: string) { this.v = x } })

describe("the website's visit count (WEB-1 F, Y13)", () => {
  it('posts the periods not yet sent and the version, as the app marks them', () => {
    expect(webCountBody({ on: true, origin: SITE, version: '0.1.0-beta.38', now: NOW, sent: null })).toBe(
      JSON.stringify({ version: '0.1.0-beta.38', count: 'day=2026-12-12, week=2026-W50, month=2026-12' }),
    )
    expect(webCountBody({ on: true, origin: SITE, version: '0.1.0-beta.38', now: NOW, sent: JSON.stringify({ day: '2026-12-11', week: '2026-W50', month: '2026-12' }) })).toBe(
      JSON.stringify({ version: '0.1.0-beta.38', count: 'day=2026-12-12' }),
    )
  })
  it('sends nothing with the switch off, from another address, with no release version, or when all is sent', () => {
    const base = { on: true, origin: SITE, version: '0.1.0-beta.38', now: NOW, sent: null }
    expect(webCountBody({ ...base, on: false })).toBeNull()
    for (const origin of ['http://localhost:8833', 'http://127.0.0.1:5173', 'https://evil.test', 'http://zugzwangapp.com',
      'https://web1-preview.zugzwang-site.pages.dev', 'https://zugzwang-site.pages.dev', 'https://api.zugzwangapp.com'])
      expect(webCountBody({ ...base, origin })).toBeNull()
    expect(webCountBody({ ...base, origin: 'https://www.zugzwangapp.com' })).not.toBeNull()
    expect(webCountBody({ ...base, version: 'dev' })).toBeNull()
    expect(webCountBody({ ...base, version: null })).toBeNull()
    expect(webCountBody({ ...base, sent: JSON.stringify({ day: '2026-12-12', week: '2026-W50', month: '2026-12' }) })).toBeNull()
  })
  it('records the periods as the post goes out, even when it fails, and never throws', async () => {
    const store = mem()
    const posted: string[] = []
    const got = await sendWebCount({ on: true, origin: SITE, version: '0.1.0-beta.38', now: NOW, store,
      post: async (b) => { posted.push(b); throw new Error('offline') } })
    expect(got).toBe(posted[0])
    expect(JSON.parse(store.v!)).toEqual({ day: '2026-12-12', week: '2026-W50', month: '2026-12' })
    expect(await sendWebCount({ on: true, origin: SITE, version: '0.1.0-beta.38', now: NOW, store, post: async (b) => posted.push(b) })).toBeNull()
    expect(posted.length).toBe(1)
  })
  it("names the same addresses as the server's CORS", () => {
    expect(serverSrc.replace(/\r\n/g, '\n')).toContain('export const SITE_ORIGIN = ' + String(SITE_ORIGIN) + '\n')
  })
})
