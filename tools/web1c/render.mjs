// WEB-1c B2 and C6 (WEB.md V2, V10): the website's render sweep. Every screen and state, at phone widths (portrait and landscape),
// 768 px and larger text, in Chromium and WebKit, headless, with touch emulated; each shot full-page (the app scrolls inside its
// content, so a shot is stitched from the scroller's slices) with DOM checks as numbers: the page wider than the screen, text over
// text, cut text (and text cut with an ellipsis, listed apart), controls off screen, targets under 44 px, anything under a bottom
// bar; and every text box with the on-screen keyboard emulated (the viewport 300 px shorter, the box scrolled into view as a phone
// does): is the box, and its label, in view and uncovered, and is its text 16 px or more (iOS zooms on a smaller one).
// Libraries are made up or public games (tools/web1c/library.py), never anyone's own.
//
//   node tools/web1c/render.mjs --root <site> --out <dir> [--engines chromium,webkit] [--views 320,360,...] [--only <state>]
//        [--lib <reviewed.db>] [--lib0 <unreviewed.db>] [--port 8841] [--no-review-run]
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
const outDir = path.resolve(opt('--out', path.join(repo, 'review', 'scratch', 'web1c', 'render')))
// a fresh port each run by default: WebKit keeps a site's storage by origin across profiles (measured 2026-12-13), so a port an
// earlier run used may hold its games
const port = Number(opt('--port', String(20000 + Math.floor(Math.random() * 20000))))
const engines = opt('--engines', 'chromium,webkit').split(',')
const only = opt('--only', '')
const lib = opt('--lib', path.join(repo, '..', '..', '.work', 'web1c', 'library.db'))
const lib0 = opt('--lib0', path.join(repo, '..', '..', '.work', 'web1c', 'library-noreviews.db'))
const runReview = !args.includes('--no-review-run')
export const VIEWS = {
  '320': [320, 568], '360': [360, 780], '390': [390, 844], '412': [412, 915], '430': [430, 932],
  'land844': [844, 390], 'land915': [915, 412], '768': [768, 1024],
  // smaller phones on their side (the checker's round 3: a 320 x 568 phone turned, a 375 x 667 one)
  'land568': [568, 320], 'land667': [667, 375],
  // larger text: 130% of 390 x 844, as a page zoomed to 130% lays out (the screen's CSS width divided by 1.3)
  '390t130': [300, 649],
  // ACC-FIX C5 (B4's heights): phones' page heights with their browser's bars shown, then collapsed (or the full screen); the phone
  // Review's states are swept at every one of them, also in the gate (REVIEW_HEIGHTS below)
  // (all 16 of B4's, and phones on their side: the landscape layout's lower area, the checker's round 1)
  ...Object.fromEntries(['320x460', '320x548', '360x560', '360x640', '360x740', '375x553', '375x628', '390x664', '390x750', '390x844',
    '412x732', '412x800', '412x915', '430x740', '430x830', '430x932', '568x320', '640x360', '667x375', '844x390']
    .map((k) => [k, k.split('x').map(Number)])),
}
export const REVIEW_HEIGHTS = ['320x460', '320x548', '360x560', '360x640', '360x740', '375x553', '375x628', '390x664', '390x750', '390x844',
  '412x732', '412x800', '412x915', '430x740', '430x830', '430x932', '568x320', '640x360', '667x375', '844x390']
// WEB-1c C6: a close capped at 15 s (WebKit's has hung), and a watchdog that writes what was measured and exits (--max-seconds)
const closed = (x) => Promise.race([x.close().catch(() => {}), new Promise((r) => setTimeout(r, 15000))])
const maxSeconds = Number(opt('--max-seconds', '1800'))
setTimeout(() => { out.errors.push({ step: 'watchdog', error: `stopped after ${maxSeconds} s` }); try { server.kill() } catch {} ; finish(3) }, maxSeconds * 1000).unref()
const viewsAsked = args.includes('--views')
const views = opt('--views', Object.keys(VIEWS).join(',')).split(',')
fs.mkdirSync(outDir, { recursive: true })
const server = spawn(process.execPath, [path.join(repo, 'desktop', 'web', 'serve.mjs'), root, '--port', String(port), '--isolate'], { stdio: 'ignore' })
const out = { when: new Date().toISOString(), root, serverPid: server.pid, engines, views, media: {}, shots: [], errors: [], pageErrors: [] }
const APP = 'http://localhost:' + port + '/'
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
await sleep(800)

// ── the DOM checks, in the page ──
const CHECK = () => {
  const vw = innerWidth, vh = innerHeight
  const doc = document.scrollingElement
  // a chess board taller than the view can never be seen whole (the checker's round 1: a phone on its side)
  const boardTall = [...document.querySelectorAll('cg-board')].map((b) => b.getBoundingClientRect()).filter((r) => r.width > 0 && r.height > innerHeight + 1).map((r) => Math.round(r.height))
  const res = { boardTall, vp: [innerWidth, innerHeight, doc.clientWidth, doc.clientHeight, scrollX, scrollY, visualViewport?.width, visualViewport?.height, visualViewport?.offsetTop, doc.scrollWidth, doc.scrollHeight].map((x) => Math.round(x ?? -1)), pageOverflowX: Math.max(0, doc.scrollWidth - doc.clientWidth), contentOverflowX: null, overlaps: [], cut: [], ellipsis: [], offscreen: [], small: [], underBar: [] }
  const content = document.querySelector('main.content')
  if (content) res.contentOverflowX = Math.max(0, content.scrollWidth - content.clientWidth)
  let n = window.__wn || 0
  const id = (e) => { if (!e.__wid) { e.__wid = ++n; window.__wn = n } return e.__wid }
  const name = (e) => ((e.getAttribute && (e.getAttribute('aria-label') || e.getAttribute('data-testid'))) || e.textContent || e.tagName || '').replace(/\s+/g, ' ').trim().slice(0, 40)
  const shownCache = new Map()
  const shown = (e) => {
    if (shownCache.has(e)) return shownCache.get(e)
    let ok = true
    for (let p = e; p && p.nodeType === 1; p = p.parentElement) { const s = getComputedStyle(p); if (s.display === 'none' || s.visibility === 'hidden' || s.opacity === '0') { ok = false; break } }
    shownCache.set(e, ok)
    return ok
  }
  const inter = (a, b) => ({ l: Math.max(a.l, b.l), t: Math.max(a.t, b.t), r: Math.min(a.r, b.r), b: Math.min(a.b, b.b) })
  const area = (a) => Math.max(0, a.r - a.l) * Math.max(0, a.b - a.t)
  const R = (rc) => ({ l: rc.left, t: rc.top, r: rc.right, b: rc.bottom })
  // the clip an element is drawn in: every ancestor that clips (scrolling ones included) and the viewport
  const clipOf = (e, scrollersToo = true) => {
    let c = { l: scrollersToo ? 0 : -1e9, t: scrollersToo ? 0 : -1e9, r: scrollersToo ? vw : 1e9, b: scrollersToo ? vh : 1e9 }
    for (let p = e.parentElement; p; p = p.parentElement) {
      const s = getComputedStyle(p)
      const cx = s.overflowX !== 'visible', cy = s.overflowY !== 'visible'
      const scroller = /(auto|scroll)/.test(s.overflowX + s.overflowY)
      if ((cx || cy) && (scrollersToo || !scroller)) {
        const r = p.getBoundingClientRect()
        if (cx) { c.l = Math.max(c.l, r.left); c.r = Math.min(c.r, r.right) }
        if (cy) { c.t = Math.max(c.t, r.top); c.b = Math.min(c.b, r.bottom) }
      }
      if (s.position === 'fixed') break
    }
    return c
  }
  const inHScroller = (e) => { for (let p = e.parentElement; p; p = p.parentElement) { const s = getComputedStyle(p); if (/(auto|scroll)/.test(s.overflowX) && p.scrollWidth > p.clientWidth + 1) return true } return false }
  const SKIP = 'svg, cg-container, cg-board, .cg-wrap, script, style, [aria-hidden="true"], .sr-only, .visually-hidden, [data-shot-skip]'
  // bottom bars: the phone tabs, and anything marked as one
  const bars = [...document.querySelectorAll('[data-testid="phone-tabs"], [data-bottom-bar]')].filter((b) => shown(b)).map((b) => ({ el: b, r: R(b.getBoundingClientRect()) }))
  // texts
  const texts = []
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT)
  while (w.nextNode()) {
    const t = w.currentNode
    const s = t.textContent.trim()
    if (!s) continue
    const el = t.parentElement
    if (!el || el.closest(SKIP) || !shown(el)) continue
    // a closed <details>' content is not drawn, though its style says it is
    if (el.closest('details:not([open])') && !el.closest('summary')) continue
    const rg = document.createRange()
    rg.selectNodeContents(t)
    // the text's own element clips it too (an ellipsis cuts the text inside its own box; WEB-1c C2: B's sweep counted such
    // text as drawn past its box, over its neighbours)
    const own = getComputedStyle(el)
    const clip0 = clipOf(el)
    const er = R(el.getBoundingClientRect())
    const clip = { l: own.overflowX !== 'visible' ? Math.max(clip0.l, er.l) : clip0.l, r: own.overflowX !== 'visible' ? Math.min(clip0.r, er.r) : clip0.r,
      t: own.overflowY !== 'visible' ? Math.max(clip0.t, er.t) : clip0.t, b: own.overflowY !== 'visible' ? Math.min(clip0.b, er.b) : clip0.b }
    const hardClip = clipOf(el, false)
    for (const rc of rg.getClientRects()) {
      if (rc.width < 2 || rc.height < 2) continue
      const r = R(rc)
      const v = inter(r, clip)
      if (area(v) <= 0) continue
      texts.push({ el, v, s: s.slice(0, 30) })
      const hv = inter(r, hardClip)
      if (area(hv) > 0 && (r.l < hardClip.l - 1 || r.r > hardClip.r + 1 || r.t < hardClip.t - 1 || r.b > hardClip.b + 1)) {
        const st = getComputedStyle(el)
        ;(st.textOverflow === 'ellipsis' ? res.ellipsis : res.cut).push({ k: id(el), text: s.slice(0, 40), box: [Math.round(r.l), Math.round(r.t), Math.round(r.r - r.l), Math.round(r.b - r.t)] })
      }
    }
  }
  // elements cutting their own text (overflow hidden, wider or taller than shown)
  for (const el of new Set(texts.map((x) => x.el))) {
    const st = getComputedStyle(el)
    if (st.overflowX === 'visible' && st.overflowY === 'visible') continue
    if (/(auto|scroll)/.test(st.overflowX + st.overflowY)) continue
    const wide = el.scrollWidth > el.clientWidth + 1, tall = el.scrollHeight > el.clientHeight + 2 && st.webkitLineClamp === 'none'
    if (!wide && !tall) continue
    const rec = { k: id(el), text: (el.textContent || '').trim().slice(0, 40), by: [el.scrollWidth - el.clientWidth, el.scrollHeight - el.clientHeight] }
    ;(st.textOverflow === 'ellipsis' || st.webkitLineClamp !== 'none' ? res.ellipsis : res.cut).push(rec)
  }
  // text over text: both texts drawn where they are (a text under a dialog's scrim is covered, not overlapped)
  const paintedCache = new Map()
  const painted = (t) => {
    if (paintedCache.has(t)) return paintedCache.get(t)
    const h = document.elementFromPoint((t.v.l + t.v.r) / 2, (t.v.t + t.v.b) / 2)
    const ok = !!h && (h === t.el || t.el.contains(h) || h.contains(t.el))
    paintedCache.set(t, ok)
    return ok
  }
  for (let i = 0; i < texts.length; i++) for (let j = i + 1; j < texts.length; j++) {
    const a = texts[i], b = texts[j]
    if (a.el === b.el || a.el.contains(b.el) || b.el.contains(a.el)) continue
    const x = inter(a.v, b.v)
    if (!(x.r - x.l >= 2 && x.b - x.t >= 3 && area(x) >= 8)) continue
    if (!painted(a) || !painted(b)) continue
    res.overlaps.push({ k: id(a.el) + '/' + id(b.el), a: a.s, b: b.s, box: [Math.round(x.l), Math.round(x.t), Math.round(x.r - x.l), Math.round(x.b - x.t)] })
  }
  // controls
  const touch = matchMedia('(pointer: coarse)').matches
  for (const el of document.querySelectorAll('button, a[href], input:not([type="hidden"]), select, textarea, summary, [role="button"], [role="tab"], [role="switch"], [role="checkbox"], [role="radio"], [role="menuitem"], [role="option"], [tabindex="0"]')) {
    if (el.closest(SKIP.replace('[aria-hidden="true"], ', '')) && !el.closest('[aria-hidden="true"]') === false) continue
    if (!shown(el) || el.disabled) continue
    const rc = el.getBoundingClientRect()
    if (!rc.width || !rc.height) continue
    const clip = clipOf(el)
    const v = inter(R(rc), clip)
    if ((rc.right > vw + 0.5 || rc.left < -0.5) && !inHScroller(el)) res.offscreen.push({ k: id(el), name: name(el), lr: [Math.round(rc.left), Math.round(rc.right)] })
    if (area(v) <= 0) continue
    const hc = document.elementFromPoint((v.l + v.r) / 2, (v.t + v.b) / 2)
    if (!hc || !(hc === el || el.contains(hc) || hc.contains(el) || (el.closest('label') && el.closest('label').contains(hc)))) continue   // covered (a scrim, a sheet)
    // the target: the control or the label that wraps it, whichever is bigger
    let tw = rc.width, th = rc.height
    const lab = el.closest('label')
    if (lab) { const lr = lab.getBoundingClientRect(); tw = Math.max(tw, lr.width); th = Math.max(th, lr.height) }
    const inline = el.tagName === 'A' && getComputedStyle(el).display === 'inline' && (el.parentElement?.textContent || '').trim().length > (el.textContent || '').trim().length + 3
    // SHIP-3 D (his ruling, 2026-12-27): the phone Review's engine lines are less than 44 px, never under 30, where 44 px would hide the graph or the
    // move strip; the row is the whole target. Its own height rule (lineRowPx, --line-row) says how much, and only that height passes here
    const lineRow = el.classList.contains('lrow') && tw >= 44 && th >= 30 && Math.abs(th - parseFloat(getComputedStyle(el).getPropertyValue('--line-row'))) < 0.6
    if (touch && !inline && !lineRow && (tw < 44 || th < 44) && !(el.type === 'range')) res.small.push({ k: id(el), name: name(el), wh: [Math.round(tw), Math.round(th)] })
    for (const bar of bars) {
      if (bar.el.contains(el)) continue
      const x = inter(v, bar.r)
      if (area(x) <= 4) continue
      const hit = document.elementFromPoint((x.l + x.r) / 2, (x.t + x.b) / 2)
      if (hit && bar.el.contains(hit)) res.underBar.push({ k: id(el), name: name(el), bar: bar.el.getAttribute('data-testid') || 'bar', v: [v.l, v.t, v.r, v.b].map(Math.round), barBox: [bar.r.l, bar.r.t, bar.r.r, bar.r.b].map(Math.round) })
    }
  }
  // text drawn under another box (the checker's round 2: a wrapped line under the board): its middle hits something that is neither it,
  // inside it, nor around it; a dialog's scrim over the page and the bottom bars (underBar) are not counted
  res.covered = []
  for (const t of texts) {
    const cx = (t.v.l + t.v.r) / 2, cy = (t.v.t + t.v.b) / 2
    if (cx < 0 || cy < 0 || cx >= innerWidth || cy >= innerHeight) continue
    const hit = document.elementFromPoint(cx, cy)
    if (!hit || t.el.contains(hit) || hit.contains(t.el)) continue
    if (bars.some((b) => b.el.contains(hit))) continue
    // a mark drawn over the board that clicks pass through (pointer-events: none) is not hit-tested; text that scrolls under a sticky or
    // fixed bar scrolls out again (as under the bottom bars)
    if (getComputedStyle(t.el).pointerEvents === 'none') continue
    let pinned = false
    for (let p = hit; p && p !== document.body; p = p.parentElement) { const pos = getComputedStyle(p).position; if (pos === 'sticky' || pos === 'fixed') { pinned = !p.contains(t.el); break } }
    if (pinned && !hit.closest('[data-testid="report-line"]')) continue
    if (hit.closest('[role="dialog"], dialog, .scrim, [data-scrim]')) continue
    res.covered.push({ k: id(t.el), text: t.s, by: (hit.getAttribute('data-testid') || hit.tagName + '.' + String(hit.className).replace(/svelte-\w+/g, '').trim()).slice(0, 40) })
  }
  for (const t of texts) for (const bar of bars) {
    if (bar.el.contains(t.el)) continue
    const x = inter(t.v, bar.r)
    if (area(x) <= 4) continue
    const hit = document.elementFromPoint((x.l + x.r) / 2, (x.t + x.b) / 2)
    if (hit && bar.el.contains(hit)) res.underBar.push({ k: id(t.el), name: t.s, bar: bar.el.getAttribute('data-testid') || 'bar', v: [t.v.l, t.v.t, t.v.r, t.v.b].map(Math.round), barBox: [bar.r.l, bar.r.t, bar.r.r, bar.r.b].map(Math.round) })
  }
  // squeezed: a text box under 80 px wide wrapping to 3 lines or more (one word per line), a text input under 120 px wide
  res.squeezed = []
  for (const el of new Set(texts.map((x) => x.el))) {
    const r = el.getBoundingClientRect()
    const lh = parseFloat(getComputedStyle(el).lineHeight) || parseFloat(getComputedStyle(el).fontSize) * 1.3
    if (r.width < 80 && r.height >= lh * 2.6 && (el.textContent || '').trim().length > 12) res.squeezed.push({ k: id(el), text: (el.textContent || '').trim().slice(0, 40), wh: [Math.round(r.width), Math.round(r.height)] })
  }
  for (const el of document.querySelectorAll('input[type="text"], input[type="search"], input:not([type]), textarea')) {
    if (!shown(el)) continue
    const r = el.getBoundingClientRect()
    if (r.width > 0 && r.width < 120) res.squeezed.push({ k: id(el), text: 'input ' + name(el), wh: [Math.round(r.width), Math.round(r.height)] })
  }
  // ACC-FIX C5 (WEB.md "ACC-FIX", AF9): a box that must show whole or not at all (the phone Review's graph and move strip, the summary's
  // graph) drawn partly hidden by an ancestor that clips without scrolling (overflow hidden or clip): its box, and the part shown
  res.clipped = []
  for (const el of document.querySelectorAll('[data-testid="phone-review"] .scrub, [data-testid="phone-review"] .mstrip, [data-testid="phone-review"] .sgraph')) {
    if (!shown(el)) continue
    const r = R(el.getBoundingClientRect())
    if (r.r - r.l <= 0 || r.b - r.t <= 0) continue
    let v = { ...r }
    for (let p = el.parentElement; p && p !== document.documentElement; p = p.parentElement) {
      const s = getComputedStyle(p)
      // inside a scroller the box can be scrolled into view: what clips beyond it does not cut it
      if (/(auto|scroll)/.test(s.overflowX + s.overflowY)) break
      const hard = (o) => o === 'hidden' || o === 'clip'
      if (hard(s.overflowX) || hard(s.overflowY)) {
        const pr = R(p.getBoundingClientRect())
        v = { l: hard(s.overflowX) ? Math.max(v.l, pr.l) : v.l, r: hard(s.overflowX) ? Math.min(v.r, pr.r) : v.r, t: hard(s.overflowY) ? Math.max(v.t, pr.t) : v.t, b: hard(s.overflowY) ? Math.min(v.b, pr.b) : v.b }
      }
    }
    const shownH = Math.max(0, v.b - v.t), shownW = Math.max(0, v.r - v.l)
    if (shownH < r.b - r.t - 0.5 || (shownW < r.r - r.l - 0.5 && !el.classList.contains('mstrip'))) {
      res.clipped.push({ k: id(el), name: el.className.replace(/svelte-\w+/g, '').trim(), box: [r.l, r.t, r.r - r.l, r.b - r.t].map(Math.round), shown: [Math.round(shownW), Math.round(shownH)] })
    }
  }
  return res
}

// ── the on-screen keyboard: each text box ──
async function keyboardChecks(page, [vw, vh]) {
  const boxes = await page.$$('input:not([type=hidden]):not([type=file]):not([type=checkbox]):not([type=radio]):not([type=range]):not([type=color]), textarea, [contenteditable="true"]')
  const res = []
  for (const b of boxes) {
    const vis = await b.evaluate((e) => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' })
    if (!vis) continue
    await b.focus().catch(() => {})
    // the keyboard: 300 px, or 55 % of a short screen's height (a phone on its side: B measured with 300 everywhere, which left a 568 x 320
    // phone a 20 px view, less than one text box; phone keyboards take about half a landscape screen)
    await page.setViewportSize({ width: vw, height: vh - Math.min(300, Math.round(vh * 0.55)) })
    await sleep(250)
    const m = await b.evaluate((e) => {
      e.scrollIntoView({ block: 'nearest', inline: 'nearest' })
      const H = innerHeight, W = innerWidth
      const r = e.getBoundingClientRect()
      const cx = Math.min(W - 1, Math.max(0, r.left + r.width / 2)), cy = Math.min(H - 1, Math.max(0, r.top + r.height / 2))
      const hit = document.elementFromPoint(cx, cy)
      let label = null
      if (e.id) label = document.querySelector('label[for="' + CSS.escape(e.id) + '"]')
      if (!label) label = e.closest('label')
      if (!label && e.getAttribute('aria-labelledby')) label = document.getElementById(e.getAttribute('aria-labelledby').split(' ')[0])
      let labelInView = null
      if (label && label !== e) { const lr = label.getBoundingClientRect(); labelInView = lr.top >= -1 && lr.bottom <= H + 1 && lr.width > 0 }
      return { name: (e.getAttribute('aria-label') || e.getAttribute('placeholder') || e.name || e.id || e.tagName).slice(0, 40),
        inView: r.top >= -1 && r.bottom <= H + 1 && r.left >= -1 && r.right <= W + 1, covered: !!hit && hit !== e && !e.contains(hit) && !(hit.contains(e) && hit.tagName === 'LABEL'),
        coveredBy: hit && hit !== e && !e.contains(hit) ? (hit.getAttribute('data-testid') || hit.className || hit.tagName).toString().slice(0, 40) : null,
        labelInView, fontPx: parseFloat(getComputedStyle(e).fontSize), box: [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)] }
    })
    res.push(m)
    await page.setViewportSize({ width: vw, height: vh })
    await b.evaluate((e) => e.blur())
    await sleep(120)
  }
  return res
}

// ── a full-page shot: stitched from the scroller's slices; the checks run at each slice ──
let composer = null
async function fullShot(page, file) {
  const info = await page.evaluate(() => {
    document.querySelectorAll('[data-shot-scroller]').forEach((e) => e.removeAttribute('data-shot-scroller'))
    let best = null, a = 0
    for (const e of document.querySelectorAll('body *')) {
      const s = getComputedStyle(e)
      if (!/(auto|scroll)/.test(s.overflowY) || e.scrollHeight <= e.clientHeight + 2 || e.clientHeight < 120) continue
      const r = e.getBoundingClientRect()
      if (r.width * r.height > a && r.width > innerWidth * 0.5) { a = r.width * r.height; best = e }
    }
    const docScroll = document.scrollingElement.scrollHeight > innerHeight + 2
    if (!best) return { kind: docScroll ? 'doc' : 'none' }
    best.setAttribute('data-shot-scroller', '1')
    const r = best.getBoundingClientRect()
    return { kind: 'el', top: Math.max(0, Math.round(r.top)), bottom: Math.min(innerHeight, Math.round(r.bottom)), sh: best.scrollHeight, ch: best.clientHeight, docScroll }
  })
  const checks = []
  if (info.kind !== 'el') {
    checks.push(await page.evaluate(CHECK))
    if (info.kind === 'doc') {
      // the document scrolls: check each screenful, then Playwright's full page
      const H = await page.evaluate(() => document.scrollingElement.scrollHeight)
      const vh = page.viewportSize().height
      for (let y = vh; y < H; y += vh) { await page.evaluate((y) => window.scrollTo(0, y), y); await sleep(80); checks.push(await page.evaluate(CHECK)) }
      await page.evaluate(() => window.scrollTo(0, 0))
    }
    await page.screenshot({ path: file, fullPage: true })
    return { checks, slices: 1, kind: info.kind }
  }
  const vp = page.viewportSize()
  const sliceH = info.bottom - info.top
  const tops = []
  for (let st = 0; ; st += sliceH) { const s = Math.min(st, info.sh - info.ch); tops.push(s); if (s >= info.sh - info.ch) break }
  const shots = []
  for (const st of tops) {
    await page.evaluate((st) => { const e = document.querySelector('[data-shot-scroller]'); e.scrollTop = st }, st)
    await sleep(140)
    checks.push(await page.evaluate(CHECK))
    shots.push({ st, png: (await page.screenshot()).toString('base64') })
  }
  await page.evaluate(() => { const e = document.querySelector('[data-shot-scroller]'); e.scrollTop = 0 })
  const total = info.top + info.sh + (vp.height - info.bottom)
  const png = await composer.evaluate(async ({ shots, top, bottom, W, H, total }) => {
    const load = (s) => new Promise((r) => { const i = new Image(); i.onload = () => r(i); i.src = 'data:image/png;base64,' + s })
    const imgs = await Promise.all(shots.map((s) => load(s.png)))
    const c = document.createElement('canvas'); c.width = W; c.height = total
    const x = c.getContext('2d')
    const sc = imgs[0].width / W
    x.drawImage(imgs[0], 0, 0, imgs[0].width, top * sc, 0, 0, W, top)
    shots.forEach((s, k) => x.drawImage(imgs[k], 0, top * sc, imgs[k].width, (bottom - top) * sc, 0, top + s.st, W, bottom - top))
    const last = imgs[imgs.length - 1]
    x.drawImage(last, 0, bottom * sc, last.width, (H - bottom) * sc, 0, total - (H - bottom), W, H - bottom)
    return c.toDataURL('image/png').split(',')[1]
  }, { shots, top: info.top, bottom: info.bottom, W: vp.width, H: vp.height, total })
  fs.writeFileSync(file, Buffer.from(png, 'base64'))
  return { checks, slices: shots.length, kind: 'el', fullHeight: total }
}

function merge(checks) {
  const m = { pageOverflowX: 0, contentOverflowX: 0 }
  for (const k of ['overlaps', 'cut', 'ellipsis', 'offscreen', 'small', 'underBar', 'squeezed', 'covered', 'clipped']) {
    const seen = new Map()
    for (const c of checks) for (const it of c[k] || []) if (!seen.has(it.k)) seen.set(it.k, it)
    m[k] = [...seen.values()]
  }
  for (const c of checks) { m.pageOverflowX = Math.max(m.pageOverflowX, c.pageOverflowX); m.contentOverflowX = Math.max(m.contentOverflowX, c.contentOverflowX ?? 0) }
  m.vp = checks.map((c) => c.vp)
  m.boardTall = Math.max(0, ...checks.flatMap((c) => c.boardTall || []))
  return m
}

async function shoot(page, engine, state, opts = {}) {
  if (only && !state.includes(only)) return
  // WEB-1c C6: a state's own views are limited to --views when it is given (the gate's 360 and 390); ACC-FIX C5: a state's heights
  // (opts.heights, the phone Review's) are always swept
  const own = opts.views ? opts.views.filter((x) => !viewsAsked || views.includes(x)) : views.filter((x) => !REVIEW_HEIGHTS.includes(x))
  for (const v of [...own, ...(opts.heights || []).filter((x) => !own.includes(x))]) {
    const [w, h] = VIEWS[v]
    await page.setViewportSize({ width: w, height: h })
    await sleep(opts.settle ?? 700)
    // WebKit leaves fixed boxes where a larger viewport had them after Playwright shrinks the window (measured 2026-12-13: the phone tabs
    // at 495-551 and 312 px wide in a 320 × 568 view until the next layout); a phone does not resize so. A forced layout puts them back.
    await page.evaluate(() => { const d = document.documentElement; d.style.display = 'none'; void d.offsetHeight; d.style.display = '' })
    await sleep(150)
    if (opts.before) await opts.before(page).catch(() => {})
    const file = path.join(outDir, engine, state + '-' + v + '.png')
    fs.mkdirSync(path.dirname(file), { recursive: true })
    try {
      const s = await fullShot(page, file)
      const m = merge(s.checks)
      const kb = opts.keyboard === false ? [] : await keyboardChecks(page, [w, h])
      const rec = { boardTall: m.boardTall, vp: m.vp, engine, state, view: v, size: [w, h], file: path.relative(repo, file), slices: s.slices, fullHeight: s.fullHeight ?? null,
        pageOverflowX: m.pageOverflowX, contentOverflowX: m.contentOverflowX,
        counts: { overlaps: m.overlaps.length, cut: m.cut.length, ellipsis: m.ellipsis.length, offscreen: m.offscreen.length, small: m.small.length, underBar: m.underBar.length, squeezed: m.squeezed.length, covered: m.covered.length, clipped: m.clipped.length,
          kbHidden: kb.filter((k) => !k.inView || k.covered).length, kbSmallText: kb.filter((k) => k.fontPx < 16).length },
        overlaps: m.overlaps.slice(0, 12), cut: m.cut.slice(0, 12), ellipsis: m.ellipsis.slice(0, 8), offscreen: m.offscreen.slice(0, 12), small: m.small.slice(0, 20), underBar: m.underBar.slice(0, 12), squeezed: m.squeezed.slice(0, 12), covered: m.covered.slice(0, 12), clipped: m.clipped.slice(0, 6), keyboard: kb }
      out.shots.push(rec)
    } catch (e) {
      out.errors.push({ engine, state, view: v, error: String(e).slice(0, 300) })
    }
  }
}

async function nav(page, label) {
  // a focused text box hides the phone's tabs (WEB-1c C2: they step aside for the keyboard); leave it first
  await page.evaluate(() => { const a = document.activeElement; if (a && a !== document.body && a.blur) a.blur() }).catch(() => {})
  await sleep(500)
  const tabs = page.getByTestId('phone-tabs')
  // the phone Review has no tabs under it (WEB-1c C1): its own back button first
  if (!(await tabs.isVisible().catch(() => false)) && (await page.getByTestId('phone-review').isVisible().catch(() => false))) {
    await page.getByTestId('phone-review').getByRole('button', { name: /^Back to/ }).first().click().catch(() => {})
    await sleep(1000)
  }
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
  await page.getByTestId('settings-library').locator('p.note[role=status]').waitFor({ timeout: 120000 })
  const t = (await page.getByTestId('settings-library').locator('p.note[role=status]').textContent()).trim()
  await sleep(1500)
  return t
}
async function step(name, fn) {
  if (only && !name.includes(only) && !['import', 'library'].some((x) => name.includes(x))) { try { await fn(true) } catch (e) { out.errors.push({ step: name, error: String(e).slice(0, 300) }) } return }
  try { await fn(false) } catch (e) { out.errors.push({ step: name, error: String(e).slice(0, 500) }) }
}


// WebKit's throwaway profiles refuse the site's storage (OPFS: "UnknownError: The operation failed for an unknown transient reason",
// measured 2026-12-13; Safari's Private Browsing is the same kind of profile): WebKit gets a fresh persistent profile per context.
// Every request off this server is refused (the site's own API is production's: never called from a test). WebKit does not route a
// worker's requests through Playwright (measured 2026-12-13: a username check from the worker reached Chess.com), so there every request
// off this machine also goes to a proxy that is not there.
const os = await import('node:os')
async function newCtx(browserType, browser, opts) {
  const ctx = browserType.name() === 'webkit'
    ? await browserType.launchPersistentContext(fs.mkdtempSync(path.join(os.tmpdir(), 'web1c-wk-')), { headless: true, proxy: { server: 'http://127.0.0.1:9', bypass: 'localhost,127.0.0.1' }, ...opts })
    : await browser.newContext(opts)
  await ctx.route((u) => !u.href.startsWith(APP), (r) => r.abort())
  return ctx
}
for (const engine of engines) {
  const bt = pw[engine]
  const browser = await bt.launch({ headless: true })
  composer = await (await browser.newContext()).newPage()
  const ctxOpts = { viewport: { width: 390, height: 844 }, deviceScaleFactor: 1, hasTouch: true, isMobile: true, acceptDownloads: true, serviceWorkers: 'allow' }
  try {
    // ── the first visit (a fresh profile) ──
    await step('first-visit', async () => {
      const ctx = await newCtx(bt, browser, ctxOpts)
      const page = await ctx.newPage()
      page.on('pageerror', (e) => out.pageErrors.push({ engine, e: String(e).slice(0, 200) }))
      await page.goto(APP)
      // the first load fills the service worker's cache; a slow one gets one reload before it counts as an error
      if (!(await page.getByTestId('first-visit').waitFor({ timeout: 180000 }).then(() => true, () => false))) {
        await page.reload()
        await page.getByTestId('first-visit').waitFor({ timeout: 180000 })
      }
      out.media[engine] = await page.evaluate(() => ({ coarse: matchMedia('(pointer: coarse)').matches, hoverNone: matchMedia('(hover: none)').matches, ua: navigator.userAgent }))
      await shoot(page, engine, 'first-visit', { keyboard: true })
      await closed(ctx)
    })
    const ctx = await newCtx(bt, browser, ctxOpts)
    await ctx.addInitScript(() => localStorage.setItem('zugzwang-welcome', 'skipped'))
    const page = await ctx.newPage()
    page.on('pageerror', (e) => out.pageErrors.push({ engine, e: String(e).slice(0, 200) }))
    await page.goto(APP)
    await page.getByTestId('phone-tabs').waitFor({ timeout: 180000 })
    // ── games without reviews ──
    await step('library0', async () => { out['import0-' + engine] = await importLibrary(page, lib0) })
    await step('home-noreviews', async (skip) => { if (skip) return; await nav(page, 'Home'); await sleep(1500); await shoot(page, engine, 'home-noreviews') })
    await step('games-noreviews', async (skip) => { if (skip) return; await nav(page, 'Games'); await page.locator('[data-game-id]').first().waitFor({ timeout: 60000 }); await shoot(page, engine, 'games-noreviews') })
    if (runReview) await step('review-running', async (skip) => {
      if (skip) return
      await page.setViewportSize({ width: 390, height: 844 })
      await nav(page, 'Games')
      await page.locator('[data-game-id]').first().getByTestId('review-now').click()
      const sheet = page.getByTestId('phone-review-sheet')
      if (await sheet.waitFor({ timeout: 8000 }).then(() => true).catch(() => false)) {
        await shoot(page, engine, 'review-phone-sheet', { views: ['320', '360', '390', 'land844'] })
        await page.setViewportSize({ width: 390, height: 844 })
        await sheet.getByRole('button', { name: 'Download and review' }).click()
      }
      await page.getByTestId('review-analysing').waitFor({ timeout: 60000 }).catch(() => {})
      await sleep(2500)
      await shoot(page, engine, 'review-running', { views: ['320', '360', '390', '430', 'land844', '768'], keyboard: false })
      const t0 = Date.now()
      await page.getByTestId('review-analysing').waitFor({ state: 'detached', timeout: 900000 })
      out['reviewSeconds-' + engine] = Math.round((Date.now() - t0) / 100) / 10
      await sleep(2000)
      await shoot(page, engine, 'review-done')
    })
    // ── the reviewed library ──
    await step('library', async () => { out['import-' + engine] = await importLibrary(page, lib) })
    await step('home', async (skip) => { if (skip) return; await page.setViewportSize({ width: 390, height: 844 }); await nav(page, 'Home'); await sleep(2000); await shoot(page, engine, 'home') })
    await step('games', async (skip) => { if (skip) return; await nav(page, 'Games'); await page.locator('[data-game-id]').first().waitFor({ timeout: 60000 }); await shoot(page, engine, 'games') })
    await step('review', async (skip) => {
      if (skip) return
      await page.setViewportSize({ width: 390, height: 844 })
      await nav(page, 'Games')
      const row = page.locator('[data-game-id]').first()
      const rn = row.getByTestId('review-now')
      if (await rn.count()) await rn.click(); else await row.click()
      await sleep(3000)
      await shoot(page, engine, 'review-open')
      const nm = page.getByRole('button', { name: /Next moment/ })
      if (await nm.count()) { await nm.first().click(); await sleep(1500); await shoot(page, engine, 'review-moment') }
      const nx = page.getByRole('button', { name: /^Next move|^Forward|›/ })
      if (await nx.count()) { await nx.first().click().catch(() => {}); await sleep(1200); await shoot(page, engine, 'review-next', { views: ['360', '390', 'land844'] }) }
    })
    // ACC-FIX C5 (WEB.md AF9): the phone Review at every phone height (REVIEW_HEIGHTS): the summary, a move whose verdict is one line
    // (the third, a book move in the sweep's games), a moment; the graph and the strip whole or not drawn (the clipped check)
    await step('review-heights', async (skip) => {
      if (skip) return
      const H = { views: [], heights: REVIEW_HEIGHTS, keyboard: false }
      await page.setViewportSize({ width: 390, height: 844 })
      await nav(page, 'Games')
      await page.locator('[data-game-id]').first().click()
      await page.getByTestId('phone-summary').waitFor({ timeout: 60000 }).catch(() => {})
      await sleep(1500)
      await shoot(page, engine, 'review-h-summary', H)
      await page.setViewportSize({ width: 390, height: 844 }); await sleep(600)
      if (await page.getByTestId('phone-start-review').isVisible().catch(() => false)) await page.getByTestId('phone-start-review').click()
      await sleep(800)
      await page.getByTestId('phone-review').locator('.mstrip .mv').nth(2).click().catch(() => {})
      await sleep(1200)
      await shoot(page, engine, 'review-h-move', H)
      await page.setViewportSize({ width: 390, height: 844 }); await sleep(600)
      const nm = page.getByTestId('phone-next-moment')
      if (await nm.isEnabled().catch(() => false)) { await nm.click(); await sleep(1500); await shoot(page, engine, 'review-h-moment', H) }
    })
    await step('practice', async (skip) => {
      if (skip) return
      await page.setViewportSize({ width: 390, height: 844 })
      await nav(page, 'Practice'); await sleep(1500)
      await shoot(page, engine, 'practice-list')
      const start = page.getByTestId('coach-practice').getByRole('button').first()
      if (await start.count()) {
        await start.click(); await sleep(2000)
        if (await page.getByTestId('practice').count()) {
          await shoot(page, engine, 'practice-item')
          const hint = page.getByTestId('practice-hint')
          if (await hint.count()) { await hint.first().click().catch(() => {}); await sleep(800); await shoot(page, engine, 'practice-hint', { views: ['360', '390', 'land844'] }) }
        }
      }
    })
    await step('puzzles', async (skip) => {
      if (skip) return
      await page.setViewportSize({ width: 390, height: 844 })
      await nav(page, 'Puzzles'); await sleep(3000)
      await shoot(page, engine, 'puzzles-lobby')
      const card = page.getByTestId('puzzle-cards').getByRole('button', { name: /^Start rated/ }).first()
      if (await card.count()) { await card.click(); await sleep(6000); await shoot(page, engine, 'puzzle-session') }
    })
    await step('settings', async (skip) => {
      if (skip) return
      await page.setViewportSize({ width: 390, height: 844 })
      await nav(page, 'Settings'); await sleep(1500)
      await shoot(page, engine, 'settings')
      // WEB-1c C2 (WB11): on a phone Settings is a list; each section's own page, opened from its row
      const rows = await page.locator('[data-testid^="settings-row-"]').evaluateAll((els) => els.map((e) => e.getAttribute('data-testid')))
      for (const id of rows) {
        const k = id.replace('settings-row-', '')
        if (only && !('settings-' + k).includes(only) && !'settings'.includes(only)) continue
        await page.setViewportSize({ width: 390, height: 844 }); await sleep(500)
        await page.getByTestId(id).click(); await sleep(1200)
        await shoot(page, engine, 'settings-' + k, { views: ['320', '360', '390', '430', 'land844', '390t130'] })
        await page.setViewportSize({ width: 390, height: 844 }); await sleep(500)
        await page.getByRole('button', { name: '‹ Settings' }).click().catch(() => {}); await sleep(700)
      }
      // Game sync with an account saved (WB11's third frame): a made-up name; its check is refused here (nothing leaves the machine)
      if (await page.getByTestId('settings-row-accounts').isVisible().catch(() => false) && (!only || 'settings-sync-linked'.includes(only))) {
        const accounts = page.locator('section[aria-labelledby="s-accounts"]')
        await page.getByTestId('settings-row-accounts').click(); await sleep(800)
        await accounts.locator('input').first().fill('player_a')
        await accounts.getByRole('button', { name: /^Save/ }).first().click(); await sleep(2500)
        await page.getByRole('button', { name: '‹ Settings' }).click(); await sleep(700)
        await page.getByTestId('settings-row-sync').click(); await sleep(1500)
        await shoot(page, engine, 'settings-sync-linked', { views: ['320', '390', 'land844'] })
        await page.setViewportSize({ width: 390, height: 844 }); await sleep(500)
        await page.getByRole('button', { name: '‹ Settings' }).click(); await sleep(700)
        await page.getByTestId('settings-row-accounts').click(); await sleep(800)
        await accounts.locator('input').first().fill('')
        await accounts.getByRole('button', { name: /^Save/ }).first().click(); await sleep(1500)
        await page.getByRole('button', { name: '‹ Settings' }).click(); await sleep(700)
      }
    })
    await step('update-bar', async (skip) => {
      if (skip) return
      await page.setViewportSize({ width: 390, height: 844 })
      await nav(page, 'Settings'); await sleep(800)
      // on a phone the text boxes are on the Accounts page (WEB-1c C2)
      const acc = page.getByTestId('settings-row-accounts')
      if (await acc.isVisible().catch(() => false)) { await acc.click(); await sleep(800) }
      await page.route('**/version.json*', (r) => r.fulfill({ contentType: 'application/json', body: JSON.stringify({ build: 'web1c-render-newer' }) }))
      const box = page.locator('input[type="text"], input:not([type])').first()
      await box.fill('typed')
      await page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')))
      await sleep(1500)
      await shoot(page, engine, 'update-bar', { views: ['320', '360', '390', 'land844', '768'], keyboard: false })
      await page.unroute('**/version.json*')
      await box.fill('')
    })
    await step('error-report', async (skip) => {
      if (skip) return
      await page.setViewportSize({ width: 390, height: 844 })
      await nav(page, 'Home'); await sleep(800)
      await page.evaluate(() => setTimeout(() => { throw new Error('WEB-1c render sweep: a made-up error') }, 0))
      await sleep(1200)
      await shoot(page, engine, 'error-line', { views: ['320', '360', '390', 'land844'], keyboard: false })
      const send = page.getByTestId('report-line').getByRole('button', { name: /Send a report|See what was sent/ })
      if (await send.count()) { await page.setViewportSize({ width: 390, height: 844 }); await send.click(); await sleep(800); await shoot(page, engine, 'error-dialog', { views: ['320', '360', '390', 'land844'] })
        await page.getByRole('button', { name: /Don.t send|Close/ }).first().click().catch(() => {}) }
      await page.getByTestId('report-line').getByRole('button', { name: 'Dismiss' }).click().catch(() => {})
    })
    await step('other-tab', async (skip) => {
      if (skip) return
      const p2 = await ctx.newPage()
      await p2.goto(APP)
      await p2.getByTestId('other-tab').waitFor({ timeout: 60000 })
      await shoot(p2, engine, 'other-tab', { views: ['320', '360', '390', 'land844', '768'] })
      await p2.close()
      await sleep(1500)
    })
    await step('installed', async (skip) => {
      if (skip || engine !== 'chromium') return
      const s = await ctx.newCDPSession(page)
      await s.send('Emulation.setEmulatedMedia', { features: [{ name: 'display-mode', value: 'standalone' }] })
      out.standalone = await page.evaluate(() => matchMedia('(display-mode: standalone)').matches)
      await nav(page, 'Home'); await sleep(1000)
      await shoot(page, engine, 'installed-home', { views: ['360', '390', 'land844'], keyboard: false })
      await s.send('Emulation.setEmulatedMedia', { features: [] })
    })
    await step('offline', async (skip) => {
      if (skip) return
      out['swControlled-' + engine] = await page.evaluate(() => !!navigator.serviceWorker?.controller)
      await ctx.setOffline(true)
      await page.reload().catch((e) => out.errors.push({ engine, step: 'offline reload', error: String(e).slice(0, 200) }))
      await sleep(8000)
      await shoot(page, engine, 'offline', { views: ['360', '390', 'land844'], keyboard: false })
      await ctx.setOffline(false)
    })
    for (const pg of ['download', 'faq']) await step(pg, async (skip) => {
      if (skip) return
      const p3 = await ctx.newPage()
      await p3.goto(APP + pg + '/')
      await sleep(1000)
      await shoot(p3, engine, 'page-' + pg)
      await p3.close()
    })
    await closed(ctx)
  } finally {
    await closed(browser)
  }
}
server.kill()
finish(0)
// WEB-1c C6: the results written, then exit: a WebKit context's handles kept node alive after its last line (the gate waited 59 min)
function finish(code) {
fs.mkdirSync(outDir, { recursive: true })
fs.writeFileSync(path.join(outDir, 'render.json'), JSON.stringify(out, null, 1))
// a table: state x view x engine, the counts
const lines = ['| state | view | engine | overflowX | overlaps | cut | squeezed | offscreen | small | underBar | kbHidden | kbText<16 | ellipsis |', '|---|---|---|---|---|---|---|---|---|---|---|---|---|']
for (const s of out.shots) lines.push('| ' + [s.state, s.view, s.engine, s.pageOverflowX + '/' + s.contentOverflowX, s.counts.overlaps, s.counts.cut, s.counts.squeezed, s.counts.offscreen, s.counts.small, s.counts.underBar, s.counts.kbHidden, s.counts.kbSmallText, s.counts.ellipsis].join(' | ') + ' |')
fs.writeFileSync(path.join(outDir, 'render.md'), lines.join('\n') + '\n')
console.log(JSON.stringify({ shots: out.shots.length, errors: out.errors.length, pageErrors: out.pageErrors.length }))
process.exit(code)
}
