import { chromium } from 'playwright'
const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1280, height: 900 } })
await p.goto('file://' + process.argv[2]); await p.waitForTimeout(800)
await p.locator('section.item[data-id="F1"]').screenshot({ path: process.argv[3] + '/f1.png' })
await p.locator('section.item[data-id="settings24"]').screenshot({ path: process.argv[3] + '/s24.png' })
await b.close()