/**
 * BOARD-2 D3 (owner, 2026-11-29 20:17: "it still doesn't consistently run at high fps, especially in review"): Review's
 * and Play's main-thread work per interaction, in a release build of the harness (vite build, then served), in headless
 * Chromium and WebKit (Playwright), at 1440 x 940, on a real-size game (62 moves) with the card, the graph and the move list:
 *   review-step       ←/→ along the game at 10 steps a second (60 steps, the Moves tab: card, graph, list);
 *   review-variation  a card's line played as a variation, stepped ←/→ (20 steps);
 *   review-drag       a piece dragged on Review's board (5 drags, each a variation move);
 *   review-replay     20 moves forward 400 ms apart (each animated);
 *   play-grow         a friend game's list growing a ply every 250 ms to 60 moves (harness state fgame-grow).
 * Per interaction: the main-thread time per step (the input's own task and microtasks, then the render of the next frame:
 * rAF to after-paint), p50 and p95; frames whose render took over 8.3 ms and over 16.7 ms; long tasks over 50 ms (Chromium's
 * PerformanceObserver; WebKit has none, so there: steps or frames over 50 ms). Headless: rAF is paced at 60 Hz by the
 * browser's own timer, so frame *intervals* say little; the work is what is measured.
 *   cd desktop && node harness/board2Perf.ts <label> [outFile]
 */
import { copyFileSync, writeFileSync, mkdirSync } from 'node:fs'
import { resolve, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'
import { build, preview } from 'vite'
import { chromium, webkit, type Page, type BrowserType } from 'playwright'

const here = dirname(fileURLToPath(import.meta.url))
const label = process.argv[2] ?? 'run'
const root = resolve(here, '..', '..')
const main = root.includes('/.work/') ? root.slice(0, root.indexOf('/.work/')) : root
const outFile = process.argv[3] ?? resolve(root, 'review', 'scratch', 'board2', `perf_${label}.out`)
const outDir = resolve(main, '.work', 'board2', 'perfbuild-' + label)
const configFile = resolve(here, '..', 'vite.harness.config.ts')
const GAME = Number(process.env.ZUGZWANG_PERF_GAME ?? 1708) // keys_fixtures: 124 plies
// experiments: one interaction only, prefs set, the Report tab instead of Moves, one browser, no rebuild
const ONLY = process.env.ZUGZWANG_PERF_ONLY ?? ''
const PREFS = process.env.ZUGZWANG_PERF_PREFS ? JSON.parse(process.env.ZUGZWANG_PERF_PREFS) : null
const TAB = process.env.ZUGZWANG_PERF_TAB ?? 'Moves'
const BROWSERS = (process.env.ZUGZWANG_PERF_BROWSERS ?? 'chromium,webkit').split(',')
const want = (k: string) => !ONLY || ONLY.split(',').includes(k)

if (!process.env.ZUGZWANG_PERF_NOBUILD) await build({ configFile, logLevel: 'warn', build: { outDir, emptyOutDir: true } })
// the friends' synthetic fixtures sit in the harness folder (served by the dev server, not emitted by a build)
copyFileSync(resolve(here, 'friends_fixtures.json'), resolve(outDir, 'friends_fixtures.json'))
const port = Number(process.env.ZUGZWANG_HARNESS_PORT ?? 5241)
const server = await preview({ configFile, logLevel: 'warn', build: { outDir }, preview: { port, strictPort: true, host: '127.0.0.1' } })
const base = `http://127.0.0.1:${port}`

function instrument() {
  type P = { frames: { cost: number; interval: number }[]; steps: number[]; sync: number[]; render: number[]; long: number[]; on: boolean }
  const w = window as unknown as { __perf: P }
  w.__perf = { frames: [], steps: [], sync: [], render: [], long: [], on: false }
  const P = w.__perf
  let last = 0
  const loop = (t: number) => {
    const s = performance.now()
    const f = { cost: 0, interval: last ? t - last : 0 }
    last = t
    if (P.on) P.frames.push(f)
    const mc = new MessageChannel()
    mc.port1.onmessage = () => (f.cost = performance.now() - s)
    mc.port2.postMessage(0)
    requestAnimationFrame(loop)
  }
  requestAnimationFrame(loop)
  const step = () => {
    if (!P.on) return
    const t0 = performance.now()
    const m1 = new MessageChannel()
    m1.port1.onmessage = () => {
      const sync = performance.now() - t0
      requestAnimationFrame(() => {
        const r0 = performance.now()
        const m2 = new MessageChannel()
        m2.port1.onmessage = () => {
          const render = performance.now() - r0
          P.steps.push(sync + render)
          P.sync.push(sync)
          P.render.push(render)
        }
        m2.port2.postMessage(0)
      })
    }
    m1.port2.postMessage(0)
  }
  addEventListener('keydown', step, true)
  addEventListener('mouseup', step, true)
  try {
    new PerformanceObserver((l) => {
      if (P.on) for (const e of l.getEntries()) P.long.push(e.duration)
    }).observe({ type: 'longtask', buffered: false })
  } catch {
    /* WebKit: no long-task entries */
  }
}

const q = (a: number[], p: number) => {
  if (!a.length) return null
  const s = [...a].sort((x, y) => x - y)
  return +s[Math.min(s.length - 1, Math.floor(p * s.length))].toFixed(2)
}
async function collect(page: Page, extraSteps: number[] = []) {
  const p = (await page.evaluate(() => {
    const w = window as unknown as { __perf: { frames: { cost: number; interval: number }[]; steps: number[]; sync: number[]; render: number[]; long: number[]; on: boolean } }
    w.__perf.on = false
    return w.__perf
  })) as { frames: { cost: number; interval: number }[]; steps: number[]; sync: number[]; render: number[]; long: number[] }
  const steps = [...p.steps, ...extraSteps]
  const costs = p.frames.map((f) => f.cost).filter((c) => c > 0)
  return {
    steps: steps.length,
    stepP50: q(steps, 0.5),
    stepP95: q(steps, 0.95),
    stepMax: q(steps, 1),
    syncP50: q(p.sync, 0.5),
    syncP95: q(p.sync, 0.95),
    renderP50: q(p.render, 0.5),
    renderP95: q(p.render, 0.95),
    frames: costs.length,
    framesOver8_3: costs.filter((c) => c > 8.3).length,
    framesOver16_7: costs.filter((c) => c > 16.7).length,
    longTasks: p.long.length,
    longTaskMaxMs: q(p.long, 1),
    over50: steps.filter((s) => s > 50).length + costs.filter((c) => c > 50).length,
  }
}
const start = (page: Page) =>
  page.evaluate(() => {
    const w = window as unknown as { __perf: { frames: unknown[]; steps: unknown[]; long: unknown[]; on: boolean } }
    w.__perf.frames = []
    w.__perf.steps = []
    ;(w.__perf as unknown as { sync: unknown[]; render: unknown[] }).sync = []
    ;(w.__perf as unknown as { sync: unknown[]; render: unknown[] }).render = []
    w.__perf.long = []
    w.__perf.on = true
  })

async function open(b: Awaited<ReturnType<BrowserType['launch']>>, url: string): Promise<Page> {
  const page = await b.newPage({ viewport: { width: 1440, height: 940 } })
  if (PREFS) await page.addInitScript((p) => localStorage.setItem('zugzwang.prefs', JSON.stringify(p)), PREFS)
  await page.addInitScript(instrument)
  await page.goto(base + url)
  await page.locator('cg-board:visible').first().waitFor()
  await page.waitForTimeout(1200)
  return page
}

async function measure(bt: BrowserType) {
  const b = await bt.launch({ headless: true })
  const out: Record<string, unknown> = { browser: bt.name(), version: b.version() }
  try {
    // ←/→ at 10 a second, the Moves tab open (card, graph, list)
    let page = await open(b, `/?screen=review&game=${GAME}&ply=0&state=cards`)
    await page.getByRole('tab', { name: TAB }).click()
    await page.waitForTimeout(800)
    if (want('review-step')) {
      await start(page)
      for (let i = 0; i < 60; i++) {
        await page.keyboard.press('ArrowRight')
        await page.waitForTimeout(100)
      }
      await page.waitForTimeout(400)
      out['review-step'] = await collect(page)
    }
    // a card's line as a variation, stepped
    await page.keyboard.press('Home')
    let found = false
    for (let i = 0; i < 124 && !found; i++) {
      await page.keyboard.press('ArrowRight')
      await page.waitForTimeout(40)
      found = (await page.locator('[data-testid="card-show"]').count()) > 0
    }
    if (found && want('review-variation')) {
      await page.locator('[data-testid="card-show"]').click()
      await page.waitForTimeout(600)
      await start(page)
      for (let i = 0; i < 20; i++) {
        await page.keyboard.press(i % 4 < 2 ? 'ArrowRight' : 'ArrowLeft')
        await page.waitForTimeout(100)
      }
      await page.waitForTimeout(400)
      out['review-variation'] = await collect(page)
    } else if (want('review-variation')) out['review-variation'] = 'no card with a line in this game'
    await page.close()
    if (!want('review-drag') && !want('review-replay') && !want('play-grow')) return out
    // drags on Review's board: 5 moves, each a variation move (from the start position, then back)
    page = await open(b, `/?screen=review&game=${GAME}&ply=0`)
    const box = (await page.locator('cg-board:visible').first().boundingBox())!
    const black = await page.locator('.cg-wrap:visible').first().evaluate((e) => e.classList.contains('orientation-black'))
    const s = box.width / 8
    const at = (sq: string) => {
      const f = sq.charCodeAt(0) - 97
      const r = Number(sq[1]) - 1
      return { x: box.x + (black ? 7 - f + 0.5 : f + 0.5) * s, y: box.y + (black ? r + 0.5 : 7 - r + 0.5) * s }
    }
    await page.keyboard.press('Home')
    await page.waitForTimeout(300)
    await start(page)
    for (const [f, t] of [['e2', 'e4'], ['d2', 'd4'], ['g1', 'f3'], ['b1', 'c3'], ['c2', 'c4']]) {
      const a = at(f)
      const z = at(t)
      await page.mouse.move(a.x, a.y)
      await page.mouse.down()
      await page.mouse.move(z.x, z.y, { steps: 20 })
      await page.mouse.up()
      await page.waitForTimeout(500)
      await page.keyboard.press('Escape')
      await page.waitForTimeout(300)
    }
    out['review-drag'] = await collect(page)
    // 20 animated moves
    await page.keyboard.press('Home')
    await page.waitForTimeout(300)
    await start(page)
    for (let i = 0; i < 20; i++) {
      await page.keyboard.press('ArrowRight')
      await page.waitForTimeout(400)
    }
    out['review-replay'] = await collect(page)
    await page.close()
    // Play's list growing to 60 moves (a ply every 250 ms)
    page = await open(b, '/?screen=play&state=fgame-grow')
    await start(page)
    await page.waitForFunction(() => (window as unknown as { __zzGrowDone?: boolean }).__zzGrowDone === true, null, { timeout: 60_000 })
    const grow = (await page.evaluate(() => (window as unknown as { __zzGrowWork?: number[] }).__zzGrowWork ?? [])) as number[]
    out['play-grow'] = await collect(page, grow)
    await page.close()
  } finally {
    await b.close()
  }
  return out
}

// each browser measured REPEAT times; every figure is the median of the runs (the machine is shared: one run swings)
const REPEAT = Number(process.env.ZUGZWANG_PERF_REPEAT ?? 3)
const med = (xs: number[]) => {
  const s = xs.filter((x) => typeof x === 'number').sort((a, b) => a - b)
  return s.length ? s[Math.floor((s.length - 1) / 2)] : null
}
const results: Record<string, unknown>[] = []
for (const name of BROWSERS) {
  const runs: Record<string, unknown>[] = []
  for (let i = 0; i < REPEAT; i++) runs.push(await measure(name === 'webkit' ? webkit : chromium))
  const out: Record<string, unknown> = { browser: runs[0].browser, version: runs[0].version, runs: REPEAT }
  for (const k of Object.keys(runs[0])) {
    if (k === 'browser' || k === 'version') continue
    const vs = runs.map((r) => r[k])
    if (typeof vs[0] !== 'object' || vs[0] === null) {
      out[k] = vs[0]
      continue
    }
    const m: Record<string, number | null> = {}
    for (const f of Object.keys(vs[0] as object)) m[f] = med(vs.map((v) => (v as Record<string, number>)[f]))
    out[k] = m
  }
  results.push(out)
}
await server.close()
mkdirSync(dirname(outFile), { recursive: true })
const lines = [`BOARD-2 D3 perf, ${label}, ${new Date().toISOString()}, game ${GAME} (keys_fixtures), release build of the harness; each figure the median of ${REPEAT} runs`]
for (const r of results) {
  lines.push(`== ${r.browser} ${r.version}`)
  for (const [k, v] of Object.entries(r)) if (k !== 'browser' && k !== 'version') lines.push(`  ${k}: ${JSON.stringify(v)}`)
}
writeFileSync(outFile, lines.join('\n') + '\n')
console.log(lines.join('\n'))
