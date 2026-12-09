/** UX-1 C settings: the before and after states */
import type { Page } from 'playwright'
import type { State } from './ux1Audit.ts'
const scrollTo = (t: string) => async (p: Page) => { await p.locator('h2, h3', { hasText: t }).first().scrollIntoViewIfNeeded({ timeout: 6000 }); await p.waitForTimeout(400) }
const states: State[] = [
  { name: 'st-settings', url: 'real.html?screen=settings' },
  { name: 'st-settings-loading', url: 'real.html?screen=settings', delay: 3000, shootAt: 2000 },
  { name: 'st-book', url: 'real.html?screen=settings', act: scrollTo('Opening book') },
  { name: 'st-humanlike', url: 'real.html?screen=settings', act: scrollTo('Humanlike') },
  { name: 'st-sound', url: 'real.html?screen=settings', act: scrollTo('Sound') },
  { name: 'st-about', url: 'real.html?screen=settings', act: scrollTo('About') },
]
export default states
