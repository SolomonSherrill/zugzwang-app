// WEB-1b C (WEB.md "WEB-1b"): the new notice and bar, screenshotted headlessly with DOM checks (clipping, overflow), and a pixel diff
// of an unchanged screen (Settings) between today's build and the fixed one, computed in the browser (canvas), reported as numbers.
//   node tools/web1b/shots.mjs --before <site> --after <site> --out <folder>
import { spawn } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import fs from 'node:fs'
import path from 'node:path'
import { createRequire } from 'node:module'
const args = process.argv.slice(2)
const opt = (k, d) => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : d }
const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..')
const require = createRequire(import.meta.url)
const pw = require(path.join(repo, 'desktop', 'node_modules', 'playwright', 'index.js'))
const outDir = opt('--out')
fs.mkdirSync(outDir, { recursive: true })
const serve = (root, port) => spawn(process.execPath, [path.join(repo, 'desktop', 'web', 'serve.mjs'), root, '--port', String(port), '--isolate', '--pages'], { stdio: 'ignore' })
const sA = serve(opt('--after'), 8870), sB = serve(opt('--before'), 8871)
await new Promise((r) => setTimeout(r, 800))
const A = 'http://localhost:8870/', B = 'http://localhost:8871/'
const out = { when: new Date().toISOString(), shots: [] }
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const welcomed = () => { try { localStorage.setItem('zugzwang-welcome', 'skipped') } catch (e) {} }
const domCheck = (page, sel) => page.evaluate((sel) => {
  const vw = innerWidth, vh = innerHeight
  const el = document.querySelector(sel)
  if (!el) return { found: false }
  const r = el.getBoundingClientRect()
  const kids = Array.from(el.querySelectorAll('*')).map((k) => ({ k, r: k.getBoundingClientRect() })).filter((x) => x.r.width && x.r.height)
  const clipped = kids.filter((x) => x.r.left < r.left - 0.5 || x.r.right > r.right + 0.5 || x.r.top < r.top - 0.5 || x.r.bottom > r.bottom + 0.5).map((x) => x.k.tagName + '.' + x.k.className)
  return { found: true, box: [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)], insideViewport: r.left >= 0 && r.top >= 0 && r.right <= vw && r.bottom <= vh,
    childrenOutside: clipped, docOverflowX: document.documentElement.scrollWidth > document.documentElement.clientWidth,
    elOverflow: el.scrollWidth > el.clientWidth + 1 || el.scrollHeight > el.clientHeight + 1 }
}, sel)
async function shot(page, name, sel) {
  const file = path.join(outDir, name + '.png')
  await page.screenshot({ path: file })
  const rec = { file: path.relative(repo, file), checks: sel ? await domCheck(page, sel) : null }
  out.shots.push(rec)
  return file
}
async function pixelDiff(page, f1, f2) {
  const d1 = 'data:image/png;base64,' + fs.readFileSync(f1).toString('base64'), d2 = 'data:image/png;base64,' + fs.readFileSync(f2).toString('base64')
  return page.evaluate(async ([a, b]) => {
    const load = (s) => new Promise((r) => { const i = new Image(); i.onload = () => r(i); i.src = s })
    const [i1, i2] = await Promise.all([load(a), load(b)])
    const w = Math.min(i1.width, i2.width), h = Math.min(i1.height, i2.height)
    const px = (img) => { const c = document.createElement('canvas'); c.width = w; c.height = h; const x = c.getContext('2d'); x.drawImage(img, 0, 0); return x.getImageData(0, 0, w, h).data }
    const p1 = px(i1), p2 = px(i2)
    let n = 0, x0 = w, y0 = h, x1 = -1, y1 = -1
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { const k = (y * w + x) * 4; if (p1[k] !== p2[k] || p1[k + 1] !== p2[k + 1] || p1[k + 2] !== p2[k + 2]) { n++; if (x < x0) x0 = x; if (y < y0) y0 = y; if (x > x1) x1 = x; if (y > y1) y1 = y } }
    return { changed: n, of: w * h, box: n ? [x0, y0, x1 - x0 + 1, y1 - y0 + 1] : null }
  }, [d1, d2])
}
const browser = await pw.chromium.launch({ headless: true, channel: 'chromium' })
try {
  for (const [w, h, tag] of [[1440, 900, '1440'], [390, 844, '390']]) {
    const ctx = await browser.newContext({ viewport: { width: w, height: h } })
    await ctx.addInitScript(welcomed)
    const a = await ctx.newPage()
    await a.goto(A)
    await a.getByRole('button', { name: 'Settings' }).first().waitFor({ timeout: 120000 }).catch(() => {})
    await sleep(2500)
    await a.evaluate(() => { const i = document.createElement('input'); i.style.position = 'fixed'; i.style.left = '-200px'; document.body.appendChild(i); i.value = 'typed, not sent' })
    const b = await ctx.newPage()
    await b.goto(A)
    await b.getByTestId('other-tab').waitFor({ timeout: 30000 })
    await b.waitForFunction(() => document.querySelectorAll('[data-testid="other-tab"] p.warn').length > 0, null, { timeout: 5000 }).catch(() => {})
    await shot(b, 'other-tab-' + tag, '[data-testid="other-tab"] .card')
    await ctx.close()
  }
  // the update bar: a busy page that learns a newer build is deployed
  {
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } })
    await ctx.addInitScript(welcomed)
    const p = await ctx.newPage()
    await p.goto(A)
    await p.getByRole('button', { name: 'Settings' }).first().waitFor({ timeout: 120000 })
    await sleep(2500)
    await p.evaluate(() => { const i = document.createElement('input'); i.style.position = 'fixed'; i.style.left = '-200px'; document.body.appendChild(i); i.value = 'typed, not sent' })
    await p.route('**/version.json*', (r) => r.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ build: 'ffffffffffffffff' }) }))
    await p.evaluate(() => document.dispatchEvent(new Event('visibilitychange')))
    await p.getByTestId('web-update').waitFor({ timeout: 10000 })
    await sleep(400)
    await shot(p, 'update-bar-1440', '[data-testid="web-update"]')
    await ctx.close()
  }
  // an unchanged screen, before and after: Settings on an empty library
  const files = {}
  for (const [base, tag] of [[B, 'before'], [A, 'after']]) {
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } })
    await ctx.addInitScript(welcomed)
    const p = await ctx.newPage()
    await p.goto(base)
    await p.getByRole('button', { name: 'Settings' }).first().click({ timeout: 120000 })
    await p.getByTestId('settings-library').waitFor({ timeout: 120000 })
    await sleep(3000)
    files[tag] = await shot(p, 'settings-' + tag + '-1440', null)
    await ctx.close()
  }
  const ctx = await browser.newContext()
  const p = await ctx.newPage()
  out.settingsDiff = await pixelDiff(p, files.before, files.after)
  await ctx.close()
} catch (e) {
  out.error = String(e && e.stack || e).slice(0, 1500)
} finally {
  await browser.close()
  sA.kill(); sB.kill()
}
fs.writeFileSync(path.join(outDir, 'shots.json'), JSON.stringify(out, null, 1))
console.log(JSON.stringify(out, null, 1))
