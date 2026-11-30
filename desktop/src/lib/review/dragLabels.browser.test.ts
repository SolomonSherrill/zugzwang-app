/**
 * ANALYSIS-2 C: labels on dragged moves in Review (BRILLIANT.md / CLASSIFICATION.md "ANALYSIS-2: labels on dragged moves and
 * in Analysis"), in the browser harness over the fake sidecar's `label_line` (harness/fakeAnalysis.ts: a capture is "best"
 * while its brilliant check runs, then "brilliant"; a quiet move "good", a check "great"; the line's last move is labelled
 * only on the second answer, as a move still being searched). A dragged move gets Review's icon left of it in the move list
 * and the badge on the board; no label while it is still searched; a brilliant appears after its check.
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

async function openReview(ply: number): Promise<Page> {
  const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
  await page.goto(`${base}/?screen=review&game=main&ply=${ply}`)
  await page.locator('.nav .where').waitFor()
  await page.waitForFunction(() => /\d+ of \d+/.test(document.querySelector('.nav .where')?.textContent ?? ''))
  return page
}

/** Drag-free: pick each of the side to move's pieces until one has a destination of the kind asked for, and play it. */
async function play(page: Page, capture: boolean): Promise<boolean> {
  const board = page.locator('.review cg-board')
  const box = (await board.boundingBox())!
  const sq = box.width / 8
  const want = capture ? 'square.move-dest.oc' : 'square.move-dest:not(.oc)'
  for (let i = 0; i < 64; i++) {
    await page.mouse.click(box.x + ((i % 8) + 0.5) * sq, box.y + (Math.floor(i / 8) + 0.5) * sq)
    await page.waitForTimeout(30)
    const dest = page.locator(`.review cg-board ${want}`).first()
    if (await dest.count()) {
      const d = (await dest.boundingBox())!
      await page.mouse.click(d.x + d.width / 2, d.y + d.height / 2)
      return true
    }
  }
  return false
}

describe.skipIf(!ready)(`ANALYSIS-2 C, labels on dragged moves [${harnessBrowserName}]`, () => {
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

  it('a dragged move: no label while it is searched, then the icon left of it and the badge on the board', async () => {
    const page = await openReview(20)
    expect(await play(page, false)).toBe(true)
    const move = page.locator('.vmove').first()
    await move.waitFor()
    // still being searched: nothing yet (the fake labels the line's last move on its second answer)
    expect(await move.locator('.vicon').count()).toBe(0)
    expect(await page.locator('.review .cls-badge').count()).toBe(0)
    await move.locator('.vicon').waitFor({ timeout: 5000 })
    const cls = await move.locator('.vicon').getAttribute('data-cls')
    expect(['good', 'great']).toContain(cls)
    // left of the move's text
    const icon = (await move.locator('.vicon').boundingBox())!
    const all = (await move.boundingBox())!
    expect(icon.x - all.x).toBeLessThan(8)
    await page.locator('.review .cls-badge').waitFor({ timeout: 5000 })
    await page.close()
  }, 40_000)

  it('a sacrifice: its ladder label while the brilliant check runs, brilliant after it', async () => {
    const page = await openReview(20)
    let played = await play(page, true)
    for (const ply of [24, 30, 36]) {
      if (played) break
      await page.close()
      const p2 = await openReview(ply)
      played = await play(p2, true)
      if (played) return void (await check(p2))
    }
    expect(played).toBe(true)
    await check(page)
  }, 60_000)
})

async function check(page: Page) {
  const move = page.locator('.vmove').first()
  await move.locator('.vicon[data-cls="best"]').waitFor({ timeout: 5000 })
  await move.locator('.vicon[data-cls="brilliant"]').waitFor({ timeout: 5000 })
  await page.close()
}
