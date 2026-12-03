#!/usr/bin/env python3
"""CHECK-1 C: the Openings page with the elite book in use and no Standard book (a tester's report, 2026-12-03),
driven through a sidecar as the page drives it, against a temp database and data folder (never a real one).

    python packaging/trainer_book_check.py --elite <zugzwang-book-elite-10-games.bin>
                                           [--sidecar <packaged executable> | --script <a checkout's sidecar/main.py>]
                                           [--expect bug|fixed]

The elite book is linked into the temp data folder (read only) and put in use through `book_use`; no trainer book is
installed. Then, as TrainerFamilies.svelte does: `trainer_lobby`; with a book reported, `trainer_index_coverage`
(where main's build failed with "No opening book installed (Settings → Opening book)"); with none, the Standard book's
download asked (`trainer_book_install`) and cancelled at once (`trainer_book_cancel`, CHECK-1 C), so nothing is
fetched in full. Prints one line per step and a verdict: "bug" (the trainer reports Review's elite book as its own) or
"fixed" (no trainer book reported, the download offered and cancelled, nothing installed). --expect makes the exit code
say whether the verdict was the one expected.
"""
from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sidecar"))
sys.path.insert(0, str(ROOT))
import smoke_test as S  # noqa: E402

ELITE_FILE = "zugzwang-book-elite-10-games.bin"
ELITE_BYTES = 64_212_960


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--elite", required=True, type=Path)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--sidecar", help="a packaged sidecar executable")
    g.add_argument("--script", help="a checkout's sidecar/main.py (run with this Python)")
    ap.add_argument("--expect", choices=("bug", "fixed"))
    a = ap.parse_args()
    if a.elite.stat().st_size != ELITE_BYTES:
        sys.exit(f"{a.elite} is not the manifest's elite book ({ELITE_BYTES} bytes)")
    tmp = Path(tempfile.mkdtemp(prefix="check1-c-")) / "zugzwang.db"
    cmd = [a.sidecar] if a.sidecar else ([sys.executable, a.script] if a.script else None)
    print(f"sidecar: {cmd or 'this checkout'}; data folder {tmp.parent}", flush=True)
    c = S.Client(tmp, cmd)
    verdict = "unclear"
    try:
        ready = c.wait_event("ready", timeout=120)
        print(f"ready: ok={ready.get('ok')}", flush=True)
        S._link_book(a.elite, tmp.parent / "books" / ELITE_FILE)
        assert c.request("book_use", {"id": "elite-10"}, timeout=60)["started"] is True
        done = c.wait_event("book_done", timeout=300)
        print(f"book_use elite-10: integrity {done.get('integrity')}", flush=True)
        st = c.request("books_status")
        print(f"books_status: active {st['active']}, trainerId {st.get('trainerId')}, installed "
              f"{[b['id'] for b in st['books'] if b['installed']]}", flush=True)
        lobby = c.request("trainer_lobby", timeout=300)
        print(f"trainer_lobby: bookAvailable {lobby['bookAvailable']}, bookId {lobby.get('bookId')}, trainerBook "
              f"{lobby.get('trainerBook')}, indexed {lobby.get('indexed')}", flush=True)
        if lobby["bookAvailable"]:
            # the page indexes the book it was told about
            try:
                r = c.request("trainer_index_coverage", timeout=120)
                print(f"trainer_index_coverage: {r}", flush=True)
            except RuntimeError as exc:
                print(f"trainer_index_coverage: error: {exc}", flush=True)
            verdict = "bug" if lobby.get("bookId") is None else "unclear"
        else:
            r = c.request("trainer_book_install", timeout=60)
            print(f"trainer_book_install: {r}", flush=True)
            r = c.request("trainer_book_cancel", timeout=60)
            print(f"trainer_book_cancel: {r}", flush=True)
            ev = c.wait_event("trainer_book_cancelled", timeout=120) if r.get("cancelled") else None
            print(f"trainer_book_cancelled: {ev}", flush=True)
            time.sleep(0.5)
            st = c.request("books_status")
            left = sorted(p.name for p in (tmp.parent / "books").iterdir())
            print(f"after the cancel: installed {[b['id'] for b in st['books'] if b['installed']]}; books folder {left}",
                  flush=True)
            ok = (lobby.get("bookId") is None and (lobby.get("trainerBook") or {}).get("id") == "all-20"
                  and ev is not None and [b["id"] for b in st["books"] if b["installed"]] == ["elite-10"]
                  and not any(n.endswith(".part") for n in left))
            verdict = "fixed" if ok else "unclear"
    finally:
        c.close()
        shutil.rmtree(tmp.parent, ignore_errors=True)
    print(f"verdict: {verdict}", flush=True)
    if a.expect:
        return 0 if verdict == a.expect else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
