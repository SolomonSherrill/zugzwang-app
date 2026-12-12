"""WEB-1 B3 (WEB.md Y4): the app's book in use for the website, as 64 KiB chunks with its ZBI1 index.

    python tools/web1/book_data.py <out folder> [--download-dir DIR]

The book is the app's default (`zugzwang/core/books.py` DEFAULT_ID, the elite book), downloaded from its public release URL
(the manifest's), checked against the manifest's size and sha256, then written as <out>/books/<id>/manifest.json, index.zbi
(`remote.build_book_index`) and c/<k> (`remote.split_chunks`). Cloudflare Pages serves no `Range`, so the chunks stand in for
range requests (`remote.chunked_fetch`). `tools/web0/build_web.py` calls `build` into desktop/web/public/data/."""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from zugzwang.core import books  # noqa: E402
from zugzwang.web import remote  # noqa: E402


def fetch_book(download_dir: Path) -> tuple[books.BookSpec, bytes]:
    spec = next(b for b in books.MANIFEST if b.id == books.DEFAULT_ID)
    download_dir.mkdir(parents=True, exist_ok=True)
    local = download_dir / spec.file
    if not local.exists() or local.stat().st_size != spec.bytes:
        with urllib.request.urlopen(spec.url) as r, open(local, "wb") as f:      # noqa: S310 (the manifest's https URL)
            while chunk := r.read(1 << 20):
                f.write(chunk)
    data = local.read_bytes()
    if len(data) != spec.bytes or hashlib.sha256(data).hexdigest() != spec.sha256:
        raise SystemExit(f"{spec.file}: not the manifest's file (size or sha256)")
    return spec, data


def build(out: Path, download_dir: Path) -> dict:
    spec, data = fetch_book(download_dir)
    folder = out / "books" / spec.id
    (folder / remote.CHUNK_DIR).mkdir(parents=True, exist_ok=True)
    for k, part in enumerate(remote.split_chunks(data)):
        (folder / remote.CHUNK_DIR / str(k)).write_bytes(part)
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / spec.file
        p.write_bytes(data)
        (folder / "index.zbi").write_bytes(remote.build_book_index(p))
    man = remote.chunk_manifest(spec.file, data)
    man["index_sha256"] = hashlib.sha256((folder / "index.zbi").read_bytes()).hexdigest()
    (folder / "manifest.json").write_text(json.dumps(man, indent=1))
    return {"id": spec.id, **man}


if __name__ == "__main__":
    a = sys.argv[1:]
    dl = Path(a[a.index("--download-dir") + 1]) if "--download-dir" in a else ROOT / ".work" / "web1-dl"
    print(json.dumps(build(Path(a[0]), dl)))
