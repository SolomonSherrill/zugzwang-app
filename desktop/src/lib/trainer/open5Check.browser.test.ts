/**
 * OPEN-5 F1 (DESIGN.md "OPEN-5"; owner, 2026-12-01): the picked line is engine-checked first; Learn and Test wait for it,
 * shown as being checked, then start. In the harness (?state=trainer2): ?linecheck=slow makes the line's check run (progress
 * 3 of 12 at 150 ms, done at 900 ms); without it the line needs nothing and starts at once. Chromium by default, WebKit with
 * ZUGZWANG_HARNESS_BROWSER=webkit; skipped without the private fixtures.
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
const sent = (p: Page, method: string) =>
  p.evaluate((m) => (window as unknown as { __harness: { requestLog: { method: string; params: Record<string, unknown> }[] } }).__harness.requestLog.filter((r) => r.method === m), method)

async function rlPage(q: string): Promise<Page> {
  const p = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
  await p.goto(`${base}/?screen=trainer&state=trainer2${q}`)
  await p.getByRole('button', { name: /^Ruy Lopez/ }).first().click()
  await p.locator('[data-testid="opening-progress"]').waitFor({ timeout: 15_000 })
  await p.locator('.lines button', { hasText: /^Berlin Defense/ }).first().click()
  return p
}

describe.skipIf(!ready)(`OPEN-5 F1, the picked line checked first [${harnessBrowserName}]`, () => {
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

  it('Train this line: the line is checked, shown as being checked, then the run starts', async () => {
    const p = await rlPage('&linecheck=slow')
    await p.getByRole('button', { name: /^Train this line/ }).click()
    const st = p.locator('[data-testid="line-check"]')
    await st.waitFor({ timeout: 5_000 })
    expect(await st.innerText()).toMatch(/^Checking this line with the engine/)
    await expect.poll(() => st.innerText(), { timeout: 5_000 }).toMatch(/3 of 12 positions/)
    // still on the opening's page while it is checked: no run yet, the button says so
    expect(await p.getByRole('button', { name: 'Checking…' }).isDisabled()).toBe(true)
    expect(await p.getByRole('button', { name: 'Hint' }).count()).toBe(0)
    const asked = await sent(p, 'trainer_check_line')
    expect(asked.at(-1)!.params).toMatchObject({ family: 'Ruy Lopez', color: 'white', name: 'Ruy Lopez: Berlin Defense' })
    // done: the status goes, the line is read again, the run starts
    await st.waitFor({ state: 'detached', timeout: 5_000 })
    await expect.poll(() => p.getByRole('button', { name: 'Hint' }).count(), { timeout: 5_000 }).toBe(1)
    await p.close()
  }, 60_000)

  it('Learn waits the same way', async () => {
    const p = await rlPage('&linecheck=slow')
    await p.getByRole('button', { name: 'Learn', exact: true }).click()
    await p.getByRole('button', { name: /^Learn this line/ }).click()
    await p.locator('[data-testid="line-check"]').waitFor({ timeout: 5_000 })
    expect(await p.locator('[data-testid="learn-pass"], .pass').count()).toBe(0)
    await p.locator('[data-testid="line-check"]').waitFor({ state: 'detached', timeout: 5_000 })
    await expect.poll(() => p.getByText(/Pass 1|pass 1/).count(), { timeout: 5_000 }).toBeGreaterThan(0)
    await p.close()
  }, 60_000)

  it('Train this opening: its next line is checked before it starts', async () => {
    const p = await rlPage('&linecheck=slow')
    await p.getByRole('button', { name: /^Train this opening/ }).click()
    await p.locator('[data-testid="line-check"]').waitFor({ timeout: 5_000 })
    expect(await p.locator('[data-testid="opening-training"]').count()).toBe(0)
    await p.locator('[data-testid="opening-training"]').waitFor({ timeout: 5_000 })
    await p.close()
  }, 60_000)

  it('while a line is checked: Enter does not start another, a colour change lets the wait go', async () => {
    const p = await rlPage('&linecheck=slow')
    await p.getByRole('button', { name: /^Train this line/ }).click()
    await p.locator('[data-testid="line-check"]').waitFor({ timeout: 5_000 })
    await p.keyboard.press('Enter')
    expect(await p.locator('[data-testid="opening-training"]').count()).toBe(0)
    await p.getByRole('button', { name: 'Black', exact: true }).click()
    await p.locator('[data-testid="line-check"]').waitFor({ state: 'detached', timeout: 5_000 })
    await p.waitForTimeout(1_200) // past the check's end: nothing starts by itself
    expect(await p.getByRole('button', { name: 'Hint' }).count()).toBe(0)
    expect(await p.locator('[data-testid="opening-training"]').count()).toBe(0)
    await p.close()
  }, 60_000)

  it('a line with nothing left to judge starts at once, no status shown', async () => {
    const p = await rlPage('')
    await p.getByRole('button', { name: /^Train this line/ }).click()
    await expect.poll(() => p.getByRole('button', { name: 'Hint' }).count(), { timeout: 5_000 }).toBe(1)
    expect((await sent(p, 'trainer_check_line')).length).toBe(1)
    await p.close()
  }, 60_000)
})
