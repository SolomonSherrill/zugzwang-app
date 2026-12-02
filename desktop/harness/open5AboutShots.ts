/**
 * OPEN-5 F2: Settings → About's skeleton drawn from the section's own layout (POLISH-1's rule; DESIGN.md "OPEN-5" F2), beside
 * the loaded section, by code. In the harness at 1440 x 940 with every answer held ?latency ms: Settings opened, About scrolled
 * into view, its parts measured while the skeleton shows ([data-section=about][data-testid=skeleton]) and again once loaded
 * (the version, the classifier line, each paragraph, the buttons' row); a part that moved or changed height by more than 1 px
 * is a failure. Screenshots review/scratch/ui/open5/about-{skeleton,loaded}[-webkit].png; figures into about_checks.out.
 *
 *   cd desktop && node harness/open5AboutShots.ts
 *   cd desktop && ZUGZWANG_HARNESS_BROWSER=webkit ZUGZWANG_HARNESS_PORT=5274 node harness/open5AboutShots.ts
 */
import { mkdirSync, writeFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import { harnessBrowser, harnessBrowserName } from './browser.ts'

const here = dirname(fileURLToPath(import.meta.url))
const repo = resolve(here, '..', '..')
const out = resolve(repo, 'review', 'scratch', 'ui', 'open5')
mkdirSync(out, { recursive: true })
const LAT = Number(process.env.ZUGZWANG_SKEL_LATENCY ?? 2500)
const port = Number(process.env.ZUGZWANG_HARNESS_PORT ?? 5273)
const server = await createServer({ configFile: resolve(here, '..', 'vite.harness.config.ts'), server: { port }, logLevel: 'silent' })
await server.listen()
const browser = await harnessBrowser.launch({ headless: true })
const suffix = harnessBrowserName === 'webkit' ? '-webkit' : ''
const lines: string[] = [`# OPEN-5 F2, ${new Date().toISOString().slice(0, 10)}: node harness/open5AboutShots.ts, ${harnessBrowserName}, 1440 x 940, latency ${LAT} ms`]
let fails = 0
async function measure(page: import('playwright').Page) {
  return page.evaluate(() => {
    const sec = document.getElementById('s-about')!.closest('section')!
    const sr = sec.getBoundingClientRect()
    const rel = (el: Element | null) => { if (!el) return null; const r = el.getBoundingClientRect(); return { y: Math.round(r.top - sr.top), h: Math.round(r.height), x: Math.round(r.left - sr.left) } }
    const out: Record<string, { y: number; h: number; x: number } | null> = {
      version: rel(sec.querySelector('[data-part=version]')),
      classifier: rel(sec.querySelector('[data-part=classifier]')),
      buttons: rel(sec.querySelector('.rows') ?? sec.querySelector('.acts')),
    }
    sec.querySelectorAll('p.quiet').forEach((p, i) => (out[`paragraph ${i + 1}`] = rel(p)))
    return out
  })
}
const ctx = await browser.newContext({ viewport: { width: 1440, height: 940 }, deviceScaleFactor: 1 })
const page = await ctx.newPage()
await page.goto(`http://localhost:${port}/?screen=settings&latency=${LAT}`)
const skel = page.locator('[data-section="about"][data-testid="skeleton"]')
await skel.waitFor({ state: 'attached', timeout: 15_000 })
await page.evaluate(() => document.getElementById('s-about')!.scrollIntoView({ block: 'start' }))
await page.waitForTimeout(200)
const ok1 = (await skel.count()) === 1
const a = await measure(page)
await page.screenshot({ path: resolve(out, `about-skeleton${suffix}.png`) })
await page.locator('[data-section="about"]:not([data-testid])').waitFor({ state: 'attached', timeout: 30_000 })
await page.waitForTimeout(LAT + 500)
await page.evaluate(() => document.getElementById('s-about')!.scrollIntoView({ block: 'start' }))
await page.waitForTimeout(200)
const b = await measure(page)
await page.screenshot({ path: resolve(out, `about-loaded${suffix}.png`) })
lines.push(`${ok1 ? 'PASS' : 'FAIL'}  the skeleton showed while the build's details were read`)
if (!ok1) fails++
for (const k of Object.keys(b)) {
  const x = a[k], y = b[k]
  if (!x || !y) {
    lines.push(`NOTE  ${k}: ${x ? 'in the skeleton only' : 'once loaded only'}${y ? ` (y ${y.y}, h ${y.h})` : ''}`)
    continue
  }
  const moved = Math.abs(x.y - y.y) > 1 || Math.abs(x.h - y.h) > 1 || Math.abs(x.x - y.x) > 1
  if (moved) fails++
  lines.push(`${moved ? 'FAIL' : 'PASS'}  ${k}: skeleton y ${x.y}, h ${x.h}; loaded y ${y.y}, h ${y.h} (moved ${y.y - x.y} px, height ${y.h - x.h} px)`)
}
lines.push(`${fails} failed`)
const file = resolve(out, `about_checks${suffix}.out`)
writeFileSync(file, lines.join('\n') + '\n')
console.log(lines.join('\n'))
await browser.close()
await server.close()
process.exit(fails ? 1 : 0)
