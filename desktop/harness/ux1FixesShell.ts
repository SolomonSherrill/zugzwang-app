/** UX-1 C shell: the before and after states (harness/ux1Audit.ts with UX1_STATES=harness/ux1FixesShell.ts UX1_NO_SCREENS=1) */
import type { Page } from 'playwright'
import type { State } from './ux1Audit.ts'
const DIALOG = '[role="dialog"], dialog[open], [aria-modal="true"]'
const focusOn = (sel: string) => async (p: Page) => { await p.keyboard.press('Tab'); await p.locator(sel).first().focus() }
const states: State[] = [
  { name: 'shell-focus-link', url: 'real.html?screen=home', act: focusOn('button.link') },
  { name: 'shell-focus-row', url: 'real.html?screen=home', act: focusOn('button.row') },
  { name: 'shell-cmdk-bottom', url: 'real.html?screen=home', scope: DIALOG, act: async (p) => { await p.keyboard.press('Meta+k'); await p.waitForTimeout(400); for (let i = 0; i < 40; i++) await p.keyboard.press('ArrowDown') } },
  { name: 'shell-shortcuts', url: 'real.html?screen=home', scope: DIALOG, act: async (p) => { await p.keyboard.press('Shift+Slash') } },
  { name: 'shell-home-import', url: 'real.html?screen=home', act: async (p) => { await p.locator('button', { hasText: 'Import PGN' }).first().click() } },
  { name: 'shell-search-hover', url: 'real.html?screen=home', act: async (p) => { await p.locator('button.search').first().hover() } },
]
export default states
