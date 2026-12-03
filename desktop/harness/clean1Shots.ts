/**
 * CLEAN-1 B: every shot harness/shoot.ts takes (harness/shots.ts and the sizes/ shots), with the fixtures fixed, for
 * the pixel-for-pixel no-change proof (FIXPLAN CLEAN-1-RUN). Unlike shoot.ts: no mockups; the page's clock fixed at
 * one moment (Date only, timers run: Playwright's clock.setFixedTime), reduced motion and screenshots with animations
 * stopped, so two runs of one tree give the same pixels; a manifest of each PNG's hash. A shot is taken again until
 * two captures in a row are the same bytes (up to 25 captures, 200 ms apart): a JS-driven bar or spinner still moving
 * would otherwise be caught at a different moment each run. A shot that never settles is marked `unstable`. Each shot
 * also records what the screen asked the sidecar (the harness's request log: every method and its params as canonical
 * JSON, sorted): their count and hash, so a change in what is sent shows even where the pixels match (CLEAN-1 E).
 *
 *   cd desktop && CLEAN1_OUT=<dir> node harness/clean1Shots.ts [filter[,filter...]]
 *   cd desktop && CLEAN1_OUT=<dir> ZUGZWANG_HARNESS_BROWSER=webkit node harness/clean1Shots.ts
 *
 * Writes <dir>/<browser>/<shot dir>/<name>.png and <dir>/<browser>/manifest.json. Compared by harness/clean1Diff.ts.
 * Headless; the Vite server listens on localhost only (ZUGZWANG_HARNESS_PORT, default 5291).
 */
import { createHash } from 'node:crypto'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import type { Page } from 'playwright'
import { harnessBrowser, harnessBrowserName } from './browser.ts'
import { SHOTS } from './shots.ts'
import { sizesShots } from './sizesShots.ts'

const here = dirname(fileURLToPath(import.meta.url))
const outRoot = resolve(process.env.CLEAN1_OUT ?? '/nonexistent', harnessBrowserName)
if (!process.env.CLEAN1_OUT) throw new Error('set CLEAN1_OUT')
const filters = (process.argv[2] ?? '').split(',').filter(Boolean)
const FIXED = new Date('2026-12-02T12:00:00')
const port = Number(process.env.ZUGZWANG_HARNESS_PORT ?? 5291)
const server = await createServer({
  configFile: resolve(here, '..', 'vite.harness.config.ts'),
  server: { port, host: '127.0.0.1' },
  logLevel: 'silent',
})
await server.listen()
const base = `http://127.0.0.1:${port}`
// Chromium's raster and text flags for byte-identical runs: without them about 7 shots differ by 15-84 scattered pixels
// between two runs of one tree (GPU raster, LCD text); with them three runs of those shots were identical (CLEAN-1 B)
const CHROMIUM_ARGS = [
  '--disable-gpu',
  '--disable-gpu-rasterization',
  '--disable-partial-raster',
  '--disable-lcd-text',
  '--font-render-hinting=none',
  '--force-color-profile=srgb',
  '--disable-threaded-animation',
  '--disable-threaded-scrolling',
  '--disable-checker-imaging',
  '--disable-image-animation-resync',
]
const browser = await harnessBrowser.launch({
  headless: true,
  ...(harnessBrowserName === 'chromium' ? { args: CHROMIUM_ARGS } : {}),
})

async function settle(page: Page, quietMs = 600, maxMs = 8000): Promise<void> {
  const start = Date.now()
  let last = -1
  let since = Date.now()
  while (Date.now() - start < maxMs) {
    const n = await page.evaluate(
      () => (window as unknown as { __harness?: { requestLog: unknown[] } }).__harness?.requestLog.length ?? 0,
    )
    if (n !== last) {
      last = n
      since = Date.now()
    } else if (Date.now() - since >= quietMs) break
    await page.waitForTimeout(100)
  }
  await page.evaluate(() => document.fonts.ready)
}

// Request fields that are real elapsed time (the fixed Date does not stop performance.now): the clock a move is sent
// with and a puzzle's solving time. Left out of the request hash, as tools/clean1/normalize.py leaves "now" out of replies.
const VOLATILE = new Set(['clock_ms', 'solve_time_s'])
const manifest: Record<
  string,
  {
    sha256: string | null
    errors: string[]
    missing: string[]
    failed?: string
    captures?: number
    unstable?: boolean
    requests?: number
    requestsSha?: string
  }
> = {}
const ALL = [...SHOTS, ...sizesShots(SHOTS)]
try {
  for (const shot of ALL) {
    const id = `${shot.dir}/${shot.name}`
    if (filters.length && !filters.some((f) => id.includes(f))) continue
    const size = shot.size ?? { width: 1440, height: 940 }
    const ctx = await browser.newContext({ viewport: size, deviceScaleFactor: 1, reducedMotion: 'reduce' })
    const errors: string[] = []
    try {
      await ctx.clock.setFixedTime(FIXED)
      if (shot.storage) {
        await ctx.addInitScript((entries: [string, string][]) => {
          for (const [k, v] of entries) localStorage.setItem(k, v)
        }, Object.entries(shot.storage))
      }
      const page = await ctx.newPage()
      page.on('pageerror', (e) => errors.push(e.message.split('\n')[0]))
      if (shot.before) await shot.before(page)
      await page.goto(base + shot.url)
      await settle(page)
      if (shot.act) {
        await shot.act(page)
        await settle(page, 400)
      }
      await page.waitForTimeout(shot.waitMs ?? 300)
      const png = resolve(outRoot, shot.dir, `${shot.name}.png`)
      mkdirSync(dirname(png), { recursive: true })
      const opts = { fullPage: !!shot.fullPage, animations: 'disabled' as const, caret: 'hide' as const }
      let prev = await page.screenshot(opts)
      let captures = 1
      let stable = false
      while (captures < 25) {
        await page.waitForTimeout(200)
        const next = await page.screenshot(opts)
        captures++
        if (next.equals(prev)) {
          stable = true
          break
        }
        prev = next
      }
      writeFileSync(png, prev)
      const log = await page.evaluate(
        () =>
          (window as unknown as { __harness?: { requestLog: { method: string; params: unknown }[] } }).__harness?.requestLog.map(
            (r) => [r.method, r.params] as [string, unknown],
          ) ?? [],
      )
      const canon = (v: unknown): string =>
        Array.isArray(v)
          ? `[${v.map(canon).join(',')}]`
          : v && typeof v === 'object'
            ? `{${Object.keys(v as object)
                .sort()
                .map((k) => JSON.stringify(k) + ':' + (VOLATILE.has(k) ? '"<volatile>"' : canon((v as Record<string, unknown>)[k])))
                .join(',')}}`
            : JSON.stringify(v ?? null)
      const reqLines = log.map(([m, p]) => m + ' ' + canon(p)).sort()
      mkdirSync(dirname(resolve(outRoot, shot.dir, shot.name)), { recursive: true })
      writeFileSync(resolve(outRoot, shot.dir, `${shot.name}.requests.txt`), reqLines.join('\n') + '\n')
      const missing = await page.evaluate(
        () =>
          (window as unknown as { __harness?: { requestLog: { method: string; missing: boolean }[] } }).__harness?.requestLog
            .filter((r) => r.missing)
            .map((r) => r.method) ?? [],
      )
      manifest[id] = {
        sha256: createHash('sha256').update(readFileSync(png)).digest('hex'),
        errors: [...new Set(errors)],
        missing: [...new Set(missing)],
        captures,
        requests: reqLines.length,
        requestsSha: createHash('sha256').update(reqLines.join('\n')).digest('hex'),
        ...(stable ? {} : { unstable: true }),
      }
    } catch (e) {
      manifest[id] = { sha256: null, errors, missing: [], failed: String((e as Error).message ?? e).split('\n')[0] }
    } finally {
      await ctx.close()
    }
  }
} finally {
  await browser.close()
  await server.close()
}
mkdirSync(outRoot, { recursive: true })
writeFileSync(resolve(outRoot, 'manifest.json'), JSON.stringify(manifest, null, 1) + '\n')
const failed = Object.entries(manifest).filter(([, v]) => v.failed)
console.log(`${harnessBrowserName}: ${Object.keys(manifest).length} shots, ${failed.length} failed${failed.length ? ': ' + failed.map(([k, v]) => k + ' (' + v.failed + ')').join('; ') : ''} -> ${outRoot}`)
