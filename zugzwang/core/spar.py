"""COACH-3 D: the coach in Spar (and the Humanlike opponent in Play): its move, its moments, how they are judged.

COACH.md "COACH-3: the spec (APPROVED 2026-12-01)": the coach is Maia playing pointedly: among the moves Maia rates
plausible at the coach's level and the engine rates sound (within the user's level's budget), it prefers one that sets
up a threat from his Focus against him; never a gifted blunder. COACH-3 B measured it (`review/scratch/coach3/b_measure.md`)
and chose the defaults here.

**The move (Maia).** Maia's probabilities at the coach's label (one position). The engine (Stockfish, one thread, depth
DEPTH) searches its best 8 moves, then Maia's moves of at least EXTRA_P outside them; each move's loss is its fall in win
probability against the best, for the coach. For each sound move (loss at most BUDGET) that Maia gives at least CUTOFF, the
themes it points at (`examine`): the threat it sets (a search of the position after it with the user's turn passed,
proven as gate P proves: COACH-1's rule) and the chance its line leaves him (the engine's line after it, his side proven).
A move *points* when one of those themes is an aimed item's (`threat:<theme>` or `chance:<theme>`). **When one points,
the coach plays one ("always", B's default), weighted by Maia's probability**; otherwise it plays Maia's own sample over
the moves searched, **never one losing more than BLUNDER_CAP** (the owner's "never a gifted blunder"). B measured why not
every move within the budget: Maia held to the sound set loses 0.0094 a move at label 1900 against his opponents' 0.0486,
and about the same at every label (a coach far above "a little stronger" that its label cannot bring down); held under
BLUNDER_CAP it loses 0.0237 at 1900 (`tools/coach3/cap.py`, `review/scratch/coach3/d_blunder_cap.out`).
SOUND_ALL_MOVES = True holds every move within the budget instead (one constant).

**The move (Stockfish, without Maia).** The engine's best 8 at full strength, the threat checks on the sound ones; when
one points, the cheapest pointed move; otherwise Stockfish's own move at UCI_Elo = the coach's target (a separate search
of FALLBACK_MS), under BLUNDER_CAP the same way (else a random move of the 8 within it).

**A moment** is a coach move that pointed at an aimed item. It is judged after the user's reply (`judge`), as COACH-1
judges, the claim about the coach checked against the coach's own next search (the next ply's line):
- a **threat** is *caught* when the line after his reply (his move and the coach's best line) holds no proven forcing win
  for the coach, and he did not just move the attacked piece away (FIX-B8 ruling D9a: then *away*, neither caught nor
  missed); *missed* when it still holds one;
- a **chance** (a piece of the coach's left loose for him) is *caught* when he played the line's first move or another
  costing him under PV_CONSISTENCY_MIN_CP centipawns; *missed* otherwise.
A moment with no reply (the game ended first) is not counted.
"""
from __future__ import annotations

import random
from dataclasses import asdict, dataclass, field
from typing import Callable, Iterable, Sequence

import chess
import chess.engine

from zugzwang import config as C
from zugzwang.core import coach as CO
from zugzwang.core.classification import win_prob
from zugzwang.core.pv_reading import read_line

#: B's defaults (review/scratch/coach3/b_measure.md): the sound set's budget (the user's level's, COACH-2 B), Maia's
#: plausibility cut-off, the preference ("always" when a pointed move exists)
BUDGET = 0.05
CUTOFF = 0.01
PREFERENCE = "always"
#: never a gifted blunder: no coach move loses more than this (win probability; B's "over 0.20" line)
BLUNDER_CAP = 0.20
#: True: every coach move within BUDGET (the literal sound-set reading; B: far stronger than the options promise)
SOUND_ALL_MOVES = False
DEPTH = 10
MULTIPV = 8
#: Maia's moves of at least this outside the engine's 8 are searched too
EXTRA_P = 0.01
#: the fallback's own move: Stockfish limited to the target, this long (MAIA-0 D's ladder time)
FALLBACK_MS = 100
#: the items "All your weak spots" aims at when the Focus is empty: COACH-2's three for loose pieces and mates in one
DEFAULT_AIMS = ("threat:hangingPiece", "threat:mateIn1", "chance:hangingPiece")


def wp(score: chess.engine.PovScore, pov: chess.Color) -> float:
    s = score.pov(pov)
    return win_prob(s.score(), s.mate())


@dataclass
class Candidate:
    move: str
    loss: float                       # win probability given up against the best, for the coach
    top8: bool
    wp: float = 0.0                   # its win probability for the coach
    cp: int | None = None             # the score after it, the coach's side (centipawns; mate as ±10000)
    line: list[str] = field(default_factory=list)          # the engine's line after it (his reply first)
    threat: list[str] = field(default_factory=list)        # themes of the threat it sets (proven)
    threat_line: list[str] = field(default_factory=list)   # that threat's line, trimmed to its hold (from the null board)
    chance: list[str] = field(default_factory=list)        # themes of the chance it leaves him (proven)
    chance_line: list[str] = field(default_factory=list)


def _cp_of(score: chess.engine.PovScore, pov: chess.Color) -> int:
    s = score.pov(pov)
    m = s.mate()
    if m is not None:
        return 10_000 if m > 0 else -10_000
    return int(s.score() or 0)


def searched(engine: chess.engine.SimpleEngine, board: chess.Board, cands: list[Candidate], move: str,
             depth: int = DEPTH) -> Candidate | None:
    """One more move searched (the fallback's own move outside the 8), its loss against the best candidate's."""
    mv = chess.Move.from_uci(move)
    if mv not in board.legal_moves or not cands:
        return None
    info = engine.analyse(board, chess.engine.Limit(depth=depth), root_moves=[mv])
    if not info.get("score"):
        return None
    top = max(c.wp for c in cands)
    w = wp(info["score"], board.turn)
    c = Candidate(move, max(0.0, top - w), False, w, _cp_of(info["score"], board.turn),
                  [m.uci() for m in info.get("pv", [])[1:]])
    cands.append(c)
    return c


def pointed_items(c: Candidate, aims: Iterable[str]) -> list[str]:
    """The aimed items (`kind:theme`) the move points at."""
    out = []
    for a in aims:
        kind, _, theme = a.partition(":")
        if theme in (c.threat if kind == "threat" else c.chance if kind == "chance" else ()):
            out.append(a)
    return out


def examine(engine: chess.engine.SimpleEngine, board: chess.Board, probs: dict[str, float] | None,
            *, cutoff: float = CUTOFF, budget: float = BUDGET, depth: int = DEPTH,
            check: Callable[[Candidate], bool] | None = None) -> list[Candidate]:
    """The searched moves with their loss and, for the sound ones worth checking (Maia: at least *cutoff*; without Maia,
    *probs* None: the engine's 8), the threat each sets and the chance each leaves. (COACH-3 B's `pointed.candidates`.)"""
    coach, me = board.turn, not board.turn
    infos = list(engine.analyse(board, chess.engine.Limit(depth=depth), multipv=MULTIPV))
    infos = [i for i in infos if i.get("pv")]
    if not infos:
        return []
    best = wp(infos[0]["score"], coach)
    seen = {i["pv"][0].uci() for i in infos}
    out: list[Candidate] = []
    for rank, info in enumerate(infos):
        out.append(Candidate(info["pv"][0].uci(), max(0.0, best - wp(info["score"], coach)), rank < MULTIPV,
                             wp(info["score"], coach), _cp_of(info["score"], coach), [m.uci() for m in info["pv"][1:]]))
    if probs:
        more = [chess.Move.from_uci(u) for u, p in probs.items() if p >= EXTRA_P and u not in seen]
        more = [m for m in more if m in board.legal_moves]
        if more:
            for info in engine.analyse(board, chess.engine.Limit(depth=depth), multipv=len(more), root_moves=more):
                if info.get("pv") and info["pv"][0].uci() not in seen:
                    seen.add(info["pv"][0].uci())
                    out.append(Candidate(info["pv"][0].uci(), max(0.0, best - wp(info["score"], coach)), False,
                                         wp(info["score"], coach), _cp_of(info["score"], coach),
                                         [m.uci() for m in info["pv"][1:]]))
    for c in out:
        worth = c.loss <= budget and ((probs or {}).get(c.move, 0.0) >= cutoff if probs else c.top8)
        if not worth or (check is not None and not check(c)):
            continue
        mv = chess.Move.from_uci(c.move)
        after = board.copy()
        after.push(mv)
        if c.line:
            lr = read_line(after.fen(), c.line, me, 0)
            if CO.proven(lr):
                c.chance_line = CO.trimmed(lr)
                c.chance = CO.line_themes(after.fen(), c.chance_line, board.fen(), c.move)
        nf = CO.null_fen(after.fen())
        if nf is not None:
            ni = engine.analyse(chess.Board(nf), chess.engine.Limit(depth=depth))
            npv = [m.uci() for m in ni.get("pv", [])]
            if npv:
                nl = read_line(nf, npv, coach, 0)
                if CO.proven(nl):
                    c.threat_line = CO.trimmed(nl)
                    c.threat = CO.line_themes(nf, c.threat_line, None, None)
    return out


@dataclass
class Choice:
    move: str
    items: list[str]                  # the aimed items it points at (empty: not a moment)
    loss: float
    how: str                          # "pointed" | "maia" | "stockfish" | "capped"


def sample_plain(probs: dict[str, float], legal: set[str], rng: random.Random) -> str:
    """Humanlike's move (COACH-3 E: "plain Maia sampling"): Maia's distribution over the legal moves, as it is: no sound
    set, no cap, no filter. A position where Maia gave no legal move any weight (it never should) takes the first legal
    move in UCI order."""
    w = {m: p for m, p in probs.items() if m in legal and p > 0}
    if not w:
        return sorted(legal)[0]
    return _weighted(rng, w)


def _weighted(rng: random.Random, w: dict[str, float]) -> str:
    ms = sorted(w)
    tot = sum(w[m] for m in ms)
    x = rng.random() * tot
    for m in ms:
        x -= w[m]
        if x <= 0:
            return m
    return ms[-1]


def aim_weights(items: Sequence[dict]) -> dict[str, float]:
    """Ruling 1's weighting for "All your weak spots": each Focus item by its miss rate (missed of all its moments) times its
    confidence (the share of COACH-2's bootstrap resamples that kept it in the top three; 1 when not measured). An item
    with no moments weighs as the mean of the others (1 alone)."""
    out: dict[str, float] = {}
    for f in items:
        total = f.get("total") or 0
        if total > 0:
            out[f["key"]] = (f.get("missed") or 0) / total * (f.get("held") if f.get("held") is not None else 1.0)
    rest = sum(out.values()) / len(out) if out else 1.0
    return {f["key"]: out.get(f["key"], rest) for f in items}


def allowed(cands: Sequence[Candidate], *, budget: float = BUDGET, cap: float = BLUNDER_CAP,
            sound_all: bool = SOUND_ALL_MOVES) -> set[str]:
    """The moves the coach may play when none points: within the budget (SOUND_ALL_MOVES) or under the cap."""
    lim = budget if sound_all else cap
    return {c.move for c in cands if c.loss <= lim}


def choose(cands: Sequence[Candidate], probs: dict[str, float] | None, aims: Sequence[str], rng: random.Random, *,
           cutoff: float = CUTOFF, budget: float = BUDGET, cap: float = BLUNDER_CAP,
           sound_all: bool = SOUND_ALL_MOVES, own: str | None = None, point: bool = True,
           weights: dict[str, float] | None = None) -> Choice:
    """The coach's move. *probs*: Maia's (None: the Stockfish fallback, whose own move is *own*). *point* False: plain
    sampling (Play's Humanlike opponent), still under the cap. *weights*: each aimed item's weight ("All your weak spots",
    ruling 1: its miss rate times its confidence, `aim_weights`); a pointed move counts its heaviest item's (default 1)."""
    by = {c.move: c for c in cands}
    if not by:
        raise ValueError("no candidates")
    best = min(cands, key=lambda c: c.loss)
    if point:
        q = [c for c in cands if c.loss <= budget and pointed_items(c, aims)
             and ((probs or {}).get(c.move, 0.0) >= cutoff if probs is not None else c.top8)]
        if q:
            def wt(c: Candidate) -> float:
                return max((weights or {}).get(a, 1.0) for a in pointed_items(c, aims))
            if probs is not None:
                m = _weighted(rng, {c.move: max(probs.get(c.move, 0.0), 1e-4) * wt(c) for c in q})
            else:
                m = min(q, key=lambda c: (-wt(c), c.loss, c.move)).move
            return Choice(m, pointed_items(by[m], aims), by[m].loss, "pointed")
    ok = allowed(cands, budget=budget, cap=cap, sound_all=sound_all)
    if probs is not None:
        w = {m: p for m, p in probs.items() if m in ok and p > 0}
        if w:
            m = _weighted(rng, w)
            return Choice(m, [], by[m].loss, "maia")
        return Choice(best.move, [], best.loss, "capped")
    if own is not None and own in ok:
        return Choice(own, [], by[own].loss, "stockfish")
    pool = sorted(m for m in ok if by[m].top8) or [best.move]
    m = rng.choice(pool)
    return Choice(m, [], by[m].loss, "capped")


# ── moments ──────────────────────────────────────────────────────────────────────────────────────────────────────

@dataclass
class SparMoment:
    ply: int                          # the coach's move's index in the game (0 = White's first)
    move: str                         # the coach's move (UCI)
    fen_before: str                   # the position the coach moved from
    san: str
    item: str                         # the aimed item it set: "threat:hangingPiece"
    theme: str
    fen: str                          # the position after the coach's move (the user to move)
    line: list[str]                   # the threat's line (from the null board) or the chance's (his move first)
    cp_before: int | None = None      # the position's score for him before his reply (centipawns)
    answer: str | None = None         # his best reply, the engine's (Practice's answer for a missed threat)
    reply: str | None = None
    outcome: str | None = None        # "caught" | "missed" | "away"; None until judged

    def to_json(self) -> dict:
        return asdict(self)


def moments_from(choice: Choice, cand: Candidate, ply: int, fen_before: str, fen_after: str,
                 san: str) -> list[SparMoment]:
    """The moment a pointed move set: one, for its first aimed item (a threat before a chance)."""
    if not choice.items:
        return []
    items = sorted(choice.items, key=lambda a: (not a.startswith("threat:"), a))
    a = items[0]
    kind, _, theme = a.partition(":")
    line = cand.threat_line if kind == "threat" else cand.chance_line
    cp = -cand.cp if cand.cp is not None else None
    return [SparMoment(ply=ply, move=cand.move, fen_before=fen_before, san=san, item=a, theme=theme, fen=fen_after, line=list(line),
                       cp_before=cp, answer=cand.line[0] if cand.line else None)]


def judge(m: SparMoment, reply: str, next_line: Sequence[str] | None, cp_after: int | None) -> str | None:
    """Caught, missed or away, after the user's reply *reply*; *next_line*: the coach's best line in the position after
    it (its next search), *cp_after*: that position's score for the coach. None: not judged (no line to check against)."""
    kind = m.item.partition(":")[0]
    board = chess.Board(m.fen)
    if chess.Move.from_uci(reply) not in board.legal_moves:
        return None
    if kind == "chance":
        if m.line and reply == m.line[0]:
            return "caught"
        if m.cp_before is None or cp_after is None:
            return None
        lost = m.cp_before - (-cp_after)
        return "caught" if lost < C.PV_CONSISTENCY_MIN_CP else "missed"
    if next_line is None:
        return None
    me = board.turn
    played = read_line(m.fen, [reply, *next_line], me, 1)
    if played.stopped_at == 0:
        return None
    if CO.proven(played):
        return "missed"
    nf = CO.null_fen(m.fen)
    if nf is not None and CO.moved_away(nf, m.line, reply):
        return "away"
    return "caught"


def summary_line(moments: Sequence[SparMoment]) -> str:
    """"The coach set up N moments. You caught M." over the judged ones; an *away* moment (the attacked piece moved
    away, ruling D9a) is neither, so it is not counted (as the coach's own counts leave it out)."""
    judged = [m for m in moments if m.outcome in ("caught", "missed")]
    n = len(judged)
    caught = sum(1 for m in judged if m.outcome == "caught")
    word = "moment" if n == 1 else "moments"
    return f"The coach set up {n} {word}. You caught {caught}."
