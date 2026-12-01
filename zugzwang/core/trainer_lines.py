"""TRAINER-2 B and C (DESIGN.md "TRAINER-2"): the opening trainer's lines past their names, distinct lines, and an
opening's coverage. Pure apart from the sources it is given: no database, no engine process (the engine's verdicts come
in as `Checks`, filled by the sidecar's check runner or a tool).

**A line** starts as one ECO name's moves (`build_family_index`'s curated names, unchanged) and is extended ply by ply
(`extend`), to `CAP_PLIES` at most (move 12), while the theory holds:

- **The user's moves** (the colour trained), by a chain (B1, B7): the user's own choice saved for this opening and colour
  ("Use this move instead", B4); else the elite book's most played, when the elite book has at least `ELITE_MIN` games
  at the position; else strong Lichess games (2000+, the explorer's band files 8-11 at the user's speed), at least
  `STRONG_MIN`; else the engine's best move. Where the engine's verdicts are known (`Checks`), a move worse than an
  inaccuracy (win-probability loss above `WPL_INACCURACY`, depth 14) is passed over for the next most played that
  passes; when none passes, the next source in the chain.
- **The opponent's replies** (B1, B5): with replies "At your level" and the level files installed, the most common reply
  at the user's level when they hold at least `LEVEL_MIN` games at the position; else the elite book's most played
  (at least `ELITE_MIN`); else the line stops. "Main line (strong players)" reads the elite book only.

**The user's lines** (B4): where the opening's names part by the user's own move, the user plays one move (their
choice, else the move most of its lines play there); the names through the other moves
are alternatives, shown at that move (`alts`), not lines of the user's (`repertoire`).

**Distinct lines** (B2): lines whose extended moves are equal, or one a prefix of another, are one line; it keeps the
longest moves and the most general name (fewest named plies, then ECO, then name); the others are its "also known as".

**Coverage** (C): the family's lines form a tree from their common start (the root). A line's **own position** is the
first position after an opponent's move, on its moves, that no other line of the opening reaches. A game at the root is covered when the
opponent's moves keep it inside the learned lines' tree until it reaches a learned line's own position; at the user's
turns the game is taken to follow the user's move (a line that differs by the user's own move is an alternative, not
more coverage: the best one counts, not both). Exactly, `cov(root)` with

    cov(own position of line L) = 1 if L is learned, else 0
    cov(node, the user to move) = the largest cov(child) over the tree's children
    cov(node, the opponent to move) = sum over the tree's children of share(move) * cov(child)

where share(move) is the move's games over all games at the node in the coverage source (the user's level when
installed, else the elite book); a node neither source has games at splits evenly among the tree's children. Each game
is counted once (the own positions' subtrees are disjoint). A line's **weight** (its popularity, "18% of games") is the share of
games at the root whose opponent's moves reach its kept name's position, carried on to the opponent's next move when the
name ends on the user's own move (the line is weighed by the reply it is trained against) and at least to the first
opponent's move past the root; the user's own moves taken as played; in the coverage source. The
weights overlap where names nest (the Berlin Defense's games include its variations'); coverage does not. An opening's
lines are its distinct lines of at least `MIN_LINE_SHARE` (weighed again from their own common start when that is
deeper than the names': `build`), and every line the user has a schedule for (a line is never
hidden once trained).
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Callable, Iterable, Protocol, Sequence

import chess
import chess.polyglot

from zugzwang.core.classification import WPL_INACCURACY, win_prob

LINES_VERSION = 1
CAP_PLIES = 24              # move 12 for both colours
ELITE_MIN = 50              # games at a position in the elite book for its moves to count
LEVEL_MIN = 20              # games at a position at the user's level (the placement's bands summed)
STRONG_MIN = 50             # games at a position in strong Lichess games (2000+)
ENGINE_DEPTH = 14
ALT_MIN_SHARE = 0.03        # the user's other good moves shown: at least 3 % of the elite games at the position
ALT_MAX = 4
CANDIDATES_MAX = 6          # the most played moves the engine checks at a user's position
OTHERS_MIN_SHARE = 0.05     # the opponent's other replies shown: at least 5 % at the user's level
OTHERS_MAX = 3
MIN_LINE_SHARE = 0.005     # a line shown: at least 0.5 % of the games at the root reach its kept name's position
STRONG_BANDS = (8, 9, 10, 11)   # the explorer's bands for Lichess 2000-2199, 2200-2399, 2400-2599, 2600+


class Cancelled(Exception):
    """An engine check stopped before its end (`fill`'s progress callback raises it)."""


class Stats(Protocol):
    def stats(self, board: chess.Board) -> dict[str, int]: ...


class BookStats:
    """A Polyglot book's moves at a position, {uci: weight}; the hosted books' weight is games (`books.py`)."""

    def __init__(self, reader: chess.polyglot.MemoryMappedReader | None) -> None:
        self.reader = reader

    def stats(self, board: chess.Board) -> dict[str, int]:
        out: dict[str, int] = {}
        if self.reader is None:
            return out
        try:
            for e in self.reader.find_all(board):
                if e.weight > 0 and board.is_legal(e.move):
                    u = e.move.uci()
                    out[u] = out.get(u, 0) + e.weight
        except Exception:
            return {}
        return out


class ExplorerStats:
    """Explorer files' games at a position, summed over the files, {uci: games}."""

    def __init__(self, files: Sequence) -> None:
        self.files = list(files)

    def stats(self, board: chess.Board) -> dict[str, int]:
        from zugzwang.core.explorer import poly_key, poly_move
        if not self.files:
            return {}
        legal = {poly_move(board, m): m.uci() for m in board.legal_moves}
        key = poly_key(board)
        out: dict[str, int] = {}
        for f in self.files:
            for pm, n, _w, _d in f.moves(key):
                u = legal.get(pm)
                if u is not None and n > 0:
                    out[u] = out.get(u, 0) + n
        return out


class _Memo:
    """Stats by (source, position) within one build."""

    def __init__(self, src: Stats | None) -> None:
        self.src = src
        self._m: dict[int, dict[str, int]] = {}

    def __call__(self, board: chess.Board) -> dict[str, int]:
        if self.src is None:
            return {}
        k = chess.polyglot.zobrist_hash(board)
        hit = self._m.get(k)
        if hit is None:
            hit = self._m[k] = self.src.stats(board)
        return hit


@dataclass
class Sources:
    elite: Stats | None                 # the elite book (Polyglot), installed for everyone
    level: Stats | None = None          # the user's level (the placement's band files), when all installed
    strong: Stats | None = None         # Lichess 2000+ at the user's speed, when installed
    replies: str = "level"              # the opening's Replies: "level" (At your level) | "elite" (Main line)
    engine_fallback: bool = True        # the chain's last step, the engine's best move (B7; off: the elite book only)

    def memo(self) -> "_Memos":
        return _Memos(_Memo(self.elite), _Memo(self.level), _Memo(self.strong), self.replies, self.engine_fallback)


@dataclass
class _Memos:
    elite: _Memo
    level: _Memo
    strong: _Memo
    replies: str
    engine_fallback: bool = True

    def opp_source(self, board: chess.Board) -> tuple[str, dict[str, int]] | None:
        """The source of the opponent's reply here: (name, stats), or None where the theory has thinned."""
        if self.replies == "level" and self.level.src is not None:
            st = self.level(board)
            if sum(st.values()) >= LEVEL_MIN:
                return "level", st
        st = self.elite(board)
        if sum(st.values()) >= ELITE_MIN:
            return "elite", st
        return None

    def cov_stats(self, board: chess.Board) -> dict[str, int]:
        """The coverage source's games at a node: the user's level when installed and it has games there, else elite."""
        if self.level.src is not None:
            st = self.level(board)
            if st:
                return st
        return self.elite(board)


# ── the engine's verdicts ────────────────────────────────────────────────────

def epd_of(board: chess.Board) -> str:
    return board.epd()


class Checks:
    """The engine's verdicts by position (depth `ENGINE_DEPTH`): {epd: {"best": uci, "loss": {uci: win-probability loss
    for the side to move}}}. A position or move not in it is unchecked."""

    def __init__(self, data: dict | None = None) -> None:
        self.data: dict[str, dict] = dict(data or {})

    def loss(self, board: chess.Board, uci: str) -> float | None:
        d = self.data.get(epd_of(board))
        if d is None:
            return None
        v = d.get("loss", {}).get(uci)
        return None if v is None else float(v)

    def best(self, board: chess.Board) -> str | None:
        d = self.data.get(epd_of(board))
        return d.get("best") if d else None

    def ok(self, board: chess.Board, uci: str) -> bool | None:
        """No worse than an inaccuracy (True), worse (False), unchecked (None)."""
        v = self.loss(board, uci)
        return None if v is None else v <= WPL_INACCURACY


def evaluate(engine, board: chess.Board, moves: Iterable[str], depth: int = ENGINE_DEPTH) -> dict:
    """One position's verdict: the engine's best move, and each of *moves*' win-probability loss against it (the
    side to move's), from a search of the position and one of the moves (`root_moves`, one line each)."""
    import chess.engine
    limit = chess.engine.Limit(depth=depth)
    info = engine.analyse(board, limit)
    best = info["pv"][0].uci() if info.get("pv") else None
    sb = info["score"].pov(board.turn)
    wb = win_prob(sb.score(), sb.mate())
    out: dict = {"best": best, "loss": {}}
    if best is not None:
        out["loss"][best] = 0.0
    cands = [chess.Move.from_uci(u) for u in dict.fromkeys(moves) if u != best]
    cands = [m for m in cands if board.is_legal(m)]
    if cands:
        infos = engine.analyse(board, limit, multipv=len(cands), root_moves=cands)
        for inf in infos if isinstance(infos, list) else [infos]:
            if not inf.get("pv"):
                continue
            s = inf["score"].pov(board.turn)
            out["loss"][inf["pv"][0].uci()] = round(max(0.0, wb - win_prob(s.score(), s.mate())), 4)
    return out


# ── one line ─────────────────────────────────────────────────────────────────

def _ranked(st: dict[str, int]) -> list[tuple[str, int]]:
    return sorted(st.items(), key=lambda kv: (-kv[1], kv[0]))


def _san(board: chess.Board, uci: str) -> str:
    return board.san(chess.Move.from_uci(uci))


def _share_rows(board: chess.Board, st: dict[str, int], skip: str | None, min_share: float, top: int) -> list[dict]:
    tot = sum(st.values())
    if tot <= 0:
        return []
    out = []
    for u, n in _ranked(st):
        if u == skip or n / tot < min_share:
            continue
        out.append({"uci": u, "san": _san(board, u), "share": round(n / tot, 4), "games": n})
        if len(out) >= top:
            break
    return out


def _candidates(st: dict[str, int]) -> list[str]:
    tot = sum(st.values())
    ranked = _ranked(st)
    keep = [u for u, n in ranked if tot and n / tot >= ALT_MIN_SHARE][:CANDIDATES_MAX]
    return keep or [u for u, _n in ranked[:1]]


def _user_pick(board: chess.Board, m: _Memos, checks: Checks | None, choices: dict[str, str]) -> dict | None:
    """The user's move by the chain; None where the line stops."""
    ch = choices.get(epd_of(board))
    if ch is not None:
        try:
            if board.is_legal(chess.Move.from_uci(ch)):
                return {"uci": ch, "source": "choice", "replaced": None}
        except ValueError:
            pass
    for name, memo, floor in (("elite", m.elite, ELITE_MIN), ("strong", m.strong, STRONG_MIN)):
        st = memo(board)
        if sum(st.values()) < floor:
            continue
        cands = _candidates(st)
        for i, u in enumerate(cands):
            ok = checks.ok(board, u) if checks is not None else None
            if ok is False:
                continue
            return {"uci": u, "source": name, "replaced": cands[0] if i > 0 else None,
                    "checked": ok is True}
        # every candidate is worse than an inaccuracy: the next source
    if checks is not None and m.engine_fallback:
        best = checks.best(board)
        if best is not None:
            return {"uci": best, "source": "engine", "replaced": None, "checked": True}
    return None


def _user_alts(board: chess.Board, m: _Memos, checks: Checks | None, played: str) -> list[dict]:
    """The user's other good moves here (B4): elite games, at least `ALT_MIN_SHARE`, none the engine finds worse than
    an inaccuracy."""
    rows = _share_rows(board, m.elite(board), played, ALT_MIN_SHARE, CANDIDATES_MAX)
    out = []
    for r in rows:
        ok = checks.ok(board, r["uci"]) if checks is not None else None
        if ok is False:
            continue
        r["checked"] = ok is True
        out.append(r)
        if len(out) >= ALT_MAX:
            break
    return out


def extend(named: Sequence[str], color: chess.Color, m: _Memos, checks: Checks | None = None,
           choices: dict[str, str] | None = None) -> dict:
    """One name's line: {"uci", "san", "named" (plies of the name), "steps", "stop"}. Each step: {"uci", "san", "side"
    ("you" | "opp"), "part" ("name" | "line"), "source"}, the user's with "alts" (and "replaced" where the most played
    failed the engine check), the opponent's with "others", "strong" and "mistake" (True / False / None: unchecked)."""
    choices = choices or {}
    board = chess.Board()
    steps: list[dict] = []
    path = [u for u in named]
    stop = "cap"
    i = 0
    while True:
        if i < len(path):
            uci, part, pick = path[i], "name", None
        else:
            if board.ply() >= CAP_PLIES:
                stop = "cap"
                break
            if board.is_game_over():
                stop = "end"
                break
            if board.turn == color:
                pick = _user_pick(board, m, checks, choices)
                if pick is None:
                    stop = "thin"
                    break
                uci = pick["uci"]
            else:
                src = m.opp_source(board)
                if src is None:
                    stop = "thin"
                    break
                uci = _ranked(src[1])[0][0]
                pick = {"source": src[0]}
            part = "line"
        mv = chess.Move.from_uci(uci)
        step: dict = {"uci": uci, "san": board.san(mv), "side": "you" if board.turn == color else "opp", "part": part,
                      "source": "name" if part == "name" else pick["source"]}
        if step["side"] == "you":
            el = m.elite(board)
            tot_e = sum(el.values())
            step["share"] = round(el.get(uci, 0) / tot_e, 4) if tot_e else None      # among strong players
            step["alts"] = _user_alts(board, m, checks, uci)
            if part == "line" and pick.get("replaced"):
                step["replaced"] = {"uci": pick["replaced"], "san": _san(board, pick["replaced"])}
        else:
            lv = m.level(board) if m.level.src is not None else {}
            el = m.elite(board)
            step["others"] = _share_rows(board, lv, uci, OTHERS_MIN_SHARE, OTHERS_MAX) if lv else []
            tot_l = sum(lv.values())
            step["share"] = round(lv.get(uci, 0) / tot_l, 4) if tot_l else None
            top_el = _ranked(el)[0] if el else None
            step["strong"] = ({"uci": top_el[0], "san": _san(board, top_el[0]),
                               "share": round(top_el[1] / sum(el.values()), 4)} if top_el else None)
            top_lv = _ranked(lv)[0][0] if lv else None
            if top_lv is not None and checks is not None and uci == top_lv:
                # B5, B8: the line plays the most common reply at the user's level, and the engine judges it
                ok = checks.ok(board, top_lv)
                step["mistake"] = None if ok is None else (not ok)
            elif top_lv is not None and uci == top_lv:
                step["mistake"] = None
            else:
                step["mistake"] = False if top_lv is not None else None      # the line plays another reply here
        steps.append(step)
        board.push(mv)
        if i >= len(path):
            path.append(uci)
        i += 1
    return {"uci": path, "san": [s["san"] for s in steps], "named": len(named), "steps": steps, "stop": stop}


# ── an opening's lines ───────────────────────────────────────────────────────

@dataclass
class Line:
    eco: str
    name: str
    fen: str                    # the named position (the name's last move played)
    pgn: str
    named: int                  # plies of the kept name
    uci: list[str]
    san: list[str]
    steps: list[dict]
    stop: str
    also: list[tuple[str, str]] = field(default_factory=list)   # (eco, name) merged into this line
    weight: float = 0.0
    own: int = 0                # plies to the line's own position
    deepest_named: int = 0

    @property
    def key(self) -> tuple[str, str]:
        return (self.eco, self.name)

    def mistake_ply(self) -> int | None:
        """The first ply (0-based) past the name where the line plays the most common reply at the user's level and the
        engine judges it a mistake (B8's badge)."""
        for i, s in enumerate(self.steps):
            if s["side"] == "opp" and s.get("mistake") and i >= self.named:
                return i
        return None


def _parse(pgn: str) -> list[str]:
    import io
    import chess.pgn
    g = chess.pgn.read_game(io.StringIO(pgn))
    return [mv.uci() for mv in g.mainline_moves()] if g else []


def raw_lines(names: Sequence[tuple[str, str, str, str]], color: chess.Color, m: _Memos, checks: Checks | None = None,
              choices: dict[str, str] | None = None) -> list[Line]:
    out = []
    for eco, name, fen, pgn in names:
        named = _parse(pgn)
        if not named:
            continue
        x = extend(named, color, m, checks, choices)
        out.append(Line(eco=eco, name=name, fen=fen, pgn=pgn, named=len(named), uci=x["uci"], san=x["san"],
                        steps=x["steps"], stop=x["stop"], deepest_named=len(named)))
    return out


def repertoire(lines: Sequence[Line], color: chess.Color, m: _Memos, checks: Checks | None,
               choices: dict[str, str], keep: set[tuple[str, str]] | frozenset = frozenset()) -> list[Line]:
    """The lines the user plays (B4): past the opening's root, at each of the user's turns where the lines part by the
    user's own move, one move is the user's: their choice ("Use this move instead") when a line plays it; else the move
    most of the opening's lines play there (the opening's main road: a name's own move, or the chain's move past it),
    then the elite book's most played among them, then the move's text. Lines through the other moves are the user's
    alternatives, not lines of theirs; a line in *keep* (one the user has a schedule for) stays."""
    if not lines:
        return []
    root = root_plies(lines)
    alive = list(range(len(lines)))
    out_of: set[int] = set()
    # walk the tree of the lines' moves breadth-first by depth
    depth = root
    maxlen = max(len(L.uci) for L in lines)
    while depth < maxlen:
        groups: dict[tuple[str, ...], list[int]] = {}
        for i in alive:
            L = lines[i]
            if len(L.uci) > depth:
                groups.setdefault(tuple(L.uci[:depth]), []).append(i)
        for prefix, idxs in groups.items():
            board = chess.Board()
            for u in prefix:
                board.push_uci(u)
            if board.turn != color:
                continue
            moves = {lines[i].uci[depth] for i in idxs}
            if len(moves) < 2:
                continue
            ch = choices.get(epd_of(board))
            pick = ch if ch in moves else None
            if pick is None:
                el = m.elite(board)
                count = {u: sum(1 for i in idxs if lines[i].uci[depth] == u) for u in moves}
                pick = min(moves, key=lambda u: (-count[u], -el.get(u, 0), u))
            for i in idxs:
                if lines[i].uci[depth] != pick and lines[i].key not in keep:
                    out_of.add(i)
        alive = [i for i in alive if i not in out_of]
        depth += 1
    return [lines[i] for i in alive]


def merge(lines: Sequence[Line]) -> list[Line]:
    """Distinct lines (B2): equal moves, or one line's moves a prefix of another's, are one line: the longest moves,
    the most general name (fewest named plies, then ECO, then name); a prefix of several lines joins the first of them
    by its moves."""
    order = sorted(lines, key=lambda L: (-len(L.uci), L.uci))
    groups: list[list[Line]] = []
    for L in order:
        home = next((g for g in groups if g[0].uci[:len(L.uci)] == L.uci), None)
        if home is None:
            groups.append([L])
        else:
            home.append(L)
    out = []
    for g in groups:
        longest = g[0]
        keep = min(g, key=lambda L: (L.named, L.eco, L.name))
        line = Line(eco=keep.eco, name=keep.name, fen=keep.fen, pgn=keep.pgn, named=keep.named, uci=longest.uci,
                    san=longest.san, steps=longest.steps, stop=longest.stop,
                    also=sorted((L.eco, L.name) for L in g if L is not keep),
                    deepest_named=max(L.named for L in g))
        if keep is not longest:          # the kept name's own steps marked as its name, the rest as the line
            line.steps = [dict(s, part="name" if i < keep.named else "line") for i, s in enumerate(longest.steps)]
        out.append(line)
    return out


def _lcp(a: Sequence[str], b: Sequence[str]) -> int:
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n


def root_plies(lines: Sequence[Line]) -> int:
    """The family's root: the moves every line shares."""
    if not lines:
        return 0
    n = len(lines[0].uci)
    for L in lines[1:]:
        n = min(n, _lcp(lines[0].uci, L.uci))
    return n


def own_plies(lines: Sequence[Line], color: chess.Color) -> list[int]:
    """Each line's own position, in plies: the first position after an opponent's move that no other line reaches
    (one past the longest prefix it shares with any other line, then on to the opponent's next move when the line
    leaves the others by the user's own move)."""
    out = []
    for i, L in enumerate(lines):
        k = max((_lcp(L.uci, o.uci) for j, o in enumerate(lines) if j != i), default=0) + 1
        while k < len(L.uci) and ((k - 1) % 2 == 0) == (color == chess.WHITE):   # ply k-1 is the user's
            k += 1
        out.append(min(len(L.uci), k))
    return out


class _Node:
    __slots__ = ("children", "own")

    def __init__(self) -> None:
        self.children: dict[str, _Node] = {}
        self.own: int | None = None      # the index of the line whose own position this is


def _tree(lines: Sequence[Line], root: int, owns: Sequence[int]) -> _Node:
    top = _Node()
    for idx, L in enumerate(lines):
        node = top
        for u in L.uci[root:owns[idx]]:
            node = node.children.setdefault(u, _Node())
        node.own = idx
    return top


class Coverage:
    """C's rule (the module's docstring) over one opening's distinct lines for one colour."""

    def __init__(self, lines: Sequence[Line], color: chess.Color, m: _Memos) -> None:
        self.lines = list(lines)
        self.color = color
        self.root = root_plies(self.lines)
        owns = own_plies(self.lines, color)
        for L, o in zip(self.lines, owns):
            L.own = o
        self._top = _tree(self.lines, self.root, owns)
        self._shares: dict[int, dict[str, float]] = {}
        self._m = m
        board = chess.Board()
        for u in (self.lines[0].uci[:self.root] if self.lines else []):
            board.push_uci(u)
        self._root_board = board
        for idx, w in self._weights().items():
            self.lines[idx].weight = w

    def _share(self, board: chess.Board, node: _Node) -> dict[str, float]:
        k = chess.polyglot.zobrist_hash(board)
        hit = self._shares.get(k)
        if hit is not None:
            return hit
        st = self._m.cov_stats(board)
        tot = sum(st.values())
        if tot > 0:
            hit = {u: st.get(u, 0) / tot for u in node.children}
        else:
            hit = {u: 1.0 / len(node.children) for u in node.children} if node.children else {}
        self._shares[k] = hit
        return hit

    def reach(self, moves: Sequence[str]) -> float:
        """The share of games at the root whose opponent's moves follow *moves* (from the start; the user's own moves
        taken as played), in the coverage source."""
        board = self._root_board.copy()
        p = 1.0
        for u in moves[self.root:]:
            if board.turn == self.color:
                board.push_uci(u)
                continue
            st = self._m.cov_stats(board)
            tot = sum(st.values())
            if tot <= 0:
                break                       # no data past here: the share so far
            p *= st.get(u, 0) / tot
            if p == 0.0:
                break
            board.push_uci(u)
        return p

    def weight_plies(self, L: Line) -> int:
        """The kept name's position, carried on past the user's own last move to the opponent's next, and at least the first
        opponent's move past the root."""
        k = max(L.named, self.root + 1)
        while k < len(L.uci) and ((k - 1) % 2 == 0) == (self.color == chess.WHITE):   # ply k-1 is the user's
            k += 1
        return min(k, len(L.uci))

    def _weights(self) -> dict[int, float]:
        return {i: self.reach(L.uci[:self.weight_plies(L)]) for i, L in enumerate(self.lines)}

    def covered(self, learned: set[tuple[str, str]]) -> float:
        """cov(root): the share of games at the root whose opponent moves stay inside the learned lines."""
        on = {i for i, L in enumerate(self.lines) if L.key in learned}

        def cov(node: _Node, board: chess.Board) -> float:
            if node.own is not None:
                return 1.0 if node.own in on else 0.0
            if not node.children:
                return 0.0
            opp = board.turn != self.color
            sh = self._share(board, node) if opp else {}
            vals = []
            for u, ch in node.children.items():
                board.push_uci(u)
                v = cov(ch, board)
                board.pop()
                vals.append(sh.get(u, 0.0) * v if opp else v)
            return sum(vals) if opp else max(vals)
        return cov(self._top, self._root_board.copy())


def build(names: Sequence[tuple[str, str, str, str]], color: chess.Color, sources: Sources,
          checks: Checks | None = None, choices: dict[str, str] | None = None,
          keep: set[tuple[str, str]] | frozenset = frozenset()) -> tuple[list[Line], "Coverage | None"]:
    """An opening's distinct extended lines for one colour, most played first, and its coverage. Lines under
    `MIN_LINE_SHARE` are dropped unless one of their names is in *keep* (the lines the user has a schedule for); when the
    lines kept share a longer start than the lines weighed, the opening's root moves there and the lines through it are
    weighed again (the QGD as Black: its lines start after 3...Nf6, not after 1.d4). The tree, the own positions and the
    weights are then those of the lines kept."""
    m = sources.memo()
    lines = merge(repertoire(raw_lines(names, color, m, checks, choices), color, m, checks, choices or {}, keep))
    if not lines:
        return [], None
    def held(L: Line) -> bool:
        return L.key in keep or any(a in keep for a in L.also)
    pool = list(lines)
    kept: list[Line] = []
    for _ in range(8):                  # the root narrows to the kept lines' common start; weigh again from there
        Coverage(pool, color, m)
        kept = [L for L in pool if L.weight >= MIN_LINE_SHARE or held(L)]
        if not kept:
            break
        r = root_plies(kept)
        if r <= root_plies(pool):
            break
        start = kept[0].uci[:r]
        pool = [L for L in lines if L.uci[:r] == start or held(L)]
    cov = Coverage(kept, color, m) if kept else None
    kept.sort(key=lambda L: (-L.weight, L.eco, L.name))
    return kept, cov


def names_color(names: Sequence[tuple[str, str, str, str]]) -> chess.Color:
    """The colour an opening is trained as by default, from its names alone: the side whose move ends the moves at
    least 90 % of its names share (the lobby's "Moves" column: the Italian's 3.Bc4, White; the French's 1...e6, Black)."""
    from zugzwang.core.openings import _shared_prefix
    moves = [m for m in (_parse(p) for _e, _n, _f, p in names) if m]
    r = len(_shared_prefix(moves, 0.9)) if moves else 0
    return chess.WHITE if r == 0 or (r - 1) % 2 == 0 else chess.BLACK


def default_color(lines: Sequence[Line]) -> chess.Color:
    """The colour an opening is usually trained as: the side whose move ends its root (the Ruy Lopez's 3.Bb5: White;
    the Sicilian's 1...c5: Black)."""
    r = root_plies(lines)
    return chess.WHITE if r == 0 or (r - 1) % 2 == 0 else chess.BLACK


def needed(lines: Sequence[Line], color: chess.Color, sources: Sources, checks: Checks) -> list[tuple[str, list[str]]]:
    """The positions the engine has still to judge for these lines: (fen, moves): at the user's turns the most played
    candidates and the alternatives shown; at the opponent's the most common reply at the user's level; and, with the
    chain's engine step on, the position where a line stopped for want of the user's moves (its best move)."""
    m = sources.memo()
    out: dict[str, tuple[str, list[str]]] = {}
    for L in lines:
        board = chess.Board()
        for i, s in enumerate(L.steps):
            e = epd_of(board)
            if s["side"] == "you":
                moves = set(_candidates(m.elite(board))) | set(_candidates(m.strong(board)) if m.strong.src else [])
                moves |= {a["uci"] for a in s.get("alts", [])}
                moves.add(s["uci"])
            else:
                lv = m.level(board) if m.level.src is not None else {}
                moves = {_ranked(lv)[0][0]} if lv else set()
            have = checks.data.get(e, {}).get("loss", {})
            todo = sorted(u for u in moves if u not in have)
            if todo or (s["side"] == "you" and e not in checks.data):
                fen = board.fen()
                prev = out.get(e, (fen, []))[1]
                out[e] = (fen, sorted(set(prev) | set(todo)))
            board.push_uci(s["uci"])
        # B7: a line that stopped for want of the user's moves asks the engine for its best move there (the chain's end)
        if (sources.engine_fallback and L.stop == "thin" and board.turn == color and not board.is_game_over()
                and epd_of(board) not in checks.data):
            out.setdefault(epd_of(board), (board.fen(), []))
    return list(out.values())


def fill(engine, lines_fn: Callable[[Checks], list[Line]], color: chess.Color, sources: Sources, checks: Checks,
         rounds: int = 4, progress: Callable[[int, int], None] | None = None) -> int:
    """Judge every position the lines need, rebuilding them between rounds (a replaced move opens new positions);
    returns the positions searched."""
    done = 0
    for _ in range(rounds):
        todo = needed(lines_fn(checks), color, sources, checks)
        if not todo:
            break
        for k, (fen, moves) in enumerate(todo):
            board = chess.Board(fen)
            v = evaluate(engine, board, moves)
            old = checks.data.get(epd_of(board))
            if old:
                v["loss"] = {**old.get("loss", {}), **v["loss"]}
                v["best"] = old.get("best") or v["best"]
            checks.data[epd_of(board)] = v
            done += 1
            if progress is not None:
                progress(k + 1, len(todo))
    return done


def choices_key(choices: dict[str, str]) -> str:
    return hashlib.sha1(json.dumps(sorted(choices.items())).encode()).hexdigest()[:12]
