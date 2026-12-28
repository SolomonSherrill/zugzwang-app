"""COST-3 B: one stored move read for the app (EXPLANATIONS.md "COST-3"). No engine here: the two reads come in as callbacks.

COST-2's `run.py` built an item per move from the copy of his database; this builds the same item from the rows the sidecar loads
(`rpc_explain_move`'s by_ply: ply -> MoveAnalysis, the run's final lines, the game's side, today's card sentence), for the sets that met
the markers' bar (COST-2 round 2, his read 18 of 20 ok):

- **M**, his mistake (mistake or blunder) with no card or an under-explained one (COST-1's P3), in the **opening or the endgame** by
  Lichess's divider (`review_extras.phase_of_plies`): the punishment's and the missed line's sentences, after today's card;
- **L**, his bad move (inaccuracy, mistake, miss or blunder): the good-and-bad line ("checks their king, but lets them win …").

COST-4 (EXPLANATIONS.md "COST-4 E"): the sets that met COST-4's bars on the markers' fresh sample (0.90 true, 0.80 the real reason),
with COST-4's rules (`reason.sentences`):

- **G**, his good move (best, excellent, great or brilliant) in every phase: the tactic it plays, against the second-best stored line
  ("; the next best, …, wins nothing");
- **C**, his missed chance (their move before it a mistake or blunder, his not the best) in every phase, where M is not in the move's
  sets (an opening or endgame mistake with no card or an under-explained one keeps M, even where M's sentence is silent): their
  mistake and the punishment's first move and tactic.

COST-5 (EXPLANATIONS.md "COST-5"), the set that met its bars on the markers' fresh sample:

- **M5**, his middlegame mistake (mistake or blunder) with no card or an under-explained one: what his move allowed that was not possible
  before it (`allowed.judge`), after today's card, or in its place where that names only the same capture. Its test needs up to five depth-14 searches, made only where a sentence could be said.

COST-2's and COST-4's own rules say nothing on middlegame mistakes (below the bar). His moves only (the game's side); a game whose side is unknown
says nothing.

The reads: `needs_end` names the boards whose depth-18 end read an event needs (COST-2's Q3), `needs_stable` the lines whose depth-22 stable read a forecast
needs (Q7; none while `cards.NEAR` is on, which says no forecast), `needs_test` COST-5's depth-14 test, `needs_there` whether M's and L's cost was there before
his move (COST-6 F, two depth-14 searches). `say` makes the texts with what has been filled in: without the first two a claim is not said, but without
`needs_there`'s it still is, so nothing is shown while `pending` is true.
"""
from __future__ import annotations

import re

import chess

from zugzwang import config as C
from zugzwang.core.cost import allowed as AL
from zugzwang.core.cost import cards as CA
from zugzwang.core.cost import events as EV
from zugzwang.core.cost import events1 as EV1
from zugzwang.core.cost import hits as HI

MISTAKES = frozenset({"mistake", "blunder"})
GOOD = frozenset({"best", "excellent", "great", "brilliant"})
BAD = frozenset({"inaccuracy", "mistake", "miss", "blunder"})
#: COST-3: the phases whose mistakes met the bar on COST-2's fresh sample (opening 37/40, endgame 38/40; the middlegame 35/40 did not)
M_PHASES = frozenset({"opening", "endgame"})
#: COST-4: the sets with COST-4's rules that met its bars (G 30/30 the real reason, C 27/30; M middlegame 31/40 did not).
#: UX-2 D (2026-12-09): emptied: his read missed both bars (13/20 ok, 13/20 better), so G and C are off in dev builds too
#: until a round passes his read (DESIGN.md "UX-2"). Put {"G", "C"} back to turn them on.
COST4_SETS = frozenset()
#: COST-6 E (Z9): the sets this build shows of M (COST-3), L (COST-3) and M5 (COST-5, COST-6), from config's one switch each
SETS: frozenset = C.COST_SETS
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


def read_item(by_ply: dict, ply: int, final_lines: list | None, player_color: str | None, today: str | None, source: str | None = None) -> dict | None:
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
        if it["m_kind"] != "explained" and phase in M_PHASES and "M" in SETS:
            sets.append("M")
        if it["m_kind"] == "explained" and phase == "middlegame" and (source == "loss" or _LOST.match(today)):
            # EXPLAIN-FIX-2 D (owner, 2026-12-26): M5 stays on the moves EXPLAIN-FIX left silent, where the card now says the plain loss
            it["m_kind"] = "loss"
    after = ML.stored_after(by_ply, ply, final_lines)
    if "M5" in SETS and "M" in kinds and it["m_kind"] != "explained" and phase == "middlegame" and after:
        nxt = by_ply.get(ply + 1)
        it["m5"] = {"fen": m.fen_before, "uci": m.played_uci, "best": m.best_uci, "after": list(after),
                    "score_after": [m.score_after_cp, m.score_after_mate], "drop": drop,
                    "reply": nxt.played_uci if nxt is not None else None, "reply_label": nxt.classification if nxt is not None else None,
                    "reply_best": nxt.best_uci if nxt is not None else after[0]}
        sets.append("M5")
    if "L" in kinds and "L" in SETS:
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


def line_asked(label: str | None, phase: str | None) -> bool:
    """COST-6 E (checker): Analysis's move can have a text in the sets this build shows, so its missing searches are worth making."""
    return ("L" in SETS and label in BAD) or ("M5" in SETS and label in MISTAKES and phase == "middlegame")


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
                "effect": eff, "sets": ["L"] if "L" in SETS else [], "lines": {}}
    if "M5" in SETS and label in MISTAKES and phase == "middlegame" and pv:
        a, z = _pawns(*it["score_before"]), _pawns(*it["score_after"])
        # Analysis has no card (X3's "no card"); no reply is played there, so the adjacent-ply check reads the search's own line
        it["m5"] = {"fen": fen, "uci": uci, "best": pv[0], "after": after, "score_after": it["score_after"],
                    "drop": None if a is None or z is None else a - z, "reply": None, "reply_label": None, "reply_best": after[0]}
        it["sets"].append("M5")
    if not it["sets"]:
        return None
    for role, ln in lines_for(fen, uci, pv[0] if pv else None, pv, after).items() if "L" in it["sets"] else ():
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


def needs_test(it: dict) -> bool:
    """COST-5: a middlegame mistake whose sentence is ready but for its test (`allowed.verdict`'s searches)."""
    if "m5" not in it or "m5_said" in it:
        return False
    if "m5_draft" not in it:
        it["m5_draft"] = AL.draft(it["m5"])
    return "silent" not in it["m5_draft"]


def there(it: dict, search) -> bool:
    """COST-6 F: the punishment was there before his move: the reply, played with the turn passed, is worth as much (`allowed.verdict`'s margin)."""
    from zugzwang.core.why_now import verdict as V
    ucis = it["lines"]["punish"]["ucis"]
    pb = V.null_board(it["fen"])
    if pb is None or len(ucis) < 2:
        return False
    b1 = chess.Board(it["fen"])
    b1.push_uci(ucis[0])
    r = chess.Move.from_uci(ucis[1])
    if r not in pb.legal_moves:
        return False
    return V.wp(search(pb, r)) >= V.wp(search(b1, r)) - AL.MARGIN


def fill(it: dict, end_search=None, stable_search=None, test_search=None) -> dict:
    """The reads the item needs, made with the searches given (board -> (cp, mate), the side to move's view; *test_search* the
    depth-14 search of a board, or of one move on it, for `allowed.judge` and `there`); a search not given is not made. Returns the item."""
    if test_search is not None and needs_test(it):
        it["m5_said"] = AL.judge(it["m5"], test_search)
    if end_search is not None:
        for role, b in needs_end(it).items():
            lj = it["lines"][role]
            lj["sc"], lj["sc_how"] = end_score(b, lj["x"] == "white", end_search)
    if stable_search is not None:
        for role, b in needs_stable(it).items():
            lj = it["lines"][role]
            lj["stable"], _ = end_score(b, lj["x"] == "white", stable_search)
    if test_search is not None and needs_there(it):
        it["lines"]["punish"]["there"] = there(it, test_search)
    return it


def needs_there(it: dict) -> bool:
    """COST-6 F: M or L has a cost to say from the punishment, and whether it was there before his move is not known yet (asked once the end reads are in)."""
    lj = it["lines"].get("punish")
    if not CA.NEAR or lj is None or not lj["ucis"] or "there" in lj or not {"M", "L"} & set(it["sets"]) or needs_end(it):
        return False
    R = CA.reads(it, EV.ALL)
    for k in ("M", "L"):
        if k in it["sets"]:
            a = CA.analyse({**it, "_kind": k, **({"today": None} if k == "L" else {})}, "punish", R, EV.ALL)
            if a["tactic"] is not None or a["events"]:
                return True
    return False


def pending(it: dict) -> bool:
    """A read the texts need is still missing."""
    return bool(needs_end(it)) or bool(needs_stable(it)) or needs_test(it) or needs_there(it)


#: SHIP-2 C2 (owner, 2026-12-27): one sentence per capture. A sentence that says how or why (a tactic, a hit, a guard, a mate) and is not the bare capture or count
_HOW = re.compile(r"\b(?:fork|pin|skewer|discovered|uncover|hit|trap|mat(?:e|ing)|overload|deflect|guard|unguarded|loose|opens|blocks|threat)", re.I)
#: what the other side gets where today's card prints no move: "This allows White to win a knight." (EXPLAIN-1: a line of three half-moves or more is not printed)
_GETS = re.compile(r"(?:allows|lets) (?:White|Black|you) (?:to )?win (?P<a>[^:.]+)|does not stop (?:White|Black|you) winning (?P<b>[^:.]+)|(?:now wins|can now win) (?P<c>[^:.]+)")
#: EXPLAIN-FIX-2 D's words for a lost piece or a count, whose moves the middlegame sentence (M5) is asked for though the card speaks
_LOST = re.compile(r"(?:This (?:loses|does not save|leaves) your |(?:White|Black) (?:now )?takes your |Your \w+ falls either way|The \w+s come off and you are left |(?:White|Black) now wins |"
                   r"This lets (?:White|Black) win your |This does not stop (?:White|Black) winning your |\d+\.(?:\.\.)?\S+ (?:wins|takes|hits|forks|pins|skewers|uncovers) )")


def _names(text: str, board: chess.Board, move: chess.Move) -> bool:
    """The text names *move*, with or without its number and check sign."""
    san = re.escape(board.san(move).rstrip("+#"))
    return re.search(rf"(?<![\w-]){san}(?![\w=-])", text) is not None


def _dearest(words: str) -> str | None:
    return max((w for _n, w in _PIECES.findall(words)), key=lambda w: _VALUES[w], default=None)


def same_loss(today: str | None, text: str | None, board: chess.Board, move: chess.Move, piece: str | None) -> bool:
    """Today's card and *text* name the same capture or loss: both name *move*, or today's prints no move and the dearest piece it names is *piece*."""
    if not today or not text or not _names(text, board, move):
        return False
    if _names(today, board, move):
        return True
    got = _GETS.search(today)
    return got is not None and ":" not in today and piece is not None and _dearest(next(g for g in got.groups() if g)) == piece


def one_of(today: str, text: str) -> bool:
    """Of two that name the same loss, whether *text* takes today's place: it says how or why, and today's does not."""
    return _HOW.search(text) is not None and _HOW.search(today) is None


def restates(it: dict) -> bool:
    """COST-5 E (checker E), SHIP-2 C2: M5's sentence always names what allowed the capture ("16... Nd5 puts your knight where 17. Qxd5+ wins it."): where today's
    card names the same loss, it takes today's sentence's place, not a place after it."""
    m5 = it.get("m5_said") or {}
    if not it.get("today") or not m5.get("sentence") or EV1.names_mate(it["today"]) or " would have " in it["today"]:      # (what the best move won is another capture)
        return False
    b = chess.Board(it["m5"]["fen"])
    b.push_uci(it["m5"]["uci"])
    w = m5.get("won")
    return same_loss(it["today"], m5["sentence"], b, chess.Move.from_uci(it["m5"]["after"][0]), chess.piece_name(w["type"]) if w else None)


def _m_and_line(it: dict, R: dict) -> dict:
    """COST-3's texts beside today's card, one sentence per capture (SHIP-2 C2): {"sentence", "line", "form", "instead", "roles"}; *roles*: the lines ("punish",
    "missed") the texts shown speak of, for the board's marks."""
    today = it.get("today")
    b0 = chess.Board(it["fen"])
    b1 = b0.copy(stack=False)
    b1.push_uci(it["uci"])
    at = {}
    for role, board, i in (("punish", b1, 1), ("missed", b0, 0)):
        lj = it["lines"].get(role)
        if lj and len(lj["ucis"]) > i:
            at[role] = (board, chess.Move.from_uci(lj["ucis"][i]))
    parts, instead, roles = [], False, []
    if "M" in it["sets"]:
        for role, s in CA.role_sentences(it, "M", EV.ALL, R).items():
            if not s:
                continue
            if role in at and same_loss(today, s, *at[role], _took(it, "M", role, R)):
                if not one_of(today, s):
                    continue
                instead = True
            parts.append(s)
            roles.append(role)
    sentence = " ".join(parts) or None
    line, form = None, None
    if "L" in it["sets"] and today and EV1.names_mate(today):
        # COST-3 C (decided, for the owner to confirm): today's card names a mate ("This allows mate in 6."); the line read without it
        # named material on the way ("… but lets them win a queen and a knight"): the mate is the cost and the card says it
        form = "no cost (today's card names a mate)"
    elif "L" in it["sets"]:
        line, form = CA.good_bad(it, EV.ALL, R)
        line = line + "." if line else None
        # (by the words first: in "21. Rxe8+ trades rooks, but misses 21. Nc7" the reply is a Rxe8 too)
        role = next((r for r, w in (("missed", " misses "), ("punish", " lets them ")) if line and w in line and r in at), None) \
            or next((r for r in at if line and _names(line, *at[r])), None)
        shown = " ".join(x for x in (None if instead else today, sentence) if x)
        if line and role and same_loss(shown, line, *at[role], _took(it, "L", role, R)):
            if sentence is None and today and one_of(today, line):
                # the card's bare capture gives way to the line's cost, said as the card's sentence
                own = CA.role_sentences({**it, "today": None}, "L", EV.ALL, R).get(role)
                if own and one_of(today, own):         # (the second check: the "how" may be the line's good half, and the bare cost says less than the card)
                    sentence, instead, roles = own, True, [role]
            line = None
        elif sentence is not None and form != "but":
            # COST-3 C (decided, for the owner to confirm): where the card already says the M sentence, the line's cost alone would
            # say the same thing again under it ("17. Qe3 lets Black …" / "17. Qe3 lets them …"); the "but" line keeps the effect
            line = None
        if line and "lets them" in line and today and not instead and " would have " not in today:
            # read on 65 of his moves: "This allows White to win two knights, starting with 16.Qxf6+." over "15... Ne7 lets them win two knights a move
            # later": the card says what the move lost, whatever move the line counts it at. The line stays where it says something else (a chance missed)
            if sentence is None and one_of(today, line):
                own = CA.role_sentences({**it, "today": None}, "L", EV.ALL, R).get("punish")
                if own and one_of(today, own):
                    sentence, instead, roles = own, True, ["punish"]
            line = None
        if line and "lets them" in line and "punish" in roles:
            line = None                                # the card's own cost sentence says that loss ("… lets White win a rook a move later (29. Rxd8).")
        if line and role and role not in roles:
            roles.append(role)
    return {"sentence": sentence, "line": line, "form": form, "instead": instead, "roles": roles}


def _marks(it: dict, R: dict, roles: list[str], text: str) -> dict | None:
    """SHIP-2 D: the board of COST-3's texts, after his move: the reply they name as an arrow and the pieces its tactic hits, and the missed move's arrow."""
    reply, missed, red = None, None, []
    if "punish" in roles and len(it["lines"]["punish"]["ucis"]) > 1:
        kind = "M" if "M" in it["sets"] else "L"
        line = R["punish"]["line"]
        r = chess.Move.from_uci(it["lines"]["punish"]["ucis"][1])
        reply = [chess.square_name(r.from_square), chess.square_name(r.to_square)]      # the move he allowed, printed or not ("trap your rook on f8")
        if _names(text, line.boards[1], r):
            t = CA.analyse({**it, "_kind": kind, **({"today": None} if kind == "L" else {})}, "punish", R, EV.ALL)["tactic"]
            if t is not None and t["i"] == 1:
                red = [chess.square_name(s) for s in HI.red_squares(t, line)]
        # what the reply itself takes, where the exchange there wins it or the text counts it: his C7's pawn, C8's rook
        at = line.boards[1].piece_type_at(r.to_square)
        if line.boards[1].is_capture(r) and at and reply[1] not in red and (
                HI.SE.exchange(line.boards[1], r.to_square, line.x) > 0
                or re.search(rf"\b(?:win|lose|take|trap)\b[^.]*\b{chess.PIECE_NAMES[at]}s?\b", text)):
            red = [reply[1], *red]
        # a piece of his the text names by its square ("trap the rook on f8"), or takes a move later where it stands now ("(29. Rxd8)")
        named = [(chess.parse_square(q), chess.PIECE_NAMES.index(p)) for p, q in re.findall(r"\b(pawn|knight|bishop|rook|queen) on ([a-h][1-8])", text)]
        named += [(m.to_square, line.boards[1].piece_type_at(m.to_square)) for b, m in list(zip(line.boards, line.moves))[2:6]
                  if b.turn == line.x and b.is_capture(m) and _names(text, b, m) and b.piece_at(m.to_square) == line.boards[1].piece_at(m.to_square)]
        for q, p in named:
            if line.boards[1].piece_type_at(q) == p and line.boards[1].color_at(q) != line.x and chess.square_name(q) not in red:
                red.append(chess.square_name(q))
    if "missed" in roles:
        m = chess.Move.from_uci(it["lines"]["missed"]["ucis"][0])
        missed = [chess.square_name(m.from_square), chess.square_name(m.to_square)]
    if reply is None and missed is None and not red:
        return None
    return {"red": red, "yellow": None, "check": [], "reply": reply, "missed": missed}


_BRACKET = re.compile(r" \((\d+\.(?:\.\.)? [^\s()]+)\)")


def once(s: str | None) -> str | None:
    """A move in brackets that the same text has named already is not printed again ("(21. Rxd8+): you lose a rook (21. Rxd8+)")."""
    return _BRACKET.sub(lambda m: "" if m[1] in s[: m.start()] else m[0], s) if s else s


def yours(s: str | None, board: chess.Board, x: bool) -> str | None:
    """"the rook on f8" is "your rook on f8" where it is his (SHIP-2 E: whose piece)."""
    def whose(m: re.Match) -> str:
        q = chess.parse_square(m[2])
        return f"your {m[1]} on {m[2]}" if board.piece_type_at(q) == chess.PIECE_NAMES.index(m[1]) and board.color_at(q) != x else m[0]
    return re.sub(r"\bthe (pawn|knight|bishop|rook|queen) on ([a-h][1-8])", whose, s) if s else s


def _took(it: dict, kind: str, role: str, R: dict) -> str | None:
    """The dearest piece *role*'s clause wins, by name."""
    a = CA.analyse({**it, "_kind": kind, **({"today": None} if kind == "L" else {})}, role, R, EV.ALL)
    letters = (a["tactic"] or {}).get("took") or [p for e in a["events"] for p in e.get("took", [])]
    names = [CA.NAME[CA.LETTERS[p]] for p in letters]
    return max(names, key=lambda n: _VALUES[n], default=None)


def say(it: dict) -> dict:
    """The texts, with the reads filled in so far: "sentence", the M sentences that follow today's card, or COST-4's C or G sentence
    (None where none), or COST-5's, with its "marks" (true on the board after his move) and "instead" (it takes today's sentence's place); "line", the good-and-bad line with the move's name first and a full stop (None where no cost is found); "form", the line's Q10 form."""
    R = CA.reads(it, EV.ALL)
    got = _m_and_line(it, R)
    sentence, line, form, instead, roles = got["sentence"], got["line"], got["form"], got["instead"], got["roles"]
    m5 = it.get("m5_said") or {}
    m5_said = False
    marks = _marks(it, R, roles, " ".join(x for x in (sentence, line) if x))
    if "M5" in it["sets"] and m5.get("sentence"):
        b1 = chess.Board(it["m5"]["fen"])
        b1.push_uci(it["m5"]["uci"])
        if line and _names(line, b1, chess.Move.from_uci(it["m5"]["after"][0])):
            line = None                                # the same reply is not named twice (SHIP-2 C2)
        if line and "lets them" in line:
            line = None                                # nor the same loss, counted a move later
        # the missed move the line under it names keeps its green arrow
        kept = marks["missed"] if marks and line and " misses " in line else None
        sentence, marks, instead = m5["sentence"], {**m5["marks"], **({"missed": kept} if kept else {})}, restates(it)
        m5_said = True
    for k in ("C", "G"):
        if sentence is None and k in it["sets"]:
            from zugzwang.core.cost import reason as RS
            new = RS.sentences(it, k, RS.ALL, R)
            sentence = " ".join(new) if new else None
    b1 = chess.Board(it["fen"])
    x = not b1.turn
    b1.push_uci(it["uci"])
    if "punish" in roles or m5_said:
        sentence, line = yours(sentence, b1, x), yours(line, b1, x)
    return {"sentence": once(sentence), "line": once(line), "form": form, "marks": marks, "instead": instead, "m5": m5_said}
