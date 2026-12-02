/**
 * OPEN-3 D (DESIGN.md "OPEN-3"): opening descriptions, shown only once the owner approves them, in the browser harness.
 * `?descriptions=test` is a test bundle (harness/open3Harness.ts): the Ruy Lopez approved as fetched, the Scandinavian Defense
 * approved and edited, the Queen's Gambit Declined not approved. Here: an approved entry shows under the opening's name with
 * "From Wikipedia" linking to the revision; an edited one says "Adapted from Wikipedia"; an unapproved one, or any with no
 * bundle approved, shows nothing and the opening's figures stay. (Analysis's description line went in OPEN-5 D.) Chromium by default, WebKit with
 * ZUGZWANG_HARNESS_BROWSER=webkit; skipped without the private fixtures.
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

async function page(url: string): Promise<Page> {
  const p = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
  await p.goto(base + url)
  return p
}
/** the trainer's opening page for a family, from the lobby */
async function openingPage(p: Page, family: RegExp) {
  await p.getByRole('button', { name: family }).first().click()
  await p.locator('[data-testid="opening-progress"]').first().waitFor({ timeout: 15_000 })   // OPEN-6 D1: no outer scroll
  await p.waitForTimeout(300)
}

describe.skipIf(!ready)(`OPEN-3 D, opening descriptions [${harnessBrowserName}]`, () => {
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

  it('an approved entry shows under the opening\'s name with "From Wikipedia" linking to its revision', async () => {
    const p = await page('/?screen=trainer&state=trainer2&descriptions=test')
    await openingPage(p, /^Ruy Lopez/)
    const d = p.locator('[data-testid="opening-description"]')
    await d.waitFor({ timeout: 10_000 })
    expect(await d.locator('.txt .body').innerText()).toMatch(/^The Ruy Lopez, also called the Spanish Opening/)
    const a = d.locator('a.credit')
    expect(await a.innerText()).toBe('From Wikipedia')
    expect(await a.getAttribute('href')).toMatch(/^https:\/\/en\.wikipedia\.org\/w\/index\.php\?title=Ruy_Lopez&oldid=\d+$/)
    // it sits in the progress section under its name line (OPEN-5 D), above the headline
    const [desc, top, head] = await Promise.all([d.boundingBox(), p.locator('[data-testid="opening-progress"] .otop').boundingBox(), p.locator('[data-testid="opening-progress"] .headline').boundingBox()])
    expect(desc!.y).toBeGreaterThanOrEqual(top!.y + top!.height - 1)
    expect(desc!.y + desc!.height).toBeLessThanOrEqual(head!.y + 1)
    expect(await p.locator('header .title').innerText()).toBe('Ruy Lopez')
    await p.close()
  }, 60_000)

  it('an edited entry says "Adapted from Wikipedia"', async () => {
    const p = await page('/?screen=trainer&state=open2&descriptions=test')
    await openingPage(p, /^Scandinavian Defense/)
    const d = p.locator('[data-testid="opening-description"]')
    await d.waitFor({ timeout: 10_000 })
    expect(await d.locator('.txt .body').innerText()).toMatch(/^The Scandinavian Defense meets 1\.e4 with 1\.\.\.d5/)
    expect(await d.locator('a.credit').innerText()).toBe('Adapted from Wikipedia')
    expect(await d.locator('a.credit').getAttribute('href')).toMatch(/oldid=\d+$/)
    await p.close()
  }, 60_000)

  it('an unapproved entry shows nothing, and the opening\'s figures stay', async () => {
    const p = await page('/?screen=trainer&state=trainer2&descriptions=test')
    await openingPage(p, /^Queen's Gambit Declined/)
    await p.locator('[data-testid="opening-progress"]').waitFor({ timeout: 10_000 })
    expect(await p.locator('[data-testid="opening-description"]').count()).toBe(0)
    expect(await p.getByText(/Wikipedia/).count()).toBe(0)
    await p.close()
    // and with nothing approved (the shipped bundle), the approved-in-test Ruy Lopez shows nothing either
    const q = await page('/?screen=trainer&state=trainer2')
    await openingPage(q, /^Ruy Lopez/)
    await q.locator('[data-testid="opening-progress"]').waitFor({ timeout: 10_000 })
    expect(await q.locator('[data-testid="opening-description"]').count()).toBe(0)
    await q.close()
  }, 60_000)
  // OPEN-5 D replaced Analysis's description line by the opening's name, a link to its page (open5.browser.test.ts)
})
