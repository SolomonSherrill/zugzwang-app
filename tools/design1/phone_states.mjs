// DESIGN-1b B4 (its checker's round 1): the phone Review's states tools/accfix/b4_heights.mjs and harness/design1bLongest.ts do not open, at
// the 20 phone sizes in Chromium and WebKit, on a built site and the made-up libraries: a game not reviewed yet; your own line at a move
// the review looked at, at one it did not, and past it (Try it, which wants a game of yours, is in design1bLongest.ts). Per state and size: every text and
// control that is cut (outside a box that hides its overflow, or under the bottom bar) with no scroll that reaches it.
//   node tools/design1/phone_states.mjs --root desktop/web/public --out <file.json> [--engines chromium,webkit]
import { spawn } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { createRequire } from 'node:module'

const args = process.argv.slice(2)
const opt = (k, d) => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : d }
const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..')
const pw = createRequire(import.meta.url)(path.join(repo, 'desktop', 'node_modules', 'playwright', 'index.js'))
const root = path.resolve(opt('--root', path.join(repo, 'desktop', 'web', 'public')))
const outFile = path.resolve(opt('--out'))
const LIBS = { 'not reviewed': 'review/scratch/web1c/libraries/library-noreviews.db', 'your line': 'review/scratch/web1c/libraries/library.db' }
const SIZES = '320x460,320x548,360x560,360x640,360x740,375x553,375x628,390x664,390x750,390x844,412x732,412x800,412x915,430x740,430x830,430x932,568x320,640x360,667x375,844x390'
  .split(',').map((s) => s.split('x').map(Number))
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

const MEASURE = () => {
  const pr = document.querySelector('[data-testid="phone-review"]')
  const bar = pr.querySelector('[data-testid="phone-bottom-bar"]')
  const top = bar ? bar.getBoundingClientRect().top : innerHeight
  const cut = []
  const see = (name, r, el) => {
    if (r.width < 1 || r.height < 1) return
    let { left, top: t, right, bottom } = r
    let why = ''
    for (let a = el; a && a !== pr.parentElement; a = a.parentElement) {
      const cs = getComputedStyle(a), b = a.getBoundingClientRect()
      if (!/visible/.test(cs.overflowX)) {
        if (/auto|scroll/.test(cs.overflowX) && a.scrollWidth > a.clientWidth + 1) { left = Math.max(left, b.left); right = Math.min(right, b.right) }
        else if (right > b.right + 1 || left < b.left - 1) why ||= Math.round(Math.max(right - b.right, b.left - left)) + ' px wide'
      }
      if (!/visible/.test(cs.overflowY)) {
        if (/auto|scroll/.test(cs.overflowY) && a.scrollHeight > a.clientHeight + 1) { t = Math.max(t, b.top); bottom = Math.min(bottom, b.bottom) }
        else if (bottom > b.bottom + 1 || t < b.top - 1) why ||= Math.round(Math.max(bottom - b.bottom, b.top - t)) + ' px high'
      }
    }
    if (!why && !(bar && bar.contains(el)) && bottom > top + 1 && right > (bar ? bar.getBoundingClientRect().left : 0) + 1) why = Math.round(bottom - top) + ' px under the bottom bar'
    if (why) cut.push(name + ': ' + why)
  }
  const w = document.createTreeWalker(pr, NodeFilter.SHOW_TEXT)
  for (let n = w.nextNode(); n; n = w.nextNode()) {
    const e = n.parentElement
    if (!n.textContent.trim() || e.closest('.top, .strip, svg, cg-container, .cg-wrap, [data-testid="phone-board"]')) continue
    const cs = getComputedStyle(e), b = e.getBoundingClientRect()
    if (cs.visibility === 'hidden' || (b.width <= 1 && b.height <= 1)) continue
    const rg = document.createRange(); rg.selectNodeContents(n)
    for (const r of rg.getClientRects()) see('"' + n.textContent.trim().slice(0, 40) + '"', r, e)
  }
  // a control must be whole where it stands: a scroll that reaches it is not enough
  for (const e of pr.querySelectorAll('.cardarea > :not(.card) button, .cardarea button.vline')) {
    if (e.closest('.mstrip, .rest')) continue
    const r = e.getBoundingClientRect()
    if (bar && !bar.contains(e) && r.bottom > top + 1) cut.push('button "' + e.textContent.trim().slice(0, 30) + '": ' + Math.round(r.bottom - top) + ' px under the bottom bar')
  }
  const board = pr.querySelector('[data-testid="phone-board"] cg-board')?.getBoundingClientRect()
  return { stage: pr.dataset.stage, board: board ? Math.round(board.width) : null, slot: Math.round(pr.querySelector('[data-testid="phone-lines"]')?.getBoundingClientRect().height ?? 0),
    says: (pr.querySelector('[data-testid="phone-lines"]')?.textContent ?? '').replace(/\s+/g, ' ').trim().slice(0, 90), under: (pr.querySelector('.cardarea')?.textContent ?? '').replace(/\s+/g, ' ').trim().slice(0, 140), cut: [...new Set(cut)] }
}

const rows = [], errors = []
let port = 20000 + Math.floor(Math.random() * 20000)
for (const engine of opt('--engines', 'chromium,webkit').split(',')) {
  for (const [what, library] of Object.entries(LIBS)) {
    const p = port++, APP = 'http://localhost:' + p
    const server = spawn(process.execPath, [path.join(repo, 'desktop', 'web', 'serve.mjs'), root, '--port', String(p), '--isolate'], { stdio: 'ignore' })
    await sleep(800)
    // a profile on disk: a private WebKit window keeps no library
    const prof = fs.mkdtempSync(path.join(os.tmpdir(), 'd1b-states-'))
    const ctx = await pw[engine].launchPersistentContext(prof, { headless: true, viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true })
    await ctx.route((u) => !u.href.startsWith(APP), (r) => r.abort())
    try {
      const page = await ctx.newPage()
      page.on('pageerror', (e) => /access control checks|^ResizeObserver loop/.test(e.message) || errors.push(engine + ': ' + e.message.slice(0, 200)))
      await page.goto(APP)
      await sleep(2000)
      await page.setViewportSize({ width: 1440, height: 940 })
      await page.getByRole('navigation', { name: 'Sidebar' }).getByRole('button', { name: /^Settings/ }).first().click({ timeout: 120000 })
      await page.getByTestId('settings-library').waitFor({ timeout: 120000 })
      await page.getByLabel('Library file to import').setInputFiles(path.join(repo, library))
      await page.getByTestId('settings-library').locator('p.note[role=status]').waitFor({ timeout: 120000 })
      await sleep(1500)
      await page.setViewportSize({ width: 390, height: 844 })
      await sleep(800)
      const open = async () => {
        await page.setViewportSize({ width: 390, height: 844 }); await sleep(500)
        await page.reload(); await page.getByTestId('phone-tabs').waitFor({ timeout: 120000 }); await sleep(1500)
        await page.getByTestId('phone-tabs').getByRole('button', { name: 'Games' }).click(); await sleep(1200)
        await page.locator('[data-game-id]').first().click()
        await page.getByTestId('phone-review').waitFor({ timeout: 60000 }); await sleep(1500)
        const s = page.getByTestId('phone-start-review')
        if (await s.isVisible().catch(() => false)) { await s.click(); await sleep(1200) }
      }
      const tap = async (sq) => {
        const b = await page.locator('[data-testid="phone-board"] cg-board').boundingBox()
        const black = await page.locator('[data-testid="phone-board"] .cg-wrap').evaluate((e) => e.classList.contains('orientation-black'))
        const f = sq.charCodeAt(0) - 97, r = Number(sq[1]) - 1, x = black ? 7 - f : f, y = black ? r : 7 - r
        await page.mouse.click(b.x + (x + 0.5) * b.width / 8, b.y + (y + 0.5) * b.height / 8); await sleep(250)
      }
      const start = async () => { await open(); await page.getByRole('button', { name: /^Previous move/ }).click({ delay: 900 }); await sleep(900) }   // a hold goes to the start
      const each = async (state) => {
        for (const [w, h] of SIZES) {
          await page.setViewportSize({ width: w, height: h }); await sleep(450)
          rows.push({ engine, state, size: w + 'x' + h, ...await page.evaluate(MEASURE) })
        }
      }
      if (what === 'not reviewed') { await open(); await each(what); continue }
      await start(); await tap('d2'); await tap('d4'); await sleep(700)       // the review's second choice at the start
      await each('your line, looked at')
      await start(); await tap('a2'); await tap('a3'); await sleep(700)
      await each('your line, not looked at')
      await page.setViewportSize({ width: 390, height: 844 }); await sleep(500)
      await tap('h7'); await tap('h6'); await sleep(700)
      await each('your line, past the first move')
    } catch (e) {
      errors.push(engine + ' ' + library + ': ' + String(e).slice(0, 400))
    } finally {
      await ctx.close().catch(() => {})
      server.kill()
      fs.rmSync(prof, { recursive: true, force: true })
    }
  }
}
fs.mkdirSync(path.dirname(outFile), { recursive: true })
fs.writeFileSync(outFile, JSON.stringify({ when: new Date().toISOString(), rows, errors }, null, 1) + '\n')
for (const r of rows) console.log(r.engine.slice(0, 2), r.state, r.size, 'slot', r.slot, 'board', r.board, r.cut.length ? 'CUT ' + r.cut.join('; ') : 'ok')
for (const e of errors) console.log('ERROR', e)
console.log(rows.length + ' views, ' + rows.filter((r) => r.cut.length).length + ' with something cut')
process.exit(errors.length ? 1 : 0)
