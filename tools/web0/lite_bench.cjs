#!/usr/bin/env node
/* WEB-0 W1: the lite engine's identity in Node on this machine: the files' sha256, its `id name`, and a bench. This build
 * answers `bench` with nothing (Stockfish.js leaves it out; measured 2026-12-11), so the bench is the web core's own
 * (sidecar/web_entry.py web_web_bench): three fixed positions at depth 16, fresh hash each, nodes summed: the same figure the
 * browsers report, so a browser's count is checked against Node's. Prints JSON. */
'use strict'
const path = require('path')
const fs = require('fs')
const crypto = require('crypto')
const root = path.resolve(__dirname, '..', '..')
const dir = path.join(root, 'desktop', 'web', 'public', 'engine')
const factory = require(path.join(dir, 'stockfish-18-lite-single.js'))
const { makeDriver, engineConfig } = require(path.join(root, 'desktop', 'web', 'engine', 'liteDrive.js'))
const err = []
const cfg = engineConfig({
  locateFile: (f) => path.join(dir, f.indexOf('.wasm') > -1 ? 'stockfish-18-lite-single.wasm' : 'stockfish-18-lite-single.js'),
  printErr: (l) => { try { err.push(String(l)) } catch (e) { /* never throw into the engine */ } },
})
const sha = (f) => crypto.createHash('sha256').update(fs.readFileSync(path.join(dir, f))).digest('hex')
factory()(cfg).then((sf) => {
  const drv = makeDriver(sf, cfg)
  const id = drv.run('uci').filter((l) => /^id name|EvalFile/.test(l))
  const fens = ['rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1', 'r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4',
    'r2q1rk1/pp2bppp/2n1pn2/3p4/2PP4/2N1PN2/PP3PPP/R2QKB1R w KQ - 0 9']
  const benchOut = drv.run('bench')
  let nodes = 0
  const t0 = Date.now()
  for (const fen of fens) {
    drv.run('ucinewgame'); drv.run('isready'); drv.run('position fen ' + fen)
    const out = drv.run('go depth 16')
    const info = out.filter((l) => / nodes /.test(l)).pop() || ''
    nodes += Number((info.match(/ nodes (\d+)/) || [0, 0])[1])
  }
  const ms = Date.now() - t0
  const all = benchOut.concat(err)
  console.log(JSON.stringify({
    id, files: { 'stockfish-18-lite-single.js': sha('stockfish-18-lite-single.js'), 'stockfish-18-lite-single.wasm': sha('stockfish-18-lite-single.wasm') },
    bench_command_lines: all.length,
    web_bench: { positions: fens.length, depth: 16, nodes, ms, nps: Math.round(nodes / (ms / 1000)) },
    node: process.version, when: new Date().toISOString(),
  }, null, 1))
  process.exit(0)
})
