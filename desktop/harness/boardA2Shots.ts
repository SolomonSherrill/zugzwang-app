/**
 * ANALYSIS-2 D: screenshots at 1440 x 940 (no mockups: built from the rulings), the DOM checks (harness/layoutCheck.ts) in
 * Chromium and WebKit, and pixel diffs against part B's shots of the same name (review/scratch/ui/analysis2/). Usage:
 *   cd desktop && node harness/boardA2Shots.ts <outDir>
 * Shots: analysis-elite (B's board with the best-move arrow, on by default), review-arrow (Review with the arrow turned on,
 * the stored best move), settings-review (Settings → Review: the two arrow switches).
 */
import { mkdirSync, writeFileSync } from 'node:fs'
import { resolve, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import { chromium, webkit, type Browser, type Page } from 'playwright'
import { Chess } from 'chess.js'
import { existsSync, readFileSync } from 'node:fs'
import { checkLayout, formatResult } from './layoutCheck.ts'
import { pixelDiff } from './pixels.ts'

const here = dirname(fileURLToPath(import.meta.url))
const out = resolve(process.argv[2] ?? resolve(here, '..', '..', 'review', 'scratch', 'ui', 'analysis2d'))
const previous = resolve(here, '..', '..', 'review', 'scratch', 'ui', 'analysis2')
const root = resolve(here, '..', '..')
const main = root.includes('/.work/') ? root.slice(0, root.indexOf('/.work/')) : root
mkdirSync(out, { recursive: true })

void main
const port = Number(process.env.ZUGZWANG_HARNESS_PORT ?? 5233)
const server = await createServer({ configFile: resolve(here, '..', 'vite.harness.config.ts'), server: { port, strictPort: true }, logLevel: 'silent' })
await server.listen()
const base = `http://localhost:${port}`

/** the mockup's board: 1.e4 e5 2.Nf3 Nc6 3.Bb5 a6 4.Ba4 Nf6 5.O-O Be7 6.Re1 b5, the variation 5.Kf1 with "?" and a comment */
function study() {
  const c = new Chess()
  const mv = []
  for (const s of 'e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7 Re1 b5'.split(' ')) {
    const m = c.move(s)
    mv.push({ uci: m.from + m.to + (m.promotion ?? ''), san: m.san, fen: c.fen() })
  }
  const v = new Chess(mv[7].fen)
  const k = v.move('Kf1')
  return {
    fen: 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1', main: mv, cur: 8, nextId: 2,
    nodes: [{ id: 'v1', parent: null, rootPly: 8, uci: k.from + k.to, san: k.san, fen: v.fen() }],
    notes: { nv1: { glyph: '?', comment: 'Gives up castling.' } },
  }
}

async function analysis(b: Browser, url: string, prefs: Record<string, unknown>, withStudy: boolean): Promise<Page> {
  const page = await b.newPage({ viewport: { width: 1440, height: 940 } })
  const st = withStudy ? study() : null
  await page.addInitScript(([p, s]) => {
    localStorage.setItem('zugzwang.prefs', JSON.stringify(p))
    if (s) localStorage.setItem('zugzwang.analysis.board', JSON.stringify(s))
  }, [prefs, st] as const)
  await page.goto(base + url)
  await page.locator('cg-board:visible').first().waitFor()
  if (withStudy && !url.includes('fen=')) {
    // step through the line (to the start, to the end, back to 4...Nf6) and onto the variation and back, so the live
    // engine has searched each position: a light label needs the positions before and after its move
    const press = async (k: string, n: number) => {
      for (let i = 0; i < n; i++) {
        await page.keyboard.press(k)
        await page.waitForTimeout(160)
      }
    }
    await press('ArrowLeft', 8)
    await press('ArrowRight', 12)
    await press('ArrowLeft', 4)
    await page.locator('.vmove').first().click()
    await page.waitForTimeout(250)
    await page.keyboard.press('Escape')
    await page.waitForTimeout(250)
    await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur())
  }
  // the labels (the fake answers in 250 ms steps) and the live lines
  await page.waitForTimeout(1500)
  return page
}

type Shot = { name: string; open: (b: Browser) => Promise<Page>; then?: (p: Page) => Promise<void> }
async function reviewArrow(b: Browser): Promise<Page> {
  const page = await b.newPage({ viewport: { width: 1440, height: 940 } })
  await page.addInitScript(() => localStorage.setItem('zugzwang.prefs', JSON.stringify({ bestArrowReview: true })))
  await page.goto(base + '/?screen=review&game=main&ply=20')
  await page.locator('cg-board:visible').first().waitFor()
  await page.getByRole('tab', { name: 'Moves' }).click()
  await page.locator('svg.marks g.arrow[data-color="green"]').first().waitFor({ timeout: 5000 })
  await page.waitForTimeout(600)
  return page
}
async function settings(b: Browser): Promise<Page> {
  const page = await b.newPage({ viewport: { width: 1440, height: 940 } })
  await page.goto(base + '/?screen=settings')
  await page.locator('[data-testid="settings-best-arrow"]').scrollIntoViewIfNeeded()
  await page.waitForTimeout(600)
  return page
}
const SHOTS: Shot[] = [
  { name: 'analysis-elite', open: (b) => analysis(b, '/?screen=analysis', { explorerSource: 'elite' }, true) },
  { name: 'review-arrow', open: reviewArrow },
  { name: 'settings-review', open: settings },
]

const report: string[] = ['# ANALYSIS-2 D: DOM checks at 1440 x 940 (harness/layoutCheck.ts), ' + new Date().toISOString().slice(0, 10)]
const diffs: string[] = ['# ANALYSIS-2 D: pixel diffs against review/scratch/ui/analysis2/ (part B) (share of pixels changed, any channel > 32 of 255; the largest regions WxH@x,y)']
for (const [bname, bt] of [['chromium', chromium], ['webkit', webkit]] as const) {
  const b = await bt.launch({ headless: true })
  for (const s of SHOTS) {
    const page = await s.open(b)
    if (s.then) await s.then(page)
    await page.mouse.move(1, 1)
    await page.waitForTimeout(300)
    report.push(formatResult(`${s.name} [${bname}]`, await checkLayout(page)))
    if (bname === 'chromium') await page.screenshot({ path: resolve(out, s.name + '.png') })
    await page.close()
  }
  if (bname === 'chromium') {
    const page = await b.newPage()
    await page.setContent('<body></body>')
    for (const s of SHOTS) {
      const old = resolve(previous, s.name + '.png')
      if (!existsSync(old)) {
        diffs.push(`${s.name}: new (no part B shot of that name)`)
        continue
      }
      const d = await pixelDiff(page, readFileSync(old).toString('base64'), readFileSync(resolve(out, s.name + '.png')).toString('base64'))
      diffs.push(`${s.name}: ${(d.share * 100).toFixed(2)} % changed, ${d.nRegions} regions; largest ${d.regions.slice(0, 4).map((r) => `${r.w}x${r.h}@${r.x},${r.y}`).join(' ')}`)
    }
    await page.close()
  }
  await b.close()
}
writeFileSync(resolve(out, 'layout_check.out'), report.join('\n') + '\n')
writeFileSync(resolve(out, 'pixel_diff.out'), diffs.join('\n') + '\n')
await server.close()
console.log(report.join('\n'))
console.log(diffs.join('\n'))
