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
TIMELINE_VERSION = 1

KINDS = ("SET_UP", "AVAILABLE", "UNADDRESSED", "PARRIED", "EXPLOITED", "MISSED", "LAPSED")
PRECONDITIONS = ("P1", "P2", "P3", "P4", "P5", "P6")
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
                      "P4.landing_line", "P5.flight_blocked", "P5.flight_covered", "P5.no_safe_square", "P6.path")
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
    # P3: each target stands on its square (the fork's squares, the alignment, the piece to be taken)
    for a, p in sorted(targets.items()):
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

    # 3. SET_UP: for each idea, from its first availability (or the threat's ply) back over the window
    for idea in ideas:
        a = first_index[idea.key]
        start = chess.Board(idea.fen)
        side = chess.WHITE if idea.side == "white" else chess.BLACK
        moves = setup_moves(game, a, start, idea.anatomy, side, window, enabled_preconditions)
        engine_note = _engine_contained(game, a, idea.line, side, window)
        for r, mv in enumerate(moves):
            k = mv["index"]
            fen_b = game.board(k).fen()
            fen_a = (start.fen() if k + 1 == a else game.board(k + 1).fen())
            ev = [Evidence("BOARD", {"fen": fen_b, "squares": mv["squares"], "fact": "before: " + "; ".join(
                      "not " + f for _, f in mv["atoms"])}),
                  Evidence("BOARD", {"fen": fen_a, "squares": mv["squares"], "fact": "after: " + "; ".join(
                      f for _, f in mv["atoms"])}),
                  _game_ev(game, k),
                  Evidence("ENGINE", {"run": run, "ply": idea.source["ply"], "depth": game.depth,
                                      "rank": idea.source["rank"], "score": {}, "line": idea.line,
                                      "source": idea.source["source"]}),
                  Evidence("INFERENCE", {"rule": "setup_preconditions", "version": TIMELINE_VERSION,
                                         "rests_on": [0, 1, 2, 3], "window": window,
                                         "distance": a - k,
                                         "reasons": {"turned_true": list(mv["rules"])}})]
            if engine_note is not None:
                ev.append(engine_note)
            add_event(Event(idea.key, "SET_UP", mv["ply"], _side(game.mover(k)), ev, actor=mv["actor"],
                            completes=(r == 0),
                            preconditions=[{"type": t, "rule": r_, "fact": f}
                                           for (t, f), r_ in zip(mv["atoms"], mv["rules"])]))
        if not moves and engine_note is not None:
            # never a SET_UP from the engine line alone: a note on the idea's first event
            for e in events:
                if e.idea == idea.key:
                    e.evidence.append(engine_note)
                    break
    events.sort(key=lambda e: (e.ply, KINDS.index(e.kind), e.idea))
    return Timeline(run, ideas, events)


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
