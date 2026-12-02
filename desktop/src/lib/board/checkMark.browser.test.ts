/**
 * EXPLAIN-5 F (owner, 2026-12-01: "bug: when you check in play with stockfish it puts the red thing around your king"): the
 * check mark is on the king really in check, in Play against Stockfish and in a game against a friend, with premoves on and
 * off. Chessground read `check: true` as its own turnColor, which is the user's while premoves are possible, so a check the
 * user gave marked the user's king; Board.svelte now passes the colour in check (the side to move of the position).
 * The browser harness (Vite with vite.harness.config.ts, the app over the fake sidecar), Chromium by default, WebKit with
 * ZUGZWANG_HARNESS_BROWSER=webkit; the engine's moves scripted with ?replies= (harness/fakePlay.ts), the friend's in
 * ?state=fgame-premove (harness/friendsHarness.ts: 7. Nd5 is answered with Qa5+). Skipped when the browser or the private
 * fixtures are not installed.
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

const board = (page: Page) => page.locator('cg-board:visible').first()

async function centre(page: Page, sq: string): Promise<{ x: number; y: number }> {
  const box = (await board(page).boundingBox())!
  const black = await page.locator('.cg-wrap:visible').first().evaluate((e) => e.classList.contains('orientation-black'))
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
  await page.mouse.move((a.x + b.x) / 2, (a.y + b.y) / 2, { steps: 3 })
  await page.mouse.move(b.x, b.y, { steps: 3 })
  await page.mouse.up()
}

/** The squares chessground marks as in check, by name (each mark's centre read against the board's squares). */
async function checkMarks(page: Page): Promise<string[]> {
  const box = (await board(page).boundingBox())!
  const black = await page.locator('.cg-wrap:visible').first().evaluate((e) => e.classList.contains('orientation-black'))
  const s = box.width / 8
  const out: string[] = []
  for (const m of await board(page).locator('square.check').all()) {
    const b = (await m.boundingBox())!
    const col = Math.floor((b.x + b.width / 2 - box.x) / s)
    const row = Math.floor((b.y + b.height / 2 - box.y) / s)
    const f = black ? 7 - col : col
    const r = black ? row : 7 - row
    out.push(String.fromCharCode(97 + f) + (r + 1))
  }
  return out.sort()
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

/** Play against Stockfish as White, the engine's replies scripted, each after *replyMs*. */
async function stockfishGame(premoves: boolean, replies: string, replyMs: number): Promise<Page> {
  const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
  await page.addInitScript(
    (p) => {
      localStorage.setItem('zugzwang-play-prefs', JSON.stringify({ color: 'white', skill: 3, tc: 0 }))
      localStorage.setItem('zugzwang.prefs', JSON.stringify({ premoves: p }))
    },
    premoves,
  )
  await page.goto(base + `/?screen=play&replies=${encodeURIComponent(replies)}&replyMs=${replyMs}`)
  await board(page).waitFor()
  await page.locator('.startbtn').click()
  await expect.poll(async () => (await sent(page, 'new_game')).length).toBe(1)
  await page.waitForTimeout(300)
  return page
}

async function friendGame(premoves: boolean): Promise<Page> {
  const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
  await page.addInitScript((p) => localStorage.setItem('zugzwang.prefs', JSON.stringify({ premoves: p })), premoves)
  await page.goto(base + '/?screen=play&state=fgame-premove')
  await board(page).waitFor()
  await page.waitForTimeout(300)
  return page
}

describe.skipIf(!ready)(`EXPLAIN-5 F, the check mark on the king in check [${harnessBrowserName}]`, () => {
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

  for (const premoves of [true, false]) {
    const on = premoves ? 'on' : 'off'
    it(`Play: the user's check (3.Bb5+) marks Black's king, not the user's, while the engine thinks (premoves ${on})`, async () => {
      // 1.e4 c5 2.Nf3 d6 3.Bb5+: each reply comes after 3 s, so the board is read while the engine thinks about the check
      const page = await stockfishGame(premoves, 'c5,d6,Bd7', 3000)
      await leftDrag(page, 'e2', 'e4')
      await expect.poll(async () => (await sent(page, 'user_move')).length, { timeout: 5000 }).toBe(1)
      await page.waitForTimeout(3600)
      await leftDrag(page, 'g1', 'f3')
      await expect.poll(async () => (await sent(page, 'user_move')).length, { timeout: 5000 }).toBe(2)
      await page.waitForTimeout(3600)
      await leftDrag(page, 'f1', 'b5')
      await expect.poll(async () => (await sent(page, 'user_move')).map((p) => p.uci), { timeout: 5000 }).toEqual(['e2e4', 'g1f3', 'f1b5'])
      await expect.poll(() => checkMarks(page), { timeout: 2000 }).toEqual(['e8'])
      await page.close()
    }, 60_000)
    it(`Play: the engine's check (2...Qh4+) marks the user's king (premoves ${on})`, async () => {
      const page = await stockfishGame(premoves, 'e5,Qh4+', 300)
      await leftDrag(page, 'f2', 'f3')
      await expect.poll(async () => (await sent(page, 'user_move')).length, { timeout: 5000 }).toBe(1)
      await page.waitForTimeout(1200)
      await leftDrag(page, 'e1', 'f2')
      await expect.poll(async () => (await sent(page, 'user_move')).map((p) => p.uci), { timeout: 5000 }).toEqual(['f2f3', 'e1f2'])
      await expect.poll(() => checkMarks(page), { timeout: 5000 }).toEqual(['f2'])
      await page.close()
    }, 60_000)
    it(`a friend: the user's check (7.Bb5+) marks Black's king, not the user's, while the friend is to move (premoves ${on})`, async () => {
      const page = await friendGame(premoves)
      await leftDrag(page, 'f1', 'b5')
      await expect.poll(() => checkMarks(page), { timeout: 5000 }).toEqual(['e8'])
      await page.waitForTimeout(500)
      expect(await checkMarks(page)).toEqual(['e8'])
      await page.close()
    }, 30_000)
    it(`a friend: the friend's check (7.Nd5 Qa5+) marks the user's king (premoves ${on})`, async () => {
      const page = await friendGame(premoves)
      await leftDrag(page, 'c3', 'd5')
      await expect.poll(() => checkMarks(page), { timeout: 5000 }).toEqual(['e1'])
      await page.close()
    }, 30_000)
  }
})
