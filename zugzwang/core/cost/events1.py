"""COST-1 B: what a move's line does after its first move (EXPLANATIONS.md "COST-1", P4-P7). Moved here from tools/cost1/
in COST-3 B; the app reads it through `cost/item.py` (EXPLANATIONS.md "COST-3"; its lines are read by `allowed.py` in every build since COST-6).

A line is a root board and the moves after it; *X* is the side whose line it is (the side that plays its best moves: the
opponent in the punishment of a mistake, the player in the missed line, a good move's line and a missed chance). Five events,
each read off the line's boards and true on them:

- E1, material won later: X's balance at the line's end above its root, settled at the end; said only where the score read
  holds for "win material" (P6: CHECK-2's S2, `line_check.SCORE_MARGIN`).
- E2, a trade into an ending: the first pawn ending, else the first board with both queens off; its result (X wins / loses)
  only where the score read at the line's end holds.
- E3, a pawn that promotes (its new piece still on the board at the end), or one that cannot be stopped (the rule of the square
  in a pawn ending at the end, with the score read saying X wins).
- E4, a piece trapped (`themes._trapped`) and then taken by X, with E1 holding.
- E5, mate (the line ends in mate), or a mate threat (a move of X's that gives no check after which X mates in one if the
  other side passed).

An event completed by the line's first move alone (index 0) is not one of COST-1's (P5). No engine here: the score at the line's
end comes in through *end_search* (board -> (cp, mate) from the side to move's view), called at most once, and only when an
event needs it.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Callable

import chess

from zugzwang.core import line_check as LC
from zugzwang.core import themes as TH

P, N, B, R, Q, K = chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN, chess.KING
VALUE = {P: 1, N: 3, B: 3, R: 5, Q: 9, K: 0}
LETTER = {P: "p", N: "n", B: "b", R: "r", Q: "q"}
NAME = {P: "pawn", N: "knight", B: "bishop", R: "rook", Q: "queen", K: "king"}

#: P6: the band, CHECK-2's mu (a claim holds at sc >= T + MU)
MU = LC.SCORE_MARGIN
#: P6: "X wins" / "X loses": T = 1.25, so said at +2.00 or more (-2.00 or less)
WIN_T = 1.25
#: P6: the end search (CHECK-1's END_DEPTH, the analysis hash, one thread, MultiPV 1, END_SEARCH_SECONDS)
END_DEPTH = LC.END_DEPTH
END_HASH_MB = 16
END_SECONDS = LC.END_SEARCH_SECONDS
#: P8: the order events are said in
ORDER = ("E5", "E3", "E4", "E2", "E1")

EndSearch = Callable[[chess.Board], tuple[int | None, int | None]]


@dataclass
class Line:
    root_fen: str
    moves: list[chess.Move]
    x: bool                                    # the side whose line it is
    boards: list[chess.Board] = field(default_factory=list)   # boards[i] before moves[i]; boards[-1] the end

    @property
    def end(self) -> chess.Board:
        return self.boards[-1]

    def san(self, i: int) -> str:
        """moves[i] numbered: "37. Rb4" / "36... Ke6"."""
        b = self.boards[i]
        n = b.fullmove_number
        return f"{n}. {b.san(self.moves[i])}" if b.turn == chess.WHITE else f"{n}... {b.san(self.moves[i])}"

    def sans(self) -> list[str]:
        return [self.boards[i].san(m) for i, m in enumerate(self.moves)]


def make_line(fen: str, ucis, x: bool) -> Line:
    """The line's legal prefix (cut at its first move not legal on its board, P4)."""
    b = chess.Board(fen)
    boards = [b.copy(stack=False)]
    moves: list[chess.Move] = []
    for u in ucis:
        try:
            m = chess.Move.from_uci(u)
        except ValueError:
            break
        if m not in b.legal_moves:
            break
        moves.append(m)
        b.push(m)
        boards.append(b.copy(stack=False))
    return Line(fen, moves, x, boards)


@dataclass
class EndRead:
    """X's score at the line's end, in pawns (+-inf a mate), and how it was read."""
    sc: float | None = None
    how: str | None = None                     # "board" | "search" | None (not read)
    depth: int | None = None


@dataclass
class Event:
    kind: str                                  # "E1" … "E5"
    index: int                                 # the move that completes it
    data: dict = field(default_factory=dict)


@dataclass
class Read:
    line: Line
    events: list[Event]
    end: EndRead
    dropped: list[tuple[str, str]] = field(default_factory=list)   # (event kind, why it was not said)


# ── the board's facts ──────────────────────────────────────────────────────────────────────────────────────────────────


def balance(board: chess.Board, side: bool) -> int:
    return LC.balance(board, side)


def counts(board: chess.Board, side: bool) -> Counter:
    return Counter({t: len(board.pieces(t, side)) for t in (P, N, B, R, Q)})


def pawn_ending(board: chess.Board) -> bool:
    kinds = {p.piece_type for p in board.piece_map().values()}
    return kinds <= {K, P} and P in kinds


def queens_off(board: chess.Board) -> bool:
    kinds = {p.piece_type for p in board.piece_map().values()}
    return Q not in kinds and bool(kinds & {N, B, R})


def holds(sc: float | None, t: float) -> bool:
    """P6: a claim with threshold T holds at sc >= T + mu."""
    return sc is not None and sc >= t + MU


def result_of(sc: float | None) -> str | None:
    """P6: "wins" at sc >= WIN_T + MU, "loses" at sc <= -(WIN_T + MU), else nothing."""
    if holds(sc, WIN_T):
        return "wins"
    if sc is not None and -sc >= WIN_T + MU:
        return "loses"
    return None


def read_end(line: Line, end_search: EndSearch | None) -> EndRead:
    b = line.end
    if b.is_checkmate():
        return EndRead(float("-inf") if b.turn == line.x else float("inf"), "board")
    if b.is_stalemate():
        return EndRead(0.0, "board")
    if end_search is None:
        return EndRead()
    cp, mate = end_search(b)
    if mate is not None:
        v = float("inf") if mate > 0 else float("-inf")
    elif cp is None:
        return EndRead()
    else:
        v = cp / 100.0
    return EndRead(v if b.turn == line.x else -v, "search", END_DEPTH)


def unstoppable(board: chess.Board, side: bool) -> list[int]:
    """P5 E3: in a pawn ending, *side*'s passed pawns with an empty path that the other king cannot catch (the rule of the
    square: the king's distance to the promotion square, less one when its side is to move, is more than the pawn's moves to
    promote, a pawn on its second rank counted with its double step)."""
    if not pawn_ending(board):
        return []
    king = board.king(not side)
    if king is None:
        return []
    out = []
    for sq in board.pieces(P, side):
        f, r = chess.square_file(sq), chess.square_rank(sq)
        rel = r if side == chess.WHITE else 7 - r
        step = 1 if side == chess.WHITE else -1
        ahead = [chess.square(f, rr) for rr in range(r + step, 8 if side == chess.WHITE else -1, step)]
        if any(board.piece_at(s) is not None for s in ahead):
            continue
        passed = True
        for ff in (f - 1, f, f + 1):
            if 0 <= ff <= 7:
                for rr in range(r + step, 8 if side == chess.WHITE else -1, step):
                    p = board.piece_at(chess.square(ff, rr))
                    if p is not None and p.piece_type == P and p.color != side:
                        passed = False
        if not passed:
            continue
        moves = 7 - rel - (1 if rel == 1 else 0)
        promo = ahead[-1]
        dist = chess.square_distance(king, promo)
        tempo = 1 if board.turn != side else 0
        if dist - tempo > moves:
            out.append(sq)
    return out


def _mate_in_one(board: chess.Board) -> chess.Move | None:
    for m in board.legal_moves:
        board.push(m)
        ok = board.is_checkmate()
        board.pop()
        if ok:
            return m
    return None


# ── the events ─────────────────────────────────────────────────────────────────────────────────────────────────────────


def _see(board: chess.Board, sq: int) -> tuple[int, list[chess.Move]]:
    """The captures on *sq* the side to move would make, least valuable piece first, each side stopping when going on does not
    pay (a static exchange on legal moves): (what it wins, the moves played); (0, []) when capturing does not pay."""
    caps = [m for m in board.legal_moves if m.to_square == sq and board.is_capture(m)]
    if not caps:
        return 0, []
    m = min(caps, key=lambda c: (VALUE[board.piece_type_at(c.from_square)], c.promotion or 0))
    victim = board.piece_type_at(sq)
    v = (VALUE[victim] if victim else 1) + (VALUE[m.promotion] - 1 if m.promotion else 0)
    board.push(m)
    g2, rest = _see(board, sq)
    board.pop()
    return (v - g2, [m] + rest) if v - g2 > 0 else (0, [])


def settled(line: Line) -> chess.Board:
    """COST-1 E (2026-12-04, the markers: "the line stops mid-exchange"): the line's end with the exchange on its last capture's
    square played out (_see), so a line cut between a capture and its recapture counts what stays."""
    b = line.end.copy(stack=False)
    if not line.moves or not line.boards[-2].is_capture(line.moves[-1]) or b.is_game_over():
        return b
    for m in _see(b.copy(stack=False), line.moves[-1].to_square)[1]:
        b.push(m)
    return b


def _e1(line: Line) -> Event | None:
    """The material X wins, settled at the line's end (before the score read): the end with its last exchange played out
    (settled). Its pieces from the piece counts at the root and there, as P5 fixes them: a promotion reads as a queen won for a
    pawn (checker B, rounds 1 and 2: a line with a promotion keeps its E1); a bishop against a knight cancels (the markers: an even
    trade is not material won). Its move ({m}): X's first move after the last board below the gain, a board followed by a capture
    back on the square just taken on not counted (the markers: a dip between a capture and its recapture is not the gain lost)."""
    x, boards = line.x, line.boards
    root = balance(boards[0], x)
    end = settled(line)
    net = balance(end, x) - root
    if net < 1:
        return None
    target = root + net
    n = len(line.moves)
    last_bad = -1
    for j in range(n):
        k = j + 1                                                  # boards[k], after moves[j]
        if (k < n and boards[j].is_capture(line.moves[j]) and line.moves[k].to_square == line.moves[j].to_square
                and boards[k].is_capture(line.moves[k])):
            continue                                               # mid-exchange: a capture, and the next move takes back
        if balance(boards[k], x) < target:
            last_bad = j
    after = [j for j in range(last_bad + 1, n) if boards[j].turn == x]
    if not after:
        return None
    idx = after[0]
    co0, co1 = counts(boards[0], not x), counts(end, not x)
    cx0, cx1 = counts(boards[0], x), counts(end, x)
    d = {t: (co0[t] - co1[t]) - (cx0[t] - cx1[t]) for t in (Q, R, B, N, P)}
    if d[B] * d[N] < 0:                                           # a bishop for a knight: even, P5's piece counts cancel them
        k = min(abs(d[B]), abs(d[N]))
        d[B] -= k if d[B] > 0 else -k
        d[N] -= k if d[N] > 0 else -k
    took, gave = [], []
    for t in (Q, R, B, N, P):
        (took if d[t] > 0 else gave).extend([LETTER[t]] * abs(d[t]))
    return Event("E1", idx, {"net": net, "took": took, "gave": gave, "move": line.san(idx)})


def _later(line: Line, idx: int) -> int:
    """k: X's moves in the line before the move at idx (P8)."""
    return sum(1 for i in range(idx) if line.boards[i].turn == line.x)


def _e2(line: Line) -> Event | None:
    b0 = line.boards[0]
    found = None
    if not pawn_ending(b0):
        for i in range(1, len(line.moves)):
            if pawn_ending(line.boards[i + 1]):
                found = (i, "pawn")
                break
    if found is None and b0.pieces(Q, chess.WHITE) and b0.pieces(Q, chess.BLACK):
        for i in range(1, len(line.moves)):
            if queens_off(line.boards[i + 1]):
                found = (i, "queens")
                break
    if found is None:
        return None
    i, ending = found
    bi = line.boards[i + 1]
    gone_x = {t: n for t, n in (counts(b0, line.x) - counts(bi, line.x)).items() if t != P and n > 0}
    gone_o = {t: n for t, n in (counts(b0, not line.x) - counts(bi, not line.x)).items() if t != P and n > 0}
    if not gone_x or not gone_o:
        # C (2026-12-04, a constructed trap): a board reached by taking the other side's last piece is no trade; E1 says it
        return None
    trade = None
    if gone_x == gone_o and gone_x in ({R: 1}, {Q: 1}):
        # P5: one rook of each side "the rooks", one queen each "queens", otherwise plain (checker B, round 1)
        trade = NAME[next(iter(gone_x))]
    return Event("E2", i, {"ending": ending, "trade": trade, "move": line.san(i)})


def _e3_promotes(line: Line) -> Event | None:
    for i, m in enumerate(line.moves):
        if i == 0 or not m.promotion or line.boards[i].turn != line.x:
            continue
        sq = m.to_square
        alive = True
        for j in range(i + 1, len(line.moves)):
            mj = line.moves[j]
            if line.boards[j].turn == line.x and mj.from_square == sq:
                sq = mj.to_square
            elif line.boards[j].turn != line.x and mj.to_square == sq:
                alive = False
                break
        if alive:
            return Event("E3", i, {"how": "promotes", "piece": NAME[m.promotion], "move": line.san(i)})
    return None


def _trapped_at_root(line: Line, sq: int, pc: chess.Piece) -> bool:
    """The piece stood trapped on *sq* on the root board already: read with its side to move (a null move first where X is to move
    there, as in a missed or a good move's line; checker E, round 2)."""
    b0 = line.boards[0].copy(stack=False)
    if b0.piece_at(sq) != pc:
        return False
    if b0.turn == line.x:
        b0.push(chess.Move.null())                                 # in check too (checker E, round 3): the trap is read the same
    return TH._trapped(b0, sq)


def _e4(line: Line) -> Event | None:
    # not the root board (COST-1 E, the markers, 2026-12-04): a piece trapped before the move was not trapped by it; this reverses
    # checker B's round-1 point, which read the root board too
    for i in range(1, len(line.moves)):
        b = line.boards[i]
        if b.turn == line.x:
            continue
        for sq, pc in b.piece_map().items():
            if pc.color == line.x or pc.piece_type in (P, K) or not TH._trapped(b, sq):
                continue
            if _trapped_at_root(line, sq, pc):
                continue                                           # trapped already before the move (checker E, rounds 1-2)
            cur = sq
            for j in range(i, len(line.moves)):
                mj = line.moves[j]
                if line.boards[j].turn != line.x and mj.from_square == cur:
                    cur = mj.to_square
                elif line.boards[j].turn == line.x and mj.to_square == cur:
                    return Event("E4", j, {"piece": NAME[pc.piece_type], "square": chess.square_name(sq),
                                           "trapped_at": i, "move": line.san(j)})
    return None


def _e5(line: Line) -> Event | None:
    end = line.end
    n = len(line.moves)
    if n and end.is_checkmate() and end.turn != line.x and n - 1 >= 1:
        k = sum(1 for i in range(n) if line.boards[i].turn == line.x)
        return Event("E5", n - 1, {"how": "mate", "n": k, "move": line.san(n - 1)})
    for i in range(1, n):
        if line.boards[i].turn != line.x:
            continue
        after = line.boards[i + 1]
        if after.is_check() or after.is_game_over():
            continue
        t = after.copy(stack=False)
        t.push(chess.Move.null())
        mm = _mate_in_one(t)
        if mm is not None:
            return Event("E5", i, {"how": "threat", "move": line.san(i), "mate_move": t.san(mm)})
    return None


def read_line(line: Line, end_search: EndSearch | None) -> Read:
    """The line's events as P5 and P6 fix them: every event at index 1 or later, the claims that need the score read only
    where it holds. *end_search* is called at most once, and only when an event needs the end's score."""
    out: list[Event] = []
    dropped: list[tuple[str, str]] = []
    end = EndRead()
    cand = {k: f(line) for k, f in (("E1", _e1), ("E2", _e2), ("E3", _e3_promotes), ("E4", _e4), ("E5", _e5))}
    pe = pawn_ending(line.end)
    needs = (cand["E1"] is not None or cand["E2"] is not None or cand["E4"] is not None
             or (cand["E3"] is None and pe and unstoppable(line.end, line.x)))
    if needs and len(line.moves) >= 2:
        end = read_end(line, end_search)
    root = balance(line.boards[0], line.x)
    e1_ok = cand["E1"] is not None and holds(end.sc, root + LC.MATERIAL_GAIN - MU)
    e1 = cand["E1"]
    if e1 is None and line.moves and balance(settled(line), line.x) - root >= 1:
        # checker E, round 1: the gain is completed only by X's recapture in the exchange played out past the line's end
        dropped.append(("E1", "its gain completes only past the line's end, in the exchange played out"))
    if e1 is not None:
        if e1.index < 1:
            dropped.append(("E1", "at the line's first move"))
        elif not e1_ok:
            dropped.append(("E1", "the score read does not hold"))
        else:
            e1.data["later"] = _later(line, e1.index)
            out.append(e1)
    e2 = cand["E2"]
    if e2 is not None:
        e2.data["result"] = result_of(end.sc)
        out.append(e2)
    e3 = cand["E3"]
    if e3 is None and pe and len(line.moves) >= 1:
        pawns = unstoppable(line.end, line.x)
        if pawns:
            if result_of(end.sc) == "wins":
                e3 = Event("E3", len(line.moves) - 1, {"how": "unstoppable",
                                                       "file": chess.FILE_NAMES[chess.square_file(pawns[0])],
                                                       "square": chess.square_name(pawns[0])})
            else:
                dropped.append(("E3", "unstoppable, but the score read does not say X wins"))
    if e3 is not None:
        out.append(e3)
    e4 = cand["E4"]
    if e4 is not None:
        if not e1_ok:
            dropped.append(("E4", "E1 does not hold"))
        elif e1.data["net"] < VALUE[{v: k for k, v in NAME.items()}[e4.data["piece"]]] - 1:
            # COST-1 E (the markers): a trapped piece that is won back for most of its worth is not "won"
            dropped.append(("E4", "E1's net is under the trapped piece's worth less a pawn"))
        else:
            out.append(e4)
    if cand["E5"] is not None:
        out.append(cand["E5"])
    out.sort(key=lambda e: ORDER.index(e.kind))
    return Read(line, out, end, dropped)


# ── named by today's card (P7) ─────────────────────────────────────────────────────────────────────────────────────────

_PIECE_WORDS = {"p": "pawn", "n": "knight", "b": "bishop", "r": "rook", "q": "queen"}


def named(e: Event, sentence: str | None) -> bool:
    """P7: today's card already names the event (its word is in the sentence)."""
    if not sentence:
        return False
    s = sentence.lower()
    if e.kind == "E1":
        words = {_PIECE_WORDS[t] for t in e.data.get("took", [])}
        return bool(words) and all(re.search(rf"\b{w}s?\b", s) for w in words)
    if e.kind == "E2":
        return re.search(r"\bending\b", s) is not None
    if e.kind == "E3":
        # "queen" as a verb (checker B, round 1: not "trade queens")
        return "promot" in s or re.search(r"\bqueen(s|ed|ing)? (a|the|its|his|their) pawn\b|\bqueened\b", s) is not None
    if e.kind == "E4":
        return re.search(r"\btrap", s) is not None
    if e.kind == "E5":
        return names_mate(s)
    return False


def names_mate(s: str) -> bool:
    """The sentence names mate: the word mate, mates, mated or checkmate (not "material" or "stalemate")."""
    return re.search(r"\b(check)?mat(e|es|ed|ing)\b", s.lower()) is not None


def engine_end_search(path: str) -> tuple[EndSearch, "chess.engine.SimpleEngine"]:
    """P6's search on a Stockfish 18 process of its own: depth END_DEPTH, END_HASH_MB, one thread, MultiPV 1, END_SECONDS cap,
    a new game each. Returns the search and the engine (the caller quits it and records its pid)."""
    import chess.engine
    eng = chess.engine.SimpleEngine.popen_uci(path)
    eng.configure({"Threads": 1, "Hash": END_HASH_MB})

    def search(board: chess.Board) -> tuple[int | None, int | None]:
        info = eng.analyse(board, chess.engine.Limit(depth=END_DEPTH, time=END_SECONDS), game=object())
        s = info["score"].relative
        return s.score(), s.mate()
    return search, eng
