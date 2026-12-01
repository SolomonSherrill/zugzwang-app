/** EXPLAIN-4 D: the Round 8 threat mockup (.work/design/mockups/round8-9/R8IgnoredThreat.html, the arrows' style the card
 *  draws) rendered to a PNG at the screenshots' size, the visual check's reference.
 *    cd desktop && node harness/e4MockupShot.ts <mockup.html> <out.png> [width] [height] */
import { chromium } from 'playwright'
const b = await chromium.launch({ headless: true })
const p = await b.newPage({ viewport: { width: Number(process.argv[4] ?? 760), height: Number(process.argv[5] ?? 464) } })
await p.goto('file://' + process.argv[2])
await p.waitForTimeout(500)
await p.screenshot({ path: process.argv[3] })
await b.close()
