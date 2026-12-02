"""The tactical event record (TIMELINE-1; TIMELINE.md "Definitions").

An **idea** is a concrete forcing gain for one side, as gate P and coach.proven define one: a stored engine line in
which that side mates, or holds a gain of at least PV_MATERIAL_THETA, every one of its moves up to the hold a check,
capture or promotion. Attacks that pay only in evaluation are out of scope.

Each idea has lifecycle **events** (SET_UP, AVAILABLE, UNADDRESSED, PARRIED, EXPLOITED, MISSED, LAPSED), each with its
**evidence items** (BOARD, ENGINE, GAME, INFERENCE) and a **certainty** derived from their types, stored beside them.
No certainty level means "forced": the defender's alternatives are never checked.

Everything here reads stored analysis only (no engine): the side to move's best line at each ply, the refutation at
ply N+1, and the null-move results the coach stored (its parried threats, and since TIMELINE-1 every null-search line
it computes). The record is a cache, recomputed when TIMELINE_VERSION (or the coach's or the themes' version) changes.

The decisions reuse the coach's proofs (coach.chance_at, coach.allowed_threat_at, coach.parried_threat_at) for both
sides, so that on the user's plies the record agrees with the stored coach moments (TIMELINE.md "Coach agreement").
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Callable, Sequence

import chess

from zugzwang import config as C
from zugzwang.core import coach as CO
from zugzwang.core import themes as T
from zugzwang.core.classification import win_prob
from zugzwang.core.pv_reading import (
    HOLD_MIN, LineReading, _attacker_gain, consistent, decided, forcing_to_hold, read_line, read_ply)

#: 1 (TIMELINE-1 B, 2026-11-29): the first record.
#: 2 (EXPLAIN-2 B, 2026-11-30): the owner's four set-up fixes (TIMELINE.md "The set-up fixes"): the credit to the right move
#: (already there, forced moves, the completing move, the tactic's own start); the wording lives in core/explain_setup.py.
#: 3 (EXPLAIN-3 C, 2026-12-01): only real tactics are set up or allowed, the tactic named; "allowed by" only.
#: 4 (EXPLAIN-4 B, 2026-12-01): the gain an "allowed by" names holds against every reply (gain_holds; the owner's R7).
#: 5 (EXPLAIN-5 C, 2026-12-01): no credit for a move before which the tactic already worked and which did not stop it: a mate
#:   already forced there, or threatened there (the stored null-move threat, or a mate by checks on the board) and still
#:   there after the move, or the same gain in that position's stored threat still won after it (already_there_e5;
#:   EXPLAIN-4's A027).
TIMELINE_VERSION = 5

KINDS = ("SET_UP", "AVAILABLE", "UNADDRESSED", "PARRIED", "EXPLOITED", "MISSED", "LAPSED")
PRECONDITIONS = ("P1", "P2", "P3", "P4", "P5", "P6", "P7")
#: Owner decision 3 (2026-11-29): an event kind or a SET_UP precondition type whose hand-checked precision is below
#: 0.90 is left out of the record. These sets hold what passed (TIMELINE.md "Precision"; review/reports/TIMELINE-1.md).
#: Measured 2026-11-30 (review/scratch/timeline1/precision_report.out, round 2): every kind passed; of the types P1, P3, P4
#: passed and P2 (26/30), P5 (10/30), P6 (21/30) did not, so they are left out.
ENABLED_KINDS: frozenset[str] = frozenset(KINDS)
ENABLED_PRECONDITIONS: frozenset[str] = frozenset({"P1", "P3", "P4"})
#: How many plies before an idea's first AVAILABLE (or the threat's ply) a move may set it up: the largest of 2, 4, 6, 8
#: whose SET_UP precision on the seeded half 0 reached 0.90 (all did: 0.97, 0.98, 0.96, 0.96), judged on half 1
#: (0.912 at 8, on the final record). TIMELINE.md "The window".
SETUP_WINDOW = 8

#: The attacker's capturing moves after the hold that an idea's anatomy reads (a fork's second capture).
FOLLOW_UP = 2

ACTOR_SET_UP_BY = "set_up_by"      # the beneficiary's own move
ACTOR_ALLOWED_BY = "allowed_by"    # the victim's move

#: The sub-rules of each precondition type (TIMELINE.md "SET_UP"); P4.landing_line was added by C4 (TIMELINE.md "Additions").
PRECONDITION_RULES = ("P1.arrival", "P2.path", "P2.check_ray", "P3.target", "P4.loose", "P4.outnumbered", "P4.landing",
                      "P4.landing_line", "P5.flight_blocked", "P5.flight_covered", "P5.no_safe_square", "P6.path",
                      "P7.line_works")
#: Owner decision 3 applied per sub-rule as well, stricter than the bar: P4.outnumbered (8/10 in round 2) is left out
#: although its type passed.
ENABLED_RULES: frozenset[str] = frozenset(PRECONDITION_RULES) - {"P4.outnumbered"}

#: What each precondition type means (TIMELINE.md "SET_UP").
PRECONDITION_NAMES = {
    "P1": "the executing piece can reach its launch square",
    "P2": "the lines the idea needs are open",
    "P3": "the targets stand on the squares the idea hits",
    "P4": "a target is not defended enough",
    "P5": "the target has no escape",
    "P6": "the promotion path is clear",
    "P7": "the idea's line works (added by EXPLAIN-2 B for the opponent's completing move)",
}

_NAMES = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop", chess.ROOK: "rook",
          chess.QUEEN: "queen", chess.KING: "king"}


def _side(colour: bool) -> str:
    return "white" if colour == chess.WHITE else "black"


def _pname(p: chess.Piece) -> str:
    return _NAMES[p.piece_type]


def _sq(s: int) -> str:
    return chess.square_name(s)


# ── the three types ──────────────────────────────────────────────────────────

@dataclass
class Evidence:
    """One evidence item, of one type:
    BOARD: fen, squares, fact.
    ENGINE: run, ply, depth (the run's, or the null search's), rank (1 = the top line; "null" for a null-move search),
            score {cp, mate} (the searched side's view), line (UCI), source ("best" | "refutation" | "null").
    GAME: plies, moves (UCI) as played.
    INFERENCE: rule, version, rests_on (indices of the event's other items), reasons (for gate P: each check and its
            value, so which passed is on record)."""
    type: str
    data: dict

    def to_dict(self) -> dict:
        return {"type": self.type, **self.data}


@dataclass
class Idea:
    key: str                    # stable within the run: "<first ply>:<side>:<key move>"
    side: str                   # the beneficiary: "white" | "black"
    themes: list[str]           # coach theme tags (coach.line_themes), primary first
    targets: list[dict]         # [{square, piece}] on the board the line starts from
    executing: dict             # {square, piece}: the piece making the key move, and where it stands
    value: float                # material at stake in pawns (0 for a mate)
    mate: bool
    line: list[str]             # the execution line, trimmed to its hold (UCI)
    fen: str                    # the board the line starts from (a null-move board for a threat)
    source: dict                # {run, ply, rank, source}: where the line came from
    follow_up: list[str] = field(default_factory=list)   # the stored line's moves after the hold in which the
    #   attacker goes on capturing (at most FOLLOW_UP attacker moves): read for the targets and preconditions only

    @property
    def anatomy(self) -> list[str]:
        return list(self.line) + list(self.follow_up)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Event:
    idea: str
    kind: str
    ply: int                    # move_analyses.ply: the move this event is at (for AVAILABLE, the ply to move)
    side: str                   # the side moving at that ply
    evidence: list[Evidence]
    certainty: str = ""
    actor: str | None = None    # SET_UP only: set_up_by | allowed_by (never merged)
    completes: bool = False     # SET_UP only: the last contributing move before the idea became available
    preconditions: list[dict] = field(default_factory=list)   # SET_UP only: [{type, fact}] turned false → true
    version: int = TIMELINE_VERSION
    run: int = 0

    def to_dict(self) -> dict:
        d = asdict(self)
        d["evidence"] = [e.to_dict() for e in self.evidence]
        return d


@dataclass
class Timeline:
    run: int
    ideas: list[Idea]
    events: list[Event]
    #: what EXPLAIN-2 B's credit fixes did per idea (credit_setups' trace): for the measurement, not stored
    setup_notes: list[dict] = field(default_factory=list)

    def to_json(self) -> tuple[str, str]:
        return (json.dumps([i.to_dict() for i in self.ideas]), json.dumps([e.to_dict() for e in self.events]))


# ── certainty (TIMELINE.md "Certainty") ──────────────────────────────────────

#: The levels, from what the event's evidence items are. None says "forced": the defender's other moves are never
#: checked. ENGINE alone is one stored line; GAME is what was played; BOARD is a direct observation of a position.
CERTAINTY_LEVELS = ("engine", "engine+game", "board+engine", "board+game+engine", "board+game")


def certainty(evidence: Sequence[Evidence]) -> str:
    types = {e.type for e in evidence}
    b, e, g = "BOARD" in types, "ENGINE" in types, "GAME" in types
    if b and g and e:
        return "board+game+engine"
    if b and e:
        return "board+engine"
    if b and g:
        return "board+game"
    if e and g:
        return "engine+game"
    return "engine"


# ── gate P's reasons (what each check found) ─────────────────────────────────

def proof_reasons(lr: LineReading) -> dict:
    return {"legal": lr.stopped_at != 0 and bool(lr.steps),
            "mate": bool(lr.mate and lr.mated is not None and lr.mated != lr.attacker),
            "gain": round(_attacker_gain(lr), 1), "theta": C.PV_MATERIAL_THETA,
            "held_from": lr.gain_held_from, "mate_on": lr.mate_on, "forcing_prefix": lr.forcing_prefix,
            "forcing_to_hold": forcing_to_hold(lr), "proven": CO.proven(lr)}


def _decided_reason(m) -> dict:
    if m.score_before_cp is None and m.score_before_mate is None:
        return {"scored": False, "passed": False}
    p = win_prob(m.score_before_cp, m.score_before_mate)
    return {"scored": True, "p": round(max(p, 1 - p), 3), "max": C.PV_DECIDED_MIN,
            "passed": max(p, 1 - p) < C.PV_DECIDED_MIN}


def _cp(cp, mate) -> int:
    return CO._cp(cp, mate)


def _score(m) -> dict:
    return {"cp": m.score_before_cp, "mate": m.score_before_mate}


# ── the plies, as the record reads them ──────────────────────────────────────

class Game:
    """The run's plies with their boards, and piece identity traced back through the moves played."""

    def __init__(self, plies: Sequence, final_lines: Sequence[dict], run: int, depth: int) -> None:
        self.plies = list(plies)
        self.final = list(final_lines or [])
        self.run = run
        self.depth = depth
        #: index -> (null-move line, score, depth, stored moment): the stored threats (compute_run fills it)
        self.nulls: dict = {}
        self.boards: list[chess.Board] = [chess.Board(m.fen_before) for m in self.plies]
        if self.plies:
            last = self.boards[-1].copy(stack=False)
            try:
                last.push_uci(self.plies[-1].played_uci)
            except ValueError:
                pass
            self.boards.append(last)

    def board(self, k: int) -> chess.Board:
        """The board before ply k (k = len(plies): after the last move)."""
        return self.boards[k]

    def mover(self, k: int) -> bool:
        return self.boards[k].turn

    def move(self, k: int) -> chess.Move:
        return chess.Move.from_uci(self.plies[k].played_uci)

    def where_before(self, k: int, square: int | None) -> int | None:
        """The square, on the board before ply k, of the piece standing on *square* after ply k (None: gone)."""
        if square is None:
            return None
        b, mv = self.boards[k], self.move(k)
        if mv.to_square == square:
            return mv.from_square
        if b.is_castling(mv):
            rank = chess.square_rank(mv.from_square)
            ks = chess.square_file(mv.to_square) > chess.square_file(mv.from_square)
            if square == chess.square(5 if ks else 3, rank):
                return chess.square(7 if ks else 0, rank)
        if square == mv.from_square:
            return None                    # something else stood there after the move? cannot be ours
        return square

    def trace(self, anchor: int, square: int, back: int) -> dict[int, int | None]:
        """{k: the piece's square on the board before ply k} for k = anchor down to anchor - back."""
        out: dict[int, int | None] = {anchor: square}
        cur: int | None = square
        for k in range(anchor - 1, max(-1, anchor - back - 1), -1):
            cur = self.where_before(k, cur)
            out[k] = cur
        return out


# ── preconditions P1–P6 (TIMELINE.md "SET_UP") ───────────────────────────────

@dataclass
class Atom:
    """One precondition fact read from the idea's execution line, checkable on any board of the game. *pieces* are
    the squares (on the anchor board) of the pieces it is about; their squares on earlier boards come from
    Game.trace. check(board, where) -> bool, where maps each anchor square in *pieces* to its square on that board."""
    type: str
    fact: str                    # plain words, as on the anchor board
    pieces: tuple[int, ...]
    check: Callable[[chess.Board, dict[int, int | None]], bool]
    squares: tuple[int, ...] = ()     # every square the fact is about (for the BOARD evidence)
    rule: str = ""                    # the sub-rule (PRECONDITION_RULES), so precision can be measured per rule


def _on(board: chess.Board, sq: int | None, piece: chess.Piece) -> bool:
    return sq is not None and board.piece_at(sq) == piece


def _empty(board: chess.Board, squares: Sequence[int]) -> bool:
    return all(board.piece_at(s) is None for s in squares)


def _defenders(board: chess.Board, colour: bool, sq: int) -> int:
    return len(board.attackers(colour, sq))


def _safe_exits(board: chess.Board, sq: int) -> int:
    """How many moves the piece on sq has to a square the other side does not attack (its own turn assumed)."""
    p = board.piece_at(sq)
    if p is None:
        return 0
    b = board.copy(stack=False)
    b.turn = p.color
    b.ep_square = None
    n = 0
    for mv in b.pseudo_legal_moves:
        if mv.from_square != sq:
            continue
        t = b.copy(stack=False)
        t.push(mv)
        if not t.attackers(not p.color, mv.to_square):
            n += 1
    return n


def atoms_for(start: chess.Board, line: Sequence[str]) -> tuple[list[Atom], dict]:
    """The precondition atoms of an idea whose execution line *line* starts on *start* (the attacker to move), each
    true on *start* by construction (an atom false there is no precondition of this idea). Also returns the idea's
    anatomy: executing piece, targets."""
    attacker = start.turn
    victim = not attacker
    tl = T.ThemeLine.from_ucis(start.fen(), list(line))
    moves = tl.moves
    if not moves:
        return [], {"executing": None, "targets": []}
    key = moves[0]
    ex_piece = start.piece_at(key.from_square)
    assert ex_piece is not None
    # the defender's pieces that the attacker captures or checks in the line, before they move in it
    moved_in_line: set[int] = set()            # anchor squares of the victim's pieces that moved
    origin: dict[int, int] = {}                # current square -> anchor square, victim's pieces
    for s in start.piece_map():
        if start.piece_at(s).color == victim:
            origin[s] = s
    targets: dict[int, chess.Piece] = {}       # anchor square -> piece
    king_checked = False
    for i, mv in enumerate(moves):
        b = tl.before(i)
        if b.turn == attacker:
            cap_sq = mv.to_square
            if b.is_en_passant(mv):
                cap_sq = chess.square(chess.square_file(mv.to_square), chess.square_rank(mv.from_square))
            if b.is_capture(mv) and cap_sq in origin and origin[cap_sq] not in moved_in_line:
                a = origin[cap_sq]
                targets[a] = start.piece_at(a)
            after = tl.after(i)
            if after.is_check():
                ks = after.king(victim)
                if ks is not None and ks in origin and origin[ks] not in moved_in_line:
                    targets[origin[ks]] = start.piece_at(origin[ks])
                    king_checked = True
            if b.is_capture(mv) and cap_sq in origin:
                origin.pop(cap_sq)
        else:
            if mv.from_square in origin:
                a = origin.pop(mv.from_square)
                moved_in_line.add(a)
                origin[mv.to_square] = a
                if b.is_castling(mv):
                    pass
            if b.is_capture(mv):
                pass
    atoms: list[Atom] = []
    f, t = key.from_square, key.to_square
    pn = _pname(ex_piece)
    # P1: the executing piece stands on its square, from which it plays the key move
    atoms.append(Atom("P1", f"the {pn} stands on {_sq(f)}, from where it goes to {_sq(t)}", (f,),
                      lambda b, w, f=f, p=ex_piece: _on(b, w.get(f), p) and w.get(f) == f, (f, t), "P1.arrival"))
    # P2: the lines the attacker's sliding moves in the line need (squares empty on the start board)
    seen_paths: set[tuple[int, ...]] = set()
    for i in tl.mine():
        b, mv = tl.before(i), moves[i]
        pc = b.piece_at(mv.from_square)
        if pc is None or pc.piece_type not in T.SLIDERS:
            continue
        path = tuple(s for s in chess.SquareSet.between(mv.from_square, mv.to_square)
                     if start.piece_at(s) is None and b.piece_at(s) is None)
        if path and path not in seen_paths:
            seen_paths.add(path)
            atoms.append(Atom("P2", f"the line {_sq(mv.from_square)}–{_sq(mv.to_square)} is open", (),
                              lambda bb, _w, path=path: _empty(bb, path), path, "P2.path"))
        after = tl.after(i)
        if after.is_check():
            for c in after.checkers():
                cp = after.piece_at(c)
                ks = after.king(victim)
                if cp is None or cp.piece_type not in T.SLIDERS or ks is None:
                    continue
                ray = tuple(s for s in chess.SquareSet.between(c, ks) if start.piece_at(s) is None)
                if ray and ray not in seen_paths:
                    seen_paths.add(ray)
                    atoms.append(Atom("P2", f"the line {_sq(c)}–{_sq(ks)} to the king is open", (),
                                      lambda bb, _w, ray=ray: _empty(bb, ray), ray, "P2.check_ray"))
    # P3: each target stands on its square (the fork's squares, the alignment, the piece to be taken). EXPLAIN-2 B, round 2
    # of the markers: the king only when the tactic's first move checks it (a fork with check); a king standing where a
    # later check of the line lands (after castling, say) was "not what the tactic needs" in 2 of 11 wrong
    key_checks = start.gives_check(key)
    for a, p in sorted(targets.items()):
        if p.piece_type == chess.KING and EXPLAIN2_NO_KING_TARGET and not key_checks:
            continue
        atoms.append(Atom("P3", f"the {_pname(p)} stands on {_sq(a)}, where the line hits it", (a,),
                          lambda b, w, a=a, p=p: _on(b, w.get(a), p) and w.get(a) == a, (a,), "P3.target"))
    # P4: a captured target is not defended enough (no defender, or fewer defenders than attackers)
    for a, p in sorted(targets.items()):
        if p.piece_type == chess.KING:
            continue
        # square-based: the fact is about who covers the square, so it turns only when a defender or attacker moves
        # (the target's own arrival is P3)
        if T.loose(start, a):
            atoms.append(Atom("P4", f"nothing of the other side defends {_sq(a)}, where the {_pname(p)} stands", (),
                              lambda b, _w, a=a, v=victim: not b.attackers(v, a), (a,), "P4.loose"))
        elif _defenders(start, attacker, a) > _defenders(start, victim, a):
            atoms.append(Atom("P4", f"{_sq(a)}, where the {_pname(p)} stands, has more attackers than defenders", (),
                              lambda b, _w, a=a, s=attacker: _defenders(b, s, a) > _defenders(b, not s, a),
                              (a,), "P4.outnumbered"))
    # P4: the square the executing piece lands on (when it takes nothing there) is not covered by the other side
    if start.piece_at(t) is None and not start.attackers(victim, t):
        atoms.append(Atom("P4", f"nothing of the other side covers {_sq(t)}, where the {pn} lands", (),
                          lambda b, _w, t=t, v=victim: not b.attackers(v, t), (t,), "P4.landing"))
    # P4 (added by TIMELINE-1 C4, explicitly: TIMELINE.md "Additions"): a square a later attacker move of the line lands
    # on, when nothing of the other side covers it on the start board (a defender of the mating square, or of the square
    # a second capture is made from, gone)
    seen_land = {t}
    for i in list(tl.mine())[1:]:
        mv = moves[i]
        d = mv.to_square
        if d in seen_land or start.attackers(victim, d):
            continue
        occ = start.piece_at(d)
        if occ is not None and occ.color == attacker:
            continue
        seen_land.add(d)
        pc = tl.before(i).piece_at(mv.from_square)
        atoms.append(Atom("P4", f"nothing of the other side covers {_sq(d)}, where the "
                                f"{_pname(pc) if pc else 'piece'} lands later in the line", (),
                          lambda b, _w, d=d, v=victim: not b.attackers(v, d), (d,), "P4.landing_line"))
    # P5: no escape: the mated king's squares taken, a captured target with no safe square
    if tl.mated():
        final = tl.final()
        ks = final.king(victim)
        k0 = start.king(victim)
        if ks is not None and ks == k0:
            kp = start.piece_at(k0)
            for s in chess.SquareSet(chess.BB_KING_ATTACKS[k0]):
                occ = start.piece_at(s)
                if occ is not None and occ.color == victim:
                    atoms.append(Atom("P5", f"the king's square {_sq(s)} is blocked by its own {_pname(occ)}",
                                      (k0,), lambda b, w, s=s, k0=k0, kp=kp, v=victim: _on(b, w.get(k0), kp)
                                      and w.get(k0) == k0 and (b.piece_at(s) is not None
                                                                and b.piece_at(s).color == v), (k0, s), "P5.flight_blocked"))
                elif occ is None and start.attackers(attacker, s):
                    atoms.append(Atom("P5", f"the king's square {_sq(s)} is covered", (k0,),
                                      lambda b, w, s=s, k0=k0, kp=kp, at=attacker: _on(b, w.get(k0), kp)
                                      and w.get(k0) == k0 and b.piece_at(s) is None
                                      and bool(b.attackers(at, s)), (k0, s), "P5.flight_covered"))
    for a, p in sorted(targets.items()):
        if p.piece_type in (chess.KING, chess.PAWN):
            continue
        if _safe_exits(start, a) == 0:
            atoms.append(Atom("P5", f"the {_pname(p)} on {_sq(a)} has no safe square", (a,),
                              lambda b, w, a=a, p=p: _on(b, w.get(a), p) and w.get(a) == a
                              and _safe_exits(b, a) == 0, (a,), "P5.no_safe_square"))
    # P6: the promotion path of a pawn the attacker promotes in the line
    for i in tl.mine():
        mv = moves[i]
        if not mv.promotion:
            continue
        # where the pawn stood on the start board: back through the attacker's earlier moves in the line
        sq = mv.from_square
        for j in range(i - 2, -1, -2):
            if moves[j].to_square == sq:
                sq = moves[j].from_square
        pawn = start.piece_at(sq)
        if pawn is None or pawn.piece_type != chess.PAWN or pawn.color != attacker:
            continue
        step = 8 if attacker == chess.WHITE else -8
        path = []
        s = sq + step
        while 0 <= s < 64:
            if chess.square_file(s) != chess.square_file(sq):
                break
            if start.piece_at(s) is None:
                path.append(s)
            else:
                break
            if chess.square_rank(s) in (0, 7):
                break
            s += step
        if path:
            pt = tuple(path)
            # square-based: the squares ahead are empty (the pawn's own arrival is P1 when it is the executing piece)
            atoms.append(Atom("P6", f"the squares {_sq(pt[0])}–{_sq(pt[-1])} ahead of the pawn on {_sq(sq)} are empty", (),
                              lambda b, _w, pt=pt: _empty(b, pt), (sq, *pt), "P6.path"))
    anatomy = {"executing": {"square": _sq(f), "piece": ex_piece.symbol()},
               "targets": [{"square": _sq(a), "piece": p.symbol()} for a, p in sorted(targets.items())],
               "king_checked": king_checked}
    return [a for a in atoms if a.check(start, {s: s for s in a.pieces})], anatomy


def setup_moves(game: Game, anchor: int, start: chess.Board, line: Sequence[str], side: bool,
                window: int = SETUP_WINDOW, enabled: frozenset[str] | None = None) -> list[dict]:
    """The moves in the *window* plies before *anchor* that turned a precondition atom from false to true, the atom
    then staying true on every board up to the anchor. *start* is the anchor board (a null-move board for a threat:
    the same placement). Newest first: [{ply, actor, atoms: [(type, fact)], before, after}]."""
    enabled = ENABLED_PRECONDITIONS if enabled is None else enabled
    atoms, _ = atoms_for(start, line)
    # an explicit *enabled* only narrows: the bar (ENABLED_PRECONDITIONS, ENABLED_RULES) always binds
    atoms = [a for a in atoms if (a.type in enabled or a.rule in enabled) and a.rule in ENABLED_RULES
             and a.type in ENABLED_PRECONDITIONS]
    if not atoms:
        return []
    lo = max(0, anchor - window)
    tracks = {s: game.trace(anchor, s, anchor - lo) for a in atoms for s in a.pieces}

    def holds(a: Atom, k: int) -> bool:
        b = start if k == anchor else game.board(k)
        return a.check(b, {s: tracks[s].get(k) for s in a.pieces})

    out = []
    for k in range(anchor - 1, lo - 1, -1):
        turned = []
        for a in atoms:
            if holds(a, k):
                continue
            if all(holds(a, j) for j in range(k + 1, anchor + 1)):
                turned.append(a)
        if turned:
            out.append({"ply": game.plies[k].ply, "index": k,
                        "actor": ACTOR_SET_UP_BY if game.mover(k) == side else ACTOR_ALLOWED_BY,
                        "atoms": [(a.type, a.fact) for a in turned],
                        "rules": [a.rule for a in turned],
                        "squares": sorted({_sq(s) for a in turned for s in a.squares})})
    return out


def follow_up(fen: str, full: Sequence[str], trimmed: Sequence[str]) -> list[str]:
    """The moves of the stored line after the trimmed part, as long as each of the attacker's is a capture or a
    promotion (at most FOLLOW_UP of them, each with the defender's reply before it)."""
    b = chess.Board(fen)
    for u in trimmed:
        b.push_uci(u)
    out: list[str] = []
    rest = list(full[len(trimmed):])
    n = 0
    for j in range(0, len(rest) - 1, 2):
        try:
            reply, mine = chess.Move.from_uci(rest[j]), chess.Move.from_uci(rest[j + 1])
        except ValueError:
            break
        if reply not in b.legal_moves:
            break
        b2 = b.copy(stack=False)
        b2.push(reply)
        if mine not in b2.legal_moves or not (b2.is_capture(mine) or mine.promotion):
            break
        b2.push(mine)
        b = b2
        out += [rest[j], rest[j + 1]]
        n += 1
        if n >= FOLLOW_UP:
            break
    return out


def forcing_value(fen: str, anatomy: Sequence[str]) -> tuple[float, bool]:
    """What the forcing part of an idea wins, from the board it starts on: the material after its execution line and
    follow-up (settled: the side to move's best capture taken into account), from the attacker's side; and whether it
    mates. (The coach's gain counts the whole stored line, quiet moves included; a claim of a forcing win must not.)"""
    start = chess.Board(fen)
    lr = read_line(fen, list(anatomy), start.turn, 0)
    mate = bool(lr.mate and lr.mated is not None and lr.mated != lr.attacker)
    return round(_attacker_gain(lr), 1), mate


def net_from_before(game: "Game", index: int, fen: str, anatomy: Sequence[str]) -> float | None:
    """The idea's gain counted from the board before the previous move, when that move was the other side's capture:
    a gain that only takes back what that capture took completes an exchange (None when the previous move was no
    capture by the other side)."""
    if index <= 0 or index > len(game.plies):
        return None
    prev = game.board(index - 1)
    mv = game.move(index - 1)
    side = chess.Board(fen).turn
    if prev.turn == side or not prev.is_capture(mv):
        return None
    start = chess.Board(fen)
    lr = read_line(fen, list(anatomy), side, 0)
    from zugzwang.core.pv_reading import balance as _bal
    return round(lr.settled_end - _bal(prev, side), 1) if start.turn == side else None


def idea_ok(game: "Game", index: int, fen: str, anatomy: Sequence[str]) -> tuple[bool, dict]:
    """The record's own bar on an idea at ply index (on top of the coach's proof): its forcing part wins at least
    PV_MATERIAL_THETA or mates, and it does not merely complete an exchange (TIMELINE.md "Which ideas")."""
    value, mate = forcing_value(fen, anatomy)
    net = net_from_before(game, index, fen, anatomy)
    ok = mate or (value >= C.PV_MATERIAL_THETA and (net is None or net >= HOLD_MIN))
    return ok, {"forcing_value": value, "mate": mate, "theta": C.PV_MATERIAL_THETA,
                "net_from_before_previous_capture": net, "exchange_min": HOLD_MIN}


# ── idea identity (TIMELINE.md "Idea identity") ──────────────────────────────

def _same_idea(game: Game, earlier: "Idea", e_index: int, later_line: Sequence[str], later_fen: str,
               l_index: int, later_themes: Sequence[str], later_full: Sequence[str] | None = None) -> bool:
    """The later availability is the same idea as the earlier one: the same side; the same key move; or the same
    executing piece (traced through the moves between) with a target in common and the same primary theme."""
    if earlier.line and later_line and earlier.line[0] == later_line[0]:
        return True
    if l_index - e_index > 2 or l_index <= e_index:
        return False
    later = chess.Board(later_fen)
    km = chess.Move.from_uci(later_line[0])
    ex_now = km.from_square
    back = game.trace(l_index, ex_now, l_index - e_index) if l_index < len(game.plies) + 1 else {}
    if back.get(e_index) != chess.parse_square(earlier.executing["square"]):
        return False
    _, anat = atoms_for(later, list(later_line) + follow_up(later_fen, later_full or later_line, later_line))
    t_now = {d["square"] for d in anat["targets"]}
    t_then = set()
    for d in earlier.targets:
        t_then.add(d["square"])
    # the earlier targets traced forward = the later targets traced back
    traced = set()
    for d in anat["targets"]:
        s = game.trace(l_index, chess.parse_square(d["square"]), l_index - e_index).get(e_index)
        if s is not None:
            traced.add(_sq(s))
    if not (traced & t_then) and not (t_now & t_then):
        return False
    # the same theme, when both name one (the coach's tags often miss a fork's first capture)
    return not (earlier.themes and later_themes and not set(earlier.themes) & set(later_themes))


# ── the record for one run ───────────────────────────────────────────────────

def _engine(game: Game, ply_index: int, line: Sequence[str], rank, source: str, score: dict,
            depth: int | None = None) -> Evidence:
    ply = game.plies[ply_index].ply if ply_index < len(game.plies) else len(game.plies)
    return Evidence("ENGINE", {"run": game.run, "ply": ply, "depth": game.depth if depth is None else depth,
                               "rank": rank, "score": score, "line": list(line), "source": source})


def _game_ev(game: Game, i: int, n: int = 1) -> Evidence:
    idx = list(range(i, min(len(game.plies), i + n)))
    return Evidence("GAME", {"plies": [game.plies[k].ply for k in idx],
                             "moves": [game.plies[k].played_uci for k in idx]})


def _played_out(game: Game, i: int, line: Sequence[str]) -> int:
    """How many moves of *line* the game played from ply i on."""
    n = 0
    for j, u in enumerate(line):
        if i + j >= len(game.plies) or game.plies[i + j].played_uci != u:
            break
        n += 1
    return n


def _chance_reasons(game: Game, i: int, lr: LineReading) -> dict:
    m = game.plies[i]
    lines = m.lines or []
    gap = None
    if len(lines) >= 2:
        gap = _cp(lines[0].get("cp"), lines[0].get("mate")) - _cp(lines[1].get("cp"), lines[1].get("mate"))
    return {"book": bool(m.is_book), "not_decided": _decided_reason(m), "proof": proof_reasons(lr),
            "gap_to_second_cp": gap, "gap_min_cp": C.PV_CONSISTENCY_MIN_CP}


def _missed_reasons(game: Game, i: int, best: Sequence[str]) -> dict:
    m = game.plies[i]
    ref = CO._refutation(game.plies, game.final, i)
    loss = _cp(m.score_before_cp, m.score_before_mate) - _cp(m.score_after_cp, m.score_after_mate)
    out = {"played_loss_cp": loss, "loss_min_cp": C.PV_CONSISTENCY_MIN_CP}
    if ref is not None:
        rd = read_ply(m.fen_before, m.played_uci, best, ref)
        if rd is not None:
            out.update({"fires": rd.fires, "material_gap": round(rd.material_gap, 1),
                        "mate_for": rd.mate_for, "mate_against": rd.mate_against,
                        "consistent": consistent(rd, m.score_before_cp, m.score_before_mate,
                                                 m.score_after_cp, m.score_after_mate)})
    return out


def _threat_reasons(game: Game, i: int) -> dict:
    m = game.plies[i]
    best = CO._pv(m)
    ref = CO._refutation(game.plies, game.final, i) or []
    rd = read_ply(m.fen_before, m.played_uci, best, ref)
    sc = (m.score_before_cp, m.score_before_mate, m.score_after_cp, m.score_after_mate)
    out = {"not_decided_before": _decided_reason(m)}
    if rd is not None:
        out.update({"fires": rd.fires, "material_gap": round(rd.material_gap, 1), "mate_against": rd.mate_against,
                    "consistent": consistent(rd, *sc), "decided": decided(*sc), "carrier": "played",
                    "proof": proof_reasons(rd.played)})
    return out


def compute_run(plies: Sequence, final_lines: Sequence[dict], *, run: int = 0, depth: int = 0,
                moments: Sequence[CO.Moment] = (), null_results: dict | None = None,
                window: int = SETUP_WINDOW, enabled_kinds: frozenset[str] | None = None,
                enabled_preconditions: frozenset[str] | None = None) -> Timeline:
    """The record of one complete run. *moments* are the run's stored coach moments (their parried threats carry
    the null-move line); *null_results* the stored null-search results ({"depth": d, "plies": {ply: {"pv": [...],
    "cp", "mate"}}}; a run analysed before TIMELINE-1 has none)."""
    kinds = ENABLED_KINDS if enabled_kinds is None else enabled_kinds
    game = Game(plies, final_lines, run, depth)
    n = len(game.plies)
    ideas: list[Idea] = []
    events: list[Event] = []
    by_key: dict[str, Idea] = {}
    first_index: dict[str, int] = {}
    setup_notes: list[dict] = []
    avail_at: dict[int, list[tuple[Idea, int]]] = {}      # side-to-move index -> ideas available there

    def add_event(ev: Event) -> None:
        if ev.kind not in kinds:
            return
        ev.certainty = certainty(ev.evidence)
        ev.run = run
        events.append(ev)

    def find_idea(side: bool, index: int, line: Sequence[str], fen: str, themes: Sequence[str],
                  full: Sequence[str] = ()) -> Idea | None:
        for back in (0, 1, 2):
            for idea, ei in avail_at.get(index - back, []):
                if idea.side != _side(side):
                    continue
                if back == 0 and idea.line[:1] == list(line[:1]):
                    return idea
                if back and _same_idea(game, idea, ei, line, fen, index, themes, full):
                    return idea
        return None

    def new_idea(side: bool, index: int, line: list[str], fen: str, themes: list[str], value: float,
                 mate: bool, source: dict, full: Sequence[str] = ()) -> Idea:
        fu = follow_up(fen, full, line) if full else []
        _, anat = atoms_for(chess.Board(fen), line + fu)
        fv, fm = forcing_value(fen, line + fu)
        value, mate = (0.0 if fm else fv), (fm or mate)
        key = f"{game.plies[index].ply if index < n else n}:{_side(side)}:{line[0]}"
        k2, j = key, 2
        while k2 in by_key:
            k2, j = f"{key}#{j}", j + 1
        idea = Idea(key=k2, side=_side(side), themes=themes, targets=anat["targets"],
                    executing=anat["executing"], value=value, mate=mate, line=line, fen=fen, source=source,
                    follow_up=fu)
        ideas.append(idea)
        by_key[k2] = idea
        first_index[k2] = index
        return idea

    def available(idea: Idea, index: int) -> None:
        avail_at.setdefault(index, []).append((idea, index))

    # threats found by a null-move search: PARRIED, UNADDRESSED (owner decision 1: stored results only)
    nulls: dict[int, tuple[list[str], dict, int, CO.Moment | None]] = {}   # index -> (line, score, depth, moment)
    ply_index = {m.ply: k for k, m in enumerate(game.plies)}
    if null_results:
        d = int(null_results.get("depth") or C.ANALYSIS_STANDARD_DEPTH)
        for p, r in (null_results.get("plies") or {}).items():
            k = ply_index.get(int(p))
            if k is not None and r and r.get("pv"):
                nulls[k] = (list(r["pv"]), {"cp": r.get("cp"), "mate": r.get("mate")}, d, None)
    for mo in moments:
        if mo.kind == "threat" and mo.outcome == "caught" and mo.via == "parried":
            k = ply_index.get(mo.ply)
            if k is not None and k not in nulls:
                nulls[k] = (list(mo.line), {}, C.ANALYSIS_STANDARD_DEPTH, mo)
    game.nulls = nulls                     # EXPLAIN-5 C: already_there reads each position's stored threat
    def null_threat(i: int) -> None:
        """A threat found by a null-move search at ply i (the defender to move): PARRIED or UNADDRESSED."""
        line_n, score_n, d, stored = nulls[i]
        m = game.plies[i]
        defender = game.mover(i)
        opp = not defender
        nf = CO.null_fen(m.fen_before)
        if nf is None:
            return
        nl = read_line(nf, line_n, opp, 0)
        if stored is not None:
            # a parried threat as the coach stored it: its decision is the coach's, made on the full null line, of
            # which only the trimmed part is kept (re-reading the trimmed part can settle differently: it may end on a
            # capture the defender can answer)
            trimmed, themes = list(stored.line), list(stored.themes)
            ok_n, here_n = idea_ok(game, i, nf, trimmed)
            if not ok_n:
                return
            value, mate = here_n["forcing_value"], here_n["mate"]
            p = stored
            reasons = {"source": "stored coach moment", "coach_version": CO.COACH_VERSION,
                       "trimmed_line": proof_reasons(nl), "moved_away": False,
                       "idea_here": {**here_n, "line": trimmed, "fen": nf}}
        else:
            if m.is_book or CO._already_decided(m) or not CO.proven(nl):
                return
            trimmed = CO.trimmed(nl)
            anat_n = trimmed + follow_up(nf, line_n, trimmed)
            ok_n, here_n = idea_ok(game, i, nf, anat_n)
            if not ok_n:
                return
            setup = (game.plies[i - 1].fen_before, game.plies[i - 1].played_uci) if i > 0 else (None, None)
            themes = CO.line_themes(nf, trimmed, *setup)
            value, mate = here_n["forcing_value"], here_n["mate"]
            p = CO.parried_threat_at(game.plies, game.final, i, line_n)
            reasons = {"source": "stored null result", "null_proof": proof_reasons(nl), "played_line_proven": False,
                       "moved_away": False, "not_decided": _decided_reason(m),
                       "idea_here": {**here_n, "line": anat_n, "fen": nf}}
        eng = _engine(game, i, line_n, "null", "null", score_n, depth=d)
        idea = find_idea(opp, i, trimmed, nf, themes, line_n)
        if idea is None:
            idea = new_idea(opp, i, trimmed, nf, themes, value, mate,
                            {"run": run, "ply": m.ply, "rank": "null", "source": "null"}, line_n)
        avail_threat = (idea, i)
        avail_at.setdefault(i, []).append(avail_threat)
        if p is not None:
            ref = CO._refutation(game.plies, game.final, i) or []
            add_event(Event(idea.key, "PARRIED", m.ply, _side(defender),
                            [eng, _game_ev(game, i), _engine(game, i + 1, ref, 1, "refutation",
                                                             _score(game.plies[i + 1]) if i + 1 < n else {}),
                             Evidence("INFERENCE", {"rule": "parried", "version": f"{TIMELINE_VERSION}/coach{CO.COACH_VERSION}",
                                                    "rests_on": [0, 1, 2], "reasons": reasons})]))
            return
        if stored is not None:
            return
        t = CO.allowed_threat_at(game.plies, game.final, i)
        if t is None:
            return
        ref_t = CO._refutation(game.plies, game.final, i) or []
        same = t.line[:1] == trimmed[:1] or _same_idea(game, idea, i, t.line, t.fen, i + 1, t.themes, ref_t)
        if not same:
            return
        ref = CO._refutation(game.plies, game.final, i) or []
        add_event(Event(idea.key, "UNADDRESSED", m.ply, _side(defender),
                        [eng, _game_ev(game, i), _engine(game, i + 1, ref, 1, "refutation",
                                                         _score(game.plies[i + 1]) if i + 1 < n else {}),
                         Evidence("INFERENCE", {"rule": "unaddressed", "version": TIMELINE_VERSION,
                                                "rests_on": [0, 1, 2],
                                                "reasons": {"null_proof": proof_reasons(nl),
                                                            "after_move": _threat_reasons(game, i),
                                                            "same_idea": True, "idea_here": reasons["idea_here"]}})]))


    follow: dict[bool, tuple[int, list[str]] | None] = {chess.WHITE: None, chess.BLACK: None}
    # per ply: the null-move threat (before the move), the chance (the side to move's proven best line), and the
    # threat the move let in (ply N+1's proven line), both sides
    for i in range(n):
        if i in nulls:
            null_threat(i)
        m = game.plies[i]
        mover = game.mover(i)
        c = CO.chance_at(game.plies, game.final, i)
        if c is not None and follow[mover] is not None and CO._continues(game.plies, follow[mover], i):
            c = None
        if c is not None:
            if c.outcome == "caught" and c.via != "other":
                follow[mover] = (i, c.line)
            anat_c = list(c.line) + follow_up(c.fen, CO._pv(m), c.line)
            ok_c, here_c = idea_ok(game, i, c.fen, anat_c)
            here_c.update({"line": anat_c, "fen": c.fen})
            if not ok_c:
                c = None
        if c is not None:
            lr = read_line(m.fen_before, CO._pv(m), mover, 0)
            idea = find_idea(mover, i, c.line, c.fen, c.themes, CO._pv(m))
            if idea is None:
                idea = new_idea(mover, i, list(c.line), c.fen, list(c.themes), c.gain, c.mate,
                                {"run": run, "ply": m.ply, "rank": 1, "source": "best"}, CO._pv(m))
            eng = _engine(game, i, CO._pv(m), 1, "best", _score(m))
            inf = Evidence("INFERENCE", {"rule": "chance", "version": f"{TIMELINE_VERSION}/coach{CO.COACH_VERSION}",
                                         "rests_on": [0], "reasons": {**_chance_reasons(game, i, lr),
                                                                      "idea_here": here_c}})
            known = [e for e in events if e.idea == idea.key and e.kind == "AVAILABLE" and e.ply == m.ply]
            if known:
                known[0].evidence += [eng, Evidence("INFERENCE", {**inf.data,
                                                                  "rests_on": [len(known[0].evidence)]})]
                known[0].certainty = certainty(known[0].evidence)
            else:
                add_event(Event(idea.key, "AVAILABLE", m.ply, _side(mover), [eng, inf]))
            available(idea, i)
            g = _game_ev(game, i, max(1, _played_out(game, i, c.line)))
            if c.outcome == "caught" and c.via != "other":
                add_event(Event(idea.key, "EXPLOITED", m.ply, _side(mover),
                                [eng, g, Evidence("INFERENCE", {"rule": "exploited", "version": TIMELINE_VERSION,
                                                                "rests_on": [0, 1],
                                                                "reasons": {"played_key_move": True,
                                                                            "played_out": _played_out(game, i, c.line),
                                                                            "line_length": len(c.line)}})]))
            elif c.outcome == "caught":
                add_event(Event(idea.key, "LAPSED", m.ply, _side(mover),
                                [eng, _game_ev(game, i), Evidence("INFERENCE", {
                                    "rule": "lapsed_nearly_as_good", "version": TIMELINE_VERSION, "rests_on": [0, 1],
                                    "reasons": _missed_reasons(game, i, CO._pv(m))})]))
            else:
                ref = CO._refutation(game.plies, game.final, i) or []
                add_event(Event(idea.key, "MISSED", m.ply, _side(mover),
                                [eng, _game_ev(game, i),
                                 _engine(game, i + 1, ref, 1, "refutation",
                                         _score(game.plies[i + 1]) if i + 1 < n else {}),
                                 Evidence("INFERENCE", {"rule": "missed_gate_p", "version": TIMELINE_VERSION,
                                                        "rests_on": [0, 1, 2],
                                                        "reasons": _missed_reasons(game, i, CO._pv(m))})]))
        t = CO.allowed_threat_at(game.plies, game.final, i)
        here_t: dict = {}
        if t is not None:
            ref_t0 = CO._refutation(game.plies, game.final, i) or []
            anat_t = list(t.line) + follow_up(t.fen, ref_t0, t.line)
            ok_t, here_t = idea_ok(game, i + 1, t.fen, anat_t)
            here_t.update({"line": anat_t, "fen": t.fen})
            if not ok_t:
                t = None
        if t is not None:
            opp = not mover
            j = i + 1
            ref = CO._refutation(game.plies, game.final, i) or []
            idea = find_idea(opp, j, t.line, t.fen, t.themes, ref)
            if idea is None:
                idea = new_idea(opp, j, list(t.line), t.fen, list(t.themes), t.gain, t.mate,
                                {"run": run, "ply": game.plies[j].ply if j < n else n, "rank": 1,
                                 "source": "refutation"}, ref)
            eng = _engine(game, j, ref, 1, "refutation", _score(game.plies[j]) if j < n else {})
            inf = Evidence("INFERENCE", {"rule": "allowed_threat", "version": f"{TIMELINE_VERSION}/coach{CO.COACH_VERSION}",
                                         "allowed_at": m.ply, "reasons": {**_threat_reasons(game, i),
                                                                          "idea_here": here_t}})
            av = [e for e in events if e.idea == idea.key and e.kind == "AVAILABLE"
                  and e.ply == (game.plies[j].ply if j < n else n)]
            if av:
                inf.data["rests_on"] = [len(av[0].evidence), len(av[0].evidence) + 1]
                av[0].evidence += [_game_ev(game, i), eng, inf]
                av[0].certainty = certainty(av[0].evidence)
            else:
                inf.data["rests_on"] = [0, 1]
                add_event(Event(idea.key, "AVAILABLE", game.plies[j].ply if j < n else n, _side(opp),
                                [_game_ev(game, i), eng, inf]))
                available(idea, j)
                # its outcome at ply j when no chance there decides it (TIMELINE.md "Lifecycle")
                if j < n and CO.chance_at(game.plies, game.final, j) is None:
                    mj = game.plies[j]
                    if mj.played_uci == t.line[0]:
                        add_event(Event(idea.key, "EXPLOITED", mj.ply, _side(opp),
                                        [eng, _game_ev(game, j, max(1, _played_out(game, j, t.line))),
                                         Evidence("INFERENCE", {"rule": "exploited", "version": TIMELINE_VERSION,
                                                                "rests_on": [0, 1], "reasons": {
                                                                    "played_key_move": True,
                                                                    "played_out": _played_out(game, j, t.line),
                                                                    "line_length": len(t.line)}})]))
                    elif _takes_target(mj, idea):
                        pass    # another move took one of the idea's targets: neither executed nor lapsed (no event)
                    else:
                        mr = _missed_reasons(game, j, ref)
                        missed = bool(mr.get("fires")) and bool(mr.get("consistent"))
                        add_event(Event(idea.key, "MISSED" if missed else "LAPSED", mj.ply, _side(opp),
                                        [eng, _game_ev(game, j),
                                         Evidence("INFERENCE", {"rule": "missed_gate_p" if missed else "lapsed",
                                                                "version": TIMELINE_VERSION, "rests_on": [0, 1],
                                                                "reasons": mr})]))

    # 3. SET_UP: for each idea, from its first availability (or the threat's ply) back over the window, with the
    # owner's four fixes (EXPLAIN-2 B: credit_setups)
    for idea in ideas:
        a = first_index[idea.key]
        start = chess.Board(idea.fen)
        side = chess.WHITE if idea.side == "white" else chess.BLACK
        moves, trace = credit_setups(game, idea, a, side, window, enabled_preconditions)
        if trace["start"] is not None:
            idea.source["start"] = {k: trace["start"][k] for k in ("ply", "move", "kind", "line")}
            sp = next((x for x in range(len(game.plies)) if game.plies[x].ply == trace["start"]["ply"]), None)
            if sp is not None:
                idea.source["start"]["fen"] = game.plies[sp].fen_before
        if trace.get("tactic") is not None:
            idea.source["tactic"] = trace["tactic"]
        setup_notes.append({"idea": idea.key, **trace})
        engine_note = _engine_contained(game, a, idea.line, side, window)
        for r, mv in enumerate(moves):
            k = mv["index"]
            fen_b = game.board(k).fen()
            fen_a = (start.fen() if k + 1 == a else game.board(k + 1).fen())
            n_game = 1 + len(mv.get("forced") or [])
            ev = [Evidence("BOARD", {"fen": fen_b, "squares": mv["squares"], "fact": "before: " + "; ".join(
                      "not " + f for _, f in mv["atoms"])}),
                  Evidence("BOARD", {"fen": fen_a, "squares": mv["squares"], "fact": "after: " + "; ".join(
                      f for _, f in mv["atoms"])}),
                  _game_ev(game, k, n_game),
                  Evidence("ENGINE", {"run": run, "ply": idea.source["ply"], "depth": game.depth,
                                      "rank": idea.source["rank"], "score": {}, "line": idea.line,
                                      "source": idea.source["source"]}),
                  Evidence("INFERENCE", {"rule": "setup_preconditions", "version": TIMELINE_VERSION,
                                         "rests_on": [0, 1, 2, 3], "window": window,
                                         "distance": a - k,
                                         "reasons": {"turned_true": list(mv["rules"]),
                                                     "forced_reply": [{x: c[x] for x in ("ply", "move", "why")}
                                                                      for c in (mv.get("forced") or [])],
                                                     "tactic_start": idea.source.get("start"),
                                                     "already_there_checked": True}})]
            if engine_note is not None and trace["start"] is None:
                ev.append(engine_note)
            add_event(Event(idea.key, "SET_UP", mv["ply"], _side(game.mover(k)), ev, actor=mv["actor"],
                            completes=(r == 0 and mv.get("completes_ok", True)),
                            preconditions=[{"type": t_, "rule": r_, "fact": f}
                                           for (t_, f), r_ in zip(mv["atoms"], mv["rules"])]))
        if not moves and engine_note is not None and trace["start"] is None:
            # never a SET_UP from the engine line alone: a note on the idea's first event
            for e in events:
                if e.idea == idea.key:
                    e.evidence.append(engine_note)
                    break
    events.sort(key=lambda e: (e.ply, KINDS.index(e.kind), e.idea))
    return Timeline(run, ideas, events, setup_notes)


# ── EXPLAIN-3 C: only real tactics are set up or allowed, and the tactic is named (TIMELINE.md "EXPLAIN-3 C") ────────

#: Owner, 2026-12-01 ("i like a"): only a fork, a pin, a skewer, a discovered attack or a mate counts as set up or
#: allowed; a piece simply left hanging (the gain a plain capture) is the opponent's blunder: the record keeps the idea, no
#: SET_UP names it.
REAL_TACTICS_ONLY = True
_TV = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 100}
_SLIDERS = (chess.BISHOP, chess.ROOK, chess.QUEEN)


def _attacker_captures(start: chess.Board, line: Sequence[str]) -> list[tuple[int, int, int]]:
    """(index in the line, from square, to square) of every capture the side to move on *start* makes in the line."""
    b = start.copy(stack=False)
    side = b.turn
    out = []
    for i, u in enumerate(line):
        mv = chess.Move.from_uci(u)
        if mv not in b.legal_moves:
            break
        if b.turn == side and b.is_capture(mv):
            out.append((i, mv.from_square, mv.to_square))
        b.push(mv)
    return out


def _follow(start: chess.Board, line: Sequence[str], sq: int, upto: int) -> int | None:
    """Where the piece on *sq* (after line[0]) stands before line[upto], following its own moves; None once captured."""
    b = start.copy(stack=False)
    cur: int | None = sq
    for i, u in enumerate(line[:upto]):
        mv = chess.Move.from_uci(u)
        if mv not in b.legal_moves:
            return cur
        if i > 0 and cur is not None:
            if mv.from_square == cur:
                cur = mv.to_square
            elif mv.to_square == cur:
                cur = None
        b.push(mv)
    return cur


def _rays(b: chess.Board, sq: int) -> list[tuple[int, int | None]]:
    """For the slider on *sq*: along each of its lines, the first piece it meets and the piece behind it (or None)."""
    pc = b.piece_at(sq)
    dirs = []
    if pc.piece_type in (chess.ROOK, chess.QUEEN):
        dirs += [(0, 1), (0, -1), (1, 0), (-1, 0)]
    if pc.piece_type in (chess.BISHOP, chess.QUEEN):
        dirs += [(1, 1), (1, -1), (-1, 1), (-1, -1)]
    out = []
    for df, dr in dirs:
        f, r = chess.square_file(sq), chess.square_rank(sq)
        hit: list[int] = []
        while len(hit) < 2:
            f, r = f + df, r + dr
            if not (0 <= f < 8 and 0 <= r < 8):
                break
            s = chess.square(f, r)
            if b.piece_at(s) is not None:
                hit.append(s)
        if hit:
            out.append((hit[0], hit[1] if len(hit) > 1 else None))
    return out


def tactic_of(fen: str, line: Sequence[str], mate: bool, static: bool = False) -> dict | None:
    """The tactic the idea's line plays, as its key move (line[0]) shows it on the board *fen* (the attacker to move), or
    None: {kind, key (SAN), square (the key move's), targets}. Kinds, the first that holds: "mate" (the idea mates);
    "skewer" (the key move puts a slider on a line through a king or a more valuable piece to a piece behind it, which the
    line then takes with that slider); "fork" (the piece that moves then attacks two or more of the other side's units, each
    the king, worth more than it, or undefended, and the line takes one of them); "discovered check" / "discovered attack"
    (the key move opens a line of another piece of the attacker's onto the king, or onto a piece of 3 or more that the line
    takes); "pin" (after the key move a piece of the other side's stands pinned, to its king or to a more valuable piece,
    and the line takes it). A plain capture of a piece left hanging is none of these. With *static*, the line after the
    key move is not read (a one-move line: what the key move threatens on the board, for "already there")."""
    start = chess.Board(fen)
    if not line:
        return None
    k = chess.Move.from_uci(line[0])
    if k not in start.legal_moves:
        return None
    attacker = start.turn
    victim = not attacker
    key_san = start.san(k)
    after = start.copy(stack=False)
    after.push(k)
    caps = _attacker_captures(start, line)
    later = [(i, f, t) for i, f, t in caps if i > 0]
    def res(kind: str, targets) -> dict | None:
        # EXPLAIN-3 C round 1/2 (owner: "a piece simply left hanging is the opponent's blunder"): a piece the tactic hits that
        # the attacker can already win by a plain capture on this board (static exchange) makes it no tactic
        if kind != "mate" and not static:
            from zugzwang.core.explain import see as _see
            for t in targets:
                p = start.piece_at(t)
                if p is None or p.piece_type == chess.KING:
                    continue
                if any(m.to_square == t and _see(start, m) >= C.PV_MATERIAL_THETA - 0.05
                       for m in start.generate_legal_captures()):
                    return None
        return {"kind": kind, "key": key_san, "square": chess.square_name(k.to_square),
                "targets": [chess.square_name(s) for s in targets]}
    if mate:
        return res("mate", [])
    mover = after.piece_at(k.to_square)
    if mover is None:
        return None
    from zugzwang.core.explain import see
    # EXPLAIN-3 C round 1 (markers: "a plain capture of a hanging piece, not a fork"): a key move that wins a piece by its
    # own capture (static exchange) is the plain capture, whatever it also attacks; and a key move whose piece the other
    # side can take back evenly (or better) makes no tactic: the attack is answered by taking it
    if not static and start.is_capture(k) and see(start, k) >= C.PV_MATERIAL_THETA - 0.05:
        return None
    if not after.is_checkmate() and any(see(after, r) >= 0 for r in after.legal_moves
                                        if r.to_square == k.to_square and after.is_capture(r)):
        return None

    def taken_by_mover(t: int) -> bool:
        return static or any(to == t and _follow(start, line, k.to_square, i) == f for i, f, to in later)

    def taken(t: int) -> bool:
        return static or any(to == t for _i, _f, to in later)
    # skewer: the moved slider, through a king or a more valuable piece, to one behind it that it then takes
    if mover.piece_type in _SLIDERS:
        for u1, u2 in _rays(after, k.to_square):
            p1, p2 = after.piece_at(u1), (after.piece_at(u2) if u2 is not None else None)
            if p1.color != victim or p2 is None or p2.color != victim or p2.piece_type == chess.PAWN:
                continue
            if (p1.piece_type == chess.KING or _TV[p1.piece_type] > _TV[p2.piece_type]) and taken_by_mover(u2):
                return res("skewer", [u1, u2])
    # fork: two or more units attacked by the piece that moved, the line taking one of them
    units = []
    for t in after.attacks(k.to_square):
        p = after.piece_at(t)
        if p is None or p.color != victim:
            continue
        # round 2 (U028): a pawn is no unit of a fork
        if p.piece_type == chess.PAWN:
            continue
        if p.piece_type == chess.KING or _TV[p.piece_type] > _TV[mover.piece_type] or not after.attackers(victim, t):
            units.append(t)
    if len(units) >= 2 and any(taken(t) for t in units if after.piece_at(t).piece_type != chess.KING):
        return res("fork", units)
    # discovered: another slider of the attacker's now sees through the key move's from-square
    for s in after.pieces(chess.BISHOP, attacker) | after.pieces(chess.ROOK, attacker) | after.pieces(chess.QUEEN, attacker):
        if s == k.to_square:
            continue
        for t in after.attacks(s):
            p = after.piece_at(t)
            if p is None or p.color != victim or k.from_square not in chess.SquareSet.between(s, t):
                continue
            if p.piece_type == chess.KING:
                if later or static:
                    return res("discovered check", [t])
            elif _TV[p.piece_type] >= 3 and taken(t):
                return res("discovered attack", [t])
    # pin: a piece of the other side's pinned (to the king, or to a more valuable piece) that the line takes
    for s in after.pieces(chess.BISHOP, attacker) | after.pieces(chess.ROOK, attacker) | after.pieces(chess.QUEEN, attacker):
        for u1, u2 in _rays(after, s):
            p1, p2 = after.piece_at(u1), (after.piece_at(u2) if u2 is not None else None)
            if p1.color != victim or p2 is None or p2.color != victim or p1.piece_type in (chess.KING, chess.PAWN):
                continue
            # the key move uses the pin: it is the pinning move, or its piece attacks the pinned one (EXPLAIN-2's F001: a
            # king's capture is no pin)
            if mover.piece_type == chess.KING or not (s == k.to_square or u1 in after.attacks(k.to_square)):
                continue
            # round 1 (T002): a pinned piece with no defender is simply hanging, not lost to the pin
            if not after.attackers(victim, u1):
                continue
            if (p2.piece_type == chess.KING or _TV[p2.piece_type] > _TV[p1.piece_type]) and taken(u1):
                return res("pin", [u1, u2])
    return None


# ── EXPLAIN-4 B: the gain a set-up sentence names holds against every reply (TIMELINE.md "EXPLAIN-4 B") ──────────────

#: Owner, 2026-12-01 (his R7 of review/reads/EXPLAIN-3-setup.md, 42.Kc7: "can't white save the rook with Kb6 following
#: Rf7+?", checked and right): the gain an "allowed by" sentence names ("which wins the rook") was read from the engine's one
#: line (43.Kc6), and 43.Kb6 or Kb8 keeps a7 guarded (a rook trade). The gain must hold ON THE BOARD against every reply, as
#: explain_ideas' good_wins checks it (_against_every_reply); where it does not, no SET_UP names the tactic, unless a smaller
#: piece the tactic hits still falls against every reply (the sentence then names that piece: tactic["wins"]).
GAIN_EVERY_REPLY = True


def named_gain(fen: str, line: Sequence[str]) -> tuple[int | None, chess.Piece | None]:
    """The capture a set-up sentence names (explain_setup._gain_words' rule, kept in one place): the first piece of a knight
    or more (never one promoted in the line) the attacker takes after the tactic's first move, else that move's own capture
    of one; (its index in the line, the piece), or (None, None)."""
    b = chess.Board(fen)
    attacker = b.turn
    first = later = None
    promoted: set[int] = set()
    for i, u in enumerate(line):
        mv = chess.Move.from_uci(u)
        if mv not in b.legal_moves:
            break
        if b.turn == attacker and b.is_capture(mv) and not b.is_en_passant(mv) and mv.to_square not in promoted:
            pc = b.piece_at(mv.to_square)
            if pc is not None and _TV[pc.piece_type] >= 3:
                if i == 0:
                    first = (0, pc)
                elif later is None:
                    later = (i, pc)
        promoted.discard(mv.from_square)
        if mv.promotion:
            promoted.add(mv.to_square)
        b.push(mv)
        if later is not None:
            break
    got = later or first
    return got if got is not None else (None, None)


def gain_holds(fen: str, line: Sequence[str], mate: bool, value: float, targets: Sequence[str] = ()) -> dict:
    """Does the gain the sentence would name hold on the board against every reply? *fen* the tactic's first board (the
    attacker to move), *line* its line. A mate is left to the stored line (no static count follows a mate; the engine's mate
    score covers every defence). For material, the board where the victim makes its last choice before the named capture
    (the move before it in the line; the board after the first move when the first move is the capture) is read with
    explain_ideas' counts, reply by reply: against every reply that is not a check, the attacker takes THAT piece next move
    and comes out ahead by at least min(PV_MATERIAL_THETA, its value less a pawn) (good_traps' bar: the Petrov's 5.Nc6+ wins
    the queen for a knight), or takes something else worth at least its value less a pawn (a fork's victim choosing which
    piece to give); his R7's skewer trades a rook for a rook (0) and fails both. Every earlier choice
    of the victim's in the line must have been the only legal move, as a static count cannot follow a free choice (a reply
    to check with other replies is one). Returns {ok, why, named, at, need, worst, wins}: *wins* the piece the sentence may name (the named
    piece, or a smaller target of the tactic that still falls the same way), None when ok is False."""
    from zugzwang.core.explain import see
    from zugzwang.core.explain_ideas import _against_every_reply, _best_net
    if mate:
        return {"ok": True, "why": "mate (left to the stored line)", "wins": None}
    b = chess.Board(fen)
    attacker = b.turn
    at, pc = named_gain(fen, line)
    out: dict = {"ok": False, "named": _NAMES[pc.piece_type] if pc is not None else None, "at": at, "need": None,
                 "worst": None, "wins": None, "why": ""}
    check_at = 1 if at is None or at == 0 else at - 1          # the board before the victim's last choice
    for i, u in enumerate(line[:check_at]):
        mv = chess.Move.from_uci(u)
        if mv not in b.legal_moves:
            out["why"] = "the line is not legal on the board"
            return out
        # checker B (round 1): a reply to an earlier check with other replies is a free choice too (as PASS_KINDS rules for
        # the credit); only the only legal move is forced
        if b.turn != attacker and i >= 1 and b.legal_moves.count() != 1:
            out["why"] = f"the victim's move {b.san(mv)} was a free choice before the gain (not forced)"
            return out
        b.push(mv)
    if b.turn == attacker:
        out["why"] = "the named capture does not follow a choice of the victim's"
        return out
    if at is None or at == 0:
        # no piece taken after the first move: the material the line wins (or the first move's own capture) must stand
        # against every reply, whatever is taken next
        need = (max(C.PV_MATERIAL_THETA, value) if at is None else 0.0) - 0.05
        worst, why = _against_every_reply(b)
        out.update(need=round(need, 2), worst=None if worst is None else round(worst, 2))
        if worst is None or worst < need:
            out["why"] = why or "a reply wins the material back"
            return out
        out.update(ok=True, wins=out["named"])
        return out

    def falls(sq: int, p: chess.Piece) -> tuple[bool, float | None, float]:
        """Against every reply that is not a check: the piece on *sq* (followed if it moves) is taken next move netting at
        least min(PV_MATERIAL_THETA, its value less a pawn), or the attacker's best capture nets at least its value less a
        pawn (a fork whose victim keeps this piece and gives another as big: his R11, R18). (ok, the least net, the bar)."""
        need_t = min(C.PV_MATERIAL_THETA, _TV[p.piece_type] - 1) - 0.05
        need_a = _TV[p.piece_type] - 1 - 0.05
        least: float | None = None
        for r in b.legal_moves:
            if b.gives_check(r):
                continue                        # left to the stored line, as _against_every_reply does
            took = max(0.0, see(b, r)) if b.is_capture(r) else 0.0
            b2 = b.copy(stack=False)
            b2.push(r)
            if b2.is_game_over():
                return False, None, need_t
            tgt = r.to_square if r.from_square == sq else sq
            t_net = _best_net(b2, tgt) - took
            a_net = _best_net(b2) - took
            if t_net < need_t and a_net < need_a:
                return False, max(t_net, a_net), need_t
            got = t_net if t_net >= need_t else a_net
            least = got if least is None else min(least, got)
        return least is not None, least, need_t

    cap = chess.Move.from_uci(line[at])
    prev = chess.Move.from_uci(line[at - 1])
    sq = prev.from_square if prev.to_square == cap.to_square else cap.to_square   # where it stands before the last choice
    ok, worst, need = falls(sq, pc)
    out.update(need=round(need, 2), worst=None if worst is None else round(worst, 2))
    if ok:
        out.update(ok=True, wins=out["named"])
        return out
    # what still holds: a smaller piece the tactic hits (one of its targets on its first board, standing there still) that
    # falls the same way against every reply
    for s in sorted(targets, key=lambda s: -_TV.get(getattr(b.piece_at(chess.parse_square(s)), "piece_type", 1), 0)):
        p = b.piece_at(chess.parse_square(s))
        if p is None or p.color == attacker or p.piece_type == chess.KING or _TV[p.piece_type] < 3 \
                or _TV[p.piece_type] >= _TV[pc.piece_type]:
            continue
        if falls(chess.parse_square(s), p)[0]:
            out.update(ok=True, wins=_NAMES[p.piece_type],
                       why=f"the {out['named']} does not fall against every reply; the {_NAMES[p.piece_type]} does")
            return out
    out["why"] = (f"a reply saves the {out['named']}: after it the attacker nets only "
                  f"{0 if worst is None else worst:g} next move")
    return out

def _real_targets(moves: list[dict], mate: bool) -> list[dict]:
    """EXPLAIN-3 C round 1 (T003, T054: "the tactic does not need a pawn on b3 / on c6"): a pawn put where the line takes it
    is no target a tactic is set up against; nor, for a mate, any piece but the king. Such atoms are dropped, and a move
    left with none is not credited."""
    out = []
    for mv in moves:
        keep = [(at, r) for at, r in zip(mv["atoms"], mv["rules"])
                if not (r == "P3.target" and ("pawn" in at[1] or (mate and "king" not in at[1])))]
        if keep:
            out.append({**mv, "atoms": [a for a, _ in keep], "rules": [r for _, r in keep]})
    return out


def _leaves_material(game: "Game", k: int) -> bool:
    """After ply k's move the other side has a capture winning material by static exchange."""
    from zugzwang.core.explain import see
    b = game.board(k).copy(stack=False)
    b.push(game.move(k))
    return any(see(b, m) >= 1 for m in b.generate_legal_captures())


def same_tactic_before(game: "Game", k: int, line: Sequence[str], side: bool, mate: bool, tac: dict) -> str | None:
    """EXPLAIN-3 C (EXPLAIN-2's marks: "the gain was already there", "with the king on e8, Bxc6+ by discovery already won
    the queen"): on the board before ply k (the side to move there, a null move when it was the other side's turn), the
    same piece already had a move making the same kind of tactic against the same target (read statically: what the move
    threatens on the board). A mate is left to already_there's replay of the line (a mate is no static shape)."""
    if mate or not tac.get("targets"):
        return None
    fen = _side_board(game.board(k), side)
    if fen is None:
        return None
    b = chess.Board(fen)
    key = chess.Move.from_uci(line[0])
    targets = set(tac["targets"])
    for m in b.legal_moves:
        if m.from_square != key.from_square:
            continue
        t0 = tactic_of(fen, [m.uci()], False, static=True)
        if t0 is not None and t0["kind"] == tac["kind"] and targets & set(t0["targets"]):
            return f"the same {tac['kind']} ({t0['key']}) was already there before the move"
    return None


def allowed_not_ok(game: "Game", k: int, mv: dict, anchor: int) -> str | None:
    """Why an "allowed by" credit is not kept (EXPLAIN-3 C), or None: only the move that completed it (the victim's move just
    before the tactic became available, or the move that forced it), only a change to the victim's own pieces the tactic
    needs (ALLOWED_RULES: a target put there, a guard taken or moved away)."""
    last = k + len(mv.get("forced") or [])
    if last < anchor - 1:
        return "allowed by: not the move that completed it"
    if not set(mv["rules"]) <= ALLOWED_RULES:
        return "allowed by: the change is not a target or a guard of the side's own"
    return None


def tactic_for_idea(idea: "Idea") -> dict | None:
    """tactic_of on the line the record credits: the tactic's own start when it began earlier (fix 1d), else the idea's."""
    start = (idea.source or {}).get("start") or {}
    if start.get("kind") == "line" and start.get("line") and start.get("fen"):
        return tactic_of(start["fen"], start["line"], idea.mate)
    return tactic_of(idea.fen, list(idea.anatomy), idea.mate)


# ── EXPLAIN-2 B: the credit to the right move (TIMELINE.md "The set-up fixes") ─────────────────────────────

FORCED_RECAPTURE, FORCED_CHECK, FORCED_ONLY = "recapture", "reply to check", "only move"
FORCED_ONLY_LEGAL = "the only legal move"
#: EXPLAIN-3 C (EXPLAIN-2's marks, round 1: "not forced: Kd7 or Qd8 avoid it", "25.f3 and 25.Kh3 both avoid mate"): the credit
#: passes back only through moves that had no choice: a recapture, or the only legal move. A reply to a check with other
#: replies, or the engine's only move, still gets no credit of its own, and the credit is not passed.
PASS_KINDS = frozenset({FORCED_ONLY_LEGAL})
#   round 1 on the fresh sample (setup_marks_round1.tsv, S3 12/30): a recapture was "not forced" where another capture, or
#   declining, was legal and playable (T031, T035, T053, T075, T083, T084, T085): only the only legal move passes it now


def _side_board(board: chess.Board, side: bool) -> str | None:
    """The board's FEN with *side* to move (a null move when it is the other side's turn), or None when that is not a
    legal position (the side not to move in check)."""
    if board.turn == side:
        return board.fen()
    return CO.null_fen(board.fen())


def _checks(fen: str, line: Sequence[str]) -> list[bool]:
    """Which moves of the line give check, replayed from *fen* (as far as it is legal)."""
    b = chess.Board(fen)
    out = []
    for u in line:
        mv = chess.Move.from_uci(u)
        if mv not in b.legal_moves:
            break
        out.append(b.gives_check(mv))
        b.push(mv)
    return out


def line_works(board: chess.Board, line: Sequence[str], side: bool, value: float, mate: bool,
               checks: Sequence[bool] | None = None) -> bool:
    """The idea's line, replayed on *board* with *side* to move, is legal move for move, works the same way (each move
    gives check exactly where it did in the idea: *checks*, from the line on its own board) and wins the same: it mates
    when the idea mates, else it mates or holds a gain of at least *value* (and θ). A board fact read from the line, as
    the preconditions are: the defender's other moves are not checked."""
    fen = _side_board(board, side)
    if fen is None or not line:
        return False
    lr = read_line(fen, list(line), side, 0)
    if lr.stopped_at is not None or not lr.steps:
        return False
    if checks is not None and _checks(fen, line) != list(checks):
        return False
    mated = bool(lr.mate and lr.mated is not None and lr.mated != lr.attacker)
    if mate:
        return mated
    return mated or _attacker_gain(lr) >= max(C.PV_MATERIAL_THETA, value - 0.05)


def best_gain(game: Game, k: int, side: bool) -> tuple[float, bool] | None:
    """The side's own stored best line at ply k (that side to move), when it is a proven forcing gain (coach.proven): its
    forcing value and whether it mates (the record's own measure, forcing_value over the trimmed line and follow-up)."""
    if k < 0 or k >= len(game.plies) or game.mover(k) != side:
        return None
    m = game.plies[k]
    pv = CO._pv(m)
    if not pv:
        return None
    lr = read_line(m.fen_before, pv, side, 0)
    if not CO.proven(lr):
        return None
    tr = CO.trimmed(lr)
    return forcing_value(m.fen_before, tr + follow_up(m.fen_before, pv, tr))


def already_there(game: Game, k: int, line: Sequence[str], side: bool, value: float, mate: bool,
                  checks: Sequence[bool] | None = None) -> str | None:
    """Why the same gain (or more) was already available to *side* in the position before ply k, or None: its own stored
    best line there is a proven gain as large (or a mate), or the idea's own line already works on that board."""
    g = best_gain(game, k, side)
    if g is not None and game.plies[k].played_uci != (CO._pv(game.plies[k]) or [None])[0]:
        v, mt = g
        if mt or (not mate and v >= value - 0.05):
            return "its own stored best line there already won as much"
    if line_works(game.board(k), line, side, value, mate, checks):
        return "the idea's line already worked on the board before the move"
    if not mate:
        fen = _side_board(game.board(k), side)
        if fen is not None:
            from zugzwang.core.explain import see
            bb = chess.Board(fen)
            g = max([0.0] + [see(bb, m) for m in bb.generate_legal_captures()])
            if g >= min(value, C.PV_MATERIAL_THETA) - 0.05:
                return f"a capture winning {g} (static exchange) was already there for that side before the move"
    if ALREADY_THERE_E5:
        return already_there_e5(game, k, side, value, mate)
    return None


#: EXPLAIN-5 C (APPROVED 2026-12-01; EXPLAIN-4's A027): "allowed by" is silent when the tactic already worked in the position
#: before the move and the move did not stop it (a move cannot allow what was already there; checker C round 1: a move that
#: stopped one mate and walked into another did allow the new one). Undo: False.
ALREADY_THERE_E5 = True
#: The longest mate by checks looked for on the board (in the side's moves): A027's 44.Rb8+ Bc8 45.Rxc8+ Kd7 46.Qd8# is 3.
CHECK_MATE_MOVES = 3


def mate_by_checks(board: chess.Board, moves: int, first: str | None = None) -> list[str] | None:
    """A forced mate in at most *moves* moves of the side to move on *board*, every one of its moves a check, against every
    legal reply (a proof on the board, no evaluation): the line (its moves, the first reply each time), or None. With
    *first*, only a mate whose first move is that move (UCI)."""
    if moves <= 0:
        return None
    for m in list(board.legal_moves):
        if (first is not None and m.uci() != first) or not board.gives_check(m):
            continue
        board.push(m)
        try:
            if board.is_checkmate():
                return [m.uci()]
            if moves == 1 or board.is_game_over():
                continue
            reply_first: list[str] | None = None
            ok = True
            for r in list(board.legal_moves):
                board.push(r)
                try:
                    sub = mate_by_checks(board, moves - 1)
                finally:
                    board.pop()
                if sub is None:
                    ok = False
                    break
                if reply_first is None:
                    reply_first = [r.uci()] + sub
            if ok and reply_first is not None:
                return [m.uci()] + reply_first
        finally:
            board.pop()
    return None


def _same_mate_after(game: Game, k: int, first: str) -> str | None:
    """After ply k's move, the side to move still mates by force with *first* as its first move: the stored analysis of that
    position (ply k+1) says so (its best line starts with *first*, its score a mate for the side to move), or a mate by checks
    with that first move is on the board. The proof's description, or None."""
    nxt = game.plies[k + 1] if k + 1 < len(game.plies) else None
    if nxt is not None:
        pv = CO._pv(nxt) or []
        sm = getattr(nxt, "score_before_mate", None)
        if pv and pv[0] == first and sm is not None and sm > 0:
            return f"the stored line after it still mates with {first} (mate in {sm})"
    still = mate_by_checks(game.board(k + 1).copy(stack=False), CHECK_MATE_MOVES, first=first)
    if still is not None:
        return f"a mate by checks after it ({' '.join(still)})"
    return None


def already_there_e5(game: Game, k: int, side: bool, value: float, mate: bool) -> str | None:
    """EXPLAIN-5 C: why the tactic already worked for *side* in the position before ply k and the move did not stop it, or
    None. Read, in order: (1) the stored score of that position: the side already mates by force (the mover's stored score
    is a mate for the side: no move stops it); (2) the stored null-move threat there (the other side to move; coach.proven on
    its line): a mate, or a gain as large as the idea's, whose line still works after the move: replayed on the board after
    it (_same_mate_after: the side still mates by force with the threat's first move), or a gain still proven as large
    replayed on the board after it; (3) on the board, the side to move there (a null move when it is the other's turn): a
    mate by checks in at most CHECK_MATE_MOVES moves against every reply, still forced after the move with the same first
    move (_same_mate_after)."""
    if k < 0 or k >= len(game.plies):
        return None
    m = game.plies[k]
    sm = getattr(m, "score_before_mate", None)
    if sm is not None and sm != 0 and ((sm > 0) == (game.mover(k) == side)):
        return "the stored score of the position before the move: that side already mated by force"
    if game.mover(k) == side or k + 1 >= len(game.boards):
        return None
    after = game.board(k + 1)                       # the side to move after the move
    nl = game.nulls.get(k) if game.nulls else None
    if nl is not None:
        line_n = list(nl[0])
        nf = CO.null_fen(m.fen_before)
        if nf is not None and line_n:
            lr = read_line(nf, line_n, side, 0)
            if CO.proven(lr):
                mated = bool(lr.mate and lr.mated is not None and lr.mated != lr.attacker)
                if mated:
                    still = _same_mate_after(game, k, line_n[0])
                    if still is not None:
                        return (f"the stored threat of the position before the move, a mate ({' '.join(line_n[:7])}), and "
                                f"still after it: {still}")
                elif not mate:
                    tr = CO.trimmed(lr)
                    v, mt = forcing_value(nf, tr + follow_up(nf, line_n, tr))
                    if mt or v >= value - 0.05:
                        lr2 = read_line(after.fen(), line_n, side, 0)
                        if CO.proven(lr2) and _attacker_gain(lr2) >= max(C.PV_MATERIAL_THETA, value - 0.05):
                            return (f"the stored threat of the position before the move already won as much, and still does "
                                    f"after it ({' '.join(line_n[:7])})")
    fen = _side_board(game.board(k), side)
    if fen is not None:
        line = mate_by_checks(chess.Board(fen), CHECK_MATE_MOVES)
        if line is not None:
            still = _same_mate_after(game, k, line[0])
            if still is not None:
                return f"a mate by checks was already there on the board before the move ({' '.join(line)}), and still after it: {still}"
    return None


def forced_why(game: Game, k: int) -> str | None:
    """Ply k's move was forced: a recapture (the previous move captured on the square it captures on), the reply to a
    check, or an only move (the stored best, its second line WPL_GREAT_GAP worse: labelling.only_move_gap, or the only
    legal move)."""
    if k < 0 or k >= len(game.plies):
        return None
    b, mv = game.board(k), game.move(k)
    if k > 0:
        pb, pm = game.board(k - 1), game.move(k - 1)
        if pb.is_capture(pm) and b.is_capture(mv) and mv.to_square == pm.to_square:
            return FORCED_RECAPTURE
    if b.legal_moves.count() == 1:
        return FORCED_ONLY_LEGAL           # EXPLAIN-3 C: told apart from the engine's only move (the credit passes back)
    if b.is_check():
        return FORCED_CHECK
    from zugzwang.core.labelling import only_move_gap
    m = game.plies[k]
    try:
        if m.best_uci == m.played_uci and only_move_gap(m):
            return FORCED_ONLY
    except AttributeError:
        return None
    return None


#: The longest chain of forced moves a credit is passed back through (a recapture forced by a check, say).
FORCED_CHAIN_MAX = 2
#: Owner decision 3 applied to EXPLAIN-2 B's new kinds (review/scratch/explain2/setup_precision_report.out, round 1,
#: 2026-11-30): a forced move's credit passed to the move that forced it, 12/30; the completing move named through
#: P7.line_works, 11/30: both below 0.90, so left out. A forced move still gets no credit of its own (fix 1b's first half:
#: the credit is not the forced move's), and the move that forced it is not credited in its place.
#: EXPLAIN-3 C: passing the credit back through the only legal move measured 12/30 (round 1, recaptures too) and 22/30 (round 2,
#: the only legal move alone) on the fresh sample (review/scratch/explain3/setup_marks_round*.tsv): below 0.90, left out again
#: (decision 3); a forced move still gets no credit of its own.
FORCED_PASS = False
COMPLETING_P7 = False
#: EXPLAIN-2 B, after round 2: the king is a P3 target only when the key move checks it (atoms_for)
EXPLAIN2_NO_KING_TARGET = True
#: Owner decision 3 after round 3 (review/scratch/explain2/setup_precision_report.out): "set up by" 29/30 kept; "allowed by"
#: 25/30 (round 2: 24/30, round 1: 21/30) below 0.90, so left out: the record credits only the beneficiary's own moves.
#: EXPLAIN-3 C (owner, 2026-12-01: only real tactics, named; review/scratch/explain3/setup_marks_round*.tsv, independent markers
#: on games no EXPLAIN-2 round or read drew): "allowed by", tightened (allowed_not_ok: only the move that completed it, only a
#: change to the side's own pieces the tactic needs, never where the same tactic was already there), 26/30 in round 1 and
#: 28/30 in round 2 after round 1's fixes: kept. "Set up by" under the real-tactics rule, 22/30 and 24/30: below 0.90,
#: left out (decision 3; EXPLAIN-2 had kept it at 29/30 before the owner's read failed it, 7 of 20).
ENABLED_ACTORS: frozenset[str] = frozenset({ACTOR_ALLOWED_BY})
#: The preconditions an "allowed by" may rest on: the victim's own move put a target there or took away a guard.
ALLOWED_RULES = frozenset({"P3.target", "P4.loose", "P4.landing", "P4.landing_line", "P4.outnumbered"})


def _label(m) -> str | None:
    return getattr(m, "classification", None)


def tactic_start(game: Game, anchor: int, idea: Idea, side: bool, window: int) -> dict | None:
    """The tactic's own start before *anchor* (the owner's fix 1d): the earliest move of *side* in the window that it
    played as its stored best and that is itself the tactic's first move:
    (A) its stored line already holds the gain: it mates (when the idea mates), or wins at least the idea's value or
        mates; the tactic is then that line, read from that move ("line": its moves to the hold and the follow-up);
    (B) or it is labelled brilliant (the classifier's own judgement that the stored best line justifies what the move
        gives) and the piece it moves is the one that later executes the idea; the move is the start, its line is not
        read (it need not win material by itself).
    Returns {index, ply, move, kind "line" | "brilliant", line} or None."""
    found = None
    ex_sq = chess.parse_square(idea.executing["square"]) if idea.executing and idea.executing.get("square") else None
    for k in range(anchor - 1, max(-1, anchor - window - 1), -1):
        if k < 0 or game.mover(k) != side:
            continue
        m = game.plies[k]
        pv = CO._pv(m)
        if not pv or pv[0] != m.played_uci:
            continue
        lr = read_line(m.fen_before, pv, side, 0)
        mated = bool(lr.mate and lr.mated is not None and lr.mated != lr.attacker)
        holds = mated if idea.mate else (mated or (lr.gain_held_from is not None
                                                    and _attacker_gain(lr) >= max(C.PV_MATERIAL_THETA, idea.value - 0.05)))
        if holds and (lr.stopped_at is None or lr.stopped_at > 0):
            from zugzwang.core.pv_reading import _hold_index
            h = _hold_index(lr)
            core = pv[:h + 1]
            full = (core + follow_up(m.fen_before, pv, core))[:(anchor - k) + len(idea.anatomy)]
            if _same_tactic(game, k, full, anchor, idea):
                found = {"index": k, "ply": m.ply, "move": m.played_uci, "kind": "line", "line": full}
                continue
        if _label(m) == "brilliant" and ex_sq is not None:
            traced = game.trace(anchor, ex_sq, anchor - k).get(k + 1)
            if traced == chess.Move.from_uci(m.played_uci).to_square:
                found = {"index": k, "ply": m.ply, "move": m.played_uci, "kind": "brilliant", "line": None}
    return found


def _same_tactic(game: Game, k: int, line: Sequence[str], anchor: int, idea: Idea) -> bool:
    """The line played from ply k is the same tactic as the idea at *anchor*: the piece making its first move is the
    idea's executing piece (traced through the moves played) and it hits one of the idea's targets (traced the same way)."""
    if not idea.executing or not idea.executing.get("square"):
        return False
    first = chess.Move.from_uci(line[0])
    ex = game.trace(anchor, chess.parse_square(idea.executing["square"]), anchor - k).get(k + 1)
    if ex != first.to_square:
        return False
    _, anat = atoms_for(game.board(k), list(line))
    then = {chess.parse_square(d["square"]) for d in anat["targets"]}
    for d in idea.targets:
        s = game.trace(anchor, chess.parse_square(d["square"]), anchor - k).get(k)
        if s is not None and s in then:
            return True
    return False


def line_squares(board: chess.Board, line: Sequence[str]) -> set[int]:
    """Every square the line uses on its way: each move's from and to squares, the squares a slider crosses, and the
    squares between a checking piece and the king after each move."""
    b = board.copy(stack=False)
    out: set[int] = set()
    for u in line:
        mv = chess.Move.from_uci(u)
        if mv not in b.legal_moves:
            break
        out |= {mv.from_square, mv.to_square}
        out |= set(chess.SquareSet.between(mv.from_square, mv.to_square))
        b.push(mv)
        if b.is_check():
            k = b.king(b.turn)
            for c in b.checkers():
                out |= set(chess.SquareSet.between(c, k))
    return out


def credit_setups(game: Game, idea: Idea, anchor: int, side: bool, window: int = SETUP_WINDOW,
                  enabled: frozenset[str] | None = None) -> tuple[list[dict], dict]:
    """The SET_UP credits of one idea after the owner's four fixes (TIMELINE.md "The set-up fixes" and "as built"), newest
    first, and a trace of what each fix did (for the measurement and the INFERENCE reasons):
    1. the tactic's own start: a move of the beneficiary's that is its stored best and whose line already holds the gain
       starts the tactic: the window is anchored there, its line the stored line from there;
    2. the preconditions turned in the window (setup_moves), read from that line;
    3. forced moves: a recapture, the reply to a check or an only move gets no credit; passing it to the move that forced
       it (FORCED_PASS) is built and left out (owner decision 3);
    4. already there: a move before which the same gain was already available to the beneficiary gets no credit;
    5. the completing move named "allowed by" through P7.line_works (COMPLETING_P7) is built and left out (decision 3);
    6. only the actors in ENABLED_ACTORS are kept (EXPLAIN-3 C: "allowed by" only; "set up by" left out, decision 3);
       "completes" only on the move just before the idea became available."""
    trace: dict = {"start": None, "forced": [], "already_there": [], "completing": None}
    value, mate = idea.value, idea.mate
    line = list(idea.anatomy)
    start_board = chess.Board(idea.fen)
    a = anchor
    st = tactic_start(game, anchor, idea, side, window) if idea.source.get("source") != "null" else None
    drop_at: int | None = None
    if st is not None:
        trace["start"] = {x: st[x] for x in ("ply", "move", "kind", "line")}
        if st["kind"] == "line":
            # the tactic is the start's own line: the window is anchored at its first move
            a = st["index"]
            line = list(st["line"])
            start_board = game.board(a)
        else:
            drop_at = st["index"]          # the start's own credit only
    checks = _checks(start_board.fen() if start_board.turn == side else (_side_board(start_board, side) or ""), line) \
        if _side_board(start_board, side) else None
    # EXPLAIN-3 C: only a real tactic is set up or allowed (owner, 2026-12-01)
    sfen = _side_board(start_board, side)
    tac = tactic_of(sfen, line, mate) if sfen else None
    trace["tactic"] = tac
    if REAL_TACTICS_ONLY and tac is None:
        trace["not_a_tactic"] = True
        return [], trace
    # EXPLAIN-4 B (his R7): the gain the sentence names holds against every reply, or no SET_UP names the tactic
    if GAIN_EVERY_REPLY and tac is not None and sfen:
        held = gain_holds(sfen, line, mate, value, tac.get("targets") or ())
        trace["gain"] = held
        if not held["ok"]:
            trace["gain_fails"] = True
            return [], trace
        if held.get("wins"):
            tac = {**tac, "wins": held["wins"]}
            trace["tactic"] = tac
    raw = setup_moves(game, a, start_board, line, side, window, enabled)
    raw = _real_targets(raw, mate)
    raw_index = {mv["index"] for mv in raw}
    moves = [mv for mv in raw if mv["index"] != drop_at]
    # 3. forced moves pass their credit back to the move that forced them
    by_index: dict[int, dict] = {}
    for mv in moves:
        k = mv["index"]
        chain = []
        while len(chain) < FORCED_CHAIN_MAX:
            why = forced_why(game, k)
            if why is None or k - 1 < 0:
                break
            chain.append({"index": k, "ply": game.plies[k].ply, "move": game.plies[k].played_uci, "why": why})
            k -= 1
        if k == drop_at:
            trace["forced"].append({"from": mv["ply"], "to": None, "chain": chain, "note": "passed to the tactic's start"})
            continue
        if chain and (not FORCED_PASS or any(c["why"] not in PASS_KINDS for c in chain)):
            trace["forced"].append({"from": mv["ply"], "to": None, "chain": chain,
                                    "note": "a forced move: no credit (FORCED_PASS off)" if not FORCED_PASS
                                    else "a forced move: no credit (not a recapture or the only legal move)"})
            continue
        if chain:
            trace["forced"].append({"from": mv["ply"], "to": game.plies[k].ply, "chain": chain})
        cur = by_index.get(k)
        if cur is None:
            cur = {"ply": game.plies[k].ply, "index": k,
                   "actor": ACTOR_SET_UP_BY if game.mover(k) == side else ACTOR_ALLOWED_BY,
                   "atoms": [], "rules": [], "squares": [], "forced": []}
            by_index[k] = cur
        for at, r in zip(mv["atoms"], mv["rules"]):
            if (at, r) not in zip(cur["atoms"], cur["rules"]):
                cur["atoms"].append(at)
                cur["rules"].append(r)
        cur["squares"] = sorted(set(cur["squares"]) | set(mv["squares"]))
        if chain and len(chain) > len(cur["forced"]):
            cur["forced"] = chain          # the longest chain, so the GAME evidence covers every forced move
    # 4. already there: the same gain (or more) was available to the beneficiary before the move
    kept = {}
    for k, mv in by_index.items():
        why = already_there(game, k, line, side, value, mate, checks)
        if why is None and tac is not None:
            why = same_tactic_before(game, k, line, side, mate, tac)
        if why is None and mv["actor"] == ACTOR_ALLOWED_BY:
            why = allowed_not_ok(game, k, mv, a)
            if why is not None:
                trace.setdefault("allowed_dropped", []).append({"ply": mv["ply"], "why": why})
                continue
        if why is not None:
            trace["already_there"].append({"ply": mv["ply"], "why": why})
            continue
        kept[k] = mv
    # 5. the completing move: the opponent's last move before the anchor, when (a) nothing credits it yet; (b) the
    # beneficiary's own move before it neither turned a precondition of the idea nor had the gain in its stored best line
    # (so the idea was not there before the opponent's move); (c) the move touches the line (it leaves or enters a square
    # the line uses: board evidence); (d) the idea's line did not already work on the board before it.
    j = a - 1 if a - 1 >= 0 and game.mover(a - 1) != side else a - 2
    p7_on = COMPLETING_P7 and (enabled is None or "P7" in enabled or "P7.line_works" in enabled) \
        and "P7" in ENABLED_PRECONDITIONS and "P7.line_works" in ENABLED_RULES
    if j >= 0 and p7_on and j not in kept and j not in raw_index:
        prev = j - 1
        prev_ok = prev < 0 or (prev not in raw_index and (best_gain(game, prev, side) is None
                                                          or best_gain(game, prev, side)[0] < value - 0.05
                                                          and not best_gain(game, prev, side)[1]))
        mvj = game.move(j)
        used = line_squares(start_board if a == anchor else game.board(a), line)
        touches = bool({mvj.from_square, mvj.to_square} & used)
        if prev_ok and touches and not line_works(game.board(j), line, side, value, mate, checks):
            key = chess.Move.from_uci(line[0])
            sqs = sorted({mvj.from_square, mvj.to_square} & used)
            fact = (f"the line from {_sq(key.from_square)}–{_sq(key.to_square)} uses "
                    f"{', '.join(_sq(s) for s in sqs)}, which this move changed; it was not there before it")
            k = j
            chain = []
            while len(chain) < FORCED_CHAIN_MAX:
                why = forced_why(game, k)
                if why is None or k - 1 < 0:
                    break
                chain.append({"index": k, "ply": game.plies[k].ply, "move": game.plies[k].played_uci, "why": why})
                k -= 1
            if k not in kept and k != drop_at and already_there(game, k, line, side, value, mate, checks) is None:
                kept[k] = {"ply": game.plies[k].ply, "index": k,
                           "actor": ACTOR_SET_UP_BY if game.mover(k) == side else ACTOR_ALLOWED_BY,
                           "atoms": [("P7", fact)], "rules": ["P7.line_works"],
                           "squares": [_sq(s) for s in sqs], "forced": chain}
                trace["completing"] = {"ply": game.plies[k].ply, "via_forced": bool(chain)}
    # an arrival the tactic did not need: before the move the same piece could already play to the key move's square
    key = chess.Move.from_uci(line[0])
    for k in list(kept):
        mv = kept[k]
        if mv["rules"] == ["P1.arrival"] and mv["actor"] == ACTOR_SET_UP_BY and game.mover(k) == side:
            b = game.board(k).copy(stack=False)
            m = game.move(k)
            if b.piece_at(m.from_square) is not None and m.to_square == key.from_square:
                if key.to_square in b.attacks(m.from_square) or m.from_square == key.to_square:
                    trace["already_there"].append({"ply": mv["ply"], "why": "the piece already reached the key move's square"})
                    del kept[k]
    # round 1 (T037, T073): a threat (a null-move idea) "set up" by a move that leaves material to be taken is no set-up:
    # the threat exists only if the other side passes, and it takes instead
    if idea.source.get("source") == "null":
        for k in list(kept):
            if kept[k]["actor"] == ACTOR_SET_UP_BY and _leaves_material(game, k):
                trace["already_there"].append({"ply": kept[k]["ply"], "why": "a threat set up by a move that leaves material to take"})
                del kept[k]
    out = [kept[k] for k in sorted(kept, reverse=True) if kept[k]["actor"] in ENABLED_ACTORS]
    # "completes" only for the move just before the idea became available (no later move was needed)
    for mv in out:
        mv["completes_ok"] = mv["index"] >= a - 1     # round 2: a move two plies back did not complete it when the
        #                                                 other side's move after it was still needed (3 of 11 wrong)
    return out, trace


def _takes_target(m, idea: Idea) -> bool:
    """The move played at ply m captures a piece standing on one of the idea's target squares (its board is the one the
    idea's line starts from)."""
    b = chess.Board(m.fen_before)
    mv = chess.Move.from_uci(m.played_uci)
    if not b.is_capture(mv):
        return False
    return chess.square_name(mv.to_square) in {t["square"] for t in idea.targets}


def _engine_contained(game: Game, anchor: int, line: Sequence[str], side: bool, window: int) -> Evidence | None:
    """"The engine's line already contained it": an earlier stored best line of the beneficiary's, within the window,
    that the game followed up to the anchor and that goes on with the idea's key move. An ENGINE note only."""
    for k in range(anchor - 2, max(-1, anchor - window - 1), -1):
        if k < 0 or game.mover(k) != side:
            continue
        pv = CO._pv(game.plies[k])
        d = anchor - k
        if len(pv) <= d or pv[d] != line[0]:
            continue
        if all(game.plies[k + j].played_uci == pv[j] for j in range(d)):
            return Evidence("ENGINE", {"run": game.run, "ply": game.plies[k].ply, "depth": game.depth, "rank": 1,
                                       "score": _score(game.plies[k]), "line": pv, "source": "best",
                                       "note": "the engine's line already contained it"})
    return None


def null_result(info: dict, pv: Sequence[str]) -> dict:
    """One null-move search's result as the coach keeps it: its line and score from the searched side's view."""
    out: dict = {"pv": list(pv), "cp": None, "mate": None}
    sc = info.get("score")
    if sc is not None:
        rel = sc.relative
        out["mate"] = rel.mate()
        out["cp"] = rel.score() if rel.mate() is None else None
    return out


def null_payload(depth: int, results: dict[int, dict]) -> str:
    """The coach's null-search results as stored (owner decision 1): {"depth", "plies": {ply: {pv, cp, mate}}}; a ply
    the coach searched with no line keeps an empty pv ("none")."""
    return json.dumps({"depth": depth, "plies": {str(k): v for k, v in sorted(results.items())}})


# ── storage (database.py timeline_* tables) ──────────────────────────────────

def idea_row(i: Idea) -> tuple:
    return (i.key, i.side, json.dumps(i.themes), json.dumps(i.targets),
            (i.executing or {}).get("square"), (i.executing or {}).get("piece"), float(i.value), int(i.mate),
            " ".join(i.line), " ".join(i.follow_up), i.fen, json.dumps(i.source))


def event_row(e: Event) -> tuple:
    return (e.idea, e.kind, e.ply, e.side, e.actor, int(e.completes), e.certainty, e.version,
            json.dumps(e.preconditions), json.dumps([x.to_dict() for x in e.evidence]))


def timeline_from_json(run: int, ideas: Sequence[tuple], events: Sequence[tuple]) -> Timeline:
    """A stored record read back (Database.timeline_for_run)."""
    out_i = [Idea(key=r[0], side=r[1], themes=json.loads(r[2]), targets=json.loads(r[3]),
                  executing={"square": r[4], "piece": r[5]}, value=r[6], mate=bool(r[7]),
                  line=r[8].split() if r[8] else [], follow_up=r[9].split() if r[9] else [], fen=r[10],
                  source=json.loads(r[11])) for r in ideas]
    out_e = []
    for r in events:
        ev = [Evidence(d.pop("type"), d) for d in json.loads(r[9])]
        out_e.append(Event(idea=r[0], kind=r[1], ply=r[2], side=r[3], actor=r[4], completes=bool(r[5]),
                           certainty=r[6], version=r[7], preconditions=json.loads(r[8]), evidence=ev, run=run))
    return Timeline(run, out_i, out_e)


def row_for_run(db, run_id: int) -> tuple | None:
    """The save_timeline row for one complete run with coach moments, read from *db* (any connection), or None."""
    inp = db.timeline_inputs(run_id)
    if inp is None:
        return None
    depth, final_json, moments_json, null_json, cv, thv, cat = inp
    plies = db.load_move_analyses(run_id)
    tl = compute_run(plies, json.loads(final_json) if final_json else [], run=run_id, depth=depth or 0,
                     moments=CO.moments_from_json(moments_json),
                     null_results=json.loads(null_json) if null_json else None)
    return (run_id, TIMELINE_VERSION, cv, thv, cat, [idea_row(i) for i in tl.ideas],
            [event_row(e) for e in tl.events])
