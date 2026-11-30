/**
 * BOARD-2 C2: the captured pieces and the lead beside each name, in the browser harness at 1440 x 940: Review (the main
 * game, counted as board/captured.ts counts it from the game's moves), a variation follows the board (Analyse a position),
 * a friend game in Play, Zen mode hides them with the names, and long names never overlap them (S7's names). Chromium by
 * default, WebKit with ZUGZWANG_HARNESS_BROWSER=webkit.
 */
import { existsSync, readFileSync } from 'node:fs'
import { createServer as netServer } from 'node:net'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { afterAll, beforeAll, describe, expect, it } from 'vitest'
import type { Browser, Page } from 'playwright'
import { harnessBrowser, harnessBrowserInstalled, harnessBrowserName } from '../../../harness/browser'
import { createServer, type ViteDevServer } from 'vite'
import { capturedSeries, stripOf } from './captured'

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

async function open(url: string, prefs?: Record<string, unknown>): Promise<Page> {
  const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
  if (prefs) await page.addInitScript((p) => localStorage.setItem('zugzwang.prefs', JSON.stringify(p)), prefs)
  await page.goto(base + url)
  await page.locator('cg-board:visible').first().waitFor()
  await page.waitForTimeout(300)
  return page
}
/** each visible strip's captured glyph kinds and lead, top first */
const strips = (page: Page) =>
  page.evaluate(() =>
    [...document.querySelectorAll('.strip:has(> .who)')]
      .filter((s) => s.getBoundingClientRect().width > 0)
      .map((s) => ({
        kinds: [...s.querySelectorAll('.cap')].map((c) => (c as HTMLElement).dataset.kind),
        lead: s.querySelector('[data-testid="lead"]')?.textContent ?? null,
      })),
  )

describe.skipIf(!ready)(`BOARD-2 C2, captured pieces beside the names [${harnessBrowserName}]`, () => {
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

  it('Review: each strip shows what that side took and the lead, as counted from the moves', async () => {
    const fx = JSON.parse(readFileSync(resolve(fixtures, 'fixtures.json'), 'utf8'))
    const id = fx.meta.mainGameId
    const g = fx.responses[`get_game {"game_id":${id}}`] as { startFen: string; plies: { uci: string }[]; playerColor: 'white' | 'black' | null }
    const series = capturedSeries(g.startFen, g.plies.map((p) => p.uci))
    const ply = Math.min(40, g.plies.length - 1)
    const page = await open(`/?screen=review&game=main&ply=${ply}`)
    const shown = await strips(page)
    const c = series[ply + 1]
    const topSide = g.playerColor === 'black' ? 'white' : 'black'
    const want = (side: 'white' | 'black') => {
      const s = stripOf(c, side)
      return { kinds: s.glyphs.map((x) => x.kind), lead: s.lead > 0 ? `+${s.lead}` : null }
    }
    expect(shown.slice(0, 2)).toEqual([want(topSide), want(topSide === 'white' ? 'black' : 'white')])
    expect(c.white.length + c.black.length).toBeGreaterThan(0)
    await page.close()
  }, 60_000)

  it('Analyse a position: a variation follows the board (a capture played shows; stepping back removes it)', async () => {
    const fen = 'rnbqkbnr/ppp1pppp/8/3p4/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2'
    const page = await open('/?screen=review&fen=' + encodeURIComponent(fen))
    expect((await strips(page)).every((s) => s.kinds.length === 0 && s.lead === null)).toBe(true)
    const box = (await page.locator('cg-board:visible').first().boundingBox())!
    const sq = box.width / 8
    const at = (f: number, r: number) => ({ x: box.x + (f + 0.5) * sq, y: box.y + (7 - r + 0.5) * sq })
    const a = at(4, 3) // e4
    const b = at(3, 4) // d5
    await page.mouse.move(a.x, a.y)
    await page.mouse.down()
    await page.mouse.move(b.x, b.y, { steps: 4 })
    await page.mouse.up()
    await expect.poll(async () => (await strips(page)).flatMap((s) => s.kinds)).toEqual(['p'])
    expect((await strips(page)).map((s) => s.lead).filter(Boolean)).toEqual(['+1'])
    await page.keyboard.press('ArrowLeft')
    await expect.poll(async () => (await strips(page)).flatMap((s) => s.kinds)).toEqual([])
    await page.close()
  }, 60_000)

  it('Play against a friend: shown; Zen mode hides them with the names', async () => {
    let page = await open('/?screen=play&state=fgame-long')
    const plain = await strips(page)
    expect(plain.flatMap((s) => s.kinds).length).toBeGreaterThan(0)
    await page.close()
    page = await open('/?screen=play&state=fgame-long', { zen: true })
    expect(await page.locator('[data-testid="captured"]:visible').count()).toBe(0)
    await page.close()
  }, 60_000)

  it('long names never overlap the captured pieces or the clock (S7)', async () => {
    for (const url of ['/?screen=play&state=fgame-long&names=long', '/?screen=review&game=main&ply=40&names=long']) {
      const page = await open(url)
      const bad = await page.evaluate(() => {
        const out: string[] = []
        for (const s of [...document.querySelectorAll('.strip:has(> .who)')].filter((x) => x.getBoundingClientRect().width > 0)) {
          const parts = ['.name', '[data-testid="captured"]', '.clock'].map((q) => s.querySelector(q)?.getBoundingClientRect()).filter(Boolean) as DOMRect[]
          for (let i = 0; i < parts.length; i++)
            for (let j = i + 1; j < parts.length; j++) if (parts[i].right > parts[j].left + 0.5 && parts[i].left < parts[j].right - 0.5) out.push('overlap ' + i + ' ' + j)
          const sr = s.getBoundingClientRect()
          for (const p of parts) if (p.right > sr.right + 0.5) out.push('outside the strip')
        }
        return out
      })
      expect(bad, url).toEqual([])
      await page.close()
    }
  }, 60_000)
})
