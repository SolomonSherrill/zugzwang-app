#!/usr/bin/env node
/* WEB-0 C3 (WEB.md W9): the website's engine (Stockfish 18 lite, the same .js and .wasm files the browser loads, from
 * desktop/web/public/engine/) as a UCI process for python-chess, driven by the browser's own synchronous driver
 * (desktop/web/engine/liteDrive.js). One command at a time from stdin; every line the engine prints goes to stdout. */
'use strict'
const path = require('path')
const readline = require('readline')
const root = path.resolve(__dirname, '..', '..')
const dir = path.join(root, 'desktop', 'web', 'public', 'engine')
const factory = require(path.join(dir, 'stockfish-18-lite-single.js'))
const { makeDriver, engineConfig } = require(path.join(root, 'desktop', 'web', 'engine', 'liteDrive.js'))
let drv = null
const queue = []
const cfg = engineConfig({
  locateFile: (f) => path.join(dir, f.indexOf('.wasm') > -1 ? 'stockfish-18-lite-single.wasm' : 'stockfish-18-lite-single.js'),
})
function handle(line) {
  const out = drv.run(line)
  if (out.length) process.stdout.write(out.join('\n') + '\n')
  if (line.trim() === 'quit') process.exit(0)
}
const rl = readline.createInterface({ input: process.stdin })
rl.on('line', (l) => { if (!l.trim()) return; if (drv) handle(l); else queue.push(l) })
rl.on('close', () => process.exit(0))
factory()(cfg).then((sf) => { drv = makeDriver(sf, cfg); while (queue.length) handle(queue.shift()) })
