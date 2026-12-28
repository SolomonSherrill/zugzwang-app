// ACC-FIX B4 (WEB.md AF5): the phone Review at the heights phones give a page with their browser's bars shown and collapsed, in
// Chromium and WebKit, headless, touch emulated, on a built site: a reviewed made-up game (a library imported through Settings),
// at three states (the summary; a book move with a one-line verdict, 7... cxd4 as in the tester's screenshot; a moment, the card
// partway). Per height and state, as numbers: the board's and the bottom bar's boxes, the engine lines shown (rows drawn, the slot's
// height), and for the graph (.scrub), the move strip (.mstrip) and the card (the verdict line and its body): the box, the part of it
// inside its clipping ancestors and the viewport, and whether it is cut (partly hidden: a clipped box). A shot per height and state.
//
//   node tools/accfix/b4_heights.mjs --root desktop/web/public --lib <reviewed.db> --out <dir> [--engines chromium,webkit] [--views 390x664,...]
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
const outDir = path.resolve(opt('--out'))
const lib = path.resolve(opt('--lib'))
const engines = opt('--engines', 'chromium,webkit').split(',')
// width x height: the page's height with the browser's bars shown, then collapsed (or the full screen), per phone
export const HEIGHTS = ['320x460', '320x548', '360x560', '360x640', '360x740', '375x553', '375x628', '390x664', '390x750', '390x844',
  '412x732', '412x800', '412x915', '430x740', '430x830', '430x932']
const views = opt('--views', HEIGHTS.join(',')).split(',').map((v) => v.split('x').map(Number))
fs.mkdirSync(outDir, { recursive: true })
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const out = { when: new Date().toISOString(), root, serverPids: [], views: views.map((v) => v.join('x')), rows: [], errors: [] }
const save = () => fs.writeFileSync(path.join(outDir, 'b4-heights.json'), JSON.stringify(out, null, 1))

export const MEASURE = () => {
  const box = (el) => { if (!el) return null; const r = el.getBoundingClientRect(); return [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)] }
  // the part of el inside every ancestor that clips (overflow other than visible) and the viewport
  const visible = (el) => {
    if (!el) return null
    const r = el.getBoundingClientRect()
    let t = r.top, b = r.bottom, l = r.left, rt = r.right
    for (let a = el.parentElement; a; a = a.parentElement) {
      const s = getComputedStyle(a)
      if (s.overflowY !== 'visible' || s.overflowX !== 'visible') {
        const ar = a.getBoundingClientRect()
        t = Math.max(t, ar.top); b = Math.min(b, ar.bottom); l = Math.max(l, ar.left); rt = Math.min(rt, ar.right)
      }
    }
    t = Math.max(t, 0); b = Math.min(b, innerHeight); l = Math.max(l, 0); rt = Math.min(rt, innerWidth)
    const vh = Math.max(0, b - t), vw = Math.max(0, rt - l)
    return { h: Math.round(r.height), visibleH: Math.round(vh), visibleW: Math.round(vw), w: Math.round(r.width) }
  }
  const cut = (v) => !!v && v.h > 0 && (v.visibleH < v.h - 1 || v.visibleW < v.w - 1) && v.visibleH > 0
  const hidden = (v) => !v || v.visibleH === 0
  const root = document.querySelector('[data-testid="phone-review"]')
  const q = (s) => root?.querySelector(s) ?? null
  const graph = q('.scrub') || q('.sgraph'), strip = q('.mstrip'), lines = q('[data-testid="phone-lines"]')
  const verdict = q('[data-testid="phone-verdict"]'), cbody = q('.cbody'), card = q('[data-testid="phone-card"]')
  const vg = visible(graph), vs = visible(strip), vv = visible(verdict), vc = visible(cbody)
  const counts = q('.counts'), vcounts = visible(counts)
  return {
    stage: root?.getAttribute('data-stage'), vp: [innerWidth, innerHeight],
    board: box(q('[data-testid="phone-board"]')), bar: box(q('[data-testid="phone-bottom-bar"]')),
    lines: { box: box(lines), rows: lines ? lines.querySelectorAll('.lrow').length : 0 },
    graph: { box: box(graph), vis: vg, cut: cut(vg), hidden: hidden(vg) },
    strip: { box: box(strip), vis: vs, cut: cut(vs), hidden: hidden(vs) },
    verdict: { box: box(verdict), vis: vv, cut: cut(vv) },
    cardBody: { box: box(cbody), vis: vc, cut: cut(vc), height: card?.getAttribute('data-height') ?? null },
    counts: { vis: vcounts, cut: cut(vcounts) },
    pageOverflow: [document.documentElement.scrollWidth - document.documentElement.clientWidth, document.documentElement.scrollHeight - document.documentElement.clientHeight],
  }
}

async function nav(page, label) {
  await sleep(500)
  const tabs = page.getByTestId('phone-tabs')
  if (await tabs.isVisible().catch(() => false)) await tabs.getByRole('button', { name: label }).click()
  else await page.getByRole('navigation', { name: 'Sidebar' }).getByRole('button', { name: new RegExp('^' + label) }).first().click()
  await sleep(1200)
}

let nextPort = 20000 + Math.floor(Math.random() * 20000)
for (const engine of engines) {
  const p = nextPort++
  const server = spawn(process.execPath, [path.join(repo, 'desktop', 'web', 'serve.mjs'), root, '--port', String(p), '--isolate'], { stdio: 'ignore' })
  out.serverPids.push(server.pid)
  const APP = 'http://localhost:' + p
  await sleep(800)
  const prof = fs.mkdtempSync(path.join(os.tmpdir(), 'accfix-b4-' + engine + '-'))
  const ctx = await pw[engine].launchPersistentContext(prof, { headless: true, viewport: { width: 390, height: 844 }, deviceScaleFactor: 1,
    hasTouch: true, isMobile: true, serviceWorkers: 'allow', proxy: { server: 'http://127.0.0.1:9', bypass: 'localhost,127.0.0.1' } })
  await ctx.route((u) => !u.href.startsWith(APP), (r) => r.abort())
  try {
    const page = await ctx.newPage()
    await page.goto(APP)
    await page.waitForLoadState('load')
    await sleep(2000)
    await page.setViewportSize({ width: 1440, height: 940 })
    await nav(page, 'Settings')
    await page.getByTestId('settings-library').waitFor({ timeout: 120000 })
    await page.getByLabel('Library file to import').setInputFiles(lib)
    await page.getByTestId('settings-library').locator('p.note[role=status]').waitFor({ timeout: 120000 })
    await sleep(1500)
    await page.setViewportSize({ width: 390, height: 844 })
    await sleep(800)
    await nav(page, 'Games')
    await page.locator('[data-game-id]').first().click()
    await page.getByTestId('phone-summary').waitFor({ timeout: 60000 })
    await sleep(1500)
    const states = [
      ['summary', async () => {}],
      ['book-move', async () => {
        if (!(await page.getByTestId('phone-bottom-bar').getByRole('button', { name: /^Previous move/ }).isVisible().catch(() => false))) await page.getByTestId('phone-start-review').click()
        await sleep(800)
        // 7... cxd4 is the 14th ply: step there from the start
        await page.getByTestId('phone-review').locator('.mstrip .mv').nth(13).click().catch(async () => { for (let i = 0; i < 13; i++) { await page.getByRole('button', { name: /^Next move/ }).click(); await sleep(150) } })
        await sleep(1200)
      }],
      ['moment', async () => { await page.getByTestId('phone-next-moment').click(); await sleep(1500) }],
      // ACC-FIX C5 (checker round 2): the same moment after the whole card is opened and closed again, at each height
      ['moment-reopen', async () => {}],
    ]
    for (const [state, go] of states) {
      await page.setViewportSize({ width: 390, height: 844 }); await sleep(600)
      await go()
      for (const [w, h] of views) {
        await page.setViewportSize({ width: w, height: h })
        await sleep(700)
        if (state === 'moment-reopen') {
          for (let i = 0; i < 2; i++) { await page.getByTestId('phone-verdict').click(); await sleep(900) }
        }
        const m = await page.evaluate(MEASURE)
        const shot = path.join(outDir, engine, state + '-' + w + 'x' + h + '.png')
        fs.mkdirSync(path.dirname(shot), { recursive: true })
        await page.screenshot({ path: shot })
        out.rows.push({ engine, state, view: w + 'x' + h, shot: path.relative(repo, shot), ...m })
      }
      save()
    }
  } catch (e) {
    out.errors.push({ engine, error: String(e && e.stack || e).slice(0, 1200) })
  } finally {
    await ctx.close().catch(() => {})
    server.kill()
    fs.rmSync(prof, { recursive: true, force: true })
    save()
  }
}
const sum = out.rows.map((r) => [r.engine.slice(0, 2), r.state, r.view, 'lines ' + r.lines.rows, 'graph ' + (r.graph.hidden ? 'hidden' : r.graph.cut ? 'CUT ' + r.graph.vis.visibleH + '/' + r.graph.vis.h : 'whole'), 'strip ' + (r.strip.hidden ? 'hidden' : r.strip.cut ? 'CUT ' + r.strip.vis.visibleH + '/' + r.strip.vis.h : 'whole'), 'card ' + (r.cardBody.cut ? 'CUT' : 'ok'), 'board ' + (r.board ? r.board[2] : '-')].join(' '))
console.log(sum.join('\n'))
if (out.errors.length) console.log(JSON.stringify(out.errors))
