"""The Maia models Zugzwang can download (MAIA-1B D; MAIA.md): the manifest, a verified download that resumes, removal.

Neither model ships in the installer. Both are assets of the public repository's `maia-v1` release (never marked
latest, so the update feed is untouched), converted from Maia-3's pinned checkpoints by tools/maia1/export.py. The 23M
model is the default (owner, 2026-12-01); 79M is an optional download.

A download follows the opening books' pattern (core/books.py): the bytes stream to `<file>.part` in `<data dir>/maia/`,
hashed as they come, and the file is moved into place (`os.replace`) only when its size and sha256 equal the manifest's.
Unlike the books, a download that stops part way (a dropped connection, a cancel, the app quitting) keeps its part, and the
next download resumes it with an HTTP range request, hashing the bytes it already has first; a server that answers the
range with the whole file restarts it cleanly from the first byte. A finished part whose sha256 is wrong is deleted.
"""
from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import zugzwang.config as C

RELEASE_BASE = "https://github.com/SolomonSherrill/zugzwang-app/releases/download/maia-v1/"
CHUNK = 1 << 20


@dataclass(frozen=True)
class ModelSpec:
    id: str
    label: str
    file: str
    bytes: int
    sha256: str
    #: the model's licence as its card states it (Settings → About lists it)
    licence: str
    default: bool = False

    @property
    def url(self) -> str:
        return RELEASE_BASE + self.file


#: maia-v1 (uploaded 2026-12-01; sizes and digests of the files uploaded, review/scratch/maia1/c_models.md)
MANIFEST: tuple[ModelSpec, ...] = (
    ModelSpec("23m", "Maia-3 23M", "maia3-23m.npz", 90_756_674,
              "5b842608621de2db48062242305a318054ea7617bf0367d91bfcc9e3fac0b104",
              "The card: \"CC BY 4.0 (paper); see repo for code/weights license\"; the repository's licence is AGPL-3.0",
              default=True),
    ModelSpec("79m", "Maia-3 79M", "maia3-79m.npz", 311_459_394,
              "370a132988b3d57c822b899baa56512c01b3b65220f3c0f90ae931c7b5d5d484",
              "The card: \"AGPLv3\""),
)
DEFAULT_ID = next(m.id for m in MANIFEST if m.default)


class MaiaError(RuntimeError):
    pass


class DownloadFailed(MaiaError):
    pass


class Cancelled(MaiaError):
    pass


def spec(model_id: str) -> ModelSpec:
    for m in MANIFEST:
        if m.id == model_id:
            return m
    raise MaiaError(f"unknown Maia model: {model_id!r}")


def models_dir() -> Path:
    return C.USER_DIR / "maia"


def model_path(m: ModelSpec) -> Path:
    return models_dir() / m.file


def part_path(m: ModelSpec) -> Path:
    p = model_path(m)
    return p.with_name(p.name + ".part")


def installed(m: ModelSpec) -> bool:
    p = model_path(m)
    return p.is_file() and p.stat().st_size == m.bytes


def _default_open(url: str, timeout: float, start: int = 0):
    """As the books' download (core/books.py), with a range request when a part is resumed. No other header, nothing
    about the user or Maia's use is sent."""
    import urllib.request

    from zugzwang.core.platform_sync import _tls_context
    req = urllib.request.Request(url, headers={"User-Agent": "zugzwang-app"})
    if start:
        req.add_header("Range", f"bytes={start}-")
    ctx = _tls_context()
    return urllib.request.urlopen(req, timeout=timeout, **({"context": ctx} if ctx else {}))


def _status(resp) -> int:
    return int(getattr(resp, "status", None) or getattr(resp, "code", None) or 200)


def download(m: ModelSpec, *, progress: Callable[[int, int], None] | None = None,
             cancelled: Callable[[], bool] | None = None,
             opener: Callable[..., object] | None = None) -> Path:
    """Fetch *m* into the models folder, resuming a part left by an earlier try, and verify it; return its path."""
    dest = model_path(m)
    if installed(m):
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = part_path(m)
    h = hashlib.sha256()
    have = part.stat().st_size if part.is_file() else 0
    if have > m.bytes:
        part.unlink()
        have = 0
    if have:
        with open(part, "rb") as f:
            for chunk in iter(lambda: f.read(CHUNK), b""):
                h.update(chunk)
    got = have
    try:
        if got < m.bytes:
            with (opener or _default_open)(m.url, 60, got) as resp:
                if got and _status(resp) != 206:       # the server sent the whole file: start again
                    h = hashlib.sha256()
                    got = 0
                with open(part, "ab" if got else "wb") as out:
                    if progress is not None:
                        progress(got, m.bytes)
                    while True:
                        if cancelled is not None and cancelled():
                            raise Cancelled("download cancelled")
                        chunk = resp.read(CHUNK)
                        if not chunk:
                            break
                        got += len(chunk)
                        if got > m.bytes:
                            raise DownloadFailed(f"{m.file}: more than the expected {m.bytes} bytes")
                        h.update(chunk)
                        out.write(chunk)
                        if progress is not None:
                            progress(got, m.bytes)
        if got != m.bytes:
            raise DownloadFailed(f"{m.file}: incomplete, {got} of {m.bytes} bytes")
        if h.hexdigest() != m.sha256:
            part.unlink(missing_ok=True)
            raise DownloadFailed(f"{m.file}: sha256 {h.hexdigest()} is not the manifest's")
        os.replace(part, dest)
    except MaiaError:
        raise
    except Exception as exc:          # network, disk: the part stays for the next try
        raise DownloadFailed(f"{m.file}: {exc}") from exc
    finally:
        if part.is_file() and part.stat().st_size > m.bytes:
            part.unlink()
    return dest


def remove(m: ModelSpec) -> None:
    """Delete a downloaded model and any part of one."""
    model_path(m).unlink(missing_ok=True)
    part_path(m).unlink(missing_ok=True)


def verify(m: ModelSpec) -> None:
    """The installed file's sha256 against the manifest's (before it is first loaded in a process)."""
    h = hashlib.sha256()
    with open(model_path(m), "rb") as f:
        for chunk in iter(lambda: f.read(CHUNK), b""):
            h.update(chunk)
    if h.hexdigest() != m.sha256:
        raise MaiaError(f"{m.file}: sha256 {h.hexdigest()} is not the manifest's; remove it and download it again")


def playing_id() -> str | None:
    """COACH-3 C: the model that plays when more than one is installed: the larger one, which the user downloaded on
    purpose (Settings → Humanlike model); None when none is installed."""
    have = [m for m in MANIFEST if installed(m)]
    return max(have, key=lambda m: m.bytes).id if have else None
