/** UX-2 B playgames: shots from the fixture harness (no sidecar) for the states the real app's copy cannot reach: Play's game against
 * Stockfish (the draw button's second click, the game over: 45), a friend game (45, its opening while the state loads: 50), Play's friend
 * picker (47), Puzzles loading and loaded (49, 52) and a session's move list (51). Full pages: Play's and the friends' fixtures are
 * synthetic (the opponent is the scripted engine or a made-up handle); Puzzles' are Lichess puzzles. Each state logs its DOM figures
 * (overflow and clipping, and the boxes the item is about) to <outDir>/figures.json.
 *   cd desktop && node harness/ux2PlaygamesMock.ts <outDir> [port] */
import { mkdirSync, writeFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import type { Page } from 'playwright'
import { harnessBrowser } from './browser.ts'

const here = dirname(fileURLToPath(import.meta.url))
const desktop = resolve(here, '..')
const out = resolve(process.argv[2])
const port = Number(process.argv[3] ?? 5398)
const only = process.argv[4] ? new RegExp(process.argv[4]) : null
mkdirSync(out, { recursive: true })

/** overflow and clipping on the page: boxes outside the viewport (outside any scroller), and boxes whose content is wider than
 *  they are where nothing should scroll (overflow hidden or clip, no ellipsis; or a horizontal scrollbar) */
const domChecks = (p: Page) =>
  p.evaluate(() => {
    const desc = (e: Element) => e.tagName.toLowerCase() + (typeof e.className === 'string' ? '.' + e.className.split(' ').filter((c) => c && !c.startsWith('svelte-'))[0] : '') + ' "' + ((e as HTMLElement).innerText ?? '').trim().replace(/\s+/g, ' ').slice(0, 24) + '"'
    const all = [...document.querySelectorAll('body *')].filter((e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== 'hidden' })
    const scroller = (e: Element) => { for (let a = e.parentElement; a; a = a.parentElement) { const o = getComputedStyle(a); if (/(auto|scroll|hidden|clip)/.test(o.overflowY + o.overflowX)) return a } return null }
    const outside = all.filter((e) => { const r = e.getBoundingClientRect(); if (scroller(e)) return false; return r.right > innerWidth + 0.5 || r.left < -0.5 || r.bottom > innerHeight + 0.5 }).map(desc)
    const clipped = all.filter((e) => { const cs = getComputedStyle(e); if (cs.textOverflow === 'ellipsis') return false; const he = e as HTMLElement; return /(hidden|clip|auto|scroll)/.test(cs.overflowX) && he.scrollWidth > he.clientWidth + 1 && !(e.tagName === 'svg') }).map((e) => desc(e) + ' ' + (e as HTMLElement).scrollWidth + '>' + (e as HTMLElement).clientWidth)
    const page = { scrollW: document.documentElement.scrollWidth, clientW: document.documentElement.clientWidth }
    return { outside: outside.length, outsideFirst: outside.slice(0, 6), clipped: clipped.length, clippedFirst: clipped.slice(0, 6), page }
  })
/** boxes of the matches of each selector, rounded, as x,y wxh */
const boxes = (sels: Record<string, string>) => (p: Page) =>
  p.evaluate((s) => Object.fromEntries(Object.entries(s).map(([k, sel]) => [k, [...document.querySelectorAll(sel)].map((e) => { const r = e.getBoundingClientRect(); return Math.round(r.left) + ',' + Math.round(r.top) + ' ' + Math.round(r.width) + 'x' + Math.round(r.height) })])), sels)
/** the move list's rows: each row's height, its bottom border, its font size (Play's and Puzzles') */
const rowFigures = (sel: string) => (p: Page) =>
  p.evaluate((s) => [...document.querySelectorAll(s)].slice(0, 6).map((e) => { const cs = getComputedStyle(e); const c = e.querySelector('.cell'); return { h: Math.round(e.getBoundingClientRect().height * 100) / 100, border: cs.borderBottomWidth + ' ' + cs.borderBottomStyle + ' ' + cs.borderBottomColor, cols: cs.gridTemplateColumns, font: c ? getComputedStyle(c).fontSize : null } }), sel)
/** every visible match that scrolls vertically or is cut: scrollHeight against clientHeight */
const fit = (sel: string) => (p: Page) =>
  p.evaluate((s) => [...document.querySelectorAll(s)].filter((e) => (e as HTMLElement).getBoundingClientRect().width > 0 && (e as HTMLElement).scrollHeight > (e as HTMLElement).clientHeight + 1 && !/(visible)/.test(getComputedStyle(e).overflowY)).map((e) => e.tagName.toLowerCase() + '.' + String((e as HTMLElement).className).split(' ')[0] + ' ' + (e as HTMLElement).scrollHeight + '>' + (e as HTMLElement).clientHeight), sel)
const text = (sel: string) => (p: Page) => p.locator(sel).first().innerText({ timeout: 3000 }).then((t) => t.replace(/\s+/g, ' ').slice(0, 240)).catch(() => '(none)')

const startSf = async (p: Page) => {
  await p.getByRole('button', { name: /^Start (the )?game/ }).click()
  await p.locator('[data-testid="play-moves"]').waitFor({ timeout: 10000 })
  await p.waitForTimeout(800)
}
/** a move on the board by two clicks (White at the bottom) */
const boardMove = (uci: string) => async (p: Page) => {
  const box = (await p.locator('cg-board:visible').first().boundingBox())!
  const s = box.width / 8
  for (const sq of [uci.slice(0, 2), uci.slice(2, 4)]) {
    const f = sq.charCodeAt(0) - 97, r = Number(sq[1]) - 1
    await p.mouse.click(box.x + (f + 0.5) * s, box.y + (7 - r + 0.5) * s)
    await p.waitForTimeout(150)
  }
}
const btn = (name: RegExp) => async (p: Page) => { await p.getByRole('button', { name }).first().click({ timeout: 8000 }); await p.waitForTimeout(300) }
const seq = (...fs: ((p: Page) => Promise<void>)[]) => async (p: Page) => { for (const f of fs) await f(p) }

interface Shot { name: string; url: string; waitFor?: string; act?: (p: Page) => Promise<void>; figures?: (p: Page) => Promise<unknown>; settle?: number }
const PUZZLE_BOXES = boxes({ main: '.page main', stats: 'dl.stats', cells: 'dl.stats .cell', cards: '.cards', card: '.cards .card', cardHead: '.cards .card .ch', cardFoot: '.cards .card .cf' })
const shots: Shot[] = [
  // 45: Stockfish: the draw button's second click (shot within its 3 s), and the game over
  { name: 'i45-sf-draw-confirm', url: '/?screen=play', act: seq(startSf, btn(/^Offer a draw/)), figures: text('aside .two') },
  // the game over waits on Play only when it ended while Play was not on screen (Review opens otherwise): the scripted engine mates in
  // reply to e4 after 1.2 s (?state=engine-mates), while Home is on screen
  { name: 'i45-sf-over', url: '/?screen=play&state=engine-mates', act: seq(startSf, boardMove('e2e4'), async (p) => { await p.locator('nav').getByText('Home', { exact: true }).first().click(); await p.waitForTimeout(2500); await p.locator('nav').getByText('Play', { exact: true }).first().click(); await p.waitForTimeout(1200) }), figures: (p) => p.evaluate(() => [...document.querySelectorAll('aside .result, aside button')].filter((e) => (e as HTMLElement).offsetParent).map((e) => (e as HTMLElement).innerText.trim()).slice(0, 8)) },
  // 45: a friend: the draw button's second click, and the game over
  { name: 'i45-friend-draw-confirm', url: '/?screen=play&state=fgame', waitFor: 'aside[aria-label="Game"]', act: btn(/^Offer a draw/), figures: text('aside .two') },
  { name: 'i45-friend-over', url: '/?screen=play&state=fgame-over', waitFor: 'aside[aria-label="Game"]', figures: text('aside .foot') },
  // 47: Play's friend picker (offline friends: the handle and "Last seen")
  {
    name: 'i47-friend-picker', url: '/?screen=play', act: async (p) => { await p.getByRole('radio', { name: 'A friend' }).click(); await p.waitForTimeout(1200) },
    figures: (p) => p.evaluate(() => [...document.querySelectorAll('.fr')].slice(0, 8).map((e) => { const r = e.querySelector('.r'); return (e.classList.contains('off') ? 'off ' : 'on ') + getComputedStyle(e).color + ' / ' + (r ? getComputedStyle(r).color : '-') + ' ' + (e as HTMLElement).innerText.replace(/\s+/g, ' ').slice(0, 40) })),
  },
  // 50: a friend game while its state loads (every answer held 2.5 s), and loaded
  {
    name: 'i50-friend-opening', url: '/?screen=play&state=fgame&latency=2500', waitFor: '[data-testid="friend-game-loading"], .play .loading', settle: 300,
    figures: boxes({ header: '.play > header', board: '.board-col', boardBox: '.board-col .board, .board-col [data-testid="skeleton"]', aside: '.play aside', opening: '.play aside .opening', moves: '.play aside [data-testid="play-moves"]', foot: '.play aside .foot', loading: '.play .loading' }),
  },
  {
    name: 'i50-friend-loaded', url: '/?screen=play&state=fgame', waitFor: 'aside[aria-label="Game"]',
    figures: boxes({ header: '.play > header', board: '.board-col', boardBox: '.board-col .board', aside: '.play aside', opening: '.play aside .opening', moves: '.play aside [data-testid="play-moves"]', foot: '.play aside .foot' }),
  },
  // 49: Puzzles while puzzle_status is unanswered (every answer held 4 s), and loaded
  { name: 'i49-puzzles-loading', url: '/?screen=puzzles&latency=4000', waitFor: '.page main', settle: 1200, figures: PUZZLE_BOXES },
  { name: 'i49-puzzles', url: '/?screen=puzzles', waitFor: 'dl.stats', figures: PUZZLE_BOXES },
  // 51: a rated session, the solution shown: the move list's rows (and Play's, in i51-play-moves, for the comparison)
  {
    name: 'i51-puzzle-moves', url: '/?screen=puzzles', waitFor: 'dl.stats',
    act: async (p) => { await p.getByRole('button', { name: /^Start rated/ }).click(); await p.locator('cg-board:visible').first().waitFor(); await p.waitForTimeout(1500); await p.getByRole('button', { name: 'View solution' }).first().click(); await p.waitForTimeout(1500) },
    figures: async (p) => ({ rows: await rowFigures('.list .mrow')(p), list: await boxes({ list: '.moves .list', panel: 'aside' })(p), fit: await fit('aside, aside *')(p) }),
  },
  { name: 'i51-play-moves', url: '/?screen=play&state=fgame', waitFor: 'aside[aria-label="Game"]', figures: rowFigures('[data-testid="play-moves"] .mrow') },
  // 52: Play's setup against each opponent: does the form still fit the panel without scrolling (scrollHeight against clientHeight)
  {
    name: 'i52-play-setup', url: '/?screen=play', waitFor: 'aside',
    figures: async (p) => {
      const out: Record<string, unknown> = {}
      for (const o of ['Stockfish', 'Humanlike', 'A friend']) {
        await p.getByRole('radio', { name: o }).click()
        await p.waitForTimeout(900)
        out[o] = await fit('aside .form')(p)
      }
      await p.getByRole('radio', { name: 'Stockfish' }).click()
      await p.waitForTimeout(400)
      return out
    },
  },
  // 52: Play in game against Stockfish (the panel's opening and foot paddings)
  { name: 'i52-play-game', url: '/?screen=play', act: startSf },
]

const server = await createServer({ configFile: resolve(desktop, 'vite.harness.config.ts'), server: { port, strictPort: true, host: '127.0.0.1' }, logLevel: 'silent' })
await server.listen()
const browser = await harnessBrowser.launch({ headless: true })
const figures: Record<string, unknown> = {}
for (const s of shots.filter((x) => !only || only.test(x.name))) {
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 })
  try {
    await page.goto('http://127.0.0.1:' + port + s.url)
    if (s.waitFor) await page.locator(s.waitFor).first().waitFor({ timeout: 20000 })
    else await page.locator('main, aside').first().waitFor({ timeout: 20000 })
    await page.waitForTimeout(s.settle ?? 2000)
    if (s.act) await s.act(page)
    await page.mouse.move(2, 890)
    await page.waitForTimeout(150)
    await page.screenshot({ path: join(out, s.name + '.png') })
    const f = { dom: await domChecks(page), item: s.figures ? await s.figures(page) : null }
    figures[s.name] = f
    console.log(s.name, 'ok', JSON.stringify(f).slice(0, 600))
  } catch (e) { console.log(s.name, 'ERR', String(e).slice(0, 300)); figures[s.name] = { error: String(e).slice(0, 300) } }
  await page.close()
}
writeFileSync(join(out, 'figures.json'), JSON.stringify(figures, null, 1))
await browser.close()
await server.close()
