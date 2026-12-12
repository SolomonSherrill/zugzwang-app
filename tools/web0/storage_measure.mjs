// WEB-0 C4 (WEB.md W6, W12): the website's storage in a headless browser (Playwright, a persistent profile), measured.
//
//   node tools/web0/storage_measure.mjs --browser chromium|webkit|firefox --game <games.json: two games> --out <result.json> [--port 8793] [--storage opfs]
//
// Storage B (opfs) is the worker's; storage A (idb, IDBFS) was measured with this tool from the branch web0/storage-a, where the
// worker still has it (C4 chose B: review/reports/WEB-0.md).
//
// 1. one real review (depth 14) with storage A on: the syncs it made and their time (the cost a review adds);
// 2. 20 copies of that reviewed game with the engine's extra lines and 20 without: milliseconds per game (the database) and the
//    sync after them, bytes per game;
// 3. copies up to 500 reviewed games, synced; one more real review then (its syncs and their time); the browser closed; a new browser on the same profile counts them (and checks
//    the database's integrity);
// 4. what navigator.storage.persist() and estimate() answer.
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
const games = JSON.parse(fs.readFileSync(opt('--game'), 'utf8'))
const game = games[0]
const game2 = games[1]                   // the review at 500 (a game already in the library is refused)
const outFile = opt('--out')
const port = Number(opt('--port', '8793'))
const server = spawn(process.execPath, [path.join(repo, 'desktop', 'web', 'serve.mjs'), path.join(repo, 'desktop', 'web', 'public'),
  '--port', String(port)], { stdio: 'ignore' })
await new Promise((r) => setTimeout(r, 800))
const storage = opt('--storage', 'opfs')
const url = 'http://127.0.0.1:' + port + '/dev.html?storage=' + storage
const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'web0-storage-'))
const phase = (p) => console.error('[' + new Date().toISOString().slice(11, 19) + '] ' + browserName + ' ' + storage + ': ' + p)
const result = { storage, browser: browserName, when: new Date().toISOString(), platform: process.platform + '-' + process.arch, serverPid: server.pid }

async function open() {
  const ctx = await pw[browserName].launchPersistentContext(profile, { headless: true })
  const page = ctx.pages()[0] || await ctx.newPage()
  await page.goto(url)
  await page.evaluate(() => window.dev.ready)
  return { ctx, page }
}
const sync = (page) => page.evaluate(() => new Promise((res) => {
  const t0 = performance.now()
  const off = window.dev.on((m) => { if (m.event === 'web_synced') { off(); res({ ms: performance.now() - t0, timing: m.data }) } })
  window.dev.raw({ webSync: true })
}))
const timing = (page) => page.evaluate(() => new Promise((res) => {
  const off = window.dev.on((m) => { if (m.event === 'web_timing') { off(); res(m.data) } })
  window.dev.raw({ webTiming: true })
}))

phase('open')
let { ctx, page } = await open()
phase('ready')
result.version = browserName === 'chromium' ? null : null
result.persist = await page.evaluate(async () => {
  const out = { persisted: null, persist: null, estimate: null }
  try { out.persisted = await navigator.storage.persisted() } catch (e) { out.persisted = 'error: ' + e }
  // Firefox asks the user (a permission prompt), which headless never answers: no answer within 5 s is recorded as such
  try { out.persist = await Promise.race([navigator.storage.persist(), new Promise((r) => setTimeout(() => r('no answer within 5 s (a permission prompt)'), 5000))]) } catch (e) { out.persist = 'error: ' + e }
  try { const e = await navigator.storage.estimate(); out.estimate = { usage: e.usage, quota: e.quota } } catch (e) { out.estimate = 'error: ' + e }
  return out
})
phase('persist asked')
const t0 = await timing(page)
const rv = await page.evaluate((pgn) => window.dev.review(pgn, 14, 0).then((r) => ({ seconds: r.seconds, plies: r.plies })), game.pgn)
phase('reviewed')
await sync(page)
const t1 = await timing(page)
phase('synced')
result.review = { key: game.key, seconds: rv.seconds, plies: rv.plies, syncs: t1.syncs - t0.syncs, syncMs: t1.syncMs - t0.syncMs,
  syncMaxMs: t1.syncMaxMs }
for (const lines of [true, false]) {
  const tb = await timing(page)
  const b = await page.evaluate((lines) => window.dev.request('web_storage_bench', { n: 20, lines }), lines)
  const s = await sync(page)
  s.ms = s.timing.syncMs - tb.syncMs
  const ms = b.ms.slice().sort((a, c) => a - c)
  result['copies_' + (lines ? 'with_lines' : 'without_lines')] = { games: b.games, plies: b.plies, dbMsMedian: ms[Math.floor(ms.length / 2)],
    dbMsMax: ms[ms.length - 1], syncMsAfter: s.ms, bytesPerGame: b.bytesPerGame, after: b.after }
}
phase('copies written')
// up to 500 reviewed games
let count = await page.evaluate(() => window.dev.request('web_storage_count'))
const want = 500 - count.runs
const tw = Date.now()
const tf = await timing(page)
let left = want
while (left > 0) {
  const n = Math.min(50, left)
  await page.evaluate((n) => window.dev.request('web_storage_bench', { n, lines: true }), n)
  left -= n
}
const s500 = await sync(page)
phase('filled to 500')
result.fill = { written: want, seconds: (Date.now() - tw) / 1000, syncs: s500.timing.syncs - tf.syncs, syncMs: s500.timing.syncMs - tf.syncMs }
// a real review with 500 reviewed games stored: what one more costs once the library has grown (A syncs whole files)
{
  const ta = await timing(page)
  const r5 = await page.evaluate((pgn) => window.dev.review(pgn, 14, 0).then((r) => ({ seconds: r.seconds, plies: r.plies })), game2.pgn)
  await sync(page)
  const tb = await timing(page)
  result.review_at_500 = { key: game2.key, seconds: r5.seconds, plies: r5.plies, syncs: tb.syncs - ta.syncs, syncMs: tb.syncMs - ta.syncMs,
    syncMaxMs: tb.syncMaxMs }
}
// a review's writes replayed without the engine, 5 games at 500 stored: each ply written and committed, then (A) synced, as
// the worker does after every step; per game the whole wait (WEB.md W6's write cost per reviewed game)
phase('review at 500 done')
result.write_cost_at_500 = []
for (let g = 0; g < 5; g++) {
  const t0 = Date.now()
  const b = await page.evaluate(() => window.dev.request('web_storage_game_begin', {}))
  await sync(page)
  for (let i = 0; i < b.plies; i++) {
    await page.evaluate(([r, i]) => window.dev.request('web_storage_game_ply', { run_id: r, i }), [b.runId, i])
    await sync(page)
  }
  await page.evaluate((r) => window.dev.request('web_storage_game_end', { run_id: r }), b.runId)
  await sync(page)
  result.write_cost_at_500.push({ plies: b.plies, ms: Date.now() - t0 })
}
result.before_restart = await page.evaluate(() => window.dev.request('web_storage_count'))
result.estimate_500 = await page.evaluate(async () => { try { const e = await navigator.storage.estimate(); return { usage: e.usage, quota: e.quota } } catch (e) { return String(e) } })
phase('closing')
await ctx.close()
phase('reopening')
;({ ctx, page } = await open())
phase('reopened')
const tr = Date.now()
result.after_restart = await page.evaluate(() => window.dev.request('web_storage_count'))
result.after_restart.openSeconds = (Date.now() - tr) / 1000
result.survived = result.after_restart.runs >= 500 && result.after_restart.integrity === 'ok'
await ctx.close()
server.kill()
fs.rmSync(profile, { recursive: true, force: true })
fs.writeFileSync(outFile, JSON.stringify(result, null, 1))
console.log(JSON.stringify({ browser: browserName, survived: result.survived, runs: result.after_restart.runs, review: result.review }))
