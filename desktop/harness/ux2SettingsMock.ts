/** UX-2 B settings: shots from the fixture harness (no sidecar) for the states the real app's copy cannot reach: About with app_info
 * failing (54) and Friends in Settings while its status is read (57: every answer held 60 s). Crops only (fixture data carries names).
 * Each state logs its DOM figures.
 *   cd desktop && node harness/ux2SettingsMock.ts <outDir> [port] */
import { mkdirSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import type { Page } from 'playwright'
import { harnessBrowser } from './browser.ts'

const here = dirname(fileURLToPath(import.meta.url))
const desktop = resolve(here, '..')
const out = resolve(process.argv[2])
const port = Number(process.argv[3] ?? 5398)
mkdirSync(out, { recursive: true })
const toSection = (id: string) => async (p: Page) => {
  await p.locator('#' + id).first().evaluate((e) => e.closest('section')!.scrollIntoView({ block: 'start' }))
  await p.waitForTimeout(500)
}
/** the section's body: what it says, its children's boxes, its overflow */
const figures = (id: string) => async (p: Page) =>
  p.evaluate((id) => {
    const s = document.getElementById(id)!.closest('section')!
    const body = s.querySelector('.body') as HTMLElement
    const kids = [...body.querySelectorAll(':scope > * > *, :scope > *')].slice(0, 30).map((e) => {
      const r = e.getBoundingClientRect()
      const cls = String((e as HTMLElement).className).split(' ').filter((c) => !c.startsWith('svelte-')).join('.')
      return e.tagName.toLowerCase() + (cls ? '.' + cls : '') + (e.getAttribute('data-part') ? '[' + e.getAttribute('data-part') + ']' : '') + ' ' + Math.round(r.width) + 'x' + Math.round(r.height) + '@' + Math.round(r.left) + ',' + Math.round(r.top)
    })
    return { text: body.innerText.replace(/\s+/g, ' ').slice(0, 400), scrollWidth: body.scrollWidth, clientWidth: body.clientWidth, sectionHeight: Math.round(s.getBoundingClientRect().height), kids }
  }, id)
const shots: { name: string; url: string; id: string }[] = [
  { name: 'i54-about-fail', url: '/?screen=settings&fail=app_info', id: 's-about' },
  { name: 'i57-friends-loading', url: '/?screen=settings&latency=60000', id: 's-friends' },
]
const server = await createServer({ configFile: resolve(desktop, 'vite.harness.config.ts'), server: { port, strictPort: true, host: '127.0.0.1' }, logLevel: 'silent' })
await server.listen()
const browser = await harnessBrowser.launch({ headless: true })
for (const s of shots) {
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 })
  try {
    await page.goto('http://127.0.0.1:' + port + s.url)
    await page.waitForTimeout(2500)
    await toSection(s.id)(page)
    await page.mouse.move(2, 890)
    await page.waitForTimeout(400)
    const mb = await page.locator('section:has(#' + s.id + ')').first().boundingBox({ timeout: 5000 })
    if (!mb) throw new Error('no box')
    const pad = 24, x = Math.max(0, mb.x - pad), y = Math.max(0, mb.y - pad)
    await page.screenshot({ path: join(out, s.name + '.crop.png'), clip: { x, y, width: Math.min(1440 - x, mb.width + 2 * pad), height: Math.min(900 - y, mb.height + 2 * pad) } })
    console.log(s.name, 'ok', JSON.stringify(mb))
    console.log('  ' + JSON.stringify(await figures(s.id)(page)))
  } catch (e) { console.log(s.name, 'ERR', String(e).slice(0, 200)) }
  await page.close()
}
await browser.close()
await server.close()
