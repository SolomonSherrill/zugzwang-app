#!/usr/bin/env python3
"""LEVEL-1 D2 (FIXPLAN LV1-WINBOOK): Settings' "Download and use" for an opening book, driven through a sidecar as the
app drives it on a fresh install, against temp data folders reached through the app's own path logic (never a real one).

    python packaging/book_use_check.py [--sidecar <packaged executable> | --script <a checkout's sidecar/main.py>]
                                       [--book all-20] [--wait 600]

A packaged sidecar is started with `--app` (as the app starts it) and HOME, USERPROFILE, LOCALAPPDATA and APPDATA pointed at a
temp folder, so it opens the data folder the app would, inside the temp folder; a checkout's script with HOME there. Then, as
the app does: `book_default` at start (BOOK1: the once-per-install switch to the elite book), `books_status` as Settings opens,
and the click: `book_use` for *--book*. Prints, with the seconds since the start: every reply (or "no reply"), every
book_* event, `books_status`'s job after the click, and the sidecar log's last 60 lines. The verdict line: "answered" (the
click's reply came and the download ran to book_done) or what went wrong.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

T0 = time.monotonic()


def now() -> str:
    return f"{time.monotonic() - T0:7.1f}s"


class Proc:
    def __init__(self, cmd: list[str], env: dict) -> None:
        self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        self.replies: dict[int, dict] = {}
        self.events: list[tuple[float, dict]] = []
        self.cond = threading.Condition()
        self.n = 0
        threading.Thread(target=self._out, daemon=True).start()
        threading.Thread(target=self._err, daemon=True).start()

    def _out(self) -> None:
        for raw in self.p.stdout:
            line = raw.decode("utf-8", "replace").strip()
            if not line:
                continue
            try:
                m = json.loads(line)
            except ValueError:
                print(f"{now()} unparseable stdout line ({len(line)} chars): {line[:120]!r}", flush=True)
                continue
            with self.cond:
                if "event" in m:
                    self.events.append((time.monotonic() - T0, m))
                    d = m.get("data") or {}
                    quiet = m["event"] == "book_progress" and d.get("phase") == "download" and d.get("total") and \
                        (d.get("done", 0) * 10 // d["total"]) == ((d.get("done", 0) - (1 << 20)) * 10 // d["total"])
                    if (m["event"].startswith("book") or m["event"] == "ready") and not quiet:
                        brief = {k: d.get(k) for k in ("id", "phase", "done", "total", "message", "ok") if k in d}
                        print(f"{now()} event {m['event']} {brief}", flush=True)
                else:
                    self.replies[m["id"]] = m
                self.cond.notify_all()

    def _err(self) -> None:
        for raw in self.p.stderr:
            sys.stderr.write("  [sidecar stderr] " + raw.decode("utf-8", "replace"))

    def request(self, method: str, params: dict | None = None, timeout: float = 90.0) -> dict | None:
        self.n += 1
        rid = self.n
        sent = time.monotonic()
        self.p.stdin.write((json.dumps({"id": rid, "method": method, "params": params or {}}) + "\n").encode())
        self.p.stdin.flush()
        with self.cond:
            ok = self.cond.wait_for(lambda: rid in self.replies, timeout)
        took = time.monotonic() - sent
        if not ok:
            print(f"{now()} {method}: NO REPLY within {timeout:.0f} s", flush=True)
            return None
        m = self.replies.pop(rid)
        print(f"{now()} {method}: {'error ' + m['error']['message'] if 'error' in m else 'ok'} after {took:.2f} s", flush=True)
        return m

    def wait_event(self, names: tuple[str, ...], timeout: float) -> dict | None:
        end = time.monotonic() + timeout
        with self.cond:
            while True:
                for _, m in self.events:
                    if m["event"] in names and not m.get("_seen"):
                        m["_seen"] = True
                        return m
                left = end - time.monotonic()
                if left <= 0:
                    return None
                self.cond.wait(left)


def main() -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--sidecar")
    g.add_argument("--script")
    ap.add_argument("--book", default="all-20")
    ap.add_argument("--wait", type=float, default=600.0)
    a = ap.parse_args()
    tmp = Path(tempfile.mkdtemp(prefix="lv1-d2-"))
    env = dict(os.environ, HOME=str(tmp), USERPROFILE=str(tmp), LOCALAPPDATA=str(tmp / "Local"),
               APPDATA=str(tmp / "Roaming"))
    for k in ("ZUGZWANG_DB", "ZUGZWANG_DATA_DIR"):
        env.pop(k, None)
    (tmp / "Local").mkdir()
    (tmp / "Roaming").mkdir()
    cmd = [a.sidecar, "--app"] if a.sidecar else [sys.executable, a.script]
    print(f"{now()} sidecar {cmd}; temp folder {tmp}", flush=True)
    p = Proc(cmd, env)
    verdict = "unclear"
    try:
        ready = p.wait_event(("ready",), 180)
        print(f"{now()} ready: {bool(ready)}", flush=True)
        d = p.request("book_default")
        print(f"{now()}   book_default: {d and d.get('result')}", flush=True)
        if d and (d.get("result") or {}).get("started"):
            first = p.wait_event(("book_done", "book_error"), a.wait)
            print(f"{now()}   the default switch ended: {first and first['event']} "
                  f"{first and {k: first['data'].get(k) for k in ('id', 'message', 'integrity') if k in first['data']}}", flush=True)
        st = p.request("books_status")
        job0 = st and st.get("result", {}).get("job")
        print(f"{now()}   books_status as Settings opens: active {st and st['result'].get('active')}, job {job0}", flush=True)
        if job0:
            print(f"{now()} a job is running as Settings opens: every 'Download and use' button is disabled until it ends",
                  flush=True)
        r = p.request("book_use", {"id": a.book})
        if r is None:
            verdict = "the click's book_use never answered"
        elif "error" in r:
            verdict = f"book_use refused: {r['error']['message']}"
        else:
            print(f"{now()}   book_use: {r['result']}", flush=True)
            end = p.wait_event(("book_done", "book_error"), a.wait)
            while end is not None and (end.get("data") or {}).get("id") != a.book:
                end = p.wait_event(("book_done", "book_error"), a.wait)
            if end is None:
                st2 = p.request("books_status")
                verdict = f"no book_done or book_error for {a.book} within {a.wait:.0f} s (job {st2 and st2['result'].get('job')})"
            elif end["event"] == "book_error":
                verdict = f"book_error: {end['data'].get('message')}"
            else:
                verdict = "answered"
        st3 = p.request("books_status")
        print(f"{now()} books_status at the end: active {st3 and st3['result'].get('active')}, job {st3 and st3['result'].get('job')}, "
              f"last {st3 and st3['result'].get('last')}", flush=True)
    finally:
        try:
            p.p.stdin.close()
            p.p.wait(timeout=20)
        except Exception:
            p.p.kill()
        logs = [q for q in tmp.rglob("sidecar.log")]
        for q in logs:
            print(f"--- {q} (last 60 lines)")
            print("\n".join(q.read_text(encoding="utf-8", errors="replace").splitlines()[-60:]))
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"verdict: {verdict}", flush=True)
    return 0 if verdict == "answered" else 1


if __name__ == "__main__":
    sys.exit(main())
