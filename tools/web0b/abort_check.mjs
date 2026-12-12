// WEB-0b B (the checker's round 1, finding 1): a shared review cancelled or replaced while its engine workers' ranges run leaves
// nothing behind. In headless Chromium, shared:2 on the full engine, the typical game:
//   1. a straight review at depth 14: its labels (the reference);
//   1b. a review started and cancelled, then the bench at once: the same nodes as the bench before (engine 1's options known);
//   2. a review started, cancelled after --after ms, then a review at depth 12 (the same number of searches per range: the case
//      where an old answer could pass as the new one's), then the depth-14 review again: equal to the reference;
//   3. a review started and replaced after --after ms by another depth-14 review (no cancel): equal to the reference;
//   3b. a live command on engine 1 (the bench) while its range runs: refused, and the review finishes equal to the reference;
//   4. the bench after all that: answers. With --throttle N the engine workers wait N-1 times each search (the measurement mode).
//   node tools/web0b/abort_check.mjs --games <games.json> [--after 2500] [--playwright <path>]
// Prints JSON; exit 1 when a check fails.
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
const game = JSON.parse(fs.readFileSync(opt('--games'), 'utf8'))[0]
const after = Number(opt('--after', '2500'))
const port = Number(opt('--port', '8798'))
const layout = opt('--layout', 'shared:2')
const throttle = Number(opt('--throttle', '0'))
const root = path.join(repo, 'desktop', 'web', 'public')
const server = spawn(process.execPath, [path.join(repo, 'desktop', 'web', 'serve.mjs'), root, '--port', String(port), '--isolate'], { stdio: 'ignore' })
await new Promise((r) => setTimeout(r, 800))
const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'web0b-abort-'))
const ctx = await pw.chromium.launchPersistentContext(profile, { headless: true })
const out = { key: game.key, layout, after, when: new Date().toISOString(), checks: {} }
try {
  const page = await ctx.newPage()
  page.on('console', (m) => { if (m.type() === 'error') console.error('[page]', m.text().slice(0, 300)) })
  await page.goto('http://127.0.0.1:' + port + '/dev.html?storage=memory&engine=full&layout=' + encodeURIComponent(layout) + (throttle ? '&throttle=' + throttle : ''))
  await page.evaluate(() => window.dev.ready)
  const r = await page.evaluate(async ({ pgn, after }) => {
    const d = window.dev
    const sleep = (ms) => new Promise((res) => setTimeout(res, ms))
    const ref = await d.review(pgn, 14)
    const gameId = ref.gameId
    const labelsOf = async (runId) => ((await d.request('get_game', { game_id: gameId, run_id: runId })).analysis.moves || []).map((a) => a.classification)
    const waitDone = (runId) => new Promise((resolve, reject) => {
      const off = d.on((m) => {
        if (m.event === 'analysis_done' && m.data.runId === runId) { off(); resolve(m.data) }
        if (m.event === 'analysis_error' && m.data.runId === runId) { off(); reject(new Error(JSON.stringify(m.data))) }
      })
    })
    const events = []
    d.on((m) => { if (/^analysis_(done|error|cancelled)/.test(m.event) || m.event === 'web_fatal') events.push({ event: m.event, runId: m.data && m.data.runId }) })
    const benchOf = async () => { try { const b = await d.request('web_bench', { depth: 12 }); return { nodes: b.nodes } } catch (e) { return { error: String(e.message || e) } } }
    const benchClean = await benchOf()
    // 1b: a bench straight after a cancel (engine 1's options as the aborted range left them): the same nodes as a clean one
    await d.request('analyze_game', { game_id: gameId, depth: 14 })
    await sleep(after)
    await d.request('cancel_analysis', {})
    const benchAfterCancel = await benchOf()
    // 2: cancel, depth 12, depth 14
    await d.request('analyze_game', { game_id: gameId, depth: 14 })
    await sleep(after)
    await d.request('cancel_analysis', {})
    const s12 = await d.request('analyze_game', { game_id: gameId, depth: 12 })
    await waitDone(s12.runId)
    const s14 = await d.request('analyze_game', { game_id: gameId, depth: 14 })
    await waitDone(s14.runId)
    const afterCancel = await labelsOf(s14.runId)
    // 3: replaced without a cancel
    await d.request('analyze_game', { game_id: gameId, depth: 14 })
    await sleep(after)
    const s14b = await d.request('analyze_game', { game_id: gameId, depth: 14 })
    await waitDone(s14b.runId)
    const afterReplace = await labelsOf(s14b.runId)
    // 3b: a live command on engine 1 while its range runs: refused, the review finishes and equals the reference
    const s14c = await d.request('analyze_game', { game_id: gameId, depth: 14 })
    await sleep(after)
    let during = null
    try { await d.request('web_bench', { depth: 12 }); during = 'answered' } catch (e) { during = 'refused: ' + String(e.message || e).slice(0, 120) }
    await waitDone(s14c.runId)
    const afterLive = await labelsOf(s14c.runId)
    // 4: a live command on engine 1
    let bench = null
    try { bench = await d.request('web_bench', { depth: 12 }) } catch (e) { bench = { error: String(e.message || e) } }
    return { ref: ref.labels, afterCancel, afterReplace, afterLive, during, bench, events, benchClean, benchAfterCancel }
  }, { pgn: game.pgn, after })
  out.plies = r.ref.length
  out.checks.cancelThenDepth12ThenDepth14Equal = JSON.stringify(r.afterCancel) === JSON.stringify(r.ref)
  out.checks.replacedEqual = JSON.stringify(r.afterReplace) === JSON.stringify(r.ref)
  out.checks.benchAfterCancelSameNodes = !!(r.benchClean.nodes && r.benchClean.nodes === r.benchAfterCancel.nodes)
  out.bench = { clean: r.benchClean, afterCancel: r.benchAfterCancel }
  out.checks.liveDuringRange = r.during
  out.checks.liveDuringRangeReviewEqual = JSON.stringify(r.afterLive) === JSON.stringify(r.ref)
  out.checks.benchAfter = r.bench && !r.bench.error ? 'answered' : r.bench
  out.events = r.events
  out.differ = { cancel: r.afterCancel.map((l, i) => (l !== r.ref[i] ? i : -1)).filter((i) => i >= 0),
    replace: r.afterReplace.map((l, i) => (l !== r.ref[i] ? i : -1)).filter((i) => i >= 0) }
} catch (e) {
  out.error = String(e && e.message || e)
}
await ctx.close()
server.kill()
fs.rmSync(profile, { recursive: true, force: true })
console.log(JSON.stringify(out, null, 1))
process.exit(out.error || !out.checks.benchAfterCancelSameNodes || !out.checks.cancelThenDepth12ThenDepth14Equal || !out.checks.replacedEqual || !out.checks.liveDuringRangeReviewEqual || out.checks.benchAfter !== 'answered' ? 1 : 0)
