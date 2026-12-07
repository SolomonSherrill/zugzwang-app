"""Check my line (CHECK-1 B1; CHECK.md "The checker's definitions").

The user plays the line they calculated (both sides' moves) from a start position and says what they expected: win
material, mate, a better position, or not sure. This module checks it with Stockfish 18 and says, in fixed sentences
filled from the searches, where it breaks, which reply it assumes, or that it holds. No language model: every sentence
is a template over facts the searches proved, and every mark (arrow, square) carries the position it is true on.

"You" is the side that makes the line's first move; "they" the other side. The searches are `MOVE_DEPTH` (18; CHECK.md
named the analysis depth, 14: B2's round 1 measured it at 0.75 agreement, and the run decided 18 for the owner) on every
position of the line, and `END_DEPTH` on the line's last position (B2 round 2 measured 18 and 22 there; 18 chosen).

Qt-free and engine-agnostic: the caller owns the engine (the sidecar's line-check worker opens one of its own, so a
check never delays Review's live lines) and passes Maia's probabilities in as a callable, or None when Maia is off.
"""
from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

import chess
import chess.engine

from zugzwang import config as C
from zugzwang.core.classification import win_prob
from zugzwang.core.retry import TRY_TOLERANCE

EXPECTS = ("material", "mate", "better", "unsure")
#: the expectation buttons' words, as the card shows them
EXPECT_WORDS = {"material": "Win material", "mate": "Mate", "better": "Better position", "unsure": "Not sure"}

VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}
NAMES = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop", chess.ROOK: "rook", chess.QUEEN: "queen",
         chess.KING: "king"}

#: "Win material": at least this many points above the start, after the exchanges settle and at the line's end
MATERIAL_GAIN = 1
#: the exchanges settle within this many half-moves of the engine's line
SETTLE_PLIES = 8
#: a reply players at their level would play: Maia at least this likely
LIKELY = 0.10
#: one of their moves counts as their best within this win-probability loss of the best (the Try rule's 0.05)
BEST_TOLERANCE = TRY_TOLERANCE
#: "why not that?": about as good as the best move within this loss (the Try rule's 0.05)
ABOUT_AS_GOOD = TRY_TOLERANCE
#: "Better position": the win-probability margin over the start (B2's calibration: the 95th percentile of the engine's
#: own drift along its best lines at the chosen depth; CHECK.md, review/reports/CHECK-1.md). Measured 2026-12-03 on the
#: 60 calibration lines at depth 18: p95 |dwp| = 0.0302 (median 0.0087); at 22 it was 0.0596 (review/scratch/check1/b2/B2.md)
BETTER_MARGIN = 0.0302
#: every position of the line (B2 round 1 measured depth 14 against markers at 18; round 2 depth 18 against markers at
#: 22: 0.8229 agreement over P1-P3, below the 0.95 bar; every one of its 39 disagreements went away with the checker
#: run as the markers were (their depths, 64 MB, no time cap), so the cause is the checker's search; that run changed the depth,
#: the hash and the time cap together, and a rerun at 18 with 64 MB and no cap changed 21 of 34 verdicts: the depth alone is not
#: isolated. review/scratch/check1/b2/B2.md, review/reports/CHECK-1.md)
MOVE_DEPTH = 18
#: the line's last position's depth (B2 round 2: 18 and 22 measured; 18 chosen: 10 lines called "holds" that the markers
#: say break, against 11 at 22, and a median of 4.527 s per check against 5.564 s; CHECK.md "The depth")
END_DEPTH = MOVE_DEPTH
#: each search stops at its depth or after this many seconds (a cap for a slow machine, not the measure)
SEARCH_SECONDS = 10.0
END_SEARCH_SECONDS = 20.0
#: a line as "Show" puts it into the move list (half-moves)
SHOW_PLIES = 6

# ── CHECK-2: a verdict only when it is stable (owner, 2026-12-04; CHECK.md "CHECK-2: the plan, fixed before any result") ──
#: S1, two searches agree: every position searched at the setting above (A: MOVE_DEPTH, the analysis hash, SEARCH_SECONDS)
#: and at setting B below; a verdict only when both give it (the same verdict at the same move), else "unclear"
TWO_SEARCHES = False
#: S2, the score read: Win material judged from the engine's score for you (sc, in pawns) at each position against the
#: best defence, not from the material at the end of one line: with T = the start's balance + MATERIAL_GAIN - SCORE_MARGIN,
#: it holds at T + SCORE_MARGIN or more, fails under T - SCORE_MARGIN, and is unclear between. Mate and Better as before.
#: Both switches on is S3 (S2 read at both settings); both off is CHECK-1's reading (R0).
#: CHECK-2 E: S2 is the reading kept (round 3, review/scratch/check2/ROUND3.md: the one reading that met every bar, and the
#: fastest: 0 false holds, 141/146 = 0.9658 agreement, 45/192 = 0.2344 unclear, against the score definition S). On in
#: every build since FIX-2 C (owner, 2026-12-06: the wording "fine for release"; config.LINE_CHECK_ENABLED, build.SHOW_LINE_CHECK).
SCORE_READ = True
#: setting B: every position and the line's end at this depth, MultiPV 3, this hash (MB) and this cap per search (s)
STABLE_DEPTH = 22
STABLE_HASH_MB = 64
STABLE_SEARCH_SECONDS = 60.0
#: mu: the 95th percentile of |sc at B - sc at A| over round 3's 60 calibration lines' start and end positions (120), in
#: pawns, clipped to +-10, rounded up to 0.05: measured 2026-12-04, p95 0.7500, median 0.1000 (review/scratch/check2/)
SCORE_MARGIN = 0.75
#: the verdict when it is not stable (one fixed sentence; the card names the move it could not settle)
UNCLEAR = "Unclear: the engine's lines disagree here."
#: the row of the move it could not settle (the title says why; E's visual check: the row repeated the title word for word)
UNCLEAR_ROW = "Not settled."


@dataclass
class Line:
    move: chess.Move
    cp: int | None            # from the side to move's view
    mate: int | None
    pv: list[chess.Move]


@dataclass
class Searched:
    fen: str
    lines: list[Line]         # best first; [] when the game is over
    depth: int
    over: str | None = None   # "checkmate" | "stalemate" | "draw" when the position has no move to search


Search = Callable[[chess.Board, int, int, float], list[Line]]
Maia = Callable[[str, list[str], list[int], int, int], list[dict]]


def engine_search(engine: chess.engine.SimpleEngine) -> Search:
    """A search on *engine*: (board, depth, multipv, seconds) -> lines, a new game each (no hash carried over)."""
    def search(board: chess.Board, depth: int, multipv: int, seconds: float) -> list[Line]:
        info = engine.analyse(board, chess.engine.Limit(depth=depth, time=seconds), multipv=multipv, game=object())
        out = []
        for x in info if isinstance(info, list) else [info]:
            pv = x.get("pv") or []
            if not pv:
                continue
            s = x["score"].relative
            out.append(Line(pv[0], s.score(), s.mate(), list(pv)))
        return out
    return search


# ── the board's facts ────────────────────────────────────────────────────────────────────────────────────────────


def balance(board: chess.Board, you: chess.Color) -> int:
    """Material for *you* minus theirs (P 1, N 3, B 3, R 5, Q 9)."""
    total = 0
    for piece in board.piece_map().values():
        v = VALUES[piece.piece_type]
        total += v if piece.color == you else -v
    return total


def settled(board: chess.Board, pv: Sequence[chess.Move], you: chess.Color) -> tuple[int, int, int]:
    """(the balance after the exchanges settle, the balance at the line's end, the half-moves to the settled position)
    along *pv* from *board*: the position after the last capture or promotion within the first `SETTLE_PLIES`
    half-moves (the board itself when there is none), one more half-move while that position is in check."""
    b = board.copy(stack=False)
    last = 0
    played: list[chess.Board] = [b.copy(stack=False)]
    for i, mv in enumerate(pv):
        if mv not in b.legal_moves:
            break
        if i < SETTLE_PLIES and (b.is_capture(mv) or mv.promotion):
            last = i + 1
        b.push(mv)
        played.append(b.copy(stack=False))
    k = last
    while k < len(played) - 1 and played[k].is_check():
        k += 1
    return balance(played[k], you), balance(played[-1], you), k


def wp_you(line: Line | None, board: chess.Board, you: chess.Color, over: str | None = None) -> float:
    """Your win probability at *board* from its best line (the line's score is the side to move's)."""
    if over == "checkmate":
        return 0.0 if board.turn == you else 1.0
    if over in ("stalemate", "draw") or line is None:
        return 0.5
    w = win_prob(line.cp, line.mate)
    return w if board.turn == you else 1.0 - w


def mate_for(line: Line | None, board: chess.Board, you: chess.Color, over: str | None = None) -> int | None:
    """Mate in N for you (your moves, from *board*), or None; 0 when *board* is mate already."""
    if over == "checkmate":
        return 0 if board.turn != you else None
    if line is None or line.mate is None:
        return None
    if board.turn == you and line.mate > 0:
        return line.mate
    if board.turn != you and line.mate < 0:
        return -line.mate
    return None


def mate_against(line: Line | None, board: chess.Board, you: chess.Color, over: str | None = None) -> bool:
    if over == "checkmate":
        return board.turn == you
    if line is None or line.mate is None:
        return False
    return (board.turn == you and line.mate < 0) or (board.turn != you and line.mate > 0)


def move_label(board: chess.Board, move: chess.Move) -> str:
    """"6. Nxh4" or "5... g2+" for *move* from *board*."""
    san = board.san(move)
    n = board.fullmove_number
    return f"{n}. {san}" if board.turn == chess.WHITE else f"{n}... {san}"


def line_text(board: chess.Board, moves: Sequence[chess.Move], limit: int = SHOW_PLIES) -> str:
    """The moves as a numbered line ("7. Kxf1 Qh4 8. Nf3"), at most *limit* half-moves."""
    b = board.copy(stack=False)
    parts: list[str] = []
    for i, mv in enumerate(moves[:limit]):
        if mv not in b.legal_moves:
            break
        san = b.san(mv)
        if b.turn == chess.WHITE:
            parts.append(f"{b.fullmove_number}. {san}")
        elif i == 0:
            parts.append(f"{b.fullmove_number}... {san}")
        else:
            parts.append(san)
        b.push(mv)
    return " ".join(parts)


def what_it_does(board: chess.Board, move: chess.Move) -> str:
    """The move's board facts: what it takes, a promotion, a check, a mate ("Takes the rook on h1. Check.")."""
    bits: list[str] = []
    if board.is_capture(move):
        if board.is_en_passant(move):
            bits.append("Takes the pawn en passant.")
        else:
            victim = board.piece_at(move.to_square)
            if victim is not None:
                bits.append(f"Takes the {NAMES[victim.piece_type]} on {chess.square_name(move.to_square)}.")
    if move.promotion:
        bits.append(f"Promotes to a {NAMES[move.promotion]}.")
    after = board.copy(stack=False)
    after.push(move)
    if after.is_checkmate():
        bits.append("Checkmate.")
    elif after.is_check():
        bits.append("Check.")
    return " ".join(bits)


def points(n: int) -> str:
    return f"{n} point" if abs(n) == 1 else f"{n} points"


def material_words(gain: int) -> str:
    """Your material against the start, in words."""
    if gain > 0:
        return f"you are {points(gain)} up on the start"
    if gain < 0:
        return f"you are {points(-gain)} down on the start"
    return "material is level with the start"


def score_words(line: Line | None, board: chess.Board, you: chess.Color, over: str | None = None) -> str:
    """The engine's score for you, in words ("about +2.9 for you", "mate in 3 for you")."""
    if over == "checkmate":
        return "checkmate"
    if over in ("stalemate", "draw"):
        return "a draw"
    if line is None:
        return "no score"
    m = mate_for(line, board, you)
    if m is not None:
        return f"mate in {m} for you"
    if mate_against(line, board, you):
        return f"mate in {abs(line.mate or 0)} against you"
    cp = line.cp or 0
    cp = cp if board.turn == you else -cp
    return f"about {cp / 100:+.1f} for you"


# ── the checker ──────────────────────────────────────────────────────────────────────────────────────────────────


@dataclass
class Expect:
    """E(P): whether what you expected holds at a position, against the best defence (CHECK.md). Under the score read
    (CHECK-2 S2) Win material can be neither: *unclear* (holds False) when the score sits within the margin of its
    threshold."""
    holds: bool
    state: str               # material: "gain" | "no_gain" | "unclear"; mate: "mate" | "no_mate"; better: "better" | "same" | "worse"
    gain: int = 0            # material against the start, settled
    gain_end: int = 0        # at the engine line's end
    mate: int | None = None
    wp: float = 0.5
    unclear: bool = False
    sc: float = 0.0          # the engine's score for you, in pawns (a mate +-inf)


def score_pawns(line: Line | None, board: chess.Board, you: chess.Color, over: str | None = None) -> float:
    """sc(P): the engine's score for *you* at *board* in pawns from its best line; a mate for you +inf, against you -inf
    (CHECK.md "CHECK-2: the plan", S2)."""
    if over == "checkmate":
        return float("-inf") if board.turn == you else float("inf")
    if over in ("stalemate", "draw") or line is None:
        return 0.0
    if line.mate is not None:
        v = float("inf") if line.mate >= 0 else float("-inf")
    else:
        v = (line.cp or 0) / 100.0
    return v if board.turn == you else -v


def judge_at(kind: str, s: Searched, you: chess.Color, base: int, wp_start: float, score: bool = False) -> Expect:
    board = chess.Board(s.fen)
    best = s.lines[0] if s.lines else None
    wp = wp_you(best, board, you, s.over)
    pv = best.pv if best else []
    sb, eb, _k = settled(board, pv, you)
    gain, gain_end = sb - base, eb - base
    mate = mate_for(best, board, you, s.over)
    sc = score_pawns(best, board, you, s.over)
    if kind == "material" and score:
        # S2: T = base + MATERIAL_GAIN - SCORE_MARGIN; holds at T + margin or more, fails under T - margin, unclear between
        t = base + MATERIAL_GAIN - SCORE_MARGIN
        if sc >= t + SCORE_MARGIN:
            return Expect(True, "gain", gain, gain_end, mate, wp, sc=sc)
        if sc < t - SCORE_MARGIN:
            return Expect(False, "no_gain", gain, gain_end, mate, wp, sc=sc)
        return Expect(False, "unclear", gain, gain_end, mate, wp, unclear=True, sc=sc)
    if kind == "material":
        ok = gain >= MATERIAL_GAIN and gain_end >= MATERIAL_GAIN and not mate_against(best, board, you, s.over)
        return Expect(ok, "gain" if ok else "no_gain", gain, gain_end, mate, wp, sc=sc)
    if kind == "mate":
        return Expect(mate is not None, "mate" if mate is not None else "no_mate", gain, gain_end, mate, wp, sc=sc)
    if kind == "better":
        d = wp - wp_start
        state = "better" if d >= BETTER_MARGIN else ("worse" if d <= -BETTER_MARGIN else "same")
        return Expect(state != "worse", state, gain, gain_end, mate, wp, sc=sc)
    return Expect(True, "ended", gain, gain_end, mate, wp, sc=sc)


def _searched(board: chess.Board, search: Search, depth: int, multipv: int, seconds: float) -> Searched:
    fen = board.fen()
    if board.is_checkmate():
        return Searched(fen, [], depth, "checkmate")
    if board.is_stalemate():
        return Searched(fen, [], depth, "stalemate")
    return Searched(fen, search(board, depth, multipv, seconds), depth)


def parse_line(start_fen: str, moves: Sequence[str]) -> tuple[chess.Board, list[chess.Move]]:
    """The start board and the line's moves; a move not legal in its position raises ValueError naming it."""
    board = chess.Board(start_fen)
    if not board.is_valid():
        raise ValueError("The start position is not legal.")
    b = board.copy(stack=False)
    out: list[chess.Move] = []
    for i, u in enumerate(moves):
        try:
            mv = chess.Move.from_uci(str(u))
        except ValueError:
            raise ValueError(f"Move {i + 1} of the line ({u}) is not a move.") from None
        if mv not in b.legal_moves:
            raise ValueError(f"Move {i + 1} of the line ({u}) is not legal in its position.")
        out.append(mv)
        b.push(mv)
    return board, out


def _share(p: float) -> str:
    """Maia's share as a whole percentage; one that rounds to 0 is "under 1%", never "0%" (the checker's review, round 2)."""
    n = round(p * 100)
    return f"{n}%" if n else "under 1%"


def _search_line(boards: list[chess.Board], search: Search, depth: int, end_depth: int, seconds: float,
                 end_seconds: float, is_cancelled: Callable[[], bool]) -> list[Searched] | None:
    """Every position of the line searched (MultiPV 3; the last position at *end_depth*, MultiPV 1 when that is deeper);
    None when cancelled."""
    n = len(boards) - 1
    deep = end_depth > depth
    out: list[Searched] = []
    for i, b in enumerate(boards):
        if is_cancelled():
            return None
        last = i == n
        out.append(_searched(b, search, end_depth if last else depth, 1 if last and deep else 3,
                             end_seconds if last and deep else seconds))
    return None if is_cancelled() else out


class _Judge:
    """One setting's searches of the line, judged by one reading: E at every position, the walk, their best replies."""

    def __init__(self, expect: str, searched: list[Searched], boards: list[chess.Board], line: list[chess.Move],
                 you: chess.Color, base: int, score: bool) -> None:
        self.expect, self.searched, self.boards, self.line, self.you = expect, searched, boards, line, you
        self.score = score
        self.n = len(line)
        start_best = searched[0].lines[0] if searched[0].lines else None
        self.wp_start = wp_you(start_best, boards[0], you, searched[0].over)
        self.E = [judge_at(expect, s, you, base, self.wp_start, score) for s in searched]

    def best_at(self, i: int) -> Line | None:
        return self.searched[i].lines[0] if self.searched[i].lines else None

    def is_best_reply(self, i: int) -> tuple[bool, Line | None]:
        """Their move i against the search of the position before it: their best, or within BEST_TOLERANCE of it."""
        best = self.best_at(i)
        if best is None:
            return True, None
        if best.move == self.line[i]:
            return True, best
        wp_best = 1.0 - wp_you(best, self.boards[i], self.you)                                     # theirs
        wp_after = 1.0 - wp_you(self.best_at(i + 1), self.boards[i + 1], self.you, self.searched[i + 1].over)
        return (wp_best - wp_after) <= BEST_TOLERANCE, best

    def why_not(self) -> tuple[str, float]:
        """"why not that?" (a one-move line, Not sure): "about" or "worse", and the move's win-probability loss."""
        best = self.best_at(0)
        wp_move = wp_you(self.best_at(1), self.boards[1], self.you, self.searched[1].over)
        loss = max(0.0, self.wp_start - wp_move)
        ok = best is None or best.move == self.line[0] or loss <= ABOUT_AS_GOOD
        return ("about" if ok else "worse"), wp_move

    def walk(self) -> tuple[str, int | None]:
        """The verdict and the index of the move it names (CHECK.md "The walk"; CHECK-2's unclear E names your move)."""
        if self.expect == "unsure" and self.n == 1:
            return self.why_not()[0], 0
        E, n, boards, you = self.E, self.n, self.boards, self.you
        for i in range(n):
            if boards[i].turn != you:
                continue
            a = i + 1
            if E[a].holds:
                continue
            if E[a].unclear:
                return "unclear", i
            if a < n:
                # their move in the line is not their best, and your idea holds after it (right after it, after each of your
                # later moves, and at the line's end; CHECK.md "The walk"): it assumes
                later = [E[j] for j in range(a + 1, n + 1) if j == a + 1 or j == n or boards[j - 1].turn == you]
                best_ok, best_line = self.is_best_reply(a)
                if not best_ok and best_line is not None:
                    if all(e.holds for e in later):
                        return "assumes", a
                    if all(e.holds or e.unclear for e in later):
                        return "unclear", i
            return "breaks", i
        if self.score and self.expect in ("material", "mate") and n and boards[n - 1].turn != you:
            # S2 (CHECK.md "CHECK-2: the plan"): with no failing move, a line ending on their move is judged at its end with
            # you to move, as B1 says; unclear there names your last move (CHECK-2 C checker, round 1)
            last = max(i for i in range(n) if boards[i].turn == you)
            if E[n].unclear:
                return "unclear", last
            if not E[n].holds:
                return "breaks", last
        if self.expect == "better":
            return ("holds" if E[n].state == "better" else "same"), None
        if self.expect == "unsure":
            return "ended", None
        return "holds", None


def _combine(a: tuple[str, int | None], b: tuple[str, int | None], last_yours: int) -> tuple[str, int | None]:
    """Two settings' verdicts: the verdict when both give it at the same move, else unclear, naming the earlier of the two
    verdicts' moves (when one of them holds, the other's; when neither names a move, your last move)."""
    if a == b:
        return a
    ats = [x for x in (a[1], b[1]) if x is not None]
    return "unclear", (min(ats) if ats else last_yours)


def reading_name(two_searches: bool, score_read: bool) -> str:
    """The reading's name in CHECK.md "CHECK-2: the plan": R0 (CHECK-1's), S1, S2, S3."""
    return {(False, False): "R0", (True, False): "S1", (False, True): "S2", (True, True): "S3"}[(two_searches, score_read)]


def check_line(search: Search, start_fen: str, moves: Sequence[str], expect: str, *,
               maia: Maia | None = None, ratings: tuple[int | None, int | None] = (None, None),
               depth: int = MOVE_DEPTH, end_depth: int | None = None,
               is_cancelled: Callable[[], bool] = lambda: False,
               search_b: Search | None = None, two_searches: bool | None = None,
               score_read: bool | None = None) -> dict | None:
    """Check the line *moves* (UCI) from *start_fen* against *expect* (one of `EXPECTS`). None when cancelled.

    *ratings* are (white, black) on Maia's scale, for "would players at their level play it"; *maia* is
    `(start_fen, moves, plies, white_elo, black_elo) -> rows` (`Runtime.predict_sync`'s rows) or None.

    The reading (CHECK-2; CHECK.md "CHECK-2: the plan"): *two_searches* (S1; default `TWO_SEARCHES`) also searches every
    position with *search_b* (setting B: `STABLE_DEPTH`, its own hash and cap) and gives a verdict only when both settings
    give it; *score_read* (S2; default `SCORE_READ`) judges Win material from the engine's score; both on is S3. A verdict
    that is not stable is "unclear", naming the move it could not settle.

    Returns {verdict, expect, title, sentences, rows, marks, show, at, depth, endDepth, wpStart, wpEnd, best, reading}:
    verdict "holds", "breaks", "assumes", "same" (Better position, about as at the start), "ended" (Not sure), "about" or
    "worse" (why not that?), or "unclear"; rows one per move {index, label, side, ok, reason}; marks {fen, kind, from, to,
    square, colour}, each true on its fen; show {label, fromIndex, moves} or None; with two searches, `settings` holds each
    setting's own {verdict, at}."""
    if expect not in EXPECTS:
        raise ValueError(f"unknown expectation {expect!r}")
    if not moves:
        raise ValueError("The line has no moves.")
    two = TWO_SEARCHES if two_searches is None else bool(two_searches)
    score = SCORE_READ if score_read is None else bool(score_read)
    if two and search_b is None:
        raise ValueError("two searches need setting B's search")
    end_depth = int(end_depth or END_DEPTH)
    board, line = parse_line(start_fen, moves)
    you = board.turn
    them = not you

    # every position of the line: p0 = the start, p_i after move i
    boards = [board.copy(stack=False)]
    for mv in line:
        b = boards[-1].copy(stack=False)
        b.push(mv)
        boards.append(b)
    n = len(line)
    searched_a = _search_line(boards, search, depth, end_depth, SEARCH_SECONDS, END_SEARCH_SECONDS, is_cancelled)
    if searched_a is None:
        return None
    searched_b = None
    if two:
        assert search_b is not None
        searched_b = _search_line(boards, search_b, STABLE_DEPTH, STABLE_DEPTH, STABLE_SEARCH_SECONDS,
                                  STABLE_SEARCH_SECONDS, is_cancelled)
        if searched_b is None:
            return None

    base = balance(board, you)
    ja = _Judge(expect, searched_a, boards, line, you, base, score)
    jb = _Judge(expect, searched_b, boards, line, you, base, score) if searched_b is not None else None
    va = ja.walk()
    settings = None
    if jb is not None:
        vb = jb.walk()
        last_yours = max(i for i in range(n) if boards[i].turn == you)
        verdict, at = _combine(va, vb, last_yours)
        settings = {"A": {"verdict": va[0], "at": va[1], "depth": depth},
                    "B": {"verdict": vb[0], "at": vb[1], "depth": STABLE_DEPTH}}
        j = jb                         # the sentences and marks from the deeper setting's searches
        shown_depth, shown_end = STABLE_DEPTH, STABLE_DEPTH
    else:
        verdict, at = va
        j = ja
        shown_depth, shown_end = depth, end_depth
    searched, E, wp_start = j.searched, j.E, j.wp_start
    start_best = j.best_at(0)
    side_name = {chess.WHITE: "White", chess.BLACK: "Black"}
    reading = reading_name(two, score)

    # Maia: their moves' probability at their level (left out when Maia is off or fails: never guessed)
    probs: dict[int, float] = {}
    their_idx = [i for i in range(n) if boards[i].turn == them]
    if maia is not None and their_idx and all(ratings):
        try:
            mrows = maia(start_fen, [m.uci() for m in line], their_idx, int(ratings[0] or 0), int(ratings[1] or 0))
            # every legal move's probability (check.py asks Maia for all of them, not its top few): a move Maia was not
            # asked about is left out, never read as 0%
            for i, row in zip(their_idx, mrows):
                got = dict((u, float(p)) for u, p in row.get("moves", []))
                if line[i].uci() in got:
                    probs[i] = got[line[i].uci()]
        except Exception:
            probs = {}

    rows: list[dict] = []
    marks: list[dict] = []
    show = None
    sentences: list[str] = []
    best_at, is_best_reply = j.best_at, j.is_best_reply

    def arrow(fen: str, mv: chess.Move, colour: str) -> dict:
        return {"fen": fen, "kind": "arrow", "from": chess.square_name(mv.from_square),
                "to": chess.square_name(mv.to_square), "colour": colour}

    def done(title: str, wp_end: float, at_: int | None) -> dict:
        res = _result(verdict, expect, title, sentences, rows, marks, show, shown_depth, shown_end, searched, at_,
                      wp_start=wp_start, wp_end=wp_end, probs=probs)
        res["reading"] = reading
        if settings is not None:
            res["settings"] = settings
        return res

    # ── unclear: the readings could not settle a move (CHECK-2) ──
    if verdict == "unclear":
        assert at is not None
        lab = move_label(boards[at], line[at])
        sentences.append(f"It could not settle {lab}.")
        for i in range(n):
            li = move_label(boards[i], line[i])
            side = "you" if boards[i].turn == you else "they"
            if i < at:
                if side == "you":
                    rep = best_at(i + 1)
                    tail = (f"Holds against their best reply, {move_label(boards[i + 1], rep.move)}."
                            if rep is not None and expect != "unsure" else "")
                    rows.append({"index": i, "label": li, "side": side, "ok": True if expect != "unsure" else None,
                                 "reason": " ".join(x for x in (what_it_does(boards[i], line[i]), tail) if x)})
                else:
                    best_ok, best_line = is_best_reply(i)
                    rows.append({"index": i, "label": li, "side": side, "ok": True,
                                 "reason": (f"{side_name[them]}'s best reply." if best_ok or best_line is None else
                                            f"Not {side_name[them]}'s best ({move_label(boards[i], best_line.move)} is).")})
            elif i == at:
                rows.append({"index": i, "label": li, "side": side, "ok": None, "reason": UNCLEAR_ROW})
            else:
                rows.append({"index": i, "label": li, "side": side, "ok": None,
                             "reason": "Not judged: the move before it could not be settled."})
        return done(UNCLEAR, E[n].wp, at)

    # ── "why not that?": a one-move line, not sure (CK2) ──
    if expect == "unsure" and n == 1:
        best = start_best
        mv = line[0]
        # on the start position (CK2): his move in purple, the engine's best in green when it is another move
        marks.append(arrow(board.fen(), mv, "purple"))
        if best is not None and best.move != mv:
            marks.append(arrow(board.fen(), best.move, "green"))
        lab = move_label(board, mv)
        reply = best_at(1)
        wp_move = wp_you(reply, boards[1], you, searched[1].over)
        worth = score_words(reply, boards[1], you, searched[1].over)
        does = what_it_does(board, mv)
        if verdict == "about":
            if best is not None and best.move != mv:
                title = "About as good as the best move"
                sentences.append(f"{lab}: {worth}; {move_label(board, best.move)}: "
                                 f"{score_words(best, board, you)} (depth {shown_depth}).")
            else:
                title = "The best move"
                sentences.append(f"{lab} is the engine's best move here: {worth} (depth {shown_depth}).")
            rows.append({"index": 0, "label": lab, "side": "you", "ok": True,
                         "reason": " ".join(x for x in (does, f"{side_name[them]}'s best reply is "
                                                        f"{move_label(boards[1], reply.move)}." if reply else "") if x)})
            if reply is not None:
                show = {"label": "Show the line", "fromIndex": 1, "moves": [m.uci() for m in reply.pv[:SHOW_PLIES]]}
        else:
            assert best is not None
            title = f"{move_label(board, best.move)} is better"
            if reply is not None:
                sentences.append(f"{move_label(boards[1], reply.move)} answers it: {line_text(boards[1], reply.pv)}.")
                marks.append(arrow(boards[1].fen(), reply.move, "red"))
            sentences.append(f"{lab}: {worth}; {move_label(board, best.move)}: "
                             f"{score_words(best, board, you)} (depth {shown_depth}).")
            rows.append({"index": 0, "label": lab, "side": "you", "ok": False,
                         "reason": " ".join(x for x in (does, f"{move_label(boards[1], reply.move)} answers it."
                                                        if reply else "") if x)})
            show = {"label": f"Show {move_label(board, best.move)}", "fromIndex": 0,
                    "moves": [m.uci() for m in best.pv[:SHOW_PLIES]]}
        return done(title, wp_move, 0)

    # ── the rows: a tick or a cross per move, with its reason ──
    judged = expect != "unsure"
    # the score read's end rule (B1): the line breaks only at its end, after their last move (E holds right after your
    # last move): their last move is what answers it, and the end's search says why (C checker, round 2)
    end_fail = (verdict == "breaks" and score and at is not None and boards[n - 1].turn != you and at + 1 < n
                and E[at + 1].holds)
    for i in range(n):
        lab = move_label(boards[i], line[i])
        if boards[i].turn == you:
            does = what_it_does(boards[i], line[i])
            if verdict == "breaks" and at == i:
                ref = best_at(i + 1)
                tail = (f"{move_label(boards[n - 1], line[n - 1])} answers it." if end_fail else
                        f"{move_label(boards[i + 1], ref.move)} answers it." if ref is not None
                        else "It does not keep what you expected.")
                rows.append({"index": i, "label": lab, "side": "you", "ok": False,
                             "reason": " ".join(x for x in (does, tail) if x)})
            elif at is not None and i > at:
                rows.append({"index": i, "label": lab, "side": "you", "ok": None,
                             "reason": "Not judged: the line went wrong before it."})
            else:
                rep = best_at(i + 1)
                tail = (f"Holds against their best reply, {move_label(boards[i + 1], rep.move)}."
                        if rep is not None and judged else "")
                rows.append({"index": i, "label": lab, "side": "you", "ok": True if judged else None,
                             "reason": " ".join(x for x in (does, tail) if x)})
        else:
            best_ok, best_line = is_best_reply(i)
            likely = ""
            if i in probs:
                pct = _share(probs[i])
                likely = (f" Players at their level play it {pct} of the time." if probs[i] >= LIKELY
                          else f" Few players at their level play it ({pct}).")
            if verdict == "assumes" and at == i and best_line is not None:
                rows.append({"index": i, "label": lab, "side": "they", "ok": False,
                             "reason": f"Not forced: {move_label(boards[i], best_line.move)} breaks your idea." + likely})
            elif at is not None and i > at and not end_fail:
                rows.append({"index": i, "label": lab, "side": "they", "ok": None,
                             "reason": ("Not judged: the line went wrong before it." + likely)})
            elif best_ok:
                rows.append({"index": i, "label": lab, "side": "they", "ok": True,
                             "reason": f"{side_name[them]}'s best reply." + likely})
            else:
                assert best_line is not None
                rows.append({"index": i, "label": lab, "side": "they", "ok": True,
                             "reason": f"Not {side_name[them]}'s best ({move_label(boards[i], best_line.move)} is); "
                                       f"your idea holds against both." + likely})

    # ── the verdict's sentences ──
    if verdict == "breaks":
        assert at is not None
        mv = line[at]
        lab = move_label(boards[at], mv)
        title = f"Your line breaks at {lab}"
        ref = best_at(at + 1)
        if end_fail:
            # their last move answers it; the end (you to move) against your best is where it falls short
            ans, end_best = line[n - 1], best_at(n)
            sentences.append(f"{move_label(boards[n - 1], ans)} answers it"
                             + (f": {line_text(boards[n], end_best.pv)}." if end_best is not None else "."))
            marks.append(arrow(boards[n - 1].fen(), ans, "red"))
            marks.append({"fen": boards[n - 1].fen(), "kind": "square", "square": chess.square_name(ans.to_square),
                          "colour": "red"})
            sentences.append(_outcome(expect, E[n], end_best, boards[n], you, searched[n].over, searched[n].depth, score))
        elif ref is not None:
            sentences.append(f"{move_label(boards[at + 1], ref.move)} answers it: {line_text(boards[at + 1], ref.pv)}.")
            marks.append(arrow(boards[at + 1].fen(), ref.move, "red"))
            marks.append({"fen": boards[at + 1].fen(), "kind": "square", "square": chess.square_name(ref.move.to_square),
                          "colour": "red"})
        if not end_fail:
            sentences.append(_outcome(expect, E[at + 1], ref, boards[at + 1], you, searched[at + 1].over,
                                      searched[at + 1].depth, score))
        alt = best_at(at)              # your best at the position before the breaking move
        if alt is not None and alt.move != mv:
            alt_lab = move_label(boards[at], alt.move)
            if _alt_holds(expect, alt, boards[at], you, base, wp_start, score):
                sentences.append(f"Instead, {alt_lab} keeps it: the engine's line (depth {shown_depth}).")
            else:
                sentences.append(f"The engine's best move there is {alt_lab} (depth {shown_depth}); it does not reach "
                                 f"\"{EXPECT_WORDS[expect]}\" either.")
            show = {"label": f"Show {alt_lab}", "fromIndex": at, "moves": [m.uci() for m in alt.pv[:SHOW_PLIES]]}
    elif verdict == "assumes":
        assert at is not None
        r = line[at]
        best_line = best_at(at)
        assert best_line is not None
        rl, bl = move_label(boards[at], r), move_label(boards[at], best_line.move)
        title = f"Your line assumes {rl}"
        sentences.append(f"{rl} is not forced: {bl} is {side_name[them]}'s best, and after it "
                         f"{_outcome_short(expect, E[at], score)}.")
        if at in probs:
            sentences.append(f"Players at their level play {rl} {_share(probs[at])} of the time.")
        sentences.append(f"After {rl} your line works: {_outcome_short(expect, E[n], score)}.")
        marks.append(arrow(boards[at].fen(), best_line.move, "red"))
        show = {"label": f"Show {bl}", "fromIndex": at, "moves": [m.uci() for m in best_line.pv[:SHOW_PLIES]]}
    else:
        last = searched[n]
        best = last.lines[0] if last.lines else None
        title = {"holds": "Your line holds", "same": "Your line keeps the position about as it was",
                 "ended": "How your line ends"}[verdict]
        sentences.append(_outcome(expect, E[n], best, boards[n], you, last.over, last.depth, score))
        if best is not None:
            sentences.append(f"Against the best defence: {line_text(boards[n], best.pv)} (depth {last.depth}).")
            show = {"label": "Show the line", "fromIndex": n, "moves": [m.uci() for m in best.pv[:SHOW_PLIES]]}
    return done(title, E[n].wp, at)


def _alt_holds(expect: str, alt: Line, board: chess.Board, you: chess.Color, base: int, wp_start: float,
               score: bool = False) -> bool:
    """Whether the engine's best move at *board* (your move) reaches what you expected along its own line."""
    after = board.copy(stack=False)
    after.push(alt.move)
    if expect == "material" and score:
        return score_pawns(alt, board, you) >= base + MATERIAL_GAIN
    if expect == "material":
        sb, eb, _k = settled(after, alt.pv[1:], you)
        return sb - base >= MATERIAL_GAIN and eb - base >= MATERIAL_GAIN and not (alt.mate is not None and alt.mate < 0)
    if expect == "mate":
        return alt.mate is not None and alt.mate > 0
    if expect == "better":
        return win_prob(alt.cp, alt.mate) - wp_start >= BETTER_MARGIN
    return True


def _pawns_words(sc: float) -> str:
    if sc == float("inf"):
        return "a mate for you"
    if sc == float("-inf"):
        return "a mate against you"
    return f"about {sc:+.1f} for you"


def _outcome(expect: str, e: Expect, best: Line | None, board: chess.Board, you: chess.Color, over: str | None,
             depth: int = C.ANALYSIS_STANDARD_DEPTH, score_read: bool = False) -> str:
    score = score_words(best, board, you, over)
    if expect == "material" and score_read:
        # S2: the engine's score against the material he expected, not the material at the end of one line
        if e.holds:
            return f"Against the best defence the engine's score is {score}: at least the point of material you expected."
        if mate_against(best, board, you, over):
            return f"You get mated: {score}."
        return f"Against the best defence the engine's score is {score}: not the material you expected."
    if expect == "material":
        if e.holds:
            # the material at the engine line's end, not "the engine agrees": its score can still be against you (B2 round 2,
            # P1-047: "+1, and the engine agrees (about -4.5 for you)")
            return (f"After the exchanges {material_words(e.gain)}, and still {points(e.gain_end)} up at the end of the "
                    f"engine's line ({score}).")
        if mate_against(best, board, you, over):
            return f"You get mated: {score}."
        if e.gain >= MATERIAL_GAIN:
            return (f"After the exchanges {material_words(e.gain)}, but the engine's line gives it back: by its end "
                    f"{material_words(e.gain_end)} ({score}).")
        return f"After the exchanges {material_words(e.gain)}: no material won ({score})."
    if expect == "mate":
        if e.mate is not None:
            return "Checkmate." if e.mate == 0 else f"Mate in {e.mate} against any defence."
        return f"The engine finds no forced mate (depth {depth}): {score}."
    if expect == "better":
        trend = {"better": "better than", "worse": "worse than", "same": "about the same as"}[e.state]
        return f"At the end {score}: your winning chances are {trend} at the start."
    bits = [score, material_words(e.gain)]
    return "It ends " + "; ".join(bits) + "."


def _outcome_short(expect: str, e: Expect, score_read: bool = False) -> str:
    if expect == "material" and score_read:
        return (f"you win material (the engine's score: {_pawns_words(e.sc)})" if e.holds
                else f"the engine's score is {_pawns_words(e.sc)}")
    if expect == "material":
        return f"you win material ({material_words(e.gain)})" if e.holds else material_words(e.gain)
    if expect == "mate":
        return "the engine finds no forced mate" if e.mate is None else f"it is mate in {e.mate}"
    if expect == "better":
        return {"better": "your position is better than at the start",
                "same": "your position is about as it was at the start",
                "worse": "your position is worse than at the start"}[e.state]
    return material_words(e.gain)


def _result(verdict, expect, title, sentences, rows, marks, show, depth, end_depth, searched, at, *,
            wp_start: float, wp_end: float, probs: dict[int, float]) -> dict:
    return {"verdict": verdict, "expect": expect, "title": title, "sentences": [s for s in sentences if s],
            "rows": rows, "marks": marks, "show": show, "at": at, "depth": depth, "endDepth": end_depth,
            "wpStart": round(wp_start, 4), "wpEnd": round(wp_end, 4),
            "maia": {str(i): round(p, 4) for i, p in probs.items()},
            "best": [{"fen": s.fen, "move": s.lines[0].move.uci() if s.lines else None,
                      "cp": s.lines[0].cp if s.lines else None, "mate": s.lines[0].mate if s.lines else None}
                     for s in searched]}


def best_reply(search: Search, fen: str, *, depth: int = C.ANALYSIS_STANDARD_DEPTH) -> dict:
    """"Let them answer": the best defence at *fen*, and its line."""
    board = chess.Board(fen)
    if not any(board.legal_moves):
        return {"fen": fen, "move": None, "san": None, "pv": []}
    lines = search(board, depth, 1, SEARCH_SECONDS)
    if not lines:
        return {"fen": fen, "move": None, "san": None, "pv": []}
    best = lines[0]
    return {"fen": fen, "move": best.move.uci(), "san": board.san(best.move), "pv": [m.uci() for m in best.pv]}
