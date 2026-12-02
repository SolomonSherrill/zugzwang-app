"""MAIA-1B D: the Maia models' download (zugzwang/maia/models.py): the books' pattern, verified, resumable."""
from __future__ import annotations

import hashlib
import io

import pytest

from zugzwang.maia import models

DATA = bytes(range(256)) * 4096              # 1 MiB
SPEC = models.ModelSpec("t", "Test model", "test.npz", len(DATA), hashlib.sha256(DATA).hexdigest(), "test")


class Resp(io.BytesIO):
    def __init__(self, data: bytes, status: int = 200, fail_after: int | None = None):
        super().__init__(data)
        self.status = status
        self.fail_after = fail_after

    def read(self, n=-1):
        if self.fail_after is not None and self.tell() >= self.fail_after:
            raise ConnectionResetError("connection dropped")
        if self.fail_after is not None:
            n = min(n, self.fail_after - self.tell())
        return super().read(n)


def opener(**kw):
    calls = []

    def open_(url, timeout, start=0):
        calls.append(start)
        honour = kw.get("range", True)
        data = DATA[start:] if (start and honour) else DATA
        status = 206 if (start and honour) else 200
        return Resp(kw.get("data", data), status, kw.get("fail_after"))
    open_.calls = calls
    return open_


def test_download_verifies_and_moves_into_place():
    seen = []
    p = models.download(SPEC, opener=opener(), progress=lambda g, t: seen.append(g))
    assert p.read_bytes() == DATA and models.installed(SPEC) and not models.part_path(SPEC).exists()
    assert seen[-1] == len(DATA)
    # installed: nothing fetched again
    o = opener()
    models.download(SPEC, opener=o)
    assert o.calls == []


def test_wrong_sha256_is_rejected_and_nothing_installed():
    bad = bytearray(DATA)
    bad[1000] ^= 1
    with pytest.raises(models.DownloadFailed, match="sha256"):
        models.download(SPEC, opener=opener(data=bytes(bad)))
    assert not models.model_path(SPEC).exists() and not models.part_path(SPEC).exists()


def test_too_many_bytes_is_rejected():
    with pytest.raises(models.DownloadFailed, match="more than"):
        models.download(SPEC, opener=opener(data=DATA + b"x"))
    assert not models.model_path(SPEC).exists()


def test_broken_download_keeps_its_part_and_resumes_with_a_range_request():
    with pytest.raises(models.DownloadFailed, match="dropped"):
        models.download(SPEC, opener=opener(fail_after=300_000))
    part = models.part_path(SPEC)
    assert part.stat().st_size == 300_000 and not models.model_path(SPEC).exists()
    o = opener()
    models.download(SPEC, opener=o)
    assert o.calls == [300_000]
    assert models.model_path(SPEC).read_bytes() == DATA and not part.exists()


def test_server_ignoring_the_range_restarts_cleanly():
    with pytest.raises(models.DownloadFailed):
        models.download(SPEC, opener=opener(fail_after=500_000))
    o = opener(range=False)
    models.download(SPEC, opener=o)
    assert o.calls == [500_000]                       # asked to resume, got the whole file, started again
    assert models.model_path(SPEC).read_bytes() == DATA


def test_corrupt_part_is_caught_at_the_end_and_deleted():
    part = models.part_path(SPEC)
    part.parent.mkdir(parents=True, exist_ok=True)
    part.write_bytes(b"\0" * 200_000)                 # a part that is not the file's start
    with pytest.raises(models.DownloadFailed, match="sha256"):
        models.download(SPEC, opener=opener())
    assert not part.exists() and not models.model_path(SPEC).exists()
    models.download(SPEC, opener=opener())            # then a clean start
    assert models.installed(SPEC)


def test_cancel_keeps_the_part():
    n = {"c": 0}

    def cancelled():
        n["c"] += 1
        return n["c"] > 1
    with pytest.raises(models.Cancelled):
        models.download(SPEC, opener=opener(), cancelled=cancelled)
    assert models.part_path(SPEC).stat().st_size == models.CHUNK
    assert not models.model_path(SPEC).exists()


def test_remove_and_verify(tmp_path):
    models.download(SPEC, opener=opener())
    models.verify(SPEC)
    p = models.model_path(SPEC)
    p.write_bytes(DATA[:-1] + b"\0")
    with pytest.raises(models.MaiaError, match="sha256"):
        models.verify(SPEC)
    models.remove(SPEC)
    assert not p.exists()


def test_manifest():
    assert [m.id for m in models.MANIFEST] == ["23m", "79m"] and models.DEFAULT_ID == "23m"
    assert all(m.url.startswith("https://github.com/SolomonSherrill/zugzwang-app/releases/download/maia-v1/")
               for m in models.MANIFEST)
    assert str(models.models_dir()).endswith("maia")
