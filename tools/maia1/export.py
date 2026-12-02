"""MAIA-1B C: Maia-3's pinned checkpoints converted to numpy (`.npz`), without PyTorch (MAIA.md "MAIA-1B").

    python tools/maia1/export.py <checkpoint.pt> <out.npz> [--size 23m|79m]
    python tools/maia1/export.py --fetch <size> <out_dir>      (download the pinned checkpoint from Hugging Face first)

Reads the checkpoint (a PyTorch zip: `data.pkl` plus one raw file per storage) with a restricted unpickler that admits
exactly the three names a plain float32 state dict uses (`collections.OrderedDict`, `torch.FloatStorage`,
`torch._utils._rebuild_tensor_v2`) and refuses anything else, so no code from the file runs; this is what
`torch.load(weights_only=True)` allows, narrowed to float32. The checkpoint's sha256 must be MAIA-0's (PINNED).

The keys are renamed as Maia-3's loader does ("smolgen" -> "gab"); the eight per-layer copies of the shared GAB weight
(the same tensor under each layer's name) are checked equal to it and dropped; the ponder head (a clock prediction,
unused at inference) is dropped; the value head is kept. Every key the forward pass reads must be present.

The output is a zip written byte for byte the same on every machine (entries sorted, fixed timestamps, stored, no
compression, each member's array data starting on a 64-byte boundary of the file, padded in its local header's extra
field as Android's zipalign does, so a reader can map the file and use the arrays where they lie: the app does, MAIA-1B
D), read with `numpy.load(allow_pickle=False)`: each parameter as float32 plus `__format__`, `__config__`
(zugzwang/maia/net.py CONFIG_KEYS) and `__name__`. Prints one JSON line: the output's bytes and sha256.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import io
import json
import pickle
import struct
import sys
import urllib.request
import zipfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from zugzwang.maia.net import CONFIG_KEYS, FORMAT  # noqa: E402

#: MAIA-0 B (review/scratch/maia0/setup.md): source, revision, bytes, sha256 of each checkpoint.
PINNED = {
    "23m": ("UofTCSSLab/Maia3-23M", "51a0145a8178046f7de23119160b136672deeb2b", "maia3-23m.pt", 91_799_307,
            "bce6cd1af5f0399ac7eed33fabb7a6a2ef6193662c2740f262bf93af7bfb3569"),
    "79m": ("UofTCSSLab/Maia3-79M", "a107d6ceb7b298cb04ae1da4edffe2939858b894", "maia3-79m.pt", 315_651_851,
            "3fc6181d5db789b45a15305732148757ae74efa3e0028e81ba335b462dac45c2"),
}
#: maia3/model_registry.py at the pinned commit (BASE_SIZE_CONFIG + each size), in CONFIG_KEYS order.
CONFIGS = {
    "23m": dict(dim=512, heads=16, gab_gen=128, gab_per_square=32, gab_inter=128, history=8, blocks=8, head_hid=512,
                dim_emb=128, mlp_dim=1024),
    "79m": dict(dim=1024, heads=32, gab_gen=128, gab_per_square=32, gab_inter=128, history=8, blocks=8, head_hid=1024,
                dim_emb=128, mlp_dim=2048),
}
FIXED_TIME = (1980, 1, 1, 0, 0, 0)
ALIGN = 64
PAD_ID = 0xD935          # the extra-field id zipalign uses for its padding


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class _Storage:
    def __init__(self, key: str) -> None:
        self.key = key


def _rebuild(storage, offset, size, stride, *_rest):     # requires_grad, backward hooks, metadata: unused
    return ("tensor", storage, int(offset), tuple(size), tuple(stride))


class _Restricted(pickle.Unpickler):
    ALLOWED = {("collections", "OrderedDict"): collections.OrderedDict,
               ("torch", "FloatStorage"): "float32",
               ("torch._utils", "_rebuild_tensor_v2"): _rebuild}

    def find_class(self, module, name):
        try:
            return self.ALLOWED[(module, name)]
        except KeyError:
            raise pickle.UnpicklingError(f"refused: {module}.{name}") from None

    def persistent_load(self, pid):
        if not (isinstance(pid, tuple) and pid[0] == "storage" and pid[1] == "float32"):
            raise pickle.UnpicklingError(f"refused storage: {pid!r}")
        return _Storage(str(pid[2]))


def read_checkpoint(path: Path) -> dict[str, np.ndarray]:
    z = zipfile.ZipFile(path)
    names = z.namelist()
    pkl = [n for n in names if n.endswith("/data.pkl")]
    if len(pkl) != 1:
        raise ValueError(f"{path}: not a PyTorch zip checkpoint")
    root = pkl[0][: -len("data.pkl")]
    if root + "byteorder" in names and z.read(root + "byteorder").strip() != b"little":
        raise ValueError(f"{path}: not little-endian")
    obj = _Restricted(io.BytesIO(z.read(pkl[0]))).load()
    if isinstance(obj, dict) and "model_state_dict" in obj:
        obj = obj["model_state_dict"]
    raw: dict[str, np.ndarray] = {}
    out = {}
    for k, t in obj.items():
        if not (isinstance(t, tuple) and t and t[0] == "tensor"):
            raise ValueError(f"{path}: {k} is not a tensor")
        _, st, off, size, stride = t
        if st.key not in raw:
            raw[st.key] = np.frombuffer(z.read(f"{root}data/{st.key}"), dtype="<f4")
        buf = raw[st.key]
        a = np.lib.stride_tricks.as_strided(buf[off:], shape=size, strides=tuple(4 * s for s in stride))
        out[k] = np.ascontiguousarray(a, dtype=np.float32)
    return out


def needed_keys(cfg: dict) -> set[str]:
    keys = {"elo_embedding_low.weight", "elo_embedding_high.weight", "token_projection.weight", "token_projection.bias",
            "gab_shared_weight", "transformer.norm.weight", "transformer.norm.bias", "proj_sq_from.weight",
            "proj_sq_to.weight", "promo_bias_proj.weight", "last_ln.weight", "last_ln.bias", "fc_value_hid.weight",
            "fc_value_hid.bias", "fc_value.weight", "fc_value.bias"}
    for i in range(cfg["blocks"]):
        p = f"transformer.layers.{i}."
        keys |= {p + s for s in ("self_attn.mha.in_proj_weight", "self_attn.mha.out_proj.weight", "linear1.weight",
                                 "linear1.bias", "linear2.weight", "linear2.bias", "norm1.weight", "norm2.weight")}
        keys |= {p + "self_attn." + s + t for s in ("sm1", "sm2", "sm3", "ln1", "ln2") for t in (".weight", ".bias")}
    return keys


def convert(ckpt: Path, out: Path, size: str, cfg: dict | None = None) -> dict:
    """Convert *ckpt* to *out*. A pinned size (PINNED) must match its sha256; *cfg* (the tests' tiny model) skips that."""
    got = sha256(ckpt)
    source = None
    if cfg is None:
        repo, rev, fname, _nbytes, digest = PINNED[size]
        if got != digest:
            raise SystemExit(f"{ckpt}: sha256 {got} is not MAIA-0's pinned {digest} ({repo}@{rev})")
        cfg = CONFIGS[size]
        source = f"https://huggingface.co/{repo}/blob/{rev}/{fname}"
    sd = {k.replace("smolgen", "gab"): v for k, v in read_checkpoint(ckpt).items()}
    shared = sd["gab_shared_weight"]
    for i in range(cfg["blocks"]):
        k = f"transformer.layers.{i}.self_attn.gab_weight"
        if k in sd:
            if not np.array_equal(sd[k], shared):
                raise SystemExit(f"{k} differs from gab_shared_weight")
            del sd[k]
    dropped = sorted(k for k in sd if k.startswith("fc_ponder"))
    for k in dropped:
        del sd[k]
    need = needed_keys(cfg)
    missing, extra = sorted(need - sd.keys()), sorted(sd.keys() - need)
    if missing or extra:
        raise SystemExit(f"keys: missing {missing[:5]}, unexpected {extra[:5]}")
    if sd["token_projection.weight"].shape != (cfg["dim"], 12 * cfg["history"] + 2 * cfg["dim_emb"]):
        raise SystemExit("token_projection's shape does not match the config")
    arrays = dict(sd)
    arrays["__format__"] = np.array([FORMAT], dtype="<i4")
    arrays["__config__"] = np.array([cfg[k] for k in CONFIG_KEYS], dtype="<i8")
    arrays["__name__"] = np.array(f"maia3-{size}")
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".tmp")
    with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as zf:
        for k in sorted(arrays):
            info = zipfile.ZipInfo(k + ".npy", date_time=FIXED_TIME)
            info.external_attr = 0o644 << 16
            info.create_system = 3
            buf = io.BytesIO()
            np.lib.format.write_array(buf, np.ascontiguousarray(arrays[k]), allow_pickle=False)
            # the .npy header pads its data to 64 bytes from the member's start: align the member's start too
            start = zf.fp.tell() + 30 + len(info.filename.encode())
            pad = (-(start + 4)) % ALIGN
            info.extra = struct.pack("<HH", PAD_ID, pad) + bytes(pad)
            zf.writestr(info, buf.getvalue())
    tmp.replace(out)
    return {"size": size, "source": source, "checkpoint_sha256": got,
            "out": out.name, "bytes": out.stat().st_size, "sha256": sha256(out),
            "params": int(sum(a.size for a in sd.values())), "dropped": dropped}


def fetch(size: str, out_dir: Path) -> Path:
    repo, rev, fname, nbytes, digest = PINNED[size]
    dest = out_dir / fname
    out_dir.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size == nbytes and sha256(dest) == digest:
        return dest
    url = f"https://huggingface.co/{repo}/resolve/{rev}/{fname}"
    with urllib.request.urlopen(url, timeout=120) as r, open(dest, "wb") as f:
        while chunk := r.read(1 << 20):
            f.write(chunk)
    if sha256(dest) != digest:
        raise SystemExit(f"{url}: sha256 is not the pinned one")
    return dest


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch", metavar="SIZE", choices=sorted(PINNED))
    ap.add_argument("args", nargs="+")
    ap.add_argument("--size", choices=sorted(PINNED))
    a = ap.parse_args()
    if a.fetch:
        out_dir = Path(a.args[0])
        ckpt = fetch(a.fetch, out_dir)
        res = convert(ckpt, out_dir / f"maia3-{a.fetch}.npz", a.fetch)
    else:
        ckpt, out = Path(a.args[0]), Path(a.args[1])
        size = a.size or next(s for s, p in PINNED.items() if p[2] == ckpt.name)
        res = convert(ckpt, out, size)
    print(json.dumps(res))


if __name__ == "__main__":
    main()
