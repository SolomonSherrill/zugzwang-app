"""EVAL-0 data 1: a sample of Lichess's evaluation database, read by range requests (EVAL.md "Data" 1; the report's "Decided" item).

    python tools/eval0/extract_db.py OUT.jsonl [workers] [frames]

The file is pzstd's format: every zstd frame is preceded by a 12-byte skippable frame giving its compressed size, so a frame can
be fetched and decoded alone. The server gave about 0.75 MB/s a connection (2026-12-02), so the whole 22.5 GB could not be read
in the run: the file is cut into `frames` equal parts and the first frame whose header lies at or after each part's middle is
fetched (an HTTP range request) and decoded; its first and last lines, cut by the frame's edges, are dropped. Within those frames
a line is kept when sha1("eval0-db:" + its FEN)'s first two bytes are divisible by 16. Its label is the deepest evaluation (ties:
the most knodes), the first line's cp or mate (White's point of view). Nothing but the kept lines is written.
"""
import hashlib
import json
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor

URL = "https://database.lichess.org/lichess_db_eval.jsonl.zst"
RATE = 16
SKIP = b"P*M\x18\x04\x00\x00\x00"
ZMAGIC = b"\x28\xb5\x2f\xfd"


def keep(fen: str) -> bool:
    h = hashlib.sha1(("eval0-db:" + fen).encode()).digest()
    return int.from_bytes(h[:2], "big") % RATE == 0


def label(rec: dict) -> dict | None:
    evs = rec.get("evals") or []
    if not evs:
        return None
    best = max(evs, key=lambda e: (e.get("depth", 0), e.get("knodes", 0)))
    pv = (best.get("pvs") or [None])[0]
    if not pv:
        return None
    return {"fen": rec["fen"], "cp": pv.get("cp"), "mate": pv.get("mate"), "depth": best.get("depth"),
            "knodes": best.get("knodes"), "first": (pv.get("line") or "").split()[:1], "n_evals": len(evs)}


def size() -> int:
    out = subprocess.run(["curl", "-sI", URL], capture_output=True, text=True).stdout
    for ln in out.splitlines():
        if ln.lower().startswith("content-length:"):
            return int(ln.split(":")[1])
    raise SystemExit("no content-length")


def fetch(a: int, b: int) -> bytes:
    """Bytes a..b (inclusive) by a range request, retried with a backoff while the server returns less than asked."""
    data = b""
    for k in range(7):
        data = subprocess.run(["curl", "-s", "-r", f"{a}-{b}", URL], capture_output=True).stdout
        if len(data) == b - a + 1:
            return data
        time.sleep(2 ** k)
    return data


def first_header(s: int, total: int, window: int = 8 << 20) -> tuple[int, int] | None:
    """The first skippable-frame header at or after s (a zstd frame follows it): (its offset, the frame's size)."""
    if s == 0:
        data = fetch(0, 11)
        return 0, int.from_bytes(data[8:12], "little")
    for w in (window, 4 * window):
        data = fetch(s, min(total - 1, s + w))
        i = data.find(SKIP)
        while i >= 0:
            if data[i + 12:i + 16] == ZMAGIC:
                n = int.from_bytes(data[i + 8:i + 12], "little")
                j = i + 12 + n
                if j + 8 > len(data) or data[j:j + 8] == SKIP:
                    return s + i, n
            i = data.find(SKIP, i + 1)
    return None


def work(arg):
    """One frame: the first whose header is at or after s. Its first and last lines are cut by the frame's edges and dropped."""
    s, total = arg
    t0 = time.time()
    hn = first_header(s, total)
    if hn is None:
        return {"s": s, "h": None, "kept": [], "n": 0, "secs": time.time() - t0, "bytes": 0}
    h, n = hn
    txt = None
    frame = b""
    for _ in range(4):
        frame = fetch(h + 12, h + 12 + n - 1)
        if len(frame) != n:
            continue
        z = subprocess.run(["zstd", "-dc"], input=frame, capture_output=True)
        if z.returncode == 0:
            txt = z.stdout
            break
    if txt is None:
        return {"s": s, "h": None, "kept": [], "n": 0, "secs": time.time() - t0, "bytes": len(frame)}
    parts = txt.split(b"\n")
    whole = parts[1:-1]
    kept = []
    for raw in whole:
        i = raw.find(b'"fen":"')
        if i < 0:
            continue
        j = raw.find(b'"', i + 7)
        fen = raw[i + 7:j].decode()
        if keep(fen):
            lab = label(json.loads(raw))
            if lab is not None:
                kept.append(lab)
    return {"s": s, "h": h, "kept": kept, "n": len(whole), "secs": time.time() - t0, "bytes": len(frame)}


def main(out_path: str, workers: int = 4, frames: int = 64) -> None:
    t0 = time.time()
    total = size()
    step = total // frames
    args = [(i * step + step // 2, total) for i in range(frames)]
    nbytes = lines = 0
    seen = set()
    with open(out_path, "w") as out, ProcessPoolExecutor(workers) as ex:
        for k, r in enumerate(ex.map(work, args)):
            if r["h"] is None or r["h"] in seen:
                print(f"frame at {r['s']}: none or repeated", flush=True)
                continue
            seen.add(r["h"])
            nbytes += r["bytes"]
            lines += r["n"]
            for lab in r["kept"]:
                lab["frame"] = r["h"]
                out.write(json.dumps(lab) + "\n")
            el = time.time() - t0
            print(f"frame {k + 1}/{frames} at {r['h']}: {r['n']} lines, {len(r['kept'])} kept; "
                  f"{nbytes} bytes {el:.0f}s {nbytes / el / 1e6:.2f} MB/s", flush=True)
    print(f"done: file {total} bytes; {len(seen)} frames ({nbytes} bytes), {lines} whole lines read, rate 1/{RATE}, "
          f"{time.time() - t0:.0f}s, {workers} workers", flush=True)


if __name__ == "__main__":
    main(sys.argv[1], *(int(x) for x in sys.argv[2:]))
