/**
 * FIX-1 E4 (APPROVED 2026-12-02) in the harness browser: Settings → Backups shows the last backup, "Back up now" makes
 * one, and Restore asks first, then asks the backend for it and restarts it (the backend stopped, the window reloaded).
 * The harness keeps the backups in memory (welcomeHarness.ts); the backend's side is tests/test_fix1_backups.py. Skipped
 * without the private fixtures.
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
type Req = { method: string; params: Record<string, unknown> }
const requests = (p: Page) => p.evaluate(() => (window as unknown as { __harness: { requestLog: Req[] } }).__harness.requestLog.map((r) => ({ method: r.method, params: r.params })))

const section = (p: Page) => p.locator('[data-testid=settings-backups]')

describe.skipIf(!ready)(`Settings → Backups (FIX-1 E4) [${harnessBrowserName}]`, () => {
  beforeAll(up, 60_000)
  afterAll(down)

  it('shows the last backup and makes one on "Back up now"', async () => {
    const p = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await p.goto(base + '/?screen=settings')
    await expect.poll(() => section(p).locator('[data-testid=backup-last]').textContent()).toMatch(/at 20:14, weekly, 324 MB$/)
    expect(await section(p).textContent()).toContain('keeps its newest three')
    await section(p).getByRole('button', { name: 'Back up now' }).click()
    await expect.poll(() => section(p).locator('[data-testid=backup-last]').textContent()).toContain('made by you')
    expect((await requests(p)).find((x) => x.method === 'backup_now')?.params).toEqual({ kind: 'manual' })
    // the app's own past three removed, the one made outside the app kept
    const opts = await section(p).locator('option').allTextContents()
    expect(opts.filter((o) => !o.includes('made outside the app'))).toHaveLength(3)
    expect(opts.filter((o) => o.includes('made outside the app'))).toHaveLength(1)
    await p.close()
  }, 60_000)

  it('says when there is none, when a backup fails, and how the last restore went', async () => {
    const p = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await p.goto(base + '/?screen=settings&state=backups-none')
    await expect.poll(() => section(p).locator('[data-testid=backup-last]').textContent()).toBe('None yet')
    expect(await section(p).getByRole('button', { name: 'Restore…' }).count()).toBe(0)
    await p.goto(base + '/?screen=settings&state=backups-fail')
    await section(p).getByRole('button', { name: 'Back up now' }).click()
    await expect.poll(() => section(p).textContent()).toContain('The backup failed: disk full')
    await p.goto(base + '/?screen=settings&state=backups-restored')
    await expect.poll(() => section(p).textContent()).toMatch(/Restored the backup from .* today at 09:30\.|Restored the backup from on 24 Nov at 19:02/)
    await p.goto(base + '/?screen=settings&state=backups-restore-failed')
    await expect.poll(() => section(p).textContent()).toContain('The last restore did not happen, and your games were left as they were')
    await p.close()
  }, 60_000)

  it('a restart that fails says the restore is still set for the next start', async () => {
    const p = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await p.goto(base + '/?screen=settings&state=backups-restart-fails')
    await section(p).getByRole('button', { name: 'Restore…' }).click()
    await section(p).getByRole('alertdialog').getByRole('button', { name: 'Restore and restart' }).click()
    await expect.poll(() => section(p).textContent()).toContain('The restore is set for the next start, but the backend could not be restarted (the backend did not stop). Quit and reopen the app to finish it.')
    expect((await requests(p)).filter((x) => x.method === 'backup_restore')).toHaveLength(1)
    await p.close()
  }, 60_000)

  it('Restore asks first, then asks the backend with the chosen file and restarts it', async () => {
    const p = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await p.goto(base + '/?screen=settings')
    await section(p).locator('select').waitFor()
    const files = await section(p).locator('option').evaluateAll((os) => os.map((o) => (o as HTMLOptionElement).value))
    await section(p).locator('select').selectOption(files[1])
    await section(p).getByRole('button', { name: 'Restore…' }).click()
    const ask = section(p).getByRole('alertdialog')
    expect(await ask.textContent()).toContain('in place of your current games and analysis? They are backed up first, then the app restarts its backend.')
    await ask.getByRole('button', { name: 'Cancel' }).click()
    expect((await requests(p)).some((x) => x.method === 'backup_restore')).toBe(false)
    // the request log does not survive the reload: kept in sessionStorage as it is made
    await p.evaluate(() => {
      const log = (window as unknown as { __harness: { requestLog: { method: string; params: unknown }[] } }).__harness.requestLog
      const push = log.push.bind(log)
      log.push = (...xs) => {
        for (const x of xs) if (x.method === 'backup_restore') sessionStorage.setItem('restore', JSON.stringify(x.params))
        return push(...xs)
      }
    })
    await section(p).getByRole('button', { name: 'Restore…' }).click()
    const reloaded = p.waitForEvent('load', { timeout: 10_000 })
    await section(p).getByRole('alertdialog').getByRole('button', { name: 'Restore and restart' }).click()
    await reloaded
    expect(JSON.parse((await p.evaluate(() => sessionStorage.getItem('restore')))!)).toEqual({ file: files[1] })
    await section(p).locator('[data-testid=backup-last]').waitFor()
    await p.close()
  }, 60_000)
})
