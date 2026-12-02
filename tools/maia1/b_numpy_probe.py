# Copyright of the ported arithmetic: Maia-3 (github.com/CSSLab/maia3, commit 1e13597c42d4858b7cfd7cfdae01e297263364b2,
# maia3/models.py), licensed under the GNU Affero General Public License version 3 (AGPL-3.0). This file ports its forward
# pass to numpy and is distributed under the same licence (AGPL-3.0), combined with Zugzwang's GPL-3.0-or-later code as
# GPLv3 and AGPLv3 section 13 allow. Measurement tool only: nothing in the app imports it.
"""MAIA-1 B: what inference without ONNX Runtime would cost (numpy only), measured, nothing shipped (MAIA.md "MAIA-1", B).

ONNX Runtime has no wheel for the app's Python (3.15) on any beta target, and no current build at all for macOS x86_64
(review/scratch/maia1/b_runtime.md). numpy has cp315 wheels on all three. This probe prices that way round: Maia-3's forward
pass (maia3/models.py at the pinned commit, AGPL-3.0) written in numpy, checked against PyTorch and timed.

    .work/maia0/venv/bin/python tools/maia1/b_numpy_probe.py dump <size> <positions.pt> <out_dir>
        (Maia's own environment: the state dict as weights-<size>.npz, and the 1,000 positions of MAIA-0 F with
         PyTorch's move logits for them as inputs-<size>.npz)
    <any python with numpy> tools/maia1/b_numpy_probe.py run <out_dir> <size> <threads>
        (numpy only: the largest absolute difference in any legal move's probability against PyTorch, the share whose
         top move agrees, latency of one position (median of 500 after 20 warm-up calls) and throughput in batches of 64;
         one JSON line)

Threads: the BLAS thread count is set from <threads> through the environment before numpy is imported.
"""
from __future__ import annotations

import json
import os
import sys
import time

CFG = {"5m": (256, 8, 64, 32), "23m": (512, 16, 128, 32), "79m": (1024, 32, 128, 32)}  # dim, heads, gab_gen, per_square


def dump(size, ppath, out):
    import numpy as np
    import torch
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
    from tools.maia0.maia_infer import Maia
    os.makedirs(out, exist_ok=True)
    m = Maia(size, "cpu")
    sd = {k: v.detach().float().numpy() for k, v in m.model.state_dict().items()}
    np.savez(os.path.join(out, f"weights-{size}.npz"), **sd)
    P = torch.load(ppath, weights_only=False)
    x, se, oe = P["x"], P["se"].long(), P["oe"].long()
    with torch.no_grad():
        ref = torch.cat([m.model(x[s:s + 64], se[s:s + 64], oe[s:s + 64])[0] for s in range(0, len(x), 64)]).numpy()
    lens = np.array([len(i) for i in P["legal"]])
    np.savez(os.path.join(out, f"inputs-{size}.npz"), x=x.numpy(), se=se.numpy(), oe=oe.numpy(), ref=ref,
             legal=np.concatenate([np.array(i) for i in P["legal"]]), lens=lens)
    print(json.dumps({"size": size, "positions": int(len(x)), "weights_bytes": os.path.getsize(os.path.join(out, f"weights-{size}.npz"))}))


def run(out, size, threads):
    for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[v] = str(threads)
    import numpy as np
    dim, H, gen, psq = CFG[size]
    t0 = time.perf_counter()
    W = dict(np.load(os.path.join(out, f"weights-{size}.npz")))
    load = time.perf_counter() - t0
    I = np.load(os.path.join(out, f"inputs-{size}.npz"))
    f32 = np.float32
    eps32 = f32(np.finfo(np.float32).eps)

    def lin(x, p, bias=True):
        y = x @ W[p + ".weight"].T
        return y + W[p + ".bias"] if bias else y

    def ln(x, p, eps=1e-5):
        mu = x.mean(-1, keepdims=True)
        var = ((x - mu) ** 2).mean(-1, keepdims=True)
        return (x - mu) / np.sqrt(var + f32(eps)) * W[p + ".weight"] + W[p + ".bias"]

    def rms(x, p):
        return x / np.sqrt((x * x).mean(-1, keepdims=True) + eps32) * W[p + ".weight"]

    def erf(x):  # Abramowitz and Stegun 7.1.26, absolute error below 1.5e-7
        s = np.sign(x)
        a = np.abs(x)
        t = 1 / (1 + f32(0.3275911) * a)
        y = 1 - (((((f32(1.061405429) * t - f32(1.453152027)) * t) + f32(1.421413741)) * t - f32(0.284496736)) * t
                 + f32(0.254829592)) * t * np.exp(-a * a)
        return s * y

    def gelu(x):
        return f32(0.5) * x * (1 + erf(x / f32(np.sqrt(2))))

    def softmax(z, axis=-1):
        z = z - z.max(axis, keepdims=True)
        e = np.exp(z)
        return e / e.sum(axis, keepdims=True)

    def elo(e):
        w = np.clip(e.astype(f32), 0, 5000)[:, None] / f32(5000)
        return w * W["elo_embedding_low.weight"][0] + (1 - w) * W["elo_embedding_high.weight"][0]

    gabw = W["gab_shared_weight"]
    dh = dim // H
    r7 = list(range(48, 56))
    r8 = list(range(56, 64))
    pf = np.repeat(np.array(r7), 32)
    pt = np.tile(np.repeat(np.array(r8), 4), 8)
    ptf = np.tile(np.repeat(np.arange(8), 4), 8)
    pp = np.tile(np.arange(4), 64)

    def forward(x, se, oe):
        B = x.shape[0]
        x = x[:, :, :96].astype(f32)
        e = np.concatenate([x, np.broadcast_to(elo(se)[:, None, :], (B, 64, 128)),
                            np.broadcast_to(elo(oe)[:, None, :], (B, 64, 128))], -1)
        h = lin(e, "token_projection")
        for i in range(8):
            p = f"transformer.layers.{i}."
            a = p + "self_attn."
            y = lin(h, a + "sm1").reshape(B, 64 * psq)
            y = gelu(lin(y, a + "sm2"))
            y = ln(y, a + "ln1")
            y = gelu(lin(y, a + "sm3"))
            y = ln(y, a + "ln2").reshape(B, H, gen)
            bias = (y @ gabw.T).reshape(B, H, 64, 64)
            qkv = h @ W[a + "mha.in_proj_weight"].T
            q, k, v = (qkv[..., j * dim:(j + 1) * dim].reshape(B, 64, H, dh).transpose(0, 2, 1, 3) for j in range(3))
            att = softmax(q @ k.transpose(0, 1, 3, 2) / f32(np.sqrt(dh)) + bias)
            o = (att @ v).transpose(0, 2, 1, 3).reshape(B, 64, dim) @ W[a + "mha.out_proj.weight"].T
            h = rms(h + o, p + "norm1")
            h = rms(h + lin(gelu(lin(h, p + "linear1")), p + "linear2"), p + "norm2")
        h = ln(h, "transformer.norm")
        sf = lin(h, "proj_sq_from", False)
        st = lin(h, "proj_sq_to", False)
        sc = sf @ st.transpose(0, 2, 1) / f32(np.sqrt(dim))
        promo = lin(st[:, r8, :], "promo_bias_proj", False) * f32(np.sqrt(dim))
        pl = sc[:, pf, pt] + promo[:, ptf, pp]
        return np.concatenate([sc.reshape(B, 4096), pl], 1)

    x, se, oe, ref = I["x"], I["se"], I["oe"], I["ref"]
    legal = np.split(I["legal"], np.cumsum(I["lens"])[:-1])
    got = np.concatenate([forward(x[s:s + 64], se[s:s + 64], oe[s:s + 64]) for s in range(0, len(x), 64)])

    def probs(lg):
        out = []
        for kk, idx in enumerate(legal):
            z = lg[kk, idx].astype(np.float64)
            z = np.exp(z - z.max())
            out.append(z / z.sum())
        return out
    pa, pb = probs(ref), probs(got)
    diff = float(max(np.abs(a - b).max() for a, b in zip(pa, pb)))
    agree = float(np.mean([a.argmax() == b.argmax() for a, b in zip(pa, pb)]))
    for i in range(20):
        forward(x[i:i + 1], se[i:i + 1], oe[i:i + 1])
    lat = []
    for i in range(500):
        j = i % len(x)
        t = time.perf_counter()
        forward(x[j:j + 1], se[j:j + 1], oe[j:j + 1])
        lat.append(time.perf_counter() - t)
    t = time.perf_counter()
    for s in range(0, len(x), 64):
        forward(x[s:s + 64], se[s:s + 64], oe[s:s + 64])
    thr = len(x) / (time.perf_counter() - t)
    lat.sort()
    print(json.dumps({"runtime": f"numpy {np.__version__}", "python": sys.version.split()[0], "size": size,
                      "threads": threads, "positions": int(len(x)), "load_s": round(load, 2),
                      "max_abs_prob_diff": diff, "top1_agree": round(agree, 4),
                      "latency_ms_median": round(1000 * lat[len(lat) // 2], 2),
                      "latency_ms_p90": round(1000 * lat[int(0.9 * len(lat))], 2),
                      "batch64_pos_per_s": round(thr, 1), "loadavg": [round(v, 2) for v in os.getloadavg()]}))


if __name__ == "__main__":
    if sys.argv[1] == "dump":
        dump(sys.argv[2], sys.argv[3], sys.argv[4])
    else:
        run(sys.argv[2], sys.argv[3], int(sys.argv[4]))
