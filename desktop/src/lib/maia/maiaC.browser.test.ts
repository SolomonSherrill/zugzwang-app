/**
 * COACH-3 C: Settings → Humanlike model in the harness (?maia=, maiaHarness.ts): the rows, the approved sentence for the
 * larger model word for word, a download with its progress, cancel, remove, a failed download, the larger model playing
 * when both are installed, and Apple silicon before macOS 14; DOM checks (nothing in the section outside it or scrolling
 * sideways) at 1440 x 940 and 1280 x 720. Chromium by default, WebKit with ZUGZWANG_HARNESS_BROWSER=webkit.
 */
import { existsSync } from 'node:fs'
import { createServer as netServer } from 'node:net'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { afterAll, beforeAll, describe, expect, it } from 'vitest'
import type { Browser, Page } from 'playwright'
import { harnessBrowser, harnessBrowserInstalled, harnessBrowserName } from '../../../harness/browser'
import { createServer, type ViteDevServer } from 'vite'
import { LARGER_MODEL_SENTENCE } from './maiaModel'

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

async function section(mode: string, size = { width: 1440, height: 940 }): Promise<Page> {
  const page = await browser!.newPage({ viewport: size })
  await page.goto(base + '/?screen=settings&maia=' + mode)
  const sec = page.locator('section[aria-labelledby="s-maia"]')
  await sec.waitFor()
  await sec.scrollIntoViewIfNeeded()
  await sec.locator('[data-testid="maia-plays"], [data-testid="maia-unavailable"], p.quiet').first().waitFor()
  return page
}
const sec = (page: Page) => page.locator('section[aria-labelledby="s-maia"]')
const row = (page: Page, id: string) => sec(page).locator(`li[data-model="${id}"]`)

describe.skipIf(!ready)(`COACH-3 C, the humanlike model in Settings [${harnessBrowserName}]`, () => {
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

  it('lists the standard and the larger model, the larger with the approved sentence word for word', async () => {
    const page = await section('none')
    expect(await row(page, '23m').locator('.label').textContent()).toBe('Maia-3 23M')
    expect(await row(page, '23m').locator('.size').textContent()).toBe('91 MB')
    expect(await row(page, '79m').locator('.size').textContent()).toBe('311 MB')
    expect(await sec(page).getByTestId('maia-larger-sentence').textContent()).toBe(LARGER_MODEL_SENTENCE)
    expect(await sec(page).getByTestId('maia-plays').textContent()).toBe('Not downloaded yet: the first Spar or Humanlike game downloads the standard model.')
    await page.close()
  }, 60_000)

  it('downloads with its progress, then the model plays; Remove takes it out again', async () => {
    const page = await section('none')
    await row(page, '23m').getByRole('button', { name: 'Download' }).click()
    const bar = sec(page).getByRole('progressbar')
    await bar.waitFor()
    await expect.poll(() => sec(page).getByRole('status').first().textContent()).toMatch(/Downloading the humanlike model: \d+ of 91 MB/)
    await expect.poll(() => sec(page).getByTestId('maia-plays').textContent(), { timeout: 10_000 }).toBe('Maia-3 23M plays Spar and Humanlike games.')
    expect(await row(page, '23m').locator('.inuse').textContent()).toBe('Plays')
    await row(page, '23m').getByRole('button', { name: 'Remove' }).click()
    await expect.poll(() => sec(page).getByTestId('maia-plays').textContent()).toMatch(/^Not downloaded yet/)
    expect(await row(page, '23m').getByRole('button', { name: 'Download' }).count()).toBe(1)
    await page.close()
  }, 60_000)

  it('cancels a download and says the part is kept', async () => {
    const page = await section('none')
    await row(page, '23m').getByRole('button', { name: 'Download' }).click()
    await sec(page).getByRole('button', { name: 'Cancel download' }).click()
    await expect.poll(() => sec(page).getByText('Download cancelled.').count()).toBe(1)
    expect(await sec(page).getByRole('progressbar').count()).toBe(0)
    expect(await row(page, '23m').getByRole('button', { name: 'Download' }).isEnabled()).toBe(true)
    await page.close()
  }, 60_000)

  it('a failed download says why and offers to try again', async () => {
    const page = await section('fail')
    await row(page, '23m').getByRole('button', { name: 'Download' }).click()
    const alert = sec(page).getByRole('alert')
    await alert.waitFor({ timeout: 10_000 })
    expect(await alert.locator('.s').textContent()).toBe('The model could not be downloaded.')
    expect(await alert.locator('.sub').textContent()).toBe('HTTP 503')
    expect(await alert.getByRole('button', { name: 'Try again' }).count()).toBe(1)
    await page.close()
  }, 60_000)

  it('with both installed the larger model plays', async () => {
    const page = await section('both')
    expect(await row(page, '79m').locator('.inuse').textContent()).toBe('Plays')
    expect(await row(page, '23m').locator('.inuse').textContent()).toBe('Installed')
    expect(await sec(page).getByTestId('maia-plays').textContent()).toMatch(/^The larger model plays while it is installed/)
    await page.close()
  }, 60_000)

  it('on Apple silicon before macOS 14 it says Maia cannot run and offers no download', async () => {
    const page = await section('unavailable')
    expect(await sec(page).getByTestId('maia-unavailable').textContent()).toBe(
      'The humanlike model needs macOS 14 or later on a Mac with Apple silicon. Spar and Humanlike play Stockfish on this computer.',
    )
    expect(await sec(page).getByRole('button', { name: 'Download' }).count()).toBe(0)
    await page.close()
  }, 60_000)

  for (const size of [{ width: 1440, height: 940 }, { width: 1280, height: 720 }])
    it(`nothing in the section is clipped or scrolls sideways at ${size.width} x ${size.height}`, async () => {
      for (const mode of ['none', 'both', 'unavailable']) {
        const page = await section(mode, size)
        const bad = await page.evaluate(() => {
          const s = document.querySelector('section[aria-labelledby="s-maia"]')!
          const box = s.getBoundingClientRect()
          const out: string[] = []
          for (const el of Array.from(s.querySelectorAll<HTMLElement>('*'))) {
            const r = el.getBoundingClientRect()
            if (!r.width || !r.height) continue
            if (r.left < box.left - 0.5 || r.right > box.right + 0.5) out.push(`${el.tagName}.${el.className} outside ${r.left}-${r.right} of ${box.left}-${box.right}`)
            if (el.scrollWidth > el.clientWidth + 1 && getComputedStyle(el).overflowX !== 'visible') out.push(`${el.tagName}.${el.className} scrolls ${el.scrollWidth} > ${el.clientWidth}`)
          }
          if (box.right > window.innerWidth) out.push(`section right ${box.right} > ${window.innerWidth}`)
          return out
        })
        expect(bad, mode).toEqual([])
        await page.close()
      }
    }, 60_000)
})
