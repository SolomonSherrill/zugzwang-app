#!/usr/bin/env node
/* WEB-0b C1 (WEB.md X6): the website's full engine (Stockfish.js 18.0.8's full builds, the same .js and .wasm files the browser
 * loads, from desktop/web/public/engine/) as a UCI process for python-chess.
 *
 *   node tools/web0b/full_uci.cjs single     the single-threaded build, driven by the browser's synchronous driver
 *                                            (desktop/web/engine/liteDrive.js), one command at a time: layout (a), and each engine of (b)
 *   node tools/web0b/full_uci.cjs multi      the multi-threaded build (Node's worker threads for its pthreads), driven as the
 *                                            package's own Node loader drives it: commands in, lines out as they come: layout (c)
 *   node tools/web0b/full_uci.cjs lite       the lite single build (as tools/web0/lite_uci.cjs), for the phone page's checks
 *
 * Every line the engine prints goes to stdout. */
'use strict'
const path = require('path')
const readline = require('readline')
const root = path.resolve(__dirname, '..', '..')
const dir = process.env.WEB0B_ENGINE_DIR || path.join(root, 'desktop', 'web', 'public', 'engine')
const kind = process.argv[2] || 'single'
const base = { single: 'stockfish-18-single', multi: 'stockfish-18', lite: 'stockfish-18-lite-single' }[kind]
if (!base) { console.error('kind: single | multi | lite'); process.exit(2) }
const factory = require(path.join(dir, base + '.js'))
const { makeDriver, engineConfig } = require(path.join(root, 'desktop', 'web', 'engine', 'liteDrive.js'))
const cfg = engineConfig({ locateFile: (f) => path.join(dir, f.indexOf('.wasm') > -1 ? base + '.wasm' : base + '.js') })
// The build serves the full builds' .wasm in parts (WEB.md X4): joined here as the browser joins them, checked against the manifest
const fs = require('fs')
const manifestPath = path.join(dir, base + '.parts.json')
if (!fs.existsSync(path.join(dir, base + '.wasm')) && fs.existsSync(manifestPath)) {
  const m = JSON.parse(fs.readFileSync(manifestPath, 'utf8'))
  const whole = Buffer.concat(m.parts.map((p) => fs.readFileSync(path.join(dir, p.name))))
  const got = require('crypto').createHash('sha256').update(whole).digest('hex')
  if (got !== m.sha256) { console.error(base + '.wasm: the joined parts\' sha256 ' + got + ' is not the manifest\'s'); process.exit(3) }
  cfg.wasmBinary = whole
}
const out = (lines) => { if (lines.length) process.stdout.write(lines.join('\n') + '\n') }
const rl = readline.createInterface({ input: process.stdin })
const queue = []
let handle = null
rl.on('line', (l) => { if (!l.trim()) return; if (handle) handle(l); else queue.push(l) })
let closed = false
// stdin closed (the client gone): exit, the multi-threaded build too (its pthreads would keep the process, and the client's pipe, alive)
rl.on('close', () => { closed = true; if (handle || kind === 'multi') process.exit(0) })
factory()(cfg).then((sf) => {
  if (kind === 'multi') {
    // the lines arrive through the listener as the engine prints them (its search runs on pthreads)
    out(cfg.__lines.splice(0))
    cfg.listener = (l) => { try { process.stdout.write(String(l) + '\n') } catch (e) { /* never throw into the engine */ } }
    const ready = () => !sf._isReady || sf._isReady()
    const send = (l) => {
      if (l.trim() === 'quit') { try { sf.terminate && sf.terminate() } catch (e) {} process.exit(0) }
      setImmediate(() => sf.ccall('command', null, ['string'], [l], { async: /^go\b/.test(l) }))
    }
    const start = () => { handle = send; while (queue.length) send(queue.shift()) }
    const wait = () => (ready() ? start() : setTimeout(wait, 10))
    wait()
  } else {
    const drv = makeDriver(sf, cfg)
    handle = (l) => { out(drv.run(l)); if (l.trim() === 'quit') process.exit(0) }
    while (queue.length) handle(queue.shift())
    if (closed) process.exit(0)
  }
})
