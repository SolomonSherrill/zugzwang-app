/**
 * ANALYSIS-2 B (DESIGN.md "Owner rulings, 2026-11-30 (ANALYSIS-2 ...)"), in the browser harness over the fake sidecar
 * (label_line: harness/fakeAnalysis.ts, a quiet move "good", a check "great", a capture "best" then "brilliant"; the line's
 * last move labelled on the second answer). The move line names the label only, once known; Review's icons left of the
 * moves, the user's glyph plain text after; labels kept with the board; an in-app ask before another position replaces a
 * board with moves; Reset board asks; Esc keeps a typed comment; explorer rows carry the engine lines' evals and "best".
 * Chromium by default, WebKit with ZUGZWANG_HARNESS_BROWSER=webkit.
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

async function open(url: string, prefs?: Record<string, unknown>): Promise<Page> {
  const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
  if (prefs) await page.addInitScript((p) => localStorage.setItem('zugzwang.prefs', JSON.stringify(p)), prefs)
  await page.goto(base + url)
  await page.locator('cg-board:visible').first().waitFor()
  await page.waitForTimeout(300)
  return page
}
const explorer = (page: Page) => page.locator('[data-testid="analysis-explorer"]')


const grid = (page: Page) => page.locator('[role="grid"][aria-label="Moves"]')
const E4_FEN = 'rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1'

/** two moves played from the explorer's first rows */
async function twoMoves(page: Page) {
  await explorer(page).locator('button.row').first().click()
  await grid(page).locator('.cell').first().waitFor()
  await page.waitForTimeout(150)
  await explorer(page).locator('button.row').first().click()
  // UX-2 B review: the second move itself (`.cell` nth(1) also matched the empty cell beside the first move, so ← could
  // race the second move; with that race the explorer's late-answer bug, fixed in ExplorerPanel, timed "gap 3" out)
  await grid(page).locator('.cell[data-ply="1"][aria-selected="true"]').waitFor({ timeout: 10000 })
}

describe.skipIf(!ready)(`ANALYSIS-2 B, the Analysis board [${harnessBrowserName}]`, () => {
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

  it('B2, B3: the move line names the label only once it is known; Review\'s icon left of the move, the glyph after', async () => {
    const page = await open('/?screen=analysis', { explorerSource: 'elite' })
    await explorer(page).locator('button.row').first().click()
    const cell = grid(page).locator('.cell').first()
    await cell.waitFor()
    // still being searched: no line, no icon
    expect(await page.locator('[data-testid="move-line"] .ml').count()).toBe(0)
    expect(await cell.locator('.mq').count()).toBe(0)
    const line = page.locator('[data-testid="move-line"] .ml')
    await line.waitFor({ timeout: 5000 })
    expect(await line.innerText()).toMatch(/^1\. \S+ is (good|a great move|best|a brilliant move)$/)
    expect(await line.innerText()).not.toMatch(/best was/i)
    await cell.locator('.mq').waitFor()
    const icon = (await cell.locator('.mq').boundingBox())!
    const san = (await cell.locator('.san').boundingBox())!
    expect(icon.x).toBeLessThan(san.x)
    // the user's glyph stays plain text after the move
    await cell.click({ button: 'right' })
    const pop = page.getByRole('dialog', { name: /Annotate/ })
    await pop.getByRole('button', { name: '!?', exact: true }).click()
    await pop.getByRole('button', { name: 'Done' }).click()
    const glyph = (await cell.locator('.glyph').boundingBox())!
    expect(glyph.x).toBeGreaterThan(san.x)
    expect(await cell.locator('.ldot').count()).toBe(0)
    await page.close()
  }, 40_000)

  it('LEVEL-1 D3 (dev builds): the move list counts the labels asked and answered', async () => {
    const page = await open('/?screen=analysis', { explorerSource: 'elite' })
    const counter = page.locator('[data-testid="label-counter"]')
    expect((await counter.innerText()).trim()).toBe('Labels asked 0, answered 0, waiting 0')
    await twoMoves(page)
    await expect.poll(async () => (await counter.innerText()).trim(), { timeout: 8000 }).toMatch(/^Labels asked 2, answered 2, waiting 0, last at \d\d:\d\d:\d\d$/)
    await page.close()
  }, 40_000)

  it('LEVEL-1 D3 (dev builds): a line the sidecar never answers shows as waiting', async () => {
    const page = await open('/?screen=analysis&state=labels-silent', { explorerSource: 'elite' })
    const counter = page.locator('[data-testid="label-counter"]')
    await twoMoves(page)
    await page.waitForTimeout(1500)
    // the first move's line was replaced by the second's (the sidecar drops it): one line waits, not two
    expect((await counter.innerText()).trim()).toBe('Labels asked 2, answered 0, waiting 1')
    await page.close()
  }, 40_000)

  it('FIX-1 F6: the move line sits between the engine lines and the explorer, its own section with the divider; nothing below moves down', async () => {
    // before F6 (main 0834f537, review/scratch/fix1/f6_positions.out): the explorer ended at 616 px and the Moves header at 643
    // at every supported window; the line's section must not push them lower, nor out of view
    for (const [width, height] of [[1280, 720], [1366, 768], [1440, 900], [1920, 1080]]) {
      const page = await open('/?screen=analysis', { explorerSource: 'elite' })
      await page.setViewportSize({ width, height })
      await explorer(page).locator('button.row').first().click()
      await page.locator('[data-testid="move-line"] .ml').waitFor({ timeout: 5000 })
      const m = await page.evaluate(() => {
        const box = (s: string) => document.querySelector(s)!.getBoundingClientRect()
        const line = document.querySelector('[data-testid="move-line"]')!
        return {
          engine: box('[data-testid="analysis-engine"]').bottom, top: box('[data-testid="move-line"]').top,
          bottom: box('[data-testid="move-line"]').bottom, explorer: box('[data-testid="analysis-explorer"]'),
          mh: box('.mh').bottom, divider: getComputedStyle(line).borderBottomWidth, above: getComputedStyle(document.querySelector('[data-testid="analysis-engine"]')!).borderBottomWidth,
        }
      })
      expect(Math.abs(m.top - m.engine)).toBeLessThanOrEqual(1)
      expect(Math.abs(m.bottom - m.explorer.top)).toBeLessThanOrEqual(1)
      expect([m.divider, m.above]).toEqual(['1px', '1px'])
      expect(m.explorer.bottom).toBeLessThanOrEqual(616)
      expect(m.mh).toBeLessThanOrEqual(Math.min(643, height))
      await page.close()
    }
  }, 60_000)

  it('B4: labels are kept with the board: away and back, they show at once', async () => {
    const page = await open('/?screen=analysis', { explorerSource: 'elite' })
    await twoMoves(page)
    await grid(page).locator('.cell .mq').nth(1).waitFor({ timeout: 5000 })
    const before = await grid(page).locator('.cell .mq').evaluateAll((els) => els.map((e) => e.getAttribute('data-cls')))
    await page.getByRole('button', { name: 'Games', exact: true }).first().click()
    await page.getByRole('button', { name: 'Analysis', exact: true }).first().click()
    await grid(page).locator('.cell').nth(1).waitFor()
    // at once, before any answer could arrive (the fake answers after 250 ms)
    const after = await grid(page).locator('.cell .mq').evaluateAll((els) => els.map((e) => e.getAttribute('data-cls')))
    expect(after).toEqual(before)
    // a second time away and back: nothing is asked for again (the lines were final; check-B round 3)
    const asked = () => page.evaluate(() => (window as unknown as { __harness: { requestLog: { method: string }[] } }).__harness.requestLog.filter((r) => r.method === 'label_line').length)
    const n = await asked()
    await page.getByRole('button', { name: 'Games', exact: true }).first().click()
    await page.getByRole('button', { name: 'Analysis', exact: true }).first().click()
    await grid(page).locator('.cell').nth(1).waitFor()
    await page.waitForTimeout(400)
    expect(await asked()).toBe(n)
    await page.close()
  }, 40_000)

  it('B4: opening another position asks, in the app, before it replaces a board with moves; Keep keeps it', async () => {
    const page = await open('/?screen=analysis', { explorerSource: 'elite' })
    await twoMoves(page)
    await page.waitForTimeout(300)
    await page.goto(base + '/?screen=analysis&fen=' + encodeURIComponent(E4_FEN))
    const ask = page.getByRole('alertdialog')
    await ask.waitFor()
    expect(await ask.innerText()).toContain('Replace your analysis board?')
    await ask.getByRole('button', { name: 'Keep my board' }).click()
    expect(await grid(page).locator('.cell').count()).toBe(2)
    await page.goto(base + '/?screen=analysis&fen=' + encodeURIComponent(E4_FEN))
    await page.getByRole('alertdialog').getByRole('button', { name: 'Replace' }).click()
    await expect.poll(() => grid(page).locator('.cell').count()).toBe(0)
    expect(await page.locator('.from code').innerText()).toBe(E4_FEN)
    await page.close()
  }, 40_000)

  it('B5: Reset board is always there and asks, in the app, when the board has moves; Cancel keeps them', async () => {
    const page = await open('/?screen=analysis', { explorerSource: 'elite' })
    const reset = page.getByRole('button', { name: 'Reset board' })
    expect(await reset.isVisible()).toBe(true)
    await twoMoves(page)
    let dialogs = 0
    page.on('dialog', () => dialogs++)
    await reset.click()
    const ask = page.getByRole('alertdialog')
    await ask.waitFor()
    await ask.getByRole('button', { name: 'Cancel' }).click()
    expect(await grid(page).locator('.cell').count()).toBe(2)
    await reset.click()
    await page.getByRole('alertdialog').getByRole('button', { name: 'Reset board' }).click()
    await expect.poll(() => grid(page).locator('.cell').count()).toBe(0)
    // an empty board resets without asking
    await reset.click()
    expect(await page.getByRole('alertdialog').count()).toBe(0)
    expect(dialogs).toBe(0)                        // never a browser dialog
    await page.close()
  }, 40_000)

  it('B4: Esc in the annotation keeps what was typed', async () => {
    const page = await open('/?screen=analysis', { explorerSource: 'elite' })
    await explorer(page).locator('button.row').first().click()
    const cell = grid(page).locator('.cell').first()
    await cell.waitFor()
    await cell.click({ button: 'right' })
    await page.getByRole('textbox', { name: 'Comment' }).fill('Worth a look.')
    await page.keyboard.press('Escape')
    expect(await page.locator('.comment').first().innerText()).toContain('Worth a look.')
    await page.close()
  }, 30_000)

  it('B6: explorer rows carry the live lines\' evals, and "best" on the engine\'s first move', async () => {
    const page = await open('/?screen=analysis', { explorerSource: 'elite' })
    await explorer(page).locator('button.row').first().waitFor()
    await page.locator('[data-testid="analysis-engine"] .dt').waitFor()
    const more = explorer(page).locator('button.more')
    if (await more.count()) await more.click()
    await expect.poll(() => explorer(page).locator('.ev').count(), { timeout: 5000 }).toBe(3)
    expect(await explorer(page).locator('[data-best="1"]').count()).toBe(1)
    // the fake's first line at the start position begins 1. a3 (harness/fakeAnalysis.ts cannedLines)
    const bestRow = explorer(page).locator('button.row', { has: page.locator('[data-best="1"]') })
    expect(await bestRow.getAttribute('data-uci')).toBe('a2a3')
    expect(await bestRow.locator('.ev').innerText()).toBe(await page.locator('[data-testid="analysis-engine"] .ev').first().innerText())
    await page.close()
  }, 30_000)

  it('gap 3: a variation move shows its eval once searched; its label icon left of it', async () => {
    const page = await open('/?screen=analysis', { explorerSource: 'elite' })
    await twoMoves(page)
    await page.keyboard.press('ArrowLeft')
    await page.waitForTimeout(100)
    // a different move from the explorer: a variation
    await explorer(page).locator('button.row').nth(1).click()
    const v = page.locator('.vmove').first()
    await v.waitFor()
    await page.locator('.vev').first().waitFor({ timeout: 5000 })
    await v.locator('.vicon').waitFor({ timeout: 5000 })
    await page.close()
  }, 30_000)

  /** Review's "Open in Analysis" at ply `ply` of the main game */
  async function openFromReview(page: Page, ply: number) {
    await page.goto(base + `/?screen=review&game=main&ply=${ply}`)
    await page.locator('cg-board:visible').first().waitFor()
    await page.getByRole('button', { name: 'More actions' }).click()
    await page.getByRole('menuitem', { name: 'Open in Analysis' }).click()
  }

  it('B4: Open in Analysis over a board with other moves asks; Replace lays out the game; the same game again is kept, its notes too', async () => {
    const page = await open('/?screen=analysis', { explorerSource: 'elite' })
    await twoMoves(page)
    await page.waitForTimeout(300)
    await openFromReview(page, 10)
    const ask = page.getByRole('alertdialog')
    await ask.waitFor()
    await ask.getByRole('button', { name: 'Replace' }).click()
    await expect.poll(() => grid(page).locator('.cell').count(), { timeout: 5000 }).toBeGreaterThan(10)
    const n = await grid(page).locator('.cell').count()
    const cell = grid(page).locator('.cell').nth(3)
    await cell.click({ button: 'right' })
    await page.getByRole('dialog', { name: /Annotate/ }).getByRole('button', { name: '!', exact: true }).click()
    await page.getByRole('button', { name: 'Done' }).click()
    await page.waitForTimeout(300)
    // the same game from another move: its moves are the kept main line, so nothing is asked and the note stays
    await openFromReview(page, 20)
    await grid(page).locator('.cell').nth(n - 1).waitFor()
    expect(await page.getByRole('alertdialog').count()).toBe(0)
    expect(await grid(page).locator('.cell').count()).toBe(n)
    expect(await grid(page).locator('.cell').nth(3).locator('.glyph').innerText()).toBe('!')
    await page.close()
  }, 60_000)

  it('B4: Esc on the replace question keeps the board, titled Analysis', async () => {
    const page = await open('/?screen=analysis', { explorerSource: 'elite' })
    await twoMoves(page)
    await page.waitForTimeout(300)
    await openFromReview(page, 10)
    await page.getByRole('alertdialog').waitFor()
    await page.keyboard.press('Escape')
    await expect.poll(() => page.getByRole('alertdialog').count()).toBe(0)
    expect(await grid(page).locator('.cell').count()).toBe(2)
    expect(await page.locator('header .title').first().innerText()).toBe('Analysis')
    await page.close()
  }, 60_000)

  it('B4, B5: ⌘K Reset board and Clear variations ask first when something would go (UX-2, 17: ⌘K named as the button)', async () => {
    const page = await open('/?screen=analysis', { explorerSource: 'elite' })
    await twoMoves(page)
    await page.keyboard.press('ArrowLeft')
    await page.waitForTimeout(100)
    await explorer(page).locator('button.row').nth(1).click()
    const v = page.locator('.vmove').first()
    await v.waitFor()
    await v.click({ button: 'right' })
    await page.getByRole('textbox', { name: 'Comment' }).fill('Also playable.')
    await page.getByRole('button', { name: 'Done' }).click()
    await page.keyboard.press('ControlOrMeta+k')
    await page.getByRole('option', { name: /Clear variations/ }).click()
    const ask = page.getByRole('alertdialog')
    await ask.waitFor()
    await ask.getByRole('button', { name: 'Cancel' }).click()
    expect(await page.locator('.vmove').count()).toBe(1)
    await page.keyboard.press('ControlOrMeta+k')
    expect(await page.getByRole('option', { name: /New board/ }).count()).toBe(0)
    await page.getByRole('option', { name: /Reset board/ }).click()
    await page.getByRole('alertdialog').waitFor()
    await page.getByRole('alertdialog').getByRole('button', { name: 'Cancel' }).click()
    expect(await grid(page).locator('.cell').count()).toBe(2)
    await page.close()
  }, 60_000)

  it('B4: a board with a variation and its annotation comes back whole, labels included', async () => {
    const page = await open('/?screen=analysis', { explorerSource: 'elite' })
    await twoMoves(page)
    await page.keyboard.press('ArrowLeft')
    await page.waitForTimeout(100)
    await explorer(page).locator('button.row').nth(1).click()
    const v = page.locator('.vmove').first()
    await v.waitFor()
    await v.locator('.vicon').waitFor({ timeout: 5000 })
    await v.click({ button: 'right' })
    await page.getByRole('textbox', { name: 'Comment' }).fill('Kept.')
    await page.getByRole('button', { name: 'Done' }).click()
    await page.waitForTimeout(300)
    await page.getByRole('button', { name: 'Games', exact: true }).first().click()
    await page.getByRole('button', { name: 'Analysis', exact: true }).first().click()
    await page.locator('.vmove').first().waitFor()
    expect(await page.locator('.vmove').first().locator('.vicon').count()).toBe(1)
    expect(await page.locator('.vcomment').first().innerText()).toBe('Kept.')
    await page.close()
  }, 60_000)

  it('B4: a variation cleared and played again never shows the old line\'s label first', async () => {
    const page = await open('/?screen=analysis', { explorerSource: 'elite' })
    await twoMoves(page)
    await page.keyboard.press('ArrowLeft')
    await page.waitForTimeout(100)
    await explorer(page).locator('button.row').nth(1).click()
    await page.locator('.vmove .vicon').first().waitFor({ timeout: 5000 })
    await page.keyboard.press('ControlOrMeta+k')
    await page.getByRole('option', { name: /Clear variations/ }).click()
    await expect.poll(() => page.locator('.vmove').count()).toBe(0)
    // another move from the same position: whatever shows on it is its own label (by its moves), never the old one's
    await page.keyboard.press('ArrowLeft')
    await explorer(page).locator('button.row').nth(2).click()
    const v = page.locator('.vmove').first()
    await v.waitFor()
    expect(await v.locator('.vicon').count()).toBe(0)
    await page.close()
  }, 60_000)

  it('B4: a move left before its label came gets it after coming back', async () => {
    const page = await open('/?screen=analysis', { explorerSource: 'elite' })
    await explorer(page).locator('button.row').first().click()
    await grid(page).locator('.cell').first().waitFor()
    // away at once, before the fake's answer (250 ms and 500 ms)
    await page.getByRole('button', { name: 'Games', exact: true }).first().click()
    await page.waitForTimeout(900)
    await page.getByRole('button', { name: 'Analysis', exact: true }).first().click()
    await grid(page).locator('.cell .mq').first().waitFor({ timeout: 5000 })
    await page.close()
  }, 40_000)
})
