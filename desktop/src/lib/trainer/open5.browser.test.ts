/**
 * OPEN-5 D (DESIGN.md "OPEN-5"; ruling 22d amended): the opening's description folded to two lines with "more", expanded in
 * place to the whole text ending with its credit's link, "less" folding it; no "more" when it fits; the credit in view while
 * folded. `?descriptions=open5` is the bundle as it will stand once reviewed (harness/open3Harness.ts): the Ruy Lopez's
 * approved short text, the Queen's Gambit Declined's approved paragraph, the Scandinavian Defense edited and short, the
 * Danish Gambit Accepted borrowing its parent's paragraph. And Analysis: no description; the opening's name links to its
 * page. Chromium by default, WebKit with ZUGZWANG_HARNESS_BROWSER=webkit; skipped without the private fixtures.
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
/** the trainer's opening page for a family, from the lobby, its description shown */
async function described(p: Page, family: RegExp) {
  // OPEN-6: an opening not in Your repertoire is opened from Explore (found by its name there)
  await p.getByTestId('repertoire').or(p.getByTestId('explore')).first().waitFor({ timeout: 15_000 })
  if (!(await p.getByRole('button', { name: family }).count())) {
    await p.getByTestId('tab-explore').click()
    await p.getByRole('searchbox', { name: 'Find an opening' }).fill(family.source.replace(/^\^/, ''))
  }
  await p.getByRole('button', { name: family }).first().click()
  await p.locator('[data-testid="opening-progress"]').first().waitFor({ timeout: 15_000 })   // OPEN-6 D1: no outer scroll
  const d = p.locator('[data-testid="opening-description"]')
  await d.waitFor({ timeout: 10_000 })
  return d
}
/** the folded text's height in lines, and whether it runs past them */
const folded = (p: Page) =>
  p.locator('[data-testid="opening-description"] .txt').evaluate((e) => {
    const lh = parseFloat(getComputedStyle(e).lineHeight)
    return { lines: Math.round(e.getBoundingClientRect().height / lh), over: e.scrollHeight > e.clientHeight + 1 }
  })
async function clickSquare(p: Page, sq: string) {
  const box = (await p.locator('cg-board:visible').first().boundingBox())!
  const s = box.width / 8
  await p.mouse.click(box.x + (sq.charCodeAt(0) - 97 + 0.5) * s, box.y + (7 - (Number(sq[1]) - 1) + 0.5) * s)
}
async function play(p: Page, uci: string) {
  await clickSquare(p, uci.slice(0, 2))
  await p.waitForTimeout(120)
  await clickSquare(p, uci.slice(2, 4))
  await p.waitForTimeout(250)
}

describe.skipIf(!ready)(`OPEN-5 D, descriptions folded and expanded [${harnessBrowserName}]`, () => {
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

  it('an approved short text: two lines, the credit in view, "more" expands it in place ending with its link, "less" folds it', async () => {
    const p = await page('/?screen=trainer&state=trainer2&descriptions=open5')
    const d = await described(p, /^Ruy Lopez/)
    expect(await d.getAttribute('data-what')).toBe('short')
    expect(await d.getAttribute('data-state')).toBe('folded')
    expect(await folded(p)).toEqual({ lines: 2, over: true })
    // the credit and "more" at the end of the second line, in view
    const tail = await d.evaluate((e) => {
      // the text's content box: UX-2 pads the clip 3 px right and below for the credit's focus ring
      const txt = e.querySelector('.txt')!, cs = getComputedStyle(txt), r = txt.getBoundingClientRect(), c = e.querySelector('.tail')!.getBoundingClientRect()
      const t = { top: r.top, right: r.right - parseFloat(cs.paddingRight), bottom: r.bottom - parseFloat(cs.paddingBottom) }
      return { bottom: Math.round(t.bottom - c.bottom), right: Math.round(t.right - c.right), inside: c.top >= t.top && c.bottom <= t.bottom + 0.5 }
    })
    expect(tail.inside).toBe(true)
    expect(Math.abs(tail.right)).toBeLessThanOrEqual(1)
    const credit = d.locator('.tail a.credit')
    expect(await credit.innerText()).toBe('From Wikipedia')
    expect(await credit.getAttribute('href')).toMatch(/^https:\/\/en\.wikipedia\.org\/w\/index\.php\?title=Ruy_Lopez&oldid=\d+$/)
    await d.getByRole('button', { name: 'more' }).click()
    expect(await d.getAttribute('data-state')).toBe('expanded')
    // the whole text, then its credit's link, inside the paragraph, at its end
    const t = await d.locator('p.txt').innerText()
    expect(t).toMatch(/attacking the knight that defends Black's e-pawn\. From Wikipedia\s*·\s*less$/)
    expect(await d.locator('p.txt a.credit').getAttribute('href')).toMatch(/oldid=\d+$/)
    await d.getByRole('button', { name: 'less' }).click()
    expect(await d.getAttribute('data-state')).toBe('folded')
    expect((await folded(p)).lines).toBe(2)
    await p.close()
  }, 60_000)

  it('an approved paragraph shows in place of the short text', async () => {
    const p = await page('/?screen=trainer&state=trainer2&descriptions=open5')
    const d = await described(p, /^Queen's Gambit Declined/)
    expect(await d.getAttribute('data-what')).toBe('paragraph')
    await d.getByRole('button', { name: 'more' }).click()
    expect(await d.locator('p.txt .body').innerText()).toMatch(/"Queen's Gambit Declined" usually refers to 2\.\.\.e6/)
    await p.close()
  }, 60_000)

  it('an edited text that fits in two lines: "Adapted from Wikipedia", no "more"', async () => {
    const p = await page('/?screen=trainer&state=open2&descriptions=open5')
    const d = await described(p, /^Scandinavian Defense/)
    expect(await folded(p)).toMatchObject({ over: false })
    expect(await d.locator('a.credit').innerText()).toBe('Adapted from Wikipedia')
    expect(await d.getByRole('button', { name: /more|less/ }).count()).toBe(0)
    await p.close()
  }, 60_000)

  it("a borrowed text is labelled with its parent's article", async () => {
    const p = await page('/?screen=trainer&state=trainer2&descriptions=open5')
    const d = await described(p, /^Danish Gambit Accepted/)
    expect(await d.locator('.tail a.credit').innerText()).toBe("From Wikipedia's article on the Danish Gambit")
    expect(await d.locator('.tail a.credit').getAttribute('href')).toMatch(/title=Danish_Gambit&oldid=\d+$/)
    await d.getByRole('button', { name: 'more' }).click()
    expect(await d.locator('p.txt').innerText()).toMatch(/good chances\. From Wikipedia's article on the Danish Gambit\s*·\s*less$/)
    await p.close()
  }, 60_000)

  it('no entry: nothing shown, the figures stay', async () => {
    const p = await page('/?screen=trainer&state=trainer2')
    await p.getByRole('button', { name: /^Ruy Lopez/ }).first().click()
    await p.locator('[data-testid="opening-progress"]').waitFor({ timeout: 15_000 })
    await p.waitForTimeout(400)
    expect(await p.locator('[data-testid="opening-description"]').count()).toBe(0)
    expect(await p.getByText(/Wikipedia/).count()).toBe(0)
    await p.close()
  }, 60_000)

  it("Analysis: no description; the opening's name under the explorer opens its page", async () => {
    const p = await page('/?screen=analysis&descriptions=open5')
    await p.locator('cg-board:visible').first().waitFor()
    await p.waitForTimeout(300)
    expect(await p.locator('[data-testid="explorer-opening"]').count()).toBe(0)
    for (const m of ['e2e4', 'd7d5', 'e4d5']) await play(p, m)
    const name = p.locator('[data-testid="analysis-explorer"] [data-testid="explorer-opening"]')
    await name.waitFor({ timeout: 10_000 })
    expect(await name.innerText()).toBe('Scandinavian Defense')
    expect(await p.locator('[data-testid="explorer-description"], [data-testid="analysis-explorer"] [data-testid="opening-description"]').count()).toBe(0)
    expect(await p.locator('[data-testid="analysis-explorer"]').getByText(/Wikipedia/).count()).toBe(0)
    await name.getByRole('button', { name: 'Scandinavian Defense' }).click()
    await p.locator('aside[aria-label="Trainer"]').waitFor({ timeout: 10_000 })
    await expect.poll(() => p.locator('header .title').innerText(), { timeout: 10_000 }).toMatch(/Scandinavian Defense/)
    await expect.poll(() => p.locator('[data-testid="opening-description"]').count(), { timeout: 10_000 }).toBe(1)
    await p.close()
  }, 60_000)

  it("Analysis: the name opens the family it names, not a broader one its ECO name contains", async () => {
    const p = await page('/?screen=analysis&descriptions=open5')
    await p.locator('cg-board:visible').first().waitFor()
    await p.waitForTimeout(300)
    for (const m of ['d2d4', 'g8f6', 'c2c4', 'e7e6', 'g1f3', 'f8b4']) await play(p, m)
    const name = p.locator('[data-testid="explorer-opening"]')
    await name.waitFor({ timeout: 10_000 })
    expect(await name.innerText()).toBe('Bogo-Indian Defense')
    await name.getByRole('button').click()
    await expect.poll(() => p.locator('header .title').innerText(), { timeout: 10_000 }).toBe('Bogo-Indian Defense')
    await p.close()
  }, 60_000)
})
