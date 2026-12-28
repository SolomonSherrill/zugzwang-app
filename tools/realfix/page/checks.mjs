// REAL-FIX B1 (WEB.md RF1): the phone test page's checks, shared by its page (the main thread) and its worker. Known REALs written
// into SQLite WASM by every way the site writes them and read back by every way there is, each compared bit for bit with the value
// written; a tiny WebAssembly module (built here, byte by byte) that returns and takes known f64 values, so the engine is tested
// apart from SQLite. Each read is repeated (REPEAT) so the engine's faster tiers take over, as they do in a long review.
export const PAGE_VERSION = 'realfix-phone-1'
// the REALs the run names (RF1), the site's typical ones (a whole rating, a deviation, a volatility, an accuracy of 0), and extremes
export const REALS = [67.3, 84.5, 1617.5573672717453, 0.1, -0.5, 1e-7, 123456.789, 1500, 350, 0.06, 0, 100, 1 / 3, -1e300,
  5e-324, 1.7976931348623157e308, 2 ** 31 + 0.5]
export const INTS = [0, 1, -5, 2 ** 31 - 1, 2 ** 31, 2 ** 40 + 3, -(2 ** 53 - 1)]

const dv = new DataView(new ArrayBuffer(8))
export function bits(x) {
  if (typeof x === 'bigint') return 'bigint:' + x.toString()
  if (typeof x !== 'number') return typeof x + ':' + String(x).slice(0, 40)
  dv.setFloat64(0, x)
  return dv.getBigUint64(0).toString(16).padStart(16, '0')
}
export const same = (a, b) => typeof a === 'number' && typeof b === 'number' && bits(a) === bits(b)
// SQLite's text for a REAL: round-trip digits ("67.3", "1.0e-07", "4.9406564584124654e-324"), "Inf" and "-Inf" for the infinities
export function fromText(s) {
  if (s == null) return null
  if (s === 'Inf' || s === '+Inf') return Infinity
  if (s === '-Inf') return -Infinity
  return Number(s)
}

// One row of the results: where (worker, main), db (memory, opfs-sahpool, none), how it was written, how it was read, each value's
// outcome. A row passes when every value, at every repetition, read back with the bits written.
export class Rows {
  constructor(where) { this.where = where; this.rows = [] }
  add(db, write, read, results) {
    const bad = results.filter((r) => !r.ok)
    this.rows.push({ where: this.where, db, write, read, values: results.length, pass: bad.length === 0,
      reads: results.reduce((a, r) => a + (r.n || 1), 0),
      bad: bad.map((r) => ({ value: r.value, want: r.want, got: r.got, badReads: r.bad ?? 1, firstAt: r.firstAt ?? 0 })) })
  }
  skip(db, write, read, why) { this.rows.push({ where: this.where, db, write, read, skipped: String(why).slice(0, 300) }) }
}

// ---- the f64 module (no SQLite): load (memory -> f64 returned), store (an f64 argument -> memory), id (argument -> returned),
// add0 (computed in WebAssembly), viaImport (an f64 a JavaScript import returns -> memory)
const leb = (n) => { const o = []; do { let b = n & 0x7f; n >>>= 7; if (n) b |= 0x80; o.push(b) } while (n); return o }
const str = (s) => [...leb(s.length), ...[...s].map((c) => c.charCodeAt(0))]
const vec = (items) => [...leb(items.length), ...items.flat()]
const section = (id, body) => [id, ...leb(body.length), ...body]
export function f64ModuleBytes() {
  const F64 = 0x7c, I32 = 0x7f
  const types = vec([[0x60, 1, F64, 1, F64], [0x60, 1, I32, 1, F64], [0x60, 1, F64, 0], [0x60, 0, 1, F64], [0x60, 0, 0]])
  const imports = vec([[...str('env'), ...str('get'), 0x00, 3]])
  const funcs = vec([[0], [1], [2], [4], [0]])
  const mem = vec([[0x00, 1]])
  const exps = vec([[...str('id'), 0, 1], [...str('load'), 0, 2], [...str('store0'), 0, 3], [...str('viaImport'), 0, 4],
    [...str('add0'), 0, 5], [...str('mem'), 2, 0]])
  const bodies = [
    [0, 0x20, 0, 0x0b],                                   // id: local.get 0
    [0, 0x20, 0, 0x2b, 3, 0, 0x0b],                       // load: f64.load (local 0)
    [0, 0x41, 0, 0x20, 0, 0x39, 3, 0, 0x0b],              // store0: f64.store at 0
    [0, 0x41, 0, 0x10, 0, 0x39, 3, 0, 0x0b],              // viaImport: f64.store at 0 (call env.get)
    [0, 0x20, 0, 0x44, 0, 0, 0, 0, 0, 0, 0, 0, 0xa0, 0x0b], // add0: local 0 + 0.0
  ]
  const code = vec(bodies.map((b) => [...leb(b.length), ...b]))
  return new Uint8Array([0x00, 0x61, 0x73, 0x6d, 1, 0, 0, 0, ...section(1, types), ...section(2, imports), ...section(3, funcs),
    ...section(5, mem), ...section(7, exps), ...section(10, code)])
}

function repeat(value, n, readOnce) {
  let bad = 0, got = null, firstAt = -1
  for (let i = 0; i < n; i++) {
    const r = readOnce()
    if (!same(r, value)) { bad++; if (got === null) { got = bits(r); firstAt = i } }
  }
  return { value: String(value), want: bits(value), ok: bad === 0, n, bad, got, firstAt }
}

export async function runF64(rows, n) {
  const ref = { v: 0 }
  const { instance } = await WebAssembly.instantiate(f64ModuleBytes(), { env: { get: () => ref.v } })
  const x = instance.exports
  const view = () => new DataView(x.mem.buffer)
  const out = { load: [], store: [], id: [], add0: [], viaImport: [] }
  for (const v of REALS) {
    view().setFloat64(8, v, true)
    out.load.push(repeat(v, n, () => x.load(8)))
    out.store.push(repeat(v, n, () => { x.store0(v); return view().getFloat64(0, true) }))
    out.id.push(repeat(v, n, () => x.id(v)))
    out.add0.push(repeat(v + 0, n, () => x.add0(v)))
    ref.v = v
    out.viaImport.push(repeat(v, n, () => { x.viaImport(); return view().getFloat64(0, true) }))
  }
  rows.add('none', 'f64 module', 'an f64 returned to JavaScript (load)', out.load)
  rows.add('none', 'f64 module', 'an f64 argument from JavaScript (store, then memory)', out.store)
  rows.add('none', 'f64 module', 'an argument returned (id)', out.id)
  rows.add('none', 'f64 module', 'a value computed in WebAssembly (add0)', out.add0)
  rows.add('none', 'f64 module', 'an f64 a JavaScript import returns (then memory)', out.viaImport)
}

// ---- SQLite: the REALs written four ways into a REAL column, read back ten ways
const WRITES = ['bound parameter (oo1 bind, as sqlApi.js)', 'sqlite3_bind_double', 'SQL literal', 'text bound into a REAL column']
export async function runSqlite(rows, sqlite3, db, dbName, n, sqlApi) {
  const { capi, wasm } = sqlite3
  db.exec('DROP TABLE IF EXISTS rf_r; DROP TABLE IF EXISTS rf_i; CREATE TABLE rf_r (id INTEGER PRIMARY KEY, how INTEGER, k INTEGER, v REAL); ' +
    'CREATE TABLE rf_i (id INTEGER PRIMARY KEY, k INTEGER, v INTEGER)')
  REALS.forEach((v, k) => {
    db.exec({ sql: 'INSERT INTO rf_r (how, k, v) VALUES (0, ?, ?)', bind: [k, v] })
    const st = db.prepare('INSERT INTO rf_r (how, k, v) VALUES (1, ?, ?)')
    try { st.bind(1, k); capi.sqlite3_bind_double(st.pointer, 2, v); st.step() } finally { st.finalize() }
    db.exec('INSERT INTO rf_r (how, k, v) VALUES (2, ' + k + ', ' + String(v) + ')')
    db.exec({ sql: 'INSERT INTO rf_r (how, k, v) VALUES (3, ?, ?)', bind: [k, String(v)] })
  })
  INTS.forEach((v, k) => db.exec({ sql: 'INSERT INTO rf_i (k, v) VALUES (?, ?)', bind: [k, v] }))
  const ptr = wasm.ptrSizeof || 4
  const READS = [
    ['st.get([]) (sqlApi.js today)', (st) => st.get([])[0]],
    ['st.get(0)', (st) => st.get(0)],
    ['sqlite3_column_double', (st) => capi.sqlite3_column_double(st.pointer, 0)],
    ['sqlite3_column_text then Number', (st) => fromText(capi.sqlite3_column_text(st.pointer, 0))],
    ['sqlite3_value_double (the value API)', (st) => capi.sqlite3_value_double(capi.sqlite3_column_value(st.pointer, 0))],
    ['sqlite3_value_text then Number', (st) => fromText(capi.sqlite3_value_text(capi.sqlite3_column_value(st.pointer, 0)))],
    ['the value\'s 8 bytes (its Mem in WebAssembly memory)', (st) => {
      const p = Number(capi.sqlite3_column_value(st.pointer, 0))
      const m = new DataView(wasm.heap8u().buffer)
      const flags = m.getUint16(p + 8 + ptr + 4, true)
      if (flags & 0x08) return m.getFloat64(p, true)
      if (flags & 0x24) return Number(m.getBigInt64(p, true))
      return 'flags:' + flags
    }],
  ]
  const SQLREADS = [['CAST(v AS TEXT) then Number', 'CAST(v AS TEXT)'], ["printf('%!.17g') then Number", "printf('%!.17g', v)"], ['quote(v) then Number', 'quote(v)']]
  for (let how = 0; how < WRITES.length; how++) {
    for (const [name, read] of READS) {
      rows.add(dbName, WRITES[how], name, REALS.map((v, k) => {
        const st = db.prepare('SELECT v FROM rf_r WHERE how = ? AND k = ?')
        try { st.bind([how, k]); return repeat(v, n, () => { st.reset(); st.step(); return read(st) }) } finally { st.finalize() }
      }))
    }
    for (const [name, expr] of SQLREADS) {
      rows.add(dbName, WRITES[how], name, REALS.map((v, k) => {
        const st = db.prepare('SELECT ' + expr + ' FROM rf_r WHERE how = ? AND k = ?')
        try { st.bind([how, k]); return repeat(v, Math.max(1, n >> 2), () => { st.reset(); st.step(); return fromText(st.get(0)) }) } finally { st.finalize() }
      }))
    }
    if (sqlApi) {
      // the site's own reader, whichever sqlApi.js this site carries (sqlApi.reader names it): its rows as Python gets them
      rows.add(dbName, WRITES[how], 'sqlApi.run (this site\'s ' + (sqlApi.reader || 'st.get') + ')', REALS.map((v, k) =>
        repeat(v, Math.max(1, n >> 3), () => {
          const r = sqlApi.run(sqlApi.__id, 'SELECT v FROM rf_r WHERE how = ' + how + ' AND k = ' + k, null)
          const x = r[1][0][0]
          return typeof x === 'string' ? fromText(x) : x
        })))
    }
  }
  // REALs amid integer rows, as a review's rows are (move_analyses: a dozen integers, a REAL now and then): each reader reads every
  // column of 200 integer rows, then the REAL rows, again and again, so a fast tier that has only seen integers at this call meets a
  // double
  db.exec('DROP TABLE IF EXISTS rf_m; CREATE TABLE rf_m (id INTEGER PRIMARY KEY, kind INTEGER, k INTEGER, a INTEGER, b INTEGER, ' +
    'c INTEGER, d INTEGER, e INTEGER, f INTEGER, g INTEGER, h INTEGER, i INTEGER, v REAL)')
  for (let r = 0; r < 200; r++) {
    db.exec({ sql: 'INSERT INTO rf_m (kind, k, a, b, c, d, e, f, g, h, i, v) VALUES (0, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)',
      bind: [r, r, -r, r * 7, 1000 + r, r % 3, 65536 + r, 0x7fffffff - r, r * r, 42] })
  }
  REALS.forEach((v, k) => db.exec({ sql: 'INSERT INTO rf_m (kind, k, a, b, c, d, e, f, g, h, i, v) VALUES (1, ?, 1, 2, 3, 4, 5, 6, 7, 8, 9, ?)', bind: [k, v] }))
  const rounds = Math.max(4, (n / 25) | 0)
  const mixed = (readRow) => {
    const res = REALS.map((v) => ({ value: String(v), want: bits(v), ok: true, n: 0, bad: 0, got: null, firstAt: -1 }))
    const st = db.prepare('SELECT * FROM rf_m ORDER BY kind, k')
    try {
      for (let r = 0; r < rounds; r++) {
        st.reset()
        while (st.step()) {
          const row = readRow(st)
          if (row[1] !== 1) continue
          const o = res[row[2]]
          o.n++
          if (!same(row[12], REALS[row[2]])) { o.bad++; o.ok = false; if (o.got === null) { o.got = bits(row[12]); o.firstAt = r } }
        }
      }
    } finally { st.finalize() }
    return res
  }
  const FLOAT = capi.SQLITE_FLOAT
  rows.add(dbName, 'bound parameter, amid integer rows', 'st.get([]) (sqlApi.js today)', mixed((st) => st.get([])))
  rows.add(dbName, 'bound parameter, amid integer rows', 'sqlite3_column_text for REAL columns, st.get(i) for the rest', mixed((st) => {
    const out = []
    for (let i = 0; i < 13; i++) out.push(capi.sqlite3_column_type(st.pointer, i) === FLOAT ? fromText(capi.sqlite3_column_text(st.pointer, i)) : st.get(i))
    return out
  }))
  if (sqlApi) {
    const res = REALS.map((v) => ({ value: String(v), want: bits(v), ok: true, n: 0, bad: 0, got: null, firstAt: -1 }))
    for (let r = 0; r < Math.max(2, rounds >> 2); r++) {
      const got = sqlApi.run(sqlApi.__id, 'SELECT * FROM rf_m ORDER BY kind, k', null)[1]
      for (const row of got) {
        if (row[1] !== 1) continue
        const o = res[row[2]]
        const x = typeof row[12] === 'string' ? fromText(row[12]) : row[12]
        o.n++
        if (!same(x, REALS[row[2]])) { o.bad++; o.ok = false; if (o.got === null) { o.got = bits(x); o.firstAt = r } }
      }
    }
    rows.add(dbName, 'bound parameter, amid integer rows', 'sqlApi.run (this site\'s ' + (sqlApi.reader || 'st.get') + ')', res)
  }
  // integers: written bound, read three ways
  const ints = (read) => INTS.map((v, k) => {
    const st = db.prepare('SELECT v FROM rf_i WHERE k = ?')
    try { st.bind([k]); return repeat(v, n >> 2 || 1, () => { st.reset(); st.step(); return read(st) }) } finally { st.finalize() }
  })
  rows.add(dbName, 'an INTEGER, bound', 'st.get([]) (sqlApi.js today)', ints((st) => st.get([])[0]))
  rows.add(dbName, 'an INTEGER, bound', 'sqlite3_column_int64 then Number', ints((st) => Number(capi.sqlite3_column_int64(st.pointer, 0))))
  rows.add(dbName, 'an INTEGER, bound', 'sqlite3_column_text then Number', ints((st) => fromText(capi.sqlite3_column_text(st.pointer, 0))))
}

export function deviceLine(nav, scr) {
  const ua = nav.userAgent || ''
  const ios = /OS (\d+)_(\d+)(?:_(\d+))? like Mac OS X/.exec(ua)
  const device = /iPhone/.test(ua) ? 'iPhone' : /iPad/.test(ua) ? 'iPad' : /Android/.test(ua) ? 'Android' : /Macintosh/.test(ua) ? (nav.maxTouchPoints > 1 ? 'iPad (desktop mode)' : 'Mac') : /Windows/.test(ua) ? 'Windows' : /Linux/.test(ua) ? 'Linux' : 'unknown'
  const browser = /CriOS\/([\d.]+)/.exec(ua) ? 'Chrome (iOS) ' + /CriOS\/([\d.]+)/.exec(ua)[1]
    : /FxiOS\/([\d.]+)/.exec(ua) ? 'Firefox (iOS) ' + /FxiOS\/([\d.]+)/.exec(ua)[1]
    : /EdgiOS\/([\d.]+)/.exec(ua) ? 'Edge (iOS) ' + /EdgiOS\/([\d.]+)/.exec(ua)[1]
    : /Edg\/([\d.]+)/.exec(ua) ? 'Edge ' + /Edg\/([\d.]+)/.exec(ua)[1]
    : /Chrome\/([\d.]+)/.exec(ua) ? 'Chromium ' + /Chrome\/([\d.]+)/.exec(ua)[1]
    : /Version\/([\d.]+).*Safari/.exec(ua) ? 'Safari ' + /Version\/([\d.]+)/.exec(ua)[1] + ' (or Brave, which says the same)'
    : /AppleWebKit\/([\d.]+)/.exec(ua) ? 'WebKit ' + /AppleWebKit\/([\d.]+)/.exec(ua)[1] : 'unknown'
  return { device, os: ios ? 'iOS ' + ios[1] + '.' + ios[2] + (ios[3] ? '.' + ios[3] : '') : (/Mac OS X ([\d_]+)/.exec(ua)?.[1]?.replace(/_/g, '.') ? 'macOS ' + /Mac OS X ([\d_]+)/.exec(ua)[1].replace(/_/g, '.') : ''),
    browser, ua, screen: scr ? scr.width + ' x ' + scr.height + ' @' + (globalThis.devicePixelRatio || 1) : '' }
}
