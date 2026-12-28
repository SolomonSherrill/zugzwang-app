/** DESIGN-1 D: the taste calls of his read the website cannot show (Insights is not on the website's rail; its 7-game library draws no
 *  resigned part; the explorer's dot): the desktop harness (harness/ux1Audit.ts with UX1_STATES=harness/design1Taste.ts, UX1_NO_SCREENS=1,
 *  run by tools/design1/taste_shots.mjs on a copy of the made-up WEB-1c library). Each pair is today's screen and the proposed one, the
 *  change drawn by a style added before the app starts (nothing in the source); the box around the mark is the .crop.png. */
import type { Page } from 'playwright'
import type { State } from './ux1Audit.ts'

const style = (css: string) => `addEventListener('DOMContentLoaded', () => { const s = document.createElement('style'); s.textContent = ${JSON.stringify(css)}; document.head.append(s) })`
const into = (sel: string) => async (p: Page) => { await p.locator(sel).first().scrollIntoViewIfNeeded({ timeout: 20000 }); await p.waitForTimeout(400) }
const GAME = Number(process.env.UX1_GAME ?? 1)
const AX = '[data-testid="analysis-explorer"]'
const RX = '[data-testid="review-explorer"]'
const FILTERS = '[role="toolbar"][aria-label="Filters"]'
// Review's explorer on "Your games" (no book needed: the library's own games), the game's next move marked (.here), the pointer on it
const explorerHover = async (p: Page) => {
  await p.getByRole('tab', { name: 'Moves' }).click({ timeout: 20000 })
  await p.locator('[data-testid="review-pane-switch"]').getByRole('radio', { name: 'Explorer' }).click({ timeout: 20000 })
  await p.getByRole('tablist', { name: 'Explorer source' }).getByRole('tab', { name: 'Your games' }).click({ timeout: 20000 })
  await p.locator(RX + ' button.row').first().waitFor({ timeout: 30000 })
  const here = p.locator(RX + ' button.row.here').first()
  await ((await here.count()) ? here : p.locator(RX + ' button.row').first()).hover()
  await p.waitForTimeout(600)
}
const DOT_STILL = AX + ' .pulse, ' + AX + ' .pulse-dot { animation: none !important; }'   // the dot caught at full strength, not mid-pulse (both shots)

const states: State[] = [
  // the made-up library has no resigned game (5 mates, 2 on time), so the part has no width: both shots give it 30 % (the same in both)
  { name: 'taste-engine-grey-today', url: 'real.html?screen=insights', act: into('section:has(.ebar)'), mark: 'section:has(.ebar)', init: style('.ebar .rs { width: 30% !important; }') },
  { name: 'taste-engine-grey-proposed', url: 'real.html?screen=insights', act: into('section:has(.ebar)'), mark: 'section:has(.ebar)', init: style('.ebar .rs { width: 30% !important; background: var(--text-3) !important; }') },
  { name: 'taste-small-radii-today', url: 'real.html?screen=insights', act: into('.heat'), mark: '.heat' },
  { name: 'taste-small-radii-proposed', url: 'real.html?screen=insights', act: into('.heat'), mark: '.heat', init: style('.heat .cell { border-radius: var(--radius-board) !important; }') },
  { name: 'taste-disabled-close-today', url: 'real.html?screen=insights', act: into(FILTERS), mark: FILTERS },
  { name: 'taste-disabled-close-proposed', url: 'real.html?screen=insights', act: into(FILTERS), mark: FILTERS, init: style('button:disabled { outline: 1px dashed var(--border-strong) !important; outline-offset: -1px; }') },
  { name: 'taste-explorer-hover-today', url: `real.html?screen=review&game=${GAME}&ply=4`, act: explorerHover, mark: RX },
  { name: 'taste-explorer-hover-proposed', url: `real.html?screen=review&game=${GAME}&ply=4`, act: explorerHover, mark: RX, init: style(RX + ' button.row:hover { background: var(--surface) !important; }') },
  // every reply held 4 s, shot at 2.5 s: the explorer still looking the start position up
  { name: 'taste-loading-dot-today', url: 'real.html?screen=analysis', delay: 4000, shootAt: 2500, mark: AX, init: style(DOT_STILL) },
  { name: 'taste-loading-dot-proposed', url: 'real.html?screen=analysis', delay: 4000, shootAt: 2500, mark: AX, init: style(DOT_STILL + AX + ' .pulse { width: 6px !important; height: 6px !important; background: var(--primary) !important; }') },
]
export default states
