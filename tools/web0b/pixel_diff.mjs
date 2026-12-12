// Pixel diff of two PNGs in headless Chromium's canvas (no image library in the venv or the npm store): pixels changed (any
// channel differing by more than --tol), the changed region's box, and the two sizes. Prints JSON.
//   node tools/web0b/pixel_diff.mjs <a.png> <b.png> [--tol 0] [--playwright <path>]
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { createRequire } from 'node:module'
const args = process.argv.slice(2)
const opt = (k, d) => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : d }
const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..')
const require = createRequire(import.meta.url)
const pw = require(path.resolve(opt('--playwright', path.join(repo, 'desktop', 'node_modules', 'playwright', 'index.js'))))
const [a, b] = args.filter((x, i) => !x.startsWith('--') && !(i > 0 && args[i - 1].startsWith('--')))
const tol = Number(opt('--tol', '0'))
const url = (f) => 'data:image/png;base64,' + fs.readFileSync(f).toString('base64')
const browser = await pw.chromium.launch({ headless: true })
const page = await browser.newPage()
const r = await page.evaluate(async ({ ua, ub, tol }) => {
  const load = (u) => new Promise((res, rej) => { const im = new Image(); im.onload = () => res(im); im.onerror = rej; im.src = u })
  const [ia, ib] = await Promise.all([load(ua), load(ub)])
  const w = Math.max(ia.width, ib.width), h = Math.max(ia.height, ib.height)
  const px = (im) => { const c = new OffscreenCanvas(w, h); const x = c.getContext('2d'); x.fillStyle = '#ff00ff'; x.fillRect(0, 0, w, h); x.drawImage(im, 0, 0); return x.getImageData(0, 0, w, h).data }
  const da = px(ia), db = px(ib)
  let n = 0, x0 = w, y0 = h, x1 = -1, y1 = -1
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const i = (y * w + x) * 4
    if (Math.abs(da[i] - db[i]) > tol || Math.abs(da[i + 1] - db[i + 1]) > tol || Math.abs(da[i + 2] - db[i + 2]) > tol) {
      n++; if (x < x0) x0 = x; if (y < y0) y0 = y; if (x > x1) x1 = x; if (y > y1) y1 = y
    }
  }
  return { a: [ia.width, ia.height], b: [ib.width, ib.height], pixels: w * h, changed: n, box: n ? { x: x0, y: y0, w: x1 - x0 + 1, h: y1 - y0 + 1 } : null }
}, { ua: url(a), ub: url(b), tol })
await browser.close()
console.log(JSON.stringify({ a: path.basename(a), b: path.basename(b), tol, ...r }))
