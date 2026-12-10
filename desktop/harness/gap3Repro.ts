/** UX-2 B review: analysis2.browser.test's "gap 3" flow under CPU throttling (CDP Emulation.setCPUThrottlingRate), the
 * failure the gates saw under load, made to happen on purpose. Each run logs the move list's cells (data-ply:aria-selected)
 * and the explorer's text where it stops.   cd desktop && node harness/gap3Repro.ts [rate=6] [runs=5] */
import { resolve } from 'node:path'
import { createServer } from 'vite'
import { harnessBrowser } from './browser.ts'
const desktop = resolve(import.meta.dirname, '..')
const port = 5397
const rate = Number(process.argv[2] ?? 6), runs = Number(process.argv[3] ?? 5)
const server = await createServer({ configFile: resolve(desktop, 'vite.harness.config.ts'), server: { port, strictPort: true, host: '127.0.0.1' }, logLevel: 'silent' })
await server.listen()
const browser = await harnessBrowser.launch({ headless: true })
const cells = (p) => p.evaluate(() => [...document.querySelectorAll('[role="grid"][aria-label="Moves"] .cell')].map((c) => c.getAttribute('data-ply') + ':' + c.getAttribute('aria-selected')).join(' '))
const xp = (p) => p.evaluate(() => (document.querySelector('[data-testid="analysis-explorer"]')?.textContent ?? '').replace(/\s+/g, ' ').slice(0, 90))
let fails = 0
for (let i = 0; i < runs; i++) {
  const page = await browser.newPage({ viewport: { width: 1440, height: 940 } })
  const cdp = await page.context().newCDPSession(page)
  await page.addInitScript(() => localStorage.setItem('zugzwang.prefs', JSON.stringify({ explorerSource: 'elite' })))
  await page.goto('http://127.0.0.1:' + port + '/?screen=analysis')
  await page.locator('cg-board:visible').first().waitFor()
  await page.waitForTimeout(300)
  // throttled once the page is up (the load itself is not what is tested)
  await cdp.send('Emulation.setCPUThrottlingRate', { rate })
  const ex = page.locator('[data-testid="analysis-explorer"]')
  const grid = page.locator('[role="grid"][aria-label="Moves"]')
  const log = []
  try {
    await ex.locator('button.row').first().click({ timeout: 10000 })
    await grid.locator('.cell').first().waitFor({ timeout: 10000 })
    await page.waitForTimeout(150)
    await ex.locator('button.row').first().click({ timeout: 10000 })
    await grid.locator('.cell').nth(1).waitFor({ timeout: 10000 })
    log.push('after two: ' + await cells(page))
    await page.keyboard.press('ArrowLeft')
    await page.waitForTimeout(100)
    log.push('after left: ' + await cells(page) + ' | ' + await xp(page))
    await ex.locator('button.row').nth(1).click({ timeout: 10000 })
    await page.locator('.vmove').first().waitFor({ timeout: 10000 })
    await page.locator('.vev').first().waitFor({ timeout: 5000 })
    await page.locator('.vmove .vicon').first().waitFor({ timeout: 5000 })
    console.log('run', i, 'ok', log.join(' || '))
  } catch (e) {
    fails++
    console.log('run', i, 'FAIL', String(e).split('\n')[0].slice(0, 140), '||', log.join(' || '), '|| now:', await cells(page), '|', await xp(page))
  }
  await page.close()
}
console.log('rate', rate, 'fails', fails, 'of', runs)
await browser.close(); await server.close(); process.exit(0)
