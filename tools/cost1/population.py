"""COST-1: his moves, the three kinds and their lines (EXPLANATIONS.md "COST-1", P1-P4). No engine.

A game is `tools/why0/common.Game` (the stored rows as the app reads them, the run's event record, the phases). Today's card is
`card.build_card` as `rpc_explain_move` calls it (P2, the call in `tools/effects1/cards.py`).
"""
from __future__ import annotations

import re

import chess

from tools.cost1 import common as C  # noqa: F401  (puts the repository on the path)
from tools.cost1 import events as EV

MISTAKES = frozenset({"mistake", "blunder"})
GOOD = frozenset({"best", "excellent", "great", "brilliant"})
NOT_PUNISHED = frozenset({"inaccuracy", "miss", "mistake", "blunder"})
CLIP = 10.0

_VALUES = {"pawn": 1, "knight": 3, "bishop": 3, "rook": 5, "queen": 9}
_NUM = {"a": 1, "an": 1, "the": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8}
_PIECES = re.compile(r"\b(?:(a|an|the|one|two|three|four|five|six|seven|eight|\d+)\s+)?(pawn|knight|bishop|rook|queen)s?\b")


def today(g, rows: dict, m) -> tuple[str | None, str | None]:
    """P2: today's card for the ply: (sentence, source), or (None, None)."""
    from zugzwang.core.brilliant_backfill import only_move_sentence
    from zugzwang.core.card import build_card
    from zugzwang.core.compose import explain_ply_full
    from zugzwang.core.explain_text import UNKNOWN_SIDE
    colour = "white" if chess.Board(m.fen_before).turn else "black"
    side = g.player or UNKNOWN_SIDE
    full = explain_ply_full(rows, m.ply, side, final_lines=g.final_lines)
    card = build_card(rows, m.ply, side, full, depth=g.depth, final_lines=g.final_lines, extra=only_move_sentence(m),
                      record=g.record_for(colour))
    if not card:
        return None, None
    return card.get("sentence"), card.get("source")


def _pawns(cp, mate) -> float | None:
    if mate is not None:
        return CLIP if mate > 0 else -CLIP
    if cp is None:
        return None
    return max(-CLIP, min(CLIP, cp / 100.0))


def drop_pawns(m) -> float | None:
    """P3: the stored score before the move minus after it, the mover's view, in pawns, each clipped to +-10 (a mate +-10)."""
    a, b = _pawns(m.score_before_cp, m.score_before_mate), _pawns(m.score_after_cp, m.score_after_mate)
    return None if a is None or b is None else a - b


def named_amount(sentence: str | None) -> float | None:
    """P3: the sum of the values of the pieces the sentence names ("the exchange" 2, a number word multiplies); None for a
    sentence that names mate (never under-explained)."""
    if not sentence:
        return 0.0
    s = sentence.lower()
    if EV.names_mate(s):
        return None
    total = 2.0 * s.count("the exchange")
    for num, word in _PIECES.findall(s):
        n = int(num) if num.isdigit() else _NUM.get(num, 1)
        total += n * _VALUES[word]
    return total


def under_explained(sentence: str | None, drop: float | None) -> bool:
    amt = named_amount(sentence)
    return bool(sentence) and amt is not None and drop is not None and amt < drop / 2.0


def _pv(row) -> list[str]:
    pv = row.get("pv_uci") or ""
    return pv.split() if isinstance(pv, str) else list(pv)


def _final(g) -> list[str]:
    if not g.final_lines:
        return []
    u = g.final_lines[0].get("uci")
    return list(u) if isinstance(u, list) else (u.split() if u else [])


def reply_line(g, rows: dict, ply: int) -> list[str]:
    """Ply N+1's stored best line; the run's final line after the game's last ply."""
    nxt = rows.get(ply + 1)
    return _pv(nxt) if nxt is not None else _final(g)


def lines_for(g, rows: dict, m) -> dict[str, EV.Line]:
    """P4: the lines of the ply, by role: "punish" (the opponent's), "missed" (the stored best line, its first move not the
    move played), "own" (the line of the move played, his)."""
    mover = chess.Board(m.fen_before).turn
    row = rows[m.ply]
    out: dict[str, EV.Line] = {}
    out["punish"] = EV.make_line(m.fen_before, [m.played_uci, *reply_line(g, rows, m.ply)], not mover)
    pv = _pv(row)
    if pv and pv[0] != m.played_uci and pv[0] == m.best_uci:
        out["missed"] = EV.make_line(m.fen_before, pv, mover)
    own = pv if pv and pv[0] == m.played_uci else [m.played_uci, *reply_line(g, rows, m.ply)]
    out["own"] = EV.make_line(m.fen_before, own, mover)
    return out


def his_plies(g) -> list[dict]:
    """P1/P3: his moves (the game's colour, not book) with the kinds each may be in. M and C are decided here; G needs the
    events (P3: an event today's card does not name)."""
    if g.player not in ("white", "black"):
        return []
    want = chess.WHITE if g.player == "white" else chess.BLACK
    phases = g.phases()
    out = []
    for i, m in enumerate(g.plies):
        if m.is_book or not m.played_uci or chess.Board(m.fen_before).turn != want:
            continue
        prev = g.plies[i - 1] if i > 0 else None
        prev_label = prev.classification if prev is not None else None
        kinds = []
        if m.classification in MISTAKES:
            kinds.append("M")
        if prev_label in MISTAKES and m.classification in NOT_PUNISHED:
            kinds.append("C")
        if m.classification in GOOD:
            kinds.append("G")
        if not kinds:
            continue
        out.append({"key": g.key, "ply": m.ply, "i": i, "phase": phases[i], "half": C.half(g.key), "label": m.classification,
                    "prev_label": prev_label, "prev_uci": prev.played_uci if prev is not None else None,
                    "prev_fen": prev.fen_before if prev is not None else None, "kinds": kinds})
    return out
