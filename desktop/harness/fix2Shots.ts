/**
 * FIX-2 D screenshots for the owner's review (CHECK.md "FIX-2", D), 1440 x 940, with DOM checks and pixel diffs as numbers (no
 * builder reads the images; DESIGN.md "Owner rulings, 2026-11-21", 1). Chromium, and the question once in WebKit:
 *   1. mistake-card: a move labelled mistake, miss or blunder (the harness's game has blunders, none with a card sentence), in ?state=effects (the stand-in sidecar sends a line on
 *      every move that is not a book move): no line, the card's own sentence; diffed against the same move in ?state=cards
 *   2. good-card: a move with a card and the line (a label that keeps it); diffed against EFFECTS-3's shot of it
 *   3. ask: "Check this line?" with "Check it", "Not now" and "Don't ask again" (the boards' game, two moves); diffed against
 *      CHECK-1's shot of the question (Chromium and WebKit)
 *   4. result: the result card (the line breaks at 6... gxf1=Q+, Win material); diffed against CHECK-2 E's shot of it
 * DOM checks: the card or panel inside the viewport and its column, nothing in it overflowing, the page not scrolling.
 *   cd desktop && node harness/fix2Shots.ts <outDir>
 */
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { resolve, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import { chromium, webkit, type Browser, type Page } from 'playwright'
import { pixelDiff } from './pixels.ts'

const here = dirname(fileURLToPath(import.meta.url))
const repo = resolve(here, '..', '..')
const out = resolve(process.argv[2])
mkdirSync(out, { recursive: true })
const fixtures = process.env.ZUGZWANG_UI_FIXTURES ?? resolve(repo, 'review', 'ui_fixtures')
const ck = (JSON.parse(readFileSync(resolve(fixtures, 'check1_fixtures.json'), 'utf8')).meta.cases as { name: string; gameId: number; ply: number }[]).find((c) => c.name === 'CK')!
const server = await createServer({ configFile: resolve(here, '..', 'vite.harness.config.ts'), server: { port: 5317, strictPort: false, host: '127.0.0.1' }, logLevel: 'silent' })
await server.listen()
const base = `http://127.0.0.1:${(server.httpServer!.address() as { port: number }).port}`
const lines: string[] = ['# FIX-2 D screenshots (harness/fix2Shots.ts), 1440 x 940; pixel diff: any channel > 32 of 255, against the shot named']
const W = 1440, H = 940

async function cards(b: Browser, state: string): Promise<Page> {
  const page = await b.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1 })
  await page.goto(base + `/?screen=review&game=main&ply=0&state=${state}`)
  await page.locator('cg-board:visible').first().waitFor()
  await page.getByRole('tab', { name: 'Moves' }).click()
  await page.waitForTimeout(400)
  return page
}
const BAD = ['Mistake', 'Miss', 'Blunder']
/** steps forward until the card's label is bad (or not) and it has a card (and, for a good one, the line); moves stepped and the label */
async function stepTo(page: Page, bad: boolean): Promise<{ n: number; label: string }> {
  for (let i = 0; i < 120; i++) {
    const c = page.locator('[data-testid="move-card"]')
    if (await c.count()) {
      const nm = (await c.locator('.nm').count()) ? (await c.locator('.nm').innerText()).trim() : ''
      const hasCard = (await c.getAttribute('data-has-card')) === '1'
      const line = (await c.locator('[data-testid="card-effects"]').count()) > 0
      // a bad move with or without a card (the harness's bad moves carry none: their "Compared with" descriptions show)
      if (bad ? BAD.includes(nm) : hasCard && line && nm && !BAD.includes(nm)) return { n: i, label: nm }
    }
    await page.keyboard.press('ArrowRight')
    await page.waitForTimeout(80)
  }
  throw new Error('no such move')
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
    if (de.scrollHeight > de.clientHeight + 1 || de.scrollWidth > de.clientWidth + 1) fails.push('the page scrolls')
    return fails.slice(0, 6)
  }, sel)
}
async function diff(page: Page, a: Buffer, b: Buffer) {
  const r = await pixelDiff(page, a.toString('base64'), b.toString('base64'))
  return `${(r.share * 100).toFixed(2)} % changed, ${r.nRegions} regions${r.regions.length ? ': ' + r.regions.map((x) => `${x.w}x${x.h}@${x.x},${x.y}`).join(' ') : ''}`
}
async function move(page: Page, uci: string) {
  const board = (await page.locator('cg-board:visible').first().boundingBox())!
  const black = await page.locator('.cg-wrap:visible').first().evaluate((e) => e.classList.contains('orientation-black'))
  const s = board.width / 8
  const at = (sq: string) => {
    const f = sq.charCodeAt(0) - 97
    const r = Number(sq[1]) - 1
    return { x: board.x + (black ? 7 - f + 0.5 : f + 0.5) * s, y: board.y + (black ? r + 0.5 : 7 - r + 0.5) * s }
  }
  const a = at(uci.slice(0, 2)), b = at(uci.slice(2, 4))
  await page.mouse.click(a.x, a.y)
  await page.waitForTimeout(40)
  await page.mouse.click(b.x, b.y)
  await page.waitForTimeout(250)
}
async function check1(b: Browser, st: 'ask' | 'result'): Promise<Page> {
  const page = await b.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1 })
  await page.goto(base + `/?screen=review&game=${ck.gameId}&ply=${ck.ply}`)
  await page.locator('cg-board:visible').first().waitFor()
  await page.waitForFunction(() => /\d+ of \d+/.test(document.querySelector('.nav .where')?.textContent ?? ''))
  await page.getByRole('tab', { name: 'Moves' }).click()
  await page.keyboard.press('ArrowLeft')
  await page.waitForFunction(() => / 9 of \d+/.test(document.querySelector('.nav .where')?.textContent ?? ''))
  await page.waitForTimeout(600)
  await move(page, 'g3g2')
  await move(page, 'f3h4')
  await page.getByTestId('check-ask').waitFor({ timeout: 8000 })
  if (st === 'result') {
    await page.getByRole('button', { name: /Check it/ }).click()
    await page.getByTestId('check-card').waitFor()
    await page.getByTestId('check-typed').fill('gxf1=Q')
    await page.getByTestId('check-typed').press('Enter')
    await page.waitForTimeout(300)
    await page.getByRole('button', { name: 'Win material' }).click()
    await page.getByTestId('check-result').waitFor({ timeout: 8000 })
  }
  await page.waitForTimeout(600)
  return page
}
const prev = (p: string) => readFileSync(resolve(repo, p))

try {
  for (const [name, bt] of [['chromium', chromium], ['webkit', webkit]] as const) {
    const b = await bt.launch({ headless: true })
    try {
      if (name === 'chromium') {
        // 1. a bad move's card: no line
        const p1 = await cards(b, 'effects')
        const m1 = await stepTo(p1, true)
        await p1.waitForTimeout(600)
        const s1 = await p1.screenshot()
        const say = (await p1.locator('[data-testid="card-sentence"]').count()) ? await p1.locator('[data-testid="card-sentence"]').innerText() : '(no card sentence) ' + (await p1.locator('[data-testid="move-card"]').innerText()).replace(/\n+/g, ' / ')
        const noLine = (await p1.locator('[data-testid="card-effects"]').count()) === 0
        const f1 = await dom(p1, '[data-testid="move-card"]')
        const q1 = await cards(b, 'cards')
        for (let i = 0; i < m1.n; i++) { await q1.keyboard.press('ArrowRight'); await q1.waitForTimeout(80) }
        await q1.waitForTimeout(600)
        const r1 = await q1.screenshot()
        writeFileSync(resolve(out, 'mistake-card-chromium.png'), s1)
        lines.push(`1. mistake-card-chromium.png: ${m1.label}, ${m1.n} moves in; the line ${noLine ? 'absent' : 'PRESENT'}; the sentence "${say}"; DOM: ${f1.length ? f1.join('; ') : 'no failures'}; against the same move in ?state=cards (no line sent): ${await diff(p1, r1, s1)}`)
        await p1.close(); await q1.close()
        // 2. a good move's card: the line
        const p2 = await cards(b, 'effects')
        const m2 = await stepTo(p2, false)
        await p2.waitForTimeout(600)
        const s2 = await p2.screenshot()
        const t2 = await p2.locator('[data-testid="card-effects"]').innerText()
        const f2 = await dom(p2, '[data-testid="move-card"]')
        writeFileSync(resolve(out, 'good-card-chromium.png'), s2)
        lines.push(`2. good-card-chromium.png: ${m2.label}, ${m2.n} moves in; the line "${t2}"; DOM: ${f2.length ? f2.join('; ') : 'no failures'}; against review/scratch/effects3/ui/review-card-chromium.png: ${await diff(p2, prev('review/scratch/effects3/ui/review-card-chromium.png'), s2)}`)
        await p2.close()
      }
      // 3. the question with "Don't ask again"
      const p3 = await check1(b, 'ask')
      const s3 = await p3.screenshot()
      const btns = await p3.getByTestId('check-ask').getByRole('button').allTextContents()
      const f3 = await dom(p3, '[data-testid="check-ask"]')
      writeFileSync(resolve(out, `ask-${name}.png`), s3)
      lines.push(`3. ask-${name}.png: buttons ${JSON.stringify(btns)}; DOM: ${f3.length ? f3.join('; ') : 'no failures'}; against review/scratch/check1/ui/${name}-1440x940-review-CK0b.png: ${await diff(p3, prev(`review/scratch/check1/ui/${name}-1440x940-review-CK0b.png`), s3)}`)
      await p3.close()
      if (name === 'webkit') break
      // 4. a result card
      const p4 = await check1(b, 'result')
      const s4 = await p4.screenshot()
      const t4 = await p4.locator('[data-testid="check-result"] .vt').innerText()
      const f4 = await dom(p4, '[data-testid="check-card"]')
      writeFileSync(resolve(out, 'result-chromium.png'), s4)
      lines.push(`4. result-chromium.png: "${t4}"; DOM: ${f4.length ? f4.join('; ') : 'no failures'}; against review/scratch/check2/ui/unclear/chromium-1440x940-review-CK1.png: ${await diff(p4, prev('review/scratch/check2/ui/unclear/chromium-1440x940-review-CK1.png'), s4)}`)
      await p4.close()
    } finally {
      await b.close()
    }
  }
} finally {
  await server.close()
}
writeFileSync(resolve(out, 'shots.out'), lines.join('\n') + '\n')
process.stdout.write(lines.join('\n') + '\n')
