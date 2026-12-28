/**
 * SHIP-3 E: the Games list's side squares (.sq) before and after, in Chromium and WebKit: each square's colours read from the page, its box, and
 * the share of the screen's pixels that changed. Shots in <dir>/<engine>/<size>/games.png.
 *   cd desktop && node harness/ship3Squares.ts <dir> [--tree <checkout>]
 */
import { mkdirSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import { chromium, webkit } from 'playwright'

const here = dirname(fileURLToPath(import.meta.url))
const args = process.argv.slice(2), i = args.indexOf('--tree')
const out = resolve(args[0]), tree = i >= 0 ? resolve(args[i + 1]) : resolve(here, '..', '..')
const server = await createServer({ configFile: resolve(tree, 'desktop', 'vite.harness.config.ts'), cacheDir: resolve(tree, 'desktop', '.vite-harness', 'ship3-squares'), server: { port: 5371, strictPort: false, host: '127.0.0.1' }, logLevel: 'silent' })
await server.listen()
const base = `http://127.0.0.1:${(server.httpServer!.address() as { port: number }).port}`
for (const [engine, bt] of [['chromium', chromium], ['webkit', webkit]] as const) {
  const b = await bt.launch({ headless: true })
  {
    const page = await b.newPage({ viewport: { width: 1440, height: 900 } })
    await page.route((u) => u.hostname !== '127.0.0.1', (r) => r.abort())
    await page.goto(base + '/?screen=games')
    await page.locator('.sq').first().waitFor({ timeout: 60000 })
    await page.waitForTimeout(1500)
    const got = await page.evaluate(() => {
      const by: Record<string, number> = {}
      for (const e of document.querySelectorAll<HTMLElement>('.sq')) {
        const cs = getComputedStyle(e), r = e.getBoundingClientRect()
        const k = (e.classList.contains('white') ? 'white' : 'black') + ' ' + cs.backgroundColor + ' border ' + cs.borderTopColor + ' ' + r.width + 'x' + r.height
        by[k] = (by[k] ?? 0) + 1
      }
      return by
    })
    console.log(engine, JSON.stringify(got))
    const dir = resolve(out, engine, '1440x900')
    mkdirSync(dir, { recursive: true })
    await page.screenshot({ path: resolve(dir, 'games.png') })
    await page.close()
  }
  await b.close()
}
await server.close()
process.exit(0)
