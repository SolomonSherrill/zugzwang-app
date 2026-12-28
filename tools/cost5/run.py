"""COST-5 B: every M5 and I5 item judged (`zugzwang/core/cost/allowed.py`), the searches through one cache.

    python tools/cost5/run.py                 # .work/xp/COST-5/items.jsonl (every item in the sets, his games and Lichess)
    python tools/cost5/run.py --cached        # no engine: every search must be in the cache (a re-run after a rule only silences)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.cost5 import common as C  # noqa: E402
from tools.cost5 import engine as E  # noqa: E402


def one(it: dict) -> tuple[dict, list]:
    from zugzwang.core.cost import allowed as A
    try:
        r = A.judge(it, E.search)
    except LookupError as e:
        r = {"error": str(e)[:200]}
    except Exception as e:  # noqa: BLE001  (counted, never hidden)
        import traceback
        r = {"error": f"{type(e).__name__}: {e}"[:300], "tb": traceback.format_exc()[-900:]}
    return {**it, "r": r}, E.drain()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cached", action="store_true")
    ap.add_argument("--half", choices=("A", "B"), help="one half only (X2: half B is not read while a rule is chosen)")
    ap.add_argument("--out")
    a = ap.parse_args()
    a.out = a.out or str(C.DATA / (f"items{a.half}.jsonl" if a.half else "items.jsonl"))
    items = [x for x in C.rows(C.POP) if x.get("in") and (a.half is None or "AB"[x["half"]] == a.half)]
    t0 = time.time()
    print(f"run: {len(items)} items, {'the cache only' if a.cached else str(C.WORKERS) + ' engines'}, {C.now()}, load {C.load_avg()}", flush=True)
    n: Counter = Counter()
    sec, new = 0.0, 0
    with open(a.out, "w") as f:
        if a.cached:
            E.load_cache()
            got = map(one, items)
            ex = None
        else:
            ex = ProcessPoolExecutor(C.WORKERS, initializer=E.init)
            got = ex.map(one, items, chunksize=4)
        with open(C.LIVE_CACHE, "a") as cf:
            for x, fresh in got:
                f.write(json.dumps(x) + "\n")
                for s in fresh:
                    cf.write(json.dumps(s) + "\n")
                    sec += s["s"]
                    new += 1
                cf.flush()
                r = x["r"]
                n[(x["source"], x["set"], "AB"[x["half"]], "error" if "error" in r else r.get("silent") or "SAID")] += 1
    for k, v in sorted(n.items()):
        print("  " + " ".join(k[:3]) + f": {k[3]}: {v}")
    print(f"new searches {new}, engine seconds {sec:.0f}; done in {time.time() - t0:.0f} s, {C.now()}, load {C.load_avg()}", flush=True)
    if ex is not None:
        from tools.why0.common import finish
        finish(ex)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
