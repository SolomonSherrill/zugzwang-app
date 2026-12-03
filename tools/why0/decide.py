"""WHY-0: the decisions over tools/why0/reasons.py's raw records (WHY.md "The five kinds", "The main point"). No engine.

Every function takes the thresholds (delta, theta) as arguments, so half A can choose them and half B be judged at them, and the
grid's neighbours be printed beside, from the same raw records.
"""
from __future__ import annotations

import chess

from zugzwang.positional import features as Fe

KINDS = ("prevents", "prepares", "saves", "frees", "improves")
SPECIFIC = {"saves": 0, "frees": 1, "prepares": 2, "prevents": 3, "improves": 4}     # ties within TIE: the more specific
TIE = 0.01
ZUGZWANG = 0.02
FEATURES = ("passed", "weak_square", "king_attackers", "rook_on_seventh", "mobility", "piece_mobility", "restricts",
            "king_squares")
NAMES = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop", chess.ROOK: "rook", chess.QUEEN: "queen",
         chess.KING: "king"}


def zugzwang(r: dict) -> bool:
    p = r.get("pass")
    return bool(p) and p["V"] >= r["vbest"] + ZUGZWANG


def pass_ok(r: dict) -> bool:
    return bool(r.get("pass")) and not zugzwang(r)


# ---------------------------------------------------------------- the tests, per move y

def _threat(r: dict, delta: float) -> tuple[bool, bool]:
    p = r["pass"]
    if not p["pv"]:
        return False, False
    return bool(p["proven"]), (r["vbest"] - p["V"]) >= delta


def prevents_has(r: dict, y: str, delta: float) -> bool:
    if not pass_ok(r):
        return False
    fp, fs = _threat(r, delta)
    if not (fp or fs):
        return False
    e = r["prevents"].get(y)
    if e is None:
        return False
    if e["illegal"]:
        return True
    return (fp and not e["proven"]) or (fs and e["W"] >= r["pass"]["V"] + delta)


def saves_could(r: dict, ent: dict, delta: float) -> bool:
    return (r["vbest"] - ent["Wc"]) >= delta


def saves_has(r: dict, ent: dict, y: str, delta: float) -> bool:
    if not pass_ok(r) or not saves_could(r, ent, delta):
        return False
    a = ent["after"].get(y)
    if a is None or a.get("gone"):
        return False
    return bool(a.get("safe_board")) or a["W"] >= ent["Wc"] + delta


def prepares_first(r: dict, delta: float) -> dict | None:
    if not pass_ok(r):
        return None
    for e in r["prepares"]:
        if not e["route"] and e.get("loss") is not None and e["loss"] >= delta:
            return e
    return None


def frees_first(r: dict, delta: float) -> dict | None:
    for e in r.get("frees") or []:
        if e.get("blocked") and e.get("gap") is not None and e["gap"] >= delta:
            return e
    return None


def reasons_of_x(r: dict, delta: float) -> dict:
    """x's reasons at delta: id -> what the sentence and the checks need. Empty in check."""
    if r.get("in_check") or r.get("error") or "V" not in r:
        return {}
    x = r["uci"]
    out = {}
    if prevents_has(r, x, delta):
        out[("prevents", r["pass"]["pv"][0])] = {"kind": "prevents"}
    for ent in r["saves"]:
        if saves_has(r, ent, x, delta):
            out[("saves", ent["sq"])] = {"kind": "saves", "ent": ent}
    e = prepares_first(r, delta)
    if e is not None:
        out[("prepares", e["k"])] = {"kind": "prepares", "ent": e}
    e = frees_first(r, delta)
    if e is not None:
        out[("frees", e["k"])] = {"kind": "frees", "ent": e}
    for ft in FEATURES:
        if r["improves"][x]["d"].get(ft, 0) > 0:
            out[("improves", ft)] = {"kind": "improves", "feature": ft}
    return out


def has(r: dict, y: str, rid: tuple, delta: float) -> bool:
    kind, inst = rid
    if kind == "prevents":
        return prevents_has(r, y, delta)
    if kind == "saves":
        ent = next(e for e in r["saves"] if e["sq"] == inst)
        return saves_has(r, ent, y, delta)
    if kind == "prepares":
        ent = next(e for e in r["prepares"] if e["k"] == inst)
        v = (ent.get("alts") or {}).get(y)
        return v is not None and v < delta
    if kind == "frees":
        return chess.Move.from_uci(y).from_square == r["f"]
    if kind == "improves":
        return r["improves"][y]["d"].get(inst, 0) > 0
    raise KeyError(kind)


# ---------------------------------------------------------------- the main point

def near_minimal(r: dict, R: dict, drop: tuple, delta: float):
    """The alternative lacking every reason in drop, losing the fewest of x's other reasons (ties: the higher V); accepted
    when it loses at most one other. (alt, others lost) or (None, None)."""
    others = [q for q in R if q not in drop]
    best = None
    for a in r["moves"][1:]:
        if a not in r["V"]:
            continue
        if any(has(r, a, d, delta) for d in drop):
            continue
        lost = sum(1 for q in others if not has(r, a, q, delta))
        key = (lost, -r["V"][a])
        if best is None or key < best[0]:
            best = (key, a, lost)
    if best is None or best[2] > 1:
        return None, (best[2] if best else None)
    return best[1], best[2]


def weights(r: dict, R: dict, delta: float) -> dict:
    vx = r["V"][r["uci"]]
    out = {}
    for rid in R:
        a, lost = near_minimal(r, R, (rid,), delta)
        out[rid] = None if a is None else {"alt": a, "lost": lost, "w": vx - r["V"][a]}
    return out


def pick(cands: dict, theta: float):
    ok = [(rid, w) for rid, w in cands.items() if w is not None and w >= theta]
    if not ok:
        return None
    top = max(w for _, w in ok)
    near = [(rid, w) for rid, w in ok if top - w <= TIE]
    near.sort(key=lambda t: (SPECIFIC[t[0][0]], -t[1]))
    return near[0][0]


def main_point(r: dict, delta: float, theta: float) -> dict:
    R = reasons_of_x(r, delta)
    W = weights(r, R, delta)
    mp = pick({rid: (w["w"] if w else None) for rid, w in W.items()}, theta)
    return {"R": R, "W": W, "main": mp}


def pairwise_point(r: dict, R: dict, W: dict, delta: float, theta: float):
    """WHY.md "Interactions": the pairwise weight of r is the mean over r' of V(a_r') - V(a_{r,r'})."""
    if len(R) < 2:
        return None, {}
    pw = {}
    for rid in R:
        vals = []
        for q in R:
            if q == rid or W.get(q) is None:
                continue
            a2, _ = near_minimal(r, R, (rid, q), delta)
            if a2 is None:
                continue
            vals.append(r["V"][W[q]["alt"]] - r["V"][a2])
        pw[rid] = sum(vals) / len(vals) if vals else None
    return pick(pw, theta), pw


# ---------------------------------------------------------------- sentences (fixed templates)

def numbered(board: chess.Board, uci: str) -> str:
    san = board.san(chess.Move.from_uci(uci))
    n = board.fullmove_number
    return f"{n}.{san}" if board.turn == chess.WHITE else f"{n}...{san}"


def line_san(board: chess.Board, ucis, n: int = 12) -> str:
    b = board.copy(stack=False)
    out = []
    for u in ucis[:n]:
        m = chess.Move.from_uci(u)
        if m not in b.legal_moves:
            break
        san = b.san(m)
        if b.turn == chess.WHITE:
            out.append(f"{b.fullmove_number}.{san}")
        elif not out:
            out.append(f"{b.fullmove_number}...{san}")
        else:
            out.append(san)
        b.push(m)
    return " ".join(out)


def _at(board: chess.Board, ucis, k: int) -> str:
    """The k-th move of the line from board, numbered."""
    b = board.copy(stack=False)
    for u in ucis[:k]:
        b.push(chess.Move.from_uci(u))
    return numbered(b, ucis[k])


def _sqname(s) -> str:
    return chess.square_name(s) if isinstance(s, int) else str(s)


def _wins(P: chess.Board, pv: list, k: int, S: bool) -> str | None:
    """What s_j wins from Q_j by the rest of x's line, read as gate P reads it (pv_reading.read_line): "mates" or "wins the
    <piece>" (the largest O piece S takes before the hold); None when the reading names nothing."""
    from zugzwang.core.pv_reading import read_line
    Q = P.copy(stack=False)
    for u in pv[:k]:
        Q.push(chess.Move.from_uci(u))
    lr = read_line(Q.fen(), pv[k:], S, 0)
    if lr.mate:
        return "mates"
    big = _taken_by_hold(lr, S)
    if big is None:
        return None
    return f"wins the {NAMES[chess.Piece.from_symbol(big.captured).piece_type]}"


def _taken_by_hold(lr, side: bool):
    """The largest piece `side` takes up to and including the hold (pv_reading's _hold_index: the move the gain is held
    from), not later in the line (check-B round 2: a queen traded after the hold was named as won)."""
    from zugzwang.core.pv_reading import _hold_index
    k = _hold_index(lr)
    took = [st for st in lr.steps if st.captured and st.colour == side and st.index <= k]
    if not took:
        return None
    return max(took, key=lambda st: {"p": 1, "n": 3, "b": 3, "r": 5, "q": 9}[st.captured.lower()])


def _later_lost(r: dict, ft: str) -> bool | None:
    """weak_square and piece_mobility after the stored line's first two plies (WHY.md "Disagrees", improves): the moved piece
    (followed if S's next move moves it) still on its weak square / still with more safe moves than it had in P. Board only."""
    sl = ((r.get("disagree") or {}).get("stored") or [])[:2]
    P = chess.Board(r["fen"])
    x = chess.Move.from_uci(r["uci"])
    S = P.turn
    pt = P.piece_type_at(x.from_square)
    b = P.copy(stack=False)
    b.push(x)
    sq = x.to_square
    for u in sl:
        m = chess.Move.from_uci(u)
        if m not in b.legal_moves:
            return None
        if b.turn == S and m.from_square == sq:
            sq = m.to_square
        b.push(m)
    pc = b.piece_at(sq)
    if pc is None or pc.color != S or pc.piece_type != pt:
        return True
    if ft == "weak_square":
        return sq != x.to_square
    return len(Fe.safe_moves(b, sq)) - len(Fe.safe_moves(P, x.from_square)) <= 0


def _sq(n: int) -> str:
    return "square" if n == 1 else "squares"


def sentence(r: dict, rid: tuple, info: dict) -> str:
    P = chess.Board(r["fen"])
    S = P.turn
    y = numbered(P, r["uci"])
    kind, inst = rid
    colour = {chess.WHITE: "White", chess.BLACK: "Black"}
    if kind == "prevents":
        N = P.copy(stack=False)
        N.push(chess.Move.null())
        t = numbered(N, r["pass"]["pv"][0])
        if r["pass"]["proven"]:
            from zugzwang.core.pv_reading import read_line
            lr = read_line(N.fen(), r["pass"]["pv"], not S, 0)
            if lr.mate:
                return f"{y} stops {t}, which would mate."
            big = _taken_by_hold(lr, not S)
            if big is not None:
                pt = chess.Piece.from_symbol(big.captured).piece_type
                return f"{y} stops {t}, which would win the {NAMES[pt]} on {_sqname(big.to_square)}."
        return f"{y} stops {t}."
    if kind == "saves":
        ent = info["ent"]
        N = P.copy(stack=False)
        N.push(chess.Move.null())
        c = numbered(N, ent["c"])
        return f"{y} saves the {ent['piece']} on {chess.square_name(ent['sq'])}: {c} would have won it."
    if kind == "prepares":
        e = info["ent"]
        s = _at(P, r["pv"][r["uci"]], e["k"])
        tail = f"would lose the {e['lost_piece']}" if e.get("lost_piece") and (e.get("lost") or 0) <= -1 else "would be a mistake"
        won = _wins(P, r["pv"][r["uci"]], e["k"], S) if e.get("proven_Q") else None
        if won:
            return f"{y} prepares {s}, which {won}; without {y.split('.')[-1]}, {s.split('.')[-1]} {tail}."
        return f"{y} prepares {s}: without {y.split('.')[-1]}, {s.split('.')[-1]} {tail}."
    if kind == "frees":
        e = info["ent"]
        s = _at(P, r["pv"][r["uci"]], e["k"])
        f = chess.square_name(r["f"])
        if e["onto"]:
            return f"{y} frees {f} for the {e['piece']}: {s} follows."
        return f"{y} opens the way for the {e['piece']} on {e['from']}: {s} follows."
    if kind == "improves":
        ft = inst
        d = r["improves"][r["uci"]]
        n = d["d"][ft]
        m = chess.Move.from_uci(r["uci"])
        pt = P.piece_type_at(m.from_square)
        if ft == "passed":
            if pt == chess.PAWN and not P.is_capture(m) and m.from_square in Fe.passed(P, S):
                return f"{y} pushes the passed pawn to {chess.square_name(m.to_square)}."
            sq = d["det"]["passed_new"][0] if d["det"]["passed_new"] else m.to_square
            return f"{y} makes a passed pawn on {chess.square_name(sq)}."
        if ft == "weak_square":
            return (f"{y} puts the {NAMES[pt]} on {chess.square_name(m.to_square)}, a square no {colour[not S]} pawn can "
                    f"attack.")
        if ft == "king_attackers":
            na = d['det']['katt_after']
            return (f"{y} brings the {NAMES[pt]} into the attack on the king ({na} "
                    f"{'piece now aims' if na == 1 else 'pieces now aim'} at its squares).")
        if ft == "rook_on_seventh":
            return f"{y} puts the rook on the seventh rank."
        if ft == "mobility":
            return f"{y} gives {colour[S]}'s pieces {n} more safe {_sq(n)}."
        if ft == "piece_mobility":
            return f"{y} gives the {NAMES[pt]} {n} more safe {_sq(n)}."
        if ft == "restricts":
            return f"{y} takes {n} safe {_sq(n)} from {colour[not S]}'s pieces."
        if ft == "king_squares":
            sqs = ", ".join(chess.square_name(s) for s in d["det"]["kfl_taken"])
            return f"{y} takes {sqs} from the {colour[not S]} king."
    raise KeyError(rid)


def evidence(r: dict, w: dict) -> str:
    P = chess.Board(r["fen"])
    a = P.san(chess.Move.from_uci(w["alt"]))
    return f"the best move without it, {a}, is {round(100 * w['w'])} percentage points worse"


def disagrees(r: dict, rid: tuple) -> bool | None:
    dis = r.get("disagree") or {}
    kind, inst = rid
    if kind == "prevents":
        return dis.get("prevents")
    if kind == "saves":
        return dis.get("saves", {}).get(str(inst))
    if kind == "prepares":
        v = dis.get("line", {}).get(str(inst))
        return None if v is None else (not v)
    if kind == "frees":
        # WHY.md: "the stored line after y does not hold s_j" (anywhere among S's moves; the line starts with O's reply)
        ent = next((e for e in r.get("frees") or [] if e["k"] == inst), None)
        sl = r.get("stored_full") or dis.get("stored")
        if ent is None or sl is None:
            return None
        return ent["s"] not in sl[1::2]
    if kind == "improves":
        if inst in ("weak_square", "piece_mobility"):
            return _later_lost(r, inst)
        v = (dis.get("improves") or {}).get(inst)
        return None if v is None else (not v)
    return None
