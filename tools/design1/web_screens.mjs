// DESIGN-1 B2 (DESIGN.md "DESIGN-1", DS-B): the website's screens on computers and phones, headless, measured as numbers.
// Per browser (Chromium, WebKit) and profile (computers 1440 x 900 and 1280 x 720 with a mouse; phones 390 x 844 and 320 x 568 with
// touch; larger text: 390 x 844 at 130 %, laid out as 300 x 649): the first visit, then WEB-1c's made-up library imported
// (tools/web1c/library.py; never anyone's own), then every screen its navigation offers, a review's summary and a move. Per shot:
// slices of the screen's scroller (a full page, as the app scrolls inside its content), and the DOM checks as numbers: the page wider
// than the screen, boxes outside the screen sideways, text over text, text contrast below WCAG AA from the rendered colours (the
// text's colour and opacity over the first opaque background behind it, alpha composited; 4.5:1, or 3:1 for 18.66 px bold and 24 px
// and up), on touch targets under 44 px, and the layout shift while the screen loads (Chromium's Layout Instability API: the sum of
// shifts without input in the 2.5 s after the navigation; WebKit has no such API: "n/a").
//   node tools/design1/web_screens.mjs --root <site> --out <dir> [--engines chromium,webkit] [--profiles c1440,c1280,p390,p320,t130]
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
const outDir = path.resolve(opt('--out', path.join(repo, 'review', 'scratch', 'design1', 'b2', 'web')))
const engines = opt('--engines', 'chromium,webkit').split(',')
const PROFILES = {
  c1440: { viewport: { width: 1440, height: 900 }, touch: false }, c1280: { viewport: { width: 1280, height: 720 }, touch: false },
  p390: { viewport: { width: 390, height: 844 }, touch: true }, p320: { viewport: { width: 320, height: 568 }, touch: true },
  t130: { viewport: { width: 300, height: 649 }, touch: true },
}
const profiles = opt('--profiles', Object.keys(PROFILES).join(',')).split(',')
const lib = path.resolve(opt('--lib', path.join(repo, 'review', 'scratch', 'web1c', 'libraries', 'library.db')))
const port = Number(opt('--port', String(20000 + Math.floor(Math.random() * 20000))))
const APP = 'http://localhost:' + port + '/'
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const T0 = Date.now()
const say = (...a) => console.error('[' + ((Date.now() - T0) / 1000).toFixed(1) + ' s]', ...a)
fs.mkdirSync(outDir, { recursive: true })
const server = spawn(process.execPath, [path.join(repo, 'desktop', 'web', 'serve.mjs'), root, '--port', String(port), '--isolate'], { stdio: 'ignore' })
const out = { when: new Date().toISOString(), root, serverPid: server.pid, loadavg: os.loadavg(), shots: [], errors: [] }
const save = () => fs.writeFileSync(path.join(outDir, 'web_screens.json'), JSON.stringify(out, null, 1))
const maxSeconds = Number(opt('--max-seconds', '2400'))
setTimeout(() => { out.errors.push({ step: 'watchdog', error: 'stopped after ' + maxSeconds + ' s' }); save(); try { server.kill() } catch {}; process.exit(3) }, maxSeconds * 1000).unref()
await sleep(800)

function initProbe() {
  window.__cls = []
  try { new PerformanceObserver((l) => { for (const e of l.getEntries()) if (!e.hadRecentInput) window.__cls.push({ t: e.startTime, v: e.value }) }).observe({ type: 'layout-shift', buffered: true }); window.__clsOk = true } catch { window.__clsOk = false }
}
function checks() {
  const W = innerWidth, H = innerHeight
  const res = { docW: document.documentElement.scrollWidth > W + 1 ? document.documentElement.scrollWidth : 0, outside: [], overlaps: [], contrast: [], small: [] }
  const shown = (el) => { const r = el.getBoundingClientRect(); if (r.width < 1 || r.height < 1) return false; const s = getComputedStyle(el); return s.visibility !== 'hidden' && s.display !== 'none' && +s.opacity > 0.05 }
  const id = (el) => { const c = typeof el.className === 'string' ? el.className.replace(/svelte-\w+/g, '').trim().split(/\s+/).slice(0, 2).join('.') : ''; const t = el.getAttribute('data-testid'); return el.tagName.toLowerCase() + (c ? '.' + c : '') + (t ? '[' + t + ']' : '') }
  const inBoard = (el) => !!el.closest('cg-board, cg-container, .cg-wrap, svg, canvas')
  const texts = []
  for (const el of document.querySelectorAll('body *')) {
    if (inBoard(el) || !shown(el) || el.closest('[aria-hidden="true"]')) continue
    const own = [...el.childNodes].filter((n) => n.nodeType === 3 && n.textContent.trim())
    if (!own.length) continue
    const rg = document.createRange(); rg.selectNodeContents(el)
    const r = el.getBoundingClientRect()
    if (r.bottom < 0 || r.top > H) continue
    texts.push({ el, r, s: own.map((n) => n.textContent.trim()).join(' ').slice(0, 40) })
    if (r.right > W + 1 || r.left < -1) { let sc = false; for (let p = el.parentElement; p; p = p.parentElement) { const o = getComputedStyle(p).overflowX; if ((o === 'auto' || o === 'scroll') && p.scrollWidth > p.clientWidth) { sc = true; break } } if (!sc) res.outside.push({ k: id(el), text: texts[texts.length - 1].s, lr: [Math.round(r.left), Math.round(r.right)] }) }
  }
  const parse = (c) => { const m = c.match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(/[ ,/]+/).filter(Boolean).map(Number); return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1] }
  const lum = ([r, g, b]) => { const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4) }; return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b) }
  const over = (top, bot) => { const a = top[3]; return [top[0] * a + bot[0] * (1 - a), top[1] * a + bot[1] * (1 - a), top[2] * a + bot[2] * (1 - a), 1] }
  const bgOf = (el) => { const layers = []; let opacity = 1; for (let p = el; p; p = p.parentElement) { const s = getComputedStyle(p); opacity *= +s.opacity; if (s.backgroundImage && s.backgroundImage !== 'none') return null; const c = parse(s.backgroundColor); if (c && c[3] > 0) { layers.push(c); if (c[3] >= 1) break } } let bg = [16, 17, 19, 1]; for (let i = layers.length - 1; i >= 0; i--) bg = over(layers[i], bg); return { bg, opacity } }
  for (const t of texts) {
    const s = getComputedStyle(t.el)
    const fg = parse(s.color); if (!fg) continue
    const b = bgOf(t.el); if (!b) continue
    const f = over([fg[0], fg[1], fg[2], fg[3] * b.opacity], b.bg)
    const L1 = lum(f), L2 = lum(b.bg), ratio = (Math.max(L1, L2) + 0.05) / (Math.min(L1, L2) + 0.05)
    const px = parseFloat(s.fontSize), bold = +s.fontWeight >= 700
    const need = px >= 24 || (bold && px >= 18.66) ? 3 : 4.5
    const disabled = !!t.el.closest('button:disabled, [aria-disabled="true"], input:disabled, select:disabled')
    if (ratio < need) res.contrast.push({ k: id(t.el), text: t.s, ratio: +ratio.toFixed(2), need, disabled, fg: s.color, px })
  }
  for (let i = 0; i < texts.length && res.overlaps.length < 30; i++) for (let j = i + 1; j < texts.length; j++) {
    const a = texts[i], b = texts[j]
    if (a.el.contains(b.el) || b.el.contains(a.el)) continue
    const ox = Math.min(a.r.right, b.r.right) - Math.max(a.r.left, b.r.left), oy = Math.min(a.r.bottom, b.r.bottom) - Math.max(a.r.top, b.r.top)
    if (ox < 3 || oy < 3) continue
    const cx = (Math.max(a.r.left, b.r.left) + Math.min(a.r.right, b.r.right)) / 2, cy = (Math.max(a.r.top, b.r.top) + Math.min(a.r.bottom, b.r.bottom)) / 2
    const h = document.elementFromPoint(cx, cy)
    if (!h || !((a.el.contains(h) || h.contains(a.el)) || (b.el.contains(h) || h.contains(b.el)))) continue
    res.overlaps.push({ a: a.s, b: b.s, box: [Math.round(cx), Math.round(cy), Math.round(ox), Math.round(oy)] })
  }
  if (matchMedia('(pointer: coarse)').matches) for (const el of document.querySelectorAll('button, a[href], input:not([type=hidden]), select, [role=button], [role=tab]')) {
    if (!shown(el) || el.disabled || el.closest('[aria-hidden="true"]')) continue
    const r = el.getBoundingClientRect(); if (r.bottom < 0 || r.top > H) continue
    const lab = el.closest('label'); const lr = lab ? lab.getBoundingClientRect() : r
    const w = Math.max(r.width, lr.width), h = Math.max(r.height, lr.height)
    const inline = el.tagName === 'A' && getComputedStyle(el).display === 'inline'
    if (!inline && (w < 44 || h < 44) && el.type !== 'range') res.small.push({ k: id(el), name: (el.getAttribute('aria-label') || el.textContent || '').trim().slice(0, 30), wh: [Math.round(w), Math.round(h)] })
  }
  res.cls = window.__clsOk ? +window.__cls.reduce((s, e) => s + e.v, 0).toFixed(4) : 'n/a'
  return res
}
async function shoot(page, engine, prof, state) {
  const base = engine + '-' + prof + '-' + state
  const c = await page.evaluate(checks).catch((e) => ({ error: String(e).slice(0, 200) }))
  // slices of the biggest scroller: the whole page
  const slices = []
  const sc = await page.evaluate(() => { let best = null, a = 0; for (const e of document.querySelectorAll('body *')) { const s = getComputedStyle(e); if (!/(auto|scroll)/.test(s.overflowY) || e.scrollHeight <= e.clientHeight + 2 || e.clientHeight < 120) continue; const r = e.getBoundingClientRect(); if (r.width * r.height > a) { a = r.width * r.height; best = e } } document.querySelectorAll('[data-d1-scroller]').forEach((e) => e.removeAttribute('data-d1-scroller')); if (!best) return null; best.setAttribute('data-d1-scroller', ''); return { sh: best.scrollHeight, ch: best.clientHeight } })
  const n = sc ? Math.min(6, Math.ceil(sc.sh / sc.ch)) : 1
  for (let i = 0; i < n; i++) {
    if (sc) await page.evaluate((y) => { const e = document.querySelector('[data-d1-scroller]'); if (e) e.scrollTop = y }, i * sc.ch)
    await sleep(150)
    const f = base + (n > 1 ? '-' + (i + 1) : '') + '.png'
    await page.screenshot({ path: path.join(outDir, f) })
    slices.push(f)
  }
  if (sc) await page.evaluate(() => { const e = document.querySelector('[data-d1-scroller]'); if (e) e.scrollTop = 0 })
  out.shots.push({ engine, profile: prof, state, slices, scroll: sc, ...c })
  save()
  say(base, 'contrast', c.contrast?.length, 'overlaps', c.overlaps?.length, 'cls', c.cls)
}
async function nav(page, touch, label) {
  if (touch) { const tabs = page.getByTestId('phone-tabs'); if (await tabs.isVisible().catch(() => false)) { await tabs.getByRole('button', { name: label }).click(); return } if (await page.getByTestId('phone-review').isVisible().catch(() => false)) { await page.getByTestId('phone-review').getByRole('button', { name: /^Back to/ }).first().click().catch(() => {}); await sleep(800); await page.getByTestId('phone-tabs').getByRole('button', { name: label }).click(); return } }
  // the sidebar's items by their own text (a count badge or a live dot is not part of it)
  const items = page.locator('nav[aria-label="Sidebar"] button.item:not(.game)')
  const names = await items.evaluateAll((bs) => bs.map((b) => (b.getAttribute('aria-label') || [...b.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join('') || b.querySelector('.rl')?.textContent || '').trim()))
  const i = names.indexOf(label)
  if (i < 0) throw new Error('no sidebar item ' + label + ' in ' + names.join(', '))
  await items.nth(i).click()
}
const resetCls = (page) => page.evaluate(() => { window.__cls = [] }).catch(() => {})
const browsers = []
async function ctxFor(engine, prof, skipWelcome) {
  const p = PROFILES[prof]
  const opts = { viewport: p.viewport, deviceScaleFactor: 1, hasTouch: p.touch, isMobile: p.touch && engine !== 'firefox', acceptDownloads: true }
  const ctx = engine === 'webkit'
    ? await pw.webkit.launchPersistentContext(fs.mkdtempSync(path.join(os.tmpdir(), 'd1-ws-')), { headless: true, proxy: { server: 'http://127.0.0.1:9', bypass: 'localhost,127.0.0.1' }, ...opts })
    : await (browsers[browsers.length] = await pw[engine].launch({ headless: true })).newContext(opts)
  await ctx.route((u) => !u.href.startsWith(APP), (r) => r.abort())
  if (skipWelcome) await ctx.addInitScript(() => localStorage.setItem('zugzwang-welcome', 'skipped'))
  await ctx.addInitScript(initProbe)
  return ctx
}
for (const engine of engines) for (const prof of profiles) {
  const touch = PROFILES[prof].touch
  let ctx
  try {
    // the first visit
    ctx = await ctxFor(engine, prof, false)
    let page = await ctx.newPage()
    page.on('pageerror', (e) => out.errors.push({ engine, prof, pageerror: String(e).slice(0, 200) }))
    await page.goto(APP)
    await page.getByTestId('first-visit').waitFor({ timeout: 180000 }).catch(() => {})
    await sleep(2500)
    await shoot(page, engine, prof, 'first-visit')
    await ctx.close().catch(() => {})
    // the library, then each screen
    ctx = await ctxFor(engine, prof, true)
    page = await ctx.newPage()
    page.on('pageerror', (e) => out.errors.push({ engine, prof, pageerror: String(e).slice(0, 200) }))
    page.on('console', (m) => { if (m.type() === 'error') out.errors.push({ engine, prof, console: m.text().slice(0, 200) }) })
    await page.goto(APP)
    await page.locator(touch ? '[data-testid="phone-tabs"]' : 'nav[aria-label="Sidebar"]').first().waitFor({ timeout: 180000 })
    await page.setViewportSize({ width: 1440, height: 940 }); await sleep(600)
    await nav(page, false, 'Settings')
    await page.getByTestId('settings-library').waitFor({ timeout: 120000 })
    await page.getByLabel('Library file to import').setInputFiles(lib)
    await page.getByTestId('settings-library').locator('p.note[role=status]').waitFor({ timeout: 120000 })
    await sleep(1200)
    await page.setViewportSize(PROFILES[prof].viewport); await sleep(800)
    const labels = touch
      ? await page.getByTestId('phone-tabs').getByRole('button').evaluateAll((bs) => bs.map((b) => (b.getAttribute('aria-label') || b.textContent || '').trim()))
      : await page.locator('nav[aria-label="Sidebar"] button.item:not(.game)').evaluateAll((bs) => bs.map((b) => (b.getAttribute('aria-label') || [...b.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join('') || b.querySelector('.rl')?.textContent || '').trim()))
    const screens = [...new Set(labels.filter((l) => l && !/^(Search|Collapse|Expand|⌘|Command)/.test(l)))].slice(0, 14)
    out.errors.push({ engine, prof, note: 'screens: ' + screens.join(', ') })
    for (const s of screens) {
      try { await resetCls(page); await nav(page, touch, s); await sleep(2500); await shoot(page, engine, prof, 'screen-' + s.replace(/[^A-Za-z0-9]+/g, '_').slice(0, 20)) } catch (e) { out.errors.push({ engine, prof, screen: s, error: String(e).slice(0, 200) }) }
    }
    // a review: the summary (or the report), then a move
    try {
      await nav(page, touch, 'Games'); await sleep(1500)
      await resetCls(page)
      await page.locator('[data-game-id]').first().click({ timeout: 60000 }); await sleep(3000)
      await shoot(page, engine, prof, 'review')
      if (touch) { if (await page.getByTestId('phone-start-review').isVisible().catch(() => false)) await page.getByTestId('phone-start-review').click(); await sleep(1200); const nm = page.getByTestId('phone-next-moment'); if (await nm.isEnabled().catch(() => false)) { await nm.click(); await sleep(1500) } }
      else { const mt = page.getByRole('tab', { name: /^Moves/ }); if (await mt.count()) { await mt.first().click(); await sleep(1500) } const nx = page.getByRole('button', { name: 'Next move', exact: true }).first(); for (let i = 0; i < 12; i++) await nx.click().catch(() => {}); await sleep(1200) }
      await shoot(page, engine, prof, 'review-move')
    } catch (e) { out.errors.push({ engine, prof, step: 'review', error: String(e).slice(0, 200) }) }
  } catch (e) { say(engine, prof, 'error', String(e).slice(0, 200)); out.errors.push({ engine, prof, error: String(e).slice(0, 400) }) }
  await ctx?.close().catch(() => {})
}
for (const b of browsers) await b.close().catch(() => {})
server.kill()
save()
console.log('wrote ' + path.join(outDir, 'web_screens.json') + ': ' + out.shots.length + ' shots, ' + out.errors.filter((e) => e.error || e.pageerror).length + ' errors')
process.exit(0)
