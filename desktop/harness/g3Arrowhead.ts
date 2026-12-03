/**
 * FIX-1 G3 (FIXPLAN FIX1-ARROWHEAD): the dashed check arrow measured along its axis, in Chromium and WebKit, at device pixel
 * ratios 1, 1.25, 1.5 and 2 (Windows' display scaling; WebView2 is Chromium): each arrow's runs of arrow colour and of board
 * along the line from the shaft's start to the head's tip, read from the screenshot's pixels (a pixel is the arrow's where
 * min(r, g) - b > 100: the yellow at 0.88 over either square colour). A sliver is a run of either kind under 2 device pixels;
 * the head's area is every device pixel inside its triangle (1.5 px in from its edges) that is not the arrow's colour. The
 * "chromium-gpu" runs pass Chromium's GPU rasterisation switches (WebView2 rasterises on the GPU). No image is read by a person here:
 * the figures are printed. Shots of each board for the owner (and visual-check) go to <outDir> when given.
 *   cd desktop && node harness/g3Arrowhead.ts [outDir] [label]
 */
import { mkdirSync, writeFileSync } from 'node:fs'
import { resolve, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import { chromium, webkit, type Locator, type Page } from 'playwright'

const here = dirname(fileURLToPath(import.meta.url))
const out = process.argv[2] ? resolve(process.argv[2]) : null
const label = process.argv[3] ?? 'after'
if (out) mkdirSync(out, { recursive: true })
const server = await createServer({ configFile: resolve(here, '..', 'vite.harness.config.ts'), server: { port: 5311, strictPort: false, host: '127.0.0.1' }, logLevel: 'silent' })
await server.listen()
const base = `http://127.0.0.1:${(server.httpServer!.address() as { port: number }).port}`

type Pt = { x: number; y: number }
async function measure(page: Page, fig: string, dpr: number, gl?: Locator) {
  const g = gl ?? page.locator(`figure[data-arrow="${fig.split('@')[1]}"][data-size="${fig.split('@')[0]}"] g.arrow`)
  const svg = gl ? gl.locator('xpath=ancestor::*[local-name()="svg"][1]') : page.locator(`figure[data-arrow="${fig.split('@')[1]}"][data-size="${fig.split('@')[0]}"] svg.marks`)
  await svg.scrollIntoViewIfNeeded()
  const box = (await svg.boundingBox())!
  const d = (await g.locator('path').getAttribute('d'))!
  const head = (await g.locator('polygon').getAttribute('points'))!.split(' ').map((p) => p.split(',').map(Number))
  const toPx = (x: number, y: number): Pt => ({ x: box.x + (x / 800) * box.width, y: box.y + (y / 800) * box.height })
  let pts = [...d.matchAll(/[ML]([\d.-]+) ([\d.-]+)/g)].map((m) => toPx(Number(m[1]), Number(m[2])))
  const tip = toPx(head[0][0], head[0][1])
  const baseMid = toPx((head[1][0] + head[2][0]) / 2, (head[1][1] + head[2][1]) / 2)
  const dist = (a: Pt, b: Pt) => Math.hypot(a.x - b.x, a.y - b.y)
  if (dist(pts[0], tip) < dist(pts[pts.length - 1], tip)) pts = pts.reverse()
  // the axis from the shaft's start to the tip (the shaft's last point may run on under the head)
  const axis = [...pts.slice(0, -1), dist(pts[pts.length - 1], tip) < dist(baseMid, tip) ? baseMid : pts[pts.length - 1], baseMid, tip]
    .filter((p, i, a) => i === 0 || dist(p, a[i - 1]) > 0.01)
  const clip = { x: Math.floor(box.x) - 2, y: Math.floor(box.y) - 2, width: Math.ceil(box.width) + 4, height: Math.ceil(box.height) + 4 }
  const png = await page.screenshot({ clip })
  const px: number[] = await page.evaluate(async ({ b64, axis, clip, dpr }) => {
    const img = await createImageBitmap(await (await fetch('data:image/png;base64,' + b64)).blob())
    const c = new OffscreenCanvas(img.width, img.height)
    const ctx = c.getContext('2d')!
    ctx.drawImage(img, 0, 0)
    const data = ctx.getImageData(0, 0, img.width, img.height).data
    const outv: number[] = []
    const step = 0.5 / dpr // half a device pixel, in CSS px
    for (let i = 0; i + 1 < axis.length; i++) {
      const a = axis[i], b = axis[i + 1]
      const len = Math.hypot(b.x - a.x, b.y - a.y)
      for (let t = 0; t < len; t += step) {
        const x = Math.floor((a.x + ((b.x - a.x) * t) / len - clip.x) * dpr)
        const y = Math.floor((a.y + ((b.y - a.y) * t) / len - clip.y) * dpr)
        const k = (y * img.width + x) * 4
        outv.push(Math.min(data[k], data[k + 1]) - data[k + 2])
      }
    }
    return outv
  }, { b64: png.toString('base64'), axis, clip, dpr })
  // the head's area: every device pixel whose centre lies inside the triangle shrunk by 1.5 device px, not the arrow's colour
  const tri = head.map(([x, y]) => toPx(x, y))
  const headMiss: { miss: number; of: number; rows: number[]; bands: number } = await page.evaluate(async ({ b64, tri, clip, dpr }) => {
    const img = await createImageBitmap(await (await fetch('data:image/png;base64,' + b64)).blob())
    const c = new OffscreenCanvas(img.width, img.height)
    const ctx = c.getContext('2d')!
    ctx.drawImage(img, 0, 0)
    const data = ctx.getImageData(0, 0, img.width, img.height).data
    const P = tri.map((p) => ({ x: (p.x - clip.x) * dpr, y: (p.y - clip.y) * dpr }))
    // signed distance from each edge, inward positive
    const cx = (P[0].x + P[1].x + P[2].x) / 3, cy = (P[0].y + P[1].y + P[2].y) / 3
    const edges = [0, 1, 2].map((i) => {
      const a = P[i], b = P[(i + 1) % 3]
      let nx = -(b.y - a.y), ny = b.x - a.x
      const l = Math.hypot(nx, ny); nx /= l; ny /= l
      if ((cx - a.x) * nx + (cy - a.y) * ny < 0) { nx = -nx; ny = -ny }
      return { a, nx, ny }
    })
    let miss = 0, of = 0, bands = 0
    const rows: number[] = []
    const xs = P.map((p) => p.x), ys = P.map((p) => p.y)
    for (let y = Math.floor(Math.min(...ys)); y <= Math.ceil(Math.max(...ys)); y++)
      for (let x = Math.floor(Math.min(...xs)); x <= Math.ceil(Math.max(...xs)); x++) {
        const px = x + 0.5, py = y + 0.5
        if (!edges.every((e) => (px - e.a.x) * e.nx + (py - e.a.y) * e.ny >= 1.5)) continue
        of++
        const k = (y * img.width + x) * 4
        const v = Math.min(data[k], data[k + 1]) - data[k + 2]
        if (v <= 100) { miss++; if (!rows.includes(y)) rows.push(y) }
        else if (v <= 150) bands++
      }
    return { miss, of, rows, bands }
  }, { b64: png.toString('base64'), tri, clip, dpr })
  // runs, in device pixels (two samples a device pixel)
  const runs: { on: boolean; len: number; start: number }[] = []
  px.forEach((v, i) => {
    const on = v > 100
    const last = runs[runs.length - 1]
    if (last && last.on === on) last.len += 0.5
    else runs.push({ on, len: 0.5, start: i / 2 })
  })
  const total = px.length / 2
  const headStart = total - dist(baseMid, tip) * dpr
  const headRun = runs.find((r) => r.on && r.start <= headStart + 1 && r.start + r.len >= total - 2)
  const slivers = runs.filter((r, i) => i > 0 && i < runs.length - 1 && r.len < 2).map((r) => ({ on: r.on, len: r.len, at: +(r.start / dpr).toFixed(1) }))
  // the seam: the weakest sample within 2 device px of the head's base, against the head's median
  const baseIdx = Math.round(headStart * 2)
  const near = px.slice(Math.max(0, baseIdx - 4), baseIdx + 5)
  const headVals = px.slice(baseIdx + 6, px.length - 6).sort((a, b) => a - b)
  const headMedian = headVals[Math.floor(headVals.length / 2)] ?? 0
  // a stub: a dash cut short (under 0.6 of the median dash) at the head (the last dash before the head's run, apart from it)
  // or at the start (the first dash)
  const ons = runs.filter((r) => r.on)
  const inner = ons.slice(1, -1).map((r) => r.len).sort((a, b) => a - b)
  const median = inner[Math.floor(inner.length / 2)] ?? 0
  const hi = runs.indexOf(headRun as (typeof runs)[number])
  const beforeHead = hi > 1 && !runs[hi - 1].on ? runs[hi - 2] : null
  // a knight's corner: the axis is the arrow's within half a stroke either side of the bend (a dash ending at the bend
  // left a notch inside it)
  let cornerBreak: boolean | null = null
  if (pts.length === 3) {
    const elbow = pts[1]
    const at = dist(pts[0], elbow) * dpr * 2 // samples from the start (two a device pixel)
    const halfStroke = (13 / 78 / 2) * (box.width / 8) * dpr * 2
    const win = px.slice(Math.max(0, Math.round(at - halfStroke)), Math.round(at + halfStroke) + 1)
    cornerBreak = win.some((v) => v <= 100)
  }
  // a stub joined to the head: the head's run longer than the head by more than a pixel but by less than 0.6 of a dash
  const headLen = dist(baseMid, tip) * dpr
  const extra = headRun ? headRun.len - headLen : 0
  const stubs = [
    ...(extra > 1 && extra < 0.6 * median ? [{ at: 'head (joined)', len: +extra.toFixed(1) }] : []),
    ...(beforeHead && beforeHead.on && beforeHead.len < 0.6 * median ? [{ at: 'head', len: beforeHead.len }] : []),
    ...(ons.length > 2 && ons[0].len < 0.6 * median ? [{ at: 'start', len: ons[0].len }] : []),
  ]
  return {
    cornerBreak,
    stubs,
    median,
    runs: runs.map((r) => (r.on ? '+' : '-') + r.len).join(' '),
    slivers,
    headRun: headRun ? headRun.len : null,
    seam: { weakest: Math.min(...near), headMedian },
    headMiss,
    lastBeforeHead: runs.filter((r) => r.start < headStart - 1).slice(-2).map((r) => (r.on ? '+' : '-') + r.len).join(' '),
  }
}

const lines: string[] = [`# FIX-1 G3 check-arrow measurement (${label}), ${new Date().toISOString()}`]
const summary: Record<string, number> = {}
const GPU = ['--enable-gpu-rasterization', '--force-gpu-rasterization', '--ignore-gpu-blocklist', '--enable-gpu']
for (const [bname, bt, args] of [['chromium', chromium, []], ['chromium-gpu', chromium, GPU], ['webkit', webkit, []]] as const) {
  const browser = await bt.launch({ headless: true, args: [...args] })
  for (const dpr of [1, 1.25, 1.5, 2]) {
    const page = await browser.newPage({ viewport: { width: 1600, height: 1000 }, deviceScaleFactor: dpr })
    let slivers = 0, seams = 0, n = 0, headMisses = 0, stubs = 0, bands = 0, corners = 0
    for (const size of [320, 457, 520, 611, 688]) {
      for (const [ai, arrow] of ['h4e1', 'e8e1', 'a1h8', 'd6e8', 'g1e2'].entries()) {
        await page.goto(base + `/checkArrows.html?size=${size}&arrow=${ai}`)
        await page.locator('svg.marks').first().waitFor()
        await page.waitForTimeout(100)
        const m = await measure(page, `${size}@${arrow}`, dpr)
        n++
        slivers += m.slivers.length
        const seam = m.seam.weakest < 100
        if (seam) seams++
        headMisses += m.headMiss.miss
        stubs += m.stubs.length
        bands += m.headMiss.bands
        if (m.cornerBreak) corners++
        lines.push(`${bname} dpr ${dpr} size ${size} ${arrow}: stubs ${JSON.stringify(m.stubs)} (dash ${m.median})${m.cornerBreak === null ? '' : m.cornerBreak ? ' CORNER BROKEN' : ' corner whole'} head area ${m.headMiss.miss} of ${m.headMiss.of} px missed, ${m.headMiss.bands} darkened, slivers ${JSON.stringify(m.slivers)} seam ${seam ? 'YES' : 'no'} (weakest ${m.seam.weakest}, head ${m.seam.headMedian}) head run ${m.headRun} before head ${m.lastBeforeHead} | runs ${m.runs}`)
      }
      // the shots kept for the owner: 688 px at DPR 1 (Chromium) and 1.5 (WebKit), 457 px at 1.25 (Chromium)
      const keep = (size === 688 && ((bname === 'chromium' && dpr === 1) || (bname === 'webkit' && dpr === 1.5))) || (size === 457 && bname === 'chromium' && dpr === 1.25)
      if (out && keep) {
        await page.goto(base + `/checkArrows.html?size=${size}`)
        await page.locator('svg.marks').first().waitFor()
        await page.waitForTimeout(150)
        await page.screenshot({ path: resolve(out, `G_check-arrows-${size}-dpr${dpr}-${label}-${bname}.png`), fullPage: true })
      }
    }
    // the cards' own boards (harness/e4arrows.html: each EXPLAIN-4 case's boards with their marks), every dashed arrow
    await page.goto(base + '/e4arrows.html')
    await page.locator('svg.marks').first().waitFor()
    await page.waitForTimeout(300)
    const dashed = await page.locator('g.arrow[data-dashed="1"]').all()
    let cardSlivers = 0, cardMiss = 0, cardStubs = 0, cardBands = 0
    for (const g of dashed) {
      const name = await g.evaluate((e) => (e.closest('section') as HTMLElement | null)?.dataset.case + ' ' + e.getAttribute('data-from') + e.getAttribute('data-to'))
      const m = await measure(page, '', dpr, g)
      cardSlivers += m.slivers.length
      cardMiss += m.headMiss.miss
      cardStubs += m.stubs.length
      cardBands += m.headMiss.bands
      lines.push(`${bname} dpr ${dpr} card ${name}: stubs ${JSON.stringify(m.stubs)} (dash ${m.median}) head area ${m.headMiss.miss} of ${m.headMiss.of} px missed, ${m.headMiss.bands} darkened, slivers ${JSON.stringify(m.slivers)} | runs ${m.runs}`)
    }
    lines.push(`== ${bname} dpr ${dpr} cards: ${dashed.length} dashed arrows, ${cardStubs} stubs, ${cardSlivers} slivers along the axis, ${cardMiss} head pixels missed, ${cardBands} darkened`)
    summary[`${bname} dpr ${dpr}`] = slivers
    lines.push(`== ${bname} dpr ${dpr}: ${n} arrows, ${stubs} stubs (a dash cut short at the head or the start), ${corners} of 10 knight corners broken, ${slivers} slivers along the axis, ${headMisses} head pixels missed, ${bands} darkened`)
    await page.close()
  }
  await browser.close()
}
await server.close()
const text = lines.join('\n') + '\n'
if (out) writeFileSync(resolve(out, `g3_arrowhead_${label}.out`), text)
console.log(text)
