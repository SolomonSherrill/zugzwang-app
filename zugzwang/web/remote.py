"""WEB-0 B5 (WEB.md W7): data read on demand over range requests, for the website's core worker.

The worker has no files of its own to read the explorer or the opening book from, and downloading them whole (the elite
explorer is 22.9 MB) would be most of a first visit. So they are read where they are served, a few kilobytes at a time:

- `RangeFile` is a read-only, seekable binary file over a *fetch(start, end) -> bytes* function (end exclusive), with a block
  cache (64 KiB blocks by default, the last 64 kept). In the worker the fetch is a synchronous `XMLHttpRequest` with a
  `Range` header (synchronous requests are allowed in a worker; the core worker passes it in as `zugzwangRange`).
- ZEX1 (the explorer, `core/explorer.py`) needs nothing more: `ExplorerFile(path, fileobj=RangeFile(...))` reads its header
  and block index once, then one block per lookup. `RemoteLibrary` opens the manifest's files that way under one base URL.
- A Polyglot book is sorted 16-byte entries with no index of its own. `build_book_index` writes one, once, into a small file
  beside it (ZBI1: the first key of each 64 KiB block); `RemoteBookReader` reads that file whole, then one block (rarely two)
  per lookup, and is a `chess.polyglot.MemoryMappedReader` to everything that uses one.

Every `RangeFile` counts its requests and bytes (`stats`), for C6.
"""
from __future__ import annotations

import bisect
import struct
import time
from collections import OrderedDict
from pathlib import Path
from typing import Callable

import chess.polyglot

Fetch = Callable[[int, int], bytes]

BLOCK = 64 * 1024
INDEX_MAGIC = b"ZBI1"
_INDEX_HEAD = struct.Struct("<4sIQ")        # magic, block size in bytes, number of entries
_ENTRY = chess.polyglot.ENTRY_STRUCT        # >QHHI: key, move, weight, learn (16 bytes)


class RangeFile:
    """A read-only binary file over range requests, read in cached blocks."""

    def __init__(self, fetch: Fetch, size: int, *, block: int = BLOCK, cache_blocks: int = 64, name: str = "") -> None:
        self._fetch = fetch
        self.size = int(size)
        self.block = int(block)
        self.name = name
        self._pos = 0
        self._cache: OrderedDict[int, bytes] = OrderedDict()
        self._cache_n = cache_blocks
        self.stats = {"requests": 0, "bytes": 0, "ms": 0.0}

    # the file protocol ExplorerFile uses
    def seek(self, pos: int, whence: int = 0) -> int:
        self._pos = pos if whence == 0 else (self._pos + pos if whence == 1 else self.size + pos)
        return self._pos

    def tell(self) -> int:
        return self._pos

    def read(self, n: int = -1) -> bytes:
        end = self.size if n is None or n < 0 else min(self.size, self._pos + n)
        out = self.pread(self._pos, end)
        self._pos = end
        return out

    def close(self) -> None:
        self._cache.clear()

    def pread(self, start: int, end: int) -> bytes:
        """Bytes [start, end): the blocks they span, each fetched once (contiguous missing blocks in one request)."""
        if end <= start:
            return b""
        first, last = start // self.block, (end - 1) // self.block
        i = first
        while i <= last:
            if i in self._cache:
                self._cache.move_to_end(i)
                i += 1
                continue
            j = i
            while j + 1 <= last and (j + 1) not in self._cache:
                j += 1
            lo, hi = i * self.block, min(self.size, (j + 1) * self.block)
            t0 = time.perf_counter()
            data = self._fetch(lo, hi)
            self.stats["ms"] += (time.perf_counter() - t0) * 1000
            self.stats["requests"] += 1
            self.stats["bytes"] += len(data)
            if len(data) != hi - lo:
                raise OSError(f"{self.name or 'range'}: asked for {hi - lo} bytes at {lo}, got {len(data)}")
            for k in range(i, j + 1):
                self._cache[k] = data[(k - i) * self.block:(k - i + 1) * self.block]
                if len(self._cache) > self._cache_n:
                    self._cache.popitem(last=False)
            i = j + 1
        parts = []
        for k in range(first, last + 1):
            blk = self._cache.get(k)
            if blk is None:                 # pushed out by a read bigger than the cache: fetch it again, uncached
                blk = self._fetch(k * self.block, min(self.size, (k + 1) * self.block))
                self.stats["requests"] += 1
                self.stats["bytes"] += len(blk)
            parts.append(blk)
        data = b"".join(parts)
        off = start - first * self.block
        return data[off:off + (end - start)]


# ── WEB-1 B3 (WEB.md Y4): a file served as 64 KiB chunks ─────────────────────────────────────────────────────────────────

#: Cloudflare Pages answers a `Range` request with the whole file (200), so a large data file is served as chunk files of one
#: `RangeFile` block each (`<folder>/c/<k>`), with a manifest (`<folder>/manifest.json`: the file's name, size, sha256 and
#: chunk size). `RangeFile` asks only block-aligned ranges, so a lookup is one small request per block it needs, as with
#: range requests, wherever the files are served (Pages now, R2 later: the folder's URL is the only difference).
CHUNK_DIR = "c"


def split_chunks(data: bytes, chunk: int = BLOCK) -> list[bytes]:
    return [data[i:i + chunk] for i in range(0, len(data), chunk)]


def chunk_manifest(name: str, data: bytes, chunk: int = BLOCK) -> dict:
    import hashlib
    return {"file": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), "chunk": chunk,
            "count": (len(data) + chunk - 1) // chunk,
            "chunks": [hashlib.sha256(c).hexdigest() for c in split_chunks(data, chunk)]}


def chunked_fetch(get_chunk: Callable[[int], bytes], size: int, chunk: int = BLOCK) -> Fetch:
    """A `Fetch` over chunk files: bytes [start, end) joined from the chunks they span (*get_chunk(k)* is chunk k's bytes)."""
    def fetch(start: int, end: int) -> bytes:
        end = min(end, size)
        first, last = start // chunk, (end - 1) // chunk
        data = b"".join(get_chunk(k) for k in range(first, last + 1))
        off = start - first * chunk
        return data[off:off + (end - start)]
    return fetch


# ── the explorer (ZEX1) ──────────────────────────────────────────────────────────

class RemoteLibrary:
    """`core.explorer.Library` for the website: the manifest's files read under *base_url* through *open_range*
    (url -> RangeFile). A file counts as installed when its server answers (its size is known)."""

    def __init__(self, base_url: str, open_range: Callable[[str], RangeFile | None]) -> None:
        self.base_url = base_url.rstrip("/") + "/"
        self._open_range = open_range
        self._open: dict = {}

    def get(self, s):
        from zugzwang.core import explorer
        f = self._open.get(s.id)
        if f is not None:
            return f
        rf = self._open_range(self.base_url + s.file)
        if rf is None:
            return None
        f = explorer.ExplorerFile(Path(s.file), fileobj=rf)
        self._open[s.id] = f
        return f

    def stats(self) -> dict:
        out = {"requests": 0, "bytes": 0, "ms": 0.0}
        for f in self._open.values():
            for k in out:
                out[k] += f._f.stats[k]
        return out

    def close(self) -> None:
        self._open.clear()


# ── the opening book (Polyglot) ──────────────────────────────────────────────────

def build_book_index(book: Path, block: int = BLOCK) -> bytes:
    """ZBI1 for a Polyglot book: the header, then the first key of each *block*-byte block (big-endian u64, as the book's
    own keys). Built once, served beside the book."""
    if block % _ENTRY.size:
        raise ValueError("the block size must be a whole number of entries")
    size = book.stat().st_size
    if size % _ENTRY.size:
        raise ValueError(f"{book.name}: not a Polyglot book (size {size})")
    keys = []
    with open(book, "rb") as f:
        for off in range(0, size, block):
            f.seek(off)
            keys.append(f.read(8))
    return _INDEX_HEAD.pack(INDEX_MAGIC, block, size // _ENTRY.size) + b"".join(keys)


class RemoteBookReader(chess.polyglot.MemoryMappedReader):
    """A Polyglot book over a RangeFile and its ZBI1 index: bisect the index, then one block."""

    def __init__(self, data: RangeFile, index: bytes) -> None:      # no mmap: MemoryMappedReader.__init__ not called
        magic, block, n = _INDEX_HEAD.unpack_from(index)
        if magic != INDEX_MAGIC:
            raise ValueError("not a ZBI1 book index")
        if n * _ENTRY.size != data.size:
            raise ValueError(f"book index for {n} entries, book of {data.size} bytes")
        self._data = data
        self._n = n
        self._per = block // _ENTRY.size
        raw = index[_INDEX_HEAD.size:]
        self._first = [int.from_bytes(raw[i:i + 8], "big") for i in range(0, len(raw), 8)]
        data.block = block                  # one fetch per index block
        self.mmap = None

    def __len__(self) -> int:
        return self._n

    def __getitem__(self, index: int):
        if index < 0:
            index += self._n
        if not 0 <= index < self._n:
            raise IndexError()
        off = index * _ENTRY.size
        key, raw_move, weight, learn = _ENTRY.unpack(self._data.pread(off, off + _ENTRY.size))
        to_square = raw_move & 0x3f
        from_square = (raw_move >> 6) & 0x3f
        promotion_part = (raw_move >> 12) & 0x7
        promotion = promotion_part + 1 if promotion_part else None
        if from_square == to_square:
            promotion, drop = None, promotion
        else:
            drop = None
        return chess.polyglot.Entry(key, raw_move, weight, learn, chess.Move(from_square, to_square, promotion, drop))

    def _key(self, i: int) -> int:
        off = i * _ENTRY.size
        return int.from_bytes(self._data.pread(off, off + 8), "big")

    def bisect_key_left(self, key: int) -> int:
        # the last block whose first key is below *key* holds the leftmost match (or the match starts the next block)
        b = max(0, bisect.bisect_left(self._first, key) - 1)
        lo, hi = b * self._per, min(self._n, (b + 1) * self._per)
        while lo < hi:
            mid = (lo + hi) // 2
            if self._key(mid) < key:
                lo = mid + 1
            else:
                hi = mid
        return lo

    def close(self) -> None:
        self._data.close()
