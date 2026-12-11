/**
 * FIX-1 E4: the updater's notice when the backup before an update failed (UpdateNotice.svelte, as a beta build shows
 * it; harness/notices.html): "Try again" goes back through the install (UpdateCheck's install: the backup first,
 * updateFlow.ts), "Update anyway" to the download alone, "Later" closes it. The wiring to UpdateCheck read from its source
 * (UpdateCheck runs only in a beta build with the updater plugin). Skipped without the harness browser.
 */
import { readFileSync } from 'node:fs'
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

describe.skipIf(!harnessBrowserInstalled())(`the update's notice after a failed backup (FIX-1 E4) [${harnessBrowserName}]`, () => {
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

  it('offers Try again (the install, which backs up first), Update anyway (the download alone) and Later', async () => {
    const p = await browser!.newPage({ viewport: { width: 1280, height: 720 } })
    await p.goto(base + '/notices.html?phase=backup-failed')
    const notice = p.locator('.update')
    expect(await notice.textContent()).toContain('The backup before the update failed: disk full. Updating anyway goes ahead without it.')
    for (const [label, call] of [['Try again', 'install'], ['Update anyway', 'anyway'], ['Later', 'later']]) {
      await notice.getByRole('button', { name: label }).click()
      expect(await p.evaluate(() => (window as unknown as { __clicks: string[] }).__clicks.at(-1))).toBe(call)
    }
    // "Try again" is the filled one (UX-2 44: ui/Button's primary; was the legacy .btn-accent)
    expect(await notice.getByRole('button', { name: 'Try again' }).getAttribute('class')).toMatch(/\bprimary\b/)
    await p.close()
  }, 60_000)

  it('UpdateCheck wires install (the backup first) to Try again and download to Update anyway', () => {
    const src = readFileSync(resolve(here, 'UpdateCheck.svelte'), 'utf8')
    // UPDATE-1 D: a required update's and a downloaded update's buttons go elsewhere; the offer's stay install and download
    expect(src).toMatch(/oninstall=\{phase === 'required-failed' \? \(\) => runRequiredUpdate\(\) : phase === 'ready' \? \(\) => installNow\(true\) : install\}/)
    expect(src).toMatch(/onanyway=\{phase === 'required-failed' \? \(\) => runRequiredUpdate\(true\) : download\}/)
    const install = src.slice(src.indexOf('async function install()'), src.indexOf('async function download()'))
    expect(install).toMatch(/installAfterBackup\(/)
  })
})
