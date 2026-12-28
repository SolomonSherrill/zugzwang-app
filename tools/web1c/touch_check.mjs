// WEB-1c C4 (WEB.md V8): on a touch screen the website has no command menu, no button for it, no key hints and no shortcut sheet,
// and a key a phone keyboard fires opens neither. In touch contexts (a phone 390 x 844, a phone on its side 844 x 390, a tablet
// 768 x 1024 with the sidebar) it walks Home, Games, a game's Review, Practice and an item, Puzzles and a rated puzzle, Settings, and
// counts the key hints drawn (<kbd>, and a row of them), the sidebar's search button, the Review's "Command menu" item; on each screen it presses ⌘K,
// Ctrl+K and "?" and looks for the command menu and the shortcuts sheet. A computer context (1440 x 900, a mouse) is the control:
// there the search button, the hints, the menu and the sheet must still be there. Exit 0 when every context reads as it should.
// Chromium (its touch emulation sets (hover: none) and (pointer: coarse)); WebKit when its context matches the touch query too.
// The library is made up (--library, a .db the website exports). Nothing leaves the machine.
//   node tools/web1c/touch_check.mjs --root <site> --library <file.db> [--out <file.json>] [--engines chromium,webkit]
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
const library = path.resolve(opt('--library'))
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const servers = []
async function serve() {
  const port = 20000 + Math.floor(Math.random() * 20000)
  servers.push(spawn(process.execPath, [path.join(repo, 'desktop', 'web', 'serve.mjs'), root, '--port', String(port), '--isolate'], { stdio: 'ignore' }))
  await sleep(700)
  return port
}
const CONTEXTS = [
  { name: 'phone', touch: true, size: [390, 844] },
  { name: 'phone on its side', touch: true, size: [844, 390] },
  { name: 'tablet', touch: true, size: [768, 1024] },
  { name: 'computer', touch: false, size: [1440, 900] },
]
const out = { when: new Date().toISOString(), contexts: [], errors: [] }

async function nav(page, label) {
  const tabs = page.getByTestId('phone-tabs')
  if (!(await tabs.isVisible().catch(() => false)) && (await page.getByTestId('phone-review').isVisible().catch(() => false))) {
    await page.getByTestId('phone-review').getByRole('button', { name: /^Back to/ }).first().click().catch(() => {})
    await sleep(800)
  }
  if (await tabs.isVisible().catch(() => false)) await tabs.getByRole('button', { name: label }).click()
  else await page.getByRole('navigation', { name: 'Sidebar' }).getByRole('button', { name: new RegExp('^' + label) }).first().click()
  await sleep(1200)
}
async function probe(page, screen) {
  const seen = await page.evaluate(() => {
    const shown = (e) => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' }
    return {
      kbd: [...document.querySelectorAll('kbd')].filter(shown).map((k) => k.textContent.trim()),
      search: [...document.querySelectorAll('button.search')].filter(shown).length,
      menuItem: [...document.querySelectorAll('[role="menuitem"]')].filter((e) => /Command menu/.test(e.textContent)).length,
      // a row of key hints (Games' "J K move through games ..."), counted as hints even with its keys gone
      hintRows: [...document.querySelectorAll('.hints')].filter(shown).length,
    }
  })
  const opened = []
  for (const [label, key] of [['⌘K', 'Meta+k'], ['Ctrl+K', 'Control+k'], ['?', 'Shift+Slash']]) {
    await page.locator('body').click({ position: { x: 2, y: 2 }, force: true, trial: true }).catch(() => {})
    await page.evaluate(() => (document.activeElement && document.activeElement !== document.body ? document.activeElement.blur() : null))
    await page.keyboard.press(key)
    await sleep(300)
    const menu = await page.getByRole('dialog', { name: 'Command menu' }).isVisible().catch(() => false)
    const sheet = await page.getByTestId('shortcuts-sheet').isVisible().catch(() => false)
    if (menu || sheet) opened.push(label + ' opened ' + (menu ? 'the command menu' : 'the shortcuts sheet'))
    if (menu || sheet) { await page.keyboard.press('Escape'); await sleep(300) }
    if (await page.getByRole('dialog', { name: 'Command menu' }).isVisible().catch(() => false)) { await page.keyboard.press('Meta+k'); await sleep(200) }
  }
  return { screen, ...seen, opened }
}

for (const engine of opt('--engines', 'chromium,webkit').split(',')) {
  for (const c of CONTEXTS) {
    const port = await serve()
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'zz-touch-'))
    const opts = { headless: true, viewport: { width: c.size[0], height: c.size[1] }, hasTouch: c.touch, isMobile: c.touch && engine === 'chromium' }
    if (engine === 'webkit') opts.proxy = { server: 'http://127.0.0.1:9', bypass: 'localhost,127.0.0.1' }  // a worker's requests are not routed in WebKit
    const ctx = await pw[engine].launchPersistentContext(dir, opts)
    const rec = { engine, context: c.name, size: c.size, touchQuery: null, screens: [] }
    try {
      await ctx.addInitScript(() => localStorage.setItem('zugzwang-welcome', 'skipped'))
      await ctx.route((u) => !u.href.startsWith('http://localhost:' + port), (r) => r.abort())
      const page = ctx.pages()[0] || (await ctx.newPage())
      await page.goto('http://localhost:' + port + '/')
      rec.touchQuery = await page.evaluate(() => matchMedia('(hover: none) and (pointer: coarse)').matches)
      if (c.touch && !rec.touchQuery) { rec.skipped = 'this engine does not emulate a touch screen (the touch query is false)'; out.contexts.push(rec); continue }
      await page.getByTestId('phone-tabs').or(page.getByRole('navigation', { name: 'Sidebar' })).first().waitFor({ timeout: 180000 })
      // the library: imported at a computer's width (Settings' Your library), then the context's own size
      await page.setViewportSize({ width: 1440, height: 940 }); await sleep(500)
      await nav(page, 'Settings')
      await page.getByTestId('settings-library').waitFor({ timeout: 120000 })
      await page.getByLabel('Library file to import').setInputFiles(library)
      await page.getByTestId('settings-library').locator('p.note[role=status]').waitFor({ timeout: 120000 })
      await sleep(1500)
      await page.setViewportSize({ width: c.size[0], height: c.size[1] }); await sleep(800)
      await page.evaluate(() => { const d = document.documentElement; d.style.display = 'none'; void d.offsetHeight; d.style.display = '' })
      await nav(page, 'Home'); rec.screens.push(await probe(page, 'Home'))
      await nav(page, 'Games'); rec.screens.push(await probe(page, 'Games'))
      const row = page.locator('[data-game-id]').first()
      const open = row.getByTestId('review-now')
      if (await open.count()) await open.click(); else await row.click()
      await sleep(3000)
      // the Review's own menu (···), where the app lists "Command menu"
      const more = page.getByRole('button', { name: /More|···|Menu/ }).first()
      if (await more.isVisible().catch(() => false)) { await more.click().catch(() => {}); await sleep(400) }
      rec.screens.push(await probe(page, 'Review'))
      await page.keyboard.press('Escape').catch(() => {})
      await nav(page, 'Practice'); rec.screens.push(await probe(page, 'Practice'))
      const start = page.getByTestId('coach-practice').getByRole('button').first()
      if (await start.count()) { await start.click(); await sleep(2000); rec.screens.push(await probe(page, 'a practice item')) }
      await nav(page, 'Puzzles'); rec.screens.push(await probe(page, 'Puzzles'))
      const rated = page.getByTestId('puzzle-cards').getByRole('button', { name: /^Start rated/ }).first()
      if (await rated.count()) { await rated.click(); await sleep(5000); rec.screens.push(await probe(page, 'a rated puzzle')) }
      await nav(page, 'Settings'); rec.screens.push(await probe(page, 'Settings'))
      const kbd = rec.screens.reduce((a, s) => a + s.kbd.length + s.hintRows, 0)
      const search = rec.screens.reduce((a, s) => a + s.search, 0)
      const menuItem = rec.screens.reduce((a, s) => a + s.menuItem, 0)
      const opened = rec.screens.flatMap((s) => s.opened.map((o) => s.screen + ': ' + o))
      rec.totals = { kbd, search, menuItem, opened: opened.length }
      // touch: nothing of the four; the computer: hints, the search button and the menu and sheet still there
      rec.ok = c.touch ? kbd === 0 && search === 0 && menuItem === 0 && opened.length === 0 : kbd > 0 && search > 0 && opened.length > 0
      rec.opened = opened
    } catch (e) {
      out.errors.push({ engine, context: c.name, error: String(e).slice(0, 300) })
    } finally {
      await ctx.close()
      fs.rmSync(dir, { recursive: true, force: true })
    }
    out.contexts.push(rec)
  }
}
for (const s of servers) s.kill()
if (opt('--out')) { fs.mkdirSync(path.dirname(path.resolve(opt('--out'))), { recursive: true }); fs.writeFileSync(path.resolve(opt('--out')), JSON.stringify(out, null, 1)) }
for (const r of out.contexts) {
  if (r.skipped) { console.log(['skip', r.engine, r.context, r.skipped].join('  ')); continue }
  console.log([r.ok ? 'ok  ' : 'FAIL', r.engine, r.context, r.size.join('x'), 'touch query ' + r.touchQuery, r.totals ? `key hints ${r.totals.kbd}, search buttons ${r.totals.search}, "Command menu" items ${r.totals.menuItem}, keys that opened the menu or the sheet ${r.totals.opened}` : ''].join('  '))
}
for (const e of out.errors) console.log('ERROR ' + JSON.stringify(e))
const ran = out.contexts.filter((r) => !r.skipped)
const bad = ran.filter((r) => !r.ok)
console.log(`touch: ${ran.length - bad.length} of ${ran.length} contexts as they should be${out.errors.length ? `, ${out.errors.length} errors` : ''}`)
process.exit(bad.length || out.errors.length || !ran.length ? 1 : 0)
