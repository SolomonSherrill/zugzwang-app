/**
 * REPORTS-1 C (STATS.md "REPORTS-1", R4-R7): the quiet line, the dialog, the switch and Flag this's "Send to the developer", in the
 * browser harness (the fake sidecar builds a fixed report and keeps what is sent in memory: window.__harness.reportLog; nothing goes
 * anywhere). A beta build and a dev build, each its own server. Skipped without the harness browser or the private fixtures, as
 * installCount.browser.test.ts is.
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
async function harness(beta: boolean): Promise<{ server: ViteDevServer; base: string }> {
  const port = await freePort()
  const server = await createServer({
    configFile: resolve(desktop, 'vite.harness.config.ts'),
    define: { __BETA__: JSON.stringify(beta) },
    cacheDir: resolve(desktop, '.vite-harness', beta ? 'reports1-beta' : 'reports1-dev'),
    server: { port, strictPort: true, host: '127.0.0.1' },
    logLevel: 'silent',
  })
  await server.listen()
  return { server, base: `http://127.0.0.1:${port}` }
}

let beta: { server: ViteDevServer; base: string } | null = null
let dev: { server: ViteDevServer; base: string } | null = null
let browser: Browser | null = null

const sent = (p: Page) => p.evaluate(() => (window as unknown as { __harness: { reportLog: string[] } }).__harness.reportLog.slice())
/** an error nothing catches, as the window sees it */
const throwOne = (p: Page, message: string) =>
  p.evaluate((m) => {
    setTimeout(() => {
      throw new TypeError(m)
    })
  }, message)

async function home(base: string, prefs?: Record<string, unknown>): Promise<Page> {
  const p = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
  if (prefs) await p.addInitScript((v) => localStorage.setItem('zugzwang.prefs', v), JSON.stringify(prefs))
  await p.goto(base + '/?screen=home')
  await p.locator('main.content').waitFor({ timeout: 30_000 })
  await p.waitForTimeout(500)
  return p
}

describe.skipIf(!ready)(`error reports (REPORTS-1 C) [${harnessBrowserName}]`, () => {
  beforeAll(async () => {
    ;[beta, dev] = await Promise.all([harness(true), harness(false)])
    browser = await harnessBrowser.launch({ headless: true })
  }, 120_000)
  afterAll(async () => {
    await browser?.close()
    await beta?.server.close()
    await dev?.server.close()
  })

  it('a beta build: the line, the dialog showing exactly the text, Send, "Sent. Thank you."; an identical error is not offered again', async () => {
    const p = await home(beta!.base)
    await throwOne(p, 'x is undefined')
    const line = p.getByTestId('report-line')
    await line.waitFor({ timeout: 10_000 })
    expect(await line.textContent()).toContain('Something went wrong.')
    await line.getByRole('button', { name: 'Send a report' }).click()
    const dlg = p.getByRole('dialog', { name: 'Send a report' })
    await dlg.waitFor()
    expect(await dlg.textContent()).toContain("This is exactly what will be sent to Zugzwang's developer.")
    const shown = (await p.getByTestId('report-text').textContent()) ?? ''
    expect(JSON.parse(shown)).toMatchObject({ report: 'error', where: 'app', error: 'TypeError', message: 'x is undefined' })
    await dlg.getByRole('button', { name: 'Send', exact: true }).click()
    await expect.poll(() => p.getByTestId('report-status').textContent()).toBe('Sent. Thank you.')
    expect(await sent(p)).toEqual([shown])
    await dlg.getByRole('button', { name: 'Close' }).click()
    await expect.poll(() => line.count()).toBe(0)
    await throwOne(p, 'x is undefined')
    await p.waitForTimeout(800)
    expect(await line.count()).toBe(0)
    await p.close()
  }, 90_000)

  it("Don't send sends nothing; ✕ dismisses the line", async () => {
    const p = await home(beta!.base)
    await throwOne(p, 'y is undefined')
    const line = p.getByTestId('report-line')
    await line.waitFor({ timeout: 10_000 })
    await line.getByRole('button', { name: 'Send a report' }).click()
    await p.getByRole('dialog').getByRole('button', { name: "Don't send" }).click()
    expect(await p.getByRole('dialog').count()).toBe(0)
    await line.getByRole('button', { name: 'Dismiss' }).click()
    expect(await line.count()).toBe(0)
    expect(await sent(p)).toEqual([])
    await p.close()
  }, 90_000)

  it('the server refusing: "Not sent: <why>"', async () => {
    const p = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await p.goto(beta!.base + '/?screen=home&state=report-send-fails')
    await p.locator('main.content').waitFor({ timeout: 30_000 })
    await throwOne(p, 'z is undefined')
    await p.getByTestId('report-line').getByRole('button', { name: 'Send a report' }).click({ timeout: 10_000 })
    await p.getByRole('dialog').getByRole('button', { name: 'Send', exact: true }).click()
    await expect.poll(() => p.getByTestId('report-status').textContent()).toBe("Not sent: Zugzwang's server answered 503.")
    await p.close()
  }, 90_000)

  it('a dev build: the text shown, Send off, "A development build never sends reports."', async () => {
    const p = await home(dev!.base)
    await throwOne(p, 'x is undefined')
    await p.getByTestId('report-line').getByRole('button', { name: 'Send a report' }).click({ timeout: 10_000 })
    const dlg = p.getByRole('dialog', { name: 'Send a report' })
    expect(await p.getByTestId('report-text').textContent()).toContain('"report": "error"')
    expect(await dlg.getByRole('button', { name: 'Send', exact: true }).isDisabled()).toBe(true)
    expect(await p.getByTestId('report-status').textContent()).toBe('A development build never sends reports.')
    expect(await sent(p)).toEqual([])
    await p.close()
  }, 90_000)

  it('the switch on: sent without asking, "A report was sent." with "See what was sent"', async () => {
    const p = await home(beta!.base, { sendReports: true })
    await throwOne(p, 'w is undefined')
    const line = p.getByTestId('report-line')
    await line.waitFor({ timeout: 10_000 })
    expect(await line.textContent()).toContain('Something went wrong. A report was sent.')
    expect(await sent(p)).toHaveLength(1)
    await line.getByRole('button', { name: 'See what was sent' }).click()
    const dlg = p.getByRole('dialog', { name: 'What was sent' })
    expect(await p.getByTestId('report-text').textContent()).toBe((await sent(p))[0])
    expect(await dlg.getByRole('button', { name: 'Send', exact: true }).count()).toBe(0)
    await dlg.getByRole('button', { name: 'Close' }).click()
    await p.close()
  }, 90_000)

  it('About: "Send error reports automatically", off by default, in a beta build only', async () => {
    for (const [h, want] of [[beta!, 1], [dev!, 0]] as const) {
      const p = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
      await p.goto(h.base + '/?screen=settings')
      await p.locator('[data-section="about"]:not([data-testid])').waitFor({ state: 'attached', timeout: 30_000 })
      const sw = p.getByRole('switch', { name: /Send error reports automatically/ })
      expect(await sw.count()).toBe(want)
      if (want) {
        expect(await sw.getAttribute('aria-checked')).toBe('false')
        expect(await sw.textContent()).toContain('A report holds only what Send a report shows.')
        await sw.click()
        await expect.poll(() => p.evaluate(() => JSON.parse(localStorage.getItem('zugzwang.prefs') ?? '{}').sendReports)).toBe(true)
      }
      await p.close()
    }
  }, 90_000)

  it('a failed screen: "Send a report" under its error', async () => {
    const p = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await p.goto(beta!.base + '/?screen=review&game=main&state=report-throws')
    const box = p.getByTestId('screen-failed')
    await box.waitFor({ timeout: 30_000 })
    await box.getByRole('button', { name: 'Send a report' }).click({ timeout: 10_000 })
    expect(JSON.parse((await p.getByTestId('report-text').textContent()) ?? '{}').where).toBe('screen review')
    await p.close()
  }, 90_000)

  it('Flag this → "Send to the developer": the link only when ticked', async () => {
    const p = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await p.goto(beta!.base + '/?screen=review&game=main&ply=63')
    await p.getByRole('tab', { name: 'Moves' }).click({ timeout: 30_000 })
    await p.locator('.why .btn-flag').first().click({ timeout: 10_000 })
    await p.locator('.why .flag input').fill('the label is wrong')
    await p.getByTestId('flag-send').click()
    const dlg = p.getByRole('dialog', { name: 'Send a report' })
    await dlg.waitFor({ timeout: 10_000 })
    const before = JSON.parse((await p.getByTestId('report-text').textContent()) ?? '{}')
    expect(before).toMatchObject({ report: 'flag', note: 'the label is wrong' })
    expect(before.link).toBeUndefined()
    const box = dlg.getByRole('checkbox', { name: /Include the game's link/ })
    expect(await box.isChecked()).toBe(false)
    expect(await dlg.textContent()).toContain("The link opens the game's page, which shows the players' names.")
    await box.check()
    await expect.poll(async () => JSON.parse((await p.getByTestId('report-text').textContent()) ?? '{}').link).toBe('https://lichess.org/AbCd1234')
    await dlg.getByRole('button', { name: "Don't send" }).click()
    expect(await sent(p)).toEqual([])
    // DESIGN-1 (DS-D): the presses in the dialog did not close the flag form behind it, so the focus goes back to its Send (which
    // takes focus on its own click: WebKit does not focus a button on a click)
    await dlg.waitFor({ state: 'detached' })
    expect(await p.locator('.why .flag input').inputValue()).toBe('the label is wrong')
    await expect.poll(() => p.getByTestId('flag-send').evaluate((e) => document.activeElement === e)).toBe(true)
    await p.close()
  }, 90_000)
})
