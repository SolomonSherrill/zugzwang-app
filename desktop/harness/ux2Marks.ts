/** UX-2 B marks: the before and after states on the real app (harness/ux1Audit.ts; review/scratch/ux2/fixes-marks.md).
 *   cd desktop && ZUGZWANG_DATA_DIR=<env>/data UX1_STATES=harness/ux2Marks.ts UX1_NO_SCREENS=1 UX1_SIZES=1440x900 node harness/ux1Audit.ts <dbdir> <out> */
import type { Page } from 'playwright'
import type { State } from './ux1Audit.ts'
const G = 'real.html?screen=review&game=3761'
const click = (t: string | RegExp, sel = 'button, [role="tab"]') => async (p: Page) => { await p.locator(sel, { hasText: t }).first().click({ timeout: 8000 }); await p.waitForTimeout(700) }
const seq = (...fs: ((p: Page) => Promise<void>)[]) => async (p: Page) => { for (const f of fs) await f(p) }
const states: State[] = [
  // 4 and F11: the Why trail's blue squares (what the explanation rests on) on the Blue theme, and the same on Stone
  // (ply 41: the card's Why? draws one blue square; ply 34: a blue square with the threat's red one, on a last-move square)
  { name: 'i04-blue-why', url: G + '&ply=41&boardTheme=blue', act: seq(click('Moves'), click('Why?', 'button')), mark: '.board-wrap:visible' },
  { name: 'i04-blue-why-threat', url: G + '&ply=34&boardTheme=blue', act: seq(click('Moves'), click('Why?', 'button')), mark: '.board-wrap:visible' },
  { name: 'i04-stone-why', url: G + '&ply=41', act: seq(click('Moves'), click('Why?', 'button')), mark: '.board-wrap:visible' },
  { name: 'i04-stone-why-threat', url: G + '&ply=34', act: seq(click('Moves'), click('Why?', 'button')), mark: '.board-wrap:visible' },
  // 5: Practice's hint (a green square on the piece to move) and its sentence
  { name: 'i05-practice-hint', url: 'real.html?screen=coach', act: seq(click(/Start practice/), async (p) => { await p.waitForTimeout(1500); await p.keyboard.press('h'); await p.waitForTimeout(600) }), mark: 'aside[aria-label="Practice"]' },
  // 8: the board column's edge (the coordinates' box) on Review, Play and Analysis
  { name: 'i08-review', url: G, mark: '.board-wrap:visible' },
  { name: 'i08-play', url: 'real.html?screen=play', mark: '.board-wrap:visible' },
  { name: 'i08-analysis', url: 'real.html?screen=analysis', mark: '.board-wrap:visible' },
  // 9: the eval bar (Review's Moves tab)
  { name: 'i09-evalbar', url: G + '&ply=20', act: click('Moves'), mark: '[data-testid="eval-bar"]' },
]
export default states
