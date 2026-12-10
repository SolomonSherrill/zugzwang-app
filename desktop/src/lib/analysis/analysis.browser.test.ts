/**
 * ANALYSIS-1 C: the Analysis section in the browser harness at 1440 x 940 (DESIGN.md "Owner rulings, 2026-11-29 (ANALYSIS-1
 * ...)"): the sidebar item after Games; the explorer (a row plays its move; the download offer, then rows; Your games while
 * indexed; Your level's band and where it came from); the engine lines live to the maximum depth, paused and resumed; a
 * move annotated by right-click (a glyph and a comment); the board kept between visits. Chromium by default, WebKit with
 * ZUGZWANG_HARNESS_BROWSER=webkit.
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

async function open(url: string, prefs?: Record<string, unknown>): Promise<Page> {
  const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
  if (prefs) await page.addInitScript((p) => localStorage.setItem('zugzwang.prefs', JSON.stringify(p)), prefs)
  await page.goto(base + url)
  await page.locator('cg-board:visible').first().waitFor()
  await page.waitForTimeout(300)
  return page
}
const explorer = (page: Page) => page.locator('[data-testid="analysis-explorer"]')

describe.skipIf(!ready)(`ANALYSIS-1 C, the Analysis section [${harnessBrowserName}]`, () => {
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

  it('ruling 1: Analysis is a sidebar item after Games, and opens the analysis board', async () => {
    const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await page.goto(base + '/?screen=games')
    await page.locator('nav[aria-label="Sidebar"]').waitFor()
    const labels = await page.locator('nav[aria-label="Sidebar"] .item, nav[aria-label="Sidebar"] a, nav[aria-label="Sidebar"] button').allInnerTexts()
    const names = labels.map((s) => s.trim()).filter(Boolean)
    expect(names.indexOf('Analysis')).toBe(names.indexOf('Games') + 1)
    await page.getByRole('button', { name: 'Analysis', exact: true }).first().click()
    await page.locator('cg-board:visible').first().waitFor()
    expect(await page.locator('header .title').first().innerText()).toBe('Analysis')
    await page.close()
  }, 30_000)

  it('ruling 4: an explorer row plays its move', async () => {
    const page = await open('/?screen=analysis', { explorerSource: 'elite' })
    const first = explorer(page).locator('button.row').first()
    await first.waitFor()
    const san = (await first.locator('.san').innerText()).trim()
    await first.click()
    await expect.poll(() => page.locator('[role="grid"][aria-label="Moves"] .cell[data-ply="0"]').innerText(), { timeout: 4000 }).toContain(san)
    expect(await page.locator('.tomove').innerText()).toContain('Black to move')
    await page.close()
  }, 30_000)

  it('CHECK-1 D2: the side to move stands first, left of "Reset board" ("● White to move", then "Reset board", then the rest)', async () => {
    const page = await open('/?screen=analysis', { explorerSource: 'elite' })
    const actions = page.locator('header .actions').first()
    await actions.locator('[data-testid="to-move"]').waitFor()
    const order = await actions.evaluate((el) =>
      [...el.children].filter((c) => (c as HTMLElement).offsetWidth > 0).map((c) => (c as HTMLElement).innerText.trim()))
    expect(order[0]).toBe('White to move')
    expect(order[1]).toBe('Reset board')
    expect(order.slice(2, 4)).toEqual(['Copy FEN', 'Copy PGN'])
    const dot = (await actions.locator('[data-testid="to-move"]').boundingBox())!
    const reset = (await actions.getByRole('button', { name: 'Reset board' }).boundingBox())!
    expect(dot.x + dot.width).toBeLessThanOrEqual(reset.x)
    expect(Math.abs(dot.y + dot.height / 2 - (reset.y + reset.height / 2))).toBeLessThan(2)
    await page.close()
  }, 30_000)

  it('ruling 4: a source not downloaded offers the download, then shows its rows', async () => {
    const page = await open('/?screen=analysis&state=explorer-missing', { explorerSource: 'elite' })
    const dl = explorer(page).getByRole('button', { name: 'Download' })
    await dl.waitFor()
    expect(await explorer(page).locator('.dl').innerText()).toContain('The elite explorer is a 23 MB download')
    await dl.click()
    await explorer(page).locator('button.row').first().waitFor({ timeout: 4000 })
    await page.close()
  }, 30_000)

  it('ruling 5 and ANALYSIS-2 B1: a small band picker shows the band, its source in the tooltip; no caption or credits; Your games says while it is indexed', async () => {
    let page = await open('/?screen=analysis', { explorerSource: 'level' })
    const band = explorer(page).getByRole('combobox', { name: 'Level' })
    await band.waitFor()
    expect(await band.locator('option:checked').innerText()).toContain('Lichess blitz games 1200–1799')
    expect(await band.getAttribute('title')).toContain('From your Chess.com Blitz rating')
    await explorer(page).locator('button.row').first().waitFor({ timeout: 4000 })
    // B1: no caption ("N games from this position") and no credit line under the table
    expect(await explorer(page).locator('.cap, .foot').count()).toBe(0)
    expect(await explorer(page).innerText()).not.toMatch(/games from this position|Lichess open database|nikonoel/)
    await page.close()
    page = await open('/?screen=analysis&state=explorer-games-pending', { explorerSource: 'games' })
    await explorer(page).getByText('Your games are being indexed').waitFor({ timeout: 10_000 })
    // UX-2 D: the fake holds the indexing until the test ends it (fakeExplorer.ts), so a loaded machine cannot skip the note
    await page.evaluate(() => (window as unknown as { __explorerGamesReady: () => void }).__explorerGamesReady())
    await explorer(page).locator('button.row').first().waitFor({ timeout: 4000 })
    expect(await explorer(page).getByText('Your games are being indexed').count()).toBe(0)
    await page.close()
  }, 30_000)

  it('ruling 3: the engine lines run to the maximum depth set in Settings; pause and resume', async () => {
    const page = await open('/?screen=analysis', { analysisDepth: 30 })
    const eng = page.locator('[data-testid="analysis-engine"]')
    await expect.poll(() => eng.locator('.dt').innerText(), { timeout: 4000 }).toBe('Depth 30')
    await eng.getByRole('button', { name: 'Pause the engine' }).click()
    expect(await eng.locator('.dt').innerText()).toBe('Depth 30 · paused')
    await eng.getByRole('button', { name: 'Resume the engine' }).click()
    await expect.poll(() => eng.locator('.dt').innerText(), { timeout: 4000 }).toBe('Depth 30')
    await page.close()
  }, 30_000)

  it('ruling 7: right-click a move to annotate it; the board and its notes are kept for the next visit', async () => {
    const page = await open('/?screen=analysis', { explorerSource: 'elite' })
    await explorer(page).locator('button.row').first().click()
    const cell = page.locator('[role="grid"][aria-label="Moves"] .cell').first()
    await cell.waitFor()
    await cell.click({ button: 'right' })
    const pop = page.getByRole('dialog', { name: /Annotate/ })
    await pop.waitFor()
    await pop.getByRole('button', { name: '?!', exact: true }).click()
    await pop.getByRole('textbox', { name: 'Comment' }).fill('Too slow.')
    await pop.getByRole('button', { name: 'Done' }).click()
    expect(await cell.locator('.glyph').innerText()).toBe('?!')
    expect(await page.locator('.comment').first().innerText()).toContain('Too slow.')
    // away and back from the sidebar: the same board
    await page.getByRole('button', { name: 'Games', exact: true }).first().click()
    await page.getByRole('button', { name: 'Analysis', exact: true }).first().click()
    await page.locator('cg-board:visible').first().waitFor()
    expect(await page.locator('[role="grid"][aria-label="Moves"] .cell .glyph').first().innerText()).toBe('?!')
    await page.close()
  }, 30_000)

  it('ruling 1: Review\'s "Open in Analysis" opens the position on view, a variation\'s moves included', async () => {
    const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await page.goto(base + '/?screen=review&game=main&ply=8')
    await page.locator('cg-board:visible').first().waitFor({ timeout: 5000 })
    await page.getByRole('tab', { name: 'Moves' }).click()
    await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur()) // UX-2 (16): a focused tab takes ← → now
    // a variation: the first move of an engine line that is not the game's own next move
    const on = Number(await page.locator('[role="grid"][aria-label="Moves"] .cell[aria-selected="true"]').getAttribute('data-ply'))
    const next = (await page.locator(`[role="grid"][aria-label="Moves"] .cell[data-ply="${on + 1}"] .san`).innerText()).trim()
    await page.locator('.lines button.line').first().waitFor({ timeout: 5000 })
    const n = await page.locator('.lines button.line').count()
    let san = ''
    for (let i = 0; i < n && !san; i++) {
      const lw = page.locator('.lines .lw').nth(i)
      if ((await lw.locator('button.line').getAttribute('aria-expanded')) !== 'true') await lw.locator('button.line').click({ timeout: 5000 })
      const first = lw.locator('.full button.san').first()
      const s = (await first.innerText()).trim()
      if (s !== next) {
        san = s
        await first.click({ timeout: 5000 })
      }
    }
    expect(san).not.toBe('')
    await page.locator('.vmove').first().waitFor({ timeout: 5000 })
    await page.getByRole('button', { name: 'More actions' }).click({ timeout: 5000 })
    await page.getByRole('menuitem', { name: 'Open in Analysis' }).click({ timeout: 5000 })
    await page.locator('header .title').filter({ hasText: 'Analysis' }).waitFor({ timeout: 5000 })
    const cells = page.locator('[role="grid"][aria-label="Moves"] .cell[data-ply] .san')
    // the game's moves to the position on view (the selected move's index + 1), then the variation's move
    await expect.poll(() => cells.count(), { timeout: 4000 }).toBe(on + 2)
    expect((await cells.last().innerText()).trim()).toBe(san)
    expect(await page.locator('.crumb .back').innerText()).toBe('Review')
    await page.close()
  }, 30_000)
})
