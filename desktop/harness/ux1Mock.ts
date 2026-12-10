/** UX-1 D: shots from the fixture harness (no sidecar) for the states the real one cannot reach: the promotion picker, a failed get_game, a failed app_info.
 * Only crops (<name>.crop.png) are kept: fixture games carry names, so no full page is written.
 * node harness/ux1Mock.ts <outDir> [port] */
import { mkdirSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import type { Page } from 'playwright'
import { harnessBrowser } from './browser.ts'

const here = dirname(fileURLToPath(import.meta.url))
const desktop = resolve(here, '..')
const out = resolve(process.argv[2])
const port = Number(process.argv[3] ?? 5391)
mkdirSync(out, { recursive: true })
const PROMO_FEN = 'r1bqkb1r/pP1npppp/5n2/8/8/8/PPPP1PPP/RNBQKBNR w KQkq - 1 5'
async function move(p: Page, uci: string) {
  const box = (await p.locator('cg-board:visible').first().boundingBox())!
  const s = box.width / 8
  for (const sq of [uci.slice(0, 2), uci.slice(2, 4)]) {
    const f = sq.charCodeAt(0) - 97, r = Number(sq[1]) - 1
    await p.mouse.click(box.x + (f + 0.5) * s, box.y + (7 - r + 0.5) * s)
    await p.waitForTimeout(150)
  }
  await p.locator('.promo-scrim:visible').waitFor()
  await p.mouse.move(2, 890)
}
const shots: { name: string; url: string; act?: (p: Page) => Promise<void>; mark: string }[] = [
  { name: 'm-promo', url: '/?screen=review&fen=' + encodeURIComponent(PROMO_FEN), act: (p) => move(p, 'b7b8'), mark: '.promo-scrim' },
  { name: 'm-home-fail', url: '/?screen=home&fail=get_game', mark: '.card.latest .mini, .mini' },
  { name: 'm-about-fail', url: '/?screen=settings&fail=app_info', act: async (p) => { await p.locator('h2', { hasText: 'About' }).first().scrollIntoViewIfNeeded(); await p.waitForTimeout(500) }, mark: 'section:has(h2:has-text("About"))' },
]
const server = await createServer({ configFile: resolve(desktop, 'vite.harness.config.ts'), server: { port, strictPort: true, host: '127.0.0.1' }, logLevel: 'silent' })
await server.listen()
const browser = await harnessBrowser.launch({ headless: true })
for (const s of shots) {
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 })
  try {
    await page.goto('http://127.0.0.1:' + port + s.url)
    await page.waitForTimeout(2500)
    if (s.act) await s.act(page)
    await page.waitForTimeout(600)
    const mb = await page.locator(s.mark).first().boundingBox({ timeout: 5000 })
    if (!mb) throw new Error('no box')
    const pad = 24, x = Math.max(0, mb.x - pad), y = Math.max(0, mb.y - pad)
    await page.screenshot({ path: join(out, s.name + '.crop.png'), clip: { x, y, width: Math.min(1440 - x, mb.width + 2 * pad), height: Math.min(900 - y, mb.height + 2 * pad) } })
    console.log(s.name, 'ok', JSON.stringify(mb))
  } catch (e) { console.log(s.name, 'ERR', String(e).slice(0, 200)) }
  await page.close()
}
await browser.close()
await server.close()
