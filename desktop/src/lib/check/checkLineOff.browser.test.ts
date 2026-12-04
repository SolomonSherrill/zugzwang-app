/**
 * CHECK-2 B (owner, 2026-12-04, CHECK.md "CHECK-2"): in a packaged build Check my line is off until its round 3 passes. The
 * harness built as the packaged build is (`__BETA__` true, as `vite build --mode beta`), over the fake sidecar, on the boards'
 * game (CK: review/ui_fixtures/check1_fixtures.json): no "Check this line?" after two moves, L and R do nothing, no card, no
 * ⌘K entry, no keys for it in the shortcuts sheet, no kept checks in Settings, no check sent; in Review and in Analysis.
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

/** Check my line's RPC methods (sidecar/features/check.py LINE_CHECK_METHODS): none is sent in a packaged build. */
const LINE_CHECK_METHODS = ['check_line', 'check_answer', 'check_cancel', 'line_checks_status', 'line_checks_delete']

/** Every request the page sent to the fake sidecar, by method. */
async function methods(page: Page): Promise<string[]> {
  return page.evaluate(() => (window as unknown as { __harness: { requestLog: { method: string }[] } }).__harness.requestLog.map((r) => r.method))
}

/** Nothing of Check my line on the page now: the question, the card, the result, Analysis's panel. */
async function noneOfIt(page: Page) {
  for (const id of ['check-ask', 'check-card', 'check-result', 'analysis-check']) expect(await page.getByTestId(id).count(), id).toBe(0)
  expect(await page.getByText('Check this line?').count()).toBe(0)
}

async function paletteHasNoCheck(page: Page) {
  await page.keyboard.press('ControlOrMeta+k')
  await page.getByRole('option').first().waitFor()
  const opts = await page.getByRole('option').allTextContents()
  expect(opts.length).toBeGreaterThan(0)
  expect(opts.filter((o) => /check my line/i.test(o))).toEqual([])
  await page.keyboard.press('Escape')
  await page.waitForTimeout(150)
}

describe.skipIf(!ready)(`CHECK-2 B: Check my line off in a packaged build [${harnessBrowserName}]`, () => {
  beforeAll(async () => {
    const port = await freePort()
    server = await createServer({
      configFile: resolve(desktop, 'vite.harness.config.ts'),
      // the packaged build's setting (vite.config.ts: `vite build --mode beta` sets __BETA__)
      define: { __BETA__: JSON.stringify(true) },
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

  it('Review: two moves do not ask; L and R open nothing; no ⌘K entry; no check sent', async () => {
    const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await page.goto(base + `/?screen=review&game=${ck!.gameId}&ply=${ck!.ply}`)
    await page.locator('cg-board:visible').first().waitFor()
    await page.waitForFunction(() => /\d+ of \d+/.test(document.querySelector('.nav .where')?.textContent ?? ''))
    await page.getByRole('tab', { name: 'Moves' }).click()
    await page.keyboard.press('ArrowLeft')
    await page.waitForFunction(() => / 9 of \d+/.test(document.querySelector('.nav .where')?.textContent ?? ''))
    await move(page, 'g3g2')
    await move(page, 'f3h4')
    await page.waitForTimeout(400)
    await noneOfIt(page)
    await page.keyboard.press('l')
    await page.keyboard.press('r')
    await page.waitForTimeout(300)
    await noneOfIt(page)
    await paletteHasNoCheck(page)
    const sent = await methods(page)
    expect(sent.filter((m) => LINE_CHECK_METHODS.includes(m))).toEqual([])
    await page.close()
  }, 60_000)

  it('Analysis: two moves do not ask; L and R open nothing; the engine lines stay; no ⌘K entry', async () => {
    const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await page.goto(base + `/?screen=review&fen=${encodeURIComponent(CK_FEN)}`)
    await page.locator('cg-board:visible').first().waitFor()
    await page.waitForTimeout(300)
    await move(page, 'g3g2')
    await move(page, 'f3h4')
    await page.waitForTimeout(400)
    await noneOfIt(page)
    await page.keyboard.press('l')
    await page.keyboard.press('r')
    await page.waitForTimeout(300)
    await noneOfIt(page)
    expect(await page.getByText('Hidden while you check your line').count()).toBe(0)
    await paletteHasNoCheck(page)
    expect((await methods(page)).filter((m) => LINE_CHECK_METHODS.includes(m))).toEqual([])
    await page.close()
  }, 60_000)

  it('the shortcuts sheet has no keys for it, and Settings no kept checks', async () => {
    const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await page.goto(base + `/?screen=review&fen=${encodeURIComponent(CK_FEN)}`)
    await page.locator('cg-board:visible').first().waitFor()
    await page.keyboard.press('?')
    const sheet = page.locator('[data-testid="shortcuts-sheet"]')
    await sheet.waitFor()
    expect(await sheet.textContent()).not.toMatch(/check my line/i)
    await page.goto(base + '/?screen=settings')
    await page.getByText('Back up now').first().waitFor()
    await page.waitForTimeout(300)
    expect(await page.locator('[data-section="line-checks"]').count()).toBe(0)
    expect(await page.getByText(/line checks? kept/i).count()).toBe(0)
    expect((await methods(page)).filter((m) => LINE_CHECK_METHODS.includes(m))).toEqual([])
    await page.close()
  }, 60_000)
})
