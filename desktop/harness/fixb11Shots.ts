/**
 * FIX-B11 D screenshots for the owner's review: Settings (the sound set now starts with Wood, the default) in the harness at
 * 1440 x 940, Chromium, and the pixel diff against BOARD-1's Settings shot (review/scratch/ui/board1/settings.png), as
 * numbers (DESIGN.md "Owner rulings, 2026-11-21", 1). No builder reads the images.
 *   cd desktop && node harness/fixb11Shots.ts <outDir>
 */
import { mkdirSync, readFileSync, writeFileSync, existsSync } from 'node:fs'
import { resolve, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import { chromium } from 'playwright'
import { pixelDiff } from './pixels.ts'

const here = dirname(fileURLToPath(import.meta.url))
const out = resolve(process.argv[2] ?? resolve(here, '..', '..', 'review', 'scratch', 'ui', 'fixb11'))
mkdirSync(out, { recursive: true })
const server = await createServer({ configFile: resolve(here, '..', 'vite.harness.config.ts'), server: { port: 5291, strictPort: false, host: '127.0.0.1' }, logLevel: 'silent' })
await server.listen()
const browser = await chromium.launch({ headless: true })
const page = await browser.newPage({ viewport: { width: 1440, height: 940 } })
await page.goto(`http://127.0.0.1:${(server.httpServer!.address() as { port: number }).port}/?screen=settings`)
await page.locator('[data-testid="settings-sound"]').waitFor()
await page.waitForTimeout(500)
await page.screenshot({ path: resolve(out, 'settings.png') })
await page.locator('[data-testid="settings-sound"]').scrollIntoViewIfNeeded()
await page.waitForTimeout(200)
await page.screenshot({ path: resolve(out, 'settings-sound.png') })
const dom = await page.locator('[data-testid="settings-sound"]').evaluate((e) => {
  const r = e.getBoundingClientRect()
  const rg = e.querySelector('[role="radiogroup"]')!.getBoundingClientRect()
  return { overflowX: e.scrollWidth - e.clientWidth, right: r.right, groupRight: rg.right, checked: e.querySelector('[aria-checked="true"]')?.textContent }
})
const lines = [`# FIX-B11 D, ${new Date().toISOString()}: DOM ${JSON.stringify(dom)}`]
const old = resolve(here, '..', '..', 'review', 'scratch', 'ui', 'board1', 'settings.png')
if (existsSync(old)) {
  const p2 = await browser.newPage()
  await p2.setContent('<body></body>')
  const d = await pixelDiff(p2, readFileSync(old).toString('base64'), readFileSync(resolve(out, 'settings.png')).toString('base64'))
  lines.push(`settings.png vs board1/settings.png: ${(d.share * 100).toFixed(2)} % changed, ${d.nRegions} regions${d.regions.slice(0, 4).map((r) => ` ${r.w}x${r.h}@${r.x},${r.y}`).join('')}`)
}
writeFileSync(resolve(out, 'checks.out'), lines.join('\n') + '\n')
console.log(lines.join('\n'))
await browser.close()
await server.close()
