# Maia-3's network (maia3/models.py, MAIA3Model.forward) in numpy, for inference only.
# Ported from Maia-3 (https://github.com/CSSLab/maia3, commit 1e13597c42d4858b7cfd7cfdae01e297263364b2), licensed under the
# GNU Affero General Public License version 3 (AGPL-3.0; its text: zugzwang/maia/LICENSE-AGPL-3.0). This file is distributed
# under the same licence, combined with Zugzwang's GPL-3.0-or-later code as GPLv3 and AGPLv3 section 13 allow. Its
# corresponding source is this file, in Zugzwang's public repository (https://github.com/SolomonSherrill/zugzwang-app).
"""Maia-3's forward pass in numpy (MAIA-1B C and D; MAIA.md).

`Net(path)` maps a converted model (`.npz`, written by `tools/maia1/export.py`: a zip whose members are stored, not
compressed) into memory read-only: each array is a view of the file's pages at its member's offset, its header read
with numpy's own `.npy` reader, and an array of Python objects is refused, so nothing is ever unpickled (as
`numpy.load(allow_pickle=False)`). Mapped pages belong to the file, not to the process's heap, so unloading gives them
back at once (MAIA-1B D: read into the heap instead, macOS's allocator kept them after an unload, d_memory.out). The
export aligns each array to 64 bytes in the file; an array that is not aligned is copied (unaligned weights made one
position three times slower, d_memory.out). `Net.forward(x, self_elo, oppo_elo)` takes Maia's input tokens
(B, 64, 12 * history (+ any trailing columns, ignored, as Maia ignores its clock column)) and the two ratings, and returns
the move logits (B, 4352) in Maia's move order (`encode.ALL_MOVES`) and, when asked, the value head's [loss, draw, win]
probabilities for the side to move.

The arithmetic follows maia3/models.py at the pinned commit for the architecture the shipped sizes use: the gated
attention bias (GAB) with a per-square projection, RMSNorm after each sub-layer (post-norm), GELU, no Q/K/V biases, no
absolute or relative position encodings, eight blocks. GELU is the exact (erf) one; numpy has no erf, so it is
Abramowitz and Stegun 7.1.26 (absolute error below 1.5e-7). Arrays are float32 throughout, as PyTorch runs it on CPU.

Threads: numpy's maths library (Accelerate on macOS arm64, OpenBLAS elsewhere) starts its own pool. `limit_threads(n)`
sets the library's thread count through the environment, which only works before numpy is first imported; the sidecar
imports numpy only through this module, so it calls it first (`runtime.py`).
"""
from __future__ import annotations

import os
import sys

FORMAT = 1
#: The config row stored in each file (`__config__`), in this order.
CONFIG_KEYS = ("dim", "heads", "gab_gen", "gab_per_square", "gab_inter", "history", "blocks", "head_hid", "dim_emb",
               "mlp_dim")
_THREAD_VARS = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS", "MKL_NUM_THREADS")


def limit_threads(n: int) -> bool:
    """Ask numpy's maths library for *n* threads. True when it can still take effect (numpy not yet imported)."""
    if "numpy" in sys.modules:
        return False
    for v in _THREAD_VARS:
        os.environ[v] = str(int(n))
    return True


def read_mapped(path) -> tuple[dict, object]:
    """The arrays of a stored `.npz` as read-only views of one memory map of the file, and the map."""
    import mmap
    import struct
    import zipfile

    import numpy as np
    with open(path, "rb") as f, zipfile.ZipFile(f) as z:
        m = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
        out = {}
        for info in z.infolist():
            if info.compress_type != zipfile.ZIP_STORED or not info.filename.endswith(".npy"):
                raise ValueError(f"{path}: {info.filename} is not a stored .npy member")
            name_len, extra_len = struct.unpack("<HH", m[info.header_offset + 26:info.header_offset + 30])
            start = info.header_offset + 30 + name_len + extra_len
            f.seek(start)
            version = np.lib.format.read_magic(f)
            shape, fortran, dtype = (np.lib.format.read_array_header_1_0(f) if version == (1, 0)
                                     else np.lib.format.read_array_header_2_0(f))
            if dtype.hasobject:
                raise ValueError(f"{path}: {info.filename} holds Python objects; refused (no pickle)")
            count = int(np.prod(shape)) if shape else 1
            a = np.frombuffer(m, dtype=dtype, count=count, offset=f.tell())
            if a.ctypes.data % 64:      # a file not aligned by export.py: copied, as misaligned data is slow to multiply
                a = a.copy()
            out[info.filename[:-4]] = a.reshape(shape, order="F" if fortran else "C")
    return out, m


class Net:
    def __init__(self, path) -> None:
        import numpy as np
        self.np = np
        W, self._map = read_mapped(path)
        fmt = int(W.pop("__format__")[0])
        if fmt != FORMAT:
            raise ValueError(f"{path}: model format {fmt}, this build reads {FORMAT}")
        cfg = W.pop("__config__")
        self.cfg = dict(zip(CONFIG_KEYS, (int(v) for v in cfg)))
        self.name = str(W.pop("__name__").reshape(-1)[0])
        if self.cfg["gab_per_square"] <= 0:
            raise ValueError(f"{path}: this build runs the per-square GAB only")
        self.W = W
        f32 = np.float32
        self.f32 = f32
        dim, H = self.cfg["dim"], self.cfg["heads"]
        self.dh = dim // H
        self.scale_att = f32(1 / np.sqrt(self.dh))
        self.scale_head = f32(1 / np.sqrt(self.cfg["head_hid"]))
        self.scale_promo = f32(np.sqrt(self.cfg["head_hid"]))
        self.eps = f32(np.finfo(np.float32).eps)       # torch RMSNorm's default eps (None: the dtype's eps)
        r7, r8 = np.arange(48, 56), np.arange(56, 64)
        self.r8 = r8
        self.pf = np.repeat(r7, 32)                   # from square of each of the 256 promotion moves
        self.pt = np.tile(np.repeat(r8, 4), 8)        # to square
        self.ptf = np.tile(np.repeat(np.arange(8), 4), 8)  # to file
        self.pp = np.tile(np.arange(4), 64)           # piece: q, r, b, n
        self.nbytes = sum(a.nbytes for a in W.values())

    # ── layers ──
    # Each helper below works in place on arrays it made itself (or that its caller made and no longer needs), so a
    # batch keeps few temporaries: the elementwise work is memory-bound, and this is most of its cost.
    def _lin(self, x, p, bias=True):
        y = x @ self.W[p + ".weight"].T
        if bias:
            y += self.W[p + ".bias"]
        return y

    def _ln(self, x, p, eps=1e-5):
        """LayerNorm; overwrites x."""
        np = self.np
        x -= x.mean(-1, keepdims=True)
        var = np.square(x).mean(-1, keepdims=True)
        var += self.f32(eps)
        np.sqrt(var, out=var)
        x /= var
        x *= self.W[p + ".weight"]
        x += self.W[p + ".bias"]
        return x

    def _rms(self, x, p):
        """RMSNorm; overwrites x."""
        np = self.np
        ms = np.square(x).mean(-1, keepdims=True)
        ms += self.eps
        np.sqrt(ms, out=ms)
        x /= ms
        x *= self.W[p + ".weight"]
        return x

    def _gelu(self, x):
        """Exact GELU, x * Phi(x), with erf by Abramowitz and Stegun 7.1.26; overwrites x."""
        np, f32 = self.np, self.f32
        a = x * f32(0.7071067811865476)               # z = x / sqrt(2)
        s = np.sign(a)
        np.abs(a, out=a)
        t = a * f32(0.3275911)
        t += 1
        np.reciprocal(t, out=t)
        y = t * f32(1.061405429)
        y -= f32(1.453152027)
        y *= t
        y += f32(1.421413741)
        y *= t
        y -= f32(0.284496736)
        y *= t
        y += f32(0.254829592)
        y *= t                                        # the polynomial in t
        np.square(a, out=a)
        np.negative(a, out=a)
        np.exp(a, out=a)                              # exp(-z^2)
        y *= a
        np.subtract(1, y, out=y)                      # erf(|z|)
        y *= s
        y += 1
        y *= f32(0.5)
        x *= y
        return x

    def _softmax(self, z):
        """Softmax over the last axis; overwrites z."""
        np = self.np
        z -= z.max(-1, keepdims=True)
        np.exp(z, out=z)
        z /= z.sum(-1, keepdims=True)
        return z

    def _elo(self, e):
        np, f32 = self.np, self.f32
        w = np.clip(np.asarray(e, dtype=f32), 0, 5000)[:, None] / f32(5000)
        return w * self.W["elo_embedding_low.weight"][0] + (1 - w) * self.W["elo_embedding_high.weight"][0]

    def forward(self, x, self_elo, oppo_elo, value: bool = False):
        np, f32, c = self.np, self.f32, self.cfg
        dim, H, psq, gen, emb = c["dim"], c["heads"], c["gab_per_square"], c["gab_gen"], c["dim_emb"]
        x = np.asarray(x, dtype=f32)
        B = x.shape[0]
        x = x[:, :, :12 * c["history"]]
        e = np.concatenate([x, np.broadcast_to(self._elo(self_elo)[:, None, :], (B, 64, emb)),
                            np.broadcast_to(self._elo(oppo_elo)[:, None, :], (B, 64, emb))], -1)
        h = self._lin(e, "token_projection")
        gab = self.W["gab_shared_weight"]
        for i in range(c["blocks"]):
            p = f"transformer.layers.{i}."
            a = p + "self_attn."
            y = self._lin(h, a + "sm1").reshape(B, 64 * psq)
            y = self._ln(self._gelu(self._lin(y, a + "sm2")), a + "ln1")
            y = self._ln(self._gelu(self._lin(y, a + "sm3")), a + "ln2").reshape(B, H, gen)
            bias = (y @ gab.T).reshape(B, H, 64, 64)
            qkv = h @ self.W[a + "mha.in_proj_weight"].T
            q, k, v = (qkv[..., j * dim:(j + 1) * dim].reshape(B, 64, H, self.dh).transpose(0, 2, 1, 3)
                       for j in range(3))
            att = q @ k.transpose(0, 1, 3, 2)
            att *= self.scale_att
            att += bias
            att = self._softmax(att)
            o = (att @ v).transpose(0, 2, 1, 3).reshape(B, 64, dim) @ self.W[a + "mha.out_proj.weight"].T
            o += h
            h = self._rms(o, p + "norm1")
            f = self._lin(self._gelu(self._lin(h, p + "linear1")), p + "linear2")
            f += h
            h = self._rms(f, p + "norm2")
        h = self._ln(h, "transformer.norm")
        sf = self._lin(h, "proj_sq_from", False)
        st = self._lin(h, "proj_sq_to", False)
        sc = sf @ st.transpose(0, 2, 1) * self.scale_head
        promo = self._lin(st[:, self.r8, :], "promo_bias_proj", False) * self.scale_promo
        logits = np.concatenate([sc.reshape(B, 4096), sc[:, self.pf, self.pt] + promo[:, self.ptf, self.pp]], 1)
        if not value:
            return logits
        hv = self._ln(h.mean(1), "last_ln")   # h.mean makes a new array: the norm may overwrite it
        hv = np.maximum(self._lin(hv, "fc_value_hid"), 0)
        return logits, self._softmax(self._lin(hv, "fc_value"))
