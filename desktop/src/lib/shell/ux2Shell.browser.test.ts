/**
 * UX-2 B shell (review/scratch/ux2/fixes-shell.md; the read's items 32-44): Home and the shell, measured in the DOM at 1440 x 900 in the
 * harness browser over the fake sidecar. Each test fails on the code before UX-2 (the branch's start). Skipped when the browser or the
 * private fixtures are not installed.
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

async function open(url: string, opts: { hints?: boolean } = {}): Promise<Page> {
  const page = await browser!.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 })
  if (opts.hints) await page.addInitScript(() => localStorage.setItem('zugzwang-hints', JSON.stringify({ on: true, seen: [] })))
  await page.goto(base + url)
  await page.waitForTimeout(600)
  await page.evaluate(() => document.fonts.ready)
  return page
}
const css = (page: Page, sel: string, prop: string) =>
  page.locator(sel).first().evaluate((e, p) => getComputedStyle(e).getPropertyValue(p), prop)
/** Tab (or Shift+Tab) n times; how many stops landed outside `scope` */
async function stopsOutside(page: Page, scope: string, n: number, shift = false): Promise<number> {
  let out = 0
  for (let i = 0; i < n; i++) {
    await page.keyboard.press(shift ? 'Shift+Tab' : 'Tab')
    if (!(await page.evaluate((s) => !!document.activeElement?.closest(s), scope))) out++
  }
  return out
}
const NOTICES = '[data-testid="hint"], .update, .relabel'

describe.skipIf(!ready)(`UX-2 B shell [${harnessBrowserName}]`, () => {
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

  it('32, 39: Home\'s button is "Analyse a position" (the dialog it opens); the primary button\'s hover is --primary-hover', async () => {
    const page = await open('/?screen=home')
    const actions = page.locator('header .actions')
    expect(await actions.getByRole('button', { name: 'Analyse a position' }).count()).toBe(1)
    expect(await actions.getByRole('button', { name: 'Analyse a game' }).count()).toBe(0)
    await actions.getByRole('button', { name: 'Analyse a position' }).click()
    await page.getByRole('dialog', { name: 'Analyse a position' }).waitFor()
    await page.keyboard.press('Escape')
    const primary = actions.locator('button.btn.primary')
    const rest = await primary.evaluate((e) => getComputedStyle(e).backgroundColor)
    await primary.hover()
    await page.waitForTimeout(250)
    expect(rest).toBe('rgb(237, 237, 239)')
    expect(await primary.evaluate((e) => getComputedStyle(e).backgroundColor)).toBe('rgb(201, 201, 207)')
    await page.close()
  }, 60_000)

  it('33: a latest game that cannot be read says "Board unavailable" in place of the mini board', async () => {
    const page = await open('/?screen=home&fail=get_game')
    await expect.poll(() => page.getByTestId('mini-fail').count(), { timeout: 10_000 }).toBe(1)
    expect(await page.getByTestId('mini-fail').textContent()).toBe('Board unavailable')
    expect(await page.locator('.card.latest .mini-ph').count()).toBe(0)
    await page.close()
  }, 60_000)

  it("34: ⌘K's highlighted row and a selected segment fill with --selected; the row's key hint keeps a border that shows", async () => {
    const page = await open('/?screen=home')
    await page.keyboard.press('Meta+k')
    const row = page.locator('[role="option"][aria-selected="true"]')
    await row.waitFor()
    const bg = await row.evaluate((e) => getComputedStyle(e).backgroundColor)
    expect(bg).toBe('rgb(42, 43, 48)')
    const kbd = await row.locator('kbd').evaluate((e) => getComputedStyle(e).borderTopColor)
    expect(kbd).toBe('rgb(52, 53, 59)')
    expect(kbd).not.toBe(bg)
    await page.keyboard.press('Escape')
    await page.close()
    const ins = await open('/?screen=review&game=main&ply=8')
    await ins.getByRole('tab', { name: 'Moves' }).click()
    const seg = ins.locator('[data-testid="review-pane-switch"] [aria-checked="true"]').first()
    await seg.waitFor({ timeout: 15_000 })
    expect(await seg.evaluate((e) => getComputedStyle(e).backgroundColor)).toBe('rgb(42, 43, 48)')
    await ins.close()
  }, 60_000)

  it('36: the welcome panel is a border on --bg, not filled', async () => {
    const page = await open('/?state=welcome')
    await page.getByTestId('welcome-form').waitFor({ timeout: 15_000 })
    expect(await css(page, '[data-testid="welcome-form"]', 'background-color')).toBe('rgba(0, 0, 0, 0)')
    expect(await css(page, '[data-testid="welcome-form"]', 'border-top-color')).toBe('rgb(34, 35, 39)')
    await page.close()
  }, 60_000)

  it('37: a top banner starts its entrance where it ends horizontally (centred), it does not slide in from the side', async () => {
    const page = await open('/?screen=friend&friend=maxk&fail=friends_game')
    await page.evaluate(() => {
      new MutationObserver((_, o) => {
        const el = document.querySelector('.backend-banner')
        if (!el) return
        o.disconnect()
        const a = el.getAnimations()[0]
        if (!a) return
        a.pause()
        a.currentTime = 0
        const r = el.getBoundingClientRect()
        ;(window as unknown as { __start: number }).__start = r.left + r.width / 2
        a.play()
      }).observe(document.body, { childList: true, subtree: true })
    })
    await page.getByRole('button', { name: 'Analyse' }).first().click()
    const banner = page.locator('.backend-banner')
    await banner.waitFor()
    await page.waitForTimeout(400)
    const start = await page.evaluate(() => (window as unknown as { __start?: number }).__start)
    const end = await banner.evaluate((e) => { const r = e.getBoundingClientRect(); return r.left + r.width / 2 })
    expect(start).toBeDefined()
    expect(Math.abs(start! - end)).toBeLessThan(1)
    await page.close()
  }, 60_000)

  it('38, 44: the update notice is outlined in --border-strong and its buttons are ui/Button', async () => {
    const page = await open('/?screen=home&update=offer')
    const n = page.locator('.update')
    await n.waitFor()
    expect(await n.evaluate((e) => getComputedStyle(e).borderTopColor)).toBe('rgb(52, 53, 59)')
    expect(await n.getByRole('button', { name: 'Update and restart' }).getAttribute('class')).toMatch(/\bbtn primary\b/)
    expect(await n.getByRole('button', { name: 'Later' }).getAttribute('class')).toMatch(/\bbtn quiet sm\b/)
    await page.close()
  }, 60_000)

  it('40: after "Analysis could not start" the button is back and the count is read again', async () => {
    const page = await open('/?screen=home&fail=analyze_pending')
    const btn = page.locator('.continue').getByRole('button')
    const label = async () => (await btn.textContent())?.trim()
    await expect.poll(label, { timeout: 10_000 }).toBe('Analyse now')
    const syncReads = () =>
      page.evaluate(() => (window as unknown as { __harness: { requestLog: { method: string }[] } }).__harness.requestLog.filter((r) => r.method === 'sync_status').length)
    const before = await syncReads()
    await btn.click()
    await page.locator('.continue .err').waitFor()
    await expect.poll(label).toBe('Analyse now')
    expect(await btn.isEnabled()).toBe(true)
    await expect.poll(syncReads).toBe(before + 1)
    await page.close()
  }, 60_000)

  it("41: Home's Analyse a position and Games' Import PGN and Analyse a position are modal: Tab and Shift+Tab stay inside, Esc and a click outside close, the focus comes back", async () => {
    const home = await open('/?screen=home')
    const opener = home.locator('header .actions').getByRole('button', { name: 'Analyse a position' })
    await opener.focus()
    await home.keyboard.press('Enter')
    const dialog = home.getByRole('dialog', { name: 'Analyse a position' })
    await dialog.waitFor()
    expect(await dialog.getAttribute('aria-modal')).toBe('true')
    const scope = '[role="dialog"][aria-label="Analyse a position"]'
    expect(await stopsOutside(home, scope, 12)).toBe(0)
    expect(await stopsOutside(home, scope, 8, true)).toBe(0)
    // a Tab from the page itself (nothing focused) comes back into the dialog
    await home.evaluate(() => (document.activeElement as HTMLElement | null)?.blur())
    expect(await stopsOutside(home, scope, 1)).toBe(0)
    await home.keyboard.press('Escape')
    await expect.poll(() => dialog.count()).toBe(0)
    expect(await home.evaluate(() => document.activeElement?.textContent?.trim())).toBe('Analyse a position')
    await opener.click()
    await dialog.waitFor()
    await home.mouse.click(1400, 880)
    await expect.poll(() => dialog.count()).toBe(0)
    await home.close()

    const games = await open('/?screen=games')
    for (const name of ['Import PGN', 'Analyse a position']) {
      const btn = games.locator('header button', { hasText: name }).first()
      await btn.waitFor({ timeout: 15_000 })
      await btn.click()
      const d = games.getByRole('dialog', { name })
      await d.waitFor()
      expect(await d.getAttribute('aria-modal')).toBe('true')
      const sc = `[role="dialog"][aria-label="${name}"]`
      expect(await stopsOutside(games, sc, 12)).toBe(0)
      expect(await stopsOutside(games, sc, 8, true)).toBe(0)
      await games.keyboard.press('Escape')
      await expect.poll(() => d.count()).toBe(0)
      expect(await games.evaluate(() => document.activeElement?.textContent?.trim())).toContain(name)
    }
    await games.close()
  }, 90_000)

  it('43: the three bottom notices sit in one column, none over another, newest last; every one under a modal', async () => {
    const page = await open('/?screen=insights&relabel=running&update=offer', { hints: true })
    await expect.poll(() => page.locator(NOTICES).count(), { timeout: 15_000 }).toBe(3)
    await page.waitForTimeout(300)
    const boxes = await page.evaluate((sel) =>
      [...document.querySelectorAll<HTMLElement>(sel)].map((e) => {
        const r = e.getBoundingClientRect()
        return { l: r.left, t: r.top, r: r.right, b: r.bottom, order: Number(getComputedStyle(e).order) }
      }), NOTICES)
    for (let i = 0; i < boxes.length; i++)
      for (let j = i + 1; j < boxes.length; j++) {
        const a = boxes[i], b = boxes[j]
        const w = Math.min(a.r, b.r) - Math.max(a.l, b.l), h = Math.min(a.b, b.b) - Math.max(a.t, b.t)
        expect(w > 0 && h > 0, `notices ${i} and ${j} intersect (${w} x ${h})`).toBe(false)
      }
    // newest last: the higher the order (later shown), the lower on the screen
    const byOrder = [...boxes].sort((a, b) => a.order - b.order)
    for (let i = 1; i < byOrder.length; i++) expect(byOrder[i].t).toBeGreaterThan(byOrder[i - 1].t)
    // a modal over them: at each notice's centre the scrim or the sheet is painted, not the notice
    await page.locator('nav .search').first().focus()
    await page.keyboard.press('Shift+Slash')
    await page.getByTestId('shortcuts-sheet').waitFor()
    const onTop = await page.evaluate((sel) =>
      [...document.querySelectorAll<HTMLElement>(sel)].map((e) => {
        const r = e.getBoundingClientRect()
        const t = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2)
        return !!t && e.contains(t)
      }), NOTICES)
    expect(onTop).toEqual([false, false, false])
    await page.close()
  }, 60_000)

  it("44: the relabel banner's Dismiss idles in --text-2 and lights up; the frame meter is in Geist; the sheet casts the shared shadow", async () => {
    const page = await open('/?screen=home&relabel=done')
    const x = page.locator('.relabel button', { hasText: 'Dismiss' })
    await x.waitFor({ timeout: 10_000 })
    expect(await x.evaluate((e) => getComputedStyle(e).color)).toBe('rgb(161, 161, 170)')
    await x.hover()
    expect(await x.evaluate((e) => getComputedStyle(e).color)).toBe('rgb(237, 237, 239)')
    await page.mouse.move(2, 2)
    await page.locator('nav .search').first().focus()
    await page.keyboard.press('`')
    await page.getByTestId('frame-meter').waitFor()
    expect(await css(page, '[data-testid="frame-meter"]', 'font-family')).toMatch(/^Geist/)
    await page.keyboard.press('Shift+Slash')
    await page.getByTestId('shortcuts-sheet').waitFor()
    expect(await css(page, '[data-testid="shortcuts-sheet"]', 'box-shadow')).toBe('rgba(0, 0, 0, 0.5) 0px 16px 40px 0px')
    await page.close()
  }, 60_000)
})
