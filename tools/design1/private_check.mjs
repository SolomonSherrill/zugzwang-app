// DESIGN-1 C5 (DS-G 2): the website in a private window. WebKit's default (ephemeral) context gives a page no private file system,
// as Safari's private browsing does: the site must start with the library in memory, say so in one line, import a library, offer
// Download my library (a file comes down, an SQLite file) and keep nothing after a reload. Chromium's context, whose storage
// works, is the control (no such line). Headless; the made-up library of WEB-1c; with --root nothing outside the local server is
// reached, with --url only that deployed preview (never the production site).
//   node tools/design1/private_check.mjs --root <site> --out <file.json>
//   node tools/design1/private_check.mjs --url <a preview's address> --out <file.json>   (a deployed preview instead of a local server)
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
const outFile = path.resolve(opt('--out', path.join(repo, 'review', 'scratch', 'design1', 'c5', 'private_check.json')))
const lib = path.join(repo, 'review', 'scratch', 'web1c', 'libraries', 'library.db')
const port = 20000 + Math.floor(Math.random() * 20000)
const URL_ = opt('--url', null)
const APP = URL_ ? (URL_.endsWith('/') ? URL_ : URL_ + '/') : 'http://localhost:' + port + '/'
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const server = URL_ ? { kill() {} } : spawn(process.execPath, [path.join(repo, 'desktop', 'web', 'serve.mjs'), root, '--port', String(port), '--isolate'], { stdio: 'ignore' })
const watchdog = setTimeout(() => { server.kill(); process.exit(3) }, 900000)
const out = { when: new Date().toISOString(), root: URL_ ? null : root, url: URL_, runs: [] }
await sleep(1500)
for (const engine of ['webkit', 'chromium']) {
  const r = { engine, steps: {} }
  const browser = await pw[engine].launch({ headless: true, ...(engine === 'webkit' && !URL_ ? { proxy: { server: 'http://127.0.0.1:9', bypass: 'localhost,127.0.0.1' } } : {}) })
  try {
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, acceptDownloads: true })
    await ctx.route((u) => !u.href.startsWith(APP), (x) => x.abort())
    await ctx.addInitScript(() => { try { localStorage.setItem('zugzwang-welcome', 'skipped') } catch {} })
    const page = await ctx.newPage()
    const ready = new Promise((res) => page.on('console', () => {}) && res())
    await ready
    await page.goto(APP)
    await page.locator('nav[aria-label="Sidebar"]').waitFor({ timeout: 240000 })
    await sleep(2000)
    r.steps.opfs = await page.evaluate(async () => { try { await navigator.storage.getDirectory(); return 'given' } catch (e) { return 'refused: ' + e.name } })
    // the line comes with the core's start (web_ready), which in WebKit is some seconds after the shell
    if (engine === 'webkit') await page.getByTestId('web-memory').waitFor({ timeout: 90000 }).catch(() => {})
    r.steps.line = await page.getByTestId('web-memory').isVisible().catch(() => false)
    r.steps.lineText = r.steps.line ? (await page.getByTestId('web-memory').innerText()).replace(/\s+/g, ' ') : null
    // the library: Settings → Import
    const items = page.locator('nav[aria-label="Sidebar"] button.item:not(.game)')
    const names = await items.evaluateAll((bs) => bs.map((b) => (b.getAttribute('aria-label') || [...b.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join('') || '').trim()))
    await items.nth(names.indexOf('Settings')).click()
    await page.getByTestId('settings-library').waitFor({ timeout: 120000 })
    r.steps.settingsNote = await page.getByTestId('library-kept').innerText().catch(() => null)
    await page.getByLabel('Library file to import').setInputFiles(lib)
    await page.getByTestId('settings-library').locator('p.note[role=status]').waitFor({ timeout: 180000 })
    r.steps.importNote = await page.getByTestId('settings-library').locator('p.note[role=status]').innerText()
    // Download my library (the notice's button in a private window, else Settings')
    const dlBtn = r.steps.line ? page.getByTestId('web-memory').getByRole('button', { name: 'Download my library' }) : page.getByTestId('settings-library').getByRole('button', { name: 'Download my library' })
    const [dl] = await Promise.all([page.waitForEvent('download', { timeout: 120000 }), dlBtn.click()])
    const p = path.join(os.tmpdir(), 'd1-private-' + engine + '.db')
    await dl.saveAs(p)
    const head = fs.readFileSync(p).subarray(0, 16).toString('latin1')
    r.steps.download = { name: dl.suggestedFilename(), bytes: fs.statSync(p).size, sqlite: head.startsWith('SQLite format 3') }
    fs.rmSync(p, { force: true })
    // games in, then a reload: kept or not
    await items.nth(names.indexOf('Games')).click()
    await page.locator('[data-game-id]').first().waitFor({ timeout: 60000 }).catch(() => {})
    await sleep(1000)
    r.steps.gamesRows = await page.locator('[data-game-id]').count()
    r.steps.gamesError = await page.getByText('Your games could not be loaded').isVisible().catch(() => false)
    await page.reload()
    await page.locator('nav[aria-label="Sidebar"]').waitFor({ timeout: 240000 })
    await sleep(2500)
    await page.locator('nav[aria-label="Sidebar"] button.item:not(.game)').nth(names.indexOf('Games')).click()
    await page.locator('[data-game-id]').first().waitFor({ timeout: 15000 }).catch(() => {})
    await sleep(1000)
    r.steps.gamesRowsAfterReload = await page.locator('[data-game-id]').count()
    r.steps.pageErrors = []
  } catch (e) {
    r.error = String(e).slice(0, 400)
  } finally {
    await browser.close().catch(() => {})
  }
  out.runs.push(r)
  console.error(JSON.stringify(r))
}
server.kill()
clearTimeout(watchdog)
fs.mkdirSync(path.dirname(outFile), { recursive: true })
fs.writeFileSync(outFile, JSON.stringify(out, null, 1))
console.log('wrote ' + outFile)
process.exit(0)
