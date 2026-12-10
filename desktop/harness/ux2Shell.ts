/** UX-2 B shell: the before and after states on the real app (harness/ux1Audit.ts; review/scratch/ux2/fixes-shell.md).
 *   cd desktop && ZUGZWANG_DATA_DIR=<env>/data UX1_STATES=harness/ux2Shell.ts UX1_NO_SCREENS=1 UX1_SIZES=1440x900 node harness/ux1Audit.ts <dbdir> <out>
 * Each act logs what it found (the audit's stdout). The states the copy cannot reach are harness/ux2ShellMock.ts's. */
import type { Page } from 'playwright'
import type { State } from './ux1Audit.ts'
const DIALOG = '[role="dialog"], dialog[open], [aria-modal="true"]'
const seq = (...fs: ((p: Page) => Promise<void>)[]) => async (p: Page) => { for (const f of fs) await f(p) }
const wait = (ms: number) => async (p: Page) => { await p.waitForTimeout(ms) }
const say = (name: string, sel: string) => async (p: Page) => {
  const t = await p.locator(sel).first().innerText({ timeout: 3000 }).catch(() => '(none)')
  console.log('  ' + name + ': ' + t.replace(/\s+/g, ' ').slice(0, 160))
}
const key = (k: string) => async (p: Page) => { await p.keyboard.press(k); await p.waitForTimeout(500) }
/** Home's button for the Analyse a position dialog (named "Analyse a game" before UX-2) */
const analyseBtn = async (p: Page) => { await p.getByRole('button', { name: /^Analyse a (game|position)$/ }).first().click({ timeout: 8000 }); await p.waitForTimeout(600) }
const states: State[] = [
  // 32, 42: Home (the header's buttons, the sidebar)
  { name: 'i32-home', url: 'real.html?screen=home', mark: 'header .actions', act: say('actions', 'header .actions') },
  // 34: ⌘K, the second option highlighted (the fill and its ↵ hint box)
  { name: 'i34-cmdk', url: 'real.html?screen=home', scope: DIALOG, act: seq(key('Meta+k'), key('ArrowDown'), say('active', '[role="option"][aria-selected="true"]')), mark: '[role="dialog"]' },
  // 34: a selected segment (Review's Moves tab: the engine lines / explorer switch, ui/SegmentedControl)
  { name: 'i34-segment', url: 'real.html?screen=review&game=3761&ply=20', mark: '[data-testid="review-pane-switch"]', act: seq(async (p) => { await p.locator('[role="tab"]', { hasText: 'Moves' }).first().click({ timeout: 8000 }); await p.waitForTimeout(700); await p.evaluate(() => (document.activeElement as HTMLElement | null)?.blur()) }, say('segment', '[data-testid="review-pane-switch"] [aria-checked="true"]')) },
  // 42: Review's player strips (the clock's and the avatar's type on the scale): their boxes logged
  { name: 'i42-review', url: 'real.html?screen=review&game=3761&ply=20', mark: '.strip', act: async (p) => {
    const b = await p.locator('.strip').evaluateAll((els) => els.map((e) => { const r = e.getBoundingClientRect(); const c = e.querySelector('.clock')?.getBoundingClientRect(); return Math.round(r.width) + 'x' + Math.round(r.height) + '@' + Math.round(r.left) + ',' + Math.round(r.top) + (c ? ' clock ' + Math.round(c.width) + 'x' + Math.round(c.height) : '') }))
    console.log('  strips: ' + b.join(' | '))
  } },
  // 36: the welcome (a new install: an empty database) and the walkthrough ("Show me around again" from ⌘K)
  { name: 'i36-welcome', url: 'real.html?screen=home', db: 'empty', act: say('welcome', 'main') },
  { name: 'i36-tour', url: 'real.html?screen=home', act: seq(key('Meta+k'), async (p) => { await p.keyboard.type('Show me around'); await p.waitForTimeout(300) }, key('Enter'), wait(1500), say('tour', 'main')) },
  // 39: the primary button under the pointer (Home's New game)
  { name: 'i39-primary-hover', url: 'real.html?screen=home', mark: 'header .actions', act: seq(async (p) => { await p.locator('button.btn.primary:visible').first().hover(); await p.waitForTimeout(400) }, say('primary', 'button.btn.primary:visible')) },
  // 41: Home's Analyse a position dialog and Games' Import PGN, the keyboard pass scoped to the dialog
  { name: 'i41-position', url: 'real.html?screen=home', scope: DIALOG, act: analyseBtn, mark: '[role="dialog"]' },
  { name: 'i41-import', url: 'real.html?screen=games', scope: DIALOG, act: async (p) => { await p.locator('header button', { hasText: 'Import PGN' }).first().click({ timeout: 8000 }); await p.waitForTimeout(600) }, mark: '[role="dialog"]' },
  // 42, 44: the shortcuts sheet (its scrim, shadow, padding)
  { name: 'i44-sheet', url: 'real.html?screen=home', scope: DIALOG, act: key('Shift+Slash'), mark: '[role="dialog"]' },
  // 44: the frame meter (` key)
  { name: 'i44-meter', url: 'real.html?screen=home', act: seq(key('Backquote'), wait(1200)) },
  // 44: Home's skeleton (every answer held 4 s, shot at 2 s): the shimmer and the placeholders' greys
  { name: 'i44-skeleton', url: 'real.html?screen=home', delay: 4000, shootAt: 2000 },
]
export default states
