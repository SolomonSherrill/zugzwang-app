/**
 * EFFECTS-3 D (EVAL.md "EFFECTS-3"): the "what the move does" line in Review's move card and under Analysis's move line, in the
 * browser harness (?state=effects: the cards of ?state=cards, each answer with the sidecar's effects_line, none on a book move;
 * Analysis's labels with a line). Review: the line in grey under the card's sentence, "<move> <line>."; on a move with no card,
 * the line alone in the card's place; nothing on a book move. Analysis: the line under the move's label, for the move on the
 * board. FIX-2 B: none on a mistake, miss or blunder, the card's sentence kept. Layout by code: inside the card and the panel, no overflow. Chromium by default, WebKit with ZUGZWANG_HARNESS_BROWSER=webkit.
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

async function review(): Promise<Page> {
  const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
  await page.goto(base + '/?screen=review&game=main&ply=0&state=effects')
  await page.locator('cg-board:visible').first().waitFor()
  await page.getByRole('tab', { name: 'Moves' }).click()
  await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur()) // UX-2 (16): a focused tab takes ← → now
  await page.waitForTimeout(300)
  return page
}

/** steps forward until the card matches (has a card or not, a line or not); the label it shows */
async function stepTo(page: Page, want: { card: boolean; line: boolean }): Promise<string> {
  for (let i = 0; i < 90; i++) {
    const c = page.locator('[data-testid="move-card"]')
    if ((await c.count()) && (await c.getAttribute('data-has-card')) === (want.card ? '1' : '0')
      && ((await c.locator('[data-testid="card-effects"]').count()) > 0) === want.line) return (await c.locator('.san').innerText()).trim()
    await page.keyboard.press('ArrowRight')
    await page.waitForTimeout(80)
  }
  throw new Error('no such move: ' + JSON.stringify(want))
}

const inside = (page: Page, inner: string, outer: string) =>
  page.evaluate(([a, b]) => {
    const i = document.querySelector(a)!.getBoundingClientRect()
    const o = document.querySelector(b)!.getBoundingClientRect()
    const el = document.querySelector(a) as HTMLElement
    return { inside: i.left >= o.left - 0.5 && i.right <= o.right + 0.5 && i.top >= o.top - 0.5 && i.bottom <= o.bottom + 0.5, overflow: el.scrollWidth > el.clientWidth + 1 }
  }, [inner, outer])

describe.skipIf(!ready)(`EFFECTS-3 D, what the move does [${harnessBrowserName}]`, () => {
  beforeAll(async () => {
    const port = await freePort()
    server = await createServer({ configFile: resolve(desktop, 'vite.harness.config.ts'), server: { port, strictPort: true, host: '127.0.0.1' }, logLevel: 'silent' })
    await server.listen()
    base = `http://127.0.0.1:${port}`
    browser = await harnessBrowser.launch()
  }, 60_000)
  afterAll(async () => {
    await browser?.close()
    await server?.close()
  })

  it('Review: the line in grey under the card\'s sentence, "<move> <line>."', async () => {
    const page = await review()
    const san = await stepTo(page, { card: true, line: true })
    const card = page.locator('[data-testid="move-card"]')
    const fx = card.locator('[data-testid="card-effects"]')
    expect(await fx.innerText()).toMatch(/ threatens (their|White's|Black's) queen and defends (your|White's|Black's) bishop\.$/)
    expect((await fx.innerText()).startsWith(`${san} threatens `)).toBe(true)
    const say = (await card.locator('[data-testid="card-sentence"]').boundingBox())!
    const box = (await fx.boundingBox())!
    expect(box.y).toBeGreaterThanOrEqual(say.y + say.height - 0.5)
    expect(Math.abs(box.x - say.x)).toBeLessThanOrEqual(1)
    const grey = await fx.evaluate((e) => getComputedStyle(e).color)
    const text = await card.locator('[data-testid="card-sentence"]').evaluate((e) => getComputedStyle(e).color)
    expect(grey).not.toBe(text)
    expect(await inside(page, '[data-testid="card-effects"]', '[data-testid="move-card"]')).toEqual({ inside: true, overflow: false })
    await page.close()
  }, 60_000)

  it('Review: on a move with no card, the line alone in the card\'s place', async () => {
    const page = await review()
    const san = await stepTo(page, { card: false, line: true })
    const fx = page.locator('[data-testid="move-card"] [data-testid="card-effects"]')
    expect(await fx.innerText()).toMatch(/ develops (your|White's|Black's) knight\.$/)
    expect((await fx.innerText()).startsWith(`${san} develops `)).toBe(true)
    expect(await page.locator('[data-testid="move-card"] [data-testid="card-sentence"]').count()).toBe(0)
    expect(await inside(page, '[data-testid="card-effects"]', '[data-testid="move-card"]')).toEqual({ inside: true, overflow: false })
    await page.close()
  }, 60_000)

  it('FIX-2 B: no line on a mistake, miss or blunder (the stand-in sidecar sends one); the card keeps its own sentence', async () => {
    const page = await review()
    let seen = 0
    for (let i = 0; i < 120 && seen < 3; i++) {
      const c = page.locator('[data-testid="move-card"]')
      const nm = (await c.locator('.nm').count()) ? (await c.locator('.nm').innerText()).trim() : ''
      if (['Mistake', 'Miss', 'Blunder'].includes(nm)) {
        expect(await c.locator('[data-testid="card-effects"]').count()).toBe(0)
        if ((await c.getAttribute('data-has-card')) === '1') expect((await c.locator('[data-testid="card-sentence"]').innerText()).length).toBeGreaterThan(0)
        seen++
      }
      await page.keyboard.press('ArrowRight')
      await page.waitForTimeout(80)
    }
    expect(seen).toBeGreaterThan(0)
    await page.close()
  }, 90_000)

  it('Review: nothing on a book move', async () => {
    const page = await review()
    await page.keyboard.press('Home')
    await page.keyboard.press('ArrowRight')
    await page.waitForTimeout(300)
    const cls = await page.locator('[data-testid="move-card"] .nm').count() ? await page.locator('[data-testid="move-card"] .nm').innerText() : ''
    expect(cls.toLowerCase()).toContain('book')
    expect(await page.locator('[data-testid="card-effects"]').count()).toBe(0)
    await page.close()
  }, 60_000)

  it('Analysis: the line under the move line, for the move on the board', async () => {
    const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await page.addInitScript(() => localStorage.setItem('zugzwang.prefs', JSON.stringify({ explorerSource: 'elite' })))
    await page.goto(base + '/?screen=analysis&state=effects')
    await page.locator('cg-board:visible').first().waitFor()
    await page.waitForTimeout(300)
    await page.locator('[data-testid="analysis-explorer"] button.row').first().click()
    const fx = page.locator('[data-testid="move-line"] [data-testid="move-effects"]')
    await fx.waitFor({ timeout: 5000 })
    const label = (await page.locator('[data-testid="move-line"] .ml').innerText()).trim()
    const move = label.replace(/ (is|was) .*$/, '')
    expect(await fx.innerText()).toBe(`${move} opens lines for your bishop.`)
    const ml = (await page.locator('[data-testid="move-line"] .ml').boundingBox())!
    const box = (await fx.boundingBox())!
    expect(box.y).toBeGreaterThanOrEqual(ml.y + ml.height - 0.5)
    expect(await inside(page, '[data-testid="move-effects"]', '[data-testid="move-line"]')).toEqual({ inside: true, overflow: false })
    await page.close()
  }, 60_000)
  it('Analysis, with the line: only the line\'s own row moves the explorer down (FIX-1 F6\'s 616 and 643 plus its height), the Moves header in view', async () => {
    // decided for the owner (EFFECTS-3 D): the line sits under the label as the prompt says, so F6's section is one row taller on
    // a move with a line; on a move without one, F6's rule holds as before (analysis2.browser.test.ts)
    for (const [width, height] of [[1280, 720], [1366, 768], [1440, 900], [1440, 940], [1920, 1080]]) {
      const page = await browser!.newPage({ viewport: { width, height } })
      await page.addInitScript(() => localStorage.setItem('zugzwang.prefs', JSON.stringify({ explorerSource: 'elite' })))
      await page.goto(base + '/?screen=analysis&state=effects')
      await page.locator('cg-board:visible').first().waitFor()
      await page.waitForTimeout(300)
      await page.locator('[data-testid="analysis-explorer"] button.row').first().click()
      await page.locator('[data-testid="move-effects"]').waitFor({ timeout: 5000 })
      const m = await page.evaluate(() => {
        const box = (s: string) => document.querySelector(s)!.getBoundingClientRect()
        return { row: box('[data-testid="move-effects"]').height + 2, explorer: box('[data-testid="analysis-explorer"]').bottom, mh: box('.mh').bottom }
      })
      expect(m.explorer).toBeLessThanOrEqual(616 + m.row + 0.5)
      expect(m.mh).toBeLessThanOrEqual(Math.min(643 + m.row + 0.5, height))
      await page.close()
    }
  }, 90_000)
})
