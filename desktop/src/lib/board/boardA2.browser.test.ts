/**
 * ANALYSIS-2 D (DESIGN.md "Owner rulings, 2026-11-30 (ANALYSIS-2 ...)", D): the best-move arrow (key A; on by default in
 * Analysis, off in Review; never in Play) and the selection cleared on navigation (arrow keys, Home/End, a move-list click)
 * but kept for premoves when the opponent's move arrives in a live game. In the browser harness over the fake sidecar,
 * Chromium by default, WebKit with ZUGZWANG_HARNESS_BROWSER=webkit.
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
const ready =
  harnessBrowserInstalled() && existsSync(resolve(fixtures, 'fixtures.json')) && existsSync(resolve(fixtures, 'puzzles_fixtures.json'))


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

async function sent(page: Page, method: string): Promise<Record<string, unknown>[]> {
  return page.evaluate(
    (m) =>
      (window as unknown as { __harness: { requestLog: { method: string; params: Record<string, unknown> }[] } }).__harness.requestLog
        .filter((r) => r.method === m)
        .map((r) => r.params),
    method,
  )
}
const green = async (page: Page) => (await arrows(page)).filter((a) => a.color === 'green')
const selected = (page: Page) => page.locator('cg-board:visible square.selected').count()
const dots = (page: Page) => page.locator('cg-board:visible square.move-dest').count()

/** Pick a piece of the side to move that has a legal move (its dots shown); true when one is picked. */
async function pick(page: Page): Promise<boolean> {
  const box = (await page.locator('cg-board:visible').first().boundingBox())!
  const sq = box.width / 8
  for (let i = 0; i < 64; i++) {
    await page.mouse.click(box.x + ((i % 8) + 0.5) * sq, box.y + (Math.floor(i / 8) + 0.5) * sq)
    await page.waitForTimeout(30)
    if ((await dots(page)) > 0) return true
  }
  return false
}

describe.skipIf(!ready)(`ANALYSIS-2 D, the best-move arrow and the selection [${harnessBrowserName}]`, () => {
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

  it('D2: in Review a picked piece and its dots are cleared by →, ←, Home, End and a move-list click', async () => {
    const page = await open('/?screen=review&game=main&ply=20')
    await page.getByRole('tab', { name: 'Moves' }).click()
    await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur()) // UX-2 (16): a focused tab takes ← → now
    for (const go of [
      () => page.keyboard.press('ArrowRight'),
      () => page.keyboard.press('ArrowLeft'),
      () => page.keyboard.press('Home'),
      () => page.keyboard.press('End'),
      () => page.locator('[role="grid"][aria-label="Moves"] .cell[data-ply="9"]').click(),
    ]) {
      await page.locator('[role="grid"][aria-label="Moves"] .cell[data-ply="20"]').click()
      await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur())
      expect(await pick(page)).toBe(true)
      expect(await selected(page)).toBe(1)
      const before = await page.locator('.nav .where').innerText()
      await go()
      // the step has happened (the navigator moved), then nothing is picked and no dot is left
      await expect.poll(() => page.locator('.nav .where').innerText()).not.toBe(before)
      await expect.poll(async () => [await selected(page), await dots(page)]).toEqual([0, 0])
    }
    await page.close()
  }, 60_000)

  it('D2: in Analysis the selection is cleared when the board moves through the line', async () => {
    const page = await open('/?screen=analysis', { explorerSource: 'elite' })
    await page.locator('[data-testid="analysis-explorer"] button.row').first().click()
    await page.locator('[role="grid"][aria-label="Moves"] .cell').first().waitFor()
    await page.keyboard.press('ArrowLeft')
    await page.waitForTimeout(150)
    expect(await pick(page)).toBe(true)
    const before = await page.locator('.nav .where').innerText()
    await page.keyboard.press('ArrowRight')
    await expect.poll(() => page.locator('.nav .where').innerText()).not.toBe(before)
    await expect.poll(async () => [await selected(page), await dots(page)]).toEqual([0, 0])
    await page.close()
  }, 40_000)

  it('D2: in a live game a piece picked while waiting stays picked when the opponent\'s move arrives (premoves)', async () => {
    const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await page.addInitScript(() => localStorage.setItem('zugzwang-play-prefs', JSON.stringify({ color: 'white', skill: 3, tc: 0 })))
    await page.goto(base + '/?screen=play&replyMs=2500')
    await page.locator('cg-board:visible').first().waitFor()
    await page.locator('.startbtn').click()
    await expect.poll(async () => (await sent(page, 'new_game')).length).toBe(1)
    await page.waitForTimeout(300)
    await leftDrag(page, 'e2', 'e4')
    const g1 = await centre(page, 'g1')
    await page.waitForTimeout(150)
    await page.mouse.click(g1.x, g1.y)
    await expect.poll(() => selected(page)).toBe(1)
    // the reply arrives (the engine's move on the board: a black piece leaves its home rank)
    await expect.poll(async () => (await sent(page, 'user_move')).length).toBe(1)
    const sounds = () => page.evaluate(() => [...((window as unknown as { __soundLog?: string[] }).__soundLog ?? [])].length)
    const heard = await sounds()
    await expect.poll(sounds, { timeout: 8000 }).toBeGreaterThan(heard)     // the reply's move sound
    await page.waitForTimeout(200)
    await page.waitForTimeout(300)
    expect(await selected(page)).toBe(1)
    expect(await green(page)).toEqual([])           // never in Play
    await page.close()
  }, 40_000)

  it('D1: in Analysis the best-move arrow is on by default, green, from the live line; A turns it off and on', async () => {
    const page = await open('/?screen=analysis', { explorerSource: 'elite' })
    await expect.poll(async () => (await green(page)).length, { timeout: 5000 }).toBe(1)
    // the fake's first line at the start position begins a3 (harness/fakeAnalysis.ts)
    const [a] = await green(page)
    expect([a.from, a.to]).toEqual(['a2', 'a3'])
    expect(a.off).toBeLessThan(1.5)
    await page.keyboard.press('a')
    await expect.poll(async () => (await green(page)).length).toBe(0)
    await page.keyboard.press('a')
    await expect.poll(async () => (await green(page)).length).toBe(1)
    await page.close()
  }, 30_000)

  it('D1: in Review the arrow is off by default; A shows the stored best move, for either side', async () => {
    const page = await open('/?screen=review&game=main&ply=20')
    await page.getByRole('tab', { name: 'Moves' }).click()
    await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur()) // UX-2 (16): a focused tab takes ← → now
    await page.waitForTimeout(300)
    expect(await green(page)).toEqual([])
    await page.keyboard.press('a')
    await expect.poll(async () => (await green(page)).length, { timeout: 4000 }).toBe(1)
    await page.keyboard.press('ArrowRight')       // the other side to move
    await expect.poll(async () => (await green(page)).length, { timeout: 4000 }).toBe(1)
    await page.close()
  }, 30_000)

  it('D1: in Review on a position no stored line covers (an unanalysed game), the arrow on the Report tab comes from the live search', async () => {
    const page = await open('/?screen=review&game=unanalysed&ply=10', { bestArrowReview: true })
    await page.getByRole('tab', { name: 'Report' }).click()
    await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur()) // UX-2 (16): a focused tab takes ← → now
    await expect.poll(async () => (await green(page)).length, { timeout: 5000 }).toBe(1)
    await page.close()
  }, 30_000)
})
