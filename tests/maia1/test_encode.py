"""MAIA-1B D: zugzwang/maia/encode.py against Maia-3's own encoding of the fixture's positions (tests/maia1/fixtures,
made by Maia-3's code: tools/maia1/make_fixture.py)."""
from __future__ import annotations

from pathlib import Path

import chess
import numpy as np

from zugzwang.maia import encode

FIX = Path(__file__).parent / "fixtures"


def fixture():
    z = np.load(FIX / "tiny_ref.npz", allow_pickle=False)
    games = [str(g).split() for g in z["moves"]]
    x = np.unpackbits(z["x_bits"], axis=-1)[:, :, :96].astype(np.float32)
    legal = np.split(z["legal"], np.cumsum(z["lens"])[:-1])
    return z, games, x, legal


def test_input_identical_to_maia3_on_every_fixture_position():
    z, games, x, legal = fixture()
    for k, (g, p) in enumerate(zip(z["game"], z["ply"])):
        boards = encode.game_positions(None, games[g][:p])
        got = encode.stack([encode.planes(b) for b in boards[-encode.HISTORY:]])
        assert got.dtype == np.float32 and got.shape == (64, 96)
        assert np.array_equal(got, x[k]), (g, p)


def test_legal_move_indices_identical_to_maia3():
    z, games, _x, legal = fixture()
    for k, (g, p) in enumerate(zip(z["game"], z["ply"])):
        b = encode.game_positions(None, games[g][:p])[-1]
        _, idx = encode.legal(b)
        assert idx.tolist() == legal[k].tolist(), (g, p)   # python-chess's order, as Maia-3 builds the mask


def test_the_fixture_covers_promotions_castling_en_passant_and_black():
    z, games, _x, _legal = fixture()
    seen = set()
    for g, p in zip(z["game"], z["ply"]):
        b = encode.game_positions(None, games[g][:p])[-1]
        for m in b.legal_moves:
            if m.promotion:
                seen.add("promotion")
            if b.is_castling(m):
                seen.add("castling")
            if b.is_en_passant(m):
                seen.add("en passant")
        if b.turn == chess.BLACK:
            seen.add("black to move")
    assert seen == {"promotion", "castling", "en passant", "black to move"}


def test_move_order_and_mirroring():
    assert len(encode.ALL_MOVES) == 4352 and encode.ALL_MOVES[64 * 12 + 28] == "e2e4"
    assert encode.ALL_MOVES[4096] == "a7a8q" and encode.ALL_MOVES[4351] == "h7h8n"
    b = chess.Board()
    assert encode.move_index(b, chess.Move.from_uci("e2e4")) == 12 * 64 + 28
    b.push_uci("e2e4")
    # black's e7e5 is indexed as white's e2e4 on the mirrored board
    assert encode.move_index(b, chess.Move.from_uci("e7e5")) == 12 * 64 + 28
    b = chess.Board("8/8/8/8/8/8/1p6/K1k5 b - - 0 1")
    # black's b2a1n (a capture-promotion, mirrored to b7a8n): from-file b (1), to-file a (0), knight (3)
    assert encode.move_index(b, chess.Move.from_uci("b2b1n")) == 4096 + (1 * 8 + 1) * 4 + 3
    assert encode.ALL_MOVES[encode.move_index(b, chess.Move.from_uci("b2b1n"))] == "b7b8n"


def test_short_history_is_padded_with_the_earliest_position():
    boards = encode.game_positions(None, ["e2e4", "e7e5"])
    x = encode.stack([encode.planes(b) for b in boards])
    first = encode.planes(boards[0]).astype(np.float32)
    for i in range(6):
        assert np.array_equal(x[:, 12 * i:12 * i + 12], first)
    assert np.array_equal(x[:, 84:96], encode.planes(boards[2]))


def test_illegal_move_is_refused():
    import pytest
    with pytest.raises(ValueError, match="illegal"):
        encode.game_positions(None, ["e2e5"])
