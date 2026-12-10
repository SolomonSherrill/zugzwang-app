/**
 * FIX-2 C (owner, 2026-12-06, CHECK.md "FIX-2": "its wording is fine for release"): Check my line in a packaged build, and its
 * question's "Don't ask again". The harness built as the packaged build is (`__BETA__` true, as `vite build --mode beta`), over
 * the fake sidecar, on the boards' game (CK: review/ui_fixtures/check1_fixtures.json): "Check this line?" after two moves, with
 * "Check it", "Not now" and "Don't ask again"; ⌘K's entry; the keys in the shortcuts sheet; Settings' kept checks and "Ask to
 * check lines I play". "Don't ask again": the question stops appearing, also after a restart (the page loaded again: the
 * preferences are kept as the app keeps them); L still opens the card; Settings' switch is off and brings the question back.
 * (CHECK-2 B's test, which found none of it in a packaged build, is this file's history.) Chromium by default, WebKit with
 * ZUGZWANG_HARNESS_BROWSER=webkit. Skipped without the private fixtures.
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


/** Every request the page sent to the fake sidecar, by method. */
async function methods(page: Page): Promise<string[]> {
  return page.evaluate(() => (window as unknown as { __harness: { requestLog: { method: string }[] } }).__harness.requestLog.map((r) => r.method))
}

async function paletteEntries(page: Page): Promise<string[]> {
  await page.keyboard.press('ControlOrMeta+k')
  await page.getByRole('option').first().waitFor()
  const opts = await page.getByRole('option').allTextContents()
  await page.keyboard.press('Escape')
  await page.waitForTimeout(150)
  return opts.filter((o) => /check my line/i.test(o))
}

/** Review on CK's game, the board at 9 of n, the Moves tab; the two moves of the boards' line played */
async function reviewTwoMoves(page: Page) {
  await page.goto(base + `/?screen=review&game=${ck!.gameId}&ply=${ck!.ply}`)
  await page.locator('cg-board:visible').first().waitFor()
  await page.waitForFunction(() => /\d+ of \d+/.test(document.querySelector('.nav .where')?.textContent ?? ''))
  await page.getByRole('tab', { name: 'Moves' }).click()
  await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur()) // UX-2 (16): a focused tab takes ← → now
  await page.keyboard.press('ArrowLeft')
  await page.waitForFunction(() => / 9 of \d+/.test(document.querySelector('.nav .where')?.textContent ?? ''))
  await move(page, 'g3g2')
  await move(page, 'f3h4')
  await page.waitForTimeout(400)
}

/** a box inside its container and not overflowing (the question's row at the Review panel's width) */
const fits = (page: Page, inner: string, outer: string) =>
  page.evaluate(([a, b]) => {
    const i = document.querySelector(a)!.getBoundingClientRect()
    const o = document.querySelector(b)!.getBoundingClientRect()
    const el = document.querySelector(b) as HTMLElement
    return { inside: i.left >= o.left - 0.5 && i.right <= o.right + 0.5 && i.top >= o.top - 0.5 && i.bottom <= o.bottom + 0.5, overflow: el.scrollWidth > el.clientWidth + 1 }
  }, [inner, outer])

describe.skipIf(!ready)(`FIX-2 C: Check my line in a packaged build, "Don't ask again" [${harnessBrowserName}]`, () => {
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

  it('Review: two moves ask "Check this line?" with its three choices; "Check it" opens the card; ⌘K has the entry', async () => {
    for (const [width, height] of [[1440, 940], [1280, 720]]) {
      const page = await browser!.newPage({ viewport: { width, height } })
      await reviewTwoMoves(page)
      const ask = page.getByTestId('check-ask')
      await ask.waitFor({ timeout: 5000 })
      expect(await ask.getByText('Check this line?').count()).toBe(1)
      // UX-2 (22): ui/Button's (its text can end in a space before its key hint's place)
      expect((await ask.getByRole('button').allTextContents()).map((t) => t.trim())).toEqual(['Check it L', 'Not now', "Don't ask again"])
      expect(await fits(page, '[data-testid="check-ask-never"]', '[data-testid="check-ask"]')).toEqual({ inside: true, overflow: false })
      // quieter than "Not now": smaller type
      const size = (sel: string) => page.locator(sel).evaluate((e) => parseFloat(getComputedStyle(e).fontSize))
      expect(await size('[data-testid="check-ask-never"]')).toBeLessThan(await size('[data-testid="check-ask-later"]'))   // UX-2 (22): both are ui/Button's quiet
      // UX-2 (15): no opacity on "Don't ask again" or its panel (it was 0.8: 3.60:1); its colour alone meets AA (4.91:1)
      const opacity = await page.locator('[data-testid="check-ask-never"]').evaluate((e) => {
        let o = 1
        for (let n: Element | null = e; n; n = n.parentElement) o *= parseFloat(getComputedStyle(n).opacity)
        return o
      })
      expect(opacity).toBe(1)
      expect((await paletteEntries(page)).length).toBe(1)
      await ask.getByRole('button', { name: /Check it/ }).click()
      await page.getByTestId('check-card').waitFor({ timeout: 5000 })
      await page.close()
    }
  }, 90_000)

  it('Analysis: two moves ask; L opens the card; ⌘K has "Check my line"', async () => {
    const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await page.goto(base + `/?screen=review&fen=${encodeURIComponent(CK_FEN)}`)
    await page.locator('cg-board:visible').first().waitFor()
    await page.waitForTimeout(300)
    await move(page, 'g3g2')
    await move(page, 'f3h4')
    await page.getByTestId('check-ask').waitFor({ timeout: 5000 })
    expect((await paletteEntries(page)).length).toBe(1)
    await page.keyboard.press('l')
    await page.getByTestId('check-card').waitFor({ timeout: 5000 })
    await page.close()
  }, 60_000)

  it('the shortcuts sheet has its keys; Settings has the kept checks and "Ask to check lines I play", on by default', async () => {
    const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await page.goto(base + `/?screen=review&fen=${encodeURIComponent(CK_FEN)}`)
    await page.locator('cg-board:visible').first().waitFor()
    await page.keyboard.press('?')
    const sheet = page.locator('[data-testid="shortcuts-sheet"]')
    await sheet.waitFor()
    expect(await sheet.textContent()).toMatch(/check my line/i)
    await page.goto(base + '/?screen=settings')
    await page.getByText('Back up now').first().waitFor()
    await page.waitForTimeout(300)
    expect(await page.locator('[data-section="line-checks"]').count()).toBe(1)
    const sw = page.getByTestId('settings-ask-line-check').getByRole('switch')
    expect(await sw.getAttribute('aria-checked')).toBe('true')
    expect(await sw.textContent()).toContain('Ask to check lines I play')
    expect((await methods(page)).includes('line_checks_status')).toBe(true)
    await page.close()
  }, 60_000)

  it('"Don\'t ask again": no question, also after a restart; L still checks; Settings\' switch brings it back', async () => {
    const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await reviewTwoMoves(page)
    await page.getByTestId('check-ask-never').click()
    await page.waitForTimeout(200)
    expect(await page.getByTestId('check-ask').count()).toBe(0)
    expect(JSON.parse((await page.evaluate(() => localStorage.getItem('zugzwang.prefs'))) ?? '{}').askLineCheck).toBe(false)
    // a restart: the page loaded again, the same stored preferences
    await reviewTwoMoves(page)
    expect(await page.getByTestId('check-ask').count()).toBe(0)
    expect(await page.getByText('Check this line?').count()).toBe(0)
    await page.keyboard.press('l')
    await page.getByTestId('check-card').waitFor({ timeout: 5000 })
    expect((await paletteEntries(page)).length).toBe(1)
    // Settings: the switch is off; on again, the question is back
    await page.goto(base + '/?screen=settings')
    await page.getByText('Back up now').first().waitFor()
    const sw = page.getByTestId('settings-ask-line-check').getByRole('switch')
    await sw.waitFor()
    expect(await sw.getAttribute('aria-checked')).toBe('false')
    await sw.click()
    expect(await sw.getAttribute('aria-checked')).toBe('true')
    await reviewTwoMoves(page)
    await page.getByTestId('check-ask').waitFor({ timeout: 5000 })
    await page.close()
  }, 90_000)
})
