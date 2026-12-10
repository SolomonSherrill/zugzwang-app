/**
 * REPORTS-1 C (STATS.md "REPORTS-1", R4-R7): the report's line and dialog in the headless REAL app: the App over the real sidecar
 * (sidecar/main.py) on a COPY of a backup (never the live database), HOME and the data folder a temp folder. A beta build's
 * sidecar sends to a catcher on 127.0.0.1 (ZUGZWANG_REPORTS_URL; the bodies it got are checked against the text shown), a dev
 * build's has no URL (Send off). At 1440 x 940 and 1280 x 720: the quiet line, the dialog for a sidecar method's error, the
 * dialog after Send, the dialog for a window error, the dev build's dialog, Flag this → Send to the developer on a real game.
 * Settings → About's switch is shot in the fixture harness (stats1AboutShots.ts's scroll), to diff against STATS-1's about shots.
 * DOM checks (clipping, overflow, alignment as px) and pixel diffs (as numbers) into reports1_checks.out. Headless; never a window.
 *
 *   cd desktop && node harness/reports1Shots.ts <copy.db>
 */
import { spawn, type ChildProcess } from 'node:child_process'
import { copyFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs'
import { createServer as httpServer } from 'node:http'
import { tmpdir } from 'node:os'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { chromium, type Browser, type Page } from 'playwright'
import { createServer, type ViteDevServer } from 'vite'
import { pixelDiff } from './pixels.ts'

const here = dirname(fileURLToPath(import.meta.url))
const root = resolve(here, '..', '..')
const main = root.includes('/.work/') ? root.slice(0, root.indexOf('/.work/')) : root
const db = process.argv[2]
if (!db) throw new Error('usage: node harness/reports1Shots.ts <copy.db>')
if (resolve(db) === resolve(process.env.HOME ?? '', '.zugzwang', 'zugzwang.db')) throw new Error('refusing the live database')
const PY = resolve(main, '.venv', 'bin', 'python')
const out = process.env.REPORTS1_OUT ?? resolve(root, 'review', 'scratch', 'reports1', 'ui')
mkdirSync(out, { recursive: true })
const lines: string[] = [`# REPORTS-1 C, ${new Date().toISOString().slice(0, 10)}: node harness/reports1Shots.ts <a copy of the newest backup>, chromium, headless`]
let fails = 0
const check = (ok: boolean, what: string) => {
  if (!ok) fails++
  lines.push(`${ok ? 'PASS' : 'FAIL'}  ${what}`)
}

// the catcher: what a beta build's Send posts (kept in memory; the bodies are checked, never written)
const got: string[] = []
const catcher = httpServer((req, res) => {
  let b = ''
  req.setEncoding('utf8')
  req.on('data', (c: string) => (b += c))
  req.on('end', () => {
    if (req.method === 'POST' && req.url === '/v1/reports') got.push(b)
    res.writeHead(200, { 'Content-Type': 'application/json' })
    res.end('{"ok": true}')
  })
})
await new Promise<void>((ok) => catcher.listen(0, '127.0.0.1', ok))
const catcherUrl = `http://127.0.0.1:${(catcher.address() as { port: number }).port}`

async function harness(beta: boolean, port: number): Promise<{ server: ViteDevServer; base: string }> {
  const server = await createServer({
    configFile: resolve(here, '..', 'vite.harness.config.ts'),
    define: { __BETA__: JSON.stringify(beta) },
    cacheDir: resolve(here, '..', '.vite-harness', beta ? 'reports1-shots-beta' : 'reports1-shots-dev'),
    server: { port, strictPort: false, host: '127.0.0.1' },
    logLevel: 'silent',
  })
  await server.listen()
  return { server, base: server.resolvedUrls!.local[0] }
}
const betaH = await harness(true, 5311)
const devH = await harness(false, 5312)
const browser: Browser = await chromium.launch({ headless: true })
const children: ChildProcess[] = []

async function realApp(base: string, url: string, size: { width: number; height: number }, sends: boolean): Promise<Page> {
  const dir = mkdtempSync(join(tmpdir(), 'reports1-shots-'))
  const dbCopy = join(dir, 'copy.db')
  copyFileSync(db, dbCopy)
  mkdirSync(join(dir, 'data'))
  let child: ChildProcess | null = null
  const page = await browser.newPage({ viewport: size, deviceScaleFactor: 1 })
  await page.exposeFunction('__realSpawn', async () => {
    const env: Record<string, string | undefined> = { ...process.env, ZUGZWANG_DB: dbCopy, ZUGZWANG_DATA_DIR: join(dir, 'data'), HOME: dir }
    delete env.ZUGZWANG_REPORTS_URL
    if (sends) env.ZUGZWANG_REPORTS_URL = catcherUrl
    child = spawn(PY, [resolve(root, 'sidecar', 'main.py')], { cwd: root, env, stdio: ['pipe', 'pipe', 'ignore'] })
    children.push(child)
    child.stdout!.setEncoding('utf8')
    child.stdout!.on('data', (c: string) => void page.evaluate((x) => (window as unknown as { __realOnLine: (s: string) => void }).__realOnLine(x), c).catch(() => {}))
    child.on('exit', () => void page.evaluate(() => (window as unknown as { __realOnClose?: () => void }).__realOnClose?.()).catch(() => {}))
  })
  await page.exposeFunction('__realWrite', async (line: string) => {
    child?.stdin!.write(line)
  })
  await page.exposeFunction('__realKill', async () => {
    child?.kill()
  })
  await page.goto(base + url)
  await page.locator('main.content').waitFor({ timeout: 60_000 })
  await page.waitForTimeout(2500)
  return page
}

/** a sidecar method that raises an exception that is not a deliberate one (a TypeError: ping takes no parameters) */
const sidecarError = (p: Page) =>
  p.evaluate(() => (window as unknown as { __realSidecar: { request: (m: string, x: unknown) => Promise<unknown> } }).__realSidecar.request('ping', { unexpected: 1 }).catch(() => {}))
const windowError = (p: Page) =>
  p.evaluate(() => {
    setTimeout(() => {
      throw new TypeError("Cannot read properties of undefined (reading 'ply')")
    })
  })

async function dialogChecks(p: Page, name: string): Promise<void> {
  const r = await p.evaluate(() => {
    const d = document.querySelector('[data-testid="report-dialog"]') as HTMLElement | null
    if (!d) return null
    const vw = document.documentElement.clientWidth
    const vh = document.documentElement.clientHeight
    const b = (s: string) => (d.querySelector(s) as HTMLElement | null)?.getBoundingClientRect() ?? null
    const db = d.getBoundingClientRect()
    const parts: [string, DOMRect | null][] = [['h2', b('h2')], ['lead', b('.lead')], ['text', b('.text')], ['foot', b('.foot')], ['buttons', b('.buttons')], ['status', b('.status')], ['link', b('.link')]]
    const clipped = parts.filter(([, x]) => x && (x.left < db.left - 0.5 || x.right > db.right + 0.5 || x.top < db.top - 0.5 || x.bottom > db.bottom + 0.5)).map(([n]) => n)
    const inView = db.left >= 0 && db.top >= 0 && db.right <= vw + 0.5 && db.bottom <= vh + 0.5
    const over = [d, d.querySelector('.foot'), d.querySelector('.lead'), d.querySelector('.buttons')]
      .filter((e): e is HTMLElement => !!e)
      .filter((e) => e.scrollWidth > e.clientWidth + 0.5 || (e !== d && e.scrollHeight > e.clientHeight + 0.5))
      .map((e) => e.className || e.tagName)
    const t = d.querySelector('.text') as HTMLElement
    const L = (x: DOMRect | null) => (x ? Math.round(x.left * 10) / 10 : null)
    const R = (x: DOMRect | null) => (x ? Math.round(x.right * 10) / 10 : null)
    return {
      box: [Math.round(db.left), Math.round(db.top), Math.round(db.width), Math.round(db.height)],
      inView,
      clipped,
      over,
      textScrolls: t.scrollHeight > t.clientHeight,
      textWide: t.scrollWidth > t.clientWidth + 0.5,
      lefts: { h2: L(b('h2')), lead: L(b('.lead')), text: L(b('.text')), foot: L(b('.foot')) },
      rights: { text: R(b('.text')), foot: R(b('.foot')), buttons: R(b('.buttons')) },
    }
  })
  if (!r) return check(false, `${name}: no dialog`)
  lines.push(`  dialog box ${r.box.join(' x ')} (left, top, width, height); the text scrolls: ${r.textScrolls}`)
  check(r.inView, `${name}: the dialog inside the viewport (clipping)`)
  check(r.clipped.length === 0, `${name}: every part inside the dialog (clipping)${r.clipped.length ? ': ' + r.clipped.join(', ') : ''}`)
  check(r.over.length === 0 && !r.textWide, `${name}: nothing wider or taller than it shows, the text wrapping (overflow)${r.over.length ? ': ' + r.over.join(', ') : ''}`)
  const ls = Object.values(r.lefts).filter((v): v is number => v !== null)
  const rs = [r.rights.text, r.rights.foot, r.rights.buttons].filter((v): v is number => v !== null)
  check(Math.max(...ls) - Math.min(...ls) <= 0.5, `${name}: the title, the sentence, the text and the foot share a left edge (alignment): ${JSON.stringify(r.lefts)} px`)
  check(Math.max(...rs) - Math.min(...rs) <= 0.5, `${name}: the text, the foot and its buttons share a right edge (alignment): ${JSON.stringify(r.rights)} px`)
}

async function lineChecks(p: Page, name: string): Promise<void> {
  const r = await p.evaluate(() => {
    const l = document.querySelector('[data-testid="report-line"]') as HTMLElement | null
    const s = document.querySelector('[data-testid="notice-stack"]') as HTMLElement | null
    const c = document.querySelector('main.content') as HTMLElement | null
    if (!l || !s || !c) return null
    const lb = l.getBoundingClientRect()
    const cb = c.getBoundingClientRect()
    return {
      box: [Math.round(lb.left), Math.round(lb.top), Math.round(lb.width), Math.round(lb.height)],
      inView: lb.left >= 0 && lb.right <= document.documentElement.clientWidth + 0.5 && lb.bottom <= document.documentElement.clientHeight + 0.5,
      inContent: lb.left >= cb.left - 0.5 && lb.right <= cb.right + 0.5,
      over: l.scrollWidth > l.clientWidth + 0.5,
      centre: Math.round(((lb.left + lb.right) / 2 - (cb.left + cb.right) / 2) * 10) / 10,
    }
  })
  if (!r) return check(false, `${name}: no line`)
  lines.push(`  line box ${r.box.join(' x ')}`)
  check(r.inView && r.inContent, `${name}: the line inside the viewport and over the content (clipping)`)
  check(!r.over, `${name}: the line no wider than it shows (overflow)`)
  check(Math.abs(r.centre) <= 1, `${name}: the line centred on the content (alignment): ${r.centre} px off`)
}

async function shot(p: Page, name: string): Promise<string> {
  const f = resolve(out, name + '.png')
  await p.screenshot({ path: f })
  lines.push(`## ${f.slice(root.length + 1)}`)
  return f
}
async function diff(a: string, b: string, what: string): Promise<void> {
  if (!existsSync(a) || !existsSync(b)) return void lines.push(`DIFF  ${what}: a file is missing`)
  const cb = await chromium.launch({ headless: true })
  const dp = await cb.newPage()
  await dp.setContent('<body></body>')
  const d = await pixelDiff(dp, readFileSync(a).toString('base64'), readFileSync(b).toString('base64'))
  lines.push(`DIFF  ${what}: ${(100 * d.share).toFixed(2)} % of pixels changed, ${d.nRegions} regions; largest ${d.regions.slice(0, 4).map((x) => `${Math.round(x.w)}x${Math.round(x.h)}@${Math.round(x.x)},${Math.round(x.y)}`).join(', ')}`)
  await cb.close()
}

// a real game with a page on a site, for Flag this: the newest one the copy holds with a platform id
const gameId = await (async () => {
  const sql = "SELECT id FROM games WHERE external_id IS NOT NULL AND source IN ('chesscom','lichess') ORDER BY id DESC LIMIT 1"
  const { execFileSync } = await import('node:child_process')
  return Number(execFileSync('sqlite3', [db, sql], { encoding: 'utf8' }).trim())
})()

try {
  for (const size of [{ width: 1440, height: 940 }, { width: 1280, height: 720 }]) {
    const sz = `${size.width}x${size.height}`
    // a beta build: the line, the dialog for a sidecar method's error, then Send
    let p = await realApp(betaH.base, 'real.html?screen=home', size, true)
    await sidecarError(p)
    await p.getByTestId('report-line').waitFor({ timeout: 15_000 })
    const lineShot = await shot(p, `line-${sz}`)
    await lineChecks(p, `line ${sz}`)
    await p.getByTestId('report-line').getByRole('button', { name: 'Send a report' }).click()
    await p.getByTestId('report-dialog').waitFor()
    await p.waitForTimeout(300)
    const betaShot = await shot(p, `dialog-sidecar-${sz}`)
    const shownSidecar = (await p.getByTestId('report-text').textContent()) ?? ''
    const parsed = JSON.parse(shownSidecar) as Record<string, unknown>
    check(parsed.where === 'sidecar ping' && parsed.error === 'TypeError', `dialog-sidecar ${sz}: where "sidecar ping", error TypeError (the real sidecar's report)`)
    check(!/\/Users\/|solomon/i.test(shownSidecar), `dialog-sidecar ${sz}: no home folder and no user name in the text`)
    await dialogChecks(p, `dialog-sidecar ${sz}`)
    const before = got.length
    await p.getByTestId('report-dialog').getByRole('button', { name: 'Send', exact: true }).click()
    await p.getByText('Sent. Thank you.').waitFor({ timeout: 15_000 })
    await shot(p, `dialog-sent-${sz}`)
    check(got.length === before + 1 && got[got.length - 1] === shownSidecar, `dialog-sent ${sz}: the catcher got exactly the text shown (${got.length - before} body)`)
    await dialogChecks(p, `dialog-sent ${sz}`)
    await p.getByTestId('report-dialog').getByRole('button', { name: 'Close' }).click()
    // a window error
    await windowError(p)
    await p.getByTestId('report-line').getByRole('button', { name: 'Send a report' }).click({ timeout: 15_000 })
    await p.getByTestId('report-dialog').waitFor()
    await p.waitForTimeout(300)
    await shot(p, `dialog-webview-${sz}`)
    const w = JSON.parse((await p.getByTestId('report-text').textContent()) ?? '{}') as Record<string, unknown>
    // 'ply' is a name in the app's code, kept (STATS.md "B as built", R3.5); a quoted word that is not is '…'
    check(w.where === 'app' && w.error === 'TypeError' && w.message === "Cannot read properties of undefined (reading 'ply')", `dialog-webview ${sz}: where "app", the quoted code name kept: ${JSON.stringify(w.message)}`)
    await dialogChecks(p, `dialog-webview ${sz}`)
    await p.close()

    // a dev build: Send off
    p = await realApp(devH.base, 'real.html?screen=home', size, false)
    await sidecarError(p)
    await p.getByTestId('report-line').getByRole('button', { name: 'Send a report' }).click({ timeout: 15_000 })
    await p.getByTestId('report-dialog').waitFor()
    await p.waitForTimeout(300)
    const devShot = await shot(p, `dialog-dev-${sz}`)
    check(await p.getByTestId('report-dialog').getByRole('button', { name: 'Send', exact: true }).isDisabled(), `dialog-dev ${sz}: Send is off`)
    check((await p.getByTestId('report-status').textContent()) === 'A development build never sends reports.', `dialog-dev ${sz}: "A development build never sends reports."`)
    await dialogChecks(p, `dialog-dev ${sz}`)
    await diff(devShot, betaShot, `dialog-dev-${sz} against dialog-sidecar-${sz} (the status line and Send; the frames' line numbers too)`)
    await p.close()

    // Flag this → Send to the developer, on a real game (the link not ticked: no game's address in a committed picture)
    p = await realApp(betaH.base, `real.html?screen=review&game=${gameId}&ply=20`, size, true)
    await p.getByRole('tab', { name: 'Moves' }).click({ timeout: 30_000 })
    await p.locator('.why .btn-flag').first().click({ timeout: 30_000 })
    await p.locator('.why .flag input').fill('The label looks wrong here')
    await p.getByTestId('flag-send').click()
    await p.getByTestId('report-dialog').waitFor({ timeout: 15_000 })
    await p.waitForTimeout(300)
    await shot(p, `dialog-flag-${sz}`)
    const f = JSON.parse((await p.getByTestId('report-text').textContent()) ?? '{}') as Record<string, unknown>
    check(f.report === 'flag' && f.link === undefined && f.move === undefined, `dialog-flag ${sz}: a flag, no link and no move while unticked`)
    const cb = p.getByRole('checkbox', { name: /Include the game's link/ })
    check((await cb.count()) === 1 && !(await cb.isChecked()), `dialog-flag ${sz}: "Include the game's link" drawn, off`)
    await dialogChecks(p, `dialog-flag ${sz}`)
    await cb.check()
    await p.waitForTimeout(600)
    const f2 = JSON.parse((await p.getByTestId('report-text').textContent()) ?? '{}') as Record<string, unknown>
    check(typeof f2.link === 'string' && typeof f2.move === 'string', `dialog-flag ${sz}: ticked, the text holds link and move (not shot)`)
    await p.close()
    void lineShot
  }

  // Settings → About's switch, in the fixture harness at stats1AboutShots.ts's scroll, against STATS-1's shots
  for (const size of [{ width: 1440, height: 940 }, { width: 1280, height: 720 }]) {
    const sz = `${size.width}x${size.height}`
    const p = await browser.newPage({ viewport: size, deviceScaleFactor: 1 })
    await p.goto(betaH.base + '?screen=settings')
    await p.locator('[data-section="about"]:not([data-testid])').waitFor({ state: 'attached', timeout: 30_000 })
    await p.waitForTimeout(400)
    await p.evaluate(() => document.getElementById('s-about')!.scrollIntoView({ block: 'start' }))
    await p.waitForTimeout(200)
    const f = await shot(p, `about-${sz}`)
    const r = await p.evaluate(() => {
      const a = document.querySelector('[data-part=count]')!.getBoundingClientRect()
      const b = document.querySelector('[data-part=reports]')!.getBoundingClientRect()
      const sw = document.querySelector('[data-part=reports] .sw') as HTMLElement
      return { dl: b.left - a.left, dr: b.right - a.right, over: sw.scrollWidth > sw.clientWidth + 0.5, inView: b.bottom <= document.documentElement.clientHeight + 0.5 }
    })
    check(Math.abs(r.dl) <= 0.5 && Math.abs(r.dr) <= 0.5, `about ${sz}: the reports row's edges on the count row's (alignment): left ${r.dl} px, right ${r.dr} px`)
    check(!r.over, `about ${sz}: the switch no wider than it shows (overflow)`)
    lines.push(`  the row inside the viewport at this scroll: ${r.inView}`)
    await diff(f, resolve(root, 'review', 'scratch', 'stats1', 'ui', `about-${sz}.png`), `about-${sz} against review/scratch/stats1/ui/about-${sz}.png (STATS-1's, before this change)`)
    await p.close()
  }
} finally {
  for (const c of children) c.kill()
  await browser.close()
  await betaH.server.close()
  await devH.server.close()
  catcher.close()
}
lines.push(`${fails === 0 ? 'ALL PASS' : `${fails} FAIL`}`)
writeFileSync(resolve(out, 'reports1_checks.out'), lines.join('\n') + '\n')
console.log(lines.join('\n'))
