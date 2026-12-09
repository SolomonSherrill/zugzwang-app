"""LEVEL-1 C: Focus as the app now builds it (features/level.py findable_losses, P6) on a COPY of his data whose Maia rows the app's
own fill wrote (tools/level1/app_fill.py). Starts sidecar/main.py on the copy with Maia on, waits until the coach's overview says
whether it used the findable cost, and prints the Focus items in order with their costs. Compare with B3's "after"
(review/scratch/level1/b3_focus.out; its "now" was the backup's time, this one's is today's).

    ZUGZWANG_DATA_DIR=<folder with maia/> python tools/level1/app_focus.py <filled copy.db> [out file]
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    db = Path(sys.argv[1]).resolve()
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else None
    if db == Path.home() / ".zugzwang" / "zugzwang.db":
        raise SystemExit("refusing the live database")
    env = {**os.environ, "ZUGZWANG_DB": str(db), "ZUGZWANG_MAIA": "1"}
    p = subprocess.Popen([sys.executable, str(ROOT / "sidecar" / "main.py")], cwd=ROOT, env=env, stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1)
    n = 0

    def ask(method: str) -> dict:
        nonlocal n
        n += 1
        p.stdin.write(json.dumps({"id": n, "method": method, "params": {}}) + "\n")
        p.stdin.flush()
        while True:
            m = json.loads(p.stdout.readline())
            if m.get("id") == n:
                return m.get("result") or {}

    while json.loads(p.stdout.readline()).get("event") != "ready":
        pass
    t0 = time.monotonic()
    ov = {}
    while time.monotonic() - t0 < 600:
        ov = ask("coach_overview")
        o = ov.get("overview") or ov
        if "findable" in o and not o.get("pending"):
            break
        time.sleep(5)
    o = ov.get("overview") or ov
    lines = [f"LEVEL-1 C, Focus in the app at {time.strftime('%Y-%m-%dT%H:%M:%S')}: findable cost used: {o.get('findable')}; "
             f"level status {ask('level_status')}"]
    for i, it in enumerate(o.get("focus") or [], 1):
        lines.append(f"{i}. {it.get('title')} ({it.get('key')}): cost {it.get('cost', 0):.3f}, missed {it.get('missed')} of "
                     f"{it.get('total')}, held {it.get('held')}")
    p.stdin.close()
    p.wait(timeout=60)
    text = "\n".join(lines)
    print(text)
    if out:
        out.write_text(text + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
