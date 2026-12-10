"""What every feature module shares: the protocol's writers (one lock, one stream), the clock the trainer and Practice
read, and the log's path.

Part of the sidecar: sidecar/main.py dispatches to it (CLEAN-1 C moved this code here unchanged).
"""
from __future__ import annotations

import json
import os
import sys
import threading
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Callable

from zugzwang.config import DB_PATH

def _log_path() -> Path:
    """`logs/sidecar.log` beside the database in use, so a test's temp DB logs to its
    own temp directory, not the user's."""
    return Path(os.environ.get("ZUGZWANG_DB", DB_PATH)).parent / "logs" / "sidecar.log"


PROTOCOL_VERSION = 2


_out_lock = threading.Lock()


def _send(obj: dict) -> None:
    with _out_lock:
        sys.stdout.write(json.dumps(obj) + "\n")
        sys.stdout.flush()


def _today() -> date:
    """OPEN-2: the calendar day the trainer's schedule reads, once per call (the machine's local day). Tests fix it by
    patching this function."""
    return date.today()


def _reply(req_id, result: dict) -> None:
    deferred_methods.pop(req_id, None)
    _send({"id": req_id, "result": result})


def report_of(req_id, exc: BaseException) -> str | None:
    """REPORTS-1 (R4): the report for an exception a DEFERRED method caught in its catch-all (its own thread), where "sidecar
    <method>" as the dispatch's; None for a deliberate one. Called inside the except block (or with the exception kept)."""
    method = deferred_methods.get(req_id)
    if report_for is None or not method:
        return None
    return report_for(method, exc)


def _reply_exception(req_id, exc: BaseException) -> None:
    """A DEFERRED method's catch-all: the exception's words, and its report when it is not a deliberate one."""
    _reply_error(req_id, str(exc), report=report_of(req_id, exc))


#: REPORTS-1 (R4): set by Server.__init__ (features/reports.py's report_for_exception): the report's text for an exception
#: that is not a deliberate one, else None
report_for: Callable[[str, BaseException], str | None] | None = None
#: REPORTS-1: the method of each request a DEFERRED method is still to answer (the dispatch records it), for _reply_exception
deferred_methods: dict = {}


def _reply_error(req_id, message: str, report: str | None = None) -> None:
    """An error reply; REPORTS-1: with the report's text for "Send a report" when the error is not a deliberate one."""
    deferred_methods.pop(req_id, None)
    err: dict = {"message": message}
    if report:
        err["report"] = report
    _send({"id": req_id, "error": err})


def _emit(event: str, data: dict) -> None:
    _send({"event": event, "data": data})


def _utcnow() -> datetime:
    """The clock Practice reads (COACH-2 C); the tests replace it with a fake one."""
    return datetime.now(timezone.utc)
