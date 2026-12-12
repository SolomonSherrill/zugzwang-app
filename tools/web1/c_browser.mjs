// WEB-1 C (WEB.md Y7): the stepped runners on the site's own path, in a headless browser against the live Lichess and Chess.com
// APIs with public accounts (never the owner's): Settings' username check; on each site a first sync (the whole history), then
// again (from the newest game of the first, less a day); a request every 250 ms
// during the syncs (a click's wait, B1's method); the coach's overview after a sync; puzzles on demand from the site's files;
// and "Review several…" on the full engine.
//
//   node tools/web1/c_browser.mjs --out <result.json> [--lichess thibault] [--chesscom chesscom] [--port 8831] [--root desktop/web/public]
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
const LI = opt('--lichess', 'chessbrah')
const CC = opt('--chesscom', 'chesscom')
const port = Number(opt('--port', '8831'))
const root = opt('--root', path.join(repo, 'desktop', 'web', 'public'))
const logFile = path.join(os.tmpdir(), 'web1-c-serve-' + process.pid + '.log')
const server = spawn(process.execPath, [path.join(repo, 'desktop', 'web', 'serve.mjs'), root, '--port', String(port), '--log', logFile, '--isolate'], { stdio: 'ignore' })
await new Promise((r) => setTimeout(r, 800))
// a desktop Chrome's agent string: Chess.com's edge turns away "HeadlessChrome" (a visitor's browser is not headless)
const UA = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
const out = { when: new Date().toISOString(), serverPid: server.pid, accounts: { lichess: LI, chesscom: CC }, userAgent: UA }
let browser
try {
  browser = await pw.chromium.launch({ headless: true })
  const page = await (await browser.newContext({ userAgent: UA })).newPage()
  await page.goto(`http://localhost:${port}/dev.html?storage=memory`)
  out.ready = await page.evaluate(() => window.dev.ready)

  // a sync, with a sync_status request every 250 ms while it runs: the longest wait
  const sync = (params) => page.evaluate(async (params) => {
    const ev = []
    const t0 = performance.now()
    const waits = []
    let stop = false
    const ticker = (async () => {
      while (!stop) {
        const a = performance.now()
        await window.dev.request('sync_status', {})
        waits.push(performance.now() - a)
        await new Promise((r) => setTimeout(r, 250))
      }
    })()
    const done = new Promise((resolve) => {
      const off = window.dev.on((m) => {
        if (m.event && (m.event.startsWith('sync_') || m.event === 'coach_updated')) ev.push({ event: m.event, data: m.data, ms: performance.now() - t0 })
        if (m.event === 'sync_finished') { off(); resolve() }
      })
    })
    const started = await window.dev.request('start_sync', params)
    await done
    stop = true
    await ticker
    await new Promise((r) => setTimeout(r, 1500))           // the coach's overview, built after the sync
    waits.sort((a, b) => a - b)
    return { started, seconds: (performance.now() - t0) / 1000, events: ev, waits: { n: waits.length,
      median: waits[Math.floor(waits.length / 2)] || 0, max: waits[waits.length - 1] || 0 } }
  }, params)

  out.usernames = await page.evaluate(async ([li]) => {
    const t0 = performance.now()
    const r = await window.dev.request('check_usernames', { lichess: li, chesscom: 'zz-no-such-user-zz9q' })
    return { ms: performance.now() - t0, result: r }
  }, [LI])
  console.log('usernames', JSON.stringify(out.usernames))

  // Lichess: the first sync (the whole history), then again (from the newest game of that one, less a day)
  out.lichess = await sync({ lichess: LI })
  console.log('lichess', out.lichess.seconds.toFixed(1), 's', JSON.stringify(out.lichess.waits), JSON.stringify(out.lichess.events.filter((e) => e.event === 'sync_done' || e.event === 'sync_error').map((e) => e.data)))
  out.lichessAgain = await sync({ lichess: LI })
  console.log('lichess again', out.lichessAgain.seconds.toFixed(1), 's', JSON.stringify(out.lichessAgain.events.filter((e) => e.event === 'sync_done' || e.event === 'sync_error' || (e.event === 'sync_progress' && e.data.since)).map((e) => e.data)))

  out.chesscomFull = await sync({ chesscom: CC })
  console.log('chesscom full', out.chesscomFull.seconds.toFixed(1), 's', JSON.stringify(out.chesscomFull.waits), JSON.stringify(out.chesscomFull.events.filter((e) => e.event === 'sync_done' || e.event === 'sync_error').map((e) => e.data)))
  out.chesscomAgain = await sync({ chesscom: CC })
  console.log('chesscom again', out.chesscomAgain.seconds.toFixed(1), 's', JSON.stringify(out.chesscomAgain.events.filter((e) => e.event === 'sync_done' || e.event === 'sync_error' || (e.event === 'sync_progress' && e.data.since)).map((e) => e.data)))
  out.games = await page.evaluate(async () => {
    const r = await window.dev.request('sync_status', {})
    return { lichess: r.lichess.synced, chesscom: r.chesscom.synced }
  })
  out.coach = await page.evaluate(async () => window.dev.request('coach_overview', {}))
  out.coach = { games: out.coach.games, focus: (out.coach.focus || []).length, keys: Object.keys(out.coach) }

  out.puzzles = await page.evaluate(async () => {
    const st = await window.dev.request('puzzle_status', {})
    const t0 = performance.now()
    const a = await window.dev.request('next_puzzles', { target_rating: 1500, rating_range: 100, limit: 10 })
    const t1 = performance.now()
    const b = await window.dev.request('next_puzzles', { target_rating: 1500, rating_range: 100, limit: 10 })
    const t2 = performance.now()
    const c = await window.dev.request('next_puzzles', { target_rating: 1500, rating_range: 100, themes: ['mateIn2'], limit: 10 })
    const t3 = performance.now()
    const n = await window.dev.request('count_theme_puzzles', { themes: ['mateIn2'], rating_range: 100 })
    return { status: { imported: st.imported, count: st.count, source: st.source, sourceDate: st.sourceDate },
      first: { n: a.puzzles.length, ms: t1 - t0, ids: a.puzzles.map((p) => p.id) }, again: { n: b.puzzles.length, ms: t2 - t1 },
      mateIn2: { n: c.puzzles.length, ms: t3 - t2, all: c.puzzles.every((p) => p.themes.includes('mateIn2')), ids: c.puzzles.map((p) => p.id) },
      countMateIn2AtDefaultRating: n.count }
  })
  console.log('puzzles', JSON.stringify(out.puzzles))

  // "Review several…": two of the Chess.com games, on the full engine
  out.engine = await page.evaluate(() => new Promise((resolve, reject) => {
    const off = window.dev.on((m) => {
      if (m.event !== 'web_engine') return
      if (m.data.state === 'ready') { off(); resolve(m.data) }
      if (m.data.state === 'failed' || m.data.state === 'book-failed') { off(); reject(new Error(JSON.stringify(m.data))) }
    })
    window.dev.raw({ webEngineLoad: { kind: 'full' } })
  }))
  out.reviewSeveral = await page.evaluate(async () => {
    const t0 = performance.now()
    const ev = []
    window.__coach = []
    window.dev.on((m) => { if (m.event === 'coach_progress' || m.event === 'coach_updated') window.__coach.push({ event: m.event, data: m.data, ms: performance.now() - t0 }) })
    const done = new Promise((resolve) => {
      const off = window.dev.on((m) => {
        if (m.event && m.event.startsWith('sync_')) ev.push({ event: m.event, data: m.data })
        if (m.event === 'sync_finished') { off(); resolve() }
      })
    })
    const started = await window.dev.request('analyze_pending', { source: 'chesscom', count: 2 })
    await done
    const games = await window.dev.request('list_games', { limit: 500 })
    return { started, seconds: (performance.now() - t0) / 1000, events: ev.filter((e) => e.event !== 'sync_progress' || e.data.done === e.data.total),
      analysedNow: (games.games || []).filter((g) => g.source === 'chesscom' && g.analyzed).length }
  })
  console.log('review several', out.reviewSeveral.seconds.toFixed(1), 's', JSON.stringify(out.reviewSeveral.events.map((e) => [e.event, e.data])))
  // the coach's scan of the new runs (its null searches on the engine), then the overview and Practice
  out.coachAfterReviews = await page.evaluate(async () => {
    const t0 = performance.now()
    while (!window.__coach.some((e) => e.event === 'coach_progress' && e.data.finished) && performance.now() - t0 < 120000) await new Promise((r) => setTimeout(r, 250))
    await new Promise((r) => setTimeout(r, 1000))
    const ov = await window.dev.request('coach_overview', {})
    const pr = await window.dev.request('practice_status', {})
    return { events: window.__coach, overview: { status: ov.status, games: ov.games, focus: (ov.focus || []).length }, practice: pr }
  })
  console.log('coach', JSON.stringify(out.coachAfterReviews))
} finally {
  if (browser) await browser.close()
  server.kill()
}
fs.writeFileSync(opt('--out'), JSON.stringify(out, null, 1))
