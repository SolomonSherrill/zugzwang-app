/**
 * OPEN-5 D: screenshots and layout checks by code for the descriptions folded to two lines with "more" and for Analysis's
 * linked opening name (DESIGN.md "OPEN-5" D; the zugzwang-run skill's section 4), with ?descriptions=open5
 * (harness/open3Harness.ts: the bundle as it will stand once reviewed, from its real texts). At 1440 x 940 and at the
 * narrowest window the app allows, 1280 x 720 (tauri.conf.json minWidth, minHeight), into review/scratch/ui/open5/ (Chromium)
 * or review/scratch/ui/open5/webkit/ (ZUGZWANG_HARNESS_BROWSER=webkit), each name ending -1440 or -1280:
 *   o5-folded      the Ruy Lopez as White, the Berlin selected: its approved short text (long), two lines ending "… more · credit"
 *   o5-expanded    the same after "more": the whole text ending with its credit's link, then "less"
 *   o5-short       the Scandinavian Defense: an edited text that fits in two lines, "Adapted from Wikipedia", no "more"
 *   o5-borrowed    the Danish Gambit Accepted: its parent's paragraph, "From Wikipedia's article on the Danish Gambit"
 *   o5-analysis    Analysis after 1.e4 d5 2.exd5: no description; the opening's name under the explorer, a link to its page
 * DOM checks into open5_checks.out: nothing outside its column, no sideways overflow; the folded text two lines high; "… more
 * · credit" at the second line's end, inside the panel; the description's edges in line with its section's; the options in view while folded
 * (against the same page with no description); the name's left edge in line with the explorer table's content. Pixel diffs
 * (Chromium): o5-folded-1440 against OPEN-3's o3-opening.png, o5-analysis-1440 against OPEN-3's o3-analysis-none.png. The
 * mockups (T2Opening, A1Explore) rendered at both sizes into review/scratch/ui/open5/mockups/ for visual-check.
 *
 *   cd desktop && node harness/open5Shots.ts
 *   cd desktop && ZUGZWANG_HARNESS_BROWSER=webkit ZUGZWANG_HARNESS_PORT=5272 node harness/open5Shots.ts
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
const out = resolve(repo, 'review', 'scratch', 'ui', 'open5', ...(harnessBrowserName === 'webkit' ? ['webkit'] : []))
mkdirSync(out, { recursive: true })
const port = Number(process.env.ZUGZWANG_HARNESS_PORT ?? 5271)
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
const TRAINER = 'aside[aria-label="Trainer"]'
const ROWS = '.sec, .desc-box, .desc-box .txt, .desc-box .tail, .lines button, .mvs, .foot button'
const DESC = '[data-testid="opening-description"]'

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
  await page.mouse.move(2, 700)
  const bad = await layout(page, column, items)
  check(bad.length === 0, `${name}: nothing outside ${column}, no sideways overflow${bad.length ? ': ' + bad.join('; ') : ''}`)
  const png = resolve(out, `${name}.png`)
  await page.screenshot({ path: png })
  shots[name] = png
}
async function newPage(size: { width: number; height: number }) {
  const ctx = await browser.newContext({ viewport: size, deviceScaleFactor: 1 })
  return ctx.newPage()
}
const edges = (page: Page, a: string, b: string) =>
  page.evaluate(([a, b]) => {
    const x = document.querySelector(a)!.getBoundingClientRect(), y = document.querySelector(b)!.getBoundingClientRect()
    return { left: Math.round(x.left - y.left), right: Math.round(x.right - y.right), gap: Math.round(y.top - x.bottom) }
  }, [a, b])
/** where the last option (More options) ends against the panel's bottom */
const optionsAt = (page: Page) =>
  page.locator('.sec.opts .more-opts').last().evaluate((e) => {
    const r = e.getBoundingClientRect(), s = e.closest('.scroll')!.getBoundingClientRect()
    return { bottom: Math.round(r.bottom), panel: Math.round(s.bottom) }
  })
/** the folded text's lines, whether it runs past them, and the credit inside the panel */
const foldedAt = (page: Page) =>
  page.locator(DESC).evaluate((d) => {
    const t = d.querySelector('.txt') as HTMLElement
    const lh = parseFloat(getComputedStyle(t).lineHeight)
    const cr = d.querySelector('a.credit')!.getBoundingClientRect(), sc = d.closest('.scroll')!.getBoundingClientRect()
    return { lines: Math.round(t.getBoundingClientRect().height / lh), lh, over: t.scrollHeight > t.clientHeight + 1, more: !!d.querySelector('.more'),
      creditIn: cr.top >= sc.top && cr.bottom <= sc.bottom && cr.left >= sc.left && cr.right <= sc.right, height: Math.round(d.getBoundingClientRect().height) }
  })
async function openFamily(page: Page, family: RegExp, line?: RegExp) {
  await page.getByRole('button', { name: family }).first().click()
  await page.locator(`${TRAINER} .scroll`).first().waitFor()
  if (line) await page.locator('.lines button', { hasText: line }).first().click()
}

for (const size of SIZES) {
  const w = size.width
  // the same page with no description: where the options end without one
  let bare: { bottom: number; panel: number } | null = null
  {
    const page = await newPage(size)
    await page.goto(`${base}/?screen=trainer&state=trainer2`)
    await openFamily(page, /^Ruy Lopez/, /^Berlin Defense/)
    await page.locator('[data-testid="opening-progress"]').waitFor()
    await page.waitForTimeout(500)
    bare = await optionsAt(page)
    await page.context().close()
  }
  // 1, 2. the Ruy Lopez: folded, then expanded
  {
    const page = await newPage(size)
    await page.goto(`${base}/?screen=trainer&state=trainer2&descriptions=open5`)
    await openFamily(page, /^Ruy Lopez/, /^Berlin Defense/)
    await page.locator(DESC).waitFor()
    await page.waitForTimeout(300)
    const f = await foldedAt(page)
    check(f.lines === 2 && f.over && f.more, `o5-folded-${w}: the text two lines high (${f.lines} lines of ${f.lh} px), running past them: ${f.over}, "more" shown: ${f.more}`)
    check(f.creditIn, `o5-folded-${w}: the credit "${await page.locator(`${DESC} a.credit`).innerText()}" inside the panel`)
    const e = await edges(page, '[data-testid="opening-progress"] .otop', '.desc.in')
    const e2 = await edges(page, '.desc.in', '[data-testid="opening-progress"] .headline')
    check(e.left === 0 && e.right === 0 && e.gap >= 0 && e2.left === 0 && e2.gap >= 0, `o5-folded-${w}: the description under the name line, its edges in line with it (left ${e.left} px, right ${e.right} px, gap ${e.gap} px) and with the headline below (left ${e2.left} px, gap ${e2.gap} px)`)
    const tl = await page.locator(DESC).evaluate((d) => {
      const t = d.querySelector('.txt')!.getBoundingClientRect(), c = d.querySelector('.tail')!.getBoundingClientRect()
      return { inside: c.top >= t.top && c.bottom <= t.bottom + 0.5, right: Math.round(t.right - c.right), line2: c.top >= t.top + (t.height / 2) - 1 }
    })
    check(tl.inside && Math.abs(tl.right) <= 1 && tl.line2, `o5-folded-${w}: "… more · credit" at the end of the second line (inside the text's box: ${tl.inside}, right edge ${tl.right} px from the text's, on line 2: ${tl.line2})`)
    const o = await optionsAt(page)
    const inView = o.bottom <= o.panel
    const bareIn = bare!.bottom <= bare!.panel
    if (!inView && !bareIn) note(`NOT IN VIEW, as without a description (the report's Gaps): o5-folded-${w}: the options while folded: More options ends at ${o.bottom} px, the panel at ${o.panel} px (${o.bottom - o.panel} px below); with no description ${bare!.bottom} px (${bare!.bottom - bare!.panel} px below)`)
    else check(inView, `o5-folded-${w}: the options while folded: More options ends at ${o.bottom} px, the panel at ${o.panel} px (${inView ? 'in view' : `${o.bottom - o.panel} px below`}); with no description ${bare!.bottom} px (${bareIn ? 'in view' : `${bare!.bottom - bare!.panel} px below`}); the folded description takes ${f.height} px`)
    await shoot(page, `o5-folded-${w}`, TRAINER, ROWS)
    await page.locator(`${DESC} .more`).click()
    await page.waitForTimeout(200)
    const x = await page.locator(DESC).evaluate((d) => ({ state: d.getAttribute('data-state'), endsWithLink: (() => { const k = [...d.querySelector('p.txt')!.children]; return !!(k.at(-1)?.classList.contains('more') && k.at(-3)?.classList.contains('credit')) })(), lines: Math.round(d.querySelector('p.txt')!.getBoundingClientRect().height / parseFloat(getComputedStyle(d.querySelector('p.txt')!).lineHeight)) }))
    check(x.state === 'expanded' && x.endsWithLink, `o5-expanded-${w}: expanded in place (${x.lines} lines), the text ending with its credit's link, then "· less"`)
    const o2 = await optionsAt(page)
    note(`o5-expanded-${w}: More options ends at ${o2.bottom} px, the panel at ${o2.panel} px (${o2.bottom <= o2.panel ? 'in view' : `${o2.bottom - o2.panel} px below, reached by scrolling`})`)
    await shoot(page, `o5-expanded-${w}`, TRAINER, ROWS)
    await page.context().close()
  }
  // 3. the Scandinavian Defense: edited, fits: no "more"
  {
    const page = await newPage(size)
    await page.goto(`${base}/?screen=trainer&state=open2&descriptions=open5`)
    await openFamily(page, /^Scandinavian Defense/)
    await page.locator(DESC).waitFor()
    await page.waitForTimeout(300)
    const f = await foldedAt(page)
    const credit = await page.locator(`${DESC} a.credit`).innerText()
    check(!f.over && !f.more && credit === 'Adapted from Wikipedia', `o5-short-${w}: fits (${f.lines} line${f.lines === 1 ? '' : 's'}), no "more": ${!f.more}, the credit "${credit}"`)
    await shoot(page, `o5-short-${w}`, TRAINER, ROWS)
    await page.context().close()
  }
  // 4. the Danish Gambit Accepted: borrowed
  {
    const page = await newPage(size)
    await page.goto(`${base}/?screen=trainer&state=trainer2&descriptions=open5`)
    await openFamily(page, /^Danish Gambit Accepted/)
    await page.locator(DESC).waitFor()
    await page.waitForTimeout(300)
    const f = await foldedAt(page)
    const credit = await page.locator(`${DESC} a.credit`).innerText()
    const cut = await page.locator(`${DESC} .tail a.credit`).evaluate((a) => a.scrollWidth > a.clientWidth + 1)
    check(f.lines === 2 && f.more && credit === "From Wikipedia's article on the Danish Gambit" && !cut, `o5-borrowed-${w}: two lines and "more", the credit "${credit}" whole (not cut: ${!cut})`)
    await shoot(page, `o5-borrowed-${w}`, TRAINER, ROWS)
    await page.context().close()
  }
  // 5. Analysis: the opening's name, a link to its page
  {
    const page = await newPage(size)
    await page.goto(`${base}/?screen=analysis&descriptions=open5`, { waitUntil: 'load' })
    await page.locator('cg-board:visible').first().waitFor()
    await page.waitForTimeout(400)
    for (const m of ['e2e4', 'd7d5', 'e4d5']) await move(page, m)
    const name = page.locator('[data-testid="analysis-explorer"] [data-testid="explorer-opening"]')
    await name.waitFor()
    const m = await name.evaluate((e) => {
      const r = e.getBoundingClientRect(), sec = e.closest('[data-testid="analysis-explorer"]')!.getBoundingClientRect()
      const b = e.querySelector('button') as HTMLElement
      const all = [...document.querySelectorAll<HTMLElement>('[data-testid="analysis-explorer"] *')].find((x) => x.childNodes[0]?.nodeType === 3 && x.childNodes[0].textContent?.trim() === 'All')
      return { text: b?.innerText, h: Math.round(r.height), left: Math.round(b.getBoundingClientRect().left - sec.left), all: all ? Math.round(all.getBoundingClientRect().left - sec.left) : null }
    })
    const n = await page.locator('[data-testid="analysis-explorer"]').getByText(/Wikipedia/).count()
    check(m.text === 'Scandinavian Defense' && n === 0, `o5-analysis-${w}: the name "${m.text}" as a link (${m.h} px high), no description or "Wikipedia" in the explorer (${n})`)
    check(m.all !== null && Math.abs(m.left - m.all) <= 1, `o5-analysis-${w}: the name's left edge in line with the table's content ("All" at ${m.all} px, the name at ${m.left} px from the section's edge)`)
    await shoot(page, `o5-analysis-${w}`, '[data-testid="analysis-explorer"]', '[data-testid="explorer-opening"], .oplink')
    await page.context().close()
  }
}

if (harnessBrowserName !== 'webkit') {
  const mb = await chromium.launch({ headless: true })
  // the mockups at both sizes, for visual-check
  const mdir = resolve(repo, 'review', 'scratch', 'ui', 'open5', 'mockups')
  mkdirSync(mdir, { recursive: true })
  for (const [m, file] of [['T2Opening', 'trainer2/T2Opening.html'], ['A1Explore', 'analysis1/A1Explore.html']]) {
    // the design folder is the main checkout's (.work/design is not in git): from a worktree under .work, two levels up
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
  const pairs: [string, string, string][] = [
    ['o5-folded-1440', resolve(repo, 'review', 'scratch', 'ui', 'open3', 'o3-opening.png'), "review/scratch/ui/open3/o3-opening.png (OPEN-3's, the whole text inline)"],
    ['o5-analysis-1440', resolve(repo, 'review', 'scratch', 'ui', 'open3', 'o3-analysis-none.png'), "review/scratch/ui/open3/o3-analysis-none.png (OPEN-3's, the same board with no line)"],
  ]
  for (const [name, before, label] of pairs) {
    if (!existsSync(before)) continue
    const r = await pixelDiff(mp, readFileSync(before).toString('base64'), readFileSync(shots[name]).toString('base64'))
    lines.push(`pixel diff: ${name}.png against ${label}: ${r.size}; ${(r.share * 100).toFixed(3)} % of pixels changed; ${r.nRegions} changed regions; largest ${JSON.stringify(r.regions.slice(0, 3))}`)
  }
  await mb.close()
}
lines.push(`${fails} failed`)
writeFileSync(resolve(out, 'open5_checks.out'), `# OPEN-5 D, ${new Date().toISOString().slice(0, 10)}: node harness/open5Shots.ts, ${harnessBrowserName}, 1440 x 940 and 1280 x 720, ?descriptions=open5 (harness/open3Harness.ts)\n` + lines.join('\n') + '\n')
console.log(lines.join('\n'))
await browser.close()
await server.close()
process.exit(fails ? 1 : 0)
