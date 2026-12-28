// DESIGN-1 D (DS-F "taste calls from B: proposed with today's screenshot and the proposed one, never built in the run"): for each taste
// call in his read, the screen as it is today and the same screen with the change drawn in the browser only (a CSS rule changed through
// the page's own stylesheets, or a style set by script), nothing in the source. The website build in Chromium headless, and for what the
// website cannot show (Insights, the explorer) the desktop harness (desktop/harness/ux1Audit.ts with harness/design1Taste.ts: it builds
// the harness and starts a checkout sidecar, with the stockfish/ binary as every harness run, on a temp copy of the library and a temp
// data folder); the made-up library of WEB-1c in both; nothing outside the local server is reached. Last, pair_diff.out: each pair's
// differing pixels (any channel, threshold 0).
//   node tools/design1/taste_shots.mjs --root <site> --out <dir>      (writes <id>-today.png, <id>-proposed.png and taste_shots.json)
import { spawn } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import fs from 'node:fs'
import os from 'node:os'
import { spawnSync } from 'node:child_process'
import path from 'node:path'
import { createRequire } from 'node:module'
const args = process.argv.slice(2)
const opt = (k, d) => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : d }
const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..')
const pw = createRequire(import.meta.url)(path.join(repo, 'desktop', 'node_modules', 'playwright', 'index.js'))
const root = path.resolve(opt('--root', path.join(repo, 'desktop', 'web', 'public')))
const outDir = path.resolve(opt('--out', path.join(repo, 'review', 'scratch', 'design1', 'read')))
const lib = path.join(repo, 'review', 'scratch', 'web1c', 'libraries', 'library.db')
const port = 20000 + Math.floor(Math.random() * 20000)
const APP = 'http://localhost:' + port + '/'
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
fs.mkdirSync(outDir, { recursive: true })
const server = spawn(process.execPath, [path.join(repo, 'desktop', 'web', 'serve.mjs'), root, '--port', String(port), '--isolate'], { stdio: 'ignore' })
const watchdog = setTimeout(() => { server.kill(); process.exit(3) }, 1500000)
const out = { when: new Date().toISOString(), root, shots: {} }
await sleep(1500)

/** in the page: set *prop* to *value* on every rule whose selector, without Svelte's scoping classes, is *sel*; the count changed */
const OVERRIDE = (sel, prop, value) => {
  const norm = (s) => s.replace(/\.svelte-[a-z0-9]+/g, '').replace(/:where\(\)/g, '').replace(/\s+/g, ' ').trim()
  let n = 0
  const walk = (rs) => { for (const r of rs) { if (r.cssRules && !r.selectorText) walk(r.cssRules); else if (r.selectorText && r.selectorText.split(',').map(norm).includes(sel)) { r.style.setProperty(prop, value); n++ } } }
  for (const sh of document.styleSheets) { try { walk(sh.cssRules) } catch { /* another origin's sheet */ } }
  return n
}
async function overrideAll(page, list) {
  const n = []
  for (const [s, p, v] of list) n.push(await page.evaluate(new Function('a', 'return (' + OVERRIDE.toString() + ')(a[0], a[1], a[2])'), [s, p, v]))
  return n
}
async function shoot(page, id, clipSel, proposed, note) {
  if (clipSel) await page.locator(clipSel).first().scrollIntoViewIfNeeded({ timeout: 10000 }).catch(() => {})
  await sleep(400)
  const clip = clipSel ? await page.locator(clipSel).first().boundingBox().catch(() => null) : null
  const pad = 16
  const c = clip ? { x: Math.max(0, clip.x - pad), y: Math.max(0, clip.y - pad), width: clip.width + 2 * pad, height: clip.height + 2 * pad } : undefined
  const vp = page.viewportSize()
  if (c) { c.width = Math.min(c.width, vp.width - c.x); c.height = Math.min(c.height, vp.height - c.y) }
  await page.screenshot({ path: path.join(outDir, id + '-today.png'), clip: c })
  const applied = await proposed(page)
  await sleep(400)
  await page.screenshot({ path: path.join(outDir, id + '-proposed.png'), clip: c })
  out.shots[id] = { clip: clipSel, box: c ?? null, applied, note }
  console.log(id, JSON.stringify(applied))
}
async function importLibrary(page, phone) {
  if (phone) {
    await page.getByTestId('phone-tabs').waitFor({ timeout: 240000 })
    await page.getByTestId('phone-tabs').getByRole('button', { name: 'Settings' }).click()
  } else {
    await page.locator('nav[aria-label="Sidebar"]').waitFor({ timeout: 240000 })
    await nav(page, 'Settings')
  }
  // the phone's Settings lists its sections first: Your library opens it
  await page.getByTestId('settings-library').waitFor({ timeout: phone ? 15000 : 120000 }).catch(async () => { await page.getByRole('button', { name: /Your library|Library/ }).first().click(); await page.getByTestId('settings-library').waitFor({ timeout: 60000 }) })
  await page.getByLabel('Library file to import').setInputFiles(lib)
  await page.getByTestId('settings-library').locator('p.note[role=status]').waitFor({ timeout: 180000 })
}
async function nav(page, name) {
  const items = page.locator('nav[aria-label="Sidebar"] button.item:not(.game)')
  const names = await items.evaluateAll((bs) => bs.map((b) => (b.getAttribute('aria-label') || [...b.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join('') || '').trim()))
  await items.nth(names.findIndex((x) => x.startsWith(name))).click()
  await sleep(2500)
}
const fresh = async (page) => { await page.reload(); await page.locator('nav[aria-label="Sidebar"], [data-testid="phone-tabs"]').first().waitFor({ timeout: 240000 }); await sleep(2500) }

const browser = await pw.chromium.launch({ headless: true })
try {
  // ── the computer: 1440 x 900 ──
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 })
  await ctx.route((u) => !u.href.startsWith(APP), (x) => x.abort())
  await ctx.addInitScript(() => { try { localStorage.setItem('zugzwang-welcome', 'skipped') } catch {} })
  const page = await ctx.newPage()
  await page.goto(APP)
  await importLibrary(page, false)


  await nav(page, 'Games')
  await page.locator('.sq.white, .sq.black').first().waitFor({ timeout: 60000 }).catch(() => {})
  await shoot(page, 't-side-squares', 'ul:has(.sq)', (p) => overrideAll(p, [['.sq.white', 'background', 'var(--side-white)'], ['.sq.black', 'background', 'var(--side-black)']]), "Games' figures (Review several's Black square moves the same way)")

  await fresh(page); await nav(page, 'Home')
  await shoot(page, 't-spacing', null, (p) => p.evaluate(() => {
    // each gap, padding and margin off the scale (--space-1..8: 4, 6, 8, 12, 16, 20, 24, 28 px) and under 28 px moved to the nearest step (a tie goes down)
    const steps = [4, 6, 8, 12, 16, 20, 24, 28], props = ['gap', 'row-gap', 'column-gap', 'padding-top', 'padding-right', 'padding-bottom', 'padding-left', 'margin-top', 'margin-right', 'margin-bottom', 'margin-left']
    let n = 0
    for (const el of document.querySelectorAll('main *, nav *')) {
      const cs = getComputedStyle(el)
      for (const pr of props) {
        const v = parseFloat(cs.getPropertyValue(pr))
        if (v > 0 && v < 28 && !steps.includes(v)) { const t = steps.reduce((a, b) => (Math.abs(b - v) < Math.abs(a - v) ? b : a)); el.style.setProperty(pr, t + 'px'); n++ }
      }
    }
    return n + ' values moved to the nearest step'
  }), 'Home: every off-scale gap, padding and margin on screen moved to the nearest step')

  // another tab: the page the second tab shows
  const other = await ctx.newPage()
  await other.goto(APP)
  await other.locator('h1').first().waitFor({ timeout: 60000 }).catch(() => {})
  await sleep(1500)
  await shoot(other, 't-other-tab-heading', null, (p) => overrideAll(p, [["h1", 'font', 'var(--heading)']]), 'the page a second tab shows')
  await other.close()
  await ctx.close()

  // ── the phone: 390 x 844, touch ──
  const pctx = await browser.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true, deviceScaleFactor: 2 })
  await pctx.route((u) => !u.href.startsWith(APP), (x) => x.abort())
  await pctx.addInitScript(() => { try { localStorage.setItem('zugzwang-welcome', 'skipped') } catch {} })
  const ph = await pctx.newPage()
  await ph.goto(APP)
  await importLibrary(ph, true)
  const openReview = async () => {
    await ph.getByTestId('phone-tabs').getByRole('button', { name: 'Games' }).click()
    await ph.locator('[data-game-id]').first().click({ timeout: 60000 })
    await sleep(2500)
    if (await ph.getByTestId('phone-start-review').isVisible().catch(() => false)) { await ph.getByTestId('phone-start-review').click(); await sleep(1500) }
  }
  await openReview()
  await shoot(ph, 't-phone-radii', null, (p) => overrideAll(p, [['.big', 'border-radius', 'var(--radius-panel)'], ['.mid', 'border-radius', 'var(--radius-panel)'], ['.wide', 'border-radius', 'var(--radius-panel)'], ['.cbtn', 'border-radius', 'var(--radius-panel)']]), "the phone Review: ‹ and ›, Next moment, the card's buttons (Home's and Settings' phone cards move the same way)")
  // a quiet move: three engine lines, on a page fresh from the server (the shot before changed its stylesheets)
  await fresh(ph)
  await openReview()
  const next = ph.getByRole('button', { name: 'Next move (hold for the end)' })
  for (let i = 0; i < 30 && (await ph.locator('[data-testid="phone-lines"] .lrow').count()) < 3; i++) { await next.click(); await sleep(500) }
  await shoot(ph, 't-line-rows', null, async (p) => {
    const n = await overrideAll(p, [['.lrow', 'height', '44px']])
    await p.evaluate(() => { const l = document.querySelector('[data-testid="phone-lines"]'); if (l) l.style.height = l.querySelectorAll('.lrow').length * 44 + 8 + 'px' })
    return n
  }, "the phone Review on a quiet move: three engine lines (the review opens on one, so today's shot is the same screen as t-phone-radii's today)")
  await pctx.close()
} catch (e) {
  out.error = String(e).slice(0, 300)
} finally {
  await browser.close().catch(() => {})
  server.kill()
  clearTimeout(watchdog)
}
// ── the desktop harness (harness/design1Taste.ts) on a copy of the same made-up library: what the website cannot show ──
const HARNESS = {
  't-engine-grey': "Insights' endings panel (the desktop harness). The made-up library has no resigned game, so both shots draw the 'resigned' part at 30 % to show its colour",
  't-small-radii': "Insights' heat cells (the desktop harness). They are empty in the made-up library (no block has 30 analysed games), so the corners show faintly; the engine line's move highlight is the same 3 to 4 px change",
  't-disabled-close': "Insights' filters (the desktop harness): Reset is disabled until a filter is set; the second shot is one other cue (a dashed outline), what no would ask for",
  't-explorer-hover': "Review's explorer on Your games (the desktop harness): the pointer on the marked row, the game's next move",
  't-loading-dot': "Analysis: the explorer's dot while it looks the start position up (every reply held 4 s, shot at 2.5 s; the dot held still at full strength in both shots), and the shared one in its place (the desktop harness)",
}
{
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'd1taste-'))
  fs.mkdirSync(path.join(tmp, 'db')); fs.mkdirSync(path.join(tmp, 'data', 'books'), { recursive: true })
  for (const n of ['anon.db', 'long.db']) fs.copyFileSync(lib, path.join(tmp, 'db', n))
  const hout = path.join(tmp, 'shots')
  const r = spawnSync(process.execPath, ['harness/ux1Audit.ts', path.join(tmp, 'db'), hout], { cwd: path.join(repo, 'desktop'), stdio: 'inherit', timeout: 900000,
    env: { ...process.env, ZUGZWANG_DATA_DIR: path.join(tmp, 'data'), UX1_GAME: '1', UX1_SIZES: '1440x900', UX1_NO_SCREENS: '1', UX1_NO_KB: '1', UX1_STATES: 'harness/design1Taste.ts' } })
  const audit = fs.existsSync(path.join(hout, 'audit.json')) ? JSON.parse(fs.readFileSync(path.join(hout, 'audit.json'), 'utf8')) : []
  for (const [id, note] of Object.entries(HARNESS)) {
    const k = id.slice(2), err = audit.filter((x) => x.key?.startsWith('taste-' + k + '-') && (x.actErr || x.error)).map((x) => x.actErr || x.error)
    const ok = ['today', 'proposed'].every((s) => fs.existsSync(path.join(hout, 'taste-' + k + '-' + s + '@1440x900.crop.png')))
    if (ok && !err.length) for (const s of ['today', 'proposed']) fs.copyFileSync(path.join(hout, 'taste-' + k + '-' + s + '@1440x900.crop.png'), path.join(outDir, id + '-' + s + '.png'))
    out.shots[id] = ok && !err.length ? { source: 'desktop/harness/design1Taste.ts', box: audit.find((x) => x.key === 'taste-' + k + '-today@1440x900')?.markBox ?? null, note } : { source: 'desktop/harness/design1Taste.ts', error: (err[0] ?? 'no crop').slice(0, 200) }
  }
  out.harnessExit = r.status
  fs.rmSync(tmp, { recursive: true, force: true })
}
fs.writeFileSync(path.join(outDir, 'taste_shots.json'), JSON.stringify(out, null, 1) + '\n')
// each pair's differing pixels: any channel, threshold 0 (a corner's radius or a near shade changes few pixels by a few steps)
{
  const b = await pw.chromium.launch({ headless: true })
  const p = await b.newPage()
  await p.setContent('<body></body>')
  const res = {}
  for (const f of fs.readdirSync(outDir).filter((f) => f.endsWith('-today.png')).sort()) {
    const id = f.replace('-today.png', '')
    if (!fs.existsSync(path.join(outDir, id + '-proposed.png'))) continue
    res[id] = await p.evaluate(async ([a, c]) => {
      const load = async (s) => { const bin = Uint8Array.from(atob(s), (x) => x.charCodeAt(0)); const bm = await createImageBitmap(new Blob([bin], { type: 'image/png' })); const cv = new OffscreenCanvas(bm.width, bm.height); const g = cv.getContext('2d'); g.drawImage(bm, 0, 0); return g.getImageData(0, 0, bm.width, bm.height) }
      const A = await load(a), B = await load(c)
      if (A.width !== B.width || A.height !== B.height) return 'sizes differ'
      let n = 0, mx = 0, x0 = 1e9, y0 = 1e9, x1 = -1, y1 = -1
      for (let i = 0; i < A.data.length; i += 4) { const d = Math.max(Math.abs(A.data[i] - B.data[i]), Math.abs(A.data[i + 1] - B.data[i + 1]), Math.abs(A.data[i + 2] - B.data[i + 2])); if (d > 0) { n++; mx = Math.max(mx, d); const px = (i / 4) % A.width, py = Math.floor(i / 4 / A.width); x0 = Math.min(x0, px); y0 = Math.min(y0, py); x1 = Math.max(x1, px); y1 = Math.max(y1, py) } }
      return n + ' px differ (largest channel step ' + mx + ')' + (n ? ', box ' + (x1 - x0 + 1) + 'x' + (y1 - y0 + 1) + '@' + x0 + ',' + y0 : '') + ', image ' + A.width + 'x' + A.height
    }, [fs.readFileSync(path.join(outDir, f)).toString('base64'), fs.readFileSync(path.join(outDir, id + '-proposed.png')).toString('base64')])
  }
  await b.close()
  fs.writeFileSync(path.join(outDir, 'pair_diff.out'), '# each pair: <id>-today.png against <id>-proposed.png, pixels differing in any channel (threshold 0), measured ' + new Date().toISOString() + ' by tools/design1/taste_shots.mjs\n' + JSON.stringify(res, null, 1) + '\n')
}
console.log('wrote', Object.keys(out.shots).length, 'pairs to', outDir)
process.exit(0)
