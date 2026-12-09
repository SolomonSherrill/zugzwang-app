/**
 * BOARD-1 C (DESIGN.md "Owner rulings, 2026-11-29 (BOARD-1)"): Play's move list (R9PlayFull), the board growing with the
 * window, arrow keys against Stockfish and a friend, focus mode, rematch, the shortcuts sheet. DOM checks in the browser
 * harness at 1440 x 940 and 1920 x 1080 (clipping, overflow, alignment as pixel offsets); Chromium by default, WebKit
 * with ZUGZWANG_HARNESS_BROWSER=webkit.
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

async function open(url: string, w = 1440, h = 940, init?: Record<string, string>): Promise<Page> {
  const page = await browser!.newPage({ viewport: { width: w, height: h } })
  if (init) await page.addInitScript((kv) => { for (const [k, v] of Object.entries(kv)) localStorage.setItem(k, v) }, init)
  await page.goto(base + url)
  await page.locator('cg-board:visible').first().waitFor()
  await page.waitForTimeout(250)
  return page
}
const box = async (page: Page, sel: string) => (await page.locator(sel).first().boundingBox())!
const overflow = (page: Page, sel: string) =>
  page.locator(sel).first().evaluate((e) => ({ x: e.scrollWidth - e.clientWidth, y: e.scrollHeight - e.clientHeight }))

async function centre(page: Page, sq: string) {
  const b = await box(page, 'cg-board:visible')
  const black = await page.locator('.cg-wrap:visible').first().evaluate((e) => e.classList.contains('orientation-black'))
  const s = b.width / 8
  const f = sq.charCodeAt(0) - 97
  const r = Number(sq[1]) - 1
  return { x: b.x + (black ? 7 - f + 0.5 : f + 0.5) * s, y: b.y + (black ? r + 0.5 : 7 - r + 0.5) * s }
}
async function drag(page: Page, from: string, to: string) {
  const a = await centre(page, from)
  const b = await centre(page, to)
  await page.mouse.move(a.x, a.y)
  await page.mouse.down()
  await page.mouse.move(b.x, b.y, { steps: 4 })
  await page.mouse.up()
}
const sent = (page: Page, m: string) =>
  page.evaluate((x) => (window as unknown as { __harness: { requestLog: { method: string; params: Record<string, unknown> }[] } }).__harness.requestLog.filter((r) => r.method === x).map((r) => r.params), m)

describe.skipIf(!ready)(`BOARD-1 C, Play and the sheet [${harnessBrowserName}]`, () => {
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

  for (const [w, h] of [[1440, 940], [1920, 1080]]) {
    it(`C1, C2 at ${w} x ${h}: the move list runs the board's height, 34 px rows, 15 px moves, a hairline; nothing clips or overflows sideways`, async () => {
      const page = await open('/?screen=play&state=fgame', w, h)
      const list = await box(page, '[data-testid="play-moves"]')
      const row = page.locator('[data-testid="play-moves"] .mrow').first()
      const rb = (await row.boundingBox())!
      expect(Math.round(rb.height)).toBeGreaterThanOrEqual(34)
      const st = await row.evaluate((e) => ({ fs: getComputedStyle(e).fontSize, bb: getComputedStyle(e).borderBottomWidth }))
      expect(st.fs).toBe('15px')
      expect(st.bb).toBe('1px')
      expect((await overflow(page, '[data-testid="play-moves"]')).x).toBeLessThanOrEqual(0)
      const board = await box(page, 'cg-board:visible')
      const aside = await box(page, 'aside[aria-label="Game"]')
      expect(board.x + board.width).toBeLessThanOrEqual(aside.x + 1)
      expect(aside.x + aside.width).toBeLessThanOrEqual(w + 1)
      expect(list.y + list.height).toBeLessThanOrEqual(h + 1)
      // the latest move is marked and in view
      const sel = await box(page, '[data-testid="play-moves"] .cell.sel')
      expect(sel.y).toBeGreaterThanOrEqual(list.y - 1)
      expect(sel.y + sel.height).toBeLessThanOrEqual(list.y + list.height + 1)
      if (w === 1920) {
        expect(board.width).toBeLessThanOrEqual(900)
        expect(board.width).toBeGreaterThan(800)
        expect(Math.round(aside.width)).toBe(460)
      }
      await page.close()
    }, 60_000)
  }

  for (const [w, h] of [[1440, 940], [1920, 1080]]) {
    it(`C1 at ${w} x ${h}: a 60-move game's list scrolls inside the panel, the latest marked and in view; focus on and off`, async () => {
      const page = await open('/?screen=play&state=fgame-long', w, h)
      const list = page.locator('[data-testid="play-moves"]')
      expect(await list.locator('.mrow').count()).toBe(60)
      const lb = (await list.boundingBox())!
      const o = await list.evaluate((e) => ({ y: e.scrollHeight > e.clientHeight, x: e.scrollWidth - e.clientWidth }))
      expect(o.y).toBe(true)
      expect(o.x).toBeLessThanOrEqual(0)
      const sel = (await list.locator('.cell.sel').boundingBox())!
      expect(sel.y + sel.height).toBeLessThanOrEqual(lb.y + lb.height + 1)
      // the chat stays under the list, inside the window
      const chat = (await page.locator('section.chat').boundingBox())!
      expect(chat.y + chat.height).toBeLessThanOrEqual(h + 1)
      expect(chat.y).toBeGreaterThanOrEqual(lb.y + lb.height - 1)
      await page.keyboard.press('z')
      await page.waitForTimeout(300)
      const board = (await page.locator('cg-board:visible').boundingBox())!
      expect(board.y + board.height).toBeLessThanOrEqual(h + 1)
      expect(board.x + board.width).toBeLessThanOrEqual(w + 1)
      await page.close()
    }, 60_000)
  }

  it('C3: against a friend, ←/Home step back (the board view-only), → and End return to live; a new move snaps back', async () => {
    const page = await open('/?screen=play&state=fgame-premove')
    const sel = () => page.locator('[data-testid="play-moves"] .cell.sel').textContent()
    const last = await sel()
    await page.keyboard.press('ArrowLeft')
    expect(await sel()).not.toBe(last)
    await page.keyboard.press('Home')
    expect(await page.locator('[data-testid="play-moves"] .cell.sel').count()).toBe(0)
    // view-only: a move made now is not sent
    await drag(page, 'e2', 'e4')
    await page.waitForTimeout(300)
    expect((await sent(page, 'friends_game_send')).length).toBe(0)
    await page.keyboard.press('End')
    expect(await sel()).toBe(last)
    // a move made live, then the reply arrives while we look back: the board snaps to live
    await drag(page, 'd4', 'b3')
    await page.waitForTimeout(150)
    await page.keyboard.press('ArrowLeft')
    await page.waitForTimeout(900)
    expect(await sel()).toBe('Be6')
    await page.close()
  }, 60_000)

  it('C4: focus mode (Z or the button) hides the side panel and grows the board; Esc leaves; remembered', async () => {
    const page = await open('/?screen=play&state=fgame')
    const before = await box(page, 'cg-board:visible')
    await page.keyboard.press('z')
    await page.waitForTimeout(300)
    expect(await page.locator('aside[aria-label="Game"]').count()).toBe(0)
    const after = await box(page, 'cg-board:visible')
    expect(after.width).toBeGreaterThan(before.width)
    expect(await page.evaluate(() => JSON.parse(localStorage.getItem('zugzwang.prefs') ?? '{}').focusMode)).toBe(true)
    await page.reload()
    await page.locator('cg-board:visible').first().waitFor()
    expect(await page.locator('aside[aria-label="Game"]').count()).toBe(0)
    await page.keyboard.press('Escape')
    await page.waitForTimeout(200)
    expect(await page.locator('aside[aria-label="Game"]').count()).toBe(1)
    await page.close()
  }, 60_000)

  it('C4: in focus mode a chat line arriving shows a dot on the Focus button', async () => {
    const page = await open('/?screen=play&state=fgame-collapsed', 1440, 940, { 'zugzwang.prefs': JSON.stringify({ focusMode: true }) })
    await page.locator('[data-testid="focus-unread"]').waitFor({ timeout: 6000 })
    await page.close()
  }, 60_000)

  it('C7: a game played in the app has "Rematch, colours swapped" in Review: the same level, the other side', async () => {
    const page = await open('/?screen=review&game=played')
    const g = await page.evaluate(async () => {
      const w = window as unknown as { __harness: { requestLog: { method: string; params: Record<string, unknown> }[] } }
      return w.__harness.requestLog.find((r) => r.method === 'get_game')?.params
    })
    expect(g).toBeTruthy()
    await page.getByRole('button', { name: 'More actions' }).click()
    const item = page.getByRole('menuitem', { name: 'Rematch, colours swapped' })
    // the recorded game (review/ui_fixtures, played_fixtures.json): played in the app as White at level 3
    await item.click()
    await expect.poll(async () => (await sent(page, 'new_game')).length).toBe(1)
    const ng = (await sent(page, 'new_game'))[0]
    expect(ng).toMatchObject({ color: 'black', skill: 3 })
    await page.close()
  }, 60_000)

  it('C6: Play from here in Analyse a position: the side and level chosen start a game from that position', async () => {
    const fen = 'r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4'
    const page = await open('/?screen=review&fen=' + encodeURIComponent(fen))
    await page.getByRole('button', { name: 'Play from here' }).click()
    const pop = page.locator('[data-testid="play-from-here"]')
    await pop.getByRole('radio', { name: 'Black' }).click()
    await pop.getByRole('slider').fill('7')
    await pop.getByRole('button', { name: 'Start the game' }).click()
    await expect.poll(async () => (await sent(page, 'new_game')).length).toBe(1)
    const ng = (await sent(page, 'new_game'))[0]
    expect(ng).toMatchObject({ color: 'black', skill: 7, fen })
    await page.close()
  }, 60_000)

  it('UX-1 C (playgames#2, #11): Play from here takes the focus, Esc and Cancel give it back, a click outside closes it; disabled at a mate, it says why', async () => {
    const fen = 'r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4'
    const page = await open('/?screen=review&fen=' + encodeURIComponent(fen))
    const active = () => page.evaluate(() => ({ role: document.activeElement?.getAttribute('role'), checked: document.activeElement?.getAttribute('aria-checked'), text: document.activeElement?.textContent?.trim() }))
    const trigger = page.getByRole('button', { name: 'Play from here' })
    const pop = page.locator('[data-testid="play-from-here"]')
    await trigger.click()
    await pop.waitFor()
    expect(await active()).toMatchObject({ role: 'radio', checked: 'true', text: 'White' })
    await page.keyboard.press('Escape')
    await expect.poll(() => pop.count()).toBe(0)
    expect((await active()).text).toBe('Play from here')
    await page.keyboard.press('Enter')
    await pop.waitFor()
    await pop.getByRole('button', { name: 'Cancel' }).click()
    await expect.poll(() => pop.count()).toBe(0)
    expect((await active()).text).toBe('Play from here')
    await trigger.click()
    await pop.waitFor()
    const b = await box(page, 'cg-board:visible')
    await page.mouse.click(b.x + b.width / 2, b.y + 4)
    await expect.poll(() => pop.count()).toBe(0)
    expect(await sent(page, 'new_game')).toEqual([])
    await page.close()

    const mate = await open('/?screen=review&fen=' + encodeURIComponent('rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3'))
    const off = mate.getByRole('button', { name: 'Play from here' })
    expect(await off.isDisabled()).toBe(true)
    expect(await off.getAttribute('title')).toBe('The game is over in this position')
    await mate.close()
  }, 60_000)

  for (const [w, h] of [[1440, 940], [1920, 1080]]) {
    it(`C5 at ${w} x ${h}: Review's Eval / Time switch shows each move's time with a bar scaled to the longest; nothing overflows`, async () => {
      const page = await open('/?screen=review&game=main&ply=20', w, h)
      await page.getByRole('tab', { name: 'Moves' }).click()
      const sw = page.locator('[data-testid="list-mode"]')
      await sw.waitFor()
      await sw.getByRole('radio', { name: 'Time' }).click()
      const evs = await page.locator('[role="grid"][aria-label="Moves"] .cell .cev').allTextContents()
      expect(evs.filter((t) => /^(\d+(\.\d)? s|\d+:\d\d)$/.test(t)).length).toBeGreaterThan(5)
      const widths = await page.locator('.tbar span').evaluateAll((els) => els.map((e) => parseFloat((e as HTMLElement).style.width)))
      expect(Math.max(...widths)).toBe(100)
      const o = await page.locator('aside .scroll').first().evaluate((e) => e.scrollWidth - e.clientWidth)
      expect(o).toBeLessThanOrEqual(0)
      await sw.getByRole('radio', { name: 'Eval' }).click()
      expect(await page.locator('.tbar').count()).toBe(0)
      await page.close()
    }, 60_000)
  }
  it('C5: a game with no clock data has no Eval / Time switch', async () => {
    const page = await open('/?screen=review&game=main&ply=20&state=noclocks')
    await page.getByRole('tab', { name: 'Moves' }).click()
    await page.locator('[role="grid"][aria-label="Moves"]').first().waitFor()
    expect(await page.locator('[data-testid="list-mode"]').count()).toBe(0)
    await page.close()
  }, 60_000)
  it('C9: the move counts\' names are each cut on their own with a gap between them, the full name as the title', async () => {
    const page = await open('/?screen=review&game=main&names=long')
    await page.getByRole('tab', { name: 'Moves' }).click()
    const spans = page.locator('#counts .ch span')
    await spans.first().waitFor()
    const a = (await spans.nth(0).boundingBox())!
    const b = (await spans.nth(1).boundingBox())!
    expect(b.x - (a.x + a.width)).toBeGreaterThanOrEqual(8)
    for (const i of [0, 1]) {
      const s = spans.nth(i)
      const st = await s.evaluate((e) => ({ over: e.scrollWidth > e.clientWidth, ell: getComputedStyle(e).textOverflow, title: e.getAttribute('title'), text: e.textContent }))
      expect(st.ell).toBe('ellipsis')
      expect(st.title).toBe(st.text)
    }
    await page.close()
  }, 60_000)

  it('C8: "?" opens the shortcuts sheet listing the registry; Esc closes it; nothing clips', async () => {
    for (const [w, h] of [[1440, 940], [1920, 1080]]) {
      const page = await open('/?screen=review&game=main', w, h)
      await page.keyboard.press('?')
      const sheet = page.locator('[data-testid="shortcuts-sheet"]')
      await sheet.waitFor()
      const b = (await sheet.boundingBox())!
      expect(b.y).toBeGreaterThanOrEqual(0)
      expect(b.y + b.height).toBeLessThanOrEqual(h)
      expect(await sheet.getByText('Focus mode (Esc leaves)').count()).toBe(1)
      expect(await sheet.getByText('Show threat').count()).toBeGreaterThan(0)
      await page.keyboard.press('Escape')
      expect(await sheet.count()).toBe(0)
      await page.close()
    }
  }, 60_000)
})
