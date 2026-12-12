"""The analysis board's explorer (ANALYSIS-1 B; DESIGN.md "Owner rulings, 2026-11-29 (ANALYSIS-1 ...)", rulings 4 and 5;
OPENING_DATA.md "Explorer slices").

Three sources, each a list of moves from a position with games, White wins, draws and Black wins:

- **Elite:** one explorer file built from the elite index (the Lichess Elite Database, nikonoel; public domain).
- **Your level:** explorer slices built from the combined Lichess index (the open database's dumps of 2026-08 and
  2026-09, CC0), one per (mover's 200-point band, speed class). "Your level" sums the slices of the bands around the
  user's rating (`place_user`).
- **Your games:** the user's own games in the app's database, either colour (`GamesIndex`), computed on demand and cached.

**The file format, ZEX1.** A header (`MAGIC`, version, the block count, the record count), a JSON metadata block, a block
index (each block's first Polyglot key, offset and compressed length), then the blocks. A block holds whole positions
only (a position's moves never straddle two blocks), column by column, zlib-compressed: the unique keys (u64), each
key's move count (u16), then per move the Polyglot move (u16), games, White wins and draws (u32), all little-endian.
Keys and moves are Polyglot's, as OPENING_DATA.md "The index" pins them (castling as the king taking its rook). A
lookup reads one block. The file is downloaded as it is and read in place, so its sha256 is the manifest's.

**Distribution, like the books** (`books.py`): `MANIFEST` (`zugzwang/assets/explorer/manifest.json`, written by
`tools/explorer/build_explorer.py`) gives each file's URL, size and sha256; a download streams to `<file>.part`, hashing as
it goes, and becomes the file only when both match. Nothing is fetched in the background: only on the user's request.
"""

from __future__ import annotations

import bisect
import functools
import hashlib
import json
import os
import struct
import sys
import threading
import zlib
from array import array
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Sequence

import chess
import chess.pgn
import chess.polyglot

import zugzwang.config as C

MAGIC = b"ZEX1"
VERSION = 1
_HEADER = struct.Struct("<4sHHIQI")        # magic, version, flags, n_blocks, n_records, meta_len
_INDEX = struct.Struct("<QQI")              # first key, offset, compressed length
MANIFEST_PATH = C.ASSETS_DIR / "explorer" / "manifest.json"
CHUNK = 1 << 20

#: The Lichess speed classes the slices cover (the index's codes 1..4; OPENING_DATA.md "The index").
SPEEDS = ("bullet", "blitz", "rapid", "classical")
#: Bands as the index has them (`band_of`): 0 under 600, 1 600–799 … 10 2400–2599, 11 2600+.
N_BANDS = 12

if sys.byteorder != "little":               # pragma: no cover - every platform the app ships on is little-endian
    raise ImportError("the explorer's files are little-endian")


def band_of(rating: int) -> int:
    """The index's band for a rating (tools/opening-index `band_of`, ratings above 0)."""
    if rating < 600:
        return 0
    return min(11, (rating - 400) // 200)


def band_range(band: int) -> tuple[int | None, int | None]:
    """(lowest, highest) rating of a band; None where it is open."""
    if band <= 0:
        return (None, 599)
    if band >= 11:
        return (2600, None)
    return (400 + 200 * band, 599 + 200 * band)


# ── the file format ───────────────────────────────────────────────────────────

def encode_block(keys: bytes, counts: bytes, mvs: bytes, ns: bytes, ws: bytes, ds: bytes) -> bytes:
    """One block's columns (already little-endian bytes: u64 keys, u16 counts, u16 moves, u32 n/w/d), compressed."""
    nk, nr = len(keys) // 8, len(mvs) // 2
    if len(counts) != 2 * nk or len(ns) != 4 * nr or len(ws) != 4 * nr or len(ds) != 4 * nr:
        raise ValueError("block columns of unequal length")
    return zlib.compress(struct.pack("<II", nk, nr) + keys + counts + mvs + ns + ws + ds, 9)


def write_explorer(path: Path, blocks: Iterable[tuple[int, bytes]], n_records: int, meta: dict) -> None:
    """Write a ZEX1 file from (first key, compressed block) pairs in key order."""
    blocks = list(blocks)
    meta_b = json.dumps(meta, sort_keys=True).encode()
    head = _HEADER.size + len(meta_b) + _INDEX.size * len(blocks)
    off = head
    index = []
    for first, data in blocks:
        index.append(_INDEX.pack(first, off, len(data)))
        off += len(data)
    with open(path, "wb") as f:
        f.write(_HEADER.pack(MAGIC, VERSION, 0, len(blocks), n_records, len(meta_b)))
        f.write(meta_b)
        f.write(b"".join(index))
        for _first, data in blocks:
            f.write(data)


def write_records(path: Path, records: Sequence[tuple[int, int, int, int, int]], meta: dict,
                  block_records: int = 2048) -> None:
    """Write sorted (key, polyglot move, games, White wins, draws) records (tests and small files)."""
    blocks: list[tuple[int, bytes]] = []
    i, n = 0, len(records)
    while i < n:
        j = min(n, i + block_records)
        while j < n and records[j][0] == records[j - 1][0]:
            j += 1
        chunk = records[i:j]
        keys = array("Q")
        counts = array("H")
        for r in chunk:
            if keys and keys[-1] == r[0]:
                counts[-1] += 1
            else:
                keys.append(r[0])
                counts.append(1)
        cols = [array("H", (r[1] for r in chunk)), array("I", (r[2] for r in chunk)),
                array("I", (r[3] for r in chunk)), array("I", (r[4] for r in chunk))]
        blocks.append((chunk[0][0], encode_block(keys.tobytes(), counts.tobytes(), *(c.tobytes() for c in cols))))
        i = j
    write_explorer(path, blocks, n, meta)


class ExplorerFile:
    """A ZEX1 file opened for lookups: the block index in memory, a few blocks cached."""

    def __init__(self, path: Path, cache_blocks: int = 64, fileobj=None) -> None:
        """*fileobj*: a readable, seekable binary file to read instead of opening *path* (the website's range reader,
        `zugzwang/web/remote.py`, WEB.md W7); *path* then only names it."""
        self.path = Path(path)
        self._f = fileobj if fileobj is not None else open(self.path, "rb")
        self._lock = threading.Lock()
        magic, version, _flags, nb, nrec, mlen = _HEADER.unpack(self._f.read(_HEADER.size))
        if magic != MAGIC or version != VERSION:
            self._f.close()
            raise ValueError(f"{self.path.name}: not an explorer file")
        self.meta = json.loads(self._f.read(mlen) or b"{}")
        self.n_records = nrec
        raw = self._f.read(_INDEX.size * nb)
        self._first: list[int] = []
        self._loc: list[tuple[int, int]] = []
        for first, off, clen in _INDEX.iter_unpack(raw):
            self._first.append(first)
            self._loc.append((off, clen))
        self._cache: OrderedDict[int, tuple] = OrderedDict()
        self._cache_n = cache_blocks

    def close(self) -> None:
        self._f.close()

    def _block(self, i: int) -> tuple:
        hit = self._cache.get(i)
        if hit is not None:
            self._cache.move_to_end(i)
            return hit
        off, clen = self._loc[i]
        self._f.seek(off)
        data = zlib.decompress(self._f.read(clen))
        nk, nr = struct.unpack_from("<II", data)
        p = 8
        cols = []
        for code, cnt in (("Q", nk), ("H", nk), ("H", nr), ("I", nr), ("I", nr), ("I", nr)):
            a = array(code)
            a.frombytes(data[p:p + a.itemsize * cnt])
            p += a.itemsize * cnt
            cols.append(a)
        keys, counts = cols[0], cols[1]
        starts = [0] * (nk + 1)
        for k in range(nk):
            starts[k + 1] = starts[k] + counts[k]
        blk = (list(keys), starts, cols[2], cols[3], cols[4], cols[5])
        self._cache[i] = blk
        if len(self._cache) > self._cache_n:
            self._cache.popitem(last=False)
        return blk

    def moves(self, key: int) -> list[tuple[int, int, int, int]]:
        """(polyglot move, games, White wins, draws) for every move stored at the position *key*."""
        with self._lock:
            i = bisect.bisect_right(self._first, key) - 1
            if i < 0:
                return []
            keys, starts, mv, n, w, d = self._block(i)
            k = bisect.bisect_left(keys, key)
            if k >= len(keys) or keys[k] != key:
                return []
            return [(mv[r], n[r], w[r], d[r]) for r in range(starts[k], starts[k + 1])]


# ── Polyglot moves ────────────────────────────────────────────────────────────

_PROMO = {None: 0, chess.KNIGHT: 1, chess.BISHOP: 2, chess.ROOK: 3, chess.QUEEN: 4}
_CASTLE_TO = {chess.G1: chess.H1, chess.C1: chess.A1, chess.G8: chess.H8, chess.C8: chess.A8}


def poly_move(board: chess.Board, m: chess.Move) -> int:
    """The Polyglot encoding of a legal move (castling as the king taking its rook)."""
    fr, to = m.from_square, m.to_square
    if board.is_castling(m) and not board.chess960:
        to = _CASTLE_TO.get(to, to)
    return (chess.square_file(to) | (chess.square_rank(to) << 3) | (chess.square_file(fr) << 6)
            | (chess.square_rank(fr) << 9) | (_PROMO[m.promotion] << 12))


def poly_key(board: chess.Board) -> int:
    return chess.polyglot.zobrist_hash(board)


# ── rows ──────────────────────────────────────────────────────────────────────

def rows_for(board: chess.Board, stats: dict[int, list[int]]) -> dict:
    """Shape {polyglot move: [games, White wins, draws]} into the panel's rows: legal moves only, most played first."""
    legal = {poly_move(board, m): m for m in board.legal_moves}
    rows = []
    for pm, (n, w, d) in stats.items():
        m = legal.get(pm)
        if m is None or n <= 0:
            continue
        rows.append({"uci": m.uci(), "san": board.san(m), "games": n, "white": w, "draws": d, "black": n - w - d})
    rows.sort(key=lambda r: (-r["games"], r["san"]))
    total = sum(r["games"] for r in rows)
    return {"rows": rows, "total": total,
            "white": sum(r["white"] for r in rows), "draws": sum(r["draws"] for r in rows),
            "black": sum(r["black"] for r in rows)}


def merge_stats(parts: Iterable[list[tuple[int, int, int, int]]]) -> dict[int, list[int]]:
    out: dict[int, list[int]] = {}
    for moves in parts:
        for pm, n, w, d in moves:
            o = out.setdefault(pm, [0, 0, 0])
            o[0] += n
            o[1] += w
            o[2] += d
    return out


# ── the manifest and downloads ────────────────────────────────────────────────

@dataclass(frozen=True)
class ExplorerSpec:
    id: str
    kind: str                     # "elite" | "level"
    file: str
    bytes: int
    sha256: str
    url: str
    band: int | None = None
    speed: str | None = None


class ExplorerError(RuntimeError):
    pass


class DownloadFailed(ExplorerError):
    pass


class Cancelled(ExplorerError):
    pass


@functools.lru_cache(maxsize=4)
def _manifest(path: str) -> tuple[dict, tuple[ExplorerSpec, ...]]:
    p = Path(path)
    if not p.exists():
        return {}, ()
    data = json.loads(p.read_text(encoding="utf-8"))
    base = data["release_base"]
    specs = tuple(ExplorerSpec(f["id"], f["kind"], f["file"], f["bytes"], f["sha256"], base + f["file"],
                               f.get("band"), f.get("speed")) for f in data["files"])
    return data, specs


def manifest(path: Path | None = None) -> tuple[ExplorerSpec, ...]:
    return _manifest(str(path or MANIFEST_PATH))[1]


def manifest_info(path: Path | None = None) -> dict:
    return _manifest(str(path or MANIFEST_PATH))[0]


def spec(file_id: str, path: Path | None = None) -> ExplorerSpec:
    for s in manifest(path):
        if s.id == file_id:
            return s
    raise ExplorerError(f"unknown explorer file: {file_id!r}")


def level_id(band: int, speed: str) -> str:
    return f"level-{speed}-{band}"


ELITE_ID = "elite"


def explorer_dir() -> Path:
    return C.USER_DIR / "explorer"


def file_path(s: ExplorerSpec) -> Path:
    return explorer_dir() / s.file


def installed(s: ExplorerSpec) -> bool:
    try:
        return file_path(s).stat().st_size == s.bytes
    except OSError:
        return False


def download(s: ExplorerSpec, *, progress: Callable[[int, int], None] | None = None,
             cancelled: Callable[[], bool] | None = None,
             opener: Callable[[str, float], object] | None = None) -> Path:
    """Fetch *s* into the explorer folder, verified against the manifest (as `books.download`)."""
    from zugzwang.core.books import _default_open
    dest = file_path(s)
    if installed(s):
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    h = hashlib.sha256()
    got = 0
    try:
        with (opener or _default_open)(s.url, 60) as resp, open(part, "wb") as out:
            while True:
                if cancelled is not None and cancelled():
                    raise Cancelled("download cancelled")
                chunk = resp.read(CHUNK)
                if not chunk:
                    break
                got += len(chunk)
                if got > s.bytes:
                    raise DownloadFailed(f"{s.file}: more than the expected {s.bytes} bytes")
                h.update(chunk)
                out.write(chunk)
                if progress is not None:
                    progress(got, s.bytes)
        if got != s.bytes:
            raise DownloadFailed(f"{s.file}: incomplete, {got} of {s.bytes} bytes")
        if h.hexdigest() != s.sha256:
            raise DownloadFailed(f"{s.file}: sha256 {h.hexdigest()} is not the manifest's")
        os.replace(part, dest)
    except ExplorerError:
        part.unlink(missing_ok=True)
        raise
    except Exception as exc:
        part.unlink(missing_ok=True)
        raise DownloadFailed(f"{s.file}: {exc}") from exc
    return dest


class Library:
    """Opened explorer files, by id (opened on first use, closed when replaced)."""

    def __init__(self) -> None:
        self._open: dict[str, ExplorerFile] = {}
        self._lock = threading.Lock()

    def get(self, s: ExplorerSpec) -> ExplorerFile | None:
        with self._lock:
            f = self._open.get(s.id)
            if f is not None and f.path == file_path(s):
                return f
            if not installed(s):
                return None
            f = ExplorerFile(file_path(s))
            self._open[s.id] = f
            return f

    def close(self) -> None:
        with self._lock:
            for f in self._open.values():
                f.close()
            self._open.clear()


# ── placing the user (ruling 5, owner 2026-11-29 17:28) ───────────────────────

#: A Lichess speed → (the ChessGoals Chess.com column a Chess.com rating of that speed is in, the Lichess column).
#: Lichess classical maps to Chess.com Rapid, as in `friends/rating_compare.py`.
_CG = {"bullet": ("chesscom_bullet", "lichess_bullet"), "blitz": ("chesscom_blitz", "lichess_blitz"),
       "rapid": ("chesscom_rapid", "lichess_rapid"), "classical": ("chesscom_rapid", "lichess_classical")}


def chesscom_to_lichess(rating: int, speed: str) -> tuple[int | None, str]:
    """(the Lichess rating, "ok" | "below" | "above") by the ChessGoals table, linear between rows."""
    from zugzwang.core.friends.rating_compare import table
    src, dst = _CG[speed]
    rows = table()["rows"]
    xs = [r[src] for r in rows]
    ys = [r[dst] for r in rows]
    if rating < xs[0]:
        return ys[0], "below"
    if rating > xs[-1]:
        return ys[-1], "above"
    i = bisect.bisect_left(xs, rating)
    if xs[i] == rating:
        return int(ys[i]), "ok"
    x0, x1, y0, y1 = xs[i - 1], xs[i], ys[i - 1], ys[i]
    return int(round(y0 + (y1 - y0) * (rating - x0) / (x1 - x0))), "ok"


def chesscom_floor(speed: str) -> int:
    from zugzwang.core.friends.rating_compare import table
    return int(table()["rows"][0][_CG[speed][0]])


def bands_around(band: int) -> list[int]:
    return [b for b in (band - 1, band, band + 1) if 0 <= b < N_BANDS]


def bands_label(bands: Sequence[int], speed: str) -> str:
    lo, hi = band_range(min(bands))[0], band_range(max(bands))[1]
    if lo is None:
        return f"Lichess {speed} games under {hi + 1}"
    if hi is None:
        return f"Lichess {speed} games {lo}+"
    return f"Lichess {speed} games {lo}–{hi}"


def user_ratings(db_path: Path) -> list[dict]:
    """The user's rated games by (platform, speed): count and the latest own rating. Lichess and Chess.com only."""
    import sqlite3

    import re

    from zugzwang.core.home_summary import own_rating

    def headers_of(pgn: str) -> dict[str, str]:
        return dict(re.findall(r'\[(WhiteElo|BlackElo)\s+"([^"]*)"\]', pgn or ""))
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        cols = {r[1] for r in con.execute("PRAGMA table_info(games)")}
        mine = " AND mine = 1" if "mine" in cols else ""          # UX-2 C: a game he turned off is not his
        rows = con.execute(
            "SELECT source, speed, player_color, played_at, pgn FROM games "
            "WHERE source IN ('lichess', 'chesscom') AND speed IN ('bullet', 'blitz', 'rapid', 'classical') "
            "AND COALESCE(not_owner, 0) = 0" + mine + " ORDER BY played_at").fetchall()
    except sqlite3.OperationalError:
        rows = con.execute(
            "SELECT source, speed, player_color, played_at, pgn FROM games "
            "WHERE source IN ('lichess', 'chesscom') AND speed IN ('bullet', 'blitz', 'rapid', 'classical')" + mine +
            " ORDER BY played_at").fetchall()
    finally:
        con.close()
    by: dict[tuple[str, str], dict] = {}
    for source, speed, color, played_at, pgn in rows:
        o = by.setdefault((source, speed), {"platform": source, "speed": speed, "games": 0, "rating": None,
                                            "at": None})
        o["games"] += 1
        r = own_rating(headers_of(pgn), color)
        if r is not None:
            o["rating"], o["at"] = r, played_at
    return list(by.values())


def place_user(ratings: Sequence[dict], speed: str | None = None, band: int | None = None) -> dict:
    """Where "Your level" draws from: the speed (the most-played unless given), the bands, a label and its source.

    A Lichess rating of the speed is used as it is; else a Chess.com rating of that speed, converted by the ChessGoals
    table; below the table's floor, the lowest bands up to the floor's, labelled so; with no rating, Lichess 1400–1599
    and its neighbours, labelled so. A band given (the user's choice) wins over all of these."""
    counts: dict[str, int] = {}
    for r in ratings:
        counts[r["speed"]] = counts.get(r["speed"], 0) + r["games"]
    most = max(SPEEDS, key=lambda s: (counts.get(s, 0), -SPEEDS.index(s))) if counts else "blitz"
    sp = speed if speed in SPEEDS else most
    out = {"speed": sp, "mostPlayed": most, "speeds": list(SPEEDS)}
    li = next((r for r in ratings if r["platform"] == "lichess" and r["speed"] == sp and r["rating"]), None)
    cc = next((r for r in ratings if r["platform"] == "chesscom" and r["speed"] == sp and r["rating"]), None)
    if band is not None and 0 <= band < N_BANDS:
        bands = bands_around(band)
        out.update(band=band, bands=bands, lichessRating=None, belowFloor=False, origin="chosen",
                   source="Chosen by you")
    elif li is not None:
        b = band_of(li["rating"])
        out.update(band=b, bands=bands_around(b), lichessRating=li["rating"], belowFloor=False, origin="lichess",
                   source=f"From your Lichess {sp} rating, {li['rating']}")
    elif cc is not None:
        est, where = chesscom_to_lichess(cc["rating"], sp)
        cname = _CG[sp][0].removeprefix("chesscom_").capitalize()
        if where == "below":
            fb = band_of(est)
            bands = list(range(0, fb + 1))
            out.update(band=fb, bands=bands, lichessRating=None, belowFloor=True, origin="chesscom",
                       source=(f"Your Chess.com {cname} rating, {cc['rating']}, is below the ChessGoals table's "
                               f"floor ({chesscom_floor(sp)}): the lowest bands"))
        else:
            b = band_of(est)
            out.update(band=b, bands=bands_around(b), lichessRating=est, belowFloor=False, origin="chesscom",
                       source=f"From your Chess.com {cname} rating, {cc['rating']} (≈ Lichess {est}, ChessGoals)")
    else:
        b = 5
        out.update(band=b, bands=bands_around(b), lichessRating=None, belowFloor=False, origin="none",
                   source="No rating of yours at this speed: choose your level")
    out["label"] = bands_label(out["bands"], sp)
    out["files"] = [level_id(b, sp) for b in out["bands"]]
    return out


# ── your games ────────────────────────────────────────────────────────────────

class GamesIndex:
    """The user's own games by position: {polyglot key: {polyglot move: [games, White wins, draws, as White]}}.

    Built from the PGN of every game of the user's in the database (either colour; a game attributed to someone else,
    `not_owner`, left out; the main line's first `MAX_PLY` plies), on demand, and
    cached: in memory, and on disk beside the database (`cache/explorer_games.bin`, as Insights' cache) so the next
    start reads it back. Games added since (ids above the cached highest) are walked and added; a game removed (the
    count no longer adds up) rebuilds it all. The first build walks every game (seconds for a few thousand games:
    review/scratch/analysis1/games_index.out), so the sidecar runs it off the dispatch thread."""

    MAX_PLY = 60
    _REC = struct.Struct("<QHIIII")

    def __init__(self, cache_path: Path | None = None) -> None:
        self._sig: tuple[int, int] | None = None          # (games counted, highest id)
        self._pos: dict[int, dict[int, list[int]]] = {}
        self._lock = threading.Lock()
        self.cache_path = cache_path
        self.build_seconds: float | None = None
        self.walked = 0

    @staticmethod
    def _own(con) -> str:
        """The WHERE clause for the user's own games: a game attributed to someone else (`not_owner`) is not theirs, nor
        is one he turned off (UX-2 C, "This is my game": `mine` 0)."""
        cols = {r[1] for r in con.execute("PRAGMA table_info(games)")}
        terms = (["COALESCE(not_owner, 0) = 0"] if "not_owner" in cols else []) + (["mine = 1"] if "mine" in cols else [])
        return " AND ".join(terms) or "1"

    @classmethod
    def signature(cls, db_path: Path) -> tuple[int, int]:
        import sqlite3
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        try:
            n, top = con.execute(f"SELECT COUNT(*), COALESCE(MAX(id), 0) FROM games WHERE {cls._own(con)}").fetchone()
            return int(n), int(top)
        finally:
            con.close()

    def ready(self, db_path: Path) -> bool:
        return self._sig is not None and self._sig == self.signature(db_path)

    def _add(self, rows) -> None:
        pos = self._pos
        for _gid, color, pgn in rows:
            res = _pgn_result(pgn)
            for key, pm in _walk(pgn, self.MAX_PLY):
                o = pos.setdefault(key, {}).setdefault(pm, [0, 0, 0, 0])
                o[0] += 1
                o[1] += res == "1-0"
                o[2] += res == "1/2-1/2"
                o[3] += color == "white"
            self.walked += 1

    def _load(self) -> None:
        if self.cache_path is None or not self.cache_path.exists():
            return
        try:
            data = self.cache_path.read_bytes()
            n, top, cnt = struct.unpack_from("<QQQ", data)
            pos: dict[int, dict[int, list[int]]] = {}
            for key, pm, a, b, c, d in self._REC.iter_unpack(memoryview(data)[24:24 + cnt * self._REC.size]):
                pos.setdefault(key, {})[pm] = [a, b, c, d]
            self._pos, self._sig = pos, (n, top)
        except (OSError, struct.error):
            self._pos, self._sig = {}, None

    def _save(self) -> None:
        if self.cache_path is None or self._sig is None:
            return
        recs = [self._REC.pack(k, pm, *v) for k, mv in self._pos.items() for pm, v in mv.items()]
        try:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.cache_path.with_name(self.cache_path.name + ".part")
            tmp.write_bytes(struct.pack("<QQQ", *self._sig, len(recs)) + b"".join(recs))
            os.replace(tmp, self.cache_path)
        except OSError:
            pass

    def ensure(self, db_path: Path) -> None:
        import sqlite3
        import time
        with self._lock:
            sig = self.signature(db_path)
            if self._sig is None:
                self._load()
            if sig == self._sig:
                return
            t0 = time.monotonic()
            con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
            try:
                own = self._own(con)
                if self._sig is not None:
                    newer = con.execute(f"SELECT id, player_color, pgn FROM games WHERE id > ? AND {own}",
                                        (self._sig[1],)).fetchall()
                    if self._sig[0] + len(newer) == sig[0]:
                        self._add(newer)
                    else:
                        self._sig = None
                if self._sig is None:
                    self._pos = {}
                    self._add(con.execute(f"SELECT id, player_color, pgn FROM games WHERE {own}").fetchall())
            finally:
                con.close()
            self._sig = sig
            self.build_seconds = round(time.monotonic() - t0, 2)
            self._save()

    def stats(self, key: int) -> tuple[dict[int, list[int]], int]:
        """({polyglot move: [games, White wins, draws]}, games of these as White)."""
        moves = self._pos.get(key, {})
        return {pm: v[:3] for pm, v in moves.items()}, sum(v[3] for v in moves.values())


def _pgn_result(pgn: str) -> str:
    import re
    m = re.search(r'\[Result\s+"([^"]+)"\]', pgn or "")
    return m.group(1) if m else "*"


def _walk(pgn: str, max_ply: int):
    """(position key, polyglot move) along a PGN's main line, up to *max_ply* plies."""
    import io
    try:
        game = chess.pgn.read_game(io.StringIO(pgn))
    except Exception:
        return
    if game is None:
        return
    board = game.board()
    for i, m in enumerate(game.mainline_moves()):
        if i >= max_ply:
            break
        yield poly_key(board), poly_move(board, m)
        board.push(m)


# ── the lookup ───────────────────────────────────────────────────────────────

def lookup(board: chess.Board, source: str, *, library: Library, games: GamesIndex | None = None,
           level_files: Sequence[str] = (), manifest_path: Path | None = None) -> dict:
    """The panel's rows for *board* from one source. A file not installed: `missing` names it, no rows."""
    key = poly_key(board)
    if source == "elite":
        s = spec(ELITE_ID, manifest_path)
        f = library.get(s)
        if f is None:
            return {"rows": [], "total": 0, "white": 0, "draws": 0, "black": 0, "missing": [s.id]}
        return rows_for(board, merge_stats([f.moves(key)]))
    if source == "level":
        parts, missing = [], []
        for fid in level_files:
            s = spec(fid, manifest_path)
            f = library.get(s)
            if f is None:
                missing.append(fid)
            else:
                parts.append(f.moves(key))
        if missing:
            return {"rows": [], "total": 0, "white": 0, "draws": 0, "black": 0, "missing": missing}
        return rows_for(board, merge_stats(parts))
    if source == "games":
        assert games is not None
        stats, as_white = games.stats(key)
        out = rows_for(board, stats)
        out["asWhite"] = as_white
        return out
    raise ExplorerError(f"unknown explorer source: {source!r}")
