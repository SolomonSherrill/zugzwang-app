// WEB-0 C1 (WEB.md W3): Python under Pyodide in Node. The repository is mounted at /repo (NODEFS), the pure-Python packages
// the core needs that Pyodide does not ship (python-chess 1.11.2, fsrs 6.3.3, copied from the venv) at /vendor, and a
// scratch folder at /scratch. Pyodide's own packages are loaded from the release folder given. With --engine, the website's
// lite engine is loaded through the browser's driver and exposed to Python as `js.zugzwangEngine.run`. With --sqlite <dir>
// (@sqlite.org/sqlite-wasm's dist folder), storage B: SQLite WASM (its in-memory file system) is Python's sqlite3, through
// zugzwang/web/sqlite_shim.py, installed before the Python file runs.
//
//   node tools/web0/pyodide_node.mjs <pyodide dir> <vendor dir> <scratch dir> <python file> [packages,comma,separated] [--engine]
import { createRequire } from 'node:module'
import { fileURLToPath } from 'node:url'
import path from 'node:path'
import fs from 'node:fs'
const require = createRequire(import.meta.url)
const args = process.argv.slice(2)
const withEngine = args.includes('--engine')
const si = args.indexOf('--sqlite')
const sqliteDir = si >= 0 ? args[si + 1] : null
const [pyDir, vendor, scratch, pyFile, pkgs] = args.filter((a, i) => a !== '--engine' && (si < 0 || (i !== si && i !== si + 1)))
const { loadPyodide } = require(path.join(pyDir, 'pyodide.js'))
const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..')
const t0 = Date.now()
if (withEngine) {
  const dir = path.join(repo, 'desktop', 'web', 'public', 'engine')
  const factory = require(path.join(dir, 'stockfish-18-lite-single.js'))
  const { makeDriver, engineConfig } = require(path.join(repo, 'desktop', 'web', 'engine', 'liteDrive.js'))
  const cfg = engineConfig({ locateFile: (f) => path.join(dir, f.indexOf('.wasm') > -1 ? 'stockfish-18-lite-single.wasm' : 'stockfish-18-lite-single.js') })
  const sf = await factory()(cfg)
  const drv = makeDriver(sf, cfg)
  globalThis.zugzwangEngine = { run: (c) => drv.run(c) }
}
if (sqliteDir) {
  const { default: init } = await import(path.join(sqliteDir, 'node.mjs'))
  const sqlite3 = await init({ print: () => {}, printErr: () => {} })
  const { makeSqlApi } = require(path.join(repo, 'desktop', 'web', 'sql', 'sqlApi.js'))
  globalThis.zugzwangSql = makeSqlApi(sqlite3, (name) => new sqlite3.oo1.DB(name, 'c'))
}
const py = await loadPyodide({ indexURL: pyDir + '/', stdout: (s) => console.log(s), stderr: (s) => console.error(s) })
const FS = py.FS
for (const [m, host] of [['/repo', repo], ['/vendor', vendor], ['/scratch', scratch]]) {
  FS.mkdirTree(m)
  FS.mount(FS.filesystems.NODEFS, { root: host }, m)
}
const want = (pkgs || '').split(',').filter(Boolean)
if (want.length) await py.loadPackage(want, { messageCallback: () => {} })
console.error('[pyodide ' + py.version + ' loaded in ' + (Date.now() - t0) + ' ms; packages: ' + want.join(' ') + ']')
py.runPython('import sys; sys.path[:0] = ["/repo", "/vendor"]')
if (sqliteDir) py.runPython('import js; from zugzwang.web import sqlite_shim; sqlite_shim.install(js.zugzwangSql)')
const code = fs.readFileSync(pyFile, 'utf8')
try {
  await py.runPythonAsync(code)
  process.exit(0)
} catch (e) {
  console.error(String(e))
  process.exit(1)
}
