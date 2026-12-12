// WEB-0b D (WEB.md X12): the phone test, second version. The website's core worker (Pyodide, the core) reviews one fixed public
// Lichess game (CC0, the players' names left out) at depth 14 with the lite engine, then with the full engine (Stockfish.js's full
// Stockfish 18, single-threaded, one worker), each on its own button or both in turn. Each result is saved in this page's storage
// (localStorage) the moment it finishes, and a run in progress is marked there with how far it got, so if the full engine's
// download or memory kills the tab, reopening the page shows what finished and "did not finish (the page reloaded)". Nothing is
// sent: the page fetches only its own static files; the review keeps nothing (storage in memory). WEB-0's first version was the
// lite run alone.
'use strict'
const PGN = "[Event \"Rated Blitz game\"]\n[Date \"2026.11.01\"]\n[Round \"-\"]\n[White \"?\"]\n[Black \"?\"]\n[Result \"0-1\"]\n[UTCDate \"2026.11.01\"]\n[UTCTime \"00:00:12\"]\n[WhiteElo \"2361\"]\n[BlackElo \"2369\"]\n[WhiteRatingDiff \"-6\"]\n[BlackRatingDiff \"+6\"]\n[ECO \"A13\"]\n[Opening \"English Opening: Agincourt Defense, Wimpy System\"]\n[TimeControl \"180+2\"]\n[Termination \"Normal\"]\n\n1. Nf3 d5 2. b3 Nf6 3. Bb2 e6 4. c4 c5 5. e3 Nc6 6. cxd5 Nxd5 7. Bb5 Bd7 8. O-O a6 9. Bxc6 Bxc6 10. Ne5 Rc8 11. d4 Bb5 12. Re1 f6 13. Qh5+ Ke7 14. Ng6+ hxg6 15. Qxh8 Kf7 16. Nd2 Nb4 17. Ne4 Nc2 18. Nxc5 Nxe1 19. Rxe1 Bc6 20. h3 Qa5 21. Nd3 Be4 22. Rd1 Rc2 23. Ba1 Rxa2 24. Kh2 Bxd3 25. d5 Bd6+ 26. g3 Qxd5 27. Bd4 Rxf2+ 0-1\n"
const DEPTH = 14
const KEY = 'zugzwang-phone-test-v2'
const NAMES = { lite: 'Lite engine (Stockfish 18 lite, 7 MB)', full: 'Full engine (Stockfish 18, 113 MB download once)' }
const $ = (id) => document.getElementById(id)
const saved = () => { try { return JSON.parse(localStorage.getItem(KEY) || '{}') } catch (e) { return {} } }
const save = (s) => { try { localStorage.setItem(KEY, JSON.stringify(s)) } catch (e) { /* private mode: results stay on screen only */ } }

// A run that was in progress when the page went away did not finish: said so, with how far it got
;(function recover() {
  const s = saved()
  if (s.running) {
    const r = s.running
    s[r.engine] = Object.assign({}, r, { finished: false, reloaded: true,
      error: 'did not finish (the page reloaded' + (r.stage ? ', during ' + r.stage : '') + ')' })
    delete s.running
    save(s)
  }
})()

function mb(b) { return b ? (b / 1e6).toFixed(0) + ' MB' : 'not reported' }
function secs(ms) { return ms == null ? '-' : (ms / 1000).toFixed(1) + ' s' }
function device() {
  const n = navigator
  return [n.platform || '', 'screen ' + screen.width + 'x' + screen.height + ' @' + (window.devicePixelRatio || 1) + 'x',
    'cores ' + (n.hardwareConcurrency || '?'), n.deviceMemory ? 'memory ' + n.deviceMemory + ' GB (as reported)' : ''].filter(Boolean).join(', ')
}
function describe(engine, r) {
  if (!r) return NAMES[engine] + ': not run'
  const lines = [NAMES[engine] + ': ' + (r.finished ? 'finished' : r.reloaded ? r.error : 'failed' + (r.error ? ' (' + r.error + ')' : ''))]
  if (engine === 'full') {
    const d = r.download
    lines.push('  download: ' + (d ? (d.fromCache ? 'none (kept from an earlier visit), read in ' + secs(d.ms)
      : mb(d.bytes) + ' in ' + secs(d.ms)) : (r.downloadProgress ? 'stopped at ' + r.downloadProgress : '-')))
  }
  lines.push('  load (until ready' + (engine === 'full' ? ', the download included' : '') + '): ' + secs(r.loadMs))
  lines.push('  review at depth ' + DEPTH + ': ' + secs(r.reviewMs) + ', ' + (r.plies || 0) + (r.total ? ' of ' + r.total : '') + ' moves')
  const p = r.peak || {}
  lines.push('  peak memory: Pyodide ' + mb(p.pyodideWasm) + ', engine ' + mb(p.engineWasm) + ', JS heap ' + mb(p.jsHeap))
  return lines.join('\n')
}
function report() {
  const s = saved()
  const text = ['WEB-0b phone test (' + new Date().toISOString() + ')', describe('lite', s.lite), describe('full', s.full),
    'browser: ' + navigator.userAgent, 'device: ' + device(),
    'build: Pyodide ' + ((s.full && s.full.pyodide) || (s.lite && s.lite.pyodide) || '?') + ', Stockfish.js 18.0.8'].join('\n')
  $('out').textContent = text
  $('copy').disabled = false
  return text
}

let busy = false
function setButtons() { for (const b of ['lite', 'full', 'both']) $(b).disabled = busy }

function run(engine) {
  return new Promise((resolve) => {
    const s0 = saved()
    const rec = { engine, startedAt: new Date().toISOString(), stage: 'loading', finished: false, peak: { pyodideWasm: 0, engineWasm: 0, jsHeap: 0 } }
    s0.running = rec
    delete s0[engine]
    save(s0)
    const mark = (patch) => { Object.assign(rec, patch); const s = saved(); s.running = rec; save(s) }
    const t0 = performance.now()
    let reviewStart = null
    const status = (t) => { $('status').textContent = NAMES[engine].split(' (')[0] + ': ' + t }
    const worker = new Worker('core.worker.js?storage=memory' + (engine === 'full' ? '&engine=full' : ''), { type: 'module' })
    let nextId = 1
    const pending = new Map()
    const request = (method, params) => new Promise((res, rej) => { const id = nextId++; pending.set(id, { res, rej }); worker.postMessage({ id, method, params: params || {} }) })
    let memTimer = null
    let lastMark = 0
    let ended = false
    const end = (patch) => {
      if (ended) return
      ended = true
      clearInterval(memTimer)
      Object.assign(rec, patch)
      const s = saved()
      delete s.running
      s[engine] = rec
      save(s)                                        // kept the moment it ends
      report()
      if (rec.finished) {
        // one last memory reading, then the worker goes (its memory freed before the next engine starts)
        worker.postMessage({ webMemory: true })
        setTimeout(() => { worker.terminate(); const s2 = saved(); if (s2[engine]) { s2[engine].peak = rec.peak; save(s2) } report(); resolve(rec) }, 300)
      } else {
        worker.terminate()
        resolve(rec)
      }
    }
    worker.onerror = (e) => end({ finished: false, error: 'worker: ' + (e.message || e) })
    worker.onmessage = (e) => {
      const m = e.data
      if (m.id != null && pending.has(m.id)) { const p = pending.get(m.id); pending.delete(m.id); if (m.error) p.rej(new Error(m.error.message || String(m.error))); else p.res(m.result); return }
      if (m.event === 'web_progress' && m.data.stage !== 'download') status('loading (' + m.data.stage + ')')
      if (m.event === 'web_fatal') end({ finished: false, error: m.data.message })
      if (m.event === 'web_memory') for (const k of Object.keys(rec.peak)) if (m.data[k] != null) rec.peak[k] = Math.max(rec.peak[k], m.data[k])
      if (m.event === 'web_ready') {
        mark({ loadMs: performance.now() - t0, pyodide: m.data.pyodide, stage: 'review' })
        go()
      }
      if (m.event === 'analysis_ply' && m.data) {
        rec.plies = Math.max(rec.plies || 0, m.data.ply + 1)
        rec.total = m.data.total || rec.total
        if (rec.total) $('bar').style.width = Math.round(100 * rec.plies / rec.total) + '%'
        status('reviewing, move ' + rec.plies + (rec.total ? ' of ' + rec.total : '') + ', ' + ((performance.now() - reviewStart) / 1000).toFixed(0) + ' s')
        if (performance.now() - lastMark > 2000) { lastMark = performance.now(); mark({ reviewMs: performance.now() - reviewStart }) }
      }
      if (m.event === 'analysis_done') {
        // saved at once (X12: the moment it finishes); the memory's last reading, if it comes, is added to the saved result
        const ms = performance.now() - reviewStart
        $('bar').style.width = '100%'
        status('finished in ' + secs(ms))
        end({ finished: true, reviewMs: ms, stage: null })
      }
      if (m.event === 'analysis_error') end({ finished: false, error: (m.data && m.data.message) || 'analysis failed' })
    }
    async function go() {
      memTimer = setInterval(() => worker.postMessage({ webMemory: true }), 1000)
      try {
        const imp = await request('import_pgn', { pgn: PGN })
        reviewStart = performance.now()
        await request('analyze_game', { game_id: imp.gameId, depth: DEPTH })
      } catch (err) { end({ finished: false, error: String(err && err.message || err) }) }
    }
    $('bar').style.width = '0'
    if (engine === 'full') {
      mark({ stage: 'download' })
      status('downloading…')
      self.zugzwangEngineStore.load('stockfish-18-single', {
        onProgress: (p) => {
          const pc = Math.round(100 * p.loaded / p.total)
          $('bar').style.width = pc + '%'
          status(p.cached ? 'reading the kept engine…' : 'downloading ' + mb(p.loaded) + ' of ' + mb(p.total))
          if (performance.now() - lastMark > 1000) { lastMark = performance.now(); mark({ downloadProgress: mb(p.loaded) + ' of ' + mb(p.total) }) }
        },
      }).then((r) => {
        delete rec.downloadProgress
        mark({ download: { fromCache: r.fromCache, bytes: r.downloadedBytes, ms: r.ms }, stage: 'loading' })
        status('loading…')
        worker.postMessage({ webEngineBinary: r.bytes.buffer, download: rec.download }, [r.bytes.buffer])
      }, (err) => end({ finished: false, error: 'download: ' + (err && err.message || err) }))
    }
  })
}

async function start(engines) {
  busy = true
  setButtons()
  for (const e of engines) await run(e)
  busy = false
  setButtons()
  $('status').textContent = 'Done. Tap Copy results.'
}
$('lite').onclick = () => start(['lite'])
$('full').onclick = () => start(['full'])
$('both').onclick = () => start(['lite', 'full'])
$('copy').onclick = async () => {
  const text = report()
  try { await navigator.clipboard.writeText(text); $('copy').textContent = 'Copied' } catch (e) {
    const r = document.createRange(); r.selectNodeContents($('out')); const s = getSelection(); s.removeAllRanges(); s.addRange(r)
    $('copy').textContent = 'Selected: copy it'
  }
}
$('clear').onclick = async () => {
  localStorage.removeItem(KEY)
  await self.zugzwangEngineStore.forget()
  $('status').textContent = 'Cleared: the saved results and the kept full engine.'
  report()
}
self.zugzwangEngineStore.has('stockfish-18-single').then((kept) => { $('kept').textContent = kept ? 'The full engine is already kept in this browser (no download).' : '' })
report()
$('status').textContent = 'Ready. Tap a button.'
setButtons()
// for the headless check (tools/web0b/phone_check.mjs)
window.phone = { start, saved, report }
