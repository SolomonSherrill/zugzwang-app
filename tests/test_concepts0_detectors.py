"""CONCEPTS-0 B: the new detectors on hand-made positions (tools/concepts0/detectors.py). No engine, no game of anyone's."""
from __future__ import annotations

import chess
import pytest

from tools.concepts0 import detectors as D

W, B = chess.WHITE, chess.BLACK


def sq(*names):
    return [chess.parse_square(n) for n in names]


def pairs(*names):
    return [tuple(chess.parse_square(x) for x in n.split("-")) for n in names]


CASES = [
    # name, fen, side, value, items (None: not checked)
    ("king_diagonals", "3qk3/8/8/8/8/8/5P2/6K1 w - - 0 1", W, 0, []),                       # f2 closes one, h2 edge the other
    ("king_diagonals", "3qk3/8/8/8/8/8/6P1/6K1 w - - 0 1", W, 1, pairs("g1-a7")),
    ("king_diagonals", "4k3/8/8/8/8/8/6P1/6K1 w - - 0 1", W, 0, []),                        # no enemy queen or bishop
    ("king_diagonals", "2b1k3/8/8/8/8/8/6P1/6K1 w - - 0 1", W, 0, []),                      # a light bishop, the king on dark
    ("pawn_storm", "4k3/8/8/6p1/7p/8/5PPP/6K1 w - - 0 1", W, 2, sq("h4", "g5")),
    ("pawn_storm", "4k3/8/6p1/8/8/8/5PPP/6K1 w - - 0 1", W, 0, []),
    ("safe_checks", "6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1", W, 1, pairs("a1-a8")),
    ("safe_checks", "1r4k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1", W, 0, []),
    ("colour_holes", "4k3/8/8/8/8/6P1/1b3P1P/6K1 w - - 0 1", W, 0, []),                     # the enemy's is dark: f2, h2 pawns; dark zone squares guarded
    ("colour_holes", "2b1k3/8/8/8/8/6P1/5P1P/6K1 w - - 0 1", W, 5, sq("f1", "h1", "g2", "f3", "h3")),
    ("king_active", "8/8/8/3k4/8/8/8/K7 w - - 0 1", B, 3, sq("d5")),
    ("king_active", "8/8/8/3k4/8/8/8/K7 w - - 0 1", W, 0, []),
    ("king_escort", "8/7k/8/2KP4/8/8/8/8 w - - 0 1", W, 1, sq("d5")),
    ("king_escort", "8/3k4/8/3P4/8/8/8/6K1 w - - 0 1", W, 0, []),
    ("chain", "4k3/8/8/4P3/3P4/2P5/8/4K3 w - - 0 1", W, 2, sq("d4", "e5")),
    ("tension", "4k3/8/8/3p4/2P1P3/8/8/4K3 w - - 0 1", W, 2, pairs("c4-d5", "e4-d5")),
    ("tension", "4k3/8/8/3p4/2P1P3/8/8/4K3 w - - 0 1", B, 2, pairs("d5-c4", "d5-e4")),
    ("pawn_break", "4k3/8/3p4/8/8/8/4P3/4KR2 w - - 0 1", W, 0, []),
    ("pawn_break", "4k3/8/3p4/8/4P3/8/8/4KR2 w - - 0 1", W, 0, []),                         # d6 attacks e5, nothing defends it
    ("pawn_break", "4k3/8/3p4/8/4PP2/8/8/4K3 w - - 0 1", W, 1, pairs("e4-e5")),
    ("majority", "4k3/ppp3pp/8/8/8/8/PP3PPP/4K3 w - - 0 1", W, 1, ["kingside"]),
    ("majority", "4k3/ppp3pp/8/8/8/8/PP3PPP/4K3 w - - 0 1", B, 1, ["queenside"]),
    ("passer_blocked", "8/8/3k4/3P4/8/8/8/4K3 w - - 0 1", W, 1, sq("d5")),
    ("passer_blocked", "8/3k4/8/3P4/8/8/8/4K3 w - - 0 1", W, 0, []),
    ("rook_behind_passer", "4k3/8/8/3P4/8/8/8/3RK3 w - - 0 1", W, 1, pairs("d1-d5")),
    ("rook_behind_passer", "3Rk3/8/8/3P4/8/8/8/4K3 w - - 0 1", W, 0, []),
    ("weak_pawn_hit", "3rk3/8/8/8/3P4/8/8/4K3 w - - 0 1", W, 1, sq("d4")),
    ("weak_pawn_hit", "3rk3/8/8/8/3P4/2P5/8/4K3 w - - 0 1", W, 0, []),
    ("centre_pawns", "4k3/8/8/4p3/3PP3/8/8/4K3 w - - 0 1", W, 2, sq("d4", "e4")),
    ("outpost_ready", "4k3/8/8/8/4P3/2N5/8/4K3 w - - 0 1", W, 1, pairs("c3-d5")),
    ("outpost_ready", "4k3/2p5/8/8/4P3/2N5/8/4K3 w - - 0 1", W, 0, []),
    ("long_diagonal", "4k3/8/8/8/8/8/6B1/4K3 w - - 0 1", W, 1, sq("g2")),
    ("long_diagonal", "4k3/8/8/3p4/8/8/6B1/4K3 w - - 0 1", W, 0, []),
    ("battery", "4k3/8/8/8/8/8/3Q4/3RK3 w - - 0 1", W, 1, [3]),
    ("battery", "4k3/8/8/8/8/3P4/3Q4/3RK3 w - - 0 1", W, 0, []),
    ("rooks_connected", "4k3/8/8/8/8/8/4K3/R6R w - - 0 1", W, 1, pairs("a1-h1")),
    ("rooks_connected", "4k3/8/8/8/8/8/8/R3K2R w - - 0 1", W, 0, []),
    ("overloaded", "2r1r1k1/8/8/8/8/2N1N3/3Q4/7K w - - 0 1", W, 1, pairs("d2-c3", "d2-e3")),
    ("overloaded", "2r3k1/8/8/8/8/2N1N3/3Q4/7K w - - 0 1", W, 0, []),
    ("pinned", "4r1k1/8/8/8/8/4N3/8/4K3 w - - 0 1", W, 1, sq("e3")),
    ("entry", "4k3/8/8/8/8/8/8/R3K3 w - - 0 1", W, 4, sq("a5", "a6", "a7", "a8")),
]


@pytest.mark.parametrize("name,fen,side,value,items", CASES, ids=[f"{c[0]}-{i}" for i, c in enumerate(CASES)])
def test_detector(name, fen, side, value, items):
    v, it = D.FUNCS[name](chess.Board(fen), side)
    assert v == value, (name, v, D.describe(name, it))
    if items is not None:
        assert sorted(it) == sorted(items)


@pytest.mark.parametrize("name", list(D.NEW))
def test_colour_flip(name):
    """A detector says the same of the mirrored board for the other side."""
    for fen in ("r1bqk2r/pp2bppp/2n1pn2/2pp4/3P4/2PBPN2/PP1N1PPP/R1BQ1RK1 w kq - 0 8", "8/5k2/3p2p1/2pP3p/2P2P1P/4K1P1/8/8 w - - 0 1",
                "2r2rk1/1bq1bppp/p2ppn2/1p6/3NPP2/1BN1B3/PPP1Q1PP/3R1R1K b - - 0 14"):
        b = chess.Board(fen)
        m = b.mirror()
        for c in (W, B):
            assert D.FUNCS[name](b, c)[0] == D.FUNCS[name](m, not c)[0]


def test_every_new_detector_has_a_case_and_a_definition():
    assert {c[0] for c in CASES} == set(D.NEW)
    assert all(len(v[2]) > 20 for v in D.NEW.values())
    assert len(D.NAMES) == len(set(D.NAMES))
    assert D.HARM <= set(D.NAMES)
