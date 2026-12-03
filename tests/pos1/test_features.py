"""POS-1 B: the positional features on constructed positions (POSITIONAL.md "Features"). Keyed by FEN."""
from pathlib import Path

import chess
import pytest

from zugzwang.positional import context as Cx
from zugzwang.positional import features as Fe

W, B = chess.WHITE, chess.BLACK


def names(sqs):
    return sorted(chess.square_name(s) for s in sqs)


def test_isolated_and_doubled():
    b = chess.Board("4k3/8/8/8/3P4/2P5/P1P5/4K3 w - - 0 1")
    assert names(Fe.isolated(b, W)) == ["a2"]
    assert names(Fe.doubled(b, W)) == ["c3"]


def test_passed_and_protected_passed():
    b = chess.Board("4k3/4p3/8/2PP4/8/8/8/4K3 w - - 0 1")
    # d5 has e7 ahead on an adjacent file; c5 has nothing ahead on b, c or d
    assert names(Fe.passed(b, W)) == ["c5"]
    assert Fe.protected_passed(b, W) == []
    b = chess.Board("4k3/8/2P5/3P4/8/8/8/4K3 w - - 0 1")
    assert names(Fe.protected_passed(b, W)) == ["c6"]


def test_backward():
    b = chess.Board("4k3/8/8/2p5/4P3/3P4/8/4K3 w - - 0 1")
    assert names(Fe.backward(b, W)) == ["d3"]
    # with a c-pawn level with it, it is supported: not backward
    b = chess.Board("4k3/8/8/2p5/4P3/2PP4/8/4K3 w - - 0 1")
    assert "d3" not in names(Fe.backward(b, W))


def test_islands_and_hanging_pawns():
    b = chess.Board("4k3/pp4pp/8/8/2PP4/8/6PP/4K3 w - - 0 1")
    assert Fe.pawn_islands(b, W) == [(2, 3), (6, 7)]
    assert [(chess.square_name(a), chess.square_name(c)) for a, c in Fe.hanging_pawns(b, W)] == [("c4", "d4")]
    b = chess.Board("4k3/pp1p2pp/8/8/2PP4/8/6PP/4K3 w - - 0 1")   # a black d-pawn: the d-file is not half-open
    assert Fe.hanging_pawns(b, W) == []


def test_weak_square_and_outpost():
    b = chess.Board("4k3/8/8/1n6/2P1P3/8/8/4K3 w - - 0 1")
    assert names(Fe.weak_square(b, W)) == ["c3", "d4"]   # no b- or d-pawn can ever cover c3; the b5 knight hits both
    b = chess.Board("4k3/pp4pp/8/3N4/4P3/8/8/4K3 w - - 0 1")
    assert names(Fe.outpost(b, W)) == ["d5"]
    b = chess.Board("4k3/pp2p1pp/8/3N4/4P3/8/8/4K3 w - - 0 1")   # e7 can still kick it
    assert Fe.outpost(b, W) == []


def test_bishops():
    b = chess.Board("4k3/8/2p5/2Pp4/3P4/4P3/8/2B1KB2 w - - 0 1")
    assert names(Fe.bishop_pair(b, W)) == ["c1", "f1"]
    assert names(Fe.bad_bishop(b, W)) == ["c1"]


def test_restricted_piece_and_mobility():
    b = chess.Board("4k3/8/8/8/7p/8/5P2/4K2N w - - 0 1")
    assert names(Fe.restricted_piece(b, W)) == ["h1"]
    assert Fe.mobility_moves(b, W) == []
    b = chess.Board("4k3/8/8/8/8/8/8/1N2K3 w - - 0 1")           # on its starting square: never restricted
    assert Fe.restricted_piece(b, W) == []


def test_files_and_seventh():
    b = chess.Board("4k3/3R2p1/8/8/8/8/6P1/3RK3 w - - 0 1")
    assert Fe.open_file_held(b, W) == [3]
    assert names(Fe.rook_on_seventh(b, W)) == ["d7"]
    b = chess.Board("4k3/3r2p1/8/8/8/8/8/3RK1R1 w - - 0 1")
    assert Fe.open_file_held(b, W) == []
    assert Fe.half_open_file_held(b, W) == [6]


def test_king_safety():
    b = chess.Board("4k3/8/8/8/6nq/7P/5PP1/6K1 w - - 0 1")
    assert Fe.king_shield(b, W) == [5, 6, 7]
    assert not Fe.weak_shield(b, W)
    assert names(Fe.king_attackers(b, W)) == ["g4", "h4"]
    b = chess.Board("4k3/8/8/8/8/8/P7/6K1 w - - 0 1")
    assert Fe.king_shield(b, W) == []
    assert Fe.weak_shield(b, W)
    assert Fe.king_open_files(b, W) == [5, 6, 7]


def test_space_and_the_opening():
    b = chess.Board()
    assert names(Fe.space(b, W)) == ["c3", "c4", "d3", "d4", "e3", "e4", "f3", "f4"]
    assert Fe.minors_developed(b, W) == [] and Fe.castled(b, W) == [] and Fe.king_stuck(b, W) == []
    b = chess.Board("r1bqk2r/pppp1ppp/2n2n2/2b1p3/2B1P3/5N2/PPPP1PPP/RNBQ1RK1 b kq - 5 4")
    assert names(Fe.castled(b, W)) == ["g1"]
    assert names(Fe.minors_developed(b, W)) == ["c4", "f3"]
    b = chess.Board("4k3/8/8/8/8/8/8/4K3 w - - 0 1")
    assert names(Fe.king_stuck(b, W)) == ["e1"]


def test_controls():
    b = chess.Board("4k3/8/8/8/8/8/8/3K4 w - - 0 1")
    assert names(Fe.ctrl_king_light(b, W)) == ["d1"]      # d1 is light
    assert names(Fe.ctrl_king_light(b, B)) == ["e8"]      # e8 is light too
    assert names(Fe.ctrl_light_parity(b, W)) == ["d1"]    # one piece on light squares: odd
    assert names(Fe.ctrl_file_sum_mod3(b, W)) == ["d1"]   # file 3


def test_registry_values_and_fires():
    b = chess.Board()
    v = Fe.values(b)
    assert set(v) == set(Fe.FEATURES) and len(Fe.CONTROLS) >= 3
    assert v["space"] == (8, 8) and v["pawn_islands"] == (1, 1)
    assert not Fe.fires("pawn_islands", b, W, Fe.pawn_islands(b, W))


@pytest.mark.parametrize("fen,uci,gain", [
    ("4k3/8/8/3n4/4P3/8/8/4K3 w - - 0 1", "e4d5", 3),          # a free knight
    ("4k3/8/2p5/3p4/8/8/8/3QK3 w - - 0 1", "d1d5", -8),        # the queen takes a defended pawn
    ("4k3/8/2p5/3p4/8/8/3R4/3RK3 w - - 0 1", "d2d5", -3),      # a rook for two pawns: the second rook takes back
])
def test_see(fen, uci, gain):
    b = chess.Board(fen)
    assert Cx.see(b, chess.Move.from_uci(uci)) == gain


def test_context():
    assert Cx.structure_family(chess.Board()) == "mobile"
    assert Cx.structure_family(chess.Board("4k3/8/8/8/3P4/8/8/4K3 w - - 0 1")) == "iqp"
    assert Cx.speed("180+2") == "blitz" and Cx.speed("60+0") == "bullet" and Cx.speed("600+0") == "rapid"
    assert Cx.opening_family("B90") == "B9"
    assert Cx.half("x") in (0, 1)
    assert Cx.tactical_flags(chess.Board("4k3/8/8/3n4/4P3/8/8/4K3 w - - 0 1"))["T1"]


def test_the_app_does_not_import_the_study():
    """POS-1: the app never imports the study. POS-2 C (POSITIONAL.md "POS-2", C): one exception, the plan line's import
    inside `if POS_PLANS:` (off until the owner's read; since EXPLAIN-3 D the sidecar's, for the engine panel);
    tests/pos2/test_plans.py checks at run time that the package stays unloaded while the switch is off."""
    root = Path(__file__).resolve().parents[2]
    # EXPLAIN-3 D: the plan line moved off the card into the engine panel: the sidecar's explain_move imports it, inside
    # `if card_mod.POS_PLANS:` (_panel_plan, in sidecar/features/review.py since CLEAN-1 C); core/card.py no longer imports it
    allowed = {("review.py", "            from zugzwang.positional.plans import plan_panel")}
    for folder in ("zugzwang", "sidecar"):
        for p in (root / folder).rglob("*.py"):
            if "positional" in p.parts:
                continue
            lines = p.read_text(errors="replace").splitlines()
            for i, line in enumerate(lines):
                if (p.name, line) in allowed:
                    assert lines[i - 1].strip() in ("if POS_PLANS:", "if card_mod.POS_PLANS:"), p
                    continue
                for needle in ("zugzwang.positional", "import positional", ".positional import"):
                    assert needle not in line, (p, i + 1)
