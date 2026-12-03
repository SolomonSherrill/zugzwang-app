/**
 * FIX-1: pixel diffs of the run's shots against the previous shots of the same screen (harness/pixels.ts), as numbers.
 *
 *   cd desktop && node harness/fix1Diff.ts <new.png> <old.png> [<new.png> <old.png> ...]
 */
import { readFileSync } from 'node:fs'
import { chromium } from 'playwright'
import { pixelDiff } from './pixels.ts'

const args = process.argv.slice(2)
const browser = await chromium.launch()
const page = await browser.newPage()
for (let i = 0; i + 1 < args.length; i += 2) {
  const r = await pixelDiff(page, readFileSync(args[i]).toString('base64'), readFileSync(args[i + 1]).toString('base64'))
  console.log(args[i].split('/').slice(-2).join('/'), 'vs', args[i + 1].split('/').slice(-3).join('/'), JSON.stringify(r))
}
await browser.close()
