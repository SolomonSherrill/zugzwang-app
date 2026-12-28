"""WEB-0 B4, storage B (WEB.md W6): Python's sqlite3 module over SQLite WASM, for the website's core worker.

`install(api)` puts this module in `sys.modules["sqlite3"]`, so the core (`Database` and everything else that imports
sqlite3) runs unchanged on the browser's SQLite WASM build (3.55, OPFS through its SAH pool) instead of the SQLite compiled
into Pyodide (3.39, on IDBFS: storage A). *api* is the worker's `makeSqlApi(...)` (`desktop/web/sql/sqlApi.js`): one
synchronous call runs one statement to its end.

What the core uses of sqlite3, and so what this covers: `connect` (a path, `file:` URIs with `mode=ro`, isolation_level None
or the default), `Connection` (execute, executemany, executescript, cursor, commit, rollback, close, row_factory,
total_changes, in_transaction, the context manager), `Cursor` (fetchone/many/all, iteration, description, lastrowid,
rowcount), `Row`, the exception classes. The default isolation level begins a transaction before INSERT, UPDATE, DELETE and
REPLACE, as Python's legacy mode does. Not covered: `backup`, `create_function`, adapters (registered and ignored).

Database names: SQLite WASM's file systems are flat, so a path becomes one name (`/` and `\\` to `_`), also in ATTACH.
"""
from __future__ import annotations

import re
import sys
from typing import Any, Iterable

apilevel = "2.0"
threadsafety = 1
paramstyle = "qmark"
PARSE_DECLTYPES = 1
PARSE_COLNAMES = 2
SQLITE_OK = 0
version = "2.6.0"
sqlite_version = "0"
sqlite_version_info = (0, 0, 0)
Binary = memoryview
_api = None


class Warning(Exception):  # noqa: A001
    pass


class Error(Exception):
    sqlite_errorcode = None
    sqlite_errorname = None


class InterfaceError(Error):
    pass


class DatabaseError(Error):
    pass


class DataError(DatabaseError):
    pass


class OperationalError(DatabaseError):
    pass


class IntegrityError(DatabaseError):
    pass


class InternalError(DatabaseError):
    pass


class ProgrammingError(DatabaseError):
    pass


class NotSupportedError(DatabaseError):
    pass


def register_adapter(*_a, **_k) -> None:
    pass


def register_converter(*_a, **_k) -> None:
    pass


def complete_statement(sql: str) -> bool:
    return sql.rstrip().endswith(";")


def install(api) -> None:
    """Make this module the process's sqlite3 (before anything imports the real one)."""
    global _api, sqlite_version, sqlite_version_info
    _api = api
    sqlite_version = str(api.version)
    sqlite_version_info = tuple(int(x) for x in sqlite_version.split(".")[:3])
    sys.modules["sqlite3"] = sys.modules[__name__]


def vfs_name(path: str) -> str:
    if path in (":memory:", ""):
        return path
    return "/" + re.sub(r"[\\/]+", "_", str(path)).strip("_")


class Row:
    __slots__ = ("_cols", "_vals", "_index")

    def __init__(self, cursor, values):
        self._cols = cursor._cols
        self._index = cursor._index
        self._vals = tuple(values)

    def keys(self) -> list[str]:
        return list(self._cols)

    def __getitem__(self, k):
        if isinstance(k, str):
            i = self._index.get(k.lower())
            if i is None:
                raise IndexError("No item with that key")
            return self._vals[i]
        return self._vals[k]

    def __len__(self) -> int:
        return len(self._vals)

    def __iter__(self):
        return iter(self._vals)

    def __eq__(self, other) -> bool:
        return isinstance(other, Row) and self._cols == other._cols and self._vals == other._vals

    def __hash__(self) -> int:
        return hash((tuple(self._cols), self._vals))

    def __repr__(self) -> str:
        return f"<Row {dict(zip(self._cols, self._vals))!r}>"


_DML = re.compile(r"^\s*(?:--[^\n]*\n\s*|/\*.*?\*/\s*)*(INSERT|UPDATE|DELETE|REPLACE)\b", re.I | re.S)
_ATTACH = re.compile(r"^\s*ATTACH\b", re.I)


def _to_js_params(params):
    from pyodide.ffi import to_js, jsnull
    if params is None:
        return None
    if isinstance(params, dict):
        conv = {(":" + k): _js_value(v, jsnull) for k, v in params.items()}
        from js import Object
        return to_js(conv, dict_converter=Object.fromEntries)
    if isinstance(params, (str, bytes)) or not hasattr(params, "__iter__"):
        raise ProgrammingError("parameters are of unsupported type")
    return to_js([_js_value(v, jsnull) for v in params])


def _js_value(v, jsnull):
    if v is None or type(v).__name__ in ("JsNull", "JsUndefined") or v is jsnull:
        return jsnull
    if hasattr(v, "to_py") and not isinstance(v, (bytes, str)):       # a JS value that reached Python unconverted
        return _js_value(v.to_py(), jsnull)
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, (bytes, bytearray, memoryview)):
        from pyodide.ffi import to_js
        return to_js(bytes(v))
    if isinstance(v, (int, float, str)):
        return v
    raise ProgrammingError(f"Error binding parameter: type {type(v).__name__!r} is not supported")


def _py_value(v, is_float: bool):
    if v is None or type(v).__name__ in ("JsNull", "JsUndefined"):      # SQL NULL comes back as JS null
        return None
    if is_float:
        # REAL-FIX C1 (WEB.md RF3): SQLite's text for the REAL (sqlApi.js), parsed here: round-trip digits, "Inf" and "-Inf";
        # a number (sqlApi.js before REAL-FIX) is taken as it is
        return _real_from_text(v) if isinstance(v, str) else float(v)
    if isinstance(v, memoryview):
        return bytes(v)
    if hasattr(v, "to_py"):                     # a Uint8Array (a BLOB)
        return bytes(v.to_py())
    if isinstance(v, float) and v.is_integer():  # an INTEGER past 2^31 can come back as a JS number
        return int(v)
    return v


def _real_from_text(s: str) -> float:
    """A REAL as SQLite prints it (sqlite3_column_text: "67.3", "1.0e-07", "4.9406564584124654e-324", "Inf", "-Inf") as the same
    double. Anything else is not a REAL's text: raised, never guessed."""
    try:
        return float(s)
    except ValueError:
        raise DataError(f"a REAL value came back as text that is not a number ({s[:40]!r})") from None


def _raise(exc) -> None:
    code = None
    try:
        code = int(exc.js_error.resultCode)
    except Exception:
        pass
    msg = str(getattr(exc, "message", None) or exc)
    msg = re.sub(r"^(SQLite3Error|Error):\s*", "", msg)
    msg = re.sub(r"^SQLITE_[A-Z_]+:\s*(sqlite3 result code \d+:\s*)?", "", msg)
    base = (code or 0) & 0xFF
    cls = IntegrityError if base == 19 else (ProgrammingError if base == 21 else OperationalError)
    err = cls(msg)
    err.sqlite_errorcode = code
    raise err from None


class Cursor:
    arraysize = 1

    def __init__(self, conn: "Connection") -> None:
        self.connection = conn
        self.row_factory = None
        self._rows: list = []
        self._pos = 0
        self._cols: list[str] = []
        self._index: dict[str, int] = {}
        self.description = None
        self.lastrowid = None
        self.rowcount = -1
        self._closed = False

    def _run(self, sql: str, params) -> int:
        conn = self.connection
        conn._check()
        if conn.isolation_level is not None and _DML.match(sql) and conn._api.autocommit(conn._id):
            conn._exec("BEGIN " + conn.isolation_level if conn.isolation_level else "BEGIN", None)
        if _ATTACH.match(sql) and isinstance(params, (list, tuple)) and params and isinstance(params[0], str):
            params = (vfs_name(params[0]), *params[1:])
        out = conn._exec(sql, params)
        cols, rows, floats, changes, last, _auto = out
        self._cols = list(cols)
        self._index = {c.lower(): i for i, c in reversed(list(enumerate(self._cols)))}
        self.description = tuple((c, None, None, None, None, None, None) for c in self._cols) if self._cols else None
        rf = self.row_factory if self.row_factory is not None else conn.row_factory
        res = []
        for vals, reals in zip(rows, floats):
            # ACC-FIX C1: the REAL columns' indexes (sqlApi.js), None when the row has none
            reals = frozenset(reals) if reals else ()
            vals = [_py_value(v, i in reals) for i, v in enumerate(vals)]
            res.append(rf(self, vals) if rf is not None else tuple(vals))
        self._rows, self._pos = res, 0
        m = _DML.match(sql)
        if m:
            if m.group(1).upper() in ("INSERT", "REPLACE"):
                self.lastrowid = last
            return changes
        return -1

    def execute(self, sql: str, parameters: Any = ()) -> "Cursor":
        self.rowcount = self._run(sql, parameters)
        return self

    def executemany(self, sql: str, seq: Iterable) -> "Cursor":
        total = 0
        for p in seq:
            n = self._run(sql, p)
            total += max(0, n)
        self.rowcount = total if _DML.match(sql) else -1
        self._rows, self._pos = [], 0
        return self

    def executescript(self, sql: str) -> "Cursor":
        self.connection.executescript(sql)
        return self

    def fetchone(self):
        if self._pos >= len(self._rows):
            return None
        r = self._rows[self._pos]
        self._pos += 1
        return r

    def fetchmany(self, size: int | None = None) -> list:
        n = self.arraysize if size is None else size
        out = self._rows[self._pos:self._pos + n]
        self._pos += len(out)
        return out

    def fetchall(self) -> list:
        out = self._rows[self._pos:]
        self._pos = len(self._rows)
        return out

    def __iter__(self):
        while True:
            r = self.fetchone()
            if r is None:
                return
            yield r

    def close(self) -> None:
        self._closed = True
        self._rows = []

    def setinputsizes(self, *_a) -> None:
        pass

    def setoutputsize(self, *_a) -> None:
        pass


class Connection:
    def __init__(self, database, timeout: float = 5.0, detect_types: int = 0, isolation_level: str | None = "",
                 check_same_thread: bool = True, factory=None, cached_statements: int = 128, uri: bool = False,
                 **_kw) -> None:
        if _api is None:
            raise OperationalError("the sqlite shim is not installed")
        self._api = _api
        name = str(database)
        readonly = False
        if uri and name.startswith("file:"):
            from urllib.parse import unquote, urlsplit, parse_qs
            parts = urlsplit(name)
            readonly = parse_qs(parts.query).get("mode", [""])[0] == "ro"
            name = unquote(parts.path)
        self._name = vfs_name(name)
        try:
            self._id = self._api.open(self._name)
        except Exception as exc:  # noqa: BLE001
            _raise(exc)
        self.isolation_level = isolation_level
        self.row_factory = None
        self.text_factory = str
        self._closed = False
        if readonly:
            self._exec("PRAGMA query_only = 1", None)

    def _check(self) -> None:
        if self._closed:
            raise ProgrammingError("Cannot operate on a closed database.")

    def _exec(self, sql: str, params):
        try:
            res = self._api.run(self._id, sql, _to_js_params(params) if params not in (None, ()) else None)
        except Exception as exc:  # noqa: BLE001 -- a JsException from SQLite WASM
            _raise(exc)
        out = res.to_py(depth=1)
        cols = list(out[0].to_py()) if hasattr(out[0], "to_py") else list(out[0])
        rows = out[1].to_py(depth=2) if hasattr(out[1], "to_py") else out[1]
        floats = out[2].to_py() if hasattr(out[2], "to_py") else list(out[2])
        floats = [list(f.to_py()) if hasattr(f, "to_py") else f for f in floats]
        return cols, rows, floats, int(out[3]), int(out[4]), int(out[5])

    def cursor(self, factory=None) -> Cursor:
        self._check()
        return (factory or Cursor)(self)

    def execute(self, sql: str, parameters: Any = ()) -> Cursor:
        return self.cursor().execute(sql, parameters)

    def executemany(self, sql: str, seq: Iterable) -> Cursor:
        return self.cursor().executemany(sql, seq)

    def executescript(self, sql: str) -> Cursor:
        self._check()
        if self.in_transaction:
            self.commit()
        try:
            self._api.script(self._id, sql)
        except Exception as exc:  # noqa: BLE001
            _raise(exc)
        return self.cursor()

    @property
    def in_transaction(self) -> bool:
        self._check()
        return not bool(self._api.autocommit(self._id))

    @property
    def total_changes(self) -> int:
        self._check()
        return int(self._api.total(self._id))

    def commit(self) -> None:
        if self.in_transaction:
            self._exec("COMMIT", None)

    def rollback(self) -> None:
        if self.in_transaction:
            self._exec("ROLLBACK", None)

    def close(self) -> None:
        if not self._closed:
            self._api.close(self._id)
            self._closed = True

    def __enter__(self) -> "Connection":
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        if exc_type is None:
            self.commit()
        else:
            self.rollback()
        return False

    def create_function(self, *_a, **_k) -> None:
        raise NotSupportedError("create_function is not available on the website's SQLite")

    def backup(self, *_a, **_k) -> None:
        raise NotSupportedError("backup is not available on the website's SQLite")


def connect(database, *args, factory=None, **kwargs) -> Connection:
    return (factory or Connection)(database, *args, **kwargs)
