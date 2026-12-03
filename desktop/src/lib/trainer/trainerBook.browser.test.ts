/**
 * CHECK-1 C: the Openings page with no trainer book (the elite book in use for Review, no Standard book: a tester's report,
 * 2026-12-03). The first open downloads the Standard book (BOOK1) with its progress and a Cancel; after a Cancel, or when the
 * download fails, the page's own "Download the Standard book" button, its size shown; never "Open Settings". Chromium by
 * default, WebKit with ZUGZWANG_HARNESS_BROWSER=webkit.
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

async function open(state: string): Promise<Page> {
  const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
  await page.goto(base + `/?screen=trainer&state=${state}`)
  return page
}
const asked = (page: Page, method: string) =>
  page.evaluate((m) => (window as unknown as { __harness: { requestLog: { method: string }[] } }).__harness.requestLog.filter((r) => r.method === m).length, method)

describe.skipIf(!ready)(`CHECK-1 C, the Openings page without a trainer book [${harnessBrowserName}]`, () => {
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

  it('the first open downloads it with progress and a Cancel; Cancel leaves the page\'s button, its size shown; the button downloads it again', async () => {
    const page = await open('trainer-book-download')
    const panel = page.locator('main .empty')
    await expect.poll(() => panel.innerText(), { timeout: 8000 }).toContain('Downloading the Standard book for the opening trainer.')
    await expect.poll(() => panel.innerText(), { timeout: 8000 }).toContain('94 MB of 151 MB')
    expect(await panel.getByRole('progressbar').getAttribute('aria-valuenow')).toBe('62')
    expect(await asked(page, 'trainer_book_install')).toBe(1)
    await panel.getByRole('button', { name: 'Cancel' }).click()
    const button = panel.getByRole('button', { name: 'Download the Standard book' })
    await button.waitFor({ timeout: 8000 })
    expect(await asked(page, 'trainer_book_cancel')).toBe(1)
    const text = await panel.innerText()
    expect(text).toContain('Opening training needs the Standard book.')
    expect(text).toContain('A 151 MB download, once.')
    expect(await page.getByRole('button', { name: 'Open Settings' }).count()).toBe(0)
    // a late progress event does not bring the bar back after the Cancel, nor a late error (a download cancelled while
    // still connecting fails after it: the C checker's finding 1)
    await page.waitForFunction(() => (window as unknown as { __lateBookError?: boolean }).__lateBookError === true, null, { timeout: 8000 })
    expect(await panel.getByRole('progressbar').count()).toBe(0)
    expect(await panel.innerText()).not.toContain('could not be downloaded')
    expect(await button.count()).toBe(1)
    await button.click()
    await expect.poll(() => panel.innerText(), { timeout: 8000 }).toContain('94 MB of 151 MB')
    expect(await asked(page, 'trainer_book_install')).toBe(2)
    await page.close()
  }, 40_000)

  it('after a Cancel, coming back to Openings offers the button instead of starting the download again', async () => {
    const page = await open('trainer-book-download')
    const panel = page.locator('main .empty')
    await panel.getByRole('button', { name: 'Cancel' }).click()
    await panel.getByRole('button', { name: 'Download the Standard book' }).waitFor({ timeout: 8000 })
    await page.getByRole('button', { name: 'Games', exact: true }).first().click()
    await page.getByRole('button', { name: 'Openings', exact: true }).first().click()
    await page.locator('main .empty').getByRole('button', { name: 'Download the Standard book' }).waitFor({ timeout: 8000 })
    expect(await asked(page, 'trainer_book_install')).toBe(1)
    await page.close()
  }, 40_000)

  it('a failed download says so and offers the same button (never "Open Settings")', async () => {
    const page = await open('trainer-book-failed')
    const panel = page.locator('main .empty')
    await expect.poll(() => panel.innerText(), { timeout: 8000 }).toContain("The opening trainer's book could not be downloaded.")
    expect(await panel.innerText()).toContain('nodename nor servname provided')
    expect(await panel.innerText()).toContain('The download is 151 MB.')
    expect(await page.getByRole('button', { name: 'Open Settings' }).count()).toBe(0)
    await panel.getByRole('button', { name: 'Download the Standard book' }).click()
    await expect.poll(() => asked(page, 'trainer_book_install'), { timeout: 8000 }).toBe(2)
    await page.close()
  }, 40_000)
})
