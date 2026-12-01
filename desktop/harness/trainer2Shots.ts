/**
 * TRAINER-2 F: the screenshots and the layout checks by code for the TRAINER-2 screens (DESIGN.md "TRAINER-2" F; the
 * zugzwang-run skill's section 4), beside their mockups (.work/design/mockups/trainer2/: T2Lobby, T2Opening, T2Train,
 * T2Learn, rendered here to PNG at the same size into review/scratch/ui/trainer2/mockups/). Drives the harness with real
 * data (?state=trainer2, harness/trainer2Harness.ts) at 1440 x 940 and shoots, into review/scratch/ui/trainer2/ (Chromium)
 * or review/scratch/ui/trainer2/webkit/ (ZUGZWANG_HARNESS_BROWSER=webkit):
 *   t2-lobby.png    the lobby: the Ruy Lopez's progress (bar, covered, learned, due) and its distinct lines
 *   t2-opening.png  the Ruy Lopez as White: the headline, Train this opening and what comes next, the lines most played first,
 *                   the Berlin Defense selected (its name's moves and the rest)
 *   t2-train.png    Train this opening: the due Berlin Defense in Review at move 8, Up next, the opening's progress
 *   t2-learn.png    Learn, pass 1, in the Berlin at move 5: the reply at the user's level, the others, the strong players';
 *                   the user's other good moves with Use this move instead
 * For each, DOM checks (nothing outside its column, no sideways overflow, the text as built) into trainer2_checks.out, and,
 * in Chromium, pixel diffs against OPEN-2's shots of the same screens (review/scratch/ui/open2/, as committed).
 *
 *   cd desktop && node harness/trainer2Shots.ts [mockups]
 *   cd desktop && ZUGZWANG_HARNESS_BROWSER=webkit ZUGZWANG_HARNESS_PORT=5268 node harness/trainer2Shots.ts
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
const out = resolve(repo, 'review', 'scratch', 'ui', 'trainer2', ...(harnessBrowserName === 'webkit' ? ['webkit'] : []))
mkdirSync(out, { recursive: true })
const port = Number(process.env.ZUGZWANG_HARNESS_PORT ?? 5267)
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
const SIZE = { width: 1440, height: 940 }

async function clickSquare(page: Page, sq: string, black = false) {
  const box = (await page.locator('cg-board:visible').first().boundingBox())!
  const s = box.width / 8
  const f = sq.charCodeAt(0) - 97
  const r = Number(sq[1]) - 1
  await page.mouse.click(box.x + (black ? 7 - f + 0.5 : f + 0.5) * s, box.y + (black ? r + 0.5 : 7 - r + 0.5) * s)
}
async function move(page: Page, uci: string, black = false) {
  await clickSquare(page, uci.slice(0, 2), black)
  await page.waitForTimeout(120)
  await clickSquare(page, uci.slice(2, 4), black)
}
const yourTurn = (page: Page) => page.locator('aside .heading', { hasText: 'Your move' }).waitFor({ timeout: 10_000 })
const arrows = (page: Page) =>
  page.evaluate(() => [...document.querySelectorAll('svg.marks g.arrow')].map((g) => `${g.getAttribute('data-from')}${g.getAttribute('data-to')}`))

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
      if (c.right > window.innerWidth + 0.5) out.push(`${column} right ${Math.round(c.right)} > window ${window.innerWidth}`)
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
  await page.mouse.move(2, 930)                  // no hover left on a row
  const bad = await layout(page, column, items)
  if (column === TRAINER) {
    const w = await page.locator(TRAINER).evaluate((e) => Math.round(e.getBoundingClientRect().width))
    check(w === 420, `${name}: the trainer's panel is its 420 px (${w} px)`)
  }
  check(bad.length === 0, `${name}: nothing outside ${column}, no sideways overflow${bad.length ? ': ' + bad.join('; ') : ''}`)
  const png = resolve(out, `${name}.png`)
  await page.screenshot({ path: png })
  shots[name] = png
}
const TRAINER = 'aside[aria-label="Trainer"]'
const ROWS = '.sec, .lines button, .lines .lw, .lines .lt, .badge, .covrow, .cnt, .trainop button, .next, .mvs, .yalts, .ya, .un, .lbox, .alist li, .fb, .score div, .foot button'
const txt = async (page: Page, sel: string) => (await page.locator(sel).first().innerText()).replace(/\s+/g, ' ').trim()
const BERLIN_WHITE = ['e2e4', 'g1f3', 'f1b5', 'e1g1', 'c2c3', 'd2d4', 'c3d4']

async function newPage() {
  const ctx = await browser.newContext({ viewport: SIZE, deviceScaleFactor: 1 })
  return ctx.newPage()
}
async function openRuy(page: Page) {
  await page.goto(`${base}/?screen=trainer&state=trainer2`)
  await page.getByRole('button', { name: /^Ruy Lopez/ }).first().click()
  await page.locator('[data-testid="opening-progress"]').waitFor()
}

// 1. the lobby
{
  const page = await newPage()
  await page.goto(`${base}/?screen=trainer&state=trainer2`)
  const row = page.getByRole('button', { name: /^Ruy Lopez/ }).first()
  await row.locator('[data-testid="family-progress"]').waitFor()
  const pr = (await row.locator('[data-testid="family-progress"]').innerText()).replace(/\s+/g, ' ').trim()
  check(pr === '0% covered · 0 of 19 learned · 1 due', `t2-lobby: the Ruy Lopez's progress reads ${JSON.stringify(pr)}`)
  const n = await row.locator('[data-testid="family-lines"]').innerText()
  check(n === '19', `t2-lobby: the Ruy Lopez's lines, distinct and extended: ${n}`)
  const bar = await row.locator('[data-testid="cover-bar"] .lg').evaluate((e) => [Math.round(e.getBoundingClientRect().width * 10) / 10, Math.round(e.parentElement!.getBoundingClientRect().width)])
  check(bar[0] > 0, `t2-lobby: the learning part of the bar is drawn (${bar[0]} px of ${bar[1]})`)
  await shoot(page, 't2-lobby', '.fams main', '.due, .bar, .list, .row, .row .st, .prt')
  await page.context().close()
}
// 2. the opening's page, as White, the Berlin selected
{
  const page = await newPage()
  await openRuy(page)
  check((await txt(page, '[data-testid="cover-headline"]')) === 'Covers 0% of games at your level', `t2-opening: the headline ${JSON.stringify(await txt(page, '[data-testid="cover-headline"]'))}`)
  const next = await txt(page, '[data-testid="opening-next"]')
  check(next.startsWith('Next: Berlin Defense, due since 30 Nov. Then '), `t2-opening: what comes next ${JSON.stringify(next)}`)
  await page.locator('.lines button', { hasText: /^Berlin Defense/ }).first().click()
  const mv = await txt(page, '[data-testid="line-moves"]')
  check(mv.startsWith('1. e4 e5 2. Nf3 Nc6 3. Bb5 Nf6 4. O-O Bc5') && mv.endsWith('10. h3'), `t2-opening: the Berlin's moves ${JSON.stringify(mv)}`)
  const named = await txt(page, '[data-testid="line-moves"] .named')
  check(named === '1. e4 e5 2. Nf3 Nc6 3. Bb5 Nf6', `t2-opening: the name's moves apart ${JSON.stringify(named)}`)
  const opts = await page.locator('.sec.opts .more-opts').last().evaluate((e) => {
    const r = e.getBoundingClientRect(), s = e.closest('.scroll')!.getBoundingClientRect()
    return { bottom: Math.round(r.bottom), scroll: Math.round(s.bottom) }
  })
  check(opts.bottom <= opts.scroll, `t2-opening: the options in view without scrolling (the last, More options, ends at ${opts.bottom} px; the panel at ${opts.scroll} px)`)
  await shoot(page, 't2-opening', TRAINER, ROWS)
  await page.context().close()
}
// 3. Train this opening: the due Berlin first, in Review, at move 8
{
  const page = await newPage()
  await openRuy(page)
  await page.getByRole('button', { name: /Train this opening/ }).click()
  await page.locator('[data-testid="opening-training"]').waitFor()
  for (const u of BERLIN_WHITE) {
    await yourTurn(page)
    await move(page, u)
    await page.waitForTimeout(250)
  }
  await yourTurn(page)
  const line1 = await txt(page, '.sumrow .dim')
  check(line1.startsWith('Line 1: Berlin Defense, due since 30 Nov'), `t2-train: the line trained ${JSON.stringify(line1)}`)
  const prog = await txt(page, '.below .prog')
  check(prog.startsWith('Move 8 of 10'), `t2-train: where it stands ${JSON.stringify(prog)}`)
  const up = (await page.locator('[data-testid="up-next"] .un').allInnerTexts()).map((s) => s.replace(/\s+/g, ' ').trim())
  check(up.length === 2 && up.every((u) => u.endsWith('Learn')), `t2-train: up next ${JSON.stringify(up)}`)
  await page.locator('[data-testid="training-progress"]').waitFor()
  await shoot(page, 't2-train', TRAINER, ROWS)
  await page.context().close()
}
// 4. Learn, pass 1, the Berlin at move 5
{
  const page = await newPage()
  await openRuy(page)
  await page.locator('.lines button', { hasText: /^Berlin Defense/ }).first().click()
  await page.getByRole('button', { name: 'Learn', exact: true }).click()
  await page.getByRole('button', { name: /Learn this line/ }).click()
  for (const u of BERLIN_WHITE.slice(0, 4)) {
    await yourTurn(page)
    await move(page, u)
    await page.waitForTimeout(250)
  }
  await yourTurn(page)
  await page.locator('[data-testid="learn-reply"]').waitFor()
  const reply = await txt(page, '[data-testid="learn-reply"]')
  check(reply.includes('4… Bc5 is the most common reply at your level (31%).') && reply.includes('Also at your level: 4… d6 25% · 4… Nxe4 17% · 4… a6 12%.') && reply.includes('Strong players: 4… Nxe4'),
    `t2-learn: the reply ${JSON.stringify(reply)}`)
  const alts = (await page.locator('[data-testid="learn-alternatives"] li').allInnerTexts()).map((s) => s.replace(/\s+/g, ' ').trim())
  check(alts.length >= 1 && alts.every((a) => a.endsWith('Use this move instead')), `t2-learn: your other good moves ${JSON.stringify(alts)}`)
  const main = await txt(page, '[data-testid="learn-alternatives"] .sh')
  check(main.endsWith('5. c3 47%'), `t2-learn: the line's own move beside the title ${JSON.stringify(main)}`)
  check(JSON.stringify(await arrows(page)) === '["c2c3"]', `t2-learn: the arrow shows 5. c3: ${JSON.stringify(await arrows(page))}`)
  await shoot(page, 't2-learn', TRAINER, ROWS)
  await page.context().close()
}

// the mockups, rendered at the same size; pixel diffs against OPEN-2's shots of the same screens (Chromium)
if (harnessBrowserName !== 'webkit') {
  const mdir = resolve(repo, 'review', 'scratch', 'ui', 'trainer2', 'mockups')
  mkdirSync(mdir, { recursive: true })
  const mb = await chromium.launch({ headless: true })
  const mp = await mb.newPage({ viewport: SIZE, deviceScaleFactor: 1 })
  // the mockups are in the main checkout's .work/ (not in git): this tree's, else the main checkout's (a worktree is
  // <main>/.work/<name>)
  const here2 = resolve(repo, '.work', 'design', 'mockups', 'trainer2')
  const mock = process.env.ZUGZWANG_T2_MOCKUPS ?? (existsSync(here2) ? here2 : resolve(repo, '..', '..', '.work', 'design', 'mockups', 'trainer2'))
  for (const m of ['T2Lobby', 'T2Opening', 'T2Train', 'T2Learn']) {
    await mp.goto('file://' + resolve(mock, `${m}.html`))
    await mp.waitForTimeout(400)
    await mp.screenshot({ path: resolve(mdir, `${m}.png`) })
  }
  await mp.setContent('<body></body>')
  const prev: Record<string, string> = { 't2-lobby': 'lobby-families', 't2-opening': 'lobby-lines', 't2-train': 'review-queue', 't2-learn': 'learn-pass1' }
  lines.push('')
  for (const [name, p] of Object.entries(prev)) {
    const before = resolve(repo, 'review', 'scratch', 'ui', 'open2', `${p}.png`)
    const r = await pixelDiff(mp, readFileSync(before).toString('base64'), readFileSync(shots[name]).toString('base64'))
    lines.push(`pixel diff: ${name}.png against review/scratch/ui/open2/${p}.png (as committed): ${r.size}; ${(r.share * 100).toFixed(3)} % of pixels changed; ${r.nRegions} changed regions; largest ${JSON.stringify(r.regions.slice(0, 3))}`)
  }
  await mb.close()
}
lines.push(`${fails} failed`)
writeFileSync(resolve(out, 'trainer2_checks.out'), `# TRAINER-2 F, ${new Date().toISOString().slice(0, 10)}: node harness/trainer2Shots.ts, ${harnessBrowserName}, 1440 x 940, ?state=trainer2 (real data: tools/trainer2/harness_fixtures.py)\n` + lines.join('\n') + '\n')
console.log(lines.join('\n'))
await browser.close()
await server.close()
process.exit(fails ? 1 : 0)
