"""MAIA-1B C: the conversion (tools/maia1/export.py) and Maia-3's forward pass in numpy (zugzwang/maia/net.py), against
PyTorch's outputs for a tiny Maia-3 stored in tests/maia1/fixtures (tools/maia1/make_fixture.py; no PyTorch here)."""
from __future__ import annotations

import io
import pickle
import zipfile
from pathlib import Path

import numpy as np
import pytest

from tools.maia1 import export
from zugzwang.maia.net import Net

FIX = Path(__file__).parent / "fixtures"
#: make_fixture.TINY in net.py's CONFIG_KEYS order
TINY = dict(dim=32, heads=4, gab_gen=8, gab_per_square=4, gab_inter=16, history=8, blocks=2, head_hid=32, dim_emb=8,
            mlp_dim=64)


def ref():
    z = np.load(FIX / "tiny_ref.npz", allow_pickle=False)
    n = len(z["se"])
    x = np.zeros((n, 64, 97), dtype=np.float32)       # Maia's 97th column (the clock label) is zero and ignored
    x[:, :, :96] = np.unpackbits(z["x_bits"], axis=-1)[:, :, :96]
    legal = np.split(z["legal"], np.cumsum(z["lens"])[:-1])
    ll = np.split(z["legal_logits"], np.cumsum(z["lens"])[:-1])
    return z, x, legal, ll


@pytest.fixture(scope="module")
def tiny(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("maia") / "tiny.npz"
    export.convert(FIX / "tiny.pt", out, "tiny", cfg=TINY)
    return out


def softmax(v):
    e = np.exp(v.astype(np.float64) - v.max())
    return e / e.sum()


def test_forward_matches_pytorch(tiny):
    z, x, legal, ll = ref()
    net = Net(tiny)
    logits, value = net.forward(x, z["se"], z["oe"], value=True)
    assert logits.shape == (len(x), 4352) and logits.dtype == np.float32
    worst_p = max(np.abs(softmax(logits[k, idx]) - softmax(ll[k])).max() for k, idx in enumerate(legal))
    worst_l = max(np.abs(logits[k, idx] - ll[k]).max() for k, idx in enumerate(legal))
    assert worst_p < 1e-5 and worst_l < 1e-4, (worst_p, worst_l)
    assert all(logits[k, idx].argmax() == ll[k].argmax() for k, idx in enumerate(legal))
    assert np.abs(value - z["value"]).max() < 1e-5
    # one position alone gives what it gives in a batch
    one = net.forward(x[3:4], z["se"][3:4], z["oe"][3:4])
    assert np.abs(one[0] - logits[3]).max() < 1e-5


def test_promotions_are_scored(tiny):
    """The fixture holds positions with a promotion among the legal moves: their logits (indices past 4096) match."""
    z, x, legal, ll = ref()
    promo = [k for k, idx in enumerate(legal) if (idx >= 4096).any()]
    assert promo
    logits = Net(tiny).forward(x, z["se"], z["oe"])
    for k in promo:
        assert np.abs(logits[k, legal[k]] - ll[k]).max() < 1e-4


def test_conversion_is_byte_for_byte_reproducible(tiny, tmp_path):
    again = tmp_path / "again.npz"
    export.convert(FIX / "tiny.pt", again, "tiny", cfg=TINY)
    assert again.read_bytes() == tiny.read_bytes()


def test_shared_gab_kept_once_and_ponder_dropped(tiny):
    with np.load(tiny, allow_pickle=False) as z:
        names = set(z.files)
        assert int(z["__format__"][0]) == 1 and str(z["__name__"].reshape(-1)[0]) == "maia3-tiny"
    assert "gab_shared_weight.npy" not in names and "gab_shared_weight" in names
    assert not any(n.endswith("self_attn.gab_weight") or n.startswith("fc_ponder") for n in names)
    assert names - {"__format__", "__config__", "__name__"} == export.needed_keys(TINY)
    assert Net(tiny).name == "maia3-tiny"


def test_checkpoint_with_any_other_global_is_refused(tmp_path):
    """The restricted unpickler admits three names; a checkpoint naming anything else (here os.system) is refused."""
    class Evil:
        def __reduce__(self):
            import os
            return (os.system, ("true",))
    p = tmp_path / "evil.pt"
    with zipfile.ZipFile(p, "w") as zf:
        zf.writestr("evil/data.pkl", pickle.dumps({"w": Evil()}, protocol=2))
    with pytest.raises(pickle.UnpicklingError, match="refused"):
        export.read_checkpoint(p)


def test_pinned_checkpoint_with_another_sha256_is_refused(tmp_path):
    with pytest.raises(SystemExit, match="not MAIA-0's pinned"):
        export.convert(FIX / "tiny.pt", tmp_path / "x.npz", "23m")


def test_model_file_with_an_object_array_is_refused(tiny, tmp_path):
    """Net reads with allow_pickle=False: a file carrying a pickled object fails to load instead of unpickling."""
    bad = tmp_path / "bad.npz"
    with zipfile.ZipFile(tiny) as src, zipfile.ZipFile(bad, "w") as dst:
        for n in src.namelist():
            dst.writestr(n, src.read(n))
        buf = io.BytesIO()
        np.lib.format.write_array(buf, np.array([{"a": 1}], dtype=object), allow_pickle=True)
        dst.writestr("extra.npy", buf.getvalue())
    with pytest.raises(ValueError):
        Net(bad)


def test_mapped_arrays_are_aligned_and_an_unaligned_file_still_loads(tiny, tmp_path):
    """export.py aligns each array's data to 64 bytes in the file (the app maps it); a file written without the padding
    (zipfile's own writer) still loads, its arrays copied, and gives the same outputs."""
    from zugzwang.maia.net import read_mapped
    W, _m = read_mapped(tiny)
    assert all(a.ctypes.data % 64 == 0 for a in W.values()) and not any(a.flags.writeable for a in W.values())
    plain = tmp_path / "plain.npz"
    with np.load(tiny, allow_pickle=False) as z:
        np.savez(plain, **{k: z[k] for k in z.files})
    z, x, legal, ll = ref()
    a = Net(tiny).forward(x[:8], z["se"][:8], z["oe"][:8])
    b = Net(plain).forward(x[:8], z["se"][:8], z["oe"][:8])
    assert np.array_equal(a, b)


def test_release_memory_runs_on_this_platform():
    from zugzwang.maia.runtime import release_memory
    release_memory()
