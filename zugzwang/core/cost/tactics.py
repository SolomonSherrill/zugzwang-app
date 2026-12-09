"""COST-2 B, Q4: the immediate tactic, by the app's own detectors (`zugzwang/core/themes.py`). No engine.

A `ThemeLine` from X's first move in the line (index *s*: 0 in the missed and own lines, 1 in the punishment, the move before it its
set-up), at most WINDOW half-moves. Each detector runs with its CHOSEN variant; the pieces are read off the same boards by a loop that
follows the detector's own, and a tactic is kept only when the detector fires and the loop finds its pieces. Indices returned are the
line's (s + the ThemeLine's).
"""
from __future__ import annotations

import chess

from zugzwang.core import themes as TH

P, N, B, R, Q, K = chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN, chess.KING
NAME = {P: "pawn", N: "knight", B: "bishop", R: "rook", Q: "queen", K: "king"}
WINDOW = 5
ORDER = ("mate", "fork", "skewer", "pin", "discovered", "hanging", "loose", "removed", "overloaded", "attack")
#: COST-3 B, the trigger (his COST-2 read, 8: "wasn't qg3 what let black win the bishop?"): in the punishment, a move of the other side
#: that attacks one of his pieces, before the loss, is named first. False leaves the trigger out (COST-2's tactics only).
TRIGGER = True
#: Q4: today's card already names the tactic when it has one of these words
WORDS = {"mate": ("back rank", "back-rank", "smother"), "fork": ("fork",), "skewer": ("skewer",), "pin": ("pin",),
         "discovered": ("discover",), "hanging": ("hanging", "loose"), "attack": ("attack", "hits"),
         # COST-4 B (V3.1): the kinds the extended search adds
         "loose": ("hanging", "loose"), "removed": ("guard", "defender"), "overloaded": ("overload", "deflect")}
_ORDINAL = {1: "first", 2: "second", 3: "third", 4: "fourth", 5: "fifth", 6: "sixth", 7: "seventh", 8: "eighth"}


def theme_line(line, s: int, window: int = WINDOW) -> TH.ThemeLine:
    moves = list(line.moves[s:s + window])
    setup = line.moves[s - 1] if s > 0 else None
    setup_from = line.boards[s - 1].copy(stack=False) if s > 0 else None
    return TH.ThemeLine(line.boards[s].copy(stack=False), moves, setup, setup_from)


def fires(name: str, tl: TH.ThemeLine) -> bool:
    fn, vs = TH.VARIANTS[name]
    try:
        return bool(fn(tl, **vs[TH.CHOSEN.get(name, 0)]))
    except (AssertionError, IndexError, ValueError):
        return False


def mate_pattern(tl: TH.ThemeLine) -> str | None:
    if fires("backRankMate", tl):
        return "back rank"
    if fires("smotheredMate", tl):
        return "smothered"
    return None


def _mate(tl):
    if not fires("mate", tl):
        return None
    return {"kind": "mate", "i": 0, "n": TH.mate_in(tl), "pattern": mate_pattern(tl)}


def _fork(tl):
    if not fires("fork", tl):
        return None
    for i in list(tl.mine())[:-1]:                     # the default variant: king forks, no capture needed, not the last move
        b = tl.after(i)
        to = tl.moves[i].to_square
        pt = tl.moved_type(i)
        if TH.unsafe(b, to):
            continue
        targets = []
        for s, p in TH.enemies_hit(b, to, tl.attacker):
            if p.piece_type == P:
                continue
            if TH.VALUE[p.piece_type] > TH.VALUE[pt] or (TH.loose(b, s) and s not in b.attackers(not tl.attacker, to)):
                targets.append((s, p.piece_type))
        if len(targets) >= 2:
            targets.sort(key=lambda t: -TH.VALUE[t[1]])
            return {"kind": "fork", "i": i, "piece": pt, "square": to, "targets": targets}
    return None


def _skewer(tl):
    if not fires("skewer", tl):
        return None
    for i in list(tl.mine())[1:]:
        m = tl.moves[i]
        victim = tl.captured_at(i)
        if victim is None or tl.moved_type(i) not in TH.SLIDERS or tl.after(i).is_checkmate():
            continue
        reply = tl.moves[i - 1]
        if reply.to_square == m.to_square or reply.from_square not in TH.between(m.from_square, m.to_square):
            continue
        if TH.VALUE[tl.moved_type(i - 1)] > TH.VALUE[victim.piece_type] and TH.unsafe(tl.before(i), m.to_square):
            at = i - 2 if tl.moves[i - 2].to_square == m.from_square else i
            return {"kind": "skewer", "i": at, "capture": i, "piece": tl.moved_type(i), "square": m.from_square,
                    "front": tl.moved_type(i - 1), "back": victim.piece_type}
    return None


def _pin(tl, root: chess.Board, strict: bool = False):
    if not fires("pin", tl):
        return None
    me = tl.attacker
    for i in tl.mine():
        b = tl.after(i)
        for sq, p in b.piece_map().items():
            if p.color == me or not b.is_pinned(p.color, sq):
                continue
            # COST-4 B, checker B (1): with the extended search, the pin is the move's that makes it: the piece was not pinned on the
            # board before X's move (a piece that stepped into a pin on its own move is not X's tactic of that later move)
            if strict and tl.before(i).piece_at(sq) == p and tl.before(i).is_pinned(p.color, sq):
                continue
            if strict and tl.before(i).piece_at(sq) != p:
                continue
            # COST-2 B (decided): a pin already on the line's root board, same piece on the same square, is not the move's tactic
            # (his COST-1 13: "the rook was pinned the whole time")
            if root.piece_at(sq) == p and root.is_pinned(p.color, sq):
                continue
            ray = b.pin(p.color, sq)
            ok = False
            for t in b.attacks(sq):                     # prevents an attack
                tp = b.piece_at(t)
                if tp is None or tp.color != me or t in ray:
                    continue
                if TH.VALUE[tp.piece_type] > TH.VALUE[p.piece_type] or TH.loose(b, t):
                    ok = True
            pinner = None
            for a in b.attackers(me, sq):               # prevents an escape
                if a not in ray:
                    continue
                pinner = a
                ap = b.piece_at(a)
                if TH.VALUE[p.piece_type] > TH.VALUE[ap.piece_type]:
                    ok = True
                if TH.loose(b, sq) and sq not in b.attackers(not me, a):
                    if any(mv.from_square == sq and mv.to_square not in ray for mv in b.pseudo_legal_moves):
                        ok = True
            if ok and pinner is not None:
                return {"kind": "pin", "i": i, "pinned": p.piece_type, "square": sq, "piece": b.piece_type_at(pinner),
                        "from": pinner}
    return None


def _discovered(tl):
    if not fires("discoveredAttack", tl):
        return None
    for i in tl.mine():
        c = tl.after(i).checkers()
        if c and tl.moves[i].to_square not in c:
            return {"kind": "discovered", "i": i, "check": True, "by": tl.after(i).piece_type_at(next(iter(c)))}
    for i in list(tl.mine())[1:]:
        m = tl.moves[i]
        victim = tl.captured_at(i)
        if victim is None:
            continue
        if tl.moves[i - 1].to_square == m.to_square:
            return None
        prev = tl.moves[i - 2]
        if tl.before(i - 2).is_castling(prev):
            continue
        if (prev.from_square in TH.between(m.from_square, m.to_square)
                and m.to_square != prev.to_square and m.from_square != prev.to_square):
            return {"kind": "discovered", "i": i - 2, "check": False, "capture": i, "victim": victim.piece_type,
                    "victim_square": m.to_square, "by": tl.moved_type(i)}
    return None


def _hanging(tl):
    if not fires("hangingPiece", tl):
        return None
    to = tl.moves[0].to_square
    v = tl.before(0).piece_at(to)
    return {"kind": "hanging", "i": 0, "victim": v.piece_type, "square": to}


def along(attacker_sq: int, attacker: int, target_sq: int) -> str | None:
    """Where a slider's attack runs, as the sentence says it: "on the e-file", "on the third rank"; None on a diagonal or for a
    knight, a pawn or a king."""
    if attacker not in (R, Q):
        return None
    if chess.square_file(attacker_sq) == chess.square_file(target_sq):
        return f"on the {chess.FILE_NAMES[chess.square_file(target_sq)]}-file"
    if chess.square_rank(attacker_sq) == chess.square_rank(target_sq):
        return f"on the {_ORDINAL[chess.square_rank(target_sq) + 1]} rank"
    return None


def _attack(tl, line, s: int):
    """COST-3 B, the trigger: X's move (in the window, the punishment only) after which an X piece attacks a piece of the other side's
    it did not attack before (not a king or a pawn), worth more than the least valuable X piece attacking it or loose (the app's
    detectors' own tests, `themes.loose`), and the other side's next move moves that piece away ("when it moves") or the piece is
    taken later in the window. The earliest such move; the piece most valuable first. What it wins is the caller's (`window_gain`)."""
    me = tl.attacker
    out: list[dict] = []
    for i in tl.mine():
        b0, b = tl.before(i), tl.after(i)
        # a capture that attacks is an exchange, not the trigger (the harness's game: "hit your queen (18... Qxe4): when it moves,
        # you lose the pawn on e4 (18... Qxe4)", the pawn taken by the attacking move itself); a check is its own clause
        if b.is_check() or b.is_game_over() or b0.is_capture(tl.moves[i]):
            continue
        hits = []
        for sq, p in b.piece_map().items():
            if p.color == me or p.piece_type in (K, P):
                continue
            # the king is not a trigger's attacker (the harness's game: "hit your rook (15... Kf7)")
            now = chess.SquareSet(a for a in b.attackers(me, sq) if b.piece_type_at(a) != K)
            if not now:
                continue
            before = chess.SquareSet(a for a in b0.attackers(me, sq) if b0.piece_type_at(a) != K) if b0.piece_at(sq) == p \
                else chess.SquareSet()
            # the squares the moved piece left are not an attack from it: the new attackers are the moved piece or an uncovered one
            new = chess.SquareSet(now) - before
            if not new:
                continue
            least = min(TH.VALUE[b.piece_type_at(a)] for a in now)
            if not (TH.VALUE[p.piece_type] > least or TH.loose(b, sq)):
                continue
            hits.append((sq, p.piece_type, min(new, key=lambda a: TH.VALUE[b.piece_type_at(a)])))
        hits.sort(key=lambda h: -TH.VALUE[h[1]])
        for sq, pt, a in hits:
            nxt = i + 1
            moved = nxt < len(tl.moves) and tl.moves[nxt].from_square == sq
            taken = any(tl.moves[j].to_square == sq and tl.before(j).piece_at(sq) is not None
                        and tl.before(j).piece_at(sq).color != me and tl.before(j).piece_type_at(sq) == pt
                        for j in tl.mine() if j > i)
            if moved or taken:
                out.append({"kind": "attack", "i": i, "piece": pt, "square": sq, "by": b.piece_type_at(a), "from": a,
                            "along": along(a, b.piece_type_at(a), sq), "moved": moved,
                            # the attacker is not the piece that moved: the move uncovers the attack
                            "uncovers": a != tl.moves[i].to_square})
    # COST-3 D (the replay: "8... d5 uncovers an attack on the queen and hits the bishop on c4"): every attacked piece, the earliest
    # move first and the most valuable piece first; the first whose loss it explains is said (`trigger_holds`)
    return out or None


def trigger_holds(line, t: dict, g: dict) -> bool:
    """COST-3 D (the replay of 40: 6 of 31 triggers wrong): an attack is the trigger of the loss only
    - where X is not already ahead in material when it is played (the piece was lost before it: "hit your knight (11... a6)" after
      10... Nxb4), and
    - where the attacked piece is itself lost, or it guarded what falls: before it moves it attacked the very square of a piece X
      takes later in the window, or it stood on the line between an X slider and that square (it shielded it). Not "when it moves,
      you lose the pawn on h7" where the knight never guarded h7. LEVEL-1 D5 (COST-3's #23): a square an X piece only lands on
      later no longer counts (a rook that guarded d3 passed for the loss of the pawn on f3)."""
    x = line.x
    i = t["i"]
    if balance_now(line, i) >= 1:
        return False
    lost = {_LETTER_TYPE[p] for p in g.get("took", [])}
    if t["piece"] in lost:
        # the attacked piece is among what is lost (where it stood, or after it moved: "when it moves, you lose …" holds)
        return True
    end = g.get("index", i)
    b = line.boards[i + 1]                       # after the attacking move: the attacked piece still on its square
    sq = t["square"]
    targets = set()
    for j in range(i + 1, min(end, len(line.moves) - 1) + 1):
        bj = line.boards[j]
        to = line.moves[j].to_square
        # only a capture of one of his pieces: the square of the piece that falls (LEVEL-1 D5)
        if bj.turn == x and bj.piece_at(to) is not None and bj.piece_at(to).color != x:
            targets.add(to)
    guards = b.attacks(sq)
    if any(s in guards for s in targets):
        return True
    for j in range(i + 1, min(end, len(line.moves) - 1) + 1):
        bj = line.boards[j]
        if bj.turn != x:
            continue
        for s in targets:
            for a in bj.attackers(x, s):
                if bj.piece_type_at(a) in (B, R, Q) and sq in chess.SquareSet(chess.between(a, s)):
                    return True
    return False


_LETTER_TYPE = {"p": P, "n": N, "b": B, "r": R, "q": Q}


def balance_now(line, i: int) -> int:
    """X's material on the board before move *i* against the root (pawn 1, minor 3, rook 5, queen 9)."""
    v = {P: 1, N: 3, B: 3, R: 5, Q: 9, K: 0}

    def bal(bd):
        return sum(v[p.piece_type] * (1 if p.color == line.x else -1) for p in bd.piece_map().values())
    return bal(line.boards[i]) - bal(line.boards[0])


def _loose(tl, s: int):
    """COST-4 B (V3.1), the move's own immediate cost: X's first move in the punishment takes a piece of his (not by en passant, not the
    king) that nothing of his side defended (`themes.loose`), the piece his move left loose or the piece it moved there. Only X's first
    move: a loose piece taken later in the line only restated the material (B's half A sample: "takes their loose pawn on d5 (23.
    Rxd5): it wins a pawn (23. Rxd5)"). A line X starts has none (its first move is the move itself, COST-1's P5)."""
    out = []
    for i in tl.mine():
        if s == 0 or i != 0 or tl.setup is None or tl.setup_from is None:
            continue
        m = tl.moves[i]
        b = tl.before(i)
        victim = tl.captured_at(i)
        if victim is None or b.is_en_passant(m) or victim.piece_type == K:
            continue
        if not TH.loose(b, m.to_square):
            continue
        # checker B (2): his move captured on that square: X's capture takes back, it is not a loose piece
        if tl.setup.to_square == m.to_square and tl.setup_from.is_capture(tl.setup):
            continue
        # checker B (3): his move left it loose: the piece he moved there, or a piece that was defended (or not attacked by X) before
        # his move; a piece already loose and attacked before it was not this move's doing
        was = tl.setup_from.piece_at(m.to_square)
        if was is not None and was == b.piece_at(m.to_square) and tl.setup.from_square != m.to_square \
                and TH.loose(tl.setup_from, m.to_square) and tl.setup_from.attackers(tl.attacker, m.to_square):
            continue
        out.append({"kind": "loose", "i": i, "victim": victim.piece_type, "square": m.to_square})
    return out


#: COST-4 D's round-1 fixes in the extended kinds (D4, D5), each a switch so its test can take it away
REMOVED_NO_RECAPTURE = True
OVERLOADED_ONLY_GUARD = True


def _removed(tl):
    """COST-4 B (V3.1), the removed defender (the app's `capturingDefender`, its loop): X's capture at i - 2 takes a piece that guarded the
    square of a piece X takes, loose, at i (not a recapture, no check between); the defender and the piece won are named."""
    out = []
    for i in list(tl.mine())[1:]:
        m = tl.moves[i]
        victim = tl.captured_at(i)
        if victim is None or tl.moved_type(i) == K or victim.piece_type == K:
            continue
        if not TH.loose(tl.before(i), m.to_square) or tl.moves[i - 1].to_square == m.to_square:
            continue
        prev = tl.moves[i - 2]
        if tl.after(i - 2).is_check() or prev.to_square == m.from_square:
            continue
        # COST-4 D, the markers (R1-054: "removed the guard … (19... Bxf6)", a forced recapture): X's capture of the guard is not a
        # recapture on the square the other side just captured on
        last = tl.moves[i - 3] if i >= 3 else (tl.setup if i - 2 == 0 else None)
        last_board = tl.before(i - 3) if i >= 3 else (tl.setup_from if i - 2 == 0 else None)
        if REMOVED_NO_RECAPTURE and last is not None and last_board is not None and last.to_square == prev.to_square \
                and last_board.is_capture(last):
            continue
        init = tl.before(i - 2)
        d = init.piece_at(prev.to_square)
        if d is None or d.color == tl.attacker or init.is_check():
            continue
        if prev.to_square in init.attackers(d.color, m.to_square):
            out.append({"kind": "removed", "i": i - 2, "capture": i, "defender": d.piece_type, "victim": victim.piece_type,
                        "square": m.to_square})
    return out


def _overloaded(tl):
    """COST-4 B (V3.1), the overloaded defender (the app's `deflection`, its loop): X's move at i - 2 (a check, or a piece offered and
    taken) draws the other side's piece that guarded a square away, and X takes on that square at i; the defender drawn away and the
    piece won are named. Promotions are left out (no piece is won)."""
    out = []
    for i in list(tl.mine())[1:]:
        m = tl.moves[i]
        victim = tl.captured_at(i)
        if victim is None or victim.piece_type == K or VALUE_OF(victim.piece_type) > VALUE_OF(tl.moved_type(i)):
            continue
        mine_prev, reply = tl.moves[i - 2], tl.moves[i - 1]
        took = tl.before(i - 2).piece_at(mine_prev.to_square)
        if took is not None and VALUE_OF(took.piece_type) >= VALUE_OF(tl.moved_type(i - 2)):
            continue
        sq = m.to_square
        if sq in (reply.to_square, mine_prev.to_square):
            continue
        if not (reply.to_square == mine_prev.to_square or tl.after(i - 2).is_check()):
            continue
        if tl.before(i - 1).piece_type_at(reply.from_square) == K:
            continue                    # B's half A sample: "deflects their king from their pawn on f7" after a capture with check
        # COST-4 D, the markers (R1-040: "deflect your queen from your pawn on f2" where a rook and the king still guarded it): the piece
        # drawn away was the square's only guard
        if OVERLOADED_ONLY_GUARD and set(tl.after(i - 2).attackers(not tl.attacker, sq)) != {reply.from_square}:
            continue
        if sq in tl.after(i - 2).attacks(reply.from_square) and sq not in tl.after(i - 1).attacks(reply.to_square):
            out.append({"kind": "overloaded", "i": i - 2, "capture": i, "defender": tl.before(i - 1).piece_type_at(reply.from_square),
                        "victim": victim.piece_type, "square": sq})
    return out


def VALUE_OF(pt: int) -> int:  # noqa: N802  (the detectors' own values)
    return TH.VALUE[pt]


def find(line, s: int) -> dict | None:
    """The immediate tactic of X's from index s, or None: the earliest tactic move, ties by ORDER."""
    got = find_all(line, s)
    return got[0] if got else None


def find_all(line, s: int, window: int = WINDOW, extended: bool = False) -> list[dict]:
    """Every tactic the detectors find from index s, the earliest tactic move first, ties by ORDER (checker B: when the first wins
    nothing, the next is tried). COST-4 B (V3.1): *window* half-moves (Q4's WINDOW unless given), and with *extended* the kinds
    `loose`, `removed` and `overloaded` as well."""
    if s >= len(line.moves) or line.boards[s].turn != line.x:
        return []
    tl = theme_line(line, s, window)
    found = []
    for kind, f in (("mate", _mate), ("fork", _fork), ("skewer", _skewer), ("pin", lambda t: _pin(t, line.boards[0], extended)),
                    ("discovered", _discovered), ("hanging", _hanging),
                    ("attack", lambda t: _attack(t, line, s) if TRIGGER and s == 1 else None),
                    ("loose", lambda t: _loose(t, s) if extended else None),
                    ("removed", lambda t: _removed(t) if extended else None),
                    ("overloaded", lambda t: _overloaded(t) if extended else None)):
        got = f(tl)
        for d in (got if isinstance(got, list) else [got]):
            if d is None:
                continue
            d = dict(d)
            for k in ("i", "capture"):
                if k in d:
                    d[k] += s
            found.append(d)
    # COST-2 B (decided, half A's sample): on a line X starts (the missed and own lines), a loose piece taken by the first move or a
    # mate in 1 given by it is the move itself, not its line (COST-1's P5: index 0 is today's card's business)
    if s == 0:
        found = [d for d in found if not (d["i"] == 0 and (d["kind"] == "hanging" or (d["kind"] == "mate" and d["n"] == 1)))]
    found.sort(key=lambda d: (d["i"], ORDER.index(d["kind"])))
    return found


def full_mate_pattern(line, s: int) -> str | None:
    """Q6: the pattern of a mate the line ends in, read from X's first move to the mate (any length)."""
    tl = theme_line(line, s, window=len(line.moves))
    return mate_pattern(tl) if tl.mated() else None


def named_by(kind: str, sentence: str | None) -> bool:
    """Today's card names the tactic: its word; for a mate any word of mate (checker B: "This forces mate in 2." names it)."""
    if not sentence:
        return False
    s = sentence.lower()
    if kind == "mate":
        from zugzwang.core.cost import events1 as EV1
        return EV1.names_mate(s)
    return any(w in s for w in WORDS[kind])
