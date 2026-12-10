/** UX-2 B playgames: the before and after states on the real app (harness/ux1Audit.ts; review/scratch/ux2/fixes-playgames.md).
 *   cd desktop && ZUGZWANG_DATA_DIR=<env>/data UX1_STATES=harness/ux2Playgames.ts UX1_NO_SCREENS=1 UX1_SIZES=1440x900 node harness/ux1Audit.ts <dbdir> <out>
 * The copy has no puzzle set (Puzzles opens on "No puzzles yet"), so Puzzles' states and the game states are the fixture harness's
 * (harness/ux2PlaygamesMock.ts). Each act logs what it found, so a state that did not reach its point says so. */
import type { Page } from 'playwright'
import type { State } from './ux1Audit.ts'
const G = 'real.html?screen=review&game=3761&ply=20'
const click = (t: string | RegExp, sel = 'button, [role="radio"], [role="tab"]') => async (p: Page) => { await p.locator(sel, { hasText: t }).first().click({ timeout: 8000 }); await p.waitForTimeout(700) }
const seq = (...fs: ((p: Page) => Promise<void>)[]) => async (p: Page) => { for (const f of fs) await f(p) }
const say = (name: string, sel: string) => async (p: Page) => {
  const t = await p.locator(sel).first().innerText({ timeout: 3000 }).catch(() => '(none)')
  console.log('  ' + name + ': ' + t.replace(/\s+/g, ' ').slice(0, 200))
}
const states: State[] = [
  // 46, 52: Play's setup against Stockfish, then Humanlike (the words; the form's gaps)
  { name: 'i46-play-setup', url: 'real.html?screen=play', act: say('setup', 'aside') },
  { name: 'i46-play-human', url: 'real.html?screen=play', act: seq(click('Humanlike', '[role="radio"]'), say('setup', 'aside')) },
  // 46: Review → Play from here (the popover's words)
  { name: 'i46-pfh', url: G, act: seq(click('Play from here', 'header button'), say('popover', '[data-testid="play-from-here"]')), mark: '[data-testid="play-from-here"]' },
  // 48: Games' key hints, scrolled into view (below the fold at 1440 x 900)
  { name: 'i48-games-hints', url: 'real.html?screen=games', act: seq(async (p) => { await p.locator('.hints').first().scrollIntoViewIfNeeded({ timeout: 8000 }); await p.waitForTimeout(500) }, say('hints', '.hints')), mark: '.hints' },
  // 52: Games' top (the popovers' and the list's spacing) and Import PGN open
  { name: 'i52-games', url: 'real.html?screen=games' },
  { name: 'i52-games-import', url: 'real.html?screen=games', act: click('Import PGN', 'header button'), scope: '[role="dialog"]' },
  { name: 'i52-games-position', url: 'real.html?screen=games', act: click('Analyse a position', 'header button'), scope: '[role="dialog"]' },
]
export default states
