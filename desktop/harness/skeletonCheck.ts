/**
 * POLISH-1 D: each screen's skeleton against its loaded screen, by code. In the harness (the fake sidecar answering every
 * request after ?latency ms), at 1440 x 940, Chromium (ZUGZWANG_HARNESS_BROWSER=webkit for WebKit): the screen opened
 * once to the end (so a skeleton that remembers the last layout has one), then again; while its skeleton shows, every
 * [data-section] box (and the listed selectors) is measured, then again once loaded, each clipped to the window (a list
 * running on below it is the same list). A section that moved or changed size by more than 1 px is a failure. Screenshots of both states go to review/scratch/polish1/skeletons/<screen>-{skeleton,
 * loaded}-<browser>.png.
 *
 *   cd desktop && node harness/skeletonCheck.ts [screen ...]      (exit 1 on any failure)
 */
import { mkdirSync, writeFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import { harnessBrowser, harnessBrowserName } from './browser.ts'

const here = dirname(fileURLToPath(import.meta.url))
const root = resolve(here, '..', '..')
const outDir = resolve(root, 'review', 'scratch', 'polish1', 'skeletons')
mkdirSync(outDir, { recursive: true })

interface Screen {
  url: string
  /** present while the skeleton shows */
  skeleton: string
  /** present once loaded (and the skeleton gone) */
  loaded: string
  /** boxes compared, beside every [data-section] */
  extra?: string[]
}
export const SCREENS: Record<string, Screen> = {
  home: { url: '?screen=home', skeleton: '[data-testid="skeleton"]', loaded: '.home dl.figures dd.metric', extra: ['.home main', '.home dl.figures', '.home .pair', '.home .table'] },
  settings: { url: '?screen=settings', skeleton: '[aria-busy="true"]', loaded: '.engine .dot.win', extra: ['#s-engine', '#s-books, h2:has(+ p)'] },
  trainer: { url: '?screen=trainer', skeleton: '[data-testid="skeleton"]', loaded: '[data-testid="repertoire"], [data-testid="explore"]', extra: ['.fams main'] },   // OPEN-6: the tabs
  insights: { url: '?screen=insights', skeleton: '[data-testid="skeleton"]', loaded: 'dl.strip dd.metric', extra: ['section[aria-labelledby="acc-h"], [data-section=row1] .panel:nth-child(1)', '[data-section=row2] .panel:nth-child(1)', '[data-section=row2] .panel:nth-child(2)'] },
  review: { url: '?screen=review&game=main', skeleton: '[data-testid="skeleton"]', loaded: '.report .head', extra: ['[data-section=board-col] .strip', '[data-section=board-col] .board', '[data-section=board-col] .nav', 'aside .tabs', '[data-section=panel] h1', '[data-section=panel] .head .sub', '[data-section=panel] .head .meta', '[data-section=panel] figure', '[data-section=panel] .row.top', '[data-section=panel] .row.phase'] },
  // the first visible rows: a month header, then games (the loaded list runs past the window)
  games: { url: '?screen=games', skeleton: '[data-testid="skeleton"]', loaded: '.table ul li.row .res .dot', extra: ['.table .head', '.table ul > li:nth-child(1)', '.table ul > li:nth-child(2)', '.table ul > li:nth-child(3)', '.table ul > li:nth-child(6)'] },
}

const LAT = Number(process.env.ZUGZWANG_SKEL_LATENCY ?? 2500)
const port = Number(process.env.ZUGZWANG_HARNESS_PORT ?? 5263)
const server = await createServer({ configFile: resolve(here, '..', 'vite.harness.config.ts'), server: { port, strictPort: false, host: '127.0.0.1' }, logLevel: 'silent' })
await server.listen()
const base = server.resolvedUrls!.local[0]
const browser = await harnessBrowser.launch()
const want = process.argv.slice(2).filter((a) => !a.startsWith('--'))
const lines: string[] = []
const say = (s: string) => { lines.push(s); console.log(s) }
let failed = 0
type Box = { x: number; y: number; w: number; h: number } | null
async function boxes(page: import('playwright').Page, sels: string[]): Promise<Record<string, Box>> {
  return page.evaluate((sels) => {
    const out: Record<string, { x: number; y: number; w: number; h: number } | null> = {}
    for (const el of Array.from(document.querySelectorAll('[data-section]'))) {
      const r = el.getBoundingClientRect()
      out['[data-section=' + (el as HTMLElement).dataset.section + ']'] = { x: r.x, y: r.y, w: r.width, h: r.height }
    }
    for (const s of sels) {
      const el = document.querySelector(s)
      const r = el?.getBoundingClientRect()
      out[s] = r ? { x: r.x, y: r.y, w: r.width, h: r.height } : null
    }
    return out
  }, sels)
}
say(`POLISH-1 D skeleton check, ${harnessBrowserName}, 1440 x 940, latency ${LAT} ms, ${new Date().toISOString()}`)
for (const [name, s] of Object.entries(SCREENS)) {
  if (want.length && !want.includes(name)) continue
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 940 } })
  const page = await ctx.newPage()
  // once to the end: a screen that remembers its last layout learns it
  await page.goto(base + s.url)
  await page.locator(s.loaded).first().waitFor({ timeout: 30_000 })
  await page.waitForTimeout(1500)
  for (const pass of ['first open', 'next open']) {
    if (pass === 'first open') await page.evaluate(() => { for (const k of ['zugzwang.homeLayout', 'zugzwang.insightsPatternsH', 'zugzwang.reviewMetaH']) localStorage.removeItem(k) })
    await page.goto(base + s.url + '&latency=' + LAT)
    await page.locator(s.skeleton).first().waitFor({ timeout: 10_000 })
    await page.waitForTimeout(150)
    const a = await boxes(page, s.extra ?? [])
    if (pass === 'next open') await page.screenshot({ path: resolve(outDir, `${name}-skeleton-${harnessBrowserName}.png`) })
    await page.locator(s.loaded).first().waitFor({ timeout: 30_000 })
    await page.waitForTimeout(3 * LAT + 1000)   // the later answers too (each waits LAT; Home asks in three rounds)
    const b = await boxes(page, s.extra ?? [])
    if (pass === 'next open') await page.screenshot({ path: resolve(outDir, `${name}-loaded-${harnessBrowserName}.png`) })
    say(`\n${name}, ${pass}:`)
    const keys = [...new Set([...Object.keys(a), ...Object.keys(b)])]
    for (const k of keys) {
      const p = a[k], q = b[k]
      let verdict: string
      if (!p || !q) verdict = !p && !q ? 'absent both' : p ? 'in the skeleton only' : 'loaded only'
      else {
        // what the window shows: a box clipped to the 940 px viewport (a list that runs on below it is the same list; a box below the window in both states is not seen move)
        const clip = (b: { x: number; y: number; w: number; h: number }) => {
          const top = Math.max(0, b.y), bottom = Math.min(940, b.y + b.h)
          return { x: b.x, y: top, w: b.w, h: Math.max(0, bottom - top) }
        }
        const pc = clip(p), qc = clip(q)
        const d = pc.h === 0 && qc.h === 0 ? { dx: 0, dy: 0, dw: 0, dh: 0 } : { dx: qc.x - pc.x, dy: qc.y - pc.y, dw: qc.w - pc.w, dh: qc.h - pc.h }
        const moved = Object.values(d).some((v) => Math.abs(v) > 1)
        verdict = (moved ? 'MOVED ' : 'same ') + Object.entries(d).map(([k2, v]) => `${k2} ${v.toFixed(1)}`).join(', ') + `  (loaded ${q.x.toFixed(0)},${q.y.toFixed(0)} ${q.w.toFixed(0)}x${q.h.toFixed(0)})`
        if (moved && pass === 'next open') failed++
      }
      if ((verdict === 'in the skeleton only' || verdict === 'loaded only') && pass === 'next open') failed++
      say(`  ${k.padEnd(34)} ${verdict}`)
    }
  }
  await ctx.close()
}
say(`\n${failed ? failed + ' failure(s) on the next open' : 'no section moved on the next open'}`)
writeFileSync(resolve(outDir, `check-${harnessBrowserName}.out`), lines.join('\n') + '\n')
await browser.close()
await server.close()
process.exit(failed ? 1 : 0)
