"""WHY-0 B: the five kinds, measured raw (WHY.md "The five kinds: definitions and tests"). Engine: Stockfish 18.

    python tools/why0/reasons.py <items.jsonl> <out.jsonl> [workers=4] [--depth D]

For every item (one JSON line of tools/why0/population.py's files, with its stored line after the move) this records what the
decisions need and no decision: B1 (MultiPV K at P, and `searchmoves` for x when it is not among them), B2 (the pass), and per move y
(x and each alternative) the raw values of each kind's test; the x-only tests (prepares, frees) with the alternatives' checks for every
candidate a decision at any grid value could use; the board features (the vocabulary's and POS-3's candidates); the disagreement flags
against the stored line; and every search's seconds by the kind it served. tools/why0/decide.py applies the thresholds. One engine per
worker at one thread, Hash 64 MB, `ucinewgame` once per item. Resumes: items already in <out> are skipped.
"""
from __future__ import annotations

import json
import sys
import time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import chess  # noqa: E402
import chess.engine  # noqa: E402

from zugzwang.core import coach as CO  # noqa: E402
from zugzwang.core.classification import win_prob  # noqa: E402
from zugzwang.core.pv_reading import read_line  # noqa: E402
from zugzwang.positional import features as Fe  # noqa: E402
from zugzwang.positional import tight  # noqa: E402
from zugzwang.positional.context import see  # noqa: E402

from tools.why0 import common as CM  # noqa: E402

DEPTH = 14
K = 8
GRID_MIN = 0.03          # the smallest grid value of delta: an x-only candidate below it can never fire
VALUE = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}
#: POS-3's candidate features (features.FUNCS less the vocabulary and the controls), with their direction for their owner:
#: +1 an asset (more is better for its side), -1 a liability (more is worse)
POS3 = {"protected_passed": 1, "outpost": 1, "bishop_pair": 1, "open_file_held": 1, "half_open_file_held": 1, "space": 1,
        "minors_developed": 1, "castled": 1, "king_shield": 1,
        "isolated": -1, "doubled": -1, "backward": -1, "pawn_islands": -1, "hanging_pawns": -1, "bad_bishop": -1,
        "restricted_piece": -1, "king_open_files": -1, "king_stuck": -1}

ENG = None
BASE_ONLY = "--base-only" in sys.argv     # the noise run: B1 and B2 only (WHY.md "Thresholds")


class Engine:
    def __init__(self, depth: int) -> None:
        self.e = chess.engine.SimpleEngine.popen_uci(str(CM.STOCKFISH))
        self.e.configure({"Threads": 1, "Hash": 64})
        self.depth = depth
        self.game = None
        self.cost: dict = defaultdict(float)
        self.n: dict = defaultdict(int)

    def new_item(self) -> None:
        self.game = object()
        self.cost = defaultdict(float)
        self.n = defaultdict(int)

    def search(self, board: chess.Board, pov: bool, tag: str, multipv: int = 1, root=None) -> list[tuple[str, float, list]]:
        """[(first move, WP for pov, line)] best first; [] on a finished game (value(): the result)."""
        if board.is_game_over():
            return []
        t0 = time.monotonic()
        kw = {"multipv": multipv} if multipv > 1 else {}
        if root is not None:
            kw["root_moves"] = root
        infos = self.e.analyse(board, chess.engine.Limit(depth=self.depth), game=self.game, **kw)
        self.cost[tag] += time.monotonic() - t0
        self.n[tag] += 1
        if isinstance(infos, dict):
            infos = [infos]
        out = []
        for info in infos:
            pv = [m.uci() for m in info.get("pv", [])]
            sc = info.get("score")
            if not pv or sc is None:
                continue
            s = sc.pov(pov)
            out.append((pv[0], win_prob(s.score(), s.mate()), pv))
        return out


def terminal(board: chess.Board, pov: bool) -> float:
    if board.is_checkmate():
        return 0.0 if board.turn == pov else 1.0
    return 0.5


def value(board: chess.Board, pov: bool, tag: str) -> tuple[float, list]:
    if board.is_game_over():
        return terminal(board, pov), []
    got = ENG.search(board, pov, tag)
    if not got:
        return 0.5, []
    return got[0][1], got[0][2]


def replay(board: chess.Board, ucis) -> chess.Board | None:
    b = board.copy(stack=False)
    for u in ucis:
        try:
            m = chess.Move.from_uci(u)
        except ValueError:
            return None
        if m not in b.legal_moves:
            return None
        b.push(m)
    return b


def san_line(board: chess.Board, ucis, n: int = 99) -> list[str]:
    b = board.copy(stack=False)
    out = []
    for u in ucis[:n]:
        m = chess.Move.from_uci(u)
        if m not in b.legal_moves:
            break
        out.append(b.san(m))
        b.push(m)
    return out


# ---------------------------------------------------------------- board features

def king_flights(board: chess.Board, king_side: bool) -> list[int]:
    """The king's flight squares: next to it, not holding a piece of its own side, not attacked by the other side."""
    k = board.king(king_side)
    if k is None:
        return []
    b = board.copy(stack=False)
    b.remove_piece_at(k)            # a square behind the king on a slider's line is not a flight
    out = []
    for sq in chess.scan_forward(chess.BB_KING_ATTACKS[k]):
        p = board.piece_at(sq)
        if p is not None and p.color == king_side:
            continue
        if b.attackers_mask(not king_side, sq):
            continue
        out.append(sq)
    return out


def vocab(board: chess.Board, S: bool) -> dict:
    O = not S
    passed = Fe.passed(board, S)
    return {"passed": sum(Fe.rel_rank(s, S) for s in passed), "passed_sq": passed,
            "rook7": len(Fe.rook_on_seventh(board, S)), "katt": Fe.king_attackers(board, O),
            "mob": len(Fe.mobility_moves(board, S)), "omob": len(Fe.mobility_moves(board, O)),
            "kfl": king_flights(board, O)}


def improves(before: dict, after: dict, P: chess.Board, y: chess.Move, weak: list[int]) -> dict:
    """Each vocabulary feature's change in S's favour (positive = favour) with what the sentence names."""
    out = {"passed": after["passed"] - before["passed"], "rook_on_seventh": after["rook7"] - before["rook7"],
           "king_attackers": len(after["katt"]) - len(before["katt"]), "mobility": after["mob"] - before["mob"],
           "restricts": before["omob"] - after["omob"], "king_squares": len(before["kfl"]) - len(after["kfl"])}
    pt = P.piece_type_at(y.from_square)
    out["weak_square"] = 1 if pt in (chess.KNIGHT, chess.BISHOP) and y.to_square in weak else 0
    if pt in Fe.MOVERS and not P.is_castling(y):
        a = P.copy(stack=False)
        a.push(y)
        out["piece_mobility"] = len(Fe.safe_moves(a, y.to_square)) - len(Fe.safe_moves(P, y.from_square))
    else:
        out["piece_mobility"] = 0
    det = {"passed_new": sorted(set(after["passed_sq"]) - set(before["passed_sq"])),
           "katt_after": len(after["katt"]),
           "kfl_taken": sorted(set(before["kfl"]) - set(after["kfl"]))}
    return {"d": out, "det": det}


def pos3(board: chess.Board, S: bool) -> dict:
    return {n: (Fe.value(n, Fe.FUNCS[n](board, S)), Fe.value(n, Fe.FUNCS[n](board, not S))) for n in POS3}


def pos3_delta(before: dict, after: dict) -> dict:
    """Per candidate feature: (the change in S's favour on S's side, on O's side)."""
    out = {}
    for n, sign in POS3.items():
        own = sign * (after[n][0] - before[n][0])
        theirs = -sign * (after[n][1] - before[n][1])
        out[n] = (own, theirs)
    return out


def move_type(P: chess.Board, y: chess.Move, prev_capture_sq: int | None) -> str:
    pt = P.piece_type_at(y.from_square)
    if P.is_castling(y):
        return "castling"
    if P.is_capture(y):
        return "recapture" if prev_capture_sq is not None and y.to_square == prev_capture_sq else "capture"
    if P.gives_check(y):
        return "check"
    if pt == chess.PAWN:
        return "pawn"
    if pt in (chess.KNIGHT, chess.BISHOP) and chess.BB_SQUARES[y.from_square] & (Fe.START[P.turn][chess.KNIGHT]
                                                                                   | Fe.START[P.turn][chess.BISHOP]):
        return "development"
    if pt == chess.KING:
        return "king"
    if Fe.rel_rank(y.to_square, P.turn) < Fe.rel_rank(y.from_square, P.turn):
        return "retreat"
    return "other"


def lost_material(board: chess.Board, line, S: bool) -> tuple[float, str | None]:
    """S's material change along the line from the board (negative = S lost), and the largest S piece taken in it."""
    lr = read_line(board.fen(), line, S, 0)
    biggest = None
    for st in lr.steps:
        if st.captured and (st.captured.isupper() == S):
            pt = chess.Piece.from_symbol(st.captured).piece_type
            if biggest is None or VALUE[pt] > VALUE[biggest]:
                biggest = pt
    return round(lr.settled_end - lr.balance_start, 1), (chess.piece_name(biggest) if biggest else None)


# ---------------------------------------------------------------- one item

def best_capture_of(board: chess.Board, sq: int) -> tuple[chess.Move | None, int]:
    best, bv = None, 0
    for m in board.legal_moves:
        if m.to_square == sq and board.is_capture(m):
            v = see(board, m)
            if v > bv:
                best, bv = m, v
    return best, bv


def where_after(P: chess.Board, y: chess.Move, sq: int) -> int:
    """Where the piece on sq stands after y (castling moves the rook too)."""
    if y.from_square == sq:
        return y.to_square
    if P.is_castling(y):
        rank = chess.square_rank(y.from_square)
        ks = chess.square_file(y.to_square) > chess.square_file(y.from_square)
        if sq == chess.square(7 if ks else 0, rank):
            return chess.square(5 if ks else 3, rank)
    return sq


def analyse_item(it: dict) -> dict:
    t_item = time.monotonic()
    P = chess.Board(it["fen"])
    S = P.turn
    O = not S
    x = chess.Move.from_uci(it["uci"])
    out = {k: it[k] for k in ("key", "source", "half", "ply", "form", "uci", "label", "played_label", "phase", "colour",
                               "order", "fen")}
    out["in_check"] = P.is_check()
    if P.is_check():
        return out
    ENG.new_item()
    # B1
    top = ENG.search(P, S, "base", multipv=K)
    V = {u: v for u, v, _ in top}
    PV = {u: pv for u, _, pv in top}
    out["x_rank"] = next((i for i, (u, _, _) in enumerate(top) if u == it["uci"]), None)
    if it["uci"] not in V:
        got = ENG.search(P, S, "base", root=[x])
        if got:
            V[it["uci"]] = got[0][1]
            PV[it["uci"]] = got[0][2]
    if it["uci"] not in V:
        out["error"] = "no value for x"
        return out
    out["V"] = V
    out["vbest"] = top[0][1]
    out["pv"] = PV
    moves = [it["uci"]] + [u for u, _, _ in top if u != it["uci"]]
    out["moves"] = moves
    # B2: the pass
    nf = CO.null_fen(it["fen"])
    out["pass"] = None
    N = None
    if nf is not None:
        N = chess.Board(nf)
        vp, pvp = value(N, S, "base")
        lr = read_line(nf, pvp, O, 0) if pvp else None
        out["pass"] = {"V": vp, "pv": pvp, "proven": bool(lr is not None and CO.proven(lr)),
                       "t_san": san_line(N, pvp, 1)[0] if pvp else None}
    if BASE_ONLY:
        out["cost"] = {k: round(v, 4) for k, v in ENG.cost.items()}
        return out
    afters = {}
    for u in moves:
        a = P.copy(stack=False)
        a.push(chess.Move.from_uci(u))
        afters[u] = a
    # 1 prevents: per y, the threat t after y
    prev = {}
    if out["pass"] and out["pass"]["pv"]:
        t = out["pass"]["pv"][0]
        tm = chess.Move.from_uci(t)
        for u in moves:
            a = afters[u]
            if tm not in a.legal_moves:
                prev[u] = {"illegal": True}
                continue
            a2 = a.copy(stack=False)
            a2.push(tm)
            w, pvw = value(a2, S, "prevents" if u == it["uci"] else "alt_prevents")
            lr = read_line(a.fen(), [t] + pvw, O, 0)
            prev[u] = {"illegal": False, "W": w, "proven": bool(CO.proven(lr))}
    out["prevents"] = prev
    # 3 saves: S's pieces O could win after a pass
    saves = []
    if N is not None:
        for sq in chess.scan_forward(N.occupied_co[S] & ~N.kings):
            c, cv = best_capture_of(N, sq)
            if c is None or cv < 1:
                continue
            n2 = N.copy(stack=False)
            n2.push(c)
            wc, _ = value(n2, S, "saves")
            ent = {"sq": sq, "piece": chess.piece_name(N.piece_type_at(sq)), "c": c.uci(), "c_san": N.san(c),
                   "see": cv, "Wc": wc, "after": {}}
            for u in moves:
                a = afters[u]
                y = chess.Move.from_uci(u)
                s2 = where_after(P, y, sq)
                if a.color_at(s2) != S:
                    ent["after"][u] = {"gone": True}         # cannot happen for a legal y; kept for safety
                    continue
                c2, cv2 = best_capture_of(a, s2)
                if c2 is None or cv2 < 1:
                    ent["after"][u] = {"safe_board": True, "sq": s2}
                    continue
                a3 = a.copy(stack=False)
                a3.push(c2)
                w2, _ = value(a3, S, "saves" if u == it["uci"] else "alt_saves")
                ent["after"][u] = {"safe_board": False, "sq": s2, "c": c2.uci(), "W": w2}
            saves.append(ent)
    out["saves"] = saves
    # 2 prepares and 4 frees: along x's line
    pvx = PV[it["uci"]]
    prep, frees = [], []
    xsq = x.to_square
    x_piece = P.piece_at(x.from_square)
    f = x.from_square
    b = P.copy(stack=False)
    for k, u in enumerate(pvx):
        m = chess.Move.from_uci(u)
        if m not in b.legal_moves:
            break
        if k >= 2 and k % 2 == 0:
            route = (m.from_square == xsq)
            ent = {"k": k, "s": u, "s_san": b.san(m), "route": route}
            Qp = replay(N, pvx[1:k]) if N is not None else None
            ent["replay"] = Qp is not None
            ent["legal"] = bool(Qp is not None and m in Qp.legal_moves)
            if not route and ent["legal"] and out["pass"] is not None and not Qp.is_game_over():
                vb, _ = value(Qp, S, "prepares")
                q2 = Qp.copy(stack=False)
                q2.push(m)
                vs, pvs = value(q2, S, "prepares")
                ent["loss"] = round(vb - vs, 4)
                ent["proven_Q"] = bool(CO.proven(read_line(b.fen(), pvx[k:], S, 0)))
                ent["lost"], ent["lost_piece"] = lost_material(Qp, [u] + pvs, S)
                if ent["loss"] >= GRID_MIN:
                    alts = {}
                    for a_u in moves[1:]:
                        Qa = replay(P, [a_u] + pvx[1:k])
                        if Qa is None or m not in Qa.legal_moves or Qa.is_game_over():
                            alts[a_u] = None
                            continue
                        va, _ = value(Qa, S, "alt_prepares")
                        qa2 = Qa.copy(stack=False)
                        qa2.push(m)
                        vsa, _ = value(qa2, S, "alt_prepares")
                        alts[a_u] = round(va - vsa, 4)
                    ent["alts"] = alts
            prep.append(ent)
            # frees: another piece's path through f
            if not route:
                path = [m.to_square]
                pt = b.piece_type_at(m.from_square)
                if pt in (chess.BISHOP, chess.ROOK, chess.QUEEN):
                    path += list(chess.scan_forward(chess.between(m.from_square, m.to_square)))
                if f in path and b.piece_at(f) is None and x_piece is not None:
                    test = b.copy(stack=False)
                    test.set_piece_at(f, x_piece)
                    blocked = m not in test.legal_moves
                    fe = {"k": k, "s": u, "s_san": b.san(m), "blocked": blocked,
                          "piece": chess.piece_name(pt), "from": chess.square_name(m.from_square),
                          "onto": m.to_square == f}
                    if blocked:
                        got = ENG.search(b, S, "frees", multipv=2)
                        if len(got) >= 2 and got[0][0] == u:
                            fe["gap"] = round(got[0][1] - got[1][1], 4)
                        elif len(got) == 1 and got[0][0] == u:
                            fe["gap"] = 1.0          # the only legal move
                        else:
                            fe["gap"] = None         # the engine no longer plays it here
                    frees.append(fe)
        if m.from_square == xsq:
            xsq = m.to_square
        elif m.to_square == xsq and b.color_at(xsq) != b.turn:
            xsq = None if b.turn != S else xsq
        b.push(m)
    out["prepares"] = prep
    out["frees"] = frees
    out["f"] = f
    # 5 improves, and POS-3's candidates, board only
    before = vocab(P, S)
    weak = tight.weak_squares(P, S)
    p3b = pos3(P, S)
    imp, p3 = {}, {}
    for u in moves:
        y = chess.Move.from_uci(u)
        imp[u] = improves(before, vocab(afters[u], S), P, y, weak)
        p3[u] = pos3_delta(p3b, pos3(afters[u], S))
    out["improves"] = imp
    out["pos3"] = p3
    # "recapture" needs the position before the previous move, which the item does not carry: judge.attach decides it from the
    # population's previous item (check-B round 1: the test here was always true)
    out["move_type"] = move_type(P, x, None)
    # disagreement with the stored line after x
    sl = it.get("stored_after") or []
    ax = afters[it["uci"]]
    dis = {"stored": sl[:6]}
    if out["pass"] and out["pass"]["pv"]:
        dis["prevents"] = bool(sl) and sl[0] == out["pass"]["pv"][0]
    dis["saves"] = {}
    for ent in saves:
        s2 = ent["after"].get(it["uci"], {}).get("sq")
        if s2 is None:
            continue
        bb = ax.copy(stack=False)
        taken = False
        for u in sl[:3]:
            mv = chess.Move.from_uci(u)
            if mv not in bb.legal_moves:
                break
            if bb.turn == O and mv.to_square == s2 and bb.is_capture(mv) and see(bb, mv) >= 1:
                taken = True
                break
            if bb.turn == S and mv.from_square == s2:
                s2 = mv.to_square
            bb.push(mv)
        dis["saves"][str(ent["sq"])] = taken
    dis["line"] = {str(e["k"]): (len(sl) > e["k"] - 1 and sl[e["k"] - 1] == e["s"]) for e in prep}
    b2 = replay(ax, sl[:2])
    if b2 is not None:
        later = improves(before, vocab(b2, S), P, x, weak)["d"]
        # weak_square and piece_mobility are read from P and P+x only, so here they always survive: decide._later_lost
        # judges those two on the board after the two plies (check-B round 1)
        dis["improves"] = {k: v > 0 for k, v in later.items()}
    out["disagree"] = dis
    out["cost"] = {k: round(v, 4) for k, v in ENG.cost.items()}
    out["searches"] = dict(ENG.n)
    out["seconds"] = round(time.monotonic() - t_item, 3)
    return out


def _init(depth: int) -> None:
    global ENG
    ENG = Engine(depth)


def _one(it: dict) -> str:
    try:
        return json.dumps(analyse_item(it), separators=(",", ":"))
    except Exception as exc:                     # recorded, not hidden: the report counts them
        return json.dumps({"key": it["key"], "ply": it["ply"], "form": it["form"], "uci": it["uci"],
                           "order": it["order"], "error": repr(exc)})


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    depth = DEPTH
    if "--depth" in sys.argv:
        depth = int(sys.argv[sys.argv.index("--depth") + 1])
        args = [a for a in args if a != str(depth)]
    src, dst = Path(args[0]), Path(args[1])
    workers = int(args[2]) if len(args) > 2 else 4
    its = [json.loads(line) for line in open(src)]
    done = set()
    if dst.exists():
        done = {json.loads(line)["order"] for line in open(dst)}
    todo = [it for it in its if it["order"] not in done]
    print(f"{len(its)} items, {len(done)} done, {len(todo)} to run; {workers} engines at one thread, depth {depth}, K {K}",
          flush=True)
    t0 = time.monotonic()
    ex = ProcessPoolExecutor(workers, initializer=_init, initargs=(depth,))
    with open(dst, "a") as f:
        for i, line in enumerate(ex.map(_one, todo, chunksize=1), 1):
            f.write(line + "\n")
            f.flush()
            if i % 100 == 0:
                print(f"  {i}/{len(todo)}, {time.monotonic() - t0:.0f} s", flush=True)
    print(f"wall {time.monotonic() - t0:.0f} s", flush=True)
    CM.finish(ex)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
