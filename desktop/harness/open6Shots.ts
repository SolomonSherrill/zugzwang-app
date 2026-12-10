/**
 * OPEN-6 C, G: screenshots and layout checks by code for Openings' two tabs (DESIGN.md "OPEN-6" C; the zugzwang-run skill's
 * section 4), with ?state=open6 (harness/open6Harness.ts: the sidecar's answers on a copy of the 30 Nov backup, the drawings'
 * state). At 1440 x 940 and the narrowest window the app allows, 1280 x 720, into review/scratch/ui/open6/ (Chromium) or
 * review/scratch/ui/open6/webkit/ (ZUGZWANG_HARNESS_BROWSER=webkit), each name ending -1440 or -1280:
 *   o6-repertoire   Your repertoire: the Ruy Lopez and the QGD as White, Due today, Not covered yet (O6Repertoire, P1Repertoire)
 *   o6-explore      Explore, Play as Black, sorted by Best score (O6Explore)
 *   o6-find         Explore after Find one on 1…c6 as White
 * DOM checks into open6_checks.out: nothing outside the viewport or its container sideways, no sideways overflow; the two
 * columns' tops in line; each card's Train button inside its card; Explore's grid columns and the cards' heights per row. Pixel
 * diff (Chromium): o6-repertoire-1440 against TRAINER-2's t2-lobby.png (the table it replaced). The drawings rendered at both
 * sizes into review/scratch/ui/open6/mockups/ for visual-check.
 *
 *   cd desktop && node harness/open6Shots.ts
 *   cd desktop && ZUGZWANG_HARNESS_BROWSER=webkit ZUGZWANG_HARNESS_PORT=5276 node harness/open6Shots.ts
 */
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import { chromium, type Page } from 'playwright'
import { harnessBrowser, harnessBrowserName } from './browser.ts'
import { pixelDiff } from './pixels.ts'

const here = dirname(fileURLToPath(import.meta.url))
const repo = resolve(here, '..', '..')
const out = resolve(repo, 'review', 'scratch', 'ui', 'open6', ...(harnessBrowserName === 'webkit' ? ['webkit'] : []))
mkdirSync(out, { recursive: true })
const port = Number(process.env.ZUGZWANG_HARNESS_PORT ?? 5275)
const server = await createServer({ configFile: resolve(here, '..', 'vite.harness.config.ts'), server: { port }, logLevel: 'silent' })
await server.listen()
const browser = await harnessBrowser.launch({ headless: true })
const base = `http://localhost:${port}`
const lines: string[] = []
let fails = 0
const check = (ok: boolean, what: string) => {
  lines.push(`${ok ? 'PASS' : 'FAIL'}  ${what}`)
  if (!ok) fails++
}
const note = (what: string) => lines.push(`      ${what}`)
const SIZES = [
  { width: 1440, height: 940 },
  { width: 1280, height: 720 },
]
const shots: Record<string, string> = {}

async function layout(page: Page): Promise<string[]> {
  return page.evaluate(() => {
    const bad: string[] = []
    const vw = window.innerWidth
    if (document.documentElement.scrollWidth > vw) bad.push(`page scrollWidth ${document.documentElement.scrollWidth} > ${vw}`)
    const main = document.querySelector('.fams main')!.getBoundingClientRect()
    for (const el of document.querySelectorAll<HTMLElement>('.fams main, .cols, .grid, .card, .gap, .bar, .due, .tabs'))
      if (el.scrollWidth > el.clientWidth + 1) bad.push(`${el.className.split(' ')[0]}: scrollWidth ${el.scrollWidth} > ${el.clientWidth}`)
    for (const el of document.querySelectorAll<HTMLElement>('.fams main :is(.card, .gap, .bar > *, .due, .gmore, .gh)')) {
      const r = el.getBoundingClientRect()
      if (r.width && (r.left < main.left - 0.5 || r.right > main.right + 0.5)) bad.push(`${el.className.split(' ')[0]}: [${r.left.toFixed(1)}, ${r.right.toFixed(1)}] outside main [${main.left}, ${main.right}]`)
    }
    for (const card of document.querySelectorAll<HTMLElement>('[data-testid="rep-card"]')) {
      const c = card.getBoundingClientRect()
      for (const b of card.querySelectorAll<HTMLElement>('.acts button')) {
        const r = b.getBoundingClientRect()
        if (r.right > c.right + 0.5 || r.left < c.left - 0.5) bad.push(`a card's button [${r.left}, ${r.right}] outside its card [${c.left}, ${c.right}]`)
      }
    }
    return bad
  })
}

for (const size of SIZES) {
  const sfx = `-${size.width}`
  const page = await browser.newPage({ viewport: size, deviceScaleFactor: 1 })
  await page.goto(`${base}/?screen=trainer&state=open6`)
  await page.getByTestId('repertoire').waitFor({ timeout: 15_000 })
  await page.waitForTimeout(400)
  lines.push(`\n## ${size.width} x ${size.height}`)
  let bad = await layout(page)
  check(!bad.length, `o6-repertoire${sfx}: nothing clipped or overflowing${bad.length ? ': ' + bad.join('; ') : ''}`)
  const tops = await page.evaluate(() => [...document.querySelectorAll('[data-testid^="col-"] .head')].map((h) => h.getBoundingClientRect().top))
  check(Math.abs(tops[0] - tops[1]) < 0.5, `o6-repertoire${sfx}: the two columns' headings in line (tops ${tops.map((t) => t.toFixed(1)).join(', ')})`)
  const h = await page.evaluate(() => ({ doc: document.querySelector('.fams')!.scrollHeight, view: window.innerHeight }))
  note(`o6-repertoire${sfx}: the screen's height ${h.doc} px in a ${h.view} px window${h.doc > h.view ? ' (it scrolls)' : ''}`)
  shots[`o6-repertoire${sfx}`] = resolve(out, `o6-repertoire${sfx}.png`)
  await page.screenshot({ path: shots[`o6-repertoire${sfx}`] })

  await page.getByTestId('tab-explore').click()
  await page.getByRole('radiogroup', { name: 'Play as' }).getByRole('radio', { name: 'Black' }).click()
  await page.getByRole('radiogroup', { name: 'Sort' }).getByRole('radio', { name: 'Best score' }).click()
  await page.waitForTimeout(400)
  bad = await layout(page)
  check(!bad.length, `o6-explore${sfx}: nothing clipped or overflowing${bad.length ? ': ' + bad.join('; ') : ''}`)
  const grid = await page.evaluate(() => {
    const cards = [...document.querySelectorAll<HTMLElement>('[data-testid="explore-card"]')].map((c) => c.getBoundingClientRect())
    const cols = new Set(cards.map((r) => Math.round(r.left))).size
    const rows = new Map<number, number[]>()
    for (const r of cards) rows.set(Math.round(r.top), [...(rows.get(Math.round(r.top)) ?? []), Math.round(r.height)])
    const uneven = [...rows.values()].filter((hs) => Math.max(...hs) - Math.min(...hs) > 1).length
    return { cols, width: Math.round(cards[0]?.width ?? 0), cards: cards.length, uneven }
  })
  check(grid.uneven === 0, `o6-explore${sfx}: ${grid.cols} columns of ${grid.width} px, ${grid.cards} cards; every row's cards one height (${grid.uneven} uneven rows)`)
  shots[`o6-explore${sfx}`] = resolve(out, `o6-explore${sfx}.png`)
  await page.screenshot({ path: shots[`o6-explore${sfx}`] })

  await page.getByTestId('tab-repertoire').click()
  await page.getByTestId('gaps-white').getByTestId('gap-row').nth(2).getByRole('button', { name: 'Find one' }).click()
  await page.waitForTimeout(300)
  bad = await layout(page)
  check(!bad.length, `o6-find${sfx}: nothing clipped or overflowing${bad.length ? ': ' + bad.join('; ') : ''}`)
  shots[`o6-find${sfx}`] = resolve(out, `o6-find${sfx}.png`)
  await page.screenshot({ path: shots[`o6-find${sfx}`] })
  await page.close()
}

if (harnessBrowserName !== 'webkit') {
  const mb = await chromium.launch({ headless: true })
  const mdir = resolve(repo, 'review', 'scratch', 'ui', 'open6', 'mockups')
  mkdirSync(mdir, { recursive: true })
  for (const [m, file] of [['O6Repertoire', 'openings6/O6Repertoire.html'], ['O6Explore', 'openings6/O6Explore.html'], ['P1Repertoire', 'purple/P1Repertoire.html']]) {
    const src = [resolve(repo, '.work', 'design', 'mockups', file), resolve(repo, '..', '..', '.work', 'design', 'mockups', file)].find((p) => existsSync(p)) ?? ''
    if (!existsSync(src)) continue
    for (const size of SIZES) {
      const mp = await mb.newPage({ viewport: size, deviceScaleFactor: 1 })
      await mp.goto('file://' + src)
      await mp.waitForTimeout(500)
      await mp.screenshot({ path: resolve(mdir, `${m}-${size.width}.png`) })
      await mp.close()
    }
  }
  const mp = await mb.newPage({ viewport: SIZES[0], deviceScaleFactor: 1 })
  await mp.setContent('<body></body>')
  lines.push('')
  const before = resolve(repo, 'review', 'scratch', 'ui', 'trainer2', 't2-lobby.png')
  if (existsSync(before)) {
    const r = await pixelDiff(mp, readFileSync(before).toString('base64'), readFileSync(shots['o6-repertoire-1440']).toString('base64'))
    lines.push(`pixel diff: o6-repertoire-1440.png against review/scratch/ui/trainer2/t2-lobby.png (the table it replaced): ${r.size}; ${(r.share * 100).toFixed(3)} % of pixels changed; ${r.nRegions} changed regions; largest ${JSON.stringify(r.regions.slice(0, 3))}`)
  }
  await mb.close()
}
lines.push(`${fails} failed`)
writeFileSync(resolve(out, 'open6_checks.out'), `# OPEN-6 C, ${new Date().toISOString().slice(0, 10)}: node harness/open6Shots.ts, ${harnessBrowserName}, 1440 x 940 and 1280 x 720, ?state=open6 (harness/open6Harness.ts)\n` + lines.join('\n') + '\n')
console.log(lines.join('\n'))
await browser.close()
await server.close()
process.exit(fails ? 1 : 0)
