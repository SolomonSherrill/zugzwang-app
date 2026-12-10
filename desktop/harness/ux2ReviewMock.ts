/** UX-2 B review: shots from the fixture harness (no sidecar) for states the real app's copy cannot reach: a report with no key
 * moments (13) and a constructed long key-moment label (19). Crops only (fixture games carry names): for 13 the panel's last
 * 240 px (the report's end), for 19 the first key-moment row.
 *   cd desktop && node harness/ux2ReviewMock.ts <outDir> [port] */
import { mkdirSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import type { Page } from 'playwright'
import { harnessBrowser } from './browser.ts'

const here = dirname(fileURLToPath(import.meta.url))
const desktop = resolve(here, '..')
const out = resolve(process.argv[2])
const port = Number(process.argv[3] ?? 5394)
mkdirSync(out, { recursive: true })
type Clip = { x: number; y: number; width: number; height: number }
const box = (sel: string, pad = 16) => async (p: Page): Promise<Clip> => {
  const b = (await p.locator(sel).first().boundingBox())!
  const x = Math.max(0, b.x - pad), y = Math.max(0, b.y - pad)
  return { x, y, width: Math.min(1440 - x, b.width + 2 * pad), height: Math.min(900 - y, b.height + 2 * pad) }
}
/** Review's Moves tab, the explorer in the engine lines' place (the fixture's figures) */
const explorer = async (p: Page) => {
  await p.getByRole('tab', { name: 'Moves' }).click()
  await p.locator('[data-testid="review-pane-switch"]').getByRole('radio', { name: 'Explorer' }).click()
  await p.locator('[data-testid="review-explorer"] button.row').first().waitFor({ timeout: 15000 })
  await p.evaluate(() => (document.activeElement as HTMLElement | null)?.blur())
}
const shots: { name: string; url: string; act?: (p: Page) => Promise<void>; clip: (p: Page) => Promise<Clip> }[] = [
  // 14, 22: the explorer's rows (the draw figure on its grey, the source tabs, the header's and the tag's type)
  { name: 'i14-explorer', url: '/?screen=review&game=main&ply=8', act: explorer, clip: box('[data-testid="review-explorer"]') },
  // 21: every answer held 2.5 s (?latency); → steps to a position not asked yet, shot 600 ms after (before: the last rows)
  {
    name: 'i21-explorer-lookup', url: '/?screen=review&game=main&ply=8&latency=2500',
    act: async (p) => { await explorer(p); await p.keyboard.press('ArrowRight'); await p.waitForTimeout(600) },
    clip: box('[data-testid="review-explorer"]'),
  },
  {
    name: 'i13-no-moments', url: '/?screen=review&game=main&state=no-moments',
    clip: async (p) => {
      const b = (await p.locator('aside[aria-label="Game report"]').boundingBox())!
      const r = (await p.locator('aside .report').boundingBox())!
      const bottom = Math.min(b.y + b.height, r.y + r.height + 16)
      return { x: b.x, y: bottom - 240, width: b.width, height: 240 }
    },
  },
  {
    name: 'i19-long-label', url: '/?screen=review&game=main&state=long-label',
    clip: async (p) => {
      const b = (await p.locator('section.moments li').first().boundingBox())!
      return { x: b.x - 16, y: b.y - 8, width: b.width + 32, height: b.height + 16 }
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
    else await page.locator('aside .scroll').first().evaluate((e) => (e.scrollTop = e.scrollHeight))
    await page.mouse.move(2, 890)
    if (!s.act) await page.waitForTimeout(400)
    const clip = await s.clip(page)
    await page.screenshot({ path: join(out, s.name + '.crop.png'), clip })
    const text = await page.locator('aside .report').innerText({ timeout: 1000 }).catch(() => '')
    const xp = await page.locator('[data-testid="review-explorer"]').innerText({ timeout: 1000 }).catch(() => '')
    console.log(s.name, 'ok', JSON.stringify(clip), s.act ? '| explorer: ' + xp.replace(/\s+/g, ' ').slice(0, 140) : '| key moments section: ' + /Key moments/.test(text) + ' | none line: ' + /No key moments in this game\./.test(text))
  } catch (e) { console.log(s.name, 'ERR', String(e).slice(0, 300)) }
  await page.close()
}
await browser.close()
await server.close()
