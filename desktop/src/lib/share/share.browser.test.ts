/**
 * FIX-1 D (APPROVED 2026-12-02): Share (Copy PGN, Save as .pgn) from Review's header and from a Games row. Headless Chromium
 * (or WebKit) over the fake sidecar (game_pgn and save_game_pgn answered in memory, the save dialog answered by an init
 * script, the clipboard recorded): the two options reach the sidecar, are remembered, the copied text is the sidecar's, the
 * save goes to the dialog's path, Escape closes, and the popover sits inside the window. Skipped when the browser or the
 * private fixtures are not installed.
 */
import { existsSync } from 'node:fs'
import { createServer as netServer } from 'node:net'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { afterAll, beforeAll, describe, expect, it } from 'vitest'
import type { Browser, Page } from 'playwright'
import { harnessBrowser, harnessBrowserInstalled } from '../../../harness/browser'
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

beforeAll(async () => {
  if (!ready) return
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

type Req = { method: string; params: Record<string, unknown> }

async function page(path: string): Promise<Page> {
  const p = await browser!.newPage({ viewport: { width: 1440, height: 900 } })
  await p.addInitScript(() => {
    const w = window as unknown as Record<string, unknown>
    w.__copied = [] as string[]
    Object.defineProperty(navigator, 'clipboard', {
      configurable: true,
      value: { writeText: async (t: string) => void (w.__copied as string[]).push(t) },
    })
    w.__TAURI_INTERNALS__ = {
      invoke: async (cmd: string) => (cmd === 'plugin:dialog|save' ? '/home/demo/Documents/shared game' : null),
      transformCallback: () => 0,
    }
  })
  await p.goto(`${base}${path}`)
  return p
}
const requests = (p: Page, method: string) =>
  p.evaluate((m) => (window as unknown as { __harness: { requestLog: Req[] } }).__harness.requestLog.filter((r) => r.method === m), method) as Promise<Req[]>
const copied = (p: Page) => p.evaluate(() => (window as unknown as { __copied: string[] }).__copied)

/** the popover's box inside the window and its own content unclipped */
async function inside(p: Page) {
  return p.locator('[data-testid=share-pgn]').evaluate((el) => {
    const r = el.getBoundingClientRect()
    return {
      inWindow: r.left >= 0 && r.top >= 0 && r.right <= innerWidth && r.bottom <= innerHeight,
      overflow: el.scrollWidth > el.clientWidth || el.scrollHeight > el.clientHeight,
    }
  })
}

describe.skipIf(!ready)('Share a game as PGN', () => {
  it("Review's header: Copy PGN with the options, remembered; Save as .pgn to the dialog's path; Escape closes", async () => {
    const p = await page('/?screen=review&game=main')
    await p.getByRole('tab', { name: 'Report' }).waitFor()
    await p.getByRole('button', { name: 'Share', exact: true }).click()
    const pop = p.getByRole('dialog', { name: 'Share this game' })
    await pop.waitFor()
    expect(await inside(p)).toEqual({ inWindow: true, overflow: false })

    await pop.getByRole('button', { name: 'Copy PGN' }).click()
    await pop.getByText('Copied').waitFor()
    let reqs = await requests(p, 'game_pgn')
    expect(reqs.at(-1)!.params).toMatchObject({ labels: false, explanations: false })
    expect((await copied(p)).at(-1)).toContain('1. e4 e5 *')

    await pop.getByLabel(/Move labels as symbols/).check()
    await pop.getByLabel('Explanations as comments').check()
    await pop.getByRole('button', { name: 'Copy PGN' }).click()
    await p.waitForFunction(() => (window as unknown as { __copied: string[] }).__copied.length === 2)
    reqs = await requests(p, 'game_pgn')
    expect(reqs.at(-1)!.params).toMatchObject({ labels: true, explanations: true })
    expect((await copied(p)).at(-1)).toContain('1. e4 $1 { A centre pawn. } e5')

    await pop.getByRole('button', { name: 'Save as .pgn…' }).click()
    await pop.getByText('Saved as shared game.pgn').waitFor()
    const saves = await requests(p, 'save_game_pgn')
    expect(saves).toHaveLength(1)
    expect(saves[0].params).toMatchObject({ path: '/home/demo/Documents/shared game', labels: true, explanations: true })

    await p.keyboard.press('Escape')
    await pop.waitFor({ state: 'detached' })
    // remembered: opened again, both still ticked; the run Review shows goes with the request
    await p.getByRole('button', { name: 'Share', exact: true }).click()
    await expect.poll(() => pop.getByLabel('Explanations as comments').isChecked()).toBe(true)
    expect(await pop.getByLabel(/Move labels as symbols/).isChecked()).toBe(true)
    expect(typeof (await requests(p, 'game_pgn')).at(-1)!.params.run_id).toBe('number')
    // a click outside closes it; opening ··· closes it too
    await p.mouse.click(700, 600)
    await pop.waitFor({ state: 'detached' })
    await p.getByRole('button', { name: 'Share', exact: true }).click()
    await pop.waitFor()
    // a click on ··· (under the veil) closes it too, as any click outside does
    const more = await p.getByRole('button', { name: 'More actions' }).boundingBox()
    await p.mouse.click(more!.x + more!.width / 2, more!.y + more!.height / 2)
    await pop.waitFor({ state: 'detached' })
    await p.close()
  }, 60_000)

  it("a Games row's Share button opens the popover for that row's game, inside the window", async () => {
    const p = await page('/?screen=games')
    const btn = p.locator('.row > .share').first()
    await btn.waitFor({ state: 'attached' })
    await p.locator('.row').first().hover()
    await btn.click()
    const pop = p.getByRole('dialog', { name: 'Share this game' })
    await pop.waitFor()
    expect(await btn.getAttribute('aria-expanded')).toBe('true')
    expect(await inside(p)).toEqual({ inWindow: true, overflow: false })
    await pop.getByRole('button', { name: 'Copy PGN' }).click()
    await pop.getByText('Copied').waitFor()
    const id = (await requests(p, 'game_pgn')).at(-1)!.params.game_id
    expect(typeof id).toBe('number')
    await p.keyboard.press('Escape')
    await pop.waitFor({ state: 'detached' })
    await p.close()
  }, 60_000)
})
