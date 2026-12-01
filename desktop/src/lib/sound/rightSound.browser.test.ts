/**
 * FIX-B11 D (owner, 2026-11-30: "right 3 but it ONLY fires on the last correct move"; DESIGN.md "Owner rulings,
 * 2026-11-30"): the sound log (sound/events.ts's __soundLog) over a 3-move puzzle and a trainer line
 * (harness/soundsHarness.ts): every correct move before the last plays its own move sound, once; the last plays
 * "right". Chromium by default, WebKit with ZUGZWANG_HARNESS_BROWSER=webkit; skipped without the private fixtures.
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
const ready = harnessBrowserInstalled() && existsSync(resolve(fixtures, 'fixtures.json')) && existsSync(resolve(fixtures, 'puzzles_fixtures.json'))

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

async function clickSquare(page: Page, sq: string, black = false) {
  const box = (await page.locator('cg-board:visible').first().boundingBox())!
  const s = box.width / 8
  const f = sq.charCodeAt(0) - 97
  const r = Number(sq[1]) - 1
  await page.mouse.click(box.x + (black ? 7 - f + 0.5 : f + 0.5) * s, box.y + (black ? r + 0.5 : 7 - r + 0.5) * s)
}
async function move(page: Page, uci: string, black = false) {
  await clickSquare(page, uci.slice(0, 2), black)
  await page.waitForTimeout(150)
  await clickSquare(page, uci.slice(2, 4), black)
}
const sounds = (page: Page) => page.evaluate(() => [...((window as unknown as { __soundLog?: string[] }).__soundLog ?? [])])
const clearSounds = (page: Page) => page.evaluate(() => void ((window as unknown as { __soundLog?: string[] }).__soundLog!.length = 0))

describe.skipIf(!ready)(`the "right" sound only on the last correct move (FIX-B11 D) [${harnessBrowserName}]`, () => {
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

  it('a 3-move puzzle: d5 a move, Qxd5 a capture, Qa5 (the solve) "right"', async () => {
    const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await page.goto(base + '/?screen=puzzles&state=sounds')
    await page.getByRole('button', { name: /Start rated/ }).click()
    const awaiting = () => page.waitForSelector('.session[data-state="awaiting"]', { timeout: 20_000 })
    await awaiting()
    await clearSounds(page)
    await move(page, 'd7d5', true)
    await expect.poll(() => sounds(page)).toEqual(['move'])
    await awaiting()
    await move(page, 'd8d5', true)
    await expect.poll(() => sounds(page)).toEqual(['move', 'capture'])
    await awaiting()
    await move(page, 'd5a5', true)
    await expect.poll(() => page.locator('.session').getAttribute('data-state')).toBe('complete')
    await page.waitForTimeout(300)
    expect(await sounds(page)).toEqual(['move', 'capture', 'right'])
    await page.close()
  }, 60_000)

  it('a trainer line, "This line only": e4 and Nf3 their move sound, Bc4 (it finishes the line) "right"', async () => {
    const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await page.goto(base + '/?screen=trainer&state=sounds')
    await page.getByRole('button', { name: /^Sound drill/ }).first().click()
    await page.getByRole('button', { name: 'White', exact: true }).click()
    await page.getByRole('button', { name: 'This line only', exact: true }).click()
    await page.getByRole('button', { name: /Train this line/ }).click()
    await page.waitForTimeout(400)
    await clearSounds(page)
    await move(page, 'e2e4')
    await expect.poll(() => sounds(page)).toEqual(['move'])
    await page.waitForTimeout(900)                      // the line's reply, 1...e5
    await move(page, 'g1f3')
    await expect.poll(() => sounds(page)).toEqual(['move', 'move'])
    await page.waitForTimeout(900)                      // 2...Nc6
    await move(page, 'f1c4')
    await page.getByText('Line finished').waitFor()
    await page.waitForTimeout(300)
    expect(await sounds(page)).toEqual(['move', 'move', 'right'])
    await page.close()
  }, 60_000)

  it('a book run: its end is known after the reply is looked up; then "right", after the move\'s own sound', async () => {
    const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await page.goto(base + '/?screen=trainer&state=sounds')
    await page.getByRole('button', { name: /^Sound drill/ }).first().click()
    await page.getByRole('button', { name: 'White', exact: true }).click()
    await page.getByRole('button', { name: 'Popular moves', exact: true }).click()
    await page.locator('.more-opts summary').click()          // TRAINER-2: Start is under More options
    await page.getByRole('button', { name: 'Line start', exact: true }).click()
    await page.getByRole('button', { name: /Train this line/ }).click()
    await page.waitForTimeout(400)
    await clearSounds(page)
    await move(page, 'e2e4')
    await page.getByText('End of the book').waitFor()
    await page.waitForTimeout(300)
    expect(await sounds(page)).toEqual(['move', 'right'])
    await page.close()
  }, 60_000)
})
