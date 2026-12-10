/** UX-2 B review (19, and the contrast figures of 14 and 15): the constructed long key-moment label measured in the fixture harness, with the track as built
 * (minmax(100px, max-content)) and with the old fixed 100 px put back by a style override: the label's text box against its
 * column and the swing words. Numbers for review/scratch/ux2/fixes-review.md.   cd desktop && node harness/ux2ReviewMeasure.ts [port] */
import { resolve, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import { harnessBrowser } from './browser.ts'
const desktop = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const port = Number(process.argv[2] ?? 5395)
const server = await createServer({ configFile: resolve(desktop, 'vite.harness.config.ts'), server: { port, strictPort: true, host: '127.0.0.1' }, logLevel: 'silent' })
await server.listen()
const browser = await harnessBrowser.launch({ headless: true })
for (const [name, css] of [['built', ''], ['old 100 px', '.km { grid-template-columns: 12px 16px 100px minmax(0, 1fr) auto 36px !important; }']] as const) {
  for (const w of [1440, 1280]) {
    const page = await browser.newPage({ viewport: { width: w, height: 900 } })
    await page.goto('http://127.0.0.1:' + port + '/?screen=review&game=main&state=long-label')
    const row = page.locator('section.moments .km').first()
    await row.waitFor({ timeout: 20000 })
    if (css) await page.addStyleTag({ content: css })
    await page.waitForTimeout(300)
    const m = await row.evaluate((km) => {
      const mv = km.querySelector('.mv') as HTMLElement
      const sw = km.querySelector('.sw') as HTMLElement
      const r = document.createRange()
      r.selectNodeContents(mv)
      const t = r.getBoundingClientRect(), c = mv.getBoundingClientRect(), s = sw.getBoundingClientRect()
      return { label: mv.innerText.trim(), column: Math.round(c.width * 10) / 10, text: Math.round(t.width * 10) / 10, pastColumn: Math.round((t.right - c.right) * 10) / 10, overSwing: Math.round((t.right - s.left) * 10) / 10, mvScroll: mv.scrollWidth + '/' + mv.clientWidth, rowScroll: km.scrollWidth + '/' + km.clientWidth }
    })
    console.log(name, w + 'x900', JSON.stringify(m))
    await page.close()
  }
}
// 14 and 15: contrast from the rendered colours (opacity included), WCAG
const ratio = (el: Element, bgSel: string | null) => {
  const parse = (c: string) => (c.match(/[\d.]+/g) ?? []).map(Number)
  let op = 1
  for (let a: Element | null = el; a; a = a.parentElement) op *= Number(getComputedStyle(a).opacity)
  const [r, g, b, a0 = 1] = parse(getComputedStyle(el).color)
  const bgEl = bgSel ? el.closest(bgSel)! : el
  const [br, bgg, bb] = parse(getComputedStyle(bgEl).backgroundColor)
  const al = a0 * op
  const f = (v: number) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4 }
  const lum = (c: number[]) => 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2])
  const l1 = lum([r * al + br * (1 - al), g * al + bgg * (1 - al), b * al + bb * (1 - al)]), l2 = lum([br, bgg, bb])
  return { color: getComputedStyle(el).color, opacity: op, on: getComputedStyle(bgEl).backgroundColor, ratio: Math.round(((Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05)) * 100) / 100 }
}
{
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } })
  await page.goto('http://127.0.0.1:' + port + '/?screen=review&game=main&ply=8')
  await page.getByRole('tab', { name: 'Moves' }).click()
  await page.locator('[data-testid="review-pane-switch"]').getByRole('radio', { name: 'Explorer' }).click()
  await page.locator('[data-testid="review-explorer"] .wdb .d').first().waitFor({ timeout: 15000 })
  console.log('14 draw figure', JSON.stringify(await page.locator('[data-testid="review-explorer"] .wdb .d').first().evaluate((e, f) => new Function('return ' + f)()(e, null), ratio.toString())))
  await page.close()
}
await browser.close()
await server.close()
