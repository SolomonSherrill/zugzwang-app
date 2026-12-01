/**
 * OPEN-3 D: screenshots and layout checks by code for the opening descriptions (DESIGN.md "OPEN-3" D; the zugzwang-run skill's
 * section 4), with the harness's test bundle (?descriptions=test, harness/open3Harness.ts: the Ruy Lopez approved, the
 * Scandinavian Defense approved and edited, the Queen's Gambit Declined not approved). At 1440 x 940 into
 * review/scratch/ui/open3/ (Chromium) or review/scratch/ui/open3/webkit/ (ZUGZWANG_HARNESS_BROWSER=webkit):
 *   o3-opening.png      the Ruy Lopez as White, the Berlin selected (as TRAINER-2's t2-opening), its description under the name
 *   o3-adapted.png      the Scandinavian Defense: the edited description, "Adapted from Wikipedia"
 *   o3-unapproved.png   the Queen's Gambit Declined: not approved, nothing shown, the figures as they were
 *   o3-analysis.png     Analysis after 1.e4 d5 2.exd5: the one line under the explorer, with "more"
 *   o3-analysis-none.png the same board with nothing approved: no line
 * DOM checks (nothing outside its column, no sideways overflow, the description's edges in line with the column's sections,
 * the explorer's line one line high) into open3_checks.out, and pixel diffs: o3-opening against TRAINER-2's t2-opening (as
 * committed), o3-analysis against o3-analysis-none.
 *
 *   cd desktop && node harness/open3Shots.ts
 *   cd desktop && ZUGZWANG_HARNESS_BROWSER=webkit ZUGZWANG_HARNESS_PORT=5270 node harness/open3Shots.ts
 */
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import { chromium, type Page } from 'playwright'
import { harnessBrowser, harnessBrowserName } from './browser.ts'
import { pixelDiff } from './pixels.ts'

const here = dirname(fileURLToPath(import.meta.url))
const repo = resolve(here, '..', '..')
const out = resolve(repo, 'review', 'scratch', 'ui', 'open3', ...(harnessBrowserName === 'webkit' ? ['webkit'] : []))
mkdirSync(out, { recursive: true })
const port = Number(process.env.ZUGZWANG_HARNESS_PORT ?? 5269)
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
const SIZE = { width: 1440, height: 940 }
const TRAINER = 'aside[aria-label="Trainer"]'
const ROWS = '.sec, .desc .txt, .desc .credit, .lines button, .next, .mvs, .foot button'

async function clickSquare(page: Page, sq: string) {
  const box = (await page.locator('cg-board:visible').first().boundingBox())!
  const s = box.width / 8
  await page.mouse.click(box.x + (sq.charCodeAt(0) - 97 + 0.5) * s, box.y + (7 - (Number(sq[1]) - 1) + 0.5) * s)
}
async function move(page: Page, uci: string) {
  await clickSquare(page, uci.slice(0, 2))
  await page.waitForTimeout(120)
  await clickSquare(page, uci.slice(2, 4))
  await page.waitForTimeout(300)
}
/** Layout by code: boxes outside their column or the window, and sideways overflow, as figures. */
async function layout(page: Page, column: string, items: string) {
  return page.evaluate(
    ([column, items]) => {
      const out: string[] = []
      const col = document.querySelector(column)
      if (!col) return [`no ${column}`]
      const c = col.getBoundingClientRect()
      for (const el of document.querySelectorAll<HTMLElement>(`${column} :is(${items})`)) {
        const r = el.getBoundingClientRect()
        if (!r.width) continue
        if (r.left < c.left - 0.5 || r.right > c.right + 0.5)
          out.push(`${el.className.split(' ')[0] || el.tagName} [${Math.round(r.left)}, ${Math.round(r.right)}] outside ${column} [${Math.round(c.left)}, ${Math.round(c.right)}]`)
        if (el.scrollWidth > el.clientWidth + 1 && getComputedStyle(el).textOverflow !== 'ellipsis')
          out.push(`${el.className.split(' ')[0] || el.tagName}: scrollWidth ${el.scrollWidth} > clientWidth ${el.clientWidth}`)
      }
      if (document.scrollingElement!.scrollWidth > window.innerWidth) out.push(`page scrollWidth ${document.scrollingElement!.scrollWidth} > ${window.innerWidth}`)
      return out
    },
    [column, items],
  )
}
const shots: Record<string, string> = {}
async function shoot(page: Page, name: string, column: string, items: string) {
  await page.waitForTimeout(600)
  await page.evaluate(() => document.querySelectorAll<HTMLElement>('*').forEach((e) => { if (e.scrollTop) e.scrollTop = 0 }))
  await page.mouse.move(2, 930)
  const bad = await layout(page, column, items)
  check(bad.length === 0, `${name}: nothing outside ${column}, no sideways overflow${bad.length ? ': ' + bad.join('; ') : ''}`)
  const png = resolve(out, `${name}.png`)
  await page.screenshot({ path: png })
  shots[name] = png
}
async function newPage() {
  const ctx = await browser.newContext({ viewport: SIZE, deviceScaleFactor: 1 })
  return ctx.newPage()
}
const edges = (page: Page, a: string, b: string) =>
  page.evaluate(([a, b]) => {
    const x = document.querySelector(a)!.getBoundingClientRect(), y = document.querySelector(b)!.getBoundingClientRect()
    return { left: Math.round(x.left - y.left), right: Math.round(x.right - y.right), gap: Math.round(y.top - x.bottom) }
  }, [a, b])
async function optionsInView(page: Page, name: string) {
  const o = await page.locator('.sec.opts .more-opts').last().evaluate((e) => {
    const r = e.getBoundingClientRect(), s = e.closest('.scroll')!.getBoundingClientRect()
    return { bottom: Math.round(r.bottom), scroll: Math.round(s.bottom) }
  })
  note(`${name}: the last option, More options, ends at ${o.bottom} px; the panel at ${o.scroll} px (${o.bottom <= o.scroll ? 'in view' : `${o.bottom - o.scroll} px below, reached by scrolling`})`)
}

// 1. the Ruy Lopez as White, the Berlin selected, its description approved
{
  const page = await newPage()
  await page.goto(`${base}/?screen=trainer&state=trainer2&descriptions=test`)
  await page.getByRole('button', { name: /^Ruy Lopez/ }).first().click()
  await page.locator('[data-testid="opening-progress"]').waitFor()
  await page.locator('[data-testid="opening-description"]').waitFor()
  await page.locator('.lines button', { hasText: /^Berlin Defense/ }).first().click()
  const d = page.locator('[data-testid="opening-description"]')
  const t = (await d.locator('.txt').innerText()).trim()
  check(t.startsWith('The Ruy Lopez, also called the Spanish Opening'), `o3-opening: the text "${t.slice(0, 60)}…"`)
  const credit = await d.locator('a.credit').innerText()
  const href = (await d.locator('a.credit').getAttribute('href')) ?? ''
  check(credit === 'From Wikipedia' && /index\.php\?title=Ruy_Lopez&oldid=\d+$/.test(href), `o3-opening: the credit "${credit}" links to ${href}`)
  const e = await edges(page, '.sec.desc', '[data-testid="opening-progress"]')
  check(e.left === 0 && e.right === 0 && e.gap >= 0, `o3-opening: the description's edges in line with the progress section's (left ${e.left} px, right ${e.right} px), above it (gap ${e.gap} px)`)
  await optionsInView(page, 'o3-opening')
  await shoot(page, 'o3-opening', TRAINER, ROWS)
  await page.context().close()
}
// 2. the Scandinavian Defense: edited, "Adapted from Wikipedia"
{
  const page = await newPage()
  await page.goto(`${base}/?screen=trainer&state=open2&descriptions=test`)
  await page.getByRole('button', { name: /^Scandinavian Defense/ }).first().click()
  await page.locator('[data-testid="opening-description"]').waitFor()
  const credit = await page.locator('[data-testid="opening-description"] a.credit').innerText()
  check(credit === 'Adapted from Wikipedia', `o3-adapted: the credit "${credit}"`)
  await shoot(page, 'o3-adapted', TRAINER, ROWS)
  await page.context().close()
}
// 3. the Queen's Gambit Declined: not approved, nothing shown
{
  const page = await newPage()
  await page.goto(`${base}/?screen=trainer&state=trainer2&descriptions=test`)
  await page.getByRole('button', { name: /^Queen's Gambit Declined/ }).first().click()
  await page.locator('[data-testid="opening-progress"]').waitFor()
  await page.waitForTimeout(500)
  const n = await page.locator('[data-testid="opening-description"]').count()
  const w = await page.getByText(/Wikipedia/).count()
  check(n === 0 && w === 0, `o3-unapproved: no description (${n}), no "Wikipedia" on the page (${w})`)
  await shoot(page, 'o3-unapproved', TRAINER, ROWS)
  await page.context().close()
}
// 4. Analysis: 1.e4 d5 2.exd5, with and without an approved description
for (const [name, q] of [['o3-analysis', '&descriptions=test'], ['o3-analysis-none', '']] as const) {
  const page = await newPage()
  await page.goto(`${base}/?screen=analysis${q}`, { waitUntil: 'load' })
  await page.locator('cg-board:visible').first().waitFor()
  await page.waitForTimeout(400)
  for (const m of ['e2e4', 'd7d5', 'e4d5']) await move(page, m)
  await page.waitForTimeout(800)
  const line = page.locator('[data-testid="analysis-explorer"] [data-testid="explorer-description"]')
  if (name === 'o3-analysis') {
    await line.waitFor()
    const m = await line.evaluate((e) => {
      const r = e.getBoundingClientRect(), sec = e.closest('[data-testid="analysis-explorer"]')!.getBoundingClientRect()
      const t = e.querySelector('.txt') as HTMLElement
      const lh = parseFloat(getComputedStyle(t).lineHeight) || parseFloat(getComputedStyle(t).fontSize) * 1.4
      return { h: Math.round(r.height), lh: Math.round(lh), left: Math.round(r.left - sec.left), right: Math.round(sec.right - r.right), cut: t.scrollWidth > t.clientWidth, more: !!e.querySelector('.more') }
    })
    check(m.h <= Math.ceil(m.lh * 1.5), `o3-analysis: the explorer's line is one line (${m.h} px high, line height ${m.lh} px), the text cut to fit: ${m.cut}`)
    check(m.more, 'o3-analysis: "more" shown')
    const tbl = await page.evaluate(() => {
      const sec = document.querySelector('[data-testid="analysis-explorer"]')!.getBoundingClientRect()
      const all = [...document.querySelectorAll<HTMLElement>('[data-testid="analysis-explorer"] *')].find((e) => e.childNodes[0]?.nodeType === 3 && e.childNodes[0].textContent?.trim() === 'All')
      return all ? Math.round(all.getBoundingClientRect().left - sec.left) : null
    })
    check(tbl !== null && m.left === tbl, `o3-analysis: the line's left edge in line with the table's content ("All" at ${tbl} px, the line at ${m.left} px from the section's edge; right edge ${m.right} px in)`)
    check((await line.locator('a.credit').innerText()) === 'Adapted from Wikipedia', 'o3-analysis: the credit "Adapted from Wikipedia" (the Scandinavian, edited)')
  } else {
    check((await line.count()) === 0, 'o3-analysis-none: no line with nothing approved')
  }
  await shoot(page, name, '[data-testid="analysis-explorer"]', '[data-testid="explorer-description"], .txt, .credit, .more')
  await page.context().close()
}

if (harnessBrowserName !== 'webkit') {
  const mb = await chromium.launch({ headless: true })
  const mp = await mb.newPage({ viewport: SIZE, deviceScaleFactor: 1 })
  await mp.setContent('<body></body>')
  lines.push('')
  const pairs: [string, string, string][] = [
    ['o3-opening', resolve(repo, 'review', 'scratch', 'ui', 'trainer2', 't2-opening.png'), "review/scratch/ui/trainer2/t2-opening.png (TRAINER-2's, as committed)"],
    ['o3-analysis', shots['o3-analysis-none'], 'o3-analysis-none.png (the same board, nothing approved)'],
  ]
  for (const [name, before, label] of pairs) {
    const r = await pixelDiff(mp, readFileSync(before).toString('base64'), readFileSync(shots[name]).toString('base64'))
    lines.push(`pixel diff: ${name}.png against ${label}: ${r.size}; ${(r.share * 100).toFixed(3)} % of pixels changed; ${r.nRegions} changed regions; largest ${JSON.stringify(r.regions.slice(0, 3))}`)
  }
  await mb.close()
}
lines.push(`${fails} failed`)
writeFileSync(resolve(out, 'open3_checks.out'), `# OPEN-3 D, ${new Date().toISOString().slice(0, 10)}: node harness/open3Shots.ts, ${harnessBrowserName}, 1440 x 940, ?descriptions=test (harness/open3Harness.ts)\n` + lines.join('\n') + '\n')
console.log(lines.join('\n'))
await browser.close()
await server.close()
process.exit(fails ? 1 : 0)
