/**
 * ANALYSIS-1 D: the explorer in Review's Moves tab (DESIGN.md ANALYSIS-1 ruling 8; mockup A1ReviewExplorer), in the browser
 * harness at 1440 x 940: the switch Engine lines / Explorer in the engine lines' place, the last choice kept (across a
 * reload); the move this game played next marked "this game"; a row plays its move (a variation, as a dragged move).
 * Chromium by default, WebKit with ZUGZWANG_HARNESS_BROWSER=webkit.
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


describe.skipIf(!ready)(`ANALYSIS-1 D, the explorer in Review [${harnessBrowserName}]`, () => {
  beforeAll(async () => {
    const port = await freePort()
    server = await createServer({ configFile: resolve(desktop, 'vite.harness.config.ts'), server: { port, strictPort: true, host: '127.0.0.1' }, logLevel: 'silent' })
    await server.listen()
    base = `http://127.0.0.1:${port}`
    browser = await harnessBrowser.launch({ headless: true })
  }, 60_000)
  afterAll(async () => {
    await browser?.close()
    await server?.close()
  })

  async function review(ply: number): Promise<Page> {
    const ctx = await browser!.newContext({ viewport: { width: 1440, height: 940 } })
    const page = await ctx.newPage()
    await page.goto(`${base}/?screen=review&game=main&ply=${ply}`)
    await page.locator('cg-board:visible').first().waitFor()
    await page.getByRole('tab', { name: 'Moves' }).click()
    await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur()) // UX-2 (16): a focused tab takes ← → now
    await page.locator('[data-testid="review-pane-switch"]').waitFor()
    return page
  }

  it('the switch: Explorer in the engine lines\' place, the last choice kept across a reload', async () => {
    const page = await review(8)
    expect(await page.locator('[data-testid="review-explorer"]').count()).toBe(0)
    await page.locator('[data-testid="review-pane-switch"]').getByRole('radio', { name: 'Explorer' }).click()
    await page.locator('[data-testid="review-explorer"] button.row').first().waitFor()
    expect(await page.getByText('Engine lines', { exact: true }).count()).toBe(1)     // the switch's own segment only
    await page.reload()
    await page.locator('cg-board:visible').first().waitFor()
    await page.getByRole('tab', { name: 'Moves' }).click()
    await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur()) // UX-2 (16): a focused tab takes ← → now
    await page.locator('[data-testid="review-explorer"] button.row').first().waitFor()
    expect(await page.locator('[data-testid="review-pane-switch"]').getByRole('radio', { name: 'Explorer' }).getAttribute('aria-checked')).toBe('true')
    await page.locator('[data-testid="review-pane-switch"]').getByRole('radio', { name: 'Engine lines' }).click()
    await page.locator('.lines[aria-label="Engine lines"]').waitFor()
    await page.context().close()
  }, 30_000)

  it('"this game": the move this game played next is marked, and only it', async () => {
    const page = await review(8)
    await page.locator('[data-testid="review-pane-switch"]').getByRole('radio', { name: 'Explorer' }).click()
    const x = page.locator('[data-testid="review-explorer"]')
    await x.locator('button.row').first().waitFor()
    const marked = x.locator('button.row.here')
    expect(await marked.count()).toBe(1)
    expect(await marked.locator('.tag').innerText()).toBe('this game')
    // the move on the board is the selected cell; the game's next move is the cell after it
    const on = Number(await page.locator('[role="grid"][aria-label="Moves"] .cell[aria-selected="true"]').getAttribute('data-ply'))
    const next = (await page.locator(`[role="grid"][aria-label="Moves"] .cell[data-ply="${on + 1}"] .san`).innerText()).trim()
    expect((await marked.locator('.san .mv').innerText()).trim()).toBe(next)
    await page.context().close()
  }, 30_000)

  it('OPEN-2 E2: "this game" is not clipped and the header is on one line, in Review\'s panel', async () => {
    const page = await review(8)
    await page.locator('[data-testid="review-pane-switch"]').getByRole('radio', { name: 'Explorer' }).click()
    const x = page.locator('[data-testid="review-explorer"]')
    await x.locator('button.row.here .tag').waitFor()
    const m = await x.evaluate((el) => {
      const box = (e: Element) => e.getBoundingClientRect()
      const head = [...el.querySelectorAll('.hrow > *')] as HTMLElement[]
      const cells = [...el.querySelectorAll('button.row > *, .hrow > *')] as HTMLElement[]
      const here = el.querySelector('button.row.here')!
      return {
        headHeights: head.map((h) => Math.round(box(h).height)),
        wdb: head[3]?.innerText,                                  // as shown (TRAINER-2 E2: the short form is hidden here)
        cut: cells.filter((c) => c.scrollWidth > c.clientWidth).map((c) => `${c.textContent}: ${c.scrollWidth} > ${c.clientWidth}`),
        tagRight: box(here.querySelector('.tag')!).right,
        sanRight: box(here.querySelector('.san')!).right,
      }
    })
    expect(m.wdb).toBe('White · Draw · Black')
    expect(new Set(m.headHeights).size).toBe(1)                  // one line each: the same height
    expect(m.cut).toEqual([])
    expect(m.tagRight).toBeLessThanOrEqual(m.sanRight)
    await page.context().close()
  }, 30_000)

  it('a row plays its move: a variation from the position on the board', async () => {
    const page = await review(8)
    await page.locator('[data-testid="review-pane-switch"]').getByRole('radio', { name: 'Explorer' }).click()
    const x = page.locator('[data-testid="review-explorer"]')
    const other = x.locator('button.row:not(.here)').first()
    await other.waitFor()
    const san = (await other.locator('.san .mv').innerText()).trim()
    await other.click()
    await expect.poll(() => page.locator('.vmove .vsan').allInnerTexts(), { timeout: 4000 }).toContain(san)
    await page.context().close()
  }, 30_000)

  // TRAINER-2 E2 (OPEN-2's gap): at the narrowest panel the divider allows (320 px), the header is one line and "this game"
  // is not clipped, as at the default 420 px
  it('at a 320 px panel the header stays on one line and "this game" is not clipped', async () => {
    for (const width of [320, 420]) {
      const ctx = await browser!.newContext({ viewport: { width: 1440, height: 940 } })
      await ctx.addInitScript((w) => localStorage.setItem('zugzwang.reviewPanel', String(w)), width)
      const page = await ctx.newPage()
      await page.goto(`${base}/?screen=review&game=main&ply=8`)
      await page.locator('cg-board:visible').first().waitFor()
      await page.getByRole('tab', { name: 'Moves' }).click()
      await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur()) // UX-2 (16): a focused tab takes ← → now
      await page.locator('[data-testid="review-pane-switch"]').getByRole('radio', { name: 'Explorer' }).click()
      const tag = page.locator('[data-testid="review-explorer"] button.row.here .tag')
      await tag.waitFor({ timeout: 10_000 })
      const m = await page.locator('[data-testid="review-explorer"]').evaluate((el) => {
        const heights = [...el.querySelectorAll('.hrow > *')].map((h) => Math.round(h.getBoundingClientRect().height))
        const cells = [...el.querySelectorAll('button.row > *, .hrow > *')] as HTMLElement[]
        const here = el.querySelector('button.row.here')!
        return {
          heights: new Set(heights).size,
          cut: cells.filter((c) => c.scrollWidth > c.clientWidth).length,
          inside: here.querySelector('.tag')!.getBoundingClientRect().right <= here.querySelector('.san')!.getBoundingClientRect().right + 0.5,
        }
      })
      expect(m, `panel ${width}`).toEqual({ heights: 1, cut: 0, inside: true })
      await ctx.close()
    }
  }, 60_000)
})
