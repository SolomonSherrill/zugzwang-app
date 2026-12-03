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
    _send({"id": req_id, "result": result})


def _reply_error(req_id, message: str) -> None:
    _send({"id": req_id, "error": {"message": message}})


def _emit(event: str, data: dict) -> None:
    _send({"event": event, "data": data})


def _utcnow() -> datetime:
    """The clock Practice reads (COACH-2 C); the tests replace it with a fake one."""
    return datetime.now(timezone.utc)
