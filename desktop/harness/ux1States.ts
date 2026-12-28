/** UX-1 B: the audit's states beyond each screen's first view (harness/ux1Audit.ts reads this with UX1_STATES=harness/ux1States.ts). */
import type { Page } from 'playwright'
import type { State } from './ux1Audit.ts'

const click = (text: string | RegExp, sel = 'button, [role="tab"], a') => async (p: Page) => { await p.locator(sel, { hasText: text }).first().click({ timeout: 6000 }) }
const seq = (...fs: ((p: Page) => Promise<void>)[]) => async (p: Page) => { for (const f of fs) { await f(p); await p.waitForTimeout(700) } }
const key = (k: string) => async (p: Page) => { await p.keyboard.press(k) }
const OFFLINE = { HTTPS_PROXY: 'http://127.0.0.1:9', HTTP_PROXY: 'http://127.0.0.1:9', https_proxy: 'http://127.0.0.1:9', http_proxy: 'http://127.0.0.1:9', ZUGZWANG_FRIENDS_URL: 'http://127.0.0.1:9' }
const DIALOG = '[role="dialog"], dialog[open], [aria-modal="true"]'
const GAME = Number(process.env.UX1_GAME ?? 3761)
const LONG_GAME = Number(process.env.UX1_LONG_GAME ?? 3756)
// Openings' tabs are inert while the book is indexed on the first open (DESIGN-1b D2: a 6 s click gave up on it)
const EXPLORE = async (p: Page) => { await p.getByTestId('tab-explore').click({ timeout: 60000 }); await p.getByTestId('explore-card').first().waitFor({ timeout: 60000 }) }

const states: State[] = [
  // first run and empty
  { name: 'welcome', url: 'real.html?screen=home', db: 'empty' },
  { name: 'empty-games', url: 'real.html?screen=games', db: 'empty' },
  { name: 'empty-insights', url: 'real.html?screen=insights', db: 'empty' },
  { name: 'empty-coach', url: 'real.html?screen=coach', db: 'empty' },
  { name: 'empty-puzzles', url: 'real.html?screen=puzzles', db: 'empty' },
  { name: 'empty-openings', url: 'real.html?screen=trainer', db: 'empty' },
  // loading: every reply held 4 s, shot at 1.5 s
  { name: 'loading-home', url: 'real.html?screen=home', delay: 4000, shootAt: 1500 },
  { name: 'loading-games', url: 'real.html?screen=games', delay: 4000, shootAt: 1500 },
  { name: 'loading-insights', url: 'real.html?screen=insights', delay: 4000, shootAt: 1500 },
  { name: 'loading-coach', url: 'real.html?screen=coach', delay: 4000, shootAt: 1500 },
  { name: 'loading-review', url: 'real.html?screen=review&game=' + GAME, delay: 4000, shootAt: 1500 },
  { name: 'loading-openings', url: 'real.html?screen=trainer', delay: 4000, shootAt: 1500 },
  // offline and error
  { name: 'offline-friends', url: 'real.html?screen=friends', env: OFFLINE },
  { name: 'offline-settings', url: 'real.html?screen=settings', env: OFFLINE },
  { name: 'offline-openings-explore', url: 'real.html?screen=trainer', env: OFFLINE, act: EXPLORE },
  { name: 'sidecar-died-home', url: 'real.html?screen=home', kill: true },
  // long names
  { name: 'long-home', url: 'real.html?screen=home', db: 'long' },
  { name: 'long-games', url: 'real.html?screen=games', db: 'long' },
  { name: 'long-review', url: 'real.html?screen=review&game=' + LONG_GAME, db: 'long' },
  { name: 'long-coach', url: 'real.html?screen=coach', db: 'long' },
  // dialogs and tabs
  { name: 'command-menu', url: 'real.html?screen=home', act: key('Meta+k'), scope: DIALOG },
  { name: 'shortcuts', url: 'real.html?screen=home', act: key('Shift+Slash'), scope: DIALOG },
  { name: 'import-pgn', url: 'real.html?screen=games', act: click('Import PGN'), scope: DIALOG },
  { name: 'analyse-position', url: 'real.html?screen=games', act: click(/Analyse a position/), scope: DIALOG },
  { name: 'review-moves-tab', url: 'real.html?screen=review&game=' + GAME, act: click('Moves') },
  { name: 'openings-explore', url: 'real.html?screen=trainer', act: EXPLORE },
  { name: 'coach-practice', url: 'real.html?screen=coach', act: click('Practice') },
  { name: 'coach-spar', url: 'real.html?screen=coach', act: click('Spar') },
  { name: 'play-in-progress', url: 'real.html?screen=play', act: seq(click(/Start the game/)) },
  { name: 'puzzles-rated', url: 'real.html?screen=puzzles', act: click('Start rated') },
  // Settings is one page on the desktop: About is its last section, not a tab (DESIGN-1b D2)
  { name: 'settings-about', url: 'real.html?screen=settings', act: async (p) => { await p.locator('#s-about').scrollIntoViewIfNeeded({ timeout: 6000 }); await p.locator('#s-about').evaluate((e) => e.scrollIntoView({ block: 'start' })) } },
]
export default states
