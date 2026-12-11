/**
 * UPDATE-1 D (UPDATES.md U9, U16, U7): the required update's overlay (harness/required.html) and the notices' new states
 * (harness/notices.html: an offer with its notes, a downloaded update, a failed required update with its buttons, the rules file's
 * lines), as a beta build shows them. Layout by DOM checks: the card and each notice inside the viewport, no text overflowing its
 * box. Skipped without the harness browser.
 */
import { createServer as netServer } from 'node:net'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { afterAll, beforeAll, describe, expect, it } from 'vitest'
import type { Browser } from 'playwright'
import { harnessBrowser, harnessBrowserInstalled, harnessBrowserName } from '../../harness/browser'
import { createServer, type ViteDevServer } from 'vite'

const here = dirname(fileURLToPath(import.meta.url))
const desktop = resolve(here, '..', '..')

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

describe.skipIf(!harnessBrowserInstalled())(`the required update and the new notices (UPDATE-1 D) [${harnessBrowserName}]`, () => {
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

  async function page(path: string) {
    const p = await browser!.newPage({ viewport: { width: 1280, height: 720 } })
    await p.goto(base + path)
    return p
  }
  const clicked = (p: Awaited<ReturnType<typeof page>>) => p.evaluate(() => (window as unknown as { __clicks: string[] }).__clicks.at(-1))
  /** the box inside the viewport and nothing in it wider than its box */
  async function fits(p: Awaited<ReturnType<typeof page>>, sel: string) {
    return p.locator(sel).first().evaluate((el) => {
      const r = el.getBoundingClientRect()
      const over = [el, ...el.querySelectorAll('*')].filter((e) => e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).overflow !== 'visible')
      return { inside: r.left >= 0 && r.top >= 0 && r.right <= innerWidth && r.bottom <= innerHeight, over: over.length, pageScrolls: document.documentElement.scrollHeight > innerHeight }
    })
  }

  it('the offer says a line of what is new', async () => {
    const p = await page('/notices.html?phase=offer&notes=1')
    expect(await p.locator('.update').textContent()).toContain('Sync can be paused for one site')
    expect(await fits(p, '.update')).toEqual({ inside: true, over: 0, pageScrolls: false })
    await p.close()
  }, 60_000)

  it('a downloaded update says it installs on close, with Restart now and Dismiss', async () => {
    const p = await page('/notices.html?phase=ready')
    const n = p.locator('.update')
    expect(await n.textContent()).toContain('is downloaded. It installs when you close the Zugzwang window.')
    await n.getByRole('button', { name: 'Restart now' }).click()
    expect(await clicked(p)).toBe('install')
    await n.getByRole('button', { name: 'Dismiss' }).click()
    expect(await clicked(p)).toBe('later')
    await p.close()
  }, 60_000)

  it('a failed required update says why and that Sync is off; Update anyway only after a failed backup', async () => {
    const p = await page('/notices.html?phase=required-failed&anyway=1')
    const n = p.locator('.update')
    expect(await n.textContent()).toContain('The backup before the update failed (disk full). Sync is off until it updates.')
    expect((await n.getByRole('button').allTextContents()).map((t) => t.trim())).toEqual(['Try again', 'Update anyway', 'Dismiss'])
    await n.getByRole('button', { name: 'Update anyway' }).click()
    expect(await clicked(p)).toBe('anyway')
    expect(await fits(p, '.update')).toEqual({ inside: true, over: 0, pageScrolls: false })
    await p.close()
  }, 60_000)

  it('a failed download or install offers a report', async () => {
    const p = await page('/notices.html?phase=required-failed&report=1')
    const n = p.locator('.update')
    expect((await n.getByRole('button').allTextContents()).map((t) => t.trim())).toEqual(['Try again', 'Send a report', 'Dismiss'])
    await n.getByRole('button', { name: 'Send a report' }).click()
    expect(await clicked(p)).toBe('report')
    await p.close()
  }, 60_000)

  it.each([
    ['checking', 'Looking for the newest version…'],
    ['backing-up', 'Backing up your games…'],
    ['downloading', 'Downloading 0.1.0-beta.38… 40%'],
    ['installing', 'Installing 0.1.0-beta.38…'],
    ['restarting', 'Restarting…'],
  ])('the overlay while %s says why and how far, over the whole window, with no button', async (phase, line) => {
    const p = await page('/required.html?phase=' + phase)
    const o = p.locator('.required')
    expect(await o.getAttribute('role')).toBe('alertdialog')
    expect(await o.locator('h1').textContent()).toBe('Zugzwang needs an update')
    expect(await o.locator('.why').textContent()).toContain('Your games are backed up first')
    expect((await o.locator('.line').textContent())?.trim()).toBe(line)
    expect(await o.locator('button').count()).toBe(0)
    const cover = await o.evaluate((el) => { const r = el.getBoundingClientRect(); return [r.left, r.top, r.width, r.height] })
    expect(cover).toEqual([0, 0, 1280, 720])
    expect(await fits(p, '.required .card')).toEqual({ inside: true, over: 0, pageScrolls: false })
    await p.close()
  }, 60_000)

  it("the rules file's banner and a synced site's off message are lines of their own", async () => {
    const p = await page('/notices.html?phase=hidden&rules=1')
    const lines = p.locator('.rules-line')
    await lines.first().waitFor()
    expect(await lines.count()).toBe(2)
    expect(await lines.nth(1).textContent()).toContain('Sync with Chess.com is paused')
    await lines.first().getByRole('button', { name: 'Dismiss' }).click()
    expect(await lines.count()).toBe(1)
    await p.close()
  }, 60_000)

  it('the cover holds the focus, the rest of the page is inert, and no key reaches the window (check-D.md round 2, 6)', async () => {
    const p = await page('/required.html?phase=downloading')
    const got = await p.evaluate(() => {
      const cover = document.querySelector('.required')!
      const others = [...document.body.children].filter((el) => el !== cover && !(el instanceof HTMLScriptElement))
      let reached = 0
      window.addEventListener('keydown', () => reached++)
      document.body.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', metaKey: true, bubbles: true }))
      document.body.dispatchEvent(new KeyboardEvent('keydown', { key: 'Tab', bubbles: true }))
      return {
        focused: document.activeElement === cover,
        others: others.length,
        inert: others.every((el) => (el as HTMLElement).inert),
        reached,
      }
    })
    expect(got).toEqual({ focused: true, others: got.others, inert: true, reached: 0 })
    expect(got.others).toBeGreaterThan(0)
    await p.close()
  }, 60_000)
})
