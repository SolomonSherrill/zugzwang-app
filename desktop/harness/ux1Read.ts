/** UX-1 D: the states shot for his read, the same list on main (today) and on ux1/proposals (proposed); State.mark is also saved cropped (<key>.crop.png) */
import type { Page } from 'playwright'
import type { State } from './ux1Audit.ts'
const click = (t: string | RegExp, sel = 'button, [role="tab"], a') => async (p: Page) => { await p.locator(sel, { hasText: t }).first().click({ timeout: 8000 }); await p.waitForTimeout(700) }
const scrollTo = (t: string) => async (p: Page) => { await p.locator('h2, h3', { hasText: t }).first().scrollIntoViewIfNeeded({ timeout: 6000 }); await p.waitForTimeout(400) }
const G = 'real.html?screen=review&game=3761'
const states: State[] = [
  { name: 'r-check', url: G + '&ply=63', mark: 'cg-container' },
  { name: 'r-threat', url: G + '&ply=21', act: async (p) => { await p.keyboard.press('x'); await p.waitForTimeout(5000) }, mark: '.cg-wrap' },
  { name: 'r-report', url: G, mark: '.moments, section:has-text("Key moments")' },
  { name: 'r-cmdk', url: 'real.html?screen=home', act: async (p) => { await p.keyboard.press('Meta+k'); await p.waitForTimeout(500); await p.keyboard.press('ArrowDown') }, mark: '[role="dialog"]' },
  { name: 'r-games', url: 'real.html?screen=games', mark: 'main' },
  { name: 'r-home', url: 'real.html?screen=home', mark: 'header' },
  { name: 'r-openings', url: 'real.html?screen=trainer', mark: 'main' },
  { name: 'r-repertoire', url: 'real.html?screen=trainer', act: click('Your repertoire'), mark: 'main' },
  { name: 'r-coach-loading', url: 'real.html?screen=coach', delay: 3000, shootAt: 1800 },
  { name: 'r-coach', url: 'real.html?screen=coach', mark: 'main' },
  { name: 'r-shortcuts', url: 'real.html?screen=trainer', act: async (p) => { await p.waitForTimeout(800); await p.keyboard.press('Shift+Slash'); await p.waitForTimeout(500); await p.locator('.sheet').evaluate((e) => { e.scrollTop = e.scrollHeight }).catch(() => {}) }, mark: '.sheet' },
  { name: 'r-appearance', url: 'real.html?screen=settings', act: scrollTo('Appearance'), mark: '[aria-label="Piece set"]' },
  { name: 'r-book', url: 'real.html?screen=settings', act: scrollTo('Opening book'), mark: 'section:has(h2:has-text("Opening book")), [data-testid="settings-book"]' },
]
export default states
