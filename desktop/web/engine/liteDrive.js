/* WEB-0 B3 (WEB.md W5): Stockfish 18 lite (Stockfish.js 18.0.8, single-threaded WebAssembly) driven synchronously.
 *
 * The build's `go` searches in slices and yields between them through Asyncify sleeps (emscripten_sleep: a setTimeout
 * that resumes the search). Called as shipped, `command("go …")` returns after the first slice and the rest runs on the
 * event loop. Here every sleep's resume callback is captured instead of scheduled and run at once, in a loop, until no
 * sleep is pending: the whole search runs inside one call, so synchronous Python (the core's `engine.analyse`) can
 * wait for it without JSPI (which Safari lacks) and without a second worker. Shared by the browser worker and Node.
 *
 * The engine prints while it starts (before the driver exists): `engineConfig` gives the module a listener that never
 * throws (an exception thrown through the engine's print corrupts its memory: every later call fails "memory access out
 * of bounds") and keeps those lines. */
'use strict'

function engineConfig(extra) {
  const cfg = Object.assign({}, extra || {})
  cfg.__lines = []
  cfg.listener = (l) => { try { cfg.__lines.push(String(l)) } catch (e) { /* never throw into the engine */ } }
  return cfg
}

function makeDriver(sf, cfg) {
  function run(cmd) {
    cfg.__lines.length = 0
    const pending = []
    const g = globalThis
    const real = g.setTimeout
    g.setTimeout = (fn) => { pending.push(fn); return 0 }
    try {
      sf.ccall('command', null, ['string'], [cmd])
      while (pending.length) pending.shift()()
    } finally {
      g.setTimeout = real
    }
    return cfg.__lines.splice(0)
  }
  return { run, searching: () => !!(sf._isSearching && sf._isSearching()) }
}

if (typeof module !== 'undefined') module.exports = { makeDriver, engineConfig }
if (typeof self !== 'undefined') { self.makeLiteDriver = makeDriver; self.liteEngineConfig = engineConfig }
