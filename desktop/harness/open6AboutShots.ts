/**
 * OPEN-6 F1 (DESIGN.md "OPEN-6" F1): Settings → About's buttons, no button alone on a line of its own, at every supported
 * width. In the harness: Settings opened, About scrolled into view once loaded, at every window width from the app's minimum
 * (1280, tauri.conf.json's minWidth) to 1920 in steps of 10, at heights 720 and 940, with the opening descriptions' credit
 * link (?descriptions=test: the owner's build has approved descriptions) and without it; each buttons row (.acts) grouped into
 * lines by the buttons' tops; a line holding one button of a row of several is a failure, and so is a button past the
 * section's right edge. Screenshots review/scratch/ui/open6/about-{1440,1280}[-nodesc][-webkit].png; figures into about_checks.out.
 *
 *   cd desktop && node harness/open6AboutShots.ts
 *   cd desktop && ZUGZWANG_HARNESS_BROWSER=webkit ZUGZWANG_HARNESS_PORT=5296 node harness/open6AboutShots.ts
 */
import { appendFileSync, mkdirSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import { harnessBrowser, harnessBrowserName } from './browser.ts'

const here = dirname(fileURLToPath(import.meta.url))
const repo = resolve(here, '..', '..')
const out = resolve(repo, 'review', 'scratch', 'ui', 'open6')
mkdirSync(out, { recursive: true })
const port = Number(process.env.ZUGZWANG_HARNESS_PORT ?? 5295)
const server = await createServer({ configFile: resolve(here, '..', 'vite.harness.config.ts'), server: { port }, logLevel: 'silent' })
await server.listen()
const browser = await harnessBrowser.launch({ headless: true })
const suffix = harnessBrowserName === 'webkit' ? '-webkit' : ''
const lines: string[] = [`# OPEN-6 F1, ${new Date().toISOString().slice(0, 10)}: node harness/open6AboutShots.ts, ${harnessBrowserName}`]
let fails = 0
let checked = 0
const ctx = await browser.newContext({ viewport: { width: 1440, height: 940 }, deviceScaleFactor: 1 })
const page = await ctx.newPage()
const shots: Record<number, number> = { 1440: 940, 1280: 720 }
const W: number[] = []
for (let w = 1280; w <= 1920; w += 10) W.push(w)
for (const [variant, query, tag] of [['with the descriptions credit', '&descriptions=test', ''], ['without it', '', '-nodesc']]) {
await page.setViewportSize({ width: 1440, height: 940 })
await page.goto(`http://localhost:${port}/?screen=settings${query}`)
await page.locator('[data-section="about"]:not([data-testid])').waitFor({ state: 'attached', timeout: 30_000 })
await page.waitForTimeout(500)
lines.push(`## ${variant}`)
for (const h of [720, 940]) {
  for (const w of W) {
    await page.setViewportSize({ width: w, height: h })
    await page.evaluate(() => document.getElementById('s-about')!.scrollIntoView({ block: 'start' }))
    await page.waitForTimeout(30)
    const r = await page.evaluate(() => {
      const sec = document.getElementById('s-about')!.closest('section')!
      const right = sec.getBoundingClientRect().right
      return [...sec.querySelectorAll('.acts')].map((row) => {
        const bs = [...row.querySelectorAll('button')].map((b) => ({ t: Math.round(b.getBoundingClientRect().top), r: Math.round(b.getBoundingClientRect().right), name: b.textContent!.trim() }))
        const byLine = new Map<number, string[]>()
        for (const b of bs) byLine.set(b.t, [...(byLine.get(b.t) ?? []), b.name])
        return { part: (row as HTMLElement).dataset.part ?? '?', n: bs.length, lines: [...byLine.values()], past: bs.filter((b) => b.r > right + 0.5).map((b) => b.name) }
      })
    })
    checked++
    for (const row of r) {
      const alone = row.n > 1 ? row.lines.filter((l: string[]) => l.length === 1).map((l: string[]) => l[0]) : []
      const bad = alone.length > 0 || row.past.length > 0
      if (bad) fails++
      if (bad || shots[w] === h) {
        lines.push(`${bad ? 'FAIL' : 'PASS'}  ${w} x ${h} ${row.part}: ${row.n} buttons on ${row.lines.length} line(s) (${row.lines.map((l: string[]) => l.length).join(' + ')})${alone.length ? '; alone: ' + alone.join(', ') : ''}${row.past.length ? '; past the edge: ' + row.past.join(', ') : ''}`)
      }
    }
    if (shots[w] === h) await page.screenshot({ path: resolve(out, `about-${w}${tag}${suffix}.png`) })
  }
}
}
lines.push(`${fails ? 'FAIL' : 'PASS'}  ${checked} window sizes (widths 1280 to 1920 by 10, heights 720 and 940; with and without the descriptions credit): ${fails} line(s) with a button alone or past the edge`)
appendFileSync(resolve(out, 'about_checks.out'), lines.join('\n') + '\n')
console.log(lines.join('\n'))
await browser.close()
await server.close()
process.exit(fails ? 1 : 0)
