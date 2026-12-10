/**
 * UX-1 C (shell): the shell's keyboard and overlay fixes, measured in the DOM at 1440 x 900 in the harness browser over the fake
 * sidecar: the command menu keeps its highlighted option in view, keeps Esc after a click on its chrome and gives focus back; the
 * shortcuts sheet's key labels stay clear of their words, Tab stays in it and focus comes back; Home's "Analyse a position" dialog gives
 * focus back; Home's "Import PGN" opens Games' Import PGN popover. Skipped when the browser or the private fixtures are not installed.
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
/** the focused element's accessible text: its aria-label or its text */
const focused = (page: Page) =>
  page.evaluate(() => {
    const a = document.activeElement as HTMLElement | null
    return a ? (a.getAttribute('aria-label') ?? a.textContent ?? '').trim().slice(0, 40) : ''
  })

describe.skipIf(!ready)(`UX-1 C shell [${harnessBrowserName}]`, () => {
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

  it('command menu: the highlighted option stays in view, Esc works after a click on a heading, focus goes back', async () => {
    const page = await open('/?screen=home')
    const search = page.locator('nav .search')
    await search.focus()
    await page.keyboard.press('Enter')
    const menu = page.getByRole('dialog', { name: 'Command menu' })
    await menu.waitFor()
    expect(await page.evaluate(() => document.activeElement?.getAttribute('aria-label'))).toBe('Search moves and actions')
    // a list taller than the menu's (the precondition), walked to its last option
    const n = await page.evaluate(() => {
      const l = document.querySelector('#cmd-list')!
      return { over: l.scrollHeight - l.clientHeight, options: l.querySelectorAll('[role=option]').length }
    })
    expect(n.over).toBeGreaterThan(0)
    for (let i = 0; i < n.options - 1; i++) await page.keyboard.press('ArrowDown')
    await page.waitForTimeout(100)
    const seen = await page.evaluate(() => {
      const l = document.querySelector('#cmd-list')!.getBoundingClientRect()
      const a = document.querySelector('#cmd-list [aria-selected=true]')!.getBoundingClientRect()
      return { top: a.top - l.top, bottom: l.bottom - a.bottom }
    })
    expect(seen.top).toBeGreaterThanOrEqual(-0.5)
    expect(seen.bottom).toBeGreaterThanOrEqual(-0.5)
    // a click on a group heading keeps the keys working
    await page.locator('#cmd-list .group').first().click()
    await page.keyboard.press('Escape')
    await expect.poll(() => menu.count()).toBe(0)
    expect(await page.evaluate(() => document.activeElement?.classList.contains('search'))).toBe(true)
    await page.close()
  }, 30_000)

  it("shortcuts sheet: every key label is clear of its words, Tab stays in the sheet, focus goes back on Esc", async () => {
    const page = await open('/?screen=home')
    await page.locator('nav .search').focus()
    await page.keyboard.press('?')
    const sheet = page.getByTestId('shortcuts-sheet')
    await sheet.waitFor()
    const overlaps = await page.evaluate(() =>
      [...document.querySelectorAll('[data-testid=shortcuts-sheet] .row')]
        .map((r) => {
          const k = r.querySelector('kbd')!.getBoundingClientRect()
          const s = r.querySelector('span')!.getBoundingClientRect()
          return { keys: r.querySelector('kbd')!.textContent, gap: s.left - k.right }
        })
        .filter((x) => x.gap < 4),
    )
    expect(overlaps).toEqual([])
    for (let i = 0; i < 3; i++) await page.keyboard.press('Tab')
    expect(await page.evaluate(() => !!document.activeElement?.closest('[data-testid=shortcuts-sheet]'))).toBe(true)
    await page.keyboard.press('Escape')
    await expect.poll(() => sheet.count()).toBe(0)
    expect(await page.evaluate(() => document.activeElement?.classList.contains('search'))).toBe(true)
    await page.close()
  }, 30_000)

  it("Home: \"Analyse a position\" (UX-2 32: was \"Analyse a game\") gives focus back when its dialog closes; \"Import PGN\" opens Games' Import PGN popover", async () => {
    const page = await open('/?screen=home')
    const analyse = page.getByRole('button', { name: 'Analyse a position' })
    await analyse.focus()
    await page.keyboard.press('Enter')
    const dialog = page.getByRole('dialog', { name: 'Analyse a position' })
    await dialog.waitFor()
    await page.keyboard.press('Escape')
    await expect.poll(() => dialog.count()).toBe(0)
    expect(await focused(page)).toBe('Analyse a position')
    await page.getByRole('button', { name: 'Import PGN' }).click()
    await page.getByRole('dialog', { name: 'Import PGN' }).waitFor({ timeout: 5_000 })
    expect(await page.locator('.games, [data-screen=games]').count() + (await page.getByRole('heading', { name: 'Games' }).count())).toBeGreaterThan(0)
    await page.close()
  }, 30_000)
})
