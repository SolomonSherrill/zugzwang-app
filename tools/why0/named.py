"""WHY-0 D2: the named cases (WHY.md "D: the owner's read and the named cases"). Engine: Stockfish 18, as tools/why0/reasons.py.

    python tools/why0/named.py <delta> <theta> > review/scratch/why0/named.out

Each case is a position of his games on the copy (platform game id + ply) and a move: the move played or the engine's best at the ply,
or a move of the stored best line at that ply (the plan line's move the earlier reads named), or another move there (Q13's a5). For
each: what every kind says (fires or not, with its raw figures), every reason's weight and sentence, the main point, the pairwise main
point. The thresholds are half A's choice (judge.py prints them); nothing here is tuned for a case.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import chess  # noqa: E402

from tools.why0 import common as CM  # noqa: E402
from tools.why0 import decide as D  # noqa: E402
from tools.why0 import reasons as RS  # noqa: E402

#: The cases (case, platform game id, ply, how the move is found, the move, what the earlier read said) are in
#: review/scratch/why0/named.cases.tsv: game ids stay out of the published tree (the public scan).
CASES_TSV = ROOT / "review" / "scratch" / "why0" / "named.cases.tsv"


def load_cases() -> list[tuple]:
    out = []
    for line in open(CASES_TSV):
        if line.startswith("#") or line.startswith("case\t"):
            continue
        name, key, ply, how, uci, note = line.rstrip("\n").split("\t")
        out.append((name, key, int(ply), how, uci or None, note))
    return out


def find_game(key: str) -> CM.Game:
    for row in CM.owner_runs():
        k = f"friends:{row[2]}" if row[3] == "friends" else str(row[2])
        if k == key:
            return CM.owner_game(row)
    raise KeyError(key)


def build(case) -> dict:
    name, key, ply, how, uci, note = case
    g = find_game(key)
    by = {m.ply: m for m in g.plies}
    m = by[ply]
    fen, stored = m.fen_before, []
    if how == "played":
        uci, form = m.played_uci, "played"
        stored = CM.stored_after(g, ply, "played")
    elif how == "alt":
        form = "alt"
    else:
        pv = (m.pv_uci or "").split()
        if uci is None:
            uci = pv[0]
        k = pv.index(uci)
        b = chess.Board(fen)
        for u in pv[:k]:
            b.push_uci(u)
        fen, form, stored = b.fen(), f"line:{k}", pv[k + 1:]
    return {"key": key, "source": "owner", "half": g.half, "ply": ply, "form": form, "uci": uci, "label": "-",
            "played_label": m.classification, "phase": "-", "colour": "white" if chess.Board(fen).turn else "black",
            "order": name, "fen": fen, "stored_after": stored, "case": name, "note": note,
            "prev_uci": by[ply - 1].played_uci if how == "played" and ply - 1 in by else None}


def fmt_w(w) -> str:
    if w is None:
        return "no claim (no near-minimal alternative)"
    return f"{w['w']:.3f} vs {w['alt']} (other reasons lost {w['lost']})"


def main() -> int:
    delta, theta = float(sys.argv[1]), float(sys.argv[2])
    RS._init(RS.DEPTH)
    print(f"# WHY-0 D2, the named cases: delta {delta}, theta {theta} (half A's choice), depth {RS.DEPTH}, K {RS.K}; keys: "
          f"platform game id + ply (+ the line's index)")
    for case in load_cases():
        it = build(case)
        r = RS.analyse_item(it)
        P = chess.Board(it["fen"])
        print(f"\n## {it['case']} ({it['key']}, ply {it['ply']}, {it['form']}): {D.numbered(P, it['uci'])}")
        print(f"   {it['note']}")
        print(f"   FEN {it['fen']}")
        if r.get("in_check"):
            print("   in check: no claim")
            continue
        print(f"   engine: V(move) {r['V'][it['uci']]:.3f}, best {r['vbest']:.3f} (rank {r['x_rank']}); line "
              f"{D.line_san(P, r['pv'][it['uci']])}")
        p = r.get("pass")
        if p:
            print(f"   pass: V {p['V']:.3f}, the threat {p['t_san']} (proven {p['proven']}); zugzwang {D.zugzwang(r)}")
        else:
            print("   pass: none (the null position is invalid)")
        # every kind, raw
        x = it["uci"]
        if p and p["pv"]:
            e = r["prevents"].get(x)
            print(f"   prevents: {D.prevents_has(r, x, delta)} (threat proven {p['proven']}, swing {r['vbest'] - p['V']:.3f}; after the "
                  f"move: {e})")
        for ent in r["saves"]:
            print(f"   saves {ent['piece']} on {chess.square_name(ent['sq'])} ({ent['c_san']} SEE {ent['see']}, V after it "
                  f"{ent['Wc']:.3f}): could be won {D.saves_could(r, ent, delta)}, safe after {D.saves_has(r, ent, x, delta)} "
                  f"{ent['after'].get(x)}")
        if not r["saves"]:
            print("   saves: nothing of the mover's could be won after a pass")
        for e in r["prepares"]:
            print(f"   prepares candidate {e['s_san']} (k {e['k']}): route {e['route']}, replay {e['replay']}, legal {e['legal']}, "
                  f"loss {e.get('loss')}, proven {e.get('proven_Q')}, lost {e.get('lost')} {e.get('lost_piece')}")
        for e in r["frees"]:
            print(f"   frees candidate {e['s_san']} (k {e['k']}): {e}")
        if not r["frees"]:
            print("   frees: no later move of another piece through the square it leaves")
        print(f"   improves: {r['improves'][x]['d']}")
        mp = D.main_point(r, delta, theta)
        for rid, info in mp["R"].items():
            w = mp["W"][rid]
            print(f"   reason {rid}: {D.sentence(r, rid, info)} weight "
                  f"{fmt_w(w)}"
                  f"; disagrees with the stored line: {D.disagrees(r, rid)}")
        print(f"   MAIN POINT: {mp['main']} -> " + (D.sentence(r, mp['main'], mp['R'][mp['main']]) + " (" +
              D.evidence(r, mp['W'][mp['main']]) + ")" if mp['main'] else "unnamed"))
        pp, pw = D.pairwise_point(r, mp["R"], mp["W"], delta, theta)
        print(f"   pairwise main point: {pp}; pairwise weights {({f'{k[0]}:{k[1]}': (None if v is None else round(v, 3)) for k, v in pw.items()})}")
        print(f"   cost {r['seconds']} s; searches {r['searches']}")
    RS.ENG.e.quit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
