// REAL-FIX B1 (WEB.md RF1): the decimals test page (/realfix/, tools/realfix/page) run headless in Chromium and WebKit, phone size
// with touch, on a built site served cross-origin isolated as Pages serves it (desktop/web/serve.mjs --isolate), or on a preview of
// zugzwang-site (--url; never the live site). Every request off this machine is refused (the context's route, and a dead proxy that
// only the site's host bypasses, so WebKit's workers cannot reach out either). Writes <out>/phone-<engine>.json (every row) and
// .txt (what "Copy results" copies) and a screenshot; exits 1 when a row fails, a check errs or the page does not finish.
//
//   node tools/realfix/phone_check.mjs [--root desktop/web/public] [--page tools/realfix/page] [--url https://<b>.zugzwang-site.pages.dev]
//        --out <dir> [--engines chromium,webkit] [--n 2000] [--jsc 'opt=v,...'] (WebKit: JavaScriptCore options, __XPC_JSC_<opt>)
import { spawn } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import crypto from 'node:crypto'
import { createRequire } from 'node:module'

const args = process.argv.slice(2)
const opt = (k, d) => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : d }
const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..')
const require = createRequire(import.meta.url)
const pw = require(path.join(repo, 'desktop', 'node_modules', 'playwright', 'index.js'))
const root = path.resolve(opt('--root', path.join(repo, 'desktop', 'web', 'public')))
const page = opt('--page', '')
const url = opt('--url', '')
if (url && !/^https:\/\/[a-z0-9-]+\.zugzwang-site\.pages\.dev\/?$/.test(url)) throw new Error('--url takes a preview of zugzwang-site only: ' + url)
const outDir = path.resolve(opt('--out'))
const engines = opt('--engines', 'chromium,webkit').split(',')
const n = Number(opt('--n', '2000'))
const jsc = opt('--jsc', '')
const xpc = Object.fromEntries(jsc ? jsc.split(',').map((kv) => { const [k, v] = kv.split('='); return ['__XPC_JSC_' + k, v] }) : [])
const tagOf = (s) => s.length <= 80 ? s : s.slice(0, 40) + '_' + crypto.createHash('sha1').update(s).digest('hex').slice(0, 8)
const tag = jsc ? '-jsc-' + tagOf(jsc.replace(/[^A-Za-z0-9]+/g, '_')) : ''
fs.mkdirSync(outDir, { recursive: true })
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const say = (s) => console.log(new Date().toISOString().slice(11, 19) + ' ' + s)
let failed = 0
const summary = []
for (const engine of engines) {
  const port = 20000 + Math.floor(Math.random() * 20000)
  const extra = page ? ['--extra', '/realfix=' + path.resolve(page)] : []
  const server = url ? null : spawn(process.execPath, [path.join(repo, 'desktop', 'web', 'serve.mjs'), root, '--port', String(port), '--isolate', ...extra], { stdio: 'ignore' })
  const APP = url ? url.replace(/\/$/, '') + '/' : 'http://localhost:' + port + '/'
  const bypass = url ? new URL(url).hostname : 'localhost,127.0.0.1'
  if (server) await sleep(800)
  const prof = fs.mkdtempSync(path.join(os.tmpdir(), 'realfix-phone-' + engine + '-'))
  const ctx = await pw[engine].launchPersistentContext(prof, { headless: true, viewport: { width: 390, height: 844 }, deviceScaleFactor: 1,
    hasTouch: true, isMobile: engine !== 'firefox', serviceWorkers: 'allow', proxy: { server: 'http://127.0.0.1:9', bypass },
    ...(engine === 'webkit' && jsc ? { env: { ...process.env, ...xpc } } : {}) })
  const offMachine = [], pageErrors = []
  await ctx.route((u) => !u.href.startsWith(APP), (r) => { offMachine.push(r.request().url()); return r.abort() })
  const rec = { engine, jsc: engine === 'webkit' ? jsc : '', version: ctx.browser()?.version?.() || null, serverPid: server?.pid || null, offMachine, pageErrors }
  try {
    const p = await ctx.newPage()
    p.on('pageerror', (e) => pageErrors.push(String(e).slice(0, 300)))
    const t0 = Date.now()
    await p.goto(APP + 'realfix/?n=' + n)
    await p.waitForFunction(() => self.realfixResult, null, { timeout: 600000, polling: 500 })
    rec.seconds = (Date.now() - t0) / 1000
    const r = await p.evaluate(() => self.realfixResult)
    Object.assign(rec, { ran: r.ran, failed: r.failed, error: r.error, info: r.info, device: r.device, rows: r.rows })
    fs.writeFileSync(path.join(outDir, 'phone-' + engine + tag + '.txt'), r.text + '\n')
    await p.screenshot({ path: path.join(outDir, 'phone-' + engine + tag + '.png') })
    // the page's layout: nothing wider than the screen, the buttons at least 44 px
    rec.layout = await p.evaluate(() => ({ sideways: document.documentElement.scrollWidth - document.documentElement.clientWidth,
      buttons: [...document.querySelectorAll('button')].map((b) => Math.round(b.getBoundingClientRect().height)) }))
    if (r.failed || r.error || r.ran === 0) failed++
    if (rec.layout.sideways > 0 || rec.layout.buttons.some((h) => h < 44)) failed++
    say(engine + ': ' + r.ran + ' rows, ' + r.failed + ' failed' + (r.error ? ', error ' + r.error.slice(0, 200) : '') + ', ' + rec.seconds + ' s')
  } catch (e) {
    rec.error = String(e && e.stack || e).slice(0, 1500)
    failed++
    say(engine + ': ' + rec.error.slice(0, 300))
  } finally {
    await ctx.close().catch(() => {})
    server?.kill()
    fs.rmSync(prof, { recursive: true, force: true })
    fs.writeFileSync(path.join(outDir, 'phone-' + engine + tag + '.json'), JSON.stringify(rec, null, 1))
    summary.push(engine + ' ' + (rec.version || '') + ': ' + (rec.ran ?? 0) + ' rows, ' + (rec.failed ?? '?') + ' failed, skipped ' +
      (rec.rows || []).filter((x) => x.skipped).length + (rec.error ? ', error' : '') + ', off-machine refused ' + offMachine.length)
  }
}
console.log('realfix phone page: ' + summary.join('; '))
process.exit(failed ? 1 : 0)
