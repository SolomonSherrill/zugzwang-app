/**
 * LEVEL-1 D2 (FIXPLAN LV1-WINBOOK): "clicking download and use doesn't work on windows" / "nothing happened when i clicked it".
 * Reproduced in the real app over the real sidecar (harness/d2Click.ts, review/scratch/level1/d2_click_before*.out): at the
 * app window's 1440 x 900, Settings scrolled until the book's button is at the window's bottom, the click is sent and answered,
 * but what it starts (the progress line) or why it was refused ("Games are being analysed…", his install after its first sync)
 * is written under the list, below the window: nothing seen to happen. Here: what the click says is in view; and an answer
 * "already in use" ({started: false}) leaves no download line that greys every button.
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
const up = async () => {
  const port = await freePort()
  server = await createServer({
    configFile: resolve(desktop, 'vite.harness.config.ts'),
    server: { port, strictPort: true, host: '127.0.0.1' },
    logLevel: 'silent',
  })
  await server.listen()
  base = `http://127.0.0.1:${port}`
  browser = await harnessBrowser.launch({ headless: true })
}
const down = async () => {
  await browser?.close()
  await server?.close()
}

const books = (p: Page) => p.locator('[data-section="books"]')
// the fixture has Standard in use: the click is on Large, the row under it
const standard = (p: Page) => books(p).locator('li').filter({ has: p.locator('.label', { hasText: /^Large$/ }) }).locator('button')

async function clickAtBottom(p: Page) {
  await standard(p).waitFor({ timeout: 30_000 })
  await standard(p).evaluate((b) => b.scrollIntoView({ block: 'end' }))
  await standard(p).click()
}
const inView = (p: Page, text: string) =>
  p.getByText(text).first().evaluate((e) => {
    const r = e.getBoundingClientRect()
    return r.top >= 0 && r.bottom <= innerHeight
  })

describe.skipIf(!ready)(`Settings → Opening book: the click's answer (LEVEL-1 D2) [${harnessBrowserName}]`, () => {
  beforeAll(up, 60_000)
  afterAll(down)

  it('shows why the switch was refused where the click was', async () => {
    const p = await browser!.newPage({ viewport: { width: 1440, height: 900 } })
    await p.goto(base + '/?screen=settings&state=book-refused')
    await clickAtBottom(p)
    await expect.poll(() => p.getByText('Large could not be put in use.').count()).toBe(1)
    await expect.poll(() => inView(p, 'Large could not be put in use.')).toBe(true)
    await p.close()
  }, 60_000)

  it('shows the download it started where the click was', async () => {
    const p = await browser!.newPage({ viewport: { width: 1440, height: 900 } })
    await p.goto(base + '/?screen=settings&state=book-downloading')
    await clickAtBottom(p)
    await expect.poll(() => p.getByRole('button', { name: 'Cancel download' }).count()).toBe(1)
    await expect.poll(() => p.getByRole('button', { name: 'Cancel download' }).evaluate((e) => {
      const r = e.getBoundingClientRect()
      return r.top >= 0 && r.bottom <= innerHeight
    })).toBe(true)
    await p.close()
  }, 60_000)

  it('keeps an error that came before the reply, the buttons usable (check-D round 1)', async () => {
    const p = await browser!.newPage({ viewport: { width: 1440, height: 900 } })
    await p.goto(base + '/?screen=settings&state=book-error-first')
    await clickAtBottom(p)
    await expect.poll(() => p.getByText('Large could not be put in use.').count()).toBe(1)
    await p.waitForTimeout(500)
    expect(await p.getByText('Large could not be put in use.').count()).toBe(1)
    expect(await p.getByRole('button', { name: 'Cancel download' }).count()).toBe(0)
    expect(await standard(p).isDisabled()).toBe(false)
    await p.close()
  }, 60_000)

  it('leaves the buttons usable when the book was already in use', async () => {
    const p = await browser!.newPage({ viewport: { width: 1440, height: 900 } })
    await p.goto(base + '/?screen=settings&state=book-already')
    await clickAtBottom(p)
    await p.waitForTimeout(500)
    expect(await standard(p).isDisabled()).toBe(false)
    expect(await p.getByRole('button', { name: 'Cancel download' }).count()).toBe(0)
    await p.close()
  }, 60_000)
})
