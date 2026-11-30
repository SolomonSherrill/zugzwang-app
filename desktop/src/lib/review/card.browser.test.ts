/**
 * EXPLAIN-1 (EXPLANATIONS.md "EXPLAIN-1"): the card in Review's Moves tab, drawn on the board, in the browser harness
 * (?state=cards: the main game's moves with a shown claim get a card shaped as core/card.py builds it). The card sits
 * between the graph and the engine lines; the board shows the position before the move with the card's marks and a
 * legend naming only them; the navigator reads "Before …"; the engine lines collapse to the top line; "Show the tactic"
 * turns the move list into the stepper (←/→ within the line, Esc back); Guess first hides the card until a move; a
 * Report moment opens its move in the Moves tab. Chromium by default, WebKit with ZUGZWANG_HARNESS_BROWSER=webkit.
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

async function openCard(prefs?: Record<string, unknown>): Promise<Page> {
  const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
  if (prefs) await page.addInitScript((p) => localStorage.setItem('zugzwang.prefs', JSON.stringify(p)), prefs)
  await page.goto(base + '/?screen=review&game=main&ply=1&state=cards')
  await page.locator('cg-board:visible').first().waitFor()
  await page.getByRole('tab', { name: 'Moves' }).click()
  // step forward to the first move with a card
  for (let i = 0; i < 80; i++) {
    if ((await page.locator('[data-testid="move-card"][data-has-card="1"]').count()) > 0) break
    await page.keyboard.press('ArrowRight')
    await page.waitForTimeout(60)
  }
  await page.locator('[data-testid="move-card"][data-has-card="1"]').waitFor()
  await page.waitForTimeout(250)
  return page
}

async function arrowTips(page: Page) {
  const svg = page.locator('.board-wrap:visible svg.marks').first()
  if (!(await svg.count())) return []
  const box = (await svg.boundingBox())!
  const board = (await page.locator('cg-board:visible').first().boundingBox())!
  const black = await page.locator('.cg-wrap:visible').first().evaluate((e) => e.classList.contains('orientation-black'))
  const out = []
  for (const g of await svg.locator('g.arrow').all()) {
    const to = (await g.getAttribute('data-to'))!
    const pts = (await g.locator('polygon').getAttribute('points'))!.split(' ')[0].split(',').map(Number)
    const f = to.charCodeAt(0) - 97
    const r = Number(to[1]) - 1
    const s = board.width / 8
    const cx = board.x + (black ? 7 - f + 0.5 : f + 0.5) * s
    const cy = board.y + (black ? r + 0.5 : 7 - r + 0.5) * s
    out.push({ color: await g.getAttribute('data-color'), off: Math.hypot(box.x + (pts[0] / 800) * box.width - cx, box.y + (pts[1] / 800) * box.height - cy) })
  }
  return out
}

describe.skipIf(!ready)(`EXPLAIN-1, the card on the board [${harnessBrowserName}]`, () => {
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

  it('the card sits between the graph and the engine lines; the board draws it on the position before the move', async () => {
    const page = await openCard()
    const card = (await page.locator('[data-testid="move-card"]').boundingBox())!
    const lines = (await page.locator('.lines[aria-label="Engine lines"]').first().boundingBox())!
    expect(card.y + card.height).toBeLessThanOrEqual(lines.y + 1)
    expect(await page.locator('[data-testid="card-sentence"]').textContent()).toBeTruthy()
    expect(await page.locator('[data-testid="nav-where"]').textContent()).toMatch(/^Before .+ \d+ of \d+$/)
    const tips = await arrowTips(page)
    expect(tips.map((t) => t.color)).toContain('grey')
    for (const t of tips) expect(t.off).toBeLessThanOrEqual(1)
    // the legend names only what is drawn
    const legend = await page.locator('[data-testid="card-legend"] .lg').allTextContents()
    expect(legend).toContain('the move played')
    if (!tips.some((t) => t.color === 'green')) expect(legend).not.toContain('the move that works')
    // neutral last move while an explanation is drawn
    expect(await page.locator('cg-board:visible square.lq').count()).toBe(0)
    await page.close()
  }, 60_000)

  it('the engine lines collapse to the top line while the card is open, and expand', async () => {
    const page = await openCard()
    const panel = page.locator('.lines[aria-label="Engine lines"]').first()
    const more = panel.locator('[data-testid="more-lines"]')
    if ((await more.count()) > 0) {
      expect(await panel.locator('.lw').count()).toBe(1)
      await more.click()
      expect(await panel.locator('.lw').count()).toBeGreaterThan(1)
    }
    await page.close()
  }, 60_000)

  it('"Show the tactic" turns the move list into the stepper: purple arrow, ←/→ within the line, Esc back', async () => {
    const page = await openCard()
    // find a card with a line
    for (let i = 0; i < 80 && !(await page.getByRole('button', { name: /Show the (tactic|line)/ }).count()); i++) {
      await page.keyboard.press('ArrowRight')
      await page.waitForTimeout(80)
    }
    const btn = page.getByRole('button', { name: /Show the (tactic|line)/ }).first()
    await btn.click()
    await page.locator('[data-testid="stepper"]').waitFor()
    expect(await page.locator('.scroll .grid, [data-testid="move-grid"]').count()).toBe(0)
    expect(await page.locator('[data-testid="nav-where"]').textContent()).toMatch(/, 1 of \d+$/)
    let tips = await arrowTips(page)
    expect(tips.some((t) => t.color === 'purple')).toBe(true)
    for (const t of tips) expect(t.off).toBeLessThanOrEqual(1)
    await page.keyboard.press('ArrowRight')
    expect(await page.locator('[data-testid="nav-where"]').textContent()).toMatch(/, 2 of \d+$/)
    tips = await arrowTips(page)
    expect(tips.filter((t) => t.color === 'purple').length).toBe(1)
    await page.keyboard.press('Escape')
    expect(await page.locator('[data-testid="stepper"]').count()).toBe(0)
    expect(await page.locator('[data-testid="nav-where"]').textContent()).toMatch(/^Before /)
    await page.close()
  }, 60_000)

  it('Guess first hides the card until a move is played on the board', async () => {
    const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await page.addInitScript(() => localStorage.setItem('zugzwang.prefs', JSON.stringify({ guessFirst: true })))
    await page.goto(base + '/?screen=review&game=main&ply=1&state=cards')
    await page.locator('cg-board:visible').first().waitFor()
    await page.getByRole('tab', { name: 'Moves' }).click()
    for (let i = 0; i < 80 && !(await page.getByText('Guess first: play the move you would have played.').count()); i++) {
      await page.keyboard.press('ArrowRight')
      await page.waitForTimeout(60)
    }
    expect(await page.locator('[data-testid="card-sentence"]').count()).toBe(0)
    await page.getByRole('button', { name: 'Show the explanation' }).click()
    await page.locator('[data-testid="card-sentence"]').waitFor()
    await page.close()
  }, 60_000)

  it('a Report moment opens its move in the Moves tab with its card', async () => {
    const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await page.goto(base + '/?screen=review&game=main&state=cards')
    await page.locator('.moments .km').first().waitFor()
    await page.locator('.moments .km').first().click()
    await page.getByRole('button', { name: 'Open in Moves' }).first().click()
    await expect.poll(() => page.getByRole('tab', { name: 'Moves' }).getAttribute('aria-selected')).toBe('true')
    await page.locator('[data-testid="move-card"]').waitFor()
    await page.close()
  }, 60_000)
})
