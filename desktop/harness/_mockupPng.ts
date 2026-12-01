
import { chromium } from 'playwright'
const b = await chromium.launch({ headless: true })
const p = await b.newPage({ viewport: { width: 420, height: 400 } })
await p.goto('file://' + process.argv[2])
await p.locator('.card').screenshot({ path: process.argv[3] })
await b.close()
