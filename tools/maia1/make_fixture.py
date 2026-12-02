"""MAIA-1B: the tests' fixture, a tiny Maia-3 (random weights, Maia-3's own code) and what PyTorch makes of it.

    .work/maia0/venv/bin/python tools/maia1/make_fixture.py tests/maia1/fixtures

Runs in Maia's own environment (PyTorch and Maia-3 at the pinned commit). Writes:
- `tiny.pt`: a MAIA3Model with a small config (TINY, the shipped sizes' architecture at small widths, two blocks), its
  parameters drawn at random (seed 1, normal with std 0.2, so no layer is the identity), saved by `torch.save` as a
  plain state dict, as the published checkpoints are (with the "smolgen" names they use and the ponder head);
- `tiny_ref.npz`: for 48 positions of three seeded random games (a promotion, castling, en passant and both sides to move
  among them): each game's moves (UCI, from the standard start) and the ply of each position, Maia-3's input tokens for it
  (`maia3.dataset`, eight positions of history padded with the earliest, as Maia's UCI engine with history builds them),
  packed as bits, the two ratings, the legal moves' indices in Maia's move order, PyTorch's logits for those legal moves
  (in the same order) and its value probabilities.
The tests convert `tiny.pt` with tools/maia1/export.py and check zugzwang/maia/ against these, with no PyTorch.
"""
from __future__ import annotations

import argparse
import random
from collections import deque
from pathlib import Path

import chess
import numpy as np
import torch

from maia3.dataset import get_historical_tokens, tokenize_board
from maia3.models import MAIA3Model
from maia3.utils import get_all_possible_moves, mirror_move

TINY = dict(history=8, use_padding=True, include_time_info=False, dim_emb=8, num_blocks=2, mlp_ratio=2.0, dropout=0.0,
            use_gab=True, use_relative_bias=False, use_absolute_pe=False, use_rms_norm=True, omit_qkv_biases=True,
            activation="gelu", dim_vit=32, head_hid_dim=32, num_heads=4, gab_gen_size=8, gab_per_square_dim=4,
            gab_intermediate_dim=16)
#: the tiny config in zugzwang/maia/net.py's CONFIG_KEYS order (export.convert's cfg)
TINY_NET = dict(dim=32, heads=4, gab_gen=8, gab_per_square=4, gab_inter=16, history=8, blocks=2, head_hid=32,
                dim_emb=8, mlp_dim=64)


def games(seed: int = 7, want: int = 3) -> list[list[str]]:
    """Seeded random games, kept when, together, they hold a promotion, castling and an en passant capture."""
    rng = random.Random(seed)
    out: list[list[str]] = []
    seen = {"promo": False, "castle": False, "ep": False}
    while len(out) < want:
        b = chess.Board()
        mv: list[str] = []
        got = set()
        while not b.is_game_over() and len(mv) < 160:
            legal = list(b.legal_moves)
            pri = [m for m in legal if m.promotion or b.is_castling(m) or b.is_en_passant(m)]
            m = rng.choice(pri) if pri and rng.random() < 0.5 else rng.choice(legal)
            if m.promotion:
                got.add("promo")
            if b.is_castling(m):
                got.add("castle")
            if b.is_en_passant(m):
                got.add("ep")
            mv.append(m.uci())
            b.push(m)
        if got - {k for k, v in seen.items() if v} or len(out) + 1 == want and all(seen.values()):
            out.append(mv)
            for k in got:
                seen[k] = True
    return out


class Cfg:
    def __init__(self, d):
        self.__dict__.update(d)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    out = Path(ap.parse_args().out)
    out.mkdir(parents=True, exist_ok=True)
    torch.manual_seed(1)
    cfg = Cfg(TINY)
    model = MAIA3Model(cfg)
    with torch.no_grad():
        for p in model.parameters():
            p.copy_(torch.randn_like(p) * 0.2)
    model.eval()
    # the shared GAB weight stays one storage under each layer's name, as in the published checkpoints
    sd = {k.replace("gab", "smolgen"): v.detach() for k, v in model.state_dict().items()}
    torch.save(sd, out / "tiny.pt")

    all_moves = get_all_possible_moves()
    index = {m: i for i, m in enumerate(all_moves)}
    G = games()
    rng = random.Random(11)
    X, SE, OE, LEG, LENS, GAME, PLY = [], [], [], [], [], [], []
    for gi, mv in enumerate(G):
        b = chess.Board()
        hist = deque(maxlen=8)
        hist.append(tokenize_board(b))
        plies = set(rng.sample(range(len(mv)), 14))
        for i, u in enumerate(mv):
            m = chess.Move.from_uci(u)
            if i in plies or m.promotion or b.is_en_passant(m) or b.is_castling(m) or i < 2:
                X.append(get_historical_tokens(deque(hist), cfg, 0.0, 0.0, 0.0, 0.0))
                SE.append(rng.randrange(0, 5200))
                OE.append(rng.randrange(0, 5200))
                idx = [index[x.uci() if b.turn == chess.WHITE else mirror_move(x.uci())] for x in b.legal_moves]
                LEG.extend(idx)
                LENS.append(len(idx))
                GAME.append(gi)
                PLY.append(i)
            b.push(m)
            hist.append(tokenize_board(b))
    x = torch.stack(X)
    with torch.no_grad():
        lg, lv, _ = model(x, torch.tensor(SE), torch.tensor(OE))
    xb = x.numpy()
    assert xb.shape[2] == 97 and set(np.unique(xb[:, :, :96])) <= {0.0, 1.0} and not xb[:, :, 96].any()
    np.savez_compressed(out / "tiny_ref.npz",
                        moves=np.array([" ".join(g) for g in G]), game=np.array(GAME), ply=np.array(PLY),
                        x_bits=np.packbits(xb[:, :, :96].astype(np.uint8), axis=-1), se=np.array(SE), oe=np.array(OE),
                        legal=np.array(LEG), lens=np.array(LENS),
                        legal_logits=np.concatenate([lg[k, idx].numpy() for k, idx in enumerate(np.split(np.array(LEG), np.cumsum(LENS)[:-1]))]),
                        value=torch.softmax(lv, -1).numpy())
    print(f"{len(X)} positions; tiny.pt {(out / 'tiny.pt').stat().st_size} bytes; "
          f"tiny_ref.npz {(out / 'tiny_ref.npz').stat().st_size} bytes")


if __name__ == "__main__":
    main()
