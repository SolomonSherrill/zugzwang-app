/**
 * POS-2 C, EXPLAIN-3 D (owner, 2026-12-01): the engine's plan line in Review's engine panel, beside the engine's top line, in
 * the browser harness. With the sidecar's POS_PLANS on (?state=plans: each explain_move result with a plan line as the sidecar
 * shapes it) the line sits under the top line's row, inside the panel, unclipped and not overflowing, with its evidence (the
 * line and its depth) in its tooltip, and never on the card; with it off (?state=cards, no plan field) it is absent.
 * Chromium by default, WebKit with ZUGZWANG_HARNESS_BROWSER=webkit. Skipped without the browser or the private fixtures.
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

async function openPanel(state: string, until: string): Promise<Page> {
  const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
  await page.goto(base + '/?screen=review&game=main&ply=1&state=' + state)
  await page.locator('cg-board:visible').first().waitFor()
  await page.getByRole('tab', { name: 'Moves' }).click()
  await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur()) // UX-2 (16): a focused tab takes ← → now
  for (let i = 0; i < 80; i++) {
    if ((await page.locator(until).count()) > 0) break
    await page.keyboard.press('ArrowRight')
    await page.waitForTimeout(60)
  }
  await page.waitForTimeout(250)
  return page
}

describe.skipIf(!ready)(`EXPLAIN-3 D: the plan line in the engine panel [${harnessBrowserName}]`, () => {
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

  it('with POS_PLANS on the plan line shows under the top line, inside the panel, with its evidence, not on the card', async () => {
    const page = await openPanel('plans', '[data-testid="engine-plan"]')
    const line = page.locator('[data-testid="engine-plan"]')
    await expect.poll(() => line.count(), { timeout: 10_000 }).toBe(1)
    expect(await line.innerText()).toBe("The engine's line pushes the passed d-pawn (d5), which also anchors the knight on e4.")
    expect(await line.getAttribute('title')).toBe("The engine's line at depth 14: 23.d5")
    expect(await page.locator('[data-testid="move-card"] [data-testid="engine-plan"], [data-testid="card-plan"]').count()).toBe(0)
    const m = await line.evaluate((el) => {
      const panel = el.closest('[aria-label="Engine lines"]')!.getBoundingClientRect()
      const r = el.getBoundingClientRect()
      const top = el.parentElement!.querySelector('button.line')!.getBoundingClientRect()
      return {
        inPanel: r.left >= panel.left - 0.5 && r.right <= panel.right + 0.5 && r.top >= panel.top - 0.5 && r.bottom <= panel.bottom + 0.5,
        underTopLine: r.top >= top.bottom - 0.5,
        inViewport: r.right <= innerWidth && r.bottom <= innerHeight,
        overflow: el.scrollWidth > el.clientWidth + 1,
        panelOverflow: (el.closest('[aria-label="Engine lines"]') as HTMLElement).scrollWidth > (el.closest('[aria-label="Engine lines"]') as HTMLElement).clientWidth + 1,
      }
    })
    expect(m).toEqual({ inPanel: true, underTopLine: true, inViewport: true, overflow: false, panelOverflow: false })
    await page.close()
  }, 30_000)

  it('with it off (no plan field) there is no plan line', async () => {
    const page = await openPanel('cards', '[data-testid="move-card"][data-has-card="1"]')
    expect(await page.locator('[data-testid="engine-plan"]').count()).toBe(0)
    await page.close()
  }, 30_000)
})
