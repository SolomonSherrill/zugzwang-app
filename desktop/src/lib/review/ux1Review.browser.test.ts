/**
 * UX-1 C, area review (DESIGN.md "UX-1"; review/scratch/ux1/fixes-review.md): the keyboard and focus fixes, in the browser
 * harness over the fake sidecar. Review's header popovers are mutually exclusive, close on Esc wherever the focus is and give
 * the focus back to their button (review#1, #18); the depth menu is one Tab stop with arrow keys (review#23); Analysis's confirmation keeps Tab inside it and gives the
 * focus back (review#19). Chromium by default, WebKit with ZUGZWANG_HARNESS_BROWSER=webkit.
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

async function openReview(): Promise<Page> {
  const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
  await page.goto(`${base}/?screen=review&game=main&ply=40`)
  await page.getByRole('tab', { name: 'Report' }).waitFor()
  await page.waitForFunction(() => /\d+ of \d+/.test(document.querySelector('.nav .where')?.textContent ?? ''))
  await page.locator('header .actions').getByRole('button', { name: 'Analyse again' }).waitFor()
  await page.waitForFunction(() => !document.querySelector('header .actions button[aria-haspopup="dialog"]')?.hasAttribute('disabled'))
  return page
}
async function openAnalysis(): Promise<Page> {
  const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
  await page.addInitScript(() => localStorage.setItem('zugzwang.prefs', JSON.stringify({ explorerSource: 'elite' })))
  await page.goto(base + '/?screen=analysis')
  await page.locator('cg-board:visible').first().waitFor()
  await page.waitForTimeout(300)
  return page
}
const focused = (page: Page) => page.evaluate(() => (document.activeElement?.textContent ?? '').trim())
const focusedLabel = (page: Page) => page.evaluate(() => document.activeElement?.getAttribute('aria-label') ?? '')

describe.skipIf(!ready)(`UX-1 C review: keyboard and focus [${harnessBrowserName}]`, () => {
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

  it('review#1, #18: the depth menu and ··· close each other; Esc closes the depth menu wherever the focus is, and gives the focus back', async () => {
    const page = await openReview()
    const actions = page.locator('header .actions')
    const again = actions.getByRole('button', { name: 'Analyse again' })
    const more = actions.getByRole('button', { name: 'More actions' })
    const depth = page.getByRole('dialog', { name: 'Analyse again' })
    const menu = page.locator('header .over[role="menu"]')
    await again.click()
    await depth.waitFor()
    await more.click()
    await menu.waitFor()
    expect(await depth.count()).toBe(0)
    await again.click()
    await depth.waitFor()
    expect(await menu.count()).toBe(0)
    // Esc inside the menu: closed, the focus back on Analyse again
    await page.keyboard.press('Escape')
    await depth.waitFor({ state: 'detached' })
    await expect.poll(() => focused(page)).toBe('Analyse again')
    // Esc with the focus outside it (the Flip button): closed too
    await again.click()
    await depth.waitFor()
    await actions.getByRole('button', { name: /^Flip/ }).focus()
    await page.keyboard.press('Escape')
    await depth.waitFor({ state: 'detached' })
    // ··· and Share give the focus back on Esc
    await more.click()
    await menu.waitFor()
    // the focus inside the menu first, so the check fails if Esc does not give it back
    await menu.locator('button').first().focus()
    await page.keyboard.press('Escape')
    await menu.waitFor({ state: 'detached' })
    await expect.poll(() => focusedLabel(page)).toBe('More actions')
    await actions.getByRole('button', { name: 'Share' }).click()
    await page.getByTestId('share-pgn').waitFor()
    await page.keyboard.press('Escape')
    await page.getByTestId('share-pgn').waitFor({ state: 'detached' })
    await expect.poll(() => focused(page)).toBe('Share')
    await page.close()
  }, 40_000)

  it('review#23: the depth menu is one Tab stop; ↓ and ↑ move the choice', async () => {
    const page = await openReview()
    await page.locator('header .actions').getByRole('button', { name: 'Analyse again' }).click()
    const radios = page.getByRole('dialog', { name: 'Analyse again' }).getByRole('radio')
    await radios.first().waitFor()
    expect(await radios.evaluateAll((els) => els.map((e) => e.getAttribute('tabindex')))).toEqual(['0', '-1', '-1'])
    await expect.poll(() => page.evaluate(() => document.activeElement?.getAttribute('data-depth'))).toBe('14')
    await page.keyboard.press('ArrowDown')
    expect(await radios.nth(1).getAttribute('aria-checked')).toBe('true')
    expect(await page.evaluate(() => document.activeElement?.getAttribute('data-depth'))).toBe('18')
    await page.keyboard.press('ArrowUp')
    expect(await radios.nth(0).getAttribute('aria-checked')).toBe('true')
    await page.close()
  }, 40_000)

  it('review#19: the confirmation keeps Tab inside it and gives the focus back to Reset board', async () => {
    const page = await openAnalysis()
    const explorer = page.locator('[data-testid="analysis-explorer"]')
    const grid = page.locator('[role="grid"][aria-label="Moves"]')
    await explorer.locator('button.row').first().click()
    await grid.locator('.cell').first().waitFor()
    const reset = page.locator('header .actions').getByRole('button', { name: 'Reset board' })
    await reset.click()
    const ask = page.getByRole('alertdialog')
    await ask.waitFor()
    await expect.poll(() => focused(page)).toBe('Cancel')
    for (let i = 0; i < 4; i++) {
      await page.keyboard.press('Tab')
      expect(await ask.evaluate((el) => el.contains(document.activeElement))).toBe(true)
    }
    await page.keyboard.press('Shift+Tab')
    expect(await ask.evaluate((el) => el.contains(document.activeElement))).toBe(true)
    await page.keyboard.press('Escape')
    await ask.waitFor({ state: 'detached' })
    await expect.poll(() => focused(page)).toBe('Reset board')
    await page.close()
  }, 40_000)
})
