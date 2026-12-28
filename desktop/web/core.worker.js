/* WEB-0 B2 (WEB.md W4): the core worker. Pyodide runs the core (zugzwang/) and the sidecar's dispatch (sidecar/web_entry.py);
 * Stockfish 18 lite runs in this same worker, driven synchronously (engine/liteDrive.js). It speaks the sidecar's JSON protocol
 * by messages: the page posts one request object per message ({id, method, params}); the worker posts every reply and event
 * ({id, result} / {id, error} / {event, data}) as the sidecar writes them on stdout.
 *
 * One thread: requests queued while a step runs are answered before the next step (a click waits for one slice of a review at
 * most). Storage (WEB.md W6, chosen by C4): B, SQLite WASM in OPFS (its SAH pool VFS), Python's sqlite3 replaced by
 * zugzwang/web/sqlite_shim.py; each transaction is durable when it commits, nothing to sync. Storage A (Python's sqlite3 on IDBFS,
 * synced after each write) was measured beside it and is kept out of main, on the branch web0/storage-a (review/reports/WEB-0.md).
 * Query string: ?storage=memory keeps nothing (tests); the default is opfs, or memory where the browser refuses a private file system
 * (DESIGN-1 C5: private browsing).
 *
 * WEB-0b (WEB.md X3-X5): ?engine=lite (the default) or full, and ?layout=one (the default: the engine in this worker, driven
 * synchronously), shared:N (N single-threaded full engines, each in its own worker, a review's plies shared between them:
 * zugzwang/web/shared.py) or threads:N (the multi-threaded full build in its own worker at N threads). The full engine's bytes
 * come from the page ({webEngineBinary: ArrayBuffer}, downloaded by engine/engineStore.js, so the page's network settings apply),
 * or with ?download=worker from this worker itself. The engine workers (engine/engineHost.js) answer through shared memory
 * (Atomics.wait), which needs cross-origin isolation. */
// A module worker: Pyodide 314 refuses classic workers ("Classic web workers are not supported"). The driver is a plain script
// that sets self.makeLiteDriver when imported.
import { loadPyodide } from './pyodide/pyodide.mjs'
// Messages that arrive while this module is still loading (the app sends its first requests at once) are kept here and handed to
// the real handler at the end of the module; with no handler yet they were dropped (WEB-0: Home waited forever for its summary).
const early = []
self.onmessage = (e) => early.push(e.data)
const params = new URLSearchParams(self.location.search)
// WEB-1b C5: the page's build (?b=, from its index.html). Every file this worker loads itself carries it, so the browser's cache
// (production's zone kept .js and .zip files 4 hours) does not answer by address, and the service worker of WEB-1b and later sends
// another build's ?b= to the network (sw.js; the one exception, the service worker of the builds before WEB-1b, is said there).
// Pyodide's own files are named by its version (pyodide/), not by the build.
const BUILD = params.get('b') || ''
const fresh = (u) => BUILD ? u + (u.includes('?') ? '&' : '?') + 'b=' + encodeURIComponent(BUILD) : u
await import(fresh('./engine/liteDrive.js'))
const STORAGE_ASKED = params.get('storage') === 'memory' ? 'memory' : 'opfs'
// DESIGN-1 C5 (DS-G 2, his answer 2026-12-13): a browser that gives this site no private file system (Safari's and Firefox's private
// browsing: navigator.storage.getDirectory() refuses) runs with the library in memory instead of failing to start; the page says,
// in one plain line, that nothing is kept after the tab closes (web_ready's memoryWhy), and Download my library still works.
// Only that refusal falls back: any other failure to open the storage is still an error (a library in the storage is never hidden).
let STORAGE = STORAGE_ASKED
let memoryWhy = null
async function storageRefused() {
  // only a refusal: a browser without the API at all is not a private window, and fails as before
  if (!self.navigator || !navigator.storage || !navigator.storage.getDirectory) return null
  try {
    await navigator.storage.getDirectory()
    return null
  } catch (e) {
    return 'refused: ' + ((e && e.name) || 'Error') + (e && e.message ? ' (' + e.message + ')' : '')
  }
}
// WEB-0 C2 (WEB.md W8): ?throttle=N stretches this worker's work N times (for each slice that took t ms, it then waits (N-1)·t
// before going on), as Chromium's CPU throttling would; Chromium's own (CDP Emulation.setCPUThrottlingRate) applies to pages
// only ("Operation is only supported for pages, not workers"). Measurement only; never set by the site.
const THROTTLE = Math.max(1, Number(params.get('throttle') || 1))
// WEB-0b: time this worker spent waiting for its engine workers is not its own work, so it is not stretched (each engine
// worker stretches its own searches)
let bridgeWaitMs = 0
function stretch(t0, w0) {
  if (THROTTLE <= 1) return
  const own = performance.now() - t0 - (bridgeWaitMs - (w0 || 0))
  const until = performance.now() + Math.max(0, own) * (THROTTLE - 1)
  while (performance.now() < until) { /* the throttled share of the CPU */ }
}
// WEB-1 B (WEB.md Y2, Y3): with no ?engine the worker is the site's: Python boots with no engine and the page asks for one
// ({webEngineLoad: {kind}}: the full engine, downloaded here with progress, in its own engine worker; or the lite fallback). With
// ?engine (the measurement pages) the engine loads at boot as before. ?layout=worker is (a) in its own engine worker.
const SITE = !params.get('engine')
let ENGINE = params.get('engine') === 'full' ? 'full' : 'lite'
const layoutFor = (engine, asked) => {
  if (engine !== 'full') return 'one'
  if (/^(shared|threads):[1-9]$/.test(asked || '') || asked === 'worker') {
    // the engine workers answer through shared memory: only where the page is cross-origin isolated; else (a) in this worker
    return self.crossOriginIsolated ? asked : 'one'
  }
  return 'one'
}
let LAYOUT = layoutFor(ENGINE, params.get('layout'))
const baseFor = (engine, layout) => engine === 'lite' ? 'stockfish-18-lite-single' : layout.startsWith('threads') ? 'stockfish-18' : 'stockfish-18-single'
let ENGINE_BASE = baseFor(ENGINE, LAYOUT)
let engineBinary = null
const engineBinaryWaiters = []
const engineInfo = { engine: ENGINE, layout: LAYOUT, base: ENGINE_BASE, download: null, workers: 0, wasmMemory: null }
const PACKAGES = ['numpy', 'cryptography', 'certifi', 'typing-extensions']
let py = null
let server = null
const inbox = []
let pumping = false
// WEB-0 C7 (measured in Chromium): a message answers what is queued and never runs a step itself; steps run only from one
// scheduled continuation. Before this every request ran a step after its answer, so requests sent during a review queued behind a
// step each (a click waited seconds, more the longer the game), and each started another continuation chain.
let scheduled = false
const timing = { syncs: 0, syncMs: 0, syncMaxMs: 0, steps: 0, stepMs: 0, stepMaxMs: 0 }

function post(obj) { self.postMessage(obj) }
function progress(stage, extra) { post({ event: 'web_progress', data: Object.assign({ stage, t: performance.now() }, extra || {}) }) }

async function fullBytes() {
  if (params.get('download') === 'worker') {
    await import(fresh('./engine/engineStore.js'))
    const r = await self.zugzwangEngineStore.load(ENGINE_BASE, { onProgress: (p) => progress('download', p) })
    engineInfo.download = { fromCache: r.fromCache, bytes: r.downloadedBytes, ms: r.ms, sha256: r.sha256, by: 'worker' }
    return r.bytes
  }
  if (engineBinary) return engineBinary
  progress('engine-wait')
  return await new Promise((resolve) => engineBinaryWaiters.push(resolve))
}

// WEB-0b X5 (b), (c): N engine workers, each answering through its own shared buffer (engine/engineHost.js)
async function startHosts(n, script, bytes, threads) {
  // (b): the single-threaded build compiled once here and the module posted to each engine worker; (c): the multi-threaded
  // build's own loader, its .wasm from a blob: URL (engine/engineHost.js says why the two differ)
  const mode = threads ? (params.get('mt') === 'url' ? 'url' : 'module-threads') : 'module'
  const url = mode === 'url' ? URL.createObjectURL(new Blob([bytes], { type: 'application/wasm' })) : null
  const module = mode !== 'url' ? await WebAssembly.compile(bytes) : null
  const hosts = []
  for (let k = 0; k < n; k++) {
    const sab = new SharedArrayBuffer(16 + 32 * 1048576)
    const w = new Worker(fresh('./engine/engineHost.js?k=' + k))
    const h = { w, ctrl: new Int32Array(sab, 0, 4), data: new Uint8Array(sab, 16) }
    await new Promise((resolve, reject) => {
      w.onmessage = (e) => { if (e.data.ready) resolve(); else reject(new Error('engine worker ' + k + ': ' + e.data.error)) }
      w.onerror = (e) => reject(new Error('engine worker ' + k + ': ' + (e.message || e)))
      w.postMessage({ init: { sab, mode, module, script: new URL(fresh('./engine/' + script), self.location.href).href, wasmUrl: url, throttle: THROTTLE } })
    })
    hosts.push(h)
  }
  const dec = new TextDecoder()
  // Each exchange has its own number: the state word is seq * 4 + status (1 busy, 2 done, 3 failed), written by the engine worker
  // with the number it was given, so an answer to an older exchange (a review replaced or cancelled while its ranges ran) is never
  // read as a newer one's: the reader waits for its own number. ctrl[3] is the abort mark: an engine worker stops a range whose
  // number is at most it, between two commands, and answers it as aborted.
  let seq = 0
  const inflight = hosts.map(() => 0)
  const begin = (k, cmds) => {
    const s = ++seq
    inflight[k] = s
    Atomics.store(hosts[k].ctrl, 0, s * 4 + 1)
    hosts[k].w.postMessage({ cmds, seq: s })
    return s
  }
  const settled = (k) => { const v = Atomics.load(hosts[k].ctrl, 0); return v === inflight[k] * 4 + 2 || v === inflight[k] * 4 + 3 }
  const read = (k) => {
    const h = hosts[k]
    const n = Atomics.load(h.ctrl, 1)
    const copy = new Uint8Array(n)
    copy.set(h.data.subarray(0, n))
    const v = JSON.parse(dec.decode(copy))
    inflight[k] = 0
    if (v && v.error) throw new Error('engine worker ' + k + ': ' + v.error)
    return v
  }
  const wait = (k, ms) => {
    const t0 = performance.now()
    while (!settled(k)) {
      const left = ms == null ? Infinity : ms - (performance.now() - t0)
      if (left <= 0) break
      const v = Atomics.load(hosts[k].ctrl, 0)
      Atomics.wait(hosts[k].ctrl, 0, v, left === Infinity ? 1000 : Math.min(left, 1000))
    }
    bridgeWaitMs += performance.now() - t0
    return settled(k)
  }
  let active = 0
  return {
    n,
    memory() { return hosts.map((h) => Atomics.load(h.ctrl, 2) * 65536 || null) },
    run(cmd) {
      // engine 1's live commands (the review's deep checks, M1's proof, the bench) never overlap its own range: a review runs them
      // only once the table is built; anything else asking while a range runs is refused, the range left to finish
      if (inflight[0]) throw new Error('engine 1 is searching a review\'s range')
      begin(0, [cmd]); wait(0, null); return read(0)[0]
    },
    start(json) { const lists = JSON.parse(json); active = lists.length; lists.forEach((c, k) => begin(k, c)) },
    poll(ms) {
      const t0 = performance.now()
      for (let k = 0; k < active; k++) if (!wait(k, Math.max(0, ms - (performance.now() - t0)))) return ''   // not yet (Pyodide gives null as JsNull, not None)
      // every host's answer read (each clears its exchange) before any failure is thrown, and the exchange set ended either way
      // (WEB-1 B's checker, round 1: a failed search left `active` set and the next poll waited forever)
      const out = []
      let failure = null
      const n = active
      active = 0
      for (let k = 0; k < n; k++) { try { out.push(read(k)) } catch (e) { failure = failure || e } }
      if (failure) throw failure
      return JSON.stringify(out)
    },
    abort() {
      // a review replaced or cancelled: every exchange in flight is dropped (its answer, when it comes, is never read)
      hosts.forEach((h, k) => { if (inflight[k]) { Atomics.store(h.ctrl, 3, inflight[k]); inflight[k] = 0 } })
      active = 0
    },
  }
}

async function loadEngine(given) {
  if (ENGINE === 'full' && LAYOUT !== 'one') {
    const bytes = given || await fullBytes()
    const n = LAYOUT === 'worker' ? 1 : Number(LAYOUT.split(':')[1])
    const hosts = await startHosts(LAYOUT.startsWith('shared') ? n : 1, ENGINE_BASE + '.js', bytes, LAYOUT.startsWith('threads'))
    engineInfo.workers = LAYOUT.startsWith('shared') ? n : 1
    self.zugzwangEngines = hosts
    self.zugzwangEngine = { run: (c) => hosts.run(c) }
    return
  }
  self.zugzwangEngines = undefined
  const text = await (await fetch(fresh('./engine/' + ENGINE_BASE + '.js'))).text()
  const wasm = ENGINE === 'full' ? (given || await fullBytes()) : await (await fetch(fresh('./engine/stockfish-18-lite-single.wasm'))).arrayBuffer()
  // The build starts its own worker mode when it sees a worker's `onmessage`: it is evaluated with that name (and Node's)
  // hidden, so it hands back its factory instead (its "document.currentScript" branch).
  const holder = {}
  new Function('onmessage', 'global', 'module', 'exports', 'define', 'document', text)(
    undefined, undefined, undefined, undefined, undefined, { currentScript: holder })
  const cfg = self.liteEngineConfig({ wasmBinary: wasm, locateFile: (f) => './engine/' + f })
  const sf = await holder._exports(cfg)
  const drv = self.makeLiteDriver(sf, cfg)
  self.zugzwangEngine = { run: (c) => drv.run(c) }
  self.zugzwangEngineModule = sf
  engineInfo.workers = 0
}

// WEB-0 B5 (WEB.md W7): the range reader's fetch (zugzwang/web/remote.py), synchronous, as a worker may make it.
self.zugzwangRange = (url, start, end) => {
  const x = new XMLHttpRequest()
  x.open('GET', url, false)
  x.responseType = 'arraybuffer'
  x.setRequestHeader('Range', 'bytes=' + start + '-' + (end - 1))
  x.send()
  if (x.status !== 206 && !(x.status === 200 && start === 0)) throw new Error(url + ': range ' + start + '-' + end + ' answered ' + x.status)
  const all = new Uint8Array(x.response)
  return x.status === 200 ? all.subarray(0, end - start) : all
}
// WEB-1 B3: a whole small file, synchronously (a chunk of a data file, its manifest, a book's index)
self.zugzwangGet = (url) => {
  const x = new XMLHttpRequest()
  x.open('GET', url, false)
  x.responseType = 'arraybuffer'
  x.send()
  if (x.status !== 200) throw new Error(url + ' answered ' + x.status)
  return new Uint8Array(x.response)
}
// WEB-1 B3 (WEB.md Y4): where the site's data is served (the app's book in use, as 64 KiB chunks): the site's own data/ folder
// (Pages; R2 later: this one address)
const DATA_BASE = params.get('data') || './data/'
const SITE_BOOK = DATA_BASE + 'books/elite-10/'
// WEB-1 C (WEB.md Y7): the runners' requests (zugzwang/web/net.py): the page's fetch, waited for between steps; a request that
// ends pumps the server, so the task waiting on it steps again
const fetches = new Map()
let fetchN = 0
self.zugzwangFetchStart = (url, accept, timeoutMs) => {
  const id = ++fetchN
  const rec = { done: false, out: null }
  fetches.set(id, rec)
  const signal = AbortSignal.timeout ? AbortSignal.timeout(Number(timeoutMs) || 60000) : undefined
  fetch(String(url), { headers: { Accept: String(accept || 'application/json') }, credentials: 'omit', signal })
    .then(async (r) => { rec.out = JSON.stringify({ status: r.status, body: await r.text(), retryAfter: r.headers.get('Retry-After') }) })
    .catch((e) => { rec.out = JSON.stringify({ status: 0, body: '', error: String((e && (e.name === 'TimeoutError' ? 'No answer in ' + Math.round((Number(timeoutMs) || 60000) / 1000) + ' s' : e.message)) || e) }) })
    .finally(() => { rec.done = true; pump() })
  return id
}
self.zugzwangSleepStart = (ms) => {
  const id = ++fetchN
  const rec = { done: false, out: JSON.stringify({ status: 200, body: '' }) }
  fetches.set(id, rec)
  setTimeout(() => { rec.done = true; pump() }, Number(ms) || 0)
  return id
}
self.zugzwangFetchDone = (id) => { const r = fetches.get(id); return !r || r.done }
self.zugzwangFetchTake = (id) => {
  const r = fetches.get(id)
  fetches.delete(id)
  return r && r.out ? r.out : JSON.stringify({ status: 0, body: '', error: 'no such request' })
}
self.zugzwangSize = (url) => {
  const x = new XMLHttpRequest()
  x.open('HEAD', url, false)
  x.send()
  return x.status === 200 ? Number(x.getResponseHeader('Content-Length')) : -1
}


function flush() {
  const out = server.take_output().toJs()
  for (const line of out) post(JSON.parse(line))
}

async function boot() {
  const t0 = performance.now()
  progress('engine')
  // WEB-0b: the engine (for the full one, its download by the page) and Python load side by side; WEB-1: the site's engine
  // comes later (siteEngine)
  const engineLoaded = SITE ? Promise.resolve() : loadEngine()
  engineLoaded.catch(() => {})
  progress('python')
  py = await loadPyodide({ indexURL: './pyodide/' })
  progress('packages')
  await py.loadPackage(PACKAGES, { messageCallback: () => {} })
  progress('core')
  const zip = await (await fetch(fresh('./py/app.zip'))).arrayBuffer()
  py.unpackArchive(zip, 'zip', { extractDir: '/app' })
  py.FS.mkdirTree('/data')
  if (STORAGE === 'opfs') {
    const why = await storageRefused()
    if (why) { STORAGE = 'memory'; memoryWhy = why }
  }
  if (STORAGE === 'opfs') {
    progress('sqlite')
    const { default: init } = await import(fresh('./sqlite/index.mjs'))
    await import(fresh('./sqlite/sqlApi.js'))
    const { waitForPool } = await import(fresh('./libraryWait.mjs'))
    // WEB-1b C6: sqlite3's own OPFS VFSes ('opfs', 'opfs-wl') are not used here (the app's storage is the SAH pool) and their async
    // proxy is not shipped: they are not installed, so a load asks for no missing file and logs no error
    self.sqlite3ApiConfig = { disable: { vfs: { opfs: true, 'opfs-vfs': true, 'opfs-wl': true } } }
    const sqlite3 = await init({ print: () => {}, printErr: () => {} })
    // WEB-1b C1: the pool has one holder; held by another page, opening waits (libraryWait.mjs). preserveOnInitFailure: a failed
    // opening never removes the pool (sqlite's default, removeVfs(), deletes the folder and with it the library: B1 measured a
    // library emptied after "Get the app" then the page's link back); forceReinitIfPreviouslyFailed: each try opens again
    const got = await waitForPool(() => sqlite3.installOpfsSAHPoolVfs({ name: 'zugzwang-sah', directory: '/zugzwang-sah', initialCapacity: 8,
      preserveOnInitFailure: true, forceReinitIfPreviouslyFailed: true }), { onWait: (w) => progress('library-wait', w) })
    const pool = got.value
    if (got.tries > 1) progress('library-free', { tries: got.tries, waitedMs: Math.round(got.waitedMs) })
    self.zugzwangSql = self.makeSqlApi(sqlite3, (name) => new pool.OpfsSAHPoolDb(name))
    self.zugzwangSqlPool = pool
    py.runPython("import sys; sys.path[:0] = ['/app']; import js; from zugzwang.web import sqlite_shim; sqlite_shim.install(js.zugzwangSql)")
  } else if (memoryWhy) {
    // DESIGN-1 C5: a private window: the same SQLite build and shim as the storage's (Pyodide's own sqlite3 is older and refuses some
    // of the app's SQL), on SQLite's in-memory files instead of the storage pool
    progress('sqlite')
    const { default: init } = await import(fresh('./sqlite/index.mjs'))
    await import(fresh('./sqlite/sqlApi.js'))
    self.sqlite3ApiConfig = { disable: { vfs: { opfs: true, 'opfs-vfs': true, 'opfs-wl': true } } }
    const sqlite3 = await init({ print: () => {}, printErr: () => {} })
    self.zugzwangSql = self.makeSqlApi(sqlite3, (name) => new sqlite3.oo1.DB(name, 'c'))
    self.zugzwangMem = sqlite3
    py.runPython("import sys; sys.path[:0] = ['/app']; import js; from zugzwang.web import sqlite_shim; sqlite_shim.install(js.zugzwangSql)")
  }
  progress('server')
  await engineLoaded
  py.runPython("import sys; sys.path[:0] = ['/app', '/app/sidecar']; import web_entry; web_entry.prepare('/data')")
  // ?hash=N (WEB.md X9, measurement only): each engine's hash in MB instead of the app's 16
  self.zugzwangLayout = { engine: ENGINE, layout: LAYOUT, hash: Number(params.get('hash')) || 0 }
  server = SITE
    ? py.runPython("import web_entry; web_entry.build()")
    : py.runPython("import js, web_entry; web_entry.build(js.zugzwangEngine.run, getattr(js, 'zugzwangEngines', None), " +
      "js.zugzwangLayout.engine, js.zugzwangLayout.layout, int(js.zugzwangLayout.hash) or None)")
  server.set_data_base(DATA_BASE)                 // WEB-1 C: the site's data (the book, the puzzles) is served from here
  flush()
  post({ event: 'web_ready', data: { ms: performance.now() - t0, storage: STORAGE, memoryWhy, pyodide: py.version, engine: SITE ? null : ENGINE, layout: SITE ? null : LAYOUT, site: SITE,
    download: engineInfo.download, isolated: !!self.crossOriginIsolated } })
  pump()
  if (pendingEngine) { const k = pendingEngine; pendingEngine = null; siteEngine(k) }
}

// WEB-1 B2, B5 (WEB.md Y3, Y6): the site's engine, on the page's word. 'full': downloaded here (engine/engineStore.js: parts,
// joined, sha256-checked, kept in Cache Storage), in its own engine worker when the page is cross-origin isolated; 'lite': the
// fallback, in this worker. Events: web_engine {state: 'download' (loaded, total, cached), 'loading', 'ready', 'failed'}.
let pendingEngine = null
let bookOpen = false
let engineLoading = null
async function siteEngine(kind) {
  if (!server) { pendingEngine = kind; return }
  if (engineLoading && engineLoading.kind === kind) return
  engineLoading = { kind }
  const ev = (state, extra) => post({ event: 'web_engine', data: Object.assign({ state, engine: kind }, extra || {}) })
  try {
    let bytes = null
    let sha = null
    if (kind === 'full') {
      await import(fresh('./engine/engineStore.js'))
      const r = await self.zugzwangEngineStore.load('stockfish-18-single', {
        onProgress: (p) => ev('download', { loaded: p.loaded, total: p.total, cached: !!p.cached }) })
      bytes = r.bytes
      sha = r.sha256
      engineInfo.download = { fromCache: r.fromCache, bytes: r.downloadedBytes, ms: r.ms, sha256: r.sha256, by: 'worker' }
    }
    ev('loading')
    ENGINE = kind
    LAYOUT = layoutFor(kind, 'worker')
    ENGINE_BASE = baseFor(ENGINE, LAYOUT)
    await loadEngine(bytes)
    self.zugzwangAttach = { kind, layout: LAYOUT, sha }
    if (!bookOpen) {
      // the book before the first review (the book plies' labels need it); without it the runs are not the app's (B4)
      try { server.web_web_book_open(SITE_BOOK); bookOpen = true } catch (e) { post({ event: 'web_engine', data: { state: 'book-failed', message: String(e && e.message || e) } }) }
    }
    server.attach_engine(self.zugzwangEngine.run, self.zugzwangEngines || null, kind, LAYOUT, sha)
    flush()
    pump()
  } catch (e) {
    engineLoading = null
    ev('failed', { message: String(e && e.message || e) })
    // WEB-1 B5: the full engine cannot run here: the lite fallback, so a review waiting for the engine runs on it
    if (kind === 'full') siteEngine('lite')
  }
}

function pump(fromMessage) {
  if (pumping || !server) return
  pumping = true
  try {
    while (inbox.length) {
      const t0 = performance.now(), w0 = bridgeWaitMs
      server.handle(JSON.stringify(inbox.shift()))
      flush()
      stretch(t0, w0)
    }
    if (server.busy() && !fromMessage) {
      const t0 = performance.now(), w0 = bridgeWaitMs
      server.step()
      const ms = performance.now() - t0
      timing.steps++; timing.stepMs += ms; timing.stepMaxMs = Math.max(timing.stepMaxMs, ms)
      flush()
      stretch(t0, w0)
    }
  } catch (e) {
    post({ event: 'web_fatal', data: { message: String(e && e.message || e) } })
  } finally {
    pumping = false
  }
  if ((inbox.length || server.busy()) && !scheduled) {
    scheduled = true
    setTimeout(() => { scheduled = false; pump(false) }, 0)
  }
}

// WEB-1 D (WEB.md Y8): the library's files, on the page's word, between two steps (never inside one). Each answers
// {event: 'web_call', data: {id, ok, result}}.
// - libraryExport: the database as one file (SQLite, the app's schema), what this connection wrote committed first;
// - libraryPut: a library the user chose, put in this browser's storage for the core to merge (rpc library_import at the path);
// - libraryWipe: the core lets go of the database and the storage pool is removed (the page then clears the rest).
const IMPORT_PATH = '/data/library-import.db'
async function webCall(c) {
  const reply = (ok, result, transfer) => self.postMessage({ event: 'web_call', data: { id: c.id, ok, result } }, transfer || [])
  try {
    if (!server) throw new Error('The app is still starting.')
    const pool = self.zugzwangSqlPool
    if (c.kind === 'libraryWipe') {
      server.library_close()
      if (pool) await pool.removeVfs()
      self.zugzwangSqlPool = null
      reply(true, {})
      return
    }
    if (!pool && STORAGE === 'memory' && (c.kind === 'libraryExport' || c.kind === 'libraryPut')) {
      // DESIGN-1 C5: the library in memory (Python's own sqlite3 on the worker's in-memory files): the file read and written there
      // the in-memory files are SQLite's (a private window: self.zugzwangMem) or, with ?storage=memory (tests), Python's own
      const mem = self.zugzwangMem
      if (c.kind === 'libraryExport') {
        const name = server.library_flush()
        let bytes
        if (mem) {
          const d = new mem.oo1.DB(name, 'r')
          try { bytes = mem.capi.sqlite3_js_db_export(d) } finally { d.close() }
        } else {
          try { server._db._conn.execute('PRAGMA wal_checkpoint(TRUNCATE)') } catch (e) { /* not in WAL mode: the file is whole */ }
          bytes = py.FS.readFile('/data/zugzwang.db')
        }
        reply(true, { bytes: bytes.buffer, name }, [bytes.buffer])
      } else {
        const bytes = new Uint8Array(c.bytes)
        if (bytes.length > 100 && bytes[18] === 2 && bytes[19] === 2) { bytes[18] = 1; bytes[19] = 1 }
        if (bytes.length < 100 || new TextDecoder().decode(bytes.subarray(0, 15)) !== 'SQLite format 3') throw new Error('This file is not a Zugzwang library.')
        if (mem) mem.capi.sqlite3_js_posix_create_file('/' + IMPORT_PATH.replace(/^\/+/, '').replace(/\//g, '_'), bytes)    // sqlite_shim.vfs_name
        else py.FS.writeFile(IMPORT_PATH, bytes)
        reply(true, { path: IMPORT_PATH })
      }
      return
    }
    if (!pool) throw new Error('This browser keeps no library here.')
    if (c.kind === 'libraryExport') {
      const name = server.library_flush()
      const bytes = pool.exportFile(name)
      reply(true, { bytes: bytes.buffer, name }, [bytes.buffer])
    } else if (c.kind === 'libraryPut') {
      const name = '/' + IMPORT_PATH.replace(/^\/+/, '').replace(/\//g, '_')    // sqlite_shim.vfs_name
      await pool.reserveMinimumCapacity(pool.getFileCount() + 4)
      if (pool.getFileNames().includes(name)) pool.unlink(name)
      const bytes = new Uint8Array(c.bytes)
      // the app's databases are in WAL mode, which this storage cannot open: the header says rollback instead (bytes 18 and 19,
      // the file format's read and write versions; the file's pages are the same)
      if (bytes.length > 100 && bytes[18] === 2 && bytes[19] === 2) { bytes[18] = 1; bytes[19] = 1 }
      try {
        await pool.importDb(name, bytes)
      } catch (e) {
        throw new Error('This file is not a Zugzwang library.')    // not an SQLite database (its header)
      }
      reply(true, { path: IMPORT_PATH })
    } else {
      throw new Error('unknown call: ' + c.kind)
    }
  } catch (e) {
    reply(false, String((e && e.message) || e))
  }
}

self.onmessage = (e) => {
  const msg = e.data
  if (msg && msg.webTiming) { post({ event: 'web_timing', data: Object.assign({}, timing) }); return }
  if (msg && msg.webMemory) {
    // WEB-0 D, C8: the WebAssembly memories (they only grow, so the last reading is the peak) and the JS heap where reported
    const heap = (m) => { try { return m && m.HEAPU8 ? m.HEAPU8.buffer.byteLength : null } catch (e) { return null } }
    post({ event: 'web_memory', data: { pyodideWasm: py ? heap(py._module) : null, engineWasm: heap(self.zugzwangEngineModule),
      jsHeap: self.performance && performance.memory ? performance.memory.usedJSHeapSize : null, engine: ENGINE, layout: LAYOUT,
      engineWorkers: engineInfo.workers, engineWorkersWasm: self.zugzwangEngines ? self.zugzwangEngines.memory() : null } })
    return
  }
  if (msg && msg.webEngineBinary) {
    // WEB-0b X4: the full engine's bytes, downloaded and checked by the page (engine/engineStore.js)
    engineBinary = new Uint8Array(msg.webEngineBinary)
    engineInfo.download = msg.download || null
    for (const r of engineBinaryWaiters.splice(0)) r(engineBinary)
    return
  }
  if (msg && msg.webEngineLoad) {
    const kind = msg.webEngineLoad.kind === 'lite' ? 'lite' : 'full'
    // another engine than the one attached: let go of it now, so a review asked after this message waits for the new one
    // (WEB-1 B's checker, round 1: it started on the old engine)
    if (server && self.zugzwangAttach && self.zugzwangAttach.kind !== kind) { server.detach_engine(); flush(); self.zugzwangAttach = null }
    siteEngine(kind)
    return
  }
  if (msg && msg.webEngineState) {
    // whether the full engine is already kept by the browser (no download needed), and the download's size
    import(fresh('./engine/engineStore.js')).then(async () => {
      let total = null
      try { total = (await (await fetch('./engine/stockfish-18-single.parts.json', { cache: 'no-cache' })).json()).bytes } catch (e) { /* offline */ }
      post({ event: 'web_engine', data: { state: 'info', kept: await self.zugzwangEngineStore.has('stockfish-18-single'), total,
        isolated: !!self.crossOriginIsolated, loaded: !!(server && server.engine_ready()) } })
    })
    return
  }
  if (msg && msg.webCall) { webCall(msg.webCall); return }
  if (msg && msg.webSync) {
    // storage B has nothing to sync (a transaction is durable when it commits): answered at once (the storage measurement asks)
    post({ event: 'web_synced', data: Object.assign({}, timing) })
    return
  }
  inbox.push(msg)
  pump(true)
}

for (const m of early.splice(0)) self.onmessage({ data: m })
boot().catch((e) => post({ event: 'web_fatal', data: { message: String(e && e.stack || e), held: !!(e && e.name === 'LibraryHeld') } }))
