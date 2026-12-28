// DESIGN-1 B3 (DESIGN.md "DESIGN-1", DS-A): the time a click waits while stepping, on the website's Review, headless.
// WEB-1 B1 measured a click's wait as a request's round trip every 250 ms during a review; stepping is the board's side of the same
// question, so here each step IS the click: the Next move button pressed every --every ms (faster than any animation), and for each
// press the wait from the input's own timestamp to its handler (input delay) and to the frame after it (the frame that shows the
// step), from a capture listener installed before the app; in Chromium also the Event Timing API's duration (input to next paint).
// After the run, the position reached is compared with the presses made (stepping never waits on an animation: N presses, N moves).
// Libraries: WEB-1c's made-up library (tools/web1c/library.py). Its own static server (desktop/web/serve.mjs), process id recorded.
//   node tools/design1/step_wait.mjs --root <site> --out <file.json> [--engines chromium,webkit] [--presses 40] [--every 50]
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
const outFile = path.resolve(opt('--out', path.join(repo, 'review', 'scratch', 'design1', 'b3', 'step_wait.json')))
const engines = opt('--engines', 'chromium,webkit').split(',')
const presses = Number(opt('--presses', '40'))
const every = Number(opt('--every', '50'))
const lib = path.resolve(opt('--lib', path.join(repo, 'review', 'scratch', 'web1c', 'libraries', 'library.db')))
const port = Number(opt('--port', String(20000 + Math.floor(Math.random() * 20000))))
const APP = 'http://localhost:' + port + '/'
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
fs.mkdirSync(path.dirname(outFile), { recursive: true })
const server = spawn(process.execPath, [path.join(repo, 'desktop', 'web', 'serve.mjs'), root, '--port', String(port), '--isolate'], { stdio: 'ignore' })
const out = { when: new Date().toISOString(), root, serverPid: server.pid, presses, everyMs: every, cpu: os.cpus()[0] && os.cpus()[0].model, cpus: os.cpus().length, loadavg: os.loadavg(), runs: [], errors: [] }
await sleep(800)
const T0 = Date.now()
const say = (...a) => console.error('[' + ((Date.now() - T0) / 1000).toFixed(1) + ' s]', ...a)
const maxSeconds = Number(opt('--max-seconds', '900'))
setTimeout(() => { out.errors.push({ step: 'watchdog', error: 'stopped after ' + maxSeconds + ' s' }); try { server.kill() } catch {}; fs.writeFileSync(outFile, JSON.stringify(out, null, 1)); process.exit(3) }, maxSeconds * 1000).unref()
const probe = () => {
  window.__waits = []
  const on = (e) => {
    const t0 = e.timeStamp, start = performance.now(), label = (e.target && e.target.closest && e.target.closest('button') && e.target.closest('button').getAttribute('aria-label')) || ''
    requestAnimationFrame(() => setTimeout(() => window.__waits.push({ type: e.type, label, delay: start - t0, frame: performance.now() - t0 }), 0))
  }
  addEventListener('click', on, { capture: true })
  addEventListener('keydown', on, { capture: true })
  window.__et = []
  try { new PerformanceObserver((l) => { for (const x of l.getEntries()) window.__et.push({ name: x.name, duration: x.duration, delay: x.processingStart - x.startTime }) }).observe({ type: 'event', durationThreshold: 16, buffered: true }) } catch { window.__et = null }
}
async function nav(page, label) {
  const tabs = page.getByTestId('phone-tabs')
  if (await tabs.isVisible().catch(() => false)) await tabs.getByRole('button', { name: label }).click()
  else await page.getByRole('navigation', { name: 'Sidebar' }).getByRole('button', { name: new RegExp('^' + label) }).first().click()
  await sleep(1200)
}
async function importLibrary(page) {
  await page.setViewportSize({ width: 1440, height: 940 }); await sleep(500)
  await nav(page, 'Settings')
  await page.getByTestId('settings-library').waitFor({ timeout: 120000 })
  await page.getByLabel('Library file to import').setInputFiles(lib)
  await page.getByTestId('settings-library').locator('p.note[role=status]').waitFor({ timeout: 120000 })
  await sleep(1500)
}
const stats = (xs) => { const s = xs.slice().sort((a, b) => a - b); return s.length ? { n: s.length, median: +s[Math.floor(s.length / 2)].toFixed(1), p95: +s[Math.min(s.length - 1, Math.floor(s.length * 0.95))].toFixed(1), max: +s[s.length - 1].toFixed(1) } : null }
async function run(page, engine, size, label, button, where) {
  await page.evaluate(() => { window.__waits = []; if (window.__et) window.__et = [] })
  say(engine, size, 'run', label)
  const box = await button.boundingBox({ timeout: 30000 })
  const x = box.x + box.width / 2, y = box.y + box.height / 2
  const before = where ? await where() : null
  const t0 = Date.now()
  for (let i = 0; i < presses; i++) {
    const due = t0 + i * every
    const w = due - Date.now(); if (w > 0) await sleep(w)
    if (size === 'phone') await page.touchscreen.tap(x, y); else await page.mouse.click(x, y)
  }
  await sleep(1500)
  const after = where ? await where() : null
  const w = await page.evaluate(() => ({ waits: window.__waits, et: window.__et }))
  const clicks = w.waits.filter((x) => x.type === 'click')
  const rec = { engine, size, label, presses, seconds: (Date.now() - t0) / 1000, clicksSeen: clicks.length, inputDelayMs: stats(clicks.map((c) => c.delay)), toNextFrameMs: stats(clicks.map((c) => c.frame)),
    eventTimingMs: w.et ? stats(w.et.filter((e) => e.name === 'click' || e.name === 'pointerup' || e.name === 'pointerdown').map((e) => e.duration)) : 'not supported', before, after }
  out.runs.push(rec)
  fs.writeFileSync(outFile, JSON.stringify(out, null, 1))
  console.log(JSON.stringify(rec))
}
const browsers = []
for (const engine of engines) {
  const bt = pw[engine]
  for (const size of ['computer', 'phone']) {
    let ctx
    try {
      const opts = size === 'phone' ? { viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: engine !== 'firefox', deviceScaleFactor: 1 } : { viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 }
      ctx = engine === 'webkit'
        ? await bt.launchPersistentContext(fs.mkdtempSync(path.join(os.tmpdir(), 'd1-wk-')), { headless: true, proxy: { server: 'http://127.0.0.1:9', bypass: 'localhost,127.0.0.1' }, ...opts })
        : await (browsers[browsers.length] = await bt.launch({ headless: true })).newContext(opts)
      await ctx.route((u) => !u.href.startsWith(APP), (r) => r.abort())
      await ctx.addInitScript(() => localStorage.setItem('zugzwang-welcome', 'skipped'))
      await ctx.addInitScript(probe)
      const page = await ctx.newPage()
      page.on('pageerror', (e) => out.errors.push({ engine, size, pageerror: String(e).slice(0, 200) }))
      say(engine, size, 'goto'); await page.goto(APP)
      await page.locator(size === 'phone' ? '[data-testid="phone-tabs"]' : 'nav[aria-label="Sidebar"]').first().waitFor({ timeout: 180000 })
      say(engine, size, 'app up; importing'); await importLibrary(page); say(engine, size, 'imported')
      if (size === 'phone') await page.setViewportSize({ width: 390, height: 844 }); else await page.setViewportSize({ width: 1440, height: 900 })
      await sleep(800)
      await nav(page, 'Games')
      await page.locator('[data-game-id]').first().click({ timeout: 60000 })
      await sleep(3000); say(engine, size, 'review open')
      if (size === 'phone') {
        if (await page.getByTestId('phone-start-review').isVisible().catch(() => false)) await page.getByTestId('phone-start-review').click()
        await sleep(1200)
        const pr = page.getByTestId('phone-review')
        const sel = () => page.evaluate(() => { const ms = [...document.querySelectorAll('[data-testid="phone-review"] .mv')]; const i = ms.findIndex((x) => x.getAttribute('aria-current') === 'true'); return i < 0 ? 'no move marked (' + ms.length + ' in the strip)' : 'move ' + (i + 1) + ' of ' + ms.length })
        await run(page, engine, size, 'next move, tapped every ' + every + ' ms', pr.getByRole('button', { name: /^Next move/ }), sel)
        await run(page, engine, size, 'previous move, tapped every ' + every + ' ms', pr.getByRole('button', { name: /^Previous move/ }), sel)
      } else {
        const movesTab = page.getByRole('tab', { name: /^Moves/ })
        if (await movesTab.count()) { await movesTab.first().click(); await sleep(1500) }
        const where = () => page.locator('[data-testid="nav-where"]:visible').first().textContent().catch(() => null)
        await run(page, engine, size, 'next move, clicked every ' + every + ' ms', page.getByRole('button', { name: 'Next move', exact: true }).first(), where)
        await run(page, engine, size, 'previous move, clicked every ' + every + ' ms', page.getByRole('button', { name: 'Previous move', exact: true }).first(), where)
      }
    } catch (e) { say(engine, size, 'error', String(e).slice(0, 300)); out.errors.push({ engine, size, error: String(e).slice(0, 400) }) }
    try { await ctx.close() } catch {}
  }
}
for (const b of browsers) await b.close().catch(() => {})
server.kill()
fs.writeFileSync(outFile, JSON.stringify(out, null, 1))
console.log('wrote ' + outFile)
process.exit(0)
