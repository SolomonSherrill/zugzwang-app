// BRIL-6 E5: the site's relabel of the reviews a browser keeps, in a real browser, through the app's own Settings screen.
//   node tools/bril6/web_relabel.mjs --browser chromium|webkit --out <json> [--base https://<preview>] [--port 8841] [--python <python>] [--only 15]
// For a library at version 14, at 15, and at 15 without the deep_json column (tools/bril6/web_library.py):
//   1 imported (Settings -> Import) and the page reloaded at once, before the relabel begins: the new build OPENS an old library;
//   2 the page reloaded a few seconds into it: interrupted; 3 a second tab opened while the first still runs says so and takes the library over ("Use it here"); it goes on to the end;
//   4 the library downloaded and compared with the desktop's relabel of the same file: every label, accuracy, summary, version and facts version.
// Then a private window (the library in memory only): imported, relabelled in place, compared. The wait of a click (a screen switched) is timed while it runs.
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
const name = opt('--browser', 'chromium')
const port = Number(opt('--port', '8841'))
const py = opt('--python', path.join(repo, '.venv', 'bin', 'python'))
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'bril6-web-'))
const lib = (...a) => execFileSync(py, [path.join(repo, 'tools', 'bril6', 'web_library.py'), ...a], { maxBuffer: 1 << 28 }).toString()
// a server, so an origin, for each case: Playwright's WebKit keeps an origin's storage from one profile to the next
const servers = []
let APP
async function site(k) {
  if (opt('--base')) { APP = opt('--base'); return }
  const p = port + 10 * k
  const s = spawn(process.execPath, [path.join(repo, 'desktop', 'web', 'serve.mjs'), path.join(repo, 'desktop', 'web', 'public'), '--port', String(p), '--isolate'], { stdio: 'ignore' })
  servers.push(s)
  APP = `http://localhost:${p}/`
  await new Promise((r) => setTimeout(r, 800))
}
const out = { when: new Date().toISOString(), browser: name, app: opt('--base') ? 'preview' : 'local', cases: [], pageErrors: [] }
const T0 = Date.now()
const say = (...a) => console.error(((Date.now() - T0) / 1000).toFixed(1) + ' s', ...a)
const watchdog = setTimeout(() => { say('stopped: over', opt('--limit', '540'), 's'); servers.forEach((s) => s.kill()); process.exit(3) }, 1000 * Number(opt('--limit', '540')))
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

async function open(ctx, page) {
  page = page || await ctx.newPage()
  page.on('pageerror', (e) => out.pageErrors.push(String(e).slice(0, 300)))
  const t0 = Date.now()
  await page.goto(APP)
  await page.getByRole('button', { name: 'Settings' }).first().click({ timeout: 120000 })
  await page.getByTestId('settings-library').getByRole('button', { name: 'Download my library' }).waitFor({ timeout: 120000 })
  return { page, ms: Date.now() - t0 }
}
async function importFile(page, file) {
  await page.getByLabel('Library file to import').setInputFiles(file)
  const note = page.getByTestId('settings-library').locator('p.note[role=status]')
  await note.waitFor({ timeout: 120000 })
  return (await note.textContent()).trim()
}
let n = 0
async function download(page) {
  const [dl] = await Promise.all([page.waitForEvent('download', { timeout: 120000 }), page.getByTestId('settings-library').getByRole('button', { name: 'Download my library' }).click()])
  const p = path.join(tmp, `d${++n}.db`)
  await dl.saveAs(p)
  return p
}
const show = (p) => JSON.parse(lib('show', p))
async function clicks(page, ms) {
  const waits = []
  const t0 = Date.now()
  while (Date.now() - t0 < ms) {
    const t = Date.now()
    await page.getByRole('button', { name: 'Games' }).first().click()
    await page.getByRole('button', { name: 'Settings' }).first().click()
    await page.getByTestId('settings-library').getByRole('button', { name: 'Download my library' }).waitFor()
    waits.push(Date.now() - t)
    await sleep(200)
  }
  waits.sort((a, b) => a - b)
  return { n: waits.length, medianMs: waits[Math.floor(waits.length / 2)], maxMs: waits[waits.length - 1] }
}
async function untilDone(page) {
  const t0 = Date.now()
  for (;;) {
    const s = show(await download(page))
    say(JSON.stringify(s.versions), JSON.stringify(s.facts))
    if (Object.keys(s.versions).join() === String(s.code)) return { s, ms: Date.now() - t0 }
    if (Date.now() - t0 > 240000) return { s, ms: Date.now() - t0, timedOut: true }
    await sleep(3000)
  }
}
function compare(a, b) {
  const bad = []
  for (const k of ['runs', 'versions', 'accuracy', 'summary', 'integrity']) if (JSON.stringify(a[k]) !== JSON.stringify(b[k])) bad.push(k)
  const keys = new Set([...Object.keys(a.labels), ...Object.keys(b.labels)])
  const diff = [...keys].filter((k) => a.labels[k] !== b.labels[k])
  return { same: !bad.length && !diff.length, differs: bad, labels: keys.size, labelsDiffer: diff.length }
}

try {
  const wanted = [[14, 'column'], [15, 'column'], [15, 'none']].filter(([v]) => !opt('--only') || String(v) === opt('--only'))
  for (const [version, col] of wanted) {
    await site(out.cases.length)
    const file = path.join(tmp, `v${version}${col}.db`)
    lib('make', file, String(version), col)
    const desk = path.join(tmp, `desk${version}${col}.db`)
    fs.copyFileSync(file, desk)
    const before = show(file)
    lib('desk', desk)
    const want = show(desk)
    const c = { version, column: col === 'column', reviews: before.runs, labelsTheRelabelChanges: Object.keys(want.labels).filter((k) => want.labels[k] !== before.labels[k]).length }
    out.cases.push(c)
    const ctx = await pw[name].launchPersistentContext(fs.mkdtempSync(path.join(tmp, 'profile-')), { headless: true, acceptDownloads: true })
    await ctx.route((u) => !u.href.startsWith(APP), (x) => x.abort())
    await ctx.addInitScript(() => localStorage.setItem('zugzwang-welcome', 'skipped'))
    ctx.setDefaultTimeout(60000)
    say(version, col, 'open')
    const a = await open(ctx)
    say('opened')
    c.openEmptyMs = a.ms
    c.imported = await importFile(a.page, file)
    say(c.imported)
    c.openOldMs = (await open(ctx, a.page)).ms                      // the new build opens a library of an older version
    say('the old library opened')
    c.atOpen = show(await download(a.page)).versions
    c.clicksWhileItRuns = await clicks(a.page, 7000)
    say('clicks', JSON.stringify(c.clicksWhileItRuns))
    c.midway = show(await download(a.page)).versions
    say('midway', JSON.stringify(c.midway))
    await open(ctx, a.page)                                         // interrupted
    const second = await ctx.newPage()
    await second.goto(APP)                                          // a second tab: it says another tab has the library, and takes it over
    await second.getByTestId('other-tab').waitFor({ timeout: 60000 })
    say('the second tab says the library is open elsewhere')
    await second.getByRole('button', { name: 'Use it here' }).click()
    await second.getByRole('button', { name: 'Settings' }).first().click({ timeout: 120000 })
    await second.getByRole('button', { name: 'Settings' }).first().click()
    await second.getByTestId('settings-library').waitFor({ timeout: 120000 })
    c.secondTabTookOver = true
    await a.page.close()
    say('second tab open')
    const done = await untilDone(second)
    c.finishedMs = done.ms
    c.after = done.s.versions
    c.facts = done.s.facts
    c.againstDesktop = compare(done.s, want)
    await ctx.close()
    console.log(JSON.stringify(c))
    if (version === 15 && col === 'column') {
      const browser = await pw[name].launch({ headless: true })
      const p = { }
      out.privateWindow = p
      await site(9)
      const pc = await browser.newContext({ acceptDownloads: true })
      await pc.route((u) => !u.href.startsWith(APP), (x) => x.abort())
      await pc.addInitScript(() => localStorage.setItem('zugzwang-welcome', 'skipped'))
      const w = await open(pc)
      if (name === 'webkit') await w.page.getByTestId('web-memory').waitFor({ timeout: 90000 }).catch(() => {})
      p.inMemory = await w.page.getByTestId('web-memory').isVisible().catch(() => false)      // WebKit's ephemeral context is Safari's private window
      p.imported = await importFile(w.page, file)
      const d = await untilDone(w.page)
      p.finishedMs = d.ms
      p.againstDesktop = compare(d.s, want)
      await browser.close()
      console.log(JSON.stringify(p))
    }
  }
} catch (e) {
  out.error = String(e && e.stack || e).slice(0, 2000)
  console.error(out.error)
} finally {
  clearTimeout(watchdog)
  servers.forEach((s) => s.kill())
  out.serverPids = servers.map((s) => s.pid)
  fs.rmSync(tmp, { recursive: true, force: true })
}
fs.mkdirSync(path.dirname(opt('--out')), { recursive: true })
fs.writeFileSync(opt('--out'), JSON.stringify(out, null, 1) + '\n')
process.exit(out.error ? 1 : 0)
