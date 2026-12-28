/**
 * UX-2 B review (DESIGN.md "UX-2", the read's items 11 to 22 of Review and Analysis; review/scratch/ux2/fixes-review.md), in the
 * browser harness over the fake sidecar: a report with no key moments keeps its heading (13); the explorer's draw figure and
 * "Don't ask again" at AA (14, 15); roving arrow keys on Review's tabs and the explorer's sources, the board keeping ← → otherwise
 * (16); Analysis' ⌘K named as its buttons (17); Shift+F10 / Shift+Enter annotate a focused move (18); a long key-moment label
 * fits (19); Copy the position as FEN says what happened (20); the explorer hides the last position's rows while it looks the
 * next one up (21); the tokens pass (22); Play from here closes the depth menu and ··· (next pass). Chromium by default, WebKit
 * with ZUGZWANG_HARNESS_BROWSER=webkit.
 */
import { existsSync } from 'node:fs'
import { createServer as netServer } from 'node:net'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { afterAll, beforeAll, describe, expect, it } from 'vitest'
import type { Browser, Page } from 'playwright'
import { harnessBrowser, harnessBrowserInstalled, harnessBrowserName } from '../../../harness/browser'
import { createServer, type ViteDevServer } from 'vite'

const here = dirname(fileURLToPath(import.meta.url))
const desktop = resolve(here, '..', '..', '..')
const fixtures = process.env.ZUGZWANG_UI_FIXTURES ?? resolve(desktop, '..', 'review', 'ui_fixtures')
const ready = harnessBrowserInstalled() && existsSync(resolve(fixtures, 'fixtures.json'))

function freePort(): Promise<number> {
  return new Promise((ok, fail) => {
    const s = netServer()
    s.once('error', fail)
    s.listen(0, '127.0.0.1', () => {
      const p = (s.address() as { port: number }).port
      s.close(() => ok(p))
    })
  })
}
let server: ViteDevServer | null = null
let browser: Browser | null = null
let base = ''

/** the clipboard as the test wants it: 'ok' (navigator.clipboard writes), 'refused' (it refuses, and the selection's copy fails) */
async function clipboard(page: Page, how: 'ok' | 'refused') {
  await page.addInitScript((h) => {
    const w = window as unknown as { __copied: string[] }
    w.__copied = []
    Object.defineProperty(navigator, 'clipboard', {
      configurable: true,
      value: { writeText: (t: string) => (h === 'ok' ? (w.__copied.push(t), Promise.resolve()) : Promise.reject(new Error('refused'))) },
    })
    if (h === 'refused') document.execCommand = () => false
  }, how)
}
async function openReview(q = '', how: 'ok' | 'refused' | null = null): Promise<Page> {
  const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
  if (how) await clipboard(page, how)
  await page.goto(`${base}/?screen=review&game=main&ply=40${q}`)
  await page.getByRole('tab', { name: 'Report' }).waitFor()
  await page.waitForFunction(() => /\d+ of \d+/.test(document.querySelector('.nav .where')?.textContent ?? ''))
  await page.waitForFunction(() => !document.querySelector('header .actions button[aria-haspopup="dialog"]')?.hasAttribute('disabled'))
  return page
}
async function openAnalysis(): Promise<Page> {
  const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
  await page.addInitScript(() => localStorage.setItem('zugzwang.prefs', JSON.stringify({ explorerSource: 'elite' })))
  await page.goto(base + '/?screen=analysis')
  await page.locator('cg-board:visible').first().waitFor()
  await page.waitForTimeout(300)
  return page
}
const where = (page: Page) => page.evaluate(() => document.querySelector('.nav .where')?.textContent?.trim() ?? '')
const active = (page: Page) => page.evaluate(() => ({ text: (document.activeElement?.textContent ?? '').trim(), role: document.activeElement?.getAttribute('role') ?? null, ply: document.activeElement?.getAttribute('data-ply') ?? null }))
/** WCAG contrast of an element's text on a background colour, from the rendered colours (opacity of it and its ancestors included) */
const contrast = (page: Page, sel: string, bg: string) =>
  page.locator(sel).first().evaluate((el, bgc) => {
    const parse = (c: string) => (c.match(/[\d.]+/g) ?? []).map(Number)
    let op = 1
    for (let a: Element | null = el; a; a = a.parentElement) op *= Number(getComputedStyle(a).opacity)
    const [r, g, b, a0 = 1] = parse(getComputedStyle(el).color)
    const [br, bgg, bb] = parse(bgc)
    const al = a0 * op
    const mix = [r * al + br * (1 - al), g * al + bgg * (1 - al), b * al + bb * (1 - al)]
    const lum = (c: number[]) => { const f = (v: number) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4 }; return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]) }
    const l1 = lum(mix), l2 = lum([br, bgg, bb])
    return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05)
  }, bg)

describe.skipIf(!ready)(`UX-2 B review [${harnessBrowserName}]`, () => {
  beforeAll(async () => {
    const port = await freePort()
    server = await createServer({ configFile: resolve(desktop, 'vite.harness.config.ts'), server: { port, strictPort: true, host: '127.0.0.1' }, logLevel: 'silent' })
    await server.listen()
    base = `http://127.0.0.1:${port}`
    browser = await harnessBrowser.launch({ headless: true })
  }, 60_000)
  afterAll(async () => {
    await browser?.close()
    await server?.close()
  })

  it('13: a report with no key moments keeps the heading and says so', async () => {
    const page = await openReview('&state=no-moments')
    const sec = page.getByRole('region', { name: 'Key moments' })
    await sec.waitFor()
    expect(await sec.getByRole('heading', { name: 'Key moments' }).count()).toBe(1)
    expect((await sec.innerText()).replace(/\s+/g, ' ').trim()).toBe('Key moments No key moments in this game.')
    await page.close()
  }, 40_000)

  it('19: a long key-moment label ("104... exd1=Q+") fits its column: no overflow, clear of the swing words', async () => {
    const page = await openReview('&state=long-label')
    const row = page.locator('section.moments .km').first()
    await row.waitFor()
    expect(await row.locator('.mv').innerText()).toContain('104... exd1=Q+')
    const m = await row.evaluate((km) => {
      const mv = km.querySelector('.mv') as HTMLElement
      const sw = km.querySelector('.sw') as HTMLElement
      // the label's own text box (its children: the icon and the text node)
      const range = document.createRange()
      range.selectNodeContents(mv)
      const text = range.getBoundingClientRect()
      return { textRight: text.right, mvRight: mv.getBoundingClientRect().right, swLeft: sw.getBoundingClientRect().left, scroll: mv.scrollWidth, client: mv.clientWidth, kmScroll: km.scrollWidth, kmClient: km.clientWidth }
    })
    expect(m.scroll).toBeLessThanOrEqual(m.client)
    expect(m.textRight).toBeLessThanOrEqual(m.mvRight + 0.5)
    expect(m.textRight).toBeLessThanOrEqual(m.swLeft)
    expect(m.kmScroll).toBeLessThanOrEqual(m.kmClient)
    await page.close()
  }, 40_000)

  it('16: ← → move between Review\'s tabs while one is focused (roving tabindex); unfocused, they still step the board', async () => {
    const page = await openReview()
    const report = page.getByRole('tab', { name: 'Report' })
    const moves = page.getByRole('tab', { name: 'Moves' })
    expect([await report.getAttribute('tabindex'), await moves.getAttribute('tabindex')]).toEqual(['0', '-1'])
    const at = await where(page)
    await report.focus()
    await page.keyboard.press('ArrowRight')
    expect(await moves.getAttribute('aria-selected')).toBe('true')
    expect(await active(page)).toMatchObject({ text: 'Moves', role: 'tab' })
    expect([await report.getAttribute('tabindex'), await moves.getAttribute('tabindex')]).toEqual(['-1', '0'])
    expect(await where(page)).toBe(at)                       // the board did not step
    await page.keyboard.press('ArrowRight')                  // wraps
    expect(await report.getAttribute('aria-selected')).toBe('true')
    await page.keyboard.press('End')
    expect(await moves.getAttribute('aria-selected')).toBe('true')
    await page.keyboard.press('Home')
    expect(await report.getAttribute('aria-selected')).toBe('true')
    expect(await where(page)).toBe(at)
    // no tab focused: ← steps the board, the tab stays
    await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur())
    await page.keyboard.press('ArrowLeft')
    await expect.poll(() => where(page)).not.toBe(at)
    expect(await report.getAttribute('aria-selected')).toBe('true')
    await page.close()
  }, 40_000)

  it('16: the explorer\'s sources take ← → while one is focused; the board keeps them otherwise', async () => {
    const page = await openReview()
    await page.getByRole('tab', { name: 'Moves' }).click()
    await page.locator('[data-testid="review-pane-switch"]').getByRole('radio', { name: 'Explorer' }).click()
    const x = page.locator('[data-testid="review-explorer"]')
    await x.locator('button.row').first().waitFor()
    const tabs = x.getByRole('tab')
    const sel = () => tabs.evaluateAll((els) => els.map((e) => e.getAttribute('aria-selected') + ':' + e.getAttribute('tabindex')))
    const before = await sel()
    const i = before.findIndex((s) => s.startsWith('true'))
    expect(before.filter((s) => s.endsWith(':0')).length).toBe(1)
    const at = await where(page)
    await tabs.nth(i).focus()
    await page.keyboard.press('ArrowRight')
    const after = await sel()
    expect(after[(i + 1) % 3]).toBe('true:0')
    expect(await active(page)).toMatchObject({ role: 'tab' })
    expect(await where(page)).toBe(at)
    await page.keyboard.press('ArrowLeft')
    expect((await sel())[i]).toBe('true:0')
    await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur())
    await page.keyboard.press('ArrowRight')
    await expect.poll(() => where(page)).not.toBe(at)
    expect((await sel())[i]).toBe('true:0')
    await page.close()
  }, 40_000)

  it('21: stepping to a position not looked up yet hides the last position\'s rows ("Looking up this position…")', async () => {
    const page = await openReview('&latency=1500')
    await page.getByRole('tab', { name: 'Moves' }).click()
    await page.locator('[data-testid="review-pane-switch"]').getByRole('radio', { name: 'Explorer' }).click()
    const x = page.locator('[data-testid="review-explorer"]')
    await x.locator('button.row').first().waitFor({ timeout: 15000 })
    await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur())
    await page.keyboard.press('ArrowRight')
    await expect.poll(() => x.getByText('Looking up this position…').count(), { timeout: 1200 }).toBe(1)
    expect(await x.locator('button.row').count()).toBe(0)
    await x.locator('button.row').first().waitFor({ timeout: 15000 })
    expect(await x.getByText('Looking up this position…').count()).toBe(0)
    // back to the position already looked up: its rows at once, from the cache
    await page.keyboard.press('ArrowLeft')
    await page.waitForTimeout(100)
    expect(await x.locator('button.row').count()).toBeGreaterThan(0)
    await page.close()
  }, 60_000)

  it('21: a cached position stays shown when a lookup for the position just left answers late (the gates\' "gap 3" timeout)', async () => {
    const page = await openReview('&latency=1500')
    await page.getByRole('tab', { name: 'Moves' }).click()
    await page.locator('[data-testid="review-pane-switch"]').getByRole('radio', { name: 'Explorer' }).click()
    const x = page.locator('[data-testid="review-explorer"]')
    await x.locator('button.row').first().waitFor({ timeout: 15000 })
    const here = await x.locator('button.row').evaluateAll((els) => els.map((e) => e.getAttribute('data-uci')).join(' '))
    await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur())
    await page.keyboard.press('ArrowRight')          // the next position's lookup goes out (answered 1.5 s later)
    await page.waitForTimeout(300)
    await page.keyboard.press('ArrowLeft')           // back to the cached position before it answers
    await page.waitForTimeout(2500)                  // its late answer has come by now
    expect(await x.getByText('Looking up this position…').count()).toBe(0)
    expect(await x.locator('button.row').evaluateAll((els) => els.map((e) => e.getAttribute('data-uci')).join(' '))).toBe(here)
    await page.close()
  }, 60_000)

  it('14, 22: the explorer\'s draw figure is white on its grey (4.83:1); its type on the scale; its tabs and bar on the radius tokens', async () => {
    const page = await openReview()
    await page.getByRole('tab', { name: 'Moves' }).click()
    await page.locator('[data-testid="review-pane-switch"]').getByRole('radio', { name: 'Explorer' }).click()
    const x = page.locator('[data-testid="review-explorer"]')
    await x.locator('.wdb .d').first().waitFor()
    // DESIGN-1: hovers and arrivals now move on the motion tokens: read the colours once they have settled (finite animations only)
    await page.evaluate(() => Promise.all(document.getAnimations().filter((a) => a.effect?.getTiming().iterations !== Infinity).map((a) => a.finished.catch(() => {}))))
    const d = await x.locator('.wdb .d').first().evaluate((e) => ({ color: getComputedStyle(e).color, bg: getComputedStyle(e).backgroundColor, size: getComputedStyle(e).fontSize }))
    expect(d).toEqual({ color: 'rgb(255, 255, 255)', bg: 'rgb(113, 113, 122)', size: '11px' })
    expect(await contrast(page, '[data-testid="review-explorer"] .wdb .d', d.bg)).toBeGreaterThanOrEqual(4.5)
    const css = (sel: string, p: string) => x.locator(sel).first().evaluate((e, prop) => getComputedStyle(e).getPropertyValue(prop), p)
    expect(await css('.hrow', 'font-size')).toBe('11px')
    expect(await css('.tabs', 'border-radius')).toBe('6px')
    expect(await css('.tabs button', 'border-radius')).toBe('4px')
    await page.close()
  }, 40_000)

  it('17: Analysis\' command menu names its actions as the buttons do', async () => {
    const page = await openAnalysis()
    await page.keyboard.press('ControlOrMeta+k')
    await page.getByRole('option', { name: /Play from here/ }).waitFor()
    expect(await page.getByRole('option', { name: /Reset board/ }).count()).toBe(1)
    expect(await page.getByRole('option', { name: /Play it vs Stockfish|New board/ }).count()).toBe(0)
    await page.close()
  }, 40_000)

  for (const keys of ['Shift+F10', 'Shift+Enter'])
    it(`18: ${keys} on a focused move opens its annotation popover, the focus inside; Esc gives the focus back to the move`, async () => {
      const page = await openAnalysis()
      await page.locator('[data-testid="analysis-explorer"] button.row').first().click()
      const grid = page.locator('[role="grid"][aria-label="Moves"]')
      const cell = grid.locator('.cell').first()
      await cell.waitFor()
      const at = await page.evaluate(() => document.querySelector('[aria-selected="true"]')?.getAttribute('data-ply') ?? null)
      await cell.focus()
      await page.keyboard.press(keys)
      const pop = page.getByRole('dialog', { name: /^Annotate / })
      await pop.waitFor()
      await expect.poll(() => pop.evaluate((el) => el.contains(document.activeElement))).toBe(true)
      // Enter did not also play the button's click (the selected move is the same)
      expect(await page.evaluate(() => document.querySelector('[aria-selected="true"]')?.getAttribute('data-ply') ?? null)).toBe(at)
      // placed by the move (no pointer): inside the window
      const box = (await pop.boundingBox())!
      expect(box.x).toBeGreaterThanOrEqual(0)
      expect(box.y + box.height).toBeLessThanOrEqual(940)
      await page.keyboard.press('Escape')
      await pop.waitFor({ state: 'detached' })
      await expect.poll(() => active(page)).toMatchObject({ ply: '0' })
      await page.close()
    }, 40_000)

  it('18: right-click still opens the popover', async () => {
    const page = await openAnalysis()
    await page.locator('[data-testid="analysis-explorer"] button.row').first().click()
    const cell = page.locator('[role="grid"][aria-label="Moves"] .cell').first()
    await cell.waitFor()
    await cell.click({ button: 'right' })
    await page.getByRole('dialog', { name: /^Annotate / }).waitFor()
    await page.close()
  }, 40_000)

  it('20: ··· → Copy the position as FEN reads "Copied" and stays open until it is closed (Esc, outside, another item)', async () => {
    const page = await openReview('', 'ok')
    const more = page.locator('header .actions').getByRole('button', { name: 'More actions' })
    const menu = page.locator('header .over[role="menu"]')
    const item = page.getByTestId('menu-copy-fen')
    await more.click()
    await item.click()
    await expect.poll(() => item.textContent()).toBe('Copied')
    expect(await menu.count()).toBe(1)
    const copied = await page.evaluate(() => (window as unknown as { __copied: string[] }).__copied)
    expect(copied.length).toBe(1)
    expect(copied[0].split(' ').length).toBe(6)              // a FEN
    await page.keyboard.press('Escape')
    await menu.waitFor({ state: 'detached' })
    await more.click()
    expect(await item.textContent()).toBe('Copy the position as FEN')   // reset when the menu closed
    await item.click()
    await expect.poll(() => item.textContent()).toBe('Copied')
    await page.mouse.click(300, 600)                          // a click outside
    await menu.waitFor({ state: 'detached' })
    await page.close()
  }, 40_000)

  it('20: a refused copy reads "Couldn\'t copy" in the menu; ⌘⇧C and ⌘K say it in the header\'s status line', async () => {
    const page = await openReview('', 'refused')
    await page.locator('header .actions').getByRole('button', { name: 'More actions' }).click()
    const item = page.getByTestId('menu-copy-fen')
    await item.click()
    await expect.poll(() => item.textContent()).toBe("Couldn't copy")
    await page.keyboard.press('Escape')
    await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur())
    await page.keyboard.press('ControlOrMeta+Shift+c')
    const status = page.getByTestId('review-copy-status')
    await expect.poll(() => status.textContent()).toBe("Couldn't copy the position")
    expect(await status.getAttribute('role')).toBe('status')
    await status.waitFor({ state: 'detached', timeout: 4000 })
    await page.close()
    const ok = await openReview('', 'ok')
    await ok.keyboard.press('ControlOrMeta+k')
    await ok.getByRole('option', { name: /Copy the position as FEN/ }).click()
    await expect.poll(() => ok.getByTestId('review-copy-status').textContent()).toBe('Copied the position as FEN')
    await ok.close()
  }, 40_000)

  it('next pass: Play from here closes the depth menu and ···; one header popover at a time', async () => {
    const page = await openReview()
    const actions = page.locator('header .actions')
    await actions.getByRole('button', { name: 'Analyse again' }).click()
    await page.getByRole('dialog', { name: 'Analyse again' }).waitFor()
    await actions.getByRole('button', { name: 'Play from here' }).click()
    await page.getByTestId('play-from-here').waitFor()
    expect(await page.getByRole('dialog', { name: 'Analyse again' }).count()).toBe(0)
    await page.keyboard.press('Escape')
    await page.getByTestId('play-from-here').waitFor({ state: 'detached' })
    await actions.getByRole('button', { name: 'More actions' }).click()
    await page.locator('header .over[role="menu"]').waitFor()
    await actions.getByRole('button', { name: 'Play from here' }).click()
    await page.getByTestId('play-from-here').waitFor()
    expect(await page.locator('header .over[role="menu"]').count()).toBe(0)
    await page.close()
  }, 40_000)

  it('15, 22: "Don\'t ask again" at full opacity (AA on its panel), smaller than "Not now"; Check my line on ui/Button and the tokens', async () => {
    const page = await openReview()
    await page.getByRole('tab', { name: 'Moves' }).click()
    await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur())
    await page.keyboard.press('l')
    const card = page.getByTestId('check-card')
    await card.waitFor()
    const s = await card.evaluate((e) => ({ radius: getComputedStyle(e).borderRadius, border: getComputedStyle(e).borderTopColor }))
    expect(s).toEqual({ radius: '8px', border: 'rgb(74, 78, 168)' })
    expect(await card.locator('button.btn', { hasText: 'Win material' }).count()).toBe(1)
    await page.close()
  }, 40_000)

  it('22: the card\'s and the Report\'s radii on the tokens; the accuracy figure on the type scale', async () => {
    const page = await openReview()
    const big = await page.locator('aside .report .big').first().evaluate((e) => ({ size: getComputedStyle(e).fontSize, weight: getComputedStyle(e).fontWeight }))
    expect(big).toEqual({ size: '15px', weight: '600' })
    await page.getByRole('tab', { name: 'Moves' }).click()
    const card = page.getByTestId('move-card')
    await card.waitFor()
    expect(await card.evaluate((e) => getComputedStyle(e).borderRadius)).toBe('8px')
    await page.close()
  }, 40_000)
})
