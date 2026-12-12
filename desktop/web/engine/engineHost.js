/* WEB-0b B (WEB.md X5 (b), (c)): one engine in its own worker, answering the core worker synchronously.
 *
 * The core worker (Pyodide, synchronous) cannot receive messages while it waits, so each engine sits behind one of these hosts.
 * Two ways (init.mode):
 * - "module" (the single-threaded build, layout (b)): the core worker compiles the downloaded .wasm once and posts the compiled
 *   WebAssembly.Module to each host, which instantiates the engine in itself and drives it synchronously with the same driver as
 *   the core worker's own engine (liteDrive.js); its WebAssembly memory is reported in the shared buffer (ctrl[2], 64 KiB pages).
 *   (WebKit could not load the 113 MB .wasm from a blob: URL in a nested worker: "Too much data buffered while waiting for the
 *   previous multipart part to be handled".)
 * - "url" (the multi-threaded build, layout (c), whose threads Stockfish.js's own loader starts): the host runs that build's own
 *   worker, its .wasm from a blob: URL the core worker made from the downloaded bytes, and relays. The core posts {cmds: [...]} (one engine's range of commands, or one
 * command); the host sends them one at a time, collecting each command's lines up to its terminator (go → bestmove, isready →
 * readyok, uci → uciok; others print nothing), then writes the JSON of every command's lines into the SharedArrayBuffer it was
 * given and wakes the core (Atomics.notify). Shared memory needs cross-origin isolation (COOP and COEP headers).
 *
 * ?throttle=N (measurement only): after each search the host waits (N-1) times its duration before the next command, so each
 * engine's searches take N times as long, as on a machine N times slower (WEB.md X7). */
'use strict'
const TERM = { go: 'bestmove', isready: 'readyok', uci: 'uciok' }
let engine = null       // "url" mode: Stockfish.js's own worker
let drive = null        // "module" mode: the synchronous driver (liteDrive.js)
let sfModule = null
let ctrl = null          // Int32Array over the shared buffer: [0] seq * 4 + state (1 busy, 2 done, 3 failed), [1] bytes written,
                         // [2] the engine's WebAssembly memory in 64 KiB pages ("module" modes), [3] the abort mark (an
                         // exchange whose number is at most it stops between two commands)
let data = null          // Uint8Array over the rest (from byte 16)
let throttle = 1
let waiting = null       // { end, lines, resolve }
const early = []         // lines the engine printed with no command waiting (its banner)

function onLine(line) {
  line = String(line)
  if (waiting) {
    waiting.lines.push(line)
    if (line.split(' ', 1)[0] === waiting.end) { const w = waiting; waiting = null; w.resolve(w.lines) }
  } else early.push(line)
}

function send(cmd) {
  if (drive) {
    const lines = drive.run(cmd)
    try { Atomics.store(ctrl, 2, sfModule.HEAPU8.buffer.byteLength / 65536) } catch (e) { /* not reported */ }
    return Promise.resolve(lines)
  }
  const end = TERM[cmd.split(' ', 1)[0]]
  if (!end) { engine.postMessage(cmd); return Promise.resolve([]) }
  return new Promise((resolve) => { waiting = { end, lines: [], resolve }; engine.postMessage(cmd) })
}

function publish(seq, state, text) {
  const bytes = new TextEncoder().encode(text)
  if (bytes.byteLength > data.byteLength) return publish(seq, 3, JSON.stringify({ error: 'the answer (' + bytes.byteLength + ' bytes) is larger than the shared buffer' }))
  data.set(bytes, 0)
  Atomics.store(ctrl, 1, bytes.byteLength)
  Atomics.store(ctrl, 0, seq * 4 + state)
  Atomics.notify(ctrl, 0)
}

async function runAll(cmds, seq) {
  const out = []
  for (const c of cmds) {
    if (Atomics.load(ctrl, 3) >= seq) throw new Error('aborted')
    const t0 = performance.now()
    out.push(await send(c))
    if (throttle > 1 && c.startsWith('go')) await new Promise((r) => setTimeout(r, (performance.now() - t0) * (throttle - 1)))
  }
  return out
}

let queue = Promise.resolve()
self.onmessage = async (e) => {
  const m = e.data
  if (m.init) {
    ctrl = new Int32Array(m.init.sab, 0, 4)
    Atomics.store(ctrl, 3, 0)
    data = new Uint8Array(m.init.sab, 16)
    throttle = Math.max(1, Number(m.init.throttle || 1))
    try {
      if (m.init.mode === 'module-threads') {
        // the multi-threaded build instantiated here from the posted module; its threads (pthreads) load the build's own
        // script with ",worker" after the '#' (its loader's pthread mode) and get the module and memory by message
        importScripts('./liteDrive.js')
        const text = await (await fetch(m.init.script)).text()
        const holder = {}
        new Function('onmessage', 'global', 'module', 'exports', 'define', 'document', text)(
          undefined, undefined, undefined, undefined, undefined, { currentScript: holder })
        const cfg = self.liteEngineConfig({
          mainScriptUrlOrBlob: m.init.script,
          locateFile: (f) => (f.indexOf('.wasm') > -1 ? 'unused.wasm' : m.init.script + '#unused.wasm,worker'),
          instantiateWasm: (imports, done) => {
            WebAssembly.instantiate(m.init.module, imports).then((inst) => done(inst, m.init.module))
            return {}
          },
        })
        sfModule = await holder._exports(cfg)
        for (const l of cfg.__lines.splice(0)) early.push(l)
        cfg.listener = (l) => { try { onLine(l) } catch (e) { /* never throw into the engine */ } }
        while (sfModule._isReady && !sfModule._isReady()) await new Promise((r) => setTimeout(r, 10))
        engine = { postMessage: (cmd) => setTimeout(() => sfModule.ccall('command', null, ['string'], [cmd], { async: /^go\b/.test(cmd) }), 0) }
      } else if (m.init.mode === 'module') {
        importScripts('./liteDrive.js')
        const text = await (await fetch(m.init.script)).text()
        const holder = {}
        // as the core worker loads its engine: the build's own worker mode hidden, its factory handed back
        new Function('onmessage', 'global', 'module', 'exports', 'define', 'document', text)(
          undefined, undefined, undefined, undefined, undefined, { currentScript: holder })
        const cfg = self.liteEngineConfig({
          instantiateWasm: (imports, done) => {
            WebAssembly.instantiate(m.init.module, imports).then((inst) => done(inst, m.init.module))
            return {}
          },
        })
        sfModule = await holder._exports(cfg)
        drive = self.makeLiteDriver(sfModule, cfg)
      } else {
        // Stockfish.js's worker mode: the .wasm's address after the '#' (its own loader reads it there)
        engine = new Worker(m.init.script + '#' + encodeURIComponent(m.init.wasmUrl))
        engine.onmessage = (ev) => onLine(ev.data)
        engine.onerror = (ev) => { if (waiting) { const w = waiting; waiting = null; w.resolve(w.lines.concat(['error ' + (ev.message || ev)])) } }
      }
      const uci = await send('uci')
      await send('isready')
      self.postMessage({ ready: true, uci, early: early.splice(0) })
    } catch (err) { self.postMessage({ ready: false, error: String(err) }) }
    return
  }
  if (m.cmds) {
    // one exchange at a time, in the order posted: a newer exchange starts only once the one before it has published (an aborted
    // one stops at its next command, so its "aborted" answer is written before the newer one runs, never during the core's read)
    queue = queue.then(async () => {
      try { publish(m.seq, 2, JSON.stringify(await runAll(m.cmds, m.seq))) } catch (err) { publish(m.seq, 3, JSON.stringify({ error: String(err && err.message || err) })) }
    })
  }
  if (m.memory) self.postMessage({ memory: true, early: early.length })
}
