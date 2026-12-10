import type { State } from './ux1Audit.ts'
const G = 'real.html?screen=review&game=3761'
const states: State[] = [
  { name: 'r-report', url: G, act: async (p) => { await p.locator('.moments .km').first().click({ timeout: 8000 }); await p.waitForTimeout(900) }, mark: '.moments' },
]
export default states
