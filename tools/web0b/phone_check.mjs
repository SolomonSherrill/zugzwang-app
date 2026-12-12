// WEB-0b D (WEB.md X12): the phone page checked headless (Playwright, a 390x844 touch viewport): "Run both" runs the lite engine,
// then the full one, each result saved the moment it ends; a reload during the full engine's review leaves the lite result and
// "did not finish (the page reloaded …)"; a second visit takes the full engine from the cache. Prints JSON; screenshots to --shots.
//
//   node tools/web0b/phone_check.mjs --browser chromium [--url http://…/phone.html] [--shots <dir>] [--playwright <path>]
// Without --url it serves desktop/web/public itself (desktop/web/serve.mjs --isolate, its process id in the output) and stops it.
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
const pw = require(path.resolve(opt('--playwright', path.join(repo, 'desktop', 'node_modules', 'playwright', 'index.js'))))
const browserName = opt('--browser', 'chromium')
const shots = opt('--shots', null)
let url = opt('--url', null)
let server = null
if (!url) {
  server = spawn(process.execPath, [path.join(repo, 'desktop', 'web', 'serve.mjs'), path.join(repo, 'desktop', 'web', 'public'), '--port', '8798', '--isolate'], { stdio: 'ignore' })
  await new Promise((r) => setTimeout(r, 800))
  url = 'http://127.0.0.1:8798/phone.html'
}
const out = { browser: browserName, url, serverPid: server && server.pid, when: new Date().toISOString() }
const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'web0b-phone-'))
const ctx = await pw[browserName].launchPersistentContext(profile, { headless: true, viewport: { width: 390, height: 844 },
  hasTouch: browserName !== 'firefox', isMobile: browserName === 'chromium' })
const requests = []
ctx.on('request', (r) => requests.push(r.url()))
out.version = ctx.browser() ? ctx.browser().version() : null
const page = ctx.pages()[0] || await ctx.newPage()
const saved = () => page.evaluate(() => JSON.parse(localStorage.getItem('zugzwang-phone-test-v2') || '{}'))
try {
  await page.goto(url)
  await page.waitForFunction(() => !document.getElementById('both').disabled)
  // 1. Run both
  const t0 = Date.now()
  await page.click('#both')
  await page.waitForFunction(() => /Done/.test(document.getElementById('status').textContent), null, { timeout: 900000 })
  out.runBoth = { seconds: (Date.now() - t0) / 1000, saved: await saved(), text: await page.textContent('#out') }
  if (shots) await page.screenshot({ path: path.join(shots, 'phone2_' + browserName + '_done.png'), fullPage: true })
  // 2. the full engine again, the page reloaded in the middle of its review
  await page.click('#full')
  await page.waitForFunction(() => /reviewing, move [5-9]/.test(document.getElementById('status').textContent), null, { timeout: 300000 })
  const during = await saved()
  await page.reload()
  await page.waitForFunction(() => /Ready/.test(document.getElementById('status').textContent))
  out.reload = { runningBefore: during.running && { engine: during.running.engine, stage: during.running.stage, download: during.running.download },
    saved: await saved(), text: await page.textContent('#out'), kept: await page.textContent('#kept') }
  if (shots) await page.screenshot({ path: path.join(shots, 'phone2_' + browserName + '_reloaded.png'), fullPage: true })
  // layout checks: nothing outside the viewport, no horizontal overflow
  out.layout = await page.evaluate(() => {
    const vw = document.documentElement.clientWidth
    const outside = [...document.querySelectorAll('body *')].filter((e) => { const r = e.getBoundingClientRect(); return r.width && (r.left < 0 || r.right > vw + 0.5) }).map((e) => e.tagName + '#' + e.id)
    return { viewport: vw, outside, overflowX: document.documentElement.scrollWidth > vw }
  })
} catch (e) { out.error = String(e && e.message || e) }
out.foreignRequests = requests.filter((u) => !u.startsWith(new URL(url).origin)).length
out.requests = requests.length
await ctx.close()
if (server) server.kill()
fs.rmSync(profile, { recursive: true, force: true })
console.log(JSON.stringify(out, null, 1))
