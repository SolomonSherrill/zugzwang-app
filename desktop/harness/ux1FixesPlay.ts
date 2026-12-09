/** UX-1 C playgames: the before and after states */
import type { Page } from 'playwright'
import type { State } from './ux1Audit.ts'
const click = (t: string | RegExp, sel = 'button, [role="radio"], [role="tab"], label') => async (p: Page) => { await p.locator(sel, { hasText: t }).first().click({ timeout: 6000 }); await p.waitForTimeout(500) }
const seq = (...fs: ((p: Page) => Promise<void>)[]) => async (p: Page) => { for (const f of fs) await f(p) }
const states: State[] = [
  { name: 'pg-play-from-here', url: 'real.html?screen=analysis', act: click(/Play from here/) },
  { name: 'pg-games-sort', url: 'real.html?screen=games', act: click(/Newest first|Oldest first|Sort/) },
  { name: 'pg-games-import-esc', url: 'real.html?screen=games', act: seq(click('Import PGN'), async (p) => { await p.keyboard.press('Escape'); await p.waitForTimeout(400) }) },
  { name: 'pg-play-hover', url: 'real.html?screen=play', act: async (p) => { await p.locator('label, button, [role="radio"]', { hasText: 'Humanlike' }).first().hover() } },
]
export default states
