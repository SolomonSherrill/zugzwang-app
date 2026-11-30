/**
 * BOARD-2 D3: where Review's stepping spends the main thread. A CPU profile (Chromium, CDP) of 40 ←/→ steps on the perf
 * run's release build, self time summed by function and file, the top 30. Run after board2Perf.ts built <label>.
 *   cd desktop && node harness/board2Profile.ts <label>
 */
import { resolve, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'
import { preview } from 'vite'
import { chromium } from 'playwright'

const here = dirname(fileURLToPath(import.meta.url))
const label = process.argv[2] ?? 'before'
const root = resolve(here, '..', '..')
const main = root.includes('/.work/') ? root.slice(0, root.indexOf('/.work/')) : root
const outDir = resolve(main, '.work', 'board2', 'perfbuild-' + label)
const server = await preview({ configFile: resolve(here, '..', 'vite.harness.config.ts'), logLevel: 'warn', build: { outDir }, preview: { port: 5242, strictPort: true, host: '127.0.0.1' } })
const b = await chromium.launch({ headless: true })
const page = await b.newPage({ viewport: { width: 1440, height: 940 } })
await page.goto('http://127.0.0.1:5242/?screen=review&game=1708&ply=0&state=cards')
await page.locator('cg-board:visible').first().waitFor()
await page.waitForTimeout(1200)
await page.getByRole('tab', { name: 'Moves' }).click()
await page.waitForTimeout(800)
const cdp = await page.context().newCDPSession(page)
await cdp.send('Profiler.enable')
await cdp.send('Profiler.setSamplingInterval', { interval: 100 })
await cdp.send('Profiler.start')
for (let i = 0; i < 40; i++) {
  await page.keyboard.press('ArrowRight')
  await page.waitForTimeout(100)
}
const { profile } = (await cdp.send('Profiler.stop')) as { profile: { nodes: { id: number; callFrame: { functionName: string; url: string; lineNumber: number }; hitCount?: number }[]; samples: number[]; timeDeltas: number[] } }
const self = new Map<number, number>()
profile.samples.forEach((id, i) => self.set(id, (self.get(id) ?? 0) + (profile.timeDeltas[i] ?? 0)))
const agg = new Map<string, number>()
for (const n of profile.nodes) {
  const t = self.get(n.id) ?? 0
  if (!t) continue
  const f = n.callFrame
  const k = `${f.functionName || '(anonymous)'} ${f.url.split('/').pop()}:${f.lineNumber}`
  agg.set(k, (agg.get(k) ?? 0) + t)
}
const total = [...agg.values()].reduce((a, x) => a + x, 0)
const top = [...agg.entries()].sort((a, b) => b[1] - a[1]).slice(0, 30)
console.log(`profile: ${(total / 1000).toFixed(0)} ms sampled over 40 steps`)
for (const [k, t] of top) console.log(`${(t / 1000).toFixed(1).padStart(8)} ms  ${k}`)
await b.close()
await server.close()
