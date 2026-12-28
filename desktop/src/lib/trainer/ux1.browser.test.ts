/**
 * UX-1 C (DESIGN.md "UX-1"): the objective fixes on Openings and Coach, in the browser harness. Error states through
 * `?fail=<method>` (the harness answers that method with an error): a book call failing while training ends the wait with a
 * line saying so; a bookmark that did not save is not shown as saved; Review's error shows where its button is; Coach's
 * Practice panel and Your Spar games say when they could not be read; a Practice session that did not load says so. And:
 * ↵ starts Your repertoire's review (the Review button's hint), with no second trainer_lobby; the ⋯ menu's items are plain
 * buttons; the opening page's ⓘs are buttons; the skeleton holds until the tabs' data is in (the tab bar with it since UX-2, which keeps it in every state: ux2Trainer.browser.test.ts).
 * Chromium by default, WebKit with ZUGZWANG_HARNESS_BROWSER=webkit; skipped without the private fixtures.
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
const trainer2 = existsSync(resolve(desktop, 'harness', 'trainer2_fixtures.json'))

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

const sent = (page: Page, method: string) =>
  page.evaluate(
    (m) =>
      (window as unknown as { __harness: { requestLog: { method: string; params: Record<string, unknown> }[] } }).__harness.requestLog
        .filter((r) => r.method === m)
        .map((r) => r.params),
    method,
  )
async function openings(query: string, w = 1440, h = 940): Promise<Page> {
  const page = await browser!.newPage({ viewport: { width: w, height: h } })
  await page.goto(base + '/?screen=trainer&state=open6' + query)
  await page.getByTestId('repertoire').or(page.getByTestId('explore')).first().waitFor({ timeout: 15_000 })
  return page
}
async function clickSquare(page: Page, sq: string) {
  const box = (await page.locator('cg-board:visible').first().boundingBox())!
  const s = box.width / 8
  await page.mouse.click(box.x + (sq.charCodeAt(0) - 97 + 0.5) * s, box.y + (7 - (Number(sq[1]) - 1) + 0.5) * s)
}

describe.skipIf(!ready)(`UX-1 C: Openings and Coach [${harnessBrowserName}]`, () => {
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

  it('the ⋯ menu holds plain buttons, closed by Esc', async () => {
    const page = await openings('')
    await page.getByRole('button', { name: 'More for Ruy Lopez' }).click()
    expect(await page.getByRole('menuitem').count()).toBe(0)
    expect(await page.getByRole('menu').count()).toBe(0)
    expect(await page.locator('.menu').getByRole('button', { name: 'Remove' }).count()).toBe(1)
    await page.keyboard.press('Escape')
    expect(await page.locator('.menu').count()).toBe(0)
    await page.close()
  }, 60_000)

  it.skipIf(!trainer2)('↵ starts the review of the lines due, with no second trainer_lobby', async () => {
    const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await page.goto(base + '/?screen=trainer&state=trainer2')
    await page.getByTestId('due-today').waitFor({ timeout: 15_000 })
    const lobbies = (await sent(page, 'trainer_lobby')).length
    await page.locator('body').click({ position: { x: 5, y: 5 } })
    await page.keyboard.press('Enter')
    await expect.poll(() => sent(page, 'trainer_due').then((r) => r.length)).toBeGreaterThan(0)
    await page.getByTestId('training-header').waitFor({ timeout: 10_000 })
    expect((await sent(page, 'trainer_lobby')).length).toBe(lobbies)
    await page.close()
  }, 60_000)

  it("Review's error shows above the Due today strip, where its button is", async () => {
    const page = await openings('&fail=trainer_due')
    await page.getByTestId('due-today').getByRole('button', { name: /Review/ }).click()
    const err = page.locator('.fams main .err.top')
    await err.waitFor({ timeout: 8000 })
    expect(await err.innerText()).toMatch(/^Review could not start: harness: trainer_due failed/)
    const [e, d] = await Promise.all([err.boundingBox(), page.getByTestId('due-today').boundingBox()])
    expect(e!.y + e!.height).toBeLessThanOrEqual(d!.y)
    expect(e!.y).toBeLessThan(940)
    await page.close()
  }, 60_000)

  it('a bookmark that did not save goes back to not saved, with the error', async () => {
    const page = await openings('&fail=repertoire_save')
    await page.getByTestId('tab-explore').click()
    const name = await page.getByTestId('explore-card').filter({ has: page.locator('[data-testid="save"][aria-pressed="false"]') }).first().locator('.name').innerText()
    const card = page.getByTestId('explore-card').filter({ has: page.locator('.name', { hasText: new RegExp(`^${name}$`) }) })
    const save = card.getByTestId('save')
    expect(await save.getAttribute('aria-pressed')).toBe('false')
    await save.click()
    await expect.poll(() => page.locator('.fams main .err').last().innerText()).toMatch(/repertoire_save failed/)
    expect(await save.getAttribute('aria-pressed')).toBe('false')
    await page.close()
  }, 60_000)

  it('Explore: hovering a card lifts its text-3 labels to text-2 (never text-3 on selected)', async () => {
    const page = await openings('')
    await page.getByTestId('tab-explore').click()
    const card = page.getByTestId('explore-card').first()
    await card.hover()
    // DESIGN-1: hovers and arrivals now move on the motion tokens: read the colours once they have settled (finite animations only)
    await page.evaluate(() => Promise.all(document.getAnimations().filter((a) => a.effect?.getTiming().iterations !== Infinity).map((a) => a.finished.catch(() => {}))))
    const colours = await card.evaluate((c) => [getComputedStyle(c).backgroundColor, getComputedStyle(c.querySelector('.mv')!).color, getComputedStyle(c.querySelector('.foot .k')!).color])
    expect(colours).toEqual(['rgb(42, 43, 48)', 'rgb(161, 161, 170)', 'rgb(161, 161, 170)'])
    await page.close()
  }, 60_000)

  it('loading: the skeleton holds until the tabs have their data; the tab bar with it (UX-2: it stays in every state)', async () => {
    const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await page.goto(base + '/?screen=trainer&state=open6&latency=1500')
    await page.getByTestId('skeleton').waitFor({ timeout: 15_000 })
    expect(await page.getByRole('tablist', { name: 'Openings' }).isVisible()).toBe(true)
    // the lobby has answered and the tabs' data is asked for: still the skeleton, never a one-line placeholder
    await expect.poll(() => sent(page, 'repertoire').then((r) => r.length)).toBeGreaterThan(0)
    expect(await page.getByTestId('skeleton').count()).toBe(1)
    expect(await page.locator('.reading').count()).toBe(0)
    await page.getByTestId('repertoire').waitFor({ timeout: 15_000 })
    expect(await page.getByTestId('tab-repertoire').getAttribute('aria-selected')).toBe('true')
    await page.close()
  }, 60_000)

  it.skipIf(!trainer2)("the opening's ⓘs are buttons; a book call failing while training says so and ends the wait", async () => {
    const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await page.goto(base + '/?screen=trainer&state=trainer2&fail=book_moves,book_reply')
    await page.getByRole('button', { name: /^Ruy Lopez/ }).first().click()
    await page.locator('.lines button').first().waitFor({ timeout: 15_000 })
    expect(await page.getByTestId('level-info').evaluate((e) => e.tagName)).toBe('BUTTON')
    expect(await page.getByTestId('lines-info').evaluate((e) => e.tagName)).toBe('BUTTON')
    await page.getByTestId('lines-info').focus()
    await page.keyboard.press('Shift+Tab')
    await page.keyboard.press('Tab')
    expect(await page.evaluate(() => document.activeElement?.getAttribute('data-testid'))).toBe('lines-info')
    expect(await page.getByTestId('lines-info').evaluate((e) => getComputedStyle(e).outlineColor)).toBe('rgb(139, 143, 248)')
    await page.locator('.lines button', { has: page.locator('.lnn', { hasText: /^Berlin Defense$/ }) }).click()
    await page.getByRole('radiogroup', { name: 'Accept' }).getByRole('radio', { name: 'Popular moves' }).click()
    await page.getByRole('radiogroup', { name: 'Start' }).getByRole('radio', { name: 'Line start' }).click()
    await page.getByTestId('train-line').click()
    const fb = page.locator('aside .fb')
    await page.waitForTimeout(1500)
    if (!(await fb.count())) {
      // the user's move first: the book is asked whether it is a book move
      await page.locator('aside .heading', { hasText: 'Your move' }).waitFor({ timeout: 10_000 })
      await clickSquare(page, 'd2')
      await page.waitForTimeout(120)
      await clickSquare(page, 'd3')
    }
    await expect.poll(() => fb.innerText()).toMatch(/The book could not be read: harness: book_(moves|reply) failed/)
    expect(await page.locator('aside .heading').innerText()).not.toMatch(/The book is replying/)
    await page.close()
  }, 60_000)

  it('Coach: Practice and Your Spar games say when they could not be read', async () => {
    const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await page.goto(base + '/?screen=coach&fail=practice_status,spar_setup')
    const practice = page.getByTestId('coach-practice')
    await expect.poll(() => practice.innerText(), { timeout: 15_000 }).toMatch(/Practice could not be read: harness: practice_status failed/)
    expect(await practice.innerText()).not.toMatch(/Reading your practice/)
    const games = page.getByTestId('spar-games')
    await expect.poll(() => games.innerText()).toMatch(/Your Spar games could not be read\./)
    expect(await games.innerText()).not.toMatch(/No Spar games yet/)
    await page.close()
  }, 60_000)

  it("Coach: a Practice session that did not load says so (not \"This position could not be judged\")", async () => {
    const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await page.goto(base + '/?screen=coach&fail=practice_session')
    await page.getByRole('button', { name: 'Start practice' }).click()
    const err = page.locator('.prompt .empty')
    await expect.poll(() => err.innerText(), { timeout: 10_000 }).toMatch(/Today's practice could not be read\./)
    expect(await err.innerText()).not.toMatch(/could not be judged/)
    await page.close()
  }, 60_000)
})
