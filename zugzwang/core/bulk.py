"""POLISH-1 D: a query's rows in one SQLite step.

Python's sqlite3 releases the GIL around every row it steps and takes it back after. While a pure-Python thread runs
beside it (the explorer's "Your games" walk and the coach overview after a start), taking it back waits up to the switch
interval each time, so a query of a few thousand rows took seconds on the request thread: Home's summary (3,761 games)
measured 120-4,300 ms in the first 14 s after a start against 30 ms once the sidecar was quiet
(review/scratch/polish1/home_summary_over_time.out). Built as one JSON array inside SQLite, the rows come back in one
step: the GIL is released and taken back once. SQLite writes REAL values with 17 significant digits, so floats come back
exactly.
"""
from __future__ import annotations

import json
import sqlite3
from collections.abc import Sequence


def fetch_rows(conn: sqlite3.Connection, sql: str, params: Sequence | dict = (), order_by: str | None = None) -> list[list]:
    """Every row of *sql* as a list of column values, in one step. *order_by* (an ORDER BY clause over *sql*'s column
    names, without the keywords) orders them; without it the order is SQLite's. The column names must be distinct."""
    cur = conn.execute(f"SELECT * FROM ({sql}) LIMIT 0", params)
    names = [d[0] for d in cur.description]
    if len(set(names)) != len(names):
        raise ValueError(f"fetch_rows needs distinct column names: {names}")
    cols = ", ".join('"' + n.replace('"', '""') + '"' for n in names)
    order = f" ORDER BY {order_by}" if order_by else ""
    (blob,) = conn.execute(f"SELECT json_group_array(json_array({cols}){order}) FROM ({sql})", params).fetchone()
    return json.loads(blob) if blob else []
