/**
 * ANALYSIS-1 E: screenshots at 1440 x 940 for the owner's review and visual-check (the skill's section 4), each beside its
 * mockup rendered at the same size, and the DOM checks (harness/layoutCheck.ts: overflow, the board, overlaps, controls out
 * of reach, clipped text) in Chromium and WebKit. No builder reads the images. Usage:
 *   cd desktop && node harness/analysis1Shots.ts <outDir>
 * Shots: analysis-elite (A1Explore: the main line of the mockup with the variation 5. Kf1 and its annotation, the board at
 * 4...Nf6, Elite), review-explorer (A1ReviewExplorer: the main game at move 8, Explorer, Your games), and three without a
 * mockup: analysis-level (Your level), analysis-download (no file downloaded), analysis-annotate (the annotation popover).
 */
import { mkdirSync, writeFileSync } from 'node:fs'
import { resolve, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import { chromium, webkit, type Browser, type Page } from 'playwright'
import { Chess } from 'chess.js'
import { checkLayout, formatResult } from './layoutCheck.ts'

const here = dirname(fileURLToPath(import.meta.url))
const out = resolve(process.argv[2] ?? resolve(here, '..', '..', 'review', 'scratch', 'ui', 'analysis1'))
const root = resolve(here, '..', '..')
const main = root.includes('/.work/') ? root.slice(0, root.indexOf('/.work/')) : root
const mockups = process.env.ZUGZWANG_MOCKUPS ?? resolve(main, '.work', 'design', 'mockups', 'analysis1')
mkdirSync(out, { recursive: true })

const port = Number(process.env.ZUGZWANG_HARNESS_PORT ?? 5231)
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
  if (withStudy) {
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
  await page.waitForTimeout(600)
  return page
}
async function review(b: Browser): Promise<Page> {
  const page = await b.newPage({ viewport: { width: 1440, height: 940 } })
  await page.addInitScript(() => localStorage.setItem('zugzwang.prefs', JSON.stringify({ reviewPanel: 'explorer', explorerSource: 'games' })))
  await page.goto(base + '/?screen=review&game=main&ply=8')
  await page.locator('cg-board:visible').first().waitFor()
  await page.getByRole('tab', { name: 'Moves' }).click()
  await page.locator('[data-testid="review-explorer"] button.row').first().waitFor()
  await page.waitForTimeout(600)
  return page
}

type Shot = { name: string; mockup?: string; open: (b: Browser) => Promise<Page>; then?: (p: Page) => Promise<void> }
const SHOTS: Shot[] = [
  { name: 'analysis-elite', mockup: 'A1Explore', open: (b) => analysis(b, '/?screen=analysis', { explorerSource: 'elite' }, true) },
  { name: 'review-explorer', mockup: 'A1ReviewExplorer', open: review },
  { name: 'analysis-level', open: (b) => analysis(b, '/?screen=analysis', { explorerSource: 'level' }, true) },
  { name: 'analysis-download', open: (b) => analysis(b, '/?screen=analysis&state=explorer-missing', { explorerSource: 'level' }, false) },
  {
    name: 'analysis-annotate', open: (b) => analysis(b, '/?screen=analysis', { explorerSource: 'elite' }, true),
    then: async (p) => {
      await p.locator('[role="grid"][aria-label="Moves"] .cell[data-ply="7"]').click({ button: 'right' })
      await p.getByRole('dialog', { name: /Annotate/ }).waitFor()
      await p.waitForTimeout(300)
    },
  },
]

const report: string[] = ['# ANALYSIS-1 E: DOM checks at 1440 x 940 (harness/layoutCheck.ts), ' + new Date().toISOString().slice(0, 10)]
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
    for (const s of SHOTS) {
      if (!s.mockup) continue
      const page = await b.newPage({ viewport: { width: 1440, height: 940 } })
      await page.goto('file://' + resolve(mockups, s.mockup + '.html'))
      await page.waitForTimeout(1500)
      await page.screenshot({ path: resolve(out, 'mockup-' + s.mockup + '.png'), clip: { x: 0, y: 0, width: 1440, height: 940 } })
      await page.close()
    }
  }
  await b.close()
}
writeFileSync(resolve(out, 'layout_check.out'), report.join('\n') + '\n')
await server.close()
console.log(report.join('\n'))
