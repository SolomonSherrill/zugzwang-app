/**
 * COST-3 C screenshots for the owner's review (EXPLANATIONS.md "COST-3", C), 1440 x 940, a dev build over the fake sidecar with the
 * real core's texts (review/ui_fixtures/cost3_fixtures.json), with DOM checks and pixel diffs as numbers (no builder reads the
 * images; DESIGN.md "Owner rulings, 2026-11-21", 1). Each shot is diffed against the same move with the cost off (?state=nocost: what
 * a packaged build shows). Chromium, and the line once in WebKit:
 *   1. mistake-card: an opening mistake (game 78, ply 16): the new sentence in the card
 *   2. line: a bad move (game 4, ply 33): the good-and-bad line under the card
 *   3. middlegame: a middlegame mistake (game 336, ply 22): unchanged
 * DOM checks: the card inside the viewport and its column, nothing in it outside the box or overflowing, the page not scrolling.
 *   cd desktop && node harness/cost3Shots.ts <outDir>
 */
import { mkdirSync, writeFileSync } from 'node:fs'
import { resolve, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import { chromium, webkit, type Browser, type Page } from 'playwright'
import { pixelDiff } from './pixels.ts'

const here = dirname(fileURLToPath(import.meta.url))
const out = resolve(process.argv[2])
mkdirSync(out, { recursive: true })
const server = await createServer({ configFile: resolve(here, '..', 'vite.harness.config.ts'), server: { port: 5319, strictPort: false, host: '127.0.0.1' }, logLevel: 'silent' })
await server.listen()
const base = `http://127.0.0.1:${(server.httpServer!.address() as { port: number }).port}`
const lines: string[] = ['# COST-3 C screenshots (harness/cost3Shots.ts), 1440 x 940, a dev build; pixel diff: any channel > 32 of 255, against the same move with the cost off (?state=nocost)']
const W = 1440, H = 940

async function open(b: Browser, game: number, ply: number, state = ''): Promise<Page> {
  const page = await b.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1 })
  await page.goto(base + `/?screen=review&game=${game}&ply=${ply}${state ? '&state=' + state : ''}`)
  await page.locator('cg-board:visible').first().waitFor()
  await page.getByRole('tab', { name: 'Moves' }).click()
  await page.locator('[data-testid="move-card"]').waitFor()
  await page.waitForTimeout(1000)                 // the stand-in's event comes after 400 ms
  return page
}
async function dom(page: Page, sel: string) {
  return page.evaluate((s) => {
    const fails: string[] = []
    const de = document.documentElement
    const el = document.querySelector(s) as HTMLElement | null
    if (!el) return ['missing: ' + s]
    const r = el.getBoundingClientRect()
    if (r.left < 0 || r.top < 0 || r.right > innerWidth || r.bottom > innerHeight) fails.push('outside the viewport')
    const col = el.closest('aside, .side, .rail, .panel') as HTMLElement | null
    if (col) { const c = col.getBoundingClientRect(); if (r.left < c.left - 1 || r.right > c.right + 1) fails.push('outside its column') }
    for (const e of el.querySelectorAll<HTMLElement>('*')) {
      const b = e.getBoundingClientRect()
      if (b.width > 0 && (b.left < r.left - 1 || b.right > r.right + 1)) fails.push('outside the box: ' + (e.className || e.tagName))
      if (e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).overflowX !== 'visible') fails.push('overflows: ' + (e.className || e.tagName))
    }
    if (el.scrollHeight > el.clientHeight + 1) fails.push('the card scrolls (' + el.scrollHeight + ' > ' + el.clientHeight + ')')
    if (de.scrollHeight > de.clientHeight + 1 || de.scrollWidth > de.clientWidth + 1) fails.push('the page scrolls')
    return fails.slice(0, 6)
  }, sel)
}
async function diff(page: Page, a: Buffer, b: Buffer) {
  const r = await pixelDiff(page, a.toString('base64'), b.toString('base64'))
  return `${(r.share * 100).toFixed(2)} % changed, ${r.nRegions} regions${r.regions.length ? ': ' + r.regions.map((x) => `${x.w}x${x.h}@${x.x},${x.y}`).join(' ') : ''}`
}
const say = async (p: Page, id: string) => ((await p.getByTestId(id).count()) ? (await p.getByTestId(id).innerText()).trim() : '(none)')

const SHOTS = [
  { n: 1, name: 'mistake-card', game: 78, ply: 16 },
  { n: 2, name: 'line', game: 4, ply: 33 },
  { n: 3, name: 'middlegame', game: 336, ply: 22 },
]
try {
  for (const [bn, bt] of [['chromium', chromium], ['webkit', webkit]] as const) {
    const b = await bt.launch({ headless: true })
    try {
      for (const s of SHOTS) {
        if (bn === 'webkit' && s.name !== 'line') continue
        const p = await open(b, s.game, s.ply)
        const shot = await p.screenshot()
        const f = await dom(p, '[data-testid="move-card"]')
        const head = (await p.locator('[data-testid="move-card"] .mv').innerText()).replace(/\n+/g, ' ')
        const q = await open(b, s.game, s.ply, 'nocost')
        const ref = await q.screenshot()
        const file = `${s.name}-${bn}.png`
        writeFileSync(resolve(out, file), shot)
        writeFileSync(resolve(out, `${s.name}-${bn}-off.png`), ref)
        lines.push(`${s.n}. ${file}: ${head}; the sentence "${await say(p, 'card-sentence')}"; the line "${await say(p, 'card-effects')}"; DOM: ${f.length ? f.join('; ') : 'no failures'}; against ${s.name}-${bn}-off.png (the cost off): ${await diff(p, ref, shot)}`)
        await p.close()
        await q.close()
      }
    } finally {
      await b.close()
    }
  }
} finally {
  await server.close()
}
writeFileSync(resolve(out, 'shots.out'), lines.join('\n') + '\n')
process.stdout.write(lines.join('\n') + '\n')
