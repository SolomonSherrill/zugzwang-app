/**
 * DESIGN-1: pixel diffs of one flat folder of shots against an earlier one (the same file names), through harness/pixels.ts
 * (DESIGN.md "Owner rulings, 2026-11-21", 1: layout is reported as numbers).
 *   cd desktop && node harness/flatDiff.ts <new dir> <old dir> <out file>
 */
import { existsSync, readdirSync, readFileSync, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { chromium } from 'playwright'
import { pixelDiff } from './pixels.ts'

const [nd, od, out] = process.argv.slice(2).map((p) => resolve(p))
if (!nd || !od || !out) throw new Error('usage: node harness/flatDiff.ts <new dir> <old dir> <out file>')
const browser = await chromium.launch({ headless: true })
const page = await browser.newPage()
await page.setContent('<body></body>')
const lines = [`# each shot in ${nd} against the same name in ${od}: share of pixels changed (any channel > 32 of 255), regions WxH@x,y`]
let n = 0, same = 0
for (const f of readdirSync(nd).filter((f) => f.endsWith('.png') && !f.endsWith('.crop.png')).sort()) {
  n++
  const o = resolve(od, f)
  if (!existsSync(o)) { lines.push(`${n}  ${f}: new (no earlier shot)`); continue }
  const d = await pixelDiff(page, readFileSync(o).toString('base64'), readFileSync(resolve(nd, f)).toString('base64'))
  if (d.share === 0) same++
  lines.push(`${n}  ${f}: ${(d.share * 100).toFixed(2)} % changed, ${d.nRegions} regions${d.regions.slice(0, 3).map((r) => ` ${r.w}x${r.h}@${r.x},${r.y}`).join('')}`)
}
lines.splice(1, 0, `# ${n} shots, ${same} unchanged`)
writeFileSync(out, lines.join('\n') + '\n')
console.log(`${n} shots diffed, ${same} unchanged`)
await browser.close()
process.exit(0)
