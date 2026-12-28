// WEB-1b B (WEB.md "WEB-1b", Z1): what happens to the website's library when a second page of the site opens it, measured in a
// headless browser with a made-up library (tools/web1/d_library_fixture.py: 12 games, 5 standard reviews, 3 Practice items) and the
// full engine downloaded. Each case records: the core workers started, every web_fatal (the exception's text), whether the page's
// library works afterwards (Settings -> Download my library gives a file), the banner shown, whether the page came back from the
// back-forward cache (pageshow persisted, notRestoredReasons), and the console's errors.
//
//   node tools/web1b/b_browser.mjs --out <result.json> [--root <site folder> | --base <https://…pages.dev/>] [--browser chromium|firefox|webkit]
//        [--bfcache on|off] [--cases twoTabs,link,reload,newTab,installed,release] [--delays 0,100,500,2000] [--port 8841]
//
// --root serves a local build with desktop/web/serve.mjs --isolate --pages (as Pages answers: a missing file gets the site's 404.html
// with 404 since WEB-1c C5, index.html with 200 for a build without one).
// Never production: --base refuses zugzwangapp.com (its visit count is real, WEB-1 Decided 44).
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
const py = opt('--python', path.join(path.dirname(repo).endsWith('.work') ? path.resolve(repo, '..', '..') : repo, '.venv', 'bin', 'python'))
const browserName = opt('--browser', 'chromium')
const bfcache = opt('--bfcache', 'on')
const cases = opt('--cases', 'twoTabs,link,reload,newTab,installed,release').split(',')
const delays = opt('--delays', '0,100,500,2000').split(',').map(Number)
const outFile = opt('--out', null)
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'web1b-b-'))
const fixture = path.join(tmp, 'fixture', 'zugzwang.db')
const out = { when: new Date().toISOString(), browser: browserName, bfcache, cases: [] }
out.fixture = JSON.parse(execFileSync(py, [path.join(repo, 'tools', 'web1', 'd_library_fixture.py'), 'make', fixture]).toString())

let server = null
let BASE = opt('--base', null)
if (BASE && /zugzwangapp\.com/.test(BASE)) throw new Error('never production in a browser (WEB-1 Decided 44)')
if (!BASE) {
  const port = Number(opt('--port', '8841'))
  const root = opt('--root', path.join(repo, 'desktop', 'web', 'public'))
  server = spawn(process.execPath, [path.join(repo, 'desktop', 'web', 'serve.mjs'), root, '--port', String(port), '--isolate', '--pages'], { stdio: 'ignore' })
  out.serverPid = server.pid
  out.root = root
  await new Promise((r) => setTimeout(r, 800))
  BASE = 'http://localhost:' + port + '/'
}
out.base = BASE
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

// Every page: the core workers it starts and what they say about themselves (web_ready, web_fatal), the pageshow events
const INIT = () => {
  try { if (!localStorage.getItem('zugzwang-welcome')) localStorage.setItem('zugzwang-welcome', 'skipped') } catch (e) { /* storage refused */ }
  const zz = (window.__zz = { workers: 0, ev: [], shows: [], t0: Date.now() })
  const W = window.Worker
  if (W) {
    window.Worker = class extends W {
      constructor(u, o) {
        super(u, o)
        if (/core[.-]worker/.test(String(u))) {
          zz.workers++
          const n = zz.workers
          this.addEventListener('message', (e) => {
            const m = e.data
            if (m && m.event === 'web_progress' && m.data && /^library-/.test(m.data.stage)) zz.ev.push({ worker: n, event: m.data.stage, ms: Date.now() - zz.t0, tries: m.data.tries, waitedMs: m.data.waitedMs })
            if (m && (m.event === 'web_fatal' || m.event === 'web_ready')) zz.ev.push({ worker: n, event: m.event, ms: Date.now() - zz.t0, message: m.data && m.data.message ? String(m.data.message).slice(0, 600) : undefined })
          })
        }
      }
    }
  }
  addEventListener('pageshow', (e) => zz.shows.push({ persisted: e.persisted, at: Date.now() }))
}

function watch(page, rec) {
  rec.console = rec.console || []
  page.on('console', (m) => { if (m.type() === 'error' || m.type() === 'warning') rec.console.push({ type: m.type(), text: m.text().slice(0, 300) }) })
  page.on('pageerror', (e) => rec.console.push({ type: 'pageerror', text: String(e).slice(0, 300) }))
}

async function zz(page) {
  return page.evaluate(() => {
    const nav = performance.getEntriesByType('navigation')[0]
    const nrr = nav && nav.notRestoredReasons
    const flat = (r) => r ? { blocked: r.blocked, reasons: (r.reasons || []).map((x) => x.reason || x), children: (r.children || []).map(flat) } : null
    return Object.assign({}, window.__zz || {}, { notRestoredReasons: flat(nrr), url: location.href,
      other: !!document.querySelector('[data-testid="other-tab"]'), otherLines: Array.from(document.querySelectorAll('[data-testid="other-tab"] p.warn')).map((p) => p.textContent.trim()),
      updateBar: !!document.querySelector('[data-testid="web-update"]'), waitBanner: !!document.querySelector('[data-testid="web-library-wait"]') })
  }).catch((e) => ({ error: String(e).slice(0, 200) }))
}

const banner = async (page) => (await page.locator('.backend-banner').allTextContents().catch(() => [])).map((s) => s.trim()).join(' | ') || null

// Does the page's library work? Settings -> Download my library: a file within the time, or the banner/the note says why not
async function works(page, ms = 90000) {
  const t0 = Date.now()
  let last = null
  while (Date.now() - t0 < ms) {
    const b = await banner(page)
    if (b && /could not be restarted|Reload the page/.test(b)) return { ok: false, ms: Date.now() - t0, banner: b }
    // WEB-1b C2: the page says another tab has the library (it starts no core): not a failure, the notice
    if (await page.getByTestId('other-tab').isVisible().catch(() => false)) return { ok: false, other: true, ms: Date.now() - t0 }
    try {
      await page.getByRole('button', { name: 'Settings' }).first().click({ timeout: 5000 })
      const btn = page.getByRole('button', { name: 'Download my library' })
      await btn.waitFor({ timeout: 5000 })
      const [dl] = await Promise.all([page.waitForEvent('download', { timeout: 15000 }), btn.click()])
      const p = path.join(tmp, 'probe-' + Date.now() + '.db')
      await dl.saveAs(p)
      const counts = JSON.parse(execFileSync(py, [path.join(repo, 'tools', 'web1', 'd_library_fixture.py'), 'count', p]).toString())
      return { ok: true, ms: Date.now() - t0, games: counts.games, banner: await banner(page) }
    } catch (e) {
      last = String(e).split('\n')[0].slice(0, 200)
      const note = await page.getByTestId('settings-library').locator('p.note').allTextContents().catch(() => [])
      if (note.length) last += ' | note: ' + note.join(' ').slice(0, 200)
      await sleep(1000)
    }
  }
  return { ok: false, ms: Date.now() - t0, banner: await banner(page), last }
}

async function openApp(ctx, rec) {
  const page = await ctx.newPage()
  watch(page, rec)
  await page.goto(BASE)
  return page
}

async function ready(page, ms = 120000) {
  const t0 = Date.now()
  while (Date.now() - t0 < ms) {
    const z = await zz(page)
    if (z.ev && z.ev.some((e) => e.event === 'web_ready')) return { ready: true, ms: Date.now() - t0 }
    if (z.other) return { ready: false, other: true, ms: Date.now() - t0 }
    if (z.ev && z.ev.length && z.ev.every((e) => e.event === 'web_fatal') && z.workers >= 2 && z.ev.length >= 2) return { ready: false, ms: Date.now() - t0 }
    await sleep(100)
  }
  return { ready: false, ms: Date.now() - t0 }
}

// The pool's files, tried from another page's worker until every one opens (the library let go): ms after the message
const PROBE = 'onmessage = async (e) => { const t0 = performance.now(); const until = t0 + e.data.ms; let held = 0; let lastErr = null;' +
  ' const root = await navigator.storage.getDirectory(); let dir; try { dir = await (await root.getDirectoryHandle("zugzwang-sah")).getDirectoryHandle(".opaque") } catch (x) { postMessage({ error: "no pool folder: " + x }); return }' +
  ' while (performance.now() < until) { let ok = true; const hs = []; for await (const [n, h] of dir.entries()) { if (h.kind !== "file") continue; try { hs.push(await h.createSyncAccessHandle()) } catch (x) { ok = false; held++; lastErr = x.name + ": " + x.message; break } }' +
  ' for (const h of hs) h.close(); if (ok) { postMessage({ releasedMs: Math.round(performance.now() - t0), heldTries: held, lastErr }); return } await new Promise((r) => setTimeout(r, 20)) }' +
  ' postMessage({ releasedMs: null, heldTries: held, lastErr }) }'
async function probeStart(page, ms) {
  await page.evaluate(({ src, ms }) => {
    const w = new Worker(URL.createObjectURL(new Blob([src], { type: 'text/javascript' })))
    window.__probe = new Promise((r) => (w.onmessage = (e) => { r(e.data); w.terminate() }))
    window.__probeGo = () => w.postMessage({ ms })
  }, { src: PROBE, ms })
}

// Between cases: every page closed, then the pool probed from faq/ until it is free (a case is not run on a held library)
async function importFixture(p, rec) {
  await p.getByRole('button', { name: 'Settings' }).first().click({ timeout: 120000 })
  await p.getByLabel('Library file to import').setInputFiles(fixture)
  await p.getByTestId('settings-library').locator('p.note[role=status]').waitFor({ timeout: 120000 })
  rec.imported = (await p.getByTestId('settings-library').locator('p.note[role=status]').textContent()).trim()
}
// After a case: the library as a fresh page finds it (its games, from Download my library); when it is not the 12 games, the
// library was lost (or not reachable) and the fixture is imported again so the next case starts from the same library
async function libraryAfter(ctx, rec) {
  const p = await openApp(ctx, {})
  await ready(p, 60000)
  const w = await works(p, 30000)
  rec.libraryAfter = w.ok ? w.games : 'unreachable: ' + (w.banner || w.last || '')
  if (w.games !== 12) {
    try { await importFixture(p, rec); rec.reseeded = true } catch (e) { rec.reseeded = 'failed: ' + String(e).slice(0, 200) }
  }
  await closeAll(ctx)
}
async function closeAll(ctx) {
  for (const p of ctx.pages()) await p.close().catch(() => {})
  await sleep(500)
  const probe = await ctx.newPage()
  await probe.goto(new URL('faq/', BASE).href)
  await probeStart(probe, 30000)
  await probe.evaluate(() => window.__probeGo())
  const r = await probe.evaluate(() => window.__probe)
  // what is left of the library's storage: the pool's files (a failed start can remove the pool: sqlite's removeVfs())
  r.poolFiles = await probe.evaluate(async () => { try { const d = await (await (await navigator.storage.getDirectory()).getDirectoryHandle('zugzwang-sah')).getDirectoryHandle('.opaque'); let n = 0; for await (const _ of d.keys()) n++; return n } catch (e) { return String(e.name) } })
  await probe.close()
  if (r.releasedMs == null) out.held = (out.held || 0) + 1
  await sleep(300)
  return r
}

// Chromium: the full build in its new headless mode (the headless shell never uses the back-forward cache: "BackForwardCacheDisabled-
// ForDelegate"), and Playwright's own --disable-back-forward-cache left out when the cache is on, as in Chrome
const launchOpts = { headless: true }
if (browserName === 'chromium') {
  launchOpts.channel = 'chromium'
  if (bfcache === 'on') launchOpts.ignoreDefaultArgs = ['--disable-back-forward-cache']
}
const browser = await pw[browserName].launch(launchOpts)
out.version = browser.version()
const ctx = await browser.newContext({ acceptDownloads: true })
await ctx.addInitScript(INIT)
try {
  // ── the library: imported, then the page opened again so the full engine downloads (games are here) ──
  {
    const rec = { name: 'seed' }
    const p = await openApp(ctx, rec)
    rec.ready = await ready(p)
    await importFixture(p, rec)
    await p.reload()
    rec.ready2 = await ready(p)
    const t0 = Date.now()
    rec.engine = null
    while (Date.now() - t0 < 300000) {
      const k = await p.evaluate(async () => { try { const c = await caches.open('zugzwang-engine-v1'); return (await c.keys()).length } catch (e) { return -1 } })
      if (k > 0) { rec.engine = { cachedEntries: k, ms: Date.now() - t0 }; break }
      await sleep(1000)
    }
    await sleep(3000)
    rec.getApp = await p.getByTestId('get-the-app').count()
    rec.works = await works(p)
    rec.pool = await p.evaluate(async () => { const out = []; try { const d = await (await (await navigator.storage.getDirectory()).getDirectoryHandle('zugzwang-sah')).getDirectoryHandle('.opaque'); for await (const [n] of d.entries()) out.push(n) } catch (e) { out.push('error: ' + e) } return out })
    rec.zz = await zz(p)
    rec.settle = await closeAll(ctx)
    await libraryAfter(ctx, rec)
    out.cases.push(rec)
  }

  if (cases.includes('twoTabs')) {
    const rec = { name: 'twoTabs' }
    const a = await openApp(ctx, rec)
    rec.aReady = await ready(a)
    rec.aWorks = await works(a)
    const b = await openApp(ctx, rec)
    rec.bReady = await ready(b, 60000)
    rec.bWorks = await works(b, 60000)
    rec.bZz = await zz(b)
    if (rec.bZz.other) {
      // WEB-1b C2: the hand-over. The first tab is busy (text typed in a field), the notice says so; "Use it here" there
      await a.evaluate(() => { const i = document.createElement('input'); i.id = 'zz-typed'; document.body.appendChild(i); i.value = 'typed, not sent' })
      await b.reload()
      await b.getByTestId('other-tab').waitFor({ timeout: 30000 })
      await b.waitForFunction(() => !document.querySelector('[data-testid="use-it-here"]').disabled, null, { timeout: 5000 }).catch(() => {})
      rec.notice = await zz(b)
      const tUse = Date.now()
      await b.getByTestId('use-it-here').click()
      await b.waitForEvent('load', { timeout: 30000 }).catch(() => {})
      rec.handOver = await works(b, 60000)
      rec.handOver.fromClickMs = Date.now() - tUse
      rec.bAfterHandOver = await zz(b)
    }
    rec.aWorksAfter = await works(a, 30000)
    rec.aZz = await zz(a)
    rec.settle = await closeAll(ctx)
    await libraryAfter(ctx, rec)
    out.cases.push(rec)
  }

  const leave = async (page, target) => {
    if (target === 'download') await page.getByTestId('get-the-app').first().click({ timeout: 30000 })
    else await page.evaluate((h) => { const a = document.createElement('a'); a.href = h; document.body.appendChild(a); a.click() }, target === 'faq' ? 'faq/' : target)
    await page.waitForURL((u) => /\/(download|faq)\/?$/.test(String(u)), { timeout: 30000 })
    await page.waitForLoadState('load')
  }

  if (cases.includes('link')) {
    for (const target of ['download', 'faq']) {
      for (const how of ['back', 'link']) {
        for (const d of delays) {
          const rec = { name: 'link', target, how, delayMs: d }
          try {
          const p = await openApp(ctx, rec)
          if (browserName === 'chromium') {
            const cdp = await ctx.newCDPSession(p)
            await cdp.send('Page.enable')
            cdp.on('Page.backForwardCacheNotUsed', (e) => (rec.notUsed = e.notRestoredExplanations.map((x) => x.reason)))
          }
          rec.ready = await ready(p)
          rec.worksBefore = (await works(p)).ok
          const tLeave = Date.now()
          await leave(p, target)
          rec.landedMs = Date.now() - tLeave
          await sleep(d)
          if (how === 'back') await p.goBack({ waitUntil: 'commit' })        // a page restored from the cache fires no load
          else await p.locator('a.brand').first().click()       // the page's own link back to the app ("Zugzwang", ../)
          await p.waitForURL((u) => !/\/(download|faq)\/?$/.test(String(u)), { timeout: 30000, waitUntil: 'commit' })
          rec.after = await works(p, 60000)
          rec.zz = await zz(p)
          rec.restored = !!(rec.zz.shows && rec.zz.shows.some((s) => s.persisted))
          } catch (e) {
            rec.error = String(e).split(String.fromCharCode(10))[0].slice(0, 300)
            const p = ctx.pages()[0]
            if (p) { rec.zz = await zz(p); rec.after = { ok: false, banner: await banner(p), last: 'case did not run: ' + rec.error } }
          }
          rec.settle = await closeAll(ctx)
          await libraryAfter(ctx, rec)
          out.cases.push(rec)
          console.error(JSON.stringify({ target, how, d, ok: rec.after.ok, restored: rec.restored, workers: rec.zz.workers, fatal: (rec.zz.ev || []).filter((e) => e.event === 'web_fatal').length }))
        }
      }
    }
  }

  if (cases.includes('race')) {
    // a second page starts while the first holds the library, and the first closes d ms later: is the library still there?
    for (const d of delays) {
      const rec = { name: 'race', delayMs: d }
      const a = await openApp(ctx, rec)
      rec.aReady = await ready(a)
      const b = await openApp(ctx, rec)
      await sleep(d)
      await a.close()
      rec.bReady = await ready(b, 60000)
      rec.bZz = await zz(b)
      rec.b = await works(b, 60000)
      rec.settle = await closeAll(ctx)
      const c = await openApp(ctx, rec)
      rec.cReady = await ready(c, 60000)
      rec.c = await works(c, 60000)
      out.cases.push(rec)
      console.error(JSON.stringify({ race: d, b: rec.b.ok, bGames: rec.b.games, cGames: rec.c.games, pool: rec.settle.poolFiles }))
      await closeAll(ctx)
      if (rec.c.games !== 12) break        // the library is gone: later cases would measure an empty one
    }
  }

  if (cases.includes('update') && opt('--root', null)) {
    // WEB-1b C5 (local only): version.json changed under an open page, as a deploy would; the page checks when it comes into view
    const root = opt('--root', null)
    const vfile = path.join(root, 'version.json')
    const orig = fs.existsSync(vfile) ? fs.readFileSync(vfile, 'utf8') : null
    const rec = { name: 'update', had: orig }
    try {
      for (const busy of [false, true]) {
        const p = await openApp(ctx, rec)
        await ready(p)
        await works(p)
        if (busy) await p.evaluate(() => { const i = document.createElement('input'); document.body.appendChild(i); i.value = 'typed, not sent' })
        fs.writeFileSync(vfile, JSON.stringify({ build: 'ffffffffffffffff' }))
        const loads = []
        p.on('load', () => loads.push(Date.now()))
        await p.evaluate(() => document.dispatchEvent(new Event('visibilitychange')))
        await sleep(3000)
        rec[busy ? 'busy' : 'idle'] = { reloaded: loads.length, bar: (await zz(p)).updateBar }
        if (orig !== null) fs.writeFileSync(vfile, orig)
        await closeAll(ctx)
      }
    } finally {
      if (orig !== null) fs.writeFileSync(vfile, orig)
    }
    out.cases.push(rec)
  }

  if (cases.includes('reload')) {
    const rec = { name: 'reload' }
    const p = await openApp(ctx, rec)
    rec.ready = await ready(p)
    rec.worksBefore = (await works(p)).ok
    await p.reload()
    rec.after = await works(p, 60000)
    rec.zz = await zz(p)
    rec.settle = await closeAll(ctx)
    await libraryAfter(ctx, rec)
    out.cases.push(rec)
  }

  if (cases.includes('newTab')) {
    // "Get the app" opened in a new tab (as a middle click would), then that tab's own link back to the app
    const rec = { name: 'newTab' }
    const a = await openApp(ctx, rec)
    rec.aReady = await ready(a)
    rec.aWorks = (await works(a)).ok
    const href = await a.getByTestId('get-the-app').first().getAttribute('href')
    const b = await ctx.newPage()
    watch(b, rec)
    await b.goto(new URL(href, BASE).href)
    rec.aWorksWithDownloadTab = (await works(a, 30000)).ok
    await b.locator('a.brand').first().click()
    await b.waitForURL((u) => !/\/download\/?$/.test(String(u)), { timeout: 30000 })
    rec.bAfter = await works(b, 60000)
    rec.bZz = await zz(b)
    rec.aAfter = await works(a, 30000)
    rec.settle = await closeAll(ctx)
    await libraryAfter(ctx, rec)
    out.cases.push(rec)
  }

  if (cases.includes('installed') && browserName === 'chromium') {
    // the installed site's window: CDP PWA.install where the headless browser has it; else said so and measured as two pages
    const rec = { name: 'installed' }
    const a = await openApp(ctx, rec)
    rec.aReady = await ready(a)
    const cdp = await ctx.newCDPSession(a)
    try {
      const man = await cdp.send('Page.getAppManifest')
      rec.manifestId = man.manifestId || null
      await cdp.send('PWA.install', { manifestId: man.manifestId || new URL('manifest.webmanifest', BASE).href })
      rec.install = 'ok'
      const r = await cdp.send('PWA.launch', { manifestId: man.manifestId })
      rec.launch = r
    } catch (e) {
      rec.install = 'not available here: ' + String(e).split('\n')[0].slice(0, 200)
    }
    rec.pages = ctx.pages().length
    const b = ctx.pages().length > 1 ? ctx.pages()[ctx.pages().length - 1] : await openApp(ctx, rec)
    if (ctx.pages().length > 1 && b !== a) watch(b, rec)
    rec.bWorks = await works(b, 60000)
    rec.bZz = await zz(b)
    rec.settle = await closeAll(ctx)
    await libraryAfter(ctx, rec)
    out.cases.push(rec)
  }

  if (cases.includes('release')) {
    // how long a page left by a link (and a closed tab, and a reloaded one) keeps the library: probed from a page of the site
    // that does not open it (faq/), whose worker opens each of the pool's files until all open
    for (const how of ['link', 'close']) {
      const rec = { name: 'release', how }
      const a = await openApp(ctx, rec)
      rec.ready = await ready(a)
      rec.works = (await works(a)).ok
      const probe = await ctx.newPage()
      await probe.goto(new URL('faq/', BASE).href)
      await probeStart(probe, 30000)
      await probe.evaluate(() => window.__probeGo())
      if (how === 'link') await leave(a, 'download')
      else await a.close()
      rec.probe = await probe.evaluate(() => window.__probe)
      if (how === 'link') { await a.goBack({ waitUntil: 'commit' }).catch(() => {}); rec.afterBack = await works(a, 60000); rec.zz = await zz(a) }
      out.cases.push(rec)
      await closeAll(ctx)
    }
  }
} catch (e) {
  out.error = String(e && e.stack || e).slice(0, 2000)
} finally {
  await browser.close().catch(() => {})
  if (server) server.kill()
}
const text = JSON.stringify(out, null, 1)
if (outFile) { fs.mkdirSync(path.dirname(outFile), { recursive: true }); fs.writeFileSync(outFile, text) }
console.log(text)
