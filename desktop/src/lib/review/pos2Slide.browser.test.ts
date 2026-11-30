/**
 * POS-2 D (POSITIONAL.md "POS-2", D): the slide line in Review's Report, in the browser harness. With the sidecar's
 * REPORT_SLIDE on (?state=slide: the recorded report plus a slideLine as core/game_report.py shapes it) the line sits under
 * the headline, inside the report's head, unclipped and not overflowing; with it off (the recorded report, no slideLine) it is
 * absent. Chromium by default, WebKit with ZUGZWANG_HARNESS_BROWSER=webkit. Skipped without the browser or the private
 * fixtures.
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

async function openReport(state: string | null): Promise<Page> {
  const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
  await page.goto(base + '/?screen=review&game=main' + (state ? '&state=' + state : ''))
  await page.locator('cg-board:visible').first().waitFor()
  await page.getByRole('tab', { name: 'Report' }).click()
  await page.locator('.report .head').first().waitFor()
  await page.waitForTimeout(200)
  return page
}

describe.skipIf(!ready)(`POS-2 D: the slide line in the Report [${harnessBrowserName}]`, () => {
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

  it('with REPORT_SLIDE on the line shows under the headline, inside the head, unclipped', async () => {
    const page = await openReport('slide')
    const line = page.locator('[data-testid="slide-line"]')
    await expect.poll(() => line.count()).toBe(1)
    expect(await line.innerText()).toContain('Over moves 11–17 you went from 62 % to 31 % without a mistake, miss or blunder.')
    const m = await line.evaluate((el) => {
      const head = el.closest('.head')!.getBoundingClientRect()
      const r = el.getBoundingClientRect()
      return {
        inHead: r.left >= head.left - 0.5 && r.right <= head.right + 0.5 && r.top >= head.top - 0.5 && r.bottom <= head.bottom + 0.5,
        inView: r.left >= 0 && r.right <= window.innerWidth && r.top >= 0,
        overflow: el.scrollWidth > el.clientWidth + 1,
        afterHeadline: !!el.previousElementSibling && ['H1', 'P'].includes(el.previousElementSibling.tagName),
      }
    })
    expect(m).toEqual({ inHead: true, inView: true, overflow: false, afterHeadline: true })
    await page.close()
  }, 30_000)

  it('with it off (no slideLine in the report) there is no line', async () => {
    const page = await openReport(null)
    expect(await page.locator('[data-testid="slide-line"]').count()).toBe(0)
    await page.close()
  }, 30_000)
})
