"""MAIA-0: Maia-3 in batches, exactly as its UCI engine scores a position (maia3/uci.py `score_moves`): the same
tokenisation (each of the last 8 positions from its own side to move, padded with the earliest), the same Elo inputs,
the move logits masked to the legal moves and soft-maxed; no clock input (the UCI engine passes none).

Runs in Maia's own environment (.work/maia0/venv), never the app's. MAIA.md, B and C.
"""
from __future__ import annotations

import json
import os
from collections import deque
from pathlib import Path

import chess
import torch

from maia3.dataset import get_historical_tokens, tokenize_board
from maia3.uci import load_model, parse_args
from maia3.utils import get_all_possible_moves, mirror_move

WORK = Path(os.environ.get("MAIA0_WORK", Path.home() / "zugzwang" / ".work" / "maia0"))
SIZES = {"5m": "UofTCSSLab/Maia3-5M", "23m": "UofTCSSLab/Maia3-23M", "79m": "UofTCSSLab/Maia3-79M"}


def checkpoint(size: str) -> str:
    return json.loads((WORK / "weights.json").read_text())[SIZES[size]]["path"]


class Maia:
    def __init__(self, size: str, device: str = "cpu", threads: int | None = None):
        if threads:
            torch.set_num_threads(threads)
        self.size = size
        self.cfg = parse_args(["--model", f"maia3-{size}", "--checkpoint-path", checkpoint(size),
                               "--device", device, "--no-use-amp", "--use-uci-history"])
        self.device = device
        self.model = load_model(self.cfg)
        self.all_moves = get_all_possible_moves()
        self.index = {m: i for i, m in enumerate(self.all_moves)}

    # one position's input from the positions so far (oldest first, the current last)
    def tokens(self, boards_tok: list) -> torch.Tensor:
        hist = deque(boards_tok[-self.cfg.history:], maxlen=self.cfg.history)
        return get_historical_tokens(hist, self.cfg, base=0.0, inc=0.0, clk_left_before=0.0, clk_ponder=0.0)

    def legal(self, board: chess.Board) -> tuple[list[chess.Move], list[int]]:
        moves, idx = [], []
        for m in board.legal_moves:
            u = m.uci() if board.turn == chess.WHITE else mirror_move(m.uci())
            if u in self.index:
                moves.append(m)
                idx.append(self.index[u])
        return moves, idx

    @torch.no_grad()
    def batch(self, items: list[tuple[torch.Tensor, chess.Board, int, int]], with_value: bool = False):
        """items: (tokens, board, self_elo, oppo_elo). Returns, per item, {move uci: probability} over the legal
        moves (and the value head's [loss, draw, win] for the side to move when asked)."""
        if not items:
            return []
        x = torch.stack([it[0] for it in items]).to(self.device)
        se = torch.tensor([int(it[2]) for it in items], dtype=torch.long, device=self.device)
        oe = torch.tensor([int(it[3]) for it in items], dtype=torch.long, device=self.device)
        logits, value, _ = self.model(x, se, oe)
        logits = logits.float().cpu()
        value = torch.softmax(value.float(), dim=-1).cpu() if with_value else None
        out = []
        for k, (_t, board, _s, _o) in enumerate(items):
            moves, idx = self.legal(board)
            p = torch.softmax(logits[k, idx], dim=-1).tolist()
            d = {m.uci(): pk for m, pk in zip(moves, p)}
            out.append((d, value[k].tolist()) if with_value else d)
        return out


def game_tokens(start: chess.Board, moves: list[chess.Move]) -> list[torch.Tensor]:
    """The tokenisation of every position of a game (index i = before move i)."""
    b = start.copy(stack=False)
    toks = [tokenize_board(b)]
    for m in moves:
        b.push(m)
        toks.append(tokenize_board(b))
    return toks
