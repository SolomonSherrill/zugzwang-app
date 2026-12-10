/**
 * UX-2 B friends (DESIGN.md "UX-2", the read's 59-66 and the next-pass focus rings), in the harness browser over the fake sidecar
 * (harness/friendsHarness.ts, synthetic data): Esc in the Challenge popover's waiting state only closes it (59); a row's action
 * busy and its error in the row (60); a profile's Remove / Block error inside the question and Refresh's in place of its line (61);
 * "Done" and Unlink asking first (62); "Verified" in Linked accounts (63); the list's and the profile's loading skeletons, nothing
 * moving when the data arrives (64); one selected fill and one popover style (65); the type and gaps on the scale (66); the sign-up
 * and recovery checkboxes' focus ring. Skipped when the browser or the private fixtures are not installed.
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

async function open(url: string, size = { width: 1440, height: 1000 }): Promise<Page> {
  const ctx = await browser!.newContext({ viewport: size, deviceScaleFactor: 1 })
  await ctx.addInitScript((e: [string, string][]) => e.forEach(([k, v]) => localStorage.setItem(k, v)), Object.entries(STORAGE))
  const page = await ctx.newPage()
  await page.goto(base + url)
  return page
}
const close = (page: Page) => page.context().close()
const calls = (page: Page) => page.evaluate(() => (window as unknown as { __zzFriendsCalls?: [string, string][] }).__zzFriendsCalls ?? [])
/** a token's value as the page computes it, as a colour */
const tokenColour = (page: Page, token: string) =>
  page.evaluate((t) => {
    const d = document.createElement('div')
    d.style.color = `var(${t})`
    document.body.appendChild(d)
    const c = getComputedStyle(d).color
    d.remove()
    return c
  }, token)
/** the box of the visible element a selector finds: [left, top, width, height] */
const box = (page: Page, sel: string) =>
  page.evaluate((s) => {
    const e = [...document.querySelectorAll(s)].find((x) => x.getBoundingClientRect().width > 0)
    if (!e) return null
    const r = e.getBoundingClientRect()
    return [r.left, r.top, r.width, r.height].map((v) => Math.round(v * 10) / 10)
  }, sel)
async function tabTo(page: Page, sel: string) {
  for (let i = 0; i < 40; i++) {
    await page.keyboard.press('Tab')
    if (await page.evaluate((s) => document.activeElement?.matches(s) ?? false, sel)) return
  }
  throw new Error('Tab never reached ' + sel)
}
async function signUp(page: Page) {
  await page.locator('#hdl').fill('new_demo')
  await page.getByText('Available').waitFor()
  for (const c of await page.locator('.cb input').all()) await c.check()
  await page.getByRole('button', { name: 'Create account' }).click()
  await page.getByText('Save your recovery code').waitFor()
}

describe.skipIf(!ready)(`UX-2 B friends [${harnessBrowserName}]`, () => {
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

  it('59: Esc in the waiting state only closes the popover; the challenge stays, reopening shows it waiting, Cancel challenge withdraws it', async () => {
    const page = await open('/?screen=friends')
    const btn = page.locator('li.fli', { hasText: 'maxk' }).getByRole('button', { name: 'Challenge', exact: true })
    await btn.click()
    const pop = page.getByRole('dialog', { name: 'Challenge maxk' })
    await pop.getByRole('button', { name: 'Send challenge' }).click()
    await pop.getByText(/Waiting for maxk to answer/).waitFor()
    await page.keyboard.press('Escape')
    await pop.waitFor({ state: 'detached' })
    expect((await calls(page)).filter(([k]) => k === 'cancel')).toEqual([])
    await btn.click()
    await pop.getByText(/Waiting for maxk to answer: a 5\+0 game/).waitFor()
    await pop.getByRole('button', { name: 'Cancel challenge' }).click()
    await pop.waitFor({ state: 'detached' })
    expect((await calls(page)).filter(([k]) => k === 'cancel')).toHaveLength(1)
    await close(page)
  }, 60_000)

  it("60: a row's buttons are off while its call runs, so a double click sends once", async () => {
    const page = await open('/?screen=friends&actionSlow=600')
    const row = page.locator('li.req', { hasText: 'wants to be friends' }).first()
    const accept = row.getByRole('button', { name: 'Accept' })
    await accept.waitFor()
    await accept.dblclick()
    await expect.poll(() => accept.isDisabled()).toBe(true)
    expect(await row.getByRole('button', { name: 'Decline' }).isDisabled()).toBe(true)
    await expect.poll(async () => (await calls(page)).filter(([k]) => k === 'answer-accept').length, { timeout: 5000 }).toBe(1)
    await page.waitForTimeout(900)
    expect((await calls(page)).filter(([k]) => k === 'answer-accept')).toHaveLength(1)
    await close(page)
  }, 60_000)

  it("60: a failed Accept, Cancel or Unblock says so in its own row, not in the add-friend line", async () => {
    const page = await open('/?screen=friends&blocked=1&fail=friends_answer,friends_cancel,friends_unblock')
    const incoming = page.locator('li.req', { hasText: 'wants to be friends' }).first()
    await incoming.getByRole('button', { name: 'Accept' }).click()
    await incoming.getByRole('alert').getByText('harness: friends_answer failed (?fail)').waitFor()
    const outgoing = page.locator('li.req', { hasText: 'Request sent' }).first()
    await outgoing.getByRole('button', { name: 'Cancel' }).click()
    await outgoing.getByRole('alert').getByText('harness: friends_cancel failed (?fail)').waitFor()
    // the other request rows carry no error, and the add-friend line says nothing
    expect(await page.locator('li.req [role=alert]').count()).toBe(2)
    expect(await page.locator('.add .note').count()).toBe(0)
    await page.getByRole('button', { name: 'Unblock' }).click()
    await page.locator('p.blocked [role=alert]').getByText('harness: friends_unblock failed (?fail)').waitFor()
    expect(await page.locator('.add .note').count()).toBe(0)
    await close(page)
  }, 60_000)

  it("61: a failed Remove or Block shows its error inside the question; a failed Refresh in place of its line", async () => {
    for (const kind of ['Remove', 'Block'] as const) {
      const page = await open(`/?screen=friend&friend=maxk&fail=friends_${kind.toLowerCase()}`)
      await page.getByRole('heading', { name: 'Scouting' }).waitFor()
      await page.getByRole('button', { name: /More: Remove friend/ }).click()
      await page.getByRole('menuitem', { name: kind === 'Remove' ? 'Remove friend' : 'Block' }).click()
      const ask = page.getByRole('alertdialog')
      await ask.getByRole('button', { name: kind, exact: true }).click()
      await ask.getByRole('alert').getByText(`harness: friends_${kind.toLowerCase()} failed (?fail)`).waitFor()
      expect(await page.locator('main.page > p.err').count()).toBe(0)
      await close(page)
    }
    const page = await open('/?screen=friend&friend=maxk&state=friends-refresh-fails')
    await page.getByRole('heading', { name: 'Scouting' }).waitFor()
    await page.getByRole('button', { name: 'Refresh' }).click()
    const actions = page.locator('header .actions')
    await actions.getByRole('alert').getByText('Open the friends list first.').waitFor()
    expect(await actions.getByText(/^Updated /).count()).toBe(0)
    expect(await page.locator('main.page > p.err').count()).toBe(0)
    await close(page)
  }, 90_000)

  it('62, 63: after a Chess.com link "Done", both ✓ read Verified, and Unlink asks "Unlink <username>?" first', async () => {
    const page = await open('/?screen=friends&state=friends-cc-linked')
    const panel = page.locator('section[aria-labelledby="lk-h"]')
    await panel.getByText('Linked. You can remove the code from your Location.').waitFor()
    expect(await panel.getByRole('button', { name: 'Done' }).count()).toBe(1)
    expect(await panel.getByRole('button', { name: 'OK' }).count()).toBe(0)
    expect(await panel.locator('.ok').evaluateAll((els) => els.map((e) => e.getAttribute('title')))).toEqual(['Verified', 'Verified'])
    // Unlink asks; Keep (and Esc) leave it linked and call nothing
    await panel.getByTestId('unlink-chesscom').click()
    await panel.getByText('Unlink you_demo?').waitFor()
    await expect.poll(() => page.evaluate(() => document.activeElement?.textContent?.trim())).toBe('Keep')
    await panel.getByRole('button', { name: 'Keep' }).click()
    expect(await panel.getByText('Unlink you_demo?').count()).toBe(0)
    await panel.getByTestId('unlink-lichess').click()
    await panel.getByText('Unlink you_demo_li?').waitFor()
    await page.keyboard.press('Escape')
    expect(await panel.getByText('Unlink you_demo_li?').count()).toBe(0)
    expect((await calls(page)).filter(([k]) => k === 'unlink')).toEqual([])
    // the confirming Unlink sends it
    await panel.getByTestId('unlink-chesscom').click()
    await panel.getByRole('group', { name: 'Unlink you_demo?' }).getByRole('button', { name: 'Unlink' }).click()
    await expect.poll(async () => (await calls(page)).filter(([k]) => k === 'unlink')).toEqual([['unlink', 'chesscom']])
    await close(page)
  }, 60_000)

  it("64: the list loads as its own layout empty (the words for a screen reader), and nothing moves when it arrives", async () => {
    const page = await open('/?screen=friends&requests=none&friendsSlow=2500')
    const sk = page.getByTestId('friends-skeleton')
    await sk.waitFor()
    expect(await page.getByRole('status').filter({ hasText: 'Opening your friends…' }).count()).toBe(1)
    expect(await sk.locator('li').count()).toBe(5)
    const parts = ['section:has(#fr-h)', 'section:has(#fr-h) .colhead', 'section:has(#fr-h) li.fli', 'section:has(#fr-h) li.fli .names']
    const before = await Promise.all(parts.map((s) => box(page, s)))
    await sk.waitFor({ state: 'detached', timeout: 10_000 })
    const after = await Promise.all(parts.map((s) => box(page, s)))
    // the panel, the column heads and the first row: the same left and top (the names' width is the data's)
    for (let i = 0; i < parts.length; i++) expect([after[i]![0], after[i]![1]], parts[i]).toEqual([before[i]![0], before[i]![1]])
    expect(after[0]![3]).toBe(before[0]![3])
    expect(await page.getByText('Opening your friends…').count()).toBe(0)
    await close(page)
  }, 60_000)

  it("64: a profile loads as its head and strip drawn empty, and they do not move when it arrives", async () => {
    const page = await open('/?screen=friend&friend=maxk&friendsSlow=2500')
    const sk = page.getByTestId('profile-skeleton')
    await sk.waitFor()
    expect(await page.getByRole('status').filter({ hasText: "Opening maxk's profile…" }).count()).toBe(1)
    const parts = ['.who', '.who .av', '.who .name', '.who .facts', '.strip', '.strip .cell', '.strip .cell:nth-child(4)']
    const before = await Promise.all(parts.map((s) => box(page, s)))
    await sk.waitFor({ state: 'detached', timeout: 10_000 })
    await page.getByRole('heading', { name: 'Scouting' }).waitFor()
    const after = await Promise.all(parts.map((s) => box(page, s)))
    for (let i = 0; i < parts.length; i++) {
      expect([after[i]![0], after[i]![1]], parts[i]).toEqual([before[i]![0], before[i]![1]])
      if (parts[i].startsWith('.strip')) expect(after[i]![3], parts[i]).toBe(before[i]![3])
    }
    await close(page)
  }, 60_000)

  it("65: one selected fill (--selected) for Play as and Scouting; one popover style (--raised, --border-strong) for ··· and Challenge", async () => {
    const page = await open('/?screen=friend&friend=maxk')
    await page.getByRole('heading', { name: 'Scouting' }).waitFor()
    const [selected, raised, strong] = await Promise.all([tokenColour(page, '--selected'), tokenColour(page, '--raised'), tokenColour(page, '--border-strong')])
    expect(await page.getByRole('tab', { name: 'As White' }).evaluate((b) => getComputedStyle(b).backgroundColor)).toBe(selected)
    await page.getByRole('button', { name: /More: Remove friend/ }).click()
    const menu = page.getByRole('menu')
    expect(await menu.evaluate((m) => [getComputedStyle(m).backgroundColor, getComputedStyle(m).borderTopColor])).toEqual([raised, strong])
    await page.keyboard.press('Escape')
    await page.getByRole('button', { name: 'Challenge', exact: true }).click()
    const pop = page.getByRole('dialog', { name: 'Challenge maxk' })
    await pop.waitFor()
    expect(await pop.evaluate((m) => [getComputedStyle(m).backgroundColor, getComputedStyle(m).borderTopColor])).toEqual([raised, strong])
    expect(await pop.getByRole('radio', { name: 'Random' }).evaluate((b) => getComputedStyle(b).backgroundColor)).toBe(selected)
    await close(page)
  }, 60_000)

  it("66: the avatars' initials at 15 and 12 px, the popover's title, padding and note on the tokens, the sign-up and recovery gaps on the scale", async () => {
    const list = await open('/?screen=friends')
    await list.locator('li.req .av').first().waitFor()
    expect(await list.locator('li.req .av').first().evaluate((e) => getComputedStyle(e).fontSize)).toBe('12px')
    expect(await list.locator('li.fli .av').first().evaluate((e) => getComputedStyle(e).fontSize)).toBe('12px')
    await list.locator('li.fli', { hasText: 'maxk' }).getByRole('button', { name: 'Challenge', exact: true }).click()
    const pop = list.getByRole('dialog', { name: 'Challenge maxk' })
    await pop.waitFor()
    expect(await pop.evaluate((e) => getComputedStyle(e).padding)).toBe('16px')
    expect(await pop.locator('.t').evaluate((e) => [getComputedStyle(e).fontSize, getComputedStyle(e).lineHeight, getComputedStyle(e).fontWeight])).toEqual(['15px', '21px', '600'])
    expect(await pop.locator('.note').evaluate((e) => getComputedStyle(e).lineHeight)).toBe('17px')
    await close(list)
    const profile = await open('/?screen=friend&friend=maxk')
    await profile.getByRole('heading', { name: 'Scouting' }).waitFor()
    expect(await profile.locator('.who .av').evaluate((e) => getComputedStyle(e).fontSize)).toBe('15px')
    expect(await profile.locator('.who', { has: profile.locator('.av') }).evaluate((e) => getComputedStyle(e).columnGap)).toBe('12px')
    await close(profile)
    const signup = await open('/?screen=friends&state=friends-signup')
    await signup.locator('#hdl').waitFor()
    expect(await signup.locator('.wrap > .col').evaluate((e) => getComputedStyle(e).rowGap)).toBe('16px')
    expect(await signup.locator('.keeps').evaluate((e) => getComputedStyle(e).lineHeight)).toBe('17px')
    await signUp(signup)
    expect(await signup.locator('.wrap > .col').evaluate((e) => getComputedStyle(e).rowGap)).toBe('16px')
    expect(await signup.locator('.code').evaluate((e) => [getComputedStyle(e).fontSize, getComputedStyle(e).lineHeight])).toEqual(['15px', '21px'])
    await close(signup)
  }, 90_000)

  it('next pass: the sign-up and recovery checkboxes draw the focus ring (2px --focus) when Tab reaches them', async () => {
    const page = await open('/?screen=friends&state=friends-signup')
    await page.locator('#hdl').waitFor()
    await tabTo(page, '.cb input')
    expect(await page.evaluate(() => { const s = getComputedStyle(document.activeElement!); return s.outlineColor + ' ' + s.outlineWidth + ' ' + s.outlineStyle })).toBe(FOCUS + ' 2px solid')
    await signUp(page)
    await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur())
    await tabTo(page, '.cb input')
    expect(await page.evaluate(() => { const s = getComputedStyle(document.activeElement!); return s.outlineColor + ' ' + s.outlineWidth + ' ' + s.outlineStyle })).toBe(FOCUS + ' 2px solid')
    await close(page)
  }, 60_000)
})
