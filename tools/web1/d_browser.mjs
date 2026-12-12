// WEB-1 D (WEB.md Y8): the library on the site, in headless Chromium, through the app's own Settings screen:
// - Import a library (a made-up one from tools/web1/d_library_fixture.py: 12 games, 5 standard reviews, 3 Practice items);
// - Download my library, the file's counts read back (the same games, reviews and Practice; PRAGMA integrity_check);
// - that file imported in a second browser profile;
// - installable: Chromium's own installability check (CDP Page.getInstallabilityErrors), the service worker controlling the page,
//   its cache; the app opened offline from it, the library still downloadable;
// - navigator.storage.persist() / persisted();
// - Delete everything on this browser: then the page's storage, private file system and caches as the reload finds them, and the
//   library downloaded again (empty).
//
//   node tools/web1/d_browser.mjs --out <result.json> [--port 8832] [--root desktop/web/public]
// Build first: (cd desktop && npm run build:web) && python tools/web0/build_web.py --download-dir .work/web0-dl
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
const port = Number(opt('--port', '8832'))
const root = opt('--root', path.join(repo, 'desktop', 'web', 'public'))
const py = opt('--python', path.join(repo, '.venv', 'bin', 'python'))
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'web1-d-'))
const fixture = path.join(tmp, 'fixture', 'zugzwang.db')
const fx = (what, p) => JSON.parse(execFileSync(py, [path.join(repo, 'tools', 'web1', 'd_library_fixture.py'), what, p]).toString())
const out = { when: new Date().toISOString(), fixture: fx('make', fixture) }
const server = spawn(process.execPath, [path.join(repo, 'desktop', 'web', 'serve.mjs'), root, '--port', String(port), '--isolate'], { stdio: 'ignore' })
out.serverPid = server.pid
await new Promise((r) => setTimeout(r, 800))
const APP = `http://localhost:${port}/`

async function openApp(context) {
  const page = await context.newPage()
  page.on('pageerror', (e) => (out.pageErrors = (out.pageErrors || []).concat(String(e).slice(0, 300))))
  const t0 = Date.now()
  await page.goto(APP)
  await page.getByRole('button', { name: 'Settings' }).first().click({ timeout: 120000 })
  await page.getByTestId('settings-library').waitFor({ timeout: 120000 })
  await page.getByRole('button', { name: 'Download my library' }).waitFor()
  return { page, ms: Date.now() - t0 }
}
const note = (page) => page.getByTestId('settings-library').locator('p.note[role=status]').textContent({ timeout: 120000 })
async function importFile(page, file) {
  const t0 = Date.now()
  await page.getByLabel('Library file to import').setInputFiles(file)
  await page.getByTestId('settings-library').locator('p.note[role=status]').waitFor({ timeout: 120000 })
  return { sentence: (await note(page)).trim(), ms: Date.now() - t0 }
}
async function download(page, name) {
  const t0 = Date.now()
  const [dl] = await Promise.all([page.waitForEvent('download', { timeout: 120000 }), page.getByRole('button', { name: 'Download my library' }).click()])
  const p = path.join(tmp, name)
  await dl.saveAs(p)
  return { file: dl.suggestedFilename(), bytes: fs.statSync(p).size, ms: Date.now() - t0, counts: fx('count', p), path: p }
}

let browser
try {
  browser = await pw.chromium.launch({ headless: true })
  const welcomed = () => localStorage.setItem('zugzwang-welcome', 'skipped')
  // ── profile A: import, download ──
  const ctxA = await browser.newContext({ acceptDownloads: true })
  await ctxA.addInitScript(welcomed)
  const a = await openApp(ctxA)
  out.openA = { ms: a.ms }
  out.importA = await importFile(a.page, fixture)
  out.downloadA = await download(a.page, 'a.db')
  // ── profile B: the downloaded file imported ──
  const ctxB = await browser.newContext({ acceptDownloads: true })
  await ctxB.addInitScript(welcomed)
  const b = await openApp(ctxB)
  out.importB = await importFile(b.page, out.downloadA.path)
  out.downloadB = await download(b.page, 'b.db')
  out.importBAgain = await importFile(b.page, out.downloadA.path)       // the same file twice: nothing more
  await ctxB.close()
  // ── persist ──
  out.persist = await a.page.evaluate(async () => ({ persisted: await navigator.storage.persisted(), estimate: await navigator.storage.estimate() }))
  out.keptLine = await a.page.getByTestId('library-kept').textContent().catch(() => null)
  // ── installable ──
  const cdp = await ctxA.newCDPSession(a.page)
  out.installability = (await cdp.send('Page.getInstallabilityErrors')).installabilityErrors
  const man = await cdp.send('Page.getAppManifest')
  out.manifest = { url: man.url, errors: man.errors, parsed: !!man.data }
  out.serviceWorker = await a.page.evaluate(async () => {
    const reg = await navigator.serviceWorker.ready
    const keys = await caches.keys()
    const site = keys.find((k) => k.startsWith('zugzwang-site-'))
    return { scope: reg.scope, active: !!reg.active, controlled: !!navigator.serviceWorker.controller, caches: keys,
      cached: site ? (await (await caches.open(site)).keys()).length : 0 }
  })
  await a.page.reload()
  await a.page.getByRole('button', { name: 'Settings' }).first().click({ timeout: 120000 })
  out.serviceWorker.controlledAfterReload = await a.page.evaluate(() => !!navigator.serviceWorker.controller)
  // offline: the app from the service worker's cache, its core up (the library downloads)
  await ctxA.setOffline(true)
  const t0 = Date.now()
  await a.page.reload()
  let offline = { opened: false }
  try {
    await a.page.getByRole('button', { name: 'Settings' }).first().click({ timeout: 120000 })
    await a.page.getByTestId('settings-library').waitFor({ timeout: 120000 })
    const d = await download(a.page, 'offline.db')
    offline = { opened: true, ms: Date.now() - t0, downloaded: d.counts }
  } catch (e) {
    offline.error = String(e).slice(0, 300)
  }
  out.offline = offline
  await ctxA.setOffline(false)
  // ── Delete everything on this browser ──
  await a.page.reload()
  await a.page.getByRole('button', { name: 'Settings' }).first().click({ timeout: 120000 })
  await a.page.getByTestId('settings-library').waitFor({ timeout: 120000 })
  out.beforeWipe = await a.page.evaluate(async () => ({ localStorage: localStorage.length, caches: (await caches.keys()).length,
    opfs: await (async () => { const n = []; for await (const k of (await navigator.storage.getDirectory()).keys()) n.push(k); return n })() }))
  await a.page.getByRole('button', { name: 'Delete everything…' }).click()
  const reloaded = a.page.waitForEvent('load', { timeout: 120000 })
  await a.page.getByRole('button', { name: 'Delete everything', exact: true }).click()
  await reloaded
  // what the reload found (before the new page wrote anything of its own, as far as one evaluate can see)
  out.afterWipe = await a.page.evaluate(async () => ({ localStorage: Object.keys(localStorage), url: location.href }))
  await a.page.evaluate(() => localStorage.setItem('zugzwang-welcome', 'skipped'))
  await a.page.reload()
  await a.page.getByRole('button', { name: 'Settings' }).first().click({ timeout: 120000 })
  await a.page.getByTestId('settings-library').waitFor({ timeout: 120000 })
  out.afterWipe.library = (await download(a.page, 'after-wipe.db')).counts
  out.afterWipe.caches = await a.page.evaluate(async () => caches.keys())
  await ctxA.close()
} catch (e) {
  out.error = String(e && e.stack || e).slice(0, 2000)
} finally {
  if (browser) await browser.close()
  server.kill()
  for (const k of ['downloadA', 'downloadB']) if (out[k]) delete out[k].path
}
fs.mkdirSync(path.dirname(opt('--out', path.join(tmp, 'd.json'))), { recursive: true })
fs.writeFileSync(opt('--out', path.join(tmp, 'd.json')), JSON.stringify(out, null, 1))
console.log(JSON.stringify(out, null, 1))
