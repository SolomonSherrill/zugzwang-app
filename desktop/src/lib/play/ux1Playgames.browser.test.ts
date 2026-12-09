/**
 * UX-1 C (playgames): Play, Puzzles and Games' keyboard and state fixes, measured in the DOM at 1440 x 900 in the harness browser
 * over the fake sidecar: Games' sort menu takes the focus, moves with the arrows, closes on Esc and gives the focus back; the
 * Import PGN and Analyse a position popovers give the focus back to their buttons; a row's open button carries the row's full
 * text as its title; Play's "A friend" says when its list could not be fetched; a themed puzzle start whose count fails and a
 * puzzle whose attempt cannot be saved say so. Skipped when the browser or the private fixtures are not installed.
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

async function open(url: string): Promise<Page> {
  const page = await browser!.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 })
  await page.goto(base + url)
  await page.waitForTimeout(600)
  await page.evaluate(() => document.fonts.ready)
  return page
}
const sent = (page: Page, m: string) =>
  page.evaluate((x) => (window as unknown as { __harness: { requestLog: { method: string }[] } }).__harness.requestLog.filter((r) => r.method === x), m)
/** the focused element: its role, aria-checked and text */
const active = (page: Page) =>
  page.evaluate(() => {
    const a = document.activeElement as HTMLElement | null
    return { role: a?.getAttribute('role') ?? null, checked: a?.getAttribute('aria-checked') ?? null, text: (a?.textContent ?? '').trim() }
  })

describe.skipIf(!ready)(`UX-1 C playgames [${harnessBrowserName}]`, () => {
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

  it('Games (playgames#6): the sort menu takes the focus, ↑ / ↓ move, Esc and a choice give the focus back to its button', async () => {
    const page = await open('/?screen=games')
    await page.locator('.row .open').first().waitFor()
    const sortBtn = page.locator('.sortwrap > button')
    const menu = page.getByRole('menu', { name: 'Sort' })
    await sortBtn.click()
    await menu.waitFor()
    const first = await active(page)
    expect(first.role).toBe('menuitemradio')
    expect(first.checked).toBe('true')
    await page.keyboard.press('ArrowDown')
    const second = await active(page)
    expect(second.role).toBe('menuitemradio')
    expect(second.text).not.toBe(first.text)
    await page.keyboard.press('Escape')
    await expect.poll(() => menu.count()).toBe(0)
    expect(await page.evaluate(() => document.activeElement?.closest('.sortwrap') != null && document.activeElement?.getAttribute('aria-haspopup'))).toBe('menu')
    await page.keyboard.press('Enter')
    await menu.waitFor()
    await page.keyboard.press('ArrowDown')
    const picked = (await active(page)).text
    await page.keyboard.press('Enter')
    await expect.poll(() => menu.count()).toBe(0)
    expect((await active(page)).text).toBe(picked)
    expect(await page.evaluate(() => document.activeElement?.getAttribute('aria-haspopup'))).toBe('menu')
    await page.close()
  }, 30_000)

  it('Games (playgames#7, #1): Import PGN and Analyse a position give the focus back; a row\'s open button has the row\'s full text as its title', async () => {
    const page = await open('/?screen=games')
    await page.locator('.row .open').first().waitFor()
    for (const name of ['Import PGN', 'Analyse a position']) {
      await page.getByRole('button', { name, exact: true }).click()
      const dialog = page.getByRole('dialog', { name })
      await dialog.waitFor()
      await page.keyboard.press('Escape')
      await expect.poll(() => dialog.count()).toBe(0)
      expect((await active(page)).text).toBe(name)
    }
    const title = await page.locator('.row .open').first().getAttribute('title')
    expect(title).toMatch(/ – /)
    await page.close()
  }, 30_000)

  it("Play's \"A friend\" (playgames#3): a list that could not be fetched says so, with Try again, never \"No friends yet\"", async () => {
    const page = await open('/?screen=play&state=friends-list-fails')
    await page.getByRole('radiogroup', { name: 'Opponent' }).waitFor()
    await page.getByRole('radio', { name: 'A friend' }).click()
    await page.getByRole('heading', { name: 'New game against a friend' }).waitFor()
    const alert = page.getByRole('alert').filter({ hasText: 'Your friends could not be loaded' })
    await alert.waitFor()
    expect(await alert.textContent()).toContain('The friends server could not be reached.')
    expect(await page.getByText('No friends yet.').count()).toBe(0)
    await alert.getByRole('button', { name: 'Try again' }).click()
    await expect.poll(async () => (await sent(page, 'friends_list')).length).toBeGreaterThan(1)
    await page.close()
  }, 30_000)

  it('Puzzles (playgames#4): a themed start whose count fails says so, with Try again, and starts nothing', async () => {
    const page = await open('/?screen=puzzles&state=puzzles-count-fails')
    const start = page.getByRole('button', { name: /^Start rated/ })
    await start.waitFor()
    await page.locator('section[aria-labelledby="rated-h"] .chip').first().click()
    await start.click()
    await page.getByText('Puzzles could not be counted.').waitFor()
    expect(await page.getByText('database is locked').count()).toBeGreaterThan(0)
    expect(await sent(page, 'start_puzzle_session')).toEqual([])
    await page.close()
  }, 30_000)

  it('Puzzles (playgames#5): a puzzle given up whose attempt cannot be saved says so under the solution', async () => {
    const page = await open('/?screen=puzzles&state=puzzles-save-fails')
    await page.getByRole('button', { name: /^Start rated/ }).click()
    const view = page.getByRole('button', { name: 'View solution' })
    await expect.poll(() => view.isEnabled().catch(() => false), { timeout: 10_000 }).toBe(true)
    await view.click()
    const alert = page.getByRole('alert').filter({ hasText: 'This result could not be saved' })
    await alert.waitFor()
    expect(await alert.textContent()).toContain('database is locked')
    await page.close()
  }, 30_000)
})
