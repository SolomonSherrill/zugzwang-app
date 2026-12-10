/**
 * UX-2 B trainer (DESIGN.md "UX-2"; review/scratch/ux2/fixes-trainer.md): Openings, the trainer, Coach and Insights in the browser
 * harness. Coach's loading state is a skeleton of the page (24); Openings' title on the page grid (26); "Play from here" (27); the
 * shared segmented control on Explore, the opening's page and Insights (28); Spar's error in --loss (29); radii and type on the
 * tokens (30); the avatar's token (31); and UX-1's next pass: the tab bar in every state, the ⋯ menu giving the focus back, the
 * credit link's focus ring. Error states through `?fail=<method>`, loading through `?latency=<ms>`.
 * Chromium by default, WebKit with ZUGZWANG_HARNESS_BROWSER=webkit; skipped without the private fixtures.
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
const trainer2 = existsSync(resolve(desktop, 'harness', 'trainer2_fixtures.json'))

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

async function open(query: string, w = 1440, h = 900): Promise<Page> {
  const page = await browser!.newPage({ viewport: { width: w, height: h } })
  await page.goto(base + '/' + query)
  return page
}
async function openings(query = ''): Promise<Page> {
  const page = await open('?screen=trainer&state=open6' + query)
  await page.getByTestId('repertoire').or(page.getByTestId('explore')).first().waitFor({ timeout: 15_000 })
  return page
}
/** the opening's page (Ruy Lopez, the trainer2 fixtures) */
async function rumy(page: Page) {
  await page.getByRole('button', { name: /^Ruy Lopez/ }).first().click()
  await page.getByTestId('opening-name').waitFor({ timeout: 15_000 })
  await page.locator('.lines button').first().waitFor({ timeout: 15_000 })
}
const style = (page: Page, sel: string, props: string[]) =>
  page.locator(sel).first().evaluate((e, ps) => { const cs = getComputedStyle(e); return ps.map((p) => cs.getPropertyValue(p)) }, props)

describe.skipIf(!ready)(`UX-2 B trainer: Openings, the trainer, Coach and Insights [${harnessBrowserName}]`, () => {
  beforeAll(async () => {
    const port = await freePort()
    server = await createServer({
      configFile: resolve(desktop, 'vite.harness.config.ts'),
      server: { port, strictPort: true, host: '127.0.0.1' },
      logLevel: 'silent',
    })
    await server.listen()
    base = `http://127.0.0.1:${port}`
    browser = await harnessBrowser.launch({ headless: true })
  }, 60_000)
  afterAll(async () => {
    await browser?.close()
    await server?.close()
  })

  it("24: Coach loading is a skeleton of Focus's three cards and Practice's header, read as \"Reading your games…\"", async () => {
    const page = await open('?screen=coach&latency=1500')
    const sk = page.locator('.coach [data-testid="skeleton"]')
    await sk.waitFor({ timeout: 15_000 })
    expect(await sk.getAttribute('role')).toBe('status')
    expect(await sk.getAttribute('aria-busy')).toBe('true')
    expect((await sk.textContent())!.replace(/\s+/g, ' ')).toContain('Reading your games…')
    expect(await sk.locator('.cards .card').count()).toBe(3)
    expect(await sk.locator('h2').allInnerTexts()).toEqual(['Focus', 'Practice'])
    // the sentence is for screen readers only: no one-line box drawn
    expect(await page.locator('.coach .empty').count()).toBe(0)
    const vh = await sk.locator('.vh').boundingBox()
    expect(vh!.width).toBeLessThanOrEqual(1)
    const skFocus = await sk.locator('section.panel').first().boundingBox()
    // then the page itself: Focus's panel where the skeleton drew it, as tall (its three cards and their buttons' row)
    await page.getByTestId('coach-practice').waitFor({ timeout: 15_000 })
    expect(await page.locator('.coach [data-testid="skeleton"]').count()).toBe(0)
    expect(await page.locator('section[aria-labelledby="coach-focus"]').boundingBox()).toEqual(skFocus)
    await page.close()
  }, 60_000)

  it("26: Openings' title at the page grid's x, as Home's; its content padded 24 px on top, 28 px at the sides and bottom", async () => {
    const page = await openings()
    const x = (await page.locator('h1:visible').first().boundingBox())!.x
    expect(await style(page, '.fams main', ['padding-top', 'padding-left', 'padding-right', 'padding-bottom'])).toEqual(['24px', '28px', '28px', '28px'])
    await page.goto(base + '/?screen=home')
    const home = (await page.locator('h1:visible').first().boundingBox({ timeout: 15_000 }))!.x
    expect(x).toBe(home)
    await page.close()
  }, 60_000)

  it('9 (next pass): the tab bar shows with the skeleton and stays in every state, inert where no tab can show', async () => {
    const tabs = async (page: Page) => {
      const bar = page.getByRole('tablist', { name: 'Openings' })
      return { visible: await bar.isVisible(), disabled: await Promise.all(['repertoire', 'explore'].map((t) => page.getByTestId('tab-' + t).isDisabled())) }
    }
    // loading: live (a choice made then is kept, and the skeleton follows it)
    let page = await open('?screen=trainer&state=open6&latency=1500')
    await page.getByTestId('skeleton').waitFor({ timeout: 15_000 })
    expect(await tabs(page)).toEqual({ visible: true, disabled: [false, false] })
    await page.getByTestId('tab-explore').click()
    expect(await page.locator('[data-testid="skeleton"] .skg').count()).toBe(1)
    await page.getByTestId('explore').waitFor({ timeout: 15_000 })
    expect(await page.getByTestId('tab-explore').getAttribute('aria-selected')).toBe('true')
    await page.close()
    for (const [q, words] of [
      ['?screen=trainer&state=no-book', /needs the Standard book/],
      ['?screen=trainer&state=trainer-book-download', /Downloading the Standard book/],
      ['?screen=trainer&state=trainer-indexing', /Indexing the opening book/],
      ['?screen=trainer&state=open6&fail=trainer_lobby', /The opening book could not be read/],
    ] as const) {
      page = await open(q)
      await expect.poll(() => page.locator('.fams main').innerText(), { timeout: 15_000 }).toMatch(words)
      expect(await tabs(page), q).toEqual({ visible: true, disabled: [true, true] })
      await page.close()
    }
  }, 90_000)

  it('10 (next pass): the ⋯ menu gives the focus back to its ⋯ on Esc, and after an item that leaves the card in place', async () => {
    const page = await openings('&fail=repertoire_change_color')
    const dots = page.getByRole('button', { name: 'More for Ruy Lopez' })
    await dots.focus()
    await page.keyboard.press('Enter')
    await page.locator('.menu').waitFor()
    await page.keyboard.press('Tab')
    expect(await page.evaluate(() => (document.activeElement as HTMLElement).closest('.menu') !== null)).toBe(true)
    await page.keyboard.press('Escape')
    expect(await page.locator('.menu').count()).toBe(0)
    expect(await page.evaluate(() => document.activeElement?.getAttribute('aria-label'))).toBe('More for Ruy Lopez')
    // Change colour fails: the card stays where it was, and so does the focus
    await dots.click()
    await page.locator('.menu').getByRole('button', { name: /^Change colour/ }).click()
    await expect.poll(() => page.locator('.fams main .err').last().innerText()).toMatch(/repertoire_change_color failed/)
    await expect.poll(() => page.evaluate(() => document.activeElement?.getAttribute('aria-label'))).toBe('More for Ruy Lopez')
    await page.close()
  }, 60_000)

  it.skipIf(!trainer2)("11 (next pass): the description's credit link takes the app's focus ring, in full (not cut by the two-line clip)", async () => {
    const page = await open('?screen=trainer&state=trainer2&descriptions=open5')
    await rumy(page)
    const credit = page.locator('[data-testid="opening-description"] a.credit').first()
    await credit.focus()
    await page.keyboard.press('Shift+Tab')
    await page.keyboard.press('Tab')
    const r = await page.evaluate(() => {
      const a = document.activeElement as HTMLElement
      const cs = getComputedStyle(a)
      const b = a.getBoundingClientRect()
      const off = parseFloat(cs.outlineOffset) + parseFloat(cs.outlineWidth)
      const ring = { l: b.left - off, t: b.top - off, r: b.right + off, b: b.bottom + off }
      let cut = 0
      for (let e = a.parentElement; e; e = e.parentElement) {
        const s = getComputedStyle(e)
        if (s.overflowX === 'visible' && s.overflowY === 'visible') continue
        const q = e.getBoundingClientRect()
        cut = Math.max(cut, q.left - ring.l, q.top - ring.t, ring.r - q.right, ring.b - q.bottom)
      }
      return { cls: a.className.split(' ')[0], outline: [cs.outlineStyle, cs.outlineWidth, cs.outlineColor, cs.outlineOffset], cut: Math.round(cut * 10) / 10 }
    })
    expect(r.cls).toBe('credit')
    expect(r.outline).toEqual(['solid', '2px', 'rgb(139, 143, 248)', '1px'])
    expect(r.cut).toBeLessThanOrEqual(0)
    await page.close()
  }, 60_000)

  it.skipIf(!trainer2)('27: "Play from here" in the trainer and in Analyse a position; no "vs Stockfish" button left', async () => {
    const page = await open('?screen=trainer&state=trainer2')
    await rumy(page)
    await page.getByTestId('train-line').click()
    await page.getByTestId('training-header').waitFor({ timeout: 15_000 })
    const foot = await page.locator('aside .foot').innerText()
    expect(foot).toContain('Play from here')
    expect(foot).not.toMatch(/vs Stockfish|Play it/)
    await page.goto(base + '/?screen=home')
    await page.getByRole('button', { name: 'Analyse a position' }).first().click({ timeout: 15_000 })
    const dialog = page.getByRole('dialog')
    await dialog.waitFor()
    expect(await dialog.getByRole('button', { name: 'Play from here' }).count()).toBe(1)
    expect(await dialog.innerText()).not.toMatch(/vs Stockfish/)
    await page.close()
  }, 60_000)

  it('28: Explore, the opening page and Insights use the shared segmented control; the time controls stay toggles', async () => {
    const radios = async (page: Page, names: string[]) => {
      for (const n of names) {
        const g = page.getByRole('radiogroup', { name: n })
        expect(await g.count(), n).toBe(1)
        const checked = g.getByRole('radio', { checked: true })
        expect(await checked.count(), n).toBe(1)
        // the shared look: the box on --radius-control, the chosen segment on --selected
        expect(await g.evaluate((e) => getComputedStyle(e).borderTopLeftRadius), n).toBe('6px')
        expect(await checked.evaluate((e) => getComputedStyle(e).backgroundColor), n).toBe('rgb(42, 43, 48)')
      }
    }
    let page = await openings()
    await page.getByTestId('tab-explore').click()
    await radios(page, ['Play as', 'First move', 'Sort'])
    // behaviour kept: Black lists Black's openings; arrow keys move the choice (a radiogroup)
    const before = await page.getByTestId('explore-card').first().getAttribute('data-testid')
    await page.getByRole('radiogroup', { name: 'Play as' }).getByRole('radio', { name: 'Black' }).click()
    expect(await page.getByRole('radiogroup', { name: 'Play as' }).getByRole('radio', { name: 'Black' }).getAttribute('aria-checked')).toBe('true')
    expect(before).toBe('explore-card')
    await page.getByRole('radiogroup', { name: 'First move' }).getByRole('radio', { name: 'All' }).focus()
    await page.keyboard.press('ArrowRight')
    expect(await page.getByRole('radiogroup', { name: 'First move' }).getByRole('radio', { name: '1.e4' }).getAttribute('aria-checked')).toBe('true')
    await page.close()
    if (trainer2) {
      page = await open('?screen=trainer&state=trainer2')
      await rumy(page)
      await radios(page, ['Colour', 'Mode', 'Accept', 'Replies', 'Start'])
      // the options fill their column as before
      const [opts, mode] = await Promise.all([page.locator('.lopts .opts').boundingBox(), page.getByRole('radiogroup', { name: 'Mode' }).boundingBox()])
      expect(Math.round(mode!.x + mode!.width)).toBe(Math.round(opts!.x + opts!.width))
      await page.close()
    }
    page = await open('?screen=insights')
    await page.getByRole('radiogroup', { name: 'Time frame' }).waitFor({ timeout: 15_000 })
    await radios(page, ['Time frame', 'Colour', 'Rated or casual'])
    const chips = page.getByRole('group', { name: 'Time controls' }).getByRole('button')
    expect(await chips.count()).toBeGreaterThan(1)
    for (const p of await chips.evaluateAll((bs) => bs.map((b) => b.getAttribute('aria-pressed')))) expect(['true', 'false']).toContain(p)
    await page.close()
  }, 90_000)

  it("29: Spar's error line is in --loss", async () => {
    const page = await open('?screen=coach&fail=spar_setup')
    const err = page.locator('[data-testid="spar"] .err')
    await err.waitFor({ timeout: 15_000 })
    expect(await err.innerText()).toMatch(/^The coach's strength could not be read: /)
    expect(await err.evaluate((e) => getComputedStyle(e).color)).toBe('rgb(248, 113, 113)')
    await page.close()
  }, 60_000)

  it("30, 31: Openings' and the trainer's cards on --radius-panel, type on the scale; the avatar on its token", async () => {
    let page = await openings()
    expect(await style(page, '[data-testid="rep-card"]', ['border-top-left-radius'])).toEqual(['8px'])
    expect(await style(page, '[data-testid="due-today"]', ['border-top-left-radius'])).toEqual(['8px'])
    expect(await style(page, '[data-testid="rep-card"] .name', ['font-size', 'font-weight'])).toEqual(['13px', '600'])
    await page.getByTestId('tab-explore').click()
    expect(await style(page, '[data-testid="explore-card"]', ['border-top-left-radius'])).toEqual(['8px'])
    const withScore = page.getByTestId('explore-card').filter({ has: page.locator('.sc .k') }).first()
    expect(await withScore.locator('.sc .k').first().evaluate((e) => getComputedStyle(e).fontSize)).toBe('12px')
    const withDesc = page.locator('[data-testid="explore-card"] .desc')
    if (await withDesc.count()) expect(await withDesc.first().evaluate((e) => getComputedStyle(e).fontSize)).toBe('12px')
    await page.close()
    if (!trainer2) return
    page = await open('?screen=trainer&state=trainer2')
    await rumy(page)
    expect(await style(page, '[data-testid="opening-name"]', ['font-size', 'font-weight'])).toEqual(['15px', '600'])
    expect(await style(page, '[data-testid="cover-headline"]', ['font-size', 'font-weight'])).toEqual(['15px', '600'])
    const av = page.locator('.below .av')
    expect(await av.evaluate((e) => { const cs = getComputedStyle(e); return [cs.fontSize, cs.fontWeight, cs.lineHeight, cs.borderTopLeftRadius] })).toEqual(['11px', '600', 'normal', '9999px'])
    await page.close()
  }, 60_000)
})
