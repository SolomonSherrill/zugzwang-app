/**
 * POS-2 C (POSITIONAL.md "POS-2", C): the engine's plan line on Review's card, in the browser harness. With the sidecar's
 * POS_PLANS on (?state=plans: the ?state=cards cards, each with a plan line as core/card.py shapes it) the line sits under the
 * card's sentence, inside the card, unclipped, with its evidence (the line and its depth) in its tooltip; with it off
 * (?state=cards, no plan field) it is absent. Chromium by default, WebKit with ZUGZWANG_HARNESS_BROWSER=webkit. Skipped
 * without the browser or the private fixtures.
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

async function openCard(state: string): Promise<Page> {
  const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
  await page.goto(base + '/?screen=review&game=main&ply=1&state=' + state)
  await page.locator('cg-board:visible').first().waitFor()
  await page.getByRole('tab', { name: 'Moves' }).click()
  for (let i = 0; i < 80; i++) {
    if ((await page.locator('[data-testid="move-card"][data-has-card="1"]').count()) > 0) break
    await page.keyboard.press('ArrowRight')
    await page.waitForTimeout(60)
  }
  await page.locator('[data-testid="move-card"][data-has-card="1"]').waitFor()
  await page.waitForTimeout(250)
  return page
}

describe.skipIf(!ready)(`POS-2 C: the plan line on the card [${harnessBrowserName}]`, () => {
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

  it('with POS_PLANS on the plan line shows under the sentence, inside the card, with its evidence', async () => {
    const page = await openCard('plans')
    const line = page.locator('[data-testid="card-plan"]')
    await expect.poll(() => line.count()).toBe(1)
    expect(await line.innerText()).toBe("The engine's line pushes the passed b-pawn (b5).")
    expect(await line.getAttribute('title')).toBe("The engine's line at depth 14: 23.b5")
    const m = await line.evaluate((el) => {
      const card = el.closest('[data-testid="move-card"]')!.getBoundingClientRect()
      const r = el.getBoundingClientRect()
      const say = el.parentElement!.querySelector('[data-testid="card-sentence"]')!.getBoundingClientRect()
      return {
        inCard: r.left >= card.left - 0.5 && r.right <= card.right + 0.5 && r.top >= card.top - 0.5,
        belowSentence: r.top >= say.bottom - 0.5,
        leftAligned: Math.abs(r.left - say.left) <= 0.5,
        overflow: el.scrollWidth > el.clientWidth + 1,
      }
    })
    expect(m).toEqual({ inCard: true, belowSentence: true, leftAligned: true, overflow: false })
    await page.close()
  }, 30_000)

  it('with it off (no plan field) there is no plan line', async () => {
    const page = await openCard('cards')
    expect(await page.locator('[data-testid="card-plan"]').count()).toBe(0)
    await page.close()
  }, 30_000)
})
