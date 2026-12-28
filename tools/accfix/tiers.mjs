// ACC-FIX B1 (WEB.md AF2): the accuracy's round trip through the website's storage under JavaScriptCore's tiers. Phase 1 reviews the
// made-up game with WebKit as it runs by default; phase 2 opens the same library (same profile, same origin) with JSC options given
// to WebKit's web process (__XPC_JSC_<option>, e.g. useJIT=0: everything interpreted, WebAssembly in IPInt), reads the run back
// (get_game), writes a copy of the run as a review writes it (web_storage_bench: the stored accuracies read and bound again), reads
// that back, and exports the database file for Python's sqlite3. Every request off this machine refused (routes and a dead proxy).
//
//   node tools/accfix/tiers.mjs --root desktop/web/public --pgn <pgn> --out <dir> --jsc useJIT=0 [--phase1-jsc ...]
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
const py = path.join(os.homedir(), 'zugzwang', '.venv', 'bin', 'python')
const envOf = (s) => Object.fromEntries(s ? s.split(',').map((kv) => { const [k, v] = kv.split('='); return ['__XPC_JSC_' + k, v] }) : [])
const jsc2 = opt('--jsc', 'useJIT=0')
const jsc1 = opt('--phase1-jsc', '')
fs.mkdirSync(outDir, { recursive: true })
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const port = 20000 + Math.floor(Math.random() * 20000)
const APP = 'http://localhost:' + port
const server = spawn(process.execPath, [path.join(repo, 'desktop', 'web', 'serve.mjs'), root, '--port', String(port), '--isolate'], { stdio: 'ignore' })
const out = { when: new Date().toISOString(), jsc1, jsc2, serverPid: server.pid, phases: [] }
const save = () => fs.writeFileSync(path.join(outDir, 'tiers-' + jsc2.replace(/[^A-Za-z0-9]+/g, '_') + '.json'), JSON.stringify(out, null, 1))
await sleep(800)
const prof = fs.mkdtempSync(path.join(os.tmpdir(), 'accfix-tiers-'))
async function open(jsc) {
  const ctx = await pw.webkit.launchPersistentContext(prof, { headless: true, viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true,
    serviceWorkers: 'block', proxy: { server: 'http://127.0.0.1:9', bypass: 'localhost,127.0.0.1' }, env: { ...process.env, ...envOf(jsc) } })
  const off = []
  await ctx.route((u) => !u.href.startsWith(APP), (r) => { off.push(r.request().url()); return r.abort() })
  const page = await ctx.newPage()
  page.setDefaultTimeout(0)
  const t0 = Date.now()
  await page.goto(APP + '/dev.html')
  const ready = await page.evaluate(() => window.dev.ready)
  const spin = await page.evaluate(() => { const t = performance.now(); let s = 0; for (let i = 0; i < 1e7; i++) s += i % 7; return Math.round(performance.now() - t) })
  return { ctx, page, off, readyMs: Date.now() - t0, ready, spinMs: spin }
}
const exportDb = (page) => page.evaluate(() => new Promise((resolve, reject) => {
  const id = 'x' + Date.now()
  const off = window.dev.on((m) => { if (m.event === 'web_call' && m.data.id === id) { off(); m.data.ok ? resolve(Array.from(new Uint8Array(m.data.result.bytes))) : reject(new Error(m.data.result)) } })
  window.dev.raw({ webCall: { id, kind: 'libraryExport' } })
}))
const readFile = (bytes, name) => { const f = path.join(outDir, name); fs.writeFileSync(f, Buffer.from(bytes)); return JSON.parse(execFileSync(py, ['-I', path.join(repo, 'tools', 'accfix', 'read_reals.py'), f], { encoding: 'utf8' }))['analysis_runs.accuracy'] }
const accs = (g) => g.analysis ? [g.analysis.whiteAccuracy, g.analysis.blackAccuracy] : null
try {
  // phase 1: the review
  {
    const { ctx, page, off, readyMs, spinMs } = await open(jsc1)
    const ph = { phase: 1, jsc: jsc1, readyMs, spinMs }
    out.phases.push(ph)
    await page.evaluate(() => new Promise((resolve, reject) => {
      const off = window.dev.on((m) => { if (m.event !== 'web_engine') return; if (m.data.state === 'ready') { off(); resolve() } if (/failed/.test(m.data.state)) { off(); reject(new Error(JSON.stringify(m.data))) } })
      window.dev.raw({ webEngineLoad: { kind: 'full' } })
    }))
    const r = await page.evaluate(async (pgn) => {
      const imp = await window.dev.request('import_pgn', { pgn })
      const gameId = imp.gameId || (imp.gameIds || [])[0]
      const done = new Promise((resolve, reject) => { const off = window.dev.on((m) => { if (m.event === 'analysis_done' && m.data.gameId === gameId) { off(); resolve(m.data) } if (m.event === 'analysis_error' && m.data.gameId === gameId) { off(); reject(new Error(JSON.stringify(m.data))) } }) })
      await window.dev.request('analyze_game', { game_id: gameId })
      const d = await done
      const g = await window.dev.request('get_game', { game_id: gameId })
      return { gameId, done: [d.whiteAccuracy, d.blackAccuracy], rpc: [g.analysis.whiteAccuracy, g.analysis.blackAccuracy] }
    }, pgn)
    Object.assign(ph, r)
    ph.db = readFile(await exportDb(page), 'tiers-phase1.db')
    ph.offMachine = off
    await ctx.close()
    save()
  }
  // phase 2: the same library under the other options
  {
    const { ctx, page, off, readyMs, spinMs } = await open(jsc2)
    const ph = { phase: 2, jsc: jsc2, readyMs, spinMs }
    out.phases.push(ph)
    ph.readBack = accs(await page.evaluate(() => window.dev.request('get_game', { game_id: 1 })))
    const bench = await page.evaluate(() => window.dev.request('web_storage_bench', { n: 1, run_id: 1 }))
    ph.copyMs = bench.ms
    ph.copy = accs(await page.evaluate(() => window.dev.request('get_game', { game_id: 2 })))
    ph.db = readFile(await exportDb(page), 'tiers-phase2.db')
    ph.offMachine = off
    await ctx.close()
    save()
  }
} catch (e) {
  out.error = String(e && e.stack || e).slice(0, 1500)
} finally {
  server.kill()
  fs.rmSync(prof, { recursive: true, force: true })
  save()
}
console.log(JSON.stringify(out.phases.map((p) => ({ phase: p.phase, jsc: p.jsc, spinMs: p.spinMs, readyMs: p.readyMs, done: p.done, rpc: p.rpc, readBack: p.readBack, copy: p.copy, db: p.db }))), out.error || '')
