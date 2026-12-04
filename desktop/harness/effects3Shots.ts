/**
 * EFFECTS-3 D screenshots for the owner's review (EVAL.md "EFFECTS-3", D): the "what the move does" line in the harness over the
 * fake sidecar (?state=effects: ?state=cards' answers with an effects_line, Analysis's labels with a line), 1440 x 940:
 *   1. review-card: a move with a card, the line in grey under the card's sentence (Chromium and WebKit)
 *   2. review-alone: a move with no card, the line alone in the card's place (Chromium)
 *   3. analysis: Analysis's move line, the line under the label (Chromium)
 * Each beside the same view without the line (saved as <name>-without.png) (?state=cards, or Analysis's default), pixel-diffed, reported as numbers. DOM checks:
 * the line inside its card or section, no overflow, the page does not scroll, the card does not scroll.
 *   cd desktop && node harness/effects3Shots.ts <outDir>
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
const server = await createServer({ configFile: resolve(here, '..', 'vite.harness.config.ts'), server: { port: 5313, strictPort: false, host: '127.0.0.1' }, logLevel: 'silent' })
await server.listen()
const base = `http://127.0.0.1:${(server.httpServer!.address() as { port: number }).port}`
const lines: string[] = ['# EFFECTS-3 D screenshots (harness/effects3Shots.ts), 1440 x 940; pixel diff against the same view without the line (any channel > 32 of 255)']

async function review(b: Browser, state: string): Promise<Page> {
  const page = await b.newPage({ viewport: { width: 1440, height: 940 } })
  await page.goto(base + `/?screen=review&game=main&ply=0&state=${state}`)
  await page.locator('cg-board:visible').first().waitFor()
  await page.getByRole('tab', { name: 'Moves' }).click()
  await page.waitForTimeout(400)
  return page
}
async function stepTo(page: Page, want: { card: boolean }): Promise<number> {
  for (let i = 0; i < 90; i++) {
    const c = page.locator('[data-testid="move-card"]')
    if ((await c.count()) && (await c.getAttribute('data-has-card')) === (want.card ? '1' : '0') && (await c.locator('[data-testid="card-effects"]').count())) return i
    await page.keyboard.press('ArrowRight')
    await page.waitForTimeout(80)
  }
  throw new Error('no such move')
}
async function analysis(b: Browser, state: string): Promise<Page> {
  const page = await b.newPage({ viewport: { width: 1440, height: 940 } })
  await page.addInitScript(() => localStorage.setItem('zugzwang.prefs', JSON.stringify({ explorerSource: 'elite' })))
  await page.goto(base + '/?screen=analysis' + (state ? '&state=' + state : ''))
  await page.locator('cg-board:visible').first().waitFor()
  await page.waitForTimeout(300)
  await page.locator('[data-testid="analysis-explorer"] button.row').first().click()
  await page.locator('[data-testid="move-line"] .ml').waitFor({ timeout: 5000 })
  return page
}
async function dom(page: Page, inner: string, outer: string) {
  return page.evaluate(([a, o]) => {
    const i = document.querySelector(a) as HTMLElement | null
    const c = document.querySelector(o) as HTMLElement
    const de = document.documentElement
    const fails: string[] = []
    if (!i) return ['the line is missing']
    const r = i.getBoundingClientRect(), q = c.getBoundingClientRect()
    if (r.left < q.left - 0.5 || r.right > q.right + 0.5 || r.top < q.top - 0.5 || r.bottom > q.bottom + 0.5) fails.push('the line outside its container')
    if (r.right > innerWidth || r.bottom > innerHeight) fails.push('the line outside the viewport')
    if (i.scrollWidth > i.clientWidth + 1) fails.push('the line overflows')
    if (de.scrollHeight > de.clientHeight + 1 || de.scrollWidth > de.clientWidth + 1) fails.push('the page scrolls')
    if (o.includes('move-card') && c.scrollHeight > c.clientHeight + 1) fails.push('the card scrolls')
    return fails
  }, [inner, outer])
}
async function diff(page: Page, a: Buffer, b: Buffer) {
  const r = await pixelDiff(page, a.toString('base64'), b.toString('base64'))
  return `${(r.share * 100).toFixed(2)} % changed, ${r.nRegions} regions${r.regions.length ? ': ' + r.regions.map((x) => `${x.w}x${x.h}@${x.x},${x.y}`).join(' ') : ''}`
}

try {
  for (const [name, bt] of [['chromium', chromium], ['webkit', webkit]] as const) {
    const b = await bt.launch({ headless: true })
    try {
      // 1. a card with the line
      const p1 = await review(b, 'effects')
      const n1 = await stepTo(p1, { card: true })
      await p1.waitForTimeout(600)
      const f1 = await dom(p1, '[data-testid="card-effects"]', '[data-testid="move-card"]')
      const s1 = await p1.screenshot()
      const t1 = await p1.locator('[data-testid="card-effects"]').innerText()
      const q1 = await review(b, 'cards')
      for (let i = 0; i < n1; i++) { await q1.keyboard.press('ArrowRight'); await q1.waitForTimeout(80) }
      await q1.waitForTimeout(600)
      const r1 = await q1.screenshot()
      writeFileSync(resolve(out, `review-card-${name}.png`), s1)
      writeFileSync(resolve(out, `review-card-${name}-without.png`), r1)
      lines.push(`review-card-${name}.png: "${t1}" (${n1} moves in); DOM: ${f1.length ? f1.join('; ') : 'no failures'}; against ?state=cards: ${await diff(p1, r1, s1)}`)
      await p1.close(); await q1.close()
      if (name === 'webkit') break
      // 2. a move with only the line
      const p2 = await review(b, 'effects')
      const n2 = await stepTo(p2, { card: false })
      await p2.waitForTimeout(600)
      const f2 = await dom(p2, '[data-testid="card-effects"]', '[data-testid="move-card"]')
      const s2 = await p2.screenshot()
      const t2 = await p2.locator('[data-testid="card-effects"]').innerText()
      const q2 = await review(b, 'cards')
      for (let i = 0; i < n2; i++) { await q2.keyboard.press('ArrowRight'); await q2.waitForTimeout(80) }
      await q2.waitForTimeout(600)
      const r2 = await q2.screenshot()
      writeFileSync(resolve(out, `review-alone-${name}.png`), s2)
      writeFileSync(resolve(out, `review-alone-${name}-without.png`), r2)
      lines.push(`review-alone-${name}.png: "${t2}" (${n2} moves in); DOM: ${f2.length ? f2.join('; ') : 'no failures'}; against ?state=cards: ${await diff(p2, r2, s2)}`)
      await p2.close(); await q2.close()
      // 3. Analysis's move line
      const p3 = await analysis(b, 'effects')
      await p3.locator('[data-testid="move-effects"]').waitFor({ timeout: 5000 })
      await p3.waitForTimeout(500)
      const f3 = await dom(p3, '[data-testid="move-effects"]', '[data-testid="move-line"]')
      const s3 = await p3.screenshot()
      const t3 = await p3.locator('[data-testid="move-line"]').innerText()
      const q3 = await analysis(b, '')
      await q3.waitForTimeout(500)
      const r3 = await q3.screenshot()
      writeFileSync(resolve(out, `analysis-${name}.png`), s3)
      writeFileSync(resolve(out, `analysis-${name}-without.png`), r3)
      lines.push(`analysis-${name}.png: "${t3.replace(/\n/g, ' / ')}"; DOM: ${f3.length ? f3.join('; ') : 'no failures'}; against Analysis without the line: ${await diff(p3, r3, s3)}`)
      await p3.close(); await q3.close()
    } finally {
      await b.close()
    }
  }
} finally {
  await server.close()
}
writeFileSync(resolve(out, 'shots.out'), lines.join('\n') + '\n')
process.stdout.write(lines.join('\n') + '\n')
