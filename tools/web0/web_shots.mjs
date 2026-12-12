// WEB-0 B1: the website's build in a headless browser, against the real core worker: the sidebar's sections and the Settings
// sections read from the page, layout checks by code (WEB-0 skill §4: a box outside the viewport, overflow where nothing should
// scroll), and screenshots for the owner.
//
//   node tools/web0/web_shots.mjs --base http://127.0.0.1:8791/ --out <dir> [--playwright <playwright/index.js>]
import fs from 'node:fs'
import { fileURLToPath } from 'node:url'
import path from 'node:path'
import { createRequire } from 'node:module'
const args = process.argv.slice(2)
const opt = (k, d) => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : d }
const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..')
const require = createRequire(import.meta.url)
const pw = require(opt('--playwright', path.join(repo, 'desktop', 'node_modules', 'playwright', 'index.js')))
const base = opt('--base')
const out = opt('--out')
fs.mkdirSync(out, { recursive: true })
const result = { when: new Date().toISOString(), base, views: [] }
const b = await pw.chromium.launch({ headless: true })
for (const vp of [{ name: 'desktop', width: 1440, height: 900 }, { name: 'phone', width: 390, height: 844, isMobile: true, hasTouch: true }]) {
  const ctx = await b.newContext({ viewport: { width: vp.width, height: vp.height }, isMobile: !!vp.isMobile, hasTouch: !!vp.hasTouch })
  const page = await ctx.newPage()
  const errors = []
  page.on('pageerror', (e) => errors.push(String(e).slice(0, 300)))
  const t0 = Date.now()
  await page.goto(base)
  await page.waitForSelector('nav[aria-label="Sidebar"]', { timeout: 60000 })
  // the core is ready when Home has been answered: its loading skeleton (data-testid="skeleton") is gone (60 s at most)
  const settled = await page.waitForFunction(() => !document.querySelector('[data-testid="skeleton"]'), null, { timeout: 60000 })
    .then(() => true, () => false)
  await page.waitForTimeout(500)
  const nav = await page.$$eval('nav[aria-label="Sidebar"] button.item', (bs) => bs.map((x) => (x.getAttribute('aria-label') || x.textContent || '').trim()))
  const layoutOf = () => {
    const W = window.innerWidth
    const outside = []
    for (const el of document.querySelectorAll('nav[aria-label="Sidebar"] *, main *, header *')) {
      const r = el.getBoundingClientRect()
      if (r.width && (r.right > W + 1 || r.left < -1)) outside.push(el.tagName + '.' + el.className + ' ' + Math.round(r.left) + '..' + Math.round(r.right))
    }
    return { docScrollWidth: document.documentElement.scrollWidth, innerWidth: W, horizontalOverflow: document.documentElement.scrollWidth > W,
      outside: outside.slice(0, 15), outsideCount: outside.length,
      h1: [...document.querySelectorAll('h1')].filter((h) => h.getClientRects().length).map((h) => h.textContent.trim()),
      buttons: [...document.querySelectorAll('main button, header button')].filter((x) => x.getClientRects().length).map((x) => x.textContent.trim()).filter(Boolean).slice(0, 12) }
  }
  // a fresh profile opens on the first-run welcome: shot as it is, then skipped, then Home itself
  const welcome = await page.evaluate(layoutOf)
  await page.screenshot({ path: path.join(out, 'web_welcome_' + vp.name + '.png') })
  const skip = page.locator('button:has-text("Skip")')
  if (await skip.count()) await skip.first().click()
  await page.waitForFunction(() => !document.querySelector('[data-testid="skeleton"]'), null, { timeout: 60000 }).catch(() => {})
  await page.waitForTimeout(800)
  const layout = await page.evaluate(layoutOf)
  await page.screenshot({ path: path.join(out, 'web_home_' + vp.name + '.png') })
  // Settings
  await page.click('nav[aria-label="Sidebar"] button.item:has-text("Settings"), nav[aria-label="Sidebar"] button[aria-label="Settings"]')
  await page.waitForTimeout(1500)
  const settings = await page.$$eval('.settings section h2', (hs) => hs.map((h) => h.textContent.trim()))
  await page.screenshot({ path: path.join(out, 'web_settings_' + vp.name + '.png'), fullPage: false })
  result.views.push({ viewport: vp, seconds: (Date.now() - t0) / 1000, homeSettled: settled, nav, settings, welcome, layout, errors })
  await ctx.close()
}
await b.close()
fs.writeFileSync(path.join(out, 'web_shots.json'), JSON.stringify(result, null, 1))
console.log(JSON.stringify(result.views.map((v) => ({ vp: v.viewport.name, nav: v.nav, settings: v.settings, settled: v.homeSettled, overflow: v.layout.horizontalOverflow, outside: v.layout.outsideCount, welcomeOutside: v.welcome.outsideCount, homeH1: v.layout.h1, homeButtons: v.layout.buttons, errors: v.errors }))))
