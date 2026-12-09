/**
 * STATS-1 C (STATS.md, ruling S5): Settings → About's "Count this install in Zugzwang's anonymous daily total", as a beta build
 * shows it (ZUGZWANG_HARNESS_BETA=1, set here), checked by code (DESIGN.md "Owner rulings, 2026-11-21", 1). At 1440 x 940 and
 * 1280 x 720, About scrolled to its start once loaded: screenshots review/scratch/stats1/ui/about-<w>x<h>[-off][-webkit].png.
 * DOM checks: the switch's row, its button, label, line and track inside the section and the viewport (clipping), none wider
 * than it shows (overflow), the row's left and right edges on the files box's above it (alignment, px); on by default, off
 * after a click, kept off after a reload (prefs, localStorage); at 1440 x 940 with every answer held 2500 ms, the row in the
 * skeleton where it is once loaded (OPEN-5 F2's rule). Pixel diff against before/about-<w>x<h>[-webkit].png, the same scroll
 * on main before this change (STATS1_BEFORE=1 takes those, with no checks). Figures into about_checks[-webkit].out.
 *
 *   cd desktop && node harness/stats1AboutShots.ts
 *   cd desktop && ZUGZWANG_HARNESS_BROWSER=webkit ZUGZWANG_HARNESS_PORT=5298 node harness/stats1AboutShots.ts
 */
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright'
import { createServer } from 'vite'
import { harnessBrowser, harnessBrowserName } from './browser.ts'
import { pixelDiff } from './pixels.ts'

process.env.ZUGZWANG_HARNESS_BETA = '1'
const before = process.env.STATS1_BEFORE === '1'
const here = dirname(fileURLToPath(import.meta.url))
const repo = resolve(here, '..', '..')
const out = process.env.STATS1_OUT ?? resolve(repo, 'review', 'scratch', 'stats1', 'ui')
const dir = before ? resolve(out, 'before') : out
mkdirSync(dir, { recursive: true })
const port = Number(process.env.ZUGZWANG_HARNESS_PORT ?? 5297)
const server = await createServer({ configFile: resolve(here, '..', 'vite.harness.config.ts'), server: { port }, logLevel: 'silent' })
await server.listen()
const browser = await harnessBrowser.launch({ headless: true })
const suffix = harnessBrowserName === 'webkit' ? '-webkit' : ''
const lines: string[] = [`# STATS-1 C, ${new Date().toISOString().slice(0, 10)}: node harness/stats1AboutShots.ts, ${harnessBrowserName}, a beta build's About`]
let fails = 0
const check = (ok: boolean, what: string) => {
  if (!ok) fails++
  lines.push(`${ok ? 'PASS' : 'FAIL'}  ${what}`)
}
const LABEL = "Count this install in Zugzwang's anonymous daily total"

async function open(page: import('playwright').Page, query = '') {
  await page.goto(`http://localhost:${port}/?screen=settings${query}`)
  await page.locator('[data-section="about"]:not([data-testid])').waitFor({ state: 'attached', timeout: 30_000 })
  await page.waitForTimeout(400)
  await page.evaluate(() => document.getElementById('s-about')!.scrollIntoView({ block: 'start' }))
  await page.waitForTimeout(200)
}
async function diff(shot: string, name: string) {
  const old = resolve(out, 'before', name)
  if (!existsSync(old)) return lines.push(`DIFF  no before/${name}`)
  const cb = await chromium.launch({ headless: true })
  const dp = await cb.newPage()
  await dp.setContent('<body></body>')
  const d = await pixelDiff(dp, readFileSync(shot).toString('base64'), readFileSync(old).toString('base64'))
  lines.push(`DIFF  against before/${name}: ${(100 * d.share).toFixed(2)} % of pixels changed, ${d.nRegions} regions; largest ${d.regions.slice(0, 4).map((b) => `${Math.round(b.w)}x${Math.round(b.h)}@${Math.round(b.x)},${Math.round(b.y)}`).join(', ')}`)
  await cb.close()
}

for (const [w, h] of [[1440, 940], [1280, 720]]) {
  const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 1 })
  const page = await ctx.newPage()
  await open(page)
  const name = `about-${w}x${h}${suffix}.png`
  const shot = resolve(dir, name)
  await page.screenshot({ path: shot })
  if (before) {
    await ctx.close()
    continue
  }
  lines.push(`## ${w} x ${h}: ${shot.slice(repo.length + 1)}`)
  const r = await page.evaluate(() => {
    const sec = document.getElementById('s-about')!.closest('section')!
    const sr = sec.getBoundingClientRect()
    const vw = document.documentElement.clientWidth
    const vh = document.documentElement.clientHeight
    const row = sec.querySelector('[data-part=count]') as HTMLElement | null
    if (!row) return null
    const els: [string, HTMLElement][] = [['the row', row], ...(['.sw', '.label', '.sub', '.track'].map((s) => [s, row.querySelector(s) as HTMLElement] as [string, HTMLElement]))]
    const clipped = els.filter(([, e]) => { const b = e.getBoundingClientRect(); return b.left < sr.left - 0.5 || b.right > sr.right + 0.5 || b.left < 0 || b.right > vw + 0.5 || b.bottom > vh + 0.5 }).map(([n]) => n)
    const overflow = els.filter(([, e]) => e.scrollWidth > e.clientWidth + 1 || e.scrollHeight > e.clientHeight + 1).map(([n, e]) => `${n} ${e.scrollWidth}x${e.scrollHeight} > ${e.clientWidth}x${e.clientHeight}`)
    const files = sec.querySelector('.files') as HTMLElement
    const fb = files.getBoundingClientRect()
    const rb = row.getBoundingClientRect()
    const tb = (row.querySelector('.track') as HTMLElement).getBoundingClientRect()
    return {
      clipped, overflow,
      left: Math.round(rb.left - fb.left), right: Math.round(rb.right - fb.right), gap: Math.round(rb.top - fb.bottom),
      trackInset: Math.round(rb.right - tb.right),
      checked: (row.querySelector('[role=switch]') as HTMLElement).getAttribute('aria-checked'),
      label: (row.querySelector('.label') as HTMLElement).textContent,
    }
  })
  check(!!r, 'the switch row is shown in a beta build')
  if (r) {
    check(r.clipped.length === 0, `clipping: the row, its button, label, line and track inside the section and the viewport${r.clipped.length ? ': ' + r.clipped.join('; ') : ''}`)
    check(r.overflow.length === 0, `overflow: none wider or taller than it shows${r.overflow.length ? ': ' + r.overflow.join('; ') : ''}`)
    check(r.left === 0 && r.right === 0, `alignment: the row's left and right edges against the files box above: ${r.left} px, ${r.right} px (gap below the box ${r.gap} px; the track ${r.trackInset} px inside the row's right edge)`)
    check(r.label === LABEL, `the label reads "${r.label}"`)
    check(r.checked === 'true', `on by default (aria-checked ${r.checked})`)
  }
  await diff(shot, name)
  if (w === 1440) {
    await page.getByRole('switch', { name: /Count this install/ }).click()
    await page.waitForTimeout(150)
    const offShot = resolve(dir, `about-${w}x${h}-off${suffix}.png`)
    await page.screenshot({ path: offShot })
    const stored = await page.evaluate(() => JSON.parse(localStorage.getItem('zugzwang.prefs') ?? '{}').countInstall)
    check((await page.getByRole('switch', { name: /Count this install/ }).getAttribute('aria-checked')) === 'false' && stored === false, `off after a click (aria-checked false, prefs countInstall ${stored}): ${offShot.slice(repo.length + 1)}`)
    await open(page)
    check((await page.getByRole('switch', { name: /Count this install/ }).getAttribute('aria-checked')) === 'false', 'still off after a reload')
  }
  await ctx.close()
}

// the skeleton: the switch's row where it will be (1440 x 940, answers held 2500 ms)
if (!before) {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 940 }, deviceScaleFactor: 1 })
  const page = await ctx.newPage()
  const at = () => page.evaluate(() => {
    const sec = document.getElementById('s-about')!.closest('section')!
    const sr = sec.getBoundingClientRect()
    const r = sec.querySelector('[data-part=count]')?.getBoundingClientRect()
    return r ? { y: Math.round(r.top - sr.top), h: Math.round(r.height), x: Math.round(r.left - sr.left) } : null
  })
  await page.goto(`http://localhost:${port}/?screen=settings&latency=2500`)
  await page.locator('[data-section="about"][data-testid="skeleton"]').waitFor({ state: 'attached', timeout: 15_000 })
  await page.evaluate(() => document.getElementById('s-about')!.scrollIntoView({ block: 'start' }))
  await page.waitForTimeout(200)
  const a = await at()
  await page.locator('[data-section="about"]:not([data-testid])').waitFor({ state: 'attached', timeout: 30_000 })
  await page.waitForTimeout(3000)
  await page.evaluate(() => document.getElementById('s-about')!.scrollIntoView({ block: 'start' }))
  await page.waitForTimeout(200)
  const b = await at()
  lines.push('## the skeleton against the loaded section, 1440 x 940, latency 2500 ms')
  check(!!a && !!b && Math.abs(a.y - b.y) <= 1 && Math.abs(a.h - b.h) <= 1 && Math.abs(a.x - b.x) <= 1, `the switch row: skeleton ${a ? `y ${a.y}, h ${a.h}` : 'absent'}; loaded ${b ? `y ${b.y}, h ${b.h}` : 'absent'}`)
  await ctx.close()
}
lines.push(`${fails} failed`)
if (!before) writeFileSync(resolve(out, `about_checks${suffix}.out`), lines.join('\n') + '\n')
console.log(lines.join('\n'))
await browser.close()
await server.close()
process.exit(fails ? 1 : 0)
