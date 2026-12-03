/**
 * FIX-1 E1–E3 in the harness browser (Chromium, or WebKit with ZUGZWANG_HARNESS_BROWSER=webkit): the welcome on a new
 * install and only there, the username check stopping Continue, Continue's sync and the walkthrough with its progress,
 * the latest game's report opening once analysed, Skip, Try it, the one-time hints and "Show me around again" (Settings
 * and ⌘K). Layout by code: the welcome's panel inside the window and nothing in it overflowing, at 1440 × 940 and
 * 1280 × 720. Skipped without the private fixtures.
 */
import { existsSync } from 'node:fs'
import { createServer as netServer } from 'node:net'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { afterAll, beforeAll, describe, expect, it } from 'vitest'
import type { Browser, Page } from 'playwright'
import { harnessBrowser, harnessBrowserInstalled, harnessBrowserName } from '../../../harness/browser'
import { createServer, type ViteDevServer } from 'vite'

const here = dirname(fileURLToPath(import.meta.url))
const desktop = resolve(here, '..', '..', '..')
const fixtures = process.env.ZUGZWANG_UI_FIXTURES ?? resolve(desktop, '..', 'review', 'ui_fixtures')
const ready = harnessBrowserInstalled() && existsSync(resolve(fixtures, 'fixtures.json'))

function freePort(): Promise<number> {
  return new Promise((ok, fail) => {
    const s = netServer()
    s.once('error', fail)
    s.listen(0, '127.0.0.1', () => {
      const p = (s.address() as { port: number }).port
      s.close(() => ok(p))
    })
  })
}
let server: ViteDevServer | null = null
let browser: Browser | null = null
let base = ''
const up = async () => {
  const port = await freePort()
  server = await createServer({
    configFile: resolve(desktop, 'vite.harness.config.ts'),
    server: { port, strictPort: true, host: '127.0.0.1' },
    logLevel: 'silent',
  })
  await server.listen()
  base = `http://127.0.0.1:${port}`
  browser = await harnessBrowser.launch({ headless: true })
}
const down = async () => {
  await browser?.close()
  await server?.close()
}
type Req = { method: string; params: Record<string, unknown> }
const requests = (p: Page) => p.evaluate(() => (window as unknown as { __harness: { requestLog: Req[] } }).__harness.requestLog.map((r) => ({ method: r.method, params: r.params })))

async function open(url: string, o: { size?: { width: number; height: number }; storage?: Record<string, string> } = {}) {
  const page = await browser!.newPage({ viewport: o.size ?? { width: 1440, height: 940 } })
  if (o.storage)
    await page.addInitScript((s) => {
      if (sessionStorage.getItem('seeded')) return
      sessionStorage.setItem('seeded', '1')
      for (const [k, v] of Object.entries(s)) localStorage.setItem(k, v)
    }, o.storage)
  await page.goto(base + url)
  return page
}
const form = (p: Page) => p.locator('[data-testid=welcome-form]')
const card = (p: Page) => p.locator('[data-testid=tour]')
async function fill(p: Page, chesscom: string) {
  await form(p).getByPlaceholder('Username').first().fill(chesscom)
  await form(p).getByRole('button', { name: 'Continue' }).click()
}
/** the welcome's boxes against the window and each other: clipped or overflowing ones, by name */
async function layout(p: Page) {
  return p.evaluate(() => {
    const bad: string[] = []
    const W = innerWidth
    const H = innerHeight
    const root = document.querySelector('[data-testid=welcome]') as HTMLElement
    const panel = root.querySelector('[data-testid=welcome-form], [data-testid=tour], [data-testid=welcome-wait]') as HTMLElement
    const r = panel.getBoundingClientRect()
    if (r.left < 0 || r.top < 0 || r.right > W || r.bottom > H) bad.push(`panel outside the window: ${JSON.stringify(r)}`)
    // an element's box as drawn: cut by every ancestor that clips (an indeterminate bar's stripe runs past its track)
    const drawn = (el: Element) => {
      const b = el.getBoundingClientRect()
      let l = b.left
      let rt = b.right
      for (let a = el.parentElement; a && a !== panel; a = a.parentElement) {
        if (getComputedStyle(a).overflowX === 'visible') continue
        const ab = a.getBoundingClientRect()
        l = Math.max(l, ab.left)
        rt = Math.min(rt, ab.right)
      }
      return { left: l, right: rt, width: Math.max(0, rt - l), height: b.height }
    }
    for (const el of panel.querySelectorAll<HTMLElement>('*')) {
      const b = drawn(el)
      if (b.width === 0 && b.height === 0) continue
      if (b.left < r.left - 0.5 || b.right > r.right + 0.5) bad.push(`${el.tagName}.${el.className} outside the panel`)
      if (el.scrollWidth > el.clientWidth + 1 && getComputedStyle(el).overflowX !== 'visible') bad.push(`${el.tagName}.${el.className} overflows`)
    }
    if (root.scrollHeight > root.clientHeight + 1) bad.push('the welcome scrolls')
    return bad
  })
}

describe.skipIf(!ready)(`the first impression (FIX-1 E) [${harnessBrowserName}]`, () => {
  beforeAll(up, 60_000)
  afterAll(down)

  it('a new install opens on the welcome; an install with games or an account does not', async () => {
    const p = await open('/?state=welcome')
    await form(p).waitFor()
    await p.close()
    const q = await open('/')
    await q.locator('main.content').waitFor()
    await q.waitForTimeout(800)
    expect(await q.locator('[data-testid=welcome]').count()).toBe(0)
    await q.close()
    const r = await open('/?state=welcome', { storage: { 'zugzwang-accounts': JSON.stringify({ chesscom: 'me', lichess: '' }) } })
    await r.waitForTimeout(800)
    expect(await r.locator('[data-testid=welcome]').count()).toBe(0)
    expect((await requests(r)).some((x) => x.method === 'list_games' && x.params.limit === 1)).toBe(false)
    await r.close()
  }, 60_000)

  it('a name its site has no player by stops Continue; nothing is saved or synced', async () => {
    const p = await open('/?state=welcome')
    await fill(p, 'nobody')
    await expect.poll(() => form(p).textContent()).toContain('No Chess.com player named nobody')
    expect(await card(p).count()).toBe(0)
    expect((await requests(p)).some((x) => x.method === 'start_sync')).toBe(false)
    expect(await p.evaluate(() => localStorage.getItem('zugzwang-accounts'))).toBeNull()
    await p.close()
  }, 60_000)

  it('Continue saves the name, syncs, walks through the cards with the progress, then opens the latest report', async () => {
    const p = await open('/?state=welcome&syncMs=400')
    await fill(p, 'me')
    await card(p).waitFor()
    const sync = (await requests(p)).find((x) => x.method === 'start_sync')
    expect(sync?.params).toEqual({ lichess: '', chesscom: 'me' })
    expect(JSON.parse((await p.evaluate(() => localStorage.getItem('zugzwang-accounts')))!)).toEqual({ lichess: '', chesscom: 'me' })
    const progress = p.locator('[data-testid=tour-progress]')
    await expect.poll(() => progress.textContent(), { timeout: 5000 }).toMatch(/Analysing \d of 6 games/)
    const ids: string[] = []
    for (;;) {
      ids.push((await card(p).getAttribute('data-card'))!)
      const next = card(p).getByRole('button', { name: 'Next' })
      if (!(await next.count())) break
      await next.click()
    }
    expect(ids).toEqual(['reports', 'coach', 'openings', 'play'])
    await card(p).getByRole('button', { name: 'Done' }).click()
    await p.locator('aside[aria-label="Game report"]').waitFor({ timeout: 10_000 })
    await p.close()
  }, 60_000)

  it("while the cards are on view, a ready report is offered, not forced; Skip then opens it", async () => {
    const p = await open('/?state=welcome&syncMs=100')
    await fill(p, 'me')
    await card(p).waitFor()
    await p.getByRole('button', { name: 'Open your latest game' }).waitFor({ timeout: 5000 })
    expect(await card(p).getAttribute('data-card')).toBe('reports')
    await card(p).getByRole('button', { name: 'Skip' }).click()
    await p.locator('aside[aria-label="Game report"]').waitFor({ timeout: 10_000 })
    await p.close()
  }, 60_000)

  it('Skip on the welcome goes Home and the welcome never shows again; Try it opens its section', async () => {
    const p = await open('/?state=welcome')
    await form(p).getByRole('button', { name: 'Skip' }).click()
    await p.waitForTimeout(300)
    expect(await p.locator('[data-testid=welcome]').count()).toBe(0)
    expect(await p.evaluate(() => localStorage.getItem('zugzwang-welcome'))).toBe('skipped')
    await p.reload()
    await p.waitForTimeout(800)
    expect(await p.locator('[data-testid=welcome]').count()).toBe(0)
    await p.close()
    const q = await open('/?state=welcome&syncMs=5000')
    await fill(q, 'me')
    await card(q).getByRole('button', { name: 'Next' }).click()
    await card(q).getByRole('button', { name: 'Try it' }).click()
    await q.getByRole('heading', { name: 'Coach', level: 1 }).waitFor()
    expect((await requests(q)).some((x) => x.method === 'client_error')).toBe(false)
    await q.close()
  }, 60_000)

  it("the sync's end is said when it finds nothing or stops", async () => {
    const p = await open('/?state=welcome-empty')
    await fill(p, 'me')
    await expect.poll(() => p.locator('[data-testid=tour-progress]').textContent(), { timeout: 5000 }).toContain('No games were found')
    await p.close()
    const q = await open('/?state=welcome-failed')
    await fill(q, 'me')
    await expect.poll(() => q.locator('[data-testid=tour-progress]').textContent(), { timeout: 5000 }).toContain('The sync stopped: Chess.com did not answer')
    await q.close()
  }, 60_000)

  it('hints show on a new install, once per section until Got it; never on an install that was not welcomed', async () => {
    const p = await open('/?state=welcome')
    await form(p).getByRole('button', { name: 'Skip' }).click()
    for (const [label, route] of [['Coach', 'coach'], ['Openings', 'trainer'], ['Insights', 'insights'], ['Puzzles', 'puzzles'], ['Analysis', 'analysis']]) {
      await p.locator('nav').getByRole('button', { name: new RegExp(`^${label}`) }).first().click()
      const hint = p.locator('[data-testid=hint]')
      await hint.waitFor()
      expect(await hint.getAttribute('data-route')).toBe(route)
      await hint.getByRole('button', { name: 'Got it' }).click()
      expect(await hint.count()).toBe(0)
    }
    await p.reload()
    await p.locator('nav').getByRole('button', { name: /^Coach/ }).first().click()
    await p.waitForTimeout(300)
    expect(await p.locator('[data-testid=hint]').count()).toBe(0)
    await p.close()
    const q = await open('/?screen=coach')
    await q.getByRole('heading', { name: 'Coach', level: 1 }).waitFor()
    expect(await q.locator('[data-testid=hint]').count()).toBe(0)
    await q.close()
  }, 60_000)

  it('"Show me around again" in Settings and ⌘K replays the walkthrough and the hints', async () => {
    const p = await open('/?screen=settings')
    await p.getByRole('button', { name: 'Show me around again' }).click()
    await card(p).waitFor()
    expect(await card(p).getAttribute('data-card')).toBe('reports')
    await card(p).getByRole('button', { name: 'Skip' }).click()
    await p.locator('nav').getByRole('button', { name: /^Coach/ }).first().click()
    await p.locator('[data-testid=hint][data-route=coach]').waitFor()
    await p.close()
    const q = await open('/')
    await q.locator('main.content').waitFor()
    await q.keyboard.press(process.platform === 'darwin' ? 'Meta+k' : 'Control+k')
    await q.keyboard.type('Show me around')
    await q.keyboard.press('Enter')
    await card(q).waitFor()
    await q.close()
  }, 60_000)

  for (const size of [{ width: 1440, height: 940 }, { width: 1280, height: 720 }]) {
    it(`lays out inside the window at ${size.width} × ${size.height}: the form, a card with progress, the wait`, async () => {
      const p = await open('/?state=welcome-hold&syncMs=200', { size })
      await form(p).waitFor()
      await fill(p, 'offline')
      // CHECK-1 E: the answer comes from the page's stand-in after 150 ms; under a full machine (gate C3 at d2deafe8) its timer
      // ran more than poll's default 10 s late. Wait for the answer within the test's own budget; what is checked is unchanged
      await expect.poll(() => form(p).count().then(async (n) => (n ? form(p).textContent() : '')), { timeout: 40_000 }).not.toContain('Checking')
      // a site that cannot be reached does not stop Continue
      await card(p).waitFor()
      expect(await layout(p)).toEqual([])
      await p.locator('[data-testid=tour-progress] [role=progressbar]').waitFor()
      const pr = await p.locator('[data-testid=tour-progress]').boundingBox()
      const cr = await card(p).boundingBox()
      expect(Math.round(pr!.x)).toBe(Math.round(cr!.x))
      expect(Math.round(pr!.width)).toBe(Math.round(cr!.width))
      await card(p).getByRole('button', { name: 'Skip' }).click()
      await p.locator('[data-testid=welcome-wait]').waitFor()
      expect(await layout(p)).toEqual([])
      await p.close()
      const q = await open('/?state=welcome', { size })
      await form(q).waitFor()
      expect(await layout(q)).toEqual([])
      await q.close()
    }, 60_000)
  }
})
