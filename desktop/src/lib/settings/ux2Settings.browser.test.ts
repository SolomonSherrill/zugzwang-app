/**
 * UX-2 B settings (DESIGN.md "UX-2", the read's items 53, 54, 56, 57, 58; review/scratch/ux2/fixes-settings.md) in the harness
 * browser: the five piece sets on one row, About's error in place of the version lines only, the sections in the ruled order,
 * Friends' neutral skeleton while its status is read, and Settings' spacing on the token scale. Chromium by default, WebKit with
 * ZUGZWANG_HARNESS_BROWSER=webkit. Skipped without the private fixtures.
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
const sec = (p: Page, id: string) => p.locator(`section[aria-labelledby="${id}"]`)
/** a computed style of the first element matching sel */
const css = (p: Page, sel: string, prop: string) => p.locator(sel).first().evaluate((e, pr) => getComputedStyle(e).getPropertyValue(pr), prop)

async function open(query = ''): Promise<Page> {
  const p = await browser!.newPage({ viewport: { width: 1440, height: 900 } })
  await p.goto(base + '/?screen=settings' + query)
  return p
}

describe.skipIf(!ready)(`UX-2 B settings [${harnessBrowserName}]`, () => {
  beforeAll(async () => {
    const port = await freePort()
    server = await createServer({ configFile: resolve(desktop, 'vite.harness.config.ts'), server: { port, strictPort: true, host: '127.0.0.1' }, logLevel: 'silent' })
    await server.listen()
    base = `http://127.0.0.1:${port}`
    browser = await harnessBrowser.launch({ headless: true })
  }, 60_000)
  afterAll(async () => {
    await browser?.close()
    await server?.close()
  })

  it('53: the five piece sets sit on one row (88 px swatches, 12 px gaps), inside the row', async () => {
    const p = await open()
    const group = p.locator('[aria-label="Piece set"]')
    await group.locator('[role=radio]').first().waitFor()
    const f = await group.evaluate((g) => {
      const r = g.getBoundingClientRect()
      const bs = [...g.querySelectorAll('[role=radio]')].map((b) => b.getBoundingClientRect())
      return {
        n: bs.length,
        tops: [...new Set(bs.map((b) => Math.round(b.top)))],
        swatches: [...new Set([...g.querySelectorAll('.swatch')].map((s) => Math.round(s.getBoundingClientRect().width)))],
        gaps: [...new Set(bs.slice(1).map((b, i) => Math.round(b.left - bs[i].right)))],
        overflow: g.scrollWidth - g.clientWidth,
        past: Math.round(bs[bs.length - 1].right - r.right),
      }
    })
    expect(f.n).toBe(5)
    expect(f.tops).toHaveLength(1)
    expect(f.swatches).toEqual([88])
    expect(f.gaps).toEqual([12])
    expect(f.overflow).toBeLessThanOrEqual(0)
    expect(f.past).toBeLessThanOrEqual(0)
    await p.close()
  }, 60_000)

  it("54: when only app_info fails, the error replaces the version lines; the licences, credits and links stay", async () => {
    const p = await open('&fail=app_info')
    const about = sec(p, 's-about')
    await expect.poll(() => about.textContent()).toContain("The build's details could not be read:")
    expect(await about.locator('[data-part=version]').textContent()).toContain("The build's details could not be read:")
    expect(await about.getByRole('button', { name: 'Try again' }).count()).toBe(1)
    expect(await about.locator('[data-part=classifier]').count()).toBe(0)
    expect(await about.locator('[data-testid=skeleton]').count()).toBe(0)
    expect(await about.locator('[data-section=about]').getAttribute('aria-busy')).toBe('false')
    expect(await about.locator('[data-part=licences] button').count()).toBe(6)
    expect(await about.textContent()).toContain('Lichess puzzle database')
    expect(await about.getByRole('button', { name: 'Maia-3 source' }).isEnabled()).toBe(true)
    // these two need the build's details
    for (const name of ['Source code', 'Stockfish 18 source']) expect(await about.getByRole('button', { name }).isDisabled(), name).toBe(true)
    // a licence still opens
    await about.getByRole('button', { name: 'Zugzwang licence' }).click()
    await about.locator('pre.lic').waitFor()
    await p.close()
  }, 60_000)

  it('56: the sections in the ruled order, then the newer ones in their own order, About last', async () => {
    const p = await open()
    await sec(p, 's-about').waitFor()
    const order = await p.locator('main section h2').allInnerTexts()
    expect(order.map((t) => t.trim())).toEqual([
      'Accounts', 'Game sync', 'Engine', 'Opening book', 'Appearance',
      'Board and play', 'Review', 'Sound', 'Friends', 'Humanlike model', 'Backups', 'Getting started', 'About',
    ])
    await p.close()
  }, 60_000)

  it('57: Friends draws a neutral skeleton while its status is read; "Opening…" is only what a screen reader hears', async () => {
    const p = await open('&latency=5000')
    const friends = sec(p, 's-friends')
    const sk = friends.locator('[data-testid=skeleton]')
    await sk.waitFor()
    expect(await sk.getAttribute('role')).toBe('status')
    expect(await sk.getAttribute('aria-busy')).toBe('true')
    expect(await sk.getAttribute('aria-label')).toBe('Opening…')
    expect(await friends.locator('.body').innerText()).not.toContain('Opening…')
    expect(await sk.locator('.ph').count()).toBe(3)
    // and the reply replaces it
    await expect.poll(() => sk.count(), { timeout: 20_000 }).toBe(0)
    expect(await friends.locator('.body').innerText()).not.toContain('Opening…')
    await p.close()
  }, 60_000)

  it("58: Settings' spacing on the token scale (14 → 16, 18 → 16, 32 → 28, 10 → 8)", async () => {
    const p = await open()
    await p.locator('[data-testid=backup-last]').waitFor()
    await sec(p, 's-book').locator('li').first().waitFor()
    await sec(p, 's-maia').locator('li .act').first().waitFor()
    await p.locator('[data-section=engine]').waitFor()
    expect(await css(p, 'section[aria-labelledby="s-accounts"]', 'column-gap')).toBe('28px')
    expect(await css(p, '[data-testid=settings-sound]', 'row-gap')).toBe('16px')
    expect(await css(p, '[data-testid=settings-backups]', 'row-gap')).toBe('16px')
    expect(await css(p, 'section[aria-labelledby="s-friends"] .friends', 'row-gap')).toBe('16px')
    expect(await css(p, 'section[aria-labelledby="s-appearance"] .cap', 'padding-top')).toBe('16px')
    expect(await css(p, '[aria-label="Board colours"]', 'column-gap')).toBe('16px')
    expect(await css(p, '[data-section=engine]', 'padding')).toBe('8px 12px')
    expect(await css(p, 'section[aria-labelledby="s-book"] li', 'padding')).toBe('8px 12px')
    expect(await css(p, 'section[aria-labelledby="s-maia"] li', 'padding')).toBe('8px 12px')
    expect(await css(p, 'section[aria-labelledby="s-maia"] li .act', 'column-gap')).toBe('8px')
    expect(await css(p, 'section[aria-labelledby="s-accounts"] input', 'padding')).toBe('6px 8px')
    await sec(p, 's-about').getByRole('button', { name: 'Zugzwang licence' }).click()
    expect(await css(p, 'pre.lic', 'padding')).toBe('8px 12px')
    await p.close()
  }, 60_000)
})
