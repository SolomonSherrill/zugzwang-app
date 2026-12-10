/**
 * BOARD-2 B (EXPLANATIONS.md "BOARD-2: the cards"): the six mockup cases (S1–S6, `.work/design/mockups/fixb11/`) and a
 * no-line "Show <SAN>" card, on their real cards (review/ui_fixtures/board2_fixtures.json, recorded from the sidecar on a
 * copy: record_board2_fixtures.py; its meta keys each case by platform game id and ply). At 1440 x 940: the move's own
 * board is the position after the move ("<move>, N of M"), only the marks true there are drawn, the legend names only
 * them, the last-move squares are neutral while marks are drawn (B5) and in the label colour otherwise; the button plays the
 * line into the move list as a variation, whose positions draw the marks true there (S5), ←/→ step it, Esc returns.
 * Chromium by default, WebKit with ZUGZWANG_HARNESS_BROWSER=webkit.
 */
import { existsSync, readFileSync } from 'node:fs'
import { createServer as netServer } from 'node:net'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { afterAll, beforeAll, describe, expect, it } from 'vitest'
import type { Browser, Page } from 'playwright'
import { harnessBrowser, harnessBrowserInstalled, harnessBrowserName } from '../../../harness/browser'
import { createServer, type ViteDevServer } from 'vite'

const here = dirname(fileURLToPath(import.meta.url))
const desktop = resolve(here, '..', '..', '..')
const fixtures = process.env.ZUGZWANG_UI_FIXTURES ?? resolve(desktop, '..', 'review', 'ui_fixtures')
const fxFile = resolve(fixtures, 'board2_fixtures.json')
const ready = harnessBrowserInstalled() && existsSync(resolve(fixtures, 'fixtures.json')) && existsSync(fxFile)
type Case = { name: string; external: string; ply: number; gameId: number }
const cases: Record<string, Case> = ready
  ? Object.fromEntries((JSON.parse(readFileSync(fxFile, 'utf8')).meta.cases as Case[]).map((c) => [c.name, c]))
  : {}

function freePort(): Promise<number> {
  return new Promise((ok, fail) => {
    const s = netServer()
    s.once('error', fail)
    s.listen(0, '127.0.0.1', () => {
      const p = (s.address() as { port: number }).port
      s.close(() => ok(p))
    })
  })
}
let server: ViteDevServer | null = null
let browser: Browser | null = null
let base = ''

async function open(name: string): Promise<Page> {
  const c = cases[name]
  const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
  await page.goto(base + `/?screen=review&game=${c.gameId}&ply=${c.ply}`)
  await page.locator('cg-board:visible').first().waitFor()
  await page.getByRole('tab', { name: 'Moves' }).click()
  await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur()) // UX-2 (16): a focused tab takes ← → now
  await page.locator('[data-testid="move-card"][data-has-card="1"]').waitFor()
  await page.waitForTimeout(250)
  return page
}

async function geometry(page: Page) {
  const board = (await page.locator('cg-board:visible').first().boundingBox())!
  const black = await page.locator('.cg-wrap:visible').first().evaluate((e) => e.classList.contains('orientation-black'))
  const s = board.width / 8
  const centre = (sq: string) => {
    const f = sq.charCodeAt(0) - 97
    const r = Number(sq[1]) - 1
    return { x: board.x + (black ? 7 - f + 0.5 : f + 0.5) * s, y: board.y + (black ? r + 0.5 : 7 - r + 0.5) * s }
  }
  const nameAt = (x: number, y: number) => {
    const fi = Math.floor((x - board.x) / s)
    const ri = Math.floor((y - board.y) / s)
    const f = black ? 7 - fi : fi
    const r = black ? ri : 7 - ri
    return String.fromCharCode(97 + f) + (r + 1)
  }
  return { board, s, centre, nameAt }
}

/** The arrows drawn: colour, dashed, from / to, and how far each tip is from its square's centre. */
async function arrows(page: Page) {
  const svg = page.locator('.board-wrap:visible svg.marks').first()
  if (!(await svg.count())) return []
  const box = (await svg.boundingBox())!
  const g = await geometry(page)
  const out = []
  for (const a of await svg.locator('g.arrow').all()) {
    const to = (await a.getAttribute('data-to'))!
    const from = await a.getAttribute('data-from')
    const pts = (await a.locator('polygon').getAttribute('points'))!.split(' ')[0].split(',').map(Number)
    const c = g.centre(to)
    out.push({
      color: await a.getAttribute('data-color'),
      dashed: (await a.locator('[stroke-dasharray]').count()) > 0,
      from,
      to,
      off: Math.hypot(box.x + (pts[0] / 800) * box.width - c.x, box.y + (pts[1] / 800) * box.height - c.y),
    })
  }
  return out
}

/** The red-highlighted squares, by name. */
async function redSquares(page: Page) {
  const g = await geometry(page)
  const out: string[] = []
  for (const sq of await page.locator('cg-board:visible square.mk-red').all()) {
    const b = (await sq.boundingBox())!
    out.push(g.nameAt(b.x + b.width / 2, b.y + b.height / 2))
  }
  return out.sort()
}

const legend = (page: Page) => page.locator('[data-testid="card-legend"] .lg').allTextContents()
const where = (page: Page) => page.locator('[data-testid="nav-where"]').textContent()
const tinted = (page: Page) => page.locator('cg-board:visible square.lq').count()

describe.skipIf(!ready)(`BOARD-2, the six cards [${harnessBrowserName}]`, () => {
  beforeAll(async () => {
    const port = await freePort()
    server = await createServer({ configFile: resolve(desktop, 'vite.harness.config.ts'), server: { port, strictPort: true, host: '127.0.0.1' }, logLevel: 'silent' })
    await server.listen()
    base = `http://127.0.0.1:${port}`
    browser = await harnessBrowser.launch({ headless: true })
  }, 60_000)
  afterAll(async () => {
    await browser?.close()
    await server?.close()
  })

  it('S1 (F11Drops): after 12. Bg5, Qxg5 red and g5 attacked, neutral last move, no button', async () => {
    const page = await open('S1')
    expect(await page.locator('[data-testid="card-sentence"]').textContent()).toBe('This drops the bishop on g5 — Qxg5 takes it.')
    expect(await where(page)).toBe('23 of 46')
    expect(await page.locator('.where .cm').textContent()).toContain('12. Bg5')
    const a = await arrows(page)
    expect(a.map((x) => [x.color, x.from, x.to])).toEqual([['red', 'd8', 'g5']])
    for (const x of a) expect(x.off).toBeLessThanOrEqual(1)
    expect(await redSquares(page)).toEqual(['g5'])
    expect(await legend(page)).toEqual(['the threat', 'attacked squares'])
    expect(await tinted(page)).toBe(0)
    expect(await page.locator('[data-testid="card-show"]').count()).toBe(0)
    await page.close()
  }, 60_000)

  it('S2 (F11Allows): after 13... a4, the knight\'s threat as an L and b6 attacked; "Show the line" starts after the move', async () => {
    const page = await open('S2')
    expect(await where(page)).toBe('26 of 58')
    const a = await arrows(page)
    expect(a.map((x) => [x.color, x.from, x.to])).toEqual([['red', 'd5', 'b6']])
    for (const x of a) expect(x.off).toBeLessThanOrEqual(1)
    expect(await redSquares(page)).toEqual(['b6'])
    expect(await legend(page)).toEqual(['the threat', 'attacked squares'])
    expect(await tinted(page)).toBe(2)   // SHIP-1 Z3: the move's squares (a5, a4) keep the label colour; no mark sits on them
    const btn = page.locator('[data-testid="card-show"]')
    expect(await btn.textContent()).toBe('Show the line')
    await btn.click()
    await expect.poll(() => where(page)).toBe('Variation, 1 of 2')
    expect(await page.locator('.where .cm').textContent()).toContain('Nxb6')
    // nothing of the card is true after 14. Nxb6 but what step 1 names (none here)
    expect(await arrows(page)).toEqual([])
    await page.keyboard.press('Escape')
    await expect.poll(() => where(page)).toBe('26 of 58')
    await page.close()
  }, 60_000)

  it('S3 (F11Mate): after 16. Nxa8, the mate drawn from b5 to e2', async () => {
    const page = await open('S3')
    expect(await page.locator('[data-testid="card-sentence"]').textContent()).toBe('This allows mate in 1: 16...Qe2#.')
    const a = await arrows(page)
    expect(a.map((x) => [x.color, x.from, x.to])).toEqual([['red', 'b5', 'e2']])
    for (const x of a) expect(x.off).toBeLessThanOrEqual(1)
    expect(await redSquares(page)).toEqual([])
    expect(await legend(page)).toEqual(['the threat'])
    expect(await page.locator('[data-testid="card-show"]').count()).toBe(0)
    await page.close()
  }, 60_000)

  it('S4–S6 (F11Missed, F11MissedShown, F11Stepper): nothing drawn after Qxe4+; g2+ played as a variation draws its check and fork', async () => {
    const page = await open('S4')
    expect(await page.locator('[data-testid="card-sentence"]').textContent()).toBe('g2+ forks the rook and bishop and uncovers a check from your queen.')
    expect(await page.locator('[data-testid="card-grey"]').textContent()).toBe('Qxe4+ only won a pawn.')
    expect(await where(page)).toBe('10 of 36')
    expect(await arrows(page)).toEqual([])
    expect(await redSquares(page)).toEqual([])
    expect(await page.locator('[data-testid="card-legend"]').count()).toBe(0)
    // no marks: the last move in its label colour (B5)
    expect(await tinted(page)).toBeGreaterThan(0)
    const btn = page.locator('[data-testid="card-show"]')
    expect(await btn.textContent()).toBe('Show the tactic')
    await btn.click()
    // S5: g2+ from the position before the move, a sibling of 5... Qxe4+
    await expect.poll(() => where(page)).toBe('Variation, 1 of 3')
    expect(await page.locator('.where .cm').textContent()).toContain('g2+')
    expect(await btn.getAttribute('aria-pressed')).toBe('true')
    const a = await arrows(page)
    expect(a.map((x) => [x.color, x.from, x.to, x.dashed])).toEqual([['yellow', 'h4', 'e1', true]])
    for (const x of a) expect(x.off).toBeLessThanOrEqual(1)
    expect(await redSquares(page)).toEqual(['f1', 'h1'])
    expect(await legend(page)).toEqual(['check', 'attacked squares'])
    // the variation is in the move list, under the move
    expect(await page.locator('.scroll').getByText('g2+').count()).toBeGreaterThan(0)
    // S6: stepped to its end, 6... gxh1=Q: nothing drawn
    await page.keyboard.press('ArrowRight')
    await page.keyboard.press('ArrowRight')
    await expect.poll(() => where(page)).toBe('Variation, 3 of 3')
    expect(await page.locator('.where .cm').textContent()).toContain('gxh1=Q')
    expect(await arrows(page)).toEqual([])
    expect(await page.locator('[data-testid="card-legend"]').count()).toBe(0)
    expect(await page.locator('[data-testid="card-sentence"]').count()).toBe(1)
    // Esc: back to the card's own move
    await page.keyboard.press('Escape')
    await expect.poll(() => where(page)).toBe('10 of 36')
    await expect.poll(() => page.locator('[data-testid="card-sentence"]').count()).toBe(1)
    await page.close()
  }, 60_000)

  it('a better move named with no line: a one-move variation, "Show <SAN>"', async () => {
    const page = await open('SAN')
    expect(await page.locator('[data-testid="card-sentence"]').textContent()).toBe('Rxe4 would have won the pawn on e4.')
    const btn = page.locator('[data-testid="card-show"]')
    expect(await btn.textContent()).toBe('Show Rxe4')
    expect(await arrows(page)).toEqual([])
    await btn.click()
    await expect.poll(() => where(page)).toBe('Variation, 1 of 1')
    expect(await page.locator('.where .cm').textContent()).toContain('Rxe4')
    await page.close()
  }, 60_000)

  it('an opponent\'s line the game itself played: the game\'s moves, ← / → along the line, Esc back; then forgotten', async () => {
    // check-B round 1: Ke2 Qxh1 were the game's next moves, so the line steps along the game ("as dragged moves do")
    const page = await open('GAME')
    const sentence = await page.locator('[data-testid="card-sentence"]').textContent()
    const own = (await where(page))!
    const [n, total] = own.split(' of ').map(Number)
    await page.locator('[data-testid="card-show"]').click()
    await expect.poll(() => where(page)).toBe(`${n + 1} of ${total}`)
    expect(await page.locator('[data-testid="card-sentence"]').textContent()).toBe(sentence)
    expect(await page.locator('[data-testid="card-show"]').getAttribute('aria-pressed')).toBe('true')
    expect(await page.getByRole('button', { name: 'Back to the game' }).count()).toBeGreaterThan(0)
    // ⌘K offers it too, and choosing it returns to the card's move (check-B rounds 3 and 4); then back onto the line
    await page.keyboard.press('Meta+k')
    await expect.poll(() => page.getByText('Back to the game').count()).toBeGreaterThan(1)
    await page.getByRole('option', { name: /Back to the game/ }).click()
    await expect.poll(() => where(page)).toBe(own)
    await page.locator('[data-testid="card-show"]').click()
    await expect.poll(() => where(page)).toBe(`${n + 1} of ${total}`)
    const sounds = () => page.evaluate(() => [...((window as unknown as { __soundLog?: string[] }).__soundLog ?? [])])
    const heard = (await sounds()).length
    await page.keyboard.press('ArrowRight')
    await expect.poll(() => where(page)).toBe(`${n + 2} of ${total}`)
    expect(await page.locator('[data-testid="card-sentence"]').textContent()).toBe(sentence)
    // → along the game's own move sounds as any step along the game does: Qxh1, a capture (check-B round 4)
    expect((await sounds()).slice(heard)).toEqual(['capture'])
    await page.keyboard.press('Escape')
    await expect.poll(() => where(page)).toBe(own)
    // the line is forgotten: the next position shows its own move's card, not this one pressed
    await page.keyboard.press('ArrowRight')
    await expect.poll(() => where(page)).toBe(`${n + 1} of ${total}`)
    await page.waitForTimeout(300)
    const shown = page.locator('[data-testid="card-show"]')
    if (await shown.count()) expect(await shown.getAttribute('aria-pressed')).toBe('false')
    if (await page.locator('[data-testid="card-sentence"]').count()) expect(await page.locator('[data-testid="card-sentence"]').textContent()).not.toBe(sentence)
    await page.close()
  }, 60_000)

  it('a missed mate in 1 is one move: "Show Qxe1#"', async () => {
    const page = await open('MATE1')
    expect(await page.locator('[data-testid="card-show"]').textContent()).toBe('Show Qxe1#')
    await page.close()
  }, 60_000)

  it('nothing clips or overflows: the card, the legend and the navigator inside their columns', async () => {
    const page = await open('S4')
    await page.locator('[data-testid="card-show"]').click()
    await expect.poll(() => where(page)).toBe('Variation, 1 of 3')
    const bad = await page.evaluate(() => {
      const out: string[] = []
      // the screens stay mounted (hidden ones have empty boxes): the visible one of each
      const vis = (sel: string) => [...document.querySelectorAll(sel)].find((e) => e.getBoundingClientRect().width > 0) as HTMLElement | undefined
      const vw = window.innerWidth
      const vh = window.innerHeight
      for (const sel of ['[data-testid="move-card"]', '[data-testid="card-legend"]', '.nav', 'aside', 'section.board-col[aria-label="Board"]']) {
        const el = vis(sel)
        if (!el) continue
        const r = el.getBoundingClientRect()
        if (r.left < -0.5 || r.top < -0.5 || r.right > vw + 0.5 || r.bottom > vh + 0.5) out.push(`${sel} outside the window`)
        if (sel !== 'aside' && sel !== 'section.board-col[aria-label="Board"]' && el.scrollWidth > el.clientWidth + 1) out.push(`${sel} overflows sideways`)
      }
      const legend = vis('[data-testid="card-legend"]')
      const col = vis('section.board-col[aria-label="Board"]')
      if (legend && col) {
        const l = legend.getBoundingClientRect()
        const c = col.getBoundingClientRect()
        if (l.bottom > c.bottom + 0.5) out.push(`the legend below its column: ${Math.round(l.bottom)} > ${Math.round(c.bottom)}`)
      }
      return out
    })
    expect(bad).toEqual([])
    await page.close()
  }, 60_000)
})
