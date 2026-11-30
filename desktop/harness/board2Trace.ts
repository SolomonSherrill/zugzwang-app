/**
 * BOARD-2 D3: the rendering side of Review's stepping. A Chromium trace (devtools.timeline) of 40 ←/→ steps on the perf
 * run's release build: total duration per event kind (style recalc, layout, paint, …) and the layout's roots.
 *   cd desktop && node harness/board2Trace.ts <label> [url]
 */
import { resolve, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'
import { preview } from 'vite'
import { chromium } from 'playwright'

const here = dirname(fileURLToPath(import.meta.url))
const label = process.argv[2] ?? 'before'
const url = process.argv[3] ?? '/?screen=review&game=1708&ply=0&state=cards'
const root = resolve(here, '..', '..')
const main = root.includes('/.work/') ? root.slice(0, root.indexOf('/.work/')) : root
const outDir = resolve(main, '.work', 'board2', 'perfbuild-' + label)
const server = await preview({ configFile: resolve(here, '..', 'vite.harness.config.ts'), logLevel: 'warn', build: { outDir }, preview: { port: 5243, strictPort: true, host: '127.0.0.1' } })
const b = await chromium.launch({ headless: true })
const page = await b.newPage({ viewport: { width: 1440, height: 940 } })
await page.goto('http://127.0.0.1:5243' + url)
await page.locator('cg-board:visible').first().waitFor()
await page.waitForTimeout(1200)
if (url.includes('screen=review')) await page.getByRole('tab', { name: 'Moves' }).click()
await page.waitForTimeout(800)
const cdp = await page.context().newCDPSession(page)
const events: { name: string; dur?: number; ph: string; args?: Record<string, unknown> }[] = []
cdp.on('Tracing.dataCollected', (d) => void events.push(...(d.value as unknown as typeof events)))
const done = new Promise<void>((ok) => cdp.once('Tracing.tracingComplete', () => ok()))
await cdp.send('Tracing.start', { categories: 'devtools.timeline,disabled-by-default-devtools.timeline', transferMode: 'ReportEvents' })
for (let i = 0; i < 40; i++) {
  await page.keyboard.press('ArrowRight')
  await page.waitForTimeout(100)
}
await cdp.send('Tracing.end')
await done
const sum = new Map<string, { ms: number; n: number }>()
for (const e of events) {
  if (e.ph !== 'X' || !e.dur) continue
  const s = sum.get(e.name) ?? { ms: 0, n: 0 }
  s.ms += e.dur / 1000
  s.n++
  sum.set(e.name, s)
}
const top = [...sum.entries()].sort((a, b) => b[1].ms - a[1].ms).slice(0, 18)
for (const [k, v] of top) console.log(`${v.ms.toFixed(1).padStart(8)} ms  ${String(v.n).padStart(5)}x  ${k}`)
// style recalcs: elements affected
const st = events.filter((e) => e.name === 'UpdateLayoutTree' && e.ph === 'X')
const elems = st.map((e) => Number((e.args as { elementCount?: number } | undefined)?.elementCount ?? (e.args?.data as { elementCount?: number } | undefined)?.elementCount ?? 0))
console.log('style recalcs', st.length, 'elements total', elems.reduce((a, x) => a + x, 0), 'max', Math.max(0, ...elems))
const lay = events.filter((e) => e.name === 'Layout' && e.ph === 'X')
console.log('layouts', lay.length, 'objects', lay.map((e) => Number((e.args?.beginData as { dirtyObjects?: number } | undefined)?.dirtyObjects ?? 0)).reduce((a, x) => a + x, 0))
await b.close()
await server.close()
