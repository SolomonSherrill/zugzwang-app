/** UX-1 B: warm opens, the app up on Home, each screen opened from the sidebar (two tours); times in window.__ux1Warm */
import type { Page } from 'playwright'
import type { State } from './ux1Audit.ts'
async function settled(p: Page, max = 30000): Promise<number | null> {
  const t0 = Date.now(); let quiet = 0
  while (Date.now() - t0 < max) {
    const busy = await p.evaluate(() => {
      const log = (window as unknown as { __realLog?: { reqs: { answered: number | null; method: string }[] } }).__realLog
      const pending = log ? log.reqs.filter((r) => r.answered === null && !/subscribe|wait|watch|engine_analyse|analysis_live|_stream|trainer_background/.test(r.method)).length : 0
      const sk = [...document.querySelectorAll('[data-testid="skeleton"], span.ph')].some((e) => (e as HTMLElement).getBoundingClientRect().width > 0)
      return pending > 0 || sk
    }).catch(() => true)
    if (busy) quiet = 0; else if (!quiet) quiet = Date.now(); else if (Date.now() - quiet >= 400) return quiet - t0
    await p.waitForTimeout(50)
  }
  return null
}
const LABELS = ['Games', 'Play', 'Puzzles', 'Openings', 'Coach', 'Insights', 'Analysis', 'Friends', 'Settings', 'Home']
const tour = async (p: Page) => {
  const out: string[] = []
  for (let round = 1; round <= 2; round++) for (const l of LABELS) {
    const btn = p.locator('nav.sidebar button.item', { hasText: new RegExp('^' + l) }).first()
    const t = Date.now(); await btn.click({ timeout: 5000 }); const s = await settled(p)
    out.push('round ' + round + ' ' + l + ': ' + (s === null ? '> 30000 (did not settle)' : Date.now() - t - 400) + ' ms')
  }
  await p.evaluate((o) => { (window as unknown as { __ux1Warm: string[] }).__ux1Warm = o }, out)
  console.log(out.join('\n'))
}
const states: State[] = [{ name: 'warm-tour', url: 'real.html?screen=home', act: tour }]
export default states
