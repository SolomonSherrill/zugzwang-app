/**
 * CHECK-1 C screenshots for the owner's review, with DOM checks and pixel diffs as numbers (no builder reads the images):
 * the Openings page without a trainer book, at 1440 x 940 and 1280 x 720 in Chromium and WebKit. States: downloading (the
 * first open; progress and Cancel), offer (after Cancel: "Download the Standard book", its size), failed (the error and the
 * same button). With <beforeDir>, each shot is diffed against the same state taken there (main's page: no Cancel, "Try
 * again", and for offer main's no-book state with "Open Settings").
 * DOM checks: the panel inside the viewport and the main column, nothing in it overflowing, the page not scrolling, its
 * button visible and named as the state needs, no "Open Settings" anywhere (after only).
 *   cd desktop && node harness/c1BookShots.ts <outDir> [beforeDir] [--before]
 */
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { resolve, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import { chromium, webkit, type Page } from 'playwright'
import { pixelDiff } from './pixels.ts'

const here = dirname(fileURLToPath(import.meta.url))
const args = process.argv.slice(2)
const isBefore = args.includes('--before')
const [outArg, beforeArg] = args.filter((a) => !a.startsWith('--'))
const out = resolve(outArg)
const before = beforeArg ? resolve(beforeArg) : null
mkdirSync(out, { recursive: true })
const server = await createServer({ configFile: resolve(here, '..', 'vite.harness.config.ts'), server: { port: 5331, strictPort: false, host: '127.0.0.1' }, logLevel: 'silent' })
await server.listen()
const base = `http://127.0.0.1:${(server.httpServer!.address() as { port: number }).port}`
const panel = (p: Page) => p.locator('main .empty').first()

type St = 'downloading' | 'offer' | 'failed'
const want: Record<St, string> = { downloading: 'Cancel', offer: 'Download the Standard book', failed: 'Download the Standard book' }
async function reach(page: Page, st: St) {
  if (st === 'failed') {
    await page.goto(base + '/?screen=trainer&state=trainer-book-failed')
    await panel(page).filter({ hasText: 'could not be downloaded' }).waitFor({ timeout: 10_000 })
  } else if (isBefore && st === 'offer') {
    await page.goto(base + '/?screen=trainer&state=no-book')
    await panel(page).waitFor({ timeout: 10_000 })
  } else {
    await page.goto(base + '/?screen=trainer&state=trainer-book-download')
    await panel(page).filter({ hasText: '94 MB of 151 MB' }).waitFor({ timeout: 10_000 })
    if (st === 'offer') {
      await panel(page).getByRole('button', { name: 'Cancel' }).click()
      await panel(page).getByRole('button', { name: 'Download the Standard book' }).waitFor({ timeout: 10_000 })
    }
  }
  // the pointer off the panel: a Cancel click leaves it where the new button appears (visual-check round 1: a hover fill)
  await page.mouse.move(2, 2)
  await page.waitForTimeout(500)
}

const lines: string[] = []
let failed = 0
for (const [bname, bt] of [['chromium', chromium], ['webkit', webkit]] as const) {
  const browser = await bt.launch({ headless: true })
  for (const [w, h] of [[1440, 940], [1280, 720]]) {
    for (const st of ['downloading', 'offer', 'failed'] as St[]) {
      const page = await browser.newPage({ viewport: { width: w, height: h } })
      await reach(page, st)
      const f = resolve(out, `C_openings_${st}_${bname}_${w}x${h}.png`)
      await page.screenshot({ path: f })
      const d = await page.evaluate(() => {
        const p = document.querySelector('main .empty') as HTMLElement
        const r = p.getBoundingClientRect()
        const col = p.closest('main') as HTMLElement
        const c = col.getBoundingClientRect()
        const de = document.documentElement
        const over = [...p.querySelectorAll<HTMLElement>('*')].filter((e) => e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).overflowX !== 'visible').map((e) => e.className || e.tagName)
        const buttons = [...p.querySelectorAll('button')].map((b) => (b as HTMLElement).innerText.trim())
        return {
          panel: { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) },
          insideViewport: r.left >= 0 && r.top >= 0 && r.right <= innerWidth && r.bottom <= innerHeight,
          insideColumn: r.left >= c.left - 1 && r.right <= c.right + 1,
          overflowing: over, overflowX: de.scrollWidth - de.clientWidth, overflowY: de.scrollHeight - de.clientHeight,
          buttons, openSettings: [...document.querySelectorAll('button')].some((b) => (b as HTMLElement).innerText.trim() === 'Open Settings'),
          text: p.innerText.replace(/\s+/g, ' ').trim(),
        }
      })
      const ok = d.insideViewport && d.insideColumn && d.overflowing.length === 0 && d.overflowX <= 0 && d.overflowY <= 0
        && (isBefore || (d.buttons.includes(want[st]) && !d.openSettings))
      if (!ok) failed++
      let diff = ''
      const prev = before ? resolve(before, `C_openings_${st}_${bname}_${w}x${h}.png`) : null
      if (prev && existsSync(prev)) diff = `; pixel diff against before: ${JSON.stringify(await pixelDiff(page, readFileSync(prev).toString('base64'), readFileSync(f).toString('base64')))}`
      lines.push(`${ok ? 'ok' : 'FAILED'} ${st} ${bname} ${w}x${h}: ${JSON.stringify(d)}${diff}`)
      await page.close()
    }
  }
  await browser.close()
}
await server.close()
lines.push(`${failed} FAILED`)
writeFileSync(resolve(out, 'C_checks.txt'), lines.join('\n') + '\n')
console.log(lines.join('\n'))
process.exit(0)
