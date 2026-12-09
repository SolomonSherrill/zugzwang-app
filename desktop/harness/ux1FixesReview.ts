/** UX-1 C review: the before and after states */
import type { Page } from 'playwright'
import type { State } from './ux1Audit.ts'
const G = 'real.html?screen=review&game=3761'
const click = (t: string | RegExp, sel = 'button, [role="tab"], [role="menuitem"]') => async (p: Page) => { await p.locator(sel, { hasText: t }).first().click({ timeout: 6000 }); await p.waitForTimeout(500) }
const seq = (...fs: ((p: Page) => Promise<void>)[]) => async (p: Page) => { for (const f of fs) await f(p) }
const states: State[] = [
  { name: 'review-report', url: G },
  { name: 'review-depth-menu', url: G, act: click(/Analyse again/) },
  { name: 'review-two-popovers', url: G, act: seq(click(/Analyse again/), async (p) => { await p.locator('button[aria-label*="More"], button[aria-label*="more"], button:has-text("···")').first().click({ timeout: 6000 }); await p.waitForTimeout(500) }) },
  { name: 'review-moves-card', url: G + '&ply=21', act: click('Moves') },
  { name: 'review-moves-why', url: G + '&ply=21', act: seq(click('Moves'), click(/^Why/)) },
  { name: 'review-share', url: G, act: seq(async (p) => { await p.locator('button[aria-label*="More"], button[aria-label*="more"], button:has-text("···")').first().click({ timeout: 6000 }); await p.waitForTimeout(400) }, click(/Share|PGN/)) },
  { name: 'analysis-copy-fen', url: 'real.html?screen=analysis', act: click(/Copy FEN/) },
]
export default states
