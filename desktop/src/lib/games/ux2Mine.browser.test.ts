/**
 * UX-2 C, "This is my game" (review/scratch/ux2/fixes-mine.md; DESIGN.md "UX-2" C), in the harness browser over the fake sidecar at
 * 1440 x 900: Analyse a position's "Analyse the game" with the switch preset by the name match (and the side asked when he turns it
 * on with no match), Import PGN's switch for one game (none for several), Review's switch (a real switch: role="switch",
 * aria-checked; Tab reaches it, Space and Enter toggle it; asks White or Black when no name says it), and Games' "Not yours". Each
 * test fails on the code before UX-2 C (none of these exist there). Skipped when the browser or the private fixtures are not installed.
 */
import { existsSync } from 'node:fs'
import { createServer as netServer } from 'node:net'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { afterAll, beforeAll, describe, expect, it } from 'vitest'
import type { Browser, Page } from 'playwright'
import { harnessBrowser, harnessBrowserInstalled, harnessBrowserName } from '../../../harness/browser'
import { createServer, type ViteDevServer } from 'vite'
import { pgnPlayers } from './mineModel'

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

/** a page with his linked Chess.com username set (Settings → Accounts), or none */
async function open(url: string, chesscom = ''): Promise<Page> {
  const page = await browser!.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 })
  await page.addInitScript((name) => localStorage.setItem('zugzwang-accounts', JSON.stringify({ lichess: '', chesscom: name })), chesscom)
  await page.goto(base + url)
  await page.waitForTimeout(600)
  return page
}
type Req = { method: string; params: Record<string, unknown> }
const requests = (page: Page, method: string) =>
  page.evaluate((m) => (window as unknown as { __harness: { requestLog: Req[] } }).__harness.requestLog.filter((r) => r.method === m).map((r) => r.params), method)
const pgn = (white: string, black: string) =>
  `[Event "Live Chess"]\n[Site "Chess.com"]\n[White "${white}"]\n[Black "${black}"]\n[Result "1-0"]\n\n1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 1-0\n`
const SWITCH = '[role="switch"]'
const checked = (page: Page, scope: string) => page.locator(scope).locator(SWITCH).first().getAttribute('aria-checked')

describe.skipIf(!ready)(`UX-2 C "This is my game" [${harnessBrowserName}]`, () => {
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
  }, 90_000)
  afterAll(async () => {
    await browser?.close()
    await server?.close()
  })

  it('Analyse a position: a whole game pasted offers "Analyse the game", the switch on by the name match; it imports and opens Review', async () => {
    const page = await open('/?screen=home', 'Solo')
    await page.locator('header .actions').getByRole('button', { name: 'Analyse a position' }).click()
    const dialog = page.getByRole('dialog', { name: 'Analyse a position' })
    await dialog.waitFor()
    // a FEN: no game, no switch, "Analyse" as before
    await dialog.locator('textarea').fill('rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1')
    expect(await dialog.getByRole('button', { name: 'Analyse the game' }).count()).toBe(0)
    expect(await dialog.locator(SWITCH).count()).toBe(0)
    expect(await dialog.getByRole('button', { name: 'Analyse', exact: true }).count()).toBe(1)
    // his game (White is his username, another case)
    const his = 'sOLO'
    await dialog.locator('textarea').fill(pgn(his, 'Opponent 2661'))
    await dialog.getByRole('button', { name: 'Analyse the game' }).waitFor()
    expect(await checked(page, '[role="dialog"]')).toBe('true')
    expect(await dialog.getByRole('button', { name: 'Analyse the position' }).count()).toBe(1)
    await dialog.getByRole('button', { name: 'Analyse the game' }).click()
    await page.getByTestId('review-mine').waitFor({ timeout: 15_000 })
    const imports = await requests(page, 'import_pgn')
    expect(imports.length).toBe(1)
    expect(imports[0]).toMatchObject({ usernames: ['Solo'], mine: true, side: 'white' })
    // the name says his side: no question
    expect(await page.getByRole('group', { name: 'Which side was yours?' }).count()).toBe(0)
    expect(pgnPlayers(String(imports[0].pgn)).white).toBe(his)
    await page.close()
  }, 60_000)

  it('Analyse a position: no name matches, the switch is off; turned on, it asks which side was his before the game goes', async () => {
    const page = await open('/?screen=home', 'Solo')
    await page.locator('header .actions').getByRole('button', { name: 'Analyse a position' }).click()
    const dialog = page.getByRole('dialog', { name: 'Analyse a position' })
    await dialog.locator('textarea').fill(pgn('Opponent 1', 'Opponent 2'))
    const go = dialog.getByRole('button', { name: 'Analyse the game' })
    await go.waitFor()
    expect(await checked(page, '[role="dialog"]')).toBe('false')
    await dialog.locator(SWITCH).click()
    expect(await checked(page, '[role="dialog"]')).toBe('true')
    const ask = dialog.getByRole('group', { name: 'Which side was yours?' })
    await ask.waitFor()
    expect(await go.isDisabled()).toBe(true)
    await ask.getByRole('button', { name: 'Black' }).click()
    expect(await ask.getByRole('button', { name: 'Black' }).getAttribute('aria-pressed')).toBe('true')
    expect(await go.isDisabled()).toBe(false)
    await go.click()
    await page.getByTestId('review-mine').waitFor({ timeout: 15_000 })
    expect((await requests(page, 'import_pgn'))[0]).toMatchObject({ mine: true, side: 'black' })
    await page.close()
  }, 60_000)

  it('Import PGN: one game shows the switch set by the match (off here: no username linked); several games show none', async () => {
    const page = await open('/?screen=games')
    await page.locator('header button', { hasText: 'Import PGN' }).first().click()
    const dialog = page.getByRole('dialog', { name: 'Import PGN' })
    await dialog.waitFor()
    await dialog.locator('textarea').fill(pgn('Solo', 'Opponent 3'))
    await dialog.locator(SWITCH).waitFor()
    expect(await checked(page, '[role="dialog"]')).toBe('false')
    await dialog.locator('textarea').fill(pgn('Solo', 'Opponent 3') + '\n' + pgn('Opponent 4', 'Solo'))
    await dialog.getByTestId('mine-many').waitFor()
    expect(await dialog.locator(SWITCH).count()).toBe(0)
    // one game again, the switch turned off by hand: the import says so
    await dialog.locator('textarea').fill(pgn('Solo', 'Opponent 3'))
    await dialog.getByRole('button', { name: 'Import 1 game' }).click()
    await expect.poll(async () => (await requests(page, 'import_pgn')).length, { timeout: 10_000 }).toBe(1)
    expect((await requests(page, 'import_pgn'))[0]).toMatchObject({ mine: false, usernames: [] })
    await page.close()
  }, 60_000)

  it('Import PGN: his username linked, one game of his: the switch is on', async () => {
    const page = await open('/?screen=games', 'solo')
    await page.locator('header button', { hasText: 'Import PGN' }).first().click()
    const dialog = page.getByRole('dialog', { name: 'Import PGN' })
    await dialog.locator('textarea').fill(pgn('Opponent 3', 'SOLO'))
    await dialog.locator(SWITCH).waitFor()
    expect(await checked(page, '[role="dialog"]')).toBe('true')
    await page.close()
  }, 60_000)

  it("Review: the switch in the header, reached by Tab, toggled by Space and Enter; off then on asks White or Black", async () => {
    const page = await open('/?screen=review&game=main&ply=8')
    const sw = page.getByTestId('review-mine').locator(SWITCH)
    await sw.waitFor({ timeout: 15_000 })
    expect(await sw.getAttribute('aria-checked')).toBe('true')
    expect(await sw.textContent()).toContain('This is my game')
    // reachable by keyboard: Tab from the breadcrumb's Games lands on it
    await page.locator('header .back').focus()
    await page.keyboard.press('Tab')
    expect(await page.evaluate(() => document.activeElement?.getAttribute('role'))).toBe('switch')
    // Space: off (set_game_mine, then Review reads the game again)
    const loads = (await requests(page, 'get_game')).length
    await page.keyboard.press('Space')
    await expect.poll(() => sw.getAttribute('aria-checked'), { timeout: 10_000 }).toBe('false')
    expect((await requests(page, 'set_game_mine')).at(-1)).toMatchObject({ mine: false })
    expect((await requests(page, 'get_game')).length).toBeGreaterThan(loads)
    expect(await page.evaluate(() => document.activeElement?.getAttribute('role'))).toBe('switch')
    // Enter: on; no username names a player, so it asks
    await page.keyboard.press('Enter')
    const ask = page.getByTestId('review-mine').getByRole('group', { name: 'Which side was yours?' })
    await ask.waitFor({ timeout: 10_000 })
    expect(await sw.getAttribute('aria-checked')).toBe('true')
    await ask.getByRole('button', { name: 'White' }).click()
    await expect.poll(() => ask.count(), { timeout: 10_000 }).toBe(0)
    expect(await sw.getAttribute('aria-checked')).toBe('true')
    expect((await requests(page, 'set_game_mine')).at(-1)).toMatchObject({ mine: true, side: 'white' })
    // the header's boxes: the switch inside the header and the viewport, the actions where they were (no overlap)
    const box = await page.evaluate(() => {
      const r = (s: string) => document.querySelector(s)!.getBoundingClientRect()
      const h = r('.review > header'), m = r('[data-testid="review-mine"]'), a = r('.review > header .actions')
      return { inside: m.left >= h.left && m.right <= h.right && m.top >= h.top && m.bottom <= h.bottom, gap: a.left - m.right }
    })
    expect(box.inside).toBe(true)
    expect(box.gap).toBeGreaterThan(0)
    await page.close()
  }, 60_000)

  it('Games: a game that is not his stays, its row saying "Not yours" quietly', async () => {
    const page = await open('/?screen=games&state=games-not-mine')
    const first = page.locator('li.row').first()
    await first.waitFor({ timeout: 15_000 })
    const tag = first.getByTestId('not-yours')
    expect(await tag.textContent()).toBe('Not yours')
    expect(await page.getByTestId('not-yours').count()).toBe(1)
    expect(await first.locator('button.open').getAttribute('aria-label')).toContain(', not yours')
    // quiet: the secondary line's colour (--text-3), the secondary type
    const style = await tag.evaluate((e) => {
      const probe = document.createElement('span')
      probe.style.color = 'var(--text-3)'
      document.body.append(probe)
      const quiet = getComputedStyle(probe).color
      probe.remove()
      return { color: getComputedStyle(e).color, quiet, size: getComputedStyle(e).fontSize, bodySize: getComputedStyle(document.body).fontSize }
    })
    expect(style.color).toBe(style.quiet)
    expect(parseFloat(style.size)).toBeLessThan(parseFloat(style.bodySize) + 0.01)
    await page.close()
  }, 60_000)
})
