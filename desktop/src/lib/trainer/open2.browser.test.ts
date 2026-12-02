/**
 * OPEN-2 C (DESIGN.md "OPEN-2"): Learn, Test and Review in the trainer, in the browser harness with the fake schedule
 * (harness/open2Harness.ts, ?state=open2: the recorded Scandinavian lines, three due, on a fixed day). The rule itself is
 * tested in Python (tests/test_open_schedule.py) and the words in open2Model.test.ts; here: Learn's two passes (pass 2
 * only after pass 1 ends; the arrows; a wrong move shown then replayed), a Test's result, Review's oldest-first queue,
 * and Home's count against the lobby's. Chromium by default, WebKit with ZUGZWANG_HARNESS_BROWSER=webkit; skipped
 * without the private fixtures.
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

async function clickSquare(page: Page, sq: string, black = false) {
  const box = (await page.locator('cg-board:visible').first().boundingBox())!
  const s = box.width / 8
  const f = sq.charCodeAt(0) - 97
  const r = Number(sq[1]) - 1
  await page.mouse.click(box.x + (black ? 7 - f + 0.5 : f + 0.5) * s, box.y + (black ? r + 0.5 : 7 - r + 0.5) * s)
}
async function move(page: Page, uci: string, black = false) {
  await clickSquare(page, uci.slice(0, 2), black)
  await page.waitForTimeout(120)
  await clickSquare(page, uci.slice(2, 4), black)
}
/** the board's arrows, as from-to */
const arrows = (page: Page) =>
  page.evaluate(() => [...document.querySelectorAll('svg.marks g.arrow')].map((g) => `${g.getAttribute('data-from')}${g.getAttribute('data-to')}`))
/** the feedback line's text, as read (its parts are flex items, so innerText breaks it into lines) */
const fb = (page: Page) =>
  page.locator('.fb .fbt').evaluate((e) => (e.textContent ?? '').replace(/\s+/g, ' ').trim())
const yourTurn = (page: Page) => page.locator('aside .heading', { hasText: 'Your move' }).waitFor({ timeout: 10_000 })
const sent = (page: Page, method: string) =>
  page.evaluate(
    (m) =>
      (window as unknown as { __harness: { requestLog: { method: string; params: Record<string, unknown> }[] } }).__harness.requestLog
        .filter((r) => r.method === m)
        .map((r) => r.params),
    method,
  )
/** layout by code: nothing in the page scrolls sideways, and the trainer's column holds its rows */
async function layout(page: Page) {
  return page.evaluate(() => {
    const out: string[] = []
    for (const el of document.querySelectorAll<HTMLElement>('main, aside, .scroll, .list, .lines, .queue, .due, .continue'))
      if (el.scrollWidth > el.clientWidth + 1) out.push(`${el.className || el.tagName}: scrollWidth ${el.scrollWidth} > ${el.clientWidth}`)
    const aside = document.querySelector('aside[aria-label="Trainer"]')?.getBoundingClientRect()
    if (aside)
      for (const el of document.querySelectorAll<HTMLElement>('aside[aria-label="Trainer"] :is(.lines button, .queue li, .sec)')) {
        const r = el.getBoundingClientRect()
        if (r.width && (r.left < aside.left - 0.5 || r.right > aside.right + 0.5)) out.push(`${el.className}: [${r.left}, ${r.right}] outside the column [${aside.left}, ${aside.right}]`)
      }
    if (document.documentElement.scrollWidth > window.innerWidth) out.push(`page scrollWidth ${document.documentElement.scrollWidth}`)
    return out
  })
}

async function open(page: Page, family = /^Scandinavian Defense/) {
  await page.goto(base + '/?screen=trainer&state=open2')
  await page.getByRole('button', { name: family }).first().click()
  await page.locator('.lines button').first().waitFor()
}

describe.skipIf(!ready)(`OPEN-2: Learn, Test, Review [${harnessBrowserName}]`, () => {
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

  it('the lobby: the due count with Review (OPEN-6: Your repertoire\'s Due today); the lines\' states and next due dates', async () => {
    const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await page.goto(base + '/?screen=trainer&state=open2')
    await expect.poll(() => page.getByTestId('due-today').innerText(), { timeout: 10_000 }).toMatch(/Due today\s+3 lines: Scandinavian Defense \(/)
    const row = page.getByRole('button', { name: /^Scandinavian Defense/ }).first()
    expect(await layout(page)).toEqual([])
    await row.click()
    await page.locator('.lines button').first().waitFor()
    await page.getByRole('button', { name: 'Black', exact: true }).click()
    const states = await page.locator('.lines .lw').allInnerTexts()
    expect(states.slice(0, 5).map((s) => s.replace(/\s+/g, ' ').trim())).toEqual([
      // OPEN-6 D1 (T3Opening): a row shows its state only when not new; Due with when; every line listed
      'Due · since 28 Nov', 'Due · today', '', 'Learning', 'Learned',
    ])
    expect(states.length).toBe(await page.locator('.lines li').count())
    // the dates the line block said are in each row's tooltip
    const titles = await page.locator('.lines button').evaluateAll((bs) => bs.slice(0, 5).map((b) => b.getAttribute('title')!.split('\n').at(-1)))
    expect(titles).toEqual(['As Black: Due since 28 Nov', 'As Black: Due today', 'As Black: New: not learned or tested yet',
      expect.stringMatching(/^As Black: Learning, next due in 3 days/), expect.stringMatching(/^As Black: Learned, next due on 15 Dec/)])
    expect(await layout(page)).toEqual([])
    await page.close()
  }, 60_000)

  it('Learn: pass 1 shows each move; pass 2 starts only after pass 1 ends, with no arrows; a wrong move is shown, then replayed', async () => {
    const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await open(page)
    // line 1, as White (new in that colour): 1. e4 d5 2. exd5 Qxd5 3. Nc3 Qa5
    await page.getByRole('button', { name: 'Learn', exact: true }).click()
    await page.getByRole('button', { name: 'White', exact: true }).click()
    expect(await page.getByRole('button', { name: 'Popular moves', exact: true }).isDisabled()).toBe(true)
    // Start and Accept: Learn's own (TRAINER-2 B5: the Replies row is the opening's own, At your level / Main line; Replies
    // and Start are under More options, T2Opening drawing three options)
    for (const b of ['Move 1', 'Line start', 'This line only'])
      expect(await page.getByRole('button', { name: b, exact: true }).isDisabled(), b).toBe(true)
    expect(await page.getByRole('button', { name: 'Move 1', exact: true }).getAttribute('aria-pressed')).toBe('true')
    await page.getByRole('button', { name: /Learn this line/ }).click()
    await yourTurn(page)
    expect(await page.locator('.below').innerText()).toMatch(/Pass 1 of 2/)
    expect(await arrows(page)).toEqual(['e2e4'])
    expect(await fb(page)).toMatch(/1\. e4 is the line's next move\. Play it\./)
    await move(page, 'g1f3')                                     // not the line: refused, the arrow stays
    await expect.poll(() => fb(page), { timeout: 10_000 }).toMatch(/Nf3 is not the line/)
    expect(await arrows(page)).toEqual(['e2e4'])
    await move(page, 'e2e4')
    await yourTurn(page)
    expect(await arrows(page)).toEqual(['e4d5'])
    await move(page, 'e4d5')
    await yourTurn(page)
    expect(await arrows(page)).toEqual(['b1c3'])
    expect(await page.locator('body').innerText()).not.toMatch(/Pass 2 of 2/)   // not before pass 1's last move
    await move(page, 'b1c3')
    await expect.poll(() => fb(page), { timeout: 5000 }).toMatch(/Pass 1 done/)
    await expect.poll(() => page.locator('.below').innerText(), { timeout: 5000 }).toMatch(/Pass 2 of 2/)
    await yourTurn(page)
    expect(await arrows(page)).toEqual([])                      // from memory: nothing shown
    await move(page, 'e2e4')
    await yourTurn(page)
    expect(await arrows(page)).toEqual([])
    await move(page, 'd2d4')                                     // wrong: shown, then replayed
    await expect.poll(() => fb(page), { timeout: 10_000 }).toMatch(/d4 is not the line\. The line plays 2\. exd5: play it\./)
    expect(await arrows(page)).toEqual(['e4d5'])
    await move(page, 'e4d5')
    await yourTurn(page)
    expect(await arrows(page)).toEqual([])
    await move(page, 'b1c3')
    await page.getByText('Both passes done').waitFor()
    await expect.poll(() => page.getByTestId('run-schedule').innerText(), { timeout: 10_000 }).toBe('Learning, due tomorrow: its first test shows whether it stuck.')
    const runs = await sent(page, 'trainer_run')
    expect(runs).toEqual([{ eco: 'B01', name: 'Scandinavian Defense: Main Line', color: 'white', mode: 'learn', moves: 3, errors: 1, hints: 0, ended: 'line_end' }])
    expect(await sent(page, 'trainer_attempt')).toEqual([])          // Learn is not a Test run in ruling 18's record
    expect(await layout(page)).toEqual([])
    await page.close()
  }, 60_000)

  it('Learn on a learned line brings it to tomorrow and lengthens nothing', async () => {
    const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await open(page)
    await page.getByRole('button', { name: 'Black', exact: true }).click()
    await page.locator('.lines button').nth(4).click()         // Valencian: Learned, due 15 Dec, 14 days
    await page.getByRole('button', { name: 'Learn', exact: true }).click()
    await page.getByRole('button', { name: /Learn this line/ }).click()
    for (const pass of [1, 2]) {
      for (const uci of ['d7d5', 'd8d5', 'd5d8']) {
        await yourTurn(page)
        if (pass === 1) expect(await arrows(page)).toEqual([uci])
        await move(page, uci, true)
      }
    }
    await page.getByText('Both passes done').waitFor()
    await expect.poll(() => page.getByTestId('run-schedule').innerText(), { timeout: 10_000 }).toBe("Learned, next review tomorrow. Learn never moves a line's date later.")
    await page.close()
  }, 60_000)

  it('Test: a miss brings the line back tomorrow; a clean run on its date lengthens it', async () => {
    const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await open(page)
    await page.getByRole('button', { name: 'Black', exact: true }).click()
    await page.getByRole('button', { name: 'This line only', exact: true }).click()
    // line 1: due since 28 Nov (3 days); one wrong move
    await page.getByRole('button', { name: /Train this line/ }).click()
    await yourTurn(page)
    await move(page, 'e7e5', true)
    await expect.poll(() => fb(page), { timeout: 10_000 }).toMatch(/is not the line/)
    for (const uci of ['d7d5', 'd8d5', 'd5a5']) {
      await yourTurn(page)
      await move(page, uci, true)
    }
    await page.getByText('Line finished').waitFor()
    await expect.poll(() => page.getByTestId('run-schedule').innerText(), { timeout: 10_000 }).toBe('1 wrong move: the line comes back tomorrow.')
    // line 2: due today at 7 days; clean, so 14 days: Learned
    await page.getByRole('button', { name: 'Next line' }).click()
    for (const uci of ['d7d5', 'd8d5', 'd5a5', 'g8f6']) {
      await yourTurn(page)
      await move(page, uci, true)
    }
    await page.getByText('Line finished').waitFor()
    await expect.poll(() => page.getByTestId('run-schedule').innerText(), { timeout: 10_000 }).toBe('Clean: next review on 15 Dec. Learned.')
    const runs = (await sent(page, 'trainer_run')).map((r) => [r.mode, r.errors, r.hints, r.accept])
    expect(runs).toEqual([['test', 1, 0, 'line'], ['test', 0, 0, 'line']])
    await page.close()
  }, 60_000)

  it('Review: the due lines one after another, the oldest due first, in their colours; Home\'s count is the lobby\'s', async () => {
    const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await page.goto(base + '/?screen=home&state=open2')
    await expect.poll(() => page.getByTestId('home-due').innerText(), { timeout: 10_000 }).toMatch(/3 lines due for review/)
    expect(await layout(page)).toEqual([])
    await page.getByTestId('home-due').getByRole('button', { name: 'Review' }).click()
    await expect.poll(() => page.locator('header .title').innerText(), { timeout: 10_000 }).toMatch(/^Review, 1 of 3: Scandinavian Defense, Main Line$/)
    const queue = await page.getByTestId('review-queue').locator('li').allInnerTexts()
    expect(queue.map((q) => q.replace(/\s+/g, ' ').trim())).toEqual([
      'Main Line Black since 28 Nov',
      'Main Line, Mieses Variation Black today',
      'Blackburne Gambit White today',
    ])
    expect(await layout(page)).toEqual([])
    for (const uci of ['d7d5', 'd8d5', 'd5a5']) {
      await yourTurn(page)
      await move(page, uci, true)
    }
    await page.getByText('Line finished').waitFor()
    await expect.poll(() => page.getByTestId('run-schedule').innerText(), { timeout: 10_000 }).toBe('Clean: next review on 8 Dec.')               // 3 days → 7
    await page.getByRole('button', { name: 'Next due line' }).click()
    await expect.poll(() => page.locator('header .title').innerText(), { timeout: 10_000 }).toMatch(/^Review, 2 of 3: /)
    expect((await sent(page, 'trainer_run')).map((r) => [r.mode, r.name, r.color])).toEqual([
      ['review', 'Scandinavian Defense: Main Line', 'black'],
    ])
    // after one review, in the same page (the fake schedule kept): the lobby and Home both count two, as trainer_due does
    await page.locator('header .back').click()
    await expect.poll(() => page.getByTestId('due-today').innerText(), { timeout: 10_000 }).toMatch(/Due today\s+2 lines: /)
    // the lobby's own Review: the queue again, oldest due first, the reviewed line gone
    await page.getByTestId('due-today').getByRole('button', { name: 'Review' }).click()
    await expect.poll(() => page.locator('header .title').innerText(), { timeout: 10_000 }).toMatch(/^Review, 1 of 2: Scandinavian Defense, Main Line, Mieses Variation$/)
    await page.locator('button.item', { hasText: /^Home$/ }).click()
    await expect.poll(() => page.getByTestId('home-due').innerText(), { timeout: 10_000 }).toMatch(/\b2 lines due for review/)
    const due = await page.evaluate(() =>
      (window as unknown as { __harness: { requestLog: { method: string }[] } }).__harness.requestLog.filter((r) => r.method === 'trainer_due').length)
    expect(due).toBeGreaterThanOrEqual(3)                         // Home, Review from Home, Review from the lobby
    await page.close()
  }, 90_000)
})
