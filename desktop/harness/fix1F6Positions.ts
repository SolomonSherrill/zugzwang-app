/**
 * FIX-1 F6: Analysis's panel after one explorer move, each section's [top, bottom] in px and the explorer's rows wholly in
 * view, at the four supported windows (the harness, Chromium or WebKit). Writes review/scratch/fix1/f6_positions.out's
 * lines for one tree; the before lines come from the same script with F6's AnalysisScreen change reversed.
 *
 *   cd desktop && node harness/fix1F6Positions.ts [label]
 */
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import { harnessBrowser } from './browser.ts'

const here = dirname(fileURLToPath(import.meta.url))
const label = process.argv[2] ?? 'this tree'
const port = Number(process.env.ZUGZWANG_HARNESS_PORT ?? 5295)
const server = await createServer({ configFile: resolve(here, '..', 'vite.harness.config.ts'), server: { port, host: '127.0.0.1' }, logLevel: 'silent' })
await server.listen()
const browser = await harnessBrowser.launch({ headless: true })
console.log(`## ${label}`)
for (const [width, height] of [[1280, 720], [1366, 768], [1440, 900], [1920, 1080]]) {
  const p = await browser.newPage({ viewport: { width, height } })
  await p.addInitScript(() => localStorage.setItem('zugzwang.prefs', JSON.stringify({ explorerSource: 'elite' })))
  await p.goto(`http://127.0.0.1:${port}/?screen=analysis`)
  await p.locator('cg-board:visible').first().waitFor()
  await p.locator('[data-testid="analysis-explorer"] button.row').first().click()
  await p.locator('[data-testid="move-line"] .ml').waitFor({ timeout: 5000 })
  await p.waitForTimeout(300)
  const m = await p.evaluate(() => {
    const tb = (s: string) => {
      const r = document.querySelector(s)!.getBoundingClientRect()
      return [Math.round(r.top), Math.round(r.bottom)]
    }
    const ex = document.querySelector('[data-testid="analysis-explorer"]')!.getBoundingClientRect()
    const rows = [...document.querySelectorAll('[data-testid="analysis-explorer"] button.row')].filter((r) => {
      const b = r.getBoundingClientRect()
      return b.top >= ex.top && b.bottom <= Math.min(ex.bottom, innerHeight)
    }).length
    return { engine: tb('[data-testid="analysis-engine"]'), line: tb('[data-testid="move-line"]'), explorer: tb('[data-testid="analysis-explorer"]'), mh: tb('.mh'), explorerRowsInView: rows, h: innerHeight }
  })
  console.log(`${width}x${height} ${JSON.stringify(m)}`)
  await p.close()
}
await browser.close()
await server.close()
