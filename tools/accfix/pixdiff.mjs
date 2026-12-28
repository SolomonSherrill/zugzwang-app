// ACC-FIX C5: pixel diffs between B4's shots and the shots after C5, as numbers (pixels changed beyond a small tolerance, and the
// changed region's box), computed in a headless Chromium canvas with every request refused (the images go in as data URLs).
//   node tools/accfix/pixdiff.mjs <before dir> <after dir> <state-WxH> [...]
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { createRequire } from 'node:module'
const require = createRequire(import.meta.url)
const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..')
const pw = require(path.join(repo, 'desktop', 'node_modules', 'playwright', 'index.js'))
const [before, after, ...names] = process.argv.slice(2)
const browser = await pw.chromium.launch({ headless: true })
const page = await browser.newPage()
await page.route('**/*', (r) => r.abort())
const url = (f) => 'data:image/png;base64,' + fs.readFileSync(f).toString('base64')
const out = []
for (const n of names) {
  const a = path.join(before, n + '.png'), b = path.join(after, n + '.png')
  if (!fs.existsSync(a) || !fs.existsSync(b)) { out.push({ shot: n, missing: true }); continue }
  out.push({ shot: n, ...(await page.evaluate(async ([ua, ub]) => {
    const load = (u) => new Promise((res, rej) => { const i = new Image(); i.onload = () => res(i); i.onerror = rej; i.src = u })
    const [ia, ib] = await Promise.all([load(ua), load(ub)])
    if (ia.width !== ib.width || ia.height !== ib.height) return { size: [ia.width, ia.height, ib.width, ib.height] }
    const px = (img) => { const c = new OffscreenCanvas(img.width, img.height); const x = c.getContext('2d'); x.drawImage(img, 0, 0); return x.getImageData(0, 0, img.width, img.height).data }
    const da = px(ia), db = px(ib)
    let n = 0, l = 1e9, t = 1e9, r = -1, bt = -1
    for (let i = 0; i < da.length; i += 4) {
      if (Math.abs(da[i] - db[i]) + Math.abs(da[i + 1] - db[i + 1]) + Math.abs(da[i + 2] - db[i + 2]) > 24) {
        n++; const p = i / 4, x = p % ia.width, y = Math.floor(p / ia.width)
        l = Math.min(l, x); r = Math.max(r, x); t = Math.min(t, y); bt = Math.max(bt, y)
      }
    }
    return { changed: n, of: ia.width * ia.height, box: n ? [l, t, r - l + 1, bt - t + 1] : null }
  }, [url(a), url(b)])) })
}
await browser.close()
console.log(JSON.stringify(out))
