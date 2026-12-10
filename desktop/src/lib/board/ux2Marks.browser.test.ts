/**
 * UX-2 B marks (DESIGN.md "UX-2"; review/scratch/ux2/fixes-marks.md), in the browser harness (the App over the fake
 * sidecar), headless Chromium (or WebKit with ZUGZWANG_HARNESS_BROWSER=webkit): the promotion picker's two-tone focus ring
 * (item 3), the blue square on the Blue theme and the mark colours read from marks.ts (item 4, F11), Practice's hint
 * sentence (item 5), and the rank coordinates inside the board (the 3 px clip). Skipped without Chromium or the fixtures.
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

async function open(url: string, opts: { theme?: string; viewport?: { width: number; height: number } } = {}): Promise<Page> {
  const page = await browser!.newPage({ viewport: opts.viewport ?? { width: 1440, height: 940 } })
  await page.addInitScript((t) => {
    localStorage.setItem('zugzwang.prefs', JSON.stringify({ bestArrowAnalysis: false }))
    if (t) localStorage.setItem('zugzwang.boardTheme', t)
  }, opts.theme ?? null)
  await page.goto(base + url)
  await page.locator('cg-board:visible').first().waitFor()
  await page.waitForTimeout(200)
  return page
}

async function centre(page: Page, sq: string): Promise<{ x: number; y: number }> {
  const box = (await page.locator('cg-board:visible').first().boundingBox())!
  const s = box.width / 8
  const f = sq.charCodeAt(0) - 97
  const r = Number(sq[1]) - 1
  return { x: box.x + (f + 0.5) * s, y: box.y + (7 - r + 0.5) * s }
}

/** a square highlighted by the user (right-click; Alt for blue), and its computed tint */
async function tintOf(page: Page, sq: string, mods: string[], color: string): Promise<string> {
  const c = await centre(page, sq)
  for (const m of mods) await page.keyboard.down(m)
  await page.mouse.click(c.x, c.y, { button: 'right' })
  for (const m of mods) await page.keyboard.up(m)
  const el = page.locator(`.board-wrap:visible cg-board square.mk-${color}`).first()
  await el.waitFor()
  return el.evaluate((e) => getComputedStyle(e).backgroundImage)
}

describe.skipIf(!ready)(`UX-2 B marks [${harnessBrowserName}]`, () => {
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

  it("item 3: the promotion picker's focused choice is ringed in two tones, --focus at the edge and --bg inside it", async () => {
    const page = await open('/?screen=review&fen=' + encodeURIComponent(PROMO_FEN))
    for (const sq of ['b7', 'b8']) {
      const c = await centre(page, sq)
      await page.mouse.click(c.x, c.y)
      await page.waitForTimeout(150)
    }
    await page.locator('.promo-scrim:visible').waitFor()
    await page.mouse.move(2, 900)
    const ring = await page.evaluate(() => {
      const a = document.activeElement as HTMLElement
      return { piece: a.dataset.piece, shadow: getComputedStyle(a).boxShadow }
    })
    expect(ring.piece).toBe('q')
    // --focus #8b8ff8 2 px, then --bg #101113 to 4 px (inside the first)
    expect(ring.shadow).toBe('rgb(139, 143, 248) 0px 0px 0px 2px inset, rgb(16, 17, 19) 0px 0px 0px 4px inset')
    await page.close()
  }, 30_000)

  it('item 4: the blue square is #1E40AF at 42 % on the Blue theme, #60A5FA on the others; red is unchanged (F11: read from marks.ts)', async () => {
    const blue = await open('/?screen=review&fen=' + encodeURIComponent(START), { theme: 'blue' })
    expect(await tintOf(blue, 'e5', ['Alt'], 'blue')).toBe('linear-gradient(rgba(30, 64, 175, 0.42), rgba(30, 64, 175, 0.42))')
    expect(await tintOf(blue, 'd5', [], 'red')).toBe('linear-gradient(rgba(248, 113, 113, 0.42), rgba(248, 113, 113, 0.42))')
    await blue.close()
    for (const theme of ['stone', 'slate', 'walnut']) {
      const page = await open('/?screen=review&fen=' + encodeURIComponent(START), { theme })
      expect(await tintOf(page, 'e5', ['Alt'], 'blue')).toBe('linear-gradient(rgba(96, 165, 250, 0.42), rgba(96, 165, 250, 0.42))')
      expect(await tintOf(page, 'd5', [], 'red')).toBe('linear-gradient(rgba(248, 113, 113, 0.42), rgba(248, 113, 113, 0.42))')
      await page.close()
    }
  }, 60_000)

  for (const viewport of [{ width: 1440, height: 940 }, { width: 1280, height: 720 }, { width: 1024, height: 640 }]) {
    it(`next pass: the rank coordinates end on the board's edge, each label where it was (${viewport.width}×${viewport.height})`, async () => {
      const page = await open('/?screen=review&fen=' + encodeURIComponent(START), { viewport })
      const m = await page.locator('.board-wrap:visible').first().evaluate((w) => {
        const board = w.querySelector('cg-board')!.getBoundingClientRect()
        const ranks = w.querySelector('coords.ranks')!.getBoundingClientRect()
        const labels = [...w.querySelectorAll('coords.ranks coord')].map((c) => {
          const r = document.createRange()
          r.selectNodeContents(c)
          return r.getBoundingClientRect().top - board.top
        })
        return { scrollH: w.scrollHeight, clientH: w.clientHeight, over: ranks.bottom - board.bottom, h: board.height, labels }
      })
      // nothing runs past the board's edge (before: the ranks' box 3 px past it, scrollHeight 3 over clientHeight); 1 px of
      // rounding is left to scrollHeight, an integer over fractional boxes
      expect(m.over).toBeLessThanOrEqual(0.5)
      expect(m.scrollH - m.clientH).toBeLessThanOrEqual(1)
      // rank 1 at the bottom (column-reverse): rank k's text starts 3 px below its eighth's top, as at top: 3px before
      const sq = m.h / 8
      const tops = [...m.labels].reverse()
      const first = tops[0]
      expect(first).toBeGreaterThanOrEqual(3)
      tops.forEach((t, k) => expect(Math.abs(t - first - k * sq)).toBeLessThan(1))
      await page.close()
    }, 30_000)
  }

  it("item 5: Practice's hint marks the piece to move in green and says so", async () => {
    const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await page.goto(base + '/?screen=coach')
    await page.getByRole('button', { name: 'Start practice' }).click()
    await page.locator('cg-board:visible').first().waitFor()
    await page.getByRole('button', { name: /^Hint/ }).click()
    await expect.poll(() => page.getByTestId('practice-hint').textContent()).toBe('Hint: the piece to move is marked in green.')
    await expect.poll(() => page.locator('cg-board square.mk-green').count()).toBe(1)
    await page.close()
  }, 30_000)
})
