// WEB-1c C1 (WEB.md V5, V4): the phone Review's own checks, headless, touch emulated, in Chromium and WebKit, on a built site:
// - each state (the summary, a move, a moment with its card partway, the whole card, your line, Try it, the end by a hold, the
//   reviewing animation, landscape, 320 and 360 px) shot and measured: the board's and the bottom bar's boxes (they must not move
//   between the move states), the page wider than the screen, targets under 44 px inside the screen, text cut inside its box;
// - the screen kept on: navigator.wakeLock requests and releases counted while a review runs (a stub records them);
// - B4: one made-up game reviewed with the board's animation and without it (localStorage zugzwang.phoneReplay=off), 3 runs each
//   at 4x CPU throttle (Chromium), the review's seconds per run.
// Libraries are made up or public games (tools/web1c/library.py), never anyone's own.
//
//   node tools/web1c/phone_review.mjs --root <site> --out <dir> --lib <reviewed.db> --lib0 <unreviewed.db> [--engines chromium,webkit]
//        [--port 8851] [--b4 3] [--only states|running|b4]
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
const root = path.resolve(opt('--root', path.join(repo, 'desktop', 'web', 'public')))
const outDir = path.resolve(opt('--out', path.join(repo, 'review', 'scratch', 'web1c', 'phone-review')))
const lib = path.resolve(opt('--lib', ''))
const lib0 = path.resolve(opt('--lib0', ''))
// a fresh range each run by default (WebKit keeps storage by origin, so a port an earlier run used may hold its games)
const port = Number(opt('--port', String(20000 + Math.floor(Math.random() * 20000))))
const engines = opt('--engines', 'chromium,webkit').split(',')
const b4Runs = Number(opt('--b4', '3'))
const only = opt('--only', '')
fs.mkdirSync(outDir, { recursive: true })
// one server per browser context, each on its own port: WebKit keeps a site's storage by origin across profiles (a fresh
// profile found the last one's games, measured 2026-12-13), so each context gets an origin no earlier context used
const out = { when: new Date().toISOString(), root, serverPids: [], engines, states: [], moved: [], wake: {}, b4: {}, errors: [], pageErrors: [] }
let nextPort = port
const servers = []
function startServer() {
  const p = nextPort++
  const s = spawn(process.execPath, [path.join(repo, 'desktop', 'web', 'serve.mjs'), root, '--port', String(p), '--isolate'], { stdio: 'ignore' })
  servers.push(s)
  out.serverPids.push(s.pid)
  return { url: 'http://localhost:' + p + '/', server: s }
}
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
// progress on stderr, and the results written after every step (a run stopped part-way keeps what it measured)
const t0run = Date.now()
const say = (s) => console.error('[' + Math.round((Date.now() - t0run) / 1000) + ' s] ' + s)
const save = () => fs.writeFileSync(path.join(outDir, 'phone_review.json'), JSON.stringify(out, null, 1))
// every step has a ceiling, so a call with no timeout of its own cannot hold the run
const within = (p, ms, label) => Promise.race([p, sleep(ms).then(() => { throw new Error(label + ': no answer in ' + ms / 1000 + ' s') })])

// the screen's measures, in the page
const MEASURE = () => {
  const box = (s) => { const e = document.querySelector(s); if (!e) return null; const r = e.getBoundingClientRect(); return [Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height)] }
  const doc = document.scrollingElement
  const pr = document.querySelector('[data-testid="phone-review"]')
  const small = []
  const cut = []
  if (pr) {
    for (const e of pr.querySelectorAll('button, a[href], [role="button"], input, select')) {
      const r = e.getBoundingClientRect()
      if (!r.width || !r.height) continue
      const cs = getComputedStyle(e)
      if (cs.visibility === 'hidden') continue
      // an engine line's row is a dense list's row (30 px, the full width): listed apart
      const dense = e.classList.contains('lrow')
      if (r.width < 44 || r.height < 44) small.push({ t: (e.getAttribute('aria-label') || e.textContent || '').trim().slice(0, 40), w: Math.round(r.width), h: Math.round(r.height), dense })
    }
    for (const e of pr.querySelectorAll('*')) {
      if (e.closest('svg, cg-container, .cg-wrap, .mstrip, .cbody')) continue
      const cs = getComputedStyle(e)
      if (!['hidden', 'clip'].includes(cs.overflowX) || cs.textOverflow === 'ellipsis') continue
      if (e.scrollWidth > e.clientWidth + 1 && e.textContent.trim()) cut.push({ t: e.textContent.trim().slice(0, 50), over: e.scrollWidth - e.clientWidth })
    }
  }
  return {
    vw: innerWidth, vh: innerHeight,
    stage: pr?.getAttribute('data-stage') ?? null,
    pageOverflowX: Math.max(0, doc.scrollWidth - doc.clientWidth),
    screenOverflowY: pr ? Math.max(0, pr.scrollHeight - pr.clientHeight) : null,
    board: box('[data-testid="phone-board"]'),
    bar: box('[data-testid="phone-bottom-bar"]'),
    lines: box('[data-testid="phone-lines"]'),
    card: document.querySelector('[data-testid="phone-card"]')?.getAttribute('data-height') ?? null,
    current: document.querySelector('.mstrip [aria-current="true"]')?.textContent?.trim() ?? null,
    lastMove: document.querySelector('.mstrip .mv:last-child')?.textContent?.trim() ?? null,
    tabs: !!document.querySelector('[data-testid="phone-tabs"]'),
    small, cut,
  }
}

async function nav(page, label) {
  await sleep(500)
  const tabs = page.getByTestId('phone-tabs')
  if (await tabs.isVisible().catch(() => false)) await tabs.getByRole('button', { name: label }).click()
  else await page.getByRole('navigation', { name: 'Sidebar' }).getByRole('button', { name: new RegExp('^' + label) }).first().click()
  await sleep(1200)
}
async function importLibrary(page, file) {
  await page.setViewportSize({ width: 1440, height: 940 })
  await sleep(500)
  await nav(page, 'Settings')
  await page.getByTestId('settings-library').waitFor({ timeout: 120000 })
  await page.getByLabel('Library file to import').setInputFiles(file)
  say('import started')
  await page.getByTestId('settings-library').locator('p.note[role=status]').waitFor({ timeout: 120000 })
  const t = (await page.getByTestId('settings-library').locator('p.note[role=status]').textContent()).trim()
  await sleep(1500)
  return t
}
const WAKE_STUB = () => {
  window.__wake = { requests: 0, releases: 0 }
  const fake = { request: async () => { window.__wake.requests++; const s = { released: false, release: async () => { if (!s.released) { s.released = true; window.__wake.releases++ } } }; return s } }
  try { Object.defineProperty(navigator, 'wakeLock', { value: fake, configurable: true }) } catch { /* read only */ }
}
// WebKit's throwaway profiles refuse the site's storage (OPFS UnknownError, measured 2026-12-13): a fresh persistent profile per
// context there. Every request off this server is refused (the site's API is production's: never called from a test).
const os = await import('node:os')
async function newPage(browser, engine) {
  const { url: APP, server } = startServer()
  await sleep(800)
  const opts = { viewport: { width: 390, height: 844 }, deviceScaleFactor: 1, hasTouch: true, isMobile: true, serviceWorkers: 'allow' }
  const ctx = engine === 'webkit'
    ? await pw.webkit.launchPersistentContext(fs.mkdtempSync(path.join(os.tmpdir(), 'web1c-wk-')), { headless: true, proxy: { server: 'http://127.0.0.1:9', bypass: 'localhost,127.0.0.1' }, ...opts })
    : await browser.newContext(opts)
  await ctx.route((u) => !u.href.startsWith(APP), (r) => r.abort())
  await ctx.addInitScript(WAKE_STUB)
  const page = await ctx.newPage()
  page.on('pageerror', (e) => out.pageErrors.push({ engine, e: String(e).slice(0, 300) }))
  await page.goto(APP)
  await page.waitForLoadState('load')
  await sleep(1500)
  ctx.on('close', () => server.kill())
  return { ctx, page }
}
async function shot(page, engine, name, view) {
  if (view) { await page.setViewportSize({ width: view[0], height: view[1] }); await sleep(900) }
  const m = await page.evaluate(MEASURE)
  const file = path.join(outDir, engine, name + '-' + m.vw + 'x' + m.vh + '.png')
  fs.mkdirSync(path.dirname(file), { recursive: true })
  await page.screenshot({ path: file })
  const rec = { engine, name, file: path.relative(repo, file), ...m }
  out.states.push(rec)
  say(engine + ' ' + name + ' ' + m.vw + 'x' + m.vh + ' (' + m.stage + ')')
  save()
  return rec
}
async function openFirstGame(page) {
  await page.setViewportSize({ width: 390, height: 844 })
  await sleep(600)
  await nav(page, 'Games')
  const row = page.locator('[data-game-id]').first()
  await row.waitFor({ timeout: 60000 })
  await row.click()
  await page.getByTestId('phone-review').waitFor({ timeout: 30000 })
  await page.waitForFunction(() => document.querySelector('[data-testid="phone-review"]')?.getAttribute('data-stage') !== 'loading', null, { timeout: 30000 })
  await sleep(1200)
}

for (const engine of engines) {
  const browser = await pw[engine].launch({ headless: true })
  try {
    // ── the states of a reviewed game ──
    if (!only || only === 'states') try { await within((async () => {
      const { ctx, page } = await newPage(browser, engine)
      out['import-' + engine] = await importLibrary(page, lib)
      await openFirstGame(page)
      await shot(page, engine, 'summary')
      await shot(page, engine, 'summary', [360, 780])
      await shot(page, engine, 'summary', [844, 390])
      await page.setViewportSize({ width: 390, height: 844 }); await sleep(600)
      await page.getByTestId('phone-start-review').click(); await sleep(1200)
      const moves = []
      moves.push(await shot(page, engine, 'move-1'))
      await page.getByTestId('phone-next-moment').click(); await sleep(1500)
      moves.push(await shot(page, engine, 'moment'))
      await page.getByTestId('phone-verdict').click(); await sleep(900)
      moves.push(await shot(page, engine, 'card-full'))
      await page.getByTestId('phone-verdict').click(); await sleep(700)
      // Try it, from the card partway at the first moment that offers it (a moment of the user's own)
      const tryBtn = page.getByTestId('phone-card').getByRole('button', { name: /Try it/ })
      for (let k = 0; k < 8 && !(await tryBtn.count()); k++) {
        const nm = page.getByTestId('phone-next-moment')
        if (await nm.isDisabled()) break
        await nm.click(); await sleep(1200)
      }
      if (await tryBtn.count()) {
        await tryBtn.first().click(); await sleep(1200)
        moves.push(await shot(page, engine, 'try'))
        await page.getByTestId('phone-bottom-bar').getByRole('button', { name: 'Back to game' }).click(); await sleep(1000)
      } else out.notes = [...(out.notes ?? []), engine + ': no moment of the first game offers Try it (on the website a moment needs a single best answer); the later games are tried after'] 
      // your line: the second engine line played
      const lrows = page.getByTestId('phone-lines').locator('button.lrow')
      if (await lrows.count() > 1) {
        await lrows.nth(1).click(); await sleep(1500)
        moves.push(await shot(page, engine, 'your-line'))
        await page.getByTestId('phone-your-line').getByRole('button', { name: 'Back to game' }).click(); await sleep(1000)
      } else out.errors.push({ engine, step: 'your-line', error: 'fewer than 2 engine lines' })
      // a hold on › goes to the end
      const fwd = page.getByRole('button', { name: /^Next move/ })
      const fb = await fwd.boundingBox()
      await page.mouse.move(fb.x + fb.width / 2, fb.y + fb.height / 2)
      await page.mouse.down(); await sleep(800); await page.mouse.up(); await sleep(1200)
      moves.push(await shot(page, engine, 'held-to-end'))
      // the board and the bottom bar against the first move's (the summary's bar too: the same box)
      const ref = moves[0]
      const sum0 = out.states.find((s) => s.engine === engine && s.name === 'summary' && s.vw === 390)
      if (sum0) moves.push({ ...sum0, name: 'summary (its bar)', board: ref.board })
      for (const m of moves) {
        const d = (a, b) => (a && b ? a.map((v, i) => Math.abs(v - b[i])).reduce((x, y) => Math.max(x, y), 0) : null)
        out.moved.push({ engine, state: m.name, boardPx: d(m.board, ref.board), barPx: d(m.bar, ref.bar) })
      }
      await shot(page, engine, 'land', [844, 390])
      await shot(page, engine, 'move', [320, 568])
      await shot(page, engine, 'move', [360, 780])
      await shot(page, engine, 'move', [430, 932])
      await shot(page, engine, 'move', [768, 1024])
      // Try it, from the first game whose moments offer it
      if (!out.states.some((s) => s.engine === engine && s.name === 'try')) {
        await page.setViewportSize({ width: 390, height: 844 }); await sleep(800)
        for (let gi = 1; gi < 7; gi++) {
          await page.getByRole('button', { name: 'Back to Games' }).click(); await sleep(1500)
          await page.locator('[data-game-id]').nth(gi).click()
          await page.getByTestId('phone-review').waitFor({ timeout: 30000 }); await sleep(1500)
          const sr = page.getByTestId('phone-start-review')
          if (await sr.count()) { await sr.click(); await sleep(1000) }
          const tb = page.getByTestId('phone-card').getByRole('button', { name: /Try it/ })
          for (let k = 0; k < 12 && !(await tb.count()); k++) {
            const nm = page.getByTestId('phone-next-moment')
            if (await nm.isDisabled()) break
            await nm.click(); await sleep(1000)
          }
          if (await tb.count()) {
            const before = await page.evaluate(MEASURE)
            await tb.first().click(); await sleep(1200)
            const tr = await shot(page, engine, 'try')
            const d = (a, b) => (a && b ? a.map((v, i) => Math.abs(v - b[i])).reduce((x, y) => Math.max(x, y), 0) : null)
            out.moved.push({ engine, state: 'try (game ' + (gi + 1) + ')', boardPx: d(tr.board, before.board), barPx: d(tr.bar, before.bar) })
            // a wrong move tried on the board: the verdict
            await page.getByTestId('phone-bottom-bar').getByRole('button', { name: 'Show me' }).click().catch(() => {}); await sleep(1500)
            await shot(page, engine, 'try-shown')
            await page.getByTestId('phone-bottom-bar').getByRole('button', { name: 'Back to game' }).click().catch(() => {}); await sleep(800)
            break
          }
        }
        if (!out.states.some((s) => s.engine === engine && s.name === 'try')) out.errors.push({ engine, step: 'try', error: 'no game of the library offers Try it' })
      }
      await within(ctx.close(), 30000, 'close')
    })(), 1200000, 'states') } catch (e) { out.errors.push({ engine, step: 'states', error: String(e).slice(0, 500) }); say('states: ' + String(e).slice(0, 200)) }
    save()

    // ── a review running: the animation, the screen kept on ──
    if (!only || only === 'running') try { await within((async () => {
      const { ctx, page } = await newPage(browser, engine)
      say(engine + ' running: page open')
      out['import0-' + engine] = await importLibrary(page, lib0)
      await page.setViewportSize({ width: 390, height: 844 }); await sleep(600)
      await nav(page, 'Games')
      // a game not reviewed yet: stepped through, with its notice (portrait and landscape)
      await page.locator('[data-game-id]').nth(1).click()
      await page.getByTestId('phone-review').waitFor({ timeout: 30000 }); await sleep(1500)
      await page.getByRole('button', { name: /^Next move/ }).click(); await sleep(600)
      await page.getByRole('button', { name: /^Next move/ }).click(); await sleep(900)
      await shot(page, engine, 'unreviewed')
      await shot(page, engine, 'unreviewed', [844, 390])
      await page.setViewportSize({ width: 390, height: 844 }); await sleep(800)
      await page.getByRole('button', { name: 'Back to Games' }).click(); await sleep(1500)
      await page.locator('[data-game-id]').first().getByTestId('review-now').click()
      const sheet = page.getByTestId('phone-review-sheet')
      if (await sheet.waitFor({ timeout: 8000 }).then(() => true).catch(() => false)) await sheet.getByRole('button', { name: 'Download and review' }).click()
      say(engine + ' running: imported, review asked')
      await page.getByTestId('phone-reviewing').waitFor({ timeout: 90000 })
      await sleep(2500)
      const a = await shot(page, engine, 'reviewing')
      await shot(page, engine, 'reviewing', [844, 390])
      await page.setViewportSize({ width: 390, height: 844 }); await sleep(600)
      // the board plays the game while the review runs: the pieces' squares read twice, 1.5 s apart, must differ
      const squares = () => page.evaluate(() => [...document.querySelectorAll('[data-testid="phone-board"] cg-board piece')].map((p) => p.className + '@' + p.style.transform).sort().join(';'))
      const fenA = await squares()
      await sleep(1500)
      const fenB = await squares()
      const wakeDuring = await page.evaluate(() => ({ ...window.__wake }))
      // an app switch or a sleep: the page frozen for 8 s mid-review (Chromium: CDP Page.setWebLifecycleState), then woken; the
      // review must go on to its end from where it was
      let freeze = null
      if (engine === 'chromium') {
        const readMove = () => page.getByTestId('phone-reviewing').locator('.pc').textContent().catch(() => null)
        const cdp = await ctx.newCDPSession(page)
        const atFreeze = await readMove()
        await cdp.send('Page.setWebLifecycleState', { state: 'frozen' })
        await sleep(8000)
        await cdp.send('Page.setWebLifecycleState', { state: 'active' })
        await sleep(3000)
        freeze = { atFreeze, threeSecondsAfterWaking: await readMove() }
        say(engine + ' running: frozen and woken ' + JSON.stringify(freeze))
      }
      // a reload mid-review (a phone that dropped the tab): the same game's review starts again by itself
      let reload = null
      {
        const before = await page.getByTestId('phone-reviewing').locator('.pc').textContent().catch(() => null)
        const url = page.url()
        await page.reload()
        const back = await page.getByTestId('phone-reviewing').waitFor({ timeout: 90000 }).then(() => true).catch(() => false)
        reload = { before, url, reviewingAgain: back, stageAfterReload: await page.evaluate(() => document.querySelector('[data-testid="phone-review"]')?.getAttribute('data-stage') ?? location.hash) }
        say(engine + ' running: reloaded ' + JSON.stringify(reload))
      }
      await page.getByTestId('phone-reviewing').waitFor({ state: 'detached', timeout: 900000 })
      await sleep(1500)
      const done = await shot(page, engine, 'review-done')
      const wakeAfter = await page.evaluate(() => ({ ...window.__wake }))
      out.wake[engine] = { freeze, reload, during: wakeDuring, after: wakeAfter, boardMovedWhileReviewing: fenA !== fenB, stageAfter: done.stage, boardDuring: a.board }
      await within(ctx.close(), 30000, 'close')
    })(), 1200000, 'running') } catch (e) { out.errors.push({ engine, step: 'running', error: String(e).slice(0, 500) }); say('running: ' + String(e).slice(0, 200)) }
    save()

    // ── B4: the animation's cost at 4x CPU throttle (Chromium: CDP) ──
    if (engine === 'chromium' && (!only || only === 'b4')) {
      const runs = { on: [], off: [] }
      for (let i = 0; i < b4Runs * 2; i++) {
        const mode = i % 2 === 0 ? 'on' : 'off'
        try {
          const { ctx, page } = await newPage(browser, engine)
          await importLibrary(page, lib0)
          await page.evaluate((m) => localStorage.setItem('zugzwang.phoneReplay', m), mode)
          await page.setViewportSize({ width: 390, height: 844 }); await sleep(600)
          await nav(page, 'Games')
          const cdp = await ctx.newCDPSession(page)
          await page.locator('[data-game-id]').first().getByTestId('review-now').click()
          const sheet = page.getByTestId('phone-review-sheet')
          if (await sheet.waitFor({ timeout: 8000 }).then(() => true).catch(() => false)) await sheet.getByRole('button', { name: 'Download and review' }).click()
          await page.getByTestId('phone-reviewing').waitFor({ timeout: 90000 })
          await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 })
          const t0 = Date.now()
          await page.getByTestId('phone-reviewing').waitFor({ state: 'detached', timeout: 900000 })
          runs[mode].push(Math.round((Date.now() - t0) / 100) / 10)
          await cdp.send('Emulation.setCPUThrottlingRate', { rate: 1 })
          await ctx.close()
        } catch (e) { out.errors.push({ engine, step: 'b4-' + mode, error: String(e).slice(0, 300) }) }
      }
      const med = (a) => { const s = [...a].sort((x, y) => x - y); return s.length ? s[Math.floor(s.length / 2)] : null }
      out.b4 = { seconds: runs, medianOn: med(runs.on), medianOff: med(runs.off), spreadOff: runs.off.length ? Math.max(...runs.off) - Math.min(...runs.off) : null }
    }
  } finally { await within(browser.close(), 30000, 'browser close').catch(() => {}) }
}
for (const s of servers) s.kill()
save()
console.log(JSON.stringify({ states: out.states.length, errors: out.errors, pageErrors: out.pageErrors.slice(0, 5), moved: out.moved, wake: out.wake, b4: out.b4 }))
// a browser that would not close keeps node alive: this run ends here, its servers stopped above
process.exit(0)
