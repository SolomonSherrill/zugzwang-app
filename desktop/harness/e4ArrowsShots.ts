/**
 * EXPLAIN-4 D screenshots for the owner's review, with DOM checks and pixel diffs as numbers (DESIGN.md "Owner rulings,
 * 2026-11-21", 1; no builder reads the images). The harness page e4arrows.html (the owner's cases M4, M10, R5, R11 and a seeded
 * sample, e4_arrows_fixtures.json from review/scratch/explain4/d_cases.py), each case alone at 820 x 560, Chromium and WebKit;
 * then the same with ?off=1 (no marks). DOM checks per board: the arrows drawn (svg g.arrow) against the card's marks, each
 * arrow's tip inside the board, the board and its legend inside the case and the viewport, no sideways overflow; the legend's
 * labels. Pixel diff per case: marks off against on, the whole viewport (share changed, regions).
 *   cd desktop && node harness/e4ArrowsShots.ts [outDir]
 */
import { mkdirSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { resolve, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import { chromium, webkit, type Page } from 'playwright'
import { pixelDiff } from './pixels.ts'

const here = dirname(fileURLToPath(import.meta.url))
const out = resolve(process.argv[2] ?? resolve(here, '..', '..', 'review', 'scratch', 'explain4', 'ui'))
mkdirSync(out, { recursive: true })
const tmp = mkdtempSync(resolve(tmpdir(), 'e4arrows-'))
const cases = JSON.parse(readFileSync(resolve(here, 'e4_arrows_fixtures.json'), 'utf8')) as { name: string }[]
const server = await createServer({ configFile: resolve(here, '..', 'vite.harness.config.ts'), server: { port: 5299, strictPort: false, host: '127.0.0.1' }, logLevel: 'silent' })
await server.listen()
const base = `http://127.0.0.1:${(server.httpServer!.address() as { port: number }).port}`

async function open(page: Page, name: string, off: boolean) {
  await page.goto(`${base}/e4arrows.html?case=${name}${off ? '&off=1' : ''}`)
  await page.locator('cg-board').first().waitFor()
  await page.waitForTimeout(400)
}

const lines = [`# EXPLAIN-4 D arrow shots, ${new Date().toISOString()}, 820 x 560 a case`]
let k = 0
for (const [bname, bt] of [['chromium', chromium], ['webkit', webkit]] as const) {
  const browser = await bt.launch({ headless: true })
  for (const c of cases) {
    const shots: Record<string, string> = {}
    for (const off of [false, true]) {
      const page = await browser.newPage({ viewport: { width: 820, height: 560 } })
      await open(page, c.name, off)
      const f = resolve(out, `${bname}-${c.name}${off ? '-off' : ''}.png`)
      await page.locator('section').first().screenshot({ path: f })
      // the pixel diff compares the whole viewport (the same size on and off: the off case has no legend, so its section is
      // shorter; checker D round 1)
      const vp = resolve(tmp, `${bname}-${c.name}${off ? '-off' : ''}-vp.png`)
      await page.screenshot({ path: vp })
      shots[off ? 'off' : 'on'] = vp
      if (!off) {
        const dom = await page.evaluate(() => {
          const sec = document.querySelector('section') as HTMLElement
          const sr = sec.getBoundingClientRect()
          const inside = (r: DOMRect, o: DOMRect) => r.left >= o.left - 0.5 && r.right <= o.right + 0.5 && r.top >= o.top - 0.5 && r.bottom <= o.bottom + 0.5
          return [...sec.querySelectorAll('figure')].map((fig) => {
            const f = fig as HTMLElement
            const board = f.querySelector('cg-board') as HTMLElement
            const br = board.getBoundingClientRect()
            const arrows = [...f.querySelectorAll('g.arrow')].map((g) => {
              const e = g as SVGGElement
              const tx = Number(e.dataset.tipX), ty = Number(e.dataset.tipY)
              return { from: e.dataset.from, to: e.dataset.to, color: e.dataset.color, dashed: e.dataset.dashed === '1', tipInside: tx >= 0 && tx <= 800 && ty >= 0 && ty <= 800, tx, ty }
            })
            // arrows into one square: the least distance between their tips, in squares (heads apart when it exceeds 0.4)
            let tipGap: number | null = null
            for (let i = 0; i < arrows.length; i++) for (let j = i + 1; j < arrows.length; j++)
              if (arrows[i].to === arrows[j].to) {
                const d = Math.hypot(arrows[i].tx - arrows[j].tx, arrows[i].ty - arrows[j].ty) / 100
                tipGap = tipGap === null ? d : Math.min(tipGap, d)
              }
            const lg = f.querySelector('[data-testid="card-legend"]') as HTMLElement | null
            return {
              step: Number(f.dataset.step), marks: Number(f.dataset.marks), arrowsDrawn: arrows.length,
              arrows: arrows.map(({ tx: _x, ty: _y, ...a }) => a), tipGap: tipGap === null ? null : Math.round(tipGap * 100) / 100,
              boardInsideCase: inside(br, sr), boardInsideViewport: br.left >= 0 && br.top >= 0 && br.right <= innerWidth && br.bottom <= innerHeight,
              legend: lg ? [...lg.querySelectorAll('.lg')].map((x) => (x as HTMLElement).innerText.trim()) : [],
              legendInsideCase: lg ? inside(lg.getBoundingClientRect(), sr) : null,
              overflowX: f.scrollWidth - f.clientWidth,
            }
          })
        })
        lines.push(`${++k}  ${bname} ${c.name}: DOM ${JSON.stringify(dom)}`)
      }
      await page.close()
    }
    const p2 = await browser.newPage()
    await p2.setContent('<body></body>')
    const d = await pixelDiff(p2, readFileSync(shots.off).toString('base64'), readFileSync(shots.on).toString('base64'))
    lines.push(`${++k}  ${bname} ${c.name} pixel diff marks off vs on (the whole 820 x 560 viewport): ${JSON.stringify(d)}`)
    await p2.close()
  }
  await browser.close()
}
writeFileSync(resolve(out, 'checks.out'), lines.join('\n') + '\n')
console.log(lines.join('\n'))
await server.close()
