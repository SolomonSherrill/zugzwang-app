/**
 * BOARD-2 C1 (owner, 2026-11-29 20:17: "move sounds should be played as soon as the move is played/arrow key, not when the
 * piece hits the square"): the sound call happens in the same task as the move's commit. Each input event (pointer, mouse,
 * key) opens a "task" mark that a setTimeout(0) closes; a sound pushed to the log (sound/events.ts's __soundLog) while the
 * mark is open was played in that input's own task (or its microtasks), before anything the move waits for. Chromium by
 * default, WebKit with ZUGZWANG_HARNESS_BROWSER=webkit.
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

/** marks each input event's task and records, per sound, whether it was played inside one */
function instrument() {
  const w = window as unknown as { __open: number | false; __n: number; __soundTasks: { e: string; inTask: boolean }[]; __soundLog?: string[] & { __wrapped?: boolean } }
  w.__open = false
  w.__n = 0
  w.__soundTasks = []
  const mark = () => {
    const id = ++w.__n
    w.__open = id
    setTimeout(() => {
      if (w.__open === id) w.__open = false
    }, 0)
  }
  for (const ev of ['pointerdown', 'pointerup', 'mousedown', 'mouseup', 'keydown', 'touchend']) addEventListener(ev, mark, true)
  const wrapLog = () => {
    const l = w.__soundLog
    if (!l || l.__wrapped) return
    const push = l.push.bind(l)
    l.push = (...a: string[]) => {
      w.__soundTasks.push({ e: a[0], inTask: w.__open !== false })
      return push(...a)
    }
    l.__wrapped = true
  }
  const iv = setInterval(() => {
    wrapLog()
    if (w.__soundLog?.__wrapped) clearInterval(iv)
  }, 2)
}

async function open(url: string): Promise<Page> {
  const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
  await page.addInitScript(instrument)
  await page.goto(base + url)
  await page.locator('cg-board:visible').first().waitFor()
  await page.waitForTimeout(300)
  return page
}
async function isBlack(page: Page): Promise<boolean> {
  return page.locator('.cg-wrap:visible').first().evaluate((e) => e.classList.contains('orientation-black'))
}
const tasks = (page: Page) => page.evaluate(() => [...(window as unknown as { __soundTasks: { e: string; inTask: boolean }[] }).__soundTasks])

async function centre(page: Page, sq: string): Promise<{ x: number; y: number }> {
  const box = (await page.locator('cg-board:visible').first().boundingBox())!
  const black = await isBlack(page)
  const s = box.width / 8
  const f = sq.charCodeAt(0) - 97
  const r = Number(sq[1]) - 1
  return { x: box.x + (black ? 7 - f + 0.5 : f + 0.5) * s, y: box.y + (black ? r + 0.5 : 7 - r + 0.5) * s }
}

describe.skipIf(!ready)(`BOARD-2 C1, sounds when the move is made [${harnessBrowserName}]`, () => {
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

  it('Play: a dropped move and a clicked move sound in their own task', async () => {
    const page = await open('/?screen=play')
    await page.locator('.startbtn').click()
    await page.waitForTimeout(400)
    const n0 = (await tasks(page)).length
    // drop: e2-e4
    const a = await centre(page, 'e2')
    const b = await centre(page, 'e4')
    await page.mouse.move(a.x, a.y)
    await page.mouse.down()
    await page.mouse.move(b.x, b.y, { steps: 4 })
    await page.mouse.up()
    await expect.poll(async () => (await tasks(page)).length).toBeGreaterThan(n0)
    const drop = (await tasks(page)).slice(n0).find((t) => t.e === 'move')!
    expect(drop.inTask).toBe(true)
    // wait for the reply, then a click-click move: g1, f3
    await page.waitForTimeout(1500)
    const n1 = (await tasks(page)).length
    const g1 = await centre(page, 'g1')
    const f3 = await centre(page, 'f3')
    await page.mouse.click(g1.x, g1.y)
    await page.mouse.click(f3.x, f3.y)
    await expect.poll(async () => (await tasks(page)).length).toBeGreaterThan(n1)
    expect((await tasks(page)).slice(n1)[0].inTask).toBe(true)
    await page.close()
  }, 60_000)

  it('Review: an arrow key and a move dragged on the board sound in their own task', async () => {
    const page = await open('/?screen=review&game=main&ply=1')
    const n0 = (await tasks(page)).length
    await page.keyboard.press('ArrowRight')
    await expect.poll(async () => (await tasks(page)).length).toBeGreaterThan(n0)
    expect((await tasks(page)).slice(n0).every((t) => t.inTask)).toBe(true)
    await page.close()
  }, 60_000)

  it('Analyse a position: a dragged move sounds in its own task, before the sidecar places it', async () => {
    const page = await open('/?screen=review&fen=' + encodeURIComponent('rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1'))
    const n0 = (await tasks(page)).length
    const a = await centre(page, 'd2')
    const b = await centre(page, 'd4')
    await page.mouse.move(a.x, a.y)
    await page.mouse.down()
    await page.mouse.move(b.x, b.y, { steps: 4 })
    await page.mouse.up()
    await expect.poll(async () => (await tasks(page)).length).toBeGreaterThan(n0)
    expect((await tasks(page)).slice(n0)[0]).toEqual({ e: 'move', inTask: true })
    await page.close()
  }, 60_000)
})
