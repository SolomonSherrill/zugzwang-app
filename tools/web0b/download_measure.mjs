// WEB-0b C3 (WEB.md X8): the full engine's download as Pages serves it, in headless Chromium.
//
//   node tools/web0b/download_measure.mjs --url https://<deployment>/phone.html [--mbit 20] [--latency 40] [--playwright <path>]
//
// A fresh profile; the network emulated at --mbit down (Chromium's CDP Network.emulateNetworkConditions on the page, which makes
// the download: engine/engineStore.js); the page's own download of the full engine timed (store.load), with each part's response:
// status, Content-Encoding, Content-Type, the bytes on the wire (CDP's encodedDataLength); then a second visit in the same profile:
// the engine from Cache Storage, no part fetched. Prints JSON.
import { fileURLToPath } from 'node:url'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { createRequire } from 'node:module'

const args = process.argv.slice(2)
const opt = (k, d) => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : d }
const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..')
const require = createRequire(import.meta.url)
const pw = require(path.resolve(opt('--playwright', path.join(repo, 'desktop', 'node_modules', 'playwright', 'index.js'))))
const url = opt('--url')
const mbit = Number(opt('--mbit', '20'))
const latency = Number(opt('--latency', '40'))
const out = { url, mbit, latencyMs: latency, when: new Date().toISOString(), visits: [] }
const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'web0b-dl-'))
const ctx = await pw.chromium.launchPersistentContext(profile, { headless: true })
out.version = ctx.browser() ? ctx.browser().version() : null
for (const visit of ['first', 'second']) {
  const page = await ctx.newPage()
  const cdp = await ctx.newCDPSession(page)
  await cdp.send('Network.enable')
  if (mbit) await cdp.send('Network.emulateNetworkConditions', { offline: false, latency, downloadThroughput: mbit * 1e6 / 8, uploadThroughput: 5e6 / 8 })
  const parts = new Map()
  cdp.on('Network.responseReceived', (e) => {
    if (/\.part-\d+\.wasm$/.test(e.response.url)) {
      const h = Object.fromEntries(Object.entries(e.response.headers).map(([k, v]) => [k.toLowerCase(), v]))
      parts.set(e.requestId, { url: e.response.url.replace(/^.*\//, ''), status: e.response.status, encoding: h['content-encoding'] || null,
        type: h['content-type'] || null, length: h['content-length'] ? Number(h['content-length']) : null, cfCache: h['cf-cache-status'] || null,
        fromDiskCache: e.response.fromDiskCache })
    }
  })
  cdp.on('Network.loadingFinished', (e) => { if (parts.has(e.requestId)) parts.get(e.requestId).wireBytes = e.encodedDataLength })
  await page.goto(url)
  await page.waitForFunction(() => window.zugzwangEngineStore && document.getElementById('status') && /Ready/.test(document.getElementById('status').textContent))
  const r = await page.evaluate(async () => {
    const t0 = performance.now()
    const r = await window.zugzwangEngineStore.load('stockfish-18-single')
    return { ms: performance.now() - t0, fromCache: r.fromCache, bytes: r.bytes.byteLength, sha256: r.sha256 }
  })
  await new Promise((res) => setTimeout(res, 500))
  const p = [...parts.values()]
  out.visits.push({ visit, load: r, seconds: +(r.ms / 1000).toFixed(2), partRequests: p.length, wireBytes: p.reduce((a, x) => a + (x.wireBytes || 0), 0), parts: p,
    isolated: await page.evaluate(() => self.crossOriginIsolated) })
  await page.close()
}
await ctx.close()
fs.rmSync(profile, { recursive: true, force: true })
console.log(JSON.stringify(out, null, 1))
