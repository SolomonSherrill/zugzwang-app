/**
 * EXPLAIN-2 D screenshots for the owner's review, with their DOM checks and pixel diffs as numbers (DESIGN.md "Owner rulings,
 * 2026-11-21", 1; no builder reads the images). In the harness at 1440 x 940, Chromium and WebKit: Review's Moves tab on the
 * first move with a card (?state=why), "Why?" closed and open: the whole window and the card alone (the card's clip, for the
 * visual check against the mockup). DOM checks: the trail inside the card and the card inside its column and the viewport, no
 * sideways overflow (trail, card, the Moves pane), every trail element inside the card's box. Pixel diff, open against closed.
 *   cd desktop && node harness/e2WhyShots.ts [outDir]
 */
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { resolve, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import { chromium, webkit, type Page } from 'playwright'
import { pixelDiff } from './pixels.ts'

const here = dirname(fileURLToPath(import.meta.url))
const out = resolve(process.argv[2] ?? resolve(here, '..', '..', 'review', 'scratch', 'explain2', 'ui'))
mkdirSync(out, { recursive: true })
const server = await createServer({ configFile: resolve(here, '..', 'vite.harness.config.ts'), server: { port: 5297, strictPort: false, host: '127.0.0.1' }, logLevel: 'silent' })
await server.listen()
const base = `http://127.0.0.1:${(server.httpServer!.address() as { port: number }).port}`

async function open(page: Page, on: boolean) {
  await page.goto(base + '/?screen=review&game=main&ply=1&state=why')
  await page.locator('cg-board:visible').first().waitFor()
  await page.getByRole('tab', { name: 'Moves' }).click()
  for (let i = 0; i < 80; i++) {
    if ((await page.locator('[data-testid="move-card"][data-has-card="1"]').count()) > 0) break
    await page.keyboard.press('ArrowRight')
    await page.waitForTimeout(60)
  }
  if (on) await page.locator('[data-testid="card-why-toggle"]').click()
  await page.waitForTimeout(400)
}

const lines = [`# EXPLAIN-2 D "Why?" shots, ${new Date().toISOString()}, 1440 x 940`]
let n = 0
for (const [name, bt] of [['chromium', chromium], ['webkit', webkit]] as const) {
  const browser = await bt.launch({ headless: true })
  const shots: Record<string, string> = {}
  for (const on of [false, true]) {
    const page = await browser.newPage({ viewport: { width: 1440, height: 940 } })
    await open(page, on)
    const f = resolve(out, `${name}-why-${on ? 'open' : 'closed'}.png`)
    await page.screenshot({ path: f })
    shots[on ? 'on' : 'off'] = f
    const card = page.locator('[data-testid="move-card"]').first()
    await card.screenshot({ path: resolve(out, `${name}-why-${on ? 'open' : 'closed'}-card.png`) })
    const dom = await page.evaluate(() => {
      const card = document.querySelector('[data-testid="move-card"]') as HTMLElement
      const trail = document.querySelector('[data-testid="card-why"]') as HTMLElement | null
      const pane = card.parentElement as HTMLElement
      const cr = card.getBoundingClientRect()
      const pr = pane.getBoundingClientRect()
      const box = (r: DOMRect) => [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)]
      const outside = trail ? [...trail.querySelectorAll('*')].filter((c) => {
        const b = c.getBoundingClientRect()
        return b.width > 0 && (b.left < cr.left - 0.5 || b.right > cr.right + 0.5)
      }).length : 0
      return {
        card: box(cr), trail: trail ? box(trail.getBoundingClientRect()) : null,
        cardInColumn: cr.left >= pr.left - 0.5 && cr.right <= pr.right + 0.5,
        cardInViewport: cr.left >= 0 && cr.top >= 0 && cr.right <= innerWidth && cr.bottom <= innerHeight,
        trailInCard: trail ? (() => { const r = trail.getBoundingClientRect(); return r.left >= cr.left - 0.5 && r.right <= cr.right + 0.5 })() : null,
        trailElementsOutsideCard: outside,
        overflowX: { trail: trail ? trail.scrollWidth - trail.clientWidth : null, card: card.scrollWidth - card.clientWidth, pane: pane.scrollWidth - pane.clientWidth },
        cardScrollsY: card.scrollHeight > card.clientHeight,
        legend: (document.querySelector('[data-testid="card-legend"]') as HTMLElement | null)?.innerText ?? null,
      }
    })
    lines.push(`${++n}  ${name} ${on ? 'open' : 'closed'}: DOM ${JSON.stringify(dom)}`)
    await page.close()
  }
  const p2 = await browser.newPage()
  await p2.setContent('<body></body>')
  const d = await pixelDiff(p2, readFileSync(shots.off).toString('base64'), readFileSync(shots.on).toString('base64'))
  lines.push(`${++n}  ${name} pixel diff open vs closed: ${JSON.stringify(d)}`)
  await browser.close()
}
writeFileSync(resolve(out, 'checks.out'), lines.join('\n') + '\n')
console.log(lines.join('\n'))
await server.close()
