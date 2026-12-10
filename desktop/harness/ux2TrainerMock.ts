/** UX-2 B trainer: shots from the fixture harness (no sidecar) for the states the real app's copy cannot reach: Spar's error line (29),
 * Openings with no book, its first download, the one-time indexing, an error, loading (9: the tab bar in every state), and the card
 * ⋯ menu's focus after Esc (10). Crops of the screen (fixture data). Each state logs its DOM figures (the tab bar's box, focus).
 *   cd desktop && node harness/ux2TrainerMock.ts <outDir> [port] */
import { mkdirSync, writeFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import type { Page } from 'playwright'
import { harnessBrowser } from './browser.ts'

const here = dirname(fileURLToPath(import.meta.url))
const desktop = resolve(here, '..')
const out = resolve(process.argv[2])
const port = Number(process.argv[3] ?? 5398)
mkdirSync(out, { recursive: true })
type Clip = { x: number; y: number; width: number; height: number }
const W = 1440, H = 900
const pad = (b: Clip, p = 0): Clip => {
  const x = Math.max(0, b.x - p), y = Math.max(0, b.y - p)
  return { x, y, width: Math.min(W - x, b.width + 2 * p), height: Math.min(H - y, b.height + 2 * p) }
}
const box = (sel: string, p = 0) => async (pg: Page): Promise<Clip> => pad((await pg.locator(sel).first().boundingBox({ timeout: 8000 }))!, p)
/** the tab bar: its box, or none; what main shows */
const bar = async (p: Page) => p.evaluate(() => {
  const t = document.querySelector('[role="tablist"][aria-label="Openings"]')
  const r = t?.getBoundingClientRect()
  const m = document.querySelector('.fams main') as HTMLElement | null
  return { tabs: r ? Math.round(r.width) + 'x' + Math.round(r.height) + '@' + Math.round(r.left) + ',' + Math.round(r.top) : 'none', main: (m?.innerText ?? '').replace(/\s+/g, ' ').slice(0, 120) }
})
const log: string[] = []
const say = (s: string) => { console.log(s); log.push(s) }
const shots: { name: string; url: string; wait?: number; act?: (p: Page) => Promise<void>; clip: (p: Page) => Promise<Clip>; figures?: (p: Page) => Promise<unknown> }[] = [
  // 29: spar_setup fails: Spar's card with its error line
  { name: 'i29-spar-error', url: '/?screen=coach&fail=spar_setup', clip: box('[data-testid="spar"]', 12),
    figures: (p) => p.locator('[data-testid="spar"] .err').evaluate((e) => (e as HTMLElement).innerText.slice(0, 60) + ' | ' + getComputedStyle(e).color) },
  // 9: Openings loading (every answer 1.5 s late, shot at 1 s), no book, the book's first download, indexing, the lobby failing
  { name: 'i09-loading', url: '/?screen=trainer&state=open6&latency=1500', wait: 1000, clip: box('.fams'), figures: bar },
  { name: 'i09-nobook', url: '/?screen=trainer&state=no-book', clip: box('.fams'), figures: bar },
  { name: 'i09-download', url: '/?screen=trainer&state=trainer-book-download', clip: box('.fams'), figures: bar },
  { name: 'i09-indexing', url: '/?screen=trainer&state=trainer-indexing', clip: box('.fams'), figures: bar },
  { name: 'i09-error', url: '/?screen=trainer&state=open6&fail=trainer_lobby', clip: box('.fams'), figures: bar },
  // 10: the ⋯ menu open (the first card's), then opened from the keyboard and closed by Esc: where the focus is
  { name: 'i10-menu', url: '/?screen=trainer&state=open6', act: async (p) => { await p.getByRole('button', { name: /^More for / }).first().click(); await p.waitForTimeout(300) },
    clip: async (p) => pad((await p.locator('.menu').first().boundingBox())!, 120) },
  { name: 'i10-menu-esc', url: '/?screen=trainer&state=open6',
    act: async (p) => { await p.getByRole('button', { name: /^More for / }).first().focus(); await p.keyboard.press('Enter'); await p.waitForTimeout(200); await p.keyboard.press('Tab'); await p.keyboard.press('Escape'); await p.waitForTimeout(300) },
    clip: box('[data-testid="repertoire"]'),
    figures: (p) => p.evaluate(() => { const a = document.activeElement as HTMLElement | null; return a ? a.tagName.toLowerCase() + ' ' + (a.getAttribute('aria-label') ?? a.innerText).slice(0, 40) : 'none' }) },
]
const server = await createServer({ configFile: resolve(desktop, 'vite.harness.config.ts'), server: { port, strictPort: true, host: '127.0.0.1' }, logLevel: 'silent' })
await server.listen()
const browser = await harnessBrowser.launch({ headless: true })
for (const s of shots) {
  const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 2 })
  try {
    await page.goto('http://127.0.0.1:' + port + s.url)
    await page.waitForTimeout(s.wait ?? 2500)
    if (s.act) await s.act(page)
    if (!s.wait) { await page.mouse.move(2, 2); await page.waitForTimeout(400) }
    const fig = s.figures ? ' ' + JSON.stringify(await s.figures(page)) : ''
    const clip = await s.clip(page)
    await page.screenshot({ path: join(out, s.name + '.png'), clip })
    say(s.name + ' ok ' + JSON.stringify(clip) + fig)
  } catch (e) { say(s.name + ' ERR ' + String(e).slice(0, 300)) }
  await page.close()
}
writeFileSync(join(out, 'mock.txt'), log.join('\n') + '\n')
await browser.close()
await server.close()
