"""CHAIN-1: the tests' positions with their searches, so no test needs an engine (tests/data/chain1_cases.json, read by tests/test_chain1.py).

    python tools/chain1/cases.py        # the positions below, found in the silent files (or in the prompt's fixtures), judged with the app's engine; no game id is written
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.chain1 import common as K  # noqa: E402

OUT = K.ROOT / "tests" / "data" / "chain1_cases.json"
#: (what it shows, the board, the move played)
CASES = [
    ("the prompt's free rook (SHIP-3 C3)", "r3kb1r/1p4pp/3p1p2/p1pPp3/P1P5/3P1Q2/1q3PPP/R1B2RK1 b kq - 1 15", "15...Qd4"),
    ("the prompt's uncovered attack (SHIP-3 C3)", "r1bqkbnr/pp1p1ppp/2p5/1B6/3pP1Q1/8/PPPP1PPP/RNB1K2R w KQkq - 0 6", "6.Bc4"),
    ("the prompt's: a knight fork", "r2qr1k1/pp3pbp/3p1np1/2nPp3/2P1P3/2Q3PP/P2N1PB1/R1B1R1K1 w - - 0 16", "16.Qb4"),
    ("the prompt's chain: a trapped queen", "r2qnrk1/ppp2ppp/2npb2B/2b1p3/4P3/2PP1NQP/PP2BPP1/RN2K2R b KQ - 6 9", "9...Qf6"),
    ("the prompt's chain: a pin, out of a check", "r1b1k2r/pp1p1ppp/2nq4/8/2BpQ3/P7/1PP2PPP/R3K2R b KQkq - 0 13", "13...Ne5"),
    ("silent, rightly: his own line takes the knight a move later", "r1b1r1k1/1p2qp1p/1np3p1/p7/P1PBB1P1/1P2PQ1P/5P2/2KR3R w - - 3 19", "19.Bxc6"),
    ("silent: another answer saves it", "r1bqk2r/p3npbp/2p1p1p1/2pp4/4P3/2NP1N2/PPP2PPP/R1BQR1K1 w kq - 0 9", "9.Be3"),
    ("a chain: a rook trapped by a check and a quiet king move", "4R3/P4pkp/5p2/8/5KPr/8/8/7b b - - 2 50", "50...Kg6"),
    ("silent, no tactic: the queen drawn off its rook", "rnb1k1nr/pp1p1ppp/8/q1B1p3/2P5/1PN5/P1P1PPPP/R2QKBNR b KQkq - 0 6", "6...Qxc5"),
    ("a chain: a check, then a fork", "1q1r2k1/p6p/4p1p1/P1p2p2/Rb6/6N1/5PPP/1Q4K1 w - - 0 26", "26.Qb2"),
    ("a free knight in a pawn ending, whatever the score makes of it", "8/2k5/8/6n1/6K1/1P5P/8/8 w - - 2 55", "55.h4"),
    ("a rook for a bishop", "2rr2k1/5p1p/1B4p1/p1p5/P1P3PP/1P2Pb2/1K3P1R/6R1 w - - 3 27", "27.Kc2"),
    ("two rooks forked: one of them, whichever", "1r3rk1/p1p1pp1p/2p3p1/4N3/2P5/7P/P2BK1P1/2R5 b - - 2 18", "18...Rfd8"),
    ("his own piece walks into a pin", "r2qr1k1/p4ppp/2n2n2/8/8/2Q5/PPPP1PPP/R1B1K1NR w KQ - 1 13", "13.Ne2"),
    ("silent: the capture is answered by one as good (7.Bxd8 Bb4+)", "r1bqkb1r/pppn1ppp/5n2/3p2B1/3P4/2N5/PP2PPPP/R2QKBNR w KQkq - 2 6", "6.Nxd5"),
    ("silent: his own capture won as much", "rnbqkb1r/5pp1/2pp1n1p/p3p3/1N2P3/1B1P1N2/PPP2PPP/R1BQ1RK1 w kq - 0 10", "10.Nxc6"),
    ("silent: a rook each (33...Kxd7)", "8/3pkp2/pbp1r2p/1p3Q2/1Pn5/2P3P1/P4PB1/3R2K1 b - - 0 31", "31...Rf6"),
    ("silent: his own move makes the same fork", "r3r1k1/1bpqppbp/pp4p1/8/PPQ5/2NP1P1P/2P3P1/R1B2RK1 b - - 0 17", "17...Bd4+"),
    ("silent: a queen or a knight, the same pawn", "3r4/P7/8/8/R4B2/5kPK/7P/8 w - - 3 50", "50.a8=N"),
    ("the price said: the rook for a bishop", "rr4k1/5p1p/6p1/2p5/2B1Q3/1Pq1P1P1/5PP1/3R2K1 b - - 0 28", "28...Re8"),
    ("the price said: a pawn takes and is taken", "r2qkb1r/ppp3pp/3ppn2/6B1/3pP3/2NP1Q2/PPP2PPP/R3K2R b KQkq - 1 9", "9...e5"),
    ("silent: there before his move", "r1bk1r2/p6R/1p2p1Q1/8/8/2Pp4/PP1N1qP1/R6K b - - 1 27", "27...Qxd2"),
]


def items() -> dict:
    """The silent files' rows by (board, move); the prompt's that are not silent today, from the shared copy."""
    out = {}
    for p in sorted(K.DATA.glob("silent.*.jsonl")):
        for r in map(json.loads, open(p)):
            out[r["fen"], r["uci"]] = r
    from tools.why0 import common as WC
    want = {f for _, f, _ in CASES} - {f for f, _ in out}
    rows = [r for r in K.rows("b13") if r["corpus"] == "his" and r["fen"] in want]
    runs = {str(r[2]): r for r in WC.owner_runs(K.C.COPY)}
    from zugzwang.core.chain import app as CH
    for r in rows:
        g = WC.owner_game(runs[str(r["key"])], K.C.COPY)
        by = {m.ply: m for m in g.plies}
        out[r["fen"], by[r["ply"]].played_uci] = CH.item(by, r["ply"], g.final_lines)
    return out


def main() -> int:
    import chess

    from zugzwang.core.chain import item as IT
    from zugzwang.core.chain import prove as PR
    I, eng, out = items(), K.Engine("cases"), []
    keep = ("fen", "uci", "best", "pv", "after", "sb", "sa", "prev", "reply", "reply_label", "reply_best", "next")
    for what, fen, said in CASES:
        b = chess.Board(fen)
        m = b.parse_san(said.split("...")[-1].split(".")[-1])
        it = {k: I[fen, m.uci()].get(k) for k in keep}
        searches: dict = {}

        def many(board, n):
            return searches.setdefault(f"{board.fen()}|{n}", eng.multi(board, n, PR.DEPTH))

        def test(board, move=None):
            return searches.setdefault(f"{board.fen()}|{move.uci() if move else ''}|test", eng.test(board, move))
        off = IT.OFF
        IT.OFF = frozenset()                      # what it would say with no kind turned off (H11), and its searches
        with_all = IT.judge(it, many, test).get("sentence")
        IT.OFF = off
        r = IT.judge(it, many, test)
        out.append({"what": what, "item": it, "says": r.get("sentence"), "without_off": with_all, "silent": r.get("silent"), "span": r.get("span"), "kind": r.get("kind"), "marks": r.get("marks"), "searches": searches})
        print(f"{what}\n    {r.get('sentence') or 'silent: ' + r['silent']}")
    eng.close()
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(out, indent=None, separators=(",", ":")) + "\n", encoding="utf-8")
    print(OUT.stat().st_size, "bytes")
    return 0


if __name__ == "__main__":
    K.C.as_packaged()
    raise SystemExit(main())
