/** UX-1 C friends: the before and after states (signed out in the real harness: the list and sign-up; the rest by the browser tests) */
import type { Page } from 'playwright'
import type { State } from './ux1Audit.ts'
const states: State[] = [
  { name: 'fr-friends', url: 'real.html?screen=friends' },
  { name: 'fr-friends-tab', url: 'real.html?screen=friends', act: async (p: Page) => { for (let i = 0; i < 14; i++) await p.keyboard.press('Tab') } },
  { name: 'fr-settings', url: 'real.html?screen=settings', act: async (p: Page) => { await p.locator('h2, h3', { hasText: 'Friends' }).first().scrollIntoViewIfNeeded().catch(() => {}) } },
]
export default states
