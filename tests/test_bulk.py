"""POLISH-1 D: core/bulk.fetch_rows returns what fetchall does, in one SQLite step."""
import sqlite3

from zugzwang.core.bulk import fetch_rows


def _db():
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE t (id INTEGER, name TEXT, x REAL, b BLOB)")
    rows = [(i, None if i % 7 == 0 else f'n"{i}\n\t{chr(0x1F600)}', i / 3 if i % 5 else None, None) for i in range(1, 400)]
    c.executemany("INSERT INTO t VALUES (?, ?, ?, ?)", rows)
    return c, rows


def test_the_same_rows_and_values_as_fetchall():
    c, rows = _db()
    got = fetch_rows(c, "SELECT id, name, x FROM t WHERE id > ?", (10,), order_by='"id" DESC')
    want = [list(r) for r in c.execute("SELECT id, name, x FROM t WHERE id > ? ORDER BY id DESC", (10,))]
    assert got == want
    assert all(type(a) is type(b) for g, w in zip(got, want) for a, b in zip(g, w))   # floats exact, ints stay ints


def test_an_expression_column_and_no_rows():
    c, _ = _db()
    assert fetch_rows(c, "SELECT id, x IS NOT NULL FROM t WHERE id = 5") == [[5, 0]]
    assert fetch_rows(c, "SELECT id FROM t WHERE id < 0") == []


def test_a_repeated_column_keeps_both_values():
    c, _ = _db()
    # SQLite names the second one "id:1" in the subquery, so both come back
    assert fetch_rows(c, "SELECT id, id * 2 AS id FROM t WHERE id = 3") == [[3, 6]]
