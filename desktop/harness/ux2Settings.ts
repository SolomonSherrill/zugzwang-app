/** UX-2 B settings: the before and after states on the real app (harness/ux1Audit.ts; review/scratch/ux2/fixes-settings.md).
 *   cd desktop && ZUGZWANG_DATA_DIR=<env>/data UX1_STATES=harness/ux2Settings.ts UX1_NO_SCREENS=1 UX1_SIZES=1440x900 node harness/ux1Audit.ts <dbdir> <out>
 * Each act logs its DOM figures (the audit's stdout). About failing and Friends loading are harness/ux2SettingsMock.ts's. */
import type { Page } from 'playwright'
import type { State } from './ux1Audit.ts'
const seq = (...fs: ((p: Page) => Promise<void>)[]) => async (p: Page) => { for (const f of fs) await f(p) }
const scrollTo = (t: string) => async (p: Page) => {
  await p.locator('h2', { hasText: t }).first().evaluate((e) => e.closest('section')!.scrollIntoView({ block: 'start' }))
  await p.waitForTimeout(500)
}
/** 53: the five piece sets' boxes (one row: one top), the row's overflow, the last set's right edge against the row's */
const pieces = async (p: Page) => {
  const f = await p.evaluate(() => {
    const g = document.querySelector('[aria-label="Piece set"]') as HTMLElement
    const r = g.getBoundingClientRect()
    const bs = [...g.querySelectorAll('[role="radio"]')].map((b) => b.getBoundingClientRect())
    const sw = [...g.querySelectorAll('.swatch')].map((b) => b.getBoundingClientRect())
    const gaps = bs.slice(1).map((b, i) => Math.round((b.left - bs[i].right) * 10) / 10)
    return 'tops ' + bs.map((b) => Math.round(b.top)).join(',') + '; swatch widths ' + sw.map((b) => Math.round(b.width)).join(',') + '; gaps ' + gaps.join(',') +
      '; row ' + Math.round(r.width) + ' wide, scrollWidth ' + g.scrollWidth + ' clientWidth ' + g.clientWidth + '; last right ' + Math.round(bs[bs.length - 1].right) + ' row right ' + Math.round(r.right)
  })
  console.log('  pieces: ' + f)
}
/** 56: the sections top to bottom */
const order = async (p: Page) => {
  const o = await p.evaluate(() => [...document.querySelectorAll('main section h2')].map((h) => h.textContent!.trim()).join(' | '))
  console.log('  order: ' + o)
}
/** 58: a section's box and its body's rows (heights, the gaps between them) */
const rows = (t: string) => async (p: Page) => {
  const f = await p.evaluate((t) => {
    const h = [...document.querySelectorAll('main section h2')].find((x) => x.textContent!.trim() === t)!
    const s = h.closest('section')!
    const body = s.querySelector('.body') as HTMLElement
    const lead = s.querySelector('.lead') as HTMLElement
    const sr = s.getBoundingClientRect(), br = body.getBoundingClientRect(), lr = lead.getBoundingClientRect()
    return 'section ' + Math.round(sr.height) + ' high; lead to body ' + Math.round(br.left - lr.right) + ' px; body scrollWidth ' + body.scrollWidth + ' clientWidth ' + body.clientWidth
  }, t)
  console.log('  ' + t + ': ' + f)
}
const states: State[] = [
  // 56: the page's top; the order logged
  { name: 'i56-settings', url: 'real.html?screen=settings', act: order },
  // 53: Appearance (the piece sets)
  { name: 'i53-appearance', url: 'real.html?screen=settings', act: seq(scrollTo('Appearance'), pieces, rows('Appearance')), mark: 'section:has(#s-appearance)' },
  // 58: the sections whose spacing is snapped
  { name: 'i58-accounts', url: 'real.html?screen=settings', act: seq(scrollTo('Accounts'), rows('Accounts')), mark: 'section:has(#s-accounts)' },
  { name: 'i58-engine', url: 'real.html?screen=settings', act: seq(scrollTo('Engine'), rows('Engine')), mark: 'section:has(#s-engine)' },
  { name: 'i58-humanlike', url: 'real.html?screen=settings', act: seq(scrollTo('Humanlike model'), rows('Humanlike model')), mark: 'section:has(#s-maia)' },
  { name: 'i58-book', url: 'real.html?screen=settings', act: seq(scrollTo('Opening book'), rows('Opening book')), mark: 'section:has(#s-book)' },
  { name: 'i58-sound', url: 'real.html?screen=settings', act: seq(scrollTo('Sound'), rows('Sound')), mark: 'section:has(#s-sound)' },
  { name: 'i58-friends', url: 'real.html?screen=settings', act: seq(scrollTo('Friends'), rows('Friends')), mark: 'section:has(#s-friends)' },
  { name: 'i58-backups', url: 'real.html?screen=settings', act: seq(scrollTo('Backups'), rows('Backups')), mark: 'section:has(#s-backups)' },
  { name: 'i58-about', url: 'real.html?screen=settings', act: seq(scrollTo('About'), rows('About')), mark: 'section:has(#s-about)' },
]
export default states
