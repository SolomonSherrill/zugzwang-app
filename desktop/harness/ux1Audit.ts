/**
 * UX-1 B: the audit's shots and checks, the real App over the REAL sidecar (harness/real.html): sidecar/main.py on a COPY of a
 * backup copy (never the live database), HOME and ZUGZWANG_DATA_DIR a temp folder holding the books and the Maia model downloaded
 * fresh; headless Chromium (or WebKit with ZUGZWANG_HARNESS_BROWSER=webkit), device scale 2, never a window. Per state: the
 * screenshot, DOM checks (boxes outside the viewport or clipped by a container, horizontal overflow, overlapping text, contrast
 * below WCAG AA from the rendered colours, font sizes off the tokens, pointer targets not reachable by Tab), a keyboard pass
 * (Tab through the page: each stop, its focus ring, a trap), console errors and warnings, and the open time with the load.
 *
 *   cd desktop && ZUGZWANG_DATA_DIR=<temp data> node harness/ux1Audit.ts <dbdir> <out dir> [filter]
 *      <dbdir> holds anon.db (the screenshot copy, opponents renamed), long.db (long names); the empty state uses a new file.
 *      ZUGZWANG_HARNESS_BETA=1 builds the packaged (beta) build's screens. Writes <out dir>/<state>.png and <out dir>/audit.json.
 */
import { spawn, type ChildProcess } from 'node:child_process'
import { copyFileSync, existsSync, mkdtempSync, mkdirSync, writeFileSync } from 'node:fs'
import { tmpdir, loadavg } from 'node:os'
import { resolve, dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { build, preview } from 'vite'
import type { Page } from 'playwright'
import { harnessBrowser, harnessBrowserName } from './browser.ts'

const here = dirname(fileURLToPath(import.meta.url))
const root = resolve(here, '..', '..')
const main = root.includes('/.work/') ? root.slice(0, root.indexOf('/.work/')) : root
const [dbDir, outDir, filter] = process.argv.slice(2)
if (!dbDir || !outDir) throw new Error('usage: node harness/ux1Audit.ts <dbdir> <out dir> [filter]')
if (resolve(dbDir).includes('/.zugzwang')) throw new Error('refusing his data folder')
const dataDir = process.env.ZUGZWANG_DATA_DIR
if (!dataDir || dataDir.includes('/.zugzwang')) throw new Error('ZUGZWANG_DATA_DIR: a temp folder, never his')
const beta = process.env.ZUGZWANG_HARNESS_BETA === '1'
const PY = resolve(main, '.venv', 'bin', 'python')
const SF = resolve(root, 'stockfish', 'stockfish-macos-m1-apple-silicon')
mkdirSync(outDir, { recursive: true })

const built = resolve(main, '.work', 'ux1', 'auditbuild-' + (beta ? 'beta' : 'dev') + '-' + process.pid)
await build({ configFile: resolve(here, '..', 'vite.harness.config.ts'), logLevel: 'warn',
  build: { outDir: built, emptyOutDir: true, rollupOptions: { input: resolve(here, 'real.html') } } })
const server = await preview({ configFile: resolve(here, '..', 'vite.harness.config.ts'), logLevel: 'warn', build: { outDir: built },
  preview: { port: Number(process.env.ZUGZWANG_HARNESS_PORT ?? 5281), strictPort: false, host: '127.0.0.1' } })
const base = server.resolvedUrls!.local[0]
const browser = await harnessBrowser.launch()

export interface State {
  name: string
  url: string
  db?: 'anon' | 'long' | 'empty'
  env?: Record<string, string>
  /** hold every sidecar line back this long (ms): the loading state */
  delay?: number
  /** shoot at this many ms after the navigation instead of waiting for the screen to settle */
  shootAt?: number
  act?: (p: Page) => Promise<void>
  /** the selector a dialog's checks are scoped to (its keyboard pass stays inside) */
  scope?: string
  /** kill the sidecar after settling: the error state */
  kill?: boolean
  /** a Playwright selector whose box is recorded (UX-1 D: the box drawn on his read page) */
  mark?: string
  /** DESIGN-1 D: a script run in the page before the app (an idea's switch in localStorage) */
  init?: string
}

const GAME = Number(process.env.UX1_GAME ?? 3761)
const SCREENS: State[] = [
  { name: 'home', url: 'real.html?screen=home' },
  { name: 'games', url: 'real.html?screen=games' },
  { name: 'play', url: 'real.html?screen=play' },
  { name: 'puzzles', url: 'real.html?screen=puzzles' },
  { name: 'openings', url: 'real.html?screen=trainer' },
  { name: 'coach', url: 'real.html?screen=coach' },
  { name: 'insights', url: 'real.html?screen=insights' },
  { name: 'analysis', url: 'real.html?screen=analysis' },
  { name: 'review', url: 'real.html?screen=review&game=' + GAME },
  { name: 'review-moves', url: 'real.html?screen=review&game=' + GAME + '&ply=20' },
  { name: 'friends', url: 'real.html?screen=friends' },
  { name: 'settings', url: 'real.html?screen=settings' },
]
const extra: State[] = (process.env.UX1_STATES ? (await import(resolve(process.env.UX1_STATES))).default : []) as State[]
const SIZES: [number, number][] = (process.env.UX1_SIZES ?? '1440x900,1280x720').split(',').map((s) => s.split('x').map(Number) as [number, number])
const states = [...(process.env.UX1_NO_SCREENS ? [] : SCREENS), ...extra].filter((s) => !filter || new RegExp(filter).test(s.name))

/** every check, run in the page (no imports: one function) */
function domChecks(scopeSel: string | null) {
  const scope = (scopeSel ? document.querySelector(scopeSel) : document.body) as HTMLElement | null
  if (!scope) return { scopeFound: false }
  const W = innerWidth, H = innerHeight
  const vis = (el: Element) => {
    const r = el.getBoundingClientRect()
    if (r.width < 1 || r.height < 1) return false
    const cs = getComputedStyle(el)
    return cs.visibility !== 'hidden' && cs.display !== 'none' && Number(cs.opacity) > 0.05
  }
  const desc = (el: Element) => {
    const e = el as HTMLElement
    const cls = typeof e.className === 'string' ? e.className.trim().split(/\s+/).filter((c) => !c.startsWith('svelte-')).slice(0, 3).join('.') : ''
    const t = (e.innerText ?? e.textContent ?? '').trim().replace(/\s+/g, ' ').slice(0, 40)
    const tid = e.getAttribute('data-testid')
    return e.tagName.toLowerCase() + (cls ? '.' + cls : '') + (tid ? '[' + tid + ']' : '') + (t ? ' "' + t + '"' : '')
  }
  const inBoard = (el: Element) => !!el.closest('cg-board, cg-container, .cg-wrap, svg, canvas')
  const all = [...scope.querySelectorAll('*')].filter((e) => !inBoard(e))
  const visible = all.filter(vis)
  // 1. outside the viewport (horizontally; vertically only when nothing scrolls it into view)
  const scrollsY = (el: Element) => { for (let a = el.parentElement; a; a = a.parentElement) { const o = getComputedStyle(a).overflowY; if ((o === 'auto' || o === 'scroll') && a.scrollHeight > a.clientHeight) return true } return false }
  const outsideViewport = visible.filter((e) => { const r = e.getBoundingClientRect(); return r.right > W + 1 || r.left < -1 || (r.bottom > H + 1 && !scrollsY(e)) })
    .filter((e) => !e.closest('[aria-hidden="true"]')).map((e) => { const r = e.getBoundingClientRect(); return desc(e) + ' @' + [r.left, r.top, r.right, r.bottom].map(Math.round).join(',') })
  // 2. clipped by an overflow:hidden/clip container (not a scroll container), and text cut by an ellipsis
  const clipped: string[] = []
  const ellipsis: string[] = []
  for (const e of visible) {
    const cs = getComputedStyle(e)
    const he = e as HTMLElement
    if ((cs.overflowX === 'hidden' || cs.overflowX === 'clip') && he.scrollWidth > he.clientWidth + 1 && he.clientWidth > 0) {
      if (cs.textOverflow === 'ellipsis') ellipsis.push(desc(e) + (he.title ? ' (title)' : ' (no title)'))
      else if (he.innerText?.trim()) clipped.push(desc(e) + ' x ' + he.scrollWidth + '>' + he.clientWidth)
    }
    if ((cs.overflowY === 'hidden' || cs.overflowY === 'clip') && he.scrollHeight > he.clientHeight + 2 && he.clientHeight > 0 && he.innerText?.trim() && cs.webkitLineClamp === 'none')
      clipped.push(desc(e) + ' y ' + he.scrollHeight + '>' + he.clientHeight)
  }
  // 3. horizontal scroll where a scroll container has one
  const hScroll = visible.filter((e) => { const cs = getComputedStyle(e); const he = e as HTMLElement; return (cs.overflowX === 'auto' || cs.overflowX === 'scroll') && he.scrollWidth > he.clientWidth + 1 }).map(desc)
  const page = { docScrollW: document.documentElement.scrollWidth > W + 1 ? document.documentElement.scrollWidth : 0, docScrollH: document.documentElement.scrollHeight > H + 1 ? document.documentElement.scrollHeight : 0 }
  // leaf text: elements with their own text
  const leaves = visible.filter((e) => [...e.childNodes].some((n) => n.nodeType === 3 && n.textContent!.trim()))
  // 4. overlapping text (two leaves not nested whose boxes meet by more than 4 px each way)
  const overlaps: string[] = []
  const rects = leaves.map((e) => [e, e.getBoundingClientRect()] as const).filter(([, r]) => r.bottom > 0 && r.top < H)
  for (let i = 0; i < rects.length && overlaps.length < 40; i++) for (let j = i + 1; j < rects.length; j++) {
    const [a, ra] = rects[i], [b, rb] = rects[j]
    if (a.contains(b) || b.contains(a)) continue
    const ox = Math.min(ra.right, rb.right) - Math.max(ra.left, rb.left), oy = Math.min(ra.bottom, rb.bottom) - Math.max(ra.top, rb.top)
    if (ox > 4 && oy > 4) {
      // a popover or tooltip above other text is meant to overlap: count only same stacking (no positioned overlay between)
      const fixedA = a.closest('[role="dialog"], [role="tooltip"], .tip, [popover], .popover, .menu'), fixedB = b.closest('[role="dialog"], [role="tooltip"], .tip, [popover], .popover, .menu')
      if (fixedA !== fixedB) continue
      // only when both are actually painted there (the top element at the overlap's centre is one of them)
      const cx = (Math.max(ra.left, rb.left) + Math.min(ra.right, rb.right)) / 2, cy = (Math.max(ra.top, rb.top) + Math.min(ra.bottom, rb.bottom)) / 2
      const top = document.elementFromPoint(cx, cy)
      if (!top || !(a.contains(top) || b.contains(top) || top.contains(a) || top.contains(b))) continue
      overlaps.push(desc(a) + ' x ' + desc(b) + ' (' + Math.round(ox) + 'x' + Math.round(oy) + ')')
    }
  }
  // 5. contrast (WCAG AA), from the computed colours, alpha composited down the ancestors; disabled controls exempt
  const parse = (c: string): number[] | null => { const m = c.match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(/[ ,/]+/).filter(Boolean).map(Number); return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1] }
  const lum = (c: number[]) => { const f = (v: number) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4 }; return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]) }
  const over = (fg: number[], bg: number[]) => [0, 1, 2].map((i) => fg[i] * fg[3] + bg[i] * (1 - fg[3])).concat(1)
  const bgOf = (el: Element): number[] | null => {
    const stack: number[][] = []
    for (let a: Element | null = el; a; a = a.parentElement) {
      const cs = getComputedStyle(a)
      if (cs.backgroundImage !== 'none' && !cs.backgroundImage.startsWith('linear-gradient(rgba(0, 0, 0, 0)')) return null
      const c = parse(cs.backgroundColor)
      if (c && c[3] > 0) { stack.push(c); if (c[3] >= 1) break }
    }
    let bg = [16, 17, 19, 1]
    for (let i = stack.length - 1; i >= 0; i--) bg = over(stack[i], bg)
    return bg
  }
  const lowContrast: string[] = []
  for (const e of leaves) {
    if (e.closest('[disabled], [aria-disabled="true"], .board, .mini-board') || (e as HTMLInputElement).disabled) continue
    const cs = getComputedStyle(e)
    let fg = parse(cs.color); const bg = bgOf(e)
    if (!fg || !bg) continue
    let op = 1; for (let a: Element | null = e; a; a = a.parentElement) op *= Number(getComputedStyle(a).opacity)
    fg = [fg[0], fg[1], fg[2], fg[3] * op]
    const f = over(fg, bg)
    const L1 = lum(f), L2 = lum(bg)
    const ratio = (Math.max(L1, L2) + 0.05) / (Math.min(L1, L2) + 0.05)
    const px = parseFloat(cs.fontSize), bold = Number(cs.fontWeight) >= 700
    const need = px >= 24 || (bold && px >= 18.66) ? 3 : 4.5
    if (ratio < need) lowContrast.push(desc(e) + ' ' + ratio.toFixed(2) + ':1 (' + cs.color + ' on rgb(' + bg.slice(0, 3).map(Math.round).join(',') + '), ' + px + 'px)')
  }
  // 6. font sizes off the tokens (11 kbd, 12, 13, 15, 20 clock, 24 metric)
  const sizes: Record<string, number> = {}
  const offSize: string[] = []
  for (const e of leaves) { const s = getComputedStyle(e).fontSize; sizes[s] = (sizes[s] ?? 0) + 1; if (!['11px', '12px', '13px', '15px', '20px', '24px'].includes(s) && offSize.length < 30) offSize.push(desc(e) + ' ' + s) }
  // 7. pointer targets Tab cannot reach: cursor:pointer, not focusable, no focusable ancestor
  const focusable = (e: Element) => (e as HTMLElement).tabIndex >= 0 && !(e as HTMLButtonElement).disabled
  const pointerNoKey = visible.filter((e) => getComputedStyle(e).cursor === 'pointer' && !focusable(e) && !e.closest('button, a[href], input, select, textarea, label, [tabindex]:not([tabindex="-1"]), summary')
    && !(e.parentElement && getComputedStyle(e.parentElement).cursor === 'pointer' && !focusable(e.parentElement))).map(desc).slice(0, 40)
  // 8. icon-only buttons with no name
  const noName = visible.filter((e) => (e.tagName === 'BUTTON' || e.getAttribute('role') === 'button' || e.tagName === 'A') && !(e as HTMLElement).innerText?.trim() && !e.getAttribute('aria-label') && !e.getAttribute('aria-labelledby') && !e.getAttribute('title')).map(desc)
  const skeleton = !!document.querySelector('[data-testid="skeleton"]')
  return { scopeFound: true, outsideViewport, clipped, ellipsis, hScroll, page, overlaps, lowContrast, sizes, offSize, pointerNoKey, noName, skeleton }
}

/** Tab through the page (inside scope when a dialog): each stop, whether a focus ring shows, and whether it loops early */
async function keyboardPass(page: Page, scopeSel: string | null) {
  await page.evaluate(() => { (document.activeElement as HTMLElement | null)?.blur(); window.getSelection()?.removeAllRanges() })
  const stops: string[] = []
  const noRing: string[] = []
  const seen = new Map<string, number>()
  let loopAt = -1
  for (let i = 0; i < 160; i++) {
    await page.keyboard.press('Tab')
    const s = await page.evaluate((sc) => {
      const a = document.activeElement as HTMLElement | null
      if (!a || a === document.body) return null
      const cs = getComputedStyle(a)
      const ring = (cs.outlineStyle !== 'none' && parseFloat(cs.outlineWidth) > 0) || (cs.boxShadow !== 'none' && cs.boxShadow !== '')
      const r = a.getBoundingClientRect()
      const cls = typeof a.className === 'string' ? a.className.trim().split(/\s+/).filter((c) => !c.startsWith('svelte-')).slice(0, 2).join('.') : ''
      const name = (a.getAttribute('aria-label') ?? a.innerText ?? a.getAttribute('placeholder') ?? '').trim().replace(/\s+/g, ' ').slice(0, 30)
      const inScope = sc ? !!a.closest(sc) : true
      const onScreen = r.width > 0 && r.height > 0 && r.bottom > 0 && r.top < innerHeight && r.right > 0 && r.left < innerWidth
      return { key: a.tagName.toLowerCase() + '.' + cls + ' "' + name + '"@' + Math.round(r.left) + ',' + Math.round(r.top), ring, inScope, onScreen }
    }, scopeSel)
    if (!s) { stops.push('(body)'); continue }
    if (seen.has(s.key)) { loopAt = i; break }
    seen.set(s.key, i)
    stops.push(s.key + (s.inScope ? '' : ' [outside the dialog]') + (s.onScreen ? '' : ' [off screen]'))
    if (!s.ring) noRing.push(s.key)
  }
  return { count: stops.length, loopAt, stops, noRing }
}

interface Opened { page: Page; child: () => ChildProcess | null; console: string[]; t0: number }
async function open(st: State, w: number, h: number): Promise<Opened> {
  const dir = mkdtempSync(join(tmpdir(), 'ux1-audit-'))
  const copy = join(dir, 'copy.db')
  if (st.db !== 'empty') copyFileSync(join(dbDir, (st.db ?? 'anon') + '.db'), copy)
  // DESIGN-1b D2: the puzzle set lives beside the library (tools/design1/harness_data.py imports one)
  if (st.db !== 'empty' && existsSync(join(dbDir, (st.db ?? 'anon') + '-puzzles.db'))) copyFileSync(join(dbDir, (st.db ?? 'anon') + '-puzzles.db'), join(dir, 'copy-puzzles.db'))
  let child = null as ChildProcess | null
  // DESIGN-1 D: UX1_VIDEO=<dir> records each state as <dir>/<state>@<size>.webm (the ideas' recordings for his read)
  const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 2, ...(VIDEO ? { recordVideo: { dir: VIDEO, size: { width: w, height: h } } } : {}) })
  if (st.init) await ctx.addInitScript(st.init)
  const page = await ctx.newPage()
  const cons: string[] = []
  page.on('console', (m) => { if ((m.type() === 'error' || m.type() === 'warning') && !(m.text().startsWith('Failed to load resource') && /\/sounds\//.test(m.location().url))) cons.push(m.type() + ': ' + m.text().slice(0, 300)) })
  page.on('pageerror', (e) => cons.push('pageerror: ' + String(e).slice(0, 300)))
  page.on('response', (r) => { if (r.status() >= 400 && !/\/sounds\//.test(r.url())) cons.push('http ' + r.status() + ': ' + r.url().replace(base, '/')) })
  await page.exposeFunction('__realSpawn', async () => {
    child = spawn(PY, [resolve(root, 'sidecar', 'main.py')], {
      cwd: root, env: { ...process.env, ZUGZWANG_DB: copy, ZUGZWANG_DATA_DIR: st.db === 'empty' ? join(dir, 'data') : dataDir!, HOME: dir, ZUGZWANG_STOCKFISH: SF, ...(st.env ?? {}) },
      stdio: ['pipe', 'pipe', 'ignore'],
    })
    child.stdout!.setEncoding('utf8')
    child.stdout!.on('data', (c: string) => {
      const go = () => void page.evaluate((x) => (window as unknown as { __realOnLine: (s: string) => void }).__realOnLine(x), c).catch(() => {})
      if (st.delay) setTimeout(go, st.delay); else go()
    })
    child.on('exit', () => void page.evaluate(() => (window as unknown as { __realOnClose?: () => void }).__realOnClose?.()).catch(() => {}))
  })
  await page.exposeFunction('__realWrite', async (line: string) => { child?.stdin!.write(line) })
  await page.exposeFunction('__realKill', async () => { child?.kill() })
  const t0 = Date.now()
  await page.goto(base + st.url)
  return { page, child: () => child, console: cons, t0 }
}

/** settled: no skeleton or placeholder on screen, every request answered, for 600 ms (at most 30 s) */
async function settle(page: Page, max = Number(process.env.UX1_SETTLE_MAX ?? 30000)): Promise<number | null> {
  const start = Date.now()
  let quietSince = 0
  while (Date.now() - start < max) {
    const busy = await page.evaluate(() => {
      const log = (window as unknown as { __realLog?: { reqs: { answered: number | null; method: string }[] } }).__realLog
      const pending = log ? log.reqs.filter((r) => r.answered === null && !/subscribe|wait|watch|engine_analyse|analysis_live|_stream/.test(r.method)).length : 0
      const sk = [...document.querySelectorAll('[data-testid="skeleton"], span.ph')].some((e) => (e as HTMLElement).getBoundingClientRect().width > 0)
      return pending > 0 || sk
    }).catch(() => true)
    if (busy) quietSince = 0
    else if (!quietSince) quietSince = Date.now()
    else if (Date.now() - quietSince >= 600) return quietSince - start
    await page.waitForTimeout(100)
  }
  return null
}

const results: Record<string, unknown>[] = []
const VIDEO = process.env.UX1_VIDEO ?? ''
for (const [w, h] of SIZES) for (const st of states) {
  const key = st.name + '@' + w + 'x' + h + (beta ? '-beta' : '')
  const load = loadavg().map((x) => x.toFixed(2)).join(' ')
  let o: Opened | null = null
  try {
    o = await open(st, w, h)
    let settled: number | null = null
    if (st.shootAt) await o.page.waitForTimeout(st.shootAt)
    else settled = await settle(o.page)
    const coldMs = st.shootAt ? null : (settled === null ? null : Date.now() - o.t0 - 600)
    let actErr: string | null = null
    if (st.act) { try { await st.act(o.page); await settle(o.page, 15000) } catch (e) { actErr = String(e).slice(0, 200) } }
    if (st.kill) { o.child()?.kill(); await o.page.waitForTimeout(2500) }
    if (!/hover/.test(st.name)) await o.page.mouse.move(1, h - 1)
    await o.page.waitForTimeout(250)
    await o.page.screenshot({ path: join(outDir, key + '.png') })
    if (st.mark) {
      const mb = await o.page.locator(st.mark).first().boundingBox({ timeout: 3000 }).catch(() => null)
      if (mb) {
        const pad = 24, x = Math.max(0, mb.x - pad), y = Math.max(0, mb.y - pad)
        const clip = { x, y, width: Math.min(w - x, mb.width + 2 * pad), height: Math.min(h - y, mb.height + 2 * pad) }
        await o.page.screenshot({ path: join(outDir, key + '.crop.png'), clip }).catch(() => {})
      }
    }
    const active = await o.page.evaluate(() => { const a = document.activeElement as HTMLElement | null; if (!a || a === document.body) return null; const cs = getComputedStyle(a); return { el: a.tagName.toLowerCase() + ' "' + (a.innerText || a.getAttribute('aria-label') || '').trim().slice(0, 30) + '"', outline: cs.outlineStyle + ' ' + cs.outlineWidth + ' ' + cs.outlineColor, shadow: cs.boxShadow } })
    const markBox = st.mark ? await o.page.locator(st.mark).first().boundingBox({ timeout: 3000 }).catch(() => null) : null
    const dom = await o.page.evaluate(domChecks, st.scope ?? null)
    const slow = await o.page.evaluate(() => { const l = (window as unknown as { __realLog?: { reqs: { method: string; sent: number; answered: number | null }[]; ready: number | null; spawn: number | null } }).__realLog; if (!l) return null; return { ready: l.ready && l.spawn ? Math.round(l.ready - l.spawn) : null, pending: l.reqs.filter((r) => r.answered === null).map((r) => r.method), slow: l.reqs.filter((r) => r.answered !== null && r.answered - r.sent > 1000).map((r) => r.method + ' ' + Math.round(r.answered! - r.sent) + 'ms'), stillSkeleton: [...document.querySelectorAll('[data-testid="skeleton"], span.ph')].filter((e) => (e as HTMLElement).getBoundingClientRect().width > 0).length } })
    const kb = st.shootAt || process.env.UX1_NO_KB ? null : await keyboardPass(o.page, st.scope ?? null)
    results.push({ key, state: st.name, size: [w, h], beta, browser: harnessBrowserName, load, coldMs, slow, active, markBox, settledTimeout: settled === null && !st.shootAt, actErr, dom, kb, console: o.console })
    console.log(key, 'cold', coldMs, 'load', load, actErr ? 'ACT ' + actErr : '', 'console', o.console.length)
  } catch (e) {
    results.push({ key, error: String(e).slice(0, 500) })
    console.log(key, 'ERROR', String(e).slice(0, 200))
  } finally {
    o?.child()?.kill()
    const video = VIDEO ? o?.page.video() : null
    await o?.page.context().close().catch(() => {})
    if (video) { await video.saveAs(join(VIDEO, key + '.webm')).catch(() => {}); await video.delete().catch(() => {}) }
  }
  writeFileSync(join(outDir, 'audit.json'), JSON.stringify(results, null, 1))
}
await browser.close()
await server.close()
process.exit(0)
