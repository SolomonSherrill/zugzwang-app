/**
 * SHIP-2 D screenshots for the owner's review (EXPLANATIONS.md "SHIP-2", D): six positions (his C1, C4, C7 and C8, a missed move, a brilliant by M) as the
 * app draws them over the fake sidecar with the real core's answers (review/ui_fixtures/ship2_fixtures.json): Review at 1440 x 940, and the website's phone
 * layout at 390 x 844 (the same screen with __PLATFORM__ "web"). DOM checks and pixel diffs as numbers (no builder reads the images): the card's text, the
 * arrows with their squares and colours (no two on the same squares), the marked squares, the legend's lines, the boxes; each shot against the same move
 * with the cost off (?state=nocost).
 *   cd desktop && node harness/ship2Shots.ts <outDir>
 */
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { resolve, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import { chromium, webkit, type Browser, type Page } from 'playwright'
import { pixelDiff } from './pixels.ts'

const here = dirname(fileURLToPath(import.meta.url))
const out = resolve(process.argv[2])
mkdirSync(out, { recursive: true })
const cases = JSON.parse(readFileSync(resolve(here, '../../review/ui_fixtures/ship2_fixtures.json'), 'utf8')).meta.cases as Record<string, { gameId: number; ply: number }>
const lines: string[] = ['# SHIP-2 D screenshots (harness/ship2Shots.ts); pixel diff: any channel > 32 of 255, against the same move with the cost off (?state=nocost)']

async function open(b: Browser, base: string, game: number, ply: number, phone: boolean, state = ''): Promise<Page> {
  const page = await b.newPage(phone ? { viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, hasTouch: true } : { viewport: { width: 1440, height: 940 }, deviceScaleFactor: 1 })
  await page.route((u) => u.hostname !== '127.0.0.1', (r) => r.abort())      // nothing leaves this Mac
  page.on('pageerror', (e) => lines.push('   PAGE ERROR ' + e.message.slice(0, 200)))
  await page.goto(base + `/?screen=review&game=${game}&ply=${ply}${state ? '&state=' + state : ''}`)
  if (!phone) await page.locator('cg-board:visible').first().waitFor()
  if (!phone) await page.getByRole('tab', { name: 'Moves' }).click()
  else {
    await page.getByTestId('phone-review').waitFor()
    await page.waitForFunction(() => !['loading', undefined].includes((document.querySelector('[data-testid="phone-review"]') as HTMLElement | null)?.dataset.stage))
    await page.waitForTimeout(1500)
    if ((await page.getByTestId('phone-card').getAttribute('data-height')) === 'line') await page.getByTestId('phone-verdict').click()    // a line under no card: a tap away
  }
  await page.waitForTimeout(1500)                 // the stand-in's event comes after 400 ms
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


const marks = (p: Page) => p.evaluate(() => {
  const vis = (e: Element) => e.getBoundingClientRect().width > 0
  const svg = [...document.querySelectorAll('[data-testid="board-marks"]')].filter(vis)[0]
  if (!svg) return { arrows: [] as string[], squares: [] as string[], legend: [] as string[] }
  return {
    arrows: [...svg.querySelectorAll('g.arrow')].map((g) => `${(g as SVGElement).dataset.color}${(g as SVGElement).dataset.dashed ? ' dashed' : ''} ${(g as SVGElement).dataset.from}-${(g as SVGElement).dataset.to}`),
    squares: [...document.querySelectorAll('cg-board square')].filter(vis).map((s) => `${s.className}@${(s as unknown as { cgKey?: string }).cgKey ?? ''}`).filter((s) => /mark|red|green|yellow|blue|card/.test(s)),
    legend: [...document.querySelectorAll('[data-testid="card-legend"] .lg')].filter(vis).map((x) => x.textContent!.trim()),
  }
})
for (const phone of process.env.ONLY === 'phone' ? [true] : [false, true]) {
  const server = await createServer({ configFile: resolve(here, '..', 'vite.harness.config.ts'), ...(phone ? { define: { __PLATFORM__: '"web"' }, cacheDir: resolve(here, '..', '.vite-harness', 'ship2-web') } : {}),
    server: { port: phone ? 5342 : 5341, strictPort: false, host: '127.0.0.1' }, logLevel: 'silent' })
  await server.listen()
  const base = `http://127.0.0.1:${(server.httpServer!.address() as { port: number }).port}`
  try {
    for (const [bn, bt] of [['chromium', chromium], ['webkit', webkit]] as const) {
      const b = await bt.launch({ headless: true })
      try {
        for (const [name, c] of Object.entries(cases)) {
          const p = await open(b, base, c.gameId, c.ply, phone)
          const shot = await p.screenshot()
          const card = phone ? '[data-testid="phone-card"]' : '[data-testid="move-card"]'
          const f = await dom(p, card)
          const m = await marks(p)
          const twice = m.arrows.map((a) => a.split(' ').at(-1)).filter((x, i, all) => all.indexOf(x) !== i)
          const q = await open(b, base, c.gameId, c.ply, phone, 'nocost')
          const ref = await q.screenshot()
          const file = `${name}-${phone ? 390 : 1440}-${bn}.png`
          if (bn === 'chromium') writeFileSync(resolve(out, file), shot)
          lines.push(`${file}${bn === 'webkit' ? ' (not kept)' : ''}: "${await say(p, 'card-sentence')}"; the line "${await say(p, 'card-effects')}"; ${phone ? 'card ' + (await p.getByTestId('phone-card').getAttribute('data-height')) + '; ' : ''}arrows ${m.arrows.join(', ') || 'none'}${twice.length ? ' TWO ON ' + twice.join() : ''}; squares ${m.squares.join(', ') || 'none'}; legend ${m.legend.join(' / ') || 'none'}; DOM: ${f.length ? f.join('; ') : 'no failures'}; against the cost off: ${await diff(p, ref, shot)}`)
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
}
writeFileSync(resolve(out, 'shots.out'), lines.join('\n') + '\n')
process.stdout.write(lines.join('\n') + '\n')
