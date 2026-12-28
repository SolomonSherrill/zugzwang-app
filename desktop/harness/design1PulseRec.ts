/** DESIGN-1 D: records the count-pulse idea (Chromium, headless; nothing of his): the Sidebar's Coach count raised twice, set to 0 and
 *  raised again, Friends' count raised from 0, and what the badge's class held each time.
 *    cd desktop && node harness/design1PulseRec.ts <out dir>   (writes count-pulse.webm and probes-pulse.json) */
import { build, preview } from 'vite'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { mkdirSync, mkdtempSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { chromium } from 'playwright'

const here = dirname(fileURLToPath(import.meta.url))
const outDir = resolve(process.argv[2] ?? '')
if (!process.argv[2]) throw new Error('usage: node harness/design1PulseRec.ts <out dir>')
mkdirSync(outDir, { recursive: true })
const built = mkdtempSync(join(tmpdir(), 'd1pulse-'))
await build({ configFile: resolve(here, '..', 'vite.harness.config.ts'), logLevel: 'warn', build: { outDir: built, emptyOutDir: true, rollupOptions: { input: resolve(here, 'design1pulse.html') } } })
const server = await preview({ configFile: resolve(here, '..', 'vite.harness.config.ts'), logLevel: 'warn', build: { outDir: built }, preview: { port: 5291, strictPort: false, host: '127.0.0.1' } })
const base = server.resolvedUrls!.local[0]
const browser = await chromium.launch()
const vids = mkdtempSync(join(tmpdir(), 'd1pulse-v-'))
const ctx = await browser.newContext({ viewport: { width: 520, height: 720 }, deviceScaleFactor: 2, recordVideo: { dir: vids, size: { width: 520, height: 720 } } })
const page = await ctx.newPage()
await page.goto(base + 'design1pulse.html')
await page.waitForTimeout(4600)   // past the Sidebar's loading window (4 s), in which nothing pulses
const probes: { step: string; pulsed: boolean }[] = []
const badge = (label: RegExp) => page.locator('nav[aria-label="Sidebar"] [aria-label]').filter({ has: page.locator('xpath=self::*') }).and(page.getByLabel(label)).first()
async function step(name: string, testid: string, label: RegExp) {
  await page.getByTestId(testid).click()
  await page.waitForTimeout(60)
  const b = badge(label)
  probes.push({ step: name, pulsed: (await b.count()) ? await b.evaluate((e) => e.classList.contains('d1-pop')) : false })
  await page.waitForTimeout(1100)
}
await step('coach 2 to 3', 'coach-up', /positions to practise/)
await step('coach 3 to 4', 'coach-up', /positions to practise/)
await page.getByTestId('coach-zero').click()
await page.waitForTimeout(900)
await step('coach 0 to 1', 'coach-up', /positions to practise/)
await step('friends 0 to 1', 'friends-up', /friend requests/)
const video = page.video()!
await ctx.close()
await video.saveAs(join(outDir, 'count-pulse.webm'))
await video.delete()
writeFileSync(join(outDir, 'probes-pulse.json'), JSON.stringify({ 'count-pulse': probes }, null, 1) + '\n')
await browser.close()
await server.close()
console.log(JSON.stringify(probes))
process.exit(0)
