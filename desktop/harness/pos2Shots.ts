/**
 * POS-2 screenshots for the owner's review, with their DOM checks and pixel diffs as numbers (DESIGN.md "Owner rulings,
 * 2026-11-21", 1; no builder reads the images). In the harness at 1440 x 940, Chromium and WebKit:
 *   slide: Review's Report with the switch off (the recorded report) and on (?state=slide, the slideLine as
 *          core/game_report.py shapes it);
 *   plans: Review's Moves tab on the first move with a card, off (?state=cards) and on (?state=plans, the card's plan line
 *          as core/card.py shapes it).
 * Each pair's pixel diff (on against off) and the DOM checks (the new line inside its container and the viewport; no
 * horizontal overflow of the line or its container) go to <outDir>/<part>/checks.out.
 *   cd desktop && node harness/pos2Shots.ts <slide|plans> [outDir]
 */
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { resolve, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import { chromium, webkit, type Page } from 'playwright'
import { pixelDiff } from './pixels.ts'

const here = dirname(fileURLToPath(import.meta.url))
const part = process.argv[2] ?? 'slide'
const out = resolve(process.argv[3] ?? resolve(here, '..', '..', 'review', 'scratch', 'pos2', 'ui'), part)
mkdirSync(out, { recursive: true })
const server = await createServer({ configFile: resolve(here, '..', 'vite.harness.config.ts'), server: { port: 5293, strictPort: false, host: '127.0.0.1' }, logLevel: 'silent' })
await server.listen()
const base = `http://127.0.0.1:${(server.httpServer!.address() as { port: number }).port}`
const testid = part === 'slide' ? 'slide-line' : 'card-plan'
const container = part === 'slide' ? '.report .head' : '[data-testid="move-card"]'

async function open(page: Page, on: boolean) {
  if (part === 'slide') {
    await page.goto(base + '/?screen=review&game=main' + (on ? '&state=slide' : ''))
    await page.locator('cg-board:visible').first().waitFor()
    await page.getByRole('tab', { name: 'Report' }).click()
    await page.locator('.report .head').first().waitFor()
  } else {
    await page.goto(base + '/?screen=review&game=main&ply=1&state=' + (on ? 'plans' : 'cards'))
    await page.locator('cg-board:visible').first().waitFor()
    await page.getByRole('tab', { name: 'Moves' }).click()
    for (let i = 0; i < 80; i++) {
      const sel = on ? '[data-testid="card-plan"]' : '[data-testid="move-card"][data-has-card="1"]'
      if ((await page.locator(sel).count()) > 0) break
      await page.keyboard.press('ArrowRight')
      await page.waitForTimeout(60)
    }
  }
  await page.waitForTimeout(400)
}

const lines = [`# POS-2 ${part} shots, ${new Date().toISOString()}, 1440 x 940`]
let n = 0
for (const [name, bt] of [['chromium', chromium], ['webkit', webkit]] as const) {
  const browser = await bt.launch({ headless: true })
  const shots: Record<string, string> = {}
  for (const on of [false, true]) {
    const page = await browser.newPage({ viewport: { width: 1440, height: 940 } })
    await open(page, on)
    const f = resolve(out, `${name}-${part}-${on ? 'on' : 'off'}.png`)
    await page.screenshot({ path: f })
    shots[on ? 'on' : 'off'] = f
    const dom = await page.evaluate(([tid, cont]) => {
      const el = document.querySelector(`[data-testid="${tid}"]`) as HTMLElement | null
      const c = document.querySelector(cont) as HTMLElement | null
      if (!el) return { line: false, containerOverflowX: c ? c.scrollWidth - c.clientWidth : null }
      const r = el.getBoundingClientRect()
      const cr = (el.closest(cont) as HTMLElement | null)?.getBoundingClientRect()
      return {
        line: true, text: el.innerText,
        box: [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)],
        insideContainer: !!cr && r.left >= cr.left - 0.5 && r.right <= cr.right + 0.5 && r.top >= cr.top - 0.5 && r.bottom <= cr.bottom + 0.5,
        insideViewport: r.left >= 0 && r.top >= 0 && r.right <= innerWidth && r.bottom <= innerHeight,
        lineOverflowX: el.scrollWidth - el.clientWidth,
        containerOverflowX: c ? c.scrollWidth - c.clientWidth : null,
      }
    }, [testid, container] as const)
    lines.push(`${++n}  ${name} ${part} ${on ? 'on' : 'off'}: DOM ${JSON.stringify(dom)}`)
    await page.close()
  }
  const p2 = await browser.newPage()
  await p2.setContent('<body></body>')
  const d = await pixelDiff(p2, readFileSync(shots.off).toString('base64'), readFileSync(shots.on).toString('base64'))
  lines.push(`${++n}  ${name}: on vs off ${(d.share * 100).toFixed(2)} % of pixels changed, ${d.nRegions} regions${d.regions.slice(0, 4).map((r) => ` ${r.w}x${r.h}@${r.x},${r.y}`).join('')}`)
  await browser.close()
}
writeFileSync(resolve(out, 'checks.out'), lines.join('\n') + '\n')
console.log(lines.join('\n'))
await server.close()
