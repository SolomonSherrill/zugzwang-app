// REAL-FIX B1 (WEB.md RF1): the phone test page. The main thread runs the f64 module and SQLite in memory (no OPFS on a page's main
// thread), its worker (realfix.worker.js) the site's worker setup; the results are shown, kept in this browser (localStorage) and
// copied as text by "Copy results". ?n= sets the repetitions (2000 by default), ?b= the build (as the site's pages pass it).
import { PAGE_VERSION, Rows, runF64, runSqlite, deviceLine } from './checks.mjs'
const params = new URLSearchParams(location.search)
const N = Number(params.get('n')) || 2000
const $ = (id) => document.getElementById(id)
const KEY = 'realfix-phone-results'
let text = ''

async function siteBuild() {
  try { return (await (await fetch('../version.json', { cache: 'no-store' })).json()).build || '?' } catch { return '?' }
}

async function mainThread() {
  const rows = new Rows('main')
  await runF64(rows, N * 5)
  globalThis.sqlite3ApiConfig = { disable: { vfs: { opfs: true, 'opfs-vfs': true, 'opfs-wl': true } } }
  const { default: init } = await import('../sqlite/index.mjs')
  await import('../sqlite/sqlApi.js')
  const sqlite3 = await init({ print: () => {}, printErr: () => {} })
  const db = new sqlite3.oo1.DB(':memory:', 'c')
  const api = globalThis.makeSqlApi(sqlite3, () => db)
  api.__id = api.open('x')
  await runSqlite(rows, sqlite3, db, 'memory', N, api)
  db.close()
  return rows.rows
}

function inWorker(build) {
  return new Promise((resolve) => {
    const w = new Worker('realfix.worker.js?n=' + N + (build ? '&b=' + encodeURIComponent(build) : ''), { type: 'module' })
    w.onmessage = (e) => {
      if (e.data.step) $('status').textContent = 'Running: ' + e.data.step + '…'
      if (e.data.done) { w.terminate(); resolve(e.data) }
    }
    w.onerror = (e) => { w.terminate(); resolve({ rows: [], info: {}, error: 'the worker failed: ' + (e.message || e) }) }
  })
}

function render(r) {
  const all = r.rows
  const ran = all.filter((x) => !x.skipped)
  const failed = ran.filter((x) => !x.pass)
  const lines = []
  lines.push('REAL-FIX phone test (' + PAGE_VERSION + '), ' + r.when)
  lines.push('device: ' + r.device.device + '; ' + (r.device.os || '?') + '; browser: ' + r.device.browser + '; screen ' + r.device.screen)
  lines.push('user agent: ' + r.device.ua)
  lines.push('site build ' + r.build + '; SQLite ' + (r.info.sqlite || '?') + '; Pyodide ' + (r.info.pyodide || '?') + '; the site\'s reader: ' +
    (r.info.reader || '?') + '; isolated: ' + r.info.isolated + '; repetitions ' + N + '; ' + r.ms + ' ms')
  lines.push('RESULT: ' + (failed.length ? 'FAIL, ' + failed.length + ' of ' + ran.length + ' rows' : 'all ' + ran.length + ' rows pass') +
    (all.length - ran.length ? '; ' + (all.length - ran.length) + ' skipped' : '') + (r.error ? '; error: ' + r.error : ''))
  lines.push('')
  for (const x of all) {
    const head = x.where + ' | ' + x.db + ' | ' + x.write + ' | ' + x.read + ' | '
    if (x.skipped) { lines.push(head + 'SKIPPED: ' + x.skipped); continue }
    lines.push(head + (x.pass ? 'pass' : 'FAIL') + ' (' + x.values + ' values, ' + x.reads + ' reads)')
    for (const b of x.bad) lines.push('    ' + b.value + ': want ' + b.want + ', read ' + b.got + ' (' + b.badReads + ' bad reads, first at ' + b.firstAt + ')')
  }
  text = lines.join('\n')
  $('out').textContent = text
  $('verdict').textContent = failed.length ? 'Done: ' + failed.length + ' of ' + ran.length + ' checks FAILED' : 'Done: all ' + ran.length + ' checks pass'
  $('verdict').className = failed.length ? 'bad' : 'ok'
  $('status').textContent = 'Done.'
  $('copy').disabled = false
  $('again').disabled = false
  $('longer').disabled = false
  self.realfixResult = { rows: all, failed: failed.length, ran: ran.length, info: r.info, error: r.error || null, device: r.device, text }
}

async function run() {
  $('copy').disabled = true
  $('again').disabled = true
  $('longer').disabled = true
  const device = deviceLine(navigator, screen)
  $('device').textContent = device.device + ', ' + (device.os ? device.os + ', ' : '') + device.browser
  const t0 = performance.now()
  const build = await siteBuild()
  $('status').textContent = 'Running: this page\'s own checks…'
  let rows = [], err = null
  try { rows = await mainThread() } catch (e) { err = 'main thread: ' + (e && e.stack || e) }
  $('status').textContent = 'Running: the worker…'
  const w = await inWorker(build)
  const r = { when: new Date().toISOString(), device, build, info: w.info || {}, rows: rows.concat(w.rows || []),
    error: [err, w.error].filter(Boolean).join('; ') || null, ms: Math.round(performance.now() - t0) }
  try { localStorage.setItem(KEY, JSON.stringify(r)) } catch { /* private browsing: shown, not kept */ }
  render(r)
}

$('copy').onclick = async () => {
  try { await navigator.clipboard.writeText(text); $('copy').textContent = 'Copied' } catch {
    const ta = document.createElement('textarea'); ta.value = text; document.body.appendChild(ta); ta.select()
    document.execCommand('copy'); ta.remove(); $('copy').textContent = 'Copied'
  }
  setTimeout(() => { $('copy').textContent = 'Copy results' }, 2000)
}
$('again').onclick = () => run()
$('longer').onclick = () => { location.search = '?n=' + N * 10 }
run()
