/**
 * FIX-1 G1 (owner's reports 2026-12-01; FIXPLAN FIX1-ARROWS): arrows without a right-click, as on Chess.com. Hold A and
 * drag with the main button for an arrow, A + click for a square, the modifiers' colours as with the right button, on
 * every screen with a board; nothing moves. The best-move arrow's A kept on a tap (released with no board press while
 * held). In the browser harness over the fake sidecar, Chromium by default, WebKit with ZUGZWANG_HARNESS_BROWSER=webkit.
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
const ready =  harnessBrowserInstalled() && existsSync(resolve(fixtures, 'fixtures.json')) && existsSync(resolve(fixtures, 'puzzles_fixtures.json'))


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

async function open(url: string, prefs?: Record<string, unknown>, reduced = false, waitBoard = true): Promise<Page> {
  const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
  if (reduced) await page.emulateMedia({ reducedMotion: 'reduce' })
  if (prefs) await page.addInitScript((p) => localStorage.setItem('zugzwang.prefs', JSON.stringify(p)), prefs)
  await page.goto(base + url)
  if (waitBoard) await page.locator('cg-board:visible').first().waitFor()
  await page.waitForTimeout(200)
  return page
}

const wrap = (page: Page) => page.locator('.board-wrap:visible').first()

async function isBlack(page: Page): Promise<boolean> {
  return page.locator('.cg-wrap:visible').first().evaluate((e) => e.classList.contains('orientation-black'))
}

async function centre(page: Page, sq: string): Promise<{ x: number; y: number }> {
  const box = (await page.locator('cg-board:visible').first().boundingBox())!
  const black = await isBlack(page)
  const s = box.width / 8
  const f = sq.charCodeAt(0) - 97
  const r = Number(sq[1]) - 1
  return { x: box.x + (black ? 7 - f + 0.5 : f + 0.5) * s, y: box.y + (black ? r + 0.5 : 7 - r + 0.5) * s }
}

async function leftDrag(page: Page, from: string, to: string) {
  const a = await centre(page, from)
  const b = await centre(page, to)
  await page.mouse.move(a.x, a.y)
  await page.mouse.down()
  await page.mouse.move(b.x, b.y, { steps: 4 })
  await page.mouse.up()
  // chessground takes no new drag in the moment after a move; a person never moves that fast
  await page.waitForTimeout(120)
}

/** Each drawn arrow: its squares, colour, and how far its head's tip lands from the target square's centre (px). */
async function arrows(page: Page) {
  const out: { from: string; to: string; color: string; dashed: boolean; bends: number; off: number }[] = []
  const svg = wrap(page).locator('svg.marks')
  if (!(await svg.count())) return out
  const box = (await svg.boundingBox())!
  for (const g of await svg.locator('g.arrow').all()) {
    const from = (await g.getAttribute('data-from'))!
    const to = (await g.getAttribute('data-to'))!
    const pts = (await g.locator('polygon').getAttribute('points'))!.split(' ')[0].split(',').map(Number)
    const tip = { x: box.x + (pts[0] / 800) * box.width, y: box.y + (pts[1] / 800) * box.height }
    const c = await centre(page, to)
    const d = (await g.locator('path').getAttribute('d'))!
    out.push({
      from,
      to,
      color: (await g.getAttribute('data-color'))!,
      dashed: (await g.getAttribute('data-dashed')) === '1',
      bends: (d.match(/L/g) ?? []).length,
      off: Math.hypot(tip.x - c.x, tip.y - c.y),
    })
  }
  return out
}


const green = async (page: Page) => (await arrows(page)).filter((a) => a.color === 'green')
const userMarks = async (page: Page) => Number(await wrap(page).getAttribute('data-user-marks'))
const squaresMarked = (page: Page, color: string) => page.locator(`cg-board:visible square.mk-${color}`).count()
const pieceOn = (page: Page, sq: string) =>
  page.locator('cg-board:visible').first().evaluate((b, s) => {
    // chessground keeps each piece's square on its cgKey
    return [...b.querySelectorAll('piece')].some((p) => (p as unknown as { cgKey?: string }).cgKey === s)
  }, sq)
const isMacPage = (page: Page) => page.evaluate(() => /mac/i.test(navigator.platform))

/** Hold A (and any modifiers), drag with the main button from one square to another (the same square: a click), let go. */
async function aDrag(page: Page, from: string, to: string, mods: string[] = [], release = true) {
  const a = await centre(page, from)
  const b = await centre(page, to)
  await page.keyboard.down('a')
  for (const m of mods) await page.keyboard.down(m)
  await page.mouse.move(a.x, a.y)
  await page.mouse.down()
  if (from !== to) {
    await page.mouse.move((a.x + b.x) / 2, (a.y + b.y) / 2, { steps: 3 })
    await page.mouse.move(b.x, b.y, { steps: 3 })
  }
  await page.mouse.up()
  for (const m of mods) await page.keyboard.up(m)
  if (release) await page.keyboard.up('a')
  await page.waitForTimeout(120)
}

const START = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1'

describe.skipIf(!ready)(`FIX-1 G1, arrows with A [${harnessBrowserName}]`, () => {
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

  it('A + drag draws a yellow arrow and moves nothing; Ctrl (Cmd on macOS) red, Alt blue, Shift green; again removes it', async () => {
    const page = await open('/?screen=review&fen=' + encodeURIComponent(START), { bestArrowAnalysis: false })
    const mac = await isMacPage(page)
    await aDrag(page, 'e2', 'e4')
    expect((await arrows(page)).map((a) => [a.from, a.to, a.color])).toEqual([['e2', 'e4', 'yellow']])
    expect(await pieceOn(page, 'e2')).toBe(true)          // the pawn did not move
    expect(await pieceOn(page, 'e4')).toBe(false)
    await aDrag(page, 'e2', 'e4')
    expect(await arrows(page)).toEqual([])
    await aDrag(page, 'd2', 'd4', [mac ? 'Meta' : 'Control'])
    await aDrag(page, 'c2', 'c4', ['Alt'])
    await aDrag(page, 'b1', 'c3', ['Shift'])
    expect((await arrows(page)).map((a) => [a.from + a.to, a.color])).toEqual([
      ['d2d4', 'red'],
      ['c2c4', 'blue'],
      ['b1c3', 'green'],
    ])
    expect(await pieceOn(page, 'b1')).toBe(true)
    // a plain click (A up) clears them, as after a right-drag
    const empty = await centre(page, 'd5')
    await page.mouse.click(empty.x, empty.y)
    expect(await userMarks(page)).toBe(0)
    await page.close()
  }, 30_000)

  it('A + click marks a square red, Ctrl/Cmd yellow, Alt blue, Shift green; again removes it', async () => {
    const page = await open('/?screen=review&fen=' + encodeURIComponent(START), { bestArrowAnalysis: false })
    const mac = await isMacPage(page)
    await aDrag(page, 'e5', 'e5')
    await expect.poll(() => squaresMarked(page, 'red')).toBe(1)
    await aDrag(page, 'e5', 'e5')
    await expect.poll(() => squaresMarked(page, 'red')).toBe(0)
    await aDrag(page, 'e5', 'e5', [mac ? 'Meta' : 'Control'])
    await aDrag(page, 'd5', 'd5', ['Alt'])
    await aDrag(page, 'c5', 'c5', ['Shift'])
    await expect.poll(() => squaresMarked(page, 'yellow')).toBe(1)
    await expect.poll(() => squaresMarked(page, 'blue')).toBe(1)
    await expect.poll(() => squaresMarked(page, 'green')).toBe(1)
    // A + click on a piece marks its square and does not pick it up
    await aDrag(page, 'g1', 'g1')
    await expect.poll(() => squaresMarked(page, 'red')).toBe(1)
    expect(await page.locator('cg-board:visible square.selected').count()).toBe(0)
    await page.close()
  }, 30_000)

  it('A + drag draws on the Play board too, and the piece stays', async () => {
    const page = await open('/?screen=play')
    await aDrag(page, 'g1', 'f3')
    expect((await arrows(page)).filter((a) => a.color === 'yellow').map((a) => a.from + a.to)).toEqual(['g1f3'])
    expect(await pieceOn(page, 'g1')).toBe(true)
    await page.close()
  }, 30_000)

  it('the drawing setting off: A + drag draws nothing and moves nothing', async () => {
    const page = await open('/?screen=review&fen=' + encodeURIComponent(START), { drawing: false, bestArrowAnalysis: false })
    await aDrag(page, 'e2', 'e4')
    expect(await arrows(page)).toEqual([])
    expect(await pieceOn(page, 'e2')).toBe(true)
    await page.close()
  }, 30_000)

  it('Analysis: a tap of A turns the best-move arrow off and on; A held while the board is pressed does not', async () => {
    const page = await open('/?screen=analysis', { explorerSource: 'elite' })
    await expect.poll(async () => (await green(page)).length, { timeout: 5000 }).toBe(1)
    await page.keyboard.press('a')                        // a tap
    await expect.poll(async () => (await green(page)).length).toBe(0)
    await page.keyboard.press('a')
    await expect.poll(async () => (await green(page)).length).toBe(1)
    await aDrag(page, 'e2', 'e4')                         // A held for a drawing: the best-move arrow stays
    await page.waitForTimeout(200)
    expect((await green(page)).length).toBe(1)
    expect((await arrows(page)).filter((a) => a.color === 'yellow').map((a) => a.from + a.to)).toEqual(['e2e4'])
    await aDrag(page, 'e5', 'e5')                         // a square, the same
    await page.waitForTimeout(200)
    expect((await green(page)).length).toBe(1)
    await page.close()
  }, 30_000)

  it('Analysis: A held while the right button draws does not toggle the best-move arrow either', async () => {
    const page = await open('/?screen=analysis', { explorerSource: 'elite' })
    await expect.poll(async () => (await green(page)).length, { timeout: 5000 }).toBe(1)
    const a = await centre(page, 'e2')
    const b = await centre(page, 'e4')
    await page.keyboard.down('a')
    await page.mouse.move(a.x, a.y)
    await page.mouse.down({ button: 'right' })
    await page.mouse.move(b.x, b.y, { steps: 4 })
    await page.mouse.up({ button: 'right' })
    await page.keyboard.up('a')
    await page.waitForTimeout(200)
    expect((await green(page)).length).toBe(1)
    expect((await arrows(page)).filter((x) => x.color === 'yellow').map((x) => x.from + x.to)).toEqual(['e2e4'])
    await page.close()
  }, 30_000)

  it('Review: a tap of A shows the best-move arrow; A + drag draws without toggling it; the next tap hides it', async () => {
    const page = await open('/?screen=review&game=main&ply=20')
    await page.getByRole('tab', { name: 'Moves' }).click()
    await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur()) // UX-2 (16): a focused tab takes ← → now
    await page.waitForTimeout(300)
    expect(await green(page)).toEqual([])
    await page.keyboard.press('a')
    await expect.poll(async () => (await green(page)).length, { timeout: 4000 }).toBe(1)
    await aDrag(page, 'a1', 'a3')
    await page.waitForTimeout(200)
    expect((await green(page)).length).toBe(1)
    expect(await userMarks(page)).toBe(1)
    await page.keyboard.press('a')
    await expect.poll(async () => (await green(page)).length).toBe(0)
    await page.close()
  }, 30_000)

  it('A held, then the window loses the key (blur): the main button moves pieces again', async () => {
    const page = await open('/?screen=review&fen=' + encodeURIComponent(START), { bestArrowAnalysis: false })
    await page.keyboard.down('a')
    await page.evaluate(() => window.dispatchEvent(new Event('blur')))
    await leftDrag(page, 'e2', 'e4')
    await page.keyboard.up('a')
    await expect.poll(() => pieceOn(page, 'e4')).toBe(true)
    expect(await arrows(page)).toEqual([])
    await page.close()
  }, 30_000)
})
