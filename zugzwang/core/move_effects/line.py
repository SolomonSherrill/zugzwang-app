"""The "what the move does" line of one move, from the stored analysis (EFFECTS-3 B). No engine.

`move_line` reads the board before the move, the move, the stored engine line after it (the next ply's stored best line: EVAL-0's
"stored_after" of a played move), the ply's phase (Lichess's divider), the square the previous move captured on, and whether the
ply's card says something (EFFECTS-1's F8). It returns the line without the move ("develops your knight"), or None.

Shown only in the phases that passed the markers' bar (SHOWN_PHASES; EVAL.md "EFFECTS-3", C): the opening passed in EFFECTS-2B, the
middlegame (28 of 30 true) and the endgame (29 of 30) in EFFECTS-3 C (review/scratch/effects3/phases.out).
"""
from __future__ import annotations

import re

import chess

from zugzwang.core.move_effects import effects as EF
from zugzwang.core.move_effects import fixes as X

#: the phases the line is shown in (EFFECTS-2B: the opening; EFFECTS-3 C: the later phases that pass 0.90 on true)
SHOWN_PHASES = frozenset({"opening", "middlegame", "endgame"})


def move_effects_rows(fen: str, uci: str, after: list[str], phase: str | None, prev_capture_on: str | None = None,
                      card_says: bool = False, switches=EF.APP, owed: float | None = None, best: bool = False,
                      mates: bool = False) -> list[dict]:
    """The move's effects (EFFECTS-2's, with B's wording and the app's switches), each with the hand order's size (size2)."""
    b = chess.Board(fen)
    y = chess.Move.from_uci(uci)
    if y not in b.legal_moves:
        return []
    after = list(after or [])
    p0 = X.baseline(b, y)
    a = b.copy(stack=False)
    a.push(y)
    facts = X.move_facts(b, y, after)
    cands = {"P0": X.candidates(b, y, after, X.C_ALL), "P": X.candidates(b, y, after, X.C_ALL - {"F2"})}
    mover_white = b.turn == chess.WHITE
    old = [e for e in X.filter_effects(cands["P0"], facts, lambda: (b, y, p0, a), after, card_says, mover_white, X.C_ALL)
           if e["lasting"]]
    it = {"fen": fen, "uci": uci, "stored_after": after, "phase": phase, "owed": owed, "best": best, "mates": mates}
    effs = EF.move_effects(it, old, facts, prev_capture_on, switches)
    moved = b.piece_type_at(y.from_square)
    return [{**e, "size2": EF.size_of(e, cands, mover_white, moved)} for e in effs]


def move_line(fen: str, uci: str, after: list[str], phase: str | None, prev_capture_on: str | None = None,
              card_says: bool = False, switches=EF.APP, owed: float | None = None, best: bool = False,
              mates: bool = False) -> str | None:
    """The line as Review shows it after the move's name ("develops your knight"), or None when the move has no effect to say.
    The phase gate is the caller's (`shown_in`)."""
    rows = move_effects_rows(fen, uci, after, phase, prev_capture_on, card_says, switches, owed, best, mates)
    if not rows:
        return None
    inc, _ = EF.hand(rows)
    return EF.say([rows[k] for k in inc]) or None


#: the line's person words: "your" and "you" are the mover's, "their" and "them" the other side's
_PERSON = re.compile(r"\b(you|your|yours|they|them|their|theirs)\b")


def voiced(text: str | None, fen: str, player_color: str | None) -> str | None:
    """The line in the cards' voice (`explain_text.voice_for`): second person on the user's own moves (and with no game:
    *player_color* None), the sides' names otherwise ("develops Black's knight", "gives White a passed pawn"), on both sides of a
    game whose side is unknown (`UNKNOWN_SIDE`). Visual-check, EFFECTS-3 D: "11. Re1 develops your knight" on the opponent's move."""
    if not text or player_color is None:
        return text
    mover = "white" if fen.split(" ")[1] == "w" else "black"
    if player_color == mover:
        return text
    me, they = ("White", "Black") if mover == "white" else ("Black", "White")
    names = {"you": me, "your": f"{me}'s", "yours": f"{me}'s", "they": they, "them": they, "their": f"{they}'s",
             "theirs": f"{they}'s"}
    return _PERSON.sub(lambda m: names[m.group(1)], text)


def shown_in(phase: str | None) -> bool:
    return phase in SHOWN_PHASES


#: FIX-2 B (owner, 2026-12-06: "if a move is a mistake, we shouldn't be praising it"; EVAL.md "FIX-2"): the labels the line is
#: not shown on, until COST-2's good-and-bad form ships. Miss goes with mistake and blunder, as the app ranks it everywhere it
#: groups the bad moves (`patterns.SERIOUS`, `review_extras.ERROR_CLASSES`); inaccuracies keep the line.
HIDDEN_LABELS = frozenset({"mistake", "miss", "blunder"})


def shown_for(label: str | None) -> bool:
    """Whether a move with this label may carry the line (FIX-2 B)."""
    return label not in HIDDEN_LABELS


def stored_after(by_ply: dict, ply: int, final_lines: list | None) -> list[str]:
    """The stored line after the played move at *ply*: ply + 1's stored best line, else the run's final line (EVAL-0's)."""
    nxt = by_ply.get(ply + 1)
    if nxt is not None:
        return (nxt.pv_uci or "").split()
    if final_lines:
        u = final_lines[0].get("uci") if isinstance(final_lines[0], dict) else None
        return list(u) if isinstance(u, list) else (u.split() if u else [])
    return []


def prev_capture_on(by_ply: dict, ply: int) -> str | None:
    """The square the move before *ply* captured on, or None."""
    prev = by_ply.get(ply - 1)
    if prev is None or not prev.played_uci:
        return None
    pb = chess.Board(prev.fen_before)
    pm = chess.Move.from_uci(prev.played_uci)
    return chess.square_name(pm.to_square) if pb.is_capture(pm) else None


def owed(by_ply: dict, ply: int) -> float:
    """EXPLAIN-FIX (round 1 of the markers): how many pawns' worth the captures just before *ply* cost its mover (0 when none did):
    `claim_truth.base_before` less the balance now. A capture that only wins that back wins nothing."""
    from zugzwang.core import claim_truth as T
    m = by_ply[ply]
    b = chess.Board(m.fen_before)
    rows = {p: {"fen_before": r.fen_before, "played_uci": r.played_uci} for p, r in by_ply.items() if ply - 12 < p < ply}
    return T.base_before(rows, ply, b, chess.Move.from_uci(m.played_uci)) - T.balance(b, b.turn)


def game_line(by_ply: dict, ply: int, final_lines: list | None, card: dict | None, player_color: str | None = None,
              silenced: bool = False) -> str | None:
    """The line of the played move at *ply* in a stored run (by_ply: ply -> MoveAnalysis), as Review and Analysis show it:
    None on a book move, a move labelled mistake, miss or blunder (FIX-2 B), a move with no stored line after it, and in a phase the line is not shown in (Lichess's divider over
    the run's boards). *card*: the ply's card (`card.build_card`'s), for F8. *player_color*: the game's side, for the voice
    (`voiced`). *silenced*: EXPLAIN-FIX silenced the card's sentence (`compose`'s notes): the line is what it was beside it ("saves your
    queen" is held back where the card said the queen falls, and stays so)."""
    from zugzwang.core.review_extras import phase_of_plies
    m = by_ply.get(ply)
    if m is None or m.is_book or not m.played_uci or not shown_for(m.classification):
        return None
    after = stored_after(by_ply, ply, final_lines)
    if not after:
        return None
    plies = sorted(by_ply)
    phase = phase_of_plies([by_ply[p].fen_before for p in plies])[plies.index(ply)]
    if not shown_in(phase):
        return None
    card_says = silenced or (bool(card) and card.get("sentence") is not None)
    return voiced(move_line(m.fen_before, m.played_uci, after, phase, prev_capture_on(by_ply, ply), card_says,
                            owed=owed(by_ply, ply), best=m.played_uci == m.best_uci,
                            mates=(m.score_after_mate or 0) > 0), m.fen_before,
                  player_color)
