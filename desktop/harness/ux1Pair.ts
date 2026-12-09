/** UX-1 C: before and after shots compared (harness/pixels.ts): node harness/ux1Pair.ts <before dir> <after dir> [--out file] */
import { readFileSync, readdirSync, existsSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { chromium } from 'playwright'
import { pixelDiff } from './pixels.ts'
const args = process.argv.slice(2)
const oi = args.indexOf('--out'); const out = oi >= 0 ? args[oi + 1] : null; if (oi >= 0) args.splice(oi, 2)
const [before, after] = args
const browser = await chromium.launch({ headless: true }); const page = await browser.newPage(); await page.setContent('<body></body>')
const lines: string[] = ['# UX-1 before / after (harness/ux1Pair.ts): share of pixels changed (any channel > 32 of 255), regions WxH@x,y (device pixels)']
for (const f of readdirSync(before).filter((x) => x.endsWith('.png')).sort()) {
  if (!existsSync(join(after, f))) { lines.push(f + ': no after shot'); continue }
  const r = await pixelDiff(page, readFileSync(join(before, f)).toString('base64'), readFileSync(join(after, f)).toString('base64'))
  lines.push(f + ': ' + r.size + ', ' + (r.share * 100).toFixed(2) + ' % changed, ' + r.nRegions + ' regions' + (r.regions.length ? ': ' + r.regions.slice(0, 6).map((b) => b.w + 'x' + b.h + '@' + b.x + ',' + b.y).join(' ') : ''))
}
await browser.close()
if (out) writeFileSync(out, lines.join('\n') + '\n')
console.log(lines.join('\n'))
