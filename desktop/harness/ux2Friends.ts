/**
 * UX-2 B friends: the before and after shots of the Friends screen and its popovers, from the fixture harness (harness/friendsHarness.ts,
 * friends_fixtures.json: every handle made up), 1440 x 900 at device scale 2, with the DOM checks for clipping and overflow per state
 * and, for the loading states (64), the boxes of the list's and the profile's parts while loading and after the data arrives.
 * The real app reaches only Friends' sign-up (its identity lives in the login keychain, never touched): harness/ux2FriendsReal.ts.
 *
 *   cd desktop && node harness/ux2Friends.ts <out dir> [filter]      writes <out>/<state>.png and <out>/checks.json
 */
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { createServer as netServer } from 'node:net'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import type { Page } from 'playwright'
import { harnessBrowser } from './browser.ts'

const here = dirname(fileURLToPath(import.meta.url))
const desktop = resolve(here, '..')
const [outArg, filter] = process.argv.slice(2)
if (!outArg) throw new Error('usage: node harness/ux2Friends.ts <out dir> [filter]')
const out = resolve(outArg)
mkdirSync(out, { recursive: true })

/** boxes of the parts that must not move when the data arrives (64) */
function boxes(sels: string[]) {
  const o: Record<string, number[] | null> = {}
  // the screen on view (other screens stay mounted, hidden)
  const screen = [...document.querySelectorAll('.screen')].find((x) => x.getBoundingClientRect().width > 0) ?? document.body
  for (const s of sels) {
    const e = [...screen.querySelectorAll(s)].find((x) => x.getBoundingClientRect().width > 0)
    const r = e?.getBoundingClientRect()
    o[s] = r ? [Math.round(r.left * 10) / 10, Math.round(r.top * 10) / 10, Math.round(r.width * 10) / 10, Math.round(r.height * 10) / 10] : null
  }
  return o
}
/** clipping and overflow in the screen's content (the sidebar left out): a box outside the viewport, a box past a clipping
 *  ancestor, and an element whose content is wider than its box where nothing should scroll (an ellipsis is meant) */
function domChecks() {
  const root = ([...document.querySelectorAll('.screen')].find((x) => x.getBoundingClientRect().width > 0) ?? document.body) as HTMLElement
  const W = innerWidth
  const vis = (el: Element) => {
    const r = el.getBoundingClientRect()
    if (r.width < 1 || r.height < 1) return false
    const cs = getComputedStyle(el)
    return cs.visibility !== 'hidden' && cs.display !== 'none' && Number(cs.opacity) > 0.05
  }
  const desc = (el: Element) => {
    const e = el as HTMLElement
    const cls = typeof e.className === 'string' ? e.className.trim().split(/\s+/).filter((c) => !c.startsWith('svelte-')).slice(0, 3).join('.') : ''
    return e.tagName.toLowerCase() + (cls ? '.' + cls : '') + ' "' + (e.innerText ?? '').trim().replace(/\s+/g, ' ').slice(0, 30) + '"'
  }
  // a visually hidden status line (clip, 1 px) is meant to be clipped: left out
  const els = [...root.querySelectorAll('*'), ...document.querySelectorAll('.popat *')].filter(vis).filter((e) => getComputedStyle(e).clip === 'auto')
  const outside: string[] = [], clipped: string[] = [], hscroll: string[] = []
  for (const el of els) {
    const r = el.getBoundingClientRect()
    if (r.left < -0.5 || r.right > W + 0.5) outside.push(desc(el) + ' x ' + r.left.toFixed(1) + '..' + r.right.toFixed(1))
    // the nearest clipping ancestor, none past a position: fixed box (a popover placed by use:floating escapes its panel)
    let a = getComputedStyle(el).position === 'fixed' ? null : el.parentElement
    while (a && a !== document.body) {
      const cs = getComputedStyle(a)
      if (cs.overflowX !== 'visible' || cs.overflowY !== 'visible') break
      if (cs.position === 'fixed') { a = null; break }
      a = a.parentElement
    }
    if (a && a !== document.body) {
      const cs = getComputedStyle(a)
      const scrolls = /auto|scroll/.test(cs.overflowX + cs.overflowY)
      const ar = a.getBoundingClientRect()
      if (!scrolls && (r.left < ar.left - 0.5 || r.right > ar.right + 0.5 || r.top < ar.top - 0.5 || r.bottom > ar.bottom + 0.5)) clipped.push(desc(el) + ' in ' + desc(a))
    }
    const cs = getComputedStyle(el)
    const he = el as HTMLElement
    if (he.scrollWidth > he.clientWidth + 1 && cs.textOverflow !== 'ellipsis' && !/auto|scroll/.test(cs.overflowX) && he.clientWidth > 0 && !(el instanceof SVGElement))
      hscroll.push(desc(el) + ' ' + he.scrollWidth + ' > ' + he.clientWidth)
  }
  return { checked: els.length, outside: outside.length, clipped: clipped.length, hscroll: hscroll.length, examples: [...outside, ...clipped, ...hscroll].slice(0, 8) }
}

const LIST_PARTS = ['main.page', '.add', 'main.page > section.panel', 'section:has(#fr-h)', 'section:has(#fr-h) .phead', 'section:has(#fr-h) .colhead', 'section:has(#fr-h) li.fli', 'section:has(#fr-h) li.fli .av, section:has(#fr-h) li.fli .avsk', 'section:has(#fr-h) li.fli .names']
const PROFILE_PARTS = ['main.page', '.who', '.who .av', '.who .name', '.who .facts', '.strip', '.strip .cell', '.strip .cell:nth-child(4)']
/** loading: shot once `wait` shows (the screen's header, the slow answers still out), then the parts' boxes after the data */
interface S { name: string; url: string; act?: (p: Page) => Promise<void>; loading?: { wait: string; parts: string[] } }
const signup = async (p: Page) => {
  await p.locator('#hdl').fill('new_demo')
  await p.getByText('Available').waitFor()
  for (const c of await p.locator('.cb input').all()) await c.check()
  await p.getByRole('button', { name: 'Create account' }).click()
  await p.getByText('Save your recovery code').waitFor()
}
const tabTo = async (p: Page, sel: string) => {
  for (let i = 0; i < 40; i++) {
    await p.keyboard.press('Tab')
    if (await p.evaluate((s) => document.activeElement?.matches(s) ?? false, sel)) return
  }
  throw new Error('Tab never reached ' + sel)
}
const states: S[] = [
  { name: 'i59-challenge-waiting', url: '/?screen=friends', act: async (p) => {
    const btn = p.locator('li.fli', { hasText: 'maxk' }).getByRole('button', { name: 'Challenge', exact: true })
    await btn.click()
    const pop = p.getByRole('dialog', { name: 'Challenge maxk' })
    await pop.getByRole('button', { name: 'Send challenge' }).click()
    await pop.getByText(/Waiting for maxk/).waitFor()
    await p.keyboard.press('Escape')
    await pop.waitFor({ state: 'detached' })
    await btn.click()
    await pop.waitFor()
  } },
  { name: 'i60-row-error', url: '/?screen=friends&fail=friends_answer', act: async (p) => {
    await p.locator('li.req').first().getByRole('button', { name: 'Accept' }).click()
    await p.waitForTimeout(400)
  } },
  { name: 'i60-unblock-error', url: '/?screen=friends&blocked=1&fail=friends_unblock', act: async (p) => {
    await p.getByRole('button', { name: 'Unblock' }).click()
    await p.waitForTimeout(400)
  } },
  { name: 'i61-remove-error', url: '/?screen=friend&friend=maxk&fail=friends_remove', act: async (p) => {
    await p.getByRole('heading', { name: 'Scouting' }).waitFor()
    await p.getByRole('button', { name: /More: Remove friend/ }).click()
    await p.getByRole('menuitem', { name: 'Remove friend' }).click()
    await p.getByRole('alertdialog').getByRole('button', { name: 'Remove' }).click()
    await p.waitForTimeout(400)
  } },
  { name: 'i61-refresh-error', url: '/?screen=friend&friend=maxk&state=friends-refresh-fails', act: async (p) => {
    await p.getByRole('heading', { name: 'Scouting' }).waitFor()
    await p.getByRole('button', { name: 'Refresh' }).click()
    await p.waitForTimeout(400)
  } },
  { name: 'i62-cc-linked', url: '/?screen=friends&state=friends-cc-linked' },
  { name: 'i62-unlink-ask', url: '/?screen=friends&state=friends-cc-linked', act: async (p) => {
    await p.getByRole('button', { name: 'Unlink' }).first().click()
    await p.waitForTimeout(400)
  } },
  { name: 'i64-loading-list', url: '/?screen=friends&friendsSlow=4000', loading: { wait: '.screen header h1:text-is("Friends")', parts: LIST_PARTS } },
  // measured only (no before shot): nothing above the list, and the heartbeat's count of requests known
  { name: 'm64-loading-list-norequests', url: '/?screen=friends&requests=none&friendsSlow=4000', loading: { wait: '.screen header h1:text-is("Friends")', parts: LIST_PARTS } },
  { name: 'm64-loading-list-hint', url: '/?screen=friends&friendsHint=2&friendsSlow=4000', loading: { wait: '.screen header h1:text-is("Friends")', parts: LIST_PARTS } },
  { name: 'i64-loading-profile', url: '/?screen=friend&friend=maxk&friendsSlow=4000', loading: { wait: '.crumb h1:text-is("maxk")', parts: PROFILE_PARTS } },
  { name: 'i65-menu', url: '/?screen=friend&friend=maxk', act: async (p) => {
    await p.getByRole('heading', { name: 'Scouting' }).waitFor()
    await p.getByRole('button', { name: /More: Remove friend/ }).click()
    await p.getByRole('menu').waitFor()
  } },
  { name: 'i65-challenge-form', url: '/?screen=friends', act: async (p) => {
    await p.locator('li.fli', { hasText: 'maxk' }).getByRole('button', { name: 'Challenge', exact: true }).click()
    await p.getByRole('dialog', { name: 'Challenge maxk' }).getByText(/Ratings shown in the game/).waitFor()
  } },
  { name: 'i66-list', url: '/?screen=friends' },
  { name: 'i66-profile', url: '/?screen=friend&friend=maxk' },
  { name: 'i66-signup', url: '/?screen=friends&state=friends-signup' },
  { name: 'i66-recovery', url: '/?screen=friends&state=friends-signup', act: signup },
  { name: 'i09-signup-checkbox-focus', url: '/?screen=friends&state=friends-signup', act: (p) => tabTo(p, '.cb input') },
  { name: 'i09-recovery-checkbox-focus', url: '/?screen=friends&state=friends-signup', act: async (p) => { await signup(p); await tabTo(p, '.cb input') } },
]

function freePort(): Promise<number> {
  return new Promise((ok, fail) => {
    const s = netServer()
    s.once('error', fail)
    s.listen(0, '127.0.0.1', () => { const port = (s.address() as { port: number }).port; s.close(() => ok(port)) })
  })
}
const port = await freePort()
const server = await createServer({ configFile: resolve(desktop, 'vite.harness.config.ts'), server: { port, strictPort: true, host: '127.0.0.1' }, logLevel: 'silent' })
await server.listen()
const browser = await harnessBrowser.launch({ headless: true })
const results: Record<string, unknown> = {}
// warm Vite's transform cache, so no state's timing includes the first compile
{ const p = await browser.newPage(); await p.goto('http://127.0.0.1:' + port + '/?screen=friends'); await p.waitForTimeout(3000); await p.close() }
for (const s of states.filter((x) => !filter || new RegExp(filter).test(x.name))) {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 })
  await ctx.addInitScript(() => localStorage.setItem('zugzwang-accounts', JSON.stringify({ chesscom: 'you_demo', lichess: '' })))
  const page = await ctx.newPage()
  const r: Record<string, unknown> = {}
  try {
    const t0 = Date.now()
    await page.goto('http://127.0.0.1:' + port + s.url)
    if (s.loading) {
      await page.locator(s.loading.wait).first().waitFor()
      await page.waitForTimeout(300)
      r.loadingAtMs = Date.now() - t0
      r.whileLoading = await page.evaluate(boxes, s.loading.parts)
      r.loadingText = await page.evaluate(() => ([...document.querySelectorAll('.screen')].find((x) => x.getBoundingClientRect().width > 0)?.textContent ?? '').replace(/\s+/g, ' ').trim().slice(0, 160))
      r.statusText = await page.evaluate(() => [...document.querySelectorAll('[role=status], [aria-busy=true]')].filter((e) => !e.closest('.banners')).map((e) => (e.textContent ?? '').trim()).filter(Boolean))
      await page.mouse.move(1, 899)
      await page.screenshot({ path: join(out, s.name + '.png') })
      r.dom = await page.evaluate(domChecks)
      await page.waitForTimeout(5000)
      r.afterData = await page.evaluate(boxes, s.loading.parts)
    } else {
      await page.waitForTimeout(1800)
      if (s.act) await s.act(page)
      await page.waitForTimeout(500)
      if (!s.name.includes('focus')) await page.mouse.move(1, 899)
      await page.screenshot({ path: join(out, s.name + '.png') })
      r.dom = await page.evaluate(domChecks)
    }
    console.log(s.name, 'ok')
  } catch (e) {
    r.error = String(e).slice(0, 300)
    console.log(s.name, 'ERR', r.error)
  }
  results[s.name] = r
  await ctx.close()
}
// a filtered run keeps the other states' figures
const prev = filter && existsSync(join(out, 'checks.json')) ? JSON.parse(readFileSync(join(out, 'checks.json'), 'utf8')) : {}
writeFileSync(join(out, 'checks.json'), JSON.stringify({ ...prev, ...results }, null, 1) + '\n')
await browser.close()
await server.close()
