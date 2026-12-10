/** UX-2 B trainer: the before and after states on the real app (harness/ux1Audit.ts; review/scratch/ux2/fixes-trainer.md).
 *   cd desktop && ZUGZWANG_DATA_DIR=<env>/data UX1_STATES=harness/ux2Trainer.ts UX1_NO_SCREENS=1 UX1_SIZES=1440x900 node harness/ux1Audit.ts <dbdir> <out>
 * Each act logs what it found (the audit's stdout). The states the copy cannot reach are harness/ux2TrainerMock.ts's. */
import type { Page } from 'playwright'
import type { State } from './ux1Audit.ts'
const DIALOG = '[role="dialog"], dialog[open], [aria-modal="true"]'
const seq = (...fs: ((p: Page) => Promise<void>)[]) => async (p: Page) => { for (const f of fs) await f(p) }
const wait = (ms: number) => async (p: Page) => { await p.waitForTimeout(ms) }
const key = (k: string) => async (p: Page) => { await p.keyboard.press(k); await p.waitForTimeout(500) }
/** a tab of Openings, once its data is in (the copy's Openings can take 25 s to open) */
const tab = (t: 'repertoire' | 'explore') => async (p: Page) => {
  await p.getByTestId('repertoire').or(p.getByTestId('explore')).first().waitFor({ timeout: 60000 })
  await p.getByTestId('tab-' + t).click({ timeout: 15000 }); await p.waitForTimeout(800)
}
/** the opening's page: Ruy Lopez from whichever tab Openings opens on */
const ruy = async (p: Page) => {
  await p.getByTestId('repertoire').or(p.getByTestId('explore')).first().waitFor({ timeout: 20000 })
  await p.locator('button', { hasText: /^Ruy Lopez$/ }).first().click({ timeout: 8000 })
  await p.getByTestId('opening-name').waitFor({ timeout: 20000 })
  await p.waitForTimeout(1500)
}
/** the screen's title: its box (26: the title's x equal on every page screen) */
const title = async (p: Page) => {
  const b = await p.locator('h1:visible').first().boundingBox({ timeout: 8000 })
  console.log('  title x ' + (b ? Math.round(b.x * 10) / 10 + ' y ' + Math.round(b.y * 10) / 10 : '(none)'))
}
const say = (name: string, sel: string) => async (p: Page) => {
  const t = await p.locator(sel).first().innerText({ timeout: 3000 }).catch(() => '(none)')
  console.log('  ' + name + ': ' + t.replace(/\s+/g, ' ').slice(0, 200))
}
const active = (name: string) => async (p: Page) => {
  const a = await p.evaluate(() => { const e = document.activeElement as HTMLElement | null; return e ? e.tagName.toLowerCase() + ' "' + (e.getAttribute('aria-label') ?? e.innerText ?? '').trim().slice(0, 40) + '"' : '(none)' })
  console.log('  ' + name + ' focus: ' + a)
}
const states: State[] = [
  // 24: Coach while coach_overview is pending (every answer held 3 s, shot at 1.8 s)
  { name: 'i24-coach-loading', url: 'real.html?screen=coach', delay: 3000, shootAt: 1800 },
  // 25: the shortcuts sheet opened on Openings, scrolled to its end
  { name: 'i25-shortcuts', url: 'real.html?screen=trainer', scope: DIALOG, mark: '.sheet', act: seq(wait(800), key('Shift+Slash'), async (p) => { await p.locator('.sheet').evaluate((e) => { e.scrollTop = e.scrollHeight }).catch(() => {}); await p.waitForTimeout(300) }, say('groups', '.sheet')) },
  // 26: the title's x on Openings, Home and Games
  { name: 'i26-openings', url: 'real.html?screen=trainer', mark: '.fams header', act: title },
  { name: 'i26-home', url: 'real.html?screen=home', act: title },
  { name: 'i26-games', url: 'real.html?screen=games', act: title },
  // 9 (next pass): Openings loading (every answer held 3 s, shot at 2 s): the tab bar with the skeleton
  { name: 'i09-openings-loading', url: 'real.html?screen=trainer', delay: 3000, shootAt: 2000 },
  // 28, 30: Explore's bar and cards; Your repertoire's cards; the opening's page (its options); Insights' filters
  { name: 'i28-explore', url: 'real.html?screen=trainer', mark: '[data-section="bar"]', act: tab('explore') },
  { name: 'i30-repertoire', url: 'real.html?screen=trainer', mark: '[data-testid="repertoire"]', act: tab('repertoire') },
  { name: 'i28-opening-page', url: 'real.html?screen=trainer', mark: '[data-testid="line-options"]', act: ruy },
  { name: 'i28-insights', url: 'real.html?screen=insights', mark: '.filters', act: async (p) => {
    // the copy's insights answer takes over a minute: wait for the skeleton to go
    const t0 = Date.now()
    await p.waitForFunction(() => !document.querySelector('[data-testid="skeleton"]') && !!document.querySelector('.chart .tick'), null, { timeout: 240000 }).catch(() => console.log('  insights: still loading after 240 s'))
    console.log('  insights: loaded after ' + Math.round((Date.now() - t0) / 1000) + ' s more')
    await p.waitForTimeout(1000)
  } },
  // 10 (next pass): a card's ⋯ menu open; then opened from the keyboard and closed by Esc: where the focus is (also harness/ux2TrainerMock.ts)
  { name: 'i10-card-menu', url: 'real.html?screen=trainer', mark: '.menu', act: seq(tab('repertoire'), async (p) => { await p.locator('button.dots').first().click({ timeout: 8000 }); await p.waitForTimeout(400) }) },
  { name: 'i10-card-menu-esc', url: 'real.html?screen=trainer', act: seq(tab('repertoire'), async (p) => { await p.locator('button.dots').first().focus(); await p.keyboard.press('Enter'); await p.waitForTimeout(300); await p.keyboard.press('Tab'); await p.keyboard.press('Escape'); await p.waitForTimeout(300) }, active('after Esc')) },
  // 27, 31: training a line (the "Y" avatar; the footer's buttons)
  { name: 'i27-training', url: 'real.html?screen=trainer', mark: 'aside .foot', act: seq(ruy, async (p) => { await p.getByTestId('train-line').click({ timeout: 8000 }); await p.getByTestId('training-header').waitFor({ timeout: 20000 }); await p.waitForTimeout(2500) }, say('foot', 'aside .foot')) },
  // 27: Analyse a position (Home's button), the dialog's buttons
  { name: 'i27-position', url: 'real.html?screen=home', scope: DIALOG, mark: '[role="dialog"]', act: seq(async (p) => { await p.getByRole('button', { name: /^Analyse a (game|position)$/ }).first().click({ timeout: 8000 }); await p.waitForTimeout(600) }, say('actions', '[role="dialog"] .actions')) },
  // 11 (next pass): the description's credit link focused from the keyboard
  { name: 'i11-credit-focus', url: 'real.html?screen=trainer', mark: '[data-testid="opening-description"]', act: seq(ruy, async (p) => {
    const c = p.locator('[data-testid="opening-description"] a.credit').first()
    await c.focus({ timeout: 8000 }); await p.keyboard.press('Shift+Tab'); await p.keyboard.press('Tab'); await p.waitForTimeout(300)
    const s = await p.evaluate(() => { const a = document.activeElement as HTMLElement; const cs = getComputedStyle(a); return a.className + ' outline ' + cs.outlineStyle + ' ' + cs.outlineWidth + ' ' + cs.outlineColor + ' shadow ' + cs.boxShadow })
    console.log('  credit: ' + s)
  }) },
]
export default states
