/** UX-2 B marks: shots from the fixture harness (no sidecar) for states the real app cannot reach here: the promotion picker
 * (3) and Check my line's result with its legend (6). Crops only (fixture games carry names).
 *   cd desktop && node harness/ux2MarksMock.ts <outDir> [port] */
import { mkdirSync, readFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import type { Page } from 'playwright'
import { harnessBrowser } from './browser.ts'

const here = dirname(fileURLToPath(import.meta.url))
const desktop = resolve(here, '..')
const out = resolve(process.argv[2])
const port = Number(process.argv[3] ?? 5393)
mkdirSync(out, { recursive: true })
const fixtures = process.env.ZUGZWANG_UI_FIXTURES ?? resolve(desktop, '..', 'review', 'ui_fixtures')
const ck = (JSON.parse(readFileSync(resolve(fixtures, 'check1_fixtures.json'), 'utf8')).meta.cases as { name: string; ply: number; gameId: number }[]).find((c) => c.name === 'CK')!
const PROMO_FEN = 'r1bqkb1r/pP1npppp/5n2/8/8/8/PPPP1PPP/RNBQKBNR w KQkq - 1 5'

async function move(p: Page, uci: string) {
  const box = (await p.locator('cg-board:visible').first().boundingBox())!
  const black = await p.locator('.cg-wrap:visible').first().evaluate((e) => e.classList.contains('orientation-black'))
  const s = box.width / 8
  for (const sq of [uci.slice(0, 2), uci.slice(2, 4)]) {
    const f = sq.charCodeAt(0) - 97, r = Number(sq[1]) - 1
    await p.mouse.click(box.x + (black ? 7 - f + 0.5 : f + 0.5) * s, box.y + (black ? r + 0.5 : 7 - r + 0.5) * s)
    await p.waitForTimeout(150)
  }
}
const shots: { name: string; url: string; act?: (p: Page) => Promise<void>; mark: string }[] = [
  {
    name: 'i03-promo', url: '/?screen=review&fen=' + encodeURIComponent(PROMO_FEN), mark: '.promo-scrim',
    act: async (p) => { await move(p, 'b7b8'); await p.locator('.promo-scrim:visible').waitFor(); await p.mouse.move(2, 890) },
  },
  {
    name: 'i06-check-legend', url: `/?screen=review&game=${ck.gameId}&ply=${ck.ply}`, mark: '[data-testid="card-legend"]',
    act: async (p) => {
      await p.getByRole('tab', { name: 'Moves' }).click()
      await p.evaluate(() => (document.activeElement as HTMLElement | null)?.blur()) // UX-2 (16): a focused tab takes ← → now
      await p.keyboard.press('ArrowLeft')
      await p.waitForTimeout(300)
      await move(p, 'g3g2')
      await move(p, 'f3h4')
      await p.getByTestId('check-ask').waitFor({ timeout: 5000 })
      await p.keyboard.press('l')
      const typed = p.getByTestId('check-typed')
      await typed.fill('gxf1=Q')
      await typed.press('Enter')
      await p.waitForTimeout(300)
      await p.getByRole('button', { name: 'Win material' }).click()
      await p.getByTestId('check-result').waitFor({ timeout: 5000 })
      await p.mouse.move(2, 890)
    },
  },
]
const server = await createServer({ configFile: resolve(desktop, 'vite.harness.config.ts'), server: { port, strictPort: true, host: '127.0.0.1' }, logLevel: 'silent' })
await server.listen()
const browser = await harnessBrowser.launch({ headless: true })
for (const s of shots) {
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 })
  try {
    await page.goto('http://127.0.0.1:' + port + s.url)
    await page.locator('cg-board:visible').first().waitFor()
    await page.waitForTimeout(2500)
    if (s.act) await s.act(page)
    await page.waitForTimeout(600)
    const mb = await page.locator(s.mark).first().boundingBox({ timeout: 5000 })
    if (!mb) throw new Error('no box')
    const pad = 24, x = Math.max(0, mb.x - pad), y = Math.max(0, mb.y - pad)
    await page.screenshot({ path: join(out, s.name + '.crop.png'), clip: { x, y, width: Math.min(1440 - x, mb.width + 2 * pad), height: Math.min(900 - y, mb.height + 2 * pad) } })
    // the board beside it (6: the red square under the answer arrow)
    if (s.name === 'i06-check-legend') {
      const bb = (await page.locator('.cg-wrap:visible').first().boundingBox())!
      await page.screenshot({ path: join(out, 'i06-check-board.crop.png'), clip: { x: bb.x, y: bb.y, width: bb.width, height: bb.height } })
    }
    console.log(s.name, 'ok', JSON.stringify(mb))
  } catch (e) { console.log(s.name, 'ERR', String(e).slice(0, 300)) }
  await page.close()
}
await browser.close()
await server.close()
