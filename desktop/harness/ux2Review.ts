/** UX-2 B review: the before and after states on the real app (harness/ux1Audit.ts; review/scratch/ux2/fixes-review.md).
 *   cd desktop && ZUGZWANG_DATA_DIR=<env>/data UX1_STATES=harness/ux2Review.ts UX1_NO_SCREENS=1 UX1_SIZES=1440x900 node harness/ux1Audit.ts <dbdir> <out>
 * Each act logs what it found (the audit's stdout), so a state that did not reach its point says so. */
import type { Page } from 'playwright'
import type { State } from './ux1Audit.ts'
const G = 'real.html?screen=review&game=3761'
const click = (t: string | RegExp, sel = 'button, [role="tab"], [role="menuitem"], [role="radio"]') => async (p: Page) => { await p.locator(sel, { hasText: t }).first().click({ timeout: 8000 }); await p.waitForTimeout(700) }
const seq = (...fs: ((p: Page) => Promise<void>)[]) => async (p: Page) => { for (const f of fs) await f(p) }
const wait = (ms: number) => async (p: Page) => { await p.waitForTimeout(ms) }
const blur = async (p: Page) => { await p.evaluate(() => (document.activeElement as HTMLElement | null)?.blur()) }
const say = (name: string, sel: string) => async (p: Page) => {
  const t = await p.locator(sel).first().innerText({ timeout: 3000 }).catch(() => '(none)')
  console.log('  ' + name + ': ' + t.replace(/\s+/g, ' ').slice(0, 160))
}
/** a move on the board by two clicks (the orientation read from chessground's wrap) */
const boardMove = (uci: string) => async (p: Page) => {
  const box = (await p.locator('cg-board:visible').first().boundingBox())!
  const black = await p.locator('.cg-wrap:visible').first().evaluate((e) => e.classList.contains('orientation-black'))
  const s = box.width / 8
  for (const sq of [uci.slice(0, 2), uci.slice(2, 4)]) {
    const f = sq.charCodeAt(0) - 97, r = Number(sq[1]) - 1
    await p.mouse.click(box.x + (black ? 7 - f + 0.5 : f + 0.5) * s, box.y + (black ? r + 0.5 : 7 - r + 0.5) * s)
    await p.waitForTimeout(200)
  }
  await p.waitForTimeout(500)
}
/** WCAG contrast of the first match's text on its own background chain's first fill (opacity included), logged */
const contrastSay = (name: string, sel: string) => async (p: Page) => {
  const r = await p.locator(sel).first().evaluate((el) => {
    const parse = (c: string) => (c.match(/[\d.]+/g) ?? []).map(Number)
    let op = 1
    for (let a: Element | null = el; a; a = a.parentElement) op *= Number(getComputedStyle(a).opacity)
    let bgEl: Element | null = el
    while (bgEl && (parse(getComputedStyle(bgEl).backgroundColor)[3] ?? 1) === 0) bgEl = bgEl.parentElement
    const [r, g, b, a0 = 1] = parse(getComputedStyle(el).color)
    const [br, bgg, bb] = parse(getComputedStyle(bgEl!).backgroundColor)
    const al = a0 * op
    const f = (v: number) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4 }
    const lum = (c: number[]) => 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2])
    const l1 = lum([r * al + br * (1 - al), g * al + bgg * (1 - al), b * al + bb * (1 - al)]), l2 = lum([br, bgg, bb])
    return { color: getComputedStyle(el).color, opacity: op, size: getComputedStyle(el).fontSize, on: getComputedStyle(bgEl!).backgroundColor, ratio: Math.round(((Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05)) * 100) / 100 }
  }).catch((e) => String(e).slice(0, 80))
  console.log('  ' + name + ': ' + JSON.stringify(r))
}
const more = async (p: Page) => { await p.locator('header .actions button[aria-label="More actions"]').click({ timeout: 8000 }); await p.waitForTimeout(400) }
const states: State[] = [
  // 14, 21 and the explorer of 22: the fixture harness (harness/ux2ReviewMock.ts): the copy has no explorer download and
  // Your games is still being indexed in a fresh data folder
  // 15: "Check this line?" after two moves of his on the board (h4, h5 from the start)
  { name: 'i15-dont-ask', url: G + '&ply=0', act: seq(click('Moves'), blur, async (p) => { await p.keyboard.press('Home'); await p.waitForTimeout(500) }, boardMove('h2h4'), boardMove('h7h5'), say('ask', '[data-testid="check-ask"]'), contrastSay('dont-ask contrast', '[data-testid="check-ask-never"]'), contrastSay('not-now contrast', '[data-testid="check-ask"] button:nth-of-type(2)'), say('where', '.nav .where'), say('wrap', '.cg-wrap')), mark: '[data-testid="check-ask"]' },
  // 16: the focus on Review's Report tab, then → (before: the board steps; after: the Moves tab)
  { name: 'i16-tab-arrow', url: G + '&ply=20', act: seq(async (p) => { await p.locator('[role="tab"]', { hasText: 'Report' }).focus(); await p.keyboard.press('ArrowRight'); await p.waitForTimeout(700) }, say('selected tab', '[role="tab"][aria-selected="true"]'), say('where', '.nav .where')) },
  // 17: Analysis' command menu, its actions
  { name: 'i17-cmdk', url: 'real.html?screen=analysis', act: seq(async (p) => { await p.keyboard.press('Meta+k'); await p.waitForTimeout(700) }, say('menu', '[role="dialog"]')), scope: '[role="dialog"]' },
  // 18: Analysis, two moves, the focus on the first move, Shift+Enter (before: nothing opens)
  { name: 'i18-annotate', url: 'real.html?screen=analysis', act: seq(boardMove('e2e4'), boardMove('e7e5'), async (p) => { await p.locator('[role="grid"][aria-label="Moves"] .cell').first().focus(); await p.keyboard.press('Shift+Enter'); await p.waitForTimeout(700) }, say('popover', '.note-pop, [role="dialog"]'), say('grid', '[role="grid"][aria-label="Moves"]')) },
  // 20: ··· → Copy the position as FEN (before: the menu closes, nothing said); ⌘⇧C (the header's status)
  { name: 'i20-copy-menu', url: G + '&ply=20', act: seq(more, click('Copy the position as FEN', '[role="menuitem"]'), say('menu', 'header .over')) },
  { name: 'i20-copy-key', url: G + '&ply=20', act: seq(blur, async (p) => { await p.keyboard.press('Meta+Shift+c'); await p.waitForTimeout(400) }, say('header', '.review > header')) },
  // 22: Review's card, Check my line's card, the Report
  { name: 'i22-card', url: G + '&ply=21', act: click('Moves'), mark: 'aside' },
  { name: 'i22-check', url: G + '&ply=21', act: seq(click('Moves'), blur, async (p) => { await p.keyboard.press('l'); await p.waitForTimeout(700) }, say('check', '[data-testid="check-card"]')), mark: '[data-testid="check-card"]' },
  { name: 'i22-report', url: G, mark: 'aside' },
  // 11 (next pass): Analyse again's menu open, then Play from here (before: both open)
  { name: 'i11-play-from-here', url: G + '&ply=20', act: seq(click(/Analyse again/), click('Play from here', 'header .actions button'), say('dialogs', '.review > header')) },
]
export default states
