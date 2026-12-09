/**
 * LEVEL-1 D2 (FIXPLAN LV1-WINBOOK): Settings' "Download and use" while games are being analysed, as his Windows install would be
 * after its first sync (thousands of games queued). The real App over the REAL sidecar (harness/real.html): sidecar/main.py on a
 * COPY of a backup (never the live database), Stockfish 18 analysing a few of its games (queued by analyze_game written to the
 * sidecar as the app would), his book records over books downloaded fresh ($LV1_BOOKS); headless Chromium (WebView2's engine) at
 * the app window's 1440 x 900, never a window. Settings is scrolled as a user scrolls: until the Standard row's button is just in
 * view at the bottom; then the click. Records the book_use request and its answer, what the page shows and WHERE: each new line in
 * the books section and whether it is inside the viewport.
 *
 *   cd desktop && LV1_BOOKS=<folder> [D2_IDLE=1] node harness/d2Click.ts <copy.db> [out file]
 */
import { spawn, type ChildProcess } from 'node:child_process'
import { copyFileSync, mkdtempSync, mkdirSync, readdirSync, symlinkSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { resolve, dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { build, preview } from 'vite'
import { chromium } from 'playwright'

const here = dirname(fileURLToPath(import.meta.url))
const root = resolve(here, '..', '..')
const main = root.includes('/.work/') ? root.slice(0, root.indexOf('/.work/')) : root
const [db, outFile] = process.argv.slice(2)
if (!db) throw new Error('usage: node harness/d2Click.ts <copy.db> [out file]')
if (resolve(db) === resolve(process.env.HOME ?? '', '.zugzwang', 'zugzwang.db')) throw new Error('refusing the live database')
const books = process.env.LV1_BOOKS ?? ''
if (!books || books.includes('/.zugzwang')) throw new Error('LV1_BOOKS: freshly downloaded books, never his data folder')
const PY = resolve(main, '.venv', 'bin', 'python')
const built = resolve(main, '.work', 'level1', 'd2build')
await build({ configFile: resolve(here, '..', 'vite.harness.config.ts'), logLevel: 'warn',
  build: { outDir: built, emptyOutDir: true, rollupOptions: { input: resolve(here, 'real.html') } } })
const server = await preview({ configFile: resolve(here, '..', 'vite.harness.config.ts'), logLevel: 'warn', build: { outDir: built }, preview: { port: 5264, strictPort: false, host: '127.0.0.1' } })
const base = server.resolvedUrls!.local[0]
const browser = await chromium.launch()
const t0 = Date.now()
const lines: string[] = []
const say = (s: string) => { const l = `${((Date.now() - t0) / 1000).toFixed(1).padStart(6)}s ${s}`; lines.push(l); console.log(l) }

const dir = mkdtempSync(join(tmpdir(), 'lv1-d2-'))
const copy = join(dir, 'copy.db')
copyFileSync(db, copy)
mkdirSync(join(dir, 'data', 'books'), { recursive: true })
for (const f of readdirSync(books)) {
  if (f.endsWith('.bin')) symlinkSync(join(books, f), join(dir, 'data', 'books', f))
  else if (f === 'active.json' || f === 'default.json') copyFileSync(join(books, f), join(dir, 'data', 'books', f))
}
let child = null as ChildProcess | null
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } })
const replies = new Map<number, string>()
let buf = ''
await page.exposeFunction('__realSpawn', async () => {
  child = spawn(PY, [resolve(root, 'sidecar', 'main.py')], {
    cwd: root, env: { ...process.env, ZUGZWANG_DB: copy, ZUGZWANG_DATA_DIR: join(dir, 'data'), HOME: dir },
    stdio: ['pipe', 'pipe', 'ignore'],
  })
  child.stdout!.setEncoding('utf8')
  child.stdout!.on('data', (c: string) => {
    buf += c
    let i
    while ((i = buf.indexOf('\n')) >= 0) {
      const l = buf.slice(0, i)
      buf = buf.slice(i + 1)
      try {
        const m = JSON.parse(l) as { id?: number; result?: unknown; error?: unknown; event?: string; data?: unknown }
        if (m.id != null) replies.set(m.id, JSON.stringify(m.error ?? m.result).slice(0, 300))
        if (m.event && /^book_/.test(m.event)) say(`event ${m.event} ${JSON.stringify(m.data).slice(0, 160)}`)
      } catch { /* not JSON */ }
    }
    void page.evaluate((x) => (window as unknown as { __realOnLine: (s: string) => void }).__realOnLine(x), c).catch(() => {})
  })
})
const asked: { id: number; method: string; params: unknown }[] = []
await page.exposeFunction('__realWrite', async (line: string) => {
  try {
    const m = JSON.parse(line) as { id: number; method: string; params: unknown }
    asked.push(m)
    if (/^book/.test(m.method)) say(`asked ${m.method} ${JSON.stringify(m.params)} (id ${m.id})`)
  } catch { /* */ }
  child?.stdin!.write(line)
})
await page.exposeFunction('__realKill', async () => { child?.kill() })
await page.goto(base + 'real.html?screen=games')
await page.waitForTimeout(8000)
// his install after its first sync: games queued for analysis (three of the copy's games analysed again, as the app asks)
const ids = process.env.D2_IDLE ? [] : [3756, 3755, 3754]   // D2_IDLE=1: nothing analysed, the switch starts
ids.forEach((g, k) => child?.stdin!.write(JSON.stringify({ id: 900001 + k, method: 'analyze_game', params: { game_id: g } }) + '\n'))
await page.waitForTimeout(2000)
say(`analyze_game asked for ${ids.length} games: ${ids.map((_, k) => replies.get(900001 + k) ?? 'no answer yet').join(' | ')}`)
await page.getByRole('button', { name: 'Settings', exact: true }).or(page.getByRole('link', { name: 'Settings', exact: true })).first().click()
const sec = page.locator('[data-section="books"]').first()
await sec.waitFor({ timeout: 60_000 })
await page.waitForTimeout(1500)
// scroll as a user does: until the Standard row's button is just in view at the bottom of the window
const btn = page.locator('[data-section="books"] li', { hasText: 'Standard' }).locator('button').first()
await btn.evaluate((b) => b.scrollIntoView({ block: 'end' }))
await page.waitForTimeout(500)
const before = await page.evaluate(() => document.querySelector('section[aria-labelledby="s-book"] .body')?.textContent?.replace(/\s+/g, ' ').trim() ?? '')
const bb = (await btn.boundingBox())!
say(`the Standard row's button "${await btn.innerText()}" at y ${Math.round(bb.y)} to ${Math.round(bb.y + bb.height)} of 900, disabled ${await btn.isDisabled()}`)
await btn.click()
say('clicked')
await page.waitForTimeout(3000)
const id = asked.filter((a) => a.method === 'book_use').at(-1)?.id
say(`book_use answer: ${id != null ? replies.get(id) ?? 'none' : 'NOT SENT'}`)
const after = await page.evaluate(() => {
  const body = document.querySelector('section[aria-labelledby="s-book"] .body') as HTMLElement | null
  if (!body) return []
  return [...body.querySelectorAll('p, [role="status"], [role="alert"], .empty, li')].map((e) => {
    const r = (e as HTMLElement).getBoundingClientRect()
    return { text: (e as HTMLElement).innerText.replace(/\s+/g, ' ').trim().slice(0, 140), top: Math.round(r.top), bottom: Math.round(r.bottom), inView: r.bottom > 0 && r.top < innerHeight }
  })
})
const now = await page.evaluate(() => document.querySelector('section[aria-labelledby="s-book"] .body')?.textContent?.replace(/\s+/g, ' ').trim() ?? '')
say(`changed in the section: ${now === before ? 'nothing' : 'yes'}`)
for (const a of after) if (!before.includes(a.text)) say(`  new: "${a.text}" at y ${a.top} to ${a.bottom}: ${a.inView ? 'IN VIEW' : 'OUT OF VIEW (below the window)'}`)
say(`the button now: "${await btn.innerText()}", disabled ${await btn.isDisabled()}`)
if (outFile) writeFileSync(outFile, lines.join('\n') + '\n')
child?.kill()
await browser.close()
await server.close()
process.exit(0)
