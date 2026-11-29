/**
 * OPEN-1 C: DOM checks and pixel diffs for Settings with the elite book (DESIGN.md "Owner rulings, 2026-11-21", 1: layout
 * is checked by code). Shoots Settings at 1440 x 1240 (full page) as the fixtures have it (the Standard book in use) and
 * with ?state=elite-book (the elite book in use, the trainer on the Standard book), into review/scratch/ui/open1/, and
 * writes review/scratch/ui/open1/open1_checks.out: the book rows inside the list and the list inside the window, no
 * row's text cut, the size and action columns aligned (pixel offsets), the elite row's note inside its row, the
 * trainer line only with the elite book, the credit line word for word, no horizontal scroll; then pixel diffs of the
 * default shot against review/scratch/ui/settings/settings-app.png as committed, and of the elite shot against the
 * default one.
 *
 *   cd desktop && node harness/open1Checks.ts
 */
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import { chromium, type Page } from 'playwright'
import { pixelDiff } from './pixels.ts'

const here = dirname(fileURLToPath(import.meta.url))
const repo = resolve(here, '..', '..')
const out = process.env.ZUGZWANG_OPEN1_OUT ? resolve(process.env.ZUGZWANG_OPEN1_OUT) : resolve(repo, 'review', 'scratch', 'ui', 'open1')
mkdirSync(out, { recursive: true })
const CREDIT = "Opening book built from the Lichess Elite Database by nikonoel (database.nikonoel.fr), from Lichess's CC0 game database."
const port = Number(process.env.ZUGZWANG_HARNESS_PORT ?? 5261)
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
const SIZE = { width: 1440, height: 1240 }
const ACCOUNT = { 'zugzwang-accounts': JSON.stringify({ chesscom: 'alice', lichess: '' }) }

async function open(path: string): Promise<Page> {
  const ctx = await browser.newContext({ viewport: SIZE, deviceScaleFactor: 1 })
  await ctx.addInitScript((s) => { for (const [k, v] of Object.entries(s)) localStorage.setItem(k, v) }, ACCOUNT)
  const page = await ctx.newPage()
  await page.goto(base + path)
  await page.locator('ul.books li').first().waitFor()
  await page.waitForTimeout(600)
  return page
}

const shots: Record<string, string> = {}
for (const [name, path, elite] of [['settings', '/?screen=settings', false], ['settings-elite', '/?screen=settings&state=elite-book', true]] as const) {
  const page = await open(path)
  const m = await page.evaluate(() => {
    const r = (el: Element) => { const b = el.getBoundingClientRect(); return { l: Math.round(b.left), t: Math.round(b.top), r: Math.round(b.right), b: Math.round(b.bottom) } }
    const ul = document.querySelector('ul.books')!
    const lis = [...ul.querySelectorAll('li')]
    return {
      ul: r(ul),
      rows: lis.map((li) => ({
        box: r(li),
        label: li.querySelector('.label')?.textContent ?? '',
        what: r(li.querySelector('.what')!),
        whatCut: (li.querySelector('.what') as HTMLElement).scrollWidth > (li.querySelector('.what') as HTMLElement).clientWidth,
        size: r(li.querySelector('.size')!),
        act: r(li.querySelector('.act')!),
        note: li.querySelector('.note') ? r(li.querySelector('.note')!) : null,
        radio: r(li.querySelector('.radio')!),
        noteText: li.querySelector('.note')?.textContent ?? null,
      })),
      quiet: [...ul.parentElement!.querySelectorAll(':scope > p.quiet')].map((p) => p.textContent?.trim() ?? ''),
      credit: [...document.querySelectorAll('p.quiet')].map((p) => (p.textContent ?? '').replace(/\s+/g, ' ').trim()).filter((t) => t.includes('nikonoel')),
      hscroll: document.scrollingElement!.scrollWidth > window.innerWidth,
      winW: window.innerWidth,
    }
  })
  const inside = (a: { l: number; t: number; r: number; b: number }, b: typeof a) => a.l >= b.l && a.r <= b.r && a.t >= b.t && a.b <= b.b
  check(m.rows.length === (elite ? 4 : 3), `${name}: ${m.rows.length} book rows (${m.rows.map((x) => x.label).join(', ')})`)
  check(m.rows.every((x) => inside(x.box, m.ul)), `${name}: every row inside the list ${JSON.stringify(m.ul)}`)
  check(m.ul.l >= 0 && m.ul.r <= m.winW, `${name}: the list inside the window (${m.ul.l}..${m.ul.r} of ${m.winW})`)
  check(m.rows.every((x) => !x.whatCut), `${name}: no row's name, floor or note cut (scrollWidth <= clientWidth)`)
  const sr = [...new Set(m.rows.map((x) => x.size.r))], ar = [...new Set(m.rows.map((x) => x.act.r))], wl = [...new Set(m.rows.map((x) => x.what.l))]
  check(sr.length === 1, `${name}: size column right edges, one for every row (before OPEN-1 C they were [1034, 958], a 76 px spread: each row was its own grid) ${JSON.stringify(sr)} (spread ${Math.max(...sr) - Math.min(...sr)} px)`)
  check(ar.length === 1, `${name}: action column right edges ${JSON.stringify(ar)} (spread ${Math.max(...ar) - Math.min(...ar)} px)`)
  check(wl.length === 1 && wl[0] === 571, `${name}: name column left edges (571 before OPEN-1) ${JSON.stringify(wl)} (spread ${Math.max(...wl) - Math.min(...wl)} px)`)
  const gaps = [...new Set(m.rows.map((x) => x.what.l - x.radio.r))], pads = [...new Set(m.rows.map((x) => x.radio.l - x.box.l))]
  check(gaps.length === 1 && gaps[0] === 14, `${name}: radio to name gap ${JSON.stringify(gaps)} px (14: the 12px radio in its 14px column, then --space-4, as before OPEN-1)`)
  check(pads.length === 1 && pads[0] === 12, `${name}: row padding to the radio ${JSON.stringify(pads)} px (12, as before)`)
  const noted = m.rows.filter((x) => x.note)
  if (elite) {
    const e = m.rows.find((x) => x.label === 'Elite')
    check(!!e?.note && inside(e.note, e.box), `${name}: the Elite row's note inside its row (note ${JSON.stringify(e?.note)}, row ${JSON.stringify(e?.box)})`)
    check(!!e?.note && e.note.r <= e.size.l, `${name}: the note clear of the size column (note right ${e?.note?.r}, size left ${e?.size.l})`)
    check(noted.length === 1, `${name}: one row with a note (${noted.length})`)
    check(m.quiet.includes('The opening trainer keeps the lines of the Standard book.'), `${name}: the trainer line: ${JSON.stringify(m.quiet)}`)
  } else {
    check(noted.length === 0, `${name}: no row with a note (${noted.length})`)
    check(!m.quiet.some((q) => q.includes('opening trainer keeps')), `${name}: no trainer line: ${JSON.stringify(m.quiet)}`)
  }
  check(m.credit.length === 1 && m.credit[0] === CREDIT, `${name}: the credit line word for word: ${JSON.stringify(m.credit)}`)
  check(!m.hscroll, `${name}: no horizontal scroll`)
  const png = resolve(out, `${name}-app.png`)
  await page.screenshot({ path: png, fullPage: true })
  shots[name] = png
  if (!elite) {
    // the credit line, scrolled into view (Settings scrolls inside its panel, so the full-page shot ends at the window)
    const credit = page.locator('p.quiet', { hasText: 'nikonoel' })
    await credit.scrollIntoViewIfNeeded()
    await page.waitForTimeout(200)
    const cb = await credit.boundingBox()
    check(!!cb && cb.y >= 0 && cb.y + cb.height <= SIZE.height, `${name}: the credit line in the window once scrolled to (${JSON.stringify(cb && { y: Math.round(cb.y), h: Math.round(cb.height) })})`)
    await page.screenshot({ path: resolve(out, 'settings-about-app.png') })
  }
  await page.context().close()
}

const dp = await (await browser.newContext()).newPage()
const b64 = (p: string) => readFileSync(p).toString('base64')
const fmt = (r: Awaited<ReturnType<typeof pixelDiff>>) => `${r.size}; ${(r.share * 100).toFixed(3)} % of pixels changed; ${r.nRegions} changed regions; largest ${JSON.stringify(r.regions.slice(0, 3))}`
lines.push('')
lines.push(`pixel diff 1: settings-app.png against review/scratch/ui/settings/settings-app.png (as committed): ${fmt(await pixelDiff(dp, b64(resolve(repo, 'review/scratch/ui/settings/settings-app.png')), b64(shots['settings'])))}`)
const mainShot = process.env.ZUGZWANG_OPEN1_MAIN_SHOT
if (mainShot) lines.push(`pixel diff 1b: settings-app.png against main's Settings shot (${mainShot}): ${fmt(await pixelDiff(dp, b64(resolve(mainShot)), b64(shots['settings'])))}`)
lines.push(`pixel diff 2: settings-elite-app.png against settings-app.png (this run): ${fmt(await pixelDiff(dp, b64(shots['settings']), b64(shots['settings-elite'])))}`)
lines.push('')
lines.push(`${fails} failed`)
writeFileSync(resolve(out, 'open1_checks.out'), `# OPEN-1 C, ${new Date().toISOString().slice(0, 10)}: node harness/open1Checks.ts (Chromium)\n` + lines.join('\n') + '\n')
console.log(lines.join('\n'))
await browser.close()
await server.close()
process.exit(fails ? 1 : 0)
