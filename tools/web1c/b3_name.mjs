// WEB-1c B3 (WEB.md V3): the reversed name. Settings → Accounts at phone width and at 1440, typing a name as phone keyboards do:
// (1) insertText one letter at a time at the caret (Playwright's keyboard.insertText; Gboard without suggestions, iOS),
// (2) a composition growing letter by letter then committed (CDP Input.imeSetComposition + insertText; Gboard's default), Chromium
// only, (3) key presses (a computer), and (4) at phone width in Chromium, (1) with the box given one full-width column by an injected
// style (the control: only the box's width differs). Reads back the box's value, its caret and the check line. The username check's requests
// to Chess.com and Lichess are answered here (404: no such player), so nothing leaves the machine.
//   node tools/web1c/b3_name.mjs --root <site> --out <file.json> [--engines chromium,webkit]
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
const port = Number(opt('--port', '8851'))
const server = spawn(process.execPath, [path.join(repo, 'desktop', 'web', 'serve.mjs'), path.resolve(opt('--root')), '--port', String(port), '--isolate'], { stdio: 'ignore' })
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
await sleep(800)
const NAME = 'player_a'
const out = { when: new Date().toISOString(), name: NAME, serverPid: server.pid, cases: [], requests: [] }
for (const engine of opt('--engines', 'chromium,webkit').split(',')) {
  const browser = await pw[engine].launch({ headless: true })
  for (const [vw, vh] of [[360, 780], [1440, 900]]) {
    for (const how of ['insertText', 'insertTextWide', 'composition', 'keys']) {
      if (how === 'insertTextWide' && (engine !== 'chromium' || vw > 600)) continue
      if (how === 'composition' && engine !== 'chromium') continue
      const ctx = await browser.newContext({ viewport: { width: vw, height: vh }, hasTouch: vw < 600, isMobile: vw < 600 })
      await ctx.addInitScript(() => localStorage.setItem('zugzwang-welcome', 'skipped'))
      // nothing else leaves this machine: the site's own API is production's (the rules fetch at start)
      await ctx.route((u) => !/^http:\/\/localhost:/.test(u.href) && !/chess\.com|lichess\.org/.test(u.href), (r) => r.abort())
      await ctx.route(/chess\.com|lichess\.org/, (r) => { out.requests.push(r.request().url().replace(/[?#].*$/, '')); return r.fulfill({ status: 404, contentType: 'application/json', body: '{"code":0,"message":"User not found"}' }) })
      const page = await ctx.newPage()
      await page.goto('http://localhost:' + port + '/')
      await page.waitForTimeout(1500)
      const tabs = page.getByTestId('phone-tabs')
      await tabs.or(page.getByRole('navigation', { name: 'Sidebar' })).first().waitFor({ timeout: 180000 })
      if (await tabs.isVisible()) await tabs.getByRole('button', { name: 'Settings' }).click()
      else await page.getByRole('navigation', { name: 'Sidebar' }).getByRole('button', { name: /^Settings/ }).first().click()
      const box = page.locator('section[aria-labelledby="s-accounts"] input').first()
      await box.waitFor({ timeout: 60000 })
      // the control: the same box given room (one column), nothing else changed
      if (how === 'insertTextWide') await page.addStyleTag({ content: '.acct { grid-template-columns: minmax(0, 1fr) !important; }' })
      const geo = await box.evaluate((e) => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e); return { width: r.width, contentWidth: e.clientWidth - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight), fontPx: parseFloat(s.fontSize) } })
      await box.tap?.().catch(() => box.click())
      await box.click()
      const trace = []
      if (how === 'insertText' || how === 'insertTextWide') {
        for (const ch of NAME) { await page.keyboard.insertText(ch); await sleep(60); trace.push(await box.evaluate((e) => e.value + '|' + e.selectionStart)) }
      } else if (how === 'composition') {
        const cdp = await ctx.newCDPSession(page)
        for (let k = 1; k <= NAME.length; k++) { await cdp.send('Input.imeSetComposition', { text: NAME.slice(0, k), selectionStart: k, selectionEnd: k }); await sleep(60); trace.push(await box.evaluate((e) => e.value + '|' + e.selectionStart)) }
        await cdp.send('Input.insertText', { text: NAME }); await sleep(60); trace.push(await box.evaluate((e) => e.value + '|' + e.selectionStart))
      } else {
        for (const ch of NAME) { await page.keyboard.press(ch === '_' ? 'Shift+Minus' : ch); await sleep(60); trace.push(await box.evaluate((e) => e.value + '|' + e.selectionStart)) }
      }
      await sleep(4000)
      const value = await box.inputValue()
      const check = ((await page.locator('section[aria-labelledby="s-accounts"] .acct').first().locator('.state').textContent().catch(() => '')) || '').trim()
      out.cases.push({ engine, viewport: [vw, vh], how, box: geo, value, reversed: value === [...NAME].reverse().join(''), check, trace })
      await ctx.close()
    }
  }
  await browser.close()
}
server.kill()
fs.mkdirSync(path.dirname(opt('--out')), { recursive: true })
fs.writeFileSync(opt('--out'), JSON.stringify(out, null, 1))
console.log(JSON.stringify(out.cases.map((c) => [c.engine, c.viewport[0], c.how, Math.round(c.box.width), Math.round(c.box.contentWidth), c.value, c.check.slice(0, 60)])))
