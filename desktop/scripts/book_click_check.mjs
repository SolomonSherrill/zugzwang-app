// LEVEL-1 D2 (FIXPLAN LV1-WINBOOK): Settings' "Download and use" in the PACKAGED app on Windows, as the owner clicks it.
// The app is started by the workflow (book-click.yml) with WebView2's remote debugging port; this script connects to the app's own
// webview over CDP (Playwright's connectOverCDP), skips the welcome, opens Settings, waits on the opening books, clicks
// "Download and use" on the Standard book's row and records what the page shows for a minute: the rows (the button's text and
// whether it is disabled), the section's sentence, the console, and screenshots into $OUT. Nothing here is the owner's: a CI runner.
import { chromium } from 'playwright'
import fs from 'node:fs'

const OUT = process.env.OUT || 'book-click'
fs.mkdirSync(OUT, { recursive: true })
const t0 = Date.now()
const t = () => ((Date.now() - t0) / 1000).toFixed(1).padStart(6) + 's'
const log = (...a) => console.log(t(), ...a)

let browser
for (let i = 0; i < 120 && !browser; i++) {
  try { browser = await chromium.connectOverCDP('http://127.0.0.1:9222') } catch { await new Promise((r) => setTimeout(r, 1000)) }
}
if (!browser) { log('could not connect to the webview'); process.exit(2) }
const ctx = browser.contexts()[0]
let page = ctx.pages()[0]
for (let i = 0; i < 60 && !page; i++) { await new Promise((r) => setTimeout(r, 1000)); page = ctx.pages()[0] }
log('connected; page', page.url())
page.on('console', (m) => log('console', m.type(), m.text().slice(0, 300)))
page.on('pageerror', (e) => log('pageerror', e.message))
await page.waitForTimeout(8000)
await page.screenshot({ path: OUT + '/0-start.png' })
for (let i = 0; i < 2; i++) {
  const skip = page.getByRole('button', { name: 'Skip', exact: true })
  if (await skip.count()) { log('welcome: Skip'); await skip.first().click(); await page.waitForTimeout(1500) }
}
await page.screenshot({ path: OUT + '/1-after-welcome.png' })
// the sidebar may be its icon rail (the label is the button's aria-label then)
await page.getByRole('button', { name: 'Settings', exact: true }).or(page.getByRole('link', { name: 'Settings', exact: true })).first().click()
const sec = page.locator('[data-section="books"]').first()
await sec.waitFor({ timeout: 60000 })
async function rows(tag) {
  const r = await page.$$eval('[data-section="books"] li', (ls) => ls.map((l) => {
    const b = l.querySelector('button')
    return { text: l.innerText.replace(/\s+/g, ' ').trim(), button: b ? b.innerText.trim() : null, disabled: b ? b.disabled : null }
  }))
  const body = await page.locator('section[aria-labelledby="s-book"] .body').first().innerText().catch(() => '')
  log(tag, JSON.stringify(r))
  log(tag, 'section:', body.replace(/\s+/g, ' ').slice(0, 400))
  return r
}
await rows('as Settings opens')
await sec.scrollIntoViewIfNeeded()
await page.screenshot({ path: OUT + '/2-settings.png' })
// as the owner would: click at once; if the button is disabled, that is the finding; then wait until it is enabled and click again
const row = page.locator('[data-section="books"] li', { hasText: 'Standard' }).first()
const btn = row.locator('button').first()
log('the Standard row\'s button:', await btn.innerText().catch(() => null), 'disabled', await btn.isDisabled().catch(() => null))
await btn.click({ force: true, timeout: 5000 }).catch((e) => log('click failed:', e.message.split('\n')[0]))
log('clicked (at once)')
for (let i = 0; i < 6; i++) { await page.waitForTimeout(2000); await rows('after the first click +' + (i + 1) * 2 + 's') }
await page.screenshot({ path: OUT + '/3-after-first-click.png' })
for (let i = 0; i < 90 && await btn.isDisabled().catch(() => false); i++) await page.waitForTimeout(2000)
const still = await btn.count() ? await btn.innerText().catch(() => null) : null
if (still) {
  log('the button again:', still, 'disabled', await btn.isDisabled().catch(() => null))
  await btn.click({ timeout: 5000 }).catch((e) => log('second click failed:', e.message.split('\n')[0]))
  log('clicked (second)')
  for (let i = 0; i < 30; i++) { await page.waitForTimeout(2000); await rows('after the second click +' + (i + 1) * 2 + 's') }
}
await page.screenshot({ path: OUT + '/4-end.png' })
await rows('at the end')
await browser.close().catch(() => {})
