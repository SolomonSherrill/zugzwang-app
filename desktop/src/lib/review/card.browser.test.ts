/**
 * EXPLAIN-1 (EXPLANATIONS.md "EXPLAIN-1"): the card in Review's Moves tab, drawn on the board, in the browser harness
 * (?state=cards: the main game's moves with a shown claim get a card shaped as core/card.py builds it). The card sits
 * between the graph and the engine lines; BOARD-2: the board shows the position after the move (the navigator "<move>, N of
 * M"), with only the marks true there and a legend naming only them, no mark of the move played; the engine lines collapse
 * to the top line; "Show the tactic" plays the line into the move list as a variation (←/→ step it, Esc back to the
 * card's move, the card stays open); Guess first hides the card until a move; a Report moment opens its move in the
 * Moves tab. The six mockup cases on their real cards: board2.browser.test.ts. Chromium by default, WebKit with ZUGZWANG_HARNESS_BROWSER=webkit.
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
  await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur()) // UX-2 (16): a focused tab takes ← → now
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

  it('the card sits between the graph and the engine lines; the board is the position after the move, no played-move mark', async () => {
    const page = await openCard()
    const card = (await page.locator('[data-testid="move-card"]').boundingBox())!
    const lines = (await page.locator('.lines[aria-label="Engine lines"]').first().boundingBox())!
    expect(card.y + card.height).toBeLessThanOrEqual(lines.y + 1)
    expect(await page.locator('[data-testid="card-sentence"]').textContent()).toBeTruthy()
    expect(await page.locator('[data-testid="nav-where"]').textContent()).toMatch(/^\d+ of \d+$/)
    expect(await page.locator('.where .cm').count()).toBe(1)
    const tips = await arrowTips(page)
    expect(tips.map((t) => t.color)).not.toContain('grey')
    // the harness's card: the reply after the move (red) on the move's own board; the better move (before it) is not drawn
    expect(tips.map((t) => t.color)).not.toContain('green')
    for (const t of tips) expect(t.off).toBeLessThanOrEqual(1)
    // the legend names only what is drawn
    const legend = await page.locator('[data-testid="card-legend"] .lg').allTextContents()
    expect(legend).not.toContain('the move played')
    expect(legend).not.toContain('the move that works')
    if (tips.length) {
      expect(legend).toContain('the threat')
      // SHIP-1 Z3 (was: a neutral last move while an explanation is drawn): the move's two squares keep the label colour, no mark on them
      expect(await page.locator('cg-board:visible square.lq').count()).toBe(2)
    } else expect(legend.length).toBe(0)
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

  it('"Show the tactic" plays the line into the move list as a variation: ←/→ step it, Esc back to the card\'s move', async () => {
    const page = await openCard()
    for (let i = 0; i < 80 && !(await page.locator('[data-testid="card-show"]').count()); i++) {
      await page.keyboard.press('ArrowRight')
      await page.waitForTimeout(80)
    }
    const where = page.locator('[data-testid="nav-where"]')
    const before = (await where.textContent())!
    const sentence = await page.locator('[data-testid="card-sentence"]').textContent()
    await page.locator('[data-testid="card-show"]').click()
    await expect.poll(() => where.textContent()).toMatch(/^Variation, 1 of \d+$/)
    // the move list stays, with the variation in it; the card stays open, its button pressed
    expect(await page.locator('.scroll').count()).toBeGreaterThan(0)
    expect(await page.locator('[data-testid="stepper"]').count()).toBe(0)
    expect(await page.locator('[data-testid="card-sentence"]').textContent()).toBe(sentence)
    expect(await page.locator('[data-testid="card-show"]').getAttribute('aria-pressed')).toBe('true')
    for (const t of await arrowTips(page)) expect(t.off).toBeLessThanOrEqual(1)
    await page.keyboard.press('ArrowRight')
    await expect.poll(() => where.textContent()).toMatch(/^Variation, 2 of \d+$/)
    expect(await page.locator('[data-testid="card-sentence"]').textContent()).toBe(sentence)
    await page.keyboard.press('Escape')
    await expect.poll(() => where.textContent()).toBe(before)
    expect(await page.locator('[data-testid="card-sentence"]').textContent()).toBe(sentence)
    await page.close()
  }, 60_000)

  it('Guess first hides the card until a move is played on the board', async () => {
    const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await page.addInitScript(() => localStorage.setItem('zugzwang.prefs', JSON.stringify({ guessFirst: true })))
    await page.goto(base + '/?screen=review&game=main&ply=1&state=cards')
    await page.locator('cg-board:visible').first().waitFor()
    await page.getByRole('tab', { name: 'Moves' }).click()
    await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur()) // UX-2 (16): a focused tab takes ← → now
    for (let i = 0; i < 80 && !(await page.getByText('Guess first: play the move you would have played.').count()); i++) {
      await page.keyboard.press('ArrowRight')
      await page.waitForTimeout(60)
    }
    expect(await page.locator('[data-testid="card-sentence"]').count()).toBe(0)
    await page.getByRole('button', { name: 'Show the explanation' }).click()
    await page.locator('[data-testid="card-sentence"]').waitFor()
    await page.close()
  }, 60_000)

  it('OPEN-2 E4: the best-move arrow is hidden during Guess first, and shown on the move before', async () => {
    const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await page.addInitScript(() => localStorage.setItem('zugzwang.prefs', JSON.stringify({ guessFirst: true, bestArrowReview: true })))
    await page.goto(base + '/?screen=review&game=main&ply=1&state=cards')
    await page.locator('cg-board:visible').first().waitFor()
    await page.getByRole('tab', { name: 'Moves' }).click()
    await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur()) // UX-2 (16): a focused tab takes ← → now
    for (let i = 0; i < 80 && !(await page.getByText('Guess first: play the move you would have played.').count()); i++) {
      await page.keyboard.press('ArrowRight')
      await page.waitForTimeout(60)
    }
    await page.getByText('Guess first: play the move you would have played.').waitFor()
    const greens = () => page.locator('svg.marks g.arrow[data-color="green"]').count()
    await page.waitForTimeout(400)
    expect(await greens()).toBe(0)                               // guessing: no best-move arrow
    await page.keyboard.press('ArrowLeft')                       // the move before: no guess there, the arrow is drawn
    await expect.poll(greens, { timeout: 5000 }).toBe(1)
    await page.keyboard.press('ArrowRight')                      // back to the guess: hidden again
    await page.getByText('Guess first: play the move you would have played.').waitFor()
    await expect.poll(greens, { timeout: 5000 }).toBe(0)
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
