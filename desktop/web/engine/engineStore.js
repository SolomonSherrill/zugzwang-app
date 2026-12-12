/* WEB-0b B (WEB.md X4): the full engine's download, once.
 *
 * Pages serves no file over 25 MiB, so the build splits the full engine's .wasm (112,992,459 bytes) into parts
 * (tools/web0/build_web.py) and writes a manifest beside them (<base>.parts.json: the whole file's size and sha256, each
 * part's name, size and sha256). load(base) fetches the parts in order with progress, joins them into one buffer, checks the
 * whole file's sha256 and keeps it in Cache Storage under that sha256; the next visit reads it from there, checks it again and
 * fetches no part: only the manifest (about 1 KB, to know the current file; offline, the one kept with the last download). A classic script: the page or a worker loads it and calls self.zugzwangEngineStore.load. */
'use strict'
;(function () {
  const CACHE = 'zugzwang-engine-v1'
  const hex = (buf) => Array.from(new Uint8Array(buf), (b) => b.toString(16).padStart(2, '0')).join('')
  async function sha256(bytes) { return hex(await crypto.subtle.digest('SHA-256', bytes)) }

  /** -> { bytes: Uint8Array, fromCache, downloadedBytes, ms, sha256, manifest }. onProgress({ loaded, total, part, parts }). */
  async function load(base, opts) {
    const o = opts || {}
    const dir = o.dir || './engine/'
    const onProgress = o.onProgress || (() => {})
    const t0 = performance.now()
    let cache = null
    try { cache = await caches.open(CACHE) } catch (e) { cache = null }      // no Cache Storage (an opaque origin): download each time
    // The manifest (about 1 KB) is the one request a second visit makes: it names the current file. Offline, the manifest kept
    // with the last verified file is used instead: it is kept only once the file it names is checked and in the cache.
    const mkey = new URL(dir + base + '.parts.json', self.location.href).href
    const keepManifest = async () => {
      if (!cache) return
      try { await cache.put(mkey, new Response(JSON.stringify(manifest), { headers: { 'Content-Type': 'application/json' } })) } catch (e) { /* kept next time */ }
    }
    let manifest
    try {
      const res = await fetch(dir + base + '.parts.json', { cache: 'no-cache' })
      if (!res.ok) throw new Error(base + '.parts.json: HTTP ' + res.status)
      manifest = await res.json()
    } catch (err) {
      const kept = cache && await cache.match(mkey)
      if (!kept) throw err
      manifest = await kept.json()
    }
    const key = new URL(dir + base + '.wasm?sha256=' + manifest.sha256, self.location.href).href
    if (cache) {
      const hit = await cache.match(key)
      if (hit) {
        const bytes = new Uint8Array(await hit.arrayBuffer())
        if (bytes.byteLength === manifest.bytes && (await sha256(bytes)) === manifest.sha256) {
          await keepManifest()
          onProgress({ loaded: manifest.bytes, total: manifest.bytes, part: manifest.parts.length, parts: manifest.parts.length, cached: true })
          return { bytes, fromCache: true, downloadedBytes: 0, ms: performance.now() - t0, sha256: manifest.sha256, manifest }
        }
        await cache.delete(key)                                              // a damaged copy is dropped and fetched again
      }
    }
    const bytes = new Uint8Array(manifest.bytes)
    let offset = 0
    for (let i = 0; i < manifest.parts.length; i++) {
      const part = manifest.parts[i]
      const res = await fetch(dir + part.name, { cache: 'no-store' })
      if (!res.ok) throw new Error(part.name + ': HTTP ' + res.status)
      const reader = res.body.getReader()
      const start = offset
      for (;;) {
        const { done, value } = await reader.read()
        if (done) break
        if (offset + value.byteLength > start + part.bytes) throw new Error(part.name + ': longer than the manifest says')
        bytes.set(value, offset)
        offset += value.byteLength
        onProgress({ loaded: offset, total: manifest.bytes, part: i + 1, parts: manifest.parts.length, cached: false })
      }
      if (offset - start !== part.bytes) throw new Error(part.name + ': ' + (offset - start) + ' bytes, the manifest says ' + part.bytes)
    }
    const got = await sha256(bytes)
    if (got !== manifest.sha256) throw new Error(base + '.wasm: sha256 ' + got + ' is not the manifest\'s ' + manifest.sha256)
    if (cache) {
      try {
        await cache.put(key, new Response(bytes, { headers: { 'Content-Type': 'application/wasm', 'Content-Length': String(bytes.byteLength) } }))
        await keepManifest()
      } catch (e) { /* a full or refused cache: the engine still runs, the next visit downloads again */ }
    }
    return { bytes, fromCache: false, downloadedBytes: manifest.bytes, ms: performance.now() - t0, sha256: got, manifest }
  }

  /** Whether the full engine is already kept (no download needed), without reading it. */
  async function has(base, opts) {
    const dir = (opts && opts.dir) || './engine/'
    try {
      const manifest = await (await fetch(dir + base + '.parts.json', { cache: 'no-cache' })).json()
      const cache = await caches.open(CACHE)
      return !!(await cache.match(new URL(dir + base + '.wasm?sha256=' + manifest.sha256, self.location.href).href))
    } catch (e) { return false }
  }

  async function forget() { try { return await caches.delete(CACHE) } catch (e) { return false } }

  self.zugzwangEngineStore = { load, has, forget, CACHE }
})()
