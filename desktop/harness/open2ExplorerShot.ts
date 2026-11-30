/**
 * OPEN-2 E2: Review's explorer at 1440 x 940 (the main game, ply 8, the Explorer pane): the shot into
 * review/scratch/ui/open2/review-explorer.png, the DOM figures (each header cell's height and overflow, every cell's
 * overflow, the "this game" tag's right edge against its cell's) into review/scratch/ui/open2/review_explorer.out, and the
 * pixel diff against review/scratch/ui/analysis2/review-explorer.png (ANALYSIS-2's shot, as committed).
 *
 *   cd desktop && node harness/open2ExplorerShot.ts
 */
import { readFileSync, writeFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import { chromium, webkit } from 'playwright'
import { pixelDiff } from './pixels.ts'

const here = dirname(fileURLToPath(import.meta.url))
const repo = resolve(here, '..', '..')
const port = Number(process.env.ZUGZWANG_HARNESS_PORT ?? 5265)
const server = await createServer({ configFile: resolve(here, '..', 'vite.harness.config.ts'), server: { port }, logLevel: 'silent' })
await server.listen()
const lines: string[] = []
let fails = 0
const png = resolve(repo, 'review/scratch/ui/open2/review-explorer.png')
for (const bt of [chromium, webkit]) {
  const browser = await bt.launch({ headless: true })
  const page = await browser.newPage({ viewport: { width: 1440, height: 940 }, deviceScaleFactor: 1 })
  await page.goto(`http://localhost:${port}/?screen=review&game=main&ply=8`)
  await page.locator('cg-board:visible').first().waitFor()
  await page.getByRole('tab', { name: 'Moves' }).click()
  await page.locator('[data-testid="review-pane-switch"]').getByRole('radio', { name: 'Explorer' }).click()
  await page.locator('[data-testid="review-explorer"] button.row.here .tag').waitFor()
  await page.waitForTimeout(600)
  const m = await page.locator('[data-testid="review-explorer"]').evaluate((el) => {
    const b = (e: Element) => e.getBoundingClientRect()
    const head = [...el.querySelectorAll('.hrow > *')] as HTMLElement[]
    const cells = [...el.querySelectorAll('button.row > *, .hrow > *')] as HTMLElement[]
    const here = el.querySelector('button.row.here')!
    return {
      head: head.map((h) => `${h.textContent} ${Math.round(b(h).width)}x${Math.round(b(h).height)}`),
      cut: cells.filter((c) => c.scrollWidth > c.clientWidth).length,
      cells: cells.length,
      tag: Math.round(b(here.querySelector('.tag')!).right),
      san: Math.round(b(here.querySelector('.san')!).right),
      hscroll: el.scrollWidth > el.clientWidth,
    }
  })
  const one = new Set(m.head.map((h) => h.split('x').pop())).size === 1
  const check = (ok: boolean, what: string) => { lines.push(`${ok ? 'PASS' : 'FAIL'}  [${bt.name()}] ${what}`); if (!ok) fails++ }
  check(one, `the header on one line: every cell the same height (${m.head.join('; ')})`)
  check(m.cut === 0, `no cell's text overflows (${m.cut} of ${m.cells} cells)`)
  check(m.tag <= m.san, `"this game" inside its cell: tag right ${m.tag} px, cell right ${m.san} px`)
  check(!m.hscroll, 'no sideways overflow in the explorer')
  if (bt === chromium) await page.screenshot({ path: png })
  await browser.close()
}
const dp = await (await chromium.launch({ headless: true })).newPage()
await dp.setContent('<body></body>')
const before = resolve(repo, 'review/scratch/ui/analysis2/review-explorer.png')
const r = await pixelDiff(dp, readFileSync(before).toString('base64'), readFileSync(png).toString('base64'))
lines.push('')
lines.push(`pixel diff: review-explorer.png against review/scratch/ui/analysis2/review-explorer.png (as committed): ${r.size}; ${(r.share * 100).toFixed(3)} % of pixels changed; ${r.nRegions} changed regions; largest ${JSON.stringify(r.regions.slice(0, 3))}`)
lines.push(`${fails} failed`)
writeFileSync(resolve(repo, 'review/scratch/ui/open2/review_explorer.out'), `# OPEN-2 E2, ${new Date().toISOString().slice(0, 10)}: node harness/open2ExplorerShot.ts, 1440 x 940, Review ply 8, the Explorer pane\n` + lines.join('\n') + '\n')
console.log(lines.join('\n'))
await dp.context().browser()!.close()
await server.close()
process.exit(fails ? 1 : 0)
