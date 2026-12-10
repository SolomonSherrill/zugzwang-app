/** UX-2 B shell: shots from the fixture harness (no sidecar) for the states the real app's copy cannot reach: a failed get_game (33), a
 * failed "Analyse now" (40), a top banner (37: a friend's game that cannot be fetched), the update notice (38, 44: beta builds only
 * in the app), the relabel banner (44), the three bottom notices together, under and over a modal (43). Crops only (fixture games
 * carry names). Each state logs its DOM figures (the notices' boxes, their intersections, what is painted at each notice's centre,
 * the banner's x at the start of its animation).
 *   cd desktop && node harness/ux2ShellMock.ts <outDir> [port] */
import { mkdirSync, writeFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import type { Page } from 'playwright'
import { harnessBrowser } from './browser.ts'

const here = dirname(fileURLToPath(import.meta.url))
const desktop = resolve(here, '..')
const out = resolve(process.argv[2])
const port = Number(process.argv[3] ?? 5397)
mkdirSync(out, { recursive: true })
type Clip = { x: number; y: number; width: number; height: number }
const W = 1440, H = 900
const pad = (b: { x: number; y: number; width: number; height: number }, p = 24): Clip => {
  const x = Math.max(0, b.x - p), y = Math.max(0, b.y - p)
  return { x, y, width: Math.min(W - x, b.width + 2 * p), height: Math.min(H - y, b.height + 2 * p) }
}
const box = (sel: string) => async (p: Page): Promise<Clip> => pad((await p.locator(sel).first().boundingBox({ timeout: 8000 }))!)
const NOTICES = '[data-testid="hint"], .update, .relabel'
/** the union of the notices' boxes, padded */
const noticesClip = async (p: Page): Promise<Clip> => {
  const bs = await p.evaluate((sel) => [...document.querySelectorAll(sel)].map((e) => e.getBoundingClientRect()).map((r) => ({ x: r.left, y: r.top, r: r.right, b: r.bottom })), NOTICES)
  const x = Math.min(...bs.map((b) => b.x)), y = Math.min(...bs.map((b) => b.y))
  return pad({ x, y, width: Math.max(...bs.map((b) => b.r)) - x, height: Math.max(...bs.map((b) => b.b)) - y })
}
/** the notices' boxes, every pair's intersection (px²), and whether each notice is what is painted at its centre */
const noticeFigures = async (p: Page) =>
  p.evaluate((sel) => {
    const els = [...document.querySelectorAll(sel)] as HTMLElement[]
    const name = (e: Element) => (e.matches('[data-testid="hint"]') ? 'hint' : e.classList.contains('update') ? 'update' : 'relabel')
    const rs = els.map((e) => ({ n: name(e), r: e.getBoundingClientRect(), z: getComputedStyle(e).zIndex, e }))
    const inter: string[] = []
    for (let i = 0; i < rs.length; i++)
      for (let j = i + 1; j < rs.length; j++) {
        const a = rs[i].r, b = rs[j].r
        const w = Math.min(a.right, b.right) - Math.max(a.left, b.left), h = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top)
        inter.push(rs[i].n + ' x ' + rs[j].n + ': ' + (w > 0 && h > 0 ? Math.round(w) + 'x' + Math.round(h) : '0'))
      }
    const top = rs.map((x) => {
      const t = document.elementFromPoint(x.r.left + x.r.width / 2, x.r.top + x.r.height / 2)
      return x.n + ' on top at its centre: ' + (t && x.e.contains(t) ? 'yes' : 'no (' + (t ? t.tagName.toLowerCase() + '.' + String(t.className).split(' ')[0] : 'none') + ')')
    })
    return { boxes: rs.map((x) => x.n + ' ' + Math.round(x.r.width) + 'x' + Math.round(x.r.height) + '@' + Math.round(x.r.left) + ',' + Math.round(x.r.top)), intersections: inter, top }
  }, NOTICES)
const hintsOn = (p: Page) => p.addInitScript(() => localStorage.setItem('zugzwang-hints', JSON.stringify({ on: true, seen: [] })))
const log: string[] = []
const say = (s: string) => { console.log(s); log.push(s) }
const shots: { name: string; url: string; init?: (p: Page) => Promise<void>; act?: (p: Page) => Promise<void>; clip: (p: Page) => Promise<Clip>; figures?: (p: Page) => Promise<unknown> }[] = [
  // 33: get_game fails: the latest game's card
  { name: 'i33-home-fail', url: '/?screen=home&fail=get_game', clip: box('.card.latest') },
  // 40: "Analyse now" fails: the continue strip (before: "Analysis could not start" under "Started"? the strip as it is)
  {
    name: 'i40-strip-fail', url: '/?screen=home&fail=analyze_pending',
    act: async (p) => { await p.getByRole('button', { name: 'Analyse now' }).click(); await p.waitForTimeout(800) },
    clip: box('.continue'),
    figures: async (p) => p.locator('.continue').innerText(),
  },
  // 37: a top banner (a friend's game that cannot be fetched); its x at the start of the pop animation and at its end
  {
    name: 'i37-banner', url: '/?screen=friend&friend=maxk&fail=friends_game',
    act: async (p) => {
      // the banner caught as it is added: its animation set back to its first frame, measured, then let run
      await p.evaluate(() => {
        new MutationObserver((_, o) => {
          const el = document.querySelector('.backend-banner')
          if (!el) return
          o.disconnect()
          const a = el.getAnimations()[0]
          const fig: Record<string, unknown> = {}
          if (a) {
            a.pause(); a.currentTime = 0
            const s = el.getBoundingClientRect()
            fig.fromTransform = (a.effect as KeyframeEffect).getKeyframes()[0]?.transform
            fig.startCentre = Math.round((s.left + s.width / 2) * 10) / 10
            fig.startLeft = Math.round(s.left * 10) / 10
            a.play()
          } else fig.animation = 'none'
          ;(window as unknown as { __banner: unknown }).__banner = fig
        }).observe(document.body, { childList: true, subtree: true })
      })
      await p.getByRole('button', { name: 'Analyse' }).first().click()
      await p.locator('.backend-banner').waitFor()
    },
    clip: box('.backend-banner'),
    figures: async (p) => p.locator('.backend-banner').evaluate((el) => {
      const r = el.getBoundingClientRect()
      return { ...((window as unknown as { __banner: object }).__banner ?? {}), endCentre: Math.round((r.left + r.width / 2) * 10) / 10, endLeft: Math.round(r.left * 10) / 10 }
    }),
  },
  // 38, 44: the update notice (offer), and the backup-failed state's three buttons
  { name: 'i38-update', url: '/?screen=home&update=offer', clip: box('.update'), figures: async (p) => p.locator('.update').evaluate((e) => getComputedStyle(e).borderColor) },
  { name: 'i44-update-failed', url: '/?screen=home&update=backup-failed', clip: box('.update') },
  // 44: the relabel banner's Dismiss (done)
  { name: 'i44-relabel', url: '/?screen=home&relabel=done', clip: box('.relabel'), figures: async (p) => p.locator('.relabel button').evaluate((e) => getComputedStyle(e).color) },
  // 43: the three bottom notices together (Insights' hint, the relabel banner, the update notice), then under a modal (the sheet)
  { name: 'i43-notices', url: '/?screen=insights&relabel=running&update=offer', init: hintsOn, clip: noticesClip, figures: noticeFigures },
  {
    name: 'i43-notices-modal', url: '/?screen=insights&relabel=running&update=offer', init: hintsOn,
    act: async (p) => { await p.locator('nav .search').first().focus(); await p.keyboard.press('Shift+Slash'); await p.waitForTimeout(500) },
    clip: noticesClip, figures: noticeFigures,
  },
  {
    name: 'i43-notices-cmdk', url: '/?screen=insights&relabel=running&update=offer', init: hintsOn,
    act: async (p) => { await p.keyboard.press('Meta+k'); await p.waitForTimeout(500) },
    clip: noticesClip, figures: noticeFigures,
  },
]
const server = await createServer({ configFile: resolve(desktop, 'vite.harness.config.ts'), server: { port, strictPort: true, host: '127.0.0.1' }, logLevel: 'silent' })
await server.listen()
const browser = await harnessBrowser.launch({ headless: true })
for (const s of shots) {
  const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 2 })
  try {
    if (s.init) await s.init(page)
    await page.goto('http://127.0.0.1:' + port + s.url)
    await page.waitForTimeout(2500)
    if (s.act) await s.act(page)
    await page.mouse.move(2, 2)
    await page.waitForTimeout(600)
    const clip = await s.clip(page)
    await page.screenshot({ path: join(out, s.name + '.png'), clip })
    say(s.name + ' ok ' + JSON.stringify(clip) + (s.figures ? ' ' + JSON.stringify(await s.figures(page)) : ''))
  } catch (e) { say(s.name + ' ERR ' + String(e).slice(0, 300)) }
  await page.close()
}
writeFileSync(join(out, 'mock.txt'), log.join('\n') + '\n')
await browser.close()
await server.close()
