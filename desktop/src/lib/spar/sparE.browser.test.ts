/**
 * COACH-3 E: Humanlike in Play, in the harness (?spar=, sparHarness.ts; ?maia=, maiaHarness.ts). The panel (C3Play: Opponent
 * Stockfish / Humanlike and its sentence, You play White / Random / Black, Strength A little stronger / Equal / Set a rating
 * with Maia's setting, where it starts, the first game's download line), a game (Play / Humanlike ≈1200, the strips with his
 * rating, Show threat kept, the draw declined in its words, Review opening at the end), Set a rating's strip, his rating
 * beside his name against Stockfish too, Insights' toggle; DOM checks on the panel at 1440 x 940 and 1280 x 720.
 * Chromium by default, WebKit with ZUGZWANG_HARNESS_BROWSER=webkit.
 */
import { existsSync } from 'node:fs'
import { createServer as netServer } from 'node:net'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { afterAll, beforeAll, describe, expect, it } from 'vitest'
import type { Browser, Locator, Page } from 'playwright'
import { harnessBrowser, harnessBrowserInstalled, harnessBrowserName } from '../../../harness/browser'
import { createServer, type ViteDevServer } from 'vite'
import { HUMANLIKE_SENTENCE } from './sparModel'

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
const BIG = { width: 1440, height: 940 }
const SMALL = { width: 1280, height: 720 }

const panel = (page: Page) => page.locator('aside[aria-label="New game"]')
const aside = (page: Page) => page.locator('aside[aria-label="Game"]')
async function play(query: string, size = BIG): Promise<Page> {
  const page = await browser!.newPage({ viewport: size })
  await page.goto(base + '/?screen=play&' + query)
  await panel(page).getByRole('radiogroup', { name: 'Opponent' }).waitFor()
  return page
}
async function humanlike(page: Page): Promise<void> {
  await panel(page).getByRole('radio', { name: 'Humanlike' }).click()
  await panel(page).getByTestId('humanlike-strength').filter({ hasText: /≈|Maia/ }).waitFor()
}
async function inGame(page: Page): Promise<void> {
  await aside(page).getByRole('button', { name: 'Resign' }).waitFor({ timeout: 15_000 })
}

/** CHECK-1 E: a declined draw's note is "shown until the next move" (PlayView), and Random draws black in the harness, so the
 * bot's opening move, 250 ms after the start, clears it. Under load that move landed after the note (gates b9306a5daca6,
 * ba113c3e3520, 89a36f40366a: the poll never saw the note). The draw is offered on the user's own move, nothing pending. */
async function yourMove(page: Page): Promise<void> {
  await page.waitForFunction(
    () => {
      const black = !!document.querySelector('.cg-wrap.orientation-black')
      const n = document.querySelectorAll('[data-testid="play-moves"] button.cell').length
      return n % 2 === (black ? 1 : 0)
    },
    undefined,
    { timeout: 15_000 },
  )
}

async function layoutFaults(root: Locator): Promise<string[]> {
  return root.evaluate((el) => {
    const out: string[] = []
    const box = el.getBoundingClientRect()
    if (box.right > window.innerWidth + 0.5) out.push(`root past the viewport by ${(box.right - window.innerWidth).toFixed(1)}px`)
    for (const n of Array.from(el.querySelectorAll<HTMLElement>('*'))) {
      const r = n.getBoundingClientRect()
      if (!r.width || !r.height) continue
      const cs = getComputedStyle(n)
      if (n.scrollWidth > n.clientWidth + 1 && cs.overflowX !== 'hidden' && cs.overflowY !== 'auto' && cs.textOverflow !== 'ellipsis' && n.clientWidth > 0 && cs.display !== 'inline')
        out.push(`${n.tagName.toLowerCase()}.${n.className} scrolls sideways (${n.scrollWidth} > ${n.clientWidth})`)
      if (r.left < box.left - 0.5 || r.right > box.right + 0.5)
        out.push(`${n.tagName.toLowerCase()}.${n.className} outside its box (${r.left.toFixed(1)}..${r.right.toFixed(1)} of ${box.left.toFixed(1)}..${box.right.toFixed(1)})`)
    }
    return out
  })
}

describe.skipIf(!ready)(`COACH-3 E, Humanlike in Play [${harnessBrowserName}]`, () => {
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

  it('draws the Humanlike panel as C3Play', async () => {
    const page = await play('maia=none')
    expect(await panel(page).getByRole('radiogroup', { name: 'Opponent' }).getByRole('radio').allTextContents()).toEqual(['Stockfish', 'Humanlike', 'A friend'])   // the harness is signed in to Friends
    expect(await panel(page).locator('h2').textContent()).toBe('New game against Stockfish')
    await humanlike(page)
    expect(await panel(page).locator('h2').textContent()).toBe('New game against Humanlike')
    expect(await panel(page).getByTestId('humanlike-sentence').textContent()).toBe(HUMANLIKE_SENTENCE)
    expect((await panel(page).getByRole('radiogroup', { name: 'You play' }).getByRole('radio').allTextContents()).map((s) => s.trim())).toEqual(['White', 'Random', 'Black'])
    expect(await panel(page).getByRole('radiogroup', { name: 'Strength' }).getByRole('radio').allTextContents()).toEqual(['A little stronger', 'Equal', 'Set a rating'])
    expect(await panel(page).getByTestId('humanlike-strength').textContent()).toBe('≈1200 to start (your Chess.com blitz is 1034); it adjusts to your results.')
    await panel(page).getByRole('radio', { name: 'Equal' }).click()
    expect(await panel(page).getByTestId('humanlike-strength').textContent()).toBe('≈1100 to start (your Chess.com blitz is 1034); it adjusts to your results.')
    expect(await panel(page).locator('.saved').textContent()).toBe('The first game downloads the humanlike model (91 MB, once).')
    // C3Play: the strips before the game, Humanlike's and his rating
    const names = await page.locator('.strip .name').allTextContents()
    expect(names[0]).toBe('Humanlike ≈1100')
    expect(names[1]).toMatch(/[^(]1034$/)   // C3Over, C3Play: muted, no brackets (F's visual check)
    await panel(page).getByRole('radio', { name: 'Set a rating' }).click()
    expect(await page.locator('.strip .name').first().textContent()).toBe('Humanlike · Maia 1800')
    await panel(page).getByRole('radio', { name: 'A little stronger' }).click()
    expect(await panel(page).locator('.slider').count()).toBe(0)
    await page.close()
  }, 60_000)

  it('plays Humanlike: its strips, Show threat kept, the draw declined, Review at the end', async () => {
    const page = await play('maia=installed')
    await humanlike(page)
    await panel(page).getByRole('button', { name: /^Start the game/ }).click()
    await inGame(page)
    expect(await page.locator('header .crumb').textContent()).toMatch(/^\s*Play\s*\/\s*Humanlike ≈1200\s*10\+0\s*$/)
    const names = await page.locator('.strip .name').allTextContents()
    expect(names[0]).toBe('Humanlike ≈1200')
    expect(names[1]).toMatch(/[^(]1034$/)   // C3Over, C3Play: muted, no brackets (F's visual check)
    expect(await page.getByRole('button', { name: /Show threat/ }).count()).toBe(1)
    expect(await page.locator('nav [aria-current="page"]').textContent()).toMatch(/Play/)
    await yourMove(page)
    await aside(page).getByRole('button', { name: 'Offer a draw' }).click()
    await aside(page).getByRole('button', { name: 'Confirm the draw offer' }).click()
    await expect.poll(() => aside(page).locator('.note.declined').textContent()).toBe('Humanlike declined the draw.')
    await aside(page).getByRole('button', { name: 'Resign' }).click()
    await aside(page).getByRole('button', { name: 'Confirm resign' }).click()
    await page.getByRole('tablist', { name: 'Panel' }).waitFor({ timeout: 15_000 })
    await page.close()
  }, 60_000)

  it("plays at a set rating, Maia's setting, and says so in the strip", async () => {
    const page = await play('maia=installed')
    await humanlike(page)
    await panel(page).getByRole('radio', { name: 'Set a rating' }).click()
    const slider = panel(page).getByLabel("Maia's setting")
    await slider.waitFor()
    expect(await slider.inputValue()).toBe('1800')
    await slider.fill('2100')
    await panel(page).getByRole('button', { name: /^Start the game/ }).click()
    await inGame(page)
    expect(await page.locator('.strip .name').first().textContent()).toBe('Humanlike · Maia 2100')
    const sent = (await page.evaluate(() =>
      (window as unknown as { __harness: { requestLog: { method: string; params: Record<string, unknown> }[] } }).__harness.requestLog.filter((r) => r.method === 'spar_new_game'),
    )) as { params: Record<string, unknown> }[]
    expect(sent.at(-1)?.params).toMatchObject({ opponent: 'humanlike', option: 'rating', rating: 2100 })
    await page.close()
  }, 60_000)

  it('shows his rating beside his name against Stockfish too', async () => {
    const page = await play('maia=installed')
    await panel(page).getByRole('button', { name: /^Start the game/ }).click()
    await inGame(page)
    await expect.poll(async () => (await page.locator('.strip .name').allTextContents()).find((s) => s.includes('(1034)')) ?? null).not.toBeNull()
    expect((await page.locator('.strip .name').allTextContents()).some((s) => s.startsWith('Stockfish'))).toBe(true)
    await page.close()
  }, 60_000)

  it('says on the panel that Stockfish plays where the model cannot run (macOS 13 on Apple silicon)', async () => {
    const page = await play('maia=unavailable')
    await humanlike(page)
    expect(await panel(page).getByTestId('humanlike-fallback').textContent()).toBe(
      "Stockfish plays this game in the humanlike model's place, at the same strength. The humanlike model needs macOS 14 or later on a Mac with Apple silicon.",
    )
    await page.close()
  }, 60_000)

  it("labels Insights' toggle for every game played here", async () => {
    const page = await browser!.newPage({ viewport: BIG })
    await page.goto(base + '/?screen=insights')
    const toggle = page.locator('label.toggle')
    await toggle.waitFor()
    expect((await toggle.textContent())?.trim()).toBe('Games played here')
    await page.close()
  }, 60_000)

  for (const size of [BIG, SMALL]) {
    it(`keeps the Humanlike panel inside its box at ${size.width} x ${size.height}`, async () => {
      const page = await play('maia=none', size)
      await humanlike(page)
      expect(await layoutFaults(panel(page))).toEqual([])
      await panel(page).getByRole('radio', { name: 'Set a rating' }).click()
      expect(await layoutFaults(panel(page))).toEqual([])
      await page.close()
    }, 60_000)
  }
})
