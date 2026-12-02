"""MAIA-1B C: the converted models (`.npz`, numpy) against Maia-3 in PyTorch, on MAIA-0 F's 1,000 positions.

    .work/maia0/venv/bin/python tools/maia1/check_parity.py <positions.pt> <npz_dir> <set_out.txt> [sizes...]

Runs in Maia's own environment (`.work/maia0/venv`: PyTorch and Maia-3 at the pinned commit; never the app's). For each
size: PyTorch's move logits and value (`tools/maia0/maia_infer.Maia`, the pinned checkpoint) and numpy's
(`zugzwang.maia.net.Net` on the converted file), in batches of 64 on the same input tensors. Prints one JSON line per size:
the largest absolute difference in any legal move's probability (softmax over the legal moves, as Maia's UCI engine
scores them), the share of positions whose top move agrees, the largest logit and value differences. Writes the set (the
Lichess game id and ply of each position, the measurement house rule) to <set_out.txt>.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.maia0.maia_infer import Maia  # noqa: E402
from zugzwang.maia.net import Net  # noqa: E402


def probs(lg, legal):
    out = []
    for k, idx in enumerate(legal):
        z = lg[k, idx].astype(np.float64)
        z = np.exp(z - z.max())
        out.append(z / z.sum())
    return out


def main() -> None:
    ppath, npz_dir, set_out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    sizes = sys.argv[4:] or ["23m", "79m"]
    P = torch.load(ppath, weights_only=False)
    x, se, oe, legal = P["x"], P["se"].long(), P["oe"].long(), P["legal"]
    set_out.write_text("".join(f"lichess {g} {i}\n" for g, i in P["keys"]))
    for size in sizes:
        m = Maia(size, "cpu")
        net = Net(npz_dir / f"maia3-{size}.npz")
        ref_l, ref_v, got_l, got_v = [], [], [], []
        with torch.no_grad():
            for s in range(0, len(x), 64):
                lm, lv, _ = m.model(x[s:s + 64], se[s:s + 64], oe[s:s + 64])
                ref_l.append(lm.numpy())
                ref_v.append(torch.softmax(lv, -1).numpy())
                gl, gv = net.forward(x[s:s + 64].numpy(), se[s:s + 64].numpy(), oe[s:s + 64].numpy(), value=True)
                got_l.append(gl)
                got_v.append(gv)
        rl, gl, rv, gv = (np.concatenate(a) for a in (ref_l, got_l, ref_v, got_v))
        pa, pb = probs(rl, legal), probs(gl, legal)
        print(json.dumps({
            "size": size, "positions": len(legal), "file": f"maia3-{size}.npz",
            "max_abs_prob_diff": float(max(np.abs(a - b).max() for a, b in zip(pa, pb))),
            "top1_agree": float(np.mean([a.argmax() == b.argmax() for a, b in zip(pa, pb)])),
            "top1_agree_count": int(sum(a.argmax() == b.argmax() for a, b in zip(pa, pb))),
            "max_abs_legal_logit_diff": float(max(np.abs(rl[k, i] - gl[k, i]).max() for k, i in enumerate(legal))),
            "max_abs_value_diff": float(np.abs(rv - gv).max()),
            "torch": torch.__version__, "numpy": np.__version__}), flush=True)


if __name__ == "__main__":
    main()
