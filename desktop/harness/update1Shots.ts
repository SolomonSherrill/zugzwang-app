/**
 * UPDATE-1 D screenshots for the owner's review: the required update's overlay (harness/required.html) in each phase, and the
 * notices' new states (harness/notices.html): an offer with its notes, a downloaded update, a failed required update (after a
 * failed backup; after a failed download, with "Send a report"), the rules file's lines. 1280 x 720 and 1440 x 940, Chromium
 * and WebKit. DOM checks per shot: the overlay's card or the notice inside the viewport, no element in it wider than its box,
 * the page does not scroll. Pixel diffs, as numbers: each new notice state against the plain offer at the same size.
 *   cd desktop && node harness/update1Shots.ts <outDir>
 */
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { resolve, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import { chromium, webkit, type Page } from 'playwright'
import { pixelDiff } from './pixels.ts'

const here = dirname(fileURLToPath(import.meta.url))
const out = resolve(process.argv[2])
mkdirSync(out, { recursive: true })
const server = await createServer({ configFile: resolve(here, '..', 'vite.harness.config.ts'), server: { port: 5313, strictPort: false, host: '127.0.0.1' }, logLevel: 'silent' })
await server.listen()
const base = `http://127.0.0.1:${(server.httpServer!.address() as { port: number }).port}`

const SHOTS: Array<[string, string, string]> = [
  ['required-checking', '/required.html?phase=checking', '.required .card'],
  ['required-backing-up', '/required.html?phase=backing-up', '.required .card'],
  ['required-downloading', '/required.html?phase=downloading', '.required .card'],
  ['required-downloading-banner', '/required.html?phase=downloading&banner=1', '.required .card'],
  ['required-installing', '/required.html?phase=installing', '.required .card'],
  ['notice-offer', '/notices.html?phase=offer', '.update'],
  ['notice-offer-notes', '/notices.html?phase=offer&notes=1', '.update'],
  ['notice-ready', '/notices.html?phase=ready', '.update'],
  ['notice-required-failed-backup', '/notices.html?phase=required-failed&anyway=1', '.update'],
  ['notice-required-failed-report', '/notices.html?phase=required-failed&report=1', '.update'],
  ['notice-rules', '/notices.html?phase=hidden&rules=1', '.rules-line'],
]

async function fits(page: Page, sel: string) {
  return page.locator(sel).first().evaluate((el) => {
    const r = el.getBoundingClientRect()
    const over = [el, ...el.querySelectorAll('*')].filter((e) => e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).overflow !== 'visible').length
    return { inside: r.left >= 0 && r.top >= 0 && r.right <= innerWidth && r.bottom <= innerHeight, over, scrolls: document.documentElement.scrollHeight > innerHeight, box: [r.left, r.top, r.width, r.height].map(Math.round) }
  })
}

const lines: string[] = []
let failures = 0
for (const [bname, engine] of [['chromium', chromium], ['webkit', webkit]] as const) {
  const browser = await engine.launch({ headless: true })
  for (const [w, h] of [[1280, 720], [1440, 940]]) {
    const page = await browser.newPage({ viewport: { width: w, height: h } })
    for (const [name, path, sel] of SHOTS) {
      await page.goto(base + path)
      await page.locator(sel).first().waitFor()
      await page.waitForTimeout(300)
      await page.addStyleTag({ content: '*, *::before, *::after { animation: none !important; transition: none !important; }' })
      const file = `${name}-${bname}-${w}x${h}.png`
      await page.screenshot({ path: resolve(out, file) })
      const f = await fits(page, sel)
      const bad = !f.inside || f.over > 0 || f.scrolls
      failures += bad ? 1 : 0
      lines.push(`${file}: ${bad ? 'FAIL' : 'ok'} inside=${f.inside} overflowing=${f.over} page scrolls=${f.scrolls} box=${f.box.join(',')}`)
    }
    for (const name of ['notice-offer-notes', 'notice-ready', 'notice-required-failed-backup', 'notice-required-failed-report', 'notice-rules']) {
      const b64 = (n: string) => readFileSync(resolve(out, `${n}-${bname}-${w}x${h}.png`)).toString('base64')
      const d = await pixelDiff(page, b64('notice-offer'), b64(name))
      lines.push(`  diff ${name} vs notice-offer (${bname} ${w}x${h}): ${(d.share * 100).toFixed(2)}% of ${d.size} changed, ${d.nRegions} regions, first ${JSON.stringify(d.regions[0] ?? null)}`)
    }
    await page.close()
  }
  await browser.close()
}
await server.close()
lines.push(`DOM checks: ${failures} failed of ${SHOTS.length * 4}`)
writeFileSync(resolve(out, 'shots.out'), lines.join('\n') + '\n')
console.log(lines.join('\n'))
process.exit(failures ? 1 : 0)
