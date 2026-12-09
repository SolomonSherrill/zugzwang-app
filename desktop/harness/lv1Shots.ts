/**
 * LEVEL-1 C: the screenshots beside the boards (LV1Easy, LV2SlowDown), with the real App over the REAL sidecar
 * (harness/real.html): sidecar/main.py on a COPY of his data whose Maia rows the app's own fill wrote (tools/level1/app_fill.py),
 * the Maia model downloaded fresh into $ZUGZWANG_DATA_DIR, no engine search asked for; headless Chromium (or WebKit with
 * ZUGZWANG_HARNESS_BROWSER=webkit) at 1440 x 940, never a window. For each case: Review on the game at the move, the Moves tab's
 * card, its DOM checks (the level lines inside the card, nothing clipped or overflowing, the bar's fill as the share), and a
 * screenshot; then the Report tab with the moment open. A second sidecar without the model gives the report's offer.
 *
 *   cd desktop && ZUGZWANG_DATA_DIR=<folder with maia/> node harness/lv1Shots.ts <copy.db> <game id> <out dir> [nomodel data dir]
 */
import { spawn, type ChildProcess } from 'node:child_process'
import { copyFileSync, mkdtempSync, mkdirSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { resolve, dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { build, preview } from 'vite'
import type { Page } from 'playwright'
import { harnessBrowser } from './browser.ts'

const here = dirname(fileURLToPath(import.meta.url))
const root = resolve(here, '..', '..')
const main = root.includes('/.work/') ? root.slice(0, root.indexOf('/.work/')) : root
const [db, gameArg, outDir, nomodel] = process.argv.slice(2)
if (!db || !gameArg || !outDir) throw new Error('usage: node harness/lv1Shots.ts <copy.db> <game id> <out dir> [nomodel data dir]')
if (resolve(db) === resolve(process.env.HOME ?? '', '.zugzwang', 'zugzwang.db')) throw new Error('refusing the live database')
const dataDir = process.env.ZUGZWANG_DATA_DIR
if (!dataDir || dataDir.includes('/.zugzwang')) throw new Error('ZUGZWANG_DATA_DIR: a temp folder with the model, never his')
const PY = resolve(main, '.venv', 'bin', 'python')
const engine = (process.env.ZUGZWANG_HARNESS_BROWSER ?? 'chromium') as string
mkdirSync(outDir, { recursive: true })

const built = resolve(main, '.work', 'level1', 'shotsbuild')
await build({ configFile: resolve(here, '..', 'vite.harness.config.ts'), logLevel: 'warn',
  build: { outDir: built, emptyOutDir: true, rollupOptions: { input: resolve(here, 'real.html') } } })
const server = await preview({ configFile: resolve(here, '..', 'vite.harness.config.ts'), logLevel: 'warn', build: { outDir: built }, preview: { port: 5263, strictPort: false, host: '127.0.0.1' } })
const base = server.resolvedUrls!.local[0]
const browser = await harnessBrowser.launch()
const out: string[] = []
const say = (s: string) => { out.push(s); console.log(s) }

async function open(data: string, url: string): Promise<{ page: Page; stop: () => void }> {
  const dir = mkdtempSync(join(tmpdir(), 'lv1-shots-'))
  const copy = join(dir, 'copy.db')
  copyFileSync(db, copy)
  let child = null as ChildProcess | null
  const page = await browser.newPage({ viewport: { width: 1440, height: 940 } })
  await page.exposeFunction('__realSpawn', async () => {
    child = spawn(PY, [resolve(root, 'sidecar', 'main.py')], {
      cwd: root, env: { ...process.env, ZUGZWANG_DB: copy, ZUGZWANG_DATA_DIR: data, HOME: dir, ZUGZWANG_STOCKFISH: '/nonexistent' },
      stdio: ['pipe', 'pipe', 'ignore'],
    })
    child.stdout!.setEncoding('utf8')
    child.stdout!.on('data', (c: string) => {
      void page.evaluate((x) => (window as unknown as { __realOnLine: (s: string) => void }).__realOnLine(x), c).catch(() => {})
    })
  })
  await page.exposeFunction('__realWrite', async (line: string) => { child?.stdin!.write(line) })
  await page.exposeFunction('__realKill', async () => { child?.kill() })
  await page.goto(base + url)
  return { page, stop: () => child?.kill() }
}

/** DOM checks inside a box: children outside it (clipping), scroll overflow where nothing should scroll */
async function checks(page: Page, sel: string) {
  return page.evaluate((s) => {
    const box = document.querySelector(s) as HTMLElement | null
    if (!box) return { found: false }
    const r = box.getBoundingClientRect()
    const outside: string[] = []
    for (const el of box.querySelectorAll('*')) {
      const b = (el as HTMLElement).getBoundingClientRect()
      if (b.width === 0 && b.height === 0) continue
      if (b.left < r.left - 0.5 || b.right > r.right + 0.5 || b.top < r.top - 0.5 || (b.bottom > r.bottom + 0.5 && box.scrollHeight <= box.clientHeight))
        outside.push(`${el.tagName.toLowerCase()}.${(el as HTMLElement).className} ${Math.round(b.left)},${Math.round(b.top)},${Math.round(b.right)},${Math.round(b.bottom)}`)
    }
    const lv = box.querySelector('[data-testid="level-lines"]') as HTMLElement | null
    const fill = lv?.querySelector('.fill') as HTMLElement | null
    const bar = lv?.querySelector('.bar') as HTMLElement | null
    const lines = lv ? [...lv.querySelectorAll('p')].map((p) => (p as HTMLElement).innerText) : []
    const xOverflow = [...box.querySelectorAll('*')].filter((e) => (e as HTMLElement).scrollWidth > (e as HTMLElement).clientWidth + 1 && getComputedStyle(e).overflowX !== 'visible').length
    return {
      found: true, box: [Math.round(r.left), Math.round(r.top), Math.round(r.right), Math.round(r.bottom)],
      scroll: box.scrollHeight > box.clientHeight ? `${box.scrollHeight} > ${box.clientHeight}` : 'none',
      outside, xOverflow, lines, fill: fill && bar ? Math.round((fill.getBoundingClientRect().width / bar.getBoundingClientRect().width) * 100) : null,
      lvLeft: lv ? Math.round(lv.getBoundingClientRect().left) : null,
      sayLeft: Math.round(((box.querySelector('[data-testid="card-sentence"]') as HTMLElement | null)?.getBoundingClientRect().left) ?? -1),
    }
  }, sel)
}

const cases: [string, number][] = [['LV1Easy', 75], ['LV2SlowDown', 71]]
for (const [key, ply] of cases) {
  const { page, stop } = await open(dataDir, `real.html?screen=review&game=${gameArg}&ply=${ply}`)
  await page.locator('cg-board:visible').first().waitFor({ timeout: 120_000 }).catch(async (e) => {
    console.log('no board:', await page.evaluate(() => JSON.stringify({ n: document.querySelectorAll('cg-board').length, boxes: [...document.querySelectorAll('cg-board, .cg-wrap, [data-testid="move-card"]')].map((e) => [e.tagName, e.className, JSON.stringify(e.getBoundingClientRect())]), url: location.href, text: document.body.innerText.slice(0, 1500) })))
    throw e
  })
  await page.getByRole('tab', { name: 'Moves' }).click()
  await page.locator('[data-testid="level-lines"]').first().waitFor({ timeout: 30_000 }).catch(() => {})
  await page.waitForTimeout(800)
  const head = await page.locator('[data-testid="move-card"] .top').first().innerText().catch(() => '')
  const c = await checks(page, '[data-testid="move-card"]')
  const file = join(outDir, `${key}-${engine}.png`)
  await page.screenshot({ path: file })
  say(`${key} (ply ${ply}, ${engine}): card "${head.replace(/\s+/g, ' ')}"; ${JSON.stringify(c)}; ${file}`)
  if (key === 'LV2SlowDown' && engine === 'chromium') {
    await page.getByRole('tab', { name: 'Report' }).click()
    await page.locator('section[aria-label="Key moments"]').first().waitFor({ timeout: 30_000 }).catch(() => {})
    await page.waitForTimeout(500)
    say('  key moments: ' + JSON.stringify(await page.locator('section[aria-label="Key moments"] li button.km').allInnerTexts()))
    const row = page.locator('section[aria-label="Key moments"] li', { hasText: 'Ke6' }).first()
    if (await row.count()) {
      await row.locator('button.km').click()
      await page.waitForTimeout(600)
      await row.scrollIntoViewIfNeeded()
    }
    const r = await checks(page, 'section[aria-label="Key moments"] li.open')
    const rf = join(outDir, `LV2Report-${engine}.png`)
    await page.screenshot({ path: rf })
    say(`LV2Report (${engine}): ${JSON.stringify(r)}; ${rf}`)
  }
  stop()
  await page.close()
}
if (nomodel && engine === 'chromium') {
  const { page: p2, stop: s2 } = await open(nomodel, `real.html?screen=review&game=${gameArg}&ply=75`)
  await p2.locator('cg-board:visible').first().waitFor({ timeout: 60_000 })
  await p2.getByRole('tab', { name: 'Report' }).click()
  await p2.locator('[data-testid="level-offer"]').first().waitFor({ timeout: 20_000 }).catch(() => {})
  const offer = await p2.locator('[data-testid="level-offer"]').first().innerText().catch(() => '(none)')
  const card = await (async () => {
    await p2.getByRole('tab', { name: 'Moves' }).click()
    await p2.waitForTimeout(800)
    return p2.locator('[data-testid="level-lines"]').count()
  })()
  await p2.getByRole('tab', { name: 'Report' }).click()
  await p2.waitForTimeout(500)
  const of = join(outDir, `LV-offer-${engine}.png`)
  await p2.screenshot({ path: of })
  say(`without the model: offer "${offer.replace(/\s+/g, ' ')}"; level lines on the card ${card}; ${of}`)
  s2()
}
writeFileSync(join(outDir, `shots-${engine}.out`), out.join('\n') + '\n')
await browser.close()
await server.close()
process.exit(0)
