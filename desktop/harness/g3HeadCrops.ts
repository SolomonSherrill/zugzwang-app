/**
 * FIX-1 G3: the dashed check arrows' heads on the EXPLAIN-4 cards (harness/e4arrows.html), cropped and enlarged 8x with no
 * smoothing, Chromium and WebKit at device pixel ratio 1 (the EXPLAIN-4 shots'), for visual-check to compare; and each head's
 * pixels counted by how yellow they are (min(r, g) - b: the arrow over a light square or a white piece reads about 160).
 *   cd desktop && node harness/g3HeadCrops.ts <outDir> [label]
 */
import { mkdirSync, writeFileSync } from 'node:fs'
import { resolve, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import { chromium, webkit } from 'playwright'

const here = dirname(fileURLToPath(import.meta.url))
const out = resolve(process.argv[2])
const label = process.argv[3] ?? 'after'
mkdirSync(out, { recursive: true })
const server = await createServer({ configFile: resolve(here, '..', 'vite.harness.config.ts'), server: { port: 5312, strictPort: false, host: '127.0.0.1' }, logLevel: 'silent' })
await server.listen()
const base = `http://127.0.0.1:${(server.httpServer!.address() as { port: number }).port}`
const lines: string[] = [`# FIX-1 G3 head crops (${label}), ${new Date().toISOString()}`]
for (const [bname, bt] of [['chromium', chromium], ['webkit', webkit]] as const) {
  const browser = await bt.launch({ headless: true })
  const page = await browser.newPage({ viewport: { width: 1440, height: 940 }, deviceScaleFactor: 1 })
  await page.goto(base + '/e4arrows.html')
  await page.locator('svg.marks').first().waitFor()
  await page.waitForTimeout(300)
  const gs = await page.locator('g.arrow[data-dashed="1"]').all()
  for (const g of gs) {
    const name = await g.evaluate((e) => ((e.closest('section') as HTMLElement | null)?.dataset.case ?? '') + '-' + e.getAttribute('data-from') + e.getAttribute('data-to'))
    await g.scrollIntoViewIfNeeded()
    const svg = g.locator('xpath=ancestor::*[local-name()="svg"][1]')
    const box = (await svg.boundingBox())!
    const pts = (await g.locator('polygon').getAttribute('points'))!.split(' ').map((p) => p.split(',').map(Number)).map(([x, y]) => ({ x: box.x + (x / 800) * box.width, y: box.y + (y / 800) * box.height }))
    const xs = pts.map((p) => p.x), ys = pts.map((p) => p.y)
    const pad = 14
    const clip = { x: Math.floor(Math.min(...xs)) - pad, y: Math.floor(Math.min(...ys)) - pad, width: Math.ceil(Math.max(...xs) - Math.min(...xs)) + 2 * pad, height: Math.ceil(Math.max(...ys) - Math.min(...ys)) + 2 * pad }
    const png = await page.screenshot({ clip })
    const res = await page.evaluate(async ({ b64, pts, clip }) => {
      const img = await createImageBitmap(await (await fetch('data:image/png;base64,' + b64)).blob())
      const c = new OffscreenCanvas(img.width * 8, img.height * 8)
      const ctx = c.getContext('2d')!
      ctx.imageSmoothingEnabled = false
      ctx.drawImage(img, 0, 0, img.width * 8, img.height * 8)
      const small = new OffscreenCanvas(img.width, img.height).getContext('2d')!
      small.drawImage(img, 0, 0)
      const data = small.getImageData(0, 0, img.width, img.height).data
      const P = pts.map((p) => ({ x: p.x - clip.x, y: p.y - clip.y }))
      const inside = (x: number, y: number) => {
        const s = (a: { x: number; y: number }, b: { x: number; y: number }) => (b.x - a.x) * (y - a.y) - (b.y - a.y) * (x - a.x)
        const d1 = s(P[0], P[1]), d2 = s(P[1], P[2]), d3 = s(P[2], P[0])
        return !((d1 < 0 || d2 < 0 || d3 < 0) && (d1 > 0 || d2 > 0 || d3 > 0))
      }
      const hist: Record<string, number> = {}
      for (let y = 0; y < img.height; y++)
        for (let x = 0; x < img.width; x++) {
          if (!inside(x + 0.5, y + 0.5)) continue
          const k = (y * img.width + x) * 4
          const v = Math.min(data[k], data[k + 1]) - data[k + 2]
          const bucket = v > 150 ? 'yellow >150' : v > 100 ? 'darkened 101-150' : 'not yellow <=100'
          hist[bucket] = (hist[bucket] ?? 0) + 1
        }
      const blob = await c.convertToBlob({ type: 'image/png' })
      const buf = new Uint8Array(await blob.arrayBuffer())
      let s = ''
      for (const b of buf) s += String.fromCharCode(b)
      return { hist, png: btoa(s) }
    }, { b64: png.toString('base64'), pts, clip })
    writeFileSync(resolve(out, `G_head-${name}-${label}-${bname}.png`), Buffer.from(res.png, 'base64'))
    lines.push(`${bname} ${name}: head pixels ${JSON.stringify(res.hist)}`)
  }
  await browser.close()
}
await server.close()
writeFileSync(resolve(out, `g3_heads_${label}.out`), lines.join('\n') + '\n')
console.log(lines.join('\n'))
