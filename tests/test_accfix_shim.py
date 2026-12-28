"""ACC-FIX C1 (WEB.md "ACC-FIX"): the website's sqlite3 shim reads which columns are REAL from per-row index lists
(desktop/web/sql/sqlApi.js), not a 32-bit bit mask whose `1 << i` wraps at column 32. Run here in CPython against a stand-in
for sqlApi.js that answers in its shape (the browser's own run is checked by tools/accfix/ui_trace.mjs --expect)."""
import sqlite3 as real
import sys
import types

import pytest

from zugzwang.web import sqlite_shim as shim


class _JsList(list):
    def to_py(self, depth=-1):
        return list(self)


class FakeSqlApi:
    """sqlApi.js's shape over the stdlib's sqlite3: run() -> [cols, rows, reals per row (indexes or None), changes, last, auto]."""
    version = real.sqlite_version

    def __init__(self):
        self.dbs, self.next = {}, 1

    def open(self, _name):
        self.dbs[self.next] = real.connect(":memory:", isolation_level=None)
        self.next += 1
        return self.next - 1

    def close(self, i):
        self.dbs.pop(i).close()

    def run(self, i, sql, params):
        d = self.dbs[i]
        cur = d.execute(sql, params or ())
        rows = [list(r) for r in cur.fetchall()]
        cols = [c[0] for c in cur.description] if cur.description else []
        reals = [[j for j, v in enumerate(r) if isinstance(v, float)] or None for r in rows]
        return _JsList([cols, rows, reals, d.total_changes, cur.lastrowid or 0, 0 if d.in_transaction else 1])

    def script(self, i, sql):
        self.dbs[i].executescript(sql)

    def total(self, i):
        return self.dbs[i].total_changes

    def autocommit(self, i):
        return 0 if self.dbs[i].in_transaction else 1


@pytest.fixture
def con(monkeypatch):
    ffi = types.ModuleType("pyodide.ffi")                # Pyodide's conversions, as identity: the stand-in takes Python lists
    ffi.to_js = lambda x, **_k: x
    ffi.jsnull = None
    monkeypatch.setitem(sys.modules, "pyodide", types.ModuleType("pyodide"))
    monkeypatch.setitem(sys.modules, "pyodide.ffi", ffi)
    monkeypatch.setattr(shim, "_api", FakeSqlApi())
    c = shim.Connection("t.db")
    yield c
    c.close()


def test_a_real_past_column_32_stays_a_float(con):
    cols = ", ".join(f"c{i} REAL" for i in range(40))
    con.execute(f"CREATE TABLE t ({cols})")
    con.execute(f"INSERT INTO t VALUES ({', '.join('?' * 40)})", [float(i) for i in range(40)])
    row = con.execute("SELECT * FROM t").fetchone()
    assert [type(v) for v in row] == [float] * 40
    assert row[35] == 35.0


def test_an_integer_stays_an_integer_and_67_3_stays_67_3(con):
    con.execute("CREATE TABLE r (a INTEGER, b REAL, c TEXT)")
    con.execute("INSERT INTO r VALUES (?, ?, ?)", (67, 67.3, "x"))
    assert con.execute("SELECT a, b, c, b * 1 FROM r").fetchone() == (67, 67.3, "x", 67.3)
