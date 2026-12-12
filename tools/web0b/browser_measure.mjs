// WEB-0b C2, C4, C5 (WEB.md X7, X9, X10): the developer page with the full engine in a headless browser (Playwright), measured.
//
//   node tools/web0b/browser_measure.mjs --browser chromium|webkit|firefox [--throttle 4] --games <games.json>
//        --layouts one,shared:2,shared:4,threads:2,threads:4 --out <result.json> [--depth 14] [--port 8797] [--probe 250]
//        [--playwright <path to playwright/index.js>] [--root <public folder>]
//
// <games.json>: [{"key", "pgn"}...]. Starts its own static server (desktop/web/serve.mjs --isolate: the engine workers' shared
// memory needs cross-origin isolation; its process id in the result) and stops it. One browser profile for the whole run, so the
// full engine is downloaded once per build (its download recorded) and read from Cache Storage after. Per layout: a page
// (?engine=full&layout=…&storage=memory[&throttle=N]); seconds to "core ready" and the download (from the cache or not); the web
// bench; each game reviewed at the depth: seconds, plies, labels, a request's round trip every --probe ms while it runs (C5),
// and its steps (web_steps: each step's ms, event, searches and deep checks); the browser's processes' resident memory sampled
// every 500 ms while the layout ran (C4), and the worker's own WebAssembly memories at the end.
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
const pw = require(path.resolve(opt('--playwright', path.join(repo, 'desktop', 'node_modules', 'playwright', 'index.js'))))
const browserName = opt('--browser', 'chromium')
const throttle = Number(opt('--throttle', '0'))
const games = JSON.parse(fs.readFileSync(opt('--games'), 'utf8'))
const depth = Number(opt('--depth', '14'))
const layouts = opt('--layouts', 'one').split(',')
const outFile = opt('--out')
const port = Number(opt('--port', '8797'))
const probe = Number(opt('--probe', '250'))
const root = opt('--root', path.join(repo, 'desktop', 'web', 'public'))
const extraQuery = opt('--query', '')          // e.g. hash=1 (WEB.md X9: the engine's memory at a smaller hash)
const logFile = path.join(os.tmpdir(), 'web0b-serve-' + process.pid + '.log')
const isWin = process.platform === 'win32'

const server = spawn(process.execPath, [path.join(repo, 'desktop', 'web', 'serve.mjs'), root, '--port', String(port), '--log', logFile,
  '--isolate'], { stdio: 'ignore' })
await new Promise((r) => setTimeout(r, 800))
const serverLog = () => { try { return fs.readFileSync(logFile, 'utf8').trim().split('\n').filter(Boolean).map((l) => JSON.parse(l)) } catch { return [] } }

function descendants() {
  try {
    if (isWin) {
      const out = execFileSync('powershell', ['-NoProfile', '-Command',
        'Get-CimInstance Win32_Process | Select-Object ProcessId,ParentProcessId,WorkingSetSize | ConvertTo-Json -Compress'], { encoding: 'utf8' })
      return pick(JSON.parse(out).map((r) => [r.ProcessId, r.ParentProcessId, Math.round(r.WorkingSetSize / 1024)]))
    }
    const out = execFileSync('ps', ['-A', '-o', 'pid=,ppid=,rss='], { encoding: 'utf8' })
    return pick(out.trim().split('\n').map((l) => l.trim().split(/\s+/).map(Number)))
  } catch { return [] }
}
function pick(rows) {
  const kids = new Map()
  for (const [pid, ppid] of rows) { if (!kids.has(ppid)) kids.set(ppid, []); kids.get(ppid).push(pid) }
  const rss = new Map(rows.map(([pid, , r]) => [pid, r]))
  const out = []
  const stack = [process.pid]
  while (stack.length) {
    const p = stack.pop()
    for (const k of kids.get(p) || []) { if (k !== server.pid) { out.push([k, rss.get(k) || 0]); stack.push(k) } }
  }
  return out
}
let mem = null
const memTimer = setInterval(() => {
  if (!mem) return
  const d = descendants()
  const sum = d.reduce((a, [, r]) => a + r, 0)
  mem.samples++
  mem.maxSumKiB = Math.max(mem.maxSumKiB, sum)
  mem.maxProcKiB = Math.max(mem.maxProcKiB, ...d.map(([, r]) => r), 0)
}, isWin ? 3000 : 500)

const result = { browser: browserName, throttle, depth, platform: process.platform + '-' + process.arch, cpus: os.cpus().length,
  cpu: os.cpus()[0] && os.cpus()[0].model, memBytes: os.totalmem(), when: new Date().toISOString(), serverPid: server.pid, layouts: [] }
const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'web0b-profile-'))
const ctx = await pw[browserName].launchPersistentContext(profile, { headless: true })
result.version = ctx.browser() ? ctx.browser().version() : null
const idle = descendants().reduce((a, [, r]) => a + r, 0)
result.idleSumKiB = idle

for (const layout of layouts) {
  const rec = { layout, games: [] }
  mem = { maxSumKiB: 0, maxProcKiB: 0, samples: 0 }
  const page = await ctx.newPage()
  page.on('console', (m) => { if (m.type() === 'error') console.error('[page]', m.text().slice(0, 300)) })
  if (throttle && browserName === 'chromium') {
    const cdp = await ctx.newCDPSession(page)
    await cdp.send('Emulation.setCPUThrottlingRate', { rate: throttle })
  }
  const before = serverLog().length
  const t0 = Date.now()
  const q = layout === 'lite' ? 'engine=lite' : 'engine=full&layout=' + encodeURIComponent(layout)
  await page.goto('http://127.0.0.1:' + port + '/dev.html?storage=memory&' + q + (throttle ? '&throttle=' + throttle : '') + (extraQuery ? '&' + extraQuery : ''))
  try {
    const ready = await page.evaluate(() => window.dev.ready)
    rec.load = { seconds: (Date.now() - t0) / 1000, workerReadyMs: ready.ms, isolated: ready.isolated, download: await page.evaluate(() => window.dev.downloadState.result) }
    const reqs = serverLog().slice(before)
    rec.load.requests = reqs.length
    rec.load.bytes = reqs.reduce((a, r) => a + r.bytes, 0)
    rec.load.partBytes = reqs.filter((r) => /\.part-\d+\.wasm$/.test(r.path)).reduce((a, r) => a + r.bytes, 0)
    rec.bench = await page.evaluate(() => window.dev.request('web_bench', { depth: 16 }))
    for (const g of games) {
      const r = await page.evaluate(([pgn, depth, probe]) => window.dev.review(pgn, depth, probe).then((r) => ({
        seconds: r.seconds, plies: r.plies, labels: r.labels, waits: r.waits, accuracy: [r.summary.whiteAccuracy, r.summary.blackAccuracy] })),
      [g.pgn, depth, probe])
      const steps = (await page.evaluate(() => window.dev.request('web_steps'))).steps
      const waits = r.waits.slice().sort((a, b) => a - b)
      const top = steps.map((s, i) => Object.assign({ i }, s)).sort((a, b) => b.ms - a.ms).slice(0, 8)
      rec.games.push({ key: g.key, depth, seconds: r.seconds, plies: r.plies, labels: r.labels, accuracy: r.accuracy,
        clickWait: waits.length ? { n: waits.length, medianMs: waits[Math.floor(waits.length / 2)], maxMs: waits[waits.length - 1],
          p95Ms: waits[Math.floor(waits.length * 0.95)] } : null,
        steps: { n: steps.length, maxMs: top.length ? top[0].ms : 0, top, withDeep: steps.filter((s) => s.deep).length,
          all: steps } })
      console.log(browserName + (throttle ? ' x' + throttle : '') + ' ' + layout + ' d' + depth + ' ' + g.key.slice(0, 12) + ': ' +
        r.seconds.toFixed(1) + ' s, ' + r.plies + ' plies, longest step ' + (top.length ? top[0].ms : 0) + ' ms')
    }
    rec.workerMemory = await page.evaluate(() => new Promise((res) => { const off = window.dev.on((m) => { if (m.event === 'web_memory') { off(); res(m.data) } }); window.dev.raw({ webMemory: true }) }))
  } catch (e) {
    rec.error = String(e && e.message || e)
    console.error(layout + ': ' + rec.error)
  }
  rec.memory = mem
  mem = null
  await page.close()
  result.layouts.push(rec)
  fs.writeFileSync(outFile, JSON.stringify(result, null, 1))
}
// a second visit: the full engine from the cache (no part fetched)
{
  const page = await ctx.newPage()
  const before = serverLog().length
  await page.goto('http://127.0.0.1:' + port + '/dev.html?storage=memory&engine=full&layout=one')
  try {
    await page.evaluate(() => window.dev.ready)
    const reqs = serverLog().slice(before)
    result.secondVisit = { download: await page.evaluate(() => window.dev.downloadState.result),
      partRequests: reqs.filter((r) => /\.part-\d+\.wasm$/.test(r.path)).length, requests: reqs.length, bytes: reqs.reduce((a, r) => a + r.bytes, 0) }
  } catch (e) { result.secondVisit = { error: String(e && e.message || e) } }
  await page.close()
}
clearInterval(memTimer)
await ctx.close()
server.kill()
fs.rmSync(profile, { recursive: true, force: true })
fs.writeFileSync(outFile, JSON.stringify(result, null, 1))
console.log('wrote ' + outFile)
