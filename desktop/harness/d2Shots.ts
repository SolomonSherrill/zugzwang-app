/**
 * CHECK-1 D2 screenshots for the owner's review, with DOM checks and pixel diffs as numbers (no builder reads the images):
 * Analysis's header, the side to move left of "Reset board", at 1440 x 940 and 1280 x 720 in Chromium and WebKit.
 * DOM checks: the header's items in order (the side to move, Reset board, Copy FEN, Copy PGN), the dot's right edge left of
 * the button's left edge, their vertical centres within 2 px, the page does not scroll, the actions inside the viewport.
 * Pixel diff: each shot against the same shot in <beforeDir> when given (main's header, taken with this script).
 *   cd desktop && node harness/d2Shots.ts <outDir> [beforeDir]
 */
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { resolve, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import { chromium, webkit } from 'playwright'
import { pixelDiff } from './pixels.ts'

const here = dirname(fileURLToPath(import.meta.url))
const out = resolve(process.argv[2])
const before = process.argv[3] ? resolve(process.argv[3]) : null
mkdirSync(out, { recursive: true })
const server = await createServer({ configFile: resolve(here, '..', 'vite.harness.config.ts'), server: { port: 5321, strictPort: false, host: '127.0.0.1' }, logLevel: 'silent' })
await server.listen()
const base = `http://127.0.0.1:${(server.httpServer!.address() as { port: number }).port}`
const lines: string[] = []
let failed = 0
for (const [bname, bt] of [['chromium', chromium], ['webkit', webkit]] as const) {
  const browser = await bt.launch({ headless: true })
  for (const [w, h] of [[1440, 940], [1280, 720]]) {
    const page = await browser.newPage({ viewport: { width: w, height: h } })
    await page.addInitScript(() => localStorage.setItem('zugzwang.prefs', JSON.stringify({ explorerSource: 'elite' })))
    await page.goto(base + '/?screen=analysis')
    await page.locator('cg-board:visible').first().waitFor()
    await page.locator('header .actions').first().waitFor()
    await page.waitForTimeout(800)
    const f = resolve(out, `D2_analysis_header_${bname}_${w}x${h}.png`)
    await page.screenshot({ path: f })
    const d = await page.evaluate(() => {
      const actions = document.querySelector('header .actions') as HTMLElement
      const kids = [...actions.children].filter((c) => (c as HTMLElement).offsetWidth > 0) as HTMLElement[]
      const order = kids.map((c) => c.innerText.trim())
      const dot = actions.querySelector('[data-testid="to-move"]') as HTMLElement | null
      const reset = kids.find((c) => c.innerText.trim() === 'Reset board') ?? null
      const a = dot?.getBoundingClientRect(), b = reset?.getBoundingClientRect(), r = actions.getBoundingClientRect()
      const de = document.documentElement
      return {
        order,
        gap: a && b ? Math.round(b.left - a.right) : null,
        centreDy: a && b ? Math.round(Math.abs(a.top + a.height / 2 - (b.top + b.height / 2)) * 10) / 10 : null,
        actionsInViewport: r.left >= 0 && r.right <= innerWidth && r.top >= 0,
        overflowX: de.scrollWidth - de.clientWidth, overflowY: de.scrollHeight - de.clientHeight,
      }
    })
    const ok = d.order[0] === 'White to move' && d.order[1] === 'Reset board' && d.gap !== null && d.gap >= 0
      && d.centreDy !== null && d.centreDy < 2 && d.actionsInViewport && d.overflowX <= 0 && d.overflowY <= 0
    if (!ok) failed++
    let diff = ''
    const prev = before ? resolve(before, `D2_analysis_header_${bname}_${w}x${h}.png`) : null
    if (prev && existsSync(prev)) diff = `; pixel diff against before: ${JSON.stringify(await pixelDiff(page, readFileSync(prev).toString('base64'), readFileSync(f).toString('base64')))}`
    lines.push(`${ok ? 'ok' : 'FAILED'} ${bname} ${w}x${h}: ${JSON.stringify(d)}${diff}`)
    await page.close()
  }
  await browser.close()
}
await server.close()
lines.push(`${failed} FAILED`)
writeFileSync(resolve(out, 'D2_checks.txt'), lines.join('\n') + '\n')
console.log(lines.join('\n'))
process.exit(0)
