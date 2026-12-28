// WEB-1b C5 (the checker's round 2, finding 2): the first load of the fixed build while the service worker of today's build still
// controls the page. Local: a folder served by desktop/web/serve.mjs holds today's build, a page opens it (today's service worker in
// control), the folder's files are replaced by the fixed build's except sw.js, which stays today's byte for byte (so the old worker
// stays in control), and the page reloads: which core does it start, and from where?
//   node tools/web1b/transition_local.mjs --before <site> --after <site> --out <json>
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
const site = fs.mkdtempSync(path.join(os.tmpdir(), 'web1b-tr-'))
const swap = (from) => { fs.rmSync(site, { recursive: true, force: true }); execFileSync('cp', ['-cR', from, site]) }
swap(opt('--before'))
const oldSw = fs.readFileSync(path.join(opt('--before'), 'sw.js'), 'utf8')
const server = spawn(process.execPath, [path.join(repo, 'desktop', 'web', 'serve.mjs'), site, '--port', '8880', '--isolate', '--pages'], { stdio: 'ignore' })
await new Promise((r) => setTimeout(r, 800))
const BASE = 'http://localhost:8880/'
const out = { when: new Date().toISOString() }
const browser = await pw.chromium.launch({ headless: true, channel: 'chromium' })
try {
  const ctx = await browser.newContext({ serviceWorkers: 'allow' })
  await ctx.addInitScript(() => {
    try { localStorage.setItem('zugzwang-welcome', 'skipped') } catch (e) {}
    window.__workers = []
    const W = window.Worker
    window.Worker = class extends W { constructor(u, o) { super(u, o); window.__workers.push(String(u)) } }
  })
  const page = await ctx.newPage()
  await page.goto(BASE)
  await page.waitForFunction(() => navigator.serviceWorker.controller, null, { timeout: 60000 }).catch(() => {})
  await page.reload()
  await page.waitForFunction(() => navigator.serviceWorker.controller, null, { timeout: 60000 })
  out.before = await page.evaluate(async () => ({ caches: await caches.keys(), workers: window.__workers }))
  // the deploy: the fixed build's files; sw.js still answers with today's (the old worker stays in control)
  swap(opt('--after'))
  fs.writeFileSync(path.join(site, 'sw.js'), oldSw)          // byte for byte today's: the browser's update check finds nothing new
  await page.reload()
  await page.waitForTimeout(6000)
  out.after = await page.evaluate(async () => {
    const b = document.querySelector('meta[name="zugzwang-build"]')?.getAttribute('content')
    const started = window.__workers.find((u) => /core[.-]worker/.test(u)) || null
    const t = started ? await (await fetch(started)).text() : ''
    return { build: b, caches: await caches.keys(), controller: navigator.serviceWorker.controller && navigator.serviceWorker.controller.scriptURL,
      started, coreHasTheFix: t.includes('preserveOnInitFailure'),
      // the old core's name through today's worker: still its cached copy (what a page that asked for it would get)
      oldNameHasTheFix: (await (await fetch('core.worker.js?b=' + b)).text()).includes('preserveOnInitFailure') }
  })
} catch (e) {
  out.error = String(e && e.stack || e).slice(0, 1500)
} finally {
  await browser.close()
  server.kill()
  fs.rmSync(site, { recursive: true, force: true })
}
fs.writeFileSync(opt('--out'), JSON.stringify(out, null, 1))
console.log(JSON.stringify(out, null, 1))
