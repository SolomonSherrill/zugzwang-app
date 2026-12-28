"""COST-4 B (EXPLANATIONS.md "COST-4", V3): the four fixes on constructed positions (no engine, no game of his).

Each item is built the way COST-2's run.py builds one (the move, its lines by role, the stored end reads as X's score in pawns)."""
from __future__ import annotations

import chess
import pytest

from zugzwang.core.cost import cards as CA
from zugzwang.core.cost import events as EV
from zugzwang.core.cost import reason as RS
from zugzwang.core.cost import tactics as TA


@pytest.fixture(autouse=True)
def _before_cost6(monkeypatch):
    from zugzwang.core.cost import cards
    monkeypatch.setattr(cards, "NEAR", False)                # these rules as COST-2 to COST-4 had them; COST-6 F's: tests/test_cost6_cells.py


def line(root: str, ucis: list[str], x: str, sc: float | None = None) -> dict:
    b = chess.Board(root)
    for u in ucis:
        assert chess.Move.from_uci(u) in b.legal_moves, (root, ucis, u)
        b.push_uci(u)
    return {"root": root, "ucis": ucis, "x": x, "sc": sc, "sc_how": "search" if sc is not None else None, "stable": None}


def item(fen: str, uci: str, kinds: list[str], lines: dict, *, colour: str, best: str | None = None, drop: float = 3.0,
         before=(0, None), after=(-300, None), today: str | None = None, phase: str = "middlegame", prev: tuple | None = None,
         second: dict | None = None, label: str = "mistake", prev_label: str | None = None) -> dict:
    it = {"key": "constructed", "ply": 1, "phase": phase, "label": label, "colour": colour, "kinds": kinds, "today": today,
          "drop": drop, "fen": fen, "uci": uci, "best_uci": best, "score_before": list(before), "score_after": list(after),
          "lines": lines, "m_kind": "no_card" if not today else "under", "prev_label": prev_label,
          "prev_fen": prev[0] if prev else None, "prev_uci": prev[1] if prev else None}
    if second is not None:
        it["second"] = second
    return it


# ── V3.1 and V3.2: the immediate cost, named by its tactic ─────────────────────────────────────────────────────────────

LOOSE_FEN = "4k3/8/8/2b5/8/8/8/1N2K3 w - - 0 1"


def loose_item():
    # 1. Na3 puts the knight where the bishop on c5 takes it, loose; 1. Kd1 keeps it
    return item(LOOSE_FEN, "b1a3", ["M", "L"], {
        "punish": line(LOOSE_FEN, ["b1a3", "c5a3", "e1d2", "e8d7"], "black", 3.0),
        "missed": line(LOOSE_FEN, ["e1d1", "e8d7", "d1c2", "d7c6"], "white", 0.0)}, colour="white", best="e1d1")


def test_the_move_leaves_a_piece_loose():
    it = loose_item()
    assert RS.sets_of(it) == ["M"]
    assert RS.sentences(it, "M") == ["1. Na3 lets Black take your loose knight on a3 (1... Bxa3)."]


RECAP_PREV = "4k3/8/8/3n4/1r1n4/2N5/1P6/4K3 b - - 0 1"
RECAP_FEN = "4k3/8/8/8/1r1n4/2n5/1P6/4K3 w - - 0 2"


def recapture_item():
    # their 1... Nxc3 takes the knight; 2. bxc3 takes back and forks the rook and the knight: COST-3's core counts the knight taken
    # back as won ("two knights")
    return item(RECAP_FEN, "b2c3", ["G"], {"own": line(RECAP_FEN, ["b2c3", "b4b8", "c3d4", "e8d7"], "white", 6.0)},
                colour="white", best="b2c3", drop=0.0, before=(0, None), after=(600, None), label="best", prev=(RECAP_PREV, "d5c3"),
                prev_label="best", second={"root": RECAP_FEN, "ucis": ["e1d2", "c3a2"], "x": "white", "cp": -300, "mate": None})


def test_recapture_is_not_a_gain():
    """Checker B round 2 (2): the recapture rule is under N; COST-3's core counts the knight taken back as won."""
    it = recapture_item()
    old = CA.new_sentences(it, "G", EV.ALL)
    assert old and "two knights" in old[0]
    assert RS.sentences(it, "G") == []
    assert RS.sentences(it, "G", frozenset({"I", "G", "C"})) != []         # N off: the recapture rule is N's, so it is not applied
    assert RS.sentences(it, "G", frozenset({"X"})) == old


@pytest.mark.parametrize("make,kind", [("loose_item", "M"), ("pawn_item", "M"), ("fork_item", "G"), ("chance_item", "C"),
                                       ("recapture_item", "G")])
def test_switches_off_give_the_cost3_core(make, kind):
    """Checker B (5, 6): every rule is under its switch; no early return: an empty set, or one with none of N, I, G, C, is COST-3's."""
    it = globals()[make]()
    for sw in (frozenset(), frozenset({"X"})):
        assert RS.sentences(it, kind, sw) == CA.new_sentences(it, kind, EV.ALL)


PAWN_FEN = "8/8/8/1k6/8/8/P7/4K3 w - - 0 1"


def pawn_item(drop=1.0):
    # 1. Kf2 lets the black king walk to a2 (3... Kxa2): material with no tactic behind it
    return item(PAWN_FEN, "e1f2", ["M", "L"], {
        "punish": line(PAWN_FEN, ["e1f2", "b5b4", "f2e2", "b4a3", "e2d2", "a3a2"], "black", 1.0),
        "missed": line(PAWN_FEN, ["e1d2", "b5b4", "d2c2", "b4a3", "c2b1"], "white", 0.0)}, colour="white", best="e1d2",
        drop=drop, before=(100, None), after=(0, None))


def test_bare_material_is_not_said():
    it = pawn_item()
    old = CA.new_sentences(it, "M", EV.ALL)
    assert old and "win a pawn" in old[0]                  # COST-3's core names the pawn alone
    assert RS.sentences(it, "M") == []                     # V3.1: no tactic behind it, nothing said
    assert RS.sentences(it, "M", frozenset({"I", "G", "C"})) == old


def test_choose_the_nearest_that_explains_the_drop():
    near = {"i": 1, "worth": 1.0, "tactic": {"kind": "loose"}}
    far = {"i": 5, "worth": 3.0, "tactic": {"kind": "fork"}}
    assert RS.choose([near, far], 1.5, RS.ALL) is far      # a pawn does not explain a 3-pawn drop
    assert RS.choose([near, far], 0.5, RS.ALL) is near     # it explains a 1-pawn drop: the nearer first
    assert RS.choose([near], 2.0, RS.ALL) is None          # nothing explains it: nothing said
    assert RS.choose([near, far], 1.5, frozenset({"N"})) is near   # I off: the nearest


# ── V3.3: a good move against the second-best line ─────────────────────────────────────────────────────────────────────

FORK_FEN = "r3k3/8/8/3N4/8/8/8/4K3 w - - 0 1"


def fork_item(second_cp=0, second_ucis=("e1d2", "a8a2")):
    return item(FORK_FEN, "d5c7", ["G"], {"own": line(FORK_FEN, ["d5c7", "e8d7", "c7a8", "d7c6"], "white", 5.0)},
                colour="white", best="d5c7", drop=0.0, before=(500, None), after=(500, None), label="best",
                second={"root": FORK_FEN, "ucis": list(second_ucis), "x": "white", "cp": second_cp, "mate": None})


def test_good_move_against_the_second_line():
    assert RS.sentences(fork_item(), "G") == [
        "1. Nc7+ forks their king and rook: it wins a rook (2. Nxa8); the next best, 1. Kd2, wins nothing."]


def test_good_move_silent_where_the_second_line_is_nearly_as_good():
    # the next best is only a pawn worse by the score: the rook is not why the move is good
    assert RS.sentences(fork_item(second_cp=400), "G") == []


def test_good_move_silent_with_no_second_line():
    it = fork_item()
    del it["second"]
    assert RS.sentences(it, "G") == []


# ── V3.4: a missed chance names their mistake ──────────────────────────────────────────────────────────────────────────

PREV_FEN = "3qk3/8/8/3N4/8/8/8/4K3 b - - 0 1"
C_FEN = "q3k3/8/8/3N4/8/8/8/4K3 w - - 1 2"


def chance_item():
    # their 1... Qa8 puts the queen where 2. Nc7+ forks it with the king; he played 2. Kd2 and the queen took the knight
    return item(C_FEN, "e1d2", ["C", "L"], {
        "punish": line(C_FEN, ["e1d2", "a8d5"], "black", 6.0),
        "missed": line(C_FEN, ["d5c7", "e8d7", "c7a8", "d7c6"], "white", 9.0)}, colour="white", best="d5c7", drop=10.0,
        before=(900, None), after=(-300, None), prev=(PREV_FEN, "d8a8"), label="blunder", prev_label="blunder")


def test_missed_chance_names_their_mistake():
    assert RS.sentences(chance_item(), "C") == [
        "Their 1... Qa8 put their queen on a8, and 2. Nc7+ would have forked their king and queen: it would have won a queen "
        "(3. Nxa8)."]


def test_missed_chance_their_mistake_off():
    got = RS.sentences(chance_item(), "C", frozenset({"N", "I", "G"}))
    assert got and got[0].startswith("Their 1... Qa8 was a blunder: 2. Nc7+ would have forked")


# ── the new tactic kinds, read off the boards ──────────────────────────────────────────────────────────────────────────


def test_loose_is_only_x_first_move_in_the_punishment():
    from zugzwang.core.cost import events1 as EV1
    ln = EV1.make_line(LOOSE_FEN, ["b1a3", "c5a3", "e1d2", "e8d7"], False)
    kinds = [t["kind"] for t in TA.find_all(ln, 1, window=3, extended=True)]
    assert "loose" in kinds
    # a line X starts: its first move takes a loose bishop, which is the move itself (COST-1's P5), not "loose"
    fen = "4k3/8/8/8/8/b7/8/1N2K3 w - - 0 1"
    ln0 = EV1.make_line(fen, ["b1a3", "e8d7"], True)
    assert ln0.boards[0].is_capture(ln0.moves[0])
    assert not [t for t in TA.find_all(ln0, 0, extended=True) if t["kind"] == "loose"]


def test_loose_not_a_recapture():
    """Checker B (2): his move captured on the square; X's capture takes back."""
    from zugzwang.core.cost import events1 as EV1
    fen = "4k3/8/8/2b5/8/p7/8/1N2K3 w - - 0 1"            # 1. Nxa3 Bxa3: the bishop takes back
    ln = EV1.make_line(fen, ["b1a3", "c5a3", "e1d2"], False)
    assert not [t for t in TA.find_all(ln, 1, window=3, extended=True) if t["kind"] == "loose"]


def test_loose_already_before_the_move():
    """Checker B (3): a piece already loose and attacked before his move was not left loose by it."""
    from zugzwang.core.cost import events1 as EV1
    fen = "4k3/8/8/2b5/8/N7/8/4K3 w - - 0 1"              # the knight on a3 is already attacked by the bishop and loose
    ln = EV1.make_line(fen, ["e1d1", "c5a3", "d1c2"], False)
    assert not [t for t in TA.find_all(ln, 1, window=3, extended=True) if t["kind"] == "loose"]


def test_pin_credited_to_the_move_that_makes_it(monkeypatch):
    """Checker B (1), and round 2 (1): a piece that steps into a pin on its own move is not the tactic of X's next move. The detector
    is forced on so that `_pin`'s own loop is what is tested: without `strict` it credits 2. Kc2, with it nothing."""
    from zugzwang.core.cost import events1 as EV1
    # White: Ke1, Bb5. Black: Ke8, Rh7. 1. Kd2 Rd7 (into the bishop's pin) 2. Kc2
    fen = "4k3/7r/8/1B6/8/8/8/4K3 w - - 0 1"
    ln = EV1.make_line(fen, ["e1d2", "h7d7", "d2c2", "e8f8"], True)
    monkeypatch.setattr(TA, "fires", lambda name, tl: True)
    tl = TA.theme_line(ln, 0, 4)
    loose_pin = TA._pin(tl, ln.boards[0])
    assert loose_pin is not None and loose_pin["i"] == 2 and loose_pin["pinned"] == chess.ROOK
    assert TA._pin(tl, ln.boards[0], strict=True) is None


def test_cost3_sets_never_come_here():
    it = loose_item()
    it["phase"] = "opening"
    assert RS.sets_of(it) == []
