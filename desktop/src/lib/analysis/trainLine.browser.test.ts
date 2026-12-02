/**
 * OPEN-2 E3, E4 (owner, 2026-11-30, the four small ANALYSIS-2 fixes): "Train this opening" in Analysis sends the board's
 * line to the trainer, from the starting position or (E3) from a set-up position, which the trainer then plays from
 * there; the harness's ?state=open2 names the recorded Scandinavian family at any position (open2Harness.ts). Chromium by
 * default, WebKit with ZUGZWANG_HARNESS_BROWSER=webkit; skipped without the private fixtures.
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

async function clickSquare(page: Page, sq: string) {
  const board = page.locator('cg-board:visible').first()
  const box = (await board.boundingBox())!
  // the board is drawn from the side to move's view on a set-up position: read its orientation
  const black = await page.locator('.cg-wrap:visible').first().evaluate((e) => e.classList.contains('orientation-black'))
  const s = box.width / 8
  const f = sq.charCodeAt(0) - 97
  const r = Number(sq[1]) - 1
  await page.mouse.click(box.x + (black ? 7 - f + 0.5 : f + 0.5) * s, box.y + (black ? r + 0.5 : 7 - r + 0.5) * s)
}
async function move(page: Page, uci: string) {
  await clickSquare(page, uci.slice(0, 2))
  await page.waitForTimeout(120)
  await clickSquare(page, uci.slice(2, 4))
  await page.waitForTimeout(250)
}
const yourTurn = (page: Page) => page.locator('aside .heading', { hasText: 'Your move' }).waitFor({ timeout: 10_000 })
/** after 1. e4 d5 2. exd5 Qxd5 3. Nc3: Black to move, move 3 */
const SETUP = 'rnb1kbnr/ppp1pppp/8/3q4/8/2N5/PPPP1PPP/R1BQKBNR b KQkq - 1 3'

async function analysis(page: Page, fen?: string) {
  await page.goto(base + '/?screen=analysis&state=open2' + (fen ? `&fen=${encodeURIComponent(fen)}` : ''))
  await page.locator('cg-board:visible').first().waitFor()
  await page.getByRole('button', { name: 'Train this opening' }).waitFor()
}
async function train(page: Page) {
  await page.getByRole('button', { name: 'Train this opening' }).click()
  await page.locator('.lines button.on').waitFor({ timeout: 10_000 })
}
const selected = (page: Page) => page.locator('.lines button.on .ln').innerText()
// OPEN-6 D1: the line block is gone; the selected row's tooltip holds what it said (a line from Analysis: its moves)
const selMoves = async (page: Page) => ((await page.locator('.lines button.on').getAttribute('title')) ?? '').split('\n')[1]
// OPEN-6 D2: the move list (Play's and Review's), read as one line of text
const runMoves = async (page: Page) => (await page.getByTestId('trainer-moves').innerText()).replace(/\s+/g, ' ').trim()

describe.skipIf(!ready)(`OPEN-2 E3/E4: the trainer receives Analysis's line [${harnessBrowserName}]`, () => {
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

  it('from the starting position: the board\'s line, This line only, from move 1', async () => {
    const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await analysis(page)
    for (const u of ['e2e4', 'd7d5', 'e4d5', 'd8d5', 'b1c3', 'd5a5']) await move(page, u)
    await train(page)
    expect(await page.locator('header .title').innerText()).toBe('Scandinavian Defense')
    expect(await selected(page)).toBe('Main Line')                 // the family has this line: it is selected
    expect(await selMoves(page)).toBe('1. e4 d5 2. exd5 Qxd5 3. Nc3 Qa5, 3 moves')
    expect(await page.getByRole('button', { name: 'This line only', exact: true }).getAttribute('aria-pressed')).toBe('true')
    expect(await page.getByRole('button', { name: 'Move 1', exact: true }).getAttribute('aria-pressed')).toBe('true')
    await page.close()
  }, 60_000)

  it('from a set-up position: the line from that position, trained from there (E3)', async () => {
    const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await analysis(page, SETUP)
    await move(page, 'd5a5')
    await move(page, 'd2d4')
    await train(page)
    expect(await selected(page)).toBe('(from Analysis)')            // the family's name dropped, as for every line
    expect(await selMoves(page)).toBe('3… Qa5 4. d4, 2 moves')
    expect(await page.getByRole('button', { name: 'This line only', exact: true }).getAttribute('aria-pressed')).toBe('true')
    await page.getByRole('button', { name: /Train this line/ }).click()
    // as White: the line's 3... Qa5 is the opponent's, from the set-up position, then 4. d4 is yours
    await yourTurn(page)
    expect(await runMoves(page)).toBe('3. … Qa5')
    await move(page, 'd2d4')
    await page.getByText('Line finished').waitFor()
    expect(await runMoves(page)).toBe('3. … Qa5 4. d4')
    await page.close()
  }, 60_000)

  it('a set-up position with no move played: the book from that position', async () => {
    const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await analysis(page, SETUP)
    await train(page)
    expect(await selected(page)).toBe('(from Analysis)')            // the family's name dropped, as for every line
    expect(await selMoves(page)).toBe('From the position set up in Analysis')
    expect(await page.getByRole('button', { name: 'Popular moves', exact: true }).getAttribute('aria-pressed')).toBe('true')
    expect(await page.getByRole('button', { name: 'Line start', exact: true }).getAttribute('aria-pressed')).toBe('true')
    await page.close()
  }, 60_000)
})
