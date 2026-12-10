import { chromium, webkit } from 'playwright'
const url = 'file://' + process.argv[2]
for (const bt of [chromium, webkit]) {
  const b = await bt.launch({ headless: true }); const ctx = await b.newContext({ viewport: { width: 1280, height: 900 } }); const p = await ctx.newPage()
  const errs = []; p.on('console', (m) => { if (m.type() === 'error') errs.push(m.text()) }); p.on('pageerror', (e) => errs.push(String(e)))
  await p.goto(url); await p.waitForTimeout(500)
  await p.evaluate(() => Promise.all([...document.images].map((i) => { i.loading = 'eager'; return i.complete ? 1 : new Promise((r) => { i.onload = i.onerror = r }) })))
  const imgs = await p.evaluate(() => [...document.images].map((i) => [i.getAttribute('src'), i.naturalWidth]))
  const broken = imgs.filter(([, w]) => !w)
  await p.locator('section.item[data-id="F1"] input[value="yes"]').check(); await p.locator('textarea[data-note="F1"]').fill('a note')
  await p.locator('section.item[data-id="settings24"] input[value="no"]').check()
  await p.reload(); await p.waitForTimeout(300)
  const kept = await p.evaluate(() => [document.querySelector('section.item[data-id="F1"] input[value="yes"]').checked, document.querySelector('textarea[data-note="F1"]').value, document.querySelector('section.item[data-id="settings24"] input[value="no"]').checked, document.getElementById('count').textContent])
  await p.evaluate(() => { window.__c = ''; navigator.clipboard.writeText = async (t) => { window.__c = t } })
  await p.click('#copy'); await p.waitForTimeout(200)
  const copied = await p.evaluate(() => window.__c)
  console.log(bt.name(), JSON.stringify({ images: imgs.length, broken: broken.length, brokenList: broken.slice(0, 3), kept, copied, errs }))
  await b.close()
}
