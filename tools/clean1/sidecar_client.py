"""CLEAN-1 B: a stdio client for a no-engine sidecar (tools/clean1/noengine.py) on a database copy."""
from __future__ import annotations

import json
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY = sys.executable


def canon(obj) -> str:
    """Canonical JSON: keys sorted, no spaces, UTF-8 kept."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def prepare_data_dir(data: Path, books_from: Path | None) -> None:
    """A temp data folder holding the opening books as the dev run has them in use (symlinks, read only, as the smoke
    test and tests/bookfile.py read them): the book in use and the trainer's Standard book, marked in use and switched
    (no relabel, no default switch)."""
    data.mkdir(parents=True, exist_ok=True)
    if books_from is None:
        return
    import json as _j
    st = _j.loads((books_from / "active.json").read_text())
    (data / "books").mkdir(exist_ok=True)
    for name in sorted(os.listdir(books_from)):
        if name.endswith(".bin"):
            (data / "books" / name).symlink_to((books_from / name).resolve())
    (data / "books" / "active.json").write_text(_j.dumps(st))
    default = books_from / "default.json"
    if default.exists():
        (data / "books" / "default.json").write_text(default.read_text())


class Sidecar:
    def __init__(self, code: Path, db: Path, data: Path, log: Path):
        self.code, self.db, self.data = code, db, data
        env = dict(os.environ, ZUGZWANG_DB=str(db), ZUGZWANG_DATA_DIR=str(data), PYTHONHASHSEED="0")
        env.pop("ZUGZWANG_STOCKFISH", None)
        self._log = open(log, "w")
        self.t_spawn = time.perf_counter()
        self.proc = subprocess.Popen([PY, str(HERE / "noengine.py"), str(code)], cwd=str(code), env=env,
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self._log,
                                     text=True, encoding="utf-8", bufsize=1)
        self.events: list[tuple[float, str, dict]] = []
        self._replies: dict = {}
        self._cv = threading.Condition()
        self._rid = 0
        self._t = threading.Thread(target=self._read, daemon=True)
        self._t.start()

    def _read(self):
        for line in self.proc.stdout:
            line = line.strip()
            if not line:
                continue
            try:
                m = json.loads(line)
            except ValueError:
                continue
            with self._cv:
                if "event" in m:
                    self.events.append((time.perf_counter(), m["event"], m.get("data")))
                else:
                    self._replies[m.get("id")] = (time.perf_counter(), m)
                self._cv.notify_all()
        with self._cv:
            self._dead = True
            self._cv.notify_all()

    def wait_event(self, name: str, timeout: float = 60.0, after: int = 0):
        end = time.monotonic() + timeout
        with self._cv:
            while True:
                for i, (_t, n, d) in enumerate(self.events[after:], after):
                    if n == name:
                        return i, d
                left = end - time.monotonic()
                if left <= 0 or getattr(self, "_dead", False):
                    raise TimeoutError(f"no {name} event in {timeout}s")
                self._cv.wait(left)

    def call(self, method: str, params: dict | None = None, timeout: float = 300.0):
        """(reply message, events that arrived between the request and its reply)."""
        with self._cv:
            self._rid += 1
            rid = self._rid
            n0 = len(self.events)
        self.proc.stdin.write(json.dumps({"id": rid, "method": method, "params": params or {}}) + "\n")
        self.proc.stdin.flush()
        end = time.monotonic() + timeout
        with self._cv:
            while rid not in self._replies:
                left = end - time.monotonic()
                if left <= 0 or getattr(self, "_dead", False):
                    raise TimeoutError(f"{method}: no reply in {timeout}s")
                self._cv.wait(left)
            _t, m = self._replies.pop(rid)
            evs = [(n, d) for _t2, n, d in self.events[n0:]]
        return m, evs

    def quiet_for(self, seconds: float, timeout: float = 900.0) -> None:
        """Wait until no event has arrived for *seconds*."""
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            with self._cv:
                last = self.events[-1][0] if self.events else self.t_spawn
            if time.perf_counter() - last >= seconds:
                return
            time.sleep(0.2)
        raise TimeoutError("never quiet")

    def stop(self, timeout: float = 30.0) -> int:
        try:
            self.proc.stdin.close()
        except OSError:
            pass
        try:
            return self.proc.wait(timeout)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            return self.proc.wait()
        finally:
            self._log.close()
