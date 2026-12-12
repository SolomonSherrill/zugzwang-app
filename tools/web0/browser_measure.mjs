// WEB-0 C2, C5, C7, C8 (WEB.md W8, W13): the developer page in a headless browser (Playwright), measured.
//
//   node tools/web0/browser_measure.mjs --browser chromium|webkit|firefox [--throttle 4] --games <games.json> --depths 14,16,18
//        --out <result.json> [--port 8787] [--playwright <path to playwright/index.js>] [--probe 250]
//
// <games.json>: [{"key", "pgn"}...] (the PGNs stay in this process and the page; the result keeps the key, plies, seconds, labels).
// Starts its own static server (desktop/web/serve.mjs, its process id in the result) and stops it. Per browser: the first load
// (empty profile) and a second load in the same profile (cached): seconds to "core ready", requests and bytes from the server's
// log; the engine bench (fresh hash, three positions, depth 16) before the games, to check what throttling does to the worker;
// each game at each depth: seconds, plies, labels; at the first depth, a request's round trip every --probe ms while it runs (C7);
// the browser's processes' resident memory, sampled every 500 ms (the peak of the biggest process and of their sum, C8).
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
const depths = opt('--depths', '14').split(',').map(Number)
const outFile = opt('--out')
const port = Number(opt('--port', '8787'))
const probe = Number(opt('--probe', '250'))
const storage = opt('--storage', 'memory')
const logFile = path.join(os.tmpdir(), 'web0-serve-' + process.pid + '.log')
const isWin = process.platform === 'win32'

const server = spawn(process.execPath, [path.join(repo, 'desktop', 'web', 'serve.mjs'), path.join(repo, 'desktop', 'web', 'public'),
  '--port', String(port), '--log', logFile], { stdio: 'ignore' })
await new Promise((r) => setTimeout(r, 800))

function serverLog() {
  try { return fs.readFileSync(logFile, 'utf8').trim().split('\n').filter(Boolean).map((l) => JSON.parse(l)) } catch { return [] }
}

function descendants() {
  // pid -> rss (KiB) of this process's descendants (the browser's processes)
  try {
    if (isWin) {
      const out = execFileSync('powershell', ['-NoProfile', '-Command',
        'Get-CimInstance Win32_Process | Select-Object ProcessId,ParentProcessId,WorkingSetSize | ConvertTo-Json -Compress'], { encoding: 'utf8' })
      const rows = JSON.parse(out).map((r) => [r.ProcessId, r.ParentProcessId, Math.round(r.WorkingSetSize / 1024)])
      return pick(rows)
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
let mem = { maxSumKiB: 0, maxProcKiB: 0, samples: 0 }
const memTimer = setInterval(() => {
  const d = descendants()
  const sum = d.reduce((a, [, r]) => a + r, 0)
  mem.samples++
  mem.maxSumKiB = Math.max(mem.maxSumKiB, sum)
  mem.maxProcKiB = Math.max(mem.maxProcKiB, ...d.map(([, r]) => r), 0)
}, isWin ? 3000 : 500)               // Windows: one PowerShell process listing per sample, so fewer

const result = { browser: browserName, throttle, platform: process.platform + '-' + process.arch, cpus: os.cpus().length,
  cpu: os.cpus()[0] && os.cpus()[0].model, when: new Date().toISOString(), serverPid: server.pid, loads: [], bench: [], games: [] }
const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'web0-profile-'))
const ctx = await pw[browserName].launchPersistentContext(profile, { headless: true })
result.version = ctx.browser() ? ctx.browser().version() : null

async function load(label) {
  const before = serverLog().length
  const page = ctx.pages()[0] || await ctx.newPage()
  if (throttle && browserName === 'chromium') {
    // the page's own share (Chromium's throttling reaches pages, not workers); the worker stretches itself (?throttle)
    const cdp = await ctx.newCDPSession(page)
    await cdp.send('Emulation.setCPUThrottlingRate', { rate: throttle })
  }
  const t0 = Date.now()
  await page.goto('http://127.0.0.1:' + port + '/dev.html?storage=' + storage + (throttle ? '&throttle=' + throttle : ''))
  const ready = await page.evaluate(() => window.dev.ready)
  const seconds = (Date.now() - t0) / 1000
  const reqs = serverLog().slice(before)
  const rec = { label, seconds, workerReadyMs: ready.ms, requests: reqs.length, bytes: reqs.reduce((a, r) => a + r.bytes, 0),
    status: reqs.reduce((a, r) => { a[r.status] = (a[r.status] || 0) + 1; return a }, {}) }
  result.loads.push(rec)
  return page
}

let page = await load('first')
await page.close()
page = await load('cached')
page.on('console', (m) => { if (m.type() === 'error') console.error('[page]', m.text().slice(0, 300)) })
result.bench.push(await page.evaluate(() => window.dev.request('web_bench', { depth: 16 })))
for (const depth of depths) {
  for (const g of games) {
    const r = await page.evaluate(([pgn, depth, probe]) => window.dev.review(pgn, depth, probe).then((r) => ({
      seconds: r.seconds, plies: r.plies, labels: r.labels, waits: r.waits, accuracy: [r.summary.whiteAccuracy, r.summary.blackAccuracy] })),
    [g.pgn, depth, depth === depths[0] ? probe : 0])
    const waits = r.waits.slice().sort((a, b) => a - b)
    result.games.push({ key: g.key, depth, seconds: r.seconds, plies: r.plies, labels: r.labels, accuracy: r.accuracy,
      clickWait: waits.length ? { n: waits.length, medianMs: waits[Math.floor(waits.length / 2)], maxMs: waits[waits.length - 1],
        p95Ms: waits[Math.floor(waits.length * 0.95)] } : null })
    console.log(browserName + (throttle ? ' x' + throttle : '') + ' d' + depth + ' ' + g.key.slice(0, 12) + ': ' + r.seconds.toFixed(1) + ' s, ' + r.plies + ' plies')
  }
}
result.bench.push(await page.evaluate(() => window.dev.request('web_bench', { depth: 16 })))
result.timing = await page.evaluate(() => new Promise((res) => { const off = window.dev.on((m) => { if (m.event === 'web_timing') { off(); res(m.data) } }); window.dev.raw({ webTiming: true }) }))
clearInterval(memTimer)
result.memory = mem
await ctx.close()
server.kill()
fs.rmSync(profile, { recursive: true, force: true })
fs.writeFileSync(outFile, JSON.stringify(result, null, 1))
console.log('wrote ' + outFile)
