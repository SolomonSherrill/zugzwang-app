/** UX-2 B shell: the beta build's states (Flag this): harness/ux1Audit.ts with ZUGZWANG_HARNESS_BETA=1.
 *   cd desktop && ZUGZWANG_HARNESS_BETA=1 ZUGZWANG_DATA_DIR=<env>/data UX1_STATES=harness/ux2ShellBeta.ts UX1_NO_SCREENS=1 UX1_SIZES=1440x900 node harness/ux1Audit.ts <dbdir> <out> */
import type { Page } from 'playwright'
import type { State } from './ux1Audit.ts'
const G = 'real.html?screen=review&game=3761&ply=21'
const moves = async (p: Page) => { await p.locator('[role="tab"]', { hasText: 'Moves' }).first().click({ timeout: 8000 }); await p.waitForTimeout(800) }
/** the ⚑'s colour, opacity and its contrast on the colour behind it (logged) */
const flagSay = async (p: Page) => {
  const r = await p.locator('.btn-flag:visible').first().evaluate((el) => {
    const parse = (c: string) => (c.match(/[\d.]+/g) ?? []).map(Number)
    let op = 1
    for (let a: Element | null = el; a; a = a.parentElement) op *= Number(getComputedStyle(a).opacity)
    let bgEl: Element | null = el
    while (bgEl && (parse(getComputedStyle(bgEl).backgroundColor)[3] ?? 1) === 0) bgEl = bgEl.parentElement
    const [r, g, b] = parse(getComputedStyle(el).color)
    const [br, bg, bb] = bgEl ? parse(getComputedStyle(bgEl).backgroundColor) : [16, 17, 19]
    const f = (v: number) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4 }
    const lum = (c: number[]) => 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2])
    const l1 = lum([r * op + br * (1 - op), g * op + bg * (1 - op), b * op + bb * (1 - op)]), l2 = lum([br, bg, bb])
    return { color: getComputedStyle(el).color, opacity: op, on: 'rgb(' + [br, bg, bb].join(',') + ')', ratio: Math.round(((Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05)) * 100) / 100 }
  }).catch((e) => String(e).slice(0, 120))
  console.log('  flag: ' + JSON.stringify(r))
}
const states: State[] = [
  // 35: the ⚑ beside the card (its contrast logged)
  { name: 'i35-flag', url: G, act: async (p) => { await moves(p); await flagSay(p) }, mark: '.btn-flag:visible' },
  // next pass: Flag this's note field, focused (its ring logged)
  {
    name: 'np-flag-note', url: G, mark: '.flag .form',
    act: async (p) => {
      await moves(p)
      await p.locator('.btn-flag:visible').first().click()
      await p.waitForTimeout(400)
      const ring = await p.locator('.flag .form input').evaluate((e) => { const cs = getComputedStyle(e); return { focused: document.activeElement === e, outline: cs.outlineStyle + ' ' + cs.outlineWidth + ' ' + cs.outlineColor, shadow: cs.boxShadow } })
      console.log('  note field: ' + JSON.stringify(ring))
    },
  },
]
export default states
