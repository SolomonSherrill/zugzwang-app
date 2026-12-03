"""COACH-3 D/E: one game against Spar's coach or Play's Humanlike opponent: its setup, the move job the engine thread
runs, and the end (the moments, the strength line). The sidecar holds one OpponentGame while such a game runs
(`sidecar/main.py`, "Spar and Humanlike"); the choices are `spar.py`'s, the strength `spar_strength.py`'s.

Who plays: Maia (`zugzwang.maia.choice`) when its model is installed and can run; else Stockfish (spar.py's fallback),
with the reason said on screen. The coach points at the aimed items (`spar.choose`) and otherwise plays Maia's own sample,
blunders included (FIX-1 C1), listed apart at the end; the Humanlike opponent samples Maia plainly (the spec, E: no cap;
without Maia, Stockfish's fallback as the coach's). Both take a person's time over a move (FIX-1 C3, core/movetime.py).
The opponent's Maia rating is its label; the user's side gets his Lichess-scale level (Maia's "opponent" rating).
"""
from __future__ import annotations

import os
import random
from dataclasses import dataclass, field
from typing import Callable, Sequence

import chess
import chess.engine

from zugzwang.core import spar as S
from zugzwang.core import spar_strength as ST

#: Stockfish's UCI_Elo range (Stockfish 18)
UCI_ELO_MIN, UCI_ELO_MAX = 1320, 3190
#: what each opponent is called: in the strips ("Coach ≈1200"), the PGN, the draw message
NAMES = {"coach": "Coach", "humanlike": "Humanlike"}
DRAW_NAMES = {"coach": "The coach", "humanlike": "Humanlike"}


@dataclass
class OpponentGame:
    opponent: str                       # "coach" | "humanlike"
    engine: str                         # "maia" | "stockfish"
    model: str | None
    reason: str | None                  # why Stockfish plays (None with Maia)
    option: str                         # "stronger" | "equal" | "rating"
    plan: dict                          # spar_strength.plan's, or the set rating's
    level: ST.Level                     # the user's
    speed: str
    aim: str = "all"                    # "all" | a Focus item
    aims: list[str] = field(default_factory=list)
    weights: dict[str, float] = field(default_factory=dict)   # each aimed item's (spar.aim_weights); empty: all 1
    moments: list[S.SparMoment] = field(default_factory=list)
    pending: S.SparMoment | None = None
    blunders: list[S.OwnBlunder] = field(default_factory=list)          # FIX-1 C1: its own, judged
    pending_blunder: S.OwnBlunder | None = None
    ready: dict | None = None                         # FIX-1 C: the coach's search while it thinks (sidecar's _spar_think)
    rng: random.Random = field(default_factory=lambda: random.Random(int.from_bytes(os.urandom(8), "big")))

    @property
    def point(self) -> bool:
        return self.opponent == "coach"

    @property
    def label(self) -> int:
        return int(self.plan["label"])

    @property
    def target(self) -> int:
        return int(self.plan["target"])

    def strip(self) -> str:
        """The opponent's strip: "Coach ≈1190"; a set rating is Maia's setting, said so."""
        if self.option == "rating":
            return f"{NAMES[self.opponent]} · Maia {self.label}"
        return f"{NAMES[self.opponent]} ≈{self.plan['shown']}"


def set_rating_plan(rating: int, level: ST.Level) -> dict:
    """Play's "Set a rating" (labelled as Maia's setting): the label is the rating, to the nearest 100."""
    label = ST.label_clamp(rating)
    return {"target": int(ST.ANCHOR_A + ST.ANCHOR_B * label), "label": label, "shown": None, "delta": 0, "since": 0,
            "games": 0, "lastMove": 0}


def move_job(og: OpponentGame, fen: str, start_fen: str | None, ucis: Sequence[str], user_white: bool,
             predict: Callable[..., list[dict]] | None) -> Callable[[chess.engine.SimpleEngine], dict]:
    """What the engine thread runs for the opponent's move: Maia's probabilities (when it plays), the engine's checks,
    the choice. Reads only what it is given (no shared state is changed but the game's rng)."""
    aims = list(og.aims)
    weights = dict(og.weights)
    label, him, target = og.label, og.level.lichess, og.target
    use_maia = og.engine == "maia" and predict is not None
    model = og.model
    point = og.point
    rng = og.rng
    moves = list(ucis)

    def job(engine: chess.engine.SimpleEngine) -> dict:
        board = chess.Board(fen)
        probs = None
        maia_error = None
        if use_maia:
            try:
                r = predict(model=model, start_fen=start_fen, moves=moves,
                            white_elo=him if user_white else label, black_elo=label if user_white else him)
                probs = {u: float(p) for u, p in r[0]["moves"]}
            except Exception as exc:          # the model gone mid-game: this move is Stockfish's, said in the log
                maia_error = str(exc)
        engine.configure({"UCI_LimitStrength": False})
        cands = S.examine(engine, board, probs, check=None if point else (lambda c: False))
        own = None
        if probs is None:
            engine.configure({"UCI_LimitStrength": True,
                              "UCI_Elo": max(UCI_ELO_MIN, min(UCI_ELO_MAX, int(target)))})
            played = engine.play(board, chess.engine.Limit(time=S.FALLBACK_MS / 1000))
            engine.configure({"UCI_LimitStrength": False})
            own = played.move.uci() if played.move is not None else None
            if own is not None and own not in {c.move for c in cands}:
                S.searched(engine, board, cands, own)
        by = {c.move: c for c in cands}
        legal = {m.uci() for m in board.legal_moves}
        if probs is not None and not point:
            # Humanlike: Maia's own sample over every legal move, mistakes included (no cap, no filter)
            move = S.sample_plain(probs, legal, rng)
            choice = S.Choice(move=move, items=[], loss=by[move].loss if move in by else float("nan"), how="maia")
        else:
            choice = S.choose(cands, probs, aims, rng, own=own, point=point, weights=weights, legal=legal)
        best = min(cands, key=lambda c: c.loss)
        if choice.move not in by and point:
            # FIX-1 C1: Maia's sample outside the moves searched (under the cut-off): searched, so its loss and the
            # punishing line are known (its own blunder, judged)
            c = S.searched(engine, board, cands, choice.move)
            if c is not None:
                by[c.move] = c
                choice.loss = c.loss
        top = max(probs.values()) if probs else None
        return {"choice": choice, "cand": by.get(choice.move), "best": best, "fen": fen, "maiaError": maia_error,
                "engine": "maia" if probs is not None else "stockfish", "top": top}

    return job


def score_of(result: str, user_white: bool) -> float | None:
    """The user's score from a PGN result: 1, ½, 0; None for an unfinished one."""
    if result == "1/2-1/2":
        return 0.5
    if result in ("1-0", "0-1"):
        return 1.0 if (result == "1-0") == user_white else 0.0
    return None


def strength_line(og: OpponentGame, after: dict) -> str:
    """The end's strength line: "The coach stays ≈N: it moves after a few games.", or what changed."""
    who = DRAW_NAMES[og.opponent]
    if og.option == "rating":
        return f"{who} plays at Maia's {og.label} setting."
    moved = after.get("lastMove", 0)
    if moved > 0:
        return f"{who} moves up to ≈{after['shown']}."
    if moved < 0:
        return f"{who} moves down to ≈{after['shown']}."
    if after.get("since", 0) < ST.MIN_GAMES:
        return f"{who} stays ≈{after['shown']}: it moves after a few games."
    return f"{who} stays ≈{after['shown']}."


PIECE_NAMES = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop", chess.ROOK: "rook",
               chess.QUEEN: "queen", chess.KING: "king"}


def describe(m: S.SparMoment) -> str:
    """The moment in a few words, as C3Over draws them: "a loose knight on g5", "a mate-in-one threat"."""
    from zugzwang.core import coach as CO
    kind = m.item.partition(":")[0]
    if m.theme == "hangingPiece" and m.line:
        sq = chess.Move.from_uci(m.line[0]).to_square
        p = chess.Board(m.fen).piece_at(sq)
        if p is not None:
            where = f"a loose {PIECE_NAMES[p.piece_type]} on {chess.square_name(sq)}"
            return where if kind == "threat" else where + " to take"
    if m.theme == "mateIn1":
        return "a mate-in-one threat"
    if m.theme == "mateIn2":
        return "a mate-in-two threat"
    return "a " + CO.theme_name(kind, m.theme).lower()


def moment_json(m: S.SparMoment) -> dict:
    """A moment as the end panel and the report read it: its fields, the theme's name, the move numbered ("14... Nd4")."""
    from zugzwang.core import coach as CO
    kind = m.item.partition(":")[0]
    d = m.to_json()
    d["name"] = CO.theme_name(kind, m.theme)
    d["label"] = CO.move_label(m.fen_before, m.move) if m.fen_before else m.san
    d["moveNumber"] = chess.Board(m.fen_before).fullmove_number if m.fen_before else None
    d["what"] = describe(m)
    return d
