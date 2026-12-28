// DESIGN-1 C3 (DS-C): Home's last row clear of the notice column at 1440 x 940 (REPORTS-1's gap 1). Chromium, headless, the website
// build over WEB-1c's made-up library: Home scrolled to its end, with a notice in the column (a line as tall as REPORTS-1's quiet line,
// 40 px, put into .notice-stack, the column every notice uses), then without. Measures the last text box in the content against
// the notice's box: the gap in px (negative = covered).
//   node tools/design1/home_notice.mjs --root <site> --out <file.json> [--height 940]   (a smaller height makes Home scroll: the case
//   the clearance is for, with a library short enough to fit at 940)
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
const H = Number(opt('--height', '940'))
const outFile = path.resolve(opt('--out', path.join(repo, 'review', 'scratch', 'design1', 'b2', 'home_notice.json')))
const lib = path.join(repo, 'review', 'scratch', 'web1c', 'libraries', 'library.db')
const port = 20000 + Math.floor(Math.random() * 20000)
const APP = 'http://localhost:' + port + '/'
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const server = spawn(process.execPath, [path.join(repo, 'desktop', 'web', 'serve.mjs'), root, '--port', String(port), '--isolate'], { stdio: 'ignore' })
const watchdog = setTimeout(() => { server.kill(); process.exit(3) }, 600000)
const out = { when: new Date().toISOString(), root, size: [1440, H], loadavg: os.loadavg(), runs: [] }
await sleep(1500)
const browser = await pw.chromium.launch({ headless: true })
try {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: H }, deviceScaleFactor: 1 })
  await ctx.route((u) => !u.href.startsWith(APP), (r) => r.abort())
  await ctx.addInitScript(() => localStorage.setItem('zugzwang-welcome', 'skipped'))
  const page = await ctx.newPage()
  await page.goto(APP)
  await page.locator('nav[aria-label="Sidebar"]').waitFor({ timeout: 180000 })
  const items = page.locator('nav[aria-label="Sidebar"] button.item:not(.game)')
  const names = await items.evaluateAll((bs) => bs.map((b) => (b.getAttribute('aria-label') || [...b.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join('') || '').trim()))
  await items.nth(names.indexOf('Settings')).click()
  await page.getByTestId('settings-library').waitFor({ timeout: 120000 })
  await page.getByLabel('Library file to import').setInputFiles(lib)
  await page.getByTestId('settings-library').locator('p.note[role=status]').waitFor({ timeout: 120000 })
  await sleep(1500)
  await items.nth(names.indexOf('Home')).click()
  await sleep(3000)
  for (const withNotice of [true, false]) {
    const r = await page.evaluate(async (withNotice) => {
      const stack = document.querySelector('.notice-stack')
      let note = null
      document.querySelectorAll('[data-d1-note]').forEach((e) => e.remove())
      if (withNotice && stack) {
        note = document.createElement('div')
        note.setAttribute('data-d1-note', '')
        note.className = 'banner'
        note.style.cssText = 'height:40px;width:560px;box-sizing:border-box;background:#1c1d21;border:1px solid #2a2b30;border-radius:8px'
        stack.append(note)
      }
      await new Promise((res) => setTimeout(res, 600))
      // the scroller: the element under main.content that scrolls
      const main = document.querySelector('main.content')
      const sc = [main, ...main.querySelectorAll('*')].find((e) => e.scrollHeight > e.clientHeight + 1 && /auto|scroll/.test(getComputedStyle(e).overflowY))
      if (sc) sc.scrollTop = sc.scrollHeight
      await new Promise((res) => setTimeout(res, 400))
      // the last text box in the content, by its bottom
      const walker = document.createTreeWalker(main, NodeFilter.SHOW_TEXT)
      let last = null, n
      while ((n = walker.nextNode())) {
        if (!n.textContent.trim()) continue
        const rg = document.createRange(); rg.selectNodeContents(n)
        const b = rg.getBoundingClientRect()
        if (!b.height || b.bottom > innerHeight + 1) continue
        const cl = sc ? sc.getBoundingClientRect() : null
        if (cl && (b.bottom > cl.bottom + 1 || b.top < cl.top - 1)) continue
        if (!last || b.bottom > last.b.bottom) last = { b, t: n.textContent.trim().slice(0, 40) }
      }
      const nb = note?.getBoundingClientRect() ?? null
      const clearance = getComputedStyle(document.documentElement).getPropertyValue('--notice-clearance')
      return { withNotice, scroller: sc ? sc.className : null, clearance, lastText: last?.t, lastBottom: last ? Math.round(last.b.bottom) : null,
        noticeTop: nb ? Math.round(nb.top) : null, noticeLR: nb ? [Math.round(nb.left), Math.round(nb.right)] : null,
        gap: nb && last ? Math.round(nb.top - last.b.bottom) : null }
    }, withNotice)
    out.runs.push(r)
  }
} finally {
  await browser.close().catch(() => {})
  server.kill()
  clearTimeout(watchdog)
}
fs.mkdirSync(path.dirname(outFile), { recursive: true })
fs.writeFileSync(outFile, JSON.stringify(out, null, 1))
console.log(JSON.stringify(out.runs))
process.exit(0)
