/**
 * UX-1 C settings (DESIGN.md "UX-1"; review/scratch/ux1/fixes-settings.md) in the harness browser: the inline confirmations
 * by keyboard (focus in, Esc out, focus back: settings#6), the licence buttons' expanded state (#13), the skeletons as the
 * sections will stand (#2-4, #12) and the error states that were missing (#5, #15). Chromium by default, WebKit with
 * ZUGZWANG_HARNESS_BROWSER=webkit. Skipped without the private fixtures.
 */
import { existsSync } from 'node:fs'
import { createServer as netServer } from 'node:net'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { afterAll, beforeAll, describe, expect, it } from 'vitest'
import type { Browser, Page } from 'playwright'
import { harnessBrowser, harnessBrowserInstalled, harnessBrowserName } from '../../../harness/browser'
import { createServer, type ViteDevServer } from 'vite'
import { LARGER_MODEL_SENTENCE } from '../maia/maiaModel'
import { BOOK_SWITCH_LINE } from './settingsModel'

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
type Req = { method: string }
const requests = (p: Page) => p.evaluate(() => (window as unknown as { __harness: { requestLog: Req[] } }).__harness.requestLog.map((r) => r.method))
/** the focused element's text and whether it sits inside `sel` */
const focused = (p: Page, sel: string) =>
  p.evaluate((s) => {
    const a = document.activeElement as HTMLElement | null
    return { text: a?.textContent?.trim() ?? '', inside: !!a?.closest(s) }
  }, sel)
const sec = (p: Page, id: string) => p.locator(`section[aria-labelledby="${id}"]`)

async function open(query = ''): Promise<Page> {
  const p = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
  await p.goto(base + '/?screen=settings' + query)
  return p
}

describe.skipIf(!ready)(`UX-1 C settings [${harnessBrowserName}]`, () => {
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

  it('Restore asks with the focus on Cancel; Esc and Cancel close it and give the focus back to Restore…', async () => {
    const p = await open()
    const backups = p.locator('[data-testid=settings-backups]')
    const restore = backups.getByRole('button', { name: 'Restore…' })
    await backups.locator('[data-testid=backup-last]').waitFor()
    await expect.poll(() => restore.isEnabled()).toBe(true)
    await restore.focus()
    await p.keyboard.press('Enter')
    await backups.getByRole('alertdialog').waitFor()
    expect(await focused(p, '[role=alertdialog]')).toEqual({ text: 'Cancel', inside: true })
    await p.keyboard.press('Escape')
    await expect.poll(() => backups.getByRole('alertdialog').count()).toBe(0)
    expect(await focused(p, '[data-testid=settings-backups]')).toEqual({ text: 'Restore…', inside: true })
    await p.keyboard.press('Enter')
    await backups.getByRole('alertdialog').waitFor()
    await p.keyboard.press('Enter') // on Cancel
    await expect.poll(() => backups.getByRole('alertdialog').count()).toBe(0)
    expect((await focused(p, '[data-testid=settings-backups]')).text).toBe('Restore…')
    expect(await requests(p)).not.toContain('backup_restore')
    await p.close()
  }, 60_000)

  it('Delete account asks with the focus on Keep it; Esc closes it and gives the focus back', async () => {
    const p = await open()
    const del = sec(p, 's-friends').getByRole('button', { name: 'Delete account' })
    await del.waitFor()
    await del.focus()
    await p.keyboard.press('Enter')
    await sec(p, 's-friends').getByRole('button', { name: 'Delete it' }).waitFor()
    expect((await focused(p, 'section')).text).toBe('Keep it')
    await p.keyboard.press('Escape')
    await expect.poll(() => sec(p, 's-friends').getByRole('button', { name: 'Delete it' }).count()).toBe(0)
    expect((await focused(p, 'section')).text).toBe('Delete account')
    expect(await requests(p)).not.toContain('friends_delete_account')
    await p.close()
  }, 60_000)

  it("the licence buttons say which one is open", async () => {
    const p = await open()
    const own = sec(p, 's-about').getByRole('button', { name: 'Zugzwang licence' })
    await own.waitFor()
    expect(await own.getAttribute('aria-expanded')).toBe('false')
    await own.click()
    await sec(p, 's-about').locator('pre.lic').waitFor()
    expect(await own.getAttribute('aria-expanded')).toBe('true')
    expect(await sec(p, 's-about').getByRole('button', { name: 'Stockfish licence' }).getAttribute('aria-expanded')).toBe('false')
    await own.click()
    await expect.poll(() => own.getAttribute('aria-expanded')).toBe('false')
    await p.close()
  }, 60_000)

  it('while the replies are read, each section draws its fixed words and its buttons disabled', async () => {
    const p = await open('&latency=4000')
    const backups = p.locator('[data-testid=settings-backups]')
    await backups.getByRole('button', { name: 'Back up now' }).waitFor()
    expect(await backups.getByRole('button', { name: 'Back up now' }).isDisabled()).toBe(true)
    expect(await backups.getByRole('button', { name: 'Restore…' }).isDisabled()).toBe(true)
    expect(await backups.textContent()).toContain('keeps its newest')
    expect(await backups.getAttribute('aria-busy')).toBe('true')
    expect(await sec(p, 's-book').getByRole('status').count()).toBe(1)
    expect(await sec(p, 's-book').getByText(BOOK_SWITCH_LINE).count()).toBe(1)
    expect(await sec(p, 's-maia').getByText(LARGER_MODEL_SENTENCE).count()).toBe(1)
    expect(await sec(p, 's-backups').locator('[data-section=line-checks]').getByRole('button', { name: 'Delete all…' }).isDisabled()).toBe(true)
    for (const name of ['Source code', 'Stockfish 18 source']) expect(await sec(p, 's-about').getByRole('button', { name }).isDisabled(), name).toBe(true)
    expect(await sec(p, 's-about').locator('[data-section=about]').getAttribute('role')).toBe('status')
    // and the replies land in the same places
    await expect.poll(() => backups.locator('[data-testid=backup-last]').count(), { timeout: 15_000 }).toBe(1)
    expect(await sec(p, 's-book').getByText(BOOK_SWITCH_LINE).count()).toBe(1)
    await p.close()
  }, 60_000)

  it('a line-check count that could not be read is said, with Try again', async () => {
    const p = await open('&fail=line_checks_status')
    const row = sec(p, 's-backups').locator('[data-section=line-checks]')
    await expect.poll(() => row.textContent()).toContain('Your line checks could not be read:')
    expect(await row.getByRole('button', { name: 'Try again' }).count()).toBe(1)
    await p.close()
  }, 60_000)

  it('a Friends status that could not be read is said, with Try again (no longer "Opening…" for ever)', async () => {
    const p = await open('&fail=friends_status')
    const friends = sec(p, 's-friends')
    await expect.poll(() => friends.textContent()).toContain('Your Friends account could not be read.')
    expect(await friends.getByRole('button', { name: 'Try again' }).count()).toBe(1)
    expect(await friends.textContent()).not.toContain('Opening…')
    await p.close()
  }, 60_000)
})
