/**
 * STATS-1 C (STATS.md, ruling S5): Settings → About's "Count this install in Zugzwang's anonymous daily total" in a beta build
 * (the harness with __BETA__ on, for this file's server only): on by default, off after a click, kept off after a reload
 * (prefs.countInstall in localStorage, which installCount.ts's checkWithCount reads). A dev build shows no switch (it never
 * sends the markers, and has no updater). Skipped without the harness browser or the private fixtures (the public tree has none:
 * Settings does not load without them), as settingsD.browser.test.ts is.
 */
import { existsSync } from 'node:fs'
import { createServer as netServer } from 'node:net'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { afterAll, beforeAll, describe, expect, it } from 'vitest'
import type { Browser } from 'playwright'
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
async function harness(beta: boolean): Promise<{ server: ViteDevServer; base: string }> {
  const port = await freePort()
  const server = await createServer({
    configFile: resolve(desktop, 'vite.harness.config.ts'),
    define: { __BETA__: JSON.stringify(beta) },
    // each server its own dependency cache, so the beta and the dev server never share one compiled with the other's flag
    cacheDir: resolve(desktop, '.vite-harness', beta ? 'stats1-beta' : 'stats1-dev'),
    server: { port, strictPort: true, host: '127.0.0.1' },
    logLevel: 'silent',
  })
  await server.listen()
  return { server, base: `http://127.0.0.1:${port}` }
}

let beta: { server: ViteDevServer; base: string } | null = null
let dev: { server: ViteDevServer; base: string } | null = null
let browser: Browser | null = null

describe.skipIf(!ready)(`the install count's switch (STATS-1 C) [${harnessBrowserName}]`, () => {
  beforeAll(async () => {
    ;[beta, dev] = await Promise.all([harness(true), harness(false)])
    browser = await harnessBrowser.launch({ headless: true })
  }, 120_000)
  afterAll(async () => {
    await browser?.close()
    await beta?.server.close()
    await dev?.server.close()
  })

  it('a beta build: on by default, off after a click, still off after a reload', async () => {
    const p = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await p.goto(beta!.base + '/?screen=settings')
    const sw = p.getByRole('switch', { name: /Count this install in Zugzwang's anonymous daily total/ })
    await sw.waitFor({ timeout: 30_000 })
    expect(await sw.getAttribute('aria-checked')).toBe('true')
    expect(await sw.textContent()).toContain('Nothing that identifies you or this computer is sent')
    await sw.click()
    await expect.poll(() => sw.getAttribute('aria-checked')).toBe('false')
    expect(await p.evaluate(() => JSON.parse(localStorage.getItem('zugzwang.prefs') ?? '{}').countInstall)).toBe(false)
    await p.reload()
    await sw.waitFor({ timeout: 30_000 })
    expect(await sw.getAttribute('aria-checked')).toBe('false')
    await p.close()
  }, 90_000)

  it("UX-2 54 on a beta build: with app_info failing, the file rows and the flag sentence that points at them go; Updates and the count stay", async () => {
    const p = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await p.goto(beta!.base + '/?screen=settings&fail=app_info')
    const about = p.locator('section[aria-labelledby="s-about"]')
    await expect.poll(() => about.textContent(), { timeout: 30_000 }).toContain("The build's details could not be read:")
    const terms = await about.locator('dl.files dt').allInnerTexts()
    expect(terms).toEqual(['Updates'])
    expect(await about.getByRole('switch', { name: /Count this install/ }).count()).toBe(1)
    // "Flags are saved to the file above" only where the Flags row is drawn above it
    expect(await about.textContent()).not.toContain('the file above')
    await p.close()
  }, 90_000)

  it('UX-2 54 on a beta build that reads its details: the three file rows, Updates, and the flag sentence', async () => {
    const p = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await p.goto(beta!.base + '/?screen=settings')
    const about = p.locator('section[aria-labelledby="s-about"]')
    await about.locator('[data-section="about"]:not([data-testid])').waitFor({ state: 'attached', timeout: 30_000 })
    expect(await about.locator('dl.files dt').allInnerTexts()).toEqual(['Log file', 'Flags', 'Data folder', 'Updates'])
    expect(await about.textContent()).toContain('Flags are saved to the file above')
    await p.close()
  }, 90_000)

  it('a dev build shows no switch', async () => {
    const p = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await p.goto(dev!.base + '/?screen=settings')
    await p.locator('[data-section="about"]:not([data-testid])').waitFor({ state: 'attached', timeout: 30_000 })
    expect(await p.getByRole('switch', { name: /Count this install/ }).count()).toBe(0)
    await p.close()
  }, 90_000)
})
