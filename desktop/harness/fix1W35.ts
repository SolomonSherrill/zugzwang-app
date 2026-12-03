/**
 * FIX-1 F3 (W35): whether a rated puzzle's attempt can go unsaved when the user moves on quickly, checked on the REAL
 * sidecar (sidecar/main.py), not the fake one. A fresh temp folder (HOME, ZUGZWANG_DATA_DIR and ZUGZWANG_DB all in it;
 * no backup copy, no owner data) holds a new database with two constructed puzzles (made-up ids, mates in one). The page is harness/real.html (the real App). A rated session starts, the first puzzle is solved on the
 * board, and Enter is pressed as soon as it shows as solved while the sidecar's answer to rate_puzzle is held back
 * HOLD_MS (a sidecar busy with a sync or an analysis answers late); then the next puzzle is solved the same way, and the
 * attempts the database holds are read. Each attempt must be its own puzzle's, saved once.
 *
 *   cd desktop && node harness/fix1W35.ts [OUT]       (OUT: review/scratch/fix1/f_w35.out)
 */
import { spawn, spawnSync, type ChildProcess } from 'node:child_process'
import { mkdtempSync, mkdirSync, writeFileSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { resolve, dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { build, preview } from 'vite'
import { chromium, type Page } from 'playwright'

const here = dirname(fileURLToPath(import.meta.url))
const root = resolve(here, '..', '..')
const main = root.includes('/.work/') ? root.slice(0, root.indexOf('/.work/')) : root
const PY = resolve(main, '.venv', 'bin', 'python')
const OUT = process.argv[2] ?? resolve(root, 'review', 'scratch', 'fix1', 'f_w35.out')
const HOLD_MS = Number(process.env.W35_HOLD_MS ?? 1500)
const lines: string[] = []
const say = (s: string) => { lines.push(s); console.log(s) }

const dir = mkdtempSync(join(tmpdir(), 'fix1-w35-'))
const data = join(dir, 'data')
mkdirSync(data)
const db = join(data, 'zugzwang.db')
// two constructed puzzles near the starting rating (made-up ids): a mate in one for each side after the setup move
const csv = join(dir, 'puzzles.csv')
writeFileSync(csv, [
  'PuzzleId,FEN,Moves,Rating,RatingDeviation,Popularity,NbPlays,Themes,GameUrl,OpeningTags',
  'zW001,r1bqkbnr/pppp1ppp/2n5/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR b KQkq - 3 3,g8f6 h5f7,800,80,95,1000,mate mateIn1 short,,',
  'zW002,rnbqkbnr/pppp1ppp/8/4p3/8/5P2/PPPPP1PP/RNBQKBNR w KQkq - 0 2,g2g4 d8h4,810,80,95,1000,mate mateIn1 short,,',
].join('\n') + '\n')
const env = { ...process.env, ZUGZWANG_DB: db, ZUGZWANG_DATA_DIR: data, HOME: dir }
const prep = spawnSync(PY, ['-c', `
import sys; sys.path.insert(0, "${root}")
from pathlib import Path
from zugzwang.core.database import Database
from zugzwang.core.puzzle_core import import_puzzles_file
db = Path("${db}")
Database(db).close()
ev = list(import_puzzles_file(Path("${csv}"), db))
print(ev[-1][0])
`], { env, encoding: 'utf8' })
if (prep.status !== 0 || !prep.stdout.includes('done')) throw new Error('puzzles not imported: ' + prep.stdout + prep.stderr)

const outDir = join(dir, 'build')
await build({ configFile: resolve(here, '..', 'vite.harness.config.ts'), logLevel: 'warn',
  build: { outDir, emptyOutDir: true, rollupOptions: { input: resolve(here, 'real.html') } } })
const server = await preview({ configFile: resolve(here, '..', 'vite.harness.config.ts'), logLevel: 'warn', build: { outDir },
  preview: { port: Number(process.env.ZUGZWANG_HARNESS_PORT ?? 5261), strictPort: false, host: '127.0.0.1' } })
const base = server.resolvedUrls!.local[0]
const browser = await chromium.launch()
let child: ChildProcess | null = null
const sent: { method: string; params: unknown }[] = []
const page: Page = await browser.newPage({ viewport: { width: 1440, height: 940 } })
await page.exposeFunction('__realSpawn', async () => {
  child = spawn(PY, [resolve(root, 'sidecar', 'main.py')], { cwd: root, env, stdio: ['pipe', 'pipe', 'ignore'] })
  child.stdout!.setEncoding('utf8')
  child.stdout!.on('data', (c: string) => void page.evaluate((x) => (window as unknown as { __realOnLine: (s: string) => void }).__realOnLine(x), c).catch(() => {}))
})
await page.exposeFunction('__realWrite', async (line: string) => {
  const m = JSON.parse(line) as { method: string; params: unknown }
  if (m.method === 'rate_puzzle' || m.method === 'save_puzzle_attempt') sent.push({ method: m.method, params: m.params })
  // the sidecar answers rate_puzzle late (busy): the request reaches it HOLD_MS after it was sent
  if (m.method === 'rate_puzzle') setTimeout(() => child?.stdin!.write(line), HOLD_MS)
  else child?.stdin!.write(line)
})
await page.exposeFunction('__realKill', async () => { child?.kill() })
await page.goto(base + 'real.html?screen=puzzles')

async function squareAt(sq: string): Promise<{ x: number; y: number }> {
  const box = (await page.locator('.session cg-board').boundingBox())!
  const white = await page.locator('.session .cg-wrap.orientation-white').count()
  const f = sq.charCodeAt(0) - 97, r = Number(sq[1]) - 1
  const s = box.width / 8
  const col = white ? f : 7 - f, row = white ? 7 - r : r
  return { x: box.x + (col + 0.5) * s, y: box.y + (row + 0.5) * s }
}
async function play(uci: string) {
  for (const sq of [uci.slice(0, 2), uci.slice(2, 4)]) {
    const p = await squareAt(sq)
    await page.mouse.click(p.x, p.y)
    await page.waitForTimeout(80)
  }
}
async function dump(): Promise<string> {
  return page.evaluate(() => {
    const wrap = document.querySelector('.session .cg-wrap')
    const pieces = [...document.querySelectorAll('.session cg-board piece')].map((p) => p.className + '@' + (p as HTMLElement).style.transform)
    return JSON.stringify({ state: document.querySelector('.session')?.getAttribute('data-state'), wrap: wrap?.className, pieces,
      text: (document.querySelector('.session') as HTMLElement | null)?.innerText.slice(0, 600) })
  })
}

say(`# FIX-1 F3 (W35), the real sidecar, ${new Date().toISOString().slice(0, 10)}; rate_puzzle held ${HOLD_MS} ms; two constructed puzzles (made-up ids)`)
await page.getByRole('button', { name: 'Start rated' }).waitFor({ timeout: 60_000 })
await page.getByRole('button', { name: 'Start rated' }).click()
for (let i = 0; i < 2; i++) {
  try {
    await page.locator('.session[data-state="awaiting"]').waitFor({ timeout: 30_000 })
  } catch (e) {
    console.log(await dump())
    throw e
  }
  // the two puzzles: as White Qxf7#, as Black Qh4#
  const white = await page.locator('.session .cg-wrap.orientation-white').count()
  await play(white ? 'h5f7' : 'd8h4')
  try {
    await page.locator('.session[data-state="complete"]').waitFor({ timeout: 10_000 })
  } catch (e) {
    console.log(await dump())
    throw e
  }
  if (i === 0) {
    await page.keyboard.press('Enter')                  // on at once, while rate_puzzle's answer is still on its way
    say('puzzle 1 solved; Enter pressed at once')
  } else {
    say('puzzle 2 solved; waited')
  }
}
await page.waitForTimeout(HOLD_MS + 2500)
for (const s of sent) say(`  sent ${s.method} ${JSON.stringify(s.params)}`)
await browser.close()
await server.close()
;(child as ChildProcess | null)?.kill()
await new Promise((r) => setTimeout(r, 500))
const rows = spawnSync(PY, ['-c', `
import sqlite3
c = sqlite3.connect("${db}")
for r in c.execute("SELECT puzzle_id, solved, failed, rating_before, rating_after FROM puzzle_attempts ORDER BY id"): print(*r)
`], { encoding: 'utf8' })
say('puzzle_attempts (puzzle_id solved failed rating_before rating_after):')
for (const l of rows.stdout.trim().split('\n').filter(Boolean)) say('  ' + l)
const ids = rows.stdout.trim().split('\n').filter(Boolean).map((l) => l.split(' ')[0])
const ok = ids.length === 2 && new Set(ids).size === 2
say(ok ? 'RESULT: both attempts saved, each its own puzzle' : `RESULT: W35 reproduced: ${ids.length} attempt rows for 2 solved puzzles (${ids.join(', ') || 'none'})`)
mkdirSync(dirname(OUT), { recursive: true })
writeFileSync(OUT, lines.join('\n') + '\n')
rmSync(dir, { recursive: true, force: true })
process.exit(0)
