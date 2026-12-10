/**
 * OPEN-6 C (DESIGN.md "OPEN-6"): Openings as two tabs, in the browser harness. `?state=open6` answers as the sidecar did on a
 * copy of the 30 Nov backup (harness/open6_fixtures.json): the Ruy Lopez and the Queen's Gambit Declined saved as White (their
 * lines scheduled), three lines due, Not covered yet for both colours, Explore with the "Your level" scores. Here: the tab
 * Openings opens on, the cards and the Due today strip, Not covered yet's rows and Find one's filter, Explore's colour, sorts,
 * search and saving, Remove and Change colour, and an opening opened in its column's colour joining on its own. Layout by
 * code at 1440 x 940 and 1280 x 720 (nothing clipped or scrolling sideways). Chromium by default, WebKit with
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

const text = (page: Page, sel: string) => page.locator(sel).allInnerTexts().then((t) => t.map((s) => s.replace(/\s+/g, ' ').trim()))
const sent = (page: Page, method: string) =>
  page.evaluate(
    (m) =>
      (window as unknown as { __harness: { requestLog: { method: string; params: Record<string, unknown> }[] } }).__harness.requestLog
        .filter((r) => r.method === m)
        .map((r) => r.params),
    method,
  )
/** layout by code: nothing outside the viewport or its container sideways, nothing scrolling sideways */
async function layout(page: Page) {
  return page.evaluate(() => {
    const out: string[] = []
    if (document.documentElement.scrollWidth > window.innerWidth) out.push(`page scrollWidth ${document.documentElement.scrollWidth}`)
    const main = document.querySelector('.fams main')?.getBoundingClientRect()
    for (const el of document.querySelectorAll<HTMLElement>('.fams main, .cols, .grid, .card, .gap, .bar'))
      if (el.scrollWidth > el.clientWidth + 1) out.push(`${el.className}: scrollWidth ${el.scrollWidth} > ${el.clientWidth}`)
    if (main)
      for (const el of document.querySelectorAll<HTMLElement>('.fams main :is(.card, .gap, .bar > *, .due)')) {
        const r = el.getBoundingClientRect()
        if (r.width && (r.left < main.left - 0.5 || r.right > main.right + 0.5)) out.push(`${el.className}: [${r.left}, ${r.right}] outside [${main.left}, ${main.right}]`)
      }
    return out
  })
}

describe.skipIf(!ready)(`OPEN-6 C: your repertoire and Explore [${harnessBrowserName}]`, () => {
  beforeAll(async () => {
    const port = await freePort()
    server = await createServer({
      configFile: resolve(desktop, 'vite.harness.config.ts'),
      server: { port, strictPort: true, host: '127.0.0.1' },
      logLevel: 'silent',
    })
    await server.listen()
    base = `http://127.0.0.1:${port}`
    browser = await harnessBrowser.launch({ headless: true })
  }, 60_000)
  afterAll(async () => {
    await browser?.close()
    await server?.close()
  })

  async function open(w = 1440, h = 940): Promise<Page> {
    const page = await browser!.newPage({ viewport: { width: w, height: h } })
    await page.goto(base + '/?screen=trainer&state=open6')
    await page.getByTestId('repertoire').or(page.getByTestId('explore')).first().waitFor({ timeout: 15_000 })
    return page
  }

  it('opens on Your repertoire (two saved): the cards, Due today, Not covered yet with the Black hint', async () => {
    const page = await open()
    expect(await page.getByTestId('tab-repertoire').getAttribute('aria-selected')).toBe('true')
    expect((await text(page, '[data-testid="due-today"] .what'))[0]).toBe(
      "3 lines: Queen's Gambit Declined (Austrian Defense, Normal Defense, Three Knights Variation)")
    const white = page.getByTestId('col-white')
    expect(await white.locator('.head').innerText()).toMatch(/As White\s*2 saved/)
    expect(await text(page, '[data-testid="col-white"] [data-testid="rep-card"] .body')).toEqual([
      'Ruy Lopez 1. e4 e5 2. Nf3 Nc6 3. Bb5 0% covered · 0 of 19 lines learned 1 learning · due 3 Dec · in 470 of your games',
      "Queen's Gambit Declined 1. d4 d5 2. c4 e6 0% covered · 0 of 8 lines learned 3 learning · 3 due · in 40 of your games",
    ])
    expect(await text(page, '[data-testid="gaps-white"] .gap .body')).toEqual([
      '1…d5 Scandinavian Defense after 1.e4 · 207 of your games',
      '1…c5 Sicilian Defense after 1.e4 · 164 of your games',
      '1…c6 Caro-Kann Defense after 1.e4 · 136 of your games',
      '1…e6 French Defense after 1.e4 · 136 of your games',
      "2…Nf6 Petrov's Defense after 1.e4 e5 2.Nf3 · 112 of your games",
      '2…d6 Philidor Defense after 1.e4 e5 2.Nf3 · 111 of your games',
    ])
    expect(await page.locator('[data-testid="gaps-white"] .gmore').innerText()).toBe('1 more: 1…d6 after 1.e4 (81 games)')
    expect(await page.getByTestId('col-black').locator('.empty').innerText()).toBe('Nothing saved as Black yet.')
    expect(await text(page, '[data-testid="gaps-black"] .gap .body')).toEqual([
      "1.e4 King's Pawn Game 1,110 of your games · you usually reply 1…e5 (651) or 1…c5 (215)",
      "1.d4 Queen's Pawn Game 432 of your games · you usually reply 1…d5 (187) or 1…e5 (147)",
      '1.Nf3 Zukertort Opening 57 of your games · you usually reply 1…d5 (21)',
    ])
    // the purple "yours": the due count and the card's "3 due"
    const purple = await page.evaluate(() => [
      getComputedStyle(document.querySelector('[data-testid="due-today"] .n')!).color,
      getComputedStyle(document.querySelector('.duen')!).color,
      getComputedStyle(document.querySelector('[data-testid="tab-repertoire"]')!).borderBottomColor,
    ])
    expect(purple).toEqual(['rgb(139, 143, 248)', 'rgb(139, 143, 248)', 'rgb(139, 143, 248)'])
    expect(await layout(page)).toEqual([])
    await page.close()
  }, 60_000)

  it("Find one opens Explore at that position in that colour; saving an answer removes its row", async () => {
    const page = await open()
    await page.getByTestId('gaps-white').getByTestId('gap-row').nth(2).getByRole('button', { name: 'Find one' }).click()
    expect(await page.getByTestId('tab-explore').getAttribute('aria-selected')).toBe('true')
    expect(await page.getByTestId('find-chip').innerText()).toMatch(/After 1\.e4 c6/)
    expect(await page.getByRole('radiogroup', { name: 'Play as' }).getByRole('radio', { name: 'White' }).getAttribute('aria-checked')).toBe('true')
    const names = await text(page, '[data-testid="explore-card"] .name')
    expect(names).toContain('Caro-Kann Defense')
    expect(names).not.toContain('French Defense')
    const caro = page.getByTestId('explore-card').filter({ hasText: 'Caro-Kann Defense' })
    await caro.getByTestId('save').click()
    expect(await caro.getByTestId('save').getAttribute('aria-pressed')).toBe('true')
    expect((await sent(page, 'repertoire_save')).at(-1)).toEqual({ family: 'Caro-Kann Defense', color: 'white' })
    await page.getByTestId('tab-repertoire').click()
    await expect.poll(() => text(page, '[data-testid="col-white"] [data-testid="rep-card"] .name')).toContain('Caro-Kann Defense')
    expect((await text(page, '[data-testid="gaps-white"] .gap .gm'))).toEqual(['1…d5', '1…c5', '1…e6', '2…Nf6', '2…d6'])
    // the chip clears the filter
    await page.getByTestId('tab-explore').click()
    await page.getByTestId('find-chip').getByRole('button').click()
    expect(await page.getByTestId('find-chip').count()).toBe(0)
    await page.close()
  }, 60_000)

  it('Explore: Play as Black, the scores, Best score, the search, ⓘ', async () => {
    const page = await open()
    await page.getByTestId('tab-explore').click()
    await page.getByRole('radiogroup', { name: 'Play as' }).getByRole('radio', { name: 'Black' }).click()
    await page.getByRole('radiogroup', { name: 'Sort' }).getByRole('radio', { name: 'Best score' }).click()
    const cards = await text(page, '[data-testid="explore-card"] .name')
    // Best score: the openings from 10,000 games at your level, the drawing's order among the popular ones
    const pick = ['Caro-Kann Defense', 'French Defense', 'Sicilian Defense', 'Scandinavian Defense', "King's Indian Defense",
      'Modern Defense', 'Four Knights Game', 'Slav Defense', "Queen's Gambit Declined", "Queen's Gambit Accepted"]
    expect(cards.filter((n) => pick.includes(n))).toEqual(pick)
    expect(cards.indexOf('Benko Gambit Accepted')).toBeGreaterThan(cards.indexOf("Queen's Gambit Accepted"))   // 3,488 games
    const card = (n: string) => page.getByTestId('explore-card').filter({ has: page.locator('.name', { hasText: new RegExp(`^${n}$`) }) })
    const sic = card('Sicilian Defense')
    expect((await sic.locator('.sc').allInnerTexts()).map((s) => s.replace(/\s+/g, ' ').trim())).toEqual([
      'At your level 49.0% 4.07M games', 'You 54.8% 217 games'])
    expect(await sic.getByTestId('score-you').count()).toBe(1)
    const caro = card('Caro-Kann Defense')
    expect(await caro.getByTestId('score-you').count()).toBe(0)                                     // 13 games: under 30
    await page.getByRole('searchbox', { name: 'Find an opening' }).fill('caro')
    expect(await text(page, '[data-testid="explore-card"] .name')).toEqual(['Caro-Kann Defense'])
    await page.getByRole('searchbox', { name: 'Find an opening' }).fill('')
    await page.getByRole('button', { name: 'What the scores mean' }).click()
    expect(await page.getByTestId('scores-info').innerText()).toMatch(/a guide, not a verdict/)
    expect(await page.getByTestId('scores-info').innerText()).toMatch(/Lichess blitz games 1200–1799/)
    expect(await layout(page)).toEqual([])
    await page.close()
  }, 60_000)

  it('⋯: Change colour moves a card to the other column, Remove takes it out', async () => {
    const page = await open()
    const ruy = page.getByTestId('col-white').getByTestId('rep-card').filter({ hasText: 'Ruy Lopez' })
    await ruy.getByRole('button', { name: 'More for Ruy Lopez' }).click()
    await page.locator('.menu').getByRole('button', { name: /Change colour/ }).click()
    await expect.poll(() => text(page, '[data-testid="col-black"] [data-testid="rep-card"] .name')).toEqual(['Ruy Lopez'])
    expect((await sent(page, 'repertoire_change_color')).at(-1)).toEqual({ family: 'Ruy Lopez', color: 'white' })
    const qgd = page.getByTestId('col-white').getByTestId('rep-card').filter({ hasText: "Queen's Gambit Declined" })
    await qgd.getByRole('button', { name: "More for Queen's Gambit Declined" }).click()
    await page.locator('.menu').getByRole('button', { name: 'Remove' }).click()
    await expect.poll(() => page.getByTestId('col-white').getByTestId('rep-card').count()).toBe(0)
    expect(await page.getByTestId('col-white').locator('.empty').innerText()).toBe('Nothing saved as White yet.')
    await page.close()
  }, 60_000)

  it("Train opens the opening in its column's colour; starting a line joins it to the repertoire", async () => {
    // ?state=trainer2: the tabs worked out from that scenario's lobby (the Ruy Lopez saved as White, its lines scheduled)
    const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await page.goto(base + '/?screen=trainer&state=trainer2')
    await page.getByTestId('repertoire').waitFor({ timeout: 15_000 })
    await page.getByTestId('col-white').getByRole('button', { name: 'More for Ruy Lopez' }).click()
    await page.locator('.menu').getByRole('button', { name: /Change colour/ }).click()
    await expect.poll(() => text(page, '[data-testid="col-black"] [data-testid="rep-card"] .name')).toContain('Ruy Lopez')
    await page.getByTestId('col-black').getByTestId('rep-card').filter({ hasText: 'Ruy Lopez' }).getByRole('button', { name: 'Train' }).click()
    await page.locator('.lines button').first().waitFor({ timeout: 10_000 })
    expect((await sent(page, 'trainer_family')).at(0)).toMatchObject({ name: 'Ruy Lopez', color: 'black' })
    await page.getByRole('button', { name: /^Train this line/ }).click()
    await expect.poll(() => sent(page, 'repertoire_join')).toEqual([{ family: 'Ruy Lopez', color: 'black' }])
    await page.close()
  }, 60_000)

  it('at 1280 x 720 nothing is clipped, on either tab', async () => {
    const page = await open(1280, 720)
    expect(await layout(page)).toEqual([])
    await page.getByTestId('tab-explore').click()
    expect(await layout(page)).toEqual([])
    await page.close()
  }, 60_000)
})
