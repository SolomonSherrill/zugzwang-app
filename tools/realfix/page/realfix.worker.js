// REAL-FIX B1 (WEB.md RF1): the phone test page's worker, set up as the site's core worker is (core.worker.js): a module worker, the
// site's own SQLite WASM build (../sqlite/), its opfs-sahpool VFS (in a pool of its own, '/realfix-sah', removed at the end, never
// the app's library) and an in-memory database, the site's sqlApi.js, Pyodide and the site's Python (../py/app.zip) with the shim
// (zugzwang/web/sqlite_shim.py) as Python's sqlite3. Nothing leaves this browser; neither the app's library nor its engine is used.
import { REALS, INTS, Rows, runF64, runSqlite, bits } from './checks.mjs'
const params = new URLSearchParams(self.location.search)
const B = params.get('b') || ''
const fresh = (u) => B ? u + (u.includes('?') ? '&' : '?') + 'b=' + encodeURIComponent(B) : u
const N = Number(params.get('n')) || 2000
const post = (m) => self.postMessage(m)
const step = (s) => post({ step: s })
const rows = new Rows('worker')
const info = { isolated: !!self.crossOriginIsolated }

async function main() {
  const t0 = performance.now()
  step('the f64 module')
  await runF64(rows, N * 5)
  step('SQLite WASM')
  self.sqlite3ApiConfig = { disable: { vfs: { opfs: true, 'opfs-vfs': true, 'opfs-wl': true } } }
  const { default: init } = await import(fresh('../sqlite/index.mjs'))
  await import(fresh('../sqlite/sqlApi.js'))
  const sqlite3 = await init({ print: () => {}, printErr: () => {} })
  info.sqlite = sqlite3.capi.sqlite3_libversion()
  // the sqlApi.js run() reads capi.sqlite3_changes(d) etc. with d the object openDb returned: give it the DB itself
  const apiOn = (db) => { const api = self.makeSqlApi(sqlite3, () => db); api.__id = api.open('x'); return api }
  const mem = new sqlite3.oo1.DB(':memory:', 'c')
  step('SQLite, in memory')
  await runSqlite(rows, sqlite3, mem, 'memory', N, apiOn(mem))
  let pool = null, pdb = null
  try {
    step('SQLite, opfs-sahpool')
    pool = await sqlite3.installOpfsSAHPoolVfs({ name: 'realfix-sah', directory: '/realfix-sah', initialCapacity: 4, clearOnInit: true })
    pdb = new pool.OpfsSAHPoolDb('/realfix-test.db')
    await runSqlite(rows, sqlite3, pdb, 'opfs-sahpool', N, apiOn(pdb))
  } catch (e) {
    rows.skip('opfs-sahpool', '-', '-', 'opfs-sahpool not available here: ' + (e && e.message || e))
  }
  step('Python (Pyodide) and the shim')
  try {
    const { loadPyodide } = await import('../pyodide/pyodide.mjs')
    const py = await loadPyodide({ indexURL: '../pyodide/' })
    info.pyodide = py.version
    const zip = await (await fetch(fresh('../py/app.zip'))).arrayBuffer()
    py.unpackArchive(zip, 'zip', { extractDir: '/app' })
    await bridge(py)
    self.realfixMemApi = apiOn(mem)
    self.realfixPoolApi = pdb ? apiOn(pdb) : null
    await shim(py, 'memory', 'realfixMemApi')
    if (pdb) await shim(py, 'opfs-sahpool', 'realfixPoolApi')
    info.reader = self.realfixMemApi.reader || 'st.get (sqlApi.js before REAL-FIX)'
  } catch (e) {
    rows.skip('-', 'Pyodide', '-', 'Python did not load: ' + (e && e.stack || e))
  }
  try { pdb?.close(); await pool?.removeVfs() } catch { /* the test pool's folder; the next run clears it */ }
  info.workerMs = Math.round(performance.now() - t0)
  post({ done: true, rows: rows.rows, info })
}

// the Pyodide bridge alone: a JavaScript number made a Python float (a call's argument, an array's to_py), a Python float made a
// JavaScript number; Python checks the bits against the value parsed from its text (struct), JavaScript against its own
async function bridge(py) {
  py.runPython(String.raw`
import struct
def rf_bits(x):
    return struct.pack('>d', float(x)).hex() if isinstance(x, (int, float)) else type(x).__name__
def rf_check(x, s):
    return rf_bits(x) == struct.pack('>d', float(s)).hex(), rf_bits(x)
def rf_back(s):
    return float(s)
`)
  const check = py.globals.get('rf_check'), back = py.globals.get('rf_back')
  const arg = [], arr = [], ret = []
  const n = Math.max(1, N >> 3)
  for (const v of REALS) {
    let bad = 0, got = null
    for (let i = 0; i < n; i++) { const r = check(v, String(v)).toJs(); if (!r[0]) { bad++; got ??= r[1] } }
    arg.push({ value: String(v), want: bits(v), ok: bad === 0, n, bad, got })
    let rb = 0, rg = null
    for (let i = 0; i < n; i++) { const x = back(String(v)); if (bits(x) !== bits(v)) { rb++; rg ??= bits(x) } }
    ret.push({ value: String(v), want: bits(v), ok: rb === 0, n, bad: rb, got: rg })
  }
  py.globals.set('rf_vals', REALS)
  py.globals.set('rf_strs', REALS.map(String))
  const got = py.runPython('[rf_check(x, s) for x, s in zip(rf_vals.to_py(), rf_strs.to_py())]').toJs()
  got.forEach((r, i) => arr.push({ value: String(REALS[i]), want: bits(REALS[i]), ok: !!r[0], n: 1, bad: r[0] ? 0 : 1, got: r[0] ? null : r[1] }))
  rows.add('none', 'Pyodide bridge', 'a JavaScript number as a Python argument', arg)
  rows.add('none', 'Pyodide bridge', 'a JavaScript array to_py', arr)
  rows.add('none', 'Pyodide bridge', 'a Python float returned to JavaScript', ret)
}

// the shim (zugzwang/web/sqlite_shim.py) as the site runs it: Python's sqlite3 over this site's sqlApi.js
async function shim(py, dbName, apiName) {
  py.globals.set('rf_vals', REALS)
  py.globals.set('rf_strs', REALS.map(String))
  py.globals.set('rf_ints', INTS)
  py.globals.set('rf_n', Math.max(1, N >> 4))
  py.globals.set('rf_api', apiName)
  const out = py.runPython(String.raw`
import json, struct, sys, js
sys.path[:0] = ['/app']
from zugzwang.web import sqlite_shim
sqlite_shim.install(getattr(js, rf_api))
import sqlite3
con = sqlite3.connect('/rf-shim-' + rf_api + '.db')
con.execute('DROP TABLE IF EXISTS rf_s')
con.execute('CREATE TABLE rf_s (how INTEGER, k INTEGER, v REAL, i INTEGER)')
vals = [float(s) for s in rf_strs.to_py()]
for k, v in enumerate(vals):
    con.execute('INSERT INTO rf_s VALUES (0, ?, ?, NULL)', (k, v))
    con.execute('INSERT INTO rf_s VALUES (1, %d, %s, NULL)' % (k, repr(v)))
con.executemany('INSERT INTO rf_s VALUES (2, ?, ?, NULL)', list(enumerate(vals)))
for k, i in enumerate(rf_ints.to_py()):
    con.execute('INSERT INTO rf_s VALUES (3, ?, NULL, ?)', (k, int(i)))
con.commit()
hx = lambda x: struct.pack('>d', x).hex() if isinstance(x, float) else type(x).__name__ + ':' + str(x)[:40]
res = []
for how, name in [(0, 'bound parameter (the shim)'), (1, 'SQL literal (the shim)'), (2, 'executemany (the shim)')]:
    for rname, sql in [('fetchall (the shim, as the core reads)', 'SELECT v FROM rf_s WHERE how = ? ORDER BY k'),
                       ('CAST(v AS TEXT) then float() (the shim)', 'SELECT CAST(v AS TEXT) FROM rf_s WHERE how = ? ORDER BY k')]:
        bad = [0] * len(vals); got = [None] * len(vals)
        for _ in range(rf_n):
            for k, (r,) in enumerate(con.execute(sql, (how,)).fetchall()):
                x = float(r) if isinstance(r, str) else r
                if not isinstance(x, float) or hx(x) != hx(vals[k]):
                    bad[k] += 1
                    got[k] = got[k] or (r if isinstance(r, str) else hx(r))
        res.append([name, rname, [[rf_strs.to_py()[k], hx(v), bad[k] == 0, rf_n, bad[k], got[k]] for k, v in enumerate(vals)]])
ints = rf_ints.to_py()
bad = [0] * len(ints); got = [None] * len(ints)
for _ in range(rf_n):
    for k, (r,) in enumerate(con.execute('SELECT i FROM rf_s WHERE how = 3 ORDER BY k').fetchall()):
        if type(r) is not int or r != int(ints[k]):
            bad[k] += 1; got[k] = got[k] or (type(r).__name__ + ':' + str(r))
res.append(['an INTEGER, bound (the shim)', 'fetchall (the shim, as the core reads)', [[str(int(i)), 'int:' + str(int(i)), bad[k] == 0, rf_n, bad[k], got[k]] for k, i in enumerate(ints)]])
con.execute('DROP TABLE IF EXISTS rf_ms')
con.execute('CREATE TABLE rf_ms (kind INTEGER, k INTEGER, a INTEGER, b INTEGER, c INTEGER, d INTEGER, e INTEGER, f INTEGER, v REAL)')
con.executemany('INSERT INTO rf_ms VALUES (0, ?, ?, ?, ?, ?, ?, ?, NULL)', [(r, r, -r, 1000 + r, 65536 + r, 0x7fffffff - r, r * r) for r in range(200)])
con.executemany('INSERT INTO rf_ms VALUES (1, ?, 1, 2, 3, 4, 5, 6, ?)', list(enumerate(vals)))
con.commit()
bad = [0] * len(vals); got = [None] * len(vals); nn = [0] * len(vals)
for _ in range(rf_n * 2):
    for row in con.execute('SELECT * FROM rf_ms ORDER BY kind, k').fetchall():
        if row[0] != 1:
            continue
        k = row[1]; x = row[8]; nn[k] += 1
        if not isinstance(x, float) or hx(x) != hx(vals[k]):
            bad[k] += 1; got[k] = got[k] or hx(x)
res.append(['bound parameter, amid integer rows (the shim)', 'fetchall (the shim, as the core reads)', [[rf_strs.to_py()[k], hx(v), bad[k] == 0, nn[k], bad[k], got[k]] for k, v in enumerate(vals)]])
con.close()
json.dumps(res)
`)
  for (const [w, r, vals] of JSON.parse(out)) {
    rows.add(dbName, w, r, vals.map(([value, want, ok, n, bad, got]) => ({ value, want, ok, n, bad, got })))
  }
}

main().catch((e) => post({ done: true, rows: rows.rows, info, error: String(e && e.stack || e) }))
