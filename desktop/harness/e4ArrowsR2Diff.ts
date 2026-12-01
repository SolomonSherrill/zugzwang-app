/** EXPLAIN-4 D: the converging cases before (round 1, *-r1.png) and after the short tips, pixel diff as numbers.
 *    cd desktop && node harness/e4ArrowsR2Diff.ts <ui dir> */
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { chromium } from 'playwright'
import { pixelDiff } from './pixels.ts'
const dir = process.argv[2]
const b = await chromium.launch({ headless: true })
const p = await b.newPage()
await p.setContent('<body></body>')
for (const br of ['chromium', 'webkit']) for (const c of ['M4', 'S1', 'S2']) {
  const d = await pixelDiff(p, readFileSync(resolve(dir, `${br}-${c}-r1.png`)).toString('base64'), readFileSync(resolve(dir, `${br}-${c}.png`)).toString('base64'))
  console.log(`${br} ${c} pixel diff round 1 vs short tips: ${JSON.stringify(d)}`)
}
await b.close()
