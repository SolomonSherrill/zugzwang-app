// WEB-1b B3 (WEB.md "WEB-1b", Z1): a tab on an old build after a deploy, measured across two real preview deployments on one
// branch alias of zugzwang-site (never production). The first build is deployed, a tab opens it (a library imported, the service
// worker controlling it), the second build is deployed, and the old tab is watched: a file of its build fetched, its core worker
// restarted, a Review started, the new service worker's activation, the update rule's check; then a reload.
//
//   CLOUDFLARE_API_TOKEN=… node tools/web1b/b3_update.mjs --first <site folder> --second <site folder> --branch web1b-b3 --out <json>
//        [--python .venv/bin/python] [--busy]
import { execFileSync } from 'node:child_process'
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
const py = opt('--python', path.join(repo, '.venv', 'bin', 'python'))
const branch = opt('--branch', 'web1b-b3')
if (['main', 'production'].includes(branch)) throw new Error('previews only')
const BASE = 'https://' + branch + '.zugzwang-site.pages.dev/'
const busy = args.includes('--busy')
// --no-sw-update: the old tab's check runs before the browser has replaced the old service worker (the checker's round 1, finding 1)
const noSwUpdate = args.includes('--no-sw-update') || args.includes('--transition')
// --transition: the first build is today's (before WEB-1b), the old tab is reloaded at once after the deploy (its build has no
// update rule), with the old service worker still in control: which core does the reloaded page start?
const transition = args.includes('--transition')
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'web1b-b3-'))
const fixture = path.join(tmp, 'fixture', 'zugzwang.db')
const out = { when: new Date().toISOString(), base: BASE, busy, steps: [] }
out.fixture = JSON.parse(execFileSync(py, [path.join(repo, 'tools', 'web1', 'd_library_fixture.py'), 'make', fixture]).toString())
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const step = (name, data) => { out.steps.push(Object.assign({ name, at: new Date().toISOString() }, data)); console.error(name, JSON.stringify(data).slice(0, 300)) }

function deploy(folder) {
  const pub = path.join(repo, 'desktop', 'web', 'public')
  fs.rmSync(pub, { recursive: true, force: true })
  execFileSync('cp', ['-cR', folder, pub])
  const t0 = Date.now()
  const o = execFileSync(py, [path.join(repo, 'tools', 'web1', 'deploy_site.py'), '--preview', branch], { cwd: repo, env: process.env }).toString()
  const last = JSON.parse(o.trim().split('\n').pop())
  return { folder, ms: Date.now() - t0, exit: last.exit, urls: last.urls }
}
async function waitBuild(want, ms = 120000) {
  const t0 = Date.now()
  while (Date.now() - t0 < ms) {
    try {
      const r = await fetch(BASE + 'version.json?t=' + Date.now(), { cache: 'no-store' })
      const t = await r.text()
      const b = r.headers.get('content-type')?.includes('json') ? JSON.parse(t).build : null
      const idx = await (await fetch(BASE + '?t=' + Date.now())).text()
      const m = /assets\/(index-[A-Za-z0-9_-]+\.js)/.exec(idx)
      if (want(b, m && m[1])) return { build: b, entry: m && m[1], ms: Date.now() - t0 }
    } catch (e) { /* not yet */ }
    await sleep(2000)
  }
  return { timeout: true }
}

const INIT = () => {
  try { if (!localStorage.getItem('zugzwang-welcome')) localStorage.setItem('zugzwang-welcome', 'skipped') } catch (e) {}
  const zz = (window.__zz = { workers: [], ev: [], t0: Date.now() })
  const W = window.Worker
  window.Worker = class extends W {
    constructor(u, o) {
      super(u, o)
      if (/core[.-]worker/.test(String(u))) {
        zz.workers.push({ url: String(u), at: Date.now() - zz.t0 })
        window.__coreWorker = this
        const n = zz.workers.length
        this.addEventListener('message', (e) => { const m = e.data; if (m && (m.event === 'web_fatal' || m.event === 'web_ready')) zz.ev.push({ worker: n, event: m.event, ms: Date.now() - zz.t0, message: m.data && m.data.message ? String(m.data.message).slice(0, 300) : undefined }) })
      }
    }
  }
}
const state = (p) => p.evaluate(async () => ({
  build: document.querySelector('meta[name="zugzwang-build"]')?.getAttribute('content') || null,
  entry: (document.querySelector('script[type=module][src*="assets/index-"]') || {}).src || null,
  controller: navigator.serviceWorker && navigator.serviceWorker.controller ? navigator.serviceWorker.controller.scriptURL : null,
  caches: typeof caches !== 'undefined' ? await caches.keys() : null,
  workers: window.__zz.workers, ev: window.__zz.ev,
  banner: Array.from(document.querySelectorAll('.backend-banner')).map((b) => b.textContent.trim()).join(' | ') || null,
  updateBar: !!document.querySelector('[data-testid="web-update"]'),
  other: !!document.querySelector('[data-testid="other-tab"]'),
}))
async function works(page, ms = 60000) {
  const t0 = Date.now()
  let last = null
  while (Date.now() - t0 < ms) {
    try {
      await page.getByRole('button', { name: 'Settings' }).first().click({ timeout: 5000 })
      const btn = page.getByRole('button', { name: 'Download my library' })
      await btn.waitFor({ timeout: 5000 })
      const [dl] = await Promise.all([page.waitForEvent('download', { timeout: 15000 }), btn.click()])
      const p = path.join(tmp, 'probe-' + Date.now() + '.db')
      await dl.saveAs(p)
      return { ok: true, ms: Date.now() - t0, games: JSON.parse(execFileSync(py, [path.join(repo, 'tools', 'web1', 'd_library_fixture.py'), 'count', p]).toString()).games }
    } catch (e) { last = String(e).split(String.fromCharCode(10))[0].slice(0, 200); await sleep(1000) }
  }
  return { ok: false, last }
}

const first = opt('--first'), second = opt('--second')
let browser
try {
  step('deploy first', deploy(first))
  const buildOf = (f) => fs.existsSync(path.join(f, 'version.json')) ? JSON.parse(fs.readFileSync(path.join(f, 'version.json'), 'utf8')).build : null    // today's build writes none
  const firstBuild = buildOf(first)
  const firstEntry = /assets\/(index-[A-Za-z0-9_-]+\.js)/.exec(fs.readFileSync(path.join(first, 'index.html'), 'utf8'))[1]
  step('first served', await waitBuild((b, e) => e === firstEntry && (b === firstBuild || !b)))
  browser = await pw.chromium.launch({ headless: true, channel: 'chromium', ignoreDefaultArgs: ['--disable-back-forward-cache'] })
  const ctx = await browser.newContext({ acceptDownloads: true })
  await ctx.addInitScript(INIT)
  const page = await ctx.newPage()
  const cons = []
  page.on('console', (m) => { if (m.type() === 'error') cons.push(m.text().slice(0, 200)) })
  page.on('pageerror', (e) => cons.push('pageerror: ' + String(e).slice(0, 200)))
  const loads = []
  page.on('load', () => loads.push(Date.now()))
  await page.goto(BASE)
  await page.getByRole('button', { name: 'Settings' }).first().click({ timeout: 120000 })
  await page.getByLabel('Library file to import').setInputFiles(fixture)
  await page.getByTestId('settings-library').locator('p.note[role=status]').waitFor({ timeout: 120000 })
  await page.reload()
  await page.waitForFunction(() => navigator.serviceWorker && navigator.serviceWorker.controller, null, { timeout: 60000 }).catch(() => {})
  step('old tab open', Object.assign(await state(page), { works: await works(page) }))
  if (busy) await page.evaluate(() => { const i = document.createElement('input'); i.id = 'zz-typed'; document.body.appendChild(i); i.value = 'typed, not sent' })
  // ── the second build deployed ──
  step('deploy second', deploy(second))
  const secondBuild = buildOf(second)
  const secondEntry = new RegExp('assets/(index-[A-Za-z0-9_-]+[.]js)').exec(fs.readFileSync(path.join(second, 'index.html'), 'utf8'))[1]
  step('second served', await waitBuild((b, e) => e === secondEntry && b === secondBuild))
  const loadsBefore = loads.length
  // a file of the old build (its entry script), as the old page would fetch it now (through its service worker)
  step('old file fetched (before the new worker activates)', await page.evaluate(async (e) => { const r = await fetch('/assets/' + e); return { status: r.status, type: r.headers.get('content-type') } }, firstEntry))
  // the service worker's update check (as the browser makes it on a navigation or every 24 h), then its activation
  if (!noSwUpdate) step('service worker update', await page.evaluate(async () => {
    const reg = await navigator.serviceWorker.getRegistration()
    if (!reg) return { reg: false }
    const t0 = Date.now()
    await reg.update().catch((e) => String(e))
    for (let i = 0; i < 100 && (reg.installing || reg.waiting); i++) await new Promise((r) => setTimeout(r, 200))
    return { ms: Date.now() - t0, active: reg.active && reg.active.scriptURL, caches: await caches.keys() }
  }))
  step('old file fetched (after)', await page.evaluate(async (e) => { const r = await fetch('/assets/' + e); return { status: r.status, type: r.headers.get('content-type') } }, firstEntry))
  if (!transition) step('old tab after the deploy', Object.assign(await state(page), { works: await works(page, 30000) }))
  if (transition) {
    step('controller at the reload', await page.evaluate(() => ({ controller: navigator.serviceWorker.controller && navigator.serviceWorker.controller.scriptURL })))
  }
  // the update rule's check, as when the tab comes back into view (the old build has none: nothing happens)
  if (!transition) await page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')))
  await sleep(4000)
  step('tab in view again', Object.assign(await state(page), { reloaded: loads.length - loadsBefore }))
  if (loads.length === loadsBefore && !transition) {
    // its core worker restarted (the worker ended with an error, as a crash would)
    await page.evaluate(() => { const w = window.__coreWorker; w.terminate(); w.dispatchEvent(new ErrorEvent('error', { message: 'WEB-1b B3: worker ended by the measurement' })) })
    await sleep(15000)
    step('core worker restarted', Object.assign(await state(page), { reloaded: loads.length - loadsBefore, works: loads.length - loadsBefore ? null : await works(page, 30000) }))
  }
  if (loads.length === loadsBefore) await page.reload()
  await page.waitForFunction(() => window.__zz && window.__zz.ev.some((e) => e.event === 'web_ready'), null, { timeout: 120000 }).catch(() => {})
  // the core the reloaded page runs: its worker's own address (?b=<its build>), fetched as the page would; the second build's
  // core.worker.js carries a marker line (WEB-1b B3)
  const st = await state(page)
  st.coreForThisBuild = await page.evaluate(async () => {
    const b = document.querySelector('meta[name="zugzwang-build"]')?.getAttribute('content')
    const started = (window.__zz.workers[0] || {}).url || ''
    const name = started.includes('core-worker.js') ? 'core-worker.js' : 'core.worker.js'
    const t = await (await fetch(name + (b ? '?b=' + b : ''))).text()
    return { build: b, started, secondBuildsCore: t.includes('the second build of the measurement'), hasTheFix: t.includes('preserveOnInitFailure') }
  })
  step('reloaded', Object.assign(st, { works: await works(page) }))
  out.console = cons
} catch (e) {
  out.error = String(e && e.stack || e).slice(0, 2000)
} finally {
  if (browser) await browser.close().catch(() => {})
}
fs.mkdirSync(path.dirname(opt('--out')), { recursive: true })
fs.writeFileSync(opt('--out'), JSON.stringify(out, null, 1))
console.log(JSON.stringify(out, null, 1))
