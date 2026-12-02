/**
 * OPEN-6 D3, G: the opening's page and training (DESIGN.md "OPEN-6" D; T3Opening, T3Train, P2's purple) in the harness with
 * ?state=trainer2 (the Ruy Lopez as White from a copy, the Berlin Defense due since 30 Nov). D3: from 1280 x 720 up, the line
 * options and both buttons (Train this opening, Train this line) stay in view and the list gives up room first. At each size
 * below the page is opened with the Berlin selected and the checks state: the list's height (its box, its rows shown of all),
 * the aside's own overflow (the panel never scrolls; only the list does), and each of the options, Train this opening and
 * Train this line inside the window and the panel. Training (Train this opening, four moves with a wrong one and a hint) is
 * checked at the same sizes: the move list, Hint and Stop inside the panel, the board inside the window.
 * Screenshots at 1440 x 940 and 1280 x 720 into review/scratch/ui/open6/ (webkit/ for WebKit): t3-opening-*, t3-train-*,
 * t3-learn-*; the drawings rendered at both sizes into review/scratch/ui/open6/mockups/ for visual-check; pixel diffs (Chromium)
 * against OPEN-5's o5-folded-1440.png and TRAINER-2's t2-train.png. Figures into open6_trainer_checks.out.
 *
 *   cd desktop && node harness/open6TrainerShots.ts
 *   cd desktop && ZUGZWANG_HARNESS_BROWSER=webkit ZUGZWANG_HARNESS_PORT=5286 node harness/open6TrainerShots.ts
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
const port = Number(process.env.ZUGZWANG_HARNESS_PORT ?? 5285)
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
const SIZES = [
  { width: 1280, height: 720 },
  { width: 1280, height: 800 },
  { width: 1366, height: 768 },
  { width: 1440, height: 900 },
  { width: 1440, height: 940 },
  { width: 1536, height: 864 },
  { width: 1680, height: 1050 },
  { width: 1920, height: 1080 },
]
const SHOT = (s: { width: number; height: number }) => (s.width === 1440 && s.height === 940) || (s.width === 1280 && s.height === 720)
const shots: Record<string, string> = {}

async function clickSquare(page: Page, sq: string) {
  const box = (await page.locator('cg-board:visible').first().boundingBox())!
  const s = box.width / 8
  await page.mouse.click(box.x + (sq.charCodeAt(0) - 97 + 0.5) * s, box.y + (7 - (Number(sq[1]) - 1) + 0.5) * s)
}
async function move(page: Page, uci: string) {
  await clickSquare(page, uci.slice(0, 2))
  await page.waitForTimeout(120)
  await clickSquare(page, uci.slice(2, 4))
}
const yourTurn = (page: Page) => page.locator('aside:visible .heading', { hasText: 'Your move' }).waitFor({ timeout: 10_000 })

/** what must stay in view, as [name, selector]; each box inside the window and the visible panel */
async function inView(page: Page, items: [string, string][]): Promise<string[]> {
  return page.evaluate((items) => {
    const bad: string[] = []
    const aside = [...document.querySelectorAll<HTMLElement>('aside')].find((a) => a.offsetParent !== null)!
    const a = aside.getBoundingClientRect()
    const vh = window.innerHeight
    const vw = window.innerWidth
    for (const [name, sel] of items) {
      const el = sel.startsWith('btn:')
        ? [...aside.querySelectorAll<HTMLElement>('button')].find((b) => (b.textContent ?? '').trim().startsWith(sel.slice(4)))
        : document.querySelector<HTMLElement>(sel)
      if (!el) { bad.push(`${name}: missing`); continue }
      const r = el.getBoundingClientRect()
      if (r.top < Math.max(0, a.top) - 0.5 || r.bottom > Math.min(vh, a.bottom) + 0.5 || r.left < a.left - 0.5 || r.right > Math.min(vw, a.right) + 0.5)
        bad.push(`${name}: [${r.left.toFixed(0)}, ${r.top.toFixed(0)}, ${r.right.toFixed(0)}, ${r.bottom.toFixed(0)}] outside the panel [${a.left.toFixed(0)}, ${a.top.toFixed(0)}, ${a.right.toFixed(0)}, ${Math.min(vh, a.bottom).toFixed(0)}]`)
    }
    if (document.documentElement.scrollWidth > vw) bad.push(`page scrollWidth ${document.documentElement.scrollWidth} > ${vw}`)
    if (document.documentElement.scrollHeight > vh) bad.push(`page scrollHeight ${document.documentElement.scrollHeight} > ${vh}`)
    for (const el of aside.querySelectorAll<HTMLElement>('*')) {
      if (el.scrollWidth > el.clientWidth + 1 && getComputedStyle(el).overflowX !== 'visible' && el.clientWidth > 0)
        bad.push(`${el.tagName.toLowerCase()}.${String(el.className).split(' ')[0]}: scrollWidth ${el.scrollWidth} > ${el.clientWidth}`)
    }
    // the panel itself never scrolls: what is too tall is the list's
    const sc = [aside, ...aside.querySelectorAll<HTMLElement>('*')].filter((e) => {
      const o = getComputedStyle(e).overflowY
      return (o === 'auto' || o === 'scroll') && e.scrollHeight > e.clientHeight + 1 && !e.matches('.lines, .tmoves, .tmoves *, .desc-box')
    })
    for (const e of sc) bad.push(`${e.tagName.toLowerCase()}.${String(e.className).split(' ')[0]} scrolls (${e.scrollHeight} > ${e.clientHeight})`)
    return bad
  }, items)
}

for (const size of SIZES) {
  const sfx = `-${size.width}`
  const tag = `${size.width} x ${size.height}`
  const page = await browser.newPage({ viewport: size, deviceScaleFactor: 1 })
  await page.goto(`${base}/?screen=trainer&state=trainer2&descriptions=test`)
  await page.getByRole('button', { name: /^Ruy Lopez/ }).first().click()
  await page.locator('.lines button').first().waitFor({ timeout: 15_000 })
  await page.locator('.lines button', { has: page.locator('.lnn', { hasText: /^Berlin Defense$/ }) }).click()
  await page.waitForTimeout(400)
  lines.push(`\n## ${tag}`)
  const list = await page.evaluate(() => {
    const l = document.querySelector<HTMLElement>('[data-testid="lines-list"]')!
    const r = l.getBoundingClientRect()
    const rows = [...l.querySelectorAll<HTMLElement>('li')]
    const shown = rows.filter((li) => { const b = li.getBoundingClientRect(); return b.top >= r.top - 0.5 && b.bottom <= r.bottom + 0.5 }).length
    const hs = rows.map((li) => Math.round(li.getBoundingClientRect().height)).sort((a, b) => a - b)
    return { h: Math.round(r.height), scroll: l.scrollHeight, rows: rows.length, shown, rowH: `${hs[0]} to ${hs[hs.length - 1]}` }
  })
  check(list.shown >= 3, `t3-opening ${tag}: the list ${list.h} px high (${list.scroll} px of rows), ${list.shown} of ${list.rows} rows in view (rows ${list.rowH} px)`)
  const bad = await inView(page, [
    ['Mode', '[aria-label="Mode"]'], ['Accept', '[aria-label="Accept"]'], ['Replies', '[aria-label="Replies"]'], ['Start', '[aria-label="Start"]'],
    ['Train this opening', '.trainop button'], ['Next', '[data-testid="opening-next"]'], ['Train this line', '[data-testid="train-line"]'],
  ])
  check(!bad.length, `t3-opening ${tag}: the options, Train this opening and Train this line in view, the panel not scrolling, nothing sideways${bad.length ? ': ' + bad.join('; ') : ''}`)
  // the description opened in full ("more"): still in view, the list giving up room
  const more = page.getByTestId('opening-description').getByRole('button', { name: 'more' })
  if (await more.count()) {
    await more.click()
    await page.waitForTimeout(200)
    const lh = await page.evaluate(() => Math.round(document.querySelector('[data-testid="lines-list"]')!.getBoundingClientRect().height))
    const mbad = await inView(page, [['Train this opening', '.trainop button'], ['Mode', '[aria-label="Mode"]'], ['Start', '[aria-label="Start"]'], ['Train this line', '[data-testid="train-line"]']])
    check(!mbad.length, `t3-opening ${tag}, the description opened: the list ${lh} px high; the options and both buttons in view${mbad.length ? ': ' + mbad.join('; ') : ''}`)
    await page.getByTestId('opening-description').getByRole('button', { name: 'less' }).click()
    await page.waitForTimeout(200)
  }
  if (SHOT(size)) {
    shots[`t3-opening${sfx}`] = resolve(out, `t3-opening${sfx}.png`)
    await page.screenshot({ path: shots[`t3-opening${sfx}`] })
  }

  // training: Train this opening (the due Berlin), 1. e4, 2. Nf3, a wrong 3. a3, a hint, 3. Bb5, 4. O-O
  await page.getByRole('button', { name: /^Train this opening/ }).click()
  for (const m of ['e2e4', 'g1f3']) { await yourTurn(page); await move(page, m) }
  await yourTurn(page)
  await move(page, 'a2a3')
  await page.waitForTimeout(300)
  await page.keyboard.press('h')
  await page.waitForTimeout(200)
  await move(page, 'f1b5')
  await yourTurn(page)
  await move(page, 'e1g1')
  await yourTurn(page)
  await page.waitForTimeout(300)
  const tbad = await inView(page, [['the header', '[data-testid="training-header"]'], ['the move list', '[data-testid="trainer-moves"]'], ['Hint', 'btn:Hint'], ['Stop', 'btn:Stop']])
  const tb = await page.evaluate(() => {
    const b = [...document.querySelectorAll<HTMLElement>('cg-board')].find((e) => e.offsetParent !== null)!.getBoundingClientRect()
    const m = document.querySelector<HTMLElement>('[data-testid="trainer-moves"]')!
    return { board: [Math.round(b.left), Math.round(b.top), Math.round(b.right), Math.round(b.bottom)], movesH: Math.round(m.getBoundingClientRect().height), cells: m.querySelectorAll('.cell').length, vh: innerHeight, vw: innerWidth }
  })
  const boardIn = tb.board[1] >= 0 && tb.board[3] <= tb.vh && tb.board[2] <= tb.vw
  check(boardIn && !tbad.length, `t3-train ${tag}: the board [${tb.board.join(', ')}] in the window; the header, the move list (${tb.cells} moves, ${tb.movesH} px), Hint and Stop in the panel${tbad.length ? ': ' + tbad.join('; ') : ''}`)
  if (SHOT(size)) {
    shots[`t3-train${sfx}`] = resolve(out, `t3-train${sfx}.png`)
    await page.screenshot({ path: shots[`t3-train${sfx}`] })
    // Learn uses the same list
    await page.getByRole('button', { name: 'Stop', exact: true }).click()
    await page.locator('.lines button', { has: page.locator('.lnn', { hasText: /^Morphy Defense$/ }) }).click()
    await page.getByRole('button', { name: 'Learn', exact: true }).click()
    await page.getByTestId('train-line').click()
    for (const m of ['e2e4', 'g1f3']) { await yourTurn(page); await move(page, m) }
    await yourTurn(page)
    await page.waitForTimeout(300)
    shots[`t3-learn${sfx}`] = resolve(out, `t3-learn${sfx}.png`)
    await page.screenshot({ path: shots[`t3-learn${sfx}`] })
  }
  await page.close()
}

if (harnessBrowserName !== 'webkit') {
  const mb = await chromium.launch({ headless: true })
  const mdir = resolve(repo, 'review', 'scratch', 'ui', 'open6', 'mockups')
  mkdirSync(mdir, { recursive: true })
  for (const [m, file] of [['T3Opening', 'openings6/T3Opening.html'], ['T3Train', 'openings6/T3Train.html'], ['P2Opening', 'purple/P2Opening.html']]) {
    const src = [resolve(repo, '.work', 'design', 'mockups', file), resolve(repo, '..', '..', '.work', 'design', 'mockups', file)].find((p) => existsSync(p)) ?? ''
    if (!existsSync(src)) continue
    for (const size of [{ width: 1440, height: 940 }, { width: 1280, height: 720 }]) {
      const mp = await mb.newPage({ viewport: size, deviceScaleFactor: 1 })
      await mp.goto('file://' + src)
      await mp.waitForTimeout(500)
      await mp.screenshot({ path: resolve(mdir, `${m}-${size.width}.png`) })
      await mp.close()
    }
  }
  const mp = await mb.newPage({ viewport: { width: 1440, height: 940 }, deviceScaleFactor: 1 })
  await mp.setContent('<body></body>')
  lines.push('')
  for (const [now, before] of [['t3-opening-1440', 'open5/o5-folded-1440.png'], ['t3-train-1440', 'trainer2/t2-train.png']]) {
    const b = resolve(repo, 'review', 'scratch', 'ui', before)
    if (!existsSync(b) || !shots[now]) continue
    const r = await pixelDiff(mp, readFileSync(b).toString('base64'), readFileSync(shots[now]).toString('base64'))
    lines.push(`pixel diff: ${now}.png against review/scratch/ui/${before}: ${r.size}; ${(r.share * 100).toFixed(3)} % of pixels changed; ${r.nRegions} changed regions; largest ${JSON.stringify(r.regions.slice(0, 3))}`)
  }
  await mb.close()
}
lines.push(`${fails} failed`)
writeFileSync(resolve(out, 'open6_trainer_checks.out'), `# OPEN-6 D3, ${new Date().toISOString().slice(0, 10)}: node harness/open6TrainerShots.ts, ${harnessBrowserName}, ?state=trainer2 (harness/trainer2Harness.ts)\n` + lines.join('\n') + '\n')
console.log(lines.join('\n'))
await browser.close()
await server.close()
process.exit(fails ? 1 : 0)
