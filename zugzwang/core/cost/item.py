"""COST-3 B: one stored move read for the app (EXPLANATIONS.md "COST-3"). No engine here: the two reads come in as callbacks.

COST-2's `run.py` built an item per move from the copy of his database; this builds the same item from the rows the sidecar loads
(`rpc_explain_move`'s by_ply: ply -> MoveAnalysis, the run's final lines, the game's side, today's card sentence), for the sets that met
the markers' bar (COST-2 round 2, his read 18 of 20 ok):

- **M**, his mistake (mistake or blunder) with no card or an under-explained one (COST-1's P3), in the **opening or the endgame** by
  Lichess's divider (`review_extras.phase_of_plies`): the punishment's and the missed line's sentences, after today's card;
- **L**, his bad move (inaccuracy, mistake, miss or blunder): the good-and-bad line ("develops your knight, but lets them win …").

COST-4 (EXPLANATIONS.md "COST-4 E"): the sets that met COST-4's bars on the markers' fresh sample (0.90 true, 0.80 the real reason),
with COST-4's rules (`reason.sentences`):

- **G**, his good move (best, excellent, great or brilliant) in every phase: the tactic it plays, against the second-best stored line
  ("; the next best, …, wins nothing");
- **C**, his missed chance (their move before it a mistake or blunder, his not the best) in every phase, where M is not in the move's
  sets (an opening or endgame mistake with no card or an under-explained one keeps M, even where M's sentence is silent): their
  mistake and the punishment's first move and tactic.

Middlegame mistakes say nothing here (COST-2 and COST-4: below the bar). His moves only (the game's side); a game whose side is unknown
says nothing.

The reads (COST-2's Q3 and Q7): `needs_end` names the boards whose depth-18 end read an event needs, `needs_stable` the lines whose
depth-22 stable read a forecast needs; `say` makes the texts with what has been filled in. Without a read a claim that needs it is not
said (`events1.holds` with no score), so a text made before its reads says less, never more.
"""
from __future__ import annotations

import re

import chess

from zugzwang.core.cost import cards as CA
from zugzwang.core.cost import events as EV
from zugzwang.core.cost import events1 as EV1

MISTAKES = frozenset({"mistake", "blunder"})
GOOD = frozenset({"best", "excellent", "great", "brilliant"})
BAD = frozenset({"inaccuracy", "mistake", "miss", "blunder"})
#: COST-3: the phases whose mistakes met the bar on COST-2's fresh sample (opening 37/40, endgame 38/40; the middlegame 35/40 did not)
M_PHASES = frozenset({"opening", "endgame"})
#: COST-4: the sets with COST-4's rules that met its bars (G 30/30 the real reason, C 27/30; M middlegame 31/40 did not).
#: UX-2 D (2026-12-09): emptied: his read missed both bars (13/20 ok, 13/20 better), so G and C are off in dev builds too
#: until a round passes his read (DESIGN.md "UX-2"). Put {"G", "C"} back to turn them on.
COST4_SETS = frozenset()
#: a mate for the line's side as an end read stores it (`end_score`: X's view, 1e9)
MATE_READ = 1e9
#: COST-1's P3: a score clipped to +-10 pawns (a mate +-10)
CLIP = 10.0

_VALUES = {"pawn": 1, "knight": 3, "bishop": 3, "rook": 5, "queen": 9}
_NUM = {"a": 1, "an": 1, "the": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8}
_PIECES = re.compile(r"\b(?:(a|an|the|one|two|three|four|five|six|seven|eight|\d+)\s+)?(pawn|knight|bishop|rook|queen)s?\b")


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
    """P3: the sum of the values of the pieces the sentence names ("the exchange" 2, a number word multiplies); None for a sentence
    that names mate (never under-explained)."""
    if not sentence:
        return 0.0
    s = sentence.lower()
    if EV1.names_mate(s):
        return None
    total = 2.0 * s.count("the exchange")
    for num, word in _PIECES.findall(s):
        n = int(num) if num.isdigit() else _NUM.get(num, 1)
        total += n * _VALUES[word]
    return total


def under_explained(sentence: str | None, drop: float | None) -> bool:
    amt = named_amount(sentence)
    return bool(sentence) and amt is not None and drop is not None and amt < drop / 2.0


def lines_for(fen: str, played: str, best: str | None, pv: list[str], after: list[str], own: bool = False) -> dict[str, EV1.Line]:
    """COST-1's P4: the punishment (his move, then the stored line after it; X the opponent) and the missed line (the stored best line,
    its first move not the move played and the stored best move; X him); with *own* (COST-4's G), the move's own line (the stored best
    line where it starts with the move played, else the move and the stored line after it; X him)."""
    mover = chess.Board(fen).turn
    out = {"punish": EV1.make_line(fen, [played, *after], not mover)}
    if pv and pv[0] != played and pv[0] == best:
        out["missed"] = EV1.make_line(fen, pv, mover)
    if own:
        out["own"] = EV1.make_line(fen, pv if pv and pv[0] == played else [played, *after], mover)
    return out


def second_line(lines: list | None, played: str, fen: str, colour: str) -> dict | None:
    """COST-4's V3.3 (`tools/cost4/build.py`): the first stored line (the analysis's MultiPV before the move) whose first move is not the
    move played; its score the side to move's (his)."""
    for ln in lines or []:
        u = ln.get("uci") or []
        if u and u[0] != played:
            return {"root": fen, "ucis": list(u), "x": colour, "cp": ln.get("cp"), "mate": ln.get("mate")}
    return None


def read_item(by_ply: dict, ply: int, final_lines: list | None, player_color: str | None, today: str | None) -> dict | None:
    """The move at *ply* as COST-2's run.py made its item (no reads yet), with `sets`: "M", "L", "C" and/or "G", the sets the app shows
    for it; None where it is in none (not his move, a book move, a good move with no second stored line, …)."""
    from zugzwang.core.move_effects import line as ML
    from zugzwang.core.review_extras import phase_of_plies
    m = by_ply.get(ply)
    if m is None or m.is_book or not m.played_uci:
        return None
    mover = "white" if chess.Board(m.fen_before).turn == chess.WHITE else "black"
    if player_color != mover:
        return None
    label = m.classification
    prev = by_ply.get(ply - 1)
    prev_label = prev.classification if prev is not None else None
    kinds = []
    if label in MISTAKES:
        kinds.append("M")
    if prev_label in MISTAKES and label in BAD:
        kinds.append("C")
    if label in GOOD:
        kinds.append("G")
    if label in BAD:
        kinds.append("L")
    if "M" not in kinds and "L" not in kinds and not (COST4_SETS & set(kinds)):
        return None
    plies = sorted(by_ply)
    phase = phase_of_plies([by_ply[p].fen_before for p in plies])[plies.index(ply)]
    drop = drop_pawns(m)
    it: dict = {"ply": ply, "phase": phase, "label": label, "colour": mover, "prev_label": prev_label,
                "prev_uci": prev.played_uci if prev is not None else None,
                "prev_fen": prev.fen_before if prev is not None else None, "kinds": kinds, "today": today, "drop": drop,
                "fen": m.fen_before, "uci": m.played_uci, "best_uci": m.best_uci,
                "score_before": [m.score_before_cp, m.score_before_mate], "score_after": [m.score_after_cp, m.score_after_mate]}
    sets = []
    if "M" in kinds:
        it["m_kind"] = "no_card" if not today else ("under" if under_explained(today, drop) else "explained")
        if it["m_kind"] != "explained" and phase in M_PHASES:
            sets.append("M")
    after = ML.stored_after(by_ply, ply, final_lines)
    if "L" in kinds:
        eff = None
        if after and ML.shown_in(phase):
            eff = ML.voiced(ML.move_line(m.fen_before, m.played_uci, after, phase, ML.prev_capture_on(by_ply, ply),
                                         today is not None), m.fen_before, player_color)
        it["effect"] = eff
        sets.append("L")
    if "C" in kinds and "C" in COST4_SETS and "M" not in sets:
        sets.append("C")
    if "G" in kinds and "G" in COST4_SETS:
        it["second"] = second_line(getattr(m, "lines", None), m.played_uci, m.fen_before, mover)
        if it["second"] is not None:
            sets.append("G")
    if not sets:
        return None
    it["sets"] = sets
    it["lines"] = {}
    # the lines its sets read (COST-4: a good move alone reads its own line only, so the cost engine searches no more than it needs)
    roles = ({"punish", "missed"} if {"M", "L", "C"} & set(sets) else set()) | ({"own"} if "G" in sets else set())
    for role, ln in lines_for(m.fen_before, m.played_uci, m.best_uci, (m.pv_uci or "").split(), after, "G" in sets).items():
        if role not in roles:
            continue
        it["lines"][role] = {"root": ln.root_fen, "ucis": [mv.uci() for mv in ln.moves], "x": "white" if ln.x else "black",
                             "sc": None, "sc_how": None, "stable": None}
    return it


def line_item(fen: str, uci: str, label: str | None, before_lines: list[dict] | None, after_lines: list[dict] | None,
              phase: str | None, prev_capture_on: str | None = None) -> dict | None:
    """COST-3 C: Analysis's move as an L item (the good-and-bad line under its move; Analysis has no card, so no M): its depth-14
    searches stand in for the stored rows (the position before the move: its top line the missed line, its score the score before; the
    position after it: its top line the punishment, its score, negated, the score after). The line's voice is the mover's (Analysis's
    line is second person, as `label_runner` says it). None where the label is not a bad one or a search is missing."""
    from zugzwang.core.move_effects import line as ML
    if label not in BAD or not before_lines or not after_lines:
        return None
    b = chess.Board(fen)
    mover = "white" if b.turn == chess.WHITE else "black"
    top, nxt = before_lines[0], after_lines[0]
    pv = list(top.get("uci") or [])
    after = list(nxt.get("uci") or [])
    if not after:
        return None
    eff = None
    if ML.shown_in(phase):
        eff = ML.move_line(fen, uci, after, phase, prev_capture_on, False)
    neg = (lambda v: None if v is None else -v)
    it: dict = {"ply": None, "phase": phase, "label": label, "colour": mover, "prev_label": None, "prev_uci": None, "prev_fen": None,
                "kinds": ["L"], "today": None, "drop": None, "fen": fen, "uci": uci, "best_uci": pv[0] if pv else None,
                "score_before": [top.get("cp"), top.get("mate")], "score_after": [neg(nxt.get("cp")), neg(nxt.get("mate"))],
                "effect": eff, "sets": ["L"], "lines": {}}
    for role, ln in lines_for(fen, uci, pv[0] if pv else None, pv, after).items():
        it["lines"][role] = {"root": ln.root_fen, "ucis": [mv.uci() for mv in ln.moves], "x": "white" if ln.x else "black",
                             "sc": None, "sc_how": None, "stable": None}
    return it


def body(line: str | None, fen: str, uci: str) -> str | None:
    """The line without the move's name and its full stop, as Analysis puts it after the move ("13. Nc4 " + body + ".")."""
    if not line:
        return None
    from zugzwang.core.cost import cards1 as CA1
    head = CA1.move_label(fen, uci)
    out = line[len(head):].strip() if line.startswith(head) else line
    return out[:-1] if out.endswith(".") else out


def _line(lj: dict) -> EV1.Line:
    return EV1.make_line(lj["root"], lj["ucis"], lj["x"] == "white")


def could_say(it: dict) -> bool:
    """COST-4 E (decided, for the owner to confirm): a good move alone (G, no other set) is read only where its sentence could be said:
    with every missing end read taken at its best for the line's side (a mate, or +10 pawns), COST-4's rules still say something. Most good moves
    say nothing (0.3% of his are said), and a read cannot make a silent one speak (a better read only makes more claims hold), so the
    cost engine is spared their searches."""
    if set(it.get("sets") or ()) != {"G"}:
        return True
    from zugzwang.core.cost import reason as RS
    for v in (MATE_READ, CLIP):          # a mate for the line's side (as the reads store one), then +10 pawns
        best = dict(it)
        best["lines"] = {r: (dict(lj, sc=v, sc_how="best case") if lj.get("sc_how") is None else lj) for r, lj in it["lines"].items()}
        if RS.sentences(best, "G"):
            return True
    return False


def needs_end(it: dict) -> dict[str, chess.Board]:
    """The lines (by role) whose whole line's end read (COST-1's P6, depth 18) an event needs and that have none: their end boards."""
    out = {}
    if not could_say(it):
        return out
    for role, lj in it["lines"].items():
        if not lj["ucis"] or lj.get("sc_how") is not None:
            continue
        ln = _line(lj)
        c, _f = EV.cut(ln)
        if EV.needs_read(ln, EV.cut_line(ln, c)):
            out[role] = ln.end
    return out


def needs_stable(it: dict) -> dict[str, chess.Board]:
    """The lines (by role) whose stable read (CHECK-2's, depth 22) Q7's forecast needs and that have none: their end boards. Read only
    after the end reads are in (a forecast is the case where no event is said)."""
    out = {}
    R = CA.reads(it, EV.ALL)
    for role, lj in it["lines"].items():
        if not lj["ucis"] or lj.get("stable") is not None:
            continue
        for k in ("M", "L"):
            if k in it["sets"] and CA.analyse({**it, "_kind": k}, role, R, EV.ALL).get("needs_stable"):
                out[role] = _line(lj).end
                break
    return out


def x_view(board: chess.Board, x: bool, cp, mate) -> float | None:
    """A search's score (the side to move's view) as X's, in pawns; +-1e9 for a mate (as run.py stored it)."""
    if mate is not None:
        v = 1e9 if mate > 0 else -1e9
    elif cp is None:
        return None
    else:
        v = cp / 100.0
    return v if board.turn == x else -v


def end_score(board: chess.Board, x: bool, search) -> tuple[float | None, str]:
    """run.py's end_sc: a mate or stalemate on the board is read off it; else *search*(board) -> (cp, mate)."""
    if board.is_checkmate():
        return (-1e9 if board.turn == x else 1e9), "board"
    if board.is_stalemate():
        return 0.0, "board"
    cp, mate = search(board)
    return x_view(board, x, cp, mate), "search"


def fill(it: dict, end_search=None, stable_search=None) -> dict:
    """The reads the item needs, made with the searches given (board -> (cp, mate), the side to move's view); a search not given is
    not made. Returns the item."""
    if end_search is not None:
        for role, b in needs_end(it).items():
            lj = it["lines"][role]
            lj["sc"], lj["sc_how"] = end_score(b, lj["x"] == "white", end_search)
    if stable_search is not None:
        for role, b in needs_stable(it).items():
            lj = it["lines"][role]
            lj["stable"], _ = end_score(b, lj["x"] == "white", stable_search)
    return it


def pending(it: dict) -> bool:
    """A read the texts need is still missing."""
    return bool(needs_end(it)) or bool(needs_stable(it))


def say(it: dict) -> dict:
    """The texts, with the reads filled in so far: "sentence", the M sentences that follow today's card, or COST-4's C or G sentence
    (None where none); "line",
    the good-and-bad line with the move's name first and a full stop (None where no cost is found); "form", the line's Q10 form."""
    R = CA.reads(it, EV.ALL)
    sentence = None
    if "M" in it["sets"]:
        new = CA.new_sentences(it, "M", EV.ALL, R)
        sentence = " ".join(new) if new else None
    line, form = (None, None)
    if "L" in it["sets"] and it.get("today") and EV1.names_mate(it["today"]):
        # COST-3 C (decided, for the owner to confirm): today's card names a mate ("This allows mate in 6."); the line read without it
        # named material on the way ("… but lets them win a queen and a knight"): the mate is the cost and the card says it
        form = "no cost (today's card names a mate)"
    elif "L" in it["sets"]:
        line, form = CA.good_bad(it, EV.ALL, R)
        line = line + "." if line else None
        if sentence is not None and form != "but":
            # COST-3 C (decided, for the owner to confirm): where the card already says the M sentence, the line's cost alone would
            # say the same thing again under it ("17. Qe3 lets Black …" / "17. Qe3 lets them …"); the "but" line keeps the effect
            line = None
    for k in ("C", "G"):
        if sentence is None and k in it["sets"]:
            from zugzwang.core.cost import reason as RS
            new = RS.sentences(it, k, RS.ALL, R)
            sentence = " ".join(new) if new else None
    return {"sentence": sentence, "line": line, "form": form}
