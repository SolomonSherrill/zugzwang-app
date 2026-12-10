/**
 * COACH-3 F: screenshots and layout checks by code for Spar and Humanlike (COACH.md "COACH-3: the spec", F; the zugzwang-run
 * skill's section 4), in the browser harness (?spar=, sparHarness.ts; ?maia=, maiaHarness.ts). At 1440 x 940 and the narrowest
 * window the app allows, 1280 x 720, into review/scratch/ui/coach3/ (Chromium) or review/scratch/ui/coach3/webkit/
 * (ZUGZWANG_HARNESS_BROWSER=webkit), each name ending -1440 or -1280:
 *   c3-card            the Spar card on Coach, with Spar games played (C3Coach)
 *   c3-fallback        the card on a Mac that cannot run the model: Stockfish plays, saying why (C3Coach)
 *   c3-preparing       the first game's download on Play's panel, with Cancel the download
 *   c3-game            a game against the coach (C3Over's board and strips)
 *   c3-over            its end: the moments, the strength line, Open the report, Play again (C3Over)
 *   c3-humanlike       Play's panel with Humanlike chosen (C3Play)
 *   c3-humanlike-game  a game against Humanlike (C3Play's strips)
 *   c3-settings        Settings' humanlike model section, both models installed
 *   c3-report          a Spar game's report: "Set up by the coach"
 * DOM checks into coach3_checks.out: nothing outside the viewport or its container sideways, no sideways overflow, and the
 * accent rule (OPEN-6 E): every element in COACH-3's regions drawn in #8B8FF8 (text, fill, border) listed with its kind; the run
 * adds none of its own. Pixel diffs: Chromium against the shots before (Play's panel and game, review/scratch/ui/play/); WebKit
 * against Chromium's same shot. The drawings rendered at both sizes into review/scratch/ui/coach3/mockups/ for visual-check.
 *
 *   cd desktop && ZUGZWANG_HARNESS_PORT=5281 node harness/coach3Shots.ts
 *   cd desktop && ZUGZWANG_HARNESS_BROWSER=webkit ZUGZWANG_HARNESS_PORT=5282 node harness/coach3Shots.ts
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
const chromiumOut = resolve(repo, 'review', 'scratch', 'ui', 'coach3')
const out = harnessBrowserName === 'webkit' ? resolve(chromiumOut, 'webkit') : chromiumOut
mkdirSync(out, { recursive: true })
const port = Number(process.env.ZUGZWANG_HARNESS_PORT ?? 5281)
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

/** Clipping and sideways overflow inside the regions named (CSS selectors), and the page's own width. */
async function layout(page: Page, regions: string[]): Promise<string[]> {
  return page.evaluate((sels) => {
    const bad: string[] = []
    const vw = window.innerWidth
    if (document.documentElement.scrollWidth > vw) bad.push(`page scrollWidth ${document.documentElement.scrollWidth} > ${vw}`)
    for (const sel of sels) {
      const root = document.querySelector<HTMLElement>(sel)
      if (!root) { bad.push(`${sel}: not found`); continue }
      const box = root.getBoundingClientRect()
      if (box.right > vw + 0.5 || box.left < -0.5) bad.push(`${sel}: [${box.left.toFixed(1)}, ${box.right.toFixed(1)}] outside the viewport`)
      for (const n of [root, ...root.querySelectorAll<HTMLElement>('*')]) {
        const r = n.getBoundingClientRect()
        if (!r.width || !r.height) continue
        const cs = getComputedStyle(n)
        const name = `${n.tagName.toLowerCase()}${typeof n.className === 'string' && n.className ? '.' + n.className.split(' ')[0] : ''}`
        if (n.scrollWidth > n.clientWidth + 1 && n.clientWidth > 0 && cs.display !== 'inline' && cs.overflowX !== 'hidden' && cs.textOverflow !== 'ellipsis' && cs.overflowY !== 'auto')
          bad.push(`${sel} ${name}: scrollWidth ${n.scrollWidth} > ${n.clientWidth}`)
        if (n !== root && (r.left < box.left - 0.5 || r.right > box.right + 0.5))
          bad.push(`${sel} ${name}: [${r.left.toFixed(1)}, ${r.right.toFixed(1)}] outside [${box.left.toFixed(1)}, ${box.right.toFixed(1)}]`)
      }
    }
    return bad
  }, regions)
}

/** The accent rule (OPEN-6 E): what in the regions is drawn in #8B8FF8 (any alpha), the focus ring aside. */
async function accent(page: Page, regions: string[]): Promise<string[]> {
  return page.evaluate((sels) => {
    const hits: string[] = []
    const purple = /rgba?\(139,\s*143,\s*248/
    for (const sel of sels) {
      const root = document.querySelector<HTMLElement>(sel)
      if (!root) continue
      for (const n of [root, ...root.querySelectorAll<HTMLElement>('*')]) {
        const cs = getComputedStyle(n)
        const props = (['color', 'backgroundColor', 'borderTopColor', 'borderLeftColor', 'borderBottomColor', 'fill', 'stroke'] as const).filter((p) => purple.test(cs[p]) && (p !== 'color' || (n.textContent ?? '').trim()) && (!p.startsWith('border') || parseFloat(cs[(p.replace('Color', 'Width')) as 'borderTopWidth']) > 0))
        if (props.length) hits.push(`${sel} ${n.tagName.toLowerCase()}${typeof n.className === 'string' && n.className ? '.' + n.className.split(' ')[0] : ''} "${(n.textContent ?? '').trim().slice(0, 30)}": ${props.join(', ')}`)
      }
    }
    return hits
  }, regions)
}

async function shoot(page: Page, name: string, regions: string[]): Promise<void> {
  await page.waitForTimeout(400)
  await page.mouse.move(0, 0)
  const bad = await layout(page, regions)
  check(!bad.length, `${name}: nothing clipped or overflowing in ${regions.join(', ')}${bad.length ? ': ' + bad.join('; ') : ''}`)
  const hits = await accent(page, regions)
  note(`${name}: the accent (#8B8FF8) in ${regions.join(', ')}: ${hits.length ? hits.join('; ') : 'none'}`)
  shots[name] = resolve(out, `${name}.png`)
  await page.screenshot({ path: shots[name] })
}

const card = '[data-testid="spar"]'
const game = 'aside[aria-label="Game"]'
const setup = 'aside[aria-label="New game"]'
for (const size of SIZES) {
  const sfx = `-${size.width}`
  lines.push(`\n## ${size.width} x ${size.height}`)
  const open = async (q: string) => {
    const page = await browser.newPage({ viewport: size, deviceScaleFactor: 1 })
    await page.goto(`${base}/?${q}`)
    return page
  }
  // the card, games played
  let page = await open('screen=coach&maia=installed&spar=games')
  await page.getByTestId('spar-strength').filter({ hasText: '≈' }).waitFor({ timeout: 15_000 })
  await page.locator(card).scrollIntoViewIfNeeded()
  const tracks = await page.locator(card).locator('.row .seg, .row .aims').evaluateAll((els) => els.map((e) => { const r = e.getBoundingClientRect(); return [Math.round(r.left), Math.round(r.right), Math.round(r.height)] }))
  check(tracks.length === 4 && tracks.every((t) => Math.abs(t[0] - tracks[0][0]) <= 1 && Math.abs(t[1] - tracks[0][1]) <= 1), `c3-card${sfx}: Aim at, Time, Colour and Strength fill one width (C3Coach): ${tracks.map((t) => `[${t[0]}, ${t[1]}] ${t[2]} px high`).join('; ')}`)
  const btn = await page.locator(card).locator('.startbtn').evaluate((b) => { const r = b.getBoundingClientRect(); const p = b.closest('.card')!.getBoundingClientRect(); return { l: r.left - p.left, r: p.right - r.right } })
  check(Math.abs(btn.l - btn.r) <= 1, `c3-card${sfx}: Start a game across the card (${btn.l.toFixed(1)} px from its left, ${btn.r.toFixed(1)} px from its right)`)
  await shoot(page, `c3-card${sfx}`, [card])
  // the game and its end
  await page.locator(card).getByRole('button', { name: /^Start a game/ }).click()
  await page.locator(game).getByRole('button', { name: 'Resign' }).waitFor({ timeout: 15_000 })
  await page.waitForTimeout(600)
  await shoot(page, `c3-game${sfx}`, [game, '.strip'])
  await page.locator(game).getByRole('button', { name: 'Resign' }).click()
  await page.locator(game).getByRole('button', { name: 'Confirm resign' }).click()
  await page.getByTestId('spar-end').waitFor()
  await shoot(page, `c3-over${sfx}`, [game])
  await page.close()
  // the fallback card
  page = await open('screen=coach&maia=unavailable&spar=games')
  await page.getByTestId('spar-strength').filter({ hasText: '≈' }).waitFor({ timeout: 15_000 })
  await page.locator(card).scrollIntoViewIfNeeded()
  const fb = (await page.locator(card).locator('.go').textContent()) ?? ''
  check(/Stockfish plays this game in the humanlike model's place/.test(fb), `c3-fallback${sfx}: the card says Stockfish plays and why ("${fb.replace(/\s+/g, ' ').trim().slice(0, 160)}")`)
  const cut = await page.getByTestId('spar-card-fallback').evaluate((e) => ({ s: e.scrollWidth, c: e.clientWidth, h: e.getBoundingClientRect().height }))
  check(cut.s <= cut.c + 1, `c3-fallback${sfx}: the fallback line is whole (scrollWidth ${cut.s}, clientWidth ${cut.c}, ${cut.h.toFixed(0)} px high)`)
  await shoot(page, `c3-fallback${sfx}`, [card])
  await page.close()
  // the first game's download on Play's panel
  page = await open('screen=coach&maia=none')
  await page.getByTestId('spar-strength').filter({ hasText: '≈' }).waitFor({ timeout: 15_000 })
  await page.locator(card).getByRole('button', { name: /^Start a game/ }).click()
  await page.getByTestId('spar-preparing').waitFor({ timeout: 15_000 })
  await shoot(page, `c3-preparing${sfx}`, ['[data-testid="spar-preparing"]'])
  await page.close()
  // Humanlike on Play: the panel, then a game
  page = await open('screen=play&maia=installed')
  await page.locator(setup).getByRole('radiogroup', { name: 'Opponent' }).waitFor({ timeout: 15_000 })
  await page.locator(setup).getByRole('radio', { name: 'Humanlike' }).click()
  await page.locator(setup).getByTestId('humanlike-strength').filter({ hasText: /≈|Maia/ }).waitFor()
  await shoot(page, `c3-humanlike${sfx}`, [setup, '.strip'])
  await page.locator(setup).getByRole('button', { name: /^Start the game/ }).click()
  await page.locator(game).getByRole('button', { name: 'Resign' }).waitFor({ timeout: 15_000 })
  await page.waitForTimeout(600)
  await shoot(page, `c3-humanlike-game${sfx}`, [game, '.strip'])
  await page.close()
  // Settings' model section
  page = await open('screen=settings&maia=both')
  const sec = page.locator('ul[aria-label="Humanlike models"]')   // the loaded list, not the "Reading" placeholder it replaces
  await sec.waitFor({ timeout: 15_000 })
  await sec.scrollIntoViewIfNeeded()
  await shoot(page, `c3-settings${sfx}`, ['[data-section="maia"]'])
  await page.close()
  // a Spar game's report
  page = await open('screen=review&game=main&spar=report')
  await page.getByTestId('report-spar').waitFor({ timeout: 15_000 }).catch(async () => {
    await page.getByRole('tab', { name: /Report/ }).click().catch(() => {})
    await page.getByTestId('report-spar').waitFor({ timeout: 15_000 })
  })
  await page.getByTestId('report-spar').scrollIntoViewIfNeeded()
  await shoot(page, `c3-report${sfx}`, ['[data-testid="report-spar"]'])
  await page.close()
}

// the accent check's control: Openings (OPEN-6 C) already draws its progress in the token, so the check must find it there
{
  const page = await browser.newPage({ viewport: SIZES[0], deviceScaleFactor: 1 })
  await page.goto(`${base}/?screen=trainer&state=open6`)
  await page.getByTestId('repertoire').waitFor({ timeout: 15_000 })
  await page.waitForTimeout(400)
  const hits = await accent(page, ['.fams main'])
  check(hits.length > 0, `the accent check's control: Openings' repertoire (?state=open6) has ${hits.length} elements in #8B8FF8 (first: ${hits.slice(0, 2).join('; ')})`)
  await page.close()
}
const mb = await chromium.launch({ headless: true })
const dp = await mb.newPage({ viewport: SIZES[0], deviceScaleFactor: 1 })
await dp.setContent('<body></body>')
lines.push('')
const diff = async (a: string, b: string, what: string) => {
  if (!existsSync(a) || !existsSync(b)) return lines.push(`pixel diff: ${what}: a file is missing`)
  const r = await pixelDiff(dp, readFileSync(a).toString('base64'), readFileSync(b).toString('base64'))
  lines.push(`pixel diff: ${what}: ${r.size}; ${(r.share * 100).toFixed(3)} % of pixels changed; ${r.nRegions} changed regions; largest ${JSON.stringify(r.regions.slice(0, 3))}`)
}
if (harnessBrowserName !== 'webkit') {
  const mdir = resolve(chromiumOut, 'mockups')
  mkdirSync(mdir, { recursive: true })
  for (const m of ['C3Coach', 'C3Over', 'C3Play']) {
    const src = [resolve(repo, '.work', 'design', 'mockups', 'coach3', `${m}.html`), resolve(repo, '..', '..', '.work', 'design', 'mockups', 'coach3', `${m}.html`)].find((p) => existsSync(p)) ?? ''
    if (!src) { lines.push(`mockup ${m}: not found`); continue }
    for (const size of SIZES) {
      const mp = await mb.newPage({ viewport: size, deviceScaleFactor: 1 })
      await mp.goto('file://' + src)
      await mp.waitForTimeout(500)
      await mp.screenshot({ path: resolve(mdir, `${m}-${size.width}.png`) })
      await mp.close()
    }
  }
  await diff(shots['c3-card-1440'], shots['c3-fallback-1440'], 'c3-fallback-1440.png against c3-card-1440.png (the model installed vs unavailable)')
  const before = resolve(repo, 'review', 'scratch', 'ui', 'play')
  await diff(resolve(before, 'setup-app.png'), shots['c3-humanlike-1440'], 'c3-humanlike-1440.png against review/scratch/ui/play/setup-app.png (the panel before: Stockfish only)')
  await diff(resolve(before, 'game-app.png'), shots['c3-humanlike-game-1440'], 'c3-humanlike-game-1440.png against review/scratch/ui/play/game-app.png (a game before)')
} else {
  for (const name of Object.keys(shots)) await diff(resolve(chromiumOut, `${name}.png`), shots[name], `webkit/${name}.png against Chromium's ${name}.png`)
}
// ZUGZWANG_PREV_SHOTS=<dir>: each shot against the same shot taken before (a copy of the committed ones)
const prev = process.env.ZUGZWANG_PREV_SHOTS
if (prev) for (const name of Object.keys(shots)) await diff(resolve(prev, `${name}.png`), shots[name], `${name}.png against the shot before (${prev.split('/').slice(-2).join('/')})`)
await mb.close()
lines.push(`${fails} failed`)
writeFileSync(resolve(out, 'coach3_checks.out'), `# COACH-3 F, ${new Date().toISOString().slice(0, 10)}: node harness/coach3Shots.ts, ${harnessBrowserName}, 1440 x 940 and 1280 x 720, the harness's ?spar= and ?maia= (sparHarness.ts, maiaHarness.ts)\n` + lines.join('\n') + '\n')
console.log(lines.join('\n'))
await browser.close()
await server.close()
process.exit(fails ? 1 : 0)
