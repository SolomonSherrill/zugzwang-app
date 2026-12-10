/** UX-2 B trainer (31): crops of the elements the avatar and chart-label tokens draw, each at its own box (so a layout shift
 * elsewhere does not count): Insights' chart ticks (each chart's svg) and the heatmap's header row, the trainer's "Y" avatar.
 * Run on the code before and after, then harness/ux1Pair.ts on the two folders: 0 % changed is "nothing visible changes".
 *   cd desktop && node harness/ux2TrainerTokens.ts <outDir> [port] */
import { mkdirSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import { harnessBrowser } from './browser.ts'

const here = dirname(fileURLToPath(import.meta.url))
const out = resolve(process.argv[2])
const port = Number(process.argv[3] ?? 5396)
mkdirSync(out, { recursive: true })
const server = await createServer({ configFile: resolve(here, '..', 'vite.harness.config.ts'), server: { port, strictPort: true, host: '127.0.0.1' }, logLevel: 'silent' })
await server.listen()
const browser = await harnessBrowser.launch({ headless: true })
const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 })
await page.goto('http://127.0.0.1:' + port + '/?screen=insights')
await page.locator('.chart .tick').first().waitFor({ timeout: 20000 })
await page.waitForTimeout(800)
await page.mouse.move(2, 2)
const charts = page.locator('.chart svg')
const n = await charts.count()
for (let i = 0; i < n; i++) { await charts.nth(i).scrollIntoViewIfNeeded(); await charts.nth(i).screenshot({ path: join(out, 'i31-chart-' + i + '.png') }) }
const hh = page.locator('.hrow.hh').first()
await hh.scrollIntoViewIfNeeded(); await hh.screenshot({ path: join(out, 'i31-heat-header.png') })
console.log('charts ' + n + ', heat header ' + JSON.stringify(await hh.evaluate((e) => { const cs = getComputedStyle(e); return [cs.fontSize, cs.fontWeight, cs.lineHeight, cs.fontVariantNumeric, Math.round(e.getBoundingClientRect().height)] })))
await page.goto('http://127.0.0.1:' + port + '/?screen=trainer&state=trainer2')
await page.getByRole('button', { name: /^Ruy Lopez/ }).first().click()
await page.getByTestId('opening-name').waitFor({ timeout: 20000 })
await page.waitForTimeout(800)
await page.mouse.move(2, 2)
const av = page.locator('.below .you').first()
await av.screenshot({ path: join(out, 'i31-avatar.png') })
console.log('avatar ' + JSON.stringify(await page.locator('.below .av').first().evaluate((e) => { const cs = getComputedStyle(e); return [cs.font, cs.borderTopLeftRadius] })))
await browser.close()
await server.close()
