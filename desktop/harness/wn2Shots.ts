/**
 * WHY-NOW-2 E: Review's card with "why it works now", in the real App over the REAL sidecar (harness/real.html): sidecar/main.py on a
 * COPY of a backup copy (ZUGZWANG_DB; HOME and ZUGZWANG_DATA_DIR a temp folder), with the real Stockfish for the test's searches (the
 * sidecar's own "Why-now engine": one process, one thread, 16 MB), run under nice 5, one sidecar at a time, its process ID appended to
 * <pids file>; headless Chromium (or WebKit with ZUGZWANG_HARNESS_BROWSER=webkit) at 1440 x 940, never a window. For each case: Review
 * on the game at his move, the Moves tab, waiting for the card's source to become "why_now"; for a missed chance (mode "line") the
 * card's button pressed, so the board is on the missed move. DOM checks: the card's box (anything outside it, horizontal overflow),
 * the board's marks (arrows by colour, short tips, squares by class), the legend's lines, the card's grey line; and a screenshot.
 *
 *   cd desktop && node harness/wn2Shots.ts <copy.db> <stockfish> <out dir> <pids file> <name>:<db game id>:<ply>:<own|line> ...
 */
import { spawn, type ChildProcess } from 'node:child_process'
import { appendFileSync, copyFileSync, mkdtempSync, mkdirSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { resolve, dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { build, preview } from 'vite'
import type { Page } from 'playwright'
import { harnessBrowser } from './browser.ts'

const here = dirname(fileURLToPath(import.meta.url))
const root = resolve(here, '..', '..')
const main = root.includes('/.work/') ? root.slice(0, root.indexOf('/.work/')) : root
const [db, stockfish, outDir, pids, ...caseArgs] = process.argv.slice(2)
if (!db || !stockfish || !outDir || !pids || !caseArgs.length) throw new Error('usage: node harness/wn2Shots.ts <copy.db> <stockfish> <out dir> <pids file> <name>:<game>:<ply>:<own|line> ...')
if (resolve(db).includes('/.zugzwang/')) throw new Error('refusing a file in the real data folder: give a copy')
const PY = resolve(main, '.venv', 'bin', 'python')
const engine = (process.env.ZUGZWANG_HARNESS_BROWSER ?? 'chromium') as string
mkdirSync(outDir, { recursive: true })

const built = resolve(main, '.work', 'whynow2', 'shotsbuild')
await build({ configFile: resolve(here, '..', 'vite.harness.config.ts'), logLevel: 'warn',
  build: { outDir: built, emptyOutDir: true, rollupOptions: { input: resolve(here, 'real.html') } } })
const server = await preview({ configFile: resolve(here, '..', 'vite.harness.config.ts'), logLevel: 'warn', build: { outDir: built }, preview: { port: 5273, strictPort: false, host: '127.0.0.1' } })
const base = server.resolvedUrls!.local[0]
const browser = await harnessBrowser.launch()
const out: string[] = []
const say = (s: string) => { out.push(s); console.log(s) }

async function open(url: string): Promise<{ page: Page; stop: () => void }> {
  const dir = mkdtempSync(join(tmpdir(), 'wn2-shots-'))
  const copy = join(dir, 'copy.db')
  copyFileSync(db, copy)
  let child = null as ChildProcess | null
  const page = await browser.newPage({ viewport: { width: 1440, height: 940 } })
  await page.exposeFunction('__realSpawn', async () => {
    child = spawn('nice', ['-n', '5', PY, resolve(root, 'sidecar', 'main.py')], {
      cwd: root, env: { ...process.env, ZUGZWANG_DB: copy, ZUGZWANG_DATA_DIR: dir, HOME: dir, ZUGZWANG_STOCKFISH: stockfish },
      stdio: ['pipe', 'pipe', 'ignore'],
    })
    appendFileSync(pids, `${child.pid} wn2Shots sidecar (nice 5) ${new Date().toISOString()}\n`)
    child.stdout!.setEncoding('utf8')
    child.stdout!.on('data', (c: string) => {
      void page.evaluate((x) => (window as unknown as { __realOnLine: (s: string) => void }).__realOnLine(x), c).catch(() => {})
    })
  })
  await page.exposeFunction('__realWrite', async (line: string) => { child?.stdin!.write(line) })
  await page.exposeFunction('__realKill', async () => { child?.kill() })
  await page.goto(base + url)
  return { page, stop: () => child?.kill() }
}

async function checks(page: Page) {
  return page.evaluate(() => {
    const box = document.querySelector('[data-testid="move-card"]') as HTMLElement | null
    if (!box) return { found: false }
    const r = box.getBoundingClientRect()
    const outside: string[] = []
    for (const el of box.querySelectorAll('*')) {
      const b = (el as HTMLElement).getBoundingClientRect()
      if (b.width === 0 && b.height === 0) continue
      if (b.left < r.left - 0.5 || b.right > r.right + 0.5 || b.top < r.top - 0.5 || (b.bottom > r.bottom + 0.5 && box.scrollHeight <= box.clientHeight))
        outside.push(`${el.tagName.toLowerCase()}.${(el as HTMLElement).className}`)
    }
    const xOverflow = [...box.querySelectorAll('*')].filter((e) => (e as HTMLElement).scrollWidth > (e as HTMLElement).clientWidth + 1 && getComputedStyle(e).overflowX !== 'visible').length
    const arrows = [...document.querySelectorAll('[data-testid="board-marks"] g.arrow')].map((g) => {
      const e = g as SVGGElement
      return `${e.dataset.color}${e.dataset.dashed ? ' dashed' : ''} ${e.dataset.from}-${e.dataset.to}`
    })
    const squares: string[] = []
    for (const c of ['red', 'yellow', 'blue', 'green', 'grey', 'purple'])
      for (const s of document.querySelectorAll(`cg-board square.mk-${c}`)) {
        const st = (s as HTMLElement).style.transform || ''
        squares.push(`${c} ${st}`)
      }
    const doubled = new Map<string, number>()
    for (const s of squares) { const k = s.split(' ').slice(1).join(' '); doubled.set(k, (doubled.get(k) ?? 0) + 1) }
    return {
      found: true, source: box.dataset.source, box: [Math.round(r.left), Math.round(r.top), Math.round(r.right), Math.round(r.bottom)],
      outside, xOverflow,
      sentence: (box.querySelector('[data-testid="card-sentence"]') as HTMLElement | null)?.innerText ?? null,
      grey: (box.querySelector('[data-testid="card-grey"]') as HTMLElement | null)?.innerText ?? null,
      effects: (box.querySelector('[data-testid="card-effects"]') as HTMLElement | null)?.innerText ?? null,
      whyButton: !!box.querySelector('[data-testid="card-why-toggle"]'),
      arrows, squares: squares.length, squaresColoured: squares.map((s) => s.split(' ')[0]),
      squaresTwice: [...doubled.values()].filter((n) => n > 1).length,
      // SHIP-1 Z3: the move's own squares in its label colour (the board's lq-<label> class), with the marks shown
      tinted: [...document.querySelectorAll('cg-board square.lq')].map((e) => (e as HTMLElement).className),
      legend: [...document.querySelectorAll('[data-testid="card-legend"] .lg')].map((e) => (e as HTMLElement).innerText),
    }
  })
}

for (const arg of caseArgs) {
  const [name, game, plyS, mode] = arg.split(':')
  const t0 = Date.now()
  const { page, stop } = await open(`real.html?screen=review&game=${game}&ply=${plyS}`)
  try {
    await page.locator('cg-board:visible').first().waitFor({ timeout: 120_000 })
    await page.getByRole('tab', { name: 'Moves' }).click()
    const ok = await page.locator('[data-testid="move-card"][data-source="why_now"]').first().waitFor({ timeout: 180_000 }).then(() => true, () => false)
    const waited = Math.round((Date.now() - t0) / 100) / 10
    if (mode === 'line' && ok) {
      await page.locator('[data-testid="card-show"]').first().click()
      await page.waitForTimeout(1200)
    }
    await page.waitForTimeout(800)
    const c = await checks(page)
    const file = join(outDir, `${name}-${engine}.png`)
    await page.screenshot({ path: file })
    say(`${name} (${mode}, ${engine}): why_now ${ok ? 'arrived' : 'DID NOT ARRIVE'} after ${waited} s from the page's open; ${JSON.stringify(c)}; ${file}`)
  } finally {
    stop()
    await page.close()
  }
}
writeFileSync(join(outDir, `shots-${engine}.out`), out.join('\n') + '\n')
await browser.close()
await server.close()
