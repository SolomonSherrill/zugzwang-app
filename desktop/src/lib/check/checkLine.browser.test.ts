/**
 * CHECK-1 B6: Check my line in the browser harness (the real App over the fake sidecar). Review on the boards' game (CK:
 * review/ui_fixtures/check1_fixtures.json, its meta keys the case by platform game id and ply; its responses hold the real
 * checker's verdicts for the boards' lines, recorded by record_check1_results.py): the question's rules (one move does
 * not ask, two do; "Not now" for this line only, a new line asks again; a card's line does not count), L, R and Esc, a
 * typed move, the result (CK1), and Analysis hiding its engine output while the card is open and showing it after.
 * Chromium by default, WebKit with ZUGZWANG_HARNESS_BROWSER=webkit. Skipped without the private fixtures.
 */
import { existsSync, readFileSync } from 'node:fs'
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
const fxFile = resolve(fixtures, 'check1_fixtures.json')
const ready = harnessBrowserInstalled() && existsSync(resolve(fixtures, 'fixtures.json')) && existsSync(fxFile)
type Case = { name: string; ply: number; gameId: number }
const ck: Case | null = ready ? (JSON.parse(readFileSync(fxFile, 'utf8')).meta.cases as Case[]).find((c) => c.name === 'CK') ?? null : null
// the position after CK's ply (5... to play), a FEN, no game id
const CK_FEN = 'rnb1kbnr/pppp1ppp/8/8/3PP2q/5Np1/PPP4P/RNBQKB1R b KQkq - 1 5'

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

async function openReview(viewport = { width: 1440, height: 940 }): Promise<Page> {
  const page = await browser!.newPage({ viewport })
  await page.goto(base + `/?screen=review&game=${ck!.gameId}&ply=${ck!.ply}`)
  await page.locator('cg-board:visible').first().waitFor()
  await page.waitForFunction(() => /\d+ of \d+/.test(document.querySelector('.nav .where')?.textContent ?? ''))
  await page.getByRole('tab', { name: 'Moves' }).click()
  await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur()) // UX-2 (16): a focused tab takes ← → now
  // ?ply=N shows the game after its move N+1 (the case's move, 5... Qxe4+): one back is the position before it
  await page.keyboard.press('ArrowLeft')
  await page.waitForFunction(() => / 9 of \d+/.test(document.querySelector('.nav .where')?.textContent ?? ''))
  await page.waitForTimeout(200)
  return page
}

async function openAnalysis(viewport = { width: 1440, height: 940 }): Promise<Page> {
  const page = await browser!.newPage({ viewport })
  await page.goto(base + `/?screen=review&fen=${encodeURIComponent(CK_FEN)}`)
  await page.locator('cg-board:visible').first().waitFor()
  await page.waitForTimeout(300)
  return page
}

/** Click a move on the board (from, then to), as a player would. */
async function move(page: Page, uci: string) {
  const board = (await page.locator('cg-board:visible').first().boundingBox())!
  const black = await page.locator('.cg-wrap:visible').first().evaluate((e) => e.classList.contains('orientation-black'))
  const s = board.width / 8
  const at = (sq: string) => {
    const f = sq.charCodeAt(0) - 97
    const r = Number(sq[1]) - 1
    return { x: board.x + (black ? 7 - f + 0.5 : f + 0.5) * s, y: board.y + (black ? r + 0.5 : 7 - r + 0.5) * s }
  }
  const a = at(uci.slice(0, 2))
  const b = at(uci.slice(2, 4))
  await page.mouse.click(a.x, a.y)
  await page.waitForTimeout(40)
  await page.mouse.click(b.x, b.y)
  await page.waitForTimeout(150)
}

const ask = (p: Page) => p.getByTestId('check-ask')
const card = (p: Page) => p.getByTestId('check-card')
const chips = async (p: Page) => (await p.locator('[data-testid="check-line"] .chip').allTextContents()).map((s) => s.trim())

describe.skipIf(!ready)(`CHECK-1 B6: Check my line [${harnessBrowserName}]`, () => {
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

  it('one move does not ask; the second does; "Not now" is for this line only; a new line asks again', async () => {
    const page = await openReview()
    await move(page, 'g3g2')
    expect(await ask(page).count()).toBe(0)
    await move(page, 'f3h4')
    await ask(page).waitFor({ timeout: 5000 })
    expect(await page.getByTestId('check-ask-line').textContent()).toBe('5... g2+ 6. Nxh4')
    // the move card is not shown while it asks (the ask is in its place)
    expect(await page.locator('[data-testid="move-card"]').count()).toBe(0)
    await page.getByRole('button', { name: 'Not now' }).click()
    expect(await ask(page).count()).toBe(0)
    // back to the game's move, then a new line
    await page.keyboard.press('Escape')
    await page.waitForTimeout(200)
    await move(page, 'f8b4')
    await move(page, 'c2c3')
    await ask(page).waitFor({ timeout: 5000 })
    expect(await page.getByTestId('check-ask-line').textContent()).toBe('5... Bb4+ 6. c3')
    await page.close()
  }, 40_000)

  it('L opens the card with the line; a typed move joins it; an illegal one is said; the verdict is the checker\'s (CK1)', async () => {
    const page = await openReview()
    await move(page, 'g3g2')
    await move(page, 'f3h4')
    await ask(page).waitFor({ timeout: 5000 })
    await page.keyboard.press('l')
    await card(page).waitFor()
    expect(await chips(page)).toEqual(['g2+', 'Nxh4'])
    const typed = page.getByTestId('check-typed')
    await typed.fill('Qd8')
    await typed.press('Enter')
    expect(await page.getByTestId('check-typed-error').textContent()).toBe('Qd8 is not a legal move here.')
    await typed.fill('gxf1=Q')
    await typed.press('Enter')
    await page.waitForFunction(() => document.querySelectorAll('[data-testid="check-line"] .chip').length === 3)
    expect(await chips(page)).toEqual(['g2+', 'Nxh4', 'gxf1=Q+'])
    await page.getByTestId('check-note').fill('I thought the queen comes with check')
    await page.getByRole('button', { name: 'Win material' }).click()
    const result = page.getByTestId('check-result')
    await result.waitFor({ timeout: 5000 })
    expect(await result.locator('.vt').textContent()).toBe('Your line breaks at 6... gxf1=Q+')
    // the attacked square is drawn plain red: the move's quality tint stays off while the verdict's marks are drawn (as
    // under a card's), so it never mixes into another colour (round 4's visual checks: "tan", the legend's red missing)
    await expect.poll(() => page.locator('.board-wrap:visible cg-board square.mk-red').evaluateAll((s) => s.map((e) => /\blq\b/.test(e.className)))).toEqual([false])
    expect(await page.getByTestId('card-legend').textContent()).toBe('the threatwhere it answers')
    expect(await result.locator('.mk.no').count()).toBe(1)
    // the note went with the check and nowhere else
    const sent = await page.evaluate(() => {
      const log = (window as unknown as { __harness: { requestLog: { method: string; params: Record<string, unknown> }[] } }).__harness.requestLog
      return log.filter((r) => JSON.stringify(r.params ?? {}).includes('queen comes with check')).map((r) => r.method)
    })
    expect(sent).toEqual(['check_line'])
    // Esc closes it, and the line does not ask again
    await page.keyboard.press('Escape')
    expect(await card(page).count()).toBe(0)
    expect(await ask(page).count()).toBe(0)
    await page.close()
  }, 40_000)

  it('R plays their best reply into the line and names what players at their level play', async () => {
    const page = await openReview()
    await move(page, 'g3g2')
    await move(page, 'f3h4')
    await ask(page).waitFor({ timeout: 5000 })
    await page.getByRole('button', { name: /Check it/ }).click()
    await card(page).waitFor()
    await page.getByRole('button', { name: 'Undo' }).click()
    expect(await chips(page)).toEqual(['g2+'])
    await page.keyboard.press('r')
    await page.getByTestId('check-answered').waitFor({ timeout: 5000 })
    expect(await chips(page)).toEqual(['g2+', 'Nxh4'])
    expect(await page.getByTestId('check-answered').textContent()).toContain("Nxh4 is White's best reply.")
    // Maia's move beside it: the recorded answer's is the same move (93%)
    expect(await page.getByTestId('check-answered').textContent()).toContain('Most players at their level play it too (93%).')
    await page.close()
  }, 40_000)

  it('a card\'s "Show" line does not count as his line', async () => {
    const page = await openReview()
    const show = page.locator('[data-testid="move-card"] button', { hasText: /^Show/ }).first()
    if (!(await show.count())) return // the card at this ply has no line to show: nothing to test here
    await show.click()
    await page.waitForTimeout(300)
    expect(await ask(page).count()).toBe(0)
    await page.close()
  }, 30_000)

  it('Analysis asks after his second move too (it has no game: every line he plays is his)', async () => {
    const page = await openAnalysis()
    await move(page, 'g3g2')
    expect(await ask(page).count()).toBe(0)
    await move(page, 'f3h4')
    await ask(page).waitFor({ timeout: 5000 })
    expect(await page.getByTestId('check-ask-line').textContent()).toBe('5... g2+ 6. Nxh4')
    await page.close()
  }, 40_000)

  it('Analysis hides the engine lines, the arrow and the eval bar while the card is open, and shows them with the result', async () => {
    const page = await openAnalysis()
    const evalVisible = () => page.locator('.evh').first().evaluate((e) => getComputedStyle(e).visibility)
    expect(await evalVisible()).toBe('visible')
    await page.keyboard.press('l')
    await card(page).waitFor()
    expect(await evalVisible()).toBe('hidden')
    await page.getByText('Hidden while you check your line.').waitFor()
    await move(page, 'f8b4')
    await page.getByRole('button', { name: 'Not sure' }).click()
    await page.getByTestId('check-result').waitFor({ timeout: 5000 })
    expect(await evalVisible()).toBe('visible')
    expect(await page.getByText('Hidden while you check your line.').count()).toBe(0)
    await page.getByRole('button', { name: 'Done' }).click()
    expect(await card(page).count()).toBe(0)
    await page.close()
  }, 40_000)

  it('the result steps the moves list without moving the screen: main stays at the top at 1280×720 (Review and Analysis)', async () => {
    // el.scrollIntoView scrolled main.content too (66 px in Review; Analysis's top bar cut off): only the list's scroller moves
    const small = { width: 1280, height: 720 }
    const mainTop = (page: Page) => page.locator('main.content').evaluate((e) => e.scrollTop)
    for (const open of [openReview, openAnalysis]) {
      const page = await open(small)
      await move(page, 'f8b4')
      await page.keyboard.press('l')
      await card(page).waitFor()
      await page.getByRole('button', { name: 'Not sure' }).click()
      await page.getByTestId('check-result').waitFor({ timeout: 5000 })
      await page.waitForTimeout(300)
      expect(await mainTop(page), open.name).toBe(0)
      const bar = await page.locator('main.content header, .topbar').first().boundingBox()
      if (bar) expect(bar.y, open.name).toBeGreaterThanOrEqual(0)
      await page.close()
    }
  }, 60_000)

  it('L and R typed into the move field are letters there, not the card\'s keys', async () => {
    const page = await openReview()
    await move(page, 'g3g2')
    await move(page, 'f3h4')
    await ask(page).waitFor({ timeout: 5000 })
    await page.keyboard.press('l')
    await card(page).waitFor()
    await page.getByRole('button', { name: 'Undo' }).click()
    expect(await chips(page)).toEqual(['g2+'])
    const typed = page.getByTestId('check-typed')
    await typed.focus()
    await page.keyboard.type('lRr')
    expect(await typed.inputValue()).toBe('lRr')
    await page.waitForTimeout(300)
    // R did not answer for them, L did not reopen or rebuild the card
    expect(await chips(page)).toEqual(['g2+'])
    expect(await page.getByTestId('check-answered').count()).toBe(0)
    const answers = await page.evaluate(() =>
      (window as unknown as { __harness: { requestLog: { method: string }[] } }).__harness.requestLog.filter((r) => r.method === 'check_answer').length,
    )
    expect(answers).toBe(0)
    expect(await card(page).count()).toBe(1)
    await page.close()
  }, 40_000)

  it('"Let them answer" names what players at their level play beside the best reply', async () => {
    const page = await openReview()
    await move(page, 'f8b4')
    await page.keyboard.press('l')
    await card(page).waitFor()
    expect(await chips(page)).toEqual(['Bb4+'])
    await page.keyboard.press('r')
    const answered = page.getByTestId('check-answered')
    await answered.waitFor({ timeout: 5000 })
    // the harness's answer away from the recorded case: the best reply a capture or the first legal move, Maia's another (42%)
    expect(await answered.textContent()).toMatch(/is White's best reply\./)
    expect(await page.getByTestId('check-maia').textContent()).toMatch(/^Most players at their level play \S+ \(42%\)$/)
    await page.close()
  }, 40_000)

  it('Analysis hides the line\'s evals in the move list while he checks it (its main line too); Esc brings everything back', async () => {
    const page = await openAnalysis()
    const evals = () => page.locator('.mrow .cell[data-ply] .cev').count()
    const evalVisible = () => page.locator('.evh').first().evaluate((e) => getComputedStyle(e).visibility)
    await move(page, 'g3g2')
    await move(page, 'f3h4')
    await ask(page).waitFor({ timeout: 5000 })
    // a line played from the end of Analysis's main line extends it: its moves are main-line cells
    expect(await page.locator('.mrow .cell[data-ply]').count()).toBe(2)
    await expect.poll(evals, { timeout: 15_000 }).toBe(2)
    await page.keyboard.press('l')
    await card(page).waitFor()
    expect(await evals()).toBe(0)
    expect(await evalVisible()).toBe('hidden')
    await page.keyboard.press('Escape')
    expect(await card(page).count()).toBe(0)
    await expect.poll(evals).toBe(2)
    expect(await evalVisible()).toBe('visible')
    await page.close()
  }, 40_000)

  it('Analysis hides the line\'s labels (in the move list and under the board) from Check it until the result, and shows them with it', async () => {
    const page = await openAnalysis()
    const labels = () => page.locator('.mrow .cell[data-ply] .mq').count()
    const under = () => page.locator('.ml').count()
    await move(page, 'g3g2')
    await move(page, 'f3h4')
    await ask(page).waitFor({ timeout: 5000 })
    await expect.poll(labels, { timeout: 15_000 }).toBeGreaterThan(0)
    await expect.poll(under, { timeout: 15_000 }).toBe(1)
    const before = await labels()
    await page.keyboard.press('l')
    await card(page).waitFor()
    expect(await labels()).toBe(0)
    expect(await under()).toBe(0)
    await page.getByRole('button', { name: 'Not sure' }).click()
    await page.getByTestId('check-result').waitFor({ timeout: 5000 })
    await expect.poll(labels).toBe(before)
    await page.close()
  }, 40_000)

  it('under the board: Variation while the card is open, "Your line, k of n" with the result (Review); Analysis\'s count on its main line', async () => {
    const where = (page: Page) => page.locator('[data-testid="nav-where"]:visible').first().textContent()
    const page = await openReview()
    await move(page, 'g3g2')
    await move(page, 'f3h4')
    await ask(page).waitFor({ timeout: 5000 })
    await page.keyboard.press('l')
    await card(page).waitFor()
    expect(await where(page)).toBe('Variation, 2 of 2')
    await page.getByRole('button', { name: 'Not sure' }).click()
    await page.getByTestId('check-result').waitFor({ timeout: 5000 })
    await expect.poll(() => where(page)).toMatch(/^Your line, [12] of 2$/)
    await page.close()
    const a = await openAnalysis()
    await move(a, 'g3g2')
    await move(a, 'f3h4')
    await ask(a).waitFor({ timeout: 5000 })
    await a.keyboard.press('l')
    await card(a).waitFor()
    expect(await where(a)).toMatch(/^\d+ of \d+$/)
    await a.getByRole('button', { name: 'Not sure' }).click()
    await a.getByTestId('check-result').waitFor({ timeout: 5000 })
    await expect.poll(() => where(a)).toMatch(/^Your line, [12] of 2$/)
    await a.close()
  }, 60_000)

  it('"why not that?" opens at the line\'s start with the screen\'s own count under the board (CK2: the game\'s, not "Your line, 0 of 1")', async () => {
    const page = await openReview()
    await move(page, 'f8b4')
    await page.keyboard.press('l')
    await card(page).waitFor()
    await page.getByRole('button', { name: 'Not sure' }).click()
    await page.getByTestId('check-result').waitFor({ timeout: 5000 })
    await expect.poll(() => page.locator('[data-testid="nav-where"]:visible').first().textContent()).toMatch(/^\d+ of \d+$/)
    // the legend names the result's two arrows, as CK2 does
    expect(await page.getByTestId('card-legend').textContent()).toBe('the move in the linethe move that works')
    await page.close()
    const a = await openAnalysis()
    await move(a, 'f8b4')
    await a.keyboard.press('l')
    await card(a).waitFor()
    await a.getByRole('button', { name: 'Not sure' }).click()
    await a.getByTestId('check-result').waitFor({ timeout: 5000 })
    await expect.poll(() => a.getByTestId('card-legend').textContent()).toBe('the move in the linethe move that works')
    await a.close()
  }, 40_000)

  it('"why not that?", clearly worse: the result opens after his move with its refutation in red (as CK1)', async () => {
    const page = await openAnalysis()
    await move(page, 'h4e4')
    await page.keyboard.press('l')
    await card(page).waitFor()
    expect(await chips(page)).toEqual(['Qxe4+'])
    await page.getByRole('button', { name: 'Not sure' }).click()
    await page.getByTestId('check-result').waitFor({ timeout: 5000 })
    const drawn = async () =>
      page.locator('.board-wrap:visible svg.marks g.arrow').evaluateAll((gs) => gs.map((g) => `${g.getAttribute('data-from')}${g.getAttribute('data-to')} ${g.getAttribute('data-color')}`))
    await expect.poll(drawn).toContain('f1e2 red')
    await page.close()
  }, 40_000)
})
