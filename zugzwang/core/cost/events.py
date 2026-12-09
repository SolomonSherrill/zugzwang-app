"""COST-2 B: what changes from COST-1 in reading a line (EXPLANATIONS.md "COST-2", Q3-Q5, Q9). No engine.

A line is COST-1's `events.Line` (X the side whose line it is). Everything here is read off the line's boards; the one score is the
line's stored end read (COST-1's P6, depth 18), passed in as X's score in pawns (`sc`, +-inf a mate, None not read).

- Q3, the horizon: `cut` gives c (10, or further while every move of X's is forcing) and F; `forcing` and `threat` define it.
- Q4: `tactics.find`.
- Q5/Q6: `net` gives X's material on the cut line (and `full_net` on the whole line), for the comparison with the other line;
  `took_gave` (the pieces by Q9 on the cut line) is recorded with the read, not compared.
- Q9: `by_captures`, the pieces won and given followed through the captures.
"""
from __future__ import annotations

import chess

from zugzwang.core.cost import events1 as EV
from zugzwang.core.cost import tactics as TA

HORIZON = 10
#: COST-3 B, the hard cap (his COST-2 read, 18: "wins two pawns nine moves later" passed as forcing; EXPLANATIONS.md "COST-3"): no event
#: is named past HORIZON, forcing or not; past it, only Q7's stable forecast. False restores COST-2's forcing extension (Q3).
CAP = True
SWITCHES = ("H", "T", "K", "S", "P")
ALL = frozenset(SWITCHES)
LETTER = EV.LETTER
VALUE = EV.VALUE


# ── Q3: forcing and the cut ──────────────────────────────────────────────────────────────────────────────────────────────


def threat(after: chess.Board) -> bool:
    """A threat that must be met: on *after* (the other side to move), if that side passed, the side that just moved would mate at
    once, or win 2 points or more by a capture on one square (COST-1's static exchange, least valuable piece first)."""
    if after.is_check() or after.is_game_over():
        return False
    t = after.copy(stack=False)
    t.push(chess.Move.null())
    if EV._mate_in_one(t) is not None:
        return True
    for sq in {m.to_square for m in t.legal_moves if t.is_capture(m)}:
        if EV._see(t, sq)[0] >= 2:
            return True
    return False


def forcing(line: EV.Line, i: int) -> bool:
    """Q3: X's move i gives check, captures, or makes a threat that must be met."""
    b, m, a = line.boards[i], line.moves[i], line.boards[i + 1]
    return a.is_check() or b.is_capture(m) or threat(a)


def cut(line: EV.Line) -> tuple[int, int]:
    """(c, F): F the last index j such that every move of X's at an index <= j is forcing (the index before X's first move when that
    move is not: -1 in a line X starts, 0 in the punishment); c = F when F > HORIZON, else HORIZON; both at most the line's last
    index."""
    n = len(line.moves)
    f = n - 1
    for i in range(n):
        if line.boards[i].turn == line.x and not forcing(line, i):
            f = i - 1
            break
    c = f if (f > HORIZON and not CAP) else HORIZON
    return min(c, n - 1), f


def cut_line(line: EV.Line, c: int) -> EV.Line:
    if c >= len(line.moves) - 1:
        return line
    return EV.Line(line.root_fen, line.moves[: c + 1], line.x, line.boards[: c + 2])


def first_x(line: EV.Line) -> int:
    """X's first index: 0 when X moves first (the missed and own lines), 1 in the punishment."""
    return 0 if line.boards[0].turn == line.x else 1


# ── the score read, from the whole line's end (Q3) ────────────────────────────────────────────────────────────────────────


def stored_search(x: bool, sc: float | None):
    """An end search that answers with the whole line's stored read (X's view) on whatever end board it is asked about."""
    def search(board: chess.Board):
        if sc is None:
            return None, None
        v = sc if board.turn == x else -sc
        if abs(v) >= 1e8:
            return None, (1 if v > 0 else -1)
        return round(v * 100), None
    return search


def needs_read(line: EV.Line, part: EV.Line) -> bool:
    """The whole line's end read is needed: an event on the whole line or the cut one needs a score (COST-1's P6)."""
    if len(line.moves) < 2:
        return False
    for ln in (line, part):
        if EV._e1(ln) is not None or EV._e2(ln) is not None or EV._e4(ln) is not None:
            return True
        if EV._e3_promotes(ln) is None and EV.pawn_ending(ln.end) and EV.unstoppable(ln.end, ln.x):
            return True
    return False


# ── Q9: the pieces won, followed through the captures ────────────────────────────────────────────────────────────────


def _settle_moves(line: EV.Line) -> list[chess.Move]:
    b = line.end.copy(stack=False)
    if not line.moves or not line.boards[-2].is_capture(line.moves[-1]) or b.is_game_over():
        return []
    return EV._see(b, line.moves[-1].to_square)[1]


def captures(line: EV.Line) -> list[tuple[bool, int, int, int]]:
    """(the capturing side, the captured piece type, the move's index, the square taken on) in order, the settled exchange's after the line's own
    (index len(moves) + k); a promotion is reported as None type (the caller falls back to counts)."""
    out = []
    b = line.boards[0].copy(stack=False)
    moves = list(line.moves) + _settle_moves(line)
    for i, m in enumerate(moves):
        side = b.turn
        if m.promotion:
            out.append((side, -1, i, m.to_square))
        if b.is_en_passant(m):
            out.append((side, chess.PAWN, i, -1))
        elif b.is_capture(m):
            out.append((side, b.piece_type_at(m.to_square), i, m.to_square))
        b.push(m)
    return out


def by_captures(line: EV.Line, x: bool) -> tuple[list[str], list[str]] | None:
    """Q9: each capture paired with the latest unpaired capture by the other side of the same value (a recapture first: decided at
    B on half A's sample, where pairing with the earliest named "a rook and a pawn for the knight" for a bishop lost and a knight
    traded); the unpaired ones are the pieces X took and gave (letters, most valuable first). None with a promotion in the line
    (COST-1's counts stand)."""
    caps = captures(line)
    if any(c[1] == -1 for c in caps):
        return None
    return pair([(c[0], c[1], c[3], c[2]) for c in caps], x)


def pair(caps: list[tuple], x: bool) -> tuple[list[str], list[str]]:
    """Q9's pairing on (the capturing side, the piece type taken[, the square, the move's index]) in order. First each capture with
    the next half-move when that one is the other side's recapture on the same square of the same value (checker B round 2's sample: "15. Nd4 lets Black
    win a bishop (15... Bxd4)" paired White's Bxe5 with the knight taken on d4, not with its own recapture Nxe5); then each remaining
    one with the latest unpaired capture by the other side of the same value."""
    used = [False] * len(caps)
    for k in range(len(caps) - 1):
        a, b = caps[k], caps[k + 1]
        if not used[k] and len(a) > 3 and a[2] >= 0 and a[2] == b[2] and b[3] == a[3] + 1 and a[0] != b[0] \
                and VALUE[a[1]] == VALUE[b[1]]:
            used[k] = used[k + 1] = True
    pending = unpaired(caps, used)
    order = (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT, chess.PAWN)
    took = sorted([c[1] for c in pending if c[0] == x], key=order.index)
    gave = sorted([c[1] for c in pending if c[0] != x], key=order.index)
    return [LETTER[t] for t in took], [LETTER[t] for t in gave]


def unpaired(caps: list[tuple], used: list[bool] | None = None) -> list[tuple]:
    """Q9's second pass: each capture not paired as a recapture, paired with the latest unpaired capture by the other side of the same
    value; the captures left (side, type[, square, index])."""
    if used is None:
        used = [False] * len(caps)
        for k in range(len(caps) - 1):
            a, b = caps[k], caps[k + 1]
            if not used[k] and len(a) > 3 and a[2] >= 0 and a[2] == b[2] and b[3] == a[3] + 1 and a[0] != b[0] \
                    and VALUE[a[1]] == VALUE[b[1]]:
                used[k] = used[k + 1] = True
    pending: list[tuple] = []
    for k, c in enumerate(caps):
        if used[k]:
            continue
        hit = next((j for j in range(len(pending) - 1, -1, -1)
                    if pending[j][0] != c[0] and VALUE[pending[j][1]] == VALUE[c[1]]), None)
        if hit is not None:
            pending.pop(hit)
        else:
            pending.append(c)
    return pending


def gain_index(line: EV.Line, x: bool, net: int | None = None) -> int | None:
    """E's markers, round 1 (the move named for a gain was a later capture: "a bishop five moves later (40. Rxc6)" where the bishop
    fell at 36. Rxd7, 40. Rxc6 a pawn taken back): the move that completes what X wins is X's last capture left unpaired by Q9's
    pairing among the line's own moves; None where none (a promotion, or the gain only in the settled exchange). With *net*, the first
    move from there on after which X's material is up by *net* (F's checker, card 11: "two pawns two moves later (20. Rxe6+)" where
    19... Bxe4 had taken a bishop that only 21. Rxe4 took back); where it never is (the gain only in the settled exchange), that capture."""
    caps = captures(line)
    if any(c[1] == -1 for c in caps):
        return None
    left = [c[3] for c in unpaired([(c[0], c[1], c[3], c[2]) for c in caps]) if c[0] == x and c[3] < len(line.moves)]
    if not left:
        return None
    gi = max(left)
    if net is not None:
        b0 = EV.balance(line.boards[0], x)
        for j in range(gi, len(line.moves)):
            if EV.balance(line.boards[j + 1], x) - b0 >= net:
                return j
    return gi


def trap_paired(line: EV.Line, x: bool, index: int) -> bool:
    """F's checker, card 18: the trapped piece's capture (at *index*) is paired by Q9 with a capture of the same value by the other side
    ("traps the knight on h7 and wins it" where 16. fxe5 took a knight back): the piece is not won."""
    caps = captures(line)
    if any(c[1] == -1 for c in caps):
        return False
    left = {c[3] for c in unpaired([(c[0], c[1], c[3], c[2]) for c in caps]) if c[0] == x}
    return any(c[0] == x and c[2] == index for c in caps) and index not in left


def queens_traded(line: EV.Line) -> bool:
    """E's markers, round 1 ("trade queens into an ending" where X won the queen in a combination): both queens taken and paired with
    each other by Q9 (neither left unpaired)."""
    caps = captures(line)
    if any(c[1] == -1 for c in caps):
        return True
    left = unpaired([(c[0], c[1], c[3], c[2]) for c in caps])
    return not any(c[1] == chess.QUEEN for c in left)


def net(line: EV.Line, x: bool) -> int:
    """X's material on the line's settled end against its root (COST-1's E1 net, any sign)."""
    return EV.balance(EV.settled(line), x) - EV.balance(line.boards[0], x)


# ── the read ─────────────────────────────────────────────────────────────────────────────────────────────────────────────


def _ev(e: EV.Event) -> dict:
    return {"kind": e.kind, "index": e.index, **e.data}


def read(root: str, ucis: list[str], x_white: bool, sc: float | None, sw=ALL) -> dict:
    """One line read for COST-2: the events (COST-1's, on the line cut by Q3 when H is on, E1's pieces by Q9 when P is on), the
    events of the whole line the cut left out, the tactic (Q4, when T is on), c and F, and both sides' nets on the cut line."""
    line = EV.make_line(root, ucis, x_white)
    x = line.x
    full = EV.read_line(line, stored_search(x, sc))
    c, f = cut(line) if line.moves else (-1, -1)
    if "H" in sw and line.moves:
        part = cut_line(line, c)
    else:
        part = line
    rd = full if part is line else EV.read_line(part, stored_search(x, sc))
    events = [_ev(e) for e in rd.events]
    for e in events:
        if e["kind"] == "E1":
            e["later"] = e.get("later", EV._later(part, e["index"]))
            if "P" in sw:
                tg = by_captures(part, x)
                if tg is not None and sum(VALUE[_t(t)] for t in tg[0]) - sum(VALUE[_t(t)] for t in tg[1]) == e["net"] and tg[0]:
                    e["took"], e["gave"] = tg
                    gi = gain_index(part, x, e["net"])
                    if gi is not None:
                        e["index"], e["move"], e["later"] = gi, part.san(gi), EV._later(part, gi)
        if e["kind"] == "E2" and "P" in sw and not queens_traded(part):
            e["uneven"] = True
        # COST-3 B: under the cap, a trapped piece won back past the cut is not won either (his COST-2 read, 18: "10... Qe7+ traps the
        # knight on h7 and wins it" where 16. fxe5 takes a knight back, one move past the cut)
        if e["kind"] == "E4" and "P" in sw and (trap_paired(part, x, e["index"]) or (CAP and trap_paired(line, x, e["index"]))):
            e["paired"] = True
    kinds = {e["kind"] for e in events}
    beyond = [_ev(e) for e in full.events if e.kind not in kinds]
    s = first_x(line)
    tactics = TA.find_all(line, s) if "T" in sw and line.moves else []
    for t in tactics:
        t["gain"] = window_gain(line, t, x, sc, "P" in sw)
    tg_all = by_captures(part, x)
    return {"line": line, "part": part, "events": events, "beyond": beyond, "c": c, "F": f, "s": s,
            "tactic": tactics[0] if tactics else None, "tactics": tactics,
            "net": net(part, x) if line.moves else 0, "full_net": net(line, x) if line.moves else 0,
            "took_gave": tg_all, "dropped": rd.dropped, "end_sc": rd.end.sc}


def window_gain(line: EV.Line, t: dict, x: bool, sc: float | None, pieces: bool) -> dict | None:
    """Checker B (7): what a tactic wins is read on the line cut two moves of X's after the tactic's move (index i + 4, or the
    capture's + 2 when later), settled: COST-1's E1 there, held by the whole line's end read, its pieces by Q9 when P is on."""
    end = max(t["i"] + 4, t.get("capture", t["i"]) + 2)
    w = cut_line(line, min(end, len(line.moves) - 1))
    e = EV._e1(w)
    # the gain is made by the tactic: at its move or after it (checker B round 2's sample: "11... Bb4+ would have pinned their pawn
    # to their king (13... f6): it would have won a pawn (12... Bxc3+)", the pawn won before the pin)
    if e is None or e.index < 1 or e.index < t["i"] or not EV.holds(sc, EV.balance(line.boards[0], x) + EV.LC.MATERIAL_GAIN - EV.MU):
        return None
    d = dict(e.data, index=e.index)
    if pieces:
        tg = by_captures(w, x)
        if tg is not None and tg[0] and sum(VALUE[_t(p)] for p in tg[0]) - sum(VALUE[_t(p)] for p in tg[1]) == d["net"]:
            d["took"], d["gave"] = tg
            gi = gain_index(w, x, d["net"])
            if gi is not None and gi >= t["i"]:
                d["index"], d["move"] = gi, w.san(gi)
            if len(tg[0]) == 1 and not tg[1]:
                # COST-3 B, the trigger's sentence names the square of the one piece lost ("the bishop on e2")
                caps = captures(w)
                left = [c for c in unpaired([(c[0], c[1], c[3], c[2]) for c in caps]) if c[0] == x and c[1] == _t(tg[0][0])
                        and c[2] >= 0]
                # only where the move named takes it there (the harness's game: "you lose the knight on f3 (16... fxg2)", the knight
                # taken on f3 earlier and the net completed by fxg2)
                if left and w.moves[d["index"]].to_square == left[-1][2]:
                    d["lost_sq"] = left[-1][2]
    return d


def _t(letter: str) -> int:
    return {v: k for k, v in LETTER.items()}[letter]
