/**
 * UX-2 B playgames (review/scratch/ux2/fixes-playgames.md): Play, Games and Puzzles, measured in the DOM at 1440 x 900 in the harness
 * browser over the fake sidecar: one name for one action (45: "Review the game", "Confirm the draw offer" against Stockfish and a
 * friend), one set of words for the two setups (46: "You play", "Level", "Start the game"), offline friends readable (47), Games' ↵
 * (48), Puzzles' and a friend game's layout-true skeletons (49, 50: the skeleton's boxes are the loaded screen's), Puzzles' move list
 * as Play's (51). Skipped when the browser or the private fixtures are not installed.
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
const puzzlesReady = ready && existsSync(resolve(fixtures, 'puzzles_fixtures.json'))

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

async function open(url: string, init?: string): Promise<Page> {
  const page = await browser!.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 })
  if (init) await page.addInitScript(init)
  await page.goto(base + url)
  return page
}
type Box = { x: number; y: number; w: number; h: number }
/** the first visible match's box, rounded */
const box = (page: Page, sel: string): Promise<Box | null> =>
  page.evaluate((s) => {
    const e = [...document.querySelectorAll(s)].find((x) => (x as HTMLElement).getBoundingClientRect().width > 0)
    if (!e) return null
    const r = e.getBoundingClientRect()
    return { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) }
  }, sel)
const boxes = (page: Page, sel: string): Promise<Box[]> =>
  page.evaluate((s) => [...document.querySelectorAll(s)].filter((x) => (x as HTMLElement).getBoundingClientRect().width > 0).map((e) => {
    const r = e.getBoundingClientRect()
    return { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) }
  }), sel)
const startStockfish = async (page: Page) => {
  await page.getByRole('button', { name: /^Start the game/ }).click()
  await page.locator('[data-testid="play-moves"]:visible').waitFor()
}
/** a move by two clicks on the board (White at the bottom) */
async function boardMove(page: Page, uci: string) {
  const b = (await page.locator('cg-board:visible').first().boundingBox())!
  const s = b.width / 8
  for (const sq of [uci.slice(0, 2), uci.slice(2, 4)]) {
    const f = sq.charCodeAt(0) - 97, r = Number(sq[1]) - 1
    await page.mouse.click(b.x + (f + 0.5) * s, b.y + (7 - r + 0.5) * s)
    await page.waitForTimeout(120)
  }
}

describe.skipIf(!ready)(`UX-2 B playgames [${harnessBrowserName}]`, () => {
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

  it('45: against Stockfish the draw button asks "Confirm the draw offer", and a game that ended away offers "Review the game"', async () => {
    const page = await open('/?screen=play&state=engine-mates')
    await startStockfish(page)
    await page.getByRole('button', { name: 'Offer a draw' }).click()
    expect(await page.locator('aside .two button').first().innerText()).toBe('Confirm the draw offer')
    // the scripted engine mates in reply to e4 after 1.2 s, while Home is on screen: the game over waits on Play
    await boardMove(page, 'e2e4')
    await page.locator('nav').getByText('Home', { exact: true }).first().click()
    await page.waitForTimeout(2200)
    await page.locator('nav').getByText('Play', { exact: true }).first().click()
    await page.locator('aside .result').waitFor()
    const names = await page.locator('aside button:visible').allInnerTexts()
    expect(names.map((n) => n.split('\n')[0])).toContain('Review the game')
    expect(names.join(' ')).not.toContain('Open review')
    await page.close()
  }, 60_000)

  it('45: against a friend the same words: "Confirm the draw offer", "Review the game"', async () => {
    const page = await open('/?screen=play&state=fgame')
    await page.locator('aside[aria-label="Game"]').waitFor()
    await page.getByRole('button', { name: 'Offer a draw' }).click()
    expect(await page.locator('aside[aria-label="Game"] .two button').first().innerText()).toBe('Confirm the draw offer')
    await page.close()
    const over = await open('/?screen=play&state=fgame-over')
    await over.getByRole('button', { name: 'Review the game' }).waitFor()
    await over.close()
  }, 60_000)

  it('46: Play\'s setup and Play from here say "You play", "Level" and "Start the game"', async () => {
    const page = await open('/?screen=play')
    const aside = page.locator('aside').filter({ has: page.getByRole('button', { name: /^Start the game/ }) })
    await aside.waitFor()
    await aside.getByRole('radiogroup', { name: 'You play' }).waitFor()
    expect(await aside.getByText('Play as', { exact: true }).count()).toBe(0)
    // the slider is labelled "Level" and its figure is the number "of 20" (not "Level 10 of 20" under "Level")
    expect(await page.locator('#lvl-l').innerText()).toBe('Level')
    expect((await page.getByTestId('level-value').innerText()).replace(/\s+/g, ' ')).toMatch(/^\d+ of 20$/)
    expect(await page.locator('#lvl').getAttribute('aria-valuetext')).toMatch(/^Level \d+ of 20$/)
    // Humanlike: the same "You play"; its own choice keeps "Strength" (A little stronger, Equal, a rating)
    await page.getByRole('radio', { name: 'Humanlike' }).click()
    await aside.getByRole('radiogroup', { name: 'You play' }).waitFor()
    // a friend: the challenge form's colour says "You play" too
    await page.getByRole('radio', { name: 'A friend' }).click()
    await page.getByRole('radiogroup', { name: 'You play' }).first().waitFor()
    await page.close()
    const review = await open('/?screen=review&game=main&ply=8')
    await review.getByRole('button', { name: 'Play from here' }).first().click()
    const pop = review.getByTestId('play-from-here')
    await pop.waitFor()
    const text = (await pop.innerText()).replace(/\s+/g, ' ')
    expect(text).toContain('You play')
    expect(text).toContain('Level')
    await pop.getByRole('button', { name: 'Start the game' }).waitFor()
    await review.close()
  }, 60_000)

  it('47: an offline friend reads in --text-3, keeps its grey dot and takes no hover or click', async () => {
    const page = await open('/?screen=play')
    await page.getByRole('radio', { name: 'A friend' }).click()
    const off = page.locator('.fr.off').first()
    await off.waitFor()
    const st = await off.evaluate((e) => {
      const css = getComputedStyle(document.documentElement)
      const probe = document.createElement('span')
      probe.style.color = css.getPropertyValue('--text-3')
      document.body.append(probe)
      const text3 = getComputedStyle(probe).color
      probe.style.color = css.getPropertyValue('--disabled')
      const disabled = getComputedStyle(probe).color
      probe.remove()
      return {
        text3, disabled, tag: e.tagName, cursor: getComputedStyle(e).cursor,
        handle: getComputedStyle(e.querySelector('.h')!).color, seen: getComputedStyle(e.querySelector('.r')!).color,
        dot: getComputedStyle(e.querySelector('.dot')!).backgroundColor,
      }
    })
    expect(st.handle).toBe(st.text3)
    expect(st.seen).toBe(st.text3)
    expect(st.handle).not.toBe(st.disabled)
    expect(st.dot).toBe(st.disabled)
    expect(st.tag).toBe('DIV')
    expect(st.cursor).not.toBe('pointer')
    await page.close()
  }, 60_000)

  it('48: Games\' key hint writes ↵ for open the review', async () => {
    const page = await open('/?screen=games')
    const hints = page.locator('.hints')
    await hints.waitFor()
    const t = (await hints.innerText()).replace(/\s+/g, ' ')
    expect(t).toContain('↵ open the review')
    expect(t).not.toContain('Enter')
    await page.close()
  }, 60_000)

  it.skipIf(!puzzlesReady)('49: Puzzles opens on its own layout, empty: the skeleton\'s stats row and cards are the loaded hub\'s boxes', async () => {
    const page = await open('/?screen=puzzles&latency=2500')
    await page.getByTestId('puzzles-skeleton').waitFor()
    // the sentence stays, for screen readers only; the old box is gone
    expect(await page.getByRole('status').filter({ hasText: 'Opening the puzzle database…' }).count()).toBe(1)
    expect(await page.locator('[data-testid="puzzles-skeleton"] .ph').count()).toBeGreaterThan(0)
    for (const name of [/^Start rated/, 'Start rush', 'Start survival']) expect(await page.getByRole('button', { name }).isDisabled()).toBe(true)
    const sk = { stats: await box(page, '[data-testid="puzzles-skeleton"]'), cells: await boxes(page, '[data-testid="puzzles-skeleton"] .cell'), cards: await boxes(page, '[data-testid="puzzle-cards"] .card') }
    await page.locator('dl.stats:not([data-testid])').waitFor({ timeout: 15000 })
    const loaded = { stats: await box(page, 'dl.stats'), cells: await boxes(page, 'dl.stats .cell'), cards: await boxes(page, '[data-testid="puzzle-cards"] .card') }
    expect(sk).toEqual(loaded)
    expect(await page.getByRole('button', { name: 'Start rush' }).isDisabled()).toBe(false)
    // the next open draws as many cells as this one did
    expect(await page.evaluate(() => localStorage.getItem('zugzwang-puzzles-stats-cells'))).toBe(String(loaded.cells.length))
    await page.close()
    const four = await open('/?screen=puzzles&latency=2500', "localStorage.setItem('zugzwang-puzzles-stats-cells', '4')")
    await four.getByTestId('puzzles-skeleton').waitFor()
    expect(await four.locator('[data-testid="puzzles-skeleton"] .cell').count()).toBe(4)
    await four.close()
  }, 60_000)

  it('50: a friend game opens on the header, an empty board and the panel\'s frame, in the loaded game\'s boxes', async () => {
    const page = await open('/?screen=play&state=fgame&latency=2000')
    const sk = page.getByTestId('friend-game-loading')
    await sk.waitFor({ timeout: 15000 })
    expect(await page.getByRole('status').filter({ hasText: 'Opening the game…' }).count()).toBe(1)
    expect((await sk.locator('header').innerText()).replace(/\s+/g, ' ')).toContain('maxk')
    expect(await sk.locator('cg-board piece').count()).toBe(0)
    expect(await sk.getByRole('button', { name: 'Offer a draw' }).isDisabled()).toBe(true)
    const SEL = { header: '.play > header', board: '.board-col .board', aside: 'aside[aria-label="Game"]', opening: 'aside[aria-label="Game"] .opening', foot: 'aside[aria-label="Game"] .foot' }
    const at = async () => Object.fromEntries(await Promise.all(Object.entries(SEL).map(async ([k, s]) => [k, await box(page, s)])))
    const before = await at()
    await page.locator('[data-testid="friend-game-loading"]').waitFor({ state: 'detached', timeout: 15000 })
    await page.locator('aside[aria-label="Game"] .foot button:not([disabled])').first().waitFor()
    expect(before).toEqual(await at())
    await page.close()
  }, 60_000)

  it.skipIf(!puzzlesReady)('51: a puzzle\'s move list has Play\'s rows: 34 px, 15 px moves, a hairline, the number column 40 px', async () => {
    const row = (page: Page, sel: string) =>
      page.locator(sel).first().evaluate((e) => {
        const cs = getComputedStyle(e)
        return { h: Math.round(e.getBoundingClientRect().height), cols: cs.gridTemplateColumns.split(' ')[0], border: cs.borderBottomWidth + ' ' + cs.borderBottomStyle + ' ' + cs.borderBottomColor, font: getComputedStyle(e.querySelector('.cell')!).fontSize }
      })
    const play = await open('/?screen=play&state=fgame')
    await play.locator('[data-testid="play-moves"] .mrow').first().waitFor()
    const p = await row(play, '[data-testid="play-moves"] .mrow')
    await play.close()
    const page = await open('/?screen=puzzles')
    await page.getByRole('button', { name: /^Start rated/ }).click()
    await page.locator('.list .mrow').first().waitFor({ timeout: 15000 })
    const z = await row(page, '.list .mrow')
    expect(z).toEqual(p)
    expect(z.h).toBe(34)
    expect(z.font).toBe('15px')
    await page.close()
  }, 60_000)
})
