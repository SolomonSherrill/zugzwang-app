/**
 * POLISH-1 D: how long Home and Games take to open in the real app's way: the App mounted first, then the REAL sidecar
 * (sidecar/main.py) spawned on a COPY of a backup (never the live database), every request the app sends at start sent to
 * it. A release build of the harness (vite build) so module loading is the app's, not the dev server's. Headless Chromium
 * at 1440 x 940; never a window.
 *
 *   cd desktop && node harness/openProfile.ts <copy.db> <label> [screen ...]       (screens: home games; default both)
 *
 * Per screen, three COLD opens (a fresh copy of the database and a fresh sidecar each: the app launched on that screen)
 * and three WARM opens (the app already up: the sidebar to Coach, then back): ms from the start (cold: navigation; warm:
 * the click) to the skeleton and to each section's content, and every request with when it was sent and answered.
 * Writes review/scratch/polish1/open_<label>.out. ZUGZWANG_DATA_DIR and HOME are a temp folder per open.
 */
import { spawn, type ChildProcess } from 'node:child_process'
import { copyFileSync, mkdtempSync, mkdirSync, writeFileSync, rmSync } from 'node:fs'
import { tmpdir, loadavg } from 'node:os'
import { resolve, dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { build, preview } from 'vite'
import { chromium, type Page } from 'playwright'

const here = dirname(fileURLToPath(import.meta.url))
const root = resolve(here, '..', '..')
const main = root.includes('/.work/') ? root.slice(0, root.indexOf('/.work/')) : root
const [db, label = 'run', ...screensArg] = process.argv.slice(2)
if (!db) throw new Error('usage: node harness/openProfile.ts <copy.db> <label> [screen ...]')
if (resolve(db) === resolve(process.env.HOME ?? '', '.zugzwang', 'zugzwang.db')) throw new Error('refusing the live database')
const screens = screensArg.length ? screensArg : ['home', 'games']
const RUNS = Number(process.env.ZUGZWANG_OPEN_RUNS ?? 3)
const PY = resolve(main, '.venv', 'bin', 'python')

/** per screen: the marks timed, each a selector whose first appearance is the mark */
/** a section's mark is its real content: an element holding a placeholder (POLISH-1's skeletons) does not count */
const MARKS: Record<string, Record<string, string>> = {
  home: {
    skeleton: '.home [data-testid="skeleton"]',
    figures: '.home dl.figures dd.metric:not(:has(.ph))',
    ratings: '.home .card.ratings li:not(:has(.ph)), .home .card.ratings .none:not(:has(.ph))',
    latest: '.home .card.latest .ltext .meta:not(:has(.ph))',
    'latest board': '.home .card.latest .board-wrap',
    recent: '.home section[aria-labelledby="recent-h"] li button.row',
    'due card': '.home [data-testid="home-due"]',
  },
  games: {
    skeleton: 'main.content [data-testid="skeleton"]',
    rows: '.table ul li.row:not(.ph-row)',
  },
}
const DONE: Record<string, string[]> = { home: ['figures', 'ratings', 'recent'], games: ['rows'] }

const outDir = resolve(main, '.work', 'polish1', 'openbuild-' + label)
await build({
  configFile: resolve(here, '..', 'vite.harness.config.ts'),
  logLevel: 'warn',
  build: { outDir, emptyOutDir: true, rollupOptions: { input: resolve(here, 'real.html') } },
})
const port = Number(process.env.ZUGZWANG_HARNESS_PORT ?? 5251)
const server = await preview({ configFile: resolve(here, '..', 'vite.harness.config.ts'), logLevel: 'warn', build: { outDir }, preview: { port, strictPort: false, host: '127.0.0.1' } })
const base = server.resolvedUrls!.local[0]
const browser = await chromium.launch()

interface Open { marks: Record<string, number | null>; reqs: { method: string; sent: number; answered: number | null }[]; spawn: number | null; ready: number | null }

async function newApp(screen: string): Promise<{ page: Page; proc: () => ChildProcess | null; dir: string }> {
  const dir = mkdtempSync(join(tmpdir(), 'polish1-open-'))
  const dbCopy = join(dir, 'copy.db')
  copyFileSync(db, dbCopy)
  mkdirSync(join(dir, 'data'))
  let child: ChildProcess | null = null
  const page = await browser.newPage({ viewport: { width: 1440, height: 940 } })
  await page.exposeFunction('__realSpawn', async () => {
    child = spawn(PY, [resolve(root, 'sidecar', 'main.py')], {
      cwd: root,
      env: { ...process.env, ZUGZWANG_DB: dbCopy, ZUGZWANG_DATA_DIR: join(dir, 'data'), HOME: dir },
      stdio: ['pipe', 'pipe', 'ignore'],
    })
    child.stdout!.setEncoding('utf8')
    child.stdout!.on('data', (c: string) => void page.evaluate((x) => (window as unknown as { __realOnLine: (s: string) => void }).__realOnLine(x), c).catch(() => {}))
    child.on('exit', () => void page.evaluate(() => (window as unknown as { __realOnClose?: () => void }).__realOnClose?.()).catch(() => {}))
  })
  await page.exposeFunction('__realWrite', async (line: string) => { child?.stdin!.write(line) })
  await page.exposeFunction('__realKill', async () => { child?.kill() })
  // marks: each selector's first appearance, performance.now() (the page's clock)
  await page.addInitScript((marks: Record<string, string>) => {
    const w = window as unknown as { __marks: Record<string, number | null>; __markFrom: number; __markReset: () => void }
    w.__markFrom = 0
    w.__markReset = () => {
      w.__markFrom = performance.now()
      w.__marks = Object.fromEntries(Object.keys(marks).map((k) => [k, null]))
    }
    w.__markReset()
    w.__markFrom = 0
    const tick = () => {
      for (const [k, sel] of Object.entries(marks)) if (w.__marks[k] === null && document.querySelector(sel)) w.__marks[k] = performance.now() - w.__markFrom
      requestAnimationFrame(tick)
    }
    requestAnimationFrame(tick)
    new MutationObserver(() => {
      for (const [k, sel] of Object.entries(marks)) if (w.__marks[k] === null && document.querySelector(sel)) w.__marks[k] = performance.now() - w.__markFrom
    }).observe(document, { childList: true, subtree: true, attributes: true })
  }, MARKS[screen])
  await page.goto(base + 'real.html?screen=' + screen)
  return { page, proc: () => child, dir }
}

async function settle(page: Page, screen: string): Promise<Open> {
  const need = DONE[screen]
  const t0 = Date.now()
  while (Date.now() - t0 < 120_000) {
    const m = await page.evaluate(() => (window as unknown as { __marks: Record<string, number | null> }).__marks)
    if (need.every((k) => m[k] !== null)) break
    await new Promise((r) => setTimeout(r, 50))
  }
  await new Promise((r) => setTimeout(r, 4000))  // late sections (the due card, the latest game's board)
  return page.evaluate(() => {
    const w = window as unknown as { __marks: Record<string, number | null>; __markFrom: number; __realLog: { reqs: { method: string; sent: number; answered: number | null }[]; spawn: number | null; ready: number | null } }
    const f = w.__markFrom
    return {
      marks: w.__marks,
      reqs: w.__realLog.reqs.filter((r) => r.sent >= f).map((r) => ({ method: r.method, sent: r.sent - f, answered: r.answered === null ? null : r.answered - f })),
      spawn: w.__realLog.spawn, ready: w.__realLog.ready,
    }
  })
}

const NAV: Record<string, string> = { home: 'Home', games: 'Games' }
const lines: string[] = []
const say = (s: string) => { lines.push(s); console.log(s) }
say(`POLISH-1 D open times (${label}), ${new Date().toISOString()}, database copy of ${db.split('/').pop()}; load average at start ${loadavg().map((x) => x.toFixed(2)).join(' ')}`)
say('ms from the start (cold: page navigation, the app launched on the screen; warm: the sidebar click back to it)')
const summary: Record<string, { cold: Record<string, number[]>; warm: Record<string, number[]> }> = {}
const fmt = (v: number | null | undefined) => (v === null || v === undefined ? '—' : Math.round(v).toString())
for (const screen of screens) {
  summary[screen] = { cold: {}, warm: {} }
  for (let r = 1; r <= RUNS; r++) {
    const app = await newApp(screen)
    const cold = await settle(app.page, screen)
    say(`\n${screen} cold ${r}: ${Object.entries(cold.marks).map(([k, v]) => `${k} ${fmt(v)}`).join(', ')}; sidecar spawned ${fmt(cold.spawn)}, ready ${fmt(cold.ready)}`)
    for (const q of cold.reqs) say(`    ${q.method.padEnd(24)} sent ${fmt(q.sent).padStart(6)}  answered ${fmt(q.answered).padStart(6)}  (${q.answered === null ? '—' : Math.round(q.answered - q.sent)} ms)`)
    for (const [k, v] of Object.entries(cold.marks)) if (v !== null) (summary[screen].cold[k] ??= []).push(v)
    // warm: away to Coach, wait for quiet, then back
    await app.page.locator('nav.sidebar button', { hasText: 'Coach' }).first().click()
    await new Promise((res) => setTimeout(res, 2500))
    await app.page.evaluate(() => (window as unknown as { __markReset: () => void }).__markReset())
    await app.page.locator('nav.sidebar button', { hasText: NAV[screen] }).first().click()
    const warm = await settle(app.page, screen)
    say(`${screen} warm ${r}: ${Object.entries(warm.marks).map(([k, v]) => `${k} ${fmt(v)}`).join(', ')}`)
    for (const q of warm.reqs) say(`    ${q.method.padEnd(24)} sent ${fmt(q.sent).padStart(6)}  answered ${fmt(q.answered).padStart(6)}  (${q.answered === null ? '—' : Math.round(q.answered - q.sent)} ms)`)
    for (const [k, v] of Object.entries(warm.marks)) if (v !== null) (summary[screen].warm[k] ??= []).push(v)
    app.proc()?.kill()
    await app.page.close()
    rmSync(app.dir, { recursive: true, force: true })
  }
}
const med = (a: number[]) => { const s = [...a].sort((x, y) => x - y); return s.length ? s[Math.floor(s.length / 2)] : null }
say('\nmedians of ' + RUNS + ' (ms): mark  cold  warm')
for (const [screen, s] of Object.entries(summary)) {
  for (const k of Object.keys(MARKS[screen])) say(`  ${screen.padEnd(6)} ${k.padEnd(14)} ${fmt(med(s.cold[k] ?? [])).padStart(6)} ${fmt(med(s.warm[k] ?? [])).padStart(6)}  (n ${(s.cold[k] ?? []).length}/${(s.warm[k] ?? []).length})`)
}
say(`load average at end ${loadavg().map((x) => x.toFixed(2)).join(' ')}`)
const out = resolve(root, 'review', 'scratch', 'polish1', `open_${label}.out`)
mkdirSync(dirname(out), { recursive: true })
writeFileSync(out, lines.join('\n') + '\n')
await browser.close()
await new Promise<void>((r) => server.httpServer.close(() => r()))
process.exit(0)
