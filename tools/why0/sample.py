"""WHY-0 B: the measured sample (WHY.md "The population", "The measured sample"). No engine.

    python tools/why0/sample.py [owner_per_half=1600] [lichess_per_half=600]

From .work/why0/population_{owner,lichess}.jsonl, the items not already explained, in the order of sha1("why0-item:" + key + ":" +
ply + ":" + form), the first <n> per half of each source. Writes .work/why0/sample.jsonl, and the noise set (WHY.md "Thresholds"):
the first 300 half-A items of the sample in the same order, not in check, .work/why0/noise.jsonl. Prints what it took.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.why0 import common as CM  # noqa: E402


def pool(source: str) -> list[dict]:
    its = [json.loads(line) for line in open(CM.WORK / f"population_{source}.jsonl")]
    return sorted((it for it in its if not it["explained"]), key=lambda it: it["order"])


def take(source: str, n: int, start: int = 0) -> list[dict]:
    p = pool(source)
    out = []
    for hv in (0, 1):
        out += [it for it in p if it["half"] == hv][start:start + n]
    return out


def extend(no: int, nl: int) -> int:
    """WHY.md "C": further half-B items in the population's order, after the measured sample, for a kind with fewer than 30
    main points in half B. Writes .work/why0/sample_ext.jsonl."""
    s = []
    for src, start, n in (("owner", 1600, no), ("lichess", 600, nl)):
        s += [it for it in pool(src) if it["half"] == 1][start:start + n]
    with open(CM.WORK / "sample_ext.jsonl", "w") as f:
        for it in s:
            f.write(json.dumps(it, separators=(",", ":")) + "\n")
    print(f"extension (half B only, after the measured sample): {len(s)} items "
          f"({sum(it['source'] == 'owner' for it in s)} his, {sum(it['source'] == 'lichess' for it in s)} Lichess)")
    return 0


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "extend":
        return extend(int(sys.argv[2]), int(sys.argv[3]))
    no = int(sys.argv[1]) if len(sys.argv) > 1 else 1600
    nl = int(sys.argv[2]) if len(sys.argv) > 2 else 600
    s = take("owner", no) + take("lichess", nl)
    with open(CM.WORK / "sample.jsonl", "w") as f:
        for it in s:
            f.write(json.dumps(it, separators=(",", ":")) + "\n")
    noise = sorted((it for it in s if it["half"] == 0 and not it["in_check"]), key=lambda it: it["order"])[:300]
    with open(CM.WORK / "noise.jsonl", "w") as f:
        for it in noise:
            f.write(json.dumps(it, separators=(",", ":")) + "\n")
    for src in ("owner", "lichess"):
        for hv in (0, 1):
            sub = [it for it in s if it["source"] == src and it["half"] == hv]
            print(f"{src} half {'AB'[hv]}: {len(sub)} items, {len({it['key'] for it in sub})} games, "
                  f"in check {sum(it['in_check'] for it in sub)}")
    print(f"noise set: {len(noise)} half-A items ({sum(it['source'] == 'owner' for it in noise)} his, "
          f"{sum(it['source'] == 'lichess' for it in noise)} Lichess)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
