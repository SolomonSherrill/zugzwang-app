/** BOARD-1 D: Settings at 1440 x 940 scrolled to "Board and play", and R9SettingsPlay rendered at the same size
 *  (the owner's review and visual-check; no builder reads these images). cd desktop && node harness/settingsShot.ts <outDir> */
import { resolve, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import { chromium } from 'playwright'
const here = dirname(fileURLToPath(import.meta.url))
const out = resolve(process.argv[2] ?? resolve(here, '..', '..', 'review', 'scratch', 'ui', 'board1'))
const root = resolve(here, '..', '..')
const main = root.includes('/.work/') ? root.slice(0, root.indexOf('/.work/')) : root
const server = await createServer({ configFile: resolve(here, '..', 'vite.harness.config.ts'), server: { port: 5223, strictPort: true }, logLevel: 'silent' })
await server.listen()
const b = await chromium.launch()
try {
  let page = await b.newPage({ viewport: { width: 1440, height: 940 } })
  await page.goto('http://localhost:5223/?screen=settings')
  await page.locator('[data-testid="settings-board-play"]').waitFor()
  await page.waitForTimeout(400)
  await page.screenshot({ path: resolve(out, 'settings.png') })
  await page.close()
  page = await b.newPage({ viewport: { width: 1440, height: 940 } })
  await page.goto('file://' + resolve(main, '.work', 'design', 'mockups', 'round8-9', 'R9SettingsPlay.html'))
  await page.waitForTimeout(1500)
  await page.screenshot({ path: resolve(out, 'mockup-R9SettingsPlay.png') })
  console.log('wrote', out)
} finally {
  await b.close()
  await server.close()
}
