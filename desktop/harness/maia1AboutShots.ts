/**
 * MAIA-1B D: Settings → About with Maia-3's licence entries, checked by code (DESIGN.md "Owner rulings, 2026-11-21", 1). In the
 * harness at 1440 x 940 and 1280 x 720: About scrolled into view once loaded; screenshots
 * review/scratch/ui/maia1/about-<w>x<h>[-webkit].png. DOM checks: every paragraph, the buttons' row and each button inside the
 * section and the viewport (clipping), no box scrolling sideways (overflow), the Maia paragraph's left edge on the other
 * paragraphs' (alignment, px); at 1440 x 940 with every answer held 2500 ms, the Maia paragraph and the buttons' row in the
 * skeleton where they are once loaded (OPEN-5 F2's rule). Pixel diff against OPEN-5's about-loaded[-webkit].png (the same
 * size and scroll). Figures into about_checks[-webkit].out.
 *
 *   cd desktop && node harness/maia1AboutShots.ts
 *   cd desktop && ZUGZWANG_HARNESS_BROWSER=webkit ZUGZWANG_HARNESS_PORT=5292 node harness/maia1AboutShots.ts
 */
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright'
import { createServer } from 'vite'
import { harnessBrowser, harnessBrowserName } from './browser.ts'
import { pixelDiff } from './pixels.ts'

const here = dirname(fileURLToPath(import.meta.url))
const repo = resolve(here, '..', '..')
const out = resolve(repo, 'review', 'scratch', 'ui', 'maia1')
mkdirSync(out, { recursive: true })
const port = Number(process.env.ZUGZWANG_HARNESS_PORT ?? 5291)
const server = await createServer({ configFile: resolve(here, '..', 'vite.harness.config.ts'), server: { port }, logLevel: 'silent' })
await server.listen()
const browser = await harnessBrowser.launch({ headless: true })
const suffix = harnessBrowserName === 'webkit' ? '-webkit' : ''
const lines: string[] = [`# MAIA-1B D, ${new Date().toISOString().slice(0, 10)}: node harness/maia1AboutShots.ts, ${harnessBrowserName}`]
let fails = 0
const check = (ok: boolean, what: string) => {
  if (!ok) fails++
  lines.push(`${ok ? 'PASS' : 'FAIL'}  ${what}`)
}

type Part = { y: number; h: number; x: number }
async function parts(page: import('playwright').Page): Promise<Record<string, Part | null>> {
  return page.evaluate(() => {
    const sec = document.getElementById('s-about')!.closest('section')!
    const sr = sec.getBoundingClientRect()
    const rel = (el: Element | null) => { if (!el) return null; const r = el.getBoundingClientRect(); return { y: Math.round(r.top - sr.top), h: Math.round(r.height), x: Math.round(r.left - sr.left) } }
    return { maia: rel(sec.querySelector('[data-testid=about-maia]')), buttons: rel(sec.querySelector('.acts')) }
  })
}

for (const [w, h] of [[1440, 940], [1280, 720]]) {
  const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 1 })
  const page = await ctx.newPage()
  await page.goto(`http://localhost:${port}/?screen=settings`)
  await page.locator('[data-section="about"]:not([data-testid])').waitFor({ state: 'attached', timeout: 30_000 })
  await page.waitForTimeout(400)
  await page.evaluate(() => document.getElementById('s-about')!.scrollIntoView({ block: 'start' }))
  await page.waitForTimeout(200)
  const shot = resolve(out, `about-${w}x${h}${suffix}.png`)
  await page.screenshot({ path: shot })
  const r = await page.evaluate(() => {
    const sec = document.getElementById('s-about')!.closest('section')!
    const sr = sec.getBoundingClientRect()
    const vw = document.documentElement.clientWidth
    const els = [...sec.querySelectorAll('p.quiet, .acts, .acts button')] as HTMLElement[]
    const name = (e: HTMLElement) => e.tagName === 'BUTTON' ? `button "${e.textContent!.trim()}"` : e.classList.contains('acts') ? 'the buttons row' : `paragraph "${e.textContent!.trim().slice(0, 28)}…"`
    const clipped = els.filter((e) => { const b = e.getBoundingClientRect(); return b.left < sr.left - 0.5 || b.right > sr.right + 0.5 || b.left < 0 || b.right > vw + 0.5 }).map(name)
    const overflow = els.filter((e) => e.scrollWidth > e.clientWidth + 1).map((e) => `${name(e)} ${e.scrollWidth} > ${e.clientWidth}`)
    const paras = [...sec.querySelectorAll('p.quiet')] as HTMLElement[]
    const maia = sec.querySelector('[data-testid=about-maia]') as HTMLElement | null
    const lefts = paras.map((p) => Math.round(p.getBoundingClientRect().left))
    return {
      clipped, overflow, n: els.length,
      maiaLeft: maia ? Math.round(maia.getBoundingClientRect().left) : null, otherLefts: [...new Set(lefts)],
      maiaText: maia?.textContent ?? '',
      buttons: [...sec.querySelectorAll('.acts button')].map((b) => b.textContent!.trim()),
    }
  })
  lines.push(`## ${w} x ${h}: ${shot.slice(repo.length + 1)}`)
  check(r.clipped.length === 0, `clipping: ${r.n} boxes inside the section and the viewport${r.clipped.length ? ': ' + r.clipped.join('; ') : ''}`)
  check(r.overflow.length === 0, `overflow: no box wider than it shows${r.overflow.length ? ': ' + r.overflow.join('; ') : ''}`)
  check(r.maiaLeft !== null && r.otherLefts.length === 1 && r.otherLefts[0] === r.maiaLeft, `alignment: the Maia paragraph's left edge ${r.maiaLeft} px, the paragraphs' ${r.otherLefts.join(', ')} px`)
  for (const t of ['AGPL-3.0', 'numpy', 'OpenBLAS', 'Accelerate', 'Maia-3 23M', 'Maia-3 79M']) check(r.maiaText.includes(t), `the Maia paragraph names ${t}`)
  for (const b of ['AGPL licence (the sounds, Maia-3)', 'numpy licence', 'Maia-3 source']) check(r.buttons.includes(b), `button "${b}"`)
  const old = resolve(repo, 'review', 'scratch', 'ui', 'open5', `about-loaded${suffix}.png`)
  if (w === 1440 && existsSync(old)) {
    const cb = await chromium.launch({ headless: true })
    const dp = await cb.newPage()
    await dp.setContent('<body></body>')
    const d = await pixelDiff(dp, readFileSync(shot).toString('base64'), readFileSync(old).toString('base64'))
    lines.push(`DIFF  against review/scratch/ui/open5/about-loaded${suffix}.png: ${(100 * d.share).toFixed(2)} % of pixels changed, ${d.nRegions} regions; largest ${d.regions.slice(0, 4).map((b) => `${Math.round(b.w)}x${Math.round(b.h)}@${Math.round(b.x)},${Math.round(b.y)}`).join(', ')}`)
    await cb.close()
  }
  await ctx.close()
}

// the skeleton: the Maia paragraph and the buttons where they will be (1440 x 940, answers held 2500 ms)
{
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 940 }, deviceScaleFactor: 1 })
  const page = await ctx.newPage()
  await page.goto(`http://localhost:${port}/?screen=settings&latency=2500`)
  const skel = page.locator('[data-section="about"][data-testid="skeleton"]')
  await skel.waitFor({ state: 'attached', timeout: 15_000 })
  await page.evaluate(() => document.getElementById('s-about')!.scrollIntoView({ block: 'start' }))
  await page.waitForTimeout(200)
  const a = await parts(page)
  await page.locator('[data-section="about"]:not([data-testid])').waitFor({ state: 'attached', timeout: 30_000 })
  await page.waitForTimeout(3000)
  await page.evaluate(() => document.getElementById('s-about')!.scrollIntoView({ block: 'start' }))
  await page.waitForTimeout(200)
  const b = await parts(page)
  lines.push('## the skeleton against the loaded section, 1440 x 940, latency 2500 ms')
  for (const k of ['maia', 'buttons'] as const) {
    const x = a[k], y = b[k]
    const ok = !!x && !!y && Math.abs(x.y - y.y) <= 1 && Math.abs(x.h - y.h) <= 1 && Math.abs(x.x - y.x) <= 1
    check(ok, `${k}: skeleton ${x ? `y ${x.y}, h ${x.h}` : 'absent'}; loaded ${y ? `y ${y.y}, h ${y.h}` : 'absent'}`)
  }
  await ctx.close()
}
lines.push(`${fails} failed`)
writeFileSync(resolve(out, `about_checks${suffix}.out`), lines.join('\n') + '\n')
console.log(lines.join('\n'))
await browser.close()
await server.close()
process.exit(fails ? 1 : 0)
