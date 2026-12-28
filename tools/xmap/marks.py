"""EXPLAIN-MAP E8 and E11: the markers' packs and their count (EXPLANATIONS.md "EXPLAIN-MAP"). No engine.

    python tools/xmap/marks.py tac [--round N]     # 30 moves of half A: .work/xmap/marks/tac_r<N>.txt, the key beside it
    python tools/xmap/marks.py true                # 30 sentences a speaking family, half B: true_p<K>.txt
    python tools/xmap/marks.py count-tac [--round N]   |   count-true

A marker's answers go in .work/xmap/marks/<pack>.m<J>.tsv: "id<TAB>answer<TAB>why". A pack never says which rule or family an item is from.
"""
from __future__ import annotations

import heapq
import json
import os
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.xmap import common as C  # noqa: E402

MARKS = C.DATA / "marks"
PER = 30
PACK = 45


def san_line(fen: str, ucis: list[str], n: int = 10) -> str:
    import chess
    b = chess.Board(fen)
    out = []
    for u in ucis[:n]:
        m = chess.Move.from_uci(u)
        if m not in b.legal_moves:
            break
        out.append((f"{b.fullmove_number}." if b.turn else f"{b.fullmove_number}..." if not out else "") + b.san(m))
        b.push(m)
    return " ".join(out) or "(none stored)"


def score(s) -> str:
    cp, mate = s
    return f"mate in {mate} for the mover" if mate and mate > 0 else f"mate in {-mate} against the mover" if mate else \
        "checkmate or no score" if cp is None else f"{cp / 100:+.2f} (the mover's view)"


def show(i: int, r: dict, prev: dict | None, sentence: str | None, who: str) -> str:
    import chess
    b = chess.Board(r["fen"])
    a = b.copy()
    a.push_uci(r["played"])
    mover = "White" if b.turn else "Black"
    L = [f"### {i}", f"{mover} to move played {san_line(r['fen'], [r['played']])}. {who}", f"FEN before the move: {r['fen']}", f"FEN after the move:  {a.fen()}", str(b)]
    if prev:
        L.append(f"The move before it: {san_line(prev['fen'], [prev['played']])} (FEN before that: {prev['fen']})")
    L += [f"Engine's best line before the move: {san_line(r['fen'], r['pv'])}   score {score(r['sb'])}",
          f"The move played and the engine's best line after it: {san_line(r['fen'], [r['played'], *r['after']])}   score after {score(r['sa'])}"]
    if sentence:
        L.append(f"SENTENCE: {sentence}")
    return "\n".join(L) + "\n"


def pack_tac(rnd: int) -> int:
    used = set()
    for q in range(1, rnd):
        used |= {tuple(x[:2]) for x in json.loads((MARKS / f"tac_r{q}.key.json").read_text())}
    best: dict = {}
    tac = C.tactic() if rnd > 1 else None
    for r in C.rows(C.SAID):
        if tac is not None:
            r["tac"] = tac[(r["corpus"], r["key"], r["ply"])]
        if r["corpus"] != "his" or r["half"] != 0 or r["book"] or (r["key"], r["ply"]) in used:
            continue
        o = C.order(f"tac{rnd}", r["key"], r["ply"])
        k = (bool(r["tac"]), r["key"])
        if k not in best or o < best[k][0]:
            best[k] = (o, r)
    t = [x[1] for x in heapq.nsmallest(PER // 2, (v for k, v in best.items() if k[0]), key=lambda v: v[0])]
    seen = {r["key"] for r in t}
    q = [x[1] for x in heapq.nsmallest(PER // 2, (v for k, v in best.items() if not k[0] and k[1] not in seen), key=lambda v: v[0])]
    items = sorted(t + q, key=lambda r: C.order("shuffle", r["key"], r["ply"]))
    (MARKS / f"tac_r{rnd}.txt").write_text("\n".join(show(i, r, None, None, "") for i, r in enumerate(items, 1)))
    (MARKS / f"tac_r{rnd}.key.json").write_text(json.dumps([[r["key"], r["ply"], "tactical" if r["tac"] else "quiet", r["tac"]] for r in items]))
    (C.SCRATCH / f"b_tac_r{rnd}.set.txt").write_text("".join(f"{i}\t{r['key']}\t{r['ply']}\n" for i, r in enumerate(items, 1)))
    print(len(items), "items")
    return 0


def answers(pack: str) -> list[dict]:
    out = []
    for p in sorted(MARKS.glob(f"{pack}.m*.tsv")):
        d = {}
        for s in p.read_text().splitlines():
            q = s.split("\t")
            if len(q) >= 2 and q[0].strip().isdigit():
                d[int(q[0])] = (q[1].strip().lower(), q[2].strip() if len(q) > 2 else "")
        out.append(d)
    return out


def count_tac(rnd: int) -> int:
    key = json.loads((MARKS / f"tac_r{rnd}.key.json").read_text())
    ans = answers(f"tac_r{rnd}")
    ok, out = 0, []
    for i, (k, ply, want, why) in enumerate(key, 1):
        v = Counter(a[i][0] for a in ans)
        got = v.most_common(1)[0][0]
        ok += got == want
        out.append(f"{i}\t{k}\t{ply}\trule {want} ({'; '.join(why)})\tmarkers {got} ({v[got]} of {len(ans)}){'' if got == want else '\tDIFFERS: ' + ' | '.join(a[i][1] for a in ans)}")
    head = f"== EXPLAIN-MAP E8, round {rnd}: tactical or quiet, {len(ans)} markers: the majority agrees with the rule on {ok} of {len(key)} (used at 26 of 30)"
    (C.SCRATCH / f"b_tac_r{rnd}.out").write_text("\n".join([head, *out]) + "\n")
    print("\n".join([head, *(x for x in out if "DIFFERS" in x)]))
    return 0


def second_best(items: list) -> dict:
    """The stored second-best move and its score, for the "only move" sentences: nothing else in a pack shows what they claim."""
    import sqlite3
    con = sqlite3.connect(f"file:{C.COPY}?mode=ro&immutable=1", uri=True)
    out = {}
    for name, r, _t in items:
        if name == "only_move":
            q = con.execute("""SELECT second_best_uci, second_best_cp, second_best_mate FROM move_analyses WHERE ply = ? AND run_id =
                (SELECT max(r.id) FROM analysis_runs r JOIN games g ON g.id = r.game_id WHERE g.external_id = ? AND r.completed_at IS NOT NULL)""",
                            (r["ply"], r["key"])).fetchone()
            if q and q[0]:
                out[(r["key"], r["ply"])] = f"The engine's second-best move before the move: {san_line(r['fen'], [q[0]])}   score {score((q[1], q[2]))}"
    return out


def pack_true() -> int:
    base = {}
    for r in C.rows(C.BASELINE):
        if r["corpus"] == "his" and r["half"] == "B" and not r["silent"]:
            base[(r["key"], r["ply"])] = r["families"]
    decided = {(x["key"], x["ply"]): x.get("sentence") for x in C.rows(C.DATA / "whynow_decided.jsonl") if x["corpus"] == "his"}
    cand: dict = defaultdict(dict)
    for r in C.rows(C.SAID):
        k = (r["key"], r["ply"])
        if r["corpus"] != "his" or k not in base:
            continue
        for f in base[k]:
            w = r["why_now"]
            text = (w["said"] if w["decided"] else decided[k]) if f == "why_now" else r["effects"] if f == "effects" else \
                " ".join(t for _d, t in r["compared"]) if f == "compared" else " ".join(t for t in (r["card_text"], r["grey"]) if t)
            if f == "effects":
                import chess
                text = f"{san_line(r['fen'], [r['played']])} {text}."
            name = f"why_now {w['kind']}" if f == "why_now" else f
            o = C.order("true-" + name, *k)
            if r["key"] not in cand[name] or o < cand[name][r["key"]][0]:
                cand[name][r["key"]] = (o, r, text)
    items, held = [], {}
    for name in sorted(cand):
        held[name] = sum(1 for _ in cand[name])
        items += [(name, r, t) for _o, r, t in heapq.nsmallest(PER, cand[name].values(), key=lambda v: v[0])]
    items.sort(key=lambda x: C.order("shuffle", x[1]["key"] + x[0], x[1]["ply"]))
    need = {(r["key"], r["ply"] - 1) for _n, r, _t in items}
    prev = {(r["key"], r["ply"]): r for r in C.rows(C.SAID) if r["corpus"] == "his" and (r["key"], r["ply"]) in need}
    second = second_best(items)
    key = []
    npack = -(-len(items) // PACK)
    for p in range(npack):
        part = items[p * PACK:(p + 1) * PACK]
        txt = []
        for i, (name, r, t) in enumerate(part, p * PACK + 1):
            who = "\"You\" in the sentence is " + ("the mover." if r["whose"] == "his" else "the other side, not the mover.")
            s = show(i, r, prev.get((r["key"], r["ply"] - 1)), t, who)
            if name == "only_move" and (r["key"], r["ply"]) in second:
                s = s.replace("SENTENCE:", second[(r["key"], r["ply"])] + "\nSENTENCE:")
            txt.append(s)
            key.append([i, name, r["key"], r["ply"], r["label"], r["rule"], t])
        (MARKS / f"true_p{p + 1}.txt").write_text("\n".join(txt))
    (MARKS / "true.key.json").write_text(json.dumps(key))
    (C.SCRATCH / "b_true.set.txt").write_text("".join(f"{k[0]}\t{k[1]}\t{k[2]}\t{k[3]}\n" for k in key))
    print(f"{len(items)} sentences in {npack} packs;", "games holding one, half B:", held)
    return 0


def wilson(k: int, n: int) -> tuple[float, float]:
    z = 1.959963984540054
    p = k / n
    c, h = p + z * z / (2 * n), z * (p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5
    return (c - h) / (1 + z * z / n), (c + h) / (1 + z * z / n)


def count_true() -> int:
    key = json.loads((MARKS / "true.key.json").read_text())
    ans = [d for p in range(1, -(-len(key) // PACK) + 1) for d in [answers(f"true_p{p}")]]
    tie = answers("true_tie")
    fam: dict = defaultdict(list)
    split, bad = [], []
    for i, name, k, ply, label, rule, t in key:
        v = [a[i] for a in ans[(i - 1) // PACK]]
        if len({x[0] for x in v}) > 1:
            if tie and i in tie[0]:
                v.append(tie[0][i])
            else:
                split.append(i)
                continue
        yes = Counter(x[0] for x in v).most_common(1)[0][0] == "yes"
        fam[name].append(yes)
        if not yes:
            bad.append(f"{i}\t{name}{' (' + rule + ')' if rule else ''}\t{k}\t{ply}\t{label}\t{t}\t{' | '.join(x[1] for x in v if x[0] == 'no')}")
    out = [f"== EXPLAIN-MAP E11: are today's sentences true? {len(key)} from his games, half B; two blind markers, a third where they split; the bar 0.90",
           "family | true | of | share [Wilson 95 %] | at the bar"]
    for name in sorted(fam):
        n, y = len(fam[name]), sum(fam[name])
        lo, hi = wilson(y, n)
        out.append(f"{name} | {y} | {n} | {y / n:.3f} [{lo:.3f}, {hi:.3f}] | {'yes' if y / n >= 0.9 else 'NO'}")
    n, y = sum(map(len, fam.values())), sum(map(sum, fam.values()))
    out += [f"all | {y} | {n} | {y / n:.3f}", f"splits not settled: {split}", "", "judged not true: id, family, game, ply, label, sentence, why", *bad]
    (C.SCRATCH / "b_true.out").write_text("\n".join(out) + "\n")
    print("\n".join(out))
    return 0


def main() -> int:
    C.as_packaged()
    MARKS.mkdir(parents=True, exist_ok=True)
    rnd = int(sys.argv[sys.argv.index("--round") + 1]) if "--round" in sys.argv else 1
    return {"tac": lambda: pack_tac(rnd), "count-tac": lambda: count_tac(rnd), "true": pack_true, "count-true": count_true}[sys.argv[1]]()


if __name__ == "__main__":
    raise SystemExit(main())
