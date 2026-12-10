import type { Page } from 'playwright'
import type { State } from './ux1Audit.ts'
const probe = (wait: number) => async (p: Page) => {
  for (const t of [5000, 15000, wait]) {
    await p.waitForTimeout(t === 5000 ? 5000 : t - (t === 15000 ? 5000 : 15000))
    const r = await p.evaluate(() => {
      const els = [...document.querySelectorAll('[data-testid="skeleton"], .ph')].filter((e) => (e as HTMLElement).getBoundingClientRect().width > 0)
      const log = (window as unknown as { __realLog?: { reqs: { answered: number | null; method: string; sent: number }[] } }).__realLog
      return { n: els.length, els: els.slice(0, 8).map((e) => { let a: Element | null = e; const path: string[] = []; for (let i = 0; i < 4 && a; i++, a = a.parentElement) path.push(a.tagName.toLowerCase() + '.' + String((a as HTMLElement).className).split(' ').filter((c) => !c.startsWith('svelte-')).join('.')); return path.join(' < ') + ' [' + (e.getAttribute('aria-label') ?? '') + ']' }), pending: log?.reqs.filter((x) => x.answered === null).map((x) => x.method + '@' + Math.round(performance.now() - x.sent)) }
    })
    console.log('PROBE', t, JSON.stringify(r))
  }
}
const states: State[] = [
  { name: 'probe-coach', url: 'real.html?screen=coach', shootAt: 100, act: probe(45000) },
  { name: 'probe-insights', url: 'real.html?screen=insights', shootAt: 100, act: probe(60000) },
]
export default states
