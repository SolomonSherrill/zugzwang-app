/**
 * COST-3 C (EXPLANATIONS.md "COST-3"; owner, 2026-12-07: "go") and COST-6 E ("COST-6", Z9): the move's cost in Review,
 * over the fake sidecar with the texts the real core made for the fixtures' games (review/ui_fixtures/cost3_fixtures.json; fakeCost.ts).
 * A dev build: the card shows today's until the `move_cost` event, then a mistake's sentence after it, and the good-and-bad line under a
 * bad move (a mistake's too); a middlegame mistake with nothing to add is as today. A packaged build (`__BETA__` true, as
 * `vite build --mode beta`) shows the same (SHIP-2 C: every set is on in every build). Chromium by default, WebKit with ZUGZWANG_HARNESS_BROWSER=webkit.
 * Skipped without the private fixtures.
 */
import { existsSync, readFileSync } from 'node:fs'
import { createServer as netServer } from 'node:net'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { afterAll, beforeAll, describe, expect, it } from 'vitest'
import type { Browser, Page } from 'playwright'
import { harnessBrowser, harnessBrowserInstalled, harnessBrowserName } from '../../../harness/browser'
import { createServer, type ViteDevServer } from 'vite'
import { COST5 } from '../../../harness/fakeCost'

const here = dirname(fileURLToPath(import.meta.url))
const desktop = resolve(here, '..', '..', '..')
const fixtures = process.env.ZUGZWANG_UI_FIXTURES ?? resolve(desktop, '..', 'review', 'ui_fixtures')
const costFile = resolve(fixtures, 'cost3_fixtures.json')
const ready = harnessBrowserInstalled() && existsSync(resolve(fixtures, 'fixtures.json')) && existsSync(resolve(fixtures, 'board2_fixtures.json')) && existsSync(costFile)
type Texts = { sentence: string | null; line: string | null; label: string; phase: string }
const byGame: Record<string, Record<string, Texts>> = ready ? JSON.parse(readFileSync(costFile, 'utf8')).byGame : {}
/** the fixtures' moves: a mistake with the new sentence (and no line), a bad move's good-and-bad line, a middlegame mistake with nothing */
const MISTAKE = { game: 78, ply: 16 }
const LINE = { game: 4, ply: 33 }
const QUIET = { game: 336, ply: 22 }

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

async function open(base: string, b: Browser, at: { game: number; ply: number }, state = ''): Promise<Page> {
  const page = await b.newPage({ viewport: { width: 1440, height: 940 }, deviceScaleFactor: 1 })
  await page.goto(base + `/?screen=review&game=${at.game}&ply=${at.ply}${state ? '&state=' + state : ''}`)
  await page.locator('cg-board:visible').first().waitFor()
  await page.getByRole('tab', { name: 'Moves' }).click()
  await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur()) // UX-2 (16): a focused tab takes ← → now
  await page.locator('[data-testid="move-card"]').waitFor()
  return page
}
const text = async (page: Page, id: string) => ((await page.getByTestId(id).count()) ? (await page.getByTestId(id).innerText()).trim() : null)
const asked = (page: Page) =>
  page.evaluate(() => (window as unknown as { __harness: { requestLog: { method: string }[] } }).__harness.requestLog.filter((r) => r.method === 'move_cost').length)

for (const beta of [false, true]) {
  describe.skipIf(!ready)(`COST-3 C: the move's cost in a ${beta ? 'packaged' : 'dev'} build [${harnessBrowserName}]`, () => {
    let server: ViteDevServer | null = null
    let browser: Browser | null = null
    let base = ''
    beforeAll(async () => {
      const port = await freePort()
      server = await createServer({
        configFile: resolve(desktop, 'vite.harness.config.ts'),
        define: { __BETA__: JSON.stringify(beta) },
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

    it('a mistake in the opening: the new sentence after the card when it arrives (either build)', async () => {
      const want = byGame[MISTAKE.game][MISTAKE.ply]
      expect(want.sentence).toBeTruthy()
      expect(want.phase).toBe('opening')
      const today = await open(base, browser!, MISTAKE, 'nocost')
      await today.waitForTimeout(800)
      const before = await text(today, 'card-sentence')
      await today.close()
      const page = await open(base, browser!, MISTAKE)
      // pending: today's card first, then the event's texts (the stand-in waits 400 ms)
      expect(await text(page, 'card-sentence')).toBe(before)
      await page.waitForFunction((s) => document.querySelector('[data-testid="card-sentence"]')?.textContent?.includes(s), want.sentence!)
      expect(await text(page, 'card-sentence')).toBe(before ? `${before} ${want.sentence}` : want.sentence)
      expect(await asked(page)).toBe(1)
      await page.close()
    }, 30_000)

    it('a bad move: the good-and-bad line under it (either build)', async () => {
      const want = byGame[LINE.game][LINE.ply]
      expect(want.line).toMatch(/, but /)
      const page = await open(base, browser!, LINE)
      await page.getByTestId('card-effects').waitFor()
      expect(await text(page, 'card-effects')).toBe(want.line)
      await page.close()
    }, 30_000)

    it('COST-5: a middlegame mistake\'s sentence with its marks on the board, in either build (COST-6 E)', async () => {
      const page = await open(base, browser!, QUIET, 'cost5')
      const legend = () => page.locator('[data-testid="card-legend"] .lg').allTextContents().then((ls) => ls.map((l) => l.trim()))
      await page.waitForFunction((s) => document.querySelector('[data-testid="card-sentence"]')?.textContent?.includes(s), COST5.sentence)
      await page.waitForFunction(() => document.querySelectorAll('[data-testid="card-legend"] .lg').length >= 2)
      expect(await legend()).toEqual(expect.arrayContaining(['attacked squares', 'what changed']))
      // the card's box holds its sentence: nothing cut off
      expect(await page.getByTestId('card-sentence').evaluate((e) => e.scrollWidth > e.clientWidth || e.scrollHeight > e.clientHeight + 1)).toBe(false)
      if (process.env.COST5_SHOTS) await page.screenshot({ path: `${process.env.COST5_SHOTS}/review-m5${beta ? '-packaged' : ''}.png` })
      await page.close()
    }, 30_000)

    it('a middlegame mistake with nothing to add: the card as today\'s, in either build', async () => {
      expect(byGame[QUIET.game][QUIET.ply]).toMatchObject({ sentence: null, line: null, phase: 'middlegame' })
      const today = await open(base, browser!, QUIET, 'nocost')
      await today.waitForTimeout(800)
      const was = (await today.getByTestId('move-card').innerText()).trim()
      await today.close()
      const page = await open(base, browser!, QUIET)
      await page.waitForTimeout(800)
      expect((await page.getByTestId('move-card').innerText()).trim()).toBe(was)
      await page.close()
    }, 30_000)
  })
}
