/** UX-1 C trainer: the before and after states */
import type { Page } from 'playwright'
import type { State } from './ux1Audit.ts'
const click = (t: string | RegExp, sel = 'button, [role="tab"], a') => async (p: Page) => { await p.locator(sel, { hasText: t }).first().click({ timeout: 8000 }); await p.waitForTimeout(600) }
const seq = (...fs: ((p: Page) => Promise<void>)[]) => async (p: Page) => { for (const f of fs) await f(p) }
const states: State[] = [
  { name: 'tr-openings-loading', url: 'real.html?screen=trainer', delay: 3000, shootAt: 2000 },
  { name: 'tr-openings', url: 'real.html?screen=trainer' },
  { name: 'tr-explore-hover', url: 'real.html?screen=trainer', act: seq(click('Explore'), async (p) => { await p.locator('.card, article, li button').first().hover(); await p.waitForTimeout(300) }) },
  { name: 'tr-opening-page', url: 'real.html?screen=trainer', act: click(/Ruy Lopez/) },
  { name: 'tr-coach', url: 'real.html?screen=coach' },
]
export default states
