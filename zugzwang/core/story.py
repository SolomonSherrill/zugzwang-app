"""STORY-0: a finished game told in two to four sentences: the moves that decided it, each with the reason its own card gives (GAME_REPORT.md
"STORY-0", T6 to T10). Pure, engine-free, and called by nothing in the app: a study.

- **Which moves** (`deciding`): the fewest moves of the losing side without which the result would not have been expected, from its last position in
  balance to the point of no return; and the move that let its own won position go. The report's own measures (`game_report`), nothing new.
- **Why** (`fitted`): the sentence the move's card shows, its words kept and only turned to name the move. A move whose card is silent, or says
  something this module has no form for, gets what happened to the evaluation, in the report's words, and no reason. Nothing is made up here.
- **Every clause carries the field it came from** (`Clause.field`); a clause whose field is absent is left out.

STORY-1 (GAME_REPORT.md "STORY-1", U1 to U14) adds `telling`: first what kind of game it was and how it was decided (`Shape`, `kinds`: rules on the same stored rows,
their thresholds chosen on half A against blind markers), then the moves that show it, then the end; the board also in games that ended on the clock (`turns`).
Where no rule holds the answer is none, and the story is `story`'s, word for word.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Mapping, Sequence

import chess

from . import game_report as R
from .divider import divide
from .move_effects import features as F

LEVEL, AHEAD = 0.40, 0.60          # the "balanced" band's floor and ceiling (game_report._BANDS)
LEAST = 0.10                       # the least a named move costs, in points (an inaccuracy's upper edge is the report's 10 points)
STEP = 0.05                        # ... or the largest step of a slide
CAP = 3
MAX_WORDS, MAX_SENTENCES = 60, 4
OTHER = {"white": "black", "black": "white"}
NAME = {"white": "White", "black": "Black"}
WORD = {"winning": "winning", "better": "better", "balanced": "level", "worse": "worse", "losing": "losing"}
_RANK = {"losing": 0, "worse": 1, "level": 2, "better": 3, "winning": 4}


class View:
    """One finished game through the report's measures: position j is the board after j half-moves."""

    def __init__(self, moves: Sequence, *, game_plies: int, result: str, termination: str) -> None:
        self.moves, self.result, self.termination = moves, result, R._TERMINATION_ALIASES.get(termination, termination)
        self.p = R._plies(moves)
        self.n = n = len(self.p)
        self.complete = n > 0 and n >= game_plies and all(p.ply == i for i, p in enumerate(self.p))
        self.final = None
        if self.complete:
            self.final = chess.Board(self.p[-1].fen)
            self.final.push_uci(self.p[-1].played)
        self.sw = R.swings(self.p, self.final)
        self.est = R.white_estimates(self.p, self.final)
        self.v = R.verdicts(self.est)
        self.winner = {"1-0": "white", "0-1": "black"}.get(result)
        self.loser = OTHER.get(self.winner or "")
        pnr = R.point_of_no_return(self.v)
        self.pnr = pnr[0] if pnr and self.winner and pnr[1] == self.winner else None

    def low(self, side: str, j: int) -> float | None:
        e = self.est[j]
        return None if not e else min(e) if side == "white" else 1 - max(e)

    def high(self, side: str, j: int) -> float | None:
        e = self.est[j]
        return None if not e else max(e) if side == "white" else 1 - min(e)

    def word(self, side: str, j: int) -> str | None:
        """The report's word for *side*'s standing at position j, by the estimate nearest to level: how it stood before a move."""
        x = min(self.est[j], key=lambda e: abs(e - 0.5), default=None)
        return None if x is None else WORD[R.band(x if side == "white" else 1 - x)]

    def after(self, side: str, j: int) -> str | None:
        """The same by its highest estimate: how it stood after a move of its own that lost ground, so the change said is the smaller one."""
        x = self.high(side, j)
        return None if x is None else WORD[R.band(x)]

    def mover(self, i: int) -> str:
        return "white" if " w " in self.p[i].fen else "black"

    def number(self, j: int) -> int:
        return int((self.p[j].fen if j < self.n else self.final.fen()).split()[-1])

    def loss(self, i: int) -> float:
        """Points lost by move i: the report's swing, none for the engine's own choice."""
        p = self.p[i]
        return 0.0 if self.sw[i] is None or p.best and p.played == p.best else max(0.0, self.sw[i])

    def dead(self, i: int) -> bool:
        """A move in a decided game: its side was lost before it by every estimate, or is still winning after it."""
        s = self.mover(i)
        a, b = self.high(s, i), self.low(s, i + 1)
        return a is not None and a <= 1 - R.DECIDED or b is not None and b >= R.DECIDED

    def label(self, i: int) -> str:
        """'24.Rd8' / '24...Rd8'."""
        b = chess.Board(self.p[i].fen)
        return numbered(b, chess.Move.from_uci(self.p[i].played))

    @property
    def off_the_board(self) -> bool:
        """Lost on time, abandoned or resigned while the position was no worse than level: no move on the board decided it."""
        return bool(self.loser) and self.termination != "checkmate" and (self.low(self.loser, self.n) or 0.0) >= LEVEL


def numbered(b: chess.Board, m: chess.Move) -> str:
    return f"{b.fullmove_number}{'.' if b.turn else '...'}{b.san(m)}"


def _balance(v: View) -> int | None:
    """The loser's last position in balance before the point of no return, held for two positions running: a chance that lasted one move is not a balance."""
    end = v.pnr if v.pnr is not None else v.n
    ok = lambda j: 0 <= j <= v.n and (x := v.low(v.loser, j)) is not None and x >= LEVEL    # noqa: E731
    return next((j for j in range(end - 1, -1, -1) if ok(j) and (j == 0 or ok(j - 1) or ok(j + 1))), None)


def _enough(v: View, side: str, a: int, end: int, goal: float) -> list[int]:
    """The fewest of *side*'s moves in positions a to end whose points, given back, take it to *goal*; largest first."""
    c = sorted((i for i in range(a, min(end, v.n)) if v.mover(i) == side and not v.dead(i)), key=lambda i: -v.loss(i))
    got: list[int] = []
    need = goal - (v.high(side, end) or 0.0)
    for i in [i for i in c if v.loss(i) >= LEAST][:CAP]:
        got.append(i)
        need -= v.loss(i)
        if need <= 0:
            break
    return got or [i for i in c[:1] if v.loss(i) >= STEP]


def _let_go(v: View, side: str) -> tuple[int, int] | None:
    """*side*'s last won position and the first after it at 0.60 or less, or None."""
    s = R._last_stretch(v.v, side)
    if s is None:
        return None
    return s[1], next((j for j in range(s[1] + 1, v.n + 1) if (x := v.high(side, j)) is not None and x <= AHEAD), v.n)


def deciding(v: View) -> list[int]:
    """The moves that decided the game, largest first; [] where no single move did."""
    if not v.complete or v.off_the_board:
        return []
    if v.loser is None:
        ends = [(*got, w) for w in ("white", "black") if (got := _let_go(v, w))]
        if not ends:
            return []
        a, end, side = max(ends)
        return [i for i in _enough(v, side, a, end, R.DECIDED) if v.loss(i) >= LEAST]
    got = _enough(v, v.loser, _balance(v) or 0, v.pnr if v.pnr is not None else v.n, LEVEL)
    lead = _let_go(v, v.loser)
    if lead is not None:
        gave = [i for i in range(lead[0], min(lead[1], v.n)) if v.mover(i) == v.loser and v.loss(i) >= LEAST and i not in got]
        if gave:
            got = sorted([*got[: CAP - 1], max(gave, key=v.loss)], key=lambda i: -v.loss(i))
    return got


# ── the reason: the card's own sentence, turned to name the move ─────────────

_N = r"\d+\.(?:\.\.)?"
_SAN = r"(?:O-O(?:-O)?|[KQRBNa-h][\w=]*)[+#]?"
_MV = rf"(?:{_N})?{_SAN}"
_WHAT = r"[a-z][a-z ,]*?"
_SIDE = r"(?:White|Black|you)"


def _tidy(s: str) -> str:
    return re.sub(rf"({_N}) (?=[KQRBNOa-h])", r"\1", s.strip()).rstrip(".")


def fitted(sentence: str, move: str, reply: str | None, best: str | None, side: str, you: str | None) -> str | None:
    """The card's sentence as a clause that names *move*, or None where this module has no form for it. *reply* is the next move the game played and
    *best* the better move, both numbered; *side* the mover. Words are the card's; what is added is that the reply was played, where it was."""
    s = _tidy(sentence)
    foe = "you" if you and OTHER[side] == you else NAME[OTHER[side]]
    whose = "your" if side == you else f"{NAME[side]}'s"

    def took(mv: str, verb: str = "took it with") -> str:
        """' , and White took it with 25.Qxe4' where the game went that way; else where it could be taken."""
        full = mv if re.match(r"\d", mv) else _reply_named(mv, move)
        return f", and {foe} {verb} {full}" if reply == full else f" ({full})"

    if m := re.fullmatch(rf"(?:This|White|Black) leaves (?:your|the) (\w+) on (\w\d) hanging: ({_MV})", s):
        return f"{move} left {whose} {m[1]} on {m[2]} hanging{took(m[3])}"
    if m := re.fullmatch(rf"(?:You|White|Black) left the (\w+) on (\w\d) hanging — ({_MV}) wins it", s):
        return f"{move} left {whose} {m[1]} on {m[2]} hanging{took(m[3])}"
    if m := re.fullmatch(rf"(?:This|White|Black) drops the (\w+) on (\w\d) — ({_MV}) takes it", s):
        return f"{move} dropped {whose} {m[1]} on {m[2]}{took(m[3])}"
    if m := re.fullmatch(rf"(?:You|White|Black) (?:can )?now takes? (?:your|the) (\w+): ({_MV})", s):
        return f"{move} let {foe} take {whose} {m[1]}" + (f" with {m[2]}" if reply == m[2] else f" ({m[2]})")
    if m := re.fullmatch(rf"(?:You|White|Black) takes? (?:your|the) (\w+) and (?:you|White|Black) gets? only ({_WHAT}) back: ({_MV})", s):
        return f"{move} let {foe} take {whose} {m[1]} for only {m[2]}" + (f" with {m[3]}" if reply == m[3] else f" ({m[3]})")
    if m := re.fullmatch(rf"(?:This|White|Black) (?:allows|lets) {_SIDE} (?:to )?win ({_WHAT})(: |, starting with )({_MV})(?: {_MV})?(?: — .*)?", s):
        return f"{move} let {foe} win {m[1]}{m[2]}{m[3]}"
    if m := re.fullmatch(rf"(?:This|White|Black) does not stop {_SIDE} winning ({_WHAT})(: |, starting with )({_MV})(?: {_MV})?(?: — .*)?", s):
        return f"{move} did not stop {foe} winning {m[1]}{m[2]}{m[3]}"
    if m := re.fullmatch(rf"(?:You can|White|Black) now wins? ({_WHAT})(: |, starting with )({_MV})(?: {_MV})?(?: — .*)?", s):
        return f"after {move} {foe} could win {m[1]}{m[2]}{m[3]}"
    if m := re.fullmatch(rf"(?:This|White|Black) (allows|does not stop) mate in (\d+)(?:: ({_MV})(?: .*)?)?(?: — .*)?", s):
        return f"{move} {'allowed' if m[1] == 'allows' else 'did not stop'} mate in {m[2]}" + (f": {m[3]}" if m[3] and m[2] == "1" else "")
    if m := re.fullmatch(r"(?:You can|White|Black) now mates? in (\d+)(?: — .*)?", s):
        return f"after {move} {foe} could mate in {m[1]}"
    if best and (m := re.fullmatch(rf"({_SAN}) was mate( in \d+)?", s)) and best.endswith(m[1]):
        return f"{move} missed {best}, which was mate{m[2] or ''}"
    if best and (m := re.fullmatch(rf"({_SAN}) (would have .+)", s)) and best.endswith(m[1]):
        return f"{move} missed {best}, which {m[2]}"
    if best and (m := re.match(rf"({_SAN}) (was the only move that [^;]+);", s)) and best.endswith(m[1]):
        return f"{move} missed {best}, which {m[2]}"
    if m := re.fullmatch(rf"(?:White|Black|This) does not save (?:the|your) (\w+): ({_MV})", s):
        return f"{move} did not save {whose} {m[1]}{took(m[2])}"
    if m := re.fullmatch(rf"(?:This|White|Black) loses (?:your|the) (\w+)( for the \w+ it just took)?: ({_MV})", s):
        if m[2]:                                                   # "for the rook it just took": whose "it" is lost once the move is named
            return f"{move} lost {whose} {m[1]} for a {m[2].split()[2]} ({m[3]})"
        return f"{move} lost {whose} {m[1]}" + (f" to {m[3]}" if reply == m[3] else f" ({m[3]})")
    if m := re.fullmatch(rf"(?:You|White|Black) can take (?:your|the) (\w+) for ({_WHAT}): ({_MV})", s):
        return f"{move} let {foe} take {whose} {m[1]} for {m[2]}" + (f" with {m[3]}" if reply == m[3] else f" ({m[3]})")
    if not s.startswith(move + " ") and (m := re.match(rf"({_N})({_SAN}) ", s)) and _reply_named(m[2], move) == m[1] + m[2]:
        return f"after {move}, {s}"                                # the reply that wins it, named by the card itself
    if s.startswith(move + " "):
        if m := re.search(r"\bmisses (.+)", s):                    # the line under the move: only what it missed
            return f"{move} missed {m[1]}"
        return s                                                   # what the move allowed, already named
    if m := re.match(rf"({_MV}) was better: it (.+)", s):
        return f"{move} missed {m[1]}, which {re.sub(r': it ', ' and ', m[2])}"
    return None


def _reply_named(san: str, move: str) -> str:
    """A bare SAN as the reply to *move*, numbered."""
    n, black = int(re.match(r"\d+", move)[0]), "..." in move
    return f"{n + 1}.{san}" if black else f"{n}...{san}"


_PIECE = re.compile(r"\b(queens?|rooks?|knights?|bishops?|king|mate)\b")


def _once(s: str) -> str:
    """The move named once: 'missed 37.Kxb6, which would have won a rook: 37.Kxb6' ends before the colon."""
    m = re.fullmatch(rf"(.* missed ({_MV}), which .+?)(?:: | \(|, starting with )({_MV})\)?", s)
    return m[1] if m and m[2] == m[3] else s


def reason(card: str | None, v: View, i: int, you: str | None) -> str | None:
    """The fitted clause for move i, or None. A card that names only a pawn does not explain a move that cost 0.30 or more (the report's own qualifier, GR2-7)."""
    if not card:
        return None
    b = chess.Board(v.p[i].fen)
    best = numbered(b, chess.Move.from_uci(v.p[i].best)) if v.p[i].best else None
    got = fitted(card, v.label(i), v.label(i + 1) if i + 1 < v.n else None, best, v.mover(i), you)
    if got and v.loss(i) >= R.PAWN_QUALIFIER_SWING and "pawn" in got and not _PIECE.search(got):
        return None
    if got is None or re.search(r"\b(?:they|them|their)\b", got, re.I) or _told_as_played(got, v, i):
        return None                              # "their" is no side the story names; a line's later capture is not told as the game's
    if v.word(v.mover(i), i) == "winning" and v.after(v.mover(i), i + 1) != "winning":
        got = re.sub(r", though \w+ (?:was|were) winning anyway$", "", got)       # so before the move only
    if i + 1 < v.n and (m := re.search(rf"{re.escape(_reply_named('', v.label(i)))}({_SAN})", got)) and m[0] != v.label(i + 1):
        other = _instead(v, i, m[1], got, you)                       # the card's line is the engine's; the game went another way
        if other is None:
            return None
        got += other
    elif (m := re.search(r" mate in (\d+)$", got)) and " missed " not in got and v.n > i + 2 * int(m[1]):
        got += ", which was not played"
    return _once(got)


def _instead(v: View, i: int, named: str, got: str, you: str | None) -> str | None:
    """The reply the game played where the card names another: the same piece taken, or the same mate given, another way; or a different move. None where the card's move cannot be played there."""
    b = chess.Board(v.p[i + 1].fen)
    try:
        want, did = b.parse_san(named), chess.Move.from_uci(v.p[i + 1].played)
    except ValueError:
        return None
    foe, move = _who(OTHER[v.mover(i)], you), v.label(i + 1)
    if move.endswith("#"):
        return f", and {foe} mated with {move}"
    if want.to_square == did.to_square and b.is_capture(want) and b.is_capture(did) and v.loss(i + 1) < LEAST:       # a capture that gave the gain back won nothing
        named_first = re.search(r"\b(queen|rook|bishop|knight|pawn)\b(?! and)", got)       # "it" is the piece the clause names, and one piece
        man = b.piece_at(want.to_square)
        one = named_first and man and chess.piece_name(man.piece_type) == named_first[1] and not re.search(r"\b(?:queen|rook|bishop|knight|pawn) and\b", got)
        if one:
            return f", and {foe} took it with {move}"
    return f", but {foe} played {move}"


def _told_as_played(got: str, v: View, i: int) -> bool:
    """Whether the clause says a piece falls at a later move of the engine's line ("you lose a rook (17.Bxf8)", "which falls next: 16.Rxd7+") that the game did not play."""
    if not re.search(r"\b(?:you lose|falls next)\b", got):
        return False
    first = i - (int(v.p[i].fen.split()[-1]) - 1) * 2 - (v.mover(i) == "black")
    for n, dots, san in re.findall(rf"(\d+)\.(\.\.)?({_SAN})", got):
        j = first + (int(n) - 1) * 2 + bool(dots)
        if j > i and (j >= v.n or v.label(j) != f"{n}.{dots}{san}"):
            return True
    return False


# ── the sentences ────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Clause:
    text: str
    field: str                      # where it was read: "standing[24]", "card[47]", "termination", ...
    ply: int | None = None


@dataclass(frozen=True)
class Story:
    sentences: tuple[str, ...]
    clauses: tuple[Clause, ...]
    moves: tuple[int, ...]          # the plies named, in game order
    silent: tuple[int, ...]         # those of them with no reason to give

    @property
    def text(self) -> str:
        return " ".join(self.sentences)


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


def _who(side: str, you: str | None) -> str:
    return "you" if side == you else NAME[side]


def _was(side: str, you: str | None) -> str:
    return f"{_who(side, you)} {'were' if side == you else 'was'}"


def ending(v: View, you: str | None) -> Clause | None:
    """How it ended, in the headline's words, the opponent named by side."""
    last, at = v.label(v.n - 1), f"at move {v.number(v.n - 1)}"
    t = v.termination
    if v.loser is None:
        why = R._DRAW_REASONS.get(t)
        if t == "insufficient material" and not v.final.is_insufficient_material():
            why = None                           # one side's time ran out against a bare king: "insufficient material" would mislead
        return Clause(f"the game was drawn {f'by {why} ' if why else ''}{at}", "termination")
    if t == "checkmate":
        return Clause(f"you were checkmated, {last}" if v.loser == you else f"{_who(v.winner, you)} won by checkmate, {last}", "termination")
    verb = {"resignation": "resigned", "timeout": "lost on time", "abandonment": "abandoned the game"}.get(t)
    return Clause(f"{_who(v.loser, you)} {verb} {at}", "termination") if verb else None


def _state(v: View, i: int, you: str | None) -> Clause | None:
    """How the game stood when move i was played, and since when, where that is since the opening."""
    side = v.mover(i)
    w = v.word(side, i)
    if w is None:
        return None
    a = i
    while a > 0 and v.word(side, a - 1) == w:
        a -= 1
    middle, end = divide([p.fen.split(" ", 1)[0] for p in v.p])
    opened = next((x for x in (middle, end) if x is not None), None)
    if w == "level":
        return Clause(f"the game was level {'until' if a == 0 else 'at'} move {v.number(i)}", f"standing[{a}..{i}]", i)
    ahead = side if _RANK[w] > 2 else OTHER[side]
    word = w if _RANK[w] > 2 else {"worse": "better", "losing": "winning"}[w]
    if opened is not None and a <= opened < i - 2:
        return Clause(f"{_who(ahead, you)} came out of the opening {word}", f"standing[{opened}..{i}]", i)
    return Clause(f"{_was(ahead, you)} {word} at move {v.number(i)}", f"standing[{i}]", i)


def _turn(v: View, i: int, card: str | None, you: str | None) -> tuple[Clause, bool]:
    """Move i with its reason, else with what happened to the evaluation."""
    r = reason(card, v, i, you)
    if r:
        return Clause(r, f"card[{i}]", i), True
    side = v.mover(i)
    before, after = v.word(side, i), v.after(side, i + 1)
    if before and after and before != after:
        return Clause(f"{v.label(i)} took {_who(side, you)} from {before} to {after}", f"standing[{i}], standing[{i + 1}]", i), False
    return Clause(f"{v.label(i)} made things worse for {_who(side, you)}", f"swing[{i}]", i), False


def _between(v: View, i: int, k: int, you: str | None) -> Clause | None:
    """The other side's error that let the loser back in between two of its named moves: said only where the loser's standing rose by a band."""
    side = v.mover(i)
    a, b = v.after(side, i + 1), v.word(side, k)
    if a is None or b is None or _RANK[b] <= _RANK[a] or _RANK[b] < 2:
        return None
    gave = [j for j in range(i + 1, k) if v.mover(j) != side and v.loss(j) >= LEAST]
    if not gave:
        return None
    j = max(gave, key=v.loss)
    return Clause(f"{_who(OTHER[side], you)} let {_who(side, you)} back in at move {v.number(j)}", f"swing[{j}], standing[{k}]", j)


def _finish(sentences: list[list[Clause]], moves, silent) -> Story:
    out = []
    for cs in sentences:
        out.append(_cap("".join(c.text if k == 0 or c.text.startswith((",", ";", ":", " ")) else " " + c.text for k, c in enumerate(cs))) + ".")
    return Story(tuple(out), tuple(c for cs in sentences for c in cs), tuple(sorted(moves)), tuple(sorted(silent)))


def words(s: Story) -> int:
    return len(s.text.split())


def story(moves: Sequence, *, game_plies: int, result: str, termination: str, you: str | None, cards: Mapping[int, str | None]) -> Story | None:
    """The game's story, or None: the analysis stops short of the game, or the story would stop short of what decided it (`settles`). *cards*: the sentence each deciding move's card shows (`deciding`)."""
    v = View(moves, game_plies=game_plies, result=result, termination=termination)
    if not v.complete:
        return None
    end = ending(v, you)
    picks = deciding(v)
    if not picks:
        return _untold(v, you, end)
    while picks and settles(v, max(picks)):
        got = _told(v, sorted(picks), cards, you, end)
        if len(got.sentences) <= MAX_SENTENCES and words(got) <= MAX_WORDS:
            return got
        if len(picks) == 1:
            short = _told(v, picks, cards, you, end, state=False)
            return short if words(short) <= MAX_WORDS else _told(v, picks, {}, you, end)
        picks = picks[:-1]                       # the smallest goes first
    return None


def settles(v: View, last: int) -> bool:
    """Whether the last move named settled the game: the point of no return comes with it or with the reply; or it left its side losing and nothing was
    given back before that point. Where it did not, the story would stop short of what decided the game, and is not told (rounds 1 and 2)."""
    if v.loser is None:
        return True
    if v.pnr is not None and v.pnr <= last + 2:
        return True
    end = v.pnr if v.pnr is not None else v.n
    return v.after(v.loser, last + 1) == "losing" and not any(v.mover(j) == v.winner and v.loss(j) >= LEAST for j in range(last + 1, end))


def _left(v: View, i: int, you: str | None) -> list[Clause] | None:
    """The first move named, where no card gives a reason and the standing changed its word: how the game stood and what the move left, in one sentence."""
    side = v.mover(i)
    before, after = v.word(side, i), v.after(side, i + 1)
    if before is None or after is None or before == after:
        return None
    if before == "level":
        stood = "the game was level"
    else:
        up = _RANK[before] > 2
        stood = f"{_was(side if up else OTHER[side], you)} {before if up else {'worse': 'better', 'losing': 'winning'}[before]}"
    left = "left the game level" if after == "level" else f"left {_who(side, you)} {after}"
    return [Clause(f"{stood} before {v.label(i)}", f"standing[{i}]", i), Clause(f", which {left}", f"standing[{i + 1}]", i)]


def _told(v: View, picks: list[int], cards, you, end: Clause | None, state: bool = True) -> Story:
    out: list[list[Clause]] = []
    silent = []
    merged = _left(v, picks[0], you) if state and not reason(cards.get(picks[0]), v, picks[0], you) else None
    first = _state(v, picks[0], you) if state and merged is None else None
    if first:
        out.append([first])
    for k, i in enumerate(picks):
        if k == 0 and merged is not None:
            silent.append(i)
            out.append(merged)
            continue
        turn, said = _turn(v, i, cards.get(i), you)
        if not said:
            silent.append(i)
            now, then = v.after(v.mover(i), i + 1), v.after(v.mover(i), picks[k - 1] + 1)
            if k and now and then and _RANK[now] < _RANK[then] and v.word(v.mover(i), i) != then and _between(v, picks[k - 1], i, you) is None:
                # the standing crept from the word last said: only where this move left it
                turn = Clause(f"{v.label(i)} left " + ("the game level" if now == "level" else f"{_who(v.mover(i), you)} {now}"), f"standing[{i + 1}]", i)
            elif k and now and then and _RANK[now] >= _RANK[then]:
                # the standing had crept up between the two and fell back to the same word: not "from worse to losing" twice
                turn = Clause(f"{v.label(i)} made things worse for {_who(v.mover(i), you)}", f"swing[{i}]", i)
        back = _between(v, picks[k - 1], i, you) if k else None
        out.append([back, Clause(", but " + turn.text, turn.field, i)] if back else [turn])
    last = picks[-1]
    if last == v.n - 1 and v.termination == "stalemate":
        # the last move named is the stalemate itself: said once
        if merged is not None and len(picks) == 1:
            out[-1] = [merged[0], Clause(", which was stalemate", "termination", last)]
        else:
            out[-1] = [Clause(f"{v.label(last)} was stalemate", "termination", last)]
        silent = [i for i in silent if i != last]
        return _finish(out, picks, silent)
    mate = v.label(v.n - 1)
    if end and last == v.n - 2 and v.termination == "checkmate" and out[-1][-1].text.endswith(f" mate in 1: {mate}"):
        out[-1][-1] = Clause(out[-1][-1].text.removesuffix(f": {mate}") + f", and {_who(v.winner, you)} played it: {mate}", f"card[{last}], termination", last)
        end = None
    if end:
        if v.pnr is not None and v.pnr <= last + 1 and v.n - v.pnr > 4:
            out.append([Clause(f"from there {_was(v.winner, you)} winning", f"point_of_no_return[{v.pnr}]"), Clause(", and " + end.text, end.field)])
        else:
            out.append([end])
    return _finish(out, picks, silent)


def _last_fell(v: View) -> bool:
    """The loser's own last move took its standing down by a word. It has no swing by the report's rule (one search of the final board), so it is not named."""
    a, b = v.word(v.loser, v.n - 1), v.after(v.loser, v.n)
    return v.mover(v.n - 1) == v.loser and a is not None and b is not None and _RANK[b] < _RANK[a]


def _stood(v: View, you: str | None) -> str:
    w = v.word(v.loser, v.n - 1)
    return "the game was level" if w == "level" else f"{_was(v.loser, you)} {w}"


def _untold(v: View, you: str | None, end: Clause | None) -> Story | None:
    """No move to name: the clock or a resignation, a slide with no large step, or a game that stayed level."""
    if end is None:
        return None
    if v.off_the_board:
        w = v.word(v.loser, v.n)
        stood = "the game was level at the end" if w == "level" else f"{_was(v.loser, you)} {w} at the end"
        if w != "level" or not (_last_fell(v) or any(v.mover(j) == v.loser and v.loss(j) >= R.SWING for j in range(v.n))):
            stood = "no move on the board decided it: " + stood     # not said of a level end where a move of theirs was a turning point by the report's rule
        stood = Clause(stood, f"standing[{v.n}]")
        return _finish([[end], [stood]], (), ())
    if v.loser is None:
        # a side that stood far better and drew has a story this module cannot tell: silent (round 2)
        if any(abs(x - 0.5) > 0.25 for e in v.est for x in e):
            return None
        return _finish([[Clause("neither side was ever winning", "verdicts")], [end]], (), ())
    a, out = _balance(v), []
    if v.pnr == v.n:
        lost = Clause(f"{_was(v.winner, you)} winning at the end", f"point_of_no_return[{v.pnr}]")
        level = [Clause(_stood(v, you) + " before the last move", f"standing[{v.n - 1}]")] if _last_fell(v) or a == v.n - 1 and v.word(v.loser, a) == "level" else []
        return _finish([x for x in (level, [lost], [end]) if x], (), ())
    if a is not None and a == v.n - 1:           # the last move changed it, and has no swing by the report's rule: said as before it, never as the end
        out.append(Clause(_stood(v, you) + " before the last move", f"standing[{a}]"))
        if _last_fell(v):
            out.append(Clause(f" and {v.after(v.loser, v.n)} after it", f"standing[{v.n}]"))
    elif a is not None:
        out.append(Clause(f"the game was still level at move {v.number(a)}" if v.word(v.loser, a) == "level" else f"{_was(v.loser, you)} still {v.word(v.loser, a)} at move {v.number(a)}", f"standing[{a}]"))
    if v.pnr is not None and v.pnr < v.n:
        out.append(Clause(("; " if out else "") + f"from move {v.number(v.pnr)} {_was(v.winner, you)} winning", f"point_of_no_return[{v.pnr}]"))
    return _finish([x for x in (out, [end]) if x], (), ())


# ── STORY-1: what kind of game it was ────────────────────────────────────────
# Each number was chosen on half A against the majority of three blind markers (tools/story1/fit.py; review/scratch/story1/fit.out).

ONE_BY = 28                                      # one side on top by move 14, or
ONE_LATE = 0.40                                  # by this share of the game
ONE_FROM, ONE_LOSER = 0.50, 0.60                 # one side on top: better from the game's first half on, the other never above this
SWING_BEST, SWING_HELD = 0.65, 2                 # the lead changed hands: the loser stood this well this long, or who stood this well, this long, changed twice
SPELL = 4                                        # a side stood better: this many positions in a row
BOTH_LEAST = 6                                   # and each side stood better in more positions than this
BOTH_HELD = 4                                    # back and forth: changed twice, each time held for this many positions: a slip answered at once is no change of lead
LEVEL_FAR = 0.25                                 # and the one or two positions further off than that no further than this
LEVEL_TO, LEVEL_LEAST, LEVEL_DEV = 0.60, 20, 0.16       # level until it tipped: this share of the game, this many half-moves, never further from even
QUIET_WILD, QUIET_LEAST = 0.020, 28              # quiet: the mean change per undecided half-move, over at least this many
KING_LEAD, KING_ATTACK, KING_MEN = 1, 1, 16      # an attack on the king: mate with no more material than this, pieces near the king, the mated side's own pieces left
ENDING_OPEN = 21                                 # a game of the ending: positions of it not yet far from even
PAWN_LEAD = 3                                    # a pawn carried it home: it queened with no more than this in pieces
CLOCK_LOW = 0.10                                 # the clock: this share of the first stored clock, or less, after the move that decided it
LETGO_HIGH, LETGO_HELD = 0.70, 3                 # a won game let go
BIT_FROM = 20                                    # "bit by bit" where the giving away began at this move or later: before it the markers called the same count a run of mistakes
BIT, BIT_SEEN, BIT_LEAST = 0.14, 0.02, 4         # small gains: no loss above BIT, at least BIT_LEAST moves of BIT_SEEN and more, on half of the moves or more
FAR_BEHIND = 0.25                                # about three pawns down: a later move did not "leave it losing"
TIPPED = 0.15                                    # one move that tipped a one-sided game
PIECE = 3                                        # points of material: a piece
TOLD_WORDS, TOLD_SENTENCES = 75, 5
_VALUE = {1: 1, 2: 3, 3: 3, 4: 5, 5: 9}
_COUNT = {1: "a", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight"}


def _material(b: chess.Board, side: str) -> int:
    d = sum(k * (len(b.pieces(p, True)) - len(b.pieces(p, False))) for p, k in _VALUE.items())
    return d if side == "white" else -d


class Shape:
    """What a finished game's stored rows say about its character (U6)."""

    def __init__(self, v: View, clocks: Sequence[float | None] = ()) -> None:
        self.v = v
        n = v.n
        self.boards = [chess.Board(p.fen) for p in v.p] + [v.final]
        self.mid = [0.5 if not e else sum(e) / len(e) for e in v.est]
        self.clocks = list(clocks)
        self.end = divide([b.board_fen() for b in self.boards])[1]
        live = [i for i in range(n) if not v.dead(i)]
        self.wild = sum(abs(self.mid[i + 1] - self.mid[i]) for i in live) / max(1, len(live))
        w = v.winner
        self.tip = min(n, max([j for j in range(n + 1) if (v.high(w, j) or 0) < AHEAD], default=-1) + 1) if w else n       # from here the winner was always better
        self.captured = [self.boards[j].is_capture(chess.Move.from_uci(p.played)) for j, p in enumerate(v.p)]

    def runs(self, floor: float, held: int = 2) -> list[tuple[str, int, int]]:
        """The stretches where one side's lowest estimate is *floor* or more, held for *held* positions; two of one side with none of the other's between are one."""
        v, out, j = self.v, [], 0
        while j <= v.n:
            s = next((s for s in OTHER if (v.low(s, j) or 0) >= floor), None)
            k = j
            while s and k < v.n and (v.low(s, k + 1) or 0) >= floor:
                k += 1
            if s and (k - j + 1 >= held or k == v.n):
                if out and out[-1][0] == s:
                    out[-1] = (s, out[-1][1], k)
                else:
                    out.append((s, j, k))
            j = k + 1
        return out

    def changes(self, held: int) -> int:
        """How often the side that stood at SWING_BEST or more, for *held* positions in a row, changed."""
        seq = [s for s, a, z in self.runs(SWING_BEST, held) if z - a + 1 >= held]
        return sum(a != b for a, b in zip(seq, seq[1:]))

    def gains(self, side: str, least: int = PIECE) -> list[tuple[int, int, str, list[int], int, int]]:
        """Where *side* won three points of material or more and kept it, read from the boards: (the points, the capture that took the most, "a knight for a pawn", the other
        side's moves that may have caused it, the last first, the settled position after it). The report's losses miss it where the game was already lost."""
        v, foe, c = self.v, OTHER[side], side == "white"
        quiet = [0] + [j for j in range(1, v.n + 1) if not self.captured[j - 1] and (j == v.n or not self.captured[j])]
        if quiet[-1] != v.n:
            quiet.append(v.n)
        m = [_material(self.boards[j], side) for j in quiet]
        out = []
        for k in range(1, len(quiet)):
            d = min(m[k: k + 6]) - m[k - 1]
            took: dict = {True: [], False: []}
            for j in range(quiet[k - 1], quiet[k]):
                x = chess.Move.from_uci(v.p[j].played)
                if self.captured[j]:
                    took[self.boards[j].turn].append((self.boards[j].piece_type_at(x.to_square) or chess.PAWN, j))
            mine, theirs = [p for p, _ in took[c]], [p for p, _ in took[not c]]
            traded = len(mine) + len(theirs)
            for p in list(theirs):               # like for like, a bishop for a knight too
                q = p if p in mine else {2: 3, 3: 2}.get(p)
                if q in mine:
                    mine.remove(q)
                    theirs.remove(p)
            if abs(d - sum(_VALUE[p] for p in mine) + sum(_VALUE[p] for p in theirs)) > 1 or d < least or not mine or max(mine) == chess.PAWN or len(mine) > 2 or len(theirs) > 2 or sum(_VALUE[p] for p in mine) - sum(_VALUE[p] for p in theirs) < least - (least == PIECE):
                continue
            names = lambda ps: " and ".join(f"a {chess.piece_name(p)}" for p in sorted(ps, reverse=True)) if len(set(ps)) == len(ps) else f"two {chess.piece_name(ps[0])}s"       # noqa: E731
            traded = traded != len(mine) + len(theirs)
            if quiet[k] >= v.n and v.termination == "checkmate" and len(took[c]) == 1 and took[c][0][1] == v.n - 1:
                continue
            top = next(j for p, j in reversed(took[c]) if p == max(mine))
            first = next(j for _p, j in took[c])
            text = names(mine) + (f" for {names(theirs)}" if theirs else "") + (f" by move {v.number(quiet[k] - 1)}" if traded else f" with {v.label(top)}" if len(mine) == 1 and not theirs else f", starting with {v.label(first)}")
            out.append((d, top if len(mine) == 1 else first, text, [i for i in range(first - 1, max(-1, first - 6), -2) if i >= 0 and v.mover(i) == foe], quiet[k], quiet[k - 1]))
        return out

    def at(self, side: str, j: int) -> float:
        """*side*'s expected points at position j, the middle of its stored estimates."""
        return self.mid[j] if side == "white" else 1 - self.mid[j]

    def spells(self) -> list[tuple[str, int, int]]:
        """Who stood better, and from which position to which: AHEAD or more for SPELL positions in a row; two spells of one side with none of the other's between are one."""
        out: list = []
        for x in OTHER:
            j = 0
            while j <= self.v.n:
                k = j
                while k <= self.v.n and self.at(x, k) >= AHEAD:
                    k += 1
                if k - j >= SPELL:
                    out.append((x, j, k - 1))
                j = max(k, j + 1)
        out.sort(key=lambda t: t[1])
        got: list = []
        for x, a, z in out:
            if got and got[-1][0] == x:
                got[-1] = (x, got[-1][1], z)
            else:
                got.append((x, a, z))
        return got

    def stood(self, spell: tuple[str, int, int]) -> str:
        """"winning" where the spell held DECIDED for three positions in a row, else "better"."""
        x, a, z = spell
        return "winning" if any(all(self.at(x, k) >= R.DECIDED for k in range(j, j + 3)) for j in range(a, z - 1)) else "better"

    def transitions(self) -> list[tuple[int | None, tuple | None, str | None, int]]:
        """How each spell began and ended: (the move, None where no one move did it; the spell it ended, or None; the side it handed the better game to, or None; where), in game order (U8)."""
        v, S, out = self.v, self.spells(), []

        def cost(i: int) -> float:               # the game's last move has no swing stored, only how it stood after it
            return v.loss(i) if v.sw[i] is not None else max(0.0, self.at(v.mover(i), i) - self.at(v.mover(i), i + 1))

        def worst(side: str, a: int, z: int, floor: float = 0.0) -> int | None:
            return max((i for i in range(max(0, a), min(v.n, z)) if v.mover(i) == side and cost(i) >= LEAST and self.at(side, i) >= floor and self.at(side, i) - self.after(side, i) >= LEAST), key=cost, default=None)
        end = next((x for x in OTHER if self.at(x, v.n) >= AHEAD), None)
        if S or end:
            x, a, z = S[0] if S else (end, v.n, v.n)
            won = next((j for j in range(a, z - 1) if all(self.at(x, k) >= R.DECIDED for k in range(j, j + 3))), a)      # the move that made it a won game, where it became one
            y = OTHER[x]
            i = worst(y, next((j for j in range(won, -1, -1) if self.at(y, j) >= 0.45), 0), won)
            if i is not None:
                out.append((i, None, x, i))
        for k, (x, a, z) in enumerate(S):
            nxt = S[k + 1] if k + 1 < len(S) else None
            while (j := next((j for j in range(min(z + 5, nxt[1] - 1 if nxt else v.n), z, -1) if self.at(x, j) >= AHEAD), None)) is not None:
                z = j                            # given back at once and taken again: not over yet
            if nxt is None and z >= v.n:
                continue
            i = worst(x, z - 1, z + 2, AHEAD - 0.02)
            i = i if i is not None else worst(x, z - 1, z + 5, 0.59)        # the move the standing went with, not a later one from a level game
            out.append((i, (x, a, z), nxt[0] if nxt else None, i if i is not None else z))
        side = end or next((x for x in OTHER if S and x != S[-1][0] and any(self.at(x, j) >= R.DECIDED for j in range(S[-1][2], v.n + 1))), None)
        last = max((q[3] for q in out), default=-1)
        if S and end and (last >= 0 and self.at(end, last + 1) < AHEAD):         # who stood better at the end came to it after the last of these
            i = worst(OTHER[end], last + 1, v.n)
            if i is not None:
                out.append((i, None, end, i))
        elif S and end is None and side:         # or won for a moment, and let it go
            j = max(j for j in range(S[-1][2], v.n + 1) if self.at(side, j) >= R.DECIDED)
            i = worst(side, j, v.n)
            if i is not None and i > last:
                out.append((i, None, None, i))
        return out

    def after(self, side: str, i: int) -> float:
        """How *side* stood after its move i: the lower of the next two positions, so a reply that made it plain counts."""
        return min(self.at(side, i + 1), self.at(side, min(i + 2, self.v.n)))

    def one_sided_since(self, side: str) -> int:
        """The first position from which *side* never stood level again."""
        return next((j + 1 for j in range(self.v.n, -1, -1) if (self.v.low(side, j) or 0) >= LEVEL), 0)

    def best(self, side: str) -> float:
        """*side*'s best standing held for two positions."""
        return max((min(self.v.low(side, j) or 0, self.v.low(side, j + 1) or 0) for j in range(self.v.n)), default=0.0)

    def settled(self, a: int) -> int | None:
        """The first position from *a* on with no capture just played and none played next: its material is the game's, not the middle of an exchange."""
        return next((j for j in range(max(a, 1), self.v.n + 1) if not self.captured[j - 1] and (j == self.v.n or not self.captured[j]) and not self.boards[j].is_check()), None)


def kinds(s: Shape) -> set[str]:
    """The characters whose rule holds; empty where none of them fits."""
    v, n, out = s.v, s.v.n, set()
    w, off, l = v.winner, v.off_the_board, v.loser
    on = bool(w) and not off
    if off:
        out.add("undecided")
    if (off or not w) and any(z - a + 1 >= LETGO_HELD for x, a, z in s.runs(LETGO_HIGH) if x != w):
        out.add("let go")
    if on and s.best(l) >= SWING_BEST and max((z - a + 1 for x, a, z in s.runs(AHEAD) if x == l), default=0) >= SWING_HELD or s.changes(SWING_HELD) >= 2:
        out.add("swing")
    if s.changes(BOTH_HELD) >= 2 and all(sum(s.at(x, j) >= AHEAD for j in range(n + 1)) > BOTH_LEAST for x in OTHER):
        out.add("both ways")
    if on and s.tip <= min(ONE_FROM * n, max(ONE_BY, ONE_LATE * n)) and s.best(l) <= ONE_LOSER and max(s.at(l, j) for j in range(n + 1)) < R.DECIDED:
        out.add("one side")
    if on and s.tip >= max(LEVEL_TO * n, LEVEL_LEAST):
        before = s.mid[: s.tip]
        far = sorted(abs(x - 0.5) for x in before)
        if far[-3] <= LEVEL_DEV and far[-1] <= LEVEL_FAR:
            out.add("level")
    if s.wild <= QUIET_WILD and (s.tip if w else n) >= QUIET_LEAST:
        out.add("quiet")
    if on and v.termination == "checkmate" and _material(s.boards[-2], w) <= KING_LEAD and not s.gains(w):
        q, c = v.pnr if v.pnr is not None else n, l == "white"
        near = max(len(F.king_attackers(s.boards[j], c)) for j in range(max(0, q - 4), min(n, q + 6) + 1))
        men = sum(k * len(s.boards[-1].pieces(p, c)) for p, k in _VALUE.items() if p != chess.PAWN)      # the mated side's: mate among its own pieces, not the end of a won ending
        if near >= KING_ATTACK and men >= KING_MEN:
            out.add("king")
    if s.end is not None and sum(abs(s.mid[j] - 0.5) < 0.3 for j in range(s.end, n + 1)) >= ENDING_OPEN:
        out.add("ending")
    if on and (q := _queened(s)) is not None:
        b, c = s.boards[q], w == "white"
        if 0 <= sum(k * (len(b.pieces(p, c)) - len(b.pieces(p, not c))) for p, k in _VALUE.items() if p != chess.PAWN) <= PAWN_LEAD:
            out.add("pawn")
    return out


BASE = ("let go", "undecided", "swing", "one side", "level", "quiet")       # one of them must hold for a character to be said; the first that holds leads


def _queened(s: Shape) -> int | None:
    """The winner's first new queen that was not taken at once."""
    v = s.v
    return next((i for i in range(v.n) if v.mover(i) == v.winner and v.p[i].played[4:] == "q" and (i + 1 >= v.n or v.p[i + 1].played[2:4] != v.p[i].played[2:4])), None)


def small_gains(v: View) -> tuple[int, int, int, int] | None:
    """The loser's points went a little at a time: (the moves that cost some, of how many, from move, to move), or None. A counted fact, not a character (it missed B's bar)."""
    if v.loser is None or v.off_the_board:
        return None
    z = v.pnr if v.pnr is not None else v.n
    own = [i for i in range(_balance(v) or 0, z) if v.mover(i) == v.loser and not v.dead(i)]
    cost = [i for i in own if v.loss(i) >= BIT_SEEN]
    if len(cost) < BIT_LEAST or max(v.loss(i) for i in own) > BIT or v.number(cost[0]) < BIT_FROM:
        return None
    if any(q[3] and q[3][0] <= cost[-1] for q in Shape(v).gains(v.winner)):
        return None                              # a piece fell: that is told, not "a little"
    span = [i for i in range(cost[0], cost[-1] + 1) if v.mover(i) == v.loser]       # every move of its own between, not only those it still had something to lose with
    return (len(cost), len(span), v.number(cost[0]), v.number(cost[-1])) if 2 * len(cost) > len(span) else None


def needed(v: View) -> list[int]:
    """`deciding`'s moves, and where the last of them did not settle the game the loser's largest later ones, until one does; [] where that takes more than CAP."""
    got = deciding(v)
    end = v.pnr if v.pnr is not None else v.n
    while got and v.loser is not None and not settles(v, max(got)):
        c = [i for i in range(max(got) + 1, end) if v.mover(i) == v.loser and v.loss(i) >= LEAST and not v.dead(i)]
        if not c or len(got) >= CAP:
            return []
        got.append(max(c, key=v.loss))
    return sorted(got)


def lead(b: chess.Board, side: str) -> str | None:
    """What *side* is ahead by on a settled board ("a pawn up", "the exchange up", "a rook up for a pawn"), None where the count is level, behind or too mixed to say in a few words."""
    c = side == "white"
    d = {p: len(b.pieces(p, c)) - len(b.pieces(p, not c)) for p in (5, 4, 3, 2, 1)}
    if _material(b, side) <= 0:
        return None
    minor, pawns = d[3] + d[2], d[1]
    if (d[3] > 0) != (d[2] > 0) and d[3] * d[2] < 0 and minor:
        name = "piece"                                             # a bishop for a knight and one more: neither is the extra one
    else:
        name = "bishop" if d[3] and not d[2] else "knight" if d[2] and not d[3] else "piece"
    big = [(x, k) for x, k in (("queen", d[5]), ("rook", d[4]), (name, minor)) if k]
    ps = f"{_COUNT.get(abs(pawns), abs(pawns))} pawn{'s' if abs(pawns) > 1 else ''}"
    if not big:
        return f"{ps} up"
    if [x for x, _ in big] == ["rook", name] and [k for _, k in big] == [1, -1]:
        return "the exchange up" if not pawns else f"the exchange and {ps} up" if pawns > 0 else f"the exchange up for {ps}"
    if len(big) == 1 and big[0][1] in (1, 2):
        x = big[0][0] if big[0][1] == 1 else f"{big[0][0]}s"
        return f"{_COUNT[big[0][1]]} {x} up" if pawns >= 0 else f"{_COUNT[big[0][1]]} {x} up for {ps}"
    if len(big) == 2 and big[0][1] == 1 and big[1][1] == -1:
        return f"a {big[0][0]} up for a {big[1][0]}"
    return None


def _few(b: chess.Board) -> bool:
    """An ending to a reader: no more than 26 points of pieces on the board, and not both queens beside other pieces."""
    men = sum(k * len(b.pieces(p, c)) for p, k in _VALUE.items() if p != chess.PAWN for c in (True, False))
    return men <= 26 and not (b.pieces(5, True) and b.pieces(5, False) and men > 18)


def _ending_name(b: chess.Board) -> str:
    """"the rook ending": both sides have the same one kind of piece; "the pawn ending": none; else "the endgame"."""
    has = [{p for p in (5, 4, 3, 2) if b.pieces(p, c)} for c in (True, False)]
    if not has[0] and not has[1]:
        return "the pawn ending"
    if has[0] == has[1] and len(has[0]) == 1:
        return f"the {chess.piece_name(next(iter(has[0])))} ending"
    if has[0] | has[1] == {3} | {2} and all(len(x) == 1 for x in has):
        return "the ending with bishop against knight"
    return "the endgame"


# ── STORY-1: the words ───────────────────────────────────────────────────────

def _which(text: str, move: str) -> str | None:
    """'24...Rd8 left your rook hanging' as '24...Rd8, which left your rook hanging'."""
    return f"{move}, which {text[len(move) + 1:]}" if text.startswith(move + " ") else None


def _time(x: float) -> str:
    x = int(x)
    return f"{x} second{'s' if x != 1 else ''}" if x < 60 else R.clock_text(x)


_PAST = {"wins": "won", "hits": "hit", "forks": "forked", "falls next": "fell next", "lets": "let", "allows": "allowed", "blocks": "blocked", "uncovers": "uncovered", "attacks": "attacked", "pins": "pinned", "takes": "took"}
_MEN = {"queen": 9, "rook": 5, "bishop": 3, "knight": 3, "piece": 3, "pawn": 1, "exchange": 2}
_NUM = {"two": 2, "three": 3, "four": 4}


def _worth(text: str) -> int:
    """The points of material a clause says are won: "a rook and a pawn for the knight" is 3."""
    def add(x: str) -> int:
        return sum(_MEN[m[2]] * _NUM.get(m[1] or "", 1) for m in re.finditer(r"(?:\b(two|three|four) )?\b(queen|rook|bishop|knight|piece|pawn|exchange)s?\b", x))
    a, _, b = text.partition(" for ")
    return add(a) - add(b)


class _Teller:
    def __init__(self, s: Shape, you: str | None, cards: Mapping[int, str | None]) -> None:
        self.s, self.v, self.you, self.cards, self.silent = s, s.v, you, cards, []
        self.hushed: set[int] = set()            # a reply already told as "but Black played …": its own card would say the same miss again

    def won(self, i: int, plies: int = 9) -> int:
        """The most the other side gained in material on a settled board within the next *plies* half-moves, and still had two of its own moves later."""
        s, foe = self.s, OTHER[self.v.mover(i)]
        had = _material(s.boards[i], foe)
        q = [j for j in range(i + 2, min(i + 2 + plies, self.v.n) + 1) if not s.captured[j - 1] and (j == self.v.n or not s.captured[j])]
        if not q:
            q = [self.v.n] if i + 2 + plies >= self.v.n else []
        return max((_material(s.boards[j], foe) - had for j in q), default=0)

    def why(self, i: int) -> str | None:
        """`reason`, held to what the game did: a piece said to fall fell for something, a line that was played is told as played, and in the past."""
        v = self.v
        r = reason(self.cards.get(i), v, i, self.you)
        if r is None or "—" in r or "discovered check:" in r or r.endswith(" hanging"):
            return None
        m, foe = v.label(i), self.who(OTHER[v.mover(i)])
        nxt = v.label(i + 1) if i + 1 < v.n else None
        r = r.replace(", which was not played", f", which {foe} missed")
        r = re.sub(rf"^after ({_MV}) (you|White|Black) could mate in (\d+), which (?:you|White|Black) missed$", r"after \1 \2 missed a mate in \3", r, flags=re.I)
        if (x := re.match(rf"after {re.escape(m)} (?:you|White|Black) could win .+?(?:: |, starting with )({_MV})", r, re.I)) and x[1] == nxt:
            return None                          # played, and it did not win so much
        if (x := re.fullmatch(rf"after {re.escape(m)} (?:you|White|Black) could mate in (\d+)", r, re.I)) and v.termination == "checkmate" and OTHER[v.mover(i)] == v.winner and v.n - i <= 2 * int(x[1]):
            r = f"{m} allowed mate in {x[1]}"
        r = re.sub(rf"\blet (you|White|Black) take (.+?), and \1 took it with ({_MV})$", r"let \1 take \2 with \3", r)
        if (x := re.fullmatch(rf"after ({_MV}) (?:you|White|Black) could win the (queen|rook|bishop|knight)", r, re.I)) and self.won(i) >= 2:
            r = f"{x[1]} let {foe} win the {x[2]}"
        for who, man_ in re.findall(r"\b(your|White's|Black's) (queen|rook|bishop|knight)\b", r):         # a piece that is not on the board (a pawn about to queen)
            c = {"White's": True, "Black's": False}.get(who, self.you == "white")
            if not self.s.boards[i + 1].pieces(chess.PIECE_NAMES.index(man_), c) and not self.s.boards[i].pieces(chess.PIECE_NAMES.index(man_), c):
                return None
        man = re.search(r"\b(?:queen|rook|bishop|knight|exchange)s?\b", r)
        miss = bool(re.search(rf", but (?:you|White|Black) played {_MV}$", r))
        # the card's capture and the game's are two: the game's is told
        r = re.sub(rf"(?:: | \(|, starting with ){_MV}\)?(, and (?:you|White|Black) took it with )", r"\1", r)
        if x := re.fullmatch(rf"after ({_MV}), ({_MV}) wins ((?:(?! and hits | and attacks |, which)[^:])+?)(?:, and (?:you|White|Black) took it with ({_MV})|, but (.+? played {_MV}))?", r, re.I):
            r = f"{m} let {foe} win {x[3]}" + (f": {x[2]}, but {x[5]}" if x[5] else f" with {x[4] or x[2]}")
        elif x := re.fullmatch(rf"(?:after {re.escape(m)} (?:you|White|Black) could win|{re.escape(m)} let (?:you|White|Black) win) (.+?), and (?:you|White|Black) took it with ({_MV})", r, re.I):
            r = f"{m} let {foe} win {x[1]} with {x[2]}"
        elif (x := re.fullmatch(rf"after {re.escape(m)} (?:you|White|Black) could win (.+?)((?:: |, starting with ){_MV})", r, re.I)) and nxt and nxt in x[2] and self.won(i) >= max(1, min(_worth(x[1]) - 1, PIECE)):
            r = f"{m} let {foe} win {x[1]}{x[2]}"
        elif (x := re.fullmatch(rf"after {re.escape(m)} (?:you|White|Black) could mate in (\d+)", r, re.I)) and v.termination == "checkmate" and v.loser == v.mover(i) and v.n - i - 1 <= 2 * int(x[1]):
            r = f"{m} allowed mate in {x[1]}"
        r = re.sub(r"\b(" + "|".join(_PAST) + r")\b(?! (?:was|were))", lambda k: ("would have won" if k[1] == "wins" and miss else _PAST[k[1]]), r)
        if man and not miss and " missed " not in r and not re.search(r"\b(?:could|mate)\b", r) and self.won(i) < max(1, _worth(r) - 1 if " win " in r else PIECE - 1 if not re.search(r"\bpawn\b", r) else 1):
            return None                          # told as won, and the board does not show it: a trade
        if miss and " mate" not in r and v.loss(i + 1) < STEP and self.won(i) >= (PIECE - 1 if man else 1):       # won another way: neither a miss nor the card's own line
            r = re.sub(rf"(?:(?:: | \(|, starting with ){_MV}\)?)?, but (?:you|White|Black) played {_MV}$", "", r)
        return r

    def fell(self, first: bool, since: int = -1) -> tuple[int | None, tuple | None]:
        """What the winner won, the first piece or the most: (the move that lost it, where its card says how; else the gain, as the boards show it)."""
        got = [g for g in self.s.gains(self.v.winner, 2) if g[4] > self.s.tip] if first else []        # a piece for a pawn is a piece where the first is asked
        got = [g for g in got or self.s.gains(self.v.winner) if g[1] > since]
        got = [g for g in got if (_material(self.s.boards[g[5]], self.v.winner)) < PIECE]          # a piece ahead already: this one did not win the game
        if not got:
            return None, None
        g = got[0] if first else max(got, key=lambda q: q[0])
        i = next((i for i in g[3] if (r := self.why(i)) and re.search(r"\b(?:queen|rook|bishop|knight|exchange)s?\b", r)), None)
        return (i, None) if i is not None else (None, g)

    def haul(self, side: str, g: tuple, told: str = "") -> list[Clause]:
        what = g[2]
        if self.v.label(g[1]) in told:           # the capture was named already
            what = re.sub(rf"(?:, starting)? with {_MV}$", f" by move {self.v.number(g[4] - 1)}", what)
        return [Clause(f"{self.who(side)} won {what}", f"board[{g[4]}]", g[1])]

    def lost_before(self, i: int) -> bool:
        """Its side already stood losing for two positions, after it last stood level: this move did not leave it so."""
        side, at = self.v.mover(i), self.s.at
        return any(at(side, j) <= FAR_BEHIND and at(side, j + 1) <= FAR_BEHIND for j in range(min(i, self.s.one_sided_since(side)), i - 1))

    def who(self, side: str) -> str:
        return _who(side, self.you)

    def was(self, side: str) -> str:
        return _was(side, self.you)

    def stands(self, side: str, j: int) -> str:
        return self.band(self.s.at(side, j))

    @staticmethod
    def band(x: float) -> str:
        return "winning" if x >= R.DECIDED else "better" if x >= AHEAD else "level" if x > 1 - AHEAD else "worse" if x > 1 - R.DECIDED else "losing"

    def turn(self, i: int, said: str | None = None) -> str:
        """Move i with its reason, else what it did to its side's standing. *said*: the word just used for how that side stood before it."""
        v, side, m = self.v, self.v.mover(i), self.v.label(i)
        if (r := self.why(i)) and i not in self.hushed:
            if re.search(rf", but (?:you|White|Black) played {_MV}$", r):
                self.hushed.add(i + 1)
            return r
        self.silent.append(i)
        a, b = self.stands(side, i), self.band(self.s.after(side, i))
        if b == "level":
            return f"{m} gave it back" if said == "winning" else f"{m} left the game level"
        if a == b:
            return f"{m} made things worse for {self.who(side)}"
        if _RANK[b] > 2:
            return f"{m} gave some of it back" if said == "winning" else f"{m} gave some of the lead back"
        return f"{m} left {self.who(side)} {b}"

    def field(self, i: int) -> str:
        return f"standing[{i}], standing[{i + 1}]" if i in self.silent else f"card[{i}]"

    def until(self, before: str, i: int, said: str | None = None) -> list[Clause]:
        """'<before> until 24...Rd8, which …'."""
        t = self.turn(i, said)
        if t.endswith((" gave it back", " gave some of it back")):
            return [Clause(f"{before} until {t}", f"standing[{i}], standing[{i + 1}]", i)]
        return [Clause(f"{before} until {self.joined(i, t)}", f"standing[..{i}], {self.field(i)}", i)]

    def joined(self, i: int, t: str | None = None) -> str:
        """Move i's text as the end of a sentence that began before it: "24...Rd8, which left …", "24...Rd8, after which you could …"."""
        t, m = t or self.turn(i), self.v.label(i)
        if t.lower().startswith(f"after {m}, ".lower()):
            return f"{m}: {t[len(m) + 8:]}"
        if t.lower().startswith(f"after {m} ".lower()):
            return f"{m}, after which {t[len(m) + 7:]}"
        return t if t.startswith(m + " missed ") or ", which" in t and " did not " not in t else _which(t, m) or f"move {self.v.number(i)}: {t}"

    def rest(self, picks: list[int], prev: int | None, back_in: bool = True) -> list[list[Clause]]:
        """The later moves, one sentence each, the way back in between said where the standing rose."""
        out, again, seen = [], False, {self.turn(prev).split(" ", 1)[1]} if prev is not None else set()
        for i in picks:
            t = self.turn(i)
            said = t.split(" ", 1)[1]
            if said in seen and i in self.silent:
                side = self.v.mover(i)
                last = max((q for q in [prev, *picks] if q is not None and q < i), default=0)
                t = t + " again" if any(self.s.at(side, j) >= 0.45 for j in range(last + 2, i + 1)) else f"{self.v.label(i)} made it worse still"
            seen.add(said)
            back = _between(self.v, prev, i, self.you) if back_in and prev is not None and self.v.mover(prev) == self.v.mover(i) and ", but " not in t and i - prev <= 16 and any(self.s.at(self.v.mover(i), j) >= 0.45 for j in range(prev + 2, i + 1)) else None
            if back and again:
                back = Clause(back.text.replace(" back in at ", " back in again at "), back.field, back.ply)
            m = self.v.label(i)
            if not back and out and out[-1][-1].text.endswith(f" played {m}") and t.startswith(f"{m} left "):
                out[-1].append(Clause(f", which {t[len(m) + 1:]}", self.field(i), i))
            else:
                out.append([back, Clause(", but " + t, self.field(i), i)] if back else [Clause(t, self.field(i), i)])
            prev, again = i, again or bool(back)
        return out

    def idle(self, i: int) -> bool:
        """A move with no reason to give that did not change its side's word: nothing to tell while another is named."""
        side = self.v.mover(i)
        return not self.why(i) and (_RANK[self.band(self.s.after(side, i))] >= _RANK[self.stands(side, i)] or self.lost_before(i) or i + 2 <= self.v.n and _RANK[self.band(self.s.at(side, i + 2))] >= _RANK[self.stands(side, i)])

    def ended(self, i: int | None, spell: tuple) -> list[Clause]:
        """'White was winning until 36.Nd2, …': the move that ended a spell; where none did, how long it lasted."""
        x, a, z = spell
        w, now = self.s.stood(spell), self.stands(x, i if i is not None else z)
        if i is None:
            return [Clause(f"{self.was(x)} {w} " + ("until the last moves" if z >= self.v.n - 3 else f"until about move {self.v.number(z)}"), f"standing[{a}..{z}]", z)]
        if w == "winning" and now != "winning":
            won = max((j for j in range(a, i + 1) if self.s.at(x, j) >= R.DECIDED), default=a)
            c = max((k for k in range(max(a, won - 2), i) if self.v.mover(k) == x and self.s.at(x, k) >= R.DECIDED - 0.02 > self.s.after(x, k)), key=self.v.loss, default=None)
            t = self.turn(i)
            if c is not None and self.v.loss(c) > self.v.loss(i) and t.startswith(self.v.label(i) + " ") and ", but " not in t:
                return [Clause(f"{self.was(x)} winning until {self.v.label(c)} gave some of it back", f"standing[{c}], standing[{c + 1}]", c), Clause(f", and {t}", self.field(i), i)]
            return self.until(f"{self.who(x)} had been winning and {self.was(x).rsplit(' ', 1)[1]} still better", i, "better")
        return self.until(f"{self.was(x)} {w if now == 'winning' else 'better'}", i, w)

    def attack(self, named: bool) -> Clause:
        """The mate, and the material it was given at, both before and after the mating move. *named*: the sentence before names the mate already."""
        s, v, l = self.s, self.v, self.v.loser
        whose = "your" if l == self.you else f"{NAME[l]}'s"
        d = [_material(s.boards[-2], l), _material(s.boards[-1], l)]
        up = lead(s.boards[-1], l) if min(d) >= PIECE else None
        how = f", though {self.was(l)} {up}" if up else " with material about level" if max(map(abs, d)) < PIECE else ""
        text = f"decided it{', with' + how[5:] if how[:5] == ' with' else how}" if named else f"decided it: {v.label(v.n - 1)} was mate{how}"
        return Clause(f"the attack on {whose} king {text}", f"termination, board[{v.n - 1}], board[{v.n}]")

    def material(self, a: int, board: bool = False, after: int = 0) -> list[Clause] | None:
        """What the winner was ahead by once the game was decided, on a settled board that stayed so at the end."""
        v, w = self.v, self.v.winner
        j = self.s.settled(a)
        if j is None or j > v.n - 2:
            return None
        x = lead(self.s.boards[j], w)
        if x is None:
            if not board:                        # too mixed to say there: the next settled position within eight moves where it is not
                k = next((k for k in range(j + 1, min(j + 16, v.n - 1)) if self.s.settled(k) == k and lead(self.s.boards[k], w)), None)
                return [Clause(f"by move {v.number(k)} {self.was(w)} {lead(self.s.boards[k], w)}", f"board[{k}]", k)] if k is not None else None
            c = w == "white"
            b = self.s.boards[j]
            far = [q for q in F.passed(b, c) if F.rel_rank(q, c) >= 4]
            if far:
                x = f"a passed pawn on {chess.square_name(max(far, key=lambda q: F.rel_rank(q, c)))}"
            elif F.bishop_pair(b, c) and not F.bishop_pair(b, not c):
                x = "the two bishops"
            elif F.open_file_held(b, c):
                x = f"the open {chess.FILE_NAMES[F.open_file_held(b, c)[0]]}-file"
            return [Clause(f"by move {v.number(j)} {self.who(w)} had {x}", f"board[{j}]", j)] if x else None
        while (k := next((k for k in range(j - 1, a - 13, -1) if k > max(0, after) and self.s.settled(k) == k), None)) is not None and lead(self.s.boards[k], w) == x:
            j = k                                # since when, not merely by when
        return [Clause(f"by move {v.number(j)} {self.was(w)} {x}", f"board[{j}]", j)]


def _close(s: Shape, a: int, z: int) -> str:
    """How even the game was over positions a to z: "level" by the report's band throughout, else "close"."""
    return "level" if all(s.v.word("white", j) in ("level", None) for j in range(a, z + 1)) else "close"


def _drawn(v: View, you: str | None) -> str:
    """`ending`'s sentence for a draw, "by repetition" read from the board where the stored word does not say."""
    said = ending(v, you).text
    if said.startswith("the game was drawn at move"):
        b = chess.Board(v.p[0].fen)
        for p in v.p:
            b.push_uci(p.played)
        if b.is_repetition(3):
            return said.replace("drawn at", "drawn by repetition at")
    return said


def _bare(v: View, s: Shape, you: str | None) -> str | None:
    """A draw by a flag against a bare king: stored as insufficient material, with the board and the clocks saying which side had what."""
    if v.termination != "insufficient material" or v.final.is_insufficient_material() or len(s.clocks) < v.n:
        return None
    for x in OTHER:
        c = next((s.clocks[i] for i in range(v.n - 1, -1, -1) if v.mover(i) == x), None)
        if c is not None and c <= 1 and not (len(v.final.pieces_mask(chess.KING, x != "white") and [q for q in chess.SQUARES if (m := v.final.piece_at(q)) and m.color == (x != "white")]) == 1):
            return f"{_who(x, you)} ran out of time at move {v.number(v.n - 1)}, but {_who(OTHER[x], you)} had too little left to mate, which is a draw"
        if c is not None and c <= 1:
            return f"{_who(x, you)} ran out of time at move {v.number(v.n - 1)} against a bare king, which is a draw"
    return None


def _off_end(v: View, you: str | None) -> str:
    verb = {"timeout": "ran out of time", "abandonment": "left the game", "resignation": "resigned"}.get(v.termination, "lost")
    return f"{_who(v.loser, you)} {verb} at move {v.number(v.n - 1)}"


def telling(moves: Sequence, *, game_plies: int, result: str, termination: str, you: str | None, cards: Mapping[int, str | None], clocks: Sequence[float | None] = ()) -> tuple[Story | None, tuple[str, ...]]:
    """(the story, the characters it says): what kind of game it was and how it was decided, the moves that show it, the end. Where no character holds, or the
    moves it needs cannot all be named, `story`'s text and no character. *cards*: as `story`'s, for the moves of `named`."""
    plain = lambda: (story(moves, game_plies=game_plies, result=result, termination=termination, you=you, cards=cards), ())       # noqa: E731
    v = View(moves, game_plies=game_plies, result=result, termination=termination)
    if not v.complete:
        return None, ()
    s = Shape(v, clocks)
    ks = kinds(s)
    base = next((k for k in BASE if k in ks), None)
    if base is None:
        return plain()
    for less in range(4):                        # too long: the extras go first, then the smallest move
        t = _Teller(s, you, cards)
        got = _told_board(t, ks, base, less) if v.winner and not v.off_the_board else _told_open(t, ks, base, less)
        if got is None:
            return plain()
        x = _finish(got[0], got[1], t.silent)
        if len(x.sentences) <= TOLD_SENTENCES and words(x) <= TOLD_WORDS:
            return x, tuple(k for k in (*BASE, "both ways", "king", "ending", "pawn") if k in got[2])
    return plain()


def named(moves: Sequence, *, game_plies: int, result: str, termination: str) -> list[int]:
    """Every move `telling` or `story` may name: the cards to make."""
    v = View(moves, game_plies=game_plies, result=result, termination=termination)
    if not v.complete:
        return []
    s = Shape(v)
    got = {*deciding(v), *needed(v), *(i for i in range(max(0, s.tip - 3), min(v.n, s.tip + 1)) if v.loss(i) >= TIPPED), *(q[0] for q in s.transitions() if q[0] is not None), *(i for x in OTHER for q in s.gains(x) for i in q[3])}
    if v.loser is not None and not v.off_the_board:
        got |= {*swing_picks(s)[0]} | {i for i in (last_turn(v), max((i for i in range(v.n) if v.mover(i) == v.loser and not v.dead(i)), key=v.loss, default=None)) if i is not None}
    return sorted(got)


def _told_open(t: _Teller, ks: set[str], base: str, less: int):
    """A game nobody lost on the board: drawn, or over on the clock, by leaving or by resigning a position that was not lost. The board first, then the end (U8)."""
    v, s = t.v, t.s
    used, at = {base}, "termination"
    end = _off_end(v, t.you) if v.loser else _bare(v, s, t.you) or _drawn(v, t.you)
    final = t.stands(v.loser, v.n) if v.loser else None
    T: list = []
    for i, sp, y, at_ in s.transitions():
        if i is None or t.why(i) or t.stands(v.mover(i), i) != t.band(s.after(v.mover(i), i)) and (sp or t.band(s.after(v.mover(i), i)) != "level"):
            T.append((at_, i, sp, y, None))
    # how a won game was won: the piece that fell, where no move told says it
    S = s.spells()
    for x, a, z in [q for q in S if s.stood(q) == "winning"] + ([(v.winner and v.loser, v.n, v.n)] if v.loser and final in ("winning", "better") and not (S and S[-1][0] == v.loser) else []):
        got = [g for g in s.gains(x) if a - 6 <= g[1] <= z + 1 and _material(s.boards[g[5]], x) < PIECE]
        if not got or any(i is not None and v.mover(i) != x and re.search(r"\b(?:queen|rook|bishop|knight|exchange)s?\b", t.why(i) or "") for _a, i, _s, _y, _g in T):
            continue
        g = max(got, key=lambda q: q[0])
        c = next((i for i in g[3] if re.search(r"\b(?:queen|rook|bishop|knight|exchange)s?\b", t.why(i) or "")), None)
        T = [q for q in T if not (q[1] is not None and q[2] is None and q[3] == x and not t.why(q[1]))]              # its silent beginning gives way
        T.append((c, c, None, x, None) if c is not None else (g[1], None, None, x, g))
    T = sorted({q[0]: q for q in T}.values(), key=lambda q: q[0])
    while len(T) > max(1, CAP - less):
        k = next((k for k, q in enumerate(T) if q[2] is None and q[1] is not None and not t.why(q[1])), 0)
        T.pop(k)
    if not T and (v.loser is None or final in ("winning", "better")):
        return None                              # a side stood well, and no move to name: STORY-0's
    had = [x for x in OTHER if x != v.winner and any(y == x and z - a + 1 >= LETGO_HELD for y, a, z in s.runs(LETGO_HIGH))]
    where = f" in {_ending_name(s.boards[-1])}" if "ending" in ks and _few(s.boards[-1]) else ""
    out: list[list[Clause]] = []
    # the kind of game
    if "both ways" in ks:
        used |= {"swing", "both ways"}
        out.append([Clause("a back-and-forth game", "standing[..]")])
    elif "let go" in ks and had:
        both = min(s.best("white"), s.best("black")) >= R.DECIDED
        won = any(y == had[0] and z - a >= 1 for y, a, z in s.runs(R.DECIDED))
        out.append([Clause(f"both sides were winning at some point, and neither won it{' on the board' if v.loser else ''}" if both else "both sides stood better at some point, and neither won it" if len(had) > 1 else
                           f"{t.who(had[0])} had {'a won game' if won else 'the better of this one'} and did not win it", "standing[..], termination")])
    elif not T and final == "level" and v.n < 30 and max(abs(x - 0.5) for x in s.mid) <= 0.12 and abs(_material(s.boards[-1], "white")) < PIECE:
        return [[Clause("nothing had happened yet: the game was level all the way", f"standing[..{v.n}]")], [Clause(end, at)]], (), used
    elif not T and final == "level" and max(abs(x - 0.5) for x in s.mid) <= LEVEL_DEV and v.n >= 30:
        used |= ({"quiet"} if "quiet" in ks else set()) | ({"ending"} if where else set())
        return [[Clause(f"a {'quiet, ' if 'quiet' in ks else ''}level game from start to finish", f"standing[..{v.n}]")], [Clause(f"nothing on the board had decided it{where and ', even' + where + ','} when {end}", at)]], (), used
    elif v.loser is None:
        out.append([Clause("a mostly level game" if sum(abs(x - 0.5) < 0.1 for x in s.mid) >= 0.6 * (v.n + 1) else "neither side won this one, though it was not level throughout", "standing[..]")])
    elif v.termination == "timeout":
        out.append([Clause("the clock decided this one, not the board", "termination")])
    elif final == "level":
        out.append([Clause("the board did not decide this one", f"standing[{v.n}]")])
    else:
        out.append([Clause("the result went against the board", f"termination, standing[{v.n}]")])
    # the moves
    for k, (_at, i, sp, y, g) in enumerate(T):
        if g:
            now = t.haul(y, g, " ".join(c.text for x in out for c in x))
        elif sp:
            now = t.ended(i, sp)
        elif k == 0 and all(abs(x - 0.5) <= LEVEL_DEV for x in s.mid[: i + 1]):
            now = t.until("the game was level", i)
        else:
            now = [Clause(t.turn(i), t.field(i), i)]
        out.append(now)
    # the end
    if v.loser is None:
        out.append([Clause(end, at)])
    elif final == "level":
        used |= {"ending"} if where else set()
        out.append([Clause(f"{'it' if out[-1][-1].ply is None else 'the game'} was level{where}", f"standing[{v.n}]"), Clause(f" when {end}", at)])
    else:
        used |= {"ending"} if where else set()
        q = T[-1] if T else None                 # what was told last has the other side better, or nobody: the standing at the end is news
        news = q is not None and (q[3] != v.loser if q[4] or q[1] is None else t.band(s.after(v.mover(q[1]), q[1])) not in (("better", "winning") if v.mover(q[1]) == v.loser else ("worse", "losing")))
        out.append([Clause(f"{'by the end ' if news else ''}{t.was(v.loser)} {final}{where}", f"standing[{v.n}]"), Clause(f" but {end.split(' ', 1)[1]}", at)])
    return out, [q[1] for q in T if q[1] is not None], used


def last_turn(v: View) -> int | None:
    """The loser's largest loss after it last stood level: the move after which it never did again. None where that did not settle the game."""
    end = v.pnr if v.pnr is not None else v.n
    a = next((j for j in range(end, -1, -1) if (v.low(v.loser, j) or 0) >= LEVEL), None)
    c = [i for i in range(a or 0, end) if v.mover(i) == v.loser and v.loss(i) >= LEAST and not v.dead(i)]
    i = max(c, key=v.loss, default=None)
    return i if i is not None and settles(v, i) else None


def _told_many(t: _Teller, ks: set[str], base: str):
    """A game lost by more moves than a story can name: its kind, how often it turned, and the one move that is a fact about all of them (the last turn, the costliest)."""
    v, s, w, l = t.v, t.s, t.v.winner, t.v.loser
    end, used = ending(v, t.you), {base}
    if end is None:
        return None
    if base == "swing":
        i = last_turn(v)
        seq = [x for x, _, _ in s.runs(AHEAD)]
        n = sum(a != b for a, b in zip(seq, seq[1:]))
        if i is None or n < 2:
            return None
        if "both ways" in ks:
            used.add("both ways")
        head = [Clause("a back-and-forth game" if "both ways" in ks else "the lead kept changing hands" if n > 2 else "the lead changed hands twice", "standing[..]")]
        if n > 2:
            head.append(Clause(f": {f'the lead changed hands {_COUNT.get(n, n)} times' if 'both ways' in ks else f'{_COUNT.get(n, n)} times in all'}", "standing[..]"))
        x = t.turn(i)
        out = [head, [Clause(f"the last turn came with {t.joined(i, x)}", f"standing[..{i}], {t.field(i)}", i)]]
    else:
        lost = [i for i in range(v.pnr if v.pnr is not None else v.n) if v.mover(i) == l and v.loss(i) >= LEAST and not v.dead(i)]
        if len(lost) <= CAP:
            return None
        i = max(lost, key=v.loss)
        if abs(i + 1 - s.tip) <= 2 or v.after(l, i + 1) not in ("worse", "losing") or any((v.low(l, j) or 0) >= LEVEL for j in range(i + 2, v.n + 1)):
            return None                          # the costliest move was not one the game was lost with
        if base == "one side":
            head = [Clause("a one-sided game", "standing[..]"), Clause(f": {t.was(w)} better {'from the start' if s.tip <= 2 else f'from move {v.number(s.tip)} on'}", f"standing[{s.tip}..]")]
        elif base == "level":
            head = [Clause(f"a {_close(s, 0, s.tip - 1)} game until move {v.number(s.tip - 1)}", f"standing[..{s.tip - 1}]")]
        else:
            return None
        out = [head, [Clause(f"no single move decided it: {t.who(l)} made {_COUNT.get(len(lost), len(lost))} costly moves, the worst of them {t.joined(i)}", "swing[..]", i)]]
    if "king" in ks:
        used.add("king")
        out.append([t.attack(v.label(v.n - 1) in out[-1][-1].text)])
    elif not (v.termination == "checkmate" and v.label(v.n - 1) in out[-1][-1].text):
        out.append([end])
    return out, [i], used


def swing_picks(s: Shape) -> tuple[list[int], tuple | None]:
    """A lost game the loser once stood better in: the move that ended its last such spell, then its largest later losses until one settles the game; and that spell."""
    v = s.v
    last = next((x for x in reversed(s.transitions()) if x[1] and x[1][0] == v.loser), None)
    if last is None:
        return [], None
    got = [last[0]] if last[0] is not None else []
    while not (got and settles(v, max(got))) and len(got) < CAP:
        c = [i for i in range(max([last[3], *got]) + 1, v.pnr if v.pnr is not None else v.n) if v.mover(i) == v.loser and v.loss(i) >= LEAST and not v.dead(i)]
        if not c:
            break
        got.append(max(c, key=v.loss))
    return got, (last[0], last[1])


def _told_board(t: _Teller, ks: set[str], base: str, less: int):
    """A game lost on the board."""
    v, s, w, l = t.v, t.s, t.v.winner, t.v.loser
    bits = small_gains(v)
    turned, spell = swing_picks(s) if base == "swing" and not bits else ([], None)
    g, gone = (None, None) if bits else t.fell(base == "one side", turned[0] if turned else spell[1][2] if spell else -1)
    if turned and not settles(v, max(turned)) and not (g is not None and g > turned[0]) and gone is None:
        return _told_many(t, ks, base)
    picks = [] if bits else turned or needed(v)
    if base == "one side" and not bits:          # the one move it tipped with
        c = max((i for i in range(max(0, s.tip - 3), min(v.n, s.tip + 1)) if v.mover(i) == l and v.loss(i) >= TIPPED), key=v.loss, default=None)
        if c is not None and c not in picks:
            picks = sorted([*picks, c])
            if len(picks) > CAP:
                picks = sorted(sorted(picks, key=lambda i: (i in (c, picks[-1]), v.loss(i)))[1:])
    if not picks and not bits:
        if g is not None and s.one_sided_since(l) <= g + 1:
            picks = [g]
        elif gone is None or base != "one side" or s.one_sided_since(l) > gone[1] + 1:
            return _told_many(t, ks, base)
    if less == 3 and len(picks) > 1:
        small = min(picks, key=v.loss)
        if settles(v, max(i for i in picks if i != small)):
            picks = [i for i in picks if i != small]
    keep = [i for i in picks if not t.idle(i) or spell and i == spell[0]]
    if g is not None and g not in picks and s.one_sided_since(l) <= g + 1 and (not turned or g > turned[0]):
        keep = sorted([*keep, g])                # the move that lost a piece, in a game already going that way
        if len(keep) > CAP:
            keep = sorted(sorted(keep, key=lambda i: (i == g or i == keep[0], v.loss(i)))[1:])
        picks = keep
    elif keep and settles(v, max(keep)):
        picks = keep
    used, out = {base}, []
    quiet = "quiet" in ks and base in ("level", "quiet")
    pnr = v.pnr if v.pnr is not None else v.n
    ended = "ending" in ks and s.end is not None and (picks[0] if picks else pnr) >= s.end
    where = _ending_name(s.boards[picks[0] if picks else min(pnr, v.n)]) if ended and _few(s.boards[picks[0] if picks else min(pnr, v.n)]) else None
    if bits:
        k, of, a, z = bits
        j = max(range(v.n), key=lambda j: min(v.low(l, j) or 0, v.low(l, j + 1) or 0))
        q = max(0, s.tip - 1)
        kind = "a quiet positional game" if quiet else f"a game decided in {where}" if where else "a one-sided game" if base == "one side" else f"a {_close(s, 0, q)} game until move {v.number(q)}" if a < BIT_FROM else None
        if base == "swing":
            if a < BIT_FROM:
                return None
            top = v.word(l, j)
            if top is None or _RANK[top] < 3:
                return None
            kind, start = None, Clause(f"{t.was(l)} {top} at move {v.number(j)}, but {t.who(w)} turned it around bit by bit", f"standing[{j}], swing[{a}..{z}]")
        else:
            used |= ({"quiet"} if quiet else set()) | ({"ending"} if where and not quiet else set())
            start = Clause((f"{kind} that {t.who(w)} won bit by bit" if kind else f"{t.who(w)} won this one bit by bit") if a >= BIT_FROM else kind, f"swing[{a}..{z}]")
        out.append([start, Clause(f": no single move decided it, but {t.who(l)} gave a little away on {k} of {of} moves between {a} and {z}", "swing[..]")])
        gain = t.material(pnr, True)
        if gain and less < 2:
            out.append(gain)
    else:
        if base == "one side":                   # two silent moves with one text: the first
            says = [t.turn(i).split(" ", 1)[1] if t.why(i) is None else None for i in picks]
            picks = [i for k, i in enumerate(picks) if says[k] is None or says[k] not in says[:k] and (says[k] != "left the game level" or len(picks) == 1)]
            t.silent = []
        first = picks[0] if picks else max(s.tip, 2)
        word = v.word(l, first) if picks else None
        rest = picks[1:]
        late = "ending" in ks and s.end is not None and bool(picks) and picks[-1] >= s.end and (v.pnr is None or v.pnr >= s.end)
        inside = f" in {_ending_name(s.boards[picks[-1]])}" if late and _few(s.boards[picks[-1]]) else ""
        if base == "swing":
            both = "both ways" in ks
            if both:
                used |= {"both ways"} | ({"ending"} if inside else set())
                more = f", settled{inside}" if inside else ": both sides were winning at some point" if min(s.best(w), s.best(l)) >= R.DECIDED else ""
                out.append([Clause("a back-and-forth game" + more, "standing[..]")])
            if spell or word and _RANK[word] > 2:
                here = f" in {_ending_name(s.boards[first])}" if inside and first >= (s.end or v.n) and _few(s.boards[first]) else ""
                used |= {"ending"} if here else set()
                head = "" if both else f"{t.who(w)} turned this one around{here}: " if w == t.you or t.you is None else f"the game turned around{here}: "
                out.append([*([Clause(head.rstrip(), "standing[..]")] if head else []), *(t.ended(*spell) if spell else
                                                                                      [Clause(f"{t.was(l)} {word} at move {v.number(first)}", f"standing[{first}]", first), Clause(f", but {t.turn(first)}" if ", but " not in t.turn(first) else f". {t.turn(first)[0].upper()}{t.turn(first)[1:]}", t.field(first), first)])])
            else:
                j = max(range(v.n), key=lambda j: min(v.low(l, j) or 0, v.low(l, j + 1) or 0))
                top = v.word(l, j)
                if not both:
                    if top is None or _RANK[top] < 3:
                        return None
                    out.append([Clause(f"{t.was(l)} {top} at move {v.number(j)}", f"standing[{j}]", j), Clause(f", but {t.who(w)} turned the game around", f"standing[{v.n}]")])
                rest = picks
            if spell and spell[0] is None:       # no one move ended it: all of them come after
                rest = picks
        elif base == "one side":
            early = v.number(s.tip)
            if picks and first <= s.tip <= first + 2:
                x = t.turn(first)
                out.append([Clause(f"a one-sided game {'once' if x.startswith(v.label(first) + ' ') else 'from the moment of'} {x if x.startswith(v.label(first) + ' ') else t.joined(first, x)}", f"standing[{first + 1}..], {t.field(first)}", first)])
            else:
                since = "from the start" if s.tip <= 2 else f"from move {early} on"
                if first >= s.tip - 2:
                    more = [Clause(f": {t.was(w)} better {since}", f"standing[{s.tip}..]")]
                else:                            # a move named from before that: no "from move N on"
                    more = [] if any((v.low(l, j) or 0) >= AHEAD for j in range(v.n + 1)) else [Clause(f": {t.was(l)} never better", "standing[..]")]
                out.append([Clause("a one-sided game", "standing[..]"), *more])
                rest = picks
        else:                                    # level until it tipped, or quiet with nothing else to say
            how = _close(s, 0, first)
            name = {"level": "level", "close": "close"}[how]
            if first > s.tip + 1:
                q = max(0, s.tip - 1)
                since = f"{t.was(w)} better from then on" if all((v.word(w, j) or "better") in ("better", "winning") for j in range(s.tip, v.n + 1)) else None
                out.append([Clause(f"a {'quiet, ' if quiet else ''}{_close(s, 0, q)} game until move {v.number(q)}", f"standing[..{q}]"), *([Clause(f", and {since}", f"standing[{s.tip}..]")] if since else [])])
                rest = picks
            else:
                before = f"a quiet, {name} game" if quiet else f"{name} all the way into {where}," if where else f"a {name} game"
                out.append(t.until(before, first))
                used |= {"ending"} if where and not quiet else set()
            used |= {"quiet"} if quiet else set()
        out += t.rest(rest, first if rest is not picks else None, base != "one side")
        blow = max(picks, key=v.loss, default=None)
        c = s.clocks[blow] if blow is not None and blow < len(s.clocks) else None
        start = next((x for x in s.clocks if x is not None), None)
        if c is not None and start and c <= CLOCK_LOW * start and less < 2 and picks and blow == picks[-1] and v.label(v.n - 1) not in out[-1][-1].text:
            out.append([Clause(f"{t.who(l)} had {_time(c)} left by then", f"clock[{blow}]", blow)])
        if gone is not None and less < 2 and max((c.ply or 0 for c in out[0]), default=0) < gone[1] and not any(v.label(gone[1]) in c.text for x in out for c in x) and not any(gone[1] - 6 <= i <= gone[4] and re.search(r"\b(?:queen|rook|bishop|knight|exchange)s?\b", t.why(i) or "") for i in picks):
            k = next((k for k, x in enumerate(out) if k and max((c.ply or 0 for c in x), default=0) > gone[1]), len(out))
            out.insert(k, t.haul(w, gone))
        elif gone is None and picks and less < 1 and all(i in t.silent for i in picks) and "king" not in ks:
            gain = t.material(max(pnr, picks[-1] + 2), after=picks[-1] + 1)
            if gain:
                out.append(gain)
    end = ending(v, t.you)
    if end is None:
        return None
    q = _queened(s)
    if "king" in ks:
        used.add("king")
        out.append([t.attack(bool(out) and v.label(v.n - 1) in out[-1][-1].text)])
    elif out and v.termination == "checkmate" and v.label(v.n - 1) in out[-1][-1].text:
        if len(out) == 1:                        # the last move named gave the mate
            out.append([Clause(f"{t.who(w)} won by checkmate at move {v.number(v.n - 1)}", "termination")])
    elif "pawn" in ks and q == v.n - 1 and v.termination == "checkmate":
        used.add("pawn")
        out.append([Clause(f"{t.who(w)} queened a pawn with mate, {v.label(q)}", f"move[{q}], termination", q)])
    elif "pawn" in ks and q is not None and less < 2 and q > max((c.ply or 0 for x in out for c in x), default=0) + 1:
        used.add("pawn")
        out.append([Clause(f"{'your' if w == t.you else NAME[w] + chr(39) + 's'} pawn queened with {v.label(q)}", f"move[{q}]", q), Clause(f", and {end.text}", end.field)])
    elif v.termination == "checkmate" and any(v.label(v.n - 1) in c.text for x in out for c in x):
        out.append([Clause(f"{t.was(l)} checkmated at move {v.number(v.n - 1)}", "termination")])
    else:
        out.append([end])
    return out, picks, used
