// ACC-FIX B1 (WEB.md AF2): the owner's path in the site's own UI, headless, phone size with touch (390 x 844, isMobile), in Chromium
// and WebKit, on a built site served cross-origin isolated as Pages serves it: a library brought in through Settings (the made-up
// game, not reviewed), Games -> the game -> "Review this game" (the engine's download sheet answered), the review to its end, then the
// summary's two accuracies as the screen shows them, beside what the core worker bound to SQLite and read back (self.zugzwangSql.run
// wrapped), the RPC's get_game, and the database file. --lib2 also imports a library reviewed on the desktop and reads its summary
// (the import path's REAL values). Every request off this machine refused (routes and a dead proxy, WebKit's workers included).
//
//   node tools/accfix/ui_trace.mjs --root desktop/web/public --lib <noreview.db> [--lib2 <reviewed.db>] --out <dir> [--engines ...]
//        [--jsc 'opt=v,...'] (WebKit: JavaScriptCore options through __XPC_JSC_<opt>) [--expect 84.5,67.3] [--no-review]
// ACC-FIX C4: --expect names the two accuracies the screen must show (White's, Black's: the desktop's core's, B3), after the review
// and for every game of --lib2 (a library holding a bad value is repaired as it comes in); the run exits 1 on any other text. The
// report line the guard offers is recorded with the report's text.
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
const pw = require(path.join(repo, 'desktop', 'node_modules', 'playwright', 'index.js'))
const root = path.resolve(opt('--root', path.join(repo, 'desktop', 'web', 'public')))
const outDir = path.resolve(opt('--out'))
const lib = path.resolve(opt('--lib'))
const lib2 = opt('--lib2', '') ? path.resolve(opt('--lib2')) : ''
const engines = opt('--engines', 'chromium,webkit').split(',')
const jsc = opt('--jsc', '')
const xpc = Object.fromEntries(jsc ? jsc.split(',').map((kv) => { const [k, v] = kv.split('='); return ['__XPC_JSC_' + k, v] }) : [])
const tag = jsc ? '-jsc-' + jsc.replace(/[^A-Za-z0-9]+/g, '_') : ''
fs.mkdirSync(outDir, { recursive: true })
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const out = { when: new Date().toISOString(), root, jsc, serverPids: [], runs: [] }
const save = () => fs.writeFileSync(path.join(outDir, 'ui-trace-' + engines.join('-') + tag + '.json'), JSON.stringify(out, null, 1))
const say = (s) => console.log(new Date().toISOString().slice(11, 19) + ' ' + s)

const HOOK = () => {
  if (self.__accfix) return 'already'
  const api = self.zugzwangSql
  if (!api) return 'no sql api'
  self.__accfix = []
  const orig = api.run.bind(api)
  api.run = (id, sql, params) => {
    const res = orig(id, sql, params)
    if (/accuracy/i.test(sql) && !/^\s*(PRAGMA|CREATE|ALTER)/i.test(sql)) {
      const accCols = res[0].map((c, i) => [c, i]).filter(([c]) => /accuracy|^wa$|^ba$/i.test(c))
      self.__accfix.push({ sql: sql.replace(/\s+/g, ' ').slice(0, 160),
        params: Array.isArray(params) ? params.filter((v) => typeof v === 'number').slice(0, 6) : null,
        read: res[1].slice(0, 3).map((row, r) => accCols.map(([c, i]) => [c, row[i], Array.isArray(res[2][r]) || res[2][r] == null ? +(res[2][r] || []).includes(i) : (res[2][r] >> i) & 1])) })
      if (self.__accfix.length > 400) self.__accfix.splice(0, 100)
    }
    return res
  }
  return 'hooked'
}
async function hook(page) {
  for (let i = 0; i < 120; i++) {
    const w = page.workers().find((x) => /core[.-]worker/.test(x.url()))
    if (w) { const r = await w.evaluate(HOOK).catch((e) => 'err ' + e); if (r === 'hooked' || r === 'already') return { w, r } }
    await sleep(500)
  }
  return { w: null, r: 'no worker' }
}
async function nav(page, label) {
  await sleep(500)
  const tabs = page.getByTestId('phone-tabs')
  if (await tabs.isVisible().catch(() => false)) await tabs.getByRole('button', { name: label }).click()
  else await page.getByRole('navigation', { name: 'Sidebar' }).getByRole('button', { name: new RegExp('^' + label) }).first().click()
  await sleep(1200)
}
async function importLibrary(page, file) {
  await page.setViewportSize({ width: 1440, height: 940 })
  await sleep(500)
  await nav(page, 'Settings')
  await page.getByTestId('settings-library').waitFor({ timeout: 120000 })
  await page.getByLabel('Library file to import').setInputFiles(file)
  await page.getByTestId('settings-library').locator('p.note[role=status]').waitFor({ timeout: 120000 })
  const t = (await page.getByTestId('settings-library').locator('p.note[role=status]').textContent()).trim()
  await sleep(1500)
  await page.setViewportSize({ width: 390, height: 844 })
  await sleep(800)
  return t
}
const noReview = args.includes('--no-review')
async function readGames(page) {
  await nav(page, 'Games')
  const rows = page.locator('[data-game-id]')
  const got = []
  const n = await rows.count()
  for (let i = 0; i < n; i++) {
    await rows.nth(i).click()
    await page.getByTestId('phone-review').waitFor({ timeout: 30000 })
    await sleep(2500)
    got.push({ row: i, screen: await readSummary(page), report: await readReport(page) })
    await page.getByRole('button', { name: 'Back to Games' }).click()
    await sleep(1500)
  }
  return got
}
const expect = opt('--expect', '') ? opt('--expect').split(',') : null
// the report the guard asked for, if any: the line, then its text (the dialog "Send a report" opens), then the dialog closed
async function readReport(page) {
  const line = page.getByTestId('report-line')
  if (!(await line.isVisible().catch(() => false))) return null
  await line.getByRole('button').first().click()
  await sleep(800)
  const text = await page.getByRole('dialog').first().textContent().catch(() => null)
  await page.keyboard.press('Escape').catch(() => {})
  await sleep(400)
  await page.getByTestId('report-line').getByRole('button', { name: 'Dismiss' }).click().catch(() => {})
  const at = text ? text.indexOf('ACC-FIX') : -1
  return { line: true, text: at >= 0 ? text.slice(at, at + 400) : (text || '').slice(0, 400) }
}
const readSummary = (page) => page.evaluate(() => {
  const s = document.querySelector('[data-testid="phone-summary"]')
  if (!s) return null
  return [...s.querySelectorAll('.acc')].map((a) => ({ name: a.querySelector('.nm')?.textContent?.trim(), accuracy: a.querySelector('.av')?.textContent?.trim() }))
})

// ACC-FIX D: --url walks a preview deployment instead of a local build: only https://<name>.zugzwang-site.pages.dev, never the live
// site; every other host refused (the route, and the dead proxy bypassed for the preview's host alone)
const url = opt('--url', '')
if (url && !/^https:\/\/[a-z0-9-]+\.zugzwang-site\.pages\.dev\/?$/.test(url)) throw new Error('--url takes a preview of zugzwang-site only: ' + url)
out.url = url || null
let nextPort = 20000 + Math.floor(Math.random() * 20000)
for (const engine of engines) {
  const p = nextPort++
  const server = url ? null : spawn(process.execPath, [path.join(repo, 'desktop', 'web', 'serve.mjs'), root, '--port', String(p), '--isolate'], { stdio: 'ignore' })
  if (server) out.serverPids.push(server.pid)
  const APP = url ? url.replace(/\/$/, '') + '/' : 'http://localhost:' + p
  const bypass = url ? new URL(url).hostname : 'localhost,127.0.0.1'
  if (server) await sleep(800)
  const run = { engine, errors: [], pageErrors: [] }
  out.runs.push(run)
  const prof = fs.mkdtempSync(path.join(os.tmpdir(), 'accfix-ui-' + engine + '-'))
  const ctx = await pw[engine].launchPersistentContext(prof, { headless: true, viewport: { width: 390, height: 844 }, deviceScaleFactor: 1,
    hasTouch: true, isMobile: true, serviceWorkers: 'allow', proxy: { server: 'http://127.0.0.1:9', bypass },
    ...(engine === 'webkit' && jsc ? { env: { ...process.env, ...xpc } } : {}) })
  run.offMachine = []
  await ctx.route((u) => !u.href.startsWith(APP), (r) => { run.offMachine.push(r.request().url()); return r.abort() })
  try {
    const page = await ctx.newPage()
    page.on('pageerror', (e) => run.pageErrors.push(String(e).slice(0, 300)))
    await page.goto(APP)
    await page.waitForLoadState('load')
    await sleep(2000)
    const h = await hook(page)
    run.hook = h.r
    say(engine + ' hooked: ' + h.r)
    run.import = await importLibrary(page, lib)
    say(engine + ' imported: ' + run.import)
    if (noReview) {
      // C4: a reviewed library brought into a fresh browser (one holding a bad value is repaired as it comes in): each game's
      // summary as the screen shows it, and the report the guard asked for
      run.lib2 = await readGames(page)
      say(engine + ' library ' + JSON.stringify(run.lib2))
      continue
    }
    await nav(page, 'Games')
    await page.locator('[data-game-id]').first().click()
    await page.getByTestId('phone-review').waitFor({ timeout: 30000 })
    await sleep(1500)
    const t0 = Date.now()
    await page.getByRole('button', { name: 'Review this game' }).click()
    const sheet = page.getByTestId('phone-review-sheet')
    if (await sheet.waitFor({ timeout: 8000 }).then(() => true).catch(() => false)) await sheet.getByRole('button', { name: 'Download and review' }).click()
    await page.getByTestId('phone-reviewing').waitFor({ timeout: 120000 })
    say(engine + ' reviewing')
    await page.getByTestId('phone-reviewing').waitFor({ state: 'detached', timeout: 1500000 })
    run.seconds = (Date.now() - t0) / 1000
    await page.getByTestId('phone-summary').waitFor({ timeout: 60000 })
    await sleep(2000)
    run.screen = await readSummary(page)
    await page.screenshot({ path: path.join(outDir, 'ui-' + engine + tag + '-summary.png') })
    run.statements = h.w ? await h.w.evaluate(() => self.__accfix.slice(-40)) : null
    say(engine + ' screen ' + JSON.stringify(run.screen))
    if (lib2) {
      run.import2 = await importLibrary(page, lib2)
      run.lib2 = await readGames(page)
      say(engine + ' lib2 ' + JSON.stringify(run.lib2))
    }
  } catch (e) {
    run.errors.push(String(e && e.stack || e).slice(0, 1500))
    say(engine + ' error ' + String(e).slice(0, 300))
  } finally {
    await ctx.close().catch(() => {})
    server?.kill()
    fs.rmSync(prof, { recursive: true, force: true })
    save()
  }
}
const shown = (s) => (s || []).map((a) => a.accuracy).join(',')
for (const r of out.runs) {
  r.pass = !expect || (!r.errors.length
    && (noReview || shown(r.screen) === expect.join(',')) && (r.lib2 || []).every((g) => shown(g.screen) === expect.join(',')))
}
save()
console.log(JSON.stringify(out.runs.map((r) => ({ engine: r.engine, pass: r.pass, screen: r.screen, lib2: r.lib2, seconds: r.seconds, errors: r.errors, off: r.offMachine.length }))))
if (expect && out.runs.some((r) => !r.pass)) process.exitCode = 1
