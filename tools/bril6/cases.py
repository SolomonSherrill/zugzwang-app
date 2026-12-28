"""BRIL-6 B4: every move of his two reads, as the test's fixture (tests/fixtures/bril6_cases.json: the stored rows around it, its ratings, the
depth-22 answers, no game ids), and its label with the three switches on. No engine: a search the caches lack is listed.

    python tools/bril6/cases.py      -> tests/fixtures/bril6_cases.json, review/scratch/bril6/cases.out"""
from __future__ import annotations

import json
import re

from kit import B5, C, D5, L, OUT, ROOT, XP, cache, now, sample, switches

KEEP = ("ply", "fen_before", "played_uci", "best_uci", "score_before_cp", "score_before_mate", "score_after_cp", "score_after_mate",
        "second_best_uci", "second_best_cp", "second_best_mate", "is_book")
REFUSED = {"M2", "M3", "M5", "M7", "M9", "M10", "M11", "M12", "M13", "M15", "M19", "M16", "M17", "M20", "M29", "M30", "M31", "M21", "M28", "M26"}


def keys() -> list[tuple[str, str, int]]:
    out = []
    for ln in (ROOT / "review/reads/BRIL-5-key.md").read_text().splitlines():
        m = re.match(r"\| ([DMX]\d+) \| (\S+) (\d+) \|", ln)
        if m and m[1] != "D1":
            out.append((m[1], m[2], int(m[3])))
    for ln in (B5.MAIN / ".work/design/reads/BRIL-6-read.key.tsv").read_text().splitlines():
        n, key, ply, *_ = ln.split("\t")
        out.append((n, key, int(ply)))
    return out + [("N1", "17. Rxe4", -1)]


def cut(ma, n: int = 12) -> dict:
    r = {k: getattr(ma, k) for k in KEEP}
    r["pv_uci"] = " ".join((ma.pv_uci or "").split()[:n])
    r["lines"] = [{"cp": ln.get("cp"), "mate": ln.get("mate"), "uci": ln["uci"][:n]} for ln in ma.lines]
    r["verify"] = [ma.verify_cp, ma.verify_mate, ma.verify_depth]
    return r


def main() -> None:
    want = keys()
    names = {k for _n, k, _p in want}
    runs = {r.key: r for r in list(sample()) + list(D5.his()) if r.key in names}
    # 17. Rxe4 (BRIL-5's "beside X": down and after the king three plies in, not holding at depth 22): found in the changed scan
    scan = json.loads((XP / "BRIL-5/cache/scan_his.jsonl").read_text())["rows"]
    rx = [r for r in scan if "x3" in r and r["uci"].endswith("e4") and " w " in r["fen"] and r["fen"].endswith(" 17")]
    deep, out, lines, missing = cache(), [], [], []
    for r in rx:
        runs[r["key"]] = next(D5.his(ext=r["key"]))
        want[-1] = ("N1", r["key"], r["ply"])
    for name, key, ply in want:
        run = runs[key]
        i = next(j for j, m in enumerate(run.plies) if m.ply == ply)
        asked: dict[str, list] = {}

        def search(_m, fen):
            r = deep.get(fen)
            if r is None:
                missing.append((name, fen))
                return None
            asked[fen] = [r["cp"], r["mate"]]
            return r["cp"], r["mate"]

        def verify(m):
            got = L.stored_verify(m)
            if got is None:
                got = search(m, L._fen_after(m.fen_before, m.played_uci))
                got = None if got is None else L._neg(*got)
            return got

        def labelled(on):
            switches(on)
            plain = L.label_game(run.plies, run.final, ratings=run.ratings, **({"verify": lambda m: verify(m) if m.ply == ply else L.stored_verify(m),
                    "search": lambda m, f: search(m, f) if m.ply == ply else None} if on else {}))
            switches(False)
            return plain

        off, on = labelled(False)[i], labelled(True)
        a = max(0, i - 2)
        window = run.plies[a:i + 3]
        open_ = all(L.in_book(m) for m in on[:i])
        case = {"name": name, "i": i - a, "rows": [cut(m) for m in window], "final": run.final[:3] if i + 3 > len(run.plies) else None,
                "ratings": run.ratings, "book_open": open_, "deep": asked, "off": off.classification, "on": on[i].classification}
        out.append(case)
        ma = run.plies[i]
        switches(True)
        path = L.brilliant_path(ma, L.after_score(run.plies, i, run.final)[:2], rating=run.rating(i), verify=verify,
                                declined=lambda m, _c: L.stored_declined(m), deep=L.deep_for(ma, verify, search))
        switches(False)
        want_label = {"D": "best", "X": "brilliant"}.get(name[0], None if name[0] == "N" else ("not M" if name in REFUSED else "brilliant"))
        ok = on[i].classification == want_label if want_label != "not M" and name[0] != "N" else path != "threat" and on[i].classification == off.classification
        lines.append(f"{'ok  ' if ok else 'DIFF'} {name:4} {key} {ply} {D5.san(ma.fen_before, ma.played_uci)}: {off.classification} -> {on[i].classification}, path {path}")
    print("\n".join(lines))
    print("searches missing:", missing)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "cases.out").write_text(f"{now()}\n" + "\n".join(lines) + f"\nsearches missing: {missing}\n")
    (ROOT / "tests/fixtures/bril6_cases.json").write_text(json.dumps(out, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
