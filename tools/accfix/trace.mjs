// ACC-FIX B1/B2 (WEB.md AF2, AF3): the accuracy (and every REAL value) traced through the website's path, headless, phone size with
// touch, in Chromium and WebKit, on a built site (storage B: SQLite WASM in OPFS, as the site runs):
//   1. the core's summary (the analysis_done event), 2. every statement bound to SQLite that names a REAL column, with its
//   parameters as JavaScript received them (self.zugzwangSql.run wrapped in the core worker), 3. what SQLite answered (rows and the
//   per-row REAL mask), 4. the database file itself (libraryExport, read by Python's sqlite3 beside), 5. the RPC (get_game), and
//   6. the screen (the app's phone Review summary, its text read).
// Every request off this machine is refused: the context's routes and, for workers (WebKit's bypass Playwright's routing: WEB-1c
// Gap 7), a proxy that goes nowhere with only localhost bypassed.
//
//   node tools/accfix/trace.mjs --root desktop/web/public --pgn <made-up pgn> --out <dir> [--engines chromium,webkit] [--screen]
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
const outDir = path.resolve(opt('--out', path.join(repo, 'review', 'scratch', 'accfix', 'b1')))
const pgn = fs.readFileSync(opt('--pgn'), 'utf8')
const engines = opt('--engines', 'chromium,webkit').split(',')
const isolate = !args.includes('--no-isolate')
// --jsc 'useJIT=0,...': JavaScriptCore options for WebKit, as JSC_<name>=<value> in the browser's environment (its processes inherit it)
const jsc = opt('--jsc', '')
const jscEnv = Object.fromEntries(jsc ? jsc.split(',').map((kv) => { const [k, v] = kv.split('='); return ['JSC_' + k, v] }) : [])     // without it the page is not cross-origin isolated: the engine runs in the core worker ('one')
const py = opt('--python', path.join(os.homedir(), 'zugzwang', '.venv', 'bin', 'python'))
fs.mkdirSync(outDir, { recursive: true })
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const out = { when: new Date().toISOString(), root, isolate, jsc, serverPids: [], runs: [] }
let nextPort = 20000 + Math.floor(Math.random() * 20000)

const HOOK = () => {
  if (self.__accfix) return 'already'
  const api = self.zugzwangSql
  if (!api) return 'no sql api'
  self.__accfix = []
  const orig = api.run.bind(api)
  api.run = (id, sql, params) => {
    const res = orig(id, sql, params)
    if (/accuracy|rating|deviation|volatility|stability|difficulty|interval|ease|_ms|seconds|score|elapsed|due|\bms\b/i.test(sql) && !/^\s*(PRAGMA|CREATE|ALTER)/i.test(sql)) {
      let p = null
      try { p = params == null ? null : JSON.parse(JSON.stringify(params, (_k, v) => typeof v === 'bigint' ? 'bigint:' + v : v)) } catch (e) { p = String(e) }
      const types = params == null ? null : (Array.isArray(params) ? params.map((v) => typeof v) : Object.fromEntries(Object.entries(params).map(([k, v]) => [k, typeof v])))
      self.__accfix.push({ sql: sql.replace(/\s+/g, ' ').slice(0, 400), params: p, types, cols: res[0], rows: JSON.parse(JSON.stringify(res[1].slice(0, 5), (_k, v) => typeof v === 'bigint' ? 'bigint:' + v : (v instanceof Uint8Array ? '<blob ' + v.length + '>' : v))), reals: res[2].slice(0, 5) })
    }
    return res
  }
  return 'hooked'
}

for (const engine of engines) {
  const p = nextPort++
  const server = spawn(process.execPath, [path.join(repo, 'desktop', 'web', 'serve.mjs'), root, '--port', String(p), ...(isolate ? ['--isolate'] : [])], { stdio: 'ignore' })
  out.serverPids.push(server.pid)
  const APP = 'http://localhost:' + p
  await sleep(800)
  const run = { engine, steps: {}, errors: [] }
  out.runs.push(run)
  const proxy = { server: 'http://127.0.0.1:9', bypass: 'localhost,127.0.0.1' }
  const opts = { viewport: { width: 390, height: 844 }, deviceScaleFactor: 1, hasTouch: true, isMobile: engine !== 'firefox', serviceWorkers: 'block' }
  const prof = fs.mkdtempSync(path.join(os.tmpdir(), 'accfix-' + engine + '-'))
  const ctx = await pw[engine].launchPersistentContext(prof, { headless: true, proxy, ...opts, ...(engine === 'webkit' && jsc ? { env: { ...process.env, ...jscEnv } } : {}) })
  const offMachine = []
  await ctx.route((u) => !u.href.startsWith(APP), (r) => { offMachine.push(r.request().url()); return r.abort() })
  try {
    const page = await ctx.newPage()
    page.on('pageerror', (e) => run.errors.push(String(e).slice(0, 300)))
    await page.goto(APP + '/dev.html')
    run.ready = await page.evaluate(() => window.dev.ready)
    run.isolated = await page.evaluate(() => self.crossOriginIsolated)
    const w = page.workers().find((x) => /core\.worker\.js/.test(x.url()))
    run.hook = w ? await w.evaluate(HOOK) : 'no worker'
    run.engineReady = await page.evaluate(() => new Promise((resolve, reject) => {
      const off = window.dev.on((m) => {
        if (m.event !== 'web_engine') return
        if (m.data.state === 'ready') { off(); resolve(m.data) }
        if (m.data.state === 'failed' || m.data.state === 'book-failed') { off(); reject(new Error(JSON.stringify(m.data))) }
      })
      window.dev.raw({ webEngineLoad: { kind: 'full' } })
    }))
    const r = await page.evaluate(async (pgn) => {
      const imp = await window.dev.request('import_pgn', { pgn })
      const gameId = imp.gameId || (imp.gameIds || [])[0]
      const events = []
      const done = new Promise((resolve, reject) => {
        const off = window.dev.on((m) => {
          if (m.data && m.data.gameId === gameId && /^analysis_/.test(m.event) && m.event !== 'analysis_progress' && m.event !== 'analysis_ply') events.push({ event: m.event, data: m.data })
          if (m.event === 'analysis_done' && m.data.gameId === gameId) { off(); resolve(m.data) }
          if (m.event === 'analysis_error' && m.data.gameId === gameId) { off(); reject(new Error(JSON.stringify(m.data))) }
        })
      })
      const t0 = performance.now()
      const started = await window.dev.request('analyze_game', { game_id: gameId })
      const doneData = await done
      const game = await window.dev.request('get_game', { game_id: gameId })
      return { gameId, started, seconds: (performance.now() - t0) / 1000, doneData, events,
        rpc: { whiteAccuracy: game.analysis && game.analysis.whiteAccuracy, blackAccuracy: game.analysis && game.analysis.blackAccuracy,
          runs: game.runs, summary: game.analysis && game.analysis.summary } }
    }, pgn)
    run.steps.coreSummary = r.doneData
    run.steps.rpc = r.rpc
    run.seconds = r.seconds
    run.gameId = r.gameId
    run.steps.statements = w ? await w.evaluate(() => self.__accfix) : null
    // the database file itself
    const bytes = await page.evaluate(() => new Promise((resolve, reject) => {
      const id = 'x' + Date.now()
      const off = window.dev.on((m) => {
        if (m.event === 'web_call' && m.data.id === id) { off(); m.data.ok ? resolve(Array.from(new Uint8Array(m.data.result.bytes))) : reject(new Error(m.data.result)) }
      })
      window.dev.raw({ webCall: { id, kind: 'libraryExport' } })
    }))
    const dbFile = path.join(outDir, engine + '-library.db')
    fs.writeFileSync(dbFile, Buffer.from(bytes))
    run.steps.dbFile = JSON.parse(execFileSync(py, ['-I', path.join(repo, 'tools', 'accfix', 'read_reals.py'), dbFile], { encoding: 'utf8' }))
    run.offMachine = offMachine
  } catch (e) {
    run.errors.push(String(e && e.stack || e).slice(0, 1000))
  } finally {
    await ctx.close()
    server.kill()
    fs.rmSync(prof, { recursive: true, force: true })
  }
  fs.writeFileSync(path.join(outDir, 'trace-' + engines.join('-') + (isolate ? '' : '-noisolate') + (jsc ? '-jsc-' + jsc.replace(/[^A-Za-z0-9]+/g, '_') : '') + '.json'), JSON.stringify(out, null, 1))
}
console.log(JSON.stringify(out.runs.map((r) => ({ engine: r.engine, rpc: r.steps.rpc && [r.steps.rpc.whiteAccuracy, r.steps.rpc.blackAccuracy], errors: r.errors }))))
