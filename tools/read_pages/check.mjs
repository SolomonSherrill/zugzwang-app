#!/usr/bin/env node
// DESIGN-1b C: a read page works before he gets it. Each page tools/read_pages/build.py built is opened from its file in headless Chromium and
// WebKit; a yes and a no are clicked on two items, a note typed, "Copy my answers" pressed; then the page is reloaded and copied again. A page
// passes when each answer changed the copied text, the note is in it, the text after the reload is the same, and the page raised no error; and
// when it still answers and copies in a browser that refuses to keep anything (localStorage throwing).
//   node tools/read_pages/check.mjs OUT       (OUT: build.py's folder)      exit 1 on any failure
//   node tools/read_pages/check.mjs --page FILE.html --yes SEL --no SEL [--note SEL]      one finished page, before it is handed over
import { createRequire } from 'node:module'
import { readFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'

const repo = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..')
const pw = createRequire(import.meta.url)(join(repo, 'desktop', 'node_modules', 'playwright', 'index.js'))
const args = process.argv.slice(2)
const opt = (k) => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : null }
const NOTE = 'a note, typed by the check'
let pages, bad = []
if (opt('--page')) {
  pages = [{ generator: opt('--page'), file: resolve(opt('--page')), yes: opt('--yes'), no: opt('--no'), note: opt('--note') }]
} else {
  const j = JSON.parse(readFileSync(join(args[0], 'pages.json'), 'utf8'))
  pages = j.pages.map((p) => ({ ...p, file: resolve(args[0], p.page) }))
  bad = j.bad.map((b) => 'build ' + b)
}

/** click a control as he would: itself, or its label when the control is drawn by the label */
async function press(page, sel, nth) {
  const all = page.locator(sel)
  const n = await all.count()
  if (!n) throw new Error('no control ' + sel)
  const el = all.nth(Math.min(nth, n - 1))
  if (await el.isVisible()) return el.click({ timeout: 10000 })
  await el.locator('xpath=ancestor::label[1]').click({ timeout: 10000 })
}

async function answer(page, p, errs) {
  const copy = async () => {
    await page.evaluate(() => { window.__copied = null })
    await page.locator('#copy').click({ timeout: 10000 })
    await page.waitForFunction(() => window.__copied !== null, null, { timeout: 10000 }).catch(() => { throw new Error('"Copy my answers" copied nothing' + (errs.length ? '; ' + errs[0] : '')) })
    return page.evaluate(() => window.__copied)
  }
  const none = await copy()
  await press(page, p.yes, 0)
  const yes = await copy()
  if (yes === none) throw new Error('the yes is not in the copied text')
  await press(page, p.no, 1)
  const no = await copy()
  if (no === yes) throw new Error('the no is not in the copied text')
  let last = no
  if (p.note) {
    const note = page.locator(p.note).first()
    await note.click({ timeout: 10000 })
    await note.pressSequentially(NOTE)
    last = await copy()
    if (!last.includes(NOTE)) throw new Error('the note is not in the copied text')
  }
  return { last, copy }
}

/** what the page puts on the clipboard, by either way, kept on the window; nothing reaches the machine's clipboard */
const CAPTURE = () => {
  window.__copied = null
  const put = (t) => { window.__copied = t }
  try { Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: async (t) => put(String(t)) } }) } catch { /* the copy event below */ }
  document.execCommand = (c) => {
    if (c !== 'copy') return false
    const a = document.activeElement
    put(a && typeof a.value === 'string' ? a.value.slice(a.selectionStart ?? 0, a.selectionEnd ?? undefined) : String(getSelection()))
    return true
  }
}
const REFUSE = () => { Object.defineProperty(window, 'localStorage', { configurable: true, get() { throw new DOMException('refused', 'SecurityError') } }) }

let runs = 0
for (const engine of ['chromium', 'webkit']) {
  const browser = await pw[engine].launch({ headless: true })
  await Promise.all([0, 1, 2, 3].map(async (lane) => {
    for (let i = lane; i < pages.length; i += 4) {
      const p = pages[i]
      for (const keeps of [true, false]) {
        const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } })
        await ctx.route((u) => !u.href.startsWith('file:') && !u.href.startsWith('data:') && !u.href.startsWith('about:'), (r) => r.abort())
        await ctx.addInitScript(CAPTURE)
        if (!keeps) await ctx.addInitScript(REFUSE)
        const page = await ctx.newPage()
        const errs = []
        page.on('pageerror', (e) => errs.push(String(e)))
        try {
          await page.goto(pathToFileURL(p.file).href)
          const { last, copy } = await answer(page, p, errs)
          if (keeps) {
            await page.reload()
            const again = await copy()
            if (again !== last) throw new Error('after a reload the answers are not the same')
          }
          if (errs.length) throw new Error('page error: ' + errs[0])
          runs++
        } catch (e) {
          bad.push(`${engine}${keeps ? '' : ', storage refused'} ${p.generator}: ${String(e.message ?? e).split('\n')[0]}${errs.length ? ' (page error: ' + errs[0] + ')' : ''}`)
        }
        await ctx.close()
      }
    }
  }))
  await browser.close()
}
for (const b of bad) console.log('✗ ' + b)
console.log(`${pages.length} read pages, ${runs} runs passed (Chromium and WebKit, storage kept and refused), ${bad.length} failed`)
process.exit(bad.length ? 1 : 0)
