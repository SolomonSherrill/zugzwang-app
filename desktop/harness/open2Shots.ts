/**
 * OPEN-2 D: the screenshots and the layout checks by code for Learn, Test and Review (DESIGN.md "Owner rulings,
 * 2026-11-21", 1; the zugzwang-run skill's section 4). Drives the harness with the fake schedule (?state=open2,
 * harness/open2Harness.ts) at 1440 x 940 and shoots, into review/scratch/ui/open2/ (Chromium) or
 * review/scratch/ui/open2/webkit/ (ZUGZWANG_HARNESS_BROWSER=webkit):
 *   lobby-families.png  the families with their due counts and the Review strip
 *   lobby-lines.png     a family's lines with their states and next due dates (as Black)
 *   learn-pass1.png     Learn, pass 1: the next move shown (arrow and name)
 *   learn-pass2.png     Learn, pass 2: a wrong move, the line's move shown to replay
 *   test-result.png     a Test's result with what it did to the schedule
 *   review-queue.png    Review, the first due line, the queue beside it
 *   home-due.png        Home's "N lines due" card
 * For each, DOM checks (nothing outside its column, no sideways overflow, the text as built) into open2_checks.out,
 * and, in Chromium, pixel diffs against the previous shots of the same screens (review/scratch/ui/trainer/,
 * review/scratch/ui/home/ as committed).
 *
 *   cd desktop && node harness/open2Shots.ts
 *   cd desktop && ZUGZWANG_HARNESS_BROWSER=webkit ZUGZWANG_HARNESS_PORT=5264 node harness/open2Shots.ts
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
const out = resolve(repo, 'review', 'scratch', 'ui', 'open2', ...(harnessBrowserName === 'webkit' ? ['webkit'] : []))
mkdirSync(out, { recursive: true })
const port = Number(process.env.ZUGZWANG_HARNESS_PORT ?? 5263)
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
const fbText = (page: Page) =>
  page.locator('.fb .fbt').evaluate((e) => (e.textContent ?? '').replace(/\s+/g, ' ').trim())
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
  await page.waitForTimeout(500)
  const bad = await layout(page, column, items)
  check(bad.length === 0, `${name}: nothing outside ${column}, no sideways overflow${bad.length ? ': ' + bad.join('; ') : ''}`)
  const png = resolve(out, `${name}.png`)
  await page.screenshot({ path: png })
  shots[name] = png
}
const TRAINER = 'aside[aria-label="Trainer"]'
const ROWS = '.sec, .lines button, .lines .lw, .queue li, .fb, .res p, .score div, .foot button'

async function newPage() {
  const ctx = await browser.newContext({ viewport: SIZE, deviceScaleFactor: 1 })
  return ctx.newPage()
}

// 1. the lobby: families with due counts
{
  const page = await newPage()
  await page.goto(`${base}/?screen=trainer&state=open2`)
  await page.locator('[data-testid="lobby-due"]').waitFor()
  const strip = (await page.locator('[data-testid="lobby-due"]').innerText()).replace(/\s+/g, ' ').trim()
  check(strip === 'Your lines 3 lines due for review Review', `lobby-families: the strip reads ${JSON.stringify(strip)}`)
  const st = await page.getByRole('button', { name: /^Scandinavian Defense/ }).first().locator('.st').innerText()
  check(st === '3 due · 2 learned · 2 learning', `lobby-families: the Scandinavian's status ${JSON.stringify(st)}`)
  await shoot(page, 'lobby-families', '.fams main', '.due, .bar, .list, .row, .row .st')
  // 2. a family's lines, as Black
  await page.getByRole('button', { name: /^Scandinavian Defense/ }).first().click()
  await page.locator('.lines button').first().waitFor()
  await page.getByRole('button', { name: 'Black', exact: true }).click()
  const states = (await page.locator('.lines .lw').allInnerTexts()).map((s) => s.replace(/\s+/g, ' ').trim())
  check(JSON.stringify(states) === JSON.stringify(['Due since 28 Nov', 'Due today', 'New', 'Learning in 3 days', 'Learned 15 Dec']),
    `lobby-lines: the five lines' states ${JSON.stringify(states)}`)
  await shoot(page, 'lobby-lines', TRAINER, ROWS)
  await page.context().close()
}
// 3, 4. Learn, as White, the first line (new in that colour): pass 1 at move 2; pass 2 after a wrong move
{
  const page = await newPage()
  await page.goto(`${base}/?screen=trainer&state=open2`)
  await page.getByRole('button', { name: /^Scandinavian Defense/ }).first().click()
  await page.locator('.lines button').first().waitFor()
  await page.getByRole('button', { name: 'Learn', exact: true }).click()
  await page.getByRole('button', { name: /Learn this line/ }).click()
  await yourTurn(page)
  await move(page, 'e2e4')
  await yourTurn(page)
  check(JSON.stringify(await arrows(page)) === '["e4d5"]', `learn-pass1: the arrow shows the line's move: ${JSON.stringify(await arrows(page))}`)
  check((await fbText(page)) === "2. exd5 is the line's next move. Play it.", `learn-pass1: the move's name: ${JSON.stringify(await fbText(page))}`)
  await shoot(page, 'learn-pass1', TRAINER, ROWS)
  await move(page, 'e4d5')
  await yourTurn(page)
  await move(page, 'b1c3')
  await page.locator('.below', { hasText: 'Pass 2 of 2' }).waitFor({ timeout: 5000 })
  await yourTurn(page)
  check((await arrows(page)).length === 0, 'learn-pass2: no arrow at the start of pass 2')
  await move(page, 'e2e4')
  await yourTurn(page)
  await move(page, 'd2d4')
  await page.waitForTimeout(300)
  check(JSON.stringify(await arrows(page)) === '["e4d5"]', `learn-pass2: after a wrong move, the line's move shown: ${JSON.stringify(await arrows(page))}`)
  check((await fbText(page)) === 'd4 is not the line. The line plays 2. exd5: play it.', `learn-pass2: ${JSON.stringify(await fbText(page))}`)
  await shoot(page, 'learn-pass2', TRAINER, ROWS)
  await page.context().close()
}
// 5. a Test's result: line 2 as Black, due today at 7 days, clean: Learned
{
  const page = await newPage()
  await page.goto(`${base}/?screen=trainer&state=open2`)
  await page.getByRole('button', { name: /^Scandinavian Defense/ }).first().click()
  await page.locator('.lines button').first().waitFor()
  await page.getByRole('button', { name: 'Black', exact: true }).click()
  await page.locator('.lines button').nth(1).click()
  await page.getByRole('button', { name: 'This line only', exact: true }).click()
  await page.getByRole('button', { name: /Train this line/ }).click()
  for (const uci of ['d7d5', 'd8d5', 'd5a5', 'g8f6']) {
    await yourTurn(page)
    await move(page, uci, true)
  }
  await page.getByText('Line finished').waitFor()
  await page.getByTestId('run-schedule').waitFor()
  const s = await page.getByTestId('run-schedule').innerText()
  check(s === 'Clean: next due on 15 Dec. Learned.', `test-result: ${JSON.stringify(s)}`)
  await shoot(page, 'test-result', TRAINER, ROWS)
  await page.context().close()
}
// 6, 7. Home's due card, then its Review: the queue
{
  const page = await newPage()
  await page.goto(`${base}/?screen=home&state=open2`)
  await page.getByTestId('home-due').waitFor()
  const card = (await page.getByTestId('home-due').innerText()).replace(/\s+/g, ' ').trim()
  check(card === 'Openings 3 lines due for review Review', `home-due: the card reads ${JSON.stringify(card)}`)
  await shoot(page, 'home-due', '.home main', '.continue, .continue .what, .figures')
  await page.getByTestId('home-due').getByRole('button', { name: 'Review' }).click()
  await page.getByTestId('review-queue').waitFor()
  await yourTurn(page)
  const q = (await page.getByTestId('review-queue').locator('li').allInnerTexts()).map((x) => x.replace(/\s+/g, ' ').trim())
  check(q.length === 3 && q[0].endsWith('Black since 28 Nov'), `review-queue: oldest due first: ${JSON.stringify(q)}`)
  const title = await page.locator('header .title').innerText()
  check(title === 'Review, 1 of 3: Scandinavian Defense, Main Line', `review-queue: the title ${JSON.stringify(title)}`)
  await shoot(page, 'review-queue', TRAINER, ROWS)
  await page.context().close()
}

if (harnessBrowserName === 'chromium') {
  const dp = await (await chromium.launch({ headless: true })).newPage()
  await dp.setContent('<body></body>')
  const b64 = (p: string) => readFileSync(p).toString('base64')
  const fmt = (r: Awaited<ReturnType<typeof pixelDiff>>) =>
    `${r.size}; ${(r.share * 100).toFixed(3)} % of pixels changed; ${r.nRegions} changed regions; largest ${JSON.stringify(r.regions.slice(0, 3))}`
  const prev: [string, string][] = [
    ['lobby-families', 'review/scratch/ui/trainer/families-app.png'],
    ['lobby-lines', 'review/scratch/ui/trainer/choose-app.png'],
    ['learn-pass1', 'review/scratch/ui/trainer/train-app.png'],
    ['learn-pass2', 'review/scratch/ui/trainer/train-app.png'],
    ['test-result', 'review/scratch/ui/trainer/train-done-app.png'],
    ['review-queue', 'review/scratch/ui/trainer/train-app.png'],
    ['home-due', 'review/scratch/ui/home/home-app.png'],
  ]
  lines.push('')
  let i = 0
  for (const [name, before] of prev)
    lines.push(`pixel diff ${++i}: ${name}.png against ${before} (as committed): ${fmt(await pixelDiff(dp, b64(resolve(repo, before)), b64(shots[name])))}`)
  await dp.context().browser()!.close()
}
lines.push('')
lines.push(`${fails} failed`)
writeFileSync(resolve(out, 'open2_checks.out'), `# OPEN-2 D, ${new Date().toISOString().slice(0, 10)}: node harness/open2Shots.ts (${harnessBrowserName}), 1440 x 940\n` + lines.join('\n') + '\n')
console.log(lines.join('\n'))
await browser.close()
await server.close()
process.exit(fails ? 1 : 0)
