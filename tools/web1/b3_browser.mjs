// WEB-1 B3 (WEB.md Y4): the book bar. The site's own path in a headless browser: the core worker in site mode (no ?engine), the
// full engine loaded as the site loads it ({webEngineLoad: {kind: 'full'}}: downloaded, in its own engine worker, the app's book
// opened from the site's data/ folder), then each game stored as sync stores it and reviewed at depth 14. Every ply's label is
// compared with the desktop's (WEB-0b C1's desktop reference: full native Stockfish 18, depth 14, the same book).
//
//   node tools/web1/b3_browser.mjs --games <b3_games.json> --ref <his_desktop.jsonl>,<lichess_desktop.jsonl> --out <result.json>
//        [--browser chromium] [--port 8821] [--playwright <path to playwright/index.js>] [--root desktop/web/public]
import { spawn } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { createRequire } from 'node:module'

const args = process.argv.slice(2)
const opt = (k, d) => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : d }
const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..')
const require = createRequire(import.meta.url)
const pw = require(path.resolve(opt('--playwright', path.join(repo, 'desktop', 'node_modules', 'playwright', 'index.js'))))
const browserName = opt('--browser', 'chromium')
const games = JSON.parse(fs.readFileSync(opt('--games'), 'utf8'))
const ref = new Map()
for (const f of opt('--ref').split(',')) for (const line of fs.readFileSync(f, 'utf8').split('\n')) if (line.trim()) { const r = JSON.parse(line); ref.set(r.key, r) }
const port = Number(opt('--port', '8821'))
const root = opt('--root', path.join(repo, 'desktop', 'web', 'public'))
const logFile = path.join(os.tmpdir(), 'web1-b3-serve-' + process.pid + '.log')
const server = spawn(process.execPath, [path.join(repo, 'desktop', 'web', 'serve.mjs'), root, '--port', String(port), '--log', logFile, '--isolate'], { stdio: 'ignore' })
await new Promise((r) => setTimeout(r, 800))
const out = { browser: browserName, when: new Date().toISOString(), serverPid: server.pid, platform: process.platform, games: [] }
let browser
try {
  browser = await pw[browserName].launch({ headless: true })
  const page = await browser.newPage()
  await page.goto(`http://localhost:${port}/dev.html?storage=memory`)
  out.ready = await page.evaluate(() => window.dev.ready)
  out.engine = await page.evaluate(() => new Promise((resolve, reject) => {
    const off = window.dev.on((m) => {
      if (m.event !== 'web_engine') return
      if (m.data.state === 'ready') { off(); resolve(m.data) }
      if (m.data.state === 'failed' || m.data.state === 'book-failed') { off(); reject(new Error(JSON.stringify(m.data))) }
    })
    window.dev.raw({ webEngineLoad: { kind: 'full' } })
  }))
  for (const g of games) {
    const r = await page.evaluate(async (g) => {
      const { gameId } = await window.dev.request('web_measure_store', { pgn: g.pgn, source: g.source, external_id: g.external_id })
      const t0 = performance.now()
      const done = new Promise((resolve, reject) => {
        const off = window.dev.on((m) => {
          if (m.event === 'analysis_done' && m.data.gameId === gameId) { off(); resolve(m.data) }
          if (m.event === 'analysis_error' && m.data.gameId === gameId) { off(); reject(new Error(JSON.stringify(m.data))) }
        })
      })
      const started = await window.dev.request('analyze_game', { game_id: gameId, depth: 14 })
      await done
      const game = await window.dev.request('get_game', { game_id: gameId, run_id: started.runId })
      const run = game.runs.find((x) => x.id === started.runId)
      return { seconds: (performance.now() - t0) / 1000, engine: run && run.engine, standard: run && run.standard,
        labels: game.analysis.moves.map((a) => a.classification), book: game.analysis.moves.map((a) => a.isBook) }
    }, g)
    const d = ref.get(g.key)
    const want = d ? d.plies.map((p) => p.classification) : null
    const diffs = []
    if (want) for (let i = 0; i < Math.max(want.length, r.labels.length); i++) if (want[i] !== r.labels[i]) diffs.push({ ply: i, desktop: want[i] ?? null, web: r.labels[i] ?? null })
    const rec = { key: g.key, plies: r.labels.length, refPlies: want ? want.length : null, seconds: r.seconds, engine: r.engine, standard: r.standard,
      bookPlies: r.book.filter(Boolean).length, refBookPlies: d ? d.plies.filter((p) => p.is_book).length : null, equal: !!want && diffs.length === 0, diffs, labels: r.labels }
    out.games.push(rec)
    console.log(g.key.slice(0, 14), rec.plies, 'plies', rec.bookPlies, 'book', rec.equal ? 'equal' : diffs.length + ' differ', rec.engine, rec.standard)
  }
} finally {
  if (browser) await browser.close()
  server.kill()
}
out.summary = { games: out.games.length, equal: out.games.filter((g) => g.equal).length, plies: out.games.reduce((s, g) => s + g.plies, 0),
  pliesEqual: out.games.reduce((s, g) => s + g.plies - g.diffs.length, 0), bookPlies: out.games.reduce((s, g) => s + g.bookPlies, 0) }
fs.writeFileSync(opt('--out'), JSON.stringify(out, null, 1))
console.log(JSON.stringify(out.summary))
