// WEB-0 B4, storage B (WEB.md W6): SQLite WASM (the official build, @sqlite.org/sqlite-wasm) reached from Python's sqlite3
// shim (zugzwang/web/sqlite_shim.py) through one synchronous call per statement. Plain script: Node requires it, the core
// worker imports it (it then sets self.makeSqlApi).
//
// makeSqlApi(sqlite3, openDb) -> { version, reader, open(name) -> id, close(id), run(id, sql, params) -> [columns, rows, floats,
//   changes, lastRowId, autocommit], script(id, sql), total(id), autocommit(id) }
// A statement runs to its end in run(): every row comes back at once (the core's results are small), with, per row, the
// indexes of the columns that are REAL (a JS number loses the difference between 3.0 and 3), or null when none is. Errors are
// thrown as they are (an SQLite3Error with its resultCode). ACC-FIX C1: the indexes replace a 32-bit bit mask, whose `1 << i`
// wraps at column 32 (B2 measured the widest result at 24 columns, so none wrapped yet).
// REAL-FIX C1 (WEB.md RF3): a REAL column comes back as SQLite's own text for it (sqlite3_column_text: round-trip digits, "67.3",
// "1.0e-07", "Inf"), which the shim parses with Python's float(). No double crosses from WebAssembly into JavaScript or from
// JavaScript into Python on the way: his iPhone read a stored 67.3 back as 0x33333333 (its low 32 bits, as a whole number) somewhere on
// the f64 path (sqlite3_column_double's return, st.get's JavaScript, or the number's way into Python); a string cannot be read
// as half of a double. Every other column is read as before (st.get(i)).
function makeSqlApi(sqlite3, openDb) {
  const capi = sqlite3.capi
  const dbs = new Map()
  let next = 1
  const FLOAT = capi.SQLITE_FLOAT
  function db(id) {
    const d = dbs.get(id)
    if (!d) throw new Error('sqlite shim: no connection ' + id)
    return d
  }
  return {
    version: capi.sqlite3_libversion(),
    // REAL-FIX: how a REAL is read (the decimals test page, /realfix/, names it)
    reader: 'sqlite3_column_text (REAL-FIX)',
    open(name) {
      const d = openDb(name)
      const id = next++
      dbs.set(id, d)
      return id
    },
    close(id) {
      const d = dbs.get(id)
      if (d) { d.close(); dbs.delete(id) }
    },
    run(id, sql, params) {
      const d = db(id)
      const st = d.prepare(sql)
      try {
        if (params != null && st.parameterCount) st.bind(params)
        const n = st.columnCount
        const cols = n ? st.getColumnNames([]) : []
        const rows = []
        const floats = []
        while (st.step()) {
          const row = new Array(n)
          let reals = null
          for (let i = 0; i < n; i++) {
            if (capi.sqlite3_column_type(st, i) === FLOAT) {
              row[i] = capi.sqlite3_column_text(st, i);
              (reals ??= []).push(i)
            } else {
              row[i] = st.get(i)
            }
          }
          rows.push(row)
          floats.push(reals)
        }
        return [cols, rows, floats, capi.sqlite3_changes(d), Number(capi.sqlite3_last_insert_rowid(d)), capi.sqlite3_get_autocommit(d)]
      } finally {
        st.finalize()
      }
    },
    script(id, sql) { db(id).exec(sql) },
    total(id) { return capi.sqlite3_total_changes(db(id)) },
    autocommit(id) { return capi.sqlite3_get_autocommit(db(id)) },
  }
}
if (typeof module !== 'undefined' && module.exports) module.exports = { makeSqlApi }
if (typeof self !== 'undefined') self.makeSqlApi = makeSqlApi
