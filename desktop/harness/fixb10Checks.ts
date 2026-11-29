/**
 * FIX-B10 B (BOOK1): DOM checks and pixel diffs for the opening trainer's first open with no trainer book, which now
 * downloads the Standard book with a progress state (DESIGN.md "Owner rulings, 2026-11-21", 1: layout is checked by
 * code). Shoots /?screen=trainer with ?state=trainer-book-download (62 % downloaded) and ?state=trainer-book-failed, at
 * 1440 x 940, into review/scratch/ui/fixb10/, and writes review/scratch/ui/fixb10/fixb10_checks.out: the state panel
 * inside the screen's main column and the window, its sentence and size line as built, the bar's fill at the progress
 * (pixel widths), the failed state's Try again, no horizontal scroll; then pixel diffs of each shot against
 * review/scratch/ui/trainer/state-no-book-app.png as committed (the no-book state it replaces on a first open).
 *
 *   cd desktop && node harness/fixb10Checks.ts
 */
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import { chromium } from 'playwright'
import { pixelDiff } from './pixels.ts'

const here = dirname(fileURLToPath(import.meta.url))
const repo = resolve(here, '..', '..')
const out = resolve(repo, 'review', 'scratch', 'ui', 'fixb10')
mkdirSync(out, { recursive: true })
const port = Number(process.env.ZUGZWANG_HARNESS_PORT ?? 5262)
const server = await createServer({ configFile: resolve(here, '..', 'vite.harness.config.ts'), server: { port }, logLevel: 'silent' })
await server.listen()
const browser = await chromium.launch({ headless: true })
const base = `http://localhost:${port}`
const lines: string[] = []
let fails = 0
const check = (ok: boolean, what: string) => {
  lines.push(`${ok ? 'PASS' : 'FAIL'}  ${what}`)
  if (!ok) fails++
}
const SIZE = { width: 1440, height: 940 }
const shots: Record<string, string> = {}
for (const [name, state] of [['trainer-book-download', 'trainer-book-download'], ['trainer-book-failed', 'trainer-book-failed']] as const) {
  const ctx = await browser.newContext({ viewport: SIZE, deviceScaleFactor: 1 })
  const page = await ctx.newPage()
  await page.goto(`${base}/?screen=trainer&state=${state}`)
  await page.locator('.fams .empty').first().waitFor()
  await page.waitForTimeout(700)
  const m = await page.evaluate(() => {
    const r = (el: Element) => { const b = el.getBoundingClientRect(); return { l: Math.round(b.left), t: Math.round(b.top), r: Math.round(b.right), b: Math.round(b.bottom), w: Math.round(b.width) } }
    const main = document.querySelector('.fams main')!
    const e = document.querySelector('.fams .empty')!
    const bar = e.querySelector('.bar')
    const fill = bar?.querySelector('span')
    return {
      main: r(main), empty: r(e),
      sentence: e.querySelector('.s')?.textContent ?? '', sub: e.querySelector('.sub')?.textContent ?? '',
      bar: bar ? r(bar) : null, fill: fill ? r(fill) : null, now: bar?.getAttribute('aria-valuenow') ?? null,
      button: e.querySelector('button')?.textContent?.trim() ?? null,
      cut: [...e.querySelectorAll('p')].some((p) => (p as HTMLElement).scrollWidth > (p as HTMLElement).clientWidth),
      hscroll: document.scrollingElement!.scrollWidth > window.innerWidth, winW: window.innerWidth, winH: window.innerHeight,
    }
  })
  const inside = (a: { l: number; t: number; r: number; b: number }, b: typeof a) => a.l >= b.l && a.r <= b.r && a.t >= b.t && a.b <= b.b
  check(inside(m.empty, m.main), `${name}: the state panel ${JSON.stringify(m.empty)} inside the main column ${JSON.stringify(m.main)}`)
  check(m.empty.l >= 0 && m.empty.r <= m.winW && m.empty.b <= m.winH, `${name}: the panel inside the window (${m.winW} x ${m.winH})`)
  check(!m.cut, `${name}: no line of the panel cut (scrollWidth <= clientWidth)`)
  check(!m.hscroll, `${name}: no horizontal scroll`)
  if (state === 'trainer-book-download') {
    check(m.sentence === 'Downloading the Standard book for the opening trainer. This happens once.', `${name}: the sentence: ${JSON.stringify(m.sentence)}`)
    check(m.sub === '94 MB of 151 MB', `${name}: the size line: ${JSON.stringify(m.sub)}`)
    check(!!m.bar && !!m.fill && inside(m.bar, m.empty), `${name}: the bar ${JSON.stringify(m.bar)} inside the panel`)
    const want = m.bar ? Math.round(m.bar.w * 0.62) : -1
    check(!!m.fill && Math.abs(m.fill.w - want) <= 1 && m.now === '62', `${name}: the fill ${m.fill?.w} px of the bar's ${m.bar?.w} px (62 %: ${want} px), aria-valuenow ${m.now}`)
    check(m.button === null, `${name}: no button while it downloads (${m.button})`)
  } else {
    check(m.sentence === "The opening trainer's book could not be downloaded.", `${name}: the sentence: ${JSON.stringify(m.sentence)}`)
    check(m.button === 'Try again', `${name}: the action: ${JSON.stringify(m.button)}`)
    check(m.bar === null, `${name}: no bar`)
  }
  const png = resolve(out, `${name}-app.png`)
  await page.screenshot({ path: png })
  shots[name] = png
  await ctx.close()
}
const dp = await (await browser.newContext()).newPage()
const b64 = (p: string) => readFileSync(p).toString('base64')
const fmt = (r: Awaited<ReturnType<typeof pixelDiff>>) => `${r.size}; ${(r.share * 100).toFixed(3)} % of pixels changed; ${r.nRegions} changed regions; largest ${JSON.stringify(r.regions.slice(0, 3))}`
const before = resolve(repo, 'review/scratch/ui/trainer/state-no-book-app.png')
lines.push('')
lines.push(`pixel diff 1: trainer-book-download-app.png against review/scratch/ui/trainer/state-no-book-app.png (as committed): ${fmt(await pixelDiff(dp, b64(before), b64(shots['trainer-book-download'])))}`)
lines.push(`pixel diff 2: trainer-book-failed-app.png against the same: ${fmt(await pixelDiff(dp, b64(before), b64(shots['trainer-book-failed'])))}`)
lines.push('')
lines.push(`${fails} failed`)
writeFileSync(resolve(out, 'fixb10_checks.out'), `# FIX-B10 B, ${new Date().toISOString().slice(0, 10)}: node harness/fixb10Checks.ts (Chromium)\n` + lines.join('\n') + '\n')
console.log(lines.join('\n'))
await browser.close()
await server.close()
process.exit(fails ? 1 : 0)
