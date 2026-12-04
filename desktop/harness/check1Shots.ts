/**
 * CHECK-1 B6 screenshots for the owner's review, with DOM checks and pixel diffs as numbers (DESIGN.md "Owner rulings,
 * 2026-11-21", 1; no builder reads the images). Check my line's states on the boards' game (CK: check1_fixtures.json, its
 * meta keys the case), in Review and in Analyse a position (the case's FEN), at 1440 x 940 and 1280 x 720, Chromium and
 * WebKit: base (no line), CK0a (one move: nothing asks), CK0b (two moves: "Check this line?"), CK0c (the card, after the line's third move), CK1 (the
 * result: the line breaks at 6... gxf1=Q+), CK2 ("why not that?": 5... Bb4+, Not sure).
 * DOM checks: the page does not scroll sideways or down, the panel is inside the viewport and its column, nothing in the
 * panel overflows its box, the legend under the board (CK1, CK2) is inside the window. Pixel diff: CK0a against base (one move: only the board and the move list change).
 *   cd desktop && node harness/check1Shots.ts <outDir>
 */
import { mkdirSync, readFileSync } from 'node:fs'
import { resolve, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import { chromium, webkit, type Page } from 'playwright'
import { pixelDiff } from './pixels.ts'

const here = dirname(fileURLToPath(import.meta.url))
const out = resolve(process.argv[2])
mkdirSync(out, { recursive: true })
const fixtures = process.env.ZUGZWANG_UI_FIXTURES ?? resolve(here, '..', '..', 'review', 'ui_fixtures')
const ck = (JSON.parse(readFileSync(resolve(fixtures, 'check1_fixtures.json'), 'utf8')).meta.cases as { name: string; gameId: number; ply: number }[]).find((c) => c.name === 'CK')!
const CK_FEN = 'rnb1kbnr/pppp1ppp/8/8/3PP2q/5Np1/PPP4P/RNBQKB1R b KQkq - 1 5'
const server = await createServer({ configFile: resolve(here, '..', 'vite.harness.config.ts'), server: { port: 5311, strictPort: false, host: '127.0.0.1' }, logLevel: 'silent' })
await server.listen()
const base = `http://127.0.0.1:${(server.httpServer!.address() as { port: number }).port}`

async function move(page: Page, uci: string) {
  const board = (await page.locator('cg-board:visible').first().boundingBox())!
  const black = await page.locator('.cg-wrap:visible').first().evaluate((e) => e.classList.contains('orientation-black'))
  const s = board.width / 8
  const at = (sq: string) => {
    const f = sq.charCodeAt(0) - 97
    const r = Number(sq[1]) - 1
    return { x: board.x + (black ? 7 - f + 0.5 : f + 0.5) * s, y: board.y + (black ? r + 0.5 : 7 - r + 0.5) * s }
  }
  const a = at(uci.slice(0, 2))
  const b = at(uci.slice(2, 4))
  await page.mouse.click(a.x, a.y)
  await page.waitForTimeout(40)
  await page.mouse.click(b.x, b.y)
  await page.waitForTimeout(250)
}

async function open(page: Page, screen: 'review' | 'analysis') {
  if (screen === 'review') {
    await page.goto(base + `/?screen=review&game=${ck.gameId}&ply=${ck.ply}`)
    await page.locator('cg-board:visible').first().waitFor()
    await page.waitForFunction(() => /\d+ of \d+/.test(document.querySelector('.nav .where')?.textContent ?? ''))
    await page.getByRole('tab', { name: 'Moves' }).click()
    await page.keyboard.press('ArrowLeft')
    await page.waitForFunction(() => / 9 of \d+/.test(document.querySelector('.nav .where')?.textContent ?? ''))
  } else {
    await page.goto(base + `/?screen=review&fen=${encodeURIComponent(CK_FEN)}`)
    await page.locator('cg-board:visible').first().waitFor()
  }
  await page.waitForTimeout(600)
}

async function dom(page: Page) {
  return page.evaluate(() => {
    const de = document.documentElement
    const panel = (document.querySelector('[data-testid="check-card"]') ?? document.querySelector('[data-testid="check-ask"]')) as HTMLElement | null
    const r = panel?.getBoundingClientRect()
    const col = panel?.closest('aside, .side, .rail, .panel') as HTMLElement | null
    const c = col?.getBoundingClientRect()
    const over = panel ? [...panel.querySelectorAll<HTMLElement>('*')].filter((e) => e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).overflowX !== 'visible').map((e) => e.className || e.tagName) : []
    const outside = panel ? [...panel.querySelectorAll<HTMLElement>('*')].filter((e) => { const b = e.getBoundingClientRect(); return b.width > 0 && (b.left < r!.left - 1 || b.right > r!.right + 1) }).map((e) => (e.className || e.tagName) + '') : []
    return {
      overflowX: de.scrollWidth - de.clientWidth, overflowY: de.scrollHeight - de.clientHeight,
      panel: panel ? { x: Math.round(r!.left), y: Math.round(r!.top), w: Math.round(r!.width), h: Math.round(r!.height),
        insideViewport: r!.left >= 0 && r!.top >= 0 && r!.right <= innerWidth && r!.bottom <= innerHeight,
        insideColumn: c ? r!.left >= c.left - 1 && r!.right <= c.right + 1 : null } : null,
      overflowingInPanel: over, outsidePanel: outside.slice(0, 5),
      // the legend under the board (CK1, CK2): inside the window (checker round 5: it sat at about y 708 of 720)
      legend: (() => { const l = [...document.querySelectorAll<HTMLElement>('[data-testid="card-legend"]')].find((e) => e.getBoundingClientRect().width > 0); if (!l) return null; const b = l.getBoundingClientRect(); return { y: Math.round(b.top), bottom: Math.round(b.bottom), insideViewport: b.top >= 0 && b.bottom <= innerHeight && b.left >= 0 && b.right <= innerWidth } })(),
    }
  })
}

type State = 'base' | 'CK0a' | 'CK0b' | 'CK0c' | 'CK1' | 'CK2'
async function reach(page: Page, screen: 'review' | 'analysis', st: State) {
  await open(page, screen)
  if (st === 'base') return
  if (st === 'CK2') {
    await move(page, 'f8b4')
    await page.keyboard.press('l')
    await page.getByTestId('check-card').waitFor()
    await page.getByRole('button', { name: 'Not sure' }).click()
    await page.getByTestId('check-result').waitFor({ timeout: 8000 })
    await page.waitForTimeout(300)
    return
  }
  await move(page, 'g3g2')
  if (st === 'CK0a') return
  await move(page, 'f3h4')
  await page.getByTestId('check-ask').waitFor({ timeout: 8000 })
  if (st === 'CK0b') return
  await page.getByRole('button', { name: /Check it/ }).click()
  await page.getByTestId('check-card').waitFor()
  await page.getByTestId('check-typed').fill('gxf1=Q')
  await page.getByTestId('check-typed').press('Enter')
  await page.waitForTimeout(300)
  // CK0c as the board draws it: the line's third move played in the card, their move next ("Let them answer")
  if (st === 'CK0c') return
  await page.getByRole('button', { name: 'Win material' }).click()
  await page.getByTestId('check-result').waitFor({ timeout: 8000 })
  await page.waitForTimeout(300)
}

const lines: string[] = [`# CHECK-1 B6 shots, ${new Date().toISOString()}`]
const STATES: State[] = ['base', 'CK0a', 'CK0b', 'CK0c', 'CK1', 'CK2']
for (const [bname, bt] of [['chromium', chromium], ['webkit', webkit]] as const) {
  const browser = await bt.launch({ headless: true })
  for (const [w, h] of [[1440, 940], [1280, 720]]) {
    for (const screen of ['review', 'analysis'] as const) {
      for (const st of STATES) {
        const page = await browser.newPage({ viewport: { width: w, height: h }, deviceScaleFactor: 1 })
        try {
          await reach(page, screen, st)
          const f = resolve(out, `${bname}-${w}x${h}-${screen}-${st}.png`)
          await page.screenshot({ path: f })
          lines.push(`${bname} ${w}x${h} ${screen} ${st}: ${JSON.stringify(await dom(page))}`)
        } catch (e) {
          lines.push(`${bname} ${w}x${h} ${screen} ${st}: FAILED ${e instanceof Error ? e.message.split('\n')[0] : e}`)
        }
        await page.close()
      }
      const page = await browser.newPage({ viewport: { width: w, height: h } })
      const a = resolve(out, `${bname}-${w}x${h}-${screen}-base.png`), b = resolve(out, `${bname}-${w}x${h}-${screen}-CK0a.png`)
      try {
        lines.push(`${bname} ${w}x${h} ${screen} pixel diff base vs CK0a: ${JSON.stringify(await pixelDiff(page, readFileSync(a).toString('base64'), readFileSync(b).toString('base64')))}`)
      } catch (e) {
        lines.push(`${bname} ${w}x${h} ${screen} pixel diff: FAILED ${e}`)
      }
      await page.close()
    }
  }
  await browser.close()
}
await server.close()
// the summary: shots taken, and those whose DOM checks failed (a FAILED shot, a box outside the panel or the window, a
// panel overflowing or outside its column, the legend outside the window). The header line is not a shot (B checker round 6)
const shotLines = lines.filter((l) => !l.includes('pixel diff') && !l.startsWith('#'))
const bad = shotLines.filter((l) => {
  if (l.includes(': FAILED')) return true
  const j = l.slice(l.indexOf(': {') + 2)
  try {
    const d = JSON.parse(j) as { overflowX?: number; overflowY?: number; panel?: { insideViewport?: boolean; insideColumn?: boolean } | null; overflowingInPanel?: unknown[]; outsidePanel?: unknown[]; legend?: { insideViewport?: boolean } | null }
    return !!(d.overflowX || d.overflowY || (d.panel && (!d.panel.insideViewport || !d.panel.insideColumn)) || d.overflowingInPanel?.length || d.outsidePanel?.length || (d.legend && !d.legend.insideViewport))
  } catch {
    return false
  }
})
lines.push(`${bad.length} FAILED of ${shotLines.length} shots`)
console.log(lines.join('\n'))
