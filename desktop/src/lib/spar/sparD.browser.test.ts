/**
 * COACH-3 D: Spar in the harness (?spar=, sparHarness.ts; the model's state ?maia=, maiaHarness.ts). The card on the Coach
 * page (C3Coach: its rows, the strength line, the first game's download line, "Your Spar games"), a game against the coach
 * on Play (C3Over: "Coach / Spar 5+0", the strips, no hints, the sidebar on Coach, the draw declined in its words, the end
 * with its moments, the strength line, Open the report and Play again), the first game's download (its progress, a
 * cancel, a failure, a Mac that cannot run it: Stockfish then, saying why), "Spar on it", the report's "Set up by the
 * coach"; DOM checks (nothing outside its box or scrolling sideways) at 1440 x 940 and 1280 x 720. Chromium by default,
 * WebKit with ZUGZWANG_HARNESS_BROWSER=webkit.
 */
import { existsSync } from 'node:fs'
import { createServer as netServer } from 'node:net'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { afterAll, beforeAll, describe, expect, it } from 'vitest'
import type { Browser, Locator, Page } from 'playwright'
import { harnessBrowser, harnessBrowserInstalled, harnessBrowserName } from '../../../harness/browser'
import { createServer, type ViteDevServer } from 'vite'
import { NO_SPAR_GAMES, SPAR_SAVED } from './sparModel'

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

async function coach(query: string, size = BIG): Promise<Page> {
  const page = await browser!.newPage({ viewport: size })
  await page.goto(base + '/?screen=coach&' + query)
  await page.getByTestId('spar').waitFor()
  await page.getByTestId('spar-strength').filter({ hasText: '≈' }).waitFor()
  return page
}
const card = (page: Page) => page.getByTestId('spar')
const aside = (page: Page) => page.locator('aside[aria-label="Game"]')

/** Start a game from the card: Random draws black in the harness, so the coach (white) is the top strip. */
async function startFromCard(page: Page): Promise<void> {
  await card(page).getByRole('button', { name: /^Start a game/ }).click()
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
async function resign(page: Page): Promise<void> {
  await aside(page).getByRole('button', { name: 'Resign' }).click()
  await aside(page).getByRole('button', { name: 'Confirm resign' }).click()
  await aside(page).getByTestId('spar-end').waitFor()
}

/** Boxes outside their container, or sideways scrolling, inside `root` (the DOM checks the run's rules ask for). */
async function layoutFaults(root: Locator): Promise<string[]> {
  return root.evaluate((el) => {
    const out: string[] = []
    const box = el.getBoundingClientRect()
    if (box.right > window.innerWidth + 0.5) out.push(`root past the viewport by ${(box.right - window.innerWidth).toFixed(1)}px`)
    for (const n of Array.from(el.querySelectorAll<HTMLElement>('*'))) {
      const r = n.getBoundingClientRect()
      if (!r.width || !r.height) continue
      const cs = getComputedStyle(n)
      if (n.scrollWidth > n.clientWidth + 1 && cs.overflowX !== 'hidden' && cs.textOverflow !== 'ellipsis' && n.clientWidth > 0 && cs.display !== 'inline')
        out.push(`${n.tagName.toLowerCase()}.${n.className} scrolls sideways (${n.scrollWidth} > ${n.clientWidth})`)
      if (r.left < box.left - 0.5 || r.right > box.right + 0.5)
        out.push(`${n.tagName.toLowerCase()}.${n.className} outside its box (${r.left.toFixed(1)}..${r.right.toFixed(1)} of ${box.left.toFixed(1)}..${box.right.toFixed(1)})`)
    }
    return out
  })
}

describe.skipIf(!ready)(`COACH-3 D, Spar [${harnessBrowserName}]`, () => {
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

  it('draws the card as C3Coach: its rows, where the strength starts, the first game download, no games yet', async () => {
    const page = await coach('maia=none')
    expect(await card(page).locator('#spar-h').textContent()).toBe('Spar')
    expect(await card(page).getByText('Play the coach').count()).toBe(1)
    expect(await card(page).locator('.lbl').allTextContents()).toEqual(['Aim at', 'Time', 'Colour', 'Strength'])
    expect(await card(page).getByRole('radiogroup', { name: 'Aim at' }).getByRole('radio').allTextContents()).toEqual([
      'All your weak spots', 'Knight forks', 'Back-rank mates', 'Your discovered attacks',
    ])
    expect(await card(page).getByRole('radiogroup', { name: 'Time' }).getByRole('radio').allTextContents()).toEqual(['3+2', '5+0', '10+0', '15+10'])
    expect(await card(page).getByRole('radiogroup', { name: 'Colour' }).getByRole('radio').allTextContents()).toEqual(['White', 'Random', 'Black'])
    expect(await card(page).getByRole('radiogroup', { name: 'Strength' }).getByRole('radio').allTextContents()).toEqual(['A little stronger', 'Equal'])
    expect(await card(page).getByTestId('spar-strength').textContent()).toBe('Starts at ≈1200 (your Chess.com blitz is 1034) and adjusts to your results.')
    await card(page).getByRole('radio', { name: 'Equal' }).click()
    expect(await card(page).getByTestId('spar-strength').textContent()).toBe('Starts at ≈1100 (your Chess.com blitz is 1034) and adjusts to your results.')
    expect(await card(page).getByText('The first game downloads the humanlike model (91 MB, once).').count()).toBe(1)
    expect(await page.getByTestId('spar-games').locator('.none').textContent()).toBe(NO_SPAR_GAMES)
    expect(await page.getByRole('button', { name: 'Spar on it' }).count()).toBe(3)
    await page.close()
  }, 60_000)

  it('lists the Spar games played, each opening its report', async () => {
    const page = await coach('maia=installed&spar=games')
    const rows = page.getByTestId('spar-games').locator('li')
    expect(await rows.count()).toBe(4)
    expect(await rows.first().locator('span').allTextContents()).toEqual(['30 Nov', 'Won', '≈1200', '2 of 3 caught'])
    expect(await card(page).getByTestId('spar-strength').textContent()).toBe('Starts at ≈1200 (your Chess.com blitz is 1034) and adjusts to your results.')
    await page.close()
  }, 60_000)

  it('plays the coach on Play: the breadcrumb, the strips, no hints, Coach marked, the draw declined, the end as C3Over', async () => {
    const page = await coach('maia=installed')
    await startFromCard(page)
    await inGame(page)
    expect(await page.locator('header .crumb').textContent()).toMatch(/^\s*Coach\s*\/\s*Spar\s*5\+0\s*$/)
    const names = await page.locator('.strip .name').allTextContents()
    expect(names[0]).toBe('Coach ≈1200')
    expect(names[1]).toMatch(/[^(]1034$/)   // C3Over, C3Play: muted, no brackets (F's visual check)
    expect(await page.getByRole('button', { name: /Show threat/ }).count()).toBe(0)
    expect(await page.locator('nav [aria-current="page"]').textContent()).toMatch(/Coach/)
    expect(await aside(page).locator('.osub').textContent()).toMatch(/Spar, aiming at all your weak spots$/)
    await yourMove(page)
    await aside(page).getByRole('button', { name: 'Offer a draw' }).click()
    await aside(page).getByRole('button', { name: 'Confirm the draw offer' }).click()
    await expect.poll(() => aside(page).locator('.note.declined').textContent()).toBe('The coach declined the draw.')
    await resign(page)
    expect(await aside(page).locator('.sum').textContent()).toBe('The coach set up 3 moments. You caught 2.')
    const rows = aside(page).locator('.sparbox li')
    expect(await rows.count()).toBe(3)
    expect(await rows.nth(0).locator('span').allTextContents()).toEqual(['Move 16', 'a loose knight on g5', 'caught'])
    expect(await rows.nth(1).locator('span').allTextContents()).toEqual(['Move 23', 'a mate-in-one threat', 'missed, now in Practice'])
    expect(await aside(page).getByTestId('spar-strength-line').textContent()).toBe('The coach stays ≈1200: it moves after a few games.')
    expect(await aside(page).getByRole('button', { name: /Open the report/ }).count()).toBe(1)
    expect(await aside(page).getByRole('button', { name: 'Play again' }).count()).toBe(1)
    expect(await aside(page).getByText(SPAR_SAVED).count()).toBe(1)
    // the end stays on Play (no review opened by itself)
    expect(await page.getByTestId('spar-end').isVisible()).toBe(true)
    expect(await layoutFaults(aside(page))).toEqual([])
    // Play again: another game, the same settings
    await aside(page).getByRole('button', { name: 'Play again' }).click()
    await inGame(page)
    expect(await page.locator('.strip .name').first().textContent()).toBe('Coach ≈1200')
    await page.close()
  }, 60_000)

  it('downloads the model for the first game, its progress shown, then Maia plays', async () => {
    const page = await coach('maia=none')
    await startFromCard(page)
    const prep = page.getByTestId('spar-preparing')
    await prep.waitFor()
    await expect.poll(() => prep.locator('.s, p').first().textContent()).toMatch(/Downloading the humanlike model/)
    await inGame(page)
    expect(await page.getByTestId('spar-fallback').count()).toBe(0)
    await page.close()
  }, 60_000)

  for (const [mode, words] of [
    ['cancel', 'The humanlike model was not downloaded (the download was cancelled).'],
    ['fail', 'The humanlike model could not be downloaded: HTTP 503'],
    ['unavailable', 'The humanlike model needs macOS 14 or later on a Mac with Apple silicon.'],
  ] as const) {
    it(`plays Stockfish, saying why, when the model cannot be had (${mode})`, async () => {
      const page = await coach('maia=' + (mode === 'cancel' ? 'none' : mode))
      await startFromCard(page)
      if (mode === 'cancel') {
        await page.getByTestId('spar-preparing').getByRole('button', { name: 'Cancel the download' }).click()
      }
      await inGame(page)
      const line = await page.getByTestId('spar-fallback').textContent()
      expect(line).toBe(`Stockfish plays this game in the humanlike model's place, at the same strength. ${words}`)
      await page.close()
    }, 60_000)
  }

  it('"Spar on it" opens the card with that Focus item chosen; Start a game plays it', async () => {
    const page = await coach('maia=installed')
    await page.getByRole('button', { name: 'Spar on it' }).nth(1).click()
    expect(await card(page).getByRole('radio', { checked: true }).first().textContent()).toBe('Back-rank mates')
    expect(await page.evaluate(() => document.activeElement?.textContent?.trim().startsWith('Start a game'))).toBe(true)
    expect(await page.locator('aside[aria-label="Game"]').count()).toBe(0)
    await page.keyboard.press('Enter')
    await inGame(page)
    expect(await aside(page).locator('.osub').textContent()).toMatch(/Spar, aiming at back-rank mates against you$/)
    const sent = (await page.evaluate(() =>
      (window as unknown as { __harness: { requestLog: { method: string; params: Record<string, unknown> }[] } }).__harness.requestLog.filter((r) => r.method === 'spar_new_game'),
    )) as { params: Record<string, unknown> }[]
    expect(sent.at(-1)?.params.aim).toBe('threat:backRankMate')
    await page.close()
  }, 60_000)

  it("marks what the coach set up in the game's report", async () => {
    const page = await browser!.newPage({ viewport: BIG })
    await page.goto(base + '/?screen=review&game=main&spar=report')
    const sec = page.getByTestId('report-spar')
    await sec.waitFor({ timeout: 20_000 })
    expect(await sec.locator('h2').textContent()).toBe('Set up by the coach')
    expect(await sec.locator('.say').textContent()).toBe('The coach set up 2 moments. You caught 1.')
    expect(await sec.getByTestId('report-spar-moment').count()).toBe(2)
    expect(await page.getByTestId('set-up-by-coach').count()).toBe(2)
    await page.close()
  }, 60_000)

  for (const size of [BIG, SMALL]) {
    it(`keeps the card and the games inside their boxes at ${size.width} x ${size.height}`, async () => {
      const page = await coach('maia=none&spar=games', size)
      expect(await layoutFaults(card(page))).toEqual([])
      expect(await layoutFaults(page.getByTestId('spar-games'))).toEqual([])
      await page.close()
    }, 60_000)
  }
})
