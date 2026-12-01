/**
 * EXPLAIN-3 D screenshots for the owner's review, with their DOM checks and pixel diffs as numbers (DESIGN.md "Owner rulings,
 * 2026-11-21", 1; no builder reads the images). In the harness at 1440 x 940, Chromium and WebKit: Review's Moves tab on the
 * first position whose engine panel shows a plan line (?state=plans: each explain_move result with the sidecar's plan) and the
 * same position with the switch off (?state=cards): the whole window and the engine panel alone (its clip, for the visual check
 * against the mockup). DOM checks: the plan line inside the panel and the viewport, under the top line's row, no sideways
 * overflow (the line, the panel, the Moves pane), its left edge against the top line's moves (px). Pixel diff, on against off.
 *   cd desktop && node harness/e3PlanShots.ts [outDir]
 */
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { resolve, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import { chromium, webkit, type Page } from 'playwright'
import { pixelDiff } from './pixels.ts'

const here = dirname(fileURLToPath(import.meta.url))
const out = resolve(process.argv[2] ?? resolve(here, '..', '..', 'review', 'scratch', 'explain3', 'ui'))
mkdirSync(out, { recursive: true })
const server = await createServer({ configFile: resolve(here, '..', 'vite.harness.config.ts'), server: { port: 5298, strictPort: false, host: '127.0.0.1' }, logLevel: 'silent' })
await server.listen()
const base = `http://127.0.0.1:${(server.httpServer!.address() as { port: number }).port}`

async function open(page: Page, state: string, presses: number | null): Promise<number> {
  await page.goto(base + '/?screen=review&game=main&ply=1&state=' + state)
  await page.locator('cg-board:visible').first().waitFor()
  await page.getByRole('tab', { name: 'Moves' }).click()
  let n = 0
  if (presses === null) {
    for (; n < 80; n++) {
      if ((await page.locator('[data-testid="engine-plan"]').count()) > 0) break
      await page.keyboard.press('ArrowRight')
      await page.waitForTimeout(80)
    }
  } else {
    for (; n < presses; n++) {
      await page.keyboard.press('ArrowRight')
      await page.waitForTimeout(80)
    }
  }
  await page.waitForTimeout(500)
  return n
}

const lines = [`# EXPLAIN-3 D plan-line shots, ${new Date().toISOString()}, 1440 x 940`]
let k = 0
for (const [name, bt] of [['chromium', chromium], ['webkit', webkit]] as const) {
  const browser = await bt.launch({ headless: true })
  const shots: Record<string, string> = {}
  let presses: number | null = null
  for (const on of [true, false]) {
    const page = await browser.newPage({ viewport: { width: 1440, height: 940 } })
    presses = await open(page, on ? 'plans' : 'cards', on ? null : presses)
    const f = resolve(out, `${name}-plan-${on ? 'on' : 'off'}.png`)
    await page.screenshot({ path: f })
    shots[on ? 'on' : 'off'] = f
    await page.locator('[aria-label="Engine lines"]').first().screenshot({ path: resolve(out, `${name}-plan-${on ? 'on' : 'off'}-panel.png`) })
    const dom = await page.evaluate(() => {
      const panel = document.querySelector('[aria-label="Engine lines"]') as HTMLElement
      const el = document.querySelector('[data-testid="engine-plan"]') as HTMLElement | null
      const pane = panel.parentElement as HTMLElement
      const pr = panel.getBoundingClientRect()
      const box = (r: DOMRect) => [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)]
      const base = { panel: box(pr), panelOverflowX: panel.scrollWidth - panel.clientWidth, paneOverflowX: pane.scrollWidth - pane.clientWidth,
        texts: [...panel.querySelectorAll('.lh, .lw')].map((w) => (w as HTMLElement).innerText.replace(/\s+/g, ' ').trim()) }
      if (!el) return { ...base, plan: false }
      const r = el.getBoundingClientRect()
      const row = el.parentElement!.querySelector('button.line')!.getBoundingClientRect()
      const full = el.parentElement!.querySelector('.full') as HTMLElement | null
      const firstMove = full?.querySelector('.num, .san')?.getBoundingClientRect() ?? null
      return {
        ...base, plan: true, text: el.innerText, box: box(r),
        insidePanel: r.left >= pr.left - 0.5 && r.right <= pr.right + 0.5 && r.top >= pr.top - 0.5 && r.bottom <= pr.bottom + 0.5,
        insideViewport: r.left >= 0 && r.top >= 0 && r.right <= innerWidth && r.bottom <= innerHeight,
        underTopLine: r.top >= row.bottom - 0.5,
        gapBelowTopLine: Math.round(r.top - row.bottom),
        lineOverflowX: el.scrollWidth - el.clientWidth,
        // the text's own left edge (the element's box includes its padding) against the open top line's first move
        leftVsLineMoves: firstMove ? Math.round((() => { const g = document.createRange(); g.selectNodeContents(el); return g.getBoundingClientRect().left })() - firstMove.left) : null,
        textRightInside: (() => { const g = document.createRange(); g.selectNodeContents(el); return g.getBoundingClientRect().right <= pr.right - 0.5 })(),
      }
    })
    lines.push(`${++k}  ${name} plan ${on ? 'on' : 'off'} (${presses} moves in): DOM ${JSON.stringify(dom)}`)
    await page.close()
  }
  const p2 = await browser.newPage()
  await p2.setContent('<body></body>')
  const d = await pixelDiff(p2, readFileSync(shots.off).toString('base64'), readFileSync(shots.on).toString('base64'))
  lines.push(`${++k}  ${name} pixel diff on vs off: ${JSON.stringify(d)}`)
  await browser.close()
}
writeFileSync(resolve(out, 'checks.out'), lines.join('\n') + '\n')
console.log(lines.join('\n'))
await server.close()
