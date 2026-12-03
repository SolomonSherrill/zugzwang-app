"""COACH-3 D: the coach in Spar (and the Humanlike opponent in Play): its move, its moments, how they are judged.

COACH.md "COACH-3: the spec (APPROVED 2026-12-01)": the coach is Maia playing pointedly: among the moves Maia rates
plausible at the coach's level and the engine rates sound (within the user's level's budget), it prefers one that sets
up a threat from his Focus against him. FIX-1 C (APPROVED 2026-12-02) took away the cap on its ordinary moves: it plays
like a person at its level, blunders included (below). COACH-3 B measured it (`review/scratch/coach3/b_measure.md`)
and chose the defaults here.

**The move (Maia).** Maia's probabilities at the coach's label (one position). The engine (Stockfish, one thread, depth
DEPTH) searches its best 8 moves, then Maia's moves of at least EXTRA_P outside them; each move's loss is its fall in win
probability against the best, for the coach. For each sound move (loss at most BUDGET) that Maia gives at least CUTOFF, the
themes it points at (`examine`): the threat it sets (a search of the position after it with the user's turn passed,
proven as gate P proves: COACH-1's rule) and the chance its line leaves him (the engine's line after it, his side proven).
A sound move *points* when one of its threats is an aimed item's (`threat:<theme>`). **When one points, the coach plays
one ("always", B's default), weighted by Maia's probability.** Otherwise (FIX-1 C2), with probability CHANCE_RATE, a
mistake Maia rates plausible (at least CUTOFF, outside the budget) whose line leaves him a proven tactic of an aimed
`chance:<theme>` item, the trade guard applied (counted as set up: "It left you a fork"); a chance comes through such a
mistake only, never through a sound move. Otherwise (FIX-1 C1) Maia's own sample over every legal move, **no cap**: its
blunders are a person's (OWN_BLUNDER: one losing more than that is listed apart at the end, "The coach blundered N
times. You took M.", never a moment it set up). COACH-3 B capped it (BLUNDER_CAP, "never a gifted blunder"); with the
cap gone it loses 0.0374 a move at label 1700 and 0.0335 at 1900 against his opponents' 0.0486
(`review/scratch/fix1/c_cap.out`), so the start rule still means "a little stronger".

**The move (Stockfish, without Maia).** The engine's best 8 at full strength, the threat checks on the sound ones; when
one points, the cheapest pointed move; otherwise Stockfish's own move at UCI_Elo = the coach's target (a separate search
of FALLBACK_MS), under BLUNDER_CAP (kept for the fallback only) (else a random move of the 8 within it).

**A moment** is a coach move that pointed at an aimed item. It is judged after the user's reply (`judge`), as COACH-1
judges, the claim about the coach checked against the coach's own next search (the next ply's line):
- a **threat** is *caught* when the line after his reply (his move and the coach's best line) holds no proven forcing win
  for the coach, and he did not just move the attacked piece away (FIX-B8 ruling D9a: then *away*, neither caught nor
  missed); *missed* when it still holds one. FIX-1 B1 (APPROVED 2026-12-02): a reply that is the moment's stored answer
  or takes the attacking piece is never missed, and the coach's gain is counted from the board before his reply, so a
  recapture of what his reply took is no gain (`judge`, `answered`, `net_gain`). FIX-1 B2: a loose-piece threat he
  can answer by taking the attacking piece at least evenly is a trade offer, not a moment (`coach.trade_offer`): the coach
  never aims at one, and stored moments are judged again through `rejudged`;
- a **chance** (a tactic its mistake left him) is *caught* when he played the line's first move or another
  costing him under PV_CONSISTENCY_MIN_CP centipawns; *missed* otherwise.
A reply that ends the game is judged at the end (mate: caught, its blunder taken; otherwise the coach's search for the
next move if it came back, as when he resigns or flags while it thinks). A moment with no reply (the game ended first)
is not counted.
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
#: Stockfish's fallback only (no model): its own move is played when it loses no more than this, else a capped pick. With
#: Maia the coach has no cap (FIX-1 C1, APPROVED 2026-12-02: "i think it SHOULD blunder when maia blunders, right???"):
#: its ordinary move is Maia's sample over every legal move, as Humanlike's
BLUNDER_CAP = 0.20
#: FIX-1 C1: a move of the coach's that loses more than this is its own blunder (the classifier's blunder line,
#: classification.WPL_MISTAKE): listed apart at the end ("The coach blundered N times. You took M."), never a moment
OWN_BLUNDER = 0.20
#: FIX-1 C2 (APPROVED 2026-12-02): where one of Maia's plausible mistakes (at least CUTOFF, losing more than BUDGET) would
#: leave him a proven tactic of an aimed chance item, the coach plays one this often. Measured on his games
#: (review/scratch/fix1/c_chances.out, 7613 positions of 385 games, the coach to move, label 1700): such a move exists in
#: 1486 positions (0.1952), in 345 games of 385; at 0.2, with every chance item aimed, 0.772 aimed chances a game and the
#: coach's mean loss a move 0.0373 -> 0.0443, still under his opponents' 0.0486 (COACH-3 B), so "a little stronger" holds
CHANCE_RATE = 0.2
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
        # FIX-1 C2: a plausible mistake (Maia: at least *cutoff*) is read for the chance it leaves him (the engine's own
        # line, no search); only a sound move is searched for the threat it sets
        mistake = not worth and probs is not None and c.loss > budget and probs.get(c.move, 0.0) >= cutoff
        if mistake and (check is None or check(c)) and c.line:
            after = board.copy()
            after.push(chess.Move.from_uci(c.move))
            lr = read_line(after.fen(), c.line, me, 0)
            if CO.proven(lr):
                c.chance_line = CO.trimmed(lr)
                c.chance = CO.line_themes(after.fen(), c.chance_line, board.fen(), c.move)
            continue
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
                    tl = CO.trimmed(nl)
                    # FIX-1 B: a trade offer (he can take the attacking piece at least evenly) is not a
                    # loose-piece threat; the threat stands under its other themes, if any
                    th = CO.line_themes(nf, tl, None, None)
                    if CO.is_trade_offer(th, after.fen(), tl):
                        th = CO.trade_themes(th, after.fen(), tl) or None
                    if th is not None:
                        c.threat_line, c.threat = tl, th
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


def threat_items(c: Candidate, aims: Sequence[str]) -> list[str]:
    """The aimed threat items a move points at (FIX-1 C2: a sound move aims at these only)."""
    return [a for a in pointed_items(c, aims) if a.startswith("threat:")]


def choose(cands: Sequence[Candidate], probs: dict[str, float] | None, aims: Sequence[str], rng: random.Random, *,
           cutoff: float = CUTOFF, budget: float = BUDGET, cap: float = BLUNDER_CAP,
           sound_all: bool = SOUND_ALL_MOVES, own: str | None = None, point: bool = True,
           weights: dict[str, float] | None = None, legal: set[str] | None = None,
           chance_rate: float = CHANCE_RATE) -> Choice:
    """The coach's move. *probs*: Maia's (None: the Stockfish fallback, whose own move is *own*). *point* False: no
    aiming. *weights*: each aimed item's weight ("All your weak spots", ruling 1: its miss rate times its confidence,
    `aim_weights`); a pointed move counts its heaviest item's (default 1). *legal*: the position's legal moves (None:
    Maia's moves).

    In order: a sound move pointed at a threat item (within *budget*, plausible), as before but threats only; then (FIX-1 C2) with probability
    *chance_rate*, one of Maia's plausible mistakes that leaves him an aimed chance item ("how" "chance"); then (FIX-1
    C1) Maia's own sample over every legal move, no cap, its blunders included. The Stockfish fallback keeps its cap."""
    by = {c.move: c for c in cands}
    if not by:
        raise ValueError("no candidates")
    best = min(cands, key=lambda c: c.loss)
    if point:
        # FIX-1 C2: a sound move aims at threats only; chances for him come only through a plausible mistake, below
        q = [c for c in cands if c.loss <= budget and threat_items(c, aims)
             and ((probs or {}).get(c.move, 0.0) >= cutoff if probs is not None else c.top8)]
        if q:
            def wt(c: Candidate) -> float:
                return max((weights or {}).get(a, 1.0) for a in threat_items(c, aims))
            if probs is not None:
                m = _weighted(rng, {c.move: max(probs.get(c.move, 0.0), 1e-4) * wt(c) for c in q})
            else:
                m = min(q, key=lambda c: (-wt(c), c.loss, c.move)).move
            return Choice(m, threat_items(by[m], aims), by[m].loss, "pointed")
        if probs is not None and chance_rate > 0:
            ch = [c for c in cands if c.loss > budget and probs.get(c.move, 0.0) >= cutoff
                  and any(a.startswith("chance:") for a in pointed_items(c, aims))]
            if ch and rng.random() < chance_rate:
                def wc(c: Candidate) -> float:
                    return max((weights or {}).get(a, 1.0) for a in pointed_items(c, aims) if a.startswith("chance:"))
                m = _weighted(rng, {c.move: probs[c.move] * wc(c) for c in ch})
                items = [a for a in pointed_items(by[m], aims) if a.startswith("chance:")]
                return Choice(m, items, by[m].loss, "chance")
    if probs is not None:
        m = sample_plain(probs, legal if legal is not None else set(probs), rng)
        return Choice(m, [], by[m].loss if m in by else float("nan"), "maia")
    ok = allowed(cands, budget=budget, cap=cap, sound_all=sound_all)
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


@dataclass
class OwnBlunder:
    """FIX-1 C1: a move of the coach's own (not an aimed one) that lost more than OWN_BLUNDER. Never a moment: the end
    lists them apart. *took*: his reply was the punishing line's first move (*answer*, the engine's) or another costing
    him under PV_CONSISTENCY_MIN_CP centipawns (as a chance is judged)."""
    ply: int
    move: str
    san: str
    fen: str                          # the position after it (the user to move)
    loss: float
    answer: str | None                # the engine's best reply: the punishing line's first move
    cp_before: int | None = None      # the position's score for him before his reply (centipawns)
    reply: str | None = None
    took: bool | None = None          # None until judged

    def to_json(self) -> dict:
        return asdict(self)


def own_blunder(choice: Choice, cand: Candidate | None, ply: int, fen_after: str, san: str) -> OwnBlunder | None:
    """The coach's move as its own blunder, or None: an aimed move (pointed or a chance set up) never is."""
    if choice.items or cand is None or not (cand.loss > OWN_BLUNDER):
        return None
    return OwnBlunder(ply=ply, move=choice.move, san=san, fen=fen_after, loss=round(cand.loss, 4),
                      answer=cand.line[0] if cand.line else None, cp_before=-cand.cp if cand.cp is not None else None)


def judge_blunder(b: OwnBlunder, reply: str, cp_after: int | None) -> bool | None:
    """Did he take it? *cp_after*: the coach's score after his reply (its next search). None: not judged."""
    if b.answer and reply == b.answer:
        return True
    if b.cp_before is None or cp_after is None:
        return None
    return b.cp_before - (-cp_after) < C.PV_CONSISTENCY_MIN_CP


def blunder_line(blunders: Sequence[OwnBlunder]) -> str | None:
    """"The coach blundered N times. You took M." over the judged ones; None when it made none."""
    judged = [b for b in blunders if b.took is not None]
    if not judged:
        return None
    n, m = len(judged), sum(1 for b in judged if b.took)
    return f"The coach blundered {'once' if n == 1 else f'{n} times'}. You took {m}."


def answered(m: SparMoment, reply: str) -> bool:
    """FIX-1 B1 (APPROVED 2026-12-02): a threat answered by the moment's stored answer, or by taking the attacking piece
    (the line's first move's piece), is never "missed" (game 3761: 25.Qxf6 and 28.Rxe8+ were both)."""
    if m.answer and reply == m.answer:
        return True
    if not m.line:
        return False
    board = chess.Board(m.fen)
    mv = chess.Move.from_uci(reply)
    return mv in board.legal_moves and board.is_capture(mv) and mv.to_square == chess.Move.from_uci(m.line[0]).from_square


def judge(m: SparMoment, reply: str, next_line: Sequence[str] | None, cp_after: int | None) -> str | None:
    """Caught, missed or away, after the user's reply *reply*; *next_line*: the coach's best line in the position after
    it (its next search), *cp_after*: that position's score for the coach. None: not judged (no line to check against).

    FIX-1 B1: a threat answered (`answered`) is never missed; otherwise the coach's line is read from the position after
    his reply and its gain counted against the board before the reply, so a recapture of what his reply took is not a
    gain (25.Qxf6 Bxf6 is level, not the coach winning his queen)."""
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
    nf = CO.null_fen(m.fen)
    away = nf is not None and CO.moved_away(nf, m.line, reply)
    if answered(m, reply):
        return "away" if away else "caught"
    played = read_line(m.fen, [reply, *next_line], me, 1)
    if played.stopped_at == 0:
        return None
    if CO.proven(played) and (played.mate or net_gain(played) >= C.PV_MATERIAL_THETA):
        return "missed"
    if away:
        return "away"
    return "caught"


def net_gain(lr) -> float:
    """The coach's gain over a played line (his reply first), counted from the board before his reply: what his reply took
    is netted against what the coach's line takes back (FIX-1 B1)."""
    sign = 1.0 if lr.attacker == lr.pov else -1.0
    return (lr.settled_end - lr.balance_start) * sign


def rejudged(m: SparMoment) -> str | None:
    """A stored moment's outcome under FIX-1 B's rules, from the board alone (no engine): None when it is no moment (a
    trade offer); a threat answered (`answered`) is caught (or away); otherwise its stored outcome. Review's marks, Spar's
    game list and Practice's retirement read stored moments through it."""
    kind = m.item.partition(":")[0]
    if kind != "threat":
        return m.outcome
    if CO.is_trade_offer([m.theme], m.fen, m.line):
        return None
    if m.outcome == "missed" and m.reply and answered(m, m.reply):
        nf = CO.null_fen(m.fen)
        return "away" if nf is not None and CO.moved_away(nf, m.line, m.reply) else "caught"
    return m.outcome


def stored_moments(js: str | None) -> list[SparMoment]:
    """A Spar game's stored moments, judged again by `rejudged` (a trade offer dropped)."""
    import json
    out = []
    for d in json.loads(js or "[]"):
        m = SparMoment(**d)
        o = rejudged(m)
        if o is None:
            continue
        m.outcome = o
        out.append(m)
    return out


def summary_line(moments: Sequence[SparMoment]) -> str:
    """"The coach set up N moments. You caught M." over the judged ones; an *away* moment (the attacked piece moved
    away, ruling D9a) is neither, so it is not counted (as the coach's own counts leave it out)."""
    judged = [m for m in moments if m.outcome in ("caught", "missed")]
    n = len(judged)
    caught = sum(1 for m in judged if m.outcome == "caught")
    word = "moment" if n == 1 else "moments"
    return f"The coach set up {n} {word}. You caught {caught}."
