// ACC-FIX B2 (WEB.md AF3): every REAL value the website writes or reads, traced in Chromium and WebKit on a built site (storage B,
// OPFS): a review (the run's accuracies), Practice (a session and one answer: practice_attempts.loss), puzzles (next_puzzles, six
// Glicko-2 updates: puzzle_rating's rating, rd, volatility; one attempt: solve_time_s, rating_before, rating_after). The core
// worker's statements are wrapped (self.zugzwangSql.run): every number bound that is not an integer, every column SQLite returned as
// REAL with its value, the widest result (columns) and any REAL at a column index past 30 (the 32-bit mask's limit); then the
// database file read by Python's sqlite3 (each REAL column's types and range). Every request off this machine refused.
//
//   node tools/accfix/b2_reals.mjs --root desktop/web/public --pgn <pgn> --out <dir> [--engines chromium,webkit]
import { spawn, execFileSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { createRequire } from 'node:module'

const args = process.argv.slice(2)
const opt = (k, d) => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : d }
const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..')
const require = createRequire(import.meta.url)
const pw = require(path.join(repo, 'desktop', 'node_modules', 'playwright', 'index.js'))
const root = path.resolve(opt('--root', path.join(repo, 'desktop', 'web', 'public')))
const outDir = path.resolve(opt('--out'))
const pgn = fs.readFileSync(opt('--pgn'), 'utf8')
const engines = opt('--engines', 'chromium,webkit').split(',')
const py = path.join(os.homedir(), 'zugzwang', '.venv', 'bin', 'python')
fs.mkdirSync(outDir, { recursive: true })
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const out = { when: new Date().toISOString(), root, serverPids: [], runs: [] }

const HOOK = () => {
  const api = self.zugzwangSql
  if (!api) return 'no sql api'
  if (self.__b2) return 'already'
  const st = self.__b2 = { statements: 0, widest: 0, widestSql: '', pastMask: [], bound: [], read: [] }
  const orig = api.run.bind(api)
  const short = (s) => s.replace(/\s+/g, ' ').slice(0, 120)
  api.run = (id, sql, params) => {
    const res = orig(id, sql, params)
    st.statements++
    const cols = res[0]
    if (cols.length > st.widest) { st.widest = cols.length; st.widestSql = short(sql) }
    const ps = params == null ? [] : (Array.isArray(params) ? params : Object.values(params))
    for (const v of ps) if (typeof v === 'number' && !Number.isInteger(v)) st.bound.push({ sql: short(sql), v })
    res[1].forEach((row, r) => {
      for (let i = 0; i < cols.length; i++) {
        const isReal = typeof row[i] === 'number' && !Number.isInteger(row[i])
        // ACC-FIX C1: the REAL columns' indexes per row (or null); a number is the old 32-bit mask (B's build)
        const m = res[2][r]
        const flagged = Array.isArray(m) || m == null ? (m || []).includes(i) : i < 31 ? ((m >> i) & 1) === 1 : null
        if (isReal || flagged) st.read.push({ col: cols[i], i, v: row[i], flagged })
        if (i > 30 && isReal) st.pastMask.push({ sql: short(sql), col: cols[i], i })
      }
    })
    if (st.bound.length > 300) st.bound.splice(0, 100)
    if (st.read.length > 600) st.read.splice(0, 200)
    return res
  }
  return 'hooked'
}

let nextPort = 20000 + Math.floor(Math.random() * 20000)
for (const engine of engines) {
  const p = nextPort++
  const server = spawn(process.execPath, [path.join(repo, 'desktop', 'web', 'serve.mjs'), root, '--port', String(p), '--isolate'], { stdio: 'ignore' })
  out.serverPids.push(server.pid)
  const APP = 'http://localhost:' + p
  await sleep(800)
  const run = { engine, errors: [] }
  out.runs.push(run)
  const prof = fs.mkdtempSync(path.join(os.tmpdir(), 'accfix-b2-' + engine + '-'))
  const ctx = await pw[engine].launchPersistentContext(prof, { headless: true, viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true,
    serviceWorkers: 'block', proxy: { server: 'http://127.0.0.1:9', bypass: 'localhost,127.0.0.1' } })
  run.offMachine = []
  await ctx.route((u) => !u.href.startsWith(APP), (r) => { run.offMachine.push(r.request().url()); return r.abort() })
  try {
    const page = await ctx.newPage()
    await page.goto(APP + '/dev.html')
    await page.evaluate(() => window.dev.ready)
    const w = page.workers().find((x) => /core\.worker\.js/.test(x.url()))
    run.hook = await w.evaluate(HOOK)
    await page.evaluate(() => new Promise((resolve, reject) => {
      const off = window.dev.on((m) => { if (m.event !== 'web_engine') return; if (m.data.state === 'ready') { off(); resolve() } if (/failed/.test(m.data.state)) { off(); reject(new Error(JSON.stringify(m.data))) } })
      window.dev.raw({ webEngineLoad: { kind: 'full' } })
    }))
    run.steps = await page.evaluate(async (pgn) => {
      const R = (m, p) => window.dev.request(m, p || {})
      const steps = {}
      const imp = await R('import_pgn', { pgn, usernames: ['player_black'] })
      const gameId = imp.gameId || (imp.gameIds || [])[0]
      const done = new Promise((resolve, reject) => { const off = window.dev.on((m) => { if (m.event === 'analysis_done' && m.data.gameId === gameId) { off(); resolve(m.data) } if (m.event === 'analysis_error' && m.data.gameId === gameId) { off(); reject(new Error(JSON.stringify(m.data))) } }) })
      await R('analyze_game', { game_id: gameId })
      const d = await done
      const g = await R('get_game', { game_id: gameId })
      steps.review = { done: [d.whiteAccuracy, d.blackAccuracy], rpc: [g.analysis.whiteAccuracy, g.analysis.blackAccuracy] }
      try { await R('coach_overview', {}) } catch (e) { steps.coachError = String(e.message) }
      await new Promise((r) => setTimeout(r, 3000))
      try {
        const s = await R('practice_session', {})
        steps.practiceItems = s.items.length
        if (s.items.length) {
          const it = s.items[0]
          const a = await R('practice_answer', { item_id: it.id, answer_uci: null, correct: false, time_ms: 4321, hint: false, revealed: true, loss: 0.123456789, session: s.session })
          steps.practiceAnswer = Object.keys(a)
        }
      } catch (e) { steps.practiceError = String(e.message).slice(0, 200) }
      try {
        const before = await R('get_puzzle_rating', {})
        const pz = await R('next_puzzles', { target_rating: before.rating, rating_range: 300, limit: 6 })
        steps.puzzles = pz.puzzles.length
        const rated = []
        for (let i = 0; i < 6; i++) {
          const q = pz.puzzles[i % Math.max(1, pz.puzzles.length)]
          rated.push(await R('rate_puzzle', { puzzle_rating: q ? q.rating : 1500, puzzle_rd: q ? Math.round(q.ratingDeviation) : 80, outcome: i % 3 ? 1.0 : 0.0 }))
        }
        steps.rated = rated
        const sid = (await R('start_puzzle_session', { mode: 'rated' })).sessionId
        steps.attempt = await R('save_puzzle_attempt', { puzzle_id: pz.puzzles[0] ? pz.puzzles[0].id : 'x', session_id: sid, mode: 'rated', solved: true, failed: false, used_hint: false, gave_up: false, solve_time_s: 12.345, rating_before: rated[4].rating, rating_after: rated[5].rating })
        steps.ratingNow = await R('get_puzzle_rating', {})
      } catch (e) { steps.puzzleError = String(e.message).slice(0, 200) }
      return steps
    }, pgn)
    run.sql = await w.evaluate(() => self.__b2)
    const bytes = await page.evaluate(() => new Promise((resolve, reject) => {
      const id = 'x' + Date.now()
      const off = window.dev.on((m) => { if (m.event === 'web_call' && m.data.id === id) { off(); m.data.ok ? resolve(Array.from(new Uint8Array(m.data.result.bytes))) : reject(new Error(m.data.result)) } })
      window.dev.raw({ webCall: { id, kind: 'libraryExport' } })
    }))
    const f = path.join(outDir, 'b2-' + engine + '.db')
    fs.writeFileSync(f, Buffer.from(bytes))
    run.dbFile = JSON.parse(execFileSync(py, ['-I', path.join(repo, 'tools', 'accfix', 'read_reals.py'), f], { encoding: 'utf8' }))
  } catch (e) {
    run.errors.push(String(e && e.stack || e).slice(0, 1500))
  } finally {
    await ctx.close().catch(() => {})
    server.kill()
    fs.rmSync(prof, { recursive: true, force: true })
  }
  fs.writeFileSync(path.join(outDir, 'b2-reals.json'), JSON.stringify(out, null, 1))
}
console.log(JSON.stringify(out.runs.map((r) => ({ engine: r.engine, steps: r.steps, widest: r.sql && r.sql.widest, widestSql: r.sql && r.sql.widestSql, pastMask: r.sql && r.sql.pastMask.length, statements: r.sql && r.sql.statements, errors: r.errors, off: r.offMachine }))))
