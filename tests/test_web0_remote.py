"""WEB-0 B5 (WEB.md W7): the range readers give what the file readers give, in few requests."""
from __future__ import annotations

import random
from pathlib import Path

import chess
import chess.polyglot
import pytest

from zugzwang.core import explorer as E
from zugzwang.web import remote


def _fetcher(path: Path):
    data = path.read_bytes()
    calls = []

    def fetch(start: int, end: int) -> bytes:
        calls.append((start, end))
        return data[start:end]
    return fetch, len(data), calls


def test_range_file_reads_like_a_file(tmp_path):
    p = tmp_path / "f.bin"
    blob = bytes(random.Random(1).getrandbits(8) for _ in range(300_000))
    p.write_bytes(blob)
    fetch, size, calls = _fetcher(p)
    rf = remote.RangeFile(fetch, size, block=4096, cache_blocks=8)
    rng = random.Random(2)
    for _ in range(200):
        a = rng.randrange(size)
        b = min(size, a + rng.randrange(1, 20_000))
        rf.seek(a)
        assert rf.read(b - a) == blob[a:b]
        assert rf.tell() == b
    rf.seek(-10, 2)
    assert rf.read() == blob[-10:]
    assert rf.stats["requests"] == len(calls) > 0


def test_range_file_one_request_per_new_run_of_blocks(tmp_path):
    p = tmp_path / "f.bin"
    p.write_bytes(bytes(range(256)) * 1024)          # 256 KiB
    fetch, size, calls = _fetcher(p)
    rf = remote.RangeFile(fetch, size, block=64 * 1024)
    rf.pread(10, 200_000)                            # blocks 0-3: one request
    assert calls == [(0, 4 * 64 * 1024)]
    rf.pread(70_000, 70_016)                         # cached
    assert len(calls) == 1


def _records(n_keys: int, seed: int):
    rng = random.Random(seed)
    keys = sorted({rng.getrandbits(63) | 1 for _ in range(n_keys)})       # not range(2**63): too large for 32-bit wasm
    recs = []
    for k in keys:
        for m in sorted(rng.sample(range(1, 4000), rng.randint(1, 4))):
            recs.append((k, m, rng.randint(1, 900), rng.randint(0, 300), rng.randint(0, 200)))
    return keys, recs


def test_explorer_over_range_requests_matches_the_file(tmp_path):
    p = tmp_path / "x.zex"
    keys, recs = _records(5000, 3)
    E.write_records(p, recs, {"kind": "elite"}, block_records=256)
    local = E.ExplorerFile(p)
    fetch, size, calls = _fetcher(p)
    web = E.ExplorerFile(p, fileobj=remote.RangeFile(fetch, size, block=16 * 1024))
    opened = len(calls)
    assert web.n_records == local.n_records == len(recs)
    rng = random.Random(4)
    probe = rng.sample(keys, 50) + [rng.getrandbits(63) for _ in range(20)]
    for k in probe:
        assert web.moves(k) == local.moves(k)
    assert opened <= 2                               # the header and index
    assert len(calls) - opened <= len(probe)         # at most one block per lookup


def _book(path: Path, n_keys: int, seed: int) -> list[int]:
    rng = random.Random(seed)
    keys = sorted(rng.getrandbits(64) | 1 for _ in range(n_keys))
    keys = sorted(set(keys))
    raw = []
    for k in keys:
        for _ in range(rng.randint(1, 5)):
            raw.append((k, rng.randrange(1, 2 ** 12), rng.randint(1, 60000), 0))
    raw.sort()
    path.write_bytes(b"".join(chess.polyglot.ENTRY_STRUCT.pack(*r) for r in raw))
    return keys


@pytest.mark.parametrize("block", [4096, 64 * 1024])
def test_book_over_range_requests_matches_the_reader(tmp_path, block):
    p = tmp_path / "b.bin"
    keys = _book(p, 20_000, 5)
    idx = remote.build_book_index(p, block)
    local = chess.polyglot.open_reader(str(p))
    fetch, size, calls = _fetcher(p)
    web = remote.RemoteBookReader(remote.RangeFile(fetch, size), idx)
    assert len(web) == len(local)
    rng = random.Random(6)
    probe = rng.sample(keys, 60) + [rng.getrandbits(64) for _ in range(20)] + [keys[0], keys[-1], 0, 2 ** 64 - 1]
    for k in probe:
        before = len(calls)
        assert [tuple(e) for e in web.find_all(k)] == [tuple(e) for e in local.find_all(k)]
        assert len(calls) - before <= 2              # one block, two when a position's entries straddle blocks
    for i in rng.sample(range(len(local)), 30):
        assert web[i] == local[i]


def test_book_with_a_real_board(tmp_path):
    """A position's moves come back legal and normalised, as find_all gives them from the file."""
    board = chess.Board()
    key = chess.polyglot.zobrist_hash(board)
    p = tmp_path / "b.bin"
    e2e4 = (chess.E2 << 6) | chess.E4
    d2d4 = (chess.D2 << 6) | chess.D4
    p.write_bytes(chess.polyglot.ENTRY_STRUCT.pack(key - 1, 1, 1, 0) + chess.polyglot.ENTRY_STRUCT.pack(key, e2e4, 50, 0)
                  + chess.polyglot.ENTRY_STRUCT.pack(key, d2d4, 40, 0) + chess.polyglot.ENTRY_STRUCT.pack(key + 1, 1, 1, 0))
    fetch, size, _ = _fetcher(p)
    web = remote.RemoteBookReader(remote.RangeFile(fetch, size), remote.build_book_index(p, 32))
    assert [e.move.uci() for e in web.find_all(board)] == ["e2e4", "d2d4"]
    assert web.find(board).move.uci() == "e2e4"


def test_index_refuses_the_wrong_book(tmp_path):
    a, b = tmp_path / "a.bin", tmp_path / "b.bin"
    _book(a, 100, 1)
    _book(b, 300, 2)
    fetch, size, _ = _fetcher(b)
    with pytest.raises(ValueError):
        remote.RemoteBookReader(remote.RangeFile(fetch, size), remote.build_book_index(a))
