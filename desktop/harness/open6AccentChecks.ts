/**
 * OPEN-6 E4, G (DESIGN.md "OPEN-6" E: purple for "yours"): a DOM check per screen that the accent (#8B8FF8, --yours, and its
 * lighter tints) appears only on the allowed kinds of element: progress fills, counts waiting for you, the active sidebar item,
 * the selected tab's underline, the selected row in a list, text links; plus the borderline cases left as they are (listed
 * with why in DESIGN.md "OPEN-6 as built, part E"). Every element of the page is read: its colour, background (colour and
 * image), borders, box shadow, outline (when not focused), SVG fill and stroke and underline colour; a colour a child only
 * inherits from its parent is counted once, on the parent. Each element carrying the accent is matched against the allowed
 * kinds' selectors; one that matches none is a failure. At 1440 x 940 (the sidebar open) and 1280 x 720 (the icon rail);
 * screenshots of each screen into review/scratch/ui/open6/screens/ (webkit/screens/ for WebKit) for part G.
 *
 *   cd desktop && node harness/open6AccentChecks.ts
 *   cd desktop && ZUGZWANG_HARNESS_BROWSER=webkit ZUGZWANG_HARNESS_PORT=5288 node harness/open6AccentChecks.ts
 */
import { mkdirSync, writeFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import type { Page } from 'playwright'
import { harnessBrowser, harnessBrowserName } from './browser.ts'

const here = dirname(fileURLToPath(import.meta.url))
const repo = resolve(here, '..', '..')
const out = resolve(repo, 'review', 'scratch', 'ui', 'open6', ...(harnessBrowserName === 'webkit' ? ['webkit'] : []), 'screens')
mkdirSync(out, { recursive: true })
const port = Number(process.env.ZUGZWANG_HARNESS_PORT ?? 5287)
const server = await createServer({ configFile: resolve(here, '..', 'vite.harness.config.ts'), server: { port }, logLevel: 'silent' })
await server.listen()
const browser = await harnessBrowser.launch({ headless: true })
const base = `http://localhost:${port}`

/** the allowed kinds (E1) and the borderline cases kept, each by its selectors */
export const ALLOWED: [string, string][] = [
  ['progress fill', '[data-testid="cover-bar"] > .on, [data-testid="cover-bar"] > .lg'],
  // FIX-1 F7 (owner, 2026-12-02): work in progress, a running job's bar or ring
  ['work in progress (FIX-1 F7)', '[data-testid="activity"] .ring, [role="progressbar"] > span, [data-testid="activity"] svg circle, .bgbar > span, .prog > span'],
  ['count waiting for you', '.sidebar .count, .n.yours, .pdue b.due, .count.yours, .duen, .what .n, .lw.due .lws, .chathead .badge, .focusbtn .dot, [data-testid="unread"]'],
  ['active sidebar item', '.sidebar .item.active, .sidebar .item.active svg, .sidebar .item.active svg *'],
  ["selected tab's underline", '[role="tab"][aria-selected="true"], .tabs button[aria-selected="true"]'],
  ['selected row', '.lines button.on, .row.sel, button.fr[aria-checked="true"], .sidebar .item.game.current'],
  ['text link', 'a, button.link, .link, .credit, .more, .oplink, .whybtn'],
  ['kept: Save, "in your repertoire" (C)', '.save[aria-pressed="true"], .save[aria-pressed="true"] svg, .save[aria-pressed="true"] svg *'],
  ['kept: Show the line (Round 8, 6)', 'button.pri'],
  ['kept: premoves on the board (BOARD-1)', 'cg-board square.premove-dest, cg-board square.current-premove'],
]

interface Screen { name: string; url: string; act?: (p: Page) => Promise<void> }
const SCREENS: Screen[] = [
  { name: 'home', url: '/?screen=home&state=open2' },
  { name: 'play', url: '/?screen=play' },
  { name: 'play-friend', url: '/?screen=play&state=friends-challenge', act: async (p) => { await p.getByRole('button', { name: /^A friend/ }).first().click().catch(() => {}) } },
  { name: 'play-friend-game', url: '/?screen=play&state=fgame' },
  { name: 'puzzles', url: '/?screen=puzzles' },
  { name: 'openings-repertoire', url: '/?screen=trainer&state=open6' },
  { name: 'openings-explore', url: '/?screen=trainer&state=open6', act: async (p) => { await p.getByTestId('tab-explore').click() } },
  { name: 'openings-opening', url: '/?screen=trainer&state=trainer2&descriptions=test', act: async (p) => { await p.getByRole('button', { name: /^Ruy Lopez/ }).first().click(); await p.locator('.lines button').first().waitFor({ timeout: 15_000 }) } },
  { name: 'openings-training', url: '/?screen=trainer&state=trainer2&descriptions=test', act: async (p) => { await p.getByRole('button', { name: /^Ruy Lopez/ }).first().click(); await p.getByRole('button', { name: /^Train this opening/ }).click(); await p.locator('aside:visible .heading', { hasText: 'Your move' }).waitFor({ timeout: 10_000 }) } },
  { name: 'coach', url: '/?screen=coach' },
  // a row selected with the keyboard (J), not opened (a click opens the game in Review: checker E)
  { name: 'games', url: '/?screen=games', act: async (p) => { await p.keyboard.press('j'); await p.keyboard.press('j'); await p.locator('.row.sel').waitFor({ timeout: 5_000 }); if (await p.locator('.tabs').count()) throw new Error('left the Games screen') } },
  { name: 'analysis', url: '/?screen=analysis' },
  { name: 'review-report', url: '/?screen=review&game=main' },
  { name: 'review-moves', url: '/?screen=review&game=main&ply=1&state=why' },
  { name: 'insights', url: '/?screen=insights' },
  { name: 'friends', url: '/?screen=friends&friends=many' },
  { name: 'friends-signup', url: '/?screen=friends&state=friends-signup' },
  { name: 'friend-profile', url: '/?screen=friend&friend=maxk' },
  { name: 'settings', url: '/?screen=settings' },
]
const SIZES = [{ width: 1440, height: 940 }, { width: 1280, height: 720 }]

async function accentEls(page: Page, allowed: [string, string][]) {
  return page.evaluate((allowed) => {
    const isAccent = (s: string) => /rgba?\(139,\s*143,\s*248(,\s*(0?\.\d+|1))?\)/.test(s) && !/rgba\(139,\s*143,\s*248,\s*0\)/.test(s)
    const desc = (e: Element) => {
      const parts: string[] = []
      let x: Element | null = e
      for (let i = 0; x && i < 3; i++, x = x.parentElement) {
        const cls = [...x.classList].filter((c) => !c.startsWith('svelte-')).slice(0, 3).join('.')
        parts.unshift(x.tagName.toLowerCase() + (cls ? '.' + cls : '') + (x.getAttribute('data-testid') ? `[${x.getAttribute('data-testid')}]` : ''))
      }
      const t = (e.textContent ?? '').trim().replace(/\s+/g, ' ').slice(0, 30)
      return parts.join(' > ') + (t ? ` "${t}"` : '')
    }
    const found: { kind: string | null; what: string; props: string[] }[] = []
    for (const e of document.querySelectorAll('body *')) {
      const el = e as HTMLElement
      const r = el.getBoundingClientRect()
      if (!r.width || !r.height) continue
      const cs = getComputedStyle(el)
      if (cs.visibility === 'hidden' || cs.display === 'none' || Number(cs.opacity) === 0) continue
      const ps = el.parentElement ? getComputedStyle(el.parentElement) : null
      const props: string[] = []
      if (isAccent(cs.color) && (!ps || ps.color !== cs.color) && (el.textContent ?? '').trim()) props.push('color')
      if (isAccent(cs.backgroundColor)) props.push('background')
      if (isAccent(cs.backgroundImage)) props.push('background-image')
      for (const side of ['Top', 'Right', 'Bottom', 'Left'] as const)
        if (parseFloat(cs.getPropertyValue(`border-${side.toLowerCase()}-width`)) > 0 && isAccent(cs.getPropertyValue(`border-${side.toLowerCase()}-color`))) props.push(`border-${side.toLowerCase()}`)
      if (isAccent(cs.boxShadow)) props.push('box-shadow')
      if (cs.outlineStyle !== 'none' && parseFloat(cs.outlineWidth) > 0 && isAccent(cs.outlineColor) && !el.matches(':focus, :focus-visible, :focus-within')) props.push('outline')
      if (el instanceof SVGElement) {
        if (cs.fill !== 'none' && isAccent(cs.fill) && (!ps || ps.fill !== cs.fill)) props.push('fill')
        if (cs.stroke !== 'none' && isAccent(cs.stroke) && (!ps || ps.stroke !== cs.stroke)) props.push('stroke')
      }
      if (cs.textDecorationLine !== 'none' && isAccent(cs.textDecorationColor) && (!ps || ps.textDecorationColor !== cs.textDecorationColor || ps.textDecorationLine === 'none')) props.push('underline')
      if (!props.length) continue
      const kind = allowed.find(([, sel]) => el.matches(sel) || !!el.closest(sel.split(',').map((s) => s.trim()).filter((s) => /^(a|button\.link|\.link|\.credit|\.more|\.oplink|\.whybtn)$/.test(s)).join(', ') || ':not(*)'))?.[0] ?? null
      found.push({ kind, what: desc(el), props })
    }
    return found
  }, allowed)
}

const lines: string[] = [`# OPEN-6 E4, ${new Date().toISOString().slice(0, 10)}: node harness/open6AccentChecks.ts, ${harnessBrowserName}; the accent (rgb 139, 143, 248) per screen, by kind`]
let fails = 0
for (const size of SIZES) {
  lines.push(`\n## ${size.width} x ${size.height}`)
  for (const s of SCREENS) {
    const page = await browser.newPage({ viewport: size, deviceScaleFactor: 1 })
    const errors: string[] = []
    page.on('pageerror', (e: Error) => errors.push(e.message.split('\n')[0]))
    await page.goto(base + s.url)
    await page.waitForTimeout(1200)
    let acted = ''
    if (s.act) acted = await s.act(page).then(() => '', (e: Error) => ` (action failed: ${e.message.split('\n')[0].slice(0, 80)})`)
    await page.mouse.move(1, size.height - 1)
    await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur?.())
    await page.waitForTimeout(500)
    const found = await accentEls(page, ALLOWED)
    const bad = found.filter((f) => !f.kind)
    const byKind = new Map<string, number>()
    for (const f of found) if (f.kind) byKind.set(f.kind, (byKind.get(f.kind) ?? 0) + 1)
    if (bad.length || acted) fails++
    lines.push(`${bad.length || acted ? 'FAIL' : 'PASS'}  ${s.name}${acted}: ${found.length} elements carry the accent${byKind.size ? ' (' + [...byKind].map(([k, n]) => `${k} ${n}`).join('; ') + ')' : ''}${bad.length ? `; ${bad.length} not allowed` : ''}${errors.length ? `; page errors ${errors.length}` : ''}`)
    for (const b of bad) lines.push(`      not allowed: ${b.what} [${b.props.join(', ')}]`)
    await page.screenshot({ path: resolve(out, `${s.name}-${size.width}.png`) })
    await page.close()
  }
}
lines.push(`\n${fails} failed`)
writeFileSync(resolve(out, '..', `accent_checks${harnessBrowserName === 'webkit' ? '-webkit' : ''}.out`), lines.join('\n') + '\n')
console.log(lines.join('\n'))
await browser.close()
await server.close()
process.exit(fails ? 1 : 0)
