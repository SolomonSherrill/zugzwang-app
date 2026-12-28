/** DESIGN-1 D: the ideas' recordings on the desktop build (harness/ux1Audit.ts with UX1_STATES=harness/design1Ideas.ts, UX1_NO_SCREENS=1,
 *  UX1_NO_KB=1, UX1_VIDEO=<dir>): the moment each changes, played. DESIGN-1b: on in every build (his yes), so nothing is switched on first. */
import { writeFileSync } from 'node:fs'
import type { State } from './ux1Audit.ts'

const wait = (ms: number) => new Promise<void>((r) => setTimeout(r, ms))

/** what each act read from the page while its idea ran (written to UX1_VIDEO/probes.json at the end) */
export const probes: Record<string, unknown> = {}
process.on('exit', () => { if (process.env.UX1_VIDEO) writeFileSync(process.env.UX1_VIDEO + '/probes.json', JSON.stringify(probes, null, 1)) })

const states: State[] = [
  {
    name: 'idea-confirm-drain', url: 'real.html?screen=play',
    act: async (p) => {
      await p.locator('button, [role="tab"], a').filter({ hasText: /Start the game/ }).first().click()
      await wait(2500)
      const resign = p.locator('.two button').last()
      await resign.waitFor({ timeout: 60000 }).catch(async () => { probes['confirm-drain-screen'] = (await p.locator('main').first().innerText()).replace(/\s+/g, ' ').slice(0, 600) })
      await resign.click()
      await wait(400)
      probes['confirm-drain'] = await p.evaluate(() => { const b = document.querySelector('.two button[aria-pressed="true"]'); return b ? getComputedStyle(b, '::after').animationName : 'no armed button' })
      await wait(3200)
    },
  },
  {
    name: 'idea-bars-tween', url: 'real.html?screen=insights',
    act: async (p) => {
      await wait(1500)
      const g = p.getByRole('radiogroup', { name: 'Colour' })
      probes['bars-tween'] = await p.evaluate(() => { const f = document.querySelector('.fill, .wdl .bar > span'); return f ? getComputedStyle(f).transitionProperty + ' ' + getComputedStyle(f).transitionDuration : 'no bar' })
      await g.getByRole('radio').nth(1).click()
      await wait(1500)
      await g.getByRole('radio').nth(2).click()
      await wait(1500)
      await g.getByRole('radio').nth(0).click()
      await wait(1500)
    },
  },
  {
    name: 'idea-switch-slide', url: 'real.html?screen=settings',
    act: async (p) => {
      const slide: string[] = []
      probes['switch-slide'] = slide
      const s = p.getByRole('switch', { name: /Show legal moves/ }).first()
      await s.scrollIntoViewIfNeeded()
      await wait(800)
      for (let i = 0; i < 4; i++) {
        await s.click()
        await wait(700)
        slide.push(await s.evaluate((el) => { const k = el.querySelector('.knob'); return k ? getComputedStyle(k).transform : 'no knob' }))
      }
    },
  },
  {
    name: 'idea-menu-confirm', url: 'real.html?screen=home',
    act: async (p) => {
      await wait(1000)
      await p.getByRole('button', { name: /Search or jump to/ }).first().click()
      await wait(600)
      await p.keyboard.type('Insights', { delay: 80 })
      await wait(400)
      await p.evaluate(() => { const w = window as unknown as { __chosen: number }; w.__chosen = 0; new MutationObserver(() => { if (document.querySelector('button.chosen')) w.__chosen++ }).observe(document.body, { subtree: true, attributes: true, attributeFilter: ['class'], childList: true }) })
      await p.keyboard.press('Enter')
      await wait(300)
      probes['menu-confirm'] = await p.evaluate(() => (window as unknown as { __chosen: number }).__chosen)
      await wait(1500)
    },
  },
]
export default states
