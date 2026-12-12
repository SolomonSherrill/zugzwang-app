// WEB-0 C6 (WEB.md W7, W13): book and explorer lookups over range requests, in a headless browser.
//
//   node tools/web0/data_measure.mjs --browser chromium --data <dir from data_fixture.py> --positions <fens.json> --out <json>
//        [--port 8794] [--playwright <playwright/index.js>]
//
// The developer page's worker opens the book (and its index) and the elite explorer under /data/, then looks every position up
// in both: per lookup the requests, bytes and milliseconds the worker counted. The server's log gives the requests as served.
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
const pw = require(opt('--playwright', path.join(repo, 'desktop', 'node_modules', 'playwright', 'index.js')))
const browserName = opt('--browser', 'chromium')
const port = Number(opt('--port', '8794'))
const fens = JSON.parse(fs.readFileSync(opt('--positions'), 'utf8'))
const logFile = path.join(os.tmpdir(), 'web0-data-' + process.pid + '.log')
const server = spawn(process.execPath, [path.join(repo, 'desktop', 'web', 'serve.mjs'), path.join(repo, 'desktop', 'web', 'public'),
  '--port', String(port), '--log', logFile, '--extra', '/data=' + path.resolve(opt('--data'))], { stdio: 'ignore' })
await new Promise((r) => setTimeout(r, 800))
const b = await pw[browserName].launch({ headless: true })
const page = await b.newPage()
await page.goto('http://127.0.0.1:' + port + '/dev.html?storage=memory')
await page.evaluate(() => window.dev.ready)
const base = 'http://127.0.0.1:' + port + '/data/'
const before = fs.readFileSync(logFile, 'utf8').trim().split('\n').length
const t0 = Date.now()
const opened = await page.evaluate((base) => window.dev.request('web_data_open', { book: base + 'book.bin', explorer: base }), base)
const openMs = Date.now() - t0
const bench = await page.evaluate((fens) => window.dev.request('web_data_bench', { fens }), fens)
const served = fs.readFileSync(logFile, 'utf8').trim().split('\n').slice(before).map((l) => JSON.parse(l))
await b.close()
server.kill()
function sum(rows, k) { return rows.reduce((a, r) => a + r[k], 0) }
function q(rows, k, p) { const v = rows.map((r) => r[k]).sort((a, c) => a - c); return v[Math.min(v.length - 1, Math.floor(v.length * p))] }
function summary(rows) {
  const first = rows[0]
  const rest = rows.slice(1)
  return { lookups: rows.length, first, medianMs: q(rest, 'ms', 0.5), p95Ms: q(rest, 'ms', 0.95), maxMs: q(rest, 'ms', 1),
    requests: sum(rest, 'requests'), bytes: sum(rest, 'bytes'), withRequest: rest.filter((r) => r.requests > 0).length,
    hits: rest.filter((r) => (r.moves || r.rows) > 0).length }
}
const result = { browser: browserName, when: new Date().toISOString(), platform: process.platform + '-' + process.arch, opened, openMs,
  book: summary(bench.book), explorer: summary(bench.explorer), served: { requests: served.length,
    bytes: served.reduce((a, r) => a + r.bytes, 0), statuses: served.reduce((a, r) => { a[r.status] = (a[r.status] || 0) + 1; return a }, {}) } }
fs.writeFileSync(opt('--out'), JSON.stringify(result, null, 1))
console.log(JSON.stringify(result))
