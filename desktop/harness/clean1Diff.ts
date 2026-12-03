/**
 * CLEAN-1 B: two runs of harness/clean1Shots.ts compared pixel for pixel (the baseline first).
 *
 *   cd desktop && node harness/clean1Diff.ts <baseline dir>[,<baseline dir>...] <new dir>
 *
 * For each browser present in both: a shot whose PNG hash matches is identical; for any other, the number of pixels
 * that differ in any channel at all (no threshold) and the box around them. Prints "identical (<n> shots)" per browser
 * when every shot matches. A shot that failed with the same message on both sides (a shot already stale on main: its
 * click finds no button) is counted apart as "failed on both", not as a difference. Exit 1 on any difference, a shot
 * missing on one side, or a shot that failed on one side only or with another message.
 *
 * Several baseline directories: the first lists the shots; a new shot whose bytes equal the same shot in ANY of them is
 * identical (and counted as "matched another baseline"). Two shots settle in one of two states depending on timing
 * (play/state-start-error, puzzles/session: CLEAN-1 B measured two hashes each over eight runs of main); each state
 * recorded is accepted, byte for byte, and nothing else. A baseline entry ending .json is a file of those other states,
 * { "<shot>": ["<sha256>", ...] } (review/scratch/clean1/baseline/shots-variants.json), in place of a directory.
 * Where both runs recorded the screen's requests (clean1Shots.ts since CLEAN-1 E), a shot whose requests differ is a
 * difference too, whatever its pixels, unless its requests equal another baseline's or a recorded other state's: the
 * variants file's "<shot>#requests" key lists those (analyse/variation: CLEAN-1 E measured main sending 37 requests or 38,
 * one more explorer_lookup, depending on timing, its pixels following).
 */
import { existsSync, readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { chromium } from 'playwright'

const [baseArg, newArg] = process.argv.slice(2)
const baseRoots = (baseArg ?? '').split(',').filter(Boolean).map((p) => resolve(p))
const variantFiles = baseRoots.filter((p) => p.endsWith('.json'))
const baseRoot = baseRoots.filter((p) => !p.endsWith('.json'))[0]
const newRoot = newArg ? resolve(newArg) : ''
if (!baseRoot || !newRoot) throw new Error('usage: node harness/clean1Diff.ts <baseline dir> <new dir>')
type Entry = { sha256: string | null; errors: string[]; missing: string[]; failed?: string; requests?: number; requestsSha?: string }
const browser = await chromium.launch({ headless: true })
const page = await browser.newPage()
await page.setContent('<body></body>')
let bad = 0
for (const b of ['chromium', 'webkit']) {
  const mb = resolve(baseRoot, b, 'manifest.json')
  const mn = resolve(newRoot, b, 'manifest.json')
  if (!existsSync(mb) || !existsSync(mn)) continue
  const A = JSON.parse(readFileSync(mb, 'utf8')) as Record<string, Entry>
  const B = JSON.parse(readFileSync(mn, 'utf8')) as Record<string, Entry>
  const others = baseRoots
    .filter((r) => r !== baseRoot && !r.endsWith('.json'))
    .map((r) => resolve(r, b, 'manifest.json'))
    .filter((m) => existsSync(m))
    .map((m) => JSON.parse(readFileSync(m, 'utf8')) as Record<string, Entry>)
  for (const v of variantFiles) {
    const states = JSON.parse(readFileSync(v, 'utf8')) as Record<string, string[]>
    for (const [key, shas] of Object.entries(states))
      for (const sha of shas)
        others.push(key.endsWith('#requests')
          ? { [key.slice(0, -'#requests'.length)]: { sha256: null, errors: [], missing: [], requestsSha: sha } }
          : { [key]: { sha256: sha, errors: [], missing: [] } })
  }
  const variant: string[] = []
  const lines: string[] = []
  const bothFailed: string[] = []
  for (const id of [...new Set([...Object.keys(A), ...Object.keys(B)])].sort()) {
    const x = A[id], y = B[id]
    if (!x || !y) { lines.push(`${id}: only in ${x ? 'baseline' : 'new'}`); continue }
    if (x.failed && x.failed === y.failed) { bothFailed.push(id); continue }
    if (x.failed || y.failed) { lines.push(`${id}: failed (baseline ${x.failed ?? 'ok'}; new ${y.failed ?? 'ok'})`); continue }
    if (JSON.stringify(x.errors) !== JSON.stringify(y.errors)) lines.push(`${id}: page errors ${JSON.stringify(x.errors)} -> ${JSON.stringify(y.errors)}`)
    if (x.requestsSha && y.requestsSha && x.requestsSha !== y.requestsSha && !others.some((o) => o[id]?.requestsSha === y.requestsSha))
      lines.push(`${id}: requests to the sidecar differ (${x.requests} -> ${y.requests} requests)`)
    if (x.sha256 === y.sha256) continue
    if (y.sha256 && others.some((o) => o[id]?.sha256 === y.sha256)) {
      variant.push(id)
      continue
    }
    const [pa, pb] = [resolve(baseRoot, b, id + '.png'), resolve(newRoot, b, id + '.png')]
    const r = await page.evaluate(async ([a64, b64]) => {
      const load = async (s: string) => {
        const bin = Uint8Array.from(atob(s), (c) => c.charCodeAt(0))
        const bmp = await createImageBitmap(new Blob([bin], { type: 'image/png' }))
        const c = new OffscreenCanvas(bmp.width, bmp.height)
        const g = c.getContext('2d')!
        g.drawImage(bmp, 0, 0)
        return { w: bmp.width, h: bmp.height, d: g.getImageData(0, 0, bmp.width, bmp.height).data }
      }
      const [p, q] = await Promise.all([load(a64), load(b64)])
      if (p.w !== q.w || p.h !== q.h) return { n: -1, box: `${p.w}x${p.h} vs ${q.w}x${q.h}` }
      let n = 0, x0 = 1e9, y0 = 1e9, x1 = -1, y1 = -1
      for (let j = 0; j < p.h; j++)
        for (let i = 0; i < p.w; i++) {
          const k = (j * p.w + i) * 4
          if (p.d[k] !== q.d[k] || p.d[k + 1] !== q.d[k + 1] || p.d[k + 2] !== q.d[k + 2] || p.d[k + 3] !== q.d[k + 3]) {
            n++; x0 = Math.min(x0, i); y0 = Math.min(y0, j); x1 = Math.max(x1, i); y1 = Math.max(y1, j)
          }
        }
      return { n, box: n ? `${x1 - x0 + 1}x${y1 - y0 + 1}@${x0},${y0}` : '' }
    }, [readFileSync(pa).toString('base64'), readFileSync(pb).toString('base64')] as [string, string])
    lines.push(r.n === -1 ? `${id}: size differs ${r.box}` : r.n === 0 ? '' : `${id}: ${r.n} pixels differ, box ${r.box}`)
  }
  const real = lines.filter(Boolean)
  bad += real.length
  console.log(real.length ? `${b}: ${real.length} difference(s)\n  ${real.join('\n  ')}` : `${b}: identical (${Object.keys(A).length - bothFailed.length} shots${variant.length ? `; ${variant.length} matched another baseline: ${variant.join(', ')}` : ''}${bothFailed.length ? `; ${bothFailed.length} failed on both: ${bothFailed.join(', ')}` : ''})`)
}
await browser.close()
process.exitCode = bad ? 1 : 0
