// WEB-1c C3 (WEB.md V7): the reversed name, pinned. On the website at phone width (360 and 320 px), Settings → Accounts, a name typed
// as phone keyboards type it: insertText one letter at a time at the caret (Gboard without suggestions, iOS), and in Chromium a
// composition growing letter by letter, then committed (Gboard's default). Reads back the box (its value, width, text size) and the
// username check under it once Save is tapped, in Chromium and WebKit. Exit 0 when every case reads the name as typed, the box is the page's width less
// its margins, its text 16 px or more, and the check line sits under the box; else 1. The check's requests to Chess.com and Lichess
// (WebKit's composition is not tested: Playwright has no input-method API for WebKit; iOS keyboards insert Latin letters at the caret,
// which the insertText case is.) A third case, 768 px, is a tablet on the website's desktop layout. The check's requests
// are answered here in Chromium (404: no such player) and refused in WebKit (a proxy that is not there), so nothing leaves the machine. B3 measured the reversal before (tools/web1c/b3_name.mjs).
//   node tools/web1c/name_check.mjs --root <site> [--out <file.json>] [--engines chromium,webkit]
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
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const NAME = 'player_a'
const out = { when: new Date().toISOString(), name: NAME, cases: [], errors: [] }
const servers = []
// a fresh port per context: WebKit keeps a site's storage by origin across profiles (measured 2026-12-13)
async function serve() {
  const port = 20000 + Math.floor(Math.random() * 20000)
  servers.push(spawn(process.execPath, [path.join(repo, 'desktop', 'web', 'serve.mjs'), root, '--port', String(port), '--isolate'], { stdio: 'ignore' }))
  await sleep(700)
  return port
}
for (const engine of opt('--engines', 'chromium,webkit').split(',')) {
  // 360 and 320: phones; 768: a tablet on the website's desktop layout (where B3's squeezed box also was: the checker's round 1)
  for (const [vw, vh] of [[360, 780], [320, 568], [768, 1024]]) {
    for (const how of ['insertText', 'composition']) {
      if (how === 'composition' && engine !== 'chromium') continue
      const port = await serve()
      // WebKit's throwaway profiles refuse the site's storage (OPFS), so a persistent profile in a temporary folder
      const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'zz-name-'))
      // WebKit does not route a worker's requests through Playwright (measured 2026-12-13: the check reached Chess.com), so there every
      // request off this machine goes to a proxy that is not there and fails: the check answers that it could not check
      const proxy = engine === 'webkit' ? { proxy: { server: 'http://127.0.0.1:9', bypass: 'localhost,127.0.0.1' } } : {}
      const ctx = await pw[engine].launchPersistentContext(dir, { headless: true, viewport: { width: vw, height: vh }, hasTouch: true, isMobile: engine === 'chromium', ...proxy })
      try {
        await ctx.addInitScript(() => localStorage.setItem('zugzwang-welcome', 'skipped'))
        await ctx.route((u) => !u.href.startsWith('http://localhost:' + port) && !/chess\.com|lichess\.org/.test(u.href), (r) => r.abort())
        await ctx.route(/chess\.com|lichess\.org/, (r) => r.fulfill({ status: 404, contentType: 'application/json', body: '{"code":0,"message":"User not found"}' }))
        const page = ctx.pages()[0] || (await ctx.newPage())
        await page.goto('http://localhost:' + port + '/')
        const tabs = page.getByTestId('phone-tabs')
        const sidebar = page.getByRole('navigation', { name: 'Sidebar' })
        await tabs.or(sidebar).first().waitFor({ timeout: 180000 })
        if (await tabs.isVisible()) {
          await tabs.getByRole('button', { name: 'Settings' }).click()
          await page.getByTestId('settings-row-accounts').click()
        } else await sidebar.getByRole('button', { name: /^Settings/ }).first().click()
        const box = page.locator('section[aria-labelledby="s-accounts"] input').first()
        await box.waitFor({ timeout: 60000 })
        await box.click()
        if (how === 'insertText') {
          for (const ch of NAME) { await page.keyboard.insertText(ch); await sleep(60) }
        } else {
          const cdp = await ctx.newCDPSession(page)
          for (let k = 1; k <= NAME.length; k++) { await cdp.send('Input.imeSetComposition', { text: NAME.slice(0, k), selectionStart: k, selectionEnd: k }); await sleep(60) }
          await cdp.send('Input.insertText', { text: NAME }); await sleep(60)
        }
        await sleep(300)
        const typed = await box.inputValue()
        // the check answers after the save, never before it (UI-BUILD-3 G, ruling 5): tap Save as a person does
        await page.locator('section[aria-labelledby="s-accounts"]').getByRole('button', { name: /^Save/ }).first().click()
        const state = page.locator('section[aria-labelledby="s-accounts"] .acct').first().locator('.state')
        const settled = async () => { const t = ((await state.textContent()) || '').trim(); return t && !/^Checking/.test(t) }
        for (let i = 0; i < 120 && !(await settled()); i++) await sleep(250)
        await sleep(500)
        const value = await box.inputValue()
        const geo = await box.evaluate((e) => { const r = e.getBoundingClientRect(); return { left: r.left, right: r.right, bottom: r.bottom, width: r.width, fontPx: parseFloat(getComputedStyle(e).fontSize), vw: document.documentElement.clientWidth } })
        const check = ((await state.textContent().catch(() => '')) || '').trim()
        const checkTop = await state.evaluate((e) => e.getBoundingClientRect().top).catch(() => null)
        const wide = vw <= 600 ? geo.width >= geo.vw - 48 : geo.width >= 200
        const ok = typed === NAME && value === NAME && wide && geo.fontPx >= 16 && check.length > 0 && !/^Checking/.test(check) && checkTop !== null && checkTop >= geo.bottom - 1
        out.cases.push({ engine, viewport: [vw, vh], how, typed, value, box: { width: Math.round(geo.width), fontPx: geo.fontPx }, check, checkUnderBox: checkTop !== null && checkTop >= geo.bottom - 1, ok })
      } catch (e) {
        out.errors.push({ engine, viewport: [vw, vh], how, error: String(e).slice(0, 300) })
      } finally {
        await ctx.close()
        fs.rmSync(dir, { recursive: true, force: true })
      }
    }
  }
}
for (const s of servers) s.kill()
if (opt('--out')) { fs.mkdirSync(path.dirname(path.resolve(opt('--out'))), { recursive: true }); fs.writeFileSync(path.resolve(opt('--out')), JSON.stringify(out, null, 1)) }
const bad = out.cases.filter((c) => !c.ok)
for (const c of out.cases) console.log([c.ok ? 'ok  ' : 'FAIL', c.engine, c.viewport[0], c.how, JSON.stringify(c.value), 'box ' + c.box.width + ' px, ' + c.box.fontPx + ' px text', 'check: ' + c.check.slice(0, 50)].join('  '))
for (const e of out.errors) console.log('ERROR ' + JSON.stringify(e))
console.log(`name: ${out.cases.length - bad.length} of ${out.cases.length} cases read the name as typed${out.errors.length ? `, ${out.errors.length} errors` : ''}`)
process.exit(bad.length || out.errors.length || !out.cases.length ? 1 : 0)
