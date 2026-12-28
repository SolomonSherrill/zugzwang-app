// DESIGN-1 D: the website's idea recording (hold-fill: the phone Review's ‹ › hold, filled as the half second runs). Chromium,
// headless, 390 x 844 with touch, the made-up library of WEB-1c (on in every build since DESIGN-1b). Writes <out>/hold-fill.webm.
//   node tools/design1/record_ideas_web.mjs --root <site> --out <dir>
import { spawn } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import fs from 'node:fs'
import path from 'node:path'
import { createRequire } from 'node:module'
const args = process.argv.slice(2)
const opt = (k, d) => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : d }
const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..')
const pw = createRequire(import.meta.url)(path.join(repo, 'desktop', 'node_modules', 'playwright', 'index.js'))
const root = path.resolve(opt('--root', path.join(repo, 'desktop', 'web', 'public')))
const outDir = path.resolve(opt('--out', path.join(repo, 'review', 'scratch', 'design1', 'd')))
const lib = path.join(repo, 'review', 'scratch', 'web1c', 'libraries', 'library.db')
const port = 20000 + Math.floor(Math.random() * 20000)
const APP = 'http://localhost:' + port + '/'
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const server = spawn(process.execPath, [path.join(repo, 'desktop', 'web', 'serve.mjs'), root, '--port', String(port), '--isolate'], { stdio: 'ignore' })
const watchdog = setTimeout(() => { server.kill(); process.exit(3) }, 600000)
fs.mkdirSync(outDir, { recursive: true })
await sleep(1500)
const browser = await pw.chromium.launch({ headless: true })
let ok = false
const probes = []
try {
  // the library first, in a context of its own (not recorded): the storage is kept for the recorded one in the same profile? No:
  // contexts do not share storage, so the import is recorded too, then cut by starting the recording's clock at the review
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true, deviceScaleFactor: 2, recordVideo: { dir: outDir, size: { width: 390, height: 844 } } })
  await ctx.route((u) => !u.href.startsWith(APP), (r) => r.abort())
  await ctx.addInitScript(() => { localStorage.setItem('zugzwang-welcome', 'skipped') })
  const page = await ctx.newPage()
  await page.goto(APP)
  await page.getByTestId('phone-tabs').waitFor({ timeout: 180000 })
  await page.getByTestId('phone-tabs').getByRole('button', { name: 'Settings' }).click()
  await page.getByTestId('settings-library').waitFor({ timeout: 120000 }).catch(async () => { await page.getByRole('button', { name: /Your library|Library/ }).first().click(); await page.getByTestId('settings-library').waitFor({ timeout: 60000 }) })
  await page.getByLabel('Library file to import').setInputFiles(lib)
  await page.getByTestId('settings-library').locator('p.note[role=status]').waitFor({ timeout: 120000 })
  await page.getByTestId('phone-tabs').getByRole('button', { name: 'Games' }).click()
  await page.locator('[data-game-id]').first().click({ timeout: 60000 })
  await sleep(2500)
  if (await page.getByTestId('phone-start-review').isVisible().catch(() => false)) { await page.getByTestId('phone-start-review').click(); await sleep(1500) }
  const next = page.getByRole('button', { name: 'Next move (hold for the end)' })
  const prev = page.getByRole('button', { name: 'Previous move (hold for the start)' })
  await next.click(); await sleep(700); await next.click(); await sleep(1000)
  for (const b of [next, prev]) {
    const bx = await b.boundingBox()
    await page.mouse.move(bx.x + bx.width / 2, bx.y + bx.height / 2)
    await page.mouse.down(); await sleep(250)
    probes.push(await b.evaluate((el) => ({ holding: el.classList.contains('holding'), after: getComputedStyle(el, '::after').transform })))
    await sleep(550); await page.mouse.up(); await sleep(1500)
  }
  const video = page.video()
  await ctx.close()
  await video.saveAs(path.join(outDir, 'hold-fill.webm')); await video.delete()
  ok = true
} finally {
  await browser.close().catch(() => {})
  server.kill()
  clearTimeout(watchdog)
}
fs.writeFileSync(path.join(outDir, 'probes-web.json'), JSON.stringify({ 'hold-fill': probes }, null, 1))
console.log(ok ? 'wrote ' + path.join(outDir, 'hold-fill.webm') : 'failed')
process.exit(0)
