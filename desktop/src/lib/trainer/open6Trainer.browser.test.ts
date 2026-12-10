/**
 * OPEN-6 D (DESIGN.md "OPEN-6" D5; T3Opening, T3Train): the opening's page without the line block and training with a move
 * list, in the browser harness (?state=trainer2: the Ruy Lopez as White from a copy, the Berlin Defense due since 30 Nov).
 * The list's states, the selected row naming Train this line, the options applying to Train this line only, the move list's
 * marks and look-back, the header per mode, the result line. Chromium by default, WebKit with ZUGZWANG_HARNESS_BROWSER=webkit.
 * Skipped without the private fixtures (review/ui_fixtures/, never published; ZUGZWANG_UI_FIXTURES overrides), which the
 * harness's sidecar reads for the lobby: the public tree has none (CLEAN-1 G3; COACH-3's Windows check, Gaps 4).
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
const ready =
  harnessBrowserInstalled() &&
  existsSync(resolve(desktop, 'harness', 'trainer2_fixtures.json')) &&
  existsSync(resolve(fixtures, 'fixtures.json'))
/** the Berlin Defense as the copy's sidecar extended it (trainer2_fixtures.json); White's moves are the even plies */
const BERLIN = 'e2e4 e7e5 g1f3 b8c6 f1b5 g8f6 e1g1 f8c5 c2c3 e8g8 d2d4 e5d4 c3d4 c5b6 d4d5 c6e7 b1c3 d7d6 h2h3'.split(' ')
const WHITE_MOVES = BERLIN.filter((_, i) => i % 2 === 0)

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

async function clickSquare(page: Page, sq: string) {
  const box = (await page.locator('cg-board:visible').first().boundingBox())!
  const s = box.width / 8
  await page.mouse.click(box.x + (sq.charCodeAt(0) - 97 + 0.5) * s, box.y + (7 - (Number(sq[1]) - 1) + 0.5) * s)
}
async function move(page: Page, uci: string) {
  await clickSquare(page, uci.slice(0, 2))
  await page.waitForTimeout(120)
  await clickSquare(page, uci.slice(2, 4))
}
const arrows = (page: Page) =>
  page.evaluate(() => [...document.querySelectorAll('svg.marks g.arrow')].map((g) => `${g.getAttribute('data-from')}${g.getAttribute('data-to')}`))
const yourTurn = (page: Page) => page.locator('aside .heading', { hasText: 'Your move' }).waitFor({ timeout: 10_000 })
const text = async (page: Page, sel: string) => (await page.locator(sel).first().innerText()).replace(/\s+/g, ' ').trim()
const runMoves = (page: Page) => text(page, '[data-testid="trainer-moves"]')

async function opening(page: Page) {
  await page.goto(base + '/?screen=trainer&state=trainer2')
  await page.getByRole('button', { name: /^Ruy Lopez/ }).first().click()
  await page.locator('.lines button').first().waitFor({ timeout: 15_000 })
}
async function selectRow(page: Page, name: string) {
  await page.locator('.lines button', { has: page.locator('.lnn', { hasText: new RegExp(`^${name}$`) }) }).click()
}

describe.skipIf(!ready)(`OPEN-6 D: the opening's page and training [${harnessBrowserName}]`, () => {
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

  it('the page: the name and colour switch at the head, the ⓘs, every line listed, a state only when not new', async () => {
    const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await opening(page)
    expect(await text(page, '[data-testid="opening-name"]')).toBe('Ruy Lopez')
    expect(await page.getByRole('radiogroup', { name: 'Colour' }).getByRole('radio', { name: 'White' }).getAttribute('aria-checked')).toBe('true')
    expect(await page.locator('aside:visible').getByText(/as White/).count()).toBe(0)                 // "as White" goes
    expect(await page.locator('.sec.sel').count()).toBe(0)                                     // the line block goes
    expect(await page.getByText('More options').count()).toBe(0)
    expect(await text(page, '[data-testid="cover-headline"]')).toMatch(/^\d+(\.\d)?% covered$/)
    expect(await page.getByTestId('level-info').getAttribute('title')).toMatch(/^Your level: /)
    expect(await page.getByTestId('lines-info').getAttribute('title')).toMatch(/^Each line runs past its name to the main theory/)
    expect(await text(page, '[data-testid="opening-next"]')).toBe('Next: Berlin Defense (due)')
    // every line, no "N more lines"
    const n = Number(await text(page, '.lsec .shr > .dim'))
    expect(n).toBe(19)
    expect(await page.locator('.lines li').count()).toBe(19)
    expect(await page.getByText(/more lines/).count()).toBe(0)
    // the states: Due with when; nothing for a new line
    const rows = await page.locator('.lines button').evaluateAll((bs) => bs.map((b) => [b.querySelector('.lnn')!.textContent, (b.querySelector('.lw')!.textContent ?? '').replace(/\s+/g, ' ').trim(), b.getAttribute('data-state')]))
    const berlin = rows.find((r) => r[0] === 'Berlin Defense')!
    expect(berlin.slice(1)).toEqual(['Due · since 30 Nov', 'due'])
    for (const r of rows.filter((x) => x[2] === 'new')) expect(r[1]).toBe('')
    // "Due" in the accent (P2)
    const dueColour = await page.locator('.lines button[data-state="due"] .lws').evaluate((e) => getComputedStyle(e).color)
    expect(dueColour).toBe('rgb(139, 143, 248)')
    await page.close()
  }, 60_000)

  it('the selected row names Train this line, outlined under the four options; the options are Train this line\'s only', async () => {
    const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await opening(page)
    await selectRow(page, 'Berlin Defense')
    expect(await text(page, '[data-testid="train-line"]')).toBe('Train this line · Berlin Defense')
    const on = page.locator('.lines button.on')
    expect(await on.evaluate((e) => getComputedStyle(e).boxShadow)).toContain('rgb(139, 143, 248)')   // the selected row's bar
    for (const g of ['Mode', 'Accept', 'Replies', 'Start']) expect(await page.getByRole('radiogroup', { name: g }).isVisible(), g).toBe(true)
    const [opts, btn] = await Promise.all([page.getByTestId('line-options').boundingBox(), page.getByTestId('train-line').boundingBox()])
    expect(btn!.y).toBeGreaterThanOrEqual(opts!.y + opts!.height - 1)                         // directly under them
    expect(await page.getByTestId('train-line').evaluate((e) => getComputedStyle(e).backgroundColor)).toBe('rgba(0, 0, 0, 0)')  // outlined
    await selectRow(page, 'Morphy Defense')
    expect(await text(page, '[data-testid="train-line"]')).toBe('Train this line · Morphy Defense')
    await page.getByRole('radio', { name: 'Learn', exact: true }).click()
    expect(await text(page, '[data-testid="train-line"]')).toBe('Learn this line · Morphy Defense')
    // Train this opening picks its own mode: the due Berlin is reviewed, whatever Mode and Accept say
    await page.getByRole('radio', { name: 'Any book move', exact: true }).click().catch(() => {})   // disabled under Learn: no effect
    await page.getByRole('button', { name: /^Train this opening/ }).click()
    await yourTurn(page)
    expect(await text(page, '[data-testid="training-header"] .thd')).toBe("Reviewing the Ruy Lopez You're on the Berlin Defense · due since 30 Nov")
    expect(await page.getByTestId('opening-training').count()).toBe(1)
    expect(await text(page, '[data-testid="opponent-strip"]')).toBe('Opponent Black')
    expect(await page.getByText('If clean').count()).toBe(0)                                     // the Mode / Line / If clean row goes
    // stopped, the line options are as the user left them (checker D, 1)
    await page.getByRole('button', { name: 'Stop', exact: true }).first().click()
    await page.getByTestId('line-options').waitFor()
    expect(await page.getByRole('radiogroup', { name: 'Mode' }).getByRole('radio', { name: 'Learn', exact: true }).getAttribute('aria-checked')).toBe('true')
    expect(await text(page, '[data-testid="train-line"]')).toMatch(/^Learn this line · /)
    expect(await page.getByRole('radiogroup', { name: 'Replies' }).getByRole('radio').first().getAttribute('title')).toMatch(/^For every line of this opening: /)
    await page.close()
  }, 60_000)

  it('a Train this opening run let go while its line is checked gives the options back', async () => {
    const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await page.goto(base + '/?screen=trainer&state=trainer2&linecheck=slow')
    await page.getByRole('button', { name: /^Ruy Lopez/ }).first().click()
    await page.locator('.lines button').first().waitFor({ timeout: 15_000 })
    await page.getByRole('radio', { name: 'Learn', exact: true }).click()
    await page.getByRole('button', { name: /^Train this opening/ }).click()
    await page.getByTestId('line-check').waitFor({ timeout: 5_000 })
    await selectRow(page, 'Morphy Defense')                                                      // lets the wait go
    await page.getByTestId('line-check').waitFor({ state: 'detached', timeout: 5_000 })
    expect(await page.getByRole('radiogroup', { name: 'Mode' }).getByRole('radio', { name: 'Learn', exact: true }).getAttribute('aria-checked')).toBe('true')
    expect(await text(page, '[data-testid="train-line"]')).toBe('Learn this line · Morphy Defense')
    await page.waitForTimeout(1_200)                                                             // past the check's end: nothing starts
    expect(await page.getByTestId('opening-training').count()).toBe(0)
    await page.close()
  }, 60_000)

  it('the move list: only the moves played, a wrong move red beside the line\'s, a hint marked, a click looks back, → comes back', async () => {
    const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await opening(page)
    await selectRow(page, 'Berlin Defense')
    await page.getByRole('radio', { name: 'This line only', exact: true }).click()
    await page.getByTestId('train-line').click()
    await yourTurn(page)
    expect(await text(page, '[data-testid="training-header"] .thd')).toBe("Testing the Ruy Lopez You're on the Berlin Defense · due since 30 Nov")
    expect(await page.getByTestId('trainer-moves').count()).toBe(0)                              // nothing played yet
    await move(page, 'a2a3')                                                                     // not the line
    await expect.poll(() => text(page, '.fb .fbt'), { timeout: 5000 }).toMatch(/a3 is not the line/)
    await page.keyboard.press('h')
    await expect.poll(() => arrows(page), { timeout: 5000 }).toEqual(['e2e4'])
    await move(page, 'e2e4')
    await yourTurn(page)
    await expect.poll(() => runMoves(page), { timeout: 5000 }).toBe('1. a3 e4hint e5')
    expect(await text(page, '[data-testid="move-wrong"]')).toBe('a3')
    expect(await page.getByTestId('move-wrong').evaluate((e) => getComputedStyle(e).color)).not.toBe(await page.locator('.tmoves .cell').first().evaluate((e) => getComputedStyle(e).color))
    expect(await page.getByTestId('move-hint').count()).toBe(1)
    // the position you move in: the opponent's last move, selected
    expect(await page.locator('.tmoves .cell[aria-selected="true"]').getAttribute('data-pos')).toBe('2')
    const pieces = () => page.locator('cg-board:visible piece').evaluateAll((ps) => ps.map((p) => p.className + (p as HTMLElement).style.transform).sort().join('|'))
    const atE5 = await pieces()
    await page.locator('.tmoves .cell[data-pos="1"]').click()
    expect(await page.locator('.tmoves .cell[aria-selected="true"]').getAttribute('data-pos')).toBe('1')
    await expect.poll(pieces).not.toBe(atE5)                                                    // the board shows the position after 1. e4
    await page.keyboard.press('ArrowRight')
    await expect.poll(pieces).toBe(atE5)
    expect(await page.locator('.tmoves .cell[aria-selected="true"]').getAttribute('data-pos')).toBe('2')
    await move(page, 'g1f3')
    await expect.poll(() => text(page, '.fb .fbt'), { timeout: 5000 }).toMatch(/Nf3 is in the line/)
    await page.close()
  }, 60_000)

  it('the result says when to review next; Learn uses the same list and says Learning', async () => {
    const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await opening(page)
    await page.getByRole('button', { name: /^Train this opening/ }).click()
    for (const m of WHITE_MOVES) {
      await yourTurn(page)
      await move(page, m)
    }
    await expect.poll(() => text(page, '[data-testid="run-schedule"]'), { timeout: 10_000 }).toBe('Clean: next review in 3 days (4 Dec).')
    expect(await runMoves(page)).toMatch(/^1\. e4 e5 2\. Nf3 Nc6 .* 10\. h3$/)
    await page.getByRole('button', { name: 'Stop', exact: true }).click()
    await selectRow(page, 'Morphy Defense')
    await page.getByRole('radio', { name: 'Learn', exact: true }).click()
    await page.getByTestId('train-line').click()
    await yourTurn(page)
    expect(await text(page, '[data-testid="training-header"] .thd')).toMatch(/^Learning the Ruy Lopez You're on the Morphy Defense · /)
    await move(page, 'e2e4')
    await yourTurn(page)
    expect(await runMoves(page)).toBe('1. e4 e5')
    await page.close()
  }, 90_000)
})
