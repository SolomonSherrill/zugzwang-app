/**
 * EXPLAIN-2 D (EXPLANATIONS.md "EXPLAIN-2", D): "Why?" on Review's card, in the browser harness (?state=why: the ?state=cards
 * cards, each with its evidence trail as core/card.py shapes it). Closed by default; opened, the trail sits under the sentence
 * inside the card, grouped by source type, nothing outside the card's column and no sideways overflow; its squares are drawn
 * on the board (blue) with a legend entry; the line item plays the card's line into the move list; it closes on the next
 * move. With no trail (?state=cards) there is no "Why?". Chromium by default, WebKit with ZUGZWANG_HARNESS_BROWSER=webkit.
 * Skipped without the browser or the private fixtures.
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
  await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur()) // UX-2 (16): a focused tab takes ← → now
  for (let i = 0; i < 80; i++) {
    if ((await page.locator('[data-testid="move-card"][data-has-card="1"]').count()) > 0) break
    await page.keyboard.press('ArrowRight')
    await page.waitForTimeout(60)
  }
  await page.locator('[data-testid="move-card"][data-has-card="1"]').waitFor()
  await page.waitForTimeout(250)
  return page
}

describe.skipIf(!ready)(`EXPLAIN-2 D: "Why?" on the card [${harnessBrowserName}]`, () => {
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

  it('opens the trail under the sentence, grouped by source type, inside the card, with its squares on the board', async () => {
    const page = await openCard('why')
    const toggle = page.locator('[data-testid="card-why-toggle"]')
    await expect.poll(() => toggle.count()).toBe(1)
    expect(await toggle.getAttribute('aria-expanded')).toBe('false')
    expect(await page.locator('[data-testid="card-why"]').count()).toBe(0)
    const before = await page.locator('[data-testid="card-legend"]').innerText().catch(() => '')
    await toggle.click()
    const trail = page.locator('[data-testid="card-why"]')
    await expect.poll(() => trail.count()).toBe(1)
    expect(await toggle.getAttribute('aria-expanded')).toBe('true')
    expect(await trail.locator('.grp').evaluateAll((els) => els.map((e) => e.getAttribute('data-group')))).toEqual(['board', 'engine', 'game', 'inference'])
    // UX-1 C (review#2): drawn as written, in sentence case (design system "Words": no all-caps labels)
    expect(await trail.locator('.gh').allInnerTexts()).toEqual(['On the board', 'From the engine', 'From the game', 'Reasoning'])
    const m = await trail.evaluate((el) => {
      const card = el.closest('[data-testid="move-card"]') as HTMLElement
      const cr = card.getBoundingClientRect()
      const r = el.getBoundingClientRect()
      const say = card.querySelector('[data-testid="card-sentence"]')!.getBoundingClientRect()
      const out = [...el.querySelectorAll('*')].filter((c) => {
        const b = c.getBoundingClientRect()
        return b.width > 0 && (b.left < cr.left - 0.5 || b.right > cr.right + 0.5)
      }).length
      return {
        inCard: r.left >= cr.left - 0.5 && r.right <= cr.right + 0.5 && r.top >= cr.top - 0.5,
        belowSentence: r.top >= say.bottom - 0.5,
        outsideColumn: out,
        trailOverflowX: el.scrollWidth - el.clientWidth > 1,
        cardOverflowX: card.scrollWidth - card.clientWidth > 1,
      }
    })
    expect(m).toEqual({ inCard: true, belowSentence: true, outsideColumn: 0, trailOverflowX: false, cardOverflowX: false })
    // the squares are drawn: the legend names them
    await expect.poll(() => page.locator('[data-testid="card-legend"]').innerText()).toContain('what the explanation rests on')
    expect(before).not.toContain('what the explanation rests on')
    // the next move closes it
    await page.keyboard.press('ArrowRight')
    await page.waitForTimeout(200)
    expect(await page.locator('[data-testid="card-why"]').count()).toBe(0)
    await page.close()
  }, 30_000)

  it('with no trail (an older sidecar) there is no "Why?"', async () => {
    const page = await openCard('cards')
    expect(await page.locator('[data-testid="card-why-toggle"]').count()).toBe(0)
    await page.close()
  }, 30_000)
})
