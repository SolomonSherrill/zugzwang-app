/**
 * CHECK-1 D1: Analysis's labels after a pause, reproduced with the real App over the REAL sidecar (harness/real.html, the
 * bridge of openProfile.ts): sidecar/main.py on a COPY of a backup (never the live database), Stockfish 18, headless
 * Chromium at 1440 x 940, never a window. Analyse a position from the start; moves clicked on the board with pauses
 * between them (past the app's 30 s idle mark too: the webview's idle check runs as in the app); per move, when its
 * `label_line` was sent and when its label arrived (a `move_labels` event naming the move), and how many moves in the
 * move list show a label.
 *
 *   cd desktop && node harness/d1Labels.ts <copy.db> [pauses, e.g. 2,2,40,2,40] [out file]
 */
import { spawn, type ChildProcess } from 'node:child_process'
import { copyFileSync, mkdtempSync, mkdirSync, writeFileSync } from 'node:fs'
import { tmpdir, loadavg } from 'node:os'
import { resolve, dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { build, preview } from 'vite'
import { chromium, type Page } from 'playwright'

const here = dirname(fileURLToPath(import.meta.url))
const root = resolve(here, '..', '..')
const main = root.includes('/.work/') ? root.slice(0, root.indexOf('/.work/')) : root
const [db, pausesArg = '2,2,2,2,40,2,2,40,2,2,40,2,2,90,2,2', outFile, scriptArg] = process.argv.slice(2)
if (!db) throw new Error('usage: node harness/d1Labels.ts <copy.db> [pauses] [out]')
if (resolve(db) === resolve(process.env.HOME ?? '', '.zugzwang', 'zugzwang.db')) throw new Error('refusing the live database')
const pauses = pausesArg.split(',').map(Number)
const PY = resolve(main, '.venv', 'bin', 'python')
// the Fried Liver: sacrifices, so brilliant's depth-22 checks are asked
const MOVES = ['e2e4', 'e7e5', 'g1f3', 'b8c6', 'f1c4', 'g8f6', 'f3g5', 'd7d5', 'e4d5', 'f6d5', 'g5f7', 'e8f7', 'd1f3', 'f7e6',
  'b1c3', 'c6b4', 'f3e4', 'c7c6', 'a2a3', 'b4a6', 'd2d4', 'a6c7']

const outDir = resolve(main, '.work', 'check1', 'd1build')
await build({ configFile: resolve(here, '..', 'vite.harness.config.ts'), logLevel: 'warn',
  build: { outDir, emptyOutDir: true, rollupOptions: { input: resolve(here, 'real.html') } } })
const server = await preview({ configFile: resolve(here, '..', 'vite.harness.config.ts'), logLevel: 'warn', build: { outDir }, preview: { port: 5262, strictPort: false, host: '127.0.0.1' } })
const base = server.resolvedUrls!.local[0]
const browser = await chromium.launch()

const t0 = Date.now()
const now = () => (Date.now() - t0) / 1000
const lines: string[] = []
const say = (s: string) => { lines.push(s); console.log(s) }
/** what the sidecar was asked and said: label_line keys, move_labels events, trainer_background, analysis_live */
const sent: { at: number; method: string; params: Record<string, unknown> }[] = []
const evs: { at: number; event: string; data: Record<string, unknown> }[] = []

const dir = mkdtempSync(join(tmpdir(), 'check1-d1-'))
const dbCopy = join(dir, 'copy.db')
copyFileSync(db, dbCopy)
mkdirSync(join(dir, 'data'))
let child = null as ChildProcess | null
const page: Page = await browser.newPage({ viewport: { width: 1440, height: 940 } })
let buf = ''
await page.exposeFunction('__realSpawn', async () => {
  child = spawn(PY, [resolve(root, 'sidecar', 'main.py')], {
    cwd: root, env: { ...process.env, ZUGZWANG_DB: dbCopy, ZUGZWANG_DATA_DIR: join(dir, 'data'), HOME: dir },
    stdio: ['pipe', 'pipe', 'ignore'],
  })
  child.stdout!.setEncoding('utf8')
  child.stdout!.on('data', (c: string) => {
    buf += c
    let i
    while ((i = buf.indexOf('\n')) >= 0) {
      const l = buf.slice(0, i)
      buf = buf.slice(i + 1)
      try {
        const m = JSON.parse(l) as { event?: string; data?: Record<string, unknown> }
        if (m.event) evs.push({ at: now(), event: m.event, data: m.data ?? {} })
      } catch { /* not JSON */ }
    }
    void page.evaluate((x) => (window as unknown as { __realOnLine: (s: string) => void }).__realOnLine(x), c).catch(() => {})
  })
})
await page.exposeFunction('__realWrite', async (line: string) => {
  try {
    const m = JSON.parse(line) as { method: string; params: Record<string, unknown> }
    sent.push({ at: now(), method: m.method, params: m.params ?? {} })
  } catch { /* */ }
  child?.stdin!.write(line)
})
await page.exposeFunction('__realKill', async () => { child?.kill() })
const src = process.env.D1_EXPLORER_SOURCE
if (src) await page.addInitScript((p) => localStorage.setItem('zugzwang.prefs', JSON.stringify(p)), { explorerSource: src })
await page.goto(base + 'real.html?screen=analysis')
await page.locator('cg-board:visible').first().waitFor({ timeout: 60_000 })
await page.waitForTimeout(3000)
say(`CHECK-1 D1, ${new Date().toISOString()}; load ${loadavg().map((x) => x.toFixed(2)).join(' ')}; pauses ${pauses.join(',')}`)

async function click(uci: string) {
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
  await page.waitForTimeout(60)
  await page.mouse.click(b.x, b.y)
}

const labelled = () => page.evaluate(() => document.querySelectorAll('[role="grid"][aria-label="Moves"] .cell .mq[data-cls]').length)
/** the explorer panel's rows, their best-move icons and their evals (the live lines', ANALYSIS-2 B6), and the engine lines */
const explorerNow = () => page.evaluate(() => {
  const ex = document.querySelector('[data-testid="analysis-explorer"]')
  const eng = document.querySelector('[data-testid="analysis-engine"]')
  return `explorer rows ${ex?.querySelectorAll('button.row').length ?? 'none'}, best ${ex?.querySelectorAll('[data-best]').length ?? 0}, evals ${ex?.querySelectorAll('.ev').length ?? 0}; engine "${(eng?.querySelector('.dt') as HTMLElement | null)?.innerText ?? ''}" lines ${eng?.querySelectorAll('button.line').length ?? 0}`
})
/** a script instead of the main line: m:<uci> a move, w:<s> a pause, k:<key> a key press (stepping back makes variations) */
if (scriptArg) {
  let n = 0
  for (const step of scriptArg.split(',')) {
    const [k, v] = step.split(':')
    if (k === 'w') { await new Promise((r) => setTimeout(r, Number(v) * 1000)); say(`  (waited ${v} s) ${await explorerNow()}`); continue }
    if (k === 'd') {
      const d = await page.evaluate(() => {
        const ex = document.querySelector('[data-testid="analysis-explorer"]')
        const eng = document.querySelector('[data-testid="analysis-engine"]')
        const rows = [...(ex?.querySelectorAll('button.row') ?? [])].map((r) => `${(r.querySelector('.mv') as HTMLElement)?.innerText}${r.querySelector('[data-best]') ? '(best)' : ''}${r.querySelector('.ev') ? '[' + (r.querySelector('.ev') as HTMLElement).innerText + ']' : ''}`)
        const lines = [...(eng?.querySelectorAll('button.line') ?? [])].map((l) => (l as HTMLElement).innerText.replace(/\s+/g, ' ').slice(0, 60))
        return `depth "${(eng?.querySelector('.dt') as HTMLElement | null)?.innerText}"; explorer: ${rows.join(' ')}; engine: ${lines.join(' | ')}`
      })
      say(`  dump: ${d}`)
      continue
    }
    if (k === 'k') { await page.keyboard.press(v); await page.waitForTimeout(300); continue }
    n++
    const before = now()
    await click(v)
    let got: number | null = null
    let key = ''
    while (now() - before < 60) {
      const req = [...sent].reverse().find((r) => r.method === 'label_line' && r.at >= before && (r.params.moves as string[]).at(-1) === v)
      if (req) {
        key = String(req.params.key)
        const idx = (req.params.moves as string[]).length - 1
        const ev = evs.find((e) => e.event === 'move_labels' && e.at >= req.at && e.data.key === key && (e.data.labels as { index: number }[]).some((l) => l.index === idx))
        if (ev) { got = ev.at - before; break }
      }
      await new Promise((r) => setTimeout(r, 100))
    }
    const tb = sent.filter((r) => r.method === 'trainer_background' && r.at >= before - 100).map((r) => `idle=${r.params.idle}@${r.at.toFixed(1)}`)
    // the live lines for the new position (what the engine lines and the explorer rows' glyphs read): asked? answered?
    await new Promise((r) => setTimeout(r, 3000))
    const liveAsk = sent.filter((r) => r.method === 'analysis_live' && r.at >= before)
    const liveEv = evs.filter((e) => e.event === 'analysis_live' && e.at >= before && liveAsk.some((q) => q.params.fen === e.data.fen))
    const deepest = liveEv.reduce((m, e) => Math.max(m, Number(e.data.depth ?? 0)), 0)
    say(`step ${String(n).padStart(2)} ${v}: label_line ${key || 'NOT SENT'}; ${got === null ? 'NO LABEL within 60 s' : 'label after ' + got.toFixed(2) + ' s'}; labelled ${await labelled()}; analysis_live asked ${liveAsk.length}x, events ${liveEv.length} (depth ${deepest}) within 3 s; ${await explorerNow()}${tb.length ? '; trainer_background ' + tb.join(' ') : ''}`)
  }
  say(`load at the end ${loadavg().map((x) => x.toFixed(2)).join(' ')}`)
  if (outFile) writeFileSync(outFile, lines.join('\n') + '\n')
  child?.kill()
  await browser.close()
  await server.close()
  process.exit(0)
}
for (let i = 0; i < Math.min(MOVES.length, pauses.length + 1); i++) {
  if (i) {
    const p = pauses[i - 1]
    // no input during the pause: the webview's idle check runs as in the app
    await new Promise((r) => setTimeout(r, p * 1000))
  }
  const before = now()
  await click(MOVES[i])
  // the move's label: a move_labels event whose line has i+1 moves and labels index i
  let got: number | null = null
  let key = ''
  while (now() - before < 60) {
    const req = [...sent].reverse().find((r) => r.method === 'label_line' && r.at >= before && (r.params.moves as string[]).length === i + 1)
    if (req) {
      key = String(req.params.key)
      const ev = evs.find((e) => e.event === 'move_labels' && e.at >= req.at && e.data.key === key && (e.data.labels as { index: number }[]).some((l) => l.index === i))
      if (ev) { got = ev.at - before; break }
    }
    await new Promise((r) => setTimeout(r, 100))
  }
  const asked = sent.filter((r) => r.at >= before && r.method === 'label_line').length
  const tb = sent.filter((r) => r.method === 'trainer_background' && r.at >= before - (i ? pauses[i - 1] : 0) - 1).map((r) => `idle=${r.params.idle}@${r.at.toFixed(1)}`)
  say(`move ${String(i + 1).padStart(2)} ${MOVES[i]} after ${i ? pauses[i - 1] : 0}s: label_line sent ${asked}x${key ? ' (' + key + ')' : ''}; ${got === null ? 'NO LABEL within 60 s' : 'label after ' + got.toFixed(2) + ' s'}; labelled in the list ${await labelled()}${tb.length ? '; trainer_background ' + tb.join(' ') : ''}`)
}
say(`load at the end ${loadavg().map((x) => x.toFixed(2)).join(' ')}`)
if (outFile) writeFileSync(outFile, lines.join('\n') + '\n')
child?.kill()
await browser.close()
await server.close()
