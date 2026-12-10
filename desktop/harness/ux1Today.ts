/** UX-1 D: today's screenshots for his read, each with the box the read page draws (State.mark) */
import type { Page } from 'playwright'
import type { State } from './ux1Audit.ts'
const click = (t: string | RegExp, sel = 'button, [role="tab"], a') => async (p: Page) => { await p.locator(sel, { hasText: t }).first().click({ timeout: 8000 }); await p.waitForTimeout(700) }
const scrollTo = (t: string) => async (p: Page) => { await p.locator('h2, h3', { hasText: t }).first().scrollIntoViewIfNeeded({ timeout: 6000 }); await p.waitForTimeout(400) }
const G = 'real.html?screen=review&game=3761'
const states: State[] = [
  { name: 't-review-card', url: G + '&ply=21', act: click('Moves'), mark: '[data-testid="card-legend"]' },
  { name: 't-review-check', url: G + '&ply=64', act: click('Moves'), mark: 'cg-board' },
  { name: 't-review-report', url: G, mark: 'section:has-text("Key moments"), .moments' },
  { name: 't-review-header', url: G, mark: 'header .actions' },
  { name: 't-analysis', url: 'real.html?screen=analysis', mark: 'cg-board' },
  { name: 't-home', url: 'real.html?screen=home', mark: 'button:has-text("Analyse a game")' },
  { name: 't-home-latest', url: 'real.html?screen=home', mark: '.card.latest' },
  { name: 't-shortcuts', url: 'real.html?screen=home', act: async (p) => { await p.keyboard.press('Shift+Slash') }, mark: '.sheet' },
  { name: 't-cmdk', url: 'real.html?screen=home', act: async (p) => { await p.keyboard.press('Meta+k') }, mark: '[role="dialog"]' },
  { name: 't-openings', url: 'real.html?screen=trainer', mark: 'main.content header' },
  { name: 't-explore', url: 'real.html?screen=trainer', act: click('Explore'), mark: '[role="radiogroup"], .seg' },
  { name: 't-opening-page', url: 'real.html?screen=trainer', act: click(/Ruy Lopez/), mark: 'button:has-text("Play it")' },
  { name: 't-coach', url: 'real.html?screen=coach', mark: '.spar' },
  { name: 't-coach-loading', url: 'real.html?screen=coach', delay: 3000, shootAt: 1800 },
  { name: 't-puzzles-loading', url: 'real.html?screen=puzzles', delay: 3000, shootAt: 1800 },
  { name: 't-play', url: 'real.html?screen=play' },
  { name: 't-games', url: 'real.html?screen=games', mark: 'kbd, .hint' },
  { name: 't-settings', url: 'real.html?screen=settings', mark: 'nav, aside' },
  { name: 't-settings-appearance', url: 'real.html?screen=settings', act: scrollTo('Appearance'), mark: '[aria-label="Piece set"]' },
  { name: 't-settings-book', url: 'real.html?screen=settings', act: scrollTo('Opening book'), mark: 'section:has(h2:has-text("Opening book"))' },
  { name: 't-friends', url: 'real.html?screen=friends' },
  { name: 't-welcome', url: 'real.html?screen=home', db: 'empty' },
  { name: 't-insights', url: 'real.html?screen=insights' },
]
export default states
