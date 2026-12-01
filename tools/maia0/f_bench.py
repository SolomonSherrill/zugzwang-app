"""MAIA-0 F: could it ship? Size, memory, CPU speed, and an ONNX export (MAIA.md "F. Could it ship"). Nothing packaged.

    .work/maia0/venv/bin/python tools/maia0/f_bench.py positions <c_games.jsonl> <out.pt> [n=1000]
    .work/maia0/venv/bin/python tools/maia0/f_bench.py torch <size> <positions.pt> <threads>      (one row of speed)
    .work/maia0/venv/bin/python tools/maia0/f_bench.py export <size> <positions.pt> <out_dir>      (ONNX, int8, compared)
    .work/maia0/venv/bin/python tools/maia0/f_bench.py onnx <size> <positions.pt> <threads> <model.onnx>

"positions": the first n half-B positions (hash order of game id + ply) of C's games, encoded once (Maia's input tensor,
the legal-move indices, the mover's and opponent's ratings), so every runtime sees the same inputs. "torch"/"onnx": on
the CPU at the given threads: model load time; latency of one position (median of 500 single-position calls, after 20
warm-up calls); throughput in batches of 64 over all n; printed as one JSON line. Peak memory comes from running the
same command under /usr/bin/time -l (f_ship.sh). "export": torch.onnx.export (the TorchScript exporter, opset 17, dynamic batch; RMSNorm written out, as _rms_forward says), ONNX Runtime
CPU, and a dynamic int8 quantisation of it; each compared with PyTorch on all n positions: the largest absolute
difference in any legal move's probability and the share whose top move agrees; file sizes.
"""
from __future__ import annotations

import hashlib
import json
import os
import statistics
import sys
import time
from pathlib import Path

import chess
import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.maia0.maia_infer import Maia, game_tokens  # noqa: E402

OPSET = int(os.environ.get("MAIA0_OPSET", "17"))
DYNAMO = os.environ.get("MAIA0_DYNAMO", "0") == "1"


def positions(src, out, n=1000):
    m = Maia("5m", "cpu")             # only for the encoding and the move index (size-independent)
    rows = []
    for line in open(src):
        g = json.loads(line)
        if g["half"] != 1:
            continue
        b = chess.Board()
        mv = []
        for s in g["san"]:
            x = b.parse_san(s)
            mv.append(x)
            b.push(x)
        for i in range(len(mv)):
            rows.append((hashlib.sha1(f"maia0-f:{g['id']}:{i}".encode()).hexdigest(), g, mv, i))
    rows.sort(key=lambda t: t[0])
    rows = rows[:n]
    X, SE, OE, LEG, KEYS = [], [], [], [], []
    for _, g, mv, i in rows:
        toks = game_tokens(chess.Board(), mv[:i])
        b = chess.Board()
        for x in mv[:i]:
            b.push(x)
        X.append(m.tokens(toks))
        w = b.turn == chess.WHITE
        SE.append(g["we"] if w else g["be"])
        OE.append(g["be"] if w else g["we"])
        LEG.append(m.legal(b)[1])
        KEYS.append([g["id"], i])
    torch.save({"x": torch.stack(X), "se": torch.tensor(SE), "oe": torch.tensor(OE), "legal": LEG, "keys": KEYS}, out)
    print(f"{len(KEYS)} positions encoded to {out}")


def probs(logits, legal):
    out = []
    for k, idx in enumerate(legal):
        z = logits[k, idx].astype(np.float64)
        z = np.exp(z - z.max())
        out.append(z / z.sum())
    return out


def bench(run, P, threads, n_lat=500):
    x, se, oe = P["x"], P["se"], P["oe"]
    for i in range(20):
        run(x[i:i + 1], se[i:i + 1], oe[i:i + 1])
    lat = []
    for i in range(n_lat):
        j = i % len(x)
        t = time.perf_counter()
        run(x[j:j + 1], se[j:j + 1], oe[j:j + 1])
        lat.append(time.perf_counter() - t)
    t = time.perf_counter()
    for s in range(0, len(x), 64):
        run(x[s:s + 64], se[s:s + 64], oe[s:s + 64])
    thr = len(x) / (time.perf_counter() - t)
    return {"threads": threads, "latency_ms_median": round(1000 * statistics.median(lat), 2),
            "latency_ms_p90": round(1000 * sorted(lat)[int(0.9 * len(lat))], 2), "batch64_pos_per_s": round(thr, 1)}


def torch_row(size, ppath, threads):
    torch.set_num_threads(threads)
    t0 = time.perf_counter()
    m = Maia(size, "cpu", threads=threads)
    load = time.perf_counter() - t0
    P = torch.load(ppath, weights_only=False)

    @torch.no_grad()
    def run(x, se, oe):
        return m.model(x, se.long(), oe.long())[0]
    r = bench(run, P, threads)
    print(json.dumps({"runtime": "torch", "size": size, "load_s": round(load, 2), **r}))


class Wrap(torch.nn.Module):
    def __init__(self, model):
        super().__init__()
        self.model = model

    def forward(self, x, se, oe):
        move, value, _ = self.model(x, se, oe)
        return move, value


def _rms_forward(self, x):
    """RMSNorm written out (the legacy ONNX exporter has no aten::rms_norm); the same arithmetic, checked below
    against PyTorch's own on every position."""
    eps = self.eps if self.eps is not None else torch.finfo(x.dtype).eps
    dims = tuple(range(-len(self.normalized_shape), 0))
    y = x * torch.rsqrt(x.pow(2).mean(dims, keepdim=True) + eps)
    return y * self.weight if self.weight is not None else y


def export(size, ppath, out_dir):
    import onnxruntime as ort
    from onnxruntime.quantization import QuantType, quantize_dynamic
    os.makedirs(out_dir, exist_ok=True)
    m = Maia(size, "cpu")
    P = torch.load(ppath, weights_only=False)
    x, se, oe = P["x"], P["se"].long(), P["oe"].long()
    path = os.path.join(out_dir, f"maia3-{size}.onnx")
    w = Wrap(m.model).eval()
    with torch.no_grad():
        ref = torch.cat([w(x[s:s + 64], se[s:s + 64], oe[s:s + 64])[0] for s in range(0, len(x), 64)]).numpy()
    torch.nn.RMSNorm.forward = _rms_forward
    torch.onnx.export(w, (x[:2], se[:2], oe[:2]), path, input_names=["tokens", "self_elo", "oppo_elo"],
                      output_names=["move_logits", "value_logits"], opset_version=OPSET,
                      dynamic_axes={"tokens": {0: "b"}, "self_elo": {0: "b"}, "oppo_elo": {0: "b"},
                                    "move_logits": {0: "b"}, "value_logits": {0: "b"}}, dynamo=DYNAMO)
    qpath = os.path.join(out_dir, f"maia3-{size}.int8.onnx")
    quantize_dynamic(path, qpath, weight_type=QuantType.QInt8)
    pref = probs(ref, P["legal"])
    res = {"size": size, "onnx_bytes": os.path.getsize(path), "int8_bytes": os.path.getsize(qpath),
           "checkpoint_bytes": os.path.getsize(m.cfg.checkpoint_path)}
    for tag, pth in (("onnx", path), ("int8", qpath)):
        so = ort.SessionOptions()
        so.intra_op_num_threads = 4
        sess = ort.InferenceSession(pth, so, providers=["CPUExecutionProvider"])
        outs = np.concatenate([sess.run(["move_logits"], {"tokens": x[s:s + 64].numpy(), "self_elo": se[s:s + 64].numpy(),
                                                          "oppo_elo": oe[s:s + 64].numpy()})[0] for s in range(0, len(x), 64)])
        po = probs(outs, P["legal"])
        res[f"{tag}_max_abs_prob_diff"] = float(max(np.abs(a - b).max() for a, b in zip(pref, po)))
        res[f"{tag}_top1_agree"] = round(float(np.mean([a.argmax() == b.argmax() for a, b in zip(pref, po)])), 4)
        res[f"{tag}_positions"] = len(po)
    print(json.dumps(res))


def onnx_row(size, ppath, threads, model):
    import onnxruntime as ort
    P = torch.load(ppath, weights_only=False)
    so = ort.SessionOptions()
    so.intra_op_num_threads = threads
    so.inter_op_num_threads = 1
    t0 = time.perf_counter()
    sess = ort.InferenceSession(model, so, providers=["CPUExecutionProvider"])
    load = time.perf_counter() - t0
    P = {"x": P["x"].numpy(), "se": P["se"].long().numpy(), "oe": P["oe"].long().numpy()}

    def run(x, se, oe):
        return sess.run(["move_logits"], {"tokens": x, "self_elo": se, "oppo_elo": oe})
    r = bench(run, P, threads)
    print(json.dumps({"runtime": "onnxruntime" + (" int8" if "int8" in model else ""), "size": size,
                      "load_s": round(load, 2), **r}))


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "positions":
        positions(sys.argv[2], sys.argv[3], int(sys.argv[4]) if len(sys.argv) > 4 else 1000)
    elif cmd == "torch":
        torch_row(sys.argv[2], sys.argv[3], int(sys.argv[4]))
    elif cmd == "export":
        export(sys.argv[2], sys.argv[3], sys.argv[4])
    elif cmd == "onnx":
        onnx_row(sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5])
