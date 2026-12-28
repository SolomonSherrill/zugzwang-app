"""QUIET-1 C: coverage of the frozen verdicts on half B (EXPLANATIONS.md "QUIET-1", Q9). No engine.

    python tools/quiet1/coverage.py his|lichess [b2]       # review/scratch/quiet1/coverage_<corpus>.out; his also writes the study file for tools/xmap/diff.py

Every item counts, also those an earlier run saw (freshness is the markers' rule, not coverage's).
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict

sys.path.insert(0, __file__.rsplit("/tools/", 1)[0])

from tools.quiet1 import common as Q  # noqa: E402
from tools.quiet1 import verdict as V  # noqa: E402


def main() -> int:
    corpus = sys.argv[1]
    rs = [r for r in Q.rows(Q.DATA / f"facts_{corpus}_B.jsonl") if "error" not in r["f"]]
    out = [f"QUIET-1 coverage, {corpus}, half B, rules {V.RULES}"]
    study = []
    for kind, name in (("bp", "the played move against the better one"), ("b2", "he played the best move; against the second line")):
        s = [r for r in rs if r["kind"] == kind]
        said = [(V.verdict(r), r) for r in s]
        pts = sum(r["y"] for r in s) or 1
        out.append(f"{name}: {len(s)} items, {pts:.1f} points; a verdict on {Q.rate(sum(f is not None for f, _ in said), len(s))}, {sum(r['y'] for f, r in said if f) / pts:.3f} of the points")
        for title, g in (("family", lambda f, _: f), ("phase", lambda _, r: r["phase"]), ("points lost", lambda _, r: Q.band(r["y"])), ("label", lambda _, r: r["label"])):
            by = defaultdict(lambda: [0, 0, 0.0, 0.0])
            for f, r in said:
                k = g(f, r)
                if k is None:
                    continue
                x = by[k]
                x[0] += 1
                x[1] += f is not None
                x[2] += r["y"]
                x[3] += r["y"] if f else 0
            for k, (n, m, p, q) in sorted(by.items()):
                out.append(f"  {title} {k}: {m} said, {q:.2f} points" if title == "family" else f"  {title} {k}: {Q.rate(m, n)} said, {q:.2f} of {p:.2f} points")
        raw = defaultdict(int)
        for r in s:
            for f in V.holds(r):
                raw[f] += 1
        out.append(f"  each family's own test holds (before the order and the silences): {dict(raw)}")
        if kind == "bp":
            study += [{"corpus": corpus, "key": r["key"], "ply": r["ply"], "families": ["quiet1"], "text": [V.claim(r, f)]} for f, r in said if f]
    print("\n".join(out))
    (Q.SCRATCH / f"coverage_{corpus}.out").write_text("\n".join(out) + "\n")
    if corpus == "his":
        p = Q.DATA / "study_his.jsonl"
        p.write_text("".join(json.dumps(x) + "\n" for x in study))
        p.with_suffix(".meta.json").write_text(json.dumps({"copy_sha256": json.loads((Q.MAIN / ".work" / "xp" / "copy.json").read_text())["sha256"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
