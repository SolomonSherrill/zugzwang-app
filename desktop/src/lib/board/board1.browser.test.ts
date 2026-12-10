/**
 * BOARD-1 B (DESIGN.md "Owner rulings, 2026-11-29 (BOARD-1)"): the board on every screen, in the browser harness
 * (Vite with vite.harness.config.ts, the app over the fake sidecar), Chromium by default, WebKit with
 * ZUGZWANG_HARNESS_BROWSER=webkit. Drawing as on Chess.com (modifiers, again removes, a left-click or a move clears),
 * one geometry (every arrow's tip on its square's centre within 1 px on every screen with a board; a knight's L),
 * premoves against Stockfish and a friend (played, cancelled), the promotion modes, game end, the eval bar.
 * Skipped when the browser or the private fixtures are not installed.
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

const PROMO_FEN = 'r1bqkb1r/pP1npppp/5n2/8/8/8/PPPP1PPP/RNBQKBNR w KQkq - 1 5'
const START = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1'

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
  // ANALYSIS-2 D1: the best-move arrow is on by default on the analysis board; these tests count the arrows they draw
  await page.addInitScript((p) => localStorage.setItem('zugzwang.prefs', JSON.stringify(p)), { bestArrowAnalysis: false, ...(prefs ?? {}) })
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

async function rightDrag(page: Page, from: string, to: string, mods: string[] = []) {
  const a = await centre(page, from)
  const b = await centre(page, to)
  for (const m of mods) await page.keyboard.down(m)
  await page.mouse.move(a.x, a.y)
  await page.mouse.down({ button: 'right' })
  await page.mouse.move((a.x + b.x) / 2, (a.y + b.y) / 2, { steps: 3 })
  await page.mouse.move(b.x, b.y, { steps: 3 })
  await page.mouse.up({ button: 'right' })
  for (const m of mods) await page.keyboard.up(m)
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
const squaresMarked = (page: Page, color: string) => page.locator(`cg-board:visible square.mk-${color}`).count()
const userMarks = async (page: Page) => Number(await wrap(page).getAttribute('data-user-marks'))
async function sent(page: Page, method: string): Promise<Record<string, unknown>[]> {
  return page.evaluate(
    (m) =>
      (window as unknown as { __harness: { requestLog: { method: string; params: Record<string, unknown> }[] } }).__harness.requestLog
        .filter((r) => r.method === m)
        .map((r) => r.params),
    method,
  )
}
const sounds = (page: Page) => page.evaluate(() => [...((window as unknown as { __soundLog?: string[] }).__soundLog ?? [])])

describe.skipIf(!ready)(`BOARD-1 B, the board [${harnessBrowserName}]`, () => {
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

  // ── B1: drawing ──────────────────────────────────────────────────────────
  it('B1: right-drag draws a yellow arrow; Ctrl (Cmd on macOS) red, Alt blue, Shift green; the same again removes it', async () => {
    const page = await open('/?screen=review&fen=' + encodeURIComponent(START))
    const mac = await page.evaluate(() => /mac/i.test(navigator.platform))
    await rightDrag(page, 'e2', 'e4')
    expect((await arrows(page)).map((a) => [a.from, a.to, a.color])).toEqual([['e2', 'e4', 'yellow']])
    await rightDrag(page, 'e2', 'e4')
    expect(await arrows(page)).toEqual([])
    await rightDrag(page, 'd2', 'd4', [mac ? 'Meta' : 'Control'])
    await rightDrag(page, 'c2', 'c4', ['Alt'])
    await rightDrag(page, 'b1', 'c3', ['Shift'])
    expect((await arrows(page)).map((a) => [a.from + a.to, a.color])).toEqual([
      ['d2d4', 'red'],
      ['c2c4', 'blue'],
      ['b1c3', 'green'],
    ])
    await page.close()
  }, 30_000)

  it('B1: right-click highlights a square red, Ctrl/Cmd yellow; again removes; a left-click clears all; a move clears', async () => {
    const page = await open('/?screen=review&fen=' + encodeURIComponent(START))
    const mac = await page.evaluate(() => /mac/i.test(navigator.platform))
    const sq = await centre(page, 'e5')
    await page.mouse.click(sq.x, sq.y, { button: 'right' })
    await expect.poll(() => squaresMarked(page, 'red')).toBe(1)
    await page.mouse.click(sq.x, sq.y, { button: 'right' })
    await expect.poll(() => squaresMarked(page, 'red')).toBe(0)
    await page.keyboard.down(mac ? 'Meta' : 'Control')
    await page.mouse.click(sq.x, sq.y, { button: 'right' })
    await page.keyboard.up(mac ? 'Meta' : 'Control')
    await expect.poll(() => squaresMarked(page, 'yellow')).toBe(1)
    await rightDrag(page, 'g1', 'f3')
    expect(await userMarks(page)).toBe(2)
    const empty = await centre(page, 'd5')
    await page.mouse.click(empty.x, empty.y)
    expect(await userMarks(page)).toBe(0)
    await expect.poll(() => squaresMarked(page, 'yellow')).toBe(0)
    // a move clears them
    await rightDrag(page, 'a2', 'a4')
    expect(await userMarks(page)).toBe(1)
    await page.waitForTimeout(150)
    await leftDrag(page, 'e2', 'e4')
    await expect.poll(() => userMarks(page)).toBe(0)
    await page.close()
  }, 30_000)

  it('B1: on macOS, Ctrl+click (a one-button trackpad\'s right-click) highlights a square red', async () => {
    const page = await open('/?screen=review&fen=' + encodeURIComponent(START))
    const mac = await page.evaluate(() => /mac/i.test(navigator.platform))
    const sq = await centre(page, 'e5')
    await page.keyboard.down('Control')
    await page.mouse.click(sq.x, sq.y)
    await page.keyboard.up('Control')
    await expect.poll(() => squaresMarked(page, mac ? 'red' : 'red')).toBe(mac ? 1 : 0)
    await page.close()
  }, 30_000)

  it('B1: the drawing setting off: right-drag draws nothing', async () => {
    const page = await open('/?screen=review&fen=' + encodeURIComponent(START), { drawing: false })
    await rightDrag(page, 'e2', 'e4')
    expect(await arrows(page)).toEqual([])
    await page.close()
  }, 30_000)

  // ── B2: one geometry, every board ──────────────────────────────────────────
  const screens: [string, string, (p: Page) => Promise<void>][] = [
    ['Review', '/?screen=review&game=main&ply=20', async () => {}],
    ['Analyse a position', '/?screen=review&fen=' + encodeURIComponent(START), async () => {}],
    ['Home', '/?screen=home', async () => {}],
    ['Play (new game)', '/?screen=play', async () => {}],
    ['Play (a friend)', '/?screen=play&state=fgame', async () => {}],
    [
      'Puzzles',
      '/?screen=puzzles&state=promotion',
      async (p) => {
        await p.getByRole('button', { name: /Start rated/ }).click()
        await p.waitForSelector('.session[data-state="awaiting"]', { timeout: 20_000 })
      },
    ],
    [
      'the trainer',
      '/?screen=trainer&state=promotion',
      async (p) => {
        await p.getByRole('button', { name: /^Promotion drill/ }).first().click()
        // UX-2 (28): the opening page's choices are a radiogroup (ui/SegmentedControl)
        await p.getByRole('radio', { name: 'White', exact: true }).click()
        await p.getByRole('radio', { name: 'Line start', exact: true }).click()
        await p.getByRole('button', { name: /Train this line/ }).click()
        await p.waitForTimeout(500)
      },
    ],
  ]
  for (const [name, url, prep] of screens) {
    it(`B2: ${name}: every arrow's tip is its square's centre within 1 px; a knight move is an L`, async () => {
      const page = await open(url, undefined, false, false)
      await prep(page)
      await page.locator('cg-board:visible').first().waitFor()
      await page.waitForTimeout(200)
      await rightDrag(page, 'a1', 'h8')
      await rightDrag(page, 'g1', 'f3')
      await rightDrag(page, 'b8', 'd7')
      const a = await arrows(page)
      expect(a.length).toBeGreaterThanOrEqual(3)
      for (const x of a) expect(x.off, `${x.from}-${x.to}`).toBeLessThanOrEqual(1)
      const knight = a.find((x) => x.from === 'g1' && x.to === 'f3')!
      expect(knight.bends).toBe(2)
      expect(a.find((x) => x.from === 'a1')!.bends).toBe(1)
      await page.close()
    }, 40_000)
  }

  it("B2, B8: Show threat (X) draws the opponent's move as a red arrow; on Review's board too", async () => {
    const page = await open('/?screen=review&game=main&ply=20')
    await page.keyboard.press('x')
    await expect.poll(async () => (await arrows(page)).filter((a) => a.color === 'red').length).toBe(1)
    const t = (await arrows(page)).find((a) => a.color === 'red')!
    expect(t.off).toBeLessThanOrEqual(1)
    expect((await sent(page, 'threat')).length).toBe(1)
    await page.keyboard.press('x')
    await expect.poll(async () => (await arrows(page)).filter((a) => a.color === 'red').length).toBe(0)
    await page.close()
  }, 30_000)

  it('B8: no Show threat in a game against a friend', async () => {
    const page = await open('/?screen=play&state=fgame')
    expect(await page.getByRole('button', { name: /Show threat/ }).count()).toBe(0)
    await page.keyboard.press('x')
    await page.waitForTimeout(300)
    expect(await sent(page, 'threat')).toEqual([])
    await page.close()
  }, 30_000)

  // ── B4: premoves ───────────────────────────────────────────────────────────
  async function stockfishGame(query = ''): Promise<Page> {
    const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await page.addInitScript(() => localStorage.setItem('zugzwang-play-prefs', JSON.stringify({ color: 'white', skill: 3, tc: 0 })))
    await page.goto(base + '/?screen=play' + query)
    await page.locator('cg-board:visible').first().waitFor()
    await page.locator('.startbtn').click()
    await expect.poll(async () => (await sent(page, 'new_game')).length).toBe(1)
    await page.waitForTimeout(300)
    return page
  }
  it('B4: against Stockfish, a premove queued during the reply is played when it is legal', async () => {
    const page = await stockfishGame()
    await leftDrag(page, 'e2', 'e4')
    await leftDrag(page, 'g1', 'f3') // while the engine thinks: a premove
    await expect.poll(async () => (await sent(page, 'user_move')).map((p) => p.uci), { timeout: 5000 }).toEqual(['e2e4', 'g1f3'])
    await page.close()
  }, 30_000)
  it('B4: against Stockfish, a premove the reply made illegal is cancelled, with the cancel sound', async () => {
    // the scripted reply at 1.5 s, not 250 ms: under the gate's load the premove's drag could land after the reply, so no
    // premove was left to cancel (OPEN-2: gates 44e24edbbf96, f01a3840ee20 and 2fd71563d001 failed so, one run each)
    const page = await stockfishGame('&replyMs=1500')
    await leftDrag(page, 'e2', 'e4')
    await leftDrag(page, 'e4', 'd5') // exd5, but the reply is c5: nothing on d5
    // the reply's arrival, polled (a fixed 1.2 s wait failed under the gate's load: BOARD-2 B, gate fe869bd79449)
    await expect.poll(() => sounds(page), { timeout: 8000 }).toContain('illegal')
    expect((await sent(page, 'user_move')).map((p) => p.uci)).toEqual(['e2e4'])
    await page.close()
  }, 30_000)
  it('B4: the premoves setting off: a move made during the reply is not queued', async () => {
    const page = await slowGame({ premoves: false })
    await leftDrag(page, 'e2', 'e4')
    await leftDrag(page, 'g1', 'f3')
    await page.waitForTimeout(4500)
    expect((await sent(page, 'user_move')).map((p) => p.uci)).toEqual(['e2e4'])
    await page.close()
  }, 40_000)

  const friendMoves = async (page: Page) =>
    (await sent(page, 'friends_game_send')).map((p) => p.msg as { t: string; uci?: string; ply?: number }).filter((m) => m.t === 'move')
  it('B4: against a friend, a premove queued during the reply is sent when the reply arrives, at the new ply', async () => {
    const page = await open('/?screen=play&state=fgame-premove')
    await leftDrag(page, 'd4', 'b3')
    await page.waitForTimeout(100)
    await leftDrag(page, 'f2', 'f3')
    await expect.poll(() => friendMoves(page), { timeout: 5000 }).toEqual([
      { t: 'move', uci: 'd4b3', ply: 12 },
      { t: 'move', uci: 'f2f3', ply: 14 },
    ])
    await page.close()
  }, 30_000)
  it('B4: against a friend, a premove the reply made illegal is cancelled, with the cancel sound; nothing is sent', async () => {
    const page = await open('/?screen=play&state=fgame-premove')
    await leftDrag(page, 'd4', 'f5')
    await page.waitForTimeout(100)
    await leftDrag(page, 'f5', 'g7') // Nxg7, but Bxf5 takes the knight
    await page.waitForTimeout(1500)
    expect(await friendMoves(page)).toEqual([{ t: 'move', uci: 'd4f5', ply: 12 }])
    expect(await sounds(page)).toContain('illegal')
    await page.close()
  }, 30_000)

  // ── B4, as changed by the owner 2026-11-29: several premoves, as on Chess.com ──────────────────────────────
  // the scripted engine replies after 3 s, so the drags land before it even on a loaded machine
  async function slowGame(prefs?: Record<string, unknown>): Promise<Page> {
    const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await page.addInitScript((p) => {
      localStorage.setItem('zugzwang-play-prefs', JSON.stringify({ color: 'white', skill: 3, tc: 0 }))
      if (p) localStorage.setItem('zugzwang.prefs', JSON.stringify(p))
    }, prefs ?? null)
    await page.goto(base + '/?screen=play&replyMs=3000')
    await page.locator('cg-board:visible').first().waitFor()
    await page.locator('.startbtn').click()
    await expect.poll(async () => (await sent(page, 'new_game')).length).toBe(1)
    await page.waitForTimeout(300)
    return page
  }
  it('B4: against Stockfish, three premoves queued during the reply are played one per turn, in order', async () => {
    const page = await slowGame()
    await leftDrag(page, 'e2', 'e4')
    await page.waitForTimeout(80)
    await leftDrag(page, 'g1', 'f3')
    await leftDrag(page, 'f1', 'c4')
    await leftDrag(page, 'b1', 'c3')
    // the board shows them played ahead, their squares marked
    expect(await page.locator('cg-board:visible square.current-premove').count()).toBe(6)
    await expect.poll(async () => (await sent(page, 'user_move')).map((p) => p.uci), { timeout: 20_000 }).toEqual(['e2e4', 'g1f3', 'f1c4', 'b1c3'])
    await page.close()
  }, 60_000)
  it('B4: a queued premove the reply makes illegal cancels the whole queue, with the cancel sound', async () => {
    const page = await slowGame()
    await leftDrag(page, 'e2', 'e4')
    await page.waitForTimeout(80)
    await leftDrag(page, 'e4', 'd5') // exd5, but the reply is c5: nothing on d5
    await leftDrag(page, 'g1', 'f3')
    await page.waitForTimeout(4500)
    expect((await sent(page, 'user_move')).map((p) => p.uci)).toEqual(['e2e4'])
    expect(await sounds(page)).toContain('illegal')
    expect(await page.locator('cg-board:visible square.current-premove').count()).toBe(0)
    await page.close()
  }, 40_000)
  it('B4: a right-click on the board clears the queue; nothing queued is played', async () => {
    const page = await slowGame()
    await leftDrag(page, 'e2', 'e4')
    await page.waitForTimeout(80)
    await leftDrag(page, 'g1', 'f3')
    await leftDrag(page, 'f1', 'c4')
    const c = await centre(page, 'a6')
    await page.mouse.click(c.x, c.y, { button: 'right' })
    expect(await page.locator('cg-board:visible square.current-premove').count()).toBe(0)
    expect(await squaresMarked(page, 'red')).toBe(0) // the right-click cleared, it drew nothing
    await page.waitForTimeout(4500)
    expect((await sent(page, 'user_move')).map((p) => p.uci)).toEqual(['e2e4'])
    await page.close()
  }, 40_000)
  it('B4: against a friend, two premoves queued are sent one per turn, each at its ply', async () => {
    // CHECK-1 E: maxk's replies are held until released, so both premoves are queued before his first reply whatever the load
    const page = await open('/?screen=play&state=fgame-premove&holdReplies=1')
    const release = () => page.evaluate(() => (window as unknown as { __releaseReply: () => boolean }).__releaseReply())
    await leftDrag(page, 'd4', 'b3')
    await expect.poll(() => friendMoves(page), { timeout: 15_000 }).toEqual([{ t: 'move', uci: 'd4b3', ply: 12 }])
    await leftDrag(page, 'f2', 'f3')
    await leftDrag(page, 'g2', 'g4')
    // the two are premoves: nothing more is sent before maxk answers
    expect(await friendMoves(page)).toEqual([{ t: 'move', uci: 'd4b3', ply: 12 }])
    expect(await release()).toBe(true)
    await expect.poll(() => friendMoves(page), { timeout: 15_000 }).toEqual([
      { t: 'move', uci: 'd4b3', ply: 12 },
      { t: 'move', uci: 'f2f3', ply: 14 },
    ])
    expect(await release()).toBe(true)
    await expect.poll(() => friendMoves(page), { timeout: 15_000 }).toEqual([
      { t: 'move', uci: 'd4b3', ply: 12 },
      { t: 'move', uci: 'f2f3', ply: 14 },
      { t: 'move', uci: 'g2g4', ply: 16 },
    ])
    await page.close()
  }, 40_000)

  // ── B3: the promotion modes ───────────────────────────────────────────────
  async function promote(prefs: Record<string, unknown>) {
    const page = await open('/?screen=review&fen=' + encodeURIComponent(PROMO_FEN), prefs)
    const a = await centre(page, 'b7')
    const b = await centre(page, 'a8')
    await page.mouse.click(a.x, a.y)
    await page.waitForTimeout(150)
    await page.mouse.click(b.x, b.y)
    await page.waitForTimeout(400)
    return page
  }
  it('B3: "Always a queen" promotes to a queen at once, no picker', async () => {
    const page = await promote({ promotion: 'queen' })
    expect(await page.locator('.promo-scrim:visible').count()).toBe(0)
    await expect.poll(() => sent(page, 'probe_move')).toEqual([{ fen: PROMO_FEN, uci: 'b7a8q' }])
    await page.close()
  }, 30_000)
  it('B3: "Queen when premoving" and "Ask" open the picker for an ordinary move', async () => {
    for (const promotion of ['premove', 'ask']) {
      const page = await promote({ promotion })
      expect(await page.locator('.promo-scrim:visible').count()).toBe(1)
      await page.close()
    }
  }, 30_000)
  it('B3: move input "click" only: a drag does not move; legal-move dots off: none drawn', async () => {
    const page = await open('/?screen=review&fen=' + encodeURIComponent(START), { moveInput: 'click', legalMoves: false })
    await leftDrag(page, 'e2', 'e4')
    await page.waitForTimeout(300)
    expect(await sent(page, 'probe_move')).toEqual([])
    const e2 = await centre(page, 'e2')
    await page.mouse.click(e2.x, e2.y)
    expect(await page.locator('cg-board:visible square.move-dest').count()).toBe(0)
    await page.close()
  }, 30_000)
  it('B3: coordinates off draw none; outside puts them beside the board', async () => {
    let page = await open('/?screen=review&fen=' + encodeURIComponent(START), { coordinates: 'off' })
    expect(await page.locator('.cg-wrap:visible coords').count()).toBe(0)
    await page.close()
    page = await open('/?screen=review&fen=' + encodeURIComponent(START), { coordinates: 'outside' })
    const board = (await page.locator('cg-board:visible').first().boundingBox())!
    const ranks = (await page.locator('.cg-wrap:visible coords.ranks').first().boundingBox())!
    expect(ranks.x + ranks.width).toBeLessThanOrEqual(board.x + 1)
    await page.close()
  }, 30_000)

  // ── B6: game end ───────────────────────────────────────────────────────────
  it('B6: a friend game won on resignation: a crown, a flag, and the loser tips over', async () => {
    const page = await open('/?screen=play&state=fgame-over')
    const badges = await wrap(page).locator('.end-badge').evaluateAll((els) => els.map((e) => (e as HTMLElement).dataset.badge))
    expect(badges.sort()).toEqual(['crown', 'resign'])
    expect(await wrap(page).getAttribute('data-tip')).toBe('black')
    // the tipped king is drawn on its own square, under the loser's badge
    const king = (await wrap(page).locator('[data-testid="tipped-king"]').boundingBox())!
    const sq = await wrap(page).locator('[data-testid="tipped-king"]').getAttribute('data-square')
    const c = await centre(page, sq!)
    expect(Math.abs(king.x + king.width / 2 - c.x)).toBeLessThanOrEqual(1)
    expect(Math.abs(king.y + king.height / 2 - c.y)).toBeLessThanOrEqual(1)
    const badge = (await wrap(page).locator('.end-badge[data-badge="resign"]').boundingBox())!
    expect(badge.x).toBeGreaterThan(c.x - 50)
    await page.close()
  }, 30_000)
  it('B6: reduced motion and "Badges only" give badges and no tip; "Off" gives nothing', async () => {
    let page = await open('/?screen=play&state=fgame-over', undefined, true)
    expect(await wrap(page).locator('.end-badge').count()).toBe(2)
    expect(await wrap(page).getAttribute('data-tip')).toBeNull()
    await page.close()
    page = await open('/?screen=play&state=fgame-over', { gameEnd: 'badges' })
    expect(await wrap(page).locator('.end-badge').count()).toBe(2)
    expect(await wrap(page).getAttribute('data-tip')).toBeNull()
    await page.close()
    page = await open('/?screen=play&state=fgame-over', { gameEnd: 'off' })
    expect(await wrap(page).locator('.end-badge').count()).toBe(0)
    await page.close()
  }, 40_000)

  // ── B7: the eval bar ───────────────────────────────────────────────────────
  it('B7: the eval bar is 26 px, its number at the winning side\'s end in that part\'s colour, and it follows Flip', async () => {
    const page = await open('/?screen=review&game=main&ply=30')
    const bar = page.locator('[data-testid="eval-bar"]:visible').first()
    await bar.waitFor()
    const box = (await bar.boundingBox())!
    expect(Math.round(box.width)).toBe(26)
    const read = async () => ({
      winner: await bar.getAttribute('data-winner'),
      at: await bar.getAttribute('data-at'),
      ink: await bar.locator('.num').evaluate((e) => getComputedStyle(e).color).catch(() => null),
    })
    const a = await read()
    if (a.winner) {
      const black = await isBlack(page)
      const winnerAtBottom = (a.winner === 'white') === !black
      expect(a.at).toBe(winnerAtBottom ? 'bottom' : 'top')
      expect(a.ink).toBe(a.winner === 'white' ? 'rgb(58, 59, 66)' : 'rgb(201, 201, 207)')
      await page.keyboard.press('f')
      await page.waitForTimeout(200)
      expect((await read()).at).toBe(winnerAtBottom ? 'top' : 'bottom')
    }
    await page.close()
  }, 30_000)
  it('B7: the eval bar setting off hides it', async () => {
    const page = await open('/?screen=review&game=main&ply=30', { evalBar: false })
    expect(await page.locator('[data-testid="eval-bar"]:visible').count()).toBe(0)
    await page.close()
  }, 30_000)

  // ── B5: the label colour ───────────────────────────────────────────────────
  it("B5: Review's last move takes its label's colour; the setting off keeps the neutral tint", async () => {
    let page = await open('/?screen=review&game=main&ply=20')
    expect(await page.locator('cg-board:visible square.lq').count()).toBe(2)
    await page.close()
    page = await open('/?screen=review&game=main&ply=20', { labelColour: false })
    expect(await page.locator('cg-board:visible square.lq').count()).toBe(0)
    expect(await page.locator('cg-board:visible square.lm-light, cg-board:visible square.lm-dark').count()).toBe(2)
    await page.close()
  }, 30_000)
})
