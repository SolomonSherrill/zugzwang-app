/**
 * UX-1 C (friends): the Friends screens' keyboard, state and style fixes, measured in the DOM in the harness browser over the
 * fake sidecar (harness/friendsHarness.ts, synthetic data): a friend's ··· menu (Esc, a click outside, the arrows, the
 * question taking the focus on Keep and giving it back), Analyse reachable by Tab, Scouting's tabs (tablist, tab, tabpanel), the recent games'
 * header row without a hover fill and its players' full names as titles, Refresh after a refusal, the empty panels, the
 * Challenge popover giving the focus back, a failed Accept keeping its banner with the error, "Friends could not start." with
 * Try again, the legal dialog holding the focus, Restore account saying why it is off, the hovers (Play as, the switches) and
 * the Chess.com field's ring. Skipped when the browser or the private fixtures are not installed.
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
const STORAGE = { 'zugzwang-accounts': JSON.stringify({ chesscom: 'you_demo', lichess: '' }) }
const FOCUS = 'rgb(139, 143, 248)'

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

async function open(url: string, size = { width: 1440, height: 1240 }): Promise<Page> {
  const ctx = await browser!.newContext({ viewport: size, deviceScaleFactor: 1 })
  await ctx.addInitScript((e: [string, string][]) => e.forEach(([k, v]) => localStorage.setItem(k, v)), Object.entries(STORAGE))
  const page = await ctx.newPage()
  await page.goto(base + url)
  return page
}
/** the focused element: its tag, role, label and text */
const active = (page: Page) =>
  page.evaluate(() => {
    const a = document.activeElement as HTMLElement | null
    return {
      tag: a?.tagName.toLowerCase() ?? null,
      role: a?.getAttribute('role') ?? null,
      label: a?.getAttribute('aria-label') ?? null,
      text: (a?.textContent ?? '').trim(),
    }
  })
const close = (page: Page) => page.context().close()

describe.skipIf(!ready)(`UX-1 C friends [${harnessBrowserName}]`, () => {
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

  it("a friend's ··· menu (friends#1, #3): Esc and a click outside close it, the arrows move, the question takes the focus on Keep and gives it back", async () => {
    const page = await open('/?screen=friend&friend=maxk')
    const more = page.getByRole('button', { name: /More: Remove friend/ })
    await page.getByRole('heading', { name: 'Scouting' }).waitFor()
    await more.click()
    await page.getByRole('menu').waitFor()
    await page.keyboard.press('Escape')
    expect(await page.getByRole('menu').count()).toBe(0)
    expect((await active(page)).label).toMatch(/^More: Remove friend/)
    // a click outside closes it
    await more.click()
    await page.getByRole('menu').waitFor()
    await page.mouse.click(700, 700)
    expect(await page.getByRole('menu').count()).toBe(0)
    // the arrows move between the items; the question takes the focus on Keep
    await more.click()
    await page.getByRole('menuitem', { name: 'Remove friend' }).focus()
    await page.keyboard.press('ArrowDown')
    expect((await active(page)).text).toBe('Block')
    await page.keyboard.press('ArrowDown')
    expect((await active(page)).text).toBe('Remove friend')
    await page.keyboard.press('Enter')
    const ask = page.getByRole('alertdialog')
    await ask.waitFor()
    await expect.poll(async () => (await active(page)).text).toBe('Keep')
    // friends#1: the question is body text, not the footer buttons' .q (12 px, a pointer)
    const q = await page.locator('#ask-q').evaluate((el) => [getComputedStyle(el).fontSize, getComputedStyle(el).cursor])
    expect(q[0]).toBe('13px')
    expect(q[1]).not.toBe('pointer')
    await page.keyboard.press('Enter')
    expect(await page.getByRole('alertdialog').count()).toBe(0)
    await expect.poll(async () => (await active(page)).label ?? '').toMatch(/^More: Remove friend/)
    // Esc on the question closes it too, and calls nothing
    await more.click()
    await page.getByRole('menuitem', { name: 'Block' }).click()
    await ask.waitFor()
    await page.keyboard.press('Escape')
    expect(await page.getByRole('alertdialog').count()).toBe(0)
    expect(await page.evaluate(() => (window as unknown as { __zzFriendsCalls?: unknown[] }).__zzFriendsCalls ?? [])).toEqual([])
    await close(page)
  }, 60_000)

  it("a friend's recent games (friends#2, #16, #17): Tab reaches Analyse, the header row takes no hover fill, each player's full name is a title", async () => {
    const page = await open('/?screen=friend&friend=maxk')
    const row = page.locator('.rrow:not(.colhead)').first()
    await row.waitFor()
    const btn = row.getByRole('button', { name: 'Analyse' })
    expect(await btn.evaluate((b) => getComputedStyle(b).opacity)).toBe('0')
    await btn.focus()
    expect((await active(page)).text).toBe('Analyse')
    await expect.poll(() => btn.evaluate((b) => getComputedStyle(b).opacity)).toBe('1')
    const head = page.locator('.rrow.colhead')
    await head.hover()
    expect(await head.evaluate((el) => getComputedStyle(el).backgroundColor)).toBe('rgba(0, 0, 0, 0)')
    const titles = await row.locator('.players .pl > .el').evaluateAll((els) => els.map((e) => e.getAttribute('title') ?? ''))
    expect(titles).toHaveLength(2)
    for (const t of titles) expect(t).toMatch(/\S/)
    await close(page)
  }, 60_000)

  it('Scouting (friends#10): one Tab stop, the arrows choose, the rows are the tab\'s panel', async () => {
    const page = await open('/?screen=friend&friend=maxk')
    const list = page.getByRole('tablist', { name: 'Scouting view' })
    await list.waitFor()
    expect(await list.locator('[tabindex="0"]').count()).toBe(1)
    await page.getByRole('tab', { name: 'As White' }).focus()
    await page.keyboard.press('ArrowRight')
    expect(await page.getByRole('tab', { name: 'Against 1.e4' }).getAttribute('aria-selected')).toBe('true')
    expect((await active(page)).text).toBe('Against 1.e4')
    expect(await page.getByRole('tabpanel', { name: 'Against 1.e4' }).count()).toBe(1)
    await page.keyboard.press('ArrowLeft')
    await page.keyboard.press('ArrowLeft')
    expect(await page.getByRole('tab', { name: 'Against 1.d4' }).getAttribute('aria-selected')).toBe('true')
    await close(page)
  }, 60_000)

  it('Refresh refused (friends#5): the error shows, "Updating…" ends, Refresh and Load older work again', async () => {
    const page = await open('/?screen=friend&friend=maxk&state=friends-refresh-fails')
    const refresh = page.getByRole('button', { name: 'Refresh' })
    await page.getByRole('heading', { name: 'Scouting' }).waitFor()
    await refresh.click()
    await page.getByText('Open the friends list first.').waitFor()
    expect(await page.getByText('Updating…').count()).toBe(0)
    expect(await refresh.isDisabled()).toBe(false)
    const older = page.getByRole('button', { name: 'Load games older than 12 months' })
    await older.click()
    await expect.poll(() => older.isDisabled()).toBe(false)
    expect(await page.getByText('Updating…').count()).toBe(0)
    await close(page)
  }, 60_000)

  it('no games yet (friends#11): Results by time control and How their games end say so, with no 0% figures', async () => {
    const page = await open('/?screen=friend&friend=maxk&state=friends-profile-empty')
    await page.getByRole('heading', { name: 'How their games end' }).waitFor()
    for (const id of ['tc-h', 'end-h']) {
      const panel = page.locator(`section[aria-labelledby="${id}"]`)
      await expect.poll(() => panel.locator('p.none').textContent()).toMatch(/^(No games yet\.|Loading their games…)$/)
    }
    const ends = page.locator('section[aria-labelledby="end-h"]')
    expect(await ends.getByText(/\d+%/).count()).toBe(0)
    await close(page)
  }, 60_000)

  it('the Challenge popover (friends#13): Esc gives the focus back to its Challenge button', async () => {
    const page = await open('/?screen=friends')
    const btn = page.getByRole('button', { name: 'Challenge' }).first()
    await btn.waitFor()
    await btn.focus()
    await page.keyboard.press('Enter')
    const pop = page.getByRole('dialog', { name: /^Challenge / })
    await pop.waitFor()
    await page.keyboard.press('Escape')
    await expect.poll(() => pop.count()).toBe(0)
    await expect.poll(async () => (await active(page)).text).toBe('Challenge')
    await close(page)
  }, 60_000)

  it('a failed Accept (friends#4, #14): the banner stays, a group, with the error on it', async () => {
    const page = await open('/?screen=friends&state=friends-answer-fails&challenge=1')
    const banner = page.getByRole('group', { name: 'Challenge from maxk' })
    await banner.waitFor()
    await banner.getByRole('button', { name: 'Accept' }).click()
    await expect.poll(() => banner.textContent()).toContain('The Friends server could not be reached.')
    expect(await page.getByRole('alertdialog').count()).toBe(0)
    await close(page)
  }, 60_000)

  it('a taken Accept whose game cannot be read (friends#4, checker round 1): the answered challenge does not come back', async () => {
    const page = await open('/?screen=friends&state=friends-livegame-fails&challenge=1')
    const banner = page.getByRole('group', { name: 'Challenge from maxk' })
    await banner.waitFor()
    await banner.getByRole('button', { name: 'Accept' }).click()
    await expect.poll(() => banner.count()).toBe(0)
    await page.waitForTimeout(800)
    expect(await banner.count()).toBe(0)
    expect(await page.evaluate(() => (window as unknown as { __zzFriendsCalls?: string[][] }).__zzFriendsCalls?.map((c) => c[0]))).toEqual(['accept'])
    await close(page)
  }, 60_000)

  it('the challenges region (friends#14, checker round 1): there before any challenge, empty and 0 px high, the banner added inside it', async () => {
    const page = await open('/?screen=friends')
    await page.getByRole('heading', { name: /^Friends \d+/ }).waitFor()
    const region = page.locator('.banners')
    expect(await region.count()).toBe(1)
    expect(await region.getAttribute('aria-live')).toBe('polite')
    expect(await region.evaluate((el) => [el.childElementCount, Math.round(el.getBoundingClientRect().height), getComputedStyle(el).position])).toEqual([0, 0, 'fixed'])
    await close(page)
    const withOne = await open('/?screen=friends&challenge=1')
    await withOne.locator('.banners[aria-live="polite"] .banner').waitFor()
    expect(await withOne.locator('.banners').count()).toBe(1)
    await close(withOne)
  }, 60_000)

  it('"Friends could not start." (friends#15): an error with Try again, which opens the list', async () => {
    const page = await open('/?screen=friends&state=friends-status-fails')
    const alert = page.getByRole('alert').filter({ hasText: 'Friends could not start.' })
    await alert.waitFor()
    await page.evaluate(() => ((window as unknown as { __zzStatusOk?: boolean }).__zzStatusOk = true))
    await alert.getByRole('button', { name: 'Try again' }).click()
    await page.getByRole('heading', { name: /^Friends \d+/ }).waitFor()
    expect(await page.getByText('Friends could not start.').count()).toBe(0)
    await close(page)
  }, 60_000)

  it('the Terms of use (friends#6, settings#7): the dialog takes the focus, keeps Tab inside and gives it back', async () => {
    const page = await open('/?screen=friends&state=friends-signup')
    const link = page.getByRole('button', { name: 'Terms of use' })
    await link.waitFor()
    await link.focus()
    await page.keyboard.press('Enter')
    const dialog = page.getByRole('dialog', { name: 'Terms of use' })
    await dialog.waitFor()
    await expect.poll(async () => (await active(page)).label).toBe('Terms of use')
    const seen: string[] = []
    for (let i = 0; i < 4; i++) {
      await page.keyboard.press('Tab')
      const a = await active(page)
      seen.push(a.tag === 'pre' ? 'pre' : a.text)
      expect(await dialog.evaluate((d) => d.contains(document.activeElement))).toBe(true)
    }
    expect(seen).toEqual(['Close', 'pre', 'Close', 'pre'])
    expect(await page.locator('.dialog pre').evaluate((el) => getComputedStyle(el).outlineColor)).toBe(FOCUS)
    await page.keyboard.press('Escape')
    await expect.poll(() => dialog.count()).toBe(0)
    await expect.poll(async () => (await active(page)).text).toBe('Terms of use')
    await close(page)
  }, 60_000)

  it('Restore account (friends#21): off until the code is whole, and says why', async () => {
    const page = await open('/?screen=friends&state=friends-signup')
    await page.getByRole('button', { name: /Use your recovery code/ }).click()
    const restore = page.getByRole('button', { name: 'Restore account' })
    await restore.waitFor()
    expect(await restore.isDisabled()).toBe(true)
    expect(await restore.getAttribute('title')).toBe('A recovery code has 36 letters and numbers.')
    await page.getByLabel('Recovery code').fill('A'.repeat(36))
    expect(await restore.isDisabled()).toBe(false)
    expect(await restore.getAttribute('title')).toBeNull()
    await close(page)
  }, 60_000)

  it("hovers and rings (friends#9, #19, settings#11): Play as brightens, a switch's knob brightens, the Chess.com field draws --focus", async () => {
    const page = await open('/?screen=friends&state=friends-cc-none')
    const name = page.getByLabel('Chess.com username')
    await name.waitFor()
    await name.focus()
    expect(await name.evaluate((el) => getComputedStyle(el).outlineColor + ' ' + getComputedStyle(el).outlineWidth)).toBe(FOCUS + ' 2px')
    await page.getByRole('button', { name: 'Challenge' }).first().click()
    const white = page.getByRole('radio', { name: 'White', exact: true })
    await white.waitFor()
    const text = await page.evaluate(() => {
      const d = document.createElement('div')
      d.style.color = 'var(--text)'
      document.body.appendChild(d)
      const c = getComputedStyle(d).color
      d.remove()
      return c
    })
    await white.hover()
    await expect.poll(() => white.evaluate((b) => getComputedStyle(b).color)).toBe(text)
    await close(page)
    const settings = await open('/?screen=settings')
    const sw = settings.locator('button[role=switch][aria-checked=false]:not(:disabled)').first()
    await sw.waitFor()
    const knob = sw.locator('.knob')
    const idle = await knob.evaluate((k) => getComputedStyle(k).backgroundColor)
    const text2 = await settings.evaluate(() => {
      const d = document.createElement('div')
      d.style.color = 'var(--text-2)'
      document.body.appendChild(d)
      const c = getComputedStyle(d).color
      d.remove()
      return c
    })
    await sw.hover()
    await expect.poll(() => knob.evaluate((k) => getComputedStyle(k).backgroundColor)).toBe(text2)
    expect(idle).not.toBe(text2)
    await close(settings)
  }, 60_000)
})
